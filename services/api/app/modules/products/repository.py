from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
import json
import math
import secrets
from typing import Sequence

import sqlalchemy as sa
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import (
    LocationAccessDeniedError,
    ProductImportForbiddenError,
    ProductImportNotFoundError,
    ProductNotFoundError,
)
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.inventory.models import StockBalance
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgChannelLocationMapping, OrgLocation
from app.modules.products.inventory_parser import (
    ExistingInventoryCatalogTarget,
    ExistingSnapshotEntry,
)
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
from app.modules.products.parser import ExistingProductSnapshot, normalize_category_key
from app.modules.products.profitability import (
    CostVisibility,
    MarginBandFilter,
    compute_product_profitability,
    format_signed_decimal_amount,
    user_can_view_cost,
)
from app.modules.products.schemas import (
    AttentionReason,
    CategoryTreeItem,
    CategoryTreeResponse,
    EffectivePriceResponse,
    InventoryAdjustmentItem,
    InventoryHistoryResponse,
    InventoryImportBatchSummary,
    InventoryImportErrorListResponse,
    InventoryListItem,
    InventoryListResponse,
    PriceListCollectionResponse,
    PriceListItemEntry,
    PriceListSummary,
    ProductCatalogSummaryMetrics,
    ProductDetailResponse,
    ProductImportBatchSummary,
    ProductImportErrorItem,
    ProductImportErrorListResponse,
    ProductListResponse,
    ProductLocationStockItem,
    ProductPriceAuditItem,
    ProductSalesLinkSummary,
    ProductSortOption,
    ProductStatus,
    ProductSummaryItem,
    ProductVariantItem,
    StockLevelFilter,
    UnmatchedSalesProductItem,
    format_conversion_factor,
    format_decimal_amount,
)
from app.modules.sales.models import SalesOrder, SalesOrderItem


@dataclass(frozen=True)
class ProductPeriodSalesStats:
    """Aggregated sales revenue, COGS, and gross profit for a product within active branch scope."""

    units_sold: int
    revenue: Decimal
    cogs: Decimal | None
    gross_profit: Decimal | None


@dataclass(frozen=True)
class ProductLocationContext:
    """Resolved branch filter and ORG-45 scope context for catalog queries."""

    scope: UserLocationScope | None
    is_scoped_restricted: bool
    location_filter_active: bool
    location_db_ids: tuple[int, ...] | None
    inventory_location_names: tuple[str, ...] | None
    sales_channels: tuple[str, ...] | None


def compute_attention_reasons(
    product: Product,
    on_hand_quantity: int,
    *,
    can_view_cost: bool = True,
) -> list[AttentionReason]:
    """Compute transparent, deterministic review flags for catalog managers."""
    reasons: list[AttentionReason] = []
    if on_hand_quantity <= 0:
        reasons.append("OUT_OF_STOCK")
    elif product.reorder_point is not None and on_hand_quantity <= product.reorder_point:
        reasons.append("LOW_STOCK")
    if product.selling_price is None:
        reasons.append("MISSING_SELLING_PRICE")
    if can_view_cost:
        if product.cost_price is None:
            reasons.append("MISSING_COST_PRICE")
        prof = compute_product_profitability(product.selling_price, product.cost_price)
        if prof.margin_band == "LOSS":
            reasons.append("SELLING_BELOW_COST")
        elif prof.margin_band == "LOW_MARGIN":
            reasons.append("LOW_MARGIN_ALERT")
    return reasons


def _resolve_product_location_context(
    session: Session,
    *,
    source_namespace: str,
    current_user: AuthUserPublic | None,
    location_id: str | None = None,
) -> ProductLocationContext:
    scope = (
        resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=source_namespace,
        )
        if current_user is not None
        else None
    )
    is_scoped_restricted = bool(
        scope is not None and scope.enforced and not scope.has_all_access
    )
    if is_scoped_restricted and scope is not None and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()

    clean_location_id = location_id.strip() if location_id and location_id.strip() else None
    if clean_location_id is not None:
        if scope is not None:
            assert_location_id_permitted(scope, clean_location_id)
        loc_obj = session.execute(
            select(OrgLocation).where(
                OrgLocation.source_namespace == source_namespace,
                OrgLocation.public_id == clean_location_id,
            )
        ).scalar_one_or_none()
        if loc_obj is None:
            raise LocationAccessDeniedError("Không tìm thấy chi nhánh được chọn.")
        channels = tuple(
            sorted(
                set(
                    session.scalars(
                        select(OrgChannelLocationMapping.legacy_channel).where(
                            OrgChannelLocationMapping.source_namespace == source_namespace,
                            OrgChannelLocationMapping.mapping_status == "VERIFIED",
                            OrgChannelLocationMapping.location_id == loc_obj.id,
                        )
                    )
                )
            )
        )
        inv_names = tuple(
            dict.fromkeys(
                name
                for name in (loc_obj.location_name, loc_obj.legacy_inventory_location)
                if name and name.strip()
            )
        )
        return ProductLocationContext(
            scope=scope,
            is_scoped_restricted=is_scoped_restricted,
            location_filter_active=True,
            location_db_ids=(loc_obj.id,),
            inventory_location_names=inv_names,
            sales_channels=channels,
        )

    if is_scoped_restricted and scope is not None:
        return ProductLocationContext(
            scope=scope,
            is_scoped_restricted=True,
            location_filter_active=True,
            location_db_ids=scope.allowed_location_ids,
            inventory_location_names=scope.allowed_inventory_location_names,
            sales_channels=scope.allowed_sales_channels,
        )

    return ProductLocationContext(
        scope=scope,
        is_scoped_restricted=False,
        location_filter_active=False,
        location_db_ids=None,
        inventory_location_names=None,
        sales_channels=None,
    )


def _load_branch_stock_map(
    session: Session,
    *,
    source_namespace: str,
    product_ids: Sequence[int],
    loc_ctx: ProductLocationContext,
) -> dict[int, int] | None:
    if not loc_ctx.location_filter_active or not product_ids:
        return None
    sb_map: dict[int, int] = {}
    if loc_ctx.location_db_ids:
        for pid, qty_sum in session.execute(
            select(
                StockBalance.product_id,
                func.coalesce(func.sum(StockBalance.on_hand_quantity), 0),
            )
            .where(
                StockBalance.source_namespace == source_namespace,
                StockBalance.location_id.in_(loc_ctx.location_db_ids),
                StockBalance.product_id.in_(product_ids),
            )
            .group_by(StockBalance.product_id)
        ).all():
            sb_map[int(pid)] = int(qty_sum or 0)

    ils_map: dict[int, int] = {}
    if loc_ctx.inventory_location_names:
        for pid, qty_sum in session.execute(
            select(
                InventoryLocationStock.product_id,
                func.coalesce(func.sum(InventoryLocationStock.quantity_on_hand), 0),
            )
            .where(
                InventoryLocationStock.source_namespace == source_namespace,
                InventoryLocationStock.location.in_(loc_ctx.inventory_location_names),
                InventoryLocationStock.product_id.in_(product_ids),
            )
            .group_by(InventoryLocationStock.product_id)
        ).all():
            ils_map[int(pid)] = int(qty_sum or 0)

    return {
        int(pid): sb_map[int(pid)] if int(pid) in sb_map else ils_map.get(int(pid), 0)
        for pid in product_ids
    }


def _build_sales_location_condition(loc_ctx: ProductLocationContext):
    if not loc_ctx.location_filter_active:
        return None
    loc_ids = loc_ctx.location_db_ids or ()
    channels = loc_ctx.sales_channels or ()
    if loc_ids and channels:
        return or_(
            SalesOrder.location_id.in_(loc_ids),
            and_(SalesOrder.location_id.is_(None), SalesOrder.channel.in_(channels)),
        )
    if loc_ids:
        return SalesOrder.location_id.in_(loc_ids)
    if channels:
        return SalesOrder.channel.in_(channels)
    return sa.false()


def _load_period_sales_stats_by_product(
    session: Session,
    *,
    source_namespace: str,
    external_product_ids: Sequence[str],
    loc_ctx: ProductLocationContext,
) -> dict[str, ProductPeriodSalesStats]:
    unique_ids = list({pid for pid in external_product_ids if pid})
    if not unique_ids:
        return {}
    sales_conditions = [
        SalesOrder.source_namespace == source_namespace,
        SalesOrderItem.product_id.in_(unique_ids),
    ]
    loc_cond = _build_sales_location_condition(loc_ctx)
    if loc_cond is not None:
        sales_conditions.append(loc_cond)

    stmt = (
        select(
            SalesOrderItem.product_id,
            func.coalesce(func.sum(SalesOrderItem.quantity), 0),
            func.coalesce(func.sum(SalesOrderItem.line_revenue), 0),
            func.sum(SalesOrderItem.line_cogs),
            func.sum(SalesOrderItem.line_gross_profit),
            func.count(SalesOrderItem.line_cogs),
        )
        .select_from(SalesOrderItem)
        .join(SalesOrder, SalesOrder.id == SalesOrderItem.order_id)
        .where(*sales_conditions)
        .group_by(SalesOrderItem.product_id)
    )
    stats: dict[str, ProductPeriodSalesStats] = {}
    for ext_pid, qty, rev, cogs_sum, gp_sum, cogs_count in session.execute(stmt).all():
        has_cogs = int(cogs_count or 0) > 0
        stats[str(ext_pid)] = ProductPeriodSalesStats(
            units_sold=int(qty or 0),
            revenue=Decimal(rev or 0),
            cogs=Decimal(cogs_sum) if has_cogs and cogs_sum is not None else None,
            gross_profit=Decimal(gp_sum) if has_cogs and gp_sum is not None else None,
        )
    return stats


