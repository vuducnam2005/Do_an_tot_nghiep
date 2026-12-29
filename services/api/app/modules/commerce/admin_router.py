"""Website Admin REST API router (/api/v1/commerce/admin/*).

Strictly enforces staff RBAC capabilities AND branch-level location scope on every read/write/export.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
import secrets
from typing import Annotated, Any, Literal, Sequence

from fastapi import APIRouter, Depends, File, Path as FastApiPath, Query, Request, Response, UploadFile, status
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from sqlalchemy import and_, case, desc, func, or_, select, update as sa_update
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings, resolve_primary_storefront_origin
from app.core.errors import AppServiceError, LocationAccessDeniedError, RolePermissionDeniedError
from app.db.session import session_scope
from app.modules.audit.writer import record_central_audit_event
from app.modules.auth.dependencies import extract_optional_bearer_token, require_business_user, require_permission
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
from app.modules.commerce.media_utils import (
    MAX_PRODUCT_IMAGE_BYTES,
    CachedMediaEntry,
    build_media_etag,
    check_etag_not_modified,
    get_cached_media_entry,
    resolve_safe_commerce_path,
    set_cached_media_entry,
    store_validated_commerce_image,
)
from app.modules.commerce.models import (
    CommerceBankTransferRequest,
    CommerceBranchListing,
    CommerceFunnelEvent,
    CommerceOrder,
    CommerceOrderEvent,
    CommerceOrderServiceReview,
    CommerceOutboxEvent,
    CommercePaymentAttempt,
    CommerceProductMedia,
    CommerceProductProfile,
    CommerceReconciliationException,
    CommerceRefund,
    CommerceReturnLine,
    CommerceReturnRequest,
    CommerceReview,
    CommerceShippingPolicy,
    CommerceShippingQuote,
    CommerceSiteContentVersion,
    CommerceStoreConfig,
    StorefrontCustomerAccount,
)
from app.modules.commerce.money_decisions import decide_order_money, list_orders_needing_money_decision
from app.modules.commerce.order_realtime_bus import (
    compute_admin_orders_fingerprint,
    notify_order_realtime,
    stream_admin_orders_sse,
)
from app.modules.commerce.order_money import UNDECIDED, count_money_reviews, read_order_money
from app.modules.commerce.payment_service import execute_querydr_for_attempt
from app.modules.commerce.refund_service import (
    COMMITTED_REFUND_STATUSES,
    check_refund_with_provider,
    execute_commerce_refund,
    list_refunds,
    reconcile_refund,
    send_saved_refund,
)
from app.modules.commerce.reservation_service import (
    compute_online_sellable_qty,
    compute_online_sellable_qty_map,
)
from app.modules.commerce.scheduled_pickup import available_order_actions, is_scheduled, supply_view
from app.modules.commerce.shipping_service import (
    create_shipping_policy_version,
    get_or_create_active_shipping_policy,
    rank_nearest_stores,
    serialize_shipping_policy,
)
from app.modules.commerce.map_service import (
    autocomplete_address,
    get_admin_map_status,
    get_place_details,
    get_public_map_config,
    validate_wgs84_coords,
)
from app.modules.commerce.search_utils import (
    ADMIN_CATALOG_SUMMARY_CACHE,
    build_product_search_text,
    escape_like,
    invalidate_catalog_cache,
    normalize_vi,
)
from app.modules.commerce.bank_transfer_service import (
    confirm_manual_refund_payout,
    get_payment_methods_status,
    list_admin_bank_transfers,
    reconcile_incoming_bank_transaction,
    verify_admin_bank_transfer,
)
from app.modules.commerce.customer_admin_service import format_customer_code
from app.modules.commerce.schemas import (
    AdminBankStatementReconcileRequest,
    AdminBankTransferVerifyRequest,
    AdminBranchListingUpsert,
    AdminCustomerStatusRequest,
    AdminExpiryMarkdownApproveRequest,
    AdminExpiryMarkdownEndRequest,
    AdminExpiryMarkdownProposeRequest,
    AdminFulfillmentTransitionRequest,
    AdminManualRefundPayoutRequest,
    AdminMoneyDecisionRequest,
    AdminProductBulkActionRequest,
    AdminProductCorePatchRequest,
    AdminProductMediaPatchRequest,
    AdminProductMediaReorderRequest,
    AdminProductProfileUpsert,
    AdminPromotionCreateRequest,
    AdminPromotionPreviewRequest,
    AdminPromotionStatusRequest,
    AdminPromotionUpdateRequest,
    AdminReconcileResolveRequest,
    AdminRefundExecuteRequest,
    AdminRefundReconcileRequest,
    AdminRefundSendRequest,
    AdminReturnQcRequest,
    AdminReviewModerateRequest,
    AdminServiceReviewReplyRequest,
    AdminShippingPolicySimulateRequest,
    AdminShippingPolicyUpdateRequest,
    AdminSiteContentCreate,
    AdminStoreConfigUpsert,
    AdminStoreGeoUpdateRequest,
    AdminStoreVerifyGeoRequest,
    AdminStorefrontRecRulePatchRequest,
    AdminStorefrontRecRuleUpsertRequest,
    AdminVerifyPickupRequest,
    AdminVoucherCreateRequest,
    AdminVoucherStatusRequest,
    AdminVoucherUpdateRequest,
)
from app.modules.commerce.vnpay import get_vnpay_configuration_status
from app.modules.finance.cost_snapshots import describe_online_costs
from app.modules.organization.access import (
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.products.models import Product, ProductCategory, ProductVariant
from app.modules.products.profitability import user_can_view_cost
from app.modules.sales.publication import get_order_report_status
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


def _require_service_review_reply(
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
) -> AuthUserPublic:
    if (
        current_user.is_admin
        or "website_admin:manage_branch" in current_user.permissions
        or "commerce_orders:fulfill" in current_user.permissions
    ):
        return current_user
    raise RolePermissionDeniedError()

_ID_PAT = r"^[A-Za-z0-9._:-]{1,128}$"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _check_order_scope(session: Session, *, ns: str, user: AuthUserPublic, order: CommerceOrder) -> None:
    scope = resolve_user_location_scope_from_session(session, current_user=user, source_namespace=ns)
    if scope.enforced and not scope.has_all_access:
        if order.fulfilling_location_id not in scope.allowed_location_ids:
            raise LocationAccessDeniedError("Đơn hàng này không thuộc chi nhánh bạn phụ trách.")


def _money_still_open(session: Session, order: CommerceOrder) -> bool:
    money = read_order_money(session, order)
    return money.to_return > 0 or (order.order_status in UNDECIDED and money.received > 0)


def _add_recorded_costs(
    session: Session, *, user: AuthUserPublic, orders: Sequence[CommerceOrder], payloads: Sequence[dict[str, Any]]
) -> None:
    """Put the cost kept at issue on each order line. Without the cost permission the key is not sent at all."""
    if not user_can_view_cost(user):
        return
    costs = describe_online_costs(session, orders)
    for payload in payloads:
        for item in payload["items"]:
            item["recorded_cost"] = costs.get(item["order_item_id"])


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
                select(func.count(CommerceProductProfile.id))
                .join(Product, Product.id == CommerceProductProfile.product_id)
                .where(
                    CommerceProductProfile.source_namespace == ns,
                    Product.source_namespace == ns,
                    Product.status == "ACTIVE",
                    CommerceProductProfile.is_published_online.is_(True),
                )
            )
            or 0
        )
        total_active_products = int(
            session.scalar(
                select(func.count(Product.id)).where(
                    Product.source_namespace == ns,
                    Product.status == "ACTIVE",
                )
            )
            or 0
        )
        has_media_subq = (
            select(CommerceProductMedia.product_id)
            .where(CommerceProductMedia.source_namespace == ns)
            .distinct()
        )
        missing_image_published = int(
            session.scalar(
                select(func.count(CommerceProductProfile.id))
                .join(Product, Product.id == CommerceProductProfile.product_id)
                .where(
                    CommerceProductProfile.source_namespace == ns,
                    Product.source_namespace == ns,
                    Product.status == "ACTIVE",
                    CommerceProductProfile.is_published_online.is_(True),
                    ~Product.id.in_(has_media_subq),
                )
            )
            or 0
        )
        categories_count = int(
            session.scalar(
                select(func.count(func.distinct(Product.category_id)))
                .join(
                    CommerceProductProfile,
                    (CommerceProductProfile.product_id == Product.id)
                    & (CommerceProductProfile.source_namespace == ns),
                )
                .where(
                    Product.source_namespace == ns,
                    Product.status == "ACTIVE",
                    Product.category_id.is_not(None),
                    CommerceProductProfile.is_published_online.is_(True),
                )
            )
            or 0
        )
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
        allowed_loc_ids = list(scope.allowed_location_ids)
        can_reconcile = bool(current_user.is_admin or "commerce_payments:reconcile" in current_user.permissions)
        can_fulfill = bool(current_user.is_admin or "commerce_orders:fulfill" in current_user.permissions)
        can_cskh = bool(current_user.is_admin or "cskh:use" in current_user.permissions)
        can_cskh_all = bool(
            (current_user.is_admin or "cskh:manage_all" in current_user.permissions)
            and getattr(current_user, "location_access_mode", "ALL_LOCATIONS") == "ALL_LOCATIONS"
        )

        pending_bank_transfers = 0
        pending_bank_transfer_reviews = 0
        if can_reconcile and not (scope.enforced and not scope.has_all_access and not allowed_loc_ids):
            btr_all_stmt = (
                select(func.count(CommerceBankTransferRequest.id))
                .join(CommerceOrder, CommerceOrder.id == CommerceBankTransferRequest.order_id)
                .where(
                    CommerceBankTransferRequest.source_namespace == ns,
                    CommerceBankTransferRequest.status.in_(
                        ("AWAITING_TRANSFER", "CUSTOMER_REPORTED", "RECONCILIATION_REQUIRED")
                    ),
                )
            )
            if scope.enforced and not scope.has_all_access:
                btr_all_stmt = btr_all_stmt.where(CommerceOrder.fulfilling_location_id.in_(allowed_loc_ids))
            pending_bank_transfers = int(session.scalar(btr_all_stmt) or 0)
            pending_bank_transfer_reviews = count_money_reviews(
                session,
                source_namespace=ns,
                location_ids=allowed_loc_ids if scope.enforced and not scope.has_all_access else None,
            )

        pending_orders = 0
        if can_fulfill and not (scope.enforced and not scope.has_all_access and not allowed_loc_ids):
            ord_stmt = select(func.count(CommerceOrder.id)).where(
                CommerceOrder.source_namespace == ns,
                or_(
                    (
                        (CommerceOrder.order_status == "CONFIRMED")
                        & CommerceOrder.fulfillment_status.in_(
                            ("AWAITING_CONFIRMATION", "PREPARING", "PICKUP_OVERDUE")
                        )
                    ),
                    # Waiting for the store: a pickup date to offer, or goods to bring over.
                    CommerceOrder.order_status.in_(("EXCEPTION_REVIEW", "DRAFT_PREORDER")),
                    (CommerceOrder.order_status == "CONFIRMED")
                    & (CommerceOrder.fulfillment_status == "WAITING_STOCK_TRANSFER"),
                ),
            )
            if scope.enforced and not scope.has_all_access:
                ord_stmt = ord_stmt.where(CommerceOrder.fulfilling_location_id.in_(allowed_loc_ids))
            pending_orders = int(session.scalar(ord_stmt) or 0)

        from app.modules.cskh.models import CskhConversation, CskhRealtimeEvent
        from sqlalchemy import case as sa_case

        cskh_unread_messages = 0
        cskh_unread_tickets = 0
        latest_cskh_event_id = 0
        if can_cskh:
            if can_cskh_all or allowed_loc_ids:
                cskh_stmt = select(
                    func.coalesce(func.sum(CskhConversation.staff_unread_count), 0),
                    func.coalesce(
                        func.sum(sa_case((CskhConversation.staff_unread_count > 0, 1), else_=0)), 0
                    ),
                ).where(CskhConversation.source_namespace == ns)
                if not can_cskh_all:
                    cskh_stmt = cskh_stmt.where(CskhConversation.location_id.in_(allowed_loc_ids))
                c_agg = session.execute(cskh_stmt).first()
                if c_agg:
                    cskh_unread_messages = int(c_agg[0] or 0)
                    cskh_unread_tickets = int(c_agg[1] or 0)
            latest_cskh_event_id = int(
                session.scalar(
                    select(func.coalesce(func.max(CskhRealtimeEvent.id), 0)).where(
                        CskhRealtimeEvent.source_namespace == ns
                    )
                )
                or 0
            )
    return {
        "kpis": kpis,
        "vnpay": get_vnpay_configuration_status(settings),
        "payment_methods": get_payment_methods_status(settings).model_dump(mode="json"),
        "outbox": {"pending_count": outbox_pending, "dead_letter_count": outbox_dead},
        "published_products_count": published_products,
        "catalog_health": {
            "total_active_products": total_active_products,
            "published_products_count": published_products,
            "missing_image_published_count": missing_image_published,
            "categories_count": categories_count,
            "pending_bank_transfers_count": pending_bank_transfers,
            "pending_bank_transfer_reviews_count": pending_bank_transfer_reviews,
            "pending_orders_count": pending_orders,
            "cskh_unread_messages_count": cskh_unread_messages,
            "cskh_unread_tickets_count": cskh_unread_tickets,
            "latest_cskh_event_id": latest_cskh_event_id,
        },
        "storefront_app_origin": resolve_primary_storefront_origin(settings.storefront_app_origin) or None,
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


def _serialize_admin_media(m: CommerceProductMedia, variant_pub_map: dict[int, str] | None = None) -> dict[str, Any]:
    return {
        "media_id": m.public_id,
        "variant_id": variant_pub_map.get(int(m.variant_id)) if (m.variant_id and variant_pub_map) else None,
        "url": f"/api/v1/commerce/admin/media/{m.public_id}/main",
        "thumbnail_url": f"/api/v1/commerce/admin/media/{m.public_id}/thumb",
        "alt_text": m.alt_text,
        "is_primary": bool(m.is_primary),
        "sort_order": int(m.sort_order),
        "mime_type": m.mime_type,
        "size_bytes": int(m.size_bytes),
        "width": int(m.width),
        "height": int(m.height),
        "sha256_hex": m.sha256_hex,
        "source_type": m.source_type,
        "source_ref": m.source_ref,
        "license_note": m.license_note,
        "match_level": m.match_level,
        "verified_at": m.verified_at.isoformat() if m.verified_at else None,
    }


def _slugify_sku(raw: str) -> str:
    base = normalize_vi(raw).replace(" ", "-")
    return (base[:136].strip("-") or "san-pham")


def _load_admin_products_summary_and_categories(
    session: Session,
    *,
    ns: str,
) -> tuple[dict[str, int], list[str]]:
    cache_key = (ns, "admin_products_summary")
    cached = ADMIN_CATALOG_SUMMARY_CACHE.get(cache_key)
    if cached is not None:
        return cached

    has_media_exists = (
        select(CommerceProductMedia.id)
        .where(
            CommerceProductMedia.source_namespace == ns,
            CommerceProductMedia.product_id == Product.id,
        )
        .exists()
    )
    is_pub_expr = CommerceProductProfile.is_published_online.is_(True)
    is_feat_expr = CommerceProductProfile.is_featured.is_(True)
    missing_price_expr = or_(Product.selling_price.is_(None), Product.selling_price <= 0)

    agg_row = session.execute(
        select(
            func.count(Product.id),
            func.coalesce(func.sum(case((is_pub_expr, 1), else_=0)), 0),
            func.coalesce(func.sum(case((is_feat_expr, 1), else_=0)), 0),
            func.coalesce(
                func.sum(case((and_(is_pub_expr, ~has_media_exists), 1), else_=0)),
                0,
            ),
            func.coalesce(func.sum(case((missing_price_expr, 1), else_=0)), 0),
            func.coalesce(func.sum(case((Product.status != "ACTIVE", 1), else_=0)), 0),
        )
        .select_from(Product)
        .outerjoin(
            CommerceProductProfile,
            (CommerceProductProfile.product_id == Product.id)
            & (CommerceProductProfile.source_namespace == ns),
        )
        .where(Product.source_namespace == ns)
    ).one()

    summary_counts = {
        "total": int(agg_row[0] or 0),
        "published": int(agg_row[1] or 0),
        "featured": int(agg_row[2] or 0),
        "missing_image_published": int(agg_row[3] or 0),
        "missing_price": int(agg_row[4] or 0),
        "inactive": int(agg_row[5] or 0),
    }
    categories = [
        str(name)
        for name in session.scalars(
            select(ProductCategory.name)
            .join(Product, Product.category_id == ProductCategory.id)
            .where(Product.source_namespace == ns)
            .distinct()
            .order_by(ProductCategory.name.asc())
        ).all()
        if name
    ]
    result = (summary_counts, categories)
    ADMIN_CATALOG_SUMMARY_CACHE.set(cache_key, result)
    return result


# --- Products & Media ---
@commerce_admin_router.get("/products")
def admin_list_products_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    q: str | None = Query(default=None, max_length=120),
    category: str | None = Query(default=None, max_length=120),
    published_only: bool = Query(default=False),
    published_status: Literal["all", "published", "unpublished"] = Query(default="all"),
    media_status: Literal["all", "has_media", "missing_media"] = Query(default="all"),
    health_issue: Literal["all", "missing_price", "missing_image", "missing_description", "inactive"] = Query(default="all"),
    sort_by: Literal["name_asc", "sku_asc", "price_asc", "price_desc", "published_first", "updated_desc"] = Query(default="name_asc"),
    page: int = Query(default=1, ge=1, le=500),
    page_size: int = Query(default=25, ge=1, le=100),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        summary_counts, categories_list = _load_admin_products_summary_and_categories(
            session,
            ns=ns,
        )

        has_media_exists = (
            select(CommerceProductMedia.id)
            .where(
                CommerceProductMedia.source_namespace == ns,
                CommerceProductMedia.product_id == Product.id,
            )
            .exists()
        )
        q_norm = normalize_vi(q.strip()) if (q and q.strip()) else ""
        q_tokens = q_norm.split()[:6] if q_norm else []
        raw_q_lower = q.strip().lower() if (q and q.strip()) else ""
        cat_filter = category.strip() if (category and category.strip()) else None
        effective_pub = "published" if published_only else published_status

        where_clauses: list[Any] = [Product.source_namespace == ns]
        if cat_filter:
            where_clauses.append(ProductCategory.name == cat_filter)
        if effective_pub == "published":
            where_clauses.append(CommerceProductProfile.is_published_online.is_(True))
        elif effective_pub == "unpublished":
            where_clauses.append(
                or_(
                    CommerceProductProfile.id.is_(None),
                    CommerceProductProfile.is_published_online.is_(False),
                )
            )
        if media_status == "has_media":
            where_clauses.append(has_media_exists)
        elif media_status == "missing_media":
            where_clauses.append(~has_media_exists)

        if health_issue == "missing_price":
            where_clauses.append(or_(Product.selling_price.is_(None), Product.selling_price <= 0))
        elif health_issue == "missing_image":
            where_clauses.append(~has_media_exists)
        elif health_issue == "missing_description":
            where_clauses.append(
                or_(
                    CommerceProductProfile.id.is_(None),
                    and_(
                        or_(
                            CommerceProductProfile.short_description.is_(None),
                            CommerceProductProfile.short_description == "",
                        ),
                        or_(
                            CommerceProductProfile.description_text.is_(None),
                            CommerceProductProfile.description_text == "",
                        ),
                    ),
                )
            )
        elif health_issue == "inactive":
            where_clauses.append(Product.status != "ACTIVE")

        if q_tokens:
            for tok in q_tokens:
                pat = f"%{escape_like(tok)}%"
                where_clauses.append(
                    or_(
                        Product.search_text_normalized.like(pat, escape="\\"),
                        func.coalesce(CommerceProductProfile.search_keywords_normalized, "").like(
                            pat, escape="\\"
                        ),
                        func.lower(Product.product_code).like(pat, escape="\\"),
                        func.lower(Product.external_product_id).like(pat, escape="\\"),
                        and_(
                            Product.search_text_normalized.is_(None),
                            or_(
                                func.lower(Product.product_name).like(pat, escape="\\"),
                                func.lower(func.coalesce(ProductCategory.name, "")).like(
                                    pat, escape="\\"
                                ),
                            ),
                        ),
                    )
                )
        elif raw_q_lower:
            pat = f"%{escape_like(raw_q_lower)}%"
            where_clauses.append(
                or_(
                    func.lower(Product.product_name).like(pat, escape="\\"),
                    func.lower(Product.product_code).like(pat, escape="\\"),
                    func.lower(Product.external_product_id).like(pat, escape="\\"),
                )
            )

        total = int(
            session.scalar(
                select(func.count(Product.id))
                .select_from(Product)
                .outerjoin(ProductCategory, ProductCategory.id == Product.category_id)
                .outerjoin(
                    CommerceProductProfile,
                    (CommerceProductProfile.product_id == Product.id)
                    & (CommerceProductProfile.source_namespace == ns),
                )
                .where(*where_clauses)
            )
            or 0
        )

        if sort_by == "sku_asc":
            order_clauses: tuple[Any, ...] = (
                func.length(Product.product_code).asc(),
                Product.product_code.asc(),
                Product.id.asc(),
            )
        elif sort_by == "price_asc":
            order_clauses = (
                func.coalesce(Product.selling_price, 0).asc(),
                Product.product_name.asc(),
                Product.id.asc(),
            )
        elif sort_by == "price_desc":
            order_clauses = (
                func.coalesce(Product.selling_price, 0).desc(),
                Product.product_name.asc(),
                Product.id.asc(),
            )
        elif sort_by == "published_first":
            order_clauses = (
                case((CommerceProductProfile.is_published_online.is_(True), 1), else_=0).desc(),
                case((CommerceProductProfile.is_featured.is_(True), 1), else_=0).desc(),
                Product.product_name.asc(),
                Product.id.asc(),
            )
        elif sort_by == "updated_desc":
            order_clauses = (
                func.coalesce(CommerceProductProfile.updated_at, Product.updated_at).desc(),
                Product.id.desc(),
            )
        else:
            order_clauses = (func.lower(Product.product_name).asc(), Product.id.asc())

        start = (page - 1) * page_size
        slice_rows = list(
            session.execute(
                select(Product, ProductCategory, CommerceProductProfile)
                .outerjoin(ProductCategory, ProductCategory.id == Product.category_id)
                .outerjoin(
                    CommerceProductProfile,
                    (CommerceProductProfile.product_id == Product.id)
                    & (CommerceProductProfile.source_namespace == ns),
                )
                .where(*where_clauses)
                .order_by(*order_clauses)
                .offset(start)
                .limit(page_size)
            ).all()
        )
        prod_ids = [int(p.id) for p, _, _ in slice_rows]

        variant_pub_map: dict[int, str] = {}
        media_map: dict[int, list[dict[str, Any]]] = {}
        qty_by_prod: dict[int, int] = {}
        if prod_ids:
            for v in session.scalars(select(ProductVariant).where(ProductVariant.product_id.in_(prod_ids))):
                variant_pub_map[int(v.id)] = v.public_id
            for m in session.scalars(
                select(CommerceProductMedia)
                .where(CommerceProductMedia.product_id.in_(prod_ids))
                .order_by(CommerceProductMedia.is_primary.desc(), CommerceProductMedia.sort_order.asc(), CommerceProductMedia.id.asc())
            ):
                media_map.setdefault(int(m.product_id), []).append(_serialize_admin_media(m, variant_pub_map))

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
            if stores:
                cfgs = {
                    int(c.location_id): c
                    for c in session.scalars(select(CommerceStoreConfig).where(CommerceStoreConfig.source_namespace == ns))
                }
                online_store_ids = [int(s.id) for s in stores if cfgs.get(int(s.id)) is None or cfgs[int(s.id)].is_online_enabled]
                if online_store_ids:
                    qmap = compute_online_sellable_qty_map(
                        session,
                        source_namespace=ns,
                        location_ids=online_store_ids,
                        product_ids=prod_ids,
                        min_shelf_life_by_product={int(p.id): int(pr.min_shelf_life_days) if pr else 0 for p, _, pr in slice_rows},
                    )
                    for pid in prod_ids:
                        qty_by_prod[pid] = sum(qmap.get((lid, pid), 0) for lid in online_store_ids)

        from app.modules.commerce.pricing_engine import load_active_sale_campaigns, resolve_product_pricing

        active_sale_camps = [
            lc
            for lc in load_active_sale_campaigns(session, source_namespace=ns, location_db_id=None)
            if int(lc.campaign.min_order_subtotal_vnd or 0) <= 0
        ]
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
            p_media = media_map.get(int(p.id), [])
            price_val = int(p.selling_price) if p.selling_price is not None else 0
            cost_val = (
                int(p.cost_price)
                if (
                    p.cost_price is not None
                    and (current_user.is_admin or "website_admin:manage_chain" in current_user.permissions)
                )
                else None
            )
            pricing = resolve_product_pricing(
                product_id=int(p.id),
                category_name=cat.name if cat else None,
                original_price_vnd=price_val,
                active_campaigns=active_sale_camps,
            )
            missing_fields: list[str] = []
            if price_val <= 0:
                missing_fields.append("price")
            if not p_media:
                missing_fields.append("image")
            if not (prof and (prof.short_description or prof.description_text)):
                missing_fields.append("description")
            if p.status != "ACTIVE":
                missing_fields.append("inactive")
            items.append(
                {
                    "product_id": p.public_id,
                    "product_code": p.product_code,
                    "sku": p.external_product_id,
                    "product_name": p.product_name,
                    "category": cat.name if cat else None,
                    "brand_name": p.brand_name,
                    "barcode": p.barcode,
                    "pack_spec": p.pack_spec or p.unit,
                    "unit": p.unit,
                    "status": p.status,
                    "selling_price_vnd": price_val,
                    "cost_price_vnd": cost_val,
                    "effective_sale_price_vnd": pricing.sale_price_vnd if pricing.is_discounted else price_val,
                    "active_promo_discount_pct": pricing.promo_discount_pct if pricing.is_discounted else None,
                    "active_promo_code": pricing.applied_campaign_code if pricing.is_discounted else None,
                    "total_sellable_qty": qty_by_prod.get(int(p.id), 0),
                    "slug": prof.slug if prof else _slugify_sku(p.external_product_id),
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
                    "min_order_qty": int(prof.min_order_qty) if prof else 1,
                    "max_order_qty": int(prof.max_order_qty) if prof else 50,
                    "qty_step": int(prof.qty_step) if prof else 1,
                    "display_order": int(prof.display_order) if prof else 0,
                    "search_keywords": prof.search_keywords_normalized if prof else None,
                    "missing_fields": missing_fields,
                    "updated_at": prof.updated_at.isoformat() if (prof and prof.updated_at) else p.updated_at.isoformat(),
                    "media": p_media,
                }
            )
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "categories": categories_list,
        "summary_counts": summary_counts,
    }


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


@commerce_admin_router.post("/products/bulk-action")
def admin_products_bulk_action_endpoint(
    payload: AdminProductBulkActionRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_chain)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    now = _now()
    updated: list[str] = []
    skipped: list[dict[str, str]] = []
    seen: set[str] = set()
    with session_scope(settings) as session:
        for raw_ref in payload.product_refs:
            ref = raw_ref.strip()
            if not ref or ref in seen:
                continue
            seen.add(ref)
            prod = session.scalar(
                select(Product).where(
                    Product.source_namespace == ns,
                    (Product.public_id == ref) | (Product.external_product_id == ref),
                )
            )
            if prod is None:
                skipped.append({"ref": ref, "reason": "Không tìm thấy sản phẩm."})
                continue
            if payload.action == "PUBLISH":
                if prod.status != "ACTIVE":
                    skipped.append({"ref": prod.external_product_id, "reason": "Sản phẩm đang ngừng kinh doanh."})
                    continue
                if prod.selling_price is None or prod.selling_price <= 0:
                    skipped.append({"ref": prod.external_product_id, "reason": "Sản phẩm chưa có giá bán hợp lệ."})
                    continue
            prof = session.scalar(
                select(CommerceProductProfile).where(
                    CommerceProductProfile.source_namespace == ns,
                    CommerceProductProfile.product_id == prod.id,
                )
            )
            if prof is None:
                base_slug = _slugify_sku(prod.external_product_id)
                candidate = base_slug
                dup = session.scalar(
                    select(CommerceProductProfile.id).where(
                        CommerceProductProfile.source_namespace == ns,
                        CommerceProductProfile.slug == candidate,
                    )
                )
                if dup is not None:
                    candidate = f"{base_slug}-{secrets.token_hex(3)}"
                prof = CommerceProductProfile(
                    source_namespace=ns,
                    product_id=prod.id,
                    slug=candidate,
                    is_published_online=False,
                    is_featured=False,
                    allow_preorder=False,
                    specifications_json="{}",
                    created_at=now,
                    updated_at=now,
                )
                session.add(prof)
                session.flush()
            if payload.action == "PUBLISH":
                prof.is_published_online = True
                if prof.published_at is None:
                    prof.published_at = now
            elif payload.action == "UNPUBLISH":
                prof.is_published_online = False
            elif payload.action == "FEATURE":
                prof.is_featured = True
            elif payload.action == "UNFEATURE":
                prof.is_featured = False
            prof.updated_by_user_id = current_user.id
            prof.updated_at = now
            updated.append(prod.external_product_id)

        if updated:
            record_central_audit_event(
                session,
                source_namespace=ns,
                event_domain="OPERATIONS",
                event_action=f"COMMERCE_PRODUCT_BULK_{payload.action}",
                summary_vi=f"Thao tác hàng loạt {payload.action} cho {len(updated)} sản phẩm (bỏ qua {len(skipped)}).",
                severity="INFO",
                actor_user_id=current_user.id,
                actor_username=current_user.username,
                actor_role=current_user.role,
                target_type="PRODUCT_BATCH",
                target_id=f"batch_{len(updated)}",
                outcome="SUCCEEDED",
            )
        session.commit()
    invalidate_catalog_cache(ns)
    return {"action": payload.action, "updated_count": len(updated), "updated_skus": updated, "skipped": skipped}


def _collect_existing_commerce_relpaths(storage_root: Path) -> set[str]:
    """Scan commerce_storage_dir once into a normalized POSIX relative-path set (~1ms vs 9,600+ stat syscalls)."""
    found: set[str] = set()
    try:
        resolved_root = storage_root.resolve()
    except Exception:
        return found
    if not resolved_root.is_dir():
        return found
    for dirpath, _dirnames, filenames in os.walk(resolved_root):
        rel_dir = os.path.relpath(dirpath, resolved_root)
        prefix = "" if rel_dir == "." else rel_dir.replace("\\", "/").strip("/") + "/"
        for fname in filenames:
            found.add(f"{prefix}{fname}")
    return found


@commerce_admin_router.get("/media-audit")
def admin_media_audit_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    existing_relpaths = _collect_existing_commerce_relpaths(Path(settings.commerce_storage_dir))

    def _rel_exists(rel: str | None) -> bool:
        if not rel or ".." in rel:
            return False
        norm = rel.replace("\\", "/").lstrip("/")
        if norm in existing_relpaths:
            return True
        try:
            return resolve_safe_commerce_path(settings, rel).is_file()
        except Exception:
            return False

    with session_scope(settings) as session:
        prod_rows = session.execute(
            select(
                Product.id,
                Product.public_id,
                Product.external_product_id,
                Product.product_name,
                Product.status,
                Product.selling_price,
                ProductCategory.name,
                CommerceProductProfile.is_published_online,
                CommerceProductProfile.short_description,
                CommerceProductProfile.description_text,
            )
            .outerjoin(ProductCategory, ProductCategory.id == Product.category_id)
            .outerjoin(
                CommerceProductProfile,
                (CommerceProductProfile.product_id == Product.id)
                & (CommerceProductProfile.source_namespace == ns),
            )
            .where(Product.source_namespace == ns)
            .order_by(Product.product_name.asc())
        ).all()

        prod_by_id: dict[int, tuple[str, str, str]] = {
            int(r[0]): (str(r[1]), str(r[2]), str(r[3])) for r in prod_rows
        }
        media_rows = session.execute(
            select(
                CommerceProductMedia.product_id,
                CommerceProductMedia.public_id,
                CommerceProductMedia.sha256_hex,
                CommerceProductMedia.storage_relpath,
                CommerceProductMedia.thumbnail_relpath,
            ).where(CommerceProductMedia.source_namespace == ns)
        ).all()

        prods_with_media: set[int] = set()
        sha_to_media: dict[str, list[tuple[int, str]]] = {}
        missing_disk_files: list[dict[str, Any]] = []
        for pid_raw, med_pub, sha_hex, main_rel, thumb_rel in media_rows:
            pid_int = int(pid_raw)
            med_pub_str = str(med_pub)
            prods_with_media.add(pid_int)
            sha_to_media.setdefault(str(sha_hex), []).append((pid_int, med_pub_str))
            main_ok = _rel_exists(main_rel)
            thumb_ok = _rel_exists(thumb_rel)
            if not main_ok or not thumb_ok:
                p_info = prod_by_id.get(pid_int)
                missing_disk_files.append(
                    {
                        "media_id": med_pub_str,
                        "product_id": p_info[0] if p_info else None,
                        "sku": p_info[1] if p_info else None,
                        "product_name": p_info[2] if p_info else None,
                        "main_exists": main_ok,
                        "thumb_exists": thumb_ok,
                    }
                )

        missing_image_published: list[dict[str, Any]] = []
        missing_image_active: list[dict[str, Any]] = []
        missing_price: list[dict[str, Any]] = []
        missing_description: list[dict[str, Any]] = []
        for (
            pid_raw,
            pub_id,
            sku,
            pname,
            pstatus,
            sprice,
            cat_name,
            is_pub_raw,
            short_desc,
            desc_text,
        ) in prod_rows:
            pid_int = int(pid_raw)
            is_pub = bool(is_pub_raw)
            has_img = pid_int in prods_with_media
            base = {
                "product_id": str(pub_id),
                "sku": str(sku),
                "product_name": str(pname),
                "category": str(cat_name) if cat_name else None,
                "is_published_online": is_pub,
                "status": str(pstatus),
            }
            if is_pub and not has_img:
                missing_image_published.append(base)
            if pstatus == "ACTIVE" and not has_img:
                missing_image_active.append(base)
            if pstatus == "ACTIVE" and (sprice is None or sprice <= 0):
                missing_price.append(base)
            if is_pub and not (short_desc or desc_text):
                missing_description.append(base)

        duplicate_sha256_groups: list[dict[str, Any]] = []
        for sha, group in sha_to_media.items():
            distinct_pids = {pid_int for pid_int, _ in group}
            if len(distinct_pids) > 1:
                duplicate_sha256_groups.append(
                    {
                        "sha256_hex": sha,
                        "product_count": len(distinct_pids),
                        "items": [
                            {
                                "media_id": med_pub_str,
                                "product_id": prod_by_id[pid_int][0] if pid_int in prod_by_id else None,
                                "sku": prod_by_id[pid_int][1] if pid_int in prod_by_id else None,
                                "product_name": prod_by_id[pid_int][2] if pid_int in prod_by_id else None,
                                "thumbnail_url": f"/api/v1/commerce/admin/media/{med_pub_str}/thumb",
                            }
                            for pid_int, med_pub_str in group
                        ],
                    }
                )
    return {
        "summary": {
            "total_media_files": len(media_rows),
            "missing_image_published_count": len(missing_image_published),
            "missing_image_active_count": len(missing_image_active),
            "missing_disk_files_count": len(missing_disk_files),
            "duplicate_sha256_groups_count": len(duplicate_sha256_groups),
            "missing_price_count": len(missing_price),
            "missing_description_count": len(missing_description),
        },
        "missing_image_published": missing_image_published[:100],
        "missing_image_active": missing_image_active[:100],
        "missing_disk_files": missing_disk_files[:100],
        "duplicate_sha256_groups": duplicate_sha256_groups[:50],
        "missing_price": missing_price[:100],
        "missing_description": missing_description[:100],
    }


@commerce_admin_router.get("/media/{media_id}/{variant}")
def admin_get_media_endpoint(
    request: Request,
    media_id: Annotated[str, FastApiPath(pattern=r"^cmed_[0-9a-f]{16,24}$")],
    variant: Literal["main", "thumb"],
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    ns = resolve_sales_source_profile(settings).source_namespace
    cached = get_cached_media_entry(settings, source_namespace=ns, media_id=media_id)
    if cached is None:
        with session_scope(settings) as session:
            media = session.scalar(
                select(CommerceProductMedia).where(
                    CommerceProductMedia.source_namespace == ns,
                    CommerceProductMedia.public_id == media_id,
                )
            )
            if media is None:
                raise AppServiceError(404, "MEDIA_NOT_FOUND", "Không tìm thấy hình ảnh sản phẩm.")
            cached = CachedMediaEntry(
                storage_relpath=media.storage_relpath,
                thumbnail_relpath=media.thumbnail_relpath,
                mime_type=media.mime_type or "image/webp",
                sha256_hex=media.sha256_hex or media.public_id,
                is_public_online=False,
            )
        set_cached_media_entry(settings, source_namespace=ns, media_id=media_id, entry=cached)

    etag = build_media_etag(cached.sha256_hex, variant)
    cache_headers = {
        "Cache-Control": "private, max-age=3600, stale-while-revalidate=86400",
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


@commerce_admin_router.post("/products/{product_ref}/media", status_code=status.HTTP_201_CREATED)
async def admin_upload_product_media_endpoint(
    product_ref: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_chain)],
    settings: Annotated[Settings, Depends(get_settings)],
    file: UploadFile = File(...),
    alt_text: str = Query(default="", max_length=180),
    is_primary: bool = Query(default=False),
    variant_id: str | None = Query(default=None, max_length=40),
    source_type: Literal["PROJECT_ASSET", "MANUFACTURER_OFFICIAL", "LICENSED_STOCK", "AI_GENERATED_STUDIO", "UPLOAD_STAFF"] = Query(default="UPLOAD_STAFF"),
    source_ref: str | None = Query(default=None, max_length=500),
    license_note: str | None = Query(default=None, max_length=255),
    match_level: Literal["EXACT_BRANDED_SKU", "GENERIC_UNBRANDED_SKU_EXACT_PACK", "CATEGORY_ILLUSTRATION", "STAFF_UPLOADED", "UNVERIFIED"] = Query(default="STAFF_UPLOADED"),
) -> dict[str, Any]:
    raw = await file.read(MAX_PRODUCT_IMAGE_BYTES + 1)
    if len(raw) > MAX_PRODUCT_IMAGE_BYTES:
        raise AppServiceError(413, "IMAGE_TOO_LARGE", "Ảnh sản phẩm vượt giới hạn 8 MB.")
    main_rel, thumb_rel, mime_type, size_bytes, sha256_hex, width, height = store_validated_commerce_image(
        settings=settings, raw_bytes=raw, subdir="products"
    )
    ns = resolve_sales_source_profile(settings).source_namespace
    now = _now()
    with session_scope(settings) as session:
        prod = session.scalar(
            select(Product).where(
                Product.source_namespace == ns,
                (Product.public_id == product_ref) | (Product.external_product_id == product_ref),
            )
        )
        if prod is None:
            raise AppServiceError(404, "PRODUCT_NOT_FOUND", "Không tìm thấy sản phẩm.")
        resolved_variant_db_id: int | None = None
        variant_pub_map: dict[int, str] = {}
        if variant_id and variant_id.strip():
            var = session.scalar(
                select(ProductVariant).where(
                    ProductVariant.product_id == prod.id,
                    ProductVariant.public_id == variant_id.strip(),
                )
            )
            if var is None:
                raise AppServiceError(404, "VARIANT_NOT_FOUND", "Không tìm thấy biến thể sản phẩm.")
            resolved_variant_db_id = int(var.id)
            variant_pub_map[int(var.id)] = var.public_id
        if is_primary:
            for prev in session.scalars(
                select(CommerceProductMedia).where(
                    CommerceProductMedia.product_id == prod.id,
                    CommerceProductMedia.is_primary.is_(True),
                )
            ):
                prev.is_primary = False
        existing_max = int(
            session.scalar(
                select(func.coalesce(func.max(CommerceProductMedia.sort_order), -1)).where(
                    CommerceProductMedia.product_id == prod.id
                )
            )
            or -1
        )
        has_any = existing_max >= 0
        make_primary = bool(is_primary or not has_any)
        media = CommerceProductMedia(
            public_id=f"cmed_{secrets.token_hex(10)}",
            source_namespace=ns,
            product_id=prod.id,
            variant_id=resolved_variant_db_id,
            storage_relpath=main_rel,
            thumbnail_relpath=thumb_rel,
            mime_type=mime_type,
            size_bytes=size_bytes,
            sha256_hex=sha256_hex,
            width=width,
            height=height,
            alt_text=alt_text.strip() or prod.product_name[:160],
            is_primary=make_primary,
            sort_order=0 if make_primary else existing_max + 1,
            source_type=source_type,
            source_ref=(source_ref or "").strip() or None,
            license_note=(license_note or "").strip() or None,
            match_level=match_level,
            verified_at=now if match_level != "UNVERIFIED" else None,
            verified_by_user_id=current_user.id if match_level != "UNVERIFIED" else None,
            uploaded_by_user_id=current_user.id,
            created_at=now,
        )
        session.add(media)
        record_central_audit_event(
            session,
            source_namespace=ns,
            event_domain="OPERATIONS",
            event_action="COMMERCE_PRODUCT_MEDIA_UPLOAD",
            summary_vi=f"Tải ảnh {media.public_id} cho {prod.external_product_id} (primary={make_primary}, source={source_type}).",
            severity="INFO",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            target_type="PRODUCT_MEDIA",
            target_id=media.public_id,
            outcome="SUCCEEDED",
        )
        session.commit()
        payload_out = _serialize_admin_media(media, variant_pub_map)
    invalidate_catalog_cache(ns)
    return payload_out


@commerce_admin_router.put("/products/{product_ref}/media/reorder")
def admin_reorder_product_media_endpoint(
    product_ref: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: AdminProductMediaReorderRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_chain)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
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
        rows = list(
            session.scalars(
                select(CommerceProductMedia)
                .where(CommerceProductMedia.product_id == prod.id)
                .order_by(CommerceProductMedia.sort_order.asc(), CommerceProductMedia.id.asc())
            ).all()
        )
        by_id = {m.public_id: m for m in rows}
        ordered: list[CommerceProductMedia] = []
        seen: set[str] = set()
        for mid in payload.media_ids:
            if mid in by_id and mid not in seen:
                ordered.append(by_id[mid])
                seen.add(mid)
        for m in rows:
            if m.public_id not in seen:
                ordered.append(m)
        for idx, m in enumerate(ordered):
            m.sort_order = idx
        session.commit()
        out = [_serialize_admin_media(m) for m in ordered]
    invalidate_catalog_cache(ns)
    return {"items": out}


@commerce_admin_router.patch("/products/{product_ref}/media/{media_id}")
def admin_patch_product_media_endpoint(
    product_ref: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    media_id: Annotated[str, FastApiPath(pattern=r"^cmed_[0-9a-f]{16,24}$")],
    payload: AdminProductMediaPatchRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_chain)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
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
        if payload.is_primary is True:
            for prev in session.scalars(
                select(CommerceProductMedia).where(
                    CommerceProductMedia.product_id == prod.id,
                    CommerceProductMedia.id != media.id,
                    CommerceProductMedia.is_primary.is_(True),
                )
            ):
                prev.is_primary = False
            media.is_primary = True
        elif payload.is_primary is False:
            media.is_primary = False
        if payload.sort_order is not None:
            media.sort_order = payload.sort_order
        if payload.alt_text is not None:
            media.alt_text = payload.alt_text.strip()[:180]
        if payload.variant_id is not None:
            if payload.variant_id.strip() == "":
                media.variant_id = None
            else:
                var = session.scalar(
                    select(ProductVariant).where(
                        ProductVariant.product_id == prod.id,
                        ProductVariant.public_id == payload.variant_id.strip(),
                    )
                )
                if var is None:
                    raise AppServiceError(404, "VARIANT_NOT_FOUND", "Không tìm thấy biến thể sản phẩm.")
                media.variant_id = int(var.id)
        session.commit()
        vmap = {
            int(v.id): v.public_id
            for v in session.scalars(select(ProductVariant).where(ProductVariant.product_id == prod.id))
        }
        out = _serialize_admin_media(media, vmap)
    invalidate_catalog_cache(ns)
    return out


@commerce_admin_router.delete("/products/{product_ref}/media/{media_id}")
def admin_delete_product_media_endpoint(
    product_ref: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    media_id: Annotated[str, FastApiPath(pattern=r"^cmed_[0-9a-f]{16,24}$")],
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_chain)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    promoted_id: str | None = None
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
        was_primary = bool(media.is_primary)
        session.delete(media)
        session.flush()
        if was_primary:
            next_img = session.scalar(
                select(CommerceProductMedia)
                .where(CommerceProductMedia.product_id == prod.id)
                .order_by(CommerceProductMedia.sort_order.asc(), CommerceProductMedia.id.asc())
                .limit(1)
            )
            if next_img is not None:
                next_img.is_primary = True
                promoted_id = next_img.public_id
        record_central_audit_event(
            session,
            source_namespace=ns,
            event_domain="OPERATIONS",
            event_action="COMMERCE_PRODUCT_MEDIA_DELETE",
            summary_vi=f"Xóa ảnh {media_id} của {prod.external_product_id}" + (f" (tự chọn ảnh chính {promoted_id})." if promoted_id else "."),
            severity="INFO",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            target_type="PRODUCT_MEDIA",
            target_id=media_id,
            outcome="SUCCEEDED",
        )
        session.commit()
    invalidate_catalog_cache(ns)
    return {"deleted": True, "promoted_primary_media_id": promoted_id}


# --- Stores, Geo Verification, Shipping Policy & Branch Listings ---
@commerce_admin_router.get("/stores")
def admin_list_stores_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    include_archived: bool = Query(default=False),
    include_warehouses: bool = Query(default=False),
) -> list[dict[str, Any]]:
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
        stmt = (
            select(OrgLocation)
            .where(
                OrgLocation.source_namespace == ns,
                OrgLocation.is_system_unknown.is_(False),
            )
            .order_by(OrgLocation.status.asc(), OrgLocation.location_code.asc())
        )
        if not include_archived:
            stmt = stmt.where(OrgLocation.status == "ACTIVE")
        if not include_warehouses:
            stmt = stmt.where(OrgLocation.location_type == "STORE")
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
                    "location_type": loc.location_type,
                    "city_name": loc.city_name or loc.region_name,
                    "district_name": loc.district_name,
                    "ward_name": loc.ward_name,
                    "address_line": loc.address,
                    "normalized_address": loc.normalized_address,
                    "latitude": float(loc.latitude) if loc.latitude is not None else None,
                    "longitude": float(loc.longitude) if loc.longitude is not None else None,
                    "vietmap_ref_id": loc.vietmap_ref_id,
                    "geo_verification_status": loc.geo_verification_status,
                    "geo_verification_source": loc.geo_verification_source,
                    "geo_verified_at": loc.geo_verified_at.isoformat() if loc.geo_verified_at else None,
                    "geo_match_note": loc.geo_match_note,
                    "is_project_configured_proposal": bool(loc.is_project_configured_proposal),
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
                    "service_radius_km": float(c.service_radius_km) if (c and c.service_radius_km is not None) else 25.0,
                    "base_shipping_fee_vnd": 0,
                    "free_shipping_threshold_vnd": None,
                    "delivery_districts": districts,
                    "local_notice_text": c.local_notice_text if c else None,
                }
            )
    return items


@commerce_admin_router.get("/maps/status")
def admin_maps_status_endpoint(
    response: Response,
    _current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "private, no-store"
    return {
        "admin": get_admin_map_status(settings),
        "public_map": get_public_map_config(settings),
    }


@commerce_admin_router.put("/stores/{location_id}/location-geo")
def admin_update_store_geo_endpoint(
    location_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: AdminStoreGeoUpdateRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_chain)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    now = _now()
    with session_scope(settings) as session:
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == location_id,
                OrgLocation.is_system_unknown.is_(False),
            )
        )
        if loc is None:
            raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy cơ sở.")
        if payload.address is not None:
            loc.address = payload.address.strip() or None
        if payload.normalized_address is not None:
            loc.normalized_address = payload.normalized_address.strip() or None
        if payload.ward_name is not None:
            loc.ward_name = payload.ward_name.strip() or None
        if payload.district_name is not None:
            loc.district_name = payload.district_name.strip() or None
        if payload.city_name is not None:
            loc.city_name = payload.city_name.strip() or None
        if payload.latitude is not None and payload.longitude is not None:
            v_lat, v_lng = validate_wgs84_coords(payload.latitude, payload.longitude, require_vietnam_bounds=True)
            loc.latitude = Decimal(f"{v_lat:.7f}")
            loc.longitude = Decimal(f"{v_lng:.7f}")
        if payload.vietmap_ref_id is not None:
            loc.vietmap_ref_id = payload.vietmap_ref_id.strip() or None
        if payload.geo_verification_status is not None:
            loc.geo_verification_status = payload.geo_verification_status
            if payload.geo_verification_status in ("VERIFIED", "VERIFIED_VIETMAP"):
                loc.geo_verification_status = "VERIFIED"
                loc.geo_verification_source = "ADMIN_MAP_CONFIRMED"
                loc.geo_verified_at = now
        if payload.geo_match_note is not None:
            loc.geo_match_note = payload.geo_match_note.strip() or None
        loc.updated_at = now

        session.execute(
            sa_update(CommerceShippingQuote)
            .where(
                CommerceShippingQuote.location_id == loc.id,
                CommerceShippingQuote.status == "ACTIVE",
            )
            .values(status="INVALIDATED")
        )
        record_central_audit_event(
            session,
            source_namespace=ns,
            event_domain="OPERATIONS",
            event_action="ORG_LOCATION_GEO_UPDATE",
            summary_vi=f"Cập nhật tọa độ/địa chỉ cơ sở {loc.location_code} ({loc.geo_verification_status}).",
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
    return {
        "location_id": loc.public_id,
        "location_code": loc.location_code,
        "address": loc.address,
        "normalized_address": loc.normalized_address,
        "latitude": float(loc.latitude) if loc.latitude is not None else None,
        "longitude": float(loc.longitude) if loc.longitude is not None else None,
        "vietmap_ref_id": loc.vietmap_ref_id,
        "geo_verification_status": loc.geo_verification_status,
    }


@commerce_admin_router.post("/stores/{location_id}/verify-geo")
def admin_verify_store_geo_endpoint(
    location_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: AdminStoreVerifyGeoRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_chain)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    now = _now()
    with session_scope(settings) as session:
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == location_id,
                OrgLocation.is_system_unknown.is_(False),
            )
        )
        if loc is None:
            raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy cơ sở.")

        chosen_ref = (payload.ref_id or "").strip() or None
        candidates: list[dict[str, Any]] = []
        if chosen_ref is None:
            query_text = (payload.query_text or loc.address or loc.location_name).strip()
            candidates = autocomplete_address(settings, text=query_text, limit=5)
            if not candidates:
                loc.geo_verification_status = "MANUAL_REVIEW_REQUIRED"
                loc.geo_match_note = f"OpenStreetMap không trả kết quả khớp cho '{query_text[:120]}'."
                loc.updated_at = now
                session.commit()
                return {
                    "verified": False,
                    "location_id": loc.public_id,
                    "geo_verification_status": loc.geo_verification_status,
                    "candidates": [],
                    "message_vi": "Không tìm thấy kết quả địa chỉ khớp trên OpenStreetMap. Bạn có thể chọn trực tiếp trên bản đồ.",
                }
            chosen_ref = candidates[0]["ref_id"]

        place = get_place_details(settings, refid=chosen_ref)
        loc.normalized_address = place["display"]
        if place.get("ward"):
            loc.ward_name = place["ward"]
        if place.get("district"):
            loc.district_name = place["district"]
        if place.get("city"):
            loc.city_name = place["city"]
        loc.latitude = Decimal(f"{place['lat']:.7f}")
        loc.longitude = Decimal(f"{place['lng']:.7f}")
        loc.vietmap_ref_id = place["ref_id"] or chosen_ref
        loc.geo_verification_status = "VERIFIED"
        loc.geo_verification_source = "OPENSTREETMAP_OSM"
        loc.geo_verified_at = now
        loc.geo_match_note = f"Đối chiếu OpenStreetMap thành công ({len(candidates) or 1} ứng viên)."
        loc.updated_at = now

        session.execute(
            sa_update(CommerceShippingQuote)
            .where(
                CommerceShippingQuote.location_id == loc.id,
                CommerceShippingQuote.status == "ACTIVE",
            )
            .values(status="INVALIDATED")
        )
        record_central_audit_event(
            session,
            source_namespace=ns,
            event_domain="OPERATIONS",
            event_action="ORG_LOCATION_GEO_VERIFIED",
            summary_vi=f"Xác minh tọa độ OpenStreetMap cho {loc.location_code}: {place['display'][:160]}.",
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
    return {
        "verified": True,
        "location_id": loc.public_id,
        "location_code": loc.location_code,
        "normalized_address": place["display"],
        "latitude": place["lat"],
        "longitude": place["lng"],
        "vietmap_ref_id": loc.vietmap_ref_id,
        "geo_verification_status": loc.geo_verification_status,
        "candidates": candidates,
    }


@commerce_admin_router.get("/shipping-policy")
def admin_get_shipping_policy_endpoint(
    response: Response,
    _current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        active = get_or_create_active_shipping_policy(session, source_namespace=ns)
        history = list(
            session.scalars(
                select(CommerceShippingPolicy)
                .where(CommerceShippingPolicy.source_namespace == ns)
                .order_by(CommerceShippingPolicy.version_number.desc())
                .limit(20)
            ).all()
        )
        session.commit()
        return {
            "active": serialize_shipping_policy(active),
            "versions": [serialize_shipping_policy(v) for v in history],
        }


@commerce_admin_router.put("/shipping-policy")
def admin_update_shipping_policy_endpoint(
    payload: AdminShippingPolicyUpdateRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_chain)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        new_pol = create_shipping_policy_version(
            session,
            source_namespace=ns,
            current_user=current_user,
            policy_name=payload.policy_name,
            free_radius_m=payload.free_radius_m,
            step_distance_m=payload.step_distance_m,
            fee_per_step_vnd=payload.fee_per_step_vnd,
            max_delivery_distance_m=payload.max_delivery_distance_m,
            quote_ttl_seconds=payload.quote_ttl_seconds,
            notes_vi=payload.notes_vi,
        )
        invalidate_catalog_cache(ns)
        return serialize_shipping_policy(new_pol)


@commerce_admin_router.post("/shipping-policy/simulate")
def admin_simulate_shipping_endpoint(
    payload: AdminShippingPolicySimulateRequest,
    _current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    resolved_place: dict[str, Any] | None = None
    dest_lat = payload.latitude
    dest_lng = payload.longitude
    if payload.ref_id:
        resolved_place = get_place_details(settings, refid=payload.ref_id)
        dest_lat = float(resolved_place["lat"])
        dest_lng = float(resolved_place["lng"])
    elif payload.address_text and (dest_lat is None or dest_lng is None):
        cands = autocomplete_address(settings, text=payload.address_text, limit=3)
        if not cands:
            raise AppServiceError(404, "MAP_ADDRESS_NOT_FOUND", "Không tìm thấy địa chỉ khớp trên OpenStreetMap.")
        resolved_place = get_place_details(settings, refid=cands[0]["ref_id"])
        dest_lat = float(resolved_place["lat"])
        dest_lng = float(resolved_place["lng"])
    if dest_lat is None or dest_lng is None:
        raise AppServiceError(422, "COORDINATES_OR_ADDRESS_REQUIRED", "Vui lòng nhập địa chỉ hoặc tọa độ kiểm thử.")

    with session_scope(settings) as session:
        ranked = rank_nearest_stores(
            session,
            source_namespace=ns,
            dest_lat=dest_lat,
            dest_lng=dest_lng,
            cart_items=None,
        )
    return {
        "resolved_place": resolved_place,
        **ranked,
    }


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
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=2000, ge=1, le=5000),
) -> list[dict[str, Any]]:
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
        assert_location_id_permitted(scope, location_id)
        loc = session.scalar(select(OrgLocation).where(OrgLocation.source_namespace == ns, OrgLocation.public_id == location_id))
        if loc is None:
            raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy chi nhánh.")
        stmt = (
            select(Product, CommerceProductProfile)
            .join(
                CommerceProductProfile,
                (CommerceProductProfile.product_id == Product.id) & (CommerceProductProfile.source_namespace == ns),
            )
            .where(Product.source_namespace == ns, CommerceProductProfile.is_published_online.is_(True))
        )
        if q and q.strip():
            pat = f"%{escape_like(normalize_vi(q.strip()))}%"
            stmt = stmt.where(
                or_(
                    Product.search_text_normalized.like(pat, escape="\\"),
                    func.lower(Product.external_product_id).like(pat, escape="\\"),
                )
            )
        prods = list(session.execute(stmt.order_by(Product.product_name.asc()).limit(limit)).all())
        bl_map = {
            int(b.product_id): b
            for b in session.scalars(
                select(CommerceBranchListing).where(
                    CommerceBranchListing.source_namespace == ns,
                    CommerceBranchListing.location_id == loc.id,
                )
            )
        }
        qty_map = compute_online_sellable_qty_map(
            session,
            source_namespace=ns,
            location_ids=[int(loc.id)],
            product_ids=[int(p.id) for p, _ in prods],
            min_shelf_life_by_product={int(p.id): int(pr.min_shelf_life_days) for p, pr in prods},
        )
        items = []
        for p, prof in prods:
            bl = bl_map.get(int(p.id))
            sellable = qty_map.get((int(loc.id), int(p.id)), 0)
            items.append(
                {
                    "location_id": loc.public_id,
                    "product_id": p.public_id,
                    "product_code": p.product_code,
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


@commerce_admin_router.post("/cms/banners/upload", status_code=status.HTTP_201_CREATED)
async def admin_upload_cms_banner_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_chain)],
    settings: Annotated[Settings, Depends(get_settings)],
    file: UploadFile = File(...),
) -> dict[str, Any]:
    raw = await file.read(MAX_PRODUCT_IMAGE_BYTES + 1)
    if len(raw) > MAX_PRODUCT_IMAGE_BYTES:
        raise AppServiceError(413, "IMAGE_TOO_LARGE", "Ảnh bìa vượt giới hạn 8 MB.")
    main_rel, _thumb_rel, mime_type, size_bytes, sha256_hex, width, height = store_validated_commerce_image(
        settings=settings, raw_bytes=raw, subdir="banners"
    )
    asset_name = Path(main_rel).name
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        record_central_audit_event(
            session,
            source_namespace=ns,
            event_domain="OPERATIONS",
            event_action="COMMERCE_CMS_BANNER_UPLOAD",
            summary_vi=f"Tải ảnh bìa trang chủ {asset_name} ({width}x{height}).",
            severity="INFO",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            target_type="CMS_MEDIA",
            target_id=asset_name,
            outcome="SUCCEEDED",
        )
        session.commit()
    return {
        "asset_name": asset_name,
        "url": f"/api/v1/storefront/cms-media/{asset_name}",
        "storefront_url": f"/api/storefront/cms-media/{asset_name}",
        "mime_type": mime_type,
        "size_bytes": size_bytes,
        "sha256_hex": sha256_hex,
        "width": width,
        "height": height,
    }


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
_NEEDS_PACKING_STATUSES = (
    "AWAITING_CONFIRMATION",
    "PENDING",
    "PREPARING",
    "WAITING_STOCK_TRANSFER",
    "WAITING_PREORDER_SUPPLY",
)
_READY_HANDOVER_STATUSES = ("PACKED_READY_TO_SHIP", "READY_FOR_PICKUP", "PICKUP_OVERDUE")
_IN_DELIVERY_STATUSES = ("HANDED_TO_CARRIER", "DELIVERY_FAILED")
_EXCEPTION_ORDER_STATUSES = ("EXCEPTION_REVIEW", "CANCELLED", "EXPIRED", "DRAFT_PREORDER")
_EXCEPTION_PAYMENT_STATUSES = ("RECONCILIATION_REQUIRED", "OVERPAID_REVIEW", "LATE_PAYMENT_EXCEPTION")


def _classify_order_stage(order: CommerceOrder) -> str:
    if order.order_status == "COMPLETED":
        return "COMPLETED"
    if order.order_status in _EXCEPTION_ORDER_STATUSES or order.payment_status in _EXCEPTION_PAYMENT_STATUSES:
        return "EXCEPTIONS"
    if order.order_status == "AWAITING_PAYMENT":
        return "AWAITING_PAYMENT"
    if order.order_status == "CONFIRMED":
        if order.fulfillment_status in _IN_DELIVERY_STATUSES:
            return "IN_DELIVERY"
        if order.fulfillment_status in _READY_HANDOVER_STATUSES:
            return "READY_FOR_HANDOVER"
        return "NEEDS_PACKING"
    return "EXCEPTIONS"


def _apply_fulfillment_stage_filter(stmt: Any, stage: str | None) -> Any:
    cleaned = (stage or "").strip().upper()
    if not cleaned or cleaned == "ALL":
        return stmt
    if cleaned == "NEEDS_PACKING":
        return stmt.where(
            CommerceOrder.order_status == "CONFIRMED",
            CommerceOrder.payment_status.not_in(_EXCEPTION_PAYMENT_STATUSES),
            CommerceOrder.fulfillment_status.in_(_NEEDS_PACKING_STATUSES),
        )
    if cleaned == "READY_FOR_HANDOVER":
        return stmt.where(
            CommerceOrder.order_status == "CONFIRMED",
            CommerceOrder.payment_status.not_in(_EXCEPTION_PAYMENT_STATUSES),
            CommerceOrder.fulfillment_status.in_(_READY_HANDOVER_STATUSES),
        )
    if cleaned == "IN_DELIVERY":
        return stmt.where(
            CommerceOrder.order_status == "CONFIRMED",
            CommerceOrder.payment_status.not_in(_EXCEPTION_PAYMENT_STATUSES),
            CommerceOrder.fulfillment_status.in_(_IN_DELIVERY_STATUSES),
        )
    if cleaned == "COMPLETED":
        return stmt.where(CommerceOrder.order_status == "COMPLETED")
    if cleaned == "AWAITING_PAYMENT":
        return stmt.where(
            CommerceOrder.order_status == "AWAITING_PAYMENT",
            CommerceOrder.payment_status.not_in(_EXCEPTION_PAYMENT_STATUSES),
        )
    if cleaned == "EXCEPTIONS":
        return stmt.where(
            or_(
                CommerceOrder.order_status.in_(_EXCEPTION_ORDER_STATUSES),
                CommerceOrder.payment_status.in_(_EXCEPTION_PAYMENT_STATUSES),
            )
        )
    return stmt


@commerce_admin_router.get("/orders/fulfillment-summary")
def admin_orders_fulfillment_summary_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_orders_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=40),
) -> dict[str, Any]:
    """Branch-scoped fulfillment queue & revenue breakdown for Branch Managers, Staff & Chain Admins."""
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
        is_chain_scope = bool(not scope.enforced or scope.has_all_access)
        can_fulfill = bool(current_user.is_admin or "commerce_orders:fulfill" in current_user.permissions)

        store_stmt = (
            select(OrgLocation)
            .where(
                OrgLocation.source_namespace == ns,
                OrgLocation.status == "ACTIVE",
                OrgLocation.location_type == "STORE",
                OrgLocation.is_system_unknown.is_(False),
            )
            .order_by(OrgLocation.location_code.asc())
        )
        if not is_chain_scope:
            if not scope.allowed_location_ids:
                return {
                    "is_chain_scope": False,
                    "can_fulfill": can_fulfill,
                    "selected_location_id": None,
                    "stage_counts": {
                        "needs_packing": 0,
                        "ready_for_handover": 0,
                        "in_delivery": 0,
                        "completed": 0,
                        "awaiting_payment": 0,
                        "exceptions": 0,
                        "total": 0,
                    },
                    "totals": {
                        "paid_waiting_fulfillment_vnd": 0,
                        "completed_revenue_vnd": 0,
                        "paid_collected_vnd": 0,
                        "stock_deducted_orders_count": 0,
                        "synced_to_sales_count": 0,
                    },
                    "by_branch": [],
                }
            store_stmt = store_stmt.where(OrgLocation.id.in_(scope.allowed_location_ids))
        stores = list(session.scalars(store_stmt).all())

        selected_loc_db_id: int | None = None
        selected_loc_pub: str | None = None
        if location_id and location_id.strip():
            assert_location_id_permitted(scope, location_id.strip())
            matched = next((st for st in stores if st.public_id == location_id.strip()), None)
            if matched is not None:
                selected_loc_db_id = int(matched.id)
                selected_loc_pub = matched.public_id

        ord_stmt = select(CommerceOrder).where(CommerceOrder.source_namespace == ns)
        if not is_chain_scope:
            ord_stmt = ord_stmt.where(CommerceOrder.fulfilling_location_id.in_(scope.allowed_location_ids))
        all_scoped_orders = list(session.scalars(ord_stmt).all())

        branch_buckets: dict[int, dict[str, Any]] = {
            int(st.id): {
                "location_id": st.public_id,
                "location_code": st.location_code,
                "location_name": st.location_name,
                "needs_packing_count": 0,
                "ready_for_handover_count": 0,
                "in_delivery_count": 0,
                "completed_count": 0,
                "awaiting_payment_count": 0,
                "exceptions_count": 0,
                "total_orders_count": 0,
                "paid_waiting_vnd": 0,
                "completed_revenue_vnd": 0,
                "stock_deducted_count": 0,
                "sales_synced_count": 0,
            }
            for st in stores
        }

        stage_counts = {
            "needs_packing": 0,
            "ready_for_handover": 0,
            "in_delivery": 0,
            "completed": 0,
            "awaiting_payment": 0,
            "exceptions": 0,
            "total": 0,
        }
        totals = {
            "paid_waiting_fulfillment_vnd": 0,
            "completed_revenue_vnd": 0,
            "paid_collected_vnd": 0,
            "stock_deducted_orders_count": 0,
            "synced_to_sales_count": 0,
        }

        for o in all_scoped_orders:
            stage = _classify_order_stage(o)
            net_paid = max(0, int(Decimal(o.paid_amount_vnd or 0) - Decimal(o.refunded_amount_vnd or 0)))
            b = branch_buckets.get(int(o.fulfilling_location_id))
            if b is not None:
                b["total_orders_count"] += 1
                if stage == "NEEDS_PACKING":
                    b["needs_packing_count"] += 1
                elif stage == "READY_FOR_HANDOVER":
                    b["ready_for_handover_count"] += 1
                elif stage == "IN_DELIVERY":
                    b["in_delivery_count"] += 1
                elif stage == "COMPLETED":
                    b["completed_count"] += 1
                elif stage == "AWAITING_PAYMENT":
                    b["awaiting_payment_count"] += 1
                else:
                    b["exceptions_count"] += 1
                if o.stock_deducted:
                    b["stock_deducted_count"] += 1
                if o.synced_sales_order_id is not None:
                    b["sales_synced_count"] += 1
                if o.order_status == "COMPLETED" and net_paid > 0:
                    b["completed_revenue_vnd"] += net_paid
                elif o.order_status not in ("CANCELLED", "EXPIRED") and net_paid > 0:
                    b["paid_waiting_vnd"] += net_paid

            if selected_loc_db_id is not None and int(o.fulfilling_location_id) != selected_loc_db_id:
                continue

            stage_counts["total"] += 1
            if stage == "NEEDS_PACKING":
                stage_counts["needs_packing"] += 1
            elif stage == "READY_FOR_HANDOVER":
                stage_counts["ready_for_handover"] += 1
            elif stage == "IN_DELIVERY":
                stage_counts["in_delivery"] += 1
            elif stage == "COMPLETED":
                stage_counts["completed"] += 1
            elif stage == "AWAITING_PAYMENT":
                stage_counts["awaiting_payment"] += 1
            else:
                stage_counts["exceptions"] += 1

            totals["paid_collected_vnd"] += int(Decimal(o.paid_amount_vnd or 0))
            if o.stock_deducted:
                totals["stock_deducted_orders_count"] += 1
            if o.synced_sales_order_id is not None:
                totals["synced_to_sales_count"] += 1
            if o.order_status == "COMPLETED" and net_paid > 0:
                totals["completed_revenue_vnd"] += net_paid
            elif o.order_status not in ("CANCELLED", "EXPIRED") and net_paid > 0:
                totals["paid_waiting_fulfillment_vnd"] += net_paid

    return {
        "is_chain_scope": is_chain_scope,
        "can_fulfill": can_fulfill,
        "selected_location_id": selected_loc_pub,
        "stage_counts": stage_counts,
        "totals": totals,
        "by_branch": list(branch_buckets.values()),
    }


@commerce_admin_router.get("/orders")
def admin_list_orders_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_orders_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    order_status: str | None = Query(default=None, max_length=36),
    payment_status: str | None = Query(default=None, max_length=36),
    fulfillment_stage: str | None = Query(default=None, max_length=32),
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
        if fulfillment_stage:
            stmt = _apply_fulfillment_stage_filter(stmt, fulfillment_stage)
        if fulfillment_mode:
            stmt = stmt.where(CommerceOrder.fulfillment_mode == fulfillment_mode)
        if environment_mode:
            stmt = stmt.where(CommerceOrder.environment_mode == environment_mode)
        if q and q.strip():
            like = f"%{q.strip()}%"
            matching_cust_ids = select(StorefrontCustomerAccount.id).where(
                StorefrontCustomerAccount.source_namespace == ns,
                or_(
                    StorefrontCustomerAccount.full_name.ilike(like),
                    StorefrontCustomerAccount.phone_normalized.ilike(like),
                ),
            )
            stmt = stmt.where(
                or_(
                    CommerceOrder.order_code.ilike(like),
                    CommerceOrder.public_id.ilike(like),
                    CommerceOrder.shipping_snapshot_json.ilike(like),
                    CommerceOrder.customer_account_id.in_(matching_cust_ids),
                )
            )
        total = int(session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        rows = session.scalars(
            stmt.order_by(desc(CommerceOrder.created_at)).offset((page - 1) * page_size).limit(page_size)
        ).all()
        cust_ids = sorted({int(o.customer_account_id) for o in rows})
        cust_map = (
            {
                int(c.id): c
                for c in session.scalars(
                    select(StorefrontCustomerAccount).where(StorefrontCustomerAccount.id.in_(cust_ids))
                )
            }
            if cust_ids
            else {}
        )
        ord_ids = [int(o.id) for o in rows]
        btr_ref_by_order = (
            {
                int(b.order_id): b.bank_transaction_ref
                for b in session.scalars(
                    select(CommerceBankTransferRequest).where(CommerceBankTransferRequest.order_id.in_(ord_ids))
                )
            }
            if ord_ids
            else {}
        )
        items = []
        for o in rows:
            d = serialize_order_public(session, settings=settings, order=o, include_pickup_code=False).model_dump(mode="json")
            c_obj = cust_map.get(int(o.customer_account_id))
            d["customer_code"] = format_customer_code(int(o.customer_account_id))
            d["customer_name"] = c_obj.full_name if c_obj is not None else ""
            d["customer_phone"] = c_obj.phone_normalized if c_obj is not None else None
            d["stock_deducted"] = bool(o.stock_deducted)
            d["sales_synced"] = bool(o.synced_sales_order_id is not None)
            d["bank_transaction_ref"] = btr_ref_by_order.get(int(o.id))
            d["workflow_stage"] = _classify_order_stage(o)
            d["available_actions"] = available_order_actions(session, o)
            items.append(d)
        _add_recorded_costs(session, user=current_user, orders=rows, payloads=items)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@commerce_admin_router.get("/orders/stream")
async def admin_stream_orders_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_orders_view)],
    raw_token: Annotated[str | None, Depends(extract_optional_bearer_token)],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=40),
) -> StreamingResponse:
    """Branch-scoped real-time SSE stream for Admin Shop & Retail Orders screens."""
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        compute_admin_orders_fingerprint(
            session,
            source_namespace=ns,
            current_user=current_user,
            location_id=location_id,
        )
    return StreamingResponse(
        stream_admin_orders_sse(
            settings=settings,
            current_user=current_user,
            raw_access_token=raw_token,
            location_id=location_id,
        ),
        media_type="text/event-stream; charset=utf-8",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "Vary": "Cookie, Authorization",
        },
    )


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
        d = serialize_order_public(session, settings=settings, order=order, include_pickup_code=False).model_dump(mode="json")
        c_obj = session.get(StorefrontCustomerAccount, order.customer_account_id)
        btr_row = session.scalar(
            select(CommerceBankTransferRequest).where(CommerceBankTransferRequest.order_id == order.id)
        )
        d["customer_code"] = format_customer_code(int(order.customer_account_id))
        d["customer_name"] = c_obj.full_name if c_obj is not None else ""
        d["customer_phone"] = c_obj.phone_normalized if c_obj is not None else None
        d["stock_deducted"] = bool(order.stock_deducted)
        d["sales_synced"] = bool(order.synced_sales_order_id is not None)
        d["bank_transaction_ref"] = btr_row.bank_transaction_ref if btr_row is not None else None
        d["workflow_stage"] = _classify_order_stage(order)
        d["available_actions"] = available_order_actions(session, order)
        d["supply"] = (
            supply_view(session, order=order, current_user=current_user, now=datetime.now(timezone.utc))
            if is_scheduled(order)
            else None
        )
        _add_recorded_costs(session, user=current_user, orders=[order], payloads=[d])
        d["report_status"] = get_order_report_status(session, settings=settings, order=order).model_dump(mode="json")
        return d


@commerce_admin_router.post("/orders/{order_id}/fulfillment")
def admin_transition_order_fulfillment_endpoint(
    order_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: AdminFulfillmentTransitionRequest,
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_orders_fulfill)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    with session_scope(settings) as session:
        res = transition_order_fulfillment(
            session, settings=settings, current_user=current_user, order_public_id=order_id, payload=payload
        )
    if res.get("order_status") == "COMPLETED":
        cw = getattr(request.app.state, "commerce_worker", None)
        if cw is not None:
            cw.wake()
    return res


@commerce_admin_router.post("/orders/{order_id}/verify-pickup")
def admin_verify_pickup_endpoint(
    order_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: AdminVerifyPickupRequest,
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_orders_fulfill)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    with session_scope(settings) as session:
        res = verify_one_time_pickup_code(
            session,
            settings=settings,
            current_user=current_user,
            order_public_id=order_id,
            supplied_code=payload.pickup_code,
        )
    if res.get("order_status") == "COMPLETED":
        cw = getattr(request.app.state, "commerce_worker", None)
        if cw is not None:
            cw.wake()
    return res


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


@commerce_admin_router.post("/bank-transfers/reconcile-statement")
def admin_reconcile_bank_statement_endpoint(
    payload: AdminBankStatementReconcileRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_reconcile)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    """Batch-reconcile incoming bank statement lines idempotently using bank_transaction_ref & order_code."""
    results: list[dict[str, Any]] = []
    with session_scope(settings) as session:
        for tx in payload.transactions:
            results.append(
                reconcile_incoming_bank_transaction(
                    session,
                    settings=settings,
                    tx=tx,
                    current_user=current_user,
                    source_label="ADMIN_STATEMENT_RECONCILE",
                )
            )
    return {
        "processed_count": len(results),
        "verified_paid_count": sum(1 for r in results if r["outcome_status"] == "VERIFIED_PAID"),
        "exception_count": sum(1 for r in results if r["outcome_status"] != "VERIFIED_PAID"),
        "results": results,
    }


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


@commerce_admin_router.get("/money-decisions")
def admin_list_money_decisions_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_reconcile)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[dict[str, Any]]:
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
        limited = scope.enforced and not scope.has_all_access
        return list_orders_needing_money_decision(
            session, source_namespace=ns, location_ids=list(scope.allowed_location_ids) if limited else None
        )


@commerce_admin_router.post("/orders/{order_id}/money-decision")
def admin_decide_order_money_endpoint(
    order_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: AdminMoneyDecisionRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_reconcile)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    with session_scope(settings) as session:
        return decide_order_money(
            session, settings=settings, current_user=current_user, order_public_id=order_id, payload=payload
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
            .outerjoin(CommerceOrder, CommerceOrder.id == CommerceReconciliationException.order_id)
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
                "order_id": o.public_id if o is not None else None,
                "order_code": o.order_code if o is not None else "CHƯA KHỚP ĐƠN",
                "exception_type": ex.exception_type,
                "amount_vnd": int(ex.amount_vnd),
                "status": ex.status,
                "summary_vi": ex.summary_vi,
                "resolution_note": ex.resolution_note,
                "needs_money_decision": ex.status != "RESOLVED" and o is not None and _money_still_open(session, o),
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
        order = session.get(CommerceOrder, ex.order_id) if ex.order_id is not None else None
        if order is not None:
            _check_order_scope(session, ns=ns, user=current_user, order=order)
        else:
            scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
            if scope.enforced and not scope.has_all_access:
                raise LocationAccessDeniedError("Chỉ quản trị toàn chuỗi mới được đóng ngoại lệ chưa khớp đơn hàng.")
        if ex.status == "RESOLVED":
            raise AppServiceError(409, "EXCEPTION_ALREADY_RESOLVED", "Ngoại lệ đối soát này đã được đóng trước đó.")
        if order is not None and _money_still_open(session, order):
            raise AppServiceError(
                409,
                "MONEY_DECISION_REQUIRED",
                "Đơn này còn tiền chưa xử lý nên không thể chỉ ghi chú rồi đóng. "
                "Vui lòng xác nhận đơn, chờ khách chuyển bù hoặc hoàn tiền trong mục Tiền cần quyết định.",
            )
        ex.status = "RESOLVED"
        ex.resolution_note = payload.resolution_note.strip()
        ex.resolved_by_user_id = current_user.id
        ex.resolved_at = now
        if order is not None and payload.mark_settled_attempt_id and (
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
        if order is not None:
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
        refund_sums = session.execute(
            select(CommerceRefund.order_id, CommerceRefund.return_request_id, func.sum(CommerceRefund.amount_vnd))
            .where(
                CommerceRefund.order_id.in_({o.id for _ret, o in rows}),
                CommerceRefund.status.in_(COMMITTED_REFUND_STATUSES),
            )
            .group_by(CommerceRefund.order_id, CommerceRefund.return_request_id)
        ).all()
        refund_counts = dict(
            session.execute(
                select(CommerceRefund.return_request_id, func.count(CommerceRefund.id))
                .where(CommerceRefund.return_request_id.in_({ret.id for ret, _o in rows}))
                .group_by(CommerceRefund.return_request_id)
            ).all()
        )
        items = []
        for ret, o in rows:
            order_committed = sum(int(amt) for oid, _rid, amt in refund_sums if oid == o.id)
            ret_committed = sum(int(amt) for _oid, rid, amt in refund_sums if rid == ret.id)
            order_left = int(o.paid_amount_vnd) - max(int(o.refunded_amount_vnd), order_committed)
            remaining = max(0, min(int(ret.approved_refund_vnd) - ret_committed, order_left))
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
                    "environment_mode": o.environment_mode,
                    "approved_refund_vnd": int(ret.approved_refund_vnd),
                    "refunded_or_pending_vnd": ret_committed,
                    "refund_count": int(refund_counts.get(ret.id, 0)),
                    "remaining_refundable_vnd": remaining if ret.status == "QC_COMPLETED" else 0,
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
        limited = scope.enforced and not scope.has_all_access
        return list_refunds(
            session,
            source_namespace=ns,
            location_ids=list(scope.allowed_location_ids) if limited else None,
        )


@commerce_admin_router.post("/orders/{order_id}/refunds", status_code=status.HTTP_201_CREATED)
def admin_execute_refund_endpoint(
    order_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: AdminRefundExecuteRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_refund_approve)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    return execute_commerce_refund(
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


@commerce_admin_router.post("/refunds/{refund_id}/send")
def admin_send_saved_refund_endpoint(
    refund_id: Annotated[str, FastApiPath(pattern=r"^cref_[0-9a-f]{16,24}$")],
    payload: AdminRefundSendRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_refund_approve)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    return send_saved_refund(
        settings=settings,
        current_user=current_user,
        refund_public_id=refund_id,
        current_password=payload.current_password,
        mfa_code=payload.mfa_code,
    )


@commerce_admin_router.post("/refunds/{refund_id}/check")
def admin_check_refund_endpoint(
    refund_id: Annotated[str, FastApiPath(pattern=r"^cref_[0-9a-f]{16,24}$")],
    current_user: Annotated[AuthUserPublic, Depends(_require_reconcile)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    return check_refund_with_provider(settings=settings, current_user=current_user, refund_public_id=refund_id)


@commerce_admin_router.post("/refunds/{refund_id}/reconcile")
def admin_reconcile_refund_endpoint(
    refund_id: Annotated[str, FastApiPath(pattern=r"^cref_[0-9a-f]{16,24}$")],
    payload: AdminRefundReconcileRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_refund_approve)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    return reconcile_refund(
        settings=settings, current_user=current_user, refund_public_id=refund_id, payload=payload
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
        if order is not None:
            order.version = int(order.version) + 1
            order.updated_at = now
        session.commit()
        if order is not None:
            notify_order_realtime(
                source_namespace=ns,
                customer_account_id=order.customer_account_id,
                order_public_id=order.public_id,
                location_id=order.fulfilling_location_id,
                event_type="REVIEW_MODERATED",
            )
        return {"review_id": rev.public_id, "moderation_status": rev.moderation_status, "store_reply_text": rev.store_reply_text}


@commerce_admin_router.get("/service-reviews")
def admin_list_service_reviews_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=40),
) -> dict[str, Any]:
    """Branch-scoped list of post-delivery service quality reviews with summary scores."""
    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
        stmt = (
            select(CommerceOrderServiceReview, CommerceOrder, OrgLocation, StorefrontCustomerAccount)
            .join(CommerceOrder, CommerceOrder.id == CommerceOrderServiceReview.order_id)
            .join(OrgLocation, OrgLocation.id == CommerceOrderServiceReview.location_id)
            .join(
                StorefrontCustomerAccount,
                StorefrontCustomerAccount.id == CommerceOrderServiceReview.customer_account_id,
            )
            .where(CommerceOrderServiceReview.source_namespace == ns)
        )
        if scope.enforced and not scope.has_all_access:
            if not scope.allowed_location_ids:
                return {
                    "items": [],
                    "summary": {
                        "total_count": 0,
                        "replied_count": 0,
                        "avg_overall_rating": None,
                        "avg_packaging_rating": None,
                        "avg_delivery_speed_rating": None,
                    },
                }
            stmt = stmt.where(CommerceOrderServiceReview.location_id.in_(scope.allowed_location_ids))
        if location_id and location_id.strip():
            assert_location_id_permitted(scope, location_id.strip())
            stmt = stmt.where(OrgLocation.public_id == location_id.strip())

        rows = session.execute(stmt.order_by(desc(CommerceOrderServiceReview.created_at)).limit(100)).all()
        items: list[dict[str, Any]] = []
        for sr, ord_row, loc, cust in rows:
            tags: list[str] = []
            if sr.quick_tags_json:
                try:
                    raw_t = json.loads(sr.quick_tags_json)
                    if isinstance(raw_t, list):
                        tags = [str(x) for x in raw_t if str(x).strip()]
                except Exception:
                    tags = []
            items.append(
                {
                    "review_id": sr.public_id,
                    "order_id": ord_row.public_id,
                    "order_code": ord_row.order_code,
                    "location_id": loc.public_id,
                    "location_name": loc.location_name,
                    "author_display_name": (cust.full_name or "Khách hàng")[:80],
                    "overall_service_rating": int(sr.overall_service_rating),
                    "packaging_rating": int(sr.packaging_rating),
                    "delivery_speed_rating": int(sr.delivery_speed_rating),
                    "quick_tags": tags,
                    "comment_text": sr.comment_text,
                    "store_reply_text": sr.store_reply_text,
                    "store_replied_at": sr.store_replied_at.isoformat() if sr.store_replied_at else None,
                    "created_at": sr.created_at.isoformat(),
                    "updated_at": sr.updated_at.isoformat(),
                }
            )
        total_cnt = len(items)
        summary = {
            "total_count": total_cnt,
            "replied_count": sum(1 for x in items if x["store_reply_text"]),
            "avg_overall_rating": round(sum(x["overall_service_rating"] for x in items) / total_cnt, 2) if total_cnt else None,
            "avg_packaging_rating": round(sum(x["packaging_rating"] for x in items) / total_cnt, 2) if total_cnt else None,
            "avg_delivery_speed_rating": round(sum(x["delivery_speed_rating"] for x in items) / total_cnt, 2) if total_cnt else None,
        }
        return {"items": items, "summary": summary}


@commerce_admin_router.post("/service-reviews/{review_id}/reply")
def admin_reply_service_review_endpoint(
    review_id: Annotated[str, FastApiPath(pattern=r"^osrv_[0-9a-f]{16,24}$")],
    payload: AdminServiceReviewReplyRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_service_review_reply)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    """Store / branch staff reply to a customer's post-delivery service review."""
    ns = resolve_sales_source_profile(settings).source_namespace
    now = _now()
    with session_scope(settings) as session:
        sr = session.scalar(
            select(CommerceOrderServiceReview)
            .where(
                CommerceOrderServiceReview.source_namespace == ns,
                CommerceOrderServiceReview.public_id == review_id,
            )
            .with_for_update()
        )
        if sr is None:
            raise AppServiceError(404, "SERVICE_REVIEW_NOT_FOUND", "Không tìm thấy phiếu đánh giá dịch vụ.")
        order = session.get(CommerceOrder, sr.order_id)
        if order is not None:
            _check_order_scope(session, ns=ns, user=current_user, order=order)
        sr.store_reply_text = payload.store_reply_text.strip()
        sr.store_replied_by_user_id = current_user.id
        sr.store_replied_at = now
        sr.updated_at = now
        if order is not None:
            order.version = int(order.version) + 1
            order.updated_at = now
            session.add(
                CommerceOrderEvent(
                    order_id=order.id,
                    actor_type="STAFF",
                    actor_ref_id=current_user.username,
                    event_type="SERVICE_REVIEW_REPLIED",
                    summary_vi="Cửa hàng đã gửi lời cảm ơn & phản hồi phiếu đánh giá dịch vụ của khách.",
                    created_at=now,
                )
            )
        session.commit()
        if order is not None:
            notify_order_realtime(
                source_namespace=ns,
                customer_account_id=order.customer_account_id,
                order_public_id=order.public_id,
                location_id=order.fulfilling_location_id,
                event_type="SERVICE_REVIEW_REPLIED",
            )
        return {
            "review_id": sr.public_id,
            "order_id": order.public_id if order else None,
            "store_reply_text": sr.store_reply_text,
            "store_replied_at": sr.store_replied_at.isoformat() if sr.store_replied_at else None,
        }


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


# --- Product Core Price/Status Edit, Safe Delete/Archive & Audit History ---
@commerce_admin_router.patch("/products/{product_ref}/core")
def admin_patch_product_core_endpoint(
    product_ref: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: AdminProductCorePatchRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_chain)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    """Update canonical product name/price/barcode/category/status in shared PostgreSQL with ProductPriceAudit & cache sync."""
    from app.modules.products.models import ProductPriceAudit
    from app.modules.products.service import change_base_unit

    ns = resolve_sales_source_profile(settings).source_namespace
    now = _now()
    with session_scope(settings) as session:
        prod = session.scalar(
            select(Product).where(
                Product.source_namespace == ns,
                (Product.public_id == product_ref) | (Product.external_product_id == product_ref),
            )
        )
        if prod is None:
            raise AppServiceError(404, "PRODUCT_NOT_FOUND", "Không tìm thấy sản phẩm.")

        before = {
            "product_name": prod.product_name,
            "selling_price": str(prod.selling_price) if prod.selling_price is not None else None,
            "cost_price": str(prod.cost_price) if prod.cost_price is not None else None,
            "status": prod.status,
            "barcode": prod.barcode,
        }
        reason_txt = (payload.reason or "Cập nhật từ trang quản trị bán hàng").strip()[:255]

        if payload.product_name is not None:
            prod.product_name = payload.product_name.strip()
        if payload.barcode is not None:
            prod.barcode = payload.barcode.strip() or None
        if payload.unit is not None:
            change_base_unit(
                session,
                product=prod,
                new_unit=payload.unit,
                confirmed_old_unit=payload.confirmed_old_unit,
                reason=payload.reason,
                current_user=current_user,
                now=now,
            )
        if payload.category_name is not None and payload.category_name.strip():
            cat_name = payload.category_name.strip()
            cat = session.scalar(
                select(ProductCategory).where(
                    ProductCategory.source_namespace == ns,
                    func.lower(ProductCategory.name) == cat_name.lower(),
                )
            )
            if cat is None:
                cat = ProductCategory(
                    public_id=f"cat_{secrets.token_hex(8)}",
                    source_namespace=ns,
                    name=cat_name,
                    created_at=now,
                    updated_at=now,
                )
                session.add(cat)
                session.flush()
            prod.category_id = cat.id

        if payload.selling_price_vnd is not None:
            old_sell = prod.selling_price
            new_sell = Decimal(str(payload.selling_price_vnd)).quantize(Decimal("0.01"))
            if old_sell != new_sell:
                prod.selling_price = new_sell
                session.add(
                    ProductPriceAudit(
                        public_id=f"paud_{secrets.token_hex(8)}",
                        source_namespace=ns,
                        product_id=prod.id,
                        price_field="BASE_SELLING_PRICE",
                        old_price=old_sell,
                        new_price=new_sell,
                        currency="VND",
                        reason=reason_txt,
                        changed_by_user_id=current_user.id,
                        created_at=now,
                    )
                )

        if payload.cost_price_vnd is not None:
            old_cost = prod.cost_price
            new_cost = Decimal(str(payload.cost_price_vnd)).quantize(Decimal("0.01"))
            if old_cost != new_cost:
                prod.cost_price = new_cost
                session.add(
                    ProductPriceAudit(
                        public_id=f"paud_{secrets.token_hex(8)}",
                        source_namespace=ns,
                        product_id=prod.id,
                        price_field="BASE_COST_PRICE",
                        old_price=old_cost,
                        new_price=new_cost,
                        currency="VND",
                        reason=reason_txt,
                        changed_by_user_id=current_user.id,
                        created_at=now,
                    )
                )

        if payload.status is not None and payload.status != prod.status:
            prod.status = payload.status
            if payload.status == "INACTIVE":
                prof = session.scalar(
                    select(CommerceProductProfile).where(
                        CommerceProductProfile.source_namespace == ns,
                        CommerceProductProfile.product_id == prod.id,
                    )
                )
                if prof is not None:
                    prof.is_published_online = False
                    prof.updated_by_user_id = current_user.id
                    prof.updated_at = now

        cat_obj = session.get(ProductCategory, prod.category_id)
        prod.search_text_normalized = build_product_search_text(
            sku=prod.external_product_id,
            product_name=prod.product_name,
            category_name=cat_obj.name if cat_obj else None,
            brand_name=prod.brand_name,
            pack_spec=prod.pack_spec or prod.unit,
            barcode=prod.barcode,
        )
        prod.updated_at = now

        after = {
            "product_name": prod.product_name,
            "selling_price": str(prod.selling_price) if prod.selling_price is not None else None,
            "cost_price": str(prod.cost_price) if prod.cost_price is not None else None,
            "status": prod.status,
            "barcode": prod.barcode,
        }
        record_central_audit_event(
            session,
            source_namespace=ns,
            event_domain="OPERATIONS",
            event_action="COMMERCE_PRODUCT_CORE_UPDATED",
            summary_vi=f"Cập nhật thông tin gốc/giá sản phẩm {prod.external_product_id} ({prod.product_name}).",
            severity="INFO",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            target_type="PRODUCT",
            target_id=prod.public_id,
            outcome="SUCCEEDED",
            details={"before": before, "after": after, "reason": reason_txt},
        )
        session.commit()
        invalidate_catalog_cache(ns)
        return {
            "product_id": prod.public_id,
            "sku": prod.external_product_id,
            "product_name": prod.product_name,
            "selling_price_vnd": int(prod.selling_price or 0),
            "status": prod.status,
        }


@commerce_admin_router.delete("/products/{product_ref}")
def admin_safe_delete_or_archive_product_endpoint(
    product_ref: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_chain)],
    settings: Annotated[Settings, Depends(get_settings)],
    reason: str = Query(default="Ngừng bán/xóa từ trang quản trị bán hàng", max_length=255),
) -> dict[str, Any]:
    """Safe delete rule: hard-delete ONLY if zero order/stock ledger history; else archive (INACTIVE + unpublish)."""
    from app.modules.commerce.models import CommerceOrderItem
    from app.modules.inventory.models import StockBalance, StockLedgerEntry
    from app.modules.sales.models import SalesOrder, SalesOrderItem

    ns = resolve_sales_source_profile(settings).source_namespace
    now = _now()
    with session_scope(settings) as session:
        prod = session.scalar(
            select(Product).where(
                Product.source_namespace == ns,
                (Product.public_id == product_ref) | (Product.external_product_id == product_ref),
            )
        )
        if prod is None:
            raise AppServiceError(404, "PRODUCT_NOT_FOUND", "Không tìm thấy sản phẩm.")

        com_ord_cnt = int(
            session.scalar(select(func.count(CommerceOrderItem.id)).where(CommerceOrderItem.product_id == prod.id)) or 0
        )
        sales_ord_cnt = int(
            session.scalar(
                select(func.count(SalesOrderItem.id))
                .join(SalesOrder, SalesOrder.id == SalesOrderItem.order_id)
                .where(
                    SalesOrder.source_namespace == ns,
                    SalesOrderItem.product_id == prod.external_product_id,
                )
            )
            or 0
        )
        ledger_cnt = int(
            session.scalar(select(func.count(StockLedgerEntry.id)).where(StockLedgerEntry.product_id == prod.id)) or 0
        )
        nonzero_stock_cnt = int(
            session.scalar(
                select(func.count(StockBalance.id)).where(
                    StockBalance.product_id == prod.id,
                    (StockBalance.on_hand_quantity > 0) | (StockBalance.opening_quantity > 0),
                )
            )
            or 0
        )

        has_history = (com_ord_cnt + sales_ord_cnt + ledger_cnt + nonzero_stock_cnt) > 0
        prof = session.scalar(
            select(CommerceProductProfile).where(
                CommerceProductProfile.source_namespace == ns,
                CommerceProductProfile.product_id == prod.id,
            )
        )
        if has_history:
            prod.status = "INACTIVE"
            prod.updated_at = now
            if prof is not None:
                prof.is_published_online = False
                prof.updated_by_user_id = current_user.id
                prof.updated_at = now
            record_central_audit_event(
                session,
                source_namespace=ns,
                event_domain="OPERATIONS",
                event_action="COMMERCE_PRODUCT_ARCHIVED",
                summary_vi=f"Chuyển sản phẩm {prod.external_product_id} sang Ngừng bán (có lịch sử đơn/kho).",
                severity="WARNING",
                actor_user_id=current_user.id,
                actor_username=current_user.username,
                actor_role=current_user.role,
                target_type="PRODUCT",
                target_id=prod.public_id,
                outcome="SUCCEEDED",
                details={
                    "sku": prod.external_product_id,
                    "commerce_order_items": com_ord_cnt,
                    "sales_order_items": sales_ord_cnt,
                    "stock_ledger_entries": ledger_cnt,
                    "reason": reason,
                },
            )
            session.commit()
            invalidate_catalog_cache(ns)
            return {
                "product_id": prod.public_id,
                "sku": prod.external_product_id,
                "action_taken": "ARCHIVED_PRESERVED_HISTORY",
                "status": "INACTIVE",
                "message_vi": (
                    "Sản phẩm đã phát sinh đơn hàng hoặc giao dịch kho nên hệ thống chuyển sang Ngừng bán và ẩn khỏi trang bán hàng "
                    "để bảo toàn lịch sử doanh thu và báo cáo."
                ),
            }

        # Safe hard-delete (zero order & zero stock ledger history)
        pub_id = prod.public_id
        sku = prod.external_product_id
        for bl in session.scalars(select(CommerceBranchListing).where(CommerceBranchListing.product_id == prod.id)):
            session.delete(bl)
        for med in session.scalars(select(CommerceProductMedia).where(CommerceProductMedia.product_id == prod.id)):
            session.delete(med)
        if prof is not None:
            session.delete(prof)
        session.flush()
        session.delete(prod)
        record_central_audit_event(
            session,
            source_namespace=ns,
            event_domain="OPERATIONS",
            event_action="COMMERCE_PRODUCT_DELETED",
            summary_vi=f"Xóa vĩnh viễn sản phẩm chưa có lịch sử đơn/kho: {sku}.",
            severity="WARNING",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            target_type="PRODUCT",
            target_id=pub_id,
            outcome="SUCCEEDED",
            details={"sku": sku, "reason": reason},
        )
        session.commit()
        invalidate_catalog_cache(ns)
        return {
            "product_id": pub_id,
            "sku": sku,
            "action_taken": "DELETED",
            "message_vi": f"Đã xóa sản phẩm {sku} (chưa có lịch sử đơn hàng hay tồn kho).",
        }


@commerce_admin_router.get("/products/{product_ref}/history")
def admin_product_history_endpoint(
    product_ref: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    from app.modules.audit.models import CentralAuditEvent
    from app.modules.auth.models import AuthUser
    from app.modules.products.models import ProductPriceAudit

    response.headers["Cache-Control"] = "private, no-store"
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

        price_rows = list(
            session.scalars(
                select(ProductPriceAudit)
                .where(ProductPriceAudit.product_id == prod.id)
                .order_by(ProductPriceAudit.created_at.desc(), ProductPriceAudit.id.desc())
                .limit(50)
            )
        )
        uid_set = {int(r.changed_by_user_id) for r in price_rows if r.changed_by_user_id is not None}
        user_map = (
            {int(u.id): u.username for u in session.scalars(select(AuthUser).where(AuthUser.id.in_(uid_set)))}
            if uid_set
            else {}
        )
        can_cost = bool(current_user.is_admin or "website_admin:manage_chain" in current_user.permissions)
        price_history = [
            {
                "audit_id": r.public_id,
                "price_field": r.price_field,
                "old_price_vnd": int(r.old_price) if r.old_price is not None else None,
                "new_price_vnd": int(r.new_price) if r.new_price is not None else None,
                "reason": r.reason,
                "changed_by": user_map.get(int(r.changed_by_user_id)) if r.changed_by_user_id else "system",
                "created_at": r.created_at.isoformat(),
            }
            for r in price_rows
            if can_cost or "COST" not in r.price_field
        ]
        audit_events = [
            {
                "event_action": ev.event_action,
                "summary_vi": ev.summary_vi,
                "actor": ev.actor_username_redacted,
                "created_at": ev.created_at.isoformat(),
            }
            for ev in session.scalars(
                select(CentralAuditEvent)
                .where(
                    CentralAuditEvent.source_namespace == ns,
                    CentralAuditEvent.target_id.in_((prod.public_id, prod.external_product_id)),
                )
                .order_by(CentralAuditEvent.created_at.desc())
                .limit(30)
            )
        ]
        return {
            "product_id": prod.public_id,
            "sku": prod.external_product_id,
            "product_name": prod.product_name,
            "price_history": price_history,
            "audit_events": audit_events,
        }


# --- Promotions & Sale Management ---
@commerce_admin_router.get("/promotions")
def admin_list_promotions_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    q: str | None = Query(default=None, max_length=120),
    status: str | None = Query(default="ALL", max_length=24),
    page: int = Query(default=1, ge=1, le=200),
    page_size: int = Query(default=25, ge=1, le=100),
) -> dict[str, Any]:
    from app.modules.commerce.promotion_service import list_admin_promotions

    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return list_admin_promotions(
            session, settings=settings, current_user=current_user, q=q, status=status, page=page, page_size=page_size
        )


