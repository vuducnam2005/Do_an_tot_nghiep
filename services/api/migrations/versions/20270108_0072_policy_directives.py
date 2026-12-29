"""Policy directives: what head office decided, which stores it is for, and which stores confirmed it.

Revision ID: 20270108_0072
Revises: 20270107_0071
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20270108_0072"
down_revision = "20270107_0071"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Set only on the channels that carry directives: "policy:all" or "policy:<store id>"
    op.add_column("msg_conversations", sa.Column("channel_key", sa.String(64), nullable=True))
    op.create_index(
        "uq_msg_conversations_ns_channel",
        "msg_conversations",
        ["source_namespace", "channel_key"],
        unique=True,
        postgresql_where=sa.text("channel_key IS NOT NULL"),
    )
    op.create_table(
        "msg_policy_directives",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(64), nullable=False),
        sa.Column("directive_code", sa.String(32), nullable=False),
        sa.Column("category", sa.String(16), nullable=False),
        sa.Column("priority", sa.String(16), nullable=False),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("body_text", sa.Text(), nullable=False),
        sa.Column("key_metric", sa.String(200), nullable=True),
        sa.Column("is_chain_wide", sa.Boolean(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("facts_json", sa.Text(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("documents_json", sa.Text(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("source_type", sa.String(24), nullable=False),
        sa.Column("source_key", sa.String(96), nullable=False),
        sa.Column("issued_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL")),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("source_namespace", "source_key", name="uq_msg_policy_directives_source"),
        sa.UniqueConstraint("source_namespace", "directive_code", name="uq_msg_policy_directives_code"),
        sa.CheckConstraint("category IN ('STOCK', 'PRICE_PROMO', 'REVENUE_OPS')", name="ck_msg_policy_directives_category"),
        sa.CheckConstraint("priority IN ('URGENT', 'IMPORTANT', 'ROUTINE')", name="ck_msg_policy_directives_priority"),
        sa.CheckConstraint(
            "source_type IN ('MANUAL', 'DECISION', 'REPLENISHMENT_PLAN', 'BRANCH_REQUEST')",
            name="ck_msg_policy_directives_source_type",
        ),
        sa.CheckConstraint("effective_to IS NULL OR effective_to >= effective_from", name="ck_msg_policy_directives_period"),
    )
    op.create_index("ix_msg_policy_directives_ns_issued", "msg_policy_directives", ["source_namespace", "issued_at", "id"])
    op.create_table(
        "msg_policy_directive_targets",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "directive_id", sa.BigInteger(), sa.ForeignKey("msg_policy_directives.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("location_id", sa.BigInteger(), sa.ForeignKey("org_locations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("acknowledged_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL")),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("directive_id", "location_id", name="uq_msg_policy_directive_targets"),
    )
    op.create_index(
        "ix_msg_policy_directive_targets_location", "msg_policy_directive_targets", ["location_id", "acknowledged_at"]
    )


def downgrade() -> None:
    """Refuse once a directive was sent: stores acted on it and their confirmations would be lost."""
    if op.get_bind().execute(sa.text("SELECT EXISTS (SELECT 1 FROM msg_policy_directives)")).scalar():
        raise RuntimeError("Policy directives exist. Going back would drop them and their confirmations; fix forward instead.")
    op.drop_table("msg_policy_directive_targets")
    op.drop_table("msg_policy_directives")
    op.drop_index("uq_msg_conversations_ns_channel", table_name="msg_conversations")
    op.drop_column("msg_conversations", "channel_key")