def _load_verified_ledger_wac_by_product(
    session: Session,
    *,
    source_namespace: str,
    product_ids: Sequence[int],
    loc_ctx: ProductLocationContext,
) -> dict[int, Decimal]:
    if not product_ids:
        return {}
    conditions = [
        StockBalance.source_namespace == source_namespace,
        StockBalance.product_id.in_(product_ids),
    ]
    if loc_ctx.location_filter_active and loc_ctx.location_db_ids:
        conditions.append(StockBalance.location_id.in_(loc_ctx.location_db_ids))
    stmt = (
        select(
            StockBalance.product_id,
            func.coalesce(func.sum(StockBalance.verified_cost_pool_amount), 0),
            func.coalesce(func.sum(StockBalance.verified_costed_quantity), 0),
            func.max(StockBalance.latest_verified_unit_cost),
        )
        .where(*conditions)
        .group_by(StockBalance.product_id)
    )
    result: dict[int, Decimal] = {}
    for pid, pool_sum, qty_sum, latest_unit in session.execute(stmt).all():
        qty_int = int(qty_sum or 0)
        if qty_int > 0:
            result[int(pid)] = (Decimal(pool_sum) / Decimal(qty_int)).quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP,
            )
        elif latest_unit is not None:
            result[int(pid)] = Decimal(latest_unit).quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP,
            )
    return result


def _resolve_stock_qty(product: Product) -> int:
    return product.inventory.on_hand_quantity if product.inventory is not None else 0


def _resolve_last_adjusted(product: Product) -> datetime | None:
    return product.inventory.last_adjusted_at if product.inventory is not None else None


def _parse_attributes_json(raw: str | None) -> dict[str, str]:
    if not raw:
        return {}
    try:
        loaded = json.loads(raw)
        if isinstance(loaded, dict):
            return {str(k): str(v) for k, v in loaded.items()}
    except Exception:
        pass
    return {}


def _build_category_meta_map(
    session: Session,
    *,
    source_namespace: str,
) -> tuple[list[ProductCategory], dict[int, tuple[str | None, int, str]], dict[int, int]]:
    categories = list(
        session.execute(
            select(ProductCategory)
            .where(ProductCategory.source_namespace == source_namespace)
            .order_by(ProductCategory.sort_order.asc(), ProductCategory.name.asc(), ProductCategory.id.asc())
        )
        .scalars()
        .all()
    )
    by_id: dict[int, ProductCategory] = {cat.id: cat for cat in categories}
    counts: dict[int, int] = {
        int(cid): int(cnt or 0)
        for cid, cnt in session.execute(
            select(Product.category_id, func.count(Product.id))
            .where(Product.source_namespace == source_namespace)
            .group_by(Product.category_id)
        ).all()
    }

    meta: dict[int, tuple[str | None, int, str]] = {}
    for cat in categories:
        chain: list[str] = [cat.name]
        visited: set[int] = {cat.id}
        curr_parent_id = cat.parent_id
        parent_name = by_id[curr_parent_id].name if curr_parent_id in by_id else None
        while curr_parent_id is not None and curr_parent_id not in visited and curr_parent_id in by_id:
            visited.add(curr_parent_id)
            parent_obj = by_id[curr_parent_id]
            chain.append(parent_obj.name)
            curr_parent_id = parent_obj.parent_id
        chain.reverse()
        depth = max(0, len(chain) - 1)
        meta[cat.id] = (parent_name, depth, " > ".join(chain))
    return categories, meta, counts


def list_category_tree(
    session: Session,
    *,
    source_namespace: str,
) -> CategoryTreeResponse:
    categories, meta, counts = _build_category_meta_map(
        session,
        source_namespace=source_namespace,
    )
    by_id = {cat.id: cat for cat in categories}
    items = [
        CategoryTreeItem(
            category_id=cat.public_id,
            name=cat.name,
            parent_category_id=by_id[cat.parent_id].public_id if cat.parent_id in by_id else None,
            parent_name=meta[cat.id][0],
            description=cat.description,
            sort_order=cat.sort_order,
            is_active=cat.is_active,
            product_count=counts.get(cat.id, 0),
            depth=meta[cat.id][1],
            path_label=meta[cat.id][2],
        )
        for cat in categories
    ]
    items.sort(key=lambda item: (item.path_label.casefold(), item.sort_order, item.name.casefold()))
    return CategoryTreeResponse(
        source_namespace=source_namespace,
        items=items,
        total=len(items),
    )


def _resolve_category_and_descendant_ids(
    session: Session,
    *,
    source_namespace: str,
    category_name: str,
) -> list[int]:
    norm_target = normalize_category_key(category_name)
    all_cats = list(
        session.execute(
            select(ProductCategory).where(
                ProductCategory.source_namespace == source_namespace
            )
        )
        .scalars()
        .all()
    )
    root_ids = [cat.id for cat in all_cats if cat.normalized_name == norm_target]
    if not root_ids:
        return []
    children_by_parent: dict[int | None, list[int]] = {}
    for cat in all_cats:
        children_by_parent.setdefault(cat.parent_id, []).append(cat.id)
    selected: list[int] = []
    seen: set[int] = set()
    stack = list(root_ids)
    while stack:
        cid = stack.pop()
        if cid in seen:
            continue
        seen.add(cid)
        selected.append(cid)
        stack.extend(children_by_parent.get(cid, []))
    return selected


def product_to_summary(
    product: Product,
    *,
    category_meta: dict[int, tuple[str | None, int, str]] | None = None,
    variants_count: int | None = None,
    can_view_cost: bool = True,
    period_stats: ProductPeriodSalesStats | None = None,
    verified_ledger_wac: Decimal | None = None,
    override_on_hand_quantity: int | None = None,
) -> ProductSummaryItem:
    qty = (
        override_on_hand_quantity
        if override_on_hand_quantity is not None
        else _resolve_stock_qty(product)
    )
    reasons = compute_attention_reasons(product, qty, can_view_cost=can_view_cost)
    parent_name: str | None = None
    path_label: str | None = None
    if category_meta is not None and product.category_id in category_meta:
        parent_name, _, path_label = category_meta[product.category_id]
    elif product.category is not None:
        parent_name = product.category.parent.name if product.category.parent is not None else None
        path_label = (
            f"{parent_name} > {product.category.name}"
            if parent_name
            else product.category.name
        )
    v_count = variants_count if variants_count is not None else len(getattr(product, "variants", []) or [])

    cost_visibility: CostVisibility = "VISIBLE" if can_view_cost else "RESTRICTED"
    if can_view_cost:
        prof = compute_product_profitability(product.selling_price, product.cost_price)
        cost_price_str = format_decimal_amount(product.cost_price)
        unit_profit_str = format_signed_decimal_amount(prof.unit_profit)
        gross_margin_pct = float(prof.gross_margin_pct) if prof.gross_margin_pct is not None else None
        markup_pct = float(prof.markup_pct) if prof.markup_pct is not None else None
        margin_band = prof.margin_band
        period_cogs_str = (
            format_signed_decimal_amount(period_stats.cogs)
            if period_stats is not None and period_stats.cogs is not None
            else None
        )
        period_gp_str = (
            format_signed_decimal_amount(period_stats.gross_profit)
            if period_stats is not None and period_stats.gross_profit is not None
            else None
        )
        wac_str = format_decimal_amount(verified_ledger_wac)
    else:
        cost_price_str = None
        unit_profit_str = None
        gross_margin_pct = None
        markup_pct = None
        margin_band = None
        period_cogs_str = None
        period_gp_str = None
        wac_str = None

    return ProductSummaryItem(
        product_id=product.public_id,
        external_product_id=product.external_product_id,
        product_name=product.product_name,
        category=product.category.name if product.category is not None else "Chưa phân loại",
        parent_category=parent_name,
        category_path=path_label or (product.category.name if product.category is not None else "Chưa phân loại"),
        unit=product.unit,
        purchase_unit=product.purchase_unit,
        unit_conversion_factor=format_conversion_factor(product.unit_conversion_factor),
        selling_price=format_decimal_amount(product.selling_price),
        cost_price=cost_price_str,
        unit_profit=unit_profit_str,
        gross_margin_pct=gross_margin_pct,
        markup_pct=markup_pct,
        margin_band=margin_band,
        period_units_sold=period_stats.units_sold if period_stats is not None else 0,
        period_revenue=(
            format_signed_decimal_amount(period_stats.revenue)
            if period_stats is not None
            else "0"
        ),
        period_cogs=period_cogs_str,
        period_gross_profit=period_gp_str,
        verified_ledger_wac=wac_str,
        cost_visibility=cost_visibility,
        currency=product.currency,
        reorder_point=product.reorder_point,
        status=product.status,  # type: ignore[arg-type]
        on_hand_quantity=qty,
        last_adjusted_at=_resolve_last_adjusted(product),
        needs_attention=len(reasons) > 0,
        attention_reasons=reasons,
        variants_count=v_count,
        data_classification=product.data_classification,  # type: ignore[arg-type]
        provenance_confirmed_by=product.provenance_confirmed_by,
        source_namespace=product.source_namespace,
        created_at=product.created_at,
        updated_at=product.updated_at,
    )


def variant_to_item(
    variant: ProductVariant,
    *,
    product_public_id: str,
    can_view_cost: bool = True,
) -> ProductVariantItem:
    return ProductVariantItem(
        variant_id=variant.public_id,
        product_id=product_public_id,
        variant_sku=variant.variant_sku,
        variant_name=variant.variant_name,
        attributes=_parse_attributes_json(variant.attributes_json),
        selling_unit=variant.selling_unit,
        purchase_unit=variant.purchase_unit,
        unit_conversion_factor=format_conversion_factor(variant.unit_conversion_factor),
        selling_price=format_decimal_amount(variant.selling_price),
        cost_price=format_decimal_amount(variant.cost_price) if can_view_cost else None,
        currency=variant.currency,
        status=variant.status,  # type: ignore[arg-type]
        created_at=variant.created_at,
        updated_at=variant.updated_at,
    )


def price_audit_to_item(
    audit: ProductPriceAudit,
    *,
    product_public_id: str,
    variant_public_id: str | None = None,
    price_list_public_id: str | None = None,
    actor: AuthUser | None = None,
) -> ProductPriceAuditItem:
    return ProductPriceAuditItem(
        audit_id=audit.public_id,
        product_id=product_public_id,
        variant_id=variant_public_id,
        price_list_id=price_list_public_id,
        price_field=audit.price_field,  # type: ignore[arg-type]
        old_price=format_decimal_amount(audit.old_price),
        new_price=format_decimal_amount(audit.new_price),
        currency=audit.currency,
        effective_from=audit.effective_from,
        effective_to=audit.effective_to,
        reason=audit.reason,
        changed_by_username=actor.username if actor is not None else "system",
        changed_by_display_name=actor.display_name if actor is not None else "Hệ thống",
        created_at=audit.created_at,
    )


