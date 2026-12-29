"""Shared Retail Signal brand palette, XlsxWriter format factory, and layout helpers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
import math
import re
from typing import Any, Sequence
from zoneinfo import ZoneInfo

import xlsxwriter

from app.modules.analytics.xlsx_writer import sanitize_xlsx_text_cell

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

# Official Retail Signal Brand Tokens (DESIGN.md)
COLOR_NAVY = "#102A43"
COLOR_NAVY_SUB = "#1B3A5C"
COLOR_COBALT = "#2457D6"
COLOR_COBALT_SOFT = "#EBF2FF"
COLOR_TEAL = "#0F766E"
COLOR_TEAL_SOFT = "#E6F7F5"
COLOR_NEUTRAL = "#F4F7FB"
COLOR_SURFACE = "#FFFFFF"
COLOR_SURFACE_SUBTLE = "#EDF2F7"
COLOR_TEXT_MAIN = "#132238"
COLOR_TEXT_SECONDARY = "#43556B"
COLOR_TEXT_MUTED = "#526177"
COLOR_BORDER = "#DCE5EF"
COLOR_BORDER_STRONG = "#C5D2E0"

COLOR_SUCCESS_BG = "#ECFDF5"
COLOR_SUCCESS_TEXT = "#065F46"
COLOR_WARNING_BG = "#FFFBEB"
COLOR_WARNING_TEXT = "#92400E"
COLOR_DANGER_BG = "#FEF2F2"
COLOR_DANGER_TEXT = "#B91C1C"

PRODUCT_STATUS_LABELS_VI: dict[str, str] = {
    "ACTIVE": "Đang kinh doanh",
    "INACTIVE": "Ngừng kinh doanh",
}

MARGIN_BAND_LABELS_VI: dict[str, str] = {
    "LOSS": "Bán dưới giá vốn",
    "LOW_MARGIN": "Biên mỏng",
    "HEALTHY_MARGIN": "Biên ổn định",
    "HIGH_MARGIN": "Biên cao",
    "MISSING_COST": "Chưa có giá vốn",
}

STOCK_STATUS_LABELS_VI: dict[str, str] = {
    "OUT_OF_STOCK": "Hết hàng",
    "LOW_STOCK": "Sắp hết hàng",
    "IN_STOCK": "Đủ hàng",
    "THRESHOLD_NOT_SET": "Chưa đặt ngưỡng",
    "IN_TRANSIT": "Đang luân chuyển",
}

_INVALID_SHEET_CHARS_RE = re.compile(r"[:\\/?*\[\]]")
_ILLEGAL_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def safe_excel_text(value: Any) -> str:
    """Sanitize untrusted text for Excel cells (XML-safe + formula-injection neutralization)."""
    if value is None:
        return ""
    return sanitize_xlsx_text_cell(str(value))


def pct_points_to_excel_ratio(pct_value: float | Decimal | int | None) -> float | None:
    """Convert percentage-point scale (e.g. 23.64 meaning 23.64%) to Excel ratio (0.2364).

    Using Excel percentage format `0.0%` on 0.2364 displays `23.6%` cleanly instead of `2364.0%`.
    """
    if pct_value is None:
        return None
    val = float(pct_value)
    if not math.isfinite(val):
        return None
    return round(val / 100.0, 6)


def format_date_vi(value: date | None) -> str:
    return value.strftime("%d/%m/%Y") if value is not None else "—"


def format_datetime_vn(value: datetime | None) -> str:
    if value is None:
        return "—"
    dt = value.astimezone(VN_TZ) if value.tzinfo is not None else value
    return dt.strftime("%d/%m/%Y %H:%M (GMT+7)")


def format_vnd_text(value: int | Decimal | None) -> str:
    if value is None:
        return "Chưa có dữ liệu"
    num = int(round(float(value)))
    return f"{num:,}".replace(",", ".") + " ₫"


def map_product_status_vi(status_code: str | None) -> str:
    if not status_code:
        return "Chưa xác định"
    return PRODUCT_STATUS_LABELS_VI.get(str(status_code).upper(), str(status_code))


def map_margin_band_vi(band_code: str | None) -> str:
    if not band_code:
        return "Chưa xác định"
    return MARGIN_BAND_LABELS_VI.get(str(band_code).upper(), str(band_code))


def map_stock_status_vi(stock_code: str | None) -> str:
    if not stock_code:
        return "Chưa xác định"
    return STOCK_STATUS_LABELS_VI.get(str(stock_code).upper(), str(stock_code))


def sanitize_sheet_name(
    raw_name: str,
    used_names_lower: set[str],
    *,
    fallback: str = "Trang",
) -> str:
    """Create a valid, unique, readable Excel worksheet name (<= 31 chars)."""
    cleaned = _ILLEGAL_CTRL_RE.sub("", raw_name or "").strip()
    cleaned = _INVALID_SHEET_CHARS_RE.sub(" - ", cleaned)
    cleaned = " ".join(cleaned.split()).strip("'")
    if not cleaned:
        cleaned = fallback

    if len(cleaned) <= 31:
        base = cleaned
    else:
        # Trim cleanly at word boundary where possible to avoid awkward mid-word cuts
        cut = cleaned[:31]
        if " " in cut and cut.rfind(" ") >= 18:
            base = cut[: cut.rfind(" ")].rstrip(" -&,")
        else:
            base = cut.rstrip(" -&,")
        if not base:
            base = fallback

    candidate = base
    suffix = 2
    while candidate.casefold() in used_names_lower:
        tail = f" ({suffix})"
        max_head = max(1, 31 - len(tail))
        head = base[:max_head].rstrip(" -&,")
        candidate = f"{head}{tail}"
        suffix += 1
    used_names_lower.add(candidate.casefold())
    return candidate


def estimate_wrapped_row_height(
    texts_and_widths: Sequence[tuple[str | None, float]],
    *,
    has_image: bool = False,
    min_height: float = 22.0,
    image_min_height: float = 58.0,
    max_height: float = 128.0,
) -> float:
    """Calculate generous row height accounting for Vietnamese text wrapping and optional thumbnail."""
    max_lines = 1
    for raw_txt, col_width in texts_and_widths:
        if not raw_txt:
            continue
        text = str(raw_txt)
        # Vietnamese characters + bold/diacritics take slightly more horizontal room in Calibri 10pt
        usable_chars = max(8, int(col_width * 0.84))
        total_lines = 0
        for paragraph in text.splitlines() or [""]:
            if not paragraph.strip():
                total_lines += 1
                continue
            words = paragraph.split()
            line_len = 0
            para_lines = 1
            for w in words:
                w_len = len(w)
                if line_len == 0:
                    if w_len > usable_chars:
                        para_lines += math.ceil(w_len / usable_chars) - 1
                        line_len = w_len % usable_chars or usable_chars
                    else:
                        line_len = w_len
                elif line_len + 1 + w_len <= usable_chars:
                    line_len += 1 + w_len
                else:
                    para_lines += 1
                    if w_len > usable_chars:
                        para_lines += math.ceil(w_len / usable_chars) - 1
                        line_len = w_len % usable_chars or usable_chars
                    else:
                        line_len = w_len
            total_lines += max(1, para_lines)
        if total_lines > max_lines:
            max_lines = total_lines

    text_height = 15.0 * max_lines + 8.0
    floor_h = image_min_height if has_image else min_height
    return min(max_height, max(floor_h, text_height))


def create_workbook(
    buf: Any, *, title: str, subject: str, snapshot_token: str = "", data_classification: str = ""
) -> xlsxwriter.Workbook:
    """Create a hardened in-memory XlsxWriter workbook with strict type preservation.

    The data classification travels as a document property: it stays with the file without cluttering the sheets.
    """
    wb = xlsxwriter.Workbook(
        buf,
        {
            "in_memory": True,
            "strings_to_numbers": False,
            "strings_to_formulas": False,
            "strings_to_urls": False,
            "default_date_format": "dd/mm/yyyy",
        },
    )
    wb.set_properties(
        {
            "title": title,
            "subject": subject,
            "author": "Bán Lẻ Thông Minh",
            "company": "Bán Lẻ Thông Minh",
            "comments": f"Mã đối chiếu: {snapshot_token}" if snapshot_token else "Bán Lẻ Thông Minh",
        }
    )
    if data_classification:
        wb.set_custom_property("data_classification", data_classification)
    return wb


@dataclass(frozen=True)
class BrandWorkbookFormats:
    """Reusable XlsxWriter format registry following Retail Signal brand tokens."""

    banner_title: Any
    banner_sub: Any
    section: Any
    sub_banner: Any
    notice_warn: Any
    notice_teal: Any
    notice_info: Any

    # KPI Cards
    kpi_lbl_hero: Any
    kpi_val_hero: Any
    kpi_sub_hero: Any
    kpi_lbl: Any
    kpi_val_vnd: Any
    kpi_val_int: Any
    kpi_val_pct: Any
    kpi_val_txt: Any
    kpi_sub: Any

    # Table headers
    th_left: Any
    th_center: Any
    th_right: Any

    # Zebra cell pairs (normal, zebra)
    txt: tuple[Any, Any]
    txt_bold: tuple[Any, Any]
    code: tuple[Any, Any]
    center: tuple[Any, Any]
    date: tuple[Any, Any]
    int_num: tuple[Any, Any]
    dec1: tuple[Any, Any]
    dec2: tuple[Any, Any]
    vnd: tuple[Any, Any]
    delta: tuple[Any, Any]
    pct: tuple[Any, Any]
    spct: tuple[Any, Any]
    img_cell: tuple[Any, Any]
    missing_img: tuple[Any, Any]

    # Status badges (normal, zebra)
    status_success: Any
    status_warning: Any
    status_danger: Any
    status_neutral: Any

    # Totals row
    tot_lbl: Any
    tot_center: Any
    tot_int: Any
    tot_vnd: Any
    tot_delta: Any
    tot_pct: Any
    tot_spct: Any

    # Links & Meta
    link: Any
    back_link: Any
    meta_key: tuple[Any, Any]
    meta_val: tuple[Any, Any]

    # Conditional formatting
    cf_pos: Any
    cf_neg: Any
    cf_warn: Any


def build_brand_formats(wb: xlsxwriter.Workbook) -> BrandWorkbookFormats:
    """Register all standard brand styles on an XlsxWriter Workbook."""

    def _fmt(props: dict[str, Any]) -> Any:
        base: dict[str, Any] = {
            "font_name": "Calibri",
            "font_size": 10,
            "font_color": COLOR_TEXT_MAIN,
        }
        if props.get("align") in ("left", "right"):
            base["indent"] = 1  # keeps text and numbers off the grid lines
        base.update(props)
        return wb.add_format(base)

    def _pair(extra: dict[str, Any]) -> tuple[Any, Any]:
        base_b = {"border": 1, "border_color": COLOR_BORDER, "valign": "vcenter"}
        return (
            _fmt({**base_b, "bg_color": COLOR_SURFACE, **extra}),
            _fmt({**base_b, "bg_color": COLOR_NEUTRAL, **extra}),
        )

    tot_base = {
        "bold": True,
        "bg_color": COLOR_COBALT_SOFT,
        "font_color": COLOR_NAVY,
        "top": 1,
        "top_color": COLOR_NAVY,
        "bottom": 6,
        "bottom_color": COLOR_NAVY,
        "left": 1,
        "right": 1,
        "left_color": COLOR_BORDER,
        "right_color": COLOR_BORDER,
        "valign": "vcenter",
    }
    money = '#,##0 "₫"'

    return BrandWorkbookFormats(
        banner_title=_fmt(
            {
                "bold": True,
                "font_size": 15,
                "font_color": "#FFFFFF",
                "bg_color": COLOR_NAVY,
                "valign": "vcenter",
                "indent": 1,
            }
        ),
        banner_sub=_fmt(
            {
                "font_size": 10,
                "font_color": "#CBD5E1",
                "bg_color": COLOR_NAVY,
                "valign": "vcenter",
                "indent": 1,
            }
        ),
        section=_fmt(
            {
                "bold": True,
                "font_size": 11,
                "font_color": COLOR_NAVY,
                "bg_color": COLOR_COBALT_SOFT,
                "bottom": 2,
                "bottom_color": COLOR_COBALT,
                "valign": "vcenter",
                "indent": 1,
            }
        ),
        sub_banner=_fmt(
            {
                "bold": True,
                "font_size": 10,
                "font_color": COLOR_TEAL,
                "bg_color": COLOR_TEAL_SOFT,
                "border": 1,
                "border_color": COLOR_TEAL,
                "valign": "vcenter",
                "text_wrap": True,
                "indent": 1,
            }
        ),
        notice_warn=_fmt(
            {
                "bold": True,
                "font_size": 10,
                "font_color": COLOR_WARNING_TEXT,
                "bg_color": COLOR_WARNING_BG,
                "border": 1,
                "border_color": "#F59E0B",
                "text_wrap": True,
                "valign": "vcenter",
            }
        ),
        notice_teal=_fmt(
            {
                "bold": True,
                "font_size": 10,
                "font_color": COLOR_TEAL,
                "bg_color": COLOR_TEAL_SOFT,
                "border": 1,
                "border_color": COLOR_TEAL,
                "text_wrap": True,
                "valign": "vcenter",
            }
        ),
        notice_info=_fmt(
            {
                "font_size": 9.5,
                "font_color": COLOR_TEXT_SECONDARY,
                "bg_color": COLOR_NEUTRAL,
                "border": 1,
                "border_color": COLOR_BORDER_STRONG,
                "text_wrap": True,
                "valign": "vcenter",
            }
        ),
        kpi_lbl_hero=_fmt(
            {
                "bold": True,
                "font_size": 9,
                "font_color": "#CBD5E1",
                "bg_color": COLOR_NAVY,
                "top": 2,
                "top_color": "#60A5FA",
                "left": 1,
                "right": 1,
                "border_color": COLOR_NAVY,
                "valign": "vcenter",
                "indent": 1,
            }
        ),
        kpi_val_hero=_fmt(
            {
                "bold": True,
                "font_size": 15,
                "font_color": "#FFFFFF",
                "bg_color": COLOR_NAVY,
                "left": 1,
                "right": 1,
                "border_color": COLOR_NAVY,
                "num_format": "#,##0",
                "valign": "vcenter",
                "indent": 1,
            }
        ),
        kpi_sub_hero=_fmt(
            {
                "font_size": 9,
                "font_color": "#93C5FD",
                "bg_color": COLOR_NAVY,
                "bottom": 1,
                "left": 1,
                "right": 1,
                "border_color": COLOR_NAVY,
                "valign": "vcenter",
                "indent": 1,
                "text_wrap": True,
            }
        ),
        kpi_lbl=_fmt(
            {
                "bold": True,
                "font_size": 9,
                "font_color": COLOR_TEXT_MUTED,
                "bg_color": COLOR_NEUTRAL,
                "top": 2,
                "top_color": COLOR_COBALT,
                "left": 1,
                "right": 1,
                "border_color": COLOR_BORDER_STRONG,
                "valign": "vcenter",
                "indent": 1,
            }
        ),
        kpi_val_vnd=_fmt(
            {
                "bold": True,
                "font_size": 14,
                "font_color": COLOR_NAVY,
                "bg_color": COLOR_SURFACE,
                "left": 1,
                "right": 1,
                "border_color": COLOR_BORDER_STRONG,
                "num_format": money,
                "valign": "vcenter",
                "indent": 1,
            }
        ),
        kpi_val_int=_fmt(
            {
                "bold": True,
                "font_size": 14,
                "font_color": COLOR_NAVY,
                "bg_color": COLOR_SURFACE,
                "left": 1,
                "right": 1,
                "border_color": COLOR_BORDER_STRONG,
                "num_format": "#,##0",
                "valign": "vcenter",
                "indent": 1,
            }
        ),
        kpi_val_pct=_fmt(
            {
                "bold": True,
                "font_size": 14,
                "font_color": COLOR_TEAL,
                "bg_color": COLOR_SURFACE,
                "left": 1,
                "right": 1,
                "border_color": COLOR_BORDER_STRONG,
                "num_format": "0.0%",
                "valign": "vcenter",
                "indent": 1,
            }
        ),
        kpi_val_txt=_fmt(
            {
                "bold": True,
                "font_size": 12,
                "font_color": COLOR_NAVY,
                "bg_color": COLOR_SURFACE,
                "left": 1,
                "right": 1,
                "border_color": COLOR_BORDER_STRONG,
                "valign": "vcenter",
                "indent": 1,
            }
        ),
        kpi_sub=_fmt(
            {
                "font_size": 9,
                "font_color": COLOR_TEXT_MUTED,
                "bg_color": COLOR_SURFACE,
                "bottom": 1,
                "left": 1,
                "right": 1,
                "border_color": COLOR_BORDER_STRONG,
                "valign": "vcenter",
                "indent": 1,
                "text_wrap": True,
            }
        ),
        th_left=_fmt(
            {
                "bold": True,
                "font_size": 10,
                "font_color": "#FFFFFF",
                "bg_color": COLOR_NAVY,
                "border": 1,
                "border_color": COLOR_NAVY_SUB,
                "align": "left",
                "valign": "vcenter",
                "text_wrap": True,
            }
        ),
        th_center=_fmt(
            {
                "bold": True,
                "font_size": 10,
                "font_color": "#FFFFFF",
                "bg_color": COLOR_NAVY,
                "border": 1,
                "border_color": COLOR_NAVY_SUB,
                "align": "center",
                "valign": "vcenter",
                "text_wrap": True,
            }
        ),
        th_right=_fmt(
            {
                "bold": True,
                "font_size": 10,
                "font_color": "#FFFFFF",
                "bg_color": COLOR_NAVY,
                "border": 1,
                "border_color": COLOR_NAVY_SUB,
                "align": "right",
                "valign": "vcenter",
                "text_wrap": True,
            }
        ),
        txt=_pair({"align": "left", "text_wrap": True}),
        txt_bold=_pair({"align": "left", "bold": True, "text_wrap": True}),
        code=_pair({"align": "center", "bold": True, "font_color": COLOR_NAVY, "num_format": "@"}),
        center=_pair({"align": "center", "text_wrap": True}),
        date=_pair({"align": "center", "num_format": "dd/mm/yyyy"}),
        int_num=_pair({"align": "right", "num_format": "#,##0"}),
        dec1=_pair({"align": "right", "num_format": "#,##0.0"}),
        dec2=_pair({"align": "right", "num_format": "#,##0.00"}),
        vnd=_pair({"align": "right", "num_format": money}),
        delta=_pair({"align": "right", "num_format": "+#,##0;-#,##0;0"}),
        pct=_pair({"align": "right", "num_format": "0.0%"}),
        spct=_pair({"align": "right", "num_format": "+0.0%;-0.0%;0.0%"}),
        img_cell=_pair({"align": "center"}),
        missing_img=_pair(
            {
                "align": "center",
                "italic": True,
                "font_size": 8.5,
                "font_color": COLOR_TEXT_MUTED,
                "text_wrap": True,
            }
        ),
        status_success=_fmt(
            {
                "bold": True,
                "font_size": 9.5,
                "font_color": COLOR_SUCCESS_TEXT,
                "bg_color": COLOR_SUCCESS_BG,
                "border": 1,
                "border_color": COLOR_BORDER,
                "align": "center",
                "valign": "vcenter",
                "text_wrap": True,
            }
        ),
        status_warning=_fmt(
            {
                "bold": True,
                "font_size": 9.5,
                "font_color": COLOR_WARNING_TEXT,
                "bg_color": COLOR_WARNING_BG,
                "border": 1,
                "border_color": COLOR_BORDER,
                "align": "center",
                "valign": "vcenter",
                "text_wrap": True,
            }
        ),
        status_danger=_fmt(
            {
                "bold": True,
                "font_size": 9.5,
                "font_color": COLOR_DANGER_TEXT,
                "bg_color": COLOR_DANGER_BG,
                "border": 1,
                "border_color": COLOR_BORDER,
                "align": "center",
                "valign": "vcenter",
                "text_wrap": True,
            }
        ),
        status_neutral=_fmt(
            {
                "font_size": 9.5,
                "font_color": COLOR_TEXT_SECONDARY,
                "bg_color": COLOR_SURFACE_SUBTLE,
                "border": 1,
                "border_color": COLOR_BORDER,
                "align": "center",
                "valign": "vcenter",
                "text_wrap": True,
            }
        ),
        tot_lbl=_fmt({**tot_base, "align": "left"}),
        tot_center=_fmt({**tot_base, "align": "center"}),
        tot_int=_fmt({**tot_base, "align": "right", "num_format": "#,##0"}),
        tot_vnd=_fmt({**tot_base, "align": "right", "num_format": money}),
        tot_delta=_fmt({**tot_base, "align": "right", "num_format": "+#,##0;-#,##0;0"}),
        tot_pct=_fmt({**tot_base, "align": "right", "num_format": "0.0%"}),
        tot_spct=_fmt({**tot_base, "align": "right", "num_format": "+0.0%;-0.0%;0.0%"}),
        link=_fmt(
            {
                "font_color": COLOR_COBALT,
                "underline": 1,
                "bold": True,
                "valign": "vcenter",
                "align": "left",
                "border": 1,
                "border_color": COLOR_BORDER,
                "bg_color": COLOR_SURFACE,
            }
        ),
        back_link=_fmt(
            {
                "font_color": COLOR_COBALT,
                "underline": 1,
                "bold": True,
                "font_size": 9.5,
                "valign": "vcenter",
                "align": "left",
                "bg_color": COLOR_TEAL_SOFT,
            }
        ),
        meta_key=_pair({"align": "left", "bold": True, "font_color": COLOR_NAVY, "text_wrap": True}),
        meta_val=_pair({"align": "left", "text_wrap": True}),
        cf_pos=_fmt({"font_color": COLOR_SUCCESS_TEXT, "bg_color": COLOR_SUCCESS_BG, "bold": True}),
        cf_neg=_fmt({"font_color": COLOR_DANGER_TEXT, "bg_color": COLOR_DANGER_BG, "bold": True}),
        cf_warn=_fmt({"font_color": COLOR_WARNING_TEXT, "bg_color": COLOR_WARNING_BG, "bold": True}),
    )


def apply_standard_print_setup(
    ws: Any,
    *,
    report_title: str,
    header_row: int | None = None,
    fit_tall: int = 0,
) -> None:
    """Configure clean Landscape A4 print preview with repeating header rows."""
    ws.set_landscape()
    ws.set_paper(9)  # A4
    ws.fit_to_pages(1, fit_tall)
    ws.set_margins(left=0.4, right=0.4, top=0.5, bottom=0.55)
    safe_title = safe_excel_text(report_title).replace("&", "&&")
    ws.set_footer(f"&L{safe_title}&RTrang &P / &N")
    if header_row is not None:
        ws.repeat_rows(header_row, header_row)


def write_internal_sheet_link(ws: Any, row: int, col: int, sheet_name: str, label: str, fmt: Any) -> None:
    """Write a safe internal hyperlink pointing to `'<sheet_name>'!A1`."""
    escaped = sheet_name.replace("'", "''")
    ws.write_url(row, col, f"internal:'{escaped}'!A1", fmt, string=safe_excel_text(label))
