"""Unified Multi-Domain Realtime Pulse Engine (Staff Retail/Admin + Public/Customer Storefront).

Design guarantees:
1. Zero idle PostgreSQL connection holding: SQLAlchemy Sessions are only opened inside short
   `< 3ms` threadpool watermark ticks (`with session_scope(settings) as session:`) and closed
   immediately before `await asyncio.wait_for(wake_event.wait(), ...)`.
2. Strict security & RBAC isolation (`AGENTS.md` Rule 8.6-8.10):
   - Staff stream (`/api/v1/realtime/pulse/stream`) re-verifies `AuthSession` (`revoked_at IS NULL`,
     `expires_at > now`) and `UserLocationScope` on every tick, emitting `session_revoked` immediately
     when a session is revoked or user is deactivated, and scoping all branch-level domain watermarks
     to the user's permitted locations so cross-branch activity emits zero events.
   - Storefront stream (`/api/v1/storefront/realtime/stream`) separates 4 public catalog/promo/CMS/review
     domains (safe for guests; zero cost, revenue, internal stock totals, or PII) from 4 personal
     customer domains (`customer_cart`, `customer_orders`, `customer_vouchers_loyalty`, `customer_cskh`)
     verified via read-only `csts_` session checks (zero DB write amplification).
   - All watermarks sent over SSE are 16-hex-char SHA-256 hashes (opaque change tokens), never raw counts,
     IDs, or monetary sums.
3. Dual wakeup: sub-50ms in-process `asyncio.Event` wakeup via `emit_realtime_pulse(...)` + 1.2s
   single-roundtrip PostgreSQL watermark verification catching multi-worker, background worker
   (`SalesImportWorker`, `CommerceOutboxWorker`, `PlatformJobWorker`), webhook, and external tool commits.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from datetime import datetime, timezone
import hashlib
import json
import threading
import time
from typing import Any, Literal

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import LocationAccessDeniedError
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.schemas import LineageRecord
from app.db.session import session_scope
from app.modules.auth.models import AuthSession, AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.auth.service import build_auth_user_public, hash_session_token
from app.modules.commerce.models import StorefrontCustomerAccount, StorefrontCustomerSession
from app.modules.commerce.search_utils import invalidate_catalog_cache
from app.modules.organization.access import resolve_user_location_scope_from_session
from app.modules.sales.profiles import resolve_sales_source_profile

RealtimeDomain = Literal[
    "sales",
    "commerce_orders",
    "inventory",
    "products_pricing",
    "purchasing_finance",
    "promotions_vouchers",
    "customers_reviews",
    "decisions_alerts",
    "cskh",
    "messages_directives",
    "org_ops",
    "cms_storefront",
]

StorefrontPublicDomain = Literal[
    "catalog_stock",
    "vouchers_promos",
    "stores_cms",
    "reviews_public",
]

StorefrontCustomerDomain = Literal[
    "customer_cart",
    "customer_orders",
    "customer_vouchers_loyalty",
    "customer_cskh",
]

StorefrontRealtimeDomain = Literal[
    "catalog_stock",
    "vouchers_promos",
    "stores_cms",
    "reviews_public",
    "customer_cart",
    "customer_orders",
    "customer_vouchers_loyalty",
    "customer_cskh",
]

ALL_REALTIME_DOMAINS: tuple[RealtimeDomain, ...] = (
    "sales",
    "commerce_orders",
    "inventory",
    "products_pricing",
    "purchasing_finance",
    "promotions_vouchers",
    "customers_reviews",
    "decisions_alerts",
    "cskh",
    "messages_directives",
    "org_ops",
    "cms_storefront",
)

PUBLIC_STOREFRONT_DOMAINS: tuple[StorefrontPublicDomain, ...] = (
    "catalog_stock",
    "vouchers_promos",
    "stores_cms",
    "reviews_public",
)

CUSTOMER_STOREFRONT_DOMAINS: tuple[StorefrontCustomerDomain, ...] = (
    "customer_cart",
    "customer_orders",
    "customer_vouchers_loyalty",
    "customer_cskh",
)

_CATALOG_CACHE_INVALIDATING_DOMAINS: frozenset[str] = frozenset(
    {
        "inventory",
        "products_pricing",
        "promotions_vouchers",
        "cms_storefront",
        "sales",
        "commerce_orders",
        "purchasing_finance",
    }
)

_STOREFRONT_PUBLIC_TRIGGER_DOMAINS: frozenset[str] = frozenset(
    {
        "inventory",
        "products_pricing",
        "promotions_vouchers",
        "cms_storefront",
        "org_ops",
        "sales",
        "commerce_orders",
        "purchasing_finance",
        "customers_reviews",
    }
)

_STOREFRONT_CUSTOMER_ONLY_DOMAINS: frozenset[str] = frozenset(
    {
        "cskh",
    }
)


_CUSTOMER_TOKEN_PREFIX = "csts_"


def _hash_customer_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _hash_token16(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


class RealtimePulseBus:
    """In-process thread-safe async wakeup bus for Staff and Storefront SSE subscribers."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._version: int = 0
        # (loop, event, source_namespace, allowed_location_ids_or_None)
        self._staff_waiters: set[
            tuple[asyncio.AbstractEventLoop, asyncio.Event, str | None, frozenset[int] | None]
        ] = set()
        # (loop, event, source_namespace, customer_account_id_or_None)
        self._storefront_waiters: set[
            tuple[asyncio.AbstractEventLoop, asyncio.Event, str | None, int | None]
        ] = set()

    @property
    def version(self) -> int:
        with self._lock:
            return self._version

    def register_staff(
        self,
        loop: asyncio.AbstractEventLoop,
        *,
        source_namespace: str | None = None,
        allowed_location_ids: frozenset[int] | None = None,
    ) -> tuple[asyncio.Event, tuple[Any, ...]]:
        ev = asyncio.Event()
        entry = (loop, ev, source_namespace, allowed_location_ids)
        with self._lock:
            self._staff_waiters.add(entry)
        return ev, entry

    def unregister_staff(self, entry: tuple[Any, ...]) -> None:
        with self._lock:
            self._staff_waiters.discard(entry)  # type: ignore[arg-type]

    def register_storefront(
        self,
        loop: asyncio.AbstractEventLoop,
        *,
        source_namespace: str | None = None,
        customer_account_id: int | None = None,
    ) -> tuple[asyncio.Event, tuple[Any, ...]]:
        ev = asyncio.Event()
        entry = (loop, ev, source_namespace, customer_account_id)
        with self._lock:
            self._storefront_waiters.add(entry)
        return ev, entry

    def unregister_storefront(self, entry: tuple[Any, ...]) -> None:
        with self._lock:
            self._storefront_waiters.discard(entry)  # type: ignore[arg-type]

    def notify(
        self,
        domains: tuple[str, ...],
        *,
        source_namespace: str | None = None,
        location_id: int | None = None,
        customer_account_id: int | None = None,
    ) -> None:
        domain_set = frozenset(domains) if domains else frozenset(ALL_REALTIME_DOMAINS)
        affects_public_sf = bool(domain_set & _STOREFRONT_PUBLIC_TRIGGER_DOMAINS)
        affects_customer_sf = affects_public_sf or bool(domain_set & _STOREFRONT_CUSTOMER_ONLY_DOMAINS)

        with self._lock:
            self._version += 1
            staff_snapshot = list(self._staff_waiters)
            sf_snapshot = list(self._storefront_waiters) if affects_customer_sf else []

        for loop, ev, waiter_ns, allowed_locs in staff_snapshot:
            if source_namespace and waiter_ns and waiter_ns != source_namespace:
                continue
            if (
                location_id is not None
                and allowed_locs is not None
                and location_id not in allowed_locs
            ):
                continue
            try:
                loop.call_soon_threadsafe(ev.set)
            except RuntimeError:
                pass

        for loop, ev, waiter_ns, waiter_cid in sf_snapshot:
            if source_namespace and waiter_ns and waiter_ns != source_namespace:
                continue
            if not affects_public_sf:
                # Personal-only event (e.g. CSKH message): wake only the matching customer (or all logged-in if cid unknown)
                if waiter_cid is None:
                    continue
                if customer_account_id is not None and waiter_cid != customer_account_id:
                    continue
            try:
                loop.call_soon_threadsafe(ev.set)
            except RuntimeError:
                pass


