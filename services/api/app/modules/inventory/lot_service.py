"""Inventory Lot & Expiry service: CRUD, CSV import, quarantine/inspection, and FEFO reconciliation."""

from __future__ import annotations

import csv
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import io
import math
import secrets
from typing import Any, Iterable, Sequence
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    InvalidStockOperationError,
    LocationAccessDeniedError,
    StockConflictError,
    StockNotFoundError,
)
from app.modules.audit.writer import record_central_audit_event
from app.modules.auth.schemas import AuthUserPublic
from app.modules.inventory.lot_models import InventoryLot, InventoryLotMovement
from app.modules.inventory.lot_schemas import (
    CreateOrAssignLotRequest,
    ExpiryBucketCode,
    ExpiryBucketSummaryItem,
    ExpiryDateType,
    InventoryLotItem,
    InventoryLotsListResponse,
    LotCsvImportCommitRequest,
    LotCsvImportCommitResponse,
    LotCsvImportPreviewRequest,
    LotCsvImportPreviewResponse,
    LotCsvRowPreview,
    UpdateLotStatusRequest,
)
from app.modules.inventory.models import StockBalance, StockLedgerEntry
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.products.models import InventoryLocationStock, Product, ProductCategory
from app.modules.products.profitability import user_can_view_cost
from app.modules.products.repository import resolve_product_by_identifier
from app.modules.sales.profiles import resolve_sales_source_profile

_VN_TZ_FALLBACK = timezone(timedelta(hours=7))

EXPIRY_BUCKET_LABELS_VI: dict[ExpiryBucketCode, str] = {
    "EXPIRED": "Đã quá hạn",
    "EXPIRING_TODAY": "Hết hạn hôm nay",
    "EXPIRING_7D": "Cận hạn trong 7 ngày",
    "EXPIRING_30D": "Cận hạn 8–30 ngày",
    "HEALTHY": "Còn hạn trên 30 ngày",
    "NO_EXPIRY": "Chưa có hạn dùng",
}

EXPIRY_BUCKET_URGENCY_ORDER: dict[ExpiryBucketCode, int] = {
    "EXPIRED": 0,
    "EXPIRING_TODAY": 1,
    "EXPIRING_7D": 2,
    "EXPIRING_30D": 3,
    "NO_EXPIRY": 4,
    "HEALTHY": 5,
}

LOT_MOVEMENT_LABELS_VI: dict[str, str] = {
    "LOT_RECEIPT": "Nhập lô mới",
    "LOT_ASSIGN_EXISTING": "Gắn lô cho tồn hiện có",
    "FEFO_SALE_ALLOCATION": "Phân bổ xuất bán theo hạn sớm nhất",
    "LOT_ADJUSTMENT": "Điều chỉnh số dư lô",
    "LOT_TRANSFER_OUT": "Xuất chuyển kho từ lô",
    "LOT_TRANSFER_IN": "Nhận chuyển kho vào lô",
    "LOT_TRANSFER_RETURN": "Hàng đang chuyển quay về kho gửi",
    "LOT_SUPPLIER_RETURN": "Xuất trả nhà cung cấp từ lô",
    "LOT_RETURN_RESTOCK": "Khách trả hàng còn tốt vào lô",
    "LOT_RETURN_QUARANTINE": "Khách trả hàng hỏng, giữ cách ly",
    "LOT_QUARANTINE": "Cách ly lô hàng",
    "LOT_UNQUARANTINE": "Mở lại lô sau kiểm tra",
    "LOT_INSPECTION": "Ghi nhận kiểm tra hạn dùng",
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def business_today_vn(now_utc: datetime | None = None) -> date:
    """Return current business date in Asia/Ho_Chi_Minh (UTC+7), safe on Windows without tzdata."""
    ref = now_utc or _utc_now()
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)
    try:
        tz = ZoneInfo("Asia/Ho_Chi_Minh")
    except (ZoneInfoNotFoundError, KeyError):
        tz = _VN_TZ_FALLBACK
    return ref.astimezone(tz).date()


def classify_expiry_bucket(
    expiry_date: date | None,
    eval_date: date,
    *,
    short_days: int = 7,
    medium_days: int = 30,
) -> tuple[ExpiryBucketCode, int | None]:
    """Classify a lot expiry date into strictly mutually-exclusive buckets."""
    if expiry_date is None:
        return "NO_EXPIRY", None
    days_left = (expiry_date - eval_date).days
    if days_left < 0:
        return "EXPIRED", days_left
    if days_left == 0:
        return "EXPIRING_TODAY", 0
    if days_left <= short_days:
        return "EXPIRING_7D", days_left
    if days_left <= medium_days:
        return "EXPIRING_30D", days_left
    return "HEALTHY", days_left


def _round_vnd_int(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _resolve_scope(
    session: Session,
    *,
    current_user: AuthUserPublic,
    source_namespace: str,
) -> UserLocationScope:
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=source_namespace,
    )
    if scope.enforced and not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()
    return scope


def _resolve_authoritative_on_hand(
    session: Session,
    *,
    source_namespace: str,
    location: OrgLocation,
    product: Product,
) -> tuple[int, StockBalance | None]:
    """Read authoritative on-hand stock for (location, product) without mutating balances."""
    bal = session.scalar(
        select(StockBalance)
        .where(
            StockBalance.source_namespace == source_namespace,
            StockBalance.location_id == location.id,
            StockBalance.product_id == product.id,
        )
        .with_for_update()
    )
    if bal is not None:
        return int(bal.on_hand_quantity), bal

    legacy_loc = session.scalar(
        select(InventoryLocationStock).where(
            InventoryLocationStock.source_namespace == source_namespace,
            InventoryLocationStock.product_id == product.id,
            InventoryLocationStock.location == location.location_name,
        )
    )
    if legacy_loc is not None:
        return int(legacy_loc.quantity_on_hand), None
    return 0, None


