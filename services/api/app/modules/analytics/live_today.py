"""Direct PostgreSQL live ledger & sub-second SSE stream for Today ("Hôm nay") on /dashboard.

Reads committed SalesOrder/SalesOrderItem and SalesCustomerReturn rows directly from PostgreSQL
for today and yesterday in Vietnam time (Asia/Ho_Chi_Minh, UTC+7) so new counter sales,
online storefront orders, and customer returns appear in < 1s without waiting for Gold Parquet builds.
"""

from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import date, datetime, time as dt_time, timedelta, timezone
import json
import threading
import time
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.business_time import VIETNAM_TZ
from app.core.config import Settings
from app.core.errors import AnalyticsValidationError, LocationAccessDeniedError
from app.db.session import session_scope
from app.modules.analytics.profit_overview import (
    LISTED_PRODUCTS,
    NO_STORE_NAME_VI,
    _add_catalogue_facts,
    _change,
    _load_places,
    is_poor_earner,
)
from app.modules.analytics.profit_schemas import (
    IntradayHourPoint,
    LatestSalePulse,
    ProfitBranch,
    ProfitCategory,
    ProfitFigures,
    ProfitOverviewResponse,
    ProfitPlace,
    ProfitPoint,
    ProfitProduct,
)
from app.modules.analytics.repository import _normalize_filter_text
from app.modules.analytics.returns import NO_RETURNS, ReturnedGoods
from app.modules.analytics.schemas import DateRange
from app.modules.auth.models import AuthSession, AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.auth.service import build_auth_user_public, hash_session_token
from app.modules.commerce.models import CommerceOrder
from app.modules.finance.models import SalesCustomerReturn, SalesCustomerReturnLine
from app.modules.metrics.registry import compute_pct_change
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
)
from app.modules.organization.models import OrgLocation
from app.modules.products.models import Product, ProductCategory
from app.modules.products.profitability import user_can_view_cost
from app.modules.purchasing.models import SupplierPaymentDisbursement
from app.modules.sales.models import (
    OperationalSaleCollection,
    OperationalSaleOrder,
    SalesOrder,
    SalesOrderItem,
)
from app.modules.sales.profiles import resolve_sales_source_profile

_SANDBOX_CHANNEL = "ONLINE_SANDBOX_TEST"
_ONLINE_CHANNELS = frozenset({"ONLINE_STOREFRONT", "ONLINE_SANDBOX_TEST"})


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def _vn_hour(moment: datetime) -> int:
    return _as_utc(moment).astimezone(VIETNAM_TZ).hour


def _channel_label_vi(channel: str) -> str:
    return "Trực tuyến" if channel.strip() in _ONLINE_CHANNELS else "Tại quầy"


class LiveSalesPulseBus:
    """Thread-safe in-process wakeup bus paired with lightweight PostgreSQL fingerprint verification."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._version = 0
        self._waiters: set[tuple[asyncio.AbstractEventLoop, asyncio.Event, str | None]] = set()

    @property
    def version(self) -> int:
        with self._lock:
            return self._version

    def notify(self, source_namespace: str | None = None) -> None:
        with self._lock:
            self._version += 1
            snapshot = list(self._waiters)
        for loop, ev, ns_filter in snapshot:
            if ns_filter is not None and source_namespace is not None and ns_filter != source_namespace:
                continue
            if not loop.is_closed():
                try:
                    loop.call_soon_threadsafe(ev.set)
                except RuntimeError:
                    pass

    def register(
        self,
        loop: asyncio.AbstractEventLoop,
        *,
        source_namespace: str | None = None,
    ) -> asyncio.Event:
        ev = asyncio.Event()
        with self._lock:
            self._waiters.add((loop, ev, source_namespace))
        return ev

    def unregister(
        self,
        loop: asyncio.AbstractEventLoop,
        ev: asyncio.Event,
        *,
        source_namespace: str | None = None,
    ) -> None:
        with self._lock:
            self._waiters.discard((loop, ev, source_namespace))


GLOBAL_LIVE_SALES_PULSE_BUS = LiveSalesPulseBus()


def notify_live_sale_recorded(source_namespace: str | None = None) -> None:
    """Wake all active /dashboard live-today SSE listeners strictly AFTER database commit."""
    GLOBAL_LIVE_SALES_PULSE_BUS.notify(source_namespace)
    from app.modules.realtime.pulse_engine import emit_realtime_pulse

    emit_realtime_pulse(
        "sales",
        "inventory",
        "purchasing_finance",
        "decisions_alerts",
        source_namespace=source_namespace,
    )


@dataclass
class _SoldAcc:
    revenue: int = 0
    order_ids: set[int] = field(default_factory=set)
    units: int = 0
    cogs_sum: int = 0
    has_any_cogs: bool = False
    covered_revenue: int = 0
    name: str = ""
    category: str = ""
    product_ids: set[str] = field(default_factory=set)

    def add(
        self,
        *,
        order_id: int,
        revenue: int,
        units: int,
        line_cogs: int | None,
        product_id: str,
        product_name: str,
        category: str,
    ) -> None:
        self.revenue += revenue
        self.order_ids.add(order_id)
        self.units += units
        if line_cogs is not None:
            self.cogs_sum += line_cogs
            self.has_any_cogs = True
            self.covered_revenue += revenue
        if not self.name and product_name:
            self.name = product_name
        if not self.category and category:
            self.category = category
        self.product_ids.add(product_id)


@dataclass
class _RetAcc:
    revenue: int = 0
    quantity: int = 0
    known_restocked_cogs: int = 0
    cost_covered_revenue: int = 0
    all_costs_known: bool = True
    product_name: str = ""
    category: str = ""

    def add(
        self,
        *,
        revenue: int,
        quantity: int,
        restocked_cogs: int | None,
        product_name: str,
        category: str,
    ) -> None:
        self.revenue += revenue
        self.quantity += quantity
        if restocked_cogs is not None:
            self.known_restocked_cogs += restocked_cogs
            self.cost_covered_revenue += revenue
        else:
            self.all_costs_known = False
        if not self.product_name and product_name:
            self.product_name = product_name
        if not self.category and category:
            self.category = category

    def to_returned(self) -> ReturnedGoods:
        return ReturnedGoods(
            revenue=self.revenue,
            quantity=self.quantity,
            restocked_cogs=self.known_restocked_cogs if self.all_costs_known else None,
            cost_covered_revenue=self.cost_covered_revenue,
            known_restocked_cogs=self.known_restocked_cogs,
            product_name=self.product_name,
            category=self.category,
        )


def _live_figures(
    sold: _SoldAcc | None,
    returned: _RetAcc | None,
    *,
    can_view_cost: bool,
) -> ProfitFigures:
    """Compute ProfitFigures matching profit_overview._figures 100%, with clean 0₫ start-of-day cost semantics."""
    s_rev = sold.revenue if sold else 0
    s_orders = len(sold.order_ids) if sold else 0
    s_units = sold.units if sold else 0
    s_cogs = sold.cogs_sum if (sold and sold.has_any_cogs) else None
    s_cov = sold.covered_revenue if sold else 0

    back = returned.to_returned() if returned else NO_RETURNS
    figures = ProfitFigures(
        revenue=s_rev,
        returned_revenue=back.revenue,
        net_revenue=s_rev - back.revenue,
        orders_count=s_orders,
        units_sold=s_units,
        aov=round(s_rev / s_orders) if s_orders else None,
        return_rate_pct=round(back.revenue * 100 / s_rev, 2) if s_rev else None,
    )
    if not can_view_cost:
        return figures
    if s_rev == 0 and back.revenue == 0:
        return figures.model_copy(update={"cogs": 0, "gross_profit": 0})
    if s_cogs is None and not back.cost_covered_revenue:
        return figures
    covered = s_cov - back.cost_covered_revenue
    cogs = (s_cogs or 0) - back.known_restocked_cogs
    return figures.model_copy(
        update={
            "cogs": cogs,
            "gross_profit": covered - cogs,
            "gross_margin_pct": round((covered - cogs) * 100 / covered, 2) if covered > 0 else None,
            "cost_coverage_pct": round(s_cov * 100 / s_rev, 2) if s_rev else None,
        }
    )


def _resolve_scope_and_locations(
    session: Session,
    *,
    ns: str,
    current_user: AuthUserPublic,
    location_id: str | None,
) -> tuple[
    UserLocationScope,
    dict[str, ProfitPlace],
    list[ProfitPlace],
    dict[str, str],
    dict[int, str],
    str | None,
]:
    scope, places, open_stores, place_by_channel = _load_places(
        session, ns=ns, current_user=current_user
    )
    chosen = _normalize_filter_text(location_id)
    if chosen is not None:
        assert_location_id_permitted(scope, chosen)
        if places and chosen not in places:
            raise AnalyticsValidationError("Không tìm thấy cơ sở này trong hệ thống.")
    elif not scope.has_all_access and len(scope.allowed_location_public_ids) == 1:
        chosen = scope.allowed_location_public_ids[0]

    loc_pub_by_id: dict[int, str] = {
        int(row.id): str(row.public_id)
        for row in session.execute(
            select(OrgLocation.id, OrgLocation.public_id).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.is_system_unknown.is_(False),
            )
        )
    }
    return scope, places, open_stores, place_by_channel, loc_pub_by_id, chosen


def _sql_location_clauses(
    *,
    location_col: Any,
    channel_col: Any | None,
    loc_pub_by_id: dict[int, str],
    place_by_channel: dict[str, str],
    scope: UserLocationScope,
    chosen: str | None,
) -> tuple[list[Any], set[str] | None]:
    """Build pushdown SQL location predicates plus exact allowed public_id set."""
    if chosen is not None:
        allowed_pubs: set[str] | None = {chosen}
    elif not scope.has_all_access:
        allowed_pubs = set(scope.allowed_location_public_ids)
    else:
        return [], None

    if not allowed_pubs:
        return [location_col == -1], set()

    allowed_int_ids = [lid for lid, pub in loc_pub_by_id.items() if pub in allowed_pubs]
    mapped_channels = [ch for ch, pub in place_by_channel.items() if pub in allowed_pubs]

    parts: list[Any] = []
    if allowed_int_ids:
        parts.append(location_col.in_(allowed_int_ids))
    if channel_col is not None and mapped_channels:
        parts.append((location_col.is_(None)) & (channel_col.in_(mapped_channels)))
    if not parts:
        return [location_col == -1], allowed_pubs
    return [or_(*parts) if len(parts) > 1 else parts[0]], allowed_pubs


def _effective_place_pub(
    loc_id: int | None,
    channel: str | None,
    *,
    loc_pub_by_id: dict[int, str],
    place_by_channel: dict[str, str],
) -> str | None:
    if loc_id is not None:
        return loc_pub_by_id.get(int(loc_id))
    if channel:
        return place_by_channel.get(channel.strip())
    return None


def _compute_today_cashflow_tag(
    session: Session,
    *,
    ns: str,
    today_vn: date,
    loc_pub_by_id: dict[int, str],
    place_by_channel: dict[str, str],
    scope: UserLocationScope,
    chosen: str | None,
    can_view_cost: bool,
) -> str:
    """Lightweight (< 1ms) RBAC-scoped cashflow signature for Today's disbursements, collections, and online receipts."""
    if not can_view_cost:
        return ""
    start_utc = datetime.combine(today_vn, dt_time.min, tzinfo=VIETNAM_TZ).astimezone(timezone.utc)
    end_excl_utc = datetime.combine(
        today_vn + timedelta(days=1), dt_time.min, tzinfo=VIETNAM_TZ
    ).astimezone(timezone.utc)

    disb_loc_clauses, _ = _sql_location_clauses(
        location_col=SupplierPaymentDisbursement.location_id,
        channel_col=None,
        loc_pub_by_id=loc_pub_by_id,
        place_by_channel=place_by_channel,
        scope=scope,
        chosen=chosen,
    )
    d_row = session.execute(
        select(
            func.count(SupplierPaymentDisbursement.id),
            func.coalesce(func.sum(SupplierPaymentDisbursement.amount_vnd), 0),
        ).where(
            SupplierPaymentDisbursement.source_namespace == ns,
            SupplierPaymentDisbursement.paid_at >= start_utc,
            SupplierPaymentDisbursement.paid_at < end_excl_utc,
            *disb_loc_clauses,
        )
    ).one()

    col_loc_clauses, _ = _sql_location_clauses(
        location_col=OperationalSaleCollection.location_id,
        channel_col=None,
        loc_pub_by_id=loc_pub_by_id,
        place_by_channel=place_by_channel,
        scope=scope,
        chosen=chosen,
    )
    c_row = session.execute(
        select(
            func.count(OperationalSaleCollection.id),
            func.coalesce(func.sum(OperationalSaleCollection.amount), 0),
        ).where(
            OperationalSaleCollection.source_namespace == ns,
            OperationalSaleCollection.collected_on == today_vn,
            *col_loc_clauses,
        )
    ).one()

    onl_loc_clauses, _ = _sql_location_clauses(
        location_col=CommerceOrder.fulfilling_location_id,
        channel_col=None,
        loc_pub_by_id=loc_pub_by_id,
        place_by_channel=place_by_channel,
        scope=scope,
        chosen=chosen,
    )
    o_row = session.execute(
        select(
            func.count(CommerceOrder.id),
            func.coalesce(
                func.sum(func.greatest(0, CommerceOrder.paid_amount_vnd - CommerceOrder.refunded_amount_vnd)),
                0,
            ),
        ).where(
            CommerceOrder.source_namespace == ns,
            CommerceOrder.paid_amount_vnd > 0,
            CommerceOrder.created_at >= start_utc,
            CommerceOrder.created_at < end_excl_utc,
            *onl_loc_clauses,
        )
    ).one()

    return (
        f"|cf:{int(d_row[0] or 0)}:{int(d_row[1] or 0)}"
        f":{int(c_row[0] or 0)}:{int(c_row[1] or 0)}"
        f":{int(o_row[0] or 0)}:{int(o_row[1] or 0)}"
    )


