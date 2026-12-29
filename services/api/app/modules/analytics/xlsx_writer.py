from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
import io
import re
from typing import Literal, Sequence, Union

import xlsxwriter

XLSX_MEDIA_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)

XlsxCellValue = Union[str, int, float, Decimal, date, datetime, None]
ColumnFormatKind = Literal[
    "auto",
    "text",
    "code",
    "wrap",
    "center",
    "date",
    "int",
    "currency",
    "signed_currency",
    "decimal",
    "percent",
    "signed_percent",
]


@dataclass(frozen=True)
class WorkbookChartSeriesSpec:
    """Single data series bound to a worksheet column range."""

    name: str
    value_col_index: int
    color_hex: str = "#2457D6"
    dash_type: str | None = None


@dataclass(frozen=True)
class WorkbookChartSpec:
    """Native Excel chart specification referencing actual worksheet cells."""

    chart_type: Literal["line", "column", "bar"]
    title: str
    source_sheet_title: str
    category_col_index: int
    series: Sequence[WorkbookChartSeriesSpec]
    header_row_index: int = 0
    first_data_row_index: int = 1
    row_count: int = 0
    max_points: int = 31
    anchor_cell: str = "A12"
    width: int = 760
    height: int = 340
    x_axis_name: str | None = None
    y_axis_name: str | None = None


@dataclass(frozen=True)
class WorkbookSummaryKpi:
    """Structured KPI row displayed on an executive overview / summary sheet."""

    label: str
    value: XlsxCellValue
    format_kind: ColumnFormatKind = "auto"
    note: str = ""


@dataclass(frozen=True)
class WorkbookSheetSpec:
    """Single worksheet definition for multi-sheet OpenXML (.xlsx) workbook generation."""

    title: str
    headers: Sequence[str]
    rows: Sequence[Sequence[XlsxCellValue]]
    column_formats: Sequence[ColumnFormatKind] | None = None
    banner_title: str | None = None
    banner_subtitle: str | None = None
    summary_kpis: Sequence[WorkbookSummaryKpi] | None = None
    totals_row: Sequence[XlsxCellValue] | None = None
    chart: WorkbookChartSpec | None = None
    enable_autofilter: bool = True
    freeze_header: bool = True
    landscape: bool = True


_ILLEGAL_XML_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_FORMULA_PREFIX_CHARS = ("=", "+", "-", "@")
_RAW_CONTROL_PREFIX_CHARS = ("\t", "\r")
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Retail Signal Brand Palette (DESIGN.md)
_NAVY = "#102A43"
_NAVY_SUB = "#1B3A5C"
_COBALT = "#2457D6"
_TEAL = "#0F766E"
_SLATE_DARK = "#132238"
_SLATE_MUTED = "#43556B"
_ZEBRA = "#F8FAFC"
_WHITE = "#FFFFFF"
_BORDER = "#DCE5EF"
_SOFT_BLUE = "#EBF2FF"
_POS_BG = "#ECFDF5"
_POS_FG = "#065F46"
_NEG_BG = "#FEF2F2"
_NEG_FG = "#B91C1C"
_WARN_BG = "#FFFBEB"
_WARN_FG = "#92400E"
_TOTAL_BG = "#E2E8F0"


def sanitize_xlsx_text_cell(value: str | None) -> str:
    """Strip illegal XML 1.0 chars and neutralize spreadsheet formula injection."""
    if value is None:
        return ""
    raw = str(value).replace("\x00", "")
    if not raw:
        return ""
    if raw[0] in _RAW_CONTROL_PREFIX_CHARS:
        cleaned = _ILLEGAL_XML_CHARS_RE.sub("", raw)
        return f"'{cleaned}"
    cleaned = _ILLEGAL_XML_CHARS_RE.sub("", raw)
    if not cleaned:
        return ""
    stripped = cleaned.lstrip(" \t\r\n")
    if stripped and stripped[0] in _FORMULA_PREFIX_CHARS:
        return f"'{cleaned}"
    return cleaned


