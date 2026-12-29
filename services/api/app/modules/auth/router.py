from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path as FastApiPath, Query, Request, status

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse, InvalidCredentialsError
from app.db.session import session_scope
from app.modules.auth.dependencies import (
    extract_bearer_token,
    get_current_user,
    require_admin_business_user,
    require_business_user,
)
from app.modules.audit.writer import record_central_audit_event_safe
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.auth.rate_limiter import LocalLoginRateLimiter, get_login_rate_limiter
from app.modules.auth.schemas import (
    AuthSessionListResponse,
    AuthUserListResponse,
    AuthUserPublic,
    AuthUserSummary,
    ChangePasswordRequest,
    CreateUserRequest,
    DeletedUserResponse,
    LoginRequest,
    LoginResponse,
    LogoutResponse,
    MfaLoginChallengeResponse,
    RevokeSessionsResponse,
    UpdateUserRequest,
    UserRole,
)
from app.modules.auth.service import (
    change_user_password,
    create_member_user,
    delete_member_user,
    hash_session_token,
    list_user_sessions,
    list_users,
    revoke_all_user_sessions,
    revoke_own_session,
    revoke_session,
    sanitize_client_ip,
    update_member_user,
    verify_bearer_token,
)
from app.modules.identity.oidc_service import (
    complete_oidc_callback,
    start_oidc_authorization,
)
from app.modules.identity.schemas import (
    OidcCallbackRequest,
    OidcProviderKey,
    OidcStartRequest,
    OidcStartResponse,
    PublicAuthOptionsResponse,
    RecoveryConfirmRequest,
    RecoveryConfirmResponse,
    RecoveryInitiateRequest,
    RecoveryInitiateResponse,
    SelfRegisterRequest,
    SelfRegisterResponse,
)
from app.modules.identity.service import (
    confirm_account_recovery,
    get_public_auth_options,
    request_account_recovery,
    submit_self_registration,
    verify_login_with_identity_policies as authenticate_user,
)

auth_router = APIRouter(
    prefix="/api/v1/auth",
    tags=["Authentication"],
    responses={
        401: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


import ipaddress

_TRUSTED_PROXY_NETWORKS = (
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
)


def _is_trusted_proxy_ip(host: str) -> bool:
    try:
        ip_obj = ipaddress.ip_address(host)
    except ValueError:
        return False
    return any(ip_obj in net for net in _TRUSTED_PROXY_NETWORKS)


def _resolve_client_ip(request: Request) -> str:
    peer_host = (request.client.host if request.client and request.client.host else "") or ""
    # Only trust forwarded client IP headers when the TCP peer is an internal proxy/Docker bridge/loopback.
    if peer_host and _is_trusted_proxy_ip(peer_host):
        cf_ip = request.headers.get("cf-connecting-ip")
        if cf_ip and (clean_cf := sanitize_client_ip(cf_ip)):
            return clean_cf
        real_ip = request.headers.get("x-real-ip")
        if real_ip and (clean_real := sanitize_client_ip(real_ip)):
            return clean_real
    if peer_host:
        return sanitize_client_ip(peer_host) or "unknown"
    return "unknown"


@auth_router.post(
    "/login",
    response_model=LoginResponse | MfaLoginChallengeResponse,
    summary="Đăng nhập tài khoản và tạo phiên Bearer token hoặc challenge MFA hai bước",
    responses={429: {"model": ErrorResponse}},
)
def login(
    payload: LoginRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    rate_limiter: Annotated[LocalLoginRateLimiter, Depends(get_login_rate_limiter)],
) -> LoginResponse | MfaLoginChallengeResponse:
    """Authenticate username/password using Argon2id and issue session or MFA challenge."""
    client_ip = _resolve_client_ip(request)
    rate_limiter.check_allowed(payload.username, client_ip)
    user_agent = request.headers.get("user-agent")

    auth_ns = settings.sales_default_namespace.strip() or "default_retail"
    try:
        with session_scope(settings) as session:
            result = authenticate_user(
                session,
                settings=settings,
                username=payload.username,
                password=payload.password,
                client_ip=client_ip,
                user_agent=user_agent,
            )
            audit_user = result.user if isinstance(result, LoginResponse) else None
            if record_central_audit_event_safe(
                session,
                source_namespace=auth_ns,
                event_domain="AUTH",
                event_action="MFA_CHALLENGE_ISSUED"
                if isinstance(result, MfaLoginChallengeResponse)
                else "LOGIN_SUCCEEDED",
                severity="INFO",
                actor_user_id=audit_user.id if audit_user else None,
                actor_username=payload.username,
                actor_role=audit_user.role if audit_user else "anonymous",
                target_type="AUTH_USER",
                target_id=payload.username,
                outcome="SUCCEEDED",
                client_ip=client_ip,
                summary_vi=(
                    f"Yêu cầu hoàn tất xác thực hai bước cho {payload.username}."
                    if isinstance(result, MfaLoginChallengeResponse)
                    else f"Đăng nhập thành công tài khoản {payload.username}."
                ),
                details={
                    "mfa_required": isinstance(result, MfaLoginChallengeResponse),
                    "must_change_password": audit_user.must_change_password if audit_user else False,
                },
            ) is not None:
                session.commit()
    except InvalidCredentialsError:
        rate_limiter.record_failure(payload.username, client_ip)
        with session_scope(settings) as fail_session:
            if record_central_audit_event_safe(
                fail_session,
                source_namespace=auth_ns,
                event_domain="AUTH",
                event_action="LOGIN_FAILED",
                severity="WARNING",
                actor_username=payload.username.strip().lower()[:64],
                actor_role="anonymous",
                target_type="AUTH_USER",
                target_id=payload.username.strip().lower()[:64],
                outcome="FAILED",
                client_ip=client_ip,
                summary_vi=f"Đăng nhập thất bại cho tên đăng nhập {payload.username.strip().lower()[:64]}.",
                details={"reason": "INVALID_CREDENTIALS"},
            ) is not None:
                fail_session.commit()
        raise

    rate_limiter.clear_key(payload.username, client_ip)
    return result


@auth_router.get(
    "/public-options",
    response_model=PublicAuthOptionsResponse,
    summary="Tùy chọn công khai trên màn hình đăng nhập (tự đăng ký, khôi phục, nhà cung cấp OIDC)",
)
def get_public_auth_options_endpoint(
    settings: Annotated[Settings, Depends(get_settings)],
) -> PublicAuthOptionsResponse:
    with session_scope(settings) as session:
        return get_public_auth_options(session, settings=settings)


@auth_router.post(
    "/register",
    response_model=SelfRegisterResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Gửi yêu cầu tự đăng ký tài khoản (chỉ mở khi chính sách tổ chức cho phép phê duyệt)",
    responses={403: {"model": ErrorResponse}, 429: {"model": ErrorResponse}},
)
def self_register_endpoint(
    payload: SelfRegisterRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    rate_limiter: Annotated[LocalLoginRateLimiter, Depends(get_login_rate_limiter)],
) -> SelfRegisterResponse:
    client_ip = _resolve_client_ip(request)
    rate_limiter.check_allowed(f"reg:{payload.username}", client_ip)
    rate_limiter.record_failure(f"reg:{payload.username}", client_ip)
    with session_scope(settings) as session:
        return submit_self_registration(session, settings=settings, payload=payload)


@auth_router.post(
    "/recovery/request",
    response_model=RecoveryInitiateResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Tiếp nhận yêu cầu khôi phục mật khẩu chống dò tên đăng nhập/thư điện tử",
    responses={429: {"model": ErrorResponse}},
)
def request_recovery_endpoint(
    payload: RecoveryInitiateRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    rate_limiter: Annotated[LocalLoginRateLimiter, Depends(get_login_rate_limiter)],
) -> RecoveryInitiateResponse:
    client_ip = _resolve_client_ip(request)
    rate_limiter.check_allowed(f"rec:{payload.identifier[:48]}", client_ip)
    rate_limiter.record_failure(f"rec:{payload.identifier[:48]}", client_ip)
    with session_scope(settings) as session:
        return request_account_recovery(
            session,
            settings=settings,
            identifier=payload.identifier,
            client_ip=client_ip,
        )


@auth_router.post(
    "/recovery/confirm",
    response_model=RecoveryConfirmResponse,
    summary="Xác nhận mã khôi phục dùng một lần để đặt lại mật khẩu và thu hồi phiên cũ",
    responses={409: {"model": ErrorResponse}, 429: {"model": ErrorResponse}},
)
def confirm_recovery_endpoint(
    payload: RecoveryConfirmRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    rate_limiter: Annotated[LocalLoginRateLimiter, Depends(get_login_rate_limiter)],
) -> RecoveryConfirmResponse:
    client_ip = _resolve_client_ip(request)
    rate_limiter.check_allowed(f"recc:{payload.username}", client_ip)
    try:
        with session_scope(settings) as session:
            res = confirm_account_recovery(
                session,
                settings=settings,
                username=payload.username,
                recovery_token=payload.recovery_token,
                new_password=payload.new_password,
                client_ip=client_ip,
            )
    except InvalidCredentialsError:
        rate_limiter.record_failure(f"recc:{payload.username}", client_ip)
        raise
    rate_limiter.clear_key(f"recc:{payload.username}", client_ip)
    return res


@auth_router.post(
    "/oidc/{provider_key}/start",
    response_model=OidcStartResponse,
    summary="Khởi tạo luồng OIDC PKCE cho Google hoặc Microsoft (fail-closed nếu chưa cấu hình)",
)
def start_oidc_endpoint(
    provider_key: OidcProviderKey,
    payload: OidcStartRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> OidcStartResponse:
    with session_scope(settings) as session:
        return start_oidc_authorization(
            session,
            settings=settings,
            provider_key=provider_key,
            redirect_uri_override=payload.redirect_uri,
            client_ip=_resolve_client_ip(request),
        )


@auth_router.post(
    "/oidc/{provider_key}/callback",
    response_model=LoginResponse | MfaLoginChallengeResponse,
    summary="Xác thực phản hồi OIDC Authorization Code + PKCE và cấp phiên hoặc challenge MFA",
    responses={403: {"model": ErrorResponse}},
)
def oidc_callback_endpoint(
    provider_key: OidcProviderKey,
    payload: OidcCallbackRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> LoginResponse | MfaLoginChallengeResponse:
    with session_scope(settings) as session:
        return complete_oidc_callback(
            session,
            settings=settings,
            provider_key=provider_key,
            state=payload.state,
            code=payload.code,
            client_ip=_resolve_client_ip(request),
            user_agent=request.headers.get("user-agent"),
        )


@auth_router.get(
    "/me",
    response_model=AuthUserPublic,
    summary="Lấy thông tin người dùng hiện tại từ phiên Bearer hợp lệ",
)
def get_me(
    current_user: Annotated[AuthUserPublic, Depends(get_current_user)],
) -> AuthUserPublic:
    """Return authenticated user profile (permitted when must_change_password is true)."""
    return current_user


@auth_router.post(
    "/logout",
    response_model=LogoutResponse,
    summary="Đăng xuất và thu hồi phiên hiện tại trong PostgreSQL",
)
def logout(
    token: Annotated[str, Depends(extract_bearer_token)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> LogoutResponse:
    """Revoke the active Bearer session row in PostgreSQL."""
    with session_scope(settings) as session:
        revoke_session(session, raw_token=token)
    return LogoutResponse(success=True)


@auth_router.post(
    "/change-password",
    response_model=LoginResponse,
    summary="Đổi mật khẩu, thu hồi mọi phiên cũ và cấp phiên mới",
)
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    token: Annotated[str, Depends(extract_bearer_token)],
    settings: Annotated[Settings, Depends(get_settings)],
    rate_limiter: Annotated[LocalLoginRateLimiter, Depends(get_login_rate_limiter)],
) -> LoginResponse:
    """Verify current password, rotate to new Argon2id hash, revoke all prior sessions, and issue one new token."""
    client_ip = _resolve_client_ip(request)
    auth_ns = settings.sales_default_namespace.strip() or "default_retail"
    with session_scope(settings) as session:
        current_user, _ = verify_bearer_token(session, raw_token=token)
        rl_key = f"cpw:{current_user.username}"
        rate_limiter.check_allowed(rl_key, client_ip)
        try:
            updated_user, new_token, expires_at = change_user_password(
                session,
                user_id=current_user.id,
                current_password=payload.current_password,
                new_password=payload.new_password,
                client_ip=client_ip,
            )
        except InvalidCredentialsError:
            rate_limiter.record_failure(rl_key, client_ip)
            raise
        rate_limiter.clear_key(rl_key, client_ip)
        record_central_audit_event_safe(
            session,
            source_namespace=auth_ns,
            event_domain="AUTH",
            event_action="PASSWORD_CHANGED",
            severity="WARNING",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            target_type="AUTH_USER",
            target_id=current_user.username,
            outcome="SUCCEEDED",
            client_ip=client_ip,
            summary_vi=f"Tài khoản {current_user.username} đã đổi mật khẩu và thu hồi phiên cũ.",
        )
        session.commit()
    return LoginResponse(
        access_token=new_token,
        token_type="bearer",
        expires_at=expires_at,
        user=updated_user,
    )


_SESSION_ID_PATTERN = r"^ses_[0-9a-f]{16,32}$"


@auth_router.get(
    "/sessions",
    response_model=AuthSessionListResponse,
    summary="Danh sách phiên đăng nhập đang hoạt động của người dùng hiện tại",
)
def get_own_sessions(
    _: Annotated[AuthUserPublic, Depends(require_business_user)],
    token: Annotated[str, Depends(extract_bearer_token)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthSessionListResponse:
    """Return active non-expired sessions owned by the caller without leaking token hashes."""
    token_hash = hash_session_token(token)
    with session_scope(settings) as session:
        current_user, _ = verify_bearer_token(session, raw_token=token)
        return list_user_sessions(
            session,
            user_id=current_user.id,
            current_token_hash=token_hash,
        )


@auth_router.post(
    "/sessions/{session_id}/revoke",
    response_model=RevokeSessionsResponse,
    summary="Thu hồi một phiên đăng nhập thuộc sở hữu của người dùng hiện tại",
    responses={404: {"model": ErrorResponse}},
)
def revoke_own_session_endpoint(
    session_id: Annotated[str, FastApiPath(pattern=_SESSION_ID_PATTERN)],
    _: Annotated[AuthUserPublic, Depends(require_business_user)],
    token: Annotated[str, Depends(extract_bearer_token)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> RevokeSessionsResponse:
    """Revoke one active session belonging strictly to the authenticated caller."""
    token_hash = hash_session_token(token)
    with session_scope(settings) as session:
        current_user, _ = verify_bearer_token(session, raw_token=token)
        return revoke_own_session(
            session,
            user_id=current_user.id,
            session_public_id=session_id,
            current_token_hash=token_hash,
        )


@auth_router.get(
    "/users",
    response_model=AuthUserListResponse,
    summary="Danh sách tài khoản thành viên theo vai trò, trạng thái và chi nhánh (chỉ quản trị viên)",
    responses={403: {"model": ErrorResponse}},
)
def get_users_directory(
    _: Annotated[AuthUserPublic, Depends(require_admin_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    q: Annotated[str | None, Query(max_length=100)] = None,
    role: UserRole | None = None,
    is_active: bool | None = None,
    location_id: Annotated[str | None, Query(max_length=32)] = None,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> AuthUserListResponse:
    """List accounts with search/filter/branch filter/pagination for admin user management."""
    profile = resolve_sales_source_profile(settings, None)
    with session_scope(settings) as session:
        return list_users(
            session,
            q=q,
            role=role,
            is_active=is_active,
            location_id=location_id,
            source_namespace=profile.source_namespace,
            page=page,
            page_size=page_size,
        )


@auth_router.post(
    "/users",
    response_model=AuthUserSummary,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo tài khoản thành viên mới kèm gán chi nhánh trong 1 bước (chỉ quản trị viên)",
    responses={403: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
def create_user_endpoint(
    payload: CreateUserRequest,
    admin_user: Annotated[AuthUserPublic, Depends(require_admin_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthUserSummary:
    """Provision a member account + branch memberships atomically with must_change_password=True."""
    profile = resolve_sales_source_profile(settings, None)
    auth_ns = profile.source_namespace
    with session_scope(settings) as session:
        created = create_member_user(
            session,
            username=payload.username,
            display_name=payload.display_name,
            role=payload.role,
            temporary_password=payload.temporary_password,
            location_access_mode=payload.location_access_mode,
            location_ids=payload.location_ids,
            source_namespace=auth_ns,
            actor_user_id=admin_user.id,
        )
        record_central_audit_event_safe(
            session,
            source_namespace=auth_ns,
            event_domain="ACCESS_CONTROL",
            event_action="USER_CREATED",
            severity="WARNING",
            actor_user_id=admin_user.id,
            actor_username=admin_user.username,
            actor_role=admin_user.role,
            target_type="AUTH_USER",
            target_id=created.username,
            outcome="SUCCEEDED",
            summary_vi=f"Tạo tài khoản mới {created.username} với vai trò {created.role}.",
            details={
                "created_role": created.role,
                "location_access_mode": created.location_access_mode,
                "assigned_location_ids": [loc.location_id for loc in created.assigned_locations],
            },
        )
        session.commit()
        return created


@auth_router.patch(
    "/users/{user_id}",
    response_model=AuthUserSummary,
    summary="Cập nhật tên hiển thị, vai trò, chi nhánh hoặc trạng thái khóa/mở tài khoản (chỉ quản trị viên)",
    responses={
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
def update_user_endpoint(
    user_id: Annotated[int, FastApiPath(ge=1)],
    payload: UpdateUserRequest,
    admin_user: Annotated[AuthUserPublic, Depends(require_admin_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthUserSummary:
    """Update a user account and branch scope atomically, revoking sessions on scope change."""
    profile = resolve_sales_source_profile(settings, None)
    auth_ns = profile.source_namespace
    with session_scope(settings) as session:
        updated = update_member_user(
            session,
            target_user_id=user_id,
            display_name=payload.display_name,
            role=payload.role,
            is_active=payload.is_active,
            location_access_mode=payload.location_access_mode,
            location_ids=payload.location_ids,
            source_namespace=auth_ns,
            actor_user_id=admin_user.id,
        )
        record_central_audit_event_safe(
            session,
            source_namespace=auth_ns,
            event_domain="ACCESS_CONTROL",
            event_action="USER_UPDATED",
            severity="WARNING",
            actor_user_id=admin_user.id,
            actor_username=admin_user.username,
            actor_role=admin_user.role,
            target_type="AUTH_USER",
            target_id=updated.username,
            outcome="SUCCEEDED",
            summary_vi=(
                f"Cập nhật tài khoản {updated.username} "
                f"(vai trò {updated.role}, hoạt động={updated.is_active}, "
                f"phạm vi={updated.location_access_mode})."
            ),
            details={
                "role": updated.role,
                "is_active": updated.is_active,
                "location_access_mode": updated.location_access_mode,
                "assigned_location_ids": [loc.location_id for loc in updated.assigned_locations],
            },
        )
        session.commit()
        return updated


@auth_router.delete(
    "/users/{user_id}",
    response_model=DeletedUserResponse,
    summary="Xóa tài khoản thành viên, giữ nguyên lịch sử đã ghi (chỉ quản trị viên)",
    responses={
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
def delete_user_endpoint(
    user_id: Annotated[int, FastApiPath(ge=1)],
    admin_user: Annotated[AuthUserPublic, Depends(require_admin_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DeletedUserResponse:
    """Delete an account: signed out everywhere, gone from every list, its username free again."""
    profile = resolve_sales_source_profile(settings, None)
    with session_scope(settings) as session:
        username = delete_member_user(session, target_user_id=user_id, actor_user_id=admin_user.id)
        record_central_audit_event_safe(
            session,
            source_namespace=profile.source_namespace,
            event_domain="ACCESS_CONTROL",
            event_action="USER_DELETED",
            severity="WARNING",
            actor_user_id=admin_user.id,
            actor_username=admin_user.username,
            actor_role=admin_user.role,
            target_type="AUTH_USER",
            target_id=username,
            outcome="SUCCEEDED",
            summary_vi=f"Xóa tài khoản {username}.",
            details={"user_id": user_id},
        )
        session.commit()
    return DeletedUserResponse(user_id=user_id, username=username)


@auth_router.post(
    "/users/{user_id}/revoke-sessions",
    response_model=RevokeSessionsResponse,
    summary="Thu hồi toàn bộ phiên đăng nhập của một thành viên (chỉ quản trị viên)",
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
def admin_revoke_user_sessions_endpoint(
    user_id: Annotated[int, FastApiPath(ge=1)],
    admin_user: Annotated[AuthUserPublic, Depends(require_admin_business_user)],
    token: Annotated[str, Depends(extract_bearer_token)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> RevokeSessionsResponse:
    """Revoke every active session belonging to the specified user."""
    token_hash = hash_session_token(token)
    auth_ns = settings.sales_default_namespace.strip() or "default_retail"
    with session_scope(settings) as session:
        res = revoke_all_user_sessions(
            session,
            target_user_id=user_id,
            current_token_hash=token_hash,
        )
        record_central_audit_event_safe(
            session,
            source_namespace=auth_ns,
            event_domain="AUTH",
            event_action="ADMIN_REVOKED_USER_SESSIONS",
            severity="WARNING",
            actor_user_id=admin_user.id,
            actor_username=admin_user.username,
            actor_role=admin_user.role,
            target_type="AUTH_USER",
            target_id=str(user_id),
            outcome="SUCCEEDED",
            summary_vi=f"Quản trị viên thu hồi {res.revoked_count} phiên đăng nhập của thành viên #{user_id}.",
            details={"revoked_count": res.revoked_count},
        )
        session.commit()
        return res
