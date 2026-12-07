"""create dashboard layouts, versions, preferences, and snapshots tables

Revision ID: 20261125_0016
Revises: 20261125_0015
Create Date: 2026-11-25 04:32:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261125_0016"
down_revision = "20261125_0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "dashboard_layouts",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "owner_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("layout_name", sa.String(length=140), nullable=False),
        sa.Column("description", sa.String(length=400), nullable=True),
        sa.Column("target_role", sa.String(length=24), nullable=True),
        sa.Column("location_id", sa.String(length=36), nullable=True),
        sa.Column("widgets_json", sa.Text(), nullable=False),
        sa.Column("filters_json", sa.Text(), nullable=False),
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
            "status",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'ACTIVE'"),
        ),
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
        sa.CheckConstraint(
            "target_role IS NULL OR target_role IN ('admin', 'manager', 'analyst', 'viewer')",
            name="ck_dashboard_layouts_target_role",
        ),
        sa.CheckConstraint(
            "share_mode IN ('PRIVATE', 'ROLES', 'USERS')",
            name="ck_dashboard_layouts_share_mode",
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'ARCHIVED')",
            name="ck_dashboard_layouts_status",
        ),
        sa.CheckConstraint(
            "current_version >= 1",
            name="ck_dashboard_layouts_version_pos",
        ),
        sa.UniqueConstraint(
            "source_namespace",
            "owner_user_id",
            "layout_name",
            name="uq_dashboard_layouts_owner_name",
        ),
    )
    op.create_index(
        "ix_dashboard_layouts_ns_share_status",
        "dashboard_layouts",
        ["source_namespace", "share_mode", "status"],
    )

    op.create_table(
        "dashboard_layout_versions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "layout_id",
            sa.BigInteger(),
            sa.ForeignKey("dashboard_layouts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("widgets_json", sa.Text(), nullable=False),
        sa.Column("filters_json", sa.Text(), nullable=False),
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
        sa.CheckConstraint(
            "version_number >= 1",
            name="ck_dashboard_layout_versions_num_pos",
        ),
        sa.UniqueConstraint(
            "layout_id",
            "version_number",
            name="uq_dashboard_layout_version_num",
        ),
    )
    op.create_index(
        "ix_dashboard_layout_versions_layout",
        "dashboard_layout_versions",
        ["layout_id", "version_number"],
    )

    op.create_table(
        "user_dashboard_preferences",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "active_layout_code",
            sa.String(length=64),
            nullable=False,
            server_default=sa.text("'preset_executive_default'"),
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
            name="uq_user_dashboard_pref_ns",
        ),
    )

    op.create_table(
        "dashboard_snapshots",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "owner_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("snapshot_title", sa.String(length=160), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("location_id", sa.String(length=36), nullable=True),
        sa.Column("gold_snapshot_id", sa.String(length=80), nullable=True),
        sa.Column(
            "metric_registry_version",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'1.0.0'"),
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
        sa.Column("widgets_json", sa.Text(), nullable=False),
        sa.Column("filters_json", sa.Text(), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("payload_sha256", sa.String(length=64), nullable=False),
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
            "share_mode IN ('PRIVATE', 'ROLES', 'USERS')",
            name="ck_dashboard_snapshots_share_mode",
        ),
    )
    op.create_index(
        "ix_dashboard_snapshots_ns_created",
        "dashboard_snapshots",
        ["source_namespace", "created_at", "id"],
    )


def downgrade() -> None:
    op.drop_index("ix_dashboard_snapshots_ns_created", table_name="dashboard_snapshots")
    op.drop_table("dashboard_snapshots")
    op.drop_table("user_dashboard_preferences")
    op.drop_index(
        "ix_dashboard_layout_versions_layout",
        table_name="dashboard_layout_versions",
    )
    op.drop_table("dashboard_layout_versions")
    op.drop_index(
        "ix_dashboard_layouts_ns_share_status",
        table_name="dashboard_layouts",
    )
    op.drop_table("dashboard_layouts")
