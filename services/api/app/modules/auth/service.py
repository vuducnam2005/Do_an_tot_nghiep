from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import math
import re
import secrets
from typing import Literal

from argon2 import PasswordHasher, Type as Argon2Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from sqlalchemy import func, or_, select, update
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.errors import (
    AuthenticationRequiredError,
    InvalidCredentialsError,
    LastAdminProtectedError,
    SessionNotFoundError,
    UserNotFoundError,
    UsernameAlreadyExistsError,
)
from app.modules.auth.models import AuthSession, AuthUser
from app.modules.auth.schemas import (
    AuthSessionItem,
    AuthSessionListResponse,
    AuthUserListResponse,
    AuthUserPublic,
    AuthUserSummary,
    RevokeSessionsResponse,
    UserRole,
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
    return AuthUserPublic.model_validate(user), raw_token, expires_at


def verify_bearer_token(
    session: Session,
    *,
    raw_token: str,
    now: datetime | None = None,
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

    return AuthUserPublic.model_validate(auth_session.user), auth_session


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
    return AuthUserPublic.model_validate(user), raw_token, expires_at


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


def _to_user_summary(user: AuthUser, *, active_sessions_count: int) -> AuthUserSummary:
    role_val: UserRole = (
        user.role if user.role in ("admin", "manager", "analyst", "viewer") else ("admin" if user.is_admin else "analyst")
    )  # type: ignore[assignment]
    raw_mode = getattr(user, "location_access_mode", None)
    access_mode = (
        "ALL_LOCATIONS"
        if role_val == "admin" or raw_mode == "ALL_LOCATIONS"
        else "SCOPED"
    )
    return AuthUserSummary(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        role=role_val,
        is_admin=bool(user.is_admin),
        is_active=bool(user.is_active),
        must_change_password=bool(user.must_change_password),
        location_access_mode=access_mode,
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
    page: int = 1,
    page_size: int = 20,
    now: datetime | None = None,
) -> AuthUserListResponse:
    """Return paginated directory of users with active session counts (no secrets/hashes)."""
    current_time = _as_utc(now or utc_now())
    filters = []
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
    counts_map = _count_active_sessions_map(
        session,
        user_ids=[u.id for u in rows],
        now=current_time,
    )
    return AuthUserListResponse(
        items=[
            _to_user_summary(u, active_sessions_count=counts_map.get(u.id, 0))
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
    now: datetime | None = None,
) -> AuthUserSummary:
    """Create a new member user with Argon2id temporary password and must_change_password=True."""
    normalized_username = normalize_username(username)
    cleaned_display_name = normalize_display_name(display_name)
    current_time = _as_utc(now or utc_now())

    new_user = AuthUser(
        username=normalized_username,
        display_name=cleaned_display_name,
        password_hash=hash_password(temporary_password),
        is_active=True,
        is_admin=(role == "admin"),
        role=role,
        location_access_mode="ALL_LOCATIONS" if role == "admin" else "SCOPED",
        must_change_password=True,
        created_at=current_time,
        updated_at=current_time,
    )
    session.add(new_user)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise UsernameAlreadyExistsError() from None
    session.refresh(new_user)
    return _to_user_summary(new_user, active_sessions_count=0)


def update_member_user(
    session: Session,
    *,
    target_user_id: int,
    display_name: str | None = None,
    role: UserRole | None = None,
    is_active: bool | None = None,
    now: datetime | None = None,
) -> AuthUserSummary:
    """Update display_name/role/active state while strictly protecting the last active admin."""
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
    if target_user is None:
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

    was_active = bool(target_user.is_active)
    target_user.display_name = next_display
    target_user.role = next_role
    target_user.is_admin = next_role == "admin"
    if next_role == "admin":
        target_user.location_access_mode = "ALL_LOCATIONS"
    target_user.is_active = next_active
    target_user.updated_at = current_time

    # Revoke every active session immediately whenever a user is deactivated.
    if was_active and not next_active:
        session.execute(
            update(AuthSession)
            .where(AuthSession.user_id == target_user.id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=current_time)
        )

    session.commit()
    session.refresh(target_user)
    counts_map = _count_active_sessions_map(
        session,
        user_ids=[target_user.id],
        now=current_time,
    )
    return _to_user_summary(
        target_user,
        active_sessions_count=counts_map.get(target_user.id, 0),
    )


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
    if target_user is None:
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
