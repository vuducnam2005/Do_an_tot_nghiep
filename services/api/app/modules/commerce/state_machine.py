"""Explicit Commerce Order, Reservation & Payment state machine definitions and transition guards."""

from __future__ import annotations

from app.core.errors import AppServiceError
from app.modules.commerce.models import CommerceOrder

# Canonical order lifecycle state machine:
# CART
#   -> CHECKOUT_VALIDATING
#   -> AWAITING_PAYMENT
#   -> PAYMENT_PENDING
#   -> PAID
#   -> CONFIRMED
#   -> PREPARING
#   -> READY_FOR_PICKUP / SHIPPING
#   -> COMPLETED
# Error / exception branches:
#   CHECKOUT_VALIDATING -> OUT_OF_STOCK
#   AWAITING_PAYMENT -> EXPIRED | CANCELLED
#   PAYMENT_PENDING -> FAILED | EXPIRED
#   PAID -> EXCEPTION_REVIEW

ALLOWED_ORDER_LIFECYCLE_TRANSITIONS: dict[str, frozenset[str]] = {
    "CART": frozenset({"CHECKOUT_VALIDATING"}),
    "CHECKOUT_VALIDATING": frozenset(
        {"AWAITING_PAYMENT", "OUT_OF_STOCK", "DRAFT_PREORDER"}
    ),
    "DRAFT_PREORDER": frozenset(
        {"AWAITING_CUSTOMER_ACCEPT", "CANCELLED"}
    ),
    # Back to DRAFT_PREORDER: the customer declined, the offer ran out, or its goods are gone.
    "AWAITING_CUSTOMER_ACCEPT": frozenset(
        {"AWAITING_PAYMENT", "DRAFT_PREORDER", "CANCELLED"}
    ),
    "AWAITING_PAYMENT": frozenset(
        {"PAYMENT_PENDING", "PAID", "CONFIRMED", "PREPARING", "EXPIRED", "CANCELLED", "RECONCILIATION_REQUIRED", "OVERPAID_REVIEW", "EXCEPTION_REVIEW"}
    ),
    "PAYMENT_PENDING": frozenset(
        {"PAID", "CONFIRMED", "PREPARING", "FAILED", "EXPIRED", "CANCELLED", "RECONCILIATION_REQUIRED", "OVERPAID_REVIEW", "EXCEPTION_REVIEW"}
    ),
    "FAILED": frozenset(
        {"PAYMENT_PENDING", "PAID", "CONFIRMED", "PREPARING", "EXPIRED", "CANCELLED", "EXCEPTION_REVIEW"}
    ),
    "RECONCILIATION_REQUIRED": frozenset(
        {"PAID", "CONFIRMED", "PREPARING", "CANCELLED", "EXPIRED", "EXCEPTION_REVIEW"}
    ),
    "OVERPAID_REVIEW": frozenset(
        {"PAID", "CONFIRMED", "PREPARING", "EXCEPTION_REVIEW", "REFUNDED"}
    ),
    "PAID": frozenset(
        {"CONFIRMED", "PREPARING", "EXCEPTION_REVIEW", "REFUNDED"}
    ),
    "CONFIRMED": frozenset(
        {"PREPARING", "READY_FOR_PICKUP", "SHIPPING", "EXCEPTION_REVIEW", "COMPLETED", "REFUNDED"}
    ),
    "PREPARING": frozenset(
        {"READY_FOR_PICKUP", "SHIPPING", "COMPLETED", "EXCEPTION_REVIEW", "REFUNDED"}
    ),
    "READY_FOR_PICKUP": frozenset(
        {"COMPLETED", "PICKUP_OVERDUE", "EXCEPTION_REVIEW", "REFUNDED"}
    ),
    "PICKUP_OVERDUE": frozenset(
        {"READY_FOR_PICKUP", "COMPLETED", "CANCELLED", "EXCEPTION_REVIEW", "REFUNDED"}
    ),
    "SHIPPING": frozenset(
        {"COMPLETED", "DELIVERY_FAILED", "EXCEPTION_REVIEW", "REFUNDED"}
    ),
    "DELIVERY_FAILED": frozenset(
        {"SHIPPING", "COMPLETED", "EXCEPTION_REVIEW", "REFUNDED"}
    ),
    "EXPIRED": frozenset({"EXCEPTION_REVIEW"}),
    "CANCELLED": frozenset({"EXCEPTION_REVIEW"}),
    "OUT_OF_STOCK": frozenset(),
    "EXCEPTION_REVIEW": frozenset({"CONFIRMED", "CANCELLED", "REFUNDED"}),
    "COMPLETED": frozenset({"REFUNDED"}),
    "REFUNDED": frozenset(),
}

