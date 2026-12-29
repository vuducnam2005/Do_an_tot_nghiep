from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    Path as FastApiPath,
    Query,
    Request,
    Response,
    status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.db.session import get_db_session
from app.modules.analytics.live_today import (
    compute_live_today_fingerprint,
    compute_live_today_overview,
    stream_live_today_sse,
)
from app.modules.analytics.profit_overview import get_profit_overview
from app.modules.analytics.profit_schemas import ProfitGrain, ProfitOverviewResponse
from app.modules.analytics.branch_overview_service import (
    get_dashboard_branch_overview,
)
from app.modules.analytics.dashboard_schemas import (
    CreateDashboardLayoutRequest,
    CreateDashboardSnapshotRequest,
    DashboardBranchOverviewResponse,
    DashboardLayoutItem,
    DashboardPreferencePublic,
    DashboardSnapshotDetailResponse,
    DashboardWorkspaceResponse,
    UpdateDashboardLayoutRequest,
    UpdateDashboardPreferenceRequest,
    UpdateDashboardSnapshotAclRequest,
)
from app.modules.metrics.schemas import MetricCompareMode, MetricGrain
from app.modules.analytics.dashboard_service import (
    create_dashboard_layout,
    create_dashboard_snapshot,
    delete_dashboard_layout,
    delete_dashboard_snapshot,
    get_dashboard_snapshot_detail,
    get_dashboard_workspace,
    reset_dashboard_preference,
    update_dashboard_layout,
    update_dashboard_preference,
    update_dashboard_snapshot_acl,
)
from app.modules.auth.dependencies import extract_optional_bearer_token, require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.sales.parser import MAX_JSON_COMMAND_BODY_BYTES
from app.modules.sales.router import read_bounded_json_model

_LAYOUT_ID_PATTERN = r"^dlay_[0-9a-f]{16,24}$"
_SNAPSHOT_ID_PATTERN = r"^dsnp_[0-9a-f]{16,24}$"
_require_dashboard_view = require_permission("dashboard:view")


def _optional_db_session(
    settings: Annotated[Settings, Depends(get_settings)],
):
    if not settings.database_url.strip():
        yield None
        return
    yield from get_db_session(settings)


def _apply_no_store_headers(response: Response, scope_cache_key: str | None = None) -> None:
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Cookie, Authorization"
    if scope_cache_key:
        response.headers["X-Dashboard-Scope-Key"] = scope_cache_key


dashboard_builder_router = APIRouter(
    prefix="/api/v1/dashboard",
    tags=["Dashboard Personalization"],
    dependencies=[Depends(_require_dashboard_view)],
)


@dashboard_builder_router.get(
    "/branch-overview",
    response_model=DashboardBranchOverviewResponse,
    summary="Tổng quan đa chi nhánh cho Dashboard: chế độ Toàn chuỗi hoặc 1 Chi nhánh kèm lợi nhuận và so kỳ",
    responses={
        403: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
def get_dashboard_branch_overview_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_dashboard_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session | None, Depends(_optional_db_session)],
    start_date: Annotated[date | None, Query()] = None,
    end_date: Annotated[date | None, Query()] = None,
    location_id: Annotated[str | None, Query(max_length=36)] = None,
    category: Annotated[str | None, Query(max_length=120)] = None,
    channel: Annotated[str | None, Query(max_length=120)] = None,
    compare_mode: Annotated[MetricCompareMode, Query()] = "previous_period",
    grain: Annotated[MetricGrain, Query()] = "day",
) -> DashboardBranchOverviewResponse:
    result = get_dashboard_branch_overview(
        session,
        settings=settings,
        current_user=current_user,
        start_date=start_date,
        end_date=end_date,
        location_id=location_id,
        category=category,
        channel=channel,
        compare_mode=compare_mode,
        grain=grain,
    )
    _apply_no_store_headers(response)
    return result


