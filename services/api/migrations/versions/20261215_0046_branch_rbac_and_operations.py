"""Add branch RBAC roles (branch_manager, branch_staff) and branch operational tables (V5-P3).

Revision ID: 20261215_0046
Revises: 20261214_0045
Create Date: 2026-12-14 01:00:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261215_0046"
down_revision = "20261214_0045"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_auth_users_valid_role", "auth_users", type_="check")
    op.create_check_constraint(
        "ck_auth_users_valid_role",
        "auth_users",
        "role IN ('admin', 'manager', 'branch_manager', 'branch_staff', 'analyst', 'viewer')",
    )
    op.create_check_constraint(
        "ck_auth_users_branch_roles_scoped",
        "auth_users",
        "role NOT IN ('branch_manager', 'branch_staff') OR location_access_mode = 'SCOPED'",
    )

    op.create_table(
        "branch_daily_closings",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "location_id",
            sa.BigInteger(),
            sa.ForeignKey("org_locations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("closing_date", sa.Date(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'DRAFT'"),
        ),
        sa.Column(
            "system_orders_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "system_gross_revenue_vnd",
            sa.Numeric(precision=18, scale=0),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "system_returns_amount_vnd",
            sa.Numeric(precision=18, scale=0),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "system_net_revenue_vnd",
            sa.Numeric(precision=18, scale=0),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("system_cogs_vnd", sa.Numeric(precision=18, scale=0), nullable=True),
        sa.Column("system_gross_profit_vnd", sa.Numeric(precision=18, scale=0), nullable=True),
        sa.Column(
            "cost_coverage_pct",
            sa.Numeric(precision=6, scale=2),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "declared_cash_vnd",
            sa.Numeric(precision=18, scale=0),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "declared_transfer_vnd",
            sa.Numeric(precision=18, scale=0),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "variance_vnd",
            sa.Numeric(precision=18, scale=0),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("variance_note", sa.String(length=500), nullable=True),
        sa.Column("operational_notes", sa.Text(), nullable=True),
        sa.Column(
            "submitted_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "reviewed_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.String(length=500), nullable=True),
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
            "location_id",
            "closing_date",
            name="uq_branch_daily_closings_ns_loc_date",
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'SUBMITTED', 'VERIFIED', 'DISCREPANCY_FLAGGED')",
            name="ck_branch_daily_closings_status",
        ),
        sa.CheckConstraint("system_orders_count >= 0", name="ck_bdc_orders_nonneg"),
        sa.CheckConstraint("system_gross_revenue_vnd >= 0", name="ck_bdc_gross_rev_nonneg"),
        sa.CheckConstraint("system_returns_amount_vnd >= 0", name="ck_bdc_returns_nonneg"),
        sa.CheckConstraint(
            "system_cogs_vnd IS NULL OR system_cogs_vnd >= 0",
            name="ck_bdc_cogs_nonneg",
        ),
        sa.CheckConstraint(
            "cost_coverage_pct >= 0 AND cost_coverage_pct <= 100",
            name="ck_bdc_cost_cov_bounds",
        ),
        sa.CheckConstraint("declared_cash_vnd >= 0", name="ck_bdc_cash_nonneg"),
        sa.CheckConstraint("declared_transfer_vnd >= 0", name="ck_bdc_transfer_nonneg"),
    )
    op.create_index(
        "ix_branch_daily_closings_ns_date_status",
        "branch_daily_closings",
        ["source_namespace", "closing_date", "status"],
    )
    op.create_index(
        "ix_branch_daily_closings_loc_date",
        "branch_daily_closings",
        ["location_id", "closing_date"],
    )

    op.create_table(
        "branch_operational_requests",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "location_id",
            sa.BigInteger(),
            sa.ForeignKey("org_locations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("request_type", sa.String(length=40), nullable=False),
        sa.Column(
            "status",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'PENDING_APPROVAL'"),
        ),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("reason_vi", sa.Text(), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("estimated_value_vnd", sa.Numeric(precision=18, scale=0), nullable=True),
        sa.Column(
            "requested_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "decided_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("decision_note", sa.String(length=500), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("linked_artifact_type", sa.String(length=40), nullable=True),
        sa.Column("linked_artifact_id", sa.String(length=64), nullable=True),
        sa.Column("idempotency_key", sa.String(length=64), nullable=True),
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
            "request_type IN ('REPLENISHMENT_REQUEST', 'STOCK_TRANSFER_REQUEST', "
            "'LOCAL_PRICE_CHANGE', 'STAFF_ACCOUNT_REQUEST')",
            name="ck_branch_op_req_type",
        ),
        sa.CheckConstraint(
            "status IN ('PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'CANCELLED')",
            name="ck_branch_op_req_status",
        ),
        sa.CheckConstraint(
            "estimated_value_vnd IS NULL OR estimated_value_vnd >= 0",
            name="ck_branch_op_req_est_val_nonneg",
        ),
    )
    op.create_index(
        "uq_branch_op_req_ns_idem",
        "branch_operational_requests",
        ["source_namespace", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.create_index(
        "ix_branch_op_req_ns_status_created",
        "branch_operational_requests",
        ["source_namespace", "status", "created_at"],
    )
    op.create_index(
        "ix_branch_op_req_loc_status",
        "branch_operational_requests",
        ["location_id", "status"],
    )

    op.create_table(
        "branch_price_overrides",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "location_id",
            sa.BigInteger(),
            sa.ForeignKey("org_locations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            sa.BigInteger(),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("override_selling_price", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column(
            "approved_request_id",
            sa.BigInteger(),
            sa.ForeignKey("branch_operational_requests.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "approved_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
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
        sa.CheckConstraint(
            "override_selling_price >= 0",
            name="ck_bpo_selling_price_nonneg",
        ),
        sa.CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="ck_bpo_effective_dates",
        ),
    )
    op.create_index(
        "ix_branch_price_overrides_ns_loc_prod_active",
        "branch_price_overrides",
        ["source_namespace", "location_id", "product_id", "is_active"],
    )


def downgrade() -> None:
    op.drop_index("ix_branch_price_overrides_ns_loc_prod_active", table_name="branch_price_overrides")
    op.drop_table("branch_price_overrides")

    op.drop_index("ix_branch_op_req_loc_status", table_name="branch_operational_requests")
    op.drop_index("ix_branch_op_req_ns_status_created", table_name="branch_operational_requests")
    op.drop_index("uq_branch_op_req_ns_idem", table_name="branch_operational_requests")
    op.drop_table("branch_operational_requests")

    op.drop_index("ix_branch_daily_closings_loc_date", table_name="branch_daily_closings")
    op.drop_index("ix_branch_daily_closings_ns_date_status", table_name="branch_daily_closings")
    op.drop_table("branch_daily_closings")

    op.drop_constraint("ck_auth_users_branch_roles_scoped", "auth_users", type_="check")
    op.execute(
        sa.text(
            "UPDATE auth_users SET role = 'manager' WHERE role = 'branch_manager'"
        )
    )
    op.execute(
        sa.text(
            "UPDATE auth_users SET role = 'viewer' WHERE role = 'branch_staff'"
        )
    )
    op.drop_constraint("ck_auth_users_valid_role", "auth_users", type_="check")
    op.create_check_constraint(
        "ck_auth_users_valid_role",
        "auth_users",
        "role IN ('admin', 'manager', 'analyst', 'viewer')",
    )
