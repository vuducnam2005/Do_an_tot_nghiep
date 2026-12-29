"""One calculation of what the business earned, after customer returns.

The dashboard, the analysis screen, the reports, the branch cards and the Excel files all read it, so the same
period shows the same revenue and the same profit everywhere.
"""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass, field
from datetime import date, timedelta

import duckdb
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.business_time import vietnam_today
from app.core.config import Settings
from app.core.errors import AnalyticsValidationError, LocationAccessDeniedError
from app.data_pipeline.duckdb_rows import insert_rows
from app.modules.analytics.live_overlay import (
    compute_overlay_cutoff,
    load_live_returns_overlay_rows,
    load_live_sales_overlay_rows,
)
from app.modules.analytics.profit_schemas import (
    ProfitBranch,
    ProfitCategory,
    ProfitChange,
    ProfitFigures,
    ProfitGrain,
    ProfitOverviewResponse,
    ProfitPlace,
    ProfitPoint,
    ProfitProduct,
)
from app.modules.analytics.repository import (
    AnalyticsDataRepository,
    _normalize_filter_text,
    _sql_literal,
    _validate_date_range,
    resolve_analytics_repository,
)
from app.modules.analytics.returns import NO_RETURNS, ReturnedGoods, query_returns
from app.modules.analytics.schemas import DateRange
from app.modules.auth.schemas import AuthUserPublic
from app.modules.metrics.registry import compute_pct_change
from app.modules.metrics.schemas import MetricCompareMode
from app.modules.metrics.service import (
    _bucket_bounds_and_label,
    _overlap_days,
    _python_bucket_start,
    _resolve_comparison_window,
    _resolve_source,
    _ResolvedMetricSource,
)
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgChannelLocationMapping, OrgLocation
from app.modules.products.models import Product
from app.modules.products.profitability import user_can_view_cost
from app.modules.products.repository import load_primary_media_by_product
from app.modules.sales.profiles import resolve_sales_source_profile

LISTED_PRODUCTS = 10
# Same lines as the decision board: under 15% is thin, and one basket says little about a price
THIN_MARGIN_PCT = 15.0
THIN_MARGIN_MIN_ORDERS = 2
NO_STORE_NAME_VI = "Chưa xác định cơ sở"


@dataclass(frozen=True)
class _Sold:
    revenue: int = 0
    orders: int = 0
    units: int = 0
    cogs: int | None = None
    covered_revenue: int = 0
    name: str = ""
    category: str = ""
    products: int = 0


@dataclass(frozen=True)
class _Filters:
    category: str | None
    product_id: str | None
    channel: str | None
    location_id: str | None
    allowed_locations: tuple[str, ...] | None


@dataclass
class ProfitData:
    """The complete result; the API sends the short product lists, the Excel files write every product."""

    response: ProfitOverviewResponse
    products: list[ProfitProduct] = field(default_factory=list)


def get_profit_overview(session: Session | None, **options: object) -> ProfitOverviewResponse:
    return compute_profit_overview(session, **options).response  # type: ignore[arg-type]


