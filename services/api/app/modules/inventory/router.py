from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path as FastApiPath, Query, Request, Response, status

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.db.session import session_scope
from app.modules.analytics.xlsx_writer import XLSX_MEDIA_TYPE
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.inventory.lot_schemas import (
    CreateOrAssignLotRequest,
    ExpiryBucketCode,
    InventoryLotItem,
    InventoryLotsListResponse,
    LotCsvImportCommitRequest,
    LotCsvImportCommitResponse,
    LotCsvImportPreviewRequest,
    LotCsvImportPreviewResponse,
    UpdateLotStatusRequest,
)
from app.modules.inventory.lot_service import (
    commit_inventory_lots_csv,
    create_or_assign_inventory_lot,
    list_inventory_lots,
    preview_inventory_lots_csv,
    update_inventory_lot_status,
)
from app.modules.inventory.schemas import (
    CreateAdjustmentDocRequest,
    CreateStocktakeRequest,
    CreateTransferRequest,
    CutoverResponse,
    DashboardInventoryOverviewSummary,
    CancelTransferRequest,
    DispatchTransferRequest,
    TransferLotOptionsResponse,
    LedgerStockLevelFilter,
    PostStocktakeRequest,
    QuickExecuteTransferRequest,
    QuickExecuteTransferResponse,
    ReceiveTransferRequest,
    ReverseAdjustmentDocRequest,
    StageCutoverRequest,
    StockAdjustmentDocItem,
    StockAdjustmentDocsListResponse,
    StockBalanceDetailResponse,
    StockBalancesListResponse,
    StockMovementsListResponse,
    StockReconcileResponse,
    StockTransferItem,
    StockTransferListResponse,
    StockWorkspaceResponse,
    StocktakeListResponse,
    StocktakeSessionItem,
)
from app.modules.inventory.service import (
    apply_opening_cutover,
    create_adjustment_doc,
    create_stocktake_session,
    create_transfer,
    cancel_transfer,
    dispatch_transfer,
    get_transfer_lot_options,
    export_stock_balances_xlsx,
    get_cutover_status,
    get_dashboard_inventory_overview_summary,
    get_inventory_workspace,
    get_stock_balance_detail,
    get_stock_reconciliation,
    get_stocktake_detail,
    get_transfer_detail,
    list_adjustment_docs,
    list_stock_balances,
    list_stock_movements,
    list_stocktakes,
    list_transfers,
    post_stocktake_session,
    quick_execute_transfer,
    receive_transfer,
    reverse_adjustment_doc,
    stage_opening_cutover,
)
from app.modules.products.parser import MAX_PRODUCT_JSON_COMMAND_BYTES
from app.modules.products.router import _read_bounded_json

_LOC_ID_PATTERN = r"^loc_[0-9a-f]{12,24}$"
_PROD_REF_PATTERN = r"^[A-Za-z0-9._:-]{1,128}$"
_CUTOVER_ID_PATTERN = r"^scut_[0-9a-f]{16,24}$"
_STOCKTAKE_ID_PATTERN = r"^stk_[0-9a-f]{16,24}$"
_TRANSFER_ID_PATTERN = r"^trf_[0-9a-f]{16,24}$"
_DOC_ID_PATTERN = r"^sdoc_[0-9a-f]{16,24}$"
_LOT_ID_PATTERN = r"^lot_[0-9a-f]{16,24}$"

_require_inventory_view = require_permission("inventory:view")
_require_inventory_adjust = require_permission("inventory:adjust")

stock_ledger_router = APIRouter(
    prefix="/api/v1/inventory",
    tags=["Inventory Operations"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


@stock_ledger_router.get(
    "/workspace",
    response_model=StockWorkspaceResponse,
    summary="Không gian tổng quan sổ kho, trạng thái mở sổ, hàng đang chuyển và tỷ lệ hết hàng",
)
def get_inventory_workspace_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> StockWorkspaceResponse:
    with session_scope(settings) as session:
        return get_inventory_workspace(session, settings=settings, current_user=current_user)


@stock_ledger_router.get(
    "/overview-summary",
    response_model=DashboardInventoryOverviewSummary,
    summary="Tóm tắt tồn kho khả dụng, hàng đang chuyển, cảnh báo tồn thấp và lợi nhuận gộp cho khối D18 Tổng quan",
)
def get_inventory_overview_summary_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=36),
    category: str | None = Query(default=None, max_length=120),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
) -> DashboardInventoryOverviewSummary:
    with session_scope(settings) as session:
        return get_dashboard_inventory_overview_summary(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            category=category,
            start_date=start_date,
            end_date=end_date,
        )


