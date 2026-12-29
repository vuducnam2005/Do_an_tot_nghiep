"""Atomic checkout inventory reservation & single-release expiration service (plugs directly into StockBalance.reserved_quantity)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import secrets

from sqlalchemy import and_, or_, select, text
from sqlalchemy.orm import Session

from app.core.business_time import vietnam_date
from app.core.config import Settings
from app.core.errors import AppServiceError
from app.modules.audit.writer import record_central_audit_event
from app.modules.commerce.models import (
    CommerceBankTransferRequest,
    CommerceOrder,
    CommerceOrderEvent,
    CommerceOrderItem,
    CommercePaymentAttempt,
    CommerceProductProfile,
    CommerceReconciliationException,
    CommerceStockReservation,
)
from app.modules.commerce.state_machine import assert_reservation_transition_allowed
from app.modules.finance.cost_snapshots import add_sale_line_cost_snapshot_in_tx
from app.modules.inventory.lot_flow import LotStock, lot_stock_map, sellable_units
from app.modules.inventory.models import StockBalance
from app.modules.inventory.service import (
    _append_ledger_and_apply_balance,
    _ensure_and_lock_balances,
    _sync_legacy_projections_for_products_in_tx,
)
from app.modules.inventory.valuation import value_sale

RESERVATION_HOLD_DURATION = timedelta(minutes=15)
OUT_OF_STOCK_MESSAGE_VI = "Sản phẩm vừa hết hàng. Vui lòng giảm số lượng hoặc chọn sản phẩm khác."


def _now() -> datetime:
    return datetime.now(timezone.utc)


def resolve_reservation_hold_duration(
    settings: Settings | None = None,
    *,
    payment_method: str | None = None,
) -> timedelta:
    """Resolve server-authoritative reservation TTL per payment method from runtime Settings."""
    if settings is None:
        return RESERVATION_HOLD_DURATION
    if payment_method == "BANK_TRANSFER_MANUAL":
        seconds = int(settings.commerce_bank_transfer_ttl_seconds)
    elif payment_method == "VNPAY":
        seconds = int(settings.commerce_vnpay_ttl_seconds)
    else:
        seconds = int(settings.commerce_reservation_ttl_seconds)
    return timedelta(seconds=max(60, seconds))


def compute_online_sellable_qty(
    session: Session,
    *,
    source_namespace: str,
    location_id: int,
    product_id: int,
    min_shelf_life_days: int = 0,
) -> int:
    """Units an online order may take at one branch right now."""
    return compute_online_sellable_qty_map(
        session,
        source_namespace=source_namespace,
        location_ids=[location_id],
        product_ids=[product_id],
        min_shelf_life_by_product={product_id: min_shelf_life_days},
    ).get((int(location_id), int(product_id)), 0)


def compute_online_sellable_qty_map(
    session: Session,
    *,
    source_namespace: str,
    location_ids: list[int],
    product_ids: list[int],
    min_shelf_life_by_product: dict[int, int] | None = None,
) -> dict[tuple[int, int], int]:
    """Batch-compute true sellable quantities in exactly 2 queries (zero N+1 overhead)."""
    clean_locs = sorted({int(x) for x in location_ids})
    clean_prods = sorted({int(x) for x in product_ids})
    if not clean_locs or not clean_prods:
        return {}

    balances = session.execute(
        select(
            StockBalance.location_id, StockBalance.product_id, StockBalance.on_hand_quantity, StockBalance.reserved_quantity
        ).where(
            StockBalance.source_namespace == source_namespace,
            StockBalance.location_id.in_(clean_locs),
            StockBalance.product_id.in_(clean_prods),
        )
    ).all()
    if not balances:
        return {}
    lots = lot_stock_map(
        session,
        source_namespace=source_namespace,
        location_ids=clean_locs,
        product_ids=clean_prods,
        min_shelf_life_by_product=min_shelf_life_by_product,
    )
    return {
        (int(loc), int(pid)): lots.get((int(loc), int(pid)), LotStock()).sellable(int(on_hand), int(reserved))
        for loc, pid, on_hand, reserved in balances
    }


def lock_and_verify_sellable_stock_in_tx(
    session: Session,
    *,
    source_namespace: str,
    location_id: int,
    needed_by_product: dict[int, int],
    min_shelf_life_by_product: dict[int, int] | None = None,
    product_names_by_id: dict[int, str] | None = None,
    now: datetime | None = None,
) -> dict[tuple[int, int], StockBalance]:
    """Acquire bounded row locks on StockBalance in deterministic (location_id, product_id) order and verify live sellable stock."""
    ts = now or _now()
    session.execute(text("SET LOCAL lock_timeout = '8s'"))
    clean_pids = sorted({int(pid) for pid, qty in needed_by_product.items() if int(qty) > 0})
    pairs = [(int(location_id), pid) for pid in clean_pids]
    locked = _ensure_and_lock_balances(
        session,
        source_namespace=source_namespace,
        pairs=pairs,
        now=ts,
    )
    if not clean_pids:
        return locked

    shelf_map = dict(min_shelf_life_by_product or {})
    missing_shelf_pids = [pid for pid in clean_pids if pid not in shelf_map]
    if missing_shelf_pids:
        for prof in session.scalars(
            select(CommerceProductProfile).where(
                CommerceProductProfile.source_namespace == source_namespace,
                CommerceProductProfile.product_id.in_(missing_shelf_pids),
            )
        ):
            shelf_map[int(prof.product_id)] = int(prof.min_shelf_life_days or 0)

    lots = lot_stock_map(
        session,
        source_namespace=source_namespace,
        location_ids=[int(location_id)],
        product_ids=clean_pids,
        today=vietnam_date(ts),
        min_shelf_life_by_product=shelf_map,
    )
    shortages: list[str] = []
    names = product_names_by_id or {}
    for loc_id, prod_id in pairs:
        bal = locked[(loc_id, prod_id)]
        need = int(needed_by_product[prod_id])
        available = sellable_units(bal, lots)
        if available < need:
            pname = names.get(prod_id)
            label = f"'{pname}'" if pname else f"Mã SP #{prod_id}"
            shortages.append(f"{label} chỉ còn {max(0, available)} đơn vị khả dụng (cần {need}).")

    if shortages:
        raise AppServiceError(
            409,
            "OUT_OF_STOCK",
            OUT_OF_STOCK_MESSAGE_VI,
            details=shortages,
        )
    return locked


def reserve_stock_for_order_in_tx(
    session: Session,
    *,
    order: CommerceOrder,
    order_items: list[CommerceOrderItem],
    hold_duration: timedelta = RESERVATION_HOLD_DURATION,
    prelocked_balances: dict[tuple[int, int], StockBalance] | None = None,
    min_shelf_life_by_product: dict[int, int] | None = None,
) -> datetime:
    """Lock StockBalance rows deterministically, verify sellable qty, increment reserved_quantity, and persist holds."""
    now = _now()
    expires_at = now + hold_duration
    needed_by_product: dict[int, int] = {}
    names_by_product: dict[int, str] = {}
    for item in order_items:
        pid = int(item.product_id)
        needed_by_product[pid] = needed_by_product.get(pid, 0) + int(item.base_quantity)
        names_by_product[pid] = item.product_name_snapshot

    if prelocked_balances is not None:
        locked = prelocked_balances
    else:
        locked = lock_and_verify_sellable_stock_in_tx(
            session,
            source_namespace=order.source_namespace,
            location_id=int(order.fulfilling_location_id),
            needed_by_product=needed_by_product,
            min_shelf_life_by_product=min_shelf_life_by_product,
            product_names_by_id=names_by_product,
            now=now,
        )

    loc_id = int(order.fulfilling_location_id)
    for prod_id in sorted(needed_by_product.keys()):
        bal = locked[(loc_id, prod_id)]
        bal.reserved_quantity = int(bal.reserved_quantity) + int(needed_by_product[prod_id])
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
                variant_id=item.variant_id,
                quantity=item.base_quantity,
                status="ACTIVE",
                idempotency_key=f"resv:{order.public_id}:{item.id}"[:80],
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

    Also synchronizes legacy Retail projections (InventoryItem & InventoryLocationStock) in the same transaction.
    Returns (deducted_ok, failure_reason_code). Never oversells!
    """
    if order.stock_deducted:
        return True, None
    now = _now()
    session.execute(text("SET LOCAL lock_timeout = '8s'"))
    reservations = list(
        session.scalars(
            select(CommerceStockReservation)
            .where(CommerceStockReservation.order_id == order.id)
            .order_by(
                CommerceStockReservation.location_id.asc(),
                CommerceStockReservation.product_id.asc(),
                CommerceStockReservation.id.asc(),
            )
            .with_for_update()
        )
    )
    items_by_id = {
        int(it.id): it
        for it in session.scalars(select(CommerceOrderItem).where(CommerceOrderItem.order_id == order.id))
    }
    if order.fulfillment_mode in ("TRANSFER_PICKUP", "PREORDER_PICKUP"):
        # Ended holds of such an order are history (goods sent on, or no longer sellable), never goods still to issue.
        reservations = [r for r in reservations if r.status == "ACTIVE"]
        held_here = {int(r.order_item_id): int(r.quantity) for r in reservations}
        if any(int(r.location_id) != int(order.fulfilling_location_id) for r in reservations) or held_here != {
            item_id: int(item.base_quantity) for item_id, item in items_by_id.items()
        }:
            return False, "GOODS_NOT_HELD"
    if not reservations:
        return False, "NO_RESERVATIONS"
    pairs = sorted({(int(r.location_id), int(r.product_id)) for r in reservations})
    locked = _ensure_and_lock_balances(
        session,
        source_namespace=order.source_namespace,
        pairs=pairs,
        now=now,
    )

    active_qty_by_pair: dict[tuple[int, int], int] = {}
    total_qty_by_pair: dict[tuple[int, int], int] = {}
    for r in reservations:
        key = (int(r.location_id), int(r.product_id))
        if r.status != "COMMITTED":
            total_qty_by_pair[key] = total_qty_by_pair.get(key, 0) + int(r.quantity)
        if r.status == "ACTIVE":
            active_qty_by_pair[key] = active_qty_by_pair.get(key, 0) + int(r.quantity)

    # Check if any unreserved quantity is needed (e.g. late payment arriving after reservation expired/released).
    late_extra_pairs = {
        key: total_qty - active_qty_by_pair.get(key, 0)
        for key, total_qty in total_qty_by_pair.items()
        if total_qty > active_qty_by_pair.get(key, 0)
    }
    if late_extra_pairs:
        late_pids = sorted({pid for _, pid in late_extra_pairs.keys()})
        late_locs = sorted({lid for lid, _ in late_extra_pairs.keys()})
        shelf_map = {
            int(p.product_id): int(p.min_shelf_life_days or 0)
            for p in session.scalars(
                select(CommerceProductProfile).where(
                    CommerceProductProfile.source_namespace == order.source_namespace,
                    CommerceProductProfile.product_id.in_(late_pids),
                )
            )
        }
        lots = lot_stock_map(
            session,
            source_namespace=order.source_namespace,
            location_ids=late_locs,
            product_ids=late_pids,
            today=vietnam_date(now),
            min_shelf_life_by_product=shelf_map,
        )
        insufficient = False
        for key, extra_qty in late_extra_pairs.items():
            sellable = sellable_units(locked[key], lots)
            if sellable < extra_qty:
                insufficient = True
                break

        if insufficient:
            for r in reservations:
                if r.status == "COMMITTED":
                    continue
                if r.status == "ACTIVE":
                    bal = locked[(int(r.location_id), int(r.product_id))]
                    bal.reserved_quantity = max(0, int(bal.reserved_quantity) - int(r.quantity))
                    bal.updated_at = now
                    r.released_at = now
                assert_reservation_transition_allowed(r.status, "EXCEPTION_REVIEW")
                r.status = "EXCEPTION_REVIEW"
                r.release_reason = "LATE_PAYMENT_OUT_OF_STOCK"
            session.flush()
            return False, "LATE_PAYMENT_OUT_OF_STOCK"

    # Validate transitions first before mutating balances/ledgers.
    for r in reservations:
        if r.status != "COMMITTED":
            assert_reservation_transition_allowed(r.status, "COMMITTED", allow_late_recheck=True)

    # Release active hold portion right before posting SALE_ISSUE so ck_stock_balances_reserved_bounds stays satisfied.
    for key, active_qty in active_qty_by_pair.items():
        if active_qty > 0:
            bal = locked[key]
            bal.reserved_quantity = max(0, int(bal.reserved_quantity) - int(active_qty))

    for r in reservations:
        if r.status == "COMMITTED":
            continue
        bal = locked[(int(r.location_id), int(r.product_id))]
        item = items_by_id[int(r.order_item_id)]
        costed = value_sale(bal, int(r.quantity))
        entry = _append_ledger_and_apply_balance(
            session,
            balance=bal,
            movement_type="SALE_ISSUE",
            quantity_delta=-int(r.quantity),
            reference_doc_type="OPERATIONAL_SALE",
            reference_doc_id=order.public_id,
            reference_code=order.order_code[:48],
            reason=f"Xuất kho đơn trực tuyến {order.order_code} ({item.sku_snapshot})",
            actor_user_id=actor_user_id,
            occurred_at=now,
            idempotency_key=f"com_sale_out:{order.public_id}:{r.id}"[:64],
            valuation=costed.stock,
        )
        add_sale_line_cost_snapshot_in_tx(
            session,
            source_namespace=order.source_namespace,
            location_id=int(r.location_id),
            product_id=int(r.product_id),
            quantity_sold=int(item.quantity),
            issued_base_qty=int(r.quantity),
            cost_status=costed.status,
            unit_cost=costed.stock.unit_cost,
            cost_of_goods=costed.cost_of_goods,
            ledger_entry_public_id=entry.public_id,
            commerce_order_id=order.id,
            commerce_order_item_id=item.id,
        )
        r.status = "COMMITTED"
        r.committed_at = now

    _sync_legacy_projections_for_products_in_tx(
        session,
        source_namespace=order.source_namespace,
        product_ids=[prod_id for _, prod_id in pairs],
        actor_user_id=actor_user_id,
        now=now,
    )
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
    """Idempotently release ACTIVE checkout reservations exactly once. Never releases COMMITTED reservations."""
    now = _now()
    session.execute(text("SET LOCAL lock_timeout = '8s'"))
    all_resv = list(
        session.scalars(
            select(CommerceStockReservation)
            .where(CommerceStockReservation.order_id == order.id)
            .order_by(
                CommerceStockReservation.location_id.asc(),
                CommerceStockReservation.product_id.asc(),
                CommerceStockReservation.id.asc(),
            )
            .with_for_update()
        )
    )
    if any(r.status == "COMMITTED" for r in all_resv):
        assert_reservation_transition_allowed("COMMITTED", target_status)

    active_resv = [r for r in all_resv if r.status == "ACTIVE"]
    if not active_resv:
        return 0

    for r in active_resv:
        assert_reservation_transition_allowed(r.status, target_status)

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