def compute_profit_overview(
    session: Session | None,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    start_date: date | None = None,
    end_date: date | None = None,
    last_days: int | None = None,
    month_to_date: bool = False,
    location_id: str | None = None,
    category: str | None = None,
    product_id: str | None = None,
    channel: str | None = None,
    compare_mode: MetricCompareMode = "previous_period",
    grain: ProfitGrain = "day",
    repository: AnalyticsDataRepository | None = None,
) -> ProfitData:
    """`last_days` and `month_to_date` end on the last day with recorded sales; given dates win over both."""
    _validate_date_range(start_date, end_date)
    ns = resolve_sales_source_profile(settings).source_namespace
    scope, places, open_stores, place_by_channel = _load_places(session, ns=ns, current_user=current_user)
    chosen = _normalize_filter_text(location_id)
    if chosen is not None:
        assert_location_id_permitted(scope, chosen)
        if places and chosen not in places:
            raise AnalyticsValidationError("Không tìm thấy cơ sở này trong hệ thống.")
    elif not scope.has_all_access and len(scope.allowed_location_public_ids) == 1:
        chosen = scope.allowed_location_public_ids[0]

    source = _resolve_source(repository or resolve_analytics_repository(settings))
    can_view_cost = user_can_view_cost(current_user)
    known = source.available_date_range
    today_vn = vietnam_today()

    # Overlay committed PostgreSQL sales & returns for recent/today dates not yet in Parquet
    # so EVERY filter (Hôm nay, 7 ngày, 30 ngày, 90 ngày, Tháng này, Tùy chọn) always includes today's live data!
    overlay_cutoff = compute_overlay_cutoff(known.end_date if known else None)
    live_sales_rows, live_min, live_max = load_live_sales_overlay_rows(
        session, settings=settings, min_date=overlay_cutoff
    )
    live_return_rows = load_live_returns_overlay_rows(
        session, settings=settings, min_date=overlay_cutoff
    )
    if live_min is not None and live_max is not None:
        if known is None:
            known = DateRange(start_date=live_min, end_date=live_max)
        else:
            known = DateRange(
                start_date=min(known.start_date, live_min),
                end_date=max(known.end_date, live_max),
            )
    # In live operation (when recorded sales are within the past 7 days of today), ensure today is always
    # part of the active selectable range so all presets (7/30/month/custom) reach today seamlessly.
    if (
        session is not None
        and known is not None
        and known.end_date < today_vn
        and (today_vn - known.end_date).days <= 7
    ):
        known = DateRange(start_date=known.start_date, end_date=today_vn)

    period = _period(known, start_date, end_date, last_days, month_to_date)
    filters = _Filters(
        category=_normalize_filter_text(category),
        product_id=_normalize_filter_text(product_id),
        channel=_normalize_filter_text(channel),
        location_id=chosen,
        allowed_locations=None if scope.has_all_access else scope.allowed_location_public_ids,
    )

    earlier: DateRange | None = None
    complete = False
    if compare_mode != "none" and period is not None and known is not None:
        window = _resolve_comparison_window(period, compare_mode)
        overlap = _overlap_days(window, known)
        if overlap:
            earlier = window
            complete = overlap == (window.end_date - window.start_date).days + 1

    has_effective_costs = source.has_cost_columns or any(r[8] is not None for r in live_sales_rows)
    names: dict[str | None, dict[Hashable, tuple[str, str, int]]] = {}
    with duckdb.connect(":memory:") as conn:
        _register_sales(conn, source, place_by_channel, live_sales_rows=live_sales_rows)
        if period is not None:
            _keep_days(conn, [period, *([earlier] if earlier else [])])

        def read(by: str | None, window: DateRange | None) -> dict[Hashable, ProfitFigures]:
            """Figures of one window, grouped by `by`; also keeps the names that belong to each group."""
            sold = _query_sales(conn, by=by, window=window, filters=filters)
            back = _query_returned(
                source,
                by=by,
                window=window,
                filters=filters,
                place_by_channel=place_by_channel,
                live_return_rows=live_return_rows,
            )
            for key in set(back or {}) - set(sold):
                sold[key] = _Sold(name=back[key].product_name, category=back[key].category)  # type: ignore[index]
            names[by] = {key: (row.name, row.category, row.products) for key, row in sold.items()}
            return {
                key: _figures(
                    row,
                    None if back is None else back.get(key, NO_RETURNS),
                    can_view_cost=can_view_cost,
                    has_costs=has_effective_costs,
                )
                for key, row in sold.items()
            }

        totals = read(None, period).get(None, ProfitFigures())
        by_bucket = read(grain, period)
        by_place = read("location", period)
        by_category = read("category", period)
        category_names = names["category"]
        by_product = read("product", period)
        product_names = names["product"]
        before = read(None, earlier).get(None, ProfitFigures()) if earlier else None
        before_bucket = read(grain, earlier) if earlier else {}
        before_place = read("location", earlier) if earlier else {}
        before_product = read("product", earlier) if earlier else {}

    def share(part: int | None, whole: int | None) -> float | None:
        return round(part * 100 / whole, 2) if part is not None and whole is not None and whole > 0 else None

    branches = []
    for key, row in by_place.items():
        place = places.get(str(key)) if key else None
        past = before_place.get(key, ProfitFigures()) if earlier else None
        branches.append(
            ProfitBranch(
                **row.model_dump(),
                location_id=place.location_id if place else (str(key) if key else None),
                location_code=place.location_code if place else (str(key) if key else "—"),
                location_name=place.location_name if place else (str(key) if key else NO_STORE_NAME_VI),
                revenue_share_pct=share(row.net_revenue, totals.net_revenue) or 0.0,
                profit_share_pct=share(row.gross_profit, totals.gross_profit),
                previous=_change(row, past) if past is not None else None,
            )
        )
    # Every open store is listed, also the one that sold nothing in this period
    listed = {branch.location_id for branch in branches}
    for place in open_stores:
        if place.location_id in listed or (chosen is not None and place.location_id != chosen):
            continue
        past = before_place.get(place.location_id, ProfitFigures()) if earlier else None
        branches.append(
            ProfitBranch(
                **place.model_dump(), previous=_change(ProfitFigures(), past) if past is not None else None
            )
        )
    branches.sort(key=lambda b: (b.location_id is None, -b.net_revenue, b.location_code))

    categories = [
        ProfitCategory(
            **row.model_dump(),
            category=str(key),
            product_count=category_names[key][2],
            revenue_share_pct=share(row.net_revenue, totals.net_revenue) or 0.0,
            profit_share_pct=share(row.gross_profit, totals.gross_profit),
        )
        for key, row in by_category.items()
    ]
    categories.sort(key=lambda c: (-c.net_revenue, c.category))

    products = []
    for key, row in by_product.items():
        past = before_product.get(key) if earlier else None
        products.append(
            ProfitProduct(
                **row.model_dump(),
                product_id=str(key),
                product_name=product_names[key][0],
                category=product_names[key][1],
                revenue_share_pct=share(row.net_revenue, totals.net_revenue) or 0.0,
                growth_pct=compute_pct_change(row.net_revenue, past.net_revenue)[0] if past else None,
            )
        )
    products.sort(key=lambda p: (-p.net_revenue, p.product_name))
    if session is not None:
        _add_catalogue_facts(session, ns=ns, products=products)

    earning = [p for p in products if p.gross_profit is not None]
    top_profit = sorted((p for p in earning if p.gross_profit > 0), key=lambda p: (-p.gross_profit, p.product_name))
    attention = sorted((p for p in earning if is_poor_earner(p)), key=lambda p: (p.gross_margin_pct, p.product_name))
    return ProfitData(
        response=ProfitOverviewResponse(
            data_classification=source.data_mode,
            is_demo=source.is_demo,
            snapshot_id=source.snapshot_id,
            updated_at=source.updated_at,
            currency=source.currency,
            can_view_cost=can_view_cost,
            can_view_all_stores=scope.has_all_access,
            selected=places.get(chosen) if chosen else None,
            stores=open_stores,
            categories_available=list(source.available_categories),
            available_range=known,
            period=period,
            comparison_period=earlier,
            comparison_is_complete=complete,
            compare_mode=compare_mode,
            grain=grain,
            totals=totals,
            previous=_change(totals, before) if before is not None else None,
            points=_points(by_bucket, before_bucket, period=period, earlier=earlier, grain=grain),
            branches=branches,
            categories=categories,
            product_count=len(products),
            best_sellers=products[:LISTED_PRODUCTS],
            top_profit=top_profit[:LISTED_PRODUCTS],
            needs_attention=attention[:LISTED_PRODUCTS],
            needs_attention_count=len(attention),
        ),
        products=products,
    )


