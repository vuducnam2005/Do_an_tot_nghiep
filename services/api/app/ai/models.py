from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class AiRetentionPolicy(Base):
    """Per-namespace retention and message-cap policy for assistant conversations."""

    __tablename__ = "ai_retention_policies"
    __table_args__ = (
        UniqueConstraint("source_namespace", name="uq_ai_retention_policies_namespace"),
        CheckConstraint(
            "retention_days >= 1 AND retention_days <= 365",
            name="ck_ai_retention_days_bounds",
        ),
        CheckConstraint(
            "max_messages_per_conversation >= 10 AND max_messages_per_conversation <= 200",
            name="ck_ai_retention_max_messages_bounds",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    retention_days: Mapped[int] = mapped_column(Integer, nullable=False, default=90)
    max_messages_per_conversation: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=60,
    )
    auto_purge_expired: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )
    updated_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
    )


class AiConversation(Base):
    """Owner-isolated conversational BI session with rolling scope summary and expiry."""

    __tablename__ = "ai_conversations"
    __table_args__ = (
        CheckConstraint(
            "origin_surface IN ('assistant', 'dashboard', 'analytics', 'reports', 'forecasting', 'quality')",
            name="ck_ai_conversations_origin_surface",
        ),
        CheckConstraint(
            "message_count >= 0",
            name="ck_ai_conversations_message_count_nonneg",
        ),
        Index(
            "ix_ai_conversations_owner_ns_updated",
            "owner_user_id",
            "source_namespace",
            "last_message_at",
        ),
        Index(
            "ix_ai_conversations_ns_expires",
            "source_namespace",
            "expires_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    owner_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    origin_surface: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="assistant",
    )
    origin_widget_id: Mapped[str | None] = mapped_column(String(48), nullable=True)
    scope_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    scope_summary_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    pinned_snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    message_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_message_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
    )

    messages: Mapped[list[AiConversationMessage]] = relationship(
        "AiConversationMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="AiConversationMessage.turn_index.asc()",
    )


class AiConversationMessage(Base):
    """Immutable turn record in an assistant conversation with citations, tool logs, and drafts."""

    __tablename__ = "ai_conversation_messages"
    __table_args__ = (
        UniqueConstraint(
            "conversation_id",
            "turn_index",
            name="uq_ai_conv_messages_turn",
        ),
        CheckConstraint(
            "role IN ('user', 'assistant')",
            name="ck_ai_conv_messages_role",
        ),
        CheckConstraint(
            "turn_index >= 1",
            name="ck_ai_conv_messages_turn_pos",
        ),
        CheckConstraint(
            "outcome_status IN ('USER_INPUT', 'ANSWERED', 'ABSTAINED')",
            name="ck_ai_conv_messages_outcome",
        ),
        CheckConstraint(
            "verification_status IN ('NOT_APPLICABLE', 'VERIFIED_GROUNDED', 'PARTIAL_UNVERIFIED', 'NUMERIC_MISMATCH_BLOCKED', 'ABSTAINED_INSUFFICIENT_EVIDENCE')",
            name="ck_ai_conv_messages_verification",
        ),
        Index(
            "ix_ai_conv_messages_conv_created",
            "conversation_id",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    conversation_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("ai_conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    turn_index: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content_text: Mapped[str] = mapped_column(Text, nullable=False)
    outcome_status: Mapped[str] = mapped_column(String(32), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(40), nullable=False)
    provider_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    data_classification: Mapped[str | None] = mapped_column(String(40), nullable=True)
    disclaimer_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    scope_snapshot_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    tool_calls_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    citations_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    document_citations_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="[]",
    )
    numeric_verification_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    chart_draft_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    report_draft_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    follow_up_suggestions_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="[]",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )

    conversation: Mapped[AiConversation] = relationship(
        "AiConversation",
        back_populates="messages",
    )