@commerce_admin_router.post("/promotions/preview")
def admin_preview_promotion_endpoint(
    response: Response,
    payload: AdminPromotionPreviewRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_branch)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    from app.modules.commerce.promotion_service import preview_admin_promotion

    _ = current_user
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return preview_admin_promotion(session, settings=settings, payload=payload.model_dump())


@commerce_admin_router.post("/promotions", status_code=status.HTTP_201_CREATED)
def admin_create_promotion_endpoint(
    payload: AdminPromotionCreateRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_branch)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    from app.modules.commerce.promotion_service import create_admin_promotion

    with session_scope(settings) as session:
        return create_admin_promotion(
            session, settings=settings, current_user=current_user, payload=payload.model_dump()
        )


@commerce_admin_router.patch("/promotions/{campaign_id}")
def admin_update_promotion_endpoint(
    campaign_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: AdminPromotionUpdateRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_branch)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    from app.modules.commerce.promotion_service import update_admin_promotion

    with session_scope(settings) as session:
        return update_admin_promotion(
            session,
            settings=settings,
            current_user=current_user,
            campaign_public_id=campaign_id,
            payload=payload.model_dump(exclude_unset=True),
        )


@commerce_admin_router.post("/promotions/{campaign_id}/status")
def admin_transition_promotion_status_endpoint(
    campaign_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: AdminPromotionStatusRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_branch)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    from app.modules.commerce.promotion_service import transition_admin_promotion_status

    with session_scope(settings) as session:
        return transition_admin_promotion_status(
            session,
            settings=settings,
            current_user=current_user,
            campaign_public_id=campaign_id,
            target_status=payload.status,
            reason=payload.reason,
        )


@commerce_admin_router.delete("/promotions/{campaign_id}")
def admin_delete_promotion_endpoint(
    campaign_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_chain)],
    settings: Annotated[Settings, Depends(get_settings)],
    reason: str | None = Query(default=None, max_length=255),
) -> dict[str, Any]:
    from app.modules.commerce.promotion_service import delete_admin_promotion

    with session_scope(settings) as session:
        return delete_admin_promotion(
            session,
            settings=settings,
            current_user=current_user,
            campaign_public_id=campaign_id,
            reason=reason,
        )


# --- Customer Management & Customer Behavior Analytics ---
@commerce_admin_router.get("/customers")
def admin_list_customers_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    q: str | None = Query(default=None, max_length=120),
    status: str | None = Query(default="ALL", max_length=24),
    location_id: str | None = Query(default=None, max_length=40),
    min_spent_vnd: int | None = Query(default=None, ge=0),
    min_orders: int | None = Query(default=None, ge=0),
    recent_days: int | None = Query(default=None, ge=1, le=3650),
    sort_by: Literal["spent_desc", "orders_desc", "recent_order_desc", "created_desc", "name_asc"] = Query(default="spent_desc"),
    page: int = Query(default=1, ge=1, le=500),
    page_size: int = Query(default=25, ge=1, le=100),
) -> dict[str, Any]:
    from app.modules.commerce.customer_admin_service import list_admin_customers

    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return list_admin_customers(
            session,
            settings=settings,
            current_user=current_user,
            q=q,
            status=status,
            location_id=location_id,
            min_spent_vnd=min_spent_vnd,
            min_orders=min_orders,
            recent_days=recent_days,
            sort_by=sort_by,
            page=page,
            page_size=page_size,
        )


