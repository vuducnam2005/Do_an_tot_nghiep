"""Fulfillment state machine (Modes A/B/C/D), one-time pickup code verification, returns/QC & durable Retail sync worker."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import hmac
import json
import logging
import secrets
import threading
from typing import Any, Callable

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.business_time import vietnam_date
from app.core.config import Settings, get_settings
from app.core.errors import AppServiceError
from app.db.session import session_scope
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.models import (
    CommerceBankTransferRequest,
    CommerceOrder,
    CommerceOrderEvent,
    CommerceOrderItem,
    CommerceOutboxEvent,
    CommercePaymentAttempt,
    CommercePickupToken,
    CommerceReconciliationException,
    CommerceReturnLine,
    CommerceReturnRequest,
    CommerceStoreConfig,
)
from app.modules.commerce.order_money import counts_as_paid, earned_vnd, goods_may_move
from app.modules.commerce.refund_service import committed_refund_vnd, count_unclear_refunds
from app.modules.commerce.reservation_service import (
    commit_reservations_and_deduct_stock_in_tx,
    expire_overdue_reservations_in_tx,
    release_order_reservations_in_tx,
)
from app.modules.commerce.scheduled_pickup import (
    LIVE_TRANSFER_STATUSES,
    SCHEDULED_MODES,
    WAITING_STATUS,
    assert_goods_at_counter_in_tx,
    close_open_proposal_in_tx,
    close_supply_in_tx,
    expire_unanswered_schedules_in_tx,
    is_scheduled,
    propose_schedule_in_tx,
    recheck_goods_in_tx,
    serve_waiting_orders,
    start_transfer_in_tx,
)
from app.modules.commerce.search_utils import invalidate_catalog_cache
from app.modules.commerce.schemas import AdminFulfillmentTransitionRequest, AdminReturnQcRequest
from app.modules.customers.models import CustomerOrderLink
from app.modules.finance.cost_snapshots import take_back_sold_units
from app.modules.finance.models import SaleLineCostSnapshot
from app.modules.finance.online_returns import record_online_returns_in_tx
from app.modules.inventory.models import StockTransfer
from app.modules.inventory.lot_flow import take_back_in_tx
from app.modules.inventory.service import (
    _append_ledger_and_apply_balance,
    _ensure_and_lock_balances,
    _sync_legacy_projections_for_products_in_tx,
)
from app.modules.inventory.valuation import value_customer_return
from app.modules.organization.access import (
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.sales.models import SalesImportBatch, SalesOrder, SalesOrderItem
from app.modules.sales.profiles import SalesSourceProfile, resolve_sales_source_profile
from app.modules.sales.publication import COUNTED_PAYMENT_STATUSES, queue_publication_in_tx
from app.modules.sources.security import encrypt_source_secret

logger = logging.getLogger(__name__)

_PICKUP_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
OPEN_RETURN_STATUSES = ("REQUESTED", "APPROVED_AWAITING_RETURN")
# Once goods left the store, taking them back is a return (with physical QC), never a cancellation.
DISPATCHED_FULFILLMENT_STATUSES = ("HANDED_TO_CARRIER", "DELIVERY_FAILED", "DELIVERED", "PICKED_UP")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _pickup_hmac(code: str, settings: Settings) -> str:
    from app.modules.sources.security import _resolve_master_secret_bytes

    key = _resolve_master_secret_bytes(settings)
    return hmac.new(key, code.strip().upper().encode("utf-8"), hashlib.sha256).hexdigest()


def get_open_cancel_request(session: Session, *, order_id: int) -> CommerceReturnRequest | None:
    return session.scalar(
        select(CommerceReturnRequest)
        .where(
            CommerceReturnRequest.order_id == order_id,
            CommerceReturnRequest.request_type == "CANCEL_BEFORE_SHIP",
            CommerceReturnRequest.status.in_(OPEN_RETURN_STATUSES),
        )
        .order_by(CommerceReturnRequest.id)
        .limit(1)
    )


def assert_order_can_move_on(session: Session, *, order: CommerceOrder) -> None:
    """A cancelled order, or one the customer asked to cancel, must not be prepared, shipped or handed over."""
    if order.order_status in ("CANCELLED", "EXPIRED"):
        raise AppServiceError(409, "ORDER_CLOSED", "Đơn đã hủy hoặc hết hạn; không thể tiếp tục chuẩn bị hay giao hàng.")
    if get_open_cancel_request(session, order_id=order.id) is not None:
        raise AppServiceError(
            409,
            "CANCEL_REQUEST_PENDING",
            "Đơn này đang có yêu cầu hủy. Vui lòng duyệt hoặc từ chối yêu cầu hủy trước khi chuẩn bị hay giao hàng.",
        )


def accepted_return_quantities(session: Session, *, order_id: int) -> dict[int, int]:
    """Units per order item already accepted back by QC, sellable or not. Rejected lines do not count."""
    return {
        int(item_id): int(qty)
        for item_id, qty in session.execute(
            select(CommerceReturnLine.order_item_id, func.sum(CommerceReturnLine.quantity))
            .join(CommerceReturnRequest, CommerceReturnRequest.id == CommerceReturnLine.return_request_id)
            .where(
                CommerceReturnRequest.order_id == order_id,
                CommerceReturnRequest.status.in_(("QC_COMPLETED", "CLOSED")),
                CommerceReturnLine.qc_disposition != "REJECTED",
            )
            .group_by(CommerceReturnLine.order_item_id)
        )
    }


def returnable_quantity(item: CommerceOrderItem, accepted: dict[int, int]) -> int:
    # Older reviews raised returned_quantity for restocked lines only, so the accepted lines are checked too.
    return max(0, int(item.quantity) - max(int(item.returned_quantity), accepted.get(int(item.id), 0)))


def cancel_unpaid_order_in_tx(
    session: Session,
    *,
    order: CommerceOrder,
    release_reason: str,
    cancel_reason: str,
    actor_user_id: int | None,
    now: datetime,
) -> None:
    """End an order nobody paid for: holds, payment requests and open pickup offers all close with it."""
    release_order_reservations_in_tx(session, order=order, target_status="RELEASED", reason=release_reason)
    close_supply_in_tx(session, order=order, reason=cancel_reason, actor_user_id=actor_user_id, now=now)
    for att in session.scalars(
        select(CommercePaymentAttempt)
        .where(CommercePaymentAttempt.order_id == order.id, CommercePaymentAttempt.status == "PENDING")
        .with_for_update()
    ):
        att.status, att.updated_at = "EXPIRED", now
    for request in session.scalars(
        select(CommerceBankTransferRequest)
        .where(
            CommerceBankTransferRequest.order_id == order.id,
            CommerceBankTransferRequest.status.in_(("AWAITING_TRANSFER", "CUSTOMER_REPORTED", "REJECTED")),
        )
        .with_for_update()
    ):
        request.status, request.updated_at = "CANCELLED", now
    order.order_status = order.fulfillment_status = "CANCELLED"
    order.cancelled_at = order.updated_at = now
    order.cancel_reason = cancel_reason[:255]
    from app.modules.commerce.loyalty_service import refund_redeemed_points_for_order_in_tx
    from app.modules.commerce.voucher_service import restore_customer_voucher_for_unpaid_order_in_tx

    refund_redeemed_points_for_order_in_tx(
        session,
        order=order,
        reason_vi=f"hủy đơn {order.order_code}",
        now=now,
    )
    restore_customer_voucher_for_unpaid_order_in_tx(session, order=order, now=now)


def cancel_order_for_customer_in_tx(
    session: Session, *, order: CommerceOrder, customer_id: int, customer_ref: str, now: datetime
) -> None:
    """The customer's own cancel. An unpaid order ends at once; a paid one becomes a request the store has to review."""
    # Sending the same cancellation again only reports where it stands; it never opens a second request.
    if order.order_status == "CANCELLED" or get_open_cancel_request(session, order_id=order.id) is not None:
        return
    if order.order_status in ("COMPLETED", "EXPIRED"):
        raise AppServiceError(409, "ORDER_CANNOT_CANCEL", "Đơn hàng đã hoàn tất hoặc đã hết hạn nên không thể hủy.")

    def _event(event_type: str, summary_vi: str) -> None:
        session.add(
            CommerceOrderEvent(
                order_id=order.id,
                actor_type="CUSTOMER",
                actor_ref_id=customer_ref,
                event_type=event_type,
                summary_vi=summary_vi,
                created_at=now,
            )
        )

    if order.payment_status in ("NOT_PAYABLE_YET", "UNPAID", "FAILED", "PENDING") and Decimal(order.paid_amount_vnd) == 0:
        cancel_unpaid_order_in_tx(
            session,
            order=order,
            release_reason="CUSTOMER_CANCELLED",
            cancel_reason="Khách hàng hủy trước khi thanh toán",
            actor_user_id=None,
            now=now,
        )
        _event("ORDER_CANCELLED", "Khách hàng đã hủy đơn chưa thanh toán; đã giải phóng giữ hàng.")
        return
    # Paid order: an honest CANCEL_BEFORE_SHIP request (never fakes an instant refund).
    request_cancel_of_paid_order_in_tx(
        session, order=order, reason="Khách hàng yêu cầu hủy đơn đã thanh toán trước khi giao hàng", now=now
    )
    _event("CANCEL_REQUESTED_PAID", "Đã gửi yêu cầu hủy & hoàn tiền cho đơn đã thanh toán; chờ cửa hàng duyệt.")


