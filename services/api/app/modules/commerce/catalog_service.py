"""Public catalog, store availability, CMS site content & website-admin publishing services."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
import json
import re
import secrets
from typing import Any

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError, LocationAccessDeniedError
from app.modules.audit.writer import record_central_audit_event
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.customer_auth import CustomerPrincipal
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
from app.modules.commerce.reservation_service import (
    compute_online_sellable_qty,
    compute_online_sellable_qty_map,
)
from app.modules.commerce.search_utils import (
    PUBLIC_CATALOG_CACHE,
    SUGGEST_SEARCH_CACHE,
    build_product_search_text,
    escape_like,
    invalidate_catalog_cache,
    normalize_vi,
)
from app.modules.commerce.pack_photos import PhotoStatus, borrowed_photo_ids, photo_status
from app.modules.commerce.pricing_engine import (
    LoadedCampaign,
    OnlinePrice,
    campaign_ends_at_vn,
    load_active_sale_campaigns,
    resolve_online_price,
)
from app.modules.commerce.schemas import (
    AdminBranchListingUpsert,
    AdminProductProfileUpsert,
    AdminSiteContentCreate,
    AdminStoreConfigUpsert,
    FulfillmentMode,
    PublicBranchAvailabilityItem,
    PublicBrandSummary,
    PublicCatalogListResponse,
    PublicCategorySummary,
    PublicContentResponse,
    PublicFrequentProductCard,
    PublicHomepageFeedResponse,
    PublicHomepageShelf,
    PublicMediaItem,
    PublicProductCard,
    PublicProductDetail,
    PublicPromotionSummary,
    PublicReviewItem,
    PublicSaleCatalogResponse,
    PublicSearchSuggestResponse,
    PublicSearchSuggestionItem,
    PublicStoreItem,
    PublicVariantItem,
)
from app.modules.commerce.state_machine import is_fulfillment_mode_open
from app.modules.marketing.models import (
    MarketingCampaign,
    MarketingCampaignLocation,
    MarketingCampaignTarget,
)
from app.modules.organization.access import (
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.products.models import Product, ProductCategory, ProductVariant
from app.modules.products.pricing import load_price_book, pack_factor, quantity_label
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


def _to_public_store(
    loc: OrgLocation,
    cfg: CommerceStoreConfig | None,
    *,
    policy_summary_vi: str | None = None,
    free_radius_m: int = 3000,
    fee_per_km_vnd: int = 5000,
) -> PublicStoreItem:
    cutoff = cfg.order_cutoff_hhmm if cfg else "19:30"
    now_vn = _now().astimezone(VIETNAM_TZ)
    is_past = now_vn.strftime("%H:%M") > cutoff
    return PublicStoreItem(
        location_id=loc.public_id,
        location_code=loc.location_code,
        location_name=loc.location_name,
        city_name=loc.city_name or loc.region_name,
        district_name=loc.district_name,
        ward_name=loc.ward_name,
        address_line=loc.address,
        normalized_address=loc.normalized_address,
        latitude=float(loc.latitude) if loc.latitude is not None else None,
        longitude=float(loc.longitude) if loc.longitude is not None else None,
        geo_verification_status=loc.geo_verification_status or "UNVERIFIED",
        contact_phone=cfg.contact_phone if cfg else None,
        accepting_new_orders=bool(cfg.accepting_new_orders) if cfg else True,
        pickup_enabled=bool(cfg.pickup_enabled) if cfg else True,
        delivery_enabled=bool(cfg.delivery_enabled) if cfg else False,
        open_time_hhmm=cfg.open_time_hhmm if cfg else "08:00",
        close_time_hhmm=cfg.close_time_hhmm if cfg else "21:00",
        order_cutoff_hhmm=cutoff,
        prep_time_minutes=int(cfg.prep_time_minutes) if cfg else 30,
        pickup_hold_hours=int(cfg.pickup_hold_hours) if cfg else 48,
        service_radius_km=float(cfg.service_radius_km) if (cfg and cfg.service_radius_km is not None) else 25.0,
        base_shipping_fee_vnd=0,
        free_shipping_threshold_vnd=None,
        shipping_free_radius_m=int(free_radius_m),
        shipping_fee_per_km_vnd=int(fee_per_km_vnd),
        shipping_policy_summary_vi=policy_summary_vi
        or "Miễn phí trong bán kính 3 km. Phần vượt tính 5.000 đ/km, làm tròn lên.",
        delivery_districts=_parse_districts(cfg.delivery_districts_json if cfg else None),
        local_notice_text=cfg.local_notice_text if cfg else None,
        is_past_cutoff_today=is_past,
    )


def list_public_stores(session: Session, *, settings: Settings) -> list[PublicStoreItem]:
    from app.modules.commerce.shipping_service import (
        get_or_create_active_shipping_policy,
        serialize_shipping_policy,
    )

    ns = resolve_sales_source_profile(settings).source_namespace
    minute_key = _now().astimezone(VIETNAM_TZ).strftime("%Y-%m-%d:%H:%M")
    cache_key = (ns, "stores", minute_key)
    cached = PUBLIC_CATALOG_CACHE.get(cache_key)
    if cached is not None:
        return cached

    policy = get_or_create_active_shipping_policy(session, source_namespace=ns)
    policy_summary = serialize_shipping_policy(policy)["summary_vi"]
    locs = list(
        session.scalars(
            select(OrgLocation)
            .where(
                OrgLocation.source_namespace == ns,
                OrgLocation.status == "ACTIVE",
                OrgLocation.is_system_unknown.is_(False),
                OrgLocation.location_type == "STORE",
            )
            .order_by(OrgLocation.location_code.asc(), OrgLocation.location_name.asc())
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
        out.append(
            _to_public_store(
                loc,
                cfg,
                policy_summary_vi=policy_summary,
                free_radius_m=int(policy.free_radius_m),
                fee_per_km_vnd=int(policy.fee_per_step_vnd),
            )
        )
    PUBLIC_CATALOG_CACHE.set(cache_key, out)
    return out


def _get_product_sold_counts(session: Session, *, source_namespace: str) -> dict[int, int]:
    cache_key = (source_namespace, "sold_counts")
    cached = PUBLIC_CATALOG_CACHE.get(cache_key)
    if cached is not None:
        return cached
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
    out = {int(pid): max(0, int(cnt)) for pid, cnt in rows}
    PUBLIC_CATALOG_CACHE.set(cache_key, out)
    return out


def _get_product_review_stats(session: Session, *, source_namespace: str) -> dict[int, tuple[float | None, int]]:
    cache_key = (source_namespace, "review_stats")
    cached = PUBLIC_CATALOG_CACHE.get(cache_key)
    if cached is not None:
        return cached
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
    out = {
        int(pid): (round(float(avg_val), 1) if avg_val is not None else None, int(cnt))
        for pid, avg_val, cnt in rows
    }
    PUBLIC_CATALOG_CACHE.set(cache_key, out)
    return out


def _score_search_hit(
    *,
    q_norm: str,
    tokens: list[str],
    sku: str,
    product_name: str,
    category_name: str | None,
    keywords_norm: str | None,
) -> tuple[int, int]:
    """Deterministic relevance score (lower tier is better, higher secondary tie-break is better)."""
    sku_norm = normalize_vi(sku)
    name_norm = normalize_vi(product_name)
    cat_norm = normalize_vi(category_name)
    kw_norm = normalize_vi(keywords_norm)
    if sku_norm == q_norm:
        return (0, 100)
    if name_norm == q_norm:
        return (1, 100)
    if sku_norm.startswith(q_norm):
        return (2, 90)
    if name_norm.startswith(q_norm):
        return (3, 85)
    name_words = name_norm.split()
    if any(w.startswith(q_norm) for w in name_words):
        pos = next((i for i, w in enumerate(name_words) if w.startswith(q_norm)), 99)
        return (4, max(10, 80 - pos * 5))
    if tokens and all(t in name_norm for t in tokens):
        return (5, 60)
    if q_norm in name_norm:
        return (6, 50)
    if kw_norm and (q_norm in kw_norm or (tokens and all(t in kw_norm for t in tokens))):
        return (7, 40)
    if cat_norm and (q_norm in cat_norm or (tokens and all(t in cat_norm for t in tokens))):
        return (8, 30)
    return (9, 10)


@dataclass(frozen=True)
class _CardPrice:
    """What a product card may promise: the product's own price, or its cheapest priced pack."""

    online: OnlinePrice
    has_variants: bool
    unit_label: str | None
    smallest_pack: int


def _load_card_prices(
    session: Session,
    *,
    source_namespace: str,
    rows: list[tuple[Product, CommerceProductProfile, ProductCategory | None]],
    location_db_id: int | None,
    active_campaigns: list[LoadedCampaign],
) -> dict[int, _CardPrice]:
    """Price every product through the shared resolver; a product nobody can buy yet has no entry."""
    product_ids = [int(p.id) for p, _, _ in rows]
    if not product_ids:
        return {}
    book = load_price_book(session, source_namespace=source_namespace, product_ids=product_ids)
    variants: dict[int, list[ProductVariant]] = {}
    for v in session.scalars(
        select(ProductVariant).where(ProductVariant.product_id.in_(product_ids), ProductVariant.status == "ACTIVE")
    ):
        variants.setdefault(int(v.product_id), []).append(v)

    result: dict[int, _CardPrice] = {}
    for prod, _prof, cat in rows:
        # A product with variants is only sold as one of them.
        options: list[ProductVariant | None] = [*variants.get(int(prod.id), ())] or [None]
        priced: list[tuple[OnlinePrice, ProductVariant | None, int]] = []
        for option in options:
            factor = pack_factor(option)
            price = resolve_online_price(
                book,
                product=prod,
                variant=option,
                category_name=cat.name if cat else None,
                location_db_id=location_db_id,
                active_campaigns=active_campaigns,
            )
            if price is not None and factor is not None:
                priced.append((price, option, factor))
        if not priced:
            continue
        cheapest, option, _factor = min(priced, key=lambda x: x[0].pricing.sale_price_vnd)
        result[int(prod.id)] = _CardPrice(
            online=cheapest,
            has_variants=option is not None,
            unit_label=(option.selling_unit or option.variant_name) if option is not None else prod.unit,
            smallest_pack=min(f for _p, _o, f in priced),
        )
    return result


def _price_fields(price: _CardPrice) -> dict[str, Any]:
    pricing = price.online.pricing
    discounted = pricing.is_discounted
    return {
        "selling_price_vnd": pricing.sale_price_vnd,
        "price_is_from": price.has_variants,
        "price_unit_label": price.unit_label,
        "has_variants": price.has_variants,
        "original_price_vnd": pricing.original_price_vnd if discounted else None,
        "promo_discount_pct": pricing.promo_discount_pct if discounted else None,
        "active_promo_label": pricing.active_promo_label if discounted else None,
    }


def _load_primary_photos(
    session: Session, *, source_namespace: str, product_ids: list[int]
) -> dict[int, tuple[str | None, PhotoStatus]]:
    """Return {product_db_id: (thumbnail_url, photo_status)}, leaving out photos borrowed from a smaller pack."""
    if not product_ids:
        return {}
    borrowed = borrowed_photo_ids(session, source_namespace=source_namespace, product_ids=product_ids)
    urls: dict[int, str] = {}
    for media_id, pid, pub_id in session.execute(
        select(CommerceProductMedia.id, CommerceProductMedia.product_id, CommerceProductMedia.public_id)
        .where(
            CommerceProductMedia.source_namespace == source_namespace,
            CommerceProductMedia.product_id.in_(product_ids),
        )
        .order_by(
            CommerceProductMedia.is_primary.desc(),
            CommerceProductMedia.sort_order.asc(),
            CommerceProductMedia.id.asc(),
        )
    ):
        if int(media_id) not in borrowed:
            urls.setdefault(int(pid), f"/api/v1/storefront/media/{pub_id}/thumb")
    wrong_pack = set(borrowed.values())
    return {pid: (urls.get(pid), photo_status(pid in urls, borrowed=pid in wrong_pack)) for pid in product_ids}


