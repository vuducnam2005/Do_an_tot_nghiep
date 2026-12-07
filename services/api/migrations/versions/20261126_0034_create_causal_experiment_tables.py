"""Create normalized 3NF causal experimentation, protocol, unit assignment, and impact analysis tables (CAUSAL-64).

Revision ID: 20261126_0034
Revises: 20261126_0033
Create Date: 2026-11-26 20:15:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261126_0034"
down_revision = "20261126_0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "causal_experiments",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("experiment_code", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("hypothesis_vi", sa.String(length=600), nullable=False),
        sa.Column("study_design", sa.String(length=36), nullable=False),
        sa.Column("assignment_unit", sa.String(length=24), nullable=False),
        sa.Column("status", sa.String(length=24), server_default=sa.text("'DRAFT'"), nullable=False),
        sa.Column("randomization_provenance", sa.String(length=40), nullable=False),
        sa.Column(
            "data_classification",
            sa.String(length=32),
            server_default=sa.text("'DEMO_SYNTHETIC_DATA'"),
            nullable=False,
        ),
        sa.Column(
            "scope_mode",
            sa.String(length=20),
            server_default=sa.text("'ALL_LOCATIONS'"),
            nullable=False,
        ),
        sa.Column("location_public_id", sa.String(length=40), nullable=True),
        sa.Column("category", sa.String(length=120), nullable=True),
        sa.Column("external_product_id", sa.String(length=128), nullable=True),
        sa.Column("linked_campaign_id", sa.BigInteger(), nullable=True),
        sa.Column("linked_decision_proposal_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "current_protocol_version",
            sa.Integer(),
            server_default=sa.text("1"),
            nullable=False,
        ),
        sa.Column("pinned_snapshot_id", sa.String(length=64), nullable=True),
        sa.Column("created_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "study_design IN ('RANDOMIZED_AB', 'DIFFERENCE_IN_DIFFERENCES', 'PROPENSITY_DOUBLY_ROBUST', 'PRICE_ELASTICITY_PANEL')",
            name="ck_causal_experiments_design",
        ),
        sa.CheckConstraint(
            "assignment_unit IN ('CUSTOMER', 'STORE_DAY', 'ORDER_SESSION', 'PRODUCT_DAY')",
            name="ck_causal_experiments_unit",
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'RUNNING', 'COMPLETED', 'ARCHIVED', 'CANCELLED')",
            name="ck_causal_experiments_status",
        ),
        sa.CheckConstraint(
            "randomization_provenance IN ('EXPLICIT_RANDOMIZED_ASSIGNMENT', 'QUASI_EXPERIMENTAL_OBSERVED', 'SYNTHETIC_SEEDED_RESEARCH')",
            name="ck_causal_experiments_provenance",
        ),
        sa.CheckConstraint(
            "data_classification IN ('REAL_DATA', 'DEMO_SYNTHETIC_DATA', 'EXTERNAL_RESEARCH_DATA')",
            name="ck_causal_experiments_classification",
        ),
        sa.CheckConstraint(
            "scope_mode IN ('ALL_LOCATIONS', 'SCOPED')",
            name="ck_causal_experiments_scope_mode",
        ),
        sa.CheckConstraint(
            "current_protocol_version >= 1",
            name="ck_causal_experiments_protocol_ver_pos",
        ),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["linked_campaign_id"], ["marketing_campaigns.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["linked_decision_proposal_id"], ["decision_proposals.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint(
            "source_namespace", "experiment_code", name="uq_causal_experiments_ns_code"
        ),
    )
    op.create_index(
        "ix_causal_experiments_ns_status",
        "causal_experiments",
        ["source_namespace", "status", "updated_at"],
    )
    op.create_index(
        "ix_causal_experiments_ns_loc",
        "causal_experiments",
        ["source_namespace", "location_public_id"],
    )
    op.create_index(
        "ix_causal_experiments_ns_snap",
        "causal_experiments",
        ["source_namespace", "pinned_snapshot_id"],
    )

    op.create_table(
        "causal_analysis_protocols",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("experiment_id", sa.BigInteger(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("estimand_type", sa.String(length=32), nullable=False),
        sa.Column("primary_outcome_metric", sa.String(length=40), nullable=False),
        sa.Column(
            "secondary_metrics_json",
            sa.Text(),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
        sa.Column("target_population_vi", sa.String(length=300), nullable=False),
        sa.Column("treatment_definition_vi", sa.String(length=300), nullable=False),
        sa.Column("control_definition_vi", sa.String(length=300), nullable=False),
        sa.Column(
            "treatment_allocation_pct",
            sa.Numeric(precision=5, scale=2),
            server_default=sa.text("50.00"),
            nullable=False,
        ),
        sa.Column(
            "alpha",
            sa.Numeric(precision=5, scale=4),
            server_default=sa.text("0.0500"),
            nullable=False,
        ),
        sa.Column(
            "power_target",
            sa.Numeric(precision=5, scale=4),
            server_default=sa.text("0.8000"),
            nullable=False,
        ),
        sa.Column("mde_abs_value", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("baseline_mean_est", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("baseline_std_est", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("required_sample_per_arm", sa.Integer(), nullable=True),
        sa.Column(
            "multiple_testing_method",
            sa.String(length=32),
            server_default=sa.text("'HOLM_BONFERRONI'"),
            nullable=False,
        ),
        sa.Column("pre_period_start", sa.Date(), nullable=False),
        sa.Column("pre_period_end", sa.Date(), nullable=False),
        sa.Column("post_period_start", sa.Date(), nullable=False),
        sa.Column("post_period_end", sa.Date(), nullable=False),
        sa.Column(
            "assumptions_checklist_json",
            sa.Text(),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
        sa.Column("change_note", sa.String(length=300), nullable=True),
        sa.Column("created_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("version_number >= 1", name="ck_causal_protocols_ver_pos"),
        sa.CheckConstraint(
            "estimand_type IN ('ITT', 'ATE', 'ATT', 'PRICE_ELASTICITY_LOG_LOG')",
            name="ck_causal_protocols_estimand",
        ),
        sa.CheckConstraint(
            "primary_outcome_metric IN ('NET_REVENUE_AFTER_RETURNS_VND', 'VERIFIED_GROSS_PROFIT_VND', 'CONVERSION_RATE', 'UNITS_SOLD')",
            name="ck_causal_protocols_outcome_metric",
        ),
        sa.CheckConstraint(
            "treatment_allocation_pct >= 5.00 AND treatment_allocation_pct <= 95.00",
            name="ck_causal_protocols_alloc_bounds",
        ),
        sa.CheckConstraint(
            "alpha >= 0.0010 AND alpha <= 0.2000",
            name="ck_causal_protocols_alpha_bounds",
        ),
        sa.CheckConstraint(
            "power_target >= 0.5000 AND power_target <= 0.9900",
            name="ck_causal_protocols_power_bounds",
        ),
        sa.CheckConstraint(
            "multiple_testing_method IN ('HOLM_BONFERRONI', 'BONFERRONI', 'NONE_SINGLE_OUTCOME')",
            name="ck_causal_protocols_mht_method",
        ),
        sa.CheckConstraint(
            "pre_period_end >= pre_period_start AND post_period_start > pre_period_end AND post_period_end >= post_period_start",
            name="ck_causal_protocols_non_overlapping_windows",
        ),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["experiment_id"], ["causal_experiments.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint(
            "experiment_id", "version_number", name="uq_causal_protocols_exp_ver"
        ),
    )
    op.create_index(
        "ix_causal_protocols_exp_ver",
        "causal_analysis_protocols",
        ["experiment_id", "version_number"],
    )

    op.create_table(
        "causal_experiment_units",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("experiment_id", sa.BigInteger(), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("unit_key", sa.String(length=120), nullable=False),
        sa.Column("arm", sa.String(length=16), nullable=False),
        sa.Column("assigned_propensity", sa.Numeric(precision=6, scale=4), nullable=True),
        sa.Column(
            "exposed",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("location_public_id", sa.String(length=40), nullable=True),
        sa.Column("segment_key", sa.String(length=40), nullable=True),
        sa.Column("observed_date", sa.Date(), nullable=True),
        sa.Column(
            "pre_net_revenue_vnd",
            sa.Numeric(precision=18, scale=0),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "pre_orders_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "pre_units_sold",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("pre_recency_days", sa.Integer(), nullable=True),
        sa.Column(
            "post_net_revenue_vnd",
            sa.Numeric(precision=18, scale=0),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "post_verified_gross_profit_vnd",
            sa.Numeric(precision=18, scale=0),
            nullable=True,
        ),
        sa.Column(
            "post_orders_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "post_units_sold",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "post_returned_vnd",
            sa.Numeric(precision=18, scale=0),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "campaign_cost_allocated_vnd",
            sa.Numeric(precision=18, scale=0),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("unit_price_vnd", sa.Numeric(precision=18, scale=0), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("arm IN ('CONTROL', 'TREATMENT')", name="ck_causal_units_arm"),
        sa.CheckConstraint(
            "assigned_propensity IS NULL OR (assigned_propensity > 0.0000 AND assigned_propensity < 1.0000)",
            name="ck_causal_units_propensity_open_interval",
        ),
        sa.CheckConstraint(
            "pre_net_revenue_vnd >= 0 AND post_net_revenue_vnd >= 0 AND post_returned_vnd >= 0 AND campaign_cost_allocated_vnd >= 0",
            name="ck_causal_units_money_nonneg",
        ),
        sa.CheckConstraint(
            "pre_orders_count >= 0 AND pre_units_sold >= 0 AND post_orders_count >= 0 AND post_units_sold >= 0",
            name="ck_causal_units_counts_nonneg",
        ),
        sa.ForeignKeyConstraint(
            ["experiment_id"], ["causal_experiments.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint(
            "experiment_id", "unit_key", name="uq_causal_units_exp_key"
        ),
    )
    op.create_index(
        "ix_causal_units_exp_arm",
        "causal_experiment_units",
        ["experiment_id", "arm"],
    )

    op.create_table(
        "causal_analysis_runs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("experiment_id", sa.BigInteger(), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("protocol_version_number", sa.Integer(), nullable=False),
        sa.Column("estimator_method", sa.String(length=36), nullable=False),
        sa.Column("analysis_status", sa.String(length=32), nullable=False),
        sa.Column(
            "uses_forecast_band_as_effect_ci",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "is_randomized_evidence",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("sample_size_control", sa.Integer(), nullable=False),
        sa.Column("sample_size_treatment", sa.Integer(), nullable=False),
        sa.Column("control_mean", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("treatment_mean", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("point_estimate", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("std_error", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column(
            "ci_level_pct",
            sa.Numeric(precision=5, scale=2),
            server_default=sa.text("95.00"),
            nullable=False,
        ),
        sa.Column("ci_lower", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("ci_upper", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("raw_p_value", sa.Numeric(precision=10, scale=6), nullable=True),
        sa.Column("adjusted_p_value", sa.Numeric(precision=10, scale=6), nullable=True),
        sa.Column("relative_lift_pct", sa.Numeric(precision=10, scale=4), nullable=True),
        sa.Column(
            "outcome_unit",
            sa.String(length=16),
            server_default=sa.text("'VND'"),
            nullable=False,
        ),
        sa.Column(
            "diagnostics_json",
            sa.Text(),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            "secondary_effects_json",
            sa.Text(),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
        sa.Column(
            "heterogeneous_effects_json",
            sa.Text(),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
        sa.Column(
            "policy_evaluation_json",
            sa.Text(),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("evaluated_snapshot_id", sa.String(length=64), nullable=True),
        sa.Column("summary_vi", sa.Text(), nullable=False),
        sa.Column("created_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "estimator_method IN ('AB_WELCH_CUPED', 'DID_PANEL_CLUSTER', 'AIPW_DOUBLY_ROBUST', 'LOG_LOG_FE_ELASTICITY')",
            name="ck_causal_runs_estimator",
        ),
        sa.CheckConstraint(
            "analysis_status IN ('VALIDATED_READY', 'ASSUMPTION_WARNING', 'BLOCKED_INVALID_DESIGN', 'INSUFFICIENT_SAMPLE')",
            name="ck_causal_runs_status",
        ),
        sa.CheckConstraint(
            "uses_forecast_band_as_effect_ci IS FALSE",
            name="ck_causal_runs_never_forecast_band",
        ),
        sa.CheckConstraint(
            "sample_size_control >= 0 AND sample_size_treatment >= 0",
            name="ck_causal_runs_sample_nonneg",
        ),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["experiment_id"], ["causal_experiments.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
    )
    op.create_index(
        "ix_causal_runs_exp_created",
        "causal_analysis_runs",
        ["experiment_id", "created_at"],
    )
    op.create_index(
        "ix_causal_runs_ns_snap",
        "causal_analysis_runs",
        ["source_namespace", "evaluated_snapshot_id"],
    )

    op.create_table(
        "causal_experiment_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("experiment_id", sa.BigInteger(), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("actor_user_id", sa.BigInteger(), nullable=True),
        sa.Column("note_vi", sa.String(length=500), nullable=True),
        sa.Column(
            "metadata_json",
            sa.Text(),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["experiment_id"], ["causal_experiments.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
    )
    op.create_index(
        "ix_causal_events_exp_created",
        "causal_experiment_events",
        ["experiment_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_causal_events_exp_created", table_name="causal_experiment_events")
    op.drop_table("causal_experiment_events")
    op.drop_index("ix_causal_runs_ns_snap", table_name="causal_analysis_runs")
    op.drop_index("ix_causal_runs_exp_created", table_name="causal_analysis_runs")
    op.drop_table("causal_analysis_runs")
    op.drop_index("ix_causal_units_exp_arm", table_name="causal_experiment_units")
    op.drop_table("causal_experiment_units")
    op.drop_index("ix_causal_protocols_exp_ver", table_name="causal_analysis_protocols")
    op.drop_table("causal_analysis_protocols")
    op.drop_index("ix_causal_experiments_ns_snap", table_name="causal_experiments")
    op.drop_index("ix_causal_experiments_ns_loc", table_name="causal_experiments")
    op.drop_index("ix_causal_experiments_ns_status", table_name="causal_experiments")
    op.drop_table("causal_experiments")
