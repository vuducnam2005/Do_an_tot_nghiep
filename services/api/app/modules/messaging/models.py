"""SQLAlchemy ORM models for Internal Messaging (conversations, participants, messages, attachments, reactions, pins, SSE event log, presence)."""

from __future__ import annotations

from datetime import date, datetime, timezone

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class MsgConversation(Base):
    """Internal human-to-human conversation container (direct, store group, exec group, work thread, announcement)."""

    __tablename__ = "msg_conversations"
    __table_args__ = (
        CheckConstraint(
            "conversation_type IN ('DIRECT', 'STORE_GROUP', 'EXEC_GROUP', 'WORK_THREAD', 'ANNOUNCEMENT')",
            name="ck_msg_conversations_type",
        ),
        CheckConstraint(
            "work_entity_type IS NULL OR work_entity_type IN ('BRANCH_REQUEST', 'DAILY_CLOSING', 'INVENTORY_ITEM', 'REPORT', 'TASK')",
            name="ck_msg_conversations_work_type",
        ),
        CheckConstraint("last_seq >= 0", name="ck_msg_conversations_last_seq_nonneg"),
        Index(
            "uq_msg_conversations_ns_direct_pair",
            "source_namespace",
            "direct_pair_key",
            unique=True,
            postgresql_where=sa.text("direct_pair_key IS NOT NULL"),
        ),
        Index(
            "uq_msg_conversations_ns_work_entity",
            "source_namespace",
            "work_entity_type",
            "work_entity_id",
            unique=True,
            postgresql_where=sa.text("work_entity_type IS NOT NULL AND work_entity_id IS NOT NULL"),
        ),
        Index(
            "ix_msg_conversations_ns_last_msg",
            "source_namespace",
            "last_message_at",
            "id",
        ),
        Index("ix_msg_conversations_ns_loc", "source_namespace", "location_id"),
        Index(
            "uq_msg_conversations_ns_channel",
            "source_namespace",
            "channel_key",
            unique=True,
            postgresql_where=sa.text("channel_key IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    conversation_type: Mapped[str] = mapped_column(String(24), nullable=False)
    title: Mapped[str | None] = mapped_column(String(160), nullable=True)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    location_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="SET NULL"),
        nullable=True,
    )
    work_entity_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    work_entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    direct_pair_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Set only on the channels that carry policy directives: "policy:all" or "policy:<store id>"
    channel_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    last_seq: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_message_preview: Mapped[str | None] = mapped_column(String(240), nullable=True)
    is_archived: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class MsgParticipant(Base):
    """Explicit membership, read/delivery cursors, history visibility floor, pin/mute & announcement ACK."""

    __tablename__ = "msg_participants"
    __table_args__ = (
        UniqueConstraint("conversation_id", "user_id", name="uq_msg_participants_conv_user"),
        CheckConstraint(
            "member_role IN ('OWNER', 'ADMIN', 'MEMBER', 'READ_ONLY')",
            name="ck_msg_participants_role",
        ),
        CheckConstraint("visible_from_seq >= 0", name="ck_msg_participants_vis_nonneg"),
        CheckConstraint("last_read_seq >= 0", name="ck_msg_participants_read_nonneg"),
        CheckConstraint("last_delivered_seq >= 0", name="ck_msg_participants_deliv_nonneg"),
        CheckConstraint("announcement_ack_seq >= 0", name="ck_msg_participants_ack_nonneg"),
        Index("ix_msg_participants_user_active", "user_id", "is_active", "conversation_id"),
        Index("ix_msg_participants_conv_active", "conversation_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("msg_conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    member_role: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="MEMBER",
        server_default=sa.text("'MEMBER'"),
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
    )
    visible_from_seq: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    added_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    removed_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    last_read_seq: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    last_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_delivered_seq: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    last_delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_pinned: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    is_muted: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    announcement_ack_seq: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    announcement_ack_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class MsgMessage(Base):
    """Persisted message ordered strictly by per-conversation monotonic seq with idempotency key."""

    __tablename__ = "msg_messages"
    __table_args__ = (
        UniqueConstraint("conversation_id", "seq", name="uq_msg_messages_conv_seq"),
        CheckConstraint(
            "message_type IN ('TEXT', 'MEDIA', 'BUSINESS_CARD', 'SYSTEM_EVENT', 'ANNOUNCEMENT')",
            name="ck_msg_messages_type",
        ),
        CheckConstraint("seq >= 1", name="ck_msg_messages_seq_pos"),
        CheckConstraint("edit_count >= 0", name="ck_msg_messages_edit_nonneg"),
        Index(
            "uq_msg_messages_client_idem",
            "conversation_id",
            "sender_user_id",
            "client_message_id",
            unique=True,
            postgresql_where=sa.text("client_message_id IS NOT NULL"),
        ),
        Index("ix_msg_messages_conv_seq", "conversation_id", "seq"),
        Index("ix_msg_messages_conv_created", "conversation_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    conversation_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("msg_conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    seq: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sender_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    message_type: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="TEXT",
        server_default=sa.text("'TEXT'"),
    )
    body_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    client_message_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reply_to_message_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("msg_messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    forwarded_from_message_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("msg_messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    mentions_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="[]",
        server_default=sa.text("'[]'"),
    )
    business_card_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    edit_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    recalled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recalled_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class MsgMessageHiddenUser(Base):
    """Per-user soft hide ('Xóa khỏi phía mình') without altering conversation history for others."""

    __tablename__ = "msg_message_hidden_users"
    __table_args__ = (
        UniqueConstraint("message_id", "user_id", name="uq_msg_hidden_msg_user"),
        Index("ix_msg_hidden_user_msg", "user_id", "message_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    message_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("msg_messages.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    hidden_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )


class MsgAttachment(Base):
    """Authenticated, server-validated file/image attachment stored outside public web directory."""

    __tablename__ = "msg_attachments"
    __table_args__ = (
        CheckConstraint(
            "file_kind IN ('IMAGE', 'PDF', 'SPREADSHEET', 'DOCUMENT')",
            name="ck_msg_attachments_kind",
        ),
        CheckConstraint(
            "status IN ('STAGED', 'ATTACHED', 'ORPHANED_DELETED')",
            name="ck_msg_attachments_status",
        ),
        CheckConstraint("size_bytes > 0", name="ck_msg_attachments_size_pos"),
        Index("ix_msg_attachments_conv_status", "conversation_id", "status", "created_at"),
        Index("ix_msg_attachments_msg", "message_id"),
        Index("ix_msg_attachments_status_created", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    uploaded_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    conversation_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("msg_conversations.id", ondelete="CASCADE"),
        nullable=True,
    )
    message_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("msg_messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_relpath: Mapped[str] = mapped_column(String(512), nullable=False)
    thumbnail_relpath: Mapped[str | None] = mapped_column(String(512), nullable=True)
    detected_mime: Mapped[str] = mapped_column(String(120), nullable=False)
    file_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256_hex: Mapped[str] = mapped_column(String(64), nullable=False)
    image_width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    image_height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="STAGED",
        server_default=sa.text("'STAGED'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    attached_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MsgReaction(Base):
    """Per-user emoji reaction on a message."""

    __tablename__ = "msg_reactions"
    __table_args__ = (
        UniqueConstraint("message_id", "user_id", "emoji", name="uq_msg_reactions_msg_user_emoji"),
        Index("ix_msg_reactions_msg", "message_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    message_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("msg_messages.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    emoji: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )


class MsgPin(Base):
    """Pinned messages inside a conversation."""

    __tablename__ = "msg_pins"
    __table_args__ = (
        UniqueConstraint("conversation_id", "message_id", name="uq_msg_pins_conv_msg"),
        Index("ix_msg_pins_conv_pinned", "conversation_id", "pinned_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("msg_conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    message_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("msg_messages.id", ondelete="CASCADE"),
        nullable=False,
    )
    pinned_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    pinned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )


class MsgRealtimeEvent(Base):
    """PostgreSQL durable monotonic event cursor backing SSE realtime delivery and reconnect catch-up."""

    __tablename__ = "msg_realtime_events"
    __table_args__ = (
        Index("ix_msg_rt_events_ns_id", "source_namespace", "id"),
        Index("ix_msg_rt_events_conv_id", "conversation_id", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    conversation_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("msg_conversations.id", ondelete="CASCADE"),
        nullable=True,
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    payload_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )


class MsgUserPresence(Base):
    """Real heartbeat-backed user presence and short-lived typing state."""

    __tablename__ = "msg_user_presence"
    __table_args__ = (
        Index("ix_msg_presence_ns_seen", "source_namespace", "last_seen_at"),
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    typing_conversation_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("msg_conversations.id", ondelete="SET NULL"),
        nullable=True,
    )
    typing_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MsgPolicyDirective(Base):
    """One instruction from head office. Written once and never edited; `source_key` stops a second copy."""

    __tablename__ = "msg_policy_directives"
    __table_args__ = (
        UniqueConstraint("source_namespace", "source_key", name="uq_msg_policy_directives_source"),
        UniqueConstraint("source_namespace", "directive_code", name="uq_msg_policy_directives_code"),
        CheckConstraint("category IN ('STOCK', 'PRICE_PROMO', 'REVENUE_OPS')", name="ck_msg_policy_directives_category"),
        CheckConstraint("priority IN ('URGENT', 'IMPORTANT', 'ROUTINE')", name="ck_msg_policy_directives_priority"),
        CheckConstraint(
            "source_type IN ('MANUAL', 'DECISION', 'REPLENISHMENT_PLAN', 'BRANCH_REQUEST')",
            name="ck_msg_policy_directives_source_type",
        ),
        CheckConstraint("effective_to IS NULL OR effective_to >= effective_from", name="ck_msg_policy_directives_period"),
        Index("ix_msg_policy_directives_ns_issued", "source_namespace", "issued_at", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    directive_code: Mapped[str] = mapped_column(String(32), nullable=False)
    category: Mapped[str] = mapped_column(String(16), nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    body_text: Mapped[str] = mapped_column(Text, nullable=False)
    key_metric: Mapped[str | None] = mapped_column(String(200), nullable=True)
    is_chain_wide: Mapped[bool] = mapped_column(Boolean, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    facts_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]", server_default=sa.text("'[]'"))
    documents_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]", server_default=sa.text("'[]'"))
    source_type: Mapped[str] = mapped_column(String(24), nullable=False)
    source_key: Mapped[str] = mapped_column(String(96), nullable=False)
    issued_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True
    )
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )


class MsgPolicyDirectiveTarget(Base):
    """One store a directive is for, and who confirmed it there."""

    __tablename__ = "msg_policy_directive_targets"
    __table_args__ = (
        UniqueConstraint("directive_id", "location_id", name="uq_msg_policy_directive_targets"),
        Index("ix_msg_policy_directive_targets_location", "location_id", "acknowledged_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    directive_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("msg_policy_directives.id", ondelete="CASCADE"), nullable=False
    )
    location_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("org_locations.id", ondelete="CASCADE"), nullable=False
    )
    acknowledged_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