def adjustment_to_item(
    adj: InventoryAdjustment,
    *,
    product: Product,
    actor: AuthUser | None,
) -> InventoryAdjustmentItem:
    return InventoryAdjustmentItem(
        adjustment_id=adj.public_id,
        product_id=product.public_id,
        external_product_id=product.external_product_id,
        product_name=product.product_name,
        adjustment_type=adj.adjustment_type,  # type: ignore[arg-type]
        quantity_delta=adj.quantity_delta,
        quantity_before=adj.quantity_before,
        quantity_after=adj.quantity_after,
        reason=adj.reason,
        adjusted_by_username=actor.username if actor is not None else "unknown",
        adjusted_by_display_name=actor.display_name if actor is not None else "Người dùng hệ thống",
        created_at=adj.created_at,
    )


def batch_to_summary(batch: ProductImportBatch) -> ProductImportBatchSummary:
    can_commit = (
        batch.import_status == "PREVIEW_VALID"
        and batch.error_rows == 0
        and batch.conflict_products_count == 0
        and batch.valid_rows > 0
    )
    return ProductImportBatchSummary(
        import_id=batch.public_id,
        original_filename=batch.original_filename,
        source_profile=batch.source_profile,
        source_namespace=batch.source_namespace,
        data_classification=batch.data_classification,  # type: ignore[arg-type]
        provenance_confirmed_by=batch.provenance_confirmed_by,
        currency=batch.currency,
        import_status=batch.import_status,  # type: ignore[arg-type]
        total_rows=batch.total_rows,
        valid_rows=batch.valid_rows,
        error_rows=batch.error_rows,
        warning_count=batch.warning_count,
        new_products_count=batch.new_products_count,
        repaired_products_count=batch.repaired_products_count,
        duplicate_products_count=batch.duplicate_products_count,
        conflict_products_count=batch.conflict_products_count,
        inserted_products_count=batch.inserted_products_count,
        skipped_duplicate_products_count=batch.skipped_duplicate_products_count,
        stock_initialized_count=batch.stock_initialized_count,
        can_commit=can_commit,
        created_at=batch.created_at,
        committed_at=batch.committed_at,
    )


def get_or_create_category(
    session: Session,
    *,
    source_namespace: str,
    category_name: str,
    parent_category_name: str | None = None,
) -> ProductCategory:
    """Resolve existing category in namespace case-insensitively or create one cleanly."""
    clean_name = " ".join(category_name.strip().split()) or "Chưa phân loại"
    norm = normalize_category_key(clean_name)

    parent_cat: ProductCategory | None = None
    if parent_category_name and parent_category_name.strip():
        clean_parent = " ".join(parent_category_name.strip().split())
        if clean_parent and normalize_category_key(clean_parent) != norm:
            parent_cat = get_or_create_category(
                session,
                source_namespace=source_namespace,
                category_name=clean_parent,
            )

    stmt = select(ProductCategory).where(
        ProductCategory.source_namespace == source_namespace,
        ProductCategory.normalized_name == norm,
    )
    existing = session.execute(stmt).scalar_one_or_none()
    if existing is not None:
        if parent_cat is not None and existing.parent_id is None and parent_cat.id != existing.id:
            # Verify attaching parent_cat cannot create a cycle
            cursor: ProductCategory | None = parent_cat
            seen_ids: set[int] = {existing.id}
            cycle = False
            while cursor is not None:
                if cursor.id in seen_ids:
                    cycle = True
                    break
                seen_ids.add(cursor.id)
                cursor = (
                    session.get(ProductCategory, cursor.parent_id)
                    if cursor.parent_id is not None
                    else None
                )
            if not cycle:
                existing.parent_id = parent_cat.id
                session.flush()
        return existing
    category = ProductCategory(
        public_id=f"cat_{secrets.token_hex(8)}",
        source_namespace=source_namespace,
        name=clean_name[:120],
        normalized_name=norm[:120],
        parent_id=parent_cat.id if parent_cat is not None else None,
        is_active=True,
    )
    session.add(category)
    session.flush()
    return category


def load_existing_products_map(
    session: Session,
    *,
    source_namespace: str,
    external_product_ids: Sequence[str],
) -> dict[str, ExistingProductSnapshot]:
    """Load minimal product projections for duplicate/conflict evaluation."""
    unique_ids = list({pid for pid in external_product_ids if pid})
    if not unique_ids:
        return {}
    stmt = (
        select(Product)
        .options(joinedload(Product.category), joinedload(Product.inventory))
        .where(
            Product.source_namespace == source_namespace,
            Product.external_product_id.in_(unique_ids),
        )
    )
    rows = session.execute(stmt).scalars().all()
    result: dict[str, ExistingProductSnapshot] = {}
    for prod in rows:
        result[prod.external_product_id] = ExistingProductSnapshot(
            external_product_id=prod.external_product_id,
            product_name=prod.product_name,
            category_normalized=prod.category.normalized_name if prod.category else normalize_category_key("Chưa phân loại"),
            unit=prod.unit,
            selling_price=prod.selling_price,
            cost_price=prod.cost_price,
            currency=prod.currency,
            reorder_point=prod.reorder_point,
            status=prod.status,  # type: ignore[arg-type]
            on_hand_quantity=_resolve_stock_qty(prod),
            data_classification=prod.data_classification,
            purchase_unit=prod.purchase_unit,
            unit_conversion_factor=prod.unit_conversion_factor,
        )
    return result


def resolve_product_by_identifier(
    session: Session,
    *,
    source_namespace: str,
    product_ref: str,
) -> Product:
    """Look up product by public_id (prd_...) or external_product_id within namespace."""
    cleaned = (product_ref or "").strip()
    if not cleaned:
        raise ProductNotFoundError()
    stmt = (
        select(Product)
        .options(
            joinedload(Product.category).joinedload(ProductCategory.parent),
            joinedload(Product.inventory),
            joinedload(Product.variants),
        )
        .where(
            Product.source_namespace == source_namespace,
            or_(
                Product.public_id == cleaned,
                Product.external_product_id == cleaned,
            ),
        )
    )
    matches = session.execute(stmt).scalars().unique().all()
    if not matches:
        raise ProductNotFoundError()
    for match in matches:
        if match.public_id == cleaned:
            return match
    return matches[0]


def _load_namespace_summary(
    session: Session,
    *,
    source_namespace: str,
    can_view_cost: bool = True,
    loc_ctx: ProductLocationContext | None = None,
) -> tuple[ProductCatalogSummaryMetrics, list[str]]:
    qty_expr = func.coalesce(InventoryItem.on_hand_quantity, 0)
    rows = session.execute(
        select(
            Product.id,
            Product.status,
            Product.selling_price,
            Product.cost_price,
            Product.reorder_point,
            qty_expr,
        )
        .select_from(Product)
        .outerjoin(InventoryItem, InventoryItem.product_id == Product.id)
        .where(Product.source_namespace == source_namespace)
    ).all()

    branch_stock_map: dict[int, int] | None = None
    if loc_ctx is not None and loc_ctx.location_filter_active and rows:
        branch_stock_map = _load_branch_stock_map(
            session,
            source_namespace=source_namespace,
            product_ids=[int(r[0]) for r in rows],
            loc_ctx=loc_ctx,
        )

    total_products = len(rows)
    active_count = 0
    inactive_count = 0
    out_of_stock_count = 0
    low_stock_count = 0
    missing_price_count = 0
    missing_cost_count = 0
    attention_count = 0
    total_on_hand_units = 0

    retail_val = Decimal("0")
    cost_val = Decimal("0")
    potential_gp = Decimal("0")
    has_any_cost = False
    has_any_full_pricing = False
    products_with_full_pricing_count = 0
    margin_sum = Decimal("0")
    margin_count = 0
    loss_count = 0
    low_margin_count = 0
    healthy_margin_count = 0
    high_margin_count = 0

    for pid, status_val, selling_price, cost_price, reorder_point, raw_qty in rows:
        qty = (
            branch_stock_map.get(int(pid), 0)
            if branch_stock_map is not None
            else int(raw_qty or 0)
        )
        total_on_hand_units += qty
        if status_val == "ACTIVE":
            active_count += 1
        elif status_val == "INACTIVE":
            inactive_count += 1

        is_out = qty <= 0
        is_low = qty > 0 and reorder_point is not None and qty <= reorder_point
        if is_out:
            out_of_stock_count += 1
        elif is_low:
            low_stock_count += 1

        is_missing_sell = selling_price is None
        if is_missing_sell:
            missing_price_count += 1

        if qty > 0 and selling_price is not None:
            retail_val += Decimal(qty) * Decimal(selling_price)

        needs_attn = is_out or is_low or is_missing_sell

        if can_view_cost:
            if cost_price is None:
                missing_cost_count += 1
                needs_attn = True
            else:
                has_any_cost = True
                if qty > 0:
                    cost_val += Decimal(qty) * Decimal(cost_price)

            prof = compute_product_profitability(selling_price, cost_price)
            if selling_price is not None and cost_price is not None:
                has_any_full_pricing = True
                products_with_full_pricing_count += 1
                if qty > 0 and prof.unit_profit is not None:
                    potential_gp += Decimal(qty) * prof.unit_profit
            if prof.gross_margin_pct is not None:
                margin_sum += prof.gross_margin_pct
                margin_count += 1
            if prof.margin_band == "LOSS":
                loss_count += 1
                needs_attn = True
            elif prof.margin_band == "LOW_MARGIN":
                low_margin_count += 1
                needs_attn = True
            elif prof.margin_band == "HEALTHY_MARGIN":
                healthy_margin_count += 1
            elif prof.margin_band == "HIGH_MARGIN":
                high_margin_count += 1

        if needs_attn:
            attention_count += 1

    avg_margin_pct: float | None = None
    if can_view_cost and margin_count > 0:
        avg_margin_pct = float(
            (margin_sum / Decimal(margin_count)).quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP,
            )
        )

    cost_visibility: CostVisibility = "VISIBLE" if can_view_cost else "RESTRICTED"
    summary = ProductCatalogSummaryMetrics(
        total_products=total_products,
        active_count=active_count,
        inactive_count=inactive_count,
        out_of_stock_count=out_of_stock_count,
        low_stock_count=low_stock_count,
        missing_price_count=missing_price_count,
        missing_cost_count=missing_cost_count if can_view_cost else 0,
        attention_count=attention_count,
        total_on_hand_units=total_on_hand_units,
        total_inventory_retail_value=format_decimal_amount(retail_val) or "0",
        total_inventory_cost_value=(
            (format_decimal_amount(cost_val) or "0")
            if can_view_cost and (has_any_cost or total_products == 0)
            else None
        ),
        potential_inventory_gross_profit=(
            format_signed_decimal_amount(potential_gp)
            if can_view_cost and has_any_full_pricing
            else None
        ),
        products_with_full_pricing_count=products_with_full_pricing_count if can_view_cost else 0,
        average_gross_margin_pct=avg_margin_pct,
        loss_making_products_count=loss_count if can_view_cost else 0,
        low_margin_products_count=low_margin_count if can_view_cost else 0,
        healthy_margin_products_count=healthy_margin_count if can_view_cost else 0,
        high_margin_products_count=high_margin_count if can_view_cost else 0,
        cost_visibility=cost_visibility,
    )

    cat_stmt = (
        select(ProductCategory.name)
        .join(Product, Product.category_id == ProductCategory.id)
        .where(Product.source_namespace == source_namespace)
        .distinct()
        .order_by(ProductCategory.name.asc())
    )
    categories = [str(name) for name in session.execute(cat_stmt).scalars().all()]
    return summary, categories


