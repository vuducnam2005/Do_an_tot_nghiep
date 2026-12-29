"""What a customer has paid and still owes on a counter sale.

A confirmed sale is never edited: `payment_status` on its row says how it left the counter. Whether an unpaid sale has
been settled since then is always worked out here, from the receipts and the goods brought back.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Iterable

from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from app.modules.finance.models import SalesCustomerReturn
from app.modules.sales.models import OperationalSaleCollection, OperationalSaleOrder

ZERO = Decimal("0")


def _sum_per_sale(amount: Any, sale_id: Any) -> Any:
    return (
        select(func.coalesce(func.sum(amount), 0))
        .where(sale_id == OperationalSaleOrder.id)
        .correlate(OperationalSaleOrder)
        .scalar_subquery()
    )


LEFT_UNPAID = and_(OperationalSaleOrder.status == "CONFIRMED", OperationalSaleOrder.payment_status == "UNPAID_MANUAL")

_receipts = _sum_per_sale(OperationalSaleCollection.amount, OperationalSaleCollection.operational_sale_id)
_returned = _sum_per_sale(SalesCustomerReturn.max_refundable_amount, SalesCustomerReturn.operational_sale_id)
_refunded = _sum_per_sale(SalesCustomerReturn.refund_amount, SalesCustomerReturn.operational_sale_id)

COLLECTED = case(
    (OperationalSaleOrder.status != "CONFIRMED", 0),
    (OperationalSaleOrder.payment_status == "PAID_MANUAL", OperationalSaleOrder.grand_total_amount),
    else_=_receipts,
)
OWED = case(
    (LEFT_UNPAID, func.greatest(0, OperationalSaleOrder.grand_total_amount - _returned - _receipts + _refunded)),
    else_=0,
)
PAYMENT_STATUS_NOW = case(
    (and_(LEFT_UNPAID, _receipts > 0, OWED == 0), "PAID_MANUAL"),
    else_=OperationalSaleOrder.payment_status,
)


@dataclass(frozen=True)
class SaleMoney:
    payment_status: str
    collected: Decimal
    returned: Decimal  # price of the goods brought back
    refunded: Decimal  # paid out or promised for them
    owed: Decimal

    @property
    def collection_status(self) -> str:
        if self.owed > 0:
            return "PARTIAL" if self.collected > 0 else "UNPAID"
        return "PAID" if self.collected > 0 else "NOTHING_DUE"


def read_sale_money(session: Session, sale_ids: Iterable[int]) -> dict[int, SaleMoney]:
    ids = list(sale_ids)
    if not ids:
        return {}
    return {
        int(sale_id): SaleMoney(status, *(Decimal(value) for value in amounts))
        for sale_id, status, *amounts in session.execute(
            select(OperationalSaleOrder.id, PAYMENT_STATUS_NOW, COLLECTED, _returned, _refunded, OWED).where(
                OperationalSaleOrder.id.in_(ids)
            )
        )
    }


def refundable_for_return(*, total: Decimal, collected: Decimal, returned: Decimal, refunded: Decimal, value: Decimal) -> Decimal:
    """Most that may go back for goods worth `value`. `returned` includes them, `refunded` does not include their refund.

    Goods brought back first cancel what the customer still owes; only money above that is refunded.
    """
    return max(ZERO, min(value, collected - refunded - (total - returned)))
