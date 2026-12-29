"""Unit cost declared for goods that were already in stock without a proven cost.

Someone who may see cost states the price from a document. The money enters the balance through the stock ledger with
quantity zero, so goods, reservations and past sales stay as they are. The system never proposes a price itself.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import secrets

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.business_time import vietnam_date
from app.core.config import Settings
from app.core.errors import (
    AppServiceError,
    FinanceConflictError,
    FinanceNotFoundError,
    InvalidFinanceOperationError,
    ProductNotFoundError,
)
from app.modules.audit.writer import record_central_audit_event
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.finance.models import StockCostDeclaration
from app.modules.finance.schemas import (
    CostDeclarationBatchResponse,
    CostDeclarationBatchResult,
    CostDeclarationItem,
    CostDeclarationLineItem,
    CreateCostDeclarationRequest,
    ProductCostDeclarationsResponse,
    UncostedStockLocation,
    VoidCostDeclarationRequest,
)
from app.modules.inventory.models import StockBalance, StockLedgerEntry
from app.modules.inventory.service import _append_ledger_and_apply_balance, _ensure_and_lock_balances
from app.modules.inventory.valuation import value_declared, value_declaration_undone
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.products.models import Product
from app.modules.products.repository import resolve_product_by_identifier
from app.modules.products.schemas import format_decimal_amount
from app.modules.sales.profiles import resolve_sales_source_profile

LEDGER_DOC = "COST_DECLARATION"


def _uncosted(balance: StockBalance) -> int:
    return int(balance.on_hand_quantity) - int(balance.verified_costed_quantity or 0)


def _entries(session: Session, declaration: StockCostDeclaration) -> list[StockLedgerEntry]:
    """The ledger rows that brought the money in; a voided declaration has a second set that took it out again."""
    return list(
        session.scalars(
            select(StockLedgerEntry)
            .where(
                StockLedgerEntry.source_namespace == declaration.source_namespace,
                StockLedgerEntry.reference_doc_type == LEDGER_DOC,
                StockLedgerEntry.reference_doc_id == declaration.public_id,
                StockLedgerEntry.verified_quantity_delta > 0,
            )
            .order_by(StockLedgerEntry.location_id)
        )
    )


def _to_item(
    session: Session, declaration: StockCostDeclaration, scope: UserLocationScope, *, replay: bool = False
) -> CostDeclarationItem:
    entries = _entries(session, declaration)
    names = dict(
        session.execute(
            select(OrgLocation.id, OrgLocation.location_name).where(OrgLocation.id.in_([e.location_id for e in entries]))
        ).all()
    )
    people = dict(
        session.execute(
            select(AuthUser.id, AuthUser.display_name).where(
                AuthUser.id.in_([i for i in (declaration.created_by_user_id, declaration.voided_by_user_id) if i])
            )
        ).all()
    )
    seen = [e for e in entries if _may_see(scope, e.location_id)]
    return CostDeclarationItem(
        declaration_id=declaration.public_id,
        declaration_code=declaration.declaration_code,
        status=declaration.status,  # type: ignore[arg-type]
        unit_cost=format_decimal_amount(declaration.unit_cost) or "0",
        evidence_reference=declaration.evidence_reference,
        evidence_date=declaration.evidence_date,
        reason=declaration.reason,
        created_by=people.get(declaration.created_by_user_id),
        created_at=declaration.created_at,
        voided_by=people.get(declaration.voided_by_user_id),
        voided_at=declaration.voided_at,
        void_reason=declaration.void_reason,
        lines=[
            CostDeclarationLineItem(location_name=names[e.location_id], quantity=int(e.verified_quantity_delta or 0))
            for e in seen
        ],
        covers_other_locations=len(seen) < len(entries),
        idempotent_replay=replay,
    )


def _may_see(scope: UserLocationScope, location_id: int) -> bool:
    return not scope.enforced or scope.has_all_access or location_id in scope.allowed_location_ids


def _open(session: Session, settings: Settings, current_user: AuthUserPublic) -> tuple[str, UserLocationScope]:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    return ns, resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)


def list_product_cost_declarations(
    session: Session, *, settings: Settings, current_user: AuthUserPublic, product_id: str
) -> ProductCostDeclarationsResponse:
    """Where this product still has goods without a cost, and what has been declared for it so far."""
    ns, scope = _open(session, settings, current_user)
    product = resolve_product_by_identifier(session, source_namespace=ns, product_ref=product_id)
    rows = session.execute(
        select(StockBalance, OrgLocation)
        .join(OrgLocation, OrgLocation.id == StockBalance.location_id)
        .where(
            StockBalance.source_namespace == ns,
            StockBalance.product_id == product.id,
            StockBalance.on_hand_quantity > StockBalance.verified_costed_quantity,
        )
        .order_by(OrgLocation.location_name)
    ).all()
    declarations = session.scalars(
        select(StockCostDeclaration)
        .where(StockCostDeclaration.source_namespace == ns, StockCostDeclaration.product_id == product.id)
        .order_by(StockCostDeclaration.id.desc())
        .limit(20)
    ).all()
    shown = [_to_item(session, d, scope) for d in declarations]
    return ProductCostDeclarationsResponse(
        product_id=product.public_id,
        product_name=product.product_name,
        base_unit=product.unit or "đơn vị",
        locations=[
            UncostedStockLocation(
                location_id=loc.public_id,
                location_name=loc.location_name,
                on_hand_quantity=int(bal.on_hand_quantity),
                uncosted_quantity=_uncosted(bal),
            )
            for bal, loc in rows
            if _may_see(scope, loc.id)
        ],
        declarations=[d for d in shown if d.lines],
    )


def create_cost_declaration(
    session: Session, *, settings: Settings, current_user: AuthUserPublic, payload: CreateCostDeclarationRequest
) -> CostDeclarationItem:
    ns, scope = _open(session, settings, current_user)
    now = datetime.now(timezone.utc)
    [outcome] = _declare(session, ns=ns, scope=scope, user=current_user, payloads=[payload], now=now)
    if isinstance(outcome, AppServiceError):
        raise outcome
    declaration, replay = outcome
    if not replay:
        product = session.get_one(Product, declaration.product_id)
        units = sum(line.quantity for line in payload.lines)
        _audit(session, declaration, product, current_user, action="DECLARED", units=units, now=now)
    session.commit()
    return _to_item(session, declaration, scope, replay=replay)


def create_cost_declarations(
    session: Session, *, settings: Settings, current_user: AuthUserPublic, payloads: Sequence[CreateCostDeclarationRequest]
) -> CostDeclarationBatchResponse:
    """One part of a file. A row whose goods were sold in the meantime is refused by itself; the others are booked."""
    ns, scope = _open(session, settings, current_user)
    now = datetime.now(timezone.utc)
    outcomes = _declare(session, ns=ns, scope=scope, user=current_user, payloads=payloads, now=now)
    results: list[CostDeclarationBatchResult] = []
    codes: list[str] = []
    units = 0
    for payload, outcome in zip(payloads, outcomes, strict=True):
        if isinstance(outcome, AppServiceError):
            results.append(CostDeclarationBatchResult(idempotency_key=payload.idempotency_key, message=outcome.message))
            continue
        declaration, replay = outcome
        results.append(
            CostDeclarationBatchResult(
                idempotency_key=payload.idempotency_key, declaration_code=declaration.declaration_code
            )
        )
        if not replay:
            codes.append(declaration.declaration_code)
            units += sum(line.quantity for line in payload.lines)
    if codes:
        record_central_audit_event(
            session,
            source_namespace=ns,
            event_domain="OPERATIONS",
            event_action="STOCK_COST_DECLARED",
            summary_vi=f"Khai giá vốn bằng tệp, {len(codes)} phiếu",
            severity="WARNING",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            target_type="STOCK_COST_DECLARATION",
            details={"units": units, "declaration_codes": codes},
            now=now,
        )
    session.commit()
    return CostDeclarationBatchResponse(results=results)


def _declare(
    session: Session,
    *,
    ns: str,
    scope: UserLocationScope,
    user: AuthUserPublic,
    payloads: Sequence[CreateCostDeclarationRequest],
    now: datetime,
) -> list[tuple[StockCostDeclaration, bool] | AppServiceError]:
    """Book each request, or say why not. True marks one that was already booked. The caller audits and commits."""
    outcomes: dict[int, tuple[StockCostDeclaration, bool] | AppServiceError] = {}
    prints = [
        hashlib.sha256(json.dumps(p.model_dump(mode="json"), sort_keys=True).encode()).hexdigest() for p in payloads
    ]

    def _find_earlier() -> None:
        booked = {
            d.idempotency_key: d
            for d in session.scalars(
                select(StockCostDeclaration).where(
                    StockCostDeclaration.source_namespace == ns,
                    StockCostDeclaration.idempotency_key.in_([p.idempotency_key for p in payloads]),
                )
            )
        }
        for i, payload in enumerate(payloads):
            earlier = booked.get(payload.idempotency_key)
            if i in outcomes or earlier is None:
                continue
            if earlier.request_hash != prints[i] or earlier.created_by_user_id != user.id:
                outcomes[i] = FinanceConflictError(
                    "Mã gửi này đã dùng cho một phiếu khai khác. Hãy đóng hộp thoại và mở lại.",
                    error_code="IDEMPOTENCY_KEY_CONFLICT",
                )
            else:
                outcomes[i] = (earlier, True)

    _find_earlier()
    targets: dict[int, tuple[Product, dict[str, OrgLocation]]] = {}
    for i, payload in enumerate(payloads):
        if i not in outcomes:
            try:
                targets[i] = _targets(session, ns, scope, payload, now)
            except (InvalidFinanceOperationError, FinanceNotFoundError, ProductNotFoundError) as refused:
                outcomes[i] = refused

    # One call for all of them, so the rows are locked in the order every other stock change uses.
    balances = _ensure_and_lock_balances(
        session,
        source_namespace=ns,
        pairs=[(loc.id, product.id) for product, locations in targets.values() for loc in locations.values()],
        now=now,
    )
    # A second click waits for the lock above; by now the first one has declared these goods.
    _find_earlier()
    try:
        for i, (product, locations) in targets.items():
            if i not in outcomes:
                outcomes[i] = _book(session, ns, user, payloads[i], prints[i], product, locations, balances, now)
        session.flush()
    except IntegrityError:
        # The same key arrived twice at once for different goods; the other request has finished by now.
        session.rollback()
        return _declare(session, ns=ns, scope=scope, user=user, payloads=payloads, now=now)
    return [outcomes[i] for i in range(len(payloads))]


def _targets(
    session: Session, ns: str, scope: UserLocationScope, payload: CreateCostDeclarationRequest, now: datetime
) -> tuple[Product, dict[str, OrgLocation]]:
    if payload.evidence_date > vietnam_date(now):
        raise InvalidFinanceOperationError("Ngày chứng từ không được sau hôm nay.")
    product = resolve_product_by_identifier(session, source_namespace=ns, product_ref=payload.product_id)
    asked = [line.location_id for line in payload.lines]
    for location_id in asked:
        assert_location_id_permitted(scope, location_id)
    locations = {
        loc.public_id: loc
        for loc in session.scalars(
            select(OrgLocation).where(OrgLocation.source_namespace == ns, OrgLocation.public_id.in_(asked))
        )
    }
    if len(locations) != len(asked):
        raise FinanceNotFoundError("Không tìm thấy cửa hàng hoặc kho đã chọn.")
    return product, locations


def _book(
    session: Session,
    ns: str,
    user: AuthUserPublic,
    payload: CreateCostDeclarationRequest,
    fingerprint: str,
    product: Product,
    locations: dict[str, OrgLocation],
    balances: dict[tuple[int, int], StockBalance],
    now: datetime,
) -> tuple[StockCostDeclaration, bool] | FinanceConflictError:
    unit = product.unit or "đơn vị"
    for line in payload.lines:
        loc = locations[line.location_id]
        left = _uncosted(balances[(loc.id, product.id)])
        if line.quantity > left:
            return FinanceConflictError(
                f"{loc.location_name} hiện chỉ còn {left} {unit} chưa có giá vốn. Hãy tải lại số tồn rồi khai lại.",
                error_code="COST_DECLARATION_STOCK_CHANGED",
            )

    declaration = StockCostDeclaration(
        public_id=f"scd_{secrets.token_hex(8)}",
        # Eight characters: thousands of these a day must differ, and the audit masks longer ones like a phone number.
        declaration_code=f"KGV-{vietnam_date(now):%Y%m%d}-{secrets.token_hex(4).upper()}",
        source_namespace=ns,
        product_id=product.id,
        status="POSTED",
        unit_cost=payload.unit_cost,
        evidence_reference=payload.evidence_reference,
        evidence_date=payload.evidence_date,
        reason=payload.reason,
        idempotency_key=payload.idempotency_key,
        request_hash=fingerprint,
        created_by_user_id=user.id,
        created_at=now,
    )
    session.add(declaration)
    for line in payload.lines:
        _append_ledger_and_apply_balance(
            session,
            balance=balances[(locations[line.location_id].id, product.id)],
            movement_type=LEDGER_DOC,
            quantity_delta=0,
            reference_doc_type=LEDGER_DOC,
            reference_doc_id=declaration.public_id,
            reference_code=declaration.declaration_code,
            reason=f"Khai giá vốn cho {line.quantity} {unit} theo chứng từ {payload.evidence_reference}: {payload.reason}",
            actor_user_id=user.id,
            occurred_at=now,
            valuation=value_declared(line.quantity, payload.unit_cost),
        )
    return declaration, False


def void_cost_declaration(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    declaration_id: str,
    payload: VoidCostDeclarationRequest,
) -> CostDeclarationItem:
    """Take a mistaken declaration back. Only while nothing else touched those goods: a later sale already used the cost."""
    ns, scope = _open(session, settings, current_user)
    declaration = session.scalar(
        select(StockCostDeclaration)
        .where(StockCostDeclaration.source_namespace == ns, StockCostDeclaration.public_id == declaration_id)
        .with_for_update()
    )
    if declaration is None:
        raise FinanceNotFoundError("Không tìm thấy phiếu khai giá vốn.")
    entries = _entries(session, declaration)
    if not all(_may_see(scope, e.location_id) for e in entries):
        raise FinanceNotFoundError("Không tìm thấy phiếu khai giá vốn.")
    if declaration.status == "VOIDED":
        return _to_item(session, declaration, scope, replay=True)

    now = datetime.now(timezone.utc)
    product = session.get_one(Product, declaration.product_id)
    balances = _ensure_and_lock_balances(
        session, source_namespace=ns, pairs=[(e.location_id, e.product_id) for e in entries], now=now
    )
    for e in entries:
        latest = session.scalar(
            select(func.max(StockLedgerEntry.id)).where(
                StockLedgerEntry.source_namespace == ns,
                StockLedgerEntry.location_id == e.location_id,
                StockLedgerEntry.product_id == e.product_id,
            )
        )
        if latest != e.id:
            raise FinanceConflictError(
                "Hàng này đã có giao dịch sau khi khai giá nên không thể hủy phiếu. Giá đã khai có thể đã tính vào đơn bán.",
                error_code="COST_DECLARATION_ALREADY_USED",
            )
    for e in entries:
        balance = balances[(e.location_id, e.product_id)]
        _append_ledger_and_apply_balance(
            session,
            balance=balance,
            movement_type=LEDGER_DOC,
            quantity_delta=0,
            reference_doc_type=LEDGER_DOC,
            reference_doc_id=declaration.public_id,
            reference_code=declaration.declaration_code,
            reason=f"Hủy phiếu khai giá vốn {declaration.declaration_code}: {payload.reason}",
            actor_user_id=current_user.id,
            occurred_at=now,
            valuation=value_declaration_undone(int(e.verified_quantity_delta or 0), Decimal(e.cost_value_delta or 0)),
        )
        if int(balance.verified_costed_quantity) == 0 and balance.latest_verified_unit_cost == declaration.unit_cost:
            balance.latest_verified_unit_cost = None
    declaration.status, declaration.voided_at = "VOIDED", now
    declaration.voided_by_user_id, declaration.void_reason = current_user.id, payload.reason
    units = sum(int(e.verified_quantity_delta or 0) for e in entries)
    _audit(session, declaration, product, current_user, action="VOIDED", units=units, now=now)
    session.commit()
    return _to_item(session, declaration, scope)


def _audit(
    session: Session,
    declaration: StockCostDeclaration,
    product: Product,
    user: AuthUserPublic,
    *,
    action: str,
    units: int,
    now: datetime,
) -> None:
    """Who, what and which document. The price stays on the declaration: not every audit reader may see cost."""
    verb = "Khai giá vốn" if action == "DECLARED" else "Hủy khai giá vốn"
    record_central_audit_event(
        session,
        source_namespace=declaration.source_namespace,
        event_domain="OPERATIONS",
        event_action=f"STOCK_COST_{action}",
        summary_vi=f"{verb} {product.product_name}, phiếu {declaration.declaration_code}",
        severity="WARNING",
        actor_user_id=user.id,
        actor_username=user.username,
        actor_role=user.role,
        target_type="STOCK_COST_DECLARATION",
        target_id=declaration.public_id,
        details={"units": units, "evidence_reference": declaration.evidence_reference},
        now=now,
    )
