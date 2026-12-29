from __future__ import annotations

import csv
import hashlib
import io
import math
import re
from collections import defaultdict
from collections.abc import Hashable
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Literal

import duckdb
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.business_time import vietnam_today
from app.core.config import Settings
from app.core.errors import (
    DatabaseUnavailableError,
    GoldDatasetNotReadyError,
    InvalidReportFilterError,
    LocationAccessDeniedError,
    ReportSnapshotChangedError,
)
from app.modules.organization.access import (
    assert_location_id_permitted,
    assert_location_name_permitted,
    resolve_sales_channels_for_scope,
    resolve_user_location_scope,
)
from app.data_pipeline.schemas import DataClassification
from app.db.session import session_scope
from app.ml.repository import ForecastRepository
from app.ml.schemas import IntervalStatus
from app.modules.analytics.repository import (
    AnalyticsDataRepository,
    CsvDemoAnalyticsRepository,
    GoldDuckDbAnalyticsRepository,
    _sql_literal,
    repository_has_direct_location_ids,
    resolve_analytics_repository,
)
from app.modules.analytics.branch_reports_builder import (
    build_branch_profitability_report,
    build_multi_branch_consolidated_report,
    build_multi_branch_xlsx_sheets,
)
from app.modules.analytics.key_report import build_key_report_preview, gather_key_report
from app.modules.analytics.key_report_xlsx import render_key_report_xlsx
from app.modules.analytics.product_catalog_xlsx import (
    CatalogExportBundle,
    gather_product_catalog_export_bundle,
    render_product_catalog_xlsx_bytes,
)
from app.modules.analytics.xlsx_styles import format_datetime_vn
from app.modules.analytics.report_xlsx_builder import (
    build_unified_report_xlsx_bytes,
    render_multi_branch_xlsx_with_xlsxwriter,
)
from app.modules.analytics.returns import NO_RETURNS, ReturnedGoods, query_returns
from app.modules.analytics.reports_schemas import (
    ReportAvailableFilters,
    ReportBranchProfitabilityRow,
    ReportColumnMeta,
    ReportDailyRevenueRow,
    ReportExecutiveOverviewRow,
    ReportExportFormat,
    ReportFilterState,
    ReportForecastRow,
    ReportInventoryRow,
    ReportInventoryStatusCode,
    ReportMarginBandFilter,
    ReportMultiBranchRow,
    ReportPagination,
    ReportPeriodGrain,
    ReportPeriodRevenueRow,
    ReportPreviewResponse,
    ReportProductCatalogRow,
    ReportProductPerformanceRow,
    ReportProductStatusFilter,
    ReportRowItem,
    ReportSourceLayer,
    ReportStockLevelFilter,
    ReportStorePerformanceRow,
    ReportSummaryMetrics,
    ReportType,
    ReportVarianceComparisonRow,
)
from app.modules.analytics.schemas import DateRange
from app.modules.analytics.service import load_sales_records
from app.modules.analytics.xlsx_writer import (
    XLSX_MEDIA_TYPE,
    XlsxCellValue,
    build_multi_sheet_workbook_bytes,
    build_openxml_workbook_bytes,
)
from app.modules.metrics.registry import (
    METRIC_REGISTRY_VERSION,
    compute_average_order_value_nullable,
)
from app.modules.metrics.schemas import MetricCompareMode
from app.modules.auth.schemas import AuthUserPublic, get_permissions_for_role
from app.modules.products.code_allocator import (
    load_external_id_by_product_code,
    load_product_code_lookup,
)
from app.modules.products.models import (
    InventoryLocationStock,
    Product,
)
from app.modules.products.parser import normalize_category_key
from app.modules.sales.profiles import resolve_sales_source_profile

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_FORMULA_PREFIX_CHARS = ("=", "+", "-", "@")
_RAW_CONTROL_PREFIX_CHARS = ("\t", "\r")
MAX_PRINT_ALL_ROWS = 5_000
MAX_EXPORT_ROWS = 100_000

_SORTABLE_COLUMNS_BY_REPORT_TYPE: dict[ReportType, frozenset[str]] = {
    "executive_overview": frozenset(),
    "multi_branch_consolidated": frozenset(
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
    "branch_profitability": frozenset(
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
    "daily_revenue": frozenset(
        {"date", "revenue", "returned_revenue", "net_revenue", "distinct_orders", "units_sold"}
    ),
    "period_revenue": frozenset(
        {
            "bucket_start",
            "period_label",
            "revenue",
            "distinct_orders",
            "units_sold",
            "average_order_value",
            "comparison_revenue",
            "delta_revenue_vnd",
            "pct_change",
        }
    ),
    "product_performance": frozenset(
        {
            "rank",
            "product_id",
            "product_name",
            "category",
            "units_sold",
            "revenue",
            "returned_revenue",
            "net_revenue",
            "distinct_orders",
        }
    ),
    "store_performance": frozenset(
        {
            "store_name",
            "revenue",
            "share_pct",
            "distinct_orders",
            "units_sold",
            "previous_revenue",
            "delta_revenue_vnd",
            "pct_change",
        }
    ),
    "variance_comparison": frozenset(
        {
            "bridge_group",
            "item_label",
            "previous_revenue_vnd",
            "current_revenue_vnd",
            "delta_revenue_vnd",
            "pct_change",
            "share_of_change_pct",
        }
    ),
    "current_inventory": frozenset(
        {
            "snapshot_date",
            "product_id",
            "product_name",
            "category",
            "location",
            "quantity_on_hand",
            "reorder_level",
            "stock_status_label",
        }
    ),
    "revenue_forecast_7d": frozenset(
        {"step", "forecast_date", "predicted_revenue", "lower_bound", "upper_bound"}
    ),
}

REPORT_TITLES: dict[ReportType, str] = {
    "executive_overview": "Báo cáo Tổng quan Toàn chuỗi",
    "product_catalog": "Danh mục sản phẩm & Bảng giá kinh doanh",
    "multi_branch_consolidated": "Báo cáo tổng hợp đa chi nhánh (Doanh thu & Lợi nhuận)",
    "branch_profitability": "Báo cáo lợi nhuận theo sản phẩm và chi nhánh",
    "daily_revenue": "Báo cáo doanh thu theo ngày",
    "period_revenue": "Báo cáo doanh thu theo tuần và tháng",
    "product_performance": "Báo cáo hiệu quả sản phẩm",
    "store_performance": "Báo cáo hiệu suất theo chi nhánh và kênh bán",
    "variance_comparison": "Báo cáo đối chiếu biến động giữa hai kỳ",
    "current_inventory": "Báo cáo tồn kho hiện tại",
    "revenue_forecast_7d": "Báo cáo dự báo doanh thu 7 ngày",
}

REPORT_FILENAME_SLUGS: dict[ReportType, str] = {
    "executive_overview": "tong-quan-toan-chuoi",
    "product_catalog": "danh-muc-san-pham",
    "multi_branch_consolidated": "tong-hop-da-chi-nhanh",
    "branch_profitability": "loi-nhuan-chi-nhanh",
    "daily_revenue": "doanh-thu-theo-ngay",
    "period_revenue": "doanh-thu-tuan-thang",
    "product_performance": "hieu-qua-san-pham",
    "store_performance": "hieu-suat-chi-nhanh",
    "variance_comparison": "doi-chieu-bien-dong",
    "current_inventory": "ton-kho-hien-tai",
    "revenue_forecast_7d": "du-bao-7-ngay",
}


def required_permissions_for_report(report_type: ReportType) -> tuple[str, ...]:
    """Return all RBAC permissions required to preview or export a report type."""
    if report_type == "executive_overview":
        return ("analytics:view",)
    if report_type == "product_catalog":
        return ("products:view",)
    if report_type == "multi_branch_consolidated":
        return ("analytics:view", "org:view")
    if report_type == "branch_profitability":
        return ("analytics:view", "finance:view_cost")
    if report_type in (
        "daily_revenue",
        "period_revenue",
        "product_performance",
        "variance_comparison",
    ):
        return ("analytics:view",)
    if report_type == "store_performance":
        return ("analytics:view", "org:view")
    if report_type == "current_inventory":
        return ("products:view", "inventory:view")
    return ("forecasting:view",)


def ensure_user_can_access_report(
    user: AuthUserPublic,
    report_type: ReportType,
) -> None:
    """Enforce per-report RBAC permissions matching underlying domain endpoints."""
    from app.core.errors import RolePermissionDeniedError

    for permission in required_permissions_for_report(report_type):
        if permission not in user.permissions:
            raise RolePermissionDeniedError()


def _normalize_optional_text(
    raw: str | None,
    *,
    max_length: int,
    field_label: str,
) -> str | None:
    if raw is None:
        return None
    cleaned = _CONTROL_CHARS_RE.sub("", raw).strip()
    if not cleaned:
        return None
    if len(cleaned) > max_length:
        raise InvalidReportFilterError(
            f"{field_label} không được vượt quá {max_length} ký tự."
        )
    return cleaned


def validate_report_filters(
    report_type: ReportType,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
    channel: str | None = None,
    product_id: str | None = None,
    location_id: str | None = None,
    location: str | None = None,
    grain: ReportPeriodGrain | None = None,
    compare_mode: MetricCompareMode = "none",
    stock_level: ReportStockLevelFilter = "ALL",
    status: ReportProductStatusFilter = "ALL",
    margin_band: ReportMarginBandFilter = "ALL",
    q: str | None = None,
    sort_by: str | None = None,
    sort_dir: Literal["asc", "desc"] = "desc",
) -> ReportFilterState:
    """Validate and normalize filters fail-closed according to report semantics."""
    norm_category = _normalize_optional_text(
        category, max_length=120, field_label="Tên danh mục"
    )
    norm_channel = _normalize_optional_text(
        channel, max_length=120, field_label="Kênh bán hàng"
    )
    norm_product_id = _normalize_optional_text(
        product_id, max_length=120, field_label="Mã sản phẩm"
    )
    norm_location_id = _normalize_optional_text(
        location_id, max_length=32, field_label="Mã đơn vị"
    )
    norm_location = _normalize_optional_text(
        location, max_length=120, field_label="Tên địa điểm"
    )
    norm_q = _normalize_optional_text(
        q, max_length=100, field_label="Từ khóa tìm kiếm"
    )
    norm_sort_by = _normalize_optional_text(
        sort_by, max_length=64, field_label="Cột sắp xếp"
    )
    if norm_sort_by is not None:
        allowed_sort = _SORTABLE_COLUMNS_BY_REPORT_TYPE.get(report_type, frozenset())
        if norm_sort_by not in allowed_sort:
            raise InvalidReportFilterError(
                "Cột sắp xếp không được hỗ trợ cho loại báo cáo đang chọn."
            )
    norm_sort_dir: Literal["asc", "desc"] = "asc" if sort_dir == "asc" else "desc"

    if start_date is not None and end_date is not None and start_date > end_date:
        raise InvalidReportFilterError(
            "Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc."
        )

    eff_grain: ReportPeriodGrain | None = grain
    eff_compare: MetricCompareMode = compare_mode

    if margin_band != "ALL" and report_type not in ("branch_profitability", "product_catalog"):
        raise InvalidReportFilterError(
            "Bộ lọc dải biên lợi nhuận chỉ áp dụng cho báo cáo lợi nhuận chi nhánh và danh mục sản phẩm."
        )

    if report_type == "executive_overview":
        if (
            norm_location
            or stock_level != "ALL"
            or status != "ALL"
            or norm_q
        ):
            raise InvalidReportFilterError(
                "Báo cáo tổng quan quản trị chỉ hỗ trợ lọc theo khoảng ngày, chi nhánh, nhóm hàng, sản phẩm, kênh bán, độ chi tiết và chế độ đối chiếu."
            )
    elif report_type == "product_catalog":
        if (
            start_date is not None
            or end_date is not None
            or norm_channel is not None
            or norm_location is not None
            or eff_grain is not None
            or eff_compare != "none"
            or stock_level != "ALL"
        ):
            raise InvalidReportFilterError(
                "Báo cáo danh mục sản phẩm phản ánh bảng giá và tồn kho hiện tại; chỉ hỗ trợ lọc nhóm hàng, chi nhánh, trạng thái kinh doanh, dải biên lãi và từ khóa."
            )
    elif report_type == "multi_branch_consolidated":
        if (
            norm_location
            or norm_product_id
            or stock_level != "ALL"
            or status != "ALL"
            or norm_q
        ):
            raise InvalidReportFilterError(
                "Báo cáo tổng hợp đa chi nhánh chỉ hỗ trợ lọc khoảng ngày, danh mục, kênh bán, chi nhánh và chế độ so kỳ."
            )
    elif report_type == "branch_profitability":
        if (
            norm_location
            or stock_level != "ALL"
            or status != "ALL"
            or eff_grain is not None
            or eff_compare != "none"
        ):
            raise InvalidReportFilterError(
                "Báo cáo lợi nhuận theo chi nhánh chỉ hỗ trợ lọc khoảng ngày, danh mục, kênh bán, chi nhánh, mã sản phẩm, dải biên lợi nhuận và từ khóa."
            )
    elif report_type == "daily_revenue":
        if (
            norm_location
            or stock_level != "ALL"
            or status != "ALL"
            or norm_q
            or eff_grain is not None
            or eff_compare != "none"
        ):
            raise InvalidReportFilterError(
                "Báo cáo doanh thu theo ngày chỉ hỗ trợ lọc theo khoảng ngày, danh mục, kênh bán hàng, đơn vị và sản phẩm."
            )
    elif report_type == "period_revenue":
        if norm_location or stock_level != "ALL" or status != "ALL" or norm_q:
            raise InvalidReportFilterError(
                "Báo cáo doanh thu tuần/tháng chỉ hỗ trợ lọc khoảng ngày, mức gộp tuần/tháng, chế độ so sánh, danh mục, kênh bán, đơn vị và sản phẩm."
            )
        if eff_grain is None:
            eff_grain = "month"
    elif report_type == "product_performance":
        if (
            norm_location
            or stock_level != "ALL"
            or status != "ALL"
            or eff_grain is not None
            or eff_compare != "none"
        ):
            raise InvalidReportFilterError(
                "Báo cáo hiệu quả sản phẩm chỉ hỗ trợ lọc khoảng ngày, danh mục, kênh bán hàng, đơn vị, mã sản phẩm và từ khóa."
            )
    elif report_type == "store_performance":
        if (
            norm_location
            or stock_level != "ALL"
            or status != "ALL"
            or norm_q
            or eff_grain is not None
        ):
            raise InvalidReportFilterError(
                "Báo cáo hiệu suất chi nhánh chỉ hỗ trợ lọc khoảng ngày, chế độ so kỳ, danh mục, kênh bán, đơn vị và sản phẩm."
            )
    elif report_type == "variance_comparison":
        if (
            norm_location
            or stock_level != "ALL"
            or status != "ALL"
            or norm_q
            or eff_grain is not None
        ):
            raise InvalidReportFilterError(
                "Báo cáo đối chiếu biến động chỉ hỗ trợ lọc khoảng ngày, chế độ so kỳ, danh mục, kênh bán, đơn vị và sản phẩm."
            )
        if eff_compare == "none":
            eff_compare = "previous_period"
    elif report_type == "current_inventory":
        if start_date is not None or end_date is not None:
            raise InvalidReportFilterError(
                "Báo cáo tồn kho hiện tại phản ánh số liệu thực tế mới nhất, không hỗ trợ lọc khoảng ngày lịch sử."
            )
        if (
            norm_channel is not None
            or norm_product_id is not None
            or norm_location_id is not None
            or eff_grain is not None
            or eff_compare != "none"
        ):
            raise InvalidReportFilterError(
                "Báo cáo tồn kho hiện tại chưa hỗ trợ lọc theo kênh bán hàng hoặc mã sản phẩm cụ thể."
            )
    elif report_type == "revenue_forecast_7d":
        if (
            start_date is not None
            or end_date is not None
            or norm_category is not None
            or norm_channel is not None
            or norm_product_id is not None
            or norm_location_id is not None
            or norm_location is not None
            or eff_grain is not None
            or eff_compare != "none"
            or stock_level != "ALL"
            or status != "ALL"
            or norm_q is not None
        ):
            raise InvalidReportFilterError(
                "Báo cáo dự báo doanh thu 7 ngày chỉ áp dụng cho tổng doanh thu toàn hệ thống, không hỗ trợ lọc theo danh mục, địa điểm hoặc sản phẩm."
            )

    return ReportFilterState(
        start_date=start_date,
        end_date=end_date,
        category=norm_category,
        channel=norm_channel,
        product_id=norm_product_id,
        location_id=norm_location_id,
        location=norm_location,
        grain=eff_grain,
        compare_mode=eff_compare,
        stock_level=stock_level,
        status=status,
        margin_band=margin_band,
        q=norm_q,
        sort_by=norm_sort_by,
        sort_dir=norm_sort_dir,
    )


def sanitize_csv_cell(value: str | None) -> str:
    """Neutralize spreadsheet formula injection while preserving legitimate UTF-8 text."""
    if value is None:
        return ""
    cleaned = str(value).replace("\x00", "")
    if not cleaned:
        return ""
    if cleaned[0] in _RAW_CONTROL_PREFIX_CHARS:
        return f"'{cleaned}"
    stripped = cleaned.lstrip(" \t\r\n")
    if stripped and stripped[0] in _FORMULA_PREFIX_CHARS:
        return f"'{cleaned}"
    return cleaned


def _compute_snapshot_token(
    report_type: ReportType,
    revision_parts: list[str],
    filters: ReportFilterState,
) -> str:
    extra_parts: list[str] = []
    if filters.channel:
        extra_parts.append(f"channel={filters.channel}")
    if filters.product_id:
        extra_parts.append(f"product_id={filters.product_id}")
    if filters.location_id:
        extra_parts.append(f"location_id={filters.location_id}")
    if filters.grain:
        extra_parts.append(f"grain={filters.grain}")
    if filters.compare_mode != "none":
        extra_parts.append(f"compare_mode={filters.compare_mode}")
    if filters.margin_band != "ALL":
        extra_parts.append(f"margin_band={filters.margin_band}")
    if filters.sort_by:
        extra_parts.append(f"sort={filters.sort_by}:{filters.sort_dir}")
    payload = "|".join(
        [
            report_type,
            *revision_parts,
            filters.start_date.isoformat() if filters.start_date else "",
            filters.end_date.isoformat() if filters.end_date else "",
            filters.category or "",
            filters.location or "",
            filters.stock_level,
            filters.status,
            filters.q or "",
            *extra_parts,
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _escape_sql_like(raw_query: str) -> str:
    return (
        raw_query.lower()
        .replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


def _source_label_for(classification: DataClassification) -> str:
    if classification == "REAL_DATA":
        return "Dữ liệu thực tế đã xác nhận"
    if classification == "EXTERNAL_RESEARCH_DATA":
        return "Dữ liệu nghiên cứu ngoài"
    return "Dữ liệu tổng hợp"


def _apply_report_sort(
    all_rows: list[ReportRowItem],
    *,
    report_type: ReportType,
    filters: ReportFilterState,
) -> list[ReportRowItem]:
    if not filters.sort_by:
        return all_rows
    allowed = _SORTABLE_COLUMNS_BY_REPORT_TYPE.get(report_type, frozenset())
    if filters.sort_by not in allowed:
        return all_rows
    field = filters.sort_by
    reverse = filters.sort_dir == "desc"
    non_null = [r for r in all_rows if getattr(r, field, None) is not None]
    nulls = [r for r in all_rows if getattr(r, field, None) is None]

    def _sort_key(item: ReportRowItem) -> object:
        val = getattr(item, field, None)
        if isinstance(val, str):
            return val.lower()
        return val

    non_null.sort(key=_sort_key, reverse=reverse)
    sorted_rows = non_null + nulls
    if report_type == "product_performance":
        return [
            r.model_copy(update={"rank": idx}) if isinstance(r, ReportProductPerformanceRow) else r
            for idx, r in enumerate(sorted_rows, start=1)
        ]
    return sorted_rows


def _paginate_rows(
    all_rows: list[ReportRowItem],
    *,
    page: int,
    page_size: int,
    include_all_rows: bool,
    unpaged: bool = False,
) -> tuple[list[ReportRowItem], ReportPagination]:
    total = len(all_rows)
    if unpaged:
        if total > MAX_EXPORT_ROWS:
            raise InvalidReportFilterError(
                f"Số dòng kết xuất ({total:,}) vượt quá giới hạn an toàn {MAX_EXPORT_ROWS:,} dòng cho một tệp. "
                "Vui lòng thu hẹp khoảng thời gian hoặc bộ lọc để xuất từng phần.".replace(",", ".")
            )
        return all_rows, ReportPagination(
            total=total,
            page=1,
            page_size=max(total, 1),
            total_pages=1 if total > 0 else 0,
        )
    if include_all_rows:
        if total > MAX_PRINT_ALL_ROWS:
            raise InvalidReportFilterError(
                f"Số dòng vượt quá giới hạn xem đầy đủ ({MAX_PRINT_ALL_ROWS} dòng). Vui lòng thu hẹp bộ lọc hoặc tải tệp CSV."
            )
        return all_rows, ReportPagination(
            total=total,
            page=1,
            page_size=max(total, 1),
            total_pages=1 if total > 0 else 0,
        )

    total_pages = math.ceil(total / page_size) if total > 0 else 0
    offset = (page - 1) * page_size
    sliced = all_rows[offset : offset + page_size]
    return sliced, ReportPagination(
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


_REVENUE_COLUMNS = (
    ReportColumnMeta(key="revenue", label="Doanh thu (VND)", align="right"),
    ReportColumnMeta(key="returned_revenue", label="Hàng trả lại (VND)", align="right"),
    ReportColumnMeta(key="net_revenue", label="Doanh thu thuần (VND)", align="right"),
)
_REVENUE_HEADERS = tuple(column.label for column in _REVENUE_COLUMNS)


def _sales_columns(report_type: Literal["daily_revenue", "product_performance"]) -> list[ReportColumnMeta]:
    if report_type == "daily_revenue":
        return [
            ReportColumnMeta(key="date", label="Ngày", align="left"),
            *_REVENUE_COLUMNS,
            ReportColumnMeta(key="distinct_orders", label="Số đơn hàng", align="right"),
            ReportColumnMeta(key="units_sold", label="Số lượng bán", align="right"),
        ]
    return [
        ReportColumnMeta(key="rank", label="Hạng", align="center"),
        ReportColumnMeta(key="product_id", label="Mã sản phẩm", align="left"),
        ReportColumnMeta(key="product_name", label="Tên sản phẩm", align="left"),
        ReportColumnMeta(key="category", label="Danh mục", align="left"),
        ReportColumnMeta(key="units_sold", label="Số lượng bán", align="right"),
        *_REVENUE_COLUMNS,
        ReportColumnMeta(key="distinct_orders", label="Số đơn có sản phẩm", align="right"),
    ]


def _rows_with_returns(
    rows: list[ReportRowItem],
    returned: dict[Hashable, ReturnedGoods] | None,
    report_type: Literal["daily_revenue", "product_performance"],
) -> list[ReportRowItem]:
    """Put returns beside sales. A day or product that only has returns gets its own row, so rows add up to the total."""
    if returned is None:
        return rows
    left = dict(returned)
    merged: list[ReportRowItem] = []
    for row in rows:
        back = left.pop(row.date if report_type == "daily_revenue" else row.product_id, NO_RETURNS).revenue
        merged.append(row.model_copy(update={"returned_revenue": back, "net_revenue": row.revenue - back}))
    for key, goods in left.items():
        figures = {
            "revenue": 0,
            "distinct_orders": 0,
            "units_sold": 0,
            "returned_revenue": goods.revenue,
            "net_revenue": -goods.revenue,
        }
        merged.append(
            ReportDailyRevenueRow(date=key, **figures)
            if report_type == "daily_revenue"
            else ReportProductPerformanceRow(
                rank=len(merged) + 1,
                product_id=str(key),
                product_name=goods.product_name,
                category=goods.category,
                **figures,
            )
        )
    if report_type == "daily_revenue":
        merged.sort(key=lambda row: row.date)
    return merged


def _build_gold_sales_report(
    repository: GoldDuckDbAnalyticsRepository,
    report_type: Literal["daily_revenue", "product_performance"],
    filters: ReportFilterState,
    *,
    page: int,
    page_size: int,
    include_all_rows: bool,
    unpaged: bool = False,
    allowed_channels: tuple[str, ...] | None = None,
    allowed_location_ids: tuple[str, ...] | None = None,
) -> ReportPreviewResponse:
    snapshot = repository._load_snapshot()  # noqa: SLF001
    manifest = snapshot.manifest
    summary_parquet = snapshot.summary_parquet
    daily_parquet = snapshot.daily_parquet
    product_parquet = snapshot.product_parquet
    category_parquet = snapshot.category_parquet
    silver_parquet = snapshot.silver_valid_parquet

    conn = duckdb.connect(":memory:")
    try:
        s_row = conn.execute(
            f"""
            SELECT
                period_start,
                period_end,
                total_revenue,
                total_orders,
                total_quantity_sold
            FROM read_parquet({_sql_literal(summary_parquet.as_posix())})
            LIMIT 1
            """
        ).fetchone()
        if s_row is None:
            raise GoldDatasetNotReadyError()
        p_start, p_end, full_rev, full_orders, full_qty = s_row
        available_range = (
            DateRange(start_date=p_start, end_date=p_end)
            if p_start is not None and p_end is not None
            else None
        )

        if category_parquet is not None and category_parquet.is_file():
            cat_rows = conn.execute(
                f"SELECT DISTINCT category FROM read_parquet({_sql_literal(category_parquet.as_posix())}) ORDER BY category ASC"
            ).fetchall()
            available_categories = [str(r[0]) for r in cat_rows]
        elif silver_parquet is not None and silver_parquet.is_file():
            cat_rows = conn.execute(
                f"SELECT DISTINCT category FROM read_parquet({_sql_literal(silver_parquet.as_posix())}) ORDER BY category ASC"
            ).fetchall()
            available_categories = [str(r[0]) for r in cat_rows]
        else:
            available_categories = []

        silver_columns: set[str] = set()
        available_channels: list[str] = []
        if silver_parquet is not None and silver_parquet.is_file():
            silver_lit = _sql_literal(silver_parquet.as_posix())
            silver_columns = {
                str(col[0])
                for col in conn.execute(
                    f"DESCRIBE SELECT * FROM read_parquet({silver_lit})"
                ).fetchall()
            }
            if "channel" in silver_columns:
                chan_rows = conn.execute(
                    f"""
                    SELECT DISTINCT TRIM(CAST(channel AS VARCHAR))
                    FROM read_parquet({silver_lit})
                    WHERE channel IS NOT NULL
                      AND TRIM(CAST(channel AS VARCHAR)) <> ''
                    ORDER BY 1 ASC
                    """
                ).fetchall()
                available_channels = [str(r[0]) for r in chan_rows]

        if filters.channel is not None and (
            not silver_columns or "channel" not in silver_columns
        ):
            raise InvalidReportFilterError(
                "Nguồn dữ liệu hiện tại chưa hỗ trợ lọc theo kênh bán hàng."
            )
        if allowed_channels is not None and len(allowed_channels) > 0 and (
            not silver_columns or "channel" not in silver_columns
        ):
            raise InvalidReportFilterError(
                "Nguồn dữ liệu hiện tại chưa có cột kênh bán hàng để áp dụng phạm vi đơn vị."
            )

        is_unfiltered = (
            filters.start_date is None
            and filters.end_date is None
            and filters.category is None
            and filters.channel is None
            and filters.location_id is None
            and filters.product_id is None
            and filters.q is None
            and allowed_channels is None
            and allowed_location_ids is None
        )

        rows: list[ReportRowItem]
        if is_unfiltered and report_type == "daily_revenue":
            d_rows = conn.execute(
                f"""
                SELECT date, revenue, order_count, quantity_sold
                FROM read_parquet({_sql_literal(daily_parquet.as_posix())})
                ORDER BY date ASC
                """
            ).fetchall()
            rows = [
                ReportDailyRevenueRow(
                    date=r[0],
                    revenue=int(r[1]),
                    distinct_orders=int(r[2]),
                    units_sold=int(r[3]),
                )
                for r in d_rows
            ]
            total_revenue = int(full_rev)
            total_distinct_orders = int(full_orders)
            total_units_sold = int(full_qty)
        elif is_unfiltered and report_type == "product_performance":
            prod_lit = _sql_literal(product_parquet.as_posix())
            prod_cols = {
                str(col[0])
                for col in conn.execute(f"DESCRIBE SELECT * FROM read_parquet({prod_lit})").fetchall()
            }
            if "order_count" in prod_cols:
                p_rows = conn.execute(
                    f"""
                    SELECT
                        product_id,
                        product_name,
                        category,
                        total_quantity_sold,
                        total_revenue,
                        order_count
                    FROM read_parquet({prod_lit})
                    ORDER BY total_revenue DESC, total_quantity_sold DESC, product_name ASC, product_id ASC
                    """
                ).fetchall()
                rows = [
                    ReportProductPerformanceRow(
                        rank=idx,
                        product_id=str(r[0]),
                        product_name=str(r[1]),
                        category=str(r[2]),
                        units_sold=int(r[3]),
                        revenue=int(r[4]),
                        distinct_orders=int(r[5]),
                    )
                    for idx, r in enumerate(p_rows, start=1)
                ]
                total_revenue = int(full_rev)
                total_distinct_orders = int(full_orders)
                total_units_sold = int(full_qty)
            else:
                if silver_parquet is None or not silver_parquet.is_file():
                    raise GoldDatasetNotReadyError()
                p_rows = conn.execute(
                    f"""
                    SELECT
                        product_id,
                        MAX(product_name) AS product_name,
                        MAX(category) AS category,
                        CAST(SUM(quantity) AS BIGINT) AS total_quantity_sold,
                        CAST(SUM(line_revenue) AS BIGINT) AS total_revenue,
                        CAST(COUNT(DISTINCT order_id) AS BIGINT) AS distinct_orders
                    FROM read_parquet({_sql_literal(silver_parquet.as_posix())})
                    GROUP BY product_id
                    ORDER BY total_revenue DESC, total_quantity_sold DESC, product_name ASC, product_id ASC
                    """
                ).fetchall()
                rows = [
                    ReportProductPerformanceRow(
                        rank=idx,
                        product_id=str(r[0]),
                        product_name=str(r[1]),
                        category=str(r[2]),
                        units_sold=int(r[3]),
                        revenue=int(r[4]),
                        distinct_orders=int(r[5]),
                    )
                    for idx, r in enumerate(p_rows, start=1)
                ]
                total_revenue = int(full_rev)
                total_distinct_orders = int(full_orders)
                total_units_sold = int(full_qty)
        else:
            if silver_parquet is None or not silver_parquet.is_file():
                raise GoldDatasetNotReadyError()
            silver_lit = _sql_literal(silver_parquet.as_posix())
            conditions = ["1 = 1"]
            params: list[object] = []
            if filters.start_date is not None:
                conditions.append("order_date >= ?")
                params.append(filters.start_date)
            if filters.end_date is not None:
                conditions.append("order_date <= ?")
                params.append(filters.end_date)
            if filters.category is not None:
                conditions.append("category = ?")
                params.append(filters.category)
            if filters.channel is not None:
                conditions.append("TRIM(CAST(channel AS VARCHAR)) = ?")
                params.append(filters.channel)
            if (
                filters.location_id is not None
                and "location_id" in silver_columns
                and allowed_channels is None
            ):
                conditions.append("TRIM(CAST(location_id AS VARCHAR)) = ?")
                params.append(filters.location_id)
            if allowed_location_ids is not None and "location_id" in silver_columns:
                if len(allowed_location_ids) == 0:
                    conditions.append("1 = 0")
                else:
                    loc_placeholders = ", ".join("?" for _ in allowed_location_ids)
                    conditions.append(
                        f"TRIM(CAST(location_id AS VARCHAR)) IN ({loc_placeholders})"
                    )
                    params.extend(allowed_location_ids)
            if allowed_channels is not None:
                if len(allowed_channels) == 0:
                    conditions.append("1 = 0")
                else:
                    placeholders = ", ".join("?" for _ in allowed_channels)
                    conditions.append(f"TRIM(CAST(channel AS VARCHAR)) IN ({placeholders})")
                    params.extend(allowed_channels)
            if filters.product_id is not None:
                conditions.append("product_id = ?")
                params.append(filters.product_id)
            if filters.q is not None:
                like_pat = f"%{_escape_sql_like(filters.q)}%"
                conditions.append(
                    "(LOWER(product_id) LIKE ? ESCAPE '\\' OR LOWER(product_name) LIKE ? ESCAPE '\\')"
                )
                params.extend([like_pat, like_pat])
            where_sql = " AND ".join(conditions)

            agg_row = conn.execute(
                f"""
                SELECT
                    CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT),
                    CAST(COUNT(DISTINCT order_id) AS BIGINT),
                    CAST(COALESCE(SUM(quantity), 0) AS BIGINT)
                FROM read_parquet({silver_lit})
                WHERE {where_sql}
                """,
                params,
            ).fetchone()
            assert agg_row is not None
            total_revenue = int(agg_row[0])
            total_distinct_orders = int(agg_row[1])
            total_units_sold = int(agg_row[2])

            if report_type == "daily_revenue":
                d_rows = conn.execute(
                    f"""
                    SELECT
                        order_date AS date,
                        CAST(SUM(line_revenue) AS BIGINT) AS revenue,
                        CAST(COUNT(DISTINCT order_id) AS BIGINT) AS distinct_orders,
                        CAST(SUM(quantity) AS BIGINT) AS units_sold
                    FROM read_parquet({silver_lit})
                    WHERE {where_sql}
                    GROUP BY order_date
                    ORDER BY order_date ASC
                    """,
                    params,
                ).fetchall()
                rows = [
                    ReportDailyRevenueRow(
                        date=r[0],
                        revenue=int(r[1]),
                        distinct_orders=int(r[2]),
                        units_sold=int(r[3]),
                    )
                    for r in d_rows
                ]
            else:
                p_rows = conn.execute(
                    f"""
                    SELECT
                        product_id,
                        MAX(product_name) AS product_name,
                        MAX(category) AS category,
                        CAST(SUM(quantity) AS BIGINT) AS units_sold,
                        CAST(SUM(line_revenue) AS BIGINT) AS revenue,
                        CAST(COUNT(DISTINCT order_id) AS BIGINT) AS distinct_orders
                    FROM read_parquet({silver_lit})
                    WHERE {where_sql}
                    GROUP BY product_id
                    ORDER BY revenue DESC, units_sold DESC, product_name ASC, product_id ASC
                    """,
                    params,
                ).fetchall()
                rows = [
                    ReportProductPerformanceRow(
                        rank=idx,
                        product_id=str(r[0]),
                        product_name=str(r[1]),
                        category=str(r[2]),
                        units_sold=int(r[3]),
                        revenue=int(r[4]),
                        distinct_orders=int(r[5]),
                    )
                    for idx, r in enumerate(p_rows, start=1)
                ]
    finally:
        conn.close()

    returned = query_returns(
        snapshot.returns_parquet,
        group_by="day" if report_type == "daily_revenue" else "product",
        start_date=filters.start_date,
        end_date=filters.end_date,
        category=filters.category,
        product_id=filters.product_id,
        channel=filters.channel,
        location_id=filters.location_id if allowed_channels is None else None,
        allowed_channels=allowed_channels,
        allowed_location_ids=allowed_location_ids,
        search_pattern=f"%{_escape_sql_like(filters.q)}%" if filters.q is not None else None,
    )
    returned_revenue = None if returned is None else sum(goods.revenue for goods in returned.values())
    rows = _rows_with_returns(rows, returned, report_type)
    aov, _ = compute_average_order_value_nullable(total_revenue, total_distinct_orders)
    rows = _apply_report_sort(rows, report_type=report_type, filters=filters)
    paged_rows, pagination = _paginate_rows(
        rows,
        page=page,
        page_size=page_size,
        include_all_rows=include_all_rows,
        unpaged=unpaged,
    )
    revision_parts = [
        "gold_parquet",
        manifest.snapshot_id,
        manifest.data_fingerprint,
        manifest.published_at.isoformat() if manifest.published_at else "",
        *(
            [f"scope_ch={','.join(allowed_channels)}"]
            if allowed_channels is not None
            else []
        ),
        *(
            [f"scope_loc={','.join(allowed_location_ids)}"]
            if allowed_location_ids is not None
            else []
        ),
    ]
    snapshot_token = _compute_snapshot_token(report_type, revision_parts, filters)
    visible_channels = (
        [c for c in available_channels if c in set(allowed_channels)]
        if allowed_channels is not None
        else available_channels
    )
    return ReportPreviewResponse(
        report_type=report_type,
        report_title=REPORT_TITLES[report_type],
        currency="VND",
        data_classification=manifest.data_classification,
        is_demo=manifest.data_classification != "REAL_DATA",
        source_layer="gold_parquet",
        source_name=manifest.source_name,
        updated_at=manifest.published_at,
        snapshot_token=snapshot_token,
        snapshot_label=f"Phiên bản dữ liệu {manifest.snapshot_id}",
        applied_filters=filters,
        available_filters=ReportAvailableFilters(
            date_range=available_range,
            categories=available_categories,
            channels=visible_channels,
            locations=[],
        ),
        summary=ReportSummaryMetrics(
            total_rows=len(rows),
            total_revenue=total_revenue,
            returned_revenue=returned_revenue,
            net_revenue=None if returned_revenue is None else total_revenue - returned_revenue,
            total_distinct_orders=total_distinct_orders,
            total_units_sold=total_units_sold,
            average_order_value=aov,
            total_products=len(rows) if report_type == "product_performance" else None,
        ),
        columns=_sales_columns(report_type),
        rows=paged_rows,
        pagination=pagination,
    )


def _build_csv_sales_report(
    repository: CsvDemoAnalyticsRepository,
    report_type: Literal["daily_revenue", "product_performance"],
    filters: ReportFilterState,
    *,
    page: int,
    page_size: int,
    include_all_rows: bool,
    unpaged: bool = False,
    allowed_channels: tuple[str, ...] | None = None,
    allowed_location_ids: tuple[str, ...] | None = None,
) -> ReportPreviewResponse:
    records = load_sales_records(repository.csv_path)
    stat = repository.csv_path.stat()
    available_categories = sorted({r.category for r in records}) if records else []
    available_channels = (
        sorted(
            {
                r.channel.strip()
                for r in records
                if getattr(r, "channel", None) and r.channel.strip()
            }
        )
        if records
        else []
    )
    if filters.channel is not None and not available_channels:
        raise InvalidReportFilterError(
            "Nguồn dữ liệu hiện tại chưa có cột kênh bán hàng để lọc."
        )
    if allowed_channels is not None and len(allowed_channels) > 0 and not available_channels:
        raise InvalidReportFilterError(
            "Nguồn dữ liệu hiện tại chưa có cột kênh bán hàng để áp dụng phạm vi đơn vị."
        )
    available_range = (
        DateRange(
            start_date=min(r.order_date for r in records),
            end_date=max(r.order_date for r in records),
        )
        if records
        else None
    )

    q_lower = filters.q.lower() if filters.q else None
    allowed_channel_set = set(allowed_channels) if allowed_channels is not None else None
    filtered = [
        r
        for r in records
        if (filters.start_date is None or r.order_date >= filters.start_date)
        and (filters.end_date is None or r.order_date <= filters.end_date)
        and (filters.category is None or r.category == filters.category)
        and (
            filters.channel is None
            or (r.channel or "").strip() == filters.channel
        )
        and (
            allowed_channel_set is None
            or ((r.channel or "").strip() in allowed_channel_set)
        )
        and (filters.product_id is None or r.product_id == filters.product_id)
        and (
            q_lower is None
            or q_lower in r.product_id.lower()
            or q_lower in r.product_name.lower()
        )
    ]

    total_revenue = sum(r.line_revenue for r in filtered)
    total_units_sold = sum(r.quantity for r in filtered)
    total_distinct_orders = len({r.order_id for r in filtered})
    aov, _ = compute_average_order_value_nullable(total_revenue, total_distinct_orders)

    rows: list[ReportRowItem]
    if report_type == "daily_revenue":
        daily_map: dict[date, dict[str, object]] = defaultdict(
            lambda: {"rev": 0, "orders": set(), "qty": 0}
        )
        for r in filtered:
            bucket = daily_map[r.order_date]
            bucket["rev"] = int(bucket["rev"]) + r.line_revenue  # type: ignore[arg-type]
            bucket["qty"] = int(bucket["qty"]) + r.quantity  # type: ignore[arg-type]
            bucket["orders"].add(r.order_id)  # type: ignore[union-attr]
        rows = [
            ReportDailyRevenueRow(
                date=day,
                revenue=int(daily_map[day]["rev"]),  # type: ignore[arg-type]
                distinct_orders=len(daily_map[day]["orders"]),  # type: ignore[arg-type]
                units_sold=int(daily_map[day]["qty"]),  # type: ignore[arg-type]
            )
            for day in sorted(daily_map.keys())
        ]
    else:
        prod_map: dict[str, dict[str, object]] = {}
        for r in filtered:
            bucket = prod_map.get(r.product_id)
            if bucket is None:
                bucket = {
                    "id": r.product_id,
                    "name": r.product_name,
                    "cat": r.category,
                    "qty": 0,
                    "rev": 0,
                    "orders": set(),
                }
                prod_map[r.product_id] = bucket
            bucket["qty"] = int(bucket["qty"]) + r.quantity  # type: ignore[arg-type]
            bucket["rev"] = int(bucket["rev"]) + r.line_revenue  # type: ignore[arg-type]
            bucket["orders"].add(r.order_id)  # type: ignore[union-attr]
        ranked = sorted(
            prod_map.values(),
            key=lambda item: (
                -int(item["rev"]),  # type: ignore[arg-type]
                -int(item["qty"]),  # type: ignore[arg-type]
                str(item["name"]),
                str(item["id"]),
            ),
        )
        rows = [
            ReportProductPerformanceRow(
                rank=idx,
                product_id=str(p["id"]),
                product_name=str(p["name"]),
                category=str(p["cat"]),
                units_sold=int(p["qty"]),  # type: ignore[arg-type]
                revenue=int(p["rev"]),  # type: ignore[arg-type]
                distinct_orders=len(p["orders"]),  # type: ignore[arg-type]
            )
            for idx, p in enumerate(ranked, start=1)
        ]

    rows = _apply_report_sort(rows, report_type=report_type, filters=filters)
    paged_rows, pagination = _paginate_rows(
        rows,
        page=page,
        page_size=page_size,
        include_all_rows=include_all_rows,
        unpaged=unpaged,
    )
    snapshot_token = _compute_snapshot_token(
        report_type,
        [
            "csv",
            str(repository.csv_path),
            str(stat.st_size),
            str(stat.st_mtime_ns),
            *(
                [f"scope_ch={','.join(allowed_channels)}"]
                if allowed_channels is not None
                else []
            ),
        ],
        filters,
    )
    visible_channels = (
        [c for c in available_channels if c in set(allowed_channels)]
        if allowed_channels is not None
        else available_channels
    )
    updated_at = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
    return ReportPreviewResponse(
        report_type=report_type,
        report_title=REPORT_TITLES[report_type],
        currency="VND",
        data_classification="DEMO_SYNTHETIC_DATA",
        is_demo=True,
        source_layer="csv",
        source_name=str(repository.csv_path.name),
        updated_at=updated_at,
        snapshot_token=snapshot_token,
        snapshot_label=f"Tệp nguồn {repository.csv_path.name}",
        applied_filters=filters,
        available_filters=ReportAvailableFilters(
            date_range=available_range,
            categories=available_categories,
            channels=visible_channels,
            locations=[],
        ),
        summary=ReportSummaryMetrics(
            total_rows=len(rows),
            total_revenue=total_revenue,
            total_distinct_orders=total_distinct_orders,
            total_units_sold=total_units_sold,
            average_order_value=aov,
            total_products=len(rows) if report_type == "product_performance" else None,
        ),
        columns=_sales_columns(report_type),
        rows=paged_rows,
        pagination=pagination,
    )


def _classify_inventory_status(
    quantity_on_hand: int,
    reorder_level: int | None,
) -> tuple[ReportInventoryStatusCode, str]:
    if quantity_on_hand <= 0:
        return "OUT_OF_STOCK", "Hết hàng"
    if reorder_level is None:
        return "THRESHOLD_NOT_SET", "Chưa đặt ngưỡng"
    if quantity_on_hand <= reorder_level:
        return "LOW_STOCK", "Sắp hết"
    return "IN_STOCK", "Đủ hàng"


def _build_current_inventory_report_from_session(
    session: Session,
    *,
    source_namespace: str,
    classification: DataClassification,
    filters: ReportFilterState,
    page: int,
    page_size: int,
    include_all_rows: bool,
    unpaged: bool = False,
    allowed_locations: tuple[str, ...] | None = None,
) -> ReportPreviewResponse:
    products = (
        session.execute(
            select(Product)
            .options(joinedload(Product.category), joinedload(Product.inventory))
            .where(Product.source_namespace == source_namespace)
            .order_by(Product.external_product_id.asc(), Product.id.asc())
        )
        .scalars()
        .unique()
        .all()
    )
    # Plain columns: the whole chain is tens of thousands of rows
    loc_stocks = session.execute(
        select(
            InventoryLocationStock.product_id,
            InventoryLocationStock.location,
            InventoryLocationStock.quantity_on_hand,
            InventoryLocationStock.reorder_level,
            InventoryLocationStock.snapshot_date,
            InventoryLocationStock.unit,
            InventoryLocationStock.updated_at,
        )
        .where(InventoryLocationStock.source_namespace == source_namespace)
        .order_by(
            InventoryLocationStock.location.asc(),
            InventoryLocationStock.product_id.asc(),
            InventoryLocationStock.id.asc(),
        )
    ).all()

    locs_by_product: dict[int, list[Any]] = defaultdict(list)
    for loc_row in loc_stocks:
        locs_by_product[loc_row.product_id].append(loc_row)

    all_rows: list[ReportInventoryRow] = []
    available_categories_set: set[str] = set()
    available_locations_set: set[str] = set()
    latest_updated_at: datetime | None = None
    unfiltered_qty_sum = 0

    for prod in products:
        cat_name = prod.category.name if prod.category is not None else "Chưa phân loại"
        available_categories_set.add(cat_name)
        if prod.updated_at is not None and (
            latest_updated_at is None or prod.updated_at > latest_updated_at
        ):
            latest_updated_at = prod.updated_at
        if (
            prod.inventory is not None
            and prod.inventory.updated_at is not None
            and (
                latest_updated_at is None
                or prod.inventory.updated_at > latest_updated_at
            )
        ):
            latest_updated_at = prod.inventory.updated_at

        prod_locs = locs_by_product.get(prod.id, [])
        if prod_locs:
            for loc in prod_locs:
                available_locations_set.add(loc.location)
                if loc.updated_at is not None and (
                    latest_updated_at is None or loc.updated_at > latest_updated_at
                ):
                    latest_updated_at = loc.updated_at
                qty = int(loc.quantity_on_hand)
                unfiltered_qty_sum += qty
                threshold = (
                    loc.reorder_level
                    if loc.reorder_level is not None
                    else prod.reorder_point
                )
                status_code, status_label = _classify_inventory_status(qty, threshold)
                all_rows.append(
                    ReportInventoryRow(
                        snapshot_date=loc.snapshot_date,
                        product_code=prod.product_code,
                        product_id=prod.external_product_id,
                        product_name=prod.product_name,
                        category=cat_name,
                        location=loc.location,
                        unit=loc.unit or prod.unit,
                        quantity_on_hand=qty,
                        reorder_level=threshold,
                        stock_status=status_code,
                        stock_status_label=status_label,
                        product_status=prod.status,  # type: ignore[arg-type]
                    )
                )
        else:
            fallback_location = "Chưa phân bổ kho"
            available_locations_set.add(fallback_location)
            qty = int(prod.inventory.on_hand_quantity) if prod.inventory is not None else 0
            unfiltered_qty_sum += qty
            threshold = prod.reorder_point
            status_code, status_label = _classify_inventory_status(qty, threshold)
            all_rows.append(
                ReportInventoryRow(
                    snapshot_date=None,
                    product_code=prod.product_code,
                    product_id=prod.external_product_id,
                    product_name=prod.product_name,
                    category=cat_name,
                    location=fallback_location,
                    unit=prod.unit,
                    quantity_on_hand=qty,
                    reorder_level=threshold,
                    stock_status=status_code,
                    stock_status_label=status_label,
                    product_status=prod.status,  # type: ignore[arg-type]
                )
            )

    cat_key = normalize_category_key(filters.category) if filters.category else None
    loc_lower = filters.location.lower() if filters.location else None
    allowed_loc_cf = (
        {loc.casefold() for loc in allowed_locations}
        if allowed_locations is not None
        else None
    )
    q_lower = filters.q.lower() if filters.q else None

    filtered_rows: list[ReportInventoryRow] = []
    for row in all_rows:
        if allowed_loc_cf is not None and row.location.casefold() not in allowed_loc_cf:
            continue
        if cat_key is not None and normalize_category_key(row.category) != cat_key:
            continue
        if loc_lower is not None and row.location.lower() != loc_lower:
            continue
        if filters.status != "ALL" and row.product_status != filters.status:
            continue
        if filters.stock_level == "OUT_OF_STOCK" and row.quantity_on_hand > 0:
            continue
        if filters.stock_level == "LOW_STOCK" and not (
            row.quantity_on_hand > 0
            and row.reorder_level is not None
            and row.quantity_on_hand <= row.reorder_level
        ):
            continue
        if filters.stock_level == "IN_STOCK" and row.quantity_on_hand <= 0:
            continue
        if q_lower is not None and not (
            q_lower in (row.product_code or "").lower()
            or q_lower in row.product_id.lower()
            or q_lower in row.product_name.lower()
            or q_lower in row.location.lower()
        ):
            continue
        filtered_rows.append(row)

    filtered_rows.sort(
        key=lambda r: (
            r.location.lower(),
            r.quantity_on_hand,
            r.product_name.lower(),
            r.product_id,
        )
    )

    snapshot_dates = [r.snapshot_date for r in filtered_rows if r.snapshot_date is not None]
    out_of_stock_rows = sum(1 for r in filtered_rows if r.stock_status == "OUT_OF_STOCK")
    low_stock_rows = sum(1 for r in filtered_rows if r.stock_status == "LOW_STOCK")
    missing_threshold_rows = sum(
        1 for r in filtered_rows if r.stock_status == "THRESHOLD_NOT_SET"
    )

    sorted_inv_rows = _apply_report_sort(
        list(filtered_rows),
        report_type="current_inventory",
        filters=filters,
    )
    paged_rows, pagination = _paginate_rows(
        sorted_inv_rows,
        page=page,
        page_size=page_size,
        include_all_rows=include_all_rows,
        unpaged=unpaged,
    )
    revision_parts = [
        "operational_db",
        source_namespace,
        str(len(all_rows)),
        str(unfiltered_qty_sum),
        latest_updated_at.isoformat() if latest_updated_at else "",
        *(
            [f"scope_loc={','.join(sorted(allowed_locations))}"]
            if allowed_locations is not None
            else []
        ),
    ]
    snapshot_token = _compute_snapshot_token("current_inventory", revision_parts, filters)
    snap_max = max(snapshot_dates) if snapshot_dates else None
    snap_label = (
        f"Ngày chốt {snap_max.strftime('%d/%m/%Y')}"
        if snap_max is not None
        else "Số tồn hiện tại theo danh mục"
    )
    visible_locations = (
        sorted(
            loc
            for loc in available_locations_set
            if allowed_loc_cf is None or loc.casefold() in allowed_loc_cf
        )
    )
    return ReportPreviewResponse(
        report_type="current_inventory",
        report_title=REPORT_TITLES["current_inventory"],
        currency="VND",
        data_classification=classification,
        is_demo=classification != "REAL_DATA",
        source_layer="operational_db",
        source_name="Sổ kho của các cơ sở và Kho tổng",
        updated_at=latest_updated_at,
        snapshot_token=snapshot_token,
        snapshot_label=snap_label,
        applied_filters=filters,
        available_filters=ReportAvailableFilters(
            date_range=None,
            categories=sorted(available_categories_set),
            locations=visible_locations,
        ),
        summary=ReportSummaryMetrics(
            total_rows=len(filtered_rows),
            total_products=len({r.product_id for r in filtered_rows}),
            total_locations=len({r.location for r in filtered_rows}),
            total_location_rows=len(filtered_rows),
            total_quantity_on_hand=sum(r.quantity_on_hand for r in filtered_rows),
            out_of_stock_rows=out_of_stock_rows,
            low_stock_rows=low_stock_rows,
            missing_threshold_rows=missing_threshold_rows,
            snapshot_date_min=min(snapshot_dates) if snapshot_dates else None,
            snapshot_date_max=snap_max,
        ),
        columns=[
            ReportColumnMeta(key="snapshot_date", label="Ngày chốt", align="left"),
            ReportColumnMeta(key="product_id", label="Mã sản phẩm", align="left"),
            ReportColumnMeta(key="product_name", label="Tên sản phẩm", align="left"),
            ReportColumnMeta(key="category", label="Danh mục", align="left"),
            ReportColumnMeta(key="location", label="Địa điểm", align="left"),
            ReportColumnMeta(key="unit", label="Đơn vị", align="center"),
            ReportColumnMeta(key="quantity_on_hand", label="Số lượng tồn", align="right"),
            ReportColumnMeta(key="reorder_level", label="Ngưỡng cảnh báo", align="right"),
            ReportColumnMeta(key="stock_status_label", label="Trạng thái", align="left"),
        ],
        rows=paged_rows,
        pagination=pagination,
    )


def _build_forecast_7d_report(
    settings: Settings,
    filters: ReportFilterState,
    *,
    page: int,
    page_size: int,
    include_all_rows: bool,
    unpaged: bool = False,
) -> ReportPreviewResponse:
    repo = ForecastRepository(settings=settings)
    forecast = repo.get_latest_forecast()
    is_calibrated = forecast.interval_status == IntervalStatus.CALIBRATED
    rows: list[ReportRowItem] = [
        ReportForecastRow(
            step=p.step,
            forecast_date=p.date,
            predicted_revenue=int(p.predicted_revenue),
            lower_bound=int(p.lower_bound) if (is_calibrated and p.lower_bound is not None) else None,
            upper_bound=int(p.upper_bound) if (is_calibrated and p.upper_bound is not None) else None,
            confidence_level=p.confidence_level if is_calibrated else None,
        )
        for p in forecast.predictions
    ]
    rows = _apply_report_sort(rows, report_type="revenue_forecast_7d", filters=filters)
    paged_rows, pagination = _paginate_rows(
        rows,
        page=page,
        page_size=max(page_size, len(rows), 1),
        include_all_rows=include_all_rows,
        unpaged=unpaged,
    )
    confidence = next(
        (p.confidence_level for p in forecast.predictions if is_calibrated and p.confidence_level is not None),
        None,
    )
    revision_parts = [
        "ml_artifact",
        forecast.model_id,
        forecast.cutoff_date.isoformat(),
        forecast.interval_status.value,
        str(forecast.total_forecast_revenue),
    ]
    snapshot_token = _compute_snapshot_token("revenue_forecast_7d", revision_parts, filters)
    return ReportPreviewResponse(
        report_type="revenue_forecast_7d",
        report_title=REPORT_TITLES["revenue_forecast_7d"],
        currency="VND",
        data_classification=forecast.data_classification,  # type: ignore[arg-type]
        is_demo=forecast.is_demo,
        source_layer="ml_artifact",
        source_name=forecast.model_display_name,
        updated_at=forecast.generated_at,
        snapshot_token=snapshot_token,
        snapshot_label=(
            f"Từ {forecast.forecast_start_date.strftime('%d/%m/%Y')} "
            f"đến {forecast.forecast_end_date.strftime('%d/%m/%Y')}"
        ),
        applied_filters=filters,
        available_filters=ReportAvailableFilters(),
        summary=ReportSummaryMetrics(
            total_rows=len(rows),
            forecast_horizon=forecast.forecast_horizon,
            forecast_start_date=forecast.forecast_start_date,
            forecast_end_date=forecast.forecast_end_date,
            total_forecast_revenue=int(forecast.total_forecast_revenue),
            interval_status=forecast.interval_status.value,
            confidence_level=confidence,
            model_id=forecast.model_id,
        ),
        columns=[
            ReportColumnMeta(key="step", label="Ngày thứ", align="center"),
            ReportColumnMeta(key="forecast_date", label="Ngày dự báo", align="left"),
            ReportColumnMeta(key="predicted_revenue", label="Doanh thu dự kiến (VND)", align="right"),
            ReportColumnMeta(key="lower_bound", label="Cận dưới tham khảo (VND)", align="right"),
            ReportColumnMeta(key="upper_bound", label="Cận trên tham khảo (VND)", align="right"),
        ],
        rows=paged_rows,
        pagination=pagination,
    )


def _fallback_report_user(current_user: AuthUserPublic | None) -> AuthUserPublic:
    if current_user is not None:
        return current_user
    return AuthUserPublic(
        id=0,
        username="system_report",
        display_name="Hệ thống báo cáo",
        role="admin",
        is_admin=True,
        is_active=True,
        location_access_mode="ALL_LOCATIONS",
        must_change_password=False,
        permissions=get_permissions_for_role("admin"),
        created_at=datetime.now(timezone.utc),
    )


def _bucket_comparison_label_vi(status_code: str, in_scope: int, expected: int) -> str:
    if status_code == "INCOMPLETE_CURRENT_BUCKET":
        return f"Kỳ chưa trọn ({in_scope}/{expected} ngày) — không so %"
    if status_code == "PARTIAL_COMPARISON_BUCKET":
        return "Kỳ đối chiếu thiếu ngày — không so %"
    if status_code == "NO_COMPARISON_DATA":
        return "Chưa có dữ liệu kỳ đối chiếu"
    if status_code == "ZERO_DENOMINATOR":
        return "Kỳ đối chiếu bằng 0"
    if status_code == "COMPARABLE":
        return "Đủ điều kiện đối chiếu"
    return "Không bật so kỳ"


def _build_deep_bi_report(
    settings: Settings,
    report_type: Literal["period_revenue", "store_performance", "variance_comparison"],
    filters: ReportFilterState,
    *,
    page: int,
    page_size: int,
    include_all_rows: bool,
    unpaged: bool = False,
    current_user: AuthUserPublic | None,
) -> ReportPreviewResponse:
    from app.modules.analytics.deep_service import query_deep_analytics

    eff_user = _fallback_report_user(current_user)
    eff_grain = filters.grain or "month"
    eff_compare: MetricCompareMode = (
        filters.compare_mode
        if report_type != "variance_comparison" or filters.compare_mode != "none"
        else "previous_period"
    )

    deep = query_deep_analytics(
        settings,
        current_user=eff_user,
        start_date=filters.start_date,
        end_date=filters.end_date,
        category=filters.category,
        product_id=filters.product_id,
        channel=filters.channel,
        location_id=filters.location_id,
        grain=eff_grain if report_type == "period_revenue" else "day",
        compare_mode=eff_compare,
    )

    revision_parts = [
        deep.source_layer,
        deep.snapshot_id or "",
        deep.source_fingerprint or "",
        str(deep.totals.total_revenue),
        str(deep.totals.distinct_orders),
        str(deep.totals.total_units_sold),
    ]
    snapshot_token = _compute_snapshot_token(report_type, revision_parts, filters)
    snap_label = (
        f"Phiên {deep.snapshot_id[:16]}"
        if deep.snapshot_id
        else (
            f"Từ {deep.effective_period.start_date.strftime('%d/%m/%Y')} "
            f"đến {deep.effective_period.end_date.strftime('%d/%m/%Y')}"
            if deep.effective_period
            else "Toàn bộ kỳ dữ liệu"
        )
    )
    avail = ReportAvailableFilters(
        date_range=deep.available_date_range,
        categories=deep.available_categories,
        channels=deep.available_channels,
    )

    if report_type == "period_revenue":
        all_rows: list[ReportRowItem] = [
            ReportPeriodRevenueRow(
                period_label=pt.label,
                bucket_start=pt.bucket_start,
                bucket_end=pt.bucket_end,
                in_scope_days=pt.in_scope_days,
                expected_calendar_days=pt.expected_calendar_days,
                completeness_label=(
                    f"Kỳ chưa trọn ({pt.in_scope_days}/{pt.expected_calendar_days} ngày)"
                    if pt.completeness_status == "PARTIAL_BUCKET"
                    else f"Đủ {pt.expected_calendar_days} ngày"
                ),
                revenue=pt.revenue,
                distinct_orders=pt.orders_count,
                units_sold=pt.units_sold,
                average_order_value=pt.average_order_value,
                comparison_revenue=pt.comparison_revenue,
                delta_revenue_vnd=pt.comparison_delta_vnd,
                pct_change=pt.comparison_pct_change,
                comparison_status_label=_bucket_comparison_label_vi(
                    pt.bucket_comparison_status,
                    pt.in_scope_days,
                    pt.expected_calendar_days,
                ),
            )
            for pt in deep.grain_series
        ]
        all_rows = _apply_report_sort(all_rows, report_type="period_revenue", filters=filters)
        paged_rows, pagination = _paginate_rows(
            all_rows,
            page=page,
            page_size=page_size,
            include_all_rows=include_all_rows,
            unpaged=unpaged,
        )
        return ReportPreviewResponse(
            report_type="period_revenue",
            report_title=REPORT_TITLES["period_revenue"],
            currency="VND",
            data_classification=deep.data_mode,  # type: ignore[arg-type]
            is_demo=deep.is_demo,
            source_layer=deep.source_layer,
            source_name=_source_label_for(deep.data_mode),  # type: ignore[arg-type]
            metric_registry_version=deep.metric_registry_version,
            updated_at=deep.updated_at,
            snapshot_token=snapshot_token,
            snapshot_label=snap_label,
            applied_filters=filters,
            available_filters=avail,
            summary=ReportSummaryMetrics(
                total_rows=len(all_rows),
                total_revenue=deep.totals.total_revenue,
                returned_revenue=deep.totals.returned_revenue,
                net_revenue=deep.totals.net_revenue,
                total_distinct_orders=deep.totals.distinct_orders,
                total_units_sold=deep.totals.total_units_sold,
                average_order_value=deep.totals.average_order_value,
                previous_revenue=deep.variance_decomposition.previous_revenue_vnd,
                delta_revenue_vnd=deep.variance_decomposition.total_delta_vnd,
                pct_change=deep.variance_decomposition.total_pct_change,
            ),
            columns=[
                ReportColumnMeta(key="period_label", label="Kỳ thời gian", align="left"),
                ReportColumnMeta(key="completeness_label", label="Độ phủ ngày lịch", align="left"),
                ReportColumnMeta(key="revenue", label="Doanh thu (VND)", align="right"),
                ReportColumnMeta(key="distinct_orders", label="Đơn duy nhất", align="right"),
                ReportColumnMeta(key="units_sold", label="Số lượng bán", align="right"),
                ReportColumnMeta(key="average_order_value", label="Giá trị đơn TB (VND)", align="right"),
                ReportColumnMeta(key="comparison_revenue", label="Doanh thu kỳ đối chiếu (VND)", align="right"),
                ReportColumnMeta(key="delta_revenue_vnd", label="Chênh lệch (VND)", align="right"),
                ReportColumnMeta(key="pct_change", label="Biến động (%)", align="right"),
                ReportColumnMeta(key="comparison_status_label", label="Trạng thái đối chiếu", align="left"),
            ],
            rows=paged_rows,
            pagination=pagination,
        )

    if report_type == "store_performance":
        store_rows: list[ReportRowItem] = []
        if deep.store_drilldown.items:
            for st in deep.store_drilldown.items:
                is_unmapped = st.dimension_key == "UNKNOWN"
                store_rows.append(
                    ReportStorePerformanceRow(
                        store_name=st.display_name,
                        store_code=st.secondary_code or st.dimension_key,
                        mapping_label=(
                            "Chưa gắn chi nhánh vật lý"
                            if is_unmapped
                            else "Đã xác thực ánh xạ kênh"
                        ),
                        revenue=st.revenue,
                        share_pct=st.share_pct,
                        distinct_orders=st.orders_count,
                        units_sold=st.units_sold,
                        previous_revenue=st.previous_revenue,
                        delta_revenue_vnd=st.delta_revenue_vnd,
                        pct_change=st.pct_change,
                    )
                )
        else:
            for ch in deep.channel_breakdown:
                store_rows.append(
                    ReportStorePerformanceRow(
                        store_name=f"Kênh {ch.display_name}",
                        store_code="CHUA_GAN_CN",
                        mapping_label="Kênh bán chưa gắn cửa hàng vật lý",
                        revenue=ch.revenue,
                        share_pct=ch.share_pct,
                        distinct_orders=ch.orders_count,
                        units_sold=ch.units_sold,
                        previous_revenue=ch.previous_revenue,
                        delta_revenue_vnd=ch.delta_revenue_vnd,
                        pct_change=ch.pct_change,
                    )
                )

        store_rows = _apply_report_sort(store_rows, report_type="store_performance", filters=filters)
        paged_rows, pagination = _paginate_rows(
            store_rows,
            page=page,
            page_size=page_size,
            include_all_rows=include_all_rows,
            unpaged=unpaged,
        )
        return ReportPreviewResponse(
            report_type="store_performance",
            report_title=REPORT_TITLES["store_performance"],
            currency="VND",
            data_classification=deep.data_mode,  # type: ignore[arg-type]
            is_demo=deep.is_demo,
            source_layer=deep.source_layer,
            source_name=_source_label_for(deep.data_mode),  # type: ignore[arg-type]
            metric_registry_version=deep.metric_registry_version,
            updated_at=deep.updated_at,
            snapshot_token=snapshot_token,
            snapshot_label=snap_label,
            applied_filters=filters,
            available_filters=avail,
            summary=ReportSummaryMetrics(
                total_rows=len(store_rows),
                total_revenue=deep.totals.total_revenue,
                returned_revenue=deep.totals.returned_revenue,
                net_revenue=deep.totals.net_revenue,
                total_distinct_orders=deep.totals.distinct_orders,
                total_units_sold=deep.totals.total_units_sold,
                coverage_pct=deep.store_drilldown.coverage_pct,
                mapped_revenue_vnd=deep.store_drilldown.mapped_revenue_vnd,
                unmapped_revenue_vnd=deep.store_drilldown.unmapped_revenue_vnd,
                previous_revenue=deep.variance_decomposition.previous_revenue_vnd,
                delta_revenue_vnd=deep.variance_decomposition.total_delta_vnd,
                pct_change=deep.variance_decomposition.total_pct_change,
            ),
            columns=[
                ReportColumnMeta(key="store_name", label="Đơn vị / Kênh bán", align="left"),
                ReportColumnMeta(key="store_code", label="Mã đơn vị", align="left"),
                ReportColumnMeta(key="mapping_label", label="Trạng thái ánh xạ", align="left"),
                ReportColumnMeta(key="revenue", label="Doanh thu (VND)", align="right"),
                ReportColumnMeta(key="share_pct", label="Tỷ trọng (%)", align="right"),
                ReportColumnMeta(key="distinct_orders", label="Đơn duy nhất", align="right"),
                ReportColumnMeta(key="units_sold", label="Số lượng bán", align="right"),
                ReportColumnMeta(key="previous_revenue", label="Doanh thu kỳ trước (VND)", align="right"),
                ReportColumnMeta(key="delta_revenue_vnd", label="Chênh lệch (VND)", align="right"),
                ReportColumnMeta(key="pct_change", label="Biến động (%)", align="right"),
            ],
            rows=paged_rows,
            pagination=pagination,
        )

    # variance_comparison
    vd = deep.variance_decomposition
    var_rows: list[ReportRowItem] = []
    non_causal_short = "Đối chiếu đóng góp số học giữa hai kỳ, không suy diễn nhân quả"
    for step in vd.price_volume_waterfall:
        prev_v = step.amount_vnd if step.step_type == "START_TOTAL" else None
        curr_v = step.amount_vnd if step.step_type == "END_TOTAL" else step.running_total_vnd
        delta_v = (
            (vd.total_delta_vnd or 0)
            if step.step_type == "END_TOTAL"
            else (0 if step.step_type == "START_TOTAL" else step.amount_vnd)
        )
        var_rows.append(
            ReportVarianceComparisonRow(
                bridge_group="Cầu nối Giá – Lượng – Cơ cấu",
                item_label=step.label,
                previous_revenue_vnd=prev_v,
                current_revenue_vnd=curr_v,
                delta_revenue_vnd=delta_v,
                pct_change=vd.total_pct_change if step.step_type == "END_TOTAL" else None,
                share_of_change_pct=step.share_of_change_pct,
                interpretation_note=non_causal_short,
            )
        )
    for cat in deep.category_breakdown:
        if cat.delta_revenue_vnd is not None:
            var_rows.append(
                ReportVarianceComparisonRow(
                    bridge_group="Đóng góp theo danh mục",
                    item_label=cat.display_name,
                    previous_revenue_vnd=cat.previous_revenue,
                    current_revenue_vnd=cat.revenue,
                    delta_revenue_vnd=cat.delta_revenue_vnd,
                    pct_change=cat.pct_change,
                    share_of_change_pct=cat.contribution_to_total_change_pct,
                    interpretation_note=non_causal_short,
                )
            )
    for drv in vd.top_positive_drivers:
        var_rows.append(
            ReportVarianceComparisonRow(
                bridge_group="Mặt hàng đóng góp tăng",
                item_label=f"{drv.display_name} ({drv.dimension_key})",
                previous_revenue_vnd=drv.previous_revenue,
                current_revenue_vnd=drv.revenue,
                delta_revenue_vnd=drv.delta_revenue_vnd or 0,
                pct_change=drv.pct_change,
                share_of_change_pct=drv.contribution_to_total_change_pct,
                interpretation_note=non_causal_short,
            )
        )
    for drv in vd.top_negative_drivers:
        var_rows.append(
            ReportVarianceComparisonRow(
                bridge_group="Mặt hàng kéo giảm",
                item_label=f"{drv.display_name} ({drv.dimension_key})",
                previous_revenue_vnd=drv.previous_revenue,
                current_revenue_vnd=drv.revenue,
                delta_revenue_vnd=drv.delta_revenue_vnd or 0,
                pct_change=drv.pct_change,
                share_of_change_pct=drv.contribution_to_total_change_pct,
                interpretation_note=non_causal_short,
            )
        )

    var_rows = _apply_report_sort(var_rows, report_type="variance_comparison", filters=filters)
    paged_rows, pagination = _paginate_rows(
        var_rows,
        page=page,
        page_size=page_size,
        include_all_rows=include_all_rows,
        unpaged=unpaged,
    )
    return ReportPreviewResponse(
        report_type="variance_comparison",
        report_title=REPORT_TITLES["variance_comparison"],
        currency="VND",
        data_classification=deep.data_mode,  # type: ignore[arg-type]
        is_demo=deep.is_demo,
        source_layer=deep.source_layer,
        source_name=_source_label_for(deep.data_mode),  # type: ignore[arg-type]
        metric_registry_version=deep.metric_registry_version,
        updated_at=deep.updated_at,
        snapshot_token=snapshot_token,
        snapshot_label=snap_label,
        applied_filters=filters,
        available_filters=avail,
        summary=ReportSummaryMetrics(
            total_rows=len(var_rows),
            total_revenue=deep.totals.total_revenue,
            total_distinct_orders=deep.totals.distinct_orders,
            total_units_sold=deep.totals.total_units_sold,
            previous_revenue=vd.previous_revenue_vnd,
            delta_revenue_vnd=vd.total_delta_vnd,
            pct_change=vd.total_pct_change,
        ),
        columns=[
            ReportColumnMeta(key="bridge_group", label="Nhóm phân rã", align="left"),
            ReportColumnMeta(key="item_label", label="Hạng mục", align="left"),
            ReportColumnMeta(key="previous_revenue_vnd", label="Kỳ đối chiếu (VND)", align="right"),
            ReportColumnMeta(key="current_revenue_vnd", label="Kỳ hiện tại (VND)", align="right"),
            ReportColumnMeta(key="delta_revenue_vnd", label="Chênh lệch (VND)", align="right"),
            ReportColumnMeta(key="pct_change", label="Biến động (%)", align="right"),
            ReportColumnMeta(key="share_of_change_pct", label="Tỷ trọng biến động (%)", align="right"),
            ReportColumnMeta(key="interpretation_note", label="Nguyên tắc diễn giải", align="left"),
        ],
        rows=paged_rows,
        pagination=pagination,
    )


def _build_product_catalog_preview_from_bundle(
    bundle: CatalogExportBundle,
    *,
    filters: ReportFilterState,
    page: int,
    page_size: int,
    include_all_rows: bool,
) -> ReportPreviewResponse:
    """Convert CatalogExportBundle into a paginated ReportPreviewResponse."""
    all_rows: list[ReportRowItem] = []
    avail_categories_set: set[str] = set()
    for r in bundle.rows:
        avail_categories_set.add(r.category_name)
        all_rows.append(
            ReportProductCatalogRow(
                product_code=r.product_code,
                product_id=r.external_product_id,
                product_name=r.product_name,
                group_name=r.group_name,
                category=r.category_name,
                unit=r.unit,
                pack_spec=r.pack_spec,
                list_price_vnd=int(r.list_price_vnd) if r.list_price_vnd is not None else None,
                current_price_vnd=int(r.current_price_vnd) if r.current_price_vnd is not None else None,
                promo_label=r.promo_label,
                on_hand_quantity=int(r.on_hand_quantity),
                reorder_point=r.reorder_point,
                cost_price_vnd=int(r.cost_price_vnd) if (bundle.can_view_cost and r.cost_price_vnd is not None) else None,
                unit_profit_vnd=int(r.unit_profit_vnd) if (bundle.can_view_cost and r.unit_profit_vnd is not None) else None,
                gross_margin_pct=(
                    round(r.gross_margin_ratio * 100.0, 2)
                    if (bundle.can_view_cost and r.gross_margin_ratio is not None)
                    else None
                ),
                status=r.status_code,  # type: ignore[arg-type]
                status_label_vi=r.status_label_vi,
                has_verified_image=bundle.media_ctx.get_for_product(
                    product_db_id=r.product_db_id,
                    external_product_id=r.external_product_id,
                    product_code=r.product_code,
                )
                is not None,
            )
        )

    paged_rows, pagination = _paginate_rows(
        all_rows,
        page=page,
        page_size=page_size,
        include_all_rows=include_all_rows,
    )
    cols: list[ReportColumnMeta] = [
        ReportColumnMeta(key="product_code", label="Mã sản phẩm", align="left"),
        ReportColumnMeta(key="product_name", label="Tên sản phẩm", align="left"),
        ReportColumnMeta(key="group_name", label="Nhóm hàng", align="left"),
        ReportColumnMeta(key="category", label="Danh mục", align="left"),
        ReportColumnMeta(key="unit", label="Đơn vị bán", align="center"),
        ReportColumnMeta(key="pack_spec", label="Quy cách", align="left"),
        ReportColumnMeta(key="list_price_vnd", label="Giá niêm yết (VND)", align="right"),
        ReportColumnMeta(key="current_price_vnd", label="Giá bán hiện tại (VND)", align="right"),
        ReportColumnMeta(key="on_hand_quantity", label="Tồn kho", align="right"),
    ]
    if bundle.can_view_cost:
        cols.extend(
            [
                ReportColumnMeta(key="cost_price_vnd", label="Giá vốn (VND)", align="right"),
                ReportColumnMeta(key="gross_margin_pct", label="Biên lãi gộp (%)", align="right"),
            ]
        )
    cols.append(ReportColumnMeta(key="status_label_vi", label="Trạng thái", align="left"))

    classification: DataClassification = (
        bundle.data_classification  # type: ignore[assignment]
        if bundle.data_classification in ("REAL_DATA", "DEMO_SYNTHETIC_DATA", "EXTERNAL_RESEARCH_DATA")
        else "DEMO_SYNTHETIC_DATA"
    )
    return ReportPreviewResponse(
        report_type="product_catalog",
        report_title=REPORT_TITLES["product_catalog"],
        currency="VND",
        data_classification=classification,
        is_demo=classification != "REAL_DATA",
        source_layer="operational_db",
        source_name="Danh mục sản phẩm",
        metric_registry_version=METRIC_REGISTRY_VERSION,
        updated_at=bundle.latest_updated_at,
        snapshot_token=bundle.snapshot_token,
        snapshot_label=f"Phạm vi {bundle.branch_scope_label}",
        applied_filters=filters,
        available_filters=ReportAvailableFilters(
            date_range=None,
            categories=sorted(avail_categories_set),
            channels=[],
            locations=[],
        ),
        summary=ReportSummaryMetrics(
            total_rows=len(all_rows),
            total_products=len(all_rows),
            total_quantity_on_hand=sum(r.on_hand_quantity for r in bundle.rows),
            out_of_stock_rows=sum(1 for r in bundle.rows if r.on_hand_quantity <= 0),
            low_stock_rows=sum(
                1
                for r in bundle.rows
                if r.on_hand_quantity > 0
                and r.reorder_point is not None
                and r.on_hand_quantity <= r.reorder_point
            ),
            cost_visibility="VISIBLE" if bundle.can_view_cost else "RESTRICTED",
        ),
        columns=cols,
        rows=paged_rows,
        pagination=pagination,
    )


def _enrich_product_performance_codes(
    settings: Settings,
    response: ReportPreviewResponse,
    *,
    db_session: Session | None,
) -> ReportPreviewResponse:
    """Attach standardized SP0001... product_code to product_performance rows when DB is available."""
    if response.report_type != "product_performance" or not response.rows or not settings.database_url.strip():
        return response
    ext_ids = [
        r.product_id
        for r in response.rows
        if isinstance(r, ReportProductPerformanceRow) and r.product_id
    ]
    if not ext_ids:
        return response
    profile = resolve_sales_source_profile(settings)
    code_lookup: dict[str, str] = {}
    try:
        if db_session is not None:
            code_lookup = load_product_code_lookup(
                db_session,
                source_namespace=profile.source_namespace,
                external_ids=ext_ids,
            )
        else:
            with session_scope(settings) as session:
                code_lookup = load_product_code_lookup(
                    session,
                    source_namespace=profile.source_namespace,
                    external_ids=ext_ids,
                )
    except Exception:
        return response
    if not code_lookup:
        return response
    updated_rows: list[ReportRowItem] = []
    for row in response.rows:
        if isinstance(row, ReportProductPerformanceRow):
            updated_rows.append(
                row.model_copy(update={"product_code": code_lookup.get(row.product_id, row.product_id)})
            )
        else:
            updated_rows.append(row)
    return response.model_copy(update={"rows": updated_rows})


def _resolve_sp_filter_for_sales(
    settings: Settings,
    filters: ReportFilterState,
    *,
    db_session: Session | None,
) -> ReportFilterState:
    """Translate SP0001... in filters.product_id or filters.q to external_product_id for Parquet queries."""
    if not settings.database_url.strip() or (not filters.product_id and not filters.q):
        return filters
    profile = resolve_sales_source_profile(settings)
    updates: dict[str, object] = {}

    def _lookup(sess: Session) -> None:
        if filters.product_id:
            mapped = load_external_id_by_product_code(
                sess,
                source_namespace=profile.source_namespace,
                product_code=filters.product_id,
            )
            if mapped:
                updates["product_id"] = mapped
        if filters.q:
            mapped_q = load_external_id_by_product_code(
                sess,
                source_namespace=profile.source_namespace,
                product_code=filters.q,
            )
            if mapped_q:
                updates["q"] = mapped_q

    try:
        if db_session is not None:
            _lookup(db_session)
        else:
            with session_scope(settings) as session:
                _lookup(session)
    except Exception:
        return filters
    return filters.model_copy(update=updates) if updates else filters


def _resolve_report_location_scope(
    settings: Settings,
    *,
    report_type: ReportType,
    filters: ReportFilterState,
    current_user: AuthUserPublic | None,
    db_session: Session | None,
    has_direct_location_ids: bool = False,
) -> tuple[tuple[str, ...] | None, tuple[str, ...] | None, tuple[str, ...] | None]:
    """Return (allowed_sales_channels, allowed_inventory_locations, allowed_location_public_ids)."""
    if current_user is None:
        return None, None, None
    profile = resolve_sales_source_profile(settings)
    scope = resolve_user_location_scope(
        settings,
        current_user=current_user,
        source_namespace=profile.source_namespace,
        session=db_session,
    )
    if report_type in ("multi_branch_consolidated", "branch_profitability", "product_catalog"):
        if filters.location_id:
            assert_location_id_permitted(scope, filters.location_id)
        if scope.enforced and not scope.has_all_access:
            if not scope.allowed_location_ids:
                raise LocationAccessDeniedError()
            return None, None, scope.allowed_location_public_ids
        return None, None, None

    if report_type in (
        "executive_overview",
        "daily_revenue",
        "period_revenue",
        "product_performance",
        "store_performance",
        "variance_comparison",
    ):
        if filters.location_id:
            assert_location_id_permitted(scope, filters.location_id)
        if has_direct_location_ids:
            if scope.enforced and not scope.has_all_access:
                if not scope.allowed_location_ids:
                    raise LocationAccessDeniedError()
                return None, None, scope.allowed_location_public_ids
            return None, None, None
        allowed_channels = resolve_sales_channels_for_scope(
            scope,
            session=db_session,
            settings=settings,
            source_namespace=profile.source_namespace,
            requested_channel=filters.channel,
            requested_location_id=filters.location_id,
        )
        if (
            filters.location_id
            and allowed_channels is not None
            and len(allowed_channels) == 0
        ):
            raise InvalidReportFilterError(
                "Đơn vị đã chọn chưa có dữ liệu bán hàng gắn kết để xem báo cáo."
            )
        return allowed_channels, None, None

    if report_type == "current_inventory":
        assert_location_name_permitted(scope, filters.location)
        if scope.enforced and not scope.has_all_access:
            return None, scope.allowed_inventory_location_names, None
        return None, None, None

    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError(
            "Báo cáo toàn hệ thống (dự báo tổng doanh thu / chất lượng dữ liệu) chỉ khả dụng cho tài khoản có phạm vi toàn bộ đơn vị."
        )
    return None, None, None


def build_report_preview(
    settings: Settings,
    *,
    report_type: ReportType,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
    channel: str | None = None,
    product_id: str | None = None,
    location_id: str | None = None,
    location: str | None = None,
    grain: ReportPeriodGrain | None = None,
    compare_mode: MetricCompareMode = "none",
    stock_level: ReportStockLevelFilter = "ALL",
    status: ReportProductStatusFilter = "ALL",
    margin_band: ReportMarginBandFilter = "ALL",
    q: str | None = None,
    sort_by: str | None = None,
    sort_dir: Literal["asc", "desc"] = "desc",
    page: int = 1,
    page_size: int = 25,
    include_all_rows: bool = False,
    analytics_repository: AnalyticsDataRepository | None = None,
    db_session: Session | None = None,
    current_user: AuthUserPublic | None = None,
) -> ReportPreviewResponse:
    """Build a read-only, strictly validated preview for any of the supported reports."""
    filters = validate_report_filters(
        report_type,
        start_date=start_date,
        end_date=end_date,
        category=category,
        channel=channel,
        product_id=product_id,
        location_id=location_id,
        location=location,
        grain=grain,
        compare_mode=compare_mode,
        stock_level=stock_level,
        status=status,
        margin_band=margin_band,
        q=q,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )
    sales_repo: AnalyticsDataRepository | None = None
    has_direct_loc = False
    if report_type in (
        "executive_overview",
        "daily_revenue",
        "period_revenue",
        "product_performance",
        "store_performance",
        "variance_comparison",
    ):
        sales_repo = analytics_repository or resolve_analytics_repository(settings)
        has_direct_loc = repository_has_direct_location_ids(sales_repo)

    allowed_channels, allowed_locations, allowed_location_ids = _resolve_report_location_scope(
        settings,
        report_type=report_type,
        filters=filters,
        current_user=current_user,
        db_session=db_session,
        has_direct_location_ids=has_direct_loc,
    )

    if report_type == "executive_overview":
        report = gather_key_report(
            settings,
            filters=filters,
            current_user=current_user,
            analytics_repository=sales_repo or analytics_repository,
            db_session=db_session,
            summary_only=True,
        )
        return build_key_report_preview(
            report, page=1 if include_all_rows else page, page_size=100 if include_all_rows else page_size
        )

    if report_type == "product_catalog":
        profile = resolve_sales_source_profile(settings)
        status_opt = None if filters.status == "ALL" else filters.status
        effective_q = filters.q or filters.product_id
        if db_session is not None:
            bundle = gather_product_catalog_export_bundle(
                db_session,
                settings=settings,
                source_namespace=profile.source_namespace,
                q=effective_q,
                category=filters.category,
                status_filter=status_opt,  # type: ignore[arg-type]
                margin_band=filters.margin_band,
                location_id=filters.location_id,
                current_user=current_user,
                include_images=False,
            )
        else:
            if not settings.database_url.strip():
                raise DatabaseUnavailableError(
                    "Cơ sở dữ liệu sản phẩm hiện chưa được cấu hình để xem danh mục."
                )
            with session_scope(settings) as session:
                bundle = gather_product_catalog_export_bundle(
                    session,
                    settings=settings,
                    source_namespace=profile.source_namespace,
                    q=effective_q,
                    category=filters.category,
                    status_filter=status_opt,  # type: ignore[arg-type]
                    margin_band=filters.margin_band,
                    location_id=filters.location_id,
                    current_user=current_user,
                    include_images=False,
                )
        return _build_product_catalog_preview_from_bundle(
            bundle,
            filters=filters,
            page=page,
            page_size=page_size,
            include_all_rows=include_all_rows,
        )

    if report_type == "multi_branch_consolidated":
        return build_multi_branch_consolidated_report(
            settings,
            filters,
            page=page,
            page_size=page_size,
            include_all_rows=include_all_rows,
            db_session=db_session,
            current_user=current_user,
        )

    if report_type == "branch_profitability":
        return build_branch_profitability_report(
            settings,
            filters,
            page=page,
            page_size=page_size,
            include_all_rows=include_all_rows,
            db_session=db_session,
            current_user=current_user,
        )

    if report_type in ("daily_revenue", "product_performance"):
        repo = sales_repo or analytics_repository or resolve_analytics_repository(settings)
        eff_filters = _resolve_sp_filter_for_sales(settings, filters, db_session=db_session)
        if isinstance(repo, GoldDuckDbAnalyticsRepository):
            resp = _build_gold_sales_report(
                repo,
                report_type,
                eff_filters,
                page=page,
                page_size=page_size,
                include_all_rows=include_all_rows,
                allowed_channels=allowed_channels,
                allowed_location_ids=allowed_location_ids,
            )
            return _enrich_product_performance_codes(settings, resp, db_session=db_session)
        if isinstance(repo, CsvDemoAnalyticsRepository):
            resp = _build_csv_sales_report(
                repo,
                report_type,
                eff_filters,
                page=page,
                page_size=page_size,
                include_all_rows=include_all_rows,
                allowed_channels=allowed_channels,
            )
            return _enrich_product_performance_codes(settings, resp, db_session=db_session)
        raise InvalidReportFilterError("Nguồn dữ liệu phân tích hiện tại chưa hỗ trợ xuất báo cáo.")

    if report_type in ("period_revenue", "store_performance", "variance_comparison"):
        return _build_deep_bi_report(
            settings,
            report_type,
            filters,
            page=page,
            page_size=page_size,
            include_all_rows=include_all_rows,
            current_user=current_user,
        )

    if report_type == "current_inventory":
        profile = resolve_sales_source_profile(settings)
        if db_session is not None:
            return _build_current_inventory_report_from_session(
                db_session,
                source_namespace=profile.source_namespace,
                classification=profile.data_classification,
                filters=filters,
                page=page,
                page_size=page_size,
                include_all_rows=include_all_rows,
                allowed_locations=allowed_locations,
            )
        if not settings.database_url.strip():
            raise DatabaseUnavailableError(
                "Cơ sở dữ liệu tồn kho hiện chưa được cấu hình để xuất báo cáo."
            )
        with session_scope(settings) as session:
            return _build_current_inventory_report_from_session(
                session,
                source_namespace=profile.source_namespace,
                classification=profile.data_classification,
                filters=filters,
                page=page,
                page_size=page_size,
                include_all_rows=include_all_rows,
                allowed_locations=allowed_locations,
            )

    return _build_forecast_7d_report(
        settings,
        filters,
        page=page,
        page_size=page_size,
        include_all_rows=include_all_rows,
    )


def _export_all_rows_for_report(
    settings: Settings,
    *,
    report_type: ReportType,
    filters: ReportFilterState,
    analytics_repository: AnalyticsDataRepository | None = None,
    db_session: Session | None = None,
    allowed_channels: tuple[str, ...] | None = None,
    allowed_locations: tuple[str, ...] | None = None,
    allowed_location_ids: tuple[str, ...] | None = None,
    current_user: AuthUserPublic | None = None,
) -> ReportPreviewResponse:
    """Build full unpaged report rows directly without page cap for CSV/XLSX exports."""
    if report_type == "product_catalog":
        profile = resolve_sales_source_profile(settings)
        status_opt = None if filters.status == "ALL" else filters.status
        effective_q = filters.q or filters.product_id
        if db_session is not None:
            bundle = gather_product_catalog_export_bundle(
                db_session,
                settings=settings,
                source_namespace=profile.source_namespace,
                q=effective_q,
                category=filters.category,
                status_filter=status_opt,  # type: ignore[arg-type]
                margin_band=filters.margin_band,
                location_id=filters.location_id,
                current_user=current_user,
                include_images=False,
            )
        else:
            with session_scope(settings) as session:
                bundle = gather_product_catalog_export_bundle(
                    session,
                    settings=settings,
                    source_namespace=profile.source_namespace,
                    q=effective_q,
                    category=filters.category,
                    status_filter=status_opt,  # type: ignore[arg-type]
                    margin_band=filters.margin_band,
                    location_id=filters.location_id,
                    current_user=current_user,
                    include_images=False,
                )
        return _build_product_catalog_preview_from_bundle(
            bundle,
            filters=filters,
            page=1,
            page_size=max(len(bundle.rows), 1),
            include_all_rows=False,
        )

    if report_type == "executive_overview":
        report = gather_key_report(
            settings,
            filters=filters,
            current_user=current_user,
            analytics_repository=analytics_repository,
            db_session=db_session,
            summary_only=True,
        )
        return build_key_report_preview(report, page_size=100)

    if report_type == "multi_branch_consolidated":
        return build_multi_branch_consolidated_report(
            settings,
            filters,
            page=1,
            page_size=1,
            include_all_rows=False,
            unpaged=True,
            db_session=db_session,
            current_user=current_user,
        )

    if report_type == "branch_profitability":
        return build_branch_profitability_report(
            settings,
            filters,
            page=1,
            page_size=1,
            include_all_rows=False,
            unpaged=True,
            db_session=db_session,
            current_user=current_user,
        )

    if report_type in ("daily_revenue", "product_performance"):
        repo = analytics_repository or resolve_analytics_repository(settings)
        eff_filters = _resolve_sp_filter_for_sales(settings, filters, db_session=db_session)
        if isinstance(repo, GoldDuckDbAnalyticsRepository):
            resp = _build_gold_sales_report(
                repo,
                report_type,
                eff_filters,
                page=1,
                page_size=1,
                include_all_rows=False,
                unpaged=True,
                allowed_channels=allowed_channels,
                allowed_location_ids=allowed_location_ids,
            )
            return _enrich_product_performance_codes(settings, resp, db_session=db_session)
        if isinstance(repo, CsvDemoAnalyticsRepository):
            resp = _build_csv_sales_report(
                repo,
                report_type,
                eff_filters,
                page=1,
                page_size=1,
                include_all_rows=False,
                unpaged=True,
                allowed_channels=allowed_channels,
            )
            return _enrich_product_performance_codes(settings, resp, db_session=db_session)

    if report_type in ("period_revenue", "store_performance", "variance_comparison"):
        return _build_deep_bi_report(
            settings,
            report_type,
            filters,
            page=1,
            page_size=1,
            include_all_rows=False,
            unpaged=True,
            current_user=current_user,
        )

    if report_type == "current_inventory":
        profile = resolve_sales_source_profile(settings)
        if db_session is not None:
            return _build_current_inventory_report_from_session(
                db_session,
                source_namespace=profile.source_namespace,
                classification=profile.data_classification,
                filters=filters,
                page=1,
                page_size=1,
                include_all_rows=False,
                unpaged=True,
                allowed_locations=allowed_locations,
            )
        with session_scope(settings) as session:
            return _build_current_inventory_report_from_session(
                session,
                source_namespace=profile.source_namespace,
                classification=profile.data_classification,
                filters=filters,
                page=1,
                page_size=1,
                include_all_rows=False,
                unpaged=True,
                allowed_locations=allowed_locations,
            )

    return _build_forecast_7d_report(
        settings,
        filters,
        page=1,
        page_size=1,
        include_all_rows=False,
        unpaged=True,
    )


def _extract_headers_and_typed_rows(
    full_report: ReportPreviewResponse,
) -> tuple[list[str], list[list[XlsxCellValue]]]:
    rt = full_report.report_type
    if rt == "product_catalog":
        can_view_cost = full_report.summary.cost_visibility != "RESTRICTED"
        headers = [
            "STT",
            "Mã sản phẩm",
            "Tên sản phẩm",
            "Nhóm hàng",
            "Danh mục",
            "Đơn vị bán",
            "Quy cách",
            "Giá niêm yết (VND)",
            "Giá bán hiện tại (VND)",
            "Tồn kho",
            "Ngưỡng bổ sung hàng",
        ]
        if can_view_cost:
            headers.extend(["Giá vốn (VND)", "Lãi gộp/đơn vị (VND)", "Biên lãi gộp (%)"])
        headers.append("Trạng thái")
        rows: list[list[XlsxCellValue]] = []
        for idx, r in enumerate(full_report.rows, start=1):
            if not isinstance(r, ReportProductCatalogRow):
                continue
            vals: list[XlsxCellValue] = [
                idx,
                r.product_code,
                r.product_name,
                r.group_name,
                r.category,
                r.unit or "",
                r.pack_spec or "",
                r.list_price_vnd,
                r.current_price_vnd,
                r.on_hand_quantity,
                r.reorder_point,
            ]
            if can_view_cost:
                vals.extend([r.cost_price_vnd, r.unit_profit_vnd, r.gross_margin_pct])
            vals.append(r.status_label_vi)
            rows.append(vals)
        return headers, rows

    if rt == "executive_overview":
        headers = [
            "Nhóm nội dung",
            "Chỉ tiêu",
            "Giá trị kỳ hiện hành",
            "Đối chiếu kỳ",
            "Ghi chú & căn cứ",
        ]
        rows: list[list[XlsxCellValue]] = [
            [
                r.section_vi,
                r.metric_label_vi,
                r.value_display,
                r.comparison_display or "",
                r.note_vi or "",
            ]
            for r in full_report.rows
            if isinstance(r, ReportExecutiveOverviewRow)
        ]
        return headers, rows

    if rt == "multi_branch_consolidated":
        can_view_cost = full_report.summary.cost_visibility != "RESTRICTED"
        headers = [
            "Hạng",
            "Mã chi nhánh",
            "Tên chi nhánh",
            "Loại hình",
            "Số đơn hàng",
            "Sản lượng bán",
            "Doanh thu (VND)",
        ]
        if can_view_cost:
            headers.extend(
                [
                    "Giá vốn (VND)",
                    "Lợi nhuận gộp (VND)",
                    "Biên lợi nhuận (%)",
                    "Tỷ trọng lợi nhuận (%)",
                ]
            )
        headers.extend(
            [
                "Giá trị đơn TB (VND)",
                "Tỷ trọng doanh thu (%)",
                "Tăng trưởng doanh thu (%)",
                "Trạng thái chốt sổ gần nhất",
            ]
        )
        rows: list[list[XlsxCellValue]] = []
        for r in full_report.rows:
            if not isinstance(r, ReportMultiBranchRow):
                continue
            vals: list[XlsxCellValue] = [
                r.rank,
                r.location_code,
                r.location_name,
                r.location_type,
                r.orders_count,
                r.units_sold,
                r.revenue,
            ]
            if can_view_cost:
                vals.extend(
                    [
                        r.cogs,
                        r.gross_profit,
                        r.gross_margin_pct,
                        r.profit_share_pct,
                    ]
                )
            vals.extend(
                [
                    r.aov,
                    r.revenue_share_pct,
                    r.revenue_growth_pct,
                    r.latest_closing_status,
                ]
            )
            rows.append(vals)
        return headers, rows

    if rt == "branch_profitability":
        headers = [
            "Hạng",
            "Chi nhánh",
            "Mã sản phẩm",
            "Tên sản phẩm",
            "Danh mục",
            "Số lượng bán",
            "Giá bán TB (VND)",
            "Giá vốn TB (VND)",
            "Doanh thu (VND)",
            "Tổng giá vốn (VND)",
            "Lợi nhuận gộp (VND)",
            "Biên lợi nhuận (%)",
            "Phân loại biên",
            "Nguồn tính giá vốn",
        ]
        margin_band_vi = {
            "LOSS": "Bán dưới giá vốn",
            "LOW_MARGIN": "Biên mỏng (<10%)",
            "HEALTHY_MARGIN": "Biên ổn định",
            "HIGH_MARGIN": "Biên cao (>=30%)",
            "MISSING_COST": "Chưa có giá gốc",
        }
        rows = [
            [
                r.rank,
                r.location_name,
                r.product_code or r.product_id,
                r.product_name,
                r.category,
                r.quantity_sold,
                r.avg_selling_price,
                r.avg_cost_price,
                r.revenue,
                r.cogs,
                r.gross_profit,
                r.gross_margin_pct,
                margin_band_vi.get(r.margin_band, r.margin_band),
                r.cost_basis_source,
            ]
            for r in full_report.rows
            if isinstance(r, ReportBranchProfitabilityRow)
        ]
        return headers, rows

    if rt == "daily_revenue":
        headers = ["Ngày", *_REVENUE_HEADERS, "Số đơn hàng", "Số lượng bán"]
        rows: list[list[XlsxCellValue]] = [
            [
                r.date.isoformat(),
                r.revenue,
                r.returned_revenue,
                r.net_revenue,
                r.distinct_orders,
                r.units_sold,
            ]
            for r in full_report.rows
            if isinstance(r, ReportDailyRevenueRow)
        ]
        return headers, rows

    if rt == "period_revenue":
        headers = [
            "Kỳ thời gian",
            "Từ ngày",
            "Đến ngày",
            "Độ phủ ngày lịch",
            "Doanh thu (VND)",
            "Số đơn duy nhất",
            "Số lượng bán",
            "Giá trị đơn TB (VND)",
            "Doanh thu kỳ đối chiếu (VND)",
            "Chênh lệch (VND)",
            "Biến động (%)",
            "Trạng thái đối chiếu",
        ]
        rows = [
            [
                r.period_label,
                r.bucket_start.isoformat(),
                r.bucket_end.isoformat(),
                r.completeness_label,
                r.revenue,
                r.distinct_orders,
                r.units_sold,
                r.average_order_value,
                r.comparison_revenue,
                r.delta_revenue_vnd,
                r.pct_change,
                r.comparison_status_label,
            ]
            for r in full_report.rows
            if isinstance(r, ReportPeriodRevenueRow)
        ]
        return headers, rows

    if rt == "product_performance":
        headers = [
            "Hạng",
            "Mã sản phẩm",
            "Tên sản phẩm",
            "Danh mục",
            "Số lượng bán",
            *_REVENUE_HEADERS,
            "Số đơn có sản phẩm",
        ]
        rows = [
            [
                r.rank,
                r.product_code or r.product_id,
                r.product_name,
                r.category,
                r.units_sold,
                r.revenue,
                r.returned_revenue,
                r.net_revenue,
                r.distinct_orders,
            ]
            for r in full_report.rows
            if isinstance(r, ReportProductPerformanceRow)
        ]
        return headers, rows

    if rt == "store_performance":
        headers = [
            "Đơn vị / Kênh bán",
            "Mã đơn vị",
            "Trạng thái ánh xạ",
            "Doanh thu (VND)",
            "Tỷ trọng (%)",
            "Số đơn duy nhất",
            "Số lượng bán",
            "Doanh thu kỳ trước (VND)",
            "Chênh lệch (VND)",
            "Biến động (%)",
        ]
        rows = [
            [
                r.store_name,
                r.store_code,
                r.mapping_label,
                r.revenue,
                r.share_pct,
                r.distinct_orders,
                r.units_sold,
                r.previous_revenue,
                r.delta_revenue_vnd,
                r.pct_change,
            ]
            for r in full_report.rows
            if isinstance(r, ReportStorePerformanceRow)
        ]
        return headers, rows

    if rt == "variance_comparison":
        headers = [
            "Nhóm phân rã",
            "Hạng mục",
            "Kỳ đối chiếu (VND)",
            "Kỳ hiện tại (VND)",
            "Chênh lệch (VND)",
            "Biến động (%)",
            "Tỷ trọng biến động (%)",
            "Nguyên tắc diễn giải",
        ]
        rows = [
            [
                r.bridge_group,
                r.item_label,
                r.previous_revenue_vnd,
                r.current_revenue_vnd,
                r.delta_revenue_vnd,
                r.pct_change,
                r.share_of_change_pct,
                r.interpretation_note,
            ]
            for r in full_report.rows
            if isinstance(r, ReportVarianceComparisonRow)
        ]
        return headers, rows

    if rt == "current_inventory":
        headers = [
            "Ngày chốt",
            "Mã sản phẩm",
            "Tên sản phẩm",
            "Danh mục",
            "Địa điểm",
            "Đơn vị",
            "Số lượng tồn",
            "Ngưỡng cảnh báo",
            "Trạng thái tồn kho",
        ]
        rows = [
            [
                r.snapshot_date.isoformat() if r.snapshot_date else "",
                r.product_code or r.product_id,
                r.product_name,
                r.category,
                r.location,
                r.unit or "",
                r.quantity_on_hand,
                r.reorder_level,
                r.stock_status_label,
            ]
            for r in full_report.rows
            if isinstance(r, ReportInventoryRow)
        ]
        return headers, rows

    headers = [
        "Ngày thứ",
        "Ngày dự báo",
        "Doanh thu dự kiến (VND)",
        "Cận dưới tham khảo (VND)",
        "Cận trên tham khảo (VND)",
        "Độ tin cậy",
    ]
    rows = [
        [
            r.step,
            r.forecast_date.isoformat(),
            r.predicted_revenue,
            r.lower_bound,
            r.upper_bound,
            f"{round(r.confidence_level * 100)}%"
            if r.confidence_level is not None
            else "",
        ]
        for r in full_report.rows
        if isinstance(r, ReportForecastRow)
    ]
    return headers, rows


def build_report_export_artifact(
    settings: Settings,
    *,
    report_type: ReportType,
    export_format: ReportExportFormat,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
    channel: str | None = None,
    product_id: str | None = None,
    location_id: str | None = None,
    location: str | None = None,
    grain: ReportPeriodGrain | None = None,
    compare_mode: MetricCompareMode = "none",
    stock_level: ReportStockLevelFilter = "ALL",
    status: ReportProductStatusFilter = "ALL",
    margin_band: ReportMarginBandFilter = "ALL",
    q: str | None = None,
    sort_by: str | None = None,
    sort_dir: Literal["asc", "desc"] = "desc",
    expected_snapshot_token: str | None = None,
    analytics_repository: AnalyticsDataRepository | None = None,
    db_session: Session | None = None,
    current_user: AuthUserPublic | None = None,
) -> tuple[bytes, str, str, ReportPreviewResponse]:
    """Build complete verified CSV or native OpenXML XLSX export artifact + full report metadata."""
    filters = validate_report_filters(
        report_type,
        start_date=start_date,
        end_date=end_date,
        category=category,
        channel=channel,
        product_id=product_id,
        location_id=location_id,
        location=location,
        grain=grain,
        compare_mode=compare_mode,
        stock_level=stock_level,
        status=status,
        margin_band=margin_band,
        q=q,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )
    sales_repo: AnalyticsDataRepository | None = None
    has_direct_loc = False
    if report_type in (
        "executive_overview",
        "daily_revenue",
        "period_revenue",
        "product_performance",
        "store_performance",
        "variance_comparison",
    ):
        sales_repo = analytics_repository or resolve_analytics_repository(settings)
        has_direct_loc = repository_has_direct_location_ids(sales_repo)

    allowed_channels, allowed_locations, allowed_location_ids = _resolve_report_location_scope(
        settings,
        report_type=report_type,
        filters=filters,
        current_user=current_user,
        db_session=db_session,
        has_direct_location_ids=has_direct_loc,
    )

    if report_type == "product_catalog":
        profile = resolve_sales_source_profile(settings)
        status_opt = None if filters.status == "ALL" else filters.status
        effective_q = filters.q or filters.product_id
        include_imgs = export_format == "xlsx"
        if db_session is not None:
            bundle = gather_product_catalog_export_bundle(
                db_session,
                settings=settings,
                source_namespace=profile.source_namespace,
                q=effective_q,
                category=filters.category,
                status_filter=status_opt,  # type: ignore[arg-type]
                margin_band=filters.margin_band,
                location_id=filters.location_id,
                current_user=current_user,
                include_images=include_imgs,
            )
        else:
            if not settings.database_url.strip():
                raise DatabaseUnavailableError(
                    "Cơ sở dữ liệu sản phẩm hiện chưa được cấu hình để xuất danh mục."
                )
            with session_scope(settings) as session:
                bundle = gather_product_catalog_export_bundle(
                    session,
                    settings=settings,
                    source_namespace=profile.source_namespace,
                    q=effective_q,
                    category=filters.category,
                    status_filter=status_opt,  # type: ignore[arg-type]
                    margin_band=filters.margin_band,
                    location_id=filters.location_id,
                    current_user=current_user,
                    include_images=include_imgs,
                )
        full_report = _build_product_catalog_preview_from_bundle(
            bundle,
            filters=filters,
            page=1,
            page_size=max(len(bundle.rows), 1),
            include_all_rows=False,
        )
        if (
            expected_snapshot_token is not None
            and expected_snapshot_token.strip()
            and expected_snapshot_token.strip() != full_report.snapshot_token
        ):
            raise ReportSnapshotChangedError()
        stamp = f"{vietnam_today():%Y%m%d}"
        slug = REPORT_FILENAME_SLUGS[report_type]
        if export_format == "xlsx":
            xlsx_bytes = render_product_catalog_xlsx_bytes(bundle)
            safe_filename = f"bao-cao-{slug}-{stamp}.xlsx"
            return xlsx_bytes, safe_filename, XLSX_MEDIA_TYPE, full_report
        headers, typed_rows = _extract_headers_and_typed_rows(full_report)
        buf = io.StringIO(newline="")
        buf.write("\ufeff")
        writer = csv.writer(buf, lineterminator="\r\n")
        writer.writerow(headers)
        for row_vals in typed_rows:
            writer.writerow(
                [
                    ""
                    if c is None
                    else (
                        str(c)
                        if isinstance(c, (int, float)) and not isinstance(c, bool)
                        else sanitize_csv_cell(str(c))
                    )
                    for c in row_vals
                ]
            )
        safe_filename = f"bao-cao-{slug}-{stamp}.csv"
        return (
            buf.getvalue().encode("utf-8"),
            safe_filename,
            "text/csv; charset=utf-8",
            full_report,
        )

    if report_type == "executive_overview":
        report = gather_key_report(
            settings,
            filters=filters,
            current_user=current_user,
            analytics_repository=sales_repo or analytics_repository,
            db_session=db_session,
            summary_only=export_format != "xlsx",
        )
        full_report = build_key_report_preview(report, page_size=100)
        if (
            expected_snapshot_token is not None
            and expected_snapshot_token.strip()
            and expected_snapshot_token.strip() != full_report.snapshot_token
        ):
            raise ReportSnapshotChangedError()
        stamp = f"{vietnam_today():%Y%m%d}"
        slug = REPORT_FILENAME_SLUGS[report_type]
        if report.place is not None:
            slug = f"chi-nhanh-{re.sub(r'[^a-z0-9]+', '-', report.place.location_code.lower()).strip('-')}"
        if export_format == "xlsx":
            xlsx_bytes = render_key_report_xlsx(report)
            safe_filename = f"bao-cao-{slug}-{stamp}.xlsx"
            return xlsx_bytes, safe_filename, XLSX_MEDIA_TYPE, full_report
        headers, typed_rows = _extract_headers_and_typed_rows(full_report)
        buf = io.StringIO(newline="")
        buf.write("\ufeff")
        writer = csv.writer(buf, lineterminator="\r\n")
        writer.writerow(headers)
        for row_vals in typed_rows:
            writer.writerow(
                [
                    ""
                    if c is None
                    else (
                        str(c)
                        if isinstance(c, (int, float)) and not isinstance(c, bool)
                        else sanitize_csv_cell(str(c))
                    )
                    for c in row_vals
                ]
            )
        safe_filename = f"bao-cao-{slug}-{stamp}.csv"
        return (
            buf.getvalue().encode("utf-8"),
            safe_filename,
            "text/csv; charset=utf-8",
            full_report,
        )

    full_report = _export_all_rows_for_report(
        settings,
        report_type=report_type,
        filters=filters,
        analytics_repository=sales_repo or analytics_repository,
        db_session=db_session,
        allowed_channels=allowed_channels,
        allowed_locations=allowed_locations,
        allowed_location_ids=allowed_location_ids,
        current_user=current_user,
    )

    if (
        expected_snapshot_token is not None
        and expected_snapshot_token.strip()
        and expected_snapshot_token.strip() != full_report.snapshot_token
    ):
        raise ReportSnapshotChangedError()

    headers, typed_rows = _extract_headers_and_typed_rows(full_report)
    stamp = f"{vietnam_today():%Y%m%d}"
    slug = REPORT_FILENAME_SLUGS[report_type]

    if export_format == "xlsx":
        meta_rows: list[tuple[str, XlsxCellValue]] = [
            ("Tên báo cáo", full_report.report_title),
            ("Đơn vị tiền tệ", full_report.currency),
            ("Nguồn số liệu", full_report.source_name),
            ("Mã đối chiếu", full_report.snapshot_token),
            ("Số dòng kết xuất", full_report.summary.total_rows),
            ("Thời điểm xuất", format_datetime_vn(datetime.now(timezone.utc))),
        ]
        if report_type == "multi_branch_consolidated":
            sheets = build_multi_branch_xlsx_sheets(
                settings,
                full_report=full_report,
                filters=filters,
                meta_rows=meta_rows,
                current_user=current_user,
            )
            xlsx_bytes = render_multi_branch_xlsx_with_xlsxwriter(
                sheets,
                report_title=full_report.report_title,
                snapshot_token=full_report.snapshot_token,
                data_classification=full_report.data_classification,
            )
        else:
            profile = resolve_sales_source_profile(settings)
            code_lookup: dict[str, str] = {}
            for r_obj in full_report.rows:
                pid_val = getattr(r_obj, "product_id", None)
                pcode_val = getattr(r_obj, "product_code", None)
                if pid_val and pcode_val:
                    code_lookup[str(pid_val)] = str(pcode_val)

            if db_session is not None:
                xlsx_bytes = build_unified_report_xlsx_bytes(
                    settings,
                    full_report=full_report,
                    headers=headers,
                    typed_rows=typed_rows,
                    db_session=db_session,
                    source_namespace=profile.source_namespace,
                    code_lookup=code_lookup,
                )
            elif settings.database_url.strip():
                with session_scope(settings) as xlsx_session:
                    xlsx_bytes = build_unified_report_xlsx_bytes(
                        settings,
                        full_report=full_report,
                        headers=headers,
                        typed_rows=typed_rows,
                        db_session=xlsx_session,
                        source_namespace=profile.source_namespace,
                        code_lookup=code_lookup,
                    )
            else:
                xlsx_bytes = build_unified_report_xlsx_bytes(
                    settings,
                    full_report=full_report,
                    headers=headers,
                    typed_rows=typed_rows,
                    db_session=None,
                    source_namespace=profile.source_namespace,
                    code_lookup=code_lookup,
                )
        safe_filename = f"bao-cao-{slug}-{stamp}.xlsx"
        return xlsx_bytes, safe_filename, XLSX_MEDIA_TYPE, full_report

    buf = io.StringIO(newline="")
    buf.write("\ufeff")
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(headers)
    for row_vals in typed_rows:
        out_cells: list[str] = []
        for cell in row_vals:
            if cell is None:
                out_cells.append("")
            elif isinstance(cell, (int, float)) and not isinstance(cell, bool):
                out_cells.append(str(cell))
            else:
                out_cells.append(sanitize_csv_cell(str(cell)))
        writer.writerow(out_cells)

    safe_filename = f"bao-cao-{slug}-{stamp}.csv"
    return (
        buf.getvalue().encode("utf-8"),
        safe_filename,
        "text/csv; charset=utf-8",
        full_report,
    )


def build_report_csv_payload(
    settings: Settings,
    *,
    report_type: ReportType,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
    channel: str | None = None,
    product_id: str | None = None,
    location_id: str | None = None,
    location: str | None = None,
    grain: ReportPeriodGrain | None = None,
    compare_mode: MetricCompareMode = "none",
    stock_level: ReportStockLevelFilter = "ALL",
    status: ReportProductStatusFilter = "ALL",
    margin_band: ReportMarginBandFilter = "ALL",
    q: str | None = None,
    sort_by: str | None = None,
    sort_dir: Literal["asc", "desc"] = "desc",
    expected_snapshot_token: str | None = None,
    analytics_repository: AnalyticsDataRepository | None = None,
    db_session: Session | None = None,
    current_user: AuthUserPublic | None = None,
) -> tuple[bytes, str, str]:
    """Serialize the complete filtered report into UTF-8 BOM CSV with formula-injection protection."""
    csv_bytes, safe_filename, _, full_report = build_report_export_artifact(
        settings,
        report_type=report_type,
        export_format="csv",
        start_date=start_date,
        end_date=end_date,
        category=category,
        channel=channel,
        product_id=product_id,
        location_id=location_id,
        location=location,
        grain=grain,
        compare_mode=compare_mode,
        stock_level=stock_level,
        status=status,
        margin_band=margin_band,
        q=q,
        sort_by=sort_by,
        sort_dir=sort_dir,
        expected_snapshot_token=expected_snapshot_token,
        analytics_repository=analytics_repository,
        db_session=db_session,
        current_user=current_user,
    )
    return csv_bytes, safe_filename, full_report.snapshot_token


def build_report_xlsx_payload(
    settings: Settings,
    *,
    report_type: ReportType,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
    channel: str | None = None,
    product_id: str | None = None,
    location_id: str | None = None,
    location: str | None = None,
    grain: ReportPeriodGrain | None = None,
    compare_mode: MetricCompareMode = "none",
    stock_level: ReportStockLevelFilter = "ALL",
    status: ReportProductStatusFilter = "ALL",
    margin_band: ReportMarginBandFilter = "ALL",
    q: str | None = None,
    sort_by: str | None = None,
    sort_dir: Literal["asc", "desc"] = "desc",
    expected_snapshot_token: str | None = None,
    analytics_repository: AnalyticsDataRepository | None = None,
    db_session: Session | None = None,
    current_user: AuthUserPublic | None = None,
) -> tuple[bytes, str, str]:
    """Serialize the complete filtered report into native OpenXML (.xlsx) with metadata sheet."""
    xlsx_bytes, safe_filename, _, full_report = build_report_export_artifact(
        settings,
        report_type=report_type,
        export_format="xlsx",
        start_date=start_date,
        end_date=end_date,
        category=category,
        channel=channel,
        product_id=product_id,
        location_id=location_id,
        location=location,
        grain=grain,
        compare_mode=compare_mode,
        stock_level=stock_level,
        status=status,
        margin_band=margin_band,
        q=q,
        sort_by=sort_by,
        sort_dir=sort_dir,
        expected_snapshot_token=expected_snapshot_token,
        analytics_repository=analytics_repository,
        db_session=db_session,
        current_user=current_user,
    )
    return xlsx_bytes, safe_filename, full_report.snapshot_token
