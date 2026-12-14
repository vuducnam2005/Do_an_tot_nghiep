from __future__ import annotations

from collections import defaultdict
import csv
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import hashlib
import io
import os
import re
import unicodedata

from app.core.errors import InvalidSalesDataError, PayloadTooLargeError
from app.data_pipeline.validation.rules import (
    CANCELLED_STATUS_VALUES,
    CANONICAL_FIELD_ALIASES,
    MIN_VALID_DATE,
    _build_header_map,
    _parse_date,
)
from app.modules.sales.profiles import SalesSourceProfile
from app.modules.sales.schemas import (
    FileFormat,
    FormulaPolicy,
    OrderAction,
    SalesCanonicalFieldSpec,
    SalesImportErrorItem,
    SalesImportWarning,
    SalesPreviewRow,
    format_decimal_vnd,
)

MAX_CSV_BYTES = 2 * 1024 * 1024
MAX_CSV_DATA_ROWS = 10_000
MAX_JSON_PREVIEW_BODY_BYTES = 3_000_000
MAX_JSON_COMMAND_BODY_BYTES = 65_536
MAX_PREVIEW_SAMPLE_ROWS = 100
MAX_MONETARY_INTEGER = 10**18 - 1

REQUIRED_SALES_COLUMNS = frozenset(
    {
        "order_id",
        "order_date",
        "product_id",
        "product_name",
        "quantity",
        "unit_price",
    }
)
ALLOWED_CANONICAL_FIELDS = frozenset(
    {
        "order_id",
        "order_date",
        "product_id",
        "product_name",
        "category",
        "quantity",
        "unit_price",
        "channel",
        "branch_code",
        "currency",
        "order_status",
    }
)
CANONICAL_SALES_FIELD_SPECS: tuple[SalesCanonicalFieldSpec, ...] = (
    SalesCanonicalFieldSpec(
        field_name="order_id",
        label="Mã đơn hàng",
        required=True,
        description="Mã định danh duy nhất của đơn hàng từ hệ thống bán hàng.",
    ),
    SalesCanonicalFieldSpec(
        field_name="order_date",
        label="Ngày bán hàng",
        required=True,
        description="Ngày giao dịch (định dạng YYYY-MM-DD hoặc ngày Excel hợp lệ).",
    ),
    SalesCanonicalFieldSpec(
        field_name="product_id",
        label="Mã sản phẩm",
        required=True,
        description="Mã SKU hoặc mã hàng hóa duy nhất.",
    ),
    SalesCanonicalFieldSpec(
        field_name="product_name",
        label="Tên sản phẩm",
        required=True,
        description="Tên hiển thị của sản phẩm.",
    ),
    SalesCanonicalFieldSpec(
        field_name="quantity",
        label="Số lượng",
        required=True,
        description="Số lượng bán nguyên dương (> 0).",
    ),
    SalesCanonicalFieldSpec(
        field_name="unit_price",
        label="Đơn giá (VND)",
        required=True,
        description="Đơn giá bán theo VND (số nguyên >= 0).",
    ),
    SalesCanonicalFieldSpec(
        field_name="category",
        label="Danh mục",
        required=False,
        description="Nhóm hàng/danh mục sản phẩm (mặc định Chưa phân loại nếu bỏ trống).",
    ),
    SalesCanonicalFieldSpec(
        field_name="channel",
        label="Kênh bán",
        required=False,
        description="Kênh giao dịch như Tại quầy, Online, Sàn TMĐT.",
    ),
    SalesCanonicalFieldSpec(
        field_name="branch_code",
        label="Mã chi nhánh",
        required=False,
        description="Mã hoặc tên chi nhánh/cửa hàng phát sinh đơn (tùy chọn; tự gắn theo tài khoản chi nhánh nếu bỏ trống).",
    ),
    SalesCanonicalFieldSpec(
        field_name="currency",
        label="Tiền tệ",
        required=False,
        description="Đơn vị tiền tệ (hiện hỗ trợ VND).",
    ),
    SalesCanonicalFieldSpec(
        field_name="order_status",
        label="Trạng thái đơn",
        required=False,
        description="Trạng thái đơn hàng để lọc các dòng đã hủy/hoàn trả.",
    ),
)
EXTENDED_HEADER_ALIASES: dict[str, str] = {
    "ma_don_hang": "order_id",
    "ma_don": "order_id",
    "so_don_hang": "order_id",
    "so_hoa_don": "order_id",
    "ma_hoa_don": "order_id",
    "invoice_id": "order_id",
    "invoice_no": "order_id",
    "ngay_ban": "order_date",
    "ngay_ban_hang": "order_date",
    "ngay_dat": "order_date",
    "ngay_dat_hang": "order_date",
    "ngay_giao_dich": "order_date",
    "ngay": "order_date",
    "transaction_date": "order_date",
    "sale_date": "order_date",
    "ma_san_pham": "product_id",
    "ma_sp": "product_id",
    "ma_hang": "product_id",
    "sku": "product_id",
    "item_code": "product_id",
    "ten_san_pham": "product_name",
    "ten_sp": "product_name",
    "ten_hang": "product_name",
    "san_pham": "product_name",
    "item_name": "product_name",
    "danh_muc": "category",
    "nhom_hang": "category",
    "nganh_hang": "category",
    "loai_san_pham": "category",
    "so_luong": "quantity",
    "sl": "quantity",
    "qty_sold": "quantity",
    "don_gia": "unit_price",
    "gia_ban": "unit_price",
    "gia": "unit_price",
    "price_vnd": "unit_price",
    "kenh_ban": "channel",
    "kenh_ban_hang": "channel",
    "kenh": "channel",
    "branch_code": "branch_code",
    "location_code": "branch_code",
    "ma_chi_nhanh": "branch_code",
    "chi_nhanh": "branch_code",
    "ma_cua_hang": "branch_code",
    "cua_hang": "branch_code",
    "tien_te": "currency",
    "loai_tien": "currency",
    "don_vi_tien": "currency",
    "trang_thai": "order_status",
    "trang_thai_don": "order_status",
    "trang_thai_don_hang": "order_status",
    "tinh_trang": "order_status",
}
_CTRL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_STRICT_INT_RE = re.compile(r"^[+-]?\d+$")
_SIGNED_NUMERIC_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d+)?|\.\d+)$")
_MAX_ID_LEN = 128
_MAX_NAME_LEN = 255
_MAX_SHORT_LEN = 120


