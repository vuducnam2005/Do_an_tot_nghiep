from __future__ import annotations

from typing import Annotated, Callable

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings
from app.core.errors import (
    AdminRequiredError,
    AuthenticationRequiredError,
    PasswordChangeRequiredError,
    RolePermissionDeniedError,
)
from app.db.session import session_scope
from app.modules.auth.schemas import AuthUserPublic
from app.modules.auth.service import sanitize_client_ip, utc_now, verify_bearer_token
from app.modules.identity.models import IdentitySecurityPolicy

_bearer_scheme = HTTPBearer(auto_error=False)


def extract_bearer_token(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
) -> str:
    """Extract an opaque Bearer token strictly from Authorization header (never query string)."""
    del request
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationRequiredError()
    token = credentials.credentials
    if not token or len(token) > 512 or any(ch.isspace() for ch in token):
        raise AuthenticationRequiredError()
    return token


def extract_optional_bearer_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
) -> str | None:
    """Best-effort Bearer token extraction for handlers guarded by require_permission (supports test dependency overrides)."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        return None
    token = credentials.credentials
    if not token or len(token) > 512 or any(ch.isspace() for ch in token):
        return None
    return token


def get_current_session_context(
    request: Request,
    token: Annotated[str, Depends(extract_bearer_token)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> tuple[AuthUserPublic, str]:
    """Verify Bearer token against PostgreSQL, enforce IP-lock policy if enabled, and return (user, raw_token)."""
    cached_pair = getattr(request.state, "_verified_bearer_pair", None)
    if cached_pair is not None and cached_pair[0] == token:
        return cached_pair[1], token

    from sqlalchemy import select, text
    from app.modules.sales.profiles import resolve_sales_source_profile

    active_ns = resolve_sales_source_profile(settings, None).source_namespace
    with session_scope(settings) as session:
        user, auth_session = verify_bearer_token(
            session,
            raw_token=token,
            source_namespace=active_ns,
        )
        has_pol_table = (
            session.execute(text("SELECT to_regclass('identity_security_policies')")).scalar()
            is not None
        )
        sec_pol = (
            session.scalar(
                select(IdentitySecurityPolicy).where(
                    IdentitySecurityPolicy.policy_key == "default_policy"
                )
            )
            if has_pol_table
            else None
        )
        if sec_pol is not None and sec_pol.lock_on_ip_change:
            raw_ip = request.client.host if request.client else None
            req_ip = sanitize_client_ip(raw_ip)
            if (
                req_ip
                and auth_session.client_ip
                and req_ip != auth_session.client_ip
            ):
                auth_session.revoked_at = utc_now()
                session.commit()
                raise AuthenticationRequiredError(
                    message="Phiên đăng nhập đã bị thu hồi do thay đổi địa chỉ mạng truy cập."
                )
        return user, token


def get_current_user(
    context: Annotated[tuple[AuthUserPublic, str], Depends(get_current_session_context)],
) -> AuthUserPublic:
    """Return the authenticated active user (allows must_change_password=True)."""
    return context[0]


def require_business_user(
    current_user: Annotated[AuthUserPublic, Depends(get_current_user)],
) -> AuthUserPublic:
    """Require an authenticated active user who has completed initial password change."""
    if current_user.must_change_password:
        raise PasswordChangeRequiredError()
    return current_user


def require_admin_business_user(
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
) -> AuthUserPublic:
    """Require an authenticated business user with administrator rights."""
    if not current_user.is_admin or current_user.role != "admin":
        raise AdminRequiredError()
    return current_user


def require_sales_write_user(
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
) -> AuthUserPublic:
    """Require admin or manager permissions to preview/commit/retry CSV imports."""
    if "sales:import" not in current_user.permissions:
        raise AdminRequiredError(
            message="Thao tác nhập dữ liệu yêu cầu quyền quản lý hoặc quản trị viên."
        )
    return current_user


def require_permission(permission: str) -> Callable[[AuthUserPublic], AuthUserPublic]:
    """Build a FastAPI dependency enforcing a specific RBAC permission."""

    def _dependency(
        current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    ) -> AuthUserPublic:
        if permission not in current_user.permissions:
            raise RolePermissionDeniedError()
        return current_user

    return _dependency
