"""The three answers to money that does not match an order: go on with it, wait for the rest, or end it.

Paying money back stays with the refund service, which asks for the password again. Ending an order here only says
that its money has to go back.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import desc, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError
from app.modules.audit.writer import record_central_audit_event
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.bank_transfer_service import confirm_fully_paid_order_in_tx, unexplained_bank_money
from app.modules.commerce.fulfillment_service import (
    cancel_unpaid_order_in_tx,
    get_open_cancel_request,
    request_cancel_of_paid_order_in_tx,
)
from app.modules.commerce.models import (
    CommerceBankTransferRequest,
    CommerceOrder,
    CommerceOrderEvent,
    CommerceReconciliationException,
)
from app.modules.commerce.order_money import (
    UNDECIDED,
    WAITING_FOR_MONEY,
    OrderMoney,
    close_money_notices_in_tx,
    needs_money_decision,
    read_order_money,
)
from app.modules.commerce.payment_service import _now
from app.modules.commerce.reservation_service import extend_hold_for_missing_money_in_tx
from app.modules.commerce.schemas import AdminMoneyDecisionRequest
from app.modules.commerce.search_utils import invalidate_catalog_cache
from app.modules.commerce.state_machine import order_lifecycle_label_vi
from app.modules.organization.access import assert_location_id_permitted, resolve_user_location_scope_from_session
from app.modules.organization.models import OrgLocation
from app.modules.sales.profiles import resolve_sales_source_profile


def _vnd(amount: Any) -> str:
    return f"{int(amount):,} ₫".replace(",", ".")


def _still_held(order: CommerceOrder, now: datetime) -> bool:
    return order.reservation_expires_at is None or order.reservation_expires_at > now


def available_money_decisions(session: Session, order: CommerceOrder, money: OrderMoney, now: datetime) -> list[str]:
    """What can be decided now. The same rules are enforced again when a decision is sent."""
    if order.order_status not in UNDECIDED or get_open_cancel_request(session, order_id=order.id) is not None:
        return []
    if order.order_status in WAITING_FOR_MONEY and money.received == 0:
        return []
    decisions = []
    if money.received > 0 and money.missing == 0 and order.cancelled_at is None and not unexplained_bank_money(session, order):
        decisions.append("CONFIRM_ORDER")
    if order.order_status in WAITING_FOR_MONEY and money.missing > 0 and _still_held(order, now):
        decisions.append("WAIT_FOR_REST")
    return [*decisions, "CANCEL_ORDER"]


def _refuse(session: Session, order: CommerceOrder, money: OrderMoney, action: str, now: datetime) -> AppServiceError:
    if get_open_cancel_request(session, order_id=order.id) is not None:
        return AppServiceError(
            409, "CANCEL_REQUEST_PENDING", "Đơn này đang có yêu cầu hủy. Vui lòng duyệt hoặc từ chối yêu cầu hủy trước."
        )
    if order.order_status not in UNDECIDED or money.received == 0:
        return AppServiceError(409, "MONEY_ALREADY_DECIDED", "Đơn này không còn khoản tiền nào chờ quyết định. Vui lòng tải lại trang.")
    if action == "WAIT_FOR_REST":
        if money.missing == 0:
            return AppServiceError(409, "NOTHING_MISSING", "Đơn đã nhận đủ tiền nên không cần chờ khách chuyển bù.")
        return AppServiceError(409, "HOLD_ENDED", "Thời gian giữ hàng đã hết nên không thể gia hạn.")
    if order.cancelled_at is not None:
        return AppServiceError(409, "ORDER_WAS_CANCELLED", "Đơn đã hủy trước khi tiền đến. Chỉ có thể đóng đơn và hoàn tiền cho khách.")
    if money.missing > 0:
        return AppServiceError(409, "PAYMENT_INCOMPLETE", f"Đơn còn thiếu {_vnd(money.missing)} nên chưa thể xác nhận.")
    return AppServiceError(
        409, "MONEY_NOT_BACKED", "Số tiền ghi nhận của đơn không khớp chứng từ ngân hàng. Cần đối chiếu chứng từ trước khi xác nhận đơn."
    )


def _view(order: CommerceOrder, money: OrderMoney, summary_vi: str, *, replay: bool) -> dict[str, Any]:
    return {
        "order_id": order.public_id,
        "order_code": order.order_code,
        "order_status": order.order_status,
        "payment_status": order.payment_status,
        "fulfillment_status": order.fulfillment_status,
        "reservation_expires_at": order.reservation_expires_at.isoformat() if order.reservation_expires_at else None,
        **money.public(),
        "summary_vi": summary_vi,
        "idempotent_replay": replay,
    }


def decide_order_money(
    session: Session, *, settings: Settings, current_user: AuthUserPublic, order_public_id: str, payload: AdminMoneyDecisionRequest
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    now = _now()
    action, note = payload.action, payload.note_vi.strip()
    session.execute(text("SET LOCAL lock_timeout = '8s'"))
    order = session.scalar(
        select(CommerceOrder)
        .where(CommerceOrder.source_namespace == ns, CommerceOrder.public_id == order_public_id)
        .with_for_update()
    )
    if order is None:
        raise AppServiceError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng.")
    store = session.get(OrgLocation, order.fulfilling_location_id)
    if store is None:
        raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy chi nhánh xử lý đơn hàng.")
    assert_location_id_permitted(
        resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns), store.public_id
    )

    money = read_order_money(session, order)
    reached = {"CONFIRM_ORDER": "CONFIRMED", "CANCEL_ORDER": "CANCELLED"}.get(action)
    if order.order_status == reached:
        return _view(order, money, f"Đơn {order.order_code} đã được xử lý trước đó.", replay=True)
    if action not in available_money_decisions(session, order, money, now):
        raise _refuse(session, order, money, action, now)

    before = f"{order.order_status}/{order.payment_status}"
    if action == "WAIT_FOR_REST":
        until = extend_hold_for_missing_money_in_tx(session, order=order, settings=settings, now=now)
        summary = f"Tiếp tục giữ đơn, chờ khách chuyển bù {_vnd(money.missing)}."
        order.reservation_expires_at = until
    elif action == "CANCEL_ORDER" and order.stock_deducted:
        # The goods already left stock for this order, so they come back through the usual check of a cancellation.
        request_cancel_of_paid_order_in_tx(session, order=order, reason=note, now=now)
        summary = "Đã lập yêu cầu hủy. Cần kiểm hàng nhập lại kho trước khi hoàn tiền."
    elif action == "CANCEL_ORDER":
        cancel_unpaid_order_in_tx(
            session, order=order, release_reason="MONEY_DECISION_CANCEL", cancel_reason=note, actor_user_id=current_user.id, now=now
        )
        summary = (
            f"Cửa hàng đã hủy đơn. Số tiền sẽ hoàn lại cho khách: {_vnd(money.kept)}." if money.kept > 0 else "Cửa hàng đã hủy đơn."
        )
    else:
        problem = confirm_fully_paid_order_in_tx(
            session,
            order=order,
            total=money.kept,
            dedup_key=f"money_decision_paid:{order.public_id}",
            actor_user_id=current_user.id,
            staff_agreed=True,
            now=now,
        )
        if problem is not None:
            session.rollback()
            raise AppServiceError(
                409,
                "GOODS_NOT_AVAILABLE",
                "Cửa hàng không còn đủ hàng cho đơn này nên chưa thể xác nhận. Hãy bổ sung hàng rồi thử lại, hoặc hủy đơn và hoàn tiền.",
            )
        surplus = read_order_money(session, order).to_return
        order.payment_status = "OVERPAID_REVIEW" if surplus > 0 else "PAID"
        summary = f"Đã xác nhận đơn với {_vnd(money.kept)} đã nhận." + (
            f" Phần thừa {_vnd(surplus)} sẽ được hoàn lại cho khách." if surplus > 0 else ""
        )

    order.version = int(order.version) + 1
    order.updated_at = now
    session.flush()
    if action != "WAIT_FOR_REST":
        close_money_notices_in_tx(session, order=order, note=f"{summary} Lý do: {note}", user_id=current_user.id, now=now)
    session.add(
        CommerceOrderEvent(
            order_id=order.id,
            actor_type="STAFF",
            actor_ref_id=current_user.username,
            event_type=f"MONEY_{action}",
            summary_vi=summary,
            created_at=now,
        )
    )
    money = read_order_money(session, order)
    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="APPROVAL",
        event_action=f"ORDER_MONEY_{action}",
        summary_vi=f"Đơn {order.order_code}: {summary}",
        severity="WARNING" if action == "CANCEL_ORDER" else "INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        location_id=order.fulfilling_location_id,
        target_type="COMMERCE_ORDER",
        target_id=order.public_id,
        outcome="SUCCEEDED",
        details={
            "order_code": order.order_code,
            "from": before,
            "to": f"{order.order_status}/{order.payment_status}",
            "due_vnd": int(money.due),
            "received_vnd": int(money.received),
            "refund_due_vnd": int(money.to_return),
            "note": note[:300],
        },
        now=now,
    )
    session.commit()
    invalidate_catalog_cache(ns)
    from app.modules.commerce.order_realtime_bus import notify_order_realtime

    notify_order_realtime(
        source_namespace=ns,
        customer_account_id=order.customer_account_id,
        order_public_id=order.public_id,
        location_id=order.fulfilling_location_id,
        event_type=f"MONEY_{action}",
    )
    return _view(order, money, summary, replay=False)


def list_orders_needing_money_decision(
    session: Session, *, source_namespace: str, location_ids: list[int] | None, limit: int = 100
) -> list[dict[str, Any]]:
    now = _now()
    query = (
        select(CommerceOrder, OrgLocation.location_name, CommerceBankTransferRequest)
        .join(OrgLocation, OrgLocation.id == CommerceOrder.fulfilling_location_id)
        .outerjoin(CommerceBankTransferRequest, CommerceBankTransferRequest.order_id == CommerceOrder.id)
        .where(CommerceOrder.source_namespace == source_namespace, needs_money_decision())
    )
    if location_ids is not None:
        query = query.where(CommerceOrder.fulfilling_location_id.in_(location_ids))
    out = []
    for order, store_name, transfer in session.execute(query.order_by(CommerceOrder.updated_at).limit(limit)):
        money = read_order_money(session, order)
        notice = session.scalar(
            select(CommerceReconciliationException.summary_vi)
            .where(CommerceReconciliationException.order_id == order.id)
            .order_by(desc(CommerceReconciliationException.id))
            .limit(1)
        )
        cancel_asked = get_open_cancel_request(session, order_id=order.id) is not None
        out.append(
            {
                "order_id": order.public_id,
                "order_code": order.order_code,
                "location_name": store_name,
                "environment_mode": order.environment_mode,
                "order_status": order.order_status,
                "lifecycle_label_vi": order_lifecycle_label_vi(order),
                "total_payable_vnd": int(money.due),
                "paid_amount_vnd": int(money.received),
                "refunded_amount_vnd": int(money.returned),
                **money.public(),
                "refund_count": money.refund_count,
                "hold_until": order.reservation_expires_at.isoformat()
                if order.order_status in WAITING_FOR_MONEY and money.missing > 0 and order.reservation_expires_at
                else None,
                "customer_reported_at": transfer.customer_reported_at.isoformat()
                if transfer is not None and transfer.customer_reported_at
                else None,
                "cancel_requested": cancel_asked,
                "summary_vi": notice,
                "decisions": available_money_decisions(session, order, money, now),
            }
        )
    return out
