"""Extend data_sources/source_sync_runs and create CONNECT-71 3NF tables: source_watermarks, source_schema_snapshots, source_cdc_events, source_dead_letter_events, source_reconciliation_runs."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261127_0042"
down_revision = "20261127_0041"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Extend data_sources connector_type constraint and governance/latency columns
    op.drop_constraint("ck_data_sources_connector_type", "data_sources", type_="check")
    op.create_check_constraint(
        "ck_data_sources_connector_type",
        "data_sources",
        "connector_type IN ('MANUAL_FILE', 'REST_API_READ', 'WEBHOOK_INTAKE', "
        "'POSTGRES_READ', 'MYSQL_READ', 'SQLSERVER_READ', "
        "'POS_HTTP_READ', 'ERP_HTTP_READ', 'CDC_EVENT_INTAKE')",
    )

    op.add_column(
        "data_sources",
        sa.Column(
            "provider_profile",
            sa.String(length=48),
            nullable=True,
        ),
    )
    op.add_column(
        "data_sources",
        sa.Column(
            "sync_mode",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'BATCH_INCREMENTAL'"),
        ),
    )
    op.add_column(
        "data_sources",
        sa.Column(
            "schema_drift_policy",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'WARN_ON_DRIFT'"),
        ),
    )
    op.add_column(
        "data_sources",
        sa.Column("sla_target_seconds", sa.Integer(), nullable=True),
    )
    op.add_column(
        "data_sources",
        sa.Column("observed_latency_ms", sa.Integer(), nullable=True),
    )
    op.add_column(
        "data_sources",
        sa.Column("observed_lag_seconds", sa.Integer(), nullable=True),
    )
    op.add_column(
        "data_sources",
        sa.Column("last_schema_fingerprint", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "data_sources",
        sa.Column(
            "schema_drift_blocked",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.create_check_constraint(
        "ck_data_sources_sync_mode",
        "data_sources",
        "sync_mode IN ('MANUAL_BATCH', 'BATCH_INCREMENTAL', 'EVENT_DRIVEN_WEBHOOK', 'CDC_EVENT_INTAKE')",
    )
    op.create_check_constraint(
        "ck_data_sources_schema_drift_policy",
        "data_sources",
        "schema_drift_policy IN ('ALLOW_ADDITIVE', 'WARN_ON_DRIFT', 'BLOCK_ON_BREAKING')",
    )
    op.create_check_constraint(
        "ck_data_sources_sla_positive",
        "data_sources",
        "sla_target_seconds IS NULL OR (sla_target_seconds >= 60 AND sla_target_seconds <= 604800)",
    )

    # 2. Extend source_sync_runs trigger types and observed latency/backfill/drift telemetry
    op.drop_constraint("ck_source_sync_runs_trigger", "source_sync_runs", type_="check")
    op.create_check_constraint(
        "ck_source_sync_runs_trigger",
        "source_sync_runs",
        "trigger_type IN ('MANUAL', 'TEST_CONNECTION', 'WEBHOOK', 'SCHEDULED', 'BACKFILL', 'CDC', 'REPLAY', 'DISCOVERY')",
    )
    op.add_column(
        "source_sync_runs",
        sa.Column("duration_ms", sa.Integer(), nullable=True),
    )
    op.add_column(
        "source_sync_runs",
        sa.Column("source_lag_seconds", sa.Integer(), nullable=True),
    )
    op.add_column(
        "source_sync_runs",
        sa.Column(
            "late_events_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.add_column(
        "source_sync_runs",
        sa.Column(
            "schema_drift_detected",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "source_sync_runs",
        sa.Column(
            "is_backfill",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )

    # 3. source_watermarks (monotonic per-source stream watermark & lag tracking)
    op.create_table(
        "source_watermarks",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "source_id",
            sa.BigInteger(),
            sa.ForeignKey("data_sources.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "stream_name",
            sa.String(length=80),
            nullable=False,
            server_default=sa.text("'sales_orders'"),
        ),
        sa.Column("watermark_column", sa.String(length=80), nullable=True),
        sa.Column("watermark_value", sa.String(length=255), nullable=True),
        sa.Column("tiebreaker_column", sa.String(length=80), nullable=True),
        sa.Column("tiebreaker_value", sa.String(length=255), nullable=True),
        sa.Column("last_sequence_no", sa.BigInteger(), nullable=True),
        sa.Column("last_event_ts", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_committed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("observed_lag_seconds", sa.Integer(), nullable=True),
        sa.Column(
            "late_events_total",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "out_of_order_total",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("source_id", "stream_name", name="uq_source_watermarks_source_stream"),
        sa.CheckConstraint(
            "late_events_total >= 0 AND out_of_order_total >= 0",
            name="ck_source_watermarks_counters_nonneg",
        ),
    )
    op.create_index("ix_source_watermarks_ns_updated", "source_watermarks", ["source_namespace", "updated_at"])

    # 4. source_schema_snapshots (scoped discovery & schema drift history)
    op.create_table(
        "source_schema_snapshots",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "source_id",
            sa.BigInteger(),
            sa.ForeignKey("data_sources.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "stream_name",
            sa.String(length=80),
            nullable=False,
            server_default=sa.text("'sales_orders'"),
        ),
        sa.Column("schema_version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("fingerprint_sha256", sa.String(length=64), nullable=False),
        sa.Column("columns_json", sa.Text(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("drift_status", sa.String(length=24), nullable=False),
        sa.Column("drift_summary_json", sa.Text(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column(
            "acknowledged_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "detected_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "source_id",
            "stream_name",
            "schema_version",
            name="uq_source_schema_snapshots_version",
        ),
        sa.CheckConstraint(
            "drift_status IN ('INITIAL', 'UNCHANGED', 'ADDITIVE', 'BREAKING')",
            name="ck_source_schema_snapshots_drift_status",
        ),
        sa.CheckConstraint("schema_version >= 1", name="ck_source_schema_snapshots_ver_pos"),
    )
    op.create_index(
        "ix_source_schema_snapshots_source_detected",
        "source_schema_snapshots",
        ["source_id", "detected_at"],
    )

    # 5. source_cdc_events (idempotent CDC/event intake audit log with ordering/late metadata)
    op.create_table(
        "source_cdc_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "source_id",
            sa.BigInteger(),
            sa.ForeignKey("data_sources.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "stream_name",
            sa.String(length=80),
            nullable=False,
            server_default=sa.text("'sales_orders'"),
        ),
        sa.Column("event_id", sa.String(length=128), nullable=False),
        sa.Column("sequence_no", sa.BigInteger(), nullable=True),
        sa.Column("operation", sa.String(length=16), nullable=False),
        sa.Column("event_ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("observed_lag_seconds", sa.Integer(), nullable=True),
        sa.Column(
            "is_late_event",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "is_out_of_order",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("schema_version_label", sa.String(length=64), nullable=True),
        sa.Column("payload_sha256", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column(
            "sales_import_batch_id",
            sa.BigInteger(),
            sa.ForeignKey("sales_import_batches.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.UniqueConstraint("source_id", "event_id", name="uq_source_cdc_events_source_event"),
        sa.CheckConstraint(
            "operation IN ('INSERT', 'UPDATE', 'UPSERT', 'DELETE', 'SNAPSHOT')",
            name="ck_source_cdc_events_operation",
        ),
        sa.CheckConstraint(
            "status IN ('COMMITTED', 'DUPLICATE_IGNORED', 'QUARANTINED', 'DEAD_LETTERED', 'REPLAYED')",
            name="ck_source_cdc_events_status",
        ),
    )
    op.create_index(
        "ix_source_cdc_events_source_received",
        "source_cdc_events",
        ["source_id", "received_at"],
    )

    # 6. source_dead_letter_events (durable recovery/replay queue)
    op.create_table(
        "source_dead_letter_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "source_id",
            sa.BigInteger(),
            sa.ForeignKey("data_sources.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "cdc_event_id",
            sa.BigInteger(),
            sa.ForeignKey("source_cdc_events.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "sync_run_id",
            sa.BigInteger(),
            sa.ForeignKey("source_sync_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("event_key", sa.String(length=128), nullable=False),
        sa.Column("failure_stage", sa.String(length=24), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=False),
        sa.Column("error_message", sa.String(length=500), nullable=False),
        sa.Column(
            "sanitized_payload_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
        sa.Column(
            "retry_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'PENDING'"),
        ),
        sa.Column(
            "resolved_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("resolved_note", sa.String(length=300), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "failure_stage IN ('VALIDATION', 'SCHEMA_DRIFT', 'LATE_ARRIVAL', 'CONFLICT', 'TOMBSTONE', 'COMMIT')",
            name="ck_source_dlq_failure_stage",
        ),
        sa.CheckConstraint(
            "status IN ('PENDING', 'REPLAYED', 'DISMISSED')",
            name="ck_source_dlq_status",
        ),
        sa.CheckConstraint("retry_count >= 0", name="ck_source_dlq_retry_nonneg"),
    )
    op.create_index(
        "ix_source_dlq_source_status_created",
        "source_dead_letter_events",
        ["source_id", "status", "created_at"],
    )

    # 7. source_reconciliation_runs (cross-system source vs platform reconciliation)
    op.create_table(
        "source_reconciliation_runs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "source_id",
            sa.BigInteger(),
            sa.ForeignKey("data_sources.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("window_start", sa.String(length=32), nullable=True),
        sa.Column("window_end", sa.String(length=32), nullable=True),
        sa.Column("source_record_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("platform_record_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("missing_in_platform_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("duplicate_ignored_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("quarantined_or_dlq_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("source_total_revenue", sa.Numeric(18, 2), nullable=True),
        sa.Column("platform_total_revenue", sa.Numeric(18, 2), nullable=True),
        sa.Column("revenue_delta", sa.Numeric(18, 2), nullable=True),
        sa.Column("reconciliation_status", sa.String(length=28), nullable=False),
        sa.Column("details_json", sa.Text(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column(
            "triggered_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "reconciliation_status IN ('MATCHED', 'DISCREPANCY_FOUND', 'SOURCE_UNAVAILABLE')",
            name="ck_source_recon_status",
        ),
        sa.CheckConstraint(
            "source_record_count >= 0 AND platform_record_count >= 0 "
            "AND missing_in_platform_count >= 0 AND duplicate_ignored_count >= 0 "
            "AND quarantined_or_dlq_count >= 0",
            name="ck_source_recon_counts_nonneg",
        ),
    )
    op.create_index(
        "ix_source_recon_source_created",
        "source_reconciliation_runs",
        ["source_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_source_recon_source_created", table_name="source_reconciliation_runs")
    op.drop_table("source_reconciliation_runs")

    op.drop_index("ix_source_dlq_source_status_created", table_name="source_dead_letter_events")
    op.drop_table("source_dead_letter_events")

    op.drop_index("ix_source_cdc_events_source_received", table_name="source_cdc_events")
    op.drop_table("source_cdc_events")

    op.drop_index("ix_source_schema_snapshots_source_detected", table_name="source_schema_snapshots")
    op.drop_table("source_schema_snapshots")

    op.drop_index("ix_source_watermarks_ns_updated", table_name="source_watermarks")
    op.drop_table("source_watermarks")

    op.drop_column("source_sync_runs", "is_backfill")
    op.drop_column("source_sync_runs", "schema_drift_detected")
    op.drop_column("source_sync_runs", "late_events_count")
    op.drop_column("source_sync_runs", "source_lag_seconds")
    op.drop_column("source_sync_runs", "duration_ms")
    op.drop_constraint("ck_source_sync_runs_trigger", "source_sync_runs", type_="check")
    op.create_check_constraint(
        "ck_source_sync_runs_trigger",
        "source_sync_runs",
        "trigger_type IN ('MANUAL', 'TEST_CONNECTION', 'WEBHOOK', 'SCHEDULED')",
    )

    op.drop_constraint("ck_data_sources_sla_positive", "data_sources", type_="check")
    op.drop_constraint("ck_data_sources_schema_drift_policy", "data_sources", type_="check")
    op.drop_constraint("ck_data_sources_sync_mode", "data_sources", type_="check")
    op.drop_column("data_sources", "schema_drift_blocked")
    op.drop_column("data_sources", "last_schema_fingerprint")
    op.drop_column("data_sources", "observed_lag_seconds")
    op.drop_column("data_sources", "observed_latency_ms")
    op.drop_column("data_sources", "sla_target_seconds")
    op.drop_column("data_sources", "schema_drift_policy")
    op.drop_column("data_sources", "sync_mode")
    op.drop_column("data_sources", "provider_profile")
    op.drop_constraint("ck_data_sources_connector_type", "data_sources", type_="check")
    op.create_check_constraint(
        "ck_data_sources_connector_type",
        "data_sources",
        "connector_type IN ('MANUAL_FILE', 'REST_API_READ', 'WEBHOOK_INTAKE')",
    )
