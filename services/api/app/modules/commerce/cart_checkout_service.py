"""Cart, server-side pricing/coupon calculation, single-store checkout & atomic reservation creation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import json
import secrets
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError
from app.modules.commerce.customer_auth import CustomerPrincipal
from app.modules.commerce.models import (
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
    CommerceStoreConfig,
    StorefrontCustomerAddress,
)
from app.modules.commerce.reservation_service import (
    compute_online_sellable_qty,
    reserve_stock_for_order_in_tx,
)
from app.modules.commerce.schemas import (
    CartItemUpsertRequest,
    CartLineView,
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
from app.modules.marketing.models import MarketingCampaign, MarketingCoupon
from app.modules.organization.models import OrgLocation
from app.modules.products.models import Product, ProductCategory, ProductVariant
from app.modules.sources.security import decrypt_source_secret

VIETNAM_TZ = timezone(timedelta(hours=7))


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _round_vnd(val: Decimal) -> Decimal:
    return val.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _get_or_create_cart(session: Session, customer: CustomerPrincipal) -> CommerceCart:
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
    lock_for_update: bool = False,
) -> tuple[Decimal, int | None, str | None, str | None]:
    """Server-side coupon validation reusing existing MarketingCampaign & MarketingCoupon tables."""
    if not coupon_code or not coupon_code.strip():
        return Decimal("0"), None, None, None
    code = coupon_code.strip().upper()
    c_stmt = select(MarketingCoupon).where(
        MarketingCoupon.source_namespace == source_namespace,
        MarketingCoupon.coupon_code == code,
    )
    if lock_for_update:
        c_stmt = c_stmt.with_for_update()
    coupon = session.scalar(c_stmt)
    if coupon is None or not coupon.is_active:
        return Decimal("0"), None, None, "Mã ưu đãi không tồn tại hoặc đã ngừng áp dụng."
    camp_stmt = select(MarketingCampaign).where(MarketingCampaign.id == coupon.campaign_id)
    if lock_for_update:
        camp_stmt = camp_stmt.with_for_update()
    camp = session.scalar(camp_stmt)
    if camp is None or camp.status != "ACTIVE":
        return Decimal("0"), None, None, "Chương trình khuyến mãi chưa kích hoạt hoặc đã kết thúc."
    if camp.exposure_channel not in ("ONLINE_STOREFRONT", "OMNICHANNEL", "IN_STORE_SIGNAGE", "MEMBER_LOOKUP_MANUAL"):
        return Decimal("0"), None, None, "Mã ưu đãi không áp dụng cho kênh mua online."
    today = _now().astimezone(VIETNAM_TZ).date()
    if today < camp.start_date or today > camp.end_date:
        return Decimal("0"), None, None, "Mã ưu đãi đã hết hạn hoặc chưa tới thời gian áp dụng."
    if camp.usage_limit_total is not None and int(camp.redeemed_orders_count) >= int(camp.usage_limit_total):
        return Decimal("0"), None, None, "Mã ưu đãi đã hết lượt sử dụng."
    if camp.min_order_amount_vnd is not None and subtotal_vnd < Decimal(str(camp.min_order_amount_vnd)):
        return (
            Decimal("0"),
            None,
            None,
            f"Đơn hàng tối thiểu {int(camp.min_order_amount_vnd):,} ₫ để dùng mã này.".replace(",", "."),
        )
    _ = (location_id, line_items)
    if camp.discount_type == "PERCENT":
        raw_disc = _round_vnd(subtotal_vnd * Decimal(str(camp.discount_value)) / Decimal("100"))
    else:
        raw_disc = _round_vnd(Decimal(str(camp.discount_value)))
    if camp.max_discount_amount_vnd is not None:
        raw_disc = min(raw_disc, Decimal(str(camp.max_discount_amount_vnd)))
    raw_disc = max(Decimal("0"), min(raw_disc, subtotal_vnd))
    return raw_disc, int(camp.id), code, f"Đã áp dụng mã ưu đãi {code}."


def get_cart_view(session: Session, *, customer: CustomerPrincipal) -> CartViewResponse:
    ns = customer.source_namespace
    cart = _get_or_create_cart(session, customer)
    sel_loc = session.get(OrgLocation, cart.selected_location_id) if cart.selected_location_id else None
    items_rows = list(
        session.scalars(
            select(CommerceCartItem)
            .where(CommerceCartItem.cart_id == cart.id)
            .order_by(CommerceCartItem.id.asc())
        )
    )
    media_map: dict[int, str] = {}
    for med in session.scalars(
        select(CommerceProductMedia)
        .where(CommerceProductMedia.source_namespace == ns)
        .order_by(CommerceProductMedia.is_primary.desc(), CommerceProductMedia.sort_order.asc())
    ):
        media_map.setdefault(int(med.product_id), f"/api/v1/storefront/media/{med.public_id}/thumbnail")

    lines: list[CartLineView] = []
    subtotal = Decimal("0")
    total_qty = 0
    for ci in items_rows:
        prod = session.get(Product, ci.product_id)
        prof = session.scalar(
            select(CommerceProductProfile).where(
                CommerceProductProfile.source_namespace == ns,
                CommerceProductProfile.product_id == ci.product_id,
            )
        )
        if prod is None or prof is None or prod.status != "ACTIVE" or not prof.is_published_online:
            continue
        variant = session.get(ProductVariant, ci.variant_id) if ci.variant_id else None
        factor = Decimal(str(variant.unit_conversion_factor)) if variant else Decimal("1")
        unit_price = (
            Decimal(str(variant.selling_price))
            if variant and variant.selling_price is not None
            else Decimal(str(prod.selling_price or 0)) * factor
        )
        unit_price = _round_vnd(unit_price)
        base_qty = max(1, int(_round_vnd(Decimal(ci.quantity) * factor)))
        line_sub = unit_price * Decimal(ci.quantity)
        subtotal += line_sub
        total_qty += int(ci.quantity)

        avail_qty: int | None = None
        can_in_stock: bool | None = None
        transfer_branch: str | None = None
        if sel_loc is not None:
            avail_qty = compute_online_sellable_qty(
                session,
                source_namespace=ns,
                location_id=int(sel_loc.id),
                product_id=int(prod.id),
                min_shelf_life_days=int(prof.min_shelf_life_days),
            )
            can_in_stock = avail_qty >= base_qty
            if not can_in_stock:
                other_stores = session.scalars(
                    select(OrgLocation).where(
                        OrgLocation.source_namespace == ns,
                        OrgLocation.status == "ACTIVE",
                        OrgLocation.is_system_unknown.is_(False),
                        OrgLocation.id != sel_loc.id,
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
                    if o_qty >= base_qty:
                        transfer_branch = ost.location_name
                        break

        lines.append(
            CartLineView(
                item_id=int(ci.id),
                product_sku=prod.external_product_id,
                slug=prof.slug,
                product_name=prod.product_name,
                variant_id=variant.public_id if variant else None,
                variant_name=variant.variant_name if variant else None,
                unit_label=(variant.selling_unit if variant else prod.unit),
                unit_conversion_factor=float(factor),
                quantity=int(ci.quantity),
                base_quantity=base_qty,
                unit_price_vnd=int(unit_price),
                line_subtotal_vnd=int(line_sub),
                image_url=media_map.get(int(prod.id)),
                available_qty_at_selected_store=avail_qty,
                can_fulfill_in_stock=can_in_stock,
                can_transfer_from_branch=transfer_branch,
                allow_preorder=bool(prof.allow_preorder),
            )
        )

    return CartViewResponse(
        selected_location_id=sel_loc.public_id if sel_loc else None,
        applied_coupon_code=cart.applied_coupon_code,
        items=lines,
        subtotal_vnd=int(subtotal),
        total_items_count=total_qty,
    )


def upsert_cart_item(
    session: Session,
    *,
    customer: CustomerPrincipal,
    payload: CartItemUpsertRequest,
) -> CartViewResponse:
    ns = customer.source_namespace
    cart = _get_or_create_cart(session, customer)
    prod = session.scalar(
        select(Product).where(
            Product.source_namespace == ns,
            Product.external_product_id == payload.product_sku.strip(),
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
    if prod is None or prof is None or prod.selling_price is None:
        raise AppServiceError(404, "PRODUCT_NOT_AVAILABLE", "Sản phẩm không còn mở bán trực tuyến.")

    variant: ProductVariant | None = None
    variant_key = "BASE"
    if payload.variant_id:
        variant = session.scalar(
            select(ProductVariant).where(
                ProductVariant.source_namespace == ns,
                ProductVariant.product_id == prod.id,
                ProductVariant.public_id == payload.variant_id.strip(),
                ProductVariant.status == "ACTIVE",
            )
        )
        if variant is None:
            raise AppServiceError(404, "VARIANT_NOT_FOUND", "Không tìm thấy phiên bản sản phẩm đã chọn.")
        variant_key = variant.public_id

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
                created_at=now,
                updated_at=now,
            )
        )
    else:
        existing.quantity = min(500, payload.quantity)
        existing.updated_at = now
    cart.updated_at = now
    session.commit()
    return get_cart_view(session, customer=customer)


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
                )
            )
            if loc is None:
                raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy chi nhánh đã chọn.")
            cart.selected_location_id = loc.id
    if payload.applied_coupon_code is not None:
        cart.applied_coupon_code = payload.applied_coupon_code.strip().upper() or None
    cart.updated_at = _now()
    session.commit()
    return get_cart_view(session, customer=customer)


def _evaluate_checkout(
    session: Session,
    *,
    customer: CustomerPrincipal,
    location_public_id: str,
    fulfillment_mode: FulfillmentMode,
    address_id: str | None,
    coupon_code: str | None,
    lock_coupon: bool = False,
) -> tuple[CheckoutPreviewResponse, OrgLocation, list[dict[str, Any]], StorefrontCustomerAddress | None, int | None]:
    ns = customer.source_namespace
    loc = session.scalar(
        select(OrgLocation).where(
            OrgLocation.source_namespace == ns,
            OrgLocation.public_id == location_public_id.strip(),
            OrgLocation.status == "ACTIVE",
            OrgLocation.is_system_unknown.is_(False),
        )
    )
    if loc is None:
        raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy cửa hàng xử lý đơn hàng.")
    cfg = session.scalar(
        select(CommerceStoreConfig).where(
            CommerceStoreConfig.source_namespace == ns,
            CommerceStoreConfig.location_id == loc.id,
        )
    )
    blocking: list[str] = []
    if cfg is not None and (not cfg.is_online_enabled or not cfg.accepting_new_orders):
        blocking.append(f"Chi nhánh {loc.location_name} hiện tạm ngừng nhận đơn online mới.")
    if fulfillment_mode == "DELIVERY" and (cfg is None or not cfg.delivery_enabled):
        blocking.append(f"Chi nhánh {loc.location_name} chưa mở dịch vụ giao hàng tận nơi.")
    if fulfillment_mode in ("PICKUP_IN_STOCK", "TRANSFER_PICKUP", "PREORDER_PICKUP") and (
        cfg is not None and not cfg.pickup_enabled
    ):
        blocking.append(f"Chi nhánh {loc.location_name} chưa hỗ trợ nhận tại cửa hàng.")

    addr: StorefrontCustomerAddress | None = None
    if fulfillment_mode == "DELIVERY":
        if not address_id:
            blocking.append("Vui lòng chọn địa chỉ giao hàng.")
        else:
            addr = session.scalar(
                select(StorefrontCustomerAddress).where(
                    StorefrontCustomerAddress.public_id == address_id.strip(),
                    StorefrontCustomerAddress.customer_account_id == customer.id,
                )
            )
            if addr is None:
                blocking.append("Không tìm thấy địa chỉ giao hàng hợp lệ trong tài khoản của bạn.")
            elif cfg is not None:
                try:
                    districts = json.loads(cfg.delivery_districts_json or "[]")
                except Exception:
                    districts = []
                if isinstance(districts, list) and districts:
                    allowed_d = {str(d).strip().casefold() for d in districts if str(d).strip()}
                    if addr.district_name.strip().casefold() not in allowed_d:
                        blocking.append(
                            f"Chi nhánh {loc.location_name} chưa hỗ trợ giao hàng tới {addr.district_name}."
                        )

    cart = _get_or_create_cart(session, customer)
    cart_items = list(
        session.scalars(
            select(CommerceCartItem)
            .where(CommerceCartItem.cart_id == cart.id)
            .order_by(CommerceCartItem.id.asc())
        )
    )
    if not cart_items:
        blocking.append("Giỏ hàng của bạn đang trống.")

    prepared_lines: list[dict[str, Any]] = []
    subtotal = Decimal("0")
    for ci in cart_items:
        prod = session.get(Product, ci.product_id)
        cat = session.get(ProductCategory, prod.category_id) if prod and prod.category_id else None
        prof = session.scalar(
            select(CommerceProductProfile).where(
                CommerceProductProfile.source_namespace == ns,
                CommerceProductProfile.product_id == ci.product_id,
            )
        )
        if prod is None or prof is None or prod.status != "ACTIVE" or not prof.is_published_online or prod.selling_price is None:
            blocking.append("Một số sản phẩm trong giỏ hàng hiện không còn mở bán.")
            continue
        bl = session.scalar(
            select(CommerceBranchListing).where(
                CommerceBranchListing.source_namespace == ns,
                CommerceBranchListing.location_id == loc.id,
                CommerceBranchListing.product_id == prod.id,
            )
        )
        if bl is not None and not bl.is_listed:
            blocking.append(f"Sản phẩm '{prod.product_name}' hiện không mở bán tại {loc.location_name}.")
        if bl is not None and ci.quantity > int(bl.max_qty_per_order):
            blocking.append(
                f"Sản phẩm '{prod.product_name}' giới hạn tối đa {bl.max_qty_per_order} đơn vị/đơn tại cửa hàng này."
            )

        variant = session.get(ProductVariant, ci.variant_id) if ci.variant_id else None
        factor = Decimal(str(variant.unit_conversion_factor)) if variant else Decimal("1")
        unit_price = _round_vnd(
            Decimal(str(variant.selling_price))
            if variant and variant.selling_price is not None
            else Decimal(str(prod.selling_price)) * factor
        )
        base_qty = max(1, int(_round_vnd(Decimal(ci.quantity) * factor)))
        line_sub = unit_price * Decimal(ci.quantity)
        subtotal += line_sub

        sellable = compute_online_sellable_qty(
            session,
            source_namespace=ns,
            location_id=int(loc.id),
            product_id=int(prod.id),
            min_shelf_life_days=int(prof.min_shelf_life_days),
        )
        prepared_lines.append(
            {
                "product": prod,
                "category_name": cat.name if cat else None,
                "profile": prof,
                "variant": variant,
                "bl": bl,
                "factor": factor,
                "quantity": int(ci.quantity),
                "base_quantity": base_qty,
                "unit_price_vnd": unit_price,
                "line_subtotal_vnd": line_sub,
                "sellable_qty": sellable,
            }
        )

    eff_coupon = coupon_code if coupon_code is not None else cart.applied_coupon_code
    discount_vnd, campaign_id, applied_code, coupon_msg = _resolve_coupon_discount(
        session,
        source_namespace=ns,
        coupon_code=eff_coupon,
        subtotal_vnd=subtotal,
        location_id=int(loc.id),
        line_items=prepared_lines,
        lock_for_update=lock_coupon,
    )

    shipping_fee = Decimal("0")
    if fulfillment_mode == "DELIVERY":
        base_fee = Decimal(str(cfg.base_shipping_fee_vnd)) if cfg else Decimal("25000")
        free_thr = Decimal(str(cfg.free_shipping_threshold_vnd)) if cfg and cfg.free_shipping_threshold_vnd is not None else None
        shipping_fee = Decimal("0") if (free_thr is not None and (subtotal - discount_vnd) >= free_thr) else base_fee

    # Apportion order-level discount proportionally across lines so partial refunds never exceed net paid.
    remaining_disc = discount_vnd
    total_tax = Decimal("0")
    diagnoses: list[CheckoutLineDiagnosis] = []
    other_stores = list(
        session.scalars(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.status == "ACTIVE",
                OrgLocation.is_system_unknown.is_(False),
                OrgLocation.id != loc.id,
            )
        )
    )
    for idx, pl in enumerate(prepared_lines):
        prod = pl["product"]
        prof = pl["profile"]
        bl = pl["bl"]
        if subtotal > 0:
            if idx == len(prepared_lines) - 1:
                ldisc = remaining_disc
            else:
                ldisc = min(remaining_disc, _round_vnd(discount_vnd * pl["line_subtotal_vnd"] / subtotal))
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
        base_q = int(pl["base_quantity"])
        if sellable >= base_q:
            lstatus = "OK_IN_STOCK"
            lnote = f"Sẵn hàng tại {loc.location_name} (khả dụng {sellable})."
        else:
            has_other = any(
                compute_online_sellable_qty(
                    session,
                    source_namespace=ns,
                    location_id=int(o.id),
                    product_id=int(prod.id),
                    min_shelf_life_days=int(prof.min_shelf_life_days),
                )
                >= base_q
                for o in other_stores
            )
            if has_other:
                lstatus = "TRANSFER_AVAILABLE"
                lnote = "Chi nhánh này thiếu hàng nhưng có thể điều chuyển từ chi nhánh khác."
                if fulfillment_mode in ("PICKUP_IN_STOCK", "DELIVERY"):
                    blocking.append(
                        f"'{prod.product_name}' thiếu hàng tại {loc.location_name}; vui lòng đổi chi nhánh, bỏ sản phẩm hoặc chọn Nhận qua điều chuyển."
                    )
            elif prof.allow_preorder or (bl is not None and bl.allow_preorder_local):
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

        diagnoses.append(
            CheckoutLineDiagnosis(
                product_sku=prod.external_product_id,
                product_name=prod.product_name,
                quantity=int(pl["quantity"]),
                base_quantity=base_q,
                unit_price_vnd=int(pl["unit_price_vnd"]),
                line_subtotal_vnd=int(pl["line_subtotal_vnd"]),
                line_discount_vnd=int(ldisc),
                line_tax_vnd=int(ltax),
                line_net_vnd=int(lnet),
                sellable_qty=sellable,
                status=lstatus,  # type: ignore[arg-type]
                note_vi=lnote,
            )
        )

    alt_branches: list[dict[str, str]] = []
    if prepared_lines:
        for o in other_stores:
            all_ok = all(
                compute_online_sellable_qty(
                    session,
                    source_namespace=ns,
                    location_id=int(o.id),
                    product_id=int(pl["product"].id),
                    min_shelf_life_days=int(pl["profile"].min_shelf_life_days),
                )
                >= int(pl["base_quantity"])
                for pl in prepared_lines
            )
            if all_ok:
                alt_branches.append({"location_id": o.public_id, "location_name": o.location_name})

    total_payable = max(Decimal("0"), subtotal - discount_vnd + total_tax + shipping_fee)
    requires_pay_now = fulfillment_mode in ("PICKUP_IN_STOCK", "DELIVERY")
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
        blocking_reasons_vi=blocking,
        alternative_branches=alt_branches,
    )
    return resp, loc, prepared_lines, addr, campaign_id


def preview_checkout(
    session: Session,
    *,
    customer: CustomerPrincipal,
    payload: CheckoutPreviewRequest,
) -> CheckoutPreviewResponse:
    preview, _loc, _lines, _addr, _camp = _evaluate_checkout(
        session,
        customer=customer,
        location_public_id=payload.location_id,
        fulfillment_mode=payload.fulfillment_mode,
        address_id=payload.address_id,
        coupon_code=payload.coupon_code,
        lock_coupon=False,
    )
    return preview


def create_checkout_order(
    session: Session,
    *,
    settings: Settings,
    customer: CustomerPrincipal,
    payload: CheckoutCreateOrderRequest,
) -> CommerceOrderPublic:
    ns = customer.source_namespace
    # Idempotency replay check prevents double-click duplicate orders!
    existing = session.scalar(
        select(CommerceOrder).where(
            CommerceOrder.source_namespace == ns,
            CommerceOrder.customer_account_id == customer.id,
            CommerceOrder.idempotency_key == payload.idempotency_key,
        )
    )
    if existing is not None:
        return serialize_order_public(session, settings=settings, order=existing, include_pickup_code=True)

    preview, loc, prepared_lines, addr, campaign_id = _evaluate_checkout(
        session,
        customer=customer,
        location_public_id=payload.location_id,
        fulfillment_mode=payload.fulfillment_mode,
        address_id=payload.address_id,
        coupon_code=payload.coupon_code,
        lock_coupon=True,
    )
    if not preview.can_place_order:
        raise AppServiceError(
            409,
            "CHECKOUT_NOT_ELIGIBLE",
            preview.blocking_reasons_vi[0] if preview.blocking_reasons_vi else "Không thể tạo đơn hàng.",
        )

    now = _now()
    from app.modules.commerce.bank_transfer_service import validate_requested_payment_method

    selected_method = validate_requested_payment_method(settings, payload.payment_method)
    env_mode = "LIVE_PRODUCTION" if settings.vnpay_live_enabled else "SANDBOX_TEST"
    is_immediate_pay = payload.fulfillment_mode in ("PICKUP_IN_STOCK", "DELIVERY")
    order_status = "AWAITING_PAYMENT" if is_immediate_pay else "DRAFT_PREORDER"
    payment_status = "UNPAID" if is_immediate_pay else "NOT_PAYABLE_YET"
    fulfillment_status = (
        "AWAITING_CONFIRMATION"
        if is_immediate_pay
        else ("WAITING_STOCK_TRANSFER" if payload.fulfillment_mode == "TRANSFER_PICKUP" else "WAITING_PREORDER_SUPPLY")
    )

    shipping_snap: str | None = None
    if addr is not None:
        shipping_snap = json.dumps(
            {
                "label": addr.label,
                "recipient_name": addr.recipient_name,
                "recipient_phone": addr.recipient_phone,
                "city_name": addr.city_name,
                "district_name": addr.district_name,
                "ward_name": addr.ward_name,
                "street_address": addr.street_address,
                "delivery_note": addr.delivery_note,
            },
            ensure_ascii=False,
        )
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
        shipping_fee_vnd=Decimal(preview.shipping_fee_vnd),
        tax_vnd=Decimal(preview.tax_vnd),
        total_payable_vnd=Decimal(preview.total_payable_vnd),
        coupon_code=preview.coupon_applied,
        campaign_id=campaign_id,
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
            line_subtotal_vnd=pl["line_subtotal_vnd"],
            line_discount_vnd=pl["line_discount_vnd"],
            line_tax_vnd=pl["line_tax_vnd"],
            line_net_vnd=pl["line_net_vnd"],
        )
        session.add(oi)
        created_items.append(oi)
    session.flush()

    if is_immediate_pay:
        reserve_stock_for_order_in_tx(session, order=order, order_items=created_items)

    session.add(
        CommerceOrderEvent(
            order_id=order.id,
            actor_type="CUSTOMER",
            actor_ref_id=customer.public_id,
            event_type="ORDER_PLACED",
            summary_vi=(
                "Đã tạo đơn và giữ tồn kho trong 15 phút chờ thanh toán."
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

    # Clear cart items after successful atomic order creation.
    cart = _get_or_create_cart(session, customer)
    for ci in session.scalars(select(CommerceCartItem).where(CommerceCartItem.cart_id == cart.id)):
        session.delete(ci)
    cart.applied_coupon_code = None
    cart.updated_at = now
    session.commit()
    return serialize_order_public(session, settings=settings, order=order, include_pickup_code=True)


def serialize_order_public(
    session: Session,
    *,
    settings: Settings,
    order: CommerceOrder,
    include_pickup_code: bool = False,
) -> CommerceOrderPublic:
    loc = session.get(OrgLocation, order.fulfilling_location_id)
    src_loc = session.get(OrgLocation, order.source_location_id) if order.source_location_id else None
    items = [
        OrderItemPublic(
            order_item_id=int(it.id),
            sku=it.sku_snapshot,
            product_name=it.product_name_snapshot,
            unit_label=it.unit_label_snapshot,
            quantity=int(it.quantity),
            base_quantity=int(it.base_quantity),
            unit_price_vnd=int(it.unit_price_vnd),
            line_subtotal_vnd=int(it.line_subtotal_vnd),
            line_discount_vnd=int(it.line_discount_vnd),
            line_tax_vnd=int(it.line_tax_vnd),
            line_net_vnd=int(it.line_net_vnd),
            returned_quantity=int(it.returned_quantity),
        )
        for it in session.scalars(
            select(CommerceOrderItem)
            .where(CommerceOrderItem.order_id == order.id)
            .order_by(CommerceOrderItem.id.asc())
        )
    ]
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
    )

    btr_row = session.scalar(
        select(CommerceBankTransferRequest).where(CommerceBankTransferRequest.order_id == order.id)
    )
    bank_transfer_info = (
        serialize_bank_transfer_public(btr_row, order=order) if btr_row is not None else None
    )

    schedules = [
        ScheduleProposalPublic(
            schedule_id=sh.public_id,
            proposed_ready_at=sh.proposed_ready_at,
            reason_vi=sh.reason_vi,
            customer_decision=sh.customer_decision,
            created_at=sh.created_at,
        )
        for sh in session.scalars(
            select(CommerceOrderScheduleHistory)
            .where(CommerceOrderScheduleHistory.order_id == order.id)
            .order_by(CommerceOrderScheduleHistory.created_at.desc())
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

    return CommerceOrderPublic(
        order_id=order.public_id,
        order_code=order.order_code,
        environment_mode=order.environment_mode,
        location_id=loc.public_id if loc else "",
        location_name=loc.location_name if loc else "",
        source_location_name=src_loc.location_name if src_loc else None,
        fulfillment_mode=order.fulfillment_mode,  # type: ignore[arg-type]
        selected_payment_method=order.selected_payment_method or "BANK_TRANSFER_MANUAL",
        order_status=order.order_status,
        payment_status=order.payment_status,
        fulfillment_status=order.fulfillment_status,
        currency=order.currency,
        subtotal_vnd=int(order.subtotal_vnd),
        discount_vnd=int(order.discount_vnd),
        shipping_fee_vnd=int(order.shipping_fee_vnd),
        tax_vnd=int(order.tax_vnd),
        total_payable_vnd=int(order.total_payable_vnd),
        paid_amount_vnd=int(order.paid_amount_vnd),
        refunded_amount_vnd=int(order.refunded_amount_vnd),
        coupon_code=order.coupon_code,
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
        bank_transfer=bank_transfer_info,
        items=items,
        events=events,
        schedule_proposals=schedules,
        created_at=order.created_at,
        updated_at=order.updated_at,
    )