@stock_ledger_router.get(
    "/balances",
    response_model=StockBalancesListResponse,
    summary="Danh sách số dư sổ kho theo (địa điểm, sản phẩm) với tìm kiếm và bộ lọc",
)
def list_stock_balances_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    q: str | None = Query(default=None, max_length=120),
    location_id: str | None = Query(default=None, max_length=36),
    category: str | None = Query(default=None, max_length=120),
    stock_level: LedgerStockLevelFilter = Query(default="ALL"),
    page: int = Query(default=1, ge=1, le=5000),
    page_size: int = Query(default=20, ge=1, le=100),
) -> StockBalancesListResponse:
    with session_scope(settings) as session:
        return list_stock_balances(
            session,
            settings=settings,
            current_user=current_user,
            q=q,
            location_id=location_id,
            category=category,
            stock_level=stock_level,
            page=page,
            page_size=page_size,
        )


@stock_ledger_router.get(
    "/export.xlsx",
    summary="Xuất báo cáo tồn kho sổ kho chuẩn Excel (.xlsx) kèm ảnh sản phẩm và mã SP0001...",
)
def export_stock_balances_xlsx_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    q: str | None = Query(default=None, max_length=120),
    location_id: str | None = Query(default=None, max_length=36),
    category: str | None = Query(default=None, max_length=120),
    stock_level: LedgerStockLevelFilter = Query(default="ALL"),
) -> Response:
    with session_scope(settings) as session:
        xlsx_bytes, safe_filename, snap_token = export_stock_balances_xlsx(
            session,
            settings=settings,
            current_user=current_user,
            q=q,
            location_id=location_id,
            category=category,
            stock_level=stock_level,
        )
    return Response(
        content=xlsx_bytes,
        media_type=XLSX_MEDIA_TYPE,
        headers={
            "Content-Disposition": f'attachment; filename="{safe_filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
            "X-Report-Snapshot-Token": snap_token,
        },
    )


@stock_ledger_router.get(
    "/balances/{location_id}/{product_id}",
    response_model=StockBalanceDetailResponse,
    summary="Chi tiết sổ kho, nhật ký phát sinh, lịch sử snapshot và phiếu nhận hàng tại một kho/sản phẩm",
)
def get_stock_balance_detail_endpoint(
    location_id: Annotated[str, FastApiPath(pattern=_LOC_ID_PATTERN)],
    product_id: Annotated[str, FastApiPath(pattern=_PROD_REF_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> StockBalanceDetailResponse:
    with session_scope(settings) as session:
        return get_stock_balance_detail(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            product_ref=product_id,
        )


@stock_ledger_router.get(
    "/movements",
    response_model=StockMovementsListResponse,
    summary="Sổ nhật ký biến động tồn kho phân trang theo địa điểm, sản phẩm và loại chứng từ",
)
def list_stock_movements_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=36),
    product_id: str | None = Query(default=None, max_length=128),
    movement_type: str | None = Query(default=None, max_length=32),
    q: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1, le=5000),
    page_size: int = Query(default=25, ge=1, le=100),
) -> StockMovementsListResponse:
    with session_scope(settings) as session:
        return list_stock_movements(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            product_ref=product_id,
            movement_type=movement_type,
            q=q,
            page=page,
            page_size=page_size,
        )


@stock_ledger_router.get(
    "/cutover",
    response_model=CutoverResponse,
    summary="Trạng thái kỳ mở sổ đầu kỳ từ ảnh chụp tồn kho",
)
def get_cutover_status_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CutoverResponse:
    with session_scope(settings) as session:
        return get_cutover_status(session, settings=settings, current_user=current_user)


@stock_ledger_router.post(
    "/cutover/stage",
    response_model=CutoverResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Chuẩn bị và đối soát số dư mở sổ trước khi áp dụng (admin/manager ALL_LOCATIONS)",
)
async def stage_cutover_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_adjust)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CutoverResponse:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=StageCutoverRequest,
    )
    with session_scope(settings) as session:
        return stage_opening_cutover(
            session, settings=settings, current_user=current_user, payload=payload
        )


