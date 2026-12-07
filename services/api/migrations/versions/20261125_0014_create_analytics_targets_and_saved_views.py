"""create business targets and analytics saved views

Revision ID: 20261125_0014
Revises: 20261125_0013
Create Date: 2026-11-25 01:41:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261125_0014"
down_revision = "20261125_0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "business_targets",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column(
            "period_type",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'MONTH'"),
        ),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("location_id", sa.String(length=36), nullable=True),
        sa.Column("category", sa.String(length=120), nullable=True),
        sa.Column("target_revenue_vnd", sa.BigInteger(), nullable=False),
        sa.Column("target_orders", sa.Integer(), nullable=True),
        sa.Column("target_units", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'ACTIVE'"),
        ),
        sa.Column("notes", sa.String(length=500), nullable=True),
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
            "period_type IN ('MONTH', 'QUARTER', 'YEAR', 'CUSTOM')",
            name="ck_business_targets_period_type",
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'ARCHIVED')",
            name="ck_business_targets_status",
        ),
        sa.CheckConstraint(
            "period_end >= period_start",
            name="ck_business_targets_period_order",
        ),
        sa.CheckConstraint(
            "target_revenue_vnd > 0",
            name="ck_business_targets_revenue_pos",
        ),
        sa.CheckConstraint(
            "target_orders IS NULL OR target_orders > 0",
            name="ck_business_targets_orders_pos",
        ),
        sa.CheckConstraint(
            "target_units IS NULL OR target_units > 0",
            name="ck_business_targets_units_pos",
        ),
    )
    op.create_index(
        "ix_business_targets_ns_status_dates",
        "business_targets",
        ["source_namespace", "status", "period_start", "period_end"],
    )

    op.create_table(
        "analytics_saved_views",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "owner_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("view_name", sa.String(length=120), nullable=False),
        sa.Column(
            "is_shared",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("filters_json", sa.Text(), nullable=False),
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
            "view_name",
            name="uq_analytics_saved_view_owner_name",
        ),
    )
    op.create_index(
        "ix_analytics_saved_views_ns_shared",
        "analytics_saved_views",
        ["source_namespace", "is_shared"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_analytics_saved_views_ns_shared",
        table_name="analytics_saved_views",
    )
    op.drop_table("analytics_saved_views")
    op.drop_index(
        "ix_business_targets_ns_status_dates",
        table_name="business_targets",
    )
    op.drop_table("business_targets")
