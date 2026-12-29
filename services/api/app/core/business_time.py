"""The business day of the shops. Moments are stored in UTC; reports count days in Vietnam time (UTC+7, no DST)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

VIETNAM_TZ = timezone(timedelta(hours=7))


def vietnam_date(moment: datetime) -> date:
    """Vietnam calendar day of a stored moment (a value without a timezone is UTC)."""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(VIETNAM_TZ).date()


def vietnam_today() -> date:
    return vietnam_date(datetime.now(timezone.utc))