def is_poor_earner(product: ProfitProduct) -> bool:
    if product.gross_margin_pct is None:
        return False
    if product.gross_margin_pct < 0:
        return True
    return product.gross_margin_pct < THIN_MARGIN_PCT and product.orders_count >= THIN_MARGIN_MIN_ORDERS


def _load_places(
    session: Session | None, *, ns: str, current_user: AuthUserPublic
) -> tuple[UserLocationScope, dict[str, ProfitPlace], list[ProfitPlace], dict[str, str]]:
    """The caller's scope, every place inside it, the open stores, and the store each old sales channel stands for."""
    if session is None:
        everywhere = UserLocationScope(
            enforced=False,
            has_all_access=True,
            location_access_mode="ALL_LOCATIONS",
            allowed_location_ids=(),
            allowed_location_public_ids=(),
            allowed_location_names=(),
            allowed_inventory_location_names=(),
            allowed_sales_channels=None,
        )
        return everywhere, {}, [], {}
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    if not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()
    places: dict[str, ProfitPlace] = {}
    open_stores: list[ProfitPlace] = []
    public_ids: dict[int, str] = {}
    for loc in session.scalars(
        select(OrgLocation).where(OrgLocation.source_namespace == ns, OrgLocation.is_system_unknown.is_(False))
    ):
        public_ids[loc.id] = loc.public_id
        if not scope.has_all_access and loc.public_id not in scope.allowed_location_public_ids:
            continue
        place = ProfitPlace(
            location_id=loc.public_id, location_code=loc.location_code, location_name=loc.location_name
        )
        places[place.location_id] = place
        if loc.location_type == "STORE" and loc.status == "ACTIVE":
            open_stores.append(place)
    open_stores.sort(key=lambda p: p.location_code)
    by_channel = {
        mapping.legacy_channel.strip(): public_ids[mapping.location_id]
        for mapping in session.scalars(
            select(OrgChannelLocationMapping).where(
                OrgChannelLocationMapping.source_namespace == ns,
                OrgChannelLocationMapping.mapping_status == "VERIFIED",
            )
        )
        if mapping.location_id in public_ids
    }
    return scope, places, open_stores, by_channel


