"""FastAPI endpoints for multi-tenant context switching, onboarding, workspaces, quotas, retention, portability & cross-org aggregation (TENANT-69)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from app.core.config import Settings, get_settings
from app.db.session import session_scope
from app.modules.auth.dependencies import (
    require_admin_business_user,
    require_business_user,
)
from app.modules.auth.schemas import AuthUserPublic
from app.modules.auth.service import sanitize_client_ip
from app.modules.tenant.schemas import (
    CreatePortabilityBundleRequest,
    CreateTenantRequest,
    CreateWorkspaceRequest,
    CrossOrgAggregationResponse,
    SwitchTenantContextRequest,
    TenantAdminWorkspaceResponse,
    TenantContextResponse,
    TenantMembershipItem,
    TenantPortabilityBundleItem,
    TenantPublic,
    TenantQuotaPublic,
    TenantRetentionRunRequest,
    TenantRetentionRunResponse,
    TenantWorkspacePublic,
    UpdateTenantQuotaRequest,
    UpdateTenantRequest,
    UpsertTenantMembershipRequest,
)
from app.modules.tenant.service import (
    create_portability_bundle,
    create_tenant_with_workspace,
    create_workspace,
    get_cross_org_aggregation,
    get_portability_bundle_bytes,
    get_tenant_admin_workspace,
    get_tenant_context,
    run_tenant_retention,
    switch_tenant_context,
    update_tenant,
    update_tenant_quota,
    upsert_tenant_membership,
)

tenant_router = APIRouter(
    prefix="/api/v1/tenant",
    tags=["Tenant & Workspace Isolation"],
)

_NO_STORE = {"Cache-Control": "private, no-store"}


@tenant_router.get(
    "/context",
    response_model=TenantContextResponse,
    summary="Lấy ngữ cảnh đơn vị tổ chức, không gian làm việc, hạn mức và mức sử dụng hiện tại",
)
def read_tenant_context(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TenantContextResponse:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        result = get_tenant_context(session, settings=settings, current_user=current_user)
        session.commit()
        return result


@tenant_router.post(
    "/context/switch",
    response_model=TenantContextResponse,
    summary="Chuyển ngữ cảnh làm việc sang đơn vị tổ chức / không gian làm việc được cấp quyền",
)
def switch_active_tenant_context(
    request: Request,
    response: Response,
    payload: SwitchTenantContextRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TenantContextResponse:
    response.headers.update(_NO_STORE)
    client_ip = sanitize_client_ip(request.client.host if request.client else None)
    with session_scope(settings) as session:
        result = switch_tenant_context(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
            client_ip=client_ip,
        )
        session.commit()
        return result


@tenant_router.get(
    "/admin/workspace",
    response_model=TenantAdminWorkspaceResponse,
    summary="Lấy không gian quản trị đơn vị tổ chức, thành viên, hạn mức, gói xuất và nhật ký",
)
def read_tenant_admin_workspace(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TenantAdminWorkspaceResponse:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        result = get_tenant_admin_workspace(session, settings=settings, current_user=current_user)
        session.commit()
        return result


@tenant_router.post(
    "/admin/tenants",
    response_model=TenantContextResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Khởi tạo đơn vị tổ chức mới kèm không gian làm việc mặc định và hạn mức",
)
def create_tenant_endpoint(
    request: Request,
    response: Response,
    payload: CreateTenantRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_admin_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TenantContextResponse:
    response.headers.update(_NO_STORE)
    client_ip = sanitize_client_ip(request.client.host if request.client else None)
    with session_scope(settings) as session:
        result = create_tenant_with_workspace(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
            client_ip=client_ip,
        )
        session.commit()
        return result


@tenant_router.patch(
    "/admin/tenants/{tenant_id}",
    response_model=TenantPublic,
    summary="Cập nhật thông tin, trạng thái hoặc chính sách lưu giữ của đơn vị tổ chức",
)
def update_tenant_endpoint(
    tenant_id: str,
    request: Request,
    response: Response,
    payload: UpdateTenantRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TenantPublic:
    response.headers.update(_NO_STORE)
    client_ip = sanitize_client_ip(request.client.host if request.client else None)
    with session_scope(settings) as session:
        result = update_tenant(
            session,
            current_user=current_user,
            tenant_public_id=tenant_id,
            payload=payload,
            client_ip=client_ip,
        )
        session.commit()
        return result


@tenant_router.post(
    "/admin/tenants/{tenant_id}/workspaces",
    response_model=TenantWorkspacePublic,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo thêm không gian làm việc dưới đơn vị tổ chức (kiểm tra hạn mức)",
)
def create_workspace_endpoint(
    tenant_id: str,
    response: Response,
    payload: CreateWorkspaceRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TenantWorkspacePublic:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        result = create_workspace(
            session,
            settings=settings,
            current_user=current_user,
            tenant_public_id=tenant_id,
            payload=payload,
        )
        session.commit()
        return result


@tenant_router.post(
    "/admin/tenants/{tenant_id}/memberships",
    response_model=TenantMembershipItem,
    summary="Thêm hoặc cập nhật tư cách thành viên và quyền trong đơn vị tổ chức",
)
def upsert_tenant_membership_endpoint(
    tenant_id: str,
    request: Request,
    response: Response,
    payload: UpsertTenantMembershipRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TenantMembershipItem:
    response.headers.update(_NO_STORE)
    client_ip = sanitize_client_ip(request.client.host if request.client else None)
    with session_scope(settings) as session:
        result = upsert_tenant_membership(
            session,
            settings=settings,
            current_user=current_user,
            tenant_public_id=tenant_id,
            payload=payload,
            client_ip=client_ip,
        )
        session.commit()
        return result


@tenant_router.put(
    "/admin/tenants/{tenant_id}/quotas",
    response_model=TenantQuotaPublic,
    summary="Cập nhật hạn mức tài nguyên áp dụng cho đơn vị tổ chức",
)
def update_tenant_quota_endpoint(
    tenant_id: str,
    response: Response,
    payload: UpdateTenantQuotaRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_admin_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TenantQuotaPublic:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        result = update_tenant_quota(
            session,
            current_user=current_user,
            tenant_public_id=tenant_id,
            payload=payload,
        )
        session.commit()
        return result


@tenant_router.post(
    "/admin/tenants/{tenant_id}/retention-run",
    response_model=TenantRetentionRunResponse,
    summary="Chạy thử hoặc thực thi chính sách lưu giữ dữ liệu theo từng đơn vị tổ chức",
)
def run_tenant_retention_endpoint(
    tenant_id: str,
    response: Response,
    payload: TenantRetentionRunRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TenantRetentionRunResponse:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        result = run_tenant_retention(
            session,
            settings=settings,
            current_user=current_user,
            tenant_public_id=tenant_id,
            payload=payload,
        )
        session.commit()
        return result


@tenant_router.post(
    "/admin/tenants/{tenant_id}/export-portability",
    response_model=TenantPortabilityBundleItem,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo gói xuất chuyển đổi dữ liệu riêng cho đơn vị tổ chức (loại bỏ bí mật + SHA-256)",
)
def create_portability_bundle_endpoint(
    tenant_id: str,
    request: Request,
    response: Response,
    payload: CreatePortabilityBundleRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TenantPortabilityBundleItem:
    response.headers.update(_NO_STORE)
    client_ip = sanitize_client_ip(request.client.host if request.client else None)
    with session_scope(settings) as session:
        result = create_portability_bundle(
            session,
            settings=settings,
            current_user=current_user,
            tenant_public_id=tenant_id,
            payload=payload,
            client_ip=client_ip,
        )
        session.commit()
        return result


@tenant_router.get(
    "/admin/tenants/{tenant_id}/portability/{bundle_id}/download",
    summary="Tải xuống tệp ZIP gói xuất dữ liệu chuyển đổi thuộc đơn vị tổ chức",
)
def download_portability_bundle_endpoint(
    tenant_id: str,
    bundle_id: str,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    with session_scope(settings) as session:
        raw_bytes, filename, sha256_hex = get_portability_bundle_bytes(
            session,
            settings=settings,
            current_user=current_user,
            tenant_public_id=tenant_id,
            bundle_public_id=bundle_id,
        )
    return Response(
        content=raw_bytes,
        media_type="application/zip",
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-SHA256": sha256_hex,
        },
    )


@tenant_router.get(
    "/cross-org/summary",
    response_model=CrossOrgAggregationResponse,
    summary="Tổng hợp chỉ số vận hành liên đơn vị tổ chức (chỉ mở khi được cấp quyền tường minh)",
)
def read_cross_org_summary(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CrossOrgAggregationResponse:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        result = get_cross_org_aggregation(
            session,
            settings=settings,
            current_user=current_user,
        )
        session.commit()
        return result
