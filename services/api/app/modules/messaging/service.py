"""Core business service for Internal Messaging: conversations, messages, access control, attachments, work links & post-commit notifications."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import secrets
from typing import Any

from fastapi import status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError, LocationAccessDeniedError, RolePermissionDeniedError
from app.db.session import session_scope
from app.modules.alerts.models import AlertOperationalTask, AlertOperationalTaskEvent
from app.modules.analytics.models import ReportExportRun
from app.modules.audit.writer import record_central_audit_event_safe
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.messaging.attachments import (
    cleanup_orphaned_attachments,
    resolve_safe_storage_path,
    store_validated_attachment,
)
from app.modules.messaging.business_cards import resolve_business_card_for_viewer
from app.modules.messaging.models import (
    MsgAttachment,
    MsgConversation,
    MsgMessage,
    MsgMessageHiddenUser,
    MsgParticipant,
    MsgPin,
    MsgReaction,
    MsgRealtimeEvent,
    MsgUserPresence,
)
from app.modules.messaging.realtime import (
    notify_messaging_subscribers,
    record_realtime_event_in_tx,
)
from app.modules.messaging.schemas import (
    ALLOWED_ATTACHMENT_EXTENSIONS,
    AttachmentItem,
    BusinessCardSummary,
    ConversationListResponse,
    ConversationMediaResponse,
    ConversationSummaryItem,
    CreateDirectConversationRequest,
    CreateGroupConversationRequest,
    CreateWorkFromMessageRequest,
    CreateWorkFromMessageResponse,
    DirectoryListResponse,
    DirectoryUserItem,
    EDIT_WINDOW_MINUTES,
    EditMessageRequest,
    ForwardMessageRequest,
    MAX_ATTACHMENT_BYTES,
    MAX_FILES_PER_MESSAGE,
    MAX_TOTAL_MESSAGE_BYTES,
    ManageMembersRequest,
    MarkDeliveredRequest,
    MarkReadRequest,
    MessageItem,
    MessageListResponse,
    MessagingPolicyResponse,
    OpenWorkThreadRequest,
    PRESENCE_ONLINE_TIMEOUT_SECONDS,
    ParticipantItem,
    PresenceHeartbeatResponse,
    RECALL_WINDOW_HOURS,
    ReactionSummaryItem,
    ReactionToggleRequest,
    ReplyPreviewItem,
    SendMessageRequest,
    ShareReportToConversationRequest,
    TYPING_TIMEOUT_SECONDS,
    TypingPingRequest,
    UpdateConversationPrefsRequest,
    WorkEntityType,
)
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.branch_ops_models import (
    BranchDailyClosing,
    BranchOperationalRequest,
)
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.sales.profiles import resolve_sales_source_profile

_ROLE_LABELS_VI: dict[str, str] = {
    "admin": "Chủ doanh nghiệp / Quản trị",
    "manager": "Điều phối vận hành",
    "branch_manager": "Quản lý cửa hàng",
    "branch_staff": "Nhân viên cửa hàng",
    "analyst": "Chuyên viên phân tích",
    "viewer": "Người xem",
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _is_coordinator(user: AuthUserPublic | AuthUser) -> bool:
    return user.role == "admin" or (
        user.role == "manager" and getattr(user, "location_access_mode", "ALL_LOCATIONS") == "ALL_LOCATIONS"
    )


def _latest_event_id(session: Session, source_namespace: str) -> int:
    val = session.scalar(
        select(func.coalesce(func.max(MsgRealtimeEvent.id), 0)).where(
            MsgRealtimeEvent.source_namespace == source_namespace
        )
    )
    return int(val or 0)


def _require_conversation_membership(
    session: Session,
    *,
    source_namespace: str,
    conversation_public_id: str,
    user_id: int,
) -> tuple[MsgConversation, MsgParticipant]:
    conv = session.scalar(
        select(MsgConversation).where(
            MsgConversation.source_namespace == source_namespace,
            MsgConversation.public_id == conversation_public_id,
        )
    )
    if conv is None:
        raise AppServiceError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="CONVERSATION_NOT_FOUND",
            message="Không tìm thấy hội thoại yêu cầu.",
        )
    part = session.scalar(
        select(MsgParticipant).where(
            MsgParticipant.conversation_id == conv.id,
            MsgParticipant.user_id == user_id,
            MsgParticipant.is_active.is_(True),
        )
    )
    if part is None:
        raise AppServiceError(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="CONVERSATION_ACCESS_DENIED",
            message="Bạn không phải thành viên đang hoạt động của hội thoại này.",
        )
    return conv, part


def _load_user_locations_map(
    session: Session,
    *,
    source_namespace: str,
    user_ids: set[int],
) -> dict[int, list[OrgLocation]]:
    if not user_ids:
        return {}
    rows = session.execute(
        select(UserLocationMembership.user_id, OrgLocation)
        .join(OrgLocation, OrgLocation.id == UserLocationMembership.location_id)
        .where(
            UserLocationMembership.source_namespace == source_namespace,
            UserLocationMembership.is_active.is_(True),
            UserLocationMembership.user_id.in_(user_ids),
            OrgLocation.is_system_unknown.is_(False),
        )
        .order_by(OrgLocation.location_name.asc())
    ).all()
    out: dict[int, list[OrgLocation]] = {}
    for uid, loc in rows:
        out.setdefault(int(uid), []).append(loc)
    return out


def _load_presence_map(
    session: Session,
    *,
    user_ids: set[int],
) -> dict[int, MsgUserPresence]:
    if not user_ids:
        return {}
    rows = session.scalars(
        select(MsgUserPresence).where(MsgUserPresence.user_id.in_(user_ids))
    ).all()
    return {r.user_id: r for r in rows}


def _is_online(presence: MsgUserPresence | None, now: datetime) -> bool:
    if presence is None or presence.last_seen_at is None:
        return False
    seen = presence.last_seen_at
    if seen.tzinfo is None:
        seen = seen.replace(tzinfo=timezone.utc)
    return (now - seen).total_seconds() <= PRESENCE_ONLINE_TIMEOUT_SECONDS


def _is_typing_in(presence: MsgUserPresence | None, conv_id: int, now: datetime) -> bool:
    if presence is None or presence.typing_conversation_id != conv_id or presence.typing_until is None:
        return False
    until = presence.typing_until
    if until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    return until > now


def _build_work_href(work_type: str | None, work_id: str | None) -> str | None:
    if not work_type or not work_id:
        return None
    if work_type == "BRANCH_REQUEST":
        return f"/ops?tab=requests&request_id={work_id}"
    if work_type == "DAILY_CLOSING":
        return f"/ops?tab=closings&closing_id={work_id}"
    if work_type == "INVENTORY_ITEM":
        return f"/products?q={work_id}"
    if work_type == "REPORT":
        return "/reports"
    if work_type == "TASK":
        return "/decisions"
    return None


def _build_conversation_summary(
    session: Session,
    *,
    conv: MsgConversation,
    my_part: MsgParticipant,
    all_parts: list[MsgParticipant],
    users_by_id: dict[int, AuthUser],
    presence_by_uid: dict[int, MsgUserPresence],
    locs_by_id: dict[int, OrgLocation],
    user_locs_map: dict[int, list[OrgLocation]],
    current_user: AuthUserPublic,
    now: datetime,
) -> ConversationSummaryItem:
    active_parts = [p for p in all_parts if p.is_active]
    loc = locs_by_id.get(conv.location_id) if conv.location_id else None

    peer_user: AuthUser | None = None
    peer_online = False
    peer_last_seen: datetime | None = None
    if conv.conversation_type == "DIRECT":
        other_part = next((p for p in active_parts if p.user_id != current_user.id), None)
        if other_part is not None:
            peer_user = users_by_id.get(other_part.user_id)
            p_pres = presence_by_uid.get(other_part.user_id)
            peer_online = _is_online(p_pres, now)
            peer_last_seen = p_pres.last_seen_at if p_pres else None

    title = conv.title or ""
    subtitle: str | None = None
    if conv.conversation_type == "DIRECT" and peer_user is not None:
        title = peer_user.display_name
        peer_locs = [l.location_name for l in user_locs_map.get(peer_user.id, [])]
        role_txt = _ROLE_LABELS_VI.get(peer_user.role, peer_user.role)
        subtitle = f"{role_txt} · {', '.join(peer_locs)}" if peer_locs else role_txt
    elif conv.conversation_type == "STORE_GROUP":
        title = title or (f"Nhóm {loc.location_name}" if loc else "Nhóm cửa hàng")
        subtitle = loc.location_name if loc else "Nhóm cửa hàng"
    elif conv.conversation_type == "EXEC_GROUP":
        title = title or "Nhóm điều hành"
        subtitle = f"Nhóm điều hành · {len(active_parts)} thành viên"
    elif conv.conversation_type == "WORK_THREAD":
        title = title or f"Trao đổi công việc ({conv.work_entity_id or ''})"
        subtitle = loc.location_name if loc else "Luồng trao đổi công việc"
    elif conv.conversation_type == "ANNOUNCEMENT":
        title = title or "Thông báo nội bộ"
        subtitle = f"Kênh thông báo · {len(active_parts)} người nhận"

    effective_floor = max(int(my_part.visible_from_seq), int(my_part.last_read_seq))
    unread_count = max(0, int(conv.last_seq) - effective_floor)

    typing_names: list[str] = []
    participant_items: list[ParticipantItem] = []
    ack_total = 0
    ack_done = 0
    for p in active_parts:
        u = users_by_id.get(p.user_id)
        if u is None:
            continue
        pres = presence_by_uid.get(p.user_id)
        typing_here = p.user_id != current_user.id and _is_typing_in(pres, conv.id, now)
        if typing_here:
            typing_names.append(u.display_name)
        if conv.conversation_type == "ANNOUNCEMENT" and p.member_role == "READ_ONLY":
            ack_total += 1
            if conv.last_seq > 0 and p.announcement_ack_seq >= conv.last_seq:
                ack_done += 1
        participant_items.append(
            ParticipantItem(
                user_id=u.id,
                username=u.username,
                display_name=u.display_name,
                role=u.role,
                member_role=p.member_role,  # type: ignore[arg-type]
                is_active=p.is_active,
                is_online=_is_online(pres, now),
                last_seen_at=pres.last_seen_at if pres else None,
                is_typing=typing_here,
                last_read_seq=int(p.last_read_seq),
                last_delivered_seq=int(p.last_delivered_seq),
                announcement_ack_seq=int(p.announcement_ack_seq),
                announcement_ack_at=p.announcement_ack_at,
                location_names=[l.location_name for l in user_locs_map.get(u.id, [])],
            )
        )

    can_send = True
    if conv.conversation_type == "ANNOUNCEMENT":
        can_send = (
            my_part.member_role in ("OWNER", "ADMIN")
            and "messages:broadcast" in current_user.permissions
        )
    elif my_part.member_role == "READ_ONLY":
        can_send = False

    can_manage_members = (
        conv.conversation_type in ("STORE_GROUP", "EXEC_GROUP", "ANNOUNCEMENT")
        and my_part.member_role in ("OWNER", "ADMIN")
        and "messages:manage_groups" in current_user.permissions
    )

    requires_ack = (
        conv.conversation_type == "ANNOUNCEMENT"
        and my_part.member_role == "READ_ONLY"
        and conv.last_seq > 0
    )
    my_acked = requires_ack and my_part.announcement_ack_seq >= conv.last_seq

    return ConversationSummaryItem(
        conversation_id=conv.public_id,
        conversation_type=conv.conversation_type,  # type: ignore[arg-type]
        title=title,
        subtitle=subtitle,
        description=conv.description,
        location_id=loc.public_id if loc else None,
        location_name=loc.location_name if loc else None,
        work_entity_type=conv.work_entity_type,  # type: ignore[arg-type]
        work_entity_id=conv.work_entity_id,
        work_entity_href=_build_work_href(conv.work_entity_type, conv.work_entity_id),
        last_seq=int(conv.last_seq),
        last_message_at=conv.last_message_at,
        last_message_preview=conv.last_message_preview,
        unread_count=unread_count,
        is_pinned=bool(my_part.is_pinned),
        is_muted=bool(my_part.is_muted),
        my_member_role=my_part.member_role,  # type: ignore[arg-type]
        can_send=can_send,
        can_manage_members=can_manage_members,
        requires_announcement_ack=requires_ack,
        my_announcement_acked=my_acked,
        announcement_acked_count=ack_done,
        announcement_total_recipients=ack_total,
        participant_count=len(active_parts),
        peer_user_id=peer_user.id if peer_user else None,
        peer_online=peer_online,
        peer_last_seen_at=peer_last_seen,
        typing_display_names=typing_names,
        participants=participant_items,
    )


def _attachment_to_item(
    att: MsgAttachment,
    users_by_id: dict[int, AuthUser],
) -> AttachmentItem:
    uploader = users_by_id.get(att.uploaded_by_user_id) if att.uploaded_by_user_id else None
    return AttachmentItem(
        attachment_id=att.public_id,
        original_filename=att.original_filename,
        detected_mime=att.detected_mime,
        file_kind=att.file_kind,  # type: ignore[arg-type]
        size_bytes=int(att.size_bytes),
        image_width=att.image_width,
        image_height=att.image_height,
        has_thumbnail=bool(att.thumbnail_relpath),
        download_url=f"/api/v1/messages/attachments/{att.public_id}/download",
        thumbnail_url=(
            f"/api/v1/messages/attachments/{att.public_id}/thumbnail"
            if att.thumbnail_relpath
            else None
        ),
        uploaded_by_display_name=uploader.display_name if uploader else None,
        created_at=att.created_at,
    )


def _hydrate_messages(
    session: Session,
    *,
    source_namespace: str,
    conv: MsgConversation,
    messages: list[MsgMessage],
    active_parts: list[MsgParticipant],
    current_user: AuthUserPublic,
    scope: UserLocationScope,
) -> list[MessageItem]:
    if not messages:
        return []
    now = _utc_now()
    msg_ids = [m.id for m in messages]
    reply_ids = {m.reply_to_message_id for m in messages if m.reply_to_message_id}
    fwd_ids = {m.forwarded_from_message_id for m in messages if m.forwarded_from_message_id}

    reply_rows_by_id: dict[int, MsgMessage] = {}
    if reply_ids:
        for r in session.scalars(select(MsgMessage).where(MsgMessage.id.in_(reply_ids))):
            reply_rows_by_id[r.id] = r

    fwd_public_by_id: dict[int, str] = {}
    if fwd_ids:
        for fid, fpub in session.execute(
            select(MsgMessage.id, MsgMessage.public_id).where(MsgMessage.id.in_(fwd_ids))
        ):
            fwd_public_by_id[int(fid)] = str(fpub)

    att_rows = list(
        session.scalars(
            select(MsgAttachment)
            .where(
                MsgAttachment.message_id.in_(msg_ids | reply_ids if isinstance(msg_ids, set) else set(msg_ids) | reply_ids),
                MsgAttachment.status == "ATTACHED",
            )
            .order_by(MsgAttachment.id.asc())
        )
    )
    att_by_msg: dict[int, list[MsgAttachment]] = {}
    for a in att_rows:
        if a.message_id is not None:
            att_by_msg.setdefault(a.message_id, []).append(a)

    rx_rows = list(
        session.scalars(
            select(MsgReaction)
            .where(MsgReaction.message_id.in_(msg_ids))
            .order_by(MsgReaction.id.asc())
        )
    )
    rx_by_msg: dict[int, list[MsgReaction]] = {}
    for rx in rx_rows:
        rx_by_msg.setdefault(rx.message_id, []).append(rx)

    pinned_ids = set(
        session.scalars(
            select(MsgPin.message_id).where(
                MsgPin.conversation_id == conv.id,
                MsgPin.message_id.in_(msg_ids),
            )
        )
    )

    user_ids: set[int] = set()
    for m in messages:
        if m.sender_user_id:
            user_ids.add(m.sender_user_id)
    for r in reply_rows_by_id.values():
        if r.sender_user_id:
            user_ids.add(r.sender_user_id)
    for rx in rx_rows:
        user_ids.add(rx.user_id)
    for a in att_rows:
        if a.uploaded_by_user_id:
            user_ids.add(a.uploaded_by_user_id)
    users_by_id = (
        {
            u.id: u
            for u in session.scalars(select(AuthUser).where(AuthUser.id.in_(user_ids)))
        }
        if user_ids
        else {}
    )

    other_parts = [p for p in active_parts if p.user_id != current_user.id]

    out: list[MessageItem] = []
    for m in messages:
        sender = users_by_id.get(m.sender_user_id) if m.sender_user_id else None
        is_recalled = m.recalled_at is not None

        # Reply preview
        reply_item: ReplyPreviewItem | None = None
        if m.reply_to_message_id and m.reply_to_message_id in reply_rows_by_id:
            rm = reply_rows_by_id[m.reply_to_message_id]
            rsender = users_by_id.get(rm.sender_user_id) if rm.sender_user_id else None
            r_recalled = rm.recalled_at is not None
            r_atts = att_by_msg.get(rm.id, [])
            excerpt = (
                "Tin nhắn đã được thu hồi"
                if r_recalled
                else (
                    (rm.body_text or "")[:120]
                    or (f"[{len(r_atts)} tệp đính kèm]" if r_atts else "[Thẻ nghiệp vụ]")
                )
            )
            reply_item = ReplyPreviewItem(
                message_id=rm.public_id,
                seq=int(rm.seq),
                sender_display_name=rsender.display_name if rsender else "Hệ thống",
                body_excerpt=excerpt,
                is_recalled=r_recalled,
                has_attachments=bool(r_atts) and not r_recalled,
            )

        # Reactions summary
        rx_grouped: dict[str, list[MsgReaction]] = {}
        for rx in rx_by_msg.get(m.id, []):
            rx_grouped.setdefault(rx.emoji, []).append(rx)
        reactions = [
            ReactionSummaryItem(
                emoji=em,
                count=len(rlist),
                reacted_by_me=any(r.user_id == current_user.id for r in rlist),
                reactor_names=[
                    users_by_id[r.user_id].display_name
                    for r in rlist
                    if r.user_id in users_by_id
                ][:10],
            )
            for em, rlist in rx_grouped.items()
        ]

        # Live permission-checked business card (never exposed if recalled)
        card: BusinessCardSummary | None = None
        if not is_recalled and m.business_card_json:
            try:
                ref = json.loads(m.business_card_json)
                if isinstance(ref, dict) and ref.get("card_type") and ref.get("entity_id"):
                    card = resolve_business_card_for_viewer(
                        session,
                        source_namespace=source_namespace,
                        current_user=current_user,
                        scope=scope,
                        card_type=ref["card_type"],
                        entity_id=str(ref["entity_id"]),
                    )
            except Exception:
                card = None

        # Mentions
        try:
            mentions = [int(x) for x in json.loads(m.mentions_json or "[]") if isinstance(x, int)]
        except Exception:
            mentions = []

        # Delivery & read accuracy (only based on real persisted participant cursors)
        read_by_count = sum(1 for p in other_parts if int(p.last_read_seq) >= int(m.seq))
        delivered_by_count = sum(
            1 for p in other_parts if int(p.last_delivered_seq) >= int(m.seq) or int(p.last_read_seq) >= int(m.seq)
        )
        if read_by_count > 0:
            delivery_state = "READ"
        elif delivered_by_count > 0:
            delivery_state = "DELIVERED"
        else:
            delivery_state = "SAVED"

        created_utc = (
            m.created_at.replace(tzinfo=timezone.utc)
            if m.created_at.tzinfo is None
            else m.created_at
        )
        age_seconds = max(0.0, (now - created_utc).total_seconds())
        is_mine = m.sender_user_id == current_user.id
        can_edit = (
            is_mine
            and not is_recalled
            and m.message_type in ("TEXT", "MEDIA", "ANNOUNCEMENT")
            and bool(m.body_text)
            and age_seconds <= EDIT_WINDOW_MINUTES * 60
        )
        can_recall = (
            is_mine
            and not is_recalled
            and m.message_type != "SYSTEM_EVENT"
            and age_seconds <= RECALL_WINDOW_HOURS * 3600
        )

        msg_attachments = (
            []
            if is_recalled
            else [_attachment_to_item(a, users_by_id) for a in att_by_msg.get(m.id, [])]
        )

        out.append(
            MessageItem(
                message_id=m.public_id,
                conversation_id=conv.public_id,
                seq=int(m.seq),
                sender_user_id=m.sender_user_id,
                sender_username=sender.username if sender else None,
                sender_display_name=(
                    sender.display_name
                    if sender is not None
                    else ("Hệ thống vận hành" if m.message_type == "SYSTEM_EVENT" else "Tài khoản nội bộ")
                ),
                sender_role=sender.role if sender else None,
                message_type=m.message_type,  # type: ignore[arg-type]
                body_text=None if is_recalled else m.body_text,
                client_message_id=m.client_message_id,
                reply_to=reply_item,
                forwarded_from_message_id=(
                    fwd_public_by_id.get(m.forwarded_from_message_id)
                    if m.forwarded_from_message_id
                    else None
                ),
                mentions=mentions,
                attachments=msg_attachments,
                business_card=card,
                reactions=reactions,
                is_pinned=m.id in pinned_ids,
                is_edited=m.edited_at is not None and not is_recalled,
                edited_at=None if is_recalled else m.edited_at,
                is_recalled=is_recalled,
                recalled_at=m.recalled_at,
                can_edit=can_edit,
                can_recall=can_recall,
                delivery_state=delivery_state,  # type: ignore[arg-type]
                read_by_count=read_by_count,
                created_at=m.created_at,
            )
        )
    return out


# ---------------------------------------------------------------------------
# Public Service Operations
# ---------------------------------------------------------------------------


def get_messaging_policy() -> MessagingPolicyResponse:
    return MessagingPolicyResponse(
        max_file_bytes=MAX_ATTACHMENT_BYTES,
        max_files_per_send=MAX_FILES_PER_MESSAGE,
        max_total_bytes_per_send=MAX_TOTAL_MESSAGE_BYTES,
        allowed_extensions=list(ALLOWED_ATTACHMENT_EXTENSIONS),
        edit_window_minutes=EDIT_WINDOW_MINUTES,
        recall_window_hours=RECALL_WINDOW_HOURS,
        presence_online_timeout_seconds=PRESENCE_ONLINE_TIMEOUT_SECONDS,
        typing_timeout_seconds=TYPING_TIMEOUT_SECONDS,
        new_member_history_policy="FROM_JOIN_TIME",
        antivirus_scanning_enabled=False,
        end_to_end_encrypted=False,
        protection_summary_vi=(
            "Trao đổi nội bộ được bảo vệ bằng kết nối HTTPS/TLS, phiên xác thực HttpOnly, "
            "kiểm tra quyền thành viên trên từng tin nhắn/tệp đính kèm và lưu tệp ngoài thư mục công khai. "
            "Hệ thống chưa triển khai mã hóa đầu cuối (E2EE) và chưa gắn bộ quét virus tự động."
        ),
    )


def list_messaging_directory(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> DirectoryListResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    all_users = list(
        session.scalars(
            select(AuthUser)
            .where(AuthUser.is_active.is_(True), AuthUser.id != current_user.id)
            .order_by(AuthUser.display_name.asc(), AuthUser.id.asc())
        )
    )
    user_ids = {u.id for u in all_users}
    user_locs = _load_user_locations_map(session, source_namespace=ns, user_ids=user_ids)
    pres_map = _load_presence_map(session, user_ids=user_ids)
    now = _utc_now()

    # For scoped users: show coordinators (ALL_LOCATIONS) + members of their own branch(es)
    my_loc_ids = set(scope.allowed_location_ids)
    items: list[DirectoryUserItem] = []
    for u in all_users:
        u_locs = user_locs.get(u.id, [])
        u_loc_ids = {l.id for l in u_locs}
        if scope.enforced and not scope.has_all_access:
            is_coord = _is_coordinator(u)
            shares_branch = bool(my_loc_ids and u_loc_ids.intersection(my_loc_ids))
            if not is_coord and not shares_branch:
                continue
        pres = pres_map.get(u.id)
        items.append(
            DirectoryUserItem(
                user_id=u.id,
                username=u.username,
                display_name=u.display_name,
                role=u.role,
                role_label_vi=_ROLE_LABELS_VI.get(u.role, u.role),
                location_access_mode=u.location_access_mode,
                location_ids=[l.public_id for l in u_locs],
                location_names=[l.location_name for l in u_locs],
                is_online=_is_online(pres, now),
                last_seen_at=pres.last_seen_at if pres else None,
            )
        )
    return DirectoryListResponse(
        items=items,
        can_broadcast="messages:broadcast" in current_user.permissions,
        can_manage_groups="messages:manage_groups" in current_user.permissions,
    )


def record_presence_heartbeat(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> PresenceHeartbeatResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    now = _utc_now()
    row = session.get(MsgUserPresence, current_user.id)
    if row is None:
        row = MsgUserPresence(
            user_id=current_user.id,
            source_namespace=ns,
            last_seen_at=now,
        )
        session.add(row)
    else:
        row.source_namespace = ns
        row.last_seen_at = now
    session.commit()
    return PresenceHeartbeatResponse(ok=True, server_time=now)


def ping_typing_state(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    conversation_id: str,
    payload: TypingPingRequest,
) -> PresenceHeartbeatResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    conv, _ = _require_conversation_membership(
        session,
        source_namespace=ns,
        conversation_public_id=conversation_id,
        user_id=current_user.id,
    )
    now = _utc_now()
    row = session.get(MsgUserPresence, current_user.id)
    if row is None:
        row = MsgUserPresence(
            user_id=current_user.id,
            source_namespace=ns,
            last_seen_at=now,
        )
        session.add(row)
    row.last_seen_at = now
    if payload.is_typing:
        row.typing_conversation_id = conv.id
        row.typing_until = now + timedelta(seconds=TYPING_TIMEOUT_SECONDS)
    else:
        row.typing_conversation_id = None
        row.typing_until = None
    record_realtime_event_in_tx(
        session,
        source_namespace=ns,
        conversation_id=conv.id,
        event_type="TYPING",
        actor_user_id=current_user.id,
        payload={
            "conversation_id": conv.public_id,
            "user_id": current_user.id,
            "display_name": current_user.display_name,
            "is_typing": payload.is_typing,
            "expires_at": row.typing_until.isoformat() if row.typing_until else None,
        },
    )
    session.commit()
    notify_messaging_subscribers()
    return PresenceHeartbeatResponse(ok=True, server_time=now)


def list_conversations(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    conversation_type: str | None = None,
    q: str | None = None,
    unread_only: bool = False,
    limit: int = 50,
) -> ConversationListResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    now = _utc_now()

    my_parts = list(
        session.scalars(
            select(MsgParticipant)
            .join(MsgConversation, MsgConversation.id == MsgParticipant.conversation_id)
            .where(
                MsgConversation.source_namespace == ns,
                MsgConversation.is_archived.is_(False),
                MsgConversation.channel_key.is_(None),
                MsgParticipant.user_id == current_user.id,
                MsgParticipant.is_active.is_(True),
            )
        )
    )
    if not my_parts:
        return ConversationListResponse(
            items=[],
            total_unread_messages=0,
            unread_conversations_count=0,
            unacked_announcements_count=0,
            latest_event_id=_latest_event_id(session, ns),
        )

    conv_ids = [p.conversation_id for p in my_parts]
    my_part_by_conv = {p.conversation_id: p for p in my_parts}
    convs = list(
        session.scalars(
            select(MsgConversation)
            .where(MsgConversation.id.in_(conv_ids))
            .order_by(
                MsgConversation.last_message_at.desc().nullslast(),
                MsgConversation.updated_at.desc(),
                MsgConversation.id.desc(),
            )
        )
    )
    all_parts_rows = list(
        session.scalars(
            select(MsgParticipant).where(MsgParticipant.conversation_id.in_(conv_ids))
        )
    )
    parts_by_conv: dict[int, list[MsgParticipant]] = {}
    all_uids: set[int] = set()
    for p in all_parts_rows:
        parts_by_conv.setdefault(p.conversation_id, []).append(p)
        all_uids.add(p.user_id)

    users_by_id = {
        u.id: u
        for u in session.scalars(select(AuthUser).where(AuthUser.id.in_(all_uids)))
    }
    loc_ids = {c.location_id for c in convs if c.location_id}
    locs_by_id = (
        {
            l.id: l
            for l in session.scalars(select(OrgLocation).where(OrgLocation.id.in_(loc_ids)))
        }
        if loc_ids
        else {}
    )
    user_locs_map = _load_user_locations_map(session, source_namespace=ns, user_ids=all_uids)
    pres_map = _load_presence_map(session, user_ids=all_uids)

    summaries: list[ConversationSummaryItem] = []
    total_unread = 0
    unread_convs = 0
    unacked_ann = 0
    for c in convs:
        s = _build_conversation_summary(
            session,
            conv=c,
            my_part=my_part_by_conv[c.id],
            all_parts=parts_by_conv.get(c.id, []),
            users_by_id=users_by_id,
            presence_by_uid=pres_map,
            locs_by_id=locs_by_id,
            user_locs_map=user_locs_map,
            current_user=current_user,
            now=now,
        )
        total_unread += s.unread_count
        if s.unread_count > 0:
            unread_convs += 1
        if s.requires_announcement_ack and not s.my_announcement_acked:
            unacked_ann += 1
        summaries.append(s)

    # Filter after accurate unread counts across user's whole inbox
    filtered = summaries
    if conversation_type and conversation_type != "ALL":
        filtered = [s for s in filtered if s.conversation_type == conversation_type]
    if unread_only:
        filtered = [s for s in filtered if s.unread_count > 0 or (s.requires_announcement_ack and not s.my_announcement_acked)]
    if q and q.strip():
        needle = q.strip().lower()
        filtered = [
            s
            for s in filtered
            if needle in s.title.lower()
            or (s.subtitle and needle in s.subtitle.lower())
            or (s.last_message_preview and needle in s.last_message_preview.lower())
        ]

    # Sort pinned first, then most recent activity
    filtered.sort(
        key=lambda item: (
            not item.is_pinned,
            -(item.last_message_at.timestamp() if item.last_message_at else 0.0),
        )
    )

    return ConversationListResponse(
        items=filtered[:limit],
        total_unread_messages=total_unread,
        unread_conversations_count=unread_convs,
        unacked_announcements_count=unacked_ann,
        latest_event_id=_latest_event_id(session, ns),
    )


def _load_single_summary(
    session: Session,
    *,
    source_namespace: str,
    conv: MsgConversation,
    my_part: MsgParticipant,
    current_user: AuthUserPublic,
) -> ConversationSummaryItem:
    now = _utc_now()
    all_parts = list(
        session.scalars(
            select(MsgParticipant).where(MsgParticipant.conversation_id == conv.id)
        )
    )
    uids = {p.user_id for p in all_parts}
    users_by_id = {
        u.id: u for u in session.scalars(select(AuthUser).where(AuthUser.id.in_(uids)))
    }
    locs_by_id = {}
    if conv.location_id:
        loc = session.get(OrgLocation, conv.location_id)
        if loc:
            locs_by_id[loc.id] = loc
    user_locs_map = _load_user_locations_map(session, source_namespace=source_namespace, user_ids=uids)
    pres_map = _load_presence_map(session, user_ids=uids)
    return _build_conversation_summary(
        session,
        conv=conv,
        my_part=my_part,
        all_parts=all_parts,
        users_by_id=users_by_id,
        presence_by_uid=pres_map,
        locs_by_id=locs_by_id,
        user_locs_map=user_locs_map,
        current_user=current_user,
        now=now,
    )


def create_direct_conversation(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateDirectConversationRequest,
) -> ConversationSummaryItem:
    if payload.target_user_id == current_user.id:
        raise AppServiceError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="CANNOT_CHAT_SELF",
            message="Vui lòng chọn một đồng nghiệp hoặc quản lý khác để bắt đầu trao đổi.",
        )
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    target = session.get(AuthUser, payload.target_user_id)
    if target is None or not target.is_active:
        raise AppServiceError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="USER_NOT_FOUND",
            message="Không tìm thấy người nhận đang hoạt động.",
        )

    # Scoped users can only direct-message coordinators or colleagues in their own branch(es)
    if scope.enforced and not scope.has_all_access and not _is_coordinator(target):
        target_locs = {
            l.id
            for l in _load_user_locations_map(
                session, source_namespace=ns, user_ids={target.id}
            ).get(target.id, [])
        }
        if not target_locs.intersection(set(scope.allowed_location_ids)):
            raise LocationAccessDeniedError(
                "Bạn chỉ có thể nhắn trực tiếp với cấp điều phối hoặc thành viên thuộc cửa hàng của mình."
            )

    u_lo, u_hi = sorted((current_user.id, target.id))
    pair_key = f"{u_lo}:{u_hi}"
    existing = session.scalar(
        select(MsgConversation).where(
            MsgConversation.source_namespace == ns,
            MsgConversation.direct_pair_key == pair_key,
        )
    )
    now = _utc_now()
    if existing is not None:
        my_part = session.scalar(
            select(MsgParticipant).where(
                MsgParticipant.conversation_id == existing.id,
                MsgParticipant.user_id == current_user.id,
            )
        )
        if my_part is None or not my_part.is_active:
            raise AppServiceError(
                status_code=status.HTTP_403_FORBIDDEN,
                error_code="CONVERSATION_ACCESS_DENIED",
                message="Không thể mở lại hội thoại này.",
            )
        return _load_single_summary(
            session,
            source_namespace=ns,
            conv=existing,
            my_part=my_part,
            current_user=current_user,
        )

    conv = MsgConversation(
        public_id=_gen_id("mconv"),
        source_namespace=ns,
        conversation_type="DIRECT",
        direct_pair_key=pair_key,
        created_by_user_id=current_user.id,
        last_seq=0,
        created_at=now,
        updated_at=now,
    )
    session.add(conv)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        existing_retry = session.scalar(
            select(MsgConversation).where(
                MsgConversation.source_namespace == ns,
                MsgConversation.direct_pair_key == pair_key,
            )
        )
        assert existing_retry is not None
        my_part_retry = session.scalar(
            select(MsgParticipant).where(
                MsgParticipant.conversation_id == existing_retry.id,
                MsgParticipant.user_id == current_user.id,
            )
        )
        assert my_part_retry is not None
        return _load_single_summary(
            session,
            source_namespace=ns,
            conv=existing_retry,
            my_part=my_part_retry,
            current_user=current_user,
        )

    p1 = MsgParticipant(
        conversation_id=conv.id,
        user_id=current_user.id,
        member_role="MEMBER",
        is_active=True,
        visible_from_seq=0,
        added_by_user_id=current_user.id,
        joined_at=now,
        updated_at=now,
    )
    p2 = MsgParticipant(
        conversation_id=conv.id,
        user_id=target.id,
        member_role="MEMBER",
        is_active=True,
        visible_from_seq=0,
        added_by_user_id=current_user.id,
        joined_at=now,
        updated_at=now,
    )
    session.add_all([p1, p2])
    record_realtime_event_in_tx(
        session,
        source_namespace=ns,
        conversation_id=conv.id,
        event_type="CONVERSATION_UPDATED",
        actor_user_id=current_user.id,
        payload={"conversation_id": conv.public_id, "conversation_type": "DIRECT"},
    )
    session.commit()
    notify_messaging_subscribers()
    return _load_single_summary(
        session,
        source_namespace=ns,
        conv=conv,
        my_part=p1,
        current_user=current_user,
    )


def create_group_conversation(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateGroupConversationRequest,
) -> ConversationSummaryItem:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )

    if payload.conversation_type == "ANNOUNCEMENT":
        if "messages:broadcast" not in current_user.permissions:
            raise RolePermissionDeniedError("Chỉ chủ doanh nghiệp hoặc người điều phối mới có quyền tạo kênh Thông báo.")
    elif payload.conversation_type == "EXEC_GROUP":
        if "messages:manage_groups" not in current_user.permissions or (scope.enforced and not scope.has_all_access):
            raise RolePermissionDeniedError("Chỉ cấp điều hành toàn chuỗi mới có quyền tạo Nhóm điều hành.")
    elif payload.conversation_type == "STORE_GROUP":
        if "messages:manage_groups" not in current_user.permissions:
            raise RolePermissionDeniedError("Tài khoản không có quyền tạo nhóm cửa hàng.")

    loc: OrgLocation | None = None
    if payload.conversation_type == "STORE_GROUP":
        if not payload.location_id or not payload.location_id.strip():
            raise AppServiceError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="STORE_GROUP_LOCATION_REQUIRED",
                message="Nhóm cửa hàng cần gắn với một cửa hàng cụ thể.",
            )
        assert_location_id_permitted(scope, payload.location_id.strip())
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == payload.location_id.strip(),
                OrgLocation.is_system_unknown.is_(False),
                OrgLocation.status == "ACTIVE",
            )
        )
        if loc is None:
            raise AppServiceError(
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="LOCATION_NOT_FOUND",
                message="Không tìm thấy cửa hàng đang hoạt động.",
            )
    elif payload.location_id and payload.location_id.strip():
        assert_location_id_permitted(scope, payload.location_id.strip())
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == payload.location_id.strip(),
            )
        )

    member_ids = sorted({uid for uid in payload.member_user_ids if uid != current_user.id})
    member_users = (
        list(
            session.scalars(
                select(AuthUser).where(AuthUser.id.in_(member_ids), AuthUser.is_active.is_(True))
            )
        )
        if member_ids
        else []
    )
    if len(member_users) != len(member_ids):
        raise AppServiceError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="INVALID_MEMBER_IDS",
            message="Danh sách thành viên có tài khoản không tồn tại hoặc đã bị khóa.",
        )

    # Enforce store boundary on STORE_GROUP members: only coordinators or members assigned to that store
    if payload.conversation_type == "STORE_GROUP" and loc is not None and member_users:
        m_locs = _load_user_locations_map(
            session, source_namespace=ns, user_ids={u.id for u in member_users}
        )
        for u in member_users:
            if not _is_coordinator(u):
                u_loc_ids = {l.id for l in m_locs.get(u.id, [])}
                if loc.id not in u_loc_ids:
                    raise LocationAccessDeniedError(
                        f"Tài khoản {u.display_name} không thuộc cửa hàng {loc.location_name}, không thể thêm vào nhóm cửa hàng này."
                    )

    now = _utc_now()
    conv = MsgConversation(
        public_id=_gen_id("mconv"),
        source_namespace=ns,
        conversation_type=payload.conversation_type,
        title=payload.title,
        description=payload.description,
        location_id=loc.id if loc else None,
        created_by_user_id=current_user.id,
        last_seq=0,
        created_at=now,
        updated_at=now,
    )
    session.add(conv)
    session.flush()

    owner_part = MsgParticipant(
        conversation_id=conv.id,
        user_id=current_user.id,
        member_role="OWNER",
        is_active=True,
        visible_from_seq=0,
        added_by_user_id=current_user.id,
        joined_at=now,
        updated_at=now,
    )
    session.add(owner_part)

    default_member_role = "READ_ONLY" if payload.conversation_type == "ANNOUNCEMENT" else "MEMBER"
    for u in member_users:
        role_for_member = (
            "ADMIN"
            if payload.conversation_type == "ANNOUNCEMENT" and _is_coordinator(u)
            else default_member_role
        )
        session.add(
            MsgParticipant(
                conversation_id=conv.id,
                user_id=u.id,
                member_role=role_for_member,
                is_active=True,
                visible_from_seq=0,
                added_by_user_id=current_user.id,
                joined_at=now,
                updated_at=now,
            )
        )

    record_realtime_event_in_tx(
        session,
        source_namespace=ns,
        conversation_id=conv.id,
        event_type="CONVERSATION_UPDATED",
        actor_user_id=current_user.id,
        payload={"conversation_id": conv.public_id, "conversation_type": conv.conversation_type},
    )
    record_central_audit_event_safe(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="MSG_CONVERSATION_CREATED",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        location_id=loc.id if loc else None,
        target_type="MSG_CONVERSATION",
        target_id=conv.public_id,
        outcome="SUCCEEDED",
        summary_vi=f"Tạo hội thoại {payload.conversation_type}: {payload.title} ({len(member_users) + 1} thành viên).",
        details={"conversation_type": payload.conversation_type, "member_count": len(member_users) + 1},
    )
    session.commit()
    notify_messaging_subscribers()
    return _load_single_summary(
        session,
        source_namespace=ns,
        conv=conv,
        my_part=owner_part,
        current_user=current_user,
    )


def deactivate_user_branch_memberships_in_tx(
    session: Session,
    *,
    source_namespace: str,
    user_id: int,
    allowed_location_ids: set[int],
    now: datetime,
) -> int:
    """Deactivate MsgParticipant rows in branch-bound groups, threads and policy channels for removed branches."""
    q = (
        select(MsgParticipant, MsgConversation)
        .join(MsgConversation, MsgConversation.id == MsgParticipant.conversation_id)
        .where(
            MsgConversation.source_namespace == source_namespace,
            MsgConversation.conversation_type.in_(("STORE_GROUP", "WORK_THREAD", "ANNOUNCEMENT")),
            MsgConversation.location_id.is_not(None),
            MsgParticipant.user_id == user_id,
            MsgParticipant.is_active.is_(True),
        )
    )
    removed = 0
    for part, conv in session.execute(q).all():
        if conv.location_id is not None and int(conv.location_id) not in allowed_location_ids:
            part.is_active = False
            part.removed_at = now
            part.updated_at = now
            removed += 1
    return removed


def _assert_report_attachment_download_allowed(
    session: Session,
    *,
    source_namespace: str,
    current_user: AuthUserPublic,
    msg: MsgMessage,
) -> None:
    if not msg.business_card_json:
        return
    forbidden = AppServiceError(
        status_code=status.HTTP_403_FORBIDDEN,
        error_code="REPORT_ATTACHMENT_FORBIDDEN",
        message="Bạn không có quyền tải tệp báo cáo này do giới hạn vai trò hoặc phạm vi chi nhánh.",
    )
    try:
        ref = json.loads(msg.business_card_json)
    except ValueError:
        raise forbidden from None  # it may be a report, and then nobody has checked who may read it
    if not isinstance(ref, dict) or ref.get("card_type") != "REPORT_EXPORT":
        return
    entity_id = str(ref.get("entity_id") or "").strip()
    if not entity_id:
        return
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=source_namespace,
    )
    card = resolve_business_card_for_viewer(
        session,
        source_namespace=source_namespace,
        current_user=current_user,
        scope=scope,
        card_type="REPORT_EXPORT",
        entity_id=entity_id,
    )
    if card.access_status != "ACCESSIBLE":
        raise forbidden


def open_or_create_work_thread(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: OpenWorkThreadRequest,
) -> ConversationSummaryItem:
    """Open (or lazily create) a work-linked thread anchored to a closing, proposal, product, report, or task."""
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )

    card_type_map = {
        "BRANCH_REQUEST": "BRANCH_REQUEST",
        "DAILY_CLOSING": "DAILY_CLOSING",
        "INVENTORY_ITEM": "PRODUCT",
        "REPORT": "REPORT_EXPORT",
        "TASK": "ALERT_TASK",
    }
    card = resolve_business_card_for_viewer(
        session,
        source_namespace=ns,
        current_user=current_user,
        scope=scope,
        card_type=card_type_map[payload.work_entity_type],  # type: ignore[arg-type]
        entity_id=payload.work_entity_id,
    )
    if card.access_status == "NOT_FOUND":
        raise AppServiceError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="WORK_ENTITY_NOT_FOUND",
            message="Không tìm thấy đối tượng công việc để mở hội thoại.",
        )
    if card.access_status == "PERMISSION_DENIED":
        raise LocationAccessDeniedError(card.subtitle or "Bạn không có quyền truy cập đối tượng công việc này.")

    # Resolve location_id and stakeholder user IDs strictly within entity scope
    entity_loc_id: int | None = None
    stakeholder_ids: set[int] = {current_user.id}
    if payload.work_entity_type == "BRANCH_REQUEST":
        req_row = session.scalar(
            select(BranchOperationalRequest).where(
                BranchOperationalRequest.source_namespace == ns,
                BranchOperationalRequest.public_id == payload.work_entity_id,
            )
        )
        if req_row:
            entity_loc_id = req_row.location_id
            for uid in (req_row.requested_by_user_id, req_row.decided_by_user_id, req_row.assigned_to_user_id):
                if uid:
                    stakeholder_ids.add(uid)
    elif payload.work_entity_type == "DAILY_CLOSING":
        cls_row = session.scalar(
            select(BranchDailyClosing).where(
                BranchDailyClosing.source_namespace == ns,
                BranchDailyClosing.public_id == payload.work_entity_id,
            )
        )
        if cls_row:
            entity_loc_id = cls_row.location_id
            for uid in (cls_row.submitted_by_user_id, cls_row.reviewed_by_user_id):
                if uid:
                    stakeholder_ids.add(uid)
    elif payload.work_entity_type == "TASK":
        task_row = session.scalar(
            select(AlertOperationalTask).where(
                AlertOperationalTask.source_namespace == ns,
                AlertOperationalTask.public_id == payload.work_entity_id,
            )
        )
        if task_row:
            if task_row.location_public_id:
                loc_obj = session.scalar(
                    select(OrgLocation).where(
                        OrgLocation.source_namespace == ns,
                        OrgLocation.public_id == task_row.location_public_id,
                    )
                )
                entity_loc_id = loc_obj.id if loc_obj else None
            for uid in (task_row.assignee_user_id, task_row.created_by_user_id):
                if uid:
                    stakeholder_ids.add(uid)

    # Include active coordinators (admin) so owner can follow branch work threads
    coord_ids = set(
        session.scalars(
            select(AuthUser.id).where(
                AuthUser.is_active.is_(True),
                AuthUser.role == "admin",
            )
        )
    )
    stakeholder_ids.update(coord_ids)
    # Include branch managers of that specific store only (never other stores)
    if entity_loc_id is not None:
        bm_ids = set(
            session.scalars(
                select(AuthUser.id)
                .join(UserLocationMembership, UserLocationMembership.user_id == AuthUser.id)
                .where(
                    AuthUser.is_active.is_(True),
                    AuthUser.role == "branch_manager",
                    UserLocationMembership.source_namespace == ns,
                    UserLocationMembership.location_id == entity_loc_id,
                    UserLocationMembership.is_active.is_(True),
                )
            )
        )
        stakeholder_ids.update(bm_ids)

    now = _utc_now()
    existing = session.scalar(
        select(MsgConversation).where(
            MsgConversation.source_namespace == ns,
            MsgConversation.work_entity_type == payload.work_entity_type,
            MsgConversation.work_entity_id == payload.work_entity_id,
        )
    )
    if existing is not None:
        my_part = session.scalar(
            select(MsgParticipant).where(
                MsgParticipant.conversation_id == existing.id,
                MsgParticipant.user_id == current_user.id,
            )
        )
        if my_part is None:
            my_part = MsgParticipant(
                conversation_id=existing.id,
                user_id=current_user.id,
                member_role="MEMBER",
                is_active=True,
                visible_from_seq=existing.last_seq,
                added_by_user_id=current_user.id,
                joined_at=now,
                updated_at=now,
            )
            session.add(my_part)
            session.commit()
        elif not my_part.is_active:
            my_part.is_active = True
            my_part.removed_at = None
            my_part.visible_from_seq = existing.last_seq
            my_part.updated_at = now
            session.commit()
        return _load_single_summary(
            session,
            source_namespace=ns,
            conv=existing,
            my_part=my_part,
            current_user=current_user,
        )

    thread_title = payload.title or f"{card.title}"[:160]
    conv = MsgConversation(
        public_id=_gen_id("mconv"),
        source_namespace=ns,
        conversation_type="WORK_THREAD",
        title=thread_title,
        location_id=entity_loc_id,
        work_entity_type=payload.work_entity_type,
        work_entity_id=payload.work_entity_id,
        created_by_user_id=current_user.id,
        last_seq=1,
        last_message_at=now,
        last_message_preview=f"Mở luồng trao đổi cho {thread_title}"[:240],
        created_at=now,
        updated_at=now,
    )
    session.add(conv)
    session.flush()

    my_part_obj: MsgParticipant | None = None
    for uid in sorted(stakeholder_ids):
        part = MsgParticipant(
            conversation_id=conv.id,
            user_id=uid,
            member_role="OWNER" if uid == current_user.id else "MEMBER",
            is_active=True,
            visible_from_seq=0,
            last_read_seq=1 if uid == current_user.id else 0,
            last_delivered_seq=1 if uid == current_user.id else 0,
            added_by_user_id=current_user.id,
            joined_at=now,
            updated_at=now,
        )
        session.add(part)
        if uid == current_user.id:
            my_part_obj = part

    # Anchor initial business card message inside thread
    init_msg = MsgMessage(
        public_id=_gen_id("mmsg"),
        conversation_id=conv.id,
        seq=1,
        sender_user_id=current_user.id,
        message_type="BUSINESS_CARD",
        body_text=f"Bắt đầu trao đổi về: {thread_title}",
        business_card_json=json.dumps(
            {"card_type": card_type_map[payload.work_entity_type], "entity_id": payload.work_entity_id},
            ensure_ascii=False,
        ),
        created_at=now,
        updated_at=now,
    )
    session.add(init_msg)
    session.flush()
    record_realtime_event_in_tx(
        session,
        source_namespace=ns,
        conversation_id=conv.id,
        event_type="CONVERSATION_UPDATED",
        actor_user_id=current_user.id,
        payload={"conversation_id": conv.public_id, "conversation_type": "WORK_THREAD"},
    )
    session.commit()
    notify_messaging_subscribers()
    assert my_part_obj is not None
    return _load_single_summary(
        session,
        source_namespace=ns,
        conv=conv,
        my_part=my_part_obj,
        current_user=current_user,
    )


def list_conversation_messages(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    conversation_id: str,
    before_seq: int | None = None,
    after_seq: int | None = None,
    q: str | None = None,
    limit: int = 40,
) -> MessageListResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    conv, my_part = _require_conversation_membership(
        session,
        source_namespace=ns,
        conversation_public_id=conversation_id,
        user_id=current_user.id,
    )
    all_parts = list(
        session.scalars(select(MsgParticipant).where(MsgParticipant.conversation_id == conv.id))
    )
    active_parts = [p for p in all_parts if p.is_active]

    hidden_ids_subq = select(MsgMessageHiddenUser.message_id).where(
        MsgMessageHiddenUser.user_id == current_user.id
    )
    conds = [
        MsgMessage.conversation_id == conv.id,
        MsgMessage.seq > int(my_part.visible_from_seq),
        MsgMessage.id.not_in(hidden_ids_subq),
    ]
    if before_seq is not None:
        conds.append(MsgMessage.seq < before_seq)
    if after_seq is not None:
        conds.append(MsgMessage.seq > after_seq)
    if q and q.strip():
        conds.append(MsgMessage.recalled_at.is_(None))
        conds.append(MsgMessage.body_text.ilike(f"%{q.strip()}%"))

    if after_seq is not None:
        rows = list(
            session.scalars(
                select(MsgMessage).where(*conds).order_by(MsgMessage.seq.asc()).limit(limit)
            )
        )
        has_more_older = False
    else:
        fetched = list(
            session.scalars(
                select(MsgMessage).where(*conds).order_by(MsgMessage.seq.desc()).limit(limit + 1)
            )
        )
        has_more_older = len(fetched) > limit
        rows = list(reversed(fetched[:limit]))

    hydrated = _hydrate_messages(
        session,
        source_namespace=ns,
        conv=conv,
        messages=rows,
        active_parts=active_parts,
        current_user=current_user,
        scope=scope,
    )

    pinned_rows = list(
        session.scalars(
            select(MsgMessage)
            .join(MsgPin, MsgPin.message_id == MsgMessage.id)
            .where(
                MsgPin.conversation_id == conv.id,
                MsgMessage.seq > int(my_part.visible_from_seq),
                MsgMessage.recalled_at.is_(None),
            )
            .order_by(MsgPin.pinned_at.desc())
            .limit(10)
        )
    )
    pinned_hydrated = _hydrate_messages(
        session,
        source_namespace=ns,
        conv=conv,
        messages=pinned_rows,
        active_parts=active_parts,
        current_user=current_user,
        scope=scope,
    )

    summary = _load_single_summary(
        session,
        source_namespace=ns,
        conv=conv,
        my_part=my_part,
        current_user=current_user,
    )
    return MessageListResponse(
        conversation=summary,
        items=hydrated,
        pinned_messages=pinned_hydrated,
        has_more_older=has_more_older,
        oldest_seq=hydrated[0].seq if hydrated else None,
        newest_seq=hydrated[-1].seq if hydrated else None,
        latest_event_id=_latest_event_id(session, ns),
    )


def list_conversation_media(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    conversation_id: str,
) -> ConversationMediaResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    conv, my_part = _require_conversation_membership(
        session,
        source_namespace=ns,
        conversation_public_id=conversation_id,
        user_id=current_user.id,
    )
    att_rows = list(
        session.scalars(
            select(MsgAttachment)
            .join(MsgMessage, MsgMessage.id == MsgAttachment.message_id)
            .where(
                MsgAttachment.conversation_id == conv.id,
                MsgAttachment.status == "ATTACHED",
                MsgMessage.seq > int(my_part.visible_from_seq),
                MsgMessage.recalled_at.is_(None),
            )
            .order_by(MsgAttachment.created_at.desc())
            .limit(100)
        )
    )
    uids = {a.uploaded_by_user_id for a in att_rows if a.uploaded_by_user_id}
    users_by_id = (
        {u.id: u for u in session.scalars(select(AuthUser).where(AuthUser.id.in_(uids)))}
        if uids
        else {}
    )
    images = [_attachment_to_item(a, users_by_id) for a in att_rows if a.file_kind == "IMAGE"]
    files = [_attachment_to_item(a, users_by_id) for a in att_rows if a.file_kind != "IMAGE"]

    card_msgs = list(
        session.scalars(
            select(MsgMessage)
            .where(
                MsgMessage.conversation_id == conv.id,
                MsgMessage.seq > int(my_part.visible_from_seq),
                MsgMessage.recalled_at.is_(None),
                MsgMessage.business_card_json.is_not(None),
            )
            .order_by(MsgMessage.seq.desc())
            .limit(30)
        )
    )
    active_parts = list(
        session.scalars(
            select(MsgParticipant).where(
                MsgParticipant.conversation_id == conv.id,
                MsgParticipant.is_active.is_(True),
            )
        )
    )
    cards_hydrated = _hydrate_messages(
        session,
        source_namespace=ns,
        conv=conv,
        messages=card_msgs,
        active_parts=active_parts,
        current_user=current_user,
        scope=scope,
    )
    return ConversationMediaResponse(images=images, files=files, business_cards=cards_hydrated)


def upload_conversation_attachment(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    conversation_id: str,
    original_filename: str,
    raw_bytes: bytes,
) -> AttachmentItem:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    conv, my_part = _require_conversation_membership(
        session,
        source_namespace=ns,
        conversation_public_id=conversation_id,
        user_id=current_user.id,
    )
    if conv.conversation_type == "ANNOUNCEMENT" and (
        my_part.member_role not in ("OWNER", "ADMIN")
        or "messages:broadcast" not in current_user.permissions
    ):
        raise RolePermissionDeniedError("Chỉ người có quyền phát Thông báo mới được đính kèm tệp vào kênh này.")
    if my_part.member_role == "READ_ONLY":
        raise RolePermissionDeniedError("Bạn chỉ có quyền xem trong hội thoại này.")

    # Best-effort orphan cleanup during uploads
    cleanup_orphaned_attachments(session, settings=settings, max_age_minutes=120)

    att = store_validated_attachment(
        session,
        settings=settings,
        current_user=current_user,
        conversation=conv,
        original_filename=original_filename,
        raw_bytes=raw_bytes,
    )
    session.commit()
    session.refresh(att)
    users_by_id = {
        u.id: u for u in session.scalars(select(AuthUser).where(AuthUser.id == current_user.id))
    }
    return _attachment_to_item(att, users_by_id)


def load_attachment_for_download(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    attachment_id: str,
    thumbnail: bool = False,
) -> tuple[Path, str, str]:
    """Authenticate live active membership before serving any attachment or thumbnail."""
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    att = session.scalar(
        select(MsgAttachment).where(
            MsgAttachment.source_namespace == ns,
            MsgAttachment.public_id == attachment_id,
            MsgAttachment.status.in_(("STAGED", "ATTACHED")),
        )
    )
    if att is None or att.conversation_id is None:
        raise AppServiceError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="ATTACHMENT_NOT_FOUND",
            message="Không tìm thấy tệp đính kèm.",
        )

    part = session.scalar(
        select(MsgParticipant).where(
            MsgParticipant.conversation_id == att.conversation_id,
            MsgParticipant.user_id == current_user.id,
            MsgParticipant.is_active.is_(True),
        )
    )
    if part is None:
        raise AppServiceError(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="ATTACHMENT_ACCESS_DENIED",
            message="Bạn không còn quyền truy cập tệp đính kèm của hội thoại này.",
        )

    # Also enforce history floor & recalled check for attached files
    if att.status == "STAGED" and att.uploaded_by_user_id != current_user.id:
        raise AppServiceError(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="ATTACHMENT_ACCESS_DENIED",
            message="Tệp đang ở trạng thái chuẩn bị gửi của người khác.",
        )
    if att.message_id is not None:
        msg = session.get(MsgMessage, att.message_id)
        if msg is None or msg.recalled_at is not None or int(msg.seq) <= int(part.visible_from_seq):
            raise AppServiceError(
                status_code=status.HTTP_403_FORBIDDEN,
                error_code="ATTACHMENT_NOT_VISIBLE",
                message="Tệp không nằm trong phạm vi tin nhắn được phép xem.",
            )
        _assert_report_attachment_download_allowed(
            session,
            source_namespace=ns,
            current_user=current_user,
            msg=msg,
        )

    rel = att.thumbnail_relpath if (thumbnail and att.thumbnail_relpath) else att.storage_relpath
    mime = "image/jpeg" if (thumbnail and att.thumbnail_relpath) else att.detected_mime
    path = resolve_safe_storage_path(settings, rel)
    if not path.is_file():
        raise AppServiceError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="ATTACHMENT_FILE_MISSING",
            message="Tệp lưu trữ hiện không có trên hệ thống.",
        )
    return path, mime, att.original_filename


def send_message(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    conversation_id: str,
    payload: SendMessageRequest,
) -> MessageItem:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    conv, my_part = _require_conversation_membership(
        session,
        source_namespace=ns,
        conversation_public_id=conversation_id,
        user_id=current_user.id,
    )
    if conv.channel_key is not None:
        raise RolePermissionDeniedError("Kênh này chỉ nhận chính sách ban hành từ mục Kế hoạch & Chính sách.")
    if conv.conversation_type == "ANNOUNCEMENT":
        if my_part.member_role not in ("OWNER", "ADMIN") or "messages:broadcast" not in current_user.permissions:
            raise RolePermissionDeniedError("Chỉ người có quyền Thông báo mới được đăng tin vào kênh này.")
    elif my_part.member_role == "READ_ONLY":
        raise RolePermissionDeniedError("Bạn chỉ có quyền đọc trong hội thoại này.")

    # Idempotency check BEFORE incrementing seq
    if payload.client_message_id:
        existing_msg = session.scalar(
            select(MsgMessage).where(
                MsgMessage.conversation_id == conv.id,
                MsgMessage.sender_user_id == current_user.id,
                MsgMessage.client_message_id == payload.client_message_id,
            )
        )
        if existing_msg is not None:
            active_parts = list(
                session.scalars(
                    select(MsgParticipant).where(
                        MsgParticipant.conversation_id == conv.id,
                        MsgParticipant.is_active.is_(True),
                    )
                )
            )
            return _hydrate_messages(
                session,
                source_namespace=ns,
                conv=conv,
                messages=[existing_msg],
                active_parts=active_parts,
                current_user=current_user,
                scope=scope,
            )[0]

    # Lock conversation row to serialize monotonic seq cleanly
    locked_conv = session.scalar(
        select(MsgConversation).where(MsgConversation.id == conv.id).with_for_update()
    )
    assert locked_conv is not None

    reply_row: MsgMessage | None = None
    if payload.reply_to_message_id:
        reply_row = session.scalar(
            select(MsgMessage).where(
                MsgMessage.conversation_id == locked_conv.id,
                MsgMessage.public_id == payload.reply_to_message_id,
                MsgMessage.seq > int(my_part.visible_from_seq),
            )
        )
        if reply_row is None:
            raise AppServiceError(
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="REPLY_TARGET_NOT_FOUND",
                message="Không tìm thấy tin nhắn gốc cần trả lời.",
            )

    # Validate attachments
    att_rows: list[MsgAttachment] = []
    if payload.attachment_ids:
        unique_att_ids = list(dict.fromkeys(payload.attachment_ids))
        if len(unique_att_ids) > MAX_FILES_PER_MESSAGE:
            raise AppServiceError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="TOO_MANY_ATTACHMENTS",
                message=f"Mỗi lượt gửi tối đa {MAX_FILES_PER_MESSAGE} tệp đính kèm.",
            )
        att_rows = list(
            session.scalars(
                select(MsgAttachment)
                .where(
                    MsgAttachment.public_id.in_(unique_att_ids),
                    MsgAttachment.conversation_id == locked_conv.id,
                    MsgAttachment.uploaded_by_user_id == current_user.id,
                    MsgAttachment.status == "STAGED",
                    MsgAttachment.message_id.is_(None),
                )
                .with_for_update()
            )
        )
        if len(att_rows) != len(unique_att_ids):
            raise AppServiceError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="INVALID_ATTACHMENTS",
                message="Một hoặc nhiều tệp đính kèm không hợp lệ hoặc đã được gửi trước đó.",
            )
        if sum(int(a.size_bytes) for a in att_rows) > MAX_TOTAL_MESSAGE_BYTES:
            raise AppServiceError(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                error_code="TOTAL_ATTACHMENTS_TOO_LARGE",
                message="Tổng dung lượng tệp trong một lượt gửi vượt quá 25 MB.",
            )

    # Validate business card access for sender (never allow sharing forbidden object)
    card_json: str | None = None
    card_label: str | None = None
    if payload.business_card is not None:
        resolved_card = resolve_business_card_for_viewer(
            session,
            source_namespace=ns,
            current_user=current_user,
            scope=scope,
            card_type=payload.business_card.card_type,
            entity_id=payload.business_card.entity_id,
        )
        if resolved_card.access_status != "ACCESSIBLE":
            raise AppServiceError(
                status_code=status.HTTP_403_FORBIDDEN,
                error_code="BUSINESS_CARD_NOT_ACCESSIBLE",
                message="Bạn không có quyền chia sẻ đối tượng nghiệp vụ này.",
            )
        card_json = json.dumps(
            {
                "card_type": payload.business_card.card_type,
                "entity_id": payload.business_card.entity_id,
            },
            ensure_ascii=False,
        )
        card_label = resolved_card.title

    active_parts = list(
        session.scalars(
            select(MsgParticipant).where(
                MsgParticipant.conversation_id == locked_conv.id,
                MsgParticipant.is_active.is_(True),
            )
        )
    )
    active_uid_set = {p.user_id for p in active_parts}
    valid_mentions = sorted({uid for uid in payload.mentions if uid in active_uid_set})

    msg_type = (
        "ANNOUNCEMENT"
        if locked_conv.conversation_type == "ANNOUNCEMENT"
        else (
            "BUSINESS_CARD"
            if card_json is not None and not att_rows
            else ("MEDIA" if att_rows else "TEXT")
        )
    )

    now = _utc_now()
    next_seq = int(locked_conv.last_seq) + 1
    msg = MsgMessage(
        public_id=_gen_id("mmsg"),
        conversation_id=locked_conv.id,
        seq=next_seq,
        sender_user_id=current_user.id,
        message_type=msg_type,
        body_text=payload.body_text,
        client_message_id=payload.client_message_id,
        reply_to_message_id=reply_row.id if reply_row else None,
        mentions_json=json.dumps(valid_mentions),
        business_card_json=card_json,
        created_at=now,
        updated_at=now,
    )
    session.add(msg)
    session.flush()

    for att in att_rows:
        att.message_id = msg.id
        att.status = "ATTACHED"
        att.attached_at = now

    preview_body = payload.body_text
    if not preview_body:
        if att_rows:
            img_cnt = sum(1 for a in att_rows if a.file_kind == "IMAGE")
            if img_cnt == len(att_rows):
                preview_body = f"Đã gửi {img_cnt} hình ảnh"
            else:
                preview_body = f"Đã gửi {len(att_rows)} tệp đính kèm"
        elif card_label:
            preview_body = f"Chia sẻ: {card_label}"
        else:
            preview_body = "Tin nhắn mới"

    locked_conv.last_seq = next_seq
    locked_conv.last_message_at = now
    locked_conv.last_message_preview = f"{current_user.display_name}: {preview_body}"[:240]
    locked_conv.updated_at = now

    # Sender has obviously read & received their own message
    my_part.last_read_seq = max(int(my_part.last_read_seq), next_seq)
    my_part.last_read_at = now
    my_part.last_delivered_seq = max(int(my_part.last_delivered_seq), next_seq)
    my_part.last_delivered_at = now

    # Clear sender typing indicator upon sending
    pres = session.get(MsgUserPresence, current_user.id)
    if pres is not None and pres.typing_conversation_id == locked_conv.id:
        pres.typing_conversation_id = None
        pres.typing_until = None
        pres.last_seen_at = now

    record_realtime_event_in_tx(
        session,
        source_namespace=ns,
        conversation_id=locked_conv.id,
        event_type="MESSAGE_CREATED",
        actor_user_id=current_user.id,
        payload={
            "conversation_id": locked_conv.public_id,
            "message_id": msg.public_id,
            "seq": next_seq,
            "sender_user_id": current_user.id,
            "sender_display_name": current_user.display_name,
            "preview": locked_conv.last_message_preview,
        },
    )
    session.commit()
    notify_messaging_subscribers()
    return _hydrate_messages(
        session,
        source_namespace=ns,
        conv=locked_conv,
        messages=[msg],
        active_parts=active_parts,
        current_user=current_user,
        scope=scope,
    )[0]


def edit_message(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    message_id: str,
    payload: EditMessageRequest,
) -> MessageItem:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    msg = session.scalar(
        select(MsgMessage)
        .join(MsgConversation, MsgConversation.id == MsgMessage.conversation_id)
        .where(
            MsgConversation.source_namespace == ns,
            MsgMessage.public_id == message_id,
        )
        .with_for_update()
    )
    if msg is None:
        raise AppServiceError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="MESSAGE_NOT_FOUND",
            message="Không tìm thấy tin nhắn cần chỉnh sửa.",
        )
    conv = session.get(MsgConversation, msg.conversation_id)
    assert conv is not None
    _require_conversation_membership(
        session,
        source_namespace=ns,
        conversation_public_id=conv.public_id,
        user_id=current_user.id,
    )
    if msg.sender_user_id != current_user.id:
        raise RolePermissionDeniedError("Bạn chỉ có thể chỉnh sửa tin nhắn do chính mình gửi.")
    if msg.recalled_at is not None or msg.message_type == "SYSTEM_EVENT":
        raise AppServiceError(
            status_code=status.HTTP_409_CONFLICT,
            error_code="MESSAGE_NOT_EDITABLE",
            message="Không thể chỉnh sửa tin nhắn đã thu hồi hoặc thông báo hệ thống.",
        )
    now = _utc_now()
    created_utc = (
        msg.created_at.replace(tzinfo=timezone.utc)
        if msg.created_at.tzinfo is None
        else msg.created_at
    )
    if (now - created_utc).total_seconds() > EDIT_WINDOW_MINUTES * 60:
        raise AppServiceError(
            status_code=status.HTTP_409_CONFLICT,
            error_code="EDIT_WINDOW_EXPIRED",
            message=f"Đã quá thời hạn {EDIT_WINDOW_MINUTES} phút để chỉnh sửa tin nhắn.",
        )

    msg.body_text = payload.body_text
    msg.edited_at = now
    msg.edit_count = int(msg.edit_count or 0) + 1
    msg.updated_at = now
    if int(msg.seq) == int(conv.last_seq):
        conv.last_message_preview = f"{current_user.display_name}: {payload.body_text}"[:240]
        conv.updated_at = now

    record_realtime_event_in_tx(
        session,
        source_namespace=ns,
        conversation_id=conv.id,
        event_type="MESSAGE_EDITED",
        actor_user_id=current_user.id,
        payload={
            "conversation_id": conv.public_id,
            "message_id": msg.public_id,
            "seq": int(msg.seq),
        },
    )
    session.commit()
    notify_messaging_subscribers()
    active_parts = list(
        session.scalars(
            select(MsgParticipant).where(
                MsgParticipant.conversation_id == conv.id,
                MsgParticipant.is_active.is_(True),
            )
        )
    )
    return _hydrate_messages(
        session,
        source_namespace=ns,
        conv=conv,
        messages=[msg],
        active_parts=active_parts,
        current_user=current_user,
        scope=scope,
    )[0]


def recall_message(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    message_id: str,
) -> MessageItem:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    msg = session.scalar(
        select(MsgMessage)
        .join(MsgConversation, MsgConversation.id == MsgMessage.conversation_id)
        .where(
            MsgConversation.source_namespace == ns,
            MsgMessage.public_id == message_id,
        )
        .with_for_update()
    )
    if msg is None:
        raise AppServiceError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="MESSAGE_NOT_FOUND",
            message="Không tìm thấy tin nhắn cần thu hồi.",
        )
    conv = session.get(MsgConversation, msg.conversation_id)
    assert conv is not None
    _require_conversation_membership(
        session,
        source_namespace=ns,
        conversation_public_id=conv.public_id,
        user_id=current_user.id,
    )
    if msg.sender_user_id != current_user.id:
        raise RolePermissionDeniedError("Bạn chỉ có thể thu hồi tin nhắn do chính mình gửi.")
    if msg.recalled_at is not None:
        raise AppServiceError(
            status_code=status.HTTP_409_CONFLICT,
            error_code="MESSAGE_ALREADY_RECALLED",
            message="Tin nhắn này đã được thu hồi trước đó.",
        )
    if msg.message_type == "SYSTEM_EVENT":
        raise AppServiceError(
            status_code=status.HTTP_409_CONFLICT,
            error_code="SYSTEM_EVENT_NOT_RECALLABLE",
            message="Không thể thu hồi thông báo hệ thống.",
        )
    now = _utc_now()
    created_utc = (
        msg.created_at.replace(tzinfo=timezone.utc)
        if msg.created_at.tzinfo is None
        else msg.created_at
    )
    if (now - created_utc).total_seconds() > RECALL_WINDOW_HOURS * 3600:
        raise AppServiceError(
            status_code=status.HTTP_409_CONFLICT,
            error_code="RECALL_WINDOW_EXPIRED",
            message=f"Đã quá thời hạn {RECALL_WINDOW_HOURS} giờ để thu hồi tin nhắn.",
        )

    msg.body_text = None
    msg.business_card_json = None
    msg.recalled_at = now
    msg.recalled_by_user_id = current_user.id
    msg.updated_at = now
    if int(msg.seq) == int(conv.last_seq):
        conv.last_message_preview = f"{current_user.display_name} đã thu hồi một tin nhắn"
        conv.updated_at = now

    record_realtime_event_in_tx(
        session,
        source_namespace=ns,
        conversation_id=conv.id,
        event_type="MESSAGE_RECALLED",
        actor_user_id=current_user.id,
        payload={
            "conversation_id": conv.public_id,
            "message_id": msg.public_id,
            "seq": int(msg.seq),
        },
    )
    session.commit()
    notify_messaging_subscribers()
    active_parts = list(
        session.scalars(
            select(MsgParticipant).where(
                MsgParticipant.conversation_id == conv.id,
                MsgParticipant.is_active.is_(True),
            )
        )
    )
    return _hydrate_messages(
        session,
        source_namespace=ns,
        conv=conv,
        messages=[msg],
        active_parts=active_parts,
        current_user=current_user,
        scope=scope,
    )[0]


def hide_message_for_self(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    message_id: str,
) -> dict[str, bool]:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    msg = session.scalar(
        select(MsgMessage)
        .join(MsgConversation, MsgConversation.id == MsgMessage.conversation_id)
        .where(
            MsgConversation.source_namespace == ns,
            MsgMessage.public_id == message_id,
        )
    )
    if msg is None:
        raise AppServiceError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="MESSAGE_NOT_FOUND",
            message="Không tìm thấy tin nhắn.",
        )
    conv = session.get(MsgConversation, msg.conversation_id)
    assert conv is not None
    _require_conversation_membership(
        session,
        source_namespace=ns,
        conversation_public_id=conv.public_id,
        user_id=current_user.id,
    )
    existing = session.scalar(
        select(MsgMessageHiddenUser).where(
            MsgMessageHiddenUser.message_id == msg.id,
            MsgMessageHiddenUser.user_id == current_user.id,
        )
    )
    if existing is None:
        session.add(
            MsgMessageHiddenUser(
                message_id=msg.id,
                user_id=current_user.id,
                hidden_at=_utc_now(),
            )
        )
        session.commit()
    return {"hidden": True}


def toggle_reaction(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    message_id: str,
    payload: ReactionToggleRequest,
) -> MessageItem:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    msg = session.scalar(
        select(MsgMessage)
        .join(MsgConversation, MsgConversation.id == MsgMessage.conversation_id)
        .where(
            MsgConversation.source_namespace == ns,
            MsgMessage.public_id == message_id,
        )
    )
    if msg is None:
        raise AppServiceError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="MESSAGE_NOT_FOUND",
            message="Không tìm thấy tin nhắn.",
        )
    conv = session.get(MsgConversation, msg.conversation_id)
    assert conv is not None
    _, my_part = _require_conversation_membership(
        session,
        source_namespace=ns,
        conversation_public_id=conv.public_id,
        user_id=current_user.id,
    )
    if int(msg.seq) <= int(my_part.visible_from_seq) or msg.recalled_at is not None:
        raise AppServiceError(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="MESSAGE_NOT_REACTABLE",
            message="Không thể bày tỏ cảm xúc với tin nhắn này.",
        )
    emoji_clean = payload.emoji.strip()
    existing = session.scalar(
        select(MsgReaction).where(
            MsgReaction.message_id == msg.id,
            MsgReaction.user_id == current_user.id,
            MsgReaction.emoji == emoji_clean,
        )
    )
    if existing is not None:
        session.delete(existing)
    else:
        session.add(
            MsgReaction(
                message_id=msg.id,
                user_id=current_user.id,
                emoji=emoji_clean,
                created_at=_utc_now(),
            )
        )
    record_realtime_event_in_tx(
        session,
        source_namespace=ns,
        conversation_id=conv.id,
        event_type="REACTION_UPDATED",
        actor_user_id=current_user.id,
        payload={
            "conversation_id": conv.public_id,
            "message_id": msg.public_id,
            "emoji": emoji_clean,
        },
    )
    session.commit()
    notify_messaging_subscribers()
    active_parts = list(
        session.scalars(
            select(MsgParticipant).where(
                MsgParticipant.conversation_id == conv.id,
                MsgParticipant.is_active.is_(True),
            )
        )
    )
    return _hydrate_messages(
        session,
        source_namespace=ns,
        conv=conv,
        messages=[msg],
        active_parts=active_parts,
        current_user=current_user,
        scope=scope,
    )[0]


def toggle_pin_message(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    conversation_id: str,
    message_id: str,
) -> dict[str, bool]:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    conv, my_part = _require_conversation_membership(
        session,
        source_namespace=ns,
        conversation_public_id=conversation_id,
        user_id=current_user.id,
    )
    if my_part.member_role == "READ_ONLY":
        raise RolePermissionDeniedError("Bạn chỉ có quyền đọc trong hội thoại này.")
    msg = session.scalar(
        select(MsgMessage).where(
            MsgMessage.conversation_id == conv.id,
            MsgMessage.public_id == message_id,
            MsgMessage.seq > int(my_part.visible_from_seq),
            MsgMessage.recalled_at.is_(None),
        )
    )
    if msg is None:
        raise AppServiceError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="MESSAGE_NOT_FOUND",
            message="Không tìm thấy tin nhắn cần ghim.",
        )
    existing = session.scalar(
        select(MsgPin).where(
            MsgPin.conversation_id == conv.id,
            MsgPin.message_id == msg.id,
        )
    )
    if existing is not None:
        session.delete(existing)
        pinned = False
    else:
        session.add(
            MsgPin(
                conversation_id=conv.id,
                message_id=msg.id,
                pinned_by_user_id=current_user.id,
                pinned_at=_utc_now(),
            )
        )
        pinned = True
    record_realtime_event_in_tx(
        session,
        source_namespace=ns,
        conversation_id=conv.id,
        event_type="PIN_UPDATED",
        actor_user_id=current_user.id,
        payload={"conversation_id": conv.public_id, "message_id": msg.public_id, "pinned": pinned},
    )
    session.commit()
    notify_messaging_subscribers()
    return {"pinned": pinned}


def forward_message(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    message_id: str,
    payload: ForwardMessageRequest,
) -> MessageItem:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    src_msg = session.scalar(
        select(MsgMessage)
        .join(MsgConversation, MsgConversation.id == MsgMessage.conversation_id)
        .where(
            MsgConversation.source_namespace == ns,
            MsgMessage.public_id == message_id,
        )
    )
    if src_msg is None or src_msg.recalled_at is not None:
        raise AppServiceError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="MESSAGE_NOT_FOUND",
            message="Không tìm thấy tin nhắn nguồn hợp lệ để chuyển tiếp.",
        )
    src_conv = session.get(MsgConversation, src_msg.conversation_id)
    assert src_conv is not None
    _, src_part = _require_conversation_membership(
        session,
        source_namespace=ns,
        conversation_public_id=src_conv.public_id,
        user_id=current_user.id,
    )
    if int(src_msg.seq) <= int(src_part.visible_from_seq):
        raise AppServiceError(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="MESSAGE_NOT_VISIBLE",
            message="Tin nhắn nguồn không thuộc phạm vi được phép xem.",
        )

    dst_conv, dst_part = _require_conversation_membership(
        session,
        source_namespace=ns,
        conversation_public_id=payload.target_conversation_id,
        user_id=current_user.id,
    )
    if dst_conv.conversation_type == "ANNOUNCEMENT" and (
        dst_part.member_role not in ("OWNER", "ADMIN")
        or "messages:broadcast" not in current_user.permissions
    ):
        raise RolePermissionDeniedError("Bạn không có quyền gửi tin vào kênh thông báo đích.")
    if dst_part.member_role == "READ_ONLY":
        raise RolePermissionDeniedError("Bạn chỉ có quyền đọc trong hội thoại đích.")

    # Clone source attachments safely into destination conversation so revoking source never breaks destination
    src_atts = list(
        session.scalars(
            select(MsgAttachment).where(
                MsgAttachment.message_id == src_msg.id,
                MsgAttachment.status == "ATTACHED",
            )
        )
    )
    cloned_att_ids: list[str] = []
    for sa_row in src_atts[:MAX_FILES_PER_MESSAGE]:
        p = resolve_safe_storage_path(settings, sa_row.storage_relpath)
        if p.is_file():
            cloned = store_validated_attachment(
                session,
                settings=settings,
                current_user=current_user,
                conversation=dst_conv,
                original_filename=sa_row.original_filename,
                raw_bytes=p.read_bytes(),
            )
            cloned_att_ids.append(cloned.public_id)

    card_ref = None
    if src_msg.business_card_json:
        try:
            parsed = json.loads(src_msg.business_card_json)
            if isinstance(parsed, dict) and parsed.get("card_type") and parsed.get("entity_id"):
                # Verify sender still has access; recipient will ALWAYS get live permission-checked view!
                chk = resolve_business_card_for_viewer(
                    session,
                    source_namespace=ns,
                    current_user=current_user,
                    scope=scope,
                    card_type=parsed["card_type"],
                    entity_id=str(parsed["entity_id"]),
                )
                if chk.access_status == "ACCESSIBLE":
                    from app.modules.messaging.schemas import BusinessCardRefInput

                    card_ref = BusinessCardRefInput(
                        card_type=parsed["card_type"],
                        entity_id=str(parsed["entity_id"]),
                    )
        except Exception:
            card_ref = None

    parts_text = []
    if payload.note_text:
        parts_text.append(payload.note_text)
    if src_msg.body_text:
        parts_text.append(src_msg.body_text)
    combined_body = "\n".join(parts_text)[:4000] if parts_text else None
    if not combined_body and not cloned_att_ids and card_ref is None:
        combined_body = "[Tin nhắn chuyển tiếp]"

    sent = send_message(
        session,
        settings=settings,
        current_user=current_user,
        conversation_id=dst_conv.public_id,
        payload=SendMessageRequest(
            body_text=combined_body,
            attachment_ids=cloned_att_ids,
            business_card=card_ref,
        ),
    )
    # Record forwarded_from link
    dst_msg = session.scalar(
        select(MsgMessage).where(MsgMessage.public_id == sent.message_id)
    )
    if dst_msg is not None:
        dst_msg.forwarded_from_message_id = src_msg.id
        session.commit()
        sent.forwarded_from_message_id = src_msg.public_id
    return sent


def mark_conversation_read(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    conversation_id: str,
    payload: MarkReadRequest,
) -> dict[str, Any]:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    conv, my_part = _require_conversation_membership(
        session,
        source_namespace=ns,
        conversation_public_id=conversation_id,
        user_id=current_user.id,
    )
    target_seq = min(int(conv.last_seq), int(payload.last_read_seq))
    now = _utc_now()
    changed = False
    if target_seq > int(my_part.last_read_seq):
        my_part.last_read_seq = target_seq
        my_part.last_read_at = now
        my_part.last_delivered_seq = max(int(my_part.last_delivered_seq), target_seq)
        my_part.last_delivered_at = now
        my_part.updated_at = now
        changed = True
        record_realtime_event_in_tx(
            session,
            source_namespace=ns,
            conversation_id=conv.id,
            event_type="READ_UPDATED",
            actor_user_id=current_user.id,
            payload={
                "conversation_id": conv.public_id,
                "user_id": current_user.id,
                "last_read_seq": target_seq,
            },
        )
        session.commit()
        notify_messaging_subscribers()
    return {"last_read_seq": int(my_part.last_read_seq), "changed": changed}


def mark_conversation_delivered(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    conversation_id: str,
    payload: MarkDeliveredRequest,
) -> dict[str, Any]:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    conv, my_part = _require_conversation_membership(
        session,
        source_namespace=ns,
        conversation_public_id=conversation_id,
        user_id=current_user.id,
    )
    target_seq = min(int(conv.last_seq), int(payload.last_delivered_seq))
    now = _utc_now()
    changed = False
    if target_seq > int(my_part.last_delivered_seq):
        my_part.last_delivered_seq = target_seq
        my_part.last_delivered_at = now
        my_part.updated_at = now
        changed = True
        record_realtime_event_in_tx(
            session,
            source_namespace=ns,
            conversation_id=conv.id,
            event_type="DELIVERED_UPDATED",
            actor_user_id=current_user.id,
            payload={
                "conversation_id": conv.public_id,
                "user_id": current_user.id,
                "last_delivered_seq": target_seq,
            },
        )
        session.commit()
        notify_messaging_subscribers()
    return {"last_delivered_seq": int(my_part.last_delivered_seq), "changed": changed}


def acknowledge_announcement(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    conversation_id: str,
) -> ConversationSummaryItem:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    conv, my_part = _require_conversation_membership(
        session,
        source_namespace=ns,
        conversation_public_id=conversation_id,
        user_id=current_user.id,
    )
    if conv.conversation_type != "ANNOUNCEMENT":
        raise AppServiceError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="NOT_ANNOUNCEMENT_CHANNEL",
            message="Hội thoại này không phải kênh Thông báo.",
        )
    now = _utc_now()
    my_part.announcement_ack_seq = int(conv.last_seq)
    my_part.announcement_ack_at = now
    my_part.last_read_seq = max(int(my_part.last_read_seq), int(conv.last_seq))
    my_part.last_read_at = now
    my_part.updated_at = now
    record_realtime_event_in_tx(
        session,
        source_namespace=ns,
        conversation_id=conv.id,
        event_type="READ_UPDATED",
        actor_user_id=current_user.id,
        payload={
            "conversation_id": conv.public_id,
            "user_id": current_user.id,
            "announcement_ack_seq": int(conv.last_seq),
        },
    )
    session.commit()
    notify_messaging_subscribers()
    return _load_single_summary(
        session,
        source_namespace=ns,
        conv=conv,
        my_part=my_part,
        current_user=current_user,
    )


def update_conversation_prefs(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    conversation_id: str,
    payload: UpdateConversationPrefsRequest,
) -> ConversationSummaryItem:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    conv, my_part = _require_conversation_membership(
        session,
        source_namespace=ns,
        conversation_public_id=conversation_id,
        user_id=current_user.id,
    )
    if payload.is_pinned is not None:
        my_part.is_pinned = payload.is_pinned
    if payload.is_muted is not None:
        my_part.is_muted = payload.is_muted
    my_part.updated_at = _utc_now()
    session.commit()
    return _load_single_summary(
        session,
        source_namespace=ns,
        conv=conv,
        my_part=my_part,
        current_user=current_user,
    )


def manage_conversation_members(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    conversation_id: str,
    payload: ManageMembersRequest,
) -> ConversationSummaryItem:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    conv, my_part = _require_conversation_membership(
        session,
        source_namespace=ns,
        conversation_public_id=conversation_id,
        user_id=current_user.id,
    )
    if conv.conversation_type not in ("STORE_GROUP", "EXEC_GROUP", "ANNOUNCEMENT"):
        raise AppServiceError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="MEMBERSHIP_NOT_EDITABLE",
            message="Không thể thay đổi thành viên trên hội thoại 1:1 hoặc luồng tự động.",
        )
    if my_part.member_role not in ("OWNER", "ADMIN") or "messages:manage_groups" not in current_user.permissions:
        raise RolePermissionDeniedError("Chỉ người quản lý nhóm mới có quyền thêm hoặc gỡ thành viên.")

    now = _utc_now()
    if payload.add_user_ids:
        add_users = list(
            session.scalars(
                select(AuthUser).where(
                    AuthUser.id.in_(payload.add_user_ids),
                    AuthUser.is_active.is_(True),
                )
            )
        )
        if conv.conversation_type == "STORE_GROUP" and conv.location_id is not None:
            u_locs = _load_user_locations_map(
                session, source_namespace=ns, user_ids={u.id for u in add_users}
            )
            for u in add_users:
                if not _is_coordinator(u):
                    if conv.location_id not in {l.id for l in u_locs.get(u.id, [])}:
                        raise LocationAccessDeniedError(
                            f"Tài khoản {u.display_name} không thuộc cửa hàng của nhóm này."
                        )
        default_role = "READ_ONLY" if conv.conversation_type == "ANNOUNCEMENT" else "MEMBER"
        for u in add_users:
            existing_p = session.scalar(
                select(MsgParticipant).where(
                    MsgParticipant.conversation_id == conv.id,
                    MsgParticipant.user_id == u.id,
                )
            )
            if existing_p is None:
                session.add(
                    MsgParticipant(
                        conversation_id=conv.id,
                        user_id=u.id,
                        member_role=default_role,
                        is_active=True,
                        # CRITICAL SECURITY POLICY: new members only see messages FROM join time onward!
                        visible_from_seq=int(conv.last_seq),
                        last_read_seq=int(conv.last_seq),
                        last_delivered_seq=int(conv.last_seq),
                        added_by_user_id=current_user.id,
                        joined_at=now,
                        updated_at=now,
                    )
                )
            elif not existing_p.is_active:
                existing_p.is_active = True
                existing_p.removed_at = None
                existing_p.removed_by_user_id = None
                existing_p.visible_from_seq = int(conv.last_seq)
                existing_p.last_read_seq = int(conv.last_seq)
                existing_p.last_delivered_seq = int(conv.last_seq)
                existing_p.added_by_user_id = current_user.id
                existing_p.updated_at = now

    if payload.remove_user_id is not None:
        if payload.remove_user_id == current_user.id:
            raise AppServiceError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="CANNOT_REMOVE_SELF_OWNER",
                message="Không thể tự gỡ chính mình khỏi nhóm bằng thao tác quản trị.",
            )
        target_p = session.scalar(
            select(MsgParticipant).where(
                MsgParticipant.conversation_id == conv.id,
                MsgParticipant.user_id == payload.remove_user_id,
                MsgParticipant.is_active.is_(True),
            )
        )
        if target_p is not None:
            target_p.is_active = False
            target_p.removed_at = now
            target_p.removed_by_user_id = current_user.id
            target_p.updated_at = now

    record_realtime_event_in_tx(
        session,
        source_namespace=ns,
        conversation_id=conv.id,
        event_type="PARTICIPANT_UPDATED",
        actor_user_id=current_user.id,
        payload={
            "conversation_id": conv.public_id,
            "added": payload.add_user_ids,
            "removed": payload.remove_user_id,
        },
    )
    session.commit()
    notify_messaging_subscribers()
    return _load_single_summary(
        session,
        source_namespace=ns,
        conv=conv,
        my_part=my_part,
        current_user=current_user,
    )


def create_work_from_message(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    message_id: str,
    payload: CreateWorkFromMessageRequest,
) -> CreateWorkFromMessageResponse:
    """Turn a real chat message into a tracked AlertOperationalTask or BranchOperationalRequest."""
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    msg = session.scalar(
        select(MsgMessage)
        .join(MsgConversation, MsgConversation.id == MsgMessage.conversation_id)
        .where(
            MsgConversation.source_namespace == ns,
            MsgMessage.public_id == message_id,
            MsgMessage.recalled_at.is_(None),
        )
    )
    if msg is None:
        raise AppServiceError(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="MESSAGE_NOT_FOUND",
            message="Không tìm thấy tin nhắn gốc.",
        )
    conv = session.get(MsgConversation, msg.conversation_id)
    assert conv is not None
    _require_conversation_membership(
        session,
        source_namespace=ns,
        conversation_public_id=conv.public_id,
        user_id=current_user.id,
    )

    # Resolve location
    loc: OrgLocation | None = None
    if payload.location_id and payload.location_id.strip():
        assert_location_id_permitted(scope, payload.location_id.strip())
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == payload.location_id.strip(),
            )
        )
    elif conv.location_id is not None:
        loc = session.get(OrgLocation, conv.location_id)
    elif scope.enforced and not scope.has_all_access and scope.allowed_location_ids:
        loc = session.get(OrgLocation, scope.allowed_location_ids[0])

    now = _utc_now()
    if payload.action_type == "CREATE_TASK":
        if "alerts:triage" not in current_user.permissions and "alerts:manage" not in current_user.permissions:
            raise RolePermissionDeniedError("Tài khoản không có quyền tạo/giao công việc vận hành.")
        prio_map = {"URGENT": "CRITICAL", "HIGH": "HIGH", "MEDIUM": "MEDIUM", "LOW": "LOW"}
        task = AlertOperationalTask(
            public_id=_gen_id("otask"),
            source_namespace=ns,
            location_public_id=loc.public_id if loc else None,
            location_name=loc.location_name if loc else None,
            title=payload.title[:200],
            description=payload.description_vi or (msg.body_text or "")[:1000],
            priority=prio_map[payload.priority],
            status="OPEN",
            source_module="MESSAGING",
            source_ref_id=msg.public_id,
            source_link_path=f"/messages?conversation={conv.public_id}",
            source_link_label_vi="Mở tin nhắn nguồn",
            assignee_user_id=payload.assignee_user_id,
            due_date=payload.due_date,
            created_by_user_id=current_user.id,
            updated_by_user_id=current_user.id,
            created_at=now,
            updated_at=now,
        )
        session.add(task)
        session.flush()
        session.add(
            AlertOperationalTaskEvent(
                public_id=_gen_id("otev"),
                task_id=task.id,
                event_type="CREATED",
                to_status="OPEN",
                note=f"Tạo từ tin nhắn {msg.public_id} trong hội thoại {conv.public_id}.",
                actor_user_id=current_user.id,
                created_at=now,
            )
        )
        session.commit()
        created_id = task.public_id
        target_href = "/decisions"
        card_type = "ALERT_TASK"
        summary_vi = f"Đã tạo việc vận hành: {task.title}"
    else:
        if "branch_requests:create" not in current_user.permissions:
            raise RolePermissionDeniedError("Tài khoản không có quyền lập đề xuất chi nhánh.")
        if loc is None:
            raise AppServiceError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="LOCATION_REQUIRED",
                message="Vui lòng chọn cửa hàng trước khi tạo đề xuất vận hành.",
            )
        from app.modules.organization.branch_ops_schemas import CreateBranchRequestPayload
        from app.modules.organization.branch_ops_service import create_branch_request

        req_payload_dict: dict[str, Any] = {}
        if payload.requested_quantity:
            req_payload_dict["requested_quantity"] = payload.requested_quantity
        if payload.product_id:
            req_payload_dict["product_id"] = payload.product_id
        created_req = create_branch_request(
            session,
            settings=settings,
            current_user=current_user,
            payload=CreateBranchRequestPayload(
                location_id=loc.public_id,
                request_type=payload.request_type,
                title=payload.title[:160],
                reason_vi=(payload.description_vi or msg.body_text or payload.title)[:1500],
                payload=req_payload_dict,
                priority_level=payload.priority,
                source_message_id=msg.public_id,
            ),
        )
        created_id = created_req.request_id
        target_href = f"/ops?tab=requests&request_id={created_id}"
        card_type = "BRANCH_REQUEST"
        summary_vi = f"Đã tạo đề xuất chi nhánh: {created_req.title}"

    # Post business-card confirmation message AFTER work entity committed
    from app.modules.messaging.schemas import BusinessCardRefInput

    sys_msg = send_message(
        session,
        settings=settings,
        current_user=current_user,
        conversation_id=conv.public_id,
        payload=SendMessageRequest(
            body_text=summary_vi,
            reply_to_message_id=msg.public_id,
            business_card=BusinessCardRefInput(
                card_type=card_type,  # type: ignore[arg-type]
                entity_id=created_id,
            ),
        ),
    )
    return CreateWorkFromMessageResponse(
        action_type=payload.action_type,
        created_id=created_id,
        target_href=target_href,
        summary_vi=summary_vi,
        system_message=sys_msg,
    )


def share_report_to_conversation(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    conversation_id: str,
    payload: ShareReportToConversationRequest,
) -> MessageItem:
    """Attach an existing verified report export (card + actual XLSX/CSV file if present) to a conversation."""
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    conv, _ = _require_conversation_membership(
        session,
        source_namespace=ns,
        conversation_public_id=conversation_id,
        user_id=current_user.id,
    )
    card = resolve_business_card_for_viewer(
        session,
        source_namespace=ns,
        current_user=current_user,
        scope=scope,
        card_type="REPORT_EXPORT",
        entity_id=payload.export_id,
    )
    if card.access_status != "ACCESSIBLE":
        raise AppServiceError(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="REPORT_ACCESS_DENIED",
            message="Bạn không có quyền chia sẻ báo cáo này.",
        )

    job = session.scalar(
        select(ReportExportRun).where(
            ReportExportRun.source_namespace == ns,
            ReportExportRun.public_id == payload.export_id,
        )
    )
    att_ids: list[str] = []
    if job is not None and job.artifact_relpath:
        reports_root = (settings.lakehouse_dir.parent / "reports").resolve()
        candidate = (reports_root / job.artifact_relpath).resolve()
        try:
            candidate.relative_to(reports_root)
            if candidate.is_file() and candidate.stat().st_size <= MAX_ATTACHMENT_BYTES:
                staged = store_validated_attachment(
                    session,
                    settings=settings,
                    current_user=current_user,
                    conversation=conv,
                    original_filename=job.artifact_filename or candidate.name,
                    raw_bytes=candidate.read_bytes(),
                )
                att_ids.append(staged.public_id)
                session.flush()
        except Exception:
            pass

    from app.modules.messaging.schemas import BusinessCardRefInput

    return send_message(
        session,
        settings=settings,
        current_user=current_user,
        conversation_id=conv.public_id,
        payload=SendMessageRequest(
            body_text=payload.note_text or f"Chia sẻ báo cáo: {card.title}",
            attachment_ids=att_ids,
            business_card=BusinessCardRefInput(
                card_type="REPORT_EXPORT",
                entity_id=payload.export_id,
            ),
        ),
    )


def emit_work_event_system_message_post_commit(
    *,
    settings: Settings,
    source_namespace: str,
    work_entity_type: WorkEntityType,
    work_entity_id: str,
    summary_vi: str,
    actor_user_id: int | None,
    dedupe_key: str | None = None,
) -> None:
    """
    Emit a single authoritative SYSTEM_EVENT message into any linked WORK_THREAD
    STRICTLY AFTER the parent business transaction has committed.
    Never fires on rolled-back transactions, and deduplicates by client_message_id.
    """
    try:
        with session_scope(settings) as session:
            conv = session.scalar(
                select(MsgConversation)
                .where(
                    MsgConversation.source_namespace == source_namespace,
                    MsgConversation.work_entity_type == work_entity_type,
                    MsgConversation.work_entity_id == work_entity_id,
                )
                .with_for_update()
            )
            if conv is None:
                return
            if dedupe_key:
                dup = session.scalar(
                    select(MsgMessage.id).where(
                        MsgMessage.conversation_id == conv.id,
                        MsgMessage.client_message_id == dedupe_key[:64],
                    )
                )
                if dup is not None:
                    return
            now = _utc_now()
            next_seq = int(conv.last_seq) + 1
            msg = MsgMessage(
                public_id=_gen_id("mmsg"),
                conversation_id=conv.id,
                seq=next_seq,
                sender_user_id=actor_user_id,
                message_type="SYSTEM_EVENT",
                body_text=summary_vi[:1000],
                client_message_id=dedupe_key[:64] if dedupe_key else None,
                created_at=now,
                updated_at=now,
            )
            session.add(msg)
            session.flush()
            conv.last_seq = next_seq
            conv.last_message_at = now
            conv.last_message_preview = summary_vi[:240]
            conv.updated_at = now
            record_realtime_event_in_tx(
                session,
                source_namespace=source_namespace,
                conversation_id=conv.id,
                event_type="MESSAGE_CREATED",
                actor_user_id=actor_user_id,
                payload={
                    "conversation_id": conv.public_id,
                    "message_id": msg.public_id,
                    "seq": next_seq,
                    "message_type": "SYSTEM_EVENT",
                    "preview": conv.last_message_preview,
                },
            )
            session.commit()
            notify_messaging_subscribers()
    except Exception:
        # Never break committed operational workflow if optional thread notification encounters transient error
        return