def _sanitize_sheet_title(raw_title: str, fallback: str) -> str:
    cleaned = _ILLEGAL_XML_CHARS_RE.sub("", raw_title or "").strip()
    cleaned = re.sub(r"[:\\/?*\[\]]", "-", cleaned).strip("'")
    if not cleaned:
        return fallback
    return cleaned[:31]


def _infer_column_format(header: str) -> ColumnFormatKind:
    h = header.lower()
    if any(k in h for k in ("mã sản phẩm", "mã sku", "mã đơn vị", "mã phiếu", "mã chi nhánh")):
        return "code"
    if any(k in h for k in ("ngày", "từ ngày", "đến ngày")) and "thứ" not in h:
        return "date"
    if "chênh lệch" in h or "lợi nhuận gộp" in h or "lãi gộp" in h:
        return "signed_currency"
    if "(vnd)" in h or "doanh thu" in h or "giá vốn" in h or "đơn tb" in h or "giá bán" in h or "giá trị" in h or "cận " in h:
        return "currency"
    if "tăng trưởng" in h or "biến động (%)" in h or "tỷ trọng biến động" in h or "biên lãi" in h:
        return "signed_percent"
    if "(%)" in h or "tỷ trọng" in h or "tỷ lệ" in h:
        return "percent"
    if any(k in h for k in ("hạng", "ngày thứ", "đơn vị")):
        return "center"
    if any(k in h for k in ("số đơn", "số lượng", "sản lượng", "ngưỡng", "số dòng", "dòng trùng")):
        return "int"
    if any(k in h for k in ("tên sản phẩm", "ghi chú", "chi tiết", "nguyên tắc", "hạng mục", "chi nhánh", "căn cứ")):
        return "wrap"
    return "auto"


def _parse_iso_date_value(val: XlsxCellValue) -> date | None:
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    if isinstance(val, str):
        s = val.strip()
        if _ISO_DATE_RE.fullmatch(s):
            try:
                return date.fromisoformat(s)
            except ValueError:
                return None
    return None


def _build_formats(wb: xlsxwriter.Workbook) -> dict[str, object]:
    base_font = {"font_name": "Calibri", "font_size": 10.5, "font_color": _SLATE_DARK}
    cell_border = {"border": 1, "border_color": _BORDER}

    def _pair(extra: dict[str, object]) -> tuple[object, object]:
        even_fmt = wb.add_format({**base_font, **cell_border, "bg_color": _WHITE, "valign": "vcenter", **extra})
        odd_fmt = wb.add_format({**base_font, **cell_border, "bg_color": _ZEBRA, "valign": "vcenter", **extra})
        return even_fmt, odd_fmt

    return {
        "banner_title": wb.add_format(
            {
                "font_name": "Calibri",
                "font_size": 14,
                "bold": True,
                "font_color": _WHITE,
                "bg_color": _NAVY,
                "valign": "vcenter",
                "indent": 1,
            }
        ),
        "banner_sub": wb.add_format(
            {
                "font_name": "Calibri",
                "font_size": 10,
                "font_color": "#CBD5E1",
                "bg_color": _NAVY_SUB,
                "valign": "vcenter",
                "indent": 1,
            }
        ),
        "section_title": wb.add_format(
            {
                "font_name": "Calibri",
                "font_size": 11.5,
                "bold": True,
                "font_color": _NAVY,
                "bg_color": _SOFT_BLUE,
                "border": 1,
                "border_color": _BORDER,
                "valign": "vcenter",
                "indent": 1,
            }
        ),
        "header": wb.add_format(
            {
                "font_name": "Calibri",
                "font_size": 10.5,
                "bold": True,
                "font_color": _WHITE,
                "bg_color": _NAVY,
                "border": 1,
                "border_color": "#1E3A5F",
                "align": "center",
                "valign": "vcenter",
                "text_wrap": True,
            }
        ),
        "text": _pair({"align": "left"}),
        "code": _pair({"align": "left", "num_format": "@", "font_name": "Consolas", "font_size": 10}),
        "wrap": _pair({"align": "left", "text_wrap": True}),
        "center": _pair({"align": "center"}),
        "date": _pair({"align": "center", "num_format": "dd/mm/yyyy"}),
        "int": _pair({"align": "right", "num_format": "#,##0"}),
        "currency": _pair({"align": "right", "num_format": "#,##0"}),
        "signed_currency": _pair({"align": "right", "num_format": "+#,##0;-#,##0;0"}),
        "decimal": _pair({"align": "right", "num_format": "#,##0.00"}),
        "percent": _pair({"align": "right", "num_format": '0.00"%"'}),
        "signed_percent": _pair({"align": "right", "num_format": '+0.00"%";-0.00"%";0.00"%"'}),
        "total_label": wb.add_format(
            {
                **base_font,
                "bold": True,
                "bg_color": _TOTAL_BG,
                "top": 2,
                "bottom": 2,
                "left": 1,
                "right": 1,
                "border_color": _NAVY,
                "align": "left",
                "valign": "vcenter",
                "text_wrap": True,
            }
        ),
        "total_num": wb.add_format(
            {
                **base_font,
                "bold": True,
                "bg_color": _TOTAL_BG,
                "top": 2,
                "bottom": 2,
                "left": 1,
                "right": 1,
                "border_color": _NAVY,
                "align": "right",
                "valign": "vcenter",
                "num_format": "#,##0",
            }
        ),
        "total_pct": wb.add_format(
            {
                **base_font,
                "bold": True,
                "bg_color": _TOTAL_BG,
                "top": 2,
                "bottom": 2,
                "left": 1,
                "right": 1,
                "border_color": _NAVY,
                "align": "right",
                "valign": "vcenter",
                "num_format": '0.00"%"',
            }
        ),
        "kpi_label": wb.add_format(
            {
                **base_font,
                "bold": True,
                "font_color": _SLATE_MUTED,
                "bg_color": _ZEBRA,
                **cell_border,
                "valign": "vcenter",
            }
        ),
        "kpi_val_num": wb.add_format(
            {
                "font_name": "Calibri",
                "font_size": 11.5,
                "bold": True,
                "font_color": _NAVY,
                "bg_color": _WHITE,
                **cell_border,
                "align": "right",
                "valign": "vcenter",
                "num_format": "#,##0",
            }
        ),
        "kpi_val_signed": wb.add_format(
            {
                "font_name": "Calibri",
                "font_size": 11.5,
                "bold": True,
                "font_color": _NAVY,
                "bg_color": _WHITE,
                **cell_border,
                "align": "right",
                "valign": "vcenter",
                "num_format": "+#,##0;-#,##0;0",
            }
        ),
        "kpi_val_pct": wb.add_format(
            {
                "font_name": "Calibri",
                "font_size": 11.5,
                "bold": True,
                "font_color": _COBALT,
                "bg_color": _WHITE,
                **cell_border,
                "align": "right",
                "valign": "vcenter",
                "num_format": '0.00"%"',
            }
        ),
        "kpi_val_text": wb.add_format(
            {
                "font_name": "Calibri",
                "font_size": 11,
                "bold": True,
                "font_color": _NAVY,
                "bg_color": _WHITE,
                **cell_border,
                "align": "right",
                "valign": "vcenter",
                "text_wrap": True,
            }
        ),
        "kpi_note": wb.add_format(
            {
                "font_name": "Calibri",
                "font_size": 9.5,
                "font_color": _SLATE_MUTED,
                "bg_color": _WHITE,
                **cell_border,
                "align": "left",
                "valign": "vcenter",
                "text_wrap": True,
            }
        ),
        "cf_pos": wb.add_format({"bg_color": _POS_BG, "font_color": _POS_FG, "bold": True}),
        "cf_neg": wb.add_format({"bg_color": _NEG_BG, "font_color": _NEG_FG, "bold": True}),
        "cf_warn": wb.add_format({"bg_color": _WARN_BG, "font_color": _WARN_FG, "bold": True}),
    }


