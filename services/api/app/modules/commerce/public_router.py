"""Public Storefront REST API router (/api/v1/storefront/*).

Strictly separated from staff/internal AuthSession tokens and never exposes cost, margin,
supplier, or internal operational fields.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import ipaddress
import re
import secrets
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path as FastApiPath, Query, Request, Response, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.business_time import vietnam_date
from app.core.config import Settings, get_settings
from app.core.errors import AppServiceError
from app.db.session import session_scope
from app.modules.commerce.cart_checkout_service import (
    create_checkout_order,
    create_checkout_shipping_quote,
    get_cart_view,
    merge_guest_cart_items,
    preview_checkout,
    remove_cart_item,
    return_unpaid_order_to_cart,
    serialize_order_public,
    update_cart_meta,
    upsert_cart_item,
)
from app.modules.commerce.catalog_service import (
    get_public_homepage_feed,
    get_public_product_detail,
    get_published_content,
    list_customer_frequent_items,
    list_public_catalog,
    list_public_sale_catalog,
    list_public_stores,
    suggest_public_catalog,
)
from app.modules.commerce.customer_auth import (
    CustomerPrincipal,
    change_customer_password,
    extract_customer_bearer,
    get_optional_customer,
    login_customer_account,
    register_customer_account,
    require_customer,
    revoke_customer_token,
    verify_customer_token,
)
from app.modules.commerce.media_utils import (
    CachedMediaEntry,
    build_media_etag,
    check_etag_not_modified,
    resolve_safe_commerce_path,
)
from app.modules.commerce.bank_transfer_service import (
    create_or_get_bank_transfer_request,
    get_payment_methods_status,
    render_order_dynamic_vietqr_png,
    report_bank_transfer_sent,
    resolve_bank_transfer_public_qr_bytes,
)
from app.modules.commerce.models import (
    CommerceFunnelEvent,
    CommerceOrder,
    CommerceOrderEvent,
    CommerceOrderItem,
    CommerceOrderScheduleHistory,
    CommerceOrderServiceReview,
    CommercePaymentAttempt,
    CommerceProductMedia,
    CommerceProductProfile,
    CommerceReturnLine,
    CommerceReturnRequest,
    CommerceReview,
    StorefrontCustomerAddress,
)
from app.modules.commerce.fulfillment_service import (
    OPEN_RETURN_STATUSES,
    accepted_return_quantities,
    cancel_order_for_customer_in_tx,
    confirm_delivery_received_by_customer,
    returnable_quantity,
)
from app.modules.commerce.order_realtime_bus import notify_order_realtime, stream_customer_orders_sse
from app.modules.commerce.order_money import AGREED, MONEY_RECEIVED
from app.modules.commerce.payment_service import create_payment_attempt_for_order
from app.modules.commerce.scheduled_pickup import answer_schedule_in_tx
from app.modules.commerce.search_utils import invalidate_catalog_cache
from app.modules.commerce.schemas import (
    BankTransferPublicInfo,
    BankTransferReportRequest,
    CartItemUpsertRequest,
    CartMergeRequest,
    CartMergeResponse,
    CartMetaUpdateRequest,
    CartViewResponse,
    CheckoutCreateOrderRequest,
    CheckoutPreviewRequest,
    CheckoutPreviewResponse,
    CommerceOrderPublic,
    CreatePaymentAttemptRequest,
    CustomerAddressInput,
    CustomerAddressItem,
    CustomerAuthResponse,
    CustomerChangePasswordRequest,
    CustomerLoginRequest,
    CustomerOrderServiceReviewCreateRequest,
    CustomerPublic,
    CustomerRegisterRequest,
    CustomerReturnCreateRequest,
    CustomerReviewCreateRequest,
    FunnelEventInput,
    NearestStoresRequest,
    OrderServiceReviewPublic,
    PaymentAttemptCreatedResponse,
    PaymentMethodsResponse,
    PublicCartRecommendationsRequest,
    PublicCartRecommendationsResponse,
    PublicCatalogListResponse,
    PublicContentResponse,
    PublicFrequentProductCard,
    PublicHomepageFeedResponse,
    PublicProductDetail,
    PublicProductRecommendationsResponse,
    PublicSaleCatalogResponse,
    PublicSearchSuggestResponse,
    PublicStoreItem,
    ScheduleDecisionRequest,
    ShippingQuoteRequest,
)
from app.modules.commerce.bundle_service import list_shoppable_bundles
from app.modules.commerce.closed_loop_service import (
    check_public_rate_limit,
    list_public_expiry_deals,
    record_search_miss_if_empty,
    register_back_in_stock_alert,
)
from app.modules.commerce.concierge_service import stream_concierge_chat_sse
from app.modules.commerce.loyalty_service import get_customer_loyalty_summary
from app.modules.commerce.time_slot_service import list_store_time_slots
from app.modules.commerce.voucher_service import (
    claim_public_voucher,
    claim_public_vouchers_batch,
    list_customer_voucher_wallet,
    list_public_vouchers,
)
from app.modules.commerce.schemas import (
    BackInStockAlertCreateRequest,
    BackInStockAlertResponse,
    ConciergeChatRequest,
    CustomerLoyaltyAccountPublic,
    CustomerVoucherWalletResponse,
    PublicBundlesResponse,
    PublicExpiryDealsResponse,
    PublicStoreTimeSlotsResponse,
    PublicVoucherClaimBatchRequest,
    PublicVoucherClaimBatchResponse,
    PublicVoucherClaimResponse,
    PublicVoucherWalletResponse,
)
from app.modules.commerce.storefront_recommender import (
    get_cart_recommendations,
    get_product_recommendations,
)
from app.modules.commerce.shipping_service import is_store_geo_verified, rank_nearest_stores
from app.modules.commerce.map_service import (
    autocomplete_address,
    get_place_details,
    get_public_map_config,
    get_route_directions,
    reverse_geocode,
    validate_wgs84_coords,
)
from app.modules.commerce.vnpay import resolve_vnpay_config, verify_vnpay_callback_params
from app.modules.organization.models import OrgLocation
from app.modules.products.models import Product
from app.modules.sales.profiles import resolve_sales_source_profile

storefront_public_router = APIRouter(
    prefix="/api/v1/storefront",
    tags=["Storefront Public"],
)

_BOT_UA_RE = re.compile(r"(?:bot|crawler|spider|headless|lighthouse|pingdom|uptime)", re.IGNORECASE)
_ID_PAT = r"^[A-Za-z0-9._:-]{2,64}$"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "127.0.0.1"
    try:
        peer_ip = ipaddress.ip_address(peer)
        is_trusted_proxy = peer_ip.is_loopback
    except ValueError:
        is_trusted_proxy = False
    if is_trusted_proxy:
        for hdr in ("cf-connecting-ip", "x-real-ip"):
            val = (request.headers.get(hdr) or "").strip()
            if val:
                try:
                    ipaddress.ip_address(val)
                    return val
                except ValueError:
                    continue
    return peer


def _to_customer_public(principal: CustomerPrincipal) -> CustomerPublic:
    return CustomerPublic(
        customer_id=principal.public_id,
        email=principal.email,
        full_name=principal.full_name,
        phone=principal.phone,
        status=principal.status,
    )


def _to_address_item(row: StorefrontCustomerAddress) -> CustomerAddressItem:
    return CustomerAddressItem(
        address_id=row.public_id,
        label=row.label,
        recipient_name=row.recipient_name,
        recipient_phone=row.recipient_phone,
        city_name=row.city_name,
        district_name=row.district_name,
        ward_name=row.ward_name,
        street_address=row.street_address,
        normalized_address=row.normalized_address,
        latitude=float(row.latitude) if row.latitude is not None else None,
        longitude=float(row.longitude) if row.longitude is not None else None,
        vietmap_ref_id=row.vietmap_ref_id,
        geo_verification_status=row.geo_verification_status or "UNVERIFIED",  # type: ignore[arg-type]
        geo_verified_at=row.geo_verified_at,
        address_detail_note=row.address_detail_note,
        delivery_note=row.delivery_note,
        is_default=bool(row.is_default),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


# --- Public Payment Methods & Static MB VietQR Asset ---
@storefront_public_router.get("/payment-methods", response_model=PaymentMethodsResponse)
def get_payment_methods_endpoint(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> PaymentMethodsResponse:
    response.headers["Cache-Control"] = "public, max-age=30"
    return get_payment_methods_status(settings)


@storefront_public_router.get("/payments/bank-transfer-qr")
def get_bank_transfer_qr_image_endpoint(
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    png_bytes, sha256_hex = resolve_bank_transfer_public_qr_bytes(settings)
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "Cache-Control": "public, max-age=300",
            "ETag": f'"{sha256_hex}"',
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'",
        },
    )


# --- Public Catalog, Stores, Media, CMS & Funnel ---
@storefront_public_router.get("/stores", response_model=list[PublicStoreItem])
def get_public_stores_endpoint(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[PublicStoreItem]:
    response.headers["Cache-Control"] = "public, max-age=60"
    with session_scope(settings) as session:
        return list_public_stores(session, settings=settings)


@storefront_public_router.get("/maps/config")
def get_public_maps_config_endpoint(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "private, no-store"
    return get_public_map_config(settings)


@storefront_public_router.get("/maps/autocomplete")
def get_public_maps_autocomplete_endpoint(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    text: str = Query(default="", max_length=200),
    focus_lat: float | None = Query(default=None, ge=-90, le=90),
    focus_lng: float | None = Query(default=None, ge=-180, le=180),
    limit: int = Query(default=8, ge=1, le=10),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "private, no-store"
    items = autocomplete_address(
        settings,
        text=text,
        focus_lat=focus_lat,
        focus_lng=focus_lng,
        limit=limit,
    )
    return {"items": items}


@storefront_public_router.get("/maps/place")
def get_public_maps_place_endpoint(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    ref_id: str = Query(min_length=2, max_length=255),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "private, no-store"
    return get_place_details(settings, refid=ref_id)


@storefront_public_router.get("/maps/reverse")
def get_public_maps_reverse_endpoint(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    lat: float = Query(ge=-90, le=90),
    lng: float = Query(ge=-180, le=180),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "private, no-store"
    return reverse_geocode(settings, lat=lat, lng=lng)


@storefront_public_router.get("/maps/route")
def get_public_maps_route_endpoint(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    store_id: str = Query(min_length=2, max_length=40),
    dest_lat: float = Query(ge=-90, le=90),
    dest_lng: float = Query(ge=-180, le=180),
    vehicle: Literal["motorcycle", "car"] = Query(default="motorcycle"),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == store_id.strip(),
                OrgLocation.status == "ACTIVE",
                OrgLocation.is_system_unknown.is_(False),
                OrgLocation.location_type == "STORE",
            )
        )
        if loc is None:
            raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy cơ sở đang hoạt động.")
        if not is_store_geo_verified(loc):
            raise AppServiceError(
                409,
                "STORE_GEO_UNVERIFIED",
                "Cơ sở này chưa có tọa độ xác minh để dựng tuyến đường chỉ dẫn.",
            )
        route_data = get_route_directions(
            settings,
            origin_lat=float(loc.latitude),
            origin_lng=float(loc.longitude),
            dest_lat=dest_lat,
            dest_lng=dest_lng,
            vehicle=vehicle,
        )
        return {
            "store_id": loc.public_id,
            "store_name": loc.location_name,
            **route_data,
        }


@storefront_public_router.post("/stores/nearest")
def post_nearest_stores_endpoint(
    response: Response,
    payload: NearestStoresRequest,
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    cart_payload = [
        {"sku": it.sku, "variant_id": it.variant_id, "quantity": it.quantity}
        for it in payload.cart_items
    ]
    with session_scope(settings) as session:
        return rank_nearest_stores(
            session,
            source_namespace=ns,
            dest_lat=payload.latitude,
            dest_lng=payload.longitude,
            cart_items=cart_payload,
        )


@storefront_public_router.get("/homepage-feed", response_model=PublicHomepageFeedResponse)
def get_public_homepage_feed_endpoint(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=40),
) -> PublicHomepageFeedResponse:
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    with session_scope(settings) as session:
        return get_public_homepage_feed(session, settings=settings, location_id=location_id)


@storefront_public_router.get("/sale", response_model=PublicSaleCatalogResponse)
def get_public_sale_endpoint(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    q: str | None = Query(default=None, max_length=120),
    category: str | None = Query(default=None, max_length=120),
    campaign_code: str | None = Query(default=None, max_length=64),
    min_discount_pct: int | None = Query(default=None, ge=1, le=99),
    price_min: int | None = Query(default=None, ge=0, le=1_000_000_000),
    price_max: int | None = Query(default=None, ge=0, le=1_000_000_000),
    location_id: str | None = Query(default=None, max_length=40),
    in_stock_only: bool = Query(default=False),
    sort_by: Literal["biggest_discount", "newest", "price_asc", "price_desc", "best_selling"] = Query(default="biggest_discount"),
    page: int = Query(default=1, ge=1, le=500),
    page_size: int = Query(default=24, ge=1, le=72),
    offset: int | None = Query(default=None, ge=0, le=50_000),
) -> PublicSaleCatalogResponse:
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    with session_scope(settings) as session:
        return list_public_sale_catalog(
            session,
            settings=settings,
            q=q,
            category=category,
            campaign_code=campaign_code,
            min_discount_pct=min_discount_pct,
            price_min=price_min,
            price_max=price_max,
            location_id=location_id,
            in_stock_only=in_stock_only,
            sort_by=sort_by,
            page=page,
            page_size=page_size,
            offset=offset,
        )


@storefront_public_router.get("/catalog", response_model=PublicCatalogListResponse)
def get_public_catalog_endpoint(
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    q: str | None = Query(default=None, max_length=120),
    category: str | None = Query(default=None, max_length=120),
    brand: str | None = Query(default=None, max_length=120),
    skus: str | None = Query(default=None, max_length=1200),
    location_id: str | None = Query(default=None, max_length=40),
    featured_only: bool = Query(default=False),
    in_stock_only: bool = Query(default=False),
    price_min: int | None = Query(default=None, ge=0, le=1_000_000_000),
    price_max: int | None = Query(default=None, ge=0, le=1_000_000_000),
    sort_by: Literal["featured", "newest", "price_asc", "price_desc", "best_selling", "top_rated", "name_asc"] = Query(default="featured"),
    page: int = Query(default=1, ge=1, le=500),
    page_size: int = Query(default=24, ge=1, le=72),
    offset: int | None = Query(default=None, ge=0, le=50_000),
) -> PublicCatalogListResponse:
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    sku_list = [s.strip() for s in skus.split(",") if s.strip()][:72] if skus else None
    with session_scope(settings) as session:
        result = list_public_catalog(
            session,
            settings=settings,
            q=q,
            category=category,
            brand=brand,
            skus=sku_list,
            location_id=location_id,
            featured_only=featured_only,
            in_stock_only=in_stock_only,
            price_min=price_min,
            price_max=price_max,
            sort_by=sort_by,
            page=page,
            page_size=page_size,
            offset=offset,
        )
        if q and len(q.strip()) >= 2 and result.total == 0:
            recorded = record_search_miss_if_empty(
                session,
                settings=settings,
                raw_query=q,
                location_public_id=location_id,
                user_agent=request.headers.get("user-agent"),
            )
            if recorded:
                session.commit()
        return result


@storefront_public_router.get("/catalog/suggest", response_model=PublicSearchSuggestResponse)
def get_public_catalog_suggest_endpoint(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    q: str = Query(default="", max_length=120),
    location_id: str | None = Query(default=None, max_length=40),
    category: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=8, ge=1, le=10),
) -> PublicSearchSuggestResponse:
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    with session_scope(settings) as session:
        return suggest_public_catalog(
            session,
            settings=settings,
            q=q,
            location_id=location_id,
            category=category,
            limit=limit,
        )


@storefront_public_router.get("/catalog/{slug_or_sku}", response_model=PublicProductDetail)
def get_public_product_detail_endpoint(
    slug_or_sku: Annotated[str, FastApiPath(pattern=r"^[A-Za-z0-9._:-]{1,140}$")],
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: Annotated[str | None, Query(max_length=64)] = None,
) -> PublicProductDetail:
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    with session_scope(settings) as session:
        return get_public_product_detail(session, settings=settings, slug_or_sku=slug_or_sku, location_id=location_id)


@storefront_public_router.get(
    "/recommendations/product/{slug_or_id}",
    response_model=PublicProductRecommendationsResponse,
)
def get_public_product_recommendations_endpoint(
    slug_or_id: Annotated[str, FastApiPath(pattern=r"^[A-Za-z0-9._:-]{1,140}$")],
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: Annotated[str | None, Query(max_length=64)] = None,
    cross_sell_limit: int = Query(default=8, ge=1, le=12),
    similar_limit: int = Query(default=8, ge=1, le=12),
) -> PublicProductRecommendationsResponse:
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    with session_scope(settings) as session:
        return get_product_recommendations(
            session,
            settings=settings,
            slug_or_id=slug_or_id,
            location_id=location_id,
            cross_sell_limit=cross_sell_limit,
            similar_limit=similar_limit,
        )


@storefront_public_router.post(
    "/recommendations/cart",
    response_model=PublicCartRecommendationsResponse,
)
def post_public_cart_recommendations_endpoint(
    payload: PublicCartRecommendationsRequest,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> PublicCartRecommendationsResponse:
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    with session_scope(settings) as session:
        return get_cart_recommendations(
            session,
            settings=settings,
            product_skus=payload.product_skus,
            location_id=payload.location_id,
            limit=payload.limit,
            max_price_vnd=payload.max_price_vnd,
        )


@storefront_public_router.get("/vouchers", response_model=PublicVoucherWalletResponse)
def get_public_vouchers_endpoint(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    customer: Annotated[CustomerPrincipal | None, Depends(get_optional_customer)] = None,
    subtotal_vnd: int = Query(default=0, ge=0, le=9_999_999_999),
    location_id: str | None = Query(default=None, max_length=64),
) -> PublicVoucherWalletResponse:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return list_public_vouchers(
            session,
            settings=settings,
            subtotal_vnd=subtotal_vnd,
            location_id=location_id,
            customer=customer,
        )


@storefront_public_router.post("/vouchers/claim-batch", response_model=PublicVoucherClaimBatchResponse)
def claim_public_vouchers_batch_endpoint(
    payload: PublicVoucherClaimBatchRequest,
    response: Response,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PublicVoucherClaimBatchResponse:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return claim_public_vouchers_batch(
            session,
            settings=settings,
            customer=customer,
            coupon_codes=payload.coupon_codes,
        )


@storefront_public_router.post(
    "/vouchers/{coupon_code}/claim",
    response_model=PublicVoucherClaimResponse,
)
def claim_public_voucher_endpoint(
    coupon_code: Annotated[str, FastApiPath(pattern=r"^[A-Za-z0-9._:-]{2,64}$")],
    response: Response,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PublicVoucherClaimResponse:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return claim_public_voucher(
            session,
            settings=settings,
            customer=customer,
            coupon_code=coupon_code,
        )


@storefront_public_router.get("/account/vouchers", response_model=CustomerVoucherWalletResponse)
def get_customer_voucher_wallet_endpoint(
    response: Response,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
    subtotal_vnd: int = Query(default=0, ge=0, le=9_999_999_999),
) -> CustomerVoucherWalletResponse:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return list_customer_voucher_wallet(
            session,
            settings=settings,
            customer=customer,
            subtotal_vnd=subtotal_vnd,
        )


@storefront_public_router.get("/bundles", response_model=PublicBundlesResponse)
def get_public_bundles_endpoint(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=64),
) -> PublicBundlesResponse:
    response.headers["Cache-Control"] = "public, max-age=60, stale-while-revalidate=120"
    with session_scope(settings) as session:
        return list_shoppable_bundles(
            session,
            settings=settings,
            location_id=location_id,
        )


@storefront_public_router.get(
    "/stores/{location_id}/time-slots",
    response_model=PublicStoreTimeSlotsResponse,
)
def get_store_time_slots_endpoint(
    location_id: Annotated[str, FastApiPath(pattern=r"^[A-Za-z0-9._:-]{2,64}$")],
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> PublicStoreTimeSlotsResponse:
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    with session_scope(settings) as session:
        return list_store_time_slots(
            session,
            settings=settings,
            location_public_id=location_id,
        )


@storefront_public_router.get("/media/{media_id}/{variant}")
def get_public_media_endpoint(
    request: Request,
    media_id: Annotated[str, FastApiPath(pattern=r"^cmed_[0-9a-f]{16,24}$")],
    variant: Literal["main", "thumb"],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        media = session.scalar(
            select(CommerceProductMedia)
            .join(Product, Product.id == CommerceProductMedia.product_id)
            .join(
                CommerceProductProfile,
                (CommerceProductProfile.product_id == Product.id)
                & (CommerceProductProfile.source_namespace == ns),
            )
            .where(
                CommerceProductMedia.source_namespace == ns,
                CommerceProductMedia.public_id == media_id,
                Product.source_namespace == ns,
                Product.status == "ACTIVE",
                CommerceProductProfile.is_published_online.is_(True),
            )
        )
        if media is None:
            raise AppServiceError(404, "MEDIA_NOT_FOUND", "Không tìm thấy hình ảnh sản phẩm.")
        cached = CachedMediaEntry(
            storage_relpath=media.storage_relpath,
            thumbnail_relpath=media.thumbnail_relpath,
            mime_type=media.mime_type or "image/webp",
            sha256_hex=media.sha256_hex or media.public_id,
            is_public_online=True,
        )

    etag = build_media_etag(cached.sha256_hex, variant)
    cache_headers = {
        "Cache-Control": "public, max-age=3600, stale-while-revalidate=86400",
        "ETag": etag,
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'",
    }
    if check_etag_not_modified(request.headers.get("if-none-match"), etag):
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=cache_headers)

    relpath = cached.thumbnail_relpath if variant == "thumb" else cached.storage_relpath
    abs_path = resolve_safe_commerce_path(settings, relpath)
    if not abs_path.is_file():
        raise AppServiceError(404, "MEDIA_FILE_MISSING", "Tệp hình ảnh hiện không khả dụng.")
    return FileResponse(
        path=abs_path,
        media_type=cached.mime_type,
        headers=cache_headers,
    )


@storefront_public_router.get("/cms-media/{asset_name}")
def get_public_cms_media_endpoint(
    asset_name: Annotated[str, FastApiPath(pattern=r"^[0-9a-f]{24}\.webp$")],
    settings: Annotated[Settings, Depends(get_settings)],
) -> FileResponse:
    abs_path = resolve_safe_commerce_path(settings, f"banners/{asset_name}")
    if not abs_path.is_file():
        raise AppServiceError(404, "MEDIA_NOT_FOUND", "Không tìm thấy ảnh bìa.")
    return FileResponse(
        path=abs_path,
        media_type="image/webp",
        headers={
            "Cache-Control": "public, max-age=3600",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'",
        },
    )


@storefront_public_router.get("/content/{content_key}", response_model=PublicContentResponse | None)
def get_public_content_endpoint(
    content_key: Annotated[str, FastApiPath(pattern=r"^[a-z0-9_-]{2,80}$")],
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> PublicContentResponse | None:
    response.headers["Cache-Control"] = "public, max-age=60"
    with session_scope(settings) as session:
        return get_published_content(session, settings=settings, content_key=content_key)


@storefront_public_router.post("/funnel-events", status_code=status.HTTP_202_ACCEPTED)
def post_funnel_event_endpoint(
    request: Request,
    payload: FunnelEventInput,
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    ua = request.headers.get("user-agent") or ""
    if _BOT_UA_RE.search(ua):
        return {"accepted": False, "reason": "BOT_IGNORED"}
    ns = resolve_sales_source_profile(settings).source_namespace
    now = _now()
    with session_scope(settings) as session:
        prod_id: int | None = None
        if payload.product_sku:
            prod = session.scalar(
                select(Product.id).where(
                    Product.source_namespace == ns,
                    Product.external_product_id == payload.product_sku.strip(),
                )
            )
            prod_id = int(prod) if prod is not None else None
        loc_id: int | None = None
        if payload.location_id:
            loc = session.scalar(
                select(OrgLocation.id).where(
                    OrgLocation.source_namespace == ns,
                    OrgLocation.public_id == payload.location_id.strip(),
                )
            )
            loc_id = int(loc) if loc is not None else None
        # Deduplicate repeated identical event inside 5-minute window to avoid skewing metrics.
        session_hash = hashlib.sha256(payload.session_key.encode("utf-8")).hexdigest()
        dedup_key = f"{session_hash[:24]}:{payload.event_type}:{prod_id or 0}:{int(now.timestamp() // 300)}"
        dup = session.scalar(
            select(CommerceFunnelEvent.id).where(
                CommerceFunnelEvent.event_dedup_key == dedup_key,
            )
        )
        if dup is not None:
            return {"accepted": False, "reason": "DUPLICATE_WINDOW"}
        session.add(
            CommerceFunnelEvent(
                source_namespace=ns,
                event_date=vietnam_date(now),
                event_type=payload.event_type,
                event_dedup_key=dedup_key,
                session_hash=session_hash,
                product_id=prod_id,
                location_id=loc_id,
                is_bot_filtered=False,
                created_at=now,
            )
        )
        session.commit()
    return {"accepted": True}


# --- Customer Auth (Isolated from staff AuthSession) ---
@storefront_public_router.post("/auth/register", response_model=CustomerAuthResponse, status_code=status.HTTP_201_CREATED)
def customer_register_endpoint(
    request: Request,
    response: Response,
    payload: CustomerRegisterRequest,
    settings: Annotated[Settings, Depends(get_settings)],
) -> CustomerAuthResponse:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        principal, token, expires_at = register_customer_account(
            session,
            settings=settings,
            email=payload.email,
            password=payload.password,
            full_name=payload.full_name,
            phone=payload.phone,
            client_ip=_client_ip(request),
            user_agent=(request.headers.get("user-agent") or "")[:240],
        )
    return CustomerAuthResponse(
        access_token=token,
        expires_at=expires_at,
        customer=_to_customer_public(principal),
    )


@storefront_public_router.post("/auth/login", response_model=CustomerAuthResponse)
def customer_login_endpoint(
    request: Request,
    response: Response,
    payload: CustomerLoginRequest,
    settings: Annotated[Settings, Depends(get_settings)],
) -> CustomerAuthResponse:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        principal, token, expires_at = login_customer_account(
            session,
            settings=settings,
            email=payload.email,
            password=payload.password,
            client_ip=_client_ip(request),
            user_agent=(request.headers.get("user-agent") or "")[:240],
        )
    return CustomerAuthResponse(
        access_token=token,
        expires_at=expires_at,
        customer=_to_customer_public(principal),
    )


@storefront_public_router.get("/auth/me", response_model=CustomerPublic)
def customer_me_endpoint(
    response: Response,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
) -> CustomerPublic:
    response.headers["Cache-Control"] = "private, no-store"
    return _to_customer_public(customer)


@storefront_public_router.post("/auth/logout")
def customer_logout_endpoint(
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, bool]:
    response.headers["Cache-Control"] = "private, no-store"
    raw_token = extract_customer_bearer(request)
    if raw_token:
        with session_scope(settings) as session:
            revoke_customer_token(session, raw_token=raw_token)
    return {"logged_out": True}


@storefront_public_router.post("/auth/change-password")
def customer_change_password_endpoint(
    response: Response,
    payload: CustomerChangePasswordRequest,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, bool]:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        change_customer_password(
            session,
            customer_id=customer.id,
            current_password=payload.current_password,
            new_password=payload.new_password,
        )
    return {"changed": True}


# --- Customer Addresses ---
@storefront_public_router.get("/addresses", response_model=list[CustomerAddressItem])
def list_addresses_endpoint(
    response: Response,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[CustomerAddressItem]:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        rows = session.scalars(
            select(StorefrontCustomerAddress)
            .where(StorefrontCustomerAddress.customer_account_id == customer.id)
            .order_by(StorefrontCustomerAddress.is_default.desc(), StorefrontCustomerAddress.updated_at.desc())
        ).all()
        return [_to_address_item(r) for r in rows]


@storefront_public_router.post("/addresses", response_model=CustomerAddressItem, status_code=status.HTTP_201_CREATED)
def create_address_endpoint(
    response: Response,
    payload: CustomerAddressInput,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CustomerAddressItem:
    response.headers["Cache-Control"] = "private, no-store"
    now = _now()
    with session_scope(settings) as session:
        existing_count = len(
            session.scalars(
                select(StorefrontCustomerAddress.id).where(
                    StorefrontCustomerAddress.customer_account_id == customer.id
                )
            ).all()
        )
        if existing_count >= 20:
            raise AppServiceError(422, "ADDRESS_LIMIT_REACHED", "Bạn chỉ có thể lưu tối đa 20 địa chỉ nhận hàng.")
        is_default = payload.is_default or existing_count == 0
        if is_default:
            for prev in session.scalars(
                select(StorefrontCustomerAddress).where(
                    StorefrontCustomerAddress.customer_account_id == customer.id,
                    StorefrontCustomerAddress.is_default.is_(True),
                )
            ):
                prev.is_default = False
        if payload.latitude is not None and payload.longitude is not None:
            v_lat, v_lng = validate_wgs84_coords(payload.latitude, payload.longitude, require_vietnam_bounds=True)
            lat_dec: Decimal | None = Decimal(f"{v_lat:.7f}")
            lng_dec: Decimal | None = Decimal(f"{v_lng:.7f}")
        else:
            lat_dec = None
            lng_dec = None
        row = StorefrontCustomerAddress(
            public_id=f"cadr_{secrets.token_hex(10)}",
            tenant_id=customer.tenant_id,
            source_namespace=customer.source_namespace,
            customer_account_id=customer.id,
            label=payload.label.strip(),
            recipient_name=payload.recipient_name.strip(),
            recipient_phone=payload.recipient_phone.strip(),
            city_name=payload.city_name.strip(),
            district_name=payload.district_name.strip(),
            ward_name=(payload.ward_name or "").strip() or None,
            street_address=payload.street_address.strip(),
            normalized_address=(payload.normalized_address or "").strip() or None,
            latitude=lat_dec,
            longitude=lng_dec,
            vietmap_ref_id=(payload.vietmap_ref_id or "").strip() or None,
            geo_verification_status=payload.geo_verification_status if lat_dec is not None else "UNVERIFIED",
            geo_verified_at=now if (lat_dec is not None and payload.geo_verification_status != "UNVERIFIED") else None,
            address_detail_note=(payload.address_detail_note or "").strip() or None,
            delivery_note=(payload.delivery_note or "").strip() or None,
            is_default=is_default,
            created_at=now,
            updated_at=now,
        )
        session.add(row)
        session.commit()
        session.refresh(row)
        return _to_address_item(row)


@storefront_public_router.patch("/addresses/{address_id}", response_model=CustomerAddressItem)
def update_address_endpoint(
    address_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    response: Response,
    payload: CustomerAddressInput,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CustomerAddressItem:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        row = session.scalar(
            select(StorefrontCustomerAddress).where(
                StorefrontCustomerAddress.public_id == address_id,
                StorefrontCustomerAddress.customer_account_id == customer.id,
            )
        )
        if row is None:
            raise AppServiceError(404, "ADDRESS_NOT_FOUND", "Không tìm thấy địa chỉ giao hàng.")
        if payload.is_default:
            for prev in session.scalars(
                select(StorefrontCustomerAddress).where(
                    StorefrontCustomerAddress.customer_account_id == customer.id,
                    StorefrontCustomerAddress.id != row.id,
                    StorefrontCustomerAddress.is_default.is_(True),
                )
            ):
                prev.is_default = False
        if payload.latitude is not None and payload.longitude is not None:
            v_lat, v_lng = validate_wgs84_coords(payload.latitude, payload.longitude, require_vietnam_bounds=True)
            lat_dec: Decimal | None = Decimal(f"{v_lat:.7f}")
            lng_dec: Decimal | None = Decimal(f"{v_lng:.7f}")
        else:
            lat_dec = None
            lng_dec = None
        row.label = payload.label.strip()
        row.recipient_name = payload.recipient_name.strip()
        row.recipient_phone = payload.recipient_phone.strip()
        row.city_name = payload.city_name.strip()
        row.district_name = payload.district_name.strip()
        row.ward_name = (payload.ward_name or "").strip() or None
        row.street_address = payload.street_address.strip()
        row.normalized_address = (payload.normalized_address or "").strip() or None
        row.latitude = lat_dec
        row.longitude = lng_dec
        row.vietmap_ref_id = (payload.vietmap_ref_id or "").strip() or None
        row.geo_verification_status = payload.geo_verification_status if lat_dec is not None else "UNVERIFIED"
        row.geo_verified_at = _now() if (lat_dec is not None and payload.geo_verification_status != "UNVERIFIED") else None
        row.address_detail_note = (payload.address_detail_note or "").strip() or None
        row.delivery_note = (payload.delivery_note or "").strip() or None
        row.is_default = bool(payload.is_default)
        row.updated_at = _now()
        from sqlalchemy import update as sa_update
        from app.modules.commerce.models import CommerceShippingQuote

        session.execute(
            sa_update(CommerceShippingQuote)
            .where(
                CommerceShippingQuote.address_id == row.id,
                CommerceShippingQuote.status == "ACTIVE",
            )
            .values(status="INVALIDATED")
        )
        session.commit()
        session.refresh(row)
        return _to_address_item(row)


@storefront_public_router.delete("/addresses/{address_id}")
def delete_address_endpoint(
    address_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    response: Response,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, bool]:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        row = session.scalar(
            select(StorefrontCustomerAddress).where(
                StorefrontCustomerAddress.public_id == address_id,
                StorefrontCustomerAddress.customer_account_id == customer.id,
            )
        )
        if row is None:
            raise AppServiceError(404, "ADDRESS_NOT_FOUND", "Không tìm thấy địa chỉ giao hàng.")
        session.delete(row)
        session.commit()
    return {"deleted": True}


# --- Cart & Checkout ---
@storefront_public_router.get("/cart", response_model=CartViewResponse)
def get_cart_endpoint(
    response: Response,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CartViewResponse:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return get_cart_view(session, customer=customer)


@storefront_public_router.put("/cart/items", response_model=CartViewResponse)
def upsert_cart_item_endpoint(
    response: Response,
    payload: CartItemUpsertRequest,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CartViewResponse:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return upsert_cart_item(session, customer=customer, payload=payload)


@storefront_public_router.delete("/cart/items/{item_id}", response_model=CartViewResponse)
def delete_cart_item_endpoint(
    item_id: int,
    response: Response,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CartViewResponse:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return remove_cart_item(session, customer=customer, item_id=item_id)


@storefront_public_router.patch("/cart/meta", response_model=CartViewResponse)
def patch_cart_meta_endpoint(
    response: Response,
    payload: CartMetaUpdateRequest,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CartViewResponse:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return update_cart_meta(session, customer=customer, payload=payload)


@storefront_public_router.post("/cart/merge", response_model=CartMergeResponse)
def merge_guest_cart_endpoint(
    response: Response,
    payload: CartMergeRequest,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CartMergeResponse:
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Authorization"
    with session_scope(settings) as session:
        return merge_guest_cart_items(session, customer=customer, payload=payload)


@storefront_public_router.get("/account/frequent-items", response_model=list[PublicFrequentProductCard])
def get_customer_frequent_items_endpoint(
    response: Response,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=40),
    limit: int = Query(default=8, ge=1, le=20),
) -> list[PublicFrequentProductCard]:
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Authorization"
    with session_scope(settings) as session:
        return list_customer_frequent_items(
            session,
            settings=settings,
            customer=customer,
            location_id=location_id,
            limit=limit,
        )


@storefront_public_router.post("/checkout/shipping-quote")
def create_shipping_quote_endpoint(
    response: Response,
    payload: ShippingQuoteRequest,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return create_checkout_shipping_quote(
            session,
            customer=customer,
            location_public_id=payload.location_id,
            fulfillment_mode=payload.fulfillment_mode,
            address_id=payload.address_id,
            buy_now_item=payload.buy_now_item,
            selected_cart_item_ids=payload.selected_cart_item_ids,
        )


@storefront_public_router.post("/checkout/preview", response_model=CheckoutPreviewResponse)
def preview_checkout_endpoint(
    response: Response,
    payload: CheckoutPreviewRequest,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CheckoutPreviewResponse:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return preview_checkout(session, customer=customer, payload=payload)


@storefront_public_router.post("/checkout/orders", response_model=CommerceOrderPublic, status_code=status.HTTP_201_CREATED)
def create_checkout_order_endpoint(
    response: Response,
    payload: CheckoutCreateOrderRequest,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CommerceOrderPublic:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return create_checkout_order(session, settings=settings, customer=customer, payload=payload)


# --- Customer Orders, VNPAY, Returns & Reviews ---
def _get_owned_order(session: Session, *, customer: CustomerPrincipal, order_id: str, lock: bool = False) -> CommerceOrder:
    stmt = select(CommerceOrder).where(
        CommerceOrder.source_namespace == customer.source_namespace,
        CommerceOrder.public_id == order_id,
        CommerceOrder.customer_account_id == customer.id,
    )
    if lock:
        stmt = stmt.with_for_update()
    order = session.scalar(stmt)
    if order is None:
        raise AppServiceError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng của bạn.")
    return order


@storefront_public_router.get("/orders", response_model=list[CommerceOrderPublic])
def list_my_orders_endpoint(
    response: Response,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
    page: int = Query(default=1, ge=1, le=200),
    page_size: int = Query(default=20, ge=1, le=50),
) -> list[CommerceOrderPublic]:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        orders = session.scalars(
            select(CommerceOrder)
            .where(
                CommerceOrder.source_namespace == customer.source_namespace,
                CommerceOrder.customer_account_id == customer.id,
            )
            .order_by(CommerceOrder.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return [
            serialize_order_public(session, settings=settings, order=o, include_pickup_code=True)
            for o in orders
        ]


@storefront_public_router.get("/orders/stream")
async def stream_my_orders_endpoint(
    request: Request,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
    order_id: str | None = Query(default=None, max_length=64),
) -> StreamingResponse:
    cleaned_order_id = order_id.strip() if order_id and order_id.strip() else None
    if cleaned_order_id is not None:
        with session_scope(settings) as session:
            _get_owned_order(session, customer=customer, order_id=cleaned_order_id)
    raw_token = extract_customer_bearer(request) or ""
    return StreamingResponse(
        stream_customer_orders_sse(
            settings=settings,
            customer=customer,
            raw_token=raw_token,
            order_public_id=cleaned_order_id,
        ),
        media_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@storefront_public_router.get("/orders/{order_id}", response_model=CommerceOrderPublic)
def get_my_order_detail_endpoint(
    order_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    response: Response,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CommerceOrderPublic:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        order = _get_owned_order(session, customer=customer, order_id=order_id)
        return serialize_order_public(session, settings=settings, order=order, include_pickup_code=True)


@storefront_public_router.post("/orders/{order_id}/return-to-cart")
def return_unpaid_order_to_cart_endpoint(
    order_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    response: Response,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return return_unpaid_order_to_cart(session, customer=customer, order_public_id=order_id)


@storefront_public_router.post("/orders/{order_id}/bank-transfer", response_model=BankTransferPublicInfo)
def create_or_get_bank_transfer_endpoint(
    order_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    response: Response,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> BankTransferPublicInfo:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return create_or_get_bank_transfer_request(
            session,
            settings=settings,
            customer=customer,
            order_public_id=order_id,
        )


@storefront_public_router.get("/orders/{order_id}/bank-transfer/qr")
def get_order_dynamic_vietqr_endpoint(
    order_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    """Serve a per-order EMVCo dynamic VietQR PNG with exact server-computed amount and order memo."""
    with session_scope(settings) as session:
        png_bytes, sha256_hex = render_order_dynamic_vietqr_png(
            session,
            settings=settings,
            customer=customer,
            order_public_id=order_id,
        )
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "Cache-Control": "private, no-store",
            "ETag": f'"{sha256_hex}"',
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'",
        },
    )


@storefront_public_router.post("/orders/{order_id}/bank-transfer/report", response_model=BankTransferPublicInfo)
def report_bank_transfer_endpoint(
    order_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    response: Response,
    payload: BankTransferReportRequest,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> BankTransferPublicInfo:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return report_bank_transfer_sent(
            session,
            customer=customer,
            order_public_id=order_id,
            note=payload.note,
            settings=settings,
        )


@storefront_public_router.post("/orders/{order_id}/payment-attempts", response_model=PaymentAttemptCreatedResponse, status_code=status.HTTP_201_CREATED)
def create_payment_attempt_endpoint(
    order_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    request: Request,
    response: Response,
    payload: CreatePaymentAttemptRequest,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PaymentAttemptCreatedResponse:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return create_payment_attempt_for_order(
            session,
            settings=settings,
            customer=customer,
            order_public_id=order_id,
            env_mode=payload.env_mode,
            bank_code=payload.bank_code,
            idempotency_key=payload.idempotency_key,
            client_ip=_client_ip(request),
        )


@storefront_public_router.get("/payments/vnpay/return-status")
def vnpay_return_status_readonly_endpoint(
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    env_mode: Literal["sandbox", "live"] = Query(default="sandbox"),
) -> dict[str, Any]:
    """Read-only UX verification of VNPAY return URL. NEVER marks an order PAID from browser redirect!"""
    response.headers["Cache-Control"] = "private, no-store"
    query_pairs = request.query_params.multi_items()
    raw_params = dict(query_pairs)
    txn_ref = (raw_params.get("vnp_TxnRef") or "").strip()
    sig_valid = False
    verify_reason: str | None = None
    config_available = False
    try:
        config = resolve_vnpay_config(settings, env_mode=env_mode)
        config_available = True
        _, sig_valid, verify_reason = verify_vnpay_callback_params(query_pairs, config)
    except AppServiceError:
        verify_reason = "PAYMENT_PROVIDER_UNCONFIGURED"

    attempt_status: str | None = None
    order_status: str | None = None
    order_payment_status: str | None = None
    order_id: str | None = None
    order_code: str | None = None
    if txn_ref and config_available and sig_valid:
        ns = resolve_sales_source_profile(settings).source_namespace
        with session_scope(settings) as session:
            att = session.scalar(
                select(CommercePaymentAttempt).where(
                    CommercePaymentAttempt.source_namespace == ns,
                    CommercePaymentAttempt.vnp_txn_ref == txn_ref,
                )
            )
            if att is not None:
                attempt_status = att.status
                ord_row = session.get(CommerceOrder, att.order_id)
                if ord_row is not None:
                    order_id = ord_row.public_id
                    order_code = ord_row.order_code
                    order_status = ord_row.order_status
                    order_payment_status = ord_row.payment_status

    confirmed_paid = bool(sig_valid and attempt_status == "PAID" and order_payment_status == "PAID")
    vnp_rc = raw_params.get("vnp_ResponseCode")
    vnp_tx = raw_params.get("vnp_TransactionStatus")
    if not config_available:
        message_vi = "Cổng thanh toán hiện chưa sẵn sàng đối chiếu chữ ký. Vui lòng kiểm tra trạng thái đơn trong tài khoản."
    elif not sig_valid:
        message_vi = "Chữ ký kết quả thanh toán không hợp lệ. Hệ thống không tự xác nhận thanh toán từ đường dẫn này."
    elif confirmed_paid:
        message_vi = "Thanh toán đã được hệ thống xác nhận thành công qua đối soát máy chủ."
    elif vnp_rc == "00" and vnp_tx == "00":
        message_vi = "Đã tiếp nhận kết quả từ cổng thanh toán, hệ thống đang chờ thông báo xác nhận chính thức (IPN)."
    else:
        message_vi = "Giao dịch chưa hoàn tất hoặc đã bị hủy tại cổng thanh toán."

    return {
        "signature_valid": sig_valid,
        "provider_configured": config_available,
        "verify_reason": verify_reason,
        "vnp_txn_ref": txn_ref if sig_valid else None,
        "vnp_response_code": vnp_rc if sig_valid else None,
        "vnp_transaction_status": vnp_tx if sig_valid else None,
        "confirmed_paid": confirmed_paid,
        "attempt_status": attempt_status,
        "order_id": order_id,
        "order_code": order_code,
        "order_status": order_status,
        "order_payment_status": order_payment_status,
        "message_vi": message_vi,
    }


@storefront_public_router.post("/orders/{order_id}/cancel", response_model=CommerceOrderPublic)
def cancel_my_order_endpoint(
    order_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    response: Response,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CommerceOrderPublic:
    response.headers["Cache-Control"] = "private, no-store"
    now = _now()
    with session_scope(settings) as session:
        order = _get_owned_order(session, customer=customer, order_id=order_id, lock=True)
        cancel_order_for_customer_in_tx(
            session, order=order, customer_id=customer.id, customer_ref=customer.public_id, now=now
        )
        session.commit()
        invalidate_catalog_cache(customer.source_namespace)
        notify_order_realtime(
            source_namespace=customer.source_namespace,
            customer_account_id=customer.id,
            order_public_id=order.public_id,
            location_id=order.fulfilling_location_id,
            event_type="ORDER_CANCELLED",
        )
        return serialize_order_public(session, settings=settings, order=order, include_pickup_code=True)


@storefront_public_router.post("/orders/{order_id}/confirm-received", response_model=CommerceOrderPublic)
def confirm_delivery_received_endpoint(
    order_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    request: Request,
    response: Response,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CommerceOrderPublic:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        order = confirm_delivery_received_by_customer(
            session,
            settings=settings,
            customer_id=customer.id,
            customer_public_id=customer.public_id,
            source_namespace=customer.source_namespace,
            order_public_id=order_id,
        )
        result = serialize_order_public(session, settings=settings, order=order, include_pickup_code=True)
    cw = getattr(request.app.state, "commerce_worker", None)
    if cw is not None:
        cw.wake()
    sw = getattr(request.app.state, "sales_worker", None)
    if sw is not None:
        sw.wake()
    return result


@storefront_public_router.post(
    "/orders/{order_id}/service-review",
    response_model=OrderServiceReviewPublic,
    status_code=status.HTTP_201_CREATED,
)
def create_order_service_review_endpoint(
    order_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    response: Response,
    payload: CustomerOrderServiceReviewCreateRequest,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OrderServiceReviewPublic:
    import json

    response.headers["Cache-Control"] = "private, no-store"
    now = _now()
    with session_scope(settings) as session:
        order = _get_owned_order(session, customer=customer, order_id=order_id, lock=True)
        if order.order_status != "COMPLETED":
            raise AppServiceError(
                409,
                "REVIEW_REQUIRES_COMPLETED_ORDER",
                "Bạn chỉ có thể gửi phiếu đánh giá sau khi đơn hàng đã hoàn tất nhận hàng.",
            )
        existing_srv = session.scalar(
            select(CommerceOrderServiceReview.id).where(
                CommerceOrderServiceReview.order_id == order.id,
            )
        )
        if existing_srv is not None:
            raise AppServiceError(
                409,
                "SERVICE_REVIEW_ALREADY_EXISTS",
                "Bạn đã gửi phiếu đánh giá chất lượng dịch vụ cho đơn hàng này rồi.",
            )

        cleaned_comment = (payload.comment_text or "").strip() or None
        tags_json = json.dumps(payload.quick_tags, ensure_ascii=False) if payload.quick_tags else None
        srv_review = CommerceOrderServiceReview(
            public_id=f"osrv_{secrets.token_hex(10)}",
            source_namespace=order.source_namespace,
            order_id=order.id,
            customer_account_id=customer.id,
            location_id=order.fulfilling_location_id,
            overall_service_rating=int(payload.overall_service_rating),
            packaging_rating=int(payload.packaging_rating),
            delivery_speed_rating=int(payload.delivery_speed_rating),
            quick_tags_json=tags_json,
            comment_text=cleaned_comment,
            created_at=now,
            updated_at=now,
        )
        session.add(srv_review)

        # Optional combined product item reviews submitted in the same one-click action.
        if payload.item_reviews:
            order_items = {
                int(it.id): it
                for it in session.scalars(
                    select(CommerceOrderItem).where(CommerceOrderItem.order_id == order.id)
                )
            }
            existing_item_rev_ids = set(
                session.scalars(
                    select(CommerceReview.order_item_id).where(CommerceReview.order_id == order.id)
                )
            )
            seen_item_ids: set[int] = set()
            fallback_item_comment = (
                cleaned_comment
                or (", ".join(payload.quick_tags) if payload.quick_tags else None)
                or "Sản phẩm đúng mô tả, hài lòng khi nhận hàng."
            )
            for item_in in payload.item_reviews:
                oi_id = int(item_in.order_item_id)
                if oi_id in seen_item_ids or oi_id in existing_item_rev_ids:
                    continue
                oi = order_items.get(oi_id)
                if oi is None:
                    raise AppServiceError(404, "ORDER_ITEM_NOT_FOUND", "Không tìm thấy mặt hàng trong đơn hàng.")
                seen_item_ids.add(oi_id)
                item_comment = (item_in.comment_text or "").strip() or fallback_item_comment
                session.add(
                    CommerceReview(
                        public_id=f"crev_{secrets.token_hex(10)}",
                        tenant_id=order.tenant_id,
                        source_namespace=order.source_namespace,
                        product_id=oi.product_id,
                        order_id=order.id,
                        order_item_id=oi.id,
                        customer_account_id=customer.id,
                        author_display_name=(customer.full_name or "Khách hàng")[:80],
                        rating=int(item_in.rating),
                        comment_text=item_comment[:1200],
                        moderation_status="PUBLISHED",
                        created_at=now,
                        updated_at=now,
                    )
                )

        order.version = int(order.version) + 1
        order.updated_at = now
        session.add(
            CommerceOrderEvent(
                order_id=order.id,
                actor_type="CUSTOMER",
                actor_ref_id=customer.public_id,
                event_type="ORDER_SERVICE_REVIEWED",
                summary_vi=(
                    f"Khách hàng đã gửi đánh giá chất lượng dịch vụ "
                    f"({payload.overall_service_rating}/5 sao · Đóng gói {payload.packaging_rating}/5 · Giao hàng {payload.delivery_speed_rating}/5)."
                ),
                created_at=now,
            )
        )
        loc = session.get(OrgLocation, order.fulfilling_location_id)
        session.commit()
        notify_order_realtime(
            source_namespace=order.source_namespace,
            customer_account_id=customer.id,
            order_public_id=order.public_id,
            location_id=order.fulfilling_location_id,
            event_type="ORDER_SERVICE_REVIEWED",
        )
        return OrderServiceReviewPublic(
            review_id=srv_review.public_id,
            order_id=order.public_id,
            order_code=order.order_code,
            location_id=loc.public_id if loc else None,
            location_name=loc.location_name if loc else None,
            author_display_name=(customer.full_name or "Khách hàng")[:80],
            overall_service_rating=int(srv_review.overall_service_rating),
            packaging_rating=int(srv_review.packaging_rating),
            delivery_speed_rating=int(srv_review.delivery_speed_rating),
            quick_tags=list(payload.quick_tags),
            comment_text=srv_review.comment_text,
            store_reply_text=None,
            store_replied_at=None,
            created_at=srv_review.created_at,
            updated_at=srv_review.updated_at,
        )


@storefront_public_router.post("/orders/{order_id}/schedule/{schedule_id}/decision", response_model=CommerceOrderPublic)
def decide_schedule_proposal_endpoint(
    order_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    schedule_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    response: Response,
    payload: ScheduleDecisionRequest,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CommerceOrderPublic:
    response.headers["Cache-Control"] = "private, no-store"
    now = _now()
    with session_scope(settings) as session:
        order = _get_owned_order(session, customer=customer, order_id=order_id, lock=True)
        sched = session.scalar(
            select(CommerceOrderScheduleHistory).where(
                CommerceOrderScheduleHistory.order_id == order.id,
                CommerceOrderScheduleHistory.public_id == schedule_id,
            )
        )
        if sched is None:
            raise AppServiceError(404, "SCHEDULE_NOT_FOUND", "Không tìm thấy đề xuất lịch hẹn.")
        summary, refused = answer_schedule_in_tx(
            session, settings=settings, order=order, proposal=sched, decision=payload.decision, now=now
        )
        if summary is not None:
            session.add(
                CommerceOrderEvent(
                    order_id=order.id,
                    actor_type="CUSTOMER",
                    actor_ref_id=customer.public_id,
                    event_type=f"SCHEDULE_{sched.customer_decision}",
                    summary_vi=summary,
                    created_at=now,
                )
            )
            order.version = int(order.version) + 1
            order.updated_at = now
        if payload.decision == "CANCEL_REQUESTED":
            cancel_order_for_customer_in_tx(
                session, order=order, customer_id=customer.id, customer_ref=customer.public_id, now=now
            )
        session.commit()
        invalidate_catalog_cache(customer.source_namespace)
        notify_order_realtime(
            source_namespace=customer.source_namespace,
            customer_account_id=customer.id,
            order_public_id=order.public_id,
            location_id=order.fulfilling_location_id,
            event_type="SCHEDULE_DECIDED",
        )
        if refused is not None:
            raise refused
        return serialize_order_public(session, settings=settings, order=order, include_pickup_code=True)


@storefront_public_router.post("/orders/{order_id}/returns", status_code=status.HTTP_201_CREATED)
def create_return_request_endpoint(
    order_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    response: Response,
    payload: CustomerReturnCreateRequest,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "private, no-store"
    now = _now()
    with session_scope(settings) as session:
        order = _get_owned_order(session, customer=customer, order_id=order_id, lock=True)
        if order.order_status not in AGREED or order.payment_status not in MONEY_RECEIVED:
            raise AppServiceError(409, "ORDER_NOT_PAID", "Chỉ có thể yêu cầu hoàn/trả đối với đơn đã thanh toán.")
        if payload.request_type != "CANCEL_BEFORE_SHIP" and not order.stock_deducted:
            raise AppServiceError(409, "GOODS_NOT_ISSUED", "Đơn chưa giao hàng nên chưa thể trả hàng. Bạn có thể yêu cầu hủy đơn.")
        order_items = {
            int(it.id): it
            for it in session.scalars(select(CommerceOrderItem).where(CommerceOrderItem.order_id == order.id))
        }
        accepted = accepted_return_quantities(session, order_id=order.id)
        validated_lines: list[tuple[CommerceOrderItem, int]] = []
        seen_ids: set[int] = set()
        for entry in payload.lines:
            item_id = int(entry.get("order_item_id") or 0)
            qty = int(entry.get("quantity") or 0)
            if item_id <= 0 or qty <= 0 or item_id in seen_ids:
                raise AppServiceError(422, "INVALID_RETURN_LINE", "Dòng sản phẩm hoàn trả không hợp lệ.")
            item = order_items.get(item_id)
            if item is None:
                raise AppServiceError(404, "ORDER_ITEM_NOT_FOUND", "Không tìm thấy sản phẩm trong đơn hàng.")
            open_requested = int(
                session.scalar(
                    select(func.coalesce(func.sum(CommerceReturnLine.quantity), 0))
                    .join(CommerceReturnRequest, CommerceReturnRequest.id == CommerceReturnLine.return_request_id)
                    .where(
                        CommerceReturnLine.order_item_id == item.id,
                        CommerceReturnRequest.status.in_(OPEN_RETURN_STATUSES),
                    )
                )
                or 0
            )
            remaining = max(0, returnable_quantity(item, accepted) - open_requested)
            if qty > remaining:
                raise AppServiceError(
                    422,
                    "RETURN_QTY_EXCEEDED",
                    f"Số lượng hoàn vượt quá số lượng có thể trả của '{item.product_name_snapshot}' (tối đa {remaining}).",
                )
            seen_ids.add(item_id)
            validated_lines.append((item, qty))

        ret = CommerceReturnRequest(
            public_id=f"cret_{secrets.token_hex(10)}",
            tenant_id=order.tenant_id,
            source_namespace=order.source_namespace,
            order_id=order.id,
            customer_account_id=customer.id,
            location_id=order.fulfilling_location_id,
            request_type=payload.request_type,
            status="REQUESTED",
            reason_vi=payload.reason_vi.strip(),
            created_at=now,
            updated_at=now,
        )
        session.add(ret)
        session.flush()
        for item, qty in validated_lines:
            est = (Decimal(item.line_net_vnd) * Decimal(qty) / Decimal(item.quantity)).quantize(Decimal("1"))
            session.add(
                CommerceReturnLine(
                    return_request_id=ret.id,
                    order_item_id=item.id,
                    quantity=qty,
                    qc_disposition="PENDING_QC",
                    refundable_amount_vnd=est,
                )
            )
        session.add(
            CommerceOrderEvent(
                order_id=order.id,
                actor_type="CUSTOMER",
                actor_ref_id=customer.public_id,
                event_type="RETURN_REQUEST_CREATED",
                summary_vi=f"Khách hàng đã gửi yêu cầu hoàn/trả ({len(validated_lines)} mặt hàng).",
                created_at=now,
            )
        )
        session.commit()
        notify_order_realtime(
            source_namespace=customer.source_namespace,
            customer_account_id=customer.id,
            order_public_id=order.public_id,
            location_id=order.fulfilling_location_id,
            event_type="RETURN_REQUEST_CREATED",
        )
        return {"return_request_id": ret.public_id, "status": ret.status}


@storefront_public_router.post("/orders/{order_id}/reviews", status_code=status.HTTP_201_CREATED)
def create_verified_review_endpoint(
    order_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    response: Response,
    payload: CustomerReviewCreateRequest,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "private, no-store"
    now = _now()
    with session_scope(settings) as session:
        order = _get_owned_order(session, customer=customer, order_id=order_id)
        if order.order_status != "COMPLETED":
            raise AppServiceError(
                409,
                "REVIEW_REQUIRES_COMPLETED_ORDER",
                "Bạn chỉ có thể đánh giá sau khi đơn hàng đã được nhận/giao hoàn tất.",
            )
        item = session.scalar(
            select(CommerceOrderItem).where(
                CommerceOrderItem.id == payload.order_item_id,
                CommerceOrderItem.order_id == order.id,
            )
        )
        if item is None:
            raise AppServiceError(404, "ORDER_ITEM_NOT_FOUND", "Không tìm thấy mặt hàng trong đơn đã hoàn tất.")
        existing = session.scalar(
            select(CommerceReview.id).where(
                CommerceReview.order_item_id == item.id,
                CommerceReview.customer_account_id == customer.id,
            )
        )
        if existing is not None:
            raise AppServiceError(409, "REVIEW_ALREADY_EXISTS", "Bạn đã gửi đánh giá cho sản phẩm này trong đơn hàng.")
        rev = CommerceReview(
            public_id=f"crev_{secrets.token_hex(10)}",
            tenant_id=order.tenant_id,
            source_namespace=order.source_namespace,
            product_id=item.product_id,
            order_id=order.id,
            order_item_id=item.id,
            customer_account_id=customer.id,
            author_display_name=(customer.full_name or "Khách hàng")[:80],
            rating=payload.rating,
            comment_text=payload.comment_text.strip(),
            moderation_status="PUBLISHED",
            created_at=now,
            updated_at=now,
        )
        session.add(rev)
        order.version = int(order.version) + 1
        order.updated_at = now
        session.commit()
        notify_order_realtime(
            source_namespace=order.source_namespace,
            customer_account_id=customer.id,
            order_public_id=order.public_id,
            location_id=order.fulfilling_location_id,
            event_type="ORDER_ITEM_REVIEWED",
        )
        return {"review_id": rev.public_id, "rating": rev.rating, "moderation_status": rev.moderation_status}


@storefront_public_router.get("/notifications/summary")
def get_customer_notifications_summary_endpoint(
    response: Response,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    """Customer-only notification summary (CSKH unread replies + orders awaiting customer action)."""
    from sqlalchemy import case as sa_case
    from app.modules.cskh.models import CskhConversation, CskhRealtimeEvent

    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Authorization"
    now = _now()
    with session_scope(settings) as session:
        cskh_agg = session.execute(
            select(
                func.coalesce(func.sum(CskhConversation.customer_unread_count), 0),
                func.coalesce(
                    func.sum(sa_case((CskhConversation.customer_unread_count > 0, 1), else_=0)), 0
                ),
            ).where(
                CskhConversation.source_namespace == customer.source_namespace,
                CskhConversation.customer_account_id == customer.id,
            )
        ).first()
        cskh_unread = int(cskh_agg[0] or 0) if cskh_agg else 0
        cskh_unread_tickets = int(cskh_agg[1] or 0) if cskh_agg else 0

        orders_awaiting_action = int(
            session.scalar(
                select(func.count(CommerceOrder.id)).where(
                    CommerceOrder.source_namespace == customer.source_namespace,
                    CommerceOrder.customer_account_id == customer.id,
                    CommerceOrder.order_status.in_(("AWAITING_PAYMENT", "AWAITING_CUSTOMER_ACCEPT")),
                )
            )
            or 0
        )

        latest_cskh_event_id = int(
            session.scalar(
                select(func.coalesce(func.max(CskhRealtimeEvent.id), 0)).where(
                    CskhRealtimeEvent.source_namespace == customer.source_namespace,
                    CskhRealtimeEvent.audience == "BOTH",
                )
            )
            or 0
        )

    return {
        "customer_id": customer.public_id,
        "cskh_unread_count": cskh_unread,
        "cskh_unread_tickets_count": cskh_unread_tickets,
        "orders_awaiting_action_count": orders_awaiting_action,
        "latest_cskh_event_id": latest_cskh_event_id,
        "generated_at": now.isoformat(),
    }


@storefront_public_router.get(
    "/account/loyalty",
    response_model=CustomerLoyaltyAccountPublic,
)
def get_customer_loyalty_endpoint(
    response: Response,
    customer: Annotated[CustomerPrincipal, Depends(require_customer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CustomerLoyaltyAccountPublic:
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Authorization"
    with session_scope(settings) as session:
        return get_customer_loyalty_summary(session, customer=customer)


def _resolve_optional_customer(request: Request, settings: Settings) -> CustomerPrincipal | None:
    tok = extract_customer_bearer(request)
    if not tok:
        return None
    try:
        with session_scope(settings) as session:
            return verify_customer_token(session, raw_token=tok)
    except Exception:
        return None


@storefront_public_router.get(
    "/expiry-deals",
    response_model=PublicExpiryDealsResponse,
)
def get_public_expiry_deals_endpoint(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=12, ge=1, le=40),
) -> PublicExpiryDealsResponse:
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    with session_scope(settings) as session:
        return list_public_expiry_deals(
            session,
            settings=settings,
            location_id=location_id,
            limit=limit,
        )


@storefront_public_router.post(
    "/alerts/back-in-stock",
    response_model=BackInStockAlertResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_back_in_stock_alert_endpoint(
    payload: BackInStockAlertCreateRequest,
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> BackInStockAlertResponse:
    response.headers["Cache-Control"] = "private, no-store"
    customer = _resolve_optional_customer(request, settings)
    with session_scope(settings) as session:
        res = register_back_in_stock_alert(
            session,
            settings=settings,
            payload=payload,
            customer=customer,
            client_ip=_client_ip(request),
        )
        session.commit()
        return res


@storefront_public_router.post("/concierge/chat/stream")
async def post_concierge_chat_stream_endpoint(
    payload: ConciergeChatRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> StreamingResponse:
    customer = _resolve_optional_customer(request, settings)
    client_ip = _client_ip(request)
    subject = f"cust:{customer.id}" if customer is not None else f"ip:{client_ip}"
    check_public_rate_limit(
        bucket="concierge_chat",
        subject_key=subject,
        max_requests=12,
        window_seconds=60.0,
        error_message_vi="Trợ lý đang nhận nhiều câu hỏi. Bạn chờ vài giây rồi hỏi tiếp nhé.",
    )
    return StreamingResponse(
        stream_concierge_chat_sse(
            settings=settings,
            payload=payload,
            client_ip=client_ip,
            customer_id=customer.id if customer is not None else None,
            skip_rate_limit_check=True,
        ),
        media_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