@stock_ledger_router.post(
    "/cutover/{cutover_id}/apply",
    response_model=CutoverResponse,
    summary="Áp dụng kỳ mở sổ đã đối soát khớp 100% (admin/manager ALL_LOCATIONS)",
)
def apply_cutover_endpoint(
    cutover_id: Annotated[str, FastApiPath(pattern=_CUTOVER_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_adjust)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CutoverResponse:
    with session_scope(settings) as session:
        return apply_opening_cutover(
            session, settings=settings, current_user=current_user, cutover_id=cutover_id
        )


@stock_ledger_router.get(
    "/reconcile",
    response_model=StockReconcileResponse,
    summary="Đối soát phương trình Tồn đầu + Phát sinh = Tồn cuối và cân bằng hàng đang chuyển",
)
def get_stock_reconciliation_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> StockReconcileResponse:
    with session_scope(settings) as session:
        return get_stock_reconciliation(session, settings=settings, current_user=current_user)


@stock_ledger_router.get(
    "/stocktakes",
    response_model=StocktakeListResponse,
    summary="Danh sách phiếu kiểm kê thực tế theo đơn vị/kho",
)
def list_stocktakes_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> StocktakeListResponse:
    with session_scope(settings) as session:
        return list_stocktakes(session, settings=settings, current_user=current_user)


@stock_ledger_router.post(
    "/stocktakes",
    response_model=StocktakeSessionItem,
    status_code=status.HTTP_201_CREATED,
    summary="Lập phiếu kiểm kê tồn kho thực tế ở trạng thái Nháp",
)
async def create_stocktake_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_adjust)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> StocktakeSessionItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=CreateStocktakeRequest,
    )
    with session_scope(settings) as session:
        return create_stocktake_session(
            session, settings=settings, current_user=current_user, payload=payload
        )


@stock_ledger_router.get(
    "/stocktakes/{stocktake_id}",
    response_model=StocktakeSessionItem,
    summary="Chi tiết phiếu kiểm kê thực tế",
)
def get_stocktake_detail_endpoint(
    stocktake_id: Annotated[str, FastApiPath(pattern=_STOCKTAKE_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> StocktakeSessionItem:
    with session_scope(settings) as session:
        return get_stocktake_detail(
            session, settings=settings, current_user=current_user, stocktake_id=stocktake_id
        )


@stock_ledger_router.post(
    "/stocktakes/{stocktake_id}/post",
    response_model=StocktakeSessionItem,
    summary="Ghi sổ điều chỉnh kiểm kê vào sổ cái tồn kho (idempotent, kiểm tra lệch sổ sách)",
)
async def post_stocktake_endpoint(
    request: Request,
    stocktake_id: Annotated[str, FastApiPath(pattern=_STOCKTAKE_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_adjust)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> StocktakeSessionItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=PostStocktakeRequest,
    )
    with session_scope(settings) as session:
        return post_stocktake_session(
            session,
            settings=settings,
            current_user=current_user,
            stocktake_id=stocktake_id,
            payload=payload,
        )


@stock_ledger_router.get(
    "/transfers",
    response_model=StockTransferListResponse,
    summary="Danh sách phiếu chuyển kho nội bộ và phiếu nhận hàng kèm theo",
)
def list_transfers_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    finished_lines: Annotated[
        bool, Query(description="Tắt để phiếu đã xong không kèm dòng hàng; xem dòng hàng ở chi tiết phiếu")
    ] = True,
) -> StockTransferListResponse:
    with session_scope(settings) as session:
        return list_transfers(
            session, settings=settings, current_user=current_user, finished_lines=finished_lines
        )


@stock_ledger_router.post(
    "/transfers",
    response_model=StockTransferItem,
    status_code=status.HTTP_201_CREATED,
    summary="Lập phiếu chuyển kho giữa hai đơn vị ở trạng thái Nháp",
)
async def create_transfer_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_adjust)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> StockTransferItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=CreateTransferRequest,
    )
    with session_scope(settings) as session:
        return create_transfer(
            session, settings=settings, current_user=current_user, payload=payload
        )


@stock_ledger_router.post(
    "/transfers/quick-execute",
    response_model=QuickExecuteTransferResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Duyệt & điều chuyển kho 1 chạm (tự chọn lô FEFO, cập nhật tồn 2 kho nguyên tử, chi mua mới 0 ₫)",
)
async def quick_execute_transfer_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_adjust)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> QuickExecuteTransferResponse:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=QuickExecuteTransferRequest,
    )
    with session_scope(settings) as session:
        return quick_execute_transfer(
            session, settings=settings, current_user=current_user, payload=payload
        )


@stock_ledger_router.get(
    "/transfers/{transfer_id}",
    response_model=StockTransferItem,
    summary="Chi tiết phiếu chuyển kho và lịch sử phiếu nhận hàng",
)
def get_transfer_detail_endpoint(
    transfer_id: Annotated[str, FastApiPath(pattern=_TRANSFER_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> StockTransferItem:
    with session_scope(settings) as session:
        return get_transfer_detail(
            session, settings=settings, current_user=current_user, transfer_id=transfer_id
        )


@stock_ledger_router.get(
    "/transfers/{transfer_id}/lot-options",
    response_model=TransferLotOptionsResponse,
    summary="Các lô có thể xuất cho phiếu nháp và cách phân bổ gợi ý (hạn sớm nhất trước)",
)
def get_transfer_lot_options_endpoint(
    transfer_id: Annotated[str, FastApiPath(pattern=_TRANSFER_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TransferLotOptionsResponse:
    with session_scope(settings) as session:
        return get_transfer_lot_options(
            session, settings=settings, current_user=current_user, transfer_id=transfer_id
        )


@stock_ledger_router.post(
    "/transfers/{transfer_id}/cancel",
    response_model=StockTransferItem,
    summary="Hủy phiếu nháp, hoặc gọi phần hàng đang chuyển quay về kho gửi cùng đúng lô và giá vốn",
)
async def cancel_transfer_endpoint(
    request: Request,
    transfer_id: Annotated[str, FastApiPath(pattern=_TRANSFER_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_adjust)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> StockTransferItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=CancelTransferRequest,
    )
    with session_scope(settings) as session:
        return cancel_transfer(
            session,
            settings=settings,
            current_user=current_user,
            transfer_id=transfer_id,
            payload=payload,
        )


@stock_ledger_router.post(
    "/transfers/{transfer_id}/dispatch",
    response_model=StockTransferItem,
    summary="Xuất hàng khỏi kho nguồn sang trạng thái đang vận chuyển (IN_TRANSIT)",
)
async def dispatch_transfer_endpoint(
    request: Request,
    transfer_id: Annotated[str, FastApiPath(pattern=_TRANSFER_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_adjust)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> StockTransferItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=DispatchTransferRequest,
    )
    with session_scope(settings) as session:
        return dispatch_transfer(
            session,
            settings=settings,
            current_user=current_user,
            transfer_id=transfer_id,
            payload=payload,
        )


@stock_ledger_router.post(
    "/transfers/{transfer_id}/receive",
    response_model=StockTransferItem,
    summary="Nhận hàng từng phần hoặc toàn phần tại kho đích và xử lý chênh lệch đi đường",
)
async def receive_transfer_endpoint(
    request: Request,
    transfer_id: Annotated[str, FastApiPath(pattern=_TRANSFER_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_adjust)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> StockTransferItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=ReceiveTransferRequest,
    )
    with session_scope(settings) as session:
        return receive_transfer(
            session,
            settings=settings,
            current_user=current_user,
            transfer_id=transfer_id,
            payload=payload,
        )


@stock_ledger_router.get(
    "/documents",
    response_model=StockAdjustmentDocsListResponse,
    summary="Danh sách chứng từ xuất hủy, điều chỉnh chênh lệch và đảo bút toán",
)
def list_adjustment_docs_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> StockAdjustmentDocsListResponse:
    with session_scope(settings) as session:
        return list_adjustment_docs(session, settings=settings, current_user=current_user)


@stock_ledger_router.post(
    "/documents",
    response_model=StockAdjustmentDocItem,
    status_code=status.HTTP_201_CREATED,
    summary="Lập chứng từ xuất hủy / hư hỏng hoặc điều chỉnh chênh lệch kho",
)
async def create_adjustment_doc_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_adjust)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> StockAdjustmentDocItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=CreateAdjustmentDocRequest,
    )
    with session_scope(settings) as session:
        return create_adjustment_doc(
            session, settings=settings, current_user=current_user, payload=payload
        )


@stock_ledger_router.post(
    "/documents/{doc_id}/reverse",
    response_model=StockAdjustmentDocItem,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo chứng từ đảo bút toán bất biến cho chứng từ điều chỉnh/hủy hỏng trước đó",
)
async def reverse_adjustment_doc_endpoint(
    request: Request,
    doc_id: Annotated[str, FastApiPath(pattern=_DOC_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_adjust)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> StockAdjustmentDocItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=ReverseAdjustmentDocRequest,
    )
    with session_scope(settings) as session:
        return reverse_adjustment_doc(
            session,
            settings=settings,
            current_user=current_user,
            doc_id=doc_id,
            payload=payload,
        )


@stock_ledger_router.get(
    "/lots",
    response_model=InventoryLotsListResponse,
    summary="Danh sách lô hàng, hạn sử dụng theo phân nhóm loại trừ và tồn kho chưa gắn lô",
)
def list_inventory_lots_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=40),
    product_id: str | None = Query(default=None, max_length=128),
    bucket: ExpiryBucketCode | None = Query(default=None),
    q: str | None = Query(default=None, max_length=120),
    include_depleted: bool = Query(default=False),
    short_days: int = Query(default=7, ge=1, le=30),
    medium_days: int = Query(default=30, ge=8, le=180),
    page: int = Query(default=1, ge=1, le=5000),
    page_size: int = Query(default=20, ge=1, le=100),
) -> InventoryLotsListResponse:
    with session_scope(settings) as session:
        return list_inventory_lots(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            product_id=product_id,
            bucket=bucket,
            q=q,
            include_depleted=include_depleted,
            short_days=short_days,
            medium_days=medium_days,
            page=page,
            page_size=page_size,
        )


@stock_ledger_router.post(
    "/lots",
    response_model=InventoryLotItem,
    status_code=status.HTTP_201_CREATED,
    summary="Ghi nhận hoặc gắn thông tin lô và hạn sử dụng đối soát theo tồn kho hiện có",
)
async def create_inventory_lot_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_adjust)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> InventoryLotItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=CreateOrAssignLotRequest,
    )
    with session_scope(settings) as session:
        item, _replayed = create_or_assign_inventory_lot(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )
        return item


@stock_ledger_router.post(
    "/lots/{lot_id}/status",
    response_model=InventoryLotItem,
    summary="Cách ly, mở lại hoặc ghi nhận kiểm tra hạn sử dụng của lô hàng",
)
async def update_inventory_lot_status_endpoint(
    request: Request,
    lot_id: Annotated[str, FastApiPath(pattern=_LOT_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_adjust)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> InventoryLotItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=UpdateLotStatusRequest,
    )
    with session_scope(settings) as session:
        return update_inventory_lot_status(
            session,
            settings=settings,
            current_user=current_user,
            lot_public_id=lot_id,
            payload=payload,
        )


@stock_ledger_router.post(
    "/lots/import/preview",
    response_model=LotCsvImportPreviewResponse,
    summary="Xem trước và kiểm tra hợp lệ tệp CSV nhập lô & hạn sử dụng",
)
async def preview_inventory_lots_csv_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_adjust)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> LotCsvImportPreviewResponse:
    payload = await _read_bounded_json(
        request,
        max_bytes=1_600_000,
        model_cls=LotCsvImportPreviewRequest,
    )
    with session_scope(settings) as session:
        return preview_inventory_lots_csv(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@stock_ledger_router.post(
    "/lots/import/commit",
    response_model=LotCsvImportCommitResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ghi nhận chính thức các lô hàng hợp lệ từ tệp CSV (có chống gửi trùng)",
)
async def commit_inventory_lots_csv_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_adjust)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> LotCsvImportCommitResponse:
    payload = await _read_bounded_json(
        request,
        max_bytes=1_600_000,
        model_cls=LotCsvImportCommitRequest,
    )
    with session_scope(settings) as session:
        return commit_inventory_lots_csv(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )
