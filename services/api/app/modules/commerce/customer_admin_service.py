"""Website Admin Customer Directory, Customer Detail/Orders, RBAC PII Masking & Behavior Analytics Service.

All statistics are real deterministic PostgreSQL aggregations (never hardcoded and never labeled AI).
Collected revenue counts strictly valid paid orders (excluding CANCELLED/UNPAID) net of refunded_amount_vnd.
"""

from __future__ import annotations

from collections import Counter, defaultdict
import csv
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import io
import re
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError
from app.modules.audit.writer import record_central_audit_event
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.models import (
    CommerceOrder,
    CommerceOrderItem,
    CommerceReturnRequest,
    StorefrontCustomerAccount,
    StorefrontCustomerAddress,
    StorefrontCustomerSession,
)
from app.modules.commerce.order_money import earned_vnd
from app.modules.cskh.models import CskhConversation
from app.modules.organization.access import resolve_user_location_scope_from_session
from app.modules.organization.models import OrgLocation
from app.modules.sales.profiles import resolve_sales_source_profile

VIETNAM_TZ = timezone(timedelta(hours=7))

EXCLUDED_REVENUE_ORDER_STATUSES = ("CANCELLED", "EXPIRED")
_KH_CODE_RE = re.compile(r"^kh-?0*(\d+)$", re.IGNORECASE)


def format_customer_code(customer_db_id: int) -> str:
    """Human-readable immutable customer code (KH0001, KH0002, ...)."""
    return f"KH{int(customer_db_id):04d}"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _round_vnd(val: Decimal) -> int:
    return int(val.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _can_view_full_pii(current_user: AuthUserPublic) -> bool:
    return bool(
        current_user.is_admin
        or "website_admin:manage_chain" in current_user.permissions
        or "cskh:manage_all" in current_user.permissions
    )


def _mask_email(email: str) -> str:
    if "@" not in email:
        return "***"
    local, domain = email.split("@", 1)
    if len(local) <= 2:
        masked_local = local[0] + "*" if local else "*"
    else:
        masked_local = local[:2] + "***" + local[-1]
    return f"{masked_local}@{domain}"


def _mask_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    s = phone.strip()
    if len(s) <= 4:
        return "****"
    return f"{s[:3]}****{s[-3:]}"


def _sanitize_csv_cell(val: Any) -> str:
    s = "" if val is None else str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def _order_net_revenue_vnd(order: CommerceOrder) -> Decimal:
    """Authoritative collected net revenue for one order (excludes unpaid/cancelled; strictly uses verified paid_amount_vnd minus refunds)."""
    if order.order_status in EXCLUDED_REVENUE_ORDER_STATUSES:
        return Decimal("0")
    return earned_vnd(order)


def _is_valid_revenue_order(order: CommerceOrder) -> bool:
    return (
        order.order_status not in EXCLUDED_REVENUE_ORDER_STATUSES
        and _order_net_revenue_vnd(order) > Decimal("0")
    )


def _classify_order_bucket(order: CommerceOrder) -> str:
    if _is_valid_revenue_order(order):
        return "PAID"
    if order.order_status in EXCLUDED_REVENUE_ORDER_STATUSES:
        return "CANCELLED"
    paid = Decimal(str(order.paid_amount_vnd or 0))
    refunded = Decimal(str(order.refunded_amount_vnd or 0))
    if order.payment_status == "REFUNDED" or (paid > 0 and refunded >= paid):
        return "REFUNDED"
    return "UNPAID"


def _matches_order_filter(order: CommerceOrder, return_order_ids: set[int], order_filter: str) -> bool:
    f = (order_filter or "ALL").upper()
    if f == "ALL":
        return True
    if f == "PLACED":
        return order.order_status in ("AWAITING_PAYMENT", "DRAFT_PREORDER", "AWAITING_CUSTOMER_ACCEPT")
    if f == "PROCESSING":
        return order.order_status == "CONFIRMED" and order.fulfillment_status in (
            "AWAITING_CONFIRMATION",
            "PREPARING",
            "WAITING_STOCK_TRANSFER",
            "WAITING_PREORDER_SUPPLY",
            "READY_FOR_PICKUP",
        )
    if f == "PAID":
        return _is_valid_revenue_order(order)
    if f == "DELIVERING":
        return order.fulfillment_status in ("PACKED_READY_TO_SHIP", "IN_DELIVERY")
    if f == "COMPLETED":
        return order.order_status == "COMPLETED"
    if f == "CANCELLED":
        return order.order_status in ("CANCELLED", "EXPIRED")
    if f == "RETURN_REQUESTED":
        return int(order.id) in return_order_ids or order.payment_status in ("PARTIALLY_REFUNDED", "REFUNDED")
    return True


def list_admin_customers(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    q: str | None = None,
    status: str | None = None,
    location_id: str | None = None,
    min_spent_vnd: int | None = None,
    min_orders: int | None = None,
    recent_days: int | None = None,
    sort_by: str = "spent_desc",
    page: int = 1,
    page_size: int = 25,
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    show_full_pii = _can_view_full_pii(current_user)

    # Resolve optional location filter & enforce branch RBAC
    filter_loc_db_id: int | None = None
    if location_id and location_id.strip():
        loc_row = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == location_id.strip(),
            )
        )
        if loc_row is None:
            raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy chi nhánh lọc.")
        if scope.enforced and not scope.has_all_access and int(loc_row.id) not in set(scope.allowed_location_ids):
            raise AppServiceError(403, "LOCATION_FORBIDDEN", "Bạn không có quyền xem khách hàng của chi nhánh này.")
        filter_loc_db_id = int(loc_row.id)

    loc_name_map = {
        int(l.id): (l.public_id, l.location_name)
        for l in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns))
    }

    # Load scoped orders for aggregate per-customer stats
    ord_stmt = select(CommerceOrder).where(CommerceOrder.source_namespace == ns)
    if scope.enforced and not scope.has_all_access:
        if not scope.allowed_location_ids:
            return {"items": [], "total": 0, "page": page, "page_size": page_size, "total_pages": 1, "pii_masked": not show_full_pii}
        ord_stmt = ord_stmt.where(CommerceOrder.fulfilling_location_id.in_(scope.allowed_location_ids))
    if filter_loc_db_id is not None:
        ord_stmt = ord_stmt.where(CommerceOrder.fulfilling_location_id == filter_loc_db_id)

    scoped_orders = list(session.scalars(ord_stmt).all())
    orders_by_cust: dict[int, list[CommerceOrder]] = defaultdict(list)
    for o in scoped_orders:
        orders_by_cust[int(o.customer_account_id)].append(o)

    cust_stmt = select(StorefrontCustomerAccount).where(StorefrontCustomerAccount.source_namespace == ns)
    if status and status != "ALL":
        cust_stmt = cust_stmt.where(StorefrontCustomerAccount.status == status)
    if q and q.strip():
        raw_q = q.strip()
        like = f"%{raw_q}%"
        search_conds = [
            StorefrontCustomerAccount.full_name.ilike(like),
            StorefrontCustomerAccount.email_normalized.ilike(like),
            func.coalesce(StorefrontCustomerAccount.phone_normalized, "").ilike(like),
            StorefrontCustomerAccount.public_id.ilike(like),
        ]
        m_kh = _KH_CODE_RE.match(raw_q)
        if m_kh:
            search_conds.append(StorefrontCustomerAccount.id == int(m_kh.group(1)))
        cust_stmt = cust_stmt.where(or_(*search_conds))

    all_customers = list(session.scalars(cust_stmt).all())

    # Branch managers ONLY see customers with orders in their permitted branches!
    if (scope.enforced and not scope.has_all_access) or filter_loc_db_id is not None:
        all_customers = [c for c in all_customers if int(c.id) in orders_by_cust]

    # Duplicate phone detection across namespace
    phone_counts = Counter(
        c.phone_normalized.strip() for c in all_customers if c.phone_normalized and c.phone_normalized.strip()
    )

    cutoff_dt = (_now() - timedelta(days=recent_days)) if (recent_days and recent_days > 0) else None

    rows: list[dict[str, Any]] = []
    for cust in all_customers:
        c_orders = orders_by_cust.get(int(cust.id), [])
        total_orders = len(c_orders)
        valid_orders = [o for o in c_orders if _is_valid_revenue_order(o)]
        paid_order_count = len(valid_orders)
        unpaid_count = sum(1 for o in c_orders if _classify_order_bucket(o) == "UNPAID")
        cancelled_count = sum(1 for o in c_orders if _classify_order_bucket(o) == "CANCELLED")
        refunded_count = sum(1 for o in c_orders if _classify_order_bucket(o) == "REFUNDED")
        total_spent = sum((_order_net_revenue_vnd(o) for o in valid_orders), Decimal("0"))
        total_spent_int = _round_vnd(total_spent)
        aov_int = _round_vnd(total_spent / Decimal(paid_order_count)) if paid_order_count > 0 else 0
        last_paid_order_at = max((o.created_at for o in valid_orders), default=None)
        last_order_at = max((o.created_at for o in c_orders), default=None)

        if min_spent_vnd is not None and total_spent_int < min_spent_vnd:
            continue
        if min_orders is not None and paid_order_count < min_orders:
            continue
        if cutoff_dt is not None:
            if last_paid_order_at is None:
                continue
            lo_utc = last_paid_order_at if last_paid_order_at.tzinfo else last_paid_order_at.replace(tzinfo=timezone.utc)
            if lo_utc < cutoff_dt:
                continue

        loc_counter = Counter(int(o.fulfilling_location_id) for o in valid_orders)
        primary_loc_id, primary_loc_name = (None, None)
        if loc_counter:
            top_lid = loc_counter.most_common(1)[0][0]
            primary_loc_id, primary_loc_name = loc_name_map.get(top_lid, (None, None))

        has_dup_phone = bool(
            cust.phone_normalized and phone_counts.get(cust.phone_normalized.strip(), 0) > 1
        )

        rows.append(
            {
                "customer_id": cust.public_id,
                "customer_code": format_customer_code(int(cust.id)),
                "full_name": cust.full_name,
                "email": cust.email_normalized if show_full_pii else _mask_email(cust.email_normalized),
                "phone": cust.phone_normalized if show_full_pii else _mask_phone(cust.phone_normalized),
                "status": cust.status,
                "created_at": cust.created_at.isoformat(),
                "last_login_at": cust.last_login_at.isoformat() if (show_full_pii and cust.last_login_at) else None,
                "total_orders": total_orders,
                "paid_orders": paid_order_count,
                "unpaid_orders": unpaid_count,
                "cancelled_orders": cancelled_count,
                "refunded_orders": refunded_count,
                "total_spent_vnd": total_spent_int,
                "aov_vnd": aov_int,
                "last_paid_order_at": last_paid_order_at.isoformat() if last_paid_order_at else None,
                "last_order_at": last_order_at.isoformat() if last_order_at else None,
                "primary_branch_id": primary_loc_id,
                "primary_branch_name": primary_loc_name,
                "has_duplicate_contact": has_dup_phone,
            }
        )

    if sort_by == "orders_desc":
        rows.sort(key=lambda r: (-r["paid_orders"], -r["total_spent_vnd"], -r["total_orders"], r["full_name"].lower()))
    elif sort_by == "recent_order_desc":
        rows.sort(key=lambda r: (r["last_paid_order_at"] or "", r["total_spent_vnd"]), reverse=True)
    elif sort_by == "created_desc":
        rows.sort(key=lambda r: r["created_at"], reverse=True)
    elif sort_by == "name_asc":
        rows.sort(key=lambda r: r["full_name"].lower())
    else:  # spent_desc
        rows.sort(key=lambda r: (-r["total_spent_vnd"], -r["paid_orders"], r["full_name"].lower()))

    total = len(rows)
    total_pages = max(1, (total + page_size - 1) // page_size)
    offset = (page - 1) * page_size
    return {
        "items": rows[offset : offset + page_size],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "pii_masked": not show_full_pii,
    }


def get_admin_customer_detail(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    customer_public_id: str,
    order_filter: str = "ALL",
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    show_full_pii = _can_view_full_pii(current_user)

    raw_ref = customer_public_id.strip()
    m_kh = _KH_CODE_RE.match(raw_ref)
    if m_kh:
        cust = session.scalar(
            select(StorefrontCustomerAccount).where(
                StorefrontCustomerAccount.source_namespace == ns,
                StorefrontCustomerAccount.id == int(m_kh.group(1)),
            )
        )
    else:
        cust = session.scalar(
            select(StorefrontCustomerAccount).where(
                StorefrontCustomerAccount.source_namespace == ns,
                StorefrontCustomerAccount.public_id == raw_ref,
            )
        )
    if cust is None:
        raise AppServiceError(404, "CUSTOMER_NOT_FOUND", "Không tìm thấy tài khoản khách hàng.")

    ord_stmt = (
        select(CommerceOrder)
        .where(
            CommerceOrder.source_namespace == ns,
            CommerceOrder.customer_account_id == cust.id,
        )
        .order_by(CommerceOrder.created_at.desc())
    )
    if scope.enforced and not scope.has_all_access:
        if not scope.allowed_location_ids:
            raise AppServiceError(403, "CUSTOMER_SCOPE_FORBIDDEN", "Bạn không có quyền xem khách hàng này.")
        ord_stmt = ord_stmt.where(CommerceOrder.fulfilling_location_id.in_(scope.allowed_location_ids))

    orders = list(session.scalars(ord_stmt).all())
    if scope.enforced and not scope.has_all_access and not orders:
        raise AppServiceError(
            403,
            "CUSTOMER_OUTSIDE_BRANCH_SCOPE",
            "Khách hàng này không có đơn hàng thuộc chi nhánh được phân quyền của bạn.",
        )

    loc_map = {
        int(l.id): l
        for l in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns))
    }

    order_ids = [int(o.id) for o in orders]
    items_by_order: dict[int, list[CommerceOrderItem]] = defaultdict(list)
    if order_ids:
        for oi in session.scalars(
            select(CommerceOrderItem)
            .where(CommerceOrderItem.order_id.in_(order_ids))
            .order_by(CommerceOrderItem.id.asc())
        ):
            items_by_order[int(oi.order_id)].append(oi)

    return_by_order: dict[int, list[str]] = defaultdict(list)
    if order_ids:
        for rr in session.scalars(
            select(CommerceReturnRequest).where(CommerceReturnRequest.order_id.in_(order_ids))
        ):
            return_by_order[int(rr.order_id)].append(rr.status)
    return_order_ids = set(return_by_order.keys())

    # Lifetime metrics
    valid_orders = [o for o in orders if _is_valid_revenue_order(o)]
    unpaid_orders_count = sum(1 for o in orders if _classify_order_bucket(o) == "UNPAID")
    cancelled_orders_count = sum(1 for o in orders if _classify_order_bucket(o) == "CANCELLED")
    refunded_orders_count = sum(1 for o in orders if _classify_order_bucket(o) == "REFUNDED")
    total_spent = sum((_order_net_revenue_vnd(o) for o in valid_orders), Decimal("0"))
    total_discount_used = sum((Decimal(str(o.discount_vnd or 0)) for o in valid_orders), Decimal("0"))
    aov = _round_vnd(total_spent / Decimal(len(valid_orders))) if valid_orders else 0
    last_order_at = max((o.created_at for o in valid_orders), default=None)

    # Purchased products & favorite categories (strictly from paid valid orders)
    prod_agg: dict[str, dict[str, Any]] = {}
    cat_agg: dict[str, dict[str, Any]] = {}
    branch_counter = Counter(int(o.fulfilling_location_id) for o in valid_orders)
    mode_counter = Counter(o.fulfillment_mode for o in valid_orders)

    for o in valid_orders:
        for oi in items_by_order.get(int(o.id), []):
            net_qty = max(0, int(oi.quantity) - int(oi.returned_quantity or 0))
            if net_qty <= 0:
                continue
            p_entry = prod_agg.setdefault(
                oi.sku_snapshot,
                {
                    "sku": oi.sku_snapshot,
                    "product_name": oi.product_name_snapshot,
                    "category": oi.category_snapshot,
                    "quantity_bought": 0,
                    "total_spent_vnd": 0,
                },
            )
            p_entry["quantity_bought"] += net_qty
            p_entry["total_spent_vnd"] += int(oi.line_net_vnd or 0)
            if oi.category_snapshot:
                c_entry = cat_agg.setdefault(
                    oi.category_snapshot,
                    {"category": oi.category_snapshot, "quantity_bought": 0, "total_spent_vnd": 0},
                )
                c_entry["quantity_bought"] += net_qty
                c_entry["total_spent_vnd"] += int(oi.line_net_vnd or 0)

    top_products = sorted(prod_agg.values(), key=lambda x: (-x["total_spent_vnd"], -x["quantity_bought"]))[:10]
    favorite_categories = sorted(cat_agg.values(), key=lambda x: (-x["total_spent_vnd"], -x["quantity_bought"]))[:6]

    # Saved addresses (only shown cleanly; mask phone if restricted)
    addresses = [
        {
            "address_id": a.public_id,
            "label": a.label,
            "recipient_name": a.recipient_name,
            "recipient_phone": a.recipient_phone if show_full_pii else _mask_phone(a.recipient_phone),
            "normalized_address": a.normalized_address
            or ", ".join(p for p in [a.street_address, a.ward_name, a.district_name, a.city_name] if p),
            "is_default": bool(a.is_default),
            "geo_verification_status": a.geo_verification_status,
        }
        for a in session.scalars(
            select(StorefrontCustomerAddress)
            .where(StorefrontCustomerAddress.customer_account_id == cust.id)
            .order_by(StorefrontCustomerAddress.is_default.desc(), StorefrontCustomerAddress.updated_at.desc())
        )
    ]

    # CSKH history strictly gated by cskh:use & branch scope!
    can_cskh = bool(current_user.is_admin or "cskh:use" in current_user.permissions)
    can_cskh_all = bool(
        (current_user.is_admin or "cskh:manage_all" in current_user.permissions)
        and getattr(current_user, "location_access_mode", "ALL_LOCATIONS") == "ALL_LOCATIONS"
    )
    cskh_threads: list[dict[str, Any]] = []
    if can_cskh:
        cskh_stmt = (
            select(CskhConversation)
            .where(
                CskhConversation.source_namespace == ns,
                CskhConversation.customer_account_id == cust.id,
            )
            .order_by(CskhConversation.last_message_at.desc())
            .limit(20)
        )
        if not can_cskh_all:
            if scope.allowed_location_ids:
                cskh_stmt = cskh_stmt.where(CskhConversation.location_id.in_(scope.allowed_location_ids))
            else:
                cskh_stmt = cskh_stmt.where(CskhConversation.id == -1)
        for conv in session.scalars(cskh_stmt):
            loc = loc_map.get(int(conv.location_id)) if conv.location_id else None
            cskh_threads.append(
                {
                    "conversation_id": conv.public_id,
                    "subject": conv.subject,
                    "ticket_status": conv.ticket_status,
                    "priority": conv.priority,
                    "location_name": loc.location_name if loc else "Hỗ trợ chung",
                    "last_message_preview": conv.last_message_preview,
                    "last_message_at": conv.last_message_at.isoformat(),
                }
            )

    filtered_orders = [o for o in orders if _matches_order_filter(o, return_order_ids, order_filter)]
    serialized_orders = []
    for o in filtered_orders:
        loc = loc_map.get(int(o.fulfilling_location_id))
        o_items = items_by_order.get(int(o.id), [])
        serialized_orders.append(
            {
                "order_id": o.public_id,
                "order_code": o.order_code,
                "created_at": o.created_at.isoformat(),
                "location_id": loc.public_id if loc else "",
                "location_name": loc.location_name if loc else "",
                "fulfillment_mode": o.fulfillment_mode,
                "order_status": o.order_status,
                "payment_status": o.payment_status,
                "fulfillment_status": o.fulfillment_status,
                "subtotal_vnd": int(o.subtotal_vnd or 0),
                "discount_vnd": int(o.discount_vnd or 0),
                "shipping_fee_vnd": int(o.shipping_fee_vnd or 0),
                "total_payable_vnd": int(o.total_payable_vnd or 0),
                "paid_amount_vnd": int(o.paid_amount_vnd or 0),
                "refunded_amount_vnd": int(o.refunded_amount_vnd or 0),
                "return_statuses": return_by_order.get(int(o.id), []),
                "items_count": sum(int(i.quantity) for i in o_items),
                "items_preview": [
                    {
                        "sku": i.sku_snapshot,
                        "product_name": i.product_name_snapshot,
                        "quantity": int(i.quantity),
                        "unit_price_vnd": int(i.unit_price_vnd),
                        "original_unit_price_vnd": int(i.original_unit_price_vnd)
                        if i.original_unit_price_vnd is not None
                        else int(i.unit_price_vnd),
                        "promo_discount_pct": float(i.promo_discount_pct or 0),
                        "line_net_vnd": int(i.line_net_vnd),
                    }
                    for i in o_items
                ],
            }
        )

    # Audit sensitive customer profile access
    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="DATA_PRIVACY",
        event_action="COMMERCE_CUSTOMER_PII_VIEWED",
        summary_vi=f"Xem chi tiết tài khoản khách hàng {cust.public_id}.",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="STOREFRONT_CUSTOMER",
        target_id=cust.public_id,
        outcome="SUCCEEDED",
        details={"pii_masked": not show_full_pii, "order_filter": order_filter},
    )
    session.commit()

    preferred_branches = [
        {
            "location_id": loc_map[lid].public_id if lid in loc_map else str(lid),
            "location_name": loc_map[lid].location_name if lid in loc_map else "",
            "order_count": cnt,
        }
        for lid, cnt in branch_counter.most_common(5)
    ]

    return {
        "customer": {
            "customer_id": cust.public_id,
            "customer_code": format_customer_code(int(cust.id)),
            "full_name": cust.full_name,
            "email": cust.email_normalized if show_full_pii else _mask_email(cust.email_normalized),
            "phone": cust.phone_normalized if show_full_pii else _mask_phone(cust.phone_normalized),
            "status": cust.status,
            "created_at": cust.created_at.isoformat(),
            "last_login_at": cust.last_login_at.isoformat() if (show_full_pii and cust.last_login_at) else None,
            "pii_masked": not show_full_pii,
        },
        "metrics": {
            "total_orders": len(orders),
            "valid_paid_orders": len(valid_orders),
            "unpaid_orders": unpaid_orders_count,
            "cancelled_orders": cancelled_orders_count,
            "refunded_orders": refunded_orders_count,
            "total_spent_vnd": _round_vnd(total_spent),
            "aov_vnd": aov,
            "total_discount_used_vnd": _round_vnd(total_discount_used),
            "last_order_at": last_order_at.isoformat() if last_order_at else None,
        },
        "addresses": addresses,
        "favorite_categories": favorite_categories,
        "top_products": top_products,
        "preferred_branches": preferred_branches,
        "fulfillment_modes": dict(mode_counter),
        "orders": serialized_orders,
        "cskh_conversations": cskh_threads,
        "can_view_cskh": can_cskh,
    }


