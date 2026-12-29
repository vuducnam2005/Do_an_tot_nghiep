from __future__ import annotations

import csv
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import io
import json
import secrets

from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.business_time import vietnam_date
from app.core.config import Settings
from app.core.errors import (
    InsufficientStockError,
    InvalidProductDataError,
    LocationAccessDeniedError,
    ProductConflictError,
    ProductImportConflictError,
    ProductImportForbiddenError,
    ProductImportNotFoundError,
    ProductNotFoundError,
)
from app.modules.analytics.reports_service import sanitize_csv_cell
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.search_utils import (
    build_product_search_text,
    invalidate_catalog_cache,
)
from app.modules.organization.access import (
    assert_location_id_permitted,
    assert_location_name_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.audit.writer import record_central_audit_event
from app.modules.organization.models import OrgChannelLocationMapping, OrgLocation
from app.modules.products.code_allocator import allocate_product_codes
from app.modules.products.inventory_parser import parse_and_validate_inventory_csv
from app.modules.products.models import (
    InventoryAdjustment,
    InventoryImportBatch,
    InventoryImportError,
    InventoryItem,
    InventoryLocationStock,
    InventorySnapshotRecord,
    Product,
    ProductCategory,
    ProductImportBatch,
    ProductImportError,
    ProductPriceAudit,
    ProductPriceList,
    ProductPriceListItem,
    ProductVariant,
)
from app.modules.products.parser import (
    ExistingProductSnapshot,
    ParsedProductRow,
    classify_existing_product_row,
    normalize_category_key,
    parse_and_validate_product_csv,
)
from app.modules.products.pricing import load_price_book, same_unit, vietnam_today
from app.modules.products.profitability import (
    MarginBandFilter,
    compute_product_profitability,
    format_signed_decimal_amount,
    user_can_view_cost,
)
from app.modules.products.repository import (
    _build_category_meta_map,
    adjustment_to_item,
    batch_to_summary,
    get_or_create_category,
    inventory_batch_to_summary,
    list_category_tree,
    load_existing_products_map,
    load_inventory_import_context,
    load_products_for_csv_export,
    price_list_item_to_entry,
    product_to_summary,
    resolve_product_by_identifier,
    variant_to_item,
)
from app.modules.products.schemas import (
    CategoryTreeItem,
    CreateCategoryRequest,
    CreateInventoryAdjustmentRequest,
    CreatePriceListRequest,
    CreateProductRequest,
    CreateVariantRequest,
    InventoryAdjustmentResponse,
    InventoryImportCommitResponse,
    InventoryImportPreviewRequest,
    InventoryImportPreviewResponse,
    PriceAuditField,
    EndPriceListItemRequest,
    EndPriceListItemResponse,
    PriceListItemEntry,
    PriceListSummary,
    ProductImportCommitResponse,
    ProductImportPreviewRequest,
    ProductImportPreviewResponse,
    ProductSortOption,
    ProductStatus,
    ProductSummaryItem,
    ProductVariantItem,
    UpdateCategoryRequest,
    UpdateProductRequest,
    UpdateVariantRequest,
    ReplacePriceListItemRequest,
    UpsertPriceListItemRequest,
    format_conversion_factor,
    format_decimal_amount,
)
from app.modules.sales.profiles import resolve_sales_source_profile

PREVIEW_ERRORS_SLICE_LIMIT = 25


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _generate_public_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _acquire_namespace_lock(session: Session, source_namespace: str) -> None:
    digest = hashlib.sha256(f"products:{source_namespace}".encode("utf-8")).digest()
    lock_key = int.from_bytes(digest[:8], "big", signed=True)
    session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock_key})


def _record_price_audit(
    session: Session,
    *,
    source_namespace: str,
    product_id: int,
    price_field: PriceAuditField,
    old_price: Decimal | None,
    new_price: Decimal | None,
    currency: str,
    reason: str,
    changed_by_user_id: int | None,
    variant_id: int | None = None,
    price_list_id: int | None = None,
    effective_from: date | None = None,
    effective_to: date | None = None,
    created_at: datetime | None = None,
) -> None:
    if old_price == new_price and price_field != "PRICE_LIST_UNIT_PRICE":
        return
    session.add(
        ProductPriceAudit(
            public_id=_generate_public_id("paud"),
            source_namespace=source_namespace,
            product_id=product_id,
            variant_id=variant_id,
            price_list_id=price_list_id,
            price_field=price_field,
            old_price=old_price,
            new_price=new_price,
            currency=currency,
            effective_from=effective_from,
            effective_to=effective_to,
            reason=reason[:255],
            changed_by_user_id=changed_by_user_id,
            created_at=created_at or _utc_now(),
        )
    )


def _require_chain_catalog_write_access(
    session: Session,
    *,
    current_user: AuthUserPublic,
    source_namespace: str,
) -> None:
    """Enforce that chain-wide master catalog mutations are restricted to ALL_LOCATIONS callers."""
    if current_user.is_admin or current_user.role == "admin":
        return
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=source_namespace,
    )
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError(
            "Tài khoản chi nhánh không được phép chỉnh sửa danh mục hoặc giá bán toàn chuỗi. Vui lòng gửi đề xuất điều chỉnh giá qua Vận hành chi nhánh."
        )


