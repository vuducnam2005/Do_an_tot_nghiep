"""Create IDENTITY-68 3NF tables: profile, policy, registration, recovery, MFA, challenges, sessions metadata, OIDC SSO, access requests, ABAC."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261127_0039"
down_revision = "20261127_0038"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "identity_user_profiles",
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("email", sa.String(length=160), nullable=True),
        sa.Column("phone_masked", sa.String(length=32), nullable=True),
        sa.Column("department", sa.String(length=80), nullable=True),
        sa.Column("job_title", sa.String(length=80), nullable=True),
        sa.Column("preferred_locale", sa.String(length=16), nullable=False, server_default=sa.text("'vi-VN'")),
        sa.Column("preferred_timezone", sa.String(length=64), nullable=False, server_default=sa.text("'Asia/Ho_Chi_Minh'")),
        sa.Column("self_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index(
        "ix_identity_user_profiles_email_lower",
        "identity_user_profiles",
        [sa.text("lower(email)")],
        unique=True,
        postgresql_where=sa.text("email IS NOT NULL"),
    )

    op.create_table(
        "identity_security_policies",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("policy_key", sa.String(length=32), nullable=False, unique=True),
        sa.Column("self_registration_mode", sa.String(length=32), nullable=False, server_default=sa.text("'DISABLED_ADMIN_ONLY'")),
        sa.Column("default_registration_role", sa.String(length=24), nullable=False, server_default=sa.text("'viewer'")),
        sa.Column("recovery_mode", sa.String(length=32), nullable=False, server_default=sa.text("'CONTROLLED_ADMIN_HANDOFF'")),
        sa.Column("recovery_token_ttl_minutes", sa.Integer(), nullable=False, server_default=sa.text("15")),
        sa.Column("session_max_ttl_hours", sa.Integer(), nullable=False, server_default=sa.text("8")),
        sa.Column("max_concurrent_sessions_per_user", sa.Integer(), nullable=False, server_default=sa.text("5")),
        sa.Column("require_mfa_for_roles_csv", sa.String(length=64), nullable=False, server_default=sa.text("''")),
        sa.Column("lock_on_ip_change", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("abac_enforced", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("updated_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("self_registration_mode IN ('DISABLED_ADMIN_ONLY', 'APPROVAL_REQUIRED')", name="ck_id_sec_pol_reg_mode"),
        sa.CheckConstraint("default_registration_role IN ('viewer', 'analyst')", name="ck_id_sec_pol_reg_role"),
        sa.CheckConstraint("recovery_mode IN ('CONTROLLED_ADMIN_HANDOFF', 'SMTP_EMAIL_AND_ADMIN')", name="ck_id_sec_pol_rec_mode"),
        sa.CheckConstraint("recovery_token_ttl_minutes >= 5 AND recovery_token_ttl_minutes <= 60", name="ck_id_sec_pol_rec_ttl"),
        sa.CheckConstraint("session_max_ttl_hours >= 1 AND session_max_ttl_hours <= 72", name="ck_id_sec_pol_ses_ttl"),
        sa.CheckConstraint("max_concurrent_sessions_per_user >= 1 AND max_concurrent_sessions_per_user <= 50", name="ck_id_sec_pol_max_ses"),
    )

    op.create_table(
        "identity_registration_requests",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=160), nullable=True),
        sa.Column("requested_role", sa.String(length=24), nullable=False, server_default=sa.text("'viewer'")),
        sa.Column("requested_reason", sa.String(length=400), nullable=True),
        sa.Column("password_hash", sa.String(length=512), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default=sa.text("'PENDING'")),
        sa.Column("reviewed_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.String(length=400), nullable=True),
        sa.Column("created_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('PENDING', 'APPROVED', 'REJECTED', 'CANCELLED')", name="ck_id_reg_req_status"),
        sa.CheckConstraint("requested_role IN ('viewer', 'analyst')", name="ck_id_reg_req_role"),
    )
    op.create_index("ix_id_reg_req_status_created", "identity_registration_requests", ["status", "created_at"])
    op.create_index("ix_id_reg_req_username", "identity_registration_requests", ["username"])

    op.create_table(
        "identity_recovery_tokens",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("delivery_channel", sa.String(length=32), nullable=False, server_default=sa.text("'ADMIN_HANDOFF'")),
        sa.Column("issued_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("request_ip", sa.String(length=64), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("delivery_channel IN ('ADMIN_HANDOFF', 'SMTP_EMAIL', 'SELF_REQUEST_PENDING')", name="ck_id_rec_tok_channel"),
        sa.CheckConstraint("attempt_count >= 0 AND attempt_count <= 20", name="ck_id_rec_tok_attempts"),
    )
    op.create_index("ix_id_rec_tok_user_created", "identity_recovery_tokens", ["user_id", "created_at"])

    op.create_table(
        "identity_mfa_credentials",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("factor_label", sa.String(length=80), nullable=False, server_default=sa.text("'Ứng dụng xác thực'")),
        sa.Column("totp_secret_encrypted", sa.Text(), nullable=True),
        sa.Column("pending_secret_encrypted", sa.Text(), nullable=True),
        sa.Column("recovery_codes_hashes_json", sa.Text(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("last_verified_step", sa.BigInteger(), nullable=True),
        sa.Column("enrolled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "identity_auth_challenges",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("challenge_type", sa.String(length=24), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("provider_key", sa.String(length=32), nullable=True),
        sa.Column("nonce_or_verifier_encrypted", sa.Text(), nullable=True),
        sa.Column("client_ip", sa.String(length=64), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("challenge_type IN ('MFA_LOGIN', 'OIDC_PKCE')", name="ck_id_auth_chl_type"),
    )
    op.create_index("ix_id_auth_chl_expires", "identity_auth_challenges", ["expires_at"])

    op.create_table(
        "identity_session_metadata",
        sa.Column("session_id", sa.BigInteger(), sa.ForeignKey("auth_sessions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("device_label", sa.String(length=80), nullable=False, server_default=sa.text("'Trình duyệt Web'")),
        sa.Column("user_agent_summary", sa.String(length=160), nullable=True),
        sa.Column("auth_method", sa.String(length=32), nullable=False, server_default=sa.text("'PASSWORD'")),
        sa.Column("mfa_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("mfa_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "identity_oidc_providers",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("provider_key", sa.String(length=32), nullable=False, unique=True),
        sa.Column("display_name", sa.String(length=80), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("client_id", sa.String(length=256), nullable=False, server_default=sa.text("''")),
        sa.Column("client_secret_encrypted", sa.Text(), nullable=True),
        sa.Column("issuer_url", sa.String(length=512), nullable=False, server_default=sa.text("''")),
        sa.Column("authorization_endpoint", sa.String(length=512), nullable=False, server_default=sa.text("''")),
        sa.Column("token_endpoint", sa.String(length=512), nullable=False, server_default=sa.text("''")),
        sa.Column("jwks_uri", sa.String(length=512), nullable=False, server_default=sa.text("''")),
        sa.Column("redirect_uri", sa.String(length=512), nullable=False, server_default=sa.text("''")),
        sa.Column("allowed_domains_csv", sa.String(length=512), nullable=False, server_default=sa.text("''")),
        sa.Column("auto_link_by_verified_email", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("updated_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("provider_key IN ('google', 'microsoft')", name="ck_id_oidc_provider_key"),
    )

    op.create_table(
        "identity_sso_links",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider_key", sa.String(length=32), nullable=False),
        sa.Column("subject_id", sa.String(length=256), nullable=False),
        sa.Column("external_email", sa.String(length=160), nullable=True),
        sa.Column("linked_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("provider_key", "subject_id", name="uq_id_sso_provider_subject"),
        sa.UniqueConstraint("user_id", "provider_key", name="uq_id_sso_user_provider"),
    )

    op.create_table(
        "identity_access_requests",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("requester_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("request_type", sa.String(length=32), nullable=False),
        sa.Column("requested_role", sa.String(length=24), nullable=True),
        sa.Column("requested_location_mode", sa.String(length=24), nullable=True),
        sa.Column("requested_location_public_ids_json", sa.Text(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("prior_role_snapshot", sa.String(length=24), nullable=True),
        sa.Column("prior_location_mode_snapshot", sa.String(length=24), nullable=True),
        sa.Column("justification", sa.String(length=400), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default=sa.text("'PENDING'")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.String(length=400), nullable=True),
        sa.Column("revoked_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("request_type IN ('ROLE_ELEVATION', 'LOCATION_SCOPE', 'ABAC_EXCEPTION')", name="ck_id_acc_req_type"),
        sa.CheckConstraint("status IN ('PENDING', 'APPROVED', 'REJECTED', 'REVOKED')", name="ck_id_acc_req_status"),
        sa.CheckConstraint("requested_role IS NULL OR requested_role IN ('manager', 'analyst', 'viewer')", name="ck_id_acc_req_non_admin_role"),
    )
    op.create_index("ix_id_acc_req_status_created", "identity_access_requests", ["status", "created_at"])
    op.create_index("ix_id_acc_req_target_user", "identity_access_requests", ["target_user_id"])

    op.create_table(
        "identity_abac_policies",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("policy_name", sa.String(length=120), nullable=False, unique=True),
        sa.Column("effect", sa.String(length=16), nullable=False, server_default=sa.text("'DENY'")),
        sa.Column("target_role", sa.String(length=24), nullable=True),
        sa.Column("resource_domain", sa.String(length=32), nullable=False),
        sa.Column("action_scope", sa.String(length=16), nullable=False, server_default=sa.text("'ALL'")),
        sa.Column("condition_location_access_mode", sa.String(length=24), nullable=True),
        sa.Column("condition_require_mfa", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("condition_allowed_hour_start", sa.Integer(), nullable=True),
        sa.Column("condition_allowed_hour_end", sa.Integer(), nullable=True),
        sa.Column("priority", sa.Integer(), nullable=False, server_default=sa.text("100")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("description_vi", sa.String(length=400), nullable=True),
        sa.Column("created_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("effect IN ('ALLOW', 'DENY')", name="ck_id_abac_effect"),
        sa.CheckConstraint("resource_domain IN ('REPORTS_EXPORT', 'SENSITIVE_PII', 'ANALYTICS', 'FINANCE', 'OPS', 'ALL')", name="ck_id_abac_domain"),
        sa.CheckConstraint("action_scope IN ('READ', 'WRITE', 'EXPORT', 'ALL')", name="ck_id_abac_action"),
    )
    op.create_index("ix_id_abac_active_prio", "identity_abac_policies", ["is_active", "priority"])


def downgrade() -> None:
    op.drop_index("ix_id_abac_active_prio", table_name="identity_abac_policies")
    op.drop_table("identity_abac_policies")
    op.drop_index("ix_id_acc_req_target_user", table_name="identity_access_requests")
    op.drop_index("ix_id_acc_req_status_created", table_name="identity_access_requests")
    op.drop_table("identity_access_requests")
    op.drop_table("identity_sso_links")
    op.drop_table("identity_oidc_providers")
    op.drop_table("identity_session_metadata")
    op.drop_index("ix_id_auth_chl_expires", table_name="identity_auth_challenges")
    op.drop_table("identity_auth_challenges")
    op.drop_table("identity_mfa_credentials")
    op.drop_index("ix_id_rec_tok_user_created", table_name="identity_recovery_tokens")
    op.drop_table("identity_recovery_tokens")
    op.drop_index("ix_id_reg_req_username", table_name="identity_registration_requests")
    op.drop_index("ix_id_reg_req_status_created", table_name="identity_registration_requests")
    op.drop_table("identity_registration_requests")
    op.drop_table("identity_security_policies")
    op.drop_index("ix_identity_user_profiles_email_lower", table_name="identity_user_profiles")
    op.drop_table("identity_user_profiles")
