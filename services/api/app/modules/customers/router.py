"""FastAPI /api/v1/customers router with strict RBAC, ORG-45 branch isolation, and no-store privacy headers (CUSTOMER-38)."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path as FastApiPath, Query, Request, Response, status
from pydantic import BeforeValidator

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.db.session import session_scope
from app.modules.auth.dependencies import extract_optional_bearer_token, require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.auth.service import hash_session_token
from app.modules.identity.abac import enforce_abac_access
from app.modules.customers.schemas import (
    _coerce_window_days,
    CreateCustomerProfileRequest,
    CustomerAnalyticsWorkspaceResponse,
    CustomerDetailResponse,
    CustomerDirectoryResponse,
    CustomerImportLinksResponse,
    CustomerOverviewSummaryResponse,
    CustomerPrivacyActionRequest,
    CustomerPrivacyPolicyPublic,
    CustomerRetentionRunResponse,
    ImportCustomerOrderLinksRequest,
    RfmWindowDays,
    RunCustomerRetentionRequest,
    UpdateCustomerPrivacyPolicyRequest,
    UpdateCustomerProfileRequest,
)
from app.modules.customers.service import (
    apply_customer_privacy_action,
    create_customer_profile,
    get_customer_analytics_workspace,
    get_customer_detail,
    get_customer_overview_summary,
    import_customer_order_links_csv,
    list_customers_directory,
    run_customer_retention_purge,
    update_customer_privacy_policy,
    update_customer_profile,
)
from app.modules.products.parser import MAX_PRODUCT_JSON_COMMAND_BYTES
from app.modules.products.router import _read_bounded_json

_CUSTOMER_ID_PATTERN = r"^cust_[0-9a-f]{16,24}$"
MAX_CUSTOMER_IMPORT_JSON_BYTES = 2_000_000

_require_customers_view = require_permission("customers:view")
_require_customers_manage = require_permission("customers:manage")
_require_customers_privacy_admin = require_permission("customers:privacy_admin")
_require_sales_import = require_permission("sales:import")

customers_router = APIRouter(
    prefix="/api/v1/customers",
    tags=["Customer Analytics, RFM, Cohort & Privacy"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


def _set_no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"


@customers_router.get(
    "/workspace",
    response_model=CustomerAnalyticsWorkspaceResponse,
    summary="Không gian phân tích khách hàng: độ phủ định danh vs ẩn danh, RFM, Cohort, hành trình và chính sách bảo lưu",
)
def get_workspace_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_customers_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    window_days: Annotated[
        RfmWindowDays | None,
        BeforeValidator(_coerce_window_days),
        Query(description="Cửa sổ quan sát RFM (90, 180, 365 hoặc 730 ngày)."),
    ] = None,
    as_of_date: date | None = Query(default=None),
    location_id: str | None = Query(default=None, max_length=40),
) -> CustomerAnalyticsWorkspaceResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        return get_customer_analytics_workspace(
            session,
            settings=settings,
            current_user=current_user,
            window_days=window_days,
            as_of_date=as_of_date,
            location_id=location_id,
        )


@customers_router.get(
    "/overview-summary",
    response_model=CustomerOverviewSummaryResponse,
    summary="Tóm tắt độ phủ khách hàng định danh, tỷ lệ mua lặp lại và nhóm sức mua cho màn hình Tổng quan",
)
def get_overview_summary_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_customers_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    window_days: Annotated[
        RfmWindowDays | None,
        BeforeValidator(_coerce_window_days),
        Query(description="Cửa sổ quan sát (90, 180, 365 hoặc 730 ngày)."),
    ] = None,
    as_of_date: date | None = Query(default=None),
    location_id: str | None = Query(default=None, max_length=40),
) -> CustomerOverviewSummaryResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        return get_customer_overview_summary(
            session,
            settings=settings,
            current_user=current_user,
            window_days=window_days,
            as_of_date=as_of_date,
            location_id=location_id,
        )


@customers_router.get(
    "",
    response_model=CustomerDirectoryResponse,
    summary="Danh bạ hồ sơ khách hàng có che giấu thông tin cá nhân theo vai trò và phạm vi chi nhánh",
)
def list_customers_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_customers_view)],
    token: Annotated[str | None, Depends(extract_optional_bearer_token)],
    settings: Annotated[Settings, Depends(get_settings)],
    window_days: Annotated[
        RfmWindowDays | None,
        BeforeValidator(_coerce_window_days),
        Query(description="Cửa sổ quan sát (90, 180, 365 hoặc 730 ngày)."),
    ] = None,
    as_of_date: date | None = Query(default=None),
    location_id: str | None = Query(default=None, max_length=40),
    segment: str | None = Query(default=None, max_length=40),
    privacy_status: str | None = Query(default=None, max_length=32),
    q: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1, le=5000),
    page_size: int = Query(default=20, ge=1, le=100),
) -> CustomerDirectoryResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        return list_customers_directory(
            session,
            settings=settings,
            current_user=current_user,
            window_days=window_days,
            as_of_date=as_of_date,
            location_id=location_id,
            segment_filter=segment,
            privacy_status_filter=privacy_status,
            search_q=q,
            page=page,
            page_size=page_size,
            token_hash=hash_session_token(token) if token else None,
        )


@customers_router.post(
    "",
    response_model=CustomerDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Đăng ký mới hồ sơ khách hàng tùy chọn kèm trạng thái đồng thuận",
)
async def create_customer_endpoint(
    request: Request,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_customers_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CustomerDetailResponse:
    _set_no_store(response)
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=CreateCustomerProfileRequest,
    )
    with session_scope(settings) as session:
        return create_customer_profile(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@customers_router.get(
    "/{customer_id}",
    response_model=CustomerDetailResponse,
    summary="Chi tiết hồ sơ khách hàng, lịch sử mua hàng, phiếu trả hàng và nhật ký quyền riêng tư",
)
def get_customer_detail_endpoint(
    response: Response,
    customer_id: Annotated[str, FastApiPath(pattern=_CUSTOMER_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_customers_view)],
    token: Annotated[str | None, Depends(extract_optional_bearer_token)],
    settings: Annotated[Settings, Depends(get_settings)],
    reveal_pii: bool = Query(default=False),
    window_days: Annotated[
        RfmWindowDays | None,
        BeforeValidator(_coerce_window_days),
        Query(),
    ] = None,
    as_of_date: date | None = Query(default=None),
) -> CustomerDetailResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        if reveal_pii:
            enforce_abac_access(
                session,
                settings=settings,
                current_user=current_user,
                resource_domain="SENSITIVE_PII",
                action_scope="READ",
                token_hash=hash_session_token(token) if token else None,
            )
        return get_customer_detail(
            session,
            settings=settings,
            current_user=current_user,
            customer_public_id=customer_id,
            reveal_pii=reveal_pii,
            window_days=window_days,
            as_of_date=as_of_date,
            token_hash=hash_session_token(token) if token else None,
        )


@customers_router.patch(
    "/{customer_id}",
    response_model=CustomerDetailResponse,
    summary="Cập nhật thông tin hồ sơ khách hàng (từ chối nếu hồ sơ đã ẩn danh vĩnh viễn)",
)
async def update_customer_endpoint(
    request: Request,
    response: Response,
    customer_id: Annotated[str, FastApiPath(pattern=_CUSTOMER_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_customers_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CustomerDetailResponse:
    _set_no_store(response)
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=UpdateCustomerProfileRequest,
    )
    with session_scope(settings) as session:
        return update_customer_profile(
            session,
            settings=settings,
            current_user=current_user,
            customer_public_id=customer_id,
            payload=payload,
        )


@customers_router.post(
    "/{customer_id}/privacy-actions",
    response_model=CustomerDetailResponse,
    summary="Thực hiện quyền từ chối phân tích (Opt-out), đăng ký lại (Opt-in) hoặc xóa ẩn danh thông tin cá nhân",
)
async def apply_privacy_action_endpoint(
    request: Request,
    response: Response,
    customer_id: Annotated[str, FastApiPath(pattern=_CUSTOMER_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_customers_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CustomerDetailResponse:
    _set_no_store(response)
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=CustomerPrivacyActionRequest,
    )
    with session_scope(settings) as session:
        return apply_customer_privacy_action(
            session,
            settings=settings,
            current_user=current_user,
            customer_public_id=customer_id,
            payload=payload,
        )


@customers_router.put(
    "/privacy-policy",
    response_model=CustomerPrivacyPolicyPublic,
    summary="Cập nhật chính sách thời hạn bảo lưu thông tin cá nhân, mặc định che giấu và cửa sổ phân nhóm",
)
async def update_privacy_policy_endpoint(
    request: Request,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_customers_privacy_admin)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CustomerPrivacyPolicyPublic:
    _set_no_store(response)
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=UpdateCustomerPrivacyPolicyRequest,
    )
    with session_scope(settings) as session:
        return update_customer_privacy_policy(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@customers_router.post(
    "/privacy-policy/run-retention",
    response_model=CustomerRetentionRunResponse,
    summary="Xem trước hoặc thực thi ẩn danh hóa các hồ sơ quá thời hạn bảo lưu",
)
async def run_retention_endpoint(
    request: Request,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_customers_privacy_admin)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CustomerRetentionRunResponse:
    _set_no_store(response)
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=RunCustomerRetentionRequest,
    )
    with session_scope(settings) as session:
        return run_customer_retention_purge(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@customers_router.post(
    "/imports/links",
    response_model=CustomerImportLinksResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Nhập liên kết mã khách hàng – mã đơn hàng tường minh từ tệp CSV nghiên cứu (khóa bảo vệ namespace cũ)",
)
async def import_customer_links_endpoint(
    request: Request,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_customers_manage)],
    _: Annotated[AuthUserPublic, Depends(_require_sales_import)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CustomerImportLinksResponse:
    _set_no_store(response)
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_CUSTOMER_IMPORT_JSON_BYTES,
        model_cls=ImportCustomerOrderLinksRequest,
    )
    with session_scope(settings) as session:
        return import_customer_order_links_csv(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )
