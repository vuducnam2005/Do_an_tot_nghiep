"""Business Health Engine service: Tier-1 deterministic 6-pillar scoring + Tier-2 grounded AI diagnosis (V5-P5)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import math
import secrets
import time
from typing import Any, Literal

import duckdb
from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.business_time import vietnam_date
from app.ai.conversational_schemas import AssistantCitationItem
from app.ai.llmops_service import (
    build_scope_security_hashes_in_tx,
    build_scoped_cache_key,
    check_quota_and_budget_in_tx,
    ensure_default_prompts_and_governance_in_tx,
    lookup_valid_cache_entry_in_tx,
    record_request_trace_in_tx,
    store_cache_entry_in_tx,
)
from app.ai.providers.base import AiProvider
from app.ai.providers.gemini import read_provider_usage_telemetry
from app.ai.rate_limiter import LocalAiRateLimiter
from app.ai.verifier import (
    EvidenceLedger,
    evaluate_pre_generation_abstain,
    extract_structured_llm_payload,
    sanitize_assistant_prose,
    verify_grounded_assistant_output,
)
from app.core.config import Settings
from app.core.errors import (
    AiProviderError,
    AiProviderTimeoutError,
    AiQuotaExceededError,
    AnalyticsValidationError,
    AppServiceError,
    LocationAccessDeniedError,
)
from app.data_pipeline.duckdb_rows import insert_rows
from app.data_pipeline.schemas import DataClassification
from app.db.session import session_scope
from app.ml.repository import ForecastRepository
from app.ml.scoped import ScopedForecastRepository
from app.modules.alerts.models import AlertEvent
from app.modules.analytics.dashboard_schemas import DashboardBranchOptionItem
from app.modules.analytics.live_overlay import compute_overlay_cutoff, load_live_sales_overlay_rows
from app.modules.analytics.models import BusinessTarget
from app.modules.analytics.repository import (
    _normalize_filter_text,
    _sql_literal,
    _validate_date_range,
    resolve_analytics_repository,
)
from app.modules.analytics.schemas import DateRange
from app.modules.anomalies.models import AnomalyDetectorRun, AnomalyEvent
from app.modules.auth.schemas import AuthUserPublic
from app.modules.finance.models import SalesCustomerReturn
from app.modules.health.models import BusinessHealthSnapshot
from app.modules.health.schemas import (
    BranchHealthScorecardItem,
    BusinessHealthAiDiagnosisRequest,
    BusinessHealthAiDiagnosisResponse,
    BusinessHealthOverviewResponse,
    HealthCostVisibility,
    HealthHistoryPoint,
    HealthPillarKey,
    HealthScopeMode,
)
from app.modules.health.scoring import (
    FORMULA_VERSION,
    HealthScoringInputs,
    compute_business_health_score,
)
from app.modules.inventory.models import StockBalance
from app.modules.metrics.service import _ResolvedMetricSource, _overlap_days, _resolve_source
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.branch_ops_models import BranchDailyClosing
from app.modules.organization.models import OrgChannelLocationMapping, OrgLocation
from app.modules.organization.service import ensure_org_baseline_for_namespace
from app.modules.products.models import InventoryItem, InventoryLocationStock, Product
from app.modules.products.profitability import (
    compute_product_profitability,
    user_can_view_cost,
)
from app.modules.quality.service import get_quality_overview
from app.modules.sales.models import OperationalSaleOrder
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.tenant.context import (
    enforce_tenant_quota,
    resolve_execution_tenant_context,
)

_HEALTH_AI_DISCLAIMER = (
    "Chẩn đoán sức khỏe doanh nghiệp được AI tổng hợp trực tiếp từ điểm số 6 trụ cột và số liệu đối chiếu trong kỳ chọn, "
    "chỉ mang tính hỗ trợ quyết định điều hành."
)

_HEALTH_AI_SYSTEM_INSTRUCTION = """Bạn là cố vấn phân tích sức khỏe tài chính và vận hành bán lẻ viết bằng tiếng Việt chuẩn mực cho ban lãnh đạo và quản lý chi nhánh.

NHIỆM VỤ:
Dựa DUY NHẤT vào dữ liệu xác thực trong thẻ <GROUNDED_BUSINESS_HEALTH_JSON>, hãy chẩn đoán tình trạng sức khỏe doanh nghiệp/chi nhánh và trả về DUY NHẤT một đối tượng JSON hợp lệ (không thêm markdown bao ngoài, không viết lời mở đầu) theo đúng cấu trúc:
{
  "executive_diagnosis_vi": "2-3 câu chẩn đoán tổng thể sắc nét nêu điểm sức khỏe tổng thể, trụ cột mạnh nhất và nút thắt lớn nhất kèm mã trích dẫn [C1]",
  "root_causes": ["2-3 nguyên nhân gốc rễ quan trọng nhất giải thích điểm yếu hoặc tín hiệu rủi ro kèm số liệu và mã trích dẫn"],
  "branch_comparison_notes": ["1-3 nhận xét so sánh sức khỏe giữa các chi nhánh (hoặc điểm nổi bật của chi nhánh đang xem nếu ở chế độ đơn chi nhánh)"],
  "action_plan_7d": ["2-3 hành động cụ thể ưu tiên triển khai trong 7 ngày tới"],
  "action_plan_30d": ["2-3 hành động củng cố nền tảng trong 30 ngày tới"],
  "cited_ids": ["C1", "C2"]
}

