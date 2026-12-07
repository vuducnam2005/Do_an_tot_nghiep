"""Create ops_telemetry_rollups, ops_deployment_events, and ops_verification_runs tables (OPS-39).

Revision ID: 20261127_0038
Revises: 20261127_0037
Create Date: 2026-11-27
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261127_0038"
down_revision = "20261127_0037"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ops_telemetry_rollups",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("window_label", sa.String(length=32), nullable=False, server_default=sa.text("'ROLLING_SNAPSHOT'")),
        sa.Column("route_group", sa.String(length=32), nullable=False, server_default=sa.text("'ALL'")),
        sa.Column("request_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("success_2xx_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("client_4xx_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("server_5xx_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("latency_p50_ms", sa.Float(), nullable=False, server_default=sa.text("0.0")),
        sa.Column("latency_p95_ms", sa.Float(), nullable=False, server_default=sa.text("0.0")),
        sa.Column("latency_p99_ms", sa.Float(), nullable=False, server_default=sa.text("0.0")),
        sa.Column("avg_latency_ms", sa.Float(), nullable=False, server_default=sa.text("0.0")),
        sa.Column("process_rss_mb", sa.Float(), nullable=False, server_default=sa.text("0.0")),
        sa.Column("process_cpu_pct", sa.Float(), nullable=False, server_default=sa.text("0.0")),
        sa.Column("disk_free_mb", sa.Float(), nullable=False, server_default=sa.text("0.0")),
        sa.Column(
            "created_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("public_id", name="uq_ops_telemetry_rollups_pub"),
        sa.CheckConstraint("request_count >= 0", name="ck_ops_rollups_req_nonneg"),
        sa.CheckConstraint("server_5xx_count >= 0", name="ck_ops_rollups_5xx_nonneg"),
        sa.CheckConstraint("latency_p95_ms >= 0.0", name="ck_ops_rollups_lat_nonneg"),
    )
    op.create_index("ix_ops_rollups_ns_time", "ops_telemetry_rollups", ["source_namespace", "recorded_at"])

    op.create_table(
        "ops_deployment_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("environment_name", sa.String(length=24), nullable=False),
        sa.Column("release_version", sa.String(length=64), nullable=False),
        sa.Column("git_revision", sa.String(length=64), nullable=True),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("target_ref", sa.String(length=120), nullable=True),
        sa.Column("artifact_sha256", sa.String(length=64), nullable=True),
        sa.Column("notes_vi", sa.Text(), nullable=True),
        sa.Column("is_live_cloud_deploy", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "actor_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("actor_username", sa.String(length=80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("public_id", name="uq_ops_deployment_events_pub"),
        sa.CheckConstraint(
            "environment_name IN ('development', 'staging', 'local_release')",
            name="ck_ops_deploy_env",
        ),
        sa.CheckConstraint(
            "event_type IN ('RELEASE_PACKAGED', 'STAGING_PREFLIGHT', 'READINESS_VERIFIED', 'DEPLOY_STARTED', 'DEPLOY_SUCCEEDED', 'DEPLOY_FAILED', 'ROLLBACK_EXECUTED')",
            name="ck_ops_deploy_event_type",
        ),
        sa.CheckConstraint(
            "status IN ('RECORDED', 'VERIFIED', 'FAILED', 'ROLLED_BACK')",
            name="ck_ops_deploy_status",
        ),
    )
    op.create_index("ix_ops_deploy_ns_time", "ops_deployment_events", ["source_namespace", "created_at"])

    op.create_table(
        "ops_verification_runs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("run_kind", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("summary_json", sa.Text(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("artifact_sha256", sa.String(length=64), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "actor_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("actor_username", sa.String(length=80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("public_id", name="uq_ops_verification_runs_pub"),
        sa.CheckConstraint(
            "run_kind IN ('LOAD_BASELINE', 'SECURITY_SCAN', 'RELEASE_REPRO', 'CI_LOCAL_GATE', 'COMPAT_CHECK')",
            name="ck_ops_verif_kind",
        ),
        sa.CheckConstraint(
            "status IN ('PASSED', 'FAILED', 'PARTIAL')",
            name="ck_ops_verif_status",
        ),
        sa.CheckConstraint("duration_ms >= 0", name="ck_ops_verif_dur_nonneg"),
    )
    op.create_index("ix_ops_verif_ns_time", "ops_verification_runs", ["source_namespace", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_ops_verif_ns_time", table_name="ops_verification_runs")
    op.drop_table("ops_verification_runs")
    op.drop_index("ix_ops_deploy_ns_time", table_name="ops_deployment_events")
    op.drop_table("ops_deployment_events")
    op.drop_index("ix_ops_rollups_ns_time", table_name="ops_telemetry_rollups")
    op.drop_table("ops_telemetry_rollups")