@commerce_admin_router.get("/customers/analytics")
def admin_customer_analytics_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    days: int = Query(default=90, ge=1, le=730),
    location_id: str | None = Query(default=None, max_length=40),
) -> dict[str, Any]:
    from app.modules.commerce.customer_admin_service import get_admin_customer_analytics

    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return get_admin_customer_analytics(
            session, settings=settings, current_user=current_user, days=days, location_id=location_id
        )


@commerce_admin_router.get("/customers/export.csv")
def admin_export_customers_csv_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    q: str | None = Query(default=None, max_length=120),
    status: str | None = Query(default="ALL", max_length=24),
    location_id: str | None = Query(default=None, max_length=40),
) -> PlainTextResponse:
    from app.modules.commerce.customer_admin_service import export_admin_customers_csv

    with session_scope(settings) as session:
        csv_text = export_admin_customers_csv(
            session,
            settings=settings,
            current_user=current_user,
            q=q,
            status=status,
            location_id=location_id,
        )
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="danh-sach-khach-hang.csv"',
            "Cache-Control": "private, no-store",
        },
    )


@commerce_admin_router.get("/customers/{customer_id}")
def admin_customer_detail_endpoint(
    customer_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    order_filter: Literal[
        "ALL", "PLACED", "PROCESSING", "PAID", "DELIVERING", "COMPLETED", "CANCELLED", "RETURN_REQUESTED"
    ] = Query(default="ALL"),
) -> dict[str, Any]:
    from app.modules.commerce.customer_admin_service import get_admin_customer_detail

    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return get_admin_customer_detail(
            session,
            settings=settings,
            current_user=current_user,
            customer_public_id=customer_id,
            order_filter=order_filter,
        )


@commerce_admin_router.patch("/customers/{customer_id}/status")
def admin_update_customer_status_endpoint(
    customer_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: AdminCustomerStatusRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_chain)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    from app.modules.commerce.customer_admin_service import update_admin_customer_status

    with session_scope(settings) as session:
        return update_admin_customer_status(
            session,
            settings=settings,
            current_user=current_user,
            customer_public_id=customer_id,
            target_status=payload.status,
            reason=payload.reason,
        )


# --- Website Admin: Storefront Product Recommendations & Merchandising Pair Rules ---
def _resolve_admin_product_ref(session: Session, *, source_namespace: str, ref: str) -> Product | None:
    cleaned = (ref or "").strip()
    if not cleaned:
        return None
    upper = cleaned.upper()
    return session.scalar(
        select(Product).where(
            Product.source_namespace == source_namespace,
            or_(
                Product.public_id == cleaned,
                Product.external_product_id == cleaned,
                func.upper(Product.product_code) == upper,
            ),
        )
    )


def _serialize_admin_rec_rule(
    rule: Any,
    prod_by_id: dict[int, Product],
    cat_by_id: dict[int, str],
) -> dict[str, Any]:
    from app.modules.product_recommender.taxonomy import classify_product_sub_type

    anchor = prod_by_id.get(int(rule.anchor_product_id))
    target = prod_by_id.get(int(rule.target_product_id))
    a_cat = cat_by_id.get(int(anchor.category_id)) if (anchor and anchor.category_id) else None
    t_cat = cat_by_id.get(int(target.category_id)) if (target and target.category_id) else None
    a_sub, a_grp = classify_product_sub_type(anchor.product_name, a_cat) if anchor else ("UNKNOWN", "")
    t_sub, t_grp = classify_product_sub_type(target.product_name, t_cat) if target else ("UNKNOWN", "")
    return {
        "rule_id": rule.public_id,
        "rule_type": rule.rule_type,
        "status": rule.status,
        "reason_note": rule.reason_note,
        "anchor_product_id": anchor.public_id if anchor else "",
        "anchor_sku": anchor.external_product_id if anchor else "",
        "anchor_product_code": anchor.product_code if anchor else None,
        "anchor_product_name": anchor.product_name if anchor else "",
        "anchor_sub_type": a_sub,
        "anchor_need_group_vi": a_grp,
        "target_product_id": target.public_id if target else "",
        "target_sku": target.external_product_id if target else "",
        "target_product_code": target.product_code if target else None,
        "target_product_name": target.product_name if target else "",
        "target_sub_type": t_sub,
        "target_need_group_vi": t_grp,
        "created_at": rule.created_at.isoformat() if rule.created_at else None,
        "updated_at": rule.updated_at.isoformat() if rule.updated_at else None,
    }


