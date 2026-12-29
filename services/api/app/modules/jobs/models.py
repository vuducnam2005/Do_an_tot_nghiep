from __future__ import annotations

from datetime import date, datetime, timezone

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class JobSchedule(Base):
    """Persisted interval schedule for implemented backend capabilities."""

    __tablename__ = "job_schedules"
    __table_args__ = (
        UniqueConstraint("source_namespace", "name", name="uq_job_schedules_ns_name"),
        CheckConstraint(
            "job_type IN ('SOURCE_SYNC', 'REPORT_SNAPSHOT', 'ML_FORECAST_RETRAIN', 'ALERT_EVALUATION')",
            name="ck_job_schedules_type",
        ),
        CheckConstraint("interval_minutes >= 5", name="ck_job_schedules_interval_ge_5"),
        CheckConstraint("max_retries >= 0 AND max_retries <= 10", name="ck_job_schedules_retries"),
        CheckConstraint("retry_backoff_seconds >= 0 AND retry_backoff_seconds <= 3600", name="ck_job_schedules_backoff"),
        CheckConstraint(
            "last_status IN ('NEVER_RUN', 'QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED', 'CANCELLED')",
            name="ck_job_schedules_last_status",
        ),
        Index("ix_job_schedules_due", "is_enabled", "next_run_at"),
        Index("ix_job_schedules_ns_type", "source_namespace", "job_type"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(300), nullable=True)
    job_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    location_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="SET NULL"),
        nullable=True,
    )
    params_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    interval_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    timezone: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="Asia/Ho_Chi_Minh",
        server_default=sa.text("'Asia/Ho_Chi_Minh'"),
    )
    is_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
    )
    max_retries: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    retry_backoff_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=30)

    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="NEVER_RUN",
        server_default=sa.text("'NEVER_RUN'"),
    )
    last_duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    consecutive_failures: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )

    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )

    jobs: Mapped[list["PlatformJob"]] = relationship(back_populates="schedule")


class PlatformJob(Base):
    """Durable leased execution record for source sync, report snapshots, and ML retraining."""

    __tablename__ = "platform_jobs"
    __table_args__ = (
        CheckConstraint(
            "job_type IN ('SOURCE_SYNC', 'REPORT_SNAPSHOT', 'ML_FORECAST_RETRAIN', 'ALERT_EVALUATION', 'STOCK_RECONCILIATION')",
            name="ck_platform_jobs_type",
        ),
        CheckConstraint(
            "trigger_type IN ('MANUAL', 'SCHEDULED')",
            name="ck_platform_jobs_trigger",
        ),
        CheckConstraint(
            "status IN ('QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED', 'CANCELLED')",
            name="ck_platform_jobs_status",
        ),
        CheckConstraint(
            "checkpoint IN ('QUEUED', 'LEASED', 'EXECUTING', 'OUTPUT_READY', 'COMPLETED')",
            name="ck_platform_jobs_checkpoint",
        ),
        CheckConstraint("attempt_count >= 0", name="ck_platform_jobs_attempts"),
        CheckConstraint("max_attempts >= 1 AND max_attempts <= 20", name="ck_platform_jobs_max_attempts"),
        Index(
            "ix_platform_jobs_claim",
            "status",
            "next_retry_at",
            "lease_expires_at",
            "created_at",
        ),
        Index("ix_platform_jobs_ns_created", "source_namespace", "created_at"),
        Index("ix_platform_jobs_schedule_status", "schedule_id", "status"),
        Index(
            "uq_platform_jobs_ns_idemp",
            "source_namespace",
            "idempotency_key",
            unique=True,
            postgresql_where=sa.text("idempotency_key IS NOT NULL AND status != 'CANCELLED'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    schedule_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("job_schedules.id", ondelete="SET NULL"),
        nullable=True,
    )
    job_type: Mapped[str] = mapped_column(String(32), nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(16), nullable=False, default="MANUAL")
    target_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    location_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="SET NULL"),
        nullable=True,
    )
    params_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    status: Mapped[str] = mapped_column(String(24), nullable=False, default="QUEUED")
    checkpoint: Mapped[str] = mapped_column(String(24), nullable=False, default="QUEUED")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)

    worker_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lease_token: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True)
    result_summary_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    artifact_relpath: Mapped[str | None] = mapped_column(String(255), nullable=True)
    artifact_filename: Mapped[str | None] = mapped_column(String(160), nullable=True)
    artifact_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)

    requested_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )

    schedule: Mapped[JobSchedule | None] = relationship(back_populates="jobs")


class NamespaceIngestionPolicy(Base):
    """Per-namespace late-arrival watermark and controlled reopen policy."""

    __tablename__ = "namespace_ingestion_policies"
    __table_args__ = (
        UniqueConstraint("source_namespace", name="uq_ns_ingestion_policy_ns"),
        CheckConstraint(
            "late_arrival_lookback_days >= 0 AND late_arrival_lookback_days <= 365",
            name="ck_ns_ingestion_policy_lookback",
        ),
        CheckConstraint(
            "late_arrival_action IN ('ACCEPT_AND_REPUBLISH', 'REQUIRE_REOPEN', 'REJECT_LATE')",
            name="ck_ns_ingestion_policy_action",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    watermark_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    late_arrival_lookback_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=7,
        server_default=sa.text("7"),
    )
    late_arrival_action: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="ACCEPT_AND_REPUBLISH",
        server_default=sa.text("'ACCEPT_AND_REPUBLISH'"),
    )
    reopen_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    reopen_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    reopen_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reopen_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    reopened_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class IngestionReopenEvent(Base):
    """Immutable audit log of late-arrival detections, policy updates, and reopen windows."""

    __tablename__ = "ingestion_reopen_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('POLICY_UPDATED', 'WINDOW_REOPENED', 'LATE_ARRIVAL_ACCEPTED', 'LATE_ARRIVAL_BLOCKED')",
            name="ck_ingestion_reopen_events_type",
        ),
        Index("ix_ingestion_reopen_events_ns_created", "source_namespace", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    min_order_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    max_order_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    watermark_before: Mapped[date | None] = mapped_column(Date, nullable=True)
    watermark_after: Mapped[date | None] = mapped_column(Date, nullable=True)
    late_days_behind: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_ref: Mapped[str | None] = mapped_column(String(160), nullable=True)
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    actor_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
