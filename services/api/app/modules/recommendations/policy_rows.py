"""One row per product and location that needs a decision, built from stock, sales, forecast, lots and margin.

Everything here is a plain calculation on stored data: no text for the screen, no AI call, no writes.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time as dt_time, timedelta, timezone
from decimal import Decimal
import hashlib
import math
import threading
import time
from typing import Any

import duckdb
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.business_time import VIETNAM_TZ, vietnam_date
from app.core.config import Settings
from app.core.errors import GoldDatasetNotReadyError, LocationAccessDeniedError, ReplenishmentNotFoundError
from app.data_pipeline.duckdb_rows import insert_rows
from app.ml.source import pin_active_snapshot
from app.modules.advisor.service import _compute_advisor_db_watermark, _dsn_fingerprint
from app.modules.alerts.models import AlertRuleConfig
from app.modules.analytics.live_overlay import compute_overlay_cutoff, load_live_sales_overlay_rows
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.models import (
    CommerceBackInStockAlert,
    CommerceCart,
    CommerceCartItem,
    CommerceOrder,
    CommerceOrderItem,
)
from app.modules.inventory.lot_flow import lot_stock_map, sellable_units
from app.modules.inventory.lot_models import InventoryLot
from app.modules.inventory.lot_service import business_today_vn
from app.modules.inventory.models import StockBalance, StockTransfer, StockTransferLine
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgBusinessCalendarDay, OrgChannelLocationMapping, OrgLocation
from app.modules.products.models import Product, ProductCategory
from app.modules.products.profitability import user_can_view_cost
from app.modules.purchasing.models import PurchaseOrder, PurchaseOrderLine, Supplier, SupplierProductTerm
from app.modules.recommendations.models import DecisionProposal
from app.modules.recommendations.policy_schemas import (
    DemandBasis,
    FulfillmentMode,
    PolicyFulfillmentPlan,
    PolicyGroup,
    PolicyHorizonDays,
    PolicyKind,
    PolicyLane,
    PolicySeverity,
)
from app.modules.replenishment.models import ReplenishmentPlan, ReplenishmentPlanLine
from app.modules.replenishment.schemas import (
    ReplenishmentEvaluatedLine,
    ReplenishmentHorizonDays,
    ReplenishmentPolicyRequest,
    SERVICE_LEVEL_Z_FACTORS,
    ServiceLevelCode,
)
from app.modules.replenishment.service import compute_replenishment_evaluation
from app.modules.sales.models import SalesOrder
from app.modules.sales.profiles import resolve_sales_source_profile

RULE_STOCKOUT = "STOCKOUT_IMMINENT"
RULE_SURGE = "HIGH_DEMAND_SURGE"
DEFAULT_IMMINENT_DAYS = 3.0
DEFAULT_SURGE_PCT = 50.0
# A jump from 1 to 2 units is +100% and means nothing: a surge also needs this much volume.
SURGE_MIN_UNITS = 5
SURGE_MIN_ORDERS = 3
RECENT_DAYS = 30
NEAR_EXPIRY_DAYS = 30
URGENT_EXPIRY_DAYS = 7
OVERSTOCK_COVER_DAYS = 60
OVERSTOCK_FLOOR_MULTIPLE = 3
# Overstock without an expiry date is a slow problem: each store decides on its costliest ones first.
OVERSTOCK_DECISIONS_PER_STORE = 5
HEAVY_NEAR_EXPIRY_SHARE = 0.4
# Same line the advisor draws between a low and a healthy margin
TARGET_MARGIN_PCT = 15.0
# One discounted basket says little about a price: a thin margin needs repeated sales, a loss does not
THIN_MARGIN_MIN_ORDERS = 2
PRICE_STEP_VND = 500
NO_SALES_NOTE_VI = "Chưa đọc được lịch sử bán theo cơ sở, nên chưa tính được sức mua và dự báo."
POLICY_KEY_PREFIX = "policy:"

ACTIONABLE = ("RECOMMENDED_BUY", "RECOMMENDED_TRANSFER", "RECOMMENDED_MIXED")


@dataclass(frozen=True)
class SalesWindow:
    current_units: int = 0
    current_orders: int = 0
    previous_units: int = 0
    previous_orders: int = 0
    recent_units: int = 0
    recent_days_used: int = RECENT_DAYS


@dataclass(frozen=True)
class StoreMargin:
    """What one product earned at one store in the last 30 days, before returned goods."""

    margin_pct: float
    revenue: float
    average_price: float
    unit_cost: float
    orders: int


@dataclass
class PolicyRow:
    kind: PolicyKind
    groups: list[PolicyGroup]
    severity: PolicySeverity
    product_id: str
    product_public_id: str
    product_code: str | None
    product_name: str
    category: str
    unit: str
    location_id: str | None
    location_name: str
    sellable: int = 0
    inbound: int = 0
    open_drafts: int = 0
    minimum_stock: int = 0
    daily_units: float | None = None
    daily_basis: DemandBasis | None = None
    demand_in_horizon: float | None = None
    days_of_cover: float | None = None
    near_expiry_units: int = 0
    earliest_expiry: date | None = None
    sales: SalesWindow = field(default_factory=SalesWindow)
    surge_pct: float | None = None
    margin_pct: float | None = None
    line: ReplenishmentEvaluatedLine | None = None
    reference_units: int | None = None
    suggested_minimum: int | None = None
    excess_units: int = 0
    is_near_expiry_heavy: bool = False
    impact: float = 0.0
    growth_pct: float | None = None
    central_units: int | None = None
    average_price: float | None = None
    list_price: float | None = None
    suggested_price: int | None = None
    discount_pct: int | None = None
    is_minor: bool = False
    product_pk: int = 0
    is_warehouse: bool = False
    daily_benchmark_source: str | None = None
    target_stock_units: int | None = None
    required_units: int = 0
    fulfillment_plan: PolicyFulfillmentPlan | None = None
    financial_impact_vnd: int | None = None
    financial_impact_label_vi: str | None = None
    capital_saved_vnd: int | None = None
    online_waiting_customers: int = 0
    unit_cost_vnd: int | None = None

    @property
    def key(self) -> tuple[str | None, str]:
        return (self.location_id, self.product_id)

    @property
    def lane(self) -> PolicyLane:
        """The one column this decision belongs to: transfer first when central or peer store covers shortage."""
        if self.kind in ("CLEAR_STOCK", "REVIEW_PRICE"):
            return "CLEAR_STOCK" if self.kind == "CLEAR_STOCK" else "REVIEW_PRICE"
        if self.kind == "RESTOCK":
            if self.fulfillment_plan is not None:
                if self.fulfillment_plan.mode in ("TRANSFER_FROM_CENTRAL", "TRANSFER_FROM_PEER_STORE"):
                    return "TRANSFER"
                return "RESTOCK"
            if self.line is not None and self.line.eligibility_status in ACTIONABLE:
                moved = int(self.line.system_suggested_transfer_base_qty or 0)
                if moved > 0 and moved >= int(self.line.system_suggested_buy_base_qty or 0):
                    return "TRANSFER"
        return "RESTOCK"

    def sort_key(self) -> tuple[int, int, float, float, str, str]:
        """Most urgent first: empty shelves, online waiting demand, thin cover, ageing goods, surges, losses, overstock."""
        if self.kind == "RESTOCK":
            rank = 0 if self.severity == "CRITICAL" else 1
        elif self.kind == "CLEAR_STOCK":
            rank = 2 if self.near_expiry_units else 6
        elif self.kind == "RAISE_MIN_STOCK":
            rank = 3
        else:
            rank = 4 if (self.margin_pct or 0) < 0 else 5
        online_priority = 0 if self.online_waiting_customers > 0 else 1
        cover = self.days_of_cover if (rank < 2 and self.days_of_cover is not None) else 0.0
        return (rank, online_priority, cover, -self.impact, self.product_name.casefold(), self.location_name)


@dataclass(frozen=True)
class OrgPlace:
    public_id: str
    code: str
    name: str
    is_store: bool


@dataclass(frozen=True)
class PolicyData:
    """Rows of one scope, before any search or paging."""

    source_namespace: str
    data_classification: str
    rows: list[PolicyRow]
    all_rows: list[PolicyRow]
    as_of_sales: date | None
    horizon_days: int
    service_level: ServiceLevelCode
    surge_pct: float
    imminent_days: float
    cost_visible: bool
    locations: list[OrgPlace]
    central_name: str | None
    central_location_id: str | None
    sales_file: str | None
    location_by_channel: dict[str, str]
    notice_vi: str | None
    live_sales_rows: tuple[tuple[Any, ...], ...] = ()


_CACHE_LOCK = threading.Lock()
# The key below follows everything the rows are made from; the limit only covers rows edited outside the app
_CACHE_TTL_SEC = 1800.0
_CACHE_MAX = 24
_CACHE: OrderedDict[tuple[Any, ...], tuple[float, PolicyData]] = OrderedDict()
_BUILD_LOCKS: dict[tuple[Any, ...], threading.Lock] = {}


def policy_watermark(session: Session, *, source_namespace: str) -> str:
    """Changes whenever stock, orders, documents, plans, proposals, alert thresholds, places, suppliers or groups change."""
    parts = [_compute_advisor_db_watermark(session, source_namespace=source_namespace)]
    for model, stamp in (
        (PurchaseOrder, PurchaseOrder.updated_at),
        (StockTransfer, StockTransfer.updated_at),
        (ReplenishmentPlan, ReplenishmentPlan.updated_at),
        (DecisionProposal, DecisionProposal.updated_at),
        (AlertRuleConfig, AlertRuleConfig.updated_at),
        (OrgBusinessCalendarDay, OrgBusinessCalendarDay.updated_at),
        (Supplier, Supplier.updated_at),
        (SupplierProductTerm, SupplierProductTerm.updated_at),
        (SalesOrder, SalesOrder.created_at),
        (CommerceOrder, CommerceOrder.updated_at),
        (CommerceBackInStockAlert, CommerceBackInStockAlert.created_at),
        (CommerceCart, CommerceCart.updated_at),
    ):
        count, latest = session.execute(
            select(func.count(model.id), func.max(stamp)).where(model.source_namespace == source_namespace)
        ).one()
        parts.append(f"{count}:{latest}")
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:20]


def read_thresholds(session: Session, *, source_namespace: str) -> tuple[float, float]:
    """(days of cover that count as imminent, growth % that counts as a surge), as set in the alert rules."""
    found = {
        code: float(value)
        for code, value in session.execute(
            select(AlertRuleConfig.rule_code, AlertRuleConfig.threshold_value).where(
                AlertRuleConfig.source_namespace == source_namespace,
                AlertRuleConfig.rule_code.in_((RULE_STOCKOUT, RULE_SURGE)),
                AlertRuleConfig.threshold_value.is_not(None),
            )
        )
    }
    return (
        max(0.0, found.get(RULE_STOCKOUT, DEFAULT_IMMINENT_DAYS)),
        max(1.0, found.get(RULE_SURGE, DEFAULT_SURGE_PCT)),
    )


def load_policy_data(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    horizon_days: PolicyHorizonDays = 7,
    service_level: ServiceLevelCode = "SL_90",
) -> PolicyData:
    """Rows for what this account may see. Reused until something underneath changes, half an hour at most.

    Everything in scope is calculated once; picking a branch only filters it.
    """
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    if scope.enforced and not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()
    wanted = location_id.strip() if location_id and location_id.strip() else None
    if wanted:
        assert_location_id_permitted(scope, wanted)
    limited = scope.enforced and not scope.has_all_access
    cost_visible = user_can_view_cost(current_user)
    try:
        snapshot = pin_active_snapshot(settings)
    except (GoldDatasetNotReadyError, ValueError):
        snapshot = None
    key = (
        _dsn_fingerprint(settings),
        policy_watermark(session, source_namespace=ns),
        snapshot.manifest.data_fingerprint if snapshot else None,
        tuple(sorted(scope.allowed_location_ids)) if limited else None,
        cost_visible,
        int(horizon_days),
        service_level,
        business_today_vn(),
    )

    def for_branch(data: PolicyData) -> PolicyData:
        if wanted is None:
            return data
        if wanted not in {place.public_id for place in data.locations}:
            raise ReplenishmentNotFoundError("Không tìm thấy kho hoặc cửa hàng đã chọn.")
        return replace(data, rows=[row for row in data.rows if row.location_id == wanted])

    with _CACHE_LOCK:
        hit = _CACHE.get(key)
        if hit is not None and time.monotonic() < hit[0]:
            _CACHE.move_to_end(key)
            return for_branch(hit[1])
        build_lock = _BUILD_LOCKS.setdefault(key, threading.Lock())
    # Two screens opening together wait for one calculation instead of running it twice
    with build_lock:
        with _CACHE_LOCK:
            hit = _CACHE.get(key)
            if hit is not None and time.monotonic() < hit[0]:
                return for_branch(hit[1])
        data = _build(
            session,
            settings=settings,
            current_user=current_user,
            ns=ns,
            classification=profile.data_classification,
            scope=scope,
            limited=limited,
            horizon_days=horizon_days,
            service_level=service_level,
            cost_visible=cost_visible,
            snapshot=snapshot,
        )
        with _CACHE_LOCK:
            _CACHE[key] = (time.monotonic() + _CACHE_TTL_SEC, data)
            while len(_CACHE) > _CACHE_MAX:
                _CACHE.popitem(last=False)
            _BUILD_LOCKS.pop(key, None)
    return for_branch(data)


def _sales_file(snapshot: Any) -> str | None:
    path = snapshot.silver_valid_parquet if snapshot is not None else None
    return str(path) if path is not None and path.is_file() else None


def _fmt_vi_num(value: float | int, digits: int = 1) -> str:
    rounded = round(float(value), digits)
    text = f"{int(rounded):,}" if rounded == int(rounded) else f"{rounded:,.{digits}f}"
    return text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def _fmt_vi_money(value: int | float | Decimal) -> str:
    return f"{_fmt_vi_num(round(float(value)), 0)} ₫"


def _load_online_waiting_signals(
    session: Session,
    *,
    ns: str,
    location_ids: list[int],
) -> dict[tuple[int, int], int]:
    """Count online shoppers actively waiting on back-in-stock alerts or holding items in active carts."""
    if not location_ids:
        return {}
    counts: dict[tuple[int, int], int] = {}
    for loc_id, prod_id, cnt in session.execute(
        select(
            CommerceBackInStockAlert.location_id,
            CommerceBackInStockAlert.product_id,
            func.count(CommerceBackInStockAlert.id),
        )
        .where(
            CommerceBackInStockAlert.source_namespace == ns,
            CommerceBackInStockAlert.status == "WAITING",
            CommerceBackInStockAlert.location_id.in_(location_ids),
        )
        .group_by(CommerceBackInStockAlert.location_id, CommerceBackInStockAlert.product_id)
    ):
        counts[(int(loc_id), int(prod_id))] = counts.get((int(loc_id), int(prod_id)), 0) + int(cnt or 0)

    cart_cutoff = datetime.now(timezone.utc) - timedelta(days=14)
    for loc_id, prod_id, cnt in session.execute(
        select(
            CommerceCart.selected_location_id,
            CommerceCartItem.product_id,
            func.count(func.distinct(CommerceCart.customer_account_id)),
        )
        .join(CommerceCartItem, CommerceCartItem.cart_id == CommerceCart.id)
        .where(
            CommerceCart.source_namespace == ns,
            CommerceCart.selected_location_id.in_(location_ids),
            CommerceCart.updated_at >= cart_cutoff,
        )
        .group_by(CommerceCart.selected_location_id, CommerceCartItem.product_id)
    ):
        if loc_id is not None:
            counts[(int(loc_id), int(prod_id))] = counts.get((int(loc_id), int(prod_id)), 0) + int(cnt or 0)
    return counts


def _load_unsynced_commerce_demand(
    session: Session,
    *,
    ns: str,
    min_date: date,
) -> list[tuple[date, str, str, str, int]]:
    """Active storefront orders not yet synced into SalesOrder, for Tier-2 recent velocity without double counting."""
    start_utc = datetime.combine(min_date, dt_time.min, tzinfo=VIETNAM_TZ).astimezone(timezone.utc)
    rows = session.execute(
        select(
            CommerceOrder.created_at,
            CommerceOrder.public_id,
            OrgLocation.public_id,
            Product.external_product_id,
            CommerceOrderItem.base_quantity,
        )
        .join(CommerceOrderItem, CommerceOrderItem.order_id == CommerceOrder.id)
        .join(Product, Product.id == CommerceOrderItem.product_id)
        .join(OrgLocation, OrgLocation.id == CommerceOrder.fulfilling_location_id)
        .where(
            CommerceOrder.source_namespace == ns,
            CommerceOrder.synced_sales_order_id.is_(None),
            CommerceOrder.order_status.in_(("PAID", "CONFIRMED", "COMPLETED", "PAYMENT_PENDING")),
            CommerceOrder.fulfillment_status != "CANCELLED",
            CommerceOrder.created_at >= start_utc,
            OrgLocation.is_system_unknown.is_(False),
        )
    ).all()
    out: list[tuple[date, str, str, str, int]] = []
    for created_at, ord_pub, loc_pub, ext_pid, base_qty in rows:
        qty = int(base_qty or 0)
        if qty <= 0:
            continue
        out.append((vietnam_date(created_at), str(loc_pub), str(ext_pid), str(ord_pub), qty))
    return out


def _load_sales(
    sales_file: str | None,
    *,
    window: int,
    location_by_channel: dict[str, str],
    cost_by_product: dict[str, float],
    live_sales_rows: list[tuple[Any, ...]] | None = None,
    unsynced_commerce_rows: list[tuple[date, str, str, str, int]] | None = None,
) -> tuple[dict[tuple[str, str], SalesWindow], dict[tuple[str, str], StoreMargin], date | None, bool]:
    """Units, orders and margin per (location, product), the last sales date, and whether a full earlier window exists.

    Overlays committed PostgreSQL sales (deduplicated by order_id) on top of Parquet and merges active un-synced
    storefront orders into demand velocity so recent sales are never stale or diluted by full 30-day denominators.
    """
    if sales_file is None and not live_sales_rows and not unsynced_commerce_rows:
        return {}, {}, None, False
    con = duckdb.connect(":memory:")
    first: date | None = None
    last: date | None = None
    rows: list[tuple[Any, ...]] = []
    try:
        if sales_file is not None:
            columns = {str(c[0]) for c in con.execute("DESCRIBE SELECT * FROM read_parquet(?)", [sales_file]).fetchall()}
            cogs = "CAST(line_cogs AS BIGINT)" if "line_cogs" in columns else "CAST(NULL AS BIGINT)"
            location = "COALESCE(TRIM(CAST(location_id AS VARCHAR)), '')" if "location_id" in columns else "''"
            con.execute(
                f"""
                CREATE TEMP TABLE base_sales AS
                SELECT CAST(order_date AS DATE) AS order_date,
                       TRIM(CAST(order_id AS VARCHAR)) AS order_id,
                       {location} AS location_id,
                       COALESCE(TRIM(CAST(channel AS VARCHAR)), '') AS channel,
                       TRIM(CAST(product_id AS VARCHAR)) AS product_id,
                       CAST(quantity AS BIGINT) AS quantity,
                       CAST(line_revenue AS BIGINT) AS line_revenue,
                       {cogs} AS line_cogs
                FROM read_parquet(?)
                """,
                [sales_file],
            )
        else:
            con.execute(
                "CREATE TABLE base_sales (order_date DATE, order_id VARCHAR, location_id VARCHAR, channel VARCHAR,"
                " product_id VARCHAR, quantity BIGINT, line_revenue BIGINT, line_cogs BIGINT)"
            )

        if live_sales_rows:
            con.execute(
                "CREATE TABLE pg_live_sales (order_date DATE, order_id VARCHAR, product_id VARCHAR, product_name VARCHAR,"
                " category VARCHAR, quantity BIGINT, line_revenue BIGINT, channel VARCHAR, line_cogs BIGINT, location_id VARCHAR)"
            )
            insert_rows(con, "pg_live_sales", live_sales_rows)
            con.execute(
                """
                CREATE VIEW merged_sales AS
                SELECT order_date, order_id, location_id, channel, product_id, quantity, line_revenue, line_cogs
                FROM base_sales
                UNION ALL
                SELECT p.order_date, p.order_id, COALESCE(TRIM(p.location_id), ''), COALESCE(TRIM(p.channel), ''),
                       TRIM(p.product_id), p.quantity, p.line_revenue, p.line_cogs
                FROM pg_live_sales p
                WHERE NOT EXISTS (SELECT 1 FROM base_sales b WHERE b.order_id = p.order_id)
                """
            )
        else:
            con.execute("CREATE VIEW merged_sales AS SELECT * FROM base_sales")

        first, last = con.execute(
            "SELECT CAST(MIN(order_date) AS DATE), CAST(MAX(order_date) AS DATE) FROM merged_sales"
        ).fetchone() or (None, None)
        if unsynced_commerce_rows:
            com_dates = [r[0] for r in unsynced_commerce_rows]
            if last is None or max(com_dates) > last:
                last = max(com_dates)
            if first is None or min(com_dates) < first:
                first = min(com_dates)
        if last is None:
            return {}, {}, None, False
        current_from = last - timedelta(days=window - 1)
        previous_from = current_from - timedelta(days=window)
        recent_from = last - timedelta(days=RECENT_DAYS - 1)
        rows = con.execute(
            """
            SELECT location_id, channel, product_id,
                CAST(COALESCE(SUM(quantity) FILTER (order_date >= $cur), 0) AS BIGINT),
                COUNT(DISTINCT order_id) FILTER (order_date >= $cur),
                CAST(COALESCE(SUM(quantity) FILTER (order_date >= $prev AND order_date < $cur), 0) AS BIGINT),
                COUNT(DISTINCT order_id) FILTER (order_date >= $prev AND order_date < $cur),
                CAST(COALESCE(SUM(quantity) FILTER (order_date >= $recent), 0) AS BIGINT),
                COUNT(DISTINCT order_id) FILTER (order_date >= $recent),
                CAST(COALESCE(SUM(line_revenue) FILTER (order_date >= $recent), 0) AS BIGINT),
                CAST(COALESCE(SUM(line_cogs) FILTER (order_date >= $recent), 0) AS BIGINT),
                CAST(COALESCE(SUM(quantity) FILTER (order_date >= $recent AND line_cogs IS NULL), 0) AS BIGINT),
                CAST(MIN(order_date) FILTER (order_date >= $recent AND quantity > 0) AS DATE)
            FROM merged_sales
            WHERE order_date >= LEAST($prev, $recent)
            GROUP BY 1, 2, 3
            """,
            {"cur": current_from, "prev": previous_from, "recent": recent_from},
        ).fetchall()
    finally:
        con.close()

    current_from = last - timedelta(days=window - 1)
    previous_from = current_from - timedelta(days=window)
    recent_from = last - timedelta(days=RECENT_DAYS - 1)

    totals: dict[tuple[str, str], list[int]] = {}
    first_recent_by_pair: dict[tuple[str, str], date] = {}
    for own_location, channel, product, *rest in rows:
        figures = rest[:-1]
        first_rec_day: date | None = rest[-1]
        place = own_location or location_by_channel.get(channel)
        if place:
            pair = (str(place), str(product))
            total = totals.setdefault(pair, [0] * len(figures))
            for i, figure in enumerate(figures):
                total[i] += int(figure or 0)
            if first_rec_day is not None:
                prev_day = first_recent_by_pair.get(pair)
                if prev_day is None or first_rec_day < prev_day:
                    first_recent_by_pair[pair] = first_rec_day

    if unsynced_commerce_rows:
        com_cur_orders: dict[tuple[str, str], set[str]] = {}
        com_prev_orders: dict[tuple[str, str], set[str]] = {}
        for c_day, loc_pub, ext_pid, ord_pub, qty in unsynced_commerce_rows:
            if c_day < min(previous_from, recent_from):
                continue
            pair = (loc_pub, ext_pid)
            total = totals.setdefault(pair, [0] * 9)
            if c_day >= current_from:
                total[0] += qty
                com_cur_orders.setdefault(pair, set()).add(ord_pub)
            elif c_day >= previous_from:
                total[2] += qty
                com_prev_orders.setdefault(pair, set()).add(ord_pub)
            if c_day >= recent_from:
                total[4] += qty
                prev_day = first_recent_by_pair.get(pair)
                if prev_day is None or c_day < prev_day:
                    first_recent_by_pair[pair] = c_day
        for pair, ords in com_cur_orders.items():
            totals[pair][1] += len(ords)
        for pair, ords in com_prev_orders.items():
            totals[pair][3] += len(ords)

    sales: dict[tuple[str, str], SalesWindow] = {}
    for pair, total in totals.items():
        first_rec_day = first_recent_by_pair.get(pair)
        if first_rec_day is not None and total[4] > 0:
            span = (last - first_rec_day).days + 1
            days_used = min(RECENT_DAYS, max(7, span))
        else:
            days_used = RECENT_DAYS
        sales[pair] = SalesWindow(
            current_units=total[0],
            current_orders=total[1],
            previous_units=total[2],
            previous_orders=total[3],
            recent_units=total[4],
            recent_days_used=days_used,
        )
    margins: dict[tuple[str, str], StoreMargin] = {}
    for pair, total in totals.items():
        units, orders, revenue, booked_cost, uncosted_units = total[4], total[5], total[6], total[7], total[8]
        reference_cost = cost_by_product.get(pair[1])
        if units <= 0 or revenue <= 0 or (uncosted_units and reference_cost is None):
            continue
        cost = booked_cost + uncosted_units * (reference_cost or 0.0)
        if cost > 0:
            margins[pair] = StoreMargin(
                margin_pct=round((revenue - cost) / revenue * 100, 2),
                revenue=float(revenue),
                average_price=revenue / units,
                unit_cost=cost / units,
                orders=orders,
            )
    return sales, margins, last, first is not None and first <= previous_from


def load_store_sales(data: PolicyData) -> dict[tuple[str, str], int]:
    """Units sold in the last 30 days, per (location, product)."""
    sales, _, _, _ = _load_sales(
        data.sales_file,
        window=RECENT_DAYS,
        location_by_channel=data.location_by_channel,
        cost_by_product={},
        live_sales_rows=list(data.live_sales_rows) if data.live_sales_rows else None,
    )
    return {pair: window.recent_units for pair, window in sales.items()}


def load_recent_days(data: PolicyData, rows: list[PolicyRow], *, days: int) -> dict[tuple[str | None, str], list[int]]:
    """Units sold per day, oldest first, for the cards on screen (including live today PG overlay)."""
    if (data.sales_file is None and not data.live_sales_rows) or data.as_of_sales is None or not rows:
        return {}
    first = data.as_of_sales - timedelta(days=days - 1)
    con = duckdb.connect(":memory:")
    try:
        if data.sales_file is not None:
            columns = {
                str(c[0]) for c in con.execute("DESCRIBE SELECT * FROM read_parquet(?)", [data.sales_file]).fetchall()
            }
            location = "COALESCE(TRIM(CAST(location_id AS VARCHAR)), '')" if "location_id" in columns else "''"
            con.execute(
                f"""
                CREATE TEMP TABLE base_sales AS
                SELECT TRIM(CAST(order_id AS VARCHAR)) AS order_id,
                       {location} AS location_id,
                       COALESCE(TRIM(CAST(channel AS VARCHAR)), '') AS channel,
                       TRIM(CAST(product_id AS VARCHAR)) AS product_id,
                       CAST(order_date AS DATE) AS order_date,
                       CAST(quantity AS BIGINT) AS quantity
                FROM read_parquet(?)
                """,
                [data.sales_file],
            )
        else:
            con.execute(
                "CREATE TABLE base_sales (order_id VARCHAR, location_id VARCHAR, channel VARCHAR,"
                " product_id VARCHAR, order_date DATE, quantity BIGINT)"
            )
        if data.live_sales_rows:
            con.execute(
                "CREATE TABLE pg_live_sales (order_date DATE, order_id VARCHAR, product_id VARCHAR, product_name VARCHAR,"
                " category VARCHAR, quantity BIGINT, line_revenue BIGINT, channel VARCHAR, line_cogs BIGINT, location_id VARCHAR)"
            )
            insert_rows(con, "pg_live_sales", list(data.live_sales_rows))
            con.execute(
                """
                CREATE VIEW merged_sales AS
                SELECT location_id, channel, product_id, order_date, quantity FROM base_sales
                UNION ALL
                SELECT COALESCE(TRIM(p.location_id), ''), COALESCE(TRIM(p.channel), ''), TRIM(p.product_id), p.order_date, p.quantity
                FROM pg_live_sales p
                WHERE NOT EXISTS (SELECT 1 FROM base_sales b WHERE b.order_id = p.order_id)
                """
            )
        else:
            con.execute("CREATE VIEW merged_sales AS SELECT location_id, channel, product_id, order_date, quantity FROM base_sales")

        found = con.execute(
            """
            SELECT location_id, channel, product_id, order_date, CAST(SUM(quantity) AS BIGINT)
            FROM merged_sales
            WHERE order_date >= $first AND order_date <= $last AND list_contains($products, product_id)
            GROUP BY 1, 2, 3, 4
            """,
            {"first": first, "last": data.as_of_sales, "products": sorted({row.product_id for row in rows})},
        ).fetchall()
    finally:
        con.close()
    series: dict[tuple[str | None, str], list[int]] = {row.key: [0] * days for row in rows}
    for own_location, channel, product, day, units in found:
        bucket = series.get((own_location or data.location_by_channel.get(channel), product))
        idx = (day - first).days
        if bucket is not None and 0 <= idx < days:
            bucket[idx] += int(units or 0)
    return series


def suggested_price(unit_cost: float) -> int:
    """The lowest price, rounded up to 500 ₫, that keeps the target margin."""
    return math.ceil(unit_cost / (1 - TARGET_MARGIN_PCT / 100) / PRICE_STEP_VND) * PRICE_STEP_VND


def _load_near_expiry(
    session: Session, *, ns: str, location_ids: list[int], today: date
) -> dict[tuple[int, int], tuple[int, date]]:
    """{(location, product): (units that expire within 30 days and can still be sold, earliest date)}."""
    return {
        (int(loc), int(pid)): (int(units), earliest)
        for loc, pid, units, earliest in session.execute(
            select(
                InventoryLot.location_id,
                InventoryLot.product_id,
                func.sum(InventoryLot.remaining_quantity - InventoryLot.quarantined_quantity),
                func.min(InventoryLot.expiry_date),
            )
            .where(
                InventoryLot.source_namespace == ns,
                InventoryLot.location_id.in_(location_ids),
                InventoryLot.status == "ACTIVE",
                InventoryLot.remaining_quantity > InventoryLot.quarantined_quantity,
                InventoryLot.expiry_date >= today,
                InventoryLot.expiry_date <= today + timedelta(days=NEAR_EXPIRY_DAYS),
            )
            .group_by(InventoryLot.location_id, InventoryLot.product_id)
        )
    }


def _load_open_draft_units(session: Session, *, ns: str) -> dict[tuple[int, int], int]:
    """Units on draft transfers and unapproved purchase orders, per destination."""
    drafts: dict[tuple[int, int], int] = {}
    for loc, pid, units in session.execute(
        select(StockTransfer.destination_location_id, StockTransferLine.product_id, StockTransferLine.requested_qty)
        .join(StockTransferLine, StockTransferLine.transfer_id == StockTransfer.id)
        .where(StockTransfer.source_namespace == ns, StockTransfer.status == "DRAFT")
    ):
        drafts[(int(loc), int(pid))] = drafts.get((int(loc), int(pid)), 0) + int(units)
    for loc, pid, units in session.execute(
        select(PurchaseOrder.destination_location_id, PurchaseOrderLine.product_id, PurchaseOrderLine.ordered_base_qty)
        .join(PurchaseOrderLine, PurchaseOrderLine.purchase_order_id == PurchaseOrder.id)
        .where(PurchaseOrder.source_namespace == ns, PurchaseOrder.status.in_(("DRAFT", "SUBMITTED")))
    ):
        drafts[(int(loc), int(pid))] = drafts.get((int(loc), int(pid)), 0) + int(units)
    return drafts


def suggested_minimum_stock(line: ReplenishmentEvaluatedLine | None, *, daily_units: float, horizon_days: int) -> int:
    """Stock that covers one review period plus delivery at the 95% peak service level."""
    lead = int(line.lead_time_days) if line is not None and line.lead_time_days else 1
    days = horizon_days + lead
    spread = float(line.forecast_daily_uncertainty_sd or 0.0) if line is not None else 0.0
    return math.ceil(daily_units * days + float(SERVICE_LEVEL_Z_FACTORS["SL_95"]) * spread * math.sqrt(days))


def _build(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    ns: str,
    classification: str,
    scope: UserLocationScope,
    limited: bool,
    horizon_days: PolicyHorizonDays,
    service_level: ServiceLevelCode,
    cost_visible: bool,
    snapshot: Any,
) -> PolicyData:
    today = business_today_vn()
    imminent_days, surge_threshold = read_thresholds(session, source_namespace=ns)
    active = list(
        session.scalars(
            select(OrgLocation)
            .where(
                OrgLocation.source_namespace == ns,
                OrgLocation.status == "ACTIVE",
                OrgLocation.is_system_unknown.is_(False),
                OrgLocation.location_type.in_(("STORE", "WAREHOUSE")),
            )
            .order_by(OrgLocation.id)
        )
    )
    permitted = [loc for loc in active if not limited or loc.id in scope.allowed_location_ids]
    locations = {int(loc.id): loc for loc in permitted}
    # How much the central warehouse can still send is the one figure outside their store that a branch may read
    warehouses = [loc for loc in active if loc.location_type == "WAREHOUSE"]
    stock_ids = sorted(set(locations) | {int(loc.id) for loc in warehouses})

    replenish_horizon: ReplenishmentHorizonDays = 7 if int(horizon_days) == 1 else horizon_days  # type: ignore[assignment]
    evaluation = compute_replenishment_evaluation(
        session,
        settings=settings,
        current_user=current_user,
        payload=ReplenishmentPolicyRequest(
            review_horizon_days=replenish_horizon, target_service_level=service_level
        ),
        skip_lines_without_evidence=True,
        ensure_baseline=False,
    )
    lines = {(line.destination_location_id, line.external_product_id): line for line in evaluation.lines}
    location_by_channel = {
        channel: public_id
        for channel, public_id in session.execute(
            select(OrgChannelLocationMapping.legacy_channel, OrgLocation.public_id)
            .join(OrgLocation, OrgLocation.id == OrgChannelLocationMapping.location_id)
            .where(
                OrgChannelLocationMapping.source_namespace == ns,
                OrgChannelLocationMapping.mapping_status == "VERIFIED",
            )
        )
    }
    near_expiry = _load_near_expiry(session, ns=ns, location_ids=list(locations), today=today)
    drafts = _load_open_draft_units(session, ns=ns)
    blocked = lot_stock_map(session, source_namespace=ns, location_ids=stock_ids) if stock_ids else {}

    products = {
        int(p.id): p
        for p in session.execute(
            select(
                Product.id,
                Product.public_id,
                Product.external_product_id,
                Product.product_code,
                Product.product_name,
                Product.unit,
                Product.selling_price,
                Product.cost_price,
                Product.reorder_point,
                ProductCategory.name.label("category"),
            )
            .outerjoin(ProductCategory, ProductCategory.id == Product.category_id)
            .where(Product.source_namespace == ns, Product.status == "ACTIVE")
        )
    }
    balances = session.execute(
        select(
            StockBalance.location_id,
            StockBalance.product_id,
            StockBalance.on_hand_quantity,
            StockBalance.reserved_quantity,
            StockBalance.reorder_level,
            StockBalance.inbound_in_transit_quantity,
            StockBalance.pending_po_inbound_quantity,
            StockBalance.latest_verified_unit_cost,
            StockBalance.verified_costed_quantity,
            StockBalance.verified_cost_pool_amount,
        ).where(StockBalance.source_namespace == ns, StockBalance.location_id.in_(stock_ids))
    ).all()
    sales_file = _sales_file(snapshot)
    live_cutoff = compute_overlay_cutoff(today)
    live_sales_rows, _, _ = load_live_sales_overlay_rows(session, settings=settings, min_date=live_cutoff)
    unsynced_commerce_rows = _load_unsynced_commerce_demand(
        session, ns=ns, min_date=today - timedelta(days=RECENT_DAYS)
    )
    sales, margins, as_of, has_previous = _load_sales(
        sales_file,
        window=int(horizon_days),
        location_by_channel=location_by_channel,
        cost_by_product={
            p.external_product_id: float(p.cost_price) for p in products.values() if p.cost_price is not None
        },
        live_sales_rows=live_sales_rows,
        unsynced_commerce_rows=unsynced_commerce_rows,
    )
    # Chain-wide average daily units per selling store for Tier-3 benchmark velocity on new store-product pairs
    chain_rates_acc: dict[str, list[float]] = {}
    for (_, ext_pid), win in sales.items():
        if win.recent_units > 0:
            chain_rates_acc.setdefault(ext_pid, []).append(win.recent_units / max(7, win.recent_days_used))
    chain_avg_daily_by_product: dict[str, float] = {
        ext_pid: round(sum(vals) / len(vals), 3) for ext_pid, vals in chain_rates_acc.items() if vals
    }

    warehouse_ids = {int(loc.id) for loc in warehouses}
    central: dict[int, int] = {}
    verified_cost_by_pid: dict[int, float] = {}
    for bal in balances:
        pid = int(bal.product_id)
        if int(bal.location_id) in warehouse_ids:
            central[pid] = central.get(pid, 0) + sellable_units(bal, blocked)
        if pid not in verified_cost_by_pid:
            if bal.latest_verified_unit_cost is not None and float(bal.latest_verified_unit_cost) > 0:
                verified_cost_by_pid[pid] = float(bal.latest_verified_unit_cost)
            elif int(bal.verified_costed_quantity or 0) > 0 and float(bal.verified_cost_pool_amount or 0) > 0:
                verified_cost_by_pid[pid] = float(bal.verified_cost_pool_amount) / int(bal.verified_costed_quantity)

    # Draft transfers already leaving any location (reserved from free transfer pool)
    draft_outbound_by_loc_pid: dict[tuple[int, int], int] = {}
    draft_outbound_from_central: dict[int, int] = {}
    for src_id, pid, units in session.execute(
        select(
            StockTransfer.source_location_id,
            StockTransferLine.product_id,
            func.coalesce(func.sum(StockTransferLine.requested_qty), 0),
        )
        .join(StockTransferLine, StockTransferLine.transfer_id == StockTransfer.id)
        .where(
            StockTransfer.source_namespace == ns,
            StockTransfer.status == "DRAFT",
        )
        .group_by(StockTransfer.source_location_id, StockTransferLine.product_id)
    ):
        key_pair = (int(src_id), int(pid))
        qty_val = int(units or 0)
        draft_outbound_by_loc_pid[key_pair] = qty_val
        if int(src_id) in warehouse_ids:
            draft_outbound_from_central[int(pid)] = draft_outbound_from_central.get(int(pid), 0) + qty_val

    # Tier-2 Peer Store Surplus Pool: stores with >= 45 days of cover and surplus above safe floor
    peer_surplus_pool: dict[int, dict[int, int]] = {}
    peer_loc_meta: dict[int, OrgLocation] = {}
    for bal in balances:
        loc_id = int(bal.location_id)
        if loc_id in warehouse_ids or loc_id not in locations:
            continue
        loc_obj = locations[loc_id]
        if loc_obj.location_type != "STORE":
            continue
        prod = products.get(int(bal.product_id))
        if prod is None:
            continue
        peer_loc_meta[loc_id] = loc_obj
        avail = sellable_units(bal, blocked)
        if avail <= 0:
            continue
        store_pair = (loc_obj.public_id, prod.external_product_id)
        s_win = sales.get(store_pair, SalesWindow())
        eval_line = lines.get(store_pair)
        rate = (
            float(eval_line.forecast_daily_demand_rate)
            if (eval_line is not None and eval_line.forecast_daily_demand_rate)
            else (s_win.recent_units / max(7, s_win.recent_days_used) if s_win.recent_units > 0 else 0.0)
        )
        min_stock = max(int(bal.reorder_level or 0), int(prod.reorder_point or 0))
        draft_out = draft_outbound_by_loc_pid.get((loc_id, int(bal.product_id)), 0)
        if rate > 0:
            cover_days = avail / rate
            if cover_days < 45.0:
                continue
            safe_floor = max(min_stock * 2, math.ceil(rate * 21.0))
        else:
            if avail < max(min_stock * 3, 20):
                continue
            safe_floor = max(min_stock * 2, 10)
        surplus = max(0, avail - draft_out - safe_floor)
        if surplus > 0:
            peer_surplus_pool.setdefault(int(bal.product_id), {})[loc_id] = surplus

    online_waiting_map = _load_online_waiting_signals(session, ns=ns, location_ids=list(locations))

    # Best active SupplierProductTerm per product + fallback active supplier
    best_term_by_pid: dict[int, tuple[SupplierProductTerm, Supplier]] = {}
    for term_row, sup_row in session.execute(
        select(SupplierProductTerm, Supplier)
        .join(Supplier, Supplier.id == SupplierProductTerm.supplier_id)
        .where(
            SupplierProductTerm.source_namespace == ns,
            SupplierProductTerm.is_active.is_(True),
            Supplier.status == "ACTIVE",
        )
        .order_by(
            SupplierProductTerm.is_preferred.desc(),
            (SupplierProductTerm.contract_unit_price / SupplierProductTerm.unit_conversion_factor).asc(),
            SupplierProductTerm.lead_time_days.asc(),
            SupplierProductTerm.id.asc(),
        )
    ):
        best_term_by_pid.setdefault(int(term_row.product_id), (term_row, sup_row))
    fallback_supplier = session.scalar(
        select(Supplier)
        .where(Supplier.source_namespace == ns, Supplier.status == "ACTIVE")
        .order_by(Supplier.id.asc())
        .limit(1)
    )

    rows: list[PolicyRow] = []
    for bal in balances:
        prod = products.get(int(bal.product_id))
        if prod is None or int(bal.location_id) not in locations:
            continue
        pair = (int(bal.location_id), int(bal.product_id))
        store_pair = (locations[pair[0]].public_id, prod.external_product_id)
        margin = margins.get(store_pair) if cost_visible else None
        row = _classify(
            loc=locations[pair[0]],
            prod=prod,
            sellable=sellable_units(bal, blocked),
            on_hand=int(bal.on_hand_quantity),
            inbound=int(bal.inbound_in_transit_quantity) + int(bal.pending_po_inbound_quantity),
            open_drafts=drafts.get(pair, 0),
            minimum=max(int(bal.reorder_level or 0), int(prod.reorder_point or 0)),
            line=lines.get(store_pair),
            sales=sales.get(store_pair, SalesWindow()),
            has_previous=has_previous,
            expiring=near_expiry.get(pair),
            margin=margin,
            today=today,
            horizon_days=int(horizon_days),
            imminent_days=imminent_days,
            surge_threshold=surge_threshold,
            chain_avg_daily=chain_avg_daily_by_product.get(prod.external_product_id),
        )
        found = [row] if row is not None else []
        if margin is not None and is_thin(margin):
            found.append(
                _price_row(
                    loc=locations[pair[0]],
                    prod=prod,
                    sellable=sellable_units(bal, blocked),
                    margin=margin,
                    sales=sales.get(store_pair, SalesWindow()),
                )
            )
        for item in found:
            item.product_pk = int(bal.product_id)
            item.is_warehouse = pair[0] in warehouse_ids
            item.online_waiting_customers = online_waiting_map.get(pair, 0)
            if item.kind == "CLEAR_STOCK" and cost_visible:
                item.discount_pct = clearance_discount(
                    list_price=prod.selling_price, unit_cost=prod.cost_price, near_expiry=item.near_expiry_units > 0
                )
            if pair[0] not in warehouse_ids and warehouses:
                item.central_units = central.get(pair[1], 0)
            rows.append(item)

    rows.sort(key=PolicyRow.sort_key)

    # 3-Tier Capital-Optimal Fulfillment Waterfall + VND Impact computation
    primary_warehouse = warehouses[0] if warehouses else None
    _apply_fulfillment_waterfall(
        rows=rows,
        products=products,
        central_sellable=central,
        draft_outbound_from_central=draft_outbound_from_central,
        primary_warehouse=primary_warehouse,
        central_name=" + ".join(loc.location_name for loc in warehouses) or None,
        peer_surplus_pool=peer_surplus_pool,
        peer_loc_meta=peer_loc_meta,
        best_term_by_pid=best_term_by_pid,
        fallback_supplier=fallback_supplier,
        verified_cost_by_pid=verified_cost_by_pid,
        horizon_days=int(horizon_days),
        cost_visible=cost_visible,
    )

    plain_overstock: dict[str | None, int] = {}
    for row in rows:
        if row.kind == "CLEAR_STOCK" and not row.near_expiry_units:
            plain_overstock[row.location_id] = plain_overstock.get(row.location_id, 0) + 1
            row.is_minor = plain_overstock[row.location_id] > OVERSTOCK_DECISIONS_PER_STORE
    return PolicyData(
        source_namespace=ns,
        data_classification=classification,
        rows=rows,
        all_rows=rows,
        as_of_sales=as_of,
        horizon_days=int(horizon_days),
        service_level=service_level,
        surge_pct=surge_threshold,
        imminent_days=imminent_days,
        cost_visible=cost_visible,
        locations=[
            OrgPlace(loc.public_id, loc.location_code, loc.location_name, loc.location_type == "STORE")
            for loc in permitted
        ],
        central_name=" + ".join(loc.location_name for loc in warehouses) or None,
        central_location_id=primary_warehouse.public_id if primary_warehouse is not None else None,
        sales_file=sales_file,
        location_by_channel=location_by_channel,
        notice_vi=NO_SALES_NOTE_VI if as_of is None else None,
        live_sales_rows=tuple(live_sales_rows),
    )


def _round_buy_base_qty(raw_base_qty: int, term: SupplierProductTerm | None) -> int:
    """Apply supplier MOQ and order multiple in base units when a term is configured."""
    if raw_base_qty <= 0:
        return 0
    if term is None:
        return raw_base_qty
    conv = max(1, int(term.unit_conversion_factor or 1))
    moq_p = max(1, int(term.moq_purchase_units or 1))
    mult_p = max(1, int(term.order_multiple_purchase_units or 1))
    purchase_qty = math.ceil(raw_base_qty / conv)
    if purchase_qty < moq_p:
        purchase_qty = moq_p
    if mult_p > 1 and purchase_qty % mult_p != 0:
        purchase_qty = ((purchase_qty + mult_p - 1) // mult_p) * mult_p
    return purchase_qty * conv


def _apply_fulfillment_waterfall(
    *,
    rows: list[PolicyRow],
    products: dict[int, Any],
    central_sellable: dict[int, int],
    draft_outbound_from_central: dict[int, int],
    primary_warehouse: OrgLocation | None,
    central_name: str | None,
    peer_surplus_pool: dict[int, dict[int, int]],
    peer_loc_meta: dict[int, OrgLocation],
    best_term_by_pid: dict[int, tuple[SupplierProductTerm, Supplier]],
    fallback_supplier: Supplier | None,
    verified_cost_by_pid: dict[int, float],
    horizon_days: int,
    cost_visible: bool,
) -> None:
    """3-Tier Capital-Optimal Waterfall (Central -> Surplus Peer Store -> Supplier) + VND Impact for every row."""
    central_free_pool: dict[int, int] = {
        pid: max(0, qty - draft_outbound_from_central.get(pid, 0))
        for pid, qty in central_sellable.items()
    }
    peer_pool: dict[int, dict[int, int]] = {
        pid: dict(loc_map) for pid, loc_map in peer_surplus_pool.items()
    }
    central_pub_id = primary_warehouse.public_id if primary_warehouse is not None else None
    central_label = central_name or (primary_warehouse.location_name if primary_warehouse else "Kho tổng")

    for row in rows:
        prod = products.get(row.product_pk)
        term_pair = best_term_by_pid.get(row.product_pk)
        term = term_pair[0] if term_pair is not None else None
        sup = term_pair[1] if term_pair is not None else fallback_supplier

        # Resolve unit cost strictly when cost_visible is True
        unit_cost_int: int | None = None
        if cost_visible:
            if term is not None and term.contract_unit_price is not None and float(term.contract_unit_price) > 0:
                conv = max(1, int(term.unit_conversion_factor or 1))
                unit_cost_int = round(float(term.contract_unit_price) / conv)
            elif prod is not None and prod.cost_price is not None and float(prod.cost_price) > 0:
                unit_cost_int = round(float(prod.cost_price))
            elif verified_cost_by_pid.get(row.product_pk):
                unit_cost_int = round(verified_cost_by_pid[row.product_pk])
        row.unit_cost_vnd = unit_cost_int if cost_visible else None

        selling_price_int = (
            round(float(prod.selling_price))
            if (prod is not None and prod.selling_price is not None and float(prod.selling_price) > 0)
            else (round(float(row.list_price)) if row.list_price else None)
        )

        # Populate VND Impact for non-RESTOCK kinds right away
        if row.kind == "CLEAR_STOCK":
            qty_at_risk = int(row.near_expiry_units or row.excess_units or 0)
            disc = int(row.discount_pct or 15)
            salvage_vnd = round(qty_at_risk * (selling_price_int or 0) * max(0.2, 1 - disc / 100.0))
            if salvage_vnd > 0:
                row.financial_impact_vnd = salvage_vnd
                tail = " trước khi hết hạn" if row.near_expiry_units > 0 else " từ hàng tồn cao"
                row.financial_impact_label_vi = f"Thu hồi ~{_fmt_vi_money(salvage_vnd)} tiền hàng{tail}"
            continue

        if row.kind == "REVIEW_PRICE":
            if cost_visible and row.suggested_price and (row.average_price or row.list_price):
                cur_price = float(row.average_price or row.list_price or 0)
                gap = max(0.0, float(row.suggested_price) - cur_price)
                loss_vnd = round(gap * max(int(row.sales.recent_units or 0), 1))
                if loss_vnd > 0:
                    row.financial_impact_vnd = loss_vnd
                    row.financial_impact_label_vi = (
                        f"Ngăn thất thoát ~{_fmt_vi_money(loss_vnd)} lãi gộp / {RECENT_DAYS} ngày"
                    )
            continue

        if row.kind == "RAISE_MIN_STOCK":
            est_units = max(float(row.sales.current_units or 0), float(row.daily_units or 0) * horizon_days)
            rev_vnd = round(est_units * (selling_price_int or 0))
            if rev_vnd > 0:
                row.financial_impact_vnd = rev_vnd
                row.financial_impact_label_vi = f"Bảo vệ ~{_fmt_vi_money(rev_vnd)} doanh thu ({horizon_days} ngày)"
            continue

        if row.kind != "RESTOCK":
            continue

        lead_days = int(term.lead_time_days) if term is not None else 2
        rate = float(row.daily_units or max(round(row.minimum_stock / 7.0, 1), 1.0))

        # Target stock & required shortage units
        if (
            row.line is not None
            and row.line.eligibility_status in ACTIONABLE
            and row.line.target_stock_level_units is not None
        ):
            target_stock = max(row.minimum_stock, int(row.line.target_stock_level_units))
            required = max(
                0,
                int(
                    row.line.raw_shortage_base_qty
                    if row.line.raw_shortage_base_qty is not None
                    else target_stock - (row.sellable + row.inbound + row.open_drafts)
                ),
            )
        else:
            safety_buffer = max(1, math.ceil(0.5 * rate * math.sqrt(max(1, horizon_days + lead_days))))
            target_stock = max(
                row.minimum_stock,
                math.ceil(rate * (horizon_days + lead_days) + safety_buffer),
            )
            required = max(0, target_stock - (row.sellable + row.inbound + row.open_drafts))
            if row.reference_units and row.reference_units > required:
                required = int(row.reference_units)

        row.target_stock_units = target_stock
        row.required_units = required

        expected_margin: float | None = None
        if cost_visible and unit_cost_int and selling_price_int and selling_price_int > 0:
            expected_margin = round((selling_price_int - unit_cost_int) / selling_price_int * 100.0, 1)

        sup_id = sup.public_id if sup is not None else None
        sup_name = sup.supplier_name if sup is not None else "Nhà cung cấp"
        unit = row.unit
        place = row.location_name

        # Tier 1: Central Warehouse (0 VND)
        avail_central = (
            central_free_pool.get(row.product_pk, 0)
            if (not row.is_warehouse and primary_warehouse is not None)
            else 0
        )
        central_transfer_qty = min(required, avail_central) if (not row.is_warehouse and avail_central > 0) else 0
        central_after = max(0, avail_central - central_transfer_qty)
        if central_transfer_qty > 0:
            central_free_pool[row.product_pk] = central_after

        # Tier 2: Surplus Peer Store (0 VND) when central doesn't fully cover shortage
        rem_after_central = max(0, required - central_transfer_qty)
        peer_transfer_qty = 0
        peer_pub_id: str | None = None
        peer_name: str | None = None
        peer_before = 0
        peer_after = 0
        if not row.is_warehouse and rem_after_central > 0:
            candidates = [
                (loc_db_id, avail_surplus)
                for loc_db_id, avail_surplus in peer_pool.get(row.product_pk, {}).items()
                if avail_surplus > 0
                and loc_db_id in peer_loc_meta
                and peer_loc_meta[loc_db_id].public_id != row.location_id
            ]
            if candidates:
                best_peer_id, peer_before = max(candidates, key=lambda item: (item[1], -item[0]))
                best_peer = peer_loc_meta[best_peer_id]
                peer_pub_id = best_peer.public_id
                peer_name = best_peer.location_name
                peer_transfer_qty = min(rem_after_central, peer_before)
                peer_after = max(0, peer_before - peer_transfer_qty)
                peer_pool[row.product_pk][best_peer_id] = peer_after

        total_transfer_qty = central_transfer_qty + peer_transfer_qty
        rem_for_buy = max(0, required - total_transfer_qty)

        # Tier 3: Buy remaining shortage from preferred Supplier
        mode: FulfillmentMode
        if not row.is_warehouse and rem_for_buy == 0 and central_transfer_qty > 0 and peer_transfer_qty == 0:
            mode = "TRANSFER_FROM_CENTRAL"
            buy_qty = 0
        elif not row.is_warehouse and rem_for_buy == 0 and peer_transfer_qty > 0 and central_transfer_qty == 0:
            mode = "TRANSFER_FROM_PEER_STORE"
            buy_qty = 0
        elif not row.is_warehouse and rem_for_buy == 0 and central_transfer_qty > 0 and peer_transfer_qty > 0:
            mode = "TRANSFER_FROM_CENTRAL"
            buy_qty = 0
        elif not row.is_warehouse and total_transfer_qty > 0 and rem_for_buy > 0:
            mode = "HYBRID_TRANSFER_AND_BUY"
            buy_qty = _round_buy_base_qty(rem_for_buy, term)
        else:
            mode = "BUY_FROM_SUPPLIER"
            if (
                row.line is not None
                and row.line.eligibility_status in ACTIONABLE
                and int(row.line.system_suggested_buy_base_qty or 0) > 0
                and total_transfer_qty == 0
            ):
                buy_qty = int(row.line.system_suggested_buy_base_qty)
            else:
                buy_qty = _round_buy_base_qty(rem_for_buy, term) if rem_for_buy > 0 else 0

        branch_after = row.sellable + total_transfer_qty + buy_qty
        cover_after = round(branch_after / rate, 1) if rate > 0 else None
        est_buy_cost = (
            (buy_qty * unit_cost_int)
            if (cost_visible and unit_cost_int and buy_qty > 0)
            else (0 if cost_visible else None)
        )
        est_savings = (
            (total_transfer_qty * unit_cost_int)
            if (cost_visible and unit_cost_int and total_transfer_qty > 0)
            else (0 if cost_visible else None)
        )

        # Canonical primary transfer source for 1-click jump to /inventory?tab=transfers
        transfer_source_id: str | None = None
        transfer_source_name: str | None = None
        if central_transfer_qty > 0 and central_pub_id:
            transfer_source_id = central_pub_id
            transfer_source_name = central_label
        elif peer_transfer_qty > 0 and peer_pub_id:
            transfer_source_id = peer_pub_id
            transfer_source_name = peer_name

        # Build concise, accurate Vietnamese waterfall summary
        if mode == "TRANSFER_FROM_CENTRAL":
            if total_transfer_qty > 0:
                savings_part = (
                    f" · Chi mua mới 0 ₫, tiết kiệm {_fmt_vi_money(est_savings)}"
                    if (cost_visible and est_savings and est_savings > 0)
                    else (" · Chi mua mới 0 ₫" if cost_visible else "")
                )
                peer_part = (
                    f" + {_fmt_vi_num(peer_transfer_qty, 0)} {unit} từ {peer_name} (đang dư)"
                    if peer_transfer_qty > 0 and peer_name
                    else ""
                )
                summary_vi = (
                    f"{central_label} còn {_fmt_vi_num(avail_central, 0)} {unit} → "
                    f"Điều chuyển {_fmt_vi_num(central_transfer_qty, 0)} {unit} từ {central_label}{peer_part} sang {place} "
                    f"({place} lên {_fmt_vi_num(branch_after, 0)} {unit}{savings_part})."
                )
            else:
                summary_vi = (
                    f"{central_label} còn {_fmt_vi_num(avail_central, 0)} {unit} sẵn sàng điều chuyển khi cần "
                    f"(hiện đã có phiếu bù hàng cho {place})."
                )
        elif mode == "TRANSFER_FROM_PEER_STORE":
            savings_part = (
                f" · Chi mua mới 0 ₫, tiết kiệm {_fmt_vi_money(est_savings)}"
                if (cost_visible and est_savings and est_savings > 0)
                else (" · Chi mua mới 0 ₫" if cost_visible else "")
            )
            summary_vi = (
                f"{central_label} đã hết (0 {unit}), nhưng {peer_name} đang dư {_fmt_vi_num(peer_before, 0)} {unit} → "
                f"Luân chuyển chéo {_fmt_vi_num(peer_transfer_qty, 0)} {unit} từ {peer_name} sang {place}"
                f"{savings_part}."
            )
        elif mode == "HYBRID_TRANSFER_AND_BUY":
            buy_cost_tag = f" (−{_fmt_vi_money(est_buy_cost)})" if (cost_visible and est_buy_cost) else ""
            zero_tag = " (0 ₫)" if cost_visible else ""
            steps_parts: list[str] = []
            if central_transfer_qty > 0:
                steps_parts.append(
                    f"Điều chuyển {_fmt_vi_num(central_transfer_qty, 0)} {unit} từ {central_label}{zero_tag}"
                )
            if peer_transfer_qty > 0 and peer_name:
                steps_parts.append(
                    f"Luân chuyển {_fmt_vi_num(peer_transfer_qty, 0)} {unit} từ {peer_name}{zero_tag}"
                )
            steps_parts.append(f"Nhập mua thêm {_fmt_vi_num(buy_qty, 0)} {unit} từ {sup_name}{buy_cost_tag}")
            summary_vi = " · ".join(f"{idx}) {txt}" for idx, txt in enumerate(steps_parts, start=1)) + "."
        else:
            lead_phrase = (
                f"{place} cần nhập dự trữ"
                if row.is_warehouse
                else f"{central_label} đã hết (0 {unit}) & không còn cơ sở dư"
            )
            if cost_visible and unit_cost_int and est_buy_cost is not None and buy_qty > 0:
                gross_profit_lot = (
                    (selling_price_int - unit_cost_int) * buy_qty
                    if (selling_price_int and selling_price_int > unit_cost_int)
                    else None
                )
                margin_tail = (
                    f" (Lãi gộp lô dự kiến +{_fmt_vi_money(gross_profit_lot)}, biên {_fmt_vi_num(expected_margin)}%)"
                    if (gross_profit_lot and expected_margin is not None)
                    else ""
                )
                summary_vi = (
                    f"{lead_phrase} → Cần nhập mới {_fmt_vi_num(buy_qty, 0)} {unit} từ {sup_name} · "
                    f"Đơn giá nhập {_fmt_vi_money(unit_cost_int)} · Tổng chi {_fmt_vi_money(est_buy_cost)}{margin_tail}."
                )
            elif buy_qty > 0:
                summary_vi = f"{lead_phrase} → Cần nhập mới {_fmt_vi_num(buy_qty, 0)} {unit} từ {sup_name}."
            else:
                summary_vi = f"Đã có đơn nhập hàng đang mở cho {place}."

        # Protected revenue VND Impact for RESTOCK
        protected_units = max(float(required), rate * horizon_days)
        protected_rev_vnd = round(protected_units * (selling_price_int or 0))
        if protected_rev_vnd > 0:
            row.financial_impact_vnd = protected_rev_vnd
            row.financial_impact_label_vi = (
                f"Bảo vệ ~{_fmt_vi_money(protected_rev_vnd)} doanh thu ({horizon_days} ngày)"
            )
        if cost_visible and est_savings is not None and est_savings > 0:
            row.capital_saved_vnd = est_savings

        row.fulfillment_plan = PolicyFulfillmentPlan(
            mode=mode,
            required_units=required,
            target_stock_units=target_stock,
            transfer_qty=total_transfer_qty,
            central_transfer_qty=central_transfer_qty,
            peer_transfer_qty=peer_transfer_qty,
            buy_qty=buy_qty,
            central_location_id=central_pub_id if not row.is_warehouse else None,
            central_location_name=central_label if (not row.is_warehouse and primary_warehouse is not None) else None,
            central_available_before=avail_central,
            central_remaining_after=central_after,
            peer_location_id=peer_pub_id,
            peer_location_name=peer_name,
            peer_surplus_before=peer_before,
            peer_remaining_after=peer_after,
            transfer_source_id=transfer_source_id,
            transfer_source_name=transfer_source_name,
            branch_stock_after=branch_after,
            branch_cover_days_after=cover_after,
            supplier_id=sup_id,
            supplier_name=sup_name if sup is not None else None,
            unit_cost_vnd=unit_cost_int if cost_visible else None,
            estimated_buy_cost_vnd=est_buy_cost if cost_visible else None,
            estimated_savings_vnd=est_savings if cost_visible else None,
            expected_gross_margin_pct=expected_margin if cost_visible else None,
            summary_vi=summary_vi,
        )


def clearance_discount(*, list_price: Any, unit_cost: Any, near_expiry: bool) -> int | None:
    """A discount in steps of 5% that never sells below cost: all of the margin for ageing goods, half for slow ones."""
    if not list_price or unit_cost is None or unit_cost <= 0:
        return None
    room = (1 - float(unit_cost) / float(list_price)) * 100
    step = int((room if near_expiry else room / 2) // 5) * 5
    return min(step, 50) if step >= 5 else None


def is_thin(margin: StoreMargin) -> bool:
    if margin.margin_pct < 0:
        return True
    return margin.margin_pct < TARGET_MARGIN_PCT and margin.orders >= THIN_MARGIN_MIN_ORDERS


def _price_row(
    *, loc: OrgLocation, prod: Any, sellable: int, margin: StoreMargin, sales: SalesWindow
) -> PolicyRow:
    daily = sales.recent_units / max(7, sales.recent_days_used)
    return PolicyRow(
        kind="REVIEW_PRICE",
        groups=["THIN_MARGIN"],
        severity="CRITICAL" if margin.margin_pct < 0 else "INFO",
        product_id=prod.external_product_id,
        product_public_id=prod.public_id,
        product_code=prod.product_code,
        product_name=prod.product_name,
        category=prod.category or "Chưa phân loại",
        unit=prod.unit or "đơn vị",
        location_id=loc.public_id,
        location_name=loc.location_name,
        sellable=sellable,
        daily_units=round(daily, 3) or None,
        daily_basis="RECENT_SALES" if daily else None,
        days_of_cover=round(sellable / daily, 1) if daily else None,
        sales=sales,
        margin_pct=margin.margin_pct,
        average_price=margin.average_price,
        list_price=float(prod.selling_price) if prod.selling_price is not None else None,
        suggested_price=suggested_price(margin.unit_cost),
        impact=margin.revenue,
    )


def _classify(
    *,
    loc: OrgLocation,
    prod: Any,
    sellable: int,
    on_hand: int,
    inbound: int,
    open_drafts: int,
    minimum: int,
    line: ReplenishmentEvaluatedLine | None,
    sales: SalesWindow,
    has_previous: bool,
    expiring: tuple[int, date] | None,
    margin: StoreMargin | None,
    today: date,
    horizon_days: int,
    imminent_days: float,
    surge_threshold: float,
    chain_avg_daily: float | None = None,
) -> PolicyRow | None:
    """The row for one balance, or None when nothing needs a decision."""
    rate: float | None = None
    basis: DemandBasis | None = None
    benchmark_source: str | None = None
    if line is not None and line.forecast_daily_demand_rate:
        rate, basis = float(line.forecast_daily_demand_rate), "FORECAST"
    elif sales.recent_units > 0:
        rate, basis = sales.recent_units / max(7, sales.recent_days_used), "RECENT_SALES"
    cover = round(sellable / rate, 1) if rate else None

    # 1. Running out
    reference: int | None = line.reference_shortfall_units if line is not None else None
    actionable = line is not None and line.eligibility_status in ACTIONABLE
    if not actionable and reference is None and basis == "RECENT_SALES" and rate:
        missing = math.ceil(rate * (horizon_days + 1)) - (sellable + inbound + open_drafts)
        reference = missing if missing > 0 else None
    if not actionable and reference is None and minimum > (sellable + inbound + open_drafts):
        reference = minimum - (sellable + inbound + open_drafts)
    covered_by_documents = (
        not actionable and reference is None and cover is not None and cover <= imminent_days and inbound + open_drafts > 0
    )
    is_stockout = actionable or bool(reference) or covered_by_documents

    # Tier-3 Multi-Tier Velocity Fallback (strictly for restock candidates so slow-moving overstock keeps 0 sales)
    if is_stockout and (rate is None or rate <= 0):
        if chain_avg_daily is not None and chain_avg_daily > 0:
            rate = round(chain_avg_daily, 3)
            basis = "BENCHMARK"
            benchmark_source = "CHAIN_AVG"
        else:
            rate = max(round(minimum / 7.0, 1), 1.0)
            basis = "BENCHMARK"
            benchmark_source = "REORDER_CYCLE"
        cover = round(sellable / rate, 1)

    is_imminent = is_stockout and (sellable == 0 or (cover is not None and cover <= imminent_days))

    # 2. Selling faster than the period before
    growth: float | None = None
    is_surge = False
    surge_min_units = 2 if horizon_days == 1 else SURGE_MIN_UNITS
    surge_min_orders = 1 if horizon_days == 1 else SURGE_MIN_ORDERS
    if has_previous and sales.current_units >= surge_min_units and sales.current_orders >= surge_min_orders:
        if sales.previous_units > 0:
            growth = round((sales.current_units / sales.previous_units - 1) * 100, 1)
            is_surge = growth >= surge_threshold
        else:
            is_surge = True
        # Months of stock left even at the faster pace: worth nobody's attention
        if is_surge and sellable * horizon_days >= sales.current_units * OVERSTOCK_COVER_DAYS:
            is_surge = False

    # 3. Ageing or too much
    near_units, earliest = expiring or (0, None)
    near_units = min(near_units, sellable) if near_units else 0
    heavy = near_units > 0 and (
        (earliest is not None and (earliest - today).days <= URGENT_EXPIRY_DAYS)
        or near_units >= HEAVY_NEAR_EXPIRY_SHARE * max(1, on_hand)
    )
    excess = 0
    if loc.location_type == "STORE" and not is_stockout and sellable > 0:
        if rate and cover is not None and cover >= OVERSTOCK_COVER_DAYS and sellable > minimum * OVERSTOCK_FLOOR_MULTIPLE:
            excess = max(0, sellable - math.ceil(rate * OVERSTOCK_COVER_DAYS))
        elif not rate and minimum > 0 and sellable >= minimum * OVERSTOCK_FLOOR_MULTIPLE:
            excess = sellable - minimum
    is_ageing = near_units > 0 or (excess > 0 and not is_surge)

    if not (is_stockout or is_surge or is_ageing):
        return None

    groups: list[PolicyGroup] = []
    if is_stockout:
        groups.append("STOCKOUT")
    if is_surge:
        groups.append("SURGE")
    if is_ageing:
        groups.append("OVERSTOCK_EXPIRY")
    kind: PolicyKind
    severity: PolicySeverity
    suggested_minimum: int | None = None
    if is_stockout:
        kind, severity = "RESTOCK", "CRITICAL" if is_imminent else "WARNING"
    elif heavy:
        kind = "CLEAR_STOCK"
        severity = "CRITICAL" if earliest is not None and (earliest - today).days <= URGENT_EXPIRY_DAYS else "WARNING"
    elif is_surge:
        kind, severity = "RAISE_MIN_STOCK", "WARNING"
        pace = max(rate or 0.0, sales.current_units / horizon_days)
        suggested_minimum = suggested_minimum_stock(line, daily_units=pace, horizon_days=horizon_days)
    else:
        kind, severity = "CLEAR_STOCK", "WARNING" if near_units else "INFO"

    price = float(prod.selling_price or 0)
    units_at_stake = {
        "RESTOCK": (rate or 0.0) * horizon_days or float(reference or 0),
        "RAISE_MIN_STOCK": float(sales.current_units),
    }.get(kind, float(near_units or excess))
    return PolicyRow(
        kind=kind,
        groups=groups,
        severity=severity,
        product_id=prod.external_product_id,
        product_public_id=prod.public_id,
        product_code=prod.product_code,
        product_name=prod.product_name,
        category=prod.category or "Chưa phân loại",
        unit=prod.unit or "đơn vị",
        location_id=loc.public_id,
        location_name=loc.location_name,
        list_price=price or None,
        sellable=sellable,
        inbound=inbound,
        open_drafts=open_drafts,
        minimum_stock=minimum,
        daily_units=round(rate, 3) if rate else None,
        daily_basis=basis,
        demand_in_horizon=(
            round(rate * horizon_days, 1)
            if horizon_days == 1 and rate is not None
            else (
                line.forecast_window_units
                if line is not None and basis == "FORECAST"
                else (round(rate * horizon_days, 1) if rate else None)
            )
        ),
        days_of_cover=cover,
        near_expiry_units=near_units,
        earliest_expiry=earliest if near_units else None,
        sales=sales,
        surge_pct=growth if is_surge else None,
        growth_pct=growth,
        margin_pct=margin.margin_pct if margin else None,
        line=line,
        reference_units=reference,
        suggested_minimum=suggested_minimum,
        excess_units=excess,
        is_near_expiry_heavy=heavy,
        impact=units_at_stake * price,
        daily_benchmark_source=benchmark_source,
    )


def open_plan_lines(
    session: Session, *, ns: str, pairs: set[tuple[str | None, str]]
) -> dict[tuple[str | None, str], list[ReplenishmentPlan]]:
    """Plans waiting for approval, per (location, product) of the cards on screen."""
    if not pairs:
        return {}
    found: dict[tuple[str | None, str], list[ReplenishmentPlan]] = {}
    for plan, loc_pub, external_id in session.execute(
        select(ReplenishmentPlan, OrgLocation.public_id, ReplenishmentPlanLine.external_product_id_snapshot)
        .join(ReplenishmentPlanLine, ReplenishmentPlanLine.plan_id == ReplenishmentPlan.id)
        .join(OrgLocation, OrgLocation.id == ReplenishmentPlanLine.destination_location_id)
        .where(
            ReplenishmentPlan.source_namespace == ns,
            ReplenishmentPlan.status == "PENDING_APPROVAL",
            ReplenishmentPlanLine.external_product_id_snapshot.in_({p for _, p in pairs}),
            ReplenishmentPlanLine.eligibility_status.in_(ACTIONABLE),
        )
    ):
        if (loc_pub, external_id) in pairs:
            found.setdefault((loc_pub, external_id), []).append(plan)
    return found
