from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path as FastApiPath, Query, Request, status

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.db.session import session_scope
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.products.parser import MAX_PRODUCT_JSON_COMMAND_BYTES
from app.modules.products.router import _read_bounded_json
from app.modules.purchasing.cashflow_service import (
    create_quick_receipt,
    get_purchasing_cashflow_summary,
    list_supplier_disbursements,
    record_receipt_payment,
)
from app.modules.purchasing.schemas import (
    CashflowPeriodPreset,
    CreatePurchaseOrderRequest,
    CreateQuickReceiptRequest,
    CreateReceiptPaymentRequest,
    CreateSupplierRequest,
    CreateSupplierTermRequest,
    GoodsReceiptItem,
    GoodsReceiptListResponse,
    PostGoodsReceiptRequest,
    PostVendorReturnRequest,
    PurchaseCostSnapshotListResponse,
    PurchaseOrderActionRequest,
    PurchaseOrderItem,
    PurchaseOrderListResponse,
    PurchasingCashflowSummaryResponse,
    PurchasingWorkspaceResponse,
    QuickReceiptResponse,
    ReceiptPaymentResponse,
    SupplierDisbursementListResponse,
    SupplierItem,
    SupplierListResponse,
    SupplierProductTermItem,
    SupplierTermListResponse,
    UpdateSupplierRequest,
    UpdateSupplierTermRequest,
    VendorReturnItem,
    VendorReturnListResponse,
)
from app.modules.purchasing.service import (
    approve_purchase_order,
    cancel_purchase_order,
    close_purchase_order_remaining,
    create_purchase_order,
    create_supplier,
    create_supplier_term,
    get_goods_receipt_detail,
    get_purchase_order_detail,
    get_purchasing_workspace,
    get_supplier_detail,
    list_cost_snapshots,
    list_goods_receipts,
    list_purchase_orders,
    list_supplier_terms,
    list_suppliers,
    list_vendor_returns,
    post_goods_receipt,
    post_vendor_return,
    submit_purchase_order,
    update_supplier,
    update_supplier_term,
)

_SUP_ID_PATTERN = r"^sup_[0-9a-f]{16,24}$"
_SPT_ID_PATTERN = r"^spt_[0-9a-f]{16,24}$"
_PO_ID_PATTERN = r"^po_[0-9a-f]{16,24}$"
_GRN_ID_PATTERN = r"^grn_[0-9a-f]{16,24}$"

_require_view = require_permission("inventory:view")
_require_write = require_permission("inventory:adjust")
_require_view_cost = require_permission("finance:view_cost")

purchasing_router = APIRouter(
    prefix="/api/v1/purchasing",
    tags=["Purchasing & Suppliers"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


@purchasing_router.get(
    "/workspace",
    response_model=PurchasingWorkspaceResponse,
    summary="Tổng quan phân hệ nhà cung cấp, đơn mua hàng, hàng chờ nhập và giá vốn xác thực",
)
def get_purchasing_workspace_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PurchasingWorkspaceResponse:
    with session_scope(settings) as session:
        return get_purchasing_workspace(session, settings=settings, current_user=current_user)


@purchasing_router.get(
    "/suppliers",
    response_model=SupplierListResponse,
    summary="Danh sách nhà cung cấp",
)
def list_suppliers_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    q: str | None = Query(default=None, max_length=120),
    status_filter: str | None = Query(default=None, alias="status", max_length=24),
) -> SupplierListResponse:
    with session_scope(settings) as session:
        return list_suppliers(
            session,
            settings=settings,
            current_user=current_user,
            q=q,
            status_filter=status_filter,
        )


@purchasing_router.post(
    "/suppliers",
    response_model=SupplierItem,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo hồ sơ nhà cung cấp mới",
)
async def create_supplier_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SupplierItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=CreateSupplierRequest,
    )
    with session_scope(settings) as session:
        return create_supplier(
            session, settings=settings, current_user=current_user, payload=payload
        )


@purchasing_router.get(
    "/suppliers/{supplier_id}",
    response_model=SupplierItem,
    summary="Chi tiết nhà cung cấp",
)
def get_supplier_endpoint(
    supplier_id: Annotated[str, FastApiPath(pattern=_SUP_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SupplierItem:
    with session_scope(settings) as session:
        return get_supplier_detail(
            session, settings=settings, current_user=current_user, supplier_id=supplier_id
        )


@purchasing_router.patch(
    "/suppliers/{supplier_id}",
    response_model=SupplierItem,
    summary="Cập nhật hồ sơ hoặc trạng thái nhà cung cấp",
)
async def update_supplier_endpoint(
    supplier_id: Annotated[str, FastApiPath(pattern=_SUP_ID_PATTERN)],
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SupplierItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=UpdateSupplierRequest,
    )
    with session_scope(settings) as session:
        return update_supplier(
            session,
            settings=settings,
            current_user=current_user,
            supplier_id=supplier_id,
            payload=payload,
        )


@purchasing_router.get(
    "/terms",
    response_model=SupplierTermListResponse,
    summary="Danh sách điều khoản cung ứng sản phẩm (quy đổi đơn vị, thời gian giao, MOQ)",
)
def list_supplier_terms_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    supplier_id: str | None = Query(default=None, max_length=36),
    product_id: str | None = Query(default=None, max_length=128),
    active_only: bool = Query(default=False),
) -> SupplierTermListResponse:
    with session_scope(settings) as session:
        return list_supplier_terms(
            session,
            settings=settings,
            current_user=current_user,
            supplier_id=supplier_id,
            product_id=product_id,
            active_only=active_only,
        )


@purchasing_router.post(
    "/terms",
    response_model=SupplierProductTermItem,
    status_code=status.HTTP_201_CREATED,
    summary="Thiết lập điều khoản nhà cung cấp – sản phẩm",
)
async def create_supplier_term_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SupplierProductTermItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=CreateSupplierTermRequest,
    )
    with session_scope(settings) as session:
        return create_supplier_term(
            session, settings=settings, current_user=current_user, payload=payload
        )


@purchasing_router.patch(
    "/terms/{term_id}",
    response_model=SupplierProductTermItem,
    summary="Cập nhật điều khoản cung ứng sản phẩm",
)
async def update_supplier_term_endpoint(
    term_id: Annotated[str, FastApiPath(pattern=_SPT_ID_PATTERN)],
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SupplierProductTermItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=UpdateSupplierTermRequest,
    )
    with session_scope(settings) as session:
        return update_supplier_term(
            session,
            settings=settings,
            current_user=current_user,
            term_id=term_id,
            payload=payload,
        )


@purchasing_router.get(
    "/orders",
    response_model=PurchaseOrderListResponse,
    summary="Danh sách đơn mua hàng (PO) theo phạm vi chi nhánh",
)
def list_purchase_orders_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    status_filter: str | None = Query(default=None, alias="status", max_length=24),
    location_id: str | None = Query(default=None, max_length=36),
    supplier_id: str | None = Query(default=None, max_length=36),
) -> PurchaseOrderListResponse:
    with session_scope(settings) as session:
        return list_purchase_orders(
            session,
            settings=settings,
            current_user=current_user,
            status_filter=status_filter,
            location_id=location_id,
            supplier_id=supplier_id,
        )


@purchasing_router.post(
    "/orders",
    response_model=PurchaseOrderItem,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo đơn mua hàng nháp (DRAFT) có kiểm tra MOQ, bội số đặt và quy đổi đơn vị",
)
async def create_purchase_order_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PurchaseOrderItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=CreatePurchaseOrderRequest,
    )
    with session_scope(settings) as session:
        return create_purchase_order(
            session, settings=settings, current_user=current_user, payload=payload
        )


@purchasing_router.get(
    "/orders/{po_id}",
    response_model=PurchaseOrderItem,
    summary="Chi tiết đơn mua hàng, lịch sử nhận hàng, trả hàng và nhật ký trạng thái",
)
def get_purchase_order_endpoint(
    po_id: Annotated[str, FastApiPath(pattern=_PO_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PurchaseOrderItem:
    with session_scope(settings) as session:
        return get_purchase_order_detail(
            session, settings=settings, current_user=current_user, po_id=po_id
        )


@purchasing_router.post(
    "/orders/{po_id}/submit",
    response_model=PurchaseOrderItem,
    summary="Gửi duyệt đơn mua hàng (DRAFT -> SUBMITTED)",
)
async def submit_purchase_order_endpoint(
    po_id: Annotated[str, FastApiPath(pattern=_PO_ID_PATTERN)],
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PurchaseOrderItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=PurchaseOrderActionRequest,
    )
    with session_scope(settings) as session:
        return submit_purchase_order(
            session, settings=settings, current_user=current_user, po_id=po_id, payload=payload
        )


@purchasing_router.post(
    "/orders/{po_id}/approve",
    response_model=PurchaseOrderItem,
    summary="Duyệt đơn mua hàng (SUBMITTED -> APPROVED): ghi nhận hàng chờ nhập, chưa tăng tồn",
)
async def approve_purchase_order_endpoint(
    po_id: Annotated[str, FastApiPath(pattern=_PO_ID_PATTERN)],
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PurchaseOrderItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=PurchaseOrderActionRequest,
    )
    with session_scope(settings) as session:
        return approve_purchase_order(
            session, settings=settings, current_user=current_user, po_id=po_id, payload=payload
        )


@purchasing_router.post(
    "/orders/{po_id}/close",
    response_model=PurchaseOrderItem,
    summary="Đóng phần chưa giao còn lại (PARTIALLY_RECEIVED -> CLOSED) giữ nguyên lịch sử nhận",
)
async def close_purchase_order_endpoint(
    po_id: Annotated[str, FastApiPath(pattern=_PO_ID_PATTERN)],
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PurchaseOrderItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=PurchaseOrderActionRequest,
    )
    with session_scope(settings) as session:
        return close_purchase_order_remaining(
            session, settings=settings, current_user=current_user, po_id=po_id, payload=payload
        )


@purchasing_router.post(
    "/orders/{po_id}/cancel",
    response_model=PurchaseOrderItem,
    summary="Hủy đơn mua hàng chưa phát sinh nhận kho",
)
async def cancel_purchase_order_endpoint(
    po_id: Annotated[str, FastApiPath(pattern=_PO_ID_PATTERN)],
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PurchaseOrderItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=PurchaseOrderActionRequest,
    )
    with session_scope(settings) as session:
        return cancel_purchase_order(
            session, settings=settings, current_user=current_user, po_id=po_id, payload=payload
        )


@purchasing_router.get(
    "/receipts",
    response_model=GoodsReceiptListResponse,
    summary="Danh sách phiếu nhận hàng từ nhà cung cấp (Goods Receipts)",
)
def list_goods_receipts_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    po_id: str | None = Query(default=None, max_length=36),
    location_id: str | None = Query(default=None, max_length=36),
) -> GoodsReceiptListResponse:
    with session_scope(settings) as session:
        return list_goods_receipts(
            session,
            settings=settings,
            current_user=current_user,
            po_id=po_id,
            location_id=location_id,
        )


@purchasing_router.get(
    "/receipts/{receipt_id}",
    response_model=GoodsReceiptItem,
    summary="Chi tiết phiếu nhận hàng và giá vốn thực tế từng dòng",
)
def get_goods_receipt_endpoint(
    receipt_id: Annotated[str, FastApiPath(pattern=_GRN_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> GoodsReceiptItem:
    with session_scope(settings) as session:
        return get_goods_receipt_detail(
            session, settings=settings, current_user=current_user, receipt_id=receipt_id
        )


@purchasing_router.post(
    "/orders/{po_id}/receipts",
    response_model=GoodsReceiptItem,
    status_code=status.HTTP_201_CREATED,
    summary="Ghi nhận phiếu nhận hàng theo PO (atomic vào sổ kho + bản chụp giá vốn thực)",
)
async def post_goods_receipt_endpoint(
    po_id: Annotated[str, FastApiPath(pattern=_PO_ID_PATTERN)],
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> GoodsReceiptItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=PostGoodsReceiptRequest,
    )
    with session_scope(settings) as session:
        return post_goods_receipt(
            session, settings=settings, current_user=current_user, po_id=po_id, payload=payload
        )


@purchasing_router.get(
    "/vendor-returns",
    response_model=VendorReturnListResponse,
    summary="Danh sách phiếu xuất trả hàng cho nhà cung cấp",
)
def list_vendor_returns_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    receipt_id: str | None = Query(default=None, max_length=36),
) -> VendorReturnListResponse:
    with session_scope(settings) as session:
        return list_vendor_returns(
            session, settings=settings, current_user=current_user, receipt_id=receipt_id
        )


@purchasing_router.post(
    "/receipts/{receipt_id}/vendor-returns",
    response_model=VendorReturnItem,
    status_code=status.HTTP_201_CREATED,
    summary="Lập và ghi sổ phiếu trả hàng nhà cung cấp từ phiếu nhận hàng đã ghi sổ",
)
async def post_vendor_return_endpoint(
    receipt_id: Annotated[str, FastApiPath(pattern=_GRN_ID_PATTERN)],
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> VendorReturnItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=PostVendorReturnRequest,
    )
    with session_scope(settings) as session:
        return post_vendor_return(
            session,
            settings=settings,
            current_user=current_user,
            receipt_id=receipt_id,
            payload=payload,
        )


@purchasing_router.get(
    "/cost-snapshots",
    response_model=PurchaseCostSnapshotListResponse,
    summary="Lịch sử bản chụp giá vốn nhập mua và đảo giá vốn trả nhà cung cấp",
)
def list_cost_snapshots_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=36),
    product_id: str | None = Query(default=None, max_length=128),
) -> PurchaseCostSnapshotListResponse:
    with session_scope(settings) as session:
        return list_cost_snapshots(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            product_id=product_id,
        )


@purchasing_router.post(
    "/quick-receipts",
    response_model=QuickReceiptResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Nhập hàng & ghi phiếu chi nhanh 1 bước (cộng kho + WAC + trừ dòng tiền/công nợ NCC)",
)
async def create_quick_receipt_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_write)],
    _cost_guard: Annotated[AuthUserPublic, Depends(_require_view_cost)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> QuickReceiptResponse:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=CreateQuickReceiptRequest,
    )
    with session_scope(settings) as session:
        return create_quick_receipt(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@purchasing_router.post(
    "/receipts/{receipt_id}/payments",
    response_model=ReceiptPaymentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Lập phiếu chi thanh toán tiếp công nợ nhà cung cấp cho phiếu nhập hàng",
)
async def record_receipt_payment_endpoint(
    receipt_id: Annotated[str, FastApiPath(pattern=_GRN_ID_PATTERN)],
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_write)],
    _cost_guard: Annotated[AuthUserPublic, Depends(_require_view_cost)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ReceiptPaymentResponse:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=CreateReceiptPaymentRequest,
    )
    with session_scope(settings) as session:
        return record_receipt_payment(
            session,
            settings=settings,
            current_user=current_user,
            receipt_id=receipt_id,
            payload=payload,
        )


@purchasing_router.get(
    "/disbursements",
    response_model=SupplierDisbursementListResponse,
    summary="Sổ phiếu chi tiền nhập hàng & hoàn tiền từ nhà cung cấp",
)
def list_supplier_disbursements_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_view)],
    _cost_guard: Annotated[AuthUserPublic, Depends(_require_view_cost)],
    settings: Annotated[Settings, Depends(get_settings)],
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    location_id: str | None = Query(default=None, max_length=36),
    supplier_id: str | None = Query(default=None, max_length=36),
    payment_method: str | None = Query(default=None, max_length=24),
    limit: int = Query(default=100, ge=1, le=300),
) -> SupplierDisbursementListResponse:
    with session_scope(settings) as session:
        return list_supplier_disbursements(
            session,
            settings=settings,
            current_user=current_user,
            start_date=start_date,
            end_date=end_date,
            location_id=location_id,
            supplier_id=supplier_id,
            payment_method=payment_method,
            limit=limit,
        )


@purchasing_router.get(
    "/cashflow-summary",
    response_model=PurchasingCashflowSummaryResponse,
    summary="Tổng hợp dòng tiền thực tế Thu bán hàng – Chi nhập hàng, Công nợ NCC & Vốn tồn kho",
)
def get_purchasing_cashflow_summary_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_view)],
    _cost_guard: Annotated[AuthUserPublic, Depends(_require_view_cost)],
    settings: Annotated[Settings, Depends(get_settings)],
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    preset: CashflowPeriodPreset | None = Query(default=None),
    location_id: str | None = Query(default=None, max_length=36),
) -> PurchasingCashflowSummaryResponse:
    with session_scope(settings) as session:
        return get_purchasing_cashflow_summary(
            session,
            settings=settings,
            current_user=current_user,
            start_date=start_date,
            end_date=end_date,
            preset=preset,
            location_id=location_id,
        )
