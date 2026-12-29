"""Let an admin delete an account while everything it recorded keeps pointing at it.

Revision ID: 20270117_0075
Revises: 20270110_0074
Create Date: 2026-12-28 10:00:00+07:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20270117_0075"
down_revision = "20270110_0074"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("auth_users", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    # Deleted accounts stay locked and renamed, so none of them can sign in again
    op.drop_column("auth_users", "deleted_at")
