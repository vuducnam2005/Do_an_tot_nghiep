"""Single shared Decimal Pricing Engine for Retail, Website Admin, Storefront, Checkout & Reports.

All money math uses exact Decimal with ROUND_HALF_UP integer VND rounding.
Never uses floating-point arithmetic for prices, discounts, savings, or totals.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppServiceError
from app.modules.products.models import Product, ProductVariant
from app.modules.products.pricing import ONLINE_CHANNEL, PriceBook, ResolvedPrice
from app.modules.marketing.models import (
    MarketingCampaign,
    MarketingCampaignLocation,
    MarketingCampaignTarget,
    MarketingCoupon,
)

VIETNAM_TZ = timezone(timedelta(hours=7))

ONLINE_SALE_CHANNELS: tuple[str, ...] = (
    "ONLINE_STOREFRONT",
    "OMNICHANNEL",
    "IN_STORE_SIGNAGE",
    "MEMBER_LOOKUP_MANUAL",
)

MAX_ALLOWED_DISCOUNT_PCT = Decimal("100")


def round_vnd(val: Decimal) -> Decimal:
    """Round any Decimal VND amount deterministically to integer VND (ROUND_HALF_UP)."""
    return val.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def compute_percent_discount_vnd(
    original_price_vnd: Decimal,
    discount_percent: Decimal,
    *,
    max_discount_amount_vnd: Decimal | None = None,
) -> tuple[Decimal, Decimal]:
    """Compute exact (discount_amount_vnd, sale_price_vnd) for a percentage discount.

    Formula:
        discount_amount = round_vnd(original_price * discount_percent / 100)
        sale_price = original_price - discount_amount
    """
    orig = round_vnd(Decimal(original_price_vnd))
    pct = Decimal(discount_percent)
    if orig < 0:
        raise AppServiceError(422, "INVALID_ORIGINAL_PRICE", "Giá gốc không được âm.")
    if pct < 0 or pct > MAX_ALLOWED_DISCOUNT_PCT:
        raise AppServiceError(
            422,
            "INVALID_DISCOUNT_PERCENT",
            "Phần trăm giảm giá phải nằm trong khoảng từ 0% đến 100%.",
        )
    if orig == 0 or pct == 0:
        return Decimal("0"), orig
    disc = round_vnd(orig * pct / Decimal("100"))
    if max_discount_amount_vnd is not None:
        cap = max(Decimal("0"), round_vnd(Decimal(max_discount_amount_vnd)))
        disc = min(disc, cap)
    disc = max(Decimal("0"), min(disc, orig))
    sale_price = max(Decimal("0"), orig - disc)
    return disc, sale_price


def compute_fixed_discount_vnd(
    original_price_vnd: Decimal,
    fixed_amount_vnd: Decimal,
    *,
    max_discount_amount_vnd: Decimal | None = None,
) -> tuple[Decimal, Decimal]:
    """Compute exact (discount_amount_vnd, sale_price_vnd) for a fixed VND discount."""
    orig = round_vnd(Decimal(original_price_vnd))
    amt = Decimal(fixed_amount_vnd)
    if orig < 0:
        raise AppServiceError(422, "INVALID_ORIGINAL_PRICE", "Giá gốc không được âm.")
    if amt < 0:
        raise AppServiceError(422, "INVALID_DISCOUNT_AMOUNT", "Số tiền giảm không được âm.")
    if orig == 0 or amt == 0:
        return Decimal("0"), orig
    disc = round_vnd(amt)
    if max_discount_amount_vnd is not None:
        cap = max(Decimal("0"), round_vnd(Decimal(max_discount_amount_vnd)))
        disc = min(disc, cap)
    disc = max(Decimal("0"), min(disc, orig))
    sale_price = max(Decimal("0"), orig - disc)
    return disc, sale_price


@dataclass(frozen=True)
class LoadedCampaign:
    campaign: MarketingCampaign
    allowed_location_ids: frozenset[int]
    targets: tuple[MarketingCampaignTarget, ...]


@dataclass(frozen=True)
class ProductPricingResolution:
    original_price_vnd: int
    sale_price_vnd: int
    discount_amount_vnd: int
    discount_percent: Decimal
    promo_discount_pct: int | None
    applied_campaign_id: int | None = None
    applied_campaign_public_id: str | None = None
    applied_campaign_code: str | None = None
    active_promo_label: str | None = None
    promo_ends_at: datetime | None = None
    applied_campaign_ids: tuple[int, ...] = ()
    superseded_campaign_codes: tuple[str, ...] = ()
    conflict_notes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def is_discounted(self) -> bool:
        return self.discount_amount_vnd > 0 and self.sale_price_vnd < self.original_price_vnd


def campaign_ends_at_vn(end_date: date) -> datetime:
    """Return end-of-day Vietnam timezone timestamp (23:59:59+07:00) for a campaign end_date."""
    return datetime.combine(end_date, time(23, 59, 59), tzinfo=VIETNAM_TZ)


def load_active_sale_campaigns(
    session: Session,
    *,
    source_namespace: str,
    location_db_id: int | None = None,
    as_of_date: date | None = None,
) -> list[LoadedCampaign]:
    """Load strictly valid active discount campaigns ordered by priority_rank asc, id asc."""
    today_vn = as_of_date or datetime.now(timezone.utc).astimezone(VIETNAM_TZ).date()
    coupon_camp_subq = (
        select(MarketingCoupon.campaign_id)
        .where(MarketingCoupon.source_namespace == source_namespace)
        .distinct()
    )
    campaigns = list(
        session.scalars(
            select(MarketingCampaign)
            .where(
                MarketingCampaign.source_namespace == source_namespace,
                MarketingCampaign.status == "ACTIVE",
                MarketingCampaign.start_date <= today_vn,
                MarketingCampaign.end_date >= today_vn,
                MarketingCampaign.campaign_type.in_(("PERCENT_DISCOUNT", "FIXED_AMOUNT_DISCOUNT")),
                MarketingCampaign.exposure_channel.in_(ONLINE_SALE_CHANNELS),
                MarketingCampaign.min_order_subtotal_vnd <= Decimal("0"),
                ~MarketingCampaign.id.in_(coupon_camp_subq),
            )
            .order_by(MarketingCampaign.priority_rank.asc(), MarketingCampaign.id.asc())
        ).all()
    )
    if not campaigns:
        return []

    camp_ids = [int(c.id) for c in campaigns]
    loc_map: dict[int, set[int]] = {}
    for cl in session.scalars(
        select(MarketingCampaignLocation).where(MarketingCampaignLocation.campaign_id.in_(camp_ids))
    ):
        loc_map.setdefault(int(cl.campaign_id), set()).add(int(cl.location_id))

    tgt_map: dict[int, list[MarketingCampaignTarget]] = {}
    for tg in session.scalars(
        select(MarketingCampaignTarget).where(MarketingCampaignTarget.campaign_id.in_(camp_ids))
    ):
        tgt_map.setdefault(int(tg.campaign_id), []).append(tg)

    loaded: list[LoadedCampaign] = []
    for camp in campaigns:
        if camp.usage_limit_total is not None and int(camp.redeemed_orders_count) >= int(camp.usage_limit_total):
            continue
        allowed_locs = frozenset(loc_map.get(int(camp.id), set()))
        if location_db_id is not None and camp.location_scope_mode == "SELECTED_LOCATIONS":
            if location_db_id not in allowed_locs:
                continue
        loaded.append(
            LoadedCampaign(
                campaign=camp,
                allowed_location_ids=allowed_locs,
                targets=tuple(tgt_map.get(int(camp.id), ())),
            )
        )
    return loaded


def campaign_matches_product(
    loaded: LoadedCampaign,
    *,
    product_id: int,
    category_name: str | None,
) -> tuple[bool, Decimal | None]:
    """Check whether a campaign applies to (product_id, category_name); return (matched, override_discount_value)."""
    camp = loaded.campaign
    if camp.target_scope_mode == "ALL_CATALOG":
        return True, None
    if camp.target_scope_mode == "PRODUCT":
        for tg in loaded.targets:
            if tg.target_type == "PRODUCT" and tg.product_id == product_id:
                return True, tg.override_discount_value
        return False, None
    if camp.target_scope_mode == "CATEGORY" and category_name:
        cat_norm = category_name.strip().lower()
        for tg in loaded.targets:
            if tg.target_type == "CATEGORY" and (tg.category_name or "").strip().lower() == cat_norm:
                return True, tg.override_discount_value
    return False, None


def compute_single_campaign_discount(
    *,
    original_price_vnd: Decimal,
    campaign: MarketingCampaign,
    override_value: Decimal | None = None,
) -> tuple[Decimal, Decimal]:
    """Evaluate a single campaign on an original price using strict Decimal VND math."""
    raw_val = Decimal(str(override_value if override_value is not None else campaign.discount_value))
    cap = Decimal(str(campaign.max_discount_amount_vnd)) if campaign.max_discount_amount_vnd is not None else None
    if campaign.campaign_type == "PERCENT_DISCOUNT":
        if raw_val <= 0 or raw_val > MAX_ALLOWED_DISCOUNT_PCT:
            return Decimal("0"), round_vnd(original_price_vnd)
        return compute_percent_discount_vnd(original_price_vnd, raw_val, max_discount_amount_vnd=cap)
    if campaign.campaign_type == "FIXED_AMOUNT_DISCOUNT":
        if raw_val <= 0:
            return Decimal("0"), round_vnd(original_price_vnd)
        return compute_fixed_discount_vnd(original_price_vnd, raw_val, max_discount_amount_vnd=cap)
    return Decimal("0"), round_vnd(original_price_vnd)


def resolve_product_pricing(
    *,
    product_id: int,
    category_name: str | None,
    original_price_vnd: int | Decimal,
    active_campaigns: Iterable[LoadedCampaign],
) -> ProductPricingResolution:
    """Resolve effective product price across all eligible active campaigns without accidental double-stacking.

    Precedence rules (deterministic, ordered by priority_rank asc, id asc):
    1. EXCLUSIVE_NO_STACK on highest-priority eligible campaign wins exclusively.
    2. STACKABLE_CAPPED stacks ONLY with other STACKABLE_CAPPED campaigns up to min(max_stack_discount_pct)%.
    3. BEST_DISCOUNT_WINS picks the single campaign with the largest VND discount (tie-break: priority_rank asc, id asc).
    """
    orig_dec = max(Decimal("0"), round_vnd(Decimal(original_price_vnd)))
    orig_int = int(orig_dec)
    if orig_int <= 0:
        return ProductPricingResolution(
            original_price_vnd=orig_int,
            sale_price_vnd=orig_int,
            discount_amount_vnd=0,
            discount_percent=Decimal("0"),
            promo_discount_pct=None,
        )

    candidates: list[tuple[LoadedCampaign, Decimal, Decimal]] = []
    for lc in active_campaigns:
        matched, override_val = campaign_matches_product(
            lc, product_id=product_id, category_name=category_name
        )
        if not matched:
            continue
        disc_dec, sale_dec = compute_single_campaign_discount(
            original_price_vnd=orig_dec,
            campaign=lc.campaign,
            override_value=override_val,
        )
        if disc_dec > 0:
            candidates.append((lc, disc_dec, sale_dec))

    if not candidates:
        return ProductPricingResolution(
            original_price_vnd=orig_int,
            sale_price_vnd=orig_int,
            discount_amount_vnd=0,
            discount_percent=Decimal("0"),
            promo_discount_pct=None,
        )

    # Sort deterministically by priority_rank asc, id asc
    candidates.sort(key=lambda item: (int(item[0].campaign.priority_rank), int(item[0].campaign.id)))

    # Rule 1: Highest-priority EXCLUSIVE_NO_STACK wins exclusively
    first_lc, first_disc, first_sale = candidates[0]
    if first_lc.campaign.conflict_policy == "EXCLUSIVE_NO_STACK":
        superseded = tuple(lc.campaign.campaign_code for lc, _, _ in candidates[1:])
        return _build_resolution(
            orig_dec=orig_dec,
            disc_dec=first_disc,
            sale_dec=first_sale,
            primary=first_lc.campaign,
            applied_ids=(int(first_lc.campaign.id),),
            superseded=superseded,
        )

    # Rule 2: Evaluate best single non-stacking candidate vs stackable group (never stack non-stackable!)
    best_single = max(
        candidates,
        key=lambda item: (item[1], -int(item[0].campaign.priority_rank), -int(item[0].campaign.id)),
    )
    stackables = [c for c in candidates if c[0].campaign.conflict_policy == "STACKABLE_CAPPED"]
    if len(stackables) >= 2:
        cap_pct = min(Decimal(str(c[0].campaign.max_stack_discount_pct)) for c in stackables)
        cap_vnd = round_vnd(orig_dec * cap_pct / Decimal("100"))
        stacked_disc = min(orig_dec, cap_vnd, sum((c[1] for c in stackables), Decimal("0")))
        if stacked_disc > best_single[1]:
            stacked_sale = max(Decimal("0"), orig_dec - stacked_disc)
            primary = stackables[0][0].campaign
            applied_ids = tuple(int(c[0].campaign.id) for c in stackables)
            superseded = tuple(
                lc.campaign.campaign_code
                for lc, _, _ in candidates
                if int(lc.campaign.id) not in applied_ids
            )
            return _build_resolution(
                orig_dec=orig_dec,
                disc_dec=stacked_disc,
                sale_dec=stacked_sale,
                primary=primary,
                applied_ids=applied_ids,
                superseded=superseded,
            )

    win_lc, win_disc, win_sale = best_single
    superseded = tuple(
        lc.campaign.campaign_code for lc, _, _ in candidates if int(lc.campaign.id) != int(win_lc.campaign.id)
    )
    return _build_resolution(
        orig_dec=orig_dec,
        disc_dec=win_disc,
        sale_dec=win_sale,
        primary=win_lc.campaign,
        applied_ids=(int(win_lc.campaign.id),),
        superseded=superseded,
    )


@dataclass(frozen=True)
class OnlinePrice:
    listed: ResolvedPrice
    pricing: ProductPricingResolution


def resolve_online_price(
    book: PriceBook,
    *,
    product: Product,
    variant: ProductVariant | None,
    category_name: str | None,
    location_db_id: int | None,
    active_campaigns: Iterable[LoadedCampaign],
) -> OnlinePrice | None:
    """List price of this exact pack, then item promotions. None when the pack has no price in VND."""
    listed = book.resolve(product, variant, location_db_id=location_db_id, channel=ONLINE_CHANNEL)
    if listed.amount is None or listed.currency != "VND":
        return None
    return OnlinePrice(
        listed=listed,
        pricing=resolve_product_pricing(
            product_id=int(product.id),
            category_name=category_name,
            original_price_vnd=listed.amount,
            # Campaigns with a minimum order value are coupons for the whole order, not item prices.
            active_campaigns=[lc for lc in active_campaigns if int(lc.campaign.min_order_subtotal_vnd or 0) <= 0],
        ),
    )


def _build_resolution(
    *,
    orig_dec: Decimal,
    disc_dec: Decimal,
    sale_dec: Decimal,
    primary: MarketingCampaign,
    applied_ids: tuple[int, ...],
    superseded: tuple[str, ...],
) -> ProductPricingResolution:
    orig_int = int(orig_dec)
    disc_int = int(max(Decimal("0"), min(disc_dec, orig_dec)))
    sale_int = max(0, orig_int - disc_int)
    if disc_int <= 0 or orig_int <= 0:
        return ProductPricingResolution(
            original_price_vnd=orig_int,
            sale_price_vnd=orig_int,
            discount_amount_vnd=0,
            discount_percent=Decimal("0"),
            promo_discount_pct=None,
        )
    exact_pct = (Decimal(disc_int) * Decimal("100") / Decimal(orig_int)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    pct_int = int(round_vnd(exact_pct))
    pct_int = max(1, min(100, pct_int))
    label = (primary.banner_badge_text or "").strip() or primary.campaign_name[:48]
    return ProductPricingResolution(
        original_price_vnd=orig_int,
        sale_price_vnd=sale_int,
        discount_amount_vnd=disc_int,
        discount_percent=exact_pct,
        promo_discount_pct=pct_int,
        applied_campaign_id=int(primary.id),
        applied_campaign_public_id=primary.public_id,
        applied_campaign_code=primary.campaign_code,
        active_promo_label=label,
        promo_ends_at=campaign_ends_at_vn(primary.end_date),
        applied_campaign_ids=applied_ids,
        superseded_campaign_codes=superseded,
    )
