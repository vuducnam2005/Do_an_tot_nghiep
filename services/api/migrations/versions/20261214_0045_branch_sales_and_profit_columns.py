"""Add explicit branch attribution (location_id) and line cost/profit snapshot columns to sales tables (V5-P1).

Revision ID: 20261214_0045
Revises: 20261128_0044
Create Date: 2026-12-13 23:10:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261214_0045"
down_revision = "20261128_0044"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "sales_import_batches",
        sa.Column(
            "default_location_id",
            sa.BigInteger(),
            sa.ForeignKey("org_locations.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )

    op.add_column(
        "sales_orders",
        sa.Column(
            "location_id",
            sa.BigInteger(),
            sa.ForeignKey("org_locations.id", ondelete="RESTRICT"),
            nullable=True,
        ),
    )
    op.add_column(
        "sales_orders",
        sa.Column(
            "branch_attribution_basis",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'UNMAPPED'"),
        ),
    )
    op.create_check_constraint(
        "ck_sales_orders_branch_attribution",
        "sales_orders",
        "branch_attribution_basis IN ("
        "'EXPLICIT_ORDER', 'OPERATIONAL_POS', 'CHANNEL_MAPPING', "
        "'HISTORICAL_SYNTHETIC_SPLIT', 'UNMAPPED'"
        ")",
    )
    op.create_index(
        "ix_sales_orders_ns_loc_date",
        "sales_orders",
        ["source_namespace", "location_id", "order_date"],
    )

    op.add_column(
        "sales_order_items",
        sa.Column("unit_cost_snapshot", sa.Numeric(precision=18, scale=2), nullable=True),
    )
    op.add_column(
        "sales_order_items",
        sa.Column("line_cogs", sa.Numeric(precision=18, scale=0), nullable=True),
    )
    op.add_column(
        "sales_order_items",
        sa.Column("line_gross_profit", sa.Numeric(precision=18, scale=0), nullable=True),
    )
    op.add_column(
        "sales_order_items",
        sa.Column(
            "cost_basis_source",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'UNVERIFIED_MISSING_COST'"),
        ),
    )
    op.create_check_constraint(
        "ck_sales_order_items_cost_nonneg",
        "sales_order_items",
        "unit_cost_snapshot IS NULL OR unit_cost_snapshot >= 0",
    )
    op.create_check_constraint(
        "ck_sales_order_items_cogs_nonneg",
        "sales_order_items",
        "line_cogs IS NULL OR line_cogs >= 0",
    )
    op.create_check_constraint(
        "ck_sales_order_items_cost_basis",
        "sales_order_items",
        "cost_basis_source IN ('VERIFIED_LEDGER_WAC', 'CATALOG_REFERENCE_COST', 'UNVERIFIED_MISSING_COST')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_sales_order_items_cost_basis", "sales_order_items", type_="check")
    op.drop_constraint("ck_sales_order_items_cogs_nonneg", "sales_order_items", type_="check")
    op.drop_constraint("ck_sales_order_items_cost_nonneg", "sales_order_items", type_="check")
    op.drop_column("sales_order_items", "cost_basis_source")
    op.drop_column("sales_order_items", "line_gross_profit")
    op.drop_column("sales_order_items", "line_cogs")
    op.drop_column("sales_order_items", "unit_cost_snapshot")

    op.drop_index("ix_sales_orders_ns_loc_date", table_name="sales_orders")
    op.drop_constraint("ck_sales_orders_branch_attribution", "sales_orders", type_="check")
    op.drop_column("sales_orders", "branch_attribution_basis")
    op.drop_column("sales_orders", "location_id")

    op.drop_column("sales_import_batches", "default_location_id")
