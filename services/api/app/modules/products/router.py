from __future__ import annotations

from datetime import date, datetime, timezone
import json
from typing import Annotated, Any, Literal, TypeVar

from fastapi import APIRouter, Depends, Path as FastApiPath, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse
from pydantic import BaseModel, ValidationError
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.core.errors import (
    AppServiceError,
    ErrorResponse,
    InvalidProductDataError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)
from app.db.session import session_scope
from app.modules.analytics.product_catalog_xlsx import (
    gather_product_catalog_export_bundle,
    render_product_catalog_xlsx_bytes,
)
from app.modules.analytics.xlsx_writer import XLSX_MEDIA_TYPE
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.media_utils import (
    CachedMediaEntry,
    build_media_etag,
    check_etag_not_modified,
    get_cached_media_entry,
    resolve_safe_commerce_path,
    set_cached_media_entry,
)
from app.modules.commerce.models import CommerceProductMedia
from app.modules.products.parser import (
    MAX_PRODUCT_JSON_COMMAND_BYTES,
    MAX_PRODUCT_JSON_PREVIEW_BYTES,
)
from app.modules.products.pricing import vietnam_today
from app.modules.products.repository import (
    get_product_detail,
    list_category_tree,
    list_inventory,
    list_inventory_history,
    list_inventory_import_errors,
    list_price_lists,
    list_product_import_errors,
    list_products,
    resolve_effective_price,
)
from app.modules.products.schemas import (
    CategoryTreeItem,
    CategoryTreeResponse,
    CreateCategoryRequest,
    CreateInventoryAdjustmentRequest,
    CreatePriceListRequest,
    CreateProductRequest,
    CreateVariantRequest,
    EffectivePriceResponse,
    IncompleteProductFilter,
    InventoryAdjustmentResponse,
    InventoryHistoryResponse,
    InventoryImportCommitRequest,
    InventoryImportCommitResponse,
    InventoryImportErrorListResponse,
    InventoryImportPreviewRequest,
    InventoryImportPreviewResponse,
    InventoryListResponse,
    MarginBandFilter,
    PriceListCollectionResponse,
    PriceListItemEntry,
    PriceListSummary,
    ProductDetailResponse,
    ProductEmptyBodyRequest,
    ProductImportCommitResponse,
    ProductImportErrorListResponse,
    ProductImportPreviewRequest,
    ProductImportPreviewResponse,
    ProductListResponse,
    ProductSortOption,
    ProductStatus,
    ProductSummaryItem,
    ProductVariantItem,
    PublishedOnlineFilter,
    StockLevelFilter,
    UpdateCategoryRequest,
    UpdateProductRequest,
    UpdateVariantRequest,
    EndPriceListItemRequest,
    EndPriceListItemResponse,
    ReplacePriceListItemRequest,
    UpsertPriceListItemRequest,
)
from app.modules.products.service import (
    adjust_inventory,
    commit_inventory_import_preview,
    commit_product_import_preview,
    create_category,
    create_inventory_import_preview,
    create_price_list,
    create_product,
    create_product_import_preview,
    create_product_variant,
    export_catalog_csv,
    update_category,
    update_product,
    update_product_variant,
    end_price_list_item,
    replace_price_list_item,
    upsert_price_list_item,
)
from app.modules.sales.profiles import resolve_sales_source_profile

ModelT = TypeVar("ModelT", bound=BaseModel)

_PRODUCT_REF_PATTERN = r"^[A-Za-z0-9._:-]{1,128}$"
_CATEGORY_ID_PATTERN = r"^cat_[0-9a-f]{16,20}$"
_VARIANT_ID_PATTERN = r"^var_[0-9a-f]{16,20}$"
_PRICE_LIST_ID_PATTERN = r"^prl_[0-9a-f]{16,20}$"
_PRICE_ITEM_ID_PATTERN = r"^pli_[0-9a-f]{16,20}$"
_IMPORT_ID_PATTERN = r"^pip_[0-9a-f]{16,24}$"
_INVENTORY_IMPORT_ID_PATTERN = r"^iib_[0-9a-f]{16,24}$"

_require_products_view = require_permission("products:view")
_require_products_write = require_permission("products:write")
_require_inventory_view = require_permission("inventory:view")
_require_inventory_adjust = require_permission("inventory:adjust")

