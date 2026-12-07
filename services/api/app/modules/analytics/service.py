from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

from app.core.errors import DataSourceUnavailableError, InvalidSalesDataError
from app.modules.analytics.schemas import (
    DashboardSummaryResponse,
    DateRange,
    RevenueTrendPoint,
    RevenueTrendResponse,
    TopProductItem,
)

REQUIRED_COLUMNS = frozenset(
    {
        "order_id",
        "order_date",
        "product_id",
        "product_name",
        "category",
        "quantity",
        "unit_price",
    }
)


@dataclass(frozen=True)
class SalesRecord:
    """Validated sales line item parsed from the demo dataset."""

    order_id: str
    order_date: date
    product_id: str
    product_name: str
    category: str
    quantity: int
    unit_price: Decimal
    channel: str | None = None

    @property
    def line_revenue(self) -> int:
        """Compute line revenue as quantity * unit_price rounded to VND integer."""
        amount = (Decimal(self.quantity) * self.unit_price).quantize(
            Decimal("1"),
            rounding=ROUND_HALF_UP,
        )
        return int(amount)


@dataclass
class _ProductAccumulator:
    product_id: str
    product_name: str
    category: str
    units_sold: int = 0
    revenue: int = 0


@dataclass
class _DailyAccumulator:
    order_ids: set[str]
    units_sold: int = 0
    revenue: int = 0


def _parse_row(row: dict[str, str | None], row_number: int) -> SalesRecord:
    order_id = (row.get("order_id") or "").strip()
    product_id = (row.get("product_id") or "").strip()
    product_name = (row.get("product_name") or "").strip()
    category = (row.get("category") or "").strip() or "Chưa phân loại"
    raw_date = (row.get("order_date") or "").strip()
    raw_qty = (row.get("quantity") or "").strip()
    raw_price = (row.get("unit_price") or "").strip()

    if not order_id or not product_id or not product_name:
        raise InvalidSalesDataError(
            f"Bản ghi dòng {row_number} thiếu mã đơn hàng hoặc thông tin sản phẩm."
        )

    try:
        parsed_date = date.fromisoformat(raw_date)
    except ValueError as exc:
        raise InvalidSalesDataError(
            f"Bản ghi dòng {row_number} có ngày giao dịch không hợp lệ."
        ) from exc

    try:
        quantity = int(raw_qty)
    except ValueError as exc:
        raise InvalidSalesDataError(
            f"Bản ghi dòng {row_number} có số lượng không phải số nguyên."
        ) from exc

    if quantity <= 0:
        raise InvalidSalesDataError(
            f"Bản ghi dòng {row_number} phải có số lượng lớn hơn 0."
        )

    try:
        unit_price = Decimal(raw_price)
    except InvalidOperation as exc:
        raise InvalidSalesDataError(
            f"Bản ghi dòng {row_number} có đơn giá không hợp lệ."
        ) from exc

    if not unit_price.is_finite() or unit_price < 0:
        raise InvalidSalesDataError(
            f"Bản ghi dòng {row_number} có đơn giá âm hoặc không xác định."
        )

    return SalesRecord(
        order_id=order_id,
        order_date=parsed_date,
        product_id=product_id,
        product_name=product_name,
        category=category,
        quantity=quantity,
        unit_price=unit_price,
        channel=(row.get("channel") or "").strip() or None,
    )


def load_sales_records(csv_path: Path) -> list[SalesRecord]:
    """Read and validate demo sales records from CSV without exposing file paths."""
    if not csv_path.is_file():
        raise DataSourceUnavailableError()

    try:
        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise InvalidSalesDataError("Tệp dữ liệu bán hàng thiếu dòng tiêu đề cột.")

            headers = {name.strip() for name in reader.fieldnames if name}
            if not REQUIRED_COLUMNS.issubset(headers):
                raise InvalidSalesDataError(
                    "Tệp dữ liệu bán hàng thiếu cột bắt buộc theo chuẩn dữ liệu."
                )

            records: list[SalesRecord] = []
            for idx, raw_row in enumerate(reader, start=2):
                # Skip completely blank trailing lines cleanly
                if not any((val or "").strip() for val in raw_row.values()):
                    continue
                records.append(_parse_row(raw_row, idx))
            return records
    except (InvalidSalesDataError, DataSourceUnavailableError):
        raise
    except OSError as exc:
        raise DataSourceUnavailableError() from exc


def build_dashboard_summary(
    csv_path: Path,
    top_limit: int = 5,
) -> DashboardSummaryResponse:
    """Aggregate KPI totals and top-selling products from demo sales CSV."""
    records = load_sales_records(csv_path)
    if not records:
        return DashboardSummaryResponse(
            date_range=None,
            total_revenue=0,
            total_orders=0,
            total_units_sold=0,
            total_records=0,
            top_products=[],
        )

    total_revenue = 0
    total_units_sold = 0
    unique_orders: set[str] = set()
    min_date = records[0].order_date
    max_date = records[0].order_date
    product_stats: dict[str, _ProductAccumulator] = {}

    for rec in records:
        line_rev = rec.line_revenue
        total_revenue += line_rev
        total_units_sold += rec.quantity
        unique_orders.add(rec.order_id)

        if rec.order_date < min_date:
            min_date = rec.order_date
        if rec.order_date > max_date:
            max_date = rec.order_date

        acc = product_stats.get(rec.product_id)
        if acc is None:
            acc = _ProductAccumulator(
                product_id=rec.product_id,
                product_name=rec.product_name,
                category=rec.category,
            )
            product_stats[rec.product_id] = acc
        acc.units_sold += rec.quantity
        acc.revenue += line_rev

    ranked_products = sorted(
        product_stats.values(),
        key=lambda item: (-item.revenue, -item.units_sold, item.product_name),
    )[:top_limit]

    top_products = [
        TopProductItem(
            rank=index,
            product_id=item.product_id,
            product_name=item.product_name,
            category=item.category,
            units_sold=item.units_sold,
            revenue=item.revenue,
        )
        for index, item in enumerate(ranked_products, start=1)
    ]

    return DashboardSummaryResponse(
        date_range=DateRange(start_date=min_date, end_date=max_date),
        total_revenue=total_revenue,
        total_orders=len(unique_orders),
        total_units_sold=total_units_sold,
        total_records=len(records),
        top_products=top_products,
    )


def build_revenue_trend(
    csv_path: Path,
    days: int | None = None,
) -> RevenueTrendResponse:
    """Aggregate chronological daily revenue, order counts, and units sold."""
    records = load_sales_records(csv_path)
    if not records:
        return RevenueTrendResponse(date_range=None, points=[])

    daily_stats: dict[date, _DailyAccumulator] = defaultdict(
        lambda: _DailyAccumulator(order_ids=set())
    )

    for rec in records:
        bucket = daily_stats[rec.order_date]
        bucket.order_ids.add(rec.order_id)
        bucket.units_sold += rec.quantity
        bucket.revenue += rec.line_revenue

    sorted_dates = sorted(daily_stats.keys())
    if days is not None:
        sorted_dates = sorted_dates[-days:]

    points = [
        RevenueTrendPoint(
            date=day,
            revenue=daily_stats[day].revenue,
            orders_count=len(daily_stats[day].order_ids),
            units_sold=daily_stats[day].units_sold,
        )
        for day in sorted_dates
    ]

    date_range = (
        DateRange(start_date=points[0].date, end_date=points[-1].date)
        if points
        else None
    )

    return RevenueTrendResponse(date_range=date_range, points=points)
