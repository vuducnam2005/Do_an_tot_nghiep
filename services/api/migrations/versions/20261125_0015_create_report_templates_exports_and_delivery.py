"""create report templates, versions, export runs, and delivery tables

Revision ID: 20261125_0015
Revises: 20261125_0014
Create Date: 2026-11-25 02:42:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261125_0015"
down_revision = "20261125_0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "report_templates",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "owner_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("template_name", sa.String(length=140), nullable=False),
        sa.Column("description", sa.String(length=400), nullable=True),
        sa.Column("report_type", sa.String(length=48), nullable=False),
        sa.Column(
            "default_format",
            sa.String(length=12),
            nullable=False,
            server_default=sa.text("'xlsx'"),
        ),
        sa.Column("filters_json", sa.Text(), nullable=False),
        sa.Column("location_id", sa.String(length=36), nullable=True),
        sa.Column(
            "is_shared",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "status",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'ACTIVE'"),
        ),
        sa.Column(
            "current_version",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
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
        sa.UniqueConstraint(
            "source_namespace",
            "owner_user_id",
            "template_name",
            name="uq_report_templates_owner_name",
        ),
        sa.CheckConstraint(
            "default_format IN ('xlsx', 'csv')",
            name="ck_report_templates_format",
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'ARCHIVED')",
            name="ck_report_templates_status",
        ),
        sa.CheckConstraint(
            "current_version >= 1",
            name="ck_report_templates_ver_pos",
        ),
    )
    op.create_index(
        "ix_report_templates_ns_status_shared",
        "report_templates",
        ["source_namespace", "status", "is_shared"],
    )

    op.create_table(
        "report_template_versions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "template_id",
            sa.BigInteger(),
            sa.ForeignKey("report_templates.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("report_type", sa.String(length=48), nullable=False),
        sa.Column("default_format", sa.String(length=12), nullable=False),
        sa.Column("filters_json", sa.Text(), nullable=False),
        sa.Column("change_note", sa.String(length=300), nullable=True),
        sa.Column(
            "created_by_user_id",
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
        sa.UniqueConstraint(
            "template_id",
            "version_number",
            name="uq_report_template_versions_num",
        ),
        sa.CheckConstraint(
            "version_number >= 1",
            name="ck_report_template_versions_pos",
        ),
    )
    op.create_index(
        "ix_report_template_versions_tpl",
        "report_template_versions",
        ["template_id", "version_number"],
    )

    op.create_table(
        "report_export_runs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "template_id",
            sa.BigInteger(),
            sa.ForeignKey("report_templates.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("template_version", sa.Integer(), nullable=True),
        sa.Column(
            "platform_job_id",
            sa.BigInteger(),
            sa.ForeignKey("platform_jobs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("report_type", sa.String(length=48), nullable=False),
        sa.Column("report_title", sa.String(length=180), nullable=False),
        sa.Column("export_format", sa.String(length=12), nullable=False),
        sa.Column("trigger_type", sa.String(length=24), nullable=False),
        sa.Column("filters_json", sa.Text(), nullable=False),
        sa.Column("location_id", sa.String(length=36), nullable=True),
        sa.Column("source_layer", sa.String(length=32), nullable=True),
        sa.Column("data_classification", sa.String(length=32), nullable=True),
        sa.Column(
            "metric_registry_version",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'1.0.0'"),
        ),
        sa.Column("snapshot_token", sa.String(length=128), nullable=True),
        sa.Column("snapshot_label", sa.String(length=200), nullable=True),
        sa.Column("row_count", sa.Integer(), nullable=True),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("artifact_relpath", sa.String(length=255), nullable=True),
        sa.Column("artifact_filename", sa.String(length=160), nullable=True),
        sa.Column("artifact_sha256", sa.String(length=64), nullable=True),
        sa.Column(
            "status",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'QUEUED'"),
        ),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column(
            "delivery_status",
            sa.String(length=40),
            nullable=False,
            server_default=sa.text("'NOT_REQUESTED'"),
        ),
        sa.Column("delivery_detail", sa.String(length=500), nullable=True),
        sa.Column("requested_recipients_json", sa.Text(), nullable=True),
        sa.Column(
            "requested_by_user_id",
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
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "export_format IN ('xlsx', 'csv')",
            name="ck_report_export_runs_format",
        ),
        sa.CheckConstraint(
            "trigger_type IN ('INTERACTIVE', 'QUEUED_JOB', 'SCHEDULED_JOB')",
            name="ck_report_export_runs_trigger",
        ),
        sa.CheckConstraint(
            "status IN ('QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED')",
            name="ck_report_export_runs_status",
        ),
        sa.CheckConstraint(
            "delivery_status IN ('NOT_REQUESTED', 'PENDING', 'BLOCKED_SERVICE_DISABLED', "
            "'BLOCKED_POLICY_DISABLED', 'BLOCKED_RECIPIENT_NOT_AUTHORIZED', 'FAILED_PROVIDER', 'DELIVERED')",
            name="ck_report_export_runs_delivery_status",
        ),
    )
    op.create_index(
        "ix_report_export_runs_ns_created",
        "report_export_runs",
        ["source_namespace", "created_at", "id"],
    )

    op.create_table(
        "report_delivery_policies",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "is_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "authorized_recipients_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
        sa.Column(
            "require_non_empty_rows",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("notes", sa.String(length=400), nullable=True),
        sa.Column(
            "updated_by_user_id",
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
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("source_namespace", name="uq_report_delivery_policy_ns"),
    )

    op.create_table(
        "report_delivery_logs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "export_run_id",
            sa.BigInteger(),
            sa.ForeignKey("report_export_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("recipient_email", sa.String(length=180), nullable=False),
        sa.Column("subject", sa.String(length=240), nullable=False),
        sa.Column("delivery_status", sa.String(length=40), nullable=False),
        sa.Column("status_reason", sa.String(length=500), nullable=False),
        sa.Column(
            "requested_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "attempted_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "delivery_status IN ('BLOCKED_SERVICE_DISABLED', 'BLOCKED_POLICY_DISABLED', "
            "'BLOCKED_RECIPIENT_NOT_AUTHORIZED', 'FAILED_PROVIDER', 'DELIVERED')",
            name="ck_report_delivery_logs_status",
        ),
        sa.CheckConstraint(
            "delivery_status <> 'DELIVERED' OR delivered_at IS NOT NULL",
            name="ck_report_delivery_logs_delivered_ts",
        ),
    )
    op.create_index(
        "ix_report_delivery_logs_ns_created",
        "report_delivery_logs",
        ["source_namespace", "attempted_at", "id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_report_delivery_logs_ns_created",
        table_name="report_delivery_logs",
    )
    op.drop_table("report_delivery_logs")
    op.drop_table("report_delivery_policies")
    op.drop_index(
        "ix_report_export_runs_ns_created",
        table_name="report_export_runs",
    )
    op.drop_table("report_export_runs")
    op.drop_index(
        "ix_report_template_versions_tpl",
        table_name="report_template_versions",
    )
    op.drop_table("report_template_versions")
    op.drop_index(
        "ix_report_templates_ns_status_shared",
        table_name="report_templates",
    )
    op.drop_table("report_templates")
