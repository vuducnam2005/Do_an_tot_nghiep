from __future__ import annotations

from calendar import monthrange
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb

from app.core.errors import GoldDatasetNotReadyError, InvalidMetricQueryError
from app.data_pipeline.schemas import DataClassification
from app.modules.analytics.repository import (
    AnalyticsDataRepository,
    CsvDemoAnalyticsRepository,
    GoldDuckDbAnalyticsRepository,
    _source_label_for,
    _sql_literal,
)
from app.modules.analytics.returns import (
    NO_RETURNS,
    AfterReturns,
    ReturnedGoods,
    after_returns,
    query_returns,
    total_returns,
)
from app.modules.analytics.schemas import DateRange
from app.modules.analytics.service import SalesRecord, load_sales_records
from app.modules.metrics.registry import (
    METRIC_REGISTRY_VERSION,
    build_metric_references,
    compute_average_order_value_nullable,
    compute_pct_change,
    get_metric_definition,
    list_metric_definitions,
)
from app.modules.metrics.schemas import (
    AFTER_RETURNS_METRIC_IDS,
    ComparisonStatus,
    MetricCompareMode,
    MetricComparisonResult,
    MetricDefinitionsResponse,
    MetricGrain,
    MetricId,
    MetricQueryFilters,
    MetricQueryRequest,
    MetricQueryResponse,
    MetricSeriesPoint,
    MetricValueSummary,
)

MAX_CALENDAR_FILL_DAYS = 1461  # 4 years max safety bound for daily zero-filling


@dataclass(frozen=True)
class SalesAggregateTotals:
    """Consistent aggregated sales metrics for any filter slice."""

    total_revenue: int
    distinct_orders: int
    units_sold: int
    total_records: int
    observed_days: int
    average_order_value: int | None
    total_cogs: int | None = None
    gross_profit: int | None = None
    gross_margin_pct: float | None = None
    cost_coverage_pct: float | None = None
    cost_covered_revenue: int = 0
    after_returns: AfterReturns = AfterReturns()


@dataclass(frozen=True)
class _ResolvedMetricSource:
    data_mode: DataClassification
    is_demo: bool
    source_label: str
    source_name: str
    source_layer: str
    snapshot_id: str | None
    source_fingerprint: str | None
    updated_at: datetime | None
    currency: str
    available_date_range: DateRange | None
    available_categories: list[str]
    available_channels: list[str]
    silver_parquet: Path | None
    csv_records: list[SalesRecord] | None
    has_channel_column: bool
    has_direct_location_ids: bool = False
    has_cost_columns: bool = False
    returns_parquet: Path | None = None


def _resolve_source(repository: AnalyticsDataRepository) -> _ResolvedMetricSource:
    if isinstance(repository, GoldDuckDbAnalyticsRepository):
        snapshot = repository._load_snapshot()  # noqa: SLF001
        manifest = snapshot.manifest
        silver_parquet = snapshot.silver_valid_parquet
        if silver_parquet is None or not silver_parquet.is_file():
            raise GoldDatasetNotReadyError()

        conn = duckdb.connect(":memory:")
        try:
            silver_lit = _sql_literal(silver_parquet.as_posix())
            cols = {
                str(r[0])
                for r in conn.execute(f"DESCRIBE SELECT * FROM read_parquet({silver_lit})").fetchall()
            }
            has_channel = "channel" in cols
            has_cost_cols = "line_cogs" in cols and "line_gross_profit" in cols
            has_direct_loc = False
            if "location_id" in cols:
                loc_probe = conn.execute(
                    f"""
                    SELECT
                        COUNT(*) AS total_rows,
                        COUNT(CASE WHEN location_id IS NOT NULL AND TRIM(CAST(location_id AS VARCHAR)) <> '' THEN 1 END) AS loc_rows
                    FROM read_parquet({silver_lit})
                    """
                ).fetchone()
                has_direct_loc = bool(
                    loc_probe and (int(loc_probe[1]) > 0 or int(loc_probe[0]) == 0)
                )
            bounds = conn.execute(
                f"SELECT MIN(order_date), MAX(order_date) FROM read_parquet({silver_lit})"
            ).fetchone()
            avail_range = (
                DateRange(start_date=bounds[0], end_date=bounds[1])
                if bounds and bounds[0] is not None and bounds[1] is not None
                else None
            )
            cats = [
                str(r[0])
                for r in conn.execute(
                    f"SELECT DISTINCT category FROM read_parquet({silver_lit}) WHERE category IS NOT NULL ORDER BY category ASC"
                ).fetchall()
            ]
            chans = (
                [
                    str(r[0])
                    for r in conn.execute(
                        f"SELECT DISTINCT channel FROM read_parquet({silver_lit}) WHERE channel IS NOT NULL AND TRIM(channel) <> '' ORDER BY channel ASC"
                    ).fetchall()
                ]
                if has_channel
                else []
            )
        finally:
            conn.close()

        return _ResolvedMetricSource(
            data_mode=manifest.data_classification,
            is_demo=manifest.data_classification != "REAL_DATA",
            source_label=_source_label_for(manifest.data_classification),
            source_name=manifest.source_name,
            source_layer="gold_parquet",
            snapshot_id=manifest.snapshot_id,
            source_fingerprint=manifest.data_fingerprint,
            updated_at=manifest.published_at,
            currency=manifest.currency,
            available_date_range=avail_range,
            available_categories=cats,
            available_channels=chans,
            silver_parquet=silver_parquet,
            csv_records=None,
            has_channel_column=has_channel,
            has_direct_location_ids=has_direct_loc,
            has_cost_columns=has_cost_cols,
            returns_parquet=snapshot.returns_parquet,
        )

    if isinstance(repository, CsvDemoAnalyticsRepository):
        records = load_sales_records(repository.csv_path)
        all_dates = [r.order_date for r in records]
        avail_range = (
            DateRange(start_date=min(all_dates), end_date=max(all_dates))
            if all_dates
            else None
        )
        cats = sorted({r.category for r in records})
        chans = sorted({r.channel for r in records if r.channel})
        return _ResolvedMetricSource(
            data_mode="DEMO_SYNTHETIC_DATA",
            is_demo=True,
            source_label="Dữ liệu giả lập",
            source_name="data/demo_sales.csv",
            source_layer="csv",
            snapshot_id=None,
            source_fingerprint=None,
            updated_at=None,
            currency="VND",
            available_date_range=avail_range,
            available_categories=cats,
            available_channels=chans,
            silver_parquet=None,
            csv_records=records,
            has_channel_column=len(chans) > 0,
        )

    # Custom test fake repository fallback using its get_business_analytics
    analytics = repository.get_business_analytics()
    return _ResolvedMetricSource(
        data_mode=analytics.data_mode,
        is_demo=analytics.is_demo,
        source_label=analytics.source_label,
        source_name=analytics.source_name,
        source_layer=analytics.source_layer,
        snapshot_id=None,
        source_fingerprint=analytics.source_fingerprint,
        updated_at=analytics.updated_at,
        currency=analytics.currency,
        available_date_range=analytics.available_date_range,
        available_categories=analytics.available_categories,
        available_channels=[],
        silver_parquet=None,
        csv_records=None,
        has_channel_column=False,
    )


def _validate_channel_filter(source: _ResolvedMetricSource, channel: str | None) -> None:
    if channel is not None and not source.has_channel_column:
        raise InvalidMetricQueryError(
            "Nguồn dữ liệu hiện tại chưa có thông tin kênh bán hàng để lọc."
        )


def _aggregate_silver_slice(
    silver_parquet: Path,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
    product_id: str | None = None,
    channel: str | None = None,
    location_id: str | None = None,
    allowed_channels: tuple[str, ...] | None = None,
    allowed_location_ids: tuple[str, ...] | None = None,
    has_direct_location_ids: bool = False,
    has_cost_columns: bool = False,
    returns_parquet: Path | None = None,
) -> SalesAggregateTotals:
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
        conditions.append("channel = ?")
        params.append(channel)
    if has_direct_location_ids:
        if allowed_location_ids is not None:
            if len(allowed_location_ids) == 0:
                conditions.append("1 = 0")
            else:
                placeholders = ", ".join("?" for _ in allowed_location_ids)
                conditions.append(f"TRIM(CAST(location_id AS VARCHAR)) IN ({placeholders})")
                params.extend(allowed_location_ids)
        if location_id is not None:
            conditions.append("TRIM(CAST(location_id AS VARCHAR)) = ?")
            params.append(location_id)
    elif allowed_channels is not None:
        if len(allowed_channels) == 0:
            conditions.append("1 = 0")
        else:
            placeholders = ", ".join("?" for _ in allowed_channels)
            conditions.append(f"TRIM(CAST(channel AS VARCHAR)) IN ({placeholders})")
            params.extend(allowed_channels)
    where_sql = " AND ".join(conditions)

    cogs_sel = "CAST(SUM(line_cogs) AS BIGINT)" if has_cost_columns else "CAST(NULL AS BIGINT)"
    profit_sel = "CAST(SUM(line_gross_profit) AS BIGINT)" if has_cost_columns else "CAST(NULL AS BIGINT)"
    cov_rev_sel = (
        "CAST(COALESCE(SUM(CASE WHEN line_cogs IS NOT NULL THEN line_revenue ELSE 0 END), 0) AS BIGINT)"
        if has_cost_columns
        else "CAST(0 AS BIGINT)"
    )

    conn = duckdb.connect(":memory:")
    try:
        row = conn.execute(
            f"""
            SELECT
                CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT),
                CAST(COUNT(DISTINCT order_id) AS BIGINT),
                CAST(COALESCE(SUM(quantity), 0) AS BIGINT),
                CAST(COUNT(*) AS BIGINT),
                CAST(COUNT(DISTINCT order_date) AS BIGINT),
                {cogs_sel},
                {profit_sel},
                {cov_rev_sel}
            FROM read_parquet({_sql_literal(silver_parquet.as_posix())})
            WHERE {where_sql}
            """,
            params,
        ).fetchone()
    finally:
        conn.close()

    assert row is not None
    rev, orders, units, recs, obs_days = (int(row[0]), int(row[1]), int(row[2]), int(row[3]), int(row[4]))
    cogs = int(row[5]) if row[5] is not None else None
    profit = int(row[6]) if row[6] is not None else None
    cov_rev = int(row[7]) if row[7] is not None else 0
    margin = round(profit * 100.0 / cov_rev, 2) if (profit is not None and cov_rev > 0) else None
    cov_pct = (
        round(cov_rev * 100.0 / rev, 2)
        if (has_cost_columns and rev > 0)
        else (0.0 if has_cost_columns else None)
    )
    aov, _ = compute_average_order_value_nullable(rev, orders)
    return SalesAggregateTotals(
        total_revenue=rev,
        distinct_orders=orders,
        units_sold=units,
        total_records=recs,
        observed_days=obs_days,
        average_order_value=aov,
        total_cogs=cogs,
        gross_profit=profit,
        gross_margin_pct=margin,
        cost_coverage_pct=cov_pct,
        cost_covered_revenue=cov_rev,
        after_returns=after_returns(
            total_returns(
                returns_parquet,
                start_date=start_date,
                end_date=end_date,
                category=category,
                product_id=product_id,
                channel=channel,
                location_id=location_id if has_direct_location_ids else None,
                allowed_location_ids=allowed_location_ids if has_direct_location_ids else None,
                allowed_channels=None if has_direct_location_ids else allowed_channels,
            ),
            revenue=rev,
            cost_covered_revenue=cov_rev,
            cogs=cogs,
        ),
    )


def _filter_csv_records(
    records: list[SalesRecord],
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
    product_id: str | None = None,
    channel: str | None = None,
    allowed_channels: tuple[str, ...] | None = None,
) -> list[SalesRecord]:
    return [
        r
        for r in records
        if (start_date is None or r.order_date >= start_date)
        and (end_date is None or r.order_date <= end_date)
        and (category is None or r.category == category)
        and (product_id is None or r.product_id == product_id)
        and (channel is None or r.channel == channel)
        and (
            allowed_channels is None
            or ((r.channel or "").strip() in allowed_channels)
        )
    ]


def _aggregate_csv_slice(
    records: list[SalesRecord],
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
    product_id: str | None = None,
    channel: str | None = None,
    allowed_channels: tuple[str, ...] | None = None,
) -> SalesAggregateTotals:
    filtered = _filter_csv_records(
        records,
        start_date=start_date,
        end_date=end_date,
        category=category,
        product_id=product_id,
        channel=channel,
        allowed_channels=allowed_channels,
    )
    rev = sum(r.line_revenue for r in filtered)
    orders = len({r.order_id for r in filtered})
    units = sum(r.quantity for r in filtered)
    obs_days = len({r.order_date for r in filtered})
    aov, _ = compute_average_order_value_nullable(rev, orders)
    return SalesAggregateTotals(
        total_revenue=rev,
        distinct_orders=orders,
        units_sold=units,
        total_records=len(filtered),
        observed_days=obs_days,
        average_order_value=aov,
    )


def _bucket_bounds_and_label(bucket_start: date, grain: MetricGrain) -> tuple[date, str]:
    if grain == "day":
        return bucket_start, bucket_start.isoformat()
    if grain == "week":
        return bucket_start + timedelta(days=6), f"Tuần {bucket_start.strftime('%d/%m/%Y')}"
    if grain == "month":
        last_dom = monthrange(bucket_start.year, bucket_start.month)[1]
        return date(bucket_start.year, bucket_start.month, last_dom), bucket_start.strftime("%m/%Y")
    return date(bucket_start.year, 12, 31), str(bucket_start.year)


