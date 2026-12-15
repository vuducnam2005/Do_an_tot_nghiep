"""Business Advisor core engine: full-scope sales/trend, stock/expiry, profitability, rules, export, and handoff."""

from __future__ import annotations

from collections import OrderedDict, defaultdict
import csv
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import io
import math
import threading
import time
from typing import Any, Literal

import duckdb
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    AnalyticsValidationError,
    LocationAccessDeniedError,
    RolePermissionDeniedError,
    StockNotFoundError,
)
from app.db.session import session_scope
from app.ml.repository import ForecastRepository
from app.modules.advisor.rules import (
    ACTION_LABELS_VI,
    SALES_TIER_LABELS_VI,
    AdvisorRuleInput,
    evaluate_item_recommendation,
)
from app.modules.advisor.schemas import (
    ADVISOR_RULE_VERSION,
    AdvisorActionCode,
    AdvisorActionHandoffRequest,
    AdvisorActionHandoffResponse,
    AdvisorActionItem,
    AdvisorActionsResponse,
    AdvisorCategoryMixItem,
    AdvisorCategoryProfitItem,
    AdvisorChannelBranchMixItem,
    AdvisorCompactHealthSummary,
    AdvisorInventoryExpiryResponse,
    AdvisorItemDetailResponse,
    AdvisorOverviewResponse,
    AdvisorPriorityLevel,
    AdvisorProfitFilter,
    AdvisorProfitProductItem,
    AdvisorProfitabilityResponse,
    AdvisorSalesProductItem,
    AdvisorSalesSortBy,
    AdvisorSalesTrendResponse,
    AdvisorSalesViewMode,
    AdvisorScopeEcho,
    AdvisorStockFilter,
    AdvisorStockRiskItem,
    AdvisorTrendPoint,
    ComparisonStatusCode,
    GrowthStatusCode,
    PeriodLabelMode,
    SalesTierCode,
    UnitCompatibilityCode,
)
from app.modules.analytics.dashboard_schemas import DashboardBranchOptionItem
from app.modules.analytics.repository import (
    _sql_literal,
    repository_has_direct_location_ids,
    resolve_analytics_repository,
)
from app.modules.analytics.schemas import DateRange
from app.modules.auth.schemas import AuthUserPublic
from app.modules.finance.models import SalesCustomerReturn, SalesCustomerReturnLine
from app.modules.health.service import get_business_health_overview
from app.modules.inventory.lot_models import InventoryLot
from app.modules.inventory.lot_service import (
    business_today_vn,
    classify_expiry_bucket,
    list_inventory_lots,
)
from app.modules.inventory.models import StockBalance
from app.modules.metrics.schemas import MetricCompareMode, MetricGrain
from app.modules.metrics.service import _ResolvedMetricSource, _resolve_source
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.products.models import (
    InventoryItem,
    InventoryLocationStock,
    Product,
    ProductCategory,
)
from app.modules.products.profitability import (
    CostVisibility,
    MarginBand,
    compute_product_profitability,
    user_can_view_cost,
)
from app.modules.purchasing.models import SupplierProductTerm
from app.modules.recommendations.decision_schemas import (
    CreateDecisionProposalRequest,
    DecisionScopeFilters,
)
from app.modules.recommendations.decision_service import create_decision_proposal
from app.modules.recommendations.models import DecisionProposal
from app.modules.sales.models import SalesOrder, SalesOrderItem
from app.modules.sales.profiles import resolve_sales_source_profile

_MARGIN_BAND_LABELS_VI: dict[MarginBand, str] = {
    "LOSS": "Đang lỗ gộp",
    "LOW_MARGIN": "Biên mỏng (<15%)",
    "HEALTHY_MARGIN": "Biên ổn định (15–30%)",
    "HIGH_MARGIN": "Biên tốt (≥30%)",
    "MISSING_COST": "Chưa đủ giá vốn",
}

_COST_BASIS_LABELS_VI: dict[str, str] = {
    "VERIFIED_LEDGER_WAC": "Theo giá vốn ghi nhận",
    "CATALOG_REFERENCE_COST": "Theo giá gốc tham chiếu",
    "MIXED": "Kết hợp giá vốn ghi nhận & tham chiếu",
    "UNVERIFIED_MISSING_COST": "Chưa đủ giá vốn",
}

_STOCK_RISK_LABELS_VI: dict[str, str] = {
    "OUT_OF_STOCK": "Hết hàng",
    "LOW_STOCK": "Sắp thiếu hàng",
    "OVERSTOCK": "Tồn cao kéo dài",
    "HEALTHY": "Tồn an toàn",
    "NO_REORDER_POINT": "Chưa đặt ngưỡng tồn",
}

_HEALTH_GRADE_LABELS_VI: dict[str, str] = {
    "EXCELLENT": "Rất khỏe",
    "GOOD": "Khỏe",
    "WATCH": "Cần theo dõi",
    "CRITICAL": "Cảnh báo cao",
}

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_csv_cell(value: Any) -> str:
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in _CSV_FORMULA_PREFIXES:
        return "'" + text
    return text


