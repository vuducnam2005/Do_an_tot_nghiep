"""Customer returns of the published snapshot. Every screen, metric, report and export takes its returned amount from here.

Net revenue of a period = goods sold in the period minus returns dated in the period; the sale itself is never rewritten.
"""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import duckdb

_GROUPS = {
    None: "NULL",
    "day": "return_date",
    "week": "CAST(DATE_TRUNC('week', return_date) AS DATE)",
    "month": "CAST(DATE_TRUNC('month', return_date) AS DATE)",
    "year": "CAST(DATE_TRUNC('year', return_date) AS DATE)",
    "product": "product_id",
    "category": "category",
    "channel": "channel",
    "location": "location_id",
}


@dataclass(frozen=True)
class ReturnedGoods:
    revenue: int = 0
    quantity: int = 0
    # Cost that went back into stock. None when part of it was never recorded, so profit after returns is unknown.
    restocked_cogs: int | None = 0
    # The part of the returns whose cost is known, for figures that only look at sales with a known cost.
    cost_covered_revenue: int = 0
    known_restocked_cogs: int = 0
    product_name: str = ""
    category: str = ""


NO_RETURNS = ReturnedGoods()


@dataclass(frozen=True)
class AfterReturns:
    """The figures left once returns are taken off. All None when the snapshot does not hold returns."""

    returned_revenue: int | None = None
    net_revenue: int | None = None
    cogs_after_returns: int | None = None
    gross_profit_after_returns: int | None = None


def after_returns(
    returned: ReturnedGoods | None, *, revenue: int, cost_covered_revenue: int, cogs: int | None
) -> AfterReturns:
    """Damaged goods and goods that never came back keep their cost. Profit needs the cost of every line."""
    if returned is None:
        return AfterReturns()
    net = revenue - returned.revenue
    known = returned.restocked_cogs is not None and cost_covered_revenue == revenue
    if not known or (cogs is None and (revenue > 0 or returned.revenue == 0)):
        return AfterReturns(returned.revenue, net)
    cost = (cogs or 0) - returned.restocked_cogs
    return AfterReturns(returned.revenue, net, cost, net - cost)


def query_returns(
    returns_parquet: Path | None,
    *,
    group_by: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
    product_id: str | None = None,
    channel: str | None = None,
    location_id: str | None = None,
    allowed_channels: tuple[str, ...] | None = None,
    allowed_location_ids: tuple[str, ...] | None = None,
    search_pattern: str | None = None,
) -> dict[Hashable, ReturnedGoods] | None:
    """Returns under the same filters as sales. None when the snapshot was published before returns were included."""
    if returns_parquet is None:
        return None
    conditions, params = ["1 = 1"], []
    for clause, value in (
        ("return_date >= ?", start_date),
        ("return_date <= ?", end_date),
        ("category = ?", category),
        ("product_id = ?", product_id),
        ("TRIM(channel) = ?", channel),
        ("location_id = ?", location_id),
    ):
        if value is not None:
            conditions.append(clause)
            params.append(value)
    for column, allowed in (("TRIM(channel)", allowed_channels), ("location_id", allowed_location_ids)):
        if allowed is not None:
            conditions.append(f"{column} IN ({', '.join('?' for _ in allowed)})" if allowed else "1 = 0")
            params.extend(allowed)
    if search_pattern is not None:
        conditions.append("(LOWER(product_id) LIKE ? ESCAPE '\\' OR LOWER(product_name) LIKE ? ESCAPE '\\')")
        params.extend([search_pattern, search_pattern])
    source = "'" + returns_parquet.as_posix().replace("'", "''") + "'"
    with duckdb.connect(":memory:") as conn:
        rows = conn.execute(
            f"""
            SELECT
                {_GROUPS[group_by]} AS key,
                CAST(SUM(returned_revenue) AS BIGINT),
                CAST(SUM(quantity) AS BIGINT),
                CAST(SUM(restocked_cogs) AS BIGINT),
                COUNT(*) = COUNT(restocked_cogs),
                CAST(COALESCE(SUM(returned_revenue) FILTER (WHERE restocked_cogs IS NOT NULL), 0) AS BIGINT),
                CAST(COALESCE(SUM(restocked_cogs), 0) AS BIGINT),
                MAX(product_name),
                MAX(category)
            FROM read_parquet({source})
            WHERE {" AND ".join(conditions)}
            GROUP BY 1
            """,
            params,
        ).fetchall()
    return {
        r[0]: ReturnedGoods(
            revenue=int(r[1]),
            quantity=int(r[2]),
            restocked_cogs=int(r[3]) if r[4] else None,
            cost_covered_revenue=int(r[5]),
            known_restocked_cogs=int(r[6]),
            product_name=str(r[7]),
            category=str(r[8]),
        )
        for r in rows
    }


def total_returns(returns_parquet: Path | None, **filters: object) -> ReturnedGoods | None:
    found = query_returns(returns_parquet, **filters)  # type: ignore[arg-type]
    return None if found is None else found.get(None, NO_RETURNS)