_DISPOSALS = (
    "DAMAGE_LOSS",
    "ADJUSTMENT_OUT",
    "DISCREPANCY_OUT",
    "STOCKTAKE_SHORTAGE",
    "STOCKTAKE_LOSS",
    "VENDOR_RETURN_OUT",
    "CUSTOMER_RETURN_DAMAGE_WRITEOFF",
)
_LOT_MOVE_FOR_LEDGER = {
    "SALE_ISSUE": "FEFO_SALE_ALLOCATION",
    "TRANSFER_OUT": "LOT_TRANSFER_OUT",
    "VENDOR_RETURN_OUT": "LOT_SUPPLIER_RETURN",
}


def reconcile_lots_on_outbound_in_tx(
    session: Session,
    *,
    balance: StockBalance,
    stock_ledger_entry: StockLedgerEntry,
    outbound_qty: int,
    movement_type: str,
    actor_user_id: int | None,
    occurred_at: datetime,
    chosen: Sequence[tuple[int, int]] | None = None,
) -> int:
    """Allocate outbound stock across active lots via FEFO without double-deducting StockBalance.

    Invariants enforced:
    1. Never mutates StockBalance or COGS (already updated by `_append_ledger_and_apply_balance`).
    2. Normal sales/transfers allocate FEFO across non-expired, non-quarantined sellable lots first.
    3. Final `SUM(inventory_lots.remaining_quantity)` is guaranteed <= `balance.on_hand_quantity`.

    `chosen` names the exact (lot id, quantity) pairs that leave. Units it does not mention have no lot; an empty list
    means none of them has one.
    """
    if outbound_qty <= 0:
        return 0

    lots = list(
        session.scalars(
            select(InventoryLot)
            .where(
                InventoryLot.source_namespace == balance.source_namespace,
                InventoryLot.location_id == balance.location_id,
                InventoryLot.product_id == balance.product_id,
                InventoryLot.remaining_quantity > 0,
            )
            .order_by(
                case((InventoryLot.expiry_date.is_(None), 1), else_=0).asc(),
                InventoryLot.expiry_date.asc(),
                InventoryLot.received_date.asc(),
                InventoryLot.id.asc(),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        ).all()
    )
    if not lots and not chosen:
        return 0

    eval_date = business_today_vn(occurred_at)
    is_disposal = movement_type in _DISPOSALS

    def _available(lot: InventoryLot) -> int:
        if is_disposal:
            return int(lot.remaining_quantity)
        is_expired = lot.expiry_date is not None and lot.expiry_date < eval_date
        if is_expired or lot.status in ("QUARANTINED", "EXPIRED_BLOCKED"):
            return 0
        return max(0, int(lot.remaining_quantity) - int(lot.quarantined_quantity))

    def _take(lot: InventoryLot, quantity: int, *, held: int = 0, move: str, note: str) -> None:
        """Remove units from a lot; `held` of them come out of its quarantined part."""
        before = int(lot.quarantined_quantity)
        lot.remaining_quantity = int(lot.remaining_quantity) - quantity
        lot.quarantined_quantity = min(before - held, int(lot.remaining_quantity))
        if lot.remaining_quantity == 0:
            lot.status = "DEPLETED"
        lot.updated_at = occurred_at
        lot.updated_by_user_id = actor_user_id
        session.add(
            InventoryLotMovement(
                public_id=_gen_id("lmv"),
                source_namespace=balance.source_namespace,
                lot_id=lot.id,
                stock_ledger_entry_id=stock_ledger_entry.id,
                movement_type=move,
                quantity_delta=-quantity,
                quarantined_delta=int(lot.quarantined_quantity) - before,
                remaining_after=int(lot.remaining_quantity),
                actor_user_id=actor_user_id,
                note=note,
                created_at=occurred_at,
            )
        )

    move = _LOT_MOVE_FOR_LEDGER.get(movement_type, "LOT_ADJUSTMENT")
    note = f"Đối soát tự động theo chứng từ {stock_ledger_entry.reference_code}"
    by_id = {int(lot.id): lot for lot in lots}
    if chosen is None:
        plan: list[tuple[InventoryLot, int, int]] = []
        left = int(outbound_qty)
        if movement_type == "DAMAGE_LOSS":  # goods already set aside are the ones being thrown away
            for lot in lots:
                held = min(left, int(lot.quarantined_quantity))
                if held > 0:
                    plan.append((lot, held, held))
                    left -= held
        planned = {int(lot.id): quantity for lot, quantity, _held in plan}
        for lot in lots:
            quantity = min(left, _available(lot) - planned.get(int(lot.id), 0))
            if quantity > 0:
                plan.append((lot, quantity, 0))
                left -= quantity
    else:
        plan = []
        for lot_id, quantity in chosen:
            picked = by_id.get(int(lot_id))
            if picked is None or _available(picked) < quantity:
                raise StockConflictError(
                    f"Lô '{picked.lot_code}' chỉ còn {_available(picked)} đơn vị xuất được."
                    if picked is not None
                    else "Lô được chọn không còn hàng tại địa điểm này.",
                    error_code="LOT_NOT_AVAILABLE",
                )
            plan.append((picked, quantity, min(quantity, int(picked.quarantined_quantity)) if is_disposal else 0))

    total_deducted = 0
    for lot, quantity, held in plan:
        _take(lot, quantity, held=held, move=move, note=note)
        total_deducted += quantity

    # Hard cap reconciliation SUM(lot.remaining_quantity) <= balance.on_hand_quantity
    excess = sum(int(lot.remaining_quantity) for lot in lots) - int(balance.on_hand_quantity)
    for lot in lots:
        trim = min(excess, int(lot.remaining_quantity))
        if trim > 0:
            _take(
                lot,
                trim,
                move="LOT_ADJUSTMENT",
                note=f"Cân đối trần tồn kho sau chứng từ {stock_ledger_entry.reference_code}",
            )
            excess -= trim
            total_deducted += trim

    return total_deducted


def _serialize_lot_item(
    lot: InventoryLot,
    *,
    location: OrgLocation,
    product: Product,
    category_name: str,
    balance: StockBalance | None,
    eval_date: date,
    can_view_cost: bool,
    short_days: int = 7,
    medium_days: int = 30,
) -> InventoryLotItem:
    bucket, days_left = classify_expiry_bucket(
        lot.expiry_date,
        eval_date,
        short_days=short_days,
        medium_days=medium_days,
    )
    sellable_qty = (
        0
        if bucket == "EXPIRED" or lot.status in ("QUARANTINED", "EXPIRED_BLOCKED", "DEPLETED")
        else max(0, int(lot.remaining_quantity) - int(lot.quarantined_quantity))
    )

    est_val: int | None = None
    cost_basis_vi: str | None = None
    if can_view_cost and int(lot.remaining_quantity) > 0:
        if (
            balance is not None
            and balance.latest_verified_unit_cost is not None
            and int(balance.verified_costed_quantity) > 0
        ):
            est_val = _round_vnd_int(
                Decimal(balance.latest_verified_unit_cost) * Decimal(int(lot.remaining_quantity))
            )
            cost_basis_vi = "Theo giá vốn ghi nhận"
        elif product.cost_price is not None:
            est_val = _round_vnd_int(
                Decimal(product.cost_price) * Decimal(int(lot.remaining_quantity))
            )
            cost_basis_vi = "Theo giá gốc tham chiếu"

    return InventoryLotItem(
        public_id=lot.public_id,
        location_id=location.public_id,
        location_name=location.location_name,
        product_id=product.external_product_id,
        product_code=product.product_code,
        product_name=product.product_name,
        category=category_name,
        unit=product.unit,
        lot_code=lot.lot_code,
        manufactured_date=lot.manufactured_date,
        expiry_date=lot.expiry_date,
        expiry_date_type=lot.expiry_date_type,  # type: ignore[arg-type]
        received_date=lot.received_date,
        initial_quantity=int(lot.initial_quantity),
        remaining_quantity=int(lot.remaining_quantity),
        quarantined_quantity=int(lot.quarantined_quantity),
        sellable_lot_quantity=sellable_qty,
        status=lot.status,  # type: ignore[arg-type]
        expiry_bucket=bucket,
        expiry_bucket_label_vi=EXPIRY_BUCKET_LABELS_VI[bucket],
        days_until_expiry=days_left,
        estimated_stock_value_vnd=est_val,
        cost_basis_label_vi=cost_basis_vi,
        source_type=lot.source_type,  # type: ignore[arg-type]
        note=lot.note,
        last_inspected_at=lot.last_inspected_at,
        updated_at=lot.updated_at,
    )


def create_or_assign_inventory_lot(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateOrAssignLotRequest,
    eval_date: date | None = None,
    auto_commit: bool = True,
) -> tuple[InventoryLotItem, bool]:
    """Create a lot reconciled against authoritative on-hand stock at a permitted branch."""
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    # Idempotency check first
    if payload.idempotency_key:
        existing_idem = session.scalar(
            select(InventoryLot).where(
                InventoryLot.source_namespace == ns,
                InventoryLot.idempotency_key == payload.idempotency_key,
            )
        )
        if existing_idem is not None:
            loc = session.get(OrgLocation, existing_idem.location_id)
            prod = session.get(Product, existing_idem.product_id)
            if loc is None or prod is None:
                raise StockNotFoundError("Không tìm thấy dữ liệu liên kết của lô hàng.")
            assert_location_id_permitted(scope, loc.public_id)
            cat = session.get(ProductCategory, prod.category_id)
            bal = session.scalar(
                select(StockBalance).where(
                    StockBalance.source_namespace == ns,
                    StockBalance.location_id == loc.id,
                    StockBalance.product_id == prod.id,
                )
            )
            return (
                _serialize_lot_item(
                    existing_idem,
                    location=loc,
                    product=prod,
                    category_name=cat.name if cat else "Chưa phân loại",
                    balance=bal,
                    eval_date=eval_date or business_today_vn(),
                    can_view_cost=user_can_view_cost(current_user),
                ),
                True,
            )

    loc = session.scalar(
        select(OrgLocation).where(
            OrgLocation.source_namespace == ns,
            OrgLocation.public_id == payload.location_id.strip(),
        )
    )
    if loc is None:
        raise StockNotFoundError("Không tìm thấy chi nhánh hoặc kho tương ứng.")
    assert_location_id_permitted(scope, loc.public_id)

    try:
        product = resolve_product_by_identifier(
            session,
            source_namespace=ns,
            product_ref=payload.product_id.strip(),
        )
    except Exception as exc:
        raise StockNotFoundError("Không tìm thấy sản phẩm tương ứng trong danh mục.") from exc

    on_hand_qty, bal = _resolve_authoritative_on_hand(
        session,
        source_namespace=ns,
        location=loc,
        product=product,
    )

    existing_lots = list(
        session.scalars(
            select(InventoryLot)
            .where(
                InventoryLot.source_namespace == ns,
                InventoryLot.location_id == loc.id,
                InventoryLot.product_id == product.id,
            )
            .with_for_update()
        ).all()
    )
    for existing in existing_lots:
        if existing.lot_code.lower() == payload.lot_code.lower():
            raise StockConflictError(
                f"Mã lô '{payload.lot_code}' đã tồn tại cho sản phẩm này tại {loc.location_name}."
            )

    tracked_total = sum(int(x.remaining_quantity) for x in existing_lots)
    reconcilable_room = max(0, on_hand_qty - tracked_total)
    if payload.quantity > reconcilable_room:
        raise InvalidStockOperationError(
            f"Số lượng gắn lô ({payload.quantity}) vượt quá phần tồn kho chưa gắn lô có thể đối soát "
            f"({reconcilable_room} / tổng tồn {on_hand_qty}) tại {loc.location_name}. "
            "Vui lòng nhập kho tăng tồn trước hoặc giảm số lượng gắn lô."
        )

    now = _utc_now()
    today_vn = eval_date or business_today_vn(now)
    recv_date = payload.received_date or today_vn
    initial_status = (
        "EXPIRED_BLOCKED"
        if payload.expiry_date is not None and payload.expiry_date < today_vn
        else "ACTIVE"
    )

    lot = InventoryLot(
        public_id=_gen_id("lot"),
        source_namespace=ns,
        location_id=loc.id,
        product_id=product.id,
        lot_code=payload.lot_code,
        manufactured_date=payload.manufactured_date,
        expiry_date=payload.expiry_date,
        expiry_date_type=payload.expiry_date_type if payload.expiry_date is not None else "NONE",
        received_date=recv_date,
        initial_quantity=payload.quantity,
        remaining_quantity=payload.quantity,
        quarantined_quantity=0,
        status=initial_status,
        source_type=payload.source_type,
        source_ref_id=payload.source_ref_id,
        idempotency_key=payload.idempotency_key,
        note=payload.note,
        created_by_user_id=current_user.id,
        updated_by_user_id=current_user.id,
        created_at=now,
        updated_at=now,
    )
    session.add(lot)
    try:
        session.flush()
    except IntegrityError as exc:
        raise StockConflictError(
            f"Không thể lưu lô '{payload.lot_code}' do trùng mã lô hoặc khóa chống gửi trùng."
        ) from exc

    mv_type = (
        "LOT_RECEIPT"
        if payload.source_type == "PURCHASE_RECEIPT"
        else "LOT_ASSIGN_EXISTING"
    )
    session.add(
        InventoryLotMovement(
            public_id=_gen_id("lmv"),
            source_namespace=ns,
            lot_id=lot.id,
            stock_ledger_entry_id=None,
            movement_type=mv_type,
            quantity_delta=payload.quantity,
            remaining_after=payload.quantity,
            actor_user_id=current_user.id,
            note=payload.note or f"Ghi nhận lô {payload.lot_code} ({payload.source_type})",
            created_at=now,
        )
    )

    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="INVENTORY_LOT_CREATED",
        summary_vi=(
            f"Ghi nhận lô {lot.lot_code} cho {product.product_name} tại {loc.location_name} "
            f"(số lượng {lot.remaining_quantity}, hạn dùng {lot.expiry_date or 'chưa gắn'})"
        ),
        severity="WARNING" if initial_status == "EXPIRED_BLOCKED" else "INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        location_id=loc.id,
        target_type="INVENTORY_LOT",
        target_id=lot.public_id,
        details={
            "lot_code": lot.lot_code,
            "product_id": product.external_product_id,
            "quantity": lot.remaining_quantity,
            "expiry_date": lot.expiry_date.isoformat() if lot.expiry_date else None,
            "source_type": lot.source_type,
        },
        now=now,
    )

    cat = session.get(ProductCategory, product.category_id)
    serialized = _serialize_lot_item(
        lot,
        location=loc,
        product=product,
        category_name=cat.name if cat else "Chưa phân loại",
        balance=bal,
        eval_date=today_vn,
        can_view_cost=user_can_view_cost(current_user),
    )
    if auto_commit:
        session.commit()
        from app.modules.commerce.search_utils import invalidate_catalog_cache

        invalidate_catalog_cache(ns)
    return (serialized, False)


