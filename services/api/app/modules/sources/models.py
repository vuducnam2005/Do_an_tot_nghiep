from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class DataSource(Base):
    """Registered data source or connector scoped by source_namespace and optional org_location."""

    __tablename__ = "data_sources"
    __table_args__ = (
        UniqueConstraint("source_namespace", "name", name="uq_data_sources_ns_name"),
        CheckConstraint(
            "connector_type IN ('MANUAL_FILE', 'REST_API_READ', 'WEBHOOK_INTAKE', "
            "'POSTGRES_READ', 'MYSQL_READ', 'SQLSERVER_READ', "
            "'POS_HTTP_READ', 'ERP_HTTP_READ', 'CDC_EVENT_INTAKE')",
            name="ck_data_sources_connector_type",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'PAUSED', 'ERROR', 'UNCONFIGURED')",
            name="ck_data_sources_status",
        ),
        CheckConstraint(
            "last_sync_status IN ('NEVER_RUN', 'RUNNING', 'SUCCEEDED', 'FAILED')",
            name="ck_data_sources_last_sync_status",
        ),
        CheckConstraint(
            "sync_mode IN ('MANUAL_BATCH', 'BATCH_INCREMENTAL', 'EVENT_DRIVEN_WEBHOOK', 'CDC_EVENT_INTAKE')",
            name="ck_data_sources_sync_mode",
        ),
        CheckConstraint(
            "schema_drift_policy IN ('ALLOW_ADDITIVE', 'WARN_ON_DRIFT', 'BLOCK_ON_BREAKING')",
            name="ck_data_sources_schema_drift_policy",
        ),
        CheckConstraint(
            "sla_target_seconds IS NULL OR (sla_target_seconds >= 60 AND sla_target_seconds <= 604800)",
            name="ck_data_sources_sla_positive",
        ),
        Index("ix_data_sources_ns_updated", "source_namespace", "updated_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(300), nullable=True)
    connector_type: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_profile: Mapped[str | None] = mapped_column(String(48), nullable=True)
    sync_mode: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="BATCH_INCREMENTAL",
        server_default=sa.text("'BATCH_INCREMENTAL'"),
    )
    schema_drift_policy: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="WARN_ON_DRIFT",
        server_default=sa.text("'WARN_ON_DRIFT'"),
    )
    sla_target_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    observed_latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    observed_lag_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_schema_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    schema_drift_blocked: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="ACTIVE",
        server_default=sa.text("'ACTIVE'"),
    )
    data_classification: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="DEMO_SYNTHETIC_DATA",
        server_default=sa.text("'DEMO_SYNTHETIC_DATA'"),
    )
    location_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="SET NULL"),
        nullable=True,
    )
    config_json: Mapped[str] = mapped_column(Text, nullable=False, server_default=sa.text("'{}'"))
    secret_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    secret_mask: Mapped[str | None] = mapped_column(String(48), nullable=True)
    secret_configured: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    cursor_value: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sync_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="NEVER_RUN",
        server_default=sa.text("'NEVER_RUN'"),
    )
    last_error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    total_synced_records: Mapped[int] = mapped_column(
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

    sync_runs: Mapped[list["SourceSyncRun"]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
    )
    webhook_events: Mapped[list["SourceWebhookEvent"]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
    )
    watermarks: Mapped[list["SourceWatermark"]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
    )
    schema_snapshots: Mapped[list["SourceSchemaSnapshot"]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
    )
    cdc_events: Mapped[list["SourceCdcEvent"]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
    )
    dead_letters: Mapped[list["SourceDeadLetterEvent"]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
    )
    reconciliation_runs: Mapped[list["SourceReconciliationRun"]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
    )


class SourceSyncRun(Base):
    """Durable sync run execution audit and monotonic cursor transition record."""

    __tablename__ = "source_sync_runs"
    __table_args__ = (
        CheckConstraint(
            "trigger_type IN ('MANUAL', 'TEST_CONNECTION', 'WEBHOOK', 'SCHEDULED', 'BACKFILL', 'CDC', 'REPLAY', 'DISCOVERY')",
            name="ck_source_sync_runs_trigger",
        ),
        CheckConstraint(
            "status IN ('RUNNING', 'SUCCEEDED', 'FAILED')",
            name="ck_source_sync_runs_status",
        ),
        Index("ix_source_sync_runs_source_started", "source_id", "started_at"),
        Index(
            "uq_source_sync_runs_source_idemp",
            "source_id",
            "idempotency_key",
            unique=True,
            postgresql_where=sa.text("idempotency_key IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("data_sources.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    cursor_before: Mapped[str | None] = mapped_column(String(255), nullable=True)
    cursor_after: Mapped[str | None] = mapped_column(String(255), nullable=True)
    window_start: Mapped[str | None] = mapped_column(String(64), nullable=True)
    window_end: Mapped[str | None] = mapped_column(String(64), nullable=True)
    records_fetched: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    records_committed: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    skipped_duplicates: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_lag_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    late_events_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    schema_drift_detected: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    is_backfill: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    sales_import_batch_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("sales_import_batches.id", ondelete="SET NULL"),
        nullable=True,
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    triggered_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    source: Mapped[DataSource] = relationship(back_populates="sync_runs")


class IntegrationApiKey(Base):
    """Scoped server-hashed machine API keys for webhook/CDC intake and read metadata integrations."""

    __tablename__ = "integration_api_keys"
    __table_args__ = (
        UniqueConstraint("source_namespace", "name", name="uq_integration_api_keys_ns_name"),
        Index("ix_integration_api_keys_ns_active", "source_namespace", "is_active"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(24), nullable=False)
    key_hash_sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    scopes_json: Mapped[str] = mapped_column(Text, nullable=False)
    location_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(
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


class SourceWebhookEvent(Base):
    """Idempotent audit log of HMAC-signed / scoped-key webhook intake events."""

    __tablename__ = "source_webhook_events"
    __table_args__ = (
        UniqueConstraint("source_id", "delivery_id", name="uq_source_webhook_events_delivery"),
        CheckConstraint(
            "status IN ('ACCEPTED', 'COMMITTED', 'DUPLICATE_IGNORED', 'REJECTED')",
            name="ck_source_webhook_events_status",
        ),
        Index("ix_source_webhook_events_source_received", "source_id", "received_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("data_sources.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    delivery_id: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    signature_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    sales_import_batch_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("sales_import_batches.id", ondelete="SET NULL"),
        nullable=True,
    )
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )

    source: Mapped[DataSource] = relationship(back_populates="webhook_events")


class SourceWatermark(Base):
    """Structured monotonic watermark and observed lag state per source stream (CONNECT-71)."""

    __tablename__ = "source_watermarks"
    __table_args__ = (
        UniqueConstraint("source_id", "stream_name", name="uq_source_watermarks_source_stream"),
        CheckConstraint(
            "late_events_total >= 0 AND out_of_order_total >= 0",
            name="ck_source_watermarks_counters_nonneg",
        ),
        Index("ix_source_watermarks_ns_updated", "source_namespace", "updated_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("data_sources.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    stream_name: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
        default="sales_orders",
        server_default=sa.text("'sales_orders'"),
    )
    watermark_column: Mapped[str | None] = mapped_column(String(80), nullable=True)
    watermark_value: Mapped[str | None] = mapped_column(String(255), nullable=True)
    tiebreaker_column: Mapped[str | None] = mapped_column(String(80), nullable=True)
    tiebreaker_value: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_sequence_no: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    last_event_ts: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    observed_lag_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    late_events_total: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    out_of_order_total: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )

    source: Mapped[DataSource] = relationship(back_populates="watermarks")


class SourceSchemaSnapshot(Base):
    """Scoped schema discovery snapshot and drift classification per source stream (CONNECT-71)."""

    __tablename__ = "source_schema_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "source_id",
            "stream_name",
            "schema_version",
            name="uq_source_schema_snapshots_version",
        ),
        CheckConstraint(
            "drift_status IN ('INITIAL', 'UNCHANGED', 'ADDITIVE', 'BREAKING')",
            name="ck_source_schema_snapshots_drift_status",
        ),
        CheckConstraint("schema_version >= 1", name="ck_source_schema_snapshots_ver_pos"),
        Index("ix_source_schema_snapshots_source_detected", "source_id", "detected_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("data_sources.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    stream_name: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
        default="sales_orders",
        server_default=sa.text("'sales_orders'"),
    )
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    fingerprint_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    columns_json: Mapped[str] = mapped_column(Text, nullable=False, server_default=sa.text("'[]'"))
    drift_status: Mapped[str] = mapped_column(String(24), nullable=False)
    drift_summary_json: Mapped[str] = mapped_column(Text, nullable=False, server_default=sa.text("'{}'"))
    acknowledged_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )

    source: Mapped[DataSource] = relationship(back_populates="schema_snapshots")


class SourceCdcEvent(Base):
    """Idempotent Change Data Capture / event intake ledger with ordering and lateness flags (CONNECT-71)."""

    __tablename__ = "source_cdc_events"
    __table_args__ = (
        UniqueConstraint("source_id", "event_id", name="uq_source_cdc_events_source_event"),
        CheckConstraint(
            "operation IN ('INSERT', 'UPDATE', 'UPSERT', 'DELETE', 'SNAPSHOT')",
            name="ck_source_cdc_events_operation",
        ),
        CheckConstraint(
            "status IN ('COMMITTED', 'DUPLICATE_IGNORED', 'QUARANTINED', 'DEAD_LETTERED', 'REPLAYED')",
            name="ck_source_cdc_events_status",
        ),
        Index("ix_source_cdc_events_source_received", "source_id", "received_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("data_sources.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    stream_name: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
        default="sales_orders",
        server_default=sa.text("'sales_orders'"),
    )
    event_id: Mapped[str] = mapped_column(String(128), nullable=False)
    sequence_no: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    operation: Mapped[str] = mapped_column(String(16), nullable=False)
    event_ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    observed_lag_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_late_event: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    is_out_of_order: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    schema_version_label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    sales_import_batch_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("sales_import_batches.id", ondelete="SET NULL"),
        nullable=True,
    )
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)

    source: Mapped[DataSource] = relationship(back_populates="cdc_events")


class SourceDeadLetterEvent(Base):
    """Durable dead-letter queue for failed/conflicted/quarantined sync or CDC records (CONNECT-71)."""

    __tablename__ = "source_dead_letter_events"
    __table_args__ = (
        CheckConstraint(
            "failure_stage IN ('VALIDATION', 'SCHEMA_DRIFT', 'LATE_ARRIVAL', 'CONFLICT', 'TOMBSTONE', 'COMMIT')",
            name="ck_source_dlq_failure_stage",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'REPLAYED', 'DISMISSED')",
            name="ck_source_dlq_status",
        ),
        CheckConstraint("retry_count >= 0", name="ck_source_dlq_retry_nonneg"),
        Index("ix_source_dlq_source_status_created", "source_id", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("data_sources.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    cdc_event_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("source_cdc_events.id", ondelete="SET NULL"),
        nullable=True,
    )
    sync_run_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("source_sync_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    event_key: Mapped[str] = mapped_column(String(128), nullable=False)
    failure_stage: Mapped[str] = mapped_column(String(24), nullable=False)
    error_code: Mapped[str] = mapped_column(String(64), nullable=False)
    error_message: Mapped[str] = mapped_column(String(500), nullable=False)
    sanitized_payload_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=sa.text("'{}'"),
    )
    retry_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="PENDING",
        server_default=sa.text("'PENDING'"),
    )
    resolved_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolved_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    source: Mapped[DataSource] = relationship(back_populates="dead_letters")


class SourceReconciliationRun(Base):
    """Cross-system source vs platform reconciliation check record (CONNECT-71)."""

    __tablename__ = "source_reconciliation_runs"
    __table_args__ = (
        CheckConstraint(
            "reconciliation_status IN ('MATCHED', 'DISCREPANCY_FOUND', 'SOURCE_UNAVAILABLE')",
            name="ck_source_recon_status",
        ),
        CheckConstraint(
            "source_record_count >= 0 AND platform_record_count >= 0 "
            "AND missing_in_platform_count >= 0 AND duplicate_ignored_count >= 0 "
            "AND quarantined_or_dlq_count >= 0",
            name="ck_source_recon_counts_nonneg",
        ),
        Index("ix_source_recon_source_created", "source_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("data_sources.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    window_start: Mapped[str | None] = mapped_column(String(32), nullable=True)
    window_end: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source_record_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    platform_record_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    missing_in_platform_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_ignored_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quarantined_or_dlq_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_total_revenue: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    platform_total_revenue: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    revenue_delta: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    reconciliation_status: Mapped[str] = mapped_column(String(28), nullable=False)
    details_json: Mapped[str] = mapped_column(Text, nullable=False, server_default=sa.text("'{}'"))
    triggered_by_user_id: Mapped[int | None] = mapped_column(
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

    source: Mapped[DataSource] = relationship(back_populates="reconciliation_runs")
