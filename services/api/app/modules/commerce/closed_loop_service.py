"""Storefront <-> Retail Decision AI closed-loop service (Phase 3).

Connects three real-time retail feedback loops safely:
1. Expiry-Aware FEFO Clearance Markdowns:
   InventoryLot (near expiry) -> Admin/Decision Propose -> 1-Click Approve -> Branch-scoped MarketingCampaign
   (canonical PricingEngine, zero fake prices) -> Storefront /expiry-deals & /sale.
2. Missed Demand Sensors:
   - Public Back-in-Stock Alerts (deduplicated, rate-limited, zero raw IP stored)
   - Anonymous Zero-Result Search Miss Daily counters (zero PII, bot-filtered)
   -> Aggregated per branch scope into /commerce/admin/demand-signals & /decisions.
3. Closed-loop funnel & recommendation effectiveness analytics computed strictly from operational DB records.
"""

from __future__ import annotations

from collections import defaultdict, deque
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import re
import secrets
import threading
import time
from typing import Any

from sqlalchemy import desc, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.business_time import vietnam_date
from app.core.config import Settings
from app.core.errors import AppServiceError, LocationAccessDeniedError
from app.modules.audit.writer import record_central_audit_event
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.bundle_service import invalidate_bundle_cache
from app.modules.commerce.catalog_service import _hydrate_slice_photos
from app.modules.commerce.customer_auth import CustomerPrincipal
from app.modules.commerce.models import (
    CommerceBackInStockAlert,
    CommerceExpiryMarkdownOffer,
    CommerceFunnelEvent,
    CommerceOrder,
    CommerceOrderItem,
    CommerceProductProfile,
    CommerceSearchMissDaily,
    CommerceStoreConfig,
)
from app.modules.commerce.schemas import (
    AdminExpiryMarkdownApproveRequest,
    AdminExpiryMarkdownEndRequest,
    AdminExpiryMarkdownProposeRequest,
    BackInStockAlertCreateRequest,
    BackInStockAlertResponse,
    PublicExpiryDealItem,
    PublicExpiryDealsResponse,
    PublicProductCard,
)
from app.modules.commerce.search_utils import invalidate_catalog_cache, normalize_vi
from app.modules.commerce.storefront_recommender import (
    _load_published_catalog_cards,
    invalidate_storefront_recommendation_cache,
)
from app.modules.inventory.lot_models import InventoryLot
from app.modules.inventory.models import StockBalance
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
from app.modules.products.models import Product, ProductCategory
from app.modules.products.pricing import ONLINE_CHANNEL, load_price_book
from app.modules.sales.profiles import resolve_sales_source_profile

_BOT_UA_RE = re.compile(
    r"(?:bot|crawler|spider|headless|lighthouse|pingdom|uptime|curl|wget|python-requests|scrapy)",
    re.IGNORECASE,
)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_LONG_DIGITS_RE = re.compile(r"\d{7,}")

_RATE_LOCK = threading.Lock()
_RATE_BUCKETS: dict[tuple[str, str], deque[float]] = defaultdict(deque)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def reset_closed_loop_rate_limits() -> None:
    """Test helper to reset in-memory rate-limit buckets cleanly."""
    with _RATE_LOCK:
        _RATE_BUCKETS.clear()


def check_public_rate_limit(
    *,
    bucket: str,
    subject_key: str,
    max_requests: int,
    window_seconds: float,
    error_message_vi: str,
) -> None:
    """Thread-safe sliding-window in-memory rate limiter for public Storefront APIs."""
    now_mono = time.monotonic()
    cutoff = now_mono - window_seconds
    hashed = _hash_key(f"{bucket}|{subject_key}")
    with _RATE_LOCK:
        q = _RATE_BUCKETS[(bucket, hashed)]
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= max_requests:
            raise AppServiceError(429, "RATE_LIMITED", error_message_vi)
        q.append(now_mono)
        # Bound memory footprint on long-running processes
        if len(_RATE_BUCKETS) > 10_000:
            stale = [k for k, v in _RATE_BUCKETS.items() if not v or v[-1] < cutoff]
            for k in stale[:2_000]:
                _RATE_BUCKETS.pop(k, None)


def _assert_loc_db_permitted(scope: Any, location_db_id: int) -> None:
    if scope.enforced and not scope.has_all_access:
        if location_db_id not in scope.allowed_location_ids:
            raise LocationAccessDeniedError("Bạn không có quyền thao tác trên chi nhánh này.")


def _round_vnd(value: Decimal) -> Decimal:
    return value.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _recommended_expiry_discount_pct(days_until_expiry: int) -> Decimal:
    if days_until_expiry <= 7:
        return Decimal("40.00")
    if days_until_expiry <= 15:
        return Decimal("30.00")
    if days_until_expiry <= 30:
        return Decimal("20.00")
    return Decimal("15.00")


def _sanitize_search_query(raw_q: str | None) -> tuple[str, str] | None:
    """Strip PII-like patterns (emails, phone/ID digit runs) and return `(normalized, clean_sample)` or None."""
    if not raw_q:
        return None
    cleaned = _EMAIL_RE.sub(" ", raw_q)
    cleaned = _LONG_DIGITS_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    norm = normalize_vi(cleaned)
    if len(norm) < 2 or len(norm) > 100:
        return None
    return norm[:120], cleaned[:120]


# ---------------------------------------------------------------------------
# 1. Anonymous Zero-Result Search Miss Recording (Zero PII / Zero Raw IP)
# ---------------------------------------------------------------------------
def record_search_miss_if_empty(
    session: Session,
    *,
    settings: Settings,
    raw_query: str | None,
    location_public_id: str | None,
    user_agent: str | None,
) -> bool:
    """Atomically increment daily anonymous zero-result search counter (skips bots & PII)."""
    if user_agent and _BOT_UA_RE.search(user_agent):
        return False
    parsed = _sanitize_search_query(raw_query)
    if parsed is None:
        return False
    q_norm, sample_text = parsed
    ns = resolve_sales_source_profile(settings).source_namespace
    loc_db_id: int | None = None
    if location_public_id and location_public_id.strip():
        loc_db_id = session.scalar(
            select(OrgLocation.id).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == location_public_id.strip(),
                OrgLocation.status == "ACTIVE",
                OrgLocation.is_system_unknown.is_(False),
            )
        )
    today_vn = vietnam_date(_now())
    now_ts = _now()
    try:
        with session.begin_nested():
            session.execute(
                text(
                    """
                    INSERT INTO commerce_search_miss_daily (
                        source_namespace, location_id, query_normalized, sample_query_text,
                        event_date, miss_count, updated_at
                    ) VALUES (
                        :ns, :loc_id, :q_norm, :sample_text,
                        :ev_date, 1, :now_ts
                    )
                    ON CONFLICT (source_namespace, COALESCE(location_id, 0), query_normalized, event_date)
                    DO UPDATE SET
                        miss_count = commerce_search_miss_daily.miss_count + 1,
                        sample_query_text = EXCLUDED.sample_query_text,
                        updated_at = EXCLUDED.updated_at
                    """
                ),
                {
                    "ns": ns,
                    "loc_id": loc_db_id,
                    "q_norm": q_norm,
                    "sample_text": sample_text,
                    "ev_date": today_vn,
                    "now_ts": now_ts,
                },
            )
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# 2. Public Back-in-Stock Demand Alerts (Rate-limited & Deduplicated)
# ---------------------------------------------------------------------------
def register_back_in_stock_alert(
    session: Session,
    *,
    settings: Settings,
    payload: BackInStockAlertCreateRequest,
    customer: CustomerPrincipal | None,
    client_ip: str,
) -> BackInStockAlertResponse:
    """Register shopper intent to be notified when an out-of-stock item is restocked at a branch."""
    subject = f"cust:{customer.id}" if customer else f"ip:{client_ip}"
    check_public_rate_limit(
        bucket="back_in_stock",
        subject_key=subject,
        max_requests=20,
        window_seconds=60.0,
        error_message_vi="Bạn thao tác quá nhanh. Vui lòng thử lại sau ít phút.",
    )

    if not payload.product_sku and not payload.product_id:
        raise AppServiceError(400, "PRODUCT_REQUIRED", "Vui lòng chọn sản phẩm cần theo dõi.")

    ns = resolve_sales_source_profile(settings).source_namespace

    prod_stmt = (
        select(Product)
        .join(
            CommerceProductProfile,
            (CommerceProductProfile.product_id == Product.id)
            & (CommerceProductProfile.source_namespace == ns),
        )
        .where(
            Product.source_namespace == ns,
            Product.status == "ACTIVE",
            CommerceProductProfile.is_published_online.is_(True),
        )
    )
    if payload.product_id:
        prod_stmt = prod_stmt.where(Product.public_id == payload.product_id.strip())
    else:
        prod_stmt = prod_stmt.where(Product.external_product_id == (payload.product_sku or "").strip())

    prod = session.scalar(prod_stmt)
    if prod is None:
        raise AppServiceError(404, "PRODUCT_NOT_FOUND", "Không tìm thấy sản phẩm đang mở bán.")

    loc = session.scalar(
        select(OrgLocation).where(
            OrgLocation.source_namespace == ns,
            OrgLocation.public_id == payload.location_id.strip(),
            OrgLocation.status == "ACTIVE",
            OrgLocation.is_system_unknown.is_(False),
            OrgLocation.location_type == "STORE",
        )
    )
    if loc is None:
        raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy cơ sở bán hàng hợp lệ.")

    cfg = session.scalar(
        select(CommerceStoreConfig).where(
            CommerceStoreConfig.source_namespace == ns,
            CommerceStoreConfig.location_id == loc.id,
        )
    )
    if cfg is not None and not cfg.is_online_enabled:
        raise AppServiceError(404, "LOCATION_NOT_FOUND", "Cơ sở này hiện chưa mở kênh trực tuyến.")

    if customer is not None:
        session_hash = _hash_key(f"cust|{ns}|{customer.id}")
        existing = session.scalar(
            select(CommerceBackInStockAlert).where(
                CommerceBackInStockAlert.source_namespace == ns,
                CommerceBackInStockAlert.product_id == prod.id,
                CommerceBackInStockAlert.location_id == loc.id,
                CommerceBackInStockAlert.customer_account_id == customer.id,
                CommerceBackInStockAlert.status == "WAITING",
            )
        )
    else:
        raw_sess = (payload.session_key or "").strip() or f"anon:{client_ip}"
        session_hash = _hash_key(f"sess|{ns}|{raw_sess}")
        existing = session.scalar(
            select(CommerceBackInStockAlert).where(
                CommerceBackInStockAlert.source_namespace == ns,
                CommerceBackInStockAlert.product_id == prod.id,
                CommerceBackInStockAlert.location_id == loc.id,
                CommerceBackInStockAlert.customer_account_id.is_(None),
                CommerceBackInStockAlert.session_hash == session_hash,
                CommerceBackInStockAlert.status == "WAITING",
            )
        )

    if existing is not None:
        return BackInStockAlertResponse(
            alert_id=existing.public_id,
            status="WAITING",
            already_registered=True,
            product_name=prod.product_name,
            location_name=loc.location_name,
            message_vi=f"Bạn đã đăng ký nhận thông báo khi {prod.product_name} có hàng tại {loc.location_name}.",
        )

    row = CommerceBackInStockAlert(
        public_id=_gen_id("bis"),
        source_namespace=ns,
        product_id=prod.id,
        location_id=loc.id,
        customer_account_id=customer.id if customer is not None else None,
        session_hash=session_hash,
        status="WAITING",
        created_at=_now(),
    )
    try:
        with session.begin_nested():
            session.add(row)
            session.flush()
    except IntegrityError:
        # Concurrent duplicate click -> look up winning row cleanly
        winner = session.scalar(
            select(CommerceBackInStockAlert).where(
                CommerceBackInStockAlert.source_namespace == ns,
                CommerceBackInStockAlert.product_id == prod.id,
                CommerceBackInStockAlert.location_id == loc.id,
                CommerceBackInStockAlert.status == "WAITING",
                (
                    CommerceBackInStockAlert.customer_account_id == customer.id
                    if customer is not None
                    else CommerceBackInStockAlert.session_hash == session_hash
                ),
            )
        )
        return BackInStockAlertResponse(
            alert_id=winner.public_id if winner else _gen_id("bis"),
            status="WAITING",
            already_registered=True,
            product_name=prod.product_name,
            location_name=loc.location_name,
            message_vi=f"Bạn đã đăng ký nhận thông báo khi {prod.product_name} có hàng tại {loc.location_name}.",
        )

    return BackInStockAlertResponse(
        alert_id=row.public_id,
        status="WAITING",
        already_registered=False,
        product_name=prod.product_name,
        location_name=loc.location_name,
        message_vi=f"Đã đăng ký nhận thông báo khi {prod.product_name} về hàng tại {loc.location_name}.",
    )