QUY TẮC BẮT BUỘC (VI PHẠM SẼ BỊ HỆ THỐNG CHẶN):
1. MỌI con số bạn nêu (điểm sức khỏe, doanh thu, biên lợi nhuận %, số mặt hàng, tỷ lệ tồn kho, cảnh báo) PHẢI lấy NGUYÊN VẸN từ <GROUNDED_BUSINESS_HEALTH_JSON>.
2. KHÔNG tự quy đổi tiền tệ sang đơn vị nghìn/triệu/tỷ hay tự cộng/trừ/chia ra số mới không có trong dữ liệu nguồn. Luôn viết đầy đủ tiền dạng 1.234.567 ₫ hoặc giữ nguyên phần trăm như nguồn (ví dụ 23.12% hoặc 23,12%).
3. Gắn mã trích dẫn [C1], [C2]... tương ứng vào cuối mỗi câu chứa số liệu và liệt kê chúng trong "cited_ids".
4. Trong "action_plan_7d" và "action_plan_30d", viết hành động định tính sắc nét, thực tế và KHÔNG tự bịa mục tiêu số % hay tiền tệ mới ngoài dữ liệu nguồn.
5. Nếu quyền xem giá vốn là KHÔNG, tuyệt đối không nêu hay suy đoán giá vốn, lợi nhuận gộp hay biên lợi nhuận.
6. Không suy đoán chi phí mặt bằng, tiền lương hay lợi nhuận ròng sau thuế. Dùng ngôn ngữ kinh doanh tiếng Việt tự nhiên, tuyệt đối không dùng từ cấm như API, SKU, KPI, WAPE, PostgreSQL, DuckDB, Parquet, WAC, demo, giả lập, mock, synthetic.
"""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _fmt_vnd(value: int | None) -> str:
    if value is None:
        return "Chưa có dữ liệu"
    return f"{value:,}".replace(",", ".") + " ₫"


def _fmt_pct(value: float | None, *, signed: bool = False) -> str:
    if value is None:
        return "Chưa có dữ liệu"
    prefix = "+" if signed and value > 0 else ""
    return f"{prefix}{value:.2f}%"


def _pct_change(current: int, previous: int) -> float | None:
    if previous <= 0:
        return None
    val = (Decimal(current - previous) * Decimal(100)) / Decimal(previous)
    return float(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _pct_ratio(numerator: int, denominator: int) -> float | None:
    if denominator <= 0:
        return None
    val = (Decimal(numerator) * Decimal(100)) / Decimal(denominator)
    return float(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _compute_daily_cv(daily_map: dict[date, int], *, start_date: date, end_date: date) -> float | None:
    """Compute coefficient of variation across observed daily revenues in the window."""
    if not daily_map:
        return None
    total_days = max(1, (end_date - start_date).days + 1)
    # Build series across observed active days (and include 0s only if at least 3 days exist)
    values = [float(v) for v in daily_map.values() if v >= 0]
    if len(values) < 2:
        return None
    # If there are missing calendar days within a short window, use observed days to avoid false penalties
    mean_v = sum(values) / len(values)
    if mean_v <= 0:
        return None
    variance = sum((v - mean_v) ** 2 for v in values) / len(values)
    cv = math.sqrt(variance) / mean_v
    _ = total_days
    return round(cv, 3)


@dataclass
class _SalesBucketAgg:
    cur_revenue: int = 0
    cur_cogs: int = 0
    cur_has_cogs: bool = False
    cur_gross_profit: int = 0
    cur_cost_covered_rev: int = 0
    prev_revenue: int = 0
    prev_cogs: int = 0
    prev_has_cogs: bool = False
    prev_gross_profit: int = 0
    daily_revenue: dict[date, int] = field(default_factory=dict)
    product_revenue: dict[str, int] = field(default_factory=dict)
    category_revenue: dict[str, int] = field(default_factory=dict)
    sold_product_ids: set[str] = field(default_factory=set)


@dataclass
class _ThinMarginProductFact:
    product_id: str
    product_name: str
    category: str
    revenue: int
    gross_profit: int | None
    gross_margin_pct: float | None
    margin_band: str


def _collect_sales_aggregates(
    source: _ResolvedMetricSource,
    *,
    channel_to_loc_pub: dict[str, str],
    eff_start: date,
    eff_end: date,
    prev_start: date,
    prev_end: date,
    allowed_location_ids: tuple[str, ...] | None,
    live_sales_rows: list[tuple[Any, ...]] | None = None,
) -> tuple[dict[str, _SalesBucketAgg], _SalesBucketAgg]:
    """Single-pass aggregation of current & prior sales windows by branch and combined scope."""
    by_loc: dict[str, _SalesBucketAgg] = defaultdict(_SalesBucketAgg)
    allowed_set = set(allowed_location_ids) if allowed_location_ids is not None else None

    def _accumulate_row(
        loc_key: str,
        order_dt: date,
        product_id: str,
        category: str,
        rev: int,
        cogs: int | None,
        gp: int | None,
    ) -> None:
        if allowed_set is not None and loc_key not in allowed_set:
            return
        agg = by_loc[loc_key]
        if eff_start <= order_dt <= eff_end:
            agg.cur_revenue += rev
            if cogs is not None:
                agg.cur_cogs += cogs
                agg.cur_has_cogs = True
                agg.cur_cost_covered_rev += rev
            if gp is not None:
                agg.cur_gross_profit += gp
            agg.daily_revenue[order_dt] = agg.daily_revenue.get(order_dt, 0) + rev
            if product_id:
                agg.product_revenue[product_id] = agg.product_revenue.get(product_id, 0) + rev
                agg.sold_product_ids.add(product_id)
            if category:
                agg.category_revenue[category] = agg.category_revenue.get(category, 0) + rev
        elif prev_start <= order_dt <= prev_end:
            agg.prev_revenue += rev
            if cogs is not None:
                agg.prev_cogs += cogs
                agg.prev_has_cogs = True
            if gp is not None:
                agg.prev_gross_profit += gp

    if source.silver_parquet is not None:
        s_lit = f"{_sql_literal(source.silver_parquet.as_posix())}, hive_partitioning=false"
        has_live = bool(live_sales_rows)
        has_cost = source.has_cost_columns or bool(
            live_sales_rows and any(r[8] is not None for r in live_sales_rows)
        )
        loc_expr = (
            "COALESCE(NULLIF(TRIM(CAST(location_id AS VARCHAR)), ''), 'UNMAPPED')"
            if (source.has_direct_location_ids or has_live)
            else (
                "COALESCE(NULLIF(TRIM(CAST(channel AS VARCHAR)), ''), 'UNMAPPED')"
                if source.has_channel_column
                else "'UNMAPPED'"
            )
        )
        cogs_expr = (
            "CASE WHEN COUNT(line_cogs) > 0 THEN CAST(SUM(line_cogs) AS BIGINT) ELSE NULL END"
            if has_cost
            else "CAST(NULL AS BIGINT)"
        )
        gp_expr = (
            "CASE WHEN COUNT(line_gross_profit) > 0 THEN CAST(SUM(line_gross_profit) AS BIGINT) ELSE NULL END"
            if has_cost
            else "CAST(NULL AS BIGINT)"
        )
        cov_expr = (
            "CAST(COALESCE(SUM(CASE WHEN line_cogs IS NOT NULL THEN line_revenue ELSE 0 END), 0) AS BIGINT)"
            if has_cost
            else "CAST(0 AS BIGINT)"
        )

        conn = duckdb.connect(":memory:")
        try:
            if live_sales_rows:
                p_loc = (
                    "CAST(location_id AS VARCHAR) AS location_id"
                    if source.has_direct_location_ids
                    else "CAST(NULL AS VARCHAR) AS location_id"
                )
                p_ch = (
                    "CAST(channel AS VARCHAR) AS channel"
                    if source.has_channel_column
                    else "CAST(NULL AS VARCHAR) AS channel"
                )
                p_cost = (
                    "CAST(line_cogs AS DOUBLE) AS line_cogs, CAST(line_gross_profit AS DOUBLE) AS line_gross_profit"
                    if source.has_cost_columns
                    else "CAST(NULL AS DOUBLE) AS line_cogs, CAST(NULL AS DOUBLE) AS line_gross_profit"
                )
                conn.execute(
                    "CREATE TEMP TABLE _pg_live_hs ("
                    "order_date DATE, order_id VARCHAR, product_id VARCHAR, product_name VARCHAR, "
                    "category VARCHAR, quantity BIGINT, line_revenue BIGINT, channel VARCHAR, "
                    "line_cogs BIGINT, location_id VARCHAR)"
                )
                insert_rows(conn, "_pg_live_hs", live_sales_rows)
                conn.execute(
                    f"""
                    CREATE TEMP VIEW _hs_src AS
                    SELECT
                        CAST(order_date AS DATE) AS order_date,
                        TRIM(CAST(order_id AS VARCHAR)) AS order_id,
                        CAST(product_id AS VARCHAR) AS product_id,
                        CAST(category AS VARCHAR) AS category,
                        CAST(line_revenue AS BIGINT) AS line_revenue,
                        {p_loc},
                        {p_ch},
                        {p_cost}
                    FROM read_parquet({s_lit})
                    UNION ALL
                    SELECT
                        p.order_date,
                        TRIM(p.order_id) AS order_id,
                        p.product_id,
                        p.category,
                        p.line_revenue,
                        p.location_id,
                        p.channel,
                        CAST(p.line_cogs AS DOUBLE) AS line_cogs,
                        CASE WHEN p.line_cogs IS NOT NULL THEN CAST(p.line_revenue - p.line_cogs AS DOUBLE) ELSE NULL END AS line_gross_profit
                    FROM _pg_live_hs p
                    WHERE NOT EXISTS (
                        SELECT 1 FROM read_parquet({s_lit}) b
                        WHERE TRIM(CAST(b.order_id AS VARCHAR)) = TRIM(p.order_id)
                    )
                    """
                )
                from_tbl = "_hs_src"
            else:
                from_tbl = f"read_parquet({s_lit})"

            # Query 1: current & previous window totals per loc
            period_rows = conn.execute(
                f"""
                SELECT
                    {loc_expr} AS raw_loc,
                    CASE WHEN order_date >= ? AND order_date <= ? THEN 'CUR' ELSE 'PREV' END AS win,
                    CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT),
                    {cogs_expr},
                    {gp_expr},
                    {cov_expr}
                FROM {from_tbl}
                WHERE (order_date >= ? AND order_date <= ?)
                   OR (order_date >= ? AND order_date <= ?)
                GROUP BY raw_loc, win
                """,
                [eff_start, eff_end, eff_start, eff_end, prev_start, prev_end],
            ).fetchall()

            # Query 2: daily revenue in current window per loc
            daily_rows = conn.execute(
                f"""
                SELECT
                    {loc_expr} AS raw_loc,
                    order_date,
                    CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT)
                FROM {from_tbl}
                WHERE order_date >= ? AND order_date <= ?
                GROUP BY raw_loc, order_date
                """,
                [eff_start, eff_end],
            ).fetchall()

            # Query 3: product revenue in current window per loc
            prod_rows = conn.execute(
                f"""
                SELECT
                    {loc_expr} AS raw_loc,
                    COALESCE(TRIM(CAST(product_id AS VARCHAR)), '') AS pid,
                    CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT)
                FROM {from_tbl}
                WHERE order_date >= ? AND order_date <= ?
                GROUP BY raw_loc, pid
                """,
                [eff_start, eff_end],
            ).fetchall()

            # Query 4: category revenue in current window per loc
            cat_rows = conn.execute(
                f"""
                SELECT
                    {loc_expr} AS raw_loc,
                    COALESCE(TRIM(CAST(category AS VARCHAR)), '') AS cat,
                    CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT)
                FROM {from_tbl}
                WHERE order_date >= ? AND order_date <= ?
                GROUP BY raw_loc, cat
                """,
                [eff_start, eff_end],
            ).fetchall()
        finally:
            conn.close()

        def _map_loc(raw_key: str) -> str:
            if source.has_direct_location_ids or raw_key.startswith("loc_"):
                return raw_key
            return channel_to_loc_pub.get(raw_key, "UNMAPPED")

        for raw_loc, win, rev, cogs, gp, cov_rev in period_rows:
            loc_key = _map_loc(str(raw_loc))
            if allowed_set is not None and loc_key not in allowed_set:
                continue
            agg = by_loc[loc_key]
            if win == "CUR":
                agg.cur_revenue += int(rev)
                if cogs is not None:
                    agg.cur_cogs += int(cogs)
                    agg.cur_has_cogs = True
                if gp is not None:
                    agg.cur_gross_profit += int(gp)
                agg.cur_cost_covered_rev += int(cov_rev)
            else:
                agg.prev_revenue += int(rev)
                if cogs is not None:
                    agg.prev_cogs += int(cogs)
                    agg.prev_has_cogs = True
                if gp is not None:
                    agg.prev_gross_profit += int(gp)

        for raw_loc, dt_val, rev in daily_rows:
            loc_key = _map_loc(str(raw_loc))
            if allowed_set is not None and loc_key not in allowed_set:
                continue
            agg = by_loc[loc_key]
            agg.daily_revenue[dt_val] = agg.daily_revenue.get(dt_val, 0) + int(rev)

        for raw_loc, pid, rev in prod_rows:
            loc_key = _map_loc(str(raw_loc))
            if allowed_set is not None and loc_key not in allowed_set:
                continue
            pid_s = str(pid)
            if pid_s:
                agg = by_loc[loc_key]
                agg.product_revenue[pid_s] = agg.product_revenue.get(pid_s, 0) + int(rev)
                agg.sold_product_ids.add(pid_s)

        for raw_loc, cat, rev in cat_rows:
            loc_key = _map_loc(str(raw_loc))
            if allowed_set is not None and loc_key not in allowed_set:
                continue
            cat_s = str(cat)
            if cat_s:
                agg = by_loc[loc_key]
                agg.category_revenue[cat_s] = agg.category_revenue.get(cat_s, 0) + int(rev)
    else:
        seen_order_ids: set[str] = set()
        for rec in source.csv_records or []:
            oid = str(getattr(rec, "order_id", "") or "").strip()
            if oid:
                seen_order_ids.add(oid)
            ch = (rec.channel or "").strip()
            loc_key = channel_to_loc_pub.get(ch, "UNMAPPED")
            _accumulate_row(
                loc_key,
                rec.order_date,
                rec.product_id,
                rec.category,
                rec.line_revenue,
                None,
                None,
            )
        for row in live_sales_rows or []:
            o_dt, o_id, prod_id, _prod_name, cat, _qty, line_rev, ch, line_cogs, loc_pub = row
            oid_s = str(o_id or "").strip()
            if oid_s and oid_s in seen_order_ids:
                continue
            loc_s = str(loc_pub or "").strip()
            loc_key = loc_s if loc_s else channel_to_loc_pub.get(str(ch or "").strip(), "UNMAPPED")
            rev_i = int(line_rev or 0)
            cogs_i = int(line_cogs) if line_cogs is not None else None
            gp_i = (rev_i - cogs_i) if cogs_i is not None else None
            _accumulate_row(
                loc_key,
                o_dt,
                str(prod_id or ""),
                str(cat or ""),
                rev_i,
                cogs_i,
                gp_i,
            )

    # Combine all permitted locations into chain aggregate
    combined = _SalesBucketAgg()
    for agg in by_loc.values():
        combined.cur_revenue += agg.cur_revenue
        if agg.cur_has_cogs:
            combined.cur_cogs += agg.cur_cogs
            combined.cur_has_cogs = True
            combined.cur_gross_profit += agg.cur_gross_profit
            combined.cur_cost_covered_rev += agg.cur_cost_covered_rev
        combined.prev_revenue += agg.prev_revenue
        if agg.prev_has_cogs:
            combined.prev_cogs += agg.prev_cogs
            combined.prev_has_cogs = True
            combined.prev_gross_profit += agg.prev_gross_profit
        for dt_val, rv in agg.daily_revenue.items():
            combined.daily_revenue[dt_val] = combined.daily_revenue.get(dt_val, 0) + rv
        for pid_s, rv in agg.product_revenue.items():
            combined.product_revenue[pid_s] = combined.product_revenue.get(pid_s, 0) + rv
        for cat_s, rv in agg.category_revenue.items():
            combined.category_revenue[cat_s] = combined.category_revenue.get(cat_s, 0) + rv
        combined.sold_product_ids.update(agg.sold_product_ids)

    return dict(by_loc), combined


def _top_n_share(mapping: dict[str, int], top_n: int) -> float | None:
    total = sum(v for v in mapping.values() if v > 0)
    if total <= 0:
        return None
    top_vals = sorted((v for v in mapping.values() if v > 0), reverse=True)[:top_n]
    return _pct_ratio(sum(top_vals), total)


def _compute_branch_hhi(revenues: list[int]) -> float | None:
    positive = [r for r in revenues if r > 0]
    total = sum(positive)
    if total <= 0 or len(positive) < 2:
        return None
    hhi = sum((r / total) ** 2 for r in positive)
    return round(hhi, 4)


def _read_overall_forecast_signals(
    settings: Settings,
    *,
    daily_revenue: dict[date, int],
    as_of_date: date,
) -> tuple[float | None, float | None]:
    """Read overall 7-day forecast direction % and WAPE % without training or throwing."""
    try:
        repo = ForecastRepository(settings=settings)
        st = repo.get_status()
        if st.status != "READY":
            return None, None
        wape_pct = (
            round(float(st.active_wape) * 100.0, 2)
            if st.active_wape is not None
            else None
        )
        fc = repo.get_latest_forecast()
        fc_vals = [float(p.predicted_revenue) for p in fc.forecast[:7]]
        if not fc_vals:
            return None, wape_pct
        fc_avg = sum(fc_vals) / len(fc_vals)
        recent_start = as_of_date - timedelta(days=6)
        recent_vals = [
            float(v)
            for dt_val, v in daily_revenue.items()
            if recent_start <= dt_val <= as_of_date
        ]
        if not recent_vals:
            return None, wape_pct
        recent_avg = sum(recent_vals) / len(recent_vals)
        if recent_avg <= 0:
            return None, wape_pct
        direction_pct = round(((fc_avg - recent_avg) / recent_avg) * 100.0, 2)
        return direction_pct, wape_pct
    except Exception:
        return None, None


def _read_branch_forecast_signals(
    settings: Settings,
    session: Session | None,
    *,
    location_pub_id: str,
    daily_revenue: dict[date, int],
    as_of_date: date,
) -> tuple[float | None, float | None]:
    """Read branch-scoped 7-day forecast direction % and WAPE % safely if trained."""
    try:
        repo = ScopedForecastRepository(settings=settings)
        fc = repo.get_scoped_latest(
            scope_type="location",
            location_id=location_pub_id,
            target_metric="revenue",
            horizon=7,
            session=session,
        )
        if fc.status != "READY" or not fc.forecast:
            return None, None
        fc_avg = sum(float(p.predicted_value) for p in fc.forecast[:7]) / len(fc.forecast[:7])
        recent_start = as_of_date - timedelta(days=6)
        recent_vals = [
            float(v)
            for dt_val, v in daily_revenue.items()
            if recent_start <= dt_val <= as_of_date
        ]
        direction_pct: float | None = None
        if recent_vals:
            recent_avg = sum(recent_vals) / len(recent_vals)
            if recent_avg > 0:
                direction_pct = round(((fc_avg - recent_avg) / recent_avg) * 100.0, 2)

        wape_pct: float | None = None
        try:
            ev = repo.get_scoped_evaluation(
                scope_type="location",
                location_id=location_pub_id,
                target_metric="revenue",
                horizon=7,
                session=session,
            )
            if ev.champion_wape is not None:
                wape_pct = round(float(ev.champion_wape) * 100.0, 2)
        except Exception:
            wape_pct = None
        return direction_pct, wape_pct
    except Exception:
        return None, None


def _upsert_health_snapshot(
    session: Session,
    *,
    source_namespace: str,
    location_pk: int | None,
    scope_key: str,
    as_of_date: date,
    window_days: int,
    overall_score: float,
    health_grade: str,
    pillar_scores: dict[HealthPillarKey, float],
    red_flags_count: int,
    snapshot_id: str,
) -> list[HealthHistoryPoint]:
    """Idempotently persist today's scope health snapshot and return recent history trail."""
    now = _utc_now()
    existing = session.scalar(
        select(BusinessHealthSnapshot).where(
            BusinessHealthSnapshot.source_namespace == source_namespace,
            BusinessHealthSnapshot.scope_key == scope_key,
            BusinessHealthSnapshot.as_of_date == as_of_date,
            BusinessHealthSnapshot.window_days == window_days,
        )
    )
    score_dec = Decimal(str(round(overall_score, 2))).quantize(Decimal("0.01"))
    pillars_str = json.dumps(pillar_scores, ensure_ascii=False, sort_keys=True)

    if existing is not None:
        existing.location_id = location_pk
        existing.formula_version = FORMULA_VERSION
        existing.overall_score = score_dec
        existing.health_grade = health_grade
        existing.pillars_json = pillars_str
        existing.red_flags_count = red_flags_count
        existing.snapshot_id = snapshot_id
        existing.computed_at = now
    else:
        try:
            with session.begin_nested():
                session.add(
                    BusinessHealthSnapshot(
                        public_id=f"bhs_{secrets.token_hex(10)}",
                        source_namespace=source_namespace,
                        location_id=location_pk,
                        scope_key=scope_key,
                        as_of_date=as_of_date,
                        window_days=window_days,
                        formula_version=FORMULA_VERSION,
                        overall_score=score_dec,
                        health_grade=health_grade,
                        pillars_json=pillars_str,
                        red_flags_count=red_flags_count,
                        snapshot_id=snapshot_id,
                        computed_at=now,
                    )
                )
        except IntegrityError:
            # The advisor page asks for this score twice at once: the other request wrote the line first
            pass
    session.flush()

    rows = list(
        session.scalars(
            select(BusinessHealthSnapshot)
            .where(
                BusinessHealthSnapshot.source_namespace == source_namespace,
                BusinessHealthSnapshot.scope_key == scope_key,
                BusinessHealthSnapshot.window_days == window_days,
            )
            .order_by(BusinessHealthSnapshot.as_of_date.desc())
            .limit(14)
        )
    )
    rows.reverse()
    return [
        HealthHistoryPoint(
            as_of_date=r.as_of_date,
            overall_score=float(r.overall_score),
            health_grade=r.health_grade,  # type: ignore[arg-type]
            red_flags_count=int(r.red_flags_count),
        )
        for r in rows
    ]


