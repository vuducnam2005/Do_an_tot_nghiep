"""Cart, server-side pricing/coupon calculation, single-store checkout & atomic reservation creation."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import secrets
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError
from app.modules.commerce.pricing_engine import (
    LoadedCampaign,
    OnlinePrice,
    load_active_sale_campaigns,
    resolve_online_price,
    round_vnd,
)
from app.modules.commerce.pack_photos import PhotoStatus, borrowed_photo_ids, photo_status
from app.modules.commerce.customer_auth import CustomerPrincipal
from app.modules.commerce.fulfillment_service import cancel_unpaid_order_in_tx
from app.modules.commerce.models import (
    CommerceBankTransferRequest,
    CommerceBranchListing,
    CommerceCart,
    CommerceCartItem,
    CommerceOrder,
    CommerceOrderEvent,
    CommerceOrderItem,
    CommerceOutboxEvent,
    CommercePickupToken,
    CommerceProductMedia,
    CommerceProductProfile,
    CommerceShippingQuote,
    CommerceStoreConfig,
    StorefrontCustomerAddress,
    StorefrontCustomerVoucher,
)
from app.modules.commerce.voucher_service import (
    consume_customer_voucher_for_order_in_tx,
    is_coupon_exhausted,
    resolve_coupon_window,
)
from app.modules.commerce.order_money import read_order_money
from app.modules.commerce.reservation_service import (
    OUT_OF_STOCK_MESSAGE_VI,
    compute_online_sellable_qty,
    compute_online_sellable_qty_map,
    lock_and_verify_sellable_stock_in_tx,
    reserve_stock_for_order_in_tx,
    resolve_reservation_hold_duration,
)
from app.modules.commerce.scheduled_pickup import sending_stores
from app.modules.commerce.state_machine import (
    assert_fulfillment_mode_open,
    is_fulfillment_mode_open,
    order_lifecycle_label_vi,
    resolve_order_lifecycle_state,
)
from app.modules.commerce.search_utils import invalidate_catalog_cache
from app.modules.commerce.shipping_service import (
    calculate_delivery_fee_vnd,
    compute_cart_fingerprint,
    compute_geodesic_distance_m,
    effective_service_radius_m,
    get_or_create_active_shipping_policy,
    is_address_geo_verified,
    is_store_geo_verified,
    issue_shipping_quote_in_tx,
    serialize_shipping_policy,
    validate_and_lock_quote_for_order_in_tx,
)
from app.modules.commerce.schemas import (
    BuyNowItemInput,
    CartItemUpsertRequest,
    CartLineView,
    CartMergeRequest,
    CartMergeResponse,
    CartMetaUpdateRequest,
    CartViewResponse,
    CheckoutCreateOrderRequest,
    CheckoutLineDiagnosis,
    CheckoutPreviewRequest,
    CheckoutPreviewResponse,
    CommerceOrderPublic,
    FulfillmentMode,
    OrderEventPublic,
    OrderItemPublic,
    ScheduleProposalPublic,
)
from app.modules.commerce.loyalty_service import (
    compute_max_redeemable_points,
    estimate_earn_points,
    get_or_create_loyalty_account_in_tx,
    points_to_vnd,
    redeem_points_for_order_in_tx,
)
from app.modules.commerce.time_slot_service import validate_and_resolve_time_slot
from app.modules.marketing.models import (
    MarketingCampaign,
    MarketingCampaignLocation,
    MarketingCampaignTarget,
    MarketingCoupon,
)
from app.modules.organization.models import OrgLocation
from app.modules.products.models import Product, ProductCategory, ProductVariant
from app.modules.products.pricing import (
    PriceBook,
    base_quantity_label,
    invalid_factor_message,
    is_sold_in_base_unit,
    load_price_book,
    missing_price_message,
    pack_factor,
    pack_title,
    quantity_label,
)
from app.modules.sources.security import decrypt_source_secret

VIETNAM_TZ = timezone(timedelta(hours=7))


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _round_vnd(val: Decimal) -> Decimal:
    return val.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _load_thumb_maps(
    session: Session,
    *,
    source_namespace: str,
    product_ids: list[int],
) -> tuple[dict[int, str], dict[int, str], set[int]]:
    """Return product thumbnails, variant thumbnails, and products whose only photos show a smaller pack."""
    if not product_ids:
        return {}, {}, set()
    borrowed = borrowed_photo_ids(session, source_namespace=source_namespace, product_ids=product_ids)
    product_media: dict[int, str] = {}
    variant_media: dict[int, str] = {}
    for med in session.scalars(
        select(CommerceProductMedia)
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
        url = f"/api/v1/storefront/media/{med.public_id}/thumb"
        if med.variant_id is not None:
            variant_media.setdefault(int(med.variant_id), url)
        elif int(med.id) not in borrowed:
            product_media.setdefault(int(med.product_id), url)
    return product_media, variant_media, set(borrowed.values()) - set(product_media)


def _line_photo(
    product: Product,
    variant: ProductVariant | None,
    thumbs: tuple[dict[int, str], dict[int, str], set[int]],
) -> tuple[str | None, PhotoStatus]:
    """A pack shows its own photo or none; the photo of one base unit would misdescribe it."""
    product_media, variant_media, borrowed = thumbs
    pid = int(product.id)
    if variant is not None and int(variant.id) in variant_media:
        return variant_media[int(variant.id)], "OK"
    if not is_sold_in_base_unit(product, variant):
        return None, photo_status(False, borrowed=pid in product_media or pid in borrowed)
    url = product_media.get(pid)
    return url, photo_status(url is not None, borrowed=pid in borrowed)


def _load_online_pricing(
    session: Session,
    *,
    source_namespace: str,
    product_ids: list[int],
    location_db_id: int | None,
) -> tuple[PriceBook, list[LoadedCampaign]]:
    return (
        load_price_book(session, source_namespace=source_namespace, product_ids=product_ids),
        load_active_sale_campaigns(session, source_namespace=source_namespace, location_db_id=location_db_id),
    )


def _pack_block_reason(
    product: Product,
    variant: ProductVariant | None,
    variant_key: str,
    price: OnlinePrice | None,
) -> str | None:
    """Why this pack cannot be sold right now (None when it can)."""
    if variant is None and variant_key != "BASE":
        return f"Quy cách đã chọn của sản phẩm '{product.product_name}' không còn bán. Vui lòng chọn lại."
    if variant is not None and variant.status != "ACTIVE":
        return f"{pack_title(product, variant)} đã ngừng bán."
    if pack_factor(variant) is None:
        return invalid_factor_message(product, variant)
    return missing_price_message(product, variant) if price is None else None


def _build_public_item_specs(
    *,
    profile: CommerceProductProfile | None,
    product: Product | None,
    category_name: str | None,
    unit_label: str | None,
    variant_name: str | None = None,
    pack_spec: str | None = None,
) -> dict[str, str]:
    """Assemble clean, deduplicated public product specifications (strictly ZERO cost/margin/internal fields)."""
    raw_specs: dict[str, str] = {}
    if profile is not None and profile.specifications_json:
        try:
            loaded = json.loads(profile.specifications_json)
            if isinstance(loaded, dict):
                for k, v in loaded.items():
                    ks = str(k).strip()
                    vs = str(v).strip()
                    if ks and vs:
                        raw_specs[ks] = vs
        except Exception:
            raw_specs = {}

    ordered: dict[str, str] = {}
    seen_lower: set[str] = set()

    def _put(label: str, val: str | None) -> None:
        if not val:
            return
        cleaned = str(val).strip()
        if not cleaned:
            return
        lk = label.strip().lower()
        if lk in seen_lower:
            return
        seen_lower.add(lk)
        ordered[label.strip()] = cleaned

    if variant_name:
        _put("Phân loại", variant_name)

    brand = product.brand_name if product is not None else None
    pack = pack_spec or (product.pack_spec if product is not None else None)

    for k, v in raw_specs.items():
        _put(k, v)

    _put("Thương hiệu", brand)
    _put("Quy cách", pack)
    _put("Đơn vị bán", unit_label)
    _put("Nhóm hàng", category_name)
    return ordered


def _get_or_create_cart(session: Session, customer: CustomerPrincipal) -> CommerceCart:
    cart = session.scalar(
        select(CommerceCart).where(
            CommerceCart.source_namespace == customer.source_namespace,
            CommerceCart.customer_account_id == customer.id,
        )
    )
    if cart is None:
        cart_tag = f"com_cart_init:{customer.source_namespace}:{customer.id}"
        cart_lock_key = int.from_bytes(hashlib.sha256(cart_tag.encode("utf-8")).digest()[:8], "big", signed=True)
        session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": cart_lock_key})
        cart = session.scalar(
            select(CommerceCart).where(
                CommerceCart.source_namespace == customer.source_namespace,
                CommerceCart.customer_account_id == customer.id,
            )
        )
    if cart is None:
        cart = CommerceCart(
            public_id=f"cart_{secrets.token_hex(10)}",
            tenant_id=customer.tenant_id,
            source_namespace=customer.source_namespace,
            customer_account_id=customer.id,
            updated_at=_now(),
        )
        session.add(cart)
        session.flush()
    return cart


def _resolve_coupon_discount(
    session: Session,
    *,
    source_namespace: str,
    coupon_code: str | None,
    subtotal_vnd: Decimal,
    location_id: int,
    line_items: list[dict[str, Any]],
    customer_account_id: int | None = None,
    lock_for_update: bool = False,
    now: datetime | None = None,
) -> tuple[Decimal, int | None, str | None, str | None]:
    """Server-side coupon validation reusing existing MarketingCampaign, MarketingCoupon & StorefrontCustomerVoucher."""
    if not coupon_code or not coupon_code.strip():
        return Decimal("0"), None, None, None
    current_dt = now or _now()
    code = coupon_code.strip().upper()
    c_stmt = select(MarketingCoupon).where(
        MarketingCoupon.source_namespace == source_namespace,
        MarketingCoupon.coupon_code == code,
    )
    if lock_for_update:
        c_stmt = c_stmt.with_for_update()
    coupon = session.scalar(c_stmt)
    if coupon is None or getattr(coupon, "status", None) != "ACTIVE":
        return Decimal("0"), None, None, "Mã ưu đãi không tồn tại hoặc đã ngừng áp dụng."
    camp_stmt = select(MarketingCampaign).where(MarketingCampaign.id == coupon.campaign_id)
    if lock_for_update:
        camp_stmt = camp_stmt.with_for_update()
    camp = session.scalar(camp_stmt)
    if camp is None or camp.status != "ACTIVE":
        return Decimal("0"), None, None, "Chương trình khuyến mãi chưa kích hoạt hoặc đã kết thúc."
    if camp.exposure_channel not in ("ONLINE_STOREFRONT", "OMNICHANNEL", "IN_STORE_SIGNAGE", "MEMBER_LOOKUP_MANUAL"):
        return Decimal("0"), None, None, "Mã ưu đãi không áp dụng cho kênh mua trực tuyến."

    starts_utc, ends_utc = resolve_coupon_window(coupon, camp)
    if current_dt < starts_utc:
        return Decimal("0"), None, None, "Mã ưu đãi chưa đến thời gian áp dụng."
    if current_dt >= ends_utc:
        return Decimal("0"), None, None, "Mã ưu đãi đã hết thời gian hiệu lực."

    cv: StorefrontCustomerVoucher | None = None
    if customer_account_id is not None:
        cv_stmt = select(StorefrontCustomerVoucher).where(
            StorefrontCustomerVoucher.customer_account_id == customer_account_id,
            StorefrontCustomerVoucher.coupon_id == coupon.id,
        )
        if lock_for_update:
            cv_stmt = cv_stmt.with_for_update()
        cv = session.scalar(cv_stmt)
        if cv is not None:
            if cv.status == "REDEEMED":
                return Decimal("0"), None, None, "Bạn đã sử dụng mã ưu đãi này rồi."
            if cv.status == "REVOKED":
                return Decimal("0"), None, None, "Mã ưu đãi này không còn hiệu lực với tài khoản của bạn."
            if cv.status == "EXPIRED":
                return Decimal("0"), None, None, "Mã ưu đãi đã hết thời gian hiệu lực."

    if camp.usage_limit_total is not None and int(camp.redeemed_orders_count) >= int(camp.usage_limit_total):
        return Decimal("0"), None, None, "Mã ưu đãi đã hết lượt sử dụng."
    if coupon.max_redemptions is not None and int(coupon.redeemed_count) >= int(coupon.max_redemptions):
        return Decimal("0"), None, None, "Mã ưu đãi đã hết lượt sử dụng."
    # If customer does NOT already hold a SAVED slot, enforce limited total_claim_limit strictly!
    if cv is None and is_coupon_exhausted(coupon, camp):
        return Decimal("0"), None, None, "Mã ưu đãi này đã hết số lượng phát hành."

    if camp.location_scope_mode == "SELECTED_LOCATIONS":
        loc_ok = session.scalar(
            select(MarketingCampaignLocation.id).where(
                MarketingCampaignLocation.campaign_id == camp.id,
                MarketingCampaignLocation.location_id == location_id,
            )
        )
        if loc_ok is None:
            return Decimal("0"), None, None, "Mã ưu đãi không áp dụng cho chi nhánh bạn đã chọn."
    # Resolve product/category target scope strictly so scoped % vouchers only discount eligible product value!
    target_mode = camp.target_scope_mode or "ALL_CATALOG"
    eligible_indices: set[int]
    if target_mode == "ALL_CATALOG":
        eligible_indices = set(range(len(line_items)))
    else:
        targets = list(
            session.scalars(
                select(MarketingCampaignTarget).where(MarketingCampaignTarget.campaign_id == camp.id)
            )
        )
        if target_mode == "PRODUCT":
            target_pids = {
                int(t.product_id) for t in targets if t.target_type == "PRODUCT" and t.product_id is not None
            }
            eligible_indices = {
                idx for idx, li in enumerate(line_items) if int(li["product"].id) in target_pids
            }
        elif target_mode == "CATEGORY":
            target_cats = {
                t.category_name.strip().lower()
                for t in targets
                if t.target_type == "CATEGORY" and t.category_name
            }
            eligible_indices = {
                idx
                for idx, li in enumerate(line_items)
                if (li.get("category_name") or "").strip().lower() in target_cats
            }
        else:
            eligible_indices = set()

    eligible_lines = [line_items[idx] for idx in sorted(eligible_indices)]
    eligible_product_subtotal_vnd = sum(
        (Decimal(str(li["line_subtotal_vnd"])) for li in eligible_lines),
        Decimal("0"),
    )
    if eligible_product_subtotal_vnd <= 0:
        return (
            Decimal("0"),
            None,
            None,
            "Giỏ hàng hiện chưa có sản phẩm thuộc phạm vi áp dụng của mã ưu đãi này.",
        )

    min_sub = max(
        Decimal(str(camp.min_order_subtotal_vnd or 0)),
        Decimal(str(coupon.min_order_subtotal_vnd or 0)),
    )
    if min_sub > 0 and subtotal_vnd < min_sub:
        return (
            Decimal("0"),
            None,
            None,
            f"Đơn hàng tối thiểu {int(min_sub):,} ₫ để dùng mã này.".replace(",", "."),
        )
    # Never double-stack a non-stackable coupon on top of already-discounted Sale items!
    has_item_promo = any(int(li.get("promo_discount_vnd") or 0) > 0 for li in eligible_lines)
    if has_item_promo and camp.conflict_policy != "STACKABLE_CAPPED":
        return (
            Decimal("0"),
            None,
            None,
            "Mã ưu đãi này không cộng dồn cùng sản phẩm đang giảm giá trực tiếp.",
        )
    if camp.campaign_type == "PERCENT_DISCOUNT":
        raw_disc = round_vnd(
            eligible_product_subtotal_vnd * Decimal(str(camp.discount_value)) / Decimal("100")
        )
    elif camp.campaign_type in ("FIXED_AMOUNT_DISCOUNT", "THRESHOLD_ORDER_DISCOUNT"):
        raw_disc = round_vnd(Decimal(str(camp.discount_value)))
    else:
        return Decimal("0"), None, None, "Loại khuyến mãi không hỗ trợ áp dụng mã giảm giá."
    if camp.max_discount_amount_vnd is not None:
        raw_disc = min(raw_disc, Decimal(str(camp.max_discount_amount_vnd)))
    raw_disc = max(Decimal("0"), min(raw_disc, eligible_product_subtotal_vnd))
    for idx, li in enumerate(line_items):
        li["coupon_eligible"] = idx in eligible_indices
    return raw_disc, int(camp.id), code, f"Đã áp dụng mã ưu đãi {code}."


def get_cart_view(session: Session, *, customer: CustomerPrincipal) -> CartViewResponse:
    ns = customer.source_namespace
    cart = _get_or_create_cart(session, customer)
    sel_loc = session.get(OrgLocation, cart.selected_location_id) if cart.selected_location_id else None
    sel_cfg = (
        session.scalar(
            select(CommerceStoreConfig).where(
                CommerceStoreConfig.source_namespace == ns,
                CommerceStoreConfig.location_id == sel_loc.id,
            )
        )
        if sel_loc is not None
        else None
    )
    sel_inactive = bool(
        sel_loc is not None
        and (
            sel_loc.status != "ACTIVE"
            or sel_loc.is_system_unknown
            or sel_loc.location_type != "STORE"
            or (sel_cfg is not None and not sel_cfg.is_online_enabled)
        )
    )
    effective_loc = sel_loc if (sel_loc is not None and not sel_inactive) else None
    items_rows = list(
        session.scalars(
            select(CommerceCartItem)
            .where(CommerceCartItem.cart_id == cart.id)
            .order_by(CommerceCartItem.id.asc())
        )
    )
    cart_product_ids = sorted({int(ci.product_id) for ci in items_rows})
    thumbs = _load_thumb_maps(
        session,
        source_namespace=ns,
        product_ids=cart_product_ids,
    )

    lines: list[CartLineView] = []
    subtotal = Decimal("0")
    total_qty = 0
    loc_db_id = int(effective_loc.id) if effective_loc else None
    price_book, active_campaigns = _load_online_pricing(
        session,
        source_namespace=ns,
        product_ids=cart_product_ids,
        location_db_id=loc_db_id,
    )
    cart_variants = {int(ci.id): session.get(ProductVariant, ci.variant_id) if ci.variant_id else None for ci in items_rows}
    # Packs of one product draw on the same stock, so availability is judged on their total.
    needed_by_product: dict[int, int] = {}
    for ci in items_rows:
        needed_by_product[int(ci.product_id)] = needed_by_product.get(int(ci.product_id), 0) + int(ci.quantity) * (
            pack_factor(cart_variants[int(ci.id)]) or 1
        )
    for ci in items_rows:
        prod = session.get(Product, ci.product_id)
        if prod is None:
            continue
        prof = session.scalar(
            select(CommerceProductProfile).where(
                CommerceProductProfile.source_namespace == ns,
                CommerceProductProfile.product_id == ci.product_id,
            )
        )
        is_available = bool(
            prof is not None
            and prod.status == "ACTIVE"
            and prof.is_published_online
        )
        unavailable_reason: str | None = None
        if not is_available:
            unavailable_reason = "Sản phẩm tạm ngừng bán trực tuyến."
        variant = cart_variants[int(ci.id)]
        cat = session.get(ProductCategory, prod.category_id) if prod.category_id else None
        price = resolve_online_price(
            price_book,
            product=prod,
            variant=variant,
            category_name=cat.name if cat else None,
            location_db_id=loc_db_id,
            active_campaigns=active_campaigns,
        )
        pack_reason = _pack_block_reason(prod, variant, ci.variant_key, price)
        if is_available and pack_reason is not None:
            is_available = False
            unavailable_reason = pack_reason
        factor = pack_factor(variant) or 1
        pricing = price.pricing if price is not None else None
        unit_price = Decimal(pricing.sale_price_vnd) if pricing is not None else Decimal("0")
        discounted = pricing is not None and pricing.is_discounted
        orig_unit_out = pricing.original_price_vnd if discounted else None
        promo_pct_out = pricing.promo_discount_pct if discounted else None
        promo_disc_out = pricing.discount_amount_vnd if discounted else 0
        prev_price: int | None = (
            int(ci.added_unit_price_vnd) if ci.added_unit_price_vnd is not None else None
        )
        price_changed = bool(price is not None and prev_price is not None and prev_price != int(unit_price))
        base_qty = int(ci.quantity) * factor
        needed_qty = needed_by_product[int(prod.id)]
        line_sub = unit_price * Decimal(ci.quantity)
        if is_available:
            subtotal += line_sub
            total_qty += int(ci.quantity)

        avail_qty: int | None = None
        can_in_stock: bool | None = None
        transfer_branch: str | None = None
        if effective_loc is not None and prof is not None:
            bl = session.scalar(
                select(CommerceBranchListing).where(
                    CommerceBranchListing.source_namespace == ns,
                    CommerceBranchListing.location_id == effective_loc.id,
                    CommerceBranchListing.product_id == prod.id,
                )
            )
            if bl is not None and not bl.is_listed:
                is_available = False
                unavailable_reason = f"Sản phẩm không mở bán tại {effective_loc.location_name}."
            avail_qty = compute_online_sellable_qty(
                session,
                source_namespace=ns,
                location_id=int(effective_loc.id),
                product_id=int(prod.id),
                min_shelf_life_days=int(prof.min_shelf_life_days),
            )
            can_in_stock = avail_qty >= needed_qty
            if not can_in_stock:
                other_stores = session.scalars(
                    select(OrgLocation).where(
                        OrgLocation.source_namespace == ns,
                        OrgLocation.status == "ACTIVE",
                        OrgLocation.is_system_unknown.is_(False),
                        OrgLocation.location_type.in_(("STORE", "WAREHOUSE")),
                        OrgLocation.id != effective_loc.id,
                    )
                )
                for ost in other_stores:
                    o_qty = compute_online_sellable_qty(
                        session,
                        source_namespace=ns,
                        location_id=int(ost.id),
                        product_id=int(prod.id),
                        min_shelf_life_days=int(prof.min_shelf_life_days),
                    )
                    if o_qty >= needed_qty:
                        transfer_branch = ost.location_name
                        break

        cat_name = cat.name if cat else None
        unit_lbl = variant.selling_unit if variant else prod.unit
        var_name = variant.variant_name if variant else None
        is_media_public = bool(prod.status == "ACTIVE" and prof is not None and prof.is_published_online)
        item_img, item_photo_status = _line_photo(prod, variant, thumbs) if is_media_public else (None, "MISSING")
        item_specs = _build_public_item_specs(
            profile=prof,
            product=prod,
            category_name=cat_name,
            unit_label=unit_lbl,
            variant_name=var_name,
        )
        lines.append(
            CartLineView(
                item_id=int(ci.id),
                product_sku=prod.external_product_id,
                product_code=(variant or prod).product_code,
                slug=prof.slug if prof else prod.external_product_id.lower(),
                product_name=prod.product_name,
                category=cat_name,
                brand_name=prod.brand_name,
                pack_spec=prod.pack_spec,
                variant_id=variant.public_id if variant else None,
                variant_name=var_name,
                unit_label=unit_lbl,
                unit_conversion_factor=float(factor),
                quantity=int(ci.quantity),
                base_quantity=base_qty,
                quantity_label_vi=quantity_label(
                    int(ci.quantity), unit=unit_lbl, factor=factor, base_unit=prod.unit, pack_spec=prod.pack_spec
                ),
                base_quantity_label_vi=base_quantity_label(int(ci.quantity), factor=factor, base_unit=prod.unit),
                price_status="OK" if price is not None else "MISSING",
                unit_price_vnd=int(unit_price),
                original_unit_price_vnd=orig_unit_out,
                promo_discount_pct=promo_pct_out,
                promo_discount_vnd=promo_disc_out,
                line_subtotal_vnd=int(line_sub),
                image_url=item_img,
                photo_status=item_photo_status,
                specifications=item_specs,
                available_qty_at_selected_store=avail_qty,
                can_fulfill_in_stock=can_in_stock,
                can_transfer_from_branch=transfer_branch,
                allow_preorder=bool(prof.allow_preorder) and is_fulfillment_mode_open("PREORDER_PICKUP") if prof else False,
                min_order_qty=int(prof.min_order_qty) if prof else 1,
                max_order_qty=int(prof.max_order_qty) if prof else 50,
                qty_step=int(prof.qty_step) if prof else 1,
                price_changed=price_changed,
                previous_unit_price_vnd=prev_price if price_changed else None,
                is_available=is_available,
                unavailable_reason_vi=unavailable_reason,
            )
        )

    return CartViewResponse(
        selected_location_id=effective_loc.public_id if effective_loc else None,
        selected_location_inactive=sel_inactive,
        selected_location_name=sel_loc.location_name if sel_loc else None,
        applied_coupon_code=cart.applied_coupon_code,
        items=lines,
        subtotal_vnd=int(subtotal),
        total_items_count=total_qty,
    )


def _resolve_chain_sellable_bounds(
    session: Session,
    *,
    source_namespace: str,
    product_id: int,
    selected_location_id: int | None,
    min_shelf_life_days: int = 0,
) -> tuple[int, int]:
    """Return (sellable_at_selected_store, max_sellable_at_any_active_store) in base units."""
    active_store_ids = [
        int(lid)
        for lid in session.scalars(
            select(OrgLocation.id)
            .join(
                CommerceStoreConfig,
                (CommerceStoreConfig.location_id == OrgLocation.id)
                & (CommerceStoreConfig.source_namespace == source_namespace),
            )
            .where(
                OrgLocation.source_namespace == source_namespace,
                OrgLocation.status == "ACTIVE",
                OrgLocation.location_type == "STORE",
                OrgLocation.is_system_unknown.is_(False),
                CommerceStoreConfig.is_online_enabled.is_(True),
            )
        ).all()
    ]
    if not active_store_ids:
        return 0, 0
    unlisted_store_ids = {
        int(lid)
        for lid in session.scalars(
            select(CommerceBranchListing.location_id).where(
                CommerceBranchListing.source_namespace == source_namespace,
                CommerceBranchListing.product_id == product_id,
                CommerceBranchListing.is_listed.is_(False),
            )
        ).all()
    }
    eligible_ids = [lid for lid in active_store_ids if lid not in unlisted_store_ids]
    if not eligible_ids:
        return 0, 0
    shelf_map = {product_id: min_shelf_life_days} if min_shelf_life_days > 0 else None
    qmap = compute_online_sellable_qty_map(
        session,
        source_namespace=source_namespace,
        location_ids=eligible_ids,
        product_ids=[product_id],
        min_shelf_life_by_product=shelf_map,
    )
    sellable_here = (
        int(qmap.get((int(selected_location_id), product_id), 0))
        if selected_location_id is not None
        else 0
    )
    max_any = max((int(qmap.get((lid, product_id), 0)) for lid in eligible_ids), default=0)
    return sellable_here, max_any


def upsert_cart_item(
    session: Session,
    *,
    customer: CustomerPrincipal,
    payload: CartItemUpsertRequest,
) -> CartViewResponse:
    ns = customer.source_namespace
    cart = _get_or_create_cart(session, customer)
    raw_sku = payload.product_sku.strip()
    sku_filter = (
        (Product.external_product_id == raw_sku) | (Product.product_code == raw_sku.upper())
        if hasattr(Product, "product_code")
        else (Product.external_product_id == raw_sku)
    )
    prod = session.scalar(
        select(Product).where(
            Product.source_namespace == ns,
            sku_filter,
            Product.status == "ACTIVE",
        )
    )
    prof = (
        session.scalar(
            select(CommerceProductProfile).where(
                CommerceProductProfile.source_namespace == ns,
                CommerceProductProfile.product_id == prod.id,
                CommerceProductProfile.is_published_online.is_(True),
            )
        )
        if prod is not None
        else None
    )
    if prod is None or prof is None:
        raise AppServiceError(404, "PRODUCT_NOT_AVAILABLE", "Sản phẩm không còn mở bán trực tuyến.")

    variant: ProductVariant | None = None
    variant_key = "BASE"
    active_variants = list(
        session.scalars(
            select(ProductVariant).where(
                ProductVariant.source_namespace == ns,
                ProductVariant.product_id == prod.id,
                ProductVariant.status == "ACTIVE",
            )
        )
    )
    if payload.variant_id:
        variant = next((v for v in active_variants if v.public_id == payload.variant_id.strip()), None)
        if variant is None:
            raise AppServiceError(404, "VARIANT_NOT_FOUND", "Không tìm thấy phiên bản sản phẩm đã chọn.")
        variant_key = variant.public_id
    elif active_variants:
        raise AppServiceError(422, "VARIANT_REQUIRED", "Vui lòng chọn phân loại sản phẩm trước khi thêm vào giỏ.")

    min_q = max(1, int(prof.min_order_qty or 1))
    max_q = max(min_q, int(prof.max_order_qty or 50))
    step_q = max(1, int(prof.qty_step or 1))
    if payload.quantity < min_q or payload.quantity > max_q:
        raise AppServiceError(
            422,
            "INVALID_ORDER_QTY",
            f"Số lượng đặt mua phải từ {min_q} đến {max_q} đơn vị.",
        )
    if (payload.quantity - min_q) % step_q != 0:
        raise AppServiceError(
            422,
            "INVALID_QTY_STEP",
            f"Số lượng đặt mua phải tăng theo bước {step_q} đơn vị.",
        )

    loc_db_id = int(cart.selected_location_id) if cart.selected_location_id else None
    if not prof.allow_preorder:
        unit_factor = max(1, int(pack_factor(variant) or 1))
        requested_base = int(payload.quantity) * unit_factor
        _sellable_here, max_any_store = _resolve_chain_sellable_bounds(
            session,
            source_namespace=ns,
            product_id=int(prod.id),
            selected_location_id=loc_db_id,
            min_shelf_life_days=int(prof.min_shelf_life_days or 0),
        )
        if max_any_store <= 0:
            raise AppServiceError(
                409,
                "OUT_OF_STOCK",
                f"Sản phẩm '{prod.product_name}' hiện đã hết hàng trên toàn hệ thống. Bạn có thể bấm nhận thông báo khi có hàng.",
            )
        if requested_base > max_any_store:
            max_units = max_any_store // unit_factor
            if max_units < min_q:
                raise AppServiceError(
                    409,
                    "OUT_OF_STOCK",
                    f"Sản phẩm '{prod.product_name}' hiện không đủ tồn kho tối thiểu để đặt mua.",
                )
            raise AppServiceError(
                409,
                "INSUFFICIENT_STOCK",
                f"Sản phẩm '{prod.product_name}' hiện chỉ còn tối đa {max_units} đơn vị khả dụng. Vui lòng giảm số lượng.",
            )

    cat = session.get(ProductCategory, prod.category_id) if prod.category_id else None
    price_book, active_campaigns = _load_online_pricing(
        session, source_namespace=ns, product_ids=[int(prod.id)], location_db_id=loc_db_id
    )
    price = resolve_online_price(
        price_book,
        product=prod,
        variant=variant,
        category_name=cat.name if cat else None,
        location_db_id=loc_db_id,
        active_campaigns=active_campaigns,
    )
    pack_reason = _pack_block_reason(prod, variant, variant_key, price)
    if price is None or pack_reason is not None:
        raise AppServiceError(
            409,
            "PRICE_NOT_SET" if pack_factor(variant) is not None else "INVALID_PACK_CONFIG",
            pack_reason or missing_price_message(prod, variant),
        )
    live_unit_price = Decimal(price.pricing.sale_price_vnd)

    existing = session.scalar(
        select(CommerceCartItem).where(
            CommerceCartItem.cart_id == cart.id,
            CommerceCartItem.product_id == prod.id,
            CommerceCartItem.variant_key == variant_key,
        )
    )
    now = _now()
    if existing is None:
        session.add(
            CommerceCartItem(
                cart_id=cart.id,
                product_id=prod.id,
                variant_id=variant.id if variant else None,
                variant_key=variant_key,
                quantity=payload.quantity,
                added_unit_price_vnd=live_unit_price,
                created_at=now,
                updated_at=now,
            )
        )
    else:
        existing.quantity = min(max_q, payload.quantity)
        existing.added_unit_price_vnd = live_unit_price
        existing.updated_at = now
    cart.updated_at = now
    session.commit()
    return get_cart_view(session, customer=customer)


def merge_guest_cart_items(
    session: Session,
    *,
    customer: CustomerPrincipal,
    payload: CartMergeRequest,
) -> CartMergeResponse:
    """Safely merge guest-cart or reorder items into the logged-in customer's cart.

    Sums quantities with existing cart items, clamps to [min_order_qty, max_order_qty]
    aligned with qty_step, preserves all existing cart items, and skips unavailable/inactive
    items with Vietnamese notices without aborting the entire batch.
    """
    ns = customer.source_namespace
    cart = _get_or_create_cart(session, customer)
    if not payload.items:
        return CartMergeResponse(
            cart=get_cart_view(session, customer=customer),
            merged_count=0,
            skipped_reasons_vi=[],
        )

    existing_rows = list(
        session.scalars(
            select(CommerceCartItem)
            .where(CommerceCartItem.cart_id == cart.id)
            .order_by(CommerceCartItem.id.asc())
            .with_for_update()
        )
    )
    existing_by_key: dict[tuple[int, str], CommerceCartItem] = {
        (int(ci.product_id), ci.variant_key): ci for ci in existing_rows
    }
    loc_db_id = int(cart.selected_location_id) if cart.selected_location_id else None
    now = _now()
    merged_count = 0
    skipped_reasons: list[str] = []

    for req_item in payload.items:
        raw_sku = req_item.product_sku.strip()
        if not raw_sku:
            skipped_reasons.append("Một sản phẩm thiếu mã định danh nên không thể gộp vào giỏ.")
            continue
        sku_filter = (
            (Product.external_product_id == raw_sku) | (Product.product_code == raw_sku.upper())
            if hasattr(Product, "product_code")
            else (Product.external_product_id == raw_sku)
        )
        prod = session.scalar(
            select(Product).where(
                Product.source_namespace == ns,
                sku_filter,
            )
        )
        if prod is None:
            skipped_reasons.append("Một sản phẩm không còn tồn tại trong danh mục nên đã được bỏ qua.")
            continue
        prof = session.scalar(
            select(CommerceProductProfile).where(
                CommerceProductProfile.source_namespace == ns,
                CommerceProductProfile.product_id == prod.id,
            )
        )
        if prod.status != "ACTIVE" or prof is None or not prof.is_published_online:
            skipped_reasons.append(f"'{prod.product_name}' hiện đã ngừng bán trực tuyến nên đã được bỏ qua.")
            continue

        active_variants = list(
            session.scalars(
                select(ProductVariant).where(
                    ProductVariant.source_namespace == ns,
                    ProductVariant.product_id == prod.id,
                    ProductVariant.status == "ACTIVE",
                )
            )
        )
        variant: ProductVariant | None = None
        variant_key = "BASE"
        if req_item.variant_id and req_item.variant_id.strip():
            req_vid = req_item.variant_id.strip()
            variant = next((v for v in active_variants if v.public_id == req_vid), None)
            if variant is None:
                skipped_reasons.append(f"Quy cách đã chọn của '{prod.product_name}' hiện không còn bán.")
                continue
            variant_key = variant.public_id
        elif active_variants:
            skipped_reasons.append(f"'{prod.product_name}' cần chọn quy cách trước khi thêm vào giỏ.")
            continue

        cat = session.get(ProductCategory, prod.category_id) if prod.category_id else None
        price_book, active_campaigns = _load_online_pricing(
            session,
            source_namespace=ns,
            product_ids=[int(prod.id)],
            location_db_id=loc_db_id,
        )
        price = resolve_online_price(
            price_book,
            product=prod,
            variant=variant,
            category_name=cat.name if cat else None,
            location_db_id=loc_db_id,
            active_campaigns=active_campaigns,
        )
        pack_reason = _pack_block_reason(prod, variant, variant_key, price)
        if price is None or pack_reason is not None:
            skipped_reasons.append(pack_reason or missing_price_message(prod, variant))
            continue

        min_q = max(1, int(prof.min_order_qty or 1))
        max_q = max(min_q, int(prof.max_order_qty or 50))
        step_q = max(1, int(prof.qty_step or 1))

        existing_ci = existing_by_key.get((int(prod.id), variant_key))
        raw_total = (int(existing_ci.quantity) if existing_ci is not None else 0) + int(req_item.quantity)
        clamped = min(max_q, max(min_q, raw_total))
        if step_q > 1:
            rem = (clamped - min_q) % step_q
            if rem != 0:
                clamped = max(min_q, clamped - rem)

        if not prof.allow_preorder:
            unit_factor = max(1, int(pack_factor(variant) or 1))
            _sellable_here, max_any_store = _resolve_chain_sellable_bounds(
                session,
                source_namespace=ns,
                product_id=int(prod.id),
                selected_location_id=loc_db_id,
                min_shelf_life_days=int(prof.min_shelf_life_days or 0),
            )
            max_units = max_any_store // unit_factor
            if max_units < min_q:
                skipped_reasons.append(f"'{prod.product_name}' hiện đã hết hàng nên đã được bỏ qua.")
                continue
            if clamped > max_units:
                clamped = max_units
                if step_q > 1:
                    rem = (clamped - min_q) % step_q
                    if rem != 0:
                        clamped = max(min_q, clamped - rem)
                skipped_reasons.append(
                    f"'{prod.product_name}' hiện chỉ còn {clamped} đơn vị khả dụng nên đã tự động điều chỉnh số lượng."
                )

        live_unit_price = Decimal(price.pricing.sale_price_vnd)
        if existing_ci is None:
            new_ci = CommerceCartItem(
                cart_id=cart.id,
                product_id=prod.id,
                variant_id=variant.id if variant else None,
                variant_key=variant_key,
                quantity=clamped,
                added_unit_price_vnd=live_unit_price,
                created_at=now,
                updated_at=now,
            )
            session.add(new_ci)
            existing_by_key[(int(prod.id), variant_key)] = new_ci
        else:
            existing_ci.quantity = clamped
            existing_ci.added_unit_price_vnd = live_unit_price
            existing_ci.updated_at = now
        merged_count += 1

    if merged_count > 0:
        cart.updated_at = now
        session.commit()

    return CartMergeResponse(
        cart=get_cart_view(session, customer=customer),
        merged_count=merged_count,
        skipped_reasons_vi=skipped_reasons,
    )


def remove_cart_item(session: Session, *, customer: CustomerPrincipal, item_id: int) -> CartViewResponse:
    cart = _get_or_create_cart(session, customer)
    ci = session.scalar(
        select(CommerceCartItem).where(
            CommerceCartItem.cart_id == cart.id,
            CommerceCartItem.id == item_id,
        )
    )
    if ci is not None:
        session.delete(ci)
        cart.updated_at = _now()
        session.commit()
    return get_cart_view(session, customer=customer)


def update_cart_meta(
    session: Session,
    *,
    customer: CustomerPrincipal,
    payload: CartMetaUpdateRequest,
) -> CartViewResponse:
    ns = customer.source_namespace
    cart = _get_or_create_cart(session, customer)
    if payload.selected_location_id is not None:
        cleaned = payload.selected_location_id.strip()
        if not cleaned:
            cart.selected_location_id = None
        else:
            loc = session.scalar(
                select(OrgLocation).where(
                    OrgLocation.source_namespace == ns,
                    OrgLocation.public_id == cleaned,
                    OrgLocation.status == "ACTIVE",
                    OrgLocation.is_system_unknown.is_(False),
                    OrgLocation.location_type == "STORE",
                )
            )
            if loc is None:
                raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy cơ sở bán hàng đang hoạt động.")
            cfg = session.scalar(
                select(CommerceStoreConfig).where(
                    CommerceStoreConfig.source_namespace == ns,
                    CommerceStoreConfig.location_id == loc.id,
                )
            )
            if cfg is not None and not cfg.is_online_enabled:
                raise AppServiceError(409, "LOCATION_ONLINE_DISABLED", "Cơ sở này hiện tạm ngừng bán trực tuyến.")
            cart.selected_location_id = loc.id
    if payload.applied_coupon_code is not None:
        cart.applied_coupon_code = payload.applied_coupon_code.strip().upper() or None
    cart.updated_at = _now()
    session.commit()
    return get_cart_view(session, customer=customer)


def _resolve_buy_now_source_items(
    session: Session,
    *,
    ns: str,
    buy_now_item: BuyNowItemInput,
) -> list[tuple[int, int | None, str, int]]:
    """Resolve a direct Buy Now request into [(product_id, variant_id, variant_key, quantity)] without touching cart."""
    prod_stmt = select(Product).where(Product.source_namespace == ns, Product.status == "ACTIVE")
    if buy_now_item.product_id and buy_now_item.product_id.strip():
        prod_stmt = prod_stmt.where(Product.public_id == buy_now_item.product_id.strip())
    elif buy_now_item.product_sku and buy_now_item.product_sku.strip():
        raw_bn_sku = buy_now_item.product_sku.strip()
        bn_sku_filter = (
            (Product.external_product_id == raw_bn_sku) | (Product.product_code == raw_bn_sku.upper())
            if hasattr(Product, "product_code")
            else (Product.external_product_id == raw_bn_sku)
        )
        prod_stmt = prod_stmt.where(bn_sku_filter)
    prod = session.scalar(prod_stmt)
    if prod is None:
        raise AppServiceError(404, "PRODUCT_NOT_AVAILABLE", "Sản phẩm đặt mua ngay không còn mở bán.")

    variant: ProductVariant | None = None
    variant_key = "BASE"
    active_variants = list(
        session.scalars(
            select(ProductVariant).where(
                ProductVariant.source_namespace == ns,
                ProductVariant.product_id == prod.id,
                ProductVariant.status == "ACTIVE",
            )
        )
    )
    if buy_now_item.variant_id and buy_now_item.variant_id.strip():
        variant = next((v for v in active_variants if v.public_id == buy_now_item.variant_id.strip()), None)
        if variant is None:
            raise AppServiceError(404, "VARIANT_NOT_FOUND", "Không tìm thấy phân loại sản phẩm đã chọn.")
        variant_key = variant.public_id
    elif active_variants:
        raise AppServiceError(422, "VARIANT_REQUIRED", "Vui lòng chọn phân loại sản phẩm trước khi đặt mua ngay.")

    return [(int(prod.id), int(variant.id) if variant else None, variant_key, int(buy_now_item.quantity))]


def _resolve_cart_items_for_checkout(
    session: Session,
    *,
    cart_id: int,
    selected_cart_item_ids: list[int] | None,
) -> list[CommerceCartItem]:
    stmt = (
        select(CommerceCartItem)
        .where(CommerceCartItem.cart_id == cart_id)
        .order_by(CommerceCartItem.id.asc())
    )
    if selected_cart_item_ids is not None:
        clean_ids = sorted({int(i) for i in selected_cart_item_ids if int(i) > 0})
        if not clean_ids:
            return []
        stmt = stmt.where(CommerceCartItem.id.in_(clean_ids))
    return list(session.scalars(stmt))


def _evaluate_checkout(
    session: Session,
    *,
    customer: CustomerPrincipal,
    location_public_id: str,
    fulfillment_mode: FulfillmentMode,
    address_id: str | None,
    coupon_code: str | None,
    shipping_quote_id: str | None = None,
    buy_now_item: BuyNowItemInput | None = None,
    selected_cart_item_ids: list[int] | None = None,
    delivery_slot_date: date | None = None,
    delivery_slot_code: str | None = None,
    redeem_points: int = 0,
    lock_coupon: bool = False,
    issue_preview_quote: bool = False,
) -> tuple[
    CheckoutPreviewResponse,
    OrgLocation,
    CommerceStoreConfig | None,
    list[dict[str, Any]],
    StorefrontCustomerAddress | None,
    int | None,
    str,
    list[str],
]:
    ns = customer.source_namespace
    loc = session.scalar(
        select(OrgLocation).where(
            OrgLocation.source_namespace == ns,
            OrgLocation.public_id == location_public_id.strip(),
            OrgLocation.status == "ACTIVE",
            OrgLocation.is_system_unknown.is_(False),
            OrgLocation.location_type == "STORE",
        )
    )
    if loc is None:
        raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy cửa hàng xử lý đơn hàng đang hoạt động.")
    cfg = session.scalar(
        select(CommerceStoreConfig).where(
            CommerceStoreConfig.source_namespace == ns,
            CommerceStoreConfig.location_id == loc.id,
        )
    )
    policy = get_or_create_active_shipping_policy(session, source_namespace=ns, tenant_id=customer.tenant_id)
    pol_summary = serialize_shipping_policy(policy)["summary_vi"]

    blocking: list[str] = []
    if cfg is not None and (not cfg.is_online_enabled or not cfg.accepting_new_orders):
        blocking.append(f"Cơ sở {loc.location_name} hiện tạm ngừng nhận đơn trực tuyến mới.")
    if fulfillment_mode == "DELIVERY" and (cfg is None or not cfg.delivery_enabled):
        blocking.append(f"Cơ sở {loc.location_name} chưa mở dịch vụ giao hàng tận nơi.")
    if fulfillment_mode in ("PICKUP_IN_STOCK", "TRANSFER_PICKUP", "PREORDER_PICKUP") and (
        cfg is not None and not cfg.pickup_enabled
    ):
        blocking.append(f"Cơ sở {loc.location_name} chưa hỗ trợ nhận tại cửa hàng.")

    addr: StorefrontCustomerAddress | None = None
    geo_eligible = fulfillment_mode != "DELIVERY"
    distance_m: int | None = None
    extra_km: int | None = None
    shipping_fee = Decimal("0")

    if fulfillment_mode == "DELIVERY":
        if not address_id:
            blocking.append("Vui lòng chọn hoặc xác minh địa chỉ giao hàng.")
        else:
            addr = session.scalar(
                select(StorefrontCustomerAddress).where(
                    StorefrontCustomerAddress.public_id == address_id.strip(),
                    StorefrontCustomerAddress.customer_account_id == customer.id,
                )
            )
            if addr is None:
                blocking.append("Không tìm thấy địa chỉ giao hàng hợp lệ trong tài khoản của bạn.")
            else:
                if not is_store_geo_verified(loc):
                    blocking.append(
                        f"Cơ sở {loc.location_name} chưa hoàn tất kiểm chứng tọa độ bản đồ nên chưa thể tính phí giao hàng."
                    )
                if not is_address_geo_verified(addr):
                    blocking.append(
                        "Địa chỉ giao hàng chưa được xác minh tọa độ trên bản đồ. Vui lòng chọn gợi ý địa chỉ, ghim trên bản đồ hoặc dùng vị trí hiện tại."
                    )
                if is_store_geo_verified(loc) and is_address_geo_verified(addr):
                    distance_m = compute_geodesic_distance_m(
                        float(loc.latitude),  # type: ignore[arg-type]
                        float(loc.longitude),  # type: ignore[arg-type]
                        float(addr.latitude),  # type: ignore[arg-type]
                        float(addr.longitude),  # type: ignore[arg-type]
                        require_vietnam_bounds=True,
                    )
                    max_rad_m = effective_service_radius_m(policy, cfg)
                    if distance_m > max_rad_m:
                        blocking.append(
                            f"Địa chỉ cách {loc.location_name} {distance_m / 1000:.2f} km, vượt quá bán kính phục vụ {max_rad_m / 1000:g} km."
                        )
                    else:
                        extra_km_val, fee_val = calculate_delivery_fee_vnd(
                            distance_m=distance_m,
                            fulfillment_mode="DELIVERY",
                            free_radius_m=int(policy.free_radius_m),
                            step_distance_m=int(policy.step_distance_m),
                            fee_per_step_vnd=int(policy.fee_per_step_vnd),
                            pickup_fee_vnd=int(policy.pickup_fee_vnd),
                        )
                        extra_km = extra_km_val
                        shipping_fee = Decimal(fee_val)
                        geo_eligible = True
    else:
        if address_id:
            addr = session.scalar(
                select(StorefrontCustomerAddress).where(
                    StorefrontCustomerAddress.public_id == address_id.strip(),
                    StorefrontCustomerAddress.customer_account_id == customer.id,
                )
            )
        if is_store_geo_verified(loc) and is_address_geo_verified(addr):
            distance_m = compute_geodesic_distance_m(
                float(loc.latitude),  # type: ignore[arg-type]
                float(loc.longitude),  # type: ignore[arg-type]
                float(addr.latitude),  # type: ignore[arg-type]
                float(addr.longitude),  # type: ignore[arg-type]
                require_vietnam_bounds=False,
            )
        else:
            distance_m = 0
        extra_km = 0
        shipping_fee = Decimal(int(policy.pickup_fee_vnd))

    cart = _get_or_create_cart(session, customer)
    if buy_now_item is not None:
        source_entries = _resolve_buy_now_source_items(session, ns=ns, buy_now_item=buy_now_item)
    else:
        cart_items = _resolve_cart_items_for_checkout(
            session,
            cart_id=int(cart.id),
            selected_cart_item_ids=selected_cart_item_ids,
        )
        source_entries = [
            (int(ci.product_id), int(ci.variant_id) if ci.variant_id else None, ci.variant_key, int(ci.quantity))
            for ci in cart_items
        ]
    if not source_entries:
        blocking.append(
            "Vui lòng chọn ít nhất một sản phẩm trong giỏ hàng để thanh toán."
            if selected_cart_item_ids is not None
            else "Giỏ hàng của bạn đang trống."
        )

    cart_fp = compute_cart_fingerprint(
        [(pid, vkey, qty) for pid, _vid, vkey, qty in source_entries]
    )

    prepared_lines: list[dict[str, Any]] = []
    subtotal = Decimal("0")
    src_pids = sorted({pid for pid, _vid, _vkey, _qty in source_entries})
    src_vids = sorted({vid for _pid, vid, _vkey, _qty in source_entries if vid is not None})
    price_book, active_campaigns = _load_online_pricing(
        session,
        source_namespace=ns,
        product_ids=src_pids,
        location_db_id=int(loc.id),
    )
    products_by_id = (
        {
            int(p.id): p
            for p in session.scalars(select(Product).where(Product.id.in_(src_pids)))
        }
        if src_pids
        else {}
    )
    cat_ids = sorted({int(p.category_id) for p in products_by_id.values() if p.category_id is not None})
    categories_by_id = (
        {
            int(c.id): c
            for c in session.scalars(select(ProductCategory).where(ProductCategory.id.in_(cat_ids)))
        }
        if cat_ids
        else {}
    )
    profiles_by_pid = (
        {
            int(pr.product_id): pr
            for pr in session.scalars(
                select(CommerceProductProfile).where(
                    CommerceProductProfile.source_namespace == ns,
                    CommerceProductProfile.product_id.in_(src_pids),
                )
            )
        }
        if src_pids
        else {}
    )
    variants_by_id = (
        {
            int(v.id): v
            for v in session.scalars(select(ProductVariant).where(ProductVariant.id.in_(src_vids)))
        }
        if src_vids
        else {}
    )
    branch_listings_by_pid = (
        {
            int(bl_row.product_id): bl_row
            for bl_row in session.scalars(
                select(CommerceBranchListing).where(
                    CommerceBranchListing.source_namespace == ns,
                    CommerceBranchListing.location_id == loc.id,
                    CommerceBranchListing.product_id.in_(src_pids),
                )
            )
        }
        if src_pids
        else {}
    )
    sellable_by_loc_pid = (
        compute_online_sellable_qty_map(
            session,
            source_namespace=ns,
            location_ids=[int(loc.id)],
            product_ids=src_pids,
            min_shelf_life_by_product={
                pid: int(pr.min_shelf_life_days or 0) for pid, pr in profiles_by_pid.items()
            },
        )
        if src_pids
        else {}
    )
    for src_pid, src_vid, src_vkey, src_qty in source_entries:
        prod = products_by_id.get(src_pid)
        cat = categories_by_id.get(int(prod.category_id)) if prod and prod.category_id else None
        prof = profiles_by_pid.get(src_pid)
        if prod is None or prof is None or prod.status != "ACTIVE" or not prof.is_published_online:
            blocking.append("Một số sản phẩm trong đơn hiện không còn mở bán.")
            continue
        variant = variants_by_id.get(src_vid) if src_vid else None
        price = resolve_online_price(
            price_book,
            product=prod,
            variant=variant,
            category_name=cat.name if cat else None,
            location_db_id=int(loc.id),
            active_campaigns=active_campaigns,
        )
        pack_reason = _pack_block_reason(prod, variant, src_vkey, price)
        if price is None or pack_reason is not None:
            blocking.append(pack_reason or missing_price_message(prod, variant))
            continue
        bl = branch_listings_by_pid.get(int(prod.id))
        if bl is not None and not bl.is_listed:
            blocking.append(f"Sản phẩm '{prod.product_name}' hiện không mở bán tại {loc.location_name}.")
        min_q = max(1, int(prof.min_order_qty or 1))
        max_q = max(min_q, int(prof.max_order_qty or 50))
        step_q = max(1, int(prof.qty_step or 1))
        if src_qty < min_q or src_qty > max_q or (src_qty - min_q) % step_q != 0:
            blocking.append(
                f"Sản phẩm '{prod.product_name}' cần đặt từ {min_q} đến {max_q} đơn vị (bước {step_q})."
            )
        if bl is not None and src_qty > int(bl.max_qty_per_order):
            blocking.append(
                f"Sản phẩm '{prod.product_name}' giới hạn tối đa {bl.max_qty_per_order} đơn vị/đơn tại cửa hàng này."
            )

        factor = pack_factor(variant) or 1
        pricing = price.pricing
        unit_price = Decimal(pricing.sale_price_vnd)
        base_qty = int(src_qty) * factor
        line_sub = unit_price * Decimal(src_qty)
        subtotal += line_sub

        sellable = int(sellable_by_loc_pid.get((int(loc.id), int(prod.id)), 0))
        prepared_lines.append(
            {
                "product": prod,
                "category_name": cat.name if cat else None,
                "profile": prof,
                "variant": variant,
                "bl": bl,
                "factor": factor,
                "quantity": int(src_qty),
                "base_quantity": base_qty,
                "unit_price_vnd": unit_price,
                "original_unit_price_vnd": Decimal(pricing.original_price_vnd),
                "price_source": price.listed.source,
                "applied_price_list_name": price.listed.list_name,
                "promo_discount_pct": pricing.discount_percent if pricing.is_discounted else Decimal("0"),
                "promo_discount_vnd": Decimal(pricing.discount_amount_vnd * int(src_qty))
                if pricing.is_discounted
                else Decimal("0"),
                "unit_promo_discount_vnd": int(pricing.discount_amount_vnd) if pricing.is_discounted else 0,
                "applied_campaign_id": pricing.applied_campaign_id if pricing.is_discounted else None,
                "applied_campaign_code": pricing.applied_campaign_code if pricing.is_discounted else None,
                "line_subtotal_vnd": line_sub,
                "sellable_qty": sellable,
            }
        )

    eff_coupon = coupon_code if coupon_code is not None else (None if buy_now_item is not None else cart.applied_coupon_code)
    discount_vnd, campaign_id, applied_code, coupon_msg = _resolve_coupon_discount(
        session,
        source_namespace=ns,
        coupon_code=eff_coupon,
        subtotal_vnd=subtotal,
        location_id=int(loc.id),
        line_items=prepared_lines,
        customer_account_id=customer.id,
        lock_for_update=lock_coupon,
    )

    # Apportion order-level discount proportionally across lines so partial refunds never exceed net paid.
    remaining_disc = discount_vnd
    total_tax = Decimal("0")
    diagnoses: list[CheckoutLineDiagnosis] = []
    checkout_prod_ids = sorted({int(pl["product"].id) for pl in prepared_lines})
    needed_by_product: dict[int, int] = {}
    for pl in prepared_lines:
        pid = int(pl["product"].id)
        needed_by_product[pid] = needed_by_product.get(pid, 0) + int(pl["base_quantity"])
    checkout_thumbs = _load_thumb_maps(
        session,
        source_namespace=ns,
        product_ids=checkout_prod_ids,
    )
    lacking = {
        int(pl["product"].id): needed_by_product[int(pl["product"].id)]
        for pl in prepared_lines
        if int(pl["sellable_qty"]) < needed_by_product[int(pl["product"].id)]
    }
    need_other_stores_lookup = bool(lacking) or bool(blocking) or fulfillment_mode in (
        "TRANSFER_PICKUP",
        "PREORDER_PICKUP",
    )
    other_places = (
        sending_stores(
            session,
            source_namespace=ns,
            destination_id=int(loc.id),
            units=needed_by_product,
            shelf_life={int(pl["product"].id): int(pl["profile"].min_shelf_life_days or 0) for pl in prepared_lines},
        )
        if need_other_stores_lookup and needed_by_product
        else []
    )
    # The goods of one order travel together, so one place has to have everything the store lacks.
    one_place_has_all = bool(lacking) and any(
        all(s.available[pid] >= qty for pid, qty in lacking.items()) for s in other_places
    )
    can_preorder = bool(lacking) and all(
        pl["profile"].allow_preorder or (pl["bl"] is not None and pl["bl"].allow_preorder_local)
        for pl in prepared_lines
        if int(pl["product"].id) in lacking
    )
    pickup_open = cfg is None or bool(cfg.pickup_enabled)
    scheduled_mode: str | None = None
    if lacking and pickup_open:
        if one_place_has_all and is_fulfillment_mode_open("TRANSFER_PICKUP"):
            scheduled_mode = "TRANSFER_PICKUP"
        elif can_preorder and is_fulfillment_mode_open("PREORDER_PICKUP"):
            scheduled_mode = "PREORDER_PICKUP"
    if other_places:
        online_cfgs = {
            int(c.location_id): c
            for c in session.scalars(select(CommerceStoreConfig).where(CommerceStoreConfig.source_namespace == ns))
        }
        other_online_stores = [
            o
            for o in (s.location for s in other_places)
            if o.location_type == "STORE"
            and (online_cfgs.get(int(o.id)) is None or online_cfgs[int(o.id)].is_online_enabled)
        ]
    else:
        other_online_stores = []
    non_stock_blocking = list(blocking)
    eligible_disc_indices = [
        i for i, pl in enumerate(prepared_lines) if pl.get("coupon_eligible")
    ] or list(range(len(prepared_lines)))
    eligible_disc_subtotal = sum(
        (prepared_lines[i]["line_subtotal_vnd"] for i in eligible_disc_indices),
        Decimal("0"),
    )
    last_eligible_idx = eligible_disc_indices[-1] if eligible_disc_indices else -1
    eligible_disc_set = set(eligible_disc_indices)
    for idx, pl in enumerate(prepared_lines):
        prod = pl["product"]
        prof = pl["profile"]
        bl = pl["bl"]
        if discount_vnd > 0 and eligible_disc_subtotal > 0 and idx in eligible_disc_set:
            if idx == last_eligible_idx:
                ldisc = remaining_disc
            else:
                ldisc = min(
                    remaining_disc,
                    _round_vnd(discount_vnd * pl["line_subtotal_vnd"] / eligible_disc_subtotal),
                )
                remaining_disc -= ldisc
        else:
            ldisc = Decimal("0")
        after_disc = max(Decimal("0"), pl["line_subtotal_vnd"] - ldisc)
        tax_rate = Decimal(str(prof.tax_rate_pct or 0))
        ltax = _round_vnd(after_disc * tax_rate / Decimal("100"))
        lnet = after_disc + ltax
        total_tax += ltax
        pl["line_discount_vnd"] = ldisc
        pl["line_tax_vnd"] = ltax
        pl["line_net_vnd"] = lnet

        sellable = int(pl["sellable_qty"])
        needed_q = needed_by_product[int(prod.id)]
        if sellable >= needed_q:
            lstatus = "OK_IN_STOCK"
            lnote = f"Sẵn hàng tại {loc.location_name} (khả dụng {quantity_label(sellable, unit=prod.unit)})."
        else:
            if any(s.available[int(prod.id)] >= needed_q for s in other_places):
                lstatus = "TRANSFER_AVAILABLE"
                lnote = (
                    "Chi nhánh này thiếu hàng nhưng có thể chuyển về từ nơi khác."
                    if scheduled_mode == "TRANSFER_PICKUP"
                    else "Chi nhánh này thiếu hàng; chi nhánh khác vẫn còn, vui lòng đổi chi nhánh."
                )
                if fulfillment_mode in ("PICKUP_IN_STOCK", "DELIVERY"):
                    blocking.append(
                        f"'{prod.product_name}' thiếu hàng tại {loc.location_name}; vui lòng đổi chi nhánh"
                        + (
                            ", bỏ sản phẩm hoặc chọn Chuyển về cửa hàng bạn chọn."
                            if scheduled_mode == "TRANSFER_PICKUP"
                            else " hoặc bỏ sản phẩm khỏi giỏ."
                        )
                    )
                elif fulfillment_mode == "PREORDER_PICKUP" and not (
                    prof.allow_preorder or (bl is not None and bl.allow_preorder_local)
                ):
                    blocking.append(f"'{prod.product_name}' không nhận đặt trước; vui lòng đặt riêng sản phẩm này.")
            elif is_fulfillment_mode_open("PREORDER_PICKUP") and (
                prof.allow_preorder or (bl is not None and bl.allow_preorder_local)
            ):
                lstatus = "PREORDER_ELIGIBLE"
                lnote = "Toàn chuỗi tạm hết hàng; có thể gửi yêu cầu đặt trước (chưa thu tiền ngay)."
                if fulfillment_mode in ("PICKUP_IN_STOCK", "DELIVERY", "TRANSFER_PICKUP"):
                    blocking.append(
                        f"'{prod.product_name}' tạm hết hàng toàn chuỗi; vui lòng chuyển sang Đặt trước hoặc bỏ khỏi giỏ."
                    )
            else:
                lstatus = "UNAVAILABLE"
                lnote = "Hiện không đủ tồn kho khả dụng để đặt mua."
                blocking.append(f"'{prod.product_name}' hiện không đủ hàng khả dụng.")

        variant_row = pl["variant"]
        unit_lbl = variant_row.selling_unit if variant_row else prod.unit
        var_name = variant_row.variant_name if variant_row else None
        line_img, line_photo_status = _line_photo(prod, variant_row, checkout_thumbs)
        line_specs = _build_public_item_specs(
            profile=prof,
            product=prod,
            category_name=pl["category_name"],
            unit_label=unit_lbl,
            variant_name=var_name,
        )
        diagnoses.append(
            CheckoutLineDiagnosis(
                product_sku=prod.external_product_id,
                product_code=(variant or prod).product_code,
                slug=prof.slug if prof else None,
                product_name=prod.product_name,
                category=pl["category_name"],
                brand_name=prod.brand_name,
                pack_spec=prod.pack_spec or prod.unit,
                variant_id=variant_row.public_id if variant_row else None,
                variant_name=var_name,
                unit_label=unit_lbl,
                image_url=line_img,
                photo_status=line_photo_status,
                specifications=line_specs,
                quantity=int(pl["quantity"]),
                base_quantity=int(pl["base_quantity"]),
                quantity_label_vi=quantity_label(
                    int(pl["quantity"]), unit=unit_lbl, factor=pl["factor"], base_unit=prod.unit, pack_spec=prod.pack_spec
                ),
                base_quantity_label_vi=base_quantity_label(int(pl["quantity"]), factor=pl["factor"], base_unit=prod.unit),
                unit_price_vnd=int(pl["unit_price_vnd"]),
                original_unit_price_vnd=int(pl["original_unit_price_vnd"])
                if int(pl["original_unit_price_vnd"]) > int(pl["unit_price_vnd"])
                else None,
                promo_discount_pct=float(pl["promo_discount_pct"]),
                promo_discount_vnd=int(pl["promo_discount_vnd"]),
                line_subtotal_vnd=int(pl["line_subtotal_vnd"]),
                line_discount_vnd=int(ldisc),
                line_tax_vnd=int(ltax),
                line_net_vnd=int(lnet),
                sellable_qty=sellable,
                status=lstatus,  # type: ignore[arg-type]
                note_vi=lnote,
            )
        )

    if fulfillment_mode == "TRANSFER_PICKUP" and lacking and not one_place_has_all and not blocking:
        blocking.append("Không có chi nhánh nào đủ tất cả sản phẩm còn thiếu để chuyển về; vui lòng tách đơn.")

    alt_branches = [
        {"location_id": s.location.public_id, "location_name": s.location.location_name}
        for s in sorted(other_places, key=lambda s: int(s.location.id))
        if s.covers_all and s.location in other_online_stores
    ]

    # Validate optional delivery/pickup time slot in Vietnam time (UTC+7)
    resolved_slot_date: date | None = None
    resolved_slot_code: str | None = None
    resolved_slot_label: str | None = None
    if delivery_slot_date is not None or (delivery_slot_code and delivery_slot_code.strip()):
        try:
            resolved_slot_date, resolved_slot_code, resolved_slot_label = validate_and_resolve_time_slot(
                location=loc,
                store_config=cfg,
                slot_date=delivery_slot_date,
                slot_code=delivery_slot_code,
            )
        except AppServiceError as exc:
            blocking.append(exc.message)
            non_stock_blocking.append(exc.message)

    # Server-side loyalty redemption calculation (never trusts client amounts)
    loyalty_acct = get_or_create_loyalty_account_in_tx(
        session,
        source_namespace=ns,
        tenant_id=customer.tenant_id,
        customer_account_id=int(customer.id),
        lock_for_update=False,
    )
    merch_after_coupon = max(Decimal("0"), subtotal - discount_vnd)
    loyalty_avail = int(loyalty_acct.points_balance)
    loyalty_max_pts = compute_max_redeemable_points(
        points_balance=loyalty_avail,
        merchandise_after_coupon_vnd=merch_after_coupon,
    )
    req_pts = max(0, int(redeem_points or 0))
    if req_pts > loyalty_avail:
        msg_loy = f"Số dư điểm thưởng hiện tại ({loyalty_avail} điểm) không đủ để đổi {req_pts} điểm."
        blocking.append(msg_loy)
        non_stock_blocking.append(msg_loy)
        eff_redeem_pts = 0
    elif req_pts > loyalty_max_pts:
        msg_loy = f"Đơn hàng này chỉ được đổi tối đa {loyalty_max_pts} điểm (tối đa 20% giá trị hàng hóa)."
        blocking.append(msg_loy)
        non_stock_blocking.append(msg_loy)
        eff_redeem_pts = 0
    else:
        eff_redeem_pts = req_pts
    loyalty_disc_vnd = points_to_vnd(eff_redeem_pts)
    net_merch_for_earn = max(Decimal("0"), merch_after_coupon - loyalty_disc_vnd)
    est_earn_pts = estimate_earn_points(net_merch_for_earn)

    total_payable = max(Decimal("0"), subtotal - discount_vnd - loyalty_disc_vnd + total_tax + shipping_fee)
    requires_pay_now = fulfillment_mode in ("PICKUP_IN_STOCK", "DELIVERY")

    issued_quote: CommerceShippingQuote | None = None
    if issue_preview_quote and geo_eligible and len(prepared_lines) > 0:
        issued_quote = issue_shipping_quote_in_tx(
            session,
            source_namespace=ns,
            tenant_id=customer.tenant_id,
            customer_account_id=customer.id,
            cart_id=cart.id,
            cart_fingerprint=cart_fp,
            location=loc,
            store_config=cfg,
            fulfillment_mode=fulfillment_mode,
            address=addr,
            invalidate_previous=True,
        )
        distance_m = int(issued_quote.distance_m)
        extra_km = int(issued_quote.chargeable_extra_km)
        shipping_fee = Decimal(issued_quote.shipping_fee_vnd)
        total_payable = max(Decimal("0"), subtotal - discount_vnd - loyalty_disc_vnd + total_tax + shipping_fee)

    resp = CheckoutPreviewResponse(
        can_place_order=(len(blocking) == 0 and len(prepared_lines) > 0),
        requires_payment_now=requires_pay_now,
        location_id=loc.public_id,
        location_name=loc.location_name,
        fulfillment_mode=fulfillment_mode,
        lines=diagnoses,
        subtotal_vnd=int(subtotal),
        discount_vnd=int(discount_vnd),
        shipping_fee_vnd=int(shipping_fee),
        tax_vnd=int(total_tax),
        total_payable_vnd=int(total_payable),
        coupon_applied=applied_code,
        coupon_message_vi=coupon_msg,
        shipping_quote_id=issued_quote.public_id if issued_quote else shipping_quote_id,
        shipping_quote_expires_at=issued_quote.expires_at if issued_quote else None,
        shipping_policy_version=int(issued_quote.policy_version) if issued_quote else int(policy.version_number),
        shipping_distance_basis=issued_quote.distance_basis if issued_quote else policy.distance_basis,
        shipping_distance_m=distance_m,
        shipping_distance_km=round(distance_m / 1000.0, 2) if distance_m is not None else None,
        shipping_chargeable_extra_km=extra_km,
        shipping_policy_summary_vi=pol_summary,
        delivery_slot_date=resolved_slot_date.isoformat() if resolved_slot_date else None,
        delivery_slot_code=resolved_slot_code,
        delivery_slot_label_vi=resolved_slot_label,
        loyalty_available_points=loyalty_avail,
        loyalty_max_redeemable_points=loyalty_max_pts,
        loyalty_points_redeemed=eff_redeem_pts,
        loyalty_discount_vnd=int(loyalty_disc_vnd),
        loyalty_estimated_earn_points=est_earn_pts,
        blocking_reasons_vi=blocking,
        alternative_branches=alt_branches,
        scheduled_pickup_mode=scheduled_mode,  # type: ignore[arg-type]
    )
    return resp, loc, cfg, prepared_lines, addr, campaign_id, cart_fp, non_stock_blocking


def preview_checkout(
    session: Session,
    *,
    customer: CustomerPrincipal,
    payload: CheckoutPreviewRequest,
) -> CheckoutPreviewResponse:
    assert_fulfillment_mode_open(payload.fulfillment_mode)
    preview, _loc, _cfg, _lines, _addr, _camp, _fp, _nsb = _evaluate_checkout(
        session,
        customer=customer,
        location_public_id=payload.location_id,
        fulfillment_mode=payload.fulfillment_mode,
        address_id=payload.address_id,
        coupon_code=payload.coupon_code,
        shipping_quote_id=payload.shipping_quote_id,
        buy_now_item=payload.buy_now_item,
        selected_cart_item_ids=payload.selected_cart_item_ids,
        delivery_slot_date=payload.delivery_slot_date,
        delivery_slot_code=payload.delivery_slot_code,
        redeem_points=payload.redeem_points,
        lock_coupon=False,
        issue_preview_quote=True,
    )
    session.commit()
    return preview


def create_checkout_shipping_quote(
    session: Session,
    *,
    customer: CustomerPrincipal,
    location_public_id: str,
    fulfillment_mode: FulfillmentMode,
    address_id: str | None,
    buy_now_item: BuyNowItemInput | None = None,
    selected_cart_item_ids: list[int] | None = None,
) -> dict[str, Any]:
    assert_fulfillment_mode_open(fulfillment_mode)
    ns = customer.source_namespace
    loc = session.scalar(
        select(OrgLocation).where(
            OrgLocation.source_namespace == ns,
            OrgLocation.public_id == location_public_id.strip(),
            OrgLocation.status == "ACTIVE",
            OrgLocation.is_system_unknown.is_(False),
            OrgLocation.location_type == "STORE",
        )
    )
    if loc is None:
        raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy cơ sở bán hàng đang hoạt động.")
    cfg = session.scalar(
        select(CommerceStoreConfig).where(
            CommerceStoreConfig.source_namespace == ns,
            CommerceStoreConfig.location_id == loc.id,
        )
    )
    if cfg is not None and (not cfg.is_online_enabled or not cfg.accepting_new_orders):
        raise AppServiceError(409, "STORE_NOT_ACCEPTING_ORDERS", f"Cơ sở {loc.location_name} hiện tạm ngừng nhận đơn trực tuyến.")
    addr: StorefrontCustomerAddress | None = None
    if address_id:
        addr = session.scalar(
            select(StorefrontCustomerAddress).where(
                StorefrontCustomerAddress.public_id == address_id.strip(),
                StorefrontCustomerAddress.customer_account_id == customer.id,
            )
        )
        if addr is None:
            raise AppServiceError(404, "ADDRESS_NOT_FOUND", "Không tìm thấy địa chỉ giao hàng.")
    cart = _get_or_create_cart(session, customer)
    if buy_now_item is not None:
        src = _resolve_buy_now_source_items(session, ns=ns, buy_now_item=buy_now_item)
        cart_fp = compute_cart_fingerprint([(pid, vkey, qty) for pid, _vid, vkey, qty in src])
    else:
        cart_items = _resolve_cart_items_for_checkout(
            session,
            cart_id=int(cart.id),
            selected_cart_item_ids=selected_cart_item_ids,
        )
        cart_fp = compute_cart_fingerprint(
            [(int(ci.product_id), ci.variant_key, int(ci.quantity)) for ci in cart_items]
        )
    policy = get_or_create_active_shipping_policy(session, source_namespace=ns, tenant_id=customer.tenant_id)
    pol_summary = serialize_shipping_policy(policy)["summary_vi"]
    q_row = issue_shipping_quote_in_tx(
        session,
        source_namespace=ns,
        tenant_id=customer.tenant_id,
        customer_account_id=customer.id,
        cart_id=cart.id,
        cart_fingerprint=cart_fp,
        location=loc,
        store_config=cfg,
        fulfillment_mode=fulfillment_mode,
        address=addr,
        invalidate_previous=True,
    )
    session.commit()
    return {
        "quote_id": q_row.public_id,
        "location_id": loc.public_id,
        "location_name": loc.location_name,
        "fulfillment_mode": q_row.fulfillment_mode,
        "policy_version": int(q_row.policy_version),
        "distance_basis": q_row.distance_basis,
        "distance_m": int(q_row.distance_m),
        "distance_km": round(int(q_row.distance_m) / 1000.0, 2),
        "chargeable_extra_km": int(q_row.chargeable_extra_km),
        "shipping_fee_vnd": int(q_row.shipping_fee_vnd),
        "expires_at": q_row.expires_at.isoformat(),
        "policy_summary_vi": pol_summary,
    }


def create_checkout_order(
    session: Session,
    *,
    settings: Settings,
    customer: CustomerPrincipal,
    payload: CheckoutCreateOrderRequest,
) -> CommerceOrderPublic:
    ns = customer.source_namespace
    session.execute(text("SET LOCAL lock_timeout = '8s'"))
    # Serialize concurrent double-clicks / browser refreshes carrying the same (ns, customer_id, idempotency_key).
    idemp_tag = f"com_checkout_idemp:{ns}:{customer.id}:{payload.idempotency_key}"
    idemp_lock_key = int.from_bytes(hashlib.sha256(idemp_tag.encode("utf-8")).digest()[:8], "big", signed=True)
    session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": idemp_lock_key})

    existing = session.scalar(
        select(CommerceOrder).where(
            CommerceOrder.source_namespace == ns,
            CommerceOrder.customer_account_id == customer.id,
            CommerceOrder.idempotency_key == payload.idempotency_key,
        )
    )
    if existing is not None:
        return serialize_order_public(session, settings=settings, order=existing, include_pickup_code=True)
    assert_fulfillment_mode_open(payload.fulfillment_mode)

    from app.modules.commerce.bank_transfer_service import validate_requested_payment_method

    selected_method = validate_requested_payment_method(settings, payload.payment_method)
    is_immediate_pay = payload.fulfillment_mode in ("PICKUP_IN_STOCK", "DELIVERY")

    preview, loc, cfg, prepared_lines, addr, campaign_id, cart_fp, non_stock_blocking = _evaluate_checkout(
        session,
        customer=customer,
        location_public_id=payload.location_id,
        fulfillment_mode=payload.fulfillment_mode,
        address_id=payload.address_id,
        coupon_code=payload.coupon_code,
        shipping_quote_id=payload.shipping_quote_id,
        buy_now_item=payload.buy_now_item,
        selected_cart_item_ids=payload.selected_cart_item_ids,
        delivery_slot_date=payload.delivery_slot_date,
        delivery_slot_code=payload.delivery_slot_code,
        redeem_points=payload.redeem_points,
        lock_coupon=False,
        issue_preview_quote=False,
    )
    if not is_immediate_pay:
        # Nothing is held yet for these orders, so no later stock check would catch goods that nobody can supply.
        non_stock_blocking = list(preview.blocking_reasons_vi)
    if non_stock_blocking or not prepared_lines:
        raise AppServiceError(
            409,
            "CHECKOUT_NOT_ELIGIBLE",
            non_stock_blocking[0]
            if non_stock_blocking
            else (preview.blocking_reasons_vi[0] if preview.blocking_reasons_vi else "Không thể tạo đơn hàng."),
            details=non_stock_blocking or preview.blocking_reasons_vi or None,
        )
    if payload.fulfillment_mode == "DELIVERY" and not payload.shipping_quote_id:
        raise AppServiceError(
            409,
            "SHIPPING_QUOTE_REQUIRED",
            "Vui lòng tính và xác nhận phí giao hàng từ địa chỉ đã kiểm chứng trước khi đặt đơn.",
        )

    # Lock StockBalance rows deterministically in (location_id, product_id) order BEFORE coupon/quote locks & order insert!
    prelocked_balances = None
    if is_immediate_pay:
        needed_by_product: dict[int, int] = {}
        shelf_by_product: dict[int, int] = {}
        names_by_product: dict[int, str] = {}
        for pl in prepared_lines:
            pid = int(pl["product"].id)
            needed_by_product[pid] = needed_by_product.get(pid, 0) + int(pl["base_quantity"])
            shelf_by_product[pid] = int(pl["profile"].min_shelf_life_days or 0)
            names_by_product[pid] = str(pl["product"].product_name)
        try:
            prelocked_balances = lock_and_verify_sellable_stock_in_tx(
                session,
                source_namespace=ns,
                location_id=int(loc.id),
                needed_by_product=needed_by_product,
                min_shelf_life_by_product=shelf_by_product,
                product_names_by_id=names_by_product,
            )
        except AppServiceError as exc:
            if exc.error_code == "OUT_OF_STOCK" and preview.alternative_branches:
                alt_names = ", ".join(b["location_name"] for b in preview.alternative_branches[:3])
                extra_details = list(exc.details or [])
                extra_details.append(f"Gợi ý cơ sở khác đang còn hàng: {alt_names}.")
                raise AppServiceError(
                    409,
                    "OUT_OF_STOCK",
                    OUT_OF_STOCK_MESSAGE_VI,
                    details=extra_details,
                ) from exc
            raise
    elif not preview.can_place_order:
        raise AppServiceError(
            409,
            "OUT_OF_STOCK",
            OUT_OF_STOCK_MESSAGE_VI,
            details=preview.blocking_reasons_vi or None,
        )

    # Now safely lock MarketingCoupon / MarketingCampaign / StorefrontCustomerVoucher AFTER StockBalance (eliminating AB-BA deadlock).
    if preview.coupon_applied:
        locked_disc, locked_camp_id, locked_code, locked_msg = _resolve_coupon_discount(
            session,
            source_namespace=ns,
            coupon_code=preview.coupon_applied,
            subtotal_vnd=Decimal(preview.subtotal_vnd),
            location_id=int(loc.id),
            line_items=prepared_lines,
            customer_account_id=customer.id,
            lock_for_update=True,
        )
        if locked_code != preview.coupon_applied or int(locked_disc) != int(preview.discount_vnd):
            raise AppServiceError(
                409,
                "COUPON_NO_LONGER_VALID",
                locked_msg or "Mã ưu đãi vừa thay đổi hiệu lực hoặc đã hết lượt sử dụng. Vui lòng kiểm tra lại tổng đơn.",
            )
        campaign_id = locked_camp_id

    locked_quote: CommerceShippingQuote | None = None
    if payload.shipping_quote_id:
        locked_quote = validate_and_lock_quote_for_order_in_tx(
            session,
            source_namespace=ns,
            customer_account_id=customer.id,
            quote_public_id=payload.shipping_quote_id,
            cart_fingerprint=cart_fp,
            location=loc,
            store_config=cfg,
            fulfillment_mode=payload.fulfillment_mode,
            address=addr,
        )

    now = _now()
    env_mode = (
        "LIVE_PRODUCTION"
        if (
            settings.vnpay_live_enabled
            or (
                selected_method == "BANK_TRANSFER_MANUAL"
                and (settings.api_env == "production" or settings.sepay_enabled)
            )
        )
        else "SANDBOX_TEST"
    )
    order_status = "AWAITING_PAYMENT" if is_immediate_pay else "DRAFT_PREORDER"
    payment_status = "UNPAID" if is_immediate_pay else "NOT_PAYABLE_YET"
    fulfillment_status = (
        "AWAITING_CONFIRMATION"
        if is_immediate_pay
        else ("WAITING_STOCK_TRANSFER" if payload.fulfillment_mode == "TRANSFER_PICKUP" else "WAITING_PREORDER_SUPPLY")
    )

    eff_shipping_fee = (
        Decimal(locked_quote.shipping_fee_vnd)
        if locked_quote is not None
        else Decimal(preview.shipping_fee_vnd)
    )
    eff_dist_m = (
        int(locked_quote.distance_m)
        if locked_quote is not None
        else (int(preview.shipping_distance_m) if preview.shipping_distance_m is not None else 0)
    )
    eff_extra_km = (
        int(locked_quote.chargeable_extra_km)
        if locked_quote is not None
        else int(preview.shipping_chargeable_extra_km or 0)
    )
    eff_pol_ver = (
        int(locked_quote.policy_version)
        if locked_quote is not None
        else int(preview.shipping_policy_version or 1)
    )
    eff_dist_basis = (
        locked_quote.distance_basis
        if locked_quote is not None
        else (preview.shipping_distance_basis or "HAVERSINE_GEODESIC")
    )
    eff_loyalty_points = int(preview.loyalty_points_redeemed or 0)
    eff_loyalty_disc = Decimal(preview.loyalty_discount_vnd or 0)
    eff_total_payable = max(
        Decimal("0"),
        Decimal(preview.subtotal_vnd)
        - Decimal(preview.discount_vnd)
        - eff_loyalty_disc
        + Decimal(preview.tax_vnd)
        + eff_shipping_fee,
    )
    if payload.expected_total_vnd is not None and int(eff_total_payable) != payload.expected_total_vnd:
        raise AppServiceError(
            409,
            "PRICE_CHANGED",
            f"Tổng tiền vừa đổi từ {payload.expected_total_vnd:,} ₫ thành {int(eff_total_payable):,} ₫ vì giá hoặc ưu đãi "
            "đã cập nhật. Vui lòng xem lại đơn rồi xác nhận lần nữa.".replace(",", "."),
        )

    shipping_snap: str | None = None
    if addr is not None or payload.fulfillment_mode != "DELIVERY":
        snap_obj: dict[str, Any] = {
            "store_location_id": loc.public_id,
            "store_location_code": loc.location_code,
            "store_location_name": loc.location_name,
            "store_address": loc.normalized_address or loc.address,
            "distance_m": eff_dist_m,
            "distance_km": round(eff_dist_m / 1000.0, 2),
            "distance_basis": eff_dist_basis,
            "chargeable_extra_km": eff_extra_km,
            "shipping_fee_vnd": int(eff_shipping_fee),
            "policy_version": eff_pol_ver,
        }
        if addr is not None:
            snap_obj.update(
                {
                    "label": addr.label,
                    "recipient_name": addr.recipient_name,
                    "recipient_phone": addr.recipient_phone,
                    "city_name": addr.city_name,
                    "district_name": addr.district_name,
                    "ward_name": addr.ward_name,
                    "street_address": addr.street_address,
                    "normalized_address": addr.normalized_address,
                    "latitude": float(addr.latitude) if addr.latitude is not None else None,
                    "longitude": float(addr.longitude) if addr.longitude is not None else None,
                    "vietmap_ref_id": addr.vietmap_ref_id,
                    "geo_verification_status": addr.geo_verification_status,
                    "address_detail_note": addr.address_detail_note,
                    "delivery_note": addr.delivery_note,
                }
            )
        shipping_snap = json.dumps(snap_obj, ensure_ascii=False)
    invoice_info: str | None = None
    if payload.invoice_requested:
        invoice_info = json.dumps(
            {
                "company_name": payload.invoice_company_name,
                "tax_code": payload.invoice_tax_code,
                "email": payload.invoice_email,
                "address": payload.invoice_address,
            },
            ensure_ascii=False,
        )

    order_code = f"ONL-{now.astimezone(VIETNAM_TZ).strftime('%y%m%d')}-{secrets.token_hex(3).upper()}"
    order = CommerceOrder(
        public_id=f"cord_{secrets.token_hex(10)}",
        order_code=order_code,
        tenant_id=customer.tenant_id,
        source_namespace=ns,
        data_classification="DEMO_SYNTHETIC_DATA" if env_mode == "SANDBOX_TEST" else settings.sales_default_classification,
        environment_mode=env_mode,
        channel="ONLINE_STOREFRONT",
        checkout_source="BUY_NOW" if payload.buy_now_item is not None else "CART",
        customer_account_id=customer.id,
        customer_profile_id=customer.customer_profile_id,
        fulfilling_location_id=loc.id,
        fulfillment_mode=payload.fulfillment_mode,
        selected_payment_method=selected_method,
        order_status=order_status,
        payment_status=payment_status,
        fulfillment_status=fulfillment_status,
        currency="VND",
        subtotal_vnd=Decimal(preview.subtotal_vnd),
        discount_vnd=Decimal(preview.discount_vnd),
        shipping_fee_vnd=eff_shipping_fee,
        tax_vnd=Decimal(preview.tax_vnd),
        total_payable_vnd=eff_total_payable,
        coupon_code=preview.coupon_applied,
        campaign_id=campaign_id,
        delivery_slot_date=date.fromisoformat(preview.delivery_slot_date) if preview.delivery_slot_date else None,
        delivery_slot_code=preview.delivery_slot_code,
        delivery_slot_label_vi=preview.delivery_slot_label_vi,
        loyalty_points_redeemed=eff_loyalty_points,
        loyalty_discount_vnd=eff_loyalty_disc,
        shipping_quote_id=locked_quote.id if locked_quote is not None else None,
        shipping_policy_version=eff_pol_ver,
        shipping_distance_basis=eff_dist_basis,
        shipping_distance_m=eff_dist_m,
        shipping_snapshot_json=shipping_snap,
        customer_note=payload.customer_note,
        invoice_requested=payload.invoice_requested,
        invoice_status="REQUEST_RECORDED_PENDING_EINVOICE_PROVIDER" if payload.invoice_requested else "NONE",
        invoice_info_json=invoice_info,
        idempotency_key=payload.idempotency_key,
        version=1,
        created_at=now,
        updated_at=now,
    )
    session.add(order)
    session.flush()

    # Atomically mark customer's saved voucher as REDEEMED (or auto-claim on direct code entry under FOR UPDATE).
    if preview.coupon_applied:
        consume_customer_voucher_for_order_in_tx(
            session,
            order=order,
            customer_account_id=customer.id,
            now=now,
        )

    # Atomically lock storefront_loyalty_accounts (SELECT ... FOR UPDATE) & deduct redeemed points inside this tx.
    if eff_loyalty_points > 0:
        merch_after_coupon = max(Decimal("0"), Decimal(preview.subtotal_vnd) - Decimal(preview.discount_vnd))
        redeem_points_for_order_in_tx(
            session,
            order=order,
            points_requested=eff_loyalty_points,
            merchandise_after_coupon_vnd=merch_after_coupon,
            now=now,
        )

    if locked_quote is not None:
        locked_quote.status = "CONSUMED"
        locked_quote.consumed_order_id = order.id

    created_items: list[CommerceOrderItem] = []
    for pl in prepared_lines:
        prod = pl["product"]
        variant = pl["variant"]
        oi = CommerceOrderItem(
            order_id=order.id,
            product_id=prod.id,
            variant_id=variant.id if variant else None,
            sku_snapshot=prod.external_product_id,
            product_name_snapshot=prod.product_name,
            category_snapshot=pl["category_name"],
            unit_label_snapshot=(variant.selling_unit if variant else prod.unit),
            unit_conversion_factor=pl["factor"],
            quantity=int(pl["quantity"]),
            base_quantity=int(pl["base_quantity"]),
            unit_price_vnd=pl["unit_price_vnd"],
            original_unit_price_vnd=pl["original_unit_price_vnd"],
            promo_discount_pct=pl["promo_discount_pct"],
            promo_discount_vnd=pl["promo_discount_vnd"],
            applied_campaign_id=pl["applied_campaign_id"],
            applied_campaign_code_snapshot=pl["applied_campaign_code"],
            variant_sku_snapshot=variant.variant_sku if variant else None,
            variant_name_snapshot=variant.variant_name if variant else None,
            pack_spec_snapshot=prod.pack_spec,
            base_unit_snapshot=prod.unit,
            price_source_snapshot=pl["price_source"],
            applied_price_list_name_snapshot=pl["applied_price_list_name"],
            line_subtotal_vnd=pl["line_subtotal_vnd"],
            line_discount_vnd=pl["line_discount_vnd"],
            line_tax_vnd=pl["line_tax_vnd"],
            line_net_vnd=pl["line_net_vnd"],
        )
        session.add(oi)
        created_items.append(oi)
    session.flush()

    hold_duration = resolve_reservation_hold_duration(settings, payment_method=selected_method)
    if is_immediate_pay:
        reserve_stock_for_order_in_tx(
            session,
            order=order,
            order_items=created_items,
            hold_duration=hold_duration,
            prelocked_balances=prelocked_balances,
        )

    hold_minutes = max(1, int(hold_duration.total_seconds() // 60))
    session.add(
        CommerceOrderEvent(
            order_id=order.id,
            actor_type="CUSTOMER",
            actor_ref_id=customer.public_id,
            event_type="ORDER_PLACED",
            summary_vi=(
                f"Đã tạo đơn và giữ tồn kho trong {hold_minutes} phút chờ thanh toán."
                if is_immediate_pay
                else "Đã gửi yêu cầu đặt hàng/đặt trước chờ cửa hàng xác nhận lịch giao (chưa thu tiền)."
            ),
            created_at=now,
        )
    )
    session.add(
        CommerceOutboxEvent(
            public_id=f"cout_{secrets.token_hex(10)}",
            source_namespace=ns,
            event_type="ORDER_PLACED",
            aggregate_type="COMMERCE_ORDER",
            aggregate_id=order.public_id,
            dedup_key=f"order_placed:{order.public_id}",
            payload_json=json.dumps({"order_code": order.order_code, "mode": order.fulfillment_mode}),
            status="PENDING",
            next_retry_at=now,
            created_at=now,
        )
    )

    # Cart Preservation Policy:
    # - BUY_NOW orders NEVER touch or clear the customer's existing shopping cart.
    # - Immediate-pay orders (AWAITING_PAYMENT / UNPAID with QR screen) KEEP items in the cart until
    #   payment is reported/verified, so backing out from the QR screen never loses the customer's cart!
    # - Non-immediate preorder/transfer requests clear the cart immediately upon submission.
    if payload.buy_now_item is None and not is_immediate_pay:
        cart = _get_or_create_cart(session, customer)
        items_to_clear = _resolve_cart_items_for_checkout(
            session,
            cart_id=int(cart.id),
            selected_cart_item_ids=payload.selected_cart_item_ids,
        )
        for ci in items_to_clear:
            session.delete(ci)
        if payload.selected_cart_item_ids is None:
            cart.applied_coupon_code = None
        cart.updated_at = now
    session.commit()
    invalidate_catalog_cache(ns)
    from app.modules.commerce.order_realtime_bus import notify_order_realtime

    notify_order_realtime(
        source_namespace=ns,
        customer_account_id=order.customer_account_id,
        order_public_id=order.public_id,
        location_id=order.fulfilling_location_id,
        event_type="ORDER_PLACED",
    )
    return serialize_order_public(session, settings=settings, order=order, include_pickup_code=True)


def clear_cart_items_matching_order_in_tx(session: Session, *, order: CommerceOrder) -> int:
    """Clear ordered items from customer's cart ONLY once payment is reported/confirmed (never for BUY_NOW)."""
    if getattr(order, "checkout_source", "CART") == "BUY_NOW":
        return 0
    # Two orders of one customer can be paid at the same moment, or the customer edits the cart meanwhile.
    cart = session.scalar(
        select(CommerceCart)
        .where(
            CommerceCart.source_namespace == order.source_namespace,
            CommerceCart.customer_account_id == order.customer_account_id,
        )
        .with_for_update()
    )
    if cart is None:
        return 0
    ord_items = list(
        session.scalars(select(CommerceOrderItem).where(CommerceOrderItem.order_id == order.id))
    )
    if not ord_items:
        return 0
    cart_rows = list(
        session.scalars(
            select(CommerceCartItem)
            .where(CommerceCartItem.cart_id == cart.id)
            .order_by(CommerceCartItem.id)
            .with_for_update()
        )
    )
    removed = 0
    for oi in ord_items:
        for ci in list(cart_rows):
            if int(ci.product_id) == int(oi.product_id) and (ci.variant_id == oi.variant_id):
                if int(ci.quantity) <= int(oi.quantity):
                    session.delete(ci)
                    cart_rows.remove(ci)
                    removed += 1
                else:
                    ci.quantity = int(ci.quantity) - int(oi.quantity)
                    ci.updated_at = _now()
                    removed += 1
                break
    if order.coupon_code and cart.applied_coupon_code == order.coupon_code:
        cart.applied_coupon_code = None
    cart.updated_at = _now()
    return removed


