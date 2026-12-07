from __future__ import annotations

import csv
import json
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

from app.data_pipeline.schemas import DataClassification, RejectedRecord

REQUIRED_COLUMNS = frozenset(
    {
        "order_id",
        "order_date",
        "product_id",
        "product_name",
        "quantity",
        "unit_price",
    }
)

# Explicit mapping from common retail source headers to canonical internal fields.
CANONICAL_FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "transaction_id": ("transaction_id", "tx_id", "line_id"),
    "order_id": ("order_id", "invoiceno", "invoice_no", "order_no"),
    "order_date": (
        "order_date",
        "transaction_date",
        "invoicedate",
        "invoice_date",
        "date",
    ),
    "product_id": ("product_id", "stockcode", "stock_code", "sku"),
    "product_name": ("product_name", "description", "item_name", "product"),
    "category": ("category", "product_category", "nhom_hang"),
    "quantity": ("quantity", "qty"),
    "unit_price": ("unit_price", "price", "unitprice"),
    "line_revenue": ("line_revenue",),
    "currency": ("currency", "curr"),
    "order_status": ("order_status", "status", "is_cancelled"),
    "channel": ("channel", "store", "branch"),
}

CANCELLED_STATUS_VALUES = frozenset(
    {
        "cancelled",
        "canceled",
        "void",
        "refund",
        "returned",
        "hủy",
        "đã hủy",
        "hoàn trả",
        "true",
        "1",
    }
)

MIN_VALID_DATE = date(2000, 1, 1)

SILVER_ASSUMPTIONS: tuple[str, ...] = (
    "ASSUMPTION: Số lượng bán phải là số nguyên > 0; giá trị âm bị cách ly (NEGATIVE_QUANTITY_UNCONFIRMED_RETURN), không tự xóa.",
    "ASSUMPTION: Giao dịch có trạng thái hủy/hoàn trả (CANCELLED_TRANSACTION) bị tách khỏi doanh thu bán hàng bình thường.",
    "ASSUMPTION: Không tự quy đổi tiền tệ (ví dụ GBP -> VND) khi thiếu tỷ giá chính thức; tập dữ liệu trộn nhiều tiền tệ bị chặn publish Gold.",
    "ASSUMPTION: Cặp (order_id, product_id) được coi là duy nhất trong mỗi đơn hàng; bản ghi lặp bị tách vào rejected_records.",
    "ASSUMPTION: Đơn giá bằng 0 được gắn cảnh báo ZERO_PRICE_PROMO_WARNING nhưng vẫn giữ hợp lệ (hàng khuyến mãi); đơn giá âm bị từ chối.",
)


@dataclass(frozen=True)
class CleanSalesRow:
    """Normalized sales line item ready for Silver Parquet storage."""

    transaction_id: str
    order_id: str
    order_date: date
    product_id: str
    product_name: str
    category: str
    channel: str
    currency: str
    quantity: int
    unit_price: Decimal
    line_revenue: int
    bronze_batch_id: str
    data_classification: DataClassification
    source_row_number: int


@dataclass(frozen=True)
class ValidationOutcome:
    """Split of valid normalized rows, quarantined rejected rows, and counts."""

    input_row_count: int
    valid_rows: list[CleanSalesRow]
    rejected_rows: list[RejectedRecord]
    error_breakdown: dict[str, int]
    warning_breakdown: dict[str, int]
    currencies_detected: list[str]
    excluded_cancelled_count: int
    missing_columns: list[str]


def _build_header_map(fieldnames: list[str]) -> dict[str, str]:
    """Map canonical field name -> actual CSV header column name."""
    normalized_lookup = {
        col.strip().lower().replace(" ", "_"): col for col in fieldnames if col
    }
    resolved: dict[str, str] = {}
    for canonical, aliases in CANONICAL_FIELD_ALIASES.items():
        for alias in aliases:
            if alias in normalized_lookup:
                resolved[canonical] = normalized_lookup[alias]
                break
    return resolved


def _get_field(
    raw_row: dict[str, str | None],
    header_map: dict[str, str],
    canonical: str,
) -> str:
    col = header_map.get(canonical)
    if col is None:
        return ""
    return (raw_row.get(col) or "").strip()


