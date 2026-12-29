from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path as FastApiPath, Query, Response, status

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.db.session import session_scope
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.organization.network import OrgNetworkResponse, get_org_network
from app.modules.organization.schemas import (
    BranchPerformanceResponse,
    CreateOrgLocationRequest,
    OrgCalendarDayItem,
    OrgCalendarResponse,
    OrgChannelMappingItem,
    OrgChannelMappingsResponse,
    OrgLocationItem,
    OrgLocationsResponse,
    OrgMembershipsResponse,
    OrganizationProfileItem,
    UpdateChannelMappingRequest,
    UpdateOrgLocationRequest,
    UpdateOrganizationProfileRequest,
    UpdateUserMembershipsRequest,
    UpdateUserOrgPreferenceRequest,
    UpsertCalendarDayRequest,
    UserLocationMembershipView,
    UserOrgPreferenceResponse,
)
from app.modules.organization.service import (
    compute_branch_performance,
    create_org_location,
    delete_org_calendar_day,
    get_org_profile,
    get_user_org_preference,
    list_channel_mappings,
    list_org_calendar,
    list_org_locations,
    list_user_memberships,
    update_channel_mapping,
    update_org_location,
    update_org_profile,
    update_user_memberships,
    update_user_org_preference,
    upsert_org_calendar_day,
)

_LOC_ID_PATTERN = r"^loc_[0-9a-f]{16}$"
_MAP_ID_PATTERN = r"^map_[0-9a-f]{16}$"
_CAL_ID_PATTERN = r"^cal_[0-9a-f]{16}$"

_require_org_view = require_permission("org:view")
_require_org_manage = require_permission("org:manage")
_require_users_manage = require_permission("users:manage")

