"""Return documents of online orders: what an accepted return takes off revenue and cost, at the price and cost of the sale."""

from __future__ import annotations

from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.business_time import vietnam_date
from app.modules.commerce.models import CommerceOrder, CommerceOrderItem, CommerceReturnLine, CommerceReturnRequest
from app.modules.finance.models import SaleLineCostSnapshot, SalesCustomerReturn, SalesCustomerReturnLine
from app.modules.inventory.valuation import cumulative_share
from app.modules.sales.models import SalesOrder
from app.modules.sales.profiles import SalesSourceProfile
from app.modules.sales.publication import queue_return_publication_in_tx

_ACCEPTED = ("QC_COMPLETED", "CLOSED")
_CONDITIONS = {
    "RESTOCK_SELLABLE": "RESTOCKABLE",
    "QUARANTINE_DAMAGED": "DAMAGED",
    "NO_PHYSICAL_RETURN": "NOT_RETURNED",
}


def record_online_returns_in_tx(
    session: Session,
    *,
    order: CommerceOrder,
    requests: list[CommerceReturnRequest],
    profile: SalesSourceProfile,
    actor_user_id: int,
    now: datetime,
) -> list[SalesCustomerReturn]:
    """Post one return document per accepted request, once, and ask for the reports to be rebuilt.

    The caller holds the order lock. Units are shared out cumulatively over every accepted request, so the parts of a
    fully returned line add up to exactly what was sold. The sale itself is never changed.
    """
    sale = session.get(SalesOrder, order.synced_sales_order_id) if order.synced_sales_order_id else None
    if sale is None:
        return []
    done = set(
        session.scalars(
            select(SalesCustomerReturn.commerce_return_request_id).where(SalesCustomerReturn.commerce_order_id == order.id)
        )
    )
    todo = {r.id for r in requests} - done
    if not todo:
        return []
    accepted = session.scalars(
        select(CommerceReturnRequest).where(
            CommerceReturnRequest.order_id == order.id, CommerceReturnRequest.status.in_(_ACCEPTED)
        )
    ).all()
    items = {i.id: i for i in session.scalars(select(CommerceOrderItem).where(CommerceOrderItem.order_id == order.id))}
    costs = {
        c.commerce_order_item_id: c
        for c in session.scalars(select(SaleLineCostSnapshot).where(SaleLineCostSnapshot.commerce_order_id == order.id))
    }
    taken_back: dict[int, int] = {}
    reversed_units: dict[int, int] = {}
    received_base: dict[int, int] = {}
    created: list[SalesCustomerReturn] = []
    for request in sorted(accepted, key=lambda r: (r.id in todo, r.id)):
        units: dict[tuple[int, str], int] = {}
        for line in session.scalars(
            select(CommerceReturnLine)
            .where(CommerceReturnLine.return_request_id == request.id)
            .order_by(CommerceReturnLine.id)
        ):
            condition = _CONDITIONS.get(line.qc_disposition)
            item = items.get(line.order_item_id)
            if condition is None or item is None:
                continue
            quantity = min(int(line.quantity), int(item.quantity) - taken_back.get(item.id, 0))
            if quantity > 0:
                taken_back[item.id] = taken_back.get(item.id, 0) + quantity
                units[(item.id, condition)] = units.get((item.id, condition), 0) + quantity

        rows: list[SalesCustomerReturnLine] = []
        for (item_id, condition), quantity in units.items():
            item, snapshot = items[item_id], costs.get(item_id)
            factor = Decimal(item.unit_conversion_factor)
            base = max(1, int(quantity * factor))
            revenue = cumulative_share(
                Decimal(item.line_net_vnd), int(item.quantity), reversed_units.get(item_id, 0), quantity
            )
            reversed_units[item_id] = reversed_units.get(item_id, 0) + quantity
            cost = unit_cost = None
            if snapshot is not None and snapshot.cogs_amount_at_issue is not None:
                unit_cost = snapshot.unit_cost_base_at_issue
                if condition == "NOT_RETURNED":  # the goods never came back: their cost stays with the sale
                    cost = (unit_cost * base).quantize(Decimal("1"), ROUND_HALF_UP)
                else:
                    cost = cumulative_share(
                        snapshot.cogs_amount_at_issue, int(snapshot.issued_base_qty), received_base.get(item_id, 0), base
                    )
            if condition != "NOT_RETURNED":
                received_base[item_id] = received_base.get(item_id, 0) + base
            if request.id not in todo:
                continue
            # A pack that is not a whole number of base units is counted in base units.
            whole_pack = factor == int(factor)
            base_unit = item.base_unit_snapshot or item.unit_label_snapshot or "Đơn vị"
            rows.append(
                SalesCustomerReturnLine(
                    public_id=f"crel_{secrets.token_hex(8)}",
                    source_namespace=order.source_namespace,
                    commerce_order_item_id=item.id,
                    product_id=item.product_id,
                    external_product_id_snapshot=item.sku_snapshot,
                    product_name_snapshot=item.product_name_snapshot,
                    category_name_snapshot=(item.category_snapshot or "Khác")[:120],
                    selling_unit_snapshot=(item.unit_label_snapshot or base_unit) if whole_pack else base_unit,
                    base_stock_unit_snapshot=base_unit,
                    unit_conversion_factor_snapshot=int(factor) if whole_pack else 1,
                    item_condition=condition,
                    return_quantity_sold=quantity if whole_pack else base,
                    return_base_qty=base,
                    reversed_net_revenue_amount=revenue,
                    reversed_tax_amount=Decimal("0"),
                    max_refundable_line_amount=revenue,
                    original_cost_basis_status="VERIFIED_WEIGHTED_AVG" if cost is not None else "UNVERIFIED_OPENING_ONLY",
                    original_unit_cost_base=unit_cost,
                    original_line_cost_amount=cost,
                    restocked_cogs_reversed_amount=cost if condition == "RESTOCKABLE" else None,
                    damaged_return_cost_amount=cost if condition == "DAMAGED" else None,
                )
            )
        if not rows:
            continue

        def _units(condition: str) -> int:
            return sum(r.return_base_qty for r in rows if r.item_condition == condition)

        revenue_total = sum((r.reversed_net_revenue_amount for r in rows), Decimal("0"))
        known_cost = [r for r in rows if r.original_line_cost_amount is not None]
        document = SalesCustomerReturn(
            public_id=f"cret_{secrets.token_hex(8)}",
            source_namespace=order.source_namespace,
            return_code=f"THO-{now:%Y%m%d}-{secrets.token_hex(3).upper()}",
            commerce_order_id=order.id,
            commerce_return_request_id=request.id,
            location_id=order.fulfilling_location_id,
            status="POSTED",
            return_date=max(sale.order_date, vietnam_date(request.updated_at)),
            currency=sale.currency,
            return_reason_category="OTHER",
            return_reason=request.reason_vi[:500],
            total_returned_items_count=len(rows),
            total_returned_qty_sold=sum(r.return_quantity_sold for r in rows),
            total_returned_base_qty=sum(r.return_base_qty for r in rows),
            total_restocked_base_qty=_units("RESTOCKABLE"),
            total_damaged_base_qty=_units("DAMAGED"),
            total_not_returned_base_qty=_units("NOT_RETURNED"),
            reversed_net_revenue_amount=revenue_total,
            reversed_tax_amount=Decimal("0"),
            max_refundable_amount=revenue_total,
            # What the customer gets back is approved and paid on the online order, never here.
            refund_amount=min(revenue_total, Decimal(request.approved_refund_vnd)),
            refund_method="ONLINE_ORDER_REFUND",
            refund_status="FOLLOW_ONLINE_ORDER",
            refund_execution_mode="MANUAL_RECORD_ONLY_NO_LIVE_BANK",
            has_unverified_cost_lines=len(known_cost) < len(rows),
            verified_restocked_cogs_reversed_amount=(
                sum((r.restocked_cogs_reversed_amount or Decimal("0") for r in known_cost), Decimal("0"))
                if known_cost
                else None
            ),
            verified_damaged_cost_amount=(
                sum((r.damaged_return_cost_amount or Decimal("0") for r in known_cost), Decimal("0"))
                if known_cost
                else None
            ),
            created_by_user_id=request.reviewed_by_user_id or actor_user_id,
            created_at=now,
            updated_at=now,
            lines=rows,
        )
        session.add(document)
        session.flush()
        created.append(document)
        queue_return_publication_in_tx(
            session,
            profile=profile,
            customer_return=document,
            data_classification=order.data_classification,
            actor_user_id=document.created_by_user_id,
            now=now,
        )
    return created
