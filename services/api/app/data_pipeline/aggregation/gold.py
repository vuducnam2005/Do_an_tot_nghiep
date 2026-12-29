from __future__ import annotations

import hashlib
import logging
import os
import secrets
import shutil
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable

import duckdb

from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import compute_file_sha256
from app.data_pipeline.schemas import (
    BronzeBatchMetadata,
    GoldDatasetArtifact,
    LineageRecord,
    SilverTransformResult,
)

logger = logging.getLogger(__name__)

DEFAULT_MIN_FORECASTING_DAYS = 30


def _sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _atomic_write_text(target: Path, content: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(f".{target.name}.{secrets.token_hex(4)}.tmp")
    with tmp_path.open("w", encoding="utf-8") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_path, target)


def _describe_parquet(
    conn: duckdb.DuckDBPyConnection,
    parquet_path: Path,
) -> tuple[int, list[str]]:
    quoted = _sql_literal(parquet_path.as_posix())
    count_row = conn.execute(f"SELECT COUNT(*) FROM read_parquet({quoted})").fetchone()
    row_count = int(count_row[0]) if count_row else 0
    col_rows = conn.execute(
        f"DESCRIBE SELECT * FROM read_parquet({quoted})"
    ).fetchall()
    columns = [str(col[0]) for col in col_rows]
    return row_count, columns


def _verify_staged_gold_invariants(
    conn: duckdb.DuckDBPyConnection,
    daily_path: Path,
    product_path: Path,
    category_path: Path,
    summary_path: Path,
    expected_totals: tuple[int, int, int] | None = None,
    branch_summary_path: Path | None = None,
    branch_daily_path: Path | None = None,
    branch_product_path: Path | None = None,
    *,
    require_non_empty: bool = False,
) -> tuple[date | None, date | None, str, int, int, int]:
    d_lit = _sql_literal(daily_path.as_posix())
    p_lit = _sql_literal(product_path.as_posix())
    c_lit = _sql_literal(category_path.as_posix())
    s_lit = _sql_literal(summary_path.as_posix())

    summary_row = conn.execute(
        f"""
        SELECT
            period_start,
            period_end,
            total_revenue,
            total_orders,
            total_quantity_sold,
            currency,
            total_cogs,
            total_gross_profit,
            total_valid_records
        FROM read_parquet({s_lit})
        """
    ).fetchone()
    if summary_row is None:
        raise ValueError("Gold quality check failed: sales_summary.parquet rỗng.")

    (
        period_start,
        period_end,
        sum_rev,
        sum_orders,
        sum_qty,
        currency,
        sum_cogs,
        sum_profit,
        sum_valid_records,
    ) = summary_row
    if sum_rev is None or sum_orders is None or sum_qty is None:
        raise ValueError("Gold quality check failed: tổng hợp summary chứa giá trị null.")

    rev_int = int(sum_rev)
    orders_int = int(sum_orders)
    qty_int = int(sum_qty)
    valid_recs_int = int(sum_valid_records or 0)
    is_empty_baseline = (
        not require_non_empty
        and valid_recs_int == 0
        and rev_int == 0
        and orders_int == 0
        and qty_int == 0
        and period_start is None
        and period_end is None
    )
    if not is_empty_baseline and (rev_int < 0 or orders_int <= 0 or qty_int <= 0):
        raise ValueError("Gold quality check failed: chỉ số tổng hợp summary không hợp lệ.")

    if expected_totals is not None:
        exp_rev, exp_orders, exp_qty = expected_totals
        if (rev_int, orders_int, exp_qty) != (exp_rev, exp_orders, qty_int):
            raise ValueError(
                "Gold quality check failed: tổng Gold không khớp snapshot vận hành PostgreSQL."
            )

    daily_agg = conn.execute(
        f"SELECT COALESCE(SUM(revenue), 0), COALESCE(SUM(quantity_sold), 0) FROM read_parquet({d_lit})"
    ).fetchone()
    product_agg = conn.execute(
        f"SELECT COALESCE(SUM(total_revenue), 0), COALESCE(SUM(total_quantity_sold), 0) FROM read_parquet({p_lit})"
    ).fetchone()
    category_agg = conn.execute(
        f"SELECT COALESCE(SUM(total_revenue), 0), COALESCE(SUM(total_quantity_sold), 0) FROM read_parquet({c_lit})"
    ).fetchone()

    assert (
        daily_agg is not None
        and product_agg is not None
        and category_agg is not None
    )
    if int(daily_agg[0]) != rev_int or int(daily_agg[1]) != qty_int:
        raise ValueError(
            "Gold quality check failed: daily_revenue không khớp tổng sales_summary."
        )
    if int(product_agg[0]) != rev_int or int(product_agg[1]) != qty_int:
        raise ValueError(
            "Gold quality check failed: product_performance không khớp tổng sales_summary."
        )
    if int(category_agg[0]) != rev_int or int(category_agg[1]) != qty_int:
        raise ValueError(
            "Gold quality check failed: category_performance không khớp tổng sales_summary."
        )

    if branch_summary_path is not None and branch_summary_path.is_file():
        bs_lit = _sql_literal(branch_summary_path.as_posix())
        bs_agg = conn.execute(
            f"""
            SELECT
                COALESCE(SUM(revenue), 0),
                COALESCE(SUM(units_sold), 0),
                SUM(total_cogs),
                SUM(total_gross_profit)
            FROM read_parquet({bs_lit})
            """
        ).fetchone()
        assert bs_agg is not None
        if int(bs_agg[0]) != rev_int or int(bs_agg[1]) != qty_int:
            raise ValueError(
                "Gold quality check failed: branch_summary không khớp tổng sales_summary."
            )
        if sum_cogs is not None and bs_agg[2] is not None and int(bs_agg[2]) != int(sum_cogs):
            raise ValueError(
                "Gold quality check failed: tổng giá vốn branch_summary không khớp sales_summary."
            )
        if sum_profit is not None and bs_agg[3] is not None and int(bs_agg[3]) != int(sum_profit):
            raise ValueError(
                "Gold quality check failed: tổng lợi nhuận gộp branch_summary không khớp sales_summary."
            )

    if branch_daily_path is not None and branch_daily_path.is_file():
        bd_lit = _sql_literal(branch_daily_path.as_posix())
        bd_agg = conn.execute(
            f"SELECT COALESCE(SUM(revenue), 0), COALESCE(SUM(quantity_sold), 0) FROM read_parquet({bd_lit})"
        ).fetchone()
        assert bd_agg is not None
        if int(bd_agg[0]) != rev_int or int(bd_agg[1]) != qty_int:
            raise ValueError(
                "Gold quality check failed: branch_daily_revenue không khớp tổng sales_summary."
            )

    if branch_product_path is not None and branch_product_path.is_file():
        bp_lit = _sql_literal(branch_product_path.as_posix())
        bp_agg = conn.execute(
            f"SELECT COALESCE(SUM(total_revenue), 0), COALESCE(SUM(total_quantity_sold), 0) FROM read_parquet({bp_lit})"
        ).fetchone()
        assert bp_agg is not None
        if int(bp_agg[0]) != rev_int or int(bp_agg[1]) != qty_int:
            raise ValueError(
                "Gold quality check failed: branch_product_performance không khớp tổng sales_summary."
            )

    return period_start, period_end, str(currency or "VND"), rev_int, orders_int, qty_int


RETURN_COLUMNS = {
    "return_id": "VARCHAR",
    "return_date": "DATE",
    "order_id": "VARCHAR",
    "product_id": "VARCHAR",
    "product_name": "VARCHAR",
    "category": "VARCHAR",
    "quantity": "BIGINT",
    "returned_revenue": "BIGINT",
    "restocked_cogs": "BIGINT",  # empty when goods went back to stock with an unknown cost, 0 when none went back
    "channel": "VARCHAR",
    "location_id": "VARCHAR",
}


def _stage_customer_returns(
    conn: duckdb.DuckDBPyConnection,
    *,
    returns_csv: Path,
    target: Path,
    silver_lit: str,
    expected_totals: tuple[int, int],
) -> None:
    """Returns stay beside the sales they undo. No order may give back more than it sold."""
    columns = ", ".join(f"'{name}': '{kind}'" for name, kind in RETURN_COLUMNS.items())
    conn.execute(
        f"""
        COPY (
            SELECT * FROM read_csv({_sql_literal(returns_csv.as_posix())}, header = true, columns = {{{columns}}})
            ORDER BY return_date, return_id, product_id
        ) TO {_sql_literal(target.as_posix())} (FORMAT PARQUET)
        """
    )
    row = conn.execute(
        f"SELECT COUNT(*), COALESCE(SUM(returned_revenue), 0) FROM read_parquet({_sql_literal(target.as_posix())})"
    ).fetchone()
    if row is None or (int(row[0]), int(row[1])) != expected_totals:
        raise ValueError("Gold quality check failed: phiếu trả hàng không khớp snapshot vận hành PostgreSQL.")
    wrong = conn.execute(
        f"""
        WITH sold AS (SELECT order_id, SUM(line_revenue) AS revenue FROM read_parquet({silver_lit}) GROUP BY order_id),
        returned AS (
            SELECT order_id, SUM(returned_revenue) AS revenue, MIN(returned_revenue) AS lowest
            FROM read_parquet({_sql_literal(target.as_posix())}) GROUP BY order_id
        )
        SELECT COUNT(*) FROM returned LEFT JOIN sold USING (order_id)
        WHERE sold.revenue IS NULL OR returned.lowest < 0 OR returned.revenue > sold.revenue
        """
    ).fetchone()
    if wrong is None or int(wrong[0]) > 0:
        raise ValueError("Gold quality check failed: có đơn được trả nhiều hơn giá trị đã bán.")