org_router = APIRouter(
    prefix="/api/v1/org",
    tags=["Organization & Access Scope"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


@org_router.get(
    "/profile",
    response_model=OrganizationProfileItem,
    summary="Thông tin doanh nghiệp, múi giờ, tiền tệ và lịch kinh doanh chuẩn",
)
def get_org_profile_endpoint(
    _: Annotated[AuthUserPublic, Depends(_require_org_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OrganizationProfileItem:
    with session_scope(settings) as session:
        return get_org_profile(session, settings=settings)


@org_router.patch(
    "/profile",
    response_model=OrganizationProfileItem,
    summary="Cập nhật cấu hình doanh nghiệp và chính sách lịch/múi giờ",
)
def update_org_profile_endpoint(
    payload: UpdateOrganizationProfileRequest,
    _: Annotated[AuthUserPublic, Depends(_require_org_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OrganizationProfileItem:
    with session_scope(settings) as session:
        return update_org_profile(session, settings=settings, payload=payload)


@org_router.get(
    "/locations",
    response_model=OrgLocationsResponse,
    summary="Danh sách cửa hàng, kho và đơn vị trực thuộc mà người dùng được phép truy cập",
)
def list_org_locations_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_org_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    include_inactive: bool = Query(default=False),
) -> OrgLocationsResponse:
    with session_scope(settings) as session:
        return list_org_locations(
            session,
            settings=settings,
            current_user=current_user,
            include_inactive=include_inactive,
        )


@org_router.get(
    "/network",
    response_model=OrgNetworkResponse,
    summary="Từng cơ sở và Kho trung tâm: người phụ trách, tồn kho, chính sách đang triển khai",
)
def get_org_network_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_org_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OrgNetworkResponse:
    response.headers["Cache-Control"] = "no-store"
    with session_scope(settings) as session:
        return get_org_network(session, settings=settings, current_user=current_user)


@org_router.post(
    "/locations",
    response_model=OrgLocationItem,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo mới cửa hàng hoặc kho hàng",
)
def create_org_location_endpoint(
    payload: CreateOrgLocationRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_org_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OrgLocationItem:
    with session_scope(settings) as session:
        return create_org_location(
            session,
            settings=settings,
            payload=payload,
            current_user=current_user,
        )


@org_router.patch(
    "/locations/{location_id}",
    response_model=OrgLocationItem,
    summary="Cập nhật thông tin hoặc trạng thái hoạt động của đơn vị",
)
def update_org_location_endpoint(
    location_id: Annotated[str, FastApiPath(pattern=_LOC_ID_PATTERN)],
    payload: UpdateOrgLocationRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_org_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OrgLocationItem:
    with session_scope(settings) as session:
        return update_org_location(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            payload=payload,
        )


@org_router.get(
    "/calendar",
    response_model=OrgCalendarResponse,
    summary="Lịch ngày nghỉ, đóng cửa hoặc mở đặc biệt theo hệ thống và đơn vị",
)
def list_org_calendar_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_org_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=32),
) -> OrgCalendarResponse:
    with session_scope(settings) as session:
        return list_org_calendar(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
        )


@org_router.put(
    "/calendar/days",
    response_model=OrgCalendarDayItem,
    summary="Thêm hoặc cập nhật ngày trên lịch kinh doanh",
)
def upsert_org_calendar_day_endpoint(
    payload: UpsertCalendarDayRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_org_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OrgCalendarDayItem:
    with session_scope(settings) as session:
        return upsert_org_calendar_day(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@org_router.delete(
    "/calendar/days/{calendar_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Xóa một ngày đặc biệt trên lịch kinh doanh",
)
def delete_org_calendar_day_endpoint(
    calendar_id: Annotated[str, FastApiPath(pattern=_CAL_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_org_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    with session_scope(settings) as session:
        delete_org_calendar_day(
            session,
            settings=settings,
            current_user=current_user,
            calendar_id=calendar_id,
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@org_router.get(
    "/channel-mappings",
    response_model=OrgChannelMappingsResponse,
    summary="Danh sách ánh xạ kênh bán hàng cũ sang đơn vị tổ chức",
)
def list_channel_mappings_endpoint(
    _: Annotated[AuthUserPublic, Depends(_require_org_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OrgChannelMappingsResponse:
    with session_scope(settings) as session:
        return list_channel_mappings(session, settings=settings)


@org_router.put(
    "/channel-mappings/{mapping_id}",
    response_model=OrgChannelMappingItem,
    summary="Cập nhật hoặc gỡ bỏ ánh xạ kênh bán sang đơn vị xác minh",
)
def update_channel_mapping_endpoint(
    mapping_id: Annotated[str, FastApiPath(pattern=_MAP_ID_PATTERN)],
    payload: UpdateChannelMappingRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_org_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OrgChannelMappingItem:
    with session_scope(settings) as session:
        return update_channel_mapping(
            session,
            settings=settings,
            current_user=current_user,
            mapping_id=mapping_id,
            payload=payload,
        )


@org_router.get(
    "/memberships",
    response_model=OrgMembershipsResponse,
    summary="Danh sách phạm vi phân quyền theo đơn vị của thành viên",
)
def list_user_memberships_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_users_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OrgMembershipsResponse:
    with session_scope(settings) as session:
        return list_user_memberships(
            session,
            settings=settings,
            current_user=current_user,
        )


@org_router.put(
    "/memberships/{user_id}",
    response_model=UserLocationMembershipView,
    summary="Cập nhật chế độ truy cập toàn hệ thống hoặc danh sách đơn vị cho thành viên",
)
def update_user_memberships_endpoint(
    user_id: Annotated[int, FastApiPath(ge=1)],
    payload: UpdateUserMembershipsRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_users_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> UserLocationMembershipView:
    with session_scope(settings) as session:
        return update_user_memberships(
            session,
            settings=settings,
            current_user=current_user,
            target_user_id=user_id,
            payload=payload,
        )


@org_router.get(
    "/preference",
    response_model=UserOrgPreferenceResponse,
    summary="Lấy đơn vị đang được chọn làm việc của tài khoản hiện tại",
)
def get_user_org_preference_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_org_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> UserOrgPreferenceResponse:
    with session_scope(settings) as session:
        return get_user_org_preference(
            session,
            settings=settings,
            current_user=current_user,
        )


@org_router.put(
    "/preference",
    response_model=UserOrgPreferenceResponse,
    summary="Lưu lựa chọn đơn vị mặc định của tài khoản hiện tại",
)
def update_user_org_preference_endpoint(
    payload: UpdateUserOrgPreferenceRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_org_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> UserOrgPreferenceResponse:
    with session_scope(settings) as session:
        return update_user_org_preference(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@org_router.get(
    "/branch-performance",
    response_model=BranchPerformanceResponse,
    summary="Hiệu suất doanh thu theo chi nhánh đã đối chiếu và tỷ lệ phủ ánh xạ",
)
def get_branch_performance_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_org_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    location_id: str | None = Query(default=None, max_length=32),
) -> BranchPerformanceResponse:
    with session_scope(settings) as session:
        return compute_branch_performance(
            session,
            settings=settings,
            current_user=current_user,
            start_date=start_date,
            end_date=end_date,
            location_id=location_id,
        )
