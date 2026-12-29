"""Policy directives: issued by head office, delivered to the stores concerned, confirmed store by store.

A directive reaches people through the policy channel of each store (or the one chain-wide channel), so the live stream
delivers it only to members of that channel. What a person may read is still checked against their stores on every call.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
import json
import secrets

from fastapi import status
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError, RolePermissionDeniedError
from app.modules.audit.writer import record_central_audit_event_safe
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.inventory.lot_service import business_today_vn
from app.modules.messaging.directive_schemas import (
    DirectiveCategory,
    DirectiveDocument,
    DirectiveFact,
    DirectiveFilter,
    DirectiveItem,
    DirectiveListResponse,
    DirectivePhase,
    DirectivePriority,
    DirectiveReceipt,
    DirectiveSource,
    DirectiveStore,
    IssueDirectiveRequest,
)
from app.modules.messaging.models import (
    MsgConversation,
    MsgMessage,
    MsgParticipant,
    MsgPolicyDirective,
    MsgPolicyDirectiveTarget,
)
from app.modules.messaging.realtime import notify_messaging_subscribers, record_realtime_event_in_tx
from app.modules.organization.access import UserLocationScope, resolve_user_location_scope_from_session
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.sales.profiles import resolve_sales_source_profile

CHAIN_CHANNEL = "policy:all"
ISSUE_PERMISSION = "messages:broadcast"
CONFIRM_PERMISSION = "decisions:acknowledge"
STORE_ROLES = ("branch_manager", "manager")
CATEGORY_VI: dict[str, str] = {
    "STOCK": "Nhập & Điều chuyển hàng",
    "PRICE_PROMO": "Giá & Khuyến mãi",
    "REVENUE_OPS": "Doanh thu & Vận hành",
}
# Permission needed to open each kind of document; others see the code without a link that would fail
DOCUMENT_PERMISSION = {
    "TRANSFER": "inventory:view",
    "PURCHASE_ORDER": "inventory:view",
    "PLAN": "decisions:view",
    "PROPOSAL": "decisions:view",
    "BRANCH_REQUEST": "branch_requests:create",
}


@dataclass(frozen=True)
class DirectiveDraft:
    category: DirectiveCategory
    priority: DirectivePriority
    title: str
    body_text: str
    source_type: DirectiveSource
    source_key: str
    # None means every store
    location_ids: list[int] | None = None
    key_metric: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    facts: list[DirectiveFact] = field(default_factory=list)
    documents: list[DirectiveDocument] = field(default_factory=list)


def _new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _is_head_office(user: AuthUser | AuthUserPublic) -> bool:
    return bool(user.is_admin) or user.role == "admin" or (
        user.role == "manager" and user.location_access_mode == "ALL_LOCATIONS"
    )


def _active_stores(session: Session, ns: str) -> list[OrgLocation]:
    return list(
        session.scalars(
            select(OrgLocation)
            .where(
                OrgLocation.source_namespace == ns,
                OrgLocation.location_type == "STORE",
                OrgLocation.status == "ACTIVE",
                OrgLocation.is_system_unknown.is_(False),
            )
            .order_by(OrgLocation.location_code, OrgLocation.id)
        )
    )


def ensure_policy_channel(session: Session, *, ns: str, store: OrgLocation | None) -> MsgConversation:
    """The channel of one store (None: the whole chain) with exactly the people who should hear from it now."""
    key = CHAIN_CHANNEL if store is None else f"policy:{store.public_id}"
    session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"channel:{ns}:{key}", 0))))
    channel = session.scalar(
        select(MsgConversation)
        .where(MsgConversation.source_namespace == ns, MsgConversation.channel_key == key)
        .with_for_update()
    )
    if channel is None:
        channel = MsgConversation(
            public_id=_new_id("mconv"),
            source_namespace=ns,
            conversation_type="ANNOUNCEMENT",
            channel_key=key,
            title=f"Chính sách {store.location_name}" if store is not None else "Chính sách toàn chuỗi",
            location_id=store.id if store is not None else None,
            last_seq=0,
        )
        session.add(channel)
        session.flush()

    store_ids = [store.id] if store is not None else [s.id for s in _active_stores(session, ns)]
    head_office = {
        int(u.id)
        for u in session.scalars(select(AuthUser).where(AuthUser.is_active.is_(True), AuthUser.role.in_(("admin", "manager"))))
        if _is_head_office(u)
    }
    store_people = {
        int(uid)
        for uid in session.scalars(
            select(UserLocationMembership.user_id)
            .join(AuthUser, AuthUser.id == UserLocationMembership.user_id)
            .where(
                UserLocationMembership.source_namespace == ns,
                UserLocationMembership.is_active.is_(True),
                UserLocationMembership.location_id.in_(store_ids),
                AuthUser.is_active.is_(True),
                AuthUser.role.in_(STORE_ROLES),
            )
        )
    } - head_office
    members = {
        int(p.user_id): p
        for p in session.scalars(select(MsgParticipant).where(MsgParticipant.conversation_id == channel.id))
    }
    for user_id in head_office | store_people:
        role = "ADMIN" if user_id in head_office else "READ_ONLY"
        member = members.get(user_id)
        if member is None:
            session.add(MsgParticipant(conversation_id=channel.id, user_id=user_id, member_role=role))
        else:
            member.is_active, member.member_role, member.removed_at = True, role, None
    for user_id, member in members.items():
        if user_id not in head_office | store_people and member.is_active:
            member.is_active, member.removed_at = False, datetime.now(timezone.utc)
    session.flush()
    return channel


def issue_directive_in_tx(session: Session, *, ns: str, actor: AuthUserPublic, draft: DirectiveDraft) -> MsgPolicyDirective | None:
    """Write a directive inside the caller's transaction. The caller commits, then calls `notify_messaging_subscribers`.

    The same `source_key` returns the directive already sent. None when no store is concerned (a warehouse-only plan).
    """
    session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"directive:{ns}:{draft.source_key}", 0))))
    sent = session.scalar(
        select(MsgPolicyDirective).where(
            MsgPolicyDirective.source_namespace == ns, MsgPolicyDirective.source_key == draft.source_key
        )
    )
    if sent is not None:
        return sent
    stores = _active_stores(session, ns)
    chain_wide = draft.location_ids is None
    if draft.location_ids is not None:
        wanted = set(draft.location_ids)
        stores = [s for s in stores if s.id in wanted]
    if not stores:
        return None

    now = datetime.now(timezone.utc)
    today = business_today_vn()
    directive = MsgPolicyDirective(
        public_id=_new_id("mdir"),
        source_namespace=ns,
        directive_code=f"CS-{today:%Y%m%d}-{secrets.token_hex(3).upper()}",
        category=draft.category,
        priority=draft.priority,
        title=draft.title[:180],
        body_text=draft.body_text,
        key_metric=draft.key_metric,
        is_chain_wide=chain_wide,
        effective_from=draft.effective_from or today,
        effective_to=draft.effective_to,
        facts_json=json.dumps([f.model_dump() for f in draft.facts], ensure_ascii=False),
        documents_json=json.dumps([d.model_dump() for d in draft.documents], ensure_ascii=False),
        source_type=draft.source_type,
        source_key=draft.source_key,
        issued_by_user_id=actor.id,
        issued_at=now,
    )
    session.add(directive)
    session.flush()
    session.add_all(MsgPolicyDirectiveTarget(directive_id=directive.id, location_id=s.id) for s in stores)

    for store in [None] if chain_wide else stores:
        channel = ensure_policy_channel(session, ns=ns, store=store)
        channel.last_seq = int(channel.last_seq) + 1
        channel.last_message_at = now
        channel.last_message_preview = directive.title[:240]
        session.add(
            MsgMessage(
                public_id=_new_id("mmsg"),
                conversation_id=channel.id,
                seq=channel.last_seq,
                sender_user_id=actor.id,
                message_type="ANNOUNCEMENT",
                body_text=directive.title,
                business_card_json=json.dumps({"card_type": "POLICY_DIRECTIVE", "entity_id": directive.public_id}),
                created_at=now,
                updated_at=now,
            )
        )
        session.flush()
        record_realtime_event_in_tx(
            session,
            source_namespace=ns,
            conversation_id=channel.id,
            event_type="POLICY_ISSUED",
            actor_user_id=actor.id,
            payload={"directive_id": directive.public_id, "priority": directive.priority, "title": directive.title},
        )
    record_central_audit_event_safe(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="POLICY_DIRECTIVE_ISSUED",
        actor_user_id=actor.id,
        actor_username=actor.username,
        actor_role=actor.role,
        location_id=stores[0].id if len(stores) == 1 else None,
        target_type="POLICY_DIRECTIVE",
        target_id=directive.directive_code,
        summary_vi=f"Ban hành {directive.directive_code}: {directive.title} — "
        f"{'toàn chuỗi' if chain_wide else ', '.join(s.location_name for s in stores)}."[:480],
        details={"source": draft.source_type, "stores": [s.location_code for s in stores]},
    )
    return directive


def _reader(session: Session, *, settings: Settings, user: AuthUserPublic) -> tuple[str, UserLocationScope, bool]:
    """(namespace, stores of this account, whether it may see every store)."""
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=user, source_namespace=ns)
    return ns, scope, _is_head_office(user) and (scope.has_all_access or not scope.enforced)


def _visible(ns: str, scope: UserLocationScope, sees_all: bool, location_public_id: str | None = None):
    """Directives with at least one target this account may see."""
    targets = select(MsgPolicyDirectiveTarget.directive_id).join(
        OrgLocation, OrgLocation.id == MsgPolicyDirectiveTarget.location_id
    )
    if not sees_all:
        targets = targets.where(MsgPolicyDirectiveTarget.location_id.in_(list(scope.allowed_location_ids)))
    if location_public_id:
        targets = targets.where(OrgLocation.public_id == location_public_id)
    return and_(MsgPolicyDirective.source_namespace == ns, MsgPolicyDirective.id.in_(targets))


def _unconfirmed(scope: UserLocationScope, sees_all: bool):
    waiting = select(MsgPolicyDirectiveTarget.directive_id).where(MsgPolicyDirectiveTarget.acknowledged_at.is_(None))
    if not sees_all:
        waiting = waiting.where(MsgPolicyDirectiveTarget.location_id.in_(list(scope.allowed_location_ids)))
    return MsgPolicyDirective.id.in_(waiting)


def _phase(directive: MsgPolicyDirective, today: date) -> DirectivePhase:
    if directive.effective_from > today:
        return "UPCOMING"
    return "ENDED" if directive.effective_to is not None and directive.effective_to < today else "ACTIVE"


def _to_items(
    session: Session, directives: list[MsgPolicyDirective], *, user: AuthUserPublic, scope: UserLocationScope, sees_all: bool
) -> list[DirectiveItem]:
    if not directives:
        return []
    targets: dict[int, list[tuple[MsgPolicyDirectiveTarget, OrgLocation]]] = {}
    for target, store in session.execute(
        select(MsgPolicyDirectiveTarget, OrgLocation)
        .join(OrgLocation, OrgLocation.id == MsgPolicyDirectiveTarget.location_id)
        .where(MsgPolicyDirectiveTarget.directive_id.in_([d.id for d in directives]))
        .order_by(OrgLocation.location_code, OrgLocation.id)
    ):
        targets.setdefault(int(target.directive_id), []).append((target, store))
    people = {d.issued_by_user_id for d in directives} | {
        t.acknowledged_by_user_id for rows in targets.values() for t, _ in rows
    }
    names = {
        int(uid): name
        for uid, name in session.execute(
            select(AuthUser.id, AuthUser.display_name).where(AuthUser.id.in_([p for p in people if p is not None]))
        )
    }
    today = business_today_vn()
    can_confirm = CONFIRM_PERMISSION in user.permissions and not sees_all
    items: list[DirectiveItem] = []
    for directive in directives:
        rows = targets.get(int(directive.id), [])
        mine = rows if sees_all else [(t, s) for t, s in rows if s.id in scope.allowed_location_ids]
        documents = [
            document
            for raw in json.loads(directive.documents_json)
            if (document := DirectiveDocument.model_validate(raw))
            and (user.is_admin or DOCUMENT_PERMISSION[document.kind] in user.permissions)
        ]
        items.append(
            DirectiveItem(
                directive_id=directive.public_id,
                code=directive.directive_code,
                category=directive.category,  # type: ignore[arg-type]
                priority=directive.priority,  # type: ignore[arg-type]
                title=directive.title,
                body_text=directive.body_text,
                key_metric=directive.key_metric,
                is_chain_wide=directive.is_chain_wide,
                phase=_phase(directive, today),
                effective_from=directive.effective_from,
                effective_to=directive.effective_to,
                facts=[DirectiveFact.model_validate(raw) for raw in json.loads(directive.facts_json)],
                documents=documents,
                source_type=directive.source_type,  # type: ignore[arg-type]
                issued_by_user_id=directive.issued_by_user_id,
                issued_by_name=names.get(directive.issued_by_user_id or 0, "Quản trị hệ thống"),
                issued_at=directive.issued_at,
                receipts=[
                    DirectiveReceipt(
                        location_id=store.public_id,
                        location_name=store.location_name,
                        acknowledged_at=target.acknowledged_at,
                        acknowledged_by_name=names.get(target.acknowledged_by_user_id or 0),
                    )
                    for target, store in mine
                ],
                store_count=len(rows) if sees_all or directive.is_chain_wide else len(mine),
                needs_my_confirmation=can_confirm and any(t.acknowledged_at is None for t, _ in mine),
            )
        )
    return items


def list_directives(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    show: DirectiveFilter = "ALL",
    location_id: str | None = None,
    directive_id: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> DirectiveListResponse:
    ns, scope, sees_all = _reader(session, settings=settings, user=current_user)
    base = _visible(ns, scope, sees_all, location_id)
    waiting = _unconfirmed(scope, sees_all)
    counts: dict[DirectiveFilter, int] = {"ALL": 0, "UNCONFIRMED": 0, "STOCK": 0, "PRICE_PROMO": 0, "REVENUE_OPS": 0}
    for category, total in session.execute(
        select(MsgPolicyDirective.category, func.count()).where(base).group_by(MsgPolicyDirective.category)
    ):
        counts[category] = int(total)
        counts["ALL"] += int(total)
    counts["UNCONFIRMED"] = int(session.scalar(select(func.count(MsgPolicyDirective.id)).where(base, waiting)) or 0)

    query = select(MsgPolicyDirective).where(base)
    if directive_id is not None:
        query = query.where(MsgPolicyDirective.public_id == directive_id)
    elif show == "UNCONFIRMED":
        query = query.where(waiting)
    elif show != "ALL":
        query = query.where(MsgPolicyDirective.category == show)
    directives = list(
        session.scalars(
            query.order_by(MsgPolicyDirective.issued_at.desc(), MsgPolicyDirective.id.desc())
            .limit(page_size)
            .offset((page - 1) * page_size)
        )
    )
    stores = [s for s in _active_stores(session, ns) if sees_all or s.id in scope.allowed_location_ids]
    managers = {
        int(loc): name
        for loc, name in session.execute(
            select(UserLocationMembership.location_id, AuthUser.display_name)
            .join(AuthUser, AuthUser.id == UserLocationMembership.user_id)
            .where(
                UserLocationMembership.source_namespace == ns,
                UserLocationMembership.is_active.is_(True),
                AuthUser.is_active.is_(True),
                AuthUser.role == "branch_manager",
            )
            .order_by(AuthUser.id.desc())
        )
    }
    return DirectiveListResponse(
        items=_to_items(session, directives, user=current_user, scope=scope, sees_all=sees_all),
        total=len(directives) if directive_id is not None else counts[show],
        page=page,
        page_size=page_size,
        counts=counts,
        can_issue=sees_all and ISSUE_PERMISSION in current_user.permissions,
        can_confirm=not sees_all and CONFIRM_PERMISSION in current_user.permissions,
        stores=[
            DirectiveStore(location_id=s.public_id, location_name=s.location_name, manager_name=managers.get(int(s.id)))
            for s in stores
        ],
    )


def _get_visible(session: Session, *, base, directive_id: str) -> MsgPolicyDirective:
    directive = session.scalar(select(MsgPolicyDirective).where(base, MsgPolicyDirective.public_id == directive_id))
    if directive is None:
        raise AppServiceError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="DIRECTIVE_NOT_FOUND",
            message="Không tìm thấy chính sách này trong phạm vi của bạn.",
        )
    return directive


def issue_directive(
    session: Session, *, settings: Settings, current_user: AuthUserPublic, payload: IssueDirectiveRequest
) -> DirectiveItem:
    ns, scope, sees_all = _reader(session, settings=settings, user=current_user)
    if not sees_all or ISSUE_PERMISSION not in current_user.permissions:
        raise RolePermissionDeniedError("Chỉ ban điều hành toàn chuỗi mới được ban hành chính sách.")
    location_ids: list[int] | None = None
    if payload.location_ids:
        by_public = {s.public_id: int(s.id) for s in _active_stores(session, ns)}
        unknown = [loc for loc in payload.location_ids if loc not in by_public]
        if unknown:
            raise AppServiceError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="DIRECTIVE_STORE_INVALID",
                message="Có cơ sở đã ngừng hoạt động hoặc không tồn tại trong danh sách áp dụng.",
            )
        location_ids = sorted({by_public[loc] for loc in payload.location_ids})
    start = payload.effective_from or business_today_vn()
    if payload.effective_to is not None and payload.effective_to < start:
        raise AppServiceError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="DIRECTIVE_PERIOD_INVALID",
            message="Ngày kết thúc phải sau ngày bắt đầu.",
        )
    directive = issue_directive_in_tx(
        session,
        ns=ns,
        actor=current_user,
        draft=DirectiveDraft(
            category=payload.category,
            priority=payload.priority,
            title=payload.title,
            body_text=payload.body_text,
            key_metric=payload.key_metric,
            location_ids=location_ids,
            effective_from=start,
            effective_to=payload.effective_to,
            source_type="MANUAL",
            source_key=f"manual:{current_user.id}:{payload.idempotency_key}"[:96],
        ),
    )
    if directive is None:
        raise AppServiceError(
            status_code=status.HTTP_409_CONFLICT,
            error_code="DIRECTIVE_NO_STORE",
            message="Chưa có cơ sở nào đang hoạt động để nhận chính sách.",
        )
    session.commit()
    notify_messaging_subscribers()
    return _to_items(session, [directive], user=current_user, scope=scope, sees_all=sees_all)[0]


def confirm_directive(
    session: Session, *, settings: Settings, current_user: AuthUserPublic, directive_id: str
) -> DirectiveItem:
    """Confirm for every store of this account that has not confirmed yet. Confirming again changes nothing."""
    ns, scope, sees_all = _reader(session, settings=settings, user=current_user)
    directive = _get_visible(session, base=_visible(ns, scope, sees_all), directive_id=directive_id)
    if sees_all:
        raise RolePermissionDeniedError("Chính sách này do quản lý cơ sở xác nhận.")
    waiting = list(
        session.scalars(
            select(MsgPolicyDirectiveTarget)
            .where(
                MsgPolicyDirectiveTarget.directive_id == directive.id,
                MsgPolicyDirectiveTarget.location_id.in_(list(scope.allowed_location_ids)),
                MsgPolicyDirectiveTarget.acknowledged_at.is_(None),
            )
            .with_for_update()
        )
    )
    if waiting:
        now = datetime.now(timezone.utc)
        for target in waiting:
            target.acknowledged_at = now
            target.acknowledged_by_user_id = current_user.id
        # Progress goes to head office and to this store only: the channel of the store, never the chain-wide one
        for target in waiting:
            store = session.get(OrgLocation, target.location_id)
            channel = ensure_policy_channel(session, ns=ns, store=store)
            record_realtime_event_in_tx(
                session,
                source_namespace=ns,
                conversation_id=channel.id,
                event_type="POLICY_CONFIRMED",
                actor_user_id=current_user.id,
                payload={"directive_id": directive.public_id},
            )
        record_central_audit_event_safe(
            session,
            source_namespace=ns,
            event_domain="OPERATIONS",
            event_action="POLICY_DIRECTIVE_CONFIRMED",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            location_id=waiting[0].location_id if len(waiting) == 1 else None,
            target_type="POLICY_DIRECTIVE",
            target_id=directive.directive_code,
            summary_vi=f"{current_user.display_name} xác nhận đã nhận {directive.directive_code}.",
        )
        session.commit()
        notify_messaging_subscribers()
    return _to_items(session, [directive], user=current_user, scope=scope, sees_all=sees_all)[0]


def unconfirmed_directives(
    session: Session, *, ns: str, current_user: AuthUserPublic, scope: UserLocationScope, limit: int = 5
) -> tuple[int, list[MsgPolicyDirective]]:
    """(how many wait for this account to confirm, the newest few). Head office confirms nothing, so it gets zero."""
    sees_all = _is_head_office(current_user) and (scope.has_all_access or not scope.enforced)
    if sees_all or CONFIRM_PERMISSION not in current_user.permissions or not scope.allowed_location_ids:
        return 0, []
    where = (_visible(ns, scope, sees_all), _unconfirmed(scope, sees_all))
    total = int(session.scalar(select(func.count(MsgPolicyDirective.id)).where(*where)) or 0)
    newest = list(
        session.scalars(
            select(MsgPolicyDirective).where(*where).order_by(MsgPolicyDirective.issued_at.desc()).limit(limit)
        )
    )
    return total, newest
