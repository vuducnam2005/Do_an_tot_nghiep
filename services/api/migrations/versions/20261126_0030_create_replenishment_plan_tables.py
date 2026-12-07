"""Create replenishment plans, immutable versions, allocation lines, and audit events (REPLENISH-34).

Revision ID: 20261126_0030
Revises: 20261126_0029
Create Date: 2026-11-26 12:22:00+00:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261126_0030"
down_revision = "20261126_0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "replenishment_plans",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("plan_code", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("status", sa.String(length=24), server_default=sa.text("'DRAFT'"), nullable=False),
        sa.Column("scope_mode", sa.String(length=24), nullable=False),
        sa.Column("target_location_id", sa.BigInteger(), nullable=True),
        sa.Column("category_filter", sa.String(length=120), nullable=True),
        sa.Column(
            "formula_version",
            sa.String(length=40),
            server_default=sa.text("'replenish-policy-v1.0'"),
            nullable=False,
        ),
        sa.Column("review_horizon_days", sa.Integer(), nullable=False),
        sa.Column(
            "target_service_level",
            sa.String(length=16),
            server_default=sa.text("'SL_90'"),
            nullable=False,
        ),
        sa.Column("safety_factor_z", sa.Numeric(precision=6, scale=4), nullable=False),
        sa.Column("budget_cap_vnd", sa.Numeric(precision=18, scale=0), nullable=True),
        sa.Column(
            "include_open_drafts_in_position",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "allow_internal_transfer_before_buy",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column("pinned_snapshot_id", sa.String(length=64), nullable=True),
        sa.Column("pinned_data_fingerprint", sa.String(length=128), nullable=True),
        sa.Column("pinned_forecast_suite_run_id", sa.String(length=80), nullable=True),
        sa.Column("evaluated_lines_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("actionable_lines_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("abstained_lines_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "budget_deferred_lines_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "recommended_transfer_base_qty",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "recommended_buy_base_qty",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "estimated_total_buy_cost_vnd",
            sa.Numeric(precision=18, scale=0),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("current_version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "execution_status",
            sa.String(length=24),
            server_default=sa.text("'NOT_EXECUTED'"),
            nullable=False,
        ),
        sa.Column("create_idempotency_key", sa.String(length=64), nullable=True),
        sa.Column("create_payload_hash", sa.String(length=64), nullable=True),
        sa.Column("approval_idempotency_key", sa.String(length=64), nullable=True),
        sa.Column("execution_idempotency_key", sa.String(length=64), nullable=True),
        sa.Column("linked_decision_proposal_id", sa.BigInteger(), nullable=True),
        sa.Column("outcome_evaluated_snapshot_id", sa.String(length=64), nullable=True),
        sa.Column("outcome_summary_json", sa.Text(), nullable=True),
        sa.Column("notes", sa.String(length=1000), nullable=True),
        sa.Column("decision_reason", sa.String(length=500), nullable=True),
        sa.Column("created_by_user_id", sa.BigInteger(), nullable=False),
        sa.Column("submitted_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("executed_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.ForeignKeyConstraint(["target_location_id"], ["org_locations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["linked_decision_proposal_id"],
            ["decision_proposals.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["auth_users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["submitted_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["decided_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["executed_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint("source_namespace", "plan_code", name="uq_replenishment_plans_ns_code"),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'SUPERSEDED', 'CANCELLED')",
            name="ck_replenishment_plans_status",
        ),
        sa.CheckConstraint(
            "scope_mode IN ('LOCATION', 'CHAIN_SKU')",
            name="ck_replenishment_plans_scope_mode",
        ),
        sa.CheckConstraint(
            "review_horizon_days IN (7, 14, 30)",
            name="ck_replenishment_plans_horizon",
        ),
        sa.CheckConstraint(
            "target_service_level IN ('SL_80', 'SL_90', 'SL_95')",
            name="ck_replenishment_plans_service_level",
        ),
        sa.CheckConstraint(
            "safety_factor_z > 0 AND safety_factor_z <= 4",
            name="ck_replenishment_plans_z_bounds",
        ),
        sa.CheckConstraint(
            "budget_cap_vnd IS NULL OR budget_cap_vnd >= 0",
            name="ck_replenishment_plans_budget_nonneg",
        ),
        sa.CheckConstraint("current_version >= 1", name="ck_replenishment_plans_version_pos"),
        sa.CheckConstraint(
            "execution_status IN ('NOT_EXECUTED', 'DRAFTS_CREATED')",
            name="ck_replenishment_plans_exec_status",
        ),
        sa.CheckConstraint(
            "evaluated_lines_count >= 0 AND actionable_lines_count >= 0 AND abstained_lines_count >= 0",
            name="ck_replenishment_plans_counts_nonneg",
        ),
        sa.CheckConstraint(
            "recommended_transfer_base_qty >= 0 AND recommended_buy_base_qty >= 0 AND estimated_total_buy_cost_vnd >= 0",
            name="ck_replenishment_plans_totals_nonneg",
        ),
    )
    op.create_index(
        "ix_replenishment_plans_ns_status_created",
        "replenishment_plans",
        ["source_namespace", "status", "created_at"],
    )
    op.create_index(
        "ix_replenishment_plans_ns_snap",
        "replenishment_plans",
        ["source_namespace", "pinned_snapshot_id"],
    )
    op.create_index(
        "uq_replenishment_plans_create_idem",
        "replenishment_plans",
        ["source_namespace", "create_idempotency_key"],
        unique=True,
        postgresql_where=sa.text("create_idempotency_key IS NOT NULL"),
    )
    op.create_index(
        "uq_replenishment_plans_approve_idem",
        "replenishment_plans",
        ["source_namespace", "approval_idempotency_key"],
        unique=True,
        postgresql_where=sa.text("approval_idempotency_key IS NOT NULL"),
    )
    op.create_index(
        "uq_replenishment_plans_exec_idem",
        "replenishment_plans",
        ["source_namespace", "execution_idempotency_key"],
        unique=True,
        postgresql_where=sa.text("execution_idempotency_key IS NOT NULL"),
    )

    op.create_table(
        "replenishment_plan_versions",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("plan_id", sa.BigInteger(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("change_kind", sa.String(length=32), nullable=False),
        sa.Column("pinned_snapshot_id", sa.String(length=64), nullable=True),
        sa.Column("pinned_data_fingerprint", sa.String(length=128), nullable=True),
        sa.Column("assumptions_json", sa.Text(), nullable=False),
        sa.Column("summary_json", sa.Text(), nullable=False),
        sa.Column("lines_snapshot_json", sa.Text(), nullable=False),
        sa.Column("change_note", sa.String(length=400), nullable=True),
        sa.Column("created_by_user_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["plan_id"], ["replenishment_plans.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["auth_users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint("plan_id", "version_number", name="uq_replenishment_plan_version_num"),
        sa.CheckConstraint("version_number >= 1", name="ck_replenishment_plan_version_pos"),
        sa.CheckConstraint(
            "change_kind IN ('INITIAL_COMPUTATION', 'MANAGER_ADJUSTMENT', 'SNAPSHOT_REFRESH')",
            name="ck_replenishment_plan_version_kind",
        ),
    )
    op.create_index(
        "ix_replenishment_plan_versions_plan",
        "replenishment_plan_versions",
        ["plan_id", "version_number"],
    )

    op.create_table(
        "replenishment_plan_lines",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("plan_id", sa.BigInteger(), nullable=False),
        sa.Column("line_order", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("destination_location_id", sa.BigInteger(), nullable=False),
        sa.Column("product_id", sa.BigInteger(), nullable=False),
        sa.Column("external_product_id_snapshot", sa.String(length=128), nullable=False),
        sa.Column("product_name_snapshot", sa.String(length=255), nullable=False),
        sa.Column("category_snapshot", sa.String(length=120), nullable=False),
        sa.Column("base_unit_snapshot", sa.String(length=32), nullable=False),
        sa.Column("eligibility_status", sa.String(length=40), nullable=False),
        sa.Column(
            "blocking_reasons_json",
            sa.Text(),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
        sa.Column("on_hand_qty", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("reserved_qty", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("sellable_qty", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "inbound_in_transit_qty",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "confirmed_open_po_inbound_qty",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "open_draft_po_inbound_qty",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "open_draft_transfer_inbound_qty",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "inventory_position_qty",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("forecast_scope_kind", sa.String(length=40), nullable=False),
        sa.Column("forecast_horizon_days", sa.Integer(), nullable=False),
        sa.Column("forecast_model_type", sa.String(length=64), nullable=True),
        sa.Column("forecast_window_units", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("forecast_daily_demand_rate", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column(
            "forecast_daily_uncertainty_sd",
            sa.Numeric(precision=18, scale=4),
            nullable=True,
        ),
        sa.Column("forecast_wape_pct", sa.Numeric(precision=8, scale=2), nullable=True),
        sa.Column("supplier_id", sa.BigInteger(), nullable=True),
        sa.Column("supplier_term_id", sa.BigInteger(), nullable=True),
        sa.Column("purchase_unit_snapshot", sa.String(length=32), nullable=True),
        sa.Column("unit_conversion_factor_snapshot", sa.Integer(), nullable=True),
        sa.Column("moq_purchase_units_snapshot", sa.Integer(), nullable=True),
        sa.Column("order_multiple_purchase_units_snapshot", sa.Integer(), nullable=True),
        sa.Column("lead_time_days", sa.Integer(), nullable=True),
        sa.Column("protection_window_days", sa.Integer(), nullable=True),
        sa.Column("configured_safety_stock_units", sa.Integer(), nullable=True),
        sa.Column("computed_buffer_safety_stock_units", sa.Integer(), nullable=True),
        sa.Column("effective_safety_stock_units", sa.Integer(), nullable=True),
        sa.Column("target_stock_level_units", sa.Integer(), nullable=True),
        sa.Column("raw_shortage_base_qty", sa.Integer(), nullable=True),
        sa.Column("donor_location_id", sa.BigInteger(), nullable=True),
        sa.Column("donor_surplus_available_qty", sa.Integer(), nullable=True),
        sa.Column("system_suggested_transfer_base_qty", sa.Integer(), nullable=True),
        sa.Column("unconstrained_buy_purchase_qty", sa.Integer(), nullable=True),
        sa.Column("system_suggested_buy_purchase_qty", sa.Integer(), nullable=True),
        sa.Column("system_suggested_buy_base_qty", sa.Integer(), nullable=True),
        sa.Column("rounding_uplift_base_qty", sa.Integer(), nullable=True),
        sa.Column("unit_cost_basis_source", sa.String(length=40), nullable=False),
        sa.Column(
            "verified_weighted_avg_base_cost_vnd",
            sa.Numeric(precision=18, scale=4),
            nullable=True,
        ),
        sa.Column(
            "contract_purchase_unit_price_vnd",
            sa.Numeric(precision=18, scale=2),
            nullable=True,
        ),
        sa.Column("estimated_buy_cost_vnd", sa.Numeric(precision=18, scale=0), nullable=True),
        sa.Column("manager_transfer_base_qty", sa.Integer(), nullable=True),
        sa.Column("manager_buy_purchase_qty", sa.Integer(), nullable=True),
        sa.Column("manager_buy_base_qty", sa.Integer(), nullable=True),
        sa.Column("manager_override_reason", sa.String(length=400), nullable=True),
        sa.Column("priority_score", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("priority_tier", sa.String(length=20), nullable=False),
        sa.Column("risk_level", sa.String(length=16), nullable=False),
        sa.Column(
            "risk_flags_json",
            sa.Text(),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
        sa.Column("explanation_vi", sa.Text(), nullable=False),
        sa.Column("generated_po_id", sa.BigInteger(), nullable=True),
        sa.Column("generated_transfer_id", sa.BigInteger(), nullable=True),
        sa.ForeignKeyConstraint(["plan_id"], ["replenishment_plans.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["destination_location_id"],
            ["org_locations.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["supplier_term_id"],
            ["supplier_product_terms.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(["donor_location_id"], ["org_locations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["generated_po_id"],
            ["purchase_orders.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["generated_transfer_id"],
            ["stock_transfers.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint(
            "plan_id",
            "destination_location_id",
            "product_id",
            name="uq_replenishment_plan_line_dest_prod",
        ),
        sa.CheckConstraint(
            "eligibility_status IN ('RECOMMENDED_BUY', 'RECOMMENDED_TRANSFER', 'RECOMMENDED_MIXED', 'SUFFICIENT_INVENTORY_POSITION', 'ABSTAINED_MISSING_INPUTS', 'BUDGET_DEFERRED')",
            name="ck_replenishment_line_eligibility",
        ),
        sa.CheckConstraint(
            "on_hand_qty >= 0 AND reserved_qty >= 0 AND sellable_qty >= 0 AND inbound_in_transit_qty >= 0 AND confirmed_open_po_inbound_qty >= 0 AND open_draft_po_inbound_qty >= 0 AND open_draft_transfer_inbound_qty >= 0 AND inventory_position_qty >= 0",
            name="ck_replenishment_line_pos_nonneg",
        ),
        sa.CheckConstraint(
            "priority_score >= 0 AND priority_score <= 100",
            name="ck_replenishment_line_priority_bounds",
        ),
        sa.CheckConstraint(
            "priority_tier IN ('P1_CRITICAL', 'P2_HIGH', 'P3_MODERATE')",
            name="ck_replenishment_line_tier",
        ),
        sa.CheckConstraint(
            "risk_level IN ('LOW', 'MEDIUM', 'HIGH')",
            name="ck_replenishment_line_risk",
        ),
        sa.CheckConstraint(
            "(eligibility_status <> 'ABSTAINED_MISSING_INPUTS') OR (system_suggested_transfer_base_qty IS NULL AND system_suggested_buy_base_qty IS NULL AND system_suggested_buy_purchase_qty IS NULL AND manager_transfer_base_qty IS NULL AND manager_buy_purchase_qty IS NULL)",
            name="ck_replenishment_line_abstain_null_qty",
        ),
    )
    op.create_index(
        "ix_replenishment_plan_lines_plan",
        "replenishment_plan_lines",
        ["plan_id", "line_order"],
    )

    op.create_table(
        "replenishment_plan_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("plan_id", sa.BigInteger(), nullable=False),
        sa.Column("version_number", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("payload_json", sa.Text(), nullable=True),
        sa.Column("actor_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["plan_id"], ["replenishment_plans.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.CheckConstraint(
            "event_type IN ('CREATED_DRAFT', 'ADJUSTED_VERSION', 'SNAPSHOT_REFRESHED', 'SUBMITTED', 'APPROVED', 'REJECTED', 'CANCELLED', 'DRAFTS_GENERATED', 'OUTCOME_RECORDED')",
            name="ck_replenishment_plan_event_type",
        ),
    )
    op.create_index(
        "ix_replenishment_plan_events_plan_id",
        "replenishment_plan_events",
        ["plan_id", "id"],
    )


def downgrade() -> None:
    op.drop_index("ix_replenishment_plan_events_plan_id", table_name="replenishment_plan_events")
    op.drop_table("replenishment_plan_events")

    op.drop_index("ix_replenishment_plan_lines_plan", table_name="replenishment_plan_lines")
    op.drop_table("replenishment_plan_lines")

    op.drop_index(
        "ix_replenishment_plan_versions_plan",
        table_name="replenishment_plan_versions",
    )
    op.drop_table("replenishment_plan_versions")

    op.drop_index("uq_replenishment_plans_exec_idem", table_name="replenishment_plans")
    op.drop_index("uq_replenishment_plans_approve_idem", table_name="replenishment_plans")
    op.drop_index("uq_replenishment_plans_create_idem", table_name="replenishment_plans")
    op.drop_index("ix_replenishment_plans_ns_snap", table_name="replenishment_plans")
    op.drop_index("ix_replenishment_plans_ns_status_created", table_name="replenishment_plans")
    op.drop_table("replenishment_plans")
