"""What the money on an online order means: how much is missing, how much has to go back, and may the goods move.

Every screen, list and rule reads it here, from the amounts themselves. A closed notice or a changed label can
therefore never hide money that still belongs to the customer.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.modules.commerce.models import (
    CommerceBankTransferRequest,
    CommerceOrder,
    CommerceReconciliationException,
    CommerceRefund,
    CommerceReturnRequest,
)

OPEN_REFUND_STATUSES = (
    "APPROVED_PENDING_PROVIDER",
    "APPROVED_PENDING_MANUAL_PAYOUT",
    "PROVIDER_UNKNOWN",
    "PROVIDER_PROCESSING",
)
COMMITTED_REFUND_STATUSES = (*OPEN_REFUND_STATUSES, "REFUNDED")

WAITING_FOR_MONEY = ("AWAITING_PAYMENT", "PAYMENT_PENDING")
# Received, and the store has not yet said what happens with the order.
UNDECIDED = (*WAITING_FOR_MONEY, "EXCEPTION_REVIEW")
CLOSED = ("CANCELLED", "EXPIRED")
AGREED = ("CONFIRMED", "COMPLETED")
# Payment states of an agreed order that keep its goods moving, as long as some of the money stays with the store.
MONEY_RECEIVED = ("PAID", "OVERPAID_REVIEW", "PARTIALLY_REFUNDED", "REFUND_PENDING")

ZERO = Decimal("0")


@dataclass(frozen=True)
class OrderMoney:
    due: Decimal
    received: Decimal
    returned: Decimal
    returning: Decimal  # approved, not paid out yet
    kept: Decimal
    missing: Decimal  # still to come before the order can go on
    to_return: Decimal  # belongs to the customer and no refund covers it yet
    refund_count: int

    def public(self) -> dict[str, int]:
        return {
            "missing_amount_vnd": int(self.missing),
            "refund_due_vnd": int(self.to_return),
            "refund_in_progress_vnd": int(self.returning),
        }


def read_order_money(session: Session, order: CommerceOrder) -> OrderMoney:
    due, received = Decimal(order.total_payable_vnd), Decimal(order.paid_amount_vnd)
    returned = Decimal(order.refunded_amount_vnd)
    if received == 0 or (order.payment_status == "PAID" and received == due and order.order_status in AGREED):
        kept = max(ZERO, received - returned)
        return OrderMoney(due, received, returned, ZERO, kept, ZERO, ZERO, 0)

    committed = direct = completed = ZERO
    count = 0
    by_return: dict[int, Decimal] = {}
    for return_id, status, amount, rows in session.execute(
        select(CommerceRefund.return_request_id, CommerceRefund.status, func.sum(CommerceRefund.amount_vnd), func.count())
        .where(CommerceRefund.order_id == order.id)
        .group_by(CommerceRefund.return_request_id, CommerceRefund.status)
    ):
        count += int(rows)
        if status not in COMMITTED_REFUND_STATUSES:
            continue
        committed += Decimal(amount)
        if status == "REFUNDED":
            completed += Decimal(amount)
        if return_id is None:
            direct += Decimal(amount)
        else:
            by_return[int(return_id)] = by_return.get(int(return_id), ZERO) + Decimal(amount)
    kept = max(ZERO, received - max(returned, committed))

    missing = to_return = ZERO
    if order.order_status in UNDECIDED:
        missing = max(ZERO, due - kept)
    elif order.order_status in CLOSED:
        # What a reviewed cancellation or return already promises is refunded from there, not a second time here.
        promised = sum(
            (
                max(ZERO, Decimal(approved) - by_return.get(int(return_id), ZERO))
                for return_id, approved in session.execute(
                    select(CommerceReturnRequest.id, CommerceReturnRequest.approved_refund_vnd).where(
                        CommerceReturnRequest.order_id == order.id, CommerceReturnRequest.status == "QC_COMPLETED"
                    )
                )
            ),
            ZERO,
        )
        to_return = max(ZERO, kept - promised)
    elif order.order_status in AGREED:
        # Money sent back without a return request comes out of the surplus first.
        to_return = min(kept, max(ZERO, received - due - direct))
    return OrderMoney(due, received, returned, committed - completed, kept, missing, to_return, count)


def counts_as_paid(order: CommerceOrder) -> bool:
    """The store keeps money for this order. A surplus or a part on its way back does not make a sale disappear."""
    statuses = MONEY_RECEIVED if order.order_status in AGREED else ("PAID", "PARTIALLY_REFUNDED")
    return order.payment_status in statuses and order.paid_amount_vnd > order.refunded_amount_vnd


def earned_vnd(order: CommerceOrder) -> Decimal:
    """What the customer spent on this order: never the surplus that goes back."""
    kept = Decimal(order.paid_amount_vnd or 0) - Decimal(order.refunded_amount_vnd or 0)
    return max(ZERO, min(kept, Decimal(order.total_payable_vnd))) if counts_as_paid(order) else ZERO


def goods_may_move(session: Session, order: CommerceOrder) -> bool:
    """Prepare, ship and hand over an agreed order. Money on its way back stops it only when nothing is left."""
    if order.order_status != "CONFIRMED" or order.payment_status not in MONEY_RECEIVED:
        return False
    return order.payment_status == "PAID" or read_order_money(session, order).kept > 0


def settled_payment_status(order: CommerceOrder, money: OrderMoney) -> str:
    """The payment state once no refund is under way."""
    if money.returned > 0 and money.returned >= money.received:
        return "REFUNDED"
    if order.order_status == "EXCEPTION_REVIEW" and money.returned == 0:
        return "LATE_PAYMENT_EXCEPTION"
    if order.order_status in AGREED:
        if money.to_return > 0:
            return "OVERPAID_REVIEW"
        if money.kept >= money.due:
            return "PAID"
    return "PARTIALLY_REFUNDED" if money.returned > 0 else "PAID"


def needs_money_decision() -> Any:
    """SQL twin of "a person has to decide about this order's money", for lists and counters."""
    holds_money = CommerceOrder.paid_amount_vnd > CommerceOrder.refunded_amount_vnd
    return or_(
        CommerceOrder.order_status == "EXCEPTION_REVIEW",
        and_(CommerceOrder.order_status.in_(WAITING_FOR_MONEY), holds_money),
        and_(
            CommerceOrder.order_status.in_(CLOSED),
            holds_money,
            CommerceOrder.payment_status.in_(
                ("RECONCILIATION_REQUIRED", "OVERPAID_REVIEW", "LATE_PAYMENT_EXCEPTION", "PARTIALLY_REFUNDED", "EXPIRED")
            ),
        ),
        and_(CommerceOrder.order_status.in_(AGREED), CommerceOrder.payment_status == "OVERPAID_REVIEW"),
    )


def count_money_reviews(session: Session, *, source_namespace: str, location_ids: list[int] | None) -> int:
    """Orders whose money waits for staff: a transfer to check against the statement, or a decision to make."""
    query = (
        select(func.count(CommerceOrder.id.distinct()))
        .outerjoin(CommerceBankTransferRequest, CommerceBankTransferRequest.order_id == CommerceOrder.id)
        .where(
            CommerceOrder.source_namespace == source_namespace,
            or_(CommerceBankTransferRequest.status.in_(("CUSTOMER_REPORTED", "RECONCILIATION_REQUIRED")), needs_money_decision()),
        )
    )
    if location_ids is not None:
        query = query.where(CommerceOrder.fulfilling_location_id.in_(location_ids))
    return int(session.scalar(query) or 0)


def close_money_notices_in_tx(session: Session, *, order: CommerceOrder, note: str, user_id: int | None, now: datetime) -> None:
    for notice in session.scalars(
        select(CommerceReconciliationException)
        .where(CommerceReconciliationException.order_id == order.id, CommerceReconciliationException.status != "RESOLVED")
        .with_for_update()
    ):
        notice.status, notice.resolution_note = "RESOLVED", note[:500]
        notice.resolved_by_user_id, notice.resolved_at = user_id, now
    if order.order_status in CLOSED and read_order_money(session, order).kept == 0:
        # Nothing of this request is left to review; otherwise it would stay in the review queue for good.
        for request in session.scalars(
            select(CommerceBankTransferRequest)
            .where(
                CommerceBankTransferRequest.order_id == order.id,
                CommerceBankTransferRequest.status == "RECONCILIATION_REQUIRED",
            )
            .with_for_update()
        ):
            request.status, request.updated_at = "CANCELLED", now
