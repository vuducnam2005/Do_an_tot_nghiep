"""The window every figure on the home and analysis screens is counted over."""

from __future__ import annotations

from datetime import date

import pytest

from app.modules.analytics.profit_overview import _period
from app.modules.analytics.schemas import DateRange

KNOWN = DateRange(start_date=date(2026, 9, 3), end_date=date(2026, 12, 24))


@pytest.mark.parametrize(
    ("asked", "first", "last"),
    [
        ({}, date(2026, 9, 3), date(2026, 12, 24)),
        ({"last_days": 7}, date(2026, 12, 18), date(2026, 12, 24)),
        ({"last_days": 1}, date(2026, 12, 24), date(2026, 12, 24)),
        ({"month_to_date": True}, date(2026, 12, 1), date(2026, 12, 24)),
        ({"month_to_date": True, "last_days": 7}, date(2026, 12, 1), date(2026, 12, 24)),
        ({"month_to_date": True, "end": date(2026, 11, 10)}, date(2026, 11, 1), date(2026, 11, 10)),
        (
            {"month_to_date": True, "start": date(2026, 12, 20), "end": date(2026, 12, 22)},
            date(2026, 12, 20),
            date(2026, 12, 22),
        ),
    ],
)
def test_period(asked: dict, first: date, last: date) -> None:
    options = {"start": None, "end": None, "last_days": None, "month_to_date": False, **asked}
    period = _period(KNOWN, **options)
    assert period is not None
    assert (period.start_date, period.end_date) == (first, last)


def test_no_sales_and_a_start_after_the_last_sale_give_no_period() -> None:
    assert _period(None, None, None, 7, False) is None
    assert _period(KNOWN, date(2027, 1, 5), None, None, False) is None
