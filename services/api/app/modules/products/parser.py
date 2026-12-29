from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import hashlib
import io
import os
import re

from app.core.errors import InvalidProductDataError, PayloadTooLargeError
from app.modules.products.schemas import (
    ProductImportErrorItem,
    ProductImportWarning,
    ProductPreviewRow,
    ProductRowAction,
    ProductStatus,
    format_conversion_factor,
    format_decimal_amount,
    parse_unit_conversion_factor,
    MAX_MONETARY_AMOUNT,
)
from app.modules.sales.profiles import SalesSourceProfile

MAX_PRODUCT_CSV_BYTES = 2 * 1024 * 1024
MAX_PRODUCT_CSV_ROWS = 10_000
MAX_PRODUCT_JSON_PREVIEW_BYTES = 2_621_440
MAX_PRODUCT_JSON_COMMAND_BYTES = 65_536
MAX_PRODUCT_PREVIEW_SAMPLE_ROWS = 100


@dataclass(frozen=True)
class ExistingProductSnapshot:
    """Minimal projection of an existing catalog product for duplicate/repair/conflict checks."""

    external_product_id: str
    product_name: str
    category_normalized: str
    unit: str | None
    selling_price: Decimal | None
    cost_price: Decimal | None
    currency: str
    reorder_point: int | None
    status: ProductStatus
    on_hand_quantity: int
    data_classification: str
    purchase_unit: str | None = None
    unit_conversion_factor: Decimal = Decimal("1.0000")


def sanitize_csv_filename(raw_filename: str) -> str:
    """Strip directories/control characters to produce a safe audit filename."""
    cleaned = _CTRL_CHARS_RE.sub("", raw_filename or "").strip()
    base = os.path.basename(cleaned.replace("\\", "/")).strip()
    if not base:
        raise InvalidProductDataError("Tên tệp CSV không hợp lệ.")
    if not base.lower().endswith(".csv"):
        raise InvalidProductDataError("Hệ thống chỉ chấp nhận tệp định dạng CSV (.csv).")
    return base[:255]


def normalize_category_key(value: str) -> str:
    """Normalize category name case-insensitively and whitespace-collapsed."""
    return " ".join(value.strip().split()).casefold()

_CTRL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_EXTERNAL_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_STRICT_INT_RE = re.compile(r"^[+-]?\d+$")

_COLUMN_ALIASES: dict[str, str] = {
    "product_id": "product_id",
    "ma_san_pham": "product_id",
    "sku": "product_id",
    "stockcode": "product_id",
    "product_name": "product_name",
    "ten_san_pham": "product_name",
    "description": "product_name",
    "category": "category",
    "danh_muc": "category",
    "parent_category": "parent_category",
    "danh_muc_cha": "parent_category",
    "unit": "unit",
    "don_vi": "unit",
    "don_vi_ban": "unit",
    "purchase_unit": "purchase_unit",
    "don_vi_nhap": "purchase_unit",
    "unit_conversion_factor": "unit_conversion_factor",
    "he_so_quy_doi": "unit_conversion_factor",
    "selling_price": "selling_price",
    "list_price": "selling_price",
    "unit_price": "selling_price",
    "gia_ban": "selling_price",
    "gia_niem_yet": "selling_price",
    "cost_price": "cost_price",
    "gia_von": "cost_price",
    "currency": "currency",
    "tien_te": "currency",
    "initial_stock": "initial_stock",
    "stock": "initial_stock",
    "ton_kho": "initial_stock",
    "on_hand": "initial_stock",
    "reorder_point": "reorder_point",
    "reorder_level": "reorder_point",
    "muc_toi_thieu": "reorder_point",
    "status": "status",
    "trang_thai": "status",
    "is_active": "status",
}

REQUIRED_PRODUCT_COLUMNS = frozenset({"product_id", "product_name"})