def update_inventory_lot_status(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    lot_public_id: str,
    payload: UpdateLotStatusRequest,
    eval_date: date | None = None,
) -> InventoryLotItem:
    """Quarantine, release, or inspect a lot with audit trail (never silently deletes stock)."""
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    lot = session.scalar(
        select(InventoryLot)
        .where(
            InventoryLot.source_namespace == ns,
            InventoryLot.public_id == lot_public_id.strip(),
        )
        .with_for_update()
    )
    if lot is None:
        raise StockNotFoundError("Không tìm thấy lô hàng tương ứng.")

    loc = session.get(OrgLocation, lot.location_id)
    prod = session.get(Product, lot.product_id)
    if loc is None or prod is None:
        raise StockNotFoundError("Không tìm thấy chi nhánh hoặc sản phẩm của lô hàng.")
    assert_location_id_permitted(scope, loc.public_id)

    now = _utc_now()
    today_vn = eval_date or business_today_vn(now)
    is_expired = lot.expiry_date is not None and lot.expiry_date < today_vn

    if payload.action == "QUARANTINE":
        if lot.remaining_quantity <= 0:
            raise InvalidStockOperationError("Lô hàng đã hết số dư, không thể cách ly.")
        q_qty = (
            payload.quarantined_quantity
            if payload.quarantined_quantity is not None and payload.quarantined_quantity > 0
            else int(lot.remaining_quantity)
        )
        if q_qty > int(lot.remaining_quantity):
            raise InvalidStockOperationError(
                f"Số lượng cách ly ({q_qty}) vượt quá số dư còn lại của lô ({lot.remaining_quantity})."
            )
        lot.quarantined_quantity = q_qty
        lot.status = "EXPIRED_BLOCKED" if is_expired else "QUARANTINED"
        mv_type = "LOT_QUARANTINE"
    elif payload.action == "RELEASE":
        if is_expired:
            raise InvalidStockOperationError(
                "Không thể mở bán lại lô hàng đã quá hạn sử dụng. Vui lòng lập chứng từ xuất hủy/xử lý theo quy trình kho."
            )
        if lot.remaining_quantity <= 0:
            raise InvalidStockOperationError("Lô hàng đã hết số dư.")
        lot.quarantined_quantity = 0
        lot.status = "ACTIVE"
        mv_type = "LOT_UNQUARANTINE"
    else:  # INSPECT
        if is_expired and lot.remaining_quantity > 0:
            lot.status = "EXPIRED_BLOCKED"
            lot.quarantined_quantity = int(lot.remaining_quantity)
        mv_type = "LOT_INSPECTION"

    lot.last_inspected_at = now
    lot.note = payload.note
    lot.updated_at = now
    lot.updated_by_user_id = current_user.id

    session.add(
        InventoryLotMovement(
            public_id=_gen_id("lmv"),
            source_namespace=ns,
            lot_id=lot.id,
            stock_ledger_entry_id=None,
            movement_type=mv_type,
            quantity_delta=0,
            remaining_after=int(lot.remaining_quantity),
            actor_user_id=current_user.id,
            note=payload.note,
            created_at=now,
        )
    )

    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action=f"INVENTORY_LOT_{payload.action}",
        summary_vi=f"{payload.action} lô {lot.lot_code} ({prod.product_name}) tại {loc.location_name}: {payload.note}",
        severity="WARNING" if payload.action == "QUARANTINE" or is_expired else "INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        location_id=loc.id,
        target_type="INVENTORY_LOT",
        target_id=lot.public_id,
        details={
            "action": payload.action,
            "lot_code": lot.lot_code,
            "status_after": lot.status,
            "quarantined_quantity": int(lot.quarantined_quantity),
        },
        now=now,
    )

    cat = session.get(ProductCategory, prod.category_id)
    bal = session.scalar(
        select(StockBalance).where(
            StockBalance.source_namespace == ns,
            StockBalance.location_id == loc.id,
            StockBalance.product_id == prod.id,
        )
    )
    serialized = _serialize_lot_item(
        lot,
        location=loc,
        product=prod,
        category_name=cat.name if cat else "Chưa phân loại",
        balance=bal,
        eval_date=today_vn,
        can_view_cost=user_can_view_cost(current_user),
    )
    session.commit()
    from app.modules.commerce.search_utils import invalidate_catalog_cache

    invalidate_catalog_cache(ns)
    return serialized


