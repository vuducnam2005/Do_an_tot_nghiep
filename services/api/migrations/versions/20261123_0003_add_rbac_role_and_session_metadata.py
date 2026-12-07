"""add RBAC role to auth_users and session metadata to auth_sessions

Revision ID: 20261123_0003
Revises: 20261122_0002
Create Date: 2026-11-23 12:48:00+07:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261123_0003"
down_revision = "20261122_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "auth_users",
        sa.Column(
            "role",
            sa.String(length=32),
            server_default=sa.text("'viewer'"),
            nullable=False,
        ),
    )
    op.execute(
        "UPDATE auth_users SET role = CASE WHEN is_admin THEN 'admin' ELSE 'analyst' END"
    )
    op.create_check_constraint(
        "ck_auth_users_valid_role",
        "auth_users",
        "role IN ('admin', 'manager', 'analyst', 'viewer')",
    )
    op.create_check_constraint(
        "ck_auth_users_admin_role_sync",
        "auth_users",
        "(role = 'admin') = is_admin",
    )

    op.add_column(
        "auth_sessions",
        sa.Column("public_id", sa.String(length=32), nullable=True),
    )
    op.execute(
        "UPDATE auth_sessions SET public_id = 'ses_' || substr(md5(id::text || ':' || token_hash), 1, 20) "
        "WHERE public_id IS NULL"
    )
    op.alter_column(
        "auth_sessions",
        "public_id",
        existing_type=sa.String(length=32),
        nullable=False,
    )
    op.create_unique_constraint(
        "uq_auth_sessions_public_id",
        "auth_sessions",
        ["public_id"],
    )
    op.add_column(
        "auth_sessions",
        sa.Column("client_ip", sa.String(length=64), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("auth_sessions", "client_ip")
    op.drop_constraint("uq_auth_sessions_public_id", "auth_sessions", type_="unique")
    op.drop_column("auth_sessions", "public_id")

    op.drop_constraint("ck_auth_users_admin_role_sync", "auth_users", type_="check")
    op.drop_constraint("ck_auth_users_valid_role", "auth_users", type_="check")
    op.drop_column("auth_users", "role")