products_router = APIRouter(
    prefix="/api/v1/products",
    tags=["Product Catalog"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)

inventory_router = APIRouter(
    prefix="/api/v1/inventory",
    tags=["Inventory Operations"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


async def _read_bounded_json(
    request: Request,
    *,
    max_bytes: int,
    model_cls: type[ModelT],
) -> ModelT:
    content_type = request.headers.get("content-type", "")
    media_type = content_type.split(";")[0].strip().lower()
    if media_type != "application/json":
        raise UnsupportedMediaTypeError()

    raw_length = request.headers.get("content-length")
    if raw_length is not None:
        try:
            declared = int(raw_length)
        except ValueError:
            raise InvalidProductDataError("Header Content-Length không hợp lệ.") from None
        if declared > max_bytes:
            raise PayloadTooLargeError("Dung lượng yêu cầu vượt quá giới hạn cho phép.")

    chunks: list[bytes] = []
    received = 0
    async for chunk in request.stream():
        received += len(chunk)
        if received > max_bytes:
            raise PayloadTooLargeError("Dung lượng yêu cầu vượt quá giới hạn cho phép.")
        chunks.append(chunk)

    raw_bytes = b"".join(chunks)
    if not raw_bytes:
        raw_payload: Any = {}
    else:
        try:
            raw_payload = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise InvalidProductDataError("Nội dung JSON không hợp lệ.") from None

    try:
        return model_cls.model_validate(raw_payload)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from None


@products_router.get(
    "",
    response_model=ProductListResponse,
    summary="Danh sách sản phẩm theo tìm kiếm, danh mục, nhóm biên lợi nhuận, chi nhánh và phân trang",
)
def get_products_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_products_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    q: str | None = Query(default=None, max_length=120),
    category: str | None = Query(default=None, max_length=120),
    status_filter: ProductStatus | None = Query(default=None, alias="status"),
    attention_only: bool = Query(default=False),
    margin_band: MarginBandFilter = Query(default="ALL"),
    stock_level: StockLevelFilter = Query(default="ALL"),
    published_filter: PublishedOnlineFilter = Query(default="ALL"),
    incomplete: IncompleteProductFilter = Query(default="ALL"),
    location_id: str | None = Query(default=None, max_length=32),
    sort: ProductSortOption = Query(default="name_asc"),
    page: int = Query(default=1, ge=1, le=5000),
    page_size: int = Query(default=20, ge=1, le=100),
) -> ProductListResponse:
    profile = resolve_sales_source_profile(settings, None)
    with session_scope(settings) as session:
        return list_products(
            session,
            source_namespace=profile.source_namespace,
            q=q,
            category=category,
            status_filter=status_filter,
            attention_only=attention_only,
            margin_band=margin_band,
            stock_level=stock_level,
            published_filter=published_filter,
            incomplete=incomplete,
            location_id=location_id,
            sort=sort,
            page=page,
            page_size=page_size,
            current_user=current_user,
        )


@products_router.post(
    "",
    response_model=ProductSummaryItem,
    status_code=status.HTTP_201_CREATED,
    summary="Thêm sản phẩm mới vào danh mục (admin/manager)",
)
async def create_product_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_products_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProductSummaryItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=CreateProductRequest,
    )
    with session_scope(settings) as session:
        return create_product(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@products_router.get(
    "/media/{media_id}/{variant}",
    summary="Phục vụ ảnh sản phẩm cho nhân viên nội bộ có quyền xem danh mục",
)
def get_product_media_endpoint(
    request: Request,
    media_id: Annotated[str, FastApiPath(pattern=r"^cmed_[0-9a-f]{16,24}$")],
    variant: Literal["main", "thumb"],
    current_user: Annotated[AuthUserPublic, Depends(_require_products_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    ns = resolve_sales_source_profile(settings).source_namespace
    cached = get_cached_media_entry(settings, source_namespace=ns, media_id=media_id)
    if cached is None:
        with session_scope(settings) as session:
            media = session.scalar(
                select(CommerceProductMedia).where(
                    CommerceProductMedia.source_namespace == ns,
                    CommerceProductMedia.public_id == media_id,
                )
            )
            if media is None:
                raise AppServiceError(404, "MEDIA_NOT_FOUND", "Không tìm thấy ảnh sản phẩm.")
            cached = CachedMediaEntry(
                storage_relpath=media.storage_relpath,
                thumbnail_relpath=media.thumbnail_relpath,
                mime_type=media.mime_type or "image/webp",
                sha256_hex=media.sha256_hex or media.public_id,
                is_public_online=False,
            )
        set_cached_media_entry(settings, source_namespace=ns, media_id=media_id, entry=cached)

    etag = build_media_etag(cached.sha256_hex, variant)
    cache_headers = {
        "Cache-Control": "private, max-age=3600, stale-while-revalidate=86400",
        "ETag": etag,
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'",
    }
    if check_etag_not_modified(request.headers.get("if-none-match"), etag):
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=cache_headers)

    rel = cached.storage_relpath if variant == "main" else cached.thumbnail_relpath
    abs_path = resolve_safe_commerce_path(settings, rel)
    if not abs_path.is_file():
        raise AppServiceError(404, "MEDIA_FILE_MISSING", "Tệp ảnh sản phẩm không tồn tại trên hệ thống.")
    return FileResponse(
        path=abs_path,
        media_type=cached.mime_type,
        headers=cache_headers,
    )


@products_router.post(
    "/preview",
    response_model=ProductImportPreviewResponse,
    summary="Kiểm tra trước tệp CSV danh mục sản phẩm & tồn kho ban đầu (admin/manager)",
)
async def preview_products_csv_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_products_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProductImportPreviewResponse:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_PREVIEW_BYTES,
        model_cls=ProductImportPreviewRequest,
    )
    with session_scope(settings) as session:
        return create_product_import_preview(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@products_router.post(
    "/preview/{import_id}/commit",
    response_model=ProductImportCommitResponse,
    summary="Xác nhận nhập danh mục sản phẩm từ phiên xem trước (admin/manager)",
)
async def commit_products_csv_endpoint(
    request: Request,
    import_id: Annotated[str, FastApiPath(pattern=_IMPORT_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_products_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProductImportCommitResponse:
    await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=ProductEmptyBodyRequest,
    )
    with session_scope(settings) as session:
        return commit_product_import_preview(
            session,
            settings=settings,
            current_user=current_user,
            import_id=import_id,
        )


@products_router.get(
    "/preview/{import_id}/errors",
    response_model=ProductImportErrorListResponse,
    summary="Lấy danh sách lỗi từng dòng của phiên kiểm tra CSV sản phẩm",
)
def get_product_preview_errors_endpoint(
    import_id: Annotated[str, FastApiPath(pattern=_IMPORT_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_products_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    page: int = Query(default=1, ge=1, le=5000),
    page_size: int = Query(default=25, ge=1, le=100),
) -> ProductImportErrorListResponse:
    profile = resolve_sales_source_profile(settings, None)
    with session_scope(settings) as session:
        return list_product_import_errors(
            session,
            source_namespace=profile.source_namespace,
            import_id=import_id,
            page=page,
            page_size=page_size,
            current_user=current_user,
        )


@products_router.get(
    "/export.csv",
    summary="Xuất danh mục sản phẩm ra tệp CSV chuẩn UTF-8 BOM (admin/manager/analyst/viewer)",
)
def export_products_csv_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_products_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    q: str | None = Query(default=None, max_length=120),
    category: str | None = Query(default=None, max_length=120),
    status_filter: ProductStatus | None = Query(default=None, alias="status"),
    attention_only: bool = Query(default=False),
    margin_band: MarginBandFilter = Query(default="ALL"),
    location_id: str | None = Query(default=None, max_length=32),
) -> Response:
    profile = resolve_sales_source_profile(settings, None)
    with session_scope(settings) as session:
        csv_bytes, safe_filename = export_catalog_csv(
            session,
            source_namespace=profile.source_namespace,
            q=q,
            category=category,
            status_filter=status_filter,
            attention_only=attention_only,
            margin_band=margin_band,
            location_id=location_id,
            current_user=current_user,
        )
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@products_router.get(
    "/export.xlsx",
    summary="Xuất danh mục sản phẩm chuẩn Excel (.xlsx) nhiều trang tính kèm ảnh sản phẩm và mã SP0001...",
)
def export_products_xlsx_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_products_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    q: str | None = Query(default=None, max_length=120),
    category: str | None = Query(default=None, max_length=120),
    status_filter: ProductStatus | None = Query(default=None, alias="status"),
    attention_only: bool = Query(default=False),
    margin_band: MarginBandFilter = Query(default="ALL"),
    location_id: str | None = Query(default=None, max_length=32),
    published_only: bool = Query(default=False),
) -> Response:
    profile = resolve_sales_source_profile(settings, None)
    with session_scope(settings) as session:
        bundle = gather_product_catalog_export_bundle(
            session,
            settings=settings,
            source_namespace=profile.source_namespace,
            q=q,
            category=category,
            status_filter=status_filter,
            attention_only=attention_only,
            margin_band=margin_band,
            location_id=location_id,
            published_only=published_only,
            current_user=current_user,
            include_images=True,
        )
    xlsx_bytes = render_product_catalog_xlsx_bytes(bundle)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    safe_filename = f"danh-muc-san-pham-{stamp}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type=XLSX_MEDIA_TYPE,
        headers={
            "Content-Disposition": f'attachment; filename="{safe_filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
            "X-Report-Snapshot-Token": bundle.snapshot_token,
        },
    )


@products_router.get(
    "/categories",
    response_model=CategoryTreeResponse,
    summary="Cây danh mục sản phẩm phân cấp theo nguồn dữ liệu",
)
def get_category_tree_endpoint(
    _: Annotated[AuthUserPublic, Depends(_require_products_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CategoryTreeResponse:
    profile = resolve_sales_source_profile(settings, None)
    with session_scope(settings) as session:
        return list_category_tree(session, source_namespace=profile.source_namespace)


@products_router.post(
    "/categories",
    response_model=CategoryTreeItem,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo danh mục sản phẩm hoặc nhóm con (admin/manager)",
)
async def create_category_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_products_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CategoryTreeItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=CreateCategoryRequest,
    )
    with session_scope(settings) as session:
        return create_category(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@products_router.patch(
    "/categories/{category_id}",
    response_model=CategoryTreeItem,
    summary="Cập nhật danh mục sản phẩm và quan hệ cha-con không vòng lặp (admin/manager)",
)
async def update_category_endpoint(
    request: Request,
    category_id: Annotated[str, FastApiPath(pattern=_CATEGORY_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_products_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CategoryTreeItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=UpdateCategoryRequest,
    )
    with session_scope(settings) as session:
        return update_category(
            session,
            settings=settings,
            current_user=current_user,
            category_id=category_id,
            payload=payload,
        )


@products_router.get(
    "/price-lists",
    response_model=PriceListCollectionResponse,
    summary="Danh sách bảng giá theo hệ thống, kênh bán hàng và chi nhánh",
)
def list_price_lists_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_products_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PriceListCollectionResponse:
    profile = resolve_sales_source_profile(settings, None)
    with session_scope(settings) as session:
        return list_price_lists(
            session,
            source_namespace=profile.source_namespace,
            current_user=current_user,
        )


@products_router.post(
    "/price-lists",
    response_model=PriceListSummary,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo bảng giá theo phạm vi GLOBAL / CHANNEL / LOCATION (admin/manager)",
)
async def create_price_list_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_products_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PriceListSummary:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=CreatePriceListRequest,
    )
    with session_scope(settings) as session:
        return create_price_list(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@products_router.post(
    "/price-lists/{price_list_id}/items",
    response_model=PriceListItemEntry,
    status_code=status.HTTP_201_CREATED,
    summary="Thêm mức giá hiệu lực theo ngày vào bảng giá (chặn chồng lấn 409)",
)
async def upsert_price_list_item_endpoint(
    request: Request,
    price_list_id: Annotated[str, FastApiPath(pattern=_PRICE_LIST_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_products_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PriceListItemEntry:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=UpsertPriceListItemRequest,
    )
    with session_scope(settings) as session:
        return upsert_price_list_item(
            session,
            settings=settings,
            current_user=current_user,
            price_list_id=price_list_id,
            payload=payload,
        )


@products_router.post(
    "/price-lists/{price_list_id}/items/{price_item_id}/replace",
    response_model=PriceListItemEntry,
    summary="Thay giá từ một ngày: giá cũ dừng ở ngày hôm trước, giá của ngày đã qua giữ nguyên",
)
async def replace_price_list_item_endpoint(
    request: Request,
    price_list_id: Annotated[str, FastApiPath(pattern=_PRICE_LIST_ID_PATTERN)],
    price_item_id: Annotated[str, FastApiPath(pattern=_PRICE_ITEM_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_products_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PriceListItemEntry:
    payload = await _read_bounded_json(
        request, max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES, model_cls=ReplacePriceListItemRequest
    )
    with session_scope(settings) as session:
        return replace_price_list_item(
            session,
            settings=settings,
            current_user=current_user,
            price_list_id=price_list_id,
            price_item_id=price_item_id,
            payload=payload,
        )


@products_router.post(
    "/price-lists/{price_list_id}/items/{price_item_id}/end",
    response_model=EndPriceListItemResponse,
    summary="Ngừng áp dụng một mức giá từ một ngày, kèm giá sẽ dùng thay",
)
async def end_price_list_item_endpoint(
    request: Request,
    price_list_id: Annotated[str, FastApiPath(pattern=_PRICE_LIST_ID_PATTERN)],
    price_item_id: Annotated[str, FastApiPath(pattern=_PRICE_ITEM_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_products_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> EndPriceListItemResponse:
    payload = await _read_bounded_json(
        request, max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES, model_cls=EndPriceListItemRequest
    )
    with session_scope(settings) as session:
        return end_price_list_item(
            session,
            settings=settings,
            current_user=current_user,
            price_list_id=price_list_id,
            price_item_id=price_item_id,
            payload=payload,
        )


@products_router.get(
    "/{product_id}",
    response_model=ProductDetailResponse,
    summary="Chi tiết sản phẩm, tồn kho hiện tại, lợi nhuận và liên kết bán hàng",
)
def get_product_detail_endpoint(
    product_id: Annotated[str, FastApiPath(pattern=_PRODUCT_REF_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_products_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=32),
) -> ProductDetailResponse:
    profile = resolve_sales_source_profile(settings, None)
    with session_scope(settings) as session:
        return get_product_detail(
            session,
            source_namespace=profile.source_namespace,
            product_ref=product_id,
            location_id=location_id,
            current_user=current_user,
        )


@products_router.patch(
    "/{product_id}",
    response_model=ProductSummaryItem,
    summary="Cập nhật tên, danh mục, giá bán, giá vốn hoặc trạng thái ngừng bán (admin/manager)",
)
async def update_product_endpoint(
    request: Request,
    product_id: Annotated[str, FastApiPath(pattern=_PRODUCT_REF_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_products_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProductSummaryItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=UpdateProductRequest,
    )
    with session_scope(settings) as session:
        return update_product(
            session,
            settings=settings,
            current_user=current_user,
            product_ref=product_id,
            payload=payload,
        )


@products_router.post(
    "/{product_id}/variants",
    response_model=ProductVariantItem,
    status_code=status.HTTP_201_CREATED,
    summary="Thêm biến thể bán hàng cho sản phẩm (admin/manager)",
)
async def create_product_variant_endpoint(
    request: Request,
    product_id: Annotated[str, FastApiPath(pattern=_PRODUCT_REF_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_products_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProductVariantItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=CreateVariantRequest,
    )
    with session_scope(settings) as session:
        return create_product_variant(
            session,
            settings=settings,
            current_user=current_user,
            product_ref=product_id,
            payload=payload,
        )


@products_router.patch(
    "/{product_id}/variants/{variant_id}",
    response_model=ProductVariantItem,
    summary="Cập nhật biến thể sản phẩm và ghi lịch sử thay đổi giá (admin/manager)",
)
async def update_product_variant_endpoint(
    request: Request,
    product_id: Annotated[str, FastApiPath(pattern=_PRODUCT_REF_PATTERN)],
    variant_id: Annotated[str, FastApiPath(pattern=_VARIANT_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_products_write)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProductVariantItem:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=UpdateVariantRequest,
    )
    with session_scope(settings) as session:
        return update_product_variant(
            session,
            settings=settings,
            current_user=current_user,
            product_ref=product_id,
            variant_id=variant_id,
            payload=payload,
        )


@products_router.get(
    "/{product_id}/effective-price",
    response_model=EffectivePriceResponse,
    summary="Tra cứu giá bán hiệu lực theo ngày, biến thể, kênh bán hàng và cửa hàng",
)
def get_effective_price_endpoint(
    product_id: Annotated[str, FastApiPath(pattern=_PRODUCT_REF_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_products_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    effective_on: date | None = Query(default=None),
    channel: str | None = Query(default=None, max_length=120),
    location_id: str | None = Query(default=None, max_length=32),
    variant_id: str | None = Query(default=None, max_length=32),
) -> EffectivePriceResponse:
    profile = resolve_sales_source_profile(settings, None)
    target_date = effective_on or vietnam_today()
    with session_scope(settings) as session:
        return resolve_effective_price(
            session,
            source_namespace=profile.source_namespace,
            product_ref=product_id,
            effective_on=target_date,
            channel=channel,
            location_id=location_id,
            variant_id=variant_id,
            current_user=current_user,
        )


@inventory_router.get(
    "",
    response_model=InventoryListResponse,
    summary="Danh sách tồn kho hiện tại theo sản phẩm, danh mục và mức tồn",
)
def get_inventory_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    q: str | None = Query(default=None, max_length=120),
    category: str | None = Query(default=None, max_length=120),
    stock_level: StockLevelFilter = Query(default="ALL"),
    status_filter: ProductStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1, le=5000),
    page_size: int = Query(default=20, ge=1, le=100),
) -> InventoryListResponse:
    profile = resolve_sales_source_profile(settings, None)
    with session_scope(settings) as session:
        return list_inventory(
            session,
            source_namespace=profile.source_namespace,
            q=q,
            category=category,
            stock_level=stock_level,
            status_filter=status_filter,
            page=page,
            page_size=page_size,
            current_user=current_user,
        )


@inventory_router.post(
    "/adjustments",
    response_model=InventoryAdjustmentResponse,
    summary="Điều chỉnh tồn kho có lý do và khóa dòng đồng thời (admin/manager)",
)
async def create_inventory_adjustment_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_adjust)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> InventoryAdjustmentResponse:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=CreateInventoryAdjustmentRequest,
    )
    with session_scope(settings) as session:
        return adjust_inventory(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@inventory_router.post(
    "/imports/preview",
    response_model=InventoryImportPreviewResponse,
    summary="Kiểm tra trước tệp CSV chốt tồn kho theo ngày và địa điểm (admin/manager)",
)
async def preview_inventory_csv_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_adjust)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> InventoryImportPreviewResponse:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_PREVIEW_BYTES,
        model_cls=InventoryImportPreviewRequest,
    )
    with session_scope(settings) as session:
        return create_inventory_import_preview(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@inventory_router.post(
    "/imports/{import_id}/commit",
    response_model=InventoryImportCommitResponse,
    summary="Xác nhận cập nhật tồn kho từ phiên kiểm tra CSV (admin/manager)",
)
async def commit_inventory_csv_endpoint(
    request: Request,
    import_id: Annotated[str, FastApiPath(pattern=_INVENTORY_IMPORT_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_adjust)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> InventoryImportCommitResponse:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=InventoryImportCommitRequest,
    )
    with session_scope(settings) as session:
        return commit_inventory_import_preview(
            session,
            settings=settings,
            current_user=current_user,
            import_id=import_id,
            counted_at=payload.counted_at,
        )


@inventory_router.get(
    "/imports/{import_id}/errors",
    response_model=InventoryImportErrorListResponse,
    summary="Danh sách dòng lỗi của phiên kiểm tra CSV tồn kho",
)
def get_inventory_preview_errors_endpoint(
    import_id: Annotated[str, FastApiPath(pattern=_INVENTORY_IMPORT_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    page: int = Query(default=1, ge=1, le=5000),
    page_size: int = Query(default=25, ge=1, le=100),
) -> InventoryImportErrorListResponse:
    profile = resolve_sales_source_profile(settings, None)
    with session_scope(settings) as session:
        return list_inventory_import_errors(
            session,
            source_namespace=profile.source_namespace,
            import_id=import_id,
            page=page,
            page_size=page_size,
            current_user=current_user,
        )


@inventory_router.get(
    "/{product_id}/history",
    response_model=InventoryHistoryResponse,
    summary="Lịch sử điều chỉnh tồn kho phân trang của một sản phẩm",
)
def get_inventory_history_endpoint(
    product_id: Annotated[str, FastApiPath(pattern=_PRODUCT_REF_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    page: int = Query(default=1, ge=1, le=5000),
    page_size: int = Query(default=20, ge=1, le=100),
) -> InventoryHistoryResponse:
    profile = resolve_sales_source_profile(settings, None)
    with session_scope(settings) as session:
        return list_inventory_history(
            session,
            source_namespace=profile.source_namespace,
            product_ref=product_id,
            page=page,
            page_size=page_size,
            current_user=current_user,
        )