def extend_hold_for_missing_money_in_tx(
    session: Session, *, order: CommerceOrder, settings: Settings, now: datetime
) -> datetime:
    """Keep an order and its goods while the customer sends the rest. Never shortens the time already given."""
    until = now + timedelta(minutes=settings.commerce_short_payment_hold_minutes)
    if order.reservation_expires_at is not None and order.reservation_expires_at > until:
        until = order.reservation_expires_at
    order.reservation_expires_at = until
    for hold in session.scalars(
        select(CommerceStockReservation)
        .where(CommerceStockReservation.order_id == order.id, CommerceStockReservation.status == "ACTIVE")
        .with_for_update()
    ):
        hold.expires_at = until
    return until


def _part_payment_ran_out_in_tx(session: Session, *, order: CommerceOrder, now: datetime) -> None:
    """Time is up but part of the money came: the goods are free again, the money waits for a person."""
    amounts = f"{int(order.paid_amount_vnd):,}/{int(order.total_payable_vnd):,} ₫".replace(",", ".")
    summary_vi = f"Hết thời gian chờ chuyển bù; đã nhận {amounts}. Đã trả hàng về kho, chờ cửa hàng xử lý số tiền đã nhận."
    order.order_status = "EXCEPTION_REVIEW"
    order.payment_status = "RECONCILIATION_REQUIRED"
    order.version = int(order.version) + 1
    order.updated_at = now
    session.add(
        CommerceReconciliationException(
            public_id=f"rexc_{secrets.token_hex(10)}",
            tenant_id=order.tenant_id,
            source_namespace=order.source_namespace,
            order_id=order.id,
            exception_type="PART_PAYMENT_HOLD_ENDED",
            amount_vnd=order.paid_amount_vnd,
            status="OPEN",
            summary_vi=summary_vi,
            created_at=now,
        )
    )
    session.add(
        CommerceOrderEvent(
            order_id=order.id, actor_type="SYSTEM", event_type="PART_PAYMENT_HOLD_ENDED", summary_vi=summary_vi, created_at=now
        )
    )
    record_central_audit_event(
        session,
        source_namespace=order.source_namespace,
        event_domain="OPERATIONS",
        event_action="COMMERCE_PART_PAYMENT_HOLD_ENDED",
        summary_vi=f"Đơn {order.order_code}: {summary_vi}",
        severity="WARNING",
        location_id=order.fulfilling_location_id,
        target_type="COMMERCE_ORDER",
        target_id=order.public_id,
        outcome="SUCCEEDED",
        details={"order_code": order.order_code, "received_vnd": int(order.paid_amount_vnd)},
        now=now,
    )