def _python_bucket_start(day_val: date, grain: MetricGrain) -> date:
    if grain == "day":
        return day_val
    if grain == "week":
        return day_val - timedelta(days=day_val.weekday())
    if grain == "month":
        return date(day_val.year, day_val.month, 1)
    return date(day_val.year, 1, 1)


def _query_series(
    source: _ResolvedMetricSource,
    *,
    metric_ids: list[MetricId],
    grain: MetricGrain,
    filters: MetricQueryFilters,
    resolved_period: DateRange | None,
    fill_missing_days: bool,
    allowed_channels: tuple[str, ...] | None = None,
    allowed_location_ids: tuple[str, ...] | None = None,
) -> list[MetricSeriesPoint]:
    if fill_missing_days and grain != "day":
        raise InvalidMetricQueryError("Chỉ hỗ trợ điền đủ lịch ngày khi xem theo mức ngày.")

    raw_buckets: dict[date, tuple[int, int, int, int | None, int | None, int]] = {}
    if source.silver_parquet is not None:
        conditions = ["1 = 1"]
        params: list[object] = []
        if filters.start_date is not None:
            conditions.append("order_date >= ?")
            params.append(filters.start_date)
        if filters.end_date is not None:
            conditions.append("order_date <= ?")
            params.append(filters.end_date)
        if filters.category is not None:
            conditions.append("category = ?")
            params.append(filters.category)
        if filters.product_id is not None:
            conditions.append("product_id = ?")
            params.append(filters.product_id)
        if filters.channel is not None:
            conditions.append("channel = ?")
            params.append(filters.channel)
        if source.has_direct_location_ids:
            if allowed_location_ids is not None:
                if len(allowed_location_ids) == 0:
                    conditions.append("1 = 0")
                else:
                    placeholders = ", ".join("?" for _ in allowed_location_ids)
                    conditions.append(f"TRIM(CAST(location_id AS VARCHAR)) IN ({placeholders})")
                    params.extend(allowed_location_ids)
            if filters.location_id is not None:
                conditions.append("TRIM(CAST(location_id AS VARCHAR)) = ?")
                params.append(filters.location_id)
        elif allowed_channels is not None:
            if len(allowed_channels) == 0:
                conditions.append("1 = 0")
            else:
                placeholders = ", ".join("?" for _ in allowed_channels)
                conditions.append(f"TRIM(CAST(channel AS VARCHAR)) IN ({placeholders})")
                params.extend(allowed_channels)
        where_sql = " AND ".join(conditions)
        trunc_unit = grain  # safe Literal['day','week','month','year']

        cogs_sel = "CAST(SUM(line_cogs) AS BIGINT)" if source.has_cost_columns else "CAST(NULL AS BIGINT)"
        profit_sel = "CAST(SUM(line_gross_profit) AS BIGINT)" if source.has_cost_columns else "CAST(NULL AS BIGINT)"
        cov_rev_sel = (
            "CAST(COALESCE(SUM(CASE WHEN line_cogs IS NOT NULL THEN line_revenue ELSE 0 END), 0) AS BIGINT)"
            if source.has_cost_columns
            else "CAST(0 AS BIGINT)"
        )

        conn = duckdb.connect(":memory:")
        try:
            rows = conn.execute(
                f"""
                SELECT
                    CAST(DATE_TRUNC('{trunc_unit}', order_date) AS DATE) AS bucket_start,
                    CAST(SUM(line_revenue) AS BIGINT) AS gross_revenue,
                    CAST(COUNT(DISTINCT order_id) AS BIGINT) AS distinct_orders,
                    CAST(SUM(quantity) AS BIGINT) AS units_sold,
                    {cogs_sel} AS total_cogs,
                    {profit_sel} AS gross_profit,
                    {cov_rev_sel} AS covered_rev
                FROM read_parquet({_sql_literal(source.silver_parquet.as_posix())})
                WHERE {where_sql}
                GROUP BY 1
                ORDER BY 1 ASC
                """,
                params,
            ).fetchall()
        finally:
            conn.close()
        for r in rows:
            raw_buckets[r[0]] = (
                int(r[1]),
                int(r[2]),
                int(r[3]),
                int(r[4]) if r[4] is not None else None,
                int(r[5]) if r[5] is not None else None,
                int(r[6]) if r[6] is not None else 0,
            )
    elif source.csv_records is not None:
        filtered = _filter_csv_records(
            source.csv_records,
            start_date=filters.start_date,
            end_date=filters.end_date,
            category=filters.category,
            product_id=filters.product_id,
            channel=filters.channel,
            allowed_channels=allowed_channels,
        )
        grouped: dict[date, dict[str, object]] = defaultdict(
            lambda: {"rev": 0, "orders": set(), "units": 0}
        )
        for rec in filtered:
            b_start = _python_bucket_start(rec.order_date, grain)
            bucket = grouped[b_start]
            bucket["rev"] = int(bucket["rev"]) + rec.line_revenue  # type: ignore[arg-type]
            bucket["orders"].add(rec.order_id)  # type: ignore[union-attr]
            bucket["units"] = int(bucket["units"]) + rec.quantity  # type: ignore[arg-type]
        for b_start, vals in grouped.items():
            raw_buckets[b_start] = (
                int(vals["rev"]),  # type: ignore[arg-type]
                len(vals["orders"]),  # type: ignore[arg-type]
                int(vals["units"]),  # type: ignore[arg-type]
                None,
                None,
                0,
            )

    # A bucket with returns only is still a point: its net revenue is negative.
    returns_by_bucket = query_returns(
        source.returns_parquet,
        group_by=grain,
        start_date=filters.start_date,
        end_date=filters.end_date,
        category=filters.category,
        product_id=filters.product_id,
        channel=filters.channel,
        location_id=filters.location_id if source.has_direct_location_ids else None,
        allowed_location_ids=allowed_location_ids if source.has_direct_location_ids else None,
        allowed_channels=None if source.has_direct_location_ids else allowed_channels,
    )
    if returns_by_bucket and not set(AFTER_RETURNS_METRIC_IDS).isdisjoint(metric_ids):
        for returned_on in returns_by_bucket:
            raw_buckets.setdefault(returned_on, (0, 0, 0, None, None, 0))

    def _returned(bucket: date) -> ReturnedGoods | None:
        return None if returns_by_bucket is None else returns_by_bucket.get(bucket, NO_RETURNS)

    def _build_values(
        rev: int,
        orders: int,
        units: int,
        cogs: int | None,
        profit: int | None,
        cov_rev: int,
        returned: ReturnedGoods | None,
    ) -> dict[MetricId, int | float | None]:
        aov, _ = compute_average_order_value_nullable(rev, orders)
        margin = round(profit * 100.0 / cov_rev, 2) if (profit is not None and cov_rev > 0) else None
        cov_pct = (
            round(cov_rev * 100.0 / rev, 2)
            if (source.has_cost_columns and rev > 0)
            else (0.0 if source.has_cost_columns else None)
        )
        all_vals: dict[MetricId, int | float | None] = {
            "gross_revenue": rev,
            "distinct_orders": orders,
            "units_sold": units,
            "average_order_value": aov,
            "total_cogs": cogs,
            "gross_profit": profit,
            "gross_margin_pct": margin,
            "cost_coverage_pct": cov_pct,
            **asdict(after_returns(returned, revenue=rev, cost_covered_revenue=cov_rev, cogs=cogs)),
        }
        return {mid: all_vals[mid] for mid in metric_ids}

    series: list[MetricSeriesPoint] = []
    if fill_missing_days and grain == "day" and resolved_period is not None:
        total_span = (resolved_period.end_date - resolved_period.start_date).days + 1
        if total_span > MAX_CALENDAR_FILL_DAYS:
            raise InvalidMetricQueryError(
                f"Khoảng ngày điền lịch liên tục không được vượt quá {MAX_CALENDAR_FILL_DAYS} ngày."
            )
        cursor = resolved_period.start_date
        while cursor <= resolved_period.end_date:
            if cursor in raw_buckets:
                rev, orders, units, cogs, profit, cov_rev = raw_buckets[cursor]
                is_missing = False
            else:
                rev, orders, units, cogs, profit, cov_rev = 0, 0, 0, None, None, 0
                is_missing = True
            series.append(
                MetricSeriesPoint(
                    bucket_start=cursor,
                    bucket_end=cursor,
                    label=cursor.isoformat(),
                    values=_build_values(rev, orders, units, cogs, profit, cov_rev, _returned(cursor)),
                    is_missing_day=is_missing,
                )
            )
            cursor += timedelta(days=1)
        return series

    for b_start in sorted(raw_buckets.keys()):
        rev, orders, units, cogs, profit, cov_rev = raw_buckets[b_start]
        b_end, label = _bucket_bounds_and_label(b_start, grain)
        series.append(
            MetricSeriesPoint(
                bucket_start=b_start,
                bucket_end=b_end,
                label=label,
                values=_build_values(rev, orders, units, cogs, profit, cov_rev, _returned(b_start)),
                is_missing_day=False,
            )
        )
    return series


def _shift_year_safe(value: date, years_delta: int) -> date:
    target_year = value.year + years_delta
    last_day = monthrange(target_year, value.month)[1]
    return date(target_year, value.month, min(value.day, last_day))


def _resolve_comparison_window(
    resolved_period: DateRange,
    compare_mode: MetricCompareMode,
) -> DateRange:
    if compare_mode == "previous_period":
        span_days = (resolved_period.end_date - resolved_period.start_date).days + 1
        comp_end = resolved_period.start_date - timedelta(days=1)
        comp_start = comp_end - timedelta(days=span_days - 1)
        return DateRange(start_date=comp_start, end_date=comp_end)
    return DateRange(
        start_date=_shift_year_safe(resolved_period.start_date, -1),
        end_date=_shift_year_safe(resolved_period.end_date, -1),
    )


def _overlap_days(a: DateRange, b: DateRange) -> int:
    start = max(a.start_date, b.start_date)
    end = min(a.end_date, b.end_date)
    if start > end:
        return 0
    return (end - start).days + 1


def _metric_value_from_totals(totals: SalesAggregateTotals, metric_id: MetricId) -> int | float | None:
    if metric_id == "gross_revenue":
        return totals.total_revenue
    if metric_id == "distinct_orders":
        return totals.distinct_orders
    if metric_id == "units_sold":
        return totals.units_sold
    if metric_id == "total_cogs":
        return totals.total_cogs
    if metric_id == "gross_profit":
        return totals.gross_profit
    if metric_id == "gross_margin_pct":
        return totals.gross_margin_pct
    if metric_id == "cost_coverage_pct":
        return totals.cost_coverage_pct
    if metric_id in AFTER_RETURNS_METRIC_IDS:
        return getattr(totals.after_returns, metric_id)
    return totals.average_order_value


