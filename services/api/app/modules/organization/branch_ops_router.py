"""FastAPI router for branch-specific operational workflows (/api/v1/branch-ops/*, V5-P3)."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path as FastApiPath, Query, status

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.db.session import session_scope
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic, AuthUserSummary
from app.modules.organization.branch_ops_schemas import (
    BranchDailyClosingItem,
    BranchDailyClosingListResponse,
    BranchDailyClosingPreviewRequest,
    BranchDailyClosingPreviewResponse,
    BranchManagerWorkspaceResponse,
    BranchOperationalRequestItem,
    BranchOperationalRequestListResponse,
    BranchRequestStatus,
    BranchRequestType,
    BranchStaffListResponse,
    CreateBranchRequestPayload,
    CreateBranchStaffRequest,
    DailyClosingStatus,
    DecideBranchRequestPayload,
    ReviewBranchDailyClosingRequest,
    UpdateBranchRequestExecutionPayload,
    UpdateBranchStaffRequest,
    UpsertBranchDailyClosingRequest,
)
from app.modules.organization.branch_ops_service import (
    create_branch_request,
    create_branch_staff,
    decide_branch_request,
    get_branch_manager_workspace,
    list_branch_daily_closings,
    list_branch_requests,
    list_branch_staff,
    preview_branch_daily_closing,
    review_branch_daily_closing,
    update_branch_request_execution,
    update_branch_staff,
    upsert_branch_daily_closing,
)

_CLOSING_ID_PATTERN = r"^bdc_[0-9a-f]{16,24}$"
_REQUEST_ID_PATTERN = r"^breq_[0-9a-f]{16,24}$"

_require_closing_view = require_permission("branch_closing:view")
_require_closing_submit = require_permission("branch_closing:submit")
_require_closing_review = require_permission("branch_closing:review")
_require_requests_create = require_permission("branch_requests:create")
_require_requests_approve = require_permission("branch_requests:approve")
_require_branch_staff_manage = require_permission("branch_users:manage_own")

branch_ops_router = APIRouter(
    prefix="/api/v1/branch-ops",
    tags=["Branch Operations & Delegated Governance"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


def _require_requests_viewer(
    current_user: Annotated[AuthUserPublic, Depends(require_permission("org:view"))],
) -> AuthUserPublic:
    from app.core.errors import RolePermissionDeniedError

    allowed = (
        "branch_requests:create" in current_user.permissions
        or "branch_requests:approve" in current_user.permissions
    )
    if not allowed:
        raise RolePermissionDeniedError("Tài khoản không có quyền xem đề xuất vận hành chi nhánh.")
    return current_user


@branch_ops_router.get(
    "/manager-workspace",
    response_model=BranchManagerWorkspaceResponse,
    summary="Tổng hợp tác vụ trong ngày cho Dashboard Quản lý cửa hàng, Nhân viên và bảng cửa hàng cần hỗ trợ của Điều phối",
)
def get_branch_manager_workspace_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(require_permission("dashboard:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=40),
) -> BranchManagerWorkspaceResponse:
    with session_scope(settings) as session:
        return get_branch_manager_workspace(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
        )


# ---------------------------------------------------------------------------
# Daily Closings
# ---------------------------------------------------------------------------


@branch_ops_router.get(
    "/closings",
    response_model=BranchDailyClosingListResponse,
    summary="Danh sách phiếu chốt sổ cuối ngày và bảng trạng thái chốt sổ hôm nay theo phạm vi chi nhánh",
)
def get_branch_closings_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_closing_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=40),
    status_filter: DailyClosingStatus | None = Query(default=None, alias="status"),
    closing_date: date | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> BranchDailyClosingListResponse:
    with session_scope(settings) as session:
        return list_branch_daily_closings(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            status_filter=status_filter,
            closing_date=closing_date,
            limit=limit,
        )


@branch_ops_router.post(
    "/closings/preview",
    response_model=BranchDailyClosingPreviewResponse,
    summary="Tính trước doanh thu, trả hàng, giá vốn và lợi nhuận gộp trong ngày của chi nhánh",
)
def preview_branch_closing_endpoint(
    payload: BranchDailyClosingPreviewRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_closing_submit)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> BranchDailyClosingPreviewResponse:
    with session_scope(settings) as session:
        return preview_branch_daily_closing(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@branch_ops_router.post(
    "/closings",
    response_model=BranchDailyClosingItem,
    status_code=status.HTTP_201_CREATED,
    summary="Lưu nháp hoặc gửi phiếu chốt sổ cuối ngày của chi nhánh lên Tổng công ty",
)
def upsert_branch_closing_endpoint(
    payload: UpsertBranchDailyClosingRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_closing_submit)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> BranchDailyClosingItem:
    with session_scope(settings) as session:
        return upsert_branch_daily_closing(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@branch_ops_router.post(
    "/closings/{closing_id}/review",
    response_model=BranchDailyClosingItem,
    summary="Tổng công ty xác nhận hoặc gắn cờ chênh lệch phiếu chốt sổ cuối ngày (chỉ Admin)",
)
def review_branch_closing_endpoint(
    closing_id: Annotated[str, FastApiPath(pattern=_CLOSING_ID_PATTERN)],
    payload: ReviewBranchDailyClosingRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_closing_review)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> BranchDailyClosingItem:
    with session_scope(settings) as session:
        return review_branch_daily_closing(
            session,
            settings=settings,
            current_user=current_user,
            closing_id=closing_id,
            payload=payload,
        )


# ---------------------------------------------------------------------------
# Two-Level Operational Requests
# ---------------------------------------------------------------------------


@branch_ops_router.get(
    "/requests",
    response_model=BranchOperationalRequestListResponse,
    summary="Danh sách đề xuất vận hành 2 cấp từ chi nhánh (Admin xem toàn chuỗi, Quản lý CN xem chi nhánh mình)",
)
def get_branch_requests_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_requests_viewer)],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=40),
    status_filter: BranchRequestStatus | None = Query(default=None, alias="status"),
    request_type: BranchRequestType | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> BranchOperationalRequestListResponse:
    with session_scope(settings) as session:
        return list_branch_requests(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            status_filter=status_filter,
            request_type=request_type,
            limit=limit,
        )


@branch_ops_router.post(
    "/requests",
    response_model=BranchOperationalRequestItem,
    status_code=status.HTTP_201_CREATED,
    summary="Chi nhánh lập đề xuất nhập hàng / điều chuyển kho / đổi giá cục bộ gửi Tổng công ty",
)
def create_branch_request_endpoint(
    payload: CreateBranchRequestPayload,
    current_user: Annotated[AuthUserPublic, Depends(_require_requests_create)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> BranchOperationalRequestItem:
    with session_scope(settings) as session:
        return create_branch_request(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@branch_ops_router.post(
    "/requests/{request_id}/decide",
    response_model=BranchOperationalRequestItem,
    summary="Tổng công ty phê duyệt hoặc từ chối đề xuất vận hành của chi nhánh (chỉ Admin)",
)
def decide_branch_request_endpoint(
    request_id: Annotated[str, FastApiPath(pattern=_REQUEST_ID_PATTERN)],
    payload: DecideBranchRequestPayload,
    current_user: Annotated[AuthUserPublic, Depends(_require_requests_approve)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> BranchOperationalRequestItem:
    with session_scope(settings) as session:
        return decide_branch_request(
            session,
            settings=settings,
            current_user=current_user,
            request_id=request_id,
            payload=payload,
        )


@branch_ops_router.post(
    "/requests/{request_id}/execution",
    response_model=BranchOperationalRequestItem,
    summary="Cập nhật tiến độ thực hiện và chứng từ đối chiếu sau khi đề xuất đã được phê duyệt",
)
def update_branch_request_execution_endpoint(
    request_id: Annotated[str, FastApiPath(pattern=_REQUEST_ID_PATTERN)],
    payload: UpdateBranchRequestExecutionPayload,
    current_user: Annotated[AuthUserPublic, Depends(_require_requests_viewer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> BranchOperationalRequestItem:
    with session_scope(settings) as session:
        return update_branch_request_execution(
            session,
            settings=settings,
            current_user=current_user,
            request_id=request_id,
            payload=payload,
        )


# ---------------------------------------------------------------------------
# Own-Branch Staff Management (exclusively branch_manager)
# ---------------------------------------------------------------------------


@branch_ops_router.get(
    "/staff",
    response_model=BranchStaffListResponse,
    summary="Danh sách nhân viên thuộc đúng chi nhánh do Quản lý chi nhánh phụ trách",
)
def list_branch_staff_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_branch_staff_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> BranchStaffListResponse:
    with session_scope(settings) as session:
        return list_branch_staff(
            session,
            settings=settings,
            current_user=current_user,
        )


@branch_ops_router.post(
    "/staff",
    response_model=AuthUserSummary,
    status_code=status.HTTP_201_CREATED,
    summary="Quản lý chi nhánh tạo tài khoản Nhân viên chi nhánh (branch_staff) cho đúng chi nhánh mình",
)
def create_branch_staff_endpoint(
    payload: CreateBranchStaffRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_branch_staff_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthUserSummary:
    with session_scope(settings) as session:
        return create_branch_staff(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@branch_ops_router.patch(
    "/staff/{user_id}",
    response_model=AuthUserSummary,
    summary="Quản lý chi nhánh cập nhật/khóa/thu hồi phiên Nhân viên thuộc chi nhánh mình",
)
def update_branch_staff_endpoint(
    user_id: Annotated[int, FastApiPath(ge=1)],
    payload: UpdateBranchStaffRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_branch_staff_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthUserSummary:
    with session_scope(settings) as session:
        return update_branch_staff(
            session,
            settings=settings,
            current_user=current_user,
            target_user_id=user_id,
            payload=payload,
        )
