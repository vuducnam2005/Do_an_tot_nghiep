"""Harden branch_ops closings/requests and add internal messaging tables (BRANCH-WORKSPACE & INTERNAL-MESSAGING).

Revision ID: 20261217_0049
Revises: 20261216_0048
Create Date: 2026-12-15 12:45:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261217_0049"
down_revision = "20261216_0048"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1) Harden branch_daily_closings with honest scope, POS breakdown reference & revision counter
    op.add_column(
        "branch_daily_closings",
        sa.Column(
            "reconciliation_scope",
            sa.String(length=40),
            nullable=False,
            server_default=sa.text("'REVENUE_DECLARATION_ONLY'"),
        ),
    )
    op.add_column(
        "branch_daily_closings",
        sa.Column("pos_cash_revenue_vnd", sa.Numeric(18, 0), nullable=True),
    )
    op.add_column(
        "branch_daily_closings",
        sa.Column("pos_non_cash_revenue_vnd", sa.Numeric(18, 0), nullable=True),
    )
    op.add_column(
        "branch_daily_closings",
        sa.Column(
            "pos_orders_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.add_column(
        "branch_daily_closings",
        sa.Column(
            "imported_orders_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.add_column(
        "branch_daily_closings",
        sa.Column(
            "revision_number",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
    )
    op.create_check_constraint(
        "ck_bdc_reconciliation_scope",
        "branch_daily_closings",
        "reconciliation_scope IN ('REVENUE_DECLARATION_ONLY', 'POS_PAYMENT_BREAKDOWN_REFERENCE')",
    )
    op.create_check_constraint(
        "ck_bdc_revision_pos",
        "branch_daily_closings",
        "revision_number >= 1",
    )

    op.create_table(
        "branch_daily_closing_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "closing_id",
            sa.BigInteger(),
            sa.ForeignKey("branch_daily_closings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("from_status", sa.String(length=32), nullable=True),
        sa.Column("to_status", sa.String(length=32), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("declared_cash_vnd", sa.Numeric(18, 0), nullable=False),
        sa.Column("declared_transfer_vnd", sa.Numeric(18, 0), nullable=False),
        sa.Column("variance_vnd", sa.Numeric(18, 0), nullable=False),
        sa.Column("note", sa.String(length=800), nullable=True),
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
            "event_type IN ('DRAFT_SAVED', 'SUBMITTED', 'RESUBMITTED_EXPLANATION', 'VERIFIED', 'DISCREPANCY_FLAGGED')",
            name="ck_bdc_events_type",
        ),
    )
    op.create_index(
        "ix_bdc_events_closing_created",
        "branch_daily_closing_events",
        ["closing_id", "created_at"],
    )

    # 2) Extend branch_operational_requests with EXPIRY_DAMAGE_HANDLING, priority, entity links & separated execution lifecycle
    op.drop_constraint("ck_branch_op_req_type", "branch_operational_requests", type_="check")
    op.create_check_constraint(
        "ck_branch_op_req_type",
        "branch_operational_requests",
        "request_type IN ('REPLENISHMENT_REQUEST', 'STOCK_TRANSFER_REQUEST', "
        "'LOCAL_PRICE_CHANGE', 'STAFF_ACCOUNT_REQUEST', 'EXPIRY_DAMAGE_HANDLING')",
    )
    op.add_column(
        "branch_operational_requests",
        sa.Column(
            "priority_level",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'MEDIUM'"),
        ),
    )
    op.add_column(
        "branch_operational_requests",
        sa.Column(
            "product_id",
            sa.BigInteger(),
            sa.ForeignKey("products.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "branch_operational_requests",
        sa.Column(
            "lot_id",
            sa.BigInteger(),
            sa.ForeignKey("inventory_lots.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "branch_operational_requests",
        sa.Column(
            "assigned_to_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "branch_operational_requests",
        sa.Column("evidence_summary_json", sa.Text(), nullable=True),
    )
    op.add_column(
        "branch_operational_requests",
        sa.Column("attachment_ids_json", sa.Text(), nullable=True),
    )
    op.add_column(
        "branch_operational_requests",
        sa.Column("source_message_id", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "branch_operational_requests",
        sa.Column(
            "execution_status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'NOT_APPLICABLE'"),
        ),
    )
    op.add_column(
        "branch_operational_requests",
        sa.Column("execution_note", sa.String(length=500), nullable=True),
    )
    op.add_column(
        "branch_operational_requests",
        sa.Column("execution_doc_ref", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "branch_operational_requests",
        sa.Column(
            "executed_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "branch_operational_requests",
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_check_constraint(
        "ck_branch_op_req_priority",
        "branch_operational_requests",
        "priority_level IN ('LOW', 'MEDIUM', 'HIGH', 'URGENT')",
    )
    op.create_check_constraint(
        "ck_branch_op_req_exec_status",
        "branch_operational_requests",
        "execution_status IN ('NOT_APPLICABLE', 'PENDING_EXECUTION', 'IN_PROGRESS', 'COMPLETED', 'VERIFIED_OUTCOME')",
    )

    # 3) Internal Messaging tables
    op.create_table(
        "msg_conversations",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("conversation_type", sa.String(length=24), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=True),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column(
            "location_id",
            sa.BigInteger(),
            sa.ForeignKey("org_locations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("work_entity_type", sa.String(length=32), nullable=True),
        sa.Column("work_entity_id", sa.String(length=64), nullable=True),
        sa.Column("direct_pair_key", sa.String(length=64), nullable=True),
        sa.Column(
            "created_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("last_seq", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_message_preview", sa.String(length=240), nullable=True),
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.text("false")),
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
            "conversation_type IN ('DIRECT', 'STORE_GROUP', 'EXEC_GROUP', 'WORK_THREAD', 'ANNOUNCEMENT')",
            name="ck_msg_conversations_type",
        ),
        sa.CheckConstraint(
            "work_entity_type IS NULL OR work_entity_type IN ('BRANCH_REQUEST', 'DAILY_CLOSING', 'INVENTORY_ITEM', 'REPORT', 'TASK')",
            name="ck_msg_conversations_work_type",
        ),
        sa.CheckConstraint("last_seq >= 0", name="ck_msg_conversations_last_seq_nonneg"),
    )
    op.create_index(
        "uq_msg_conversations_ns_direct_pair",
        "msg_conversations",
        ["source_namespace", "direct_pair_key"],
        unique=True,
        postgresql_where=sa.text("direct_pair_key IS NOT NULL"),
    )
    op.create_index(
        "uq_msg_conversations_ns_work_entity",
        "msg_conversations",
        ["source_namespace", "work_entity_type", "work_entity_id"],
        unique=True,
        postgresql_where=sa.text("work_entity_type IS NOT NULL AND work_entity_id IS NOT NULL"),
    )
    op.create_index(
        "ix_msg_conversations_ns_last_msg",
        "msg_conversations",
        ["source_namespace", "last_message_at", "id"],
    )
    op.create_index(
        "ix_msg_conversations_ns_loc",
        "msg_conversations",
        ["source_namespace", "location_id"],
    )

    op.create_table(
        "msg_participants",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "conversation_id",
            sa.BigInteger(),
            sa.ForeignKey("msg_conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "member_role",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'MEMBER'"),
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("visible_from_seq", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "joined_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "added_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "removed_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("last_read_seq", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("last_read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_delivered_seq", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("last_delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_pinned", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_muted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("announcement_ack_seq", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("announcement_ack_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("conversation_id", "user_id", name="uq_msg_participants_conv_user"),
        sa.CheckConstraint(
            "member_role IN ('OWNER', 'ADMIN', 'MEMBER', 'READ_ONLY')",
            name="ck_msg_participants_role",
        ),
        sa.CheckConstraint("visible_from_seq >= 0", name="ck_msg_participants_vis_nonneg"),
        sa.CheckConstraint("last_read_seq >= 0", name="ck_msg_participants_read_nonneg"),
        sa.CheckConstraint("last_delivered_seq >= 0", name="ck_msg_participants_deliv_nonneg"),
        sa.CheckConstraint("announcement_ack_seq >= 0", name="ck_msg_participants_ack_nonneg"),
    )
    op.create_index(
        "ix_msg_participants_user_active",
        "msg_participants",
        ["user_id", "is_active", "conversation_id"],
    )
    op.create_index(
        "ix_msg_participants_conv_active",
        "msg_participants",
        ["conversation_id", "is_active"],
    )

    op.create_table(
        "msg_messages",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "conversation_id",
            sa.BigInteger(),
            sa.ForeignKey("msg_conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("seq", sa.BigInteger(), nullable=False),
        sa.Column(
            "sender_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "message_type",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'TEXT'"),
        ),
        sa.Column("body_text", sa.Text(), nullable=True),
        sa.Column("client_message_id", sa.String(length=64), nullable=True),
        sa.Column(
            "reply_to_message_id",
            sa.BigInteger(),
            sa.ForeignKey("msg_messages.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "forwarded_from_message_id",
            sa.BigInteger(),
            sa.ForeignKey("msg_messages.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("mentions_json", sa.Text(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("business_card_json", sa.Text(), nullable=True),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("edit_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("recalled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "recalled_by_user_id",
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
        sa.UniqueConstraint("conversation_id", "seq", name="uq_msg_messages_conv_seq"),
        sa.CheckConstraint(
            "message_type IN ('TEXT', 'MEDIA', 'BUSINESS_CARD', 'SYSTEM_EVENT', 'ANNOUNCEMENT')",
            name="ck_msg_messages_type",
        ),
        sa.CheckConstraint("seq >= 1", name="ck_msg_messages_seq_pos"),
        sa.CheckConstraint("edit_count >= 0", name="ck_msg_messages_edit_nonneg"),
    )
    op.create_index(
        "uq_msg_messages_client_idem",
        "msg_messages",
        ["conversation_id", "sender_user_id", "client_message_id"],
        unique=True,
        postgresql_where=sa.text("client_message_id IS NOT NULL"),
    )
    op.create_index("ix_msg_messages_conv_seq", "msg_messages", ["conversation_id", "seq"])
    op.create_index("ix_msg_messages_conv_created", "msg_messages", ["conversation_id", "created_at"])

    op.create_table(
        "msg_message_hidden_users",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "message_id",
            sa.BigInteger(),
            sa.ForeignKey("msg_messages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "hidden_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("message_id", "user_id", name="uq_msg_hidden_msg_user"),
    )
    op.create_index("ix_msg_hidden_user_msg", "msg_message_hidden_users", ["user_id", "message_id"])

    op.create_table(
        "msg_attachments",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "uploaded_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "conversation_id",
            sa.BigInteger(),
            sa.ForeignKey("msg_conversations.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "message_id",
            sa.BigInteger(),
            sa.ForeignKey("msg_messages.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_relpath", sa.String(length=512), nullable=False),
        sa.Column("thumbnail_relpath", sa.String(length=512), nullable=True),
        sa.Column("detected_mime", sa.String(length=120), nullable=False),
        sa.Column("file_kind", sa.String(length=20), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256_hex", sa.String(length=64), nullable=False),
        sa.Column("image_width", sa.Integer(), nullable=True),
        sa.Column("image_height", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'STAGED'"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("attached_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "file_kind IN ('IMAGE', 'PDF', 'SPREADSHEET', 'DOCUMENT')",
            name="ck_msg_attachments_kind",
        ),
        sa.CheckConstraint(
            "status IN ('STAGED', 'ATTACHED', 'ORPHANED_DELETED')",
            name="ck_msg_attachments_status",
        ),
        sa.CheckConstraint("size_bytes > 0", name="ck_msg_attachments_size_pos"),
    )
    op.create_index(
        "ix_msg_attachments_conv_status",
        "msg_attachments",
        ["conversation_id", "status", "created_at"],
    )
    op.create_index("ix_msg_attachments_msg", "msg_attachments", ["message_id"])
    op.create_index("ix_msg_attachments_status_created", "msg_attachments", ["status", "created_at"])

    op.create_table(
        "msg_reactions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "message_id",
            sa.BigInteger(),
            sa.ForeignKey("msg_messages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("emoji", sa.String(length=16), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("message_id", "user_id", "emoji", name="uq_msg_reactions_msg_user_emoji"),
    )
    op.create_index("ix_msg_reactions_msg", "msg_reactions", ["message_id"])

    op.create_table(
        "msg_pins",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "conversation_id",
            sa.BigInteger(),
            sa.ForeignKey("msg_conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "message_id",
            sa.BigInteger(),
            sa.ForeignKey("msg_messages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "pinned_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "pinned_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("conversation_id", "message_id", name="uq_msg_pins_conv_msg"),
    )
    op.create_index("ix_msg_pins_conv_pinned", "msg_pins", ["conversation_id", "pinned_at"])

    op.create_table(
        "msg_realtime_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "conversation_id",
            sa.BigInteger(),
            sa.ForeignKey("msg_conversations.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column(
            "actor_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("payload_json", sa.Text(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_msg_rt_events_ns_id", "msg_realtime_events", ["source_namespace", "id"])
    op.create_index("ix_msg_rt_events_conv_id", "msg_realtime_events", ["conversation_id", "id"])

    op.create_table(
        "msg_user_presence",
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "typing_conversation_id",
            sa.BigInteger(),
            sa.ForeignKey("msg_conversations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("typing_until", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_msg_presence_ns_seen", "msg_user_presence", ["source_namespace", "last_seen_at"])


def downgrade() -> None:
    op.drop_index("ix_msg_presence_ns_seen", table_name="msg_user_presence")
    op.drop_table("msg_user_presence")

    op.drop_index("ix_msg_rt_events_conv_id", table_name="msg_realtime_events")
    op.drop_index("ix_msg_rt_events_ns_id", table_name="msg_realtime_events")
    op.drop_table("msg_realtime_events")

    op.drop_index("ix_msg_pins_conv_pinned", table_name="msg_pins")
    op.drop_table("msg_pins")

    op.drop_index("ix_msg_reactions_msg", table_name="msg_reactions")
    op.drop_table("msg_reactions")

    op.drop_index("ix_msg_attachments_status_created", table_name="msg_attachments")
    op.drop_index("ix_msg_attachments_msg", table_name="msg_attachments")
    op.drop_index("ix_msg_attachments_conv_status", table_name="msg_attachments")
    op.drop_table("msg_attachments")

    op.drop_index("ix_msg_hidden_user_msg", table_name="msg_message_hidden_users")
    op.drop_table("msg_message_hidden_users")

    op.drop_index("ix_msg_messages_conv_created", table_name="msg_messages")
    op.drop_index("ix_msg_messages_conv_seq", table_name="msg_messages")
    op.drop_index("uq_msg_messages_client_idem", table_name="msg_messages")
    op.drop_table("msg_messages")

    op.drop_index("ix_msg_participants_conv_active", table_name="msg_participants")
    op.drop_index("ix_msg_participants_user_active", table_name="msg_participants")
    op.drop_table("msg_participants")

    op.drop_index("ix_msg_conversations_ns_loc", table_name="msg_conversations")
    op.drop_index("ix_msg_conversations_ns_last_msg", table_name="msg_conversations")
    op.drop_index("uq_msg_conversations_ns_work_entity", table_name="msg_conversations")
    op.drop_index("uq_msg_conversations_ns_direct_pair", table_name="msg_conversations")
    op.drop_table("msg_conversations")

    # Revert branch_operational_requests additions
    op.drop_constraint("ck_branch_op_req_exec_status", "branch_operational_requests", type_="check")
    op.drop_constraint("ck_branch_op_req_priority", "branch_operational_requests", type_="check")
    op.drop_column("branch_operational_requests", "executed_at")
    op.drop_column("branch_operational_requests", "executed_by_user_id")
    op.drop_column("branch_operational_requests", "execution_doc_ref")
    op.drop_column("branch_operational_requests", "execution_note")
    op.drop_column("branch_operational_requests", "execution_status")
    op.drop_column("branch_operational_requests", "source_message_id")
    op.drop_column("branch_operational_requests", "attachment_ids_json")
    op.drop_column("branch_operational_requests", "evidence_summary_json")
    op.drop_column("branch_operational_requests", "assigned_to_user_id")
    op.drop_column("branch_operational_requests", "lot_id")
    op.drop_column("branch_operational_requests", "product_id")
    op.drop_column("branch_operational_requests", "priority_level")
    op.execute(
        "DELETE FROM branch_operational_requests WHERE request_type = 'EXPIRY_DAMAGE_HANDLING'"
    )
    op.drop_constraint("ck_branch_op_req_type", "branch_operational_requests", type_="check")
    op.create_check_constraint(
        "ck_branch_op_req_type",
        "branch_operational_requests",
        "request_type IN ('REPLENISHMENT_REQUEST', 'STOCK_TRANSFER_REQUEST', "
        "'LOCAL_PRICE_CHANGE', 'STAFF_ACCOUNT_REQUEST')",
    )

    # Revert branch_daily_closings additions
    op.drop_index("ix_bdc_events_closing_created", table_name="branch_daily_closing_events")
    op.drop_table("branch_daily_closing_events")
    op.drop_constraint("ck_bdc_revision_pos", "branch_daily_closings", type_="check")
    op.drop_constraint("ck_bdc_reconciliation_scope", "branch_daily_closings", type_="check")
    op.drop_column("branch_daily_closings", "revision_number")
    op.drop_column("branch_daily_closings", "imported_orders_count")
    op.drop_column("branch_daily_closings", "pos_orders_count")
    op.drop_column("branch_daily_closings", "pos_non_cash_revenue_vnd")
    op.drop_column("branch_daily_closings", "pos_cash_revenue_vnd")
    op.drop_column("branch_daily_closings", "reconciliation_scope")