def compute_live_today_fingerprint(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    category: str | None = None,
    now_utc: datetime | None = None,
) -> str:
    """Ultra-lightweight (< 1.5ms) RBAC-scoped DB fingerprint for Today's orders & returns."""
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    currency = profile.currency
    classification = profile.data_classification
    cat_filter = _normalize_filter_text(category)

    now = _as_utc(now_utc or _utc_now())
    now_vn = now.astimezone(VIETNAM_TZ)
    today_vn = now_vn.date()
    current_hour_vn = now_vn.hour

    scope, _, _, place_by_channel, loc_pub_by_id, chosen = _resolve_scope_and_locations(
        session, ns=ns, current_user=current_user, location_id=location_id
    )
    can_view_cost = user_can_view_cost(current_user)

    sales_loc_clauses, _ = _sql_location_clauses(
        location_col=SalesOrder.location_id,
        channel_col=SalesOrder.channel,
        loc_pub_by_id=loc_pub_by_id,
        place_by_channel=place_by_channel,
        scope=scope,
        chosen=chosen,
    )
    sales_where: list[Any] = [
        SalesOrder.source_namespace == ns,
        SalesOrder.currency == currency,
        SalesOrder.data_classification == classification,
        SalesOrder.order_date == today_vn,
        *sales_loc_clauses,
    ]
    if classification == "REAL_DATA":
        sales_where.append(SalesOrder.channel != _SANDBOX_CHANNEL)

    if cat_filter is not None:
        s_row = session.execute(
            select(
                func.count(func.distinct(SalesOrder.id)),
                func.coalesce(func.max(SalesOrder.id), 0),
                func.coalesce(func.sum(SalesOrderItem.line_revenue), 0),
            )
            .join(SalesOrder, SalesOrder.id == SalesOrderItem.order_id)
            .where(*sales_where, SalesOrderItem.category == cat_filter)
        ).one()
    else:
        s_row = session.execute(
            select(
                func.count(SalesOrder.id),
                func.coalesce(func.max(SalesOrder.id), 0),
                func.coalesce(func.sum(SalesOrder.total_revenue), 0),
            ).where(*sales_where)
        ).one()

    ret_loc_clauses, _ = _sql_location_clauses(
        location_col=SalesCustomerReturn.location_id,
        channel_col=None,
        loc_pub_by_id=loc_pub_by_id,
        place_by_channel=place_by_channel,
        scope=scope,
        chosen=chosen,
    )
    sale_id_expr = func.coalesce(
        OperationalSaleOrder.linked_sales_order_id,
        CommerceOrder.synced_sales_order_id,
    )
    ret_where: list[Any] = [
        SalesCustomerReturn.source_namespace == ns,
        SalesCustomerReturn.status == "POSTED",
        SalesCustomerReturn.return_date == today_vn,
        SalesOrder.source_namespace == ns,
        SalesOrder.currency == currency,
        SalesOrder.data_classification == classification,
        *ret_loc_clauses,
    ]
    if classification == "REAL_DATA":
        ret_where.append(SalesOrder.channel != _SANDBOX_CHANNEL)

    if cat_filter is not None:
        r_row = session.execute(
            select(
                func.count(func.distinct(SalesCustomerReturn.id)),
                func.coalesce(func.max(SalesCustomerReturn.id), 0),
                func.coalesce(func.sum(SalesCustomerReturnLine.reversed_net_revenue_amount), 0),
            )
            .join(SalesCustomerReturn, SalesCustomerReturn.id == SalesCustomerReturnLine.customer_return_id)
            .outerjoin(OperationalSaleOrder, OperationalSaleOrder.id == SalesCustomerReturn.operational_sale_id)
            .outerjoin(CommerceOrder, CommerceOrder.id == SalesCustomerReturn.commerce_order_id)
            .join(SalesOrder, SalesOrder.id == sale_id_expr)
            .where(*ret_where, SalesCustomerReturnLine.category_name_snapshot == cat_filter)
        ).one()
    else:
        r_row = session.execute(
            select(
                func.count(SalesCustomerReturn.id),
                func.coalesce(func.max(SalesCustomerReturn.id), 0),
                func.coalesce(func.sum(SalesCustomerReturn.reversed_net_revenue_amount), 0),
            )
            .outerjoin(OperationalSaleOrder, OperationalSaleOrder.id == SalesCustomerReturn.operational_sale_id)
            .outerjoin(CommerceOrder, CommerceOrder.id == SalesCustomerReturn.commerce_order_id)
            .join(SalesOrder, SalesOrder.id == sale_id_expr)
            .where(*ret_where)
        ).one()

    cashflow_tag = _compute_today_cashflow_tag(
        session,
        ns=ns,
        today_vn=today_vn,
        loc_pub_by_id=loc_pub_by_id,
        place_by_channel=place_by_channel,
        scope=scope,
        chosen=chosen,
        can_view_cost=can_view_cost,
    )
    scope_tag = "all" if scope.has_all_access else ",".join(sorted(scope.allowed_location_public_ids))
    return (
        f"{today_vn.isoformat()}|h{current_hour_vn}|c{int(can_view_cost)}|{chosen or scope_tag}"
        f"|s:{int(s_row[0])}:{int(s_row[1])}:{int(s_row[2])}"
        f"|r:{int(r_row[0])}:{int(r_row[1])}:{int(r_row[2])}"
        f"{cashflow_tag}"
    )


