from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Hashable
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import duckdb
from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import DEFAULT_DATA_PATH, Settings
from app.core.errors import AuthNotConfiguredError, GoldDatasetNotReadyError
from app.db.session import get_engine, normalize_postgres_dsn
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import (
    ResolvedGoldSnapshot,
    load_active_gold_snapshot,
)
from app.data_pipeline.schemas import (
    BronzeBatchMetadata,
    DataClassification,
    DataQualityReport,
    LineageRecord,
    RejectedRecord,
)
from app.modules.analytics.schemas import (
    BusinessAnalyticsFilterState,
    BusinessAnalyticsResponse,
    CategoryBreakdownItem,
    ChannelBreakdownItem,
    DashboardSummaryResponse,
    DateRange,
    LakehouseStatusResponse,
    OperationalDbStatus,
    RevenueTrendPoint,
    RevenueTrendResponse,
    TopProductItem,
)
from app.modules.analytics.service import (
    build_dashboard_summary,
    build_revenue_trend,
    load_sales_records,
)
from app.modules.commerce.search_utils import CatalogSearchCache
from app.modules.analytics.returns import NO_RETURNS, ReturnedGoods, after_returns, query_returns, total_returns
from app.modules.metrics.registry import compute_average_order_value_int

# Callers blank cost fields in what they get, so entries are copied on the way in and out.
_GOLD_ANALYTICS_CACHE = CatalogSearchCache(max_entries=160, ttl_seconds=60.0)


def _snapshot_cache_fingerprint(snapshot: ResolvedGoldSnapshot) -> tuple[object, ...]:
    try:
        sum_mtime = snapshot.summary_parquet.stat().st_mtime_ns
    except OSError:
        sum_mtime = 0
    sil = snapshot.silver_valid_parquet
    try:
        sil_mtime = sil.stat().st_mtime_ns if (sil is not None and sil.is_file()) else 0
    except OSError:
        sil_mtime = 0
    return (
        snapshot.summary_parquet.as_posix(),
        sum_mtime,
        sil_mtime,
        snapshot.manifest.data_fingerprint,
        snapshot.manifest.published_at.isoformat(),
    )


@lru_cache(maxsize=64)
def _probe_silver_direct_location_ids_cached(
    silver_posix: str,
    mtime_ns: int,
    size_bytes: int,
) -> bool:
    """Cached probe checking whether a Silver Parquet file has populated physical location_id values."""
    _ = (mtime_ns, size_bytes)
    conn = duckdb.connect(":memory:")
    try:
        lit = _sql_literal(silver_posix)
        cols = {
            str(col[0])
            for col in conn.execute(f"DESCRIBE SELECT * FROM read_parquet({lit})").fetchall()
        }
        if "location_id" not in cols:
            return False
        probe = conn.execute(
            f"""
            SELECT
                COUNT(*) AS total_rows,
                COUNT(CASE WHEN location_id IS NOT NULL AND TRIM(CAST(location_id AS VARCHAR)) <> '' THEN 1 END) AS loc_rows
            FROM read_parquet({lit})
            """
        ).fetchone()
        if not probe:
            return False
        total_rows, loc_rows = int(probe[0]), int(probe[1])
        # Empty reset snapshots with a physical location_id column still use direct location scoping
        # rather than failing scoped branch users with a legacy channel-mapping 422 error.
        return loc_rows > 0 or total_rows == 0
    except Exception:  # noqa: BLE001
        return False
    finally:
        conn.close()


def repository_has_direct_location_ids(repository: AnalyticsDataRepository) -> bool:
    """Return True when the active Gold/Silver repository has populated physical location_id values."""
    if not isinstance(repository, GoldDuckDbAnalyticsRepository):
        return False
    try:
        snapshot = repository._load_snapshot()  # noqa: SLF001
    except Exception:  # noqa: BLE001
        return False
    silver = snapshot.silver_valid_parquet
    if silver is None or not silver.is_file():
        return False
    try:
        st = silver.stat()
    except OSError:
        return False
    return _probe_silver_direct_location_ids_cached(
        silver.as_posix(),
        st.st_mtime_ns,
        st.st_size,
    )


class AnalyticsDataRepository(Protocol):
    """Analytics data access interface decoupling FastAPI from storage engine."""

    def get_summary(self, top_limit: int = 5) -> DashboardSummaryResponse:
        ...

    def get_revenue_trend(self, days: int | None = None) -> RevenueTrendResponse:
        ...

    def get_business_analytics(
        self,
        start_date: date | None = None,
        end_date: date | None = None,
        category: str | None = None,
        product_id: str | None = None,
        channel: str | None = None,
        location_id: str | None = None,
        allowed_channels: tuple[str, ...] | None = None,
        allowed_location_ids: tuple[str, ...] | None = None,
    ) -> BusinessAnalyticsResponse:
        ...


def _source_label_for(classification: DataClassification) -> str:
    if classification == "REAL_DATA":
        return "Dữ liệu thực tế"
    if classification == "EXTERNAL_RESEARCH_DATA":
        return "Dữ liệu nghiên cứu ngoài"
    return "Dữ liệu giả lập"


def _sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _take_off_returns(
    row: TopProductItem | RevenueTrendPoint | CategoryBreakdownItem | ChannelBreakdownItem,
    returned: dict[Hashable, ReturnedGoods] | None,
    key: Hashable,
) -> None:
    if returned is not None:
        row.returned_revenue = returned.get(key, NO_RETURNS).revenue
        row.net_revenue = row.revenue - row.returned_revenue


def _validate_date_range(start_date: date | None, end_date: date | None) -> None:
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc.",
        )


