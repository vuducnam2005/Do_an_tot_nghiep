"""Cost kept with each sold line: written once when the goods leave, then used for every return of that line."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import secrets
from typing import Any, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.commerce.models import CommerceOrder, CommerceOrderItem
from app.modules.finance.models import SaleLineCostSnapshot
from app.modules.inventory.valuation import StockValuation, cumulative_share, value_customer_return
from app.modules.products.schemas import format_decimal_amount


def add_sale_line_cost_snapshot_in_tx(
    session: Session,
    *,
    source_namespace: str,
    location_id: int,
    product_id: int,
    quantity_sold: int,
    issued_base_qty: int,
    cost_status: str,
    unit_cost: Decimal | None,
    cost_of_goods: Decimal | None,
    ledger_entry_public_id: str | None,
    **source_document: int,
) -> SaleLineCostSnapshot:
    """Keep the cost of one sold line. `source_document` names the counter sale line or the online order line."""
    now = datetime.now(timezone.utc)
    nothing_returned = Decimal("0") if cost_of_goods is not None else None
    snap = SaleLineCostSnapshot(
        public_id=f"fscs_{secrets.token_hex(8)}",
        source_namespace=source_namespace,
        location_id=location_id,
        product_id=product_id,
        valuation_method="WEIGHTED_AVERAGE_AT_ISSUE",
        cost_basis_status=cost_status,
        quantity_sold_snapshot=quantity_sold,
        issued_base_qty=issued_base_qty,
        unit_cost_base_at_issue=unit_cost,
        cogs_amount_at_issue=cost_of_goods,
        issue_ledger_entry_public_id=ledger_entry_public_id,
        returned_qty_sold=0,
        returned_base_qty=0,
        restocked_base_qty=0,
        damaged_base_qty=0,
        reversed_net_revenue_amount=Decimal("0"),
        reversed_tax_amount=Decimal("0"),
        restocked_cogs_reversed_amount=nothing_returned,
        damaged_return_cost_amount=nothing_returned,
        created_at=now,
        updated_at=now,
        **source_document,
    )
    session.add(snap)
    return snap


def describe_online_costs(session: Session, orders: Sequence[CommerceOrder]) -> dict[int, dict[str, Any]]:
    """Recorded cost per online order line id, for orders whose goods have left stock. Only for people who may see cost."""
    issued = [o.id for o in orders if o.stock_deducted]
    rows = session.execute(
        select(CommerceOrderItem, SaleLineCostSnapshot)
        .outerjoin(SaleLineCostSnapshot, SaleLineCostSnapshot.commerce_order_item_id == CommerceOrderItem.id)
        .where(CommerceOrderItem.order_id.in_(issued))
    )
    costs: dict[int, dict[str, Any]] = {}
    for item, snap in rows:
        cost = snap.cogs_amount_at_issue if snap is not None else None
        costs[int(item.id)] = {
            "status": "RECORDED" if cost is not None else "INCOMPLETE",
            "cost_of_goods_vnd": None if cost is None else int(cost),
            "base_unit_cost_vnd": None if cost is None else format_decimal_amount(snap.unit_cost_base_at_issue),
            "base_unit": item.base_unit_snapshot,
            "returned_to_stock_cost_vnd": None if cost is None else int(snap.restocked_cogs_reversed_amount or 0),
            "damaged_cost_vnd": None if cost is None else int(snap.damaged_return_cost_amount or 0),
        }
    return costs


def take_back_sold_units(
    snapshot: SaleLineCostSnapshot, *, quantity_sold: int, base_quantity: int, sellable: bool
) -> StockValuation:
    """Count returned units on the snapshot and value them at the cost they left with (unknown stays unknown).

    Damaged units are counted apart: their cost stays a loss and never returns to sellable stock.
    """
    cost = None
    if snapshot.cogs_amount_at_issue is not None:
        cost = cumulative_share(
            Decimal(snapshot.cogs_amount_at_issue), snapshot.issued_base_qty, snapshot.returned_base_qty, base_quantity
        )
    snapshot.returned_qty_sold += quantity_sold
    snapshot.returned_base_qty += base_quantity
    if sellable:
        snapshot.restocked_base_qty += base_quantity
        if cost is not None:
            snapshot.restocked_cogs_reversed_amount = Decimal(snapshot.restocked_cogs_reversed_amount or 0) + cost
    else:
        snapshot.damaged_base_qty += base_quantity
        if cost is not None:
            snapshot.damaged_return_cost_amount = Decimal(snapshot.damaged_return_cost_amount or 0) + cost
    snapshot.updated_at = datetime.now(timezone.utc)
    return value_customer_return(base_quantity, snapshot.unit_cost_base_at_issue, cost)