def compute_live_today_overview(
    session: Session | None,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    category: str | None = None,
    now_utc: datetime | None = None,
) -> ProfitOverviewResponse:
    """Query PostgreSQL ledger directly for Today (VN time) vs Yesterday with strict RBAC & cost hiding."""
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    currency = profile.currency
    classification = profile.data_classification
    is_demo = classification != "REAL_DATA"
    cat_filter = _normalize_filter_text(category)

    now = _as_utc(now_utc or _utc_now())
    now_vn = now.astimezone(VIETNAM_TZ)
    today_vn = now_vn.date()
    yesterday_vn = today_vn - timedelta(days=1)
    current_hour_vn = now_vn.hour
    can_view_cost = user_can_view_cost(current_user)

    if session is None:
        empty_totals = _live_figures(None, None, can_view_cost=can_view_cost)
        hourly = [
            IntradayHourPoint(**empty_totals.model_dump(), hour=h, label=f"{h:02d}:00", previous_net_revenue=0)
            for h in range(current_hour_vn + 1)
        ]
        return ProfitOverviewResponse(
            data_classification=classification,
            is_demo=is_demo,
            snapshot_id=f"live-{today_vn.isoformat()}",
            updated_at=now,
            currency=currency,
            can_view_cost=can_view_cost,
            can_view_all_stores=True,
            selected=None,
            stores=[],
            categories_available=[],
            available_range=DateRange(start_date=today_vn, end_date=today_vn),
            period=DateRange(start_date=today_vn, end_date=today_vn),
            comparison_period=DateRange(start_date=yesterday_vn, end_date=yesterday_vn),
            comparison_is_complete=True,
            compare_mode="previous_period",
            grain="day",
            totals=empty_totals,
            previous=_change(empty_totals, empty_totals),
            points=[
                ProfitPoint(
                    **empty_totals.model_dump(),
                    start_date=today_vn,
                    end_date=today_vn,
                    previous_net_revenue=0,
                )
            ],
            branches=[],
            categories=[],
            product_count=0,
            best_sellers=[],
            top_profit=[],
            needs_attention=[],
            needs_attention_count=0,
            is_live_today=True,
            intraday_hourly_points=hourly,
            latest_sale_event=None,
            live_cursor=f"{today_vn.isoformat()}|h{current_hour_vn}|empty",
        )

    scope, places, open_stores, place_by_channel, loc_pub_by_id, chosen = _resolve_scope_and_locations(
        session, ns=ns, current_user=current_user, location_id=location_id
    )

    # 1. Sales items for today and yesterday (indexed on order_date & source_namespace)
    sales_loc_clauses, allowed_pubs = _sql_location_clauses(
        location_col=SalesOrder.location_id,
        channel_col=SalesOrder.channel,
        loc_pub_by_id=loc_pub_by_id,
        place_by_channel=place_by_channel,
        scope=scope,
        chosen=chosen,
    )
    sales_where: list[Any] = [
        SalesOrder.source_namespace == ns,
        SalesOrder.currency == currency,
        SalesOrder.data_classification == classification,
        SalesOrder.order_date.in_((yesterday_vn, today_vn)),
        *sales_loc_clauses,
    ]
    if classification == "REAL_DATA":
        sales_where.append(SalesOrder.channel != _SANDBOX_CHANNEL)
    if cat_filter is not None:
        sales_where.append(SalesOrderItem.category == cat_filter)

    sale_rows = session.execute(
        select(
            SalesOrder.id,
            SalesOrder.public_id,
            SalesOrder.external_order_id,
            SalesOrder.order_date,
            SalesOrder.created_at,
            SalesOrder.location_id,
            SalesOrder.channel,
            SalesOrder.total_revenue,
            SalesOrderItem.product_id,
            SalesOrderItem.product_name,
            SalesOrderItem.category,
            SalesOrderItem.quantity,
            SalesOrderItem.line_revenue,
            SalesOrderItem.line_cogs,
        )
        .join(SalesOrderItem, SalesOrderItem.order_id == SalesOrder.id)
        .where(*sales_where)
    ).all()

    sold_today = _SoldAcc()
    sold_yest = _SoldAcc()
    sold_today_hour: dict[int, _SoldAcc] = defaultdict(_SoldAcc)
    sold_yest_hour: dict[int, _SoldAcc] = defaultdict(_SoldAcc)
    sold_today_place: dict[str | None, _SoldAcc] = defaultdict(_SoldAcc)
    sold_yest_place: dict[str | None, _SoldAcc] = defaultdict(_SoldAcc)
    sold_today_cat: dict[str, _SoldAcc] = defaultdict(_SoldAcc)
    sold_today_prod: dict[str, _SoldAcc] = defaultdict(_SoldAcc)
    sold_yest_prod: dict[str, _SoldAcc] = defaultdict(_SoldAcc)

    today_order_latest: tuple[datetime, int, str, str, int, str | None, str] | None = None
    today_order_rev_by_id: dict[int, int] = defaultdict(int)
    today_order_meta: dict[int, tuple[datetime, str, str, str | None, str]] = {}
    today_sales_count_ids: set[int] = set()
    today_sales_max_id = 0
    today_sales_sum = 0

    for row in sale_rows:
        oid = int(row.id)
        place_pub = _effective_place_pub(
            row.location_id,
            row.channel,
            loc_pub_by_id=loc_pub_by_id,
            place_by_channel=place_by_channel,
        )
        if allowed_pubs is not None and place_pub not in allowed_pubs:
            continue

        rev = int(row.line_revenue)
        qty = int(row.quantity)
        cogs = int(row.line_cogs) if row.line_cogs is not None else None
        pid = str(row.product_id)
        pname = str(row.product_name)
        cat = str(row.category)
        hr = _vn_hour(row.created_at)

        if row.order_date == today_vn:
            sold_today.add(
                order_id=oid, revenue=rev, units=qty, line_cogs=cogs, product_id=pid, product_name=pname, category=cat
            )
            sold_today_hour[hr].add(
                order_id=oid, revenue=rev, units=qty, line_cogs=cogs, product_id=pid, product_name=pname, category=cat
            )
            sold_today_place[place_pub].add(
                order_id=oid, revenue=rev, units=qty, line_cogs=cogs, product_id=pid, product_name=pname, category=cat
            )
            sold_today_cat[cat].add(
                order_id=oid, revenue=rev, units=qty, line_cogs=cogs, product_id=pid, product_name=pname, category=cat
            )
            sold_today_prod[pid].add(
                order_id=oid, revenue=rev, units=qty, line_cogs=cogs, product_id=pid, product_name=pname, category=cat
            )
            today_sales_count_ids.add(oid)
            if oid > today_sales_max_id:
                today_sales_max_id = oid
            today_sales_sum += rev
            today_order_rev_by_id[oid] += rev
            if oid not in today_order_meta:
                today_order_meta[oid] = (
                    _as_utc(row.created_at),
                    str(row.public_id),
                    str(row.external_order_id),
                    place_pub,
                    str(row.channel),
                )
        else:
            sold_yest.add(
                order_id=oid, revenue=rev, units=qty, line_cogs=cogs, product_id=pid, product_name=pname, category=cat
            )
            sold_yest_hour[hr].add(
                order_id=oid, revenue=rev, units=qty, line_cogs=cogs, product_id=pid, product_name=pname, category=cat
            )
            sold_yest_place[place_pub].add(
                order_id=oid, revenue=rev, units=qty, line_cogs=cogs, product_id=pid, product_name=pname, category=cat
            )
            sold_yest_prod[pid].add(
                order_id=oid, revenue=rev, units=qty, line_cogs=cogs, product_id=pid, product_name=pname, category=cat
            )

    for oid, (ts, pub_id, ext_code, place_pub, ch) in today_order_meta.items():
        amt = today_order_rev_by_id[oid]
        if today_order_latest is None or (ts, oid) > (today_order_latest[0], today_order_latest[1]):
            today_order_latest = (ts, oid, pub_id, ext_code, amt, place_pub, ch)

    # 2. Customer returns for today and yesterday (exact parity with worker._export_customer_returns)
    ret_loc_clauses, _ = _sql_location_clauses(
        location_col=SalesCustomerReturn.location_id,
        channel_col=None,
        loc_pub_by_id=loc_pub_by_id,
        place_by_channel=place_by_channel,
        scope=scope,
        chosen=chosen,
    )
    sale_id_expr = func.coalesce(
        OperationalSaleOrder.linked_sales_order_id,
        CommerceOrder.synced_sales_order_id,
    )
    ret_where: list[Any] = [
        SalesCustomerReturn.source_namespace == ns,
        SalesCustomerReturn.status == "POSTED",
        SalesCustomerReturn.return_date.in_((yesterday_vn, today_vn)),
        SalesOrder.source_namespace == ns,
        SalesOrder.currency == currency,
        SalesOrder.data_classification == classification,
        *ret_loc_clauses,
    ]
    if classification == "REAL_DATA":
        ret_where.append(SalesOrder.channel != _SANDBOX_CHANNEL)
    if cat_filter is not None:
        ret_where.append(SalesCustomerReturnLine.category_name_snapshot == cat_filter)

    ret_rows = session.execute(
        select(
            SalesCustomerReturn.id,
            SalesCustomerReturn.public_id,
            SalesCustomerReturn.return_code,
            SalesCustomerReturn.return_date,
            SalesCustomerReturn.created_at,
            SalesCustomerReturn.location_id,
            SalesOrder.channel,
            SalesCustomerReturnLine.external_product_id_snapshot,
            SalesCustomerReturnLine.product_name_snapshot,
            SalesCustomerReturnLine.category_name_snapshot,
            SalesCustomerReturnLine.return_base_qty,
            SalesCustomerReturnLine.reversed_net_revenue_amount,
            SalesCustomerReturnLine.item_condition,
            SalesCustomerReturnLine.restocked_cogs_reversed_amount,
        )
        .join(SalesCustomerReturnLine, SalesCustomerReturnLine.customer_return_id == SalesCustomerReturn.id)
        .outerjoin(OperationalSaleOrder, OperationalSaleOrder.id == SalesCustomerReturn.operational_sale_id)
        .outerjoin(CommerceOrder, CommerceOrder.id == SalesCustomerReturn.commerce_order_id)
        .join(SalesOrder, SalesOrder.id == sale_id_expr)
        .where(*ret_where)
    ).all()

    ret_today = _RetAcc()
    ret_yest = _RetAcc()
    ret_today_hour: dict[int, _RetAcc] = defaultdict(_RetAcc)
    ret_yest_hour: dict[int, _RetAcc] = defaultdict(_RetAcc)
    ret_today_place: dict[str | None, _RetAcc] = defaultdict(_RetAcc)
    ret_yest_place: dict[str | None, _RetAcc] = defaultdict(_RetAcc)
    ret_today_cat: dict[str, _RetAcc] = defaultdict(_RetAcc)
    ret_today_prod: dict[str, _RetAcc] = defaultdict(_RetAcc)
    ret_yest_prod: dict[str, _RetAcc] = defaultdict(_RetAcc)

    today_ret_rev_by_id: dict[int, int] = defaultdict(int)
    today_ret_meta: dict[int, tuple[datetime, str, str, str | None, str]] = {}
    today_ret_count_ids: set[int] = set()
    today_ret_max_id = 0
    today_ret_sum = 0

    for row in ret_rows:
        rid = int(row.id)
        place_pub = loc_pub_by_id.get(int(row.location_id)) if row.location_id is not None else None
        if allowed_pubs is not None and place_pub not in allowed_pubs:
            continue

        rev = int(row.reversed_net_revenue_amount)
        qty = int(row.return_base_qty)
        if row.item_condition != "RESTOCKABLE":
            restocked_cogs: int | None = 0
        else:
            restocked_cogs = (
                int(row.restocked_cogs_reversed_amount)
                if row.restocked_cogs_reversed_amount is not None
                else None
            )
        pid = str(row.external_product_id_snapshot)
        pname = str(row.product_name_snapshot)
        cat = str(row.category_name_snapshot)
        hr = _vn_hour(row.created_at)

        if row.return_date == today_vn:
            ret_today.add(revenue=rev, quantity=qty, restocked_cogs=restocked_cogs, product_name=pname, category=cat)
            ret_today_hour[hr].add(
                revenue=rev, quantity=qty, restocked_cogs=restocked_cogs, product_name=pname, category=cat
            )
            ret_today_place[place_pub].add(
                revenue=rev, quantity=qty, restocked_cogs=restocked_cogs, product_name=pname, category=cat
            )
            ret_today_cat[cat].add(
                revenue=rev, quantity=qty, restocked_cogs=restocked_cogs, product_name=pname, category=cat
            )
            ret_today_prod[pid].add(
                revenue=rev, quantity=qty, restocked_cogs=restocked_cogs, product_name=pname, category=cat
            )
            today_ret_count_ids.add(rid)
            if rid > today_ret_max_id:
                today_ret_max_id = rid
            today_ret_sum += rev
            today_ret_rev_by_id[rid] += rev
            if rid not in today_ret_meta:
                today_ret_meta[rid] = (
                    _as_utc(row.created_at),
                    str(row.public_id),
                    str(row.return_code),
                    place_pub,
                    str(row.channel),
                )
        else:
            ret_yest.add(revenue=rev, quantity=qty, restocked_cogs=restocked_cogs, product_name=pname, category=cat)
            ret_yest_hour[hr].add(
                revenue=rev, quantity=qty, restocked_cogs=restocked_cogs, product_name=pname, category=cat
            )
            ret_yest_place[place_pub].add(
                revenue=rev, quantity=qty, restocked_cogs=restocked_cogs, product_name=pname, category=cat
            )
            ret_yest_prod[pid].add(
                revenue=rev, quantity=qty, restocked_cogs=restocked_cogs, product_name=pname, category=cat
            )

    today_ret_latest: tuple[datetime, int, str, str, int, str | None, str] | None = None
    for rid, (ts, pub_id, rcode, place_pub, ch) in today_ret_meta.items():
        amt = today_ret_rev_by_id[rid]
        if today_ret_latest is None or (ts, rid) > (today_ret_latest[0], today_ret_latest[1]):
            today_ret_latest = (ts, rid, pub_id, rcode, amt, place_pub, ch)

    # 3. Latest sale or return event today
    latest_event: LatestSalePulse | None = None
    pick_kind: str | None = None
    picked: tuple[datetime, int, str, str, int, str | None, str] | None = None
    if today_order_latest is not None and today_ret_latest is not None:
        if today_order_latest[0] >= today_ret_latest[0]:
            pick_kind, picked = "SALE", today_order_latest
        else:
            pick_kind, picked = "RETURN", today_ret_latest
    elif today_order_latest is not None:
        pick_kind, picked = "SALE", today_order_latest
    elif today_ret_latest is not None:
        pick_kind, picked = "RETURN", today_ret_latest

    if picked is not None and pick_kind is not None:
        ts, _, pub_id, code, amt, place_pub, ch = picked
        place = places.get(place_pub) if place_pub else None
        latest_event = LatestSalePulse(
            event_id=f"{'sale' if pick_kind == 'SALE' else 'ret'}:{pub_id}",
            event_kind="SALE" if pick_kind == "SALE" else "RETURN",
            order_code=code,
            amount_delta_vnd=amt if pick_kind == "SALE" else -amt,
            location_id=place.location_id if place else place_pub,
            location_name=place.location_name if place else NO_STORE_NAME_VI,
            channel=ch,
            channel_label_vi=_channel_label_vi(ch),
            occurred_at=ts,
            occurred_time_vi=ts.astimezone(VIETNAM_TZ).strftime("%H:%M:%S"),
        )

    # 4. Compute totals, comparison, hourly series, branches, categories, products
    totals = _live_figures(sold_today, ret_today, can_view_cost=can_view_cost)
    before = _live_figures(sold_yest, ret_yest, can_view_cost=can_view_cost)

    def share(part: int | None, whole: int | None) -> float | None:
        return round(part * 100 / whole, 2) if part is not None and whole is not None and whole > 0 else None

    max_hour_with_data = max(
        [current_hour_vn, *sold_today_hour.keys(), *ret_today_hour.keys()],
        default=current_hour_vn,
    )
    max_hour_with_data = min(23, max_hour_with_data)
    intraday_hourly_points: list[IntradayHourPoint] = []
    for hr in range(max_hour_with_data + 1):
        hr_fig = _live_figures(
            sold_today_hour.get(hr),
            ret_today_hour.get(hr),
            can_view_cost=can_view_cost,
        )
        yest_hr_fig = _live_figures(
            sold_yest_hour.get(hr),
            ret_yest_hour.get(hr),
            can_view_cost=can_view_cost,
        )
        intraday_hourly_points.append(
            IntradayHourPoint(
                **hr_fig.model_dump(),
                hour=hr,
                label=f"{hr:02d}:00",
                previous_net_revenue=yest_hr_fig.net_revenue,
            )
        )

    all_place_keys = set(sold_today_place.keys()) | set(ret_today_place.keys())
    branches: list[ProfitBranch] = []
    for key in all_place_keys:
        row_fig = _live_figures(
            sold_today_place.get(key),
            ret_today_place.get(key),
            can_view_cost=can_view_cost,
        )
        past_fig = _live_figures(
            sold_yest_place.get(key),
            ret_yest_place.get(key),
            can_view_cost=can_view_cost,
        )
        place = places.get(key) if key else None
        branches.append(
            ProfitBranch(
                **row_fig.model_dump(),
                location_id=place.location_id if place else key,
                location_code=place.location_code if place else (key or "—"),
                location_name=place.location_name if place else (key or NO_STORE_NAME_VI),
                revenue_share_pct=share(row_fig.net_revenue, totals.net_revenue) or 0.0,
                profit_share_pct=share(row_fig.gross_profit, totals.gross_profit),
                previous=_change(row_fig, past_fig),
            )
        )

    # Every open store in scope is always listed, even with 0 ₫ at the start of the day
    listed = {b.location_id for b in branches}
    for place in open_stores:
        if place.location_id in listed or (chosen is not None and place.location_id != chosen):
            continue
        zero_fig = _live_figures(None, None, can_view_cost=can_view_cost)
        past_fig = _live_figures(
            sold_yest_place.get(place.location_id),
            ret_yest_place.get(place.location_id),
            can_view_cost=can_view_cost,
        )
        branches.append(
            ProfitBranch(
                **zero_fig.model_dump(),
                **place.model_dump(),
                revenue_share_pct=0.0,
                profit_share_pct=None,
                previous=_change(zero_fig, past_fig),
            )
        )
    branches.sort(key=lambda b: (b.location_id is None, -b.net_revenue, b.location_code))

    all_cat_keys = set(sold_today_cat.keys()) | set(ret_today_cat.keys())
    categories: list[ProfitCategory] = []
    for key in all_cat_keys:
        s_acc = sold_today_cat.get(key)
        r_acc = ret_today_cat.get(key)
        row_fig = _live_figures(s_acc, r_acc, can_view_cost=can_view_cost)
        categories.append(
            ProfitCategory(
                **row_fig.model_dump(),
                category=key,
                product_count=len(s_acc.product_ids) if s_acc else 0,
                revenue_share_pct=share(row_fig.net_revenue, totals.net_revenue) or 0.0,
                profit_share_pct=share(row_fig.gross_profit, totals.gross_profit),
            )
        )
    categories.sort(key=lambda c: (-c.net_revenue, c.category))

    all_prod_keys = set(sold_today_prod.keys()) | set(ret_today_prod.keys())
    products: list[ProfitProduct] = []
    for key in all_prod_keys:
        s_acc = sold_today_prod.get(key)
        r_acc = ret_today_prod.get(key)
        row_fig = _live_figures(s_acc, r_acc, can_view_cost=can_view_cost)
        past_fig = (
            _live_figures(sold_yest_prod.get(key), ret_yest_prod.get(key), can_view_cost=can_view_cost)
            if (key in sold_yest_prod or key in ret_yest_prod)
            else None
        )
        pname = (s_acc.name if s_acc and s_acc.name else (r_acc.product_name if r_acc else key))
        pcat = (s_acc.category if s_acc and s_acc.category else (r_acc.category if r_acc else "Khác"))
        products.append(
            ProfitProduct(
                **row_fig.model_dump(),
                product_id=key,
                product_name=pname,
                category=pcat,
                revenue_share_pct=share(row_fig.net_revenue, totals.net_revenue) or 0.0,
                growth_pct=compute_pct_change(row_fig.net_revenue, past_fig.net_revenue)[0] if past_fig else None,
            )
        )
    products.sort(key=lambda p: (-p.net_revenue, p.product_name))
    _add_catalogue_facts(session, ns=ns, products=products)

    earning = [p for p in products if p.gross_profit is not None]
    top_profit = sorted((p for p in earning if p.gross_profit > 0), key=lambda p: (-p.gross_profit, p.product_name))
    attention = sorted((p for p in earning if is_poor_earner(p)), key=lambda p: (p.gross_margin_pct, p.product_name))

    # 5. Available date range & category list (< 1ms)
    range_where: list[Any] = [
        SalesOrder.source_namespace == ns,
        SalesOrder.currency == currency,
        SalesOrder.data_classification == classification,
    ]
    if classification == "REAL_DATA":
        range_where.append(SalesOrder.channel != _SANDBOX_CHANNEL)
    date_bounds = session.execute(
        select(func.min(SalesOrder.order_date), func.max(SalesOrder.order_date)).where(*range_where)
    ).one()
    min_d = min(date_bounds[0], today_vn) if date_bounds[0] is not None else today_vn
    max_d = max(date_bounds[1], today_vn) if date_bounds[1] is not None else today_vn

    cat_available = sorted(
        {
            str(c)
            for c in session.scalars(
                select(ProductCategory.name).where(ProductCategory.source_namespace == ns).distinct()
            )
            if c
        }
        | all_cat_keys
    )

    cashflow_tag = _compute_today_cashflow_tag(
        session,
        ns=ns,
        today_vn=today_vn,
        loc_pub_by_id=loc_pub_by_id,
        place_by_channel=place_by_channel,
        scope=scope,
        chosen=chosen,
        can_view_cost=can_view_cost,
    )
    scope_tag = "all" if scope.has_all_access else ",".join(sorted(scope.allowed_location_public_ids))
    live_cursor = (
        f"{today_vn.isoformat()}|h{current_hour_vn}|c{int(can_view_cost)}|{chosen or scope_tag}"
        f"|s:{len(today_sales_count_ids)}:{today_sales_max_id}:{today_sales_sum}"
        f"|r:{len(today_ret_count_ids)}:{today_ret_max_id}:{today_ret_sum}"
        f"{cashflow_tag}"
    )

    return ProfitOverviewResponse(
        data_classification=classification,
        is_demo=is_demo,
        snapshot_id=f"live-{today_vn.isoformat()}",
        updated_at=now,
        currency=currency,
        can_view_cost=can_view_cost,
        can_view_all_stores=scope.has_all_access,
        selected=places.get(chosen) if chosen else None,
        stores=open_stores,
        categories_available=cat_available,
        available_range=DateRange(start_date=min_d, end_date=max_d),
        period=DateRange(start_date=today_vn, end_date=today_vn),
        comparison_period=DateRange(start_date=yesterday_vn, end_date=yesterday_vn),
        comparison_is_complete=True,
        compare_mode="previous_period",
        grain="day",
        totals=totals,
        previous=_change(totals, before),
        points=[
            ProfitPoint(
                **totals.model_dump(),
                start_date=today_vn,
                end_date=today_vn,
                previous_net_revenue=before.net_revenue,
            )
        ],
        branches=branches,
        categories=categories,
        product_count=len(products),
        best_sellers=products[:LISTED_PRODUCTS],
        top_profit=top_profit[:LISTED_PRODUCTS],
        needs_attention=attention[:LISTED_PRODUCTS],
        needs_attention_count=len(attention),
        is_live_today=True,
        intraday_hourly_points=intraday_hourly_points,
        latest_sale_event=latest_event,
        live_cursor=live_cursor,
    )


