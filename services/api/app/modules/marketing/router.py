"""FastAPI /api/v1/marketing router with strict RBAC, ORG-45 branch isolation, and no-store headers (MARKETING-62)."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.db.session import session_scope
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.marketing.schemas import (
    CreateMarketingCampaignRequest,
    CreateMarketingCouponRequest,
    DiscountPreviewRequest,
    DiscountPreviewResponse,
    ImportMarketingAttributionsRequest,
    ImportMarketingAttributionsResponse,
    MarketingCampaignDetailResponse,
    MarketingCouponItem,
    MarketingOverviewSummaryResponse,
    MarketingResearchFactsResponse,
    MarketingWorkspaceResponse,
    TransitionCampaignStatusRequest,
    UpdateMarketingCampaignRequest,
    UpdateMarketingCouponRequest,
)
from app.modules.marketing.service import (
    create_marketing_campaign,
    create_marketing_coupon,
    get_marketing_campaign_detail,
    get_marketing_overview_summary,
    get_marketing_research_facts,
    get_marketing_workspace,
    import_marketing_attributions_csv,
    preview_marketing_discount,
    transition_marketing_campaign_status,
    update_marketing_campaign,
    update_marketing_coupon,
)

_require_marketing_view = require_permission("marketing:view")
_require_marketing_manage = require_permission("marketing:manage")

marketing_router = APIRouter(
    prefix="/api/v1/marketing",
    tags=["Marketing & Promotions"],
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


@marketing_router.get(
    "/workspace",
    response_model=MarketingWorkspaceResponse,
    summary="Không gian quản lý chiến dịch khuyến mãi, mã ưu đãi và hiệu quả trước–trong–sau",
)
def read_marketing_workspace(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_marketing_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=64),
    status_filter: str | None = Query(default=None, alias="status", max_length=24),
    search: str | None = Query(default=None, max_length=120),
    as_of_date: date | None = Query(default=None),
) -> MarketingWorkspaceResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        return get_marketing_workspace(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            status_filter=status_filter,
            search=search,
            as_of_date=as_of_date,
        )


@marketing_router.get(
    "/overview-summary",
    response_model=MarketingOverviewSummaryResponse,
    summary="Tóm tắt chiến dịch khuyến mãi cho màn hình Tổng quan điều hành",
)
def read_marketing_overview_summary(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_marketing_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=64),
    as_of_date: date | None = Query(default=None),
) -> MarketingOverviewSummaryResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        return get_marketing_overview_summary(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            as_of_date=as_of_date,
        )


@marketing_router.post(
    "/campaigns",
    response_model=MarketingCampaignDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Khởi tạo chiến dịch khuyến mãi mới kèm điều kiện phạm vi và chi phí",
)
def create_campaign_endpoint(
    response: Response,
    payload: CreateMarketingCampaignRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_marketing_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MarketingCampaignDetailResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        return create_marketing_campaign(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@marketing_router.get(
    "/campaigns/{campaign_id}",
    response_model=MarketingCampaignDetailResponse,
    summary="Chi tiết chiến dịch, phân tích trước–trong–sau, biên lợi nhuận gộp và tỷ lệ mua lại",
)
def read_campaign_detail_endpoint(
    response: Response,
    campaign_id: str,
    current_user: Annotated[AuthUserPublic, Depends(_require_marketing_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    as_of_date: date | None = Query(default=None),
) -> MarketingCampaignDetailResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        return get_marketing_campaign_detail(
            session,
            settings=settings,
            current_user=current_user,
            campaign_public_id=campaign_id,
            as_of_date=as_of_date,
        )


@marketing_router.patch(
    "/campaigns/{campaign_id}",
    response_model=MarketingCampaignDetailResponse,
    summary="Cập nhật điều kiện hoặc chi phí chiến dịch (không sửa ngược đơn bán đã chốt)",
)
def update_campaign_endpoint(
    response: Response,
    campaign_id: str,
    payload: UpdateMarketingCampaignRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_marketing_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MarketingCampaignDetailResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        return update_marketing_campaign(
            session,
            settings=settings,
            current_user=current_user,
            campaign_public_id=campaign_id,
            payload=payload,
        )


@marketing_router.post(
    "/campaigns/{campaign_id}/status",
    response_model=MarketingCampaignDetailResponse,
    summary="Chuyển trạng thái vòng đời chiến dịch (kích hoạt, tạm dừng, kết thúc, hủy)",
)
def transition_campaign_status_endpoint(
    response: Response,
    campaign_id: str,
    payload: TransitionCampaignStatusRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_marketing_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MarketingCampaignDetailResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        return transition_marketing_campaign_status(
            session,
            settings=settings,
            current_user=current_user,
            campaign_public_id=campaign_id,
            payload=payload,
        )


@marketing_router.post(
    "/campaigns/{campaign_id}/coupons",
    response_model=MarketingCouponItem,
    status_code=status.HTTP_201_CREATED,
    summary="Phát hành mã ưu đãi gắn với chiến dịch",
)
def create_coupon_endpoint(
    response: Response,
    campaign_id: str,
    payload: CreateMarketingCouponRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_marketing_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MarketingCouponItem:
    _set_no_store(response)
    with session_scope(settings) as session:
        return create_marketing_coupon(
            session,
            settings=settings,
            current_user=current_user,
            campaign_public_id=campaign_id,
            payload=payload,
        )


@marketing_router.patch(
    "/coupons/{coupon_id}",
    response_model=MarketingCouponItem,
    summary="Cập nhật trạng thái hoặc hạn mức sử dụng mã ưu đãi",
)
def update_coupon_endpoint(
    response: Response,
    coupon_id: str,
    payload: UpdateMarketingCouponRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_marketing_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MarketingCouponItem:
    _set_no_store(response)
    with session_scope(settings) as session:
        return update_marketing_coupon(
            session,
            settings=settings,
            current_user=current_user,
            coupon_public_id=coupon_id,
            payload=payload,
        )


@marketing_router.post(
    "/preview-discount",
    response_model=DiscountPreviewResponse,
    summary="Mô phỏng tính chiết khấu, kiểm tra xung đột cộng dồn và đảm bảo thành tiền không âm",
)
def preview_discount_endpoint(
    response: Response,
    payload: DiscountPreviewRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_marketing_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DiscountPreviewResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        return preview_marketing_discount(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@marketing_router.get(
    "/research-facts",
    response_model=MarketingResearchFactsResponse,
    summary="Xuất bảng dữ liệu lịch sử giá, phân bổ chiết khấu và sản lượng không rò rỉ tương lai",
)
def read_marketing_research_facts_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_marketing_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=64),
    product_id: str | None = Query(default=None, max_length=64),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    limit: int = Query(default=250, ge=1, le=1000),
) -> MarketingResearchFactsResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        return get_marketing_research_facts(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            product_id=product_id,
            start_date=start_date,
            end_date=end_date,
            limit=limit,
        )


@marketing_router.post(
    "/imports/attributions",
    response_model=ImportMarketingAttributionsResponse,
    summary="Nhập tệp CSV quy thuộc đơn hàng – chiến dịch cho không gian dữ liệu nghiên cứu",
)
def import_marketing_attributions_endpoint(
    response: Response,
    payload: ImportMarketingAttributionsRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_marketing_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ImportMarketingAttributionsResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        return import_marketing_attributions_csv(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )
