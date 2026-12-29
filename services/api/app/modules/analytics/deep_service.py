from __future__ import annotations

from calendar import monthrange
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import json
import math
from pathlib import Path
import re
import secrets

import duckdb
from sqlalchemy import or_, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.business_time import vietnam_today
from app.core.config import Settings
from app.core.errors import (
    AnalyticsSavedViewForbiddenError,
    AnalyticsSavedViewNotFoundError,
    AnalyticsValidationError,
    BusinessTargetConflictError,
    BusinessTargetNotFoundError,
    LocationAccessDeniedError,
)
from app.db.session import get_engine, normalize_postgres_dsn
from app.modules.analytics.deep_schemas import (
    AbcClass,
    AbcXyzThresholds,
    AnalyticsBenchmarkSummary,
    AnalyticsSavedViewConfig,
    AnalyticsSavedViewItem,
    AnalyticsSavedViewListResponse,
    AssortmentSignal,
    BucketComparisonStatus,
    BusinessTargetListResponse,
    BusinessTargetProgressItem,
    CreateAnalyticsSavedViewRequest,
    CreateBusinessTargetRequest,
    DailyDecompositionPoint,
    DeepAnalyticsFiltersEcho,
    DeepAnalyticsResponse,
    DeepAnalyticsScopeTotals,
    DimensionPerformanceItem,
    GrainBucketPoint,
    ParetoSummary,
    ProductAbcXyzItem,
    SeasonalityAndBenchmarkSummary,
    StoreDrilldownSummary,
    TargetPacingStatus,
    UpdateBusinessTargetRequest,
    VarianceDecompositionSummary,
    WaterfallStepItem,
    WeekdaySeasonalityPoint,
    XyzClass,
)
from app.modules.analytics.models import AnalyticsSavedView, BusinessTarget
from app.modules.analytics.repository import (
    _normalize_filter_text,
    _sql_literal,
    _validate_date_range,
    repository_has_direct_location_ids,
    resolve_analytics_repository,
)
from app.modules.analytics.returns import total_returns
from app.modules.analytics.schemas import DateRange
from app.modules.analytics.service import SalesRecord
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.metrics.registry import (
    METRIC_REGISTRY_VERSION,
    compute_average_order_value_nullable,
    compute_pct_change,
)
from app.modules.metrics.schemas import MetricCompareMode, MetricGrain
from app.modules.metrics.service import (
    _ResolvedMetricSource,
    _overlap_days,
    _python_bucket_start,
    _resolve_comparison_window,
    _resolve_source,
    _shift_year_safe,
)
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_sales_channels_for_scope,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgChannelLocationMapping, OrgLocation
from app.modules.products.models import InventoryItem, InventoryLocationStock, Product
from app.modules.sales.profiles import resolve_sales_source_profile

_PUBLIC_ID_RE = re.compile(r"^[a-z]{3,5}_[0-9a-f]{16,24}$")

WEEKDAY_LABELS_VI: tuple[str, ...] = (
    "Thứ Hai",
    "Thứ Ba",
    "Thứ Tư",
    "Thứ Năm",
    "Thứ Sáu",
    "Thứ Bảy",
    "Chủ Nhật",
)