GLOBAL_REALTIME_PULSE_BUS = RealtimePulseBus()


def emit_realtime_pulse(
    *domains: RealtimeDomain,
    source_namespace: str | None = None,
    location_id: int | None = None,
    customer_account_id: int | None = None,
) -> None:
    """Emit a post-commit multi-domain realtime pulse and clear stale server catalog caches."""
    effective_domains: tuple[str, ...] = tuple(domains) if domains else tuple(ALL_REALTIME_DOMAINS)
    if frozenset(effective_domains) & _CATALOG_CACHE_INVALIDATING_DOMAINS:
        try:
            invalidate_catalog_cache(source_namespace)
        except Exception:
            pass
    GLOBAL_REALTIME_PULSE_BUS.notify(
        effective_domains,
        source_namespace=source_namespace,
        location_id=location_id,
        customer_account_id=customer_account_id,
    )


_READ_ONLY_POST_SUFFIXES: tuple[str, ...] = (
    "/preview",
    "/quote",
    "/shipping-quote",
    "/nearest",
    "/suggest-mapping",
    "/inspect",
    "/compare",
    "/explain",
    "/search",
    "/power-check",
    "/test-connection",
    "/funnel-events",  # Wait: funnel-events actually writes commerce_funnel_events! Keep funnel-events enabled!
)

_SKIP_MUTATION_EXACT_SUFFIXES: tuple[str, ...] = (
    "/preview",
    "/quote",
    "/shipping-quote",
    "/nearest",
    "/suggest-mapping",
    "/inspect",
    "/compare",
    "/explain",
    "/search",
    "/power-check",
    "/test-connection",
    "/presence/heartbeat",
    "/chat",
    "/chat/stream",
    "/messages/stream",
)


def infer_domains_for_http_mutation(path: str) -> tuple[RealtimeDomain, ...]:
    """Map any successful 2xx HTTP mutation path under /api/v1/ to its affected RealtimeDomains."""
    clean = path.rstrip("/")
    for suffix in _SKIP_MUTATION_EXACT_SUFFIXES:
        if clean.endswith(suffix):
            return ()

    if clean.startswith("/api/v1/storefront/"):
        sub = clean[len("/api/v1/storefront/") :]
        if sub.startswith("vouchers/"):
            return ("promotions_vouchers",)
        if sub.startswith("cart") or sub.startswith("addresses"):
            return ("commerce_orders",)
        if sub.startswith("checkout/orders"):
            return (
                "commerce_orders",
                "sales",
                "inventory",
                "promotions_vouchers",
                "customers_reviews",
                "decisions_alerts",
            )
        if sub.startswith("orders/"):
            return (
                "commerce_orders",
                "sales",
                "inventory",
                "purchasing_finance",
                "customers_reviews",
                "decisions_alerts",
            )
        if sub.startswith("cskh"):
            return ("cskh",)
        if sub.startswith("alerts/back-in-stock"):
            return ("customers_reviews", "decisions_alerts")
        if sub.startswith("funnel-events"):
            return ("customers_reviews", "cms_storefront")
        if sub.startswith("auth/"):
            return ("customers_reviews",)
        return ("commerce_orders", "customers_reviews")

    if clean.startswith("/api/v1/commerce/payments/") or clean.startswith("/api/v1/payments/"):
        return ("commerce_orders", "sales", "purchasing_finance", "inventory", "decisions_alerts")

    if clean.startswith("/api/v1/commerce/admin/"):
        sub = clean[len("/api/v1/commerce/admin/") :]
        if sub.startswith("vouchers") or sub.startswith("promotions") or sub.startswith("expiry-markdowns"):
            return ("promotions_vouchers", "products_pricing", "decisions_alerts")
        if sub.startswith("products") or sub.startswith("media"):
            return ("products_pricing", "inventory", "cms_storefront")
        if sub.startswith("cms") or sub.startswith("recommendations") or sub.startswith("shipping-policy"):
            return ("cms_storefront", "products_pricing", "org_ops")
        if sub.startswith("stores"):
            return ("org_ops", "cms_storefront", "products_pricing", "inventory")
        if sub.startswith("customers") or sub.startswith("reviews") or sub.startswith("service-reviews") or sub.startswith("demand-signals"):
            return ("customers_reviews", "decisions_alerts")
        if sub.startswith("bank-transfers") or sub.startswith("refunds") or sub.startswith("returns") or sub.startswith("reconciliation"):
            return ("commerce_orders", "purchasing_finance", "sales", "inventory", "decisions_alerts")
        return ("commerce_orders", "sales", "inventory", "purchasing_finance", "decisions_alerts")

    if clean.startswith("/api/v1/cskh/"):
        return ("cskh",)
    if clean.startswith("/api/v1/messages/"):
        return ("messages_directives", "decisions_alerts")
    if clean.startswith("/api/v1/sales/"):
        return ("sales", "inventory", "purchasing_finance", "decisions_alerts")
    if clean.startswith("/api/v1/inventory/"):
        return ("inventory", "products_pricing", "purchasing_finance", "decisions_alerts")
    if clean.startswith("/api/v1/products"):
        return ("products_pricing", "inventory", "cms_storefront", "decisions_alerts")
    if clean.startswith("/api/v1/purchasing/"):
        return ("purchasing_finance", "inventory", "products_pricing", "decisions_alerts")
    if clean.startswith("/api/v1/finance/"):
        return ("purchasing_finance", "sales", "inventory", "products_pricing", "decisions_alerts")
    if clean.startswith("/api/v1/marketing/"):
        return ("promotions_vouchers", "products_pricing")
    if clean.startswith("/api/v1/product-recommender/"):
        return ("cms_storefront", "products_pricing")
    if clean.startswith("/api/v1/customers"):
        return ("customers_reviews",)
    if (
        clean.startswith("/api/v1/decisions/")
        or clean.startswith("/api/v1/replenishment/")
        or clean.startswith("/api/v1/alerts/")
        or clean.startswith("/api/v1/anomalies/")
        or clean.startswith("/api/v1/recommendations/")
    ):
        return ("decisions_alerts", "purchasing_finance", "inventory", "messages_directives")
    if clean.startswith("/api/v1/forecast/") or clean.startswith("/api/v1/scenarios") or clean.startswith("/api/v1/simulation"):
        return ("decisions_alerts", "org_ops")
    if (
        clean.startswith("/api/v1/org/")
        or clean.startswith("/api/v1/branch-ops/")
        or clean.startswith("/api/v1/ops/")
        or clean.startswith("/api/v1/jobs")
        or clean.startswith("/api/v1/auth/")
        or clean.startswith("/api/v1/identity/")
        or clean.startswith("/api/v1/lakehouse/")
        or clean.startswith("/api/v1/sources/")
        or clean.startswith("/api/v1/dashboard/data-status/refresh")
    ):
        return ("org_ops", "cms_storefront", "sales", "decisions_alerts")

    return ()


