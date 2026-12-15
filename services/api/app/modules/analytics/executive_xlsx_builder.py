"""Executive multi-sheet management Excel workbook builder using XlsxWriter.

Generates a presentation-ready management workbook (report_type="executive_overview")
aligned 1-to-1 with the Dashboard's applied filters, RBAC permissions, and branch scope.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import io
import math
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session
import xlsxwriter
from xlsxwriter.utility import xl_col_to_name

from app.core.config import Settings
from app.core.errors import InvalidReportFilterError
from app.data_pipeline.schemas import DataClassification
from app.db.session import session_scope
from app.modules.advisor.service import (
    _get_or_build_advisor_context_and_records,
    get_advisor_overview,
)
from app.modules.analytics.repository import (
    AnalyticsDataRepository,
    repository_has_direct_location_ids,
    resolve_analytics_repository,
)
from app.modules.analytics.reports_schemas import (
    ReportAvailableFilters,
    ReportColumnMeta,
    ReportExecutiveOverviewRow,
    ReportFilterState,
    ReportPagination,
    ReportPreviewResponse,
    ReportSourceLayer,
    ReportSummaryMetrics,
)
from app.modules.analytics.schemas import BusinessAnalyticsResponse, DateRange
from app.modules.analytics.xlsx_writer import sanitize_xlsx_text_cell
from app.modules.auth.schemas import AuthUserPublic
from app.modules.metrics.registry import (
    METRIC_REGISTRY_VERSION,
    compute_average_order_value_int,
)
from app.modules.metrics.schemas import MetricGrain, MetricQueryFilters, MetricQueryRequest
from app.modules.metrics.service import execute_metric_query
from app.modules.organization.access import (
    resolve_user_location_scope,
)
from app.modules.organization.service import compute_branch_performance

_VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
MAX_EXECUTIVE_PRODUCT_ROWS = 5_000

# Brand Palette (consistent with DESIGN.md: Navy / Cobalt / Teal / Slate)
_NAVY = "#102A43"
_NAVY_SUB = "#1E3A5F"
_COBALT = "#2457D6"
_COBALT_SOFT = "#EBF2FF"
_TEAL = "#0F766E"
_TEAL_SOFT = "#E6F4F1"
_SLATE_BG = "#F8FAFC"
_BORDER = "#CBD5E1"
_BORDER_DARK = "#94A3B8"
_TEXT_MAIN = "#0F172A"
_TEXT_MUTED = "#475569"
_GREEN_TXT = "#047857"
_GREEN_BG = "#ECFDF5"
_RED_TXT = "#B91C1C"
_RED_BG = "#FEF2F2"
_AMBER_TXT = "#B45309"
_AMBER_BG = "#FFFBEB"


@dataclass
class ExecutiveTrendRow:
    label: str
    bucket_start: date
    bucket_end: date
    is_daily_date: bool
    revenue: int
    orders_count: int
    units_sold: int
    aov: int | None
    comparison_revenue: int | None = None
    delta_revenue: int | None = None
    pct_change_ratio: float | None = None


@dataclass
class ExecutiveProductRow:
    rank: int
    product_id: str
    product_name: str
    category: str
    revenue: int
    units_sold: int
    distinct_orders: int | None
    revenue_share_ratio: float
    growth_ratio: float | None
    sales_tier_label: str
    cost_covered_revenue: int | None = None
    cogs: int | None = None
    gross_profit: int | None = None
    gross_margin_ratio: float | None = None


@dataclass
class ExecutiveCategoryRow:
    category: str
    revenue: int
    units_sold: int
    orders_count: int
    product_count: int
    revenue_share_ratio: float
    cost_covered_revenue: int | None = None
    cogs: int | None = None
    gross_profit: int | None = None
    gross_margin_ratio: float | None = None


@dataclass
class ExecutiveBranchRow:
    rank: int | None
    location_code: str
    location_name: str
    location_type: str
    revenue: int
    orders_count: int
    units_sold: int
    aov: int | None
    share_ratio: float
    growth_ratio: float | None = None
    cost_covered_revenue: int | None = None
    cogs: int | None = None
    gross_profit: int | None = None
    gross_margin_ratio: float | None = None
    is_unknown: bool = False


@dataclass
class ExecutiveInventoryRow:
    product_id: str
    product_name: str
    category: str
    location_name: str
    on_hand: int
    sellable: int
    reorder_level: int | None
    daily_velocity: float
    days_of_cover: float | None
    earliest_expiry: date | None
    days_until_expiry: int | None
    near_30d_or_expired_units: int
    status_label: str


@dataclass
class ExecutiveActionRow:
    priority_label: str
    priority_level: str
    action_label: str
    product_id: str
    product_name: str
    category: str
    location_name: str
    reason_and_evidence: str
    next_step: str
    missing_inputs: str


@dataclass
class ExecutiveReportBundle:
    report_title: str
    currency: str
    data_classification: DataClassification
    is_demo: bool
    source_layer: ReportSourceLayer
    source_name: str
    updated_at: datetime | None
    generated_at_vn: datetime
    snapshot_token: str
    snapshot_label: str
    filters: ReportFilterState
    available_filters: ReportAvailableFilters
    effective_period: DateRange | None
    comparison_period: DateRange | None
    grain: MetricGrain
    can_view_cost: bool
    can_view_org: bool
    can_view_inventory: bool
    location_label: str
    # Headline KPIs
    total_revenue: int
    total_orders: int
    total_units: int
    aov: int | None
    previous_revenue: int | None
    revenue_delta_vnd: int | None
    revenue_growth_ratio: float | None
    previous_orders: int | None
    orders_growth_ratio: float | None
    total_cogs: int | None
    total_gross_profit: int | None
    cost_covered_revenue: int | None
    gross_margin_ratio: float | None
    margin_delta_pp: float | None
    cost_coverage_ratio: float | None
    cost_basis_label_vi: str | None
    # Sections
    trend_rows: list[ExecutiveTrendRow] = field(default_factory=list)
    product_rows: list[ExecutiveProductRow] = field(default_factory=list)
    category_rows: list[ExecutiveCategoryRow] = field(default_factory=list)
    branch_applicable: bool = False
    branch_reason_vi: str = ""
    branch_coverage_pct: float = 0.0
    branch_rows: list[ExecutiveBranchRow] = field(default_factory=list)
    inventory_as_of_date: date | None = None
    expiry_eval_date: date | None = None
    has_stock_data: bool = False
    has_lot_data: bool = False
    inventory_rows: list[ExecutiveInventoryRow] = field(default_factory=list)
    action_rows: list[ExecutiveActionRow] = field(default_factory=list)
    opportunities_vi: list[str] = field(default_factory=list)
    risks_vi: list[str] = field(default_factory=list)
    honesty_notes_vi: list[str] = field(default_factory=list)
    preview_rows: list[ReportExecutiveOverviewRow] = field(default_factory=list)


def _fmt_date_vi(d: date | None) -> str:
    return d.strftime("%d/%m/%Y") if d is not None else "—"


def _fmt_vnd(v: int | None) -> str:
    if v is None:
        return "Chưa đủ dữ liệu"
    return f"{v:,}".replace(",", ".") + " ₫"


def _fmt_pct_ratio(r: float | None, *, signed: bool = False) -> str:
    if r is None or not math.isfinite(r):
        return "—"
    pct = r * 100.0
    sign = "+" if signed and pct > 0 else ""
    return f"{sign}{pct:.1f}%".replace(".", ",")


def _safe_ratio(num: int | float | None, den: int | float | None) -> float | None:
    if num is None or den is None or den <= 0:
        return None
    val = (Decimal(str(num)) / Decimal(str(den))).quantize(
        Decimal("0.0001"), rounding=ROUND_HALF_UP
    )
    return float(val)


def _compute_growth_ratio(cur: int, prev: int | None) -> float | None:
    if prev is None or prev <= 0:
        return None
    val = ((Decimal(cur) - Decimal(prev)) / Decimal(prev)).quantize(
        Decimal("0.0001"), rounding=ROUND_HALF_UP
    )
    return float(val)


def _estimate_wrap_height(texts: list[str], col_widths: list[int], base: float = 20.0) -> float:
    max_lines = 1
    for txt, width in zip(texts, col_widths):
        if not txt:
            continue
        usable = max(width - 3, 10)
        lines = 0
        for part in str(txt).splitlines() or [""]:
            lines += max(1, math.ceil(len(part) / usable))
        if lines > max_lines:
            max_lines = lines
    return min(96.0, max(base, 14.5 * max_lines + 6.0))


def gather_executive_report_bundle(
    settings: Settings,
    *,
    filters: ReportFilterState,
    current_user: AuthUserPublic | None,
    analytics_repository: AnalyticsDataRepository | None = None,
    db_session: Session | None = None,
    allowed_channels: tuple[str, ...] | None = None,
    allowed_location_ids: tuple[str, ...] | None = None,
) -> ExecutiveReportBundle:
    """Gather all executive workbook data in one coherent, permission-safe pass."""
    perms = set(current_user.permissions) if current_user else set()
    is_admin = bool(current_user and current_user.is_admin)
    can_view_cost = is_admin or ("finance:view_cost" in perms)
    can_view_org = is_admin or ("org:view" in perms)
    can_view_inventory = is_admin or ("inventory:view" in perms)

    repo = analytics_repository or resolve_analytics_repository(settings)
    has_direct_loc = repository_has_direct_location_ids(repo)
    grain: MetricGrain = filters.grain if filters.grain in ("week", "month") else "day"

    # 1. Business Analytics Overview (exact same source as Dashboard)
    ba: BusinessAnalyticsResponse = repo.get_business_analytics(
        start_date=filters.start_date,
        end_date=filters.end_date,
        category=filters.category,
        product_id=filters.product_id,
        channel=filters.channel,
        location_id=filters.location_id if has_direct_loc else None,
        allowed_channels=allowed_channels if not has_direct_loc else None,
        allowed_location_ids=allowed_location_ids if has_direct_loc else None,
    )

    if len(ba.product_breakdown) > MAX_EXECUTIVE_PRODUCT_ROWS:
        raise InvalidReportFilterError(
            f"Phạm vi lọc có {len(ba.product_breakdown):,} mặt hàng, vượt quá giới hạn xuất an toàn "
            f"{MAX_EXECUTIVE_PRODUCT_ROWS:,} dòng. Vui lòng thu hẹp kỳ ngày, chi nhánh hoặc nhóm hàng."
        )

    # 2. Semantic Metric Query (exact KPI & Trend parity with Dashboard!)
    mq_req = MetricQueryRequest(
        metric_ids=["gross_revenue", "distinct_orders", "units_sold", "average_order_value"],
        grain=grain,
        filters=MetricQueryFilters(
            start_date=filters.start_date,
            end_date=filters.end_date,
            category=filters.category,
            product_id=filters.product_id,
            channel=filters.channel,
            location_id=filters.location_id,
        ),
        compare_mode=filters.compare_mode,
        fill_missing_days=(grain == "day"),
    )
    mq = execute_metric_query(
        repo,
        mq_req,
        allowed_channels=allowed_channels,
        allowed_location_ids=allowed_location_ids,
    )

    rev_metric = mq.metrics.get("gross_revenue")
    ord_metric = mq.metrics.get("distinct_orders")
    unit_metric = mq.metrics.get("units_sold")
    aov_metric = mq.metrics.get("average_order_value")

    total_revenue = int(rev_metric.value) if (rev_metric and rev_metric.value is not None) else int(ba.total_revenue)
    total_orders = int(ord_metric.value) if (ord_metric and ord_metric.value is not None) else int(ba.total_orders)
    total_units = int(unit_metric.value) if (unit_metric and unit_metric.value is not None) else int(ba.total_units_sold)
    aov = (
        int(aov_metric.value)
        if (aov_metric and aov_metric.value is not None)
        else (compute_average_order_value_int(total_revenue, total_orders) if total_orders > 0 else None)
    )

    rev_comp = rev_metric.comparison if rev_metric else None
    ord_comp = ord_metric.comparison if ord_metric else None
    previous_revenue = (
        int(rev_comp.previous_value)
        if (rev_comp and rev_comp.previous_value is not None)
        else None
    )
    revenue_delta_vnd = (
        int(rev_comp.delta)
        if (rev_comp and rev_comp.delta is not None)
        else ((total_revenue - previous_revenue) if previous_revenue is not None else None)
    )
    revenue_growth_ratio = (
        round(float(rev_comp.pct_change) / 100.0, 4)
        if (rev_comp and rev_comp.pct_change is not None)
        else _compute_growth_ratio(total_revenue, previous_revenue)
    )
    previous_orders = (
        int(ord_comp.previous_value)
        if (ord_comp and ord_comp.previous_value is not None)
        else None
    )
    orders_growth_ratio = (
        round(float(ord_comp.pct_change) / 100.0, 4)
        if (ord_comp and ord_comp.pct_change is not None)
        else _compute_growth_ratio(total_orders, previous_orders)
    )

    effective_period = mq.resolved_period or ba.available_date_range
    comparison_period = rev_comp.comparison_period if rev_comp is not None else None

    # Build Trend rows from Semantic Metrics series (exact parity with Dashboard chart)
    trend_rows: list[ExecutiveTrendRow] = []
    comp_series = mq.comparison_series or []
    for idx, pt in enumerate(mq.series):
        r_val = int(pt.values.get("gross_revenue") or 0)
        o_val = int(pt.values.get("distinct_orders") or 0)
        u_val = int(pt.values.get("units_sold") or 0)
        a_val = compute_average_order_value_int(r_val, o_val) if o_val > 0 else None
        c_rev: int | None = None
        c_delta: int | None = None
        c_pct: float | None = None
        if filters.compare_mode != "none" and idx < len(comp_series):
            c_raw = comp_series[idx].values.get("gross_revenue")
            if c_raw is not None:
                c_rev = int(c_raw)
                c_delta = r_val - c_rev
                c_pct = _compute_growth_ratio(r_val, c_rev)
        if grain == "day":
            lbl = pt.bucket_start.strftime("%d/%m/%Y")
        elif grain == "week":
            lbl = f"Tuần {pt.bucket_start.strftime('%d/%m')}–{pt.bucket_end.strftime('%d/%m/%Y')}"
        else:
            lbl = pt.bucket_start.strftime("Tháng %m/%Y")
        trend_rows.append(
            ExecutiveTrendRow(
                label=lbl,
                bucket_start=pt.bucket_start,
                bucket_end=pt.bucket_end,
                is_daily_date=(grain == "day"),
                revenue=r_val,
                orders_count=o_val,
                units_sold=u_val,
                aov=a_val,
                comparison_revenue=c_rev,
                delta_revenue=c_delta,
                pct_change_ratio=c_pct,
            )
        )

    # 3. Enrich from Business Advisor (cost-gated profit, product tiers, inventory/lots, priority actions)
    advisor_ctx = None
    advisor_recs: list[dict[str, Any]] = []
    advisor_overview = None
    advisor_fp = "no_db"

    def _load_advisor(session: Session) -> None:
        nonlocal advisor_ctx, advisor_recs, advisor_overview, advisor_fp
        if current_user is None:
            return
        eff_days = 30
        if effective_period is not None:
            eff_days = max(1, min(365, (effective_period.end_date - effective_period.start_date).days + 1))
        advisor_ctx, advisor_recs = _get_or_build_advisor_context_and_records(
            session,
            settings=settings,
            current_user=current_user,
            start_date=filters.start_date or (effective_period.start_date if effective_period else None),
            end_date=filters.end_date or (effective_period.end_date if effective_period else None),
            period_days=eff_days,
            compare_mode=filters.compare_mode,
            location_id=filters.location_id,
            category=filters.category,
            channel=filters.channel,
            product_id=filters.product_id,
        )
        advisor_overview = get_advisor_overview(
            session,
            settings=settings,
            current_user=current_user,
            start_date=filters.start_date or (effective_period.start_date if effective_period else None),
            end_date=filters.end_date or (effective_period.end_date if effective_period else None),
            period_days=eff_days,
            compare_mode=filters.compare_mode,
            location_id=filters.location_id,
            category=filters.category,
            channel=filters.channel,
            product_id=filters.product_id,
            _precomputed=(advisor_ctx, advisor_recs),
        )
        advisor_fp = f"{advisor_ctx.snapshot_id}|{advisor_ctx.lot_state_fingerprint}"

    if settings.database_url.strip() and current_user is not None:
        try:
            if db_session is not None:
                _load_advisor(db_session)
            else:
                with session_scope(settings) as sess:
                    _load_advisor(sess)
        except Exception:
            # Non-fatal if DB unavailable in pure CSV test mode
            pass

    rec_by_pid: dict[str, dict[str, Any]] = {
        str(r["product_id"]): r for r in advisor_recs
    }

    # Cost-gated summary metrics
    total_cogs: int | None = None
    total_gross_profit: int | None = None
    cost_covered_revenue: int | None = None
    gross_margin_ratio: float | None = None
    margin_delta_pp: float | None = None
    cost_coverage_ratio: float | None = None
    cost_basis_label_vi: str | None = None

    if can_view_cost:
        if advisor_overview is not None and advisor_overview.total_gross_profit_vnd is not None:
            total_gross_profit = int(advisor_overview.total_gross_profit_vnd)
            cov_sum = sum(int(r["cost_cov_rev"]) for r in advisor_recs if r["period_gp"] is not None)
            cogs_sum = sum(int(r["period_cogs"]) for r in advisor_recs if r["period_cogs"] is not None)
            cost_covered_revenue = cov_sum if cov_sum > 0 else None
            total_cogs = cogs_sum if cov_sum > 0 else None
            gross_margin_ratio = (
                round(float(advisor_overview.gross_margin_pct) / 100.0, 4)
                if advisor_overview.gross_margin_pct is not None
                else _safe_ratio(total_gross_profit, cost_covered_revenue)
            )
            margin_delta_pp = advisor_overview.margin_delta_pp
            cost_coverage_ratio = (
                round(float(advisor_overview.cost_coverage_pct) / 100.0, 4)
                if advisor_overview.cost_coverage_pct is not None
                else _safe_ratio(cost_covered_revenue, total_revenue)
            )
            cost_basis_label_vi = advisor_overview.cost_basis_label_vi
        elif ba.total_gross_profit is not None and ba.total_cogs is not None:
            total_cogs = int(ba.total_cogs)
            total_gross_profit = int(ba.total_gross_profit)
            cost_covered_revenue = total_cogs + total_gross_profit
            gross_margin_ratio = (
                round(float(ba.gross_margin_pct) / 100.0, 4)
                if ba.gross_margin_pct is not None
                else _safe_ratio(total_gross_profit, cost_covered_revenue)
            )
            cost_coverage_ratio = (
                round(float(ba.cost_coverage_pct) / 100.0, 4)
                if ba.cost_coverage_pct is not None
                else _safe_ratio(cost_covered_revenue, total_revenue)
            )
            cost_basis_label_vi = "Theo bản ghi giao dịch / danh mục hiện hành"

    # Build Product Rows (full filtered product breakdown, NO silent Top N cutoff!)
    tier_labels_vi = {
        "BEST_SELLER": "Bán chạy",
        "STEADY": "Bán ổn định",
        "SLOW_MOVING": "Bán chậm",
        "NO_SALES_IN_PERIOD": "Không phát sinh bán",
        "OUT_OF_STOCK_NO_SALES": "Hết hàng (không bán)",
        "NEW_PRODUCT_OBSERVING": "Mới theo dõi",
        "DISCONTINUED": "Ngừng kinh doanh",
    }
    product_rows: list[ExecutiveProductRow] = []
    for idx, prod in enumerate(ba.product_breakdown, start=1):
        rec = rec_by_pid.get(prod.product_id)
        share_r = _safe_ratio(prod.revenue, total_revenue) or 0.0
        growth_r: float | None = None
        tier_lbl = "Đang bán"
        distinct_ord: int | None = None
        p_cov_rev: int | None = None
        p_cogs: int | None = None
        p_gp: int | None = None
        p_margin: float | None = None

        if rec is not None:
            distinct_ord = int(rec["distinct_orders"])
            tier_lbl = tier_labels_vi.get(str(rec["sales_tier"]), "Đang bán")
            if rec["revenue_growth_pct"] is not None:
                growth_r = round(float(rec["revenue_growth_pct"]) / 100.0, 4)
            if can_view_cost and rec["period_gp"] is not None and rec["period_cogs"] is not None:
                p_cov_rev = int(rec["cost_cov_rev"])
                p_cogs = int(rec["period_cogs"])
                p_gp = int(rec["period_gp"])
                p_margin = _safe_ratio(p_gp, p_cov_rev)
        elif can_view_cost and prod.total_gross_profit is not None and prod.total_cogs is not None:
            p_cogs = int(prod.total_cogs)
            p_gp = int(prod.total_gross_profit)
            p_cov_rev = p_cogs + p_gp
            p_margin = _safe_ratio(p_gp, p_cov_rev)

        product_rows.append(
            ExecutiveProductRow(
                rank=idx,
                product_id=prod.product_id,
                product_name=prod.product_name,
                category=prod.category,
                revenue=int(prod.revenue),
                units_sold=int(prod.units_sold),
                distinct_orders=distinct_ord,
                revenue_share_ratio=share_r,
                growth_ratio=growth_r,
                sales_tier_label=tier_lbl,
                cost_covered_revenue=p_cov_rev if can_view_cost else None,
                cogs=p_cogs if can_view_cost else None,
                gross_profit=p_gp if can_view_cost else None,
                gross_margin_ratio=p_margin if can_view_cost else None,
            )
        )

    # Build Category Rows (reconciling 100% of filtered scope)
    cat_cost_agg: dict[str, dict[str, int]] = {}
    if can_view_cost and advisor_recs:
        for r in advisor_recs:
            if r["period_gp"] is not None and r["period_cogs"] is not None:
                c_name = str(r["category"])
                entry = cat_cost_agg.setdefault(c_name, {"cov": 0, "cogs": 0, "gp": 0})
                entry["cov"] += int(r["cost_cov_rev"])
                entry["cogs"] += int(r["period_cogs"])
                entry["gp"] += int(r["period_gp"])

    category_rows: list[ExecutiveCategoryRow] = []
    for cat in ba.category_breakdown:
        c_cov: int | None = None
        c_cogs: int | None = None
        c_gp: int | None = None
        c_margin: float | None = None
        if can_view_cost:
            agg = cat_cost_agg.get(cat.category)
            if agg and agg["cov"] > 0:
                c_cov = agg["cov"]
                c_cogs = agg["cogs"]
                c_gp = agg["gp"]
                c_margin = _safe_ratio(c_gp, c_cov)
            elif cat.total_gross_profit is not None and cat.total_cogs is not None:
                c_cogs = int(cat.total_cogs)
                c_gp = int(cat.total_gross_profit)
                c_cov = c_cogs + c_gp
                c_margin = _safe_ratio(c_gp, c_cov)
        category_rows.append(
            ExecutiveCategoryRow(
                category=cat.category,
                revenue=int(cat.revenue),
                units_sold=int(cat.units_sold),
                orders_count=int(cat.orders_count),
                product_count=int(cat.product_count),
                revenue_share_ratio=_safe_ratio(cat.revenue, total_revenue) or 0.0,
                cost_covered_revenue=c_cov,
                cogs=c_cogs,
                gross_profit=c_gp,
                gross_margin_ratio=c_margin,
            )
        )

    # 4. Branch Sheet (ONLY when org:view)
    branch_applicable = False
    branch_reason_vi = ""
    branch_coverage_pct = 0.0
    branch_rows: list[ExecutiveBranchRow] = []
    if can_view_org and settings.database_url.strip() and current_user is not None:
        try:
            def _load_branches(session: Session) -> None:
                nonlocal branch_applicable, branch_reason_vi, branch_coverage_pct, branch_rows
                bp = compute_branch_performance(
                    session,
                    settings=settings,
                    current_user=current_user,
                    start_date=filters.start_date,
                    end_date=filters.end_date,
                    location_id=filters.location_id,
                )
                branch_applicable = bp.status == "APPLICABLE"
                branch_reason_vi = bp.reason
                branch_coverage_pct = float(bp.coverage_pct)
                b_total = int(bp.total_revenue)
                for idx, b in enumerate(bp.branches, start=1):
                    b_cogs = int(b.cogs) if (can_view_cost and b.cogs is not None) else None
                    b_gp = int(b.gross_profit) if (can_view_cost and b.gross_profit is not None) else None
                    b_cov = (b_cogs + b_gp) if (b_cogs is not None and b_gp is not None) else None
                    b_margin = (
                        round(float(b.gross_margin_pct) / 100.0, 4)
                        if (can_view_cost and b.gross_margin_pct is not None)
                        else _safe_ratio(b_gp, b_cov)
                    )
                    b_growth = round(float(b.growth_pct) / 100.0, 4) if b.growth_pct is not None else None
                    branch_rows.append(
                        ExecutiveBranchRow(
                            rank=idx,
                            location_code=b.location_code,
                            location_name=b.location_name,
                            location_type=b.location_type,
                            revenue=int(b.revenue),
                            orders_count=int(b.orders_count),
                            units_sold=int(b.units_sold),
                            aov=compute_average_order_value_int(int(b.revenue), int(b.orders_count))
                            if b.orders_count > 0
                            else None,
                            share_ratio=_safe_ratio(int(b.revenue), b_total) or 0.0,
                            growth_ratio=b_growth,
                            cost_covered_revenue=b_cov,
                            cogs=b_cogs,
                            gross_profit=b_gp,
                            gross_margin_ratio=b_margin,
                            is_unknown=False,
                        )
                    )
                if bp.unknown_bucket is not None and int(bp.unmapped_revenue) > 0:
                    ub = bp.unknown_bucket
                    u_cogs = int(ub.cogs) if (can_view_cost and ub.cogs is not None) else None
                    u_gp = int(ub.gross_profit) if (can_view_cost and ub.gross_profit is not None) else None
                    u_cov = (u_cogs + u_gp) if (u_cogs is not None and u_gp is not None) else None
                    u_margin = (
                        round(float(ub.gross_margin_pct) / 100.0, 4)
                        if (can_view_cost and ub.gross_margin_pct is not None)
                        else _safe_ratio(u_gp, u_cov)
                    )
                    u_growth = round(float(ub.growth_pct) / 100.0, 4) if ub.growth_pct is not None else None
                    branch_rows.append(
                        ExecutiveBranchRow(
                            rank=None,
                            location_code="UNMAPPED",
                            location_name=ub.location_name or "Chưa gán chi nhánh",
                            location_type="Chưa phân bổ",
                            revenue=int(ub.revenue),
                            orders_count=int(ub.orders_count),
                            units_sold=int(ub.units_sold),
                            aov=compute_average_order_value_int(int(ub.revenue), int(ub.orders_count))
                            if ub.orders_count > 0
                            else None,
                            share_ratio=_safe_ratio(int(ub.revenue), b_total) or 0.0,
                            growth_ratio=u_growth,
                            cost_covered_revenue=u_cov,
                            cogs=u_cogs,
                            gross_profit=u_gp,
                            gross_margin_ratio=u_margin,
                            is_unknown=True,
                        )
                    )

            if db_session is not None:
                _load_branches(db_session)
            else:
                with session_scope(settings) as sess:
                    _load_branches(sess)
        except Exception:
            branch_reason_vi = "Chưa thể tải dữ liệu phân bổ chi nhánh trong phiên kết xuất này."

    # 5. Inventory & Expiry Sheet (ONLY when inventory:view)
    inventory_as_of_date = advisor_ctx.eval_date if advisor_ctx is not None else datetime.now(_VN_TZ).date()
    expiry_eval_date = inventory_as_of_date
    has_stock_data = any(bool(r["has_stock_record"]) for r in advisor_recs)
    has_lot_data = bool(advisor_overview and advisor_overview.has_lot_data)
    inventory_rows: list[ExecutiveInventoryRow] = []
    stock_labels_vi = {
        "OUT_OF_STOCK": "Hết hàng",
        "LOW_STOCK": "Sắp thiếu hàng",
        "OVERSTOCK": "Dư tồn / quay vòng chậm",
        "HEALTHY": "Ổn định",
        "NO_REORDER_POINT": "Chưa đặt ngưỡng cảnh báo",
    }
    if can_view_inventory and advisor_recs and has_stock_data:
        loc_display = advisor_ctx.scope_echo.location_name if advisor_ctx else "Toàn chuỗi"
        risk_rank = {
            "OUT_OF_STOCK": 0,
            "LOW_STOCK": 1,
            "OVERSTOCK": 2,
            "NO_REORDER_POINT": 3,
            "HEALTHY": 4,
        }
        sorted_inv = sorted(
            [r for r in advisor_recs if r["has_stock_record"]],
            key=lambda r: (
                0 if (r["expired_u"] + r["exp_today_u"] + r["near_7d_u"] + r["near_30d_u"]) > 0 else 1,
                risk_rank.get(str(r["stock_risk"]), 5),
                r["on_hand"],
                str(r["product_name"]).lower(),
            ),
        )
        for r in sorted_inv[:MAX_EXECUTIVE_PRODUCT_ROWS]:
            exp_date: date | None = r["earliest_exp"]
            days_left = (exp_date - expiry_eval_date).days if exp_date is not None else None
            exp_risk_units = int(r["expired_u"] + r["exp_today_u"] + r["near_7d_u"] + r["near_30d_u"])
            status_lbl = stock_labels_vi.get(str(r["stock_risk"]), "Đang theo dõi")
            if r["expired_u"] > 0:
                status_lbl = f"{status_lbl} · Có hàng quá hạn"
            elif (r["exp_today_u"] + r["near_7d_u"]) > 0:
                status_lbl = f"{status_lbl} · Cận hạn <= 7 ngày"
            elif r["near_30d_u"] > 0:
                status_lbl = f"{status_lbl} · Cận hạn <= 30 ngày"
            elif not has_lot_data:
                status_lbl = f"{status_lbl} · Chưa có thông tin hạn dùng"

            inventory_rows.append(
                ExecutiveInventoryRow(
                    product_id=str(r["product_id"]),
                    product_name=str(r["product_name"]),
                    category=str(r["category"]),
                    location_name=loc_display,
                    on_hand=int(r["on_hand"]),
                    sellable=int(r["sellable"]),
                    reorder_level=int(r["reorder_level"]) if r["reorder_level"] is not None else None,
                    daily_velocity=round(float(r["daily_vel"]), 2),
                    days_of_cover=round(float(r["days_of_cover"]), 1) if r["days_of_cover"] is not None else None,
                    earliest_expiry=exp_date,
                    days_until_expiry=days_left,
                    near_30d_or_expired_units=exp_risk_units,
                    status_label=status_lbl,
                )
            )

    # 6. Priority Actions Sheet (deduplicated top 30 actionable items)
    prio_labels = {"HIGH": "Ưu tiên cao", "MEDIUM": "Cần xem xét", "LOW": "Theo dõi"}
    action_rows: list[ExecutiveActionRow] = []
    if advisor_recs:
        actionable = [
            r["action"]
            for r in advisor_recs
            if r["action"].action_code not in ("CONTINUE_SELL", "INSUFFICIENT_EVIDENCE")
        ]
        actionable.sort(key=lambda a: (-a.priority_score, a.product_name.lower()))
        for act in actionable[:30]:
            ev_parts = [f"{e.label_vi}: {e.value_vi}" for e in act.evidence_metrics[:3]]
            reason_full = act.summary_reason_vi
            if ev_parts:
                reason_full = f"{reason_full} ({' · '.join(ev_parts)})"
            action_rows.append(
                ExecutiveActionRow(
                    priority_label=prio_labels.get(act.priority_level, "Theo dõi"),
                    priority_level=act.priority_level,
                    action_label=act.action_label_vi,
                    product_id=act.product_id,
                    product_name=act.product_name,
                    category=act.category,
                    location_name=act.location_name,
                    reason_and_evidence=reason_full,
                    next_step=act.next_step_vi,
                    missing_inputs="; ".join(act.missing_inputs_vi) if act.missing_inputs_vi else "Đã đủ dữ liệu cơ bản",
                )
            )

    opportunities_vi = list(advisor_overview.top_opportunities_vi) if advisor_overview else []
    risks_vi = list(advisor_overview.top_risks_vi) if advisor_overview else []
    honesty_notes_vi = list(advisor_overview.data_honesty_notes_vi) if advisor_overview else []
    if not opportunities_vi and product_rows:
        top0 = product_rows[0]
        opportunities_vi.append(
            f"Mặt hàng đóng góp cao nhất: {top0.product_name} ({_fmt_vnd(top0.revenue)}, chiếm {_fmt_pct_ratio(top0.revenue_share_ratio)} doanh thu kỳ)."
        )
    if not honesty_notes_vi:
        honesty_notes_vi.append(
            "Các phần dữ liệu bán hàng và dữ liệu tồn kho/hạn dùng được tổng hợp từ nguồn độc lập theo thời điểm ghi nhận riêng."
        )

    location_label = (
        advisor_ctx.scope_echo.location_name
        if advisor_ctx is not None
        else (filters.location_id or "Toàn chuỗi được phép")
    )

    # Deterministic snapshot token combining sales fingerprint + advisor watermark + permissions + filters
    token_payload = "|".join(
        [
            "executive_overview",
            str(ba.source_fingerprint or mq.snapshot_id or "csv"),
            advisor_fp,
            f"cost={int(can_view_cost)}",
            f"org={int(can_view_org)}",
            f"inv={int(can_view_inventory)}",
            filters.model_dump_json(exclude_none=True),
            str(total_revenue),
            str(total_orders),
            str(total_units),
        ]
    )
    snapshot_token = hashlib.sha256(token_payload.encode("utf-8")).hexdigest()[:32]
    snapshot_label = (
        f"Phiên dữ liệu cập nhật {ba.updated_at.astimezone(_VN_TZ).strftime('%d/%m/%Y %H:%M')}"
        if ba.updated_at is not None
        else "Phiên dữ liệu hiện hành"
    )

    # Structured preview rows for /api/v1/reports/preview & CSV fallback
    preview_rows: list[ReportExecutiveOverviewRow] = [
        ReportExecutiveOverviewRow(
            section_vi="Chỉ số chính",
            metric_label_vi="Doanh thu thuần",
            value_display=_fmt_vnd(total_revenue),
            comparison_display=_fmt_pct_ratio(revenue_growth_ratio, signed=True)
            if revenue_growth_ratio is not None
            else None,
            note_vi=f"Kỳ {_fmt_date_vi(effective_period.start_date)} – {_fmt_date_vi(effective_period.end_date)}"
            if effective_period
            else None,
        ),
        ReportExecutiveOverviewRow(
            section_vi="Chỉ số chính",
            metric_label_vi="Số đơn hàng hợp lệ",
            value_display=f"{total_orders:,}".replace(",", "."),
            comparison_display=_fmt_pct_ratio(orders_growth_ratio, signed=True)
            if orders_growth_ratio is not None
            else None,
            note_vi="Số đơn hàng phân biệt trong phạm vi lọc",
        ),
        ReportExecutiveOverviewRow(
            section_vi="Chỉ số chính",
            metric_label_vi="Số lượng bán",
            value_display=f"{total_units:,}".replace(",", "."),
            comparison_display=None,
            note_vi="Tổng sản phẩm bán ra",
        ),
        ReportExecutiveOverviewRow(
            section_vi="Chỉ số chính",
            metric_label_vi="Giá trị trung bình mỗi đơn",
            value_display=_fmt_vnd(aov),
            comparison_display=None,
            note_vi="Doanh thu thuần / Số đơn hàng hợp lệ",
        ),
    ]
    if can_view_cost:
        preview_rows.extend(
            [
                ReportExecutiveOverviewRow(
                    section_vi="Lãi gộp",
                    metric_label_vi="Lãi gộp",
                    value_display=_fmt_vnd(total_gross_profit),
                    comparison_display=None,
                    note_vi=(
                        f"Phủ giá vốn {_fmt_pct_ratio(cost_coverage_ratio)} · {cost_basis_label_vi or 'Theo giá vốn ghi nhận'}"
                        if total_gross_profit is not None
                        else "Chưa đủ dữ liệu giá vốn (không thay bằng 0)"
                    ),
                ),
                ReportExecutiveOverviewRow(
                    section_vi="Lãi gộp",
                    metric_label_vi="Biên lãi gộp",
                    value_display=_fmt_pct_ratio(gross_margin_ratio)
                    if gross_margin_ratio is not None
                    else "Chưa đủ dữ liệu",
                    comparison_display=(
                        f"{'+' if margin_delta_pp > 0 else ''}{margin_delta_pp:.1f} đ%".replace(".", ",")
                        if margin_delta_pp is not None
                        else None
                    ),
                    note_vi="Lãi gộp / Doanh thu có giá vốn (không phải lợi nhuận ròng)",
                ),
            ]
        )
    preview_rows.append(
        ReportExecutiveOverviewRow(
            section_vi="Phạm vi xuất Excel",
            metric_label_vi="Quy mô sổ tính",
            value_display=(
                f"{len(trend_rows)} kỳ xu hướng · {len(product_rows)} mặt hàng · "
                f"{len(category_rows)} nhóm hàng · {len(action_rows)} việc ưu tiên"
            ),
            comparison_display=None,
            note_vi=f"Chi nhánh: {location_label}",
        )
    )

    available_filters = ReportAvailableFilters(
        date_range=ba.available_date_range,
        categories=list(ba.available_categories),
        channels=list(ba.available_channels),
        locations=[],
    )

    return ExecutiveReportBundle(
        report_title="Báo cáo tổng quan quản trị kinh doanh",
        currency=ba.currency or "VND",
        data_classification=ba.data_mode,
        is_demo=ba.is_demo,
        source_layer="gold_parquet" if ba.source_layer == "gold_parquet" else "csv",
        source_name=ba.source_name,
        updated_at=ba.updated_at,
        generated_at_vn=datetime.now(_VN_TZ),
        snapshot_token=snapshot_token,
        snapshot_label=snapshot_label,
        filters=filters,
        available_filters=available_filters,
        effective_period=effective_period,
        comparison_period=comparison_period,
        grain=grain,
        can_view_cost=can_view_cost,
        can_view_org=can_view_org,
        can_view_inventory=can_view_inventory,
        location_label=location_label,
        total_revenue=total_revenue,
        total_orders=total_orders,
        total_units=total_units,
        aov=aov,
        previous_revenue=previous_revenue,
        revenue_delta_vnd=revenue_delta_vnd,
        revenue_growth_ratio=revenue_growth_ratio,
        previous_orders=previous_orders,
        orders_growth_ratio=orders_growth_ratio,
        total_cogs=total_cogs,
        total_gross_profit=total_gross_profit,
        cost_covered_revenue=cost_covered_revenue,
        gross_margin_ratio=gross_margin_ratio,
        margin_delta_pp=margin_delta_pp,
        cost_coverage_ratio=cost_coverage_ratio,
        cost_basis_label_vi=cost_basis_label_vi,
        trend_rows=trend_rows,
        product_rows=product_rows,
        category_rows=category_rows,
        branch_applicable=branch_applicable,
        branch_reason_vi=branch_reason_vi,
        branch_coverage_pct=branch_coverage_pct,
        branch_rows=branch_rows,
        inventory_as_of_date=inventory_as_of_date,
        expiry_eval_date=expiry_eval_date,
        has_stock_data=has_stock_data,
        has_lot_data=has_lot_data,
        inventory_rows=inventory_rows,
        action_rows=action_rows,
        opportunities_vi=opportunities_vi,
        risks_vi=risks_vi,
        honesty_notes_vi=honesty_notes_vi,
        preview_rows=preview_rows,
    )


def build_executive_preview_response(
    bundle: ExecutiveReportBundle,
    *,
    page: int = 1,
    page_size: int = 25,
) -> ReportPreviewResponse:
    """Convert an ExecutiveReportBundle into standard ReportPreviewResponse."""
    total_rows = len(bundle.preview_rows)
    total_pages = math.ceil(total_rows / page_size) if total_rows > 0 else 1
    safe_page = max(1, min(page, total_pages))
    start_idx = (safe_page - 1) * page_size
    page_items = bundle.preview_rows[start_idx : start_idx + page_size]

    return ReportPreviewResponse(
        report_type="executive_overview",
        report_title=bundle.report_title,
        currency=bundle.currency,
        data_classification=bundle.data_classification,
        is_demo=bundle.is_demo,
        source_layer=bundle.source_layer,
        source_name=bundle.source_name,
        metric_registry_version=METRIC_REGISTRY_VERSION,
        updated_at=bundle.updated_at,
        snapshot_token=bundle.snapshot_token,
        snapshot_label=bundle.snapshot_label,
        applied_filters=bundle.filters,
        available_filters=bundle.available_filters,
        summary=ReportSummaryMetrics(
            total_rows=total_rows,
            total_revenue=bundle.total_revenue,
            total_distinct_orders=bundle.total_orders,
            total_units_sold=bundle.total_units,
            average_order_value=bundle.aov,
            previous_revenue=bundle.previous_revenue,
            delta_revenue_vnd=bundle.revenue_delta_vnd,
            pct_change=(
                round(bundle.revenue_growth_ratio * 100.0, 2)
                if bundle.revenue_growth_ratio is not None
                else None
            ),
            total_cogs=bundle.total_cogs if bundle.can_view_cost else None,
            total_gross_profit=bundle.total_gross_profit if bundle.can_view_cost else None,
            gross_margin_pct=(
                round(bundle.gross_margin_ratio * 100.0, 2)
                if (bundle.can_view_cost and bundle.gross_margin_ratio is not None)
                else None
            ),
            cost_coverage_pct=(
                round(bundle.cost_coverage_ratio * 100.0, 2)
                if (bundle.can_view_cost and bundle.cost_coverage_ratio is not None)
                else None
            ),
            cost_visibility="VISIBLE" if bundle.can_view_cost else "RESTRICTED",
            coverage_pct=bundle.branch_coverage_pct if bundle.can_view_org else None,
        ),
        columns=[
            ReportColumnMeta(key="section_vi", label="Nhóm nội dung", align="left"),
            ReportColumnMeta(key="metric_label_vi", label="Chỉ tiêu", align="left"),
            ReportColumnMeta(key="value_display", label="Giá trị kỳ hiện hành", align="right"),
            ReportColumnMeta(key="comparison_display", label="Đối chiếu kỳ", align="right"),
            ReportColumnMeta(key="note_vi", label="Ghi chú & căn cứ", align="left"),
        ],
        rows=list(page_items),
        pagination=ReportPagination(
            total=total_rows,
            page=safe_page,
            page_size=page_size,
            total_pages=total_pages,
        ),
    )


def render_executive_overview_xlsx_bytes(bundle: ExecutiveReportBundle) -> bytes:
    """Render a polished, formula-safe, native-chart management Excel workbook (.xlsx)."""
    buf = io.BytesIO()
    wb = xlsxwriter.Workbook(
        buf,
        {
            "in_memory": True,
            "strings_to_numbers": False,
            "strings_to_formulas": False,
            "strings_to_urls": False,
            "default_date_format": "dd/mm/yyyy",
        },
    )
    wb.set_properties(
        {
            "title": bundle.report_title,
            "subject": "Báo cáo quản trị kinh doanh bán lẻ",
            "author": "Bán Lẻ Thông Minh",
            "company": "Bán Lẻ Thông Minh",
            "comments": f"Snapshot: {bundle.snapshot_token}",
        }
    )

    # ---- Shared Brand Format Palette ----
    def _fmt(props: dict[str, Any]):
        base: dict[str, Any] = {"font_name": "Calibri", "font_size": 10, "font_color": _TEXT_MAIN}
        base.update(props)
        return wb.add_format(base)

    f_banner_title = _fmt({"bold": True, "font_size": 16, "font_color": "#FFFFFF", "bg_color": _NAVY, "valign": "vcenter", "indent": 1})
    f_banner_sub = _fmt({"font_size": 10, "font_color": "#CBD5E1", "bg_color": _NAVY, "valign": "vcenter", "indent": 1})
    f_section = _fmt({"bold": True, "font_size": 11, "font_color": _NAVY, "bg_color": _COBALT_SOFT, "bottom": 2, "bottom_color": _COBALT, "valign": "vcenter", "indent": 1})
    f_notice = _fmt({"bold": True, "font_size": 10, "font_color": _AMBER_TXT, "bg_color": _AMBER_BG, "border": 1, "border_color": "#F59E0B", "text_wrap": True, "valign": "vcenter"})
    f_teal_notice = _fmt({"bold": True, "font_size": 10, "font_color": _TEAL, "bg_color": _TEAL_SOFT, "border": 1, "border_color": _TEAL, "text_wrap": True, "valign": "vcenter"})

    # KPI card formats
    f_kpi_lbl = _fmt({"bold": True, "font_size": 9, "font_color": _TEXT_MUTED, "bg_color": _SLATE_BG, "top": 2, "top_color": _COBALT, "left": 1, "right": 1, "border_color": _BORDER, "valign": "vcenter", "indent": 1})
    f_kpi_lbl_hero = _fmt({"bold": True, "font_size": 9, "font_color": "#CBD5E1", "bg_color": _NAVY, "top": 2, "top_color": "#60A5FA", "left": 1, "right": 1, "border_color": _NAVY, "valign": "vcenter", "indent": 1})
    f_kpi_val_vnd = _fmt({"bold": True, "font_size": 14, "font_color": _NAVY, "bg_color": "#FFFFFF", "left": 1, "right": 1, "border_color": _BORDER, "num_format": "#,##0", "valign": "vcenter", "indent": 1})
    f_kpi_val_hero = _fmt({"bold": True, "font_size": 15, "font_color": "#FFFFFF", "bg_color": _NAVY, "left": 1, "right": 1, "border_color": _NAVY, "num_format": "#,##0", "valign": "vcenter", "indent": 1})
    f_kpi_val_pct = _fmt({"bold": True, "font_size": 14, "font_color": _TEAL, "bg_color": "#FFFFFF", "left": 1, "right": 1, "border_color": _BORDER, "num_format": "0.0%", "valign": "vcenter", "indent": 1})
    f_kpi_val_txt = _fmt({"bold": True, "font_size": 12, "font_color": _TEXT_MUTED, "bg_color": "#FFFFFF", "left": 1, "right": 1, "border_color": _BORDER, "valign": "vcenter", "indent": 1})
    f_kpi_sub = _fmt({"font_size": 9, "font_color": _TEXT_MUTED, "bg_color": "#FFFFFF", "bottom": 1, "left": 1, "right": 1, "border_color": _BORDER, "valign": "vcenter", "indent": 1, "text_wrap": True})
    f_kpi_sub_hero = _fmt({"font_size": 9, "font_color": "#93C5FD", "bg_color": _NAVY, "bottom": 1, "left": 1, "right": 1, "border_color": _NAVY, "valign": "vcenter", "indent": 1, "text_wrap": True})

    # Table headers & cells (normal + zebra stripe)
    f_th = _fmt({"bold": True, "font_size": 10, "font_color": "#FFFFFF", "bg_color": _NAVY, "border": 1, "border_color": _NAVY_SUB, "align": "center", "valign": "vcenter", "text_wrap": True})
    f_th_left = _fmt({"bold": True, "font_size": 10, "font_color": "#FFFFFF", "bg_color": _NAVY, "border": 1, "border_color": _NAVY_SUB, "align": "left", "valign": "vcenter", "text_wrap": True})

    def _cell_pair(extra: dict[str, Any]):
        base_b = {"border": 1, "border_color": "#E2E8F0", "valign": "vcenter"}
        normal = _fmt({**base_b, "bg_color": "#FFFFFF", **extra})
        zebra = _fmt({**base_b, "bg_color": _SLATE_BG, **extra})
        return normal, zebra

    f_txt = _cell_pair({"align": "left", "text_wrap": True})
    f_code = _cell_pair({"align": "left", "num_format": "@"})
    f_center = _cell_pair({"align": "center"})
    f_date = _cell_pair({"align": "center", "num_format": "dd/mm/yyyy"})
    f_int = _cell_pair({"align": "right", "num_format": "#,##0"})
    f_dec1 = _cell_pair({"align": "right", "num_format": "#,##0.0"})
    f_vnd = _cell_pair({"align": "right", "num_format": "#,##0"})
    f_delta = _cell_pair({"align": "right", "num_format": "+#,##0;-#,##0;0"})
    f_pct = _cell_pair({"align": "right", "num_format": "0.0%"})
    f_spct = _cell_pair({"align": "right", "num_format": "+0.0%;-0.0%;0.0%"})

    # Totals row
    f_tot_lbl = _fmt({"bold": True, "bg_color": _COBALT_SOFT, "font_color": _NAVY, "top": 2, "top_color": _NAVY, "bottom": 2, "bottom_color": _NAVY, "left": 1, "right": 1, "border_color": _BORDER, "valign": "vcenter"})
    f_tot_center = _fmt({"bold": True, "bg_color": _COBALT_SOFT, "font_color": _NAVY, "top": 2, "top_color": _NAVY, "bottom": 2, "bottom_color": _NAVY, "left": 1, "right": 1, "border_color": _BORDER, "align": "center", "valign": "vcenter"})
    f_tot_int = _fmt({"bold": True, "bg_color": _COBALT_SOFT, "font_color": _NAVY, "top": 2, "top_color": _NAVY, "bottom": 2, "bottom_color": _NAVY, "left": 1, "right": 1, "border_color": _BORDER, "align": "right", "num_format": "#,##0", "valign": "vcenter"})
    f_tot_delta = _fmt({"bold": True, "bg_color": _COBALT_SOFT, "font_color": _NAVY, "top": 2, "top_color": _NAVY, "bottom": 2, "bottom_color": _NAVY, "left": 1, "right": 1, "border_color": _BORDER, "align": "right", "num_format": "+#,##0;-#,##0;0", "valign": "vcenter"})
    f_tot_pct = _fmt({"bold": True, "bg_color": _COBALT_SOFT, "font_color": _NAVY, "top": 2, "top_color": _NAVY, "bottom": 2, "bottom_color": _NAVY, "left": 1, "right": 1, "border_color": _BORDER, "align": "right", "num_format": "0.0%", "valign": "vcenter"})
    f_tot_spct = _fmt({"bold": True, "bg_color": _COBALT_SOFT, "font_color": _NAVY, "top": 2, "top_color": _NAVY, "bottom": 2, "bottom_color": _NAVY, "left": 1, "right": 1, "border_color": _BORDER, "align": "right", "num_format": "+0.0%;-0.0%;0.0%", "valign": "vcenter"})

    # Conditional formatting styles
    f_cf_pos = _fmt({"font_color": _GREEN_TXT, "bg_color": _GREEN_BG, "bold": True})
    f_cf_neg = _fmt({"font_color": _RED_TXT, "bg_color": _RED_BG, "bold": True})
    f_cf_warn = _fmt({"font_color": _AMBER_TXT, "bg_color": _AMBER_BG, "bold": True})
    f_prio_high = _fmt({"font_color": _RED_TXT, "bg_color": _RED_BG, "bold": True, "align": "center", "valign": "vcenter", "border": 1, "border_color": "#E2E8F0", "text_wrap": True})
    f_prio_med = _fmt({"font_color": _AMBER_TXT, "bg_color": _AMBER_BG, "bold": True, "align": "center", "valign": "vcenter", "border": 1, "border_color": "#E2E8F0", "text_wrap": True})

    # Links & bullets
    f_link = _fmt({"font_color": _COBALT, "underline": 1, "bold": True, "valign": "vcenter", "border": 1, "border_color": "#E2E8F0", "bg_color": "#FFFFFF"})
    f_bullet_ok = _fmt({"font_color": _TEXT_MAIN, "bg_color": _GREEN_BG, "border": 1, "border_color": "#A7F3D0", "text_wrap": True, "valign": "vcenter"})
    f_bullet_risk = _fmt({"font_color": _TEXT_MAIN, "bg_color": _AMBER_BG, "border": 1, "border_color": "#FDE68A", "text_wrap": True, "valign": "vcenter"})

    def _safe_str(val: str | None) -> str:
        return sanitize_xlsx_text_cell(val)

    def _apply_print_defaults(ws: Any, *, title_rows: tuple[int, int] | None = None, fit_tall: int = 0) -> None:
        ws.set_landscape()
        ws.set_paper(9)  # A4
        ws.fit_to_pages(1, fit_tall)
        ws.set_margins(left=0.45, right=0.45, top=0.55, bottom=0.6)
        ws.set_footer(f"&L{bundle.report_title}&RTrang &P / &N")
        if title_rows is not None:
            ws.repeat_rows(title_rows[0], title_rows[1])

    period_text = (
        f"{_fmt_date_vi(bundle.effective_period.start_date)} – {_fmt_date_vi(bundle.effective_period.end_date)}"
        if bundle.effective_period
        else "Toàn bộ kỳ dữ liệu"
    )
    generated_text = bundle.generated_at_vn.strftime("%d/%m/%Y %H:%M (GMT+7)")

    # Track created sheet names for internal hyperlinks on Tổng quan
    included_sheet_links: list[tuple[str, str]] = []

    # Create Tổng quan FIRST so it appears as Tab 1; we populate charts after detail sheets write data!
    ws_overview = wb.add_worksheet("Tổng quan")
    ws_overview.hide_gridlines(2)

    # =========================================================================
    # SHEET 2: Xu hướng
    # =========================================================================
    ws_trend = wb.add_worksheet("Xu hướng")
    included_sheet_links.append(("Xu hướng", "Chuỗi doanh thu, đơn hàng, sản lượng, giá trị đơn TB và đối chiếu kỳ"))
    has_comp = bundle.filters.compare_mode != "none" and any(
        r.comparison_revenue is not None for r in bundle.trend_rows
    )

    trend_headers = [
        "Ngày" if bundle.grain == "day" else "Kỳ thời gian",
        "Doanh thu thuần (VND)",
        "Số đơn hàng",
        "Số lượng bán",
        "Giá trị đơn TB (VND)",
    ]
    if has_comp:
        trend_headers.extend(
            ["DT kỳ đối chiếu (VND)", "Chênh lệch (VND)", "Biến động (%)"]
        )

    last_trend_col = len(trend_headers) - 1
    ws_trend.merge_range(0, 0, 0, max(last_trend_col, 7), _safe_str("XU HƯỚNG KINH DOANH THEO THỜI GIAN"), f_banner_title)
    ws_trend.set_row(0, 28)
    ws_trend.merge_range(
        1,
        0,
        1,
        max(last_trend_col, 7),
        _safe_str(f"Kỳ: {period_text} · Chi nhánh: {bundle.location_label} · Tạo lúc: {generated_text}"),
        f_banner_sub,
    )
    ws_trend.set_row(1, 20)

    trend_hdr_row = 3
    ws_trend.set_row(trend_hdr_row, 26)
    for c_idx, h_lbl in enumerate(trend_headers):
        ws_trend.write_string(trend_hdr_row, c_idx, _safe_str(h_lbl), f_th_left if c_idx == 0 else f_th)

    trend_data_start = trend_hdr_row + 1
    for i, tr in enumerate(bundle.trend_rows):
        r = trend_data_start + i
        z = i % 2
        ws_trend.set_row(r, 20)
        if tr.is_daily_date:
            ws_trend.write_datetime(
                r, 0, datetime(tr.bucket_start.year, tr.bucket_start.month, tr.bucket_start.day), f_date[z]
            )
        else:
            ws_trend.write_string(r, 0, _safe_str(tr.label), f_txt[z])
        ws_trend.write_number(r, 1, tr.revenue, f_vnd[z])
        ws_trend.write_number(r, 2, tr.orders_count, f_int[z])
        ws_trend.write_number(r, 3, tr.units_sold, f_int[z])
        excel_r = r + 1
        if tr.orders_count > 0 and tr.aov is not None:
            ws_trend.write_formula(r, 4, f'=IFERROR(ROUND(B{excel_r}/C{excel_r},0),"")', f_vnd[z], tr.aov)
        else:
            ws_trend.write_blank(r, 4, None, f_vnd[z])

        if has_comp:
            if tr.comparison_revenue is not None:
                ws_trend.write_number(r, 5, tr.comparison_revenue, f_vnd[z])
                ws_trend.write_formula(r, 6, f"=B{excel_r}-F{excel_r}", f_delta[z], tr.delta_revenue)
                if tr.comparison_revenue > 0 and tr.pct_change_ratio is not None:
                    ws_trend.write_formula(
                        r, 7, f'=IFERROR((B{excel_r}-F{excel_r})/F{excel_r},"")', f_spct[z], tr.pct_change_ratio
                    )
                else:
                    ws_trend.write_blank(r, 7, None, f_spct[z])
            else:
                ws_trend.write_blank(r, 5, None, f_vnd[z])
                ws_trend.write_blank(r, 6, None, f_delta[z])
                ws_trend.write_blank(r, 7, None, f_spct[z])

    trend_data_end = trend_data_start + len(bundle.trend_rows) - 1
    if bundle.trend_rows:
        tot_r = trend_data_end + 1
        ws_trend.set_row(tot_r, 24)
        ws_trend.write_string(tot_r, 0, "Tổng cộng / Tính lại toàn kỳ", f_tot_lbl)
        s_row_ex = trend_data_start + 1
        e_row_ex = trend_data_end + 1
        t_row_ex = tot_r + 1
        ws_trend.write_formula(tot_r, 1, f"=SUM(B{s_row_ex}:B{e_row_ex})", f_tot_int, bundle.total_revenue)
        # Distinct orders across the whole period (can differ from daily sum if an order spans dates, usually equal for daily)
        ws_trend.write_number(tot_r, 2, bundle.total_orders, f_tot_int)
        ws_trend.write_formula(tot_r, 3, f"=SUM(D{s_row_ex}:D{e_row_ex})", f_tot_int, bundle.total_units)
        if bundle.total_orders > 0 and bundle.aov is not None:
            ws_trend.write_formula(tot_r, 4, f'=IFERROR(ROUND(B{t_row_ex}/C{t_row_ex},0),"")', f_tot_int, bundle.aov)
        else:
            ws_trend.write_blank(tot_r, 4, None, f_tot_int)
        if has_comp:
            if bundle.previous_revenue is not None:
                ws_trend.write_formula(tot_r, 5, f"=SUM(F{s_row_ex}:F{e_row_ex})", f_tot_int, bundle.previous_revenue)
                ws_trend.write_formula(tot_r, 6, f"=B{t_row_ex}-F{t_row_ex}", f_tot_delta, bundle.revenue_delta_vnd)
                if bundle.previous_revenue > 0 and bundle.revenue_growth_ratio is not None:
                    ws_trend.write_formula(
                        tot_r, 7, f'=IFERROR((B{t_row_ex}-F{t_row_ex})/F{t_row_ex},"")', f_tot_spct, bundle.revenue_growth_ratio
                    )
                else:
                    ws_trend.write_blank(tot_r, 7, None, f_tot_spct)
            else:
                ws_trend.write_blank(tot_r, 5, None, f_tot_int)
                ws_trend.write_blank(tot_r, 6, None, f_tot_delta)
                ws_trend.write_blank(tot_r, 7, None, f_tot_spct)

        ws_trend.autofilter(trend_hdr_row, 0, trend_data_end, last_trend_col)
        if has_comp:
            ws_trend.conditional_format(trend_data_start, 7, trend_data_end, 7, {"type": "cell", "criteria": ">", "value": 0, "format": f_cf_pos})
            ws_trend.conditional_format(trend_data_start, 7, trend_data_end, 7, {"type": "cell", "criteria": "<", "value": 0, "format": f_cf_neg})

        # Embedded editable Line Chart right on Xu hướng sheet
        trend_chart_detail = wb.add_chart({"type": "line"})
        trend_chart_detail.add_series(
            {
                "name": "Doanh thu kỳ hiện tại",
                "categories": ["Xu hướng", trend_data_start, 0, trend_data_end, 0],
                "values": ["Xu hướng", trend_data_start, 1, trend_data_end, 1],
                "line": {"color": _COBALT, "width": 2.25},
                "marker": {"type": "circle", "size": 4, "fill": {"color": _COBALT}},
            }
        )
        if has_comp:
            trend_chart_detail.add_series(
                {
                    "name": "Kỳ đối chiếu",
                    "categories": ["Xu hướng", trend_data_start, 0, trend_data_end, 0],
                    "values": ["Xu hướng", trend_data_start, 5, trend_data_end, 5],
                    "line": {"color": "#64748B", "width": 1.5, "dash_type": "dash"},
                }
            )
        trend_chart_detail.set_title({"name": "Biểu đồ xu hướng doanh thu (VND)", "name_font": {"name": "Calibri", "size": 11, "bold": True, "color": _NAVY}})
        trend_chart_detail.set_y_axis({"num_format": "#,##0", "major_gridlines": {"visible": True, "line": {"color": "#E2E8F0"}}})
        trend_chart_detail.set_x_axis({"num_font": {"size": 9}})
        trend_chart_detail.set_legend({"position": "bottom"})
        trend_chart_detail.set_size({"width": 540, "height": 320})
        ws_trend.insert_chart(trend_data_start, last_trend_col + 2, trend_chart_detail)
    else:
        ws_trend.merge_range(trend_data_start, 0, trend_data_start, last_trend_col, "Chưa phát sinh giao dịch trong kỳ dữ liệu đang lọc.", f_notice)

    ws_trend.set_column(0, 0, 22)
    ws_trend.set_column(1, 1, 20)
    ws_trend.set_column(2, 3, 15)
    ws_trend.set_column(4, 4, 20)
    if has_comp:
        ws_trend.set_column(5, 6, 20)
        ws_trend.set_column(7, 7, 15)
    ws_trend.freeze_panes(trend_data_start, 1)
    _apply_print_defaults(ws_trend, title_rows=(trend_hdr_row, trend_hdr_row), fit_tall=0)

    # =========================================================================
    # SHEET 3: Sản phẩm
    # =========================================================================
    ws_prod = wb.add_worksheet("Sản phẩm")
    included_sheet_links.append(("Sản phẩm", f"Đầy đủ {len(bundle.product_rows)} mặt hàng sau lọc (bảo toàn mã SP dạng text)"))

    prod_headers = [
        "Hạng",
        "Mã sản phẩm",
        "Tên sản phẩm",
        "Nhóm hàng",
        "Doanh thu thuần (VND)",
        "Số lượng bán",
        "Số đơn có SP",
        "Tỷ trọng DT (%)",
        "So kỳ trước (%)",
        "Phân loại sức bán",
    ]
    if bundle.can_view_cost:
        prod_headers.extend(
            ["DT có giá vốn (VND)", "Giá vốn ghi nhận (VND)", "Lãi gộp (VND)", "Biên lãi gộp (%)"]
        )
    last_prod_col = len(prod_headers) - 1
    ws_prod.merge_range(0, 0, 0, last_prod_col, _safe_str("HIỆU QUẢ KINH DOANH THEO SẢN PHẨM"), f_banner_title)
    ws_prod.set_row(0, 28)
    ws_prod.merge_range(
        1,
        0,
        1,
        last_prod_col,
        _safe_str(
            f"Kỳ: {period_text} · Tổng {len(bundle.product_rows)} mặt hàng · "
            "Lưu ý: Số đơn có SP không cộng dồn thành tổng số đơn toàn hệ thống."
        ),
        f_banner_sub,
    )
    ws_prod.set_row(1, 20)

    prod_hdr_row = 3
    ws_prod.set_row(prod_hdr_row, 28)
    for c_idx, h_lbl in enumerate(prod_headers):
        ws_prod.write_string(prod_hdr_row, c_idx, _safe_str(h_lbl), f_th_left if c_idx in (1, 2, 3, 9) else f_th)

    prod_data_start = prod_hdr_row + 1
    prod_data_end = prod_data_start + len(bundle.product_rows) - 1
    prod_tot_row = prod_data_end + 1 if bundle.product_rows else prod_data_start

    for i, pr in enumerate(bundle.product_rows):
        r = prod_data_start + i
        z = i % 2
        excel_r = r + 1
        ws_prod.set_row(r, _estimate_wrap_height([pr.product_name, pr.category], [32, 18], base=20.0))
        ws_prod.write_number(r, 0, pr.rank, f_center[z])
        # Strict string write preserves leading zeros (e.g. "00123") & neutralizes formulas
        ws_prod.write_string(r, 1, _safe_str(pr.product_id), f_code[z])
        ws_prod.write_string(r, 2, _safe_str(pr.product_name), f_txt[z])
        ws_prod.write_string(r, 3, _safe_str(pr.category), f_txt[z])
        ws_prod.write_number(r, 4, pr.revenue, f_vnd[z])
        ws_prod.write_number(r, 5, pr.units_sold, f_int[z])
        if pr.distinct_orders is not None:
            ws_prod.write_number(r, 6, pr.distinct_orders, f_int[z])
        else:
            ws_prod.write_blank(r, 6, None, f_int[z])
        ws_prod.write_formula(
            r, 7, f"=IFERROR(E{excel_r}/$E${prod_tot_row + 1},0)", f_pct[z], pr.revenue_share_ratio
        )
        if pr.growth_ratio is not None:
            ws_prod.write_number(r, 8, pr.growth_ratio, f_spct[z])
        else:
            ws_prod.write_blank(r, 8, None, f_spct[z])
        ws_prod.write_string(r, 9, _safe_str(pr.sales_tier_label), f_txt[z])

        if bundle.can_view_cost:
            if pr.cogs is not None and pr.cost_covered_revenue is not None and pr.gross_profit is not None:
                ws_prod.write_number(r, 10, pr.cost_covered_revenue, f_vnd[z])
                ws_prod.write_number(r, 11, pr.cogs, f_vnd[z])
                ws_prod.write_formula(r, 12, f"=K{excel_r}-L{excel_r}", f_vnd[z], pr.gross_profit)
                if pr.cost_covered_revenue > 0 and pr.gross_margin_ratio is not None:
                    ws_prod.write_formula(r, 13, f'=IFERROR(M{excel_r}/K{excel_r},"")', f_pct[z], pr.gross_margin_ratio)
                else:
                    ws_prod.write_blank(r, 13, None, f_pct[z])
            else:
                ws_prod.write_blank(r, 10, None, f_vnd[z])
                ws_prod.write_blank(r, 11, None, f_vnd[z])
                ws_prod.write_blank(r, 12, None, f_vnd[z])
                ws_prod.write_blank(r, 13, None, f_pct[z])

    if bundle.product_rows:
        s_ex = prod_data_start + 1
        e_ex = prod_data_end + 1
        t_ex = prod_tot_row + 1
        ws_prod.set_row(prod_tot_row, 24)
        ws_prod.write_string(prod_tot_row, 0, "", f_tot_center)
        ws_prod.write_string(prod_tot_row, 1, "TỔNG", f_tot_lbl)
        ws_prod.write_string(prod_tot_row, 2, f"Tổng {len(bundle.product_rows)} mặt hàng sau lọc", f_tot_lbl)
        ws_prod.write_string(prod_tot_row, 3, "", f_tot_lbl)
        ws_prod.write_formula(prod_tot_row, 4, f"=SUM(E{s_ex}:E{e_ex})", f_tot_int, sum(p.revenue for p in bundle.product_rows))
        ws_prod.write_formula(prod_tot_row, 5, f"=SUM(F{s_ex}:F{e_ex})", f_tot_int, sum(p.units_sold for p in bundle.product_rows))
        # NEVER sum product orders into total distinct orders!
        ws_prod.write_string(prod_tot_row, 6, "Không cộng dồn", f_tot_center)
        ws_prod.write_formula(prod_tot_row, 7, f"=SUM(H{s_ex}:H{e_ex})", f_tot_pct, 1.0 if bundle.total_revenue > 0 else 0.0)
        ws_prod.write_blank(prod_tot_row, 8, None, f_tot_spct)
        ws_prod.write_string(prod_tot_row, 9, "", f_tot_lbl)
        if bundle.can_view_cost:
            sum_cov = sum(p.cost_covered_revenue for p in bundle.product_rows if p.cost_covered_revenue is not None)
            sum_cogs = sum(p.cogs for p in bundle.product_rows if p.cogs is not None)
            sum_gp = sum(p.gross_profit for p in bundle.product_rows if p.gross_profit is not None)
            if sum_cov > 0:
                ws_prod.write_formula(prod_tot_row, 10, f"=SUM(K{s_ex}:K{e_ex})", f_tot_int, sum_cov)
                ws_prod.write_formula(prod_tot_row, 11, f"=SUM(L{s_ex}:L{e_ex})", f_tot_int, sum_cogs)
                ws_prod.write_formula(prod_tot_row, 12, f"=SUM(M{s_ex}:M{e_ex})", f_tot_int, sum_gp)
                # Ratio-of-sums gross margin (NEVER simple average of margins!)
                ws_prod.write_formula(
                    prod_tot_row, 13, f'=IFERROR(M{t_ex}/K{t_ex},"")', f_tot_pct, _safe_ratio(sum_gp, sum_cov)
                )
            else:
                for col_i in (10, 11, 12, 13):
                    ws_prod.write_blank(prod_tot_row, col_i, None, f_tot_int if col_i < 13 else f_tot_pct)

        ws_prod.autofilter(prod_hdr_row, 0, prod_data_end, last_prod_col)
        ws_prod.conditional_format(prod_data_start, 8, prod_data_end, 8, {"type": "cell", "criteria": ">", "value": 0, "format": f_cf_pos})
        ws_prod.conditional_format(prod_data_start, 8, prod_data_end, 8, {"type": "cell", "criteria": "<", "value": 0, "format": f_cf_neg})
        if bundle.can_view_cost:
            ws_prod.conditional_format(prod_data_start, 12, prod_data_end, 12, {"type": "cell", "criteria": "<", "value": 0, "format": f_cf_neg})
            ws_prod.conditional_format(prod_data_start, 13, prod_data_end, 13, {"type": "cell", "criteria": "<", "value": 0, "format": f_cf_neg})
            ws_prod.conditional_format(prod_data_start, 13, prod_data_end, 13, {"type": "cell", "criteria": "between", "minimum": 0, "maximum": 0.1, "format": f_cf_warn})
    else:
        ws_prod.merge_range(prod_data_start, 0, prod_data_start, last_prod_col, "Không có sản phẩm phát sinh doanh thu trong phạm vi lọc hiện tại.", f_notice)

    prod_widths = [7, 15, 34, 18, 18, 13, 14, 14, 14, 18]
    if bundle.can_view_cost:
        prod_widths.extend([18, 18, 18, 14])
    for c_idx, w in enumerate(prod_widths):
        ws_prod.set_column(c_idx, c_idx, w)
    ws_prod.freeze_panes(prod_data_start, 3)
    _apply_print_defaults(ws_prod, title_rows=(prod_hdr_row, prod_hdr_row), fit_tall=0)

    # =========================================================================
    # SHEET 4: Nhóm hàng
    # =========================================================================
    ws_cat = wb.add_worksheet("Nhóm hàng")
    included_sheet_links.append(("Nhóm hàng", f"Cơ cấu đóng góp {len(bundle.category_rows)} nhóm hàng đối soát 100% kèm biểu đồ"))

    cat_headers = [
        "Nhóm hàng",
        "Doanh thu thuần (VND)",
        "Số lượng bán",
        "Số đơn có nhóm hàng",
        "Số mặt hàng",
        "Tỷ trọng DT (%)",
    ]
    if bundle.can_view_cost:
        cat_headers.extend(["DT có giá vốn (VND)", "Giá vốn (VND)", "Lãi gộp (VND)", "Biên lãi gộp (%)"])
    last_cat_col = len(cat_headers) - 1
    cat_banner_title = (
        "CƠ CẤU DOANH THU & LÃI GỘP THEO NHÓM HÀNG"
        if bundle.can_view_cost
        else "CƠ CẤU DOANH THU THEO NHÓM HÀNG"
    )
    ws_cat.merge_range(0, 0, 0, max(last_cat_col, 7), _safe_str(cat_banner_title), f_banner_title)
    ws_cat.set_row(0, 28)
    ws_cat.merge_range(1, 0, 1, max(last_cat_col, 7), _safe_str(f"Kỳ: {period_text} · Chi nhánh: {bundle.location_label}"), f_banner_sub)
    ws_cat.set_row(1, 20)

    cat_hdr_row = 3
    ws_cat.set_row(cat_hdr_row, 26)
    for c_idx, h_lbl in enumerate(cat_headers):
        ws_cat.write_string(cat_hdr_row, c_idx, _safe_str(h_lbl), f_th_left if c_idx == 0 else f_th)

    cat_data_start = cat_hdr_row + 1
    cat_data_end = cat_data_start + len(bundle.category_rows) - 1
    cat_tot_row = cat_data_end + 1 if bundle.category_rows else cat_data_start

    for i, cr in enumerate(bundle.category_rows):
        r = cat_data_start + i
        z = i % 2
        excel_r = r + 1
        ws_cat.set_row(r, 21)
        ws_cat.write_string(r, 0, _safe_str(cr.category), f_txt[z])
        ws_cat.write_number(r, 1, cr.revenue, f_vnd[z])
        ws_cat.write_number(r, 2, cr.units_sold, f_int[z])
        ws_cat.write_number(r, 3, cr.orders_count, f_int[z])
        ws_cat.write_number(r, 4, cr.product_count, f_int[z])
        ws_cat.write_formula(r, 5, f"=IFERROR(B{excel_r}/$B${cat_tot_row + 1},0)", f_pct[z], cr.revenue_share_ratio)
        if bundle.can_view_cost:
            if cr.cogs is not None and cr.cost_covered_revenue is not None and cr.gross_profit is not None:
                ws_cat.write_number(r, 6, cr.cost_covered_revenue, f_vnd[z])
                ws_cat.write_number(r, 7, cr.cogs, f_vnd[z])
                ws_cat.write_formula(r, 8, f"=G{excel_r}-H{excel_r}", f_vnd[z], cr.gross_profit)
                if cr.cost_covered_revenue > 0 and cr.gross_margin_ratio is not None:
                    ws_cat.write_formula(r, 9, f'=IFERROR(I{excel_r}/G{excel_r},"")', f_pct[z], cr.gross_margin_ratio)
                else:
                    ws_cat.write_blank(r, 9, None, f_pct[z])
            else:
                for col_i in (6, 7, 8, 9):
                    ws_cat.write_blank(r, col_i, None, f_vnd[z] if col_i < 9 else f_pct[z])

    if bundle.category_rows:
        s_ex = cat_data_start + 1
        e_ex = cat_data_end + 1
        t_ex = cat_tot_row + 1
        ws_cat.set_row(cat_tot_row, 24)
        ws_cat.write_string(cat_tot_row, 0, "Tổng cộng", f_tot_lbl)
        ws_cat.write_formula(cat_tot_row, 1, f"=SUM(B{s_ex}:B{e_ex})", f_tot_int, sum(c.revenue for c in bundle.category_rows))
        ws_cat.write_formula(cat_tot_row, 2, f"=SUM(C{s_ex}:C{e_ex})", f_tot_int, sum(c.units_sold for c in bundle.category_rows))
        ws_cat.write_string(cat_tot_row, 3, "Không cộng dồn", f_tot_center)
        ws_cat.write_formula(cat_tot_row, 4, f"=SUM(E{s_ex}:E{e_ex})", f_tot_int, sum(c.product_count for c in bundle.category_rows))
        ws_cat.write_formula(cat_tot_row, 5, f"=SUM(F{s_ex}:F{e_ex})", f_tot_pct, 1.0 if bundle.total_revenue > 0 else 0.0)
        if bundle.can_view_cost:
            sum_cov = sum(c.cost_covered_revenue for c in bundle.category_rows if c.cost_covered_revenue is not None)
            sum_cogs = sum(c.cogs for c in bundle.category_rows if c.cogs is not None)
            sum_gp = sum(c.gross_profit for c in bundle.category_rows if c.gross_profit is not None)
            if sum_cov > 0:
                ws_cat.write_formula(cat_tot_row, 6, f"=SUM(G{s_ex}:G{e_ex})", f_tot_int, sum_cov)
                ws_cat.write_formula(cat_tot_row, 7, f"=SUM(H{s_ex}:H{e_ex})", f_tot_int, sum_cogs)
                ws_cat.write_formula(cat_tot_row, 8, f"=SUM(I{s_ex}:I{e_ex})", f_tot_int, sum_gp)
                ws_cat.write_formula(cat_tot_row, 9, f'=IFERROR(I{t_ex}/G{t_ex},"")', f_tot_pct, _safe_ratio(sum_gp, sum_cov))
            else:
                for col_i in (6, 7, 8, 9):
                    ws_cat.write_blank(cat_tot_row, col_i, None, f_tot_int if col_i < 9 else f_tot_pct)

        ws_cat.autofilter(cat_hdr_row, 0, cat_data_end, last_cat_col)

        # Horizontal Bar Chart ranking categories
        cat_chart = wb.add_chart({"type": "bar"})
        chart_end = min(cat_data_end, cat_data_start + 9)
        cat_chart.add_series(
            {
                "name": "Doanh thu (VND)",
                "categories": ["Nhóm hàng", cat_data_start, 0, chart_end, 0],
                "values": ["Nhóm hàng", cat_data_start, 1, chart_end, 1],
                "fill": {"color": _TEAL},
            }
        )
        max_cat_rev = max((c.revenue for c in bundle.category_rows), default=0)
        bar_axis_fmt = (
            '#,##0,," tr"'
            if max_cat_rev >= 10_000_000
            else ('#,##0," k"' if max_cat_rev >= 100_000 else "#,##0")
        )
        cat_chart.set_title({"name": "Xếp hạng nhóm hàng theo doanh thu (VND)", "name_font": {"name": "Calibri", "size": 11, "bold": True, "color": _NAVY}})
        cat_chart.set_x_axis({"num_format": bar_axis_fmt, "num_font": {"size": 8.5}, "major_gridlines": {"visible": True, "line": {"color": "#E2E8F0"}}})
        cat_chart.set_y_axis({"reverse": True, "num_font": {"size": 9}})
        cat_chart.set_legend({"none": True})
        cat_chart.set_size({"width": 520, "height": 320})
        ws_cat.insert_chart(cat_tot_row + 2, 0, cat_chart)
    else:
        ws_cat.merge_range(cat_data_start, 0, cat_data_start, last_cat_col, "Không có dữ liệu nhóm hàng trong kỳ đang lọc.", f_notice)

    cat_widths = [24, 20, 14, 16, 13, 14]
    if bundle.can_view_cost:
        cat_widths.extend([20, 18, 18, 14])
    for c_idx, w in enumerate(cat_widths):
        ws_cat.set_column(c_idx, c_idx, w)
    ws_cat.freeze_panes(cat_data_start, 1)
    _apply_print_defaults(ws_cat, title_rows=(cat_hdr_row, cat_hdr_row), fit_tall=0)

    # =========================================================================
    # SHEET 5: Chi nhánh (ONLY if can_view_org)
    # =========================================================================
    if bundle.can_view_org:
        ws_branch = wb.add_worksheet("Chi nhánh")
        included_sheet_links.append(("Chi nhánh", "Hiệu suất từng chi nhánh và phần chưa gán chi nhánh để tổng khớp 100%"))
        br_headers = [
            "Hạng",
            "Mã chi nhánh",
            "Tên chi nhánh",
            "Loại hình",
            "Doanh thu thuần (VND)",
            "Số đơn hàng",
            "Số lượng bán",
            "Giá trị đơn TB (VND)",
            "Tỷ trọng DT (%)",
            "Tăng trưởng (%)",
        ]
        if bundle.can_view_cost:
            br_headers.extend(
                [
                    "Giá vốn ghi nhận (VND)",
                    "Lãi gộp (VND)",
                    "Biên lãi gộp (%)",
                ]
            )
        last_br_col = len(br_headers) - 1
        ws_branch.merge_range(0, 0, 0, last_br_col, _safe_str("HIỆU SUẤT KINH DOANH THEO CHI NHÁNH"), f_banner_title)
        ws_branch.set_row(0, 28)
        sub_note = f"Kỳ: {period_text} · Tỷ lệ phủ gắn chi nhánh: {bundle.branch_coverage_pct:.1f}%"
        if bundle.filters.category or bundle.filters.channel or bundle.filters.product_id:
            sub_note += " · Lưu ý: Bảng chi nhánh tổng hợp theo kỳ và phạm vi chi nhánh (không cắt theo nhóm/kênh/sản phẩm)"
        ws_branch.merge_range(1, 0, 1, last_br_col, _safe_str(sub_note), f_banner_sub)
        ws_branch.set_row(1, 20)

        if bundle.branch_applicable and bundle.branch_rows:
            br_hdr_row = 3
            ws_branch.set_row(br_hdr_row, 26)
            for c_idx, h_lbl in enumerate(br_headers):
                ws_branch.write_string(br_hdr_row, c_idx, _safe_str(h_lbl), f_th_left if c_idx in (1, 2, 3) else f_th)

            br_start = br_hdr_row + 1
            br_end = br_start + len(bundle.branch_rows) - 1
            br_tot = br_end + 1
            for i, br in enumerate(bundle.branch_rows):
                r = br_start + i
                z = i % 2
                ex_r = r + 1
                ws_branch.set_row(r, 21)
                if br.rank is not None:
                    ws_branch.write_number(r, 0, br.rank, f_center[z])
                else:
                    ws_branch.write_string(r, 0, "—", f_center[z])
                ws_branch.write_string(r, 1, _safe_str(br.location_code), f_code[z])
                ws_branch.write_string(r, 2, _safe_str(br.location_name), f_txt[z])
                ws_branch.write_string(r, 3, _safe_str(br.location_type), f_txt[z])
                ws_branch.write_number(r, 4, br.revenue, f_vnd[z])
                ws_branch.write_number(r, 5, br.orders_count, f_int[z])
                ws_branch.write_number(r, 6, br.units_sold, f_int[z])
                if br.orders_count > 0 and br.aov is not None:
                    ws_branch.write_formula(r, 7, f'=IFERROR(ROUND(E{ex_r}/F{ex_r},0),"")', f_vnd[z], br.aov)
                else:
                    ws_branch.write_blank(r, 7, None, f_vnd[z])
                ws_branch.write_formula(r, 8, f"=IFERROR(E{ex_r}/$E${br_tot + 1},0)", f_pct[z], br.share_ratio)
                if br.growth_ratio is not None:
                    ws_branch.write_number(r, 9, br.growth_ratio, f_spct[z])
                else:
                    ws_branch.write_blank(r, 9, None, f_spct[z])
                if bundle.can_view_cost:
                    if br.cogs is not None:
                        ws_branch.write_number(r, 10, br.cogs, f_vnd[z])
                    else:
                        ws_branch.write_blank(r, 10, None, f_vnd[z])
                    if br.gross_profit is not None:
                        ws_branch.write_number(r, 11, br.gross_profit, f_vnd[z])
                    else:
                        ws_branch.write_blank(r, 11, None, f_vnd[z])
                    if br.gross_margin_ratio is not None:
                        ws_branch.write_number(r, 12, br.gross_margin_ratio, f_pct[z])
                    else:
                        ws_branch.write_blank(r, 12, None, f_pct[z])

            s_ex = br_start + 1
            e_ex = br_end + 1
            t_ex = br_tot + 1
            tot_br_rev = sum(b.revenue for b in bundle.branch_rows)
            tot_br_ord = sum(b.orders_count for b in bundle.branch_rows)
            tot_br_qty = sum(b.units_sold for b in bundle.branch_rows)
            ws_branch.set_row(br_tot, 24)
            ws_branch.write_string(br_tot, 0, "", f_tot_center)
            ws_branch.write_string(br_tot, 1, "TỔNG", f_tot_lbl)
            ws_branch.write_string(br_tot, 2, "Tổng toàn phạm vi chi nhánh được phép", f_tot_lbl)
            ws_branch.write_string(br_tot, 3, "", f_tot_lbl)
            ws_branch.write_formula(br_tot, 4, f"=SUM(E{s_ex}:E{e_ex})", f_tot_int, tot_br_rev)
            ws_branch.write_formula(br_tot, 5, f"=SUM(F{s_ex}:F{e_ex})", f_tot_int, tot_br_ord)
            ws_branch.write_formula(br_tot, 6, f"=SUM(G{s_ex}:G{e_ex})", f_tot_int, tot_br_qty)
            if tot_br_ord > 0:
                ws_branch.write_formula(
                    br_tot, 7, f'=IFERROR(ROUND(E{t_ex}/F{t_ex},0),"")', f_tot_int, compute_average_order_value_int(tot_br_rev, tot_br_ord)
                )
            else:
                ws_branch.write_blank(br_tot, 7, None, f_tot_int)
            ws_branch.write_formula(br_tot, 8, f"=SUM(I{s_ex}:I{e_ex})", f_tot_pct, 1.0 if tot_br_rev > 0 else 0.0)
            ws_branch.write_blank(br_tot, 9, None, f_tot_pct)
            if bundle.can_view_cost:
                br_cogs_list = [b.cogs for b in bundle.branch_rows if b.cogs is not None]
                br_gp_list = [b.gross_profit for b in bundle.branch_rows if b.gross_profit is not None]
                br_cov_sum = sum(b.cost_covered_revenue for b in bundle.branch_rows if b.cost_covered_revenue is not None)
                if br_cogs_list and br_gp_list and br_cov_sum > 0:
                    tot_b_cogs = sum(br_cogs_list)
                    tot_b_gp = sum(br_gp_list)
                    tot_b_margin = _safe_ratio(tot_b_gp, br_cov_sum)
                    ws_branch.write_formula(br_tot, 10, f"=SUM(K{s_ex}:K{e_ex})", f_tot_int, tot_b_cogs)
                    ws_branch.write_formula(br_tot, 11, f"=SUM(L{s_ex}:L{e_ex})", f_tot_int, tot_b_gp)
                    if tot_b_margin is not None:
                        ws_branch.write_formula(
                            br_tot, 12, f'=IFERROR(L{t_ex}/(K{t_ex}+L{t_ex}),"")', f_tot_pct, tot_b_margin
                        )
                    else:
                        ws_branch.write_blank(br_tot, 12, None, f_tot_pct)
                else:
                    ws_branch.write_blank(br_tot, 10, None, f_tot_int)
                    ws_branch.write_blank(br_tot, 11, None, f_tot_int)
                    ws_branch.write_blank(br_tot, 12, None, f_tot_pct)
                ws_branch.conditional_format(br_start, 11, br_end, 11, {"type": "cell", "criteria": "<", "value": 0, "format": f_cf_neg})
                ws_branch.conditional_format(br_start, 12, br_end, 12, {"type": "cell", "criteria": "<", "value": 0, "format": f_cf_neg})

            ws_branch.conditional_format(br_start, 9, br_end, 9, {"type": "cell", "criteria": ">", "value": 0, "format": f_cf_pos})
            ws_branch.conditional_format(br_start, 9, br_end, 9, {"type": "cell", "criteria": "<", "value": 0, "format": f_cf_neg})
            ws_branch.autofilter(br_hdr_row, 0, br_end, last_br_col)
            ws_branch.freeze_panes(br_start, 3)
            _apply_print_defaults(ws_branch, title_rows=(br_hdr_row, br_hdr_row), fit_tall=0)
        else:
            ws_branch.merge_range(
                3,
                0,
                4,
                last_br_col,
                _safe_str(
                    f"Trạng thái phân bổ chi nhánh: Chưa đủ dữ liệu ánh xạ ({bundle.branch_coverage_pct:.1f}%). "
                    f"{bundle.branch_reason_vi}"
                ),
                f_notice,
            )
            _apply_print_defaults(ws_branch, fit_tall=1)

        br_widths = [7, 26, 36, 14, 20, 14, 14, 20, 14, 14]
        if bundle.can_view_cost:
            br_widths.extend([20, 20, 15])
        for c_idx, w in enumerate(br_widths):
            ws_branch.set_column(c_idx, c_idx, w)

    # =========================================================================
    # SHEET 6: Tồn kho & hạn dùng (ONLY if can_view_inventory)
    # =========================================================================
    if bundle.can_view_inventory:
        ws_inv = wb.add_worksheet("Tồn kho & hạn dùng")
        included_sheet_links.append(("Tồn kho & hạn dùng", f"Số tồn hiện tại & trạng thái hạn dùng đánh giá tại {_fmt_date_vi(bundle.inventory_as_of_date)}"))
        inv_headers = [
            "Mã sản phẩm",
            "Tên sản phẩm",
            "Nhóm hàng",
            "Chi nhánh",
            "Tồn hiện tại",
            "Có thể bán",
            "Ngưỡng cảnh báo",
            "Tốc độ bán/ngày",
            "Số ngày phủ ước tính",
            "Hạn dùng sớm nhất",
            "Số ngày còn lại",
            "SL cận hạn 30N / Quá hạn",
            "Trạng thái tồn & hạn",
        ]
        last_inv_col = len(inv_headers) - 1
        ws_inv.merge_range(0, 0, 0, last_inv_col, _safe_str("TỒN KHO HIỆN TẠI & THEO DÕI HẠN DÙNG"), f_banner_title)
        ws_inv.set_row(0, 28)
        ws_inv.merge_range(
            1,
            0,
            1,
            last_inv_col,
            _safe_str(
                f"MỐC ĐÁNH GIÁ TỒN KHO & HẠN DÙNG: {_fmt_date_vi(bundle.inventory_as_of_date)} "
                f"(tách biệt với kỳ doanh số {period_text} dùng để tính tốc độ bán)"
            ),
            f_teal_notice,
        )
        ws_inv.set_row(1, 24)

        if bundle.has_stock_data and bundle.inventory_rows:
            if not bundle.has_lot_data:
                ws_inv.merge_range(
                    2,
                    0,
                    2,
                    last_inv_col,
                    _safe_str(
                        "Lưu ý: Hệ thống chưa ghi nhận dữ liệu lô và ngày hết hạn — trạng thái này khác với việc không có hàng cận hạn. Vui lòng nhập lô hàng tại Cố vấn kinh doanh."
                    ),
                    f_notice,
                )
                ws_inv.set_row(2, 24)
                inv_hdr_row = 4
            else:
                inv_hdr_row = 3

            ws_inv.set_row(inv_hdr_row, 28)
            for c_idx, h_lbl in enumerate(inv_headers):
                ws_inv.write_string(inv_hdr_row, c_idx, _safe_str(h_lbl), f_th_left if c_idx in (0, 1, 2, 3, 12) else f_th)

            inv_start = inv_hdr_row + 1
            inv_end = inv_start + len(bundle.inventory_rows) - 1
            for i, ir in enumerate(bundle.inventory_rows):
                r = inv_start + i
                z = i % 2
                ws_inv.set_row(r, _estimate_wrap_height([ir.product_name, ir.status_label], [30, 28], base=20.0))
                ws_inv.write_string(r, 0, _safe_str(ir.product_id), f_code[z])
                ws_inv.write_string(r, 1, _safe_str(ir.product_name), f_txt[z])
                ws_inv.write_string(r, 2, _safe_str(ir.category), f_txt[z])
                ws_inv.write_string(r, 3, _safe_str(ir.location_name), f_txt[z])
                ws_inv.write_number(r, 4, ir.on_hand, f_int[z])
                ws_inv.write_number(r, 5, ir.sellable, f_int[z])
                if ir.reorder_level is not None:
                    ws_inv.write_number(r, 6, ir.reorder_level, f_int[z])
                else:
                    ws_inv.write_blank(r, 6, None, f_int[z])
                ws_inv.write_number(r, 7, ir.daily_velocity, f_dec1[z])
                if ir.days_of_cover is not None:
                    ws_inv.write_number(r, 8, ir.days_of_cover, f_dec1[z])
                else:
                    ws_inv.write_blank(r, 8, None, f_dec1[z])
                if ir.earliest_expiry is not None:
                    ws_inv.write_datetime(
                        r, 9, datetime(ir.earliest_expiry.year, ir.earliest_expiry.month, ir.earliest_expiry.day), f_date[z]
                    )
                    if ir.days_until_expiry is not None:
                        ws_inv.write_number(r, 10, ir.days_until_expiry, f_int[z])
                    else:
                        ws_inv.write_blank(r, 10, None, f_int[z])
                else:
                    ws_inv.write_blank(r, 9, None, f_date[z])
                    ws_inv.write_blank(r, 10, None, f_int[z])
                if bundle.has_lot_data:
                    ws_inv.write_number(r, 11, ir.near_30d_or_expired_units, f_int[z])
                else:
                    ws_inv.write_blank(r, 11, None, f_int[z])
                ws_inv.write_string(r, 12, _safe_str(ir.status_label), f_txt[z])

            ws_inv.autofilter(inv_hdr_row, 0, inv_end, last_inv_col)
            ws_inv.conditional_format(inv_start, 4, inv_end, 4, {"type": "cell", "criteria": "<=", "value": 0, "format": f_cf_neg})
            if bundle.has_lot_data:
                first_inv_ex = inv_start + 1
                ws_inv.conditional_format(
                    inv_start,
                    10,
                    inv_end,
                    10,
                    {"type": "formula", "criteria": f"=AND(ISNUMBER(K{first_inv_ex}),K{first_inv_ex}<=7)", "format": f_cf_neg},
                )
                ws_inv.conditional_format(
                    inv_start,
                    10,
                    inv_end,
                    10,
                    {"type": "formula", "criteria": f"=AND(ISNUMBER(K{first_inv_ex}),K{first_inv_ex}>=8,K{first_inv_ex}<=30)", "format": f_cf_warn},
                )
            ws_inv.freeze_panes(inv_start, 2)
            _apply_print_defaults(ws_inv, title_rows=(inv_hdr_row, inv_hdr_row), fit_tall=0)
        else:
            ws_inv.merge_range(
                3,
                0,
                5,
                last_inv_col,
                _safe_str(
                    "Hiện tại hệ thống chưa ghi nhận bản ghi số dư tồn kho hoặc lô hạn dùng trong phạm vi lọc.\n"
                    "Trạng thái chưa có dữ liệu KHÔNG có nghĩa là không có rủi ro thiếu hàng hoặc cận hạn.\n"
                    "Hành động đề xuất: Cập nhật tồn kho tại mục Sản phẩm & Kho và nhập danh sách lô/hạn dùng tại Cố vấn kinh doanh."
                ),
                f_notice,
            )
            _apply_print_defaults(ws_inv, fit_tall=1)

        for c_idx, w in enumerate([14, 30, 18, 20, 13, 13, 14, 14, 15, 15, 13, 16, 28]):
            ws_inv.set_column(c_idx, c_idx, w)

    # =========================================================================
    # SHEET 7: Việc ưu tiên
    # =========================================================================
    ws_act = wb.add_worksheet("Việc ưu tiên")
    included_sheet_links.append(("Việc ưu tiên", f"{len(bundle.action_rows)} đề xuất hành động có căn cứ số liệu"))
    act_headers = [
        "Mức ưu tiên",
        "Đề xuất hành động",
        "Mã SP",
        "Sản phẩm",
        "Nhóm hàng",
        "Chi nhánh",
        "Lý do & Số liệu căn cứ",
        "Bước tiếp theo nên cân nhắc",
        "Điểm cần kiểm tra / Thiếu dữ liệu",
    ]
    last_act_col = len(act_headers) - 1
    ws_act.merge_range(0, 0, 0, last_act_col, _safe_str("DANH SÁCH VIỆC CẦN XỬ LÝ ƯU TIÊN"), f_banner_title)
    ws_act.set_row(0, 28)
    ws_act.merge_range(
        1,
        0,
        1,
        last_act_col,
        _safe_str(
            f"Kỳ doanh số: {period_text} · Mốc tồn & hạn: {_fmt_date_vi(bundle.inventory_as_of_date)} · "
            "Các đề xuất chỉ mang tính hỗ trợ quyết định, không tự động đặt hàng hay thay đổi giá."
        ),
        f_banner_sub,
    )
    ws_act.set_row(1, 20)

    act_hdr_row = 3
    ws_act.set_row(act_hdr_row, 26)
    for c_idx, h_lbl in enumerate(act_headers):
        ws_act.write_string(act_hdr_row, c_idx, _safe_str(h_lbl), f_th_left if c_idx != 0 else f_th)

    act_start = act_hdr_row + 1
    if bundle.action_rows:
        act_end = act_start + len(bundle.action_rows) - 1
        for i, ar in enumerate(bundle.action_rows):
            r = act_start + i
            z = i % 2
            ws_act.set_row(
                r,
                _estimate_wrap_height(
                    [ar.product_name, ar.reason_and_evidence, ar.next_step, ar.missing_inputs],
                    [26, 42, 34, 28],
                    base=24.0,
                ),
            )
            prio_fmt = (
                f_prio_high
                if ar.priority_level == "HIGH"
                else (f_prio_med if ar.priority_level == "MEDIUM" else f_center[z])
            )
            ws_act.write_string(r, 0, _safe_str(ar.priority_label), prio_fmt)
            ws_act.write_string(r, 1, _safe_str(ar.action_label), f_txt[z])
            ws_act.write_string(r, 2, _safe_str(ar.product_id), f_code[z])
            ws_act.write_string(r, 3, _safe_str(ar.product_name), f_txt[z])
            ws_act.write_string(r, 4, _safe_str(ar.category), f_txt[z])
            ws_act.write_string(r, 5, _safe_str(ar.location_name), f_txt[z])
            ws_act.write_string(r, 6, _safe_str(ar.reason_and_evidence), f_txt[z])
            ws_act.write_string(r, 7, _safe_str(ar.next_step), f_txt[z])
            ws_act.write_string(r, 8, _safe_str(ar.missing_inputs), f_txt[z])
        ws_act.autofilter(act_hdr_row, 0, act_end, last_act_col)
        ws_act.freeze_panes(act_start, 2)
        _apply_print_defaults(ws_act, title_rows=(act_hdr_row, act_hdr_row), fit_tall=0)
    else:
        ws_act.merge_range(act_start, 0, act_start, last_act_col, "Chưa phát sinh đầu việc ưu tiên trong phạm vi bộ lọc hiện tại.", f_notice)
        _apply_print_defaults(ws_act, fit_tall=1)

    for c_idx, w in enumerate([14, 24, 13, 26, 16, 18, 42, 34, 28]):
        ws_act.set_column(c_idx, c_idx, w)

    # =========================================================================
    # SHEET 8: Thông tin báo cáo
    # =========================================================================
    ws_meta = wb.add_worksheet("Thông tin báo cáo")
    included_sheet_links.append(("Thông tin báo cáo", "Bộ lọc áp dụng, định nghĩa chỉ số, quy tắc làm tròn và mốc đối chiếu"))
    ws_meta.merge_range(0, 0, 0, 2, _safe_str("THÔNG TIN BÁO CÁO & ĐỐI CHIẾU NGHIỆP VỤ"), f_banner_title)
    ws_meta.set_row(0, 28)
    ws_meta.merge_range(1, 0, 1, 2, _safe_str(f"Bán Lẻ Thông Minh · Tạo lúc {generated_text}"), f_banner_sub)
    ws_meta.set_row(1, 20)

    compare_labels_vi = {
        "none": "Không so sánh",
        "previous_period": "Kỳ liền trước",
        "same_period_last_year": "Cùng kỳ năm trước",
    }
    grain_labels_vi = {"day": "Theo ngày", "week": "Theo tuần", "month": "Theo tháng", "year": "Theo năm"}

    meta_sections: list[tuple[str, list[tuple[str, str]]]] = [
        (
            "1. Phạm vi và bộ lọc đã áp dụng",
            [
                ("Tên báo cáo", bundle.report_title),
                ("Kỳ dữ liệu bán hàng", period_text),
                (
                    "Kỳ đối chiếu",
                    f"{_fmt_date_vi(bundle.comparison_period.start_date)} – {_fmt_date_vi(bundle.comparison_period.end_date)} ({compare_labels_vi.get(bundle.filters.compare_mode, bundle.filters.compare_mode)})"
                    if bundle.comparison_period
                    else compare_labels_vi.get(bundle.filters.compare_mode, "Không so sánh"),
                ),
                ("Độ chi tiết chuỗi thời gian", grain_labels_vi.get(bundle.grain, bundle.grain)),
                ("Chi nhánh", bundle.location_label),
                ("Nhóm hàng", bundle.filters.category or "Tất cả nhóm hàng"),
                ("Sản phẩm", bundle.filters.product_id or "Tất cả sản phẩm"),
                ("Kênh bán", bundle.filters.channel or "Tất cả kênh bán"),
                ("Quyền xem giá vốn / lãi gộp", "Có quyền xem" if bundle.can_view_cost else "Ẩn theo phân quyền"),
            ],
        ),
        (
            "2. Nguồn dữ liệu và mốc thời gian đối chiếu",
            [
                ("Thời điểm tạo tệp", generated_text),
                ("Nguồn dữ liệu bán hàng", f"{bundle.source_name} ({bundle.source_layer})"),
                (
                    "Thời điểm công bố dữ liệu bán hàng",
                    bundle.updated_at.astimezone(_VN_TZ).strftime("%d/%m/%Y %H:%M (GMT+7)")
                    if bundle.updated_at
                    else "Chưa ghi nhận",
                ),
                (
                    "Mốc đánh giá tồn kho & hạn dùng",
                    _fmt_date_vi(bundle.inventory_as_of_date) if bundle.can_view_inventory else "Không thuộc phạm vi quyền",
                ),
                (
                    "Tính đồng nhất đa nguồn",
                    "Báo cáo kết hợp số liệu doanh số theo kỳ và trạng thái tồn kho/hạn dùng tại ngày đánh giá riêng; hệ thống không khẳng định snapshot nguyên tử liên nguồn.",
                ),
                ("Phân loại dữ liệu (metadata kỹ thuật)", str(bundle.data_classification)),
                ("Phiên bản bộ chỉ số", METRIC_REGISTRY_VERSION),
                ("Mã đối chiếu phiên bản (snapshot_token)", bundle.snapshot_token),
            ],
        ),
        (
            "3. Định nghĩa chỉ số & quy tắc tính toán",
            [
                ("Doanh thu thuần", "Tổng giá trị bán hàng hợp lệ (đã trừ hoàn trả hoàn tất khi có dữ liệu). Đơn vị: VND, làm tròn số nguyên."),
                ("Giá trị đơn TB (AOV)", "Tính bằng Doanh thu thuần / Số đơn hàng hợp lệ (tính lại tại dòng tổng, không lấy trung bình cộng từng dòng)."),
                *(
                    [
                        (
                            "Lãi gộp & Biên lãi gộp",
                            "Lãi gộp = Doanh thu thuần có giá vốn trừ Giá vốn tương ứng. Biên lãi gộp = Tổng Lãi gộp / Tổng Doanh thu có giá vốn (không gọi là lợi nhuận ròng khi chưa trừ chi phí vận hành).",
                        )
                    ]
                    if bundle.can_view_cost
                    else []
                ),
                ("Xử lý dữ liệu thiếu", "Sản phẩm thiếu giá vốn hoặc kỳ trước bằng 0 được để trống, không thay bằng số 0 và không gây lỗi #DIV/0!."),
                ("Số đơn hàng theo sản phẩm / nhóm hàng", "Một đơn hàng có thể gồm nhiều mặt hàng khác nhau nên không cộng dồn cột 'Số đơn có SP' thành tổng số đơn toàn hệ thống."),
                ("Tỷ trọng đóng góp", "Tỷ trọng mỗi mặt hàng và nhóm hàng được tính trên tổng doanh thu toàn phạm vi sau khi áp dụng bộ lọc."),
            ],
        ),
        (
            "4. Giới hạn dữ liệu cần lưu ý",
            [(f"Lưu ý {idx + 1}", note) for idx, note in enumerate(bundle.honesty_notes_vi)],
        ),
    ]

    cur_r = 3
    for sec_title, rows_list in meta_sections:
        ws_meta.merge_range(cur_r, 0, cur_r, 2, _safe_str(sec_title), f_section)
        ws_meta.set_row(cur_r, 23)
        cur_r += 1
        for idx, (k_lbl, v_txt) in enumerate(rows_list):
            z = idx % 2
            ws_meta.set_row(cur_r, _estimate_wrap_height([k_lbl, v_txt], [34, 72], base=20.0))
            ws_meta.write_string(cur_r, 0, _safe_str(k_lbl), f_txt[z])
            ws_meta.merge_range(cur_r, 1, cur_r, 2, _safe_str(v_txt), f_txt[z])
            cur_r += 1
        cur_r += 1

    ws_meta.set_column(0, 0, 36)
    ws_meta.set_column(1, 2, 42)
    ws_meta.freeze_panes(3, 0)
    _apply_print_defaults(ws_meta, fit_tall=0)

    # =========================================================================
    # SHEET 1: Tổng quan (Executive Cover — Gridlines OFF, KPI Cards, 2 Native Charts, Links)
    # =========================================================================
    # Grid layout: 12 columns (A..L) with col G widened for internal sheet link names
    for col_i in range(12):
        ws_overview.set_column(col_i, col_i, 21.0 if col_i == 6 else 12.5)

    ws_overview.merge_range(0, 0, 0, 11, _safe_str("BÁN LẺ THÔNG MINH · BÁO CÁO TỔNG QUAN QUẢN TRỊ"), f_banner_title)
    ws_overview.set_row(0, 30)
    ws_overview.merge_range(
        1,
        0,
        1,
        11,
        _safe_str(f"Kỳ dữ liệu: {period_text}  |  Chi nhánh: {bundle.location_label}  |  Xuất lúc: {generated_text}"),
        f_banner_sub,
    )
    ws_overview.set_row(1, 20)

    ws_overview.merge_range(3, 0, 3, 11, _safe_str("1. CHỈ SỐ KINH DOANH CHÍNH"), f_section)
    ws_overview.set_row(3, 22)

    kpi_cards: list[dict[str, Any]] = [
        {
            "title": "DOANH THU THUẦN (VND)",
            "value": bundle.total_revenue,
            "kind": "vnd",
            "hero": True,
            "sub": (
                f"So kỳ: {_fmt_pct_ratio(bundle.revenue_growth_ratio, signed=True)}"
                if bundle.revenue_growth_ratio is not None
                else f"Kỳ {period_text}"
            ),
        },
        {
            "title": "SỐ ĐƠN HÀNG HỢP LỆ",
            "value": bundle.total_orders,
            "kind": "int",
            "hero": False,
            "sub": (
                f"So kỳ: {_fmt_pct_ratio(bundle.orders_growth_ratio, signed=True)}"
                if bundle.orders_growth_ratio is not None
                else "Đơn hàng phân biệt"
            ),
        },
        {
            "title": "SỐ LƯỢNG BÁN",
            "value": bundle.total_units,
            "kind": "int",
            "hero": False,
            "sub": f"{len(bundle.product_rows)} mặt hàng phát sinh",
        },
        {
            "title": "GIÁ TRỊ ĐƠN TB (VND)",
            "value": bundle.aov,
            "kind": "vnd",
            "hero": False,
            "sub": "Bình quân mỗi đơn hàng",
        },
    ]
    if bundle.can_view_cost:
        kpi_cards.extend(
            [
                {
                    "title": "LÃI GỘP (VND)",
                    "value": bundle.total_gross_profit,
                    "kind": "vnd",
                    "hero": False,
                    "sub": (
                        f"Phủ giá vốn {_fmt_pct_ratio(bundle.cost_coverage_ratio)}"
                        if bundle.total_gross_profit is not None
                        else "Chưa đủ dữ liệu giá vốn"
                    ),
                },
                {
                    "title": "BIÊN LÃI GỘP",
                    "value": bundle.gross_margin_ratio,
                    "kind": "pct",
                    "hero": False,
                    "sub": (
                        f"So kỳ: {'+' if bundle.margin_delta_pp > 0 else ''}{bundle.margin_delta_pp:.1f} đ%".replace(".", ",")
                        if bundle.margin_delta_pp is not None
                        else "Lãi gộp / DT có giá vốn"
                    ),
                },
            ]
        )

    # Render KPI Cards cleanly across 2 rows × 3 cards (or 1 row × 4 cards when 4 KPIs)
    ws_overview.set_row(5, 19)
    ws_overview.set_row(6, 28)
    ws_overview.set_row(7, 22)
    if len(kpi_cards) > 4:
        ws_overview.set_row(9, 19)
        ws_overview.set_row(10, 28)
        ws_overview.set_row(11, 22)

    card_span = 4 if len(kpi_cards) > 4 else 3
    for idx, card in enumerate(kpi_cards):
        row_block = 5 if (idx < (3 if len(kpi_cards) > 4 else 4)) else 9
        col_slot = (idx % 3) * 4 if len(kpi_cards) > 4 else idx * 3
        c0 = col_slot
        c1 = col_slot + card_span - 1
        is_hero = bool(card["hero"])
        ws_overview.merge_range(row_block, c0, row_block, c1, _safe_str(card["title"]), f_kpi_lbl_hero if is_hero else f_kpi_lbl)
        val = card["value"]
        if val is None:
            ws_overview.merge_range(row_block + 1, c0, row_block + 1, c1, "Chưa đủ dữ liệu", f_kpi_val_txt)
        elif card["kind"] == "pct":
            ws_overview.merge_range(row_block + 1, c0, row_block + 1, c1, float(val), f_kpi_val_pct)
        else:
            ws_overview.merge_range(
                row_block + 1, c0, row_block + 1, c1, int(val), f_kpi_val_hero if is_hero else f_kpi_val_vnd
            )
        ws_overview.merge_range(
            row_block + 2, c0, row_block + 2, c1, _safe_str(card["sub"]), f_kpi_sub_hero if is_hero else f_kpi_sub
        )

    chart_section_row = 13 if len(kpi_cards) > 4 else 9
    ws_overview.merge_range(chart_section_row, 0, chart_section_row, 11, _safe_str("2. BIỂU ĐỒ XU HƯỚNG & CƠ CẤU NHÓM HÀNG"), f_section)
    ws_overview.set_row(chart_section_row, 22)

    chart_anchor_row = chart_section_row + 1
    if bundle.trend_rows:
        ov_trend_chart = wb.add_chart({"type": "line"})
        ov_trend_chart.add_series(
            {
                "name": "Doanh thu kỳ hiện tại",
                "categories": ["Xu hướng", trend_data_start, 0, trend_data_end, 0],
                "values": ["Xu hướng", trend_data_start, 1, trend_data_end, 1],
                "line": {"color": _COBALT, "width": 2.25},
                "marker": {"type": "circle", "size": 3.5, "fill": {"color": _COBALT}},
            }
        )
        if has_comp:
            ov_trend_chart.add_series(
                {
                    "name": "Kỳ đối chiếu",
                    "categories": ["Xu hướng", trend_data_start, 0, trend_data_end, 0],
                    "values": ["Xu hướng", trend_data_start, 5, trend_data_end, 5],
                    "line": {"color": "#64748B", "width": 1.5, "dash_type": "dash"},
                }
            )
        ov_trend_chart.set_title({"name": "Xu hướng doanh thu thuần (VND)", "name_font": {"name": "Calibri", "size": 10.5, "bold": True, "color": _NAVY}})
        ov_trend_chart.set_y_axis({"num_format": "#,##0", "major_gridlines": {"visible": True, "line": {"color": "#E2E8F0"}}})
        ov_trend_chart.set_x_axis({"num_font": {"size": 8.5}})
        ov_trend_chart.set_legend({"position": "bottom"})
        ov_trend_chart.set_size({"width": 470, "height": 265})
        ws_overview.insert_chart(chart_anchor_row, 0, ov_trend_chart)

    if bundle.category_rows:
        ov_cat_chart = wb.add_chart({"type": "bar"})
        ov_cat_end = min(cat_data_end, cat_data_start + 7)
        ov_cat_chart.add_series(
            {
                "name": "Doanh thu (VND)",
                "categories": ["Nhóm hàng", cat_data_start, 0, ov_cat_end, 0],
                "values": ["Nhóm hàng", cat_data_start, 1, ov_cat_end, 1],
                "fill": {"color": _TEAL},
            }
        )
        ov_max_cat_rev = max((c.revenue for c in bundle.category_rows), default=0)
        ov_bar_axis_fmt = (
            '#,##0,," tr"'
            if ov_max_cat_rev >= 10_000_000
            else ('#,##0," k"' if ov_max_cat_rev >= 100_000 else "#,##0")
        )
        ov_cat_chart.set_title({"name": "Cơ cấu doanh thu theo nhóm hàng (VND)", "name_font": {"name": "Calibri", "size": 10.5, "bold": True, "color": _NAVY}})
        ov_cat_chart.set_x_axis({"num_format": ov_bar_axis_fmt, "num_font": {"size": 8}, "major_gridlines": {"visible": True, "line": {"color": "#E2E8F0"}}})
        ov_cat_chart.set_y_axis({"reverse": True, "num_font": {"size": 8.5}})
        ov_cat_chart.set_legend({"none": True})
        ov_cat_chart.set_size({"width": 465, "height": 265})
        ws_overview.insert_chart(chart_anchor_row, 6, ov_cat_chart)

    # Section 3: Key findings + Internal Sheet Links
    notes_row = chart_anchor_row + 15
    ws_overview.merge_range(notes_row, 0, notes_row, 5, _safe_str("3. ĐIỂM CẦN CHÚ Ý CÓ CĂN CỨ"), f_section)
    ws_overview.merge_range(notes_row, 6, notes_row, 11, _safe_str("4. ĐIỀU HƯỚNG CÁC TRANG CHI TIẾT"), f_section)
    ws_overview.set_row(notes_row, 22)

    findings_list: list[tuple[str, bool]] = [(f"• {t}", True) for t in bundle.opportunities_vi[:3]] + [
        (f"• {t}", False) for t in bundle.risks_vi[:3]
    ]
    if not findings_list:
        findings_list = [("• Chưa ghi nhận cảnh báo hay biến động nổi bật trong phạm vi lọc.", True)]

    max_bottom = max(len(findings_list), len(included_sheet_links))
    for i in range(max_bottom):
        r = notes_row + 1 + i
        left_txt = findings_list[i][0] if i < len(findings_list) else ""
        right_desc = included_sheet_links[i][1] if i < len(included_sheet_links) else ""
        ws_overview.set_row(r, _estimate_wrap_height([left_txt, right_desc], [64, 48], base=22.0))
        if i < len(findings_list):
            txt, is_pos = findings_list[i]
            ws_overview.merge_range(r, 0, r, 5, _safe_str(txt), f_bullet_ok if is_pos else f_bullet_risk)
        if i < len(included_sheet_links):
            sh_name, sh_desc = included_sheet_links[i]
            safe_ref = sh_name.replace("'", "''")
            ws_overview.write_url(r, 6, f"internal:'{safe_ref}'!A1", f_link, string=sh_name)
            ws_overview.merge_range(r, 7, r, 11, _safe_str(sh_desc), f_txt[i % 2])

    ws_overview.print_area(0, 0, notes_row + max_bottom + 1, 11)
    _apply_print_defaults(ws_overview, fit_tall=1)

    wb.close()
    return buf.getvalue()