def request_cancel_of_paid_order_in_tx(session: Session, *, order: CommerceOrder, reason: str, now: datetime) -> None:
    """Open the one request a store reviews before a paid order ends: goods are checked first, money goes back after."""
    if order.fulfillment_status in DISPATCHED_FULFILLMENT_STATUSES:
        raise AppServiceError(
            409,
            "ORDER_ALREADY_DISPATCHED",
            "Đơn đã bàn giao cho đơn vị vận chuyển nên không thể hủy. Vui lòng liên hệ cửa hàng để được hỗ trợ trả hàng.",
        )
    close_open_proposal_in_tx(session, order, decision="SUPERSEDED", now=now)
    ret = CommerceReturnRequest(
        public_id=f"cret_{secrets.token_hex(10)}",
        tenant_id=order.tenant_id,
        source_namespace=order.source_namespace,
        order_id=order.id,
        customer_account_id=order.customer_account_id,
        location_id=order.fulfilling_location_id,
        request_type="CANCEL_BEFORE_SHIP",
        status="REQUESTED",
        reason_vi=reason[:500],
        created_at=now,
        updated_at=now,
    )
    session.add(ret)
    session.flush()
    accepted = accepted_return_quantities(session, order_id=order.id)
    for it in session.scalars(select(CommerceOrderItem).where(CommerceOrderItem.order_id == order.id)):
        rem = returnable_quantity(it, accepted)
        if rem > 0:
            session.add(
                CommerceReturnLine(
                    return_request_id=ret.id,
                    order_item_id=it.id,
                    quantity=rem,
                    qc_disposition="PENDING_QC",
                    refundable_amount_vnd=(Decimal(it.line_net_vnd) * Decimal(rem) / Decimal(it.quantity)).quantize(
                        Decimal("1")
                    ),
                )
            )


def _close_cancelled_order_in_tx(
    session: Session, *, order: CommerceOrder, reason: str, actor_user_id: int | None, now: datetime
) -> None:
    if not order.stock_deducted:
        release_order_reservations_in_tx(session, order=order, target_status="RELEASED", reason="CANCEL_APPROVED")
    close_supply_in_tx(session, order=order, reason="Đơn trực tuyến đã hủy", actor_user_id=actor_user_id, now=now)
    order.order_status = "CANCELLED"
    order.fulfillment_status = "CANCELLED"
    order.cancelled_at = now
    order.cancel_reason = reason[:255]
    order.version = int(order.version) + 1
    order.updated_at = now
    token = session.scalar(
        select(CommercePickupToken).where(CommercePickupToken.order_id == order.id).with_for_update()
    )
    if token is not None and token.status != "CONSUMED":
        token.status = "REVOKED"
    for other in session.scalars(
        select(CommerceReturnRequest)
        .where(CommerceReturnRequest.order_id == order.id, CommerceReturnRequest.status.in_(OPEN_RETURN_STATUSES))
        .with_for_update()
    ):
        other.status = "CANCELLED"
        other.staff_note = "Đóng theo đơn đã hủy toàn bộ."
        other.updated_at = now


def _issue_pickup_token_in_tx(
    session: Session,
    *,
    settings: Settings,
    order: CommerceOrder,
    hold_hours: int = 48,
) -> datetime:
    now = _now()
    expires_at = now + timedelta(hours=hold_hours)
    existing = session.scalar(
        select(CommercePickupToken).where(CommercePickupToken.order_id == order.id)
    )
    if existing is not None:
        existing.status = "REVOKED"
        session.delete(existing)
        session.flush()
    raw_code = "".join(secrets.choice(_PICKUP_ALPHABET) for _ in range(8))
    session.add(
        CommercePickupToken(
            order_id=order.id,
            code_hmac_hash=_pickup_hmac(raw_code, settings),
            code_ciphertext=encrypt_source_secret(raw_code, settings=settings),
            status="ACTIVE",
            failed_attempts=0,
            max_attempts=5,
            expires_at=expires_at,
            created_at=now,
        )
    )
    order.pickup_ready_at = now
    order.pickup_expires_at = expires_at
    return expires_at


