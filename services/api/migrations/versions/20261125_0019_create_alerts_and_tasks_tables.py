"""create alerts rules, deduplicated inbox events, user states, operational tasks, and channel delivery tables

Revision ID: 20261125_0019
Revises: 20261125_0018
Create Date: 2026-11-25 13:12:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261125_0019"
down_revision = "20261125_0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_job_schedules_type", "job_schedules", type_="check")
    op.create_check_constraint(
        "ck_job_schedules_type",
        "job_schedules",
        "job_type IN ('SOURCE_SYNC', 'REPORT_SNAPSHOT', 'ML_FORECAST_RETRAIN', 'ALERT_EVALUATION')",
    )

    op.drop_constraint("ck_platform_jobs_type", "platform_jobs", type_="check")
    op.create_check_constraint(
        "ck_platform_jobs_type",
        "platform_jobs",
        "job_type IN ('SOURCE_SYNC', 'REPORT_SNAPSHOT', 'ML_FORECAST_RETRAIN', 'ALERT_EVALUATION')",
    )

    op.create_table(
        "alert_rule_configs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("rule_code", sa.String(length=48), nullable=False),
        sa.Column("name_vi", sa.String(length=160), nullable=False),
        sa.Column("description_vi", sa.String(length=400), nullable=False),
        sa.Column("source_domain", sa.String(length=36), nullable=False),
        sa.Column("required_permission", sa.String(length=48), nullable=False),
        sa.Column(
            "capability_status",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'AVAILABLE'"),
        ),
        sa.Column("unavailable_reason_vi", sa.String(length=300), nullable=True),
        sa.Column(
            "is_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "severity",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'WARNING'"),
        ),
        sa.Column("threshold_value", sa.Float(), nullable=True),
        sa.Column("threshold_unit_label_vi", sa.String(length=48), nullable=True),
        sa.Column(
            "dedupe_window_hours",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("24"),
        ),
        sa.Column(
            "cooldown_minutes",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("60"),
        ),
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
        sa.UniqueConstraint("source_namespace", "rule_code", name="uq_alert_rule_configs_ns_code"),
        sa.CheckConstraint(
            "severity IN ('CRITICAL', 'WARNING', 'INFO')",
            name="ck_alert_rule_configs_severity",
        ),
        sa.CheckConstraint(
            "capability_status IN ('AVAILABLE', 'AWAITING_SOURCE_MODULE')",
            name="ck_alert_rule_configs_capability",
        ),
        sa.CheckConstraint(
            "dedupe_window_hours >= 1 AND dedupe_window_hours <= 720",
            name="ck_alert_rule_configs_dedupe_hours",
        ),
        sa.CheckConstraint(
            "cooldown_minutes >= 0 AND cooldown_minutes <= 10080",
            name="ck_alert_rule_configs_cooldown",
        ),
        sa.CheckConstraint(
            "NOT (capability_status = 'AWAITING_SOURCE_MODULE' AND is_enabled = true)",
            name="ck_alert_rule_configs_no_enable_unbuilt",
        ),
    )
    op.create_index(
        "ix_alert_rule_configs_ns_enabled",
        "alert_rule_configs",
        ["source_namespace", "is_enabled"],
    )

    op.create_table(
        "alert_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("rule_code", sa.String(length=48), nullable=False),
        sa.Column("source_domain", sa.String(length=36), nullable=False),
        sa.Column("required_permission", sa.String(length=48), nullable=False),
        sa.Column("dedupe_key", sa.String(length=160), nullable=False),
        sa.Column(
            "episode_number",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column(
            "lifecycle_status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'OPEN'"),
        ),
        sa.Column(
            "signal_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("location_public_id", sa.String(length=36), nullable=True),
        sa.Column("location_name", sa.String(length=140), nullable=True),
        sa.Column("category_name", sa.String(length=120), nullable=True),
        sa.Column("product_public_id", sa.String(length=120), nullable=True),
        sa.Column("headline_vi", sa.String(length=255), nullable=False),
        sa.Column("summary_vi", sa.Text(), nullable=False),
        sa.Column("source_ref_type", sa.String(length=40), nullable=False),
        sa.Column("source_ref_id", sa.String(length=96), nullable=True),
        sa.Column("source_link_path", sa.String(length=255), nullable=False),
        sa.Column("source_link_label_vi", sa.String(length=120), nullable=False),
        sa.Column(
            "evidence_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
        sa.Column(
            "occurrence_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
        sa.Column(
            "first_seen_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "acknowledged_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledge_note", sa.String(length=500), nullable=True),
        sa.Column(
            "resolved_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_note", sa.String(length=500), nullable=True),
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
            "dedupe_key",
            "episode_number",
            name="uq_alert_events_ns_dedupe_ep",
        ),
        sa.CheckConstraint(
            "severity IN ('CRITICAL', 'WARNING', 'INFO')",
            name="ck_alert_events_severity",
        ),
        sa.CheckConstraint(
            "lifecycle_status IN ('OPEN', 'ACKNOWLEDGED', 'RESOLVED')",
            name="ck_alert_events_lifecycle",
        ),
        sa.CheckConstraint("episode_number >= 1", name="ck_alert_events_episode_pos"),
        sa.CheckConstraint("occurrence_count >= 1", name="ck_alert_events_occ_pos"),
    )
    op.create_index(
        "uq_alert_events_active_dedupe",
        "alert_events",
        ["source_namespace", "dedupe_key"],
        unique=True,
        postgresql_where=sa.text("lifecycle_status IN ('OPEN', 'ACKNOWLEDGED')"),
    )
    op.create_index(
        "ix_alert_events_ns_status_seen",
        "alert_events",
        ["source_namespace", "lifecycle_status", "last_seen_at"],
    )
    op.create_index(
        "ix_alert_events_ns_loc",
        "alert_events",
        ["source_namespace", "location_public_id", "last_seen_at"],
    )

    op.create_table(
        "alert_user_states",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "alert_event_id",
            sa.BigInteger(),
            sa.ForeignKey("alert_events.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "is_read",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("snoozed_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("snooze_reason", sa.String(length=240), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("alert_event_id", "user_id", name="uq_alert_user_states_event_user"),
    )
    op.create_index(
        "ix_alert_user_states_user_read",
        "alert_user_states",
        ["user_id", "is_read", "snoozed_until"],
    )

    op.create_table(
        "alert_operational_tasks",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "alert_event_id",
            sa.BigInteger(),
            sa.ForeignKey("alert_events.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("location_public_id", sa.String(length=36), nullable=True),
        sa.Column("location_name", sa.String(length=140), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "priority",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'HIGH'"),
        ),
        sa.Column(
            "status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'OPEN'"),
        ),
        sa.Column(
            "source_module",
            sa.String(length=40),
            nullable=False,
            server_default=sa.text("'ALERTS'"),
        ),
        sa.Column("source_ref_id", sa.String(length=96), nullable=True),
        sa.Column(
            "source_link_path",
            sa.String(length=255),
            nullable=False,
            server_default=sa.text("'/alerts'"),
        ),
        sa.Column(
            "source_link_label_vi",
            sa.String(length=120),
            nullable=False,
            server_default=sa.text("'Mở nguồn phát sinh'"),
        ),
        sa.Column(
            "assignee_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("resolution_note", sa.String(length=500), nullable=True),
        sa.Column(
            "created_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "updated_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "resolved_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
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
            "priority IN ('CRITICAL', 'HIGH', 'MEDIUM', 'LOW')",
            name="ck_alert_tasks_priority",
        ),
        sa.CheckConstraint(
            "status IN ('OPEN', 'IN_PROGRESS', 'RESOLVED')",
            name="ck_alert_tasks_status",
        ),
    )
    op.create_index(
        "ix_alert_tasks_ns_status_due",
        "alert_operational_tasks",
        ["source_namespace", "status", "due_date", "created_at"],
    )
    op.create_index(
        "ix_alert_tasks_ns_assignee",
        "alert_operational_tasks",
        ["source_namespace", "assignee_user_id", "status"],
    )
    op.create_index(
        "ix_alert_tasks_ns_loc",
        "alert_operational_tasks",
        ["source_namespace", "location_public_id", "status"],
    )

    op.create_table(
        "alert_operational_task_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "task_id",
            sa.BigInteger(),
            sa.ForeignKey("alert_operational_tasks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("from_status", sa.String(length=24), nullable=True),
        sa.Column("to_status", sa.String(length=24), nullable=True),
        sa.Column("note", sa.String(length=800), nullable=True),
        sa.Column(
            "metadata_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
        sa.Column(
            "actor_user_id",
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
            "event_type IN ('CREATED', 'STATUS_CHANGED', 'ASSIGNEE_CHANGED', 'DUE_DATE_CHANGED', 'PRIORITY_CHANGED', 'NOTE_ADDED')",
            name="ck_alert_task_events_type",
        ),
    )
    op.create_index(
        "ix_alert_task_events_task_created",
        "alert_operational_task_events",
        ["task_id", "created_at"],
    )

    op.create_table(
        "alert_channel_preferences",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "web_in_app_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "email_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("email_address", sa.String(length=160), nullable=True),
        sa.Column(
            "email_min_severity",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'CRITICAL'"),
        ),
        sa.Column("email_consent_granted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "mobile_push_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "mobile_min_severity",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'CRITICAL'"),
        ),
        sa.Column(
            "mobile_permission_state",
            sa.String(length=36),
            nullable=False,
            server_default=sa.text("'NOT_SUPPORTED_WEB_ONLY'"),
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
        sa.UniqueConstraint("source_namespace", "user_id", name="uq_alert_channel_prefs_ns_user"),
        sa.CheckConstraint(
            "email_min_severity IN ('CRITICAL', 'WARNING', 'INFO')",
            name="ck_alert_channel_prefs_email_sev",
        ),
        sa.CheckConstraint(
            "mobile_min_severity IN ('CRITICAL', 'WARNING', 'INFO')",
            name="ck_alert_channel_prefs_mobile_sev",
        ),
        sa.CheckConstraint(
            "mobile_permission_state IN ('NOT_SUPPORTED_WEB_ONLY', 'PERMISSION_NOT_GRANTED', 'DEVICE_REGISTERED')",
            name="ck_alert_channel_prefs_mobile_perm",
        ),
    )

    op.create_table(
        "alert_channel_delivery_logs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "alert_event_id",
            sa.BigInteger(),
            sa.ForeignKey("alert_events.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("channel", sa.String(length=24), nullable=False),
        sa.Column("delivery_status", sa.String(length=36), nullable=False),
        sa.Column("recipient_redacted", sa.String(length=160), nullable=True),
        sa.Column("reason_code", sa.String(length=64), nullable=True),
        sa.Column("reason_vi", sa.String(length=300), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "channel IN ('WEB_INBOX', 'EMAIL_SMTP', 'MOBILE_PUSH')",
            name="ck_alert_delivery_logs_channel",
        ),
        sa.CheckConstraint(
            "delivery_status IN ('DELIVERED_IN_APP', 'SKIPPED_NOT_OPTED_IN', 'BLOCKED_PROVIDER_DISABLED', 'BLOCKED_NO_DEVICE_TOKEN', 'FAILED_TRANSPORT', 'SENT_SMTP')",
            name="ck_alert_delivery_logs_status",
        ),
    )
    op.create_index(
        "ix_alert_delivery_logs_ns_user_created",
        "alert_channel_delivery_logs",
        ["source_namespace", "user_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_alert_delivery_logs_ns_user_created", table_name="alert_channel_delivery_logs")
    op.drop_table("alert_channel_delivery_logs")
    op.drop_table("alert_channel_preferences")

    op.drop_index("ix_alert_task_events_task_created", table_name="alert_operational_task_events")
    op.drop_table("alert_operational_task_events")

    op.drop_index("ix_alert_tasks_ns_loc", table_name="alert_operational_tasks")
    op.drop_index("ix_alert_tasks_ns_assignee", table_name="alert_operational_tasks")
    op.drop_index("ix_alert_tasks_ns_status_due", table_name="alert_operational_tasks")
    op.drop_table("alert_operational_tasks")

    op.drop_index("ix_alert_user_states_user_read", table_name="alert_user_states")
    op.drop_table("alert_user_states")

    op.drop_index("ix_alert_events_ns_loc", table_name="alert_events")
    op.drop_index("ix_alert_events_ns_status_seen", table_name="alert_events")
    op.drop_index("uq_alert_events_active_dedupe", table_name="alert_events")
    op.drop_table("alert_events")

    op.drop_index("ix_alert_rule_configs_ns_enabled", table_name="alert_rule_configs")
    op.drop_table("alert_rule_configs")

    op.execute(sa.text("DELETE FROM platform_jobs WHERE job_type = 'ALERT_EVALUATION'"))
    op.execute(sa.text("DELETE FROM job_schedules WHERE job_type = 'ALERT_EVALUATION'"))

    op.drop_constraint("ck_platform_jobs_type", "platform_jobs", type_="check")
    op.create_check_constraint(
        "ck_platform_jobs_type",
        "platform_jobs",
        "job_type IN ('SOURCE_SYNC', 'REPORT_SNAPSHOT', 'ML_FORECAST_RETRAIN')",
    )

    op.drop_constraint("ck_job_schedules_type", "job_schedules", type_="check")
    op.create_check_constraint(
        "ck_job_schedules_type",
        "job_schedules",
        "job_type IN ('SOURCE_SYNC', 'REPORT_SNAPSHOT', 'ML_FORECAST_RETRAIN')",
    )
