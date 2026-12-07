"""create anomaly detection calibration, runs, events, and feedback tables

Revision ID: 20261125_0018
Revises: 20261125_0017
Create Date: 2026-11-25 11:50:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261125_0018"
down_revision = "20261125_0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "anomaly_calibration_policies",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "sensitivity_mode",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'BALANCED'"),
        ),
        sa.Column(
            "max_validation_false_alert_rate",
            sa.Float(),
            nullable=False,
            server_default=sa.text("0.05"),
        ),
        sa.Column(
            "min_history_days",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("42"),
        ),
        sa.Column(
            "max_product_segments",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("30"),
        ),
        sa.Column(
            "suppress_on_pipeline_outage",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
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
        sa.UniqueConstraint("source_namespace", name="uq_anomaly_cal_policy_ns"),
        sa.CheckConstraint(
            "sensitivity_mode IN ('CONSERVATIVE', 'BALANCED', 'SENSITIVE')",
            name="ck_anomaly_cal_policy_sensitivity",
        ),
        sa.CheckConstraint(
            "max_validation_false_alert_rate >= 0.005 AND max_validation_false_alert_rate <= 0.25",
            name="ck_anomaly_cal_policy_far",
        ),
        sa.CheckConstraint(
            "min_history_days >= 28 AND min_history_days <= 180",
            name="ck_anomaly_cal_policy_min_days",
        ),
        sa.CheckConstraint(
            "max_product_segments >= 5 AND max_product_segments <= 200",
            name="ck_anomaly_cal_policy_max_prod",
        ),
    )

    op.create_table(
        "anomaly_detector_runs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("detector_run_id", sa.String(length=96), nullable=False),
        sa.Column("protocol_version", sa.String(length=48), nullable=False),
        sa.Column("detector_version", sa.String(length=48), nullable=False),
        sa.Column(
            "lifecycle_status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'ACTIVE'"),
        ),
        sa.Column(
            "trigger_type",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'AUTO_BOOTSTRAP'"),
        ),
        sa.Column("snapshot_id", sa.String(length=96), nullable=False),
        sa.Column("gold_run_id", sa.String(length=96), nullable=True),
        sa.Column("data_fingerprint", sa.String(length=96), nullable=False),
        sa.Column("data_classification", sa.String(length=48), nullable=False),
        sa.Column(
            "currency",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'VND'"),
        ),
        sa.Column("store_period_start", sa.Date(), nullable=True),
        sa.Column("store_period_end", sa.Date(), nullable=True),
        sa.Column("champion_detector", sa.String(length=48), nullable=False),
        sa.Column(
            "baseline_detector",
            sa.String(length=48),
            nullable=False,
            server_default=sa.text("'seasonal_mad_baseline'"),
        ),
        sa.Column("sensitivity_mode", sa.String(length=24), nullable=False),
        sa.Column("validation_threshold", sa.Float(), nullable=False),
        sa.Column("baseline_validation_threshold", sa.Float(), nullable=False),
        sa.Column("holdout_precision", sa.Float(), nullable=False),
        sa.Column("holdout_recall", sa.Float(), nullable=False),
        sa.Column("holdout_f1", sa.Float(), nullable=False),
        sa.Column("holdout_false_alert_rate", sa.Float(), nullable=False),
        sa.Column("holdout_detection_delay_days", sa.Float(), nullable=False),
        sa.Column(
            "outage_false_drop_rate",
            sa.Float(),
            nullable=False,
            server_default=sa.text("0.0"),
        ),
        sa.Column(
            "pipeline_gate_status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'HEALTHY'"),
        ),
        sa.Column(
            "suppressed_missing_days_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "suppressed_calendar_closed_days_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "suppressed_pipeline_drop_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "detected_events_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("benchmark_json", sa.Text(), nullable=False),
        sa.Column("gate_diagnostics_json", sa.Text(), nullable=False),
        sa.Column("artifact_rel_path", sa.String(length=255), nullable=True),
        sa.Column("artifact_sha256", sa.String(length=64), nullable=True),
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
            "source_namespace",
            "detector_run_id",
            name="uq_anomaly_detector_runs_ns_run_id",
        ),
        sa.CheckConstraint(
            "lifecycle_status IN ('ACTIVE', 'SUPERSEDED', 'FAILED')",
            name="ck_anomaly_detector_runs_status",
        ),
        sa.CheckConstraint(
            "pipeline_gate_status IN ('HEALTHY', 'WARNING_DEGRADED', 'OUTAGE_OR_HALTED')",
            name="ck_anomaly_detector_runs_gate_status",
        ),
    )
    op.create_index(
        "ix_anomaly_detector_runs_ns_status",
        "anomaly_detector_runs",
        ["source_namespace", "lifecycle_status", "created_at"],
    )

    op.create_table(
        "anomaly_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "detector_run_pk",
            sa.BigInteger(),
            sa.ForeignKey("anomaly_detector_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("detector_run_id", sa.String(length=96), nullable=False),
        sa.Column("snapshot_id", sa.String(length=96), nullable=False),
        sa.Column("episode_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("scope_type", sa.String(length=24), nullable=False),
        sa.Column("segment_key", sa.String(length=160), nullable=False),
        sa.Column("segment_label_vi", sa.String(length=200), nullable=False),
        sa.Column("category_name", sa.String(length=120), nullable=True),
        sa.Column("product_public_id", sa.String(length=120), nullable=True),
        sa.Column("location_public_id", sa.String(length=36), nullable=True),
        sa.Column("metric_id", sa.String(length=24), nullable=False),
        sa.Column("unit_code", sa.String(length=16), nullable=False),
        sa.Column("anomaly_kind", sa.String(length=36), nullable=False),
        sa.Column("direction", sa.String(length=16), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("detector_method", sa.String(length=48), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("peak_date", sa.Date(), nullable=False),
        sa.Column("duration_days", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("observed_value", sa.Float(), nullable=False),
        sa.Column("expected_value", sa.Float(), nullable=False),
        sa.Column("expected_lower", sa.Float(), nullable=False),
        sa.Column("expected_upper", sa.Float(), nullable=False),
        sa.Column("impact_delta", sa.Float(), nullable=False),
        sa.Column("cumulative_impact_delta", sa.Float(), nullable=False),
        sa.Column("impact_pct", sa.Float(), nullable=True),
        sa.Column("anomaly_score", sa.Float(), nullable=False),
        sa.Column("calibrated_threshold", sa.Float(), nullable=False),
        sa.Column("headline_vi", sa.String(length=255), nullable=False),
        sa.Column("summary_vi", sa.Text(), nullable=False),
        sa.Column("guardrail_note_vi", sa.Text(), nullable=False),
        sa.Column("evidence_json", sa.Text(), nullable=False),
        sa.Column("inspection_suggestions_json", sa.Text(), nullable=False),
        sa.Column("context_series_json", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "detector_run_pk",
            "episode_fingerprint",
            name="uq_anomaly_events_run_episode",
        ),
        sa.CheckConstraint(
            "scope_type IN ('overall', 'category', 'product', 'location')",
            name="ck_anomaly_events_scope_type",
        ),
        sa.CheckConstraint(
            "metric_id IN ('revenue', 'order_count', 'quantity')",
            name="ck_anomaly_events_metric_id",
        ),
        sa.CheckConstraint(
            "direction IN ('SPIKE', 'DROP', 'MISMATCH')",
            name="ck_anomaly_events_direction",
        ),
        sa.CheckConstraint(
            "severity IN ('HIGH', 'MEDIUM', 'LOW')",
            name="ck_anomaly_events_severity",
        ),
        sa.CheckConstraint(
            "anomaly_kind IN ('SEASONAL_SPIKE', 'SEASONAL_DROP', 'REGIME_SHIFT_UP', 'REGIME_SHIFT_DOWN', 'MULTIVARIATE_MISMATCH')",
            name="ck_anomaly_events_kind",
        ),
    )
    op.create_index(
        "ix_anomaly_events_ns_scope_dates",
        "anomaly_events",
        ["source_namespace", "detector_run_pk", "scope_type", "peak_date"],
    )
    op.create_index(
        "ix_anomaly_events_ns_loc",
        "anomaly_events",
        ["source_namespace", "location_public_id", "peak_date"],
    )

    op.create_table(
        "anomaly_feedback_labels",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("episode_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("latest_event_public_id", sa.String(length=32), nullable=False),
        sa.Column("scope_type", sa.String(length=24), nullable=False),
        sa.Column("location_public_id", sa.String(length=36), nullable=True),
        sa.Column("verdict", sa.String(length=32), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=True),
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
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "source_namespace",
            "episode_fingerprint",
            name="uq_anomaly_feedback_ns_episode",
        ),
        sa.CheckConstraint(
            "verdict IN ('CONFIRMED_ANOMALY', 'FALSE_ALARM', 'KNOWN_BUSINESS_EVENT', 'DATA_QUALITY_ISSUE')",
            name="ck_anomaly_feedback_verdict",
        ),
    )
    op.create_index(
        "ix_anomaly_feedback_ns_verdict",
        "anomaly_feedback_labels",
        ["source_namespace", "verdict", "updated_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_anomaly_feedback_ns_verdict", table_name="anomaly_feedback_labels")
    op.drop_table("anomaly_feedback_labels")
    op.drop_index("ix_anomaly_events_ns_loc", table_name="anomaly_events")
    op.drop_index("ix_anomaly_events_ns_scope_dates", table_name="anomaly_events")
    op.drop_table("anomaly_events")
    op.drop_index("ix_anomaly_detector_runs_ns_status", table_name="anomaly_detector_runs")
    op.drop_table("anomaly_detector_runs")
    op.drop_table("anomaly_calibration_policies")