def _load_live_session_user(
    session: Session,
    *,
    source_namespace: str,
    token_hash: str | None,
    fallback_user: AuthUserPublic,
) -> AuthUserPublic | None:
    """Re-verify active AuthSession + current permissions & location scope so revocations take effect immediately."""
    if token_hash is None:
        return fallback_user
    now = _utc_now()
    row = session.execute(
        select(AuthSession, AuthUser)
        .join(AuthUser, AuthUser.id == AuthSession.user_id)
        .where(
            AuthSession.token_hash == token_hash,
            AuthSession.user_id == fallback_user.id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > now,
            AuthUser.is_active.is_(True),
        )
    ).first()
    if row is None:
        return None
    _, db_user = row
    if db_user.must_change_password:
        return None
    fresh_user = build_auth_user_public(session, db_user, source_namespace=source_namespace)
    if "dashboard:view" not in fresh_user.permissions:
        return None
    return fresh_user


def _poll_live_today_tick(
    settings: Settings,
    *,
    source_namespace: str,
    token_hash: str | None,
    fallback_user: AuthUserPublic,
    location_id: str | None,
    category: str | None,
    last_fingerprint: str | None,
) -> tuple[bool, str | None, str | None]:
    """Check live session & DB fingerprint; only compute full snapshot JSON when changed."""
    with session_scope(settings) as session:
        live_user = _load_live_session_user(
            session,
            source_namespace=source_namespace,
            token_hash=token_hash,
            fallback_user=fallback_user,
        )
        if live_user is None:
            return False, None, None

        try:
            fingerprint = compute_live_today_fingerprint(
                session,
                settings=settings,
                current_user=live_user,
                location_id=location_id,
                category=category,
            )
        except (LocationAccessDeniedError, AnalyticsValidationError):
            return False, None, None

        if last_fingerprint is not None and fingerprint == last_fingerprint:
            return True, fingerprint, None

        snapshot = compute_live_today_overview(
            session,
            settings=settings,
            current_user=live_user,
            location_id=location_id,
            category=category,
        )
        return True, fingerprint, snapshot.model_dump_json()