def _parse_flexible_date(raw: str | None) -> tuple[date | None, str | None]:
    if raw is None or not raw.strip():
        return None, None
    cleaned = raw.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(cleaned, fmt).date(), None
        except ValueError:
            continue
    return None, f"Định dạng ngày không hợp lệ ('{cleaned}'); dùng YYYY-MM-DD hoặc DD/MM/YYYY."


def _parse_lot_csv_rows(
    session: Session,
    *,
    source_namespace: str,
    scope: UserLocationScope,
    csv_content: str,
    default_location_id: str | None,
) -> tuple[list[LotCsvRowPreview], list[CreateOrAssignLotRequest]]:
    reader = csv.DictReader(io.StringIO(csv_content.strip()))
    if not reader.fieldnames:
        raise InvalidStockOperationError("Tệp CSV lô hàng rỗng hoặc thiếu dòng tiêu đề.")

    locs = list(
        session.scalars(
            select(OrgLocation).where(OrgLocation.source_namespace == source_namespace)
        ).all()
    )
    loc_by_pub = {x.public_id: x for x in locs}
    loc_by_code = {x.location_code.strip().lower(): x for x in locs}
    loc_by_name = {x.location_name.strip().lower(): x for x in locs}

    prods = list(
        session.scalars(
            select(Product).where(Product.source_namespace == source_namespace)
        ).all()
    )
    prod_by_ext = {p.external_product_id.strip().lower(): p for p in prods}
    prod_by_pub = {p.public_id.strip().lower(): p for p in prods}
    prod_by_code = {
        (p.product_code or "").strip().lower(): p for p in prods if p.product_code
    }

    bal_rows = list(
        session.scalars(
            select(StockBalance).where(StockBalance.source_namespace == source_namespace)
        ).all()
    )
    on_hand_map: dict[tuple[int, int], int] = {
        (b.location_id, b.product_id): int(b.on_hand_quantity) for b in bal_rows
    }

    existing_lots = list(
        session.scalars(
            select(InventoryLot).where(InventoryLot.source_namespace == source_namespace)
        ).all()
    )
    tracked_map: dict[tuple[int, int], int] = {}
    existing_keys: set[tuple[int, int, str]] = set()
    for el in existing_lots:
        key = (el.location_id, el.product_id)
        tracked_map[key] = tracked_map.get(key, 0) + int(el.remaining_quantity)
        existing_keys.add((el.location_id, el.product_id, el.lot_code.lower()))

    seen_in_file: set[tuple[int, int, str]] = set()
    planned_qty_map: dict[tuple[int, int], int] = dict(tracked_map)

    previews: list[LotCsvRowPreview] = []
    valid_reqs: list[CreateOrAssignLotRequest] = []

    def _pick(row: dict[str, str | None], keys: tuple[str, ...]) -> str:
        norm = {str(k).strip().lower(): (v or "").strip() for k, v in row.items() if k is not None}
        for k in keys:
            if k in norm and norm[k] != "":
                return norm[k]
        return ""

    for idx, raw_row in enumerate(reader, start=2):
        if idx > 2001:
            raise InvalidStockOperationError("Mỗi lượt nhập CSV lô hàng hỗ trợ tối đa 2.000 dòng.")
        loc_raw = _pick(raw_row, ("location_id", "location_code", "location_name", "ma_chi_nhanh", "chi_nhanh")) or (default_location_id or "").strip()
        prod_raw = _pick(raw_row, ("product_code", "ma_sp", "product_id", "external_product_id", "ma_san_pham", "sku"))
        lot_raw = _pick(raw_row, ("lot_code", "ma_lo", "so_lo", "batch_code"))
        qty_raw = _pick(raw_row, ("quantity", "so_luong", "qty"))
        mfg_raw = _pick(raw_row, ("manufactured_date", "ngay_san_xuat", "mfg_date"))
        exp_raw = _pick(raw_row, ("expiry_date", "han_su_dung", "hsd", "best_before_date"))
        type_raw = _pick(raw_row, ("expiry_date_type", "loai_han")).upper()
        note_raw = _pick(raw_row, ("note", "ghi_chu")) or None

        errors: list[str] = []
        loc = (
            loc_by_pub.get(loc_raw)
            or loc_by_code.get(loc_raw.lower())
            or loc_by_name.get(loc_raw.lower())
        )
        if loc is None:
            errors.append("Không tìm thấy chi nhánh/kho hợp lệ.")
        else:
            try:
                assert_location_id_permitted(scope, loc.public_id)
            except LocationAccessDeniedError:
                errors.append("Tài khoản không có quyền ghi lô cho chi nhánh này.")

        prod = (
            prod_by_code.get(prod_raw.lower())
            or prod_by_ext.get(prod_raw.lower())
            or prod_by_pub.get(prod_raw.lower())
        )
        if prod is None:
            errors.append("Không tìm thấy mã sản phẩm trong danh mục.")

        if not lot_raw:
            errors.append("Thiếu mã lô (lot_code).")

        qty_int: int | None = None
        try:
            qty_int = int(qty_raw)
            if qty_int <= 0:
                errors.append("Số lượng lô phải lớn hơn 0.")
        except (TypeError, ValueError):
            errors.append("Số lượng phải là số nguyên dương.")

        mfg_date, mfg_err = _parse_flexible_date(mfg_raw)
        if mfg_err:
            errors.append(mfg_err)
        exp_date, exp_err = _parse_flexible_date(exp_raw)
        if exp_err:
            errors.append(exp_err)
        if mfg_date is not None and exp_date is not None and mfg_date > exp_date:
            errors.append("Ngày sản xuất lớn hơn ngày hết hạn.")

        exp_type: ExpiryDateType = "EXPIRY"
        if exp_date is None:
            exp_type = "NONE"
        elif type_raw in ("EXPIRY", "BEST_BEFORE", "NONE"):
            exp_type = type_raw  # type: ignore[assignment]

        if not errors and loc is not None and prod is not None and qty_int is not None:
            triplet = (loc.id, prod.id, lot_raw.lower())
            if triplet in existing_keys:
                errors.append(f"Mã lô '{lot_raw}' đã tồn tại trong hệ thống.")
            elif triplet in seen_in_file:
                errors.append(f"Mã lô '{lot_raw}' bị lặp trong cùng tệp CSV.")
            else:
                pair = (loc.id, prod.id)
                on_hand = on_hand_map.get(pair, 0)
                used = planned_qty_map.get(pair, 0)
                if used + qty_int > on_hand:
                    errors.append(
                        f"Tổng gắn lô ({used + qty_int}) vượt quá tồn kho hiện tại ({on_hand}) tại {loc.location_name}."
                    )
                else:
                    try:
                        req = CreateOrAssignLotRequest(
                            location_id=loc.public_id,
                            product_id=prod.external_product_id,
                            lot_code=lot_raw,
                            quantity=qty_int,
                            manufactured_date=mfg_date,
                            expiry_date=exp_date,
                            expiry_date_type=exp_type,
                            source_type="CSV_IMPORT",
                            note=note_raw,
                        )
                        seen_in_file.add(triplet)
                        planned_qty_map[pair] = used + qty_int
                        valid_reqs.append(req)
                    except Exception as exc:
                        errors.append(str(exc))

        previews.append(
            LotCsvRowPreview(
                row_number=idx,
                location_id=loc.public_id if loc else (loc_raw or None),
                location_name=loc.location_name if loc else None,
                product_id=prod.external_product_id if prod else (prod_raw or None),
                product_name=prod.product_name if prod else None,
                lot_code=lot_raw or None,
                quantity=qty_int,
                manufactured_date=mfg_date,
                expiry_date=exp_date,
                expiry_date_type=exp_type,
                status="ERROR" if errors else "VALID",
                error_message_vi=" ".join(errors) if errors else None,
            )
        )

    return previews, valid_reqs