ALLOWED_RESERVATION_TRANSITIONS: dict[str, frozenset[str]] = {
    "ACTIVE": frozenset({"COMMITTED", "RELEASED", "EXPIRED", "CANCELLED", "EXCEPTION_REVIEW"}),
    "COMMITTED": frozenset(),
    "RELEASED": frozenset({"COMMITTED", "EXCEPTION_REVIEW"}),
    "EXPIRED": frozenset({"COMMITTED", "EXCEPTION_REVIEW"}),
    "CANCELLED": frozenset({"EXCEPTION_REVIEW"}),
    "EXCEPTION_REVIEW": frozenset(),
}

ORDER_LIFECYCLE_LABELS_VI: dict[str, str] = {
    "CART": "Trong giỏ hàng",
    "CHECKOUT_VALIDATING": "Đang kiểm tra tồn",
    "OUT_OF_STOCK": "Đã hết hàng",
    "DRAFT_PREORDER": "Chờ cửa hàng báo lịch hẹn",
    "AWAITING_CUSTOMER_ACCEPT": "Chờ xác nhận lịch hẹn",
    "AWAITING_PAYMENT": "Đang giữ hàng · Chờ thanh toán",
    "PAYMENT_PENDING": "Chờ xác minh thanh toán",
    "FAILED": "Thanh toán chưa thành công",
    "RECONCILIATION_REQUIRED": "Cần đối soát thanh toán",
    "OVERPAID_REVIEW": "Cần đối soát khoản chuyển thừa",
    "LATE_PAYMENT_EXCEPTION": "Đơn bị ảnh hưởng do thanh toán đến muộn",
    "PAID": "Đã thanh toán",
    "CONFIRMED": "Đã xác nhận đơn hàng",
    "PREPARING": "Đang chuẩn bị hàng",
    "READY_FOR_PICKUP": "Sẵn sàng nhận tại cửa hàng",
    "PICKUP_OVERDUE": "Quá hạn nhận tại cửa hàng",
    "SHIPPING": "Đang giao hàng",
    "DELIVERY_FAILED": "Giao hàng chưa thành công",
    "COMPLETED": "Hoàn tất",
    "EXPIRED": "Hết hạn giữ hàng",
    "CANCELLED": "Đã hủy",
    "EXCEPTION_REVIEW": "Đơn cần đối soát xử lý",
    "REFUNDED": "Đã hoàn tiền",
}


# The modes that take new orders. Checkout, catalogue and cart all read this one switch; removing a mode here stops
# new orders of that kind while the existing ones keep working. A mode belongs here only with its whole flow tested.
OPEN_FULFILLMENT_MODES: frozenset[str] = frozenset({"PICKUP_IN_STOCK", "DELIVERY", "TRANSFER_PICKUP", "PREORDER_PICKUP"})


def order_lifecycle_label_vi(order: CommerceOrder) -> str:
    """One line on where the order stands. "Holding goods" is said only when goods are really held."""
    state = resolve_order_lifecycle_state(order)
    if state == "AWAITING_PAYMENT" and order.fulfillment_mode == "PREORDER_PICKUP":
        return "Đã chốt lịch · Chờ thanh toán"
    if state == "RECONCILIATION_REQUIRED" and 0 < order.paid_amount_vnd < order.total_payable_vnd:
        return "Đã nhận một phần tiền · Chờ chuyển bù"
    if state == "CONFIRMED" and order.fulfillment_status == "WAITING_STOCK_TRANSFER":
        return "Đang chuyển hàng về cửa hàng"
    if state == "CONFIRMED" and order.fulfillment_status == "WAITING_PREORDER_SUPPLY":
        return "Đang chờ hàng về cửa hàng"
    if order.fulfillment_mode == "DELIVERY":
        if state == "CONFIRMED" and order.fulfillment_status == "AWAITING_CONFIRMATION":
            return "Đang chờ đóng gói"
        if state == "PREPARING":
            return "Đang đóng gói hàng"
        if order.fulfillment_status == "PACKED_READY_TO_SHIP":
            return "Đã đóng gói"
        if order.fulfillment_status == "HANDED_TO_CARRIER":
            return "Đang giao hàng"
        if state == "COMPLETED" and order.fulfillment_status == "DELIVERED":
            return "Đã nhận hàng · Hoàn tất"
    if state == "EXPIRED" and order.fulfillment_mode == "PREORDER_PICKUP":
        return "Hết hạn thanh toán"
    return ORDER_LIFECYCLE_LABELS_VI.get(state, state)


