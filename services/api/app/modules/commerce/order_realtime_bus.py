"""Two-way sub-second Real-Time SSE bus for Commerce Orders & Service Reviews.

Combines an in-process thread-safe asyncio wakeup bus (sub-100ms delivery in the same worker)
with lightweight PostgreSQL fingerprint verification every 1.2s (catching cross-worker updates
while strictly enforcing CustomerPrincipal ownership & Staff branch RBAC on every tick).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from datetime import datetime, timezone
import json
import threading
import time
from typing import Any, Literal

from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError
from app.db.session import session_scope
from app.modules.auth.models import AuthSession, AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.auth.service import build_auth_user_public, hash_session_token
from app.modules.commerce.customer_auth import CustomerPrincipal, verify_customer_token
from app.modules.commerce.models import (
    CommerceBankTransferRequest,
    CommerceOrder,
    CommerceOrderServiceReview,
    CommerceReview,
)
from app.modules.organization.access import (
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.sales.profiles import resolve_sales_source_profile


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


_WaiterKey = tuple[
    asyncio.AbstractEventLoop,
    asyncio.Event,
    Literal["customer", "admin"],
    str,  # source_namespace
    int | None,  # customer_id when channel == "customer"
]


class OrderRealtimeBus:
    """Thread-safe wakeup bus for storefront customers and staff/admin order screens."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._version = 0
        self._waiters: set[_WaiterKey] = set()

    @property
    def version(self) -> int:
        with self._lock:
            return self._version

    def notify(
        self,
        *,
        source_namespace: str,
        customer_account_id: int | None = None,
    ) -> None:
        with self._lock:
            self._version += 1
            snapshot = list(self._waiters)
        for loop, ev, channel, ns_filter, cust_filter in snapshot:
            if ns_filter != source_namespace:
                continue
            if (
                channel == "customer"
                and customer_account_id is not None
                and cust_filter is not None
                and cust_filter != customer_account_id
            ):
                continue
            if not loop.is_closed():
                try:
                    loop.call_soon_threadsafe(ev.set)
                except RuntimeError:
                    pass

    def register(
        self,
        loop: asyncio.AbstractEventLoop,
        *,
        channel: Literal["customer", "admin"],
        source_namespace: str,
        customer_account_id: int | None = None,
    ) -> tuple[_WaiterKey, asyncio.Event]:
        ev = asyncio.Event()
        key: _WaiterKey = (loop, ev, channel, source_namespace, customer_account_id)
        with self._lock:
            self._waiters.add(key)
        return key, ev

    def unregister(self, key: _WaiterKey) -> None:
        with self._lock:
            self._waiters.discard(key)


GLOBAL_ORDER_REALTIME_BUS = OrderRealtimeBus()


def notify_order_realtime(
    *,
    source_namespace: str,
    customer_account_id: int | None = None,
    order_public_id: str | None = None,
    location_id: int | None = None,
    event_type: str = "ORDER_UPDATED",
) -> None:
    """Wake all relevant Storefront & Admin/Retail order SSE listeners strictly AFTER DB commit."""
    _ = (order_public_id, event_type)
    GLOBAL_ORDER_REALTIME_BUS.notify(
        source_namespace=source_namespace,
        customer_account_id=customer_account_id,
    )
    from app.modules.realtime.pulse_engine import emit_realtime_pulse

    emit_realtime_pulse(
        "commerce_orders",
        "sales",
        "inventory",
        "promotions_vouchers",
        "customers_reviews",
        "purchasing_finance",
        "decisions_alerts",
        source_namespace=source_namespace,
        location_id=location_id,
        customer_account_id=customer_account_id,
    )


def _compute_customer_orders_fingerprint(
    session: Session,
    *,
    source_namespace: str,
    customer_id: int,
    order_public_id: str | None,
) -> tuple[str, list[str], CommerceOrder | None]:
    stmt = select(CommerceOrder).where(
        CommerceOrder.source_namespace == source_namespace,
        CommerceOrder.customer_account_id == customer_id,
    )
    if order_public_id:
        stmt = stmt.where(CommerceOrder.public_id == order_public_id)

    single_order: CommerceOrder | None = None
    if order_public_id:
        single_order = session.scalar(stmt)
        if single_order is None:
            return "missing", [], None
        ord_ids = [int(single_order.id)]
        o_sig = (
            f"1:{single_order.version}:{single_order.order_status}:{single_order.payment_status}:"
            f"{single_order.fulfillment_status}:{single_order.updated_at.isoformat()}"
        )
        changed_ids = [single_order.public_id]
    else:
        agg = session.execute(
            select(
                func.count(CommerceOrder.id),
                func.coalesce(func.sum(CommerceOrder.version), 0),
                func.max(CommerceOrder.updated_at),
            ).where(
                CommerceOrder.source_namespace == source_namespace,
                CommerceOrder.customer_account_id == customer_id,
            )
        ).one()
        recent_rows = list(
            session.execute(
                select(CommerceOrder.id, CommerceOrder.public_id)
                .where(
                    CommerceOrder.source_namespace == source_namespace,
                    CommerceOrder.customer_account_id == customer_id,
                )
                .order_by(CommerceOrder.updated_at.desc())
                .limit(20)
            ).all()
        )
        ord_ids = [int(r[0]) for r in recent_rows]
        changed_ids = [str(r[1]) for r in recent_rows[:5]]
        o_sig = f"{int(agg[0] or 0)}:{int(agg[1] or 0)}:{agg[2].isoformat() if agg[2] else 'none'}"

    srv_agg = (
        session.execute(
            select(func.count(CommerceOrderServiceReview.id), func.max(CommerceOrderServiceReview.updated_at)).where(
                CommerceOrderServiceReview.order_id.in_(ord_ids)
            )
        ).one()
        if ord_ids
        else (0, None)
    )
    rev_agg = (
        session.execute(
            select(func.count(CommerceReview.id), func.max(CommerceReview.updated_at)).where(
                CommerceReview.order_id.in_(ord_ids)
            )
        ).one()
        if ord_ids
        else (0, None)
    )
    btr_agg = (
        session.execute(
            select(func.count(CommerceBankTransferRequest.id), func.max(CommerceBankTransferRequest.updated_at)).where(
                CommerceBankTransferRequest.order_id.in_(ord_ids)
            )
        ).one()
        if ord_ids
        else (0, None)
    )
    fp = (
        f"{o_sig}|sr:{int(srv_agg[0] or 0)}:{srv_agg[1].isoformat() if srv_agg[1] else 'none'}"
        f"|rv:{int(rev_agg[0] or 0)}:{rev_agg[1].isoformat() if rev_agg[1] else 'none'}"
        f"|bt:{int(btr_agg[0] or 0)}:{btr_agg[1].isoformat() if btr_agg[1] else 'none'}"
    )
    return fp, changed_ids, single_order


def _poll_customer_orders_tick(
    settings: Settings,
    *,
    source_namespace: str,
    raw_token: str,
    customer_id: int,
    order_public_id: str | None,
    last_fingerprint: str | None,
) -> tuple[bool, str | None, dict[str, Any] | None]:
    import hashlib

    from app.modules.commerce.models import StorefrontCustomerAccount, StorefrontCustomerSession

    clean_tok = (raw_token or "").strip()
    if not clean_tok.startswith("csts_"):
        return False, None, None
    tok_hash = hashlib.sha256(clean_tok.encode("utf-8")).hexdigest()
    now = _utc_now()
    with session_scope(settings) as session:
        valid_id = session.scalar(
            select(StorefrontCustomerAccount.id)
            .join(
                StorefrontCustomerSession,
                StorefrontCustomerSession.customer_account_id == StorefrontCustomerAccount.id,
            )
            .where(
                StorefrontCustomerSession.token_hash == tok_hash,
                StorefrontCustomerSession.customer_account_id == customer_id,
                StorefrontCustomerSession.revoked_at.is_(None),
                StorefrontCustomerSession.expires_at > now,
                StorefrontCustomerAccount.source_namespace == source_namespace,
                StorefrontCustomerAccount.status == "ACTIVE",
            )
        )
        if valid_id is None:
            return False, None, None

        fp, changed_ids, single_order = _compute_customer_orders_fingerprint(
            session,
            source_namespace=source_namespace,
            customer_id=customer_id,
            order_public_id=order_public_id,
        )
        if last_fingerprint is not None and fp == last_fingerprint:
            return True, fp, None

        payload: dict[str, Any] = {
            "fingerprint": fp,
            "changed_order_ids": changed_ids,
            "ts": _utc_now().isoformat(),
        }
        if single_order is not None:
            from app.modules.commerce.cart_checkout_service import serialize_order_public

            payload["order"] = serialize_order_public(
                session,
                settings=settings,
                order=single_order,
                include_pickup_code=True,
            ).model_dump(mode="json")
        return True, fp, payload


async def stream_customer_orders_sse(
    *,
    settings: Settings,
    customer: CustomerPrincipal,
    raw_token: str,
    order_public_id: str | None = None,
    poll_interval_seconds: float = 1.2,
    keepalive_seconds: float = 15.0,
    max_duration_seconds: float = 300.0,
) -> AsyncIterator[str]:
    """Customer-scoped SSE stream pushing instant order & review updates without F5."""
    ns = customer.source_namespace
    loop = asyncio.get_running_loop()
    waiter_key, wake_event = GLOBAL_ORDER_REALTIME_BUS.register(
        loop,
        channel="customer",
        source_namespace=ns,
        customer_account_id=customer.id,
    )
    started_at = time.monotonic()
    last_sent_at = started_at
    seq = 0
    last_fp: str | None = None

    try:
        ok, fp, payload = await asyncio.to_thread(
            _poll_customer_orders_tick,
            settings,
            source_namespace=ns,
            raw_token=raw_token,
            customer_id=customer.id,
            order_public_id=order_public_id,
            last_fingerprint=None,
        )
        if not ok or payload is None:
            yield 'event: session_revoked\ndata: {"reason":"SESSION_INVALID"}\n\n'
            return

        seq += 1
        last_fp = fp
        yield f"id: {seq}\nevent: connected\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
        last_sent_at = time.monotonic()

        while (time.monotonic() - started_at) < max_duration_seconds:
            try:
                await asyncio.wait_for(wake_event.wait(), timeout=poll_interval_seconds)
            except asyncio.TimeoutError:
                pass
            # Clear BEFORE querying DB so any notify arriving during the query
            # immediately sets the event for the next loop iteration (zero lost wakeups).
            wake_event.clear()

            ok, fp, payload = await asyncio.to_thread(
                _poll_customer_orders_tick,
                settings,
                source_namespace=ns,
                raw_token=raw_token,
                customer_id=customer.id,
                order_public_id=order_public_id,
                last_fingerprint=last_fp,
            )
            if not ok:
                yield 'event: session_revoked\ndata: {"reason":"SESSION_INVALID"}\n\n'
                return

            if payload is not None:
                seq += 1
                last_fp = fp
                yield f"id: {seq}\nevent: order_update\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
                last_sent_at = time.monotonic()
            elif (time.monotonic() - last_sent_at) >= keepalive_seconds:
                yield f": keepalive {json.dumps({'ts': _utc_now().isoformat()})}\n\n"
                last_sent_at = time.monotonic()
    except asyncio.CancelledError:
        return
    finally:
        GLOBAL_ORDER_REALTIME_BUS.unregister(waiter_key)