# ---------------------------------------------------------------------------
# 3. Public Expiry-Aware FEFO Deals (Storefront)
# ---------------------------------------------------------------------------
def list_public_expiry_deals(
    session: Session,
    *,
    settings: Settings,
    location_id: str | None = None,
    limit: int = 16,
) -> PublicExpiryDealsResponse:
    """List approved, active FEFO near-expiry clearance deals priced via the canonical PricingEngine."""
    ns = resolve_sales_source_profile(settings).source_namespace
    today_vn = vietnam_date(_now())

    selected_loc: OrgLocation | None = None
    if location_id and location_id.strip():
        selected_loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == location_id.strip(),
                OrgLocation.status == "ACTIVE",
                OrgLocation.is_system_unknown.is_(False),
                OrgLocation.location_type == "STORE",
            )
        )

    stmt = (
        select(CommerceExpiryMarkdownOffer, InventoryLot, OrgLocation, Product)
        .join(InventoryLot, InventoryLot.id == CommerceExpiryMarkdownOffer.lot_id)
        .join(OrgLocation, OrgLocation.id == CommerceExpiryMarkdownOffer.location_id)
        .join(Product, Product.id == CommerceExpiryMarkdownOffer.product_id)
        .where(
            CommerceExpiryMarkdownOffer.source_namespace == ns,
            CommerceExpiryMarkdownOffer.status == "ACTIVE",
            CommerceExpiryMarkdownOffer.expiry_date_snapshot >= today_vn,
            InventoryLot.status == "ACTIVE",
            InventoryLot.remaining_quantity > InventoryLot.quarantined_quantity,
            OrgLocation.status == "ACTIVE",
            Product.status == "ACTIVE",
        )
        .order_by(
            CommerceExpiryMarkdownOffer.expiry_date_snapshot.asc(),
            CommerceExpiryMarkdownOffer.discount_pct.desc(),
            CommerceExpiryMarkdownOffer.id.asc(),
        )
        .limit(max(1, min(limit, 40)))
    )
    if selected_loc is not None:
        stmt = stmt.where(CommerceExpiryMarkdownOffer.location_id == selected_loc.id)

    rows = list(session.execute(stmt).all())
    if not rows:
        return PublicExpiryDealsResponse(
            location_id=selected_loc.public_id if selected_loc else None,
            location_name=selected_loc.location_name if selected_loc else None,
            items=[],
        )

    # Hydrate canonical PublicProductCard per location so pricing & sellable stock are 100% live
    loc_public_ids = sorted({str(loc.public_id) for _, _, loc, _ in rows})
    entries_by_loc_prod: dict[tuple[str, str], tuple[Any, ...]] = {}
    for lpid in loc_public_ids:
        entries, _ = _load_published_catalog_cards(session, source_namespace=ns, location_id=lpid)
        for entry in entries:
            card = entry[0]
            entries_by_loc_prod[(lpid, card.product_id)] = entry

    matched: list[tuple[CommerceExpiryMarkdownOffer, InventoryLot, OrgLocation, tuple[Any, ...]]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for offer, lot, loc, prod in rows:
        key = (loc.public_id, prod.public_id)
        if key in seen_pairs:
            continue
        found_entry = entries_by_loc_prod.get(key)
        if found_entry is None:
            continue
        card = found_entry[0]
        # Ensure branch actually has sellable stock right now
        if not card.branch_is_listed or (card.branch_sellable_qty or 0) <= 0:
            continue
        seen_pairs.add(key)
        matched.append((offer, lot, loc, found_entry))

    if not matched:
        return PublicExpiryDealsResponse(
            location_id=selected_loc.public_id if selected_loc else None,
            location_name=selected_loc.location_name if selected_loc else None,
            items=[],
        )

    hydrated_cards = _hydrate_slice_photos(
        session,
        ns=ns,
        sliced_entries=[entry for _, _, _, entry in matched],
    )

    items: list[PublicExpiryDealItem] = []
    for (offer, lot, loc, _entry), card in zip(matched, hydrated_cards):
        days_left = max(0, (offer.expiry_date_snapshot - today_vn).days)
        lot_avail = max(0, int(lot.remaining_quantity) - int(lot.quarantined_quantity))
        items.append(
            PublicExpiryDealItem(
                offer_id=offer.public_id,
                lot_code=offer.lot_code_snapshot,
                expiry_date=offer.expiry_date_snapshot.isoformat(),
                expiry_date_display=offer.expiry_date_snapshot.strftime("%d/%m/%Y"),
                days_until_expiry=days_left,
                lot_remaining_qty=lot_avail,
                discount_pct=int(round(float(offer.discount_pct))),
                location_id=loc.public_id,
                location_name=loc.location_name,
                card=card,
            )
        )

    return PublicExpiryDealsResponse(
        location_id=selected_loc.public_id if selected_loc else None,
        location_name=selected_loc.location_name if selected_loc else None,
        items=items,
    )


# ---------------------------------------------------------------------------
# 4. Admin / Decision FEFO Expiry Markdown Lifecycle (RBAC + Branch Scope)
# ---------------------------------------------------------------------------
def _serialize_admin_expiry_offer(
    offer: CommerceExpiryMarkdownOffer,
    *,
    product: Product,
    location: OrgLocation,
    lot: InventoryLot | None,
    campaign: MarketingCampaign | None,
    today_vn: date,
) -> dict[str, Any]:
    days_left = (offer.expiry_date_snapshot - today_vn).days
    live_lot_qty = (
        max(0, int(lot.remaining_quantity) - int(lot.quarantined_quantity))
        if lot is not None
        else int(offer.remaining_qty_snapshot)
    )
    return {
        "offer_id": offer.public_id,
        "status": offer.status,
        "product_id": product.public_id,
        "sku": product.external_product_id,
        "product_name": product.product_name,
        "location_id": location.public_id,
        "location_code": location.location_code,
        "location_name": location.location_name,
        "lot_id": lot.public_id if lot is not None else None,
        "lot_code": offer.lot_code_snapshot,
        "expiry_date": offer.expiry_date_snapshot.isoformat(),
        "expiry_date_display": offer.expiry_date_snapshot.strftime("%d/%m/%Y"),
        "days_until_expiry": days_left,
        "remaining_qty": live_lot_qty,
        "discount_pct": float(offer.discount_pct),
        "original_price_vnd": int(offer.original_price_vnd),
        "markdown_price_vnd": int(offer.markdown_price_vnd),
        "estimated_salvage_vnd": int(offer.estimated_salvage_vnd),
        "campaign_id": campaign.public_id if campaign is not None else None,
        "campaign_code": campaign.campaign_code if campaign is not None else None,
        "campaign_status": campaign.status if campaign is not None else None,
        "note_vi": offer.note_vi,
        "approved_at": offer.approved_at.isoformat() if offer.approved_at else None,
        "created_at": offer.created_at.isoformat(),
    }


def list_admin_expiry_markdowns(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    status_filter: str | None = None,
) -> dict[str, Any]:
    """List FEFO near-expiry markdown offers + count of eligible unproposed lots within staff branch scope."""
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    today_vn = vietnam_date(_now())

    target_loc_db_id: int | None = None
    if location_id and location_id.strip():
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == location_id.strip(),
            )
        )
        if loc is None:
            raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy chi nhánh.")
        _assert_loc_db_permitted(scope, int(loc.id))
        target_loc_db_id = int(loc.id)

    stmt = (
        select(CommerceExpiryMarkdownOffer, Product, OrgLocation, InventoryLot, MarketingCampaign)
        .join(Product, Product.id == CommerceExpiryMarkdownOffer.product_id)
        .join(OrgLocation, OrgLocation.id == CommerceExpiryMarkdownOffer.location_id)
        .outerjoin(InventoryLot, InventoryLot.id == CommerceExpiryMarkdownOffer.lot_id)
        .outerjoin(MarketingCampaign, MarketingCampaign.id == CommerceExpiryMarkdownOffer.campaign_id)
        .where(CommerceExpiryMarkdownOffer.source_namespace == ns)
        .order_by(
            CommerceExpiryMarkdownOffer.status.asc(),
            CommerceExpiryMarkdownOffer.expiry_date_snapshot.asc(),
            CommerceExpiryMarkdownOffer.id.desc(),
        )
    )
    if scope.enforced and not scope.has_all_access:
        if not scope.allowed_location_ids:
            return {
                "items": [],
                "summary": {
                    "proposed_count": 0,
                    "active_count": 0,
                    "eligible_unproposed_lots": 0,
                    "total_estimated_salvage_vnd": 0,
                },
            }
        stmt = stmt.where(CommerceExpiryMarkdownOffer.location_id.in_(scope.allowed_location_ids))
    if target_loc_db_id is not None:
        stmt = stmt.where(CommerceExpiryMarkdownOffer.location_id == target_loc_db_id)
    if status_filter and status_filter.strip():
        stmt = stmt.where(CommerceExpiryMarkdownOffer.status == status_filter.strip().upper())

    rows = list(session.execute(stmt).all())
    items = [
        _serialize_admin_expiry_offer(
            offer,
            product=prod,
            location=loc,
            lot=lot,
            campaign=camp,
            today_vn=today_vn,
        )
        for offer, prod, loc, lot, camp in rows
    ]

    # Count eligible near-expiry lots (1..30 days) not yet having an open offer
    open_lot_subq = (
        select(CommerceExpiryMarkdownOffer.lot_id)
        .where(
            CommerceExpiryMarkdownOffer.source_namespace == ns,
            CommerceExpiryMarkdownOffer.status.in_(("PROPOSED", "APPROVED", "ACTIVE")),
        )
        .scalar_subquery()
    )
    elig_stmt = (
        select(func.count(InventoryLot.id))
        .join(Product, Product.id == InventoryLot.product_id)
        .join(
            CommerceProductProfile,
            (CommerceProductProfile.product_id == Product.id)
            & (CommerceProductProfile.source_namespace == ns),
        )
        .where(
            InventoryLot.source_namespace == ns,
            InventoryLot.status == "ACTIVE",
            InventoryLot.remaining_quantity > InventoryLot.quarantined_quantity,
            InventoryLot.expiry_date.is_not(None),
            InventoryLot.expiry_date >= today_vn + timedelta(days=1),
            InventoryLot.expiry_date <= today_vn + timedelta(days=30),
            Product.status == "ACTIVE",
            CommerceProductProfile.is_published_online.is_(True),
            ~InventoryLot.id.in_(open_lot_subq),
        )
    )
    if scope.enforced and not scope.has_all_access:
        elig_stmt = elig_stmt.where(InventoryLot.location_id.in_(scope.allowed_location_ids))
    if target_loc_db_id is not None:
        elig_stmt = elig_stmt.where(InventoryLot.location_id == target_loc_db_id)
    eligible_unproposed = int(session.scalar(elig_stmt) or 0)

    proposed_count = sum(1 for it in items if it["status"] == "PROPOSED")
    active_count = sum(1 for it in items if it["status"] == "ACTIVE")
    total_salvage = sum(
        int(it["estimated_salvage_vnd"])
        for it in items
        if it["status"] in ("PROPOSED", "ACTIVE")
    )

    return {
        "items": items,
        "summary": {
            "proposed_count": proposed_count,
            "active_count": active_count,
            "eligible_unproposed_lots": eligible_unproposed,
            "total_estimated_salvage_vnd": total_salvage,
        },
    }


