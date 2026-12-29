"""Keeps the business health score ready: it is worked out again only when something it is made from changed."""

from __future__ import annotations

from collections import OrderedDict
from datetime import date
import threading
import time
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.advisor.service import _dsn_fingerprint, _published_sales_fingerprint
from app.modules.alerts.models import AlertEvent
from app.modules.analytics.models import BusinessTarget
from app.modules.anomalies.models import AnomalyDetectorRun, AnomalyEvent
from app.modules.auth.schemas import AuthUserPublic
from app.modules.health.schemas import BusinessHealthOverviewResponse
from app.modules.health.service import get_business_health_overview
from app.modules.inventory.lot_service import business_today_vn
from app.modules.organization.access import resolve_user_location_scope_from_session
from app.modules.organization.branch_ops_models import BranchDailyClosing
from app.modules.products.profitability import user_can_view_cost
from app.modules.recommendations.policy_rows import policy_watermark
from app.modules.sales.profiles import resolve_sales_source_profile

_LOCK = threading.Lock()
# The key follows the database and the published sales; the limit covers the quality files and the forecast model
_TTL_SEC = 600.0
_MAX = 24
_READY: OrderedDict[tuple[Any, ...], tuple[float, BusinessHealthOverviewResponse]] = OrderedDict()


def _signals_watermark(session: Session, *, source_namespace: str) -> tuple[Any, ...]:
    """Targets, alerts, unusual days and closings: what the score reads besides stock, sales and places."""
    parts: list[Any] = [policy_watermark(session, source_namespace=source_namespace)]
    for model, stamp in (
        (BusinessTarget, BusinessTarget.updated_at),
        (AlertEvent, AlertEvent.updated_at),
        (BranchDailyClosing, BranchDailyClosing.updated_at),
        (AnomalyEvent, AnomalyEvent.id),
    ):
        parts.extend(
            session.execute(
                select(func.count(model.id), func.max(stamp)).where(model.source_namespace == source_namespace)
            ).one()
        )
    parts.append(
        session.scalar(
            select(func.max(AnomalyDetectorRun.id)).where(
                AnomalyDetectorRun.source_namespace == source_namespace,
                AnomalyDetectorRun.lifecycle_status == "ACTIVE",
            )
        )
    )
    return tuple(parts)


def read_health_overview(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    window_days: Literal[7, 30, 90] = 30,
    start_date: date | None = None,
    end_date: date | None = None,
    location_id: str | None = None,
) -> BusinessHealthOverviewResponse:
    ns = resolve_sales_source_profile(settings).source_namespace
    # Read again at each request and part of the key: a store taken away from an account closes at once
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    key = (
        _dsn_fingerprint(settings),
        ns,
        scope.has_all_access,
        tuple(sorted(int(pk) for pk in scope.allowed_location_ids)),
        user_can_view_cost(current_user),
        window_days,
        start_date,
        end_date,
        location_id,
        business_today_vn(),
        _published_sales_fingerprint(settings),
        _signals_watermark(session, source_namespace=ns),
    )
    with _LOCK:
        hit = _READY.get(key)
        if hit is not None and time.monotonic() < hit[0]:
            _READY.move_to_end(key)
            return hit[1]
    result = get_business_health_overview(
        session,
        settings=settings,
        current_user=current_user,
        window_days=window_days,
        start_date=start_date,
        end_date=end_date,
        location_id=location_id,
    )
    # The score of the day is part of the history shown next time
    session.commit()
    with _LOCK:
        _READY[key] = (time.monotonic() + _TTL_SEC, result)
        while len(_READY) > _MAX:
            _READY.popitem(last=False)
    return result