def suggest_public_catalog(
    session: Session,
    *,
    settings: Settings,
    q: str,
    location_id: str | None = None,
    category: str | None = None,
    limit: int = 8,
) -> PublicSearchSuggestResponse:
    """Fast accent-insensitive instant search suggestions with bounded TTL cache and zero order/review scans."""
    ns = resolve_sales_source_profile(settings).source_namespace
    raw_q = (q or "").strip()
    q_norm = normalize_vi(raw_q)
    safe_limit = max(1, min(10, int(limit)))
    loc_key = (location_id or "").strip() or None
    cat_key = (category or "").strip() or None

    if not q_norm:
        return PublicSearchSuggestResponse(
            query=raw_q,
            normalized_query="",
            location_id=loc_key,
            suggestions=[],
            matched_categories=[],
        )

    vn_today = _now().astimezone(VIETNAM_TZ).strftime("%Y-%m-%d")
    cache_key = (ns, vn_today, loc_key, cat_key, q_norm, safe_limit)
    cached = SUGGEST_SEARCH_CACHE.get(cache_key)
    if cached is not None:
        return cached

    tokens = [t for t in q_norm.split() if t][:6]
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
        )
    )
    if cat_key:
        stmt = stmt.where(ProductCategory.name == cat_key)

    for tok in tokens:
        pat = f"%{escape_like(tok)}%"
        stmt = stmt.where(
            or_(
                Product.search_text_normalized.like(pat, escape="\\"),
                func.coalesce(CommerceProductProfile.search_keywords_normalized, "").like(pat, escape="\\"),
                func.lower(Product.product_code).like(pat, escape="\\"),
                func.lower(Product.external_product_id).like(pat, escape="\\"),
            )
        )

    q_esc = escape_like(q_norm)
    sql_tier = case(
        (func.lower(Product.product_code) == q_norm, 0),
        (func.lower(Product.external_product_id) == q_norm, 0),
        (func.lower(Product.product_code).like(f"{q_esc}%", escape="\\"), 1),
        (func.lower(Product.external_product_id).like(f"{q_esc}%", escape="\\"), 1),
        (Product.search_text_normalized.like(f"{q_esc}%", escape="\\"), 2),
        (Product.search_text_normalized.like(f"% {q_esc}%", escape="\\"), 3),
        else_=4,
    )
    candidates = list(
        session.execute(
            stmt.order_by(
                sql_tier.asc(),
                CommerceProductProfile.is_featured.desc(),
                CommerceProductProfile.display_order.asc(),
                Product.product_name.asc(),
            ).limit(80)
        ).all()
    )

    stores = list(
        session.scalars(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.status == "ACTIVE",
                OrgLocation.is_system_unknown.is_(False),
                OrgLocation.location_type.in_(("STORE", "WAREHOUSE")),
            )
        )
    )
    cfgs = {
        int(c.location_id): c
        for c in session.scalars(select(CommerceStoreConfig).where(CommerceStoreConfig.source_namespace == ns))
    }
    online_stores = [
        s
        for s in stores
        if s.location_type == "STORE" and (cfgs.get(int(s.id)) is None or cfgs[int(s.id)].is_online_enabled)
    ]
    selected_store = next((s for s in online_stores if loc_key and s.public_id == loc_key), None)
    stock_locs = [selected_store] if selected_store is not None else online_stores
    stock_loc_ids = [int(s.id) for s in stock_locs]

    selected_store_db_id = int(selected_store.id) if selected_store is not None else None
    card_prices = _load_card_prices(
        session,
        source_namespace=ns,
        rows=[(p, pr, c) for p, pr, c in candidates],
        location_db_id=selected_store_db_id,
        active_campaigns=_load_active_online_promotions(
            session, source_namespace=ns, location_db_id=selected_store_db_id
        ),
    )
    candidates = [row for row in candidates if int(row[0].id) in card_prices]
    cand_pids = [int(p.id) for p, _, _ in candidates]
    listings_is_listed: dict[tuple[int, int], bool] = {}
    if cand_pids and stock_loc_ids:
        for lid, pid, is_listed in session.execute(
            select(
                CommerceBranchListing.location_id,
                CommerceBranchListing.product_id,
                CommerceBranchListing.is_listed,
            ).where(
                CommerceBranchListing.source_namespace == ns,
                CommerceBranchListing.location_id.in_(stock_loc_ids),
                CommerceBranchListing.product_id.in_(cand_pids),
            )
        ):
            listings_is_listed[(int(lid), int(pid))] = bool(is_listed)

    filtered_candidates: list[tuple[Product, CommerceProductProfile, ProductCategory | None]] = []
    for prod, prof, cat in candidates:
        if selected_store is not None:
            listed = listings_is_listed.get((int(selected_store.id), int(prod.id)))
            if listed is not None and not listed:
                continue
        filtered_candidates.append((prod, prof, cat))

    f_pids = [int(p.id) for p, _, _ in filtered_candidates]
    shelf_map = {int(p.id): int(pr.min_shelf_life_days) for p, pr, _ in filtered_candidates}
    qty_map = compute_online_sellable_qty_map(
        session,
        source_namespace=ns,
        location_ids=stock_loc_ids,
        product_ids=f_pids,
        min_shelf_life_by_product=shelf_map,
    )

    scored_rows: list[tuple[tuple[int, int, int, int, str], Product, CommerceProductProfile, ProductCategory | None, int]] = []
    cat_counter: dict[str, int] = {}
    for prod, prof, cat in filtered_candidates:
        if cat is not None and cat.name:
            cat_counter[cat.name] = cat_counter.get(cat.name, 0) + 1
        avail = 0
        for lid in stock_loc_ids:
            listed = listings_is_listed.get((lid, int(prod.id)))
            if listed is not None and not listed:
                continue
            avail += qty_map.get((lid, int(prod.id)), 0)
        if avail < card_prices[int(prod.id)].smallest_pack:
            avail = 0
        tier, sub = _score_search_hit(
            q_norm=q_norm,
            tokens=tokens,
            sku=prod.external_product_id,
            product_name=prod.product_name,
            category_name=cat.name if cat else None,
            keywords_norm=prof.search_keywords_normalized,
        )
        sort_key = (tier, -sub, 0 if avail > 0 else 1, 0 if prof.is_featured else 1, prod.product_name)
        scored_rows.append((sort_key, prod, prof, cat, avail))

    scored_rows.sort(key=lambda x: x[0])
    top = scored_rows[:safe_limit]
    top_pids = [int(r[1].id) for r in top]
    photos = _load_primary_photos(session, source_namespace=ns, product_ids=top_pids)

    suggestions: list[PublicSearchSuggestionItem] = []
    for _sk, prod, prof, cat, avail in top:
        thumb_url, thumb_status = photos[int(prod.id)]
        suggestions.append(
            PublicSearchSuggestionItem(
                product_id=prod.public_id,
                product_code=prod.product_code,
                sku=prod.external_product_id,
                slug=prof.slug,
                product_name=prod.product_name,
                category=cat.name if cat else None,
                brand_name=prod.brand_name,
                pack_spec=prod.pack_spec or prod.unit,
                unit=prod.unit,
                **_price_fields(card_prices[int(prod.id)]),
                thumbnail_url=thumb_url,
                photo_status=thumb_status,
                in_stock=avail > 0,
                sellable_qty=avail,
                allow_preorder=bool(prof.allow_preorder) and is_fulfillment_mode_open("PREORDER_PICKUP"),
            )
        )
    matched_categories = [
        PublicCategorySummary(name=name, count=cnt)
        for name, cnt in sorted(cat_counter.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    ]
    result = PublicSearchSuggestResponse(
        query=raw_q,
        normalized_query=q_norm,
        location_id=loc_key,
        suggestions=suggestions,
        matched_categories=matched_categories,
    )
    SUGGEST_SEARCH_CACHE.set(cache_key, result)
    return result


_ONLINE_PROMO_CHANNELS = (
    "ONLINE_STOREFRONT",
    "OMNICHANNEL",
    "IN_STORE_SIGNAGE",
    "MEMBER_LOOKUP_MANUAL",
)
_DEFAULT_HOMEPAGE_SHELVES = (
    "Gạo và ngũ cốc đóng gói",
    "Sữa và sản phẩm sữa",
    "Đồ uống",
    "Mì và thực phẩm ăn liền",
)
_SAFE_CMS_IMAGE_PREFIXES = (
    "/images/",
    "/api/storefront/cms-media/",
    "/api/v1/storefront/cms-media/",
)


def _load_active_online_promotions(
    session: Session,
    *,
    source_namespace: str,
    location_db_id: int | None,
) -> list[LoadedCampaign]:
    """Load strictly valid active promotion campaigns via the unified Pricing Engine."""
    return load_active_sale_campaigns(
        session,
        source_namespace=source_namespace,
        location_db_id=location_db_id,
    )


def _dedupe_product_rows(
    rows: list[tuple[Product, CommerceProductProfile, ProductCategory | None]],
) -> list[tuple[Product, CommerceProductProfile, ProductCategory | None]]:
    """Defensively deduplicate rows by Product.id so joins can never inflate counts or lists."""
    seen: set[int] = set()
    out: list[tuple[Product, CommerceProductProfile, ProductCategory | None]] = []
    for prod, prof, cat in rows:
        pid = int(prod.id)
        if pid in seen:
            continue
        seen.add(pid)
        out.append((prod, prof, cat))
    return out


def _build_public_cards_context(
    session: Session,
    *,
    ns: str,
    rows: list[tuple[Product, CommerceProductProfile, ProductCategory | None]],
    location_id: str | None,
    in_stock_only: bool = False,
    q_norm_sort: str = "",
    defer_media: bool = False,
    preloaded_stores: list[OrgLocation] | None = None,
    preloaded_online_stores: list[OrgLocation] | None = None,
    preloaded_selected_store: OrgLocation | None = None,
    preloaded_listings: dict[tuple[int, int], bool] | None = None,
    preloaded_qty_map: dict[tuple[int, int], int] | None = None,
    preloaded_campaigns: list[LoadedCampaign] | None = None,
    preloaded_prices: dict[int, _CardPrice] | None = None,
) -> dict[str, Any]:
    """Build catalog cards with real stock, sales, verified review stats, and real active promotions."""
    rows = _dedupe_product_rows(rows)
    prod_ids = [int(p.id) for p, _, _ in rows]
    if preloaded_stores is not None and preloaded_online_stores is not None:
        stores = preloaded_stores
        online_stores = preloaded_online_stores
        selected_store = preloaded_selected_store
    else:
        stores = list(
            session.scalars(
                select(OrgLocation).where(
                    OrgLocation.source_namespace == ns,
                    OrgLocation.status == "ACTIVE",
                    OrgLocation.is_system_unknown.is_(False),
                    OrgLocation.location_type.in_(("STORE", "WAREHOUSE")),
                )
            )
        )
        cfgs = {
            int(c.location_id): c
            for c in session.scalars(select(CommerceStoreConfig).where(CommerceStoreConfig.source_namespace == ns))
        }
        online_stores = [
            s
            for s in stores
            if s.location_type == "STORE" and (cfgs.get(int(s.id)) is None or cfgs[int(s.id)].is_online_enabled)
        ]
        loc_key = (location_id or "").strip()
        selected_store = next((s for s in online_stores if loc_key and s.public_id == loc_key), None)
    all_store_ids = [int(s.id) for s in stores]

    photos = {} if defer_media else _load_primary_photos(session, source_namespace=ns, product_ids=prod_ids)

    if preloaded_listings is not None:
        listings_is_listed = preloaded_listings
    else:
        listings_is_listed = {}
        if prod_ids:
            for lid, pid, is_listed in session.execute(
                select(
                    CommerceBranchListing.location_id,
                    CommerceBranchListing.product_id,
                    CommerceBranchListing.is_listed,
                ).where(
                    CommerceBranchListing.source_namespace == ns,
                    CommerceBranchListing.product_id.in_(prod_ids),
                )
            ):
                listings_is_listed[(int(lid), int(pid))] = bool(is_listed)

    if preloaded_qty_map is not None:
        qty_map = preloaded_qty_map
    else:
        shelf_map = {int(p.id): int(pr.min_shelf_life_days) for p, pr, _ in rows}
        qty_map = compute_online_sellable_qty_map(
            session,
            source_namespace=ns,
            location_ids=all_store_ids,
            product_ids=prod_ids,
            min_shelf_life_by_product=shelf_map,
        )

    sold_counts = _get_product_sold_counts(session, source_namespace=ns)
    review_stats = _get_product_review_stats(session, source_namespace=ns)
    has_real_sales = any(v > 0 for v in sold_counts.values())
    has_real_reviews = any(cnt > 0 for _avg, cnt in review_stats.values())

    selected_store_id = int(selected_store.id) if selected_store is not None else None
    active_campaigns = (
        preloaded_campaigns
        if preloaded_campaigns is not None
        else _load_active_online_promotions(session, source_namespace=ns, location_db_id=selected_store_id)
    )
    card_prices = (
        preloaded_prices
        if preloaded_prices is not None
        else _load_card_prices(
            session,
            source_namespace=ns,
            rows=rows,
            location_db_id=selected_store_id,
            active_campaigns=active_campaigns,
        )
    )

    q_tokens_sort = q_norm_sort.split()[:6] if q_norm_sort else []
    cards_with_meta: list[tuple[PublicProductCard, int, datetime | None, tuple[int, int], int]] = []
    promo_cards_by_camp: dict[str, list[PublicProductCard]] = {}

    online_store_ids = [int(st.id) for st in online_stores]

    for prod, prof, cat in rows:
        pid_int = int(prod.id)
        price = card_prices.get(pid_int)
        if price is None:
            continue
        branch_listed = True
        branch_qty: int | None = None
        if selected_store_id is not None:
            s_listed = listings_is_listed.get((selected_store_id, pid_int))
            branch_listed = s_listed if s_listed is not None else True
            if not branch_listed:
                continue
            branch_qty = qty_map.get((selected_store_id, pid_int), 0)

        total_sellable = 0
        best_store_qty = 0
        for st_id in online_store_ids:
            st_listed = listings_is_listed.get((st_id, pid_int))
            if st_listed is not None and not st_listed:
                continue
            store_qty = qty_map.get((st_id, pid_int), 0)
            total_sellable += store_qty
            best_store_qty = max(best_store_qty, store_qty)

        # Loose units that do not fill the smallest pack on sale are not something a customer can buy.
        if in_stock_only and (branch_qty if branch_qty is not None else best_store_qty) < price.smallest_pack:
            continue

        cat_name = cat.name if cat else None
        pricing = price.online.pricing
        thumb_url, thumb_status = photos.get(pid_int, (None, "MISSING"))

        avg_r, cnt_r = review_stats.get(pid_int, (None, 0))
        score_pair = (
            _score_search_hit(
                q_norm=q_norm_sort,
                tokens=q_tokens_sort,
                sku=prod.external_product_id,
                product_name=prod.product_name,
                category_name=cat_name,
                keywords_norm=prof.search_keywords_normalized,
            )
            if q_norm_sort
            else (0, 0)
        )
        card = PublicProductCard(
            product_id=prod.public_id,
            product_code=prod.product_code,
            sku=prod.external_product_id,
            slug=prof.slug,
            product_name=prod.product_name,
            category=cat_name,
            brand_name=prod.brand_name,
            pack_spec=prod.pack_spec or prod.unit,
            unit=prod.unit,
            **_price_fields(price),
            short_description=prof.short_description,
            is_featured=bool(prof.is_featured),
            allow_preorder=bool(prof.allow_preorder) and is_fulfillment_mode_open("PREORDER_PICKUP"),
            min_order_qty=int(prof.min_order_qty),
            max_order_qty=int(prof.max_order_qty),
            qty_step=int(prof.qty_step),
            primary_image_url=thumb_url,
            photo_status=thumb_status,
            avg_rating=avg_r,
            review_count=cnt_r,
            sold_count=sold_counts.get(pid_int, 0),
            in_stock_any_branch=best_store_qty >= price.smallest_pack,
            total_sellable_qty=total_sellable,
            branch_sellable_qty=branch_qty,
            branch_is_listed=branch_listed,
            promo_discount_vnd=pricing.discount_amount_vnd if pricing.is_discounted else None,
            promo_ends_at=pricing.promo_ends_at,
        )
        cards_with_meta.append((card, int(prof.display_order), prof.published_at, score_pair, pid_int))
        if pricing.is_discounted and pricing.applied_campaign_public_id:
            promo_cards_by_camp.setdefault(pricing.applied_campaign_public_id, []).append(card)

    return {
        "cards_with_meta": cards_with_meta,
        "has_real_sales": has_real_sales,
        "has_real_reviews": has_real_reviews,
        "active_campaigns": active_campaigns,
        "promo_cards_by_camp": promo_cards_by_camp,
        "selected_store": selected_store,
    }


def _hydrate_slice_photos(
    session: Session,
    *,
    ns: str,
    sliced_entries: list[tuple[PublicProductCard, int, datetime | None, tuple[int, int], int]],
) -> list[PublicProductCard]:
    """Batch-load primary thumbnails ONLY for the final sliced page."""
    if not sliced_entries:
        return []
    photos = _load_primary_photos(session, source_namespace=ns, product_ids=[entry[4] for entry in sliced_entries])
    return [
        card.model_copy(update=dict(zip(("primary_image_url", "photo_status"), photos[pid], strict=True)))
        for card, _order, _published, _score, pid in sliced_entries
    ]


def list_public_catalog(
    session: Session,
    *,
    settings: Settings,
    q: str | None = None,
    category: str | None = None,
    brand: str | None = None,
    skus: list[str] | None = None,
    location_id: str | None = None,
    featured_only: bool = False,
    in_stock_only: bool = False,
    price_min: int | None = None,
    price_max: int | None = None,
    sort_by: str = "featured",
    page: int = 1,
    page_size: int = 24,
    offset: int | None = None,
) -> PublicCatalogListResponse:
    """Strictly returns ONLY ACTIVE products explicitly published online, zero internal cost/margin fields.

    Count and list strictly share identical tenant/namespace, branch, publication, search, and filter scope.
    """
    ns = resolve_sales_source_profile(settings).source_namespace
    vn_today = _now().astimezone(VIETNAM_TZ).strftime("%Y-%m-%d")
    loc_cache_key = (location_id or "").strip() or None
    q_cache_key = (q or "").strip()
    cat_cache_key = (category or "").strip() or None
    brand_cache_key = (brand or "").strip().lower() or None
    skus_cache_key = tuple(s.strip() for s in skus if s and s.strip())[:72] if skus is not None else None
    safe_page_size = max(1, min(72, int(page_size)))
    if offset is not None:
        eff_offset = max(0, int(offset))
        eff_page = (eff_offset // safe_page_size) + 1
    else:
        eff_page = max(1, int(page))
        eff_offset = (eff_page - 1) * safe_page_size

    catalog_cache_key = (
        ns,
        "catalog",
        vn_today,
        loc_cache_key,
        q_cache_key,
        cat_cache_key,
        brand_cache_key,
        skus_cache_key,
        bool(featured_only),
        bool(in_stock_only),
        price_min,
        price_max,
        sort_by,
        eff_offset,
        safe_page_size,
    )
    cached_resp = PUBLIC_CATALOG_CACHE.get(catalog_cache_key)
    if cached_resp is not None:
        return cached_resp

    stores = list(
        session.scalars(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.status == "ACTIVE",
                OrgLocation.is_system_unknown.is_(False),
                OrgLocation.location_type.in_(("STORE", "WAREHOUSE")),
            )
        )
    )
    cfgs = {
        int(c.location_id): c
        for c in session.scalars(select(CommerceStoreConfig).where(CommerceStoreConfig.source_namespace == ns))
    }
    online_stores = [
        s
        for s in stores
        if s.location_type == "STORE" and (cfgs.get(int(s.id)) is None or cfgs[int(s.id)].is_online_enabled)
    ]
    selected_store = next((s for s in online_stores if loc_cache_key and s.public_id == loc_cache_key), None)
    selected_store_id = int(selected_store.id) if selected_store is not None else None
    online_store_ids = [int(st.id) for st in online_stores]
    all_store_ids = [int(st.id) for st in stores]

    if skus is not None:
        clean_skus = [s.strip() for s in skus if s and s.strip()][:72]
        if not clean_skus:
            return PublicCatalogListResponse(
                items=[],
                categories=[],
                category_counts=[],
                chain_category_counts=[],
                scope_location_id=selected_store.public_id if selected_store is not None else None,
                has_real_sales_data=False,
                has_real_reviews_data=False,
                total=0,
                page=eff_page,
                page_size=safe_page_size,
                total_pages=1,
                offset=eff_offset,
                has_more=False,
                next_offset=None,
            )
    else:
        clean_skus = None

    # Query ALL matching products under the exact active scope (excluding only `category`),
    # so sidebar category counts ALWAYS match the exact filtered list count!
    base_stmt = (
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
    )
    if clean_skus is not None:
        upper_skus = [s.upper() for s in clean_skus]
        base_stmt = base_stmt.where(
            or_(
                Product.external_product_id.in_(clean_skus),
                Product.product_code.in_(upper_skus),
            )
        )
    if q and q.strip():
        q_norm = normalize_vi(q.strip())
        if q_norm:
            for tok in q_norm.split()[:6]:
                pat = f"%{escape_like(tok)}%"
                base_stmt = base_stmt.where(
                    or_(
                        Product.search_text_normalized.like(pat, escape="\\"),
                        func.coalesce(CommerceProductProfile.search_keywords_normalized, "").like(pat, escape="\\"),
                        func.lower(Product.product_code).like(pat, escape="\\"),
                        func.lower(Product.external_product_id).like(pat, escape="\\"),
                    )
                )
        else:
            like = f"%{escape_like(q.strip().lower())}%"
            base_stmt = base_stmt.where(
                or_(
                    func.lower(Product.product_name).like(like, escape="\\"),
                    func.lower(Product.product_code).like(like, escape="\\"),
                    func.lower(Product.external_product_id).like(like, escape="\\"),
                )
            )
    if brand and brand.strip():
        base_stmt = base_stmt.where(func.lower(func.coalesce(Product.brand_name, "")) == brand.strip().lower())
    if featured_only:
        base_stmt = base_stmt.where(CommerceProductProfile.is_featured.is_(True))

    scope_rows = _dedupe_product_rows(list(session.execute(base_stmt).all()))
    active_campaigns = _load_active_online_promotions(session, source_namespace=ns, location_db_id=selected_store_id)
    card_prices = _load_card_prices(
        session,
        source_namespace=ns,
        rows=scope_rows,
        location_db_id=selected_store_id,
        active_campaigns=active_campaigns,
    )
    # Filter on the price the customer sees, so the list never contradicts its own price range.
    scope_rows = [
        row
        for row in scope_rows
        if (price := card_prices.get(int(row[0].id))) is not None
        and (price_min is None or price.online.pricing.sale_price_vnd >= price_min)
        and (price_max is None or price_max < 0 or price.online.pricing.sale_price_vnd <= price_max)
    ]
    scope_pids = [int(p.id) for p, _, _ in scope_rows]

    listings_is_listed: dict[tuple[int, int], bool] = {}
    if scope_pids:
        for lid, pid, is_listed in session.execute(
            select(
                CommerceBranchListing.location_id,
                CommerceBranchListing.product_id,
                CommerceBranchListing.is_listed,
            ).where(
                CommerceBranchListing.source_namespace == ns,
                CommerceBranchListing.product_id.in_(scope_pids),
            )
        ):
            listings_is_listed[(int(lid), int(pid))] = bool(is_listed)

    # Batch-load stock for all scope rows if in_stock_only is active (so counts reflect stock);
    # otherwise batch-load ONLY for the category-matched rows below.
    scope_qty_map: dict[tuple[int, int], int] | None = None
    if in_stock_only and scope_pids:
        scope_shelf_map = {int(p.id): int(pr.min_shelf_life_days) for p, pr, _ in scope_rows}
        scope_qty_map = compute_online_sellable_qty_map(
            session,
            source_namespace=ns,
            location_ids=all_store_ids,
            product_ids=scope_pids,
            min_shelf_life_by_product=scope_shelf_map,
        )

    branch_cat_map: dict[str, int] = {}
    chain_cat_map: dict[str, int] = {}
    matched_rows: list[tuple[Product, CommerceProductProfile, ProductCategory | None]] = []

    for prod, prof, cat in scope_rows:
        pid_int = int(prod.id)
        cat_name = cat.name if (cat is not None and cat.name) else None

        chain_ok = True
        if in_stock_only and scope_qty_map is not None:
            chain_ok = any(
                scope_qty_map.get((st_id, pid_int), 0) >= card_prices[pid_int].smallest_pack
                for st_id in online_store_ids
                if listings_is_listed.get((st_id, pid_int), True)
            )

        if selected_store_id is not None:
            s_listed = listings_is_listed.get((selected_store_id, pid_int))
            branch_listed = s_listed if s_listed is not None else True
            if not branch_listed:
                branch_ok = False
            elif in_stock_only and scope_qty_map is not None:
                branch_ok = scope_qty_map.get((selected_store_id, pid_int), 0) >= card_prices[pid_int].smallest_pack
            else:
                branch_ok = True
        else:
            branch_ok = chain_ok

        if chain_ok and cat_name:
            chain_cat_map[cat_name] = chain_cat_map.get(cat_name, 0) + 1
        if branch_ok and cat_name:
            branch_cat_map[cat_name] = branch_cat_map.get(cat_name, 0) + 1

        if branch_ok and (not cat_cache_key or cat_name == cat_cache_key):
            matched_rows.append((prod, prof, cat))

    category_counts = [
        PublicCategorySummary(name=name, count=cnt)
        for name, cnt in sorted(branch_cat_map.items(), key=lambda kv: kv[0])
    ]
    chain_category_counts = [
        PublicCategorySummary(name=name, count=cnt)
        for name, cnt in sorted(chain_cat_map.items(), key=lambda kv: kv[0])
    ]
    all_cats = [c.name for c in category_counts]

    q_norm_sort = normalize_vi(q) if (q and q.strip()) else ""
    ctx = _build_public_cards_context(
        session,
        ns=ns,
        rows=matched_rows,
        location_id=location_id,
        in_stock_only=in_stock_only,
        q_norm_sort=q_norm_sort,
        defer_media=True,
        preloaded_stores=stores,
        preloaded_online_stores=online_stores,
        preloaded_selected_store=selected_store,
        preloaded_listings=listings_is_listed,
        preloaded_qty_map=scope_qty_map,
        preloaded_campaigns=active_campaigns,
        preloaded_prices=card_prices,
    )
    cards_with_meta = ctx["cards_with_meta"]
    has_real_sales = ctx["has_real_sales"]
    has_real_reviews = ctx["has_real_reviews"]

    if q_norm_sort and sort_by in ("featured", "newest"):
        cards_with_meta.sort(key=lambda x: (x[3][0], -x[3][1], -int(x[0].is_featured), x[0].product_name, x[0].product_id))
    elif sort_by == "price_asc":
        cards_with_meta.sort(key=lambda x: (x[0].selling_price_vnd, x[0].product_name, x[0].product_id))
    elif sort_by == "price_desc":
        cards_with_meta.sort(key=lambda x: (-x[0].selling_price_vnd, x[0].product_name, x[0].product_id))
    elif sort_by == "name_asc":
        cards_with_meta.sort(key=lambda x: (x[0].product_name.lower(), x[0].product_id))
    elif sort_by in ("best_selling", "popular"):
        cards_with_meta.sort(key=lambda x: (-x[0].sold_count, -int(x[0].is_featured), x[0].product_name, x[0].product_id))
    elif sort_by == "top_rated":
        cards_with_meta.sort(key=lambda x: (-(x[0].avg_rating or 0.0), -x[0].review_count, -int(x[0].is_featured), x[0].product_name, x[0].product_id))
    elif sort_by == "newest":
        cards_with_meta.sort(
            key=lambda x: (-(x[2].timestamp() if x[2] else 0.0), -int(x[0].is_featured), x[0].product_name, x[0].product_id)
        )
    else:
        cards_with_meta.sort(key=lambda x: (-int(x[0].is_featured), x[1], x[0].product_name, x[0].product_id))

    total = len(cards_with_meta)
    total_pages = max(1, (total + safe_page_size - 1) // safe_page_size)
    sliced_entries = cards_with_meta[eff_offset : eff_offset + safe_page_size]
    hydrated_items = _hydrate_slice_photos(session, ns=ns, sliced_entries=sliced_entries)
    has_more = (eff_offset + len(hydrated_items)) < total
    next_offset = (eff_offset + len(hydrated_items)) if has_more else None

    result = PublicCatalogListResponse(
        items=hydrated_items,
        categories=all_cats,
        category_counts=category_counts,
        chain_category_counts=chain_category_counts,
        scope_location_id=selected_store.public_id if selected_store is not None else None,
        has_real_sales_data=has_real_sales,
        has_real_reviews_data=has_real_reviews,
        total=total,
        page=eff_page,
        page_size=safe_page_size,
        total_pages=total_pages,
        offset=eff_offset,
        has_more=has_more,
        next_offset=next_offset,
    )
    PUBLIC_CATALOG_CACHE.set(catalog_cache_key, result)
    return result


def get_public_homepage_feed(
    session: Session,
    *,
    settings: Settings,
    location_id: str | None = None,
) -> PublicHomepageFeedResponse:
    """Single batched storefront homepage endpoint returning CMS, categories, brands, active promos & non-overlapping shelves."""
    ns = resolve_sales_source_profile(settings).source_namespace
    vn_today = _now().astimezone(VIETNAM_TZ).strftime("%Y-%m-%d")
    loc_cache_key = (location_id or "").strip() or None
    feed_cache_key = (ns, "homepage_feed", vn_today, loc_cache_key)
    cached_feed = PUBLIC_CATALOG_CACHE.get(feed_cache_key)
    if cached_feed is not None:
        return cached_feed
    cms_doc = get_published_content(session, settings=settings, content_key="homepage")

    rows = _dedupe_product_rows(
        list(
            session.execute(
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
        )
    )

    ctx = _build_public_cards_context(
        session,
        ns=ns,
        rows=rows,
        location_id=location_id,
    )
    cards_with_meta = ctx["cards_with_meta"]
    has_real_sales = ctx["has_real_sales"]
    has_real_reviews = ctx["has_real_reviews"]

    # Compute category & brand counts strictly from branch-scoped cards so homepage matches /products!
    cat_map: dict[str, int] = {}
    brand_map: dict[str, int] = {}
    for card, _disp, _pub, _score, _pid in cards_with_meta:
        if card.category:
            cat_map[card.category] = cat_map.get(card.category, 0) + 1
        b = (card.brand_name or "").strip()
        if b:
            brand_map[b] = brand_map.get(b, 0) + 1

    categories = [
        PublicCategorySummary(name=name, count=cnt)
        for name, cnt in sorted(cat_map.items(), key=lambda kv: kv[0])
    ]
    brands = [
        PublicBrandSummary(name=name, count=cnt)
        for name, cnt in sorted(brand_map.items(), key=lambda kv: (-kv[1], kv[0]))[:12]
    ]

    if has_real_sales:
        highlight_mode = "best_selling"
        highlight_title = "Sản phẩm bán chạy"
        sorted_highlights = sorted(
            cards_with_meta,
            key=lambda x: (-x[0].sold_count, -int(x[0].is_featured), x[1], x[0].product_name, x[0].product_id),
        )
    else:
        highlight_mode = "featured"
        highlight_title = "Sản phẩm nổi bật"
        sorted_highlights = sorted(
            cards_with_meta,
            key=lambda x: (-int(x[0].is_featured), x[1], x[0].product_name, x[0].product_id),
        )

    highlight_limit = 10 if len(sorted_highlights) >= 14 else 6
    highlight_items = [x[0] for x in sorted_highlights[:highlight_limit]]
    used_product_ids = {c.product_id for c in highlight_items}

    configured_shelves = []
    if cms_doc and isinstance(cms_doc.payload.get("shelf_categories"), list):
        configured_shelves = [str(x).strip() for x in cms_doc.payload["shelf_categories"] if str(x).strip()]
    all_cat_names = [c.name for c in categories]
    ordered_shelf_cats: list[str] = []
    for candidate in [*configured_shelves, *_DEFAULT_HOMEPAGE_SHELVES, *all_cat_names]:
        if candidate in cat_map and candidate not in ordered_shelf_cats:
            ordered_shelf_cats.append(candidate)
        if len(ordered_shelf_cats) >= 6:
            break

    curated_cards_order = [
        x[0]
        for x in sorted(cards_with_meta, key=lambda x: (-int(x[0].is_featured), x[1], x[0].product_name, x[0].product_id))
    ]
    category_shelves: list[PublicHomepageShelf] = []
    for cat_name in ordered_shelf_cats:
        shelf_items: list[PublicProductCard] = []
        for card in curated_cards_order:
            if card.category == cat_name and card.product_id not in used_product_ids:
                shelf_items.append(card)
                used_product_ids.add(card.product_id)
                if len(shelf_items) >= 10:
                    break
        if shelf_items:
            category_shelves.append(
                PublicHomepageShelf(
                    category=cat_name,
                    total_count=cat_map.get(cat_name, len(shelf_items)),
                    items=shelf_items,
                )
            )

    active_promotions: list[PublicPromotionSummary] = []
    promo_cards_by_camp = ctx["promo_cards_by_camp"]
    now_utc = _now()
    for lc in ctx["active_campaigns"]:
        camp = lc.campaign
        all_matched = promo_cards_by_camp.get(camp.public_id, [])
        if not all_matched:
            continue
        ends_at = campaign_ends_at_vn(camp.end_date).astimezone(timezone.utc)
        is_ending_soon = (ends_at - now_utc) <= timedelta(hours=72)
        active_promotions.append(
            PublicPromotionSummary(
                campaign_id=camp.public_id,
                campaign_code=camp.campaign_code,
                campaign_name=camp.campaign_name,
                description=camp.description,
                campaign_type=camp.campaign_type,
                discount_value=float(camp.discount_value),
                start_date=camp.start_date.isoformat(),
                end_date=camp.end_date.isoformat(),
                ends_at=ends_at,
                banner_badge_text=camp.banner_badge_text,
                sale_banner_subtitle=camp.sale_banner_subtitle,
                is_featured_sale=bool(camp.is_featured_sale),
                affected_count=len(all_matched),
                is_ending_soon=is_ending_soon,
                items=all_matched[:10],
            )
        )

    feed_result = PublicHomepageFeedResponse(
        cms=cms_doc,
        categories=categories,
        brands=brands,
        active_promotions=active_promotions,
        highlight_mode=highlight_mode,
        highlight_title=highlight_title,
        highlight_items=highlight_items,
        category_shelves=category_shelves,
        has_real_sales_data=has_real_sales,
        has_real_reviews_data=has_real_reviews,
    )
    PUBLIC_CATALOG_CACHE.set(feed_cache_key, feed_result)
    return feed_result


def list_public_sale_catalog(
    session: Session,
    *,
    settings: Settings,
    q: str | None = None,
    category: str | None = None,
    campaign_code: str | None = None,
    min_discount_pct: int | None = None,
    price_min: int | None = None,
    price_max: int | None = None,
    location_id: str | None = None,
    in_stock_only: bool = False,
    sort_by: str = "biggest_discount",
    page: int = 1,
    page_size: int = 24,
    offset: int | None = None,
) -> PublicSaleCatalogResponse:
    """Dedicated Storefront /sale catalog returning strictly real discounted products from active campaigns."""
    ns = resolve_sales_source_profile(settings).source_namespace
    vn_today = _now().astimezone(VIETNAM_TZ).strftime("%Y-%m-%d")
    safe_page_size = max(1, min(72, int(page_size)))
    if offset is not None:
        eff_offset = max(0, int(offset))
        eff_page = (eff_offset // safe_page_size) + 1
    else:
        eff_page = max(1, int(page))
        eff_offset = (eff_page - 1) * safe_page_size

    sale_cache_key = (
        ns,
        "sale",
        vn_today,
        (location_id or "").strip() or None,
        (q or "").strip(),
        (category or "").strip() or None,
        (campaign_code or "").strip().upper() or None,
        min_discount_pct,
        price_min,
        price_max,
        bool(in_stock_only),
        sort_by,
        eff_offset,
        safe_page_size,
    )
    cached_sale = PUBLIC_CATALOG_CACHE.get(sale_cache_key)
    if cached_sale is not None:
        return cached_sale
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
        )
    )
    if q and q.strip():
        q_norm = normalize_vi(q.strip())
        if q_norm:
            for tok in q_norm.split()[:6]:
                pat = f"%{escape_like(tok)}%"
                stmt = stmt.where(
                    or_(
                        Product.search_text_normalized.like(pat, escape="\\"),
                        func.coalesce(CommerceProductProfile.search_keywords_normalized, "").like(pat, escape="\\"),
                        func.lower(Product.external_product_id).like(pat, escape="\\"),
                    )
                )
    rows = _dedupe_product_rows(list(session.execute(stmt).all()))
    ctx = _build_public_cards_context(
        session,
        ns=ns,
        rows=rows,
        location_id=location_id,
        in_stock_only=in_stock_only,
    )

    # Strictly keep ONLY items with real discount (selling_price < original_price & promo_discount_pct >= 1)
    discounted_entries = [
        entry
        for entry in ctx["cards_with_meta"]
        if entry[0].original_price_vnd is not None
        and entry[0].selling_price_vnd < entry[0].original_price_vnd
        and (entry[0].promo_discount_pct or 0) >= 1
    ]

    # Build campaign summaries BEFORE narrow category/discount filters
    now_utc = _now()
    promo_cards_by_camp = ctx["promo_cards_by_camp"]
    active_campaigns: list[PublicPromotionSummary] = []
    camp_code_to_pub: dict[str, str] = {}
    for lc in ctx["active_campaigns"]:
        camp = lc.campaign
        camp_code_to_pub[camp.campaign_code.upper()] = camp.public_id
        matched_cards = [
            c
            for c in promo_cards_by_camp.get(camp.public_id, [])
            if c.original_price_vnd is not None and c.selling_price_vnd < c.original_price_vnd
        ]
        if not matched_cards:
            continue
        ends_at = campaign_ends_at_vn(camp.end_date).astimezone(timezone.utc)
        active_campaigns.append(
            PublicPromotionSummary(
                campaign_id=camp.public_id,
                campaign_code=camp.campaign_code,
                campaign_name=camp.campaign_name,
                description=camp.description,
                campaign_type=camp.campaign_type,
                discount_value=float(camp.discount_value),
                start_date=camp.start_date.isoformat(),
                end_date=camp.end_date.isoformat(),
                ends_at=ends_at,
                banner_badge_text=camp.banner_badge_text,
                sale_banner_subtitle=camp.sale_banner_subtitle,
                is_featured_sale=bool(camp.is_featured_sale),
                affected_count=len(matched_cards),
                is_ending_soon=(ends_at - now_utc) <= timedelta(hours=72),
                items=matched_cards[:6],
            )
        )

    # Apply interactive filters (except `category`) BEFORE computing category_counts so counts ALWAYS match!
    scope_filtered = discounted_entries
    if campaign_code and campaign_code.strip():
        target_pub = camp_code_to_pub.get(campaign_code.strip().upper())
        if target_pub:
            allowed_pids = {c.product_id for c in promo_cards_by_camp.get(target_pub, [])}
            scope_filtered = [e for e in scope_filtered if e[0].product_id in allowed_pids]
        else:
            scope_filtered = []
    if min_discount_pct is not None and min_discount_pct > 0:
        scope_filtered = [e for e in scope_filtered if (e[0].promo_discount_pct or 0) >= min_discount_pct]
    if price_min is not None and price_min >= 0:
        scope_filtered = [e for e in scope_filtered if e[0].selling_price_vnd >= price_min]
    if price_max is not None and price_max >= 0:
        scope_filtered = [e for e in scope_filtered if e[0].selling_price_vnd <= price_max]

    cat_map: dict[str, int] = {}
    for card, _, _, _, _ in scope_filtered:
        if card.category:
            cat_map[card.category] = cat_map.get(card.category, 0) + 1
    category_counts = [
        PublicCategorySummary(name=k, count=v) for k, v in sorted(cat_map.items(), key=lambda kv: kv[0])
    ]
    all_cats = [c.name for c in category_counts]

    # Ending-soon strip (items whose promo ends soonest)
    ending_sorted = sorted(
        [e[0] for e in discounted_entries if e[0].promo_ends_at is not None],
        key=lambda c: (c.promo_ends_at.timestamp() if c.promo_ends_at else 0.0, -(c.promo_discount_pct or 0), c.product_id),
    )
    ending_soon_items = [
        c for c in ending_sorted if c.promo_ends_at and (c.promo_ends_at.astimezone(timezone.utc) - now_utc) <= timedelta(hours=168)
    ][:8]
    if not ending_soon_items:
        ending_soon_items = ending_sorted[:6]

    max_discount_pct = max((int(e[0].promo_discount_pct or 0) for e in discounted_entries), default=0)
    nearest_ends_at = (
        min((c.ends_at for c in active_campaigns), default=None) if active_campaigns else None
    )

    filtered = scope_filtered
    if category and category.strip():
        filtered = [e for e in filtered if e[0].category == category.strip()]

    if sort_by == "price_asc":
        filtered.sort(key=lambda x: (x[0].selling_price_vnd, -(x[0].promo_discount_pct or 0), x[0].product_name, x[0].product_id))
    elif sort_by == "price_desc":
        filtered.sort(key=lambda x: (-x[0].selling_price_vnd, -(x[0].promo_discount_pct or 0), x[0].product_name, x[0].product_id))
    elif sort_by == "newest":
        filtered.sort(key=lambda x: (-(x[2].timestamp() if x[2] else 0.0), -(x[0].promo_discount_pct or 0), x[0].product_name, x[0].product_id))
    elif sort_by == "best_selling":
        filtered.sort(key=lambda x: (-x[0].sold_count, -(x[0].promo_discount_pct or 0), x[0].product_name, x[0].product_id))
    else:  # biggest_discount
        filtered.sort(
            key=lambda x: (-(x[0].promo_discount_pct or 0), -(x[0].promo_discount_vnd or 0), x[0].product_name, x[0].product_id)
        )

    cards = [x[0] for x in filtered]
    total = len(cards)
    total_pages = max(1, (total + safe_page_size - 1) // safe_page_size)
    page_items = cards[eff_offset : eff_offset + safe_page_size]
    has_more = (eff_offset + len(page_items)) < total
    next_offset = (eff_offset + len(page_items)) if has_more else None
    sale_result = PublicSaleCatalogResponse(
        active_campaigns=active_campaigns,
        ending_soon_items=ending_soon_items,
        items=page_items,
        categories=all_cats,
        category_counts=category_counts,
        max_discount_pct=max_discount_pct,
        nearest_ends_at=nearest_ends_at,
        total=total,
        page=eff_page,
        page_size=safe_page_size,
        total_pages=total_pages,
        offset=eff_offset,
        has_more=has_more,
        next_offset=next_offset,
    )
    PUBLIC_CATALOG_CACHE.set(sale_cache_key, sale_result)
    return sale_result


def get_public_product_detail(
    session: Session,
    *,
    settings: Settings,
    slug_or_sku: str,
    location_id: str | None = None,
) -> PublicProductDetail:
    """One product page; prices are those of the chosen branch, or chain-wide when none is chosen."""
    ns = resolve_sales_source_profile(settings).source_namespace
    key = slug_or_sku.strip()
    vn_today = _now().astimezone(VIETNAM_TZ).strftime("%Y-%m-%d")
    loc_key = (location_id or "").strip() or None
    detail_cache_key = (ns, "detail", vn_today, key.lower(), loc_key)
    cached_detail = PUBLIC_CATALOG_CACHE.get(detail_cache_key)
    if cached_detail is not None:
        return cached_detail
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
            (CommerceProductProfile.slug == key.lower())
            | (Product.external_product_id == key)
            | (Product.product_code == key.upper()),
        )
    ).first()
    if row is None:
        raise AppServiceError(404, "PRODUCT_NOT_FOUND", "Không tìm thấy sản phẩm đang mở bán.")
    prod, prof, cat = row

    borrowed_media = borrowed_photo_ids(session, source_namespace=ns, product_ids=[int(prod.id)])
    media_rows = list(
        session.scalars(
            select(CommerceProductMedia)
            .where(CommerceProductMedia.product_id == prod.id)
            .order_by(CommerceProductMedia.is_primary.desc(), CommerceProductMedia.sort_order.asc(), CommerceProductMedia.id.asc())
        )
    )
    variant_pub_by_id = {
        int(v.id): v.public_id
        for v in session.scalars(select(ProductVariant).where(ProductVariant.product_id == prod.id))
    }
    media_items = [
        PublicMediaItem(
            media_id=m.public_id,
            variant_id=variant_pub_by_id.get(int(m.variant_id)) if m.variant_id else None,
            url=f"/api/v1/storefront/media/{m.public_id}/main",
            thumbnail_url=f"/api/v1/storefront/media/{m.public_id}/thumb",
            alt_text=m.alt_text or prod.product_name,
            is_primary=bool(m.is_primary),
            sort_order=int(m.sort_order),
        )
        for m in media_rows
        if int(m.id) not in borrowed_media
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

    batched_loc_qty = compute_online_sellable_qty_map(
        session,
        source_namespace=ns,
        location_ids=[int(st.id) for st in stores],
        product_ids=[int(prod.id)],
        min_shelf_life_by_product={int(prod.id): int(prof.min_shelf_life_days)},
    )
    qty_by_loc: dict[int, int] = {
        int(st.id): batched_loc_qty.get((int(st.id), int(prod.id)), 0)
        for st in stores
    }

    def _is_open_online(st: OrgLocation) -> bool:
        return (cfgs.get(int(st.id)) is None or cfgs[int(st.id)].is_online_enabled) and (
            listings.get(int(st.id)) is None or listings[int(st.id)].is_listed
        )

    selling_stores = [st for st in stores if st.location_type == "STORE" and _is_open_online(st)]
    selected_store = next((st for st in selling_stores if loc_key and st.public_id == loc_key), None)
    selected_store_db_id = int(selected_store.id) if selected_store is not None else None
    best_store_qty = max((qty_by_loc[int(st.id)] for st in selling_stores), default=0)
    if best_store_qty <= 0:
        # Sold out in every store: what is left in the warehouse is not on sale, as in the cart.
        qty_by_loc = dict.fromkeys(qty_by_loc, 0)
    total_sellable = sum(qty_by_loc.values())
    reachable_qty = qty_by_loc[selected_store_db_id] if selected_store_db_id is not None else best_store_qty
    active_campaigns = _load_active_online_promotions(
        session, source_namespace=ns, location_db_id=selected_store_db_id
    )
    own_price = _load_card_prices(
        session,
        source_namespace=ns,
        rows=[(prod, prof, cat)],
        location_db_id=selected_store_db_id,
        active_campaigns=active_campaigns,
    ).get(int(prod.id))
    if own_price is None:
        raise AppServiceError(404, "PRODUCT_NOT_FOUND", "Sản phẩm chưa có giá bán nên chưa mở bán trực tuyến.")
    price_book = load_price_book(session, source_namespace=ns, product_ids=[int(prod.id)])
    variants: list[PublicVariantItem] = []
    for v in session.scalars(
        select(ProductVariant)
        .where(ProductVariant.product_id == prod.id, ProductVariant.status == "ACTIVE")
        .order_by(ProductVariant.unit_conversion_factor.asc(), ProductVariant.id.asc())
    ):
        factor = pack_factor(v)
        v_price = (
            resolve_online_price(
                price_book,
                product=prod,
                variant=v,
                category_name=cat.name if cat else None,
                location_db_id=selected_store_db_id,
                active_campaigns=active_campaigns,
            )
            if factor is not None
            else None
        )
        v_pricing = v_price.pricing if v_price is not None else None
        v_discounted = v_pricing is not None and v_pricing.is_discounted
        variants.append(
            PublicVariantItem(
                variant_id=v.public_id,
                product_code=v.product_code,
                variant_sku=v.variant_sku,
                variant_name=v.variant_name,
                selling_unit=v.selling_unit,
                unit_conversion_factor=float(v.unit_conversion_factor),
                pack_label_vi=quantity_label(1, unit=v.selling_unit or prod.unit, factor=factor or 1, base_unit=prod.unit),
                selling_price_vnd=v_pricing.sale_price_vnd if v_pricing is not None else None,
                original_price_vnd=v_pricing.original_price_vnd if v_discounted else None,
                promo_discount_pct=v_pricing.promo_discount_pct if v_discounted else None,
                price_status="OK" if v_pricing is not None else "MISSING",
                in_stock=factor is not None and reachable_qty >= factor,
            )
        )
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
        allow_pre = is_fulfillment_mode_open("PREORDER_PICKUP") and bool(
            prof.allow_preorder or (bl.allow_preorder_local if bl else False)
        )
        opts: list[FulfillmentMode] = []
        if is_listed and (cfg is None or cfg.accepting_new_orders):
            if qty > 0:
                if cfg is None or cfg.pickup_enabled:
                    opts.append("PICKUP_IN_STOCK")
                if cfg is not None and cfg.delivery_enabled:
                    opts.append("DELIVERY")
            elif (
                other_src is not None
                and is_fulfillment_mode_open("TRANSFER_PICKUP")
                and (cfg is None or cfg.pickup_enabled)
            ):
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
    sold_cnt = max(
        0,
        int(
            session.scalar(
                select(
                    func.coalesce(
                        func.sum(CommerceOrderItem.quantity - CommerceOrderItem.returned_quantity),
                        0,
                    )
                )
                .join(CommerceOrder, CommerceOrder.id == CommerceOrderItem.order_id)
                .where(
                    CommerceOrder.source_namespace == ns,
                    CommerceOrder.order_status == "COMPLETED",
                    CommerceOrder.environment_mode == "LIVE_PRODUCTION",
                    CommerceOrderItem.product_id == prod.id,
                )
            )
            or 0
        ),
    )
    rev_agg = session.execute(
        select(func.avg(CommerceReview.rating), func.count(CommerceReview.id)).where(
            CommerceReview.source_namespace == ns,
            CommerceReview.moderation_status == "PUBLISHED",
            CommerceReview.product_id == prod.id,
        )
    ).first()
    avg_r = round(float(rev_agg[0]), 1) if (rev_agg and rev_agg[0] is not None) else None
    cnt_r = int(rev_agg[1] or 0) if rev_agg else 0
    own_pricing = own_price.online.pricing
    specs: dict[str, str] = {}
    if prof.specifications_json:
        try:
            loaded = json.loads(prof.specifications_json)
            if isinstance(loaded, dict):
                specs = {str(k): str(v) for k, v in loaded.items()}
        except Exception:
            specs = {}

    # Rule-based related products from the same category (never labeled AI)
    rel_rows = list(
        session.execute(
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
                Product.category_id == prod.category_id,
                Product.id != prod.id,
                CommerceProductProfile.is_published_online.is_(True),
            )
            .order_by(CommerceProductProfile.is_featured.desc(), CommerceProductProfile.display_order.asc(), Product.product_name.asc())
            .limit(4)
        ).all()
    )
    rel_pids = [int(p.id) for p, _, _ in rel_rows]
    rel_photos = _load_primary_photos(session, source_namespace=ns, product_ids=rel_pids)
    rel_prices = _load_card_prices(
        session,
        source_namespace=ns,
        rows=[(p, pr, c) for p, pr, c in rel_rows],
        location_db_id=selected_store_db_id,
        active_campaigns=active_campaigns,
    )
    rel_qty_map = compute_online_sellable_qty_map(
        session,
        source_namespace=ns,
        location_ids=[int(s.id) for s in stores],
        product_ids=rel_pids,
        min_shelf_life_by_product={int(p.id): int(pr.min_shelf_life_days) for p, pr, _ in rel_rows},
    )
    related_products = []
    for rp, rprof, rcat in rel_rows:
        r_price = rel_prices.get(int(rp.id))
        if r_price is None:
            continue
        r_pricing = r_price.online.pricing
        r_thumb, r_photo_status = rel_photos[int(rp.id)]
        r_qty_by_store = [
            rel_qty_map.get((int(st.id), int(rp.id)), 0) for st in stores if st.location_type == "STORE"
        ]
        related_products.append(
            PublicProductCard(
                product_id=rp.public_id,
                product_code=rp.product_code,
                sku=rp.external_product_id,
                slug=rprof.slug,
                product_name=rp.product_name,
                category=rcat.name if rcat else None,
                brand_name=rp.brand_name,
                pack_spec=rp.pack_spec or rp.unit,
                unit=rp.unit,
                **_price_fields(r_price),
                short_description=rprof.short_description,
                is_featured=bool(rprof.is_featured),
                allow_preorder=bool(rprof.allow_preorder) and is_fulfillment_mode_open("PREORDER_PICKUP"),
                min_order_qty=int(rprof.min_order_qty),
                max_order_qty=int(rprof.max_order_qty),
                qty_step=int(rprof.qty_step),
                primary_image_url=r_thumb,
                photo_status=r_photo_status,
                in_stock_any_branch=max(r_qty_by_store, default=0) >= r_price.smallest_pack,
                total_sellable_qty=sum(r_qty_by_store),
                promo_discount_vnd=r_pricing.discount_amount_vnd if r_pricing.is_discounted else None,
                promo_ends_at=r_pricing.promo_ends_at,
            )
        )

    detail_result = PublicProductDetail(
        product_id=prod.public_id,
        product_code=prod.product_code,
        sku=prod.external_product_id,
        slug=prof.slug,
        product_name=prod.product_name,
        category=cat.name if cat else None,
        brand_name=prod.brand_name,
        pack_spec=prod.pack_spec or prod.unit,
        unit=prod.unit,
        **_price_fields(own_price),
        short_description=prof.short_description,
        is_featured=bool(prof.is_featured),
        allow_preorder=bool(prof.allow_preorder) and is_fulfillment_mode_open("PREORDER_PICKUP"),
        min_order_qty=int(prof.min_order_qty),
        max_order_qty=int(prof.max_order_qty),
        qty_step=int(prof.qty_step),
        primary_image_url=media_items[0].thumbnail_url if media_items else None,
        photo_status=photo_status(bool(media_items), borrowed=bool(borrowed_media)),
        avg_rating=avg_r,
        review_count=cnt_r,
        sold_count=sold_cnt,
        in_stock_any_branch=best_store_qty >= own_price.smallest_pack,
        total_sellable_qty=total_sellable,
        promo_discount_vnd=own_pricing.discount_amount_vnd if own_pricing.is_discounted else None,
        promo_ends_at=own_pricing.promo_ends_at,
        description_text=prof.description_text,
        specifications=specs,
        policy_note=prof.policy_note,
        tax_rate_pct=float(prof.tax_rate_pct),
        media=media_items,
        variants=variants,
        branch_availability=branch_avail,
        reviews=reviews,
        related_products=related_products,
    )
    PUBLIC_CATALOG_CACHE.set(detail_cache_key, detail_result)
    return detail_result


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
    if payload.brand_name is not None:
        prod.brand_name = payload.brand_name.strip() or None
    if payload.pack_spec is not None:
        prod.pack_spec = payload.pack_spec.strip() or None
    cat_row = session.get(ProductCategory, prod.category_id)
    prod.search_text_normalized = build_product_search_text(
        product_name=prod.product_name,
        sku=prod.external_product_id,
        category_name=cat_row.name if cat_row else None,
        brand_name=prod.brand_name,
        pack_spec=prod.pack_spec,
        barcode=prod.barcode,
    )
    kw_norm = normalize_vi(payload.search_keywords) if payload.search_keywords else None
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
            min_order_qty=payload.min_order_qty,
            max_order_qty=payload.max_order_qty,
            qty_step=payload.qty_step,
            display_order=payload.display_order,
            search_keywords_normalized=kw_norm,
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
        prof.min_order_qty = payload.min_order_qty
        prof.max_order_qty = payload.max_order_qty
        prof.qty_step = payload.qty_step
        prof.display_order = payload.display_order
        prof.search_keywords_normalized = kw_norm
        if payload.is_published_online and prof.published_at is None:
            prof.published_at = now
        prof.updated_by_user_id = current_user.id
        prof.updated_at = now
    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="COMMERCE_PRODUCT_PROFILE_UPSERT",
        summary_vi=f"Cập nhật hồ sơ bán trực tuyến cho {prod.external_product_id} (published={payload.is_published_online}, featured={payload.is_featured}).",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="PRODUCT",
        target_id=prod.public_id,
        outcome="SUCCEEDED",
    )
    session.commit()
    invalidate_catalog_cache(ns)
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
    if payload.service_radius_km is not None:
        cfg.service_radius_km = payload.service_radius_km
    cfg.delivery_districts_json = json.dumps(clean_districts, ensure_ascii=False)
    cfg.local_notice_text = payload.local_notice_text
    cfg.updated_by_user_id = current_user.id
    cfg.updated_at = now
    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="COMMERCE_STORE_CONFIG_UPDATE",
        summary_vi=f"Cập nhật cấu hình bán trực tuyến của chi nhánh {loc.location_code} ({loc.location_name}).",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="ORG_LOCATION",
        target_id=loc.public_id,
        outcome="SUCCEEDED",
    )
    session.commit()
    invalidate_catalog_cache(ns)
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
    invalidate_catalog_cache(ns)
    return {
        "location_id": loc.public_id,
        "product_id": prod.public_id,
        "sku": prod.external_product_id,
        "is_listed": bool(bl.is_listed),
        "allow_preorder_local": bool(bl.allow_preorder_local),
        "max_qty_per_order": int(bl.max_qty_per_order),
    }