def _normalize_filter_text(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


class CsvDemoAnalyticsRepository:
    """Phase 01 CSV-backed analytics reader preserved for compatibility & fallback."""

    def __init__(self, csv_path: Path) -> None:
        self.csv_path = csv_path

    def get_summary(self, top_limit: int = 5) -> DashboardSummaryResponse:
        return build_dashboard_summary(self.csv_path, top_limit=top_limit)

    def get_revenue_trend(self, days: int | None = None) -> RevenueTrendResponse:
        return build_revenue_trend(self.csv_path, days=days)

    def get_business_analytics(
        self,
        start_date: date | None = None,
        end_date: date | None = None,
        category: str | None = None,
        product_id: str | None = None,
        channel: str | None = None,
        location_id: str | None = None,
        allowed_channels: tuple[str, ...] | None = None,
        allowed_location_ids: tuple[str, ...] | None = None,
    ) -> BusinessAnalyticsResponse:
        del allowed_location_ids
        _validate_date_range(start_date, end_date)
        records = load_sales_records(self.csv_path)
        normalized_cat = _normalize_filter_text(category)
        normalized_product_id = _normalize_filter_text(product_id)
        normalized_channel = _normalize_filter_text(channel)
        normalized_location_id = _normalize_filter_text(location_id)

        if not records:
            if normalized_channel is not None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Nguồn dữ liệu hiện tại chưa có cột kênh bán hàng để lọc.",
                )
            return BusinessAnalyticsResponse(
                available_date_range=None,
                available_categories=[],
                available_channels=[],
                applied_filters=BusinessAnalyticsFilterState(
                    start_date=start_date,
                    end_date=end_date,
                    category=normalized_cat,
                    product_id=normalized_product_id,
                    channel=normalized_channel,
                    location_id=normalized_location_id,
                ),
                total_revenue=0,
                total_orders=0,
                total_units_sold=0,
                total_records=0,
                average_order_value=0,
                daily_trend=[],
                category_breakdown=[],
                product_breakdown=[],
            )

        all_dates = [r.order_date for r in records]
        available_range = DateRange(start_date=min(all_dates), end_date=max(all_dates))
        available_categories = sorted({r.category for r in records})
        available_channels = sorted(
            {
                r.channel.strip()
                for r in records
                if getattr(r, "channel", None) and r.channel.strip()
            }
        )
        if normalized_channel is not None and not available_channels:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Nguồn dữ liệu hiện tại chưa có cột kênh bán hàng để lọc.",
            )

        filtered = [
            r
            for r in records
            if (start_date is None or r.order_date >= start_date)
            and (end_date is None or r.order_date <= end_date)
            and (normalized_cat is None or r.category == normalized_cat)
            and (normalized_product_id is None or r.product_id == normalized_product_id)
            and (
                normalized_channel is None
                or (r.channel or "").strip() == normalized_channel
            )
            and (
                allowed_channels is None
                or ((r.channel or "").strip() in allowed_channels)
            )
        ]

        if not filtered:
            return BusinessAnalyticsResponse(
                available_date_range=available_range,
                available_categories=available_categories,
                available_channels=available_channels,
                applied_filters=BusinessAnalyticsFilterState(
                    start_date=start_date,
                    end_date=end_date,
                    category=normalized_cat,
                    product_id=normalized_product_id,
                    channel=normalized_channel,
                    location_id=normalized_location_id,
                ),
                total_revenue=0,
                total_orders=0,
                total_units_sold=0,
                total_records=0,
                average_order_value=0,
                daily_trend=[],
                category_breakdown=[],
                product_breakdown=[],
            )

        total_revenue = sum(r.line_revenue for r in filtered)
        total_orders = len({r.order_id for r in filtered})
        total_units_sold = sum(r.quantity for r in filtered)
        aov = compute_average_order_value_int(total_revenue, total_orders)

        daily_map: dict[date, dict[str, object]] = defaultdict(
            lambda: {"rev": 0, "orders": set(), "qty": 0}
        )
        cat_map: dict[str, dict[str, object]] = defaultdict(
            lambda: {"rev": 0, "qty": 0, "orders": set(), "products": set()}
        )
        ch_map: dict[str, dict[str, object]] = defaultdict(
            lambda: {"rev": 0, "qty": 0, "orders": set()}
        )
        prod_map: dict[str, dict[str, object]] = {}

        for r in filtered:
            d_bucket = daily_map[r.order_date]
            d_bucket["rev"] = int(d_bucket["rev"]) + r.line_revenue  # type: ignore[arg-type]
            d_bucket["qty"] = int(d_bucket["qty"]) + r.quantity  # type: ignore[arg-type]
            d_bucket["orders"].add(r.order_id)  # type: ignore[union-attr]

            c_bucket = cat_map[r.category]
            c_bucket["rev"] = int(c_bucket["rev"]) + r.line_revenue  # type: ignore[arg-type]
            c_bucket["qty"] = int(c_bucket["qty"]) + r.quantity  # type: ignore[arg-type]
            c_bucket["orders"].add(r.order_id)  # type: ignore[union-attr]
            c_bucket["products"].add(r.product_id)  # type: ignore[union-attr]

            ch_key = (r.channel or "").strip()
            if ch_key:
                ch_bucket = ch_map[ch_key]
                ch_bucket["rev"] = int(ch_bucket["rev"]) + r.line_revenue  # type: ignore[arg-type]
                ch_bucket["qty"] = int(ch_bucket["qty"]) + r.quantity  # type: ignore[arg-type]
                ch_bucket["orders"].add(r.order_id)  # type: ignore[union-attr]

            p_bucket = prod_map.get(r.product_id)
            if p_bucket is None:
                p_bucket = {
                    "id": r.product_id,
                    "name": r.product_name,
                    "cat": r.category,
                    "qty": 0,
                    "rev": 0,
                }
                prod_map[r.product_id] = p_bucket
            p_bucket["qty"] = int(p_bucket["qty"]) + r.quantity  # type: ignore[arg-type]
            p_bucket["rev"] = int(p_bucket["rev"]) + r.line_revenue  # type: ignore[arg-type]

        daily_trend = [
            RevenueTrendPoint(
                date=day,
                revenue=int(daily_map[day]["rev"]),  # type: ignore[arg-type]
                orders_count=len(daily_map[day]["orders"]),  # type: ignore[arg-type]
                units_sold=int(daily_map[day]["qty"]),  # type: ignore[arg-type]
            )
            for day in sorted(daily_map.keys())
        ]

        category_breakdown = sorted(
            [
                CategoryBreakdownItem(
                    category=cat_name,
                    revenue=int(vals["rev"]),  # type: ignore[arg-type]
                    units_sold=int(vals["qty"]),  # type: ignore[arg-type]
                    orders_count=len(vals["orders"]),  # type: ignore[arg-type]
                    product_count=len(vals["products"]),  # type: ignore[arg-type]
                    share_percent=(
                        round(int(vals["rev"]) * 100.0 / total_revenue, 2)  # type: ignore[arg-type]
                        if total_revenue > 0
                        else 0.0
                    ),
                )
                for cat_name, vals in cat_map.items()
            ],
            key=lambda item: (-item.revenue, -item.units_sold, item.category),
        )

        ranked_prods = sorted(
            prod_map.values(),
            key=lambda item: (-int(item["rev"]), -int(item["qty"]), str(item["name"])),  # type: ignore[arg-type]
        )
        product_breakdown = [
            TopProductItem(
                rank=idx,
                product_id=str(p["id"]),
                product_name=str(p["name"]),
                category=str(p["cat"]),
                units_sold=int(p["qty"]),  # type: ignore[arg-type]
                revenue=int(p["rev"]),  # type: ignore[arg-type]
            )
            for idx, p in enumerate(ranked_prods, start=1)
        ]

        channel_breakdown = sorted(
            [
                ChannelBreakdownItem(
                    channel=ch_name,
                    revenue=int(vals["rev"]),  # type: ignore[arg-type]
                    units_sold=int(vals["qty"]),  # type: ignore[arg-type]
                    orders_count=len(vals["orders"]),  # type: ignore[arg-type]
                    share_percent=(
                        round(int(vals["rev"]) * 100.0 / total_revenue, 2)  # type: ignore[arg-type]
                        if total_revenue > 0
                        else 0.0
                    ),
                )
                for ch_name, vals in ch_map.items()
            ],
            key=lambda item: (-item.revenue, -item.units_sold, item.channel),
        )

        return BusinessAnalyticsResponse(
            available_date_range=available_range,
            available_categories=available_categories,
            available_channels=available_channels,
            applied_filters=BusinessAnalyticsFilterState(
                start_date=start_date,
                end_date=end_date,
                category=normalized_cat,
                product_id=normalized_product_id,
                channel=normalized_channel,
                location_id=normalized_location_id,
            ),
            total_revenue=total_revenue,
            total_orders=total_orders,
            total_units_sold=total_units_sold,
            total_records=len(filtered),
            average_order_value=aov,
            daily_trend=daily_trend,
            category_breakdown=category_breakdown,
            channel_breakdown=channel_breakdown,
            product_breakdown=product_breakdown,
        )


class GoldDuckDbAnalyticsRepository:
    """Phase 02–03 Gold Layer reader querying versioned published Apache Parquet via DuckDB."""

    def __init__(self, paths: PipelinePaths) -> None:
        self.paths = paths
        self._pinned_snapshot: ResolvedGoldSnapshot | None = None

    def _load_snapshot(self) -> ResolvedGoldSnapshot:
        # Read published_gold_manifest.json once per request/repository instance so all queries
        # inside one request resolve against the exact same immutable Gold version.
        if self._pinned_snapshot is None:
            self._pinned_snapshot = load_active_gold_snapshot(self.paths)
        return self._pinned_snapshot

    def get_summary(self, top_limit: int = 5) -> DashboardSummaryResponse:
        snapshot = self._load_snapshot()
        cache_key = (*_snapshot_cache_fingerprint(snapshot), "summary", int(top_limit))
        cached = _GOLD_ANALYTICS_CACHE.get(cache_key)
        if cached is not None:
            return cached.model_copy(deep=True)
        manifest = snapshot.manifest
        summary_parquet = snapshot.summary_parquet
        product_parquet = snapshot.product_parquet
        conn = duckdb.connect(":memory:")
        try:
            s_row = conn.execute(
                f"""
                SELECT
                    period_start,
                    period_end,
                    total_revenue,
                    total_orders,
                    total_quantity_sold,
                    total_valid_records
                FROM read_parquet({_sql_literal(summary_parquet.as_posix())})
                LIMIT 1
                """
            ).fetchone()
            if s_row is None:
                raise GoldDatasetNotReadyError()

            period_start, period_end, total_rev, total_orders, total_qty, total_recs = s_row
            product_rows = conn.execute(
                f"""
                SELECT
                    product_id,
                    product_name,
                    category,
                    total_quantity_sold,
                    total_revenue
                FROM read_parquet({_sql_literal(product_parquet.as_posix())})
                ORDER BY total_revenue DESC, total_quantity_sold DESC, product_name ASC
                LIMIT ?
                """,
                [top_limit],
            ).fetchall()
        finally:
            conn.close()

        top_products = [
            TopProductItem(
                rank=idx,
                product_id=str(row[0]),
                product_name=str(row[1]),
                category=str(row[2]),
                units_sold=int(row[3]),
                revenue=int(row[4]),
            )
            for idx, row in enumerate(product_rows, start=1)
        ]

        date_range = (
            DateRange(start_date=period_start, end_date=period_end)
            if period_start is not None and period_end is not None
            else None
        )

        by_product = query_returns(snapshot.returns_parquet, group_by="product")
        for item in top_products:
            _take_off_returns(item, by_product, item.product_id)
        totals = after_returns(
            total_returns(snapshot.returns_parquet), revenue=int(total_rev), cost_covered_revenue=0, cogs=None
        )
        result = DashboardSummaryResponse(
            returned_revenue=totals.returned_revenue,
            net_revenue=totals.net_revenue,
            data_mode=manifest.data_classification,
            is_demo=manifest.data_classification != "REAL_DATA",
            source_label=_source_label_for(manifest.data_classification),
            source_name=manifest.source_name,
            source_layer="gold_parquet",
            updated_at=manifest.published_at,
            date_range=date_range,
            total_revenue=int(total_rev),
            total_orders=int(total_orders),
            total_units_sold=int(total_qty),
            total_records=int(total_recs),
            top_products=top_products,
        )
        _GOLD_ANALYTICS_CACHE.set(cache_key, result.model_copy(deep=True))
        return result

    def get_revenue_trend(self, days: int | None = None) -> RevenueTrendResponse:
        snapshot = self._load_snapshot()
        cache_key = (*_snapshot_cache_fingerprint(snapshot), "trend", days)
        cached = _GOLD_ANALYTICS_CACHE.get(cache_key)
        if cached is not None:
            return cached.model_copy(deep=True)
        manifest = snapshot.manifest
        daily_parquet = snapshot.daily_parquet
        conn = duckdb.connect(":memory:")
        try:
            daily_lit = _sql_literal(daily_parquet.as_posix())
            if days is not None:
                rows = conn.execute(
                    f"""
                    SELECT date, revenue, order_count, quantity_sold
                    FROM (
                        SELECT date, revenue, order_count, quantity_sold
                        FROM read_parquet({daily_lit})
                        ORDER BY date DESC
                        LIMIT ?
                    ) sub
                    ORDER BY date ASC
                    """,
                    [days],
                ).fetchall()
            else:
                rows = conn.execute(
                    f"""
                    SELECT date, revenue, order_count, quantity_sold
                    FROM read_parquet({daily_lit})
                    ORDER BY date ASC
                    """
                ).fetchall()
        finally:
            conn.close()

        points = [
            RevenueTrendPoint(
                date=row[0],
                revenue=int(row[1]),
                orders_count=int(row[2]),
                units_sold=int(row[3]),
            )
            for row in rows
        ]

        date_range = (
            DateRange(start_date=points[0].date, end_date=points[-1].date)
            if points
            else None
        )

        by_day = query_returns(snapshot.returns_parquet, group_by="day")
        for point in points:
            _take_off_returns(point, by_day, point.date)

        trend_res = RevenueTrendResponse(
            data_mode=manifest.data_classification,
            is_demo=manifest.data_classification != "REAL_DATA",
            source_label=_source_label_for(manifest.data_classification),
            source_name=manifest.source_name,
            source_layer="gold_parquet",
            updated_at=manifest.published_at,
            date_range=date_range,
            points=points,
        )
        _GOLD_ANALYTICS_CACHE.set(cache_key, trend_res.model_copy(deep=True))
        return trend_res

    def get_business_analytics(
        self,
        start_date: date | None = None,
        end_date: date | None = None,
        category: str | None = None,
        product_id: str | None = None,
        channel: str | None = None,
        location_id: str | None = None,
        allowed_channels: tuple[str, ...] | None = None,
        allowed_location_ids: tuple[str, ...] | None = None,
    ) -> BusinessAnalyticsResponse:
        _validate_date_range(start_date, end_date)
        snapshot = self._load_snapshot()
        manifest = snapshot.manifest
        summary_parquet = snapshot.summary_parquet
        daily_parquet = snapshot.daily_parquet
        product_parquet = snapshot.product_parquet
        category_parquet = snapshot.category_parquet
        silver_parquet = snapshot.silver_valid_parquet

        normalized_cat = _normalize_filter_text(category)
        normalized_product_id = _normalize_filter_text(product_id)
        normalized_channel = _normalize_filter_text(channel)
        normalized_location_id = _normalize_filter_text(location_id)
        ba_cache_key = (
            *_snapshot_cache_fingerprint(snapshot),
            "business_analytics",
            start_date.isoformat() if start_date else None,
            end_date.isoformat() if end_date else None,
            normalized_cat,
            normalized_product_id,
            normalized_channel,
            normalized_location_id,
            tuple(sorted(allowed_channels)) if allowed_channels is not None else None,
            tuple(sorted(allowed_location_ids)) if allowed_location_ids is not None else None,
        )
        cached_ba = _GOLD_ANALYTICS_CACHE.get(ba_cache_key)
        if cached_ba is not None:
            return cached_ba.model_copy(deep=True)

        conn = duckdb.connect(":memory:")
        try:
            silver_columns: set[str] = set()
            available_channels: list[str] = []
            has_direct_location_ids = False
            has_cost_columns = False
            if silver_parquet is not None and silver_parquet.is_file():
                silver_lit = _sql_literal(silver_parquet.as_posix())
                silver_columns = {
                    str(col[0])
                    for col in conn.execute(
                        f"DESCRIBE SELECT * FROM read_parquet({silver_lit})"
                    ).fetchall()
                }
                has_cost_columns = (
                    "line_cogs" in silver_columns and "line_gross_profit" in silver_columns
                )
                if "location_id" in silver_columns:
                    loc_probe = conn.execute(
                        f"""
                        SELECT COUNT(*) FROM (
                            SELECT 1 FROM read_parquet({silver_lit})
                            WHERE location_id IS NOT NULL
                              AND TRIM(CAST(location_id AS VARCHAR)) <> ''
                            LIMIT 1
                        )
                        """
                    ).fetchone()
                    has_direct_location_ids = bool(loc_probe and int(loc_probe[0]) > 0)
                if "channel" in silver_columns:
                    chan_rows = conn.execute(
                        f"""
                        SELECT DISTINCT TRIM(CAST(channel AS VARCHAR))
                        FROM read_parquet({silver_lit})
                        WHERE channel IS NOT NULL
                          AND TRIM(CAST(channel AS VARCHAR)) <> ''
                        ORDER BY 1 ASC
                        """
                    ).fetchall()
                    available_channels = [str(r[0]) for r in chan_rows]

            if normalized_channel is not None and (
                not silver_columns or "channel" not in silver_columns
            ):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Nguồn dữ liệu hiện tại chưa hỗ trợ lọc theo kênh bán hàng.",
                )

            summary_cols = {
                str(col[0])
                for col in conn.execute(
                    f"DESCRIBE SELECT * FROM read_parquet({_sql_literal(summary_parquet.as_posix())})"
                ).fetchall()
            }
            summary_has_profit = (
                "total_cogs" in summary_cols and "total_gross_profit" in summary_cols
            )
            if summary_has_profit:
                s_row = conn.execute(
                    f"""
                    SELECT
                        period_start,
                        period_end,
                        total_revenue,
                        total_orders,
                        total_quantity_sold,
                        total_valid_records,
                        total_cogs,
                        total_gross_profit,
                        cost_covered_revenue,
                        cost_coverage_pct
                    FROM read_parquet({_sql_literal(summary_parquet.as_posix())})
                    LIMIT 1
                    """
                ).fetchone()
            else:
                s_row = conn.execute(
                    f"""
                    SELECT
                        period_start,
                        period_end,
                        total_revenue,
                        total_orders,
                        total_quantity_sold,
                        total_valid_records,
                        CAST(NULL AS BIGINT),
                        CAST(NULL AS BIGINT),
                        CAST(0 AS BIGINT),
                        CAST(0.0 AS DOUBLE)
                    FROM read_parquet({_sql_literal(summary_parquet.as_posix())})
                    LIMIT 1
                    """
                ).fetchone()
            if s_row is None:
                raise GoldDatasetNotReadyError()

            (
                p_start,
                p_end,
                full_rev,
                full_orders,
                full_qty,
                full_recs,
                full_cogs,
                full_profit,
                full_covered_rev,
                full_cov_pct,
            ) = s_row
            available_range = (
                DateRange(start_date=p_start, end_date=p_end)
                if p_start is not None and p_end is not None
                else None
            )

            if category_parquet is not None and category_parquet.is_file():
                cat_cols = {
                    str(col[0])
                    for col in conn.execute(
                        f"DESCRIBE SELECT * FROM read_parquet({_sql_literal(category_parquet.as_posix())})"
                    ).fetchall()
                }
                if "total_cogs" in cat_cols and "total_gross_profit" in cat_cols:
                    cat_rows = conn.execute(
                        f"""
                        SELECT
                            category,
                            total_revenue,
                            total_quantity_sold,
                            order_count,
                            product_count,
                            revenue_share_pct,
                            total_cogs,
                            total_gross_profit,
                            cost_covered_revenue,
                            cost_coverage_pct
                        FROM read_parquet({_sql_literal(category_parquet.as_posix())})
                        ORDER BY total_revenue DESC, total_quantity_sold DESC, category ASC
                        """
                    ).fetchall()
                else:
                    cat_rows = conn.execute(
                        f"""
                        SELECT
                            category,
                            total_revenue,
                            total_quantity_sold,
                            order_count,
                            product_count,
                            revenue_share_pct,
                            CAST(NULL AS BIGINT),
                            CAST(NULL AS BIGINT),
                            CAST(0 AS BIGINT),
                            CAST(0.0 AS DOUBLE)
                        FROM read_parquet({_sql_literal(category_parquet.as_posix())})
                        ORDER BY total_revenue DESC, total_quantity_sold DESC, category ASC
                        """
                    ).fetchall()
                available_categories = sorted(str(r[0]) for r in cat_rows)
            else:
                cat_rows = []
                available_categories = []

            is_unfiltered = (
                start_date is None
                and end_date is None
                and normalized_cat is None
                and normalized_product_id is None
                and normalized_channel is None
                and normalized_location_id is None
                and allowed_channels is None
                and allowed_location_ids is None
            )

            def _calc_margin(profit_val: int | None, covered_rev_val: int | None) -> float | None:
                if profit_val is None or covered_rev_val is None or covered_rev_val <= 0:
                    return None
                return round(profit_val * 100.0 / covered_rev_val, 2)

            channel_breakdown: list[ChannelBreakdownItem] = []

            if is_unfiltered and category_parquet is not None and category_parquet.is_file():
                daily_cols = {
                    str(col[0])
                    for col in conn.execute(
                        f"DESCRIBE SELECT * FROM read_parquet({_sql_literal(daily_parquet.as_posix())})"
                    ).fetchall()
                }
                if "total_cogs" in daily_cols and "total_gross_profit" in daily_cols:
                    daily_rows = conn.execute(
                        f"""
                        SELECT date, revenue, order_count, quantity_sold, total_cogs, total_gross_profit, cost_coverage_pct
                        FROM read_parquet({_sql_literal(daily_parquet.as_posix())})
                        ORDER BY date ASC
                        """
                    ).fetchall()
                else:
                    daily_rows = conn.execute(
                        f"""
                        SELECT date, revenue, order_count, quantity_sold, CAST(NULL AS BIGINT), CAST(NULL AS BIGINT), CAST(NULL AS DOUBLE)
                        FROM read_parquet({_sql_literal(daily_parquet.as_posix())})
                        ORDER BY date ASC
                        """
                    ).fetchall()

                prod_cols = {
                    str(col[0])
                    for col in conn.execute(
                        f"DESCRIBE SELECT * FROM read_parquet({_sql_literal(product_parquet.as_posix())})"
                    ).fetchall()
                }
                if "total_cogs" in prod_cols and "total_gross_profit" in prod_cols:
                    prod_rows = conn.execute(
                        f"""
                        SELECT
                            product_id,
                            product_name,
                            category,
                            total_quantity_sold,
                            total_revenue,
                            total_cogs,
                            total_gross_profit,
                            cost_covered_revenue,
                            cost_coverage_pct
                        FROM read_parquet({_sql_literal(product_parquet.as_posix())})
                        ORDER BY total_revenue DESC, total_quantity_sold DESC, product_name ASC
                        """
                    ).fetchall()
                else:
                    prod_rows = conn.execute(
                        f"""
                        SELECT
                            product_id,
                            product_name,
                            category,
                            total_quantity_sold,
                            total_revenue,
                            CAST(NULL AS BIGINT),
                            CAST(NULL AS BIGINT),
                            CAST(0 AS BIGINT),
                            CAST(NULL AS DOUBLE)
                        FROM read_parquet({_sql_literal(product_parquet.as_posix())})
                        ORDER BY total_revenue DESC, total_quantity_sold DESC, product_name ASC
                        """
                    ).fetchall()

                total_rev = int(full_rev)
                total_orders = int(full_orders)
                total_units = int(full_qty)
                total_recs = int(full_recs)
                cov_rev_int = int(full_covered_rev) if full_covered_rev is not None else 0
                total_cogs = int(full_cogs) if full_cogs is not None else None
                total_gross_profit = int(full_profit) if full_profit is not None else None
                gross_margin_pct = _calc_margin(total_gross_profit, cov_rev_int)
                cost_coverage_pct = float(full_cov_pct) if summary_has_profit else None

                category_breakdown = [
                    CategoryBreakdownItem(
                        category=str(r[0]),
                        revenue=int(r[1]),
                        units_sold=int(r[2]),
                        orders_count=int(r[3]),
                        product_count=int(r[4]),
                        share_percent=float(r[5]),
                        total_cogs=int(r[6]) if r[6] is not None else None,
                        total_gross_profit=int(r[7]) if r[7] is not None else None,
                        gross_margin_pct=_calc_margin(
                            int(r[7]) if r[7] is not None else None,
                            int(r[8]) if r[8] is not None else 0,
                        ),
                        cost_coverage_pct=float(r[9]) if r[6] is not None else None,
                    )
                    for r in cat_rows
                ]
                if silver_parquet is not None and silver_parquet.is_file() and "channel" in silver_columns:
                    ch_rows = conn.execute(
                        f"""
                        SELECT
                            COALESCE(NULLIF(TRIM(CAST(channel AS VARCHAR)), ''), 'Không rõ kênh') AS ch,
                            CAST(SUM(line_revenue) AS BIGINT) AS revenue,
                            CAST(SUM(quantity) AS BIGINT) AS units_sold,
                            CAST(COUNT(DISTINCT order_id) AS BIGINT) AS orders_count
                        FROM read_parquet({_sql_literal(silver_parquet.as_posix())})
                        GROUP BY 1
                        ORDER BY revenue DESC, units_sold DESC, ch ASC
                        """
                    ).fetchall()
                    channel_breakdown = [
                        ChannelBreakdownItem(
                            channel=str(r[0]),
                            revenue=int(r[1]),
                            units_sold=int(r[2]),
                            orders_count=int(r[3]),
                            share_percent=(
                                round(int(r[1]) * 100.0 / total_rev, 2)
                                if total_rev > 0
                                else 0.0
                            ),
                        )
                        for r in ch_rows
                    ]
            else:
                if silver_parquet is None or not silver_parquet.is_file():
                    raise GoldDatasetNotReadyError()

                silver_lit = _sql_literal(silver_parquet.as_posix())
                if not available_categories:
                    avail_rows = conn.execute(
                        f"SELECT DISTINCT category FROM read_parquet({silver_lit}) ORDER BY category ASC"
                    ).fetchall()
                    available_categories = [str(r[0]) for r in avail_rows]

                conditions: list[str] = ["1 = 1"]
                params: list[object] = []
                if start_date is not None:
                    conditions.append("order_date >= ?")
                    params.append(start_date)
                if end_date is not None:
                    conditions.append("order_date <= ?")
                    params.append(end_date)
                if normalized_cat is not None:
                    conditions.append("category = ?")
                    params.append(normalized_cat)
                if normalized_product_id is not None:
                    conditions.append("product_id = ?")
                    params.append(normalized_product_id)
                if normalized_channel is not None:
                    conditions.append("TRIM(CAST(channel AS VARCHAR)) = ?")
                    params.append(normalized_channel)

                if has_direct_location_ids:
                    if allowed_location_ids is not None:
                        if len(allowed_location_ids) == 0:
                            conditions.append("1 = 0")
                        else:
                            placeholders = ", ".join("?" for _ in allowed_location_ids)
                            conditions.append(
                                f"TRIM(CAST(location_id AS VARCHAR)) IN ({placeholders})"
                            )
                            params.extend(allowed_location_ids)
                    if normalized_location_id is not None:
                        conditions.append("TRIM(CAST(location_id AS VARCHAR)) = ?")
                        params.append(normalized_location_id)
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

                agg_row = conn.execute(
                    f"""
                    SELECT
                        CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT),
                        CAST(COUNT(DISTINCT order_id) AS BIGINT),
                        CAST(COALESCE(SUM(quantity), 0) AS BIGINT),
                        CAST(COUNT(*) AS BIGINT),
                        {cogs_sel},
                        {profit_sel},
                        {cov_rev_sel}
                    FROM read_parquet({silver_lit})
                    WHERE {where_sql}
                    """,
                    params,
                ).fetchone()
                assert agg_row is not None
                total_rev = int(agg_row[0])
                total_orders = int(agg_row[1])
                total_units = int(agg_row[2])
                total_recs = int(agg_row[3])
                total_cogs = int(agg_row[4]) if agg_row[4] is not None else None
                total_gross_profit = int(agg_row[5]) if agg_row[5] is not None else None
                cov_rev_int = int(agg_row[6]) if agg_row[6] is not None else 0
                gross_margin_pct = _calc_margin(total_gross_profit, cov_rev_int)
                cost_coverage_pct = (
                    round(cov_rev_int * 100.0 / total_rev, 2)
                    if (has_cost_columns and total_rev > 0)
                    else (0.0 if has_cost_columns else None)
                )

                daily_rows = conn.execute(
                    f"""
                    SELECT
                        order_date AS date,
                        CAST(SUM(line_revenue) AS BIGINT) AS revenue,
                        CAST(COUNT(DISTINCT order_id) AS BIGINT) AS order_count,
                        CAST(SUM(quantity) AS BIGINT) AS quantity_sold,
                        {cogs_sel} AS total_cogs,
                        {profit_sel} AS total_gross_profit,
                        CASE
                            WHEN SUM(line_revenue) > 0 AND {cov_rev_sel} > 0
                            THEN ROUND(CAST({cov_rev_sel} AS DOUBLE) * 100.0 / CAST(SUM(line_revenue) AS DOUBLE), 2)
                            ELSE NULL
                        END AS cost_coverage_pct
                    FROM read_parquet({silver_lit})
                    WHERE {where_sql}
                    GROUP BY order_date
                    ORDER BY order_date ASC
                    """,
                    params,
                ).fetchall()

                filtered_cats = conn.execute(
                    f"""
                    SELECT
                        category,
                        CAST(SUM(line_revenue) AS BIGINT) AS revenue,
                        CAST(SUM(quantity) AS BIGINT) AS units_sold,
                        CAST(COUNT(DISTINCT order_id) AS BIGINT) AS orders_count,
                        CAST(COUNT(DISTINCT product_id) AS BIGINT) AS product_count,
                        {cogs_sel} AS total_cogs,
                        {profit_sel} AS total_gross_profit,
                        {cov_rev_sel} AS cov_rev
                    FROM read_parquet({silver_lit})
                    WHERE {where_sql}
                    GROUP BY category
                    ORDER BY revenue DESC, units_sold DESC, category ASC
                    """,
                    params,
                ).fetchall()
                category_breakdown = [
                    CategoryBreakdownItem(
                        category=str(r[0]),
                        revenue=int(r[1]),
                        units_sold=int(r[2]),
                        orders_count=int(r[3]),
                        product_count=int(r[4]),
                        share_percent=(
                            round(int(r[1]) * 100.0 / total_rev, 2)
                            if total_rev > 0
                            else 0.0
                        ),
                        total_cogs=int(r[5]) if r[5] is not None else None,
                        total_gross_profit=int(r[6]) if r[6] is not None else None,
                        gross_margin_pct=_calc_margin(
                            int(r[6]) if r[6] is not None else None,
                            int(r[7]) if r[7] is not None else 0,
                        ),
                        cost_coverage_pct=(
                            round(int(r[7]) * 100.0 / int(r[1]), 2)
                            if (r[5] is not None and int(r[1]) > 0)
                            else None
                        ),
                    )
                    for r in filtered_cats
                ]

                if "channel" in silver_columns:
                    filtered_ch = conn.execute(
                        f"""
                        SELECT
                            COALESCE(NULLIF(TRIM(CAST(channel AS VARCHAR)), ''), 'Không rõ kênh') AS ch,
                            CAST(SUM(line_revenue) AS BIGINT) AS revenue,
                            CAST(SUM(quantity) AS BIGINT) AS units_sold,
                            CAST(COUNT(DISTINCT order_id) AS BIGINT) AS orders_count
                        FROM read_parquet({silver_lit})
                        WHERE {where_sql}
                        GROUP BY 1
                        ORDER BY revenue DESC, units_sold DESC, ch ASC
                        """,
                        params,
                    ).fetchall()
                    channel_breakdown = [
                        ChannelBreakdownItem(
                            channel=str(r[0]),
                            revenue=int(r[1]),
                            units_sold=int(r[2]),
                            orders_count=int(r[3]),
                            share_percent=(
                                round(int(r[1]) * 100.0 / total_rev, 2)
                                if total_rev > 0
                                else 0.0
                            ),
                        )
                        for r in filtered_ch
                    ]

                prod_rows = conn.execute(
                    f"""
                    SELECT
                        product_id,
                        MAX(product_name) AS product_name,
                        MAX(category) AS category,
                        CAST(SUM(quantity) AS BIGINT) AS total_quantity_sold,
                        CAST(SUM(line_revenue) AS BIGINT) AS total_revenue,
                        {cogs_sel} AS total_cogs,
                        {profit_sel} AS total_gross_profit,
                        {cov_rev_sel} AS cov_rev,
                        CASE
                            WHEN SUM(line_revenue) > 0 AND {cov_rev_sel} > 0
                            THEN ROUND(CAST({cov_rev_sel} AS DOUBLE) * 100.0 / CAST(SUM(line_revenue) AS DOUBLE), 2)
                            ELSE NULL
                        END AS cost_coverage_pct
                    FROM read_parquet({silver_lit})
                    WHERE {where_sql}
                    GROUP BY product_id
                    ORDER BY total_revenue DESC, total_quantity_sold DESC, product_name ASC
                    """,
                    params,
                ).fetchall()
        finally:
            conn.close()

        aov = compute_average_order_value_int(total_rev, total_orders)
        daily_trend = [
            RevenueTrendPoint(
                date=r[0],
                revenue=int(r[1]),
                orders_count=int(r[2]),
                units_sold=int(r[3]),
                total_cogs=int(r[4]) if r[4] is not None else None,
                total_gross_profit=int(r[5]) if r[5] is not None else None,
                cost_coverage_pct=float(r[6]) if r[6] is not None else None,
            )
            for r in daily_rows
        ]
        product_breakdown = [
            TopProductItem(
                rank=idx,
                product_id=str(r[0]),
                product_name=str(r[1]),
                category=str(r[2]),
                units_sold=int(r[3]),
                revenue=int(r[4]),
                total_cogs=int(r[5]) if r[5] is not None else None,
                total_gross_profit=int(r[6]) if r[6] is not None else None,
                gross_margin_pct=(
                    round(int(r[6]) * 100.0 / int(r[7]), 2)
                    if (r[6] is not None and r[7] is not None and int(r[7]) > 0)
                    else None
                ),
                cost_coverage_pct=float(r[8]) if r[8] is not None else None,
            )
            for idx, r in enumerate(prod_rows, start=1)
        ]

        filters = {
            "start_date": start_date,
            "end_date": end_date,
            "category": normalized_cat,
            "product_id": normalized_product_id,
            "channel": normalized_channel,
            "location_id": normalized_location_id if has_direct_location_ids else None,
            "allowed_location_ids": allowed_location_ids if has_direct_location_ids else None,
            "allowed_channels": None if has_direct_location_ids else allowed_channels,
        }
        for rows, group, key in (
            (daily_trend, "day", "date"),
            (category_breakdown, "category", "category"),
            (channel_breakdown, "channel", "channel"),
            (product_breakdown, "product", "product_id"),
        ):
            returned = query_returns(snapshot.returns_parquet, group_by=group, **filters)
            for row in rows:
                _take_off_returns(row, returned, getattr(row, key))
        totals = after_returns(
            total_returns(snapshot.returns_parquet, **filters),
            revenue=total_rev,
            cost_covered_revenue=cov_rev_int,
            cogs=total_cogs,
        )

        ba_res = BusinessAnalyticsResponse(
            returned_revenue=totals.returned_revenue,
            net_revenue=totals.net_revenue,
            cogs_after_returns=totals.cogs_after_returns,
            gross_profit_after_returns=totals.gross_profit_after_returns,
            source_fingerprint=manifest.data_fingerprint,
            data_mode=manifest.data_classification,
            is_demo=manifest.data_classification != "REAL_DATA",
            source_label=_source_label_for(manifest.data_classification),
            source_name=manifest.source_name,
            source_layer="gold_parquet",
            updated_at=manifest.published_at,
            currency=manifest.currency,
            available_date_range=available_range,
            available_categories=available_categories,
            available_channels=available_channels,
            applied_filters=BusinessAnalyticsFilterState(
                start_date=start_date,
                end_date=end_date,
                category=normalized_cat,
                product_id=normalized_product_id,
                channel=normalized_channel,
                location_id=normalized_location_id,
            ),
            total_revenue=total_rev,
            total_orders=total_orders,
            total_units_sold=total_units,
            total_records=total_recs,
            average_order_value=aov,
            total_cogs=total_cogs,
            total_gross_profit=total_gross_profit,
            gross_margin_pct=gross_margin_pct,
            cost_coverage_pct=cost_coverage_pct,
            daily_trend=daily_trend,
            category_breakdown=category_breakdown,
            channel_breakdown=channel_breakdown,
            product_breakdown=product_breakdown,
        )
        _GOLD_ANALYTICS_CACHE.set(ba_cache_key, ba_res.model_copy(deep=True))
        return ba_res


def resolve_analytics_repository(settings: Settings) -> AnalyticsDataRepository:
    """Resolve the active AnalyticsDataRepository based on settings and Gold manifest availability."""
    paths = PipelinePaths.from_settings(settings)

    if settings.analytics_source_mode == "csv":
        return CsvDemoAnalyticsRepository(settings.data_source_path)

    if settings.analytics_source_mode == "gold":
        return GoldDuckDbAnalyticsRepository(paths)

    using_default_csv = settings.data_source_path == DEFAULT_DATA_PATH
    if using_default_csv and paths.published_gold_manifest_path.is_file():
        # Never silently fall back to CSV if a published Gold manifest exists (even if invalid/corrupt).
        return GoldDuckDbAnalyticsRepository(paths)

    return CsvDemoAnalyticsRepository(settings.data_source_path)


_REQUIRED_OPERATIONAL_TABLES = ("auth_users", "sales_orders", "products")


def probe_operational_db_status(settings: Settings) -> OperationalDbStatus:
    """Perform a read-only PostgreSQL readiness check without leaking DSN or raising 500."""
    try:
        dsn = normalize_postgres_dsn(settings.database_url)
    except AuthNotConfiguredError:
        return "NOT_CONFIGURED"

    try:
        engine = get_engine(dsn)
        with engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT "
                    "to_regclass('auth_users') IS NOT NULL, "
                    "to_regclass('sales_orders') IS NOT NULL, "
                    "to_regclass('products') IS NOT NULL"
                )
            ).one()
        return "READY" if all(bool(col) for col in row) else "SCHEMA_NOT_READY"
    except SQLAlchemyError:
        return "UNAVAILABLE"


