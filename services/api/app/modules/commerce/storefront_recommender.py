"""3-Layer Hybrid Storefront Product Recommendation Engine.

Separates two distinct shopper intents cleanly:
1. Complementary / Cross-Sell ("Thường mua kèm / Dùng trọn bộ"):
   - Layer 1: Deterministic functional `sub_type` taxonomy & directed Need-State Complementary Graph (`taxonomy.py`)
   - Layer 2: Unified Market Basket co-occurrence (POS + Operational Sales + paid/completed Online Orders)
              plus recent Storefront session co-view affinity (Laplace-smoothed Lift & Confidence)
   - Layer 3: Merchandising overrides (`RecommenderMerchandisingRule` BOOST_PAIR / BLOCK_PAIR),
              branch-aware sellable stock & listing hard filter, 18+ alcohol safety guardrail on
              Mother & Baby / youth / health items, base-SKU deduplication across pack variants,
              brand-routine affinity bonus (e.g., Dove Shampoo -> Dove Conditioner), and slot diversity cap.
2. Similar / Substitute ("Sản phẩm tương tự để so sánh"):
   - Same functional `sub_type` (e.g., other toothpastes or other shampoos), preferring diverse brands
     and comparable price tier, strictly disjoint from `complementary_items`.

Strictly public-safe: NEVER reads customer PII and NEVER emits `cost_price`, `margin`, or supplier data.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import itertools
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError
from app.modules.commerce.catalog_service import (
    _build_public_cards_context,
    _hydrate_slice_photos,
)
from app.modules.commerce.models import (
    CommerceFunnelEvent,
    CommerceOrder,
    CommerceOrderItem,
    CommerceProductProfile,
)
from app.modules.commerce.schemas import (
    PublicCartRecommendationsResponse,
    PublicProductCard,
    PublicProductRecommendationsResponse,
    PublicRecommendedProductCard,
    RecommendationSourceCode,
)
from app.modules.commerce.search_utils import CatalogSearchCache, normalize_vi
from app.modules.product_recommender.models import RecommenderMerchandisingRule
from app.modules.product_recommender.taxonomy import (
    base_sku_of,
    classify_product_sub_type,
    get_complementary_links,
    is_pair_safety_allowed,
)
from app.modules.products.models import Product, ProductCategory
from app.modules.sales.models import (
    OperationalSaleLine,
    OperationalSaleOrder,
    SalesOrder,
    SalesOrderItem,
)
from app.modules.sales.profiles import resolve_sales_source_profile

ENGINE_VERSION = "hybrid-need-basket-v1"
STOREFRONT_REC_COOC_CACHE = CatalogSearchCache(max_entries=32, ttl_seconds=180.0)
STOREFRONT_REC_RESPONSE_CACHE = CatalogSearchCache(max_entries=512, ttl_seconds=45.0)

_ACTIVE_ONLINE_ORDER_STATUSES = ("PAID", "CONFIRMED", "COMPLETED")


def invalidate_storefront_recommendation_cache(source_namespace: str | None = None) -> None:
    if source_namespace:
        STOREFRONT_REC_COOC_CACHE.invalidate_namespace(source_namespace)
        STOREFRONT_REC_RESPONSE_CACHE.invalidate_namespace(source_namespace)
    else:
        STOREFRONT_REC_COOC_CACHE.clear()
        STOREFRONT_REC_RESPONSE_CACHE.clear()


@dataclass(frozen=True)
class _BehavioralIndex:
    total_baskets: int
    item_counts: dict[str, int]
    pair_counts: dict[tuple[str, str], int]
    coview_counts: dict[tuple[str, str], int]
    max_item_count: int


def _pair_key(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a < b else (b, a)


def _load_behavioral_index(session: Session, *, source_namespace: str) -> _BehavioralIndex:
    """Build bounded TTL-cached co-purchase (POS + online orders) and session co-view index keyed by base SKU."""
    cache_key = (source_namespace, "behavioral_index_v1")
    cached = STOREFRONT_REC_COOC_CACHE.get(cache_key)
    if cached is not None:
        return cached

    item_counts: Counter[str] = Counter()
    pair_counts: Counter[tuple[str, str]] = Counter()
    total_baskets = 0

    def _consume_basket(skus: set[str]) -> None:
        nonlocal total_baskets
        if not skus:
            return
        total_baskets += 1
        ordered = sorted(skus)
        for s in ordered:
            item_counts[s] += 1
        if 2 <= len(ordered) <= 30:
            for a, b in itertools.combinations(ordered, 2):
                pair_counts[(a, b)] += 1

    # 1. Historical SalesOrder baskets (excluding ones linked to OperationalSaleOrder to avoid double count)
    linked_so_subq = (
        select(OperationalSaleOrder.linked_sales_order_id)
        .where(
            OperationalSaleOrder.source_namespace == source_namespace,
            OperationalSaleOrder.linked_sales_order_id.is_not(None),
        )
        .scalar_subquery()
    )
    so_baskets: dict[int, set[str]] = defaultdict(set)
    for oid, ext_pid in session.execute(
        select(SalesOrderItem.order_id, SalesOrderItem.product_id)
        .join(SalesOrder, SalesOrder.id == SalesOrderItem.order_id)
        .where(
            SalesOrder.source_namespace == source_namespace,
            SalesOrderItem.quantity > 0,
            ~SalesOrder.id.in_(linked_so_subq),
        )
    ).all():
        b_sku = base_sku_of(str(ext_pid))
        if b_sku:
            so_baskets[int(oid)].add(b_sku)
    for skus in so_baskets.values():
        _consume_basket(skus)

    # 2. Operational POS confirmed sales
    op_baskets: dict[int, set[str]] = defaultdict(set)
    for op_id, ext_pid in session.execute(
        select(OperationalSaleLine.operational_sale_id, OperationalSaleLine.external_product_id_snapshot)
        .join(OperationalSaleOrder, OperationalSaleOrder.id == OperationalSaleLine.operational_sale_id)
        .where(
            OperationalSaleOrder.source_namespace == source_namespace,
            OperationalSaleOrder.status == "CONFIRMED",
            OperationalSaleLine.quantity_sold > 0,
        )
    ).all():
        b_sku = base_sku_of(str(ext_pid))
        if b_sku:
            op_baskets[int(op_id)].add(b_sku)
    for skus in op_baskets.values():
        _consume_basket(skus)

    # 3. Paid / confirmed / completed Storefront Online Orders
    com_baskets: dict[int, set[str]] = defaultdict(set)
    for co_id, ext_pid in session.execute(
        select(CommerceOrderItem.order_id, Product.external_product_id)
        .join(CommerceOrder, CommerceOrder.id == CommerceOrderItem.order_id)
        .join(Product, Product.id == CommerceOrderItem.product_id)
        .where(
            CommerceOrder.source_namespace == source_namespace,
            CommerceOrder.order_status.in_(_ACTIVE_ONLINE_ORDER_STATUSES),
            CommerceOrderItem.quantity > CommerceOrderItem.returned_quantity,
        )
    ).all():
        b_sku = base_sku_of(str(ext_pid))
        if b_sku:
            com_baskets[int(co_id)].add(b_sku)
    for skus in com_baskets.values():
        _consume_basket(skus)

    # 4. Recent 90-day non-bot storefront session co-view / add-to-cart pairs
    cutoff_dt = datetime.now(timezone.utc) - timedelta(days=90)
    sess_items: dict[str, set[str]] = defaultdict(set)
    for shash, ext_pid in session.execute(
        select(CommerceFunnelEvent.session_hash, Product.external_product_id)
        .join(Product, Product.id == CommerceFunnelEvent.product_id)
        .where(
            CommerceFunnelEvent.source_namespace == source_namespace,
            CommerceFunnelEvent.is_bot_filtered.is_(False),
            CommerceFunnelEvent.event_type.in_(("PRODUCT_VIEW", "ADD_TO_CART")),
            CommerceFunnelEvent.created_at >= cutoff_dt,
        )
    ).all():
        b_sku = base_sku_of(str(ext_pid))
        if b_sku:
            sess_items[str(shash)].add(b_sku)

    coview_counts: Counter[tuple[str, str]] = Counter()
    for skus in sess_items.values():
        if 2 <= len(skus) <= 20:
            for a, b in itertools.combinations(sorted(skus), 2):
                coview_counts[(a, b)] += 1

    max_cnt = max(item_counts.values()) if item_counts else 1
    idx = _BehavioralIndex(
        total_baskets=total_baskets,
        item_counts=dict(item_counts),
        pair_counts=dict(pair_counts),
        coview_counts=dict(coview_counts),
        max_item_count=max_cnt,
    )
    STOREFRONT_REC_COOC_CACHE.set(cache_key, idx)
    return idx


def _behavioral_pair_signal(
    idx: _BehavioralIndex,
    anchor_base_sku: str,
    target_base_sku: str,
) -> tuple[float, int, float]:
    """Return `(behav_score [0..1], pair_count, smoothed_lift)` for `(anchor, target)`."""
    if anchor_base_sku == target_base_sku:
        return 0.0, 0, 1.0
    pk = _pair_key(anchor_base_sku, target_base_sku)
    pair_cnt = idx.pair_counts.get(pk, 0)
    anchor_cnt = idx.item_counts.get(anchor_base_sku, 0)
    target_cnt = idx.item_counts.get(target_base_sku, 0)

    copurchase_score = 0.0
    smoothed_lift = 1.0
    if pair_cnt >= 2 and anchor_cnt > 0 and target_cnt > 0 and idx.total_baskets > 0:
        smoothed_lift = ((pair_cnt + 0.5) * (idx.total_baskets + 10.0)) / (
            (anchor_cnt + 2.0) * (target_cnt + 2.0)
        )
        confidence = pair_cnt / max(1, anchor_cnt)
        if smoothed_lift > 1.05:
            conf_part = min(confidence / 0.25, 1.0)
            lift_part = min(max(smoothed_lift - 1.0, 0.0) / 3.0, 1.0)
            copurchase_score = min(1.0, 0.55 * conf_part + 0.45 * lift_part)

    coview_cnt = idx.coview_counts.get(pk, 0)
    coview_score = min(0.25, coview_cnt * 0.05) if coview_cnt >= 2 else 0.0

    return min(1.0, copurchase_score + coview_score), pair_cnt, smoothed_lift


@dataclass(frozen=True)
class _MerchRuleMap:
    boosts: dict[tuple[str, str], str | None]   # (anchor_base_sku, target_base_sku) -> reason_note
    blocks: set[tuple[str, str]]                # (anchor_base_sku, target_base_sku)


def _load_active_merch_rules(session: Session, *, source_namespace: str) -> _MerchRuleMap:
    rows = session.execute(
        select(
            RecommenderMerchandisingRule.rule_type,
            RecommenderMerchandisingRule.reason_note,
            RecommenderMerchandisingRule.anchor_product_id,
            RecommenderMerchandisingRule.target_product_id,
        ).where(
            RecommenderMerchandisingRule.source_namespace == source_namespace,
            RecommenderMerchandisingRule.status == "ACTIVE",
        )
    ).all()
    if not rows:
        return _MerchRuleMap(boosts={}, blocks=set())

    prod_ids = {int(r[2]) for r in rows} | {int(r[3]) for r in rows}
    sku_by_id = {
        int(pid): base_sku_of(str(ext_id))
        for pid, ext_id in session.execute(
            select(Product.id, Product.external_product_id).where(Product.id.in_(prod_ids))
        ).all()
    }
    boosts: dict[tuple[str, str], str | None] = {}
    blocks: set[tuple[str, str]] = set()
    for rtype, note, aid, tid in rows:
        a_sku = sku_by_id.get(int(aid))
        t_sku = sku_by_id.get(int(tid))
        if not a_sku or not t_sku or a_sku == t_sku:
            continue
        if rtype == "BOOST_PAIR":
            boosts[(a_sku, t_sku)] = (note or "").strip() or None
        elif rtype == "BLOCK_PAIR":
            blocks.add((a_sku, t_sku))
    return _MerchRuleMap(boosts=boosts, blocks=blocks)


def _load_published_catalog_cards(
    session: Session,
    *,
    source_namespace: str,
    location_id: str | None,
) -> tuple[list[tuple[PublicProductCard, int, datetime | None, tuple[int, int], int]], str | None]:
    """Load all published, active, priced online products using the unified Storefront catalog context."""
    rows = list(
        session.execute(
            select(Product, CommerceProductProfile, ProductCategory)
            .join(
                CommerceProductProfile,
                (CommerceProductProfile.product_id == Product.id)
                & (CommerceProductProfile.source_namespace == source_namespace),
            )
            .outerjoin(ProductCategory, ProductCategory.id == Product.category_id)
            .where(
                Product.source_namespace == source_namespace,
                Product.status == "ACTIVE",
                CommerceProductProfile.is_published_online.is_(True),
            )
            .order_by(CommerceProductProfile.display_order.asc(), Product.id.asc())
        ).all()
    )
    ctx = _build_public_cards_context(
        session,
        ns=source_namespace,
        rows=[(p, pr, c) for p, pr, c in rows],
        location_id=location_id,
        in_stock_only=False,
        defer_media=True,
    )
    selected_store = ctx["selected_store"]
    resolved_loc_id = selected_store.public_id if selected_store is not None else None
    return ctx["cards_with_meta"], resolved_loc_id


def _is_card_in_stock(card: PublicProductCard, *, has_selected_location: bool) -> bool:
    if has_selected_location:
        return bool(card.branch_is_listed and (card.branch_sellable_qty or 0) > 0)
    return bool(card.in_stock_any_branch and card.total_sellable_qty > 0)


def _brand_norm(brand: str | None) -> str:
    return normalize_vi(brand) if brand else ""


def _resolve_anchor_entry(
    entries: list[tuple[PublicProductCard, int, datetime | None, tuple[int, int], int]],
    slug_or_id: str,
) -> tuple[PublicProductCard, int, datetime | None, tuple[int, int], int] | None:
    key = (slug_or_id or "").strip()
    if not key:
        return None
    key_lower = key.lower()
    for entry in entries:
        card = entry[0]
        if (
            card.slug.lower() == key_lower
            or card.sku.lower() == key_lower
            or card.product_id.lower() == key_lower
            or (card.product_code and card.product_code.lower() == key_lower)
        ):
            return entry
    return None


def _select_with_subtype_diversity(
    scored: list[tuple[float, str, str, RecommendationSourceCode, tuple[PublicProductCard, int, datetime | None, tuple[int, int], int]]],
    *,
    limit: int,
    max_per_subtype_pass1: int = 2,
    max_per_subtype_pass2: int = 3,
) -> list[tuple[str, str, RecommendationSourceCode, tuple[PublicProductCard, int, datetime | None, tuple[int, int], int]]]:
    """Select up to `limit` distinct base SKUs while capping repeats per target sub_type for balanced routines."""
    selected: list[tuple[str, str, RecommendationSourceCode, tuple[PublicProductCard, int, datetime | None, tuple[int, int], int]]] = []
    seen_base_skus: set[str] = set()
    subtype_counts: Counter[str] = Counter()

    for cap in (max_per_subtype_pass1, max_per_subtype_pass2, limit):
        if len(selected) >= limit:
            break
        for _score, target_sub, reason_vi, src_code, entry in scored:
            if len(selected) >= limit:
                break
            b_sku = base_sku_of(entry[0].sku)
            if b_sku in seen_base_skus:
                continue
            # Merchandising pins always bypass the per-subtype diversity cap
            if src_code != "MERCHANDISING_PIN" and subtype_counts[target_sub] >= cap:
                continue
            seen_base_skus.add(b_sku)
            subtype_counts[target_sub] += 1
            selected.append((target_sub, reason_vi, src_code, entry))
    return selected


def _hydrate_recommended_cards(
    session: Session,
    *,
    source_namespace: str,
    selected: list[tuple[str, str, RecommendationSourceCode, tuple[PublicProductCard, int, datetime | None, tuple[int, int], int]]],
    group_vi_by_pid: dict[int, str],
) -> list[PublicRecommendedProductCard]:
    if not selected:
        return []
    raw_entries = [item[3] for item in selected]
    hydrated_cards = _hydrate_slice_photos(session, ns=source_namespace, sliced_entries=raw_entries)
    out: list[PublicRecommendedProductCard] = []
    for (target_sub, reason_vi, src_code, entry), hydrated in zip(selected, hydrated_cards, strict=True):
        pid = entry[4]
        out.append(
            PublicRecommendedProductCard(
                **hydrated.model_dump(),
                recommendation_reason_vi=reason_vi,
                recommendation_source=src_code,
                sub_type_label_vi=group_vi_by_pid.get(pid),
            )
        )
    return out


def get_product_recommendations(
    session: Session,
    *,
    settings: Settings,
    slug_or_id: str,
    location_id: str | None = None,
    cross_sell_limit: int = 8,
    similar_limit: int = 8,
) -> PublicProductRecommendationsResponse:
    """Compute Complementary (Cross-Sell) and Similar (Substitute) recommendations for a Storefront PDP."""
    ns = resolve_sales_source_profile(settings).source_namespace
    safe_cross = max(1, min(12, int(cross_sell_limit)))
    safe_sim = max(1, min(12, int(similar_limit)))
    loc_key = (location_id or "").strip() or None
    slug_key = (slug_or_id or "").strip()

    cache_key = (ns, "pdp_rec", slug_key.lower(), loc_key, safe_cross, safe_sim)
    cached = STOREFRONT_REC_RESPONSE_CACHE.get(cache_key)
    if cached is not None:
        return cached

    entries, resolved_loc_id = _load_published_catalog_cards(
        session, source_namespace=ns, location_id=loc_key
    )
    anchor_entry = _resolve_anchor_entry(entries, slug_key)
    if anchor_entry is None:
        raise AppServiceError(404, "PRODUCT_NOT_FOUND", "Không tìm thấy sản phẩm để đề xuất.")

    anchor_card = anchor_entry[0]
    anchor_base_sku = base_sku_of(anchor_card.sku)
    anchor_sub_type, anchor_need_group = classify_product_sub_type(
        anchor_card.product_name, anchor_card.category
    )
    anchor_brand = _brand_norm(anchor_card.brand_name)
    anchor_price = max(1, int(anchor_card.selling_price_vnd or 1))

    behav_idx = _load_behavioral_index(session, source_namespace=ns)
    merch_rules = _load_active_merch_rules(session, source_namespace=ns)

    # Pre-classify all published entries once
    subtype_by_pid: dict[int, str] = {}
    group_vi_by_pid: dict[int, str] = {}
    for entry in entries:
        c = entry[0]
        st, grp = classify_product_sub_type(c.product_name, c.category)
        subtype_by_pid[entry[4]] = st
        group_vi_by_pid[entry[4]] = grp

    need_links = {
        link.target_sub_type: link
        for link in get_complementary_links(anchor_sub_type)
    }

    has_selected_loc = resolved_loc_id is not None
    comp_candidates: list[
        tuple[float, str, str, RecommendationSourceCode, tuple[PublicProductCard, int, datetime | None, tuple[int, int], int]]
    ] = []
    sim_candidates: list[
        tuple[float, str, str, RecommendationSourceCode, tuple[PublicProductCard, int, datetime | None, tuple[int, int], int]]
    ] = []

    for entry in entries:
        cand_card = entry[0]
        cand_pid = entry[4]
        cand_base_sku = base_sku_of(cand_card.sku)
        if cand_base_sku == anchor_base_sku:
            continue
        if (anchor_base_sku, cand_base_sku) in merch_rules.blocks:
            continue
        if not _is_card_in_stock(cand_card, has_selected_location=has_selected_loc):
            continue

        cand_sub = subtype_by_pid[cand_pid]
        cand_brand = _brand_norm(cand_card.brand_name)
        cand_price = max(1, int(cand_card.selling_price_vnd or 1))
        pop_norm = (
            behav_idx.item_counts.get(cand_base_sku, 0) / max(1, behav_idx.max_item_count)
        )
        promo_bonus = 1.0 if (cand_card.promo_discount_pct or 0) > 0 else 0.0
        behav_score, pair_cnt, _lift = _behavioral_pair_signal(behav_idx, anchor_base_sku, cand_base_sku)

        # --- Branch A: Merchandising BOOST_PAIR or Need-State / Behavioral Complementary ---
        is_pinned = (anchor_base_sku, cand_base_sku) in merch_rules.boosts
        if is_pair_safety_allowed(anchor_sub_type, cand_sub):
            link = need_links.get(cand_sub)
            allow_same_sub_comp = (anchor_sub_type == "STATIONERY_STUDY" and cand_sub == "STATIONERY_STUDY")
            if is_pinned:
                pin_note = merch_rules.boosts[(anchor_base_sku, cand_base_sku)]
                reason_vi = pin_note or (link.reason_vi if link else "Gợi ý mua kèm được cửa hàng tuyển chọn")
                score = 10.0 + (link.weight if link else 0.5) + behav_score
                comp_candidates.append((score, cand_sub, reason_vi, "MERCHANDISING_PIN", entry))
            elif (cand_sub != anchor_sub_type or allow_same_sub_comp) and (
                link is not None or behav_score >= 0.22
            ):
                need_w = link.weight if link is not None else 0.0
                same_brand_bonus = (
                    1.0
                    if (anchor_brand and cand_brand and anchor_brand == cand_brand and link is not None)
                    else 0.0
                )
                # Gentle realism penalty if accessory is > 8x anchor price
                price_ratio = cand_price / anchor_price
                price_realism = 0.0 if price_ratio > 8.0 else 0.04
                score = (
                    0.66 * need_w
                    + 0.24 * behav_score
                    + 0.06 * same_brand_bonus
                    + 0.04 * pop_norm
                    + 0.03 * promo_bonus
                    + price_realism
                )
                if link is not None and behav_score >= 0.22 and pair_cnt >= 2:
                    src_code: RecommendationSourceCode = "HYBRID_CO_PURCHASE"
                    reason_vi = link.reason_vi
                elif link is not None:
                    src_code = "NEED_STATE_COMPLEMENT"
                    reason_vi = link.reason_vi
                else:
                    src_code = "HYBRID_CO_PURCHASE"
                    reason_vi = "Khách hàng thường mua kèm sản phẩm này"
                comp_candidates.append((score, cand_sub, reason_vi, src_code, entry))

        # --- Branch B: Similar / Substitute (STRICTLY same functional sub_type) ---
        if cand_sub == anchor_sub_type:
            price_diff_ratio = abs(cand_price - anchor_price) / max(anchor_price, cand_price, 1)
            price_closeness = max(0.0, 1.0 - price_diff_ratio)
            diff_brand_bonus = 0.16 if (anchor_brand and cand_brand and anchor_brand != cand_brand) else 0.0
            sim_score = (
                0.55 * price_closeness
                + diff_brand_bonus
                + 0.18 * pop_norm
                + 0.08 * promo_bonus
                + (0.04 if cand_card.is_featured else 0.0)
            )
            sim_reason = f"Cùng nhóm {anchor_need_group.lower()} để bạn dễ so sánh"
            sim_candidates.append((sim_score, cand_sub, sim_reason, "SIMILAR_SUBTYPE", entry))

    comp_candidates.sort(
        key=lambda x: (
            -round(x[0], 4),
            1 if "-V" in x[4][0].sku else 0,
            x[4][0].selling_price_vnd,
            x[4][0].product_name,
        )
    )
    selected_comp = _select_with_subtype_diversity(comp_candidates, limit=safe_cross)
    comp_base_skus = {base_sku_of(item[3][0].sku) for item in selected_comp}

    # Filter similar items to remain strictly disjoint from complementary items AND deduplicated per base SKU
    # Prefer base (non -Vxx) product cards over pack variants when both exist
    sim_filtered_raw = [
        item for item in sim_candidates if base_sku_of(item[4][0].sku) not in comp_base_skus
    ]
    sim_filtered_raw.sort(
        key=lambda x: (
            1 if "-V" in x[4][0].sku else 0,
            -x[0],
            x[4][0].selling_price_vnd,
            x[4][0].product_name,
        )
    )
    sim_filtered: list[
        tuple[float, str, str, RecommendationSourceCode, tuple[PublicProductCard, int, datetime | None, tuple[int, int], int]]
    ] = []
    seen_sim_base: set[str] = set()
    for item in sim_filtered_raw:
        b_sku = base_sku_of(item[4][0].sku)
        if b_sku in seen_sim_base:
            continue
        seen_sim_base.add(b_sku)
        sim_filtered.append(item)
    sim_filtered.sort(key=lambda x: (-x[0], x[4][0].selling_price_vnd, x[4][0].product_name))

    # Graceful fallback ONLY for singleton sub-types (0 true same-subtype peers): prefer same need_group_vi first
    if len(sim_filtered) == 0 and anchor_card.category:
        seen_sim = comp_base_skus | {anchor_base_sku}
        fallback_pool: list[tuple[int, int, str, tuple[PublicProductCard, int, datetime | None, tuple[int, int], int]]] = []
        for entry in entries:
            c = entry[0]
            b_sku = base_sku_of(c.sku)
            if b_sku in seen_sim or (anchor_base_sku, b_sku) in merch_rules.blocks:
                continue
            if c.category != anchor_card.category:
                continue
            if not _is_card_in_stock(c, has_selected_location=has_selected_loc):
                continue
            cand_sub = subtype_by_pid[entry[4]]
            if not is_pair_safety_allowed(anchor_sub_type, cand_sub):
                continue
            same_grp = 0 if group_vi_by_pid.get(entry[4]) == anchor_need_group else 1
            price_gap = abs(int(c.selling_price_vnd or 0) - anchor_price)
            fallback_pool.append((same_grp, price_gap, cand_sub, entry))
        fallback_pool.sort(key=lambda x: (x[0], x[1], x[3][0].product_name))
        for _grp_rank, _pgap, cand_sub, entry in fallback_pool[: min(4, safe_sim)]:
            seen_sim.add(base_sku_of(entry[0].sku))
            sim_filtered.append(
                (
                    0.15,
                    cand_sub,
                    f"Cùng danh mục {anchor_card.category}",
                    "SIMILAR_SUBTYPE",
                    entry,
                )
            )

    selected_sim = [
        (sub, rsn, src, entry)
        for _sc, sub, rsn, src, entry in sim_filtered[:safe_sim]
    ]

    comp_cards = _hydrate_recommended_cards(
        session,
        source_namespace=ns,
        selected=selected_comp,
        group_vi_by_pid=group_vi_by_pid,
    )
    sim_cards = _hydrate_recommended_cards(
        session,
        source_namespace=ns,
        selected=selected_sim,
        group_vi_by_pid=group_vi_by_pid,
    )

    resp = PublicProductRecommendationsResponse(
        anchor_sku=anchor_card.sku,
        anchor_slug=anchor_card.slug,
        anchor_product_name=anchor_card.product_name,
        anchor_sub_type=anchor_sub_type,
        anchor_need_group_vi=anchor_need_group,
        location_id=resolved_loc_id,
        complementary_items=comp_cards,
        similar_items=sim_cards,
        engine_version=ENGINE_VERSION,
    )
    STOREFRONT_REC_RESPONSE_CACHE.set(cache_key, resp)
    return resp


def get_cart_recommendations(
    session: Session,
    *,
    settings: Settings,
    product_skus: list[str],
    location_id: str | None = None,
    limit: int = 8,
    max_price_vnd: int | None = None,
) -> PublicCartRecommendationsResponse:
    """Aggregate complementary recommendations across all items currently in the shopper's cart.

    When `max_price_vnd` is provided (e.g., threshold top-up drawer), prioritizes complementary in-stock
    candidates priced <= `max_price_vnd * 1.25` closest to the target top-up gap.
    """
    ns = resolve_sales_source_profile(settings).source_namespace
    safe_limit = max(1, min(12, int(limit)))
    loc_key = (location_id or "").strip() or None
    cleaned_skus = [s.strip() for s in product_skus if s and s.strip()][:30]
    if not cleaned_skus:
        return PublicCartRecommendationsResponse(
            anchor_skus=[],
            location_id=loc_key,
            items=[],
            engine_version=ENGINE_VERSION,
        )

    entries, resolved_loc_id = _load_published_catalog_cards(
        session, source_namespace=ns, location_id=loc_key
    )
    behav_idx = _load_behavioral_index(session, source_namespace=ns)
    merch_rules = _load_active_merch_rules(session, source_namespace=ns)

    entry_by_base_sku: dict[str, tuple[PublicProductCard, int, datetime | None, tuple[int, int], int]] = {}
    subtype_by_pid: dict[int, str] = {}
    group_vi_by_pid: dict[int, str] = {}
    for entry in entries:
        c = entry[0]
        b_sku = base_sku_of(c.sku)
        entry_by_base_sku.setdefault(b_sku, entry)
        st, grp = classify_product_sub_type(c.product_name, c.category)
        subtype_by_pid[entry[4]] = st
        group_vi_by_pid[entry[4]] = grp

    anchor_entries: list[tuple[PublicProductCard, int, datetime | None, tuple[int, int], int]] = []
    cart_base_skus: set[str] = set()
    cart_sub_types: set[str] = set()
    for raw_sku in cleaned_skus:
        b_sku = base_sku_of(raw_sku)
        cart_base_skus.add(b_sku)
        matched = entry_by_base_sku.get(b_sku) or _resolve_anchor_entry(entries, raw_sku)
        if matched is not None:
            anchor_entries.append(matched)
            cart_base_skus.add(base_sku_of(matched[0].sku))
            cart_sub_types.add(subtype_by_pid[matched[4]])

    if not anchor_entries:
        return PublicCartRecommendationsResponse(
            anchor_skus=cleaned_skus,
            location_id=resolved_loc_id,
            items=[],
            engine_version=ENGINE_VERSION,
        )

    has_selected_loc = resolved_loc_id is not None
    # Collect aggregated scores for each candidate across every anchor in the cart
    agg: dict[str, dict[str, Any]] = {}
    blocked_targets: set[str] = set()
    for a_entry in anchor_entries:
        a_base = base_sku_of(a_entry[0].sku)
        for pair_a, pair_t in merch_rules.blocks:
            if pair_a == a_base:
                blocked_targets.add(pair_t)

    anchor_subtypes_list = [subtype_by_pid[ae[4]] for ae in anchor_entries]

    for entry in entries:
        cand_card = entry[0]
        cand_pid = entry[4]
        cand_base = base_sku_of(cand_card.sku)
        if cand_base in cart_base_skus or cand_base in blocked_targets:
            continue
        if not _is_card_in_stock(cand_card, has_selected_location=has_selected_loc):
            continue

        cand_sub = subtype_by_pid[cand_pid]
        # Safety: if ANY item in cart is youth/baby/health safe, forbid 18+ alcohol across entire cart shelf
        if any(not is_pair_safety_allowed(a_st, cand_sub) for a_st in anchor_subtypes_list):
            continue

        cand_brand = _brand_norm(cand_card.brand_name)
        pop_norm = behav_idx.item_counts.get(cand_base, 0) / max(1, behav_idx.max_item_count)
        promo_bonus = 1.0 if (cand_card.promo_discount_pct or 0) > 0 else 0.0

        best_anchor_score = 0.0
        total_support_bonus = 0.0
        best_reason = ""
        best_source: RecommendationSourceCode = "NEED_STATE_COMPLEMENT"

        for a_entry in anchor_entries:
            a_card = a_entry[0]
            a_base = base_sku_of(a_card.sku)
            a_sub = subtype_by_pid[a_entry[4]]
            a_brand = _brand_norm(a_card.brand_name)
            links_map = {lk.target_sub_type: lk for lk in get_complementary_links(a_sub)}
            link = links_map.get(cand_sub)
            behav_score, pair_cnt, _lift = _behavioral_pair_signal(behav_idx, a_base, cand_base)

            is_pinned = (a_base, cand_base) in merch_rules.boosts
            if is_pinned:
                pin_note = merch_rules.boosts[(a_base, cand_base)]
                s = 10.0 + (link.weight if link else 0.5) + behav_score
                if s > best_anchor_score:
                    best_anchor_score = s
                    best_reason = pin_note or (link.reason_vi if link else "Gợi ý mua kèm được cửa hàng tuyển chọn")
                    best_source = "MERCHANDISING_PIN"
                continue

            if cand_sub == a_sub and a_sub != "STATIONERY_STUDY":
                continue
            if link is None and behav_score < 0.22:
                continue

            need_w = link.weight if link is not None else 0.0
            same_brand_bonus = (
                1.0 if (a_brand and cand_brand and a_brand == cand_brand and link is not None) else 0.0
            )
            s = 0.66 * need_w + 0.24 * behav_score + 0.06 * same_brand_bonus + 0.04 * pop_norm + 0.03 * promo_bonus
            # Deprioritize a sub-type that the shopper ALREADY put in their cart (prioritize missing routine steps!)
            if cand_sub in cart_sub_types:
                s *= 0.35

            if s > best_anchor_score:
                best_anchor_score = s
                if link is not None and behav_score >= 0.22 and pair_cnt >= 2:
                    best_source = "HYBRID_CO_PURCHASE"
                    best_reason = link.reason_vi
                elif link is not None:
                    best_source = "NEED_STATE_COMPLEMENT"
                    best_reason = link.reason_vi
                else:
                    best_source = "HYBRID_CO_PURCHASE"
                    best_reason = "Khách hàng thường mua kèm cùng giỏ hàng này"
            else:
                # Secondary cart anchor also supports this item -> small multi-anchor reinforcement
                total_support_bonus += 0.12 * s

        if best_anchor_score <= 0:
            continue

        final_score = best_anchor_score + min(0.35, total_support_bonus)
        prev = agg.get(cand_base)
        if prev is None or final_score > prev["score"] or (
            abs(final_score - prev["score"]) < 1e-6 and "-V" in prev["entry"][0].sku and "-V" not in cand_card.sku
        ):
            agg[cand_base] = {
                "score": final_score,
                "sub_type": cand_sub,
                "reason_vi": best_reason,
                "source": best_source,
                "entry": entry,
            }

    scored_list: list[
        tuple[float, str, str, RecommendationSourceCode, tuple[PublicProductCard, int, datetime | None, tuple[int, int], int]]
    ] = [
        (v["score"], v["sub_type"], v["reason_vi"], v["source"], v["entry"])
        for v in agg.values()
    ]
    if max_price_vnd is not None and max_price_vnd > 0:
        budget_ceiling = int(max_price_vnd * 1.25)
        within_budget = [row for row in scored_list if 0 < row[4][0].selling_price_vnd <= budget_ceiling]
        over_budget = [row for row in scored_list if row[4][0].selling_price_vnd > budget_ceiling]
        within_budget.sort(
            key=lambda x: (
                abs(x[4][0].selling_price_vnd - max_price_vnd),
                -x[0],
                x[4][0].product_name,
            )
        )
        over_budget.sort(key=lambda x: (x[4][0].selling_price_vnd, -x[0], x[4][0].product_name))

        # If complementary items within budget are fewer than safe_limit, supplement with safe everyday top-ups near gap
        selected_pool = list(within_budget)
        if len(selected_pool) < safe_limit:
            used_bases = {base_sku_of(r[4][0].sku) for r in selected_pool} | cart_base_skus | blocked_targets
            extra_budget: list[
                tuple[int, float, str, str, RecommendationSourceCode, tuple[PublicProductCard, int, datetime | None, tuple[int, int], int]]
            ] = []
            for entry in entries:
                c = entry[0]
                c_base = base_sku_of(c.sku)
                if c_base in used_bases or c.selling_price_vnd <= 0:
                    continue
                if c.selling_price_vnd > budget_ceiling:
                    continue
                if not _is_card_in_stock(c, has_selected_location=has_selected_loc):
                    continue
                c_sub = subtype_by_pid[entry[4]]
                if any(not is_pair_safety_allowed(a_st, c_sub) for a_st in anchor_subtypes_list):
                    continue
                used_bases.add(c_base)
                pop_norm = behav_idx.item_counts.get(c_base, 0) / max(1, behav_idx.max_item_count)
                extra_budget.append(
                    (
                        abs(c.selling_price_vnd - max_price_vnd),
                        -pop_norm,
                        c_sub,
                        "Món thiết yếu vừa tầm để bù đơn nhận ưu đãi",
                        "POPULAR_FALLBACK",
                        entry,
                    )
                )
            extra_budget.sort(key=lambda x: (x[0], x[1], x[5][0].product_name))
            for _diff, _neg_pop, c_sub, rsn, src, entry in extra_budget[: safe_limit * 2]:
                selected_pool.append((0.2, c_sub, rsn, src, entry))

        scored_list = selected_pool + over_budget
    else:
        scored_list.sort(key=lambda x: (-x[0], x[4][0].selling_price_vnd, x[4][0].product_name))

    selected = _select_with_subtype_diversity(scored_list, limit=safe_limit)
    cards = _hydrate_recommended_cards(
        session,
        source_namespace=ns,
        selected=selected,
        group_vi_by_pid=group_vi_by_pid,
    )
    return PublicCartRecommendationsResponse(
        anchor_skus=[ae[0].sku for ae in anchor_entries],
        location_id=resolved_loc_id,
        items=cards,
        engine_version=ENGINE_VERSION,
    )
