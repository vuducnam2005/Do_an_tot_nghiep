"""create lakehouse retention policies and governance audit events

Revision ID: 20261124_0012
Revises: 20261124_0011
Create Date: 2026-11-24 23:32:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261124_0012"
down_revision = "20261124_0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "lakehouse_retention_policies",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "min_retain_versions",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("5"),
        ),
        sa.Column(
            "min_retain_days",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("30"),
        ),
        sa.Column(
            "keep_bronze_immutable",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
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
        sa.UniqueConstraint("source_namespace", name="uq_lakehouse_retention_ns"),
        sa.CheckConstraint(
            "min_retain_versions >= 2 AND min_retain_versions <= 100",
            name="ck_lakehouse_retention_min_versions",
        ),
        sa.CheckConstraint(
            "min_retain_days >= 1 AND min_retain_days <= 3650",
            name="ck_lakehouse_retention_min_days",
        ),
        sa.CheckConstraint(
            "keep_bronze_immutable IS TRUE",
            name="ck_lakehouse_retention_bronze_immutable",
        ),
    )

    op.create_table(
        "lakehouse_governance_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("from_snapshot_id", sa.String(length=64), nullable=True),
        sa.Column("to_snapshot_id", sa.String(length=64), nullable=True),
        sa.Column("from_gold_run_id", sa.String(length=80), nullable=True),
        sa.Column("to_gold_run_id", sa.String(length=80), nullable=True),
        sa.Column("from_snapshot_version", sa.Integer(), nullable=True),
        sa.Column("to_snapshot_version", sa.Integer(), nullable=True),
        sa.Column("forecast_guard_status", sa.String(length=32), nullable=True),
        sa.Column("summary_json", sa.Text(), nullable=True),
        sa.Column("reason", sa.String(length=300), nullable=False),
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
            "event_type IN ('SNAPSHOT_PROMOTED', 'SNAPSHOT_ROLLED_BACK', "
            "'RETENTION_POLICY_UPDATED', 'RETENTION_CLEANUP_EXECUTED', 'RETENTION_DRY_RUN')",
            name="ck_lakehouse_gov_events_type",
        ),
    )
    op.create_index(
        "ix_lakehouse_gov_events_ns_created",
        "lakehouse_governance_events",
        ["source_namespace", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_lakehouse_gov_events_ns_created", table_name="lakehouse_governance_events")
    op.drop_table("lakehouse_governance_events")
    op.drop_table("lakehouse_retention_policies")
