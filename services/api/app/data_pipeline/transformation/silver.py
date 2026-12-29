from __future__ import annotations

import logging
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.schemas import (
    BronzeBatchMetadata,
    DataQualityReport,
    RejectedRecord,
    SilverTransformResult,
)
from app.data_pipeline.validation.rules import (
    SILVER_ASSUMPTIONS,
    CleanSalesRow,
    validate_and_clean_bronze_csv,
)

logger = logging.getLogger(__name__)

SILVER_VALID_SCHEMA = pa.schema(
    [
        ("transaction_id", pa.string()),
        ("order_id", pa.string()),
        ("order_date", pa.date32()),
        ("product_id", pa.string()),
        ("product_name", pa.string()),
        ("category", pa.string()),
        ("channel", pa.string()),
        ("currency", pa.string()),
        ("quantity", pa.int64()),
        ("unit_price", pa.decimal128(18, 2)),
        ("line_revenue", pa.int64()),
        ("bronze_batch_id", pa.string()),
        ("data_classification", pa.string()),
        ("source_row_number", pa.int64()),
        ("location_id", pa.string()),
        ("location_code", pa.string()),
        ("location_name", pa.string()),
        ("unit_cost", pa.decimal128(18, 2)),
        ("line_cogs", pa.int64()),
        ("line_gross_profit", pa.int64()),
        ("cost_basis_source", pa.string()),
    ]
)

SILVER_REJECTED_SCHEMA = pa.schema(
    [
        ("row_number", pa.int64()),
        ("error_code", pa.string()),
        ("error_reason", pa.string()),
        ("raw_order_id", pa.string()),
        ("raw_product_id", pa.string()),
        ("raw_payload_json", pa.string()),
    ]
)


def _atomic_write_text(target: Path, content: str) -> None:
    tmp_path = target.with_name(f".{target.name}.{secrets.token_hex(4)}.tmp")
    with tmp_path.open("w", encoding="utf-8") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_path, target)


def _write_valid_parquet(rows: list[CleanSalesRow], target: Path) -> None:
    payload = {
        "transaction_id": [row.transaction_id for row in rows],
        "order_id": [row.order_id for row in rows],
        "order_date": [row.order_date for row in rows],
        "product_id": [row.product_id for row in rows],
        "product_name": [row.product_name for row in rows],
        "category": [row.category for row in rows],
        "channel": [row.channel for row in rows],
        "currency": [row.currency for row in rows],
        "quantity": [row.quantity for row in rows],
        "unit_price": [row.unit_price for row in rows],
        "line_revenue": [row.line_revenue for row in rows],
        "bronze_batch_id": [row.bronze_batch_id for row in rows],
        "data_classification": [row.data_classification for row in rows],
        "source_row_number": [row.source_row_number for row in rows],
        "location_id": [row.location_id for row in rows],
        "location_code": [row.location_code for row in rows],
        "location_name": [row.location_name for row in rows],
        "unit_cost": [row.unit_cost for row in rows],
        "line_cogs": [row.line_cogs for row in rows],
        "line_gross_profit": [row.line_gross_profit for row in rows],
        "cost_basis_source": [row.cost_basis_source for row in rows],
    }
    table = pa.Table.from_pydict(payload, schema=SILVER_VALID_SCHEMA)
    tmp_path = target.with_suffix(".parquet.tmp")
    pq.write_table(table, tmp_path)
    os.replace(tmp_path, target)


def _write_rejected_parquet(rows: list[RejectedRecord], target: Path) -> None:
    payload = {
        "row_number": [row.row_number for row in rows],
        "error_code": [row.error_code for row in rows],
        "error_reason": [row.error_reason for row in rows],
        "raw_order_id": [row.raw_order_id for row in rows],
        "raw_product_id": [row.raw_product_id for row in rows],
        "raw_payload_json": [row.raw_payload_json for row in rows],
    }
    table = pa.Table.from_pydict(payload, schema=SILVER_REJECTED_SCHEMA)
    tmp_path = target.with_suffix(".parquet.tmp")
    pq.write_table(table, tmp_path)
    os.replace(tmp_path, target)


def transform_bronze_to_silver(
    bronze: BronzeBatchMetadata,
    paths: PipelinePaths,
    max_rejection_rate: float = 0.5,
    *,
    allow_empty_baseline: bool = False,
) -> SilverTransformResult:
    """Validate Bronze raw CSV, write Silver valid/rejected Parquet, and emit quality report."""
    paths.ensure_directories()

    raw_csv_path = paths.lakehouse_dir / bronze.raw_file_relpath
    if not raw_csv_path.is_file():
        raise FileNotFoundError(
            f"Không tìm thấy dữ liệu Bronze cho batch {bronze.batch_id}"
        )

    now = datetime.now(timezone.utc)
    silver_run_id = f"silver_{now.strftime('%Y%m%dT%H%M%S%fZ')}_{bronze.batch_id[-8:]}"
    silver_batch_dir = paths.silver_sales_dir / f"batch={bronze.batch_id}"
    silver_batch_dir.mkdir(parents=True, exist_ok=True)

    outcome = validate_and_clean_bronze_csv(
        raw_csv_path=raw_csv_path,
        bronze_batch_id=bronze.batch_id,
        data_classification=bronze.data_classification,
    )

    valid_path = silver_batch_dir / "valid_sales.parquet"
    rejected_path = silver_batch_dir / "rejected_records.parquet"
    _write_valid_parquet(outcome.valid_rows, valid_path)
    _write_rejected_parquet(outcome.rejected_rows, rejected_path)

    valid_count = len(outcome.valid_rows)
    rejected_count = len(outcome.rejected_rows)
    input_count = outcome.input_row_count
    rejection_rate = (
        round(rejected_count / input_count, 4) if input_count > 0 else 0.0
    )

    error_breakdown = dict(outcome.error_breakdown)
    failure_reason: str | None = None
    if outcome.missing_columns:
        failure_reason = (
            "Thiếu cột bắt buộc trong tệp nguồn: "
            + ", ".join(outcome.missing_columns)
        )
    elif input_count == 0 and not allow_empty_baseline:
        failure_reason = "Tệp nguồn không có dòng dữ liệu nào."
    elif valid_count == 0 and not allow_empty_baseline:
        failure_reason = "Toàn bộ bản ghi không vượt qua bước kiểm tra hợp lệ Silver."
    elif len(outcome.currencies_detected) > 1:
        error_breakdown["MIXED_CURRENCY_WITHOUT_FX_RATE"] = len(
            outcome.currencies_detected
        )
        failure_reason = (
            "Tập dữ liệu chứa nhiều đơn vị tiền tệ khác nhau ("
            + ", ".join(outcome.currencies_detected)
            + "); không tự động quy đổi khi chưa có tỷ giá chính thức."
        )
    elif rejection_rate > max_rejection_rate:
        failure_reason = (
            f"Tỷ lệ bản ghi lỗi ({rejection_rate:.2%}) vượt ngưỡng cho phép "
            f"({max_rejection_rate:.2%})."
        )

    currencies_detected = (
        ["VND"]
        if (allow_empty_baseline and input_count == 0 and not outcome.currencies_detected)
        else outcome.currencies_detected
    )

    quality_report = DataQualityReport(
        batch_id=bronze.batch_id,
        silver_run_id=silver_run_id,
        source_name=bronze.source_name,
        source_checksum_sha256=bronze.source_checksum_sha256,
        data_classification=bronze.data_classification,
        checked_at=now,
        input_row_count=input_count,
        valid_row_count=valid_count,
        rejected_row_count=rejected_count,
        rejection_rate=rejection_rate,
        warning_count=sum(outcome.warning_breakdown.values()),
        error_breakdown=error_breakdown,
        warning_breakdown=outcome.warning_breakdown,
        currencies_detected=currencies_detected,
        excluded_cancelled_count=outcome.excluded_cancelled_count,
        assumptions_applied=list(SILVER_ASSUMPTIONS),
        quality_gate_passed=failure_reason is None,
        failure_reason=failure_reason,
    )

    report_path = paths.quality_dir / f"{bronze.batch_id}_quality_report.json"
    report_json = quality_report.model_dump_json(indent=2)
    _atomic_write_text(report_path, report_json)
    _atomic_write_text(paths.latest_quality_report_path, report_json)

    logger.info(
        "Silver completed: batch_id=%s valid=%d rejected=%d passed=%s",
        bronze.batch_id,
        valid_count,
        rejected_count,
        quality_report.quality_gate_passed,
    )

    return SilverTransformResult(
        silver_run_id=silver_run_id,
        bronze_batch_id=bronze.batch_id,
        valid_parquet_relpath=valid_path.relative_to(paths.lakehouse_dir).as_posix(),
        rejected_parquet_relpath=rejected_path.relative_to(paths.lakehouse_dir).as_posix(),
        quality_report_relpath=report_path.relative_to(paths.quality_dir.parent).as_posix(),
        quality_report=quality_report,
    )