def _load_live_staff_user(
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
    fresh_user = build_auth_user_public(session, db_user, source_namespace=source_namespace)
    if not (fresh_user.is_admin or "commerce_orders:view" in fresh_user.permissions or "website_admin:view" in fresh_user.permissions):
        return None
    return fresh_user


def compute_admin_orders_fingerprint(
    session: Session,
    *,
    source_namespace: str,
    current_user: AuthUserPublic,
    location_id: str | None = None,
) -> tuple[str, list[str]]:
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=source_namespace
    )
    allowed_ids: list[int] | None = None
    if location_id and location_id.strip():
        assert_location_id_permitted(scope, location_id.strip())
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == source_namespace,
                OrgLocation.public_id == location_id.strip(),
            )
        )
        if loc is None:
            return "empty", []
        allowed_ids = [int(loc.id)]
    elif scope.enforced and not scope.has_all_access:
        if not scope.allowed_location_ids:
            return "empty", []
        allowed_ids = list(scope.allowed_location_ids)

    ord_where: list[Any] = [CommerceOrder.source_namespace == source_namespace]
    srv_where: list[Any] = [CommerceOrderServiceReview.source_namespace == source_namespace]
    rev_where: list[Any] = [CommerceReview.source_namespace == source_namespace]
    if allowed_ids is not None:
        ord_where.append(CommerceOrder.fulfilling_location_id.in_(allowed_ids))
        srv_where.append(CommerceOrderServiceReview.location_id.in_(allowed_ids))
        rev_where.append(
            CommerceReview.order_id.in_(
                select(CommerceOrder.id).where(
                    CommerceOrder.source_namespace == source_namespace,
                    CommerceOrder.fulfilling_location_id.in_(allowed_ids),
                )
            )
        )

    o_agg = session.execute(
        select(
            func.count(CommerceOrder.id),
            func.coalesce(func.sum(CommerceOrder.version), 0),
            func.max(CommerceOrder.updated_at),
            func.coalesce(
                func.sum(cast(CommerceOrder.synced_sales_order_id.is_not(None), Integer)),
                0,
            ),
        ).where(*ord_where)
    ).one()

    recent_orders = list(
        session.execute(
            select(CommerceOrder.public_id, CommerceOrder.version, CommerceOrder.updated_at)
            .where(*ord_where)
            .order_by(CommerceOrder.updated_at.desc())
            .limit(8)
        ).all()
    )

    sr_agg = session.execute(
        select(
            func.count(CommerceOrderServiceReview.id),
            func.max(CommerceOrderServiceReview.updated_at),
        ).where(*srv_where)
    ).one()

    rv_agg = session.execute(
        select(
            func.count(CommerceReview.id),
            func.max(CommerceReview.updated_at),
        ).where(*rev_where)
    ).one()

    btr_stmt = (
        select(
            func.count(CommerceBankTransferRequest.id),
            func.max(CommerceBankTransferRequest.updated_at),
        )
        .join(CommerceOrder, CommerceOrder.id == CommerceBankTransferRequest.order_id)
        .where(CommerceBankTransferRequest.source_namespace == source_namespace)
    )
    if allowed_ids is not None:
        btr_stmt = btr_stmt.where(CommerceOrder.fulfilling_location_id.in_(allowed_ids))
    bt_agg = session.execute(btr_stmt).one()

    changed_ids = [str(r[0]) for r in recent_orders]
    top_sig = ",".join(f"{r[0]}@{r[1]}" for r in recent_orders[:4])
    fp = (
        f"o:{int(o_agg[0] or 0)}:{int(o_agg[1] or 0)}:{o_agg[2].isoformat() if o_agg[2] else 'none'}:syn{int(o_agg[3] or 0)}"
        f"|top:{top_sig}"
        f"|sr:{int(sr_agg[0] or 0)}:{sr_agg[1].isoformat() if sr_agg[1] else 'none'}"
        f"|rv:{int(rv_agg[0] or 0)}:{rv_agg[1].isoformat() if rv_agg[1] else 'none'}"
        f"|bt:{int(bt_agg[0] or 0)}:{bt_agg[1].isoformat() if bt_agg[1] else 'none'}"
    )
    return fp, changed_ids