def expire_overdue_reservations_in_tx(session: Session, *, limit: int = 100) -> int:
    """Bounded, SKIP LOCKED idempotent worker sweep expiring overdue ACTIVE reservations at most once per order."""
    now = _now()
    settled = (
        "PAID",
        "PARTIALLY_REFUNDED",
        "REFUND_PENDING",
        "REFUNDED",
        "OVERPAID_REVIEW",
        "LATE_PAYMENT_EXCEPTION",
    )
    overdue_order_ids = list(
        session.scalars(
            select(CommerceOrder.id)
            .where(
                CommerceOrder.stock_deducted.is_(False),
                CommerceOrder.payment_status.not_in(settled),
                # All the money is here and only its reference is in doubt: the goods wait for the store's answer.
                or_(
                    CommerceOrder.paid_amount_vnd == 0,
                    CommerceOrder.paid_amount_vnd < CommerceOrder.total_payable_vnd,
                ),
                or_(
                    CommerceOrder.id.in_(
                        select(CommerceStockReservation.order_id).where(
                            CommerceStockReservation.status == "ACTIVE", CommerceStockReservation.expires_at <= now
                        )
                    ),
                    # An order placed before the goods exist holds nothing, but its payment time still ends.
                    and_(
                        CommerceOrder.fulfillment_mode == "PREORDER_PICKUP",
                        CommerceOrder.order_status.in_(("AWAITING_PAYMENT", "PAYMENT_PENDING")),
                        CommerceOrder.reservation_expires_at <= now,
                    ),
                ),
            )
            .order_by(CommerceOrder.id)
            .limit(max(1, min(int(limit), 500)))
        )
    )
    expired_orders = 0
    for oid in overdue_order_ids:
        order = session.scalar(
            select(CommerceOrder).where(CommerceOrder.id == oid).with_for_update(skip_locked=True)
        )
        if order is None:
            continue
        if order.stock_deducted or order.payment_status in settled:
            continue
        # The money or the time may have changed while this sweep waited for its turn.
        session.refresh(order)
        if order.paid_amount_vnd > 0 and (
            order.paid_amount_vnd >= order.total_payable_vnd
            or (order.reservation_expires_at is not None and order.reservation_expires_at > now)
        ):
            continue
        cnt = release_order_reservations_in_tx(
            session,
            order=order,
            target_status="EXPIRED",
            reason="RESERVATION_EXPIRED",
        )
        if cnt <= 0 and order.fulfillment_mode != "PREORDER_PICKUP":
            continue

        for att in session.scalars(
            select(CommercePaymentAttempt)
            .where(
                CommercePaymentAttempt.order_id == order.id,
                CommercePaymentAttempt.status == "PENDING",
            )
            .with_for_update()
        ):
            att.status = "EXPIRED"
            att.updated_at = now

        for btr in session.scalars(
            select(CommerceBankTransferRequest)
            .where(
                CommerceBankTransferRequest.order_id == order.id,
                CommerceBankTransferRequest.status.in_(("AWAITING_TRANSFER", "CUSTOMER_REPORTED")),
            )
            .with_for_update()
        ):
            btr.status = "EXPIRED"
            btr.updated_at = now

        if order.order_status in ("AWAITING_PAYMENT", "PAYMENT_PENDING") and order.paid_amount_vnd > 0:
            _part_payment_ran_out_in_tx(session, order=order, now=now)
            expired_orders += 1
        elif order.order_status in ("AWAITING_PAYMENT", "PAYMENT_PENDING"):
            order.order_status = "EXPIRED"
            order.payment_status = "EXPIRED"
            order.fulfillment_status = "CANCELLED"
            order.version = int(order.version) + 1
            order.updated_at = now
            from app.modules.commerce.loyalty_service import refund_redeemed_points_for_order_in_tx
            from app.modules.commerce.voucher_service import restore_customer_voucher_for_unpaid_order_in_tx

            refund_redeemed_points_for_order_in_tx(
                session,
                order=order,
                reason_vi=f"đơn {order.order_code} hết hạn giữ chỗ",
                now=now,
            )
            restore_customer_voucher_for_unpaid_order_in_tx(session, order=order, now=now)
            summary_vi = (
                "Hết thời gian giữ hàng thanh toán; đã tự động giải phóng tồn kho đúng một lần."
                if cnt
                else "Hết thời gian thanh toán; đơn đặt trước đã đóng."
            )
            session.add(
                CommerceOrderEvent(
                    order_id=order.id,
                    actor_type="SYSTEM",
                    event_type="RESERVATION_EXPIRED",
                    summary_vi=summary_vi,
                    created_at=now,
                )
            )
            record_central_audit_event(
                session,
                source_namespace=order.source_namespace,
                event_domain="OPERATIONS",
                event_action="COMMERCE_RESERVATION_EXPIRED",
                summary_vi=f"Hết hạn giữ hàng đơn {order.order_code}; đã giải phóng {cnt} dòng giữ tồn.",
                severity="INFO",
                location_id=order.fulfilling_location_id,
                target_type="COMMERCE_ORDER",
                target_id=order.public_id,
                outcome="SUCCEEDED",
                details={
                    "order_code": order.order_code,
                    "released_reservations_count": cnt,
                },
                now=now,
            )
            expired_orders += 1
    return expired_orders
