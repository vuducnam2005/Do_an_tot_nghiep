"""Public catalog, store availability, CMS site content & website-admin publishing services."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import re
import secrets
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError, LocationAccessDeniedError
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.media_utils import sanitize_cms_value
from app.modules.commerce.models import (
    CommerceBranchListing,
    CommerceOrder,
    CommerceOrderItem,
    CommerceProductMedia,
    CommerceProductProfile,
    CommerceReview,
    CommerceSiteContentVersion,
    CommerceStoreConfig,
)
from app.modules.commerce.reservation_service import compute_online_sellable_qty
from app.modules.commerce.schemas import (
    AdminBranchListingUpsert,
    AdminProductProfileUpsert,
    AdminSiteContentCreate,
    AdminStoreConfigUpsert,
    FulfillmentMode,
    PublicBranchAvailabilityItem,
    PublicCatalogListResponse,
    PublicContentResponse,
    PublicMediaItem,
    PublicProductCard,
    PublicProductDetail,
    PublicReviewItem,
    PublicStoreItem,
    PublicVariantItem,
)
from app.modules.organization.access import (
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.products.models import Product, ProductCategory, ProductVariant
from app.modules.sales.profiles import resolve_sales_source_profile

VIETNAM_TZ = timezone(timedelta(hours=7))


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _slugify(raw: str) -> str:
    s = raw.strip().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return (s or f"sp-{secrets.token_hex(4)}")[:140]


def _get_store_config_or_default(
    session: Session,
    *,
    source_namespace: str,
    location: OrgLocation,
) -> CommerceStoreConfig | None:
    return session.scalar(
        select(CommerceStoreConfig).where(
            CommerceStoreConfig.source_namespace == source_namespace,
            CommerceStoreConfig.location_id == location.id,
        )
    )


def _parse_districts(raw_json: str | None) -> list[str]:
    if not raw_json:
        return []
    try:
        data = json.loads(raw_json)
        return [str(x).strip() for x in data if str(x).strip()] if isinstance(data, list) else []
    except Exception:
        return []


def _to_public_store(loc: OrgLocation, cfg: CommerceStoreConfig | None) -> PublicStoreItem:
    cutoff = cfg.order_cutoff_hhmm if cfg else "19:30"
    now_vn = _now().astimezone(VIETNAM_TZ)
    is_past = now_vn.strftime("%H:%M") > cutoff
    return PublicStoreItem(
        location_id=loc.public_id,
        location_code=loc.location_code,
        location_name=loc.location_name,
        city_name=loc.region_name,
        district_name=None,
        address_line=loc.address,
        contact_phone=cfg.contact_phone if cfg else None,
        accepting_new_orders=bool(cfg.accepting_new_orders) if cfg else True,
        pickup_enabled=bool(cfg.pickup_enabled) if cfg else True,
        delivery_enabled=bool(cfg.delivery_enabled) if cfg else False,
        open_time_hhmm=cfg.open_time_hhmm if cfg else "08:00",
        close_time_hhmm=cfg.close_time_hhmm if cfg else "21:00",
        order_cutoff_hhmm=cutoff,
        prep_time_minutes=int(cfg.prep_time_minutes) if cfg else 30,
        pickup_hold_hours=int(cfg.pickup_hold_hours) if cfg else 48,
        base_shipping_fee_vnd=int(cfg.base_shipping_fee_vnd) if cfg else 25000,
        free_shipping_threshold_vnd=(
            int(cfg.free_shipping_threshold_vnd)
            if cfg and cfg.free_shipping_threshold_vnd is not None
            else None
        ),
        delivery_districts=_parse_districts(cfg.delivery_districts_json if cfg else None),
        local_notice_text=cfg.local_notice_text if cfg else None,
        is_past_cutoff_today=is_past,
    )


def list_public_stores(session: Session, *, settings: Settings) -> list[PublicStoreItem]:
    ns = resolve_sales_source_profile(settings).source_namespace
    locs = list(
        session.scalars(
            select(OrgLocation)
            .where(
                OrgLocation.source_namespace == ns,
                OrgLocation.status == "ACTIVE",
                OrgLocation.is_system_unknown.is_(False),
                OrgLocation.location_type.in_(("STORE", "WAREHOUSE")),
            )
            .order_by(OrgLocation.location_name.asc())
        )
    )
    cfgs = {
        int(c.location_id): c
        for c in session.scalars(
            select(CommerceStoreConfig).where(CommerceStoreConfig.source_namespace == ns)
        )
    }
    out: list[PublicStoreItem] = []
    for loc in locs:
        cfg = cfgs.get(int(loc.id))
        if cfg is not None and not cfg.is_online_enabled:
            continue
        out.append(_to_public_store(loc, cfg))
    return out


def _get_product_sold_counts(session: Session, *, source_namespace: str) -> dict[int, int]:
    rows = session.execute(
        select(
            CommerceOrderItem.product_id,
            func.coalesce(func.sum(CommerceOrderItem.quantity - CommerceOrderItem.returned_quantity), 0),
        )
        .join(CommerceOrder, CommerceOrder.id == CommerceOrderItem.order_id)
        .where(
            CommerceOrder.source_namespace == source_namespace,
            CommerceOrder.order_status == "COMPLETED",
            CommerceOrder.environment_mode == "LIVE_PRODUCTION",
        )
        .group_by(CommerceOrderItem.product_id)
    ).all()
    return {int(pid): max(0, int(cnt)) for pid, cnt in rows}


def _get_product_review_stats(session: Session, *, source_namespace: str) -> dict[int, tuple[float | None, int]]:
    rows = session.execute(
        select(
            CommerceReview.product_id,
            func.avg(CommerceReview.rating),
            func.count(CommerceReview.id),
        )
        .where(
            CommerceReview.source_namespace == source_namespace,
            CommerceReview.moderation_status == "PUBLISHED",
        )
        .group_by(CommerceReview.product_id)
    ).all()
    return {
        int(pid): (round(float(avg_val), 1) if avg_val is not None else None, int(cnt))
        for pid, avg_val, cnt in rows
    }


def list_public_catalog(
    session: Session,
    *,
    settings: Settings,
    q: str | None = None,
    category: str | None = None,
    location_id: str | None = None,
    featured_only: bool = False,
    in_stock_only: bool = False,
    sort_by: str = "newest",
    page: int = 1,
    page_size: int = 24,
) -> PublicCatalogListResponse:
    """Strictly returns ONLY ACTIVE products explicitly published online, zero internal cost/margin fields."""
    ns = resolve_sales_source_profile(settings).source_namespace
    stmt = (
        select(Product, CommerceProductProfile, ProductCategory)
        .join(
            CommerceProductProfile,
            (CommerceProductProfile.product_id == Product.id)
            & (CommerceProductProfile.source_namespace == ns),
        )
        .outerjoin(ProductCategory, ProductCategory.id == Product.category_id)
        .where(
            Product.source_namespace == ns,
            Product.status == "ACTIVE",
            CommerceProductProfile.is_published_online.is_(True),
            Product.selling_price.is_not(None),
        )
    )
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            Product.product_name.ilike(like)
            | Product.external_product_id.ilike(like)
            | CommerceProductProfile.short_description.ilike(like)
        )
    if category and category.strip():
        stmt = stmt.where(ProductCategory.name == category.strip())
    if featured_only:
        stmt = stmt.where(CommerceProductProfile.is_featured.is_(True))

    rows = list(session.execute(stmt).all())
    all_cats = sorted(
        {
            str(cat.name)
            for _p, _pr, cat in session.execute(
                select(Product, CommerceProductProfile, ProductCategory)
                .join(
                    CommerceProductProfile,
                    (CommerceProductProfile.product_id == Product.id)
                    & (CommerceProductProfile.source_namespace == ns),
                )
                .outerjoin(ProductCategory, ProductCategory.id == Product.category_id)
                .where(
                    Product.source_namespace == ns,
                    Product.status == "ACTIVE",
                    CommerceProductProfile.is_published_online.is_(True),
                )
            ).all()
            if cat is not None and cat.name
        }
    )

    stores = list(
        session.scalars(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.status == "ACTIVE",
                OrgLocation.is_system_unknown.is_(False),
            )
        )
    )
    target_stores = (
        [s for s in stores if s.public_id == location_id.strip()]
        if location_id and location_id.strip()
        else stores
    )

    media_map: dict[int, str] = {}
    for med in session.scalars(
        select(CommerceProductMedia)
        .where(CommerceProductMedia.source_namespace == ns)
        .order_by(CommerceProductMedia.is_primary.desc(), CommerceProductMedia.sort_order.asc(), CommerceProductMedia.id.asc())
    ):
        media_map.setdefault(int(med.product_id), f"/api/v1/storefront/media/{med.public_id}/thumbnail")

    listings_map: dict[tuple[int, int], CommerceBranchListing] = {
        (int(bl.location_id), int(bl.product_id)): bl
        for bl in session.scalars(
            select(CommerceBranchListing).where(CommerceBranchListing.source_namespace == ns)
        )
    }
    sold_counts = _get_product_sold_counts(session, source_namespace=ns)
    review_stats = _get_product_review_stats(session, source_namespace=ns)

    cards: list[PublicProductCard] = []
    for prod, prof, cat in rows:
        total_sellable = 0
        for st in target_stores:
            bl = listings_map.get((int(st.id), int(prod.id)))
            if bl is not None and not bl.is_listed:
                continue
            total_sellable += compute_online_sellable_qty(
                session,
                source_namespace=ns,
                location_id=int(st.id),
                product_id=int(prod.id),
                min_shelf_life_days=int(prof.min_shelf_life_days),
            )
        if in_stock_only and total_sellable <= 0:
            continue
        avg_r, cnt_r = review_stats.get(int(prod.id), (None, 0))
        cards.append(
            PublicProductCard(
                product_id=prod.public_id,
                sku=prod.external_product_id,
                slug=prof.slug,
                product_name=prod.product_name,
                category=cat.name if cat else None,
                unit=prod.unit,
                selling_price_vnd=int(prod.selling_price or Decimal("0")),
                short_description=prof.short_description,
                is_featured=bool(prof.is_featured),
                allow_preorder=bool(prof.allow_preorder),
                primary_image_url=media_map.get(int(prod.id)),
                avg_rating=avg_r,
                review_count=cnt_r,
                sold_count=sold_counts.get(int(prod.id), 0),
                in_stock_any_branch=total_sellable > 0,
                total_sellable_qty=total_sellable,
            )
        )

    if sort_by == "price_asc":
        cards.sort(key=lambda c: (c.selling_price_vnd, c.product_name))
    elif sort_by == "price_desc":
        cards.sort(key=lambda c: (-c.selling_price_vnd, c.product_name))
    elif sort_by == "popular":
        cards.sort(key=lambda c: (-c.sold_count, -(c.review_count), c.product_name))
    else:
        cards.sort(key=lambda c: (-int(c.is_featured), c.product_name))

    total = len(cards)
    total_pages = max(1, (total + page_size - 1) // page_size)
    offset = (page - 1) * page_size
    return PublicCatalogListResponse(
        items=cards[offset : offset + page_size],
        categories=all_cats,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_public_product_detail(
    session: Session,
    *,
    settings: Settings,
    slug_or_sku: str,
) -> PublicProductDetail:
    ns = resolve_sales_source_profile(settings).source_namespace
    key = slug_or_sku.strip()
    row = session.execute(
        select(Product, CommerceProductProfile, ProductCategory)
        .join(
            CommerceProductProfile,
            (CommerceProductProfile.product_id == Product.id)
            & (CommerceProductProfile.source_namespace == ns),
        )
        .outerjoin(ProductCategory, ProductCategory.id == Product.category_id)
        .where(
            Product.source_namespace == ns,
            Product.status == "ACTIVE",
            CommerceProductProfile.is_published_online.is_(True),
            (CommerceProductProfile.slug == key.lower()) | (Product.external_product_id == key),
        )
    ).first()
    if row is None:
        raise AppServiceError(404, "PRODUCT_NOT_FOUND", "Không tìm thấy sản phẩm đang mở bán.")
    prod, prof, cat = row

    media_rows = list(
        session.scalars(
            select(CommerceProductMedia)
            .where(CommerceProductMedia.product_id == prod.id)
            .order_by(CommerceProductMedia.is_primary.desc(), CommerceProductMedia.sort_order.asc(), CommerceProductMedia.id.asc())
        )
    )
    media_items = [
        PublicMediaItem(
            media_id=m.public_id,
            url=f"/api/v1/storefront/media/{m.public_id}/file",
            thumbnail_url=f"/api/v1/storefront/media/{m.public_id}/thumbnail",
            alt_text=m.alt_text or prod.product_name,
            is_primary=bool(m.is_primary),
            sort_order=int(m.sort_order),
        )
        for m in media_rows
    ]

    variants = [
        PublicVariantItem(
            variant_id=v.public_id,
            variant_sku=v.variant_sku,
            variant_name=v.variant_name,
            selling_unit=v.selling_unit,
            unit_conversion_factor=float(v.unit_conversion_factor),
            selling_price_vnd=int(
                v.selling_price
                if v.selling_price is not None
                else (prod.selling_price or Decimal("0")) * v.unit_conversion_factor
            ),
        )
        for v in session.scalars(
            select(ProductVariant).where(
                ProductVariant.product_id == prod.id,
                ProductVariant.status == "ACTIVE",
            )
        )
    ]

    stores = list(
        session.scalars(
            select(OrgLocation)
            .where(
                OrgLocation.source_namespace == ns,
                OrgLocation.status == "ACTIVE",
                OrgLocation.is_system_unknown.is_(False),
                OrgLocation.location_type.in_(("STORE", "WAREHOUSE")),
            )
            .order_by(OrgLocation.location_name.asc())
        )
    )
    cfgs = {
        int(c.location_id): c
        for c in session.scalars(
            select(CommerceStoreConfig).where(CommerceStoreConfig.source_namespace == ns)
        )
    }
    listings = {
        int(bl.location_id): bl
        for bl in session.scalars(
            select(CommerceBranchListing).where(
                CommerceBranchListing.source_namespace == ns,
                CommerceBranchListing.product_id == prod.id,
            )
        )
    }

    qty_by_loc: dict[int, int] = {
        int(st.id): compute_online_sellable_qty(
            session,
            source_namespace=ns,
            location_id=int(st.id),
            product_id=int(prod.id),
            min_shelf_life_days=int(prof.min_shelf_life_days),
        )
        for st in stores
    }
    total_sellable = sum(qty_by_loc.values())
    branch_avail: list[PublicBranchAvailabilityItem] = []
    for st in stores:
        cfg = cfgs.get(int(st.id))
        if cfg is not None and not cfg.is_online_enabled:
            continue
        bl = listings.get(int(st.id))
        is_listed = bool(bl.is_listed) if bl else True
        qty = qty_by_loc[int(st.id)]
        other_src = next(
            (o for o in stores if o.id != st.id and qty_by_loc.get(int(o.id), 0) > 0),
            None,
        )
        allow_pre = bool(prof.allow_preorder or (bl.allow_preorder_local if bl else False))
        opts: list[FulfillmentMode] = []
        if is_listed and (cfg is None or cfg.accepting_new_orders):
            if qty > 0:
                if cfg is None or cfg.pickup_enabled:
                    opts.append("PICKUP_IN_STOCK")
                if cfg is not None and cfg.delivery_enabled:
                    opts.append("DELIVERY")
            elif other_src is not None and (cfg is None or cfg.pickup_enabled):
                opts.append("TRANSFER_PICKUP")
            elif allow_pre and (cfg is None or cfg.pickup_enabled):
                opts.append("PREORDER_PICKUP")
        branch_avail.append(
            PublicBranchAvailabilityItem(
                location_id=st.public_id,
                location_name=st.location_name,
                accepting_new_orders=bool(cfg.accepting_new_orders) if cfg else True,
                is_listed=is_listed,
                sellable_quantity=qty,
                in_stock=qty > 0,
                can_transfer_from_other_branch=other_src is not None and qty <= 0,
                transfer_source_branch_name=other_src.location_name if other_src and qty <= 0 else None,
                allow_preorder=allow_pre,
                prep_time_minutes=int(
                    (bl.prep_time_minutes_override if bl and bl.prep_time_minutes_override else None)
                    or (cfg.prep_time_minutes if cfg else 30)
                ),
                max_qty_per_order=int(bl.max_qty_per_order) if bl else 20,
                fulfillment_options=opts,
            )
        )

    reviews = [
        PublicReviewItem(
            review_id=rv.public_id,
            author_display_name=rv.author_display_name,
            rating=int(rv.rating),
            comment_text=rv.comment_text,
            store_reply_text=rv.store_reply_text,
            store_replied_at=rv.store_replied_at,
            created_at=rv.created_at,
        )
        for rv in session.scalars(
            select(CommerceReview)
            .where(
                CommerceReview.product_id == prod.id,
                CommerceReview.moderation_status == "PUBLISHED",
            )
            .order_by(CommerceReview.created_at.desc())
            .limit(50)
        )
    ]
    sold_cnt = _get_product_sold_counts(session, source_namespace=ns).get(int(prod.id), 0)
    avg_r, cnt_r = _get_product_review_stats(session, source_namespace=ns).get(int(prod.id), (None, 0))
    specs: dict[str, str] = {}
    if prof.specifications_json:
        try:
            loaded = json.loads(prof.specifications_json)
            if isinstance(loaded, dict):
                specs = {str(k): str(v) for k, v in loaded.items()}
        except Exception:
            specs = {}

    return PublicProductDetail(
        product_id=prod.public_id,
        sku=prod.external_product_id,
        slug=prof.slug,
        product_name=prod.product_name,
        category=cat.name if cat else None,
        unit=prod.unit,
        selling_price_vnd=int(prod.selling_price or Decimal("0")),
        short_description=prof.short_description,
        is_featured=bool(prof.is_featured),
        allow_preorder=bool(prof.allow_preorder),
        primary_image_url=media_items[0].thumbnail_url if media_items else None,
        avg_rating=avg_r,
        review_count=cnt_r,
        sold_count=sold_cnt,
        in_stock_any_branch=total_sellable > 0,
        total_sellable_qty=total_sellable,
        description_text=prof.description_text,
        specifications=specs,
        policy_note=prof.policy_note,
        tax_rate_pct=float(prof.tax_rate_pct),
        media=media_items,
        variants=variants,
        branch_availability=branch_avail,
        reviews=reviews,
    )


def get_published_content(
    session: Session,
    *,
    settings: Settings,
    content_key: str,
) -> PublicContentResponse | None:
    ns = resolve_sales_source_profile(settings).source_namespace
    row = session.scalar(
        select(CommerceSiteContentVersion)
        .where(
            CommerceSiteContentVersion.source_namespace == ns,
            CommerceSiteContentVersion.content_key == content_key.strip().lower(),
            CommerceSiteContentVersion.status == "PUBLISHED",
        )
        .order_by(CommerceSiteContentVersion.version_number.desc())
        .limit(1)
    )
    if row is None:
        return None
    try:
        payload = json.loads(row.payload_json)
    except Exception:
        payload = {}
    return PublicContentResponse(
        content_key=row.content_key,
        content_type=row.content_type,  # type: ignore[arg-type]
        version_number=int(row.version_number),
        title=row.title,
        payload=payload if isinstance(payload, dict) else {},
        published_at=row.published_at,
    )


# --- Website Admin Mutations ---
def upsert_admin_product_profile(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    product_ref: str,
    payload: AdminProductProfileUpsert,
) -> dict[str, Any]:
    if not (current_user.is_admin or "website_admin:manage_chain" in current_user.permissions):
        raise LocationAccessDeniedError("Chỉ quản trị toàn chuỗi mới được xuất bản hoặc chỉnh thông tin sản phẩm chung.")
    ns = resolve_sales_source_profile(settings).source_namespace
    prod = session.scalar(
        select(Product).where(
            Product.source_namespace == ns,
            (Product.public_id == product_ref) | (Product.external_product_id == product_ref),
        )
    )
    if prod is None:
        raise AppServiceError(404, "PRODUCT_NOT_FOUND", "Không tìm thấy sản phẩm.")
    slug_dup = session.scalar(
        select(CommerceProductProfile).where(
            CommerceProductProfile.source_namespace == ns,
            CommerceProductProfile.slug == payload.slug,
            CommerceProductProfile.product_id != prod.id,
        )
    )
    if slug_dup is not None:
        raise AppServiceError(409, "SLUG_EXISTS", f"Đường dẫn '{payload.slug}' đã được dùng cho sản phẩm khác.")
    now = _now()
    prof = session.scalar(
        select(CommerceProductProfile).where(
            CommerceProductProfile.source_namespace == ns,
            CommerceProductProfile.product_id == prod.id,
        )
    )
    if prof is None:
        prof = CommerceProductProfile(
            source_namespace=ns,
            product_id=prod.id,
            slug=payload.slug or _slugify(prod.product_name),
            is_published_online=payload.is_published_online,
            is_featured=payload.is_featured,
            allow_preorder=payload.allow_preorder,
            short_description=payload.short_description,
            description_text=payload.description_text,
            specifications_json=json.dumps(payload.specifications, ensure_ascii=False),
            policy_note=payload.policy_note,
            tax_rate_pct=payload.tax_rate_pct,
            weight_grams=payload.weight_grams,
            min_shelf_life_days=payload.min_shelf_life_days,
            published_at=now if payload.is_published_online else None,
            updated_by_user_id=current_user.id,
            created_at=now,
            updated_at=now,
        )
        session.add(prof)
    else:
        prof.slug = payload.slug
        prof.is_published_online = payload.is_published_online
        prof.is_featured = payload.is_featured
        prof.allow_preorder = payload.allow_preorder
        prof.short_description = payload.short_description
        prof.description_text = payload.description_text
        prof.specifications_json = json.dumps(payload.specifications, ensure_ascii=False)
        prof.policy_note = payload.policy_note
        prof.tax_rate_pct = payload.tax_rate_pct
        prof.weight_grams = payload.weight_grams
        prof.min_shelf_life_days = payload.min_shelf_life_days
        if payload.is_published_online and prof.published_at is None:
            prof.published_at = now
        prof.updated_by_user_id = current_user.id
        prof.updated_at = now
    session.commit()
    return {
        "product_id": prod.public_id,
        "sku": prod.external_product_id,
        "slug": prof.slug,
        "is_published_online": bool(prof.is_published_online),
        "is_featured": bool(prof.is_featured),
        "allow_preorder": bool(prof.allow_preorder),
    }


def upsert_admin_store_config(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_public_id: str,
    payload: AdminStoreConfigUpsert,
) -> PublicStoreItem:
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    assert_location_id_permitted(scope, location_public_id)
    loc = session.scalar(
        select(OrgLocation).where(
            OrgLocation.source_namespace == ns,
            OrgLocation.public_id == location_public_id,
        )
    )
    if loc is None:
        raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy chi nhánh.")
    now = _now()
    cfg = _get_store_config_or_default(session, source_namespace=ns, location=loc)
    clean_districts = [d.strip() for d in payload.delivery_districts if d.strip()][:80]
    if cfg is None:
        cfg = CommerceStoreConfig(
            source_namespace=ns,
            location_id=loc.id,
            created_at=now,
            updated_at=now,
        )
        session.add(cfg)
    cfg.is_online_enabled = payload.is_online_enabled
    cfg.accepting_new_orders = payload.accepting_new_orders
    cfg.pickup_enabled = payload.pickup_enabled
    cfg.delivery_enabled = payload.delivery_enabled
    cfg.contact_phone = payload.contact_phone
    cfg.open_time_hhmm = payload.open_time_hhmm
    cfg.close_time_hhmm = payload.close_time_hhmm
    cfg.order_cutoff_hhmm = payload.order_cutoff_hhmm
    cfg.prep_time_minutes = payload.prep_time_minutes
    cfg.pickup_hold_hours = payload.pickup_hold_hours
    cfg.max_daily_online_orders = payload.max_daily_online_orders
    cfg.base_shipping_fee_vnd = Decimal(payload.base_shipping_fee_vnd)
    cfg.free_shipping_threshold_vnd = (
        Decimal(payload.free_shipping_threshold_vnd)
        if payload.free_shipping_threshold_vnd is not None
        else None
    )
    cfg.delivery_districts_json = json.dumps(clean_districts, ensure_ascii=False)
    cfg.local_notice_text = payload.local_notice_text
    cfg.updated_by_user_id = current_user.id
    cfg.updated_at = now
    session.commit()
    return _to_public_store(loc, cfg)


def upsert_admin_branch_listing(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_public_id: str,
    product_ref: str,
    payload: AdminBranchListingUpsert,
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    assert_location_id_permitted(scope, location_public_id)
    loc = session.scalar(
        select(OrgLocation).where(OrgLocation.source_namespace == ns, OrgLocation.public_id == location_public_id)
    )
    prod = session.scalar(
        select(Product).where(
            Product.source_namespace == ns,
            (Product.public_id == product_ref) | (Product.external_product_id == product_ref),
        )
    )
    if loc is None or prod is None:
        raise AppServiceError(404, "LISTING_TARGET_NOT_FOUND", "Không tìm thấy chi nhánh hoặc sản phẩm.")
    now = _now()
    bl = session.scalar(
        select(CommerceBranchListing).where(
            CommerceBranchListing.source_namespace == ns,
            CommerceBranchListing.location_id == loc.id,
            CommerceBranchListing.product_id == prod.id,
        )
    )
    if bl is None:
        bl = CommerceBranchListing(
            source_namespace=ns,
            location_id=loc.id,
            product_id=prod.id,
            created_at=now,
            updated_at=now,
        )
        session.add(bl)
    bl.is_listed = payload.is_listed
    bl.allow_preorder_local = payload.allow_preorder_local
    bl.prep_time_minutes_override = payload.prep_time_minutes_override
    bl.max_qty_per_order = payload.max_qty_per_order
    bl.updated_by_user_id = current_user.id
    bl.updated_at = now
    session.commit()
    return {
        "location_id": loc.public_id,
        "product_id": prod.public_id,
        "sku": prod.external_product_id,
        "is_listed": bool(bl.is_listed),
        "allow_preorder_local": bool(bl.allow_preorder_local),
        "max_qty_per_order": int(bl.max_qty_per_order),
    }


def create_cms_draft(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: AdminSiteContentCreate,
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    loc_db_id: int | None = None
    effective_content_key = payload.content_key
    if payload.content_type == "BRANCH_LOCAL_NOTICE":
        if not payload.location_id:
            raise AppServiceError(422, "LOCATION_REQUIRED", "Thông báo địa phương cần chọn chi nhánh.")
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
        assert_location_id_permitted(scope, payload.location_id)
        loc = session.scalar(select(OrgLocation).where(OrgLocation.source_namespace == ns, OrgLocation.public_id == payload.location_id))
        if loc is None:
            raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy chi nhánh.")
        loc_db_id = int(loc.id)
        required_prefix = f"branch-notice-{loc.public_id.lower()}"
        if not effective_content_key.startswith(required_prefix):
            effective_content_key = required_prefix
    elif not (current_user.is_admin or "website_admin:manage_chain" in current_user.permissions):
        raise LocationAccessDeniedError("Chỉ quản trị toàn chuỗi mới được chỉnh sửa nội dung chung của website.")

    clean_payload = sanitize_cms_value(payload.payload)
    max_ver = int(
        session.scalar(
            select(func.coalesce(func.max(CommerceSiteContentVersion.version_number), 0)).where(
                CommerceSiteContentVersion.source_namespace == ns,
                CommerceSiteContentVersion.content_key == effective_content_key,
            )
        )
        or 0
    )
    row = CommerceSiteContentVersion(
        public_id=f"cms_{secrets.token_hex(10)}",
        source_namespace=ns,
        content_key=effective_content_key,
        content_type=payload.content_type,
        location_id=loc_db_id,
        version_number=max_ver + 1,
        status="DRAFT",
        title=payload.title.strip(),
        payload_json=json.dumps(clean_payload, ensure_ascii=False),
        created_by_user_id=current_user.id,
        created_at=_now(),
    )
    session.add(row)
    session.commit()
    return {
        "content_id": row.public_id,
        "content_key": row.content_key,
        "content_type": row.content_type,
        "version_number": row.version_number,
        "status": row.status,
        "title": row.title,
    }


def publish_cms_version(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    content_public_id: str,
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    row = session.scalar(
        select(CommerceSiteContentVersion).where(
            CommerceSiteContentVersion.source_namespace == ns,
            CommerceSiteContentVersion.public_id == content_public_id,
        )
    )
    if row is None:
        raise AppServiceError(404, "CMS_VERSION_NOT_FOUND", "Không tìm thấy phiên bản nội dung.")
    if row.content_type != "BRANCH_LOCAL_NOTICE" and not (
        current_user.is_admin or "website_admin:manage_chain" in current_user.permissions
    ):
        raise LocationAccessDeniedError("Chỉ quản trị toàn chuỗi mới được xuất bản nội dung chung.")
    if row.location_id is not None:
        loc = session.get(OrgLocation, row.location_id)
        if loc is not None:
            scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
            assert_location_id_permitted(scope, loc.public_id)

    now = _now()
    archive_stmt = select(CommerceSiteContentVersion).where(
        CommerceSiteContentVersion.source_namespace == ns,
        CommerceSiteContentVersion.content_key == row.content_key,
        CommerceSiteContentVersion.content_type == row.content_type,
        CommerceSiteContentVersion.status == "PUBLISHED",
        CommerceSiteContentVersion.id != row.id,
    )
    if row.location_id is None:
        archive_stmt = archive_stmt.where(CommerceSiteContentVersion.location_id.is_(None))
    else:
        archive_stmt = archive_stmt.where(CommerceSiteContentVersion.location_id == row.location_id)
    for prev in session.scalars(archive_stmt):
        prev.status = "ARCHIVED"
    row.status = "PUBLISHED"
    row.published_by_user_id = current_user.id
    row.published_at = now
    session.commit()
    return {
        "content_id": row.public_id,
        "content_key": row.content_key,
        "version_number": row.version_number,
        "status": row.status,
        "published_at": row.published_at.isoformat() if row.published_at else None,
    }