def return_unpaid_order_to_cart(
    session: Session,
    *,
    customer: CustomerPrincipal,
    order_public_id: str,
) -> dict[str, Any]:
    """Allow customer to leave the QR screen without paying: cancel unpaid hold, release stock & keep items in cart."""
    ns = customer.source_namespace
    order = session.scalar(
        select(CommerceOrder)
        .where(
            CommerceOrder.source_namespace == ns,
            CommerceOrder.public_id == order_public_id,
            CommerceOrder.customer_account_id == customer.id,
        )
        .with_for_update()
    )
    if order is None:
        raise AppServiceError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng của bạn.")
    if order.payment_status == "PAID":
        raise AppServiceError(409, "ORDER_ALREADY_PAID", "Đơn hàng đã thanh toán nên không thể đưa lại về giỏ hàng.")

    btr = session.scalar(
        select(CommerceBankTransferRequest)
        .where(CommerceBankTransferRequest.order_id == order.id)
        .with_for_update()
    )
    if btr is not None and btr.status in ("CUSTOMER_REPORTED", "VERIFIED_PAID", "RECONCILIATION_REQUIRED"):
        raise AppServiceError(
            409,
            "TRANSFER_ALREADY_REPORTED",
            "Đơn hàng đã được báo chuyển khoản hoặc đang đối soát, không thể đưa về giỏ hàng.",
        )

    now = _now()
    ord_items = list(
        session.scalars(select(CommerceOrderItem).where(CommerceOrderItem.order_id == order.id))
    )

    # Ensure every item from this unpaid order is safely inside the customer's cart!
    cart = _get_or_create_cart(session, customer)
    for oi in ord_items:
        variant = session.get(ProductVariant, oi.variant_id) if oi.variant_id else None
        if variant is None and oi.unit_conversion_factor > 1:
            continue  # the pack no longer exists; it must not come back as one base unit
        vkey = variant.public_id if variant else "BASE"
        existing_ci = session.scalar(
            select(CommerceCartItem).where(
                CommerceCartItem.cart_id == cart.id,
                CommerceCartItem.product_id == oi.product_id,
                CommerceCartItem.variant_key == vkey,
            )
        )
        if existing_ci is None:
            session.add(
                CommerceCartItem(
                    cart_id=cart.id,
                    product_id=oi.product_id,
                    variant_id=oi.variant_id,
                    variant_key=vkey,
                    quantity=int(oi.quantity),
                    added_unit_price_vnd=oi.unit_price_vnd,
                    created_at=now,
                    updated_at=now,
                )
            )
    cart.updated_at = now

    if order.order_status in (
        "DRAFT_PREORDER",
        "AWAITING_CUSTOMER_ACCEPT",
        "AWAITING_PAYMENT",
        "PAYMENT_PENDING",
    ) and order.payment_status in ("NOT_PAYABLE_YET", "UNPAID", "FAILED", "PENDING"):
        cancel_unpaid_order_in_tx(
            session,
            order=order,
            release_reason="RETURNED_TO_CART",
            cancel_reason="Khách hàng quay lại giỏ hàng trước khi thanh toán",
            actor_user_id=None,
            now=now,
        )
        session.add(
            CommerceOrderEvent(
                order_id=order.id,
                actor_type="CUSTOMER",
                actor_ref_id=customer.public_id,
                event_type="ORDER_RETURNED_TO_CART",
                summary_vi="Khách hàng chưa thanh toán và quay lại giỏ hàng; tồn kho giữ tạm đã được hoàn trả.",
                created_at=now,
            )
        )

    session.commit()
    invalidate_catalog_cache(ns)
    from app.modules.commerce.order_realtime_bus import notify_order_realtime

    notify_order_realtime(
        source_namespace=ns,
        customer_account_id=order.customer_account_id,
        order_public_id=order.public_id,
        location_id=order.fulfilling_location_id,
        event_type="ORDER_RETURNED_TO_CART",
    )
    cart_view = get_cart_view(session, customer=customer)
    return {
        "order_id": order.public_id,
        "order_status": order.order_status,
        "cart_items_count": cart_view.total_items_count,
        "message_vi": "Sản phẩm vẫn được giữ nguyên trong giỏ hàng của bạn. Bạn có thể điều chỉnh hoặc thanh toán sau.",
    }


