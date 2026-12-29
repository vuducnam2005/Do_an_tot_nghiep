"""Everything the two management reports show: the whole chain, or one store.

Revenue and profit come from the shared profit calculation, stock from the ledger, decisions from the decision board
and the forecast from the published models, so a workbook never disagrees with the screens.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime
import hashlib
import math

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError, InvalidReportFilterError
from app.db.session import session_scope
from app.ml.scoped import ScopedForecastRepository
from app.modules.analytics.profit_overview import compute_profit_overview
from app.modules.analytics.profit_schemas import ProfitOverviewResponse, ProfitPlace, ProfitProduct
from app.modules.analytics.reports_schemas import (
    ReportAvailableFilters,
    ReportColumnMeta,
    ReportExecutiveOverviewRow,
    ReportFilterState,
    ReportPagination,
    ReportPreviewResponse,
    ReportSummaryMetrics,
)
from app.modules.analytics.repository import AnalyticsDataRepository
from app.modules.analytics.xlsx_styles import VN_TZ, format_date_vi, format_vnd_text
from app.modules.auth.schemas import AuthUserPublic
from app.modules.inventory.branch_stock import BranchStock, load_branch_stock
from app.modules.metrics.registry import METRIC_REGISTRY_VERSION
from app.modules.organization.access import resolve_user_location_scope_from_session
from app.modules.products.models import Product, ProductCategory
from app.modules.recommendations.policy_board import get_policy_board
from app.modules.recommendations.policy_schemas import PolicyCard
from app.modules.sales.profiles import resolve_sales_source_profile

MAX_REPORT_PRODUCT_ROWS = 20_000
FORECAST_DAYS = 7
_BOARD_PAGE = 100


@dataclass(frozen=True)
class StockLine:
    pk: int
    product_code: str
    product_name: str
    category: str
    unit: str
    minimum: int | None


@dataclass(frozen=True)
class ForecastDay:
    day: date
    expected: int
    low: int | None
    high: int | None


@dataclass(frozen=True)
class PlaceForecast:
    # None is the whole chain
    place: ProfitPlace | None
    days: list[ForecastDay]


@dataclass
class KeyReport:
    result: ProfitOverviewResponse
    products: list[ProfitProduct]
    filters: ReportFilterState
    exported_by: str
    exported_at: datetime
    can_view_stock: bool
    can_view_decisions: bool
    stock: BranchStock = field(default_factory=BranchStock)
    stock_lines: list[StockLine] = field(default_factory=list)
    decisions: list[PolicyCard] = field(default_factory=list)
    forecasts: list[PlaceForecast] = field(default_factory=list)
    forecast_note_vi: str | None = None

    @property
    def place(self) -> ProfitPlace | None:
        return self.result.selected

    @property
    def scope_label(self) -> str:
        if self.place is not None:
            return self.place.location_name
        if not self.result.can_view_all_stores:
            return " + ".join(store.location_name for store in self.result.stores) or "Cơ sở được giao"
        return f"Toàn chuỗi {len(self.result.stores)} cơ sở" if self.result.stores else "Toàn chuỗi"

    @property
    def title(self) -> str:
        return "Báo cáo Chi nhánh" if self.place is not None else "Báo cáo Tổng quan Toàn chuỗi"

    @property
    def period_label(self) -> str:
        period = self.result.period
        if period is None:
            return "Chưa có số liệu trong kỳ đã chọn"
        return f"{format_date_vi(period.start_date)} – {format_date_vi(period.end_date)}"

    @property
    def urgent_count(self) -> int:
        return sum(1 for card in self.decisions if card.severity == "CRITICAL")


@contextmanager
def _session(settings: Settings, given: Session | None) -> Iterator[Session | None]:
    if given is not None:
        yield given
    elif settings.database_url.strip():
        with session_scope(settings) as opened:
            yield opened
    else:
        yield None


def gather_key_report(
    settings: Settings,
    *,
    filters: ReportFilterState,
    current_user: AuthUserPublic,
    analytics_repository: AnalyticsDataRepository | None = None,
    db_session: Session | None = None,
    summary_only: bool = False,
) -> KeyReport:
    """`summary_only` leaves out stock, decisions and forecasts: the on-screen preview does not show them."""
    allowed = set(current_user.permissions)

    def may(permission: str) -> bool:
        return current_user.is_admin or permission in allowed

    with _session(settings, db_session) as session:
        data = compute_profit_overview(
            session,
            settings=settings,
            current_user=current_user,
            start_date=filters.start_date,
            end_date=filters.end_date,
            location_id=filters.location_id,
            category=filters.category,
            product_id=filters.product_id,
            channel=filters.channel,
            compare_mode=filters.compare_mode,
            grain=filters.grain if filters.grain in ("week", "month") else "day",
            repository=analytics_repository,
        )
        if len(data.products) > MAX_REPORT_PRODUCT_ROWS:
            raise InvalidReportFilterError(
                f"Kỳ đang chọn có {len(data.products):,} mặt hàng, vượt quá giới hạn {MAX_REPORT_PRODUCT_ROWS:,} dòng "
                "của một tệp. Vui lòng thu hẹp kỳ ngày, cơ sở hoặc nhóm hàng."
            )
        report = KeyReport(
            result=data.response,
            products=data.products,
            filters=filters,
            exported_by=current_user.display_name or current_user.username,
            exported_at=datetime.now(VN_TZ),
            can_view_stock=session is not None and may("inventory:view"),
            can_view_decisions=session is not None and may("inventory:view") and may("decisions:view"),
        )
        if session is None or summary_only:
            return report
        if report.can_view_stock:
            _add_stock(session, settings=settings, current_user=current_user, report=report)
        if report.can_view_decisions:
            _add_decisions(session, settings=settings, current_user=current_user, report=report)
        if may("forecasting:view"):
            _add_forecasts(session, settings=settings, report=report)
    return report


def _add_stock(session: Session, *, settings: Settings, current_user: AuthUserPublic, report: KeyReport) -> None:
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    conditions = [Product.source_namespace == ns, Product.status == "ACTIVE"]
    if report.filters.category:
        conditions.append(ProductCategory.name == report.filters.category)
    if report.filters.product_id:
        conditions.append(Product.external_product_id == report.filters.product_id)
    lines = [
        StockLine(
            pk=int(row.id),
            product_code=row.product_code or row.external_product_id,
            product_name=row.product_name,
            category=row.category or "Chưa phân loại",
            unit=row.unit or "Cái",
            minimum=row.reorder_point,
        )
        for row in session.execute(
            select(
                Product.id,
                Product.product_code,
                Product.external_product_id,
                Product.product_name,
                Product.unit,
                Product.reorder_point,
                ProductCategory.name.label("category"),
            )
            .outerjoin(ProductCategory, ProductCategory.id == Product.category_id)
            .where(*conditions)
        )
    ]
    stock = load_branch_stock(session, source_namespace=ns, scope=scope)
    if report.place is not None:
        stock.stores = [place for place in stock.stores if place.location_id == report.place.location_id]
    empty = {
        line.pk: sum(1 for place in stock.stores if place.pk in stock.units.get(line.pk, {}) and not stock.at(line.pk, place))
        for line in lines
    }
    short = {
        line.pk: sum(1 for place in stock.stores if stock.is_short(line.pk, place, product_minimum=line.minimum))
        for line in lines
    }
    lines.sort(key=lambda line: (-empty[line.pk], -short[line.pk], line.product_name))
    report.stock, report.stock_lines = stock, lines[:MAX_REPORT_PRODUCT_ROWS]


def _add_decisions(session: Session, *, settings: Settings, current_user: AuthUserPublic, report: KeyReport) -> None:
    page = 1
    while True:
        board = get_policy_board(
            session,
            settings=settings,
            current_user=current_user,
            location_id=report.place.location_id if report.place else None,
            page=page,
            page_size=_BOARD_PAGE,
        )
        report.decisions += [
            card
            for card in board.cards
            if (not report.filters.category or card.category == report.filters.category)
            and (not report.filters.product_id or card.product_id == report.filters.product_id)
        ]
        if page * _BOARD_PAGE >= board.total or not board.cards:
            return
        page += 1


def _add_forecasts(session: Session, *, settings: Settings, report: KeyReport) -> None:
    """Published forecasts only. A place without one is left out and the note says so."""
    wanted: list[ProfitPlace | None] = [report.place] if report.place else [*report.result.stores]
    if report.place is None and report.result.can_view_all_stores:
        wanted.insert(0, None)
    repository = ScopedForecastRepository(settings=settings)
    missing = []
    for place in wanted:
        try:
            found = repository.get_scoped_latest(
                scope_type="location" if place else "overall",
                location_id=place.location_id if place else None,
                horizon=FORECAST_DAYS,
                target_metric="revenue",
                session=session,
            )
        except AppServiceError:
            missing.append(place)
            continue
        if found.status != "READY" or not found.predictions:
            missing.append(place)
            continue
        report.forecasts.append(
            PlaceForecast(
                place=place,
                days=[
                    ForecastDay(
                        day=point.date,
                        expected=point.predicted_value,
                        low=point.lower_bound,
                        high=point.upper_bound,
                    )
                    for point in found.predictions
                ],
            )
        )
    if missing:
        names = ", ".join(place.location_name if place else "Toàn chuỗi" for place in missing)
        report.forecast_note_vi = f"Chưa có dự báo dùng được cho: {names}."


def snapshot_token(report: KeyReport) -> str:
    """Changes when the figures, the filters or what this account may see change."""
    result = report.result
    parts = [
        result.snapshot_id or "csv",
        str(result.updated_at),
        report.filters.model_dump_json(exclude_none=True),
        str((result.can_view_cost, report.can_view_stock, report.can_view_decisions, report.scope_label)),
        result.totals.model_dump_json(),
    ]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:32]


def format_growth(value: float | None, *, unit: str = "%") -> str | None:
    if value is None:
        return None
    return f"{'+' if value > 0 else ''}{value:.1f}{unit}".replace(".", ",")


def build_key_report_preview(report: KeyReport, *, page: int = 1, page_size: int = 25) -> ReportPreviewResponse:
    result, totals, before = report.result, report.result.totals, report.result.previous
    period_note = f"Kỳ {report.period_label}"

    def row(section: str, label: str, value: str, growth: str | None, note: str) -> ReportExecutiveOverviewRow:
        return ReportExecutiveOverviewRow(
            section_vi=section, metric_label_vi=label, value_display=value, comparison_display=growth, note_vi=note
        )

    def count(value: int) -> str:
        return f"{value:,}".replace(",", ".")

    rows = [
        row(
            "Kết quả kinh doanh",
            "Doanh thu thuần",
            format_vnd_text(totals.net_revenue),
            format_growth(before.net_revenue_growth_pct) if before else None,
            period_note,
        )
    ]
    if totals.returned_revenue is not None:
        rows.append(
            row("Kết quả kinh doanh", "Hàng trả lại", format_vnd_text(totals.returned_revenue), None, "Theo ngày nhận hàng trả")
        )
    if result.can_view_cost:
        margin = "Chưa đủ dữ liệu" if totals.gross_margin_pct is None else f"{totals.gross_margin_pct:.1f}%".replace(".", ",")
        coverage = totals.cost_coverage_pct
        covered = "Chưa có giá vốn để tính" if coverage is None else f"Đã có giá vốn cho {coverage:.0f}% doanh thu"
        rows += [
            row(
                "Kết quả kinh doanh",
                "Lãi gộp",
                format_vnd_text(totals.gross_profit),
                format_growth(before.gross_profit_growth_pct) if before else None,
                covered,
            ),
            row(
                "Kết quả kinh doanh",
                "Biên lãi gộp",
                margin,
                format_growth(before.margin_change_points, unit=" điểm %") if before else None,
                "Chưa trừ chi phí mặt bằng, điện nước và nhân sự",
            ),
        ]
    rows += [
        row(
            "Bán hàng",
            "Số đơn hàng",
            count(totals.orders_count),
            format_growth(before.orders_growth_pct) if before else None,
            "Mỗi đơn chỉ tính một lần",
        ),
        row("Bán hàng", "Số lượng bán", count(totals.units_sold), None, "Tổng sản phẩm bán ra"),
        row("Bán hàng", "Giá trị trung bình mỗi đơn", format_vnd_text(totals.aov), None, "Doanh thu chia cho số đơn"),
    ]
    token = snapshot_token(report)
    pages = max(1, math.ceil(len(rows) / page_size))
    shown = max(1, min(page, pages))
    return ReportPreviewResponse(
        report_type="executive_overview",
        report_title=report.title if report.place is None else f"{report.title} — {report.place.location_name}",
        currency="VND",
        data_classification=result.data_classification,
        is_demo=result.is_demo,
        source_layer="gold_parquet" if result.snapshot_id else "csv",
        source_name="Giao dịch bán hàng và sổ kho",
        metric_registry_version=METRIC_REGISTRY_VERSION,
        updated_at=result.updated_at,
        snapshot_token=token,
        snapshot_label=(
            f"Số liệu cập nhật lúc {result.updated_at.astimezone(VN_TZ):%H:%M %d/%m/%Y}"
            if result.updated_at
            else "Số liệu hiện hành"
        ),
        applied_filters=report.filters,
        available_filters=ReportAvailableFilters(
            date_range=result.available_range, categories=result.categories_available, channels=[], locations=[]
        ),
        summary=ReportSummaryMetrics(
            total_rows=len(rows),
            total_revenue=totals.revenue,
            returned_revenue=totals.returned_revenue,
            net_revenue=totals.net_revenue,
            total_distinct_orders=totals.orders_count,
            total_units_sold=totals.units_sold,
            average_order_value=totals.aov,
            previous_revenue=before.revenue if before else None,
            delta_revenue_vnd=totals.revenue - before.revenue if before else None,
            pct_change=before.net_revenue_growth_pct if before else None,
            total_cogs=totals.cogs if totals.cogs is None else max(0, totals.cogs),
            total_gross_profit=totals.gross_profit,
            gross_margin_pct=totals.gross_margin_pct,
            cost_coverage_pct=totals.cost_coverage_pct,
            cost_visibility="VISIBLE" if result.can_view_cost else "RESTRICTED",
        ),
        columns=[
            ReportColumnMeta(key="section_vi", label="Nhóm nội dung", align="left"),
            ReportColumnMeta(key="metric_label_vi", label="Chỉ tiêu", align="left"),
            ReportColumnMeta(key="value_display", label="Giá trị kỳ này", align="right"),
            ReportColumnMeta(key="comparison_display", label="So với kỳ trước", align="right"),
            ReportColumnMeta(key="note_vi", label="Ghi chú", align="left"),
        ],
        rows=list(rows[(shown - 1) * page_size : shown * page_size]),
        pagination=ReportPagination(total=len(rows), page=shown, page_size=page_size, total_pages=pages),
    )