def _parse_date(raw_date: str) -> date | None:
    if not raw_date:
        return None
    try:
        return date.fromisoformat(raw_date)
    except ValueError:
        pass
    try:
        return datetime.fromisoformat(raw_date.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _make_rejection(
    row_number: int,
    error_code: str,
    error_reason: str,
    raw_row: dict[str, str | None],
    header_map: dict[str, str],
) -> RejectedRecord:
    return RejectedRecord(
        row_number=row_number,
        error_code=error_code,
        error_reason=error_reason,
        raw_order_id=_get_field(raw_row, header_map, "order_id") or None,
        raw_product_id=_get_field(raw_row, header_map, "product_id") or None,
        raw_payload_json=json.dumps(raw_row, ensure_ascii=False),
    )


def validate_and_clean_bronze_csv(
    raw_csv_path: Path,
    bronze_batch_id: str,
    data_classification: DataClassification,
    default_currency: str = "VND",
) -> ValidationOutcome:
    """Validate and normalize raw Bronze CSV rows without modifying the source file."""
    valid_rows: list[CleanSalesRow] = []
    rejected_rows: list[RejectedRecord] = []
    error_counts: Counter[str] = Counter()
    warning_counts: Counter[str] = Counter()
    seen_order_products: set[tuple[str, str]] = set()
    currencies_set: set[str] = set()
    excluded_cancelled_count = 0
    input_row_count = 0

    with raw_csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            return ValidationOutcome(
                input_row_count=0,
                valid_rows=[],
                rejected_rows=[],
                error_breakdown={"MISSING_HEADER": 1},
                warning_breakdown={},
                currencies_detected=[],
                excluded_cancelled_count=0,
                missing_columns=sorted(REQUIRED_COLUMNS),
            )

        header_map = _build_header_map(list(reader.fieldnames))
        missing_columns = sorted(REQUIRED_COLUMNS - set(header_map.keys()))
        if missing_columns:
            return ValidationOutcome(
                input_row_count=0,
                valid_rows=[],
                rejected_rows=[],
                error_breakdown={"MISSING_REQUIRED_COLUMNS": 1},
                warning_breakdown={},
                currencies_detected=[],
                excluded_cancelled_count=0,
                missing_columns=missing_columns,
            )

        has_currency_column = "currency" in header_map

        for row_number, raw_row in enumerate(reader, start=2):
            if not any((val or "").strip() for val in raw_row.values()):
                continue

            input_row_count += 1
            transaction_id = (
                _get_field(raw_row, header_map, "transaction_id")
                or f"{bronze_batch_id}:R{row_number}"
            )
            order_id = _get_field(raw_row, header_map, "order_id")
            product_id = _get_field(raw_row, header_map, "product_id")
            product_name = _get_field(raw_row, header_map, "product_name")
            category = _get_field(raw_row, header_map, "category") or "Chưa phân loại"
            channel = _get_field(raw_row, header_map, "channel") or "Không xác định"
            order_status = _get_field(raw_row, header_map, "order_status").lower()
            raw_date = _get_field(raw_row, header_map, "order_date")
            raw_qty = _get_field(raw_row, header_map, "quantity")
            raw_price = _get_field(raw_row, header_map, "unit_price")
            raw_currency = _get_field(raw_row, header_map, "currency").upper()

            if order_status in CANCELLED_STATUS_VALUES:
                code = "CANCELLED_TRANSACTION"
                error_counts[code] += 1
                excluded_cancelled_count += 1
                rejected_rows.append(
                    _make_rejection(
                        row_number,
                        code,
                        "Giao dịch hủy/hoàn trả được tách riêng, không tính vào doanh thu bán hàng bình thường.",
                        raw_row,
                        header_map,
                    )
                )
                continue

            if not order_id or not product_id or not product_name:
                code = "MISSING_REQUIRED_FIELD"
                error_counts[code] += 1
                rejected_rows.append(
                    _make_rejection(
                        row_number,
                        code,
                        "Thiếu mã đơn hàng, mã sản phẩm hoặc tên sản phẩm.",
                        raw_row,
                        header_map,
                    )
                )
                continue

            if has_currency_column and not raw_currency:
                code = "MISSING_CURRENCY"
                error_counts[code] += 1
                rejected_rows.append(
                    _make_rejection(
                        row_number,
                        code,
                        "Cột tiền tệ có mặt trong nguồn nhưng bị bỏ trống.",
                        raw_row,
                        header_map,
                    )
                )
                continue

            currency = raw_currency if has_currency_column else default_currency

            parsed_date = _parse_date(raw_date)
            if parsed_date is None or parsed_date < MIN_VALID_DATE:
                code = "INVALID_DATE"
                error_counts[code] += 1
                rejected_rows.append(
                    _make_rejection(
                        row_number,
                        code,
                        "Ngày giao dịch không đúng định dạng ISO hợp lệ (>= 2000-01-01).",
                        raw_row,
                        header_map,
                    )
                )
                continue

            try:
                quantity = int(raw_qty)
            except ValueError:
                code = "INVALID_QUANTITY"
                error_counts[code] += 1
                rejected_rows.append(
                    _make_rejection(
                        row_number,
                        code,
                        "Số lượng không phải số nguyên hợp lệ.",
                        raw_row,
                        header_map,
                    )
                )
                continue

            if quantity < 0:
                code = "NEGATIVE_QUANTITY_UNCONFIRMED_RETURN"
                error_counts[code] += 1
                rejected_rows.append(
                    _make_rejection(
                        row_number,
                        code,
                        "Số lượng âm (nghi vấn hoàn trả/điều chỉnh) được cách ly, không tự ý xóa khi chưa xác nhận nghiệp vụ.",
                        raw_row,
                        header_map,
                    )
                )
                continue

            if quantity == 0:
                code = "INVALID_QUANTITY"
                error_counts[code] += 1
                rejected_rows.append(
                    _make_rejection(
                        row_number,
                        code,
                        "Số lượng phải lớn hơn 0.",
                        raw_row,
                        header_map,
                    )
                )
                continue

            try:
                unit_price = Decimal(raw_price)
            except InvalidOperation:
                code = "INVALID_UNIT_PRICE"
                error_counts[code] += 1
                rejected_rows.append(
                    _make_rejection(
                        row_number,
                        code,
                        "Đơn giá không phải giá trị số hợp lệ.",
                        raw_row,
                        header_map,
                    )
                )
                continue

            if not unit_price.is_finite() or unit_price < 0:
                code = "INVALID_UNIT_PRICE"
                error_counts[code] += 1
                rejected_rows.append(
                    _make_rejection(
                        row_number,
                        code,
                        "Đơn giá âm hoặc không xác định.",
                        raw_row,
                        header_map,
                    )
                )
                continue

            dedup_key = (order_id, product_id)
            if dedup_key in seen_order_products:
                code = "DUPLICATE_LINE_ITEM"
                error_counts[code] += 1
                rejected_rows.append(
                    _make_rejection(
                        row_number,
                        code,
                        "Bản ghi trùng cặp (order_id, product_id) trong cùng batch.",
                        raw_row,
                        header_map,
                    )
                )
                continue
            seen_order_products.add(dedup_key)

            if unit_price == 0:
                warning_counts["ZERO_PRICE_PROMO_WARNING"] += 1

            currencies_set.add(currency)
            quantized_price = unit_price.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            raw_line_rev = _get_field(raw_row, header_map, "line_revenue")
            if raw_line_rev:
                try:
                    parsed_line_rev = Decimal(raw_line_rev)
                    if not parsed_line_rev.is_finite() or parsed_line_rev < 0 or parsed_line_rev != parsed_line_rev.to_integral_value():
                        raise ValueError("invalid line_revenue")
                    line_revenue = int(parsed_line_rev)
                except (InvalidOperation, ValueError):
                    code = "INVALID_LINE_REVENUE"
                    error_counts[code] += 1
                    rejected_rows.append(
                        _make_rejection(
                            row_number,
                            code,
                            "Thành tiền dòng (line_revenue) không phải số nguyên không âm hợp lệ.",
                            raw_row,
                            header_map,
                        )
                    )
                    continue
            else:
                line_revenue = int(
                    (Decimal(quantity) * unit_price).quantize(
                        Decimal("1"),
                        rounding=ROUND_HALF_UP,
                    )
                )

            valid_rows.append(
                CleanSalesRow(
                    transaction_id=transaction_id,
                    order_id=order_id,
                    order_date=parsed_date,
                    product_id=product_id,
                    product_name=product_name,
                    category=category,
                    channel=channel,
                    currency=currency,
                    quantity=quantity,
                    unit_price=quantized_price,
                    line_revenue=line_revenue,
                    bronze_batch_id=bronze_batch_id,
                    data_classification=data_classification,
                    source_row_number=row_number,
                )
            )

    return ValidationOutcome(
        input_row_count=input_row_count,
        valid_rows=valid_rows,
        rejected_rows=rejected_rows,
        error_breakdown=dict(sorted(error_counts.items())),
        warning_breakdown=dict(sorted(warning_counts.items())),
        currencies_detected=sorted(currencies_set),
        excluded_cancelled_count=excluded_cancelled_count,
        missing_columns=[],
    )
