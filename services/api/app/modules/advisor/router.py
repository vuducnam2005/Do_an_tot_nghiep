"""FastAPI router for Business Advisor (/api/v1/advisor/*)."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path as FastApiPath, Query, Request, Response, status

from app.ai.providers.base import AiProvider
from app.ai.rate_limiter import LocalAiRateLimiter, get_ai_rate_limiter
from app.ai.router import get_ai_provider
from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.db.session import session_scope
from app.modules.advisor.ai_service import explain_advisor_context_with_ai
from app.modules.advisor.schemas import (
    AdvisorActionHandoffRequest,
    AdvisorActionHandoffResponse,
    AdvisorActionsResponse,
    AdvisorAiExplainRequest,
    AdvisorAiExplainResponse,
    AdvisorInventoryExpiryResponse,
    AdvisorItemDetailResponse,
    AdvisorOverviewResponse,
    AdvisorProfitFilter,
    AdvisorProfitabilityResponse,
    AdvisorSalesSortBy,
    AdvisorSalesTrendResponse,
    AdvisorSalesViewMode,
    AdvisorStockFilter,
)
from app.modules.advisor.service import (
    export_advisor_csv,
    export_advisor_xlsx,
    get_advisor_actions,
    get_advisor_inventory_expiry,
    get_advisor_item_detail,
    get_advisor_overview,
    get_advisor_profitability,
    get_advisor_sales_trend,
    handoff_advisor_action_to_proposal,
)
from app.modules.analytics.xlsx_writer import XLSX_MEDIA_TYPE
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.metrics.schemas import MetricCompareMode, MetricGrain
from app.modules.products.parser import MAX_PRODUCT_JSON_COMMAND_BYTES
from app.modules.products.router import _read_bounded_json

_PROD_REF_PATTERN = r"^[A-Za-z0-9._:-]{1,128}$"

_require_analytics_view = require_permission("analytics:view")
_require_inventory_view = require_permission("inventory:view")
_require_cost_view = require_permission("finance:view_cost")
_require_decisions_propose = require_permission("decisions:propose")
_require_assistant_use = require_permission("assistant:use")

advisor_router = APIRouter(
    prefix="/api/v1/advisor",
    tags=["Business Advisor"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


@advisor_router.get(
    "/overview",
    response_model=AdvisorOverviewResponse,
    summary="Tổng quan Cố vấn kinh doanh: tình hình kỳ, sức khỏe tóm tắt, cơ hội/rủi ro và 5 việc ưu tiên",
)
def get_advisor_overview_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_analytics_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    period_days: int = Query(default=30, ge=1, le=365),
    compare_mode: MetricCompareMode = Query(default="previous_period"),
    location_id: str | None = Query(default=None, max_length=40),
    category: str | None = Query(default=None, max_length=120),
    channel: str | None = Query(default=None, max_length=120),
    product_id: str | None = Query(default=None, max_length=128),
    search: str | None = Query(default=None, max_length=120),
) -> AdvisorOverviewResponse:
    with session_scope(settings) as session:
        return get_advisor_overview(
            session,
            settings=settings,
            current_user=current_user,
            start_date=start_date,
            end_date=end_date,
            period_days=period_days,
            compare_mode=compare_mode,
            location_id=location_id,
            category=category,
            channel=channel,
            product_id=product_id,
            search=search,
        )


@advisor_router.get(
    "/sales-trend",
    response_model=AdvisorSalesTrendResponse,
    summary="Sức bán & xu hướng toàn phạm vi: xếp hạng đầy đủ mặt hàng (kể cả 0 đơn), tỷ trọng, tỷ lệ đơn và chuỗi thời gian",
)
def get_advisor_sales_trend_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_analytics_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    period_days: int = Query(default=30, ge=1, le=365),
    compare_mode: MetricCompareMode = Query(default="previous_period"),
    grain: MetricGrain = Query(default="day"),
    location_id: str | None = Query(default=None, max_length=40),
    category: str | None = Query(default=None, max_length=120),
    search: str | None = Query(default=None, max_length=120),
    view_mode: AdvisorSalesViewMode = Query(default="all"),
    sort_by: AdvisorSalesSortBy = Query(default="revenue"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    page: int = Query(default=1, ge=1, le=5000),
    page_size: int = Query(default=20, ge=1, le=100),
) -> AdvisorSalesTrendResponse:
    with session_scope(settings) as session:
        return get_advisor_sales_trend(
            session,
            settings=settings,
            current_user=current_user,
            start_date=start_date,
            end_date=end_date,
            period_days=period_days,
            compare_mode=compare_mode,
            grain=grain,
            location_id=location_id,
            category=category,
            search=search,
            view_mode=view_mode,
            sort_by=sort_by,
            sort_dir=sort_dir,
            page=page,
            page_size=page_size,
        )


@advisor_router.get(
    "/inventory-expiry",
    response_model=AdvisorInventoryExpiryResponse,
    summary="Tồn kho & hạn sử dụng: sắp thiếu, tồn cao, phân nhóm lô hết hạn/cận hạn và phần chưa gắn lô",
)
def get_advisor_inventory_expiry_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_analytics_view)],
    _inv_guard: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    period_days: int = Query(default=30, ge=1, le=365),
    location_id: str | None = Query(default=None, max_length=40),
    category: str | None = Query(default=None, max_length=120),
    search: str | None = Query(default=None, max_length=120),
    stock_filter: AdvisorStockFilter = Query(default="all"),
    page: int = Query(default=1, ge=1, le=5000),
    page_size: int = Query(default=20, ge=1, le=100),
) -> AdvisorInventoryExpiryResponse:
    with session_scope(settings) as session:
        return get_advisor_inventory_expiry(
            session,
            settings=settings,
            current_user=current_user,
            start_date=start_date,
            end_date=end_date,
            period_days=period_days,
            location_id=location_id,
            category=category,
            search=search,
            stock_filter=stock_filter,
            page=page,
            page_size=page_size,
        )


@advisor_router.get(
    "/profitability",
    response_model=AdvisorProfitabilityResponse,
    summary="Lãi gộp & biên lợi nhuận theo mặt hàng/danh mục (yêu cầu quyền finance:view_cost)",
)
def get_advisor_profitability_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_analytics_view)],
    _cost_guard: Annotated[AuthUserPublic, Depends(_require_cost_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    period_days: int = Query(default=30, ge=1, le=365),
    compare_mode: MetricCompareMode = Query(default="previous_period"),
    location_id: str | None = Query(default=None, max_length=40),
    category: str | None = Query(default=None, max_length=120),
    search: str | None = Query(default=None, max_length=120),
    profit_filter: AdvisorProfitFilter = Query(default="all"),
    page: int = Query(default=1, ge=1, le=5000),
    page_size: int = Query(default=20, ge=1, le=100),
) -> AdvisorProfitabilityResponse:
    with session_scope(settings) as session:
        return get_advisor_profitability(
            session,
            settings=settings,
            current_user=current_user,
            start_date=start_date,
            end_date=end_date,
            period_days=period_days,
            compare_mode=compare_mode,
            location_id=location_id,
            category=category,
            search=search,
            profit_filter=profit_filter,
            page=page,
            page_size=page_size,
        )


@advisor_router.get(
    "/actions",
    response_model=AdvisorActionsResponse,
    summary="Việc nên làm: đề xuất có căn cứ, giải xung đột tồn/hạn/biên và bước tiếp theo",
)
def get_advisor_actions_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_analytics_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    period_days: int = Query(default=30, ge=1, le=365),
    compare_mode: MetricCompareMode = Query(default="previous_period"),
    location_id: str | None = Query(default=None, max_length=40),
    category: str | None = Query(default=None, max_length=120),
    search: str | None = Query(default=None, max_length=120),
    action_code: str = Query(default="ALL", max_length=40),
    priority: str = Query(default="ALL", max_length=16),
    page: int = Query(default=1, ge=1, le=5000),
    page_size: int = Query(default=20, ge=1, le=100),
) -> AdvisorActionsResponse:
    with session_scope(settings) as session:
        return get_advisor_actions(
            session,
            settings=settings,
            current_user=current_user,
            start_date=start_date,
            end_date=end_date,
            period_days=period_days,
            compare_mode=compare_mode,
            location_id=location_id,
            category=category,
            search=search,
            action_code=action_code,
            priority=priority,
            page=page,
            page_size=page_size,
        )


@advisor_router.get(
    "/items/{product_id}",
    response_model=AdvisorItemDetailResponse,
    summary="Chi tiết mặt hàng cho ngăn mở rộng: diễn biến bán, tồn kho, lô hạn dùng, lãi gộp và đề xuất",
)
def get_advisor_item_detail_endpoint(
    product_id: Annotated[str, FastApiPath(pattern=_PROD_REF_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_analytics_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    period_days: int = Query(default=30, ge=1, le=365),
    compare_mode: MetricCompareMode = Query(default="previous_period"),
    location_id: str | None = Query(default=None, max_length=40),
) -> AdvisorItemDetailResponse:
    with session_scope(settings) as session:
        return get_advisor_item_detail(
            session,
            settings=settings,
            current_user=current_user,
            product_id=product_id,
            start_date=start_date,
            end_date=end_date,
            period_days=period_days,
            compare_mode=compare_mode,
            location_id=location_id,
        )


@advisor_router.post(
    "/actions/handoff",
    response_model=AdvisorActionHandoffResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Chuyển đề xuất Cố vấn thành bản nháp chờ duyệt trong Hỗ trợ quyết định (chống tạo trùng)",
)
async def handoff_advisor_action_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_propose)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AdvisorActionHandoffResponse:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=AdvisorActionHandoffRequest,
    )
    with session_scope(settings) as session:
        return handoff_advisor_action_to_proposal(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@advisor_router.get(
    "/export.csv",
    summary="Xuất tệp CSV dữ liệu Cố vấn kinh doanh giữ nguyên bộ lọc, kỳ và phân quyền",
)
def export_advisor_csv_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_analytics_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    tab: Literal["sales", "inventory", "profit", "actions"] = Query(default="sales"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    period_days: int = Query(default=30, ge=1, le=365),
    compare_mode: MetricCompareMode = Query(default="previous_period"),
    location_id: str | None = Query(default=None, max_length=40),
    category: str | None = Query(default=None, max_length=120),
    search: str | None = Query(default=None, max_length=120),
) -> Response:
    with session_scope(settings) as session:
        filename, csv_bytes = export_advisor_csv(
            session,
            settings=settings,
            current_user=current_user,
            tab=tab,
            start_date=start_date,
            end_date=end_date,
            period_days=period_days,
            compare_mode=compare_mode,
            location_id=location_id,
            category=category,
            search=search,
        )
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@advisor_router.get(
    "/export.xlsx",
    summary="Xuất báo cáo Excel (.xlsx) dữ liệu Cố vấn kinh doanh kèm ảnh sản phẩm và mã SP0001...",
)
def export_advisor_xlsx_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_analytics_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    tab: Literal["sales", "inventory", "profit", "actions"] = Query(default="sales"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    period_days: int = Query(default=30, ge=1, le=365),
    compare_mode: MetricCompareMode = Query(default="previous_period"),
    location_id: str | None = Query(default=None, max_length=40),
    category: str | None = Query(default=None, max_length=120),
    search: str | None = Query(default=None, max_length=120),
) -> Response:
    with session_scope(settings) as session:
        filename, xlsx_bytes = export_advisor_xlsx(
            session,
            settings=settings,
            current_user=current_user,
            tab=tab,
            start_date=start_date,
            end_date=end_date,
            period_days=period_days,
            compare_mode=compare_mode,
            location_id=location_id,
            category=category,
            search=search,
        )
    return Response(
        content=xlsx_bytes,
        media_type=XLSX_MEDIA_TYPE,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@advisor_router.post(
    "/ai-explain",
    response_model=AdvisorAiExplainResponse,
    summary="Giải thích & hỏi nối tiếp bằng AI chủ động theo ngữ cảnh Cố vấn (có kiểm chứng số & cache cô lập quyền)",
)
async def explain_advisor_ai_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_analytics_view)],
    _ai_guard: Annotated[AuthUserPublic, Depends(_require_assistant_use)],
    settings: Annotated[Settings, Depends(get_settings)],
    provider: Annotated[AiProvider, Depends(get_ai_provider)],
    rate_limiter: Annotated[LocalAiRateLimiter, Depends(get_ai_rate_limiter)],
) -> AdvisorAiExplainResponse:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=AdvisorAiExplainRequest,
    )
    with session_scope(settings) as session:
        return explain_advisor_context_with_ai(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
            provider=provider,
            rate_limiter=rate_limiter,
        )