def _build_comparison_for_metric(
    *,
    metric_id: MetricId,
    current_value: int | float | None,
    compare_mode: MetricCompareMode,
    comparison_period: DateRange | None,
    available_range: DateRange | None,
    comp_totals: SalesAggregateTotals | None,
) -> MetricComparisonResult:
    if comparison_period is None or available_range is None:
        return MetricComparisonResult(
            compare_mode=compare_mode,
            comparison_period=comparison_period,
            comparison_status="INSUFFICIENT_HISTORY",
            previous_value=None,
            delta=None,
            pct_change=None,
            pct_change_status="UNAVAILABLE",
            expected_days=0,
            observed_days=0,
            coverage_ratio=0.0,
        )

    comp_expected_days = (comparison_period.end_date - comparison_period.start_date).days + 1
    in_bounds_days = _overlap_days(comparison_period, available_range)
    coverage_ratio = round(in_bounds_days / comp_expected_days, 4) if comp_expected_days > 0 else 0.0

    if in_bounds_days == 0:
        return MetricComparisonResult(
            compare_mode=compare_mode,
            comparison_period=comparison_period,
            comparison_status="INSUFFICIENT_HISTORY",
            previous_value=None,
            delta=None,
            pct_change=None,
            pct_change_status="UNAVAILABLE",
            expected_days=comp_expected_days,
            observed_days=0,
            coverage_ratio=0.0,
        )

    assert comp_totals is not None
    if comp_totals.total_records == 0 and metric_id not in AFTER_RETURNS_METRIC_IDS:
        prev_val: int | float | None = 0 if metric_id != "average_order_value" else None
        comp_status: ComparisonStatus = (
            "ZERO_DENOMINATOR"
            if metric_id == "average_order_value"
            else "NO_DATA_IN_COMPARISON_PERIOD"
        )
        delta = (current_value - prev_val) if (current_value is not None and prev_val is not None) else None
        pct_val, pct_status = compute_pct_change(current_value, prev_val)
        return MetricComparisonResult(
            compare_mode=compare_mode,
            comparison_period=comparison_period,
            comparison_status=comp_status,
            previous_value=prev_val,
            delta=delta,
            pct_change=pct_val,
            pct_change_status=pct_status,
            expected_days=comp_expected_days,
            observed_days=comp_totals.observed_days,
            coverage_ratio=coverage_ratio,
        )

    prev_val = _metric_value_from_totals(comp_totals, metric_id)
    delta = (current_value - prev_val) if (current_value is not None and prev_val is not None) else None
    pct_val, pct_status = compute_pct_change(current_value, prev_val)

    if prev_val is None or pct_status == "ZERO_DENOMINATOR":
        comp_status = "ZERO_DENOMINATOR"
    elif in_bounds_days < comp_expected_days:
        comp_status = "PARTIAL_COVERAGE"
    else:
        comp_status = "READY"

    return MetricComparisonResult(
        compare_mode=compare_mode,
        comparison_period=comparison_period,
        comparison_status=comp_status,
        previous_value=prev_val,
        delta=delta,
        pct_change=pct_val,
        pct_change_status=pct_status,
        expected_days=comp_expected_days,
        observed_days=comp_totals.observed_days,
        coverage_ratio=coverage_ratio,
    )


