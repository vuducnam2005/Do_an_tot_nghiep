from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

import duckdb
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AnalyticsValidationError, LocationAccessDeniedError
from app.modules.analytics.dashboard_schemas import (
    DashboardBranchOptionItem,
    DashboardBranchOverviewItem,
    DashboardBranchOverviewResponse,
    DashboardBranchScopeMode,
    DashboardBranchSummaryTotals,
)
from app.modules.analytics.repository import (
    _normalize_filter_text,
    _sql_literal,
    _validate_date_range,
    resolve_analytics_repository,
)
from app.modules.analytics.schemas import DateRange
from app.modules.auth.schemas import AuthUserPublic
from app.modules.metrics.registry import compute_pct_change
from app.modules.metrics.schemas import MetricCompareMode, MetricGrain
from app.modules.metrics.service import (
    _ResolvedMetricSource,
    _overlap_days,
    _resolve_comparison_window,
    _resolve_source,
)
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgChannelLocationMapping, OrgLocation
from app.modules.organization.service import ensure_org_baseline_for_namespace
from app.modules.products.profitability import user_can_view_cost
from app.modules.sales.profiles import resolve_sales_source_profile


# Everything a reader could work the purchase price out from
_COST_FIELDS = {
    "cogs",
    "gross_profit",
    "gross_margin_pct",
    "cost_coverage_pct",
    "profit_share_pct",
    "previous_gross_profit",
    "gross_profit_delta_vnd",
    "gross_profit_growth_pct",
}


@dataclass
class _BranchSliceStats:
    revenue: int = 0
    orders_count: int = 0
    units_sold: int = 0
    cogs: int | None = None
    gross_profit: int | None = None
    cost_covered_revenue: int = 0