def _validate_cms_links_and_media(node: Any) -> None:
    """Ensure banner links are internal relative paths and image sources are internal approved paths."""
    if isinstance(node, list):
        for item in node:
            _validate_cms_links_and_media(item)
        return
    if not isinstance(node, dict):
        return
    for key, val in node.items():
        if isinstance(val, (dict, list)):
            _validate_cms_links_and_media(val)
            continue
        if not isinstance(val, str):
            continue
        trimmed = val.strip()
        if not trimmed:
            continue
        if key in ("href", "cta_href", "secondary_cta_href", "primary_cta_href"):
            if not trimmed.startswith("/") or trimmed.startswith("//") or "\\" in trimmed or ".." in trimmed:
                raise AppServiceError(
                    422,
                    "CMS_UNSAFE_URL",
                    "Liên kết ảnh bìa phải là đường dẫn nội bộ hợp lệ bắt đầu bằng '/'.",
                )
        elif key in ("hero_image_url", "desktop_image_url", "mobile_image_url", "image_url"):
            if (
                ".." in trimmed
                or "\\" in trimmed
                or "//" in trimmed
                or not any(trimmed.startswith(pfx) for pfx in _SAFE_CMS_IMAGE_PREFIXES)
            ):
                raise AppServiceError(
                    422,
                    "CMS_UNSAFE_IMAGE_URL",
                    "Ảnh bìa phải thuộc tài nguyên nội bộ hoặc kho ảnh đã kiểm duyệt.",
                )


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
    if payload.content_type in ("HOMEPAGE_BLOCKS", "HERO_BANNERS"):
        _validate_cms_links_and_media(clean_payload)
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


