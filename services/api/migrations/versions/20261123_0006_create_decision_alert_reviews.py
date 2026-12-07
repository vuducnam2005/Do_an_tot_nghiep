"""create decision_alert_reviews table for manual manager acknowledgement

Revision ID: 20261123_0006
Revises: 20261123_0005
Create Date: 2026-11-23 17:00:00+07:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261123_0006"
down_revision = "20261123_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "decision_alert_reviews",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("target_key", sa.String(length=160), nullable=False),
        sa.Column("external_product_id", sa.String(length=128), nullable=True),
        sa.Column("alert_type", sa.String(length=64), nullable=False),
        sa.Column("window_days", sa.Integer(), nullable=False, server_default=sa.text("7")),
        sa.Column("as_of_date", sa.Date(), nullable=True),
        sa.Column(
            "review_status",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'ACKNOWLEDGED'"),
        ),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("reviewed_by_user_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "reviewed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "review_status IN ('ACKNOWLEDGED')",
            name="ck_decision_alert_reviews_status",
        ),
        sa.CheckConstraint(
            "window_days IN (7, 14, 30)",
            name="ck_decision_alert_reviews_window_days",
        ),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["auth_users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id", name="uq_decision_alert_reviews_public_id"),
        sa.UniqueConstraint(
            "source_namespace",
            "target_key",
            name="uq_decision_alert_reviews_ns_target",
        ),
    )
    op.create_index(
        "ix_decision_alert_reviews_ns_reviewed_at",
        "decision_alert_reviews",
        ["source_namespace", "reviewed_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_decision_alert_reviews_ns_reviewed_at", table_name="decision_alert_reviews")
    op.drop_table("decision_alert_reviews")
