"""create quality contracts, freshness SLA policies, and suggestion drafts

Revision ID: 20261125_0013
Revises: 20261124_0012
Create Date: 2026-11-25 00:46:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261125_0013"
down_revision = "20261124_0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "data_contract_versions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("dataset_id", sa.String(length=64), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("required_columns_json", sa.Text(), nullable=False),
        sa.Column(
            "allowed_extra_columns_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
        sa.Column(
            "business_rules_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
        sa.Column(
            "max_rejection_rate",
            sa.Float(),
            nullable=False,
            server_default=sa.text("0.5"),
        ),
        sa.Column(
            "max_null_rate",
            sa.Float(),
            nullable=False,
            server_default=sa.text("0.05"),
        ),
        sa.Column("change_summary", sa.String(length=300), nullable=False),
        sa.Column(
            "proposed_by_user_id",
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
        sa.Column("review_note", sa.String(length=300), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "source_namespace",
            "dataset_id",
            "version_number",
            name="uq_data_contract_ns_ds_ver",
        ),
        sa.CheckConstraint("version_number >= 1", name="ck_data_contract_version_pos"),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'PROPOSED', 'SUPERSEDED', 'REJECTED')",
            name="ck_data_contract_status",
        ),
        sa.CheckConstraint(
            "max_rejection_rate >= 0.0 AND max_rejection_rate <= 1.0",
            name="ck_data_contract_max_rej_rate",
        ),
        sa.CheckConstraint(
            "max_null_rate >= 0.0 AND max_null_rate <= 1.0",
            name="ck_data_contract_max_null_rate",
        ),
    )
    op.create_index(
        "uq_data_contract_single_active",
        "data_contract_versions",
        ["source_namespace", "dataset_id"],
        unique=True,
        postgresql_where=sa.text("status = 'ACTIVE'"),
    )
    op.create_index(
        "ix_data_contract_ns_status",
        "data_contract_versions",
        ["source_namespace", "status"],
    )

    op.create_table(
        "quality_freshness_policies",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "freshness_warn_hours",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("48"),
        ),
        sa.Column(
            "freshness_critical_hours",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("168"),
        ),
        sa.Column("notes", sa.String(length=300), nullable=True),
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
        sa.UniqueConstraint("source_namespace", name="uq_quality_freshness_ns"),
        sa.CheckConstraint(
            "freshness_warn_hours >= 1 AND freshness_warn_hours <= 8760",
            name="ck_quality_freshness_warn_bounds",
        ),
        sa.CheckConstraint(
            "freshness_critical_hours >= freshness_warn_hours AND freshness_critical_hours <= 17520",
            name="ck_quality_freshness_crit_bounds",
        ),
    )

    op.create_table(
        "quality_suggestion_drafts",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("snapshot_id", sa.String(length=64), nullable=True),
        sa.Column("silver_run_id", sa.String(length=80), nullable=True),
        sa.Column("target_dataset_id", sa.String(length=64), nullable=False),
        sa.Column("finding_code", sa.String(length=64), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column(
            "status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'DRAFT'"),
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("evidence_summary", sa.Text(), nullable=False),
        sa.Column("proposed_action", sa.Text(), nullable=False),
        sa.Column(
            "requires_human_approval",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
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
        sa.Column("review_note", sa.String(length=300), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'APPROVED', 'DISMISSED')",
            name="ck_quality_suggestion_status",
        ),
        sa.CheckConstraint(
            "source_type IN ('DETERMINISTIC_DIAGNOSTIC', 'AI_GROUNDED_DRAFT')",
            name="ck_quality_suggestion_source_type",
        ),
        sa.CheckConstraint(
            "requires_human_approval IS TRUE",
            name="ck_quality_suggestion_human_approval_required",
        ),
    )
    op.create_index(
        "ix_quality_suggestion_ns_created",
        "quality_suggestion_drafts",
        ["source_namespace", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_quality_suggestion_ns_created", table_name="quality_suggestion_drafts")
    op.drop_table("quality_suggestion_drafts")
    op.drop_table("quality_freshness_policies")
    op.drop_index("ix_data_contract_ns_status", table_name="data_contract_versions")
    op.drop_index("uq_data_contract_single_active", table_name="data_contract_versions")
    op.drop_table("data_contract_versions")