def list_customer_frequent_items(
    session: Session,
    *,
    settings: Settings,
    customer: CustomerPrincipal,
    location_id: str | None = None,
    limit: int = 8,
) -> list[PublicFrequentProductCard]:
    """Return frequently purchased products strictly scoped to the logged-in customer.

    Aggregates PAID / CONFIRMED / COMPLETED orders owned by `customer.id`, keeps only
    currently active, published, priced, and in-stock products at the selected branch
    (or across online branches when no branch is specified), and NEVER exposes internal
    cost, margin, or supplier fields.
    """
    _ = settings
    ns = customer.source_namespace
    safe_limit = max(1, min(20, int(limit)))

    agg_rows = session.execute(
        select(
            CommerceOrderItem.product_id,
            func.count(func.distinct(CommerceOrder.id)).label("times_ordered"),
            func.max(CommerceOrder.created_at).label("last_ordered_at"),
            func.coalesce(func.sum(CommerceOrderItem.quantity), 0).label("total_qty"),
        )
        .join(CommerceOrder, CommerceOrder.id == CommerceOrderItem.order_id)
        .where(
            CommerceOrder.source_namespace == ns,
            CommerceOrder.customer_account_id == customer.id,
            CommerceOrder.order_status.in_(("PAID", "CONFIRMED", "COMPLETED")),
            CommerceOrderItem.product_id.is_not(None),
        )
        .group_by(CommerceOrderItem.product_id)
    ).all()
    if not agg_rows:
        return []

    stats_by_pid: dict[int, tuple[int, datetime, int]] = {}
    for pid, times_ord, last_at, total_q in agg_rows:
        if pid is None or last_at is None:
            continue
        stats_by_pid[int(pid)] = (max(1, int(times_ord or 1)), last_at, int(total_q or 0))
    if not stats_by_pid:
        return []

    prod_rows = list(
        session.execute(
            select(Product, CommerceProductProfile, ProductCategory)
            .join(
                CommerceProductProfile,
                (CommerceProductProfile.product_id == Product.id)
                & (CommerceProductProfile.source_namespace == ns),
            )
            .outerjoin(ProductCategory, ProductCategory.id == Product.category_id)
            .where(
                Product.source_namespace == ns,
                Product.id.in_(list(stats_by_pid.keys())),
                Product.status == "ACTIVE",
                CommerceProductProfile.is_published_online.is_(True),
            )
        ).all()
    )
    if not prod_rows:
        return []

    ctx = _build_public_cards_context(
        session,
        ns=ns,
        rows=prod_rows,
        location_id=location_id,
        in_stock_only=True,
        defer_media=True,
    )
    cards_with_meta = ctx["cards_with_meta"]
    if not cards_with_meta:
        return []

    cards_with_meta.sort(
        key=lambda entry: (
            -stats_by_pid[entry[4]][0],
            -stats_by_pid[entry[4]][1].timestamp(),
            -stats_by_pid[entry[4]][2],
            entry[0].product_name,
        )
    )
    sliced = cards_with_meta[:safe_limit]
    hydrated_cards = _hydrate_slice_photos(session, ns=ns, sliced_entries=sliced)

    out: list[PublicFrequentProductCard] = []
    for card, entry in zip(hydrated_cards, sliced, strict=True):
        times_ordered, last_ordered_at, _total_q = stats_by_pid[entry[4]]
        out.append(
            PublicFrequentProductCard(
                **card.model_dump(),
                last_ordered_at=last_ordered_at,
                times_ordered=times_ordered,
            )
        )
    return out