def _load_unmatched_sales_products(
    session: Session,
    *,
    source_namespace: str,
    limit: int = 20,
) -> tuple[int, list[UnmatchedSalesProductItem]]:
    """Read-only inspection of Sales order items referencing external_product_ids missing from catalog."""
    catalog_exists = (
        select(Product.id)
        .where(
            Product.source_namespace == SalesOrder.source_namespace,
            Product.external_product_id == SalesOrderItem.product_id,
        )
        .exists()
    )
    agg_stmt = (
        select(
            SalesOrderItem.product_id,
            func.max(SalesOrderItem.product_name),
            func.max(SalesOrderItem.category),
            func.max(SalesOrderItem.unit_price),
            func.count(func.distinct(SalesOrder.id)),
            func.coalesce(func.sum(SalesOrderItem.quantity), 0),
        )
        .select_from(SalesOrderItem)
        .join(SalesOrder, SalesOrder.id == SalesOrderItem.order_id)
        .where(
            SalesOrder.source_namespace == source_namespace,
            ~catalog_exists,
        )
        .group_by(SalesOrderItem.product_id)
        .order_by(func.coalesce(func.sum(SalesOrderItem.quantity), 0).desc(), SalesOrderItem.product_id.asc())
    )
    rows = session.execute(agg_stmt).all()
    total_count = len(rows)
    items = [
        UnmatchedSalesProductItem(
            external_product_id=str(row[0]),
            latest_product_name=str(row[1]),
            latest_category=str(row[2]),
            latest_unit_price=format_decimal_amount(Decimal(row[3])) or "0",
            linked_orders_count=int(row[4] or 0),
            linked_quantity_sold=int(row[5] or 0),
        )
        for row in rows[:limit]
    ]
    return total_count, items


def _attention_clause():
    qty_expr = func.coalesce(InventoryItem.on_hand_quantity, 0)
    return or_(
        qty_expr <= 0,
        and_(
            Product.reorder_point.is_not(None),
            qty_expr <= Product.reorder_point,
        ),
        Product.selling_price.is_(None),
        Product.cost_price.is_(None),
    )


def _build_product_filter_conditions(
    session: Session,
    *,
    source_namespace: str,
    q: str | None = None,
    category: str | None = None,
    status_filter: ProductStatus | None = None,
    attention_only: bool = False,
):
    conditions = [Product.source_namespace == source_namespace]
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        conditions.append(
            or_(
                Product.external_product_id.ilike(pattern),
                Product.product_name.ilike(pattern),
                ProductCategory.name.ilike(pattern),
            )
        )
    if category and category.strip():
        matched_cat_ids = _resolve_category_and_descendant_ids(
            session,
            source_namespace=source_namespace,
            category_name=category,
        )
        if matched_cat_ids:
            conditions.append(Product.category_id.in_(matched_cat_ids))
        else:
            conditions.append(ProductCategory.normalized_name == normalize_category_key(category))
    if status_filter is not None:
        conditions.append(Product.status == status_filter)
    if attention_only:
        conditions.append(_attention_clause())
    return conditions


_COST_SENSITIVE_SORTS: frozenset[str] = frozenset(
    {"margin_desc", "margin_asc", "unit_profit_desc", "period_profit_desc"}
)


def list_products(
    session: Session,
    *,
    source_namespace: str,
    q: str | None = None,
    category: str | None = None,
    status_filter: ProductStatus | None = None,
    attention_only: bool = False,
    margin_band: MarginBandFilter = "ALL",
    location_id: str | None = None,
    sort: ProductSortOption = "name_asc",
    page: int = 1,
    page_size: int = 20,
    current_user: AuthUserPublic | None = None,
) -> ProductListResponse:
    can_view_cost = user_can_view_cost(current_user)
    loc_ctx = _resolve_product_location_context(
        session,
        source_namespace=source_namespace,
        current_user=current_user,
        location_id=location_id,
    )

    # Neutralize cost-derived filter/sort params for restricted callers (anti side-channel).
    effective_margin_band: MarginBandFilter = margin_band if can_view_cost else "ALL"
    effective_sort: ProductSortOption = sort
    if not can_view_cost and effective_sort in _COST_SENSITIVE_SORTS:
        effective_sort = "name_asc"

    conditions = _build_product_filter_conditions(
        session,
        source_namespace=source_namespace,
        q=q,
        category=category,
        status_filter=status_filter,
        attention_only=False,
    )

    use_sql_fast_path = (
        not loc_ctx.location_filter_active
        and effective_margin_band == "ALL"
        and not attention_only
        and effective_sort not in _COST_SENSITIVE_SORTS
    )

    branch_stock_map: dict[int, int] | None = None
    period_stats_map: dict[str, ProductPeriodSalesStats] = {}
    if use_sql_fast_path:
        base_join = (
            select(Product)
            .join(ProductCategory, ProductCategory.id == Product.category_id)
            .outerjoin(InventoryItem, InventoryItem.product_id == Product.id)
            .where(*conditions)
        )
        total = int(
            session.execute(
                select(func.count(Product.id))
                .select_from(Product)
                .join(ProductCategory, ProductCategory.id == Product.category_id)
                .outerjoin(InventoryItem, InventoryItem.product_id == Product.id)
                .where(*conditions)
            ).scalar_one()
        )
        qty_expr = func.coalesce(InventoryItem.on_hand_quantity, 0)
        if effective_sort == "name_desc":
            order_by = (Product.product_name.desc(), Product.id.desc())
        elif effective_sort == "updated_at_desc":
            order_by = (Product.updated_at.desc(), Product.id.desc())
        elif effective_sort == "selling_price_desc":
            order_by = (Product.selling_price.desc().nullslast(), Product.product_name.asc())
        elif effective_sort == "stock_asc":
            order_by = (qty_expr.asc(), Product.product_name.asc())
        elif effective_sort == "stock_desc":
            order_by = (qty_expr.desc(), Product.product_name.asc())
        else:
            order_by = (Product.product_name.asc(), Product.id.asc())

        offset = (page - 1) * page_size
        stmt = (
            base_join.options(joinedload(Product.category), joinedload(Product.inventory))
            .order_by(*order_by)
            .offset(offset)
            .limit(page_size)
        )
        rows = list(session.execute(stmt).scalars().unique().all())
        if rows:
            period_stats_map = _load_period_sales_stats_by_product(
                session,
                source_namespace=source_namespace,
                external_product_ids=[row.external_product_id for row in rows],
                loc_ctx=loc_ctx,
            )
    else:
        all_candidates = list(
            session.execute(
                select(Product)
                .join(ProductCategory, ProductCategory.id == Product.category_id)
                .outerjoin(InventoryItem, InventoryItem.product_id == Product.id)
                .options(joinedload(Product.category), joinedload(Product.inventory))
                .where(*conditions)
                .order_by(Product.product_name.asc(), Product.id.asc())
            )
            .scalars()
            .unique()
            .all()
        )
        if loc_ctx.location_filter_active and all_candidates:
            branch_stock_map = _load_branch_stock_map(
                session,
                source_namespace=source_namespace,
                product_ids=[p.id for p in all_candidates],
                loc_ctx=loc_ctx,
            )

        filtered: list[Product] = []
        for prod in all_candidates:
            qty = (
                branch_stock_map.get(prod.id, 0)
                if branch_stock_map is not None
                else _resolve_stock_qty(prod)
            )
            if effective_margin_band != "ALL":
                prof = compute_product_profitability(prod.selling_price, prod.cost_price)
                if prof.margin_band != effective_margin_band:
                    continue
            if attention_only:
                reasons = compute_attention_reasons(prod, qty, can_view_cost=can_view_cost)
                if not reasons:
                    continue
            filtered.append(prod)

        if effective_sort == "period_profit_desc" and filtered:
            period_stats_map = _load_period_sales_stats_by_product(
                session,
                source_namespace=source_namespace,
                external_product_ids=[p.external_product_id for p in filtered],
                loc_ctx=loc_ctx,
            )

        def _qty_of(prod: Product) -> int:
            return (
                branch_stock_map.get(prod.id, 0)
                if branch_stock_map is not None
                else _resolve_stock_qty(prod)
            )

        if effective_sort == "name_desc":
            filtered.sort(key=lambda p: (p.product_name.casefold(), p.id), reverse=True)
        elif effective_sort == "updated_at_desc":
            filtered.sort(key=lambda p: (p.updated_at, p.id), reverse=True)
        elif effective_sort == "selling_price_desc":
            filtered.sort(
                key=lambda p: (
                    0 if p.selling_price is not None else 1,
                    -(p.selling_price or Decimal("0")),
                    p.product_name.casefold(),
                    p.id,
                )
            )
        elif effective_sort == "stock_asc":
            filtered.sort(key=lambda p: (_qty_of(p), p.product_name.casefold(), p.id))
        elif effective_sort == "stock_desc":
            filtered.sort(key=lambda p: (-_qty_of(p), p.product_name.casefold(), p.id))
        elif effective_sort == "margin_desc":
            filtered.sort(
                key=lambda p: (
                    0 if compute_product_profitability(p.selling_price, p.cost_price).gross_margin_pct is not None else 1,
                    -(compute_product_profitability(p.selling_price, p.cost_price).gross_margin_pct or Decimal("0")),
                    p.product_name.casefold(),
                    p.id,
                )
            )
        elif effective_sort == "margin_asc":
            filtered.sort(
                key=lambda p: (
                    0 if compute_product_profitability(p.selling_price, p.cost_price).gross_margin_pct is not None else 1,
                    compute_product_profitability(p.selling_price, p.cost_price).gross_margin_pct or Decimal("0"),
                    p.product_name.casefold(),
                    p.id,
                )
            )
        elif effective_sort == "unit_profit_desc":
            filtered.sort(
                key=lambda p: (
                    0 if compute_product_profitability(p.selling_price, p.cost_price).unit_profit is not None else 1,
                    -(compute_product_profitability(p.selling_price, p.cost_price).unit_profit or Decimal("0")),
                    p.product_name.casefold(),
                    p.id,
                )
            )
        elif effective_sort == "period_profit_desc":
            def _period_gp_key(p: Product):
                st = period_stats_map.get(p.external_product_id)
                gp = st.gross_profit if st is not None else None
                return (
                    0 if gp is not None else 1,
                    -(gp or Decimal("0")),
                    p.product_name.casefold(),
                    p.id,
                )
            filtered.sort(key=_period_gp_key)
        else:
            filtered.sort(key=lambda p: (p.product_name.casefold(), p.id))

        total = len(filtered)
        offset = (page - 1) * page_size
        rows = filtered[offset : offset + page_size]
        if rows and not period_stats_map:
            period_stats_map = _load_period_sales_stats_by_product(
                session,
                source_namespace=source_namespace,
                external_product_ids=[row.external_product_id for row in rows],
                loc_ctx=loc_ctx,
            )

    _, category_meta, _ = _build_category_meta_map(
        session,
        source_namespace=source_namespace,
    )
    variant_counts: dict[int, int] = {}
    wac_by_product: dict[int, Decimal] = {}
    if rows:
        product_ids = [row.id for row in rows]
        for pid, vcnt in session.execute(
            select(ProductVariant.product_id, func.count(ProductVariant.id))
            .where(ProductVariant.product_id.in_(product_ids))
            .group_by(ProductVariant.product_id)
        ).all():
            variant_counts[int(pid)] = int(vcnt or 0)
        if can_view_cost:
            wac_by_product = _load_verified_ledger_wac_by_product(
                session,
                source_namespace=source_namespace,
                product_ids=product_ids,
                loc_ctx=loc_ctx,
            )

    summary, categories = _load_namespace_summary(
        session,
        source_namespace=source_namespace,
        can_view_cost=can_view_cost,
        loc_ctx=loc_ctx,
    )
    unmatched_count, unmatched_items = _load_unmatched_sales_products(
        session,
        source_namespace=source_namespace,
    )
    total_pages = math.ceil(total / page_size) if total > 0 else 0

    return ProductListResponse(
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        summary=summary,
        categories=categories,
        unmatched_sales_count=unmatched_count,
        unmatched_sales_products=unmatched_items,
        items=[
            product_to_summary(
                row,
                category_meta=category_meta,
                variants_count=variant_counts.get(row.id, 0),
                can_view_cost=can_view_cost,
                period_stats=period_stats_map.get(row.external_product_id),
                verified_ledger_wac=wac_by_product.get(row.id),
                override_on_hand_quantity=(
                    branch_stock_map.get(row.id, 0)
                    if branch_stock_map is not None
                    else None
                ),
            )
            for row in rows
        ],
    )