def update_admin_customer_status(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    customer_public_id: str,
    target_status: str,
    reason: str,
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    raw_ref = customer_public_id.strip()
    m_kh = _KH_CODE_RE.match(raw_ref)
    if m_kh:
        cust = session.scalar(
            select(StorefrontCustomerAccount).where(
                StorefrontCustomerAccount.source_namespace == ns,
                StorefrontCustomerAccount.id == int(m_kh.group(1)),
            )
        )
    else:
        cust = session.scalar(
            select(StorefrontCustomerAccount).where(
                StorefrontCustomerAccount.source_namespace == ns,
                StorefrontCustomerAccount.public_id == raw_ref,
            )
        )
    if cust is None:
        raise AppServiceError(404, "CUSTOMER_NOT_FOUND", "Không tìm thấy tài khoản khách hàng.")
    if target_status not in ("ACTIVE", "SUSPENDED"):
        raise AppServiceError(422, "INVALID_STATUS", "Trạng thái tài khoản chỉ được là ACTIVE hoặc SUSPENDED.")

    now = _now()
    prev_status = cust.status
    cust.status = target_status
    cust.updated_at = now
    revoked_sessions = 0
    if target_status == "SUSPENDED":
        for ses in session.scalars(
            select(StorefrontCustomerSession).where(
                StorefrontCustomerSession.customer_account_id == cust.id,
                StorefrontCustomerSession.revoked_at.is_(None),
            )
        ):
            ses.revoked_at = now
            revoked_sessions += 1

    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="ACCESS_CONTROL",
        event_action="COMMERCE_CUSTOMER_STATUS_UPDATED",
        summary_vi=f"Cập nhật trạng thái khách hàng {cust.public_id}: {prev_status} -> {target_status}.",
        severity="WARNING",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="STOREFRONT_CUSTOMER",
        target_id=cust.public_id,
        outcome="SUCCEEDED",
        details={
            "from_status": prev_status,
            "to_status": target_status,
            "reason": reason,
            "revoked_sessions": revoked_sessions,
        },
    )
    session.commit()
    return {
        "customer_id": cust.public_id,
        "status": cust.status,
        "revoked_sessions": revoked_sessions,
    }


