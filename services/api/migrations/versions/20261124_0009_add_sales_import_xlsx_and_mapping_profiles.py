"""add sales import xlsx fields and mapping profiles

Revision ID: 20261124_0009
Revises: 20261124_0008
Create Date: 2026-11-24 19:30:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261124_0009"
down_revision = "20261124_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sales_import_mapping_profiles",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("source_profile", sa.String(length=64), nullable=False),
        sa.Column("profile_name", sa.String(length=120), nullable=False),
        sa.Column(
            "file_format",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'CSV'"),
        ),
        sa.Column("sheet_name", sa.String(length=120), nullable=True),
        sa.Column(
            "formula_policy",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'REJECT'"),
        ),
        sa.Column("column_mapping_json", sa.Text(), nullable=False),
        sa.Column("created_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column("updated_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "file_format IN ('CSV', 'XLSX')",
            name="ck_sales_mapping_profiles_format",
        ),
        sa.CheckConstraint(
            "formula_policy IN ('REJECT', 'CACHED_VALUE_ONLY')",
            name="ck_sales_mapping_profiles_formula",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["auth_users.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"],
            ["auth_users.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint(
            "source_namespace",
            "profile_name",
            name="uq_sales_mapping_profiles_ns_name",
        ),
    )
    op.create_index(
        "ix_sales_mapping_profiles_ns_updated",
        "sales_import_mapping_profiles",
        ["source_namespace", "updated_at"],
    )

    op.add_column(
        "sales_import_batches",
        sa.Column(
            "file_format",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'CSV'"),
        ),
    )
    op.add_column(
        "sales_import_batches",
        sa.Column("selected_sheet_name", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "sales_import_batches",
        sa.Column(
            "formula_policy",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'REJECT'"),
        ),
    )
    op.add_column(
        "sales_import_batches",
        sa.Column("mapping_profile_id", sa.BigInteger(), nullable=True),
    )
    op.add_column(
        "sales_import_batches",
        sa.Column("applied_mapping_json", sa.Text(), nullable=True),
    )
    op.add_column(
        "sales_import_batches",
        sa.Column("batch_group_id", sa.String(length=32), nullable=True),
    )
    op.create_check_constraint(
        "ck_sales_import_batches_format",
        "sales_import_batches",
        "file_format IN ('CSV', 'XLSX')",
    )
    op.create_check_constraint(
        "ck_sales_import_batches_formula",
        "sales_import_batches",
        "formula_policy IN ('REJECT', 'CACHED_VALUE_ONLY')",
    )
    op.create_foreign_key(
        "fk_sales_import_batches_mapping_profile",
        "sales_import_batches",
        "sales_import_mapping_profiles",
        ["mapping_profile_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_sales_import_batches_group_id",
        "sales_import_batches",
        ["batch_group_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_sales_import_batches_group_id", table_name="sales_import_batches")
    op.drop_constraint(
        "fk_sales_import_batches_mapping_profile",
        "sales_import_batches",
        type_="foreignkey",
    )
    op.drop_constraint(
        "ck_sales_import_batches_formula",
        "sales_import_batches",
        type_="check",
    )
    op.drop_constraint(
        "ck_sales_import_batches_format",
        "sales_import_batches",
        type_="check",
    )
    op.drop_column("sales_import_batches", "batch_group_id")
    op.drop_column("sales_import_batches", "applied_mapping_json")
    op.drop_column("sales_import_batches", "mapping_profile_id")
    op.drop_column("sales_import_batches", "formula_policy")
    op.drop_column("sales_import_batches", "selected_sheet_name")
    op.drop_column("sales_import_batches", "file_format")

    op.drop_index(
        "ix_sales_mapping_profiles_ns_updated",
        table_name="sales_import_mapping_profiles",
    )
    op.drop_table("sales_import_mapping_profiles")