def preview_inventory_lots_csv(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: LotCsvImportPreviewRequest,
) -> LotCsvImportPreviewResponse:
    profile = resolve_sales_source_profile(settings)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    previews, _ = _parse_lot_csv_rows(
        session,
        source_namespace=profile.source_namespace,
        scope=scope,
        csv_content=payload.csv_content,
        default_location_id=payload.default_location_id,
    )
    valid_count = sum(1 for r in previews if r.status == "VALID")
    err_count = sum(1 for r in previews if r.status == "ERROR")
    return LotCsvImportPreviewResponse(
        total_rows=len(previews),
        valid_rows=valid_count,
        error_rows=err_count,
        can_commit=valid_count > 0 and err_count == 0,
        rows=previews[:200],
    )


def commit_inventory_lots_csv(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: LotCsvImportCommitRequest,
) -> LotCsvImportCommitResponse:
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    # Check idempotency prefix replay
    prefix = f"csv:{payload.idempotency_key.strip()}:"
    existing_replayed = list(
        session.scalars(
            select(InventoryLot).where(
                InventoryLot.source_namespace == ns,
                InventoryLot.idempotency_key.like(f"{prefix}%"),
            )
        ).all()
    )
    if existing_replayed:
        eval_date = business_today_vn()
        can_view_cost = user_can_view_cost(current_user)
        loc_map = {
            x.id: x
            for x in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns)).all()
        }
        prod_map = {
            p.id: p
            for p in session.scalars(select(Product).where(Product.source_namespace == ns)).all()
        }
        cat_map = {
            c.id: c.name
            for c in session.scalars(select(ProductCategory).where(ProductCategory.source_namespace == ns)).all()
        }
        out_items = [
            _serialize_lot_item(
                lot,
                location=loc_map[lot.location_id],
                product=prod_map[lot.product_id],
                category_name=cat_map.get(prod_map[lot.product_id].category_id, "Chưa phân loại"),
                balance=None,
                eval_date=eval_date,
                can_view_cost=can_view_cost,
            )
            for lot in existing_replayed
            if lot.location_id in loc_map and lot.product_id in prod_map
        ]
        return LotCsvImportCommitResponse(
            idempotency_key=payload.idempotency_key.strip(),
            replayed=True,
            created_lots_count=len(out_items),
            total_assigned_units=sum(i.initial_quantity for i in out_items),
            lots=out_items,
        )

    previews, valid_reqs = _parse_lot_csv_rows(
        session,
        source_namespace=ns,
        scope=scope,
        csv_content=payload.csv_content,
        default_location_id=payload.default_location_id,
    )
    err_rows = [r for r in previews if r.status == "ERROR"]
    if err_rows or not valid_reqs:
        first_err = err_rows[0].error_message_vi if err_rows else "Không có dòng hợp lệ để nhập."
        raise InvalidStockOperationError(
            f"Không thể ghi nhận tệp lô hàng ({len(err_rows)} dòng lỗi). Chi tiết đầu tiên: {first_err}"
        )

    created_items: list[InventoryLotItem] = []
    for idx, req in enumerate(valid_reqs, start=1):
        req_with_key = req.model_copy(update={"idempotency_key": f"{prefix}{idx}"[:80]})
        item, _ = create_or_assign_inventory_lot(
            session,
            settings=settings,
            current_user=current_user,
            payload=req_with_key,
            auto_commit=False,
        )
        created_items.append(item)

    session.commit()
    from app.modules.commerce.search_utils import invalidate_catalog_cache

    invalidate_catalog_cache(ns)
    return LotCsvImportCommitResponse(
        idempotency_key=payload.idempotency_key.strip(),
        replayed=False,
        created_lots_count=len(created_items),
        total_assigned_units=sum(i.initial_quantity for i in created_items),
        lots=created_items,
    )