@dashboard_builder_router.get(
    "/profit-overview",
    response_model=ProfitOverviewResponse,
    summary="Doanh thu, giá vốn và lãi gộp sau hàng trả: theo thời gian, cơ sở, nhóm hàng và mặt hàng",
    responses={
        403: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
def get_profit_overview_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_dashboard_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session | None, Depends(_optional_db_session)],
    start_date: Annotated[date | None, Query()] = None,
    end_date: Annotated[date | None, Query()] = None,
    last_days: Annotated[int | None, Query(ge=1, le=731, description="Đếm lùi từ ngày bán gần nhất")] = None,
    month_to_date: Annotated[bool, Query(description="Từ đầu tháng của ngày bán gần nhất")] = False,
    today: Annotated[bool, Query(description="Truy vấn trực tiếp sổ cái ngày hôm nay (giờ VN)")] = False,
    location_id: Annotated[str | None, Query(max_length=36)] = None,
    category: Annotated[str | None, Query(max_length=120)] = None,
    compare_mode: Annotated[MetricCompareMode, Query()] = "previous_period",
    grain: Annotated[ProfitGrain, Query()] = "day",
) -> ProfitOverviewResponse:
    if today and start_date is None and end_date is None:
        result = compute_live_today_overview(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            category=category,
        )
        _apply_no_store_headers(response)
        return result
    result = get_profit_overview(
        session,
        settings=settings,
        current_user=current_user,
        start_date=start_date,
        end_date=end_date,
        last_days=last_days,
        month_to_date=month_to_date,
        location_id=location_id,
        category=category,
        compare_mode=compare_mode,
        grain=grain,
    )
    _apply_no_store_headers(response)
    return result


@dashboard_builder_router.get(
    "/live-today",
    response_model=ProfitOverviewResponse,
    summary="Số liệu doanh thu & lãi gộp trực tiếp hôm nay (PostgreSQL < 5ms, so với hôm qua, theo giờ)",
    responses={
        403: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
def get_dashboard_live_today_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_dashboard_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session | None, Depends(_optional_db_session)],
    location_id: Annotated[str | None, Query(max_length=36)] = None,
    category: Annotated[str | None, Query(max_length=120)] = None,
) -> ProfitOverviewResponse:
    result = compute_live_today_overview(
        session,
        settings=settings,
        current_user=current_user,
        location_id=location_id,
        category=category,
    )
    _apply_no_store_headers(response)
    return result


@dashboard_builder_router.get(
    "/live-today/stream",
    summary="Luồng sự kiện doanh thu trực tiếp hôm nay (SSE) tuân thủ phân quyền chi nhánh và giá vốn",
    responses={
        403: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
async def stream_dashboard_live_today_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_dashboard_view)],
    raw_token: Annotated[str | None, Depends(extract_optional_bearer_token)],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: Annotated[str | None, Query(max_length=36)] = None,
    category: Annotated[str | None, Query(max_length=120)] = None,
) -> StreamingResponse:
    # Validate RBAC location scope upfront before opening SSE stream so forbidden locations get HTTP 403.
    if settings.database_url.strip():
        from app.db.session import session_scope

        with session_scope(settings) as session:
            compute_live_today_fingerprint(
                session,
                settings=settings,
                current_user=current_user,
                location_id=location_id,
                category=category,
            )
    return StreamingResponse(
        stream_live_today_sse(
            settings=settings,
            current_user=current_user,
            raw_access_token=raw_token,
            location_id=location_id,
            category=category,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "Vary": "Cookie, Authorization",
        },
    )


@dashboard_builder_router.get(
    "/workspace",
    response_model=DashboardWorkspaceResponse,
    summary="Không gian cá nhân hóa Tổng quan: danh mục widget, mẫu vai trò, bố cục đã lưu và bản chụp chia sẻ",
)
def get_dashboard_workspace_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_dashboard_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session | None, Depends(_optional_db_session)],
) -> DashboardWorkspaceResponse:
    ws = get_dashboard_workspace(
        session,
        settings=settings,
        current_user=current_user,
    )
    _apply_no_store_headers(response, ws.scope_cache_key)
    return ws


