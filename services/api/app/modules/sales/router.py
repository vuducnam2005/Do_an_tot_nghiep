from __future__ import annotations

from datetime import date
import json
from typing import Annotated, Any, TypeVar

from fastapi import APIRouter, Depends, Path as FastApiPath, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ValidationError

from app.core.config import Settings, get_settings
from app.core.errors import (
    ErrorResponse,
    InvalidSalesDataError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)
from app.db.session import session_scope
from app.modules.auth.dependencies import (
    require_permission,
    require_sales_write_user,
)
from app.modules.auth.schemas import AuthUserPublic

_require_sales_view = require_permission("sales:view")
_require_sales_operate = require_permission("sales:operate")
# Managers and admins, as for backdating a sale: whoever takes the cash does not cancel its receipt alone.
_require_receipt_reversal = require_permission("sales:import")
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.modules.organization.access import (
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.sales.ai_mapping import suggest_sales_column_mapping
from app.modules.sales.operational_schemas import (
    CancelOperationalSaleRequest,
    CollectSalePaymentRequest,
    ConfirmOperationalSaleRequest,
    CreateOperationalSaleRequest,
    OperationalSaleOrderDetail,
    OperationalSaleOrderListResponse,
    OperationalSaleQuoteResponse,
    OperationalSaleReceiptResponse,
    OperationalSalesWorkspaceResponse,
    PublishOperationalSaleRequest,
    QuoteOperationalSaleRequest,
    ReverseSaleCollectionRequest,
    UpdateOperationalSaleRequest,
)
from app.modules.sales.operational_service import (
    cancel_operational_sale,
    confirm_operational_sale,
    create_operational_sale_draft,
    get_operational_sale_detail,
    get_operational_sale_receipt,
    get_operational_sales_workspace,
    list_operational_sales,
    quote_operational_sale,
    request_operational_sale_publish,
    update_operational_sale_draft,
)
from app.modules.sales.parser import (
    MAX_JSON_COMMAND_BODY_BYTES,
    MAX_JSON_PREVIEW_BODY_BYTES,
)
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sales.repository import (
    export_import_errors_csv,
    get_import_detail,
    get_order_detail,
    list_import_errors,
    list_imports,
    list_mapping_profiles,
    list_orders,
)
from app.modules.sales.sale_collections import collect_sale_payment, reverse_sale_collection
from app.modules.sales.schemas import (
    BatchCommitRequest,
    BatchCommitResponse,
    MappingProfileItem,
    MappingProfileListResponse,
    OrderSortOption,
    SalesEmptyBodyRequest,
    SalesImportCommitResponse,
    SalesImportDetailResponse,
    SalesImportErrorListResponse,
    SalesImportInspectRequest,
    SalesImportInspectResponse,
    SalesImportListResponse,
    SalesImportPreviewRequest,
    SalesImportPreviewResponse,
    SalesOrderDetailResponse,
    SalesOrderListResponse,
    SalesOrderOriginFilter,
    SaveMappingProfileRequest,
    SuggestMappingRequest,
    SuggestMappingResponse,
)
from app.modules.sales.service import (
    create_import_preview,
    create_mapping_profile,
    enqueue_batch_commits,
    enqueue_import_commit,
    enqueue_import_retry,
    inspect_sales_upload,
    update_mapping_profile,
)

ModelT = TypeVar("ModelT", bound=BaseModel)

_ORDER_ID_PATTERN = r"^ord_[0-9a-f]{16,24}$"
_OP_SALE_ID_PATTERN = r"^opso_[0-9a-f]{16,24}$"
_IMPORT_ID_PATTERN = r"^imp_[0-9a-f]{16,24}$"
_MAPPING_PROFILE_ID_PATTERN = r"^smp_[0-9a-f]{16,24}$"

sales_router = APIRouter(
    prefix="/api/v1/sales",
    tags=["Sales Operations"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


def _ensure_json_content_type(request: Request) -> None:
    content_type = request.headers.get("content-type", "")
    media_type = content_type.split(";")[0].strip().lower()
    if media_type != "application/json":
        raise UnsupportedMediaTypeError()


async def read_bounded_json_model(
    request: Request,
    *,
    max_bytes: int,
    model_cls: type[ModelT],
) -> ModelT:
    """Stream and bound request JSON body size before full buffering or Pydantic validation."""
    _ensure_json_content_type(request)

    raw_length = request.headers.get("content-length")
    if raw_length is not None:
        try:
            declared_length = int(raw_length)
        except ValueError:
            raise InvalidSalesDataError("Header Content-Length không hợp lệ.") from None
        if declared_length > max_bytes:
            raise PayloadTooLargeError(
                "Dung lượng yêu cầu vượt quá giới hạn an toàn cho phép."
            )

    chunks: list[bytes] = []
    received = 0
    async for chunk in request.stream():
        if not chunk:
            continue
        received += len(chunk)
        if received > max_bytes:
            raise PayloadTooLargeError(
                "Dung lượng yêu cầu vượt quá giới hạn an toàn cho phép."
            )
        chunks.append(chunk)

    raw_bytes = b"".join(chunks)
    if not raw_bytes.strip():
        raise RequestValidationError(
            [{"loc": ("body",), "msg": "Thiếu dữ liệu JSON đầu vào.", "type": "missing"}]
        )

    try:
        decoded_text = raw_bytes.decode("utf-8")
        parsed_json: Any = json.loads(decoded_text)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RequestValidationError(
            [{"loc": ("body",), "msg": "Dữ liệu JSON không hợp lệ.", "type": "json_invalid"}]
        ) from None

    try:
        return model_cls.model_validate(parsed_json)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from None


def _resolve_wake_callback(request: Request) -> Any:
    worker = getattr(request.app.state, "sales_worker", None)
    if worker is not None and hasattr(worker, "wake"):
        return worker.wake
    return None


@sales_router.get(
    "/orders",
    response_model=SalesOrderListResponse,
    summary="Danh sách đơn hàng bán lẻ đã lưu trong PostgreSQL",
    responses={422: {"model": ErrorResponse}},
)
def get_sales_orders(
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    q: Annotated[str | None, Query(max_length=100)] = None,
    date_from: date | None = None,
    date_to: date | None = None,
    channel: Annotated[str | None, Query(max_length=120)] = None,
    category: Annotated[str | None, Query(max_length=120)] = None,
    location_id: Annotated[str | None, Query(max_length=36)] = None,
    origin: SalesOrderOriginFilter = "ALL",
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    sort: OrderSortOption = "order_date_desc",
) -> SalesOrderListResponse:
    if date_from is not None and date_to is not None and date_from > date_to:
        raise RequestValidationError(
            [
                {
                    "loc": ("query", "date_from"),
                    "msg": "Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc.",
                    "type": "value_error",
                }
            ]
        )
    profile = resolve_sales_source_profile(settings, None)
    norm_loc = location_id.strip() if location_id and location_id.strip() else None
    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=profile.source_namespace,
        )
        if norm_loc:
            assert_location_id_permitted(scope, norm_loc)
        is_scoped_restricted = scope.enforced and not scope.has_all_access
        allowed_channels = scope.allowed_sales_channels if is_scoped_restricted else None
        allowed_location_ids = scope.allowed_location_ids if is_scoped_restricted else None
        requested_location_pk: int | None = None
        force_empty_location = False
        if norm_loc:
            loc_obj = session.scalar(
                select(OrgLocation).where(
                    OrgLocation.source_namespace == profile.source_namespace,
                    OrgLocation.public_id == norm_loc,
                )
            )
            if loc_obj is None:
                force_empty_location = True
            else:
                requested_location_pk = int(loc_obj.id)
        return list_orders(
            session,
            source_namespace=profile.source_namespace,
            q=q,
            date_from=date_from,
            date_to=date_to,
            channel=channel,
            category=category,
            origin=origin,
            allowed_channels=allowed_channels,
            allowed_location_ids=allowed_location_ids,
            requested_location_pk=requested_location_pk,
            force_empty_location=force_empty_location,
            page=page,
            page_size=page_size,
            sort=sort,
        )


@sales_router.get(
    "/orders/{order_id}",
    response_model=SalesOrderDetailResponse,
    summary="Chi tiết một đơn hàng và các dòng sản phẩm từ PostgreSQL",
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def get_sales_order_detail(
    order_id: Annotated[str, FastApiPath(pattern=_ORDER_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SalesOrderDetailResponse:
    profile = resolve_sales_source_profile(settings, None)
    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=profile.source_namespace,
        )
        is_scoped_restricted = scope.enforced and not scope.has_all_access
        allowed_channels = scope.allowed_sales_channels if is_scoped_restricted else None
        allowed_location_ids = scope.allowed_location_ids if is_scoped_restricted else None
        return get_order_detail(
            session,
            source_namespace=profile.source_namespace,
            order_public_id=order_id,
            allowed_channels=allowed_channels,
            allowed_location_ids=allowed_location_ids,
        )


@sales_router.get(
    "/imports",
    response_model=SalesImportListResponse,
    summary="Lịch sử các phiên nhập dữ liệu bán hàng",
    responses={422: {"model": ErrorResponse}},
)
def get_sales_imports(
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 10,
) -> SalesImportListResponse:
    profile = resolve_sales_source_profile(settings, None)
    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=profile.source_namespace,
        )
        created_by_filter = (
            current_user.id if (scope.enforced and not scope.has_all_access) else None
        )
        return list_imports(
            session,
            source_namespace=profile.source_namespace,
            created_by_user_id=created_by_filter,
            page=page,
            page_size=page_size,
        )


@sales_router.post(
    "/imports/inspect",
    response_model=SalesImportInspectResponse,
    summary="Phân tích danh sách sheet, tiêu đề cột và dòng mẫu của tệp CSV/XLSX",
    responses={
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def inspect_sales_import(
    request: Request,
    _: Annotated[AuthUserPublic, Depends(require_sales_write_user)],
) -> SalesImportInspectResponse:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_PREVIEW_BODY_BYTES,
        model_cls=SalesImportInspectRequest,
    )
    return inspect_sales_upload(payload)


@sales_router.get(
    "/imports/mapping-profiles",
    response_model=MappingProfileListResponse,
    summary="Danh sách mẫu ghép cột đã lưu theo nguồn dữ liệu",
)
def get_sales_mapping_profiles(
    _: Annotated[AuthUserPublic, Depends(_require_sales_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MappingProfileListResponse:
    profile = resolve_sales_source_profile(settings, None)
    with session_scope(settings) as session:
        return list_mapping_profiles(
            session,
            source_namespace=profile.source_namespace,
        )


@sales_router.post(
    "/imports/mapping-profiles",
    status_code=status.HTTP_201_CREATED,
    response_model=MappingProfileItem,
    summary="Tạo mẫu ghép cột dùng lại cho lần nhập CSV/XLSX tiếp theo",
    responses={409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def post_sales_mapping_profile(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(require_sales_write_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MappingProfileItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=SaveMappingProfileRequest,
    )
    with session_scope(settings) as session:
        return create_mapping_profile(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@sales_router.put(
    "/imports/mapping-profiles/{profile_id}",
    response_model=MappingProfileItem,
    summary="Cập nhật mẫu ghép cột đã lưu",
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def put_sales_mapping_profile(
    profile_id: Annotated[str, FastApiPath(pattern=_MAPPING_PROFILE_ID_PATTERN)],
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(require_sales_write_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MappingProfileItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=SaveMappingProfileRequest,
    )
    with session_scope(settings) as session:
        return update_mapping_profile(
            session,
            settings=settings,
            current_user=current_user,
            profile_public_id=profile_id,
            payload=payload,
        )


@sales_router.post(
    "/imports/suggest-mapping",
    response_model=SuggestMappingResponse,
    summary="Gợi ý ghép cột có kiểm soát (chỉ gửi tên cột tiêu đề, yêu cầu người dùng xác nhận)",
    responses={422: {"model": ErrorResponse}},
)
async def suggest_sales_import_mapping(
    request: Request,
    _: Annotated[AuthUserPublic, Depends(require_sales_write_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SuggestMappingResponse:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=SuggestMappingRequest,
    )
    return suggest_sales_column_mapping(payload, settings=settings)


@sales_router.post(
    "/imports/preview",
    response_model=SalesImportPreviewResponse,
    summary="Xem trước, chuẩn hóa và kiểm tra lỗi/xung đột tệp CSV/XLSX bán hàng",
    responses={
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def preview_sales_import(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(require_sales_write_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SalesImportPreviewResponse:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_PREVIEW_BODY_BYTES,
        model_cls=SalesImportPreviewRequest,
    )
    with session_scope(settings) as session:
        return create_import_preview(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@sales_router.post(
    "/imports/batch-commit",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=BatchCommitResponse,
    summary="Xác nhận hàng loạt nhiều phiên CSV/XLSX hợp lệ theo thứ tự an toàn",
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def batch_commit_sales_imports(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(require_sales_write_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> BatchCommitResponse:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=BatchCommitRequest,
    )
    wake_cb = _resolve_wake_callback(request)
    with session_scope(settings) as session:
        return enqueue_batch_commits(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
            wake_worker=wake_cb,
        )


def _assert_import_batch_readable(
    session: Session,
    *,
    current_user: AuthUserPublic,
    source_namespace: str,
    import_public_id: str,
) -> None:
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=source_namespace,
    )
    if not (scope.enforced and not scope.has_all_access):
        return
    from app.core.errors import SalesImportForbiddenError
    from app.modules.sales.models import SalesImportBatch

    owner_id = session.scalar(
        select(SalesImportBatch.created_by_user_id).where(
            SalesImportBatch.source_namespace == source_namespace,
            SalesImportBatch.public_id == import_public_id,
        )
    )
    if owner_id is not None and owner_id != current_user.id:
        raise SalesImportForbiddenError(
            "Tài khoản chi nhánh chỉ được xem các phiên nhập dữ liệu do chính mình khởi tạo.",
            error_code="IMPORT_SCOPE_DENIED",
        )


@sales_router.get(
    "/imports/{import_id}",
    response_model=SalesImportDetailResponse,
    summary="Chi tiết trạng thái nhập, xử lý nền và cập nhật báo cáo của phiên nhập",
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def get_sales_import_detail(
    import_id: Annotated[str, FastApiPath(pattern=_IMPORT_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SalesImportDetailResponse:
    profile = resolve_sales_source_profile(settings, None)
    with session_scope(settings) as session:
        _assert_import_batch_readable(
            session,
            current_user=current_user,
            source_namespace=profile.source_namespace,
            import_public_id=import_id,
        )
        return get_import_detail(
            session,
            source_namespace=profile.source_namespace,
            import_public_id=import_id,
        )


@sales_router.get(
    "/imports/{import_id}/errors",
    response_model=SalesImportErrorListResponse,
    summary="Danh sách lỗi theo dòng có phân trang của một phiên nhập CSV/XLSX",
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def get_sales_import_errors(
    import_id: Annotated[str, FastApiPath(pattern=_IMPORT_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> SalesImportErrorListResponse:
    profile = resolve_sales_source_profile(settings, None)
    with session_scope(settings) as session:
        _assert_import_batch_readable(
            session,
            current_user=current_user,
            source_namespace=profile.source_namespace,
            import_public_id=import_id,
        )
        return list_import_errors(
            session,
            source_namespace=profile.source_namespace,
            import_public_id=import_id,
            page=page,
            page_size=page_size,
        )


@sales_router.get(
    "/imports/{import_id}/errors.csv",
    summary="Tải xuống danh sách lỗi theo dòng dưới dạng tệp CSV an toàn (UTF-8 BOM)",
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def download_sales_import_errors_csv(
    import_id: Annotated[str, FastApiPath(pattern=_IMPORT_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    profile = resolve_sales_source_profile(settings, None)
    with session_scope(settings) as session:
        _assert_import_batch_readable(
            session,
            current_user=current_user,
            source_namespace=profile.source_namespace,
            import_public_id=import_id,
        )
        csv_bytes, download_name = export_import_errors_csv(
            session,
            source_namespace=profile.source_namespace,
            import_public_id=import_id,
        )
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{download_name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@sales_router.post(
    "/imports/{import_id}/commit",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=SalesImportCommitResponse,
    summary="Xác nhận nhập phiên CSV đã kiểm tra hợp lệ vào PostgreSQL và xếp hàng publish Gold",
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def commit_sales_import(
    import_id: Annotated[str, FastApiPath(pattern=_IMPORT_ID_PATTERN)],
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(require_sales_write_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SalesImportCommitResponse:
    await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=SalesEmptyBodyRequest,
    )
    wake_cb = _resolve_wake_callback(request)
    with session_scope(settings) as session:
        return enqueue_import_commit(
            session,
            settings=settings,
            current_user=current_user,
            import_public_id=import_id,
            wake_worker=wake_cb,
        )


@sales_router.post(
    "/imports/{import_id}/retry",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=SalesImportCommitResponse,
    summary="Thử lại bước cập nhật báo cáo phân tích cho phiên nhập đã lưu giao dịch",
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def retry_sales_import(
    import_id: Annotated[str, FastApiPath(pattern=_IMPORT_ID_PATTERN)],
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(require_sales_write_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SalesImportCommitResponse:
    await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=SalesEmptyBodyRequest,
    )
    wake_cb = _resolve_wake_callback(request)
    with session_scope(settings) as session:
        return enqueue_import_retry(
            session,
            settings=settings,
            current_user=current_user,
            import_public_id=import_id,
            wake_worker=wake_cb,
        )


@sales_router.get(
    "/operational-workspace",
    response_model=OperationalSalesWorkspaceResponse,
    summary="Không gian bán hàng vận hành mới: cửa hàng, sản phẩm, tồn khả dụng và chính sách làm tròn",
)
def get_operational_workspace_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OperationalSalesWorkspaceResponse:
    with session_scope(settings) as session:
        return get_operational_sales_workspace(
            session, settings=settings, current_user=current_user
        )


@sales_router.post(
    "/operational-orders/quote",
    response_model=OperationalSaleQuoteResponse,
    summary="Tính thử đơn giá theo bảng giá hiệu lực, chiết khấu, thuế GTGT, làm tròn VND và kiểm tra tồn kho",
    responses={422: {"model": ErrorResponse}},
)
async def quote_operational_sale_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OperationalSaleQuoteResponse:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=QuoteOperationalSaleRequest,
    )
    with session_scope(settings) as session:
        return quote_operational_sale(
            session, settings=settings, current_user=current_user, payload=payload
        )


@sales_router.get(
    "/operational-orders",
    response_model=OperationalSaleOrderListResponse,
    summary="Danh sách đơn bán vận hành mới (nháp / đã xuất kho / đã hủy) tách riêng khỏi lịch sử nhập tệp",
    responses={422: {"model": ErrorResponse}},
)
def list_operational_sales_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    status_filter: Annotated[str | None, Query(alias="status", max_length=24)] = None,
    location_id: Annotated[str | None, Query(max_length=36)] = None,
    payment_status: Annotated[str | None, Query(max_length=24)] = None,
    owed_only: bool = False,
    q: Annotated[str | None, Query(max_length=100)] = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> OperationalSaleOrderListResponse:
    if date_from is not None and date_to is not None and date_from > date_to:
        raise RequestValidationError(
            [
                {
                    "loc": ("query", "date_from"),
                    "msg": "Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc.",
                    "type": "value_error",
                }
            ]
        )
    with session_scope(settings) as session:
        return list_operational_sales(
            session,
            settings=settings,
            current_user=current_user,
            status_filter=status_filter,
            location_id=location_id,
            payment_status=payment_status,
            owed_only=owed_only,
            q=q,
            date_from=date_from,
            date_to=date_to,
            page=page,
            page_size=page_size,
        )


@sales_router.post(
    "/operational-orders",
    status_code=status.HTTP_201_CREATED,
    response_model=OperationalSaleOrderDetail,
    summary="Tạo đơn bán nháp (DRAFT) lưu bản chụp cửa hàng, sản phẩm, giá bán và thanh toán thủ công",
    responses={409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def create_operational_sale_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_operate)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OperationalSaleOrderDetail:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=CreateOperationalSaleRequest,
    )
    with session_scope(settings) as session:
        return create_operational_sale_draft(
            session, settings=settings, current_user=current_user, payload=payload
        )


@sales_router.get(
    "/operational-orders/{sale_id}",
    response_model=OperationalSaleOrderDetail,
    summary="Chi tiết đơn bán vận hành, dòng hàng, chứng từ xuất kho và lịch sử sự kiện",
    responses={404: {"model": ErrorResponse}},
)
def get_operational_sale_detail_endpoint(
    sale_id: Annotated[str, FastApiPath(pattern=_OP_SALE_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OperationalSaleOrderDetail:
    with session_scope(settings) as session:
        return get_operational_sale_detail(
            session, settings=settings, current_user=current_user, sale_id=sale_id
        )


@sales_router.patch(
    "/operational-orders/{sale_id}",
    response_model=OperationalSaleOrderDetail,
    summary="Cập nhật đơn bán nháp (chặn bất biến nếu đã chốt xuất kho)",
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def update_operational_sale_endpoint(
    sale_id: Annotated[str, FastApiPath(pattern=_OP_SALE_ID_PATTERN)],
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_operate)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OperationalSaleOrderDetail:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=UpdateOperationalSaleRequest,
    )
    with session_scope(settings) as session:
        return update_operational_sale_draft(
            session,
            settings=settings,
            current_user=current_user,
            sale_id=sale_id,
            payload=payload,
        )


@sales_router.post(
    "/operational-orders/{sale_id}/confirm",
    response_model=OperationalSaleOrderDetail,
    summary="Xác nhận đơn bán, xuất kho nguyên tử và xếp hàng cập nhật số liệu Tổng quan",
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def confirm_operational_sale_endpoint(
    sale_id: Annotated[str, FastApiPath(pattern=_OP_SALE_ID_PATTERN)],
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_operate)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OperationalSaleOrderDetail:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=ConfirmOperationalSaleRequest,
    )
    wake_cb = _resolve_wake_callback(request)
    with session_scope(settings) as session:
        return confirm_operational_sale(
            session,
            settings=settings,
            current_user=current_user,
            sale_id=sale_id,
            payload=payload,
            wake_worker=wake_cb,
        )


@sales_router.post(
    "/operational-orders/{sale_id}/cancel",
    response_model=OperationalSaleOrderDetail,
    summary="Hủy đơn bán nháp (không ảnh hưởng tồn kho, chặn nếu đã xác nhận)",
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def cancel_operational_sale_endpoint(
    sale_id: Annotated[str, FastApiPath(pattern=_OP_SALE_ID_PATTERN)],
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_operate)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OperationalSaleOrderDetail:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=CancelOperationalSaleRequest,
    )
    with session_scope(settings) as session:
        return cancel_operational_sale(
            session,
            settings=settings,
            current_user=current_user,
            sale_id=sale_id,
            payload=payload,
        )


@sales_router.post(
    "/operational-orders/{sale_id}/collections",
    response_model=OperationalSaleOrderDetail,
    summary="Ghi phiếu thu cho đơn đã bán nhưng chưa thu đủ tiền",
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def collect_sale_payment_endpoint(
    sale_id: Annotated[str, FastApiPath(pattern=_OP_SALE_ID_PATTERN)],
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_operate)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OperationalSaleOrderDetail:
    payload = await read_bounded_json_model(
        request, max_bytes=MAX_JSON_COMMAND_BODY_BYTES, model_cls=CollectSalePaymentRequest
    )
    with session_scope(settings) as session:
        return collect_sale_payment(
            session, settings=settings, current_user=current_user, sale_id=sale_id, payload=payload
        )


@sales_router.post(
    "/operational-orders/{sale_id}/collections/{collection_id}/reverse",
    response_model=OperationalSaleOrderDetail,
    summary="Đảo một phiếu thu ghi nhầm bằng phiếu mới",
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def reverse_sale_collection_endpoint(
    sale_id: Annotated[str, FastApiPath(pattern=_OP_SALE_ID_PATTERN)],
    collection_id: Annotated[str, FastApiPath(pattern=r"^opsc_[0-9a-f]{16}$")],
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_receipt_reversal)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OperationalSaleOrderDetail:
    payload = await read_bounded_json_model(
        request, max_bytes=MAX_JSON_COMMAND_BODY_BYTES, model_cls=ReverseSaleCollectionRequest
    )
    with session_scope(settings) as session:
        return reverse_sale_collection(
            session,
            settings=settings,
            current_user=current_user,
            sale_id=sale_id,
            collection_id=collection_id,
            payload=payload,
        )


@sales_router.post(
    "/operational-orders/{sale_id}/publish",
    response_model=OperationalSaleOrderDetail,
    summary="Kích hoạt hoặc thử lại bước cập nhật báo cáo Tổng quan cho đơn bán đã xác nhận",
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def publish_operational_sale_endpoint(
    sale_id: Annotated[str, FastApiPath(pattern=_OP_SALE_ID_PATTERN)],
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_operate)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OperationalSaleOrderDetail:
    await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=PublishOperationalSaleRequest,
    )
    wake_cb = _resolve_wake_callback(request)
    with session_scope(settings) as session:
        return request_operational_sale_publish(
            session,
            settings=settings,
            current_user=current_user,
            sale_id=sale_id,
            wake_worker=wake_cb,
        )


@sales_router.get(
    "/operational-orders/{sale_id}/receipt",
    response_model=OperationalSaleReceiptResponse,
    summary="Dữ liệu in hóa đơn bán lẻ & phiếu xuất kho chuẩn tiếng Việt",
    responses={404: {"model": ErrorResponse}},
)
def get_operational_sale_receipt_endpoint(
    sale_id: Annotated[str, FastApiPath(pattern=_OP_SALE_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_sales_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OperationalSaleReceiptResponse:
    with session_scope(settings) as session:
        return get_operational_sale_receipt(
            session, settings=settings, current_user=current_user, sale_id=sale_id
        )