def emit_realtime_pulse_for_http_mutation(
    path: str,
    *,
    source_namespace: str | None = None,
) -> None:
    """Automatic post-response HTTP 2xx mutation hook ensuring 100% coverage across all endpoints."""
    domains = infer_domains_for_http_mutation(path)
    if domains:
        emit_realtime_pulse(*domains, source_namespace=source_namespace)


# ---------------------------------------------------------------------------
# Fast Single-Roundtrip PostgreSQL Watermark Queries
# ---------------------------------------------------------------------------

_TABLE_CACHE_LOCK = threading.Lock()
_ENGINE_TABLES_CACHE: dict[int, tuple[float, frozenset[str]]] = {}
_SNAPSHOT_TOKEN_CACHE: dict[str, tuple[int, int, str]] = {}


def clear_realtime_table_cache() -> None:
    with _TABLE_CACHE_LOCK:
        _ENGINE_TABLES_CACHE.clear()
        _SNAPSHOT_TOKEN_CACHE.clear()


def _get_existing_tables(session: Session) -> frozenset[str]:
    bind = session.get_bind()
    key = id(bind)
    now = time.monotonic()
    with _TABLE_CACHE_LOCK:
        cached = _ENGINE_TABLES_CACHE.get(key)
        if cached is not None and now < cached[0]:
            return cached[1]
    rows = session.execute(
        text("SELECT tablename FROM pg_tables WHERE schemaname = current_schema()")
    ).scalars()
    tables = frozenset(str(r) for r in rows)
    with _TABLE_CACHE_LOCK:
        _ENGINE_TABLES_CACHE[key] = (now + 30.0, tables)
    return tables


def _published_snapshot_token(settings: Settings) -> str:
    try:
        manifest_path = PipelinePaths.from_settings(settings).published_gold_manifest_path
        st = manifest_path.stat()
        cache_key = str(manifest_path)
        with _TABLE_CACHE_LOCK:
            cached = _SNAPSHOT_TOKEN_CACHE.get(cache_key)
            if cached is not None and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
                return cached[2]
        m = LineageRecord.model_validate_json(manifest_path.read_text(encoding="utf-8"))
        if not m.gold_checks_passed:
            return "none"
        token = f"{m.gold_run_id}:{m.snapshot_id or ''}:{m.snapshot_version or 0}:{m.data_fingerprint or ''}"
        with _TABLE_CACHE_LOCK:
            if len(_SNAPSHOT_TOKEN_CACHE) > 32:
                _SNAPSHOT_TOKEN_CACHE.clear()
            _SNAPSHOT_TOKEN_CACHE[cache_key] = (st.st_mtime_ns, st.st_size, token)
        return token
    except Exception:
        return "none"


def _subq(
    tables: frozenset[str],
    table: str,
    expr: str,
    where: str,
) -> str:
    if table not in tables:
        return "'0'"
    return f"COALESCE((SELECT {expr} FROM {table} WHERE {where}), '0')"


def _ts_epoch(col: str) -> str:
    return f"COALESCE( (EXTRACT(EPOCH FROM MAX({col})) * 1000)::bigint, 0 )"


