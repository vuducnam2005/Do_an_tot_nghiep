"""FastAPI router for /api/v1/identity/* (self-profile, MFA, device sessions, SSO links, access grants, ABAC) (IDENTITY-68)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Path as FastApiPath, Request, Response, UploadFile, status

from app.core.config import Settings, get_settings
from app.core.errors import AppServiceError, ErrorResponse
from app.db.session import session_scope
from app.modules.auth.dependencies import (
    extract_bearer_token,
    get_current_user,
    require_admin_business_user,
    require_business_user,
)
from app.modules.auth.schemas import AuthUserPublic, LoginResponse
from app.modules.auth.service import hash_session_token, sanitize_client_ip
from app.modules.identity.abac import evaluate_abac_access
from app.modules.identity.avatars import (
    MAX_AVATAR_BYTES,
    delete_own_avatar,
    read_own_avatar,
    upload_own_avatar,
)
from app.modules.identity.oidc_service import (
    link_user_sso_subject_admin,
    unlink_own_sso_link,
    upsert_oidc_provider_config,
)
from app.modules.identity.schemas import (
    AbacEvaluateRequest,
    AbacEvaluateResponse,
    AbacPolicyItem,
    AccessRequestItem,
    AdminCreateSsoLinkRequest,
    AdminRecoveryHandoffResponse,
    CreateAbacPolicyRequest,
    CreateAccessRequestPayload,
    DecideAccessRequestPayload,
    DecideRegistrationRequest,
    IdentityAdminWorkspaceResponse,
    IdentityMeWorkspaceResponse,
    IdentityOidcProviderPublic,
    IdentitySecurityPolicyPublic,
    IdentitySsoLinkPublic,
    IdentityUserProfilePublic,
    MfaDisableRequest,
    MfaDisableResponse,
    MfaEnrollConfirmRequest,
    MfaEnrollConfirmResponse,
    MfaEnrollStartResponse,
    MfaVerifyLoginRequest,
    OidcProviderKey,
    RegistrationRequestItem,
    RevokeAccessRequestPayload,
    UpdateAbacPolicyRequest,
    UpdateIdentitySecurityPolicyRequest,
    UpdateSelfProfileRequest,
    UpsertOidcProviderRequest,
)
from app.modules.identity.service import (
    admin_issue_recovery_handoff,
    confirm_mfa_enrollment,
    create_abac_policy,
    create_access_request,
    decide_access_request,
    decide_registration_request,
    disable_mfa,
    get_admin_workspace,
    get_me_workspace,
    revoke_access_request,
    start_mfa_enrollment,
    update_abac_policy,
    update_security_policy,
    update_self_profile,
    verify_mfa_login_challenge,
)

identity_router = APIRouter(
    prefix="/api/v1/identity",
    tags=["Identity, MFA, SSO & ABAC"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)

_NO_STORE = {"Cache-Control": "private, no-store"}
_ID_RE = r"^[a-z]{3,4}_[0-9a-f]{12,32}$"


def _client_ip(request: Request) -> str:
    if request.client and request.client.host:
        return sanitize_client_ip(request.client.host) or "unknown"
    return "unknown"


@identity_router.get(
    "/me/workspace",
    response_model=IdentityMeWorkspaceResponse,
    summary="Không gian hồ sơ cá nhân, MFA, liên kết SSO, phiên thiết bị và yêu cầu quyền",
)
def get_me_workspace_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    token: Annotated[str, Depends(extract_bearer_token)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> IdentityMeWorkspaceResponse:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return get_me_workspace(
            session,
            current_user=current_user,
            current_token_hash=hash_session_token(token),
        )


@identity_router.patch(
    "/me/profile",
    response_model=IdentityUserProfilePublic,
    summary="Tự chỉnh sửa hồ sơ cá nhân (không nâng quyền hoặc đổi vai trò)",
)
def update_me_profile_endpoint(
    payload: UpdateSelfProfileRequest,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> IdentityUserProfilePublic:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return update_self_profile(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@identity_router.get(
    "/me/avatar",
    summary="Tải ảnh đại diện của chính người dùng đang đăng nhập",
    responses={
        200: {"content": {"image/webp": {}, "image/jpeg": {}, "image/png": {}}},
        404: {"model": ErrorResponse},
    },
)
def get_me_avatar_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(get_current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    with session_scope(settings) as session:
        raw_bytes, mime_type = read_own_avatar(
            session,
            settings=settings,
            current_user=current_user,
        )
    return Response(
        content=raw_bytes,
        media_type=mime_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )


@identity_router.post(
    "/me/avatar",
    response_model=IdentityUserProfilePublic,
    summary="Tải lên ảnh đại diện mới (kiểm tra định dạng thực tế, tối đa 2 MB, tự xóa siêu dữ liệu EXIF)",
    responses={413: {"model": ErrorResponse}, 415: {"model": ErrorResponse}},
)
def upload_me_avatar_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    file: UploadFile = File(...),
) -> IdentityUserProfilePublic:
    response.headers.update(_NO_STORE)
    raw_bytes = file.file.read(MAX_AVATAR_BYTES + 1)
    with session_scope(settings) as session:
        return upload_own_avatar(
            session,
            settings=settings,
            current_user=current_user,
            raw_bytes=raw_bytes,
        )


@identity_router.delete(
    "/me/avatar",
    response_model=IdentityUserProfilePublic,
    summary="Gỡ ảnh đại diện cá nhân hiện tại",
)
def delete_me_avatar_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> IdentityUserProfilePublic:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return delete_own_avatar(
            session,
            settings=settings,
            current_user=current_user,
        )


@identity_router.post(
    "/mfa/enroll/start",
    response_model=MfaEnrollStartResponse,
    summary="Khởi tạo thiết lập xác thực hai bước (TOTP) cho tài khoản hiện tại",
)
def mfa_enroll_start_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MfaEnrollStartResponse:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return start_mfa_enrollment(session, settings=settings, current_user=current_user)


@identity_router.post(
    "/mfa/enroll/confirm",
    response_model=MfaEnrollConfirmResponse,
    summary="Xác nhận mã TOTP đầu tiên, kích hoạt MFA và nhận 8 mã dự phòng dùng một lần",
)
def mfa_enroll_confirm_endpoint(
    payload: MfaEnrollConfirmRequest,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    token: Annotated[str, Depends(extract_bearer_token)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MfaEnrollConfirmResponse:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return confirm_mfa_enrollment(
            session,
            settings=settings,
            current_user=current_user,
            code=payload.code,
            factor_label=payload.factor_label,
            raw_token=token,
        )


@identity_router.post(
    "/mfa/disable",
    response_model=MfaDisableResponse,
    summary="Tắt xác thực hai bước (kiểm tra mật khẩu hiện tại, mã TOTP và chính sách tổ chức)",
)
def mfa_disable_endpoint(
    payload: MfaDisableRequest,
    request: Request,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MfaDisableResponse:
    from app.modules.auth.rate_limiter import get_login_rate_limiter
    from app.modules.auth.router import _resolve_client_ip
    from app.core.errors import InvalidCredentialsError

    response.headers.update(_NO_STORE)
    rl = get_login_rate_limiter()
    client_ip = _resolve_client_ip(request)
    rl_key = f"mfa_off:{current_user.username}"
    rl.check_allowed(rl_key, client_ip)
    try:
        with session_scope(settings) as session:
            res = disable_mfa(
                session,
                settings=settings,
                current_user=current_user,
                current_password=payload.current_password,
                code=payload.code,
            )
    except (InvalidCredentialsError, AppServiceError) as exc:
        if getattr(exc, "status_code", 0) in (401, 403):
            rl.record_failure(rl_key, client_ip)
        raise
    rl.clear_key(rl_key, client_ip)
    return res


@identity_router.post(
    "/mfa/verify-login",
    response_model=LoginResponse,
    summary="Hoàn tất bước 2 xác thực hai bước bằng TOTP hoặc mã dự phòng dùng một lần",
)
def mfa_verify_login_endpoint(
    payload: MfaVerifyLoginRequest,
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> LoginResponse:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return verify_mfa_login_challenge(
            session,
            settings=settings,
            challenge_token=payload.challenge_token,
            code=payload.code,
            client_ip=_client_ip(request),
            user_agent=request.headers.get("user-agent"),
        )


@identity_router.delete(
    "/oidc/links/{provider_key}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Gỡ liên kết đăng nhập Google/Microsoft khỏi tài khoản cá nhân",
)
def unlink_sso_endpoint(
    provider_key: OidcProviderKey,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    with session_scope(settings) as session:
        unlink_own_sso_link(
            session,
            settings=settings,
            current_user=current_user,
            provider_key=provider_key,
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT, headers=_NO_STORE)


@identity_router.post(
    "/access-requests",
    response_model=AccessRequestItem,
    status_code=status.HTTP_201_CREATED,
    summary="Gửi yêu cầu cấp/mở rộng vai trò hoặc phạm vi chi nhánh chờ quản trị viên phê duyệt",
)
def create_access_request_endpoint(
    payload: CreateAccessRequestPayload,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AccessRequestItem:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return create_access_request(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@identity_router.post(
    "/access-requests/{request_id}/decide",
    response_model=AccessRequestItem,
    summary="Phê duyệt hoặc từ chối yêu cầu cấp quyền (chỉ quản trị viên, chặn tự duyệt và nâng cấp admin)",
)
def decide_access_request_endpoint(
    request_id: Annotated[str, FastApiPath(pattern=_ID_RE)],
    payload: DecideAccessRequestPayload,
    response: Response,
    admin_user: Annotated[AuthUserPublic, Depends(require_admin_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AccessRequestItem:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return decide_access_request(
            session,
            settings=settings,
            admin_user=admin_user,
            request_id=request_id,
            payload=payload,
        )


@identity_router.post(
    "/access-requests/{request_id}/revoke",
    response_model=AccessRequestItem,
    summary="Thu hồi quyền đã cấp và hủy phiên hoạt động của người dùng tương ứng",
)
def revoke_access_request_endpoint(
    request_id: Annotated[str, FastApiPath(pattern=_ID_RE)],
    payload: RevokeAccessRequestPayload,
    response: Response,
    admin_user: Annotated[AuthUserPublic, Depends(require_admin_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AccessRequestItem:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return revoke_access_request(
            session,
            settings=settings,
            admin_user=admin_user,
            request_id=request_id,
            payload=payload,
        )


@identity_router.get(
    "/admin/workspace",
    response_model=IdentityAdminWorkspaceResponse,
    summary="Bảng quản trị chính sách bảo mật, OIDC, đăng ký tự phục vụ, cấp quyền và ABAC",
)
def admin_workspace_endpoint(
    response: Response,
    _: Annotated[AuthUserPublic, Depends(require_admin_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> IdentityAdminWorkspaceResponse:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return get_admin_workspace(session, settings=settings)


@identity_router.put(
    "/admin/policy",
    response_model=IdentitySecurityPolicyPublic,
    summary="Cập nhật chính sách bảo mật đăng ký, khôi phục, phiên đồng thời và MFA tổ chức",
)
def update_policy_endpoint(
    payload: UpdateIdentitySecurityPolicyRequest,
    response: Response,
    admin_user: Annotated[AuthUserPublic, Depends(require_admin_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> IdentitySecurityPolicyPublic:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return update_security_policy(
            session,
            settings=settings,
            admin_user=admin_user,
            payload=payload,
        )


@identity_router.post(
    "/admin/registrations/{request_id}/decide",
    response_model=RegistrationRequestItem,
    summary="Phê duyệt hoặc từ chối đơn tự đăng ký tài khoản (chỉ tạo tài khoản phi quản trị)",
)
def decide_registration_endpoint(
    request_id: Annotated[str, FastApiPath(pattern=_ID_RE)],
    payload: DecideRegistrationRequest,
    response: Response,
    admin_user: Annotated[AuthUserPublic, Depends(require_admin_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> RegistrationRequestItem:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return decide_registration_request(
            session,
            settings=settings,
            admin_user=admin_user,
            request_id=request_id,
            payload=payload,
        )


@identity_router.post(
    "/admin/users/{user_id}/recovery-handoff",
    response_model=AdminRecoveryHandoffResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Cấp mã khôi phục mật khẩu dùng một lần có kiểm soát cho thành viên",
)
def admin_recovery_handoff_endpoint(
    user_id: Annotated[int, FastApiPath(ge=1)],
    response: Response,
    admin_user: Annotated[AuthUserPublic, Depends(require_admin_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AdminRecoveryHandoffResponse:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return admin_issue_recovery_handoff(
            session,
            settings=settings,
            admin_user=admin_user,
            target_user_id=user_id,
        )


@identity_router.put(
    "/admin/oidc/providers/{provider_key}",
    response_model=IdentityOidcProviderPublic,
    summary="Cấu hình nhà cung cấp đăng nhập liên kết Google hoặc Microsoft (Client Secret được mã hóa)",
)
def upsert_oidc_provider_endpoint(
    provider_key: OidcProviderKey,
    payload: UpsertOidcProviderRequest,
    response: Response,
    admin_user: Annotated[AuthUserPublic, Depends(require_admin_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> IdentityOidcProviderPublic:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return upsert_oidc_provider_config(
            session,
            settings=settings,
            admin_user=admin_user,
            provider_key=provider_key,
            payload=payload,
        )


@identity_router.post(
    "/admin/oidc/links",
    response_model=IdentitySsoLinkPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Gắn liên kết định danh OIDC cho thành viên theo phân quyền quản trị",
)
def admin_create_sso_link_endpoint(
    payload: AdminCreateSsoLinkRequest,
    response: Response,
    admin_user: Annotated[AuthUserPublic, Depends(require_admin_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> IdentitySsoLinkPublic:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return link_user_sso_subject_admin(
            session,
            settings=settings,
            admin_user=admin_user,
            target_user_id=payload.user_id,
            provider_key=payload.provider_key,
            subject_id=payload.subject_id,
            external_email=payload.external_email,
        )


@identity_router.post(
    "/admin/abac/policies",
    response_model=AbacPolicyItem,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo mới quy tắc kiểm soát truy cập theo thuộc tính (ABAC)",
)
def create_abac_endpoint(
    payload: CreateAbacPolicyRequest,
    response: Response,
    admin_user: Annotated[AuthUserPublic, Depends(require_admin_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AbacPolicyItem:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return create_abac_policy(
            session,
            settings=settings,
            admin_user=admin_user,
            payload=payload,
        )


@identity_router.patch(
    "/admin/abac/policies/{policy_id}",
    response_model=AbacPolicyItem,
    summary="Bật/tắt hoặc cập nhật quy tắc kiểm soát truy cập theo thuộc tính (ABAC)",
)
def update_abac_endpoint(
    policy_id: Annotated[str, FastApiPath(pattern=_ID_RE)],
    payload: UpdateAbacPolicyRequest,
    response: Response,
    admin_user: Annotated[AuthUserPublic, Depends(require_admin_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AbacPolicyItem:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return update_abac_policy(
            session,
            settings=settings,
            admin_user=admin_user,
            policy_id=policy_id,
            payload=payload,
        )


@identity_router.post(
    "/admin/abac/evaluate",
    response_model=AbacEvaluateResponse,
    summary="Mô phỏng và kiểm định kết quả đánh giá quy tắc ABAC theo vai trò/MFA/giờ/phạm vi",
)
def evaluate_abac_endpoint(
    payload: AbacEvaluateRequest,
    response: Response,
    _: Annotated[AuthUserPublic, Depends(require_admin_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AbacEvaluateResponse:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return evaluate_abac_access(
            session,
            role=payload.role,
            location_access_mode=payload.location_access_mode,
            mfa_verified=payload.mfa_verified,
            resource_domain=payload.resource_domain,
            action_scope=payload.action_scope,
            evaluate_hour_utc7=payload.evaluate_hour_utc7,
        )