async def stream_live_today_sse(
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    raw_access_token: str | None,
    location_id: str | None = None,
    category: str | None = None,
    poll_interval_seconds: float = 1.2,
    keepalive_seconds: float = 15.0,
    max_duration_seconds: float = 300.0,
) -> AsyncIterator[str]:
    """Async SSE generator pushing Today's RBAC-scoped snapshot immediately on every new sale or return."""
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    token_hash = hash_session_token(raw_access_token) if raw_access_token else None
    loop = asyncio.get_running_loop()
    wake_event = GLOBAL_LIVE_SALES_PULSE_BUS.register(loop, source_namespace=ns)

    started_at = time.monotonic()
    last_sent_at = started_at
    seq = 0
    last_fingerprint: str | None = None

    try:
        ok, fp, payload_json = await asyncio.to_thread(
            _poll_live_today_tick,
            settings,
            source_namespace=ns,
            token_hash=token_hash,
            fallback_user=current_user,
            location_id=location_id,
            category=category,
            last_fingerprint=None,
        )
        if not ok or payload_json is None:
            yield 'event: session_revoked\ndata: {"reason":"SESSION_INVALID"}\n\n'
            return

        seq += 1
        last_fingerprint = fp
        yield f"id: {seq}\nevent: snapshot\ndata: {payload_json}\n\n"
        last_sent_at = time.monotonic()

        while (time.monotonic() - started_at) < max_duration_seconds:
            try:
                await asyncio.wait_for(wake_event.wait(), timeout=poll_interval_seconds)
            except asyncio.TimeoutError:
                pass
            # Clear BEFORE querying DB so any notify arriving during the query wakes next loop immediately.
            wake_event.clear()

            ok, fp, payload_json = await asyncio.to_thread(
                _poll_live_today_tick,
                settings,
                source_namespace=ns,
                token_hash=token_hash,
                fallback_user=current_user,
                location_id=location_id,
                category=category,
                last_fingerprint=last_fingerprint,
            )
            if not ok:
                yield 'event: session_revoked\ndata: {"reason":"SESSION_INVALID"}\n\n'
                return

            if payload_json is not None:
                seq += 1
                last_fingerprint = fp
                yield f"id: {seq}\nevent: snapshot\ndata: {payload_json}\n\n"
                last_sent_at = time.monotonic()
            elif (time.monotonic() - last_sent_at) >= keepalive_seconds:
                yield f": keepalive {json.dumps({'ts': _utc_now().isoformat()})}\n\n"
                last_sent_at = time.monotonic()
    except asyncio.CancelledError:
        return
    finally:
        GLOBAL_LIVE_SALES_PULSE_BUS.unregister(loop, wake_event, source_namespace=ns)