def _period(
    known: DateRange | None, start: date | None, end: date | None, last_days: int | None, month_to_date: bool
) -> DateRange | None:
    if known is None:
        return None
    last = end or known.end_date
    if start is not None:
        first = start
    elif month_to_date:
        first = last.replace(day=1)
    elif last_days is not None:
        first = last - timedelta(days=last_days - 1)
    else:
        first = known.start_date
    return DateRange(start_date=first, end_date=last) if first <= last else None


def _register_sales(
    conn: duckdb.DuckDBPyConnection,
    source: _ResolvedMetricSource,
    place_by_channel: dict[str, str],
    *,
    live_sales_rows: list[tuple[object, ...]] | None = None,
) -> None:
    """One view combining published Parquet/CSV with uncommitted-to-Parquet live PostgreSQL sales (zero double-counting)."""
    conn.execute("CREATE TABLE channel_place (channel VARCHAR, location_id VARCHAR)")
    if place_by_channel:
        insert_rows(conn, "channel_place", list(place_by_channel.items()))
    if source.silver_parquet is not None:
        lines = f"read_parquet({_sql_literal(source.silver_parquet.as_posix())}, hive_partitioning=false)"
    else:
        lines = "csv_lines"
        conn.execute(
            "CREATE TABLE csv_lines (order_date DATE, order_id VARCHAR, product_id VARCHAR, product_name VARCHAR,"
            " category VARCHAR, channel VARCHAR, quantity BIGINT, line_revenue BIGINT)"
        )
        rows = [
            (r.order_date, r.order_id, r.product_id, r.product_name, r.category, r.channel, r.quantity, r.line_revenue)
            for r in source.csv_records or []
        ]
        if rows:
            insert_rows(conn, "csv_lines", rows)
    channel = "TRIM(CAST(s.channel AS VARCHAR))" if source.has_channel_column else "NULL"
    place = "NULLIF(TRIM(CAST(s.location_id AS VARCHAR)), '')" if source.has_direct_location_ids else "c.location_id"
    cogs = "CAST(s.line_cogs AS BIGINT)" if source.has_cost_columns else "CAST(NULL AS BIGINT)"
    conn.execute(
        f"""
        CREATE VIEW base_sales AS
        SELECT CAST(s.order_date AS DATE) AS order_date,
               TRIM(CAST(s.order_id AS VARCHAR)) AS order_id,
               TRIM(CAST(s.product_id AS VARCHAR)) AS product_id,
               CAST(s.product_name AS VARCHAR) AS product_name,
               CAST(s.category AS VARCHAR) AS category,
               CAST(s.quantity AS BIGINT) AS quantity,
               CAST(s.line_revenue AS BIGINT) AS line_revenue,
               {channel} AS channel,
               {cogs} AS line_cogs,
               {place} AS place_id
        FROM {lines} s LEFT JOIN channel_place c ON c.channel = {channel}
        """
    )
    if live_sales_rows:
        conn.execute(
            "CREATE TABLE pg_live_sales (order_date DATE, order_id VARCHAR, product_id VARCHAR, product_name VARCHAR,"
            " category VARCHAR, quantity BIGINT, line_revenue BIGINT, channel VARCHAR, line_cogs BIGINT, location_id VARCHAR)"
        )
        insert_rows(conn, "pg_live_sales", live_sales_rows)
        conn.execute(
            """
            CREATE VIEW all_sales AS
            SELECT order_date, order_id, product_id, product_name, category, quantity, line_revenue, channel, line_cogs, place_id
            FROM base_sales
            UNION ALL
            SELECT p.order_date, p.order_id, p.product_id, p.product_name, p.category, p.quantity, p.line_revenue,
                   p.channel, p.line_cogs, COALESCE(NULLIF(TRIM(p.location_id), ''), c.location_id) AS place_id
            FROM pg_live_sales p
            LEFT JOIN channel_place c ON c.channel = p.channel
            WHERE NOT EXISTS (SELECT 1 FROM base_sales b WHERE b.order_id = p.order_id)
            """
        )
    else:
        conn.execute("CREATE VIEW all_sales AS SELECT * FROM base_sales")


