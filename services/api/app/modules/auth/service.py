from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import math
import re
import secrets
from typing import Literal, Sequence

from argon2 import PasswordHasher, Type as Argon2Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import status
from sqlalchemy import delete, func, inspect as sa_inspect, or_, select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.errors import (
    AdminRequiredError,
    AppServiceError,
    AuthenticationRequiredError,
    InvalidCredentialsError,
    LastAdminProtectedError,
    SessionNotFoundError,
    UserNotFoundError,
    UsernameAlreadyExistsError,
)
from app.modules.auth.models import AuthSession, AuthUser
from app.modules.auth.schemas import (
    AssignedLocationSummary,
    AuthSessionItem,
    AuthSessionListResponse,
    AuthUserListResponse,
    AuthUserPublic,
    AuthUserSummary,
    BRANCH_SCOPED_ONLY_ROLES,
    LocationAccessMode,
    RevokeSessionsResponse,
    UserRole,
    VALID_USER_ROLES,
    get_permissions_for_role,
    normalize_display_name,
    normalize_username,
)

SESSION_TTL = timedelta(hours=8)
SESSION_TOKEN_BYTES = 32
_LOCAL_DEV_ENVS = frozenset({"development", "local"})
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_CLIENT_IP_ALLOWED_RE = re.compile(r"[^0-9a-fA-F.:]")
_PASSWORD_HASHER = PasswordHasher(type=Argon2Type.ID)
_DUMMY_PASSWORD_HASH = _PASSWORD_HASHER.hash("RetailDecisionAiDummyTimingGuard#2026")


def sanitize_client_ip(raw_ip: str | None) -> str | None:
    """Keep only safe IPv4/IPv6 characters up to 64 chars for session audit metadata."""
    if not raw_ip:
        return None
    cleaned = _CLIENT_IP_ALLOWED_RE.sub("", raw_ip.strip())[:64]
    return cleaned or None


def _generate_session_public_id() -> str:
    return f"ses_{secrets.token_hex(10)}"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def hash_password(raw_password: str) -> str:
    """Hash a password using Argon2id."""
    return _PASSWORD_HASHER.hash(raw_password)


def verify_password(raw_password: str, password_hash: str) -> bool:
    """Verify a raw password against an Argon2id hash without raising on mismatch."""
    try:
        return bool(_PASSWORD_HASHER.verify(password_hash, raw_password))
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def verify_dummy_password(raw_password: str) -> None:
    """Execute constant-path Argon2id verification to mitigate user-enumeration timing."""
    verify_password(raw_password, _DUMMY_PASSWORD_HASH)


def hash_session_token(raw_token: str) -> str:
    """Return the 64-char SHA-256 hex digest persisted for an opaque Bearer token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_session_token() -> tuple[str, str]:
    """Generate a CSPRNG opaque token (>= 32 bytes) and its SHA-256 database hash."""
    raw_token = secrets.token_urlsafe(SESSION_TOKEN_BYTES)
    return raw_token, hash_session_token(raw_token)


def is_local_dev_target(api_env: str, database_url: str) -> bool:
    """Return True only when API_ENV is local development and DATABASE_URL targets loopback."""
    if api_env.strip().lower() not in _LOCAL_DEV_ENVS:
        return False
    try:
        parsed = make_url(database_url.strip())
    except ArgumentError:
        return False
    host = (parsed.host or "").strip().lower()
    return host in _LOOPBACK_HOSTS


def validate_bootstrap_password(
    password: str,
    *,
    username: str,
    api_env: str,
    database_url: str,
) -> None:
    """Enforce strong bootstrap passwords outside explicit local loopback development."""
    if "\x00" in password or len(password) < 8 or len(password) > 128 or not password.strip():
        raise ValueError("Mật khẩu bootstrap phải có độ dài từ 8 đến 128 ký tự.")

    if is_local_dev_target(api_env, database_url):
        return

    normalized_user = normalize_username(username)
    if len(password) < 12:
        raise ValueError(
            "Ngoài môi trường local development (API_ENV=development/local với PostgreSQL loopback), "
            "mật khẩu bootstrap phải dài tối thiểu 12 ký tự."
        )
    if normalized_user in password.lower():
        raise ValueError(
            "Ngoài môi trường local development, mật khẩu bootstrap không được chứa tên đăng nhập."
        )

    classes = sum(
        (
            any(ch.isupper() for ch in password),
            any(ch.islower() for ch in password),
            any(ch.isdigit() for ch in password),
            any(not ch.isalnum() and not ch.isspace() for ch in password),
        )
    )
    if classes < 3:
        raise ValueError(
            "Ngoài môi trường local development, mật khẩu bootstrap phải có ít nhất 3 nhóm ký tự "
            "(chữ hoa, chữ thường, chữ số, ký tự đặc biệt)."
        )


def bootstrap_admin_user(
    session: Session,
    *,
    username: str,
    password: str,
    display_name: str = "Quản trị viên hệ thống",
) -> tuple[AuthUser, Literal["CREATED", "EXISTS"]]:
    """Create the initial admin user idempotently; never overwrites an existing account."""
    normalized_username = normalize_username(username)
    cleaned_display_name = display_name.strip()
    if not cleaned_display_name or len(cleaned_display_name) > 120:
        raise ValueError("Tên hiển thị phải có độ dài từ 1 đến 120 ký tự.")
    if "\x00" in password or len(password) < 8 or len(password) > 128:
        raise ValueError("Mật khẩu bootstrap phải có độ dài từ 8 đến 128 ký tự.")

    existing = session.scalar(
        select(AuthUser).where(AuthUser.username == normalized_username)
    )
    if existing is not None:
        return existing, "EXISTS"

    new_user = AuthUser(
        username=normalized_username,
        display_name=cleaned_display_name,
        password_hash=hash_password(password),
        is_active=True,
        is_admin=True,
        role="admin",
        location_access_mode="ALL_LOCATIONS",
        must_change_password=True,
    )
    session.add(new_user)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raced_existing = session.scalar(
            select(AuthUser).where(AuthUser.username == normalized_username)
        )
        if raced_existing is not None:
            return raced_existing, "EXISTS"
        raise
    session.refresh(new_user)
    return new_user, "CREATED"


def _has_org_membership_tables(session: Session) -> bool:
    bind = session.get_bind()
    if bind is None:
        return False
    cur_schema = session.execute(text("SELECT current_schema()")).scalar()
    inspector = sa_inspect(session.connection())
    return bool(
        inspector.has_table("org_locations", schema=cur_schema)
        and inspector.has_table("user_location_memberships", schema=cur_schema)
    )


def load_assigned_locations_map(
    session: Session,
    *,
    user_ids: Sequence[int],
    source_namespace: str | None = None,
) -> dict[int, list[AssignedLocationSummary]]:
    """Load active non-UNKNOWN assigned branches for a set of users (safe on pre-0018 schemas)."""
    clean_ids = list({int(uid) for uid in user_ids})
    if not clean_ids or not _has_org_membership_tables(session):
        return {}
    from app.modules.organization.models import OrgLocation, UserLocationMembership

    conditions = [
        UserLocationMembership.user_id.in_(clean_ids),
        UserLocationMembership.is_active.is_(True),
        OrgLocation.is_system_unknown.is_(False),
    ]
    if source_namespace and source_namespace.strip():
        conditions.append(UserLocationMembership.source_namespace == source_namespace.strip())
        conditions.append(OrgLocation.source_namespace == source_namespace.strip())

    rows = session.execute(
        select(UserLocationMembership.user_id, OrgLocation)
        .join(OrgLocation, OrgLocation.id == UserLocationMembership.location_id)
        .where(*conditions)
        .order_by(OrgLocation.location_name.asc(), OrgLocation.id.asc())
    ).all()

    result: dict[int, list[AssignedLocationSummary]] = {}
    seen: dict[int, set[str]] = {}
    for uid, loc in rows:
        uid_int = int(uid)
        seen_set = seen.setdefault(uid_int, set())
        if loc.public_id in seen_set:
            continue
        seen_set.add(loc.public_id)
        result.setdefault(uid_int, []).append(
            AssignedLocationSummary(
                location_id=loc.public_id,
                location_code=loc.location_code,
                location_name=loc.location_name,
                location_type=loc.location_type,
            )
        )
    return result


def build_auth_user_public(
    session: Session,
    user: AuthUser,
    *,
    source_namespace: str | None = None,
) -> AuthUserPublic:
    """Build AuthUserPublic with exact role permissions and assigned branch summaries."""
    role_val: UserRole = (
        user.role if user.role in VALID_USER_ROLES else ("admin" if user.is_admin else "analyst")
    )  # type: ignore[assignment]
    raw_mode = getattr(user, "location_access_mode", None)
    if role_val == "admin":
        access_mode: LocationAccessMode = "ALL_LOCATIONS"
    elif role_val in BRANCH_SCOPED_ONLY_ROLES:
        access_mode = "SCOPED"
    else:
        access_mode = "ALL_LOCATIONS" if raw_mode == "ALL_LOCATIONS" else "SCOPED"

    assigned = load_assigned_locations_map(
        session,
        user_ids=[user.id],
        source_namespace=source_namespace,
    ).get(user.id, [])

    from app.modules.identity.avatars import load_user_avatar_url

    return AuthUserPublic(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        avatar_url=load_user_avatar_url(session, user.id),
        is_admin=bool(user.is_admin),
        role=role_val,
        is_active=bool(user.is_active),
        must_change_password=bool(user.must_change_password),
        location_access_mode=access_mode,
        assigned_locations=assigned,
        permissions=get_permissions_for_role(role_val, location_access_mode=access_mode),
    )


def _resolve_validated_branch_locations(
    session: Session,
    *,
    source_namespace: str,
    location_ids: Sequence[str],
    require_non_empty_active: bool,
):
    from app.modules.organization.models import OrgLocation

    requested = list(dict.fromkeys(pid.strip() for pid in location_ids if pid and pid.strip()))
    if require_non_empty_active and not requested:
        raise AppServiceError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="VALIDATION_ERROR",
            message="Vui lòng chọn ít nhất một chi nhánh đang hoạt động cho tài khoản chi nhánh.",
        )
    if not requested:
        return []
    if not _has_org_membership_tables(session):
        raise AppServiceError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="VALIDATION_ERROR",
            message="Danh mục chi nhánh chưa sẵn sàng để phân công.",
        )

    found = list(
        session.scalars(
            select(OrgLocation).where(
                OrgLocation.source_namespace == source_namespace,
                OrgLocation.public_id.in_(requested),
            )
        )
    )
    by_pub = {loc.public_id: loc for loc in found}
    missing = [pid for pid in requested if pid not in by_pub]
    if missing:
        raise AppServiceError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="VALIDATION_ERROR",
            message="Một hoặc nhiều chi nhánh được chọn không tồn tại trong hệ thống.",
        )
    resolved = [by_pub[pid] for pid in requested]
    for loc in resolved:
        if loc.is_system_unknown:
            raise AppServiceError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="VALIDATION_ERROR",
                message="Không thể phân công tài khoản vào nhóm đơn vị hệ thống 'Chưa xác định đơn vị'.",
            )
        if require_non_empty_active and loc.status != "ACTIVE":
            raise AppServiceError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="VALIDATION_ERROR",
                message=f"Chi nhánh '{loc.location_name}' hiện không ở trạng thái hoạt động.",
            )
    return resolved


def authenticate_user(
    session: Session,
    *,
    username: str,
    password: str,
    client_ip: str | None = None,
    now: datetime | None = None,
) -> tuple[AuthUserPublic, str, datetime]:
    """Verify username/password via Argon2id and create a fresh opaque DB session."""
    normalized_username = normalize_username(username)
    user = session.scalar(
        select(AuthUser).where(AuthUser.username == normalized_username)
    )
    if user is None:
        verify_dummy_password(password)
        raise InvalidCredentialsError()

    password_ok = verify_password(password, user.password_hash)
    if not password_ok or not user.is_active:
        raise InvalidCredentialsError()

    current_time = _as_utc(now or utc_now())
    expires_at = current_time + SESSION_TTL
    raw_token, token_hash = generate_session_token()
    auth_session = AuthSession(
        public_id=_generate_session_public_id(),
        user_id=user.id,
        token_hash=token_hash,
        client_ip=sanitize_client_ip(client_ip),
        created_at=current_time,
        expires_at=expires_at,
        revoked_at=None,
    )
    session.add(auth_session)
    session.commit()
    return build_auth_user_public(session, user), raw_token, expires_at


def verify_bearer_token(
    session: Session,
    *,
    raw_token: str,
    now: datetime | None = None,
    source_namespace: str | None = None,
) -> tuple[AuthUserPublic, AuthSession]:
    """Resolve an active, unexpired DB session and active user from a raw Bearer token."""
    if not raw_token or len(raw_token) > 512 or any(ch.isspace() for ch in raw_token):
        raise AuthenticationRequiredError()

    token_hash = hash_session_token(raw_token)
    auth_session = session.scalar(
        select(AuthSession)
        .options(joinedload(AuthSession.user))
        .where(AuthSession.token_hash == token_hash)
    )
    if auth_session is None or auth_session.revoked_at is not None:
        raise AuthenticationRequiredError()

    current_time = _as_utc(now or utc_now())
    if _as_utc(auth_session.expires_at) <= current_time:
        raise AuthenticationRequiredError()

    if auth_session.user is None or not auth_session.user.is_active:
        raise AuthenticationRequiredError()

    return (
        build_auth_user_public(
            session,
            auth_session.user,
            source_namespace=source_namespace,
        ),
        auth_session,
    )


def revoke_session(
    session: Session,
    *,
    raw_token: str,
    now: datetime | None = None,
) -> None:
    """Verify and revoke the current Bearer session in PostgreSQL."""
    current_time = _as_utc(now or utc_now())
    _, auth_session = verify_bearer_token(session, raw_token=raw_token, now=current_time)
    auth_session.revoked_at = current_time
    session.commit()


def verify_step_up_credentials(
    session: Session,
    *,
    settings: Settings,
    user_id: int,
    current_password: str,
    mfa_code: str | None = None,
) -> None:
    """Re-authenticate password (Argon2id) and TOTP code with brute-force rate limiting."""
    from app.modules.auth.rate_limiter import get_login_rate_limiter

    limiter = get_login_rate_limiter()
    rl_key = f"stepup:{user_id}"
    limiter.check_allowed(rl_key, "stepup")
    user = session.get(AuthUser, user_id)
    if user is None or not user.is_active:
        limiter.record_failure(rl_key, "stepup")
        raise InvalidCredentialsError("Tài khoản không hợp lệ hoặc đã bị vô hiệu hóa.")
    if not verify_password(current_password, user.password_hash):
        limiter.record_failure(rl_key, "stepup")
        raise InvalidCredentialsError("Mật khẩu xác nhận lại không chính xác.")
    try:
        from app.modules.identity.models import IdentityMfaCredential
        from app.modules.identity.crypto import decrypt_totp_secret, verify_totp_code

        mfa_cred = session.scalar(
            select(IdentityMfaCredential).where(
                IdentityMfaCredential.user_id == user.id,
                IdentityMfaCredential.status == "ACTIVE",
            )
        )
        if mfa_cred is not None:
            cleaned_code = (mfa_code or "").strip().replace(" ", "")
            if not cleaned_code:
                limiter.record_failure(rl_key, "stepup")
                raise InvalidCredentialsError(
                    "Tài khoản đang bật xác thực hai bước; vui lòng nhập mã TOTP 6 chữ số để xác nhận thao tác nhạy cảm."
                )
            secret = decrypt_totp_secret(mfa_cred.secret_ciphertext, settings=settings)
            if not verify_totp_code(secret, cleaned_code):
                limiter.record_failure(rl_key, "stepup")
                raise InvalidCredentialsError("Mã xác thực hai bước (TOTP) không hợp lệ.")
    except ImportError:
        pass
    limiter.clear_key(rl_key, "stepup")


def change_user_password(
    session: Session,
    *,
    user_id: int,
    current_password: str,
    new_password: str,
    client_ip: str | None = None,
    now: datetime | None = None,
) -> tuple[AuthUserPublic, str, datetime]:
    """Rotate user password, clear must_change_password, revoke old sessions, issue 1 new session."""
    user = session.scalar(select(AuthUser).where(AuthUser.id == user_id))
    if user is None or not user.is_active:
        raise AuthenticationRequiredError()

    if not verify_password(current_password, user.password_hash):
        raise InvalidCredentialsError(message="Mật khẩu hiện tại không đúng.")

    current_time = _as_utc(now or utc_now())
    expires_at = current_time + SESSION_TTL
    raw_token, token_hash = generate_session_token()

    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    user.updated_at = current_time

    prev_meta_snapshot: tuple[str, str | None, str, bool, datetime | None] | None = None
    bind = session.get_bind()
    if bind is not None:
        from sqlalchemy import inspect as sa_inspect, text
        from app.modules.identity.models import IdentitySessionMetadata

        cur_schema = session.execute(text("SELECT current_schema()")).scalar()
        has_meta_tbl = bool(
            sa_inspect(session.connection()).has_table("identity_session_metadata", schema=cur_schema)
        )
    else:
        has_meta_tbl = False

    if has_meta_tbl:
        from app.modules.identity.models import IdentitySessionMetadata

        prev_meta = session.scalar(
            select(IdentitySessionMetadata)
            .join(AuthSession, AuthSession.id == IdentitySessionMetadata.session_id)
            .where(
                AuthSession.user_id == user.id,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > current_time,
            )
            .order_by(AuthSession.created_at.desc(), AuthSession.id.desc())
        )
        if prev_meta is not None:
            prev_meta_snapshot = (
                prev_meta.device_label,
                prev_meta.user_agent_summary,
                prev_meta.auth_method,
                bool(prev_meta.mfa_verified),
                prev_meta.mfa_verified_at,
            )

    session.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=current_time)
    )
    new_session_row = AuthSession(
        public_id=_generate_session_public_id(),
        user_id=user.id,
        token_hash=token_hash,
        client_ip=sanitize_client_ip(client_ip),
        created_at=current_time,
        expires_at=expires_at,
        revoked_at=None,
    )
    session.add(new_session_row)
    session.flush()
    if has_meta_tbl:
        from app.modules.identity.models import IdentitySessionMetadata

        dev_lbl, ua_sum, auth_m, mfa_v, mfa_at = prev_meta_snapshot or (
            "Trình duyệt Web",
            None,
            "PASSWORD",
            False,
            None,
        )
        session.add(
            IdentitySessionMetadata(
                session_id=new_session_row.id,
                device_label=dev_lbl,
                user_agent_summary=ua_sum,
                auth_method=auth_m,
                mfa_verified=mfa_v,
                mfa_verified_at=mfa_at,
                last_seen_at=current_time,
            )
        )
    session.commit()
    session.refresh(user)
    return build_auth_user_public(session, user), raw_token, expires_at


def _escape_like_pattern(raw_query: str) -> str:
    return (
        raw_query.replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


def _count_active_sessions_map(
    session: Session,
    *,
    user_ids: list[int],
    now: datetime,
) -> dict[int, int]:
    if not user_ids:
        return {}
    rows = session.execute(
        select(AuthSession.user_id, func.count(AuthSession.id))
        .where(
            AuthSession.user_id.in_(user_ids),
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > now,
        )
        .group_by(AuthSession.user_id)
    ).all()
    return {int(uid): int(cnt) for uid, cnt in rows}


def _to_user_summary(
    user: AuthUser,
    *,
    active_sessions_count: int,
    assigned_locations: list[AssignedLocationSummary] | None = None,
) -> AuthUserSummary:
    role_val: UserRole = (
        user.role if user.role in VALID_USER_ROLES else ("admin" if user.is_admin else "analyst")
    )  # type: ignore[assignment]
    raw_mode = getattr(user, "location_access_mode", None)
    if role_val == "admin":
        access_mode: LocationAccessMode = "ALL_LOCATIONS"
    elif role_val in BRANCH_SCOPED_ONLY_ROLES:
        access_mode = "SCOPED"
    else:
        access_mode = "ALL_LOCATIONS" if raw_mode == "ALL_LOCATIONS" else "SCOPED"
    return AuthUserSummary(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        role=role_val,
        is_admin=bool(user.is_admin),
        is_active=bool(user.is_active),
        must_change_password=bool(user.must_change_password),
        location_access_mode=access_mode,
        assigned_locations=list(assigned_locations or []),
        active_sessions_count=active_sessions_count,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def list_users(
    session: Session,
    *,
    q: str | None = None,
    role: UserRole | None = None,
    is_active: bool | None = None,
    location_id: str | None = None,
    source_namespace: str | None = None,
    page: int = 1,
    page_size: int = 20,
    now: datetime | None = None,
) -> AuthUserListResponse:
    """Return paginated directory of users with active session counts and assigned branches."""
    current_time = _as_utc(now or utc_now())
    filters = [AuthUser.deleted_at.is_(None)]
    if q and q.strip():
        escaped = f"%{_escape_like_pattern(q.strip())}%"
        filters.append(
            or_(
                AuthUser.username.ilike(escaped, escape="\\"),
                AuthUser.display_name.ilike(escaped, escape="\\"),
            )
        )
    if role is not None:
        filters.append(AuthUser.role == role)
    if is_active is not None:
        filters.append(AuthUser.is_active.is_(is_active))
    if location_id and location_id.strip() and _has_org_membership_tables(session):
        from app.modules.organization.models import OrgLocation, UserLocationMembership

        mem_conditions = [
            UserLocationMembership.user_id == AuthUser.id,
            UserLocationMembership.is_active.is_(True),
            OrgLocation.public_id == location_id.strip(),
        ]
        if source_namespace and source_namespace.strip():
            mem_conditions.append(OrgLocation.source_namespace == source_namespace.strip())
        filters.append(
            select(UserLocationMembership.id)
            .join(OrgLocation, OrgLocation.id == UserLocationMembership.location_id)
            .where(*mem_conditions)
            .exists()
        )

    total = int(
        session.scalar(select(func.count(AuthUser.id)).where(*filters)) or 0
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    offset = (page - 1) * page_size

    rows = list(
        session.scalars(
            select(AuthUser)
            .where(*filters)
            .order_by(AuthUser.id.asc())
            .offset(offset)
            .limit(page_size)
        )
    )
    user_ids = [u.id for u in rows]
    counts_map = _count_active_sessions_map(
        session,
        user_ids=user_ids,
        now=current_time,
    )
    assigned_map = load_assigned_locations_map(
        session,
        user_ids=user_ids,
        source_namespace=source_namespace,
    )
    return AuthUserListResponse(
        items=[
            _to_user_summary(
                u,
                active_sessions_count=counts_map.get(u.id, 0),
                assigned_locations=assigned_map.get(u.id, []),
            )
            for u in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def create_member_user(
    session: Session,
    *,
    username: str,
    display_name: str,
    role: UserRole,
    temporary_password: str,
    location_access_mode: LocationAccessMode | None = None,
    location_ids: Sequence[str] | None = None,
    source_namespace: str | None = None,
    actor_user_id: int | None = None,
    now: datetime | None = None,
) -> AuthUserSummary:
    """Create a member user + branch memberships atomically in 1 transaction."""
    normalized_username = normalize_username(username)
    cleaned_display_name = normalize_display_name(display_name)
    current_time = _as_utc(now or utc_now())

    is_branch_role = role in BRANCH_SCOPED_ONLY_ROLES
    if role == "admin":
        effective_mode: LocationAccessMode = "ALL_LOCATIONS"
    elif is_branch_role:
        if location_access_mode == "ALL_LOCATIONS":
            raise AppServiceError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="VALIDATION_ERROR",
                message="Tài khoản chi nhánh bắt buộc giới hạn trong chi nhánh được phân công.",
            )
        effective_mode = "SCOPED"
    else:
        effective_mode = location_access_mode or "SCOPED"

    requested_loc_ids = list(dict.fromkeys(pid.strip() for pid in (location_ids or []) if pid and pid.strip()))
    resolved_locs = []
    if is_branch_role or (effective_mode == "SCOPED" and requested_loc_ids):
        ns = (source_namespace or "").strip() or "default_retail"
        resolved_locs = _resolve_validated_branch_locations(
            session,
            source_namespace=ns,
            location_ids=requested_loc_ids,
            require_non_empty_active=is_branch_role,
        )

    new_user = AuthUser(
        username=normalized_username,
        display_name=cleaned_display_name,
        password_hash=hash_password(temporary_password),
        is_active=True,
        is_admin=(role == "admin"),
        role=role,
        location_access_mode=effective_mode,
        must_change_password=True,
        created_at=current_time,
        updated_at=current_time,
    )
    session.add(new_user)
    try:
        session.flush()
        if resolved_locs:
            from app.modules.organization.models import UserLocationMembership

            ns = (source_namespace or "").strip() or "default_retail"
            for loc in resolved_locs:
                session.add(
                    UserLocationMembership(
                        user_id=new_user.id,
                        location_id=loc.id,
                        source_namespace=ns,
                        is_active=True,
                        granted_by_user_id=actor_user_id,
                    )
                )
        session.commit()
    except IntegrityError:
        session.rollback()
        raise UsernameAlreadyExistsError() from None
    session.refresh(new_user)
    assigned = [
        AssignedLocationSummary(
            location_id=loc.public_id,
            location_code=loc.location_code,
            location_name=loc.location_name,
            location_type=loc.location_type,
        )
        for loc in sorted(resolved_locs, key=lambda item: item.location_name)
    ]
    return _to_user_summary(
        new_user,
        active_sessions_count=0,
        assigned_locations=assigned,
    )


def update_member_user(
    session: Session,
    *,
    target_user_id: int,
    display_name: str | None = None,
    role: UserRole | None = None,
    is_active: bool | None = None,
    location_access_mode: LocationAccessMode | None = None,
    location_ids: Sequence[str] | None = None,
    source_namespace: str | None = None,
    actor_user_id: int | None = None,
    now: datetime | None = None,
) -> AuthUserSummary:
    """Update member profile/role/branch assignments atomically, revoking sessions on scope change."""
    current_time = _as_utc(now or utc_now())
    locked_users = list(
        session.scalars(
            select(AuthUser)
            .where(or_(AuthUser.id == target_user_id, AuthUser.role == "admin"))
            .order_by(AuthUser.id.asc())
            .with_for_update()
        )
    )
    target_user = next((u for u in locked_users if u.id == target_user_id), None)
    if target_user is None or target_user.deleted_at is not None:
        raise UserNotFoundError()

    next_display = (
        normalize_display_name(display_name)
        if display_name is not None
        else target_user.display_name
    )
    next_role: UserRole = role if role is not None else target_user.role  # type: ignore[assignment]
    next_active = is_active if is_active is not None else bool(target_user.is_active)

    remaining_active_admins = 0
    for u in locked_users:
        if u.id == target_user.id:
            u_active, u_role = next_active, next_role
        else:
            u_active, u_role = bool(u.is_active), u.role
        if u_active and u_role == "admin":
            remaining_active_admins += 1

    if target_user.is_active and target_user.role == "admin" and remaining_active_admins == 0:
        raise LastAdminProtectedError()

    ns = (source_namespace or "").strip() or "default_retail"
    is_next_branch_role = next_role in BRANCH_SCOPED_ONLY_ROLES

    prev_mode: LocationAccessMode = (
        "ALL_LOCATIONS"
        if target_user.role == "admin" or target_user.location_access_mode == "ALL_LOCATIONS"
        else "SCOPED"
    )
    if next_role == "admin":
        if location_access_mode == "SCOPED":
            raise AppServiceError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="VALIDATION_ERROR",
                message="Quản trị viên hệ thống luôn có phạm vi truy cập toàn bộ chi nhánh.",
            )
        next_mode: LocationAccessMode = "ALL_LOCATIONS"
    elif is_next_branch_role:
        if location_access_mode == "ALL_LOCATIONS":
            raise AppServiceError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="VALIDATION_ERROR",
                message="Tài khoản chi nhánh bắt buộc giới hạn trong chi nhánh được phân công.",
            )
        next_mode = "SCOPED"
    elif location_access_mode is not None:
        next_mode = location_access_mode
    else:
        next_mode = prev_mode

    existing_assigned = load_assigned_locations_map(
        session,
        user_ids=[target_user.id],
        source_namespace=ns,
    ).get(target_user.id, [])
    existing_pub_ids = {item.location_id for item in existing_assigned}

    resolved_locs = None
    memberships_changed = False
    if location_ids is not None:
        resolved_locs = _resolve_validated_branch_locations(
            session,
            source_namespace=ns,
            location_ids=location_ids,
            require_non_empty_active=is_next_branch_role,
        )
        new_pub_ids = {loc.public_id for loc in resolved_locs}
        memberships_changed = new_pub_ids != existing_pub_ids
    elif is_next_branch_role and not existing_pub_ids:
        raise AppServiceError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="VALIDATION_ERROR",
            message="Vui lòng chọn ít nhất một chi nhánh đang hoạt động cho tài khoản chi nhánh.",
        )

    was_active = bool(target_user.is_active)
    role_changed = target_user.role != next_role
    mode_changed = prev_mode != next_mode

    target_user.display_name = next_display
    target_user.role = next_role
    target_user.is_admin = next_role == "admin"
    target_user.location_access_mode = next_mode
    target_user.is_active = next_active
    target_user.updated_at = current_time

    if resolved_locs is not None and _has_org_membership_tables(session):
        from app.modules.organization.models import UserLocationMembership, UserOrgPreference

        session.execute(
            delete(UserLocationMembership).where(
                UserLocationMembership.user_id == target_user.id,
                UserLocationMembership.source_namespace == ns,
            )
        )
        for loc in resolved_locs:
            session.add(
                UserLocationMembership(
                    user_id=target_user.id,
                    location_id=loc.id,
                    source_namespace=ns,
                    is_active=True,
                    granted_by_user_id=actor_user_id,
                )
            )
        if next_mode == "SCOPED":
            allowed_pubs = {loc.public_id for loc in resolved_locs}
            pref = session.scalar(
                select(UserOrgPreference).where(
                    UserOrgPreference.user_id == target_user.id,
                    UserOrgPreference.source_namespace == ns,
                )
            )
            if pref is not None and pref.selected_location_public_id not in allowed_pubs:
                pref.selected_location_public_id = None
                pref.updated_at = current_time

    # Revoke every active session immediately on deactivation or branch-scope/role change.
    should_revoke_sessions = (
        (was_active and not next_active)
        or role_changed
        or mode_changed
        or memberships_changed
    )
    if should_revoke_sessions:
        session.execute(
            update(AuthSession)
            .where(AuthSession.user_id == target_user.id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=current_time)
        )
    if resolved_locs is not None and memberships_changed:
        try:
            from app.modules.messaging.service import (
                deactivate_user_branch_memberships_in_tx,
            )

            deactivate_user_branch_memberships_in_tx(
                session,
                source_namespace=ns,
                user_id=target_user.id,
                allowed_location_ids={loc.id for loc in resolved_locs},
                now=current_time,
            )
        except ImportError:
            pass

    session.commit()
    session.refresh(target_user)
    counts_map = _count_active_sessions_map(
        session,
        user_ids=[target_user.id],
        now=current_time,
    )
    assigned_after = load_assigned_locations_map(
        session,
        user_ids=[target_user.id],
        source_namespace=ns,
    ).get(target_user.id, [])
    return _to_user_summary(
        target_user,
        active_sessions_count=counts_map.get(target_user.id, 0),
        assigned_locations=assigned_after,
    )


def delete_member_user(
    session: Session,
    *,
    target_user_id: int,
    actor_user_id: int,
    now: datetime | None = None,
) -> str:
    """Close an account for good and free its username; what it recorded stays. The caller commits."""
    current_time = _as_utc(now or utc_now())
    if target_user_id == actor_user_id:
        raise AppServiceError(
            status_code=status.HTTP_409_CONFLICT,
            error_code="SELF_DELETE_FORBIDDEN",
            message="Bạn không thể xóa tài khoản đang đăng nhập.",
        )
    locked_users = {
        u.id: u
        for u in session.scalars(
            select(AuthUser)
            .where(or_(AuthUser.id == target_user_id, AuthUser.role == "admin"))
            .order_by(AuthUser.id.asc())
            .with_for_update()
        )
    }
    # Two admins deleting each other at once: the second one is no longer an admin by now, so one always remains
    actor = locked_users.get(actor_user_id)
    if actor is None or not actor.is_active or actor.role != "admin":
        raise AdminRequiredError()
    target_user = locked_users.get(target_user_id)
    if target_user is None or target_user.deleted_at is not None:
        raise UserNotFoundError()

    username = target_user.username
    mark = f" (đã xóa #{target_user.id})"
    target_user.username = username[: 64 - len(mark)].rstrip() + mark
    target_user.password_hash = hash_password(secrets.token_urlsafe(48))
    target_user.is_active = False
    target_user.deleted_at = current_time
    target_user.updated_at = current_time

    session.execute(
        update(AuthSession)
        .where(AuthSession.user_id == target_user.id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=current_time)
    )

    from app.modules.identity.models import (
        IdentityAccessRequest,
        IdentityMfaCredential,
        IdentityRecoveryToken,
        IdentitySsoLink,
    )
    from app.modules.messaging.models import MsgConversation, MsgParticipant
    from app.modules.organization.models import UserLocationMembership
    from app.modules.tenant.models import TenantMembership

    session.execute(delete(IdentityMfaCredential).where(IdentityMfaCredential.user_id == target_user.id))
    session.execute(delete(IdentitySsoLink).where(IdentitySsoLink.user_id == target_user.id))
    session.execute(
        update(IdentityRecoveryToken)
        .where(
            IdentityRecoveryToken.user_id == target_user.id,
            IdentityRecoveryToken.consumed_at.is_(None),
            IdentityRecoveryToken.revoked_at.is_(None),
        )
        .values(revoked_at=current_time)
    )
    session.execute(
        update(IdentityAccessRequest)
        .where(
            or_(
                IdentityAccessRequest.requester_user_id == target_user.id,
                IdentityAccessRequest.target_user_id == target_user.id,
            ),
            IdentityAccessRequest.status == "PENDING",
        )
        .values(
            status="REJECTED",
            reviewed_by_user_id=actor_user_id,
            reviewed_at=current_time,
            review_note="Tài khoản đã bị xóa.",
        )
    )
    for membership in (UserLocationMembership, TenantMembership):
        session.execute(
            update(membership)
            .where(membership.user_id == target_user.id, membership.is_active.is_(True))
            .values(is_active=False)
        )
    # A two-person chat keeps both names, so the other person can still read who wrote what
    session.execute(
        update(MsgParticipant)
        .where(
            MsgParticipant.user_id == target_user.id,
            MsgParticipant.is_active.is_(True),
            MsgParticipant.conversation_id.in_(
                select(MsgConversation.id).where(MsgConversation.conversation_type != "DIRECT")
            ),
        )
        .values(is_active=False, removed_at=current_time, removed_by_user_id=actor_user_id, updated_at=current_time)
        .execution_options(synchronize_session=False)
    )
    session.flush()
    return username


def revoke_all_user_sessions(
    session: Session,
    *,
    target_user_id: int,
    current_token_hash: str | None = None,
    now: datetime | None = None,
) -> RevokeSessionsResponse:
    """Revoke all active sessions belonging to target_user_id (admin operation)."""
    current_time = _as_utc(now or utc_now())
    target_user = session.scalar(
        select(AuthUser).where(AuthUser.id == target_user_id).with_for_update()
    )
    if target_user is None or target_user.deleted_at is not None:
        raise UserNotFoundError()

    revoked_current = False
    if current_token_hash is not None:
        own_active = session.scalar(
            select(AuthSession.id).where(
                AuthSession.user_id == target_user_id,
                AuthSession.token_hash == current_token_hash,
                AuthSession.revoked_at.is_(None),
            )
        )
        revoked_current = own_active is not None

    res = session.execute(
        update(AuthSession)
        .where(
            AuthSession.user_id == target_user_id,
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=current_time)
    )
    session.commit()
    return RevokeSessionsResponse(
        revoked_count=int(res.rowcount or 0),
        revoked_current=revoked_current,
    )


def list_user_sessions(
    session: Session,
    *,
    user_id: int,
    current_token_hash: str,
    now: datetime | None = None,
) -> AuthSessionListResponse:
    """Return active unexpired sessions for the authenticated user without leaking token hashes."""
    current_time = _as_utc(now or utc_now())
    rows = list(
        session.scalars(
            select(AuthSession)
            .where(
                AuthSession.user_id == user_id,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > current_time,
            )
            .order_by(AuthSession.created_at.desc(), AuthSession.id.desc())
        )
    )
    items = [
        AuthSessionItem(
            session_id=row.public_id,
            created_at=row.created_at,
            expires_at=row.expires_at,
            client_ip=row.client_ip,
            is_current=(row.token_hash == current_token_hash),
        )
        for row in rows
    ]
    return AuthSessionListResponse(items=items, total=len(items))


def revoke_own_session(
    session: Session,
    *,
    user_id: int,
    session_public_id: str,
    current_token_hash: str,
    now: datetime | None = None,
) -> RevokeSessionsResponse:
    """Revoke one session owned strictly by the authenticated user."""
    current_time = _as_utc(now or utc_now())
    row = session.scalar(
        select(AuthSession)
        .where(
            AuthSession.public_id == session_public_id,
            AuthSession.user_id == user_id,
        )
        .with_for_update()
    )
    if row is None:
        raise SessionNotFoundError()

    revoked_current = row.token_hash == current_token_hash
    if row.revoked_at is None:
        row.revoked_at = current_time
        session.commit()
        return RevokeSessionsResponse(revoked_count=1, revoked_current=revoked_current)

    session.rollback()
    return RevokeSessionsResponse(revoked_count=0, revoked_current=revoked_current)
