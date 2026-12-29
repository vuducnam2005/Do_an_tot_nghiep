"""Lightweight live PostgreSQL overlay for recent/today committed sales & returns.

Ensures every period filter (Hôm nay, 7 ngày, 14 ngày, 30 ngày, 90 ngày, Tháng này, Tùy chọn)
on Dashboard, Analytics, Reports, Advisor, Organization, and Decisions immediately reflects
today's committed POS & Online Storefront sales and returns without waiting for Parquet rebuilds,
while deduplicating strictly against Parquet rows by order_id / return_id so nothing is double-counted.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.business_time import vietnam_today
from app.core.config import Settings
from app.modules.commerce.models import CommerceOrder
from app.modules.finance.models import SalesCustomerReturn, SalesCustomerReturnLine
from app.modules.organization.models import OrgLocation
from app.modules.sales.models import OperationalSaleOrder, SalesOrder, SalesOrderItem
from app.modules.sales.profiles import resolve_sales_source_profile

_SANDBOX_CHANNEL = "ONLINE_SANDBOX_TEST"


def load_live_sales_overlay_rows(
    session: Session | None,
    *,
    settings: Settings,
    min_date: date | None = None,
) -> tuple[list[tuple[Any, ...]], date | None, date | None]:
    """Return committed PostgreSQL SalesOrderItem rows + (min_date, max_date) for live overlay."""
    if session is None:
        return [], None, None
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    currency = profile.currency
    classification = profile.data_classification

    where: list[Any] = [
        SalesOrder.source_namespace == ns,
        SalesOrder.currency == currency,
        SalesOrder.data_classification == classification,
    ]
    if classification == "REAL_DATA":
        where.append(SalesOrder.channel != _SANDBOX_CHANNEL)
    if min_date is not None:
        where.append(SalesOrder.order_date >= min_date)

    rows_raw = session.execute(
        select(
            SalesOrder.order_date,
            SalesOrder.external_order_id,
            SalesOrderItem.product_id,
            SalesOrderItem.product_name,
            SalesOrderItem.category,
            SalesOrderItem.quantity,
            SalesOrderItem.line_revenue,
            SalesOrder.channel,
            SalesOrderItem.line_cogs,
            OrgLocation.public_id,
            OrgLocation.is_system_unknown,
        )
        .join(SalesOrderItem, SalesOrderItem.order_id == SalesOrder.id)
        .outerjoin(OrgLocation, OrgLocation.id == SalesOrder.location_id)
        .where(*where)
    ).all()

    out: list[tuple[Any, ...]] = []
    lo: date | None = None
    hi: date | None = None
    for r in rows_raw:
        d = r.order_date
        if lo is None or d < lo:
            lo = d
        if hi is None or d > hi:
            hi = d
        loc_pub = None if (r.public_id is None or r.is_system_unknown) else str(r.public_id)
        out.append(
            (
                d,
                str(r.external_order_id),
                str(r.product_id),
                str(r.product_name),
                str(r.category),
                int(r.quantity),
                int(r.line_revenue),
                str(r.channel).strip() if r.channel else None,
                int(r.line_cogs) if r.line_cogs is not None else None,
                loc_pub,
            )
        )
    return out, lo, hi


def load_live_returns_overlay_rows(
    session: Session | None,
    *,
    settings: Settings,
    min_date: date | None = None,
) -> list[tuple[Any, ...]]:
    """Return committed POSTED SalesCustomerReturnLine rows for live overlay."""
    if session is None:
        return []
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    currency = profile.currency
    classification = profile.data_classification

    sale_id_expr = func.coalesce(
        OperationalSaleOrder.linked_sales_order_id,
        CommerceOrder.synced_sales_order_id,
    )
    where: list[Any] = [
        SalesCustomerReturn.source_namespace == ns,
        SalesCustomerReturn.status == "POSTED",
        SalesOrder.source_namespace == ns,
        SalesOrder.currency == currency,
        SalesOrder.data_classification == classification,
    ]
    if classification == "REAL_DATA":
        where.append(SalesOrder.channel != _SANDBOX_CHANNEL)
    if min_date is not None:
        where.append(SalesCustomerReturn.return_date >= min_date)

    rows_raw = session.execute(
        select(
            SalesCustomerReturn.public_id,
            SalesCustomerReturn.return_date,
            SalesOrder.external_order_id,
            SalesCustomerReturnLine.external_product_id_snapshot,
            SalesCustomerReturnLine.product_name_snapshot,
            SalesCustomerReturnLine.category_name_snapshot,
            SalesCustomerReturnLine.return_base_qty,
            SalesCustomerReturnLine.reversed_net_revenue_amount,
            SalesCustomerReturnLine.item_condition,
            SalesCustomerReturnLine.restocked_cogs_reversed_amount,
            SalesOrder.channel,
            OrgLocation.public_id.label("location_public_id"),
            OrgLocation.is_system_unknown,
        )
        .join(SalesCustomerReturnLine, SalesCustomerReturnLine.customer_return_id == SalesCustomerReturn.id)
        .outerjoin(OperationalSaleOrder, OperationalSaleOrder.id == SalesCustomerReturn.operational_sale_id)
        .outerjoin(CommerceOrder, CommerceOrder.id == SalesCustomerReturn.commerce_order_id)
        .join(SalesOrder, SalesOrder.id == sale_id_expr)
        .outerjoin(OrgLocation, OrgLocation.id == SalesCustomerReturn.location_id)
        .where(*where)
    ).all()

    out: list[tuple[Any, ...]] = []
    for r in rows_raw:
        cost = 0 if r.item_condition != "RESTOCKABLE" else (
            int(r.restocked_cogs_reversed_amount) if r.restocked_cogs_reversed_amount is not None else None
        )
        loc_pub = None if (r.location_public_id is None or r.is_system_unknown) else str(r.location_public_id)
        out.append(
            (
                str(r.public_id),
                r.return_date,
                str(r.external_order_id),
                str(r.external_product_id_snapshot),
                str(r.product_name_snapshot),
                str(r.category_name_snapshot),
                int(r.return_base_qty),
                int(r.reversed_net_revenue_amount),
                cost,
                str(r.channel).strip() if r.channel else "",
                loc_pub or "",
            )
        )
    return out


def compute_overlay_cutoff(parquet_end: date | None) -> date | None:
    """Compute a safe recent cutoff so live PostgreSQL queries stay sub-3ms while never missing today/recent orders."""
    today_vn = vietnam_today()
    if parquet_end is None:
        return None
    # Cover at least the last 14 days from min(parquet_end, today_vn) so any recent uncommitted/late-published
    # orders (including today and yesterday) are always caught cleanly.
    return min(parquet_end, today_vn) - timedelta(days=14)