def _keep_days(conn: duckdb.DuckDBPyConnection, windows: list[DateRange]) -> None:
    """Reads the files once: every figure on the page is then taken from the lines of these days, in memory."""
    conn.execute(
        "CREATE TABLE sales AS SELECT * FROM all_sales WHERE order_date BETWEEN ? AND ?",
        [min(w.start_date for w in windows), max(w.end_date for w in windows)],
    )


def _query_sales(
    conn: duckdb.DuckDBPyConnection, *, by: str | None, window: DateRange | None, filters: _Filters
) -> dict[Hashable, _Sold]:
    if window is None:
        return {}
    key = {None: "NULL", "location": "place_id", "category": "category", "product": "product_id"}.get(
        by, f"CAST(DATE_TRUNC('{by}', order_date) AS DATE)"
    )
    conditions = ["order_date >= ?", "order_date <= ?"]
    params: list[object] = [window.start_date, window.end_date]
    for clause, value in (
        ("category = ?", filters.category),
        ("product_id = ?", filters.product_id),
        ("channel = ?", filters.channel),
        ("place_id = ?", filters.location_id),
    ):
        if value is not None:
            conditions.append(clause)
            params.append(value)
    if filters.allowed_locations is not None:
        conditions.append("list_contains(?, place_id)")
        params.append(list(filters.allowed_locations))
    rows = conn.execute(
        f"""
        SELECT {key}, CAST(SUM(line_revenue) AS BIGINT), COUNT(DISTINCT order_id), CAST(SUM(quantity) AS BIGINT),
               CAST(SUM(line_cogs) AS BIGINT),
               CAST(COALESCE(SUM(line_revenue) FILTER (WHERE line_cogs IS NOT NULL), 0) AS BIGINT),
               MAX(product_name), MAX(category), COUNT(DISTINCT product_id)
        FROM sales WHERE {" AND ".join(conditions)}
        GROUP BY 1 HAVING COUNT(*) > 0
        """,
        params,
    ).fetchall()
    return {
        r[0]: _Sold(
            revenue=int(r[1]),
            orders=int(r[2]),
            units=int(r[3]),
            cogs=int(r[4]) if r[4] is not None else None,
            covered_revenue=int(r[5]),
            name=str(r[6]),
            category=str(r[7]),
            products=int(r[8]),
        )
        for r in rows
    }


def _query_returned(
    source: _ResolvedMetricSource,
    *,
    by: str | None,
    window: DateRange | None,
    filters: _Filters,
    place_by_channel: dict[str, str],
    live_return_rows: list[tuple[object, ...]] | None = None,
) -> dict[Hashable, ReturnedGoods] | None:
    if (source.returns_parquet is None and not live_return_rows) or window is None:
        return None
    # Data published before stores had ids names the store by its sales channel
    direct = source.has_direct_location_ids or source.returns_parquet is None
    wanted = [filters.location_id] if filters.location_id is not None else filters.allowed_locations
    channels = None
    if not direct and wanted is not None:
        channels = tuple(channel for channel, place in place_by_channel.items() if place in wanted)

    if live_return_rows:
        # Combine Parquet returns + live PostgreSQL posted returns deduplicated by return_id!
        with duckdb.connect(":memory:") as conn:
            conn.execute("CREATE TABLE channel_place (channel VARCHAR, location_id VARCHAR)")
            if place_by_channel:
                insert_rows(conn, "channel_place", list(place_by_channel.items()))
            if source.returns_parquet is not None:
                src_lit = _sql_literal(source.returns_parquet.as_posix())
                conn.execute(
                    f"""
                    CREATE VIEW base_ret AS
                    SELECT TRIM(CAST(return_id AS VARCHAR)) AS return_id,
                           CAST(return_date AS DATE) AS return_date,
                           TRIM(CAST(product_id AS VARCHAR)) AS product_id,
                           CAST(product_name AS VARCHAR) AS product_name,
                           CAST(category AS VARCHAR) AS category,
                           CAST(quantity AS BIGINT) AS quantity,
                           CAST(returned_revenue AS BIGINT) AS returned_revenue,
                           CAST(restocked_cogs AS BIGINT) AS restocked_cogs,
                           TRIM(CAST(channel AS VARCHAR)) AS channel,
                           NULLIF(TRIM(CAST(location_id AS VARCHAR)), '') AS location_id
                    FROM read_parquet({src_lit})
                    """
                )
            else:
                conn.execute(
                    "CREATE TABLE base_ret (return_id VARCHAR, return_date DATE, product_id VARCHAR, product_name VARCHAR,"
                    " category VARCHAR, quantity BIGINT, returned_revenue BIGINT, restocked_cogs BIGINT, channel VARCHAR, location_id VARCHAR)"
                )
            conn.execute(
                "CREATE TABLE pg_live_ret (return_id VARCHAR, return_date DATE, order_id VARCHAR, product_id VARCHAR, product_name VARCHAR,"
                " category VARCHAR, quantity BIGINT, returned_revenue BIGINT, restocked_cogs BIGINT, channel VARCHAR, location_id VARCHAR)"
            )
            insert_rows(conn, "pg_live_ret", live_return_rows)
            conn.execute(
                """
                CREATE VIEW all_ret AS
                SELECT return_id, return_date, product_id, product_name, category, quantity, returned_revenue, restocked_cogs,
                       channel, COALESCE(location_id, c.location_id) AS place_id
                FROM base_ret LEFT JOIN channel_place c ON c.channel = base_ret.channel
                UNION ALL
                SELECT p.return_id, p.return_date, p.product_id, p.product_name, p.category, p.quantity, p.returned_revenue, p.restocked_cogs,
                       p.channel, COALESCE(NULLIF(TRIM(p.location_id), ''), c.location_id) AS place_id
                FROM pg_live_ret p
                LEFT JOIN channel_place c ON c.channel = p.channel
                WHERE NOT EXISTS (SELECT 1 FROM base_ret b WHERE b.return_id = p.return_id)
                """
            )
            key_expr = {
                None: "NULL",
                "day": "return_date",
                "week": "CAST(DATE_TRUNC('week', return_date) AS DATE)",
                "month": "CAST(DATE_TRUNC('month', return_date) AS DATE)",
                "year": "CAST(DATE_TRUNC('year', return_date) AS DATE)",
                "product": "product_id",
                "category": "category",
                "channel": "channel",
                "location": "place_id",
            }[by]
            conds = ["return_date >= ?", "return_date <= ?"]
            q_params: list[object] = [window.start_date, window.end_date]
            for clause, value in (
                ("category = ?", filters.category),
                ("product_id = ?", filters.product_id),
                ("channel = ?", filters.channel),
                ("place_id = ?", filters.location_id),
            ):
                if value is not None:
                    conds.append(clause)
                    q_params.append(value)
            if filters.allowed_locations is not None:
                conds.append("list_contains(?, place_id)")
                q_params.append(list(filters.allowed_locations))
            rows = conn.execute(
                f"""
                SELECT {key_expr},
                       CAST(SUM(returned_revenue) AS BIGINT),
                       CAST(SUM(quantity) AS BIGINT),
                       CAST(SUM(restocked_cogs) AS BIGINT),
                       COUNT(*) = COUNT(restocked_cogs),
                       CAST(COALESCE(SUM(returned_revenue) FILTER (WHERE restocked_cogs IS NOT NULL), 0) AS BIGINT),
                       CAST(COALESCE(SUM(restocked_cogs), 0) AS BIGINT),
                       MAX(product_name),
                       MAX(category)
                FROM all_ret
                WHERE {" AND ".join(conds)}
                GROUP BY 1
                """,
                q_params,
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

    found = query_returns(
        source.returns_parquet,
        group_by="channel" if by == "location" and not direct else by,
        start_date=window.start_date,
        end_date=window.end_date,
        category=filters.category,
        product_id=filters.product_id,
        channel=filters.channel,
        location_id=filters.location_id if direct else None,
        allowed_location_ids=filters.allowed_locations if direct else None,
        allowed_channels=channels,
    )
    if by == "location" and not direct and found is not None:
        merged: dict[Hashable, ReturnedGoods] = {}
        for channel, goods in found.items():
            place = place_by_channel.get(str(channel).strip())
            merged[place] = _add_returns(merged.get(place, NO_RETURNS), goods)
        return merged
    return found


def _add_returns(a: ReturnedGoods, b: ReturnedGoods) -> ReturnedGoods:
    known = a.restocked_cogs is not None and b.restocked_cogs is not None
    return ReturnedGoods(
        revenue=a.revenue + b.revenue,
        quantity=a.quantity + b.quantity,
        restocked_cogs=a.restocked_cogs + b.restocked_cogs if known else None,  # type: ignore[operator]
        cost_covered_revenue=a.cost_covered_revenue + b.cost_covered_revenue,
        known_restocked_cogs=a.known_restocked_cogs + b.known_restocked_cogs,
    )


def _figures(sold: _Sold, returned: ReturnedGoods | None, *, can_view_cost: bool, has_costs: bool) -> ProfitFigures:
    """Profit counts only sales whose cost is known, less the returned part of them; coverage says how much that is."""
    back = returned or NO_RETURNS
    figures = ProfitFigures(
        revenue=sold.revenue,
        returned_revenue=None if returned is None else back.revenue,
        net_revenue=sold.revenue - back.revenue,
        orders_count=sold.orders,
        units_sold=sold.units,
        aov=round(sold.revenue / sold.orders) if sold.orders else None,
        return_rate_pct=round(back.revenue * 100 / sold.revenue, 2) if returned is not None and sold.revenue else None,
    )
    if not can_view_cost or not has_costs or (sold.cogs is None and not back.cost_covered_revenue):
        return figures
    covered = sold.covered_revenue - back.cost_covered_revenue
    cogs = (sold.cogs or 0) - back.known_restocked_cogs
    return figures.model_copy(
        update={
            "cogs": cogs,
            "gross_profit": covered - cogs,
            "gross_margin_pct": round((covered - cogs) * 100 / covered, 2) if covered > 0 else None,
            "cost_coverage_pct": round(sold.covered_revenue * 100 / sold.revenue, 2) if sold.revenue else None,
        }
    )


def _change(now: ProfitFigures, before: ProfitFigures) -> ProfitChange:
    both_profits = now.gross_profit is not None and before.gross_profit is not None
    both_margins = now.gross_margin_pct is not None and before.gross_margin_pct is not None
    return ProfitChange(
        revenue=before.revenue,
        net_revenue=before.net_revenue,
        orders_count=before.orders_count,
        gross_profit=before.gross_profit,
        gross_margin_pct=before.gross_margin_pct,
        net_revenue_growth_pct=compute_pct_change(now.net_revenue, before.net_revenue)[0],
        orders_growth_pct=compute_pct_change(now.orders_count, before.orders_count)[0],
        gross_profit_growth_pct=(
            compute_pct_change(now.gross_profit, before.gross_profit)[0] if both_profits else None
        ),
        margin_change_points=(
            round(now.gross_margin_pct - before.gross_margin_pct, 2) if both_margins else None  # type: ignore[operator]
        ),
    )


def _points(
    found: dict[Hashable, ProfitFigures],
    before: dict[Hashable, ProfitFigures],
    *,
    period: DateRange | None,
    earlier: DateRange | None,
    grain: ProfitGrain,
) -> list[ProfitPoint]:
    """Every day, week or month of the period in order, with the matching one of the earlier window beside it."""
    if period is None:
        return []

    def buckets(window: DateRange) -> list[date]:
        starts, cursor = [], _python_bucket_start(window.start_date, grain)
        while cursor <= window.end_date:
            starts.append(cursor)
            cursor = _bucket_bounds_and_label(cursor, grain)[0] + timedelta(days=1)
        return starts

    past = [before.get(start, ProfitFigures()).net_revenue for start in buckets(earlier)] if earlier else []
    return [
        ProfitPoint(
            **found.get(start, ProfitFigures()).model_dump(),
            start_date=max(start, period.start_date),
            end_date=min(_bucket_bounds_and_label(start, grain)[0], period.end_date),
            previous_net_revenue=past[index] if index < len(past) else None,
        )
        for index, start in enumerate(buckets(period))
    ]


def _add_catalogue_facts(session: Session, *, ns: str, products: list[ProfitProduct]) -> None:
    if not products:
        return
    wanted = [product.product_id for product in products]
    known = {
        row.external_product_id: row
        for row in session.execute(
            select(Product.id, Product.public_id, Product.external_product_id, Product.product_code).where(
                Product.source_namespace == ns, Product.external_product_id.in_(wanted)
            )
        )
    }
    media = load_primary_media_by_product(
        session, source_namespace=ns, product_ids=[int(row.id) for row in known.values()]
    )
    for product in products:
        row = known.get(product.product_id)
        if row is None:
            continue
        product.product_public_id = row.public_id
        product.product_code = row.product_code
        picture = (media.get(int(row.id)) or (None, None))[0]
        product.image_url = f"/api/v1/products/media/{picture}/thumb" if picture else None