def _dec_pct(numerator: int | Decimal, denominator: int | Decimal) -> float | None:
    den = Decimal(denominator)
    if den <= 0:
        return None
    val = (Decimal(numerator) * Decimal(100)) / den
    return float(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _safe_growth(
    current: int,
    previous: int | None,
    *,
    comparison_status: ComparisonStatusCode,
) -> tuple[float | None, GrowthStatusCode]:
    if comparison_status == "NOT_REQUESTED":
        return None, "NO_COMPARISON"
    if comparison_status == "NO_COMPARISON_DATA" or previous is None:
        return None, "NO_COMPARISON"
    if previous == 0:
        return None, "ZERO_PREVIOUS_PERIOD"
    if previous < 0:
        return None, "NEGATIVE_BASE"
    pct = float(
        ((Decimal(current - previous) * Decimal(100)) / Decimal(previous)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    )
    if comparison_status == "PARTIAL_PERIOD":
        return pct, "PARTIAL_PERIOD"
    return pct, "COMPARABLE"


def _subtract_one_year(d: date) -> date:
    try:
        return d.replace(year=d.year - 1)
    except ValueError:
        return date(d.year - 1, 2, 28)


def _format_date_vi(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def _round_vnd_int(val: Decimal) -> int:
    return int(val.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


@dataclass
class _ProductSalesStats:
    revenue: int = 0
    units_sold: int = 0
    distinct_orders: int = 0
    active_days: int = 0
    cogs: int | None = None
    gross_profit: int | None = None
    cost_covered_revenue: int = 0
    basis_sources: set[str] = field(default_factory=set)
    daily_revenue: dict[date, int] = field(default_factory=dict)
    daily_orders: dict[date, int] = field(default_factory=dict)
    daily_units: dict[date, int] = field(default_factory=dict)


@dataclass
class _SalesSlice:
    total_revenue: int = 0
    total_units: int = 0
    total_distinct_orders: int = 0
    observed_dates: set[date] = field(default_factory=set)
    by_product: dict[str, _ProductSalesStats] = field(default_factory=dict)
    by_category_rev: dict[str, int] = field(default_factory=dict)
    by_category_orders: dict[str, int] = field(default_factory=dict)
    by_branch_rev: dict[str, int] = field(default_factory=dict)
    by_branch_orders: dict[str, int] = field(default_factory=dict)
    by_channel_rev: dict[str, int] = field(default_factory=dict)
    by_channel_orders: dict[str, int] = field(default_factory=dict)
    daily_revenue: dict[date, int] = field(default_factory=dict)
    daily_orders: dict[date, int] = field(default_factory=dict)
    daily_units: dict[date, int] = field(default_factory=dict)


@dataclass
class _AdvisorContext:
    settings: Settings
    source_namespace: str
    current_user: AuthUserPublic
    can_view_cost: bool
    cost_visibility: CostVisibility
    scope: UserLocationScope
    scope_echo: AdvisorScopeEcho
    locations_by_id: dict[int, OrgLocation]
    locations_by_pub: dict[str, OrgLocation]
    permitted_loc_ids: list[int]
    permitted_loc_pubs: list[str]
    selected_loc: OrgLocation | None
    cur_start: date | None
    cur_end: date | None
    prev_start: date | None
    prev_end: date | None
    period_days: int
    compare_mode: MetricCompareMode
    comparison_status: ComparisonStatusCode
    cur_slice: _SalesSlice
    prev_slice: _SalesSlice
    products: list[Product]
    cat_map: dict[int, str]
    stock_by_prod: dict[int, dict[str, Any]]
    supplier_terms_by_prod: dict[int, SupplierProductTerm]
    lots_by_prod: dict[int, dict[str, Any]]
    eval_date: date
    lot_state_fingerprint: str
    snapshot_id: str
    use_silver: bool = False
    metric_source: _ResolvedMetricSource | None = None
    selected_loc_id: int | None = None
    selected_loc_pub: str | None = None
    location_names_by_pub: dict[str, str] = field(default_factory=dict)


_ADVISOR_CACHE_LOCK = threading.Lock()
_ADVISOR_CACHE_TTL_SEC = 45.0
_ADVISOR_CACHE_MAX_ENTRIES = 48
_ADVISOR_CTX_CACHE: OrderedDict[tuple[Any, ...], tuple[float, _AdvisorContext, list[dict[str, Any]]]] = OrderedDict()
_ADVISOR_HEALTH_CACHE: OrderedDict[tuple[Any, ...], tuple[float, AdvisorCompactHealthSummary]] = OrderedDict()


def _dsn_fingerprint(settings: Settings) -> str:
    raw = f"{settings.database_url}|{settings.lakehouse_dir}|{settings.sales_default_namespace}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _compute_advisor_db_watermark(session: Session, *, source_namespace: str) -> str:
    """Fast single-roundtrip-equivalent DB watermark detecting any write to sales/products/stock/lots/returns/terms."""
    ord_agg = session.execute(
        select(func.count(SalesOrder.id), func.max(SalesOrder.id)).where(
            SalesOrder.source_namespace == source_namespace
        )
    ).one()
    prod_agg = session.execute(
        select(func.count(Product.id), func.max(Product.updated_at)).where(
            Product.source_namespace == source_namespace
        )
    ).one()
    stk_agg = session.execute(
        select(func.count(StockBalance.id), func.max(StockBalance.updated_at), func.coalesce(func.sum(StockBalance.on_hand_quantity), 0)).where(
            StockBalance.source_namespace == source_namespace
        )
    ).one()
    try:
        lot_agg = session.execute(
            select(func.count(InventoryLot.id), func.max(InventoryLot.updated_at), func.coalesce(func.sum(InventoryLot.remaining_quantity), 0)).where(
                InventoryLot.source_namespace == source_namespace
            )
        ).one()
    except Exception:
        lot_agg = (0, None, 0)
    try:
        ret_agg = session.execute(
            select(func.count(SalesCustomerReturn.id), func.max(SalesCustomerReturn.updated_at)).where(
                SalesCustomerReturn.source_namespace == source_namespace
            )
        ).one()
    except Exception:
        ret_agg = (0, None)
    try:
        term_agg = session.execute(
            select(func.count(SupplierProductTerm.id), func.max(SupplierProductTerm.updated_at)).where(
                SupplierProductTerm.source_namespace == source_namespace
            )
        ).one()
    except Exception:
        term_agg = (0, None)

    parts = [
        f"o={ord_agg[0]}:{ord_agg[1]}",
        f"p={prod_agg[0]}:{prod_agg[1]}",
        f"s={stk_agg[0]}:{stk_agg[1]}:{stk_agg[2]}",
        f"l={lot_agg[0]}:{lot_agg[1]}:{lot_agg[2]}",
        f"r={ret_agg[0]}:{ret_agg[1]}",
        f"t={term_agg[0]}:{term_agg[1]}",
    ]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:20]


def _get_or_build_advisor_context_and_records(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    start_date: date | None = None,
    end_date: date | None = None,
    period_days: int = 30,
    compare_mode: MetricCompareMode = "previous_period",
    location_id: str | None = None,
    category: str | None = None,
    channel: str | None = None,
    product_id: str | None = None,
    search: str | None = None,
    eval_date: date | None = None,
    allow_reuse_any_compare: bool = False,
) -> tuple[_AdvisorContext, list[dict[str, Any]]]:
    """Return watermark-validated, strictly permission-isolated (_AdvisorContext, full product records)."""
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    can_view_cost = user_can_view_cost(current_user)
    can_propose = current_user.is_admin or "decisions:propose" in current_user.permissions
    today_vn = eval_date or business_today_vn()

    # Resolve scope upfront so cache key enforces exact branch & role boundaries
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    if scope.enforced and not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()
    clean_loc = location_id.strip() if location_id and location_id.strip() else None
    if clean_loc is not None:
        assert_location_id_permitted(scope, clean_loc)

    allowed_key = (
        ("ALL",)
        if (not scope.enforced or scope.has_all_access)
        else tuple(sorted(int(x) for x in scope.allowed_location_ids))
    )
    watermark = _compute_advisor_db_watermark(session, source_namespace=ns)
    clean_cat = category.strip() if category and category.strip() else None
    clean_channel = channel.strip() if channel and channel.strip() else None
    clean_product_id = product_id.strip() if product_id and product_id.strip() else None
    clean_search_lower = search.strip().lower() if search and search.strip() else None

    def _make_key(cmp_m: MetricCompareMode) -> tuple[Any, ...]:
        return (
            _dsn_fingerprint(settings),
            ns,
            watermark,
            allowed_key,
            can_view_cost,
            can_propose,
            start_date,
            end_date,
            int(period_days),
            cmp_m,
            clean_loc,
            clean_cat,
            clean_channel,
            clean_product_id,
            clean_search_lower,
            today_vn,
        )

    cache_key = _make_key(compare_mode)
    candidate_keys = (
        [cache_key, _make_key("previous_period"), _make_key("same_period_last_year")]
        if allow_reuse_any_compare and compare_mode == "none"
        else [cache_key]
    )

    now_mono = time.monotonic()
    with _ADVISOR_CACHE_LOCK:
        for k in candidate_keys:
            hit = _ADVISOR_CTX_CACHE.get(k)
            if hit is not None:
                expires_at, cached_ctx, cached_recs = hit
                if now_mono < expires_at:
                    _ADVISOR_CTX_CACHE.move_to_end(k)
                    return cached_ctx, cached_recs
                _ADVISOR_CTX_CACHE.pop(k, None)

    ctx = _build_advisor_context(
        session,
        settings=settings,
        current_user=current_user,
        start_date=start_date,
        end_date=end_date,
        period_days=period_days,
        compare_mode=compare_mode,
        location_id=location_id,
        category=category,
        channel=clean_channel,
        product_id=clean_product_id,
        search=search,
        eval_date=today_vn,
    )
    recs = _compute_full_product_records(ctx)
    with _ADVISOR_CACHE_LOCK:
        _ADVISOR_CTX_CACHE[cache_key] = (now_mono + _ADVISOR_CACHE_TTL_SEC, ctx, recs)
        _ADVISOR_CTX_CACHE.move_to_end(cache_key)
        while len(_ADVISOR_CTX_CACHE) > _ADVISOR_CACHE_MAX_ENTRIES:
            _ADVISOR_CTX_CACHE.popitem(last=False)
    return ctx, recs


def _get_cached_health_summary(
    session: Session,
    *,
    ctx: _AdvisorContext,
    settings: Settings,
    current_user: AuthUserPublic,
) -> AdvisorCompactHealthSummary:
    hw_days: Literal[7, 30, 90] = 7 if ctx.period_days <= 10 else (90 if ctx.period_days >= 60 else 30)
    allowed_key = (
        ("ALL",)
        if (not ctx.scope.enforced or ctx.scope.has_all_access)
        else tuple(sorted(int(x) for x in ctx.scope.allowed_location_ids))
    )
    watermark = _compute_advisor_db_watermark(session, source_namespace=ctx.source_namespace)
    h_key = (
        _dsn_fingerprint(settings),
        ctx.source_namespace,
        ctx.snapshot_id,
        watermark,
        allowed_key,
        ctx.can_view_cost,
        ctx.selected_loc_pub,
        hw_days,
    )
    now_mono = time.monotonic()
    with _ADVISOR_CACHE_LOCK:
        hit = _ADVISOR_HEALTH_CACHE.get(h_key)
        if hit is not None:
            expires_at, summary = hit
            if now_mono < expires_at:
                _ADVISOR_HEALTH_CACHE.move_to_end(h_key)
                return summary
            _ADVISOR_HEALTH_CACHE.pop(h_key, None)

    health_summary = AdvisorCompactHealthSummary(available=False)
    try:
        ho = get_business_health_overview(
            session,
            settings=settings,
            current_user=current_user,
            location_id=ctx.selected_loc_pub,
            window_days=hw_days,
        )
        sorted_pillars = sorted(ho.pillars, key=lambda p: p.score)
        weakest = sorted_pillars[0].label_vi if sorted_pillars else None
        strongest = sorted_pillars[-1].label_vi if sorted_pillars else None
        h_href = "/analytics?tab=health" + (
            f"&location_id={ctx.selected_loc_pub}" if ctx.selected_loc_pub else ""
        )
        health_summary = AdvisorCompactHealthSummary(
            available=True,
            overall_score=ho.overall_score,
            health_grade=ho.health_grade,
            health_grade_label_vi=_HEALTH_GRADE_LABELS_VI.get(ho.health_grade, ho.health_grade),
            strongest_pillar_vi=strongest,
            weakest_pillar_vi=weakest,
            red_flags_count=len(ho.red_flags),
            detail_href=h_href,
        )
    except Exception:
        health_summary = AdvisorCompactHealthSummary(available=False)

    with _ADVISOR_CACHE_LOCK:
        _ADVISOR_HEALTH_CACHE[h_key] = (now_mono + 60.0, health_summary)
        _ADVISOR_HEALTH_CACHE.move_to_end(h_key)
        while len(_ADVISOR_HEALTH_CACHE) > _ADVISOR_CACHE_MAX_ENTRIES:
            _ADVISOR_HEALTH_CACHE.popitem(last=False)
    return health_summary


def _query_sales_slice_silver(
    source: _ResolvedMetricSource,
    *,
    start_date: date | None,
    end_date: date | None,
    category: str | None,
    location_id: str | None,
    allowed_location_pubs: tuple[str, ...] | None,
    product_id: str | None = None,
    channel: str | None = None,
) -> _SalesSlice:
    assert source.silver_parquet is not None
    conds = ["1 = 1"]
    params: list[object] = []
    if start_date is not None:
        conds.append("order_date >= ?")
        params.append(start_date)
    if end_date is not None:
        conds.append("order_date <= ?")
        params.append(end_date)
    if category is not None:
        conds.append("category = ?")
        params.append(category)
    if product_id is not None:
        conds.append("product_id = ?")
        params.append(product_id)
    if channel is not None and source.has_channel_column:
        conds.append("TRIM(CAST(channel AS VARCHAR)) = ?")
        params.append(channel)
    if location_id is not None:
        conds.append("TRIM(CAST(location_id AS VARCHAR)) = ?")
        params.append(location_id)
    if allowed_location_pubs is not None:
        if not allowed_location_pubs:
            return _SalesSlice()
        ph = ", ".join("?" for _ in allowed_location_pubs)
        conds.append(f"TRIM(CAST(location_id AS VARCHAR)) IN ({ph})")
        params.extend(allowed_location_pubs)

    where_sql = " AND ".join(conds)
    s_lit = f"{_sql_literal(source.silver_parquet.as_posix())}, hive_partitioning=false"
    cogs_expr = (
        "CASE WHEN COUNT(line_cogs) > 0 THEN CAST(SUM(line_cogs) AS BIGINT) ELSE NULL END"
        if source.has_cost_columns
        else "CAST(NULL AS BIGINT)"
    )
    gp_expr = (
        "CASE WHEN COUNT(line_gross_profit) > 0 THEN CAST(SUM(line_gross_profit) AS BIGINT) ELSE NULL END"
        if source.has_cost_columns
        else "CAST(NULL AS BIGINT)"
    )
    cov_expr = (
        "CAST(COALESCE(SUM(CASE WHEN line_cogs IS NOT NULL THEN line_revenue ELSE 0 END), 0) AS BIGINT)"
        if source.has_cost_columns
        else "CAST(0 AS BIGINT)"
    )
    basis_expr = (
        "COALESCE(MAX(NULLIF(TRIM(CAST(cost_basis_source AS VARCHAR)), '')), 'UNVERIFIED_MISSING_COST')"
        if source.has_cost_columns
        else "'UNVERIFIED_MISSING_COST'"
    )
    ch_expr = (
        "COALESCE(NULLIF(TRIM(CAST(channel AS VARCHAR)), ''), 'Không rõ kênh')"
        if source.has_channel_column
        else "'Không rõ kênh'"
    )

    sl = _SalesSlice()
    conn = duckdb.connect(":memory:")
    try:
        # Single-pass materialization from Parquet into in-memory temp table (1 scan instead of 6!)
        cost_cols_select = (
            "line_cogs, line_gross_profit, cost_basis_source"
            if source.has_cost_columns
            else "CAST(NULL AS DOUBLE) AS line_cogs, CAST(NULL AS DOUBLE) AS line_gross_profit, CAST(NULL AS VARCHAR) AS cost_basis_source"
        )
        ch_col_select = "channel" if source.has_channel_column else "CAST(NULL AS VARCHAR) AS channel"
        conn.execute(
            f"""
            CREATE TEMP TABLE _adv_s AS
            SELECT
                order_id,
                order_date,
                product_id,
                category,
                location_id,
                quantity,
                line_revenue,
                {cost_cols_select},
                {ch_col_select}
            FROM read_parquet({s_lit})
            WHERE {where_sql}
            """,
            params,
        )

        tot_row = conn.execute(
            """
            SELECT
                CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT),
                CAST(COALESCE(SUM(quantity), 0) AS BIGINT),
                CAST(COUNT(DISTINCT order_id) AS BIGINT)
            FROM _adv_s
            """
        ).fetchone()
        if tot_row:
            sl.total_revenue = int(tot_row[0])
            sl.total_units = int(tot_row[1])
            sl.total_distinct_orders = int(tot_row[2])

        prod_rows = conn.execute(
            f"""
            SELECT
                CAST(product_id AS VARCHAR),
                CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT),
                CAST(COALESCE(SUM(quantity), 0) AS BIGINT),
                CAST(COUNT(DISTINCT order_id) AS BIGINT),
                CAST(COUNT(DISTINCT order_date) AS BIGINT),
                {cogs_expr},
                {gp_expr},
                {cov_expr},
                {basis_expr}
            FROM _adv_s
            GROUP BY product_id
            """
        ).fetchall()
        for r in prod_rows:
            pid = str(r[0])
            st = _ProductSalesStats(
                revenue=int(r[1]),
                units_sold=int(r[2]),
                distinct_orders=int(r[3]),
                active_days=int(r[4]),
                cogs=int(r[5]) if r[5] is not None else None,
                gross_profit=int(r[6]) if r[6] is not None else None,
                cost_covered_revenue=int(r[7]),
            )
            if r[8]:
                st.basis_sources.add(str(r[8]))
            sl.by_product[pid] = st

        daily_rows = conn.execute(
            """
            SELECT
                order_date,
                CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT),
                CAST(COUNT(DISTINCT order_id) AS BIGINT),
                CAST(COALESCE(SUM(quantity), 0) AS BIGINT)
            FROM _adv_s
            GROUP BY order_date
            ORDER BY order_date ASC
            """
        ).fetchall()
        for r in daily_rows:
            d_val = r[0]
            if isinstance(d_val, datetime):
                d_val = d_val.date()
            sl.observed_dates.add(d_val)
            sl.daily_revenue[d_val] = int(r[1])
            sl.daily_orders[d_val] = int(r[2])
            sl.daily_units[d_val] = int(r[3])

        cat_rows = conn.execute(
            """
            SELECT
                COALESCE(NULLIF(TRIM(CAST(category AS VARCHAR)), ''), 'Chưa phân loại'),
                CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT),
                CAST(COUNT(DISTINCT order_id) AS BIGINT)
            FROM _adv_s
            GROUP BY 1
            """
        ).fetchall()
        for r in cat_rows:
            sl.by_category_rev[str(r[0])] = int(r[1])
            sl.by_category_orders[str(r[0])] = int(r[2])

        br_rows = conn.execute(
            """
            SELECT
                COALESCE(NULLIF(TRIM(CAST(location_id AS VARCHAR)), ''), 'UNKNOWN'),
                CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT),
                CAST(COUNT(DISTINCT order_id) AS BIGINT)
            FROM _adv_s
            GROUP BY 1
            """
        ).fetchall()
        for r in br_rows:
            sl.by_branch_rev[str(r[0])] = int(r[1])
            sl.by_branch_orders[str(r[0])] = int(r[2])

        ch_rows = conn.execute(
            f"""
            SELECT
                {ch_expr},
                CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT),
                CAST(COUNT(DISTINCT order_id) AS BIGINT)
            FROM _adv_s
            GROUP BY 1
            """
        ).fetchall()
        for r in ch_rows:
            sl.by_channel_rev[str(r[0])] = int(r[1])
            sl.by_channel_orders[str(r[0])] = int(r[2])

        if product_id is not None and product_id in sl.by_product:
            sl.by_product[product_id].daily_revenue = dict(sl.daily_revenue)
            sl.by_product[product_id].daily_orders = dict(sl.daily_orders)
            sl.by_product[product_id].daily_units = dict(sl.daily_units)
    finally:
        conn.close()
    return sl


def _pg_sales_where_clauses(
    *,
    source_namespace: str,
    start_date: date | None,
    end_date: date | None,
    category: str | None,
    location_pk: int | None,
    allowed_location_pks: list[int] | None,
    product_id: str | None = None,
) -> list[Any]:
    clauses: list[Any] = [SalesOrder.source_namespace == source_namespace]
    if start_date is not None:
        clauses.append(SalesOrder.order_date >= start_date)
    if end_date is not None:
        clauses.append(SalesOrder.order_date <= end_date)
    if category is not None:
        clauses.append(SalesOrderItem.category == category)
    if product_id is not None:
        clauses.append(SalesOrderItem.product_id == product_id)
    if location_pk is not None:
        clauses.append(SalesOrder.location_id == location_pk)
    if allowed_location_pks is not None:
        clauses.append(SalesOrder.location_id.in_(allowed_location_pks))
    return clauses


def _accumulate_pg_rows_into_slice(
    rows: list[Any],
    *,
    loc_pub_by_id: dict[int, str],
) -> _SalesSlice:
    sl = _SalesSlice()
    all_orders: set[str] = set()
    prod_orders: dict[str, set[str]] = defaultdict(set)
    prod_days: dict[str, set[date]] = defaultdict(set)
    cat_orders: dict[str, set[str]] = defaultdict(set)
    br_orders: dict[str, set[str]] = defaultdict(set)
    ch_orders: dict[str, set[str]] = defaultdict(set)
    day_orders: dict[date, set[str]] = defaultdict(set)

    for (
        ext_oid,
        o_date,
        channel,
        loc_id,
        pid,
        cat,
        qty,
        rev,
        cogs,
        gp,
        basis,
    ) in rows:
        rev_i = int(_round_vnd_int(Decimal(rev)))
        qty_i = int(qty)
        cat_clean = (cat or "").strip() or "Chưa phân loại"
        br_key = loc_pub_by_id.get(loc_id, "UNKNOWN") if loc_id is not None else "UNKNOWN"
        ch_key = (channel or "").strip() or "Không rõ kênh"
        pid_str = str(pid)
        oid_str = str(ext_oid)

        sl.total_revenue += rev_i
        sl.total_units += qty_i
        all_orders.add(oid_str)
        sl.observed_dates.add(o_date)

        sl.daily_revenue[o_date] = sl.daily_revenue.get(o_date, 0) + rev_i
        sl.daily_units[o_date] = sl.daily_units.get(o_date, 0) + qty_i
        day_orders[o_date].add(oid_str)

        sl.by_category_rev[cat_clean] = sl.by_category_rev.get(cat_clean, 0) + rev_i
        cat_orders[cat_clean].add(oid_str)

        sl.by_branch_rev[br_key] = sl.by_branch_rev.get(br_key, 0) + rev_i
        br_orders[br_key].add(oid_str)

        sl.by_channel_rev[ch_key] = sl.by_channel_rev.get(ch_key, 0) + rev_i
        ch_orders[ch_key].add(oid_str)

        st = sl.by_product.setdefault(pid_str, _ProductSalesStats())
        st.revenue += rev_i
        st.units_sold += qty_i
        prod_orders[pid_str].add(oid_str)
        prod_days[pid_str].add(o_date)
        if cogs is not None:
            cogs_i = int(_round_vnd_int(Decimal(cogs)))
            gp_i = int(_round_vnd_int(Decimal(gp))) if gp is not None else (rev_i - cogs_i)
            st.cogs = (st.cogs or 0) + cogs_i
            st.gross_profit = (st.gross_profit or 0) + gp_i
            st.cost_covered_revenue += rev_i
            if basis:
                st.basis_sources.add(str(basis))

    sl.total_distinct_orders = len(all_orders)
    for d, oset in day_orders.items():
        sl.daily_orders[d] = len(oset)
    for k, oset in cat_orders.items():
        sl.by_category_orders[k] = len(oset)
    for k, oset in br_orders.items():
        sl.by_branch_orders[k] = len(oset)
    for k, oset in ch_orders.items():
        sl.by_channel_orders[k] = len(oset)
    for pid_str, st in sl.by_product.items():
        st.distinct_orders = len(prod_orders[pid_str])
        st.active_days = len(prod_days[pid_str])
    return sl


def _query_cur_and_prev_sales_slices_pg(
    session: Session,
    *,
    source_namespace: str,
    cur_start: date | None,
    cur_end: date | None,
    prev_start: date | None,
    prev_end: date | None,
    include_prev: bool,
    category: str | None,
    location_pk: int | None,
    allowed_location_pks: list[int] | None,
    loc_pub_by_id: dict[int, str],
    product_id: str | None = None,
    channel: str | None = None,
) -> tuple[_SalesSlice, _SalesSlice]:
    """Fetch both current and comparison periods in ONE single table scan of sales_order_items."""
    if allowed_location_pks is not None and not allowed_location_pks:
        return _SalesSlice(), _SalesSlice()
    if cur_start is None and cur_end is None:
        return _SalesSlice(), _SalesSlice()

    base_clauses: list[Any] = [SalesOrder.source_namespace == source_namespace]
    if category is not None:
        base_clauses.append(SalesOrderItem.category == category)
    if product_id is not None:
        base_clauses.append(SalesOrderItem.product_id == product_id)
    if channel is not None:
        base_clauses.append(SalesOrder.channel == channel)
    if location_pk is not None:
        base_clauses.append(SalesOrder.location_id == location_pk)
    if allowed_location_pks is not None:
        base_clauses.append(SalesOrder.location_id.in_(allowed_location_pks))

    cur_cond_parts: list[Any] = []
    if cur_start is not None:
        cur_cond_parts.append(SalesOrder.order_date >= cur_start)
    if cur_end is not None:
        cur_cond_parts.append(SalesOrder.order_date <= cur_end)
    cur_cond = and_(*cur_cond_parts) if cur_cond_parts else None

    date_filter = cur_cond
    if include_prev and prev_start is not None and prev_end is not None:
        prev_cond = and_(SalesOrder.order_date >= prev_start, SalesOrder.order_date <= prev_end)
        date_filter = or_(cur_cond, prev_cond) if cur_cond is not None else prev_cond

    stmt = (
        select(
            SalesOrder.external_order_id,
            SalesOrder.order_date,
            SalesOrder.channel,
            SalesOrder.location_id,
            SalesOrderItem.product_id,
            SalesOrderItem.category,
            SalesOrderItem.quantity,
            SalesOrderItem.line_revenue,
            SalesOrderItem.line_cogs,
            SalesOrderItem.line_gross_profit,
            SalesOrderItem.cost_basis_source,
        )
        .select_from(SalesOrderItem)
        .join(SalesOrder, SalesOrder.id == SalesOrderItem.order_id)
        .where(*base_clauses)
    )
    if date_filter is not None:
        stmt = stmt.where(date_filter)

    rows = list(session.execute(stmt).all())
    cur_rows: list[Any] = []
    prev_rows: list[Any] = []
    for row in rows:
        o_date = row[1]
        in_cur = (cur_start is None or o_date >= cur_start) and (cur_end is None or o_date <= cur_end)
        if in_cur:
            cur_rows.append(row)
        if include_prev and prev_start is not None and prev_end is not None and prev_start <= o_date <= prev_end:
            prev_rows.append(row)

    cur_sl = _accumulate_pg_rows_into_slice(cur_rows, loc_pub_by_id=loc_pub_by_id)
    prev_sl = (
        _accumulate_pg_rows_into_slice(prev_rows, loc_pub_by_id=loc_pub_by_id)
        if include_prev and prev_rows
        else _SalesSlice()
    )
    return cur_sl, prev_sl


def _query_sales_slice_pg(
    session: Session,
    *,
    source_namespace: str,
    start_date: date | None,
    end_date: date | None,
    category: str | None,
    location_pk: int | None,
    allowed_location_pks: list[int] | None,
    product_id: str | None = None,
) -> _SalesSlice:
    cur_sl, _ = _query_cur_and_prev_sales_slices_pg(
        session,
        source_namespace=source_namespace,
        cur_start=start_date,
        cur_end=end_date,
        prev_start=None,
        prev_end=None,
        include_prev=False,
        category=category,
        location_pk=location_pk,
        allowed_location_pks=allowed_location_pks,
        loc_pub_by_id={},
        product_id=product_id,
    )
    return cur_sl


def _query_single_product_daily_series(
    session: Session,
    *,
    ctx: _AdvisorContext,
    source: _ResolvedMetricSource | None,
    use_silver: bool,
    product_id: str,
    start_date: date | None,
    end_date: date | None,
) -> tuple[dict[date, int], dict[date, int], dict[date, int]]:
    """Fetch exact daily revenue/orders/units for a single product in either Silver or PostgreSQL."""
    if start_date is None or end_date is None:
        return {}, {}, {}
    allowed_pubs_tuple = (
        tuple(ctx.permitted_loc_pubs)
        if (ctx.scope.enforced and not ctx.scope.has_all_access)
        else None
    )
    allowed_pks_query = (
        list(ctx.permitted_loc_ids)
        if (ctx.scope.enforced and not ctx.scope.has_all_access)
        else None
    )
    if use_silver and source is not None and source.silver_parquet is not None:
        s_sl = _query_sales_slice_silver(
            source,
            start_date=start_date,
            end_date=end_date,
            category=None,
            location_id=ctx.selected_loc.public_id if ctx.selected_loc else None,
            allowed_location_pubs=allowed_pubs_tuple,
            product_id=product_id,
        )
        return s_sl.daily_revenue, s_sl.daily_orders, s_sl.daily_units

    if allowed_pks_query is not None and not allowed_pks_query:
        return {}, {}, {}
    clauses = _pg_sales_where_clauses(
        source_namespace=ctx.source_namespace,
        start_date=start_date,
        end_date=end_date,
        category=None,
        location_pk=ctx.selected_loc.id if ctx.selected_loc else None,
        allowed_location_pks=allowed_pks_query,
        product_id=product_id,
    )
    rows = session.execute(
        select(
            SalesOrder.order_date,
            func.coalesce(func.sum(SalesOrderItem.line_revenue), 0),
            func.count(func.distinct(SalesOrder.external_order_id)),
            func.coalesce(func.sum(SalesOrderItem.quantity), 0),
        )
        .select_from(SalesOrderItem)
        .join(SalesOrder, SalesOrder.id == SalesOrderItem.order_id)
        .where(*clauses)
        .group_by(SalesOrder.order_date)
        .order_by(SalesOrder.order_date.asc())
    ).all()
    d_rev: dict[date, int] = {}
    d_ord: dict[date, int] = {}
    d_units: dict[date, int] = {}
    for o_date, rev_v, ord_cnt, qty_v in rows:
        d_rev[o_date] = int(_round_vnd_int(Decimal(rev_v)))
        d_ord[o_date] = int(ord_cnt)
        d_units[o_date] = int(qty_v)
    return d_rev, d_ord, d_units


def _apply_customer_returns_to_slice(
    session: Session,
    sl: _SalesSlice,
    *,
    source_namespace: str,
    start_date: date | None,
    end_date: date | None,
    location_pk: int | None,
    allowed_location_pks: list[int] | None,
) -> None:
    """Deduct completed customer returns cleanly from net revenue and COGS if returns exist."""
    stmt = (
        select(
            Product.external_product_id,
            SalesCustomerReturnLine.reversed_net_revenue_amount,
            SalesCustomerReturnLine.restocked_cogs_reversed_amount,
            SalesCustomerReturnLine.return_quantity_sold,
        )
        .join(
            SalesCustomerReturn,
            SalesCustomerReturn.id == SalesCustomerReturnLine.customer_return_id,
        )
        .join(Product, Product.id == SalesCustomerReturnLine.product_id)
        .where(
            SalesCustomerReturn.source_namespace == source_namespace,
            SalesCustomerReturn.status == "POSTED",
        )
    )
    if start_date is not None:
        stmt = stmt.where(SalesCustomerReturn.return_date >= start_date)
    if end_date is not None:
        stmt = stmt.where(SalesCustomerReturn.return_date <= end_date)
    if location_pk is not None:
        stmt = stmt.where(SalesCustomerReturn.location_id == location_pk)
    if allowed_location_pks is not None:
        if not allowed_location_pks:
            return
        stmt = stmt.where(SalesCustomerReturn.location_id.in_(allowed_location_pks))

    rows = session.execute(stmt).all()
    for pid, ret_amt, cogs_rev, ret_qty in rows:
        amt_i = int(_round_vnd_int(Decimal(ret_amt)))
        sl.total_revenue -= amt_i
        st = sl.by_product.setdefault(str(pid), _ProductSalesStats())
        st.revenue -= amt_i
        st.units_sold = max(0, st.units_sold - int(ret_qty))
        if cogs_rev is not None and st.cogs is not None and st.gross_profit is not None:
            c_i = int(_round_vnd_int(Decimal(cogs_rev)))
            st.cogs -= c_i
            st.cost_covered_revenue -= amt_i
            st.gross_profit = st.cost_covered_revenue - st.cogs


def _resolve_available_date_range(
    session: Session,
    *,
    source: _ResolvedMetricSource | None,
    use_silver: bool,
    source_namespace: str,
    allowed_location_pks: list[int] | None,
) -> DateRange | None:
    if use_silver and source is not None and source.available_date_range is not None:
        return source.available_date_range
    stmt = select(func.min(SalesOrder.order_date), func.max(SalesOrder.order_date)).where(
        SalesOrder.source_namespace == source_namespace
    )
    if allowed_location_pks is not None:
        if not allowed_location_pks:
            return None
        stmt = stmt.where(SalesOrder.location_id.in_(allowed_location_pks))
    row = session.execute(stmt).one_or_none()
    if row and row[0] is not None and row[1] is not None:
        return DateRange(start_date=row[0], end_date=row[1])
    return None


def _build_advisor_context(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    start_date: date | None = None,
    end_date: date | None = None,
    period_days: int = 30,
    compare_mode: MetricCompareMode = "previous_period",
    location_id: str | None = None,
    category: str | None = None,
    channel: str | None = None,
    search: str | None = None,
    product_id: str | None = None,
    eval_date: date | None = None,
) -> _AdvisorContext:
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    can_view_cost = user_can_view_cost(current_user)
    cost_visibility: CostVisibility = "VISIBLE" if can_view_cost else "RESTRICTED"

    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    if scope.enforced and not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()
    clean_loc = location_id.strip() if location_id and location_id.strip() else None
    if clean_loc is not None:
        assert_location_id_permitted(scope, clean_loc)

    all_locs = list(
        session.scalars(
            select(OrgLocation)
            .where(OrgLocation.source_namespace == ns)
            .order_by(OrgLocation.is_system_unknown.asc(), OrgLocation.location_name.asc(), OrgLocation.id.asc())
        ).all()
    )
    loc_by_id = {x.id: x for x in all_locs}
    loc_by_pub = {x.public_id: x for x in all_locs}

    if scope.enforced and not scope.has_all_access:
        permitted_locs = [x for x in all_locs if x.id in scope.allowed_location_ids]
    else:
        permitted_locs = list(all_locs)

    selected_loc: OrgLocation | None = None
    if clean_loc is not None:
        selected_loc = loc_by_pub.get(clean_loc)
        if selected_loc is None:
            raise StockNotFoundError("Không tìm thấy chi nhánh tương ứng trong hệ thống.")
        effective_locs = [selected_loc]
    else:
        effective_locs = permitted_locs

    permitted_loc_ids = [x.id for x in effective_locs]
    permitted_loc_pubs = [x.public_id for x in effective_locs]

    if selected_loc is not None:
        scope_mode: Literal["ALL_LOCATIONS", "SINGLE_LOCATION", "SCOPED_MULTI_LOCATION"] = "SINGLE_LOCATION"
        scope_loc_name = selected_loc.location_name
    elif scope.enforced and not scope.has_all_access:
        if len(permitted_locs) == 1:
            scope_mode = "SINGLE_LOCATION"
            scope_loc_name = permitted_locs[0].location_name
        else:
            scope_mode = "SCOPED_MULTI_LOCATION"
            scope_loc_name = f"{len(permitted_locs)} chi nhánh phụ trách"
    else:
        scope_mode = "ALL_LOCATIONS"
        scope_loc_name = "Toàn chuỗi chi nhánh"

    # Resolve Silver Parquet vs PostgreSQL fallback cleanly
    source: _ResolvedMetricSource | None = None
    use_silver = False
    snapshot_id = "pg_operational"
    data_classification = profile.data_classification
    try:
        repo = resolve_analytics_repository(settings)
        source = _resolve_source(repo)
        has_direct_loc = repository_has_direct_location_ids(repo)
        if source.silver_parquet is not None and source.silver_parquet.is_file() and has_direct_loc:
            use_silver = True
            snapshot_id = repo.gold_snapshot_id or f"silver_{source.silver_parquet.parent.name}"
    except Exception:
        use_silver = False

    # If PostgreSQL has sales_orders in this namespace when Silver doesn't exist (unit test schemas)
    pg_has_orders = (
        session.scalar(
            select(func.count(SalesOrder.id)).where(SalesOrder.source_namespace == ns)
        )
        or 0
    )
    if not use_silver and pg_has_orders > 0:
        snapshot_id = f"pg_sales_{pg_has_orders}"

    allowed_pks_for_range = (
        None if (not scope.enforced or scope.has_all_access) else list(scope.allowed_location_ids)
    )
    avail_range = _resolve_available_date_range(
        session,
        source=source,
        use_silver=use_silver,
        source_namespace=ns,
        allowed_location_pks=allowed_pks_for_range,
    )

    today_vn = eval_date or business_today_vn()
    if start_date is not None and end_date is not None and start_date > end_date:
        raise AnalyticsValidationError("Ngày bắt đầu không được lớn hơn ngày kết thúc.")

    # Resolve effective sales window
    period_label_mode: PeriodLabelMode = "LATEST_AVAILABLE_DATA"
    if start_date is not None or end_date is not None:
        period_label_mode = "CUSTOM_RANGE"
        eff_end = end_date or (avail_range.end_date if avail_range else today_vn)
        eff_start = start_date or (eff_end - timedelta(days=max(1, period_days) - 1))
        if eff_start > eff_end:
            eff_start = eff_end
    elif avail_range is not None:
        eff_end = avail_range.end_date
        eff_start = max(avail_range.start_date, eff_end - timedelta(days=max(1, period_days) - 1))
    else:
        eff_start = None
        eff_end = None

    eff_period = DateRange(start_date=eff_start, end_date=eff_end) if eff_start and eff_end else None
    actual_days = ((eff_end - eff_start).days + 1) if (eff_start and eff_end) else 0

    if eff_period is None:
        period_label_vi = "Chưa có dữ liệu bán hàng trong phạm vi chọn"
    elif period_label_mode == "CUSTOM_RANGE":
        period_label_vi = f"Kỳ tùy chọn ({_format_date_vi(eff_period.start_date)} – {_format_date_vi(eff_period.end_date)})"
    else:
        if eff_period.end_date < today_vn:
            period_label_vi = (
                f"{actual_days} ngày dữ liệu gần nhất "
                f"({_format_date_vi(eff_period.start_date)} – {_format_date_vi(eff_period.end_date)})"
            )
        else:
            period_label_vi = (
                f"{actual_days} ngày gần nhất "
                f"({_format_date_vi(eff_period.start_date)} – {_format_date_vi(eff_period.end_date)})"
            )

    # Resolve comparison window & partial period detection
    prev_start: date | None = None
    prev_end: date | None = None
    comparison_status: ComparisonStatusCode = "NOT_REQUESTED"
    comparison_note_vi: str | None = None
    if compare_mode != "none" and eff_start is not None and eff_end is not None:
        if compare_mode == "previous_period":
            prev_end = eff_start - timedelta(days=1)
            prev_start = prev_end - timedelta(days=actual_days - 1)
        else:
            prev_start = _subtract_one_year(eff_start)
            prev_end = _subtract_one_year(eff_end)
        if avail_range is not None and prev_end < avail_range.start_date:
            comparison_status = "NO_COMPARISON_DATA"
            comparison_note_vi = "Không có dữ liệu ở kỳ đối chiếu tương ứng."
        elif avail_range is not None and prev_start < avail_range.start_date:
            comparison_status = "PARTIAL_PERIOD"
            comparison_note_vi = (
                f"Kỳ so sánh chỉ có dữ liệu từ {_format_date_vi(avail_range.start_date)} "
                "(thiếu ngày lịch so với kỳ hiện tại)."
            )
        elif period_label_mode == "CUSTOM_RANGE" and actual_days < period_days:
            comparison_status = "PARTIAL_PERIOD"
            comparison_note_vi = "Kỳ đang xem chưa trọn độ dài chuẩn."
        else:
            comparison_status = "COMPARABLE"

    clean_cat = category.strip() if category and category.strip() else None
    clean_channel = channel.strip() if channel and channel.strip() else None
    clean_search = search.strip() if search and search.strip() else None

    allowed_pubs_tuple = (
        tuple(permitted_loc_pubs)
        if (scope.enforced and not scope.has_all_access)
        else None
    )
    allowed_pks_query = (
        list(permitted_loc_ids)
        if (scope.enforced and not scope.has_all_access)
        else None
    )

    if use_silver and source is not None:
        cur_slice = _query_sales_slice_silver(
            source,
            start_date=eff_start,
            end_date=eff_end,
            category=clean_cat,
            location_id=selected_loc.public_id if selected_loc else None,
            allowed_location_pubs=allowed_pubs_tuple,
            product_id=product_id,
            channel=clean_channel,
        )
        if compare_mode != "none" and prev_start and prev_end and comparison_status != "NO_COMPARISON_DATA":
            prev_slice = _query_sales_slice_silver(
                source,
                start_date=prev_start,
                end_date=prev_end,
                category=clean_cat,
                location_id=selected_loc.public_id if selected_loc else None,
                allowed_location_pubs=allowed_pubs_tuple,
                product_id=product_id,
                channel=clean_channel,
            )
        else:
            prev_slice = _SalesSlice()
    else:
        need_prev = (
            compare_mode != "none"
            and prev_start is not None
            and prev_end is not None
            and comparison_status != "NO_COMPARISON_DATA"
        )
        cur_slice, prev_slice = _query_cur_and_prev_sales_slices_pg(
            session,
            source_namespace=ns,
            cur_start=eff_start,
            cur_end=eff_end,
            prev_start=prev_start,
            prev_end=prev_end,
            include_prev=need_prev,
            category=clean_cat,
            location_pk=selected_loc.id if selected_loc else None,
            allowed_location_pks=allowed_pks_query,
            loc_pub_by_id={x.id: x.public_id for x in all_locs},
            product_id=product_id,
            channel=clean_channel,
        )

    # Apply completed customer returns (FINANCE-31)
    _apply_customer_returns_to_slice(
        session,
        cur_slice,
        source_namespace=ns,
        start_date=eff_start,
        end_date=eff_end,
        location_pk=selected_loc.id if selected_loc else None,
        allowed_location_pks=allowed_pks_query,
    )
    if compare_mode != "none" and prev_start and prev_end and comparison_status != "NO_COMPARISON_DATA":
        _apply_customer_returns_to_slice(
            session,
            prev_slice,
            source_namespace=ns,
            start_date=prev_start,
            end_date=prev_end,
            location_pk=selected_loc.id if selected_loc else None,
            allowed_location_pks=allowed_pks_query,
        )

    # Check partial period from observed calendar days if requested comparison is comparable
    if (
        comparison_status == "COMPARABLE"
        and actual_days >= 7
        and cur_slice.observed_dates
        and prev_slice.observed_dates
    ):
        cur_obs = len(cur_slice.observed_dates)
        prev_obs = len(prev_slice.observed_dates)
        if cur_obs < int(actual_days * 0.7) or prev_obs < int(actual_days * 0.7):
            comparison_status = "PARTIAL_PERIOD"
            comparison_note_vi = (
                f"Số ngày có giao dịch thực tế ({cur_obs} ngày kỳ này / {prev_obs} ngày kỳ trước) "
                f"thấp hơn độ dài {actual_days} ngày lịch."
            )

    # Load full product catalog & categories (for LEFT JOIN so 0-sales products NEVER disappear!)
    cat_rows = list(
        session.scalars(
            select(ProductCategory)
            .where(ProductCategory.source_namespace == ns)
            .order_by(ProductCategory.name.asc())
        ).all()
    )
    cat_map = {c.id: c.name for c in cat_rows}
    available_categories = sorted({c.name for c in cat_rows})

    prod_stmt = select(Product).where(Product.source_namespace == ns)
    if product_id is not None:
        prod_stmt = prod_stmt.where(Product.external_product_id == product_id)
    all_products = list(session.scalars(prod_stmt).all())
    products_filtered: list[Product] = []
    for p in all_products:
        cname = cat_map.get(p.category_id, "Chưa phân loại")
        if clean_cat and cname != clean_cat:
            continue
        if clean_search:
            needle = clean_search.lower()
            if needle not in p.product_name.lower() and needle not in p.external_product_id.lower() and needle not in cname.lower():
                continue
        products_filtered.append(p)

    # Load StockBalances across permitted_loc_ids
    bal_rows = list(
        session.scalars(
            select(StockBalance).where(
                StockBalance.source_namespace == ns,
                StockBalance.location_id.in_(permitted_loc_ids) if permitted_loc_ids else StockBalance.id == -1,
            )
        ).all()
    )
    stock_by_prod: dict[int, dict[str, Any]] = {}
    max_stock_ts = ""
    for b in bal_rows:
        st = stock_by_prod.setdefault(
            b.product_id,
            {
                "has_record": True,
                "on_hand": 0,
                "reserved": 0,
                "inbound_in_transit": 0,
                "pending_po": 0,
                "reorder_level": 0,
                "has_reorder": False,
                "verified_unit_cost": None,
                "verified_qty": 0,
            },
        )
        st["on_hand"] += int(b.on_hand_quantity)
        st["reserved"] += int(b.reserved_quantity)
        st["inbound_in_transit"] += int(b.inbound_in_transit_quantity)
        st["pending_po"] += int(b.pending_po_inbound_quantity)
        if b.reorder_level is not None:
            st["reorder_level"] += int(b.reorder_level)
            st["has_reorder"] = True
        if b.latest_verified_unit_cost is not None and int(b.verified_costed_quantity) > 0:
            st["verified_unit_cost"] = b.latest_verified_unit_cost
            st["verified_qty"] += int(b.verified_costed_quantity)
        if b.updated_at and b.updated_at.isoformat() > max_stock_ts:
            max_stock_ts = b.updated_at.isoformat()

    # Fallback to InventoryLocationStock / InventoryItem for products without StockBalance
    if not bal_rows and products_filtered:
        inv_items = list(
            session.scalars(
                select(InventoryItem).where(InventoryItem.source_namespace == ns)
            ).all()
        )
        for ii in inv_items:
            stock_by_prod.setdefault(
                ii.product_id,
                {
                    "has_record": True,
                    "on_hand": int(ii.on_hand_quantity),
                    "reserved": 0,
                    "inbound_in_transit": 0,
                    "pending_po": 0,
                    "reorder_level": 0,
                    "has_reorder": False,
                    "verified_unit_cost": None,
                    "verified_qty": 0,
                },
            )

    # Load SupplierProductTerm (real lead_time_days & min_order_qty)
    term_rows = list(
        session.scalars(
            select(SupplierProductTerm).where(
                SupplierProductTerm.source_namespace == ns,
                SupplierProductTerm.is_active.is_(True),
            )
        ).all()
    )
    terms_by_prod: dict[int, SupplierProductTerm] = {}
    for tm in term_rows:
        if tm.product_id not in terms_by_prod or tm.is_preferred:
            terms_by_prod[tm.product_id] = tm

    # Load active InventoryLots for permitted locations
    lot_rows: list[InventoryLot] = []
    try:
        lot_rows = list(
            session.scalars(
                select(InventoryLot).where(
                    InventoryLot.source_namespace == ns,
                    InventoryLot.location_id.in_(permitted_loc_ids) if permitted_loc_ids else InventoryLot.id == -1,
                    InventoryLot.remaining_quantity > 0,
                )
            ).all()
        )
    except Exception:
        lot_rows = []

    lots_by_prod: dict[int, dict[str, Any]] = {}
    max_lot_ts = ""
    total_lot_units = 0
    for lt in lot_rows:
        bk, days_left = classify_expiry_bucket(lt.expiry_date, today_vn)
        rem = int(lt.remaining_quantity)
        total_lot_units += rem
        agg = lots_by_prod.setdefault(
            lt.product_id,
            {
                "has_lot": True,
                "tracked_units": 0,
                "expired": 0,
                "expiring_today": 0,
                "near_7d": 0,
                "near_14d": 0,
                "near_30d": 0,
                "earliest_expiry": None,
            },
        )
        agg["tracked_units"] += rem
        if bk == "EXPIRED":
            agg["expired"] += rem
        elif bk == "EXPIRING_TODAY":
            agg["expiring_today"] += rem
        elif bk == "EXPIRING_7D":
            agg["near_7d"] += rem
        elif bk == "EXPIRING_30D":
            agg["near_30d"] += rem
        if days_left is not None and 0 <= days_left <= 14:
            agg["near_14d"] += rem
        if lt.expiry_date is not None:
            if agg["earliest_expiry"] is None or lt.expiry_date < agg["earliest_expiry"]:
                agg["earliest_expiry"] = lt.expiry_date
        if lt.updated_at and lt.updated_at.isoformat() > max_lot_ts:
            max_lot_ts = lt.updated_at.isoformat()

    total_oh_fp = sum(int(v["on_hand"]) for v in stock_by_prod.values())
    lot_fp_raw = f"oh={total_oh_fp}|st={max_stock_ts}|lots={len(lot_rows)}|lqty={total_lot_units}|lt={max_lot_ts}"
    lot_state_fingerprint = hashlib.sha256(lot_fp_raw.encode("utf-8")).hexdigest()[:24]

    branch_options = [
        DashboardBranchOptionItem(
            location_id=loc.public_id,
            location_code=loc.location_code,
            location_name=loc.location_name,
            location_type=loc.location_type,  # type: ignore[arg-type]
        )
        for loc in permitted_locs
        if not loc.is_system_unknown
    ]

    scope_echo = AdvisorScopeEcho(
        rule_version=ADVISOR_RULE_VERSION,
        snapshot_id=snapshot_id,
        data_classification=data_classification,
        effective_period=eff_period,
        period_days=actual_days,
        period_label_mode=period_label_mode,
        period_label_vi=period_label_vi,
        comparison_mode=compare_mode,
        comparison_period=(
            DateRange(start_date=prev_start, end_date=prev_end)
            if compare_mode != "none" and prev_start and prev_end and comparison_status != "NO_COMPARISON_DATA"
            else None
        ),
        comparison_status=comparison_status,
        comparison_note_vi=comparison_note_vi,
        inventory_as_of_date=today_vn,
        expiry_evaluation_date=today_vn,
        scope_mode=scope_mode,
        location_id=selected_loc.public_id if selected_loc else None,
        location_name=scope_loc_name,
        category=clean_cat,
        search=clean_search,
        cost_visibility=cost_visibility,
        available_date_range=avail_range,
        available_branches=branch_options,
        available_categories=available_categories,
    )

    return _AdvisorContext(
        settings=settings,
        source_namespace=ns,
        current_user=current_user,
        can_view_cost=can_view_cost,
        cost_visibility=cost_visibility,
        scope=scope,
        scope_echo=scope_echo,
        locations_by_id=loc_by_id,
        locations_by_pub=loc_by_pub,
        permitted_loc_ids=permitted_loc_ids,
        permitted_loc_pubs=permitted_loc_pubs,
        selected_loc=selected_loc,
        cur_start=eff_start,
        cur_end=eff_end,
        prev_start=prev_start,
        prev_end=prev_end,
        period_days=actual_days,
        compare_mode=compare_mode,
        comparison_status=comparison_status,
        cur_slice=cur_slice,
        prev_slice=prev_slice,
        products=products_filtered,
        cat_map=cat_map,
        stock_by_prod=stock_by_prod,
        supplier_terms_by_prod=terms_by_prod,
        lots_by_prod=lots_by_prod,
        eval_date=today_vn,
        lot_state_fingerprint=lot_state_fingerprint,
        snapshot_id=snapshot_id,
        use_silver=use_silver,
        metric_source=source,
        selected_loc_id=selected_loc.id if selected_loc else None,
        selected_loc_pub=selected_loc.public_id if selected_loc else None,
        location_names_by_pub={k: v.location_name for k, v in loc_by_pub.items()},
    )


def _compute_full_product_records(ctx: _AdvisorContext) -> list[dict[str, Any]]:
    """Compute unified full-scope product records (LEFT JOIN catalog/stock -> sales) BEFORE pagination."""
    total_rev = ctx.cur_slice.total_revenue
    total_orders = ctx.cur_slice.total_distinct_orders
    ref_end_date = ctx.cur_end or ctx.eval_date

    # Compute revenue thresholds across active sold items (category-aware & scope-aware)
    sold_revs = sorted(
        (
            ctx.cur_slice.by_product[p.external_product_id].revenue
            for p in ctx.products
            if p.external_product_id in ctx.cur_slice.by_product
            and ctx.cur_slice.by_product[p.external_product_id].revenue > 0
        )
    )
    p80_rev = sold_revs[int(len(sold_revs) * 0.8)] if len(sold_revs) >= 5 else (sold_revs[-1] if sold_revs else 0)
    p25_rev = sold_revs[int(len(sold_revs) * 0.25)] if len(sold_revs) >= 4 else 0

    cat_revs: dict[str, list[int]] = defaultdict(list)
    for p in ctx.products:
        st = ctx.cur_slice.by_product.get(p.external_product_id)
        if st and st.revenue > 0:
            cat_revs[ctx.cat_map.get(p.category_id, "Chưa phân loại")].append(st.revenue)
    cat_p25: dict[str, int] = {}
    for c, vals in cat_revs.items():
        sv = sorted(vals)
        cat_p25[c] = sv[int(len(sv) * 0.25)] if len(sv) >= 4 else p25_rev

    can_propose = (
        ctx.current_user.is_admin or "decisions:propose" in ctx.current_user.permissions
    )
    records: list[dict[str, Any]] = []

    for prod in ctx.products:
        pid = prod.external_product_id
        cat_name = ctx.cat_map.get(prod.category_id, "Chưa phân loại")
        cur_st = ctx.cur_slice.by_product.get(pid)
        prev_st = ctx.prev_slice.by_product.get(pid)

        rev = cur_st.revenue if cur_st else 0
        units = cur_st.units_sold if cur_st else 0
        orders = cur_st.distinct_orders if cur_st else 0
        active_days = cur_st.active_days if cur_st else 0
        prev_rev = (
            (prev_st.revenue if prev_st else 0)
            if ctx.compare_mode != "none" and ctx.comparison_status != "NO_COMPARISON_DATA"
            else None
        )
        rev_share = _dec_pct(rev, total_rev) if total_rev > 0 else None
        ord_pen = _dec_pct(orders, total_orders) if total_orders > 0 else None
        growth_pct, growth_status = _safe_growth(
            rev, prev_rev, comparison_status=ctx.comparison_status
        )

        # Stock info
        stk = ctx.stock_by_prod.get(prod.id)
        has_stock_record = stk is not None
        on_hand = int(stk["on_hand"]) if stk else 0
        reserved = int(stk["reserved"]) if stk else 0
        sellable = max(0, on_hand - reserved)
        in_transit = int(stk["inbound_in_transit"]) if stk else 0
        pending_po = int(stk["pending_po"]) if stk else 0
        reorder_level: int | None = (
            int(stk["reorder_level"])
            if stk and stk["has_reorder"]
            else (int(prod.reorder_point) if prod.reorder_point is not None else None)
        )

        # Lot info
        lot_agg = ctx.lots_by_prod.get(prod.id)
        has_lot = bool(lot_agg and lot_agg["has_lot"])
        tracked_units = int(lot_agg["tracked_units"]) if lot_agg else 0
        untracked_units = max(0, on_hand - tracked_units)
        expired_u = int(lot_agg["expired"]) if lot_agg else 0
        exp_today_u = int(lot_agg["expiring_today"]) if lot_agg else 0
        near_7d_u = int(lot_agg["near_7d"]) if lot_agg else 0
        near_14d_u = int(lot_agg.get("near_14d", 0)) if lot_agg else 0
        near_30d_u = int(lot_agg["near_30d"]) if lot_agg else 0
        earliest_exp: date | None = lot_agg["earliest_expiry"] if lot_agg else None

        # Product age (days since created_at relative to ref_end_date)
        age_days: int | None = None
        if prod.created_at is not None:
            created_d = prod.created_at.date()
            if created_d <= ref_end_date:
                age_days = (ref_end_date - created_d).days

        # Classify sales tier honestly
        if prod.status == "INACTIVE":
            tier: SalesTierCode = "DISCONTINUED"
            tier_basis = "Sản phẩm đang ở trạng thái ngừng kinh doanh."
        elif units == 0 and rev == 0:
            if has_stock_record and on_hand == 0:
                tier = "OUT_OF_STOCK_NO_SALES"
                tier_basis = "0 đơn trong kỳ và tồn hiện tại bằng 0 (không gán là bán chậm vì có thể đứt hàng)."
            elif age_days is not None and age_days < 14:
                tier = "NEW_PRODUCT_OBSERVING"
                tier_basis = f"Hàng mới tạo ({age_days} ngày), chưa đủ 14 ngày quan sát."
            else:
                tier = "NO_SALES_IN_PERIOD"
                tier_basis = (
                    "Không có đơn bán trong kỳ trong khi tồn hiện tại > 0 "
                    "(lưu ý chỉ có mốc tồn hiện tại, không suy cả kỳ đều có hàng)."
                )
        elif age_days is not None and age_days < 14 and orders < 3:
            tier = "NEW_PRODUCT_OBSERVING"
            tier_basis = f"Hàng mới tạo ({age_days} ngày), cần theo dõi thêm."
        elif rev >= p80_rev and orders >= 3 and rev > 0:
            tier = "BEST_SELLER"
            tier_basis = f"Thuộc nhóm doanh thu dẫn đầu trong phạm vi ({orders} đơn, {active_days} ngày có bán)."
        elif (
            ctx.period_days >= 14
            and rev <= cat_p25.get(cat_name, p25_rev)
            and active_days <= max(2, int(ctx.period_days * 0.2))
        ):
            tier = "SLOW_MOVING"
            tier_basis = f"Chỉ phát sinh bán {active_days}/{ctx.period_days} ngày, thuộc nhóm doanh thu thấp trong danh mục."
        else:
            tier = "STEADY"
            tier_basis = f"Bán đều ({orders} đơn, {active_days} ngày có giao dịch)."

        # Velocity, days of cover & supply suggestion
        daily_vel = (
            round(units / ctx.period_days, 3) if ctx.period_days > 0 and units > 0 else 0.0
        )
        days_of_cover = round(sellable / daily_vel, 1) if daily_vel > 0 else None
        if daily_vel <= 0:
            doc_basis_vi = "Chưa có nhịp bán dương trong kỳ — không chia cho 0."
        else:
            doc_basis_vi = (
                f"Ước lượng theo nhịp bán lịch sử ({daily_vel:.2f}/ngày trong {ctx.period_days} ngày, không phải dự báo AI)."
            )

        term = ctx.supplier_terms_by_prod.get(prod.id)
        missing_supply: list[str] = []
        suggested_qty: int | None = None
        if term is None:
            missing_supply.append("Chưa có điều khoản nhà cung cấp (thời gian giao hàng và lượng đặt tối thiểu).")
        if daily_vel <= 0:
            missing_supply.append("Chưa có nhịp bán lịch sử dương trong kỳ.")
        if term is not None and daily_vel > 0:
            horizon_days = int(term.lead_time_days) + 14
            target_units = math.ceil(daily_vel * horizon_days)
            net_need = max(0, target_units - (sellable + in_transit + pending_po))
            if net_need > 0 and (expired_u + exp_today_u + near_7d_u) == 0:
                moq = max(1, int(term.min_order_qty))
                suggested_qty = max(moq, net_need)

        if not has_stock_record or (reorder_level is None and sellable > 0):
            stock_risk: Literal[
                "OUT_OF_STOCK",
                "LOW_STOCK",
                "OVERSTOCK",
                "HEALTHY",
                "NO_REORDER_POINT",
            ] = "OUT_OF_STOCK" if (has_stock_record and sellable == 0) else "NO_REORDER_POINT"
        elif sellable == 0:
            stock_risk = "OUT_OF_STOCK"
        elif (sellable + in_transit + pending_po) <= reorder_level or (
            days_of_cover is not None and days_of_cover < 7.0
        ):
            stock_risk = "LOW_STOCK"
        elif (days_of_cover is not None and days_of_cover >= 60.0) or (
            reorder_level > 0
            and sellable >= reorder_level * 3
            and tier in ("SLOW_MOVING", "NO_SALES_IN_PERIOD")
        ):
            stock_risk = "OVERSTOCK"
        else:
            stock_risk = "HEALTHY"

        # Profitability (STRICTLY GATED BY finance:view_cost!)
        period_cogs: int | None = None
        period_gp: int | None = None
        period_margin_pct: float | None = None
        prev_margin_pct: float | None = None
        margin_delta_pp: float | None = None
        cost_cov_rev = 0
        uncov_rev = rev
        cost_cov_pct: float | None = None
        cost_basis_source = "UNVERIFIED_MISSING_COST"
        margin_band: MarginBand = "MISSING_COST"
        ref_unit_profit: int | None = None
        ref_margin_pct: float | None = None
        cat_sell_int = _round_vnd_int(prod.selling_price) if prod.selling_price is not None else None
        cat_cost_int: int | None = None

        if ctx.can_view_cost:
            cat_cost_int = _round_vnd_int(prod.cost_price) if prod.cost_price is not None else None
            ref_prof = compute_product_profitability(prod.selling_price, prod.cost_price)
            ref_unit_profit = (
                _round_vnd_int(ref_prof.unit_profit) if ref_prof.unit_profit is not None else None
            )
            ref_margin_pct = (
                float(ref_prof.gross_margin_pct) if ref_prof.gross_margin_pct is not None else None
            )

            if cur_st is not None and cur_st.cogs is not None and cur_st.cost_covered_revenue != 0:
                period_cogs = cur_st.cogs
                period_gp = cur_st.gross_profit
                cost_cov_rev = cur_st.cost_covered_revenue
                uncov_rev = max(0, rev - cost_cov_rev)
                if len(cur_st.basis_sources) > 1:
                    cost_basis_source = "MIXED"
                elif cur_st.basis_sources:
                    cost_basis_source = next(iter(cur_st.basis_sources))
                else:
                    cost_basis_source = "CATALOG_REFERENCE_COST"
            elif rev > 0 and units > 0 and prod.cost_price is not None:
                # Fallback to catalog reference cost ONLY if Silver/PG had no precomputed line_cogs, explicitly labeled!
                period_cogs = _round_vnd_int(Decimal(prod.cost_price) * Decimal(units))
                period_gp = rev - period_cogs
                cost_cov_rev = rev
                uncov_rev = 0
                cost_basis_source = "CATALOG_REFERENCE_COST"
            else:
                cost_cov_rev = 0
                uncov_rev = max(0, rev)
                cost_basis_source = "UNVERIFIED_MISSING_COST"

            if cost_cov_rev > 0 and period_gp is not None:
                period_margin_pct = _dec_pct(period_gp, cost_cov_rev)
            if rev > 0:
                cost_cov_pct = _dec_pct(cost_cov_rev, rev)

            # Previous period margin for percentage-point delta
            if prev_st is not None and prev_st.cogs is not None and prev_st.cost_covered_revenue > 0:
                prev_gp = prev_st.gross_profit if prev_st.gross_profit is not None else (prev_st.cost_covered_revenue - prev_st.cogs)
                prev_margin_pct = _dec_pct(prev_gp, prev_st.cost_covered_revenue)
            elif prev_st is not None and prev_st.revenue > 0 and prev_st.units_sold > 0 and prod.cost_price is not None:
                p_cogs = _round_vnd_int(Decimal(prod.cost_price) * Decimal(prev_st.units_sold))
                prev_margin_pct = _dec_pct(prev_st.revenue - p_cogs, prev_st.revenue)

            if period_margin_pct is not None and prev_margin_pct is not None:
                margin_delta_pp = float(
                    (Decimal(str(period_margin_pct)) - Decimal(str(prev_margin_pct))).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )
                )

            if period_gp is not None and period_margin_pct is not None:
                if period_gp < 0:
                    margin_band = "LOSS"
                elif period_margin_pct < 15.0:
                    margin_band = "LOW_MARGIN"
                elif period_margin_pct < 30.0:
                    margin_band = "HEALTHY_MARGIN"
                else:
                    margin_band = "HIGH_MARGIN"
            elif rev == 0 and ref_prof.margin_band != "MISSING_COST":
                margin_band = ref_prof.margin_band
            else:
                margin_band = "MISSING_COST"

        # Deterministic rule recommendation
        action = evaluate_item_recommendation(
            AdvisorRuleInput(
                product_id=pid,
                product_name=prod.product_name,
                category=cat_name,
                unit=prod.unit,
                product_status=prod.status,
                product_age_days=age_days,
                location_id=ctx.selected_loc.public_id if ctx.selected_loc else None,
                location_name=ctx.scope_echo.location_name,
                window_days=max(1, ctx.period_days),
                sales_tier=tier,
                revenue_vnd=rev,
                previous_revenue_vnd=prev_rev,
                revenue_growth_pct=growth_pct,
                units_sold=units,
                distinct_orders=orders,
                active_sales_days=active_days,
                revenue_share_pct=rev_share,
                has_stock_record=has_stock_record,
                on_hand_quantity=on_hand,
                sellable_quantity=sellable,
                inbound_quantity=in_transit + pending_po,
                reorder_level=reorder_level,
                daily_velocity=daily_vel,
                days_of_cover=days_of_cover,
                has_supplier_terms=term is not None,
                suggested_order_qty=suggested_qty,
                has_any_lot_for_item=has_lot,
                expired_units=expired_u,
                expiring_today_units=exp_today_u,
                near_expiry_7d_units=near_7d_u,
                near_expiry_30d_units=near_30d_u,
                earliest_expiry_date=earliest_exp,
                cost_visibility=ctx.cost_visibility,
                period_gross_profit_vnd=period_gp if ctx.can_view_cost else None,
                period_gross_margin_pct=period_margin_pct if ctx.can_view_cost else None,
                cost_coverage_pct=cost_cov_pct if ctx.can_view_cost else None,
                margin_band=margin_band if ctx.can_view_cost else None,
                cost_basis_source=cost_basis_source if ctx.can_view_cost else None,
                as_of_sales_end=ctx.cur_end,
                as_of_inventory_date=ctx.eval_date,
                can_propose_decisions=can_propose,
            )
        )

        records.append(
            {
                "product": prod,
                "product_id": pid,
                "product_name": prod.product_name,
                "category": cat_name,
                "unit": prod.unit,
                "status": prod.status,
                "sales_tier": tier,
                "tier_basis_vi": tier_basis,
                "revenue_vnd": rev,
                "units_sold": units,
                "distinct_orders": orders,
                "active_sales_days": active_days,
                "revenue_share_pct": rev_share,
                "order_penetration_pct": ord_pen,
                "previous_revenue_vnd": prev_rev,
                "revenue_growth_pct": growth_pct,
                "growth_status": growth_status,
                "has_stock_record": has_stock_record,
                "on_hand": on_hand,
                "reserved": reserved,
                "sellable": sellable,
                "in_transit": in_transit,
                "pending_po": pending_po,
                "reorder_level": reorder_level,
                "daily_vel": daily_vel,
                "days_of_cover": days_of_cover,
                "doc_basis_vi": doc_basis_vi,
                "stock_risk": stock_risk,
                "suggested_qty": suggested_qty,
                "missing_supply": missing_supply,
                "has_lot": has_lot,
                "tracked_units": tracked_units,
                "untracked_units": untracked_units,
                "expired_u": expired_u,
                "exp_today_u": exp_today_u,
                "near_7d_u": near_7d_u,
                "near_14d_u": near_14d_u,
                "near_30d_u": near_30d_u,
                "earliest_exp": earliest_exp,
                "product_cost_price": prod.cost_price,
                "cat_sell_int": cat_sell_int,
                "cat_cost_int": cat_cost_int,
                "ref_unit_profit": ref_unit_profit,
                "ref_margin_pct": ref_margin_pct,
                "period_cogs": period_cogs,
                "period_gp": period_gp,
                "cost_cov_rev": cost_cov_rev,
                "uncov_rev": uncov_rev,
                "period_margin_pct": period_margin_pct,
                "prev_margin_pct": prev_margin_pct,
                "margin_delta_pp": margin_delta_pp,
                "margin_band": margin_band,
                "cost_basis_source": cost_basis_source,
                "action": action,
            }
        )

    return records


def _build_trend_series(
    ctx: _AdvisorContext,
    *,
    grain: MetricGrain,
    daily_rev: dict[date, int],
    daily_ord: dict[date, int],
    daily_units: dict[date, int],
    observed_dates: set[date],
    prev_daily_rev: dict[date, int],
    prev_daily_ord: dict[date, int],
    include_forecast: bool,
) -> tuple[list[AdvisorTrendPoint], str | None]:
    if ctx.cur_start is None or ctx.cur_end is None:
        return [], None

    # Optional aligned forecast (ONLY when scope matches total revenue & dates are explicit)
    forecast_map: dict[date, int] = {}
    forecast_note: str | None = None
    if include_forecast and ctx.selected_loc is None and ctx.scope_echo.category is None and not ctx.scope_echo.search:
        try:
            f_repo = ForecastRepository(ctx.settings)
            latest_f = f_repo.load_latest_forecast()
            if latest_f is not None and latest_f.predictions:
                for pt in latest_f.predictions:
                    if pt.target_date >= ctx.cur_start:
                        forecast_map[pt.target_date] = int(round(float(pt.predicted_revenue)))
                if forecast_map:
                    f_min = min(forecast_map.keys())
                    f_max = max(forecast_map.keys())
                    if f_max < ctx.eval_date:
                        forecast_note = (
                            f"Đường dự báo tổng doanh thu hiển thị đúng kỳ mục tiêu "
                            f"({_format_date_vi(f_min)} – {_format_date_vi(f_max)}, thuộc giai đoạn dữ liệu lịch sử)."
                        )
                    else:
                        forecast_note = (
                            f"Đường dự báo tổng doanh thu theo mô hình đã huấn luyện "
                            f"({_format_date_vi(f_min)} – {_format_date_vi(f_max)})."
                        )
        except Exception:
            forecast_map = {}

    points: list[AdvisorTrendPoint] = []
    if grain == "day":
        cur_d = ctx.cur_start
        idx = 0
        while cur_d <= ctx.cur_end:
            obs = cur_d in observed_dates
            comp_rev: int | None = None
            comp_ord: int | None = None
            if ctx.prev_start is not None and ctx.prev_end is not None:
                p_d = ctx.prev_start + timedelta(days=idx)
                if p_d <= ctx.prev_end and p_d in prev_daily_rev:
                    comp_rev = prev_daily_rev[p_d]
                    comp_ord = prev_daily_ord.get(p_d, 0)
            points.append(
                AdvisorTrendPoint(
                    bucket_key=cur_d.isoformat(),
                    label=cur_d.strftime("%d/%m"),
                    bucket_start=cur_d,
                    bucket_end=cur_d,
                    observed=obs,
                    is_partial=False,
                    revenue_vnd=daily_rev.get(cur_d, 0) if obs else None,
                    orders_count=daily_ord.get(cur_d, 0) if obs else None,
                    units_sold=daily_units.get(cur_d, 0) if obs else None,
                    comparison_revenue_vnd=comp_rev,
                    comparison_orders_count=comp_ord,
                    forecast_revenue_vnd=forecast_map.get(cur_d),
                )
            )
            cur_d += timedelta(days=1)
            idx += 1
        # Append forecast tail dates strictly after cur_end (never mislabeled!)
        for f_date in sorted(d for d in forecast_map if d > ctx.cur_end):
            points.append(
                AdvisorTrendPoint(
                    bucket_key=f_date.isoformat(),
                    label=f_date.strftime("%d/%m"),
                    bucket_start=f_date,
                    bucket_end=f_date,
                    observed=False,
                    is_partial=False,
                    revenue_vnd=None,
                    orders_count=None,
                    units_sold=None,
                    comparison_revenue_vnd=None,
                    comparison_orders_count=None,
                    forecast_revenue_vnd=forecast_map[f_date],
                )
            )
    else:
        # Group by ISO week or calendar month
        buckets: dict[str, list[date]] = defaultdict(list)
        d = ctx.cur_start
        while d <= ctx.cur_end:
            if grain == "week":
                monday = d - timedelta(days=d.weekday())
                b_key = monday.isoformat()
            else:
                b_key = d.strftime("%Y-%m")
            buckets[b_key].append(d)
            d += timedelta(days=1)

        prev_buckets: list[tuple[int, int]] = []
        if ctx.prev_start and ctx.prev_end:
            pb_map: dict[str, list[date]] = defaultdict(list)
            pd = ctx.prev_start
            while pd <= ctx.prev_end:
                pk = (pd - timedelta(days=pd.weekday())).isoformat() if grain == "week" else pd.strftime("%Y-%m")
                pb_map[pk].append(pd)
                pd += timedelta(days=1)
            for pk in sorted(pb_map.keys()):
                ds = pb_map[pk]
                prev_buckets.append(
                    (
                        sum(prev_daily_rev.get(x, 0) for x in ds),
                        sum(prev_daily_ord.get(x, 0) for x in ds),
                    )
                )

        for b_idx, b_key in enumerate(sorted(buckets.keys())):
            ds = buckets[b_key]
            b_start, b_end = ds[0], ds[-1]
            obs_days = [x for x in ds if x in observed_dates]
            expected_len = 7 if grain == "week" else 28
            is_part = len(ds) < expected_len
            lbl = (
                f"{b_start.strftime('%d/%m')}–{b_end.strftime('%d/%m')}"
                if grain == "week"
                else b_start.strftime("T%m/%Y")
            )
            comp_rev = prev_buckets[b_idx][0] if b_idx < len(prev_buckets) else None
            comp_ord = prev_buckets[b_idx][1] if b_idx < len(prev_buckets) else None
            points.append(
                AdvisorTrendPoint(
                    bucket_key=b_key,
                    label=lbl,
                    bucket_start=b_start,
                    bucket_end=b_end,
                    observed=len(obs_days) > 0,
                    is_partial=is_part,
                    revenue_vnd=sum(daily_rev.get(x, 0) for x in obs_days) if obs_days else None,
                    orders_count=sum(daily_ord.get(x, 0) for x in obs_days) if obs_days else None,
                    units_sold=sum(daily_units.get(x, 0) for x in obs_days) if obs_days else None,
                    comparison_revenue_vnd=comp_rev,
                    comparison_orders_count=comp_ord,
                    forecast_revenue_vnd=None,
                )
            )
    return points, forecast_note


def _paginate[T](rows: list[T], page: int, page_size: int) -> tuple[list[T], int]:
    total = len(rows)
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    start = (page - 1) * page_size
    return rows[start : start + page_size], total_pages


def _to_sales_product_item(rec: dict[str, Any], *, rank: int, can_view_cost: bool) -> AdvisorSalesProductItem:
    return AdvisorSalesProductItem(
        rank=rank,
        product_id=rec["product_id"],
        product_name=rec["product_name"],
        category=rec["category"],
        unit=rec["unit"],
        product_status=rec["status"],
        sales_tier=rec["sales_tier"],
        sales_tier_label_vi=SALES_TIER_LABELS_VI[rec["sales_tier"]],
        tier_basis_vi=rec["tier_basis_vi"],
        revenue_vnd=rec["revenue_vnd"],
        units_sold=rec["units_sold"],
        distinct_orders=rec["distinct_orders"],
        active_sales_days=rec["active_sales_days"],
        revenue_share_pct=rec["revenue_share_pct"],
        order_penetration_pct=rec["order_penetration_pct"],
        previous_revenue_vnd=rec["previous_revenue_vnd"],
        revenue_growth_pct=rec["revenue_growth_pct"],
        growth_status=rec["growth_status"],
        on_hand_quantity=rec["on_hand"] if rec["has_stock_record"] else None,
        stock_status=_STOCK_RISK_LABELS_VI[rec["stock_risk"]] if rec["has_stock_record"] else None,
        period_gross_margin_pct=rec["period_margin_pct"] if can_view_cost else None,
        period_gross_profit_vnd=rec["period_gp"] if can_view_cost else None,
    )


def _to_stock_risk_item(rec: dict[str, Any], *, location_id: str | None, location_name: str) -> AdvisorStockRiskItem:
    return AdvisorStockRiskItem(
        product_id=rec["product_id"],
        product_name=rec["product_name"],
        category=rec["category"],
        unit=rec["unit"],
        location_id=location_id,
        location_name=location_name,
        on_hand_quantity=rec["on_hand"],
        reserved_quantity=rec["reserved"],
        sellable_quantity=rec["sellable"],
        inbound_in_transit_quantity=rec["in_transit"],
        pending_po_inbound_quantity=rec["pending_po"],
        reorder_level=rec["reorder_level"],
        historical_daily_velocity=rec["daily_vel"],
        estimated_days_of_cover=rec["days_of_cover"],
        days_of_cover_basis_vi=rec["doc_basis_vi"],
        stock_risk_status=rec["stock_risk"],
        stock_risk_label_vi=_STOCK_RISK_LABELS_VI[rec["stock_risk"]],
        suggested_order_qty=rec["suggested_qty"],
        missing_supply_inputs_vi=rec["missing_supply"],
        tracked_lot_units=rec["tracked_units"],
        untracked_stock_units=rec["untracked_units"],
        expired_units=rec["expired_u"],
        near_expiry_7d_units=rec["exp_today_u"] + rec["near_7d_u"],
        near_expiry_14d_units=rec.get("near_14d_u", 0),
        near_expiry_30d_units=rec["near_30d_u"],
        earliest_expiry_date=rec["earliest_exp"],
    )


def _to_profit_product_item(rec: dict[str, Any], *, rank: int) -> AdvisorProfitProductItem:
    return AdvisorProfitProductItem(
        rank=rank,
        product_id=rec["product_id"],
        product_name=rec["product_name"],
        category=rec["category"],
        unit=rec["unit"],
        units_sold=rec["units_sold"],
        catalog_selling_price_vnd=rec["cat_sell_int"],
        catalog_cost_price_vnd=rec["cat_cost_int"],
        reference_unit_profit_vnd=rec["ref_unit_profit"],
        reference_margin_pct=rec["ref_margin_pct"],
        period_net_revenue_vnd=rec["revenue_vnd"],
        period_cost_covered_revenue_vnd=rec["cost_cov_rev"],
        period_uncovered_revenue_vnd=rec["uncov_rev"],
        period_cogs_vnd=rec["period_cogs"],
        period_gross_profit_vnd=rec["period_gp"],
        period_gross_margin_pct=rec["period_margin_pct"],
        previous_gross_margin_pct=rec["prev_margin_pct"],
        margin_delta_pp=rec["margin_delta_pp"],
        margin_band=rec["margin_band"],
        margin_band_label_vi=_MARGIN_BAND_LABELS_VI[rec["margin_band"]],
        cost_basis_source=rec["cost_basis_source"],
        cost_basis_label_vi=_COST_BASIS_LABELS_VI.get(rec["cost_basis_source"], "Theo giá gốc tham chiếu"),
    )


def get_advisor_overview(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    start_date: date | None = None,
    end_date: date | None = None,
    period_days: int = 30,
    compare_mode: MetricCompareMode = "previous_period",
    location_id: str | None = None,
    category: str | None = None,
    channel: str | None = None,
    product_id: str | None = None,
    search: str | None = None,
    _precomputed: tuple[_AdvisorContext, list[dict[str, Any]]] | None = None,
) -> AdvisorOverviewResponse:
    if _precomputed is not None:
        ctx, recs = _precomputed
    else:
        ctx, recs = _get_or_build_advisor_context_and_records(
            session,
            settings=settings,
            current_user=current_user,
            start_date=start_date,
            end_date=end_date,
            period_days=period_days,
            compare_mode=compare_mode,
            location_id=location_id,
            category=category,
            channel=channel,
            product_id=product_id,
            search=search,
        )
    cur_rev = ctx.cur_slice.total_revenue
    prev_rev = (
        ctx.prev_slice.total_revenue
        if ctx.compare_mode != "none" and ctx.comparison_status != "NO_COMPARISON_DATA"
        else None
    )
    rev_growth, rev_growth_status = _safe_growth(
        cur_rev, prev_rev, comparison_status=ctx.comparison_status
    )
    cur_ord = ctx.cur_slice.total_distinct_orders
    prev_ord = (
        ctx.prev_slice.total_distinct_orders
        if ctx.compare_mode != "none" and ctx.comparison_status != "NO_COMPARISON_DATA"
        else None
    )
    ord_growth, _ = _safe_growth(cur_ord, prev_ord, comparison_status=ctx.comparison_status)
    aov = _round_vnd_int(Decimal(cur_rev) / Decimal(cur_ord)) if cur_ord > 0 else None

    active_catalog = sum(1 for r in recs if r["status"] == "ACTIVE")
    sold_count = sum(1 for r in recs if r["revenue_vnd"] > 0)
    unsold_in_stock = sum(1 for r in recs if r["sales_tier"] == "NO_SALES_IN_PERIOD")
    oos_count = sum(1 for r in recs if r["stock_risk"] == "OUT_OF_STOCK")
    low_stock_count = sum(1 for r in recs if r["stock_risk"] == "LOW_STOCK")
    overstock_count = sum(1 for r in recs if r["stock_risk"] == "OVERSTOCK")

    lots_resp = list_inventory_lots(
        session,
        settings=settings,
        current_user=current_user,
        location_id=ctx.selected_loc_pub,
        page=1,
        page_size=1,
        eval_date=ctx.eval_date,
    )
    bk_map = {b.bucket: b for b in lots_resp.bucket_summary}
    exp_near7 = (
        bk_map["EXPIRED"].lots_count
        + bk_map["EXPIRING_TODAY"].lots_count
        + bk_map["EXPIRING_7D"].lots_count
    )
    near30 = bk_map["EXPIRING_30D"].lots_count

    # Group profit summary (ONLY if cost visible!)
    total_gp: int | None = None
    group_margin: float | None = None
    prev_group_margin: float | None = None
    margin_delta_pp: float | None = None
    cost_cov_pct: float | None = None
    cost_basis_vi: str | None = None
    loss_count: int | None = None
    low_margin_count: int | None = None

    if ctx.can_view_cost:
        cov_rev = sum(r["cost_cov_rev"] for r in recs if r["period_gp"] is not None)
        sum_gp = sum(r["period_gp"] for r in recs if r["period_gp"] is not None)
        if cov_rev > 0:
            total_gp = sum_gp
            group_margin = _dec_pct(sum_gp, cov_rev)
            cost_cov_pct = _dec_pct(cov_rev, cur_rev) if cur_rev > 0 else None
            bases = {r["cost_basis_source"] for r in recs if r["period_gp"] is not None}
            if len(bases) > 1:
                cost_basis_vi = _COST_BASIS_LABELS_VI["MIXED"]
            elif bases:
                cost_basis_vi = _COST_BASIS_LABELS_VI.get(next(iter(bases)), "Theo giá gốc tham chiếu")
            else:
                cost_basis_vi = _COST_BASIS_LABELS_VI["UNVERIFIED_MISSING_COST"]
        else:
            cost_cov_pct = 0.0 if cur_rev > 0 else None
            cost_basis_vi = _COST_BASIS_LABELS_VI["UNVERIFIED_MISSING_COST"]

        # Previous group margin
        p_cov = 0
        p_gp = 0
        for r in recs:
            pst = ctx.prev_slice.by_product.get(r["product_id"])
            if pst and pst.cogs is not None and pst.cost_covered_revenue > 0:
                p_cov += pst.cost_covered_revenue
                p_gp += pst.gross_profit if pst.gross_profit is not None else (pst.cost_covered_revenue - pst.cogs)
        if p_cov > 0:
            prev_group_margin = _dec_pct(p_gp, p_cov)
        if group_margin is not None and prev_group_margin is not None:
            margin_delta_pp = float(
                (Decimal(str(group_margin)) - Decimal(str(prev_group_margin))).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
            )
        loss_count = sum(1 for r in recs if r["margin_band"] == "LOSS" and r["revenue_vnd"] > 0)
        low_margin_count = sum(1 for r in recs if r["margin_band"] == "LOW_MARGIN" and r["revenue_vnd"] > 0)

    # Reuse Business Health summary cleanly with short-TTL watermarked cache (NO duplicate score!)
    health_summary = _get_cached_health_summary(
        session,
        ctx=ctx,
        settings=settings,
        current_user=current_user,
    )

    # Compact trend series + top categories + top products directly from ctx/recs (ZERO extra DB queries!)
    overview_grain: MetricGrain = "week" if ctx.period_days > 45 else "day"
    overview_trend, _ = _build_trend_series(
        ctx,
        grain=overview_grain,
        daily_rev=ctx.cur_slice.daily_revenue,
        daily_ord=ctx.cur_slice.daily_orders,
        daily_units=ctx.cur_slice.daily_units,
        observed_dates=ctx.cur_slice.observed_dates,
        prev_daily_rev=ctx.prev_slice.daily_revenue,
        prev_daily_ord=ctx.prev_slice.daily_orders,
        include_forecast=False,
    )
    top_cat_sorted = sorted(
        ctx.cur_slice.by_category_rev.items(),
        key=lambda kv: (-kv[1], kv[0].lower()),
    )[:5]
    overview_top_categories: list[AdvisorCategoryMixItem] = []
    for cname, crev in top_cat_sorted:
        cord = ctx.cur_slice.by_category_orders.get(cname, 0)
        prev_c = (
            ctx.prev_slice.by_category_rev.get(cname, 0)
            if ctx.compare_mode != "none" and ctx.comparison_status != "NO_COMPARISON_DATA"
            else None
        )
        cg, cgs = _safe_growth(crev, prev_c, comparison_status=ctx.comparison_status)
        overview_top_categories.append(
            AdvisorCategoryMixItem(
                category=cname,
                is_other_bucket=False,
                revenue_vnd=crev,
                revenue_share_pct=_dec_pct(crev, cur_rev) if cur_rev > 0 else None,
                distinct_orders=cord,
                order_penetration_pct=_dec_pct(cord, cur_ord) if cur_ord > 0 else None,
                previous_revenue_vnd=prev_c,
                revenue_growth_pct=cg,
                growth_status=cgs,
            )
        )

    # Priority actions (top 5 actionable items)
    all_actions: list[AdvisorActionItem] = [r["action"] for r in recs]
    actionable = [
        a for a in all_actions if a.action_code not in ("CONTINUE_SELL", "INSUFFICIENT_EVIDENCE")
    ]
    actionable.sort(key=lambda a: (-a.priority_score, a.product_name.lower()))
    priority_actions = actionable[:5]

    opportunities: list[str] = []
    top_sold = sorted([r for r in recs if r["revenue_vnd"] > 0], key=lambda r: -r["revenue_vnd"])
    if top_sold:
        t0 = top_sold[0]
        opportunities.append(
            f"Mặt hàng dẫn đầu: {t0['product_name']} đóng góp {t0['revenue_share_pct'] or 0:.1f}% doanh thu kỳ."
        )
    rising = sorted(
        [r for r in recs if r["revenue_growth_pct"] is not None and r["revenue_growth_pct"] > 10 and r["revenue_vnd"] > 0],
        key=lambda r: -(r["revenue_growth_pct"] or 0),
    )
    if rising:
        r0 = rising[0]
        opportunities.append(
            f"Tăng trưởng nổi bật: {r0['product_name']} tăng +{r0['revenue_growth_pct']:.1f}% so với kỳ đối chiếu."
        )
    if ctx.can_view_cost and group_margin is not None and group_margin >= 25.0:
        opportunities.append(
            f"Biên lãi gộp tổng phạm vi đạt {group_margin:.1f}% ({cost_basis_vi or 'theo nguồn hiện hành'})."
        )

    risks: list[str] = []
    if exp_near7 > 0:
        risks.append(f"Có {exp_near7} lô hàng đã quá hạn hoặc cận hạn trong 7 ngày cần kiểm tra ngay.")
    if oos_count > 0 or low_stock_count > 0:
        risks.append(
            f"Tồn kho hiện tại ghi nhận {oos_count} mặt hàng hết hàng và {low_stock_count} mặt hàng sắp thiếu."
        )
    if ctx.can_view_cost and loss_count and loss_count > 0:
        risks.append(f"Phát hiện {loss_count} mặt hàng đang có lãi gộp âm trong kỳ cần rà soát giá bán/giá vốn.")
    if unsold_in_stock > 0:
        risks.append(f"Có {unsold_in_stock} mặt hàng còn tồn hiện tại nhưng chưa phát sinh đơn trong kỳ.")

    honesty_notes: list[str] = []
    if ctx.cur_end and ctx.cur_end < ctx.eval_date:
        honesty_notes.append(
            f"Dữ liệu bán hàng mới nhất đến {_format_date_vi(ctx.cur_end)}, tách biệt với mốc tồn kho & hạn dùng hiện tại ({_format_date_vi(ctx.eval_date)})."
        )
    if not lots_resp.has_any_lot_data:
        honesty_notes.append(
            "Chưa có thông tin lô và hạn sử dụng được nhập — trạng thái này khác với việc không có hàng cận hạn."
        )
    if not ctx.supplier_terms_by_prod:
        honesty_notes.append(
            "Chưa cấu hình thời gian giao hàng và lượng đặt tối thiểu từ nhà cung cấp nên hệ thống không tự sinh số lượng đặt mua."
        )

    overview_channel_mix = [
        AdvisorChannelBranchMixItem(
            key=ch_key,
            label=ch_key,
            revenue_vnd=ch_rev,
            revenue_share_pct=_dec_pct(ch_rev, cur_rev) if cur_rev > 0 else None,
            distinct_orders=ctx.cur_slice.by_channel_orders.get(ch_key, 0),
        )
        for ch_key, ch_rev in sorted(
            ctx.cur_slice.by_channel_rev.items(),
            key=lambda kv: (-kv[1], kv[0].lower()),
        )
    ]

    declining_candidates = sorted(
        [
            r
            for r in recs
            if (
                (r["revenue_growth_pct"] is not None and r["revenue_growth_pct"] <= -10.0 and r["previous_revenue_vnd"] and r["previous_revenue_vnd"] > 0)
                or r["sales_tier"] in ("SLOW_MOVING", "NO_SALES_IN_PERIOD")
            )
        ],
        key=lambda r: (
            0 if (r["revenue_growth_pct"] is not None and r["revenue_growth_pct"] <= -10.0) else 1,
            r["revenue_growth_pct"] if r["revenue_growth_pct"] is not None else 0.0,
            r["revenue_vnd"],
            r["product_name"].lower(),
        ),
    )

    return AdvisorOverviewResponse(
        scope=ctx.scope_echo,
        total_revenue_vnd=cur_rev,
        previous_revenue_vnd=prev_rev,
        revenue_growth_pct=rev_growth,
        revenue_growth_status=rev_growth_status,
        total_distinct_orders=cur_ord,
        previous_distinct_orders=prev_ord,
        orders_growth_pct=ord_growth,
        average_order_value_vnd=aov,
        active_catalog_products_count=active_catalog,
        sold_products_count=sold_count,
        unsold_in_stock_count=unsold_in_stock,
        out_of_stock_products_count=oos_count,
        low_stock_products_count=low_stock_count,
        overstock_products_count=overstock_count,
        expired_or_near_7d_lots_count=exp_near7,
        near_30d_lots_count=near30,
        has_lot_data=lots_resp.has_any_lot_data,
        lot_coverage_pct=lots_resp.lot_coverage_pct,
        total_gross_profit_vnd=total_gp if ctx.can_view_cost else None,
        gross_margin_pct=group_margin if ctx.can_view_cost else None,
        previous_gross_margin_pct=prev_group_margin if ctx.can_view_cost else None,
        margin_delta_pp=margin_delta_pp if ctx.can_view_cost else None,
        cost_coverage_pct=cost_cov_pct if ctx.can_view_cost else None,
        cost_basis_label_vi=cost_basis_vi if ctx.can_view_cost else None,
        loss_making_products_count=loss_count if ctx.can_view_cost else None,
        low_margin_products_count=low_margin_count if ctx.can_view_cost else None,
        health_summary=health_summary,
        trend_series=overview_trend,
        top_categories=overview_top_categories,
        channel_mix=overview_channel_mix,
        top_products=[
            _to_sales_product_item(r, rank=idx + 1, can_view_cost=ctx.can_view_cost)
            for idx, r in enumerate(top_sold[:10])
        ],
        slow_or_declining_products=[
            _to_sales_product_item(r, rank=idx + 1, can_view_cost=ctx.can_view_cost)
            for idx, r in enumerate(declining_candidates[:10])
        ],
        top_opportunities_vi=opportunities[:4],
        top_risks_vi=risks[:4],
        priority_actions=priority_actions,
        data_honesty_notes_vi=honesty_notes,
    )


def get_advisor_sales_trend(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    start_date: date | None = None,
    end_date: date | None = None,
    period_days: int = 30,
    compare_mode: MetricCompareMode = "previous_period",
    grain: MetricGrain = "day",
    location_id: str | None = None,
    category: str | None = None,
    search: str | None = None,
    view_mode: AdvisorSalesViewMode = "all",
    sort_by: AdvisorSalesSortBy = "revenue",
    sort_dir: Literal["asc", "desc"] = "desc",
    page: int = 1,
    page_size: int = 20,
    _precomputed: tuple[_AdvisorContext, list[dict[str, Any]]] | None = None,
) -> AdvisorSalesTrendResponse:
    if _precomputed is not None:
        ctx, recs = _precomputed
    else:
        ctx, recs = _get_or_build_advisor_context_and_records(
            session,
            settings=settings,
            current_user=current_user,
            start_date=start_date,
            end_date=end_date,
            period_days=period_days,
            compare_mode=compare_mode,
            location_id=location_id,
            category=category,
            search=search,
        )

    # Unit compatibility guard
    distinct_units = sorted({r["unit"].strip() for r in recs if r["unit"] and r["unit"].strip()})
    if not distinct_units:
        unit_compat: UnitCompatibilityCode = "NO_UNITS"
        unit_note = "Chưa có đơn vị tính chuẩn hóa cho các mặt hàng trong phạm vi."
    elif len(distinct_units) == 1:
        unit_compat = "SINGLE_UNIT"
        unit_note = f"Toàn bộ mặt hàng cùng đơn vị '{distinct_units[0]}', có thể so sánh trực tiếp sản lượng."
    else:
        unit_compat = "MIXED_UNITS"
        unit_note = (
            f"Phạm vi gồm {len(distinct_units)} đơn vị khác nhau ({', '.join(distinct_units[:6])}) — "
            "không cộng gộp thành tỷ trọng sản lượng chung; ưu tiên đối chiếu theo doanh thu và số đơn."
        )

    tier_counts: dict[SalesTierCode, int] = {k: 0 for k in SALES_TIER_LABELS_VI}
    for r in recs:
        tier_counts[r["sales_tier"]] += 1

    # Filter full scope by view_mode BEFORE sorting & pagination!
    filtered = list(recs)
    if view_mode == "best_sellers":
        filtered = [r for r in filtered if r["sales_tier"] == "BEST_SELLER"]
    elif view_mode == "slow_movers":
        filtered = [
            r
            for r in filtered
            if r["sales_tier"] in ("SLOW_MOVING", "NO_SALES_IN_PERIOD")
        ]
    elif view_mode == "no_sales":
        filtered = [
            r
            for r in filtered
            if r["sales_tier"] in ("NO_SALES_IN_PERIOD", "OUT_OF_STOCK_NO_SALES")
        ]
    elif view_mode == "rising":
        filtered = [
            r
            for r in filtered
            if r["revenue_growth_pct"] is not None and r["revenue_growth_pct"] > 0
        ]
    elif view_mode == "declining":
        filtered = [
            r
            for r in filtered
            if r["revenue_growth_pct"] is not None and r["revenue_growth_pct"] < 0
        ]

    # Full-scope sort BEFORE pagination
    reverse = sort_dir == "desc"

    def _sort_key(r: dict[str, Any]) -> tuple[int, float, str]:
        if sort_by == "quantity":
            return (0, float(r["units_sold"]), r["product_name"].lower())
        if sort_by == "distinct_orders":
            return (0, float(r["distinct_orders"]), r["product_name"].lower())
        if sort_by == "growth_pct":
            val = r["revenue_growth_pct"]
            if val is None:
                return (1, 0.0, r["product_name"].lower())
            return (0, float(val), r["product_name"].lower())
        if sort_by == "revenue_share_pct":
            val = r["revenue_share_pct"]
            return (0 if val is not None else 1, float(val or 0.0), r["product_name"].lower())
        return (0, float(r["revenue_vnd"]), r["product_name"].lower())

    # Put None values last regardless of asc/desc when sorting by growth_pct
    if sort_by == "growth_pct":
        non_null = [r for r in filtered if r["revenue_growth_pct"] is not None]
        nulls = [r for r in filtered if r["revenue_growth_pct"] is None]
        non_null.sort(key=lambda r: float(r["revenue_growth_pct"]), reverse=reverse)
        nulls.sort(key=lambda r: (-r["revenue_vnd"], r["product_name"].lower()))
        filtered = non_null + nulls
    else:
        filtered.sort(key=_sort_key, reverse=reverse)

    paged_raw, total_pages = _paginate(filtered, page, page_size)
    offset = (page - 1) * page_size
    paged_items = [
        _to_sales_product_item(r, rank=offset + idx + 1, can_view_cost=ctx.can_view_cost)
        for idx, r in enumerate(paged_raw)
    ]

    # Top/Bottom horizontal chart items (top 10 of current view_mode/sort)
    chart_items = [
        _to_sales_product_item(r, rank=idx + 1, can_view_cost=ctx.can_view_cost)
        for idx, r in enumerate(filtered[:10])
    ]

    # Trend series
    trend_series, forecast_note = _build_trend_series(
        ctx,
        grain=grain,
        daily_rev=ctx.cur_slice.daily_revenue,
        daily_ord=ctx.cur_slice.daily_orders,
        daily_units=ctx.cur_slice.daily_units,
        observed_dates=ctx.cur_slice.observed_dates,
        prev_daily_rev=ctx.prev_slice.daily_revenue,
        prev_daily_ord=ctx.prev_slice.daily_orders,
        include_forecast=(grain == "day"),
    )

    # Category mix: Top 7 + "Khác" strictly reconciling to total_revenue!
    tot_rev = ctx.cur_slice.total_revenue
    tot_ord = ctx.cur_slice.total_distinct_orders
    cat_sorted = sorted(
        ctx.cur_slice.by_category_rev.items(),
        key=lambda kv: (-kv[1], kv[0].lower()),
    )
    category_mix: list[AdvisorCategoryMixItem] = []
    can_pie = tot_rev > 0 and all(v >= 0 for _, v in cat_sorted)
    top_cats = cat_sorted[:7]
    rest_cats = cat_sorted[7:]

    for cname, crev in top_cats:
        cord = ctx.cur_slice.by_category_orders.get(cname, 0)
        prev_c = (
            ctx.prev_slice.by_category_rev.get(cname, 0)
            if ctx.compare_mode != "none" and ctx.comparison_status != "NO_COMPARISON_DATA"
            else None
        )
        cg, cgs = _safe_growth(crev, prev_c, comparison_status=ctx.comparison_status)
        category_mix.append(
            AdvisorCategoryMixItem(
                category=cname,
                is_other_bucket=False,
                revenue_vnd=crev,
                revenue_share_pct=_dec_pct(crev, tot_rev) if tot_rev > 0 else None,
                distinct_orders=cord,
                order_penetration_pct=_dec_pct(cord, tot_ord) if tot_ord > 0 else None,
                previous_revenue_vnd=prev_c,
                revenue_growth_pct=cg,
                growth_status=cgs,
            )
        )
    if rest_cats:
        other_rev = sum(v for _, v in rest_cats)
        other_prev = (
            sum(ctx.prev_slice.by_category_rev.get(k, 0) for k, _ in rest_cats)
            if ctx.compare_mode != "none" and ctx.comparison_status != "NO_COMPARISON_DATA"
            else None
        )
        og, ogs = _safe_growth(other_rev, other_prev, comparison_status=ctx.comparison_status)
        category_mix.append(
            AdvisorCategoryMixItem(
                category=f"Khác ({len(rest_cats)} danh mục)",
                is_other_bucket=True,
                revenue_vnd=other_rev,
                revenue_share_pct=_dec_pct(other_rev, tot_rev) if tot_rev > 0 else None,
                distinct_orders=sum(ctx.cur_slice.by_category_orders.get(k, 0) for k, _ in rest_cats),
                order_penetration_pct=None,
                previous_revenue_vnd=other_prev,
                revenue_growth_pct=og,
                growth_status=ogs,
            )
        )

    branch_mix = [
        AdvisorChannelBranchMixItem(
            key=k,
            label=(
                ctx.location_names_by_pub[k]
                if k in ctx.location_names_by_pub
                else ("Chưa gán chi nhánh" if k == "UNKNOWN" else k)
            ),
            revenue_vnd=v,
            revenue_share_pct=_dec_pct(v, tot_rev) if tot_rev > 0 else None,
            distinct_orders=ctx.cur_slice.by_branch_orders.get(k, 0),
        )
        for k, v in sorted(ctx.cur_slice.by_branch_rev.items(), key=lambda kv: -kv[1])
    ]
    channel_mix = [
        AdvisorChannelBranchMixItem(
            key=k,
            label=k,
            revenue_vnd=v,
            revenue_share_pct=_dec_pct(v, tot_rev) if tot_rev > 0 else None,
            distinct_orders=ctx.cur_slice.by_channel_orders.get(k, 0),
        )
        for k, v in sorted(ctx.cur_slice.by_channel_rev.items(), key=lambda kv: -kv[1])
    ]

    return AdvisorSalesTrendResponse(
        scope=ctx.scope_echo,
        grain=grain,
        view_mode=view_mode,
        sort_by=sort_by,
        sort_dir=sort_dir,
        total_revenue_vnd=tot_rev,
        total_distinct_orders=tot_ord,
        total_units_sold=ctx.cur_slice.total_units,
        unit_compatibility=unit_compat,
        distinct_units=distinct_units,
        unit_compatibility_note_vi=unit_note,
        order_penetration_note_vi=(
            "Tỷ lệ đơn có mặt hàng = số đơn chứa sản phẩm / tổng số đơn trong kỳ. "
            "Vì một đơn có thể mua nhiều mặt hàng, tổng tỷ lệ các dòng có thể vượt 100%."
        ),
        tier_counts=tier_counts,
        trend_series=trend_series,
        forecast_series_note_vi=forecast_note,
        category_mix=category_mix,
        category_mix_can_use_pie=can_pie,
        branch_mix=branch_mix,
        channel_mix=channel_mix,
        top_chart_items=chart_items,
        total_items=len(filtered),
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        items=paged_items,
    )


def get_advisor_inventory_expiry(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    start_date: date | None = None,
    end_date: date | None = None,
    period_days: int = 30,
    location_id: str | None = None,
    category: str | None = None,
    search: str | None = None,
    stock_filter: AdvisorStockFilter = "all",
    page: int = 1,
    page_size: int = 20,
    _precomputed: tuple[_AdvisorContext, list[dict[str, Any]]] | None = None,
) -> AdvisorInventoryExpiryResponse:
    if _precomputed is not None:
        ctx, recs = _precomputed
    else:
        ctx, recs = _get_or_build_advisor_context_and_records(
            session,
            settings=settings,
            current_user=current_user,
            start_date=start_date,
            end_date=end_date,
            period_days=period_days,
            compare_mode="none",
            location_id=location_id,
            category=category,
            search=search,
            allow_reuse_any_compare=True,
        )
    lots_resp = list_inventory_lots(
        session,
        settings=settings,
        current_user=current_user,
        location_id=ctx.selected_loc_pub,
        q=ctx.scope_echo.search,
        page=1,
        page_size=50,
        eval_date=ctx.eval_date,
    )

    total_oh = sum(r["on_hand"] for r in recs)
    total_res = sum(r["reserved"] for r in recs)
    total_sell = sum(r["sellable"] for r in recs)
    total_inb = sum(r["in_transit"] + r["pending_po"] for r in recs)
    oos_c = sum(1 for r in recs if r["stock_risk"] == "OUT_OF_STOCK")
    low_c = sum(1 for r in recs if r["stock_risk"] == "LOW_STOCK")
    over_c = sum(1 for r in recs if r["stock_risk"] == "OVERSTOCK")

    filtered = list(recs)
    if stock_filter == "out_of_stock":
        filtered = [r for r in filtered if r["stock_risk"] == "OUT_OF_STOCK"]
    elif stock_filter == "low_stock":
        filtered = [r for r in filtered if r["stock_risk"] == "LOW_STOCK"]
    elif stock_filter == "overstock":
        filtered = [r for r in filtered if r["stock_risk"] == "OVERSTOCK"]
    elif stock_filter == "expiry_risk":
        filtered = [
            r
            for r in filtered
            if (r["expired_u"] + r["exp_today_u"] + r["near_7d_u"] + r["near_30d_u"]) > 0
        ]
    elif stock_filter == "untracked_expiry":
        filtered = [
            r
            for r in filtered
            if r["on_hand"] > 0 and r["untracked_units"] > 0
        ]

    risk_rank = {
        "OUT_OF_STOCK": 0,
        "LOW_STOCK": 1,
        "OVERSTOCK": 2,
        "NO_REORDER_POINT": 3,
        "HEALTHY": 4,
    }
    filtered.sort(
        key=lambda r: (
            0 if (r["expired_u"] + r["exp_today_u"]) > 0 else 1,
            risk_rank[r["stock_risk"]],
            -r["revenue_vnd"],
            r["product_name"].lower(),
        )
    )
    paged_raw, total_pages = _paginate(filtered, page, page_size)
    loc_pub = ctx.selected_loc_pub
    loc_name = ctx.scope_echo.location_name
    stock_items = [
        _to_stock_risk_item(r, location_id=loc_pub, location_name=loc_name)
        for r in paged_raw
    ]

    near_14d_lots_cnt = sum(
        1
        for lt in lots_resp.items
        if lt.days_until_expiry is not None and 0 <= lt.days_until_expiry <= 14
    )
    near_14d_units_sum = sum(
        int(lt.remaining_quantity)
        for lt in lots_resp.items
        if lt.days_until_expiry is not None and 0 <= lt.days_until_expiry <= 14
    )

    note_vi = (
        f"Số liệu tồn kho và hạn sử dụng được đánh giá tại ngày nghiệp vụ hiện tại "
        f"({_format_date_vi(ctx.eval_date)}, múi giờ Việt Nam), tách biệt với kỳ bán hàng "
        f"({ctx.scope_echo.period_label_vi})."
    )

    return AdvisorInventoryExpiryResponse(
        scope=ctx.scope_echo,
        inventory_as_of_note_vi=note_vi,
        total_on_hand_units=total_oh,
        total_reserved_units=total_res,
        total_sellable_units=total_sell,
        total_inbound_units=total_inb,
        out_of_stock_count=oos_c,
        low_stock_count=low_c,
        overstock_count=over_c,
        supplier_terms_configured_count=len(ctx.supplier_terms_by_prod),
        has_lot_data=lots_resp.has_any_lot_data,
        total_tracked_lot_units=lots_resp.total_tracked_lot_units,
        untracked_stock_units=lots_resp.untracked_stock_units,
        untracked_products_count=lots_resp.untracked_products_count,
        lot_coverage_pct=lots_resp.lot_coverage_pct,
        expiry_buckets=lots_resp.bucket_summary,
        near_14d_lots_count=near_14d_lots_cnt,
        near_14d_units=near_14d_units_sum,
        stock_filter=stock_filter,
        total_stock_items=len(filtered),
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        stock_items=stock_items,
        urgent_lots=lots_resp.items,
    )


def get_advisor_profitability(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    start_date: date | None = None,
    end_date: date | None = None,
    period_days: int = 30,
    compare_mode: MetricCompareMode = "previous_period",
    location_id: str | None = None,
    category: str | None = None,
    search: str | None = None,
    profit_filter: AdvisorProfitFilter = "all",
    page: int = 1,
    page_size: int = 20,
    _precomputed: tuple[_AdvisorContext, list[dict[str, Any]]] | None = None,
) -> AdvisorProfitabilityResponse:
    if not user_can_view_cost(current_user):
        raise RolePermissionDeniedError(
            "Bạn không có quyền xem giá vốn và phân tích lãi gộp (finance:view_cost)."
        )

    if _precomputed is not None:
        ctx, recs = _precomputed
    else:
        ctx, recs = _get_or_build_advisor_context_and_records(
            session,
            settings=settings,
            current_user=current_user,
            start_date=start_date,
            end_date=end_date,
            period_days=period_days,
            compare_mode=compare_mode,
            location_id=location_id,
            category=category,
            search=search,
        )

    total_net_rev = sum(r["revenue_vnd"] for r in recs)
    cov_rev = sum(r["cost_cov_rev"] for r in recs if r["period_gp"] is not None)
    uncov_rev = max(0, total_net_rev - cov_rev)
    has_any_gp = any(r["period_gp"] is not None for r in recs)
    total_cogs = sum(r["period_cogs"] for r in recs if r["period_cogs"] is not None) if has_any_gp else None
    total_gp = sum(r["period_gp"] for r in recs if r["period_gp"] is not None) if has_any_gp else None
    group_margin = _dec_pct(total_gp, cov_rev) if (total_gp is not None and cov_rev > 0) else None
    cov_pct = _dec_pct(cov_rev, total_net_rev) if total_net_rev > 0 else None

    # Previous period group margin (ratio of sums, NEVER mean of SKU margins!)
    p_cov = 0
    p_gp = 0
    for r in recs:
        pst = ctx.prev_slice.by_product.get(r["product_id"])
        if pst and pst.cogs is not None and pst.cost_covered_revenue > 0:
            p_cov += pst.cost_covered_revenue
            p_gp += pst.gross_profit if pst.gross_profit is not None else (pst.cost_covered_revenue - pst.cogs)
        elif pst and pst.revenue > 0 and pst.units_sold > 0 and r.get("product_cost_price") is not None:
            p_cov += pst.revenue
            p_gp += pst.revenue - _round_vnd_int(Decimal(r["product_cost_price"]) * Decimal(pst.units_sold))
    prev_group_margin = _dec_pct(p_gp, p_cov) if p_cov > 0 else None
    margin_delta_pp: float | None = None
    if group_margin is not None and prev_group_margin is not None:
        margin_delta_pp = float(
            (Decimal(str(group_margin)) - Decimal(str(prev_group_margin))).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
        )

    bases = {r["cost_basis_source"] for r in recs if r["period_gp"] is not None}
    if len(bases) > 1:
        basis_vi = _COST_BASIS_LABELS_VI["MIXED"]
    elif bases:
        basis_vi = _COST_BASIS_LABELS_VI.get(next(iter(bases)), "Theo giá gốc tham chiếu")
    else:
        basis_vi = _COST_BASIS_LABELS_VI["UNVERIFIED_MISSING_COST"]

    # Category profitability using exact ratio of sums!
    by_cat: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in recs:
        by_cat[r["category"]].append(r)

    cat_items: list[AdvisorCategoryProfitItem] = []
    for cname, cr_list in by_cat.items():
        c_rev = sum(x["revenue_vnd"] for x in cr_list)
        c_cov = sum(x["cost_cov_rev"] for x in cr_list if x["period_gp"] is not None)
        c_uncov = max(0, c_rev - c_cov)
        c_has = any(x["period_gp"] is not None for x in cr_list)
        c_cogs = sum(x["period_cogs"] for x in cr_list if x["period_cogs"] is not None) if c_has else None
        c_gp = sum(x["period_gp"] for x in cr_list if x["period_gp"] is not None) if c_has else None
        c_margin = _dec_pct(c_gp, c_cov) if (c_gp is not None and c_cov > 0) else None
        c_cov_pct = _dec_pct(c_cov, c_rev) if c_rev > 0 else None
        c_loss = sum(1 for x in cr_list if x["margin_band"] == "LOSS" and x["revenue_vnd"] > 0)
        cat_items.append(
            AdvisorCategoryProfitItem(
                category=cname,
                net_revenue_vnd=c_rev,
                cost_covered_revenue_vnd=c_cov,
                uncovered_revenue_vnd=c_uncov,
                cogs_vnd=c_cogs,
                gross_profit_vnd=c_gp,
                gross_margin_pct=c_margin,
                cost_coverage_pct=c_cov_pct,
                products_count=len(cr_list),
                loss_products_count=c_loss,
            )
        )
    cat_items.sort(key=lambda x: -(x.gross_profit_vnd if x.gross_profit_vnd is not None else -10**15))

    can_pie = (
        total_gp is not None
        and total_gp > 0
        and all((c.gross_profit_vnd or 0) >= 0 for c in cat_items)
    )

    loss_cnt = sum(1 for r in recs if r["margin_band"] == "LOSS" and r["revenue_vnd"] > 0)
    low_cnt = sum(1 for r in recs if r["margin_band"] == "LOW_MARGIN" and r["revenue_vnd"] > 0)
    miss_cnt = sum(1 for r in recs if r["margin_band"] == "MISSING_COST")

    filtered = list(recs)
    if profit_filter == "loss":
        filtered = [r for r in filtered if r["margin_band"] == "LOSS"]
    elif profit_filter == "low_margin":
        filtered = [r for r in filtered if r["margin_band"] == "LOW_MARGIN"]
    elif profit_filter == "healthy":
        filtered = [r for r in filtered if r["margin_band"] in ("HEALTHY_MARGIN", "HIGH_MARGIN")]
    elif profit_filter == "missing_cost":
        filtered = [r for r in filtered if r["margin_band"] == "MISSING_COST"]

    # Sort: losses first when filtering loss/all, or highest gross profit
    if profit_filter in ("loss", "low_margin"):
        filtered.sort(
            key=lambda r: (
                r["period_gp"] if r["period_gp"] is not None else 10**15,
                r["product_name"].lower(),
            )
        )
    else:
        filtered.sort(
            key=lambda r: (
                -(r["period_gp"] if r["period_gp"] is not None else -10**15),
                -r["revenue_vnd"],
                r["product_name"].lower(),
            )
        )

    paged_raw, total_pages = _paginate(filtered, page, page_size)
    offset = (page - 1) * page_size
    paged_items = [_to_profit_product_item(r, rank=offset + idx + 1) for idx, r in enumerate(paged_raw)]

    # Signed bar chart: top 6 profit contributors + up to 4 worst loss/thin products
    with_gp = [r for r in recs if r["period_gp"] is not None and r["revenue_vnd"] > 0]
    pos_top = sorted([r for r in with_gp if (r["period_gp"] or 0) >= 0], key=lambda r: -(r["period_gp"] or 0))[:6]
    neg_top = sorted([r for r in with_gp if (r["period_gp"] or 0) < 0], key=lambda r: (r["period_gp"] or 0))[:4]
    signed_combined = neg_top + pos_top
    top_signed = [_to_profit_product_item(r, rank=idx + 1) for idx, r in enumerate(signed_combined)]

    return AdvisorProfitabilityResponse(
        scope=ctx.scope_echo,
        profit_filter=profit_filter,
        accounting_boundary_note_vi=(
            "Chỉ số trình bày là Lãi gộp trong kỳ (Doanh thu thuần có giá vốn − Giá vốn tương ứng), "
            "phân biệt với Biên tham chiếu danh mục theo giá hiện hành và KHÔNG phải lợi nhuận ròng "
            "(chưa trừ chi phí mặt bằng, nhân sự, vận hành, thuế)."
        ),
        total_net_revenue_vnd=total_net_rev,
        cost_covered_revenue_vnd=cov_rev,
        uncovered_revenue_vnd=uncov_rev,
        total_cogs_vnd=total_cogs,
        total_gross_profit_vnd=total_gp,
        group_gross_margin_pct=group_margin,
        previous_group_gross_margin_pct=prev_group_margin,
        margin_delta_pp=margin_delta_pp,
        cost_coverage_pct=cov_pct,
        cost_basis_label_vi=basis_vi,
        loss_products_count=loss_cnt,
        low_margin_products_count=low_cnt,
        missing_cost_products_count=miss_cnt,
        can_use_profit_share_pie=can_pie,
        category_profitability=cat_items,
        top_signed_products=top_signed,
        total_items=len(filtered),
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        items=paged_items,
    )


def get_advisor_actions(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    start_date: date | None = None,
    end_date: date | None = None,
    period_days: int = 30,
    compare_mode: MetricCompareMode = "previous_period",
    location_id: str | None = None,
    category: str | None = None,
    search: str | None = None,
    action_code: str = "ALL",
    priority: str = "ALL",
    page: int = 1,
    page_size: int = 20,
    _precomputed: tuple[_AdvisorContext, list[dict[str, Any]]] | None = None,
) -> AdvisorActionsResponse:
    if _precomputed is not None:
        ctx, recs = _precomputed
    else:
        ctx, recs = _get_or_build_advisor_context_and_records(
            session,
            settings=settings,
            current_user=current_user,
            start_date=start_date,
            end_date=end_date,
            period_days=period_days,
            compare_mode=compare_mode,
            location_id=location_id,
            category=category,
            search=search,
        )
    all_actions: list[AdvisorActionItem] = [r["action"] for r in recs]

    counts_code: dict[AdvisorActionCode, int] = {k: 0 for k in ACTION_LABELS_VI}
    counts_prio: dict[AdvisorPriorityLevel, int] = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for a in all_actions:
        counts_code[a.action_code] += 1
        counts_prio[a.priority_level] += 1

    filtered = all_actions
    if action_code and action_code != "ALL":
        filtered = [a for a in filtered if a.action_code == action_code]
    if priority and priority != "ALL":
        filtered = [a for a in filtered if a.priority_level == priority]

    prio_ord = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    filtered.sort(key=lambda a: (prio_ord[a.priority_level], -a.priority_score, a.product_name.lower()))
    paged, total_pages = _paginate(filtered, page, page_size)

    return AdvisorActionsResponse(
        scope=ctx.scope_echo,
        action_filter=action_code or "ALL",
        priority_filter=priority or "ALL",
        total_actions=len(filtered),
        counts_by_code=counts_code,
        counts_by_priority=counts_prio,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        items=paged,
    )


def get_advisor_item_detail(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    product_id: str,
    start_date: date | None = None,
    end_date: date | None = None,
    period_days: int = 30,
    compare_mode: MetricCompareMode = "previous_period",
    location_id: str | None = None,
    _precomputed: tuple[_AdvisorContext, list[dict[str, Any]]] | None = None,
) -> AdvisorItemDetailResponse:
    target_pid = product_id.strip()
    # Keep full-scope totals (revenue, distinct orders, catalog tier thresholds) so
    # item revenue_share_pct and order_penetration_pct match the Sales & Trends table 100%!
    if _precomputed is not None:
        ctx, recs = _precomputed
    else:
        ctx, recs = _get_or_build_advisor_context_and_records(
            session,
            settings=settings,
            current_user=current_user,
            start_date=start_date,
            end_date=end_date,
            period_days=period_days,
            compare_mode=compare_mode,
            location_id=location_id,
        )
    rec = next(
        (r for r in recs if r["product_id"].lower() == target_pid.lower()),
        None,
    )
    if rec is None:
        raise StockNotFoundError("Không tìm thấy mặt hàng này trong phạm vi phân quyền.")

    cur_d_rev, cur_d_ord, cur_d_units = _query_single_product_daily_series(
        session,
        ctx=ctx,
        source=ctx.metric_source,
        use_silver=ctx.use_silver,
        product_id=rec["product_id"],
        start_date=ctx.cur_start,
        end_date=ctx.cur_end,
    )
    if (
        ctx.compare_mode != "none"
        and ctx.prev_start is not None
        and ctx.prev_end is not None
        and ctx.comparison_status != "NO_COMPARISON_DATA"
    ):
        prev_d_rev, prev_d_ord, _prev_d_u = _query_single_product_daily_series(
            session,
            ctx=ctx,
            source=ctx.metric_source,
            use_silver=ctx.use_silver,
            product_id=rec["product_id"],
            start_date=ctx.prev_start,
            end_date=ctx.prev_end,
        )
    else:
        prev_d_rev, prev_d_ord = {}, {}

    trend_points, _ = _build_trend_series(
        ctx,
        grain="day",
        daily_rev=cur_d_rev,
        daily_ord=cur_d_ord,
        daily_units=cur_d_units,
        observed_dates=set(cur_d_rev.keys()),
        prev_daily_rev=prev_d_rev,
        prev_daily_ord=prev_d_ord,
        include_forecast=False,
    )

    lots_resp = list_inventory_lots(
        session,
        settings=settings,
        current_user=current_user,
        location_id=ctx.selected_loc_pub,
        product_id=rec["product_id"],
        page=1,
        page_size=50,
        eval_date=ctx.eval_date,
    )

    loc_q = f"&location_id={ctx.selected_loc_pub}" if ctx.selected_loc_pub else ""
    date_q = (
        f"&start_date={ctx.cur_start.isoformat()}&end_date={ctx.cur_end.isoformat()}"
        if ctx.cur_start and ctx.cur_end
        else ""
    )
    cross_links = {
        "products": f"/products?q={rec['product_id']}",
        "inventory": f"/inventory?q={rec['product_id']}{loc_q}",
        "decisions": f"/decisions",
        "reports": f"/reports?product_id={rec['product_id']}{loc_q}{date_q}",
        "assistant": f"/assistant",
    }

    return AdvisorItemDetailResponse(
        scope=ctx.scope_echo,
        sales=_to_sales_product_item(rec, rank=1, can_view_cost=ctx.can_view_cost),
        daily_trend=trend_points,
        stock=(
            _to_stock_risk_item(
                rec,
                location_id=ctx.selected_loc_pub,
                location_name=ctx.scope_echo.location_name,
            )
            if rec["has_stock_record"]
            else None
        ),
        lots=lots_resp.items,
        profitability=_to_profit_product_item(rec, rank=1) if ctx.can_view_cost else None,
        recommendation=rec["action"],
        cross_links=cross_links,
    )


def handoff_advisor_action_to_proposal(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: AdvisorActionHandoffRequest,
) -> AdvisorActionHandoffResponse:
    """Create a DRAFT DecisionProposal idempotently from an Advisor action (never auto-executes!)."""
    if not current_user.is_admin and "decisions:propose" not in current_user.permissions:
        raise RolePermissionDeniedError(
            "Tài khoản của bạn chưa có quyền lập đề xuất quyết định (decisions:propose)."
        )

    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    idem_target_key = f"advisor:{payload.idempotency_key.strip()}"[:160]

    existing = session.scalar(
        select(DecisionProposal).where(
            DecisionProposal.source_namespace == ns,
            DecisionProposal.source_alert_target_key == idem_target_key,
        )
    )
    if existing is not None:
        return AdvisorActionHandoffResponse(
            replayed=True,
            proposal_id=existing.public_id,
            proposal_code=existing.proposal_code,
            proposal_status=existing.status,
            title=existing.title,
            decisions_href=f"/decisions?proposal_id={existing.public_id}",
            note_vi="Đề xuất tương ứng đã được tạo trước đó (chống gửi trùng lặp).",
        )

    # Recompute item detail to ensure fresh snapshot, scope check & non-fabricated evidence
    detail = get_advisor_item_detail(
        session,
        settings=settings,
        current_user=current_user,
        product_id=payload.product_id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        period_days=payload.period_days,
        location_id=payload.location_id,
    )
    action = detail.recommendation
    title = f"[Cố vấn] {action.action_label_vi}: {action.product_name}"[:155]
    summary_parts = [
        action.summary_reason_vi,
        f"Phạm vi: {detail.scope.location_name} | Kỳ: {detail.scope.period_label_vi}.",
    ]
    if action.conflict_notes_vi:
        summary_parts.append("Xung đột cần lưu ý: " + " ".join(action.conflict_notes_vi))
    if payload.note:
        summary_parts.append(f"Ghi chú quản lý: {payload.note}")

    steps = [action.next_step_vi]
    if action.missing_inputs_vi:
        steps.append("Kiểm tra bổ sung: " + "; ".join(action.missing_inputs_vi[:2]))

    req = CreateDecisionProposalRequest(
        title=title,
        summary=" ".join(summary_parts)[:980],
        proposal_type=action.handoff_proposal_type,
        scope_filters=DecisionScopeFilters(
            location_id=detail.scope.location_id,
            category=action.category,
            external_product_id=action.product_id,
            window_days=30 if payload.period_days >= 21 else (14 if payload.period_days >= 10 else 7),
        ),
        source_alert_target_key=idem_target_key,
        impact_hint=action.priority_score,
        urgency_hint=action.priority_score,
        action_summary_vi=action.next_step_vi[:490],
        action_steps_vi=steps,
        submit_immediately=False,
        proposed_purchase_quantity=None,
    )
    created = create_decision_proposal(
        settings=settings,
        current_user=current_user,
        payload=req,
    )
    return AdvisorActionHandoffResponse(
        replayed=False,
        proposal_id=created.proposal.proposal_id,
        proposal_code=created.proposal.proposal_code,
        proposal_status=created.proposal.status,
        title=created.proposal.title,
        decisions_href=f"/decisions?proposal_id={created.proposal.proposal_id}",
        note_vi="Đã tạo bản nháp đề xuất chờ rà soát và phê duyệt trong mục Hỗ trợ quyết định.",
    )


def export_advisor_csv(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    tab: Literal["sales", "inventory", "profit", "actions"],
    start_date: date | None = None,
    end_date: date | None = None,
    period_days: int = 30,
    compare_mode: MetricCompareMode = "previous_period",
    location_id: str | None = None,
    category: str | None = None,
    search: str | None = None,
) -> tuple[str, bytes]:
    """Export active Advisor tab as formula-safe UTF-8-BOM CSV respecting RBAC & finance:view_cost."""
    if tab == "profit" and not user_can_view_cost(current_user):
        raise RolePermissionDeniedError(
            "Không có quyền xuất tệp lợi nhuận gộp khi thiếu quyền xem giá vốn."
        )

    buf = io.StringIO()
    writer = csv.writer(buf)

    if tab == "sales":
        data = get_advisor_sales_trend(
            session,
            settings=settings,
            current_user=current_user,
            start_date=start_date,
            end_date=end_date,
            period_days=period_days,
            compare_mode=compare_mode,
            location_id=location_id,
            category=category,
            search=search,
            page=1,
            page_size=2000,
        )
        headers = [
            "Hạng",
            "Mã hàng",
            "Tên mặt hàng",
            "Danh mục",
            "Đơn vị",
            "Nhóm sức bán",
            "Doanh thu (VND)",
            "Sản lượng",
            "Số đơn có hàng",
            "Tỷ trọng DT (%)",
            "Tỷ lệ đơn có hàng (%)",
            "Tăng trưởng (%)",
            "Tồn hiện tại",
        ]
        if data.scope.cost_visibility == "VISIBLE":
            headers.extend(["Lãi gộp kỳ (VND)", "Biên lãi gộp (%)"])
        writer.writerow(headers)
        for it in data.items:
            row = [
                it.rank,
                it.product_id,
                it.product_name,
                it.category,
                it.unit or "",
                it.sales_tier_label_vi,
                it.revenue_vnd,
                it.units_sold,
                it.distinct_orders,
                it.revenue_share_pct if it.revenue_share_pct is not None else "",
                it.order_penetration_pct if it.order_penetration_pct is not None else "",
                it.revenue_growth_pct if it.revenue_growth_pct is not None else "",
                it.on_hand_quantity if it.on_hand_quantity is not None else "",
            ]
            if data.scope.cost_visibility == "VISIBLE":
                row.extend(
                    [
                        it.period_gross_profit_vnd if it.period_gross_profit_vnd is not None else "",
                        it.period_gross_margin_pct if it.period_gross_margin_pct is not None else "",
                    ]
                )
            writer.writerow([_safe_csv_cell(x) for x in row])
        filename = f"co_van_suc_ban_{data.scope.inventory_as_of_date.isoformat()}.csv"

    elif tab == "inventory":
        data = get_advisor_inventory_expiry(
            session,
            settings=settings,
            current_user=current_user,
            start_date=start_date,
            end_date=end_date,
            period_days=period_days,
            location_id=location_id,
            category=category,
            search=search,
            page=1,
            page_size=2000,
        )
        writer.writerow(
            [
                "Mã hàng",
                "Tên mặt hàng",
                "Danh mục",
                "Đơn vị",
                "Chi nhánh / Phạm vi",
                "Tồn tổng",
                "Giữ chỗ",
                "Khả dụng",
                "Đang về",
                "Ngưỡng đặt hàng",
                "Nhịp bán/ngày",
                "Ước lượng đủ bán (ngày)",
                "Trạng thái tồn",
                "Đã gắn lô",
                "Chưa gắn lô",
                "Quá hạn",
                "Cận hạn ≤7 ngày",
                "Cận hạn 8–30 ngày",
            ]
        )
        for it in data.stock_items:
            writer.writerow(
                [
                    _safe_csv_cell(x)
                    for x in [
                        it.product_id,
                        it.product_name,
                        it.category,
                        it.unit or "",
                        it.location_name,
                        it.on_hand_quantity,
                        it.reserved_quantity,
                        it.sellable_quantity,
                        it.inbound_in_transit_quantity + it.pending_po_inbound_quantity,
                        it.reorder_level if it.reorder_level is not None else "",
                        it.historical_daily_velocity,
                        it.estimated_days_of_cover if it.estimated_days_of_cover is not None else "",
                        it.stock_risk_label_vi,
                        it.tracked_lot_units,
                        it.untracked_stock_units,
                        it.expired_units,
                        it.near_expiry_7d_units,
                        it.near_expiry_30d_units,
                    ]
                ]
            )
        filename = f"co_van_ton_kho_han_dung_{data.scope.inventory_as_of_date.isoformat()}.csv"

    elif tab == "profit":
        data = get_advisor_profitability(
            session,
            settings=settings,
            current_user=current_user,
            start_date=start_date,
            end_date=end_date,
            period_days=period_days,
            compare_mode=compare_mode,
            location_id=location_id,
            category=category,
            search=search,
            page=1,
            page_size=2000,
        )
        writer.writerow(
            [
                "Hạng",
                "Mã hàng",
                "Tên mặt hàng",
                "Danh mục",
                "Doanh thu thuần (VND)",
                "Doanh thu có giá vốn (VND)",
                "Giá vốn (VND)",
                "Lãi gộp kỳ (VND)",
                "Biên lãi gộp (%)",
                "Biến động biên (điểm %)",
                "Biên tham chiếu danh mục (%)",
                "Phân nhóm biên",
                "Nguồn giá vốn",
            ]
        )
        for it in data.items:
            writer.writerow(
                [
                    _safe_csv_cell(x)
                    for x in [
                        it.rank,
                        it.product_id,
                        it.product_name,
                        it.category,
                        it.period_net_revenue_vnd,
                        it.period_cost_covered_revenue_vnd,
                        it.period_cogs_vnd if it.period_cogs_vnd is not None else "",
                        it.period_gross_profit_vnd if it.period_gross_profit_vnd is not None else "",
                        it.period_gross_margin_pct if it.period_gross_margin_pct is not None else "",
                        it.margin_delta_pp if it.margin_delta_pp is not None else "",
                        it.reference_margin_pct if it.reference_margin_pct is not None else "",
                        it.margin_band_label_vi,
                        it.cost_basis_label_vi,
                    ]
                ]
            )
        filename = f"co_van_lai_gop_{data.scope.inventory_as_of_date.isoformat()}.csv"

    else:
        data = get_advisor_actions(
            session,
            settings=settings,
            current_user=current_user,
            start_date=start_date,
            end_date=end_date,
            period_days=period_days,
            compare_mode=compare_mode,
            location_id=location_id,
            category=category,
            search=search,
            page=1,
            page_size=2000,
        )
        writer.writerow(
            [
                "Mức ưu tiên",
                "Điểm ưu tiên (không phải xác suất)",
                "Hành động gợi ý",
                "Mã hàng",
                "Tên mặt hàng",
                "Danh mục",
                "Chi nhánh / Phạm vi",
                "Lý do ngắn",
                "Xung đột cần lưu ý",
                "Dữ liệu còn thiếu",
                "Bước tiếp theo",
            ]
        )
        for it in data.items:
            writer.writerow(
                [
                    _safe_csv_cell(x)
                    for x in [
                        it.priority_level,
                        it.priority_score,
                        it.action_label_vi,
                        it.product_id,
                        it.product_name,
                        it.category,
                        it.location_name,
                        it.summary_reason_vi,
                        " | ".join(it.conflict_notes_vi),
                        " | ".join(it.missing_inputs_vi),
                        it.next_step_vi,
                    ]
                ]
            )
        filename = f"co_van_viec_nen_lam_{data.scope.inventory_as_of_date.isoformat()}.csv"

    return filename, ("\ufeff" + buf.getvalue()).encode("utf-8")