def is_fulfillment_mode_open(mode: str) -> bool:
    return mode in OPEN_FULFILLMENT_MODES


def assert_fulfillment_mode_open(mode: str) -> None:
    if not is_fulfillment_mode_open(mode):
        raise AppServiceError(
            409,
            "FULFILLMENT_MODE_CLOSED",
            "Đặt trước và nhận qua điều chuyển đang tạm ngừng nhận đơn mới. "
            "Vui lòng chọn nhận tại cửa hàng còn hàng hoặc giao hàng tận nơi.",
        )


def assert_reservation_transition_allowed(current_status: str, target_status: str, *, allow_late_recheck: bool = False) -> None:
    """Enforce strict reservation state invariants (never release COMMITTED; never commit RELEASED/EXPIRED without live re-check)."""
    if current_status == target_status:
        return
    if current_status == "COMMITTED":
        raise AppServiceError(
            409,
            "RESERVATION_ALREADY_COMMITTED",
            "Giữ hàng của đơn đã được xuất kho chính thức nên không thể giải phóng hoặc thay đổi.",
        )
    if target_status == "COMMITTED" and current_status in ("RELEASED", "EXPIRED") and not allow_late_recheck:
        raise AppServiceError(
            409,
            "RESERVATION_NOT_ACTIVE",
            "Thời hạn giữ hàng đã kết thúc; không thể xuất kho nếu chưa kiểm tra lại tồn kho thực tế.",
        )
    allowed = ALLOWED_RESERVATION_TRANSITIONS.get(current_status, frozenset())
    if target_status not in allowed:
        raise AppServiceError(
            409,
            "INVALID_RESERVATION_TRANSITION",
            f"Không thể chuyển trạng thái giữ hàng từ {current_status} sang {target_status}.",
        )


def resolve_order_lifecycle_state(order: CommerceOrder) -> str:
    """Map the 3 orthogonal CommerceOrder axes (order_status, payment_status, fulfillment_status) to the canonical state machine."""
    ost = order.order_status
    pst = order.payment_status
    fst = order.fulfillment_status

    if ost == "OUT_OF_STOCK":
        return "OUT_OF_STOCK"
    if ost == "EXCEPTION_REVIEW":
        if pst == "LATE_PAYMENT_EXCEPTION":
            return "LATE_PAYMENT_EXCEPTION"
        return "EXCEPTION_REVIEW"
    if ost == "EXPIRED":
        return "EXPIRED"
    if ost == "CANCELLED":
        return "CANCELLED"
    if ost == "COMPLETED":
        return "COMPLETED"
    if ost in ("DRAFT_PREORDER", "AWAITING_CUSTOMER_ACCEPT"):
        return ost
    if pst == "REFUNDED":
        return "REFUNDED"
    if pst == "RECONCILIATION_REQUIRED":
        return "RECONCILIATION_REQUIRED"
    if pst == "OVERPAID_REVIEW" and ost != "CONFIRMED":
        return "OVERPAID_REVIEW"
    if pst == "LATE_PAYMENT_EXCEPTION":
        return "LATE_PAYMENT_EXCEPTION"

    if ost in ("AWAITING_PAYMENT", "PAYMENT_PENDING"):
        if pst == "PENDING" or ost == "PAYMENT_PENDING":
            return "PAYMENT_PENDING"
        if pst == "FAILED":
            return "FAILED"
        return "AWAITING_PAYMENT"

    if pst in ("PAID", "PARTIALLY_REFUNDED", "REFUND_PENDING", "OVERPAID_REVIEW") or ost in ("PAID", "CONFIRMED"):
        if fst in ("HANDED_TO_CARRIER", "PACKED_READY_TO_SHIP"):
            return "SHIPPING"
        if fst == "DELIVERY_FAILED":
            return "DELIVERY_FAILED"
        if fst == "READY_FOR_PICKUP":
            return "READY_FOR_PICKUP"
        if fst == "PICKUP_OVERDUE":
            return "PICKUP_OVERDUE"
        if fst == "PREPARING":
            return "PREPARING"
        if ost == "CONFIRMED":
            return "CONFIRMED"
        return "PAID"

    return ost
