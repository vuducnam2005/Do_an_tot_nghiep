"""create ml registry, historical forecasts, events, and monitoring policy tables

Revision ID: 20261125_0017
Revises: 20261125_0016
Create Date: 2026-11-25 09:50:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261125_0017"
down_revision = "20261125_0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ml_suite_runs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("suite_run_id", sa.String(length=96), nullable=False),
        sa.Column(
            "run_kind",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'SCOPED_SUITE'"),
        ),
        sa.Column("lifecycle_status", sa.String(length=24), nullable=False),
        sa.Column("approval_status", sa.String(length=24), nullable=False),
        sa.Column(
            "trigger_type",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'MANUAL'"),
        ),
        sa.Column(
            "platform_job_id",
            sa.BigInteger(),
            sa.ForeignKey("platform_jobs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("snapshot_id", sa.String(length=96), nullable=False),
        sa.Column("gold_run_id", sa.String(length=96), nullable=True),
        sa.Column("data_fingerprint", sa.String(length=96), nullable=False),
        sa.Column("daily_parquet_sha256", sa.String(length=64), nullable=True),
        sa.Column("silver_parquet_sha256", sa.String(length=64), nullable=True),
        sa.Column("data_classification", sa.String(length=48), nullable=False),
        sa.Column(
            "currency",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'VND'"),
        ),
        sa.Column("store_period_start", sa.Date(), nullable=True),
        sa.Column("store_period_end", sa.Date(), nullable=True),
        sa.Column(
            "store_observed_days",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("manifest_relpath", sa.String(length=255), nullable=False),
        sa.Column("manifest_sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "ready_slots_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "insufficient_slots_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "summary_metrics_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
        sa.Column(
            "created_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "reviewed_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("review_note", sa.String(length=500), nullable=True),
        sa.Column("trained_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True),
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
            "suite_run_id",
            name="uq_ml_suite_runs_ns_run_id",
        ),
        sa.CheckConstraint(
            "run_kind IN ('SCOPED_SUITE', 'LEGACY_OVERALL')",
            name="ck_ml_suite_runs_kind",
        ),
        sa.CheckConstraint(
            "lifecycle_status IN ('CANDIDATE', 'ACTIVE_CHAMPION', 'SUPERSEDED', 'ROLLED_BACK', 'REJECTED')",
            name="ck_ml_suite_runs_lifecycle",
        ),
        sa.CheckConstraint(
            "approval_status IN ('PENDING_REVIEW', 'APPROVED', 'REJECTED', 'AUTO_INITIAL')",
            name="ck_ml_suite_runs_approval",
        ),
        sa.CheckConstraint(
            "trigger_type IN ('MANUAL', 'SCHEDULED', 'DISK_SYNC')",
            name="ck_ml_suite_runs_trigger",
        ),
        sa.CheckConstraint(
            "ready_slots_count >= 0 AND insufficient_slots_count >= 0",
            name="ck_ml_suite_runs_slot_counts",
        ),
    )
    op.create_index(
        "uq_ml_suite_runs_single_active",
        "ml_suite_runs",
        ["source_namespace", "run_kind"],
        unique=True,
        postgresql_where=sa.text("lifecycle_status = 'ACTIVE_CHAMPION'"),
    )
    op.create_index(
        "ix_ml_suite_runs_ns_trained",
        "ml_suite_runs",
        ["source_namespace", "trained_at"],
    )

    op.create_table(
        "ml_historical_forecasts",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("suite_run_id", sa.String(length=96), nullable=False),
        sa.Column("slot_key", sa.String(length=160), nullable=False),
        sa.Column("scope_type", sa.String(length=24), nullable=False),
        sa.Column("segment_key", sa.String(length=140), nullable=False),
        sa.Column("category", sa.String(length=120), nullable=True),
        sa.Column("product_id", sa.String(length=120), nullable=True),
        sa.Column("location_id", sa.String(length=64), nullable=True),
        sa.Column("target_metric", sa.String(length=24), nullable=False),
        sa.Column("unit_code", sa.String(length=24), nullable=False),
        sa.Column(
            "currency",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'VND'"),
        ),
        sa.Column("horizon", sa.Integer(), nullable=False),
        sa.Column("protocol_version", sa.String(length=64), nullable=False),
        sa.Column("model_id", sa.String(length=120), nullable=False),
        sa.Column("model_type", sa.String(length=48), nullable=False),
        sa.Column(
            "champion_is_ml",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("snapshot_id", sa.String(length=96), nullable=False),
        sa.Column("data_fingerprint", sa.String(length=96), nullable=False),
        sa.Column("cutoff_date", sa.Date(), nullable=False),
        sa.Column("forecast_start_date", sa.Date(), nullable=False),
        sa.Column("forecast_end_date", sa.Date(), nullable=False),
        sa.Column("total_predicted_value", sa.Float(), nullable=False),
        sa.Column("cv_mean_wape", sa.Float(), nullable=True),
        sa.Column("holdout_wape", sa.Float(), nullable=True),
        sa.Column("nominal_coverage", sa.Float(), nullable=True),
        sa.Column("empirical_coverage", sa.Float(), nullable=True),
        sa.Column("predictions_json", sa.Text(), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "source_namespace",
            "suite_run_id",
            "slot_key",
            name="uq_ml_hist_fc_ns_run_slot",
        ),
        sa.CheckConstraint(
            "scope_type IN ('overall', 'category', 'product', 'location')",
            name="ck_ml_hist_fc_scope",
        ),
        sa.CheckConstraint(
            "target_metric IN ('revenue', 'quantity', 'order_count')",
            name="ck_ml_hist_fc_target",
        ),
        sa.CheckConstraint(
            "horizon IN (7, 14, 30)",
            name="ck_ml_hist_fc_horizon",
        ),
        sa.CheckConstraint(
            "cutoff_date < forecast_start_date AND forecast_start_date <= forecast_end_date",
            name="ck_ml_hist_fc_strict_cutoff_order",
        ),
    )
    op.create_index(
        "ix_ml_hist_fc_lookup",
        "ml_historical_forecasts",
        [
            "source_namespace",
            "scope_type",
            "segment_key",
            "target_metric",
            "horizon",
            "cutoff_date",
        ],
    )

    op.create_table(
        "ml_registry_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("suite_run_id", sa.String(length=96), nullable=True),
        sa.Column("previous_active_run_id", sa.String(length=96), nullable=True),
        sa.Column("new_active_run_id", sa.String(length=96), nullable=True),
        sa.Column("snapshot_id", sa.String(length=96), nullable=True),
        sa.Column("data_fingerprint", sa.String(length=96), nullable=True),
        sa.Column("manifest_sha256", sa.String(length=64), nullable=True),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column(
            "details_json",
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
            "event_type IN ('RUN_REGISTERED', 'CANDIDATE_STAGED', 'RUN_APPROVED_PROMOTED', 'RUN_REJECTED', 'SUITE_ROLLED_BACK', 'POLICY_UPDATED', 'RETRAIN_SCHEDULE_CREATED')",
            name="ck_ml_registry_events_type",
        ),
    )
    op.create_index(
        "ix_ml_registry_events_ns_created",
        "ml_registry_events",
        ["source_namespace", "created_at"],
    )

    op.create_table(
        "ml_monitoring_policies",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "min_live_sample_days",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("7"),
        ),
        sa.Column(
            "degradation_wape_ratio_threshold",
            sa.Float(),
            nullable=False,
            server_default=sa.text("1.35"),
        ),
        sa.Column(
            "degradation_wape_delta_threshold",
            sa.Float(),
            nullable=False,
            server_default=sa.text("0.05"),
        ),
        sa.Column(
            "bias_alert_pct_threshold",
            sa.Float(),
            nullable=False,
            server_default=sa.text("0.20"),
        ),
        sa.Column(
            "freshness_max_age_days",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("3"),
        ),
        sa.Column(
            "require_human_review_on_retrain",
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
        sa.UniqueConstraint("source_namespace", name="uq_ml_monitoring_policies_ns"),
        sa.CheckConstraint(
            "min_live_sample_days >= 5 AND min_live_sample_days <= 60",
            name="ck_ml_mon_pol_min_days",
        ),
        sa.CheckConstraint(
            "degradation_wape_ratio_threshold >= 1.05 AND degradation_wape_ratio_threshold <= 5.0",
            name="ck_ml_mon_pol_wape_ratio",
        ),
        sa.CheckConstraint(
            "degradation_wape_delta_threshold >= 0.01 AND degradation_wape_delta_threshold <= 1.0",
            name="ck_ml_mon_pol_wape_delta",
        ),
        sa.CheckConstraint(
            "bias_alert_pct_threshold >= 0.05 AND bias_alert_pct_threshold <= 1.0",
            name="ck_ml_mon_pol_bias_pct",
        ),
        sa.CheckConstraint(
            "freshness_max_age_days >= 1 AND freshness_max_age_days <= 90",
            name="ck_ml_mon_pol_freshness_age",
        ),
        sa.CheckConstraint(
            "require_human_review_on_retrain IS TRUE",
            name="ck_ml_mon_pol_require_review",
        ),
    )


def downgrade() -> None:
    op.drop_table("ml_monitoring_policies")
    op.drop_index("ix_ml_registry_events_ns_created", table_name="ml_registry_events")
    op.drop_table("ml_registry_events")
    op.drop_index("ix_ml_hist_fc_lookup", table_name="ml_historical_forecasts")
    op.drop_table("ml_historical_forecasts")
    op.drop_index("ix_ml_suite_runs_ns_trained", table_name="ml_suite_runs")
    op.drop_index("uq_ml_suite_runs_single_active", table_name="ml_suite_runs")
    op.drop_table("ml_suite_runs")
