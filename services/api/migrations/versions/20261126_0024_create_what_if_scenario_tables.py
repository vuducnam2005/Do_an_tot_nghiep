"""create what-if scenario modeling, versions, and overview preference tables

Revision ID: 20261126_0024
Revises: 20261126_0023
Create Date: 2026-11-26 04:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261126_0024"
down_revision = "20261126_0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "what_if_scenarios",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "owner_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("scenario_name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column(
            "scenario_type",
            sa.String(length=40),
            nullable=False,
            server_default=sa.text("'PRICE_VOLUME_REVENUE'"),
        ),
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
        sa.Column("location_id", sa.String(length=40), nullable=True),
        sa.Column(
            "scope_mode",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'ALL_LOCATIONS'"),
        ),
        sa.Column("pinned_snapshot_id", sa.String(length=64), nullable=True),
        sa.Column("pinned_gold_run_id", sa.String(length=64), nullable=True),
        sa.Column("pinned_source_fingerprint", sa.String(length=128), nullable=True),
        sa.Column(
            "data_classification",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'DEMO_SYNTHETIC_DATA'"),
        ),
        sa.Column("origin_surface", sa.String(length=64), nullable=True),
        sa.Column("origin_context_label", sa.String(length=160), nullable=True),
        sa.Column(
            "current_version",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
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
        sa.UniqueConstraint(
            "source_namespace",
            "owner_user_id",
            "scenario_name",
            name="uq_what_if_scenarios_owner_name",
        ),
        sa.CheckConstraint(
            "scenario_type IN ('PRICE_VOLUME_REVENUE')",
            name="ck_what_if_scenarios_type",
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'ARCHIVED')",
            name="ck_what_if_scenarios_status",
        ),
        sa.CheckConstraint(
            "share_mode IN ('PRIVATE', 'ROLES', 'USERS')",
            name="ck_what_if_scenarios_share_mode",
        ),
        sa.CheckConstraint(
            "scope_mode IN ('ALL_LOCATIONS', 'SCOPED')",
            name="ck_what_if_scenarios_scope_mode",
        ),
        sa.CheckConstraint(
            "current_version >= 1",
            name="ck_what_if_scenarios_ver_pos",
        ),
    )
    op.create_index(
        "ix_what_if_scenarios_ns_status_owner",
        "what_if_scenarios",
        ["source_namespace", "status", "owner_user_id"],
    )
    op.create_index(
        "ix_what_if_scenarios_ns_snap",
        "what_if_scenarios",
        ["source_namespace", "pinned_snapshot_id"],
    )

    op.create_table(
        "what_if_scenario_versions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "scenario_id",
            sa.BigInteger(),
            sa.ForeignKey("what_if_scenarios.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("pinned_snapshot_id", sa.String(length=64), nullable=True),
        sa.Column("filters_json", sa.Text(), nullable=False),
        sa.Column("parameters_json", sa.Text(), nullable=False),
        sa.Column("baseline_metrics_json", sa.Text(), nullable=False),
        sa.Column("computed_results_json", sa.Text(), nullable=False),
        sa.Column("ai_explanation_json", sa.Text(), nullable=True),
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
        sa.UniqueConstraint(
            "scenario_id",
            "version_number",
            name="uq_what_if_scenario_versions_num",
        ),
        sa.CheckConstraint(
            "version_number >= 1",
            name="ck_what_if_scenario_versions_num_pos",
        ),
    )
    op.create_index(
        "ix_what_if_scenario_versions_scen_ver",
        "what_if_scenario_versions",
        ["scenario_id", "version_number"],
    )

    op.create_table(
        "user_scenario_preferences",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "pinned_scenario_id",
            sa.BigInteger(),
            sa.ForeignKey("what_if_scenarios.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "user_id",
            "source_namespace",
            name="uq_user_scenario_prefs_user_ns",
        ),
    )


def downgrade() -> None:
    op.drop_table("user_scenario_preferences")
    op.drop_index(
        "ix_what_if_scenario_versions_scen_ver",
        table_name="what_if_scenario_versions",
    )
    op.drop_table("what_if_scenario_versions")
    op.drop_index("ix_what_if_scenarios_ns_snap", table_name="what_if_scenarios")
    op.drop_index(
        "ix_what_if_scenarios_ns_status_owner",
        table_name="what_if_scenarios",
    )
    op.drop_table("what_if_scenarios")