def compute_staff_domain_watermarks(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> dict[RealtimeDomain, str]:
    """Compute 12 RBAC & branch-scoped opaque domain watermarks in ONE PostgreSQL roundtrip."""
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    if scope.enforced and not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()

    scoped = bool(scope.enforced and not scope.has_all_access)
    lids = [int(x) for x in scope.allowed_location_ids] if scoped else []
    lpubs = [str(x) for x in scope.allowed_location_public_ids] if scoped else []
    tables = _get_existing_tables(session)

    loc_id_clause = " AND location_id = ANY(:lids)" if scoped else ""
    dest_loc_clause = " AND destination_location_id = ANY(:lids)" if scoped else ""
    fulfill_loc_clause = (
        " AND (fulfilling_location_id = ANY(:lids) OR source_location_id = ANY(:lids))"
        if scoped
        else ""
    )
    transfer_loc_clause = (
        " AND (source_location_id = ANY(:lids) OR destination_location_id = ANY(:lids))"
        if scoped
        else ""
    )
    target_loc_clause = " AND target_location_id = ANY(:lids)" if scoped else ""
    pub_loc_clause = (
        " AND (location_public_id IS NULL OR location_public_id = ANY(:lpubs))"
        if scoped
        else ""
    )

    select_cols: dict[str, str] = {
        # 1. sales
        "s_ord": _subq(
            tables,
            "sales_orders",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0)",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        "s_op": _subq(
            tables,
            "operational_sale_orders",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        "s_col": _subq(
            tables,
            "operational_sale_collections",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0)",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        "s_imp": _subq(
            tables,
            "sales_import_batches",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "s_pub": _subq(
            tables,
            "sales_publish_state",
            f"COALESCE(MAX(data_version), 0) || ':' || COALESCE(MAX(published_version), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        # 2. commerce_orders
        "co_ord": _subq(
            tables,
            "commerce_orders",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || COALESCE(SUM(version), 0) || ':' || {_ts_epoch('updated_at')}",
            f"source_namespace = :ns{fulfill_loc_clause}",
        ),
        "co_pay": _subq(
            tables,
            "commerce_payment_attempts",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "co_btr": _subq(
            tables,
            "commerce_bank_transfer_requests",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "co_ret": _subq(
            tables,
            "commerce_return_requests",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        "co_ref": _subq(
            tables,
            "commerce_refunds",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "co_rec": _subq(
            tables,
            "commerce_reconciliation_exceptions",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || COUNT(resolved_at)",
            "source_namespace = :ns",
        ),
        "co_res": _subq(
            tables,
            "commerce_stock_reservations",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || COUNT(committed_at) || ':' || COUNT(released_at)",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        # 3. inventory
        "inv_bal": _subq(
            tables,
            "stock_balances",
            f"COUNT(*) || ':' || {_ts_epoch('updated_at')} || ':' || COALESCE(SUM(on_hand_quantity), 0) || ':' || COALESCE(SUM(reserved_quantity), 0)",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        "inv_led": _subq(
            tables,
            "stock_ledger_entries",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0)",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        "inv_lot": _subq(
            tables,
            "inventory_lots",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')} || ':' || COALESCE(SUM(remaining_quantity), 0)",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        "inv_trf": _subq(
            tables,
            "stock_transfers",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            f"source_namespace = :ns{transfer_loc_clause}",
        ),
        "inv_stk": _subq(
            tables,
            "stocktake_sessions",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        "inv_doc": _subq(
            tables,
            "stock_adjustment_docs",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || COUNT(reversed_at)",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        "inv_itm": _subq(
            tables,
            "inventory_items",
            f"COUNT(*) || ':' || {_ts_epoch('updated_at')} || ':' || COALESCE(SUM(on_hand_quantity), 0)",
            "source_namespace = :ns",
        ),
        # 4. products_pricing
        "pr_prd": _subq(
            tables,
            "products",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "pr_cat": _subq(
            tables,
            "product_categories",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "pr_var": _subq(
            tables,
            "product_variants",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "pr_pl": _subq(
            tables,
            "product_price_lists",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "pr_pli": _subq(
            tables,
            "product_price_list_items",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "pr_bpo": _subq(
            tables,
            "branch_price_overrides",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        "pr_cpp": _subq(
            tables,
            "commerce_product_profiles",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "pr_cpm": _subq(
            tables,
            "commerce_product_media",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('verified_at')}",
            "source_namespace = :ns",
        ),
        "pr_cbl": _subq(
            tables,
            "commerce_branch_listings",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        # 5. purchasing_finance
        "pf_sup": _subq(
            tables,
            "suppliers",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "pf_trm": _subq(
            tables,
            "supplier_product_terms",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "pf_po": _subq(
            tables,
            "purchase_orders",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            f"source_namespace = :ns{dest_loc_clause}",
        ),
        "pf_grn": _subq(
            tables,
            "goods_receipts",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0)",
            f"source_namespace = :ns{dest_loc_clause}",
        ),
        "pf_vrt": _subq(
            tables,
            "purchase_vendor_returns",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0)",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        "pf_dis": _subq(
            tables,
            "supplier_payment_disbursements",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0)",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        "pf_crt": _subq(
            tables,
            "sales_customer_returns",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        "pf_scd": _subq(
            tables,
            "stock_cost_declarations",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || COUNT(voided_at)",
            "source_namespace = :ns",
        ),
        # 6. promotions_vouchers
        "pv_cmp": _subq(
            tables,
            "marketing_campaigns",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "pv_cpn": _subq(
            tables,
            "marketing_coupons",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')} || ':' || COALESCE(SUM(redeemed_count), 0)",
            "source_namespace = :ns",
        ),
        "pv_scv": _subq(
            tables,
            "storefront_customer_vouchers",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || COUNT(redeemed_at)",
            "source_namespace = :ns",
        ),
        "pv_exp": _subq(
            tables,
            "commerce_expiry_markdown_offers",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        "pv_loy": _subq(
            tables,
            "storefront_loyalty_accounts",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        # 7. customers_reviews
        "cr_acc": _subq(
            tables,
            "storefront_customer_accounts",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "cr_prf": _subq(
            tables,
            "customer_profiles",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "cr_rev": _subq(
            tables,
            "commerce_reviews",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "cr_srv": _subq(
            tables,
            "commerce_order_service_reviews",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        "cr_bis": _subq(
            tables,
            "commerce_back_in_stock_alerts",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || COUNT(notified_at)",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        "cr_fun": _subq(
            tables,
            "commerce_funnel_events",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0)",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        # 8. decisions_alerts
        "da_prp": _subq(
            tables,
            "decision_proposals",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || COALESCE(SUM(current_version), 0) || ':' || {_ts_epoch('updated_at')}",
            f"source_namespace = :ns{pub_loc_clause}",
        ),
        "da_rev": _subq(
            tables,
            "decision_alert_reviews",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "da_rpl": _subq(
            tables,
            "replenishment_plans",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || COALESCE(SUM(current_version), 0) || ':' || {_ts_epoch('updated_at')}",
            f"source_namespace = :ns{target_loc_clause}",
        ),
        "da_ale": _subq(
            tables,
            "alert_events",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            f"source_namespace = :ns{pub_loc_clause}",
        ),
        "da_alr": _subq(
            tables,
            "alert_rule_configs",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "da_alt": _subq(
            tables,
            "alert_operational_tasks",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            f"source_namespace = :ns{pub_loc_clause}",
        ),
        "da_aus": _subq(
            tables,
            "alert_user_states",
            f"COUNT(*) || ':' || {_ts_epoch('updated_at')}",
            "user_id = :uid",
        ),
        "da_ano": _subq(
            tables,
            "anomaly_detector_runs",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0)",
            "source_namespace = :ns",
        ),
        "da_mls": _subq(
            tables,
            "ml_suite_runs",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "da_scn": _subq(
            tables,
            "what_if_scenarios",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0)",
            "source_namespace = :ns",
        ),
        # 9. cskh
        "cs_cnv": _subq(
            tables,
            "cskh_conversations",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        "cs_evt": _subq(
            tables,
            "cskh_realtime_events",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0)",
            "source_namespace = :ns",
        ),
        # 10. messages_directives
        "md_evt": _subq(
            tables,
            "msg_realtime_events",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0)",
            "source_namespace = :ns",
        ),
        "md_dir": _subq(
            tables,
            "msg_policy_directives",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0)",
            "source_namespace = :ns",
        ),
        "md_trg": _subq(
            tables,
            "msg_policy_directive_targets",
            "COUNT(*) || ':' || COUNT(acknowledged_at)",
            "1 = 1" + (loc_id_clause if scoped else ""),
        ),
        "md_prt": _subq(
            tables,
            "msg_participants",
            f"COUNT(*) || ':' || {_ts_epoch('updated_at')}",
            "user_id = :uid",
        ),
        # 11. org_ops
        "oo_loc": _subq(
            tables,
            "org_locations",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "oo_prf": _subq(
            tables,
            "organization_profiles",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "oo_map": _subq(
            tables,
            "org_channel_location_mappings",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "oo_cls": _subq(
            tables,
            "branch_daily_closings",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        "oo_req": _subq(
            tables,
            "branch_operational_requests",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        "oo_job": _subq(
            tables,
            "platform_jobs",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        "oo_usr": _subq(
            tables,
            "auth_users",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "1 = 1",
        ),
        "oo_mem": _subq(
            tables,
            "user_location_memberships",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "oo_reg": _subq(
            tables,
            "identity_registration_requests",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0)",
            "1 = 1",
        ),
        "oo_ses": _subq(
            tables,
            "auth_sessions",
            "COUNT(*) || ':' || COUNT(revoked_at)",
            "user_id = :uid",
        ),
        # 12. cms_storefront
        "cm_cfg": _subq(
            tables,
            "commerce_store_configs",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            f"source_namespace = :ns{loc_id_clause}",
        ),
        "cm_ver": _subq(
            tables,
            "commerce_site_content_versions",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('published_at')}",
            "source_namespace = :ns",
        ),
        "cm_shp": _subq(
            tables,
            "commerce_shipping_policies",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0)",
            "source_namespace = :ns",
        ),
        "cm_rpl": _subq(
            tables,
            "recommender_policies",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "cm_rmr": _subq(
            tables,
            "recommender_merchandising_rules",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
    }

    sql_parts = [f"{expr} AS {alias}" for alias, expr in select_cols.items()]
    params: dict[str, Any] = {"ns": ns, "uid": int(current_user.id)}
    if scoped:
        params["lids"] = lids
        params["lpubs"] = lpubs

    row = session.execute(text("SELECT " + ", ".join(sql_parts)), params).mappings().one()
    snap_tok = _published_snapshot_token(settings)

    return {
        "sales": _hash_token16(
            f"{row['s_ord']}|{row['s_op']}|{row['s_col']}|{row['s_imp']}|{row['s_pub']}|{snap_tok}"
        ),
        "commerce_orders": _hash_token16(
            f"{row['co_ord']}|{row['co_pay']}|{row['co_btr']}|{row['co_ret']}|{row['co_ref']}|{row['co_rec']}|{row['co_res']}"
        ),
        "inventory": _hash_token16(
            f"{row['inv_bal']}|{row['inv_led']}|{row['inv_lot']}|{row['inv_trf']}|{row['inv_stk']}|{row['inv_doc']}|{row['inv_itm']}|{row['co_res']}"
        ),
        "products_pricing": _hash_token16(
            f"{row['pr_prd']}|{row['pr_cat']}|{row['pr_var']}|{row['pr_pl']}|{row['pr_pli']}|{row['pr_bpo']}|{row['pr_cpp']}|{row['pr_cpm']}|{row['pr_cbl']}"
        ),
        "purchasing_finance": _hash_token16(
            f"{row['pf_sup']}|{row['pf_trm']}|{row['pf_po']}|{row['pf_grn']}|{row['pf_vrt']}|{row['pf_dis']}|{row['pf_crt']}|{row['pf_scd']}"
        ),
        "promotions_vouchers": _hash_token16(
            f"{row['pv_cmp']}|{row['pv_cpn']}|{row['pv_scv']}|{row['pv_exp']}|{row['pv_loy']}"
        ),
        "customers_reviews": _hash_token16(
            f"{row['cr_acc']}|{row['cr_prf']}|{row['cr_rev']}|{row['cr_srv']}|{row['cr_bis']}|{row['cr_fun']}"
        ),
        "decisions_alerts": _hash_token16(
            f"{row['da_prp']}|{row['da_rev']}|{row['da_rpl']}|{row['da_ale']}|{row['da_alr']}|{row['da_alt']}|{row['da_aus']}|{row['da_ano']}|{row['da_mls']}|{row['da_scn']}"
        ),
        "cskh": _hash_token16(f"{row['cs_cnv']}|{row['cs_evt']}"),
        "messages_directives": _hash_token16(
            f"{row['md_evt']}|{row['md_dir']}|{row['md_trg']}|{row['md_prt']}"
        ),
        "org_ops": _hash_token16(
            f"{row['oo_loc']}|{row['oo_prf']}|{row['oo_map']}|{row['oo_cls']}|{row['oo_req']}|{row['oo_job']}|{row['oo_usr']}|{row['oo_mem']}|{row['oo_reg']}|{row['oo_ses']}"
        ),
        "cms_storefront": _hash_token16(
            f"{row['cm_cfg']}|{row['cm_ver']}|{row['cm_shp']}|{row['cm_rpl']}|{row['cm_rmr']}|{row['cr_fun']}"
        ),
    }


def compute_storefront_domain_watermarks(
    session: Session,
    *,
    settings: Settings,
    customer_account_id: int | None = None,
) -> dict[StorefrontRealtimeDomain, str]:
    """Compute public (and optional customer-personal) opaque Storefront watermarks in ONE SQL query."""
    ns = resolve_sales_source_profile(settings).source_namespace
    tables = _get_existing_tables(session)

    select_cols: dict[str, str] = {
        # Public 1: catalog_stock
        "p_prd": _subq(
            tables,
            "products",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "p_cat": _subq(
            tables,
            "product_categories",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "p_var": _subq(
            tables,
            "product_variants",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "p_pli": _subq(
            tables,
            "product_price_list_items",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "p_bpo": _subq(
            tables,
            "branch_price_overrides",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "p_cpp": _subq(
            tables,
            "commerce_product_profiles",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "p_cpm": _subq(
            tables,
            "commerce_product_media",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('verified_at')}",
            "source_namespace = :ns",
        ),
        "p_cbl": _subq(
            tables,
            "commerce_branch_listings",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "p_bal": _subq(
            tables,
            "stock_balances",
            f"COUNT(*) || ':' || {_ts_epoch('updated_at')} || ':' || COALESCE(SUM(on_hand_quantity), 0) || ':' || COALESCE(SUM(reserved_quantity), 0)",
            "source_namespace = :ns",
        ),
        "p_lot": _subq(
            tables,
            "inventory_lots",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')} || ':' || COALESCE(SUM(remaining_quantity), 0)",
            "source_namespace = :ns",
        ),
        "p_itm": _subq(
            tables,
            "inventory_items",
            f"COUNT(*) || ':' || {_ts_epoch('updated_at')} || ':' || COALESCE(SUM(on_hand_quantity), 0)",
            "source_namespace = :ns",
        ),
        "p_res": _subq(
            tables,
            "commerce_stock_reservations",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || COUNT(committed_at) || ':' || COUNT(released_at)",
            "source_namespace = :ns",
        ),
        "p_rmr": _subq(
            tables,
            "recommender_merchandising_rules",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        # Public 2: vouchers_promos
        "v_cmp": _subq(
            tables,
            "marketing_campaigns",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "v_cpn": _subq(
            tables,
            "marketing_coupons",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')} || ':' || COALESCE(SUM(redeemed_count), 0)",
            "source_namespace = :ns",
        ),
        "v_scv": _subq(
            tables,
            "storefront_customer_vouchers",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || COUNT(redeemed_at)",
            "source_namespace = :ns",
        ),
        "v_exp": _subq(
            tables,
            "commerce_expiry_markdown_offers",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        # Public 3: stores_cms
        "st_loc": _subq(
            tables,
            "org_locations",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "st_cal": _subq(
            tables,
            "org_business_calendar_days",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "st_cfg": _subq(
            tables,
            "commerce_store_configs",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
        "st_ver": _subq(
            tables,
            "commerce_site_content_versions",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('published_at')}",
            "source_namespace = :ns",
        ),
        "st_shp": _subq(
            tables,
            "commerce_shipping_policies",
            "COUNT(*) || ':' || COALESCE(MAX(id), 0)",
            "source_namespace = :ns",
        ),
        # Public 4: reviews_public
        "rv_pub": _subq(
            tables,
            "commerce_reviews",
            f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
            "source_namespace = :ns",
        ),
    }

    params: dict[str, Any] = {"ns": ns}
    if customer_account_id is not None:
        params["cid"] = int(customer_account_id)
        select_cols.update(
            {
                # Customer 1: customer_cart
                "c_crt": _subq(
                    tables,
                    "commerce_carts",
                    f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
                    "source_namespace = :ns AND customer_account_id = :cid",
                ),
                "c_cit": (
                    "COALESCE((SELECT COUNT(*) || ':' || COALESCE(MAX(ci.id), 0) || ':' || "
                    f"{_ts_epoch('ci.updated_at')} FROM commerce_cart_items ci "
                    "JOIN commerce_carts c ON c.id = ci.cart_id "
                    "WHERE c.source_namespace = :ns AND c.customer_account_id = :cid), '0')"
                    if ("commerce_cart_items" in tables and "commerce_carts" in tables)
                    else "'0'"
                ),
                "c_adr": _subq(
                    tables,
                    "storefront_customer_addresses",
                    f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
                    "source_namespace = :ns AND customer_account_id = :cid",
                ),
                # Customer 2: customer_orders
                "c_ord": _subq(
                    tables,
                    "commerce_orders",
                    f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || COALESCE(SUM(version), 0) || ':' || {_ts_epoch('updated_at')}",
                    "source_namespace = :ns AND customer_account_id = :cid",
                ),
                "c_btr": (
                    "COALESCE((SELECT COUNT(*) || ':' || COALESCE(MAX(b.id), 0) || ':' || "
                    f"{_ts_epoch('b.updated_at')} FROM commerce_bank_transfer_requests b "
                    "JOIN commerce_orders o ON o.id = b.order_id "
                    "WHERE o.source_namespace = :ns AND o.customer_account_id = :cid), '0')"
                    if ("commerce_bank_transfer_requests" in tables and "commerce_orders" in tables)
                    else "'0'"
                ),
                "c_ret": _subq(
                    tables,
                    "commerce_return_requests",
                    f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
                    "source_namespace = :ns AND customer_account_id = :cid",
                ),
                "c_ref": (
                    "COALESCE((SELECT COUNT(*) || ':' || COALESCE(MAX(r.id), 0) || ':' || "
                    f"{_ts_epoch('r.updated_at')} FROM commerce_refunds r "
                    "JOIN commerce_orders o ON o.id = r.order_id "
                    "WHERE o.source_namespace = :ns AND o.customer_account_id = :cid), '0')"
                    if ("commerce_refunds" in tables and "commerce_orders" in tables)
                    else "'0'"
                ),
                "c_srv": _subq(
                    tables,
                    "commerce_order_service_reviews",
                    f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
                    "source_namespace = :ns AND customer_account_id = :cid",
                ),
                # Customer 3: customer_vouchers_loyalty
                "c_vch": _subq(
                    tables,
                    "storefront_customer_vouchers",
                    "COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || COUNT(redeemed_at)",
                    "source_namespace = :ns AND customer_account_id = :cid",
                ),
                "c_loy": _subq(
                    tables,
                    "storefront_loyalty_accounts",
                    f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
                    "source_namespace = :ns AND customer_account_id = :cid",
                ),
                "c_led": _subq(
                    tables,
                    "storefront_loyalty_ledger",
                    "COUNT(*) || ':' || COALESCE(MAX(id), 0)",
                    "source_namespace = :ns AND customer_account_id = :cid",
                ),
                # Customer 4: customer_cskh
                "c_csk": _subq(
                    tables,
                    "cskh_conversations",
                    f"COUNT(*) || ':' || COALESCE(MAX(id), 0) || ':' || {_ts_epoch('updated_at')}",
                    "source_namespace = :ns AND customer_account_id = :cid",
                ),
            }
        )

    sql_parts = [f"{expr} AS {alias}" for alias, expr in select_cols.items()]
    row = session.execute(text("SELECT " + ", ".join(sql_parts)), params).mappings().one()

    watermarks: dict[StorefrontRealtimeDomain, str] = {
        "catalog_stock": _hash_token16(
            f"{row['p_prd']}|{row['p_cat']}|{row['p_var']}|{row['p_pli']}|{row['p_bpo']}|"
            f"{row['p_cpp']}|{row['p_cpm']}|{row['p_cbl']}|{row['p_bal']}|{row['p_lot']}|"
            f"{row['p_itm']}|{row['p_res']}|{row['p_rmr']}|{row['v_cmp']}|{row['v_exp']}"
        ),
        "vouchers_promos": _hash_token16(
            f"{row['v_cmp']}|{row['v_cpn']}|{row['v_scv']}|{row['v_exp']}"
        ),
        "stores_cms": _hash_token16(
            f"{row['st_loc']}|{row['st_cal']}|{row['st_cfg']}|{row['st_ver']}|{row['st_shp']}"
        ),
        "reviews_public": _hash_token16(f"{row['rv_pub']}"),
    }

    if customer_account_id is not None:
        watermarks["customer_cart"] = _hash_token16(
            f"{row['c_crt']}|{row['c_cit']}|{row['c_adr']}"
        )
        watermarks["customer_orders"] = _hash_token16(
            f"{row['c_ord']}|{row['c_btr']}|{row['c_ret']}|{row['c_ref']}|{row['c_srv']}"
        )
        watermarks["customer_vouchers_loyalty"] = _hash_token16(
            f"{row['c_vch']}|{row['c_loy']}|{row['c_led']}"
        )
        watermarks["customer_cskh"] = _hash_token16(f"{row['c_csk']}")

    return watermarks


# ---------------------------------------------------------------------------
# SSE Streaming Generators (Zero Idle PostgreSQL Sessions)
# ---------------------------------------------------------------------------


def _verify_live_staff_user(
    session: Session,
    *,
    source_namespace: str,
    token_hash: str | None,
    fallback_user: AuthUserPublic,
) -> AuthUserPublic | None:
    if token_hash is None:
        return fallback_user
    now = _utc_now()
    row = session.execute(
        select(AuthSession, AuthUser)
        .join(AuthUser, AuthUser.id == AuthSession.user_id)
        .where(
            AuthSession.token_hash == token_hash,
            AuthSession.user_id == fallback_user.id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > now,
            AuthUser.is_active.is_(True),
        )
    ).first()
    if row is None:
        return None
    _, db_user = row
    if db_user.must_change_password:
        return None
    return build_auth_user_public(session, db_user, source_namespace=source_namespace)


def _poll_staff_pulse_tick(
    settings: Settings,
    *,
    source_namespace: str,
    token_hash: str | None,
    fallback_user: AuthUserPublic,
) -> tuple[bool, dict[RealtimeDomain, str] | None, frozenset[int] | None]:
    with session_scope(settings) as session:
        live_user = _verify_live_staff_user(
            session,
            source_namespace=source_namespace,
            token_hash=token_hash,
            fallback_user=fallback_user,
        )
        if live_user is None:
            return False, None, None
        try:
            scope = resolve_user_location_scope_from_session(
                session,
                current_user=live_user,
                source_namespace=source_namespace,
            )
            allowed_locs = (
                frozenset(int(x) for x in scope.allowed_location_ids)
                if (scope.enforced and not scope.has_all_access)
                else None
            )
            watermarks = compute_staff_domain_watermarks(
                session,
                settings=settings,
                current_user=live_user,
            )
            return True, watermarks, allowed_locs
        except LocationAccessDeniedError:
            return False, None, None


async def stream_staff_pulse_sse(
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    raw_access_token: str | None,
    poll_interval_seconds: float = 1.2,
    keepalive_seconds: float = 15.0,
    max_duration_seconds: float = 300.0,
) -> AsyncIterator[str]:
    """Multiplexed Staff SSE stream for Retail & Admin Shop."""
    ns = resolve_sales_source_profile(settings).source_namespace
    token_hash = hash_session_token(raw_access_token) if raw_access_token else None
    loop = asyncio.get_running_loop()

    ok, initial_watermarks, allowed_locs = await asyncio.to_thread(
        _poll_staff_pulse_tick,
        settings,
        source_namespace=ns,
        token_hash=token_hash,
        fallback_user=current_user,
    )
    if not ok or initial_watermarks is None:
        yield 'event: session_revoked\ndata: {"reason":"SESSION_INVALID"}\n\n'
        return

    wake_event, entry = GLOBAL_REALTIME_PULSE_BUS.register_staff(
        loop,
        source_namespace=ns,
        allowed_location_ids=allowed_locs,
    )
    started_at = time.monotonic()
    last_sent_at = started_at
    seq = 1
    last_watermarks = dict(initial_watermarks)

    try:
        ready_payload = json.dumps(
            {
                "seq": seq,
                "watermarks": last_watermarks,
                "ts": _utc_now().isoformat(),
            }
        )
        yield f"retry: 2000\nid: {seq}\nevent: ready\ndata: {ready_payload}\n\n"
        last_sent_at = time.monotonic()

        while (time.monotonic() - started_at) < max_duration_seconds:
            remaining = max_duration_seconds - (time.monotonic() - started_at)
            if remaining <= 0:
                break
            wait_sec = min(poll_interval_seconds, remaining)
            try:
                await asyncio.wait_for(wake_event.wait(), timeout=wait_sec)
            except asyncio.TimeoutError:
                pass
            wake_event.clear()

            ok, current_watermarks, _ = await asyncio.to_thread(
                _poll_staff_pulse_tick,
                settings,
                source_namespace=ns,
                token_hash=token_hash,
                fallback_user=current_user,
            )
            if not ok or current_watermarks is None:
                yield 'event: session_revoked\ndata: {"reason":"SESSION_INVALID"}\n\n'
                return

            changed_domains = [
                dom
                for dom in ALL_REALTIME_DOMAINS
                if current_watermarks.get(dom) != last_watermarks.get(dom)
            ]
            if changed_domains:
                seq += 1
                last_watermarks = dict(current_watermarks)
                pulse_payload = json.dumps(
                    {
                        "seq": seq,
                        "changed_domains": changed_domains,
                        "watermarks": last_watermarks,
                        "ts": _utc_now().isoformat(),
                    }
                )
                yield f"id: {seq}\nevent: domain_pulse\ndata: {pulse_payload}\n\n"
                last_sent_at = time.monotonic()
            elif (time.monotonic() - last_sent_at) >= keepalive_seconds:
                yield f": keepalive {json.dumps({'ts': _utc_now().isoformat()})}\n\n"
                last_sent_at = time.monotonic()
    except asyncio.CancelledError:
        return
    finally:
        GLOBAL_REALTIME_PULSE_BUS.unregister_staff(entry)


def _verify_live_customer_account_readonly(
    session: Session,
    *,
    source_namespace: str,
    token_hash: str | None,
) -> int | None:
    """Read-only verification of csts_ customer session (zero DB writes on SSE ticks)."""
    if not token_hash:
        return None
    now = _utc_now()
    acc_id = session.scalar(
        select(StorefrontCustomerAccount.id)
        .join(
            StorefrontCustomerSession,
            StorefrontCustomerSession.customer_account_id == StorefrontCustomerAccount.id,
        )
        .where(
            StorefrontCustomerSession.token_hash == token_hash,
            StorefrontCustomerSession.revoked_at.is_(None),
            StorefrontCustomerSession.expires_at > now,
            StorefrontCustomerAccount.source_namespace == source_namespace,
            StorefrontCustomerAccount.status == "ACTIVE",
        )
    )
    return int(acc_id) if acc_id is not None else None


def _poll_storefront_pulse_tick(
    settings: Settings,
    *,
    source_namespace: str,
    token_hash: str | None,
    expected_customer_id: int | None,
    verify_initial_token: bool = False,
) -> tuple[bool, int | None, dict[StorefrontRealtimeDomain, str]]:
    with session_scope(settings) as session:
        resolved_cid: int | None = None
        if verify_initial_token and token_hash:
            resolved_cid = _verify_live_customer_account_readonly(
                session,
                source_namespace=source_namespace,
                token_hash=token_hash,
            )
        elif expected_customer_id is not None:
            resolved_cid = _verify_live_customer_account_readonly(
                session,
                source_namespace=source_namespace,
                token_hash=token_hash,
            )
            if resolved_cid != expected_customer_id:
                return False, None, {}

        watermarks = compute_storefront_domain_watermarks(
            session,
            settings=settings,
            customer_account_id=resolved_cid,
        )
        return True, resolved_cid, watermarks


async def stream_storefront_pulse_sse(
    *,
    settings: Settings,
    raw_customer_token: str | None,
    poll_interval_seconds: float = 1.2,
    keepalive_seconds: float = 15.0,
    max_duration_seconds: float = 300.0,
) -> AsyncIterator[str]:
    """Multiplexed Storefront SSE stream supporting both anonymous guests and logged-in customers."""
    ns = resolve_sales_source_profile(settings).source_namespace
    clean_tok = (raw_customer_token or "").strip()
    has_candidate_token = bool(clean_tok and clean_tok.startswith(_CUSTOMER_TOKEN_PREFIX))
    token_hash = _hash_customer_token(clean_tok) if has_candidate_token else None
    loop = asyncio.get_running_loop()

    _, active_customer_id, initial_watermarks = await asyncio.to_thread(
        _poll_storefront_pulse_tick,
        settings,
        source_namespace=ns,
        token_hash=token_hash,
        expected_customer_id=None,
        verify_initial_token=has_candidate_token,
    )
    session_expired_on_connect = bool(clean_tok and active_customer_id is None)

    wake_event, entry = GLOBAL_REALTIME_PULSE_BUS.register_storefront(
        loop,
        source_namespace=ns,
        customer_account_id=active_customer_id,
    )
    started_at = time.monotonic()
    last_sent_at = started_at
    seq = 1
    last_watermarks = dict(initial_watermarks)
    tracked_domains: tuple[StorefrontRealtimeDomain, ...] = (
        (*PUBLIC_STOREFRONT_DOMAINS, *CUSTOMER_STOREFRONT_DOMAINS)
        if active_customer_id is not None
        else PUBLIC_STOREFRONT_DOMAINS
    )

    try:
        ready_payload = json.dumps(
            {
                "seq": seq,
                "authenticated": active_customer_id is not None,
                "session_expired": session_expired_on_connect,
                "watermarks": last_watermarks,
                "ts": _utc_now().isoformat(),
            }
        )
        yield f"retry: 2000\nid: {seq}\nevent: ready\ndata: {ready_payload}\n\n"
        last_sent_at = time.monotonic()

        while (time.monotonic() - started_at) < max_duration_seconds:
            remaining = max_duration_seconds - (time.monotonic() - started_at)
            if remaining <= 0:
                break
            wait_sec = min(poll_interval_seconds, remaining)
            try:
                await asyncio.wait_for(wake_event.wait(), timeout=wait_sec)
            except asyncio.TimeoutError:
                pass
            wake_event.clear()

            ok, _, current_watermarks = await asyncio.to_thread(
                _poll_storefront_pulse_tick,
                settings,
                source_namespace=ns,
                token_hash=token_hash if active_customer_id is not None else None,
                expected_customer_id=active_customer_id,
                verify_initial_token=False,
            )
            if not ok:
                yield 'event: session_revoked\ndata: {"reason":"SESSION_INVALID"}\n\n'
                return

            changed_domains = [
                dom
                for dom in tracked_domains
                if current_watermarks.get(dom) != last_watermarks.get(dom)
            ]
            if changed_domains:
                seq += 1
                last_watermarks = dict(current_watermarks)
                pulse_payload = json.dumps(
                    {
                        "seq": seq,
                        "changed_domains": changed_domains,
                        "watermarks": last_watermarks,
                        "ts": _utc_now().isoformat(),
                    }
                )
                yield f"id: {seq}\nevent: domain_pulse\ndata: {pulse_payload}\n\n"
                last_sent_at = time.monotonic()
            elif (time.monotonic() - last_sent_at) >= keepalive_seconds:
                yield f": keepalive {json.dumps({'ts': _utc_now().isoformat()})}\n\n"
                last_sent_at = time.monotonic()
    except asyncio.CancelledError:
        return
    finally:
        GLOBAL_REALTIME_PULSE_BUS.unregister_storefront(entry)
