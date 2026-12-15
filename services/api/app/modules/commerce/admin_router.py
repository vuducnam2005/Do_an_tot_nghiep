"""Website Admin REST API router (/api/v1/commerce/admin/*).

Strictly enforces staff RBAC capabilities AND branch-level location scope on every read/write/export.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import json
import secrets
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, File, Path as FastApiPath, Query, Response, UploadFile, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppServiceError, LocationAccessDeniedError
from app.db.session import session_scope
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.cart_checkout_service import serialize_order_public
from app.modules.commerce.catalog_service import (
    create_cms_draft,
    publish_cms_version,
    upsert_admin_branch_listing,
    upsert_admin_product_profile,
    upsert_admin_store_config,
)
from app.modules.commerce.fulfillment_service import (
    compute_admin_commerce_kpis,
    review_return_qc,
    transition_order_fulfillment,
    verify_one_time_pickup_code,
)
from app.modules.commerce.media_utils import MAX_PRODUCT_IMAGE_BYTES, store_validated_commerce_image
from app.modules.commerce.models import (
    CommerceBranchListing,
    CommerceFunnelEvent,
    CommerceOrder,
    CommerceOrderEvent,
    CommerceOutboxEvent,
    CommercePaymentAttempt,
    CommerceProductMedia,
    CommerceProductProfile,
    CommerceReconciliationException,
    CommerceRefund,
    CommerceReturnLine,
    CommerceReturnRequest,
    CommerceReview,
    CommerceSiteContentVersion,
    CommerceStoreConfig,
)
from app.modules.commerce.payment_service import execute_commerce_refund, execute_querydr_for_attempt
from app.modules.commerce.reservation_service import compute_online_sellable_qty
from app.modules.commerce.bank_transfer_service import (
    confirm_manual_refund_payout,
    get_payment_methods_status,
    list_admin_bank_transfers,
    verify_admin_bank_transfer,
)
from app.modules.commerce.schemas import (
    AdminBankTransferVerifyRequest,
    AdminBranchListingUpsert,
    AdminFulfillmentTransitionRequest,
    AdminManualRefundPayoutRequest,
    AdminProductProfileUpsert,
    AdminReconcileResolveRequest,
    AdminRefundExecuteRequest,
    AdminReturnQcRequest,
    AdminReviewModerateRequest,
    AdminSiteContentCreate,
    AdminStoreConfigUpsert,
    AdminVerifyPickupRequest,
)
from app.modules.commerce.vnpay import get_vnpay_configuration_status
from app.modules.organization.access import (
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.products.models import Product, ProductCategory
from app.modules.sales.profiles import resolve_sales_source_profile

commerce_admin_router = APIRouter(
    prefix="/api/v1/commerce/admin",
    tags=["Website Admin"],
)

_require_admin_view = require_permission("website_admin:view")
_require_manage_chain = require_permission("website_admin:manage_chain")
_require_manage_branch = require_permission("website_admin:manage_branch")
_require_orders_view = require_permission("commerce_orders:view")
_require_orders_fulfill = require_permission("commerce_orders:fulfill")
_require_reconcile = require_permission("commerce_payments:reconcile")
_require_refund_approve = require_permission("commerce_refunds:approve")

_ID_PAT = r"^[A-Za-z0-9._:-]{1,128}$"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _check_order_scope(session: Session, *, ns: str, user: AuthUserPublic, order: CommerceOrder) -> None:
    scope = resolve_user_location_scope_from_session(session, current_user=user, source_namespace=ns)
    if scope.enforced and not scope.has_all_access:
        if order.fulfilling_location_id not in scope.allowed_location_ids:
            raise LocationAccessDeniedError("Đơn hàng này không thuộc chi nhánh bạn phụ trách.")


@commerce_admin_router.get("/overview")
def admin_overview_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        kpis = compute_admin_commerce_kpis(session, settings=settings, current_user=current_user)
        outbox_pending = int(
            session.scalar(
                select(func.count(CommerceOutboxEvent.id)).where(
                    CommerceOutboxEvent.source_namespace == ns,
                    CommerceOutboxEvent.status.in_(("PENDING", "PROCESSING")),
                )
            )
            or 0
        )
        outbox_dead = int(
            session.scalar(
                select(func.count(CommerceOutboxEvent.id)).where(
                    CommerceOutboxEvent.source_namespace == ns,
                    CommerceOutboxEvent.status == "DEAD_LETTER",
                )
            )
            or 0
        )
        published_products = int(
            session.scalar(
                select(func.count(CommerceProductProfile.id)).where(
                    CommerceProductProfile.source_namespace == ns,
                    CommerceProductProfile.is_published_online.is_(True),
                )
            )
            or 0
        )
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    return {
        "kpis": kpis,
        "vnpay": get_vnpay_configuration_status(settings),
        "payment_methods": get_payment_methods_status(settings).model_dump(mode="json"),
        "outbox": {"pending_count": outbox_pending, "dead_letter_count": outbox_dead},
        "published_products_count": published_products,
        "storefront_app_origin": settings.storefront_app_origin or None,
        "scope": {
            "has_all_access": scope.has_all_access,
            "allowed_location_ids": list(scope.allowed_location_public_ids),
        },
        "capabilities": {
            "can_manage_chain": bool(current_user.is_admin or "website_admin:manage_chain" in current_user.permissions),
            "can_manage_branch": bool(current_user.is_admin or "website_admin:manage_branch" in current_user.permissions),
            "can_fulfill_orders": bool(current_user.is_admin or "commerce_orders:fulfill" in current_user.permissions),
            "can_reconcile": bool(current_user.is_admin or "commerce_payments:reconcile" in current_user.permissions),
            "can_approve_refund": bool(current_user.is_admin or "commerce_refunds:approve" in current_user.permissions),
            "can_cskh_manage_all": bool(current_user.is_admin or "cskh:manage_all" in current_user.permissions),
        },
    }


# --- Products & Media ---
@commerce_admin_router.get("/products")
def admin_list_products_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    q: str | None = Query(default=None, max_length=120),
    published_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1, le=500),
    page_size: int = Query(default=25, ge=1, le=100),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        stmt = (
            select(Product, ProductCategory, CommerceProductProfile)
            .outerjoin(ProductCategory, ProductCategory.id == Product.category_id)
            .outerjoin(
                CommerceProductProfile,
                (CommerceProductProfile.product_id == Product.id) & (CommerceProductProfile.source_namespace == ns),
            )
            .where(Product.source_namespace == ns)
        )
        if q and q.strip():
            like = f"%{q.strip()}%"
            stmt = stmt.where(or_(Product.product_name.ilike(like), Product.external_product_id.ilike(like)))
        if published_only:
            stmt = stmt.where(CommerceProductProfile.is_published_online.is_(True))
        rows = list(session.execute(stmt.order_by(Product.product_name.asc())).all())
        total = len(rows)
        start = (page - 1) * page_size
        slice_rows = rows[start : start + page_size]
        prod_ids = [int(p.id) for p, _, _ in slice_rows]
        media_map: dict[int, list[dict[str, Any]]] = {}
        if prod_ids:
            for m in session.scalars(
                select(CommerceProductMedia)
                .where(CommerceProductMedia.product_id.in_(prod_ids))
                .order_by(CommerceProductMedia.is_primary.desc(), CommerceProductMedia.sort_order.asc())
            ):
                media_map.setdefault(int(m.product_id), []).append(
                    {
                        "media_id": m.public_id,
                        "url": f"/api/v1/storefront/media/{m.public_id}/main",
                        "thumbnail_url": f"/api/v1/storefront/media/{m.public_id}/thumb",
                        "alt_text": m.alt_text,
                        "is_primary": bool(m.is_primary),
                    }
                )
        items = []
        for p, cat, prof in slice_rows:
            specs: dict[str, str] = {}
            if prof and prof.specifications_json:
                try:
                    raw_s = json.loads(prof.specifications_json)
                    if isinstance(raw_s, dict):
                        specs = {str(k): str(v) for k, v in raw_s.items()}
                except Exception:
                    specs = {}
            items.append(
                {
                    "product_id": p.public_id,
                    "sku": p.external_product_id,
                    "product_name": p.product_name,
                    "category": cat.name if cat else None,
                    "status": p.status,
                    "selling_price_vnd": int(p.selling_price) if p.selling_price is not None else 0,
                    "slug": prof.slug if prof else p.external_product_id.lower(),
                    "is_published_online": bool(prof.is_published_online) if prof else False,
                    "is_featured": bool(prof.is_featured) if prof else False,
                    "allow_preorder": bool(prof.allow_preorder) if prof else False,
                    "short_description": prof.short_description if prof else None,
                    "description_text": prof.description_text if prof else None,
                    "specifications": specs,
                    "policy_note": prof.policy_note if prof else None,
                    "tax_rate_pct": float(prof.tax_rate_pct) if prof else 0.0,
                    "weight_grams": int(prof.weight_grams) if prof else 0,
                    "min_shelf_life_days": int(prof.min_shelf_life_days) if prof else 0,
                    "media": media_map.get(int(p.id), []),
                }
            )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@commerce_admin_router.put("/products/{product_ref}/profile")
def admin_upsert_product_profile_endpoint(
    product_ref: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: AdminProductProfileUpsert,
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_chain)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    with session_scope(settings) as session:
        return upsert_admin_product_profile(
            session,
            settings=settings,
            current_user=current_user,
            product_ref=product_ref,
            payload=payload,
        )


@commerce_admin_router.post("/products/{product_ref}/media", status_code=status.HTTP_201_CREATED)
async def admin_upload_product_media_endpoint(
    product_ref: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_chain)],
    settings: Annotated[Settings, Depends(get_settings)],
    file: UploadFile = File(...),
    alt_text: str = Query(default="", max_length=180),
    is_primary: bool = Query(default=False),
) -> dict[str, Any]:
    raw = await file.read(MAX_PRODUCT_IMAGE_BYTES + 1)
    if len(raw) > MAX_PRODUCT_IMAGE_BYTES:
        raise AppServiceError(413, "IMAGE_TOO_LARGE", "Ảnh sản phẩm vượt giới hạn 8 MB.")
    main_rel, thumb_rel, mime_type, size_bytes, sha256_hex, width, height = store_validated_commerce_image(
        settings=settings, raw_bytes=raw, subdir="products"
    )
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        prod = session.scalar(
            select(Product).where(
                Product.source_namespace == ns,
                (Product.public_id == product_ref) | (Product.external_product_id == product_ref),
            )
        )
        if prod is None:
            raise AppServiceError(404, "PRODUCT_NOT_FOUND", "Không tìm thấy sản phẩm.")
        if is_primary:
            for prev in session.scalars(
                select(CommerceProductMedia).where(
                    CommerceProductMedia.product_id == prod.id,
                    CommerceProductMedia.is_primary.is_(True),
                )
            ):
                prev.is_primary = False
        has_any = session.scalar(
            select(CommerceProductMedia.id).where(CommerceProductMedia.product_id == prod.id).limit(1)
        )
        media = CommerceProductMedia(
            public_id=f"cmed_{secrets.token_hex(10)}",
            source_namespace=ns,
            product_id=prod.id,
            storage_relpath=main_rel,
            thumbnail_relpath=thumb_rel,
            mime_type=mime_type,
            size_bytes=size_bytes,
            sha256_hex=sha256_hex,
            width_px=width,
            height_px=height,
            alt_text=alt_text.strip() or prod.product_name[:160],
            is_primary=bool(is_primary or has_any is None),
            sort_order=0,
            uploaded_by_user_id=current_user.id,
            created_at=_now(),
        )
        session.add(media)
        session.commit()
        return {
            "media_id": media.public_id,
            "url": f"/api/v1/storefront/media/{media.public_id}/main",
            "thumbnail_url": f"/api/v1/storefront/media/{media.public_id}/thumb",
            "alt_text": media.alt_text,
            "is_primary": bool(media.is_primary),
        }


@commerce_admin_router.delete("/products/{product_ref}/media/{media_id}")
def admin_delete_product_media_endpoint(
    product_ref: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    media_id: Annotated[str, FastApiPath(pattern=r"^cmed_[0-9a-f]{16,24}$")],
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_chain)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, bool]:
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        prod = session.scalar(
            select(Product).where(
                Product.source_namespace == ns,
                (Product.public_id == product_ref) | (Product.external_product_id == product_ref),
            )
        )
        if prod is None:
            raise AppServiceError(404, "PRODUCT_NOT_FOUND", "Không tìm thấy sản phẩm.")
        media = session.scalar(
            select(CommerceProductMedia).where(
                CommerceProductMedia.public_id == media_id,
                CommerceProductMedia.product_id == prod.id,
            )
        )
        if media is None:
            raise AppServiceError(404, "MEDIA_NOT_FOUND", "Không tìm thấy ảnh sản phẩm.")
        session.delete(media)
        session.commit()
    return {"deleted": True}


# --- Stores & Branch Listings ---
@commerce_admin_router.get("/stores")
def admin_list_stores_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[dict[str, Any]]:
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
        stmt = select(OrgLocation).where(OrgLocation.source_namespace == ns).order_by(OrgLocation.location_code.asc())
        if scope.enforced and not scope.has_all_access:
            if not scope.allowed_location_ids:
                return []
            stmt = stmt.where(OrgLocation.id.in_(scope.allowed_location_ids))
        locs = list(session.scalars(stmt).all())
        cfg_map = {
            int(c.location_id): c
            for c in session.scalars(select(CommerceStoreConfig).where(CommerceStoreConfig.source_namespace == ns))
        }
        items = []
        for loc in locs:
            c = cfg_map.get(int(loc.id))
            districts: list[str] = []
            if c and c.delivery_districts_json:
                try:
                    raw = json.loads(c.delivery_districts_json)
                    if isinstance(raw, list):
                        districts = [str(x) for x in raw]
                except Exception:
                    districts = []
            items.append(
                {
                    "location_id": loc.public_id,
                    "location_code": loc.location_code,
                    "location_name": loc.location_name,
                    "city_name": loc.region_name,
                    "district_name": None,
                    "address_line": loc.address,
                    "status": loc.status,
                    "is_online_enabled": bool(c.is_online_enabled) if c else False,
                    "accepting_new_orders": bool(c.accepting_new_orders) if c else False,
                    "pickup_enabled": bool(c.pickup_enabled) if c else True,
                    "delivery_enabled": bool(c.delivery_enabled) if c else False,
                    "contact_phone": c.contact_phone if c else None,
                    "open_time_hhmm": c.open_time_hhmm if c else "08:00",
                    "close_time_hhmm": c.close_time_hhmm if c else "21:00",
                    "order_cutoff_hhmm": c.order_cutoff_hhmm if c else "19:30",
                    "prep_time_minutes": int(c.prep_time_minutes) if c else 30,
                    "pickup_hold_hours": int(c.pickup_hold_hours) if c else 48,
                    "max_daily_online_orders": int(c.max_daily_online_orders) if c else 200,
                    "base_shipping_fee_vnd": int(c.base_shipping_fee_vnd) if c else 25000,
                    "free_shipping_threshold_vnd": int(c.free_shipping_threshold_vnd) if (c and c.free_shipping_threshold_vnd is not None) else None,
                    "delivery_districts": districts,
                    "local_notice_text": c.local_notice_text if c else None,
                }
            )
    return items


@commerce_admin_router.put("/stores/{location_id}/config")
def admin_upsert_store_config_endpoint(
    location_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: AdminStoreConfigUpsert,
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_branch)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    with session_scope(settings) as session:
        res = upsert_admin_store_config(
            session,
            settings=settings,
            current_user=current_user,
            location_public_id=location_id,
            payload=payload,
        )
        return res.model_dump(mode="json")


@commerce_admin_router.get("/stores/{location_id}/listings")
def admin_list_branch_listings_endpoint(
    location_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[dict[str, Any]]:
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
        assert_location_id_permitted(scope, location_id)
        loc = session.scalar(select(OrgLocation).where(OrgLocation.source_namespace == ns, OrgLocation.public_id == location_id))
        if loc is None:
            raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy chi nhánh.")
        prods = list(
            session.execute(
                select(Product, CommerceProductProfile)
                .join(
                    CommerceProductProfile,
                    (CommerceProductProfile.product_id == Product.id) & (CommerceProductProfile.source_namespace == ns),
                )
                .where(Product.source_namespace == ns, CommerceProductProfile.is_published_online.is_(True))
                .order_by(Product.product_name.asc())
            ).all()
        )
        bl_map = {
            int(b.product_id): b
            for b in session.scalars(
                select(CommerceBranchListing).where(
                    CommerceBranchListing.source_namespace == ns,
                    CommerceBranchListing.location_id == loc.id,
                )
            )
        }
        items = []
        for p, prof in prods:
            bl = bl_map.get(int(p.id))
            sellable = compute_online_sellable_qty(
                session,
                source_namespace=ns,
                location_id=int(loc.id),
                product_id=int(p.id),
                min_shelf_life_days=int(prof.min_shelf_life_days),
            )
            items.append(
                {
                    "location_id": loc.public_id,
                    "product_id": p.public_id,
                    "sku": p.external_product_id,
                    "product_name": p.product_name,
                    "selling_price_vnd": int(p.selling_price or 0),
                    "sellable_quantity": int(sellable),
                    "is_listed": bool(bl.is_listed) if bl else True,
                    "allow_preorder_local": bool(bl.allow_preorder_local) if bl else bool(prof.allow_preorder),
                    "prep_time_minutes_override": bl.prep_time_minutes_override if bl else None,
                    "max_qty_per_order": int(bl.max_qty_per_order) if bl else 20,
                }
            )
    return items


@commerce_admin_router.put("/stores/{location_id}/listings/{product_ref}")
def admin_upsert_branch_listing_endpoint(
    location_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    product_ref: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: AdminBranchListingUpsert,
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_branch)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    with session_scope(settings) as session:
        return upsert_admin_branch_listing(
            session,
            settings=settings,
            current_user=current_user,
            location_public_id=location_id,
            product_ref=product_ref,
            payload=payload,
        )


# --- CMS Draft / Publish / Rollback ---
@commerce_admin_router.get("/cms/versions")
def admin_list_cms_versions_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    content_key: str | None = Query(default=None, max_length=80),
) -> list[dict[str, Any]]:
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
        stmt = select(CommerceSiteContentVersion).where(CommerceSiteContentVersion.source_namespace == ns)
        if content_key and content_key.strip():
            stmt = stmt.where(CommerceSiteContentVersion.content_key == content_key.strip().lower())
        if scope.enforced and not scope.has_all_access:
            stmt = stmt.where(CommerceSiteContentVersion.location_id.in_(scope.allowed_location_ids))
        rows = list(session.scalars(stmt.order_by(desc(CommerceSiteContentVersion.created_at)).limit(100)).all())
        loc_pub_map = {
            int(loc.id): loc.public_id
            for loc in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns))
        }
        items = []
        for r in rows:
            try:
                parsed = json.loads(r.payload_json)
            except Exception:
                parsed = {}
            items.append(
                {
                    "content_id": r.public_id,
                    "content_key": r.content_key,
                    "content_type": r.content_type,
                    "location_id": loc_pub_map.get(int(r.location_id)) if r.location_id else None,
                    "version_number": int(r.version_number),
                    "status": r.status,
                    "title": r.title,
                    "payload": parsed,
                    "published_at": r.published_at.isoformat() if r.published_at else None,
                    "created_at": r.created_at.isoformat(),
                }
            )
    return items


@commerce_admin_router.post("/cms/drafts", status_code=status.HTTP_201_CREATED)
def admin_create_cms_draft_endpoint(
    payload: AdminSiteContentCreate,
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    with session_scope(settings) as session:
        return create_cms_draft(session, settings=settings, current_user=current_user, payload=payload)


@commerce_admin_router.post("/cms/versions/{content_id}/publish")
def admin_publish_cms_version_endpoint(
    content_id: Annotated[str, FastApiPath(pattern=r"^cms_[0-9a-f]{16,24}$")],
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    with session_scope(settings) as session:
        return publish_cms_version(
            session, settings=settings, current_user=current_user, content_public_id=content_id
        )


@commerce_admin_router.post("/cms/versions/{content_id}/rollback")
def admin_rollback_cms_version_endpoint(
    content_id: Annotated[str, FastApiPath(pattern=r"^cms_[0-9a-f]{16,24}$")],
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        old = session.scalar(
            select(CommerceSiteContentVersion).where(
                CommerceSiteContentVersion.source_namespace == ns,
                CommerceSiteContentVersion.public_id == content_id,
            )
        )
        if old is None:
            raise AppServiceError(404, "CMS_VERSION_NOT_FOUND", "Không tìm thấy phiên bản nội dung để khôi phục.")
        loc_pub: str | None = None
        if old.location_id is not None:
            loc = session.get(OrgLocation, old.location_id)
            loc_pub = loc.public_id if loc else None
        draft = create_cms_draft(
            session,
            settings=settings,
            current_user=current_user,
            payload=AdminSiteContentCreate(
                content_key=old.content_key,
                content_type=old.content_type,  # type: ignore[arg-type]
                location_id=loc_pub,
                title=f"{old.title} (khôi phục v{old.version_number})"[:180],
                payload=json.loads(old.payload_json),
            ),
        )
        return publish_cms_version(
            session, settings=settings, current_user=current_user, content_public_id=draft["content_id"]
        )


# --- Orders, Fulfillment & Pickup Verify ---
@commerce_admin_router.get("/orders")
def admin_list_orders_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_orders_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    order_status: str | None = Query(default=None, max_length=36),
    payment_status: str | None = Query(default=None, max_length=36),
    fulfillment_mode: str | None = Query(default=None, max_length=24),
    location_id: str | None = Query(default=None, max_length=40),
    environment_mode: str | None = Query(default=None, max_length=24),
    q: str | None = Query(default=None, max_length=80),
    page: int = Query(default=1, ge=1, le=500),
    page_size: int = Query(default=25, ge=1, le=100),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
        stmt = select(CommerceOrder).where(CommerceOrder.source_namespace == ns)
        if scope.enforced and not scope.has_all_access:
            if not scope.allowed_location_ids:
                return {"items": [], "total": 0, "page": page, "page_size": page_size}
            stmt = stmt.where(CommerceOrder.fulfilling_location_id.in_(scope.allowed_location_ids))
        if location_id and location_id.strip():
            assert_location_id_permitted(scope, location_id.strip())
            loc = session.scalar(
                select(OrgLocation).where(OrgLocation.source_namespace == ns, OrgLocation.public_id == location_id.strip())
            )
            if loc is None:
                return {"items": [], "total": 0, "page": page, "page_size": page_size}
            stmt = stmt.where(CommerceOrder.fulfilling_location_id == loc.id)
        if order_status:
            stmt = stmt.where(CommerceOrder.order_status == order_status)
        if payment_status:
            stmt = stmt.where(CommerceOrder.payment_status == payment_status)
        if fulfillment_mode:
            stmt = stmt.where(CommerceOrder.fulfillment_mode == fulfillment_mode)
        if environment_mode:
            stmt = stmt.where(CommerceOrder.environment_mode == environment_mode)
        if q and q.strip():
            like = f"%{q.strip()}%"
            stmt = stmt.where(or_(CommerceOrder.order_code.ilike(like), CommerceOrder.public_id.ilike(like)))
        total = int(session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        rows = session.scalars(
            stmt.order_by(desc(CommerceOrder.created_at)).offset((page - 1) * page_size).limit(page_size)
        ).all()
        items = [
            serialize_order_public(session, settings=settings, order=o, include_pickup_code=False).model_dump(mode="json")
            for o in rows
        ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@commerce_admin_router.get("/orders/{order_id}")
def admin_get_order_detail_endpoint(
    order_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_orders_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        order = session.scalar(
            select(CommerceOrder).where(CommerceOrder.source_namespace == ns, CommerceOrder.public_id == order_id)
        )
        if order is None:
            raise AppServiceError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng.")
        _check_order_scope(session, ns=ns, user=current_user, order=order)
        # Never expose plaintext pickup_code to staff!
        return serialize_order_public(session, settings=settings, order=order, include_pickup_code=False).model_dump(mode="json")


@commerce_admin_router.post("/orders/{order_id}/fulfillment")
def admin_transition_order_fulfillment_endpoint(
    order_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: AdminFulfillmentTransitionRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_orders_fulfill)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    with session_scope(settings) as session:
        return transition_order_fulfillment(
            session, settings=settings, current_user=current_user, order_public_id=order_id, payload=payload
        )


@commerce_admin_router.post("/orders/{order_id}/verify-pickup")
def admin_verify_pickup_endpoint(
    order_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: AdminVerifyPickupRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_orders_fulfill)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    with session_scope(settings) as session:
        return verify_one_time_pickup_code(
            session,
            settings=settings,
            current_user=current_user,
            order_public_id=order_id,
            supplied_code=payload.pickup_code,
        )


# --- Manual Bank Transfer Verification Queue (MB static QR) ---
@commerce_admin_router.get("/bank-transfers")
def admin_list_bank_transfers_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_reconcile)],
    settings: Annotated[Settings, Depends(get_settings)],
    filter_group: Literal[
        "ALL",
        "AWAITING_TRANSFER",
        "CUSTOMER_REPORTED",
        "VERIFIED_PAID",
        "RECONCILIATION_REQUIRED",
        "REJECTED",
        "EXPIRED",
        "CANCELLED",
    ] = Query(default="ALL"),
    q: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1, le=500),
    page_size: int = Query(default=30, ge=1, le=100),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return list_admin_bank_transfers(
            session,
            settings=settings,
            current_user=current_user,
            filter_group=filter_group,
            q=q,
            page=page,
            page_size=page_size,
        )


@commerce_admin_router.post("/bank-transfers/{btr_id}/verify")
def admin_verify_bank_transfer_endpoint(
    btr_id: Annotated[str, FastApiPath(pattern=r"^btr_[0-9a-f]{16,24}$")],
    payload: AdminBankTransferVerifyRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_reconcile)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    with session_scope(settings) as session:
        return verify_admin_bank_transfer(
            session,
            settings=settings,
            current_user=current_user,
            btr_public_id=btr_id,
            payload=payload,
        )


# --- Payments, QueryDr, Reconciliation Exceptions & Step-up Refunds ---
@commerce_admin_router.get("/payments")
def admin_list_payments_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_reconcile)],
    settings: Annotated[Settings, Depends(get_settings)],
    page: int = Query(default=1, ge=1, le=500),
    page_size: int = Query(default=30, ge=1, le=100),
) -> list[dict[str, Any]]:
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
        stmt = (
            select(CommercePaymentAttempt, CommerceOrder)
            .join(CommerceOrder, CommerceOrder.id == CommercePaymentAttempt.order_id)
            .where(CommercePaymentAttempt.source_namespace == ns)
        )
        if scope.enforced and not scope.has_all_access:
            if not scope.allowed_location_ids:
                return []
            stmt = stmt.where(CommerceOrder.fulfilling_location_id.in_(scope.allowed_location_ids))
        rows = session.execute(
            stmt.order_by(desc(CommercePaymentAttempt.created_at)).offset((page - 1) * page_size).limit(page_size)
        ).all()
        return [
            {
                "attempt_id": a.public_id,
                "order_id": o.public_id,
                "order_code": o.order_code,
                "environment_mode": a.environment_mode,
                "vnp_txn_ref": a.vnp_txn_ref,
                "vnp_transaction_no": a.vnp_transaction_no,
                "amount_vnd": int(a.amount_vnd),
                "status": a.status,
                "vnp_response_code": a.vnp_response_code,
                "vnp_transaction_status": a.vnp_transaction_status,
                "bank_code": a.bank_code,
                "confirmed_at": a.confirmed_at.isoformat() if a.confirmed_at else None,
                "created_at": a.created_at.isoformat(),
            }
            for a, o in rows
        ]


@commerce_admin_router.post("/payments/{attempt_id}/querydr")
def admin_querydr_endpoint(
    attempt_id: Annotated[str, FastApiPath(pattern=r"^cpay_[0-9a-f]{16,24}$")],
    current_user: Annotated[AuthUserPublic, Depends(_require_reconcile)],
    settings: Annotated[Settings, Depends(get_settings)],
    env_mode: Literal["sandbox", "live"] = Query(default="sandbox"),
) -> dict[str, Any]:
    with session_scope(settings) as session:
        return execute_querydr_for_attempt(
            session,
            settings=settings,
            attempt_public_id=attempt_id,
            env_mode=env_mode,
            current_user=current_user,
        )


@commerce_admin_router.get("/reconciliation-exceptions")
def admin_list_exceptions_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_reconcile)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[dict[str, Any]]:
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
        stmt = (
            select(CommerceReconciliationException, CommerceOrder)
            .join(CommerceOrder, CommerceOrder.id == CommerceReconciliationException.order_id)
            .where(CommerceReconciliationException.source_namespace == ns)
        )
        if scope.enforced and not scope.has_all_access:
            if not scope.allowed_location_ids:
                return []
            stmt = stmt.where(CommerceOrder.fulfilling_location_id.in_(scope.allowed_location_ids))
        rows = session.execute(stmt.order_by(desc(CommerceReconciliationException.created_at)).limit(100)).all()
        return [
            {
                "exception_id": ex.public_id,
                "order_id": o.public_id,
                "order_code": o.order_code,
                "exception_type": ex.exception_type,
                "amount_vnd": int(ex.amount_vnd),
                "status": ex.status,
                "summary_vi": ex.summary_vi,
                "resolution_note": ex.resolution_note,
                "created_at": ex.created_at.isoformat(),
                "resolved_at": ex.resolved_at.isoformat() if ex.resolved_at else None,
            }
            for ex, o in rows
        ]


@commerce_admin_router.post("/reconciliation-exceptions/{exception_id}/resolve")
def admin_resolve_exception_endpoint(
    exception_id: Annotated[str, FastApiPath(pattern=r"^rexc_[0-9a-f]{16,24}$")],
    payload: AdminReconcileResolveRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_reconcile)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    now = _now()
    with session_scope(settings) as session:
        ex = session.scalar(
            select(CommerceReconciliationException)
            .where(
                CommerceReconciliationException.source_namespace == ns,
                CommerceReconciliationException.public_id == exception_id,
            )
            .with_for_update()
        )
        if ex is None:
            raise AppServiceError(404, "EXCEPTION_NOT_FOUND", "Không tìm thấy ngoại lệ đối soát.")
        order = session.get(CommerceOrder, ex.order_id)
        if order is None:
            raise AppServiceError(404, "ORDER_NOT_FOUND", "Không tìm thấy đơn hàng liên quan.")
        _check_order_scope(session, ns=ns, user=current_user, order=order)
        if ex.status == "RESOLVED":
            raise AppServiceError(409, "EXCEPTION_ALREADY_RESOLVED", "Ngoại lệ đối soát này đã được đóng trước đó.")
        ex.status = "RESOLVED"
        ex.resolution_note = payload.resolution_note.strip()
        ex.resolved_by_user_id = current_user.id
        ex.resolved_at = now
        if payload.mark_settled_attempt_id and (
            current_user.is_admin or "commerce_refunds:approve" in current_user.permissions
        ):
            att = session.scalar(
                select(CommercePaymentAttempt)
                .where(
                    CommercePaymentAttempt.order_id == order.id,
                    CommercePaymentAttempt.public_id == payload.mark_settled_attempt_id,
                    CommercePaymentAttempt.status == "PAID",
                )
                .with_for_update()
            )
            if att is None:
                raise AppServiceError(404, "PAID_ATTEMPT_NOT_FOUND", "Không tìm thấy giao dịch đã thanh toán hợp lệ.")
            if att.settlement_status == "SETTLED":
                raise AppServiceError(409, "ATTEMPT_ALREADY_SETTLED", "Giao dịch này đã được ghi nhận quyết toán trước đó.")
            att.settlement_status = "SETTLED"
            att.settled_at = now
            order.settled_amount_vnd = Decimal(order.settled_amount_vnd) + Decimal(att.amount_vnd)
            order.gateway_fee_vnd = Decimal(order.gateway_fee_vnd) + Decimal(payload.gateway_fee_vnd)
        session.add(
            CommerceOrderEvent(
                order_id=order.id,
                actor_type="STAFF",
                actor_ref_id=current_user.username,
                event_type="RECONCILIATION_RESOLVED",
                summary_vi=f"Đã đối soát ngoại lệ: {ex.resolution_note[:200]}",
                created_at=now,
            )
        )
        session.commit()
        return {"exception_id": ex.public_id, "status": ex.status}


@commerce_admin_router.get("/returns")
def admin_list_returns_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_orders_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[dict[str, Any]]:
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
        stmt = (
            select(CommerceReturnRequest, CommerceOrder)
            .join(CommerceOrder, CommerceOrder.id == CommerceReturnRequest.order_id)
            .where(CommerceReturnRequest.source_namespace == ns)
        )
        if scope.enforced and not scope.has_all_access:
            if not scope.allowed_location_ids:
                return []
            stmt = stmt.where(CommerceReturnRequest.location_id.in_(scope.allowed_location_ids))
        rows = session.execute(stmt.order_by(desc(CommerceReturnRequest.created_at)).limit(100)).all()
        items = []
        for ret, o in rows:
            lines = [
                {
                    "return_line_id": int(rl.id),
                    "order_item_id": int(rl.order_item_id),
                    "quantity": int(rl.quantity),
                    "qc_disposition": rl.qc_disposition,
                    "line_refund_estimate_vnd": int(rl.refundable_amount_vnd),
                }
                for rl in session.scalars(
                    select(CommerceReturnLine).where(CommerceReturnLine.return_request_id == ret.id)
                )
            ]
            items.append(
                {
                    "return_request_id": ret.public_id,
                    "order_id": o.public_id,
                    "order_code": o.order_code,
                    "request_type": ret.request_type,
                    "status": ret.status,
                    "reason_vi": ret.reason_vi,
                    "staff_note": ret.staff_note,
                    "lines": lines,
                    "created_at": ret.created_at.isoformat(),
                }
            )
    return items


@commerce_admin_router.post("/returns/{return_id}/qc")
def admin_return_qc_endpoint(
    return_id: Annotated[str, FastApiPath(pattern=r"^cret_[0-9a-f]{16,24}$")],
    payload: AdminReturnQcRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_orders_fulfill)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    with session_scope(settings) as session:
        return review_return_qc(
            session,
            settings=settings,
            current_user=current_user,
            return_public_id=return_id,
            payload=payload,
        )


@commerce_admin_router.get("/refunds")
def admin_list_refunds_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_reconcile)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[dict[str, Any]]:
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
        stmt = (
            select(CommerceRefund, CommerceOrder)
            .join(CommerceOrder, CommerceOrder.id == CommerceRefund.order_id)
            .where(CommerceRefund.source_namespace == ns)
        )
        if scope.enforced and not scope.has_all_access:
            if not scope.allowed_location_ids:
                return []
            stmt = stmt.where(CommerceOrder.fulfilling_location_id.in_(scope.allowed_location_ids))
        rows = session.execute(stmt.order_by(desc(CommerceRefund.created_at)).limit(100)).all()
        return [
            {
                "refund_id": rf.public_id,
                "order_id": o.public_id,
                "order_code": o.order_code,
                "refund_type": rf.refund_type,
                "refund_channel": rf.refund_channel,
                "amount_vnd": int(rf.amount_vnd),
                "status": rf.status,
                "reason_vi": rf.reason_vi,
                "payout_reference": rf.payout_reference,
                "vnp_response_code": rf.vnp_response_code,
                "vnp_transaction_status": rf.vnp_transaction_status,
                "completed_at": rf.completed_at.isoformat() if rf.completed_at else None,
                "created_at": rf.created_at.isoformat(),
            }
            for rf, o in rows
        ]


@commerce_admin_router.post("/orders/{order_id}/refunds", status_code=status.HTTP_201_CREATED)
def admin_execute_refund_endpoint(
    order_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: AdminRefundExecuteRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_refund_approve)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    with session_scope(settings) as session:
        return execute_commerce_refund(
            session,
            settings=settings,
            current_user=current_user,
            order_public_id=order_id,
            amount_vnd=payload.amount_vnd,
            reason_vi=payload.reason_vi,
            idempotency_key=payload.idempotency_key,
            current_password=payload.current_password,
            mfa_code=payload.mfa_code,
            return_request_public_id=payload.return_request_id,
            env_mode=payload.env_mode,
        )


@commerce_admin_router.post("/refunds/{refund_id}/confirm-manual-payout")
def admin_confirm_manual_refund_payout_endpoint(
    refund_id: Annotated[str, FastApiPath(pattern=r"^cref_[0-9a-f]{16,24}$")],
    payload: AdminManualRefundPayoutRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_refund_approve)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    with session_scope(settings) as session:
        return confirm_manual_refund_payout(
            session,
            settings=settings,
            current_user=current_user,
            refund_public_id=refund_id,
            payload=payload,
        )


# --- Reviews Moderation & Funnel Analytics ---
@commerce_admin_router.get("/reviews")
def admin_list_reviews_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[dict[str, Any]]:
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
        stmt = (
            select(CommerceReview, Product, CommerceOrder)
            .join(Product, Product.id == CommerceReview.product_id)
            .join(CommerceOrder, CommerceOrder.id == CommerceReview.order_id)
            .where(CommerceReview.source_namespace == ns)
        )
        if scope.enforced and not scope.has_all_access:
            if not scope.allowed_location_ids:
                return []
            stmt = stmt.where(CommerceOrder.fulfilling_location_id.in_(scope.allowed_location_ids))
        rows = session.execute(stmt.order_by(desc(CommerceReview.created_at)).limit(100)).all()
        return [
            {
                "review_id": r.public_id,
                "product_name": p.product_name,
                "sku": p.external_product_id,
                "order_code": o.order_code,
                "rating": int(r.rating),
                "comment_text": r.comment_text,
                "moderation_status": r.moderation_status,
                "moderation_reason": r.moderation_reason,
                "store_reply_text": r.store_reply_text,
                "created_at": r.created_at.isoformat(),
            }
            for r, p, o in rows
        ]


@commerce_admin_router.patch("/reviews/{review_id}")
def admin_moderate_review_endpoint(
    review_id: Annotated[str, FastApiPath(pattern=r"^crev_[0-9a-f]{16,24}$")],
    payload: AdminReviewModerateRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_branch)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    now = _now()
    with session_scope(settings) as session:
        rev = session.scalar(
            select(CommerceReview).where(CommerceReview.source_namespace == ns, CommerceReview.public_id == review_id)
        )
        if rev is None:
            raise AppServiceError(404, "REVIEW_NOT_FOUND", "Không tìm thấy đánh giá.")
        order = session.get(CommerceOrder, rev.order_id)
        if order is not None:
            _check_order_scope(session, ns=ns, user=current_user, order=order)
        if payload.moderation_status in ("PUBLISHED", "HIDDEN_SPAM"):
            if not (current_user.is_admin or "website_admin:manage_chain" in current_user.permissions):
                raise LocationAccessDeniedError("Chỉ quản trị toàn chuỗi mới được ẩn hoặc xuất bản lại đánh giá.")
        if payload.moderation_status is not None:
            rev.moderation_status = payload.moderation_status
            rev.moderation_reason = (payload.moderation_reason or "").strip() or None
        if payload.store_reply_text is not None:
            rev.store_reply_text = payload.store_reply_text.strip() or None
            rev.store_replied_by_user_id = current_user.id
            rev.store_replied_at = now
        rev.updated_at = now
        session.commit()
        return {"review_id": rev.public_id, "moderation_status": rev.moderation_status, "store_reply_text": rev.store_reply_text}


@commerce_admin_router.get("/analytics/funnel")
def admin_funnel_analytics_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
        ev_stmt = select(CommerceFunnelEvent.event_type, func.count(CommerceFunnelEvent.id)).where(
            CommerceFunnelEvent.source_namespace == ns,
            CommerceFunnelEvent.is_bot_filtered.is_(False),
        )
        ord_stmt = select(CommerceOrder).where(CommerceOrder.source_namespace == ns)
        if scope.enforced and not scope.has_all_access:
            if not scope.allowed_location_ids:
                return {"funnel_counts": {}, "orders_by_mode": {}, "on_time_rate_pct": None, "cancel_count": 0}
            ev_stmt = ev_stmt.where(CommerceFunnelEvent.location_id.in_(scope.allowed_location_ids))
            ord_stmt = ord_stmt.where(CommerceOrder.fulfilling_location_id.in_(scope.allowed_location_ids))
        funnel_rows = session.execute(ev_stmt.group_by(CommerceFunnelEvent.event_type)).all()
        funnel_counts = {str(k): int(v) for k, v in funnel_rows}
        orders = list(session.scalars(ord_stmt).all())
        by_mode: dict[str, int] = {}
        completed = 0
        on_time = 0
        cancelled = 0
        for o in orders:
            by_mode[o.fulfillment_mode] = by_mode.get(o.fulfillment_mode, 0) + 1
            if o.order_status == "CANCELLED":
                cancelled += 1
            if o.order_status == "COMPLETED":
                completed += 1
                if o.promised_ready_at is None or o.completed_at is None or o.completed_at <= o.promised_ready_at:
                    on_time += 1
        return {
            "funnel_counts": funnel_counts,
            "orders_by_mode": by_mode,
            "completed_orders": completed,
            "cancel_count": cancelled,
            "on_time_rate_pct": round((on_time / completed) * 100.0, 1) if completed > 0 else None,
        }
