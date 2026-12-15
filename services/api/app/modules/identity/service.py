"""Core service logic for IDENTITY-68: self-profile, org policy, controlled registration, recovery, MFA, sessions, access requests & ABAC."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import secrets
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    IdentityConflictError,
    IdentityForbiddenError,
    IdentityNotFoundError,
    IdentityValidationError,
    InvalidCredentialsError,
    LastAdminProtectedError,
    MfaVerificationError,
    UserNotFoundError,
)
from app.modules.audit.writer import record_central_audit_event_safe
from app.modules.auth.models import AuthSession, AuthUser
from app.modules.auth.schemas import (
    AuthUserPublic,
    LoginResponse,
    MfaLoginChallengeResponse,
    UserRole,
    VALID_USER_ROLES,
    normalize_username,
)
from app.modules.auth.service import (
    generate_session_token,
    hash_password,
    hash_session_token,
    sanitize_client_ip,
    verify_dummy_password,
    verify_password,
)
from app.modules.identity.crypto import (
    build_otpauth_uri,
    generate_recovery_codes,
    generate_totp_secret_base32,
    hash_opaque_token,
    summarize_user_agent,
    verify_and_consume_recovery_code,
    verify_totp_code_with_step,
)
from app.modules.identity.models import (
    IdentityAbacPolicy,
    IdentityAccessRequest,
    IdentityAuthChallenge,
    IdentityMfaCredential,
    IdentityRecoveryToken,
    IdentityRegistrationRequest,
    IdentitySecurityPolicy,
    IdentitySessionMetadata,
    IdentityUserProfile,
)
from app.modules.identity.oidc_service import (
    list_admin_oidc_providers,
    list_public_oidc_providers,
    list_user_sso_links,
)
from app.modules.identity.schemas import (
    AbacPolicyItem,
    AccessRequestItem,
    AdminRecoveryHandoffResponse,
    CreateAbacPolicyRequest,
    CreateAccessRequestPayload,
    DecideAccessRequestPayload,
    DecideRegistrationRequest,
    IdentityAdminWorkspaceResponse,
    IdentityMeWorkspaceResponse,
    IdentitySecurityPolicyPublic,
    IdentitySessionDeviceItem,
    IdentityUserProfilePublic,
    MfaDisableResponse,
    MfaEnrollConfirmResponse,
    MfaEnrollStartResponse,
    MfaStatusPublic,
    PublicAuthOptionsResponse,
    RecoveryConfirmResponse,
    RecoveryInitiateResponse,
    RegistrationRequestItem,
    RevokeAccessRequestPayload,
    SelfRegisterRequest,
    SelfRegisterResponse,
    UpdateAbacPolicyRequest,
    UpdateIdentitySecurityPolicyRequest,
    UpdateSelfProfileRequest,
)
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.sources.security import decrypt_source_secret, encrypt_source_secret

_MFA_CHALLENGE_TTL = timedelta(minutes=5)
_MAX_RECOVERY_ATTEMPTS = 5
_MAX_MFA_CHALLENGE_ATTEMPTS = 5


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def get_or_create_security_policy(session: Session) -> IdentitySecurityPolicy:
    row = session.scalar(
        select(IdentitySecurityPolicy).where(IdentitySecurityPolicy.policy_key == "default_policy")
    )
    if row is None:
        row = IdentitySecurityPolicy(policy_key="default_policy")
        session.add(row)
        session.flush()
    return row


def _policy_to_public(row: IdentitySecurityPolicy) -> IdentitySecurityPolicyPublic:
    roles: list[UserRole] = [
        r.strip()  # type: ignore[misc]
        for r in (row.require_mfa_for_roles_csv or "").split(",")
        if r.strip() in VALID_USER_ROLES
    ]
    return IdentitySecurityPolicyPublic(
        self_registration_mode=row.self_registration_mode,  # type: ignore[arg-type]
        default_registration_role=row.default_registration_role,  # type: ignore[arg-type]
        recovery_mode=row.recovery_mode,  # type: ignore[arg-type]
        recovery_token_ttl_minutes=int(row.recovery_token_ttl_minutes),
        session_max_ttl_hours=int(row.session_max_ttl_hours),
        max_concurrent_sessions_per_user=int(row.max_concurrent_sessions_per_user),
        require_mfa_for_roles=roles,
        lock_on_ip_change=bool(row.lock_on_ip_change),
        abac_enforced=bool(row.abac_enforced),
        updated_at=row.updated_at,
    )


def get_public_auth_options(
    session: Session, *, settings: Settings
) -> PublicAuthOptionsResponse:
    policy = get_or_create_security_policy(session)
    return PublicAuthOptionsResponse(
        self_registration_mode=policy.self_registration_mode,  # type: ignore[arg-type]
        default_registration_role=policy.default_registration_role,  # type: ignore[arg-type]
        recovery_mode=policy.recovery_mode,  # type: ignore[arg-type]
        oidc_providers=list_public_oidc_providers(session, settings=settings),
    )


def get_or_create_user_profile(session: Session, user: AuthUser) -> IdentityUserProfile:
    row = session.scalar(
        select(IdentityUserProfile).where(IdentityUserProfile.user_id == user.id)
    )
    if row is None:
        now = _utc_now()
        row = IdentityUserProfile(user_id=user.id, created_at=now, updated_at=now)
        session.add(row)
        session.flush()
    return row


def _to_profile_public(
    user: AuthUser,
    prof: IdentityUserProfile,
    *,
    avatar_url: str | None = None,
) -> IdentityUserProfilePublic:
    return IdentityUserProfilePublic(
        user_id=user.id,
        username=user.username,
        display_name=user.display_name,
        avatar_url=avatar_url,
        role=user.role,  # type: ignore[arg-type]
        location_access_mode=user.location_access_mode,  # type: ignore[arg-type]
        email=prof.email,
        phone_masked=prof.phone_masked,
        department=prof.department,
        job_title=prof.job_title,
        preferred_locale=prof.preferred_locale,
        preferred_timezone=prof.preferred_timezone,
        self_updated_at=prof.self_updated_at,
    )


def update_self_profile(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: UpdateSelfProfileRequest,
) -> IdentityUserProfilePublic:
    """Allow an authenticated user to update only non-privileged self-profile attributes."""
    from app.modules.identity.avatars import load_user_avatar_url

    user = session.scalar(select(AuthUser).where(AuthUser.id == current_user.id))
    if user is None or not user.is_active:
        raise UserNotFoundError()

    now = _utc_now()
    prof = get_or_create_user_profile(session, user)
    provided = payload.model_fields_set

    if "display_name" in provided:
        if payload.display_name is None:
            raise IdentityValidationError("Tên hiển thị không được để trống.")
        user.display_name = payload.display_name
        user.updated_at = now

    if "email" in provided:
        if payload.email is not None:
            dup_email = session.scalar(
                select(IdentityUserProfile.user_id).where(
                    func.lower(IdentityUserProfile.email) == payload.email.lower(),
                    IdentityUserProfile.user_id != user.id,
                )
            )
            if dup_email is not None:
                raise IdentityConflictError(
                    "Địa chỉ thư điện tử này đã được sử dụng cho tài khoản khác.",
                    error_code="IDENTITY_EMAIL_TAKEN",
                )
        prof.email = payload.email

    if "phone_masked" in provided:
        prof.phone_masked = payload.phone_masked
    if "department" in provided:
        prof.department = payload.department
    if "job_title" in provided:
        prof.job_title = payload.job_title
    if "preferred_locale" in provided and payload.preferred_locale is not None:
        prof.preferred_locale = payload.preferred_locale
    if "preferred_timezone" in provided and payload.preferred_timezone is not None:
        prof.preferred_timezone = payload.preferred_timezone

    prof.self_updated_at = now
    prof.updated_at = now

    auth_ns = settings.sales_default_namespace.strip() or "default_retail"
    record_central_audit_event_safe(
        session,
        source_namespace=auth_ns,
        event_domain="AUTH",
        event_action="SELF_PROFILE_UPDATED",
        severity="INFO",
        actor_user_id=user.id,
        actor_username=user.username,
        actor_role=user.role,
        target_type="AUTH_USER",
        target_id=user.username,
        outcome="SUCCEEDED",
        summary_vi=f"Người dùng {user.username} cập nhật thông tin hồ sơ cá nhân.",
        now=now,
    )
    session.commit()
    session.refresh(user)
    session.refresh(prof)
    return _to_profile_public(
        user,
        prof,
        avatar_url=load_user_avatar_url(session, user.id),
    )


def _issue_session_with_policy_tx(
    session: Session,
    *,
    user: AuthUser,
    auth_method: str,
    mfa_verified: bool,
    client_ip: str | None,
    user_agent: str | None,
    now: datetime,
    source_namespace: str | None = None,
) -> tuple[AuthUserPublic, str, datetime]:
    policy = get_or_create_security_policy(session)
    ttl_hours = max(1, min(72, int(policy.session_max_ttl_hours)))
    max_sessions = max(1, min(50, int(policy.max_concurrent_sessions_per_user)))

    expires_at = now + timedelta(hours=ttl_hours)
    raw_token, token_hash = generate_session_token()
    session_row = AuthSession(
        public_id=f"ses_{secrets.token_hex(10)}",
        user_id=user.id,
        token_hash=token_hash,
        client_ip=sanitize_client_ip(client_ip),
        created_at=now,
        expires_at=expires_at,
        revoked_at=None,
    )
    session.add(session_row)
    session.flush()

    dev_label, ua_sum = summarize_user_agent(user_agent)
    session.add(
        IdentitySessionMetadata(
            session_id=session_row.id,
            device_label=dev_label,
            user_agent_summary=ua_sum,
            auth_method=auth_method,
            mfa_verified=mfa_verified,
            mfa_verified_at=now if mfa_verified else None,
            last_seen_at=now,
        )
    )

    active_ids = list(
        session.scalars(
            select(AuthSession.id)
            .where(
                AuthSession.user_id == user.id,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > now,
            )
            .order_by(AuthSession.created_at.desc(), AuthSession.id.desc())
        )
    )
    if len(active_ids) > max_sessions:
        overflow_ids = active_ids[max_sessions:]
        session.execute(
            update(AuthSession)
            .where(AuthSession.id.in_(overflow_ids))
            .values(revoked_at=now)
        )

    from app.modules.auth.service import build_auth_user_public

    session.commit()
    return (
        build_auth_user_public(session, user, source_namespace=source_namespace),
        raw_token,
        expires_at,
    )


def issue_session_or_mfa_challenge_for_user(
    session: Session,
    *,
    settings: Settings,
    user: AuthUser,
    auth_method: str,
    client_ip: str | None = None,
    user_agent: str | None = None,
    now: datetime | None = None,
) -> LoginResponse | MfaLoginChallengeResponse:
    """Issue a policy-bounded session OR a single-use MFA login challenge without creating an AuthSession first."""
    current_time = _as_utc(now or _utc_now())
    mfa_row = session.scalar(
        select(IdentityMfaCredential).where(IdentityMfaCredential.user_id == user.id)
    )
    if mfa_row is not None and mfa_row.is_enabled and mfa_row.totp_secret_encrypted:
        raw_chl = f"mfa_chl_{secrets.token_urlsafe(24)}"
        exp = current_time + _MFA_CHALLENGE_TTL
        session.add(
            IdentityAuthChallenge(
                public_id=_gen_id("chl"),
                challenge_type="MFA_LOGIN",
                token_hash=hash_opaque_token(raw_chl),
                user_id=user.id,
                provider_key=auth_method[:32],
                client_ip=sanitize_client_ip(client_ip),
                attempt_count=0,
                expires_at=exp,
                consumed_at=None,
                created_at=current_time,
            )
        )
        session.commit()
        return MfaLoginChallengeResponse(
            mfa_required=True,
            challenge_token=raw_chl,
            challenge_expires_at=exp,
            factors=["TOTP", "RECOVERY_CODE"],
            username=user.username,
        )

    sec_policy = get_or_create_security_policy(session)
    required_mfa_roles = {
        r.strip() for r in (sec_policy.require_mfa_for_roles_csv or "").split(",") if r.strip()
    }
    if user.role in required_mfa_roles:
        raise IdentityForbiddenError(
            "Chính sách bảo mật tổ chức yêu cầu vai trò của bạn phải kích hoạt xác thực hai bước trước khi đăng nhập.",
            error_code="MFA_ENROLLMENT_REQUIRED_BY_POLICY",
        )

    from app.modules.sales.profiles import resolve_sales_source_profile

    active_ns = resolve_sales_source_profile(settings, None).source_namespace
    user_pub, raw_token, expires_at = _issue_session_with_policy_tx(
        session,
        user=user,
        auth_method=auth_method,
        mfa_verified=False,
        client_ip=client_ip,
        user_agent=user_agent,
        now=current_time,
        source_namespace=active_ns,
    )
    return LoginResponse(
        access_token=raw_token,
        token_type="bearer",
        expires_at=expires_at,
        user=user_pub,
    )


def verify_login_with_identity_policies(
    session: Session,
    *,
    settings: Settings,
    username: str,
    password: str,
    client_ip: str | None = None,
    user_agent: str | None = None,
    now: datetime | None = None,
) -> LoginResponse | MfaLoginChallengeResponse:
    """Verify primary credentials safely (anti-enumeration timing) and return session or MFA challenge."""
    normalized_username = normalize_username(username)
    user = session.scalar(select(AuthUser).where(AuthUser.username == normalized_username))
    if user is None:
        verify_dummy_password(password)
        raise InvalidCredentialsError()
    if not verify_password(password, user.password_hash) or not user.is_active:
        raise InvalidCredentialsError()
    return issue_session_or_mfa_challenge_for_user(
        session,
        settings=settings,
        user=user,
        auth_method="PASSWORD",
        client_ip=client_ip,
        user_agent=user_agent,
        now=now,
    )


def verify_mfa_login_challenge(
    session: Session,
    *,
    settings: Settings,
    challenge_token: str,
    code: str,
    client_ip: str | None = None,
    user_agent: str | None = None,
    now: datetime | None = None,
) -> LoginResponse:
    """Verify step-2 TOTP or one-time backup code, mark challenge consumed, and issue authenticated session."""
    current_time = _as_utc(now or _utc_now())
    challenge = session.scalar(
        select(IdentityAuthChallenge)
        .where(
            IdentityAuthChallenge.token_hash == hash_opaque_token(challenge_token.strip()),
            IdentityAuthChallenge.challenge_type == "MFA_LOGIN",
        )
        .with_for_update()
    )
    if challenge is None or challenge.consumed_at is not None or challenge.user_id is None:
        raise MfaVerificationError("Phiên xác thực hai bước không hợp lệ hoặc đã sử dụng.")
    if _as_utc(challenge.expires_at) <= current_time:
        raise MfaVerificationError("Phiên xác thực hai bước đã hết hạn. Vui lòng đăng nhập lại.")
    if challenge.attempt_count >= _MAX_MFA_CHALLENGE_ATTEMPTS:
        raise MfaVerificationError("Bạn đã thử sai mã xác thực quá nhiều lần. Vui lòng đăng nhập lại.")

    challenge.attempt_count += 1
    user = session.scalar(select(AuthUser).where(AuthUser.id == challenge.user_id))
    cred = session.scalar(
        select(IdentityMfaCredential)
        .where(IdentityMfaCredential.user_id == challenge.user_id)
        .with_for_update()
    )
    if user is None or not user.is_active or cred is None or not cred.is_enabled or not cred.totp_secret_encrypted:
        session.commit()
        raise MfaVerificationError("Tài khoản chưa kích hoạt xác thực hai bước hợp lệ.")

    cleaned = code.strip()
    verified = False
    if cleaned.replace(" ", "").isdigit() and len(cleaned.replace(" ", "")) == 6:
        secret_b32 = decrypt_source_secret(cred.totp_secret_encrypted, settings=settings)
        try:
            step = verify_totp_code_with_step(
                secret_b32,
                cleaned,
                now_ts=int(current_time.timestamp()),
                last_verified_step=cred.last_verified_step,
            )
            cred.last_verified_step = step
            cred.updated_at = current_time
            verified = True
        except MfaVerificationError as exc:
            session.commit()
            raise exc
    else:
        ok, updated_json = verify_and_consume_recovery_code(
            cred.recovery_codes_hashes_json, cleaned, now=current_time
        )
        if ok:
            cred.recovery_codes_hashes_json = updated_json
            cred.updated_at = current_time
            verified = True

    if not verified:
        session.commit()
        raise MfaVerificationError("Mã xác thực hoặc mã dự phòng không đúng hoặc đã sử dụng.")

    challenge.consumed_at = current_time
    auth_ns = settings.sales_default_namespace.strip() or "default_retail"
    record_central_audit_event_safe(
        session,
        source_namespace=auth_ns,
        event_domain="AUTH",
        event_action="MFA_LOGIN_VERIFIED",
        severity="INFO",
        actor_user_id=user.id,
        actor_username=user.username,
        actor_role=user.role,
        target_type="AUTH_USER",
        target_id=user.username,
        outcome="SUCCEEDED",
        client_ip=sanitize_client_ip(client_ip),
        summary_vi=f"Hoàn tất xác thực hai bước cho {user.username}.",
        now=current_time,
    )
    user_pub, raw_token, expires_at = _issue_session_with_policy_tx(
        session,
        user=user,
        auth_method=f"{(challenge.provider_key or 'PASSWORD')}+MFA",
        mfa_verified=True,
        client_ip=client_ip,
        user_agent=user_agent,
        now=current_time,
    )
    return LoginResponse(
        access_token=raw_token,
        token_type="bearer",
        expires_at=expires_at,
        user=user_pub,
    )


def get_mfa_status(
    session: Session, *, user: AuthUserPublic
) -> MfaStatusPublic:
    policy = get_or_create_security_policy(session)
    req_roles = {r.strip() for r in (policy.require_mfa_for_roles_csv or "").split(",") if r.strip()}
    cred = session.scalar(
        select(IdentityMfaCredential).where(IdentityMfaCredential.user_id == user.id)
    )
    if cred is None:
        return MfaStatusPublic(
            is_enabled=False,
            has_pending_enrollment=False,
            factor_label="Ứng dụng xác thực",
            remaining_recovery_codes=0,
            required_by_org_policy=user.role in req_roles,
            enrolled_at=None,
        )
    try:
        codes = list(json.loads(cred.recovery_codes_hashes_json or "[]"))
    except Exception:  # noqa: BLE001
        codes = []
    remaining = sum(1 for item in codes if isinstance(item, dict) and item.get("used_at") is None)
    return MfaStatusPublic(
        is_enabled=bool(cred.is_enabled),
        has_pending_enrollment=bool(cred.pending_secret_encrypted),
        factor_label=cred.factor_label,
        remaining_recovery_codes=remaining,
        required_by_org_policy=user.role in req_roles,
        enrolled_at=cred.enrolled_at,
    )


def start_mfa_enrollment(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> MfaEnrollStartResponse:
    """Create a pending encrypted TOTP secret for 2-step confirmation (never locks user before verify)."""
    now = _utc_now()
    secret_b32 = generate_totp_secret_base32()
    cred = session.scalar(
        select(IdentityMfaCredential).where(IdentityMfaCredential.user_id == current_user.id)
    )
    if cred is None:
        cred = IdentityMfaCredential(
            user_id=current_user.id,
            is_enabled=False,
            factor_label="Ứng dụng xác thực",
            updated_at=now,
        )
        session.add(cred)
    cred.pending_secret_encrypted = encrypt_source_secret(secret_b32, settings=settings)
    cred.updated_at = now
    session.commit()
    return MfaEnrollStartResponse(
        factor_label=cred.factor_label,
        manual_secret_base32=secret_b32,
        otpauth_uri=build_otpauth_uri(username=current_user.username, secret_b32=secret_b32),
    )


def confirm_mfa_enrollment(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    code: str,
    factor_label: str | None = None,
    raw_token: str | None = None,
    now: datetime | None = None,
) -> MfaEnrollConfirmResponse:
    """Verify the first TOTP code, promote pending secret to active MFA, mark current session MFA-verified, and return 8 backup codes ONCE."""
    current_time = _as_utc(now or _utc_now())
    cred = session.scalar(
        select(IdentityMfaCredential)
        .where(IdentityMfaCredential.user_id == current_user.id)
        .with_for_update()
    )
    if cred is None or not cred.pending_secret_encrypted:
        raise IdentityConflictError(
            "Chưa khởi tạo quy trình thiết lập xác thực hai bước.",
            error_code="MFA_ENROLLMENT_NOT_STARTED",
        )

    pending_secret = decrypt_source_secret(cred.pending_secret_encrypted, settings=settings)
    step = verify_totp_code_with_step(
        pending_secret,
        code,
        now_ts=int(current_time.timestamp()),
    )

    plain_codes, hashed_entries = generate_recovery_codes(8)
    cred.totp_secret_encrypted = cred.pending_secret_encrypted
    cred.pending_secret_encrypted = None
    cred.recovery_codes_hashes_json = json.dumps(hashed_entries, ensure_ascii=False)
    cred.is_enabled = True
    cred.last_verified_step = step
    if factor_label:
        cred.factor_label = factor_label
    cred.enrolled_at = current_time
    cred.updated_at = current_time

    if raw_token:
        ses_row = session.scalar(
            select(AuthSession).where(
                AuthSession.token_hash == hash_session_token(raw_token),
                AuthSession.user_id == current_user.id,
            )
        )
        if ses_row is not None:
            meta = session.scalar(
                select(IdentitySessionMetadata).where(IdentitySessionMetadata.session_id == ses_row.id)
            )
            if meta is None:
                session.add(
                    IdentitySessionMetadata(
                        session_id=ses_row.id,
                        mfa_verified=True,
                        mfa_verified_at=current_time,
                        last_seen_at=current_time,
                    )
                )
            else:
                meta.mfa_verified = True
                meta.mfa_verified_at = current_time

    auth_ns = settings.sales_default_namespace.strip() or "default_retail"
    record_central_audit_event_safe(
        session,
        source_namespace=auth_ns,
        event_domain="AUTH",
        event_action="MFA_ENROLLED",
        severity="WARNING",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="AUTH_USER",
        target_id=current_user.username,
        outcome="SUCCEEDED",
        summary_vi=f"Kích hoạt xác thực hai bước cho tài khoản {current_user.username}.",
        now=current_time,
    )
    session.commit()
    return MfaEnrollConfirmResponse(
        mfa_enabled=True,
        recovery_codes_once=plain_codes,
        notice_vi="Đã bật xác thực hai bước. Vui lòng lưu lại 8 mã dự phòng dùng một lần ngay bây giờ.",
    )


def disable_mfa(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    current_password: str,
    code: str,
    now: datetime | None = None,
) -> MfaDisableResponse:
    """Disable MFA only after verifying password + active TOTP/recovery code and checking last-admin policy."""
    current_time = _as_utc(now or _utc_now())
    user = session.scalar(select(AuthUser).where(AuthUser.id == current_user.id))
    if user is None or not user.is_active:
        raise UserNotFoundError()
    if not verify_password(current_password, user.password_hash):
        raise InvalidCredentialsError(message="Mật khẩu hiện tại không đúng.")

    policy = get_or_create_security_policy(session)
    req_roles = {r.strip() for r in (policy.require_mfa_for_roles_csv or "").split(",") if r.strip()}
    if current_user.role in req_roles:
        raise IdentityConflictError(
            "Chính sách tổ chức đang bắt buộc xác thực hai bước đối với vai trò của bạn.",
            error_code="MFA_REQUIRED_BY_POLICY",
        )

    cred = session.scalar(
        select(IdentityMfaCredential)
        .where(IdentityMfaCredential.user_id == current_user.id)
        .with_for_update()
    )
    if cred is None or not cred.is_enabled or not cred.totp_secret_encrypted:
        raise IdentityConflictError("Tài khoản chưa kích hoạt xác thực hai bước.")

    secret_b32 = decrypt_source_secret(cred.totp_secret_encrypted, settings=settings)
    cleaned = code.strip()
    ok = False
    if cleaned.replace(" ", "").isdigit() and len(cleaned.replace(" ", "")) == 6:
        step = verify_totp_code_with_step(
            secret_b32,
            cleaned,
            now_ts=int(current_time.timestamp()),
            last_verified_step=cred.last_verified_step,
        )
        cred.last_verified_step = step
        ok = True
    else:
        ok, _ = verify_and_consume_recovery_code(
            cred.recovery_codes_hashes_json, cleaned, now=current_time
        )

    if not ok:
        raise MfaVerificationError("Mã xác thực hai bước không hợp lệ.")

    cred.is_enabled = False
    cred.totp_secret_encrypted = None
    cred.pending_secret_encrypted = None
    cred.recovery_codes_hashes_json = "[]"
    cred.enrolled_at = None
    cred.updated_at = current_time

    auth_ns = settings.sales_default_namespace.strip() or "default_retail"
    record_central_audit_event_safe(
        session,
        source_namespace=auth_ns,
        event_domain="AUTH",
        event_action="MFA_DISABLED",
        severity="WARNING",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="AUTH_USER",
        target_id=current_user.username,
        outcome="SUCCEEDED",
        summary_vi=f"Đã tắt xác thực hai bước trên tài khoản {current_user.username}.",
        now=current_time,
    )
    session.commit()
    return MfaDisableResponse(
        mfa_enabled=False,
        message_vi="Đã tắt xác thực hai bước cho tài khoản cá nhân.",
    )


def submit_self_registration(
    session: Session,
    *,
    settings: Settings,
    payload: SelfRegisterRequest,
) -> SelfRegisterResponse:
    """Handle self-registration gated strictly by org policy; always queues approval with non-privileged role."""
    policy = get_or_create_security_policy(session)
    if policy.self_registration_mode == "DISABLED_ADMIN_ONLY":
        raise IdentityForbiddenError(
            "Tổ chức hiện chỉ cho phép quản trị viên cấp tài khoản thành viên mới.",
            error_code="REGISTRATION_DISABLED",
        )

    now = _utc_now()
    existing_user = session.scalar(
        select(AuthUser.id).where(AuthUser.username == payload.username)
    )
    existing_pending = session.scalar(
        select(IdentityRegistrationRequest.id).where(
            IdentityRegistrationRequest.username == payload.username,
            IdentityRegistrationRequest.status == "PENDING",
        )
    )
    if existing_user is None and existing_pending is None:
        session.add(
            IdentityRegistrationRequest(
                public_id=_gen_id("reg"),
                username=payload.username,
                display_name=payload.display_name,
                email=payload.email,
                requested_role=policy.default_registration_role,
                requested_reason=payload.requested_reason,
                password_hash=hash_password(payload.password),
                status="PENDING",
                created_at=now,
            )
        )
        auth_ns = settings.sales_default_namespace.strip() or "default_retail"
        record_central_audit_event_safe(
            session,
            source_namespace=auth_ns,
            event_domain="AUTH",
            event_action="REGISTRATION_REQUESTED",
            severity="INFO",
            actor_username=payload.username,
            actor_role="anonymous",
            target_type="REGISTRATION_REQUEST",
            target_id=payload.username,
            outcome="SUCCEEDED",
            summary_vi=f"Ghi nhận yêu cầu tự đăng ký cho tên đăng nhập {payload.username}.",
            now=now,
        )
        session.commit()
    else:
        # Constant-time Argon2id hash even on duplicate username to prevent user enumeration.
        verify_dummy_password(payload.password)

    return SelfRegisterResponse(
        accepted=True,
        message_vi="Yêu cầu đăng ký đã được tiếp nhận. Quản trị viên sẽ xem xét và phê duyệt theo chính sách tổ chức.",
    )


def decide_registration_request(
    session: Session,
    *,
    settings: Settings,
    admin_user: AuthUserPublic,
    request_id: str,
    payload: DecideRegistrationRequest,
) -> RegistrationRequestItem:
    """Admin approves (provisioning safe non-admin AuthUser) or rejects a pending registration."""
    now = _utc_now()
    req = session.scalar(
        select(IdentityRegistrationRequest)
        .where(IdentityRegistrationRequest.public_id == request_id)
        .with_for_update()
    )
    if req is None:
        raise IdentityNotFoundError("Không tìm thấy yêu cầu tự đăng ký.")
    if req.status != "PENDING":
        raise IdentityConflictError("Yêu cầu đăng ký này đã được xử lý trước đó.")

    req.reviewed_by_user_id = admin_user.id
    req.reviewed_at = now
    req.review_note = payload.review_note

    if payload.decision == "APPROVE":
        dup = session.scalar(select(AuthUser.id).where(AuthUser.username == req.username))
        if dup is not None:
            raise IdentityConflictError("Tên đăng nhập đã tồn tại trong danh sách thành viên.")
        role_to_assign: UserRole = payload.assigned_role or req.requested_role  # type: ignore[assignment]
        if role_to_assign not in ("viewer", "analyst"):
            role_to_assign = "viewer"
        new_user = AuthUser(
            username=req.username,
            display_name=req.display_name,
            password_hash=req.password_hash,
            is_active=True,
            is_admin=False,
            role=role_to_assign,
            location_access_mode="SCOPED",
            must_change_password=False,
            created_at=now,
            updated_at=now,
        )
        session.add(new_user)
        session.flush()
        if req.email:
            session.add(
                IdentityUserProfile(
                    user_id=new_user.id,
                    email=req.email,
                    created_at=now,
                    updated_at=now,
                )
            )
        req.created_user_id = new_user.id
        req.status = "APPROVED"
    else:
        req.status = "REJECTED"

    auth_ns = settings.sales_default_namespace.strip() or "default_retail"
    record_central_audit_event_safe(
        session,
        source_namespace=auth_ns,
        event_domain="ACCESS_CONTROL",
        event_action=f"REGISTRATION_{req.status}",
        severity="WARNING",
        actor_user_id=admin_user.id,
        actor_username=admin_user.username,
        actor_role=admin_user.role,
        target_type="REGISTRATION_REQUEST",
        target_id=req.username,
        outcome="SUCCEEDED",
        summary_vi=f"Quản trị viên đã {req.status} yêu cầu tự đăng ký {req.username}.",
        now=now,
    )
    session.commit()
    return _reg_to_item(req)


def _reg_to_item(req: IdentityRegistrationRequest) -> RegistrationRequestItem:
    return RegistrationRequestItem(
        request_id=req.public_id,
        username=req.username,
        display_name=req.display_name,
        email=req.email,
        requested_role=req.requested_role,  # type: ignore[arg-type]
        requested_reason=req.requested_reason,
        status=req.status,
        review_note=req.review_note,
        created_at=req.created_at,
        reviewed_at=req.reviewed_at,
    )


def request_account_recovery(
    session: Session,
    *,
    settings: Settings,
    identifier: str,
    client_ip: str | None = None,
) -> RecoveryInitiateResponse:
    """Anti-enumeration recovery request recording pending/SMTP token hash without revealing user existence."""
    now = _utc_now()
    cleaned = identifier.strip().lower()
    user = session.scalar(
        select(AuthUser).where(AuthUser.username == cleaned, AuthUser.is_active.is_(True))
    )
    if user is None and "@" in cleaned:
        prof = session.scalar(
            select(IdentityUserProfile).where(func.lower(IdentityUserProfile.email) == cleaned)
        )
        if prof is not None:
            user = session.scalar(
                select(AuthUser).where(AuthUser.id == prof.user_id, AuthUser.is_active.is_(True))
            )

    if user is None:
        verify_dummy_password(cleaned)
    else:
        policy = get_or_create_security_policy(session)
        ttl_min = max(5, min(60, int(policy.recovery_token_ttl_minutes)))
        raw_placeholder = f"req_{secrets.token_urlsafe(24)}"
        session.add(
            IdentityRecoveryToken(
                public_id=_gen_id("rec"),
                user_id=user.id,
                token_hash=hash_opaque_token(raw_placeholder),
                delivery_channel="SELF_REQUEST_PENDING",
                request_ip=sanitize_client_ip(client_ip),
                attempt_count=0,
                expires_at=now + timedelta(minutes=ttl_min),
                created_at=now,
            )
        )
        auth_ns = settings.sales_default_namespace.strip() or "default_retail"
        record_central_audit_event_safe(
            session,
            source_namespace=auth_ns,
            event_domain="AUTH",
            event_action="RECOVERY_REQUESTED",
            severity="WARNING",
            actor_user_id=user.id,
            actor_username=user.username,
            actor_role=user.role,
            target_type="AUTH_USER",
            target_id=user.username,
            outcome="SUCCEEDED",
            client_ip=sanitize_client_ip(client_ip),
            summary_vi=f"Ghi nhận yêu cầu khôi phục mật khẩu cho tài khoản {user.username}.",
            now=now,
        )
        session.commit()

    return RecoveryInitiateResponse(
        accepted=True,
        message_vi=(
            "Nếu tài khoản hợp lệ, yêu cầu khôi phục đã được ghi nhận. "
            "Vui lòng nhận mã khôi phục dùng một lần từ quản trị viên hoặc kênh bảo mật nội bộ."
        ),
    )


def admin_issue_recovery_handoff(
    session: Session,
    *,
    settings: Settings,
    admin_user: AuthUserPublic,
    target_user_id: int,
) -> AdminRecoveryHandoffResponse:
    """Admin issues a single-use controlled recovery code displayed once (stored as SHA-256 hash only)."""
    now = _utc_now()
    user = session.scalar(select(AuthUser).where(AuthUser.id == target_user_id))
    if user is None or not user.is_active:
        raise UserNotFoundError("Không tìm thấy tài khoản hoạt động để cấp mã khôi phục.")

    policy = get_or_create_security_policy(session)
    ttl_min = max(5, min(60, int(policy.recovery_token_ttl_minutes)))
    expires_at = now + timedelta(minutes=ttl_min)

    # Revoke any previously unused recovery tokens for this target user.
    session.execute(
        update(IdentityRecoveryToken)
        .where(
            IdentityRecoveryToken.user_id == user.id,
            IdentityRecoveryToken.consumed_at.is_(None),
            IdentityRecoveryToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )

    one_time_code = f"kp-{secrets.token_hex(3)}-{secrets.token_hex(3)}"
    tok_row = IdentityRecoveryToken(
        public_id=_gen_id("rec"),
        user_id=user.id,
        token_hash=hash_opaque_token(one_time_code),
        delivery_channel="ADMIN_HANDOFF",
        issued_by_user_id=admin_user.id,
        attempt_count=0,
        expires_at=expires_at,
        created_at=now,
    )
    session.add(tok_row)

    auth_ns = settings.sales_default_namespace.strip() or "default_retail"
    record_central_audit_event_safe(
        session,
        source_namespace=auth_ns,
        event_domain="AUTH",
        event_action="RECOVERY_HANDOFF_ISSUED",
        severity="WARNING",
        actor_user_id=admin_user.id,
        actor_username=admin_user.username,
        actor_role=admin_user.role,
        target_type="AUTH_USER",
        target_id=user.username,
        outcome="SUCCEEDED",
        summary_vi=f"Quản trị viên cấp mã khôi phục dùng một lần cho {user.username}.",
        details={"recovery_token_id": tok_row.public_id, "ttl_minutes": ttl_min},
        now=now,
    )
    session.commit()
    return AdminRecoveryHandoffResponse(
        recovery_token_id=tok_row.public_id,
        username=user.username,
        one_time_recovery_code=one_time_code,
        expires_at=expires_at,
        delivery_channel="ADMIN_HANDOFF",
    )


def confirm_account_recovery(
    session: Session,
    *,
    settings: Settings,
    username: str,
    recovery_token: str,
    new_password: str,
    client_ip: str | None = None,
    now: datetime | None = None,
) -> RecoveryConfirmResponse:
    """Validate single-use hashed recovery code atomically under lock, rotate password, and revoke all active sessions."""
    current_time = _as_utc(now or _utc_now())
    normalized_user = normalize_username(username)
    user = session.scalar(
        select(AuthUser).where(AuthUser.username == normalized_user).with_for_update()
    )
    if user is None or not user.is_active:
        verify_dummy_password(new_password)
        raise InvalidCredentialsError(message="Tên đăng nhập hoặc mã khôi phục không hợp lệ.")

    tok_hash = hash_opaque_token(recovery_token.strip())
    token_row = session.scalar(
        select(IdentityRecoveryToken)
        .where(
            IdentityRecoveryToken.user_id == user.id,
            IdentityRecoveryToken.token_hash == tok_hash,
            IdentityRecoveryToken.delivery_channel.in_(("ADMIN_HANDOFF", "SMTP_EMAIL")),
        )
        .with_for_update()
    )
    if token_row is None:
        # Increment attempt counter on active unused tokens to throttle brute-force retries.
        active_tokens = list(
            session.scalars(
                select(IdentityRecoveryToken).where(
                    IdentityRecoveryToken.user_id == user.id,
                    IdentityRecoveryToken.consumed_at.is_(None),
                    IdentityRecoveryToken.revoked_at.is_(None),
                )
            )
        )
        for cand in active_tokens:
            cand.attempt_count += 1
            if cand.attempt_count >= _MAX_RECOVERY_ATTEMPTS:
                cand.revoked_at = current_time
        session.commit()
        raise InvalidCredentialsError(message="Tên đăng nhập hoặc mã khôi phục không hợp lệ.")

    if token_row.consumed_at is not None or token_row.revoked_at is not None:
        raise IdentityConflictError(
            "Mã khôi phục này đã được sử dụng hoặc đã bị thu hồi.",
            error_code="RECOVERY_TOKEN_REUSED",
        )
    if _as_utc(token_row.expires_at) <= current_time:
        token_row.revoked_at = current_time
        session.commit()
        raise InvalidCredentialsError(message="Mã khôi phục đã hết hạn. Vui lòng yêu cầu mã mới.")

    token_row.consumed_at = current_time
    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    user.updated_at = current_time

    rev_res = session.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=current_time)
    )
    revoked_count = int(rev_res.rowcount or 0)

    auth_ns = settings.sales_default_namespace.strip() or "default_retail"
    record_central_audit_event_safe(
        session,
        source_namespace=auth_ns,
        event_domain="AUTH",
        event_action="RECOVERY_COMPLETED",
        severity="WARNING",
        actor_user_id=user.id,
        actor_username=user.username,
        actor_role=user.role,
        target_type="AUTH_USER",
        target_id=user.username,
        outcome="SUCCEEDED",
        client_ip=sanitize_client_ip(client_ip),
        summary_vi=f"Đặt lại mật khẩu thành công qua mã khôi phục cho {user.username}; thu hồi {revoked_count} phiên.",
        details={"revoked_sessions": revoked_count},
        now=current_time,
    )
    session.commit()
    return RecoveryConfirmResponse(
        success=True,
        revoked_sessions_count=revoked_count,
        message_vi="Đã cập nhật mật khẩu mới và thu hồi toàn bộ phiên đăng nhập trước đó.",
    )


def list_enriched_user_sessions(
    session: Session,
    *,
    user_id: int,
    current_token_hash: str,
) -> list[IdentitySessionDeviceItem]:
    now = _utc_now()
    rows = session.execute(
        select(AuthSession, IdentitySessionMetadata)
        .outerjoin(
            IdentitySessionMetadata,
            IdentitySessionMetadata.session_id == AuthSession.id,
        )
        .where(
            AuthSession.user_id == user_id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > now,
        )
        .order_by(AuthSession.created_at.desc(), AuthSession.id.desc())
    ).all()

    items: list[IdentitySessionDeviceItem] = []
    for ses, meta in rows:
        items.append(
            IdentitySessionDeviceItem(
                session_id=ses.public_id,
                device_label=meta.device_label if meta else "Trình duyệt Web",
                user_agent_summary=meta.user_agent_summary if meta else None,
                auth_method=meta.auth_method if meta else "PASSWORD",
                mfa_verified=bool(meta.mfa_verified) if meta else False,
                client_ip=ses.client_ip,
                created_at=ses.created_at,
                last_seen_at=meta.last_seen_at if meta else ses.created_at,
                expires_at=ses.expires_at,
                is_current=(ses.token_hash == current_token_hash),
            )
        )
    return items


def _access_req_to_item(session: Session, r: IdentityAccessRequest) -> AccessRequestItem:
    req_u = session.scalar(select(AuthUser.username).where(AuthUser.id == r.requester_user_id))
    tgt_u = session.scalar(select(AuthUser.username).where(AuthUser.id == r.target_user_id))
    return AccessRequestItem(
        request_id=r.public_id,
        requester_user_id=r.requester_user_id,
        requester_username=req_u or f"user#{r.requester_user_id}",
        target_user_id=r.target_user_id,
        target_username=tgt_u or f"user#{r.target_user_id}",
        request_type=r.request_type,  # type: ignore[arg-type]
        requested_role=r.requested_role,  # type: ignore[arg-type]
        requested_location_mode=r.requested_location_mode,  # type: ignore[arg-type]
        requested_location_public_ids=list(
            json.loads(r.requested_location_public_ids_json or "[]")
        ),
        justification=r.justification,
        status=r.status,  # type: ignore[arg-type]
        expires_at=r.expires_at,
        review_note=r.review_note,
        created_at=r.created_at,
        reviewed_at=r.reviewed_at,
        revoked_at=r.revoked_at,
    )


def create_access_request(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateAccessRequestPayload,
) -> AccessRequestItem:
    """Create a controlled access/role/location request without auto-granting or admin escalation."""
    target_user_id = payload.target_user_id or current_user.id
    target_user = session.scalar(select(AuthUser).where(AuthUser.id == target_user_id))
    if target_user is None or not target_user.is_active:
        raise UserNotFoundError()
    if current_user.role != "admin" and target_user_id != current_user.id:
        raise IdentityForbiddenError(
            "Bạn chỉ có thể gửi yêu cầu cấp quyền cho chính tài khoản của mình."
        )

    now = _utc_now()
    exp_at = (
        now + timedelta(hours=payload.expires_in_hours)
        if payload.expires_in_hours is not None
        else None
    )
    req = IdentityAccessRequest(
        public_id=_gen_id("acrq"),
        requester_user_id=current_user.id,
        target_user_id=target_user.id,
        request_type=payload.request_type,
        requested_role=payload.requested_role,
        requested_location_mode=payload.requested_location_mode,
        requested_location_public_ids_json=json.dumps(payload.requested_location_public_ids),
        justification=payload.justification.strip(),
        status="PENDING",
        expires_at=exp_at,
        created_at=now,
    )
    session.add(req)

    auth_ns = settings.sales_default_namespace.strip() or "default_retail"
    record_central_audit_event_safe(
        session,
        source_namespace=auth_ns,
        event_domain="ACCESS_CONTROL",
        event_action="ACCESS_REQUEST_CREATED",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="AUTH_USER",
        target_id=target_user.username,
        outcome="SUCCEEDED",
        summary_vi=f"{current_user.username} gửi yêu cầu cấp quyền ({payload.request_type}) cho {target_user.username}.",
        now=now,
    )
    session.commit()
    return _access_req_to_item(session, req)


def decide_access_request(
    session: Session,
    *,
    settings: Settings,
    admin_user: AuthUserPublic,
    request_id: str,
    payload: DecideAccessRequestPayload,
) -> AccessRequestItem:
    """Admin approves or rejects an access request; strictly denies self-approval and admin escalation."""
    now = _utc_now()
    req = session.scalar(
        select(IdentityAccessRequest)
        .where(IdentityAccessRequest.public_id == request_id)
        .with_for_update()
    )
    if req is None:
        raise IdentityNotFoundError("Không tìm thấy yêu cầu cấp quyền.")
    if req.status != "PENDING":
        raise IdentityConflictError("Yêu cầu cấp quyền đã được xử lý trước đó.")
    if admin_user.id == req.requester_user_id or admin_user.id == req.target_user_id:
        raise IdentityForbiddenError(
            "Không được tự phê duyệt yêu cầu cấp quyền của chính mình.",
            error_code="SELF_APPROVAL_FORBIDDEN",
        )

    target_user = session.scalar(
        select(AuthUser).where(AuthUser.id == req.target_user_id).with_for_update()
    )
    if target_user is None:
        raise UserNotFoundError()

    req.reviewed_by_user_id = admin_user.id
    req.reviewed_at = now
    req.review_note = payload.review_note

    if payload.decision == "REJECT":
        req.status = "REJECTED"
    else:
        if req.requested_role == "admin":
            raise IdentityForbiddenError(
                "Không hỗ trợ nâng quyền Quản trị viên qua luồng yêu cầu tự phục vụ.",
                error_code="ESCALATION_FORBIDDEN",
            )
        req.prior_role_snapshot = target_user.role
        req.prior_location_mode_snapshot = target_user.location_access_mode
        if req.request_type == "ROLE_ELEVATION" and req.requested_role:
            if target_user.role == "admin":
                # Protect active admins from unintended accidental role change through elevation request.
                raise LastAdminProtectedError()
            target_user.role = req.requested_role
            target_user.is_admin = False
            target_user.updated_at = now
        elif req.request_type == "LOCATION_SCOPE":
            if req.requested_location_mode:
                target_user.location_access_mode = req.requested_location_mode
                target_user.updated_at = now
            loc_ids = list(json.loads(req.requested_location_public_ids_json or "[]"))
            if loc_ids:
                locs = list(
                    session.scalars(
                        select(OrgLocation).where(OrgLocation.public_id.in_(loc_ids))
                    )
                )
                for loc in locs:
                    existing_mem = session.scalar(
                        select(UserLocationMembership).where(
                            UserLocationMembership.user_id == target_user.id,
                            UserLocationMembership.location_id == loc.id,
                        )
                    )
                    if existing_mem is None:
                        session.add(
                            UserLocationMembership(
                                user_id=target_user.id,
                                location_id=loc.id,
                                source_namespace=loc.source_namespace,
                                is_active=True,
                                granted_by_user_id=admin_user.id,
                                created_at=now,
                                updated_at=now,
                            )
                        )
                    else:
                        existing_mem.is_active = True
                        existing_mem.granted_by_user_id = admin_user.id
                        existing_mem.updated_at = now
        req.status = "APPROVED"
        session.execute(
            update(AuthSession)
            .where(AuthSession.user_id == target_user.id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )

    auth_ns = settings.sales_default_namespace.strip() or "default_retail"
    record_central_audit_event_safe(
        session,
        source_namespace=auth_ns,
        event_domain="ACCESS_CONTROL",
        event_action=f"ACCESS_REQUEST_{req.status}",
        severity="WARNING",
        actor_user_id=admin_user.id,
        actor_username=admin_user.username,
        actor_role=admin_user.role,
        target_type="AUTH_USER",
        target_id=target_user.username,
        outcome="SUCCEEDED",
        summary_vi=f"Quản trị viên đã {req.status} yêu cầu cấp quyền {req.public_id} cho {target_user.username}.",
        now=now,
    )
    session.commit()
    return _access_req_to_item(session, req)


def revoke_access_request(
    session: Session,
    *,
    settings: Settings,
    admin_user: AuthUserPublic,
    request_id: str,
    payload: RevokeAccessRequestPayload,
) -> AccessRequestItem:
    """Revoke a previously approved grant, restoring prior role/scope and invalidating active sessions."""
    now = _utc_now()
    req = session.scalar(
        select(IdentityAccessRequest)
        .where(IdentityAccessRequest.public_id == request_id)
        .with_for_update()
    )
    if req is None:
        raise IdentityNotFoundError("Không tìm thấy yêu cầu cấp quyền.")
    if req.status != "APPROVED":
        raise IdentityConflictError("Chỉ có thể thu hồi quyền đối với yêu cầu đang ở trạng thái Đã phê duyệt.")

    locked_users = list(
        session.scalars(
            select(AuthUser)
            .where(or_(AuthUser.id == req.target_user_id, AuthUser.role == "admin"))
            .order_by(AuthUser.id.asc())
            .with_for_update()
        )
    )
    target_user = next((u for u in locked_users if u.id == req.target_user_id), None)
    if target_user is None:
        raise UserNotFoundError()

    if req.request_type == "ROLE_ELEVATION" and req.prior_role_snapshot:
        if target_user.role == "admin" and req.prior_role_snapshot != "admin":
            other_admins = sum(
                1 for u in locked_users if u.id != target_user.id and u.is_active and u.role == "admin"
            )
            if other_admins == 0:
                raise LastAdminProtectedError()
        target_user.role = req.prior_role_snapshot
        target_user.is_admin = req.prior_role_snapshot == "admin"
        target_user.updated_at = now
    elif req.request_type == "LOCATION_SCOPE":
        if req.prior_location_mode_snapshot:
            target_user.location_access_mode = req.prior_location_mode_snapshot
            target_user.updated_at = now
        revoked_loc_pub_ids = list(json.loads(req.requested_location_public_ids_json or "[]"))
        if revoked_loc_pub_ids:
            revoked_loc_ids = list(
                session.scalars(
                    select(OrgLocation.id).where(OrgLocation.public_id.in_(revoked_loc_pub_ids))
                )
            )
            if revoked_loc_ids:
                session.execute(
                    update(UserLocationMembership)
                    .where(
                        UserLocationMembership.user_id == target_user.id,
                        UserLocationMembership.location_id.in_(revoked_loc_ids),
                    )
                    .values(is_active=False, updated_at=now)
                )

    # Revoke active sessions immediately so downgraded privileges take effect cleanly.
    session.execute(
        update(AuthSession)
        .where(AuthSession.user_id == target_user.id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    req.status = "REVOKED"
    req.revoked_by_user_id = admin_user.id
    req.revoked_at = now
    if payload.review_note:
        req.review_note = payload.review_note

    auth_ns = settings.sales_default_namespace.strip() or "default_retail"
    record_central_audit_event_safe(
        session,
        source_namespace=auth_ns,
        event_domain="ACCESS_CONTROL",
        event_action="ACCESS_REQUEST_REVOKED",
        severity="WARNING",
        actor_user_id=admin_user.id,
        actor_username=admin_user.username,
        actor_role=admin_user.role,
        target_type="AUTH_USER",
        target_id=target_user.username,
        outcome="SUCCEEDED",
        summary_vi=f"Thu hồi quyền đã cấp theo {req.public_id} của {target_user.username}.",
        now=now,
    )
    session.commit()
    return _access_req_to_item(session, req)


def _abac_to_item(row: IdentityAbacPolicy) -> AbacPolicyItem:
    return AbacPolicyItem(
        policy_id=row.public_id,
        policy_name=row.policy_name,
        effect=row.effect,  # type: ignore[arg-type]
        target_role=row.target_role,  # type: ignore[arg-type]
        resource_domain=row.resource_domain,  # type: ignore[arg-type]
        action_scope=row.action_scope,  # type: ignore[arg-type]
        condition_location_access_mode=row.condition_location_access_mode,  # type: ignore[arg-type]
        condition_require_mfa=bool(row.condition_require_mfa),
        condition_allowed_hour_start=row.condition_allowed_hour_start,
        condition_allowed_hour_end=row.condition_allowed_hour_end,
        priority=int(row.priority),
        is_active=bool(row.is_active),
        description_vi=row.description_vi,
        updated_at=row.updated_at,
    )


def create_abac_policy(
    session: Session,
    *,
    settings: Settings,
    admin_user: AuthUserPublic,
    payload: CreateAbacPolicyRequest,
) -> AbacPolicyItem:
    now = _utc_now()
    dup = session.scalar(
        select(IdentityAbacPolicy.id).where(
            func.lower(IdentityAbacPolicy.policy_name) == payload.policy_name.strip().lower()
        )
    )
    if dup is not None:
        raise IdentityConflictError("Tên quy tắc truy cập đã tồn tại.")

    row = IdentityAbacPolicy(
        public_id=_gen_id("abac"),
        policy_name=payload.policy_name.strip(),
        effect=payload.effect,
        target_role=payload.target_role,
        resource_domain=payload.resource_domain,
        action_scope=payload.action_scope,
        condition_location_access_mode=payload.condition_location_access_mode,
        condition_require_mfa=bool(payload.condition_require_mfa),
        condition_allowed_hour_start=payload.condition_allowed_hour_start,
        condition_allowed_hour_end=payload.condition_allowed_hour_end,
        priority=int(payload.priority),
        is_active=bool(payload.is_active),
        description_vi=payload.description_vi,
        created_by_user_id=admin_user.id,
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    auth_ns = settings.sales_default_namespace.strip() or "default_retail"
    record_central_audit_event_safe(
        session,
        source_namespace=auth_ns,
        event_domain="ACCESS_CONTROL",
        event_action="ABAC_POLICY_CREATED",
        severity="WARNING",
        actor_user_id=admin_user.id,
        actor_username=admin_user.username,
        actor_role=admin_user.role,
        target_type="ABAC_POLICY",
        target_id=row.policy_name,
        outcome="SUCCEEDED",
        summary_vi=f"Tạo quy tắc ABAC {row.policy_name} ({row.effect} {row.resource_domain}/{row.action_scope}).",
        now=now,
    )
    session.commit()
    session.refresh(row)
    return _abac_to_item(row)


def update_abac_policy(
    session: Session,
    *,
    settings: Settings,
    admin_user: AuthUserPublic,
    policy_id: str,
    payload: UpdateAbacPolicyRequest,
) -> AbacPolicyItem:
    now = _utc_now()
    row = session.scalar(
        select(IdentityAbacPolicy).where(IdentityAbacPolicy.public_id == policy_id)
    )
    if row is None:
        raise IdentityNotFoundError("Không tìm thấy quy tắc kiểm soát truy cập.")

    if payload.is_active is not None:
        row.is_active = bool(payload.is_active)
    if payload.effect is not None:
        row.effect = payload.effect
    if payload.condition_require_mfa is not None:
        row.condition_require_mfa = bool(payload.condition_require_mfa)
    if payload.condition_allowed_hour_start is not None:
        row.condition_allowed_hour_start = payload.condition_allowed_hour_start
    if payload.condition_allowed_hour_end is not None:
        row.condition_allowed_hour_end = payload.condition_allowed_hour_end
    if payload.priority is not None:
        row.priority = int(payload.priority)
    if payload.description_vi is not None:
        row.description_vi = payload.description_vi
    row.updated_at = now

    auth_ns = settings.sales_default_namespace.strip() or "default_retail"
    record_central_audit_event_safe(
        session,
        source_namespace=auth_ns,
        event_domain="ACCESS_CONTROL",
        event_action="ABAC_POLICY_UPDATED",
        severity="WARNING",
        actor_user_id=admin_user.id,
        actor_username=admin_user.username,
        actor_role=admin_user.role,
        target_type="ABAC_POLICY",
        target_id=row.policy_name,
        outcome="SUCCEEDED",
        summary_vi=f"Cập nhật quy tắc ABAC {row.policy_name} (bật={row.is_active}).",
        now=now,
    )
    session.commit()
    session.refresh(row)
    return _abac_to_item(row)


def update_security_policy(
    session: Session,
    *,
    settings: Settings,
    admin_user: AuthUserPublic,
    payload: UpdateIdentitySecurityPolicyRequest,
) -> IdentitySecurityPolicyPublic:
    now = _utc_now()
    # Guard against last-admin MFA lockout: cannot enforce mandatory admin MFA when no active admin has MFA active.
    if "admin" in payload.require_mfa_for_roles:
        active_admin_with_mfa = session.scalar(
            select(func.count(AuthUser.id))
            .join(IdentityMfaCredential, IdentityMfaCredential.user_id == AuthUser.id)
            .where(
                AuthUser.role == "admin",
                AuthUser.is_active.is_(True),
                IdentityMfaCredential.is_enabled.is_(True),
            )
        )
        if int(active_admin_with_mfa or 0) == 0:
            raise IdentityConflictError(
                "Cần ít nhất một quản trị viên kích hoạt xác thực hai bước trước khi bắt buộc cho vai trò Quản trị viên.",
                error_code="LAST_ADMIN_MFA_LOCKOUT_GUARD",
            )

    row = get_or_create_security_policy(session)
    row.self_registration_mode = payload.self_registration_mode
    row.default_registration_role = payload.default_registration_role
    row.recovery_mode = payload.recovery_mode
    row.recovery_token_ttl_minutes = int(payload.recovery_token_ttl_minutes)
    row.session_max_ttl_hours = int(payload.session_max_ttl_hours)
    row.max_concurrent_sessions_per_user = int(payload.max_concurrent_sessions_per_user)
    row.require_mfa_for_roles_csv = ",".join(sorted(set(payload.require_mfa_for_roles)))
    row.lock_on_ip_change = bool(payload.lock_on_ip_change)
    row.abac_enforced = bool(payload.abac_enforced)
    row.updated_by_user_id = admin_user.id
    row.updated_at = now

    auth_ns = settings.sales_default_namespace.strip() or "default_retail"
    record_central_audit_event_safe(
        session,
        source_namespace=auth_ns,
        event_domain="ACCESS_CONTROL",
        event_action="IDENTITY_POLICY_UPDATED",
        severity="WARNING",
        actor_user_id=admin_user.id,
        actor_username=admin_user.username,
        actor_role=admin_user.role,
        target_type="IDENTITY_POLICY",
        target_id="default_policy",
        outcome="SUCCEEDED",
        summary_vi=f"Cập nhật chính sách bảo mật tài khoản (tự đăng ký={row.self_registration_mode}, max_phiên={row.max_concurrent_sessions_per_user}).",
        now=now,
    )
    session.commit()
    session.refresh(row)
    return _policy_to_public(row)


def get_me_workspace(
    session: Session,
    *,
    current_user: AuthUserPublic,
    current_token_hash: str,
) -> IdentityMeWorkspaceResponse:
    user = session.scalar(select(AuthUser).where(AuthUser.id == current_user.id))
    if user is None:
        raise UserNotFoundError()
    prof = get_or_create_user_profile(session, user)
    policy = get_or_create_security_policy(session)
    my_reqs = list(
        session.scalars(
            select(IdentityAccessRequest)
            .where(
                or_(
                    IdentityAccessRequest.requester_user_id == current_user.id,
                    IdentityAccessRequest.target_user_id == current_user.id,
                )
            )
            .order_by(IdentityAccessRequest.created_at.desc())
            .limit(40)
        )
    )
    abac_rules = list(
        session.scalars(
            select(IdentityAbacPolicy)
            .where(IdentityAbacPolicy.is_active.is_(True))
            .order_by(IdentityAbacPolicy.priority.asc(), IdentityAbacPolicy.id.asc())
        )
    )
    from app.modules.identity.avatars import load_user_avatar_url

    session.commit()
    return IdentityMeWorkspaceResponse(
        profile=_to_profile_public(
            user,
            prof,
            avatar_url=load_user_avatar_url(session, user.id),
        ),
        mfa=get_mfa_status(session, user=current_user),
        sso_links=list_user_sso_links(session, user_id=current_user.id),
        sessions=list_enriched_user_sessions(
            session, user_id=current_user.id, current_token_hash=current_token_hash
        ),
        session_policy=_policy_to_public(policy),
        my_access_requests=[_access_req_to_item(session, r) for r in my_reqs],
        abac_policies=[_abac_to_item(r) for r in abac_rules],
    )


def get_admin_workspace(
    session: Session, *, settings: Settings
) -> IdentityAdminWorkspaceResponse:
    policy = get_or_create_security_policy(session)
    reg_rows = list(
        session.scalars(
            select(IdentityRegistrationRequest)
            .order_by(IdentityRegistrationRequest.created_at.desc())
            .limit(50)
        )
    )
    acc_rows = list(
        session.scalars(
            select(IdentityAccessRequest)
            .order_by(IdentityAccessRequest.created_at.desc())
            .limit(50)
        )
    )
    abac_rows = list(
        session.scalars(
            select(IdentityAbacPolicy)
            .order_by(IdentityAbacPolicy.priority.asc(), IdentityAbacPolicy.id.asc())
        )
    )
    session.commit()
    return IdentityAdminWorkspaceResponse(
        policy=_policy_to_public(policy),
        oidc_providers=list_admin_oidc_providers(session, settings=settings),
        registration_requests=[_reg_to_item(r) for r in reg_rows],
        access_requests=[_access_req_to_item(session, r) for r in acc_rows],
        abac_policies=[_abac_to_item(r) for r in abac_rows],
    )