def _pct_decimal(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    val = (Decimal(numerator) * Decimal(100)) / Decimal(denominator)
    return float(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _query_branch_slice_direct(
    source: _ResolvedMetricSource,
    *,
    start_date: date | None,
    end_date: date | None,
    category: str | None,
    channel: str | None,
    location_id: str | None,
    allowed_location_ids: tuple[str, ...] | None,
) -> tuple[dict[str, _BranchSliceStats], _BranchSliceStats, int]:
    """Query branch-grouped stats + exact distinct order count directly from Silver Parquet."""
    assert source.silver_parquet is not None
    conds = ["1 = 1"]
    params: list[object] = []
    if start_date is not None:
        conds.append("order_date >= ?")
        params.append(start_date)
    if end_date is not None:
        conds.append("order_date <= ?")
        params.append(end_date)
    if category is not None:
        conds.append("category = ?")
        params.append(category)
    if channel is not None and source.has_channel_column:
        conds.append("TRIM(CAST(channel AS VARCHAR)) = ?")
        params.append(channel)
    if location_id is not None:
        conds.append("TRIM(CAST(location_id AS VARCHAR)) = ?")
        params.append(location_id)
    if allowed_location_ids is not None:
        if len(allowed_location_ids) == 0:
            return {}, _BranchSliceStats(), 0
        placeholders = ", ".join("?" for _ in allowed_location_ids)
        conds.append(f"TRIM(CAST(location_id AS VARCHAR)) IN ({placeholders})")
        params.extend(allowed_location_ids)

    where_sql = " AND ".join(conds)
    s_lit = f"{_sql_literal(source.silver_parquet.as_posix())}, hive_partitioning=false"
    cogs_expr = (
        "CASE WHEN COUNT(line_cogs) > 0 THEN CAST(SUM(line_cogs) AS BIGINT) ELSE NULL END"
        if source.has_cost_columns
        else "CAST(NULL AS BIGINT)"
    )
    gp_expr = (
        "CASE WHEN COUNT(line_gross_profit) > 0 THEN CAST(SUM(line_gross_profit) AS BIGINT) ELSE NULL END"
        if source.has_cost_columns
        else "CAST(NULL AS BIGINT)"
    )
    cov_expr = (
        "CAST(COALESCE(SUM(CASE WHEN line_cogs IS NOT NULL THEN line_revenue ELSE 0 END), 0) AS BIGINT)"
        if source.has_cost_columns
        else "CAST(0 AS BIGINT)"
    )

    conn = duckdb.connect(":memory:")
    try:
        rows = conn.execute(
            f"""
            SELECT
                COALESCE(NULLIF(TRIM(CAST(location_id AS VARCHAR)), ''), 'UNMAPPED') AS loc_key,
                CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT),
                CAST(COUNT(DISTINCT order_id) AS BIGINT),
                CAST(COALESCE(SUM(quantity), 0) AS BIGINT),
                {cogs_expr},
                {gp_expr},
                {cov_expr}
            FROM read_parquet({s_lit})
            WHERE {where_sql}
            GROUP BY loc_key
            """,
            params,
        ).fetchall()
        tot_orders_row = conn.execute(
            f"SELECT CAST(COUNT(DISTINCT order_id) AS BIGINT) FROM read_parquet({s_lit}) WHERE {where_sql}",
            params,
        ).fetchone()
    finally:
        conn.close()

    by_loc: dict[str, _BranchSliceStats] = {}
    unmapped = _BranchSliceStats()
    for r in rows:
        key = str(r[0])
        st = _BranchSliceStats(
            revenue=int(r[1]),
            orders_count=int(r[2]),
            units_sold=int(r[3]),
            cogs=int(r[4]) if r[4] is not None else None,
            gross_profit=int(r[5]) if r[5] is not None else None,
            cost_covered_revenue=int(r[6]),
        )
        if key == "UNMAPPED":
            unmapped = st
        else:
            by_loc[key] = st
    total_distinct_orders = int(tot_orders_row[0]) if tot_orders_row else 0
    return by_loc, unmapped, total_distinct_orders


def _query_branch_slice_legacy_channel(
    source: _ResolvedMetricSource,
    *,
    channel_to_loc_pub: dict[str, str],
    start_date: date | None,
    end_date: date | None,
    category: str | None,
    channel: str | None,
    location_id: str | None,
    allowed_location_ids: tuple[str, ...] | None,
) -> tuple[dict[str, _BranchSliceStats], _BranchSliceStats, int]:
    """Fallback branch grouping via legacy verified channel->location mapping."""
    by_chan: dict[str, tuple[int, int, int]] = {}
    if source.silver_parquet is not None:
        conds = ["1 = 1"]
        params: list[object] = []
        if start_date is not None:
            conds.append("order_date >= ?")
            params.append(start_date)
        if end_date is not None:
            conds.append("order_date <= ?")
            params.append(end_date)
        if category is not None:
            conds.append("category = ?")
            params.append(category)
        if channel is not None and source.has_channel_column:
            conds.append("TRIM(CAST(channel AS VARCHAR)) = ?")
            params.append(channel)
        where_sql = " AND ".join(conds)
        s_lit = f"{_sql_literal(source.silver_parquet.as_posix())}, hive_partitioning=false"
        ch_expr = (
            "COALESCE(NULLIF(TRIM(CAST(channel AS VARCHAR)), ''), '')"
            if source.has_channel_column
            else "''"
        )
        conn = duckdb.connect(":memory:")
        try:
            rows = conn.execute(
                f"""
                SELECT
                    {ch_expr} AS ch,
                    CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT),
                    CAST(COUNT(DISTINCT order_id) AS BIGINT),
                    CAST(COALESCE(SUM(quantity), 0) AS BIGINT)
                FROM read_parquet({s_lit})
                WHERE {where_sql}
                GROUP BY ch
                """,
                params,
            ).fetchall()
            by_chan = {str(r[0]): (int(r[1]), int(r[2]), int(r[3])) for r in rows}
        finally:
            conn.close()
    else:
        acc: dict[str, dict[str, object]] = defaultdict(
            lambda: {"rev": 0, "orders": set(), "units": 0}
        )
        for rec in source.csv_records or []:
            if start_date is not None and rec.order_date < start_date:
                continue
            if end_date is not None and rec.order_date > end_date:
                continue
            if category is not None and rec.category != category:
                continue
            rec_ch = (rec.channel or "").strip()
            if channel is not None and rec_ch != channel:
                continue
            b = acc[rec_ch]
            b["rev"] = int(b["rev"]) + rec.line_revenue  # type: ignore[arg-type]
            b["units"] = int(b["units"]) + rec.quantity  # type: ignore[arg-type]
            b["orders"].add(rec.order_id)  # type: ignore[union-attr]
        by_chan = {
            ch: (int(v["rev"]), len(v["orders"]), int(v["units"]))  # type: ignore[arg-type]
            for ch, v in acc.items()
        }

    by_loc: dict[str, _BranchSliceStats] = {}
    unmapped = _BranchSliceStats()
    allowed_set = set(allowed_location_ids) if allowed_location_ids is not None else None

    for ch, (rev, orders, units) in by_chan.items():
        pub_id = channel_to_loc_pub.get(ch)
        if pub_id is not None:
            if allowed_set is not None and pub_id not in allowed_set:
                continue
            if location_id is not None and pub_id != location_id:
                continue
            cur = by_loc.setdefault(pub_id, _BranchSliceStats())
            cur.revenue += rev
            cur.orders_count += orders
            cur.units_sold += units
        elif allowed_set is None and location_id is None:
            unmapped.revenue += rev
            unmapped.orders_count += orders
            unmapped.units_sold += units

    total_orders = sum(v.orders_count for v in by_loc.values()) + unmapped.orders_count
    return by_loc, unmapped, total_orders


def _merge_totals(
    branches_map: dict[str, _BranchSliceStats],
    unmapped: _BranchSliceStats,
    total_orders: int,
) -> _BranchSliceStats:
    all_items = list(branches_map.values())
    if unmapped.revenue > 0 or unmapped.orders_count > 0:
        all_items.append(unmapped)
    rev = sum(x.revenue for x in all_items)
    units = sum(x.units_sold for x in all_items)
    cogs_vals = [x.cogs for x in all_items if x.cogs is not None]
    gp_vals = [x.gross_profit for x in all_items if x.gross_profit is not None]
    cov_rev = sum(x.cost_covered_revenue for x in all_items)
    return _BranchSliceStats(
        revenue=rev,
        orders_count=total_orders,
        units_sold=units,
        cogs=sum(cogs_vals) if cogs_vals else None,
        gross_profit=sum(gp_vals) if gp_vals else None,
        cost_covered_revenue=cov_rev,
    )


def get_dashboard_branch_overview(
    session: Session | None,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    start_date: date | None = None,
    end_date: date | None = None,
    location_id: str | None = None,
    category: str | None = None,
    channel: str | None = None,
    compare_mode: MetricCompareMode = "previous_period",
    grain: MetricGrain = "day",
) -> DashboardBranchOverviewResponse:
    """Compute dual-mode (All Branches vs Single Branch) executive overview with profit & period comparison."""
    _validate_date_range(start_date, end_date)
    norm_loc = _normalize_filter_text(location_id)
    norm_cat = _normalize_filter_text(category)
    norm_chan = _normalize_filter_text(channel)

    profile = resolve_sales_source_profile(settings)
    unknown_loc: OrgLocation | None = None
    locs_by_pub: dict[str, OrgLocation] = {}
    channel_to_loc_pub: dict[str, str] = {}

    if session is not None:
        unknown_loc = ensure_org_baseline_for_namespace(
            session,
            source_namespace=profile.source_namespace,
            settings=settings,
        )
        scope = resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=profile.source_namespace,
        )
        if not scope.has_all_access and not scope.allowed_location_ids:
            raise LocationAccessDeniedError()
        if norm_loc is not None:
            assert_location_id_permitted(scope, norm_loc)

        org_locs = list(
            session.scalars(
                select(OrgLocation)
                .where(OrgLocation.source_namespace == profile.source_namespace)
                .order_by(OrgLocation.is_system_unknown.asc(), OrgLocation.location_name.asc())
            )
        )
        locs_by_id = {loc.id: loc for loc in org_locs}
        locs_by_pub = {loc.public_id: loc for loc in org_locs if not loc.is_system_unknown}
        if norm_loc is not None and norm_loc not in locs_by_pub:
            raise AnalyticsValidationError("Không tìm thấy chi nhánh tương ứng trong hệ thống.")

        for m in session.scalars(
            select(OrgChannelLocationMapping).where(
                OrgChannelLocationMapping.source_namespace == profile.source_namespace,
                OrgChannelLocationMapping.mapping_status == "VERIFIED",
            )
        ):
            target = locs_by_id.get(m.location_id)
            if target is not None and not target.is_system_unknown:
                channel_to_loc_pub[m.legacy_channel.strip()] = target.public_id
    else:
        scope = UserLocationScope(
            enforced=False,
            has_all_access=True,
            location_access_mode="ALL_LOCATIONS",
            allowed_location_ids=(),
            allowed_location_public_ids=(),
            allowed_location_names=(),
            allowed_inventory_location_names=(),
            allowed_sales_channels=None,
        )

    # Determine effective scope_mode & clamped location for single-branch SCOPED users
    effective_loc_id = norm_loc
    if not scope.has_all_access and effective_loc_id is None and len(scope.allowed_location_public_ids) == 1:
        effective_loc_id = scope.allowed_location_public_ids[0]

    scope_mode: DashboardBranchScopeMode = (
        "SINGLE_BRANCH" if effective_loc_id is not None else "ALL_BRANCHES"
    )
    selected_loc_obj = locs_by_pub.get(effective_loc_id) if effective_loc_id else None
    allowed_loc_pubs: tuple[str, ...] | None = (
        None if scope.has_all_access else scope.allowed_location_public_ids
    )

    repository = resolve_analytics_repository(settings)
    source = _resolve_source(repository)
    if norm_chan is not None and not source.has_channel_column:
        raise AnalyticsValidationError("Nguồn dữ liệu hiện tại chưa có cột kênh bán hàng để lọc.")

    avail_range = source.available_date_range
    eff_period: DateRange | None = None
    if avail_range is not None:
        eff_start = start_date if start_date is not None else avail_range.start_date
        eff_end = end_date if end_date is not None else avail_range.end_date
        if eff_start <= eff_end:
            eff_period = DateRange(start_date=eff_start, end_date=eff_end)

    def _run_slice(
        s_date: date | None,
        e_date: date | None,
    ) -> tuple[dict[str, _BranchSliceStats], _BranchSliceStats, int]:
        if source.silver_parquet is not None and source.has_direct_location_ids:
            by_loc_raw, unm_raw, tot_ord = _query_branch_slice_direct(
                source,
                start_date=s_date,
                end_date=e_date,
                category=norm_cat,
                channel=norm_chan,
                location_id=effective_loc_id,
                allowed_location_ids=allowed_loc_pubs,
            )
            # Keep only known active/org locations in mapped dict; fold unknown ids into unmapped for ALL_LOCATIONS
            clean_map: dict[str, _BranchSliceStats] = {}
            unm = unm_raw if (scope.has_all_access and effective_loc_id is None) else _BranchSliceStats()
            for pid, st in by_loc_raw.items():
                if pid in locs_by_pub or not locs_by_pub:
                    clean_map[pid] = st
                elif scope.has_all_access and effective_loc_id is None:
                    unm.revenue += st.revenue
                    unm.orders_count += st.orders_count
                    unm.units_sold += st.units_sold
                    if st.cogs is not None:
                        unm.cogs = (unm.cogs or 0) + st.cogs
                    if st.gross_profit is not None:
                        unm.gross_profit = (unm.gross_profit or 0) + st.gross_profit
                    unm.cost_covered_revenue += st.cost_covered_revenue
            return clean_map, unm, tot_ord

        return _query_branch_slice_legacy_channel(
            source,
            channel_to_loc_pub=channel_to_loc_pub,
            start_date=s_date,
            end_date=e_date,
            category=norm_cat,
            channel=norm_chan,
            location_id=effective_loc_id,
            allowed_location_ids=allowed_loc_pubs,
        )

    cur_by_loc, cur_unmapped, cur_orders = _run_slice(start_date, end_date)
    cur_totals = _merge_totals(cur_by_loc, cur_unmapped, cur_orders)

    # Optional comparison window
    comp_period: DateRange | None = None
    comp_status: str = "NOT_REQUESTED"
    prev_by_loc: dict[str, _BranchSliceStats] = {}
    prev_unmapped = _BranchSliceStats()
    prev_totals: _BranchSliceStats | None = None

    if compare_mode != "none":
        if eff_period is None or avail_range is None:
            comp_status = "INSUFFICIENT_HISTORY"
        else:
            comp_period = _resolve_comparison_window(eff_period, compare_mode)
            expected_days = (comp_period.end_date - comp_period.start_date).days + 1
            overlap = _overlap_days(comp_period, avail_range)
            if overlap == 0:
                comp_status = "INSUFFICIENT_HISTORY"
            else:
                prev_by_loc, prev_unmapped, prev_orders = _run_slice(
                    comp_period.start_date,
                    comp_period.end_date,
                )
                prev_totals = _merge_totals(prev_by_loc, prev_unmapped, prev_orders)
                comp_status = (
                    "COMPUTED"
                    if overlap == expected_days
                    else "PARTIAL_COMPARISON_WARNING"
                )

    mapped_rev = sum(x.revenue for x in cur_by_loc.values())
    unmapped_rev = cur_unmapped.revenue
    total_rev = cur_totals.revenue
    coverage_pct = _pct_decimal(mapped_rev, total_rev) if total_rev > 0 else 0.0
    if coverage_pct is None:
        coverage_pct = 0.0

    # Summary totals & growth
    rev_delta = (cur_totals.revenue - prev_totals.revenue) if prev_totals is not None else None
    rev_growth, _ = (
        compute_pct_change(cur_totals.revenue, prev_totals.revenue)
        if prev_totals is not None
        else (None, "UNAVAILABLE")
    )
    ord_growth, _ = (
        compute_pct_change(cur_totals.orders_count, prev_totals.orders_count)
        if prev_totals is not None
        else (None, "UNAVAILABLE")
    )
    gp_delta = (
        cur_totals.gross_profit - prev_totals.gross_profit
        if prev_totals is not None
        and cur_totals.gross_profit is not None
        and prev_totals.gross_profit is not None
        else None
    )
    gp_growth, _ = (
        compute_pct_change(cur_totals.gross_profit, prev_totals.gross_profit)
        if prev_totals is not None
        and cur_totals.gross_profit is not None
        and prev_totals.gross_profit is not None
        else (None, "UNAVAILABLE")
    )

    summary = DashboardBranchSummaryTotals(
        revenue=cur_totals.revenue,
        orders_count=cur_totals.orders_count,
        units_sold=cur_totals.units_sold,
        aov=int(round(cur_totals.revenue / cur_totals.orders_count))
        if cur_totals.orders_count > 0
        else 0,
        cogs=cur_totals.cogs,
        gross_profit=cur_totals.gross_profit,
        gross_margin_pct=(
            _pct_decimal(cur_totals.gross_profit, cur_totals.cost_covered_revenue)
            if cur_totals.gross_profit is not None and cur_totals.cost_covered_revenue > 0
            else None
        ),
        cost_coverage_pct=(
            _pct_decimal(cur_totals.cost_covered_revenue, cur_totals.revenue)
            if cur_totals.revenue > 0 and cur_totals.cogs is not None
            else (0.0 if cur_totals.revenue > 0 else None)
        ),
        previous_revenue=prev_totals.revenue if prev_totals is not None else None,
        revenue_delta_vnd=rev_delta,
        revenue_growth_pct=rev_growth,
        previous_orders_count=prev_totals.orders_count if prev_totals is not None else None,
        orders_growth_pct=ord_growth,
        previous_gross_profit=(
            prev_totals.gross_profit if prev_totals is not None else None
        ),
        gross_profit_delta_vnd=gp_delta,
        gross_profit_growth_pct=gp_growth,
    )

    # Ranked branch rows
    sorted_branch_entries = sorted(
        cur_by_loc.items(),
        key=lambda kv: (
            -kv[1].revenue,
            locs_by_pub[kv[0]].location_name if kv[0] in locs_by_pub else kv[0],
        ),
    )
    branch_items: list[DashboardBranchOverviewItem] = []
    for idx, (pub_id, st) in enumerate(sorted_branch_entries, start=1):
        loc_obj = locs_by_pub.get(pub_id)
        prev_st = prev_by_loc.get(pub_id) if prev_totals is not None else None
        prev_rev = prev_st.revenue if prev_st is not None else (0 if prev_totals is not None else None)
        b_growth, _ = (
            compute_pct_change(st.revenue, prev_rev)
            if prev_rev is not None
            else (None, "UNAVAILABLE")
        )
        branch_items.append(
            DashboardBranchOverviewItem(
                rank=idx,
                location_id=pub_id,
                location_code=loc_obj.location_code if loc_obj is not None else pub_id,
                location_name=loc_obj.location_name if loc_obj is not None else pub_id,
                location_type=loc_obj.location_type if loc_obj is not None else "STORE",
                revenue=st.revenue,
                orders_count=st.orders_count,
                units_sold=st.units_sold,
                aov=int(round(st.revenue / st.orders_count)) if st.orders_count > 0 else 0,
                cogs=st.cogs,
                gross_profit=st.gross_profit,
                gross_margin_pct=(
                    _pct_decimal(st.gross_profit, st.cost_covered_revenue)
                    if st.gross_profit is not None and st.cost_covered_revenue > 0
                    else None
                ),
                cost_coverage_pct=(
                    _pct_decimal(st.cost_covered_revenue, st.revenue)
                    if st.revenue > 0 and st.cogs is not None
                    else (0.0 if st.revenue > 0 else None)
                ),
                revenue_share_pct=_pct_decimal(st.revenue, total_rev) or 0.0
                if total_rev > 0
                else 0.0,
                profit_share_pct=(
                    _pct_decimal(st.gross_profit, cur_totals.gross_profit)
                    if st.gross_profit is not None and cur_totals.gross_profit not in (None, 0)
                    else None
                ),
                previous_revenue=prev_rev,
                growth_pct=b_growth,
            )
        )

    unknown_item: DashboardBranchOverviewItem | None = None
    if unmapped_rev > 0 and scope.has_all_access and effective_loc_id is None:
        prev_u_rev = prev_unmapped.revenue if prev_totals is not None else None
        u_growth, _ = (
            compute_pct_change(unmapped_rev, prev_u_rev)
            if prev_u_rev is not None
            else (None, "UNAVAILABLE")
        )
        unknown_item = DashboardBranchOverviewItem(
            rank=len(branch_items) + 1,
            location_id=unknown_loc.public_id if unknown_loc is not None else "UNKNOWN",
            location_code=unknown_loc.location_code if unknown_loc is not None else "UNKNOWN",
            location_name=unknown_loc.location_name
            if unknown_loc is not None
            else "Chưa xác định đơn vị",
            location_type="UNKNOWN",
            revenue=cur_unmapped.revenue,
            orders_count=cur_unmapped.orders_count,
            units_sold=cur_unmapped.units_sold,
            aov=int(round(cur_unmapped.revenue / cur_unmapped.orders_count))
            if cur_unmapped.orders_count > 0
            else 0,
            cogs=cur_unmapped.cogs,
            gross_profit=cur_unmapped.gross_profit,
            gross_margin_pct=(
                _pct_decimal(cur_unmapped.gross_profit, cur_unmapped.cost_covered_revenue)
                if cur_unmapped.gross_profit is not None and cur_unmapped.cost_covered_revenue > 0
                else None
            ),
            cost_coverage_pct=(
                _pct_decimal(cur_unmapped.cost_covered_revenue, cur_unmapped.revenue)
                if cur_unmapped.revenue > 0 and cur_unmapped.cogs is not None
                else (0.0 if cur_unmapped.revenue > 0 else None)
            ),
            revenue_share_pct=_pct_decimal(cur_unmapped.revenue, total_rev) or 0.0
            if total_rev > 0
            else 0.0,
            profit_share_pct=(
                _pct_decimal(cur_unmapped.gross_profit, cur_totals.gross_profit)
                if cur_unmapped.gross_profit is not None
                and cur_totals.gross_profit not in (None, 0)
                else None
            ),
            previous_revenue=prev_u_rev,
            growth_pct=u_growth,
        )

    available_branches = [
        DashboardBranchOptionItem(
            location_id=loc.public_id,
            location_code=loc.location_code,
            location_name=loc.location_name,
            location_type=loc.location_type,
        )
        for loc in locs_by_pub.values()
        if loc.status == "ACTIVE"
        and (scope.has_all_access or loc.public_id in scope.allowed_location_public_ids)
    ]

    if not user_can_view_cost(current_user):
        for row in (summary, *branch_items, *([unknown_item] if unknown_item is not None else [])):
            for name in _COST_FIELDS & set(type(row).model_fields):
                setattr(row, name, None)

    return DashboardBranchOverviewResponse(
        source_namespace=profile.source_namespace,
        scope_mode=scope_mode,
        location_access_mode="ALL_LOCATIONS" if scope.has_all_access else "SCOPED",
        selected_location_id=effective_loc_id,
        selected_location_name=(
            selected_loc_obj.location_name if selected_loc_obj is not None else None
        ),
        currency=source.currency,
        data_classification=source.data_mode,
        is_demo=source.is_demo,
        gold_snapshot_id=source.snapshot_id,
        updated_at=source.updated_at,
        available_date_range=avail_range,
        effective_period=eff_period,
        comparison_period=comp_period,
        compare_mode=compare_mode,
        grain=grain,
        comparison_status=comp_status,  # type: ignore[arg-type]
        coverage_pct=coverage_pct,
        mapped_revenue=mapped_rev,
        unmapped_revenue=unmapped_rev,
        reconciliation_delta=(mapped_rev + unmapped_rev) - summary.revenue,
        summary=summary,
        branches=branch_items,
        unknown_bucket=unknown_item,
        available_branches=available_branches,
        available_categories=list(source.available_categories),
        available_channels=list(source.available_channels),
    )