def _is_formula_like_cell(raw_val: str, *, is_numeric_field: bool = False) -> bool:
    """Detect spreadsheet formula/DDE injection payloads (=, +, -, @) while allowing signed numeric literals on numeric fields."""
    trimmed = raw_val.lstrip(" \t\r\n")
    if not trimmed:
        return False
    lead = trimmed[0]
    if lead in ("=", "@"):
        return True
    if lead in ("+", "-"):
        if is_numeric_field and _SIGNED_NUMERIC_RE.fullmatch(trimmed):
            return False
        return True
    return False


@dataclass(frozen=True)
class ExistingOrderSnapshot:
    """Minimal projection of an already-committed PostgreSQL order for conflict checks."""

    external_order_id: str
    content_hash_sha256: str
    order_date: date
    channel: str
    currency: str
    item_count: int


@dataclass(frozen=True)
class ParsedOrderItem:
    """Validated line item belonging to a parsed CSV order."""

    product_id: str
    product_name: str
    category: str
    quantity: int
    unit_price: Decimal
    line_revenue: Decimal
    source_row_number: int


@dataclass(frozen=True)
class ParsedOrder:
    """Validated complete order grouped from one or more CSV rows."""

    external_order_id: str
    order_date: date
    channel: str
    currency: str
    items: tuple[ParsedOrderItem, ...]
    item_count: int
    total_quantity: int
    total_revenue: Decimal
    content_hash_sha256: str
    first_row_number: int
    branch_code: str | None = None


@dataclass(frozen=True)
class ClassifiedParsedOrder:
    """Parsed order annotated with DB comparison action."""

    order: ParsedOrder
    action: OrderAction


@dataclass(frozen=True)
class SalesCsvParseResult:
    """Complete deterministic validation, deduplication, and conflict report."""

    sanitized_filename: str
    raw_utf8_bytes: bytes
    file_checksum_sha256: str
    file_size_bytes: int
    total_rows: int
    valid_rows: int
    error_rows: int
    warning_count: int
    total_orders_in_file: int
    new_orders_count: int
    duplicate_orders_count: int
    conflict_orders_count: int
    classified_orders: tuple[ClassifiedParsedOrder, ...]
    preview_rows: tuple[SalesPreviewRow, ...]
    errors: tuple[SalesImportErrorItem, ...]
    warnings: tuple[SalesImportWarning, ...]
    applied_mapping: dict[str, str] = field(default_factory=dict)

    @property
    def is_valid(self) -> bool:
        return self.error_rows == 0 and self.conflict_orders_count == 0 and len(self.errors) == 0


def normalize_header_token(raw_header: str) -> str:
    """Fold Unicode Vietnamese accents and punctuation into lowercase ASCII snake_case token."""
    text = (raw_header or "").strip().replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", text)
    ascii_only = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    token = re.sub(r"[^a-zA-Z0-9]+", "_", ascii_only.lower()).strip("_")
    return token


def _build_alias_lookup() -> dict[str, str]:
    lookup: dict[str, str] = {}
    for canonical, aliases in CANONICAL_FIELD_ALIASES.items():
        for alias in aliases:
            lookup[normalize_header_token(alias)] = canonical
            lookup[alias.strip().lower().replace(" ", "_")] = canonical
    for alias, canonical in EXTENDED_HEADER_ALIASES.items():
        lookup[alias] = canonical
    return lookup


def sanitize_import_filename(raw_filename: str) -> tuple[str, FileFormat]:
    """Validate uploaded filename safely and classify as CSV or XLSX without keeping paths."""
    if not isinstance(raw_filename, str) or "\x00" in raw_filename:
        raise InvalidSalesDataError("Tên tệp tải lên không hợp lệ.")
    cleaned = _CTRL_CHARS_RE.sub("", raw_filename).strip().replace("\\", "/")
    basename = os.path.basename(cleaned).strip()
    if not basename or basename in {".", ".."} or basename.startswith("."):
        raise InvalidSalesDataError("Tên tệp tải lên không hợp lệ.")
    lower = basename.lower()
    if lower.endswith(".xlsm") or lower.endswith(".xlsb") or lower.endswith(".xls"):
        raise InvalidSalesDataError(
            "Không hỗ trợ tệp chứa macro (.xlsm) hoặc định dạng Excel cũ (.xls). Vui lòng dùng .xlsx hoặc .csv."
        )
    if lower.endswith(".xlsx"):
        if len(basename) > 255:
            basename = basename[:250] + ".xlsx"
        return basename, "XLSX"
    if lower.endswith(".csv"):
        if len(basename) > 255:
            basename = basename[:251] + ".csv"
        return basename, "CSV"
    raise InvalidSalesDataError("Chỉ hỗ trợ tệp định dạng .csv (UTF-8) hoặc Excel .xlsx.")


def sanitize_csv_filename(raw_filename: str) -> str:
    """Extract a safe basename with .csv suffix without keeping client paths or control chars."""
    if not isinstance(raw_filename, str) or "\x00" in raw_filename:
        raise InvalidSalesDataError("Tên tệp CSV không hợp lệ.")
    cleaned = _CTRL_CHARS_RE.sub("", raw_filename).strip()
    cleaned = cleaned.replace("\\", "/")
    basename = os.path.basename(cleaned).strip()
    if not basename or basename in {".", ".."} or basename.startswith("."):
        raise InvalidSalesDataError("Tên tệp CSV không hợp lệ.")
    if not basename.lower().endswith(".csv"):
        raise InvalidSalesDataError("Chỉ hỗ trợ tệp định dạng .csv (UTF-8).")
    if len(basename) > 255:
        basename = basename[:251] + ".csv"
    return basename


def compute_order_content_hash(
    *,
    source_namespace: str,
    external_order_id: str,
    order_date: date,
    channel: str,
    currency: str,
    items: tuple[ParsedOrderItem, ...] | list[ParsedOrderItem],
) -> str:
    """Compute a deterministic full-order SHA-256 fingerprint across header and all sorted items."""
    hasher = hashlib.sha256()
    header_parts = [
        source_namespace,
        external_order_id,
        order_date.isoformat(),
        channel,
        currency,
    ]
    hasher.update(("|".join(header_parts) + "\n").encode("utf-8"))
    for item in sorted(items, key=lambda entry: entry.product_id):
        row_parts = [
            item.product_id,
            item.product_name,
            item.category,
            str(item.quantity),
            format_decimal_vnd(item.unit_price),
            format_decimal_vnd(item.line_revenue),
        ]
        hasher.update(("|".join(row_parts) + "\n").encode("utf-8"))
    return hasher.hexdigest()


def _detect_unsupported_delimiter(header_line: str) -> str | None:
    for candidate in (";", "\t", "|"):
        if candidate in header_line:
            return candidate
    return None


def normalize_column_mapping(raw_mapping: dict[str, str] | None) -> dict[str, str]:
    """Validate an explicit {source_header: canonical_field} dictionary strictly."""
    if not raw_mapping:
        return {}
    if len(raw_mapping) > 50:
        raise InvalidSalesDataError("Số lượng cột ánh xạ vượt quá giới hạn 50 cột.")

    cleaned: dict[str, str] = {}
    used_targets: dict[str, str] = {}
    for src_raw, dst_raw in raw_mapping.items():
        if not isinstance(src_raw, str) or not isinstance(dst_raw, str):
            raise InvalidSalesDataError("Cấu hình ánh xạ cột không đúng định dạng chuỗi.")
        src = _CTRL_CHARS_RE.sub("", src_raw).strip()
        dst = _CTRL_CHARS_RE.sub("", dst_raw).strip()
        if not src:
            raise InvalidSalesDataError("Tên cột nguồn trong ánh xạ không được bỏ trống.")
        if dst in ("", "__ignore__", "IGNORE"):
            continue
        if dst not in ALLOWED_CANONICAL_FIELDS:
            raise InvalidSalesDataError(
                f"Trường đích '{dst}' không thuộc danh sách trường chuẩn của hệ thống."
            )
        if dst in used_targets and used_targets[dst] != src:
            raise InvalidSalesDataError(
                f"Hai cột nguồn ('{used_targets[dst]}', '{src}') không thể cùng ánh xạ vào '{dst}'."
            )
        used_targets[dst] = src
        cleaned[src] = dst
    return cleaned


def suggest_mapping_from_headers(
    headers: list[str] | tuple[str, ...],
) -> tuple[dict[str, str], dict[str, str]]:
    """Suggest deterministic alias mapping and human-readable confidence notes from headers only."""
    alias_lookup = _build_alias_lookup()
    suggested: dict[str, str] = {}
    notes: dict[str, str] = {}
    used_targets: set[str] = set()

    for raw_header in headers:
        header = _CTRL_CHARS_RE.sub("", str(raw_header)).strip()
        if not header:
            continue
        norm_snake = header.lower().replace(" ", "_")
        norm_folded = normalize_header_token(header)
        canonical = alias_lookup.get(norm_snake) or alias_lookup.get(norm_folded)
        if canonical and canonical in ALLOWED_CANONICAL_FIELDS and canonical not in used_targets:
            suggested[header] = canonical
            used_targets.add(canonical)
            if norm_folded == canonical:
                notes[header] = "Khớp chính xác tên trường chuẩn"
            else:
                notes[header] = "Khớp theo từ đồng nghĩa tên cột"
    return suggested, notes


def inspect_csv_headers_and_sample(
    csv_text: str,
    *,
    sample_limit: int = 5,
) -> tuple[tuple[str, ...], list[dict[str, str]]]:
    """Read UTF-8 CSV headers and up to `sample_limit` sanitized preview rows without schema failure."""
    if not isinstance(csv_text, str) or not csv_text.strip():
        raise InvalidSalesDataError("Nội dung tệp CSV không được để trống.")
    if "\x00" in csv_text:
        raise InvalidSalesDataError("Tệp CSV chứa byte NUL không hợp lệ hoặc không phải văn bản UTF-8.")

    raw_bytes = csv_text.encode("utf-8")
    if len(raw_bytes) > MAX_CSV_BYTES:
        raise PayloadTooLargeError(
            "Kích thước CSV vượt quá giới hạn tối đa 2 MiB.",
            error_code="CSV_TOO_LARGE",
        )

    normalized_text = csv_text[1:] if csv_text.startswith("\ufeff") else csv_text
    try:
        reader = csv.reader(io.StringIO(normalized_text, newline=""), delimiter=",")
        header_row = next(reader, None)
    except csv.Error as exc:
        raise InvalidSalesDataError("Cấu trúc CSV không hợp lệ, không thể phân tích cú pháp.") from exc

    if header_row is None or all(not cell.strip() for cell in header_row):
        raise InvalidSalesDataError("Tệp CSV thiếu dòng tiêu đề cột hợp lệ.")
    if len(header_row) == 1:
        bad_sep = _detect_unsupported_delimiter(header_row[0])
        if bad_sep is not None:
            raise InvalidSalesDataError(
                "Chỉ hỗ trợ tệp CSV phân tách bằng dấu phẩy (,). Không hỗ trợ dấu chấm phẩy, tab hoặc dấu gạch đứng."
            )

    cleaned_headers: list[str] = []
    seen_lower: set[str] = set()
    for idx, cell in enumerate(header_row):
        cleaned = _CTRL_CHARS_RE.sub("", cell).strip()
        if not cleaned:
            raise InvalidSalesDataError(f"Cột tiêu đề thứ {idx + 1} bị bỏ trống.")
        lowered = cleaned.lower()
        if lowered in seen_lower:
            raise InvalidSalesDataError(f"Tiêu đề tệp CSV bị trùng lặp cột '{cleaned}'.")
        seen_lower.add(lowered)
        cleaned_headers.append(cleaned)

    sample_rows: list[dict[str, str]] = []
    try:
        for row in reader:
            if not any(c.strip() for c in row):
                continue
            row_dict = {
                cleaned_headers[idx]: (row[idx].strip()[:120] if idx < len(row) else "")
                for idx in range(len(cleaned_headers))
            }
            sample_rows.append(row_dict)
            if len(sample_rows) >= sample_limit:
                break
    except csv.Error as exc:
        raise InvalidSalesDataError("Tệp CSV chứa lỗi cú pháp ở dòng dữ liệu.") from exc

    if not sample_rows:
        raise InvalidSalesDataError("Tệp CSV không có dòng dữ liệu nào.")
    return tuple(cleaned_headers), sample_rows


def resolve_header_mapping(
    header_cells: list[str],
    *,
    column_mapping: dict[str, str] | None = None,
) -> tuple[dict[str, int], dict[str, str]]:
    """Validate headers and resolve canonical field indices from aliases or explicit mapping."""
    if not header_cells or all(not cell.strip() for cell in header_cells):
        raise InvalidSalesDataError("Tệp dữ liệu thiếu dòng tiêu đề cột hợp lệ.")

    if len(header_cells) == 1:
        bad_sep = _detect_unsupported_delimiter(header_cells[0])
        if bad_sep is not None:
            raise InvalidSalesDataError(
                "Chỉ hỗ trợ tệp CSV phân tách bằng dấu phẩy (,). Không hỗ trợ dấu chấm phẩy, tab hoặc dấu gạch đứng."
            )

    seen_raw: set[str] = set()
    cleaned_headers: list[str] = []
    for idx, raw_col in enumerate(header_cells):
        cleaned = _CTRL_CHARS_RE.sub("", raw_col).strip()
        normalized_raw = cleaned.lower().replace(" ", "_")
        if not normalized_raw:
            raise InvalidSalesDataError(f"Cột tiêu đề thứ {idx + 1} bị bỏ trống.")
        if normalized_raw in seen_raw:
            raise InvalidSalesDataError(
                f"Tiêu đề cột bị trùng lặp: '{cleaned}'."
            )
        seen_raw.add(normalized_raw)
        cleaned_headers.append(cleaned)

    canonical_indices: dict[str, int] = {}
    applied_mapping: dict[str, str] = {}

    if column_mapping is not None:
        normalized_map = normalize_column_mapping(column_mapping)
        header_lookup = {col: idx for idx, col in enumerate(cleaned_headers)}
        lower_lookup = {col.lower(): idx for idx, col in enumerate(cleaned_headers)}
        for src_col, canonical in normalized_map.items():
            idx = header_lookup.get(src_col)
            if idx is None:
                idx = lower_lookup.get(src_col.lower())
            if idx is None:
                raise InvalidSalesDataError(
                    f"Cột ánh xạ '{src_col}' không tồn tại trong dòng tiêu đề của tệp."
                )
            canonical_indices[canonical] = idx
            applied_mapping[cleaned_headers[idx]] = canonical
    else:
        alias_lookup = _build_alias_lookup()
        for idx, col_name in enumerate(cleaned_headers):
            norm_col = col_name.lower().replace(" ", "_")
            folded = normalize_header_token(col_name)
            canonical = alias_lookup.get(norm_col) or alias_lookup.get(folded)
            if canonical is not None:
                if canonical in canonical_indices:
                    raise InvalidSalesDataError(
                        f"Tiêu đề tệp có hai cột cùng ánh xạ về '{canonical}'."
                    )
                canonical_indices[canonical] = idx
                applied_mapping[col_name] = canonical

        # Ensure standard Silver header expectations match when alias mapping used default names
        if set(applied_mapping.keys()) <= set(
            alias
            for aliases in CANONICAL_FIELD_ALIASES.values()
            for alias in aliases
        ):
            try:
                _ = _build_header_map(cleaned_headers)
            except ValueError:
                pass

    missing = sorted(REQUIRED_SALES_COLUMNS - set(canonical_indices.keys()))
    if missing:
        raise InvalidSalesDataError(
            "Thiếu ánh xạ cho cột bắt buộc: " + ", ".join(missing) + "."
        )
    return canonical_indices, applied_mapping


def _parse_header_strict(header_cells: list[str]) -> dict[str, int]:
    indices, _ = resolve_header_mapping(header_cells, column_mapping=None)
    return indices


def _get_cell(row: list[str], col_map: dict[str, int], field_name: str) -> str:
    idx = col_map.get(field_name)
    if idx is None or idx >= len(row):
        return ""
    return row[idx].strip()


def _conflict_reason_message(
    parsed: ParsedOrder,
    existing: ExistingOrderSnapshot,
) -> str:
    diffs: list[str] = []
    if parsed.order_date != existing.order_date:
        diffs.append("ngày đơn hàng")
    if parsed.channel != existing.channel:
        diffs.append("kênh bán")
    if parsed.currency != existing.currency:
        diffs.append("tiền tệ")
    if parsed.item_count != existing.item_count:
        diffs.append(
            f"số lượng dòng sản phẩm (tệp có {parsed.item_count}, hệ thống đã lưu {existing.item_count})"
        )
    if not diffs:
        diffs.append("chi tiết sản phẩm, số lượng hoặc đơn giá")
    return (
        f"Đơn hàng '{parsed.external_order_id}' đã tồn tại trong hệ thống nhưng khác "
        + ", ".join(diffs)
        + ". Không tự động ghi đè đơn đã lưu."
    )


