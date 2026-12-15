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
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppServiceError
from app.db.session import session_scope
from app.modules.commerce.cart_checkout_service import (
    create_checkout_order,
    get_cart_view,
    preview_checkout,
    remove_cart_item,
    serialize_order_public,
    update_cart_meta,
    upsert_cart_item,
)
from app.modules.commerce.catalog_service import (
    get_public_product_detail,
    get_published_content,
    list_public_catalog,
    list_public_stores,
)
from app.modules.commerce.customer_auth import (
    CustomerPrincipal,
    change_customer_password,
    extract_customer_bearer,
    login_customer_account,
    register_customer_account,
    require_customer,
    revoke_customer_token,
)
from app.modules.commerce.media_utils import resolve_safe_commerce_path
from app.modules.commerce.bank_transfer_service import (
    create_or_get_bank_transfer_request,
    get_payment_methods_status,
    report_bank_transfer_sent,
    resolve_bank_transfer_qr_asset,
)
from app.modules.commerce.models import (
    CommerceBankTransferRequest,
    CommerceFunnelEvent,
    CommerceOrder,
    CommerceOrderEvent,
    CommerceOrderItem,
    CommerceOrderScheduleHistory,
    CommercePaymentAttempt,
    CommerceProductMedia,
    CommerceReturnLine,
    CommerceReturnRequest,
    CommerceReview,
    StorefrontCustomerAddress,
)
from app.modules.commerce.payment_service import create_payment_attempt_for_order
from app.modules.commerce.reservation_service import release_order_reservations_in_tx
from app.modules.commerce.schemas import (
    BankTransferPublicInfo,
    BankTransferReportRequest,
    CartItemUpsertRequest,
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
    CustomerPublic,
    CustomerRegisterRequest,
    CustomerReturnCreateRequest,
    CustomerReviewCreateRequest,
    FunnelEventInput,
    PaymentAttemptCreatedResponse,
    PaymentMethodsResponse,
    PublicCatalogListResponse,
    PublicContentResponse,
    PublicProductDetail,
    PublicStoreItem,
    ScheduleDecisionRequest,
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
) -> FileResponse:
    asset_path, sha256_hex = resolve_bank_transfer_qr_asset(settings)
    return FileResponse(
        path=asset_path,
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


@storefront_public_router.get("/catalog", response_model=PublicCatalogListResponse)
def get_public_catalog_endpoint(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    q: str | None = Query(default=None, max_length=120),
    category: str | None = Query(default=None, max_length=120),
    location_id: str | None = Query(default=None, max_length=40),
    featured_only: bool = Query(default=False),
    in_stock_only: bool = Query(default=False),
    sort_by: Literal["newest", "price_asc", "price_desc", "best_selling", "top_rated"] = Query(default="newest"),
    page: int = Query(default=1, ge=1, le=500),
    page_size: int = Query(default=24, ge=1, le=48),
) -> PublicCatalogListResponse:
    response.headers["Cache-Control"] = "public, max-age=30"
    with session_scope(settings) as session:
        return list_public_catalog(
            session,
            settings=settings,
            q=q,
            category=category,
            location_id=location_id,
            featured_only=featured_only,
            in_stock_only=in_stock_only,
            sort_by=sort_by,
            page=page,
            page_size=page_size,
        )


@storefront_public_router.get("/catalog/{slug_or_sku}", response_model=PublicProductDetail)
def get_public_product_detail_endpoint(
    slug_or_sku: Annotated[str, FastApiPath(pattern=r"^[A-Za-z0-9._:-]{1,140}$")],
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> PublicProductDetail:
    response.headers["Cache-Control"] = "public, max-age=30"
    with session_scope(settings) as session:
        return get_public_product_detail(session, settings=settings, slug_or_sku=slug_or_sku)


@storefront_public_router.get("/media/{media_id}/{variant}")
def get_public_media_endpoint(
    media_id: Annotated[str, FastApiPath(pattern=r"^cmed_[0-9a-f]{16,24}$")],
    variant: Literal["main", "thumb"],
    settings: Annotated[Settings, Depends(get_settings)],
) -> FileResponse:
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        media = session.scalar(
            select(CommerceProductMedia).where(
                CommerceProductMedia.source_namespace == ns,
                CommerceProductMedia.public_id == media_id,
            )
        )
        if media is None:
            raise AppServiceError(404, "MEDIA_NOT_FOUND", "Không tìm thấy hình ảnh sản phẩm.")
        relpath = media.thumbnail_relpath if variant == "thumb" else media.storage_relpath
        abs_path = resolve_safe_commerce_path(settings, relpath)
        if not abs_path.is_file():
            raise AppServiceError(404, "MEDIA_FILE_MISSING", "Tệp hình ảnh hiện không khả dụng.")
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
                event_date=now.date(),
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
        row.label = payload.label.strip()
        row.recipient_name = payload.recipient_name.strip()
        row.recipient_phone = payload.recipient_phone.strip()
        row.city_name = payload.city_name.strip()
        row.district_name = payload.district_name.strip()
        row.ward_name = (payload.ward_name or "").strip() or None
        row.street_address = payload.street_address.strip()
        row.delivery_note = (payload.delivery_note or "").strip() or None
        row.is_default = bool(payload.is_default)
        row.updated_at = _now()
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
        if order.order_status in ("COMPLETED", "CANCELLED", "EXPIRED"):
            raise AppServiceError(409, "ORDER_CANNOT_CANCEL", "Đơn hàng đã hoàn tất hoặc đã hủy trước đó.")
        if order.payment_status in ("UNPAID", "FAILED", "PENDING"):
            release_order_reservations_in_tx(session, order=order, target_status="RELEASED", reason="CUSTOMER_CANCELLED")
            for btr in session.scalars(
                select(CommerceBankTransferRequest).where(
                    CommerceBankTransferRequest.order_id == order.id,
                    CommerceBankTransferRequest.status.in_(("AWAITING_TRANSFER", "CUSTOMER_REPORTED")),
                )
            ):
                btr.status = "CANCELLED"
                btr.updated_at = now
            order.order_status = "CANCELLED"
            order.fulfillment_status = "CANCELLED"
            order.cancelled_at = now
            order.cancel_reason = "Khách hàng hủy trước khi thanh toán"
            session.add(
                CommerceOrderEvent(
                    order_id=order.id,
                    actor_type="CUSTOMER",
                    actor_ref_id=customer.public_id,
                    event_type="ORDER_CANCELLED",
                    summary_vi="Khách hàng đã hủy đơn chưa thanh toán; đã giải phóng giữ hàng.",
                    created_at=now,
                )
            )
            session.commit()
            return serialize_order_public(session, settings=settings, order=order, include_pickup_code=True)
        # Paid order: create honest CANCEL_BEFORE_SHIP return request (never fakes instant refund!).
        if order.fulfillment_status in ("IN_TRANSIT", "DELIVERED", "PICKED_UP"):
            raise AppServiceError(
                409,
                "ORDER_ALREADY_DISPATCHED",
                "Đơn đã bàn giao vận chuyển/hoàn tất. Vui lòng tạo yêu cầu trả hàng sau khi nhận.",
            )
        ret = CommerceReturnRequest(
            public_id=f"cret_{secrets.token_hex(10)}",
            tenant_id=order.tenant_id,
            source_namespace=order.source_namespace,
            order_id=order.id,
            customer_account_id=customer.id,
            location_id=order.fulfilling_location_id,
            request_type="CANCEL_BEFORE_SHIP",
            status="REQUESTED",
            reason_vi="Khách hàng yêu cầu hủy đơn đã thanh toán trước khi giao hàng",
            created_at=now,
            updated_at=now,
        )
        session.add(ret)
        session.flush()
        for it in session.scalars(select(CommerceOrderItem).where(CommerceOrderItem.order_id == order.id)):
            rem = int(it.quantity) - int(it.returned_quantity)
            if rem > 0:
                session.add(
                    CommerceReturnLine(
                        return_request_id=ret.id,
                        order_item_id=it.id,
                        quantity=rem,
                        qc_disposition="PENDING_QC",
                        refundable_amount_vnd=it.line_net_vnd,
                    )
                )
        session.add(
            CommerceOrderEvent(
                order_id=order.id,
                actor_type="CUSTOMER",
                actor_ref_id=customer.public_id,
                event_type="CANCEL_REQUESTED_PAID",
                summary_vi="Đã gửi yêu cầu hủy & hoàn tiền cho đơn đã thanh toán; chờ cửa hàng duyệt.",
                created_at=now,
            )
        )
        session.commit()
        return serialize_order_public(session, settings=settings, order=order, include_pickup_code=True)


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
        sched.customer_decision = payload.decision
        sched.decided_at = now
        if payload.decision == "ACCEPTED":
            order.promised_ready_at = sched.proposed_ready_at
            if order.order_status == "AWAITING_CUSTOMER_ACCEPT":
                order.order_status = "AWAITING_PAYMENT" if order.payment_status != "PAID" else "CONFIRMED"
                if order.payment_status == "NOT_PAYABLE_YET":
                    order.payment_status = "UNPAID"
            summary = "Khách hàng đã đồng ý lịch hẹn nhận hàng mới."
        else:
            summary = "Khách hàng yêu cầu hủy thay vì chấp nhận lịch hẹn mới."
        session.add(
            CommerceOrderEvent(
                order_id=order.id,
                actor_type="CUSTOMER",
                actor_ref_id=customer.public_id,
                event_type=f"SCHEDULE_{payload.decision}",
                summary_vi=summary,
                created_at=now,
            )
        )
        order.updated_at = now
        session.commit()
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
        if order.payment_status not in ("PAID", "PARTIALLY_REFUNDED"):
            raise AppServiceError(409, "ORDER_NOT_PAID", "Chỉ có thể yêu cầu hoàn/trả đối với đơn đã thanh toán.")
        order_items = {
            int(it.id): it
            for it in session.scalars(select(CommerceOrderItem).where(CommerceOrderItem.order_id == order.id))
        }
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
                        CommerceReturnRequest.status.in_(("REQUESTED", "APPROVED_AWAITING_RETURN")),
                    )
                )
                or 0
            )
            remaining = int(item.quantity) - int(item.returned_quantity) - open_requested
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
        session.commit()
        return {"review_id": rev.public_id, "rating": rev.rating, "moderation_status": rev.moderation_status}