def _sync_completed_order_to_sales_in_tx(
    session: Session, *, order: CommerceOrder, profile: SalesSourceProfile
) -> SalesOrder | None:
    """Enter a completed, paid online order into the revenue book once and ask once for the reports to be rebuilt.

    The caller holds the order lock. Money given back later does not undo the sale: returns are recorded beside it.
    """
    if order.order_status != "COMPLETED" or order.payment_status not in COUNTED_PAYMENT_STATUSES:
        return None
    if Decimal(order.paid_amount_vnd or 0) <= Decimal("0"):
        return None
    if order.synced_sales_order_id is not None:
        return session.get(SalesOrder, order.synced_sales_order_id)
    existing = session.scalar(
        select(SalesOrder).where(
            SalesOrder.source_namespace == order.source_namespace,
            SalesOrder.external_order_id == order.order_code,
        )
    )
    if existing is not None:
        order.synced_sales_order_id = existing.id
        return existing

    # Keep SANDBOX_TEST checkouts isolated from LIVE REAL_DATA Retail KPIs by accurate classification.
    now = _now()
    sale_date = vietnam_date(order.completed_at or now)
    order_items = list(
        session.scalars(
            select(CommerceOrderItem).where(CommerceOrderItem.order_id == order.id)
        )
    )
    cost_by_item = dict(
        session.execute(
            select(SaleLineCostSnapshot.commerce_order_item_id, SaleLineCostSnapshot.cogs_amount_at_issue).where(
                SaleLineCostSnapshot.commerce_order_id == order.id
            )
        ).all()
    )
    grouped: dict[str, dict[str, Any]] = {}
    for it in order_items:
        sku = it.sku_snapshot
        entry = grouped.get(sku)
        qty_i = max(1, int(it.base_quantity))
        rev_d = Decimal(it.line_net_vnd)
        cost_d = cost_by_item.get(it.id)
        if entry is None:
            grouped[sku] = {
                "product_name": it.product_name_snapshot,
                "category": it.category_snapshot or "Khác",
                "quantity": qty_i,
                "line_revenue": rev_d,
                "cost": cost_d,
            }
        else:
            entry["quantity"] += qty_i
            entry["line_revenue"] += rev_d
            # One line without a recorded cost leaves the whole row without one.
            entry["cost"] = entry["cost"] + cost_d if entry["cost"] is not None and cost_d is not None else None
    if not grouped:
        return None

    actor_uid: int | None = session.scalar(
        select(CommercePickupToken.consumed_by_user_id).where(
            CommercePickupToken.order_id == order.id,
            CommercePickupToken.consumed_by_user_id.is_not(None),
        )
    )
    if actor_uid is None:
        actor_uid = session.scalar(
            select(AuthUser.id).where(AuthUser.is_admin.is_(True), AuthUser.is_active.is_(True)).limit(1)
        )
    if actor_uid is None:
        actor_uid = session.scalar(select(AuthUser.id).order_by(AuthUser.id.asc()).limit(1))
    if actor_uid is None:
        raise RuntimeError("no staff account to record the sale under")  # keeps the event for a retry

    raw_csv = "\n".join(
        f"{order.order_code},{sku},{vals['quantity']},{int(vals['line_revenue'])}"
        for sku, vals in sorted(grouped.items())
    ).encode("utf-8")
    checksum = hashlib.sha256(raw_csv).hexdigest()
    total_qty = sum(int(v["quantity"]) for v in grouped.values())
    total_rev = sum((Decimal(v["line_revenue"]) for v in grouped.values()), Decimal("0")).quantize(Decimal("1"))

    batch = SalesImportBatch(
        public_id=f"imp_{secrets.token_hex(8)}",
        source_namespace=order.source_namespace,
        source_profile=profile.profile_id,
        data_classification=order.data_classification,
        currency="VND",
        original_filename=f"{order.order_code.lower()}.csv",
        file_checksum_sha256=checksum,
        file_size_bytes=max(1, len(raw_csv)),
        raw_artifact_relpath=f"commerce_sync/{order.order_code.lower()}.csv",
        import_status="COMMITTED",
        publish_status="NOT_STARTED",
        file_format="CSV",
        formula_policy="REJECT",
        total_rows=len(grouped),
        valid_rows=len(grouped),
        total_orders_in_file=1,
        new_orders_count=1,
        inserted_orders_count=1,
        inserted_items_count=len(grouped),
        created_by_user_id=int(actor_uid),
        committed_at=now,
        created_at=now,
        updated_at=now,
    )
    session.add(batch)
    session.flush()

    so = SalesOrder(
        public_id=f"ord_{secrets.token_hex(10)}",
        source_namespace=order.source_namespace,
        external_order_id=order.order_code,
        order_date=sale_date,
        channel="ONLINE_STOREFRONT" if order.environment_mode == "LIVE_PRODUCTION" else "ONLINE_SANDBOX_TEST",
        location_id=order.fulfilling_location_id,
        branch_attribution_basis="EXPLICIT_ORDER",
        currency="VND",
        data_classification=order.data_classification,
        item_count=len(grouped),
        total_quantity=total_qty,
        total_revenue=total_rev,
        content_hash_sha256=checksum,
        import_batch_id=batch.id,
        created_at=now,
    )
    session.add(so)
    session.flush()

    for row_idx, (sku, vals) in enumerate(sorted(grouped.items()), start=2):
        qty = int(vals["quantity"])
        rev = Decimal(vals["line_revenue"]).quantize(Decimal("1"))
        unit_net = (rev / Decimal(qty)).quantize(Decimal("1"))
        cost = vals["cost"]
        session.add(
            SalesOrderItem(
                order_id=so.id,
                product_id=sku,
                product_name=vals["product_name"],
                category=vals["category"],
                quantity=qty,
                unit_price=unit_net,
                line_revenue=rev,
                unit_cost_snapshot=None if cost is None else (cost / qty).quantize(Decimal("0.01"), ROUND_HALF_UP),
                line_cogs=cost,
                line_gross_profit=None if cost is None else rev - cost,
                cost_basis_source="UNVERIFIED_MISSING_COST" if cost is None else "VERIFIED_LEDGER_WAC",
                source_row_number=row_idx,
            )
        )
    if order.customer_profile_id is not None:
        dup_link = session.scalar(
            select(CustomerOrderLink.id).where(CustomerOrderLink.sales_order_id == so.id)
        )
        if dup_link is None:
            session.add(
                CustomerOrderLink(
                    public_id=f"col_{secrets.token_hex(10)}",
                    source_namespace=order.source_namespace,
                    customer_id=order.customer_profile_id,
                    sales_order_id=so.id,
                    location_id=order.fulfilling_location_id,
                    link_source="OPERATIONAL_POS_REF",
                    data_classification=order.data_classification,
                )
            )
    order.synced_sales_order_id = so.id
    session.flush()
    # Test orders of a shop that runs on real data are recorded, but never enter its reports.
    if order.data_classification == profile.data_classification:
        queue_publication_in_tx(session, batch=batch, now=now)
    record_online_returns_in_tx(
        session,
        order=order,
        requests=list(session.scalars(select(CommerceReturnRequest).where(CommerceReturnRequest.order_id == order.id))),
        profile=profile,
        actor_user_id=int(actor_uid),
        now=now,
    )
    return so


def _require_goods_at_counter(session: Session, *, order: CommerceOrder, now: datetime) -> None:
    if not is_scheduled(order) or recheck_goods_in_tx(session, order=order, now=now):
        return
    if order.fulfillment_mode == "TRANSFER_PICKUP":
        if order.linked_transfer_id is None:
            raise AppServiceError(409, "TRANSFER_NOT_INITIATED", "Cần lập và hoàn tất nhập phiếu điều chuyển trước khi sẵn sàng nhận.")
        if session.get(StockTransfer, order.linked_transfer_id).status in LIVE_TRANSFER_STATUSES:
            raise AppServiceError(
                409, "TRANSFER_NOT_RECEIVED", "Hàng điều chuyển vẫn đang vận chuyển hoặc chưa nhập kho tại chi nhánh đích."
            )
    assert_goods_at_counter_in_tx(session, order=order, now=now)


def _complete_order_in_tx(session: Session, *, order: CommerceOrder, now: datetime) -> None:
    """The customer has the goods. An order whose goods never left stock cannot get here."""
    if not order.stock_deducted:
        raise AppServiceError(
            409, "STOCK_NOT_ISSUED", "Đơn chưa có chứng từ xuất kho nên không thể hoàn tất. Vui lòng kiểm tra lại hàng giữ của đơn."
        )
    order.order_status = "COMPLETED"
    order.completed_at = now
    from app.modules.commerce.loyalty_service import earn_points_for_paid_order_in_tx

    earn_points_for_paid_order_in_tx(session, order=order, now=now)
    session.add(
        CommerceOutboxEvent(
            public_id=f"cout_{secrets.token_hex(10)}",
            source_namespace=order.source_namespace,
            event_type="ORDER_COMPLETED_SYNC_SALES",
            aggregate_type="COMMERCE_ORDER",
            aggregate_id=order.public_id,
            dedup_key=f"sync_sales:{order.public_id}",
            payload_json=json.dumps({"order_code": order.order_code}),
            status="PENDING",
            next_retry_at=now,
            created_at=now,
        )
    )


