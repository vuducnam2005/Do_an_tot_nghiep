from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path as FastApiPath, Query, Request, Response, status

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.db.session import session_scope
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.finance.schemas import (
    CreateCustomerReturnRequest,
    CustomerReturnDetailResponse,
    CustomerReturnQuoteRequest,
    CustomerReturnQuoteResponse,
    CustomerReturnsListResponse,
    InventoryValuationCoverageResponse,
    ProfitabilityReportResponse,
    ReturnableSalesListResponse,
    UpdateCustomerRefundRequest,
)
from app.modules.finance.service import (
    create_customer_return,
    get_customer_return_detail,
    get_inventory_valuation_coverage,
    get_profitability_report,
    list_customer_returns,
    list_returnable_sales,
    quote_customer_return,
    update_customer_return_refund,
)
from app.modules.products.parser import MAX_PRODUCT_JSON_COMMAND_BYTES
from app.modules.products.router import _read_bounded_json

_RETURN_ID_PATTERN = r"^cret_[0-9a-f]{16,24}$"

_require_analytics_view = require_permission("analytics:view")
_require_inventory_view = require_permission("inventory:view")
_require_sales_view = require_permission("sales:view")
_require_sales_operate = require_permission("sales:operate")

finance_router = APIRouter(
    prefix="/api/v1/finance",
    tags=["Customer Returns, Costing & Gross Profit"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


@finance_router.get(
    "/profitability",
    response_model=ProfitabilityReportResponse,
    summary="Báo cáo doanh thu thuần sau hoàn trả, giá vốn xác thực, lợi nhuận gộp vận hành và độ phủ giá vốn",
)
def get_profitability_report_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_analytics_view)],
    _: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    location_id: str | None = Query(default=None, max_length=36),
    category: str | None = Query(default=None, max_length=120),
    product_id: str | None = Query(default=None, max_length=128),
) -> ProfitabilityReportResponse:
    with session_scope(settings) as session:
        return get_profitability_report(
            session,
            settings=settings,
            current_user=current_user,
            start_date=start_date,
            end_date=end_date,
            location_id=location_id,
            category=category,
            product_id=product_id,
        )


@finance_router.get(
    "/cost-coverage",
    response_model=InventoryValuationCoverageResponse,
    summary="Đối soát định giá tồn kho bình quân gia quyền xác thực và phần mở sổ chưa rõ giá vốn",
)
def get_cost_coverage_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_analytics_view)],
    _: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=36),
    category: str | None = Query(default=None, max_length=120),
    q: str | None = Query(default=None, max_length=120),
) -> InventoryValuationCoverageResponse:
    with session_scope(settings) as session:
        return get_inventory_valuation_coverage(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            category=category,
            q=q,
        )


@finance_router.get(
    "/returnable-sales",
    response_model=ReturnableSalesListResponse,
    summary="Danh sách hóa đơn bán vận hành đã chốt xuất kho kèm số lượng và trần hoàn tiền còn lại theo dòng",
)
def list_returnable_sales_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=36),
    q: str | None = Query(default=None, max_length=120),
    only_with_remaining: bool = Query(default=False),
) -> ReturnableSalesListResponse:
    with session_scope(settings) as session:
        return list_returnable_sales(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            q=q,
            only_with_remaining=only_with_remaining,
        )


@finance_router.post(
    "/returns/quote",
    response_model=CustomerReturnQuoteResponse,
    summary="Tạm tính phiếu khách trả hàng, thuế GTGT đảo giảm, trần tiền hoàn và đảo giá vốn lịch sử",
)
async def quote_customer_return_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CustomerReturnQuoteResponse:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=CustomerReturnQuoteRequest,
    )
    with session_scope(settings) as session:
        return quote_customer_return(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@finance_router.get(
    "/returns",
    response_model=CustomerReturnsListResponse,
    summary="Danh sách phiếu khách trả hàng và hoàn tiền thủ công tại quầy",
)
def list_customer_returns_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=36),
    refund_status: str | None = Query(default=None, max_length=32),
    item_condition: str | None = Query(default=None, max_length=24),
    q: str | None = Query(default=None, max_length=120),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    page: int = Query(default=1, ge=1, le=5000),
    page_size: int = Query(default=20, ge=1, le=100),
) -> CustomerReturnsListResponse:
    with session_scope(settings) as session:
        return list_customer_returns(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            refund_status=refund_status,
            item_condition=item_condition,
            q=q,
            date_from=date_from,
            date_to=date_to,
            page=page,
            page_size=page_size,
        )


@finance_router.post(
    "/returns",
    response_model=CustomerReturnDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ghi sổ phiếu khách trả hàng gắn dòng đơn bán gốc, nhập kho hàng tốt hoặc hủy hàng hỏng và ghi hoàn tiền thủ công",
)
async def create_customer_return_endpoint(
    request: Request,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_operate)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CustomerReturnDetailResponse:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=CreateCustomerReturnRequest,
    )
    with session_scope(settings) as session:
        detail, is_replay = create_customer_return(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )
    if is_replay:
        response.status_code = status.HTTP_200_OK
    return detail


@finance_router.get(
    "/returns/{return_id}",
    response_model=CustomerReturnDetailResponse,
    summary="Chi tiết phiếu khách trả hàng, bút toán sổ kho và đảo giá vốn lịch sử",
)
def get_customer_return_detail_endpoint(
    return_id: Annotated[str, FastApiPath(pattern=_RETURN_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CustomerReturnDetailResponse:
    with session_scope(settings) as session:
        return get_customer_return_detail(
            session,
            settings=settings,
            current_user=current_user,
            return_id=return_id,
        )


@finance_router.patch(
    "/returns/{return_id}/refund",
    response_model=CustomerReturnDetailResponse,
    summary="Cập nhật trạng thái hoàn tiền thủ công cho phiếu trả hàng đang chờ chi hoàn",
)
async def update_customer_return_refund_endpoint(
    request: Request,
    return_id: Annotated[str, FastApiPath(pattern=_RETURN_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_operate)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CustomerReturnDetailResponse:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=UpdateCustomerRefundRequest,
    )
    if current_user.role == "branch_staff":
        from app.core.errors import RolePermissionDeniedError

        raise RolePermissionDeniedError(
            "Nhân viên cửa hàng không có quyền tự hoàn tất hoàn tiền. Vui lòng chuyển quản lý cửa hàng hoặc quản trị viên duyệt."
        )
    with session_scope(settings) as session:
        return update_customer_return_refund(
            session,
            settings=settings,
            current_user=current_user,
            return_id=return_id,
            payload=payload,
        )
