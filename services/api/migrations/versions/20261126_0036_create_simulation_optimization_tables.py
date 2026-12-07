"""Create simulation_studies, simulation_study_versions, simulation_allocation_lines,
simulation_comparison_sets, and simulation_audit_events tables (SIMULATION-66).

Revision ID: 20261126_0036
Revises: 20261126_0035
Create Date: 2026-11-26
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261126_0036"
down_revision = "20261126_0035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "simulation_studies",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("study_code", sa.String(length=48), nullable=False),
        sa.Column(
            "owner_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("study_kind", sa.String(length=36), nullable=False),
        sa.Column("objective_metric", sa.String(length=32), nullable=False),
        sa.Column(
            "status",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'ACTIVE'"),
        ),
        sa.Column(
            "share_mode",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'PRIVATE'"),
        ),
        sa.Column(
            "shared_roles_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
        sa.Column(
            "shared_user_ids_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
        sa.Column(
            "scope_mode",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'ALL_LOCATIONS'"),
        ),
        sa.Column("location_public_id", sa.String(length=40), nullable=True),
        sa.Column("category", sa.String(length=120), nullable=True),
        sa.Column("external_product_id", sa.String(length=128), nullable=True),
        sa.Column("pinned_snapshot_id", sa.String(length=64), nullable=True),
        sa.Column("pinned_gold_run_id", sa.String(length=64), nullable=True),
        sa.Column("pinned_source_fingerprint", sa.String(length=128), nullable=True),
        sa.Column(
            "data_classification",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'DEMO_SYNTHETIC_DATA'"),
        ),
        sa.Column("random_seed", sa.Integer(), nullable=False, server_default=sa.text("42")),
        sa.Column("num_trials", sa.Integer(), nullable=False, server_default=sa.text("2000")),
        sa.Column(
            "feasibility_status",
            sa.String(length=36),
            nullable=False,
            server_default=sa.text("'FEASIBLE'"),
        ),
        sa.Column(
            "cost_provenance_status",
            sa.String(length=36),
            nullable=False,
            server_default=sa.text("'NOT_REQUIRED_REVENUE_ONLY'"),
        ),
        sa.Column(
            "execution_mode",
            sa.String(length=40),
            nullable=False,
            server_default=sa.text("'PROPOSAL_ONLY_NO_AUTO_EXECUTION'"),
        ),
        sa.Column(
            "auto_execution_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "is_pinned_to_overview",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "current_version",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
        sa.Column(
            "linked_scenario_id",
            sa.BigInteger(),
            sa.ForeignKey("what_if_scenarios.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "linked_causal_experiment_id",
            sa.BigInteger(),
            sa.ForeignKey("causal_experiments.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "linked_decision_proposal_id",
            sa.BigInteger(),
            sa.ForeignKey("decision_proposals.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("proposal_idempotency_key", sa.String(length=80), nullable=True),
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
        sa.UniqueConstraint("public_id", name="uq_simulation_studies_public_id"),
        sa.UniqueConstraint(
            "source_namespace",
            "study_code",
            name="uq_simulation_studies_ns_code",
        ),
        sa.CheckConstraint(
            "study_kind IN ('MONTE_CARLO_SCENARIO', 'STOCK_BUDGET_OPTIMIZATION')",
            name="ck_sim_studies_kind",
        ),
        sa.CheckConstraint(
            "objective_metric IN ('REVENUE_VND', 'GROSS_PROFIT_VND', 'NET_CASH_BENEFIT_VND', 'FILL_RATE_PCT')",
            name="ck_sim_studies_objective",
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'ARCHIVED')",
            name="ck_sim_studies_status",
        ),
        sa.CheckConstraint(
            "share_mode IN ('PRIVATE', 'ROLES', 'USERS')",
            name="ck_sim_studies_share_mode",
        ),
        sa.CheckConstraint(
            "scope_mode IN ('ALL_LOCATIONS', 'SCOPED')",
            name="ck_sim_studies_scope_mode",
        ),
        sa.CheckConstraint(
            "feasibility_status IN ('FEASIBLE', 'INFEASIBLE_EMPTY_SET', 'EMPTY_ELIGIBLE_CANDIDATES')",
            name="ck_sim_studies_feasibility",
        ),
        sa.CheckConstraint(
            "cost_provenance_status IN ('NOT_REQUIRED_REVENUE_ONLY', 'VERIFIED_SYSTEM_COST', 'MIXED_DECLARED_ASSUMPTION', 'USER_DECLARED_ASSUMPTION', 'MISSING_UNVERIFIED_COST')",
            name="ck_sim_studies_cost_prov",
        ),
        sa.CheckConstraint(
            "execution_mode IN ('PROPOSAL_ONLY_NO_AUTO_EXECUTION')",
            name="ck_sim_studies_exec_mode",
        ),
        sa.CheckConstraint(
            "auto_execution_enabled IS FALSE",
            name="ck_sim_studies_never_auto_exec",
        ),
        sa.CheckConstraint(
            "random_seed >= 1 AND random_seed <= 2147483647",
            name="ck_sim_studies_seed_bounds",
        ),
        sa.CheckConstraint(
            "num_trials >= 200 AND num_trials <= 10000",
            name="ck_sim_studies_trials_bounds",
        ),
        sa.CheckConstraint(
            "current_version >= 1",
            name="ck_sim_studies_ver_pos",
        ),
    )
    op.create_index(
        "uq_simulation_studies_ns_prop_idem",
        "simulation_studies",
        ["source_namespace", "proposal_idempotency_key"],
        unique=True,
        postgresql_where=sa.text("proposal_idempotency_key IS NOT NULL"),
    )
    op.create_index(
        "ix_sim_studies_ns_status_updated",
        "simulation_studies",
        ["source_namespace", "status", "updated_at"],
    )
    op.create_index(
        "ix_sim_studies_ns_snap",
        "simulation_studies",
        ["source_namespace", "pinned_snapshot_id"],
    )

    op.create_table(
        "simulation_study_versions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column(
            "study_id",
            sa.BigInteger(),
            sa.ForeignKey("simulation_studies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("pinned_snapshot_id", sa.String(length=64), nullable=True),
        sa.Column("random_seed", sa.Integer(), nullable=False),
        sa.Column("num_trials", sa.Integer(), nullable=False),
        sa.Column("scope_filters_json", sa.Text(), nullable=False),
        sa.Column("assumptions_json", sa.Text(), nullable=False),
        sa.Column("baseline_actuals_json", sa.Text(), nullable=False),
        sa.Column("simulated_summary_json", sa.Text(), nullable=False),
        sa.Column("histogram_and_tornado_json", sa.Text(), nullable=False),
        sa.Column("constraint_verification_json", sa.Text(), nullable=False),
        sa.Column("policy_benchmarks_json", sa.Text(), nullable=False),
        sa.Column("ai_explanation_json", sa.Text(), nullable=True),
        sa.Column("expected_outcome_value", sa.Numeric(18, 2), nullable=False),
        sa.Column("p05_var95_value", sa.Numeric(18, 2), nullable=False),
        sa.Column("p50_median_value", sa.Numeric(18, 2), nullable=False),
        sa.Column("p95_best_value", sa.Numeric(18, 2), nullable=False),
        sa.Column("cvar95_value", sa.Numeric(18, 2), nullable=False),
        sa.Column("downside_prob_pct", sa.Numeric(6, 2), nullable=False),
        sa.Column("risk_adjusted_score_balanced", sa.Numeric(18, 2), nullable=False),
        sa.Column("budget_cap_vnd", sa.Numeric(18, 0), nullable=True),
        sa.Column(
            "allocated_budget_vnd",
            sa.Numeric(18, 0),
            nullable=False,
            server_default=sa.text("0"),
        ),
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
        sa.UniqueConstraint("public_id", name="uq_sim_study_versions_public_id"),
        sa.UniqueConstraint(
            "study_id",
            "version_number",
            name="uq_sim_study_versions_num",
        ),
        sa.CheckConstraint(
            "version_number >= 1",
            name="ck_sim_study_versions_num_pos",
        ),
        sa.CheckConstraint(
            "budget_cap_vnd IS NULL OR budget_cap_vnd >= 0",
            name="ck_sim_study_ver_budget_nonneg",
        ),
        sa.CheckConstraint(
            "allocated_budget_vnd >= 0",
            name="ck_sim_study_ver_alloc_nonneg",
        ),
        sa.CheckConstraint(
            "budget_cap_vnd IS NULL OR allocated_budget_vnd <= budget_cap_vnd",
            name="ck_sim_study_ver_no_budget_exceed",
        ),
        sa.CheckConstraint(
            "downside_prob_pct >= 0 AND downside_prob_pct <= 100",
            name="ck_sim_study_ver_downside_bounds",
        ),
    )
    op.create_index(
        "ix_sim_study_versions_study_ver",
        "simulation_study_versions",
        ["study_id", "version_number"],
    )

    op.create_table(
        "simulation_allocation_lines",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column(
            "version_id",
            sa.BigInteger(),
            sa.ForeignKey("simulation_study_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("line_order", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column(
            "destination_location_id",
            sa.BigInteger(),
            sa.ForeignKey("org_locations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            sa.BigInteger(),
            sa.ForeignKey("products.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("external_product_id_snapshot", sa.String(length=128), nullable=False),
        sa.Column("product_name_snapshot", sa.String(length=255), nullable=False),
        sa.Column("category_snapshot", sa.String(length=120), nullable=False),
        sa.Column("base_unit_snapshot", sa.String(length=32), nullable=False),
        sa.Column("eligibility_status", sa.String(length=36), nullable=False),
        sa.Column("cost_provenance", sa.String(length=32), nullable=False),
        sa.Column("lead_time_provenance", sa.String(length=32), nullable=False),
        sa.Column(
            "inventory_position_qty",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "expected_demand_units",
            sa.Numeric(18, 2),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("lead_time_days", sa.Integer(), nullable=True),
        sa.Column(
            "unit_selling_price_vnd",
            sa.Numeric(18, 0),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("unit_cost_base_vnd", sa.Numeric(18, 2), nullable=True),
        sa.Column("moq_base_units", sa.Integer(), nullable=True),
        sa.Column("order_multiple_base_units", sa.Integer(), nullable=True),
        sa.Column(
            "recommended_transfer_qty",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "recommended_buy_base_qty",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "recommended_promo_budget_vnd",
            sa.Numeric(18, 0),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "allocated_spend_vnd",
            sa.Numeric(18, 0),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "expected_net_benefit_vnd",
            sa.Numeric(18, 0),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "simulated_fill_rate_pct",
            sa.Numeric(6, 2),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "simulated_stockout_prob_pct",
            sa.Numeric(6, 2),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "simple_policy_buy_base_qty",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "simple_policy_net_benefit_vnd",
            sa.Numeric(18, 0),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("blocking_or_note_vi", sa.String(length=400), nullable=True),
        sa.UniqueConstraint("public_id", name="uq_sim_alloc_lines_public_id"),
        sa.UniqueConstraint(
            "version_id",
            "destination_location_id",
            "product_id",
            name="uq_sim_alloc_lines_ver_loc_prod",
        ),
        sa.CheckConstraint(
            "eligibility_status IN ('ALLOCATED_OPTIMAL', 'ZERO_ALLOCATION_FEASIBLE', 'EXCLUDED_MISSING_INPUTS', 'INFEASIBLE_BLOCKED')",
            name="ck_sim_alloc_lines_eligibility",
        ),
        sa.CheckConstraint(
            "cost_provenance IN ('VERIFIED_SYSTEM_COST', 'USER_DECLARED_ASSUMPTION', 'MISSING')",
            name="ck_sim_alloc_lines_cost_prov",
        ),
        sa.CheckConstraint(
            "lead_time_provenance IN ('SUPPLIER_TERM', 'USER_DECLARED_ASSUMPTION', 'MISSING')",
            name="ck_sim_alloc_lines_lead_prov",
        ),
        sa.CheckConstraint(
            "inventory_position_qty >= 0 AND recommended_transfer_qty >= 0 AND recommended_buy_base_qty >= 0 AND recommended_promo_budget_vnd >= 0 AND allocated_spend_vnd >= 0 AND simple_policy_buy_base_qty >= 0",
            name="ck_sim_alloc_lines_nonneg",
        ),
    )
    op.create_index(
        "ix_sim_alloc_lines_ver_order",
        "simulation_allocation_lines",
        ["version_id", "line_order"],
    )

    op.create_table(
        "simulation_comparison_sets",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "owner_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("risk_aversion_profile", sa.String(length=24), nullable=False),
        sa.Column("risk_aversion_lambda", sa.Numeric(5, 2), nullable=False),
        sa.Column("compared_study_ids_json", sa.Text(), nullable=False),
        sa.Column("recommended_study_public_id", sa.String(length=32), nullable=True),
        sa.Column("comparison_payload_json", sa.Text(), nullable=False),
        sa.Column("ai_explanation_json", sa.Text(), nullable=True),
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
        sa.UniqueConstraint("public_id", name="uq_sim_comp_sets_public_id"),
        sa.CheckConstraint(
            "risk_aversion_profile IN ('RISK_NEUTRAL', 'BALANCED', 'CONSERVATIVE')",
            name="ck_sim_comp_profile",
        ),
        sa.CheckConstraint(
            "risk_aversion_lambda >= 0 AND risk_aversion_lambda <= 2",
            name="ck_sim_comp_lambda_bounds",
        ),
    )
    op.create_index(
        "ix_sim_comp_ns_owner_created",
        "simulation_comparison_sets",
        ["source_namespace", "owner_user_id", "created_at"],
    )

    op.create_table(
        "simulation_audit_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "study_id",
            sa.BigInteger(),
            sa.ForeignKey("simulation_studies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_number", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("event_type", sa.String(length=48), nullable=False),
        sa.Column(
            "actor_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("note_vi", sa.String(length=400), nullable=True),
        sa.Column(
            "metadata_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("public_id", name="uq_sim_audit_events_public_id"),
    )
    op.create_index(
        "ix_sim_audit_study_created",
        "simulation_audit_events",
        ["study_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_sim_audit_study_created", table_name="simulation_audit_events")
    op.drop_table("simulation_audit_events")

    op.drop_index("ix_sim_comp_ns_owner_created", table_name="simulation_comparison_sets")
    op.drop_table("simulation_comparison_sets")

    op.drop_index("ix_sim_alloc_lines_ver_order", table_name="simulation_allocation_lines")
    op.drop_table("simulation_allocation_lines")

    op.drop_index("ix_sim_study_versions_study_ver", table_name="simulation_study_versions")
    op.drop_table("simulation_study_versions")

    op.drop_index("ix_sim_studies_ns_snap", table_name="simulation_studies")
    op.drop_index("ix_sim_studies_ns_status_updated", table_name="simulation_studies")
    op.drop_index("uq_simulation_studies_ns_prop_idem", table_name="simulation_studies")
    op.drop_table("simulation_studies")