def transition_order_fulfillment(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    order_public_id: str,
    payload: AdminFulfillmentTransitionRequest,
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    order = session.scalar(
        select(CommerceOrder)
        .where(CommerceOrder.source_namespace == ns, CommerceOrder.public_id == order_public_id)
        .with_for_update()
    )
    if order is None:
        raise AppServiceError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng trực tuyến.")
    dest_loc = session.get(OrgLocation, order.fulfilling_location_id)
    if dest_loc is None:
        raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy chi nhánh xử lý.")
    assert_location_id_permitted(scope, dest_loc.public_id)

    now = _now()
    act = payload.action
    cfg = session.scalar(
        select(CommerceStoreConfig).where(
            CommerceStoreConfig.source_namespace == ns,
            CommerceStoreConfig.location_id == dest_loc.id,
        )
    )
    hold_hours = int(cfg.pickup_hold_hours) if cfg else 48
    if act != "CANCEL_UNPAID":
        assert_order_can_move_on(session, order=order)

    if act == "CANCEL_UNPAID":
        if order.order_status in ("COMPLETED", "CANCELLED", "EXPIRED") or order.payment_status not in (
            "UNPAID",
            "FAILED",
            "PENDING",
            "NOT_PAYABLE_YET",
        ) or Decimal(order.paid_amount_vnd) > 0:
            raise AppServiceError(
                409,
                "CANNOT_CANCEL_PAID_DIRECTLY",
                "Đơn đã thanh toán hoặc đã kết thúc; vui lòng xử lý qua luồng Hủy & Hoàn tiền.",
            )
        cancel_unpaid_order_in_tx(
            session,
            order=order,
            release_reason="STAFF_CANCELLED",
            cancel_reason=payload.note_vi or "Hủy bởi nhân viên quản trị",
            actor_user_id=current_user.id,
            now=now,
        )
        summary = f"Đã hủy đơn chưa thanh toán: {order.cancel_reason}"
    elif act == "PROPOSE_SCHEDULE":
        summary = propose_schedule_in_tx(
            session,
            settings=settings,
            order=order,
            current_user=current_user,
            ready_at=payload.proposed_ready_at,
            reason=payload.note_vi,
            source_public_id=payload.source_location_id,
            now=now,
        )
    elif act == "INITIATE_TRANSFER":
        summary = start_transfer_in_tx(
            session,
            order=order,
            current_user=current_user,
            destination=dest_loc,
            source_public_id=payload.source_location_id,
            now=now,
        )
    elif act == "REQUEST_CANCEL":
        reason = (payload.note_vi or "").strip()
        if len(reason) < 4:
            raise AppServiceError(422, "REASON_REQUIRED", "Vui lòng ghi lý do hủy đơn.")
        if order.order_status != "CONFIRMED":
            raise AppServiceError(409, "ORDER_CANNOT_CANCEL", "Chỉ lập yêu cầu hủy cho đơn đã xác nhận và chưa bàn giao.")
        request_cancel_of_paid_order_in_tx(session, order=order, reason=reason, now=now)
        summary = "Cửa hàng đã lập yêu cầu hủy đơn; chờ kiểm hàng và hoàn tiền."
    elif act == "RECHECK_HOLD":
        if not is_scheduled(order):
            raise AppServiceError(409, "INVALID_FULFILLMENT_MODE", "Chỉ áp dụng cho đơn nhận theo lịch hẹn.")
        if not goods_may_move(session, order):
            raise AppServiceError(409, "PAYMENT_REQUIRED", "Đơn chưa thanh toán xong nên chưa giữ hàng để bàn giao.")
        summary = (
            "Đã kiểm tra: hàng đủ và đang được giữ tại cửa hàng."
            if recheck_goods_in_tx(session, order=order, now=now)
            else "Đã kiểm tra: cửa hàng chưa đủ hàng dùng được cho đơn này, cần bổ sung hàng."
        )
    elif act == "START_PREPARING":
        if not goods_may_move(session, order) or order.fulfillment_status in (
            "READY_FOR_PICKUP",
            "PICKED_UP",
            "PACKED_READY_TO_SHIP",
            "HANDED_TO_CARRIER",
            "DELIVERED",
            "CANCELLED",
        ):
            raise AppServiceError(409, "PAYMENT_REQUIRED", "Trạng thái đơn hiện không thể chuyển sang đang chuẩn bị.")
        _require_goods_at_counter(session, order=order, now=now)
        if order.fulfillment_mode == "DELIVERY" and not order.stock_deducted:
            issued, _ = commit_reservations_and_deduct_stock_in_tx(
                session, order=order, actor_user_id=current_user.id
            )
            if not issued:
                raise AppServiceError(
                    409,
                    "STOCK_NOT_ISSUED",
                    "Chưa thể xác nhận đóng gói vì kho chưa xuất giữ đủ hàng cho đơn này.",
                )
        order.fulfillment_status = "PREPARING"
        summary = (
            "Cửa hàng đã xác nhận và bắt đầu đóng gói đơn hàng."
            if order.fulfillment_mode == "DELIVERY"
            else "Cửa hàng bắt đầu chuẩn bị đơn hàng."
        )
    elif act == "MARK_READY_FOR_PICKUP":
        if order.fulfillment_mode not in ("PICKUP_IN_STOCK", *SCHEDULED_MODES):
            raise AppServiceError(409, "INVALID_FULFILLMENT_MODE", "Chỉ áp dụng cho đơn nhận tại cửa hàng.")
        if not goods_may_move(session, order) or order.fulfillment_status not in (
            "PENDING",
            "PREPARING",
            *WAITING_STATUS.values(),
            "READY_FOR_PICKUP",
            "PICKUP_OVERDUE",
        ):
            raise AppServiceError(409, "PAYMENT_REQUIRED", "Không thể báo sẵn sàng nhận với trạng thái hiện tại của đơn.")
        existing_tok = session.scalar(select(CommercePickupToken).where(CommercePickupToken.order_id == order.id))
        if existing_tok is not None and existing_tok.status == "LOCKED":
            raise AppServiceError(409, "PICKUP_CODE_LOCKED", "Mã nhận đang bị khóa do nhập sai nhiều lần; cần quản trị mở khóa.")
        _require_goods_at_counter(session, order=order, now=now)
        order.fulfillment_status = "READY_FOR_PICKUP"
        _issue_pickup_token_in_tx(session, settings=settings, order=order, hold_hours=hold_hours)
        summary = "Đơn hàng đã sẵn sàng tại quầy và đã cấp mã nhận dùng một lần cho khách."
    elif act == "PACK_READY_TO_SHIP":
        if (
            not goods_may_move(session, order)
            or order.fulfillment_mode != "DELIVERY"
            or order.fulfillment_status in ("HANDED_TO_CARRIER", "DELIVERED", "CANCELLED")
        ):
            raise AppServiceError(409, "INVALID_FULFILLMENT_TRANSITION", "Chỉ áp dụng cho đơn giao hàng đã thanh toán đang chờ đóng gói.")
        if not order.stock_deducted:
            issued, _ = commit_reservations_and_deduct_stock_in_tx(
                session, order=order, actor_user_id=current_user.id
            )
            if not issued:
                raise AppServiceError(
                    409,
                    "STOCK_NOT_ISSUED",
                    "Đơn chưa xuất kho đủ hàng giữ nên không thể hoàn tất đóng gói.",
                )
        order.fulfillment_status = "PACKED_READY_TO_SHIP"
        summary = "Đơn hàng đã đóng gói hoàn tất, sẵn sàng bàn giao giao hàng."
    elif act == "HAND_TO_CARRIER":
        if (
            order.fulfillment_status not in ("PACKED_READY_TO_SHIP", "DELIVERY_FAILED")
            or not goods_may_move(session, order)
        ):
            raise AppServiceError(409, "INVALID_FULFILLMENT_TRANSITION", "Đơn cần đóng gói và thanh toán trước khi bàn giao vận chuyển.")
        if not order.stock_deducted:
            issued, _ = commit_reservations_and_deduct_stock_in_tx(
                session, order=order, actor_user_id=current_user.id
            )
            if not issued:
                raise AppServiceError(
                    409,
                    "STOCK_NOT_ISSUED",
                    "Đơn chưa xuất kho đủ hàng giữ nên không thể xuất giao.",
                )
        order.carrier_name = ((payload.carrier_name or "").strip() or "Giao nhận cửa hàng")[:80]
        order.tracking_code = (payload.tracking_code or "").strip()[:80] or None
        order.fulfillment_status = "HANDED_TO_CARRIER"
        order.delivery_attempt_count = int(order.delivery_attempt_count) + 1
        summary = f"Đơn hàng đang được giao tới khách hàng ({order.carrier_name}{' - ' + order.tracking_code if order.tracking_code else ''})."
    elif act == "MARK_DELIVERED":
        if order.fulfillment_status != "HANDED_TO_CARRIER":
            raise AppServiceError(409, "INVALID_FULFILLMENT_TRANSITION", "Đơn chưa ở trạng thái đang giao.")
        order.fulfillment_status = "DELIVERED"
        _complete_order_in_tx(session, order=order, now=now)
        summary = "Xác nhận đã giao hàng thành công. Đã đưa đơn vào hàng đợi đồng bộ doanh thu."
    elif act == "MARK_DELIVERY_FAILED":
        if order.fulfillment_status != "HANDED_TO_CARRIER":
            raise AppServiceError(409, "INVALID_FULFILLMENT_TRANSITION", "Đơn chưa ở trạng thái đang giao.")
        order.fulfillment_status = "DELIVERY_FAILED"
        order.last_delivery_failure_reason = (payload.note_vi or "Không liên hệ được người nhận")[:255]
        # Never auto-restock on failed delivery before physical return QC!
        summary = f"Giao thất bại (lần {order.delivery_attempt_count}): {order.last_delivery_failure_reason}. Chưa nhập lại kho khi hàng chưa hoàn về kiểm tra."
    else:
        raise AppServiceError(422, "UNKNOWN_ACTION", "Thao tác không hợp lệ.")

    order.version = int(order.version) + 1
    order.updated_at = now
    session.add(
        CommerceOrderEvent(
            order_id=order.id,
            actor_type="STAFF",
            actor_ref_id=current_user.username,
            event_type=f"FULFILLMENT_{act}",
            summary_vi=summary,
            created_at=now,
        )
    )
    session.commit()
    if act in ("CANCEL_UNPAID", "INITIATE_TRANSFER", "RECHECK_HOLD", "MARK_READY_FOR_PICKUP", "START_PREPARING"):
        invalidate_catalog_cache(ns)
    from app.modules.commerce.order_realtime_bus import notify_order_realtime

    notify_order_realtime(
        source_namespace=ns,
        customer_account_id=order.customer_account_id,
        order_public_id=order.public_id,
        location_id=order.fulfilling_location_id,
        event_type=f"FULFILLMENT_{act}",
    )
    return {
        "order_id": order.public_id,
        "order_status": order.order_status,
        "payment_status": order.payment_status,
        "fulfillment_status": order.fulfillment_status,
        "pickup_ready_at": order.pickup_ready_at.isoformat() if order.pickup_ready_at else None,
        "summary_vi": summary,
    }


def verify_one_time_pickup_code(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    order_public_id: str,
    supplied_code: str,
) -> dict[str, Any]:
    """Rate-limited, constant-time one-time pickup verification completing handover without exposing extra PII."""
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    order = session.scalar(
        select(CommerceOrder)
        .where(CommerceOrder.source_namespace == ns, CommerceOrder.public_id == order_public_id)
        .with_for_update()
    )
    if order is None:
        raise AppServiceError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng.")
    loc = session.get(OrgLocation, order.fulfilling_location_id)
    if loc is not None:
        assert_location_id_permitted(scope, loc.public_id)
    assert_order_can_move_on(session, order=order)
    if (
        not goods_may_move(session, order)
        or order.fulfillment_status not in ("READY_FOR_PICKUP", "PICKUP_OVERDUE")
    ):
        raise AppServiceError(409, "ORDER_NOT_READY_FOR_PICKUP", "Đơn hàng hiện chưa ở trạng thái sẵn sàng bàn giao.")

    tok = session.scalar(
        select(CommercePickupToken).where(CommercePickupToken.order_id == order.id).with_for_update()
    )
    now = _now()
    if tok is None or tok.status == "REVOKED":
        raise AppServiceError(409, "PICKUP_CODE_MISSING", "Đơn hàng chưa có mã nhận hợp lệ.")
    if tok.status == "CONSUMED":
        raise AppServiceError(409, "PICKUP_CODE_ALREADY_USED", "Mã nhận hàng này đã được sử dụng trước đó.")
    if tok.status == "LOCKED":
        raise AppServiceError(429, "PICKUP_CODE_LOCKED", "Mã nhận bị khóa tạm do nhập sai quá số lần cho phép.")
    exp = tok.expires_at.replace(tzinfo=timezone.utc) if tok.expires_at.tzinfo is None else tok.expires_at
    if exp <= now:
        tok.status = "EXPIRED"
        session.commit()
        raise AppServiceError(409, "PICKUP_CODE_EXPIRED", "Mã nhận hàng đã hết hạn. Vui lòng cấp lại sau khi khách đổi lịch.")

    expected_hash = tok.code_hmac_hash
    actual_hash = _pickup_hmac(supplied_code, settings)
    if not hmac.compare_digest(expected_hash, actual_hash):
        tok.failed_attempts = int(tok.failed_attempts) + 1
        if tok.failed_attempts >= int(tok.max_attempts):
            tok.status = "LOCKED"
        session.commit()
        raise AppServiceError(
            403,
            "PICKUP_CODE_INVALID",
            f"Mã nhận hàng không chính xác (đã thử {tok.failed_attempts}/{tok.max_attempts} lần).",
        )

    tok.status = "CONSUMED"
    tok.consumed_at = now
    tok.consumed_by_user_id = current_user.id
    if is_scheduled(order):
        # Held goods leave stock at the moment the customer takes them. If they cannot, the code stays valid.
        assert_goods_at_counter_in_tx(session, order=order, now=now)
        issued, _ = commit_reservations_and_deduct_stock_in_tx(session, order=order, actor_user_id=current_user.id)
        if not issued:
            raise AppServiceError(409, "GOODS_NOT_HELD", "Cửa hàng chưa giữ đủ hàng dùng được cho đơn này.")
    order.fulfillment_status = "PICKED_UP"
    _complete_order_in_tx(session, order=order, now=now)
    order.version = int(order.version) + 1
    order.updated_at = now
    session.add(
        CommerceOrderEvent(
            order_id=order.id,
            actor_type="STAFF",
            actor_ref_id=current_user.username,
            event_type="PICKUP_VERIFIED_COMPLETED",
            summary_vi="Đã xác thực mã nhận dùng một lần và hoàn tất bàn giao đơn hàng.",
            created_at=now,
        )
    )
    session.commit()
    if is_scheduled(order):
        invalidate_catalog_cache(ns)
    from app.modules.commerce.order_realtime_bus import notify_order_realtime

    notify_order_realtime(
        source_namespace=ns,
        customer_account_id=order.customer_account_id,
        order_public_id=order.public_id,
        location_id=order.fulfilling_location_id,
        event_type="PICKUP_VERIFIED_COMPLETED",
    )
    return {
        "order_id": order.public_id,
        "order_code": order.order_code,
        "order_status": order.order_status,
        "fulfillment_status": order.fulfillment_status,
        "verified": True,
    }


def confirm_delivery_received_by_customer(
    session: Session,
    *,
    settings: Settings,
    customer_id: int,
    customer_public_id: str,
    source_namespace: str,
    order_public_id: str,
) -> CommerceOrder:
    """Customer confirms delivery received (idempotent, row-locked, triggers full completion & live revenue sync)."""
    session.execute(text("SET LOCAL lock_timeout = '8s'"))
    order = session.scalar(
        select(CommerceOrder)
        .where(
            CommerceOrder.source_namespace == source_namespace,
            CommerceOrder.public_id == order_public_id,
            CommerceOrder.customer_account_id == customer_id,
        )
        .with_for_update()
    )
    if order is None:
        raise AppServiceError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng của bạn.")
    if order.fulfillment_mode != "DELIVERY":
        raise AppServiceError(
            409,
            "INVALID_FULFILLMENT_MODE",
            "Thao tác xác nhận đã nhận hàng chỉ áp dụng cho đơn giao hàng tận nơi.",
        )
    # Idempotent replay if customer clicks twice after completion.
    if order.order_status == "COMPLETED" and order.fulfillment_status == "DELIVERED":
        return order

    assert_order_can_move_on(session, order=order)
    if order.order_status != "CONFIRMED" or not goods_may_move(session, order):
        raise AppServiceError(
            409,
            "ORDER_NOT_PAID",
            "Đơn hàng chưa hoàn tất xác nhận thanh toán nên chưa thể xác nhận nhận hàng.",
        )
    if order.fulfillment_status != "HANDED_TO_CARRIER":
        raise AppServiceError(
            409,
            "ORDER_NOT_IN_DELIVERY",
            "Đơn hàng chưa ở trạng thái đang giao nên chưa thể xác nhận đã nhận.",
        )
    if not order.stock_deducted:
        raise AppServiceError(
            409,
            "STOCK_NOT_ISSUED",
            "Đơn chưa có chứng từ xuất kho nên chưa thể xác nhận hoàn tất.",
        )

    now = _now()
    order.fulfillment_status = "DELIVERED"
    _complete_order_in_tx(session, order=order, now=now)
    order.version = int(order.version) + 1
    order.updated_at = now
    session.add(
        CommerceOrderEvent(
            order_id=order.id,
            actor_type="CUSTOMER",
            actor_ref_id=customer_public_id,
            event_type="CUSTOMER_CONFIRMED_RECEIVED",
            summary_vi="Khách hàng xác nhận đã nhận được hàng thành công.",
            created_at=now,
        )
    )
    session.flush()

    # Best-effort immediate SalesOrder sync inside a savepoint so Today's live revenue updates in < 100ms
    # (and falls back seamlessly to the durable CommerceOutboxEvent if anything cannot sync immediately).
    synced_now = False
    try:
        with session.begin_nested():
            so = _sync_completed_order_to_sales_in_tx(
                session,
                order=order,
                profile=resolve_sales_source_profile(settings),
            )
            if so is not None:
                outbox_row = session.scalar(
                    select(CommerceOutboxEvent).where(
                        CommerceOutboxEvent.dedup_key == f"sync_sales:{order.public_id}"
                    )
                )
                if outbox_row is not None:
                    outbox_row.status = "DONE"
                    outbox_row.processed_at = now
                synced_now = True
    except Exception:
        logger.warning("Immediate sales sync on customer confirm-received deferred to outbox for %s", order.public_id)

    session.commit()
    invalidate_catalog_cache(source_namespace)
    from app.modules.commerce.order_realtime_bus import notify_order_realtime

    notify_order_realtime(
        source_namespace=source_namespace,
        customer_account_id=order.customer_account_id,
        order_public_id=order.public_id,
        location_id=order.fulfilling_location_id,
        event_type="CUSTOMER_CONFIRMED_RECEIVED",
    )
    if synced_now:
        from app.modules.analytics.live_today import notify_live_sale_recorded

        notify_live_sale_recorded(source_namespace)
    return order


def review_return_qc(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    return_public_id: str,
    payload: AdminReturnQcRequest,
) -> dict[str, Any]:
    """Conclude a cancel/return request once: QC per line, restock, approved refund amount (never pays money out)."""
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    session.execute(text("SET LOCAL lock_timeout = '8s'"))
    order_id = session.scalar(
        select(CommerceReturnRequest.order_id).where(
            CommerceReturnRequest.source_namespace == ns, CommerceReturnRequest.public_id == return_public_id
        )
    )
    if order_id is None:
        raise AppServiceError(404, "RETURN_NOT_FOUND", "Không tìm thấy yêu cầu hủy/đổi trả.")
    # Same lock order as payment, cancellation and refund: order first, then its requests.
    order = session.scalar(select(CommerceOrder).where(CommerceOrder.id == order_id).with_for_update())
    ret = session.scalar(
        select(CommerceReturnRequest).where(CommerceReturnRequest.public_id == return_public_id).with_for_update()
    )
    if order is None or ret is None:
        raise AppServiceError(404, "RETURN_NOT_FOUND", "Không tìm thấy yêu cầu hủy/đổi trả.")
    loc = session.get(OrgLocation, ret.location_id)
    if loc is not None:
        assert_location_id_permitted(scope, loc.public_id)

    def _result(*, idempotent_replay: bool) -> dict[str, Any]:
        return {
            "return_id": ret.public_id,
            "status": ret.status,
            "approved_refund_vnd": int(ret.approved_refund_vnd),
            "order_status": order.order_status,
            "idempotent_replay": idempotent_replay,
            "note_vi": "Đã hoàn tất kiểm tra hàng hoàn; tiền hoàn cần được phê duyệt và thực thi riêng."
            if ret.status == "QC_COMPLETED"
            else "Đã từ chối yêu cầu hủy/đổi trả.",
        }

    if ret.status == ("QC_COMPLETED" if payload.approve else "REJECTED"):
        return _result(idempotent_replay=True)
    if ret.status != "REQUESTED":
        raise AppServiceError(409, "RETURN_ALREADY_REVIEWED", "Yêu cầu hủy/đổi trả này đã được xử lý trước đó.")
    now = _now()
    is_cancel = ret.request_type == "CANCEL_BEFORE_SHIP"

    def _conclude(status: str, event_type: str, summary_vi: str) -> None:
        ret.status = status
        ret.staff_note = payload.staff_note
        ret.reviewed_by_user_id = current_user.id
        ret.updated_at = now
        session.add(
            CommerceOrderEvent(
                order_id=order.id,
                actor_type="STAFF",
                actor_ref_id=current_user.username,
                event_type=event_type,
                summary_vi=summary_vi,
                created_at=now,
            )
        )

    if not payload.approve:
        _conclude(
            "REJECTED",
            "RETURN_REQUEST_REJECTED",
            "Cửa hàng từ chối yêu cầu hủy đơn; đơn tiếp tục được xử lý."
            if is_cancel
            else "Cửa hàng từ chối yêu cầu hoàn/trả sau khi kiểm tra.",
        )
        session.commit()
        return _result(idempotent_replay=False)

    if is_cancel and (
        order.order_status == "COMPLETED" or order.fulfillment_status in DISPATCHED_FULFILLMENT_STATUSES
    ):
        raise AppServiceError(
            409,
            "ORDER_ALREADY_DISPATCHED",
            "Đơn đã rời cửa hàng nên không thể duyệt hủy. Vui lòng từ chối yêu cầu này và xử lý theo luồng trả hàng.",
        )

    disp_by_line_id: dict[int, str] = {}
    disp_by_oi_id: dict[int, str] = {}
    for d in payload.line_dispositions:
        raw_disp = str(d.get("qc_disposition", "PENDING_QC"))
        if raw_disp == "DAMAGED_QUARANTINE":
            raw_disp = "QUARANTINE_DAMAGED"
        if "return_line_id" in d:
            disp_by_line_id[int(d["return_line_id"])] = raw_disp
        if "order_item_id" in d:
            disp_by_oi_id[int(d["order_item_id"])] = raw_disp

    lines = list(
        session.scalars(
            select(CommerceReturnLine)
            .where(CommerceReturnLine.return_request_id == ret.id)
            .order_by(CommerceReturnLine.id)
        )
    )
    items = {
        int(it.id): it
        for it in session.scalars(
            select(CommerceOrderItem)
            .where(CommerceOrderItem.order_id == order.id)
            .order_by(CommerceOrderItem.id)
            .with_for_update()
        )
    }
    accepted = accepted_return_quantities(session, order_id=order.id)
    approved_total = Decimal("0")
    approved_units = 0
    received: list[tuple[CommerceReturnLine, CommerceOrderItem, int]] = []
    for ln in lines:
        disp = disp_by_line_id.get(int(ln.id), disp_by_oi_id.get(int(ln.order_item_id), "PENDING_QC"))
        if disp not in ("RESTOCK_SELLABLE", "QUARANTINE_DAMAGED", "NO_PHYSICAL_RETURN", "REJECTED"):
            raise AppServiceError(
                422, "QC_DISPOSITION_REQUIRED", "Vui lòng ghi kết quả kiểm hàng cho từng sản phẩm trước khi duyệt."
            )
        if disp == "REJECTED" and is_cancel:
            raise AppServiceError(
                422, "CANCEL_IS_WHOLE_ORDER", "Yêu cầu hủy áp dụng cho cả đơn; không thể từ chối riêng từng sản phẩm."
            )
        ln.qc_disposition = disp
        if disp == "REJECTED":
            continue
        oi = items[int(ln.order_item_id)]
        # Never accept more than was sold and not yet accepted back, whatever the request says.
        qty = min(int(ln.quantity), returnable_quantity(oi, accepted))
        if qty <= 0:
            continue
        approved_units += qty
        approved_total += (Decimal(ln.refundable_amount_vnd) * qty / Decimal(ln.quantity)).quantize(Decimal("1"))
        accepted[int(oi.id)] = int(oi.quantity) - returnable_quantity(oi, accepted) + qty
        oi.returned_quantity = accepted[int(oi.id)]
        if disp in ("RESTOCK_SELLABLE", "QUARANTINE_DAMAGED") and order.stock_deducted:
            received.append((ln, oi, qty))
    if approved_units == 0 and not is_cancel:
        if lines and all(ln.qc_disposition == "REJECTED" for ln in lines):
            raise AppServiceError(
                422, "NO_LINE_ACCEPTED", "Không có sản phẩm nào đạt; vui lòng dùng thao tác Từ chối yêu cầu."
            )
        raise AppServiceError(
            409,
            "RETURN_NOTHING_LEFT",
            "Toàn bộ sản phẩm trong yêu cầu này đã được nhận lại trước đó; vui lòng từ chối yêu cầu trùng.",
        )

    if received:
        # Goods post back through the ledger in one deterministic lock order. Damaged ones enter quarantine, not the shelf.
        locked = _ensure_and_lock_balances(
            session,
            source_namespace=ns,
            pairs=sorted({(int(ret.location_id), int(oi.product_id)) for _ln, oi, _qty in received}),
            now=now,
        )
        costs = {
            c.commerce_order_item_id: c
            for c in session.scalars(
                select(SaleLineCostSnapshot)
                .where(SaleLineCostSnapshot.commerce_order_id == order.id)
                .order_by(SaleLineCostSnapshot.id)
                .with_for_update()
            )
        }
        for ln, oi, qty in received:
            sellable = ln.qc_disposition == "RESTOCK_SELLABLE"
            base_qty = int(Decimal(qty) * Decimal(str(oi.unit_conversion_factor)))
            # Orders issued before costs were recorded have no snapshot: goods come back with an unknown cost.
            valuation = (
                take_back_sold_units(costs[oi.id], quantity_sold=qty, base_quantity=base_qty, sellable=sellable)
                if oi.id in costs
                else value_customer_return(base_qty, None, None)
            )
            balance = locked[(int(ret.location_id), int(oi.product_id))]
            entry = _append_ledger_and_apply_balance(
                session,
                balance=balance,
                movement_type="CUSTOMER_RETURN_RESTOCK" if sellable else "CUSTOMER_RETURN_DAMAGED_IN",
                quantity_delta=base_qty,
                reference_doc_type="CUSTOMER_RETURN",
                reference_doc_id=ret.public_id,
                reference_code=ret.public_id[:48],
                reason=(
                    f"Nhập lại hàng đạt QC từ yêu cầu trả {ret.public_id}"
                    if sellable
                    else f"Giữ cách ly hàng hỏng từ yêu cầu trả {ret.public_id}"
                ),
                actor_user_id=current_user.id,
                occurred_at=now,
                idempotency_key=f"com_ret_in:{ret.public_id}:{ln.id}"[:64],
                valuation=valuation,
            )
            take_back_in_tx(
                session,
                balance=balance,
                entry=entry,
                sale_id=order.public_id,
                damaged=not sellable,
                actor_user_id=current_user.id,
                now=now,
            )
            if sellable:
                ln.restocked_quantity = qty
        _sync_legacy_projections_for_products_in_tx(
            session,
            source_namespace=ns,
            product_ids=sorted({int(oi.product_id) for _ln, oi, _qty in received}),
            actor_user_id=current_user.id,
            now=now,
        )

    if is_cancel:
        approved_total += Decimal(order.shipping_fee_vnd)  # nothing was shipped
    money_left = Decimal(order.paid_amount_vnd) - max(
        Decimal(order.refunded_amount_vnd), committed_refund_vnd(session, order_id=order.id)
    )
    ret.approved_refund_vnd = max(Decimal("0"), min(approved_total, money_left))
    # An order that never reached the customer and has nothing left to deliver is over.
    fully_taken_back = all(returnable_quantity(oi, accepted) == 0 for oi in items.values())
    closes_order = is_cancel or (order.order_status != "COMPLETED" and fully_taken_back)
    refund_note = f"Số tiền được duyệt hoàn: {int(ret.approved_refund_vnd):,} ₫.".replace(",", ".")
    _conclude(
        "QC_COMPLETED",
        "ORDER_CANCELLED" if closes_order else "RETURN_QC_COMPLETED",
        f"Cửa hàng đã duyệt hủy đơn. {refund_note}"
        if closes_order
        else f"Cửa hàng đã kiểm nhận hàng hoàn/trả. {refund_note}",
    )
    session.flush()
    if closes_order:
        _close_cancelled_order_in_tx(
            session, order=order, reason=ret.reason_vi, actor_user_id=current_user.id, now=now
        )
    # An order still waiting to enter the revenue book takes its returns along when it does.
    record_online_returns_in_tx(
        session,
        order=order,
        requests=[ret],
        profile=resolve_sales_source_profile(settings),
        actor_user_id=current_user.id,
        now=now,
    )
    session.commit()
    invalidate_catalog_cache(ns)
    from app.modules.analytics.live_today import notify_live_sale_recorded
    from app.modules.commerce.order_realtime_bus import notify_order_realtime

    notify_live_sale_recorded(ns)
    notify_order_realtime(
        source_namespace=ns,
        customer_account_id=order.customer_account_id,
        order_public_id=order.public_id,
        location_id=order.fulfilling_location_id,
        event_type="RETURN_QC_UPDATED",
    )
    return _result(idempotent_replay=False)


def process_commerce_outbox_batch(
    session: Session, *, limit: int = 50, settings: Settings | None = None
) -> dict[str, int]:
    """Process due durable outbox events idempotently + expire reservations + flag overdue pickups."""
    settings = settings or get_settings()
    now = _now()
    expired_resv = expire_overdue_reservations_in_tx(session, limit=limit)

    # Flag overdue READY_FOR_PICKUP orders honestly without marking delivered or forfeiting money!
    overdue_pickups = 0
    for ord_row in session.scalars(
        select(CommerceOrder)
        .where(
            CommerceOrder.fulfillment_status == "READY_FOR_PICKUP",
            CommerceOrder.pickup_expires_at.is_not(None),
            CommerceOrder.pickup_expires_at <= now,
        )
        .limit(limit)
        .with_for_update(skip_locked=True)
    ):
        ord_row.fulfillment_status = "PICKUP_OVERDUE"
        ord_row.updated_at = now
        session.add(
            CommerceOrderEvent(
                order_id=ord_row.id,
                actor_type="SYSTEM",
                event_type="PICKUP_OVERDUE",
                summary_vi="Quá thời hạn giữ tại quầy; chờ khách đổi lịch hoặc hủy hoàn tiền theo chính sách (không tự coi là đã giao).",
                created_at=now,
            )
        )
        overdue_pickups += 1

    schedules_expired = expire_unanswered_schedules_in_tx(session, limit=limit, now=now)
    session.commit()
    orders_supplied = serve_waiting_orders(session, limit=limit, now=now)

    # One transaction per event: a failing order never undoes another, and no two orders are locked at once.
    processed = 0
    failed = 0
    for _ in range(limit):
        ev = session.scalar(
            select(CommerceOutboxEvent)
            .where(
                CommerceOutboxEvent.status.in_(("PENDING", "FAILED_RETRY")),
                CommerceOutboxEvent.next_retry_at <= now,
            )
            .order_by(CommerceOutboxEvent.id.asc())
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if ev is None:
            break
        ev.attempt_count = int(ev.attempt_count) + 1
        try:
            with session.begin_nested():
                if ev.event_type == "ORDER_COMPLETED_SYNC_SALES":
                    order = session.scalar(
                        select(CommerceOrder)
                        .where(CommerceOrder.public_id == ev.aggregate_id)
                        .with_for_update()
                        .execution_options(populate_existing=True)
                    )
                    if order is not None:
                        _sync_completed_order_to_sales_in_tx(
                            session, order=order, profile=resolve_sales_source_profile(settings)
                        )
        except Exception as exc:
            logger.exception("commerce outbox event %s failed", ev.public_id)
            ev.last_error = str(exc)[:450]
            if ev.attempt_count >= int(ev.max_attempts):
                ev.status = "DEAD_LETTER"
            else:
                ev.status = "FAILED_RETRY"
                ev.next_retry_at = now + timedelta(seconds=min(300, 15 * ev.attempt_count))
            failed += 1
        else:
            ev.status = "DONE"
            ev.processed_at = now
            ev.last_error = None
            processed += 1
        session.commit()
        if ev.status == "DONE" and ev.event_type == "ORDER_COMPLETED_SYNC_SALES":
            from app.modules.analytics.live_today import notify_live_sale_recorded
            from app.modules.commerce.order_realtime_bus import notify_order_realtime

            notify_live_sale_recorded(ev.source_namespace)
            notify_order_realtime(
                source_namespace=ev.source_namespace,
                order_public_id=ev.aggregate_id,
                event_type="ORDER_SALES_SYNCED",
            )
    if expired_resv > 0:
        for ns_row in session.scalars(select(OrgLocation.source_namespace).distinct()).all():
            invalidate_catalog_cache(str(ns_row))
    if expired_resv > 0 or overdue_pickups > 0 or schedules_expired > 0 or orders_supplied > 0:
        from app.modules.realtime.pulse_engine import emit_realtime_pulse

        emit_realtime_pulse("commerce_orders", "inventory", "sales", "decisions_alerts")
    return {
        "expired_reservations": expired_resv,
        "overdue_pickups": overdue_pickups,
        "schedules_expired": schedules_expired,
        "orders_supplied": orders_supplied,
        "outbox_processed": processed,
        "outbox_failed": failed,
    }


def compute_admin_commerce_kpis(session: Session, *, settings: Settings, current_user: AuthUserPublic) -> dict[str, Any]:
    """Return strictly separated Commerce KPIs (Placed / Paid / Settled / Pending Liability / Completed Revenue / Refunds)."""
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    stmt = select(CommerceOrder).where(CommerceOrder.source_namespace == ns)
    if scope.enforced and not scope.has_all_access:
        if not scope.allowed_location_ids:
            return {
                "orders_placed_count": 0,
                "paid_collected_vnd": 0,
                "settled_amount_vnd": 0,
                "pending_fulfillment_liability_vnd": 0,
                "completed_revenue_vnd": 0,
                "refunded_total_vnd": 0,
                "gateway_fees_vnd": 0,
                "open_exceptions_count": 0,
                "unclear_refunds_count": 0,
                "sandbox_orders_count": 0,
                "live_orders_count": 0,
            }
        stmt = stmt.where(CommerceOrder.fulfilling_location_id.in_(scope.allowed_location_ids))
    orders = list(session.scalars(stmt).all())
    open_exc_stmt = select(func.count(CommerceReconciliationException.id)).where(
        CommerceReconciliationException.source_namespace == ns,
        CommerceReconciliationException.status.in_(("OPEN", "IN_REVIEW")),
    )
    if scope.enforced and not scope.has_all_access:
        open_exc_stmt = open_exc_stmt.join(
            CommerceOrder, CommerceOrder.id == CommerceReconciliationException.order_id
        ).where(CommerceOrder.fulfilling_location_id.in_(scope.allowed_location_ids))
    open_exc = int(session.scalar(open_exc_stmt) or 0)
    orders_paid_count = sum(
        1
        for o in orders
        if o.order_status not in ("CANCELLED", "EXPIRED") and counts_as_paid(o)
    )
    orders_unpaid_pending_count = sum(
        1
        for o in orders
        if o.order_status not in ("CANCELLED", "EXPIRED", "COMPLETED")
        and o.payment_status in ("UNPAID", "PENDING", "FAILED", "NOT_PAYABLE_YET")
    )
    orders_cancelled_count = sum(1 for o in orders if o.order_status in ("CANCELLED", "EXPIRED"))
    orders_refunded_count = sum(
        1
        for o in orders
        if o.payment_status == "REFUNDED"
        or (Decimal(o.paid_amount_vnd or 0) > Decimal("0") and Decimal(o.refunded_amount_vnd or 0) >= Decimal(o.paid_amount_vnd or 0))
    )
    return {
        "orders_placed_count": len(orders),
        "orders_paid_count": orders_paid_count,
        "orders_unpaid_pending_count": orders_unpaid_pending_count,
        "orders_cancelled_count": orders_cancelled_count,
        "orders_refunded_count": orders_refunded_count,
        "paid_collected_vnd": int(sum(Decimal(o.paid_amount_vnd or 0) for o in orders)),
        "net_collected_vnd": int(
            sum(
                max(Decimal("0"), Decimal(o.paid_amount_vnd or 0) - Decimal(o.refunded_amount_vnd or 0))
                for o in orders
                if o.order_status not in ("CANCELLED", "EXPIRED") and counts_as_paid(o)
            )
        ),
        "settled_amount_vnd": int(sum(Decimal(o.settled_amount_vnd or 0) for o in orders)),
        "pending_fulfillment_liability_vnd": int(
            sum(
                earned_vnd(o) for o in orders if o.order_status not in ("COMPLETED", "CANCELLED", "EXPIRED")
            )
        ),
        "completed_revenue_vnd": int(
            sum(
                earned_vnd(o) for o in orders if o.order_status == "COMPLETED"
            )
        ),
        "refunded_total_vnd": int(sum(Decimal(o.refunded_amount_vnd or 0) for o in orders)),
        "gateway_fees_vnd": int(sum(Decimal(o.gateway_fee_vnd or 0) for o in orders)),
        "open_exceptions_count": open_exc,
        "unclear_refunds_count": count_unclear_refunds(
            session,
            source_namespace=ns,
            location_ids=list(scope.allowed_location_ids) if scope.enforced and not scope.has_all_access else None,
        ),
        "sandbox_orders_count": sum(1 for o in orders if o.environment_mode == "SANDBOX_TEST"),
        "live_orders_count": sum(1 for o in orders if o.environment_mode == "LIVE_PRODUCTION"),
    }


class CommerceOutboxWorker:
    """Lightweight daemon thread sweeping reservation expiry, overdue pickups & durable SalesOrder sync."""

    def __init__(
        self,
        settings_getter: Callable[[], Settings],
        *,
        wake_sales_worker: Callable[[], None] | None = None,
    ) -> None:
        self._settings_getter = settings_getter
        self._wake_sales_worker = wake_sales_worker
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        settings = self._settings_getter()
        if not settings.commerce_worker_enabled or not settings.database_url.strip():
            return
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._wake_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="commerce-outbox-worker", daemon=True)
        self._thread.start()

    def wake(self) -> None:
        self._wake_event.set()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop_event.set()
        self._wake_event.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            self._thread = None

    def _run_loop(self) -> None:
        idle_streak = 0
        while not self._stop_event.is_set():
            did_work = False
            base_poll = 2.0
            try:
                settings = self._settings_getter()
                base_poll = max(1.0, float(settings.commerce_worker_poll_interval_seconds))
                if settings.database_url.strip():
                    with session_scope(settings) as session:
                        res = process_commerce_outbox_batch(session, limit=25, settings=settings)
                        did_work = sum(int(v) for v in res.values()) > 0
                        if res.get("outbox_processed", 0) > 0 and self._wake_sales_worker is not None:
                            self._wake_sales_worker()
            except Exception:
                did_work = False
            if self._stop_event.is_set():
                break
            if did_work:
                idle_streak = 0
                wait_s = min(base_poll, 0.5)
            else:
                idle_streak = min(idle_streak + 1, 4)
                wait_s = min(6.0, base_poll * (1.35 ** idle_streak))
            self._wake_event.wait(timeout=wait_s)
            self._wake_event.clear()