MAX_DECOMPOSITION_DAYS = 120
MAX_PARETO_ITEMS = 200


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _advisory_lock_key(namespace: str) -> int:
    import hashlib

    digest = hashlib.sha256(f"analytics_targets:{namespace}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], byteorder="big", signed=True)


@dataclass
class _LineFact:
    order_id: str
    order_date: date
    product_id: str
    product_name: str
    category: str
    channel: str
    quantity: int
    line_revenue: int
    location_id: str | None = None


def _load_slice_lines(
    source: _ResolvedMetricSource,
    *,
    start_date: date | None,
    end_date: date | None,
    category: str | None,
    product_id: str | None,
    channel: str | None,
    allowed_channels: tuple[str, ...] | None,
    location_id: str | None = None,
    allowed_location_ids: tuple[str, ...] | None = None,
) -> list[_LineFact]:
    """Load filtered sales line facts from Silver Parquet (via DuckDB) or CSV fallback."""
    if source.silver_parquet is not None:
        conditions = ["1 = 1"]
        params: list[object] = []
        if start_date is not None:
            conditions.append("order_date >= ?")
            params.append(start_date)
        if end_date is not None:
            conditions.append("order_date <= ?")
            params.append(end_date)
        if category is not None:
            conditions.append("category = ?")
            params.append(category)
        if product_id is not None:
            conditions.append("product_id = ?")
            params.append(product_id)
        if channel is not None:
            conditions.append("TRIM(CAST(channel AS VARCHAR)) = ?")
            params.append(channel)
        if location_id is not None and source.has_direct_location_ids:
            conditions.append("TRIM(CAST(location_id AS VARCHAR)) = ?")
            params.append(location_id)
        if allowed_location_ids is not None and source.has_direct_location_ids:
            if len(allowed_location_ids) == 0:
                return []
            loc_ph = ", ".join("?" for _ in allowed_location_ids)
            conditions.append(f"TRIM(CAST(location_id AS VARCHAR)) IN ({loc_ph})")
            params.extend(allowed_location_ids)
        elif allowed_channels is not None:
            if len(allowed_channels) == 0:
                return []
            placeholders = ", ".join("?" for _ in allowed_channels)
            conditions.append(f"TRIM(CAST(channel AS VARCHAR)) IN ({placeholders})")
            params.extend(allowed_channels)

        where_sql = " AND ".join(conditions)
        p_lit = f"{_sql_literal(source.silver_parquet.as_posix())}, hive_partitioning=false"
        ch_expr = (
            "COALESCE(NULLIF(TRIM(CAST(channel AS VARCHAR)), ''), 'Chưa gán kênh')"
            if source.has_channel_column
            else "'Chưa gán kênh'"
        )
        loc_expr = (
            "NULLIF(TRIM(CAST(location_id AS VARCHAR)), '')"
            if source.has_direct_location_ids
            else "CAST(NULL AS VARCHAR)"
        )
        conn = duckdb.connect(":memory:")
        try:
            rows = conn.execute(
                f"""
                SELECT
                    CAST(order_id AS VARCHAR),
                    CAST(order_date AS DATE),
                    CAST(product_id AS VARCHAR),
                    CAST(product_name AS VARCHAR),
                    COALESCE(NULLIF(TRIM(CAST(category AS VARCHAR)), ''), 'Chưa phân loại'),
                    {ch_expr},
                    CAST(quantity AS BIGINT),
                    CAST(line_revenue AS BIGINT),
                    {loc_expr}
                FROM read_parquet({p_lit})
                WHERE {where_sql}
                """,
                params,
            ).fetchall()
        finally:
            conn.close()

        return [
            _LineFact(
                order_id=str(r[0]),
                order_date=r[1],
                product_id=str(r[2]),
                product_name=str(r[3]),
                category=str(r[4]),
                channel=str(r[5]),
                quantity=int(r[6]),
                line_revenue=int(r[7]),
                location_id=str(r[8]) if r[8] is not None else None,
            )
            for r in rows
        ]

    records: list[SalesRecord] = source.csv_records or []
    out: list[_LineFact] = []
    for rec in records:
        rec_ch = (rec.channel or "").strip()
        if start_date is not None and rec.order_date < start_date:
            continue
        if end_date is not None and rec.order_date > end_date:
            continue
        if category is not None and rec.category != category:
            continue
        if product_id is not None and rec.product_id != product_id:
            continue
        if channel is not None and rec_ch != channel:
            continue
        if allowed_channels is not None and rec_ch not in allowed_channels:
            continue
        out.append(
            _LineFact(
                order_id=rec.order_id,
                order_date=rec.order_date,
                product_id=rec.product_id,
                product_name=rec.product_name,
                category=rec.category or "Chưa phân loại",
                channel=rec_ch or "Chưa gán kênh",
                quantity=rec.quantity,
                line_revenue=rec.line_revenue,
            )
        )
    return out


def _bucket_end_and_label(b_start: date, grain: MetricGrain) -> tuple[date, str]:
    if grain == "day":
        return b_start, b_start.strftime("%d/%m/%Y")
    if grain == "week":
        b_end = b_start + timedelta(days=6)
        return b_end, f"Tuần {b_start.strftime('%d/%m')}–{b_end.strftime('%d/%m/%Y')}"
    if grain == "month":
        last_dom = monthrange(b_start.year, b_start.month)[1]
        return date(b_start.year, b_start.month, last_dom), f"Tháng {b_start.strftime('%m/%Y')}"
    return date(b_start.year, 12, 31), f"Năm {b_start.year}"


def _preceding_grain_bucket(b_start: date, grain: MetricGrain) -> DateRange:
    if grain == "day":
        prev = b_start - timedelta(days=1)
        return DateRange(start_date=prev, end_date=prev)
    if grain == "week":
        prev_s = b_start - timedelta(days=7)
        return DateRange(start_date=prev_s, end_date=prev_s + timedelta(days=6))
    if grain == "month":
        if b_start.month == 1:
            py, pm = b_start.year - 1, 12
        else:
            py, pm = b_start.year, b_start.month - 1
        last_dom = monthrange(py, pm)[1]
        return DateRange(start_date=date(py, pm, 1), end_date=date(py, pm, last_dom))
    py = b_start.year - 1
    return DateRange(start_date=date(py, 1, 1), end_date=date(py, 12, 31))


def _same_bucket_last_year(b_start: date, b_end: date, grain: MetricGrain) -> DateRange:
    if grain == "month":
        py = b_start.year - 1
        last_dom = monthrange(py, b_start.month)[1]
        return DateRange(start_date=date(py, b_start.month, 1), end_date=date(py, b_start.month, last_dom))
    if grain == "year":
        py = b_start.year - 1
        return DateRange(start_date=date(py, 1, 1), end_date=date(py, 12, 31))
    return DateRange(
        start_date=_shift_year_safe(b_start, -1),
        end_date=_shift_year_safe(b_end, -1),
    )


def _quantile_sorted_int(sorted_vals: list[int], q: float) -> int:
    if not sorted_vals:
        return 0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    frac = pos - lo
    return int(round(sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac))


def _build_drilldown_sales_query(
    *,
    effective_period: DateRange | None,
    q: str | None = None,
    channel: str | None = None,
) -> dict[str, str]:
    query: dict[str, str] = {}
    if q:
        query["q"] = q
    if channel and channel != "Chưa gán kênh":
        query["channel"] = channel
    if effective_period is not None:
        query["date_from"] = effective_period.start_date.isoformat()
        query["date_to"] = effective_period.end_date.isoformat()
    return query


def _load_inventory_and_zero_sales_catalog(
    settings: Settings,
    *,
    source_namespace: str,
    current_user: AuthUserPublic,
    scope: UserLocationScope,
    requested_location_id: str | None,
    category_filter: str | None,
    product_id_filter: str | None,
) -> tuple[dict[str, int], list[tuple[str, str, str]]]:
    """
    Read operational inventory & active zero-sales products safely without failing BI when PG is absent.
    Returns (on_hand_by_external_id, active_products[(ext_id, name, category_name)]).
    """
    if "inventory:view" not in current_user.permissions or not settings.database_url.strip():
        return {}, []

    try:
        dsn = normalize_postgres_dsn(settings.database_url)
        engine = get_engine(dsn)
        with Session(engine) as s:
            prod_rows = s.execute(
                text(
                    """
                    SELECT p.id, p.external_product_id, p.product_name, c.name
                    FROM products p
                    JOIN product_categories c ON c.id = p.category_id
                    WHERE p.source_namespace = :ns
                      AND p.status = 'ACTIVE'
                    ORDER BY p.external_product_id ASC
                    """
                ),
                {"ns": source_namespace},
            ).fetchall()
            if not prod_rows:
                return {}, []

            catalog_list: list[tuple[str, str, str]] = []
            id_to_ext: dict[int, str] = {}
            for pid, ext_id, pname, cname in prod_rows:
                ext_s = str(ext_id)
                cname_s = str(cname)
                if category_filter and cname_s != category_filter:
                    continue
                if product_id_filter and ext_s != product_id_filter:
                    continue
                id_to_ext[int(pid)] = ext_s
                catalog_list.append((ext_s, str(pname), cname_s))

            if not id_to_ext:
                return {}, []

            # Determine if stock must be scoped to specific inventory location names
            target_inv_locs: list[str] | None = None
            if requested_location_id:
                loc_obj = s.scalar(
                    select(OrgLocation).where(
                        OrgLocation.source_namespace == source_namespace,
                        OrgLocation.public_id == requested_location_id,
                    )
                )
                if loc_obj is not None and not loc_obj.is_system_unknown:
                    target_inv_locs = [loc_obj.legacy_inventory_location or loc_obj.location_name]
                else:
                    target_inv_locs = []
            elif scope.enforced and not scope.has_all_access:
                target_inv_locs = list(scope.allowed_inventory_location_names)

            stock_by_ext: dict[str, int] = {}
            if target_inv_locs is not None:
                if not target_inv_locs:
                    return {}, catalog_list
                loc_rows = s.execute(
                    select(
                        InventoryLocationStock.product_id,
                        InventoryLocationStock.quantity_on_hand,
                    ).where(
                        InventoryLocationStock.source_namespace == source_namespace,
                        InventoryLocationStock.product_id.in_(list(id_to_ext.keys())),
                        InventoryLocationStock.location.in_(target_inv_locs),
                    )
                ).all()
                for pid, qty in loc_rows:
                    ext_key = id_to_ext.get(int(pid))
                    if ext_key is not None:
                        stock_by_ext[ext_key] = stock_by_ext.get(ext_key, 0) + int(qty)
            else:
                inv_rows = s.execute(
                    select(
                        InventoryItem.product_id,
                        InventoryItem.on_hand_quantity,
                    ).where(
                        InventoryItem.source_namespace == source_namespace,
                        InventoryItem.product_id.in_(list(id_to_ext.keys())),
                    )
                ).all()
                for pid, qty in inv_rows:
                    ext_key = id_to_ext.get(int(pid))
                    if ext_key is not None:
                        stock_by_ext[ext_key] = int(qty)

            return stock_by_ext, catalog_list
    except Exception:
        return {}, []


def _build_store_drilldown(
    settings: Settings,
    *,
    source_namespace: str,
    scope: UserLocationScope,
    requested_location_id: str | None,
    lines: list[_LineFact],
    prev_lines: list[_LineFact] | None,
    total_revenue: int,
    total_delta_vnd: int | None,
    effective_period: DateRange | None,
) -> StoreDrilldownSummary:
    if not settings.database_url.strip():
        return StoreDrilldownSummary(
            status="NO_ORG_SCHEMA",
            coverage_pct=0.0,
            mapped_revenue_vnd=0,
            unmapped_revenue_vnd=total_revenue,
            reconciles_with_scope_total=True,
            note="Chưa kết nối cấu hình đơn vị để phân rã theo chi nhánh.",
            items=[],
        )

    try:
        dsn = normalize_postgres_dsn(settings.database_url)
        engine = get_engine(dsn)
        with Session(engine) as s:
            locations = list(
                s.scalars(
                    select(OrgLocation)
                    .where(OrgLocation.source_namespace == source_namespace)
                    .order_by(OrgLocation.location_name.asc())
                )
            )
            if not locations:
                return StoreDrilldownSummary(
                    status="NOT_APPLICABLE_UNMAPPED",
                    coverage_pct=0.0,
                    mapped_revenue_vnd=0,
                    unmapped_revenue_vnd=total_revenue,
                    reconciles_with_scope_total=True,
                    note="Chưa khai báo danh mục cửa hàng/chi nhánh cho phạm vi dữ liệu hiện tại.",
                    items=[],
                )

            mappings = list(
                s.scalars(
                    select(OrgChannelLocationMapping).where(
                        OrgChannelLocationMapping.source_namespace == source_namespace,
                        OrgChannelLocationMapping.mapping_status == "VERIFIED",
                    )
                )
            )
            loc_by_db_id = {loc.id: loc for loc in locations}
            loc_by_pub_id = {
                loc.public_id: loc for loc in locations if not loc.is_system_unknown
            }
            channel_to_loc: dict[str, OrgLocation] = {}
            for m in mappings:
                target_loc = loc_by_db_id.get(m.location_id)
                if target_loc is not None and not target_loc.is_system_unknown:
                    channel_to_loc[m.legacy_channel.strip()] = target_loc
    except SQLAlchemyError:
        return StoreDrilldownSummary(
            status="NO_ORG_SCHEMA",
            coverage_pct=0.0,
            mapped_revenue_vnd=0,
            unmapped_revenue_vnd=total_revenue,
            reconciles_with_scope_total=True,
            note="Không thể truy vấn ánh xạ chi nhánh tại thời điểm này.",
            items=[],
        )

    has_direct_locs = any(ln.location_id is not None for ln in lines)
    if not has_direct_locs and not channel_to_loc:
        return StoreDrilldownSummary(
            status="NOT_APPLICABLE_UNMAPPED",
            coverage_pct=0.0,
            mapped_revenue_vnd=0,
            unmapped_revenue_vnd=total_revenue,
            reconciles_with_scope_total=True,
            note=(
                "Tỷ lệ phủ chi nhánh hiện tại 0,0% do các kênh bán hàng chưa được gắn xác thực "
                "với cửa hàng vật lý; hệ thống không tự gán doanh thu kho thành doanh thu cửa hàng."
            ),
            items=[],
        )

    loc_buckets: dict[str, dict[str, object]] = {}
    unmapped_rev = 0
    unmapped_units = 0
    unmapped_orders: set[str] = set()

    for ln in lines:
        mapped_loc = (
            loc_by_pub_id.get(ln.location_id)
            if has_direct_locs and ln.location_id is not None
            else channel_to_loc.get(ln.channel)
        )
        if mapped_loc is None:
            unmapped_rev += ln.line_revenue
            unmapped_units += ln.quantity
            unmapped_orders.add(ln.order_id)
            continue
        if scope.enforced and not scope.has_all_access:
            if mapped_loc.public_id not in scope.allowed_location_public_ids:
                continue
        bucket = loc_buckets.get(mapped_loc.public_id)
        if bucket is None:
            bucket = {
                "name": mapped_loc.location_name,
                "code": mapped_loc.location_code,
                "rev": 0,
                "units": 0,
                "orders": set(),
                "sample_channel": ln.channel,
            }
            loc_buckets[mapped_loc.public_id] = bucket
        bucket["rev"] = int(bucket["rev"]) + ln.line_revenue  # type: ignore[arg-type]
        bucket["units"] = int(bucket["units"]) + ln.quantity  # type: ignore[arg-type]
        bucket["orders"].add(ln.order_id)  # type: ignore[union-attr]

    prev_loc_rev: dict[str, int] = defaultdict(int)
    prev_unmapped_rev = 0
    if prev_lines is not None:
        for ln in prev_lines:
            mapped_loc = (
                loc_by_pub_id.get(ln.location_id)
                if has_direct_locs and ln.location_id is not None
                else channel_to_loc.get(ln.channel)
            )
            if mapped_loc is None:
                prev_unmapped_rev += ln.line_revenue
            else:
                prev_loc_rev[mapped_loc.public_id] += ln.line_revenue

    mapped_rev_total = sum(int(v["rev"]) for v in loc_buckets.values())  # type: ignore[arg-type]
    coverage_pct = (
        round(mapped_rev_total * 100.0 / total_revenue, 2)
        if total_revenue > 0
        else 100.0
    )

    items: list[DimensionPerformanceItem] = []
    for pub_id, vals in sorted(
        loc_buckets.items(),
        key=lambda kv: (-int(kv[1]["rev"]), str(kv[1]["name"])),  # type: ignore[arg-type]
    ):
        rev_val = int(vals["rev"])  # type: ignore[arg-type]
        prev_val = prev_loc_rev.get(pub_id, 0) if prev_lines is not None else None
        delta_val = (rev_val - prev_val) if prev_val is not None else None
        pct_val, _ = (
            compute_pct_change(rev_val, prev_val)
            if prev_val is not None
            else (None, "UNAVAILABLE")
        )
        contrib_pct = (
            round(delta_val * 100.0 / abs(total_delta_vnd), 2)
            if delta_val is not None and total_delta_vnd not in (None, 0)
            else None
        )
        items.append(
            DimensionPerformanceItem(
                dimension_key=pub_id,
                display_name=str(vals["name"]),
                secondary_code=str(vals["code"]),
                revenue=rev_val,
                units_sold=int(vals["units"]),  # type: ignore[arg-type]
                orders_count=len(vals["orders"]),  # type: ignore[arg-type]
                share_pct=(
                    round(rev_val * 100.0 / total_revenue, 2)
                    if total_revenue > 0
                    else 0.0
                ),
                previous_revenue=prev_val,
                delta_revenue_vnd=delta_val,
                pct_change=pct_val,
                contribution_to_total_change_pct=contrib_pct,
                drilldown_sales_query=_build_drilldown_sales_query(
                    effective_period=effective_period,
                    channel=str(vals["sample_channel"]),
                ),
            )
        )

    if unmapped_rev > 0 and requested_location_id is None and (not scope.enforced or scope.has_all_access):
        delta_unm = (unmapped_rev - prev_unmapped_rev) if prev_lines is not None else None
        pct_unm, _ = (
            compute_pct_change(unmapped_rev, prev_unmapped_rev)
            if prev_lines is not None
            else (None, "UNAVAILABLE")
        )
        contrib_unm = (
            round(delta_unm * 100.0 / abs(total_delta_vnd), 2)
            if delta_unm is not None and total_delta_vnd not in (None, 0)
            else None
        )
        items.append(
            DimensionPerformanceItem(
                dimension_key="UNKNOWN",
                display_name=" Doanh thu chưa gắn chi nhánh".strip(),
                secondary_code="CHUA_GAN",
                revenue=unmapped_rev,
                units_sold=unmapped_units,
                orders_count=len(unmapped_orders),
                share_pct=(
                    round(unmapped_rev * 100.0 / total_revenue, 2)
                    if total_revenue > 0
                    else 0.0
                ),
                previous_revenue=prev_unmapped_rev if prev_lines is not None else None,
                delta_revenue_vnd=delta_unm,
                pct_change=pct_unm,
                contribution_to_total_change_pct=contrib_unm,
                drilldown_sales_query=_build_drilldown_sales_query(
                    effective_period=effective_period,
                ),
            )
        )

    reconciles = (mapped_rev_total + unmapped_rev) == total_revenue
    return StoreDrilldownSummary(
        status="APPLICABLE",
        coverage_pct=coverage_pct,
        mapped_revenue_vnd=mapped_rev_total,
        unmapped_revenue_vnd=unmapped_rev,
        reconciles_with_scope_total=reconciles,
        note=(
            f"Đã đối chiếu khớp tổng doanh thu kỳ phân tích (độ phủ ánh xạ chi nhánh {coverage_pct:.1f}%)."
        ),
        items=items,
    )


def query_deep_analytics(
    settings: Settings,
    *,
    current_user: AuthUserPublic,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
    product_id: str | None = None,
    channel: str | None = None,
    location_id: str | None = None,
    grain: MetricGrain = "day",
    compare_mode: MetricCompareMode = "none",
) -> DeepAnalyticsResponse:
    """Execute deep BI analytics: grains, incomplete-bucket guard, breakdowns, ABC/XYZ, PVM waterfall, seasonality."""
    _validate_date_range(start_date, end_date)
    norm_cat = _normalize_filter_text(category)
    norm_prod = _normalize_filter_text(product_id)
    norm_chan = _normalize_filter_text(channel)
    norm_loc = _normalize_filter_text(location_id)

    repository = resolve_analytics_repository(settings)
    source = _resolve_source(repository)
    use_direct_loc = repository_has_direct_location_ids(repository)

    profile = resolve_sales_source_profile(settings)
    allowed_location_ids: tuple[str, ...] | None = None
    if settings.database_url.strip():
        dsn = normalize_postgres_dsn(settings.database_url)
        engine = get_engine(dsn)
        with Session(engine) as s:
            scope = resolve_user_location_scope_from_session(
                s,
                current_user=current_user,
                source_namespace=profile.source_namespace,
            )
            if use_direct_loc:
                if norm_loc is not None:
                    assert_location_id_permitted(scope, norm_loc)
                if scope.enforced and not scope.has_all_access:
                    allowed_location_ids = scope.allowed_location_public_ids
                allowed_channels = None
            else:
                allowed_channels = resolve_sales_channels_for_scope(
                    scope,
                    session=s,
                    source_namespace=profile.source_namespace,
                    requested_channel=norm_chan,
                    requested_location_id=norm_loc,
                )
    else:
        scope = UserLocationScope(
            enforced=False,
            has_all_access=True,
            location_access_mode="ALL_LOCATIONS",
            allowed_location_ids=(),
            allowed_location_public_ids=(),
            allowed_location_names=(),
            allowed_inventory_location_names=(),
            allowed_sales_channels=None,
        )
        allowed_channels = None

    if not use_direct_loc and norm_loc and allowed_channels is not None and len(allowed_channels) == 0:
        raise AnalyticsValidationError(
            "Đơn vị đã chọn chưa có dữ liệu bán hàng gắn kết để phân tích."
        )

    if norm_chan is not None and not source.has_channel_column:
        raise AnalyticsValidationError(
            "Nguồn dữ liệu hiện tại chưa có thông tin kênh bán hàng để lọc."
        )

    visible_channels = list(source.available_channels)
    if not use_direct_loc and scope.enforced and not scope.has_all_access:
        allowed_set = set(scope.allowed_sales_channels or ())
        visible_channels = [ch for ch in visible_channels if ch in allowed_set]

    avail_range = source.available_date_range
    eff_period: DateRange | None = None
    if avail_range is not None:
        eff_start = start_date if start_date is not None else avail_range.start_date
        eff_end = end_date if end_date is not None else avail_range.end_date
        if eff_start <= eff_end:
            eff_period = DateRange(start_date=eff_start, end_date=eff_end)

    lines = _load_slice_lines(
        source,
        start_date=start_date,
        end_date=end_date,
        category=norm_cat,
        product_id=norm_prod,
        channel=norm_chan,
        allowed_channels=allowed_channels,
        location_id=norm_loc if use_direct_loc else None,
        allowed_location_ids=allowed_location_ids,
    )

    total_rev = sum(ln.line_revenue for ln in lines)
    returned = total_returns(
        source.returns_parquet,
        start_date=start_date,
        end_date=end_date,
        category=norm_cat,
        product_id=norm_prod,
        channel=norm_chan,
        allowed_channels=allowed_channels,
        location_id=norm_loc if use_direct_loc else None,
        allowed_location_ids=allowed_location_ids,
    )
    distinct_orders = len({ln.order_id for ln in lines})
    total_units = sum(ln.quantity for ln in lines)
    total_records = len(lines)
    aov_val, _ = compute_average_order_value_nullable(total_rev, distinct_orders)

    # Resolve comparison period lines when compare_mode != "none"
    comp_period: DateRange | None = None
    comp_coverage_ratio = 0.0
    comp_lines: list[_LineFact] | None = None
    prev_total_rev: int | None = None
    total_delta_vnd: int | None = None
    total_pct_change: float | None = None
    variance_status: str = "NOT_REQUESTED"

    if compare_mode != "none":
        if eff_period is None or avail_range is None:
            variance_status = "INSUFFICIENT_HISTORY"
        else:
            comp_period = _resolve_comparison_window(eff_period, compare_mode)
            comp_expected_days = (comp_period.end_date - comp_period.start_date).days + 1
            in_avail_days = _overlap_days(comp_period, avail_range)
            comp_coverage_ratio = (
                round(in_avail_days / comp_expected_days, 4)
                if comp_expected_days > 0
                else 0.0
            )
            if in_avail_days == 0:
                variance_status = "INSUFFICIENT_HISTORY"
            else:
                comp_lines = _load_slice_lines(
                    source,
                    start_date=comp_period.start_date,
                    end_date=comp_period.end_date,
                    category=norm_cat,
                    product_id=norm_prod,
                    channel=norm_chan,
                    allowed_channels=allowed_channels,
                    location_id=norm_loc if use_direct_loc else None,
                    allowed_location_ids=allowed_location_ids,
                )
                prev_total_rev = sum(ln.line_revenue for ln in comp_lines)
                total_delta_vnd = total_rev - prev_total_rev
                total_pct_change, _ = compute_pct_change(total_rev, prev_total_rev)
                variance_status = (
                    "COMPUTED"
                    if in_avail_days == comp_expected_days
                    else "PARTIAL_COMPARISON_WARNING"
                )

    # 1. Grain Series with Incomplete-Bucket Comparison Guard
    grain_series: list[GrainBucketPoint] = []
    if eff_period is not None and lines:
        bucket_map: dict[date, dict[str, object]] = defaultdict(
            lambda: {"rev": 0, "units": 0, "orders": set(), "days": set()}
        )
        for ln in lines:
            b_start = _python_bucket_start(ln.order_date, grain)
            b = bucket_map[b_start]
            b["rev"] = int(b["rev"]) + ln.line_revenue  # type: ignore[arg-type]
            b["units"] = int(b["units"]) + ln.quantity  # type: ignore[arg-type]
            b["orders"].add(ln.order_id)  # type: ignore[union-attr]
            b["days"].add(ln.order_date)  # type: ignore[union-attr]

        # Preload full-range lines for bucket-level comparison when needed so we don't run N DuckDB queries
        all_scope_lines_by_day: dict[date, list[_LineFact]] = defaultdict(list)
        if compare_mode != "none" and avail_range is not None:
            earliest_b = min(bucket_map.keys())
            preload_start = (
                _same_bucket_last_year(earliest_b, earliest_b, grain).start_date
                if compare_mode == "same_period_last_year"
                else (
                    comp_period.start_date
                    if grain == "day" and comp_period is not None
                    else _preceding_grain_bucket(earliest_b, grain).start_date
                )
            )
            preload_lines = _load_slice_lines(
                source,
                start_date=max(avail_range.start_date, preload_start),
                end_date=eff_period.end_date,
                category=norm_cat,
                product_id=norm_prod,
                channel=norm_chan,
                allowed_channels=allowed_channels,
                location_id=norm_loc if use_direct_loc else None,
                allowed_location_ids=allowed_location_ids,
            )
            for pln in preload_lines:
                all_scope_lines_by_day[pln.order_date].append(pln)

        for b_start in sorted(bucket_map.keys()):
            b_vals = bucket_map[b_start]
            b_end, b_label = _bucket_end_and_label(b_start, grain)
            exp_days = (b_end - b_start).days + 1
            b_range = DateRange(start_date=b_start, end_date=b_end)
            # In-scope calendar days covered by BOTH effective filter period and dataset availability
            clip_against = (
                DateRange(
                    start_date=max(eff_period.start_date, avail_range.start_date),
                    end_date=min(eff_period.end_date, avail_range.end_date),
                )
                if avail_range is not None
                else eff_period
            )
            in_scope_days = (
                _overlap_days(b_range, clip_against)
                if clip_against.start_date <= clip_against.end_date
                else 0
            )
            completeness = (
                "COMPLETE_BUCKET" if in_scope_days >= exp_days else "PARTIAL_BUCKET"
            )
            b_rev = int(b_vals["rev"])  # type: ignore[arg-type]
            b_orders = len(b_vals["orders"])  # type: ignore[arg-type]
            b_units = int(b_vals["units"])  # type: ignore[arg-type]
            b_obs_days = len(b_vals["days"])  # type: ignore[arg-type]
            b_aov, _ = compute_average_order_value_nullable(b_rev, b_orders)

            c_rev: int | None = None
            c_orders: int | None = None
            c_units: int | None = None
            c_delta: int | None = None
            c_pct: float | None = None
            b_comp_status: BucketComparisonStatus = "NOT_REQUESTED"

            if compare_mode != "none" and avail_range is not None:
                if completeness == "PARTIAL_BUCKET":
                    # Never compare an incomplete period as if it were a full period!
                    b_comp_status = "INCOMPLETE_CURRENT_BUCKET"
                else:
                    if compare_mode == "same_period_last_year":
                        cb_range = _same_bucket_last_year(b_start, b_end, grain)
                    elif grain == "day" and comp_period is not None:
                        offset = (b_start - eff_period.start_date).days
                        cd = comp_period.start_date + timedelta(days=offset)
                        cb_range = DateRange(start_date=cd, end_date=cd)
                    else:
                        cb_range = _preceding_grain_bucket(b_start, grain)

                    cb_exp_days = (cb_range.end_date - cb_range.start_date).days + 1
                    cb_in_avail = _overlap_days(cb_range, avail_range)
                    if cb_in_avail == 0:
                        b_comp_status = "NO_COMPARISON_DATA"
                    elif cb_in_avail < cb_exp_days:
                        b_comp_status = "PARTIAL_COMPARISON_BUCKET"
                    else:
                        cb_lines: list[_LineFact] = []
                        cur_d = cb_range.start_date
                        while cur_d <= cb_range.end_date:
                            cb_lines.extend(all_scope_lines_by_day.get(cur_d, ()))
                            cur_d += timedelta(days=1)
                        c_rev = sum(x.line_revenue for x in cb_lines)
                        c_orders = len({x.order_id for x in cb_lines})
                        c_units = sum(x.quantity for x in cb_lines)
                        c_delta = b_rev - c_rev
                        if c_rev == 0:
                            b_comp_status = "ZERO_DENOMINATOR"
                            c_pct = None
                        else:
                            b_comp_status = "COMPARABLE"
                            c_pct, _ = compute_pct_change(b_rev, c_rev)

            grain_series.append(
                GrainBucketPoint(
                    bucket_start=b_start,
                    bucket_end=b_end,
                    label=b_label,
                    expected_calendar_days=exp_days,
                    in_scope_days=in_scope_days,
                    observed_sales_days=b_obs_days,
                    completeness_status=completeness,
                    revenue=b_rev,
                    orders_count=b_orders,
                    units_sold=b_units,
                    average_order_value=b_aov,
                    comparison_revenue=c_rev,
                    comparison_orders_count=c_orders,
                    comparison_units_sold=c_units,
                    comparison_delta_vnd=c_delta,
                    comparison_pct_change=c_pct,
                    bucket_comparison_status=b_comp_status,
                )
            )

    # 2. Category Breakdown & Channel Breakdown (non-duplicated orders per slice)
    cat_agg: dict[str, dict[str, object]] = defaultdict(
        lambda: {"rev": 0, "units": 0, "orders": set()}
    )
    chan_agg: dict[str, dict[str, object]] = defaultdict(
        lambda: {"rev": 0, "units": 0, "orders": set()}
    )
    for ln in lines:
        ca = cat_agg[ln.category]
        ca["rev"] = int(ca["rev"]) + ln.line_revenue  # type: ignore[arg-type]
        ca["units"] = int(ca["units"]) + ln.quantity  # type: ignore[arg-type]
        ca["orders"].add(ln.order_id)  # type: ignore[union-attr]

        cha = chan_agg[ln.channel]
        cha["rev"] = int(cha["rev"]) + ln.line_revenue  # type: ignore[arg-type]
        cha["units"] = int(cha["units"]) + ln.quantity  # type: ignore[arg-type]
        cha["orders"].add(ln.order_id)  # type: ignore[union-attr]

    prev_cat_rev: dict[str, int] = defaultdict(int)
    prev_chan_rev: dict[str, int] = defaultdict(int)
    if comp_lines is not None:
        for ln in comp_lines:
            prev_cat_rev[ln.category] += ln.line_revenue
            prev_chan_rev[ln.channel] += ln.line_revenue

    all_cats_union = set(cat_agg.keys()) | (set(prev_cat_rev.keys()) if comp_lines is not None else set())
    category_breakdown: list[DimensionPerformanceItem] = []
    for cname in sorted(
        all_cats_union,
        key=lambda c: (-int(cat_agg[c]["rev"]) if c in cat_agg else 0, c),  # type: ignore[arg-type]
    ):
        rev_c = int(cat_agg[cname]["rev"]) if cname in cat_agg else 0  # type: ignore[arg-type]
        units_c = int(cat_agg[cname]["units"]) if cname in cat_agg else 0  # type: ignore[arg-type]
        orders_c = len(cat_agg[cname]["orders"]) if cname in cat_agg else 0  # type: ignore[arg-type]
        prev_c = prev_cat_rev.get(cname, 0) if comp_lines is not None else None
        delta_c = (rev_c - prev_c) if prev_c is not None else None
        pct_c, _ = (
            compute_pct_change(rev_c, prev_c)
            if prev_c is not None
            else (None, "UNAVAILABLE")
        )
        contrib_c = (
            round(delta_c * 100.0 / abs(total_delta_vnd), 2)
            if delta_c is not None and total_delta_vnd not in (None, 0)
            else None
        )
        category_breakdown.append(
            DimensionPerformanceItem(
                dimension_key=cname,
                display_name=cname,
                revenue=rev_c,
                units_sold=units_c,
                orders_count=orders_c,
                share_pct=round(rev_c * 100.0 / total_rev, 2) if total_rev > 0 else 0.0,
                previous_revenue=prev_c,
                delta_revenue_vnd=delta_c,
                pct_change=pct_c,
                contribution_to_total_change_pct=contrib_c,
                drilldown_sales_query=_build_drilldown_sales_query(
                    effective_period=eff_period,
                    q=cname,
                ),
            )
        )

    all_chans_union = set(chan_agg.keys()) | (set(prev_chan_rev.keys()) if comp_lines is not None else set())
    channel_breakdown: list[DimensionPerformanceItem] = []
    for ch_name in sorted(
        all_chans_union,
        key=lambda c: (-int(chan_agg[c]["rev"]) if c in chan_agg else 0, c),  # type: ignore[arg-type]
    ):
        rev_ch = int(chan_agg[ch_name]["rev"]) if ch_name in chan_agg else 0  # type: ignore[arg-type]
        units_ch = int(chan_agg[ch_name]["units"]) if ch_name in chan_agg else 0  # type: ignore[arg-type]
        orders_ch = len(chan_agg[ch_name]["orders"]) if ch_name in chan_agg else 0  # type: ignore[arg-type]
        prev_ch = prev_chan_rev.get(ch_name, 0) if comp_lines is not None else None
        delta_ch = (rev_ch - prev_ch) if prev_ch is not None else None
        pct_ch, _ = (
            compute_pct_change(rev_ch, prev_ch)
            if prev_ch is not None
            else (None, "UNAVAILABLE")
        )
        contrib_ch = (
            round(delta_ch * 100.0 / abs(total_delta_vnd), 2)
            if delta_ch is not None and total_delta_vnd not in (None, 0)
            else None
        )
        channel_breakdown.append(
            DimensionPerformanceItem(
                dimension_key=ch_name,
                display_name=ch_name,
                revenue=rev_ch,
                units_sold=units_ch,
                orders_count=orders_ch,
                share_pct=round(rev_ch * 100.0 / total_rev, 2) if total_rev > 0 else 0.0,
                previous_revenue=prev_ch,
                delta_revenue_vnd=delta_ch,
                pct_change=pct_ch,
                contribution_to_total_change_pct=contrib_ch,
                drilldown_sales_query=_build_drilldown_sales_query(
                    effective_period=eff_period,
                    channel=ch_name,
                ),
            )
        )

    # 3. Store Drilldown
    store_drilldown = _build_store_drilldown(
        settings,
        source_namespace=profile.source_namespace,
        scope=scope,
        requested_location_id=norm_loc,
        lines=lines,
        prev_lines=comp_lines,
        total_revenue=total_rev,
        total_delta_vnd=total_delta_vnd,
        effective_period=eff_period,
    )

    # 4. Pareto ABC / XYZ & Assortment Analysis (abc-xyz-v1.0)
    thresholds = AbcXyzThresholds()
    stock_by_ext, catalog_active_prods = _load_inventory_and_zero_sales_catalog(
        settings,
        source_namespace=profile.source_namespace,
        current_user=current_user,
        scope=scope,
        requested_location_id=norm_loc,
        category_filter=norm_cat,
        product_id_filter=norm_prod,
    )

    prod_agg: dict[str, dict[str, object]] = {}
    for ln in lines:
        pa = prod_agg.get(ln.product_id)
        if pa is None:
            pa = {
                "id": ln.product_id,
                "name": ln.product_name,
                "cat": ln.category,
                "rev": 0,
                "units": 0,
                "orders": set(),
                "daily_units": defaultdict(int),
            }
            prod_agg[ln.product_id] = pa
        pa["rev"] = int(pa["rev"]) + ln.line_revenue  # type: ignore[arg-type]
        pa["units"] = int(pa["units"]) + ln.quantity  # type: ignore[arg-type]
        pa["orders"].add(ln.order_id)  # type: ignore[union-attr]
        pa["daily_units"][ln.order_date] += ln.quantity  # type: ignore[index]

    # Include zero-sales active catalog items when viewing un-channel-filtered or full assortment
    if norm_chan is None and allowed_channels is None:
        for ext_id, p_name, c_name in catalog_active_prods:
            if ext_id not in prod_agg:
                prod_agg[ext_id] = {
                    "id": ext_id,
                    "name": p_name,
                    "cat": c_name,
                    "rev": 0,
                    "units": 0,
                    "orders": set(),
                    "daily_units": defaultdict(int),
                }

    prev_prod_agg: dict[str, tuple[int, int, str, str]] = {}
    if comp_lines is not None:
        tmp_prev: dict[str, list[object]] = {}
        for ln in comp_lines:
            entry = tmp_prev.get(ln.product_id)
            if entry is None:
                tmp_prev[ln.product_id] = [0, 0, ln.product_name, ln.category]
            else:
                entry[0] = int(entry[0]) + ln.quantity  # type: ignore[arg-type]
                entry[1] = int(entry[1]) + ln.line_revenue  # type: ignore[arg-type]
            if entry is None:
                tmp_prev[ln.product_id][0] = ln.quantity
                tmp_prev[ln.product_id][1] = ln.line_revenue
        for pid, vals_list in tmp_prev.items():
            prev_prod_agg[pid] = (
                int(vals_list[0]),  # type: ignore[arg-type]
                int(vals_list[1]),  # type: ignore[arg-type]
                str(vals_list[2]),
                str(vals_list[3]),
            )

    calendar_days_window = 0
    if eff_period is not None and avail_range is not None:
        clipped_start = max(eff_period.start_date, avail_range.start_date)
        clipped_end = min(eff_period.end_date, avail_range.end_date)
        if clipped_start <= clipped_end:
            calendar_days_window = (clipped_end - clipped_start).days + 1
    elif eff_period is not None:
        calendar_days_window = (eff_period.end_date - eff_period.start_date).days + 1

    sorted_prods = sorted(
        prod_agg.values(),
        key=lambda p: (-int(p["rev"]), -int(p["units"]), str(p["id"])),  # type: ignore[arg-type]
    )

    running_rev = 0
    class_counts = {"A": 0, "B": 0, "C": 0}
    class_revs = {"A": 0, "B": 0, "C": 0}
    slow_review_count = 0
    pareto_items_all: list[ProductAbcXyzItem] = []

    for idx, p in enumerate(sorted_prods, start=1):
        pid_s = str(p["id"])
        rev_p = int(p["rev"])  # type: ignore[arg-type]
        units_p = int(p["units"])  # type: ignore[arg-type]
        orders_p = len(p["orders"])  # type: ignore[arg-type]
        daily_u_map: dict[date, int] = p["daily_units"]  # type: ignore[assignment]
        active_days = len(daily_u_map)

        prev_running_pct = (running_rev * 100.0 / total_rev) if total_rev > 0 else 100.0
        running_rev += rev_p
        cum_pct = min(100.0, round(running_rev * 100.0 / total_rev, 2)) if total_rev > 0 else 0.0
        share_p = round(rev_p * 100.0 / total_rev, 2) if total_rev > 0 else 0.0

        if rev_p <= 0 or total_rev <= 0:
            abc_cls: AbcClass = "C"
        elif prev_running_pct < thresholds.abc_a_cumulative_pct:
            abc_cls = "A"
        elif prev_running_pct < thresholds.abc_b_cumulative_pct:
            abc_cls = "B"
        else:
            abc_cls = "C"

        class_counts[abc_cls] += 1
        class_revs[abc_cls] += rev_p

        cv_val: float | None = None
        if calendar_days_window < thresholds.xyz_min_calendar_days:
            xyz_cls: XyzClass = "INSUFFICIENT_WINDOW"
        elif units_p <= 0:
            xyz_cls = "Z"
        else:
            mean_u = units_p / float(calendar_days_window)
            zero_days = max(0, calendar_days_window - active_days)
            sq_diff = sum((u - mean_u) ** 2 for u in daily_u_map.values()) + zero_days * (mean_u**2)
            std_u = math.sqrt(sq_diff / float(calendar_days_window))
            cv_val = round(std_u / mean_u, 2) if mean_u > 0 else None
            active_ratio = active_days / float(calendar_days_window)
            if cv_val is not None and cv_val <= thresholds.xyz_x_max_cv and active_ratio >= thresholds.xyz_x_min_active_day_ratio:
                xyz_cls = "X"
            elif cv_val is not None and cv_val <= thresholds.xyz_y_max_cv:
                xyz_cls = "Y"
            else:
                xyz_cls = "Z"

        combined_cls = f"{abc_cls}{xyz_cls if xyz_cls != 'INSUFFICIENT_WINDOW' else '-'}"
        realized_price = int(round(rev_p / units_p)) if units_p > 0 else 0
        velocity = round(units_p / float(max(1, calendar_days_window)), 2)
        on_hand = stock_by_ext.get(pid_s)

        if units_p == 0:
            signal: AssortmentSignal = "ZERO_SALES_IN_SCOPE"
            signal_label = "Chưa phát sinh đơn bán trong kỳ"
            slow_review_count += 1
        elif abc_cls == "A" and xyz_cls in ("X", "Y", "INSUFFICIENT_WINDOW"):
            signal = "CORE_DRIVER"
            signal_label = "Chủ lực doanh thu"
        elif abc_cls == "C" and (xyz_cls == "Z" or velocity < 0.35):
            signal = "SLOW_MOVING_REVIEW"
            signal_label = " Luân chuyển chậm — cần rà soát danh mục".strip()
            slow_review_count += 1
        elif xyz_cls == "Z":
            signal = "INTERMITTENT_DEMAND"
            signal_label = "Cầu ngắt quãng / biến động mạnh"
        else:
            signal = "STEADY_CONTRIBUTOR"
            signal_label = "Đóng góp ổn định"

        prev_p_rev = prev_prod_agg[pid_s][1] if comp_lines is not None and pid_s in prev_prod_agg else (0 if comp_lines is not None else None)
        delta_p_rev = (rev_p - prev_p_rev) if prev_p_rev is not None else None

        pareto_items_all.append(
            ProductAbcXyzItem(
                rank=idx,
                product_id=pid_s,
                product_name=str(p["name"]),
                category=str(p["cat"]),
                revenue=rev_p,
                units_sold=units_p,
                orders_count=orders_p,
                realized_avg_price_vnd=realized_price,
                share_pct=share_p,
                cumulative_share_pct=cum_pct,
                abc_class=abc_cls,
                xyz_class=xyz_cls,
                combined_class=combined_cls,
                cv_daily_units=cv_val,
                active_sales_days=active_days,
                calendar_days_in_window=calendar_days_window,
                daily_velocity_units=velocity,
                current_on_hand_units=on_hand,
                assortment_signal=signal,
                signal_label_vi=signal_label,
                previous_revenue=prev_p_rev,
                delta_revenue_vnd=delta_p_rev,
                drilldown_sales_query=_build_drilldown_sales_query(
                    effective_period=eff_period,
                    q=pid_s,
                ),
            )
        )

    pareto_summary = ParetoSummary(
        thresholds=thresholds,
        total_products_in_scope=len(pareto_items_all),
        class_a_count=class_counts["A"],
        class_a_revenue_vnd=class_revs["A"],
        class_a_revenue_share_pct=(
            round(class_revs["A"] * 100.0 / total_rev, 2) if total_rev > 0 else 0.0
        ),
        class_b_count=class_counts["B"],
        class_b_revenue_vnd=class_revs["B"],
        class_b_revenue_share_pct=(
            round(class_revs["B"] * 100.0 / total_rev, 2) if total_rev > 0 else 0.0
        ),
        class_c_count=class_counts["C"],
        class_c_revenue_vnd=class_revs["C"],
        class_c_revenue_share_pct=(
            round(class_revs["C"] * 100.0 / total_rev, 2) if total_rev > 0 else 0.0
        ),
        slow_moving_review_count=slow_review_count,
        items=pareto_items_all[:MAX_PARETO_ITEMS],
    )

    # 5. Exact Price-Volume-Assortment Waterfall & Category Bridge
    pvm_waterfall: list[WaterfallStepItem] = []
    cat_bridge: list[WaterfallStepItem] = []
    top_pos_drivers: list[DimensionPerformanceItem] = []
    top_neg_drivers: list[DimensionPerformanceItem] = []
    vol_eff: int | None = None
    price_eff: int | None = None
    new_eff: int | None = None
    drop_eff: int | None = None
    pvm_reconciles = True

    if comp_lines is not None and prev_total_rev is not None and total_delta_vnd is not None:
        curr_prod_map: dict[str, tuple[int, int, str]] = {}
        for ln in lines:
            prev_t = curr_prod_map.get(ln.product_id)
            if prev_t is None:
                curr_prod_map[ln.product_id] = (ln.quantity, ln.line_revenue, ln.product_name)
            else:
                curr_prod_map[ln.product_id] = (
                    prev_t[0] + ln.quantity,
                    prev_t[1] + ln.line_revenue,
                    prev_t[2],
                )

        all_pids = sorted(set(prev_prod_agg.keys()) | set(curr_prod_map.keys()))
        new_sum = 0
        drop_sum = 0
        cont_delta_sum = 0
        vol_dec_sum = Decimal("0")
        prod_driver_items: list[DimensionPerformanceItem] = []

        for pid in all_pids:
            q0, r0, name0, _ = prev_prod_agg.get(pid, (0, 0, pid, ""))
            q1, r1, name1 = curr_prod_map.get(pid, (0, 0, name0))
            d_rev = r1 - r0
            if q0 == 0 and q1 > 0:
                new_sum += r1
            elif q0 > 0 and q1 == 0:
                drop_sum -= r0
            elif q0 > 0 and q1 > 0:
                cont_delta_sum += d_rev
                p0 = Decimal(r0) / Decimal(q0)
                p1 = Decimal(r1) / Decimal(q1)
                vol_dec_sum += Decimal(q1 - q0) * (p0 + p1) / Decimal(2)

            if d_rev != 0:
                pct_p, _ = compute_pct_change(r1, r0)
                prod_driver_items.append(
                    DimensionPerformanceItem(
                        dimension_key=pid,
                        display_name=name1 or name0,
                        secondary_code=pid,
                        revenue=r1,
                        units_sold=q1,
                        orders_count=0,
                        share_pct=round(r1 * 100.0 / total_rev, 2) if total_rev > 0 else 0.0,
                        previous_revenue=r0,
                        delta_revenue_vnd=d_rev,
                        pct_change=pct_p,
                        contribution_to_total_change_pct=(
                            round(d_rev * 100.0 / abs(total_delta_vnd), 2)
                            if total_delta_vnd != 0
                            else None
                        ),
                        drilldown_sales_query=_build_drilldown_sales_query(
                            effective_period=eff_period,
                            q=pid,
                        ),
                    )
                )

        vol_eff = int(vol_dec_sum.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        price_eff = cont_delta_sum - vol_eff
        new_eff = new_sum
        drop_eff = drop_sum
        pvm_reconciles = (
            prev_total_rev + vol_eff + price_eff + new_eff + drop_eff
        ) == total_rev

        def _step_kind(val: int) -> str:
            if val > 0:
                return "POSITIVE_DRIVER"
            if val < 0:
                return "NEGATIVE_DRIVER"
            return "NEUTRAL_DRIVER"

        def _share_chg(val: int) -> float | None:
            if total_delta_vnd in (None, 0):
                return None
            return round(val * 100.0 / abs(total_delta_vnd), 2)

        run_pvm = prev_total_rev
        pvm_waterfall.append(
            WaterfallStepItem(
                step_id="start_period",
                label="Doanh thu kỳ đối chiếu",
                step_type="START_TOTAL",
                amount_vnd=prev_total_rev,
                running_total_vnd=run_pvm,
            )
        )
        for sid, slabel, sval in (
            ("volume_effect", "Đóng góp từ thay đổi sản lượng", vol_eff),
            ("price_effect", "Đóng góp từ thay đổi đơn giá thực tế", price_eff),
            ("new_items", "Mặt hàng mới phát sinh trong kỳ", new_eff),
            ("dropped_items", "Mặt hàng ngừng phát sinh so kỳ trước", drop_eff),
        ):
            run_pvm += sval
            pvm_waterfall.append(
                WaterfallStepItem(
                    step_id=sid,
                    label=slabel,
                    step_type=_step_kind(sval),  # type: ignore[arg-type]
                    amount_vnd=sval,
                    running_total_vnd=run_pvm,
                    share_of_change_pct=_share_chg(sval),
                )
            )
        pvm_waterfall.append(
            WaterfallStepItem(
                step_id="end_period",
                label="Doanh thu kỳ hiện tại",
                step_type="END_TOTAL",
                amount_vnd=total_rev,
                running_total_vnd=total_rev,
            )
        )

        # Category Bridge Waterfall (exact sum)
        run_cat = prev_total_rev
        cat_bridge.append(
            WaterfallStepItem(
                step_id="cat_start",
                label="Doanh thu kỳ đối chiếu",
                step_type="START_TOTAL",
                amount_vnd=prev_total_rev,
                running_total_vnd=run_cat,
            )
        )
        sorted_cat_deltas = sorted(
            category_breakdown,
            key=lambda item: -abs(item.delta_revenue_vnd or 0),
        )
        top_cats = sorted_cat_deltas[:6]
        rem_cats = sorted_cat_deltas[6:]
        for idx_c, c_item in enumerate(top_cats):
            d_val = c_item.delta_revenue_vnd or 0
            run_cat += d_val
            cat_bridge.append(
                WaterfallStepItem(
                    step_id=f"cat_{idx_c}",
                    label=c_item.display_name,
                    step_type=_step_kind(d_val),  # type: ignore[arg-type]
                    amount_vnd=d_val,
                    running_total_vnd=run_cat,
                    share_of_change_pct=_share_chg(d_val),
                )
            )
        if rem_cats:
            other_delta = sum((x.delta_revenue_vnd or 0) for x in rem_cats)
            run_cat += other_delta
            cat_bridge.append(
                WaterfallStepItem(
                    step_id="cat_others",
                    label=f"Nhóm hàng khác ({len(rem_cats)} nhóm)",
                    step_type=_step_kind(other_delta),  # type: ignore[arg-type]
                    amount_vnd=other_delta,
                    running_total_vnd=run_cat,
                    share_of_change_pct=_share_chg(other_delta),
                )
            )
        cat_bridge.append(
            WaterfallStepItem(
                step_id="cat_end",
                label="Doanh thu kỳ hiện tại",
                step_type="END_TOTAL",
                amount_vnd=total_rev,
                running_total_vnd=total_rev,
            )
        )

        top_pos_drivers = sorted(
            [d for d in prod_driver_items if (d.delta_revenue_vnd or 0) > 0],
            key=lambda d: -(d.delta_revenue_vnd or 0),
        )[:5]
        top_neg_drivers = sorted(
            [d for d in prod_driver_items if (d.delta_revenue_vnd or 0) < 0],
            key=lambda d: (d.delta_revenue_vnd or 0),
        )[:5]

    variance_summary = VarianceDecompositionSummary(
        status=variance_status,  # type: ignore[arg-type]
        compare_mode=compare_mode,
        current_period=eff_period,
        comparison_period=comp_period,
        comparison_coverage_ratio=comp_coverage_ratio,
        previous_revenue_vnd=prev_total_rev,
        current_revenue_vnd=total_rev,
        total_delta_vnd=total_delta_vnd,
        total_pct_change=total_pct_change,
        volume_effect_vnd=vol_eff,
        price_effect_vnd=price_eff,
        new_items_effect_vnd=new_eff,
        dropped_items_effect_vnd=drop_eff,
        reconciles_exact=pvm_reconciles,
        price_volume_waterfall=pvm_waterfall,
        category_bridge=cat_bridge,
        top_positive_drivers=top_pos_drivers,
        top_negative_drivers=top_neg_drivers,
    )

    # 6. Seasonality, Additive Decomposition & Evidence-Based Benchmarks
    if calendar_days_window < 14 or eff_period is None or not lines:
        seasonality_summary = SeasonalityAndBenchmarkSummary(
            status="INSUFFICIENT_HISTORY",
            calendar_days_analyzed=calendar_days_window,
            weekday_profile=[],
            decomposition_series=[],
            benchmarks=None,
        )
    else:
        c_start = (
            max(eff_period.start_date, avail_range.start_date)
            if avail_range is not None
            else eff_period.start_date
        )
        c_end = (
            min(eff_period.end_date, avail_range.end_date)
            if avail_range is not None
            else eff_period.end_date
        )
        daily_rev_map: dict[date, int] = defaultdict(int)
        daily_units_map: dict[date, int] = defaultdict(int)
        daily_orders_map: dict[date, set[str]] = defaultdict(set)
        for ln in lines:
            daily_rev_map[ln.order_date] += ln.line_revenue
            daily_units_map[ln.order_date] += ln.quantity
            daily_orders_map[ln.order_date].add(ln.order_id)

        spine_days: list[date] = []
        cur = c_start
        while cur <= c_end:
            spine_days.append(cur)
            cur += timedelta(days=1)

        daily_revs_spine = [daily_rev_map.get(d, 0) for d in spine_days]
        overall_daily_mean = (
            sum(daily_revs_spine) / float(len(spine_days)) if spine_days else 0.0
        )

        dow_revs: dict[int, list[int]] = defaultdict(list)
        dow_orders: dict[int, list[int]] = defaultdict(list)
        dow_units: dict[int, list[int]] = defaultdict(list)
        for d in spine_days:
            wd = d.weekday()
            dow_revs[wd].append(daily_rev_map.get(d, 0))
            dow_orders[wd].append(len(daily_orders_map.get(d, set())))
            dow_units[wd].append(daily_units_map.get(d, 0))

        weekday_profile: list[WeekdaySeasonalityPoint] = []
        dow_raw_means: dict[int, float] = {}
        for wd in range(7):
            r_list = dow_revs.get(wd, [])
            o_list = dow_orders.get(wd, [])
            u_list = dow_units.get(wd, [])
            cnt_wd = len(r_list)
            avg_r = sum(r_list) / float(cnt_wd) if cnt_wd > 0 else 0.0
            dow_raw_means[wd] = avg_r
            s_idx = round(avg_r / overall_daily_mean, 2) if overall_daily_mean > 0 else 0.0
            weekday_profile.append(
                WeekdaySeasonalityPoint(
                    weekday_index=wd,
                    weekday_label=WEEKDAY_LABELS_VI[wd],
                    observed_days=cnt_wd,
                    avg_revenue_vnd=int(round(avg_r)),
                    avg_orders=round(sum(o_list) / float(cnt_wd), 2) if cnt_wd > 0 else 0.0,
                    avg_units=round(sum(u_list) / float(cnt_wd), 2) if cnt_wd > 0 else 0.0,
                    seasonal_index=s_idx,
                )
            )

        peak_wd = max(weekday_profile, key=lambda x: x.avg_revenue_vnd).weekday_label
        low_wd = min(weekday_profile, key=lambda x: x.avg_revenue_vnd).weekday_label

        # Centered 7-day trend + centered weekday seasonal offset + exact residual
        mean_of_dow_means = sum(dow_raw_means.values()) / 7.0
        seasonal_offsets = {
            wd: int(round(dow_raw_means[wd] - mean_of_dow_means)) for wd in range(7)
        }
        decomp_all: list[DailyDecompositionPoint] = []
        n_days = len(spine_days)
        for idx_d, d in enumerate(spine_days):
            lo_idx = max(0, idx_d - 3)
            hi_idx = min(n_days, idx_d + 4)
            window_vals = daily_revs_spine[lo_idx:hi_idx]
            trend_val = int(round(sum(window_vals) / float(len(window_vals))))
            seas_val = seasonal_offsets[d.weekday()]
            act_val = daily_revs_spine[idx_d]
            res_val = act_val - trend_val - seas_val
            decomp_all.append(
                DailyDecompositionPoint(
                    date=d,
                    actual_revenue_vnd=act_val,
                    trend_7d_vnd=trend_val,
                    seasonal_dow_vnd=seas_val,
                    residual_vnd=res_val,
                )
            )

        sorted_daily_revs = sorted(daily_revs_spine)
        sorted_prod_revs = sorted(item.revenue for item in pareto_items_all if item.revenue > 0)
        mapped_store_revs = [
            it.revenue
            for it in store_drilldown.items
            if it.dimension_key != "UNKNOWN"
        ]
        branch_mean = (
            int(round(sum(mapped_store_revs) / float(len(mapped_store_revs))))
            if mapped_store_revs
            else None
        )

        benchmarks = AnalyticsBenchmarkSummary(
            daily_mean_revenue_vnd=int(round(overall_daily_mean)),
            daily_median_revenue_vnd=_quantile_sorted_int(sorted_daily_revs, 0.50),
            daily_p75_revenue_vnd=_quantile_sorted_int(sorted_daily_revs, 0.75),
            product_median_revenue_vnd=_quantile_sorted_int(sorted_prod_revs, 0.50),
            product_top_quartile_revenue_vnd=_quantile_sorted_int(sorted_prod_revs, 0.75),
            branch_mean_revenue_vnd=branch_mean,
            benchmark_basis_note=(
                "Chuẩn đối chiếu nội bộ được tính trực tiếp từ phân phối lịch sử của chính tập dữ liệu đang lọc "
                "(trung bình, trung vị và ngưỡng 25% dẫn đầu); không sử dụng chỉ số trung bình ngành giả định."
            ),
        )
        seasonality_summary = SeasonalityAndBenchmarkSummary(
            status="COMPUTED",
            calendar_days_analyzed=len(spine_days),
            peak_weekday_label=peak_wd,
            low_weekday_label=low_wd,
            weekday_profile=weekday_profile,
            decomposition_series=decomp_all[-MAX_DECOMPOSITION_DAYS:],
            benchmarks=benchmarks,
        )

    cat_sum = sum(c.revenue for c in category_breakdown)
    chan_sum = sum(c.revenue for c in channel_breakdown)
    reconciled = (cat_sum == total_rev) and (chan_sum == total_rev)

    return DeepAnalyticsResponse(
        source_namespace=profile.source_namespace,
        data_mode=source.data_mode,
        is_demo=source.is_demo,
        source_layer="gold_parquet" if source.source_layer == "gold_parquet" else "csv",
        snapshot_id=source.snapshot_id,
        source_fingerprint=source.source_fingerprint,
        updated_at=source.updated_at,
        currency=source.currency,
        metric_registry_version=METRIC_REGISTRY_VERSION,
        available_date_range=avail_range,
        effective_period=eff_period,
        available_categories=source.available_categories,
        available_channels=visible_channels,
        applied_filters=DeepAnalyticsFiltersEcho(
            start_date=start_date,
            end_date=end_date,
            category=norm_cat,
            product_id=norm_prod,
            channel=norm_chan,
            location_id=norm_loc,
            grain=grain,
            compare_mode=compare_mode,
        ),
        totals=DeepAnalyticsScopeTotals(
            total_revenue=total_rev,
            returned_revenue=returned.revenue if returned else None,
            net_revenue=total_rev - returned.revenue if returned else None,
            distinct_orders=distinct_orders,
            total_units_sold=total_units,
            total_records=total_records,
            average_order_value=aov_val,
            reconciliation_verified=reconciled,
        ),
        grain_series=grain_series,
        category_breakdown=category_breakdown,
        channel_breakdown=channel_breakdown,
        store_drilldown=store_drilldown,
        pareto_abc_xyz=pareto_summary,
        variance_decomposition=variance_summary,
        seasonality=seasonality_summary,
    )


def _evaluate_target_progress(
    session: Session,
    *,
    row: BusinessTarget,
    source: _ResolvedMetricSource,
    scope: UserLocationScope,
    loc_map: dict[str, OrgLocation],
    user_map: dict[int, str],
) -> BusinessTargetProgressItem:
    loc_name = "Toàn hệ thống"
    target_channels: tuple[str, ...] | None = (
        scope.allowed_sales_channels
        if (not source.has_direct_location_ids and scope.enforced and not scope.has_all_access)
        else None
    )
    target_location_id: str | None = None
    target_allowed_location_ids: tuple[str, ...] | None = (
        scope.allowed_location_public_ids
        if (source.has_direct_location_ids and scope.enforced and not scope.has_all_access)
        else None
    )
    unmapped_loc = False

    if row.location_id:
        loc_obj = loc_map.get(row.location_id)
        loc_name = loc_obj.location_name if loc_obj is not None else row.location_id
        if loc_obj is None:
            unmapped_loc = True
        elif source.has_direct_location_ids:
            target_location_id = row.location_id
            target_channels = None
        else:
            chans = tuple(
                sorted(
                    set(
                        session.scalars(
                            select(OrgChannelLocationMapping.legacy_channel).where(
                                OrgChannelLocationMapping.source_namespace == row.source_namespace,
                                OrgChannelLocationMapping.mapping_status == "VERIFIED",
                                OrgChannelLocationMapping.location_id == loc_obj.id,
                            )
                        )
                    )
                )
            )
            if not chans:
                unmapped_loc = True
            else:
                target_channels = chans

    total_days = max(1, (row.period_end - row.period_start).days + 1)
    ref_cutoff = (
        source.available_date_range.end_date
        if source.available_date_range is not None
        else vietnam_today()
    )
    if ref_cutoff < row.period_start:
        elapsed_days = 0
    elif ref_cutoff >= row.period_end:
        elapsed_days = total_days
    else:
        elapsed_days = (ref_cutoff - row.period_start).days + 1
    elapsed_pct = round(elapsed_days * 100.0 / total_days, 2)

    if unmapped_loc:
        return BusinessTargetProgressItem(
            target_id=row.public_id,
            source_namespace=row.source_namespace,
            title=row.title,
            period_type=row.period_type,  # type: ignore[arg-type]
            period_start=row.period_start,
            period_end=row.period_end,
            location_id=row.location_id,
            location_name=loc_name,
            category=row.category,
            status=row.status,  # type: ignore[arg-type]
            target_revenue_vnd=int(row.target_revenue_vnd),
            target_orders=row.target_orders,
            target_units=row.target_units,
            achieved_revenue_vnd=0,
            achieved_orders=0,
            achieved_units=0,
            remaining_revenue_vnd=int(row.target_revenue_vnd),
            attainment_pct=0.0,
            elapsed_days=elapsed_days,
            total_period_days=total_days,
            elapsed_pct=elapsed_pct,
            projected_run_rate_vnd=None,
            pacing_status="UNMAPPED_LOCATION",
            pacing_label_vi="Đơn vị chưa gắn kênh bán hàng",
            notes=row.notes,
            created_by_username=(
                user_map.get(row.created_by_user_id) if row.created_by_user_id else None
            ),
            updated_at=row.updated_at,
        )

    lines = _load_slice_lines(
        source,
        start_date=row.period_start,
        end_date=row.period_end,
        category=row.category,
        product_id=None,
        channel=None,
        allowed_channels=target_channels,
        location_id=target_location_id,
        allowed_location_ids=target_allowed_location_ids,
    )
    ach_rev = sum(ln.line_revenue for ln in lines)
    ach_orders = len({ln.order_id for ln in lines})
    ach_units = sum(ln.quantity for ln in lines)
    tgt_rev = int(row.target_revenue_vnd)
    rem_rev = max(0, tgt_rev - ach_rev)
    attain_pct = round(ach_rev * 100.0 / tgt_rev, 2) if tgt_rev > 0 else 0.0
    run_rate_vnd = (
        int(round((ach_rev / float(elapsed_days)) * total_days))
        if elapsed_days > 0
        else None
    )

    if attain_pct > 100.0:
        p_status: TargetPacingStatus = "ACHIEVED"
        p_label = "Vượt chỉ tiêu"
    elif attain_pct >= 100.0:
        p_status = "ACHIEVED"
        p_label = "Đã đạt chỉ tiêu"
    elif elapsed_days == 0:
        p_status = "NOT_STARTED"
        p_label = "Chưa tới kỳ thực hiện"
    elif attain_pct >= elapsed_pct * 0.95:
        p_status = "ON_TRACK"
        p_label = "Đúng tiến độ"
    elif attain_pct >= elapsed_pct * 0.80:
        p_status = "SLIGHTLY_BEHIND"
        p_label = "Chậm nhẹ so tiến độ"
    else:
        p_status = "AT_RISK"
        p_label = "Cần tăng tốc"

    return BusinessTargetProgressItem(
        target_id=row.public_id,
        source_namespace=row.source_namespace,
        title=row.title,
        period_type=row.period_type,  # type: ignore[arg-type]
        period_start=row.period_start,
        period_end=row.period_end,
        location_id=row.location_id,
        location_name=loc_name,
        category=row.category,
        status=row.status,  # type: ignore[arg-type]
        target_revenue_vnd=tgt_rev,
        target_orders=row.target_orders,
        target_units=row.target_units,
        achieved_revenue_vnd=ach_rev,
        achieved_orders=ach_orders,
        achieved_units=ach_units,
        remaining_revenue_vnd=rem_rev,
        attainment_pct=attain_pct,
        elapsed_days=elapsed_days,
        total_period_days=total_days,
        elapsed_pct=elapsed_pct,
        projected_run_rate_vnd=run_rate_vnd,
        pacing_status=p_status,
        pacing_label_vi=p_label,
        notes=row.notes,
        created_by_username=(
            user_map.get(row.created_by_user_id) if row.created_by_user_id else None
        ),
        updated_at=row.updated_at,
    )


def list_business_targets(
    session: Session | None,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    include_archived: bool = False,
    location_id: str | None = None,
    category: str | None = None,
) -> BusinessTargetListResponse:
    """Read-only evaluation of business targets against actual sales in the active namespace."""
    profile = resolve_sales_source_profile(settings)
    repository = resolve_analytics_repository(settings)
    source = _resolve_source(repository)
    ref_cutoff = (
        source.available_date_range.end_date
        if source.available_date_range is not None
        else None
    )
    if session is None:
        return BusinessTargetListResponse(
            source_namespace=profile.source_namespace,
            currency=source.currency,
            reference_cutoff_date=ref_cutoff,
            items=[],
        )

    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    norm_loc = _normalize_filter_text(location_id)
    if norm_loc:
        assert_location_id_permitted(scope, norm_loc)

    stmt = select(BusinessTarget).where(
        BusinessTarget.source_namespace == profile.source_namespace
    )
    if not include_archived:
        stmt = stmt.where(BusinessTarget.status == "ACTIVE")
    if norm_loc:
        stmt = stmt.where(BusinessTarget.location_id == norm_loc)
    elif scope.enforced and not scope.has_all_access:
        if not scope.allowed_location_public_ids:
            return BusinessTargetListResponse(
                source_namespace=profile.source_namespace,
                currency=source.currency,
                reference_cutoff_date=ref_cutoff,
                items=[],
            )
        stmt = stmt.where(
            BusinessTarget.location_id.in_(list(scope.allowed_location_public_ids))
        )
    norm_cat = _normalize_filter_text(category)
    if norm_cat:
        stmt = stmt.where(
            or_(BusinessTarget.category == norm_cat, BusinessTarget.category.is_(None))
        )

    rows = list(
        session.scalars(
            stmt.order_by(BusinessTarget.period_end.desc(), BusinessTarget.id.desc())
        )
    )
    if not rows:
        return BusinessTargetListResponse(
            source_namespace=profile.source_namespace,
            currency=source.currency,
            reference_cutoff_date=ref_cutoff,
            items=[],
        )

    locs = list(
        session.scalars(
            select(OrgLocation).where(OrgLocation.source_namespace == profile.source_namespace)
        )
    )
    loc_map = {loc.public_id: loc for loc in locs}
    uids = {r.created_by_user_id for r in rows if r.created_by_user_id is not None}
    user_map: dict[int, str] = {}
    if uids:
        for uid, uname in session.execute(
            select(AuthUser.id, AuthUser.username).where(AuthUser.id.in_(uids))
        ).all():
            user_map[int(uid)] = str(uname)

    items = [
        _evaluate_target_progress(
            session,
            row=r,
            source=source,
            scope=scope,
            loc_map=loc_map,
            user_map=user_map,
        )
        for r in rows
    ]
    return BusinessTargetListResponse(
        source_namespace=profile.source_namespace,
        currency=source.currency,
        reference_cutoff_date=ref_cutoff,
        items=items,
    )


def create_business_target(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateBusinessTargetRequest,
) -> BusinessTargetProgressItem:
    profile = resolve_sales_source_profile(settings)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    norm_loc = _normalize_filter_text(payload.location_id)
    if norm_loc is None:
        if scope.enforced and not scope.has_all_access:
            raise LocationAccessDeniedError(
                "Tài khoản giới hạn theo cửa hàng chỉ được đặt chỉ tiêu cho cửa hàng được phân quyền."
            )
    else:
        assert_location_id_permitted(scope, norm_loc)
        loc_exists = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == profile.source_namespace,
                OrgLocation.public_id == norm_loc,
                OrgLocation.is_system_unknown.is_(False),
            )
        )
        if loc_exists is None:
            raise AnalyticsValidationError("Đơn vị áp dụng chỉ tiêu không tồn tại.")

    title_clean = payload.title.strip()
    if len(title_clean) < 3:
        raise AnalyticsValidationError("Tên chỉ tiêu kinh doanh phải dài tối thiểu 3 ký tự.")
    norm_cat = _normalize_filter_text(payload.category)
    notes_clean = payload.notes.strip() if payload.notes and payload.notes.strip() else None

    session.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": _advisory_lock_key(profile.source_namespace)},
    )

    overlap_stmt = select(BusinessTarget).where(
        BusinessTarget.source_namespace == profile.source_namespace,
        BusinessTarget.status == "ACTIVE",
        BusinessTarget.period_start <= payload.period_end,
        BusinessTarget.period_end >= payload.period_start,
        BusinessTarget.location_id == norm_loc if norm_loc else BusinessTarget.location_id.is_(None),
        BusinessTarget.category == norm_cat if norm_cat else BusinessTarget.category.is_(None),
    )
    if session.scalar(overlap_stmt) is not None:
        raise BusinessTargetConflictError()

    now = _utc_now()
    row = BusinessTarget(
        public_id=_gen_id("btgt"),
        source_namespace=profile.source_namespace,
        title=title_clean,
        period_type=payload.period_type,
        period_start=payload.period_start,
        period_end=payload.period_end,
        location_id=norm_loc,
        category=norm_cat,
        target_revenue_vnd=int(payload.target_revenue_vnd),
        target_orders=payload.target_orders,
        target_units=payload.target_units,
        status="ACTIVE",
        notes=notes_clean,
        created_by_user_id=current_user.id,
        updated_by_user_id=current_user.id,
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    session.commit()
    session.refresh(row)

    repository = resolve_analytics_repository(settings)
    source = _resolve_source(repository)
    locs = list(
        session.scalars(
            select(OrgLocation).where(OrgLocation.source_namespace == profile.source_namespace)
        )
    )
    loc_map = {loc.public_id: loc for loc in locs}
    return _evaluate_target_progress(
        session,
        row=row,
        source=source,
        scope=scope,
        loc_map=loc_map,
        user_map={current_user.id: current_user.username},
    )


def update_business_target(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    target_id: str,
    payload: UpdateBusinessTargetRequest,
) -> BusinessTargetProgressItem:
    clean_id = target_id.strip()
    if not _PUBLIC_ID_RE.fullmatch(clean_id):
        raise AnalyticsValidationError("Mã chỉ tiêu kinh doanh không hợp lệ.")

    profile = resolve_sales_source_profile(settings)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    session.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": _advisory_lock_key(profile.source_namespace)},
    )
    row = session.scalar(
        select(BusinessTarget)
        .where(
            BusinessTarget.public_id == clean_id,
            BusinessTarget.source_namespace == profile.source_namespace,
        )
        .with_for_update()
    )
    if row is None:
        raise BusinessTargetNotFoundError()

    if row.location_id is None:
        if scope.enforced and not scope.has_all_access:
            raise LocationAccessDeniedError(
                "Tài khoản giới hạn theo cửa hàng không được chỉnh sửa chỉ tiêu toàn hệ thống."
            )
    else:
        assert_location_id_permitted(scope, row.location_id)

    if payload.title is not None:
        t_clean = payload.title.strip()
        if len(t_clean) < 3:
            raise AnalyticsValidationError("Tên chỉ tiêu kinh doanh phải dài tối thiểu 3 ký tự.")
        row.title = t_clean
    if payload.target_revenue_vnd is not None:
        row.target_revenue_vnd = int(payload.target_revenue_vnd)
    if payload.target_orders is not None:
        row.target_orders = int(payload.target_orders)
    if payload.target_units is not None:
        row.target_units = int(payload.target_units)
    if payload.notes is not None:
        row.notes = payload.notes.strip() or None
    if payload.status is not None:
        if payload.status == "ACTIVE" and row.status != "ACTIVE":
            overlap_stmt = select(BusinessTarget).where(
                BusinessTarget.source_namespace == profile.source_namespace,
                BusinessTarget.id != row.id,
                BusinessTarget.status == "ACTIVE",
                BusinessTarget.period_start <= row.period_end,
                BusinessTarget.period_end >= row.period_start,
                (
                    BusinessTarget.location_id == row.location_id
                    if row.location_id
                    else BusinessTarget.location_id.is_(None)
                ),
                (
                    BusinessTarget.category == row.category
                    if row.category
                    else BusinessTarget.category.is_(None)
                ),
            )
            if session.scalar(overlap_stmt) is not None:
                raise BusinessTargetConflictError()
        row.status = payload.status

    row.updated_by_user_id = current_user.id
    row.updated_at = _utc_now()
    session.commit()
    session.refresh(row)

    repository = resolve_analytics_repository(settings)
    source = _resolve_source(repository)
    locs = list(
        session.scalars(
            select(OrgLocation).where(OrgLocation.source_namespace == profile.source_namespace)
        )
    )
    loc_map = {loc.public_id: loc for loc in locs}
    user_map: dict[int, str] = {current_user.id: current_user.username}
    if row.created_by_user_id and row.created_by_user_id not in user_map:
        u_obj = session.scalar(select(AuthUser).where(AuthUser.id == row.created_by_user_id))
        if u_obj is not None:
            user_map[int(u_obj.id)] = u_obj.username

    return _evaluate_target_progress(
        session,
        row=row,
        source=source,
        scope=scope,
        loc_map=loc_map,
        user_map=user_map,
    )


def _saved_view_row_to_item(
    row: AnalyticsSavedView,
    *,
    current_user: AuthUserPublic,
    user_map: dict[int, str],
) -> AnalyticsSavedViewItem:
    raw_cfg = json.loads(row.filters_json or "{}")
    cfg = AnalyticsSavedViewConfig.model_validate(raw_cfg)
    return AnalyticsSavedViewItem(
        view_id=row.public_id,
        source_namespace=row.source_namespace,
        view_name=row.view_name,
        is_shared=bool(row.is_shared),
        is_owner=(row.owner_user_id == current_user.id),
        owner_username=user_map.get(row.owner_user_id),
        config=cfg,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def list_saved_views(
    session: Session | None,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> AnalyticsSavedViewListResponse:
    """List personal saved views plus team-shared views within the active namespace."""
    profile = resolve_sales_source_profile(settings)
    if session is None:
        return AnalyticsSavedViewListResponse(
            source_namespace=profile.source_namespace,
            items=[],
        )

    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    rows = list(
        session.scalars(
            select(AnalyticsSavedView)
            .where(
                AnalyticsSavedView.source_namespace == profile.source_namespace,
                or_(
                    AnalyticsSavedView.owner_user_id == current_user.id,
                    AnalyticsSavedView.is_shared.is_(True),
                ),
            )
            .order_by(AnalyticsSavedView.updated_at.desc(), AnalyticsSavedView.id.desc())
        )
    )
    if not rows:
        return AnalyticsSavedViewListResponse(
            source_namespace=profile.source_namespace,
            items=[],
        )

    uids = {r.owner_user_id for r in rows}
    user_map: dict[int, str] = {}
    for uid, uname in session.execute(
        select(AuthUser.id, AuthUser.username).where(AuthUser.id.in_(uids))
    ).all():
        user_map[int(uid)] = str(uname)

    visible_items: list[AnalyticsSavedViewItem] = []
    for r in rows:
        item = _saved_view_row_to_item(r, current_user=current_user, user_map=user_map)
        # Hide shared views pinned to an unpermitted location so scoped users never see out-of-scope presets
        if (
            scope.enforced
            and not scope.has_all_access
            and item.config.location_id
            and item.config.location_id not in scope.allowed_location_public_ids
        ):
            continue
        visible_items.append(item)

    return AnalyticsSavedViewListResponse(
        source_namespace=profile.source_namespace,
        items=visible_items,
    )


def create_saved_view(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateAnalyticsSavedViewRequest,
) -> AnalyticsSavedViewItem:
    profile = resolve_sales_source_profile(settings)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    if payload.is_shared and "analytics:manage_targets" not in current_user.permissions:
        raise AnalyticsSavedViewForbiddenError(
            "Chỉ quản trị viên hoặc quản lý mới được chia sẻ bộ lọc dùng chung."
        )
    if payload.config.location_id:
        assert_location_id_permitted(scope, payload.config.location_id)

    clean_name = " ".join(payload.view_name.strip().split())
    if len(clean_name) < 2:
        raise AnalyticsValidationError("Tên bộ lọc lưu phải dài tối thiểu 2 ký tự.")

    now = _utc_now()
    cfg_json = payload.config.model_dump_json()

    existing = session.scalar(
        select(AnalyticsSavedView).where(
            AnalyticsSavedView.source_namespace == profile.source_namespace,
            AnalyticsSavedView.owner_user_id == current_user.id,
            AnalyticsSavedView.view_name == clean_name,
        )
    )
    if existing is not None:
        existing.is_shared = bool(payload.is_shared)
        existing.filters_json = cfg_json
        existing.updated_at = now
        session.commit()
        session.refresh(existing)
        return _saved_view_row_to_item(
            existing,
            current_user=current_user,
            user_map={current_user.id: current_user.username},
        )

    row = AnalyticsSavedView(
        public_id=_gen_id("avw"),
        source_namespace=profile.source_namespace,
        owner_user_id=current_user.id,
        view_name=clean_name,
        is_shared=bool(payload.is_shared),
        filters_json=cfg_json,
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise AnalyticsValidationError("Tên bộ lọc đã tồn tại.") from exc
    session.refresh(row)
    return _saved_view_row_to_item(
        row,
        current_user=current_user,
        user_map={current_user.id: current_user.username},
    )


def delete_saved_view(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    view_id: str,
) -> None:
    clean_id = view_id.strip()
    if not _PUBLIC_ID_RE.fullmatch(clean_id):
        raise AnalyticsValidationError("Mã bộ lọc lưu không hợp lệ.")
    profile = resolve_sales_source_profile(settings)
    row = session.scalar(
        select(AnalyticsSavedView).where(
            AnalyticsSavedView.public_id == clean_id,
            AnalyticsSavedView.source_namespace == profile.source_namespace,
        )
    )
    if row is None:
        raise AnalyticsSavedViewNotFoundError()
    if row.owner_user_id != current_user.id and current_user.role != "admin":
        raise AnalyticsSavedViewForbiddenError(
            "Chỉ người tạo bộ lọc hoặc quản trị viên mới được xóa bộ lọc này."
        )
    session.delete(row)
    session.commit()
