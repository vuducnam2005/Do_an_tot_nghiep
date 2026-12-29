"""A hole in the sales history, and a forecast that is a few sales old: say so, never fill in zeros."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

from app.ml.scoped import (
    MAX_FORECAST_AGE_DAYS,
    SPLIT_CONFIG_BY_HORIZON,
    ScopedForecastRepository,
    _still_usable,
    _usable_stretch,
    extract_snapshot_series_catalog,
    run_scoped_forecast_suite,
)
from app.ml.source import pin_active_snapshot
from tests.ml.test_forecast_33b import _build_synthetic_lakehouse_33b

FIRST = date(2026, 1, 1)
NEEDED = SPLIT_CONFIG_BY_HORIZON[7].minimum_required_days


def _days(first: date, count: int) -> list[date]:
    return [first + timedelta(days=i) for i in range(count)]


def test_the_latest_long_enough_stretch_is_used() -> None:
    whole = _days(FIRST, 30)
    assert _usable_stretch(whole, closed=set(), fallback_to_latest=False) == ((whole[0], whole[-1]), 0)

    # Two stray sales three weeks after a long history: the history counts, the strays do not
    long, stray = _days(FIRST, NEEDED), _days(FIRST + timedelta(days=NEEDED + 21), 1)
    assert _usable_stretch(long + stray, closed=set(), fallback_to_latest=False) == ((long[0], long[-1]), 21)

    # The same hole explained by the calendar is no hole
    closed = set(_days(long[-1] + timedelta(days=1), 21))
    assert _usable_stretch(long + stray, closed=closed, fallback_to_latest=False) == ((long[0], stray[0]), 0)

    # Nothing long enough: training gets nothing, a reader still sees the latest stretch
    short = _days(FIRST, 5) + _days(FIRST + timedelta(days=10), 5)
    assert _usable_stretch(short, closed=set(), fallback_to_latest=False)[0] is None
    assert _usable_stretch(short, closed=set(), fallback_to_latest=True)[0] == (short[5], short[-1])


def test_a_forecast_after_a_hole_uses_only_the_unbroken_days(tmp_path: Path) -> None:
    hole = FIRST + timedelta(days=20)
    settings = _build_synthetic_lakehouse_33b(tmp_path, total_days=20 + 1 + NEEDED + 10, drop_dates={hole})
    catalog = extract_snapshot_series_catalog(pin_active_snapshot(settings), settings=settings)
    assert catalog.skipped_days == 20
    assert catalog.store_start == hole + timedelta(days=1)
    days = catalog.overall_series.df
    assert len(days) == NEEDED + 10 and (days["revenue"] > 0).all(), "a missing day must not become a zero"

    run_scoped_forecast_suite(
        settings=settings, scopes=("overall",), horizons=(7,), targets=("revenue",), max_folds=2, hgbr_max_iter=5
    )
    latest = ScopedForecastRepository(settings=settings).get_scoped_latest(scope_type="overall", horizon=7)
    assert latest.status == "READY" and len(latest.predictions) == 7
    assert "20 ngày bán" in (latest.readiness_message_vi or "")


def test_an_older_forecast_stays_visible_for_a_week_and_only_for_the_same_shop() -> None:
    made = date(2026, 12, 18)
    suite = {"store_period_end": made.isoformat(), "source_namespace": "shop", "data_classification": "DEMO_SYNTHETIC_DATA"}
    snapshot = SimpleNamespace(manifest=SimpleNamespace(source_namespace="shop", data_classification="DEMO_SYNTHETIC_DATA"))
    other_shop = SimpleNamespace(manifest=SimpleNamespace(source_namespace="other", data_classification="DEMO_SYNTHETIC_DATA"))

    assert _still_usable(suite, snapshot=snapshot, last_day=made + timedelta(days=MAX_FORECAST_AGE_DAYS))
    assert not _still_usable(suite, snapshot=snapshot, last_day=made + timedelta(days=MAX_FORECAST_AGE_DAYS + 1))
    assert not _still_usable(suite, snapshot=snapshot, last_day=made - timedelta(days=1))
    assert not _still_usable(suite, snapshot=snapshot, last_day=None)
    assert not _still_usable(suite, snapshot=other_shop, last_day=made)
    assert not _still_usable({**suite, "store_period_end": None}, snapshot=snapshot, last_day=made)
