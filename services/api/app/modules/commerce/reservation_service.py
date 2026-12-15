"""Atomic checkout inventory reservation & single-release expiration service (plugs directly into StockBalance.reserved_quantity)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppServiceError
from app.modules.commerce.models import (
    CommerceBankTransferRequest,
    CommerceOrder,
    CommerceOrderEvent,
    CommerceOrderItem,
    CommerceStockReservation,
)
from app.modules.inventory.lot_models import InventoryLot
from app.modules.inventory.models import StockBalance
from app.modules.inventory.service import (
    _append_ledger_and_apply_balance,
    _ensure_and_lock_balances,
)

RESERVATION_HOLD_DURATION = timedelta(minutes=15)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def compute_online_sellable_qty(
    session: Session,
    *,
    source_namespace: str,
    location_id: int,
    product_id: int,
    min_shelf_life_days: int = 0,
) -> int:
    """Compute true online sellable quantity excluding reserved, quarantined, expired, or short-shelf-life lots."""
    bal = session.scalar(
        select(StockBalance).where(
            StockBalance.source_namespace == source_namespace,
            StockBalance.location_id == location_id,
            StockBalance.product_id == product_id,
        )
    )
    if bal is None:
        return 0
    base_sellable = max(0, int(bal.on_hand_quantity) - int(bal.reserved_quantity))
    if base_sellable <= 0:
        return 0

    lots = list(
        session.scalars(
            select(InventoryLot).where(
                InventoryLot.source_namespace == source_namespace,
                InventoryLot.location_id == location_id,
                InventoryLot.product_id == product_id,
                InventoryLot.remaining_quantity > 0,
            )
        )
    )
    if not lots:
        return base_sellable

    today = datetime.now(timezone.utc).date()
    eligible_lot_qty = 0
    for lot in lots:
        if lot.status != "ACTIVE":
            continue
        if lot.expiry_date is not None:
            days_left = (lot.expiry_date - today).days
            if days_left <= 0 or (min_shelf_life_days > 0 and days_left < min_shelf_life_days):
                continue
        eligible_lot_qty += max(0, int(lot.remaining_quantity) - int(lot.quarantined_quantity or 0))
    return max(0, min(base_sellable, eligible_lot_qty - int(bal.reserved_quantity)))


def reserve_stock_for_order_in_tx(
    session: Session,
    *,
    order: CommerceOrder,
    order_items: list[CommerceOrderItem],
    hold_duration: timedelta = RESERVATION_HOLD_DURATION,
) -> datetime:
    """Lock StockBalance rows deterministically, verify sellable qty, increment reserved_quantity, and persist holds."""
    now = _now()
    expires_at = now + hold_duration
    pairs = sorted({(int(order.fulfilling_location_id), int(item.product_id)) for item in order_items})
    locked = _ensure_and_lock_balances(
        session,
        source_namespace=order.source_namespace,
        pairs=pairs,
        now=now,
    )
    needed_by_product: dict[int, int] = {}
    for item in order_items:
        needed_by_product[int(item.product_id)] = needed_by_product.get(int(item.product_id), 0) + int(item.base_quantity)

    today = now.date()
    for loc_id, prod_id in pairs:
        bal = locked[(loc_id, prod_id)]
        need = needed_by_product[prod_id]
        available = max(0, int(bal.on_hand_quantity) - int(bal.reserved_quantity))
        lots = list(
            session.scalars(
                select(InventoryLot).where(
                    InventoryLot.source_namespace == order.source_namespace,
                    InventoryLot.location_id == loc_id,
                    InventoryLot.product_id == prod_id,
                    InventoryLot.remaining_quantity > 0,
                )
            )
        )
        if lots:
            eligible_lot_qty = 0
            for lot in lots:
                if lot.status != "ACTIVE":
                    continue
                if lot.expiry_date is not None and (lot.expiry_date - today).days <= 0:
                    continue
                eligible_lot_qty += max(0, int(lot.remaining_quantity) - int(lot.quarantined_quantity or 0))
            available = max(0, min(available, eligible_lot_qty - int(bal.reserved_quantity)))
        if available < need:
            raise AppServiceError(
                409,
                "INSUFFICIENT_SELLABLE_STOCK",
                f"Sản phẩm không đủ tồn kho khả dụng tại chi nhánh đã chọn (còn {max(0, available)}, cần {need}).",
            )
        bal.reserved_quantity = int(bal.reserved_quantity) + need
        bal.updated_at = now

    for item in order_items:
        session.add(
            CommerceStockReservation(
                public_id=f"resv_{secrets.token_hex(10)}",
                tenant_id=order.tenant_id,
                source_namespace=order.source_namespace,
                order_id=order.id,
                order_item_id=item.id,
                location_id=order.fulfilling_location_id,
                product_id=item.product_id,
                quantity=item.base_quantity,
                status="ACTIVE",
                expires_at=expires_at,
                created_at=now,
            )
        )
    order.reservation_expires_at = expires_at
    session.flush()
    return expires_at


def commit_reservations_and_deduct_stock_in_tx(
    session: Session,
    *,
    order: CommerceOrder,
    actor_user_id: int | None = None,
) -> tuple[bool, str | None]:
    """Commit ACTIVE reservations (or safely re-check stock on late payment) and deduct via single StockLedgerEntry path.

    Returns (deducted_ok, failure_reason_code). Never oversells!
    """
    if order.stock_deducted:
        return True, None
    now = _now()
    reservations = list(
        session.scalars(
            select(CommerceStockReservation)
            .where(CommerceStockReservation.order_id == order.id)
            .order_by(CommerceStockReservation.location_id.asc(), CommerceStockReservation.product_id.asc())
            .with_for_update()
        )
    )
    if not reservations:
        return False, "NO_RESERVATIONS"

    active_resv = [r for r in reservations if r.status == "ACTIVE"]
    items_by_id = {
        int(it.id): it
        for it in session.scalars(select(CommerceOrderItem).where(CommerceOrderItem.order_id == order.id))
    }
    pairs = sorted({(int(r.location_id), int(r.product_id)) for r in reservations})
    locked = _ensure_and_lock_balances(
        session,
        source_namespace=order.source_namespace,
        pairs=pairs,
        now=now,
    )

    if len(active_resv) == len(reservations):
        # Release hold portion right before posting SALE_ISSUE so ck_stock_balances_reserved_bounds stays satisfied.
        for r in active_resv:
            bal = locked[(int(r.location_id), int(r.product_id))]
            bal.reserved_quantity = max(0, int(bal.reserved_quantity) - int(r.quantity))
    else:
        # Late payment after expiry/release: verify raw sellable stock strictly before committing!
        needed: dict[tuple[int, int], int] = {}
        for r in reservations:
            key = (int(r.location_id), int(r.product_id))
            needed[key] = needed.get(key, 0) + int(r.quantity)
        for key, qty in needed.items():
            bal = locked[key]
            sellable = int(bal.on_hand_quantity) - int(bal.reserved_quantity)
            if sellable < qty:
                return False, "LATE_PAYMENT_OUT_OF_STOCK"

    for r in reservations:
        bal = locked[(int(r.location_id), int(r.product_id))]
        item = items_by_id.get(int(r.order_item_id))
        _append_ledger_and_apply_balance(
            session,
            balance=bal,
            movement_type="SALE_ISSUE",
            quantity_delta=-int(r.quantity),
            reference_doc_type="OPERATIONAL_SALE",
            reference_doc_id=order.public_id,
            reference_code=order.order_code[:48],
            reason=f"Xuất kho đơn online {order.order_code} ({item.sku_snapshot if item else r.product_id})",
            actor_user_id=actor_user_id,
            occurred_at=now,
            idempotency_key=f"com_sale_out:{order.public_id}:{r.id}"[:64],
        )
        r.status = "COMMITTED"
        r.committed_at = now
    order.stock_deducted = True
    order.updated_at = now
    session.flush()
    return True, None


def release_order_reservations_in_tx(
    session: Session,
    *,
    order: CommerceOrder,
    target_status: str = "RELEASED",
    reason: str = "CANCELLED",
) -> int:
    """Idempotently release ACTIVE checkout reservations exactly once."""
    now = _now()
    active_resv = list(
        session.scalars(
            select(CommerceStockReservation)
            .where(
                CommerceStockReservation.order_id == order.id,
                CommerceStockReservation.status == "ACTIVE",
            )
            .order_by(CommerceStockReservation.location_id.asc(), CommerceStockReservation.product_id.asc())
            .with_for_update()
        )
    )
    if not active_resv:
        return 0
    pairs = sorted({(int(r.location_id), int(r.product_id)) for r in active_resv})
    locked = _ensure_and_lock_balances(
        session,
        source_namespace=order.source_namespace,
        pairs=pairs,
        now=now,
    )
    released_count = 0
    for r in active_resv:
        bal = locked[(int(r.location_id), int(r.product_id))]
        bal.reserved_quantity = max(0, int(bal.reserved_quantity) - int(r.quantity))
        bal.updated_at = now
        r.status = target_status
        r.released_at = now
        r.release_reason = reason[:64]
        released_count += 1
    session.flush()
    return released_count


def expire_overdue_reservations_in_tx(session: Session, *, limit: int = 100) -> int:
    """Worker sweep expiring overdue ACTIVE reservations and moving unpaid orders to EXPIRED exactly once."""
    now = _now()
    overdue_order_ids = list(
        session.scalars(
            select(CommerceStockReservation.order_id)
            .where(
                CommerceStockReservation.status == "ACTIVE",
                CommerceStockReservation.expires_at <= now,
            )
            .distinct()
            .limit(limit)
        )
    )
    expired_orders = 0
    for oid in overdue_order_ids:
        order = session.scalar(
            select(CommerceOrder).where(CommerceOrder.id == oid).with_for_update(skip_locked=True)
        )
        if order is None:
            continue
        if order.payment_status == "PAID" or order.stock_deducted:
            continue
        cnt = release_order_reservations_in_tx(
            session,
            order=order,
            target_status="EXPIRED",
            reason="RESERVATION_EXPIRED",
        )
        if cnt > 0 and order.order_status == "AWAITING_PAYMENT":
            order.order_status = "EXPIRED"
            order.payment_status = "EXPIRED"
            order.fulfillment_status = "CANCELLED"
            order.updated_at = now
            for btr in session.scalars(
                select(CommerceBankTransferRequest).where(
                    CommerceBankTransferRequest.order_id == order.id,
                    CommerceBankTransferRequest.status.in_(("AWAITING_TRANSFER", "CUSTOMER_REPORTED")),
                )
            ):
                btr.status = "EXPIRED"
                btr.updated_at = now
            session.add(
                CommerceOrderEvent(
                    order_id=order.id,
                    actor_type="SYSTEM",
                    event_type="RESERVATION_EXPIRED",
                    summary_vi="Hết thời gian giữ hàng thanh toán; đã tự động giải phóng tồn kho đúng một lần.",
                    created_at=now,
                )
            )
            expired_orders += 1
    return expired_orders