def load_products_for_csv_export(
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
) -> tuple[list[Product], dict[int, tuple[str | None, int, str]]]:
    can_view_cost = user_can_view_cost(current_user)
    loc_ctx = _resolve_product_location_context(
        session,
        source_namespace=source_namespace,
        current_user=current_user,
        location_id=location_id,
    )
    effective_margin_band: MarginBandFilter = margin_band if can_view_cost else "ALL"

    conditions = _build_product_filter_conditions(
        session,
        source_namespace=source_namespace,
        q=q,
        category=category,
        status_filter=status_filter,
        attention_only=False,
    )
    stmt = (
        select(Product)
        .join(ProductCategory, ProductCategory.id == Product.category_id)
        .outerjoin(InventoryItem, InventoryItem.product_id == Product.id)
        .options(joinedload(Product.category), joinedload(Product.inventory))
        .where(*conditions)
        .order_by(Product.external_product_id.asc(), Product.id.asc())
    )
    rows = list(session.execute(stmt).scalars().unique().all())
    branch_stock_map = (
        _load_branch_stock_map(
            session,
            source_namespace=source_namespace,
            product_ids=[p.id for p in rows],
            loc_ctx=loc_ctx,
        )
        if loc_ctx.location_filter_active and rows
        else None
    )
    if effective_margin_band != "ALL" or attention_only:
        filtered: list[Product] = []
        for prod in rows:
            qty = (
                branch_stock_map.get(prod.id, 0)
                if branch_stock_map is not None
                else _resolve_stock_qty(prod)
            )
            if effective_margin_band != "ALL":
                prof = compute_product_profitability(prod.selling_price, prod.cost_price)
                if prof.margin_band != effective_margin_band:
                    continue
            if attention_only:
                reasons = compute_attention_reasons(prod, qty, can_view_cost=can_view_cost)
                if not reasons:
                    continue
            filtered.append(prod)
        rows = filtered
    _, category_meta, _ = _build_category_meta_map(
        session,
        source_namespace=source_namespace,
    )
    return rows, category_meta


def _to_price_list_item_entry(
    item: ProductPriceListItem,
    *,
    price_list: ProductPriceList,
    product: Product,
    variant: ProductVariant | None,
    location: OrgLocation | None,
) -> PriceListItemEntry:
    return PriceListItemEntry(
        price_item_id=item.public_id,
        price_list_id=price_list.public_id,
        price_list_code=price_list.price_list_code,
        price_list_name=price_list.price_list_name,
        scope_type=price_list.scope_type,  # type: ignore[arg-type]
        channel=price_list.channel,
        location_id=location.public_id if location is not None else None,
        location_name=location.location_name if location is not None else None,
        product_id=product.public_id,
        external_product_id=product.external_product_id,
        product_name=product.product_name,
        variant_id=variant.public_id if variant is not None else None,
        variant_sku=variant.variant_sku if variant is not None else None,
        unit_price=format_decimal_amount(item.unit_price) or "0",
        currency=price_list.currency,
        effective_from=item.effective_from,
        effective_to=item.effective_to,
        note=item.note,
        updated_at=item.updated_at,
    )


def get_product_detail(
    session: Session,
    *,
    source_namespace: str,
    product_ref: str,
    location_id: str | None = None,
    current_user: AuthUserPublic | None = None,
) -> ProductDetailResponse:
    product = resolve_product_by_identifier(
        session,
        source_namespace=source_namespace,
        product_ref=product_ref,
    )
    can_view_cost = user_can_view_cost(current_user)
    loc_ctx = _resolve_product_location_context(
        session,
        source_namespace=source_namespace,
        current_user=current_user,
        location_id=location_id,
    )
    scope = loc_ctx.scope
    is_scoped_restricted = loc_ctx.is_scoped_restricted

    all_loc_rows = (
        session.execute(
            select(InventoryLocationStock)
            .where(
                InventoryLocationStock.source_namespace == source_namespace,
                InventoryLocationStock.product_id == product.id,
            )
            .order_by(InventoryLocationStock.location.asc())
        )
        .scalars()
        .all()
    )
    if loc_ctx.location_filter_active:
        allowed_inv_names = set(loc_ctx.inventory_location_names or ())
        loc_rows = [loc for loc in all_loc_rows if loc.location in allowed_inv_names]
        if is_scoped_restricted and all_loc_rows and not loc_rows:
            raise LocationAccessDeniedError(
                "Sản phẩm không thuộc đơn vị/kho được cấp quyền cho tài khoản này."
            )
    else:
        loc_rows = all_loc_rows

    allowed_channels = (
        scope.allowed_sales_channels
        if scope is not None and scope.enforced and not scope.has_all_access
        else None
    )
    loc_sales_cond = _build_sales_location_condition(loc_ctx)
    sales_conditions = [
        SalesOrder.source_namespace == source_namespace,
        SalesOrderItem.product_id == product.external_product_id,
    ]
    if loc_sales_cond is not None:
        sales_conditions.append(loc_sales_cond)

    sales_agg_stmt = (
        select(
            func.count(func.distinct(SalesOrder.id)),
            func.coalesce(func.sum(SalesOrderItem.quantity), 0),
            func.coalesce(func.sum(SalesOrderItem.line_revenue), 0),
            func.max(SalesOrder.order_date),
            func.sum(SalesOrderItem.line_cogs),
            func.sum(SalesOrderItem.line_gross_profit),
            func.count(SalesOrderItem.line_cogs),
        )
        .select_from(SalesOrderItem)
        .join(SalesOrder, SalesOrder.id == SalesOrderItem.order_id)
        .where(*sales_conditions)
    )
    sales_row = session.execute(sales_agg_stmt).one()

    names_stmt = (
        select(SalesOrderItem.product_name)
        .join(SalesOrder, SalesOrder.id == SalesOrderItem.order_id)
        .where(*sales_conditions)
        .distinct()
        .order_by(SalesOrderItem.product_name.asc())
        .limit(10)
    )
    historical_names = [str(name) for name in session.execute(names_stmt).scalars().all()]
    mismatch = any(name != product.product_name for name in historical_names)

    sales_link = ProductSalesLinkSummary(
        linked_orders_count=int(sales_row[0] or 0),
        linked_quantity_sold=int(sales_row[1] or 0),
        linked_revenue=format_decimal_amount(Decimal(sales_row[2] or 0)) or "0",
        last_sold_date=sales_row[3] if isinstance(sales_row[3], date) else None,
        historical_names=historical_names,
        historical_name_mismatch=mismatch,
    )
    has_cogs = int(sales_row[6] or 0) > 0
    period_stats = ProductPeriodSalesStats(
        units_sold=int(sales_row[1] or 0),
        revenue=Decimal(sales_row[2] or 0),
        cogs=Decimal(sales_row[4]) if has_cogs and sales_row[4] is not None else None,
        gross_profit=Decimal(sales_row[5]) if has_cogs and sales_row[5] is not None else None,
    )

    adj_stmt = (
        select(InventoryAdjustment, AuthUser)
        .outerjoin(AuthUser, AuthUser.id == InventoryAdjustment.adjusted_by_user_id)
        .where(InventoryAdjustment.product_id == product.id)
        .order_by(InventoryAdjustment.created_at.desc(), InventoryAdjustment.id.desc())
        .limit(20)
    )
    adj_rows = session.execute(adj_stmt).all()
    recent_adjustments = [
        adjustment_to_item(adj, product=product, actor=actor)
        for adj, actor in adj_rows
    ]

    variant_rows = (
        session.execute(
            select(ProductVariant)
            .where(
                ProductVariant.source_namespace == source_namespace,
                ProductVariant.product_id == product.id,
            )
            .order_by(ProductVariant.created_at.asc(), ProductVariant.id.asc())
        )
        .scalars()
        .all()
    )
    variants = [
        variant_to_item(
            variant,
            product_public_id=product.public_id,
            can_view_cost=can_view_cost,
        )
        for variant in variant_rows
    ]

    audit_conditions = [
        ProductPriceAudit.source_namespace == source_namespace,
        ProductPriceAudit.product_id == product.id,
    ]
    if not can_view_cost:
        audit_conditions.append(
            ProductPriceAudit.price_field.notin_(("BASE_COST_PRICE", "VARIANT_COST_PRICE"))
        )
    audit_stmt = (
        select(ProductPriceAudit, AuthUser, ProductVariant, ProductPriceList)
        .outerjoin(AuthUser, AuthUser.id == ProductPriceAudit.changed_by_user_id)
        .outerjoin(ProductVariant, ProductVariant.id == ProductPriceAudit.variant_id)
        .outerjoin(ProductPriceList, ProductPriceList.id == ProductPriceAudit.price_list_id)
        .where(*audit_conditions)
        .order_by(ProductPriceAudit.created_at.desc(), ProductPriceAudit.id.desc())
        .limit(30)
    )
    price_history = [
        price_audit_to_item(
            audit,
            product_public_id=product.public_id,
            variant_public_id=variant.public_id if variant is not None else None,
            price_list_public_id=pl.public_id if pl is not None else None,
            actor=actor,
        )
        for audit, actor, variant, pl in session.execute(audit_stmt).all()
    ]

    pl_item_stmt = (
        select(ProductPriceListItem, ProductPriceList, ProductVariant, OrgLocation)
        .join(ProductPriceList, ProductPriceList.id == ProductPriceListItem.price_list_id)
        .outerjoin(ProductVariant, ProductVariant.id == ProductPriceListItem.variant_id)
        .outerjoin(OrgLocation, OrgLocation.id == ProductPriceList.location_id)
        .where(
            ProductPriceListItem.source_namespace == source_namespace,
            ProductPriceListItem.product_id == product.id,
            ProductPriceList.is_active.is_(True),
        )
        .order_by(ProductPriceListItem.effective_from.desc(), ProductPriceListItem.id.desc())
    )
    active_price_list_items: list[PriceListItemEntry] = []
    allowed_loc_ids = set(scope.allowed_location_ids) if scope is not None else set()
    allowed_ch_set = set(allowed_channels) if allowed_channels is not None else None
    for item, pl, variant, loc in session.execute(pl_item_stmt).all():
        if is_scoped_restricted:
            if pl.scope_type == "LOCATION" and (pl.location_id is None or pl.location_id not in allowed_loc_ids):
                continue
            if pl.scope_type == "CHANNEL" and allowed_ch_set is not None and pl.channel not in allowed_ch_set:
                continue
        active_price_list_items.append(
            _to_price_list_item_entry(
                item,
                price_list=pl,
                product=product,
                variant=variant,
                location=loc,
            )
        )

    location_stocks = [
        ProductLocationStockItem(
            location=loc.location,
            snapshot_date=loc.snapshot_date,
            quantity_on_hand=loc.quantity_on_hand,
            reorder_level=loc.reorder_level,
            unit=loc.unit,
            currency=loc.currency,
            updated_at=loc.updated_at,
        )
        for loc in loc_rows
    ]

    _, category_meta, _ = _build_category_meta_map(
        session,
        source_namespace=source_namespace,
    )
    wac_val = (
        _load_verified_ledger_wac_by_product(
            session,
            source_namespace=source_namespace,
            product_ids=[product.id],
            loc_ctx=loc_ctx,
        ).get(product.id)
        if can_view_cost
        else None
    )
    override_qty: int | None = None
    if loc_ctx.location_filter_active:
        branch_map = _load_branch_stock_map(
            session,
            source_namespace=source_namespace,
            product_ids=[product.id],
            loc_ctx=loc_ctx,
        )
        override_qty = (
            branch_map.get(product.id, 0)
            if branch_map is not None
            else sum(int(loc.quantity_on_hand) for loc in loc_rows)
        )
    summary_item = product_to_summary(
        product,
        category_meta=category_meta,
        variants_count=len(variants),
        can_view_cost=can_view_cost,
        period_stats=period_stats,
        verified_ledger_wac=wac_val,
        override_on_hand_quantity=override_qty,
    )

    return ProductDetailResponse(
        product=summary_item,
        sales_link=sales_link,
        location_stocks=location_stocks,
        recent_adjustments=recent_adjustments,
        variants=variants,
        price_history=price_history,
        active_price_list_items=active_price_list_items,
    )


def list_price_lists(
    session: Session,
    *,
    source_namespace: str,
    current_user: AuthUserPublic | None = None,
) -> PriceListCollectionResponse:
    scope = (
        resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=source_namespace,
        )
        if current_user is not None
        else None
    )
    is_scoped_restricted = bool(
        scope is not None and scope.enforced and not scope.has_all_access
    )
    if is_scoped_restricted and scope is not None and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()

    pl_rows = session.execute(
        select(ProductPriceList, OrgLocation)
        .outerjoin(OrgLocation, OrgLocation.id == ProductPriceList.location_id)
        .where(ProductPriceList.source_namespace == source_namespace)
        .order_by(ProductPriceList.scope_type.asc(), ProductPriceList.price_list_name.asc(), ProductPriceList.id.asc())
    ).all()

    allowed_loc_ids = set(scope.allowed_location_ids) if scope is not None else set()
    allowed_ch_set = (
        set(scope.allowed_sales_channels)
        if scope is not None and scope.allowed_sales_channels is not None
        else None
    )

    visible_lists: list[tuple[ProductPriceList, OrgLocation | None]] = []
    for pl, loc in pl_rows:
        if is_scoped_restricted:
            if pl.scope_type == "LOCATION" and (pl.location_id is None or pl.location_id not in allowed_loc_ids):
                continue
            if pl.scope_type == "CHANNEL" and allowed_ch_set is not None and pl.channel not in allowed_ch_set:
                continue
        visible_lists.append((pl, loc))

    items_by_list: dict[int, list[PriceListItemEntry]] = {}
    if visible_lists:
        list_ids = [pl.id for pl, _ in visible_lists]
        loc_by_id = {pl.id: loc for pl, loc in visible_lists}
        pl_by_id = {pl.id: pl for pl, _ in visible_lists}
        item_rows = session.execute(
            select(ProductPriceListItem, Product, ProductVariant)
            .join(Product, Product.id == ProductPriceListItem.product_id)
            .outerjoin(ProductVariant, ProductVariant.id == ProductPriceListItem.variant_id)
            .where(ProductPriceListItem.price_list_id.in_(list_ids))
            .order_by(ProductPriceListItem.effective_from.desc(), ProductPriceListItem.id.desc())
        ).all()
        for item, prod, variant in item_rows:
            pl = pl_by_id[item.price_list_id]
            loc = loc_by_id.get(item.price_list_id)
            items_by_list.setdefault(pl.id, []).append(
                _to_price_list_item_entry(
                    item,
                    price_list=pl,
                    product=prod,
                    variant=variant,
                    location=loc,
                )
            )

    summaries = [
        PriceListSummary(
            price_list_id=pl.public_id,
            price_list_code=pl.price_list_code,
            price_list_name=pl.price_list_name,
            scope_type=pl.scope_type,  # type: ignore[arg-type]
            channel=pl.channel,
            location_id=loc.public_id if loc is not None else None,
            location_name=loc.location_name if loc is not None else None,
            currency=pl.currency,
            is_active=pl.is_active,
            description=pl.description,
            items_count=len(items_by_list.get(pl.id, [])),
            items=items_by_list.get(pl.id, []),
            updated_at=pl.updated_at,
        )
        for pl, loc in visible_lists
    ]
    return PriceListCollectionResponse(
        source_namespace=source_namespace,
        items=summaries,
        total=len(summaries),
    )


