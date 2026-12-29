from __future__ import annotations

import base64
import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
import io
import os
import re
from typing import Literal
import xml.etree.ElementTree as ET
import zipfile

from app.core.errors import InvalidSalesDataError, PayloadTooLargeError

FormulaPolicy = Literal["REJECT", "CACHED_VALUE_ONLY"]

MAX_XLSX_BYTES = 1_572_864
MAX_XLSX_UNCOMPRESSED_BYTES = 10 * 1024 * 1024
MAX_XLSX_SHEETS = 20
MAX_XLSX_COLUMNS = 50
MAX_XLSX_DATA_ROWS = 10_000

_EXCEL_EPOCH_1900 = date(1899, 12, 30)
_BUILTIN_DATE_FORMAT_IDS = frozenset(range(14, 23)) | frozenset({45, 46, 47})
_CELL_REF_RE = re.compile(r"^([A-Z]+)(\d+)$")
_XML_UNSAFE_DOCTYPE_RE = re.compile(rb"<!(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)
_NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_NS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_NS_PKG_REL = "http://schemas.openxmlformats.org/package/2006/relationships"


@dataclass(frozen=True)
class ParsedXlsxWorkbook:
    """Extracted worksheet data and formula/type diagnostics without executing formulas."""

    sanitized_filename: str
    raw_bytes: bytes
    sheet_names: tuple[str, ...]
    selected_sheet: str
    headers: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    csv_text: str
    formula_cells_count: int
    cached_formula_cells_count: int
    row_numbers: tuple[int, ...] = ()  # where each data row stands in the sheet; empty rows are not in `rows`


def sanitize_xlsx_filename(raw_filename: str) -> str:
    if not isinstance(raw_filename, str) or "\x00" in raw_filename:
        raise InvalidSalesDataError("Tên tệp Excel không hợp lệ.")
    cleaned = re.sub(r"[\x00-\x1f\x7f]", "", raw_filename).strip().replace("\\", "/")
    basename = os.path.basename(cleaned).strip()
    if not basename or basename in {".", ".."} or basename.startswith("."):
        raise InvalidSalesDataError("Tên tệp Excel không hợp lệ.")
    lower = basename.lower()
    if lower.endswith(".xlsm") or lower.endswith(".xlsb") or lower.endswith(".xls"):
        raise InvalidSalesDataError(
            "Không hỗ trợ tệp chứa macro (.xlsm) hoặc định dạng Excel cũ (.xls). Vui lòng dùng .xlsx."
        )
    if not lower.endswith(".xlsx"):
        raise InvalidSalesDataError("Chỉ hỗ trợ tệp Excel định dạng .xlsx.")
    return basename[:255]


def decode_base64_xlsx(raw_b64: str) -> bytes:
    cleaned = (raw_b64 or "").strip()
    if "," in cleaned and cleaned.lower().startswith("data:"):
        cleaned = cleaned.split(",", 1)[1].strip()
    if not cleaned:
        raise InvalidSalesDataError("Nội dung tệp Excel không được để trống.")
    try:
        decoded = base64.b64decode(cleaned, validate=True)
    except Exception as exc:
        raise InvalidSalesDataError("Nội dung tệp Excel mã hóa base64 không hợp lệ.") from exc
    if not decoded:
        raise InvalidSalesDataError("Tệp Excel rỗng.")
    if len(decoded) > MAX_XLSX_BYTES:
        raise PayloadTooLargeError(
            "Kích thước tệp Excel (.xlsx) vượt quá giới hạn 1,5 MiB.",
            error_code="XLSX_TOO_LARGE",
        )
    return decoded


def _read_zip_member_bounded(zf: zipfile.ZipFile, member_name: str, *, max_remaining: int) -> bytes:
    info = zf.getinfo(member_name)
    if info.file_size > max_remaining:
        raise PayloadTooLargeError(
            "Tệp Excel giải nén vượt quá giới hạn an toàn cho phép.",
            error_code="XLSX_TOO_LARGE",
        )
    data = zf.read(member_name)
    if len(data) > max_remaining:
        raise PayloadTooLargeError(
            "Tệp Excel giải nén vượt quá giới hạn an toàn cho phép.",
            error_code="XLSX_TOO_LARGE",
        )
    if _XML_UNSAFE_DOCTYPE_RE.search(data):
        raise InvalidSalesDataError("Tệp Excel chứa cấu trúc XML không an toàn.")
    return data


def _col_letters_to_index(letters: str) -> int:
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def _parse_shared_strings(zf: zipfile.ZipFile, *, max_remaining: int) -> tuple[list[str], int]:
    if "xl/sharedStrings.xml" not in zf.namelist():
        return [], max_remaining
    raw = _read_zip_member_bounded(zf, "xl/sharedStrings.xml", max_remaining=max_remaining)
    root = ET.fromstring(raw)
    strings: list[str] = []
    for si in root.findall(f"{{{_NS_MAIN}}}si"):
        parts = [t.text or "" for t in si.iter(f"{{{_NS_MAIN}}}t")]
        strings.append("".join(parts))
    return strings, max_remaining - len(raw)


def _is_date_format_code(fmt: str) -> bool:
    stripped = re.sub(r'"[^"]*"', "", fmt).lower()
    stripped = re.sub(r"\[[^\]]*\]", "", stripped)
    return any(tok in stripped for tok in ("yyyy", "yy", "dd", "mm/"))


def _parse_date_style_indices(zf: zipfile.ZipFile, *, max_remaining: int) -> tuple[set[int], int]:
    if "xl/styles.xml" not in zf.namelist():
        return set(), max_remaining
    raw = _read_zip_member_bounded(zf, "xl/styles.xml", max_remaining=max_remaining)
    root = ET.fromstring(raw)
    custom_date_fmts: set[int] = set()
    num_fmts = root.find(f"{{{_NS_MAIN}}}numFmts")
    if num_fmts is not None:
        for nf in num_fmts.findall(f"{{{_NS_MAIN}}}numFmt"):
            fmt_id_raw = nf.attrib.get("numFmtId")
            code = nf.attrib.get("formatCode", "")
            if fmt_id_raw and fmt_id_raw.isdigit() and _is_date_format_code(code):
                custom_date_fmts.add(int(fmt_id_raw))

    date_xf_indices: set[int] = set()
    cell_xfs = root.find(f"{{{_NS_MAIN}}}cellXfs")
    if cell_xfs is not None:
        for xf_idx, xf in enumerate(cell_xfs.findall(f"{{{_NS_MAIN}}}xf")):
            fmt_id_raw = xf.attrib.get("numFmtId", "")
            if fmt_id_raw.isdigit():
                fmt_id = int(fmt_id_raw)
                if fmt_id in _BUILTIN_DATE_FORMAT_IDS or fmt_id in custom_date_fmts:
                    date_xf_indices.add(xf_idx)
    return date_xf_indices, max_remaining - len(raw)


def _format_numeric_xml_text(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if not cleaned:
        return ""
    try:
        dec = Decimal(cleaned)
    except InvalidOperation:
        return cleaned
    if not dec.is_finite():
        raise InvalidSalesDataError("Ô số liệu trong tệp Excel không hợp lệ.")
    if dec == dec.to_integral_value():
        return str(dec.to_integral_value())
    return format(dec.normalize(), "f")


def _serial_to_iso_date(raw_text: str) -> str | None:
    try:
        serial = Decimal(raw_text.strip())
    except InvalidOperation:
        return None
    if serial < 1 or serial > 2958465:
        return None
    days = int(serial)
    # Excel 1900 leap-year bug compatibility (serial 60 = non-existent 1900-02-29)
    if days == 60:
        return None
    if days < 60:
        days += 1
    try:
        dt = _EXCEL_EPOCH_1900 + timedelta(days=days)
        return dt.isoformat()
    except OverflowError:
        return None


def _normalize_target_path(target: str) -> str:
    clean = target.strip().lstrip("/")
    if not clean.startswith("xl/"):
        clean = f"xl/{clean}"
    return clean


def _resolve_workbook_sheets(
    zf: zipfile.ZipFile,
    *,
    max_remaining: int,
) -> tuple[list[tuple[str, str]], int]:
    if "xl/workbook.xml" not in zf.namelist() or "xl/_rels/workbook.xml.rels" not in zf.namelist():
        raise InvalidSalesDataError("Tệp Excel thiếu cấu trúc bảng tính chuẩn.")

    wb_raw = _read_zip_member_bounded(zf, "xl/workbook.xml", max_remaining=max_remaining)
    max_remaining -= len(wb_raw)
    rels_raw = _read_zip_member_bounded(zf, "xl/_rels/workbook.xml.rels", max_remaining=max_remaining)
    max_remaining -= len(rels_raw)

    rels_root = ET.fromstring(rels_raw)
    rid_to_target: dict[str, str] = {}
    for rel in rels_root.findall(f"{{{_NS_PKG_REL}}}Relationship"):
        rid = rel.attrib.get("Id", "")
        target = rel.attrib.get("Target", "")
        rel_type = rel.attrib.get("Type", "")
        if "externalLink" in rel_type or rel.attrib.get("TargetMode") == "External":
            raise InvalidSalesDataError("Không chấp nhận tệp Excel có liên kết dữ liệu bên ngoài.")
        if rid and target:
            rid_to_target[rid] = _normalize_target_path(target)

    wb_root = ET.fromstring(wb_raw)
    sheets_el = wb_root.find(f"{{{_NS_MAIN}}}sheets")
    if sheets_el is None:
        raise InvalidSalesDataError("Tệp Excel không chứa trang tính nào.")

    sheets: list[tuple[str, str]] = []
    for sh in sheets_el.findall(f"{{{_NS_MAIN}}}sheet"):
        name = (sh.attrib.get("name") or "").strip()
        rid = sh.attrib.get(f"{{{_NS_REL}}}id", "")
        target = rid_to_target.get(rid, "")
        if name and target and target in zf.namelist():
            sheets.append((name, target))
        if len(sheets) > MAX_XLSX_SHEETS:
            raise InvalidSalesDataError(
                f"Tệp Excel vượt quá giới hạn tối đa {MAX_XLSX_SHEETS} trang tính."
            )
    if not sheets:
        raise InvalidSalesDataError("Không tìm thấy trang tính hợp lệ trong tệp Excel.")
    return sheets, max_remaining


def parse_xlsx_workbook(
    *,
    filename: str,
    raw_bytes: bytes,
    sheet_name: str | None = None,
    formula_policy: FormulaPolicy = "REJECT",
    date_header_names: frozenset[str] = frozenset(),
) -> ParsedXlsxWorkbook:
    """Safely parse a strict OpenXML .xlsx workbook into normalized headers, rows, and CSV text."""
    sanitized_name = sanitize_xlsx_filename(filename)
    if len(raw_bytes) > MAX_XLSX_BYTES:
        raise PayloadTooLargeError(
            "Kích thước tệp Excel (.xlsx) vượt quá giới hạn 1,5 MiB.",
            error_code="XLSX_TOO_LARGE",
        )

    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes))
    except zipfile.BadZipFile as exc:
        raise InvalidSalesDataError("Tệp Excel không hợp lệ hoặc bị hỏng định dạng .xlsx.") from exc

    with zf:
        names = set(zf.namelist())
        for name in names:
            lower_n = name.lower()
            if "vbaproject" in lower_n or lower_n.endswith(".bin") and "vba" in lower_n:
                raise InvalidSalesDataError("Không chấp nhận tệp Excel có chứa macro.")
            if lower_n.startswith("xl/externallinks/"):
                raise InvalidSalesDataError("Không chấp nhận tệp Excel có liên kết bảng tính bên ngoài.")
            if "encryptedpackage" in lower_n:
                raise InvalidSalesDataError("Không thể đọc tệp Excel đang khóa mật khẩu.")

        budget = MAX_XLSX_UNCOMPRESSED_BYTES
        sheets, budget = _resolve_workbook_sheets(zf, max_remaining=budget)
        sheet_names = tuple(name for name, _ in sheets)

        chosen_name, chosen_path = sheets[0]
        if sheet_name and sheet_name.strip():
            req = sheet_name.strip()
            matched = next(((n, p) for n, p in sheets if n == req), None)
            if matched is None:
                raise InvalidSalesDataError(f"Không tìm thấy trang tính '{req}' trong tệp Excel.")
            chosen_name, chosen_path = matched

        shared_strings, budget = _parse_shared_strings(zf, max_remaining=budget)
        date_styles, budget = _parse_date_style_indices(zf, max_remaining=budget)
        ws_raw = _read_zip_member_bounded(zf, chosen_path, max_remaining=budget)

    ws_root = ET.fromstring(ws_raw)
    sheet_data = ws_root.find(f"{{{_NS_MAIN}}}sheetData")
    if sheet_data is None:
        raise InvalidSalesDataError("Trang tính Excel được chọn không có dữ liệu.")

    parsed_grid: list[list[str]] = []
    sheet_rows: list[int] = []
    max_col_idx = 0
    formula_count = 0
    cached_formula_count = 0

    row_elements = sheet_data.findall(f"{{{_NS_MAIN}}}row")
    for row_pos, row_el in enumerate(row_elements, start=1):
        cells_dict: dict[int, str] = {}
        row_max_col = -1
        for col_pos, c_el in enumerate(row_el.findall(f"{{{_NS_MAIN}}}c")):
            ref = c_el.attrib.get("r", "").upper()
            match = _CELL_REF_RE.fullmatch(ref)
            col_idx = _col_letters_to_index(match.group(1)) if match else col_pos
            if col_idx >= MAX_XLSX_COLUMNS:
                raise InvalidSalesDataError(
                    f"Trang tính Excel vượt quá giới hạn tối đa {MAX_XLSX_COLUMNS} cột."
                )
            row_max_col = max(row_max_col, col_idx)
            cell_type = c_el.attrib.get("t", "")
            style_raw = c_el.attrib.get("s", "")
            style_idx = int(style_raw) if style_raw.isdigit() else -1
            f_el = c_el.find(f"{{{_NS_MAIN}}}f")
            v_el = c_el.find(f"{{{_NS_MAIN}}}v")
            is_el = c_el.find(f"{{{_NS_MAIN}}}is")

            val_str = ""
            if f_el is not None:
                formula_count += 1
                if formula_policy == "REJECT":
                    raise InvalidSalesDataError(
                        f"Ô {ref or f'cột {col_idx + 1}'} chứa công thức Excel. "
                        "Chính sách bảo mật mặc định không cho phép tự thực thi hoặc nạp ô công thức."
                    )
                if cell_type == "e" or v_el is None or v_el.text is None or v_el.text.strip().startswith("#"):
                    raise InvalidSalesDataError(
                        f"Ô công thức {ref or f'cột {col_idx + 1}'} không có giá trị đã tính hợp lệ."
                    )
                cached_formula_count += 1
                if cell_type in ("str", "s"):
                    val_str = v_el.text.strip()
                elif style_idx in date_styles:
                    iso_d = _serial_to_iso_date(v_el.text)
                    val_str = iso_d or _format_numeric_xml_text(v_el.text)
                else:
                    val_str = _format_numeric_xml_text(v_el.text)
            elif cell_type == "s":
                if v_el is not None and v_el.text and v_el.text.strip().isdigit():
                    s_idx = int(v_el.text.strip())
                    if 0 <= s_idx < len(shared_strings):
                        val_str = shared_strings[s_idx].strip()
            elif cell_type == "inlineStr":
                if is_el is not None:
                    val_str = "".join(t.text or "" for t in is_el.iter(f"{{{_NS_MAIN}}}t")).strip()
            elif cell_type == "b":
                if v_el is not None and v_el.text:
                    val_str = "true" if v_el.text.strip() == "1" else "false"
            elif cell_type == "e":
                raise InvalidSalesDataError(f"Ô {ref or f'cột {col_idx + 1}'} chứa mã lỗi Excel.")
            elif cell_type == "d":
                if v_el is not None and v_el.text:
                    val_str = v_el.text.strip()[:10]
            elif cell_type == "str":
                if v_el is not None and v_el.text:
                    val_str = v_el.text.strip()
            else:
                if v_el is not None and v_el.text is not None:
                    if style_idx in date_styles:
                        iso_d = _serial_to_iso_date(v_el.text)
                        val_str = iso_d or _format_numeric_xml_text(v_el.text)
                    else:
                        val_str = _format_numeric_xml_text(v_el.text)

            trimmed_val = val_str.lstrip(" \t\r\n")
            if trimmed_val.startswith(("=", "@")) or (
                formula_policy == "REJECT"
                and cell_type in ("s", "inlineStr", "str")
                and trimmed_val.startswith(("+", "-"))
                and not re.fullmatch(r"^[+-]?(?:\d+(?:\.\d+)?|\.\d+)$", trimmed_val)
            ):
                formula_count += 1
                raise InvalidSalesDataError(
                    f"Ô {ref or f'cột {col_idx + 1}'} chứa chuỗi công thức bị từ chối theo chính sách an toàn."
                )

            cells_dict[col_idx] = val_str

        if row_max_col < 0 or not any(v.strip() for v in cells_dict.values()):
            continue
        max_col_idx = max(max_col_idx, row_max_col)
        row_arr = [cells_dict.get(i, "") for i in range(row_max_col + 1)]
        parsed_grid.append(row_arr)
        row_ref = row_el.attrib.get("r", "")
        sheet_rows.append(int(row_ref) if row_ref.isdigit() else row_pos)
        if len(parsed_grid) - 1 > MAX_XLSX_DATA_ROWS:
            raise InvalidSalesDataError(
                f"Trang tính Excel vượt quá giới hạn tối đa {MAX_XLSX_DATA_ROWS:,} dòng dữ liệu.".replace(",", ".")
            )

    if not parsed_grid:
        raise InvalidSalesDataError("Trang tính Excel được chọn không có dòng dữ liệu.")

    width = max_col_idx + 1
    normalized_grid = [r + [""] * (width - len(r)) for r in parsed_grid]
    headers = tuple(h.strip() for h in normalized_grid[0])
    data_rows = normalized_grid[1:]

    # Convert serial numbers on mapped date columns even if Excel omitted cell date numFmtId
    if date_header_names:
        date_col_indices = {
            idx for idx, h in enumerate(headers) if h in date_header_names
        }
        for row_vals in data_rows:
            for col_idx in date_col_indices:
                cell_v = row_vals[col_idx].strip()
                if cell_v.isdigit() and 36526 <= int(cell_v) <= 73050:
                    converted = _serial_to_iso_date(cell_v)
                    if converted:
                        row_vals[col_idx] = converted

    csv_buf = io.StringIO(newline="")
    writer = csv.writer(csv_buf, lineterminator="\n")
    writer.writerow(list(headers))
    for row_vals in data_rows:
        writer.writerow(row_vals)

    return ParsedXlsxWorkbook(
        sanitized_filename=sanitized_name,
        raw_bytes=raw_bytes,
        sheet_names=sheet_names,
        selected_sheet=chosen_name,
        headers=headers,
        rows=tuple(tuple(r) for r in data_rows),
        csv_text=csv_buf.getvalue(),
        formula_cells_count=formula_count,
        cached_formula_cells_count=cached_formula_count,
        row_numbers=tuple(sheet_rows[1:]),
    )
