"""PostgreSQL-backed SSE realtime event log & live session/membership-verified stream publisher."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from datetime import datetime, timezone
import json
import threading
import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import session_scope
from app.modules.auth.models import AuthSession, AuthUser
from app.modules.auth.service import hash_session_token
from app.modules.messaging.models import MsgParticipant, MsgRealtimeEvent


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class MessagingWakeBus:
    """Lightweight in-process wake signal paired with PostgreSQL durable event cursor."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._version = 0
        self._waiters: set[tuple[asyncio.AbstractEventLoop, asyncio.Event]] = set()

    @property
    def version(self) -> int:
        with self._lock:
            return self._version

    def notify(self) -> None:
        with self._lock:
            self._version += 1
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


GLOBAL_MESSAGING_WAKE_BUS = MessagingWakeBus()


def record_realtime_event_in_tx(
    session: Session,
    *,
    source_namespace: str,
    conversation_id: int | None,
    event_type: str,
    actor_user_id: int | None,
    payload: dict[str, Any],
) -> MsgRealtimeEvent:
    """Persist durable realtime event inside the same transaction as the state change."""
    ev = MsgRealtimeEvent(
        source_namespace=source_namespace,
        conversation_id=conversation_id,
        event_type=event_type,
        actor_user_id=actor_user_id,
        payload_json=json.dumps(payload, ensure_ascii=False, default=str),
        created_at=_utc_now(),
    )
    session.add(ev)
    session.flush()
    return ev


def notify_messaging_subscribers() -> None:
    """Wake all active SSE subscribers strictly AFTER database commit."""
    GLOBAL_MESSAGING_WAKE_BUS.notify()
    from app.modules.realtime.pulse_engine import emit_realtime_pulse

    emit_realtime_pulse("messages_directives", "decisions_alerts")


def _check_session_and_memberships(
    session: Session,
    *,
    token_hash: str,
    user_id: int,
) -> tuple[bool, set[int]]:
    """Re-verify active non-revoked AuthSession and active user conversation memberships."""
    now = _utc_now()
    auth_sess = session.scalar(
        select(AuthSession)
        .join(AuthUser, AuthUser.id == AuthSession.user_id)
        .where(
            AuthSession.token_hash == token_hash,
            AuthSession.user_id == user_id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > now,
            AuthUser.is_active.is_(True),
        )
    )
    if auth_sess is None:
        return False, set()
    active_conv_ids = set(
        session.scalars(
            select(MsgParticipant.conversation_id).where(
                MsgParticipant.user_id == user_id,
                MsgParticipant.is_active.is_(True),
            )
        )
    )
    return True, active_conv_ids


def _poll_events_batch(
    settings: Settings,
    *,
    source_namespace: str,
    token_hash: str,
    user_id: int,
    cursor_id: int,
) -> tuple[bool, list[tuple[int, str, str]], int]:
    """Read new events permitted for user_id after cursor_id while verifying live session."""
    with session_scope(settings) as session:
        session_ok, active_conv_ids = _check_session_and_memberships(
            session,
            token_hash=token_hash,
            user_id=user_id,
        )
        if not session_ok:
            return False, [], cursor_id

        rows = list(
            session.scalars(
                select(MsgRealtimeEvent)
                .where(
                    MsgRealtimeEvent.source_namespace == source_namespace,
                    MsgRealtimeEvent.id > cursor_id,
                )
                .order_by(MsgRealtimeEvent.id.asc())
                .limit(100)
            )
        )
        if not rows:
            return True, [], cursor_id

        next_cursor = rows[-1].id
        permitted_events: list[tuple[int, str, str]] = []
        for row in rows:
            if row.conversation_id is None or row.conversation_id in active_conv_ids:
                permitted_events.append((row.id, row.event_type, row.payload_json))
        return True, permitted_events, next_cursor


async def stream_messaging_sse(
    *,
    settings: Settings,
    source_namespace: str,
    raw_access_token: str,
    user_id: int,
    since_event_id: int,
    max_duration_seconds: float = 300.0,
) -> AsyncIterator[str]:
    """
    Async SSE generator backed by PostgreSQL cursor + in-process wake bus.
    Continuously re-verifies session validity and conversation membership so revoked
    sessions or removed group members stop receiving events immediately.
    """
    token_hash = hash_session_token(raw_access_token)
    cursor_id = max(0, since_event_id)
    loop = asyncio.get_running_loop()
    wake_event = GLOBAL_MESSAGING_WAKE_BUS.register(loop)
    started_at = time.monotonic()
    last_ping_at = started_at

    try:
        # Initial handshake + catch-up
        ok, batch, cursor_id = await asyncio.to_thread(
            _poll_events_batch,
            settings,
            source_namespace=source_namespace,
            token_hash=token_hash,
            user_id=user_id,
            cursor_id=cursor_id,
        )
        if not ok:
            yield "event: session_revoked\ndata: {\"reason\":\"SESSION_INVALID\"}\n\n"
            return

        yield f"event: ready\ndata: {json.dumps({'cursor_id': cursor_id})}\n\n"
        for ev_id, ev_type, payload_json in batch:
            yield f"id: {ev_id}\nevent: {ev_type}\ndata: {payload_json}\n\n"

        while (time.monotonic() - started_at) < max_duration_seconds:
            wake_event.clear()
            try:
                await asyncio.wait_for(wake_event.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                pass

            ok, batch, cursor_id = await asyncio.to_thread(
                _poll_events_batch,
                settings,
                source_namespace=source_namespace,
                token_hash=token_hash,
                user_id=user_id,
                cursor_id=cursor_id,
            )
            if not ok:
                yield "event: session_revoked\ndata: {\"reason\":\"SESSION_INVALID\"}\n\n"
                return

            if batch:
                for ev_id, ev_type, payload_json in batch:
                    yield f"id: {ev_id}\nevent: {ev_type}\ndata: {payload_json}\n\n"
                last_ping_at = time.monotonic()
            elif (time.monotonic() - last_ping_at) >= 15.0:
                yield ": heartbeat\n\n"
                last_ping_at = time.monotonic()
    except asyncio.CancelledError:
        return
    finally:
        GLOBAL_MESSAGING_WAKE_BUS.unregister(loop, wake_event)