def propose_expiry_markdowns(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: AdminExpiryMarkdownProposeRequest,
    client_ip: str | None = None,
) -> dict[str, Any]:
    """Scan near-expiry InventoryLots (or one specific lot_id) and create PROPOSED clearance offers."""
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    today_vn = vietnam_date(_now())

    target_loc_db_id: int | None = None
    if payload.location_id and payload.location_id.strip():
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == payload.location_id.strip(),
            )
        )
        if loc is None:
            raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy chi nhánh.")
        _assert_loc_db_permitted(scope, int(loc.id))
        target_loc_db_id = int(loc.id)

    stmt = (
        select(InventoryLot, Product, OrgLocation)
        .join(Product, Product.id == InventoryLot.product_id)
        .join(OrgLocation, OrgLocation.id == InventoryLot.location_id)
        .join(
            CommerceProductProfile,
            (CommerceProductProfile.product_id == Product.id)
            & (CommerceProductProfile.source_namespace == ns),
        )
        .where(
            InventoryLot.source_namespace == ns,
            InventoryLot.status == "ACTIVE",
            InventoryLot.remaining_quantity > InventoryLot.quarantined_quantity,
            InventoryLot.expiry_date.is_not(None),
            Product.status == "ACTIVE",
            OrgLocation.status == "ACTIVE",
            CommerceProductProfile.is_published_online.is_(True),
        )
        .order_by(InventoryLot.expiry_date.asc(), InventoryLot.id.asc())
    )
    if payload.lot_id and payload.lot_id.strip():
        stmt = stmt.where(InventoryLot.public_id == payload.lot_id.strip())
    else:
        stmt = stmt.where(
            InventoryLot.expiry_date >= today_vn + timedelta(days=payload.min_days_to_expiry),
            InventoryLot.expiry_date <= today_vn + timedelta(days=payload.max_days_to_expiry),
        )

    if scope.enforced and not scope.has_all_access:
        if not scope.allowed_location_ids:
            return {"created_count": 0, "skipped_existing_count": 0, "items": []}
        stmt = stmt.where(InventoryLot.location_id.in_(scope.allowed_location_ids))
    if target_loc_db_id is not None:
        stmt = stmt.where(InventoryLot.location_id == target_loc_db_id)

    lot_rows = list(session.execute(stmt).all())
    if payload.lot_id and not lot_rows:
        raise AppServiceError(
            404,
            "LOT_NOT_FOUND",
            "Không tìm thấy lô hàng đang hoạt động hoặc thuộc phạm vi chi nhánh được phép.",
        )

    prod_ids = sorted({int(prod.id) for _, prod, _ in lot_rows})
    book = load_price_book(session, source_namespace=ns, product_ids=prod_ids) if prod_ids else None
    existing_open_lot_ids = set(
        session.scalars(
            select(CommerceExpiryMarkdownOffer.lot_id).where(
                CommerceExpiryMarkdownOffer.source_namespace == ns,
                CommerceExpiryMarkdownOffer.status.in_(("PROPOSED", "APPROVED", "ACTIVE")),
            )
        )
    )

    created_items: list[dict[str, Any]] = []
    skipped = 0
    now_ts = _now()

    for lot, prod, loc in lot_rows:
        _assert_loc_db_permitted(scope, int(loc.id))
        if int(lot.id) in existing_open_lot_ids:
            skipped += 1
            continue
        assert lot.expiry_date is not None
        if lot.expiry_date < today_vn:
            continue
        days_left = max(0, (lot.expiry_date - today_vn).days)
        pct = payload.discount_pct if payload.discount_pct is not None else _recommended_expiry_discount_pct(days_left)
        pct = pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        base_price_dec: Decimal | None = None
        if book is not None:
            resolved = book.resolve(prod, None, location_db_id=int(loc.id), channel=ONLINE_CHANNEL)
            if resolved.amount is not None:
                base_price_dec = Decimal(str(resolved.amount))
        if base_price_dec is None or base_price_dec <= 0:
            base_price_dec = Decimal(str(prod.selling_price or 0))
        if base_price_dec <= 0:
            continue

        orig_vnd = _round_vnd(base_price_dec)
        md_vnd = _round_vnd(orig_vnd * (Decimal("100") - pct) / Decimal("100"))
        avail_qty = max(0, int(lot.remaining_quantity) - int(lot.quarantined_quantity))
        salvage_vnd = _round_vnd(md_vnd * Decimal(avail_qty))

        offer = CommerceExpiryMarkdownOffer(
            public_id=_gen_id("expmd"),
            source_namespace=ns,
            product_id=prod.id,
            location_id=loc.id,
            lot_id=lot.id,
            campaign_id=None,
            lot_code_snapshot=lot.lot_code,
            expiry_date_snapshot=lot.expiry_date,
            remaining_qty_snapshot=avail_qty,
            discount_pct=pct,
            original_price_vnd=orig_vnd,
            markdown_price_vnd=md_vnd,
            estimated_salvage_vnd=salvage_vnd,
            status="PROPOSED",
            proposed_by_user_id=current_user.id,
            note_vi=(payload.note_vi or "").strip()[:300]
            or f"Lô {lot.lot_code} còn {days_left} ngày tới hạn — đề xuất xả lô FEFO -{int(pct)}%.",
            created_at=now_ts,
            updated_at=now_ts,
        )
        session.add(offer)
        session.flush()
        created_items.append(
            _serialize_admin_expiry_offer(
                offer,
                product=prod,
                location=loc,
                lot=lot,
                campaign=None,
                today_vn=today_vn,
            )
        )

    if created_items:
        record_central_audit_event(
            session,
            source_namespace=ns,
            event_domain="APPROVAL",
            event_action="EXPIRY_MARKDOWN_PROPOSE",
            summary_vi=f"Tạo {len(created_items)} đề xuất xả lô cận hạn FEFO.",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            location_id=target_loc_db_id,
            target_type="EXPIRY_MARKDOWN_BATCH",
            target_id=created_items[0]["offer_id"],
            client_ip=client_ip,
            details={"created_count": len(created_items), "skipped_existing_count": skipped},
        )

    return {
        "created_count": len(created_items),
        "skipped_existing_count": skipped,
        "items": created_items,
    }


def approve_expiry_markdown_offer(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    offer_public_id: str,
    payload: AdminExpiryMarkdownApproveRequest,
    client_ip: str | None = None,
) -> dict[str, Any]:
    """Approve a PROPOSED FEFO expiry markdown and publish a real branch-scoped MarketingCampaign."""
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    today_vn = vietnam_date(_now())

    offer = session.scalar(
        select(CommerceExpiryMarkdownOffer).where(
            CommerceExpiryMarkdownOffer.source_namespace == ns,
            CommerceExpiryMarkdownOffer.public_id == offer_public_id.strip(),
        )
    )
    if offer is None:
        raise AppServiceError(404, "EXPIRY_OFFER_NOT_FOUND", "Không tìm thấy đề xuất xả lô cận hạn.")
    _assert_loc_db_permitted(scope, int(offer.location_id))

    if offer.status not in ("PROPOSED", "APPROVED"):
        raise AppServiceError(
            409,
            "EXPIRY_OFFER_INVALID_STATUS",
            f"Đề xuất đang ở trạng thái {offer.status}, không thể duyệt xuất bản lại.",
        )

    lot = session.get(InventoryLot, int(offer.lot_id))
    prod = session.get(Product, int(offer.product_id))
    loc = session.get(OrgLocation, int(offer.location_id))
    if lot is None or prod is None or loc is None:
        raise AppServiceError(404, "EXPIRY_OFFER_TARGET_MISSING", "Thiếu thông tin lô hàng, sản phẩm hoặc chi nhánh.")
    if lot.status != "ACTIVE" or (int(lot.remaining_quantity) - int(lot.quarantined_quantity)) <= 0:
        raise AppServiceError(409, "LOT_NOT_SELLABLE", "Lô hàng này đã hết tồn khả dụng hoặc bị cách ly.")
    if offer.expiry_date_snapshot < today_vn:
        raise AppServiceError(409, "LOT_ALREADY_EXPIRED", "Lô hàng đã quá hạn sử dụng, không được phép mở bán.")

    pct = (
        payload.discount_pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if payload.discount_pct is not None
        else Decimal(str(offer.discount_pct)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    )
    orig_vnd = _round_vnd(Decimal(str(offer.original_price_vnd)))
    md_vnd = _round_vnd(orig_vnd * (Decimal("100") - pct) / Decimal("100"))
    avail_qty = max(0, int(lot.remaining_quantity) - int(lot.quarantined_quantity))
    salvage_vnd = _round_vnd(md_vnd * Decimal(avail_qty))

    now_ts = _now()
    camp_code = f"FEFO-{offer.public_id[-6:].upper()}-{secrets.token_hex(2).upper()}"
    camp = MarketingCampaign(
        public_id=_gen_id("mktcmp"),
        source_namespace=ns,
        campaign_code=camp_code[:64],
        campaign_name=f"Xả lô cận hạn · {prod.product_name[:90]} ({loc.location_code})"[:160],
        description=(
            f"Chiến dịch xả lô FEFO cho lô {offer.lot_code_snapshot} "
            f"(HSD {offer.expiry_date_snapshot.strftime('%d/%m/%Y')}) tại {loc.location_name}."
        )[:500],
        campaign_type="PERCENT_DISCOUNT",
        status="ACTIVE",
        start_date=today_vn,
        end_date=offer.expiry_date_snapshot,
        currency="VND",
        discount_value=pct,
        min_order_subtotal_vnd=Decimal("0"),
        conflict_policy="BEST_DISCOUNT_WINS",
        priority_rank=50,
        max_stack_discount_pct=Decimal("70.00"),
        location_scope_mode="SELECTED_LOCATIONS",
        target_scope_mode="PRODUCT",
        exposure_channel="ONLINE_STOREFRONT",
        delivery_execution_mode="NO_AUTO_CUSTOMER_DELIVERY",
        banner_badge_text=f"Lô cận hạn -{int(pct)}%"[:60],
        sale_banner_subtitle=(
            f"HSD {offer.expiry_date_snapshot.strftime('%d/%m/%Y')} · Ưu đãi minh bạch tại {loc.location_name}"
        )[:240],
        is_featured_sale=True,
        data_classification=profile.data_classification,
        created_by_user_id=current_user.id,
        created_at=now_ts,
        updated_at=now_ts,
    )
    session.add(camp)
    session.flush()

    session.add(
        MarketingCampaignLocation(
            campaign_id=camp.id,
            location_id=loc.id,
            created_at=now_ts,
        )
    )
    session.add(
        MarketingCampaignTarget(
            public_id=_gen_id("mkttgt"),
            campaign_id=camp.id,
            target_type="PRODUCT",
            product_id=prod.id,
            min_quantity=1,
            created_at=now_ts,
        )
    )

    offer.discount_pct = pct
    offer.remaining_qty_snapshot = avail_qty
    offer.markdown_price_vnd = md_vnd
    offer.estimated_salvage_vnd = salvage_vnd
    offer.campaign_id = camp.id
    offer.status = "ACTIVE"
    offer.approved_by_user_id = current_user.id
    offer.approved_at = now_ts
    if payload.note_vi and payload.note_vi.strip():
        offer.note_vi = payload.note_vi.strip()[:300]
    offer.updated_at = now_ts
    session.flush()

    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="APPROVAL",
        event_action="EXPIRY_MARKDOWN_APPROVE",
        summary_vi=(
            f"Duyệt xả lô FEFO {offer.lot_code_snapshot} ({prod.product_name}) -{int(pct)}% "
            f"tại {loc.location_name}, xuất bản chiến dịch {camp.campaign_code}."
        ),
        severity="WARNING",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        location_id=int(loc.id),
        target_type="EXPIRY_MARKDOWN_OFFER",
        target_id=offer.public_id,
        client_ip=client_ip,
        details={
            "offer_id": offer.public_id,
            "lot_code": offer.lot_code_snapshot,
            "expiry_date": offer.expiry_date_snapshot.isoformat(),
            "discount_pct": float(pct),
            "campaign_code": camp.campaign_code,
            "location_id": loc.public_id,
        },
    )

    invalidate_catalog_cache(ns)
    invalidate_bundle_cache(ns)
    invalidate_storefront_recommendation_cache(ns)

    return _serialize_admin_expiry_offer(
        offer,
        product=prod,
        location=loc,
        lot=lot,
        campaign=camp,
        today_vn=today_vn,
    )


def end_expiry_markdown_offer(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    offer_public_id: str,
    payload: AdminExpiryMarkdownEndRequest,
    client_ip: str | None = None,
) -> dict[str, Any]:
    """End an active/proposed FEFO markdown offer and stop its linked MarketingCampaign."""
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    today_vn = vietnam_date(_now())

    offer = session.scalar(
        select(CommerceExpiryMarkdownOffer).where(
            CommerceExpiryMarkdownOffer.source_namespace == ns,
            CommerceExpiryMarkdownOffer.public_id == offer_public_id.strip(),
        )
    )
    if offer is None:
        raise AppServiceError(404, "EXPIRY_OFFER_NOT_FOUND", "Không tìm thấy đề xuất xả lô cận hạn.")
    _assert_loc_db_permitted(scope, int(offer.location_id))

    camp = session.get(MarketingCampaign, int(offer.campaign_id)) if offer.campaign_id else None
    if camp is not None and camp.status in ("ACTIVE", "SCHEDULED", "DRAFT"):
        camp.status = "ENDED"
        camp.updated_at = _now()

    offer.status = "ENDED"
    if payload.reason and payload.reason.strip():
        offer.note_vi = payload.reason.strip()[:300]
    offer.updated_at = _now()
    session.flush()

    prod = session.get(Product, int(offer.product_id))
    loc = session.get(OrgLocation, int(offer.location_id))
    lot = session.get(InventoryLot, int(offer.lot_id))

    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="APPROVAL",
        event_action="EXPIRY_MARKDOWN_END",
        summary_vi=f"Kết thúc ưu đãi xả lô FEFO {offer.lot_code_snapshot}.",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        location_id=int(offer.location_id),
        target_type="EXPIRY_MARKDOWN_OFFER",
        target_id=offer.public_id,
        client_ip=client_ip,
        details={"reason": payload.reason or ""},
    )

    invalidate_catalog_cache(ns)
    invalidate_bundle_cache(ns)
    invalidate_storefront_recommendation_cache(ns)

    assert prod is not None and loc is not None
    return _serialize_admin_expiry_offer(
        offer,
        product=prod,
        location=loc,
        lot=lot,
        campaign=camp,
        today_vn=today_vn,
    )