@dashboard_builder_router.put(
    "/preferences",
    response_model=DashboardPreferencePublic,
    summary="Chọn bố cục tổng quan đang áp dụng cho tài khoản hiện tại",
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def put_dashboard_preferences_endpoint(
    request: Request,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_dashboard_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> DashboardPreferencePublic:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=UpdateDashboardPreferenceRequest,
    )
    result = update_dashboard_preference(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )
    _apply_no_store_headers(response, result.scope_cache_key)
    return result


@dashboard_builder_router.post(
    "/preferences/reset",
    response_model=DashboardWorkspaceResponse,
    summary="Khôi phục bố cục tổng quan điều hành chuẩn mặc định",
)
def post_reset_dashboard_preferences_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_dashboard_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> DashboardWorkspaceResponse:
    ws = reset_dashboard_preference(
        session,
        settings=settings,
        current_user=current_user,
    )
    _apply_no_store_headers(response, ws.scope_cache_key)
    return ws


@dashboard_builder_router.post(
    "/layouts",
    response_model=DashboardLayoutItem,
    status_code=status.HTTP_201_CREATED,
    summary="Lưu bố cục tổng quan cá nhân hoặc chia sẻ kèm phiên bản v1",
    responses={
        403: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def post_dashboard_layout_endpoint(
    request: Request,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_dashboard_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> DashboardLayoutItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=CreateDashboardLayoutRequest,
    )
    _apply_no_store_headers(response)
    return create_dashboard_layout(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )


@dashboard_builder_router.patch(
    "/layouts/{layout_id}",
    response_model=DashboardLayoutItem,
    summary="Cập nhật bố cục tổng quan đã lưu và ghi nhận phiên bản mới bất biến",
    responses={
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def patch_dashboard_layout_endpoint(
    request: Request,
    response: Response,
    layout_id: Annotated[str, FastApiPath(pattern=_LAYOUT_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_dashboard_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> DashboardLayoutItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=UpdateDashboardLayoutRequest,
    )
    _apply_no_store_headers(response)
    return update_dashboard_layout(
        session,
        settings=settings,
        current_user=current_user,
        layout_public_id=layout_id,
        payload=payload,
    )


@dashboard_builder_router.delete(
    "/layouts/{layout_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Xóa bố cục tổng quan đã lưu (dữ liệu kinh doanh gốc giữ nguyên 100%)",
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
def delete_dashboard_layout_endpoint(
    layout_id: Annotated[str, FastApiPath(pattern=_LAYOUT_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_dashboard_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> Response:
    delete_dashboard_layout(
        session,
        settings=settings,
        current_user=current_user,
        layout_public_id=layout_id,
    )
    return Response(
        status_code=status.HTTP_204_NO_CONTENT,
        headers={"Cache-Control": "private, no-store"},
    )


@dashboard_builder_router.post(
    "/snapshots",
    response_model=DashboardSnapshotDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo bản chụp tổng quan có kiểm soát quyền ACL (không công khai tùy tiện, không lưu thông tin phiên)",
    responses={403: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def post_dashboard_snapshot_endpoint(
    request: Request,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_dashboard_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> DashboardSnapshotDetailResponse:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=CreateDashboardSnapshotRequest,
    )
    _apply_no_store_headers(response)
    return create_dashboard_snapshot(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )


@dashboard_builder_router.get(
    "/snapshots/{snapshot_id}",
    response_model=DashboardSnapshotDetailResponse,
    summary="Đọc chi tiết bản chụp tổng quan sau khi kiểm tra lại ACL, phạm vi đơn vị và quyền từng widget",
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
def get_dashboard_snapshot_endpoint(
    response: Response,
    snapshot_id: Annotated[str, FastApiPath(pattern=_SNAPSHOT_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_dashboard_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> DashboardSnapshotDetailResponse:
    _apply_no_store_headers(response)
    return get_dashboard_snapshot_detail(
        session,
        settings=settings,
        current_user=current_user,
        snapshot_public_id=snapshot_id,
    )


@dashboard_builder_router.patch(
    "/snapshots/{snapshot_id}/acl",
    response_model=DashboardSnapshotDetailResponse,
    summary="Cập nhật quyền chia sẻ ACL nội bộ cho bản chụp tổng quan",
    responses={
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def patch_dashboard_snapshot_acl_endpoint(
    request: Request,
    response: Response,
    snapshot_id: Annotated[str, FastApiPath(pattern=_SNAPSHOT_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_dashboard_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> DashboardSnapshotDetailResponse:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=UpdateDashboardSnapshotAclRequest,
    )
    _apply_no_store_headers(response)
    return update_dashboard_snapshot_acl(
        session,
        settings=settings,
        current_user=current_user,
        snapshot_public_id=snapshot_id,
        payload=payload,
    )


@dashboard_builder_router.delete(
    "/snapshots/{snapshot_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Xóa bản chụp tổng quan",
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
def delete_dashboard_snapshot_endpoint(
    snapshot_id: Annotated[str, FastApiPath(pattern=_SNAPSHOT_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_dashboard_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> Response:
    delete_dashboard_snapshot(
        session,
        settings=settings,
        current_user=current_user,
        snapshot_public_id=snapshot_id,
    )
    return Response(
        status_code=status.HTTP_204_NO_CONTENT,
        headers={"Cache-Control": "private, no-store"},
    )
