"""Keeps the heavy pages (decisions, advisor, reorder proposals) ready, so nobody waits for them when they open one.

A background thread looks every few seconds at what they are made from. When something changed it works them out
again for the accounts that are signed in; otherwise a look costs a few short queries per view. It shares one
processor with the requests, so each piece of work first waits for a moment in which nobody is loading a page.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
import logging
import threading
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import session_scope
from app.modules.advisor.service import get_advisor_overview
from app.modules.auth.models import AuthSession, AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.auth.service import build_auth_user_public
from app.modules.health.ready import read_health_overview
from app.modules.products.profitability import user_can_view_cost
from app.modules.recommendations.policy_rows import load_policy_data
from app.modules.replenishment.ready import OPENING_LINES_PER_GROUP, read_replenishment_preview
from app.modules.replenishment.schemas import ReplenishmentPolicyRequest
from app.modules.sales.profiles import resolve_sales_source_profile

logger = logging.getLogger(__name__)

LOOK_EVERY_SEC = 20.0
# While stock keeps changing the work would never end: rest four times as long as it took, people come first
REST_PER_WORK = 4.0
MAX_VIEWS = 12
# A page sends its requests within a second or two; a busy shop must still get its figures prepared
QUIET_SEC = 1.5
MAX_WAIT_SEC = 15.0
_NEEDED = {"decisions:view", "inventory:view"}
_last_visit = 0.0


def note_visit() -> None:
    """Called when a request comes in and when its answer leaves."""
    global _last_visit
    _last_visit = time.monotonic()


def signed_in_viewers(settings: Settings) -> list[AuthUserPublic]:
    """One account for each different view of the board among those with a live session."""
    ns = resolve_sales_source_profile(settings).source_namespace
    found: dict[tuple[object, ...], AuthUserPublic] = {}
    with session_scope(settings) as session:
        users = session.scalars(
            select(AuthUser)
            .where(
                AuthUser.is_active.is_(True),
                AuthUser.sessions.any(
                    AuthSession.revoked_at.is_(None) & (AuthSession.expires_at > datetime.now(timezone.utc))
                ),
            )
            .order_by(AuthUser.id)
        )
        for user in users:
            viewer = build_auth_user_public(session, user, source_namespace=ns)
            if viewer.must_change_password or not _NEEDED.issubset(viewer.permissions):
                continue
            view = (
                viewer.location_access_mode,
                tuple(sorted(place.location_id for place in viewer.assigned_locations)),
                user_can_view_cost(viewer),
                "analytics:view" in viewer.permissions,
                "decisions:propose" in viewer.permissions,
            )
            found.setdefault(view, viewer)
            if len(found) >= MAX_VIEWS:
                break
    return list(found.values())


def _prepare_preview(session: Session, *, settings: Settings, current_user: AuthUserPublic) -> None:
    read_replenishment_preview(
        session,
        settings=settings,
        current_user=current_user,
        payload=ReplenishmentPolicyRequest(),
        lines_per_group=OPENING_LINES_PER_GROUP,
    )


def warm_once(
    settings: Settings,
    *,
    stopped: Callable[[], bool] = lambda: False,
    let_people_go_first: Callable[[], None] = lambda: None,
) -> int:
    """Makes sure every signed-in view has its figures; returns how many were looked at."""
    looked = 0
    for viewer in signed_in_viewers(settings):
        work: list[Callable[..., object]] = [load_policy_data, _prepare_preview]
        if "analytics:view" in viewer.permissions:
            work += [get_advisor_overview, read_health_overview]
        try:
            for prepare in work:
                let_people_go_first()
                if stopped():
                    return looked
                with session_scope(settings) as session:
                    prepare(session, settings=settings, current_user=viewer)
            looked += 1
        except Exception as exc:  # one account that cannot be served must not stop the others
            logger.warning("policy_board_warm_failed: %s", type(exc).__name__)
    return looked


class PolicyBoardWarmer:
    def __init__(self, settings_provider: Callable[[], Settings]) -> None:
        self._settings_provider = settings_provider
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._waited = 0.0

    def start(self) -> None:
        settings = self._settings_provider()
        if not settings.platform_job_worker_enabled or not settings.database_url.strip():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="policy-board-warmer", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
        self._thread = None

    def _let_people_go_first(self) -> None:
        came = time.monotonic()
        while (now := time.monotonic()) < min(_last_visit + QUIET_SEC, came + MAX_WAIT_SEC):
            if self._stop.wait(min(_last_visit + QUIET_SEC, came + MAX_WAIT_SEC) - now):
                break
        self._waited += time.monotonic() - came

    def _run(self) -> None:
        while not self._stop.is_set():
            began, self._waited = time.monotonic(), 0.0
            try:
                warm_once(
                    self._settings_provider(),
                    stopped=self._stop.is_set,
                    let_people_go_first=self._let_people_go_first,
                )
            except Exception as exc:
                logger.warning("policy_board_warm_failed: %s", type(exc).__name__)
            self._stop.wait(max(LOOK_EVERY_SEC, (time.monotonic() - began - self._waited) * REST_PER_WORK))