def _write_typed_cell(
    ws: xlsxwriter.worksheet.Worksheet,
    row_idx: int,
    col_idx: int,
    val: XlsxCellValue,
    fmt_kind: ColumnFormatKind,
    fmts: dict[str, object],
    *,
    is_odd: bool,
) -> int:
    """Write a single cell preserving strict Excel types, returning estimated display width."""
    z = 1 if is_odd else 0

    def _pick(key: str) -> object:
        pair = fmts[key]
        return pair[z]  # type: ignore[index]

    if val is None:
        fallback_key = fmt_kind if fmt_kind in ("text", "code", "wrap", "center", "date", "int", "currency", "signed_currency", "decimal", "percent", "signed_percent") else "text"
        ws.write_blank(row_idx, col_idx, None, _pick(fallback_key))
        return 0

    if isinstance(val, bool):
        txt = "Có" if val else "Không"
        ws.write_string(row_idx, col_idx, txt, _pick("center"))
        return len(txt)

    if fmt_kind == "code":
        clean_code = sanitize_xlsx_text_cell(str(val))
        ws.write_string(row_idx, col_idx, clean_code, _pick("code"))
        return len(clean_code)

    if fmt_kind == "date":
        parsed_dt = _parse_iso_date_value(val)
        if parsed_dt is not None:
            ws.write_datetime(
                row_idx,
                col_idx,
                datetime(parsed_dt.year, parsed_dt.month, parsed_dt.day),
                _pick("date"),
            )
            return 12

    if isinstance(val, (int, Decimal, float)):
        num_val = float(val) if isinstance(val, Decimal) else val
        if fmt_kind in ("currency", "signed_currency", "int", "decimal", "percent", "signed_percent"):
            ws.write_number(row_idx, col_idx, num_val, _pick(fmt_kind))
            return len(f"{num_val:,.2f}")
        if isinstance(val, int) or (isinstance(val, Decimal) and val == val.to_integral_value()):
            ws.write_number(row_idx, col_idx, int(val), _pick("int"))
            return len(f"{int(val):,}")
        ws.write_number(row_idx, col_idx, float(val), _pick("decimal"))
        return len(f"{float(val):,.2f}")

    if isinstance(val, datetime):
        ws.write_datetime(row_idx, col_idx, val.replace(tzinfo=None), _pick("date"))
        return 14

    if isinstance(val, date):
        ws.write_datetime(row_idx, col_idx, datetime(val.year, val.month, val.day), _pick("date"))
        return 12

    clean_txt = sanitize_xlsx_text_cell(str(val))
    txt_key = fmt_kind if fmt_kind in ("wrap", "center", "text") else "text"
    ws.write_string(row_idx, col_idx, clean_txt, _pick(txt_key))
    return min(46, len(clean_txt))


def _attach_native_chart(
    wb: xlsxwriter.Workbook,
    ws: xlsxwriter.worksheet.Worksheet,
    chart_spec: WorkbookChartSpec,
    resolved_sheet_titles: dict[str, str],
) -> None:
    if chart_spec.row_count <= 0 or not chart_spec.series:
        return
    src_title = resolved_sheet_titles.get(
        chart_spec.source_sheet_title,
        chart_spec.source_sheet_title,
    )
    chart = wb.add_chart({"type": chart_spec.chart_type})
    point_count = min(chart_spec.row_count, chart_spec.max_points)
    last_row = chart_spec.first_data_row_index + point_count - 1
    for s in chart_spec.series:
        series_cfg: dict[str, object] = {
            "name": s.name,
            "categories": [
                src_title,
                chart_spec.first_data_row_index,
                chart_spec.category_col_index,
                last_row,
                chart_spec.category_col_index,
            ],
            "values": [
                src_title,
                chart_spec.first_data_row_index,
                s.value_col_index,
                last_row,
                s.value_col_index,
            ],
        }
        if chart_spec.chart_type == "line":
            line_style: dict[str, object] = {"color": s.color_hex, "width": 2.25}
            if s.dash_type:
                line_style["dash_type"] = s.dash_type
            series_cfg["line"] = line_style
            series_cfg["marker"] = {"type": "circle", "size": 4, "fill": {"color": s.color_hex}}
        else:
            series_cfg["fill"] = {"color": s.color_hex}
            series_cfg["border"] = {"none": True}
        chart.add_series(series_cfg)

    chart.set_title({"name": chart_spec.title, "name_font": {"name": "Calibri", "size": 12, "bold": True, "color": _NAVY}})
    chart.set_legend({"position": "bottom", "font": {"name": "Calibri", "size": 9.5}})
    if chart_spec.x_axis_name:
        chart.set_x_axis({"name": chart_spec.x_axis_name, "num_font": {"name": "Calibri", "size": 9}})
    else:
        chart.set_x_axis({"num_font": {"name": "Calibri", "size": 9}})
    y_axis_cfg: dict[str, object] = {
        "num_format": "#,##0",
        "num_font": {"name": "Calibri", "size": 9},
        "major_gridlines": {"visible": True, "line": {"color": _BORDER, "dash_type": "dash"}},
    }
    if chart_spec.y_axis_name:
        y_axis_cfg["name"] = chart_spec.y_axis_name
    chart.set_y_axis(y_axis_cfg)
    chart.set_chartarea({"border": {"color": _BORDER}, "fill": {"color": _WHITE}})
    chart.set_plotarea({"border": {"none": True}, "fill": {"color": _WHITE}})
    chart.set_size({"width": chart_spec.width, "height": chart_spec.height})
    ws.insert_chart(chart_spec.anchor_cell, chart)