def resolve_effective_price(
    session: Session,
    *,
    source_namespace: str,
    product_ref: str,
    effective_on: date,
    channel: str | None = None,
    location_id: str | None = None,
    variant_id: str | None = None,
    current_user: AuthUserPublic | None = None,
) -> EffectivePriceResponse:
    product = resolve_product_by_identifier(
        session,
        source_namespace=source_namespace,
        product_ref=product_ref,
    )
    scope = (
        resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=source_namespace,
        )
        if current_user is not None
        else None
    )
    is_scoped_restricted = bool(
        scope is not None and scope.enforced and not scope.has_all_access
    )
    if is_scoped_restricted and scope is not None:
        if not scope.allowed_location_ids:
            raise LocationAccessDeniedError()
        if location_id and location_id.strip():
            assert_location_id_permitted(scope, location_id.strip())
        if channel and channel.strip():
            allowed_channels = scope.allowed_sales_channels or ()
            if channel.strip() not in allowed_channels:
                raise LocationAccessDeniedError(
                    "Bạn không có quyền tra cứu bảng giá của kênh bán hàng này."
                )

    variant_obj: ProductVariant | None = None
    if variant_id and variant_id.strip():
        variant_obj = session.execute(
            select(ProductVariant).where(
                ProductVariant.source_namespace == source_namespace,
                ProductVariant.product_id == product.id,
                ProductVariant.public_id == variant_id.strip(),
            )
        ).scalar_one_or_none()
        if variant_obj is None:
            raise ProductNotFoundError("Không tìm thấy biến thể sản phẩm.")

    loc_obj: OrgLocation | None = None
    if location_id and location_id.strip():
        loc_obj = session.execute(
            select(OrgLocation).where(
                OrgLocation.source_namespace == source_namespace,
                OrgLocation.public_id == location_id.strip(),
            )
        ).scalar_one_or_none()
        if loc_obj is None:
            raise LocationAccessDeniedError("Không tìm thấy đơn vị áp dụng bảng giá.")

    variant_filter = (
        or_(
            ProductPriceListItem.variant_id == variant_obj.id,
            ProductPriceListItem.variant_id.is_(None),
        )
        if variant_obj is not None
        else ProductPriceListItem.variant_id.is_(None)
    )
    candidate_rows = session.execute(
        select(ProductPriceListItem, ProductPriceList)
        .join(ProductPriceList, ProductPriceList.id == ProductPriceListItem.price_list_id)
        .where(
            ProductPriceListItem.source_namespace == source_namespace,
            ProductPriceListItem.product_id == product.id,
            ProductPriceList.is_active.is_(True),
            ProductPriceListItem.effective_from <= effective_on,
            or_(
                ProductPriceListItem.effective_to.is_(None),
                ProductPriceListItem.effective_to >= effective_on,
            ),
            variant_filter,
        )
    ).all()

    clean_channel = channel.strip() if channel and channel.strip() else None

    def _pick_best(scope_type: str) -> tuple[ProductPriceListItem, ProductPriceList] | None:
        matches: list[tuple[int, ProductPriceListItem, ProductPriceList]] = []
        for item, pl in candidate_rows:
            if pl.scope_type != scope_type:
                continue
            if scope_type == "LOCATION":
                if loc_obj is None or pl.location_id != loc_obj.id:
                    continue
            elif scope_type == "CHANNEL":
                if clean_channel is None or pl.channel != clean_channel:
                    continue
            variant_priority = 0 if (variant_obj is not None and item.variant_id == variant_obj.id) else 1
            matches.append((variant_priority, item, pl))
        if not matches:
            return None
        matches.sort(key=lambda row: (row[0], -row[1].effective_from.toordinal(), -row[1].id))
        return matches[0][1], matches[0][2]

    for scope_name, source_label in (
        ("LOCATION", "LOCATION_PRICE_LIST"),
        ("CHANNEL", "CHANNEL_PRICE_LIST"),
        ("GLOBAL", "GLOBAL_PRICE_LIST"),
    ):
        found = _pick_best(scope_name)
        if found is not None:
            item, pl = found
            return EffectivePriceResponse(
                product_id=product.public_id,
                external_product_id=product.external_product_id,
                variant_id=variant_obj.public_id if variant_obj is not None else None,
                effective_on=effective_on,
                channel=clean_channel,
                location_id=loc_obj.public_id if loc_obj is not None else None,
                resolved_price=format_decimal_amount(item.unit_price),
                currency=pl.currency,
                price_source=source_label,  # type: ignore[arg-type]
                applied_price_list_name=pl.price_list_name,
                effective_from=item.effective_from,
                effective_to=item.effective_to,
                historical_sales_preserved=True,
            )

    if variant_obj is not None and variant_obj.selling_price is not None:
        return EffectivePriceResponse(
            product_id=product.public_id,
            external_product_id=product.external_product_id,
            variant_id=variant_obj.public_id,
            effective_on=effective_on,
            channel=clean_channel,
            location_id=loc_obj.public_id if loc_obj is not None else None,
            resolved_price=format_decimal_amount(variant_obj.selling_price),
            currency=variant_obj.currency,
            price_source="VARIANT_BASE",
            applied_price_list_name=None,
            historical_sales_preserved=True,
        )

    if product.selling_price is not None:
        return EffectivePriceResponse(
            product_id=product.public_id,
            external_product_id=product.external_product_id,
            variant_id=variant_obj.public_id if variant_obj is not None else None,
            effective_on=effective_on,
            channel=clean_channel,
            location_id=loc_obj.public_id if loc_obj is not None else None,
            resolved_price=format_decimal_amount(product.selling_price),
            currency=product.currency,
            price_source="PRODUCT_BASE",
            applied_price_list_name=None,
            historical_sales_preserved=True,
        )

    return EffectivePriceResponse(
        product_id=product.public_id,
        external_product_id=product.external_product_id,
        variant_id=variant_obj.public_id if variant_obj is not None else None,
        effective_on=effective_on,
        channel=clean_channel,
        location_id=loc_obj.public_id if loc_obj is not None else None,
        resolved_price=None,
        currency=product.currency,
        price_source="UNSET",
        applied_price_list_name=None,
        historical_sales_preserved=True,
    )


def list_inventory(
    session: Session,
    *,
    source_namespace: str,
    q: str | None = None,
    category: str | None = None,
    stock_level: StockLevelFilter = "ALL",
    status_filter: ProductStatus | None = None,
    page: int = 1,
    page_size: int = 20,
    current_user: AuthUserPublic | None = None,
) -> InventoryListResponse:
    scope = (
        resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=source_namespace,
        )
        if current_user is not None
        else None
    )
    is_scoped_restricted = bool(
        scope is not None and scope.enforced and not scope.has_all_access
    )
    if is_scoped_restricted and scope is not None and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()

    if is_scoped_restricted and scope is not None and not scope.allowed_inventory_location_names:
        _, categories = _load_namespace_summary(session, source_namespace=source_namespace)
        return InventoryListResponse(
            total=0,
            page=page,
            page_size=page_size,
            total_pages=0,
            categories=categories,
            items=[],
        )

    loc_qty_sq = None
    if is_scoped_restricted and scope is not None:
        loc_qty_sq = (
            select(
                InventoryLocationStock.product_id.label("product_id"),
                func.coalesce(func.sum(InventoryLocationStock.quantity_on_hand), 0).label("loc_qty"),
            )
            .where(
                InventoryLocationStock.source_namespace == source_namespace,
                InventoryLocationStock.location.in_(scope.allowed_inventory_location_names),
            )
            .group_by(InventoryLocationStock.product_id)
            .subquery()
        )
        qty_expr = func.coalesce(loc_qty_sq.c.loc_qty, 0)
    else:
        qty_expr = func.coalesce(InventoryItem.on_hand_quantity, 0)

    conditions = [Product.source_namespace == source_namespace]
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        conditions.append(
            or_(
                Product.external_product_id.ilike(pattern),
                Product.product_name.ilike(pattern),
                ProductCategory.name.ilike(pattern),
            )
        )
    if category and category.strip():
        conditions.append(ProductCategory.normalized_name == normalize_category_key(category))
    if status_filter is not None:
        conditions.append(Product.status == status_filter)

    if stock_level == "OUT_OF_STOCK":
        conditions.append(qty_expr <= 0)
    elif stock_level == "LOW_STOCK":
        conditions.append(
            and_(
                qty_expr > 0,
                Product.reorder_point.is_not(None),
                qty_expr <= Product.reorder_point,
            )
        )
    elif stock_level == "IN_STOCK":
        conditions.append(qty_expr > 0)

    count_stmt = (
        select(func.count(Product.id))
        .select_from(Product)
        .join(ProductCategory, ProductCategory.id == Product.category_id)
        .outerjoin(InventoryItem, InventoryItem.product_id == Product.id)
    )
    if loc_qty_sq is not None:
        count_stmt = count_stmt.join(loc_qty_sq, loc_qty_sq.c.product_id == Product.id)
    total = int(session.execute(count_stmt.where(*conditions)).scalar_one())

    offset = (page - 1) * page_size
    stmt = (
        select(Product)
        .join(ProductCategory, ProductCategory.id == Product.category_id)
        .outerjoin(InventoryItem, InventoryItem.product_id == Product.id)
    )
    if loc_qty_sq is not None:
        stmt = stmt.join(loc_qty_sq, loc_qty_sq.c.product_id == Product.id)
    stmt = (
        stmt.options(joinedload(Product.category), joinedload(Product.inventory))
        .where(*conditions)
        .order_by(qty_expr.asc(), Product.product_name.asc(), Product.id.asc())
        .offset(offset)
        .limit(page_size)
    )
    rows = session.execute(stmt).scalars().unique().all()

    scoped_qty_map: dict[int, int] = {}
    if is_scoped_restricted and scope is not None and rows:
        row_ids = [row.id for row in rows]
        for pid, qsum in session.execute(
            select(
                InventoryLocationStock.product_id,
                func.coalesce(func.sum(InventoryLocationStock.quantity_on_hand), 0),
            )
            .where(
                InventoryLocationStock.source_namespace == source_namespace,
                InventoryLocationStock.product_id.in_(row_ids),
                InventoryLocationStock.location.in_(scope.allowed_inventory_location_names),
            )
            .group_by(InventoryLocationStock.product_id)
        ).all():
            scoped_qty_map[int(pid)] = int(qsum or 0)

    ext_ids = [row.external_product_id for row in rows]
    sales_map: dict[str, tuple[int, int]] = {}
    allowed_channels = (
        scope.allowed_sales_channels
        if scope is not None and scope.enforced and not scope.has_all_access
        else None
    )
    if ext_ids and (not is_scoped_restricted or allowed_channels):
        sales_conditions = [
            SalesOrder.source_namespace == source_namespace,
            SalesOrderItem.product_id.in_(ext_ids),
        ]
        if allowed_channels:
            sales_conditions.append(SalesOrder.channel.in_(allowed_channels))
        sales_stmt = (
            select(
                SalesOrderItem.product_id,
                func.count(func.distinct(SalesOrder.id)),
                func.coalesce(func.sum(SalesOrderItem.quantity), 0),
            )
            .select_from(SalesOrderItem)
            .join(SalesOrder, SalesOrder.id == SalesOrderItem.order_id)
            .where(*sales_conditions)
            .group_by(SalesOrderItem.product_id)
        )
        for pid, ord_cnt, qty_sold in session.execute(sales_stmt).all():
            sales_map[str(pid)] = (int(ord_cnt or 0), int(qty_sold or 0))

    can_view_cost = user_can_view_cost(current_user)
    _, categories = _load_namespace_summary(
        session,
        source_namespace=source_namespace,
        can_view_cost=can_view_cost,
    )
    total_pages = math.ceil(total / page_size) if total > 0 else 0

    items: list[InventoryListItem] = []
    for row in rows:
        qty = scoped_qty_map.get(row.id, 0) if is_scoped_restricted else _resolve_stock_qty(row)
        reasons = compute_attention_reasons(row, qty, can_view_cost=can_view_cost)
        ord_cnt, qty_sold = sales_map.get(row.external_product_id, (0, 0))
        items.append(
            InventoryListItem(
                product_id=row.public_id,
                external_product_id=row.external_product_id,
                product_name=row.product_name,
                category=row.category.name if row.category else "Chưa phân loại",
                status=row.status,  # type: ignore[arg-type]
                selling_price=format_decimal_amount(row.selling_price),
                cost_price=format_decimal_amount(row.cost_price) if can_view_cost else None,
                currency=row.currency,
                on_hand_quantity=qty,
                reorder_point=row.reorder_point,
                needs_attention=len(reasons) > 0,
                attention_reasons=reasons,
                last_adjusted_at=_resolve_last_adjusted(row),
                linked_orders_count=ord_cnt,
                linked_quantity_sold=qty_sold,
            )
        )

    return InventoryListResponse(
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        categories=categories,
        items=items,
    )