@dataclass(frozen=True)
class ParsedProductRow:
    """Normalized valid product row extracted from CSV."""

    row_number: int
    external_product_id: str
    product_name: str
    category: str
    category_normalized: str
    unit: str | None
    selling_price: Decimal | None
    cost_price: Decimal | None
    currency: str
    initial_stock: int
    reorder_point: int | None
    status: ProductStatus
    parent_category: str | None = None
    purchase_unit: str | None = None
    unit_conversion_factor: Decimal = Decimal("1.0000")


@dataclass(frozen=True)
class ClassifiedParsedProduct:
    """Parsed product row paired with catalog comparison classification."""

    item: ParsedProductRow
    action: ProductRowAction


@dataclass(frozen=True)
class ProductCsvParseResult:
    """Complete deterministic parse + duplicate/repair/conflict classification result."""

    sanitized_filename: str
    raw_bytes: bytes
    file_checksum_sha256: str
    file_size_bytes: int
    total_rows: int
    valid_rows: int
    error_rows: int
    classified_rows: tuple[ClassifiedParsedProduct, ...]
    preview_rows: tuple[ProductPreviewRow, ...]
    errors: tuple[ProductImportErrorItem, ...]
    warnings: tuple[ProductImportWarning, ...]
    new_products_count: int
    repaired_products_count: int
    duplicate_products_count: int
    conflict_products_count: int
    can_commit: bool
    has_cost_column: bool = True


def _parse_optional_decimal(
    raw: str,
    *,
    field_name: str,
    label: str,
    row_number: int,
    product_id_ref: str | None,
) -> tuple[Decimal | None, ProductImportErrorItem | None]:
    trimmed = raw.strip()
    if not trimmed:
        return None, None
    try:
        dec = Decimal(trimmed)
    except InvalidOperation:
        return None, ProductImportErrorItem(
            row_number=row_number,
            field_name=field_name,
            error_code="INVALID_DECIMAL_PRICE",
            message=f"{label} không phải số hợp lệ.",
            product_id_ref=product_id_ref,
        )
    if not dec.is_finite() or dec < 0:
        return None, ProductImportErrorItem(
            row_number=row_number,
            field_name=field_name,
            error_code="INVALID_PRICE_NEGATIVE",
            message=f"{label} không được nhỏ hơn 0.",
            product_id_ref=product_id_ref,
        )
    if dec > MAX_MONETARY_AMOUNT:
        return None, ProductImportErrorItem(
            row_number=row_number,
            field_name=field_name,
            error_code="INVALID_PRICE_RANGE",
            message=f"{label} vượt quá giới hạn cho phép.",
            product_id_ref=product_id_ref,
        )
    exponent = dec.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -2:
        return None, ProductImportErrorItem(
            row_number=row_number,
            field_name=field_name,
            error_code="INVALID_PRICE_PRECISION",
            message=f"{label} chỉ hỗ trợ tối đa 2 chữ số thập phân.",
            product_id_ref=product_id_ref,
        )
    return dec.quantize(Decimal("0.01")), None


def _parse_optional_nonneg_int(
    raw: str,
    *,
    field_name: str,
    label: str,
    default: int | None,
    row_number: int,
    product_id_ref: str | None,
) -> tuple[int | None, ProductImportErrorItem | None]:
    trimmed = raw.strip()
    if not trimmed:
        return default, None
    if not _STRICT_INT_RE.fullmatch(trimmed):
        return None, ProductImportErrorItem(
            row_number=row_number,
            field_name=field_name,
            error_code="INVALID_INTEGER",
            message=f"{label} phải là số nguyên không âm.",
            product_id_ref=product_id_ref,
        )
    parsed = int(trimmed)
    if parsed < 0 or parsed > 1_000_000:
        return None, ProductImportErrorItem(
            row_number=row_number,
            field_name=field_name,
            error_code="INVALID_QUANTITY_RANGE",
            message=f"{label} phải nằm trong khoảng từ 0 đến 1.000.000.",
            product_id_ref=product_id_ref,
        )
    return parsed, None


def _parse_status(
    raw: str,
    *,
    row_number: int,
    product_id_ref: str | None,
) -> tuple[ProductStatus | None, ProductImportErrorItem | None]:
    trimmed = raw.strip()
    if not trimmed:
        return "ACTIVE", None
    norm = trimmed.casefold()
    if norm in {"active", "đang bán", "dang ban", "đang kinh doanh", "dang kinh doanh", "1", "true"}:
        return "ACTIVE", None
    if norm in {"inactive", "ngừng bán", "ngung ban", "ngừng kinh doanh", "ngung kinh doanh", "0", "false"}:
        return "INACTIVE", None
    return None, ProductImportErrorItem(
        row_number=row_number,
        field_name="status",
        error_code="INVALID_PRODUCT_STATUS",
        message="Trạng thái sản phẩm chỉ nhận giá trị Đang bán hoặc Ngừng bán.",
        product_id_ref=product_id_ref,
    )


def classify_existing_product_row(
    row: ParsedProductRow,
    existing: ExistingProductSnapshot,
    *,
    profile_classification: str,
    has_cost_column: bool = True,
) -> ProductRowAction:
    """Classify an imported product row against existing catalog safely (exact skip, controlled repair, or conflict)."""
    unit_matches = (row.unit is None and existing.unit is None) or (row.unit == existing.unit)
    purchase_unit_matches = (
        row.purchase_unit is None and existing.purchase_unit is None
    ) or (row.purchase_unit == existing.purchase_unit)
    cost_matches = (not has_cost_column) or (row.cost_price == existing.cost_price)
    exact_match = (
        row.product_name == existing.product_name
        and row.category_normalized == existing.category_normalized
        and row.selling_price == existing.selling_price
        and cost_matches
        and row.currency == existing.currency
        and row.reorder_point == existing.reorder_point
        and row.status == existing.status
        and (row.unit is None or unit_matches)
        and (row.purchase_unit is None or purchase_unit_matches)
        and (row.unit_conversion_factor == existing.unit_conversion_factor)
        and (row.initial_stock == 0 or row.initial_stock == existing.on_hand_quantity)
    )
    if exact_match:
        return "DUPLICATE_SKIP"

    # Controlled repair ONLY when existing & current profile are DEMO_SYNTHETIC_DATA and non-null confirmed fields match.
    if (
        existing.data_classification != "DEMO_SYNTHETIC_DATA"
        or profile_classification != "DEMO_SYNTHETIC_DATA"
    ):
        return "CONFLICT"

    identity_ok = (
        row.product_name == existing.product_name
        and row.category_normalized == existing.category_normalized
        and row.currency == existing.currency
        and (row.initial_stock == 0 or row.initial_stock == existing.on_hand_quantity)
    )
    if not identity_ok:
        return "CONFLICT"

    if existing.selling_price is not None and row.selling_price != existing.selling_price:
        return "CONFLICT"
    if has_cost_column and existing.cost_price is not None and row.cost_price != existing.cost_price:
        return "CONFLICT"
    if existing.reorder_point is not None and row.reorder_point != existing.reorder_point:
        return "CONFLICT"
    if existing.unit is not None and row.unit is not None and row.unit != existing.unit:
        return "CONFLICT"
    # If selling_price was already confirmed (non-null), do not overwrite product status silently.
    if existing.selling_price is not None and row.status != existing.status:
        return "CONFLICT"

    has_repairable_gap = (
        (existing.selling_price is None and row.selling_price is not None)
        or (existing.cost_price is None and row.cost_price is not None)
        or (existing.reorder_point is None and row.reorder_point is not None)
        or (existing.unit is None and row.unit is not None)
        or (existing.purchase_unit is None and row.purchase_unit is not None)
        or (existing.selling_price is None and row.status != existing.status)
    )
    return "REPAIR_UPDATE" if has_repairable_gap else "CONFLICT"


def parse_and_validate_product_csv(
    *,
    filename: str,
    csv_text: str,
    profile: SalesSourceProfile,
    existing_products: dict[str, ExistingProductSnapshot] | None = None,
) -> ProductCsvParseResult:
    """Parse, validate, and classify a product catalog & initial stock CSV payload."""
    sanitized_filename = sanitize_csv_filename(filename)
    if not csv_text or not csv_text.strip():
        raise InvalidProductDataError("Tệp CSV sản phẩm đang trống.")

    raw_bytes = csv_text.encode("utf-8")
    if len(raw_bytes) > MAX_PRODUCT_CSV_BYTES:
        raise PayloadTooLargeError("Dung lượng tệp CSV vượt quá giới hạn 2 MiB.")

    checksum = hashlib.sha256(raw_bytes).hexdigest()
    cleaned_text = csv_text.lstrip("\ufeff")

    reader = csv.reader(io.StringIO(cleaned_text))
    try:
        raw_headers = next(reader)
    except StopIteration:
        raise InvalidProductDataError("Tệp CSV thiếu dòng tiêu đề cột.") from None

    header_map: dict[int, str] = {}
    seen_canonical: set[str] = set()
    for idx, raw_col in enumerate(raw_headers):
        normalized_col = raw_col.strip().casefold().replace(" ", "_")
        canonical = _COLUMN_ALIASES.get(normalized_col)
        if canonical:
            if canonical in seen_canonical:
                raise InvalidProductDataError(
                    "Tệp CSV chứa các cột trùng lặp cùng ý nghĩa sau khi chuẩn hóa."
                )
            header_map[idx] = canonical
            seen_canonical.add(canonical)

    missing_required = sorted(REQUIRED_PRODUCT_COLUMNS - seen_canonical)
    if missing_required:
        raise InvalidProductDataError(
            "Tệp CSV thiếu cột bắt buộc: mã sản phẩm và tên sản phẩm."
        )

    existing_map = existing_products or {}
    errors: list[ProductImportErrorItem] = []
    parsed_valid: list[ParsedProductRow] = []
    seen_ids_in_file: dict[str, int] = {}
    total_rows = 0
    missing_price_rows = 0
    missing_cost_rows = 0

    for row_number, raw_cells in enumerate(reader, start=2):
        if not any(cell.strip() for cell in raw_cells):
            continue
        total_rows += 1
        if total_rows > MAX_PRODUCT_CSV_ROWS:
            raise PayloadTooLargeError(
                f"Tệp CSV vượt quá giới hạn tối đa {MAX_PRODUCT_CSV_ROWS:,} dòng dữ liệu."
            )

        fields: dict[str, str] = {}
        for idx, canonical in header_map.items():
            fields[canonical] = raw_cells[idx] if idx < len(raw_cells) else ""

        raw_pid = fields.get("product_id", "").strip()
        raw_pname = fields.get("product_name", "")
        raw_category = fields.get("category", "")
        raw_unit = fields.get("unit", "")

        row_errors: list[ProductImportErrorItem] = []

        if not raw_pid:
            row_errors.append(
                ProductImportErrorItem(
                    row_number=row_number,
                    field_name="product_id",
                    error_code="MISSING_REQUIRED_FIELD",
                    message="Thiếu mã sản phẩm.",
                )
            )
        elif _CTRL_CHARS_RE.search(raw_pid) or not _EXTERNAL_ID_RE.fullmatch(raw_pid):
            row_errors.append(
                ProductImportErrorItem(
                    row_number=row_number,
                    field_name="product_id",
                    error_code="INVALID_PRODUCT_ID",
                    message="Mã sản phẩm chứa ký tự không hợp lệ.",
                    product_id_ref=raw_pid[:128],
                )
            )
        elif raw_pid in seen_ids_in_file:
            first_row = seen_ids_in_file[raw_pid]
            row_errors.append(
                ProductImportErrorItem(
                    row_number=row_number,
                    field_name="product_id",
                    error_code="DUPLICATE_PRODUCT_IN_FILE",
                    message=f"Mã sản phẩm bị lặp lại trong tệp (đã xuất hiện ở dòng {first_row}).",
                    product_id_ref=raw_pid,
                )
            )
        else:
            seen_ids_in_file[raw_pid] = row_number

        pid_ref = raw_pid[:128] if raw_pid else None

        if _CTRL_CHARS_RE.search(raw_pname):
            row_errors.append(
                ProductImportErrorItem(
                    row_number=row_number,
                    field_name="product_name",
                    error_code="INVALID_CHARACTER",
                    message="Tên sản phẩm chứa ký tự điều khiển không hợp lệ.",
                    product_id_ref=pid_ref,
                )
            )
        clean_name = " ".join(raw_pname.strip().split())
        if len(clean_name) < 2 or len(clean_name) > 255:
            row_errors.append(
                ProductImportErrorItem(
                    row_number=row_number,
                    field_name="product_name",
                    error_code="MISSING_REQUIRED_FIELD" if not clean_name else "INVALID_LENGTH",
                    message="Tên sản phẩm cần từ 2 đến 255 ký tự.",
                    product_id_ref=pid_ref,
                )
            )

        if _CTRL_CHARS_RE.search(raw_category):
            row_errors.append(
                ProductImportErrorItem(
                    row_number=row_number,
                    field_name="category",
                    error_code="INVALID_CHARACTER",
                    message="Danh mục chứa ký tự không hợp lệ.",
                    product_id_ref=pid_ref,
                )
            )
        clean_category = " ".join(raw_category.strip().split()) or "Chưa phân loại"
        if len(clean_category) > 120:
            row_errors.append(
                ProductImportErrorItem(
                    row_number=row_number,
                    field_name="category",
                    error_code="INVALID_LENGTH",
                    message="Tên danh mục không được vượt quá 120 ký tự.",
                    product_id_ref=pid_ref,
                )
            )

        if _CTRL_CHARS_RE.search(raw_unit):
            row_errors.append(
                ProductImportErrorItem(
                    row_number=row_number,
                    field_name="unit",
                    error_code="INVALID_CHARACTER",
                    message="Đơn vị tính chứa ký tự không hợp lệ.",
                    product_id_ref=pid_ref,
                )
            )
        clean_unit = " ".join(raw_unit.strip().split()) or None
        if clean_unit and len(clean_unit) > 32:
            row_errors.append(
                ProductImportErrorItem(
                    row_number=row_number,
                    field_name="unit",
                    error_code="INVALID_LENGTH",
                    message="Đơn vị tính không được vượt quá 32 ký tự.",
                    product_id_ref=pid_ref,
                )
            )

        raw_currency = fields.get("currency", "").strip().upper() or profile.currency
        if raw_currency != "VND":
            row_errors.append(
                ProductImportErrorItem(
                    row_number=row_number,
                    field_name="currency",
                    error_code="UNSUPPORTED_CURRENCY",
                    message="Hệ thống chỉ hỗ trợ tiền tệ VND, không tự quy đổi ngoại tệ.",
                    product_id_ref=pid_ref,
                )
            )

        selling_price, sell_err = _parse_optional_decimal(
            fields.get("selling_price", ""),
            field_name="selling_price",
            label="Giá bán",
            row_number=row_number,
            product_id_ref=pid_ref,
        )
        if sell_err is not None:
            row_errors.append(sell_err)

        cost_price, cost_err = _parse_optional_decimal(
            fields.get("cost_price", ""),
            field_name="cost_price",
            label="Giá vốn",
            row_number=row_number,
            product_id_ref=pid_ref,
        )
        if cost_err is not None:
            row_errors.append(cost_err)

        initial_stock, stock_err = _parse_optional_nonneg_int(
            fields.get("initial_stock", ""),
            field_name="initial_stock",
            label="Tồn kho",
            default=0,
            row_number=row_number,
            product_id_ref=pid_ref,
        )
        if stock_err is not None:
            row_errors.append(stock_err)

        reorder_point, reorder_err = _parse_optional_nonneg_int(
            fields.get("reorder_point", ""),
            field_name="reorder_point",
            label="Ngưỡng tồn tối thiểu",
            default=None,
            row_number=row_number,
            product_id_ref=pid_ref,
        )
        if reorder_err is not None:
            row_errors.append(reorder_err)

        status_val, status_err = _parse_status(
            fields.get("status", ""),
            row_number=row_number,
            product_id_ref=pid_ref,
        )
        if status_err is not None:
            row_errors.append(status_err)

        raw_parent_cat = fields.get("parent_category", "")
        if _CTRL_CHARS_RE.search(raw_parent_cat):
            row_errors.append(
                ProductImportErrorItem(
                    row_number=row_number,
                    field_name="parent_category",
                    error_code="INVALID_CHARACTER",
                    message="Danh mục cha chứa ký tự không hợp lệ.",
                    product_id_ref=pid_ref,
                )
            )
        clean_parent_cat = " ".join(raw_parent_cat.strip().split()) or None
        if clean_parent_cat and len(clean_parent_cat) > 120:
            row_errors.append(
                ProductImportErrorItem(
                    row_number=row_number,
                    field_name="parent_category",
                    error_code="INVALID_LENGTH",
                    message="Tên danh mục cha không được vượt quá 120 ký tự.",
                    product_id_ref=pid_ref,
                )
            )
        if clean_parent_cat and normalize_category_key(clean_parent_cat) == normalize_category_key(clean_category):
            row_errors.append(
                ProductImportErrorItem(
                    row_number=row_number,
                    field_name="parent_category",
                    error_code="CATEGORY_CYCLE",
                    message="Danh mục cha không được trùng với danh mục hiện tại.",
                    product_id_ref=pid_ref,
                )
            )

        raw_purchase_unit = fields.get("purchase_unit", "")
        if _CTRL_CHARS_RE.search(raw_purchase_unit):
            row_errors.append(
                ProductImportErrorItem(
                    row_number=row_number,
                    field_name="purchase_unit",
                    error_code="INVALID_CHARACTER",
                    message="Đơn vị nhập chứa ký tự không hợp lệ.",
                    product_id_ref=pid_ref,
                )
            )
        clean_purchase_unit = " ".join(raw_purchase_unit.strip().split()) or None
        if clean_purchase_unit and len(clean_purchase_unit) > 32:
            row_errors.append(
                ProductImportErrorItem(
                    row_number=row_number,
                    field_name="purchase_unit",
                    error_code="INVALID_LENGTH",
                    message="Đơn vị nhập không được vượt quá 32 ký tự.",
                    product_id_ref=pid_ref,
                )
            )

        conv_factor = Decimal("1.0000")
        raw_conv = fields.get("unit_conversion_factor", "").strip()
        if raw_conv:
            try:
                conv_factor = parse_unit_conversion_factor(raw_conv)
            except ValueError as exc:
                row_errors.append(
                    ProductImportErrorItem(
                        row_number=row_number,
                        field_name="unit_conversion_factor",
                        error_code="INVALID_UNIT_CONVERSION",
                        message=str(exc),
                        product_id_ref=pid_ref,
                    )
                )

        if row_errors:
            errors.extend(row_errors)
            continue

        assert status_val is not None
        assert initial_stock is not None
        if selling_price is None:
            missing_price_rows += 1
        if cost_price is None:
            missing_cost_rows += 1

        parsed_valid.append(
            ParsedProductRow(
                row_number=row_number,
                external_product_id=raw_pid,
                product_name=clean_name,
                category=clean_category,
                category_normalized=normalize_category_key(clean_category),
                unit=clean_unit,
                selling_price=selling_price,
                cost_price=cost_price,
                currency=raw_currency,
                initial_stock=initial_stock,
                reorder_point=reorder_point,
                status=status_val,
                parent_category=clean_parent_cat,
                purchase_unit=clean_purchase_unit,
                unit_conversion_factor=conv_factor,
            )
        )

    if total_rows == 0:
        raise InvalidProductDataError("Tệp CSV không có dòng sản phẩm nào để nhập.")

    classified_rows: list[ClassifiedParsedProduct] = []
    preview_rows: list[ProductPreviewRow] = []
    new_count = 0
    repaired_count = 0
    duplicate_count = 0
    conflict_count = 0

    has_cost_column = "cost_price" in seen_canonical
    for item in parsed_valid:
        existing = existing_map.get(item.external_product_id)
        action: ProductRowAction
        if existing is None:
            action = "NEW"
            new_count += 1
        else:
            action = classify_existing_product_row(
                item,
                existing,
                profile_classification=profile.data_classification,
                has_cost_column=has_cost_column,
            )
            if action == "REPAIR_UPDATE":
                repaired_count += 1
            elif action == "DUPLICATE_SKIP":
                duplicate_count += 1
            else:
                conflict_count += 1
                errors.append(
                    ProductImportErrorItem(
                        row_number=item.row_number,
                        field_name="product_id",
                        error_code="PRODUCT_CONFLICT",
                        message="Mã sản phẩm đã tồn tại với thông tin hoặc giá đã xác nhận khác trong danh mục.",
                        product_id_ref=item.external_product_id,
                    )
                )

        classified_rows.append(ClassifiedParsedProduct(item=item, action=action))
        if len(preview_rows) < MAX_PRODUCT_PREVIEW_SAMPLE_ROWS:
            preview_rows.append(
                ProductPreviewRow(
                    row_number=item.row_number,
                    external_product_id=item.external_product_id,
                    product_name=item.product_name,
                    category=item.category,
                    parent_category=item.parent_category,
                    unit=item.unit,
                    purchase_unit=item.purchase_unit,
                    unit_conversion_factor=format_conversion_factor(item.unit_conversion_factor),
                    selling_price=format_decimal_amount(item.selling_price),
                    cost_price=format_decimal_amount(item.cost_price),
                    currency=item.currency,
                    initial_stock=item.initial_stock,
                    reorder_point=item.reorder_point,
                    status=item.status,
                    row_action=action,
                )
            )

    warnings: list[ProductImportWarning] = []
    if repaired_count > 0:
        warnings.append(
            ProductImportWarning(
                code="REPAIR_MISSING_FIELDS",
                message=f"Có {repaired_count} sản phẩm sẽ được bổ sung thông tin giá bán hoặc đơn vị còn thiếu.",
                count=repaired_count,
            )
        )
    if duplicate_count > 0:
        warnings.append(
            ProductImportWarning(
                code="DUPLICATE_PRODUCTS_SKIPPED",
                message=f"Có {duplicate_count} sản phẩm trùng khớp danh mục hiện có sẽ được bỏ qua khi xác nhận.",
                count=duplicate_count,
            )
        )
    if missing_price_rows > 0:
        warnings.append(
            ProductImportWarning(
                code="MISSING_SELLING_PRICE_COUNT",
                message=f"Có {missing_price_rows} sản phẩm chưa khai báo giá bán và sẽ được đánh dấu cần xem xét.",
                count=missing_price_rows,
            )
        )
    if missing_cost_rows > 0:
        warnings.append(
            ProductImportWarning(
                code="MISSING_COST_PRICE_COUNT",
                message=f"Có {missing_cost_rows} sản phẩm chưa khai báo giá vốn.",
                count=missing_cost_rows,
            )
        )

    errors.sort(key=lambda err: (err.row_number, err.field_name or ""))
    error_rows = len({err.row_number for err in errors})
    can_commit = (error_rows == 0) and (conflict_count == 0) and (len(classified_rows) > 0)

    return ProductCsvParseResult(
        sanitized_filename=sanitized_filename,
        raw_bytes=raw_bytes,
        file_checksum_sha256=checksum,
        file_size_bytes=len(raw_bytes),
        total_rows=total_rows,
        valid_rows=len(parsed_valid),
        error_rows=error_rows,
        classified_rows=tuple(classified_rows),
        preview_rows=tuple(preview_rows),
        errors=tuple(errors),
        warnings=tuple(warnings),
        new_products_count=new_count,
        repaired_products_count=repaired_count,
        duplicate_products_count=duplicate_count,
        conflict_products_count=conflict_count,
        can_commit=can_commit,
        has_cost_column=has_cost_column,
    )