def _poll_admin_orders_tick(
    settings: Settings,
    *,
    source_namespace: str,
    token_hash: str | None,
    fallback_user: AuthUserPublic,
    location_id: str | None,
    last_fingerprint: str | None,
) -> tuple[bool, str | None, dict[str, Any] | None]:
    with session_scope(settings) as session:
        live_user = _load_live_staff_user(
            session,
            source_namespace=source_namespace,
            token_hash=token_hash,
            fallback_user=fallback_user,
        )
        if live_user is None:
            return False, None, None

        try:
            fp, changed_ids = compute_admin_orders_fingerprint(
                session,
                source_namespace=source_namespace,
                current_user=live_user,
                location_id=location_id,
            )
        except AppServiceError:
            return False, None, None

        if last_fingerprint is not None and fp == last_fingerprint:
            return True, fp, None

        return True, fp, {
            "fingerprint": fp,
            "changed_order_ids": changed_ids,
            "ts": _utc_now().isoformat(),
        }


async def stream_admin_orders_sse(
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    raw_access_token: str | None,
    location_id: str | None = None,
    poll_interval_seconds: float = 1.2,
    keepalive_seconds: float = 15.0,
    max_duration_seconds: float = 300.0,
) -> AsyncIterator[str]:
    """Branch-scoped staff/admin SSE stream pushing instant order & review changes."""
    ns = resolve_sales_source_profile(settings).source_namespace
    token_hash = hash_session_token(raw_access_token) if raw_access_token else None
    loop = asyncio.get_running_loop()
    waiter_key, wake_event = GLOBAL_ORDER_REALTIME_BUS.register(
        loop,
        channel="admin",
        source_namespace=ns,
        customer_account_id=None,
    )
    started_at = time.monotonic()
    last_sent_at = started_at
    seq = 0
    last_fp: str | None = None

    try:
        ok, fp, payload = await asyncio.to_thread(
            _poll_admin_orders_tick,
            settings,
            source_namespace=ns,
            token_hash=token_hash,
            fallback_user=current_user,
            location_id=location_id,
            last_fingerprint=None,
        )
        if not ok or payload is None:
            yield 'event: session_revoked\ndata: {"reason":"SESSION_INVALID"}\n\n'
            return

        seq += 1
        last_fp = fp
        yield f"id: {seq}\nevent: connected\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
        last_sent_at = time.monotonic()

        while (time.monotonic() - started_at) < max_duration_seconds:
            try:
                await asyncio.wait_for(wake_event.wait(), timeout=poll_interval_seconds)
            except asyncio.TimeoutError:
                pass
            # Clear BEFORE querying DB so any notify arriving during the query
            # immediately sets the event for the next loop iteration (zero lost wakeups).
            wake_event.clear()

            ok, fp, payload = await asyncio.to_thread(
                _poll_admin_orders_tick,
                settings,
                source_namespace=ns,
                token_hash=token_hash,
                fallback_user=current_user,
                location_id=location_id,
                last_fingerprint=last_fp,
            )
            if not ok:
                yield 'event: session_revoked\ndata: {"reason":"SESSION_INVALID"}\n\n'
                return

            if payload is not None:
                seq += 1
                last_fp = fp
                yield f"id: {seq}\nevent: order_update\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
                last_sent_at = time.monotonic()
            elif (time.monotonic() - last_sent_at) >= keepalive_seconds:
                yield f": keepalive {json.dumps({'ts': _utc_now().isoformat()})}\n\n"
                last_sent_at = time.monotonic()
    except asyncio.CancelledError:
        return
    finally:
        GLOBAL_ORDER_REALTIME_BUS.unregister(waiter_key)
