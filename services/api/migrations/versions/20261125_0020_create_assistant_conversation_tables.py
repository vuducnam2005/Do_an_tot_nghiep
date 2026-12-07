"""create assistant retention policies, owner-isolated conversations, and grounded message tables

Revision ID: 20261125_0020
Revises: 20261125_0019
Create Date: 2026-11-25 15:48:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261125_0020"
down_revision = "20261125_0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_retention_policies",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "retention_days",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("90"),
        ),
        sa.Column(
            "max_messages_per_conversation",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("60"),
        ),
        sa.Column(
            "auto_purge_expired",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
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
        sa.UniqueConstraint(
            "source_namespace",
            name="uq_ai_retention_policies_namespace",
        ),
        sa.CheckConstraint(
            "retention_days >= 1 AND retention_days <= 365",
            name="ck_ai_retention_days_bounds",
        ),
        sa.CheckConstraint(
            "max_messages_per_conversation >= 10 AND max_messages_per_conversation <= 200",
            name="ck_ai_retention_max_messages_bounds",
        ),
    )

    op.create_table(
        "ai_conversations",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "owner_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column(
            "origin_surface",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'assistant'"),
        ),
        sa.Column("origin_widget_id", sa.String(length=48), nullable=True),
        sa.Column(
            "scope_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
        sa.Column(
            "scope_summary_text",
            sa.Text(),
            nullable=False,
            server_default=sa.text("''"),
        ),
        sa.Column("pinned_snapshot_id", sa.String(length=64), nullable=True),
        sa.Column(
            "message_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "is_archived",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "last_message_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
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
            "origin_surface IN ('assistant', 'dashboard', 'analytics', 'reports', 'forecasting', 'quality')",
            name="ck_ai_conversations_origin_surface",
        ),
        sa.CheckConstraint(
            "message_count >= 0",
            name="ck_ai_conversations_message_count_nonneg",
        ),
    )
    op.create_index(
        "ix_ai_conversations_owner_ns_updated",
        "ai_conversations",
        ["owner_user_id", "source_namespace", "last_message_at"],
    )
    op.create_index(
        "ix_ai_conversations_ns_expires",
        "ai_conversations",
        ["source_namespace", "expires_at"],
    )

    op.create_table(
        "ai_conversation_messages",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "conversation_id",
            sa.BigInteger(),
            sa.ForeignKey("ai_conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("turn_index", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content_text", sa.Text(), nullable=False),
        sa.Column("outcome_status", sa.String(length=32), nullable=False),
        sa.Column("verification_status", sa.String(length=40), nullable=False),
        sa.Column("provider_name", sa.String(length=64), nullable=True),
        sa.Column("model_name", sa.String(length=120), nullable=True),
        sa.Column("data_classification", sa.String(length=40), nullable=True),
        sa.Column("disclaimer_text", sa.Text(), nullable=True),
        sa.Column(
            "scope_snapshot_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
        sa.Column(
            "tool_calls_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
        sa.Column(
            "citations_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
        sa.Column("numeric_verification_json", sa.Text(), nullable=True),
        sa.Column("chart_draft_json", sa.Text(), nullable=True),
        sa.Column("report_draft_json", sa.Text(), nullable=True),
        sa.Column(
            "follow_up_suggestions_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "conversation_id",
            "turn_index",
            name="uq_ai_conv_messages_turn",
        ),
        sa.CheckConstraint(
            "role IN ('user', 'assistant')",
            name="ck_ai_conv_messages_role",
        ),
        sa.CheckConstraint(
            "turn_index >= 1",
            name="ck_ai_conv_messages_turn_pos",
        ),
        sa.CheckConstraint(
            "outcome_status IN ('USER_INPUT', 'ANSWERED', 'ABSTAINED')",
            name="ck_ai_conv_messages_outcome",
        ),
        sa.CheckConstraint(
            "verification_status IN ('NOT_APPLICABLE', 'VERIFIED_GROUNDED', 'PARTIAL_UNVERIFIED', 'NUMERIC_MISMATCH_BLOCKED', 'ABSTAINED_INSUFFICIENT_EVIDENCE')",
            name="ck_ai_conv_messages_verification",
        ),
    )
    op.create_index(
        "ix_ai_conv_messages_conv_created",
        "ai_conversation_messages",
        ["conversation_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_ai_conv_messages_conv_created", table_name="ai_conversation_messages")
    op.drop_table("ai_conversation_messages")
    op.drop_index("ix_ai_conversations_ns_expires", table_name="ai_conversations")
    op.drop_index("ix_ai_conversations_owner_ns_updated", table_name="ai_conversations")
    op.drop_table("ai_conversations")
    op.drop_table("ai_retention_policies")