# ---------------------------------------------------------------------------
# 5. Admin & Decisions Demand Signals + Funnel Effectiveness Analytics
# ---------------------------------------------------------------------------
def get_admin_demand_signals(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    days: int = 30,
) -> dict[str, Any]:
    """Aggregate Back-in-Stock waiting demand, anonymous Search Misses, and closed-loop funnel KPIs."""
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    today_vn = vietnam_date(_now())
    since_date = today_vn - timedelta(days=max(1, min(days, 90)))
    since_ts = _now() - timedelta(days=max(1, min(days, 90)))

    target_loc_db_id: int | None = None
    if location_id and location_id.strip():
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == location_id.strip(),
            )
        )
        if loc is None:
            raise AppServiceError(404, "LOCATION_NOT_FOUND", "Không tìm thấy chi nhánh.")
        _assert_loc_db_permitted(scope, int(loc.id))
        target_loc_db_id = int(loc.id)

    has_scope_restriction = bool(scope.enforced and not scope.has_all_access)
    allowed_ids = list(scope.allowed_location_ids) if has_scope_restriction else []
    if has_scope_restriction and not allowed_ids:
        return {
            "window_days": days,
            "back_in_stock_signals": [],
            "search_miss_signals": [],
            "funnel_touchpoints": [],
            "summary": {
                "total_waiting_alerts": 0,
                "distinct_oos_products": 0,
                "total_search_misses": 0,
                "distinct_missed_queries": 0,
                "proposed_expiry_offers": 0,
                "active_expiry_offers": 0,
                "expiry_estimated_salvage_vnd": 0,
                "online_orders_window": 0,
                "online_revenue_window_vnd": 0,
            },
        }

    # --- A. Back-in-Stock demand grouped by (product, location) ---
    bis_stmt = (
        select(
            CommerceBackInStockAlert.product_id,
            CommerceBackInStockAlert.location_id,
            func.count(CommerceBackInStockAlert.id).label("waiting_count"),
            func.max(CommerceBackInStockAlert.created_at).label("latest_at"),
        )
        .where(
            CommerceBackInStockAlert.source_namespace == ns,
            CommerceBackInStockAlert.status == "WAITING",
        )
        .group_by(CommerceBackInStockAlert.product_id, CommerceBackInStockAlert.location_id)
        .order_by(desc("waiting_count"), desc("latest_at"))
        .limit(20)
    )
    if has_scope_restriction:
        bis_stmt = bis_stmt.where(CommerceBackInStockAlert.location_id.in_(allowed_ids))
    if target_loc_db_id is not None:
        bis_stmt = bis_stmt.where(CommerceBackInStockAlert.location_id == target_loc_db_id)

    bis_rows = list(session.execute(bis_stmt).all())
    bis_prod_ids = sorted({int(r[0]) for r in bis_rows})
    bis_loc_ids = sorted({int(r[1]) for r in bis_rows})

    prods_by_id = {
        int(p.id): p
        for p in session.scalars(select(Product).where(Product.id.in_(bis_prod_ids)))
    } if bis_prod_ids else {}
    cats_by_id = {
        int(c.id): c.name
        for c in session.scalars(select(ProductCategory).where(ProductCategory.source_namespace == ns))
    }
    locs_by_id = {
        int(l.id): l
        for l in session.scalars(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.status == "ACTIVE",
                OrgLocation.is_system_unknown.is_(False),
            )
        )
    }

    # Check stock balances for demanded products across ALL active locations to find transfer donors
    stock_by_prod: dict[int, list[tuple[int, int]]] = defaultdict(list)
    if bis_prod_ids:
        for sb in session.scalars(
            select(StockBalance).where(
                StockBalance.source_namespace == ns,
                StockBalance.product_id.in_(bis_prod_ids),
            )
        ):
            avail = max(0, int(sb.on_hand_quantity) - int(sb.reserved_quantity))
            stock_by_prod[int(sb.product_id)].append((int(sb.location_id), avail))

    back_in_stock_signals: list[dict[str, Any]] = []
    for pid, lid, wait_cnt, latest_at in bis_rows:
        prod = prods_by_id.get(int(pid))
        loc = locs_by_id.get(int(lid))
        if prod is None or loc is None:
            continue
        branch_avail = 0
        best_donor: tuple[OrgLocation, int] | None = None
        for s_lid, s_avail in stock_by_prod.get(int(pid), []):
            if s_lid == int(lid):
                branch_avail = s_avail
                continue
            donor_loc = locs_by_id.get(s_lid)
            if donor_loc is None or s_avail <= 0:
                continue
            # Prefer WAREHOUSE first, then largest available quantity
            donor_rank = (1 if donor_loc.location_type == "WAREHOUSE" else 0, s_avail)
            if best_donor is None:
                best_donor = (donor_loc, s_avail)
            else:
                cur_rank = (1 if best_donor[0].location_type == "WAREHOUSE" else 0, best_donor[1])
                if donor_rank > cur_rank:
                    best_donor = (donor_loc, s_avail)

        if best_donor is not None:
            donor_loc, donor_qty = best_donor
            action_type = "TRANSFER"
            action_summary_vi = (
                f"{int(wait_cnt)} khách tại {loc.location_name} đang chờ {prod.product_name} — "
                f"{donor_loc.location_name} còn {donor_qty} đơn vị → Đề xuất lập phiếu điều chuyển."
            )
            action_href = f"/inventory?tab=transfers"
        else:
            action_type = "RESTOCK_PO"
            action_summary_vi = (
                f"{int(wait_cnt)} khách tại {loc.location_name} đang chờ {prod.product_name} — "
                "Toàn chuỗi sắp cạn tồn → Đề xuất tạo đơn nhập hàng."
            )
            action_href = f"/inventory?tab=purchase-orders"

        back_in_stock_signals.append(
            {
                "product_id": prod.public_id,
                "sku": prod.external_product_id,
                "product_name": prod.product_name,
                "category_name": cats_by_id.get(int(prod.category_id)) if prod.category_id else None,
                "location_id": loc.public_id,
                "location_code": loc.location_code,
                "location_name": loc.location_name,
                "waiting_customers": int(wait_cnt),
                "branch_available_qty": branch_avail,
                "donor_location_id": best_donor[0].public_id if best_donor else None,
                "donor_location_name": best_donor[0].location_name if best_donor else None,
                "donor_available_qty": best_donor[1] if best_donor else 0,
                "recommended_action": action_type,
                "action_summary_vi": action_summary_vi,
                "action_href": action_href,
                "latest_request_at": latest_at.isoformat() if latest_at else None,
            }
        )

    # --- B. Anonymous Search Miss Top Queries ---
    sm_stmt = (
        select(
            CommerceSearchMissDaily.query_normalized,
            func.max(CommerceSearchMissDaily.sample_query_text).label("sample_text"),
            func.sum(CommerceSearchMissDaily.miss_count).label("total_misses"),
            func.max(CommerceSearchMissDaily.event_date).label("last_seen_date"),
        )
        .where(
            CommerceSearchMissDaily.source_namespace == ns,
            CommerceSearchMissDaily.event_date >= since_date,
        )
        .group_by(CommerceSearchMissDaily.query_normalized)
        .order_by(desc("total_misses"), desc("last_seen_date"))
        .limit(15)
    )
    if target_loc_db_id is not None:
        sm_stmt = sm_stmt.where(CommerceSearchMissDaily.location_id == target_loc_db_id)
    elif has_scope_restriction:
        sm_stmt = sm_stmt.where(CommerceSearchMissDaily.location_id.in_(allowed_ids))

    search_miss_signals = [
        {
            "query_normalized": str(r[0]),
            "query_display": str(r[1]),
            "miss_count": int(r[2] or 0),
            "last_seen_date": r[3].isoformat() if r[3] else None,
        }
        for r in session.execute(sm_stmt).all()
    ]

    # --- C. Real Storefront Funnel & Closed-Loop Effectiveness (for Recharts) ---
    funnel_stmt = (
        select(
            CommerceFunnelEvent.event_type,
            func.count(CommerceFunnelEvent.id),
        )
        .where(
            CommerceFunnelEvent.source_namespace == ns,
            CommerceFunnelEvent.is_bot_filtered.is_(False),
            CommerceFunnelEvent.created_at >= since_ts,
        )
        .group_by(CommerceFunnelEvent.event_type)
    )
    if target_loc_db_id is not None:
        funnel_stmt = funnel_stmt.where(CommerceFunnelEvent.location_id == target_loc_db_id)
    elif has_scope_restriction:
        funnel_stmt = funnel_stmt.where(CommerceFunnelEvent.location_id.in_(allowed_ids))

    funnel_map = {str(et): int(cnt) for et, cnt in session.execute(funnel_stmt).all()}
    funnel_stages = [
        ("PRODUCT_VIEW", "Xem sản phẩm"),
        ("ADD_TO_CART", "Thêm vào giỏ"),
        ("CHECKOUT_START", "Mở thanh toán"),
        ("ORDER_PAID", "Đơn hoàn tất"),
    ]
    funnel_touchpoints = [
        {"stage": code, "label_vi": label, "events": funnel_map.get(code, 0)}
        for code, label in funnel_stages
    ]

    # Expiry offers summary within scope
    exp_stmt = (
        select(
            CommerceExpiryMarkdownOffer.status,
            func.count(CommerceExpiryMarkdownOffer.id),
            func.coalesce(func.sum(CommerceExpiryMarkdownOffer.estimated_salvage_vnd), 0),
        )
        .where(CommerceExpiryMarkdownOffer.source_namespace == ns)
        .group_by(CommerceExpiryMarkdownOffer.status)
    )
    if target_loc_db_id is not None:
        exp_stmt = exp_stmt.where(CommerceExpiryMarkdownOffer.location_id == target_loc_db_id)
    elif has_scope_restriction:
        exp_stmt = exp_stmt.where(CommerceExpiryMarkdownOffer.location_id.in_(allowed_ids))

    exp_counts: dict[str, int] = {}
    exp_salvage = 0
    for st, cnt, salv in session.execute(exp_stmt).all():
        exp_counts[str(st)] = int(cnt)
        if str(st) in ("PROPOSED", "ACTIVE"):
            exp_salvage += int(salv or 0)

    # Real online orders window KPI
    ord_stmt = (
        select(
            func.count(CommerceOrder.id),
            func.coalesce(func.sum(CommerceOrder.total_payable_vnd), 0),
        )
        .where(
            CommerceOrder.source_namespace == ns,
            CommerceOrder.order_status.in_(("PAID", "CONFIRMED", "COMPLETED")),
            CommerceOrder.created_at >= since_ts,
        )
    )
    if target_loc_db_id is not None:
        ord_stmt = ord_stmt.where(CommerceOrder.fulfilling_location_id == target_loc_db_id)
    elif has_scope_restriction:
        ord_stmt = ord_stmt.where(CommerceOrder.fulfilling_location_id.in_(allowed_ids))
    ord_row = session.execute(ord_stmt).one()

    total_waiting_alerts = sum(int(x["waiting_customers"]) for x in back_in_stock_signals)
    total_search_misses = sum(int(x["miss_count"]) for x in search_miss_signals)

    return {
        "window_days": days,
        "back_in_stock_signals": back_in_stock_signals,
        "search_miss_signals": search_miss_signals,
        "funnel_touchpoints": funnel_touchpoints,
        "summary": {
            "total_waiting_alerts": total_waiting_alerts,
            "distinct_oos_products": len({x["product_id"] for x in back_in_stock_signals}),
            "total_search_misses": total_search_misses,
            "distinct_missed_queries": len(search_miss_signals),
            "proposed_expiry_offers": exp_counts.get("PROPOSED", 0),
            "active_expiry_offers": exp_counts.get("ACTIVE", 0),
            "expiry_estimated_salvage_vnd": exp_salvage,
            "online_orders_window": int(ord_row[0] or 0),
            "online_revenue_window_vnd": int(ord_row[1] or 0),
        },
    }