def build_multi_sheet_workbook_bytes(
    sheets: Sequence[WorkbookSheetSpec],
) -> bytes:
    """Generate a professionally styled N-sheet OpenXML (.xlsx) workbook using XlsxWriter."""
    if not sheets:
        raise ValueError("Workbook requires at least one sheet.")

    buf = io.BytesIO()
    wb = xlsxwriter.Workbook(
        buf,
        {
            "in_memory": True,
            "strings_to_formulas": False,
            "strings_to_urls": False,
            "strings_to_numbers": False,
            "nan_inf_to_errors": True,
            "default_date_format": "dd/mm/yyyy",
        },
    )
    fmts = _build_formats(wb)

    used_titles: set[str] = set()
    resolved_specs: list[tuple[str, WorkbookSheetSpec]] = []
    resolved_title_map: dict[str, str] = {}
    for idx, spec in enumerate(sheets, start=1):
        base_title = _sanitize_sheet_title(spec.title, f"Sheet_{idx}")
        candidate = base_title
        suffix = 2
        while candidate.lower() in used_titles:
            tail = f"_{suffix}"
            candidate = f"{base_title[: max(1, 31 - len(tail))]}{tail}"
            suffix += 1
        used_titles.add(candidate.lower())
        resolved_specs.append((candidate, spec))
        resolved_title_map[spec.title] = candidate

    worksheets: list[tuple[xlsxwriter.worksheet.Worksheet, WorkbookSheetSpec]] = []
    for title, spec in resolved_specs:
        ws = wb.add_worksheet(title)
        worksheets.append((ws, spec))

        num_cols = max(len(spec.headers), 3 if (spec.banner_title or spec.summary_kpis) else 1)
        col_kinds: list[ColumnFormatKind] = []
        for idx, h in enumerate(spec.headers):
            if spec.column_formats and idx < len(spec.column_formats):
                col_kinds.append(spec.column_formats[idx])
            else:
                col_kinds.append(_infer_column_format(str(h)))

        widths: list[int] = [max(len(str(h)) + 4, 12) for h in spec.headers] or [22, 22, 34]
        while len(widths) < num_cols:
            widths.append(18)

        cur_row = 0
        if spec.banner_title:
            ws.set_row(cur_row, 28)
            ws.merge_range(
                cur_row,
                0,
                cur_row,
                num_cols - 1,
                sanitize_xlsx_text_cell(spec.banner_title),
                fmts["banner_title"],
            )
            cur_row += 1
            if spec.banner_subtitle:
                ws.set_row(cur_row, 20)
                ws.merge_range(
                    cur_row,
                    0,
                    cur_row,
                    num_cols - 1,
                    sanitize_xlsx_text_cell(spec.banner_subtitle),
                    fmts["banner_sub"],
                )
                cur_row += 1
            cur_row += 1  # breathing room

        if spec.summary_kpis:
            ws.set_row(cur_row, 22)
            ws.merge_range(
                cur_row,
                0,
                cur_row,
                num_cols - 1,
                "TÓM TẮT CHỈ SỐ CHÍNH",
                fmts["section_title"],
            )
            cur_row += 1
            widths[0] = max(widths[0], 30)
            if num_cols >= 2:
                widths[1] = max(widths[1], 22)
            if num_cols >= 3:
                widths[2] = max(widths[2], 42)
            for kpi in spec.summary_kpis:
                ws.set_row(cur_row, 22)
                ws.write_string(cur_row, 0, sanitize_xlsx_text_cell(kpi.label), fmts["kpi_label"])
                v = kpi.value
                if v is None:
                    ws.write_string(cur_row, 1, "—", fmts["kpi_val_text"])
                elif isinstance(v, (int, float, Decimal)) and not isinstance(v, bool):
                    nv = float(v) if isinstance(v, Decimal) else v
                    if kpi.format_kind in ("percent", "signed_percent"):
                        ws.write_number(cur_row, 1, nv, fmts["kpi_val_pct"])
                    elif kpi.format_kind == "signed_currency":
                        ws.write_number(cur_row, 1, nv, fmts["kpi_val_signed"])
                    else:
                        ws.write_number(cur_row, 1, nv, fmts["kpi_val_num"])
                else:
                    ws.write_string(cur_row, 1, sanitize_xlsx_text_cell(str(v)), fmts["kpi_val_text"])
                if num_cols >= 3:
                    note_txt = sanitize_xlsx_text_cell(kpi.note)
                    if num_cols > 3:
                        ws.merge_range(cur_row, 2, cur_row, num_cols - 1, note_txt, fmts["kpi_note"])
                    else:
                        ws.write_string(cur_row, 2, note_txt, fmts["kpi_note"])
                cur_row += 1
            cur_row += 1

        header_row = cur_row
        if spec.headers:
            ws.set_row(header_row, 28)
            for c_idx, h_text in enumerate(spec.headers):
                ws.write_string(header_row, c_idx, sanitize_xlsx_text_cell(str(h_text)), fmts["header"])
            first_data_row = header_row + 1
            cur_row = first_data_row

            for r_offset, row_vals in enumerate(spec.rows):
                is_odd = (r_offset % 2) == 1
                max_wrap_len = 0
                for c_idx in range(len(spec.headers)):
                    val = row_vals[c_idx] if c_idx < len(row_vals) else None
                    fmt_k = col_kinds[c_idx]
                    w = _write_typed_cell(ws, cur_row, c_idx, val, fmt_k, fmts, is_odd=is_odd)
                    if fmt_k == "wrap" and isinstance(val, str):
                        max_wrap_len = max(max_wrap_len, len(val))
                    widths[c_idx] = min(48, max(widths[c_idx], w + 3))
                if max_wrap_len > 42:
                    est_lines = min(4, max(2, (max_wrap_len // 38) + 1))
                    ws.set_row(cur_row, est_lines * 15)
                else:
                    ws.set_row(cur_row, 20)
                cur_row += 1

            last_data_row = cur_row - 1

            if spec.totals_row and len(spec.totals_row) > 0:
                ws.set_row(cur_row, 23)
                for c_idx in range(len(spec.headers)):
                    t_val = spec.totals_row[c_idx] if c_idx < len(spec.totals_row) else None
                    fmt_k = col_kinds[c_idx]
                    if t_val is None:
                        ws.write_blank(cur_row, c_idx, None, fmts["total_label"])
                    elif isinstance(t_val, (int, float, Decimal)) and not isinstance(t_val, bool):
                        nv = float(t_val) if isinstance(t_val, Decimal) else t_val
                        t_fmt = fmts["total_pct"] if fmt_k in ("percent", "signed_percent") else fmts["total_num"]
                        ws.write_number(cur_row, c_idx, nv, t_fmt)
                    else:
                        ws.write_string(cur_row, c_idx, sanitize_xlsx_text_cell(str(t_val)), fmts["total_label"])
                cur_row += 1

            # Conditional formatting on signed numeric columns & stock status columns
            if last_data_row >= first_data_row:
                for c_idx, fmt_k in enumerate(col_kinds):
                    if fmt_k in ("signed_currency", "signed_percent"):
                        ws.conditional_format(
                            first_data_row,
                            c_idx,
                            last_data_row,
                            c_idx,
                            {"type": "cell", "criteria": "<", "value": 0, "format": fmts["cf_neg"]},
                        )
                        ws.conditional_format(
                            first_data_row,
                            c_idx,
                            last_data_row,
                            c_idx,
                            {"type": "cell", "criteria": ">", "value": 0, "format": fmts["cf_pos"]},
                        )
                    elif "trạng thái tồn" in str(spec.headers[c_idx]).lower() or str(spec.headers[c_idx]).lower() == "trạng thái":
                        ws.conditional_format(
                            first_data_row,
                            c_idx,
                            last_data_row,
                            c_idx,
                            {"type": "text", "criteria": "containing", "value": "Hết hàng", "format": fmts["cf_neg"]},
                        )
                        ws.conditional_format(
                            first_data_row,
                            c_idx,
                            last_data_row,
                            c_idx,
                            {"type": "text", "criteria": "containing", "value": "Sắp hết", "format": fmts["cf_warn"]},
                        )

            if spec.enable_autofilter and len(spec.headers) > 0:
                ws.autofilter(header_row, 0, max(last_data_row, header_row), len(spec.headers) - 1)
            if spec.freeze_header:
                ws.freeze_panes(header_row + 1, 0)
            ws.repeat_rows(header_row, header_row)

        for c_idx, w in enumerate(widths):
            ws.set_column(c_idx, c_idx, w)

        if spec.landscape:
            ws.set_landscape()
        else:
            ws.set_portrait()
        ws.set_paper(9)  # A4
        ws.set_margins(left=0.4, right=0.4, top=0.55, bottom=0.55)
        ws.fit_to_pages(1, 0)
        ws.set_footer("&L&8Bán Lẻ Thông Minh&R&8Trang &P / &N")
        ws.hide_gridlines(2)

    # Attach native Excel charts after all worksheets exist so cross-sheet references resolve cleanly
    for ws, spec in worksheets:
        if spec.chart is not None:
            _attach_native_chart(wb, ws, spec.chart, resolved_title_map)

    wb.close()
    return buf.getvalue()


def build_openxml_workbook_bytes(
    *,
    data_sheet_title: str = "Báo cáo chi tiết",
    headers: Sequence[str],
    rows: Sequence[Sequence[XlsxCellValue]],
    metadata_rows: Sequence[tuple[str, XlsxCellValue]] | None = None,
    column_formats: Sequence[ColumnFormatKind] | None = None,
    overview_sheet: WorkbookSheetSpec | None = None,
) -> bytes:
    """Generate a professionally styled OpenXML (.xlsx) workbook using XlsxWriter.

    Preserves Row-1 header & Row-2..N data contract on Sheet 1 for round-trip compatibility,
    places human-readable verification metadata on Sheet 2 ("Thông tin đối chiếu"), and
    optionally appends Sheet 3 ("Tổng quan & Biểu đồ") with KPI summary cards & native charts.
    """
    meta_pairs = list(metadata_rows or ())
    specs: list[WorkbookSheetSpec] = [
        WorkbookSheetSpec(
            title=data_sheet_title or "Bao cao chi tiet",
            headers=headers,
            rows=rows,
            column_formats=column_formats,
        ),
        WorkbookSheetSpec(
            title="Thông tin đối chiếu",
            headers=("Thuộc tính báo cáo", "Giá trị ghi nhận"),
            rows=[(k, v) for k, v in meta_pairs],
            column_formats=("text", "wrap"),
            enable_autofilter=False,
            landscape=False,
        ),
    ]
    if overview_sheet is not None:
        specs.append(overview_sheet)
    return build_multi_sheet_workbook_bytes(specs)