def serialize_order_public(
    session: Session,
    *,
    settings: Settings,
    order: CommerceOrder,
    include_pickup_code: bool = False,
) -> CommerceOrderPublic:
    loc = session.get(OrgLocation, order.fulfilling_location_id)
    src_loc = session.get(OrgLocation, order.source_location_id) if order.source_location_id else None
    order_item_rows = list(
        session.scalars(
            select(CommerceOrderItem)
            .where(CommerceOrderItem.order_id == order.id)
            .order_by(CommerceOrderItem.id.asc())
        )
    )
    oi_prod_ids = sorted({int(it.product_id) for it in order_item_rows if it.product_id is not None})
    oi_var_ids = sorted({int(it.variant_id) for it in order_item_rows if it.variant_id is not None})
    products_by_id = (
        {
            int(p.id): p
            for p in session.scalars(select(Product).where(Product.id.in_(oi_prod_ids)))
        }
        if oi_prod_ids
        else {}
    )
    profiles_by_pid = (
        {
            int(pr.product_id): pr
            for pr in session.scalars(
                select(CommerceProductProfile).where(
                    CommerceProductProfile.source_namespace == order.source_namespace,
                    CommerceProductProfile.product_id.in_(oi_prod_ids),
                )
            )
        }
        if oi_prod_ids
        else {}
    )
    variants_by_id = (
        {
            int(v.id): v
            for v in session.scalars(select(ProductVariant).where(ProductVariant.id.in_(oi_var_ids)))
        }
        if oi_var_ids
        else {}
    )
    published_pids = [
        pid
        for pid in oi_prod_ids
        if (prod_obj := products_by_id.get(pid)) is not None
        and prod_obj.status == "ACTIVE"
        and (prof_obj := profiles_by_pid.get(pid)) is not None
        and prof_obj.is_published_online
    ]
    oi_thumbs = _load_thumb_maps(
        session,
        source_namespace=order.source_namespace,
        product_ids=published_pids,
    )
    published_pid_set = set(published_pids)

    items: list[OrderItemPublic] = []
    for it in order_item_rows:
        pid_int = int(it.product_id) if it.product_id is not None else None
        vid_int = int(it.variant_id) if it.variant_id is not None else None
        prod_obj = products_by_id.get(pid_int) if pid_int is not None else None
        prof_obj = profiles_by_pid.get(pid_int) if pid_int is not None else None
        var_obj = variants_by_id.get(vid_int) if vid_int is not None else None
        is_pub = pid_int is not None and pid_int in published_pid_set
        # Orders placed before the snapshot columns existed can only show today's pack description.
        has_snapshot = it.price_source_snapshot is not None
        factor = int(it.unit_conversion_factor)
        pack_spec = it.pack_spec_snapshot if has_snapshot else (prod_obj.pack_spec if prod_obj is not None else None)
        base_unit = it.base_unit_snapshot if has_snapshot else (prod_obj.unit if prod_obj is not None else None)
        item_img, item_photo_status = (
            _line_photo(prod_obj, var_obj, oi_thumbs) if is_pub and prod_obj is not None else (None, "MISSING")
        )
        cat_name = it.category_snapshot
        var_name = it.variant_name_snapshot if has_snapshot else (var_obj.variant_name if var_obj is not None else None)
        item_specs = _build_public_item_specs(
            profile=prof_obj,
            product=prod_obj,
            category_name=cat_name,
            unit_label=it.unit_label_snapshot,
            variant_name=var_name,
            pack_spec=pack_spec,
        )
        items.append(
            OrderItemPublic(
                order_item_id=int(it.id),
                sku=it.sku_snapshot,
                product_code=getattr(var_obj or prod_obj, "product_code", None),
                slug=prof_obj.slug if (is_pub and prof_obj is not None) else None,
                product_name=it.product_name_snapshot,
                category=cat_name,
                brand_name=prod_obj.brand_name if prod_obj is not None else None,
                pack_spec=pack_spec,
                variant_id=var_obj.public_id if var_obj is not None else None,
                variant_name=var_name,
                unit_label=it.unit_label_snapshot,
                image_url=item_img,
                photo_status=item_photo_status,
                specifications=item_specs,
                quantity=int(it.quantity),
                base_quantity=int(it.base_quantity),
                quantity_label_vi=quantity_label(
                    int(it.quantity), unit=it.unit_label_snapshot, factor=factor, base_unit=base_unit, pack_spec=pack_spec
                ),
                base_quantity_label_vi=base_quantity_label(int(it.quantity), factor=factor, base_unit=base_unit),
                unit_price_vnd=int(it.unit_price_vnd),
                original_unit_price_vnd=int(it.original_unit_price_vnd)
                if it.original_unit_price_vnd is not None and int(it.original_unit_price_vnd) > int(it.unit_price_vnd)
                else None,
                promo_discount_pct=float(it.promo_discount_pct or 0),
                promo_discount_vnd=int(it.promo_discount_vnd or 0),
                applied_campaign_code=it.applied_campaign_code_snapshot,
                line_subtotal_vnd=int(it.line_subtotal_vnd),
                line_discount_vnd=int(it.line_discount_vnd),
                line_tax_vnd=int(it.line_tax_vnd),
                line_net_vnd=int(it.line_net_vnd),
                returned_quantity=int(it.returned_quantity),
            )
        )
    events = [
        OrderEventPublic(
            event_type=ev.event_type,
            actor_type=ev.actor_type,
            summary_vi=ev.summary_vi,
            created_at=ev.created_at,
        )
        for ev in session.scalars(
            select(CommerceOrderEvent)
            .where(CommerceOrderEvent.order_id == order.id)
            .order_by(CommerceOrderEvent.created_at.asc(), CommerceOrderEvent.id.asc())
        )
    ]
    from app.modules.commerce.bank_transfer_service import serialize_bank_transfer_public
    from app.modules.commerce.models import (
        CommerceBankTransferRequest,
        CommerceOrderScheduleHistory,
        CommerceOrderServiceReview,
        CommerceReturnRequest,
        CommerceReview,
        StorefrontCustomerAccount,
        StorefrontLoyaltyLedger,
    )
    from app.modules.commerce.schemas import OrderItemReviewPublic, OrderServiceReviewPublic

    btr_row = session.scalar(
        select(CommerceBankTransferRequest).where(CommerceBankTransferRequest.order_id == order.id)
    )
    bank_transfer_info = (
        serialize_bank_transfer_public(btr_row, order=order, settings=settings) if btr_row is not None else None
    )

    schedules = [
        ScheduleProposalPublic(
            schedule_id=sh.public_id,
            version_no=int(sh.version_no),
            proposed_ready_at=sh.proposed_ready_at,
            respond_by=sh.respond_by,
            can_respond=sh.customer_decision == "PENDING" and (sh.respond_by or sh.proposed_ready_at) > _now(),
            reason_vi=sh.reason_vi,
            customer_decision=sh.customer_decision,
            decided_at=sh.decided_at,
            created_at=sh.created_at,
        )
        for sh in session.scalars(
            select(CommerceOrderScheduleHistory)
            .where(CommerceOrderScheduleHistory.order_id == order.id)
            .order_by(CommerceOrderScheduleHistory.version_no.desc())
        )
    ]
    pickup_tok = session.scalar(
        select(CommercePickupToken).where(CommercePickupToken.order_id == order.id)
    )
    plain_code: str | None = None
    if include_pickup_code and pickup_tok is not None and pickup_tok.status == "ACTIVE":
        try:
            plain_code = decrypt_source_secret(pickup_tok.code_ciphertext, settings=settings)
        except Exception:
            plain_code = None

    ship_snap = None
    if order.shipping_snapshot_json:
        try:
            ship_snap = json.loads(order.shipping_snapshot_json)
        except Exception:
            ship_snap = None

    lifecycle_state = resolve_order_lifecycle_state(order)
    ttl_seconds: int | None = None
    if order.reservation_expires_at is not None:
        ttl_seconds = int(
            resolve_reservation_hold_duration(
                settings,
                payment_method=order.selected_payment_method,
            ).total_seconds()
        )

    srv_rev_row = session.scalar(
        select(CommerceOrderServiceReview).where(CommerceOrderServiceReview.order_id == order.id)
    )
    service_review_public: OrderServiceReviewPublic | None = None
    if srv_rev_row is not None:
        cust_acc = session.get(StorefrontCustomerAccount, srv_rev_row.customer_account_id)
        parsed_tags: list[str] = []
        if srv_rev_row.quick_tags_json:
            try:
                raw_t = json.loads(srv_rev_row.quick_tags_json)
                if isinstance(raw_t, list):
                    parsed_tags = [str(x) for x in raw_t if str(x).strip()]
            except Exception:
                parsed_tags = []
        service_review_public = OrderServiceReviewPublic(
            review_id=srv_rev_row.public_id,
            order_id=order.public_id,
            order_code=order.order_code,
            location_id=loc.public_id if loc else None,
            location_name=loc.location_name if loc else None,
            author_display_name=(cust_acc.full_name if cust_acc is not None else "Khách hàng")[:80],
            overall_service_rating=int(srv_rev_row.overall_service_rating),
            packaging_rating=int(srv_rev_row.packaging_rating),
            delivery_speed_rating=int(srv_rev_row.delivery_speed_rating),
            quick_tags=parsed_tags,
            comment_text=srv_rev_row.comment_text,
            store_reply_text=srv_rev_row.store_reply_text,
            store_replied_at=srv_rev_row.store_replied_at,
            created_at=srv_rev_row.created_at,
            updated_at=srv_rev_row.updated_at,
        )

    oi_name_by_id = {int(it.id): it.product_name_snapshot for it in order_item_rows}
    item_reviews_public = [
        OrderItemReviewPublic(
            review_id=rv.public_id,
            order_item_id=int(rv.order_item_id),
            product_name=oi_name_by_id.get(int(rv.order_item_id), "Sản phẩm"),
            rating=int(rv.rating),
            comment_text=rv.comment_text,
            store_reply_text=rv.store_reply_text,
            store_replied_at=rv.store_replied_at,
            created_at=rv.created_at,
        )
        for rv in session.scalars(
            select(CommerceReview)
            .where(CommerceReview.order_id == order.id)
            .order_by(CommerceReview.created_at.asc(), CommerceReview.id.asc())
        )
    ]

    return CommerceOrderPublic(
        order_id=order.public_id,
        order_code=order.order_code,
        environment_mode=order.environment_mode,
        location_id=loc.public_id if loc else "",
        location_name=loc.location_name if loc else "",
        source_location_name=src_loc.location_name if src_loc else None,
        fulfillment_mode=order.fulfillment_mode,  # type: ignore[arg-type]
        checkout_source=getattr(order, "checkout_source", "CART") or "CART",
        selected_payment_method=order.selected_payment_method or "BANK_TRANSFER_MANUAL",
        order_status=order.order_status,
        payment_status=order.payment_status,
        fulfillment_status=order.fulfillment_status,
        lifecycle_state=lifecycle_state,
        lifecycle_label_vi=order_lifecycle_label_vi(order),
        reservation_ttl_seconds=ttl_seconds,
        currency=order.currency,
        subtotal_vnd=int(order.subtotal_vnd),
        discount_vnd=int(order.discount_vnd),
        shipping_fee_vnd=int(order.shipping_fee_vnd),
        tax_vnd=int(order.tax_vnd),
        total_payable_vnd=int(order.total_payable_vnd),
        paid_amount_vnd=int(order.paid_amount_vnd),
        refunded_amount_vnd=int(order.refunded_amount_vnd),
        **read_order_money(session, order).public(),
        coupon_code=order.coupon_code,
        delivery_slot_date=order.delivery_slot_date.isoformat() if getattr(order, "delivery_slot_date", None) else None,
        delivery_slot_code=getattr(order, "delivery_slot_code", None),
        delivery_slot_label_vi=getattr(order, "delivery_slot_label_vi", None),
        loyalty_points_redeemed=int(getattr(order, "loyalty_points_redeemed", 0) or 0),
        loyalty_discount_vnd=int(getattr(order, "loyalty_discount_vnd", 0) or 0),
        loyalty_points_earned=int(
            session.scalar(
                select(func.coalesce(func.sum(StorefrontLoyaltyLedger.points_delta), 0)).where(
                    StorefrontLoyaltyLedger.order_id == order.id,
                    StorefrontLoyaltyLedger.entry_type == "EARN_ORDER",
                )
            )
            or 0
        ),
        shipping_policy_version=order.shipping_policy_version,
        shipping_distance_basis=order.shipping_distance_basis,
        shipping_distance_m=order.shipping_distance_m,
        shipping_distance_km=round(int(order.shipping_distance_m) / 1000.0, 2) if order.shipping_distance_m is not None else None,
        shipping_snapshot=ship_snap,
        customer_note=order.customer_note,
        carrier_name=order.carrier_name,
        tracking_code=order.tracking_code,
        invoice_requested=bool(order.invoice_requested),
        invoice_status=order.invoice_status,
        reservation_expires_at=order.reservation_expires_at,
        promised_ready_at=order.promised_ready_at,
        pickup_ready_at=order.pickup_ready_at,
        pickup_expires_at=order.pickup_expires_at,
        pickup_code=plain_code,
        pickup_code_status=pickup_tok.status if pickup_tok else None,
        cancel_request_status=session.scalar(
            select(CommerceReturnRequest.status)
            .where(
                CommerceReturnRequest.order_id == order.id,
                CommerceReturnRequest.request_type == "CANCEL_BEFORE_SHIP",
            )
            .order_by(CommerceReturnRequest.id.desc())
            .limit(1)
        ),
        bank_transfer=bank_transfer_info,
        items=items,
        events=events,
        schedule_proposals=schedules,
        service_review=service_review_public,
        item_reviews=item_reviews_public,
        created_at=order.created_at,
        updated_at=order.updated_at,
    )