def list_inventory_history(
    session: Session,
    *,
    source_namespace: str,
    product_ref: str,
    page: int = 1,
    page_size: int = 20,
    current_user: AuthUserPublic | None = None,
) -> InventoryHistoryResponse:
    if current_user is not None:
        scope = resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=source_namespace,
        )
        if scope.enforced and not scope.has_all_access and not scope.allowed_location_ids:
            raise LocationAccessDeniedError(
                "Tài khoản chưa được phân công chi nhánh nên không thể xem lịch sử điều chỉnh tồn kho."
            )
    product = resolve_product_by_identifier(
        session,
        source_namespace=source_namespace,
        product_ref=product_ref,
    )
    total = int(
        session.execute(
            select(func.count(InventoryAdjustment.id)).where(
                InventoryAdjustment.product_id == product.id
            )
        ).scalar_one()
    )
    offset = (page - 1) * page_size
    stmt = (
        select(InventoryAdjustment, AuthUser)
        .outerjoin(AuthUser, AuthUser.id == InventoryAdjustment.adjusted_by_user_id)
        .where(InventoryAdjustment.product_id == product.id)
        .order_by(InventoryAdjustment.created_at.desc(), InventoryAdjustment.id.desc())
        .offset(offset)
        .limit(page_size)
    )
    rows = session.execute(stmt).all()
    total_pages = math.ceil(total / page_size) if total > 0 else 0

    return InventoryHistoryResponse(
        product_id=product.public_id,
        external_product_id=product.external_product_id,
        product_name=product.product_name,
        on_hand_quantity=_resolve_stock_qty(product),
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        items=[adjustment_to_item(adj, product=product, actor=actor) for adj, actor in rows],
    )


def list_product_import_errors(
    session: Session,
    *,
    source_namespace: str,
    import_id: str,
    page: int = 1,
    page_size: int = 25,
    current_user: AuthUserPublic | None = None,
) -> ProductImportErrorListResponse:
    batch = session.execute(
        select(ProductImportBatch).where(
            ProductImportBatch.public_id == import_id,
            ProductImportBatch.source_namespace == source_namespace,
        )
    ).scalar_one_or_none()
    if batch is None:
        raise ProductImportNotFoundError()
    if current_user is not None and current_user.role != "admin":
        scope = resolve_user_location_scope_from_session(
            session, current_user=current_user, source_namespace=source_namespace
        )
        if scope.enforced and not scope.has_all_access and batch.created_by_user_id != current_user.id:
            raise ProductImportForbiddenError()

    total = int(
        session.execute(
            select(func.count(ProductImportError.id)).where(
                ProductImportError.batch_id == batch.id
            )
        ).scalar_one()
    )
    offset = (page - 1) * page_size
    rows = (
        session.execute(
            select(ProductImportError)
            .where(ProductImportError.batch_id == batch.id)
            .order_by(ProductImportError.row_number.asc(), ProductImportError.id.asc())
            .offset(offset)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return ProductImportErrorListResponse(
        import_id=batch.public_id,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        items=[
            ProductImportErrorItem(
                row_number=err.row_number,
                field_name=err.field_name,
                error_code=err.error_code,
                message=err.message,
                product_id_ref=err.product_id_ref,
            )
            for err in rows
        ],
    )


def inventory_batch_to_summary(batch: InventoryImportBatch) -> InventoryImportBatchSummary:
    can_commit = (
        batch.import_status == "PREVIEW_VALID"
        and batch.error_rows == 0
        and batch.conflict_rows_count == 0
        and batch.valid_rows > 0
    )
    return InventoryImportBatchSummary(
        import_id=batch.public_id,
        original_filename=batch.original_filename,
        source_profile=batch.source_profile,
        source_namespace=batch.source_namespace,
        data_classification=batch.data_classification,  # type: ignore[arg-type]
        provenance_confirmed_by=batch.provenance_confirmed_by,
        currency=batch.currency,
        import_status=batch.import_status,  # type: ignore[arg-type]
        snapshot_date_min=batch.snapshot_date_min,
        snapshot_date_max=batch.snapshot_date_max,
        locations_count=batch.locations_count,
        total_rows=batch.total_rows,
        valid_rows=batch.valid_rows,
        error_rows=batch.error_rows,
        warning_count=batch.warning_count,
        new_snapshots_count=batch.new_snapshots_count,
        duplicate_rows_count=batch.duplicate_rows_count,
        conflict_rows_count=batch.conflict_rows_count,
        updated_products_count=batch.updated_products_count,
        adjustments_created_count=batch.adjustments_created_count,
        total_quantity_in_file=batch.total_quantity_in_file,
        can_commit=can_commit,
        created_at=batch.created_at,
        committed_at=batch.committed_at,
    )


def load_inventory_import_context(
    session: Session,
    *,
    source_namespace: str,
) -> tuple[
    dict[str, ExistingInventoryCatalogTarget],
    dict[tuple[date, str, str], ExistingSnapshotEntry],
    dict[tuple[str, str], ExistingSnapshotEntry],
]:
    """Load catalog targets and historical snapshot state for inventory CSV validation."""
    prod_rows = (
        session.execute(
            select(Product).where(Product.source_namespace == source_namespace)
        )
        .scalars()
        .all()
    )
    id_to_ext: dict[int, str] = {}
    catalog_products: dict[str, ExistingInventoryCatalogTarget] = {}
    for prod in prod_rows:
        id_to_ext[prod.id] = prod.external_product_id
        catalog_products[prod.external_product_id] = ExistingInventoryCatalogTarget(
            product_db_id=prod.id,
            external_product_id=prod.external_product_id,
            product_name=prod.product_name,
            unit=prod.unit,
        )

    snap_rows = (
        session.execute(
            select(InventorySnapshotRecord).where(
                InventorySnapshotRecord.source_namespace == source_namespace
            )
        )
        .scalars()
        .all()
    )
    exact_map: dict[tuple[date, str, str], ExistingSnapshotEntry] = {}
    for snap in snap_rows:
        ext_id = id_to_ext.get(snap.product_id)
        if ext_id is not None:
            exact_map[(snap.snapshot_date, ext_id, snap.location)] = ExistingSnapshotEntry(
                snapshot_date=snap.snapshot_date,
                quantity_on_hand=snap.quantity_on_hand,
                reorder_level=snap.reorder_level,
                unit=snap.unit,
                currency=snap.currency,
            )

    loc_rows = (
        session.execute(
            select(InventoryLocationStock).where(
                InventoryLocationStock.source_namespace == source_namespace
            )
        )
        .scalars()
        .all()
    )
    latest_map: dict[tuple[str, str], ExistingSnapshotEntry] = {}
    for loc in loc_rows:
        ext_id = id_to_ext.get(loc.product_id)
        if ext_id is not None:
            latest_map[(ext_id, loc.location)] = ExistingSnapshotEntry(
                snapshot_date=loc.snapshot_date,
                quantity_on_hand=loc.quantity_on_hand,
                reorder_level=loc.reorder_level,
                unit=loc.unit,
                currency=loc.currency,
            )

    return catalog_products, exact_map, latest_map


def list_inventory_import_errors(
    session: Session,
    *,
    source_namespace: str,
    import_id: str,
    page: int = 1,
    page_size: int = 25,
    current_user: AuthUserPublic | None = None,
) -> InventoryImportErrorListResponse:
    batch = session.execute(
        select(InventoryImportBatch).where(
            InventoryImportBatch.public_id == import_id,
            InventoryImportBatch.source_namespace == source_namespace,
        )
    ).scalar_one_or_none()
    if batch is None:
        raise ProductImportNotFoundError("Không tìm thấy phiên kiểm tra tệp tồn kho.")
    if current_user is not None and current_user.role != "admin":
        scope = resolve_user_location_scope_from_session(
            session, current_user=current_user, source_namespace=source_namespace
        )
        if scope.enforced and not scope.has_all_access and batch.created_by_user_id != current_user.id:
            raise ProductImportForbiddenError()

    total = int(
        session.execute(
            select(func.count(InventoryImportError.id)).where(
                InventoryImportError.batch_id == batch.id
            )
        ).scalar_one()
    )
    offset = (page - 1) * page_size
    rows = (
        session.execute(
            select(InventoryImportError)
            .where(InventoryImportError.batch_id == batch.id)
            .order_by(InventoryImportError.row_number.asc(), InventoryImportError.id.asc())
            .offset(offset)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return InventoryImportErrorListResponse(
        import_id=batch.public_id,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        items=[
            ProductImportErrorItem(
                row_number=err.row_number,
                field_name=err.field_name,
                error_code=err.error_code,
                message=err.message,
                product_id_ref=err.product_id_ref,
            )
            for err in rows
        ],
    )