def create_product(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateProductRequest,
) -> ProductSummaryItem:
    profile = resolve_sales_source_profile(settings, None)
    _require_chain_catalog_write_access(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    from app.modules.inventory.service import has_applied_cutover

    if payload.initial_stock > 0 and has_applied_cutover(
        session, source_namespace=profile.source_namespace
    ):
        raise InvalidProductDataError(
            "Hệ thống đã áp dụng sổ kho chuẩn (StockBalance). Sản phẩm mới mặc định có tồn 0; vui lòng nhập tồn qua Phiếu nhập hàng hoặc Phiếu kiểm kê.",
            error_code="USE_STOCK_DOCUMENT_FOR_INITIAL_STOCK",
        )
    _assert_product_units_are_consistent(
        None,
        unit=payload.unit,
        purchase_unit=payload.purchase_unit,
        factor=payload.unit_conversion_factor,
    )
    _acquire_namespace_lock(session, profile.source_namespace)

    if payload.external_product_id:
        existing = session.execute(
            select(Product).where(
                Product.source_namespace == profile.source_namespace,
                Product.external_product_id == payload.external_product_id,
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise ProductConflictError(
                f"Mã sản phẩm '{payload.external_product_id}' đã tồn tại trong danh mục."
            )

    allocated_code = allocate_product_codes(
        session,
        source_namespace=profile.source_namespace,
        count=1,
    )[0]
    effective_external_id = payload.external_product_id or allocated_code

    category = get_or_create_category(
        session,
        source_namespace=profile.source_namespace,
        category_name=payload.category,
    )
    now = _utc_now()
    product = Product(
        public_id=_generate_public_id("prd"),
        source_namespace=profile.source_namespace,
        external_product_id=effective_external_id,
        product_code=allocated_code,
        product_name=payload.product_name,
        brand_name=payload.brand_name,
        barcode=payload.barcode,
        pack_spec=payload.pack_spec,
        search_text_normalized=build_product_search_text(
            product_name=payload.product_name,
            sku=effective_external_id,
            product_code=allocated_code,
            category_name=category.name,
            brand_name=payload.brand_name,
            pack_spec=payload.pack_spec,
            barcode=payload.barcode,
        ),
        category_id=category.id,
        unit=payload.unit,
        purchase_unit=payload.purchase_unit,
        unit_conversion_factor=payload.unit_conversion_factor,
        selling_price=payload.selling_price,
        cost_price=payload.cost_price,
        currency=payload.currency,
        reorder_point=payload.reorder_point,
        expiry_required=payload.expiry_required,
        status=payload.status,
        data_classification=profile.data_classification,
        provenance_confirmed_by=profile.provenance_confirmed_by,
        created_by_user_id=current_user.id,
        updated_by_user_id=current_user.id,
        created_at=now,
        updated_at=now,
    )
    session.add(product)
    try:
        session.flush()
    except IntegrityError:
        raise ProductConflictError(
            f"Mã sản phẩm '{payload.external_product_id}' đã tồn tại trong danh mục."
        ) from None

    if payload.selling_price is not None:
        _record_price_audit(
            session,
            source_namespace=profile.source_namespace,
            product_id=product.id,
            price_field="BASE_SELLING_PRICE",
            old_price=None,
            new_price=payload.selling_price,
            currency=payload.currency,
            reason="Khởi tạo giá bán khi tạo sản phẩm",
            changed_by_user_id=current_user.id,
            created_at=now,
        )
    if payload.cost_price is not None:
        _record_price_audit(
            session,
            source_namespace=profile.source_namespace,
            product_id=product.id,
            price_field="BASE_COST_PRICE",
            old_price=None,
            new_price=payload.cost_price,
            currency=payload.currency,
            reason="Khởi tạo giá vốn khi tạo sản phẩm",
            changed_by_user_id=current_user.id,
            created_at=now,
        )

    inventory = InventoryItem(
        product_id=product.id,
        source_namespace=profile.source_namespace,
        on_hand_quantity=payload.initial_stock,
        last_adjusted_at=now if payload.initial_stock > 0 else None,
        last_adjusted_by_user_id=current_user.id if payload.initial_stock > 0 else None,
        updated_at=now,
    )
    session.add(inventory)
    session.flush()

    if payload.initial_stock > 0:
        session.add(
            InventoryAdjustment(
                public_id=_generate_public_id("adj"),
                source_namespace=profile.source_namespace,
                product_id=product.id,
                adjustment_type="INITIAL_IMPORT",
                quantity_delta=payload.initial_stock,
                quantity_before=0,
                quantity_after=payload.initial_stock,
                reason=payload.initial_stock_reason or "Khai báo tồn kho ban đầu khi tạo sản phẩm",
                idempotency_key=None,
                adjusted_by_user_id=current_user.id,
                created_at=now,
            )
        )

    from app.modules.inventory.service import initialize_new_product_balance_in_tx

    initialize_new_product_balance_in_tx(
        session,
        source_namespace=profile.source_namespace,
        product=product,
        initial_stock=payload.initial_stock,
        actor_user_id=current_user.id,
        now=now,
    )

    session.commit()
    invalidate_catalog_cache(profile.source_namespace)
    reloaded = session.execute(
        select(Product)
        .options(
            joinedload(Product.category).joinedload(ProductCategory.parent),
            joinedload(Product.inventory),
        )
        .where(Product.id == product.id)
    ).scalar_one()
    _, category_meta, _ = _build_category_meta_map(
        session,
        source_namespace=profile.source_namespace,
    )
    price_book = load_price_book(session, source_namespace=profile.source_namespace, product_ids=[reloaded.id])
    return product_to_summary(
        reloaded,
        current_price=price_book.resolve(reloaded).amount,
        category_meta=category_meta,
        variants_count=0,
        can_view_cost=user_can_view_cost(current_user),
    )


def update_product(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    product_ref: str,
    payload: UpdateProductRequest,
) -> ProductSummaryItem:
    profile = resolve_sales_source_profile(settings, None)
    _require_chain_catalog_write_access(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    product = resolve_product_by_identifier(
        session,
        source_namespace=profile.source_namespace,
        product_ref=product_ref,
    )

    now = _utc_now()
    fields_set = payload.model_fields_set
    if fields_set & {"unit", "purchase_unit", "unit_conversion_factor"}:
        _assert_product_units_are_consistent(
            product,
            unit=payload.unit if "unit" in fields_set else product.unit,
            purchase_unit=payload.purchase_unit if "purchase_unit" in fields_set else product.purchase_unit,
            factor=(
                payload.unit_conversion_factor
                if "unit_conversion_factor" in fields_set and payload.unit_conversion_factor is not None
                else product.unit_conversion_factor
            ),
        )
    if "product_name" in fields_set and payload.product_name is not None:
        product.product_name = payload.product_name
    if "category" in fields_set and payload.category is not None:
        category = get_or_create_category(
            session,
            source_namespace=profile.source_namespace,
            category_name=payload.category,
        )
        product.category_id = category.id
    if "purchase_unit" in fields_set:
        product.purchase_unit = payload.purchase_unit
    if "unit_conversion_factor" in fields_set and payload.unit_conversion_factor is not None:
        product.unit_conversion_factor = payload.unit_conversion_factor
    if "unit" in fields_set:
        change_base_unit(
            session,
            product=product,
            new_unit=payload.unit,
            confirmed_old_unit=payload.confirmed_old_unit,
            reason=payload.unit_change_reason,
            current_user=current_user,
            now=now,
        )

    reason = payload.price_change_reason or "Cập nhật giá trên danh mục"
    if "selling_price" in fields_set:
        old_selling = product.selling_price
        if old_selling != payload.selling_price:
            _record_price_audit(
                session,
                source_namespace=profile.source_namespace,
                product_id=product.id,
                price_field="BASE_SELLING_PRICE",
                old_price=old_selling,
                new_price=payload.selling_price,
                currency=product.currency,
                reason=reason,
                changed_by_user_id=current_user.id,
                created_at=now,
            )
            product.selling_price = payload.selling_price
    if "cost_price" in fields_set:
        old_cost = product.cost_price
        if old_cost != payload.cost_price:
            _record_price_audit(
                session,
                source_namespace=profile.source_namespace,
                product_id=product.id,
                price_field="BASE_COST_PRICE",
                old_price=old_cost,
                new_price=payload.cost_price,
                currency=product.currency,
                reason=reason,
                changed_by_user_id=current_user.id,
                created_at=now,
            )
            product.cost_price = payload.cost_price
    if "reorder_point" in fields_set:
        product.reorder_point = payload.reorder_point
    if payload.expiry_required is not None:
        product.expiry_required = payload.expiry_required
    if "status" in fields_set and payload.status is not None:
        product.status = payload.status
        if product.status == "INACTIVE":
            try:
                from app.modules.commerce.models import CommerceProductProfile
                from app.modules.tenant.context import _safe_table_exists

                if _safe_table_exists(session, CommerceProductProfile.__tablename__):
                    cprof = session.scalar(
                        select(CommerceProductProfile).where(
                            CommerceProductProfile.source_namespace == profile.source_namespace,
                            CommerceProductProfile.product_id == product.id,
                        )
                    )
                    if cprof is not None and cprof.is_published_online:
                        cprof.is_published_online = False
                        cprof.updated_by_user_id = current_user.id
                        cprof.updated_at = now
            except Exception:
                pass

    if "brand_name" in fields_set:
        product.brand_name = payload.brand_name
    if "barcode" in fields_set:
        product.barcode = payload.barcode
    if "pack_spec" in fields_set:
        product.pack_spec = payload.pack_spec
    cat_obj = session.get(ProductCategory, product.category_id) if product.category_id is not None else None
    product.search_text_normalized = build_product_search_text(
        product_name=product.product_name,
        sku=product.external_product_id,
        product_code=product.product_code,
        category_name=cat_obj.name if cat_obj is not None else None,
        brand_name=product.brand_name,
        pack_spec=product.pack_spec,
        barcode=product.barcode,
    )
    product.updated_by_user_id = current_user.id
    product.updated_at = now
    session.commit()
    invalidate_catalog_cache(profile.source_namespace)

    reloaded = session.execute(
        select(Product)
        .options(
            joinedload(Product.category).joinedload(ProductCategory.parent),
            joinedload(Product.inventory),
        )
        .where(Product.id == product.id)
    ).scalar_one()
    _, category_meta, _ = _build_category_meta_map(
        session,
        source_namespace=profile.source_namespace,
    )
    variants_cnt = int(
        session.execute(
            select(func.count(ProductVariant.id)).where(ProductVariant.product_id == product.id)
        ).scalar_one()
    )
    price_book = load_price_book(session, source_namespace=profile.source_namespace, product_ids=[reloaded.id])
    return product_to_summary(
        reloaded,
        current_price=price_book.resolve(reloaded).amount,
        category_meta=category_meta,
        variants_count=variants_cnt,
        can_view_cost=user_can_view_cost(current_user),
    )


def adjust_inventory(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateInventoryAdjustmentRequest,
) -> InventoryAdjustmentResponse:
    profile = resolve_sales_source_profile(settings, None)
    product = resolve_product_by_identifier(
        session,
        source_namespace=profile.source_namespace,
        product_ref=payload.product_id,
    )
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    if scope.enforced and not scope.has_all_access:
        if not scope.allowed_location_ids or not scope.allowed_inventory_location_names:
            raise LocationAccessDeniedError()
        prod_locs = list(
            session.scalars(
                select(InventoryLocationStock.location).where(
                    InventoryLocationStock.source_namespace == profile.source_namespace,
                    InventoryLocationStock.product_id == product.id,
                )
            )
        )
        if prod_locs and not any(loc in scope.allowed_inventory_location_names for loc in prod_locs):
            raise LocationAccessDeniedError(
                "Bạn không có quyền điều chỉnh tồn kho cho sản phẩm thuộc đơn vị/kho khác."
            )

    if payload.idempotency_key:
        existing_adj = session.execute(
            select(InventoryAdjustment).where(
                InventoryAdjustment.source_namespace == profile.source_namespace,
                InventoryAdjustment.product_id == product.id,
                InventoryAdjustment.idempotency_key == payload.idempotency_key,
            )
        ).scalar_one_or_none()
        if existing_adj is not None:
            actor = session.execute(
                select(AuthUser).where(AuthUser.id == existing_adj.adjusted_by_user_id)
            ).scalar_one_or_none()
            current_qty = (
                product.inventory.on_hand_quantity if product.inventory is not None else existing_adj.quantity_after
            )
            return InventoryAdjustmentResponse(
                idempotent_replay=True,
                adjustment=adjustment_to_item(existing_adj, product=product, actor=actor),
                on_hand_quantity=current_qty,
            )

    now = _utc_now()
    from app.modules.inventory.service import record_legacy_adjustment_via_ledger_in_tx

    ledger_res = record_legacy_adjustment_via_ledger_in_tx(
        session,
        source_namespace=profile.source_namespace,
        product=product,
        quantity_delta=int(payload.quantity_delta),
        reason=payload.reason,
        idempotency_key=payload.idempotency_key,
        actor_user_id=current_user.id,
        location_id_ref=payload.location_id,
        scope=scope,
        now=now,
    )
    if ledger_res is not None:
        _, after_qty, _, before_qty = ledger_res
    else:
        locked_inventory = (
            session.execute(
                select(InventoryItem)
                .where(InventoryItem.product_id == product.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            .scalar_one_or_none()
        )
        if locked_inventory is None:
            locked_inventory = InventoryItem(
                product_id=product.id,
                source_namespace=profile.source_namespace,
                on_hand_quantity=0,
                updated_at=now,
            )
            session.add(locked_inventory)
            session.flush()
            locked_inventory = (
                session.execute(
                    select(InventoryItem)
                    .where(InventoryItem.id == locked_inventory.id)
                    .with_for_update()
                )
                .scalar_one()
            )

        before_qty = int(locked_inventory.on_hand_quantity)
        after_qty = before_qty + int(payload.quantity_delta)
        if after_qty < 0:
            raise InsufficientStockError()

        locked_inventory.on_hand_quantity = after_qty
        locked_inventory.last_adjusted_at = now
        locked_inventory.last_adjusted_by_user_id = current_user.id
        locked_inventory.updated_at = now

    adj = InventoryAdjustment(
        public_id=_generate_public_id("adj"),
        source_namespace=profile.source_namespace,
        product_id=product.id,
        adjustment_type=payload.adjustment_type,
        quantity_delta=int(payload.quantity_delta),
        quantity_before=before_qty,
        quantity_after=after_qty,
        reason=payload.reason,
        idempotency_key=payload.idempotency_key,
        adjusted_by_user_id=current_user.id,
        created_at=now,
    )
    session.add(adj)
    try:
        session.flush()
    except IntegrityError:
        if payload.idempotency_key:
            session.rollback()
            replay_adj = session.execute(
                select(InventoryAdjustment).where(
                    InventoryAdjustment.source_namespace == profile.source_namespace,
                    InventoryAdjustment.product_id == product.id,
                    InventoryAdjustment.idempotency_key == payload.idempotency_key,
                )
            ).scalar_one_or_none()
            if replay_adj is not None:
                actor = session.execute(
                    select(AuthUser).where(AuthUser.id == replay_adj.adjusted_by_user_id)
                ).scalar_one_or_none()
                inv = session.execute(
                    select(InventoryItem).where(InventoryItem.product_id == product.id)
                ).scalar_one_or_none()
                return InventoryAdjustmentResponse(
                    idempotent_replay=True,
                    adjustment=adjustment_to_item(replay_adj, product=product, actor=actor),
                    on_hand_quantity=inv.on_hand_quantity if inv is not None else replay_adj.quantity_after,
                )
        raise

    actor = session.execute(
        select(AuthUser).where(AuthUser.id == current_user.id)
    ).scalar_one_or_none()
    session.commit()
    invalidate_catalog_cache(profile.source_namespace)

    return InventoryAdjustmentResponse(
        idempotent_replay=False,
        adjustment=adjustment_to_item(adj, product=product, actor=actor),
        on_hand_quantity=after_qty,
    )


def create_product_import_preview(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: ProductImportPreviewRequest,
) -> ProductImportPreviewResponse:
    profile = resolve_sales_source_profile(settings, payload.source_profile)
    _require_chain_catalog_write_access(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )

    initial = parse_and_validate_product_csv(
        filename=payload.filename,
        csv_text=payload.csv_text,
        profile=profile,
        existing_products={},
    )
    candidate_ids = [entry.item.external_product_id for entry in initial.classified_rows]
    existing_map = load_existing_products_map(
        session,
        source_namespace=profile.source_namespace,
        external_product_ids=candidate_ids,
    )
    parsed = (
        parse_and_validate_product_csv(
            filename=payload.filename,
            csv_text=payload.csv_text,
            profile=profile,
            existing_products=existing_map,
        )
        if existing_map
        else initial
    )

    import_id = _generate_public_id("pip")
    import_status = "PREVIEW_VALID" if parsed.can_commit else "PREVIEW_INVALID"
    serialized_rows = [
        {
            "row_number": entry.item.row_number,
            "external_product_id": entry.item.external_product_id,
            "product_name": entry.item.product_name,
            "category": entry.item.category,
            "parent_category": entry.item.parent_category,
            "unit": entry.item.unit,
            "purchase_unit": entry.item.purchase_unit,
            "unit_conversion_factor": format_conversion_factor(entry.item.unit_conversion_factor),
            "selling_price": format_decimal_amount(entry.item.selling_price),
            "cost_price": format_decimal_amount(entry.item.cost_price),
            "currency": entry.item.currency,
            "initial_stock": entry.item.initial_stock,
            "reorder_point": entry.item.reorder_point,
            "status": entry.item.status,
            "action": entry.action,
            "has_cost_column": bool(parsed.has_cost_column),
        }
        for entry in parsed.classified_rows
    ]

    batch = ProductImportBatch(
        public_id=import_id,
        source_namespace=profile.source_namespace,
        source_profile=profile.profile_id,
        data_classification=profile.data_classification,
        provenance_confirmed_by=profile.provenance_confirmed_by,
        currency=profile.currency,
        original_filename=parsed.sanitized_filename,
        file_checksum_sha256=parsed.file_checksum_sha256,
        file_size_bytes=parsed.file_size_bytes,
        import_status=import_status,
        total_rows=parsed.total_rows,
        valid_rows=parsed.valid_rows,
        error_rows=parsed.error_rows,
        warning_count=len(parsed.warnings),
        new_products_count=parsed.new_products_count,
        repaired_products_count=parsed.repaired_products_count,
        duplicate_products_count=parsed.duplicate_products_count,
        conflict_products_count=parsed.conflict_products_count,
        normalized_payload_json=json.dumps(serialized_rows, ensure_ascii=False)
        if parsed.can_commit
        else None,
        preview_sample_json=json.dumps(
            [row.model_dump(mode="json") for row in parsed.preview_rows],
            ensure_ascii=False,
        ),
        warnings_json=json.dumps(
            [warn.model_dump(mode="json") for warn in parsed.warnings],
            ensure_ascii=False,
        ),
        created_by_user_id=current_user.id,
    )
    session.add(batch)
    session.flush()

    if parsed.errors:
        session.add_all(
            [
                ProductImportError(
                    batch_id=batch.id,
                    row_number=err.row_number,
                    field_name=err.field_name,
                    error_code=err.error_code,
                    message=err.message,
                    product_id_ref=err.product_id_ref,
                )
                for err in parsed.errors
            ]
        )

    session.commit()
    summary = batch_to_summary(batch)
    return ProductImportPreviewResponse(
        **summary.model_dump(),
        warnings=list(parsed.warnings),
        preview_rows=list(parsed.preview_rows),
        errors_preview=list(parsed.errors[:PREVIEW_ERRORS_SLICE_LIMIT]),
        has_more_errors=len(parsed.errors) > PREVIEW_ERRORS_SLICE_LIMIT,
    )


def commit_product_import_preview(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    import_id: str,
) -> ProductImportCommitResponse:
    profile = resolve_sales_source_profile(settings, None)
    _require_chain_catalog_write_access(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    _acquire_namespace_lock(session, profile.source_namespace)

    batch = session.execute(
        select(ProductImportBatch)
        .where(
            ProductImportBatch.public_id == import_id,
            ProductImportBatch.source_namespace == profile.source_namespace,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if batch is None:
        raise ProductImportNotFoundError()

    if batch.created_by_user_id != current_user.id and current_user.role != "admin":
        raise ProductImportForbiddenError()

    if batch.import_status == "COMMITTED":
        return ProductImportCommitResponse(
            idempotent_replay=True,
            batch=batch_to_summary(batch),
        )

    if (
        batch.import_status != "PREVIEW_VALID"
        or batch.error_rows > 0
        or batch.conflict_products_count > 0
        or not batch.normalized_payload_json
    ):
        raise ProductImportConflictError(
            "Phiên xem trước chứa lỗi hoặc xung đột danh mục nên không thể xác nhận nhập."
        )

    raw_rows = json.loads(batch.normalized_payload_json)
    candidate_ids = [str(row["external_product_id"]) for row in raw_rows]
    existing_map: dict[str, ExistingProductSnapshot] = load_existing_products_map(
        session,
        source_namespace=profile.source_namespace,
        external_product_ids=candidate_ids,
    )

    # Re-evaluate against current locked DB state to guarantee zero partial insert on conflict
    reverified_inserts: list[dict[str, object]] = []
    reverified_repairs: list[dict[str, object]] = []
    duplicate_skips = 0
    conflict_errors: list[ProductImportError] = []

    for row in raw_rows:
        ext_id = str(row["external_product_id"])
        existing = existing_map.get(ext_id)
        selling = (
            Decimal(str(row["selling_price"])).quantize(Decimal("0.01"))
            if row.get("selling_price") is not None
            else None
        )
        cost = (
            Decimal(str(row["cost_price"])).quantize(Decimal("0.01"))
            if row.get("cost_price") is not None
            else None
        )
        init_stock = int(row["initial_stock"])
        reorder_pt = int(row["reorder_point"]) if row.get("reorder_point") is not None else None
        raw_unit = str(row["unit"]) if row.get("unit") is not None else None
        raw_parent_cat = str(row["parent_category"]) if row.get("parent_category") is not None else None
        raw_purchase_unit = str(row["purchase_unit"]) if row.get("purchase_unit") is not None else None
        conv_factor = (
            Decimal(str(row["unit_conversion_factor"])).quantize(Decimal("0.0001"))
            if row.get("unit_conversion_factor") is not None
            else Decimal("1")
        )

        if existing is None:
            reverified_inserts.append(row)
        else:
            parsed_row = ParsedProductRow(
                row_number=int(row["row_number"]),
                external_product_id=ext_id,
                product_name=str(row["product_name"]),
                category=str(row["category"]),
                category_normalized=normalize_category_key(str(row["category"])),
                unit=raw_unit,
                selling_price=selling,
                cost_price=cost,
                currency=str(row["currency"]),
                initial_stock=init_stock,
                reorder_point=reorder_pt,
                status=str(row["status"]),  # type: ignore[arg-type]
                parent_category=raw_parent_cat,
                purchase_unit=raw_purchase_unit,
                unit_conversion_factor=conv_factor,
            )
            action = classify_existing_product_row(
                parsed_row,
                existing,
                profile_classification=batch.data_classification,
                has_cost_column=bool(row.get("has_cost_column", True)),
            )
            if action == "DUPLICATE_SKIP":
                duplicate_skips += 1
            elif action == "REPAIR_UPDATE":
                reverified_repairs.append(row)
            else:
                conflict_errors.append(
                    ProductImportError(
                        batch_id=batch.id,
                        row_number=int(row["row_number"]),
                        field_name="product_id",
                        error_code="PRODUCT_CONFLICT",
                        message="Mã sản phẩm vừa xuất hiện trong danh mục với dữ liệu khác.",
                        product_id_ref=ext_id,
                    )
                )

    if conflict_errors:
        batch.import_status = "PREVIEW_INVALID"
        batch.conflict_products_count = len(conflict_errors)
        batch.error_rows = len({err.row_number for err in conflict_errors})
        batch.normalized_payload_json = None
        session.add_all(conflict_errors)
        session.commit()
        raise ProductImportConflictError(
            "Danh mục vừa thay đổi và phát sinh xung đột mã sản phẩm. Vui lòng kiểm tra lại tệp."
        )

    now = _utc_now()
    inserted_products = 0
    repaired_products = 0
    stock_initialized = 0

    allocated_import_codes = allocate_product_codes(
        session,
        source_namespace=profile.source_namespace,
        count=len(reverified_inserts),
    )

    for row, allocated_code in zip(reverified_inserts, allocated_import_codes):
        raw_parent_cat = str(row["parent_category"]) if row.get("parent_category") is not None else None
        category = get_or_create_category(
            session,
            source_namespace=profile.source_namespace,
            category_name=str(row["category"]),
            parent_category_name=raw_parent_cat,
        )
        selling = (
            Decimal(str(row["selling_price"])).quantize(Decimal("0.01"))
            if row.get("selling_price") is not None
            else None
        )
        cost = (
            Decimal(str(row["cost_price"])).quantize(Decimal("0.01"))
            if row.get("cost_price") is not None
            else None
        )
        init_stock = int(row["initial_stock"])
        reorder_pt = int(row["reorder_point"]) if row.get("reorder_point") is not None else None
        raw_unit = str(row["unit"]) if row.get("unit") is not None else None
        raw_purchase_unit = str(row["purchase_unit"]) if row.get("purchase_unit") is not None else None
        conv_factor = (
            Decimal(str(row["unit_conversion_factor"])).quantize(Decimal("0.0001"))
            if row.get("unit_conversion_factor") is not None
            else Decimal("1")
        )

        product = Product(
            public_id=_generate_public_id("prd"),
            source_namespace=profile.source_namespace,
            external_product_id=str(row["external_product_id"]),
            product_code=allocated_code,
            product_name=str(row["product_name"]),
            search_text_normalized=build_product_search_text(
                product_name=str(row["product_name"]),
                sku=str(row["external_product_id"]),
                product_code=allocated_code,
                category_name=category.name,
            ),
            category_id=category.id,
            unit=raw_unit,
            purchase_unit=raw_purchase_unit,
            unit_conversion_factor=conv_factor,
            selling_price=selling,
            cost_price=cost,
            currency=str(row["currency"]),
            reorder_point=reorder_pt,
            status=str(row["status"]),
            data_classification=batch.data_classification,
            provenance_confirmed_by=batch.provenance_confirmed_by,
            last_import_batch_id=batch.id,
            created_by_user_id=current_user.id,
            updated_by_user_id=current_user.id,
            created_at=now,
            updated_at=now,
        )
        session.add(product)
        session.flush()

        if selling is not None:
            _record_price_audit(
                session,
                source_namespace=profile.source_namespace,
                product_id=product.id,
                price_field="BASE_SELLING_PRICE",
                old_price=None,
                new_price=selling,
                currency=str(row["currency"]),
                reason=f"Nhập danh mục từ tệp {batch.original_filename}"[:255],
                changed_by_user_id=current_user.id,
                created_at=now,
            )
        if cost is not None:
            _record_price_audit(
                session,
                source_namespace=profile.source_namespace,
                product_id=product.id,
                price_field="BASE_COST_PRICE",
                old_price=None,
                new_price=cost,
                currency=str(row["currency"]),
                reason=f"Nhập danh mục từ tệp {batch.original_filename}"[:255],
                changed_by_user_id=current_user.id,
                created_at=now,
            )

        inv = InventoryItem(
            product_id=product.id,
            source_namespace=profile.source_namespace,
            on_hand_quantity=init_stock,
            last_adjusted_at=now if init_stock > 0 else None,
            last_adjusted_by_user_id=current_user.id if init_stock > 0 else None,
            updated_at=now,
        )
        session.add(inv)
        inserted_products += 1

        if init_stock > 0:
            stock_initialized += 1
            session.add(
                InventoryAdjustment(
                    public_id=_generate_public_id("adj"),
                    source_namespace=profile.source_namespace,
                    product_id=product.id,
                    adjustment_type="INITIAL_IMPORT",
                    quantity_delta=init_stock,
                    quantity_before=0,
                    quantity_after=init_stock,
                    reason=f"Nhập danh mục từ tệp {batch.original_filename}"[:500],
                    idempotency_key=f"{batch.public_id}:{product.external_product_id}"[:64],
                    adjusted_by_user_id=current_user.id,
                    import_batch_id=batch.id,
                    created_at=now,
                )
            )

    if reverified_repairs:
        repair_ext_ids = [str(row["external_product_id"]) for row in reverified_repairs]
        locked_targets = (
            session.execute(
                select(Product)
                .where(
                    Product.source_namespace == profile.source_namespace,
                    Product.external_product_id.in_(repair_ext_ids),
                )
                .order_by(Product.id.asc())
                .with_for_update()
            )
            .scalars()
            .all()
        )
        target_by_ext = {prod.external_product_id: prod for prod in locked_targets}
        for row in reverified_repairs:
            ext_id = str(row["external_product_id"])
            prod = target_by_ext.get(ext_id)
            if prod is None:
                continue
            was_unpriced = prod.selling_price is None
            selling = (
                Decimal(str(row["selling_price"])).quantize(Decimal("0.01"))
                if row.get("selling_price") is not None
                else None
            )
            cost = (
                Decimal(str(row["cost_price"])).quantize(Decimal("0.01"))
                if row.get("cost_price") is not None
                else None
            )
            reorder_pt = int(row["reorder_point"]) if row.get("reorder_point") is not None else None
            raw_unit = str(row["unit"]) if row.get("unit") is not None else None
            raw_purchase_unit = str(row["purchase_unit"]) if row.get("purchase_unit") is not None else None
            conv_factor = (
                Decimal(str(row["unit_conversion_factor"])).quantize(Decimal("0.0001"))
                if row.get("unit_conversion_factor") is not None
                else Decimal("1")
            )

            if prod.selling_price is None and selling is not None:
                _record_price_audit(
                    session,
                    source_namespace=profile.source_namespace,
                    product_id=prod.id,
                    price_field="BASE_SELLING_PRICE",
                    old_price=None,
                    new_price=selling,
                    currency=prod.currency,
                    reason=f"Bổ sung giá từ tệp {batch.original_filename}"[:255],
                    changed_by_user_id=current_user.id,
                    created_at=now,
                )
                prod.selling_price = selling
            if prod.cost_price is None and cost is not None:
                _record_price_audit(
                    session,
                    source_namespace=profile.source_namespace,
                    product_id=prod.id,
                    price_field="BASE_COST_PRICE",
                    old_price=None,
                    new_price=cost,
                    currency=prod.currency,
                    reason=f"Bổ sung giá vốn từ tệp {batch.original_filename}"[:255],
                    changed_by_user_id=current_user.id,
                    created_at=now,
                )
                prod.cost_price = cost
            if prod.reorder_point is None and reorder_pt is not None:
                prod.reorder_point = reorder_pt
            if prod.unit is None and raw_unit is not None:
                prod.unit = raw_unit
            if prod.purchase_unit is None and raw_purchase_unit is not None:
                prod.purchase_unit = raw_purchase_unit
            if prod.unit_conversion_factor == Decimal("1") and conv_factor != Decimal("1"):
                prod.unit_conversion_factor = conv_factor
            if was_unpriced and str(row["status"]) != prod.status:
                prod.status = str(row["status"])
            prod.last_import_batch_id = batch.id
            prod.updated_by_user_id = current_user.id
            prod.updated_at = now
            repaired_products += 1

    batch.import_status = "COMMITTED"
    batch.inserted_products_count = inserted_products
    batch.repaired_products_count = repaired_products
    batch.skipped_duplicate_products_count = duplicate_skips
    batch.stock_initialized_count = stock_initialized
    batch.committed_at = now
    batch.normalized_payload_json = None
    session.commit()
    invalidate_catalog_cache(profile.source_namespace)

    return ProductImportCommitResponse(
        idempotent_replay=False,
        batch=batch_to_summary(batch),
    )


def create_inventory_import_preview(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: InventoryImportPreviewRequest,
) -> InventoryImportPreviewResponse:
    profile = resolve_sales_source_profile(settings, payload.source_profile)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    if scope.enforced and not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()

    catalog_products, exact_map, latest_map = load_inventory_import_context(
        session,
        source_namespace=profile.source_namespace,
    )
    parsed = parse_and_validate_inventory_csv(
        filename=payload.filename,
        csv_text=payload.csv_text,
        profile=profile,
        catalog_products=catalog_products,
        existing_exact_snapshots=exact_map,
        existing_latest_locations=latest_map,
    )
    if scope.enforced and not scope.has_all_access:
        for loc_name in {entry.item.location for entry in parsed.classified_rows}:
            assert_location_name_permitted(scope, loc_name)

    import_id = _generate_public_id("iib")
    import_status = "PREVIEW_VALID" if parsed.can_commit else "PREVIEW_INVALID"
    serialized_rows = [
        {
            "row_number": entry.item.row_number,
            "snapshot_date": entry.item.snapshot_date.isoformat(),
            "external_product_id": entry.item.external_product_id,
            "location": entry.item.location,
            "quantity_on_hand": entry.item.quantity_on_hand,
            "reorder_level": entry.item.reorder_level,
            "unit": entry.item.unit,
            "currency": entry.item.currency,
            "action": entry.action,
        }
        for entry in parsed.classified_rows
    ]

    batch = InventoryImportBatch(
        public_id=import_id,
        source_namespace=profile.source_namespace,
        source_profile=profile.profile_id,
        data_classification=profile.data_classification,
        provenance_confirmed_by=profile.provenance_confirmed_by,
        currency=profile.currency,
        original_filename=parsed.sanitized_filename,
        file_checksum_sha256=parsed.file_checksum_sha256,
        file_size_bytes=parsed.file_size_bytes,
        import_status=import_status,
        snapshot_date_min=parsed.snapshot_date_min,
        snapshot_date_max=parsed.snapshot_date_max,
        locations_count=parsed.locations_count,
        total_rows=parsed.total_rows,
        valid_rows=parsed.valid_rows,
        error_rows=parsed.error_rows,
        warning_count=len(parsed.warnings),
        new_snapshots_count=parsed.new_snapshots_count,
        duplicate_rows_count=parsed.duplicate_rows_count,
        conflict_rows_count=parsed.conflict_rows_count,
        total_quantity_in_file=parsed.total_quantity_in_file,
        normalized_payload_json=json.dumps(serialized_rows, ensure_ascii=False)
        if parsed.can_commit
        else None,
        preview_sample_json=json.dumps(
            [row.model_dump(mode="json") for row in parsed.preview_rows],
            ensure_ascii=False,
        ),
        warnings_json=json.dumps(
            [warn.model_dump(mode="json") for warn in parsed.warnings],
            ensure_ascii=False,
        ),
        created_by_user_id=current_user.id,
    )
    session.add(batch)
    session.flush()

    if parsed.errors:
        session.add_all(
            [
                InventoryImportError(
                    batch_id=batch.id,
                    row_number=err.row_number,
                    field_name=err.field_name,
                    error_code=err.error_code,
                    message=err.message,
                    product_id_ref=err.product_id_ref,
                )
                for err in parsed.errors
            ]
        )

    session.commit()
    summary = inventory_batch_to_summary(batch)
    return InventoryImportPreviewResponse(
        **summary.model_dump(),
        warnings=list(parsed.warnings),
        preview_rows=list(parsed.preview_rows),
        errors_preview=list(parsed.errors[:PREVIEW_ERRORS_SLICE_LIMIT]),
        has_more_errors=len(parsed.errors) > PREVIEW_ERRORS_SLICE_LIMIT,
    )


def commit_inventory_import_preview(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    import_id: str,
    counted_at: datetime | None = None,
) -> InventoryImportCommitResponse:
    """`counted_at`: when the goods were counted. Needed when stock moved since; what moved afterwards is added."""
    profile = resolve_sales_source_profile(settings, None)
    _acquire_namespace_lock(session, profile.source_namespace)

    batch = session.execute(
        select(InventoryImportBatch)
        .where(
            InventoryImportBatch.public_id == import_id,
            InventoryImportBatch.source_namespace == profile.source_namespace,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if batch is None:
        raise ProductImportNotFoundError("Không tìm thấy phiên kiểm tra tệp tồn kho.")

    if batch.created_by_user_id != current_user.id and current_user.role != "admin":
        raise ProductImportForbiddenError()

    if batch.import_status == "COMMITTED":
        return InventoryImportCommitResponse(
            idempotent_replay=True,
            batch=inventory_batch_to_summary(batch),
        )

    if (
        batch.import_status != "PREVIEW_VALID"
        or batch.error_rows > 0
        or batch.conflict_rows_count > 0
        or not batch.normalized_payload_json
    ):
        raise ProductImportConflictError(
            "Phiên xem trước tồn kho chứa lỗi hoặc xung đột nên không thể xác nhận."
        )

    raw_rows = json.loads(batch.normalized_payload_json)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    if scope.enforced and not scope.has_all_access:
        if not scope.allowed_location_ids:
            raise LocationAccessDeniedError()
        for loc_name in {str(row["location"]) for row in raw_rows}:
            assert_location_name_permitted(scope, loc_name)

    catalog_products, exact_map, latest_map = load_inventory_import_context(
        session,
        source_namespace=profile.source_namespace,
    )

    reverified_apply: list[dict[str, object]] = []
    duplicate_skips = 0
    conflict_errors: list[InventoryImportError] = []

    for row in raw_rows:
        ext_id = str(row["external_product_id"])
        snap_date = date.fromisoformat(str(row["snapshot_date"]))
        location = str(row["location"])
        qty = int(row["quantity_on_hand"])
        reorder_lvl = int(row["reorder_level"]) if row.get("reorder_level") is not None else None
        unit_val = str(row["unit"]) if row.get("unit") is not None else None
        currency = str(row["currency"])

        if ext_id not in catalog_products:
            conflict_errors.append(
                InventoryImportError(
                    batch_id=batch.id,
                    row_number=int(row["row_number"]),
                    field_name="product_id",
                    error_code="UNKNOWN_PRODUCT_ID",
                    message="Mã sản phẩm không còn tồn tại trong danh mục.",
                    product_id_ref=ext_id,
                )
            )
            continue

        exact_prev = exact_map.get((snap_date, ext_id, location))
        latest_prev = latest_map.get((ext_id, location))
        if exact_prev is not None:
            if (
                exact_prev.quantity_on_hand == qty
                and exact_prev.reorder_level == reorder_lvl
                and exact_prev.currency == currency
                and (exact_prev.unit is None or unit_val is None or exact_prev.unit == unit_val)
            ):
                duplicate_skips += 1
            else:
                conflict_errors.append(
                    InventoryImportError(
                        batch_id=batch.id,
                        row_number=int(row["row_number"]),
                        field_name="quantity_on_hand",
                        error_code="SNAPSHOT_CONFLICT",
                        message="Dữ liệu tồn kho của cùng ngày và địa điểm vừa thay đổi.",
                        product_id_ref=ext_id,
                    )
                )
        elif latest_prev is not None and snap_date < latest_prev.snapshot_date:
            conflict_errors.append(
                InventoryImportError(
                    batch_id=batch.id,
                    row_number=int(row["row_number"]),
                    field_name="snapshot_date",
                    error_code="STALE_SNAPSHOT_DATE",
                    message="Ngày chốt tồn kho cũ hơn mốc đã cập nhật.",
                    product_id_ref=ext_id,
                )
            )
        else:
            reverified_apply.append(row)

    if conflict_errors:
        batch.import_status = "PREVIEW_INVALID"
        batch.conflict_rows_count = len(conflict_errors)
        batch.error_rows = len({err.row_number for err in conflict_errors})
        batch.normalized_payload_json = None
        session.add_all(conflict_errors)
        session.commit()
        raise ProductImportConflictError(
            "Dữ liệu tồn kho vừa phát sinh xung đột. Vui lòng kiểm tra lại tệp."
        )

    from app.modules.inventory.service import (
        goods_moved_since_count,
        lock_stock_for_snapshot_import_in_tx,
        reconcile_snapshot_import_via_ledger_in_tx,
    )

    now = _utc_now()
    if counted_at is not None:
        if counted_at > now:
            raise InvalidProductDataError("Giờ đếm hàng không được ở tương lai.")
        if vietnam_date(counted_at).isoformat() not in {str(r["snapshot_date"]) for r in raw_rows}:
            raise InvalidProductDataError("Giờ đếm hàng phải thuộc ngày chốt ghi trong tệp.")
    file_rows = [
        (catalog_products[str(r["external_product_id"])].product_db_id, str(r["location"])) for r in reverified_apply
    ]
    lock_stock_for_snapshot_import_in_tx(
        session, source_namespace=profile.source_namespace, rows=file_rows, now=now
    )
    moved = goods_moved_since_count(
        session,
        source_namespace=profile.source_namespace,
        rows=[
            (pid, loc, date.fromisoformat(str(r["snapshot_date"])), int(r["quantity_on_hand"]))
            for (pid, loc), r in zip(file_rows, reverified_apply, strict=True)
        ],
        counted_at=counted_at,
    )
    affected_product_ids: set[int] = set()
    existing_loc_rows = (
        session.execute(
            select(InventoryLocationStock)
            .where(
                InventoryLocationStock.source_namespace == profile.source_namespace,
                InventoryLocationStock.product_id.in_({pid for pid, _ in file_rows}),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        .scalars()
        .all()
    )
    loc_by_key = {(loc.product_id, loc.location): loc for loc in existing_loc_rows}

    for row in reverified_apply:
        ext_id = str(row["external_product_id"])
        target = catalog_products[ext_id]
        prod_db_id = target.product_db_id
        snap_date = date.fromisoformat(str(row["snapshot_date"]))
        location = str(row["location"])
        qty = int(row["quantity_on_hand"])
        reorder_lvl = int(row["reorder_level"]) if row.get("reorder_level") is not None else None
        unit_val = str(row["unit"]) if row.get("unit") is not None else target.unit
        currency = str(row["currency"])

        affected_product_ids.add(prod_db_id)
        session.add(
            InventorySnapshotRecord(
                source_namespace=profile.source_namespace,
                snapshot_date=snap_date,
                product_id=prod_db_id,
                location=location,
                quantity_on_hand=qty,
                reorder_level=reorder_lvl,
                unit=unit_val,
                currency=currency,
                import_batch_id=batch.id,
                created_at=now,
            )
        )

        on_shelf = qty + moved.get((prod_db_id, location), 0)  # the record above keeps the count as it was made
        existing_loc = loc_by_key.get((prod_db_id, location))
        if existing_loc is not None:
            existing_loc.snapshot_date = snap_date
            existing_loc.quantity_on_hand = on_shelf
            existing_loc.reorder_level = reorder_lvl
            existing_loc.unit = unit_val
            existing_loc.currency = currency
            existing_loc.last_import_batch_id = batch.id
            existing_loc.updated_at = now
        else:
            new_loc = InventoryLocationStock(
                source_namespace=profile.source_namespace,
                product_id=prod_db_id,
                location=location,
                snapshot_date=snap_date,
                quantity_on_hand=on_shelf,
                reorder_level=reorder_lvl,
                unit=unit_val,
                currency=currency,
                last_import_batch_id=batch.id,
                updated_at=now,
            )
            session.add(new_loc)
            loc_by_key[(prod_db_id, location)] = new_loc

    session.flush()

    updated_products = 0
    adjustments_created = 0
    if affected_product_ids:
        sorted_pids = sorted(affected_product_ids)
        agg_rows = session.execute(
            select(
                InventoryLocationStock.product_id,
                func.coalesce(func.sum(InventoryLocationStock.quantity_on_hand), 0),
                func.coalesce(func.sum(InventoryLocationStock.reorder_level), 0),
                func.count(InventoryLocationStock.reorder_level),
            )
            .where(
                InventoryLocationStock.source_namespace == profile.source_namespace,
                InventoryLocationStock.product_id.in_(sorted_pids),
            )
            .group_by(InventoryLocationStock.product_id)
        ).all()
        agg_by_pid = {
            int(pid): (int(qty_sum), int(reorder_sum), int(reorder_cnt))
            for pid, qty_sum, reorder_sum, reorder_cnt in agg_rows
        }

        locked_prods = (
            session.execute(
                select(Product)
                .where(Product.id.in_(sorted_pids))
                .order_by(Product.id.asc())
                .with_for_update()
            )
            .scalars()
            .all()
        )
        prod_by_id = {p.id: p for p in locked_prods}

        locked_invs = (
            session.execute(
                select(InventoryItem)
                .where(InventoryItem.product_id.in_(sorted_pids))
                .order_by(InventoryItem.product_id.asc())
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            .scalars()
            .all()
        )
        inv_by_pid = {inv.product_id: inv for inv in locked_invs}

        date_label = (
            batch.snapshot_date_max.isoformat()
            if batch.snapshot_date_max is not None
            else now.date().isoformat()
        )

        for pid in sorted_pids:
            qty_sum, reorder_sum, reorder_cnt = agg_by_pid.get(pid, (0, 0, 0))
            prod = prod_by_id[pid]
            inv = inv_by_pid.get(pid)
            if inv is None:
                before_qty = 0
                inv = InventoryItem(
                    product_id=pid,
                    source_namespace=profile.source_namespace,
                    on_hand_quantity=qty_sum,
                    last_adjusted_at=now,
                    last_adjusted_by_user_id=current_user.id,
                    updated_at=now,
                )
                session.add(inv)
            else:
                before_qty = int(inv.on_hand_quantity)
                inv.on_hand_quantity = qty_sum
                inv.last_adjusted_at = now
                inv.last_adjusted_by_user_id = current_user.id
                inv.updated_at = now

            if prod.reorder_point is None and reorder_cnt > 0:
                prod.reorder_point = reorder_sum
                prod.updated_by_user_id = current_user.id
                prod.updated_at = now

            updated_products += 1
            adjustments_created += 1
            session.add(
                InventoryAdjustment(
                    public_id=_generate_public_id("adj"),
                    source_namespace=profile.source_namespace,
                    product_id=pid,
                    adjustment_type="SNAPSHOT_IMPORT",
                    quantity_delta=qty_sum - before_qty,
                    quantity_before=before_qty,
                    quantity_after=qty_sum,
                    reason=f"Cập nhật tồn kho từ tệp {batch.original_filename} (mốc {date_label})"[:500],
                    idempotency_key=f"{batch.public_id}:{prod.external_product_id}"[:64],
                    adjusted_by_user_id=current_user.id,
                    created_at=now,
                )
            )

    reconcile_rows = [
        (
            pid,
            loc,
            int(r["quantity_on_hand"]) + moved.get((pid, loc), 0),
            int(r["reorder_level"]) if r.get("reorder_level") is not None else None,
            date.fromisoformat(str(r["snapshot_date"])),
        )
        for (pid, loc), r in zip(file_rows, reverified_apply, strict=True)
    ]
    reconcile_snapshot_import_via_ledger_in_tx(
        session,
        source_namespace=profile.source_namespace,
        batch_public_id=batch.public_id,
        filename=batch.original_filename,
        imported_rows=reconcile_rows,
        actor_user_id=current_user.id,
        now=now,
        counted_at=counted_at,
    )

    batch.import_status = "COMMITTED"
    batch.duplicate_rows_count = duplicate_skips
    batch.updated_products_count = updated_products
    batch.adjustments_created_count = adjustments_created
    batch.committed_at = now
    batch.normalized_payload_json = None
    session.commit()
    invalidate_catalog_cache(profile.source_namespace)

    return InventoryImportCommitResponse(
        idempotent_replay=False,
        batch=inventory_batch_to_summary(batch),
    )


def create_category(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic | None = None,
    payload: CreateCategoryRequest,
) -> CategoryTreeItem:
    profile = resolve_sales_source_profile(settings, None)
    if current_user is not None:
        _require_chain_catalog_write_access(
            session,
            current_user=current_user,
            source_namespace=profile.source_namespace,
        )
    _acquire_namespace_lock(session, profile.source_namespace)
    norm = normalize_category_key(payload.name)
    existing = session.execute(
        select(ProductCategory).where(
            ProductCategory.source_namespace == profile.source_namespace,
            ProductCategory.normalized_name == norm,
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise ProductConflictError(f"Danh mục '{payload.name}' đã tồn tại.")

    parent_cat: ProductCategory | None = None
    if payload.parent_category_id and payload.parent_category_id.strip():
        parent_cat = session.execute(
            select(ProductCategory).where(
                ProductCategory.source_namespace == profile.source_namespace,
                ProductCategory.public_id == payload.parent_category_id.strip(),
            )
        ).scalar_one_or_none()
        if parent_cat is None:
            raise InvalidProductDataError("Không tìm thấy danh mục cha đã chọn.")

    cat = ProductCategory(
        public_id=_generate_public_id("cat")[:24],
        source_namespace=profile.source_namespace,
        name=payload.name,
        normalized_name=norm[:120],
        parent_id=parent_cat.id if parent_cat is not None else None,
        description=payload.description,
        sort_order=payload.sort_order,
        is_active=True,
    )
    session.add(cat)
    session.commit()
    invalidate_catalog_cache(profile.source_namespace)
    tree = list_category_tree(session, source_namespace=profile.source_namespace)
    for item in tree.items:
        if item.category_id == cat.public_id:
            return item
    raise ProductNotFoundError("Không thể tải danh mục vừa tạo.")


def update_category(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic | None = None,
    category_id: str,
    payload: UpdateCategoryRequest,
) -> CategoryTreeItem:
    profile = resolve_sales_source_profile(settings, None)
    if current_user is not None:
        _require_chain_catalog_write_access(
            session,
            current_user=current_user,
            source_namespace=profile.source_namespace,
        )
    _acquire_namespace_lock(session, profile.source_namespace)
    cat = session.execute(
        select(ProductCategory).where(
            ProductCategory.source_namespace == profile.source_namespace,
            ProductCategory.public_id == category_id,
        )
    ).scalar_one_or_none()
    if cat is None:
        raise ProductNotFoundError("Không tìm thấy danh mục cần cập nhật.")

    fields_set = payload.model_fields_set
    if "name" in fields_set and payload.name is not None:
        new_norm = normalize_category_key(payload.name)
        dup = session.execute(
            select(ProductCategory).where(
                ProductCategory.source_namespace == profile.source_namespace,
                ProductCategory.normalized_name == new_norm,
                ProductCategory.id != cat.id,
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise ProductConflictError(f"Danh mục '{payload.name}' đã tồn tại.")
        cat.name = payload.name
        cat.normalized_name = new_norm[:120]

    if "parent_category_id" in fields_set:
        if payload.parent_category_id is None or not payload.parent_category_id.strip():
            cat.parent_id = None
        else:
            target_parent = session.execute(
                select(ProductCategory).where(
                    ProductCategory.source_namespace == profile.source_namespace,
                    ProductCategory.public_id == payload.parent_category_id.strip(),
                )
            ).scalar_one_or_none()
            if target_parent is None:
                raise InvalidProductDataError("Không tìm thấy danh mục cha đã chọn.")
            if target_parent.id == cat.id:
                raise InvalidProductDataError("Danh mục không thể tự làm danh mục cha của chính nó.")
            cursor: ProductCategory | None = target_parent
            visited: set[int] = {cat.id}
            while cursor is not None:
                if cursor.id in visited:
                    raise InvalidProductDataError(
                        "Cấu trúc cây danh mục bị vòng lặp: không thể chọn danh mục con làm danh mục cha."
                    )
                visited.add(cursor.id)
                cursor = (
                    session.get(ProductCategory, cursor.parent_id)
                    if cursor.parent_id is not None
                    else None
                )
            cat.parent_id = target_parent.id

    if "description" in fields_set:
        cat.description = payload.description
    if "sort_order" in fields_set and payload.sort_order is not None:
        cat.sort_order = payload.sort_order
    if "is_active" in fields_set and payload.is_active is not None:
        cat.is_active = payload.is_active

    cat.updated_at = _utc_now()
    session.commit()
    invalidate_catalog_cache(profile.source_namespace)
    tree = list_category_tree(session, source_namespace=profile.source_namespace)
    for item in tree.items:
        if item.category_id == cat.public_id:
            return item
    raise ProductNotFoundError("Không tìm thấy danh mục sau khi cập nhật.")


def _assert_product_units_are_consistent(
    product: Product | None,
    *,
    unit: str | None,
    purchase_unit: str | None,
    factor: Decimal,
) -> None:
    if purchase_unit and factor > 1 and same_unit(purchase_unit, unit):
        raise InvalidProductDataError(
            f"Đơn vị nhập mua và đơn vị bán đều là '{unit}' nên hệ số quy đổi phải là 1."
        )
    clash = next(
        (
            v
            for v in (product.variants if product is not None else ())
            if v.status == "ACTIVE" and v.unit_conversion_factor > 1 and same_unit(v.selling_unit, unit)
        ),
        None,
    )
    if clash is not None and not same_unit(product.unit, unit):
        raise InvalidProductDataError(
            f"Đơn vị '{unit}' đang là đơn vị bán của quy cách '{clash.variant_name}' "
            f"({int(clash.unit_conversion_factor)} {product.unit}). Hãy giữ đơn vị gốc nhỏ hơn quy cách này."
        )


def _has_stock_or_transactions(session: Session, product: Product) -> bool:
    from app.modules.commerce.models import CommerceOrderItem
    from app.modules.inventory.models import StockBalance, StockLedgerEntry
    from app.modules.purchasing.models import PurchaseOrderLine
    from app.modules.sales.models import OperationalSaleLine, SalesOrder, SalesOrderItem

    used = [
        select(model.id).where(model.product_id == product.id)
        for model in (StockLedgerEntry, OperationalSaleLine, CommerceOrderItem, PurchaseOrderLine)
    ]
    used += [
        select(StockBalance.id).where(StockBalance.product_id == product.id, StockBalance.on_hand_quantity != 0),
        select(InventoryItem.product_id).where(InventoryItem.product_id == product.id, InventoryItem.on_hand_quantity != 0),
        select(InventoryLocationStock.id).where(
            InventoryLocationStock.product_id == product.id, InventoryLocationStock.quantity_on_hand != 0
        ),
        select(SalesOrderItem.id)
        .join(SalesOrder, SalesOrder.id == SalesOrderItem.order_id)
        .where(
            SalesOrder.source_namespace == product.source_namespace,
            SalesOrderItem.product_id == product.external_product_id,
        ),
    ]
    return any(session.scalar(stmt.limit(1)) is not None for stmt in used)


def change_base_unit(
    session: Session,
    *,
    product: Product,
    new_unit: str | None,
    confirmed_old_unit: str | None,
    reason: str | None,
    current_user: AuthUserPublic,
    now: datetime,
) -> None:
    """Set the unit that stock, base prices and costs are counted in. The caller commits.

    No quantity is ever converted. Once the product has stock or transactions the change is only a rename, so the
    person must confirm that one old unit is exactly one new unit; a different pack size needs its own pack or product.
    """
    new_unit = " ".join((new_unit or "").split()) or None
    old_unit = session.scalar(select(Product.unit).where(Product.id == product.id).with_for_update())
    if not (old_unit or "").strip() or same_unit(old_unit, new_unit):
        product.unit = new_unit
        return
    _assert_product_units_are_consistent(
        product, unit=new_unit, purchase_unit=product.purchase_unit, factor=product.unit_conversion_factor
    )
    reason = " ".join((reason or "").split())
    if _has_stock_or_transactions(session, product):
        if new_unit is None:
            raise InvalidProductDataError("Sản phẩm đã có tồn kho hoặc giao dịch nên không được để trống đơn vị.")
        if confirmed_old_unit is None or not same_unit(confirmed_old_unit, old_unit):
            raise ProductConflictError(
                f"Sản phẩm đã có tồn kho hoặc giao dịch tính theo '{old_unit}'. Chỉ đổi được tên đơn vị khi "
                f"1 {old_unit} bằng đúng 1 {new_unit}. Nếu khác quy cách, hãy tạo quy cách hoặc sản phẩm mới.",
                error_code="UNIT_CHANGE_NEEDS_CONFIRMATION",
            )
        if len(reason) < 2:
            raise InvalidProductDataError(
                "Vui lòng nhập lý do đổi tên đơn vị.", error_code="UNIT_CHANGE_REASON_REQUIRED"
            )
    product.unit = new_unit
    if new_unit is not None:
        # Current settings that name the base unit follow it: a 1:1 pack left on the old name would lose its price.
        # Orders, receipts, returns and snapshots keep the name they were written with.
        from app.modules.purchasing.models import SupplierProductTerm

        for pack in product.variants:
            if pack.unit_conversion_factor == 1 and same_unit(pack.selling_unit, old_unit):
                pack.selling_unit = new_unit
        for model, column in ((SupplierProductTerm, "base_stock_unit"), (InventoryLocationStock, "unit")):
            for row in session.scalars(select(model).where(model.product_id == product.id)):
                if same_unit(getattr(row, column), old_unit):
                    setattr(row, column, new_unit)
    record_central_audit_event(
        session,
        source_namespace=product.source_namespace,
        event_domain="OPERATIONS",
        event_action="PRODUCT_BASE_UNIT_RENAMED",
        summary_vi=f"Đổi đơn vị gốc của {product.external_product_id} từ '{old_unit}' thành '{new_unit or 'để trống'}'.",
        severity="WARNING",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="PRODUCT",
        target_id=product.public_id,
        details={"before": {"unit": old_unit}, "after": {"unit": new_unit}, "reason": reason or None},
        now=now,
    )


def _assert_pack_unit_is_consistent(product: Product, *, selling_unit: str | None, factor: Decimal) -> None:
    if factor > 1 and same_unit(selling_unit or product.unit, product.unit):
        raise InvalidProductDataError(
            f"Một {product.unit or 'đơn vị gốc'} không thể bằng {int(factor)} {product.unit or 'đơn vị gốc'}. "
            "Hãy nhập đơn vị bán của quy cách này (ví dụ Lốc, Thùng) hoặc để số lượng quy đổi là 1."
        )


def _assert_pack_factor_can_change(session: Session, variant: ProductVariant) -> None:
    """Prices and past documents were written for the old pack size, so a used pack keeps it."""
    from app.modules.commerce.models import CommerceOrderItem
    from app.modules.sales.models import OperationalSaleLine

    for model in (ProductPriceListItem, OperationalSaleLine, CommerceOrderItem):
        if session.scalar(select(model.id).where(model.variant_id == variant.id).limit(1)) is not None:
            raise ProductConflictError(
                f"Quy cách '{variant.variant_name}' đã có giá trong bảng giá hoặc đã phát sinh đơn nên không đổi được "
                "số lượng quy đổi. Hãy tạo quy cách mới và ngừng bán quy cách này."
            )


def create_product_variant(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    product_ref: str,
    payload: CreateVariantRequest,
) -> ProductVariantItem:
    profile = resolve_sales_source_profile(settings, None)
    _require_chain_catalog_write_access(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    _acquire_namespace_lock(session, profile.source_namespace)
    product = resolve_product_by_identifier(
        session,
        source_namespace=profile.source_namespace,
        product_ref=product_ref,
    )

    dup = session.execute(
        select(ProductVariant).where(
            ProductVariant.source_namespace == profile.source_namespace,
            ProductVariant.variant_sku == payload.variant_sku,
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ProductConflictError(
            f"Mã biến thể '{payload.variant_sku}' đã tồn tại trong danh mục."
        )

    _assert_pack_unit_is_consistent(product, selling_unit=payload.selling_unit, factor=payload.unit_conversion_factor)

    now = _utc_now()
    clean_attrs = {
        str(k).strip()[:64]: str(v).strip()[:120]
        for k, v in (payload.attributes or {}).items()
        if str(k).strip() and str(v).strip()
    }
    allocated_variant_code = allocate_product_codes(
        session,
        source_namespace=profile.source_namespace,
        count=1,
    )[0]
    variant = ProductVariant(
        public_id=_generate_public_id("var")[:24],
        source_namespace=profile.source_namespace,
        product_id=product.id,
        variant_sku=payload.variant_sku,
        product_code=allocated_variant_code,
        variant_name=payload.variant_name,
        attributes_json=json.dumps(clean_attrs, ensure_ascii=False) if clean_attrs else None,
        selling_unit=payload.selling_unit or product.unit,
        purchase_unit=payload.purchase_unit or product.purchase_unit,
        unit_conversion_factor=payload.unit_conversion_factor,
        selling_price=payload.selling_price,
        cost_price=payload.cost_price,
        currency=product.currency,
        status=payload.status,
        created_at=now,
        updated_at=now,
    )
    session.add(variant)
    session.flush()

    reason = payload.price_change_reason or f"Khởi tạo giá biến thể {variant.variant_sku}"
    if payload.selling_price is not None:
        _record_price_audit(
            session,
            source_namespace=profile.source_namespace,
            product_id=product.id,
            variant_id=variant.id,
            price_field="VARIANT_SELLING_PRICE",
            old_price=None,
            new_price=payload.selling_price,
            currency=variant.currency,
            reason=reason,
            changed_by_user_id=current_user.id,
            created_at=now,
        )
    if payload.cost_price is not None:
        _record_price_audit(
            session,
            source_namespace=profile.source_namespace,
            product_id=product.id,
            variant_id=variant.id,
            price_field="VARIANT_COST_PRICE",
            old_price=None,
            new_price=payload.cost_price,
            currency=variant.currency,
            reason=reason,
            changed_by_user_id=current_user.id,
            created_at=now,
        )

    session.commit()
    invalidate_catalog_cache(profile.source_namespace)
    return variant_to_item(
        variant,
        product_public_id=product.public_id,
        can_view_cost=user_can_view_cost(current_user),
    )


def update_product_variant(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    product_ref: str,
    variant_id: str,
    payload: UpdateVariantRequest,
) -> ProductVariantItem:
    profile = resolve_sales_source_profile(settings, None)
    _require_chain_catalog_write_access(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    _acquire_namespace_lock(session, profile.source_namespace)
    product = resolve_product_by_identifier(
        session,
        source_namespace=profile.source_namespace,
        product_ref=product_ref,
    )
    variant = session.execute(
        select(ProductVariant).where(
            ProductVariant.source_namespace == profile.source_namespace,
            ProductVariant.product_id == product.id,
            ProductVariant.public_id == variant_id,
        )
    ).scalar_one_or_none()
    if variant is None:
        raise ProductNotFoundError("Không tìm thấy biến thể sản phẩm.")

    now = _utc_now()
    fields_set = payload.model_fields_set
    new_unit = payload.selling_unit if "selling_unit" in fields_set else variant.selling_unit
    new_factor = (
        payload.unit_conversion_factor
        if "unit_conversion_factor" in fields_set and payload.unit_conversion_factor is not None
        else variant.unit_conversion_factor
    )
    if new_factor != variant.unit_conversion_factor:
        _assert_pack_factor_can_change(session, variant)
    if new_factor != variant.unit_conversion_factor or new_unit != variant.selling_unit:
        _assert_pack_unit_is_consistent(product, selling_unit=new_unit, factor=new_factor)
    if "variant_name" in fields_set and payload.variant_name is not None:
        variant.variant_name = payload.variant_name
    if "attributes" in fields_set:
        clean_attrs = {
            str(k).strip()[:64]: str(v).strip()[:120]
            for k, v in (payload.attributes or {}).items()
            if str(k).strip() and str(v).strip()
        }
        variant.attributes_json = json.dumps(clean_attrs, ensure_ascii=False) if clean_attrs else None
    if "selling_unit" in fields_set:
        variant.selling_unit = payload.selling_unit
    if "purchase_unit" in fields_set:
        variant.purchase_unit = payload.purchase_unit
    if "unit_conversion_factor" in fields_set and payload.unit_conversion_factor is not None:
        variant.unit_conversion_factor = payload.unit_conversion_factor

    reason = payload.price_change_reason or f"Cập nhật giá biến thể {variant.variant_sku}"
    if "selling_price" in fields_set and variant.selling_price != payload.selling_price:
        _record_price_audit(
            session,
            source_namespace=profile.source_namespace,
            product_id=product.id,
            variant_id=variant.id,
            price_field="VARIANT_SELLING_PRICE",
            old_price=variant.selling_price,
            new_price=payload.selling_price,
            currency=variant.currency,
            reason=reason,
            changed_by_user_id=current_user.id,
            created_at=now,
        )
        variant.selling_price = payload.selling_price
    if "cost_price" in fields_set and variant.cost_price != payload.cost_price:
        _record_price_audit(
            session,
            source_namespace=profile.source_namespace,
            product_id=product.id,
            variant_id=variant.id,
            price_field="VARIANT_COST_PRICE",
            old_price=variant.cost_price,
            new_price=payload.cost_price,
            currency=variant.currency,
            reason=reason,
            changed_by_user_id=current_user.id,
            created_at=now,
        )
        variant.cost_price = payload.cost_price
    if "status" in fields_set and payload.status is not None:
        variant.status = payload.status

    variant.updated_at = now
    session.commit()
    invalidate_catalog_cache(profile.source_namespace)
    return variant_to_item(
        variant,
        product_public_id=product.public_id,
        can_view_cost=user_can_view_cost(current_user),
    )


def _assert_price_list_scope_permitted(
    session: Session,
    *,
    source_namespace: str,
    current_user: AuthUserPublic,
    scope_type: str,
    channel: str | None,
    location: OrgLocation | None,
) -> None:
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=source_namespace,
    )
    if not (scope.enforced and not scope.has_all_access):
        return
    if not scope.allowed_location_ids:
        raise LocationAccessDeniedError()
    if scope_type == "GLOBAL":
        raise LocationAccessDeniedError(
            "Tài khoản giới hạn theo cửa hàng không thể tạo hoặc sửa bảng giá toàn hệ thống."
        )
    if scope_type == "LOCATION":
        if location is None:
            raise LocationAccessDeniedError()
        assert_location_id_permitted(scope, location.public_id)
    elif scope_type == "CHANNEL":
        allowed_channels = scope.allowed_sales_channels or ()
        if not channel or channel not in allowed_channels:
            raise LocationAccessDeniedError(
                "Bạn không có quyền thao tác bảng giá cho kênh bán hàng này."
            )


def create_price_list(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreatePriceListRequest,
) -> PriceListSummary:
    profile = resolve_sales_source_profile(settings, None)
    _acquire_namespace_lock(session, profile.source_namespace)

    dup = session.execute(
        select(ProductPriceList).where(
            ProductPriceList.source_namespace == profile.source_namespace,
            ProductPriceList.price_list_code == payload.price_list_code,
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ProductConflictError(f"Mã bảng giá '{payload.price_list_code}' đã tồn tại.")

    location_obj: OrgLocation | None = None
    if payload.scope_type == "LOCATION":
        location_obj = session.execute(
            select(OrgLocation).where(
                OrgLocation.source_namespace == profile.source_namespace,
                OrgLocation.public_id == str(payload.location_id).strip(),
            )
        ).scalar_one_or_none()
        if location_obj is None:
            raise InvalidProductDataError("Không tìm thấy cửa hàng/đơn vị áp dụng bảng giá.")

    clean_channel = payload.channel.strip() if payload.channel and payload.channel.strip() else None
    _assert_price_list_scope_permitted(
        session,
        source_namespace=profile.source_namespace,
        current_user=current_user,
        scope_type=payload.scope_type,
        channel=clean_channel,
        location=location_obj,
    )

    now = _utc_now()
    pl = ProductPriceList(
        public_id=_generate_public_id("prl")[:24],
        source_namespace=profile.source_namespace,
        price_list_code=payload.price_list_code,
        price_list_name=payload.price_list_name,
        scope_type=payload.scope_type,
        channel=clean_channel if payload.scope_type == "CHANNEL" else None,
        location_id=location_obj.id if location_obj is not None else None,
        currency=profile.currency,
        is_active=True,
        description=payload.description.strip() if payload.description and payload.description.strip() else None,
        created_by_user_id=current_user.id,
        created_at=now,
        updated_at=now,
    )
    session.add(pl)
    session.commit()
    return PriceListSummary(
        price_list_id=pl.public_id,
        price_list_code=pl.price_list_code,
        price_list_name=pl.price_list_name,
        scope_type=pl.scope_type,  # type: ignore[arg-type]
        channel=pl.channel,
        location_id=location_obj.public_id if location_obj is not None else None,
        location_name=location_obj.location_name if location_obj is not None else None,
        currency=pl.currency,
        is_active=pl.is_active,
        description=pl.description,
        items_count=0,
        items=[],
        updated_at=pl.updated_at,
    )


def _dates_overlap(
    start_a: date,
    end_a: date | None,
    start_b: date,
    end_b: date | None,
) -> bool:
    return (end_a is None or start_b <= end_a) and (end_b is None or start_a <= end_b)


def _price_list_for_write(
    session: Session,
    *,
    source_namespace: str,
    current_user: AuthUserPublic,
    price_list_id: str,
) -> tuple[ProductPriceList, OrgLocation | None]:
    pl = session.execute(
        select(ProductPriceList).where(
            ProductPriceList.source_namespace == source_namespace,
            ProductPriceList.public_id == price_list_id,
        )
    ).scalar_one_or_none()
    if pl is None:
        raise ProductNotFoundError("Không tìm thấy bảng giá.")
    location = session.get(OrgLocation, pl.location_id) if pl.location_id is not None else None
    _assert_price_list_scope_permitted(
        session,
        source_namespace=source_namespace,
        current_user=current_user,
        scope_type=pl.scope_type,
        channel=pl.channel,
        location=location,
    )
    return pl, location


def _add_price_row(
    session: Session,
    *,
    price_list: ProductPriceList,
    product_id: int,
    variant_id: int | None,
    unit_price: Decimal,
    effective_from: date,
    effective_to: date | None,
    note: str | None,
    actor_user_id: int,
    now: datetime,
) -> ProductPriceListItem:
    """Add one dated price, refusing a day that already has a price for the same pack in the same scope."""
    existing = session.execute(
        select(ProductPriceListItem.effective_from, ProductPriceListItem.effective_to)
        .join(ProductPriceList, ProductPriceList.id == ProductPriceListItem.price_list_id)
        .where(
            ProductPriceList.source_namespace == price_list.source_namespace,
            ProductPriceList.scope_type == price_list.scope_type,
            ProductPriceList.is_active.is_(True) if price_list.is_active else ProductPriceList.id == price_list.id,
            ProductPriceList.location_id.is_not_distinct_from(price_list.location_id),
            ProductPriceList.channel.is_not_distinct_from(price_list.channel),
            ProductPriceListItem.product_id == product_id,
            ProductPriceListItem.variant_id.is_not_distinct_from(variant_id),
        )
    ).all()
    if any(_dates_overlap(start, end, effective_from, effective_to) for start, end in existing):
        raise ProductConflictError(
            "Khoảng ngày hiệu lực bị chồng lấn với một mức giá đang hoạt động trong cùng phạm vi áp dụng."
        )
    item = ProductPriceListItem(
        public_id=_generate_public_id("pli")[:24],
        source_namespace=price_list.source_namespace,
        price_list_id=price_list.id,
        product_id=product_id,
        variant_id=variant_id,
        unit_price=unit_price,
        effective_from=effective_from,
        effective_to=effective_to,
        note=note,
        created_by_user_id=actor_user_id,
        created_at=now,
        updated_at=now,
    )
    session.add(item)
    session.flush()
    return item


def upsert_price_list_item(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    price_list_id: str,
    payload: UpsertPriceListItemRequest,
) -> PriceListItemEntry:
    profile = resolve_sales_source_profile(settings, None)
    _acquire_namespace_lock(session, profile.source_namespace)
    pl, location_obj = _price_list_for_write(
        session,
        source_namespace=profile.source_namespace,
        current_user=current_user,
        price_list_id=price_list_id,
    )

    product = resolve_product_by_identifier(
        session,
        source_namespace=profile.source_namespace,
        product_ref=payload.product_id,
    )
    variant_obj: ProductVariant | None = None
    if payload.variant_id and payload.variant_id.strip():
        variant_obj = session.execute(
            select(ProductVariant).where(
                ProductVariant.source_namespace == profile.source_namespace,
                ProductVariant.product_id == product.id,
                ProductVariant.public_id == payload.variant_id.strip(),
            )
        ).scalar_one_or_none()
        if variant_obj is None:
            raise ProductNotFoundError("Không tìm thấy biến thể thuộc sản phẩm này.")

    now = _utc_now()
    note = payload.note.strip() if payload.note and payload.note.strip() else None
    new_item = _add_price_row(
        session,
        price_list=pl,
        product_id=product.id,
        variant_id=variant_obj.id if variant_obj is not None else None,
        unit_price=Decimal(payload.unit_price),
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        note=note,
        actor_user_id=current_user.id,
        now=now,
    )
    _record_price_audit(
        session,
        source_namespace=profile.source_namespace,
        product_id=product.id,
        variant_id=new_item.variant_id,
        price_list_id=pl.id,
        price_field="PRICE_LIST_UNIT_PRICE",
        old_price=None,
        new_price=new_item.unit_price,
        currency=pl.currency,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        reason=note or f"Áp giá theo bảng giá {pl.price_list_name}",
        changed_by_user_id=current_user.id,
        created_at=now,
    )
    pl.updated_at = now
    session.commit()
    invalidate_catalog_cache(profile.source_namespace)
    return price_list_item_to_entry(
        new_item, price_list=pl, product=product, variant=variant_obj, location=location_obj
    )


def _price_row_for_change(
    session: Session, *, price_list: ProductPriceList, price_item_id: str
) -> tuple[ProductPriceListItem, Product, ProductVariant | None]:
    item = session.execute(
        select(ProductPriceListItem).where(
            ProductPriceListItem.price_list_id == price_list.id,
            ProductPriceListItem.public_id == price_item_id,
        )
    ).scalar_one_or_none()
    if item is None:
        raise ProductNotFoundError("Không tìm thấy mức giá trong bảng giá này.")
    product = session.get_one(Product, item.product_id)
    variant = session.get_one(ProductVariant, item.variant_id) if item.variant_id is not None else None
    return item, product, variant


def _stop_price_row_from(session: Session, item: ProductPriceListItem, first_day_off: date, now: datetime) -> date | None:
    """Stop a price from a day on and return its last day, or None when no whole day of it is left.

    Days already past keep the price they had, so only today and later can change. A price that would keep no earlier
    day is taken out of the list; what it was stays in the price history.
    """
    if first_day_off < vietnam_today():
        raise InvalidProductDataError(
            "Chỉ đổi được giá từ hôm nay trở đi; giá của các ngày đã qua được giữ nguyên.",
            error_code="PRICE_CHANGE_IN_PAST",
        )
    if item.effective_to is not None and first_day_off > item.effective_to:
        raise ProductConflictError(
            f"Mức giá này chỉ áp dụng đến hết ngày {item.effective_to:%d/%m/%Y}. Tải lại bảng giá rồi chọn ngày khác.",
            error_code="PRICE_ALREADY_ENDED",
        )
    if first_day_off <= item.effective_from:
        session.delete(item)
        session.flush()
        return None
    item.effective_to = first_day_off - timedelta(days=1)
    item.updated_at = now
    session.flush()
    return item.effective_to


def replace_price_list_item(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    price_list_id: str,
    price_item_id: str,
    payload: ReplacePriceListItemRequest,
) -> PriceListItemEntry:
    profile = resolve_sales_source_profile(settings, None)
    _acquire_namespace_lock(session, profile.source_namespace)
    pl, location = _price_list_for_write(
        session, source_namespace=profile.source_namespace, current_user=current_user, price_list_id=price_list_id
    )
    old, product, variant = _price_row_for_change(session, price_list=pl, price_item_id=price_item_id)
    old_price, now = old.unit_price, _utc_now()
    _stop_price_row_from(session, old, payload.effective_from, now)
    item = _add_price_row(
        session,
        price_list=pl,
        product_id=product.id,
        variant_id=variant.id if variant is not None else None,
        unit_price=Decimal(payload.unit_price),
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        note=payload.reason,
        actor_user_id=current_user.id,
        now=now,
    )
    _record_price_audit(
        session,
        source_namespace=profile.source_namespace,
        product_id=product.id,
        variant_id=item.variant_id,
        price_list_id=pl.id,
        price_field="PRICE_LIST_UNIT_PRICE",
        old_price=old_price,
        new_price=item.unit_price,
        currency=pl.currency,
        effective_from=item.effective_from,
        effective_to=item.effective_to,
        reason=f"Thay giá từ {item.effective_from:%d/%m/%Y}: {payload.reason}",
        changed_by_user_id=current_user.id,
        created_at=now,
    )
    pl.updated_at = now
    session.commit()
    invalidate_catalog_cache(profile.source_namespace)
    return price_list_item_to_entry(item, price_list=pl, product=product, variant=variant, location=location)


def end_price_list_item(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    price_list_id: str,
    price_item_id: str,
    payload: EndPriceListItemRequest,
) -> EndPriceListItemResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    _acquire_namespace_lock(session, ns)
    pl, location = _price_list_for_write(
        session, source_namespace=ns, current_user=current_user, price_list_id=price_list_id
    )
    item, product, variant = _price_row_for_change(session, price_list=pl, price_item_id=price_item_id)
    old_price, now = item.unit_price, _utc_now()
    last_day = _stop_price_row_from(session, item, payload.end_from, now)
    _record_price_audit(
        session,
        source_namespace=ns,
        product_id=product.id,
        variant_id=variant.id if variant is not None else None,
        price_list_id=pl.id,
        price_field="PRICE_LIST_UNIT_PRICE",
        old_price=old_price,
        new_price=None,
        currency=pl.currency,
        effective_from=payload.end_from,
        reason=f"Ngừng áp dụng từ {payload.end_from:%d/%m/%Y}: {payload.reason}",
        changed_by_user_id=current_user.id,
        created_at=now,
    )
    pl.updated_at = now

    channel = pl.channel
    if location is not None:
        channel = session.scalar(
            select(OrgChannelLocationMapping.legacy_channel)
            .where(
                OrgChannelLocationMapping.source_namespace == ns,
                OrgChannelLocationMapping.location_id == location.id,
                OrgChannelLocationMapping.mapping_status == "VERIFIED",
            )
            .order_by(OrgChannelLocationMapping.id)
            .limit(1)
        ) or location.location_name.strip()
    left = load_price_book(
        session, source_namespace=ns, product_ids=[product.id], effective_on=payload.end_from
    ).resolve(product, variant, location_db_id=pl.location_id, channel=channel)
    session.commit()
    invalidate_catalog_cache(ns)
    return EndPriceListItemResponse(
        end_from=payload.end_from,
        last_day=last_day,
        next_price=format_decimal_amount(left.amount),
        next_price_source=left.source,  # type: ignore[arg-type]
    )


def export_catalog_csv(
    session: Session,
    *,
    source_namespace: str,
    q: str | None = None,
    category: str | None = None,
    status_filter: ProductStatus | None = None,
    attention_only: bool = False,
    margin_band: MarginBandFilter = "ALL",
    location_id: str | None = None,
    current_user: AuthUserPublic | None = None,
) -> tuple[bytes, str]:
    """Export filtered catalog products as round-trip UTF-8 BOM CSV with formula neutralization."""
    can_view_cost = user_can_view_cost(current_user)
    rows, category_meta = load_products_for_csv_export(
        session,
        source_namespace=source_namespace,
        q=q,
        category=category,
        status_filter=status_filter,
        attention_only=attention_only,
        margin_band=margin_band,
        location_id=location_id,
        current_user=current_user,
    )
    buf = io.StringIO(newline="")
    buf.write("\ufeff")
    writer = csv.writer(buf, lineterminator="\r\n")
    if can_view_cost:
        writer.writerow(
            [
                "product_code",
                "product_id",
                "product_name",
                "category",
                "parent_category",
                "unit",
                "purchase_unit",
                "unit_conversion_factor",
                "selling_price",
                "cost_price",
                "unit_profit",
                "gross_margin_pct",
                "margin_band",
                "currency",
                "reorder_point",
                "status",
            ]
        )
    else:
        writer.writerow(
            [
                "product_code",
                "product_id",
                "product_name",
                "category",
                "parent_category",
                "unit",
                "purchase_unit",
                "unit_conversion_factor",
                "selling_price",
                "currency",
                "reorder_point",
                "status",
            ]
        )
    for prod in rows:
        parent_name = (
            category_meta[prod.category_id][0]
            if prod.category_id in category_meta
            else None
        )
        if can_view_cost:
            prof = compute_product_profitability(prod.selling_price, prod.cost_price)
            writer.writerow(
                [
                    sanitize_csv_cell(prod.product_code),
                    sanitize_csv_cell(prod.external_product_id),
                    sanitize_csv_cell(prod.product_name),
                    sanitize_csv_cell(prod.category.name if prod.category is not None else "Chưa phân loại"),
                    sanitize_csv_cell(parent_name or ""),
                    sanitize_csv_cell(prod.unit or ""),
                    sanitize_csv_cell(prod.purchase_unit or ""),
                    format_conversion_factor(prod.unit_conversion_factor),
                    format_decimal_amount(prod.selling_price) or "",
                    format_decimal_amount(prod.cost_price) or "",
                    format_signed_decimal_amount(prof.unit_profit) or "",
                    str(prof.gross_margin_pct) if prof.gross_margin_pct is not None else "",
                    prof.margin_band,
                    sanitize_csv_cell(prod.currency),
                    str(prod.reorder_point) if prod.reorder_point is not None else "",
                    prod.status,
                ]
            )
        else:
            writer.writerow(
                [
                    sanitize_csv_cell(prod.product_code),
                    sanitize_csv_cell(prod.external_product_id),
                    sanitize_csv_cell(prod.product_name),
                    sanitize_csv_cell(prod.category.name if prod.category is not None else "Chưa phân loại"),
                    sanitize_csv_cell(parent_name or ""),
                    sanitize_csv_cell(prod.unit or ""),
                    sanitize_csv_cell(prod.purchase_unit or ""),
                    format_conversion_factor(prod.unit_conversion_factor),
                    format_decimal_amount(prod.selling_price) or "",
                    sanitize_csv_cell(prod.currency),
                    str(prod.reorder_point) if prod.reorder_point is not None else "",
                    prod.status,
                ]
            )
    stamp = _utc_now().strftime("%Y%m%d")
    return buf.getvalue().encode("utf-8"), f"danh-muc-san-pham-{stamp}.csv"