def _compute_data_fingerprint(
    *,
    source_checksum: str,
    classification: str,
    currency: str,
    period_start: date | None,
    period_end: date | None,
    total_revenue: int,
    total_orders: int,
    total_quantity: int,
) -> str:
    raw = "|".join(
        [
            source_checksum,
            classification,
            currency,
            period_start.isoformat() if period_start is not None else "EMPTY",
            period_end.isoformat() if period_end is not None else "EMPTY",
            str(total_revenue),
            str(total_orders),
            str(total_quantity),
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def build_and_publish_gold(
    bronze: BronzeBatchMetadata,
    silver: SilverTransformResult,
    paths: PipelinePaths,
    min_forecasting_days: int = DEFAULT_MIN_FORECASTING_DAYS,
    *,
    expected_totals: tuple[int, int, int] | None = None,
    source_namespace: str | None = None,
    snapshot_id: str | None = None,
    snapshot_version: int | None = None,
    source_origin: str | None = None,
    pointer_swap_wrapper: Callable[[Callable[[], None], LineageRecord], None] | None = None,
    allow_empty_baseline: bool = False,
    returns_csv: Path | None = None,
    expected_returns: tuple[int, int] = (0, 0),
) -> LineageRecord:
    """Aggregate Silver Parquet into an immutable Gold version dir, validate, and swap manifest atomically."""
    if not silver.quality_report.quality_gate_passed:
        raise ValueError(
            "Không thể publish Gold vì dữ liệu Silver chưa vượt qua quality gate."
        )

    paths.ensure_directories()

    silver_valid_path = paths.lakehouse_dir / silver.valid_parquet_relpath
    if not silver_valid_path.is_file():
        raise FileNotFoundError(
            f"Không tìm thấy Silver valid Parquet cho run {silver.silver_run_id}"
        )

    now = datetime.now(timezone.utc)
    gold_run_id = f"gold_{now.strftime('%Y%m%dT%H%M%S%fZ')}_{bronze.batch_id[-8:]}"
    staging_dir = paths.gold_staging_dir / gold_run_id
    staging_dir.mkdir(parents=True, exist_ok=False)
    version_dir = paths.gold_versions_dir / gold_run_id
    promoted_version_dir = False
    manifest_swapped = False

    silver_lit = _sql_literal(silver_valid_path.as_posix())
    cls_lit = _sql_literal(bronze.data_classification)
    silver_id_lit = _sql_literal(silver.silver_run_id)
    bronze_id_lit = _sql_literal(bronze.batch_id)
    published_lit = _sql_literal(now.isoformat())

    daily_stage = staging_dir / "daily_revenue.parquet"
    product_stage = staging_dir / "product_performance.parquet"
    category_stage = staging_dir / "category_performance.parquet"
    summary_stage = staging_dir / "sales_summary.parquet"
    branch_summary_stage = staging_dir / "branch_summary.parquet"
    branch_daily_stage = staging_dir / "branch_daily_revenue.parquet"
    branch_product_stage = staging_dir / "branch_product_performance.parquet"
    forecast_stage = staging_dir / "forecasting_dataset.parquet"
    returns_stage = staging_dir / "customer_returns.parquet"

    conn = duckdb.connect(":memory:")
    try:
        silver_cols = {
            str(r[0])
            for r in conn.execute(f"DESCRIBE SELECT * FROM read_parquet({silver_lit})").fetchall()
        }
        has_cost_cols = "line_cogs" in silver_cols and "line_gross_profit" in silver_cols
        has_loc_cols = "location_id" in silver_cols

        cogs_expr = "CAST(SUM(line_cogs) AS BIGINT)" if has_cost_cols else "CAST(NULL AS BIGINT)"
        profit_expr = (
            "CAST(SUM(line_gross_profit) AS BIGINT)"
            if has_cost_cols
            else "CAST(NULL AS BIGINT)"
        )
        covered_rev_expr = (
            "CAST(COALESCE(SUM(CASE WHEN line_cogs IS NOT NULL THEN line_revenue ELSE 0 END), 0) AS BIGINT)"
            if has_cost_cols
            else "CAST(0 AS BIGINT)"
        )
        cov_pct_expr = (
            "CASE WHEN SUM(line_revenue) > 0 "
            "THEN ROUND(CAST(COALESCE(SUM(CASE WHEN line_cogs IS NOT NULL THEN line_revenue ELSE 0 END), 0) AS DOUBLE) * 100.0 / CAST(SUM(line_revenue) AS DOUBLE), 2) "
            "ELSE 0.0 END"
            if has_cost_cols
            else "CAST(0.0 AS DOUBLE)"
        )
        margin_pct_expr = (
            "CASE WHEN COALESCE(SUM(CASE WHEN line_cogs IS NOT NULL THEN line_revenue ELSE 0 END), 0) > 0 "
            "THEN ROUND(CAST(SUM(line_gross_profit) AS DOUBLE) * 100.0 / CAST(SUM(CASE WHEN line_cogs IS NOT NULL THEN line_revenue ELSE 0 END) AS DOUBLE), 2) "
            "ELSE NULL END"
            if has_cost_cols
            else "CAST(NULL AS DOUBLE)"
        )
        loc_id_expr = (
            "COALESCE(NULLIF(TRIM(CAST(location_id AS VARCHAR)), ''), '__UNMAPPED__')"
            if has_loc_cols
            else "'__UNMAPPED__'"
        )
        loc_code_expr = (
            "COALESCE(NULLIF(MAX(TRIM(CAST(location_code AS VARCHAR))), ''), 'UNKNOWN')"
            if "location_code" in silver_cols
            else "'UNKNOWN'"
        )
        loc_name_expr = (
            "COALESCE(NULLIF(MAX(TRIM(CAST(location_name AS VARCHAR))), ''), 'Chưa xác định đơn vị')"
            if "location_name" in silver_cols
            else "'Chưa xác định đơn vị'"
        )

        conn.execute(
            f"""
            COPY (
                SELECT
                    order_date AS date,
                    CAST(SUM(line_revenue) AS BIGINT) AS revenue,
                    CAST(COUNT(DISTINCT order_id) AS BIGINT) AS order_count,
                    CAST(SUM(quantity) AS BIGINT) AS quantity_sold,
                    {cogs_expr} AS total_cogs,
                    {profit_expr} AS total_gross_profit,
                    {covered_rev_expr} AS cost_covered_revenue,
                    {cov_pct_expr} AS cost_coverage_pct,
                    {cls_lit} AS data_classification,
                    {silver_id_lit} AS silver_run_id,
                    {bronze_id_lit} AS bronze_batch_id
                FROM read_parquet({silver_lit})
                GROUP BY order_date
                ORDER BY order_date ASC
            ) TO {_sql_literal(daily_stage.as_posix())} (FORMAT PARQUET)
            """
        )

        conn.execute(
            f"""
            COPY (
                SELECT
                    product_id,
                    MAX(product_name) AS product_name,
                    MAX(category) AS category,
                    CAST(SUM(quantity) AS BIGINT) AS total_quantity_sold,
                    CAST(SUM(line_revenue) AS BIGINT) AS total_revenue,
                    CAST(COUNT(DISTINCT order_id) AS BIGINT) AS order_count,
                    {cogs_expr} AS total_cogs,
                    {profit_expr} AS total_gross_profit,
                    {covered_rev_expr} AS cost_covered_revenue,
                    {cov_pct_expr} AS cost_coverage_pct,
                    {cls_lit} AS data_classification,
                    {silver_id_lit} AS silver_run_id,
                    {bronze_id_lit} AS bronze_batch_id
                FROM read_parquet({silver_lit})
                GROUP BY product_id
                ORDER BY total_revenue DESC, total_quantity_sold DESC, product_name ASC
            ) TO {_sql_literal(product_stage.as_posix())} (FORMAT PARQUET)
            """
        )

        conn.execute(
            f"""
            COPY (
                WITH totals AS (
                    SELECT CAST(SUM(line_revenue) AS DOUBLE) AS grand_total
                    FROM read_parquet({silver_lit})
                )
                SELECT
                    category,
                    CAST(SUM(line_revenue) AS BIGINT) AS total_revenue,
                    CAST(SUM(quantity) AS BIGINT) AS total_quantity_sold,
                    CAST(COUNT(DISTINCT order_id) AS BIGINT) AS order_count,
                    CAST(COUNT(DISTINCT product_id) AS BIGINT) AS product_count,
                    CASE
                        WHEN MAX(totals.grand_total) > 0
                        THEN ROUND(CAST(SUM(line_revenue) AS DOUBLE) * 100.0 / MAX(totals.grand_total), 2)
                        ELSE 0.0
                    END AS revenue_share_pct,
                    {cogs_expr} AS total_cogs,
                    {profit_expr} AS total_gross_profit,
                    {covered_rev_expr} AS cost_covered_revenue,
                    {cov_pct_expr} AS cost_coverage_pct,
                    MAX(currency) AS currency,
                    {cls_lit} AS data_classification,
                    {silver_id_lit} AS silver_run_id,
                    {bronze_id_lit} AS bronze_batch_id
                FROM read_parquet({silver_lit})
                CROSS JOIN totals
                GROUP BY category
                ORDER BY total_revenue DESC, total_quantity_sold DESC, category ASC
            ) TO {_sql_literal(category_stage.as_posix())} (FORMAT PARQUET)
            """
        )

        conn.execute(
            f"""
            COPY (
                SELECT
                    MIN(order_date) AS period_start,
                    MAX(order_date) AS period_end,
                    CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT) AS total_revenue,
                    CAST(COUNT(DISTINCT order_id) AS BIGINT) AS total_orders,
                    CAST(COALESCE(SUM(quantity), 0) AS BIGINT) AS total_quantity_sold,
                    CAST(COUNT(*) AS BIGINT) AS total_valid_records,
                    CASE WHEN COUNT(*) = 0 THEN CAST(0 AS BIGINT) ELSE {cogs_expr} END AS total_cogs,
                    CASE WHEN COUNT(*) = 0 THEN CAST(0 AS BIGINT) ELSE {profit_expr} END AS total_gross_profit,
                    {covered_rev_expr} AS cost_covered_revenue,
                    {cov_pct_expr} AS cost_coverage_pct,
                    COALESCE(MAX(currency), 'VND') AS currency,
                    {cls_lit} AS data_classification,
                    {silver_id_lit} AS silver_run_id,
                    {bronze_id_lit} AS bronze_batch_id,
                    {published_lit} AS published_at
                FROM read_parquet({silver_lit})
            ) TO {_sql_literal(summary_stage.as_posix())} (FORMAT PARQUET)
            """
        )

        # V5-P1: Branch-first Gold datasets (branch_summary, branch_daily_revenue, branch_product_performance)
        grand_profit_expr = (
            "CAST(COALESCE(SUM(line_gross_profit), 0) AS DOUBLE)"
            if has_cost_cols
            else "CAST(0.0 AS DOUBLE)"
        )
        conn.execute(
            f"""
            COPY (
                WITH totals AS (
                    SELECT
                        CAST(SUM(line_revenue) AS DOUBLE) AS grand_rev,
                        {grand_profit_expr} AS grand_profit
                    FROM read_parquet({silver_lit})
                )
                SELECT
                    {loc_id_expr} AS location_id,
                    {loc_code_expr} AS location_code,
                    {loc_name_expr} AS location_name,
                    CAST(SUM(line_revenue) AS BIGINT) AS revenue,
                    {cogs_expr} AS total_cogs,
                    {profit_expr} AS total_gross_profit,
                    {covered_rev_expr} AS cost_covered_revenue,
                    {cov_pct_expr} AS cost_coverage_pct,
                    {margin_pct_expr} AS gross_margin_pct,
                    CAST(COUNT(DISTINCT order_id) AS BIGINT) AS orders_count,
                    CAST(SUM(quantity) AS BIGINT) AS units_sold,
                    CASE
                        WHEN COUNT(DISTINCT order_id) > 0
                        THEN CAST(ROUND(CAST(SUM(line_revenue) AS DOUBLE) / CAST(COUNT(DISTINCT order_id) AS DOUBLE)) AS BIGINT)
                        ELSE 0
                    END AS aov,
                    CASE
                        WHEN MAX(totals.grand_rev) > 0
                        THEN ROUND(CAST(SUM(line_revenue) AS DOUBLE) * 100.0 / MAX(totals.grand_rev), 2)
                        ELSE 0.0
                    END AS share_of_revenue_pct,
                    CASE
                        WHEN MAX(totals.grand_profit) <> 0 AND {profit_expr} IS NOT NULL
                        THEN ROUND(CAST({profit_expr} AS DOUBLE) * 100.0 / MAX(totals.grand_profit), 2)
                        ELSE NULL
                    END AS share_of_profit_pct,
                    MAX(currency) AS currency,
                    {cls_lit} AS data_classification,
                    {silver_id_lit} AS silver_run_id,
                    {bronze_id_lit} AS bronze_batch_id
                FROM read_parquet({silver_lit})
                CROSS JOIN totals
                GROUP BY {loc_id_expr}
                ORDER BY revenue DESC, location_name ASC
            ) TO {_sql_literal(branch_summary_stage.as_posix())} (FORMAT PARQUET)
            """
        )

        conn.execute(
            f"""
            COPY (
                SELECT
                    {loc_id_expr} AS location_id,
                    {loc_code_expr} AS location_code,
                    {loc_name_expr} AS location_name,
                    order_date AS date,
                    CAST(SUM(line_revenue) AS BIGINT) AS revenue,
                    {cogs_expr} AS total_cogs,
                    {profit_expr} AS total_gross_profit,
                    {covered_rev_expr} AS cost_covered_revenue,
                    CAST(COUNT(DISTINCT order_id) AS BIGINT) AS order_count,
                    CAST(SUM(quantity) AS BIGINT) AS quantity_sold,
                    {cls_lit} AS data_classification,
                    {silver_id_lit} AS silver_run_id,
                    {bronze_id_lit} AS bronze_batch_id
                FROM read_parquet({silver_lit})
                GROUP BY {loc_id_expr}, order_date
                ORDER BY location_id ASC, order_date ASC
            ) TO {_sql_literal(branch_daily_stage.as_posix())} (FORMAT PARQUET)
            """
        )

        conn.execute(
            f"""
            COPY (
                SELECT
                    {loc_id_expr} AS location_id,
                    {loc_code_expr} AS location_code,
                    {loc_name_expr} AS location_name,
                    product_id,
                    MAX(product_name) AS product_name,
                    MAX(category) AS category,
                    CAST(SUM(quantity) AS BIGINT) AS total_quantity_sold,
                    CAST(SUM(line_revenue) AS BIGINT) AS total_revenue,
                    {cogs_expr} AS total_cogs,
                    {profit_expr} AS total_gross_profit,
                    CAST(COUNT(DISTINCT order_id) AS BIGINT) AS order_count,
                    {cls_lit} AS data_classification,
                    {silver_id_lit} AS silver_run_id,
                    {bronze_id_lit} AS bronze_batch_id
                FROM read_parquet({silver_lit})
                GROUP BY {loc_id_expr}, product_id
                ORDER BY location_id ASC, total_revenue DESC, product_name ASC
            ) TO {_sql_literal(branch_product_stage.as_posix())} (FORMAT PARQUET)
            """
        )

        period_start, period_end, currency, rev_int, orders_int, qty_int = (
            _verify_staged_gold_invariants(
                conn,
                daily_stage,
                product_stage,
                category_stage,
                summary_stage,
                expected_totals=expected_totals,
                branch_summary_path=branch_summary_stage,
                branch_daily_path=branch_daily_stage,
                branch_product_path=branch_product_stage,
                require_non_empty=not allow_empty_baseline,
            )
        )

        if returns_csv is not None:
            _stage_customer_returns(
                conn,
                returns_csv=returns_csv,
                target=returns_stage,
                silver_lit=silver_lit,
                expected_totals=expected_returns,
            )

        distinct_days_row = conn.execute(
            f"SELECT COUNT(DISTINCT order_date) FROM read_parquet({silver_lit})"
        ).fetchone()
        distinct_days = int(distinct_days_row[0]) if distinct_days_row else 0

        forecast_built = False
        if distinct_days >= min_forecasting_days:
            conn.execute(
                f"""
                COPY (
                    SELECT
                        order_date AS date,
                        product_id,
                        CAST(SUM(quantity) AS BIGINT) AS historical_quantity,
                        CAST(SUM(line_revenue) AS BIGINT) AS historical_revenue,
                        {cls_lit} AS data_classification,
                        {silver_id_lit} AS silver_run_id,
                        {bronze_id_lit} AS bronze_batch_id
                    FROM read_parquet({silver_lit})
                    GROUP BY order_date, product_id
                    ORDER BY order_date ASC, product_id ASC
                ) TO {_sql_literal(forecast_stage.as_posix())} (FORMAT PARQUET)
                """
            )
            forecast_built = True

        # Inspect staged datasets & compute checksums before promoting immutable version directory
        staged_metadata: list[tuple[str, int, list[str], str]] = []
        for name, stage_path in (
            ("daily_revenue", daily_stage),
            ("product_performance", product_stage),
            ("category_performance", category_stage),
            ("sales_summary", summary_stage),
            ("branch_summary", branch_summary_stage),
            ("branch_daily_revenue", branch_daily_stage),
            ("branch_product_performance", branch_product_stage),
            *([("customer_returns", returns_stage)] if returns_csv is not None else []),
        ):
            row_count, columns = _describe_parquet(conn, stage_path)
            sha = compute_file_sha256(stage_path)
            staged_metadata.append((name, row_count, columns, sha))

        forecast_meta: tuple[int, list[str], str] | None = None
        if forecast_built:
            f_rows, f_cols = _describe_parquet(conn, forecast_stage)
            forecast_meta = (f_rows, f_cols, compute_file_sha256(forecast_stage))
    finally:
        conn.close()

    try:
        # Promote entire staged directory into an immutable Gold version directory (never mutating shared files).
        os.replace(staging_dir, version_dir)
        promoted_version_dir = True

        version_rel = version_dir.relative_to(paths.lakehouse_dir).as_posix()
        promoted_artifacts: list[GoldDatasetArtifact] = []
        for name, row_count, columns, sha in staged_metadata:
            promoted_artifacts.append(
                GoldDatasetArtifact(
                    dataset_name=name,
                    parquet_relpath=f"{version_rel}/{name}.parquet",
                    row_count=row_count,
                    schema_columns=columns,
                    status="PUBLISHED",
                    sha256=sha,
                )
            )

        if forecast_meta is not None:
            f_rows, f_cols, f_sha = forecast_meta
            promoted_artifacts.append(
                GoldDatasetArtifact(
                    dataset_name="forecasting_dataset",
                    parquet_relpath=f"{version_rel}/forecasting_dataset.parquet",
                    row_count=f_rows,
                    schema_columns=f_cols,
                    status="PUBLISHED",
                    notes=f"Đạt ngưỡng tối thiểu {min_forecasting_days} ngày lịch sử ({distinct_days} ngày).",
                    sha256=f_sha,
                )
            )
        else:
            promoted_artifacts.append(
                GoldDatasetArtifact(
                    dataset_name="forecasting_dataset",
                    parquet_relpath=None,
                    row_count=0,
                    schema_columns=[
                        "date",
                        "product_id",
                        "historical_quantity",
                        "historical_revenue",
                        "data_classification",
                        "silver_run_id",
                        "bronze_batch_id",
                    ],
                    status="SKIPPED_INSUFFICIENT_HISTORY",
                    notes=(
                        f"Chưa tạo vì dữ liệu hiện có {distinct_days} ngày "
                        f"(yêu cầu tối thiểu {min_forecasting_days} ngày)."
                    ),
                    sha256=None,
                )
            )

        fingerprint = _compute_data_fingerprint(
            source_checksum=bronze.source_checksum_sha256,
            classification=bronze.data_classification,
            currency=currency,
            period_start=period_start,
            period_end=period_end,
            total_revenue=rev_int,
            total_orders=orders_int,
            total_quantity=qty_int,
        )

        lineage = LineageRecord(
            manifest_version=2,
            gold_run_id=gold_run_id,
            silver_run_id=silver.silver_run_id,
            bronze_batch_id=bronze.batch_id,
            gold_version_dir_relpath=version_rel,
            silver_valid_parquet_relpath=silver.valid_parquet_relpath,
            silver_rejected_parquet_relpath=silver.rejected_parquet_relpath,
            source_name=bronze.source_name,
            source_checksum_sha256=bronze.source_checksum_sha256,
            data_classification=bronze.data_classification,
            currency=currency,
            period_start=period_start,
            period_end=period_end,
            published_at=now,
            gold_checks_passed=True,
            source_namespace=source_namespace,
            snapshot_id=snapshot_id or gold_run_id,
            snapshot_version=snapshot_version,
            source_origin=source_origin,
            data_fingerprint=fingerprint,
            datasets=promoted_artifacts,
        )

        lineage_json = lineage.model_dump_json(indent=2)
        _atomic_write_text(paths.lineage_dir / f"{gold_run_id}.json", lineage_json)

        def _swap_manifest() -> None:
            nonlocal manifest_swapped
            _atomic_write_text(paths.published_gold_manifest_path, lineage_json)
            manifest_swapped = True

        if pointer_swap_wrapper is not None:
            pointer_swap_wrapper(_swap_manifest, lineage)
        else:
            _swap_manifest()

        logger.info(
            "Gold published: gold_run_id=%s version_dir=%s datasets=%d forecasting=%s",
            lineage.gold_run_id,
            version_rel,
            len(promoted_artifacts),
            "PUBLISHED" if forecast_built else "SKIPPED_INSUFFICIENT_HISTORY",
        )
        return lineage
    except Exception:
        if staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)
        if promoted_version_dir and not manifest_swapped and version_dir.exists():
            shutil.rmtree(version_dir, ignore_errors=True)
        raise
