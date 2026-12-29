from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Path as FastApiPath,
    Query,
    Request,
    Response,
    status,
)
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.db.session import get_db_session
from app.modules.analytics.deep_schemas import (
    AnalyticsSavedViewItem,
    AnalyticsSavedViewListResponse,
    BusinessTargetListResponse,
    BusinessTargetProgressItem,
    CreateAnalyticsSavedViewRequest,
    CreateBusinessTargetRequest,
    DeepAnalyticsResponse,
    UpdateBusinessTargetRequest,
)
from app.modules.analytics.deep_service import (
    create_business_target,
    create_saved_view,
    delete_saved_view,
    list_business_targets,
    list_saved_views,
    query_deep_analytics,
    update_business_target,
)
from app.modules.analytics.repository import (
    repository_has_direct_location_ids as _repository_has_direct_location_ids,
    resolve_analytics_repository,
)
from app.modules.analytics.schemas import (
    BusinessAnalyticsResponse,
    DashboardSummaryResponse,
    DateRange,
    RevenueTrendResponse,
)
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.metrics.schemas import MetricCompareMode, MetricGrain
from app.modules.organization.access import (
    assert_location_id_permitted,
    resolve_sales_channels_for_scope,
    resolve_user_location_scope,
)
from app.modules.sales.parser import MAX_JSON_COMMAND_BODY_BYTES
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sales.publication import DataStatusResponse, get_data_status, request_refresh
from app.modules.sales.router import read_bounded_json_model

_TARGET_ID_PATTERN = r"^btgt_[0-9a-f]{16,24}$"
_SAVED_VIEW_ID_PATTERN = r"^avw_[0-9a-f]{16,24}$"
_require_manage_targets = require_permission("analytics:manage_targets")


def _optional_db_session(
    settings: Annotated[Settings, Depends(get_settings)],
):
    if not settings.database_url.strip():
        yield None
        return
    yield from get_db_session(settings)

router = APIRouter(
    prefix="/api/v1/dashboard",
    tags=["Dashboard Analytics"],
    dependencies=[Depends(require_permission("dashboard:view"))],
)
business_analytics_router = APIRouter(
    prefix="/api/v1/analytics",
    tags=["Business Analytics"],
    dependencies=[Depends(require_permission("analytics:view"))],
)


def _data_status(
    session: Session | None, *, settings: Settings, current_user: AuthUserPublic
) -> DataStatusResponse:
    scope = resolve_user_location_scope(
        settings,
        current_user=current_user,
        source_namespace=resolve_sales_source_profile(settings).source_namespace,
    )
    return get_data_status(
        session, settings=settings, scope=scope, may_refresh="sales:import" in current_user.permissions
    )


@router.get("/data-status", response_model=DataStatusResponse, summary="Số liệu báo cáo đã cập nhật đến đâu")
def get_data_status_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(require_permission("dashboard:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session | None, Depends(_optional_db_session)],
    response: Response,
) -> DataStatusResponse:
    response.headers["Cache-Control"] = "private, no-store"
    return _data_status(session, settings=settings, current_user=current_user)


@router.post(
    "/data-status/refresh",
    response_model=DataStatusResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Xếp hàng cập nhật lại báo cáo; không tạo thêm giao dịch",
)
def refresh_reports_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("sales:import"))],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> DataStatusResponse:
    request_refresh(session, settings=settings)
    for name in ("sales_worker", "commerce_worker"):
        worker = getattr(request.app.state, name, None)
        if worker is not None:
            worker.wake()
    return _data_status(session, settings=settings, current_user=current_user)


@router.get(
    "/summary",
    response_model=DashboardSummaryResponse,
    summary="Tổng quan KPI và Top sản phẩm bán chạy",
)
def get_dashboard_summary(
    current_user: Annotated[AuthUserPublic, Depends(require_permission("dashboard:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    top_limit: Annotated[
        int,
        Query(ge=1, le=20, description="Số lượng sản phẩm bán chạy tối đa cần trả về"),
    ] = 5,
    location_id: Annotated[
        str | None,
        Query(max_length=36, description="Lọc tùy chọn theo mã chi nhánh"),
    ] = None,
) -> DashboardSummaryResponse:
    """Return KPI overview and top products from Gold Parquet (when published) or demo CSV."""
    repository = resolve_analytics_repository(settings)
    profile = resolve_sales_source_profile(settings)
    scope = resolve_user_location_scope(
        settings,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    norm_loc = location_id.strip() if location_id and location_id.strip() else None
    if norm_loc:
        assert_location_id_permitted(scope, norm_loc)
    is_scoped_restricted = scope.enforced and not scope.has_all_access
    if not is_scoped_restricted and not norm_loc:
        return repository.get_summary(top_limit=top_limit)

    has_direct_loc = _repository_has_direct_location_ids(repository)
    allowed_location_ids = scope.allowed_location_public_ids if is_scoped_restricted else None
    if has_direct_loc:
        if is_scoped_restricted and not scope.allowed_location_ids:
            from app.core.errors import LocationAccessDeniedError

            raise LocationAccessDeniedError()
        allowed_channels = None
    else:
        allowed_channels = resolve_sales_channels_for_scope(
            scope,
            settings=settings,
            source_namespace=profile.source_namespace,
            requested_location_id=norm_loc,
        )
    ba = repository.get_business_analytics(
        location_id=norm_loc if has_direct_loc else None,
        allowed_channels=allowed_channels,
        allowed_location_ids=allowed_location_ids if has_direct_loc else None,
    )
    can_view_cost = current_user.is_admin or (
        "finance:view_cost" in current_user.permissions
    )
    top_products = ba.product_breakdown[:top_limit]
    if not can_view_cost:
        for prod in top_products:
            prod.total_cogs = None
            prod.total_gross_profit = None
            prod.gross_margin_pct = None
            prod.cost_coverage_pct = None
    return DashboardSummaryResponse(
        data_mode=ba.data_mode,
        is_demo=ba.is_demo,
        source_label=ba.source_label,
        source_name=ba.source_name,
        source_layer=ba.source_layer,
        updated_at=ba.updated_at,
        currency=ba.currency,
        date_range=ba.available_date_range,
        total_revenue=ba.total_revenue,
        returned_revenue=ba.returned_revenue,
        net_revenue=ba.net_revenue,
        total_orders=ba.total_orders,
        total_units_sold=ba.total_units_sold,
        total_records=ba.total_records,
        top_products=top_products,
    )


@router.get(
    "/revenue-trend",
    response_model=RevenueTrendResponse,
    summary="Chuỗi doanh thu theo ngày",
)
def get_revenue_trend(
    current_user: Annotated[AuthUserPublic, Depends(require_permission("dashboard:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    days: Annotated[
        int | None,
        Query(ge=1, le=365, description="Giới hạn N ngày gần nhất trong dữ liệu"),
    ] = None,
    location_id: Annotated[
        str | None,
        Query(max_length=36, description="Lọc tùy chọn theo mã chi nhánh"),
    ] = None,
) -> RevenueTrendResponse:
    """Return daily aggregated revenue trend from Gold Parquet (when published) or demo CSV."""
    repository = resolve_analytics_repository(settings)
    profile = resolve_sales_source_profile(settings)
    scope = resolve_user_location_scope(
        settings,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    norm_loc = location_id.strip() if location_id and location_id.strip() else None
    if norm_loc:
        assert_location_id_permitted(scope, norm_loc)
    is_scoped_restricted = scope.enforced and not scope.has_all_access
    if not is_scoped_restricted and not norm_loc:
        return repository.get_revenue_trend(days=days)

    has_direct_loc = _repository_has_direct_location_ids(repository)
    allowed_location_ids = scope.allowed_location_public_ids if is_scoped_restricted else None
    if has_direct_loc:
        if is_scoped_restricted and not scope.allowed_location_ids:
            from app.core.errors import LocationAccessDeniedError

            raise LocationAccessDeniedError()
        allowed_channels = None
    else:
        allowed_channels = resolve_sales_channels_for_scope(
            scope,
            settings=settings,
            source_namespace=profile.source_namespace,
            requested_location_id=norm_loc,
        )
    ba = repository.get_business_analytics(
        location_id=norm_loc if has_direct_loc else None,
        allowed_channels=allowed_channels,
        allowed_location_ids=allowed_location_ids if has_direct_loc else None,
    )
    pts = ba.daily_trend[-days:] if days is not None else ba.daily_trend
    date_range = DateRange(start_date=pts[0].date, end_date=pts[-1].date) if pts else None
    can_view_cost = current_user.is_admin or (
        "finance:view_cost" in current_user.permissions
    )
    if not can_view_cost:
        for pt in pts:
            pt.total_cogs = None
            pt.total_gross_profit = None
            pt.cost_coverage_pct = None
    return RevenueTrendResponse(
        data_mode=ba.data_mode,
        is_demo=ba.is_demo,
        source_label=ba.source_label,
        source_name=ba.source_name,
        source_layer=ba.source_layer,
        updated_at=ba.updated_at,
        currency=ba.currency,
        date_range=date_range,
        points=pts,
    )


@business_analytics_router.get(
    "/overview",
    response_model=BusinessAnalyticsResponse,
    summary="Phân tích kinh doanh theo khoảng thời gian và danh mục",
)
def get_business_analytics_overview(
    current_user: Annotated[AuthUserPublic, Depends(require_permission("analytics:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    start_date: Annotated[
        date | None,
        Query(description="Ngày bắt đầu lọc (YYYY-MM-DD)"),
    ] = None,
    end_date: Annotated[
        date | None,
        Query(description="Ngày kết thúc lọc (YYYY-MM-DD)"),
    ] = None,
    category: Annotated[
        str | None,
        Query(max_length=120, description="Tên danh mục sản phẩm cần lọc"),
    ] = None,
    product_id: Annotated[
        str | None,
        Query(max_length=120, description="Mã sản phẩm cần lọc"),
    ] = None,
    channel: Annotated[
        str | None,
        Query(max_length=120, description="Kênh bán hàng cần lọc"),
    ] = None,
    location_id: Annotated[
        str | None,
        Query(max_length=32, description="Mã đơn vị/cửa hàng cần lọc"),
    ] = None,
) -> BusinessAnalyticsResponse:
    """Return filtered KPIs, daily trend, category breakdown, and products."""
    profile = resolve_sales_source_profile(settings)
    scope = resolve_user_location_scope(
        settings,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    if location_id:
        assert_location_id_permitted(scope, location_id)
    repository = resolve_analytics_repository(settings)
    has_direct_loc = _repository_has_direct_location_ids(repository)
    allowed_location_ids = (
        scope.allowed_location_public_ids
        if (scope.enforced and not scope.has_all_access)
        else None
    )
    if has_direct_loc:
        if scope.enforced and not scope.has_all_access and not scope.allowed_location_ids:
            from app.core.errors import LocationAccessDeniedError

            raise LocationAccessDeniedError()
        allowed_channels = None
    else:
        allowed_channels = resolve_sales_channels_for_scope(
            scope,
            settings=settings,
            source_namespace=profile.source_namespace,
            requested_channel=channel,
            requested_location_id=location_id,
        )
        if location_id and allowed_channels is not None and len(allowed_channels) == 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Đơn vị đã chọn chưa có dữ liệu bán hàng gắn kết để lọc.",
            )

    if allowed_channels is not None or location_id is not None or allowed_location_ids is not None:
        response = repository.get_business_analytics(
            start_date=start_date,
            end_date=end_date,
            category=category,
            product_id=product_id,
            channel=channel,
            location_id=location_id,
            allowed_channels=allowed_channels,
            allowed_location_ids=allowed_location_ids,
        )
    else:
        response = repository.get_business_analytics(
            start_date=start_date,
            end_date=end_date,
            category=category,
            product_id=product_id,
            channel=channel,
        )
    if scope.enforced and not scope.has_all_access and not has_direct_loc:
        allowed_set = set(scope.allowed_sales_channels or ())
        response.available_channels = [
            ch for ch in response.available_channels if ch in allowed_set
        ]
        response.channel_breakdown = [
            item for item in response.channel_breakdown if item.channel in allowed_set
        ]
    can_view_cost = current_user.is_admin or (
        "finance:view_cost" in current_user.permissions
    )
    if not can_view_cost:
        response.total_cogs = None
        response.total_gross_profit = None
        response.cogs_after_returns = None
        response.gross_profit_after_returns = None
        response.gross_margin_pct = None
        response.cost_coverage_pct = None
        for pt in response.daily_trend:
            pt.total_cogs = None
            pt.total_gross_profit = None
            pt.cost_coverage_pct = None
        for cat in response.category_breakdown:
            cat.total_cogs = None
            cat.total_gross_profit = None
            cat.gross_margin_pct = None
            cat.cost_coverage_pct = None
        for prod in response.product_breakdown:
            prod.total_cogs = None
            prod.total_gross_profit = None
            prod.gross_margin_pct = None
            prod.cost_coverage_pct = None
    return response


@business_analytics_router.get(
    "/deep-dive",
    response_model=DeepAnalyticsResponse,
    summary="Phân tích chuyên sâu đa chiều, Pareto ABC/XYZ, cầu nối biến động Giá-Sản lượng và tính mùa vụ",
    responses={422: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
def get_deep_analytics_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(require_permission("analytics:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    start_date: Annotated[date | None, Query()] = None,
    end_date: Annotated[date | None, Query()] = None,
    category: Annotated[str | None, Query(max_length=120)] = None,
    product_id: Annotated[str | None, Query(max_length=120)] = None,
    channel: Annotated[str | None, Query(max_length=120)] = None,
    location_id: Annotated[str | None, Query(max_length=36)] = None,
    grain: Annotated[MetricGrain, Query()] = "day",
    compare_mode: Annotated[MetricCompareMode, Query()] = "none",
) -> DeepAnalyticsResponse:
    return query_deep_analytics(
        settings,
        current_user=current_user,
        start_date=start_date,
        end_date=end_date,
        category=category,
        product_id=product_id,
        channel=channel,
        location_id=location_id,
        grain=grain,
        compare_mode=compare_mode,
    )


@business_analytics_router.get(
    "/targets",
    response_model=BusinessTargetListResponse,
    summary="Danh sách chỉ tiêu kinh doanh theo kỳ/đơn vị kèm tiến độ thực hiện thực tế",
)
def get_business_targets_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(require_permission("analytics:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session | None, Depends(_optional_db_session)],
    include_archived: Annotated[bool, Query()] = False,
    location_id: Annotated[str | None, Query(max_length=36)] = None,
    category: Annotated[str | None, Query(max_length=120)] = None,
) -> BusinessTargetListResponse:
    return list_business_targets(
        session,
        settings=settings,
        current_user=current_user,
        include_archived=include_archived,
        location_id=location_id,
        category=category,
    )


@business_analytics_router.post(
    "/targets",
    response_model=BusinessTargetProgressItem,
    status_code=status.HTTP_201_CREATED,
    summary="Thiết lập chỉ tiêu kinh doanh mới theo kỳ và đơn vị/danh mục",
    responses={
        403: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def post_business_target_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_targets)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> BusinessTargetProgressItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=CreateBusinessTargetRequest,
    )
    return create_business_target(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )


@business_analytics_router.patch(
    "/targets/{target_id}",
    response_model=BusinessTargetProgressItem,
    summary="Cập nhật hoặc lưu trữ chỉ tiêu kinh doanh",
    responses={
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def patch_business_target_endpoint(
    request: Request,
    target_id: Annotated[str, FastApiPath(pattern=_TARGET_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_targets)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> BusinessTargetProgressItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=UpdateBusinessTargetRequest,
    )
    return update_business_target(
        session,
        settings=settings,
        current_user=current_user,
        target_id=target_id,
        payload=payload,
    )


@business_analytics_router.get(
    "/saved-views",
    response_model=AnalyticsSavedViewListResponse,
    summary="Danh sách bộ lọc phân tích đã lưu (cá nhân và chia sẻ nội bộ)",
)
def get_saved_views_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(require_permission("analytics:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session | None, Depends(_optional_db_session)],
) -> AnalyticsSavedViewListResponse:
    return list_saved_views(
        session,
        settings=settings,
        current_user=current_user,
    )


@business_analytics_router.post(
    "/saved-views",
    response_model=AnalyticsSavedViewItem,
    status_code=status.HTTP_201_CREATED,
    summary="Lưu hoặc cập nhật bộ lọc phân tích",
    responses={403: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def post_saved_view_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("analytics:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> AnalyticsSavedViewItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=CreateAnalyticsSavedViewRequest,
    )
    return create_saved_view(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )


@business_analytics_router.delete(
    "/saved-views/{view_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Xóa bộ lọc phân tích đã lưu",
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
def delete_saved_view_endpoint(
    view_id: Annotated[str, FastApiPath(pattern=_SAVED_VIEW_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(require_permission("analytics:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> Response:
    delete_saved_view(
        session,
        settings=settings,
        current_user=current_user,
        view_id=view_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
