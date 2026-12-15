"""Normalized 3NF ORM models for IDENTITY-68 (profiles, policies, registration, recovery, MFA, OIDC SSO, sessions, access requests, ABAC)."""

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
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class IdentityUserProfile(Base):
    """Self-service user profile metadata separated 1:1 from auth_users credentials/roles."""

    __tablename__ = "identity_user_profiles"
    __table_args__ = (
        Index(
            "ix_identity_user_profiles_email_lower",
            sa.text("lower(email)"),
            unique=True,
            postgresql_where=sa.text("email IS NOT NULL"),
        ),
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    email: Mapped[str | None] = mapped_column(String(160), nullable=True, default=None)
    phone_masked: Mapped[str | None] = mapped_column(String(32), nullable=True, default=None)
    department: Mapped[str | None] = mapped_column(String(80), nullable=True, default=None)
    job_title: Mapped[str | None] = mapped_column(String(80), nullable=True, default=None)
    preferred_locale: Mapped[str] = mapped_column(String(16), nullable=False, default="vi-VN")
    preferred_timezone: Mapped[str] = mapped_column(
        String(64), nullable=False, default="Asia/Ho_Chi_Minh"
    )
    self_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )


class IdentityUserAvatar(Base):
    """Server-validated profile avatar metadata stored 1:1 per user outside public web roots."""

    __tablename__ = "identity_user_avatars"

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    avatar_version: Mapped[str] = mapped_column(String(32), nullable=False)
    storage_relpath: Mapped[str] = mapped_column(String(256), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hex: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )


class IdentitySecurityPolicy(Base):
    """Organizational policy governing self-registration, recovery TTL, concurrent sessions, and MFA enforcement."""

    __tablename__ = "identity_security_policies"
    __table_args__ = (
        CheckConstraint(
            "self_registration_mode IN ('DISABLED_ADMIN_ONLY', 'APPROVAL_REQUIRED')",
            name="ck_id_sec_pol_reg_mode",
        ),
        CheckConstraint(
            "default_registration_role IN ('viewer', 'analyst')",
            name="ck_id_sec_pol_reg_role",
        ),
        CheckConstraint(
            "recovery_mode IN ('CONTROLLED_ADMIN_HANDOFF', 'SMTP_EMAIL_AND_ADMIN')",
            name="ck_id_sec_pol_rec_mode",
        ),
        CheckConstraint(
            "recovery_token_ttl_minutes >= 5 AND recovery_token_ttl_minutes <= 60",
            name="ck_id_sec_pol_rec_ttl",
        ),
        CheckConstraint(
            "session_max_ttl_hours >= 1 AND session_max_ttl_hours <= 72",
            name="ck_id_sec_pol_ses_ttl",
        ),
        CheckConstraint(
            "max_concurrent_sessions_per_user >= 1 AND max_concurrent_sessions_per_user <= 50",
            name="ck_id_sec_pol_max_ses",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    policy_key: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, default="default_policy")
    self_registration_mode: Mapped[str] = mapped_column(
        String(32), nullable=False, default="DISABLED_ADMIN_ONLY"
    )
    default_registration_role: Mapped[str] = mapped_column(
        String(24), nullable=False, default="viewer"
    )
    recovery_mode: Mapped[str] = mapped_column(
        String(32), nullable=False, default="CONTROLLED_ADMIN_HANDOFF"
    )
    recovery_token_ttl_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    session_max_ttl_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=8)
    max_concurrent_sessions_per_user: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    require_mfa_for_roles_csv: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    lock_on_ip_change: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa.text("false")
    )
    abac_enforced: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=sa.text("true")
    )
    updated_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )


class IdentityRegistrationRequest(Base):
    """Pending/approved self-registration requests governed by IdentitySecurityPolicy."""

    __tablename__ = "identity_registration_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING', 'APPROVED', 'REJECTED', 'CANCELLED')",
            name="ck_id_reg_req_status",
        ),
        CheckConstraint(
            "requested_role IN ('viewer', 'analyst')",
            name="ck_id_reg_req_role",
        ),
        Index("ix_id_reg_req_status_created", "status", "created_at"),
        Index("ix_id_reg_req_username", "username"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    username: Mapped[str] = mapped_column(String(64), nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str | None] = mapped_column(String(160), nullable=True, default=None)
    requested_role: Mapped[str] = mapped_column(String(24), nullable=False, default="viewer")
    requested_reason: Mapped[str | None] = mapped_column(String(400), nullable=True, default=None)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    reviewed_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True, default=None
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
    review_note: Mapped[str | None] = mapped_column(String(400), nullable=True, default=None)
    created_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True, default=None
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )


class IdentityRecoveryToken(Base):
    """Single-use SHA-256 hashed password recovery tokens (never stored plaintext)."""

    __tablename__ = "identity_recovery_tokens"
    __table_args__ = (
        CheckConstraint(
            "delivery_channel IN ('ADMIN_HANDOFF', 'SMTP_EMAIL', 'SELF_REQUEST_PENDING')",
            name="ck_id_rec_tok_channel",
        ),
        CheckConstraint(
            "attempt_count >= 0 AND attempt_count <= 20",
            name="ck_id_rec_tok_attempts",
        ),
        Index("ix_id_rec_tok_user_created", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    delivery_channel: Mapped[str] = mapped_column(
        String(32), nullable=False, default="ADMIN_HANDOFF"
    )
    issued_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True, default=None
    )
    request_ip: Mapped[str | None] = mapped_column(String(64), nullable=True, default=None)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )


class IdentityMfaCredential(Base):
    """Encrypted TOTP seed and SHA-256 hashed single-use backup codes with anti-replay step tracker."""

    __tablename__ = "identity_mfa_credentials"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    is_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa.text("false")
    )
    factor_label: Mapped[str] = mapped_column(
        String(80), nullable=False, default="Ứng dụng xác thực"
    )
    totp_secret_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    pending_secret_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    recovery_codes_hashes_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    last_verified_step: Mapped[int | None] = mapped_column(BigInteger, nullable=True, default=None)
    enrolled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )


class IdentityAuthChallenge(Base):
    """Short-lived single-use MFA login challenges and OIDC PKCE state/nonce/verifier records."""

    __tablename__ = "identity_auth_challenges"
    __table_args__ = (
        CheckConstraint(
            "challenge_type IN ('MFA_LOGIN', 'OIDC_PKCE')",
            name="ck_id_auth_chl_type",
        ),
        Index("ix_id_auth_chl_expires", "expires_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    challenge_type: Mapped[str] = mapped_column(String(24), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=True, default=None
    )
    provider_key: Mapped[str | None] = mapped_column(String(32), nullable=True, default=None)
    nonce_or_verifier_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    client_ip: Mapped[str | None] = mapped_column(String(64), nullable=True, default=None)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )


class IdentitySessionMetadata(Base):
    """Per-session device label, user-agent summary, auth method, and MFA verification state."""

    __tablename__ = "identity_session_metadata"

    session_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_sessions.id", ondelete="CASCADE"),
        primary_key=True,
    )
    device_label: Mapped[str] = mapped_column(String(80), nullable=False, default="Trình duyệt Web")
    user_agent_summary: Mapped[str | None] = mapped_column(String(160), nullable=True, default=None)
    auth_method: Mapped[str] = mapped_column(String(32), nullable=False, default="PASSWORD")
    mfa_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa.text("false")
    )
    mfa_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )


class IdentityOidcProvider(Base):
    """Configured external OIDC identity providers (Google / Microsoft) with encrypted client_secret."""

    __tablename__ = "identity_oidc_providers"
    __table_args__ = (
        CheckConstraint(
            "provider_key IN ('google', 'microsoft')",
            name="ck_id_oidc_provider_key",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    provider_key: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    is_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa.text("false")
    )
    client_id: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    client_secret_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    issuer_url: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    authorization_endpoint: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    token_endpoint: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    jwks_uri: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    redirect_uri: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    allowed_domains_csv: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    auto_link_by_verified_email: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa.text("false")
    )
    updated_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True, default=None
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )


class IdentitySsoLink(Base):
    """Explicit OIDC (provider_key, subject_id) link to an internal AuthUser."""

    __tablename__ = "identity_sso_links"
    __table_args__ = (
        UniqueConstraint("provider_key", "subject_id", name="uq_id_sso_provider_subject"),
        UniqueConstraint("user_id", "provider_key", name="uq_id_sso_user_provider"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=False
    )
    provider_key: Mapped[str] = mapped_column(String(32), nullable=False)
    subject_id: Mapped[str] = mapped_column(String(256), nullable=False)
    external_email: Mapped[str | None] = mapped_column(String(160), nullable=True, default=None)
    linked_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True, default=None
    )
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )


class IdentityAccessRequest(Base):
    """Controlled grant/revoke workflow for role elevation or branch/location scope extensions."""

    __tablename__ = "identity_access_requests"
    __table_args__ = (
        CheckConstraint(
            "request_type IN ('ROLE_ELEVATION', 'LOCATION_SCOPE', 'ABAC_EXCEPTION')",
            name="ck_id_acc_req_type",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'APPROVED', 'REJECTED', 'REVOKED')",
            name="ck_id_acc_req_status",
        ),
        CheckConstraint(
            "requested_role IS NULL OR requested_role IN ('manager', 'analyst', 'viewer')",
            name="ck_id_acc_req_non_admin_role",
        ),
        Index("ix_id_acc_req_status_created", "status", "created_at"),
        Index("ix_id_acc_req_target_user", "target_user_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    requester_user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=False
    )
    target_user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=False
    )
    request_type: Mapped[str] = mapped_column(String(32), nullable=False)
    requested_role: Mapped[str | None] = mapped_column(String(24), nullable=True, default=None)
    requested_location_mode: Mapped[str | None] = mapped_column(
        String(24), nullable=True, default=None
    )
    requested_location_public_ids_json: Mapped[str] = mapped_column(
        Text, nullable=False, default="[]"
    )
    prior_role_snapshot: Mapped[str | None] = mapped_column(String(24), nullable=True, default=None)
    prior_location_mode_snapshot: Mapped[str | None] = mapped_column(
        String(24), nullable=True, default=None
    )
    justification: Mapped[str] = mapped_column(String(400), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
    reviewed_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True, default=None
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
    review_note: Mapped[str | None] = mapped_column(String(400), nullable=True, default=None)
    revoked_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True, default=None
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )


class IdentityAbacPolicy(Base):
    """Declarative Attribute-Based Access Control rules evaluated server-side."""

    __tablename__ = "identity_abac_policies"
    __table_args__ = (
        CheckConstraint("effect IN ('ALLOW', 'DENY')", name="ck_id_abac_effect"),
        CheckConstraint(
            "resource_domain IN ('REPORTS_EXPORT', 'SENSITIVE_PII', 'ANALYTICS', 'FINANCE', 'OPS', 'ALL')",
            name="ck_id_abac_domain",
        ),
        CheckConstraint(
            "action_scope IN ('READ', 'WRITE', 'EXPORT', 'ALL')",
            name="ck_id_abac_action",
        ),
        Index("ix_id_abac_active_prio", "is_active", "priority"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    policy_name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    effect: Mapped[str] = mapped_column(String(16), nullable=False, default="DENY")
    target_role: Mapped[str | None] = mapped_column(String(24), nullable=True, default=None)
    resource_domain: Mapped[str] = mapped_column(String(32), nullable=False)
    action_scope: Mapped[str] = mapped_column(String(16), nullable=False, default="ALL")
    condition_location_access_mode: Mapped[str | None] = mapped_column(
        String(24), nullable=True, default=None
    )
    condition_require_mfa: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa.text("false")
    )
    condition_allowed_hour_start: Mapped[int | None] = mapped_column(
        Integer, nullable=True, default=None
    )
    condition_allowed_hour_end: Mapped[int | None] = mapped_column(
        Integer, nullable=True, default=None
    )
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=sa.text("true")
    )
    description_vi: Mapped[str | None] = mapped_column(String(400), nullable=True, default=None)
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True, default=None
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )
