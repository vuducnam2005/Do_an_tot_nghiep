"""Create MOBILE-54 mobile device registration, encrypted push subscriptions, and fail-closed push dispatch log tables.

Revision ID: 20261128_0044
Revises: 20261128_0043
Create Date: 2026-11-28 09:25:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261128_0044"
down_revision = "20261128_0043"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mobile_devices",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "session_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_sessions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("tenant_public_id", sa.String(length=40), nullable=False, server_default=sa.text("'ten_default_retail'")),
        sa.Column("device_install_id", sa.String(length=80), nullable=False),
        sa.Column("platform", sa.String(length=24), nullable=False),
        sa.Column("device_name", sa.String(length=120), nullable=False),
        sa.Column("os_version", sa.String(length=48), nullable=False),
        sa.Column("app_version", sa.String(length=32), nullable=False),
        sa.Column("contract_version", sa.String(length=16), nullable=False, server_default=sa.text("'v1'")),
        sa.Column("biometric_unlock_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("biometric_type", sa.String(length=24), nullable=False, server_default=sa.text("'NONE'")),
        sa.Column("status", sa.String(length=16), nullable=False, server_default=sa.text("'ACTIVE'")),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_reason", sa.String(length=240), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "device_install_id", name="uq_mobile_devices_user_install"),
        sa.CheckConstraint(
            "platform IN ('IOS', 'ANDROID', 'EXPO_WEB_PREVIEW')",
            name="ck_mobile_devices_platform",
        ),
        sa.CheckConstraint(
            "biometric_type IN ('NONE', 'FACE_ID', 'TOUCH_ID', 'BIOMETRICS')",
            name="ck_mobile_devices_biometric_type",
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'REVOKED')",
            name="ck_mobile_devices_status",
        ),
    )
    op.create_index("ix_mobile_devices_user_status", "mobile_devices", ["user_id", "status"])
    op.create_index("ix_mobile_devices_session_id", "mobile_devices", ["session_id"])

    op.create_table(
        "mobile_push_subscriptions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "device_id",
            sa.BigInteger(),
            sa.ForeignKey("mobile_devices.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("provider", sa.String(length=24), nullable=False, server_default=sa.text("'NONE'")),
        sa.Column("permission_status", sa.String(length=24), nullable=False, server_default=sa.text("'NOT_DETERMINED'")),
        sa.Column("token_ciphertext", sa.Text(), nullable=True),
        sa.Column("token_fingerprint", sa.String(length=64), nullable=True),
        sa.Column("min_severity", sa.String(length=16), nullable=False, server_default=sa.text("'CRITICAL'")),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("last_registered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "provider IN ('EXPO_PUSH', 'FCM', 'APNS', 'NONE')",
            name="ck_mobile_push_sub_provider",
        ),
        sa.CheckConstraint(
            "permission_status IN ('NOT_DETERMINED', 'DENIED', 'GRANTED')",
            name="ck_mobile_push_sub_perm",
        ),
        sa.CheckConstraint(
            "min_severity IN ('CRITICAL', 'WARNING', 'INFO')",
            name="ck_mobile_push_sub_sev",
        ),
    )
    op.create_index("ix_mobile_push_sub_user_enabled", "mobile_push_subscriptions", ["user_id", "is_enabled"])

    op.create_table(
        "mobile_push_dispatch_logs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "device_id",
            sa.BigInteger(),
            sa.ForeignKey("mobile_devices.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("provider", sa.String(length=24), nullable=False, server_default=sa.text("'NONE'")),
        sa.Column("external_provider_configured", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("delivery_status", sa.String(length=36), nullable=False),
        sa.Column("deep_link_url", sa.String(length=240), nullable=False),
        sa.Column("title_vi", sa.String(length=160), nullable=False),
        sa.Column("recipient_fingerprint_masked", sa.String(length=48), nullable=True),
        sa.Column("reason_code", sa.String(length=64), nullable=False),
        sa.Column("reason_vi", sa.String(length=300), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "provider IN ('EXPO_PUSH', 'FCM', 'APNS', 'NONE')",
            name="ck_mobile_push_log_provider",
        ),
        sa.CheckConstraint(
            "delivery_status IN ('BLOCKED_PROVIDER_UNCONFIGURED', 'BLOCKED_PERMISSION_DENIED', "
            "'BLOCKED_DEVICE_REVOKED', 'BLOCKED_NO_ACTIVE_SUBSCRIPTION', 'SENT_LIVE')",
            name="ck_mobile_push_log_status",
        ),
        sa.CheckConstraint(
            "(delivery_status <> 'SENT_LIVE') OR (external_provider_configured = true)",
            name="ck_mobile_push_log_no_fake_sent",
        ),
    )
    op.create_index("ix_mobile_push_logs_user_created", "mobile_push_dispatch_logs", ["user_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_mobile_push_logs_user_created", table_name="mobile_push_dispatch_logs")
    op.drop_table("mobile_push_dispatch_logs")

    op.drop_index("ix_mobile_push_sub_user_enabled", table_name="mobile_push_subscriptions")
    op.drop_table("mobile_push_subscriptions")

    op.drop_index("ix_mobile_devices_session_id", table_name="mobile_devices")
    op.drop_index("ix_mobile_devices_user_status", table_name="mobile_devices")
    op.drop_table("mobile_devices")