def parse_and_validate_sales_csv(
    *,
    filename: str,
    csv_text: str,
    profile: SalesSourceProfile,
    existing_orders: dict[str, ExistingOrderSnapshot],
    column_mapping: dict[str, str] | None = None,
    formula_policy: FormulaPolicy = "REJECT",
    raw_bytes_override: bytes | None = None,
    raw_filename_override: str | None = None,
    extra_warnings: tuple[SalesImportWarning, ...] | list[SalesImportWarning] = (),
) -> SalesCsvParseResult:
    """Validate tabular sales rows and classify orders against existing PostgreSQL orders."""
    if raw_filename_override:
        sanitized_filename, _ = sanitize_import_filename(raw_filename_override)
    else:
        sanitized_filename = sanitize_csv_filename(filename)

    if not isinstance(csv_text, str) or not csv_text.strip():
        raise InvalidSalesDataError("Nội dung tệp dữ liệu không được để trống.")
    if "\x00" in csv_text:
        raise InvalidSalesDataError("Tệp chứa byte NUL không hợp lệ hoặc không phải văn bản UTF-8.")

    csv_utf8_bytes = csv_text.encode("utf-8")
    if raw_bytes_override is None and len(csv_utf8_bytes) > MAX_CSV_BYTES:
        raise PayloadTooLargeError(
            "Kích thước CSV vượt quá giới hạn tối đa 2 MiB.",
            error_code="CSV_TOO_LARGE",
        )

    raw_bytes = raw_bytes_override if raw_bytes_override is not None else csv_utf8_bytes
    file_size = len(raw_bytes)
    checksum = hashlib.sha256(raw_bytes).hexdigest()
    normalized_text = csv_text[1:] if csv_text.startswith("\ufeff") else csv_text

    try:
        reader = csv.reader(io.StringIO(normalized_text, newline=""), delimiter=",")
        header_row = next(reader, None)
    except csv.Error as exc:
        raise InvalidSalesDataError("Cấu trúc CSV không hợp lệ, không thể phân tích cú pháp.") from exc

    if header_row is None:
        raise InvalidSalesDataError("Tệp rỗng, thiếu dòng tiêu đề.")

    col_map, applied_mapping = resolve_header_mapping(
        header_row,
        column_mapping=column_mapping,
    )
    expected_col_count = len(header_row)
    has_currency_col = "currency" in col_map

    errors: list[SalesImportErrorItem] = []
    valid_row_records: list[tuple[int, str, date, str, str, str, str, str, int, Decimal, Decimal, str | None]] = []
    order_headers: dict[str, tuple[date, str, str, str | None]] = {}
    order_skus: dict[str, set[str]] = defaultdict(set)
    orders_with_row_errors: set[str] = set()
    zero_price_count = 0
    total_rows = 0

    try:
        for row_number, raw_cells in enumerate(reader, start=2):
            if not any(cell.strip() for cell in raw_cells):
                continue

            total_rows += 1
            if total_rows > MAX_CSV_DATA_ROWS:
                raise InvalidSalesDataError(
                    f"Tệp CSV vượt quá giới hạn tối đa {MAX_CSV_DATA_ROWS:,} dòng dữ liệu.".replace(",", ".")
                )

            if len(raw_cells) != expected_col_count:
                raw_ord_guess = _get_cell(raw_cells, col_map, "order_id") or None
                if raw_ord_guess:
                    orders_with_row_errors.add(raw_ord_guess)
                errors.append(
                    SalesImportErrorItem(
                        row_number=row_number,
                        field_name=None,
                        error_code="MALFORMED_ROW",
                        message=(
                            f"Dòng {row_number} có {len(raw_cells)} cột, "
                            f"không khớp tiêu đề ({expected_col_count} cột)."
                        ),
                        order_id_ref=raw_ord_guess,
                        product_id_ref=None,
                    )
                )
                continue

            order_id = _get_cell(raw_cells, col_map, "order_id")
            product_id = _get_cell(raw_cells, col_map, "product_id")
            product_name = _get_cell(raw_cells, col_map, "product_name")
            category = _get_cell(raw_cells, col_map, "category") or "Chưa phân loại"
            channel = _get_cell(raw_cells, col_map, "channel") or "Không xác định"
            raw_branch_code = _get_cell(raw_cells, col_map, "branch_code")
            branch_code: str | None = raw_branch_code or None
            order_status = _get_cell(raw_cells, col_map, "order_status").lower()
            raw_date = _get_cell(raw_cells, col_map, "order_date")
            raw_qty = _get_cell(raw_cells, col_map, "quantity")
            raw_price = _get_cell(raw_cells, col_map, "unit_price")
            raw_currency = _get_cell(raw_cells, col_map, "currency").upper()

            def _record_row_error(
                field_name: str | None,
                error_code: str,
                message: str,
            ) -> None:
                if order_id:
                    orders_with_row_errors.add(order_id)
                errors.append(
                    SalesImportErrorItem(
                        row_number=row_number,
                        field_name=field_name,
                        error_code=error_code,
                        message=message,
                        order_id_ref=order_id or None,
                        product_id_ref=product_id or None,
                    )
                )

            if order_status in CANCELLED_STATUS_VALUES:
                _record_row_error(
                    "order_status",
                    "CANCELLED_TRANSACTION",
                    "Giao dịch có trạng thái hủy/hoàn trả chưa được hỗ trợ nhập trong phiên bản hiện tại.",
                )
                continue

            if formula_policy == "REJECT":
                idx_to_field = {c_idx: c_field for c_field, c_idx in col_map.items()}
                formula_bad_field: str | None = None
                formula_detected = False
                for cell_idx, raw_cell_val in enumerate(raw_cells):
                    mapped_field = idx_to_field.get(cell_idx)
                    is_num_col = mapped_field in ("quantity", "unit_price")
                    if _is_formula_like_cell(raw_cell_val, is_numeric_field=is_num_col):
                        formula_detected = True
                        formula_bad_field = mapped_field or header_row[cell_idx].strip() or None
                        break
                if formula_detected:
                    _record_row_error(
                        formula_bad_field,
                        "FORMULA_INJECTION_REJECTED",
                        "Ô dữ liệu bắt đầu bằng ký tự công thức (=, +, -, @) bị từ chối theo chính sách an toàn dữ liệu.",
                    )
                    continue

            if not order_id:
                _record_row_error("order_id", "MISSING_REQUIRED_FIELD", "Thiếu mã đơn hàng (order_id).")
                continue
            if not product_id:
                _record_row_error("product_id", "MISSING_REQUIRED_FIELD", "Thiếu mã sản phẩm (product_id).")
                continue
            if not product_name:
                _record_row_error("product_name", "MISSING_REQUIRED_FIELD", "Thiếu tên sản phẩm (product_name).")
                continue

            if (
                len(order_id) > _MAX_ID_LEN
                or len(product_id) > _MAX_ID_LEN
                or len(product_name) > _MAX_NAME_LEN
                or len(category) > _MAX_SHORT_LEN
                or len(channel) > _MAX_SHORT_LEN
                or (branch_code is not None and len(branch_code) > _MAX_SHORT_LEN)
            ):
                _record_row_error(
                    None,
                    "FIELD_TOO_LONG",
                    "Giá trị mã hoặc tên vượt quá độ dài tối đa cho phép.",
                )
                continue

            if has_currency_col and not raw_currency:
                _record_row_error(
                    "currency",
                    "MISSING_CURRENCY",
                    "Cột currency có mặt trong tệp nhưng bị bỏ trống.",
                )
                continue

            currency = (
                raw_currency
                if has_currency_col
                else (profile.currency if profile.allow_missing_currency_default else "")
            )
            if currency != "VND":
                _record_row_error(
                    "currency",
                    "UNSUPPORTED_CURRENCY",
                    f"Phiên bản hiện tại chỉ hỗ trợ tiền tệ VND, không hỗ trợ '{currency or 'trống'}'.",
                )
                continue

            parsed_date = _parse_date(raw_date)
            if parsed_date is None or parsed_date < MIN_VALID_DATE:
                _record_row_error(
                    "order_date",
                    "INVALID_DATE",
                    "Ngày giao dịch phải đúng định dạng ISO YYYY-MM-DD và từ 2000-01-01 trở đi.",
                )
                continue

            if not _STRICT_INT_RE.fullmatch(raw_qty):
                _record_row_error(
                    "quantity",
                    "INVALID_QUANTITY",
                    "Số lượng phải là số nguyên dương hợp lệ.",
                )
                continue
            quantity = int(raw_qty)
            if quantity < 0:
                _record_row_error(
                    "quantity",
                    "NEGATIVE_QUANTITY_UNCONFIRMED_RETURN",
                    "Số lượng âm (nghi vấn hoàn trả) chưa được hỗ trợ nhập vào sổ đơn hàng.",
                )
                continue
            if quantity == 0:
                _record_row_error(
                    "quantity",
                    "INVALID_QUANTITY",
                    "Số lượng bán phải lớn hơn 0.",
                )
                continue

            try:
                unit_price = Decimal(raw_price)
            except InvalidOperation:
                _record_row_error(
                    "unit_price",
                    "INVALID_UNIT_PRICE",
                    "Đơn giá không phải giá trị số hợp lệ.",
                )
                continue

            if not unit_price.is_finite() or unit_price < 0:
                _record_row_error(
                    "unit_price",
                    "INVALID_UNIT_PRICE",
                    "Đơn giá không được âm hoặc không xác định.",
                )
                continue

            if unit_price != unit_price.to_integral_value():
                _record_row_error(
                    "unit_price",
                    "UNSUPPORTED_CURRENCY_PRECISION",
                    "Tiền tệ VND chỉ chấp nhận độ chính xác nguyên đồng, không chấp nhận phần thập phân lẻ.",
                )
                continue

            unit_price_int = unit_price.quantize(Decimal("1"))
            line_revenue = Decimal(quantity) * unit_price_int
            if unit_price_int > MAX_MONETARY_INTEGER or line_revenue > MAX_MONETARY_INTEGER:
                _record_row_error(
                    "unit_price",
                    "MONETARY_VALUE_OUT_OF_RANGE",
                    "Giá trị tiền tệ vượt quá giới hạn lưu trữ.",
                )
                continue

            existing_header = order_headers.get(order_id)
            current_header = (parsed_date, channel, currency, branch_code)
            if existing_header is None:
                order_headers[order_id] = current_header
            elif existing_header != current_header:
                _record_row_error(
                    "order_id",
                    "INCONSISTENT_ORDER_METADATA",
                    (
                        f"Đơn hàng '{order_id}' có thông tin ngày/kênh/chi nhánh/tiền tệ không nhất quán "
                        "giữa các dòng trong cùng tệp."
                    ),
                )
                continue

            if product_id in order_skus[order_id]:
                _record_row_error(
                    "product_id",
                    "DUPLICATE_LINE_ITEM",
                    f"Sản phẩm '{product_id}' bị lặp lại trong cùng đơn hàng '{order_id}'.",
                )
                continue
            order_skus[order_id].add(product_id)

            if unit_price_int == 0:
                zero_price_count += 1

            valid_row_records.append(
                (
                    row_number,
                    order_id,
                    parsed_date,
                    product_id,
                    product_name,
                    category,
                    channel,
                    currency,
                    quantity,
                    unit_price_int,
                    line_revenue,
                    branch_code,
                )
            )
    except csv.Error as exc:
        raise InvalidSalesDataError("Tệp CSV chứa lỗi cú pháp ở một dòng dữ liệu.") from exc

    if total_rows == 0:
        raise InvalidSalesDataError("Tệp CSV không có dòng dữ liệu nào.")

    # Group rows for orders that had zero line/header errors into canonical orders.
    rows_by_order: dict[str, list[tuple[int, str, date, str, str, str, str, str, int, Decimal, Decimal, str | None]]] = defaultdict(list)
    for rec in valid_row_records:
        rows_by_order[rec[1]].append(rec)

    classified_orders: list[ClassifiedParsedOrder] = []
    order_action_by_id: dict[str, OrderAction] = {}
    new_orders_count = 0
    duplicate_orders_count = 0
    conflict_orders_count = 0

    for ext_order_id, order_rows in rows_by_order.items():
        if ext_order_id in orders_with_row_errors:
            continue
        first_rec = order_rows[0]
        parsed_items = tuple(
            ParsedOrderItem(
                product_id=item[3],
                product_name=item[4],
                category=item[5],
                quantity=item[8],
                unit_price=item[9],
                line_revenue=item[10],
                source_row_number=item[0],
            )
            for item in order_rows
        )
        total_qty = sum(i.quantity for i in parsed_items)
        total_rev = sum((i.line_revenue for i in parsed_items), Decimal(0))
        content_hash = compute_order_content_hash(
            source_namespace=profile.source_namespace,
            external_order_id=ext_order_id,
            order_date=first_rec[2],
            channel=first_rec[6],
            currency=first_rec[7],
            items=parsed_items,
        )
        parsed_order = ParsedOrder(
            external_order_id=ext_order_id,
            order_date=first_rec[2],
            channel=first_rec[6],
            currency=first_rec[7],
            items=parsed_items,
            item_count=len(parsed_items),
            total_quantity=total_qty,
            total_revenue=total_rev,
            content_hash_sha256=content_hash,
            first_row_number=first_rec[0],
            branch_code=first_rec[11],
        )

        existing = existing_orders.get(ext_order_id)
        if existing is None:
            action: OrderAction = "NEW"
            new_orders_count += 1
        elif existing.content_hash_sha256 == parsed_order.content_hash_sha256:
            action = "DUPLICATE_SKIP"
            duplicate_orders_count += 1
        else:
            action = "CONFLICT"
            conflict_orders_count += 1
            errors.append(
                SalesImportErrorItem(
                    row_number=parsed_order.first_row_number,
                    field_name="order_id",
                    error_code="ORDER_CONFLICT",
                    message=_conflict_reason_message(parsed_order, existing),
                    order_id_ref=ext_order_id,
                    product_id_ref=None,
                )
            )

        order_action_by_id[ext_order_id] = action
        classified_orders.append(ClassifiedParsedOrder(order=parsed_order, action=action))

    errors.sort(key=lambda item: (item.row_number, item.error_code))

    preview_rows = tuple(
        SalesPreviewRow(
            row_number=rec[0],
            order_id=rec[1],
            order_date=rec[2],
            product_id=rec[3],
            product_name=rec[4],
            category=rec[5],
            channel=rec[6],
            branch_code=rec[11],
            currency=rec[7],
            quantity=rec[8],
            unit_price=format_decimal_vnd(rec[9]),
            line_revenue=format_decimal_vnd(rec[10]),
            order_action=order_action_by_id[rec[1]],
        )
        for rec in valid_row_records
        if rec[1] in order_action_by_id
    )[:MAX_PREVIEW_SAMPLE_ROWS]

    warnings: list[SalesImportWarning] = list(extra_warnings)
    if zero_price_count > 0:
        warnings.append(
            SalesImportWarning(
                code="ZERO_PRICE_PROMO_WARNING",
                message=f"Có {zero_price_count} dòng sản phẩm có đơn giá 0 VND (hàng tặng/khuyến mãi).",
                count=zero_price_count,
            )
        )
    if duplicate_orders_count > 0:
        warnings.append(
            SalesImportWarning(
                code="DUPLICATE_ORDERS_SKIPPED",
                message=(
                    f"Có {duplicate_orders_count} đơn hàng trùng khớp hoàn toàn với dữ liệu đã lưu "
                    "và sẽ được bỏ qua khi xác nhận."
                ),
                count=duplicate_orders_count,
            )
        )

    all_distinct_orders_in_file = len(rows_by_order.keys() | orders_with_row_errors)
    error_row_count = len({e.row_number for e in errors})
    valid_row_count = len(valid_row_records)

    return SalesCsvParseResult(
        sanitized_filename=sanitized_filename,
        raw_utf8_bytes=raw_bytes,
        file_checksum_sha256=checksum,
        file_size_bytes=file_size,
        total_rows=total_rows,
        valid_rows=valid_row_count,
        error_rows=error_row_count,
        warning_count=sum(w.count for w in warnings),
        total_orders_in_file=all_distinct_orders_in_file,
        new_orders_count=new_orders_count,
        duplicate_orders_count=duplicate_orders_count,
        conflict_orders_count=conflict_orders_count,
        classified_orders=tuple(classified_orders),
        preview_rows=preview_rows,
        errors=tuple(errors),
        warnings=tuple(warnings),
        applied_mapping=applied_mapping,
    )