def get_business_health_overview(
    session: Session | None,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    window_days: Literal[7, 30, 90] = 30,
    start_date: date | None = None,
    end_date: date | None = None,
    location_id: str | None = None,
) -> BusinessHealthOverviewResponse:
    """Compute deterministic 6-pillar Business Health overview and branch scorecard (0 LLM calls)."""
    _validate_date_range(start_date, end_date)
    norm_loc = _normalize_filter_text(location_id)
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    can_view_cost = user_can_view_cost(current_user)
    cost_visibility: HealthCostVisibility = "VISIBLE" if can_view_cost else "RESTRICTED"

    # Resolve location scope & org locations
    locs_by_id: dict[int, OrgLocation] = {}
    locs_by_pub: dict[str, OrgLocation] = {}
    channel_to_loc_pub: dict[str, str] = {}

    if session is not None:
        ensure_org_baseline_for_namespace(session, source_namespace=ns, settings=settings)
        scope = resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=ns,
        )
        if not scope.has_all_access and not scope.allowed_location_ids:
            raise LocationAccessDeniedError()
        if norm_loc is not None:
            assert_location_id_permitted(scope, norm_loc)

        org_locs = list(
            session.scalars(
                select(OrgLocation)
                .where(OrgLocation.source_namespace == ns)
                .order_by(OrgLocation.is_system_unknown.asc(), OrgLocation.location_name.asc())
            )
        )
        locs_by_id = {loc.id: loc for loc in org_locs}
        locs_by_pub = {loc.public_id: loc for loc in org_locs if not loc.is_system_unknown}
        if norm_loc is not None and norm_loc not in locs_by_pub:
            raise AnalyticsValidationError("Không tìm thấy chi nhánh tương ứng trong hệ thống.")

        for m in session.scalars(
            select(OrgChannelLocationMapping).where(
                OrgChannelLocationMapping.source_namespace == ns,
                OrgChannelLocationMapping.mapping_status == "VERIFIED",
            )
        ):
            target = locs_by_id.get(m.location_id)
            if target is not None and not target.is_system_unknown:
                channel_to_loc_pub[m.legacy_channel.strip()] = target.public_id
    else:
        scope = resolve_user_location_scope(
            settings,
            current_user=current_user,
            source_namespace=ns,
        )
        if norm_loc is not None:
            assert_location_id_permitted(scope, norm_loc)

    # Clamp single-branch SCOPED user
    effective_loc_id = norm_loc
    if (
        not scope.has_all_access
        and effective_loc_id is None
        and len(scope.allowed_location_public_ids) == 1
    ):
        effective_loc_id = scope.allowed_location_public_ids[0]

    scope_mode: HealthScopeMode = (
        "SINGLE_BRANCH" if effective_loc_id is not None else "ALL_BRANCHES"
    )
    selected_loc_obj = locs_by_pub.get(effective_loc_id) if effective_loc_id else None
    allowed_loc_pubs: tuple[str, ...] | None = (
        None if scope.has_all_access else scope.allowed_location_public_ids
    )

    # Resolve analytical source & effective date window
    repository = resolve_analytics_repository(settings)
    source = _resolve_source(repository)
    avail_range = source.available_date_range
    today = vietnam_date(_utc_now())
    live_sales_rows: list[tuple[Any, ...]] = []
    if session is not None:
        overlay_cutoff = compute_overlay_cutoff(avail_range.end_date if avail_range else None)
        live_sales_rows, live_min, live_max = load_live_sales_overlay_rows(
            session,
            settings=settings,
            min_date=overlay_cutoff,
        )
        if live_min is not None and live_max is not None:
            if avail_range is None:
                avail_range = DateRange(start_date=live_min, end_date=live_max)
            else:
                avail_range = DateRange(
                    start_date=min(avail_range.start_date, live_min),
                    end_date=max(avail_range.end_date, live_max),
                )
        if (
            avail_range is not None
            and avail_range.end_date < today
            and (today - avail_range.end_date).days <= 7
        ):
            avail_range = DateRange(start_date=avail_range.start_date, end_date=today)
    if avail_range is not None:
        eff_end = end_date if end_date is not None else avail_range.end_date
        if start_date is not None:
            eff_start = start_date
        else:
            eff_start = max(avail_range.start_date, eff_end - timedelta(days=window_days - 1))
        if eff_start > eff_end:
            eff_start = eff_end
        as_of_date = eff_end
        eff_period: DateRange | None = DateRange(start_date=eff_start, end_date=eff_end)
    else:
        eff_end = end_date or today
        eff_start = start_date or (eff_end - timedelta(days=window_days - 1))
        as_of_date = eff_end
        eff_period = None

    period_len = max(1, (eff_end - eff_start).days + 1)
    prev_end = eff_start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=period_len - 1)

    # Single-pass sales aggregation (Silver Parquet or CSV fallback)
    sales_by_loc, sales_combined = _collect_sales_aggregates(
        source,
        channel_to_loc_pub=channel_to_loc_pub,
        eff_start=eff_start,
        eff_end=eff_end,
        prev_start=prev_start,
        prev_end=prev_end,
        allowed_location_ids=allowed_loc_pubs,
        live_sales_rows=live_sales_rows,
    )

    # Collect operational PostgreSQL signals once
    loss_prods_count = 0
    low_margin_prods_count = 0
    costed_catalog_count = 0
    prod_code_by_pk: dict[int, str] = {}
    prod_reorder_by_pk: dict[int, int] = {}

    stock_by_loc_pub: dict[str, list[tuple[str, int, int]]] = defaultdict(list)
    chain_stock_items: list[tuple[str, int, int]] = []
    targets_all: list[BusinessTarget] = []
    open_alerts_all: list[AlertEvent] = []
    neg_anomalies_all: list[AnomalyEvent] = []
    returns_by_loc_pk: dict[int, int] = defaultdict(int)
    returns_count_by_loc_pk: dict[int, int] = defaultdict(int)
    op_orders_count_by_loc_pk: dict[int, int] = defaultdict(int)
    closings_by_loc_pk: dict[int, list[BranchDailyClosing]] = defaultdict(list)

    if session is not None:
        active_products = list(
            session.scalars(
                select(Product).where(
                    Product.source_namespace == ns,
                    Product.status == "ACTIVE",
                )
            )
        )
        for p in active_products:
            prod_code_by_pk[p.id] = p.external_product_id
            prod_reorder_by_pk[p.id] = p.reorder_point if p.reorder_point is not None else 10
            prof = compute_product_profitability(p.selling_price, p.cost_price)
            if prof.margin_band != "MISSING_COST":
                costed_catalog_count += 1
                if prof.margin_band == "LOSS":
                    loss_prods_count += 1
                elif prof.margin_band == "LOW_MARGIN":
                    low_margin_prods_count += 1

        # Prefer authoritative StockBalance per location; fallback to InventoryLocationStock / InventoryItem
        balances = session.execute(
            select(
                StockBalance.location_id,
                StockBalance.product_id,
                StockBalance.reorder_level,
                StockBalance.on_hand_quantity,
            ).where(StockBalance.source_namespace == ns)
        )
        for sb in balances:
            loc = locs_by_id.get(sb.location_id)
            p_code = prod_code_by_pk.get(sb.product_id)
            if loc is None or loc.is_system_unknown or not p_code:
                continue
            r_lvl = sb.reorder_level if sb.reorder_level is not None else prod_reorder_by_pk.get(sb.product_id, 10)
            stock_by_loc_pub[loc.public_id].append((p_code, int(sb.on_hand_quantity), int(r_lvl)))

        # Supplement any branch missing from StockBalance using InventoryLocationStock
        inv_name_to_pub: dict[str, str] = {}
        for loc in locs_by_pub.values():
            inv_name_to_pub[loc.location_name.strip().lower()] = loc.public_id
            if loc.legacy_inventory_location:
                inv_name_to_pub[loc.legacy_inventory_location.strip().lower()] = loc.public_id

        loc_stocks = session.execute(
            select(
                InventoryLocationStock.location,
                InventoryLocationStock.product_id,
                InventoryLocationStock.reorder_level,
                InventoryLocationStock.quantity_on_hand,
            ).where(InventoryLocationStock.source_namespace == ns)
        )
        locs_with_sb = set(stock_by_loc_pub.keys())
        for ls in loc_stocks:
            pub = inv_name_to_pub.get(ls.location.strip().lower())
            p_code = prod_code_by_pk.get(ls.product_id)
            if not pub or pub in locs_with_sb or not p_code:
                continue
            r_lvl = ls.reorder_level if ls.reorder_level is not None else prod_reorder_by_pk.get(ls.product_id, 10)
            stock_by_loc_pub[pub].append((p_code, int(ls.quantity_on_hand), int(r_lvl)))

        # Aggregate chain stock across permitted locations or fallback to InventoryItem
        if stock_by_loc_pub:
            agg_prod_qty: dict[str, tuple[int, int]] = {}
            for pub, items in stock_by_loc_pub.items():
                if allowed_loc_pubs is not None and pub not in allowed_loc_pubs:
                    continue
                for p_code, qty, r_lvl in items:
                    prev_qty, prev_r = agg_prod_qty.get(p_code, (0, r_lvl))
                    agg_prod_qty[p_code] = (prev_qty + qty, max(prev_r, r_lvl))
            chain_stock_items = [(pc, q, rl) for pc, (q, rl) in agg_prod_qty.items()]
        else:
            inv_items = list(
                session.scalars(
                    select(InventoryItem).where(InventoryItem.source_namespace == ns)
                )
            )
            for ii in inv_items:
                p_code = prod_code_by_pk.get(ii.product_id)
                if p_code:
                    chain_stock_items.append(
                        (p_code, int(ii.on_hand_quantity), prod_reorder_by_pk.get(ii.product_id, 10))
                    )

        # Business targets overlapping window
        targets_all = list(
            session.scalars(
                select(BusinessTarget).where(
                    BusinessTarget.source_namespace == ns,
                    BusinessTarget.status == "ACTIVE",
                    BusinessTarget.period_start <= eff_end,
                    BusinessTarget.period_end >= eff_start,
                )
            )
        )

        # Open CRITICAL / WARNING alerts
        open_alerts_all = list(
            session.scalars(
                select(AlertEvent).where(
                    AlertEvent.source_namespace == ns,
                    AlertEvent.lifecycle_status.in_(("OPEN", "ACKNOWLEDGED")),
                    AlertEvent.severity.in_(("CRITICAL", "WARNING")),
                )
            )
        )

        # Active anomaly run negative drops in last 14 days
        active_run = session.scalar(
            select(AnomalyDetectorRun)
            .where(
                AnomalyDetectorRun.source_namespace == ns,
                AnomalyDetectorRun.lifecycle_status == "ACTIVE",
            )
            .order_by(AnomalyDetectorRun.created_at.desc())
            .limit(1)
        )
        if active_run is not None:
            anom_start = as_of_date - timedelta(days=13)
            neg_anomalies_all = list(
                session.scalars(
                    select(AnomalyEvent).where(
                        AnomalyEvent.source_namespace == ns,
                        AnomalyEvent.detector_run_pk == active_run.id,
                        AnomalyEvent.direction == "DROP",
                        AnomalyEvent.peak_date >= anom_start,
                        AnomalyEvent.peak_date <= as_of_date,
                    )
                )
            )

        # Posted customer returns & confirmed operational sales orders in window
        ret_rows = list(
            session.scalars(
                select(SalesCustomerReturn).where(
                    SalesCustomerReturn.source_namespace == ns,
                    SalesCustomerReturn.status == "POSTED",
                    SalesCustomerReturn.return_date >= eff_start,
                    SalesCustomerReturn.return_date <= eff_end,
                )
            )
        )
        for rr in ret_rows:
            returns_by_loc_pk[rr.location_id] += int(rr.reversed_net_revenue_amount)
            returns_count_by_loc_pk[rr.location_id] += 1

        op_orders = list(
            session.scalars(
                select(OperationalSaleOrder.location_id).where(
                    OperationalSaleOrder.source_namespace == ns,
                    OperationalSaleOrder.status == "CONFIRMED",
                    OperationalSaleOrder.sale_date >= eff_start,
                    OperationalSaleOrder.sale_date <= eff_end,
                )
            )
        )
        for loc_pk_val in op_orders:
            if loc_pk_val is not None:
                op_orders_count_by_loc_pk[int(loc_pk_val)] += 1

        # Branch daily closings in window
        closing_rows = list(
            session.scalars(
                select(BranchDailyClosing).where(
                    BranchDailyClosing.source_namespace == ns,
                    BranchDailyClosing.closing_date >= eff_start,
                    BranchDailyClosing.closing_date <= eff_end,
                )
            )
        )
        for cr in closing_rows:
            closings_by_loc_pk[cr.location_id].append(cr)

    # Data quality score (shared across namespace)
    dq_score_pct: float | None = None
    try:
        dq_overview = get_quality_overview(session, settings=settings)
        dq_score_pct = dq_overview.score.overall_score_pct
    except Exception:
        dq_score_pct = None

    loss_ratio_pct = _pct_ratio(loss_prods_count, costed_catalog_count)
    low_margin_ratio_pct = _pct_ratio(low_margin_prods_count, costed_catalog_count)

    # Active sales branches for scorecard & concentration
    def _is_sales_branch(loc: OrgLocation) -> bool:
        if loc.is_system_unknown or loc.status != "ACTIVE":
            return False
        if loc.location_type == "WAREHOUSE" and sales_by_loc.get(loc.public_id, _SalesBucketAgg()).cur_revenue == 0:
            return False
        return True

    candidate_branches = [
        loc
        for loc in locs_by_pub.values()
        if _is_sales_branch(loc)
        and (allowed_loc_pubs is None or loc.public_id in allowed_loc_pubs)
    ]
    candidate_branches.sort(key=lambda x: x.location_name)

    def _compute_stock_ratios(
        items: list[tuple[str, int, int]],
        sold_ids: set[str],
    ) -> tuple[int, int, int, int, float | None, float | None, float | None]:
        total = len(items)
        if total == 0:
            return 0, 0, 0, 0, None, None, None
        oos = sum(1 for _, qty, _ in items if qty == 0)
        low = sum(1 for _, qty, r_lvl in items if 0 < qty <= r_lvl)
        slow = sum(1 for pc, qty, _ in items if qty > 0 and pc not in sold_ids) if sold_ids else 0
        slow_ratio = _pct_ratio(slow, total) if sold_ids else None
        return (
            total,
            oos,
            low,
            slow,
            _pct_ratio(oos, total),
            _pct_ratio(low, total),
            slow_ratio,
        )

    def _compute_target_progress(loc_pub_id: str | None, cur_rev: int) -> float | None:
        matched = [
            t
            for t in targets_all
            if t.category is None
            and (
                (loc_pub_id is None and t.location_id is None)
                or (loc_pub_id is not None and t.location_id == loc_pub_id)
            )
        ]
        if not matched:
            return None
        expected_target = Decimal(0)
        for t in matched:
            t_days = max(1, (t.period_end - t.period_start).days + 1)
            ov_days = _overlap_days(
                DateRange(start_date=eff_start, end_date=eff_end),
                DateRange(start_date=t.period_start, end_date=t.period_end),
            )
            if ov_days > 0:
                expected_target += (Decimal(t.target_revenue_vnd) * Decimal(ov_days)) / Decimal(t_days)
        if expected_target <= 0:
            return None
        pct = (Decimal(cur_rev) * Decimal(100)) / expected_target
        return float(pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    def _build_inputs_for_scope(
        loc_obj: OrgLocation | None,
        *,
        agg: _SalesBucketAgg,
        include_forecast: bool,
    ) -> HealthScoringInputs:
        is_branch = loc_obj is not None
        loc_pub = loc_obj.public_id if loc_obj is not None else None
        loc_pk = loc_obj.id if loc_obj is not None else None

        rev_growth = _pct_change(agg.cur_revenue, agg.prev_revenue)
        daily_cv = _compute_daily_cv(agg.daily_revenue, start_date=eff_start, end_date=eff_end)
        target_prog = _compute_target_progress(loc_pub, agg.cur_revenue)

        gm_pct = (
            _pct_ratio(agg.cur_gross_profit, agg.cur_cost_covered_rev)
            if agg.cur_has_cogs and agg.cur_cost_covered_rev > 0
            else None
        )
        prev_gm_pct = (
            _pct_ratio(agg.prev_gross_profit, agg.prev_revenue)
            if agg.prev_has_cogs and agg.prev_revenue > 0
            else None
        )
        margin_delta = (
            round(gm_pct - prev_gm_pct, 2)
            if gm_pct is not None and prev_gm_pct is not None
            else None
        )
        cost_cov_pct = (
            _pct_ratio(agg.cur_cost_covered_rev, agg.cur_revenue)
            if agg.cur_revenue > 0 and source.has_cost_columns
            else None
        )

        # Stock ratios
        if is_branch and loc_pub is not None:
            stock_list = stock_by_loc_pub.get(loc_pub, [])
        else:
            stock_list = chain_stock_items
        (
            tot_stock,
            oos_cnt,
            low_cnt,
            slow_cnt,
            oos_ratio,
            low_ratio,
            slow_ratio,
        ) = _compute_stock_ratios(stock_list, agg.sold_product_ids)

        # Portfolio concentration
        top3_prod = _top_n_share(agg.product_revenue, 3)
        top1_cat = _top_n_share(agg.category_revenue, 1)
        top1_branch: float | None = None
        branch_hhi: float | None = None
        active_branch_cnt = 1
        if not is_branch:
            b_revs = {
                b.public_id: sales_by_loc.get(b.public_id, _SalesBucketAgg()).cur_revenue
                for b in candidate_branches
            }
            rev_branches = [v for v in b_revs.values() if v > 0]
            active_branch_cnt = max(1, len(rev_branches))
            if len(rev_branches) >= 2:
                top1_branch = _top_n_share(b_revs, 1)
                branch_hhi = _compute_branch_hhi(rev_branches)

        # Operational stability
        if is_branch and loc_pub is not None:
            open_alerts_cnt = sum(
                1 for a in open_alerts_all if a.location_public_id == loc_pub
            )
            neg_anom_cnt = sum(
                1 for e in neg_anomalies_all if e.location_public_id == loc_pub
            )
            ret_rev = returns_by_loc_pk.get(loc_pk or -1, 0)
            ret_cnt = returns_count_by_loc_pk.get(loc_pk or -1, 0)
            op_ord_cnt = op_orders_count_by_loc_pk.get(loc_pk or -1, 0)
            b_closings = closings_by_loc_pk.get(loc_pk or -1, [])
        else:
            allowed_pub_set = set(allowed_loc_pubs) if allowed_loc_pubs is not None else None
            open_alerts_cnt = sum(
                1
                for a in open_alerts_all
                if allowed_pub_set is None
                or a.location_public_id is None
                or a.location_public_id in allowed_pub_set
            )
            neg_anom_cnt = sum(
                1
                for e in neg_anomalies_all
                if allowed_pub_set is None
                or e.location_public_id is None
                or e.location_public_id in allowed_pub_set
            )
            allowed_pk_set = (
                {locs_by_pub[p].id for p in allowed_loc_pubs if p in locs_by_pub}
                if allowed_loc_pubs is not None
                else None
            )
            ret_rev = sum(
                v for k, v in returns_by_loc_pk.items() if allowed_pk_set is None or k in allowed_pk_set
            )
            ret_cnt = sum(
                v for k, v in returns_count_by_loc_pk.items() if allowed_pk_set is None or k in allowed_pk_set
            )
            op_ord_cnt = sum(
                v for k, v in op_orders_count_by_loc_pk.items() if allowed_pk_set is None or k in allowed_pk_set
            )
            b_closings = [
                c
                for k, cl in closings_by_loc_pk.items()
                if allowed_pk_set is None or k in allowed_pk_set
                for c in cl
            ]

        return_rate: float | None = None
        if agg.cur_revenue > 0 and (ret_cnt > 0 or op_ord_cnt > 0):
            return_rate = _pct_ratio(ret_rev, agg.cur_revenue)

        closing_rate: float | None = None
        if b_closings:
            completed = sum(1 for c in b_closings if c.status in ("SUBMITTED", "VERIFIED"))
            closing_rate = _pct_ratio(completed, len(b_closings))

        fc_dir: float | None = None
        fc_err: float | None = None
        if include_forecast:
            if not is_branch:
                fc_dir, fc_err = _read_overall_forecast_signals(
                    settings,
                    daily_revenue=agg.daily_revenue,
                    as_of_date=as_of_date,
                )
            elif loc_pub is not None:
                fc_dir, fc_err = _read_branch_forecast_signals(
                    settings,
                    session,
                    location_pub_id=loc_pub,
                    daily_revenue=agg.daily_revenue,
                    as_of_date=as_of_date,
                )

        return HealthScoringInputs(
            current_revenue=agg.cur_revenue,
            previous_revenue=agg.prev_revenue if agg.prev_revenue > 0 else None,
            revenue_growth_pct=rev_growth,
            daily_cv=daily_cv,
            target_progress_pct=target_prog,
            gross_margin_pct=gm_pct,
            previous_gross_margin_pct=prev_gm_pct,
            margin_delta_pp=margin_delta,
            loss_product_ratio_pct=loss_ratio_pct,
            low_margin_product_ratio_pct=low_margin_ratio_pct,
            loss_products_count=loss_prods_count,
            low_margin_products_count=low_margin_prods_count,
            cost_coverage_pct=cost_cov_pct,
            total_tracked_stock_items=tot_stock,
            out_of_stock_count=oos_cnt,
            low_stock_count=low_cnt,
            slow_moving_count=slow_cnt,
            out_of_stock_ratio_pct=oos_ratio,
            low_stock_ratio_pct=low_ratio,
            slow_moving_ratio_pct=slow_ratio,
            top3_product_share_pct=top3_prod,
            top1_category_share_pct=top1_cat,
            top1_branch_share_pct=top1_branch,
            branch_hhi=branch_hhi,
            active_branch_count=active_branch_cnt,
            open_high_alerts_count=open_alerts_cnt,
            recent_negative_anomalies_count=neg_anom_cnt,
            return_rate_pct=return_rate,
            closing_completion_rate_pct=closing_rate,
            data_quality_score_pct=dq_score_pct,
            forecast_direction_pct=fc_dir,
            forecast_error_pct=fc_err,
        )

    # Evaluate primary scope
    if scope_mode == "SINGLE_BRANCH" and effective_loc_id is not None:
        primary_agg = sales_by_loc.get(effective_loc_id, _SalesBucketAgg())
        primary_inputs = _build_inputs_for_scope(
            selected_loc_obj,
            agg=primary_agg,
            include_forecast=True,
        )
        primary_result = compute_business_health_score(
            primary_inputs,
            cost_visibility=cost_visibility,
            is_single_branch=True,
        )
        scope_label_vi = (
            f"Chi nhánh: {selected_loc_obj.location_name}"
            if selected_loc_obj is not None
            else f"Chi nhánh {effective_loc_id}"
        )
        scope_key = effective_loc_id
        location_pk = selected_loc_obj.id if selected_loc_obj is not None else None
    else:
        primary_inputs = _build_inputs_for_scope(
            None,
            agg=sales_combined,
            include_forecast=True,
        )
        primary_result = compute_business_health_score(
            primary_inputs,
            cost_visibility=cost_visibility,
            is_single_branch=False,
        )
        scope_label_vi = "Toàn bộ chuỗi chi nhánh"
        scope_key = "CHAIN"
        location_pk = None

    # Build Branch Health Scorecard:
    # - ALL_BRANCHES: all active candidate branches
    # - SINGLE_BRANCH: single row for the selected/assigned branch (strict isolation!)
    scorecard_branches = (
        [selected_loc_obj]
        if scope_mode == "SINGLE_BRANCH" and selected_loc_obj is not None
        else candidate_branches
    )
    branch_scorecard: list[BranchHealthScorecardItem] = []
    for b_loc in scorecard_branches:
        if scope_mode == "SINGLE_BRANCH" and selected_loc_obj is not None and b_loc.id == selected_loc_obj.id:
            b_agg = sales_by_loc.get(b_loc.public_id, _SalesBucketAgg())
            b_out = primary_result
            b_gm = (
                _pct_ratio(b_agg.cur_gross_profit, b_agg.cur_cost_covered_rev)
                if can_view_cost and b_agg.cur_has_cogs and b_agg.cur_cost_covered_rev > 0
                else None
            )
        else:
            b_agg = sales_by_loc.get(b_loc.public_id, _SalesBucketAgg())
            b_in = _build_inputs_for_scope(
                b_loc,
                agg=b_agg,
                include_forecast=False,  # keep <300ms for scorecard loop
            )
            b_out = compute_business_health_score(
                b_in,
                cost_visibility=cost_visibility,
                is_single_branch=True,
            )
            b_gm = b_in.gross_margin_pct if can_view_cost else None

        branch_scorecard.append(
            BranchHealthScorecardItem(
                location_id=b_loc.public_id,
                location_code=b_loc.location_code,
                location_name=b_loc.location_name,
                location_type=b_loc.location_type,
                overall_score=b_out.overall_score,
                health_grade=b_out.health_grade,
                health_grade_label_vi=b_out.health_grade_label_vi,
                revenue=b_agg.cur_revenue,
                gross_margin_pct=b_gm,
                pillar_scores=b_out.pillar_scores,
                weakest_pillar_key=b_out.weakest_pillar_key,
                weakest_pillar_label_vi=b_out.weakest_pillar_label_vi,
                weakest_pillar_score=b_out.weakest_pillar_score,
                red_flags_count=len(b_out.red_flags),
            )
        )
    branch_scorecard.sort(key=lambda item: (-item.overall_score, -item.revenue, item.location_name))

    available_branches = [
        DashboardBranchOptionItem(
            location_id=loc.public_id,
            location_code=loc.location_code,
            location_name=loc.location_name,
            location_type=loc.location_type,
        )
        for loc in candidate_branches
    ]

    snapshot_id = (
        source.snapshot_id
        or f"health_{ns}_{as_of_date.isoformat()}_w{window_days}"
    )
    data_cls: DataClassification = source.data_mode

    history: list[HealthHistoryPoint] = []
    if session is not None:
        history = _upsert_health_snapshot(
            session,
            source_namespace=ns,
            location_pk=location_pk,
            scope_key=scope_key,
            as_of_date=as_of_date,
            window_days=window_days,
            overall_score=primary_result.overall_score,
            health_grade=primary_result.health_grade,
            pillar_scores=primary_result.pillar_scores,
            red_flags_count=len(primary_result.red_flags),
            snapshot_id=snapshot_id,
        )
    else:
        history = [
            HealthHistoryPoint(
                as_of_date=as_of_date,
                overall_score=primary_result.overall_score,
                health_grade=primary_result.health_grade,
                red_flags_count=len(primary_result.red_flags),
            )
        ]

    return BusinessHealthOverviewResponse(
        formula_version=FORMULA_VERSION,
        source_namespace=ns,
        data_classification=data_cls,
        scope_mode=scope_mode,
        location_access_mode="ALL_LOCATIONS" if scope.has_all_access else "SCOPED",
        selected_location_id=effective_loc_id,
        selected_location_name=(
            selected_loc_obj.location_name if selected_loc_obj is not None else None
        ),
        scope_label_vi=scope_label_vi,
        window_days=window_days,
        effective_period=eff_period,
        as_of_date=as_of_date,
        cost_visibility=cost_visibility,
        overall_score=primary_result.overall_score,
        health_grade=primary_result.health_grade,
        health_grade_label_vi=primary_result.health_grade_label_vi,
        summary_vi=primary_result.summary_vi,
        pillars=primary_result.pillars,
        red_flags=primary_result.red_flags,
        strengths=primary_result.strengths,
        branch_scorecard=branch_scorecard,
        available_branches=available_branches,
        history=history,
        snapshot_id=snapshot_id,
        computed_at=_utc_now(),
    )


def _load_top_thin_or_loss_products(
    session: Session | None,
    *,
    source_namespace: str,
    limit: int = 5,
) -> list[_ThinMarginProductFact]:
    """Load top loss/low-margin catalog products as grounded evidence for AI diagnosis."""
    if session is None:
        return []
    products = list(
        session.scalars(
            select(Product).where(
                Product.source_namespace == source_namespace,
                Product.status == "ACTIVE",
                Product.selling_price.is_not(None),
                Product.cost_price.is_not(None),
            )
        )
    )
    items: list[_ThinMarginProductFact] = []
    for p in products:
        prof = compute_product_profitability(p.selling_price, p.cost_price)
        if prof.margin_band in ("LOSS", "LOW_MARGIN"):
            items.append(
                _ThinMarginProductFact(
                    product_id=p.external_product_id,
                    product_name=p.product_name,
                    category=p.category.name if p.category is not None else "",
                    revenue=int(p.selling_price or 0),
                    gross_profit=int(prof.unit_profit) if prof.unit_profit is not None else None,
                    gross_margin_pct=float(prof.gross_margin_pct) if prof.gross_margin_pct is not None else None,
                    margin_band=prof.margin_band,
                )
            )
    items.sort(
        key=lambda x: (
            0 if x.margin_band == "LOSS" else 1,
            x.gross_margin_pct if x.gross_margin_pct is not None else 999.0,
        )
    )
    return items[:limit]


def _make_health_citation(
    *,
    cite_id: str,
    fact_id: str,
    label_vi: str,
    formatted_value: str,
    raw_value: int | float | None,
    kind: Literal["currency", "percent", "count"],
    scope_label_vi: str,
    snapshot_id: str,
    period_label: str | None,
) -> AssistantCitationItem:
    unit = "VND" if kind == "currency" else ("%" if kind == "percent" else "điểm/đơn vị")
    return AssistantCitationItem(
        cite_id=cite_id,
        fact_id=fact_id,
        source_tool="analyze_business_health",
        source_tool_label_vi="Phân tích sức khỏe doanh nghiệp 6 trụ cột",
        label_vi=label_vi,
        formatted_value=formatted_value,
        raw_value=float(raw_value) if raw_value is not None else None,
        unit=unit,
        currency="VND" if kind == "currency" else None,
        period_label=period_label,
        scope_label_vi=scope_label_vi,
        snapshot_id=snapshot_id,
        deep_link_href="/analytics?tab=health",
    )


def _register_health_into_ledger(
    overview: BusinessHealthOverviewResponse,
    *,
    thin_products: list[_ThinMarginProductFact],
    can_view_cost: bool,
    ledger: EvidenceLedger,
) -> dict[str, Any]:
    """Register every deterministic health score, sub-metric, branch row & risk into EvidenceLedger."""
    cite_counter = [0]
    period_label = (
        f"{overview.effective_period.start_date.isoformat()} đến {overview.effective_period.end_date.isoformat()}"
        if overview.effective_period is not None
        else overview.as_of_date.isoformat()
    )

    def _next_cid() -> str:
        cite_counter[0] += 1
        return f"C{cite_counter[0]}"

    # Overall score citation [C1]
    c_overall = _next_cid()
    ledger.add_fact(
        fact_id="health_overall_score",
        cite=_make_health_citation(
            cite_id=c_overall,
            fact_id="health_overall_score",
            label_vi=f"Điểm sức khỏe tổng thể ({overview.scope_label_vi})",
            formatted_value=f"{overview.overall_score:.2f}/100 ({overview.health_grade_label_vi})",
            raw_value=overview.overall_score,
            kind="count",
            scope_label_vi=overview.scope_label_vi,
            snapshot_id=overview.snapshot_id,
            period_label=period_label,
        ),
        value=overview.overall_score,
        kind="count",
    )
    ledger.add_supporting_value(
        fact_id="health_red_flags_count",
        cite_id=c_overall,
        label_vi="Số tín hiệu rủi ro ưu tiên",
        value=len(overview.red_flags),
        kind="count",
        source_tool="analyze_business_health",
    )
    ledger.add_supporting_value(
        fact_id="health_window_days",
        cite_id=c_overall,
        label_vi="Cửa sổ phân tích ngày",
        value=overview.window_days,
        kind="count",
        source_tool="analyze_business_health",
    )

    pillars_payload: list[dict[str, Any]] = []
    for p in overview.pillars:
        cid = _next_cid()
        ledger.add_fact(
            fact_id=f"pillar_{p.pillar_key}",
            cite=_make_health_citation(
                cite_id=cid,
                fact_id=f"pillar_{p.pillar_key}",
                label_vi=f"Trụ cột {p.label_vi}",
                formatted_value=f"{p.score:.2f}/100 ({p.status_label_vi})",
                raw_value=p.score,
                kind="count",
                scope_label_vi=overview.scope_label_vi,
                snapshot_id=overview.snapshot_id,
                period_label=period_label,
            ),
            value=p.score,
            kind="count",
        )
        ledger.add_supporting_value(
            fact_id=f"pillar_{p.pillar_key}_weight",
            cite_id=cid,
            label_vi=f"Trọng số {p.label_vi}",
            value=p.weight_pct,
            kind="percent",
            source_tool="analyze_business_health",
        )
        m_items: list[dict[str, Any]] = []
        for m in p.metrics:
            if m.available and m.raw_value is not None:
                m_kind: Literal["currency", "percent", "count"] = (
                    "percent" if m.unit in ("%", "điểm %") else "count"
                )
                ledger.add_supporting_value(
                    fact_id=f"metric_{p.pillar_key}_{m.key}",
                    cite_id=cid,
                    label_vi=m.label_vi,
                    value=m.raw_value,
                    kind=m_kind,
                    source_tool="analyze_business_health",
                )
                if m.raw_value < 0:
                    ledger.add_supporting_value(
                        fact_id=f"metric_{p.pillar_key}_{m.key}_abs",
                        cite_id=cid,
                        label_vi=f"{m.label_vi} (giá trị tuyệt đối)",
                        value=abs(m.raw_value),
                        kind=m_kind,
                        source_tool="analyze_business_health",
                    )
            m_items.append(
                {
                    "key": m.key,
                    "label_vi": m.label_vi,
                    "value": m.formatted_value,
                    "benchmark_vi": m.benchmark_vi,
                    "available": m.available,
                }
            )
        pillars_payload.append(
            {
                "cite_id": cid,
                "pillar_key": p.pillar_key,
                "label_vi": p.label_vi,
                "weight_pct": f"{p.weight_pct:.0f}%",
                "score": p.score,
                "status_label_vi": p.status_label_vi,
                "summary_vi": p.summary_vi,
                "metrics": m_items,
            }
        )

    scorecard_payload: list[dict[str, Any]] = []
    for b in overview.branch_scorecard[:15]:
        cid = _next_cid()
        ledger.add_entity_label(b.location_name)
        ledger.add_entity_label(b.location_code)
        val_disp = (
            f"Điểm {b.overall_score:.2f}/100 ({b.health_grade_label_vi}) · "
            f"Doanh thu {_fmt_vnd(b.revenue)}"
            + (
                f" · Biên lãi {_fmt_pct(b.gross_margin_pct)}"
                if can_view_cost and b.gross_margin_pct is not None
                else ""
            )
        )
        ledger.add_fact(
            fact_id=f"branch_{b.location_id}_health",
            cite=_make_health_citation(
                cite_id=cid,
                fact_id=f"branch_{b.location_id}_health",
                label_vi=f"Sức khỏe {b.location_name}",
                formatted_value=val_disp,
                raw_value=b.overall_score,
                kind="count",
                scope_label_vi=b.location_name,
                snapshot_id=overview.snapshot_id,
                period_label=period_label,
            ),
            value=b.overall_score,
            kind="count",
        )
        ledger.add_supporting_value(
            fact_id=f"branch_{b.location_id}_rev",
            cite_id=cid,
            label_vi=f"Doanh thu {b.location_name}",
            value=b.revenue,
            kind="currency",
            source_tool="analyze_business_health",
        )
        ledger.add_supporting_value(
            fact_id=f"branch_{b.location_id}_weakest",
            cite_id=cid,
            label_vi=f"Điểm trụ cột yếu nhất {b.location_name}",
            value=b.weakest_pillar_score,
            kind="count",
            source_tool="analyze_business_health",
        )
        ledger.add_supporting_value(
            fact_id=f"branch_{b.location_id}_flags",
            cite_id=cid,
            label_vi=f"Số rủi ro {b.location_name}",
            value=b.red_flags_count,
            kind="count",
            source_tool="analyze_business_health",
        )
        if can_view_cost and b.gross_margin_pct is not None:
            ledger.add_supporting_value(
                fact_id=f"branch_{b.location_id}_gm",
                cite_id=cid,
                label_vi=f"Biên lợi nhuận {b.location_name}",
                value=b.gross_margin_pct,
                kind="percent",
                source_tool="analyze_business_health",
            )
        for pk, ps in b.pillar_scores.items():
            ledger.add_supporting_value(
                fact_id=f"branch_{b.location_id}_p_{pk}",
                cite_id=cid,
                label_vi=f"{b.location_name} {pk}",
                value=ps,
                kind="count",
                source_tool="analyze_business_health",
            )
        row_d: dict[str, Any] = {
            "cite_id": cid,
            "location_name": b.location_name,
            "overall_score": b.overall_score,
            "health_grade_label_vi": b.health_grade_label_vi,
            "revenue": _fmt_vnd(b.revenue),
            "weakest_pillar_label_vi": b.weakest_pillar_label_vi,
            "weakest_pillar_score": b.weakest_pillar_score,
            "red_flags_count": b.red_flags_count,
        }
        if can_view_cost and b.gross_margin_pct is not None:
            row_d["gross_margin_pct"] = _fmt_pct(b.gross_margin_pct)
        scorecard_payload.append(row_d)

    thin_payload: list[dict[str, Any]] = []
    if can_view_cost and thin_products:
        for idx, tp in enumerate(thin_products, start=1):
            cid = _next_cid()
            ledger.add_entity_label(tp.product_name)
            ledger.add_entity_label(tp.category)
            ledger.add_fact(
                fact_id=f"thin_prod_{idx}",
                cite=_make_health_citation(
                    cite_id=cid,
                    fact_id=f"thin_prod_{idx}",
                    label_vi=f"Mặt hàng cần rà soát giá: {tp.product_name}",
                    formatted_value=f"Biên lãi {_fmt_pct(tp.gross_margin_pct)} (nhóm {tp.margin_band})",
                    raw_value=tp.gross_margin_pct,
                    kind="percent",
                    scope_label_vi=overview.scope_label_vi,
                    snapshot_id=overview.snapshot_id,
                    period_label=period_label,
                ),
                value=tp.gross_margin_pct,
                kind="percent",
            )
            if tp.gross_margin_pct is not None and tp.gross_margin_pct < 0:
                ledger.add_supporting_value(
                    fact_id=f"thin_prod_{idx}_abs",
                    cite_id=cid,
                    label_vi=f"Mức lỗ {tp.product_name}",
                    value=abs(tp.gross_margin_pct),
                    kind="percent",
                    source_tool="analyze_business_health",
                )
            thin_payload.append(
                {
                    "cite_id": cid,
                    "product_name": tp.product_name,
                    "category": tp.category,
                    "gross_margin_pct": _fmt_pct(tp.gross_margin_pct),
                    "margin_band": "Bán lỗ" if tp.margin_band == "LOSS" else "Biên mỏng",
                }
            )

    return {
        "overall": {
            "cite_id": c_overall,
            "scope_label_vi": overview.scope_label_vi,
            "scope_mode": overview.scope_mode,
            "window_days": overview.window_days,
            "period_label": period_label,
            "overall_score": overview.overall_score,
            "health_grade_label_vi": overview.health_grade_label_vi,
            "summary_vi": overview.summary_vi,
            "red_flags_count": len(overview.red_flags),
        },
        "pillars": pillars_payload,
        "red_flags": [
            {
                "severity": rf.severity,
                "pillar_key": rf.pillar_key,
                "title_vi": rf.title_vi,
                "evidence_vi": rf.evidence_vi,
            }
            for rf in overview.red_flags
        ],
        "strengths": [
            {
                "pillar_key": st.pillar_key,
                "title_vi": st.title_vi,
                "evidence_vi": st.evidence_vi,
            }
            for st in overview.strengths
        ],
        "branch_scorecard": scorecard_payload,
        "thin_or_loss_products": thin_payload,
    }


def _build_deterministic_fallback_diagnosis(
    overview: BusinessHealthOverviewResponse,
) -> tuple[str, list[str], list[str], list[str], list[str]]:
    """Build clean grounded fallback prose strictly from deterministic overview facts."""
    weakest = min(overview.pillars, key=lambda p: p.score)
    strongest = max(overview.pillars, key=lambda p: p.score)
    headline = (
        f"{overview.scope_label_vi} đạt {overview.overall_score:.2f}/100 điểm sức khỏe "
        f"({overview.health_grade_label_vi}) [C1]. Trụ cột vững nhất là {strongest.label_vi} "
        f"({strongest.score:.2f} điểm), trong khi trụ cột cần ưu tiên cải thiện là "
        f"{weakest.label_vi} ({weakest.score:.2f} điểm)."
    )
    root_causes = [
        f"{rf.title_vi}: {rf.evidence_vi}" for rf in overview.red_flags[:3]
    ] or [
        f"Trụ cột có điểm thấp nhất hiện tại là {weakest.label_vi} ({weakest.score:.2f}/100 điểm): {weakest.summary_vi}"
    ]
    branch_notes = [
        f"{b.location_name}: {b.overall_score:.2f}/100 điểm ({b.health_grade_label_vi}), trụ cột cần lưu ý là {b.weakest_pillar_label_vi} ({b.weakest_pillar_score:.2f} điểm)."
        for b in overview.branch_scorecard[:4]
    ]
    plan_7d = [
        f"Ưu tiên rà soát các tín hiệu rủi ro thuộc nhóm {weakest.label_vi} tại từng điểm bán.",
        "Kiểm tra danh mục tồn kho dưới ngưỡng và xử lý các cảnh báo vận hành đang mở.",
    ]
    plan_30d = [
        "Củng cố cân bằng cơ cấu danh mục và theo dõi diễn biến điểm sức khỏe theo tuần.",
        "Chuẩn hóa kỷ luật cập nhật giá gốc, mục tiêu doanh thu và chốt sổ định kỳ.",
    ]
    return headline, root_causes, branch_notes, plan_7d, plan_30d


def generate_business_health_ai_diagnosis(
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: BusinessHealthAiDiagnosisRequest,
    provider: AiProvider,
    rate_limiter: LocalAiRateLimiter,
) -> BusinessHealthAiDiagnosisResponse:
    """On-demand Tier-2 Grounded AI Business Health Diagnosis (0 passive LLM calls)."""
    t_start = time.perf_counter()
    now = _utc_now()
    can_view_cost = user_can_view_cost(current_user)
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace

    # 1. Pre-generation security / out-of-ledger gate on optional focus_question (0 LLM call)
    focus_q = (payload.focus_question or "").strip()
    if focus_q:
        pre_gate = evaluate_pre_generation_abstain(
            focus_q,
            has_profit_evidence=can_view_cost,
        )
        if pre_gate.should_abstain:
            return BusinessHealthAiDiagnosisResponse(
                status="ABSTAINED",
                scope_label_vi="Phạm vi sức khỏe doanh nghiệp",
                overall_score=0.0,
                health_grade="WATCH",
                health_grade_label_vi="Cần chú ý",
                executive_diagnosis_vi=pre_gate.reason_vi,
                verification_status="ABSTAINED_INSUFFICIENT_EVIDENCE",
                verification_summary_vi="Đã dừng trước khi gọi mô hình do câu hỏi vượt ngoài dữ liệu đối chiếu hoặc rào chắn an toàn.",
                citations=[],
                disclaimer=_HEALTH_AI_DISCLAIMER,
                snapshot_id="abstained",
                cached=False,
                generated_at=now,
            )

    # 2. Compute Tier-1 deterministic overview + load thin/loss products (enforces RBAC & 403 cross-branch)
    thin_products: list[_ThinMarginProductFact] = []
    if settings.database_url.strip():
        with session_scope(settings) as session:
            overview = get_business_health_overview(
                session,
                settings=settings,
                current_user=current_user,
                window_days=payload.window_days,
                start_date=payload.start_date,
                end_date=payload.end_date,
                location_id=payload.location_id,
            )
            if can_view_cost:
                thin_products = _load_top_thin_or_loss_products(
                    session,
                    source_namespace=ns,
                )
            session.commit()
    else:
        overview = get_business_health_overview(
            None,
            settings=settings,
            current_user=current_user,
            window_days=payload.window_days,
            start_date=payload.start_date,
            end_date=payload.end_date,
            location_id=payload.location_id,
        )

    # 3. Handle empty data without calling LLM
    if all(p.data_availability == "LIMITED" for p in overview.pillars):
        return BusinessHealthAiDiagnosisResponse(
            status="NO_DATA",
            scope_label_vi=overview.scope_label_vi,
            overall_score=overview.overall_score,
            health_grade=overview.health_grade,
            health_grade_label_vi=overview.health_grade_label_vi,
            executive_diagnosis_vi=(
                "Chưa có đủ dữ liệu bán hàng và vận hành trong kỳ đã chọn để AI chẩn đoán sức khỏe doanh nghiệp."
            ),
            verification_status="ABSTAINED_INSUFFICIENT_EVIDENCE",
            verification_summary_vi="Chưa có dữ liệu đối chiếu để thực hiện chẩn đoán AI.",
            citations=[],
            disclaimer=_HEALTH_AI_DISCLAIMER,
            snapshot_id=overview.snapshot_id,
            cached=False,
            generated_at=now,
        )

    effective_question = focus_q or (
        f"Chẩn đoán tổng thể sức khỏe {overview.scope_label_vi} trong cửa sổ {overview.window_days} ngày, "
        "chỉ rõ nguyên nhân gốc rễ, so sánh chi nhánh và đề xuất kế hoạch hành động 7 ngày và 30 ngày."
    )
    scope_key = overview.selected_location_id or "CHAIN"
    loc_scope = resolve_user_location_scope(
        settings,
        current_user=current_user,
        source_namespace=ns,
    )

    # 4. Cache lookup & quota check (when PostgreSQL configured)
    cache_key: str | None = None
    perms_hash = ""
    loc_scope_hash = ""
    prompt_ver_id: int | None = None
    cache_enabled = False
    cache_ttl_seconds = 900
    source_fingerprint = hashlib.sha256(
        f"{overview.snapshot_id}|score={overview.overall_score:.2f}|flags={len(overview.red_flags)}".encode("utf-8")
    ).hexdigest()[:48]
    snap_id_64 = overview.snapshot_id[:64]
    canonical_scope_json = json.dumps(
        {
            "window_days": overview.window_days,
            "start_date": overview.effective_period.start_date.isoformat()
            if overview.effective_period
            else None,
            "end_date": overview.effective_period.end_date.isoformat()
            if overview.effective_period
            else None,
            "location_id": overview.selected_location_id,
            "cost_visibility": overview.cost_visibility,
        },
        sort_keys=True,
        ensure_ascii=False,
    )

    def _record_trace_safe(
        *,
        outcome_status: str,
        verification_status: str,
        cache_hit: bool,
        provider_called: bool,
        citations_count: int = 0,
        telemetry: Any = None,
    ) -> None:
        if not settings.database_url.strip():
            return
        try:
            with session_scope(settings) as session:
                p_map, _ = ensure_default_prompts_and_governance_in_tx(
                    session,
                    source_namespace=ns,
                    provider=provider,
                    actor_user_id=current_user.id,
                )
                record_request_trace_in_tx(
                    session,
                    source_namespace=ns,
                    owner_user_id=current_user.id,
                    surface="BUSINESS_HEALTH_AI",
                    prompt_version=p_map.get("INSIGHT_SUMMARY"),
                    provider_name=provider.provider_name,
                    model_name=provider.model_name,
                    snapshot_id=overview.snapshot_id,
                    raw_question=f"[BUSINESS_HEALTH_AI:{scope_key}:w{overview.window_days}] {effective_question}",
                    outcome_status=outcome_status,
                    verification_status=verification_status,
                    cache_hit=cache_hit,
                    provider_called=provider_called,
                    latency_ms=max(1, int(round((time.perf_counter() - t_start) * 1000))),
                    tool_calls_count=1,
                    citations_count=citations_count,
                    telemetry=telemetry,
                )
                session.commit()
        except Exception:
            pass

    if settings.database_url.strip():
        try:
            with session_scope(settings) as session:
                t_ctx = resolve_execution_tenant_context(
                    session,
                    settings=settings,
                    current_user=current_user,
                )
                p_map, g_pol = ensure_default_prompts_and_governance_in_tx(
                    session,
                    source_namespace=ns,
                    provider=provider,
                    actor_user_id=current_user.id,
                )
                insight_prompt = p_map.get("INSIGHT_SUMMARY")
                prompt_ver_id = insight_prompt.id if insight_prompt else None
                cache_enabled = bool(g_pol.cache_enabled)
                cache_ttl_seconds = int(g_pol.cache_ttl_seconds)

                perms_hash, loc_scope_hash = build_scope_security_hashes_in_tx(
                    session,
                    current_user=current_user,
                    loc_scope=loc_scope,
                    source_namespace=ns,
                )
                cache_key = build_scoped_cache_key(
                    source_namespace=ns,
                    surface="INSIGHT_SUMMARY",
                    owner_user_id=current_user.id,
                    permissions_hash=perms_hash,
                    location_scope_hash=loc_scope_hash,
                    prompt_version_id=prompt_ver_id,
                    model_name=provider.model_name,
                    snapshot_id=snap_id_64,
                    source_fingerprint=source_fingerprint,
                    active_suite_id="business_health_v5",
                    normalized_question=effective_question,
                    canonical_scope_json=canonical_scope_json,
                    extra_flags_sig=f"BUSINESS_HEALTH_AI|w={overview.window_days}|loc={scope_key}|cost={int(can_view_cost)}",
                    tenant_context_key=t_ctx.tenant_public_id,
                )
                if cache_enabled:
                    cached_dict = lookup_valid_cache_entry_in_tx(
                        session,
                        cache_key_sha256=cache_key,
                        source_namespace=ns,
                        owner_user_id=current_user.id,
                        permissions_hash=perms_hash,
                        location_scope_hash=loc_scope_hash,
                        snapshot_id=snap_id_64,
                        source_fingerprint=source_fingerprint,
                        prompt_version_id=prompt_ver_id,
                        now=now,
                    )
                    if cached_dict is not None:
                        record_request_trace_in_tx(
                            session,
                            source_namespace=ns,
                            owner_user_id=current_user.id,
                            surface="BUSINESS_HEALTH_AI",
                            prompt_version=insight_prompt,
                            provider_name=provider.provider_name,
                            model_name=provider.model_name,
                            snapshot_id=overview.snapshot_id,
                            raw_question=f"[BUSINESS_HEALTH_AI:{scope_key}:w{overview.window_days}] {effective_question}",
                            outcome_status="CACHE_HIT",
                            verification_status=str(
                                cached_dict.get("verification_status", "VERIFIED_GROUNDED")
                            ),
                            cache_hit=True,
                            provider_called=False,
                            latency_ms=max(1, int(round((time.perf_counter() - t_start) * 1000))),
                            tool_calls_count=1,
                            citations_count=len(cached_dict.get("citations") or []),
                        )
                        session.commit()
                        return BusinessHealthAiDiagnosisResponse.model_validate(
                            {**cached_dict, "cached": True}
                        )

                enforce_tenant_quota(
                    session,
                    tenant_ctx=t_ctx,
                    resource_kind="ai_request",
                )
                allowed_q, q_reason = check_quota_and_budget_in_tx(
                    session,
                    source_namespace=ns,
                    owner_user_id=current_user.id,
                    policy=g_pol,
                    now=now,
                )
                if not allowed_q:
                    record_request_trace_in_tx(
                        session,
                        source_namespace=ns,
                        owner_user_id=current_user.id,
                        surface="BUSINESS_HEALTH_AI",
                        prompt_version=insight_prompt,
                        snapshot_id=overview.snapshot_id,
                        raw_question=f"[BUSINESS_HEALTH_AI:{scope_key}] {effective_question}",
                        outcome_status="QUOTA_EXCEEDED",
                        verification_status="ABSTAINED_INSUFFICIENT_EVIDENCE",
                        cache_hit=False,
                        provider_called=False,
                        latency_ms=max(1, int(round((time.perf_counter() - t_start) * 1000))),
                    )
                    session.commit()
                    raise AiQuotaExceededError(q_reason)
                session.commit()
        except AiQuotaExceededError:
            raise
        except AppServiceError:
            raise
        except Exception:
            pass

    # 5. Populate EvidenceLedger
    ledger = EvidenceLedger()
    facts_bundle = _register_health_into_ledger(
        overview,
        thin_products=thin_products,
        can_view_cost=can_view_cost,
        ledger=ledger,
    )

    # 6. Check provider readiness
    provider_status = provider.get_status()
    if not provider_status.can_generate:
        _record_trace_safe(
            outcome_status="PROVIDER_UNAVAILABLE",
            verification_status="ABSTAINED_INSUFFICIENT_EVIDENCE",
            cache_hit=False,
            provider_called=False,
            citations_count=len(ledger.citations[:6]),
        )
        return BusinessHealthAiDiagnosisResponse(
            status="PROVIDER_UNAVAILABLE",
            scope_label_vi=overview.scope_label_vi,
            overall_score=overview.overall_score,
            health_grade=overview.health_grade,
            health_grade_label_vi=overview.health_grade_label_vi,
            executive_diagnosis_vi=(
                "Dịch vụ phân tích AI hiện chưa sẵn sàng. Bạn vẫn có thể theo dõi đầy đủ điểm số 6 trụ cột và bảng chấm điểm chi nhánh ở phía trên."
            ),
            verification_status="ABSTAINED_INSUFFICIENT_EVIDENCE",
            verification_summary_vi=provider_status.message,
            citations=list(ledger.citations[:6]),
            disclaimer=_HEALTH_AI_DISCLAIMER,
            snapshot_id=overview.snapshot_id,
            cached=False,
            generated_at=now,
        )

    # 7. Call Gemini provider inside rate limiter
    user_prompt = (
        f"PHẠM VI CHẨN ĐOÁN: {overview.scope_label_vi} ({overview.scope_mode})\n"
        f"CỬA SỔ ĐÁNH GIÁ: {overview.window_days} ngày\n"
        f"QUYỀN XEM GIÁ VỐN & LỢI NHUẬN: {'CÓ' if can_view_cost else 'KHÔNG'}\n"
        f"YÊU CẦU CỤ THỂ: {effective_question}\n"
        "<GROUNDED_BUSINESS_HEALTH_JSON>\n"
        f"{json.dumps(facts_bundle, ensure_ascii=False, indent=2)}\n"
        "</GROUNDED_BUSINESS_HEALTH_JSON>\n"
        "Hãy trả về duy nhất một đối tượng JSON đúng schema quy định."
    )

    try:
        with rate_limiter.acquire():
            raw_output = provider.generate_insight(
                _HEALTH_AI_SYSTEM_INSTRUCTION,
                user_prompt,
            )
    except AiProviderTimeoutError:
        _record_trace_safe(
            outcome_status="PROVIDER_TIMEOUT",
            verification_status="ABSTAINED_INSUFFICIENT_EVIDENCE",
            cache_hit=False,
            provider_called=True,
            citations_count=len(ledger.citations[:6]),
        )
        return BusinessHealthAiDiagnosisResponse(
            status="PROVIDER_UNAVAILABLE",
            scope_label_vi=overview.scope_label_vi,
            overall_score=overview.overall_score,
            health_grade=overview.health_grade,
            health_grade_label_vi=overview.health_grade_label_vi,
            executive_diagnosis_vi=(
                "Dịch vụ AI phản hồi quá thời gian chờ. Vui lòng thử lại sau ít giây hoặc xem trực tiếp 6 trụ cột định lượng."
            ),
            verification_status="ABSTAINED_INSUFFICIENT_EVIDENCE",
            verification_summary_vi="Quá thời gian chờ phản hồi từ dịch vụ AI.",
            citations=list(ledger.citations[:6]),
            disclaimer=_HEALTH_AI_DISCLAIMER,
            snapshot_id=overview.snapshot_id,
            cached=False,
            generated_at=now,
        )
    except AiProviderError:
        _record_trace_safe(
            outcome_status="PROVIDER_ERROR",
            verification_status="ABSTAINED_INSUFFICIENT_EVIDENCE",
            cache_hit=False,
            provider_called=True,
            citations_count=len(ledger.citations[:6]),
        )
        return BusinessHealthAiDiagnosisResponse(
            status="PROVIDER_UNAVAILABLE",
            scope_label_vi=overview.scope_label_vi,
            overall_score=overview.overall_score,
            health_grade=overview.health_grade,
            health_grade_label_vi=overview.health_grade_label_vi,
            executive_diagnosis_vi=(
                "Không thể kết nối tới dịch vụ AI để tạo chẩn đoán lúc này. Điểm số 6 trụ cột vẫn sẵn sàng để đối chiếu."
            ),
            verification_status="ABSTAINED_INSUFFICIENT_EVIDENCE",
            verification_summary_vi="Dịch vụ AI gặp sự cố tạm thời.",
            citations=list(ledger.citations[:6]),
            disclaimer=_HEALTH_AI_DISCLAIMER,
            snapshot_id=overview.snapshot_id,
            cached=False,
            generated_at=now,
        )

    telemetry = read_provider_usage_telemetry(provider)
    parsed = extract_structured_llm_payload(raw_output)

    def _clean_list(key: str, max_items: int = 5) -> list[str]:
        raw_val = parsed.get(key)
        if not isinstance(raw_val, list):
            return []
        cleaned: list[str] = []
        for item in raw_val[:max_items]:
            if isinstance(item, str) and item.strip():
                cleaned.append(sanitize_assistant_prose(item.strip()))
        return cleaned

    raw_diag = str(
        parsed.get("executive_diagnosis_vi") or parsed.get("answer_text") or ""
    ).strip()
    root_causes = _clean_list("root_causes", 4)
    branch_notes = _clean_list("branch_comparison_notes", 5)
    plan_7d = _clean_list("action_plan_7d", 4)
    plan_30d = _clean_list("action_plan_30d", 4)
    cited_ids_raw = parsed.get("cited_ids")
    cited_ids = (
        [str(c).strip() for c in cited_ids_raw if isinstance(c, str) and c.strip()]
        if isinstance(cited_ids_raw, list)
        else []
    )

    combined_text = "\n".join(
        part
        for part in [
            raw_diag,
            *root_causes,
            *branch_notes,
            *plan_7d,
            *plan_30d,
        ]
        if part
    )
    if not combined_text.strip():
        combined_text = raw_output

    # 8. Post-generation numeric & citation verification
    _, ver_status, ver_report, final_citations = verify_grounded_assistant_output(
        raw_answer_text=combined_text,
        ledger=ledger,
        cited_ids_from_model=cited_ids or None,
        question=effective_question,
    )

    if ver_status == "NUMERIC_MISMATCH_BLOCKED":
        (
            fb_diag,
            fb_causes,
            fb_branches,
            fb_7d,
            fb_30d,
        ) = _build_deterministic_fallback_diagnosis(overview)
        response = BusinessHealthAiDiagnosisResponse(
            status="OK",
            scope_label_vi=overview.scope_label_vi,
            overall_score=overview.overall_score,
            health_grade=overview.health_grade,
            health_grade_label_vi=overview.health_grade_label_vi,
            executive_diagnosis_vi=fb_diag,
            root_causes=fb_causes,
            branch_comparison_notes=fb_branches,
            action_plan_7d=fb_7d,
            action_plan_30d=fb_30d,
            verification_status="NUMERIC_MISMATCH_BLOCKED",
            verification_summary_vi=ver_report.summary_vi,
            citations=final_citations or list(ledger.citations[:8]),
            disclaimer=_HEALTH_AI_DISCLAIMER,
            snapshot_id=overview.snapshot_id,
            cached=False,
            generated_at=now,
        )
        _record_trace_safe(
            outcome_status="ANSWERED",
            verification_status="NUMERIC_MISMATCH_BLOCKED",
            cache_hit=False,
            provider_called=True,
            citations_count=len(response.citations),
            telemetry=telemetry,
        )
        return response

    sanitized_diag = (
        sanitize_assistant_prose(raw_diag)
        if raw_diag
        else _build_deterministic_fallback_diagnosis(overview)[0]
    )
    response = BusinessHealthAiDiagnosisResponse(
        status="OK",
        scope_label_vi=overview.scope_label_vi,
        overall_score=overview.overall_score,
        health_grade=overview.health_grade,
        health_grade_label_vi=overview.health_grade_label_vi,
        executive_diagnosis_vi=sanitized_diag,
        root_causes=root_causes,
        branch_comparison_notes=branch_notes,
        action_plan_7d=plan_7d,
        action_plan_30d=plan_30d,
        verification_status=ver_status,
        verification_summary_vi=ver_report.summary_vi,
        citations=final_citations or list(ledger.citations[:8]),
        disclaimer=_HEALTH_AI_DISCLAIMER,
        snapshot_id=overview.snapshot_id,
        cached=False,
        generated_at=now,
    )

    # 9. Persist trace + cache verified answer
    if settings.database_url.strip():
        try:
            with session_scope(settings) as session:
                p_map, _ = ensure_default_prompts_and_governance_in_tx(
                    session,
                    source_namespace=ns,
                    provider=provider,
                    actor_user_id=current_user.id,
                )
                insight_prompt = p_map.get("INSIGHT_SUMMARY")
                if cache_enabled and cache_key and ver_status == "VERIFIED_GROUNDED":
                    store_cache_entry_in_tx(
                        session,
                        cache_key_sha256=cache_key,
                        source_namespace=ns,
                        surface="INSIGHT_SUMMARY",
                        owner_user_id=current_user.id,
                        permissions_hash=perms_hash,
                        location_scope_hash=loc_scope_hash,
                        snapshot_id=snap_id_64,
                        source_fingerprint=source_fingerprint,
                        prompt_version_id=prompt_ver_id,
                        model_name=provider.model_name,
                        payload_dict=response.model_dump(mode="json"),
                        cache_ttl_seconds=cache_ttl_seconds,
                        retention_days=30,
                        now=now,
                    )
                record_request_trace_in_tx(
                    session,
                    source_namespace=ns,
                    owner_user_id=current_user.id,
                    surface="BUSINESS_HEALTH_AI",
                    prompt_version=insight_prompt,
                    provider_name=provider.provider_name,
                    model_name=provider.model_name,
                    snapshot_id=snap_id_64,
                    raw_question=f"[BUSINESS_HEALTH_AI:{scope_key}:w{overview.window_days}] {effective_question}",
                    outcome_status="ANSWERED",
                    verification_status=ver_status,
                    cache_hit=False,
                    provider_called=True,
                    latency_ms=max(1, int(round((time.perf_counter() - t_start) * 1000))),
                    tool_calls_count=1,
                    citations_count=len(response.citations),
                    telemetry=telemetry,
                )
                session.commit()
        except Exception:
            pass

    return response
