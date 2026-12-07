from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

DataClassification = Literal[
    "REAL_DATA",
    "DEMO_SYNTHETIC_DATA",
    "EXTERNAL_RESEARCH_DATA",
]


class BronzeBatchMetadata(BaseModel):
    """Immutable metadata describing a Bronze raw ingestion batch."""

    batch_id: str
    source_name: str
    source_format: Literal["csv"] = "csv"
    data_classification: DataClassification
    source_checksum_sha256: str
    input_row_count: int = Field(ge=0)
    ingested_at: datetime
    status: Literal["INGESTED", "REUSED_EXISTING_BATCH"]
    raw_file_relpath: str


class RejectedRecord(BaseModel):
    """Quarantined source record that failed Silver validation."""

    row_number: int = Field(ge=2)
    error_code: str
    error_reason: str
    raw_order_id: str | None = None
    raw_product_id: str | None = None
    raw_payload_json: str


class DataQualityReport(BaseModel):
    """Data quality metrics and audit summary produced during Silver validation."""

    batch_id: str
    silver_run_id: str
    source_name: str
    source_checksum_sha256: str
    data_classification: DataClassification
    checked_at: datetime
    input_row_count: int = Field(ge=0)
    valid_row_count: int = Field(ge=0)
    rejected_row_count: int = Field(ge=0)
    rejection_rate: float = Field(ge=0.0, le=1.0)
    warning_count: int = Field(ge=0)
    error_breakdown: dict[str, int]
    warning_breakdown: dict[str, int]
    currencies_detected: list[str] = Field(default_factory=list)
    excluded_cancelled_count: int = Field(default=0, ge=0)
    assumptions_applied: list[str]
    quality_gate_passed: bool
    failure_reason: str | None = None


class SilverTransformResult(BaseModel):
    """Output artifact pointers and quality report for a Silver run."""

    silver_run_id: str
    bronze_batch_id: str
    valid_parquet_relpath: str
    rejected_parquet_relpath: str
    quality_report_relpath: str
    quality_report: DataQualityReport


class GoldDatasetArtifact(BaseModel):
    """Metadata for a single Gold Parquet dataset."""

    dataset_name: str
    parquet_relpath: str | None = None
    row_count: int = Field(ge=0)
    schema_columns: list[str]
    status: Literal["PUBLISHED", "SKIPPED_INSUFFICIENT_HISTORY"]
    notes: str | None = None
    sha256: str | None = None


class LineageRecord(BaseModel):
    """End-to-end lineage tying Gold outputs back to Silver and Bronze source batch."""

    manifest_version: int = 1
    gold_run_id: str
    silver_run_id: str
    bronze_batch_id: str
    gold_version_dir_relpath: str | None = None
    silver_valid_parquet_relpath: str | None = None
    silver_rejected_parquet_relpath: str | None = None
    source_name: str
    source_checksum_sha256: str
    data_classification: DataClassification
    currency: str = "VND"
    period_start: date | None = None
    period_end: date | None = None
    published_at: datetime
    gold_checks_passed: bool
    source_namespace: str | None = None
    snapshot_id: str | None = None
    snapshot_version: int | None = None
    source_origin: str | None = None
    data_fingerprint: str | None = None
    datasets: list[GoldDatasetArtifact]


class PipelineRunResult(BaseModel):
    """Overall batch execution result for CLI, tests, and observability."""

    status: Literal["SUCCEEDED", "FAILED"]
    bronze: BronzeBatchMetadata
    silver: SilverTransformResult
    lineage: LineageRecord | None = None
    error_message: str | None = None