def list_inventory_lots(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    product_id: str | None = None,
    bucket: ExpiryBucketCode | None = None,
    q: str | None = None,
    include_depleted: bool = False,
    short_days: int = 7,
    medium_days: int = 30,
    page: int = 1,
    page_size: int = 20,
    eval_date: date | None = None,
) -> InventoryLotsListResponse:
    """List permitted lots with mutually exclusive expiry buckets and honest untracked stock totals."""
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)
    if location_id:
        assert_location_id_permitted(scope, location_id.strip())

    today_vn = eval_date or business_today_vn()
    can_view_cost = user_can_view_cost(current_user)
    cost_visibility = "VISIBLE" if can_view_cost else "RESTRICTED"

    # Resolve permitted locations
    loc_stmt = select(OrgLocation).where(OrgLocation.source_namespace == ns)
    if scope.enforced and not scope.has_all_access:
        loc_stmt = loc_stmt.where(OrgLocation.id.in_(scope.allowed_location_ids))
    if location_id:
        loc_stmt = loc_stmt.where(OrgLocation.public_id == location_id.strip())
    locations = list(session.scalars(loc_stmt).all())
    loc_map = {loc.id: loc for loc in locations}
    permitted_loc_ids = list(loc_map.keys())

    # Products & categories
    prod_rows = list(
        session.scalars(select(Product).where(Product.source_namespace == ns)).all()
    )
    prod_map = {p.id: p for p in prod_rows}
    cat_map = {
        c.id: c.name
        for c in session.scalars(select(ProductCategory).where(ProductCategory.source_namespace == ns)).all()
    }

    target_product_pk: int | None = None
    if product_id:
        try:
            p_found = resolve_product_by_identifier(
                session,
                source_namespace=ns,
                product_ref=product_id.strip(),
            )
            target_product_pk = p_found.id
        except Exception:
            target_product_pk = -1

    # Balances within permitted locations
    bal_stmt = select(
        StockBalance.location_id,
        StockBalance.product_id,
        StockBalance.on_hand_quantity,
        StockBalance.latest_verified_unit_cost,
        StockBalance.verified_costed_quantity,
    ).where(
        StockBalance.source_namespace == ns,
        StockBalance.location_id.in_(permitted_loc_ids) if permitted_loc_ids else StockBalance.id == -1,
    )
    if target_product_pk is not None:
        bal_stmt = bal_stmt.where(StockBalance.product_id == target_product_pk)
    balances = session.execute(bal_stmt).all()
    bal_map: dict[tuple[int, int], Any] = {
        (b.location_id, b.product_id): b for b in balances
    }

    # Lots within permitted locations
    lot_stmt = select(InventoryLot).where(
        InventoryLot.source_namespace == ns,
        InventoryLot.location_id.in_(permitted_loc_ids) if permitted_loc_ids else InventoryLot.id == -1,
    )
    if target_product_pk is not None:
        lot_stmt = lot_stmt.where(InventoryLot.product_id == target_product_pk)
    if not include_depleted:
        lot_stmt = lot_stmt.where(InventoryLot.remaining_quantity > 0)
    lots = list(session.scalars(lot_stmt).all())

    # Compute tracked per (loc, prod)
    tracked_by_pair: dict[tuple[int, int], int] = {}
    for lt in lots:
        pair = (lt.location_id, lt.product_id)
        tracked_by_pair[pair] = tracked_by_pair.get(pair, 0) + int(lt.remaining_quantity)

    total_on_hand = sum(int(b.on_hand_quantity) for b in balances)
    total_tracked = sum(int(lt.remaining_quantity) for lt in lots)
    untracked_units = 0
    untracked_products: set[int] = set()
    for pair, bal in bal_map.items():
        oh = int(bal.on_hand_quantity)
        if oh <= 0:
            continue
        rem = max(0, oh - tracked_by_pair.get(pair, 0))
        if rem > 0:
            untracked_units += rem
            untracked_products.add(pair[1])

    lot_coverage_pct: float | None = None
    if total_on_hand > 0:
        lot_coverage_pct = float(
            (Decimal(min(total_tracked, total_on_hand)) * Decimal(100) / Decimal(total_on_hand)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
        )

    # Serialize all active lots and aggregate buckets cleanly
    all_items: list[InventoryLotItem] = []
    bucket_lots_count: dict[ExpiryBucketCode, int] = {k: 0 for k in EXPIRY_BUCKET_LABELS_VI}
    bucket_prods: dict[ExpiryBucketCode, set[int]] = {k: set() for k in EXPIRY_BUCKET_LABELS_VI}
    bucket_units: dict[ExpiryBucketCode, int] = {k: 0 for k in EXPIRY_BUCKET_LABELS_VI}
    bucket_val: dict[ExpiryBucketCode, int | None] = {
        k: (0 if can_view_cost else None) for k in EXPIRY_BUCKET_LABELS_VI
    }

    for lt in lots:
        loc = loc_map.get(lt.location_id)
        prod = prod_map.get(lt.product_id)
        if loc is None or prod is None:
            continue
        item = _serialize_lot_item(
            lt,
            location=loc,
            product=prod,
            category_name=cat_map.get(prod.category_id, "Chưa phân loại"),
            balance=bal_map.get((lt.location_id, lt.product_id)),
            eval_date=today_vn,
            can_view_cost=can_view_cost,
            short_days=short_days,
            medium_days=medium_days,
        )
        all_items.append(item)
        bk = item.expiry_bucket
        bucket_lots_count[bk] += 1
        bucket_prods[bk].add(lt.product_id)
        bucket_units[bk] += int(lt.remaining_quantity)
        if can_view_cost and item.estimated_stock_value_vnd is not None:
            bucket_val[bk] = (bucket_val[bk] or 0) + item.estimated_stock_value_vnd

    # Add untracked legacy stock into NO_EXPIRY bucket summary without inventing fake lots
    bucket_units["NO_EXPIRY"] += untracked_units
    bucket_prods["NO_EXPIRY"].update(untracked_products)

    bucket_summary = [
        ExpiryBucketSummaryItem(
            bucket=bk,
            label_vi=EXPIRY_BUCKET_LABELS_VI[bk],
            lots_count=bucket_lots_count[bk],
            distinct_products_count=len(bucket_prods[bk]),
            units_quantity=bucket_units[bk],
            estimated_value_vnd=bucket_val[bk] if can_view_cost else None,
        )
        for bk in ("EXPIRED", "EXPIRING_TODAY", "EXPIRING_7D", "EXPIRING_30D", "HEALTHY", "NO_EXPIRY")
    ]

    # Filter items for list display
    filtered = all_items
    if bucket is not None:
        filtered = [x for x in filtered if x.expiry_bucket == bucket]
    if q and q.strip():
        from app.modules.commerce.search_utils import normalize_vi

        needle = normalize_vi(q.strip())
        filtered = [
            x
            for x in filtered
            if needle in normalize_vi(x.lot_code)
            or needle in normalize_vi(x.product_name)
            or needle in normalize_vi(x.product_id)
            or needle in normalize_vi(x.product_code or "")
            or needle in normalize_vi(x.location_name)
        ]

    # Sort by urgency then earliest expiry date
    filtered.sort(
        key=lambda x: (
            EXPIRY_BUCKET_URGENCY_ORDER[x.expiry_bucket],
            x.days_until_expiry if x.days_until_expiry is not None else 999_999,
            -x.remaining_quantity,
            x.product_name.lower(),
        )
    )

    total = len(filtered)
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    start = (page - 1) * page_size
    paged = filtered[start : start + page_size]

    return InventoryLotsListResponse(
        expiry_evaluation_date=today_vn,
        timezone_name="Asia/Ho_Chi_Minh",
        warning_days_short=short_days,
        warning_days_medium=medium_days,
        cost_visibility=cost_visibility,
        total_on_hand_units=total_on_hand,
        total_tracked_lot_units=total_tracked,
        untracked_stock_units=untracked_units,
        untracked_products_count=len(untracked_products),
        lot_coverage_pct=lot_coverage_pct,
        has_any_lot_data=len(lots) > 0,
        bucket_summary=bucket_summary,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        items=paged,
    )