def export_admin_customers_csv(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    q: str | None = None,
    status: str | None = None,
    location_id: str | None = None,
) -> str:
    res = list_admin_customers(
        session,
        settings=settings,
        current_user=current_user,
        q=q,
        status=status,
        location_id=location_id,
        page=1,
        page_size=2000,
    )
    ns = resolve_sales_source_profile(settings).source_namespace
    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="DATA_PRIVACY",
        event_action="COMMERCE_CUSTOMERS_CSV_EXPORTED",
        summary_vi=f"Xuất danh sách {len(res['items'])} khách hàng ra CSV.",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="STOREFRONT_CUSTOMER_EXPORT",
        target_id=f"count:{len(res['items'])}",
        outcome="SUCCEEDED",
        details={"row_count": len(res["items"]), "pii_masked": res["pii_masked"]},
    )
    session.commit()

    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Mã khách hàng",
            "Họ tên",
            "Email",
            "Số điện thoại",
            "Trạng thái",
            "Đơn đã thanh toán",
            "Đơn chờ thanh toán",
            "Đơn đã hủy",
            "Đơn đã hoàn tiền",
            "Tổng chi tiêu thực thu (VND)",
            "Giá trị đơn trung bình (VND)",
            "Chi nhánh thường mua",
            "Ngày mua gần nhất",
            "Ngày đăng ký",
        ]
    )
    for row in res["items"]:
        writer.writerow(
            [
                _sanitize_csv_cell(row["customer_code"]),
                _sanitize_csv_cell(row["full_name"]),
                _sanitize_csv_cell(row["email"]),
                _sanitize_csv_cell(row["phone"] or ""),
                _sanitize_csv_cell("Hoạt động" if row["status"] == "ACTIVE" else "Tạm khóa"),
                row["paid_orders"],
                row["unpaid_orders"],
                row["cancelled_orders"],
                row["refunded_orders"],
                row["total_spent_vnd"],
                row["aov_vnd"],
                _sanitize_csv_cell(row["primary_branch_name"] or "Chưa mua hàng"),
                _sanitize_csv_cell(row["last_paid_order_at"] or ""),
                _sanitize_csv_cell(row["created_at"]),
            ]
        )
    return buf.getvalue()


def get_admin_customer_analytics(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    days: int = 90,
    location_id: str | None = None,
) -> dict[str, Any]:
    """Comprehensive deterministic customer behavior analytics (strictly non-hardcoded, non-AI descriptive stats)."""
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    show_full_pii = _can_view_full_pii(current_user)

    filter_loc_db_id: int | None = None
    if location_id and location_id.strip():
        loc_row = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == location_id.strip(),
            )
        )
        if loc_row is None:
            raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy chi nhánh lọc.")
        if scope.enforced and not scope.has_all_access and int(loc_row.id) not in set(scope.allowed_location_ids):
            raise AppServiceError(403, "LOCATION_FORBIDDEN", "Bạn không có quyền xem thống kê chi nhánh này.")
        filter_loc_db_id = int(loc_row.id)

    now = _now()
    period_start = now - timedelta(days=max(1, min(days, 730)))

    loc_map = {
        int(l.id): l
        for l in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns))
    }

    ord_stmt = select(CommerceOrder).where(CommerceOrder.source_namespace == ns)
    if scope.enforced and not scope.has_all_access:
        if not scope.allowed_location_ids:
            ord_stmt = ord_stmt.where(CommerceOrder.id == -1)
        else:
            ord_stmt = ord_stmt.where(CommerceOrder.fulfilling_location_id.in_(scope.allowed_location_ids))
    if filter_loc_db_id is not None:
        ord_stmt = ord_stmt.where(CommerceOrder.fulfilling_location_id == filter_loc_db_id)

    all_orders = list(session.scalars(ord_stmt).all())
    all_valid_orders = [o for o in all_orders if _is_valid_revenue_order(o)]
    period_orders = [
        o for o in all_valid_orders
        if (o.created_at if o.created_at.tzinfo else o.created_at.replace(tzinfo=timezone.utc)) >= period_start
    ]

    all_customers = list(
        session.scalars(
            select(StorefrontCustomerAccount).where(StorefrontCustomerAccount.source_namespace == ns)
        ).all()
    )
    if (scope.enforced and not scope.has_all_access) or filter_loc_db_id is not None:
        scoped_cust_ids = {int(o.customer_account_id) for o in all_orders}
        all_customers = [c for c in all_customers if int(c.id) in scoped_cust_ids]
    cust_map = {int(c.id): c for c in all_customers}

    # Group valid orders by customer (all time for lifetime repeat status + in period)
    valid_by_cust_all: dict[int, list[CommerceOrder]] = defaultdict(list)
    for o in all_valid_orders:
        valid_by_cust_all[int(o.customer_account_id)].append(o)

    valid_by_cust_period: dict[int, list[CommerceOrder]] = defaultdict(list)
    for o in period_orders:
        valid_by_cust_period[int(o.customer_account_id)].append(o)

    total_customers = len(all_customers)
    active_customers = sum(1 for c in all_customers if c.status == "ACTIVE")
    new_customers_in_period = sum(
        1
        for c in all_customers
        if (c.created_at if c.created_at.tzinfo else c.created_at.replace(tzinfo=timezone.utc)) >= period_start
    )

    buyers = [cid for cid, ords in valid_by_cust_period.items() if len(ords) >= 1]
    returning_buyers = [cid for cid, ords in valid_by_cust_all.items() if len(ords) >= 2 and cid in valid_by_cust_period]
    one_time_buyers = [cid for cid in buyers if len(valid_by_cust_all.get(cid, [])) == 1]

    gross_paid = sum((Decimal(str(o.paid_amount_vnd or 0)) for o in period_orders), Decimal("0"))
    period_all_orders = [
        o for o in all_orders
        if (o.created_at if o.created_at.tzinfo else o.created_at.replace(tzinfo=timezone.utc)) >= period_start
    ]
    unpaid_pending_in_period = sum(1 for o in period_all_orders if _classify_order_bucket(o) == "UNPAID")
    cancelled_in_period = sum(1 for o in period_all_orders if _classify_order_bucket(o) == "CANCELLED")
    refunded_in_period = sum(1 for o in period_all_orders if _classify_order_bucket(o) == "REFUNDED")
    total_refunded = sum((Decimal(str(o.refunded_amount_vnd or 0)) for o in period_all_orders), Decimal("0"))
    net_revenue = sum((_order_net_revenue_vnd(o) for o in period_orders), Decimal("0"))
    total_discount_used = sum((Decimal(str(o.discount_vnd or 0)) for o in period_orders), Decimal("0"))
    total_valid_orders = len(period_orders)

    aov_vnd = _round_vnd(net_revenue / Decimal(total_valid_orders)) if total_valid_orders > 0 else 0
    avg_freq = round(total_valid_orders / len(buyers), 2) if buyers else 0.0
    avg_orders_per_cust = round(total_valid_orders / total_customers, 2) if total_customers > 0 else 0.0
    repeat_rate_pct = round(len(returning_buyers) * 100.0 / len(buyers), 1) if buyers else 0.0
    one_time_rate_pct = round(len(one_time_buyers) * 100.0 / len(buyers), 1) if buyers else 0.0

    # Per-customer ranking rows
    ranking_pool: list[dict[str, Any]] = []
    for cid, ords in valid_by_cust_period.items():
        cust = cust_map.get(cid)
        if cust is None:
            continue
        spent = sum((_order_net_revenue_vnd(o) for o in ords), Decimal("0"))
        spent_int = _round_vnd(spent)
        cnt = len(ords)
        c_aov = _round_vnd(spent / Decimal(cnt)) if cnt > 0 else 0
        last_dt = max(o.created_at for o in ords)
        top_loc = Counter(int(o.fulfilling_location_id) for o in ords).most_common(1)[0][0]
        ranking_pool.append(
            {
                "customer_id": cust.public_id,
                "customer_code": format_customer_code(int(cust.id)),
                "full_name": cust.full_name,
                "email": cust.email_normalized if show_full_pii else _mask_email(cust.email_normalized),
                "total_spent_vnd": spent_int,
                "order_count": cnt,
                "aov_vnd": c_aov,
                "last_order_at": last_dt.isoformat(),
                "primary_branch_name": loc_map[top_loc].location_name if top_loc in loc_map else "",
            }
        )

    rankings = {
        "top_spenders": sorted(ranking_pool, key=lambda x: (-x["total_spent_vnd"], -x["order_count"]))[:10],
        "top_order_count": sorted(ranking_pool, key=lambda x: (-x["order_count"], -x["total_spent_vnd"]))[:10],
        "most_frequent": sorted(ranking_pool, key=lambda x: (-x["order_count"], x["last_order_at"]))[:10],
        "most_recent": sorted(ranking_pool, key=lambda x: x["last_order_at"], reverse=True)[:10],
        "highest_aov": sorted(ranking_pool, key=lambda x: (-x["aov_vnd"], -x["total_spent_vnd"]))[:10],
    }

    # Time series (daily if <= 45 days, else monthly)
    bucket_fmt = "%Y-%m-%d" if days <= 45 else "%Y-%m"
    new_by_bucket: dict[str, int] = defaultdict(int)
    for c in all_customers:
        cdt = c.created_at if c.created_at.tzinfo else c.created_at.replace(tzinfo=timezone.utc)
        if cdt >= period_start:
            new_by_bucket[cdt.astimezone(VIETNAM_TZ).strftime(bucket_fmt)] += 1

    first_valid_order_id_by_cust: dict[int, int] = {}
    for cid, ords in valid_by_cust_all.items():
        first_ord = min(ords, key=lambda x: (x.created_at, x.id))
        first_valid_order_id_by_cust[cid] = int(first_ord.id)

    returning_orders_bucket: dict[str, int] = defaultdict(int)
    revenue_by_bucket: dict[str, int] = defaultdict(int)
    for o in period_orders:
        odt = o.created_at if o.created_at.tzinfo else o.created_at.replace(tzinfo=timezone.utc)
        bkey = odt.astimezone(VIETNAM_TZ).strftime(bucket_fmt)
        revenue_by_bucket[bkey] += _round_vnd(_order_net_revenue_vnd(o))
        if int(o.id) != first_valid_order_id_by_cust.get(int(o.customer_account_id)):
            returning_orders_bucket[bkey] += 1

    all_buckets = sorted(set(new_by_bucket.keys()) | set(revenue_by_bucket.keys()) | set(returning_orders_bucket.keys()))
    customer_trend = [
        {
            "period": b,
            "new_customers": new_by_bucket.get(b, 0),
            "returning_orders": returning_orders_bucket.get(b, 0),
            "revenue_vnd": revenue_by_bucket.get(b, 0),
        }
        for b in all_buckets
    ]

    # Revenue by customer spending tier (rule-based descriptive bands)
    tier_stats = {
        "VIP (>= 2.000.000 đ)": {"tier": "VIP (>= 2.000.000 đ)", "customers": 0, "revenue_vnd": 0},
        "Thân thiết (500k - 2tr)": {"tier": "Thân thiết (500k - 2tr)", "customers": 0, "revenue_vnd": 0},
        "Phổ thông (< 500k)": {"tier": "Phổ thông (< 500k)", "customers": 0, "revenue_vnd": 0},
        "Chưa phát sinh đơn": {"tier": "Chưa phát sinh đơn", "customers": 0, "revenue_vnd": 0},
    }
    for cust in all_customers:
        ords = valid_by_cust_period.get(int(cust.id), [])
        spent_int = _round_vnd(sum((_order_net_revenue_vnd(o) for o in ords), Decimal("0")))
        if spent_int >= 2_000_000:
            key = "VIP (>= 2.000.000 đ)"
        elif spent_int >= 500_000:
            key = "Thân thiết (500k - 2tr)"
        elif spent_int > 0:
            key = "Phổ thông (< 500k)"
        else:
            key = "Chưa phát sinh đơn"
        tier_stats[key]["customers"] += 1
        tier_stats[key]["revenue_vnd"] += spent_int

    # Revenue by branch
    branch_rev: dict[int, dict[str, Any]] = {}
    for o in period_orders:
        lid = int(o.fulfilling_location_id)
        loc = loc_map.get(lid)
        entry = branch_rev.setdefault(
            lid,
            {
                "location_id": loc.public_id if loc else str(lid),
                "location_name": loc.location_name if loc else f"Chi nhánh #{lid}",
                "orders": 0,
                "customers": set(),
                "revenue_vnd": 0,
            },
        )
        entry["orders"] += 1
        entry["customers"].add(int(o.customer_account_id))
        entry["revenue_vnd"] += _round_vnd(_order_net_revenue_vnd(o))
    revenue_by_branch = [
        {
            "location_id": v["location_id"],
            "location_name": v["location_name"],
            "orders": v["orders"],
            "unique_customers": len(v["customers"]),
            "revenue_vnd": v["revenue_vnd"],
        }
        for v in sorted(branch_rev.values(), key=lambda x: -x["revenue_vnd"])
    ]

    # Order value distribution buckets
    ov_buckets = [
        {"label": "< 100k", "min": 0, "max": 99_999, "count": 0},
        {"label": "100k - 300k", "min": 100_000, "max": 299_999, "count": 0},
        {"label": "300k - 500k", "min": 300_000, "max": 499_999, "count": 0},
        {"label": "500k - 1tr", "min": 500_000, "max": 999_999, "count": 0},
        {"label": ">= 1tr", "min": 1_000_000, "max": 10**12, "count": 0},
    ]
    for o in period_orders:
        val = _round_vnd(_order_net_revenue_vnd(o))
        for b in ov_buckets:
            if b["min"] <= val <= b["max"]:
                b["count"] += 1
                break

    # Top products & top categories bought by customers (also sum item-level promo discounts!)
    period_ord_ids = [int(o.id) for o in period_orders]
    prod_map_agg: dict[str, dict[str, Any]] = {}
    cat_map_agg: dict[str, dict[str, Any]] = {}
    item_promo_discount_total = Decimal("0")
    orders_with_discount = sum(1 for o in period_orders if Decimal(str(o.discount_vnd or 0)) > 0)
    ord_cust_lookup = {int(o.id): int(o.customer_account_id) for o in period_orders}
    ord_has_item_promo: set[int] = set()

    if period_ord_ids:
        for oi in session.scalars(
            select(CommerceOrderItem).where(CommerceOrderItem.order_id.in_(period_ord_ids))
        ):
            net_qty = max(0, int(oi.quantity) - int(oi.returned_quantity or 0))
            if Decimal(str(oi.promo_discount_vnd or 0)) > 0:
                item_promo_discount_total += Decimal(str(oi.promo_discount_vnd))
                ord_has_item_promo.add(int(oi.order_id))
            if net_qty <= 0:
                continue
            cid = ord_cust_lookup.get(int(oi.order_id), 0)
            pe = prod_map_agg.setdefault(
                oi.sku_snapshot,
                {
                    "sku": oi.sku_snapshot,
                    "product_name": oi.product_name_snapshot,
                    "category": oi.category_snapshot,
                    "quantity_sold": 0,
                    "revenue_vnd": 0,
                    "unique_buyers": set(),
                },
            )
            pe["quantity_sold"] += net_qty
            pe["revenue_vnd"] += int(oi.line_net_vnd or 0)
            pe["unique_buyers"].add(cid)

            cname = oi.category_snapshot or "Khác"
            ce = cat_map_agg.setdefault(
                cname,
                {"category": cname, "quantity_sold": 0, "revenue_vnd": 0, "unique_buyers": set()},
            )
            ce["quantity_sold"] += net_qty
            ce["revenue_vnd"] += int(oi.line_net_vnd or 0)
            ce["unique_buyers"].add(cid)

    top_products = [
        {
            "sku": v["sku"],
            "product_name": v["product_name"],
            "category": v["category"],
            "quantity_sold": v["quantity_sold"],
            "revenue_vnd": v["revenue_vnd"],
            "unique_buyers": len(v["unique_buyers"]),
        }
        for v in sorted(prod_map_agg.values(), key=lambda x: (-x["revenue_vnd"], -x["quantity_sold"]))[:10]
    ]
    top_categories = [
        {
            "category": v["category"],
            "quantity_sold": v["quantity_sold"],
            "revenue_vnd": v["revenue_vnd"],
            "unique_buyers": len(v["unique_buyers"]),
        }
        for v in sorted(cat_map_agg.values(), key=lambda x: (-x["revenue_vnd"], -x["quantity_sold"]))[:10]
    ]

    total_combined_discount = _round_vnd(total_discount_used + item_promo_discount_total)
    discounted_orders_count = len(
        {int(o.id) for o in period_orders if Decimal(str(o.discount_vnd or 0)) > 0} | ord_has_item_promo
    )

    return {
        "as_of": now.isoformat(),
        "period_days": days,
        "revenue_definition_vi": (
            "Doanh thu thực thu chỉ tính trên đơn hàng đã thanh toán hợp lệ (không tính đơn đã hủy hoặc chưa thanh toán) "
            "và đã trừ số tiền hoàn trả. Toàn bộ chỉ số là thống kê mô tả trực tiếp từ dữ liệu đơn hàng thực tế."
        ),
        "kpis": {
            "total_customers": total_customers,
            "new_customers_in_period": new_customers_in_period,
            "active_customers": active_customers,
            "buyers_in_period": len(buyers),
            "returning_customers": len(returning_buyers),
            "total_revenue_vnd": _round_vnd(net_revenue),
            "gross_paid_vnd": _round_vnd(gross_paid),
            "total_refunded_vnd": _round_vnd(total_refunded),
            "aov_vnd": aov_vnd,
            "avg_purchase_frequency": avg_freq,
            "repeat_purchase_rate_pct": repeat_rate_pct,
            "one_time_buyer_rate_pct": one_time_rate_pct,
            "total_valid_orders": total_valid_orders,
            "unpaid_pending_orders_count": unpaid_pending_in_period,
            "cancelled_orders_count": cancelled_in_period,
            "refunded_orders_count": refunded_in_period,
            "avg_orders_per_customer": avg_orders_per_cust,
            "total_discount_used_vnd": total_combined_discount,
            "discounted_orders_count": discounted_orders_count,
        },
        "rankings": rankings,
        "charts": {
            "customer_trend": customer_trend,
            "revenue_by_tier": list(tier_stats.values()),
            "revenue_by_branch": revenue_by_branch,
            "order_value_distribution": [
                {"bucket": b["label"], "order_count": b["count"]} for b in ov_buckets
            ],
            "top_products": top_products,
            "top_categories": top_categories,
            "discount_summary": {
                "coupon_discount_vnd": _round_vnd(total_discount_used),
                "sale_promo_discount_vnd": _round_vnd(item_promo_discount_total),
                "total_discount_vnd": total_combined_discount,
                "discounted_orders_count": discounted_orders_count,
                "coupon_orders_count": orders_with_discount,
            },
        },
    }
