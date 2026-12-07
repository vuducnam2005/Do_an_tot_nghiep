from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime
import hashlib
import io
import re

from app.core.errors import InvalidProductDataError, PayloadTooLargeError
from app.modules.products.parser import (
    MAX_PRODUCT_CSV_BYTES,
    MAX_PRODUCT_CSV_ROWS,
    MAX_PRODUCT_PREVIEW_SAMPLE_ROWS,
    sanitize_csv_filename,
)
from app.modules.products.schemas import (
    InventoryPreviewRow,
    InventoryRowAction,
    ProductImportErrorItem,
    ProductImportWarning,
)
from app.modules.sales.profiles import SalesSourceProfile

_CTRL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_EXTERNAL_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_STRICT_INT_RE = re.compile(r"^[+-]?\d+$")
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MIN_SNAPSHOT_DATE = date(2000, 1, 1)

_INVENTORY_COLUMN_ALIASES: dict[str, str] = {
    "snapshot_date": "snapshot_date",
    "ngay_chot": "snapshot_date",
    "ngay": "snapshot_date",
    "product_id": "product_id",
    "ma_san_pham": "product_id",
    "location": "location",
    "kho": "location",
    "dia_diem": "location",
    "quantity_on_hand": "quantity_on_hand",
    "ton_kho": "quantity_on_hand",
    "on_hand": "quantity_on_hand",
    "reorder_level": "reorder_level",
    "reorder_point": "reorder_level",
    "muc_toi_thieu": "reorder_level",
    "unit": "unit",
    "don_vi": "unit",
    "currency": "currency",
    "tien_te": "currency",
}

REQUIRED_INVENTORY_COLUMNS = frozenset(
    {"snapshot_date", "product_id", "location", "quantity_on_hand"}
)


@dataclass(frozen=True)
class ExistingInventoryCatalogTarget:
    """Catalog & snapshot projection used when checking inventory CSV rows."""

    product_db_id: int
    external_product_id: str
    product_name: str
    unit: str | None


@dataclass(frozen=True)
class ExistingSnapshotEntry:
    """Previously imported snapshot record or latest location state."""

    snapshot_date: date
    quantity_on_hand: int
    reorder_level: int | None
    unit: str | None
    currency: str


@dataclass(frozen=True)
class ParsedInventoryRow:
    """Normalized valid inventory snapshot row."""

    row_number: int
    snapshot_date: date
    external_product_id: str
    product_name: str
    location: str
    quantity_on_hand: int
    reorder_level: int | None
    unit: str | None
    currency: str


@dataclass(frozen=True)
class ClassifiedInventoryRow:
    """Inventory snapshot row annotated with snapshot comparison action."""

    item: ParsedInventoryRow
    action: InventoryRowAction


@dataclass(frozen=True)
class InventoryCsvParseResult:
    """Deterministic parse + duplicate/conflict classification result for inventory CSV."""

    sanitized_filename: str
    raw_bytes: bytes
    file_checksum_sha256: str
    file_size_bytes: int
    snapshot_date_min: date | None
    snapshot_date_max: date | None
    locations_count: int
    total_rows: int
    valid_rows: int
    error_rows: int
    total_quantity_in_file: int
    classified_rows: tuple[ClassifiedInventoryRow, ...]
    preview_rows: tuple[InventoryPreviewRow, ...]
    errors: tuple[ProductImportErrorItem, ...]
    warnings: tuple[ProductImportWarning, ...]
    new_snapshots_count: int
    duplicate_rows_count: int
    conflict_rows_count: int
    can_commit: bool


def _parse_iso_snapshot_date(
    raw: str,
    *,
    row_number: int,
    product_id_ref: str | None,
) -> tuple[date | None, ProductImportErrorItem | None]:
    trimmed = raw.strip()
    if not trimmed:
        return None, ProductImportErrorItem(
            row_number=row_number,
            field_name="snapshot_date",
            error_code="MISSING_REQUIRED_FIELD",
            message="Thiếu ngày chốt tồn kho.",
            product_id_ref=product_id_ref,
        )
    if not _ISO_DATE_RE.fullmatch(trimmed):
        return None, ProductImportErrorItem(
            row_number=row_number,
            field_name="snapshot_date",
            error_code="INVALID_DATE_FORMAT",
            message="Ngày chốt tồn kho phải theo định dạng YYYY-MM-DD.",
            product_id_ref=product_id_ref,
        )
    try:
        parsed = datetime.strptime(trimmed, "%Y-%m-%d").date()
    except ValueError:
        return None, ProductImportErrorItem(
            row_number=row_number,
            field_name="snapshot_date",
            error_code="INVALID_DATE_FORMAT",
            message="Ngày chốt tồn kho không hợp lệ.",
            product_id_ref=product_id_ref,
        )
    if parsed < _MIN_SNAPSHOT_DATE:
        return None, ProductImportErrorItem(
            row_number=row_number,
            field_name="snapshot_date",
            error_code="DATE_BEFORE_MINIMUM",
            message="Ngày chốt tồn kho phải từ năm 2000 trở đi.",
            product_id_ref=product_id_ref,
        )
    return parsed, None


def parse_and_validate_inventory_csv(
    *,
    filename: str,
    csv_text: str,
    profile: SalesSourceProfile,
    catalog_products: dict[str, ExistingInventoryCatalogTarget],
    existing_exact_snapshots: dict[tuple[date, str, str], ExistingSnapshotEntry] | None = None,
    existing_latest_locations: dict[tuple[str, str], ExistingSnapshotEntry] | None = None,
) -> InventoryCsvParseResult:
    """Parse, validate, and classify an inventory snapshot CSV payload."""
    sanitized_filename = sanitize_csv_filename(filename)
    if not csv_text or not csv_text.strip():
        raise InvalidProductDataError("Tệp CSV tồn kho đang trống.")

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
        canonical = _INVENTORY_COLUMN_ALIASES.get(normalized_col)
        if canonical:
            if canonical in seen_canonical:
                raise InvalidProductDataError(
                    "Tệp CSV tồn kho có tiêu đề cột bị trùng lặp sau khi chuẩn hóa."
                )
            header_map[idx] = canonical
            seen_canonical.add(canonical)

    if not REQUIRED_INVENTORY_COLUMNS.issubset(seen_canonical):
        raise InvalidProductDataError(
            "Tệp CSV tồn kho thiếu cột bắt buộc: ngày chốt, mã sản phẩm, địa điểm hoặc số lượng tồn."
        )

    exact_map = existing_exact_snapshots or {}
    latest_map = existing_latest_locations or {}

    errors: list[ProductImportErrorItem] = []
    parsed_valid: list[ParsedInventoryRow] = []
    seen_keys: dict[tuple[date, str, str], int] = {}
    distinct_locations: set[str] = set()
    zero_stock_rows = 0
    total_rows = 0
    total_qty = 0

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
        pid_ref = raw_pid[:128] if raw_pid else None
        raw_location = fields.get("location", "")
        raw_unit = fields.get("unit", "")
        row_errors: list[ProductImportErrorItem] = []

        parsed_date, date_err = _parse_iso_snapshot_date(
            fields.get("snapshot_date", ""),
            row_number=row_number,
            product_id_ref=pid_ref,
        )
        if date_err is not None:
            row_errors.append(date_err)

        target_product: ExistingInventoryCatalogTarget | None = None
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
                    product_id_ref=pid_ref,
                )
            )
        else:
            target_product = catalog_products.get(raw_pid)
            if target_product is None:
                row_errors.append(
                    ProductImportErrorItem(
                        row_number=row_number,
                        field_name="product_id",
                        error_code="UNKNOWN_PRODUCT_ID",
                        message="Mã sản phẩm không tồn tại trong danh mục hiện có.",
                        product_id_ref=pid_ref,
                    )
                )

        if _CTRL_CHARS_RE.search(raw_location):
            row_errors.append(
                ProductImportErrorItem(
                    row_number=row_number,
                    field_name="location",
                    error_code="INVALID_CHARACTER",
                    message="Tên địa điểm kho chứa ký tự không hợp lệ.",
                    product_id_ref=pid_ref,
                )
            )
        clean_location = " ".join(raw_location.strip().split())
        if not clean_location or len(clean_location) > 120:
            row_errors.append(
                ProductImportErrorItem(
                    row_number=row_number,
                    field_name="location",
                    error_code="MISSING_REQUIRED_FIELD" if not clean_location else "INVALID_LENGTH",
                    message="Tên địa điểm kho cần từ 1 đến 120 ký tự.",
                    product_id_ref=pid_ref,
                )
            )

        raw_qty = fields.get("quantity_on_hand", "").strip()
        qty_val: int | None = None
        if not raw_qty:
            row_errors.append(
                ProductImportErrorItem(
                    row_number=row_number,
                    field_name="quantity_on_hand",
                    error_code="MISSING_REQUIRED_FIELD",
                    message="Thiếu số lượng tồn kho.",
                    product_id_ref=pid_ref,
                )
            )
        elif not _STRICT_INT_RE.fullmatch(raw_qty):
            row_errors.append(
                ProductImportErrorItem(
                    row_number=row_number,
                    field_name="quantity_on_hand",
                    error_code="QUANTITY_NOT_INTEGER",
                    message="Số lượng tồn kho phải là số nguyên.",
                    product_id_ref=pid_ref,
                )
            )
        else:
            parsed_qty = int(raw_qty)
            if parsed_qty < 0:
                row_errors.append(
                    ProductImportErrorItem(
                        row_number=row_number,
                        field_name="quantity_on_hand",
                        error_code="NEGATIVE_STOCK",
                        message="Số lượng tồn kho không được âm.",
                        product_id_ref=pid_ref,
                    )
                )
            elif parsed_qty > 1_000_000:
                row_errors.append(
                    ProductImportErrorItem(
                        row_number=row_number,
                        field_name="quantity_on_hand",
                        error_code="INVALID_QUANTITY_RANGE",
                        message="Số lượng tồn kho vượt quá giới hạn cho phép.",
                        product_id_ref=pid_ref,
                    )
                )
            else:
                qty_val = parsed_qty

        raw_reorder = fields.get("reorder_level", "").strip()
        reorder_val: int | None = None
        if raw_reorder:
            if not _STRICT_INT_RE.fullmatch(raw_reorder):
                row_errors.append(
                    ProductImportErrorItem(
                        row_number=row_number,
                        field_name="reorder_level",
                        error_code="QUANTITY_NOT_INTEGER",
                        message="Mức cảnh báo tồn phải là số nguyên không âm.",
                        product_id_ref=pid_ref,
                    )
                )
            else:
                parsed_reorder = int(raw_reorder)
                if parsed_reorder < 0 or parsed_reorder > 1_000_000:
                    row_errors.append(
                        ProductImportErrorItem(
                            row_number=row_number,
                            field_name="reorder_level",
                            error_code="INVALID_QUANTITY_RANGE",
                            message="Mức cảnh báo tồn phải từ 0 đến 1.000.000.",
                            product_id_ref=pid_ref,
                        )
                    )
                else:
                    reorder_val = parsed_reorder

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
                    message="Đơn vị tính không vượt quá 32 ký tự.",
                    product_id_ref=pid_ref,
                )
            )
        elif (
            clean_unit
            and target_product is not None
            and target_product.unit
            and clean_unit.casefold() != target_product.unit.casefold()
        ):
            row_errors.append(
                ProductImportErrorItem(
                    row_number=row_number,
                    field_name="unit",
                    error_code="UNIT_MISMATCH",
                    message=f"Đơn vị '{clean_unit}' không khớp với đơn vị '{target_product.unit}' trong danh mục.",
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

        if parsed_date is not None and raw_pid and clean_location:
            row_key = (parsed_date, raw_pid, clean_location.casefold())
            if row_key in seen_keys:
                row_errors.append(
                    ProductImportErrorItem(
                        row_number=row_number,
                        field_name="location",
                        error_code="DUPLICATE_SNAPSHOT_ROW",
                        message=f"Trùng lặp ngày, mã sản phẩm và kho với dòng {seen_keys[row_key]}.",
                        product_id_ref=pid_ref,
                    )
                )
            else:
                seen_keys[row_key] = row_number

        if row_errors:
            errors.extend(row_errors)
            continue

        assert parsed_date is not None
        assert target_product is not None
        assert qty_val is not None

        if qty_val == 0:
            zero_stock_rows += 1
        total_qty += qty_val
        distinct_locations.add(clean_location)

        parsed_valid.append(
            ParsedInventoryRow(
                row_number=row_number,
                snapshot_date=parsed_date,
                external_product_id=raw_pid,
                product_name=target_product.product_name,
                location=clean_location,
                quantity_on_hand=qty_val,
                reorder_level=reorder_val,
                unit=clean_unit or target_product.unit,
                currency=raw_currency,
            )
        )

    if total_rows == 0:
        raise InvalidProductDataError("Tệp CSV tồn kho không có dòng dữ liệu nào.")

    classified_rows: list[ClassifiedInventoryRow] = []
    preview_rows: list[InventoryPreviewRow] = []
    new_count = 0
    duplicate_count = 0
    conflict_count = 0

    for item in parsed_valid:
        exact_prev = exact_map.get((item.snapshot_date, item.external_product_id, item.location))
        latest_prev = latest_map.get((item.external_product_id, item.location))

        action: InventoryRowAction
        if exact_prev is not None:
            if (
                exact_prev.quantity_on_hand == item.quantity_on_hand
                and exact_prev.reorder_level == item.reorder_level
                and exact_prev.currency == item.currency
                and (exact_prev.unit is None or item.unit is None or exact_prev.unit == item.unit)
            ):
                action = "DUPLICATE_SKIP"
                duplicate_count += 1
            else:
                action = "CONFLICT"
                conflict_count += 1
                errors.append(
                    ProductImportErrorItem(
                        row_number=item.row_number,
                        field_name="quantity_on_hand",
                        error_code="SNAPSHOT_CONFLICT",
                        message="Dữ liệu tồn kho của cùng ngày và địa điểm khác với bản đã lưu trước đó.",
                        product_id_ref=item.external_product_id,
                    )
                )
        elif latest_prev is not None and item.snapshot_date < latest_prev.snapshot_date:
            action = "CONFLICT"
            conflict_count += 1
            errors.append(
                ProductImportErrorItem(
                    row_number=item.row_number,
                    field_name="snapshot_date",
                    error_code="STALE_SNAPSHOT_DATE",
                    message=f"Ngày chốt {item.snapshot_date.isoformat()} cũ hơn mốc tồn kho hiện tại ({latest_prev.snapshot_date.isoformat()}).",
                    product_id_ref=item.external_product_id,
                )
            )
        else:
            action = "UPDATE_SNAPSHOT" if latest_prev is not None else "NEW_SNAPSHOT"
            new_count += 1

        classified_rows.append(ClassifiedInventoryRow(item=item, action=action))
        if len(preview_rows) < MAX_PRODUCT_PREVIEW_SAMPLE_ROWS:
            preview_rows.append(
                InventoryPreviewRow(
                    row_number=item.row_number,
                    snapshot_date=item.snapshot_date,
                    external_product_id=item.external_product_id,
                    product_name=item.product_name,
                    location=item.location,
                    quantity_on_hand=item.quantity_on_hand,
                    reorder_level=item.reorder_level,
                    unit=item.unit,
                    currency=item.currency,
                    row_action=action,
                )
            )

    warnings: list[ProductImportWarning] = []
    if duplicate_count > 0:
        warnings.append(
            ProductImportWarning(
                code="DUPLICATE_SNAPSHOTS_SKIPPED",
                message=f"Có {duplicate_count} dòng tồn kho trùng khớp bản đã lưu sẽ được bỏ qua.",
                count=duplicate_count,
            )
        )
    if zero_stock_rows > 0:
        warnings.append(
            ProductImportWarning(
                code="ZERO_STOCK_ROWS_INFO",
                message=f"Có {zero_stock_rows} dòng có số lượng tồn bằng 0.",
                count=zero_stock_rows,
            )
        )

    errors.sort(key=lambda err: (err.row_number, err.field_name or ""))
    error_rows = len({err.row_number for err in errors})
    can_commit = (error_rows == 0) and (conflict_count == 0) and (len(classified_rows) > 0)

    dates = [entry.item.snapshot_date for entry in classified_rows]
    return InventoryCsvParseResult(
        sanitized_filename=sanitized_filename,
        raw_bytes=raw_bytes,
        file_checksum_sha256=checksum,
        file_size_bytes=len(raw_bytes),
        snapshot_date_min=min(dates) if dates else None,
        snapshot_date_max=max(dates) if dates else None,
        locations_count=len(distinct_locations),
        total_rows=total_rows,
        valid_rows=len(parsed_valid),
        error_rows=error_rows,
        total_quantity_in_file=total_qty,
        classified_rows=tuple(classified_rows),
        preview_rows=tuple(preview_rows),
        errors=tuple(errors),
        warnings=tuple(warnings),
        new_snapshots_count=new_count,
        duplicate_rows_count=duplicate_count,
        conflict_rows_count=conflict_count,
        can_commit=can_commit,
    )
