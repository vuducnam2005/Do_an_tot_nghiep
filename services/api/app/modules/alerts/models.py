from __future__ import annotations

from datetime import date, datetime, timezone

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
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


class AlertRuleConfig(Base):
    """Per-namespace alert rule configuration with severity, threshold, dedupe window, and capability guard."""

    __tablename__ = "alert_rule_configs"
    __table_args__ = (
        UniqueConstraint("source_namespace", "rule_code", name="uq_alert_rule_configs_ns_code"),
        CheckConstraint(
            "severity IN ('CRITICAL', 'WARNING', 'INFO')",
            name="ck_alert_rule_configs_severity",
        ),
        CheckConstraint(
            "capability_status IN ('AVAILABLE', 'AWAITING_SOURCE_MODULE')",
            name="ck_alert_rule_configs_capability",
        ),
        CheckConstraint(
            "dedupe_window_hours >= 1 AND dedupe_window_hours <= 720",
            name="ck_alert_rule_configs_dedupe_hours",
        ),
        CheckConstraint(
            "cooldown_minutes >= 0 AND cooldown_minutes <= 10080",
            name="ck_alert_rule_configs_cooldown",
        ),
        CheckConstraint(
            "NOT (capability_status = 'AWAITING_SOURCE_MODULE' AND is_enabled = true)",
            name="ck_alert_rule_configs_no_enable_unbuilt",
        ),
        Index("ix_alert_rule_configs_ns_enabled", "source_namespace", "is_enabled"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    rule_code: Mapped[str] = mapped_column(String(48), nullable=False)
    name_vi: Mapped[str] = mapped_column(String(160), nullable=False)
    description_vi: Mapped[str] = mapped_column(String(400), nullable=False)
    source_domain: Mapped[str] = mapped_column(String(36), nullable=False)
    required_permission: Mapped[str] = mapped_column(String(48), nullable=False)
    capability_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="AVAILABLE",
        server_default=sa.text("'AVAILABLE'"),
    )
    unavailable_reason_vi: Mapped[str | None] = mapped_column(String(300), nullable=True)
    is_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
    )
    severity: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="WARNING",
        server_default=sa.text("'WARNING'"),
    )
    threshold_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    threshold_unit_label_vi: Mapped[str | None] = mapped_column(String(48), nullable=True)
    dedupe_window_hours: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=24,
        server_default=sa.text("24"),
    )
    cooldown_minutes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=60,
        server_default=sa.text("60"),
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
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class AlertEvent(Base):
    """Deduplicated operational alert event with distinct OPEN -> ACKNOWLEDGED -> RESOLVED lifecycle."""

    __tablename__ = "alert_events"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "dedupe_key",
            "episode_number",
            name="uq_alert_events_ns_dedupe_ep",
        ),
        CheckConstraint(
            "severity IN ('CRITICAL', 'WARNING', 'INFO')",
            name="ck_alert_events_severity",
        ),
        CheckConstraint(
            "lifecycle_status IN ('OPEN', 'ACKNOWLEDGED', 'RESOLVED')",
            name="ck_alert_events_lifecycle",
        ),
        CheckConstraint("episode_number >= 1", name="ck_alert_events_episode_pos"),
        CheckConstraint("occurrence_count >= 1", name="ck_alert_events_occ_pos"),
        Index(
            "uq_alert_events_active_dedupe",
            "source_namespace",
            "dedupe_key",
            unique=True,
            postgresql_where=sa.text("lifecycle_status IN ('OPEN', 'ACKNOWLEDGED')"),
        ),
        Index(
            "ix_alert_events_ns_status_seen",
            "source_namespace",
            "lifecycle_status",
            "last_seen_at",
        ),
        Index(
            "ix_alert_events_ns_loc",
            "source_namespace",
            "location_public_id",
            "last_seen_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    rule_code: Mapped[str] = mapped_column(String(48), nullable=False)
    source_domain: Mapped[str] = mapped_column(String(36), nullable=False)
    required_permission: Mapped[str] = mapped_column(String(48), nullable=False)
    dedupe_key: Mapped[str] = mapped_column(String(160), nullable=False)
    episode_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=sa.text("1"),
    )
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    lifecycle_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="OPEN",
        server_default=sa.text("'OPEN'"),
    )
    signal_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
    )
    location_public_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    location_name: Mapped[str | None] = mapped_column(String(140), nullable=True)
    category_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    product_public_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    headline_vi: Mapped[str] = mapped_column(String(255), nullable=False)
    summary_vi: Mapped[str] = mapped_column(Text, nullable=False)
    source_ref_type: Mapped[str] = mapped_column(String(40), nullable=False)
    source_ref_id: Mapped[str | None] = mapped_column(String(96), nullable=True)
    source_link_path: Mapped[str] = mapped_column(String(255), nullable=False)
    source_link_label_vi: Mapped[str] = mapped_column(String(120), nullable=False)
    evidence_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="{}",
        server_default=sa.text("'{}'"),
    )
    occurrence_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=sa.text("1"),
    )
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    acknowledged_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledge_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    resolved_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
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


class AlertUserState(Base):
    """Per-user inbox state (read/unread and personal snooze) strictly isolated from operational ACK/RESOLVED."""

    __tablename__ = "alert_user_states"
    __table_args__ = (
        UniqueConstraint("alert_event_id", "user_id", name="uq_alert_user_states_event_user"),
        Index("ix_alert_user_states_user_read", "user_id", "is_read", "snoozed_until"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    alert_event_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("alert_events.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    is_read: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    snoozed_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    snooze_reason: Mapped[str | None] = mapped_column(String(240), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class AlertOperationalTask(Base):
    """Actionable operational task linked to an alert or analytical finding (OPEN -> IN_PROGRESS -> RESOLVED)."""

    __tablename__ = "alert_operational_tasks"
    __table_args__ = (
        CheckConstraint(
            "priority IN ('CRITICAL', 'HIGH', 'MEDIUM', 'LOW')",
            name="ck_alert_tasks_priority",
        ),
        CheckConstraint(
            "status IN ('OPEN', 'IN_PROGRESS', 'RESOLVED')",
            name="ck_alert_tasks_status",
        ),
        Index(
            "ix_alert_tasks_ns_status_due",
            "source_namespace",
            "status",
            "due_date",
            "created_at",
        ),
        Index(
            "ix_alert_tasks_ns_assignee",
            "source_namespace",
            "assignee_user_id",
            "status",
        ),
        Index(
            "ix_alert_tasks_ns_loc",
            "source_namespace",
            "location_public_id",
            "status",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    alert_event_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("alert_events.id", ondelete="SET NULL"),
        nullable=True,
    )
    location_public_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    location_name: Mapped[str | None] = mapped_column(String(140), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="HIGH",
        server_default=sa.text("'HIGH'"),
    )
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="OPEN",
        server_default=sa.text("'OPEN'"),
    )
    source_module: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="ALERTS",
        server_default=sa.text("'ALERTS'"),
    )
    source_ref_id: Mapped[str | None] = mapped_column(String(96), nullable=True)
    source_link_path: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        default="/alerts",
        server_default=sa.text("'/alerts'"),
    )
    source_link_label_vi: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
        default="Mở nguồn phát sinh",
        server_default=sa.text("'Mở nguồn phát sinh'"),
    )
    assignee_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolved_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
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


class AlertOperationalTaskEvent(Base):
    """Immutable audit & note timeline entry for an AlertOperationalTask."""

    __tablename__ = "alert_operational_task_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('CREATED', 'STATUS_CHANGED', 'ASSIGNEE_CHANGED', 'DUE_DATE_CHANGED', 'PRIORITY_CHANGED', 'NOTE_ADDED')",
            name="ck_alert_task_events_type",
        ),
        Index("ix_alert_task_events_task_created", "task_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    task_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("alert_operational_tasks.id", ondelete="CASCADE"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    note: Mapped[str | None] = mapped_column(String(800), nullable=True)
    metadata_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="{}",
        server_default=sa.text("'{}'"),
    )
    actor_user_id: Mapped[int | None] = mapped_column(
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


class AlertChannelPreference(Base):
    """Per-user notification delivery channel preferences (Web inbox primary; Email/Mobile gated by consent & provider)."""

    __tablename__ = "alert_channel_preferences"
    __table_args__ = (
        UniqueConstraint("source_namespace", "user_id", name="uq_alert_channel_prefs_ns_user"),
        CheckConstraint(
            "email_min_severity IN ('CRITICAL', 'WARNING', 'INFO')",
            name="ck_alert_channel_prefs_email_sev",
        ),
        CheckConstraint(
            "mobile_min_severity IN ('CRITICAL', 'WARNING', 'INFO')",
            name="ck_alert_channel_prefs_mobile_sev",
        ),
        CheckConstraint(
            "mobile_permission_state IN ('NOT_SUPPORTED_WEB_ONLY', 'PERMISSION_NOT_GRANTED', 'DEVICE_REGISTERED')",
            name="ck_alert_channel_prefs_mobile_perm",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    web_in_app_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
    )
    email_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    email_address: Mapped[str | None] = mapped_column(String(160), nullable=True)
    email_min_severity: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="CRITICAL",
        server_default=sa.text("'CRITICAL'"),
    )
    email_consent_granted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    mobile_push_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    mobile_min_severity: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="CRITICAL",
        server_default=sa.text("'CRITICAL'"),
    )
    mobile_permission_state: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
        default="NOT_SUPPORTED_WEB_ONLY",
        server_default=sa.text("'NOT_SUPPORTED_WEB_ONLY'"),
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


class AlertChannelDeliveryLog(Base):
    """Fail-closed audit record of alert delivery attempts across Web, Email, and Mobile adapters."""

    __tablename__ = "alert_channel_delivery_logs"
    __table_args__ = (
        CheckConstraint(
            "channel IN ('WEB_INBOX', 'EMAIL_SMTP', 'MOBILE_PUSH')",
            name="ck_alert_delivery_logs_channel",
        ),
        CheckConstraint(
            "delivery_status IN ('DELIVERED_IN_APP', 'SKIPPED_NOT_OPTED_IN', 'BLOCKED_PROVIDER_DISABLED', 'BLOCKED_NO_DEVICE_TOKEN', 'FAILED_TRANSPORT', 'SENT_SMTP')",
            name="ck_alert_delivery_logs_status",
        ),
        Index(
            "ix_alert_delivery_logs_ns_user_created",
            "source_namespace",
            "user_id",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    alert_event_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("alert_events.id", ondelete="SET NULL"),
        nullable=True,
    )
    user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    channel: Mapped[str] = mapped_column(String(24), nullable=False)
    delivery_status: Mapped[str] = mapped_column(String(36), nullable=False)
    recipient_redacted: Mapped[str | None] = mapped_column(String(160), nullable=True)
    reason_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason_vi: Mapped[str] = mapped_column(String(300), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
