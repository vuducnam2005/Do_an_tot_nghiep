from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.analytics.reports_schemas import (
    ReportExportFormat,
    ReportType,
    VALID_REPORT_TYPES,
)

ScheduleJobType = Literal[
    "SOURCE_SYNC",
    "REPORT_SNAPSHOT",
    "ML_FORECAST_RETRAIN",
    "ALERT_EVALUATION",
]
# The worker starts this one itself every day, so it can be run now but not put on a schedule.
PlatformJobType = Literal[ScheduleJobType, "STOCK_RECONCILIATION"]
UnifiedTaskCategory = Literal[PlatformJobType, "SALES_IMPORT_PUBLISH"]
JobStatus = Literal["QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "CANCELLED"]
JobCheckpoint = Literal["QUEUED", "LEASED", "EXECUTING", "OUTPUT_READY", "COMPLETED"]
ScheduleLastStatus = Literal["NEVER_RUN", "QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "CANCELLED"]
LateArrivalAction = Literal["ACCEPT_AND_REPUBLISH", "REQUIRE_REOPEN", "REJECT_LATE"]
ReopenEventType = Literal[
    "POLICY_UPDATED",
    "WINDOW_REOPENED",
    "LATE_ARRIVAL_ACCEPTED",
    "LATE_ARRIVAL_BLOCKED",
]


class CreateScheduleRequest(BaseModel):
    """Create a recurring schedule for a backed backend capability."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=300)
    job_type: ScheduleJobType
    target_ref: str | None = Field(default=None, max_length=120)
    location_public_id: str | None = Field(default=None, max_length=32)
    interval_minutes: int = Field(default=15, ge=5, le=10080)
    is_enabled: bool = True
    max_retries: int = Field(default=2, ge=0, le=10)
    retry_backoff_seconds: int = Field(default=30, ge=0, le=3600)
    report_type: ReportType | None = None
    export_format: ReportExportFormat = "csv"

    @model_validator(mode="after")
    def validate_target_for_job_type(self) -> "CreateScheduleRequest":
        if self.job_type == "SOURCE_SYNC" and (not self.target_ref or not self.target_ref.strip()):
            raise ValueError("Lịch đồng bộ nguồn cần chọn mã nguồn kết nối ngoài.")
        if self.job_type == "REPORT_SNAPSHOT":
            ref = self.report_type or self.target_ref
            if ref not in VALID_REPORT_TYPES:
                raise ValueError("Lịch chụp báo cáo cần chỉ rõ loại báo cáo hợp lệ.")
        return self


class UpdateScheduleRequest(BaseModel):
    """Update interval, active status, retries, or description of an existing schedule."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=300)
    interval_minutes: int | None = Field(default=None, ge=5, le=10080)
    is_enabled: bool | None = None
    max_retries: int | None = Field(default=None, ge=0, le=10)
    retry_backoff_seconds: int | None = Field(default=None, ge=0, le=3600)


class JobScheduleItem(BaseModel):
    schedule_id: str
    name: str
    description: str | None = None
    job_type: ScheduleJobType
    target_ref: str | None = None
    target_label: str | None = None
    location_public_id: str | None = None
    location_name: str | None = None
    interval_minutes: int
    timezone: str
    is_enabled: bool
    max_retries: int
    retry_backoff_seconds: int
    next_run_at: datetime | None = None
    last_run_at: datetime | None = None
    last_success_at: datetime | None = None
    last_status: ScheduleLastStatus
    last_duration_ms: int | None = None
    last_error_code: str | None = None
    last_error_message: str | None = None
    consecutive_failures: int
    created_by_username: str | None = None
    created_at: datetime
    updated_at: datetime


class EnqueueJobRequest(BaseModel):
    """Queue an asynchronous platform job immediately without blocking the HTTP request."""

    model_config = ConfigDict(extra="forbid")

    job_type: PlatformJobType
    target_ref: str | None = Field(default=None, max_length=120)
    location_public_id: str | None = Field(default=None, max_length=32)
    report_type: ReportType | None = None
    export_format: ReportExportFormat = "csv"
    max_attempts: int = Field(default=3, ge=1, le=10)
    idempotency_key: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def validate_payload(self) -> "EnqueueJobRequest":
        if self.job_type == "SOURCE_SYNC" and (not self.target_ref or not self.target_ref.strip()):
            raise ValueError("Tác vụ đồng bộ nguồn cần chọn mã nguồn kết nối ngoài.")
        if self.job_type == "REPORT_SNAPSHOT":
            ref = self.report_type or self.target_ref
            if ref not in VALID_REPORT_TYPES:
                raise ValueError("Tác vụ xuất ảnh báo cáo cần loại báo cáo hợp lệ.")
        return self


class PlatformJobItem(BaseModel):
    job_id: str
    job_type: PlatformJobType
    trigger_type: Literal["MANUAL", "SCHEDULED"]
    target_ref: str | None = None
    schedule_id: str | None = None
    schedule_name: str | None = None
    location_public_id: str | None = None
    location_name: str | None = None
    status: JobStatus
    checkpoint: JobCheckpoint
    attempt_count: int
    max_attempts: int
    duration_ms: int | None = None
    summary: dict[str, Any] | None = None
    has_artifact: bool
    artifact_filename: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    requested_by_username: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None


class UnifiedTaskItem(BaseModel):
    """Unified control-center view spanning PlatformJob and durable SalesImportJob rows."""

    task_id: str
    task_source: Literal["PLATFORM", "SALES_IMPORT"]
    job_type: UnifiedTaskCategory
    trigger_type: str
    title: str
    target_ref: str | None = None
    schedule_id: str | None = None
    schedule_name: str | None = None
    batch_id: str | None = None
    batch_group_id: str | None = None
    location_public_id: str | None = None
    location_name: str | None = None
    status: JobStatus
    checkpoint: str
    attempt_count: int
    max_attempts: int
    duration_ms: int | None = None
    summary: dict[str, Any] | None = None
    has_artifact: bool
    artifact_filename: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    requested_by_username: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    can_retry: bool
    can_cancel: bool


class MultiFileQueueGroupItem(BaseModel):
    batch_group_id: str
    total_files: int
    queued_count: int
    running_count: int
    succeeded_count: int
    failed_count: int
    cancelled_count: int
    total_orders_committed: int
    latest_snapshot_watermark: int | None = None
    filenames: list[str]
    created_at: datetime


class UpdateIngestionPolicyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    late_arrival_lookback_days: int = Field(ge=0, le=365)
    late_arrival_action: LateArrivalAction
    reason: str | None = Field(default=None, max_length=300)


class ReopenWatermarkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reopen_start_date: date
    reopen_end_date: date | None = None
    duration_hours: int = Field(default=24, ge=1, le=168)
    reason: str = Field(min_length=4, max_length=300)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 4:
            raise ValueError("Cần nêu rõ lý do mở khóa tiếp nhận dữ liệu kỳ cũ.")
        return cleaned

    @model_validator(mode="after")
    def check_date_bounds(self) -> "ReopenWatermarkRequest":
        if self.reopen_end_date is not None and self.reopen_start_date > self.reopen_end_date:
            raise ValueError("Ngày bắt đầu mở khóa phải nhỏ hơn hoặc bằng ngày kết thúc.")
        return self


class IngestionPolicyPublic(BaseModel):
    policy_id: str
    source_namespace: str
    watermark_date: date | None = None
    late_arrival_lookback_days: int
    late_arrival_action: LateArrivalAction
    reopen_window_active: bool
    reopen_start_date: date | None = None
    reopen_end_date: date | None = None
    reopen_expires_at: datetime | None = None
    reopen_reason: str | None = None
    updated_at: datetime


class ReopenEventItem(BaseModel):
    event_id: str
    event_type: ReopenEventType
    min_order_date: date | None = None
    max_order_date: date | None = None
    watermark_before: date | None = None
    watermark_after: date | None = None
    late_days_behind: int | None = None
    source_ref: str | None = None
    reason: str
    actor_username: str | None = None
    created_at: datetime


class CapabilityItem(BaseModel):
    job_type: UnifiedTaskCategory
    title: str
    schedulable: bool
    available: bool
    reason_if_unavailable: str | None = None


class DomainFreshnessSummary(BaseModel):
    gold_published_at: datetime | None = None
    gold_snapshot_id: str | None = None
    gold_version: int | None = None
    forecast_generated_at: datetime | None = None
    forecast_status: str | None = None
    forecast_model_id: str | None = None
    source_last_sync_at: datetime | None = None
    source_last_sync_status: str | None = None
    active_schedule_count: int
    active_15m_sync_schedule: bool
    sync_schedule_interval_minutes: int | None = None
    next_scheduled_run_at: datetime | None = None
    queued_jobs_count: int
    running_jobs_count: int
    failed_jobs_count: int
    last_job_duration_ms: int | None = None


class JobsOverviewResponse(BaseModel):
    schedules: list[JobScheduleItem]
    tasks: list[UnifiedTaskItem]
    multi_file_queues: list[MultiFileQueueGroupItem]
    policy: IngestionPolicyPublic
    reopen_events: list[ReopenEventItem]
    freshness: DomainFreshnessSummary
    capabilities: list[CapabilityItem]