def read_lakehouse_status(settings: Settings) -> LakehouseStatusResponse:
    """Inspect published Gold manifest, Bronze batches, and latest Silver quality report."""
    paths = PipelinePaths.from_settings(settings)
    operational_db_status = probe_operational_db_status(settings)

    bronze_batches: list[BronzeBatchMetadata] = []
    if paths.bronze_index_path.is_file():
        try:
            raw_index = json.loads(paths.bronze_index_path.read_text(encoding="utf-8"))
            if isinstance(raw_index, list):
                parsed = [
                    BronzeBatchMetadata.model_validate(item) for item in raw_index
                ]
                bronze_batches = list(reversed(parsed))
        except (OSError, json.JSONDecodeError, ValueError):
            bronze_batches = []

    manifest: LineageRecord | None = None
    gold_ready = False
    if paths.published_gold_manifest_path.is_file():
        try:
            snapshot = load_active_gold_snapshot(paths)
            manifest = snapshot.manifest
            gold_ready = True
        except GoldDatasetNotReadyError:
            manifest = None
            gold_ready = False

    quality_report: DataQualityReport | None = None
    if paths.latest_quality_report_path.is_file():
        try:
            quality_report = DataQualityReport.model_validate_json(
                paths.latest_quality_report_path.read_text(encoding="utf-8")
            )
        except (OSError, json.JSONDecodeError, ValueError):
            quality_report = None

    rejected_preview: list[RejectedRecord] = []
    if quality_report is not None:
        rejected_path = (
            paths.silver_sales_dir
            / f"batch={quality_report.batch_id}"
            / "rejected_records.parquet"
        )
        if rejected_path.is_file():
            conn = duckdb.connect(":memory:")
            try:
                rows = conn.execute(
                    f"""
                    SELECT
                        row_number,
                        error_code,
                        error_reason,
                        raw_order_id,
                        raw_product_id,
                        raw_payload_json
                    FROM read_parquet({_sql_literal(rejected_path.as_posix())})
                    ORDER BY row_number ASC
                    LIMIT 50
                    """
                ).fetchall()
                rejected_preview = [
                    RejectedRecord(
                        row_number=int(r[0]),
                        error_code=str(r[1]),
                        error_reason=str(r[2]),
                        raw_order_id=str(r[3]) if r[3] is not None else None,
                        raw_product_id=str(r[4]) if r[4] is not None else None,
                        raw_payload_json=str(r[5]),
                    )
                    for r in rows
                ]
            finally:
                conn.close()

    return LakehouseStatusResponse(
        operational_db_status=operational_db_status,
        gold_ready=gold_ready,
        bronze_batch_count=len(bronze_batches),
        bronze_batches=bronze_batches[:20],
        published_manifest=manifest,
        latest_quality_report=quality_report,
        rejected_records_preview=rejected_preview,
    )
