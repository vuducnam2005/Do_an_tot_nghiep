"""create job schedules, platform jobs, and late-arrival ingestion watermark policies

Revision ID: 20261124_0011
Revises: 20261124_0010
Create Date: 2026-11-24 22:40:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261124_0011"
down_revision = "20261124_0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_sales_import_jobs_status", "sales_import_jobs", type_="check")
    op.create_check_constraint(
        "ck_sales_import_jobs_status",
        "sales_import_jobs",
        "status IN ('QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED', 'CANCELLED')",
    )

    op.drop_constraint("ck_source_sync_runs_trigger", "source_sync_runs", type_="check")
    op.create_check_constraint(
        "ck_source_sync_runs_trigger",
        "source_sync_runs",
        "trigger_type IN ('MANUAL', 'TEST_CONNECTION', 'WEBHOOK', 'SCHEDULED')",
    )

    op.create_table(
        "job_schedules",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=300), nullable=True),
        sa.Column("job_type", sa.String(length=32), nullable=False),
        sa.Column("target_ref", sa.String(length=120), nullable=True),
        sa.Column("location_id", sa.BigInteger(), nullable=True),
        sa.Column("params_json", sa.Text(), nullable=True),
        sa.Column("interval_minutes", sa.Integer(), nullable=False, server_default=sa.text("15")),
        sa.Column(
            "timezone",
            sa.String(length=64),
            nullable=False,
            server_default=sa.text("'Asia/Ho_Chi_Minh'"),
        ),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default=sa.text("2")),
        sa.Column("retry_backoff_seconds", sa.Integer(), nullable=False, server_default=sa.text("30")),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "last_status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'NEVER_RUN'"),
        ),
        sa.Column("last_duration_ms", sa.Integer(), nullable=True),
        sa.Column("last_error_code", sa.String(length=64), nullable=True),
        sa.Column("last_error_message", sa.String(length=500), nullable=True),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column("updated_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "job_type IN ('SOURCE_SYNC', 'REPORT_SNAPSHOT', 'ML_FORECAST_RETRAIN')",
            name="ck_job_schedules_type",
        ),
        sa.CheckConstraint("interval_minutes >= 5", name="ck_job_schedules_interval_ge_5"),
        sa.CheckConstraint("max_retries >= 0 AND max_retries <= 10", name="ck_job_schedules_retries"),
        sa.CheckConstraint(
            "retry_backoff_seconds >= 0 AND retry_backoff_seconds <= 3600",
            name="ck_job_schedules_backoff",
        ),
        sa.CheckConstraint(
            "last_status IN ('NEVER_RUN', 'QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED', 'CANCELLED')",
            name="ck_job_schedules_last_status",
        ),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["location_id"], ["org_locations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint("source_namespace", "name", name="uq_job_schedules_ns_name"),
    )
    op.create_index("ix_job_schedules_due", "job_schedules", ["is_enabled", "next_run_at"])
    op.create_index("ix_job_schedules_ns_type", "job_schedules", ["source_namespace", "job_type"])

    op.create_table(
        "platform_jobs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("schedule_id", sa.BigInteger(), nullable=True),
        sa.Column("job_type", sa.String(length=32), nullable=False),
        sa.Column("trigger_type", sa.String(length=16), nullable=False, server_default=sa.text("'MANUAL'")),
        sa.Column("target_ref", sa.String(length=120), nullable=True),
        sa.Column("location_id", sa.BigInteger(), nullable=True),
        sa.Column("params_json", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default=sa.text("'QUEUED'")),
        sa.Column("checkpoint", sa.String(length=24), nullable=False, server_default=sa.text("'QUEUED'")),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default=sa.text("3")),
        sa.Column("worker_id", sa.String(length=64), nullable=True),
        sa.Column("lease_token", sa.String(length=64), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_requested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("idempotency_key", sa.String(length=120), nullable=True),
        sa.Column("result_summary_json", sa.Text(), nullable=True),
        sa.Column("artifact_relpath", sa.String(length=255), nullable=True),
        sa.Column("artifact_filename", sa.String(length=160), nullable=True),
        sa.Column("artifact_sha256", sa.String(length=64), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column("requested_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "job_type IN ('SOURCE_SYNC', 'REPORT_SNAPSHOT', 'ML_FORECAST_RETRAIN')",
            name="ck_platform_jobs_type",
        ),
        sa.CheckConstraint("trigger_type IN ('MANUAL', 'SCHEDULED')", name="ck_platform_jobs_trigger"),
        sa.CheckConstraint(
            "status IN ('QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED', 'CANCELLED')",
            name="ck_platform_jobs_status",
        ),
        sa.CheckConstraint(
            "checkpoint IN ('QUEUED', 'LEASED', 'EXECUTING', 'OUTPUT_READY', 'COMPLETED')",
            name="ck_platform_jobs_checkpoint",
        ),
        sa.CheckConstraint("attempt_count >= 0", name="ck_platform_jobs_attempts"),
        sa.CheckConstraint("max_attempts >= 1 AND max_attempts <= 20", name="ck_platform_jobs_max_attempts"),
        sa.ForeignKeyConstraint(["location_id"], ["org_locations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["schedule_id"], ["job_schedules.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
    )
    op.create_index(
        "ix_platform_jobs_claim",
        "platform_jobs",
        ["status", "next_retry_at", "lease_expires_at", "created_at"],
    )
    op.create_index("ix_platform_jobs_ns_created", "platform_jobs", ["source_namespace", "created_at"])
    op.create_index("ix_platform_jobs_schedule_status", "platform_jobs", ["schedule_id", "status"])
    op.create_index(
        "uq_platform_jobs_ns_idemp",
        "platform_jobs",
        ["source_namespace", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL AND status != 'CANCELLED'"),
    )

    op.create_table(
        "namespace_ingestion_policies",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("watermark_date", sa.Date(), nullable=True),
        sa.Column(
            "late_arrival_lookback_days",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("7"),
        ),
        sa.Column(
            "late_arrival_action",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'ACCEPT_AND_REPUBLISH'"),
        ),
        sa.Column("reopen_start_date", sa.Date(), nullable=True),
        sa.Column("reopen_end_date", sa.Date(), nullable=True),
        sa.Column("reopen_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reopen_reason", sa.String(length=300), nullable=True),
        sa.Column("reopened_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column("updated_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "late_arrival_lookback_days >= 0 AND late_arrival_lookback_days <= 365",
            name="ck_ns_ingestion_policy_lookback",
        ),
        sa.CheckConstraint(
            "late_arrival_action IN ('ACCEPT_AND_REPUBLISH', 'REQUIRE_REOPEN', 'REJECT_LATE')",
            name="ck_ns_ingestion_policy_action",
        ),
        sa.ForeignKeyConstraint(["reopened_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint("source_namespace", name="uq_ns_ingestion_policy_ns"),
    )

    op.create_table(
        "ingestion_reopen_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("min_order_date", sa.Date(), nullable=True),
        sa.Column("max_order_date", sa.Date(), nullable=True),
        sa.Column("watermark_before", sa.Date(), nullable=True),
        sa.Column("watermark_after", sa.Date(), nullable=True),
        sa.Column("late_days_behind", sa.Integer(), nullable=True),
        sa.Column("source_ref", sa.String(length=160), nullable=True),
        sa.Column("reason", sa.String(length=300), nullable=False),
        sa.Column("actor_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "event_type IN ('POLICY_UPDATED', 'WINDOW_REOPENED', 'LATE_ARRIVAL_ACCEPTED', 'LATE_ARRIVAL_BLOCKED')",
            name="ck_ingestion_reopen_events_type",
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
    )
    op.create_index(
        "ix_ingestion_reopen_events_ns_created",
        "ingestion_reopen_events",
        ["source_namespace", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_ingestion_reopen_events_ns_created", table_name="ingestion_reopen_events")
    op.drop_table("ingestion_reopen_events")
    op.drop_table("namespace_ingestion_policies")

    op.drop_index("uq_platform_jobs_ns_idemp", table_name="platform_jobs")
    op.drop_index("ix_platform_jobs_schedule_status", table_name="platform_jobs")
    op.drop_index("ix_platform_jobs_ns_created", table_name="platform_jobs")
    op.drop_index("ix_platform_jobs_claim", table_name="platform_jobs")
    op.drop_table("platform_jobs")

    op.drop_index("ix_job_schedules_ns_type", table_name="job_schedules")
    op.drop_index("ix_job_schedules_due", table_name="job_schedules")
    op.drop_table("job_schedules")

    op.execute("UPDATE source_sync_runs SET trigger_type = 'MANUAL' WHERE trigger_type = 'SCHEDULED'")
    op.drop_constraint("ck_source_sync_runs_trigger", "source_sync_runs", type_="check")
    op.create_check_constraint(
        "ck_source_sync_runs_trigger",
        "source_sync_runs",
        "trigger_type IN ('MANUAL', 'TEST_CONNECTION', 'WEBHOOK')",
    )

    op.execute("UPDATE sales_import_jobs SET status = 'FAILED' WHERE status = 'CANCELLED'")
    op.drop_constraint("ck_sales_import_jobs_status", "sales_import_jobs", type_="check")
    op.create_check_constraint(
        "ck_sales_import_jobs_status",
        "sales_import_jobs",
        "status IN ('QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED')",
    )
