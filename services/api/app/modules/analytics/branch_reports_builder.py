"""Builders for V5-P4 multi-branch consolidated & branch product profitability reports."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import math
from typing import Sequence

import duckdb
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import InvalidReportFilterError, LocationAccessDeniedError
from app.db.session import session_scope
from app.modules.analytics.branch_overview_service import get_dashboard_branch_overview
from app.modules.analytics.reports_schemas import (
    ReportAvailableFilters,
    ReportBranchProfitabilityRow,
    ReportColumnMeta,
    ReportFilterState,
    ReportMultiBranchRow,
    ReportPagination,
    ReportPreviewResponse,
    ReportSummaryMetrics,
)
from app.modules.analytics.repository import (
    _sql_literal,
    repository_has_direct_location_ids,
    resolve_analytics_repository,
)
from app.modules.analytics.returns import total_returns
from app.modules.analytics.schemas import DateRange
from app.modules.analytics.xlsx_writer import WorkbookSheetSpec, XlsxCellValue
from app.modules.auth.schemas import AuthUserPublic
from app.modules.metrics.registry import (
    METRIC_REGISTRY_VERSION,
    compute_average_order_value_int,
)
from app.modules.metrics.service import _resolve_source
from app.modules.organization.access import (
    assert_location_id_permitted,
    resolve_sales_channels_for_scope,
    resolve_user_location_scope,
)
from app.modules.organization.branch_ops_models import BranchDailyClosing
from app.modules.organization.models import OrgLocation
from app.modules.products.code_allocator import (
    load_external_id_by_product_code,
    load_product_code_lookup,
)
from app.modules.products.profitability import (
    compute_product_profitability,
    user_can_view_cost,
)
from app.modules.sales.models import SalesOrder, SalesOrderItem
from app.modules.sales.profiles import resolve_sales_source_profile

_CLOSING_STATUS_LABELS_VI: dict[str, str] = {
    "DRAFT": "Bản nháp",
    "SUBMITTED": "Chờ đối soát",
    "VERIFIED": "Đã đối soát khớp",
    "DISCREPANCY_FLAGGED": "Cần giải trình chênh lệch",
}

_COST_BASIS_LABELS_VI: dict[str, str] = {
    "VERIFIED_LEDGER_WAC": "Giá vốn bình quân sổ kho",
    "CATALOG_REFERENCE_COST": "Giá gốc danh mục chuẩn",
    "UNVERIFIED_MISSING_COST": "Chưa có giá gốc",
}


def _compute_snapshot_token(
    report_type: str,
    revision_parts: Sequence[str],
    filters: ReportFilterState,
) -> str:
    payload = "|".join(
        [
            report_type,
            *revision_parts,
            filters.model_dump_json(exclude_none=True),
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


MAX_PRINT_ALL_ROWS = 5_000
MAX_EXPORT_ROWS = 100_000


def _escape_like(raw_query: str) -> str:
    return (
        raw_query.lower()
        .replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


def _paginate_rows[T](
    rows: list[T],
    *,
    page: int,
    page_size: int,
    include_all_rows: bool,
    unpaged: bool = False,
) -> tuple[list[T], ReportPagination]:
    total = len(rows)
    if unpaged:
        if total > MAX_EXPORT_ROWS:
            raise InvalidReportFilterError(
                f"Số dòng kết xuất ({total:,}) vượt quá giới hạn an toàn {MAX_EXPORT_ROWS:,} dòng cho một tệp. "
                "Vui lòng thu hẹp khoảng thời gian hoặc bộ lọc để xuất theo từng phần.".replace(",", ".")
            )
        return rows, ReportPagination(
            total=total,
            page=1,
            page_size=max(total, 1),
            total_pages=1 if total > 0 else 0,
        )
    if include_all_rows:
        if total > MAX_PRINT_ALL_ROWS:
            raise InvalidReportFilterError(
                f"Số dòng vượt quá giới hạn xem đầy đủ ({MAX_PRINT_ALL_ROWS:,} dòng). "
                "Vui lòng thu hẹp bộ lọc hoặc tải tệp Excel/CSV.".replace(",", ".")
            )
        return rows, ReportPagination(
            total=total,
            page=1,
            page_size=max(total, 1),
            total_pages=1 if total > 0 else 0,
        )
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    start_idx = (page - 1) * page_size
    return rows[start_idx : start_idx + page_size], ReportPagination(
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def _sort_models[T](
    rows: list[T],
    sort_by: str | None,
    sort_dir: str,
    allowed_fields: frozenset[str],
) -> list[T]:
    if not sort_by or sort_by not in allowed_fields:
        return rows
    reverse = sort_dir == "desc"

    def _key(item: T) -> tuple[int, object]:
        val = getattr(item, sort_by, None)
        if val is None:
            return (1, "")
        if isinstance(val, str):
            return (0, val.lower())
        return (0, val)

    non_null = [r for r in rows if getattr(r, sort_by, None) is not None]
    nulls = [r for r in rows if getattr(r, sort_by, None) is None]
    non_null.sort(key=lambda r: _key(r)[1], reverse=reverse)
    return non_null + nulls


def _pct_decimal(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    val = (Decimal(numerator) * Decimal(100)) / Decimal(denominator)
    return float(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _load_latest_closings_by_location(
    session: Session | None,
    *,
    settings: Settings,
    source_namespace: str,
) -> dict[str, tuple[str, date]]:
    """Return {location_public_id: (vi_status_label, latest_closing_date)}."""

    def _query(s: Session) -> dict[str, tuple[str, date]]:
        rows = s.execute(
            select(
                OrgLocation.public_id,
                BranchDailyClosing.status,
                BranchDailyClosing.closing_date,
            )
            .join(OrgLocation, OrgLocation.id == BranchDailyClosing.location_id)
            .where(BranchDailyClosing.source_namespace == source_namespace)
            .order_by(
                BranchDailyClosing.closing_date.desc(),
                BranchDailyClosing.id.desc(),
            )
        ).all()
        out: dict[str, tuple[str, date]] = {}
        for loc_pub, st, c_date in rows:
            key = str(loc_pub)
            if key not in out:
                out[key] = (_CLOSING_STATUS_LABELS_VI.get(str(st), str(st)), c_date)
        return out

    if session is not None:
        return _query(session)
    if not settings.database_url.strip():
        return {}
    with session_scope(settings) as scoped:
        return _query(scoped)


def _returned_in_scope(
    settings: Settings, filters: ReportFilterState, current_user: AuthUserPublic | None, *, product_id: str | None = None
) -> int | None:
    """Value of goods returned under the filters of a branch report, from the same snapshot. None when not known."""
    repository = resolve_analytics_repository(settings)
    if filters.q is not None or not repository_has_direct_location_ids(repository):
        return None
    scope = None
    if current_user is not None and settings.database_url.strip():
        scope = resolve_user_location_scope(
            settings,
            current_user=current_user,
            source_namespace=resolve_sales_source_profile(settings).source_namespace,
        )
    returned = total_returns(
        _resolve_source(repository).returns_parquet,
        start_date=filters.start_date,
        end_date=filters.end_date,
        category=filters.category,
        channel=filters.channel,
        product_id=product_id,
        location_id=filters.location_id,
        allowed_location_ids=(
            scope.allowed_location_public_ids if scope and scope.enforced and not scope.has_all_access else None
        ),
    )
    return None if returned is None else returned.revenue


def build_multi_branch_consolidated_report(
    settings: Settings,
    filters: ReportFilterState,
    *,
    page: int,
    page_size: int,
    include_all_rows: bool,
    unpaged: bool = False,
    db_session: Session | None = None,
    current_user: AuthUserPublic | None = None,
) -> ReportPreviewResponse:
    """Build consolidated multi-branch executive report with 0 VND reconciliation invariant."""
    profile = resolve_sales_source_profile(settings)
    can_view_cost = user_can_view_cost(current_user)
    cost_visibility = "VISIBLE" if can_view_cost else "RESTRICTED"

    # Resolve branch overview using existing V5-P1 Gold/Silver engine (enforces ORG-45 403!)
    def _run_overview(s: Session | None):
        return get_dashboard_branch_overview(
            s,
            settings=settings,
            current_user=current_user,
            start_date=filters.start_date,
            end_date=filters.end_date,
            location_id=filters.location_id,
            category=filters.category,
            channel=filters.channel,
            compare_mode=filters.compare_mode,
            grain=filters.grain or "month",
        )

    if db_session is not None:
        overview = _run_overview(db_session)
        latest_closings = _load_latest_closings_by_location(
            db_session,
            settings=settings,
            source_namespace=profile.source_namespace,
        )
    elif settings.database_url.strip():
        with session_scope(settings) as s:
            overview = _run_overview(s)
            latest_closings = _load_latest_closings_by_location(
                s,
                settings=settings,
                source_namespace=profile.source_namespace,
            )
    else:
        overview = _run_overview(None)
        latest_closings = {}

    total_gp = overview.summary.gross_profit if can_view_cost else None
    all_branches = list(overview.branches)
    if overview.unknown_bucket is not None and overview.unknown_bucket.revenue > 0:
        all_branches.append(overview.unknown_bucket)

    all_branches.sort(key=lambda b: (-b.revenue, b.location_name.lower()))

    rows: list[ReportMultiBranchRow] = []
    for idx, b in enumerate(all_branches, start=1):
        b_cogs = b.cogs if can_view_cost else None
        b_gp = b.gross_profit if can_view_cost else None
        b_margin = b.gross_margin_pct if can_view_cost else None
        b_cov = b.cost_coverage_pct if can_view_cost else None
        profit_share: float | None = None
        if can_view_cost and b_gp is not None and total_gp is not None and total_gp > 0:
            profit_share = _pct_decimal(b_gp, total_gp)

        profit_growth: float | None = None
        if can_view_cost and b.profit_share_pct is not None:
            profit_growth = None

        closing_info = latest_closings.get(b.location_id)
        closing_label = closing_info[0] if closing_info else "Chưa chốt sổ"
        closing_dt = closing_info[1] if closing_info else None

        rows.append(
            ReportMultiBranchRow(
                rank=idx,
                location_id=b.location_id,
                location_code=b.location_code,
                location_name=b.location_name,
                location_type=b.location_type,
                orders_count=b.orders_count,
                units_sold=b.units_sold,
                revenue=b.revenue,
                cogs=b_cogs,
                gross_profit=b_gp,
                gross_margin_pct=b_margin,
                cost_coverage_pct=b_cov,
                aov=b.aov,
                revenue_share_pct=b.revenue_share_pct,
                profit_share_pct=profit_share,
                previous_revenue=b.previous_revenue,
                revenue_growth_pct=b.growth_pct,
                profit_growth_pct=profit_growth,
                latest_closing_status=closing_label,
                latest_closing_date=closing_dt,
            )
        )

    sum_branch_rev = sum(r.revenue for r in rows)
    reconciliation_delta = overview.summary.revenue - sum_branch_rev

    if filters.sort_by:
        rows = _sort_models(
            rows,
            filters.sort_by,
            filters.sort_dir,
            frozenset(
                {
                    "rank",
                    "location_name",
                    "revenue",
                    "cogs",
                    "gross_profit",
                    "gross_margin_pct",
                    "orders_count",
                    "aov",
                    "revenue_share_pct",
                    "revenue_growth_pct",
                }
            ),
        )
        rows = [row.model_copy(update={"rank": idx}) for idx, row in enumerate(rows, start=1)]

    paged_rows, pagination = _paginate_rows(
        rows,
        page=page,
        page_size=page_size,
        include_all_rows=include_all_rows,
        unpaged=unpaged,
    )

    columns: list[ReportColumnMeta] = [
        ReportColumnMeta(key="rank", label="Hạng", align="center"),
        ReportColumnMeta(key="location_name", label="Chi nhánh", align="left"),
        ReportColumnMeta(key="revenue", label="Doanh thu (VND)", align="right"),
    ]
    if can_view_cost:
        columns.extend(
            [
                ReportColumnMeta(key="cogs", label="Giá vốn (VND)", align="right"),
                ReportColumnMeta(key="gross_profit", label="Lợi nhuận gộp (VND)", align="right"),
                ReportColumnMeta(key="gross_margin_pct", label="Biên lãi (%)", align="right"),
            ]
        )
    columns.extend(
        [
            ReportColumnMeta(key="orders_count", label="Đơn hàng", align="right"),
            ReportColumnMeta(key="aov", label="Đơn TB (VND)", align="right"),
            ReportColumnMeta(key="revenue_share_pct", label="Tỷ trọng DT (%)", align="right"),
            ReportColumnMeta(key="revenue_growth_pct", label="Tăng trưởng (%)", align="right"),
            ReportColumnMeta(key="latest_closing_status", label="Chốt sổ gần nhất", align="left"),
        ]
    )

    source_layer = "gold_parquet" if overview.gold_snapshot_id else "csv"
    rev_parts = [
        source_layer,
        overview.gold_snapshot_id or "csv",
        overview.updated_at.isoformat() if overview.updated_at else "",
        f"cost_vis={cost_visibility}",
        f"scope={overview.scope_mode}",
    ]
    snapshot_token = _compute_snapshot_token("multi_branch_consolidated", rev_parts, filters)

    returned = _returned_in_scope(settings, filters, current_user)
    return ReportPreviewResponse(
        report_type="multi_branch_consolidated",
        report_title="Báo cáo tổng hợp đa chi nhánh",
        currency="VND",
        data_classification=overview.data_classification,
        is_demo=overview.is_demo,
        source_layer=source_layer,
        source_name="Giao dịch bán hàng của các cơ sở",
        metric_registry_version=METRIC_REGISTRY_VERSION,
        updated_at=overview.updated_at,
        snapshot_token=snapshot_token,
        snapshot_label=(
            f"Phiên bản dữ liệu {overview.gold_snapshot_id}"
            if overview.gold_snapshot_id
            else "Dữ liệu hiện hành"
        ),
        applied_filters=filters,
        available_filters=ReportAvailableFilters(
            date_range=overview.available_date_range,
            categories=overview.available_categories,
            channels=overview.available_channels,
            locations=[opt.location_name for opt in overview.available_branches],
        ),
        summary=ReportSummaryMetrics(
            total_rows=len(rows),
            total_revenue=overview.summary.revenue,
            returned_revenue=returned,
            net_revenue=None if returned is None else overview.summary.revenue - returned,
            total_distinct_orders=overview.summary.orders_count,
            total_units_sold=overview.summary.units_sold,
            average_order_value=overview.summary.aov,
            previous_revenue=overview.summary.previous_revenue,
            delta_revenue_vnd=overview.summary.revenue_delta_vnd,
            pct_change=overview.summary.revenue_growth_pct,
            total_cogs=overview.summary.cogs if can_view_cost else None,
            total_gross_profit=overview.summary.gross_profit if can_view_cost else None,
            gross_margin_pct=overview.summary.gross_margin_pct if can_view_cost else None,
            cost_coverage_pct=overview.summary.cost_coverage_pct if can_view_cost else None,
            reconciliation_delta_vnd=reconciliation_delta,
            cost_visibility=cost_visibility,
            coverage_pct=overview.coverage_pct,
            total_locations=len(rows),
        ),
        columns=columns,
        rows=list(paged_rows),
        pagination=pagination,
    )


def build_branch_profitability_report(
    settings: Settings,
    filters: ReportFilterState,
    *,
    page: int,
    page_size: int,
    include_all_rows: bool,
    unpaged: bool = False,
    db_session: Session | None = None,
    current_user: AuthUserPublic | None = None,
) -> ReportPreviewResponse:
    """Build per-product & per-branch profitability report (requires finance:view_cost + ORG-45 scope)."""
    from app.core.errors import RolePermissionDeniedError

    if current_user is not None and not user_can_view_cost(current_user):
        raise RolePermissionDeniedError(
            "Báo cáo lợi nhuận theo sản phẩm và chi nhánh yêu cầu quyền xem giá vốn và lợi nhuận."
        )

    profile = resolve_sales_source_profile(settings)
    scope = (
        resolve_user_location_scope(
            settings,
            current_user=current_user,
            source_namespace=profile.source_namespace,
            session=db_session,
        )
        if current_user is not None
        else None
    )
    if scope is not None and filters.location_id:
        assert_location_id_permitted(scope, filters.location_id)
    if scope is not None and scope.enforced and not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()

    is_scoped_restricted = bool(scope and scope.enforced and not scope.has_all_access)
    allowed_loc_pub_ids = (
        scope.allowed_location_public_ids if is_scoped_restricted and scope else None
    )

    def _load_loc_names(s: Session | None) -> dict[str, str]:
        if s is not None:
            locs = list(
                s.scalars(
                    select(OrgLocation).where(
                        OrgLocation.source_namespace == profile.source_namespace
                    )
                )
            )
            return {loc.public_id: loc.location_name for loc in locs}
        if not settings.database_url.strip():
            return {}
        with session_scope(settings) as scoped_s:
            locs = list(
                scoped_s.scalars(
                    select(OrgLocation).where(
                        OrgLocation.source_namespace == profile.source_namespace
                    )
                )
            )
            return {loc.public_id: loc.location_name for loc in locs}

    loc_name_map = _load_loc_names(db_session)

    # Resolve standardized SP0001... filters back to external_product_id for Parquet/PG queries
    resolved_pid_filter = filters.product_id
    resolved_q_ext_id: str | None = None
    if settings.database_url.strip() and (filters.product_id or filters.q):
        def _resolve_sp_filters(s: Session) -> None:
            nonlocal resolved_pid_filter, resolved_q_ext_id
            if filters.product_id:
                mapped = load_external_id_by_product_code(
                    s,
                    source_namespace=profile.source_namespace,
                    product_code=filters.product_id,
                )
                if mapped:
                    resolved_pid_filter = mapped
            if filters.q:
                mapped_q = load_external_id_by_product_code(
                    s,
                    source_namespace=profile.source_namespace,
                    product_code=filters.q,
                )
                if mapped_q:
                    resolved_q_ext_id = mapped_q

        try:
            if db_session is not None:
                _resolve_sp_filters(db_session)
            else:
                with session_scope(settings) as scoped_s:
                    _resolve_sp_filters(scoped_s)
        except Exception:
            pass

    repository = resolve_analytics_repository(settings)
    source = _resolve_source(repository)
    has_direct_loc = repository_has_direct_location_ids(repository)

    raw_rows: list[tuple[str, str, str, str, int, int, int | None, int | None, str, int, int]] = []
    avail_range = source.available_date_range
    avail_cats = list(source.available_categories)
    avail_chans = list(source.available_channels)

    if source.silver_parquet is not None and source.silver_parquet.is_file() and has_direct_loc:
        s_lit = f"{_sql_literal(source.silver_parquet.as_posix())}, hive_partitioning=false"
        conds = ["1 = 1"]
        params: list[object] = []
        if filters.start_date is not None:
            conds.append("order_date >= ?")
            params.append(filters.start_date)
        if filters.end_date is not None:
            conds.append("order_date <= ?")
            params.append(filters.end_date)
        if filters.category is not None:
            conds.append("category = ?")
            params.append(filters.category)
        if filters.channel is not None and source.has_channel_column:
            conds.append("TRIM(CAST(channel AS VARCHAR)) = ?")
            params.append(filters.channel)
        if resolved_pid_filter is not None:
            conds.append("product_id = ?")
            params.append(resolved_pid_filter)
        if filters.location_id is not None:
            conds.append("TRIM(CAST(location_id AS VARCHAR)) = ?")
            params.append(filters.location_id)
        if allowed_loc_pub_ids is not None:
            ph = ", ".join("?" for _ in allowed_loc_pub_ids)
            conds.append(f"TRIM(CAST(location_id AS VARCHAR)) IN ({ph})")
            params.extend(allowed_loc_pub_ids)
        if filters.q is not None:
            pat = f"%{_escape_like(filters.q)}%"
            if resolved_q_ext_id:
                conds.append(
                    "(product_id = ? OR LOWER(product_id) LIKE ? ESCAPE '\\' OR LOWER(product_name) LIKE ? ESCAPE '\\')"
                )
                params.extend([resolved_q_ext_id, pat, pat])
            else:
                conds.append(
                    "(LOWER(product_id) LIKE ? ESCAPE '\\' OR LOWER(product_name) LIKE ? ESCAPE '\\')"
                )
                params.extend([pat, pat])

        where_sql = " AND ".join(conds)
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
        cov_rev_expr = (
            "CAST(COALESCE(SUM(CASE WHEN line_cogs IS NOT NULL THEN line_revenue ELSE 0 END), 0) AS BIGINT)"
            if source.has_cost_columns
            else "CAST(0 AS BIGINT)"
        )
        cov_qty_expr = (
            "CAST(COALESCE(SUM(CASE WHEN line_cogs IS NOT NULL THEN quantity ELSE 0 END), 0) AS BIGINT)"
            if source.has_cost_columns
            else "CAST(0 AS BIGINT)"
        )
        basis_expr = (
            "COALESCE(MAX(NULLIF(TRIM(CAST(cost_basis_source AS VARCHAR)), '')), 'UNVERIFIED_MISSING_COST')"
            if source.has_cost_columns
            else "'UNVERIFIED_MISSING_COST'"
        )
        conn = duckdb.connect(":memory:")
        try:
            q_rows = conn.execute(
                f"""
                SELECT
                    COALESCE(NULLIF(TRIM(CAST(location_id AS VARCHAR)), ''), 'UNKNOWN') AS loc_id,
                    CAST(product_id AS VARCHAR) AS pid,
                    MAX(CAST(product_name AS VARCHAR)) AS pname,
                    MAX(COALESCE(NULLIF(TRIM(CAST(category AS VARCHAR)), ''), 'Chưa phân loại')) AS cat,
                    CAST(COALESCE(SUM(quantity), 0) AS BIGINT) AS qty,
                    CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT) AS rev,
                    {cogs_expr} AS cogs,
                    {gp_expr} AS gp,
                    {basis_expr} AS basis,
                    {cov_rev_expr} AS cov_rev,
                    {cov_qty_expr} AS cov_qty
                FROM read_parquet({s_lit})
                WHERE {where_sql}
                GROUP BY loc_id, pid
                """,
                params,
            ).fetchall()
            for r in q_rows:
                raw_rows.append(
                    (
                        str(r[0]),
                        str(r[1]),
                        str(r[2]),
                        str(r[3]),
                        int(r[4]),
                        int(r[5]),
                        int(r[6]) if r[6] is not None else None,
                        int(r[7]) if r[7] is not None else None,
                        str(r[8]),
                        int(r[9] or 0),
                        int(r[10] or 0),
                    )
                )
        finally:
            conn.close()
    elif settings.database_url.strip():
        def _query_pg(s: Session) -> None:
            cov_rev_col = func.coalesce(
                func.sum(
                    case(
                        (SalesOrderItem.line_cogs.is_not(None), SalesOrderItem.line_revenue),
                        else_=0,
                    )
                ),
                0,
            )
            cov_qty_col = func.coalesce(
                func.sum(
                    case(
                        (SalesOrderItem.line_cogs.is_not(None), SalesOrderItem.quantity),
                        else_=0,
                    )
                ),
                0,
            )
            stmt = (
                select(
                    OrgLocation.public_id,
                    SalesOrderItem.product_id,
                    func.max(SalesOrderItem.product_name),
                    func.max(SalesOrderItem.category),
                    func.coalesce(func.sum(SalesOrderItem.quantity), 0),
                    func.coalesce(func.sum(SalesOrderItem.line_revenue), 0),
                    func.sum(SalesOrderItem.line_cogs),
                    func.sum(SalesOrderItem.line_gross_profit),
                    func.max(SalesOrderItem.cost_basis_source),
                    cov_rev_col,
                    cov_qty_col,
                )
                .join(SalesOrder, SalesOrder.id == SalesOrderItem.order_id)
                .outerjoin(OrgLocation, OrgLocation.id == SalesOrder.location_id)
                .where(SalesOrder.source_namespace == profile.source_namespace)
            )
            if filters.start_date is not None:
                stmt = stmt.where(SalesOrder.order_date >= filters.start_date)
            if filters.end_date is not None:
                stmt = stmt.where(SalesOrder.order_date <= filters.end_date)
            if filters.category is not None:
                stmt = stmt.where(SalesOrderItem.category == filters.category)
            if filters.channel is not None:
                stmt = stmt.where(SalesOrder.channel == filters.channel)
            if resolved_pid_filter is not None:
                stmt = stmt.where(SalesOrderItem.product_id == resolved_pid_filter)
            if filters.location_id is not None:
                stmt = stmt.where(OrgLocation.public_id == filters.location_id)
            if allowed_loc_pub_ids is not None:
                stmt = stmt.where(OrgLocation.public_id.in_(list(allowed_loc_pub_ids)))
            if filters.q is not None:
                pat = f"%{_escape_like(filters.q)}%"
                q_clauses = [
                    func.lower(SalesOrderItem.product_id).like(pat, escape="\\"),
                    func.lower(SalesOrderItem.product_name).like(pat, escape="\\"),
                ]
                if resolved_q_ext_id:
                    q_clauses.append(SalesOrderItem.product_id == resolved_q_ext_id)
                stmt = stmt.where(or_(*q_clauses))
            stmt = stmt.group_by(OrgLocation.public_id, SalesOrderItem.product_id)
            for r in s.execute(stmt).all():
                raw_rows.append(
                    (
                        str(r[0] or "UNKNOWN"),
                        str(r[1]),
                        str(r[2] or ""),
                        str(r[3] or "Chưa phân loại"),
                        int(r[4] or 0),
                        int(r[5] or 0),
                        int(r[6]) if r[6] is not None else None,
                        int(r[7]) if r[7] is not None else None,
                        str(r[8] or "UNVERIFIED_MISSING_COST"),
                        int(r[9] or 0),
                        int(r[10] or 0),
                    )
                )

        if db_session is not None:
            _query_pg(db_session)
        else:
            with session_scope(settings) as scoped_s:
                _query_pg(scoped_s)

    code_lookup: dict[str, str] = {}
    if raw_rows and settings.database_url.strip():
        ext_ids = {r[1] for r in raw_rows if r[1]}
        try:
            if db_session is not None:
                code_lookup = load_product_code_lookup(
                    db_session,
                    source_namespace=profile.source_namespace,
                    external_ids=ext_ids,
                )
            else:
                with session_scope(settings) as scoped_s:
                    code_lookup = load_product_code_lookup(
                        scoped_s,
                        source_namespace=profile.source_namespace,
                        external_ids=ext_ids,
                    )
        except Exception:
            code_lookup = {}

    built_pairs: list[tuple[ReportBranchProfitabilityRow, int]] = []
    for loc_pub, pid, pname, cat, qty, rev, cogs, gp, basis, cov_rev, cov_qty in raw_rows:
        avg_sell = int(round(rev / qty)) if qty > 0 else None
        # Never divide costed-only COGS by uncosted total quantity (missing cost != 0)
        avg_cost = (
            int(round(cogs / cov_qty))
            if (cov_qty > 0 and cogs is not None)
            else None
        )
        cost_basis_sell = (
            (Decimal(cov_rev) / Decimal(cov_qty))
            if (cov_qty > 0 and cov_rev > 0)
            else (Decimal(avg_sell) if avg_sell is not None else None)
        )
        prof = compute_product_profitability(
            cost_basis_sell,
            Decimal(avg_cost) if avg_cost is not None else None,
        )
        band = prof.margin_band
        if filters.margin_band != "ALL" and band != filters.margin_band:
            continue
        # Margin uses strictly cost-covered revenue as denominator (consistent with metrics/registry.py)
        margin_pct = (
            _pct_decimal(gp, cov_rev)
            if (gp is not None and cov_rev > 0)
            else (float(prof.gross_margin_pct) if prof.gross_margin_pct is not None else None)
        )
        loc_display = loc_name_map.get(loc_pub, "Chưa gán chi nhánh" if loc_pub == "UNKNOWN" else loc_pub)
        built_pairs.append(
            (
                ReportBranchProfitabilityRow(
                    rank=1,
                    location_id=loc_pub,
                    location_name=loc_display,
                    product_code=code_lookup.get(pid, pid),
                    product_id=pid,
                    product_name=pname,
                    category=cat,
                    avg_cost_price=avg_cost,
                    avg_selling_price=avg_sell,
                    quantity_sold=qty,
                    revenue=rev,
                    cogs=cogs,
                    gross_profit=gp,
                    gross_margin_pct=margin_pct,
                    margin_band=band,
                    cost_basis_source=_COST_BASIS_LABELS_VI.get(basis, basis),
                ),
                cov_rev,
            )
        )

    built_pairs.sort(
        key=lambda pair: (
            0 if pair[0].gross_profit is not None else 1,
            -(pair[0].gross_profit if pair[0].gross_profit is not None else 0),
            -pair[0].revenue,
            pair[0].product_name.lower(),
            pair[0].location_name.lower(),
        )
    )
    ranked_rows = [
        pair[0].model_copy(update={"rank": idx})
        for idx, pair in enumerate(built_pairs, start=1)
    ]

    if filters.sort_by:
        ranked_rows = _sort_models(
            ranked_rows,
            filters.sort_by,
            filters.sort_dir,
            frozenset(
                {
                    "rank",
                    "location_name",
                    "product_name",
                    "category",
                    "avg_cost_price",
                    "avg_selling_price",
                    "quantity_sold",
                    "revenue",
                    "cogs",
                    "gross_profit",
                    "gross_margin_pct",
                }
            ),
        )
        ranked_rows = [
            row.model_copy(update={"rank": idx})
            for idx, row in enumerate(ranked_rows, start=1)
        ]

    total_rev = sum(r.revenue for r in ranked_rows)
    total_qty = sum(r.quantity_sold for r in ranked_rows)
    costed_pairs = [
        (r, cov_rev)
        for r, cov_rev in built_pairs
        if r.cogs is not None and r.gross_profit is not None and cov_rev > 0
    ]
    total_cogs = sum(int(r.cogs or 0) for r, _ in costed_pairs) if costed_pairs else None
    total_gp = sum(int(r.gross_profit or 0) for r, _ in costed_pairs) if costed_pairs else None
    costed_rev = sum(cov_rev for _, cov_rev in costed_pairs)
    cost_cov = _pct_decimal(costed_rev, total_rev) if total_rev > 0 else 0.0
    gross_margin_pct = (
        _pct_decimal(total_gp, costed_rev)
        if (total_gp is not None and costed_rev > 0)
        else None
    )

    paged_rows, pagination = _paginate_rows(
        ranked_rows,
        page=page,
        page_size=page_size,
        include_all_rows=include_all_rows,
        unpaged=unpaged,
    )

    columns = [
        ReportColumnMeta(key="rank", label="Hạng", align="center"),
        ReportColumnMeta(key="location_name", label="Chi nhánh", align="left"),
        ReportColumnMeta(key="product_name", label="Sản phẩm", align="left"),
        ReportColumnMeta(key="category", label="Danh mục", align="left"),
        ReportColumnMeta(key="avg_cost_price", label="Giá gốc TB (VND)", align="right"),
        ReportColumnMeta(key="avg_selling_price", label="Giá bán TB (VND)", align="right"),
        ReportColumnMeta(key="quantity_sold", label="SL bán", align="right"),
        ReportColumnMeta(key="revenue", label="Doanh thu (VND)", align="right"),
        ReportColumnMeta(key="cogs", label="Giá vốn (VND)", align="right"),
        ReportColumnMeta(key="gross_profit", label="Lợi nhuận gộp (VND)", align="right"),
        ReportColumnMeta(key="gross_margin_pct", label="Biên lãi (%)", align="right"),
        ReportColumnMeta(key="margin_band", label="Nhóm biên", align="center"),
    ]

    rev_parts = [
        source.source_layer,
        source.snapshot_id or "pg",
        source.source_fingerprint or "",
        f"scope_loc={','.join(allowed_loc_pub_ids or ())}",
    ]
    snapshot_token = _compute_snapshot_token("branch_profitability", rev_parts, filters)

    returned = _returned_in_scope(settings, filters, current_user, product_id=resolved_pid_filter)
    return ReportPreviewResponse(
        report_type="branch_profitability",
        report_title="Báo cáo lợi nhuận sản phẩm theo chi nhánh",
        currency="VND",
        data_classification=source.data_mode,
        is_demo=source.is_demo,
        source_layer="gold_parquet" if source.source_layer == "gold_parquet" else "operational_db",
        source_name="Giao dịch bán hàng và giá vốn của các cơ sở",
        metric_registry_version=METRIC_REGISTRY_VERSION,
        updated_at=source.updated_at,
        snapshot_token=snapshot_token,
        snapshot_label=(
            f"Phiên bản dữ liệu {source.snapshot_id}"
            if source.snapshot_id
            else "Dữ liệu vận hành hiện hành"
        ),
        applied_filters=filters,
        available_filters=ReportAvailableFilters(
            date_range=avail_range,
            categories=avail_cats,
            channels=avail_chans,
            locations=sorted(
                set(r.location_name for r in ranked_rows)
            ),
        ),
        summary=ReportSummaryMetrics(
            total_rows=len(ranked_rows),
            total_revenue=total_rev,
            returned_revenue=returned,
            net_revenue=None if returned is None else total_rev - returned,
            total_units_sold=total_qty,
            total_products=len({r.product_id for r in ranked_rows}),
            total_locations=len({r.location_id for r in ranked_rows}),
            total_cogs=total_cogs,
            total_gross_profit=total_gp,
            gross_margin_pct=gross_margin_pct,
            cost_coverage_pct=cost_cov,
            cost_visibility="VISIBLE",
        ),
        columns=columns,
        rows=list(paged_rows),
        pagination=pagination,
    )


def build_multi_branch_xlsx_sheets(
    settings: Settings,
    *,
    full_report: ReportPreviewResponse,
    filters: ReportFilterState,
    meta_rows: Sequence[tuple[str, XlsxCellValue]],
    current_user: AuthUserPublic | None = None,
) -> list[WorkbookSheetSpec]:
    """Build 3-sheet executive workbook: Tổng hợp chuỗi, Chi tiết chi nhánh, Xu hướng theo kỳ."""
    can_view_cost = full_report.summary.cost_visibility != "RESTRICTED"
    s = full_report.summary

    # Sheet 1: Tổng hợp chuỗi (KPI summary + reconciliation + metadata)
    summary_rows: list[list[XlsxCellValue]] = [
        ["Tổng doanh thu toàn phạm vi (VND)", s.total_revenue],
        *(
            [
                ["Giá trị hàng trả lại (VND)", s.returned_revenue],
                ["Doanh thu thuần (VND)", s.net_revenue],
            ]
            if s.returned_revenue is not None
            else []
        ),
        ["Tổng số đơn hàng duy nhất", s.total_distinct_orders],
        ["Tổng sản lượng bán", s.total_units_sold],
        ["Giá trị đơn hàng trung bình (VND)", s.average_order_value],
        ["Số chi nhánh trong báo cáo", s.total_locations],
        ["Sai lệch đối soát chi nhánh vs tổng (VND)", s.reconciliation_delta_vnd],
    ]
    if can_view_cost:
        summary_rows.extend(
            [
                ["Tổng giá vốn (VND)", s.total_cogs],
                ["Tổng lợi nhuận gộp (VND)", s.total_gross_profit],
                ["Biên lợi nhuận gộp (%)", s.gross_margin_pct],
                ["Độ phủ dữ liệu giá vốn (%)", s.cost_coverage_pct],
            ]
        )
    if s.previous_revenue is not None:
        summary_rows.extend(
            [
                ["Doanh thu kỳ đối chiếu (VND)", s.previous_revenue],
                ["Chênh lệch so kỳ trước (VND)", s.delta_revenue_vnd],
                ["Tăng trưởng doanh thu (%)", s.pct_change],
            ]
        )
    summary_rows.append(["Thông tin đối chiếu", ""])
    for k, v in meta_rows:
        summary_rows.append([k, v])

    sheet1 = WorkbookSheetSpec(
        title="Tổng hợp chuỗi",
        headers=("Chỉ tiêu tổng hợp", "Giá trị"),
        rows=summary_rows,
    )

    # Sheet 2: Chi tiết chi nhánh
    branch_headers: list[str] = [
        "Hạng",
        "Mã chi nhánh",
        "Tên chi nhánh",
        "Loại hình",
        "Số đơn hàng",
        "Sản lượng bán",
        "Doanh thu (VND)",
    ]
    if can_view_cost:
        branch_headers.extend(
            ["Giá vốn (VND)", "Lợi nhuận gộp (VND)", "Biên lợi nhuận (%)", "Tỷ trọng lợi nhuận (%)"]
        )
    branch_headers.extend(
        [
            "Giá trị đơn TB (VND)",
            "Tỷ trọng doanh thu (%)",
            "Tăng trưởng doanh thu (%)",
            "Trạng thái chốt sổ gần nhất",
        ]
    )

    branch_rows: list[list[XlsxCellValue]] = []
    for item in full_report.rows:
        if not isinstance(item, ReportMultiBranchRow):
            continue
        row_cells: list[XlsxCellValue] = [
            item.rank,
            item.location_code,
            item.location_name,
            item.location_type,
            item.orders_count,
            item.units_sold,
            item.revenue,
        ]
        if can_view_cost:
            row_cells.extend(
                [
                    item.cogs,
                    item.gross_profit,
                    item.gross_margin_pct,
                    item.profit_share_pct,
                ]
            )
        row_cells.extend(
            [
                item.aov,
                item.revenue_share_pct,
                item.revenue_growth_pct,
                item.latest_closing_status,
            ]
        )
        branch_rows.append(row_cells)

    sheet2 = WorkbookSheetSpec(
        title="Chi tiết chi nhánh",
        headers=branch_headers,
        rows=branch_rows,
    )

    # Sheet 3: Xu hướng theo kỳ (daily trend series scoped to user & filters)
    profile = resolve_sales_source_profile(settings)
    scope = (
        resolve_user_location_scope(
            settings,
            current_user=current_user,
            source_namespace=profile.source_namespace,
        )
        if current_user is not None
        else None
    )
    allowed_locs = (
        scope.allowed_location_public_ids
        if (scope and scope.enforced and not scope.has_all_access)
        else None
    )
    repo = resolve_analytics_repository(settings)
    has_direct_loc = repository_has_direct_location_ids(repo)
    allowed_channels: tuple[str, ...] | None = None
    if not has_direct_loc and scope is not None:
        allowed_channels = resolve_sales_channels_for_scope(
            scope,
            settings=settings,
            source_namespace=profile.source_namespace,
            requested_channel=filters.channel,
            requested_location_id=filters.location_id,
        )
    ba = repo.get_business_analytics(
        start_date=filters.start_date,
        end_date=filters.end_date,
        category=filters.category,
        channel=filters.channel,
        location_id=filters.location_id if has_direct_loc else None,
        allowed_channels=allowed_channels if not has_direct_loc else None,
        allowed_location_ids=allowed_locs if has_direct_loc else None,
    )
    trend_headers = (
        ["Ngày", "Doanh thu (VND)", "Giá vốn (VND)", "Lợi nhuận gộp (VND)", "Số đơn hàng", "Sản lượng bán"]
        if can_view_cost
        else ["Ngày", "Doanh thu (VND)", "Số đơn hàng", "Sản lượng bán"]
    )
    trend_rows: list[list[XlsxCellValue]] = []
    for pt in ba.daily_trend:
        if can_view_cost:
            trend_rows.append(
                [
                    pt.date.isoformat(),
                    pt.revenue,
                    pt.total_cogs,
                    pt.total_gross_profit,
                    pt.orders_count,
                    pt.units_sold,
                ]
            )
        else:
            trend_rows.append(
                [pt.date.isoformat(), pt.revenue, pt.orders_count, pt.units_sold]
            )

    sheet3 = WorkbookSheetSpec(
        title="Xu hướng theo kỳ",
        headers=trend_headers,
        rows=trend_rows,
    )

    return [sheet1, sheet2, sheet3]
