"""Keeps the reorder preview ready: the same question is worked out again only when something it is made from changed."""

from __future__ import annotations

from collections import OrderedDict
import threading
import time
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.ml.scoped import ScopedForecastRepository
from app.modules.advisor.service import _dsn_fingerprint, _published_sales_fingerprint
from app.modules.auth.schemas import AuthUserPublic
from app.modules.inventory.lot_service import business_today_vn
from app.modules.organization.access import resolve_user_location_scope_from_session
from app.modules.products.profitability import hide_cost, user_can_view_cost
from app.modules.recommendations.policy_rows import policy_watermark
from app.modules.replenishment.schemas import ReplenishmentComputationResult, ReplenishmentPolicyRequest
from app.modules.replenishment.service import compute_replenishment_evaluation
from app.modules.sales.profiles import resolve_sales_source_profile

# What the page asks for when it opens: every filter at its default
OPENING_LINES_PER_GROUP = 100

_LOCK = threading.Lock()
_TTL_SEC = 1800.0
_MAX = 24
_READY: OrderedDict[tuple[Any, ...], tuple[float, ReplenishmentComputationResult]] = OrderedDict()


def _forecast_in_use(settings: Settings) -> int | None:
    try:
        return (ScopedForecastRepository(settings=settings).scoped_root / "active_scoped_suite.json").stat().st_mtime_ns
    except OSError:
        return None


def read_replenishment_preview(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: ReplenishmentPolicyRequest,
    lines_per_group: int | None,
) -> ReplenishmentComputationResult:
    """The preview with cost already hidden. Saving a plan never reads this: it works the amounts out itself."""
    ns = resolve_sales_source_profile(settings, None).source_namespace

    def compute() -> ReplenishmentComputationResult:
        return hide_cost(
            current_user,
            compute_replenishment_evaluation(
                session,
                settings=settings,
                current_user=current_user,
                payload=payload,
                lines_per_group=lines_per_group,
            ),
        )

    # Every line of a whole chain is far too much to keep
    if lines_per_group is None:
        return compute()

    # Read again at each request and part of the key: a store taken away from an account closes at once
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    key = (
        _dsn_fingerprint(settings),
        ns,
        scope.has_all_access,
        tuple(sorted(int(pk) for pk in scope.allowed_location_ids)),
        user_can_view_cost(current_user),
        payload.model_dump_json(),
        lines_per_group,
        business_today_vn(),
        _published_sales_fingerprint(settings),
        _forecast_in_use(settings),
        policy_watermark(session, source_namespace=ns),
    )
    with _LOCK:
        hit = _READY.get(key)
        if hit is not None and time.monotonic() < hit[0]:
            _READY.move_to_end(key)
            return hit[1]
    result = compute()
    with _LOCK:
        _READY[key] = (time.monotonic() + _TTL_SEC, result)
        while len(_READY) > _MAX:
            _READY.popitem(last=False)
    return result
