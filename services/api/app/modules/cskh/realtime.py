"""PostgreSQL-backed SSE realtime stream for isolated CSKH module.

Re-verifies live customer/staff sessions AND current branch/manage_all assignment on every poll
so revoked sessions or reassigned conversations lose stream access immediately.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from datetime import datetime, timezone
import hashlib
import json
import threading
import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import session_scope
from app.modules.auth.models import AuthSession, AuthUser
from app.modules.auth.schemas import AuthUserPublic, get_permissions_for_role
from app.modules.auth.service import hash_session_token
from app.modules.commerce.models import StorefrontCustomerAccount, StorefrontCustomerSession
from app.modules.cskh.models import CskhConversation, CskhRealtimeEvent
from app.modules.organization.access import resolve_user_location_scope_from_session


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class _CskhWakeBus:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._waiters: set[tuple[asyncio.AbstractEventLoop, asyncio.Event]] = set()

    def notify(self) -> None:
        with self._lock:
            snapshot = list(self._waiters)
        for loop, ev in snapshot:
            if not loop.is_closed():
                try:
                    loop.call_soon_threadsafe(ev.set)
                except RuntimeError:
                    pass

    def register(self, loop: asyncio.AbstractEventLoop) -> asyncio.Event:
        ev = asyncio.Event()
        with self._lock:
            self._waiters.add((loop, ev))
        return ev

    def unregister(self, loop: asyncio.AbstractEventLoop, ev: asyncio.Event) -> None:
        with self._lock:
            self._waiters.discard((loop, ev))


GLOBAL_CSKH_WAKE_BUS = _CskhWakeBus()


def record_cskh_event_in_tx(
    session: Session,
    *,
    source_namespace: str,
    conversation_id: int,
    audience: str,
    event_type: str,
    payload: dict[str, Any],
) -> CskhRealtimeEvent:
    ev = CskhRealtimeEvent(
        source_namespace=source_namespace,
        conversation_id=conversation_id,
        audience=audience,
        event_type=event_type,
        payload_json=json.dumps(payload, ensure_ascii=False, default=str),
        created_at=_utc_now(),
    )
    session.add(ev)
    session.flush()
    return ev


def notify_cskh_subscribers() -> None:
    GLOBAL_CSKH_WAKE_BUS.notify()
    from app.modules.realtime.pulse_engine import emit_realtime_pulse

    emit_realtime_pulse("cskh")


def _poll_customer_events(
    settings: Settings,
    *,
    source_namespace: str,
    token_hash: str,
    customer_id: int,
    cursor_id: int,
) -> tuple[bool, list[tuple[int, str, str]], int]:
    now = _utc_now()
    with session_scope(settings) as session:
        sess = session.scalar(
            select(StorefrontCustomerSession)
            .join(StorefrontCustomerAccount, StorefrontCustomerAccount.id == StorefrontCustomerSession.customer_account_id)
            .where(
                StorefrontCustomerSession.token_hash == token_hash,
                StorefrontCustomerSession.customer_account_id == customer_id,
                StorefrontCustomerSession.revoked_at.is_(None),
                StorefrontCustomerSession.expires_at > now,
                StorefrontCustomerAccount.status == "ACTIVE",
            )
        )
        if sess is None:
            return False, [], cursor_id
        owned_conv_ids = set(
            session.scalars(
                select(CskhConversation.id).where(
                    CskhConversation.source_namespace == source_namespace,
                    CskhConversation.customer_account_id == customer_id,
                )
            )
        )
        rows = list(
            session.scalars(
                select(CskhRealtimeEvent)
                .where(
                    CskhRealtimeEvent.source_namespace == source_namespace,
                    CskhRealtimeEvent.id > cursor_id,
                    CskhRealtimeEvent.audience == "BOTH",
                )
                .order_by(CskhRealtimeEvent.id.asc())
                .limit(100)
            )
        )
        if not rows:
            return True, [], cursor_id
        next_cursor = rows[-1].id
        batch = [
            (r.id, r.event_type, r.payload_json)
            for r in rows
            if r.conversation_id in owned_conv_ids
        ]
        return True, batch, next_cursor


def _poll_staff_events(
    settings: Settings,
    *,
    source_namespace: str,
    token_hash: str,
    user_id: int,
    cursor_id: int,
) -> tuple[bool, list[tuple[int, str, str]], int]:
    now = _utc_now()
    with session_scope(settings) as session:
        row = session.execute(
            select(AuthSession, AuthUser)
            .join(AuthUser, AuthUser.id == AuthSession.user_id)
            .where(
                AuthSession.token_hash == token_hash,
                AuthSession.user_id == user_id,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > now,
                AuthUser.is_active.is_(True),
            )
        ).first()
        if row is None:
            return False, [], cursor_id
        _, user = row
        from app.modules.auth.service import build_auth_user_public

        principal = build_auth_user_public(
            session,
            user,
            source_namespace=source_namespace,
        )
        if not principal.is_admin and "cskh:use" not in principal.permissions:
            return False, [], cursor_id
        can_all = bool(
            (principal.is_admin or "cskh:manage_all" in principal.permissions)
            and principal.location_access_mode == "ALL_LOCATIONS"
        )
        allowed_loc_ids: set[int] = set()
        if not can_all:
            scope = resolve_user_location_scope_from_session(
                session, current_user=principal, source_namespace=source_namespace
            )
            allowed_loc_ids = set(scope.allowed_location_ids)

        rows = list(
            session.scalars(
                select(CskhRealtimeEvent)
                .where(
                    CskhRealtimeEvent.source_namespace == source_namespace,
                    CskhRealtimeEvent.id > cursor_id,
                )
                .order_by(CskhRealtimeEvent.id.asc())
                .limit(100)
            )
        )
        if not rows:
            return True, [], cursor_id
        next_cursor = rows[-1].id
        if can_all:
            return True, [(r.id, r.event_type, r.payload_json) for r in rows], next_cursor
        if not allowed_loc_ids:
            return True, [], next_cursor
        conv_ids = {r.conversation_id for r in rows}
        permitted_conv_ids = set(
            session.scalars(
                select(CskhConversation.id).where(
                    CskhConversation.id.in_(conv_ids),
                    CskhConversation.location_id.in_(allowed_loc_ids),
                )
            )
        )
        batch = [
            (r.id, r.event_type, r.payload_json)
            for r in rows
            if r.conversation_id in permitted_conv_ids
        ]
        return True, batch, next_cursor


async def stream_customer_cskh_sse(
    *,
    settings: Settings,
    source_namespace: str,
    raw_token: str,
    customer_id: int,
    since_event_id: int = 0,
    max_duration_seconds: float = 300.0,
) -> AsyncIterator[str]:
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    cursor_id = max(0, since_event_id)
    loop = asyncio.get_running_loop()
    wake_ev = GLOBAL_CSKH_WAKE_BUS.register(loop)
    started = time.monotonic()
    last_ping = started
    try:
        ok, batch, cursor_id = await asyncio.to_thread(
            _poll_customer_events, settings, source_namespace=source_namespace, token_hash=token_hash, customer_id=customer_id, cursor_id=cursor_id
        )
        if not ok:
            yield "event: session_revoked\ndata: {\"reason\":\"SESSION_INVALID\"}\n\n"
            return
        yield f"event: ready\ndata: {json.dumps({'cursor_id': cursor_id})}\n\n"
        for ev_id, ev_type, payload in batch:
            yield f"id: {ev_id}\nevent: {ev_type}\ndata: {payload}\n\n"
        while (time.monotonic() - started) < max_duration_seconds:
            wake_ev.clear()
            try:
                await asyncio.wait_for(wake_ev.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                pass
            ok, batch, cursor_id = await asyncio.to_thread(
                _poll_customer_events, settings, source_namespace=source_namespace, token_hash=token_hash, customer_id=customer_id, cursor_id=cursor_id
            )
            if not ok:
                yield "event: session_revoked\ndata: {\"reason\":\"SESSION_INVALID\"}\n\n"
                return
            if batch:
                for ev_id, ev_type, payload in batch:
                    yield f"id: {ev_id}\nevent: {ev_type}\ndata: {payload}\n\n"
                last_ping = time.monotonic()
            elif (time.monotonic() - last_ping) >= 15.0:
                yield ": heartbeat\n\n"
                last_ping = time.monotonic()
    except asyncio.CancelledError:
        return
    finally:
        GLOBAL_CSKH_WAKE_BUS.unregister(loop, wake_ev)


async def stream_staff_cskh_sse(
    *,
    settings: Settings,
    source_namespace: str,
    raw_token: str,
    user_id: int,
    since_event_id: int = 0,
    max_duration_seconds: float = 300.0,
) -> AsyncIterator[str]:
    token_hash = hash_session_token(raw_token)
    cursor_id = max(0, since_event_id)
    loop = asyncio.get_running_loop()
    wake_ev = GLOBAL_CSKH_WAKE_BUS.register(loop)
    started = time.monotonic()
    last_ping = started
    try:
        ok, batch, cursor_id = await asyncio.to_thread(
            _poll_staff_events, settings, source_namespace=source_namespace, token_hash=token_hash, user_id=user_id, cursor_id=cursor_id
        )
        if not ok:
            yield "event: session_revoked\ndata: {\"reason\":\"SESSION_INVALID\"}\n\n"
            return
        yield f"event: ready\ndata: {json.dumps({'cursor_id': cursor_id})}\n\n"
        for ev_id, ev_type, payload in batch:
            yield f"id: {ev_id}\nevent: {ev_type}\ndata: {payload}\n\n"
        while (time.monotonic() - started) < max_duration_seconds:
            wake_ev.clear()
            try:
                await asyncio.wait_for(wake_ev.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                pass
            ok, batch, cursor_id = await asyncio.to_thread(
                _poll_staff_events, settings, source_namespace=source_namespace, token_hash=token_hash, user_id=user_id, cursor_id=cursor_id
            )
            if not ok:
                yield "event: session_revoked\ndata: {\"reason\":\"SESSION_INVALID\"}\n\n"
                return
            if batch:
                for ev_id, ev_type, payload in batch:
                    yield f"id: {ev_id}\nevent: {ev_type}\ndata: {payload}\n\n"
                last_ping = time.monotonic()
            elif (time.monotonic() - last_ping) >= 15.0:
                yield ": heartbeat\n\n"
                last_ping = time.monotonic()
    except asyncio.CancelledError:
        return
    finally:
        GLOBAL_CSKH_WAKE_BUS.unregister(loop, wake_ev)
