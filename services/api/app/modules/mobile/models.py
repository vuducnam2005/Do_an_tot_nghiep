"""Normalized 3NF ORM models for MOBILE-54 (registered mobile devices, encrypted push subscriptions, fail-closed dispatch logs)."""

from __future__ import annotations

from datetime import datetime, timezone

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class MobileDevice(Base):
    """Registered mobile device bound to an auth user and server-side auth session."""

    __tablename__ = "mobile_devices"
    __table_args__ = (
        UniqueConstraint("user_id", "device_install_id", name="uq_mobile_devices_user_install"),
        CheckConstraint(
            "platform IN ('IOS', 'ANDROID', 'EXPO_WEB_PREVIEW')",
            name="ck_mobile_devices_platform",
        ),
        CheckConstraint(
            "biometric_type IN ('NONE', 'FACE_ID', 'TOUCH_ID', 'BIOMETRICS')",
            name="ck_mobile_devices_biometric_type",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'REVOKED')",
            name="ck_mobile_devices_status",
        ),
        Index("ix_mobile_devices_user_status", "user_id", "status"),
        Index("ix_mobile_devices_session_id", "session_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    session_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_sessions.id", ondelete="SET NULL"),
        nullable=True,
    )
    tenant_public_id: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="ten_default_retail",
        server_default=sa.text("'ten_default_retail'"),
    )
    device_install_id: Mapped[str] = mapped_column(String(80), nullable=False)
    platform: Mapped[str] = mapped_column(String(24), nullable=False)
    device_name: Mapped[str] = mapped_column(String(120), nullable=False)
    os_version: Mapped[str] = mapped_column(String(48), nullable=False)
    app_version: Mapped[str] = mapped_column(String(32), nullable=False)
    contract_version: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="v1",
        server_default=sa.text("'v1'"),
    )
    biometric_unlock_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    biometric_type: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="NONE",
        server_default=sa.text("'NONE'"),
    )
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="ACTIVE",
        server_default=sa.text("'ACTIVE'"),
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_reason: Mapped[str | None] = mapped_column(String(240), nullable=True)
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


class MobilePushSubscription(Base):
    """Encrypted device push token & permission metadata (excluded from plaintext backups)."""

    __tablename__ = "mobile_push_subscriptions"
    __table_args__ = (
        CheckConstraint(
            "provider IN ('EXPO_PUSH', 'FCM', 'APNS', 'NONE')",
            name="ck_mobile_push_sub_provider",
        ),
        CheckConstraint(
            "permission_status IN ('NOT_DETERMINED', 'DENIED', 'GRANTED')",
            name="ck_mobile_push_sub_perm",
        ),
        CheckConstraint(
            "min_severity IN ('CRITICAL', 'WARNING', 'INFO')",
            name="ck_mobile_push_sub_sev",
        ),
        Index("ix_mobile_push_sub_user_enabled", "user_id", "is_enabled"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    device_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("mobile_devices.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="NONE",
        server_default=sa.text("'NONE'"),
    )
    permission_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="NOT_DETERMINED",
        server_default=sa.text("'NOT_DETERMINED'"),
    )
    token_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    min_severity: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="CRITICAL",
        server_default=sa.text("'CRITICAL'"),
    )
    is_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    last_registered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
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


class MobilePushDispatchLog(Base):
    """Fail-closed audit record of mobile push dispatch evaluations & delivery attempts."""

    __tablename__ = "mobile_push_dispatch_logs"
    __table_args__ = (
        CheckConstraint(
            "provider IN ('EXPO_PUSH', 'FCM', 'APNS', 'NONE')",
            name="ck_mobile_push_log_provider",
        ),
        CheckConstraint(
            "delivery_status IN ('BLOCKED_PROVIDER_UNCONFIGURED', 'BLOCKED_PERMISSION_DENIED', "
            "'BLOCKED_DEVICE_REVOKED', 'BLOCKED_NO_ACTIVE_SUBSCRIPTION', 'SENT_LIVE')",
            name="ck_mobile_push_log_status",
        ),
        CheckConstraint(
            "(delivery_status <> 'SENT_LIVE') OR (external_provider_configured = true)",
            name="ck_mobile_push_log_no_fake_sent",
        ),
        Index("ix_mobile_push_logs_user_created", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    device_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("mobile_devices.id", ondelete="SET NULL"),
        nullable=True,
    )
    provider: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="NONE",
        server_default=sa.text("'NONE'"),
    )
    external_provider_configured: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    delivery_status: Mapped[str] = mapped_column(String(36), nullable=False)
    deep_link_url: Mapped[str] = mapped_column(String(240), nullable=False)
    title_vi: Mapped[str] = mapped_column(String(160), nullable=False)
    recipient_fingerprint_masked: Mapped[str | None] = mapped_column(String(48), nullable=True)
    reason_code: Mapped[str] = mapped_column(String(64), nullable=False)
    reason_vi: Mapped[str] = mapped_column(String(300), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