def get_metric_definitions_catalog(
    repository: AnalyticsDataRepository,
) -> MetricDefinitionsResponse:
    """Return static metric registry plus available dataset dimensions for UI/discovery."""
    source = _resolve_source(repository)
    layer: str = source.source_layer
    return MetricDefinitionsResponse(
        registry_version=METRIC_REGISTRY_VERSION,
        data_mode=source.data_mode,
        source_layer="gold_parquet" if layer == "gold_parquet" else "csv",
        snapshot_id=source.snapshot_id,
        available_date_range=source.available_date_range,
        available_categories=source.available_categories,
        available_channels=source.available_channels,
        definitions=list_metric_definitions(),
    )


def execute_metric_query(
    repository: AnalyticsDataRepository,
    request: MetricQueryRequest,
    *,
    allowed_channels: tuple[str, ...] | None = None,
    allowed_location_ids: tuple[str, ...] | None = None,
) -> MetricQueryResponse:
    """Execute a semantic metric query against the pinned repository snapshot."""
    source = _resolve_source(repository)
    _validate_channel_filter(source, request.filters.channel)
    if (
        not source.has_direct_location_ids
        and allowed_channels is not None
        and not source.has_channel_column
        and len(allowed_channels) > 0
    ):
        raise InvalidMetricQueryError(
            "Nguồn dữ liệu hiện tại chưa có thông tin kênh bán hàng để áp dụng phạm vi đơn vị."
        )

    avail = source.available_date_range
    if avail is not None:
        resolved_start = request.filters.start_date or avail.start_date
        resolved_end = request.filters.end_date or avail.end_date
        resolved_period: DateRange | None = (
            DateRange(start_date=resolved_start, end_date=resolved_end)
            if resolved_start <= resolved_end
            else None
        )
    elif request.filters.start_date is not None and request.filters.end_date is not None:
        resolved_period = DateRange(
            start_date=request.filters.start_date,
            end_date=request.filters.end_date,
        )
    else:
        resolved_period = None

    if source.silver_parquet is not None:
        totals = _aggregate_silver_slice(
            source.silver_parquet,
            start_date=request.filters.start_date,
            end_date=request.filters.end_date,
            category=request.filters.category,
            product_id=request.filters.product_id,
            channel=request.filters.channel,
            location_id=request.filters.location_id,
            allowed_channels=allowed_channels,
            allowed_location_ids=allowed_location_ids,
            has_direct_location_ids=source.has_direct_location_ids,
            has_cost_columns=source.has_cost_columns,
            returns_parquet=source.returns_parquet,
        )
    elif source.csv_records is not None:
        totals = _aggregate_csv_slice(
            source.csv_records,
            start_date=request.filters.start_date,
            end_date=request.filters.end_date,
            category=request.filters.category,
            product_id=request.filters.product_id,
            channel=request.filters.channel,
            allowed_channels=allowed_channels,
        )
    else:
        analytics = repository.get_business_analytics(
            start_date=request.filters.start_date,
            end_date=request.filters.end_date,
            category=request.filters.category,
        )
        aov, _ = compute_average_order_value_nullable(
            analytics.total_revenue, analytics.total_orders
        )
        totals = SalesAggregateTotals(
            total_revenue=analytics.total_revenue,
            distinct_orders=analytics.total_orders,
            units_sold=analytics.total_units_sold,
            total_records=analytics.total_records,
            observed_days=len(analytics.daily_trend),
            average_order_value=aov,
            total_cogs=analytics.total_cogs,
            gross_profit=analytics.total_gross_profit,
            gross_margin_pct=analytics.gross_margin_pct,
            cost_coverage_pct=analytics.cost_coverage_pct,
        )

    expected_days = (
        (resolved_period.end_date - resolved_period.start_date).days + 1
        if resolved_period is not None
        else 0
    )
    missing_days_count = max(0, expected_days - totals.observed_days)

    comparison_period: DateRange | None = None
    comp_totals: SalesAggregateTotals | None = None
    if request.compare_mode != "none" and resolved_period is not None:
        comparison_period = _resolve_comparison_window(resolved_period, request.compare_mode)
        if source.available_date_range is not None and _overlap_days(
            comparison_period, source.available_date_range
        ) > 0:
            if source.silver_parquet is not None:
                comp_totals = _aggregate_silver_slice(
                    source.silver_parquet,
                    start_date=comparison_period.start_date,
                    end_date=comparison_period.end_date,
                    category=request.filters.category,
                    product_id=request.filters.product_id,
                    channel=request.filters.channel,
                    location_id=request.filters.location_id,
                    allowed_channels=allowed_channels,
                    allowed_location_ids=allowed_location_ids,
                    has_direct_location_ids=source.has_direct_location_ids,
                    has_cost_columns=source.has_cost_columns,
                    returns_parquet=source.returns_parquet,
                )
            elif source.csv_records is not None:
                comp_totals = _aggregate_csv_slice(
                    source.csv_records,
                    start_date=comparison_period.start_date,
                    end_date=comparison_period.end_date,
                    category=request.filters.category,
                    product_id=request.filters.product_id,
                    channel=request.filters.channel,
                    allowed_channels=allowed_channels,
                )

    metrics_map: dict[MetricId, MetricValueSummary] = {}
    for mid in request.metric_ids:
        defn = get_metric_definition(mid)
        cur_val = _metric_value_from_totals(totals, mid)
        null_reason = None
        if cur_val is None:
            if mid in ("average_order_value", "gross_margin_pct"):
                null_reason = "ZERO_DENOMINATOR"
            elif mid in AFTER_RETURNS_METRIC_IDS and totals.after_returns.returned_revenue is None:
                null_reason = "RETURNS_UNAVAILABLE"
            elif mid in ("total_cogs", "gross_profit", "cogs_after_returns", "gross_profit_after_returns"):
                null_reason = "COST_UNAVAILABLE"
        comparison = (
            _build_comparison_for_metric(
                metric_id=mid,
                current_value=cur_val,
                compare_mode=request.compare_mode,
                comparison_period=comparison_period,
                available_range=source.available_date_range,
                comp_totals=comp_totals,
            )
            if request.compare_mode != "none"
            else None
        )
        metrics_map[mid] = MetricValueSummary(
            metric_id=mid,
            metric_version=defn.version,
            display_name=defn.display_name,
            unit=defn.unit,
            currency=source.currency if defn.currency is not None else None,
            value=cur_val,
            null_reason=null_reason,
            comparison=comparison,
        )

    series = _query_series(
        source,
        metric_ids=request.metric_ids,
        grain=request.grain,
        filters=request.filters,
        resolved_period=resolved_period,
        fill_missing_days=request.fill_missing_days,
        allowed_channels=allowed_channels,
        allowed_location_ids=allowed_location_ids,
    )
    comparison_series: list[MetricSeriesPoint] = []
    if (
        request.compare_mode != "none"
        and comparison_period is not None
        and source.available_date_range is not None
        and _overlap_days(comparison_period, source.available_date_range) > 0
    ):
        comparison_filters = MetricQueryFilters(
            start_date=comparison_period.start_date,
            end_date=comparison_period.end_date,
            category=request.filters.category,
            product_id=request.filters.product_id,
            channel=request.filters.channel,
            location_id=request.filters.location_id,
        )
        comparison_series = _query_series(
            source,
            metric_ids=request.metric_ids,
            grain=request.grain,
            filters=comparison_filters,
            resolved_period=comparison_period,
            fill_missing_days=request.fill_missing_days,
            allowed_channels=allowed_channels,
            allowed_location_ids=allowed_location_ids,
        )

    refs = build_metric_references(
        total_revenue=totals.total_revenue,
        total_orders=totals.distinct_orders,
        total_units_sold=totals.units_sold,
        average_order_value=totals.average_order_value,
        total_cogs=totals.total_cogs,
        gross_profit=totals.gross_profit,
        gross_margin_pct=totals.gross_margin_pct,
        cost_coverage_pct=totals.cost_coverage_pct,
        after_returns=totals.after_returns,
        currency=source.currency,
        period_start=resolved_period.start_date if resolved_period else None,
        period_end=resolved_period.end_date if resolved_period else None,
        scope="metrics_query",
        metric_ids=tuple(request.metric_ids),
    )

    return MetricQueryResponse(
        registry_version=METRIC_REGISTRY_VERSION,
        data_mode=source.data_mode,
        is_demo=source.is_demo,
        source_label=source.source_label,
        source_name=source.source_name,
        source_layer="gold_parquet" if source.source_layer == "gold_parquet" else "csv",
        snapshot_id=source.snapshot_id,
        source_fingerprint=source.source_fingerprint,
        updated_at=source.updated_at,
        currency=source.currency,
        grain=request.grain,
        compare_mode=request.compare_mode,
        applied_filters=request.filters,
        resolved_period=resolved_period,
        expected_days=expected_days,
        observed_days=totals.observed_days,
        missing_days_count=missing_days_count,
        total_records=totals.total_records,
        metrics=metrics_map,
        metric_references=refs,
        series=series,
        comparison_series=comparison_series,
    )