@commerce_admin_router.get("/recommendations/rules")
def admin_list_storefront_rec_rules_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    from app.modules.product_recommender.models import RecommenderMerchandisingRule

    response.headers["Cache-Control"] = "private, no-store"
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        rules = list(
            session.scalars(
                select(RecommenderMerchandisingRule)
                .where(RecommenderMerchandisingRule.source_namespace == ns)
                .order_by(
                    RecommenderMerchandisingRule.status.asc(),
                    RecommenderMerchandisingRule.updated_at.desc(),
                    RecommenderMerchandisingRule.id.desc(),
                )
            ).all()
        )
        pids = {int(r.anchor_product_id) for r in rules} | {int(r.target_product_id) for r in rules}
        prods = (
            {
                int(p.id): p
                for p in session.scalars(select(Product).where(Product.id.in_(pids))).all()
            }
            if pids
            else {}
        )
        cats = {
            int(c.id): c.name
            for c in session.scalars(select(ProductCategory).where(ProductCategory.source_namespace == ns)).all()
        }
        items = [_serialize_admin_rec_rule(r, prods, cats) for r in rules]
        return {
            "items": items,
            "total": len(items),
            "active_boost_count": sum(1 for r in rules if r.status == "ACTIVE" and r.rule_type == "BOOST_PAIR"),
            "active_block_count": sum(1 for r in rules if r.status == "ACTIVE" and r.rule_type == "BLOCK_PAIR"),
        }


@commerce_admin_router.post("/recommendations/rules", status_code=status.HTTP_201_CREATED)
def admin_upsert_storefront_rec_rule_endpoint(
    payload: AdminStorefrontRecRuleUpsertRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_chain)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    from app.modules.product_recommender.models import RecommenderMerchandisingRule
    from app.modules.product_recommender.taxonomy import classify_product_sub_type, is_pair_safety_allowed

    ns = resolve_sales_source_profile(settings).source_namespace
    now = _now()
    with session_scope(settings) as session:
        anchor = _resolve_admin_product_ref(session, source_namespace=ns, ref=payload.anchor_product_ref)
        target = _resolve_admin_product_ref(session, source_namespace=ns, ref=payload.target_product_ref)
        if anchor is None:
            raise AppServiceError(404, "ANCHOR_PRODUCT_NOT_FOUND", "Không tìm thấy sản phẩm gốc đã chọn.")
        if target is None:
            raise AppServiceError(404, "TARGET_PRODUCT_NOT_FOUND", "Không tìm thấy sản phẩm đích đã chọn.")
        if int(anchor.id) == int(target.id):
            raise AppServiceError(400, "INVALID_PAIR", "Sản phẩm gốc và sản phẩm gợi ý không được trùng nhau.")

        cats = {
            int(c.id): c.name
            for c in session.scalars(select(ProductCategory).where(ProductCategory.source_namespace == ns)).all()
        }
        a_sub, _ = classify_product_sub_type(anchor.product_name, cats.get(int(anchor.category_id)) if anchor.category_id else None)
        t_sub, _ = classify_product_sub_type(target.product_name, cats.get(int(target.category_id)) if target.category_id else None)
        if payload.rule_type == "BOOST_PAIR" and not is_pair_safety_allowed(a_sub, t_sub):
            raise AppServiceError(
                422,
                "UNSAFE_PAIR_BLOCKED",
                "Không thể ghim đồ uống có cồn đi kèm sản phẩm dành cho trẻ em, học sinh hoặc sức khỏe.",
            )

        existing = session.scalar(
            select(RecommenderMerchandisingRule).where(
                RecommenderMerchandisingRule.source_namespace == ns,
                RecommenderMerchandisingRule.anchor_product_id == anchor.id,
                RecommenderMerchandisingRule.target_product_id == target.id,
            )
        )
        clean_note = (payload.reason_note or "").strip() or None
        if existing is not None:
            existing.rule_type = payload.rule_type
            existing.status = "ACTIVE"
            existing.reason_note = clean_note
            existing.updated_at = now
            rule = existing
        else:
            rule = RecommenderMerchandisingRule(
                public_id=f"rmr_{secrets.token_hex(8)}",
                source_namespace=ns,
                anchor_product_id=anchor.id,
                target_product_id=target.id,
                rule_type=payload.rule_type,
                status="ACTIVE",
                reason_note=clean_note,
                created_by_user_id=current_user.id,
                created_at=now,
                updated_at=now,
            )
            session.add(rule)
        session.flush()
        record_central_audit_event(
            session,
            source_namespace=ns,
            event_domain="OPERATIONS",
            event_action="STOREFRONT_RECOMMENDATION_RULE_UPSERT",
            summary_vi=f"Cập nhật quy tắc gợi ý {payload.rule_type}: {anchor.product_name} -> {target.product_name}",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            target_type="RECOMMENDER_RULE",
            target_id=rule.public_id,
            details={"anchor_sku": anchor.external_product_id, "target_sku": target.external_product_id, "rule_type": payload.rule_type},
            now=now,
        )
        session.commit()
        invalidate_catalog_cache(ns)
        return _serialize_admin_rec_rule(rule, {int(anchor.id): anchor, int(target.id): target}, cats)


@commerce_admin_router.patch("/recommendations/rules/{rule_id}")
def admin_patch_storefront_rec_rule_endpoint(
    rule_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: AdminStorefrontRecRulePatchRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_chain)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    from app.modules.product_recommender.models import RecommenderMerchandisingRule

    ns = resolve_sales_source_profile(settings).source_namespace
    now = _now()
    with session_scope(settings) as session:
        rule = session.scalar(
            select(RecommenderMerchandisingRule).where(
                RecommenderMerchandisingRule.source_namespace == ns,
                RecommenderMerchandisingRule.public_id == rule_id,
            )
        )
        if rule is None:
            raise AppServiceError(404, "RULE_NOT_FOUND", "Không tìm thấy quy tắc gợi ý.")
        if payload.rule_type is not None:
            rule.rule_type = payload.rule_type
        if payload.status is not None:
            rule.status = payload.status
        if payload.reason_note is not None:
            rule.reason_note = payload.reason_note.strip() or None
        rule.updated_at = now
        session.commit()
        invalidate_catalog_cache(ns)
        prods = {
            int(p.id): p
            for p in session.scalars(
                select(Product).where(Product.id.in_((rule.anchor_product_id, rule.target_product_id)))
            ).all()
        }
        cats = {
            int(c.id): c.name
            for c in session.scalars(select(ProductCategory).where(ProductCategory.source_namespace == ns)).all()
        }
        return _serialize_admin_rec_rule(rule, prods, cats)


@commerce_admin_router.delete("/recommendations/rules/{rule_id}")
def admin_delete_storefront_rec_rule_endpoint(
    rule_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_chain)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    from app.modules.product_recommender.models import RecommenderMerchandisingRule

    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        rule = session.scalar(
            select(RecommenderMerchandisingRule).where(
                RecommenderMerchandisingRule.source_namespace == ns,
                RecommenderMerchandisingRule.public_id == rule_id,
            )
        )
        if rule is None:
            raise AppServiceError(404, "RULE_NOT_FOUND", "Không tìm thấy quy tắc gợi ý.")
        session.delete(rule)
        session.commit()
        invalidate_catalog_cache(ns)
        return {"deleted": True, "rule_id": rule_id}


@commerce_admin_router.get("/recommendations/preview")
def admin_preview_storefront_recommendations_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    product_ref: str = Query(min_length=1, max_length=140),
    location_id: str | None = Query(default=None, max_length=64),
    cross_sell_limit: int = Query(default=8, ge=1, le=12),
    similar_limit: int = Query(default=6, ge=1, le=12),
) -> dict[str, Any]:
    from app.modules.commerce.storefront_recommender import get_product_recommendations

    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        res = get_product_recommendations(
            session,
            settings=settings,
            slug_or_id=product_ref,
            location_id=location_id,
            cross_sell_limit=cross_sell_limit,
            similar_limit=similar_limit,
        )
        return res.model_dump(mode="json")


# --- Phase 3 Closed-Loop: Storefront Demand Signals & FEFO Expiry Markdowns ---
def _require_any_permission(*allowed: str):
    allowed_set = frozenset(allowed)

    def _dep(
        current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    ) -> AuthUserPublic:
        if not any(perm in current_user.permissions for perm in allowed_set):
            raise RolePermissionDeniedError()
        return current_user

    return _dep


_require_closed_loop_view = _require_any_permission("website_admin:view", "decisions:view")
_require_closed_loop_propose = _require_any_permission(
    "website_admin:manage_chain",
    "website_admin:manage_branch",
    "decisions:propose",
    "decisions:approve",
)
_require_closed_loop_approve = _require_any_permission("website_admin:manage_chain", "decisions:approve")


@commerce_admin_router.get("/demand-signals")
def admin_demand_signals_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_closed_loop_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=64),
    days: int = Query(default=30, ge=1, le=90),
) -> dict[str, Any]:
    from app.modules.commerce.closed_loop_service import get_admin_demand_signals

    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return get_admin_demand_signals(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            days=days,
        )


@commerce_admin_router.get("/expiry-markdowns")
def admin_list_expiry_markdowns_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_closed_loop_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=64),
    status_filter: str | None = Query(default=None, max_length=24),
) -> dict[str, Any]:
    from app.modules.commerce.closed_loop_service import list_admin_expiry_markdowns

    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return list_admin_expiry_markdowns(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            status_filter=status_filter,
        )


@commerce_admin_router.post("/expiry-markdowns/propose", status_code=status.HTTP_201_CREATED)
def admin_propose_expiry_markdowns_endpoint(
    payload: AdminExpiryMarkdownProposeRequest,
    request: Request,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_closed_loop_propose)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    from app.modules.commerce.closed_loop_service import propose_expiry_markdowns

    response.headers["Cache-Control"] = "private, no-store"
    client_ip = request.client.host if request.client else None
    with session_scope(settings) as session:
        res = propose_expiry_markdowns(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
            client_ip=client_ip,
        )
        session.commit()
        return res


@commerce_admin_router.post("/expiry-markdowns/{offer_id}/approve")
def admin_approve_expiry_markdown_endpoint(
    offer_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: AdminExpiryMarkdownApproveRequest,
    request: Request,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_closed_loop_approve)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    from app.modules.commerce.closed_loop_service import approve_expiry_markdown_offer

    response.headers["Cache-Control"] = "private, no-store"
    client_ip = request.client.host if request.client else None
    with session_scope(settings) as session:
        res = approve_expiry_markdown_offer(
            session,
            settings=settings,
            current_user=current_user,
            offer_public_id=offer_id,
            payload=payload,
            client_ip=client_ip,
        )
        session.commit()
        return res


@commerce_admin_router.post("/expiry-markdowns/{offer_id}/end")
def admin_end_expiry_markdown_endpoint(
    offer_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: AdminExpiryMarkdownEndRequest,
    request: Request,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_closed_loop_approve)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    from app.modules.commerce.closed_loop_service import end_expiry_markdown_offer

    response.headers["Cache-Control"] = "private, no-store"
    client_ip = request.client.host if request.client else None
    with session_scope(settings) as session:
        res = end_expiry_markdown_offer(
            session,
            settings=settings,
            current_user=current_user,
            offer_public_id=offer_id,
            payload=payload,
            client_ip=client_ip,
        )
        session.commit()
        return res


# ==============================================================================
# Admin Shop Voucher Issuance & Lifecycle Management (/api/v1/commerce/admin/vouchers)
# ==============================================================================

_MAX_VOUCHER_ICON_BYTES = 2 * 1024 * 1024


@commerce_admin_router.get("/vouchers")
def admin_list_vouchers_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_admin_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    q: str | None = Query(default=None, max_length=120),
    status_filter: str | None = Query(default="ALL", alias="status", max_length=24),
    page: int = Query(default=1, ge=1, le=500),
    page_size: int = Query(default=30, ge=1, le=100),
) -> dict[str, Any]:
    from app.modules.commerce.voucher_service import list_admin_vouchers

    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return list_admin_vouchers(
            session,
            settings=settings,
            current_user=current_user,
            q=q,
            status_filter=status_filter,
            page=page,
            page_size=page_size,
        )


@commerce_admin_router.post("/vouchers", status_code=status.HTTP_201_CREATED)
def admin_create_voucher_endpoint(
    payload: AdminVoucherCreateRequest,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_branch)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    from app.modules.commerce.voucher_service import create_admin_voucher

    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return create_admin_voucher(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@commerce_admin_router.post("/vouchers/icon-upload", status_code=status.HTTP_201_CREATED)
async def admin_upload_voucher_icon_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_branch)],
    settings: Annotated[Settings, Depends(get_settings)],
    file: UploadFile = File(...),
) -> dict[str, Any]:
    raw = await file.read(_MAX_VOUCHER_ICON_BYTES + 1)
    if not raw:
        raise AppServiceError(422, "EMPTY_IMAGE", "Vui lòng chọn tệp ảnh biểu tượng hợp lệ.")
    if len(raw) > _MAX_VOUCHER_ICON_BYTES:
        raise AppServiceError(413, "IMAGE_TOO_LARGE", "Ảnh biểu tượng voucher không được vượt quá 2 MB.")
    main_rel, _thumb_rel, mime_type, size_bytes, sha256_hex, width, height = store_validated_commerce_image(
        settings=settings, raw_bytes=raw, subdir="banners"
    )
    asset_name = Path(main_rel).name
    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        record_central_audit_event(
            session,
            source_namespace=ns,
            event_domain="OPERATIONS",
            event_action="COMMERCE_VOUCHER_ICON_UPLOAD",
            summary_vi=f"Tải ảnh biểu tượng voucher {asset_name} ({width}x{height}).",
            severity="INFO",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            target_type="VOUCHER_ICON",
            target_id=asset_name,
            outcome="SUCCEEDED",
        )
        session.commit()
    return {
        "asset_name": asset_name,
        "url": f"/api/v1/storefront/cms-media/{asset_name}",
        "storefront_url": f"/api/storefront/cms-media/{asset_name}",
        "mime_type": mime_type,
        "size_bytes": size_bytes,
        "sha256_hex": sha256_hex,
        "width": width,
        "height": height,
    }


@commerce_admin_router.patch("/vouchers/{coupon_id}")
def admin_update_voucher_endpoint(
    coupon_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: AdminVoucherUpdateRequest,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_branch)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    from app.modules.commerce.voucher_service import update_admin_voucher

    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return update_admin_voucher(
            session,
            settings=settings,
            current_user=current_user,
            coupon_public_id=coupon_id,
            payload=payload,
        )


@commerce_admin_router.post("/vouchers/{coupon_id}/status")
def admin_update_voucher_status_endpoint(
    coupon_id: Annotated[str, FastApiPath(pattern=_ID_PAT)],
    payload: AdminVoucherStatusRequest,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_manage_branch)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, Any]:
    from app.modules.commerce.voucher_service import update_admin_voucher_status

    response.headers["Cache-Control"] = "private, no-store"
    with session_scope(settings) as session:
        return update_admin_voucher_status(
            session,
            settings=settings,
            current_user=current_user,
            coupon_public_id=coupon_id,
            payload=payload,
        )
