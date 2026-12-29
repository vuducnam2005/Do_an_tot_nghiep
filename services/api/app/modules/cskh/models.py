"""SQLAlchemy 2.0 ORM models for public Customer Support (CSKH), isolated from internal msg_* tables."""

from __future__ import annotations

from datetime import datetime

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
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class CskhConversation(Base):
    __tablename__ = "cskh_conversations"
    __table_args__ = (
        CheckConstraint(
            "ticket_status IN ('OPEN', 'IN_PROGRESS', 'WAITING_CUSTOMER', 'RESOLVED')",
            name="ck_cskh_conv_status",
        ),
        CheckConstraint("priority IN ('NORMAL', 'HIGH', 'URGENT')", name="ck_cskh_conv_prio"),
        CheckConstraint(
            "topic_category IN ('ORDER_DELIVERY', 'PRODUCT_QUALITY', 'RETURN_REFUND', 'PAYMENT_VOUCHER', 'GENERAL')",
            name="ck_cskh_conv_topic",
        ),
        CheckConstraint(
            "preferred_contact_method IN ('WEB_AND_PHONE', 'PHONE_CALL', 'ZALO_MESSAGE')",
            name="ck_cskh_conv_contact_method",
        ),
        Index("ix_cskh_conv_loc_status", "location_id", "ticket_status", "last_message_at"),
        Index("ix_cskh_conv_cust", "customer_account_id", "last_message_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"))
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    customer_account_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("storefront_customer_accounts.id", ondelete="RESTRICT"), nullable=False
    )
    location_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("org_locations.id", ondelete="RESTRICT")
    )  # NULL = general unassigned chain queue (visible only to cskh:manage_all)
    order_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("commerce_orders.id", ondelete="SET NULL")
    )
    subject: Mapped[str] = mapped_column(String(180), nullable=False)
    topic_category: Mapped[str] = mapped_column(String(32), nullable=False, default="GENERAL")
    contact_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    preferred_contact_method: Mapped[str] = mapped_column(String(24), nullable=False, default="WEB_AND_PHONE")
    ticket_status: Mapped[str] = mapped_column(String(24), nullable=False, default="OPEN")
    priority: Mapped[str] = mapped_column(String(12), nullable=False, default="NORMAL")
    assigned_staff_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL")
    )
    last_seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    customer_unread_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    staff_unread_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_message_preview: Mapped[str | None] = mapped_column(String(240))
    last_message_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CskhMessage(Base):
    __tablename__ = "cskh_messages"
    __table_args__ = (
        UniqueConstraint("conversation_id", "seq", name="uq_cskh_msg_seq"),
        CheckConstraint("sender_type IN ('CUSTOMER', 'STAFF', 'SYSTEM')", name="ck_cskh_msg_sender"),
        CheckConstraint("visibility IN ('PUBLIC_THREAD', 'STAFF_INTERNAL_NOTE')", name="ck_cskh_msg_vis"),
        Index("ix_cskh_msg_conv_vis_seq", "conversation_id", "visibility", "seq"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    conversation_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("cskh_conversations.id", ondelete="CASCADE"), nullable=False
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    sender_type: Mapped[str] = mapped_column(String(16), nullable=False)
    sender_customer_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("storefront_customer_accounts.id", ondelete="SET NULL")
    )
    sender_staff_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL")
    )
    sender_display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    visibility: Mapped[str] = mapped_column(String(24), nullable=False, default="PUBLIC_THREAD")
    body_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    client_message_id: Mapped[str | None] = mapped_column(String(64))
    order_card_ref_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CskhAttachment(Base):
    __tablename__ = "cskh_attachments"
    __table_args__ = (
        CheckConstraint("status IN ('STAGED', 'ATTACHED', 'DELETED')", name="ck_cskh_att_status"),
        CheckConstraint(
            "(status IN ('STAGED', 'DELETED')) OR (conversation_id IS NOT NULL)",
            name="ck_cskh_att_conv_bound",
        ),
        Index(
            "ix_cskh_att_staged_owner",
            "source_namespace",
            "uploaded_by_type",
            "uploaded_by_ref_id",
            "status",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    conversation_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("cskh_conversations.id", ondelete="CASCADE"), nullable=True, index=True
    )
    message_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("cskh_messages.id", ondelete="SET NULL")
    )
    visibility: Mapped[str] = mapped_column(String(24), nullable=False, default="PUBLIC_THREAD")
    uploaded_by_type: Mapped[str] = mapped_column(String(16), nullable=False)
    uploaded_by_ref_id: Mapped[str] = mapped_column(String(40), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(180), nullable=False)
    storage_relpath: Mapped[str] = mapped_column(String(255), nullable=False)
    thumbnail_relpath: Mapped[str | None] = mapped_column(String(255))
    detected_mime: Mapped[str] = mapped_column(String(96), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hex: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="STAGED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CskhRealtimeEvent(Base):
    __tablename__ = "cskh_realtime_events"
    __table_args__ = (
        Index("ix_cskh_rt_conv_id", "conversation_id", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    conversation_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("cskh_conversations.id", ondelete="CASCADE"), nullable=False
    )
    audience: Mapped[str] = mapped_column(String(16), nullable=False, default="BOTH")  # BOTH | STAFF_ONLY
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CskhAssignmentAudit(Base):
    __tablename__ = "cskh_assignment_audits"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("cskh_conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"))
    from_location_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("org_locations.id", ondelete="SET NULL"))
    to_location_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("org_locations.id", ondelete="SET NULL"))
    from_staff_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"))
    to_staff_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"))
    note_vi: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
