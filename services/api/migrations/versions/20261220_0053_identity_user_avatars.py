"""Create 1:1 identity_user_avatars table for authenticated server-validated user avatars.

Revision ID: 20261220_0053
Revises: 20261219_0052
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261220_0053"
down_revision = "20261219_0052"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "identity_user_avatars",
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("avatar_version", sa.String(length=32), nullable=False),
        sa.Column("storage_relpath", sa.String(length=256), nullable=False),
        sa.Column("mime_type", sa.String(length=64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("sha256_hex", sa.String(length=64), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )


def downgrade() -> None:
    op.drop_table("identity_user_avatars")
