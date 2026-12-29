"""The two management workbooks: seven sheets for the whole chain, six for one store.

The first sheet is the page a director reads and prints; every other sheet is one table with a filter, a frozen
header and a total row.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
import io
from typing import Any, Literal

import xlsxwriter
from xlsxwriter.utility import xl_range, xl_rowcol_to_cell

from app.modules.analytics.key_report import KeyReport, PlaceForecast, StockLine, format_growth, snapshot_token
from app.modules.analytics.profit_overview import THIN_MARGIN_PCT, is_poor_earner
from app.modules.analytics.profit_schemas import ProfitFigures
from app.modules.analytics.xlsx_styles import (
    COLOR_BORDER,
    COLOR_COBALT,
    COLOR_COBALT_SOFT,
    COLOR_DANGER_BG,
    COLOR_DANGER_TEXT,
    COLOR_NAVY,
    COLOR_NAVY_SUB,
    COLOR_SUCCESS_BG,
    COLOR_SUCCESS_TEXT,
    COLOR_TEAL,
    COLOR_TEXT_MAIN,
    COLOR_TEXT_MUTED,
    COLOR_WARNING_BG,
    COLOR_WARNING_TEXT,
    apply_standard_print_setup,
    create_workbook,
    estimate_wrapped_row_height,
    format_date_vi,
    format_datetime_vn,
    format_vnd_text,
    safe_excel_text,
    sanitize_sheet_name,
)
from app.modules.inventory.branch_stock import StockPlace
from app.modules.recommendations.policy_schemas import PolicyCard

# Calibri letters are narrower than the digits Excel measures columns in
_TEXT_FIT = 1.15
ZEBRA = ("#FFFFFF", "#F8FAFC")
VIOLET_SOFT = "#F3E8FF"
VIOLET = "#6D28D9"
VND = '#,##0 "₫"'
GROWTH = "+0.0%;-0.0%;0.0%"

Kind = Literal["index", "code", "date", "center", "text", "note", "int", "dec", "vnd", "pct", "growth"]
Tone = Literal["bad", "warn", "good"]

_KIND: dict[str, dict[str, Any]] = {
    "index": {"align": "center"},
    "code": {"align": "center", "bold": True, "font_color": COLOR_NAVY, "num_format": "@"},
    "date": {"align": "center", "num_format": "dd/mm/yyyy"},
    "center": {"align": "center", "text_wrap": True},
    "text": {"align": "left", "indent": 1, "text_wrap": True},
    "note": {"align": "left", "indent": 1, "text_wrap": True},
    "int": {"align": "right", "indent": 1, "num_format": "#,##0"},
    "dec": {"align": "right", "indent": 1, "num_format": "#,##0.0"},
    "vnd": {"align": "right", "indent": 1, "num_format": VND},
    "pct": {"align": "right", "indent": 1, "num_format": "0.0%"},
    "growth": {"align": "right", "indent": 1, "num_format": GROWTH},
}
_TONE: dict[str, dict[str, Any]] = {
    "bad": {"bg_color": COLOR_DANGER_BG, "font_color": COLOR_DANGER_TEXT, "bold": True},
    "warn": {"bg_color": COLOR_WARNING_BG, "font_color": COLOR_WARNING_TEXT, "bold": True},
    "good": {"font_color": COLOR_SUCCESS_TEXT, "bold": True},
}
_SEVERITY_VI = {"CRITICAL": "Khẩn cấp", "WARNING": "Cần xem sớm", "INFO": "Theo dõi"}
_LANE_VI = {
    "RESTOCK": "Nhập / bổ sung",
    "TRANSFER": "Điều chuyển",
    "CLEAR_STOCK": "Xả tồn",
    "REVIEW_PRICE": "Rà soát giá",
}
_STATE_VI = {"READY": "Chờ quyết định", "NEEDS_SETUP": "Thiếu thông tin", "DOCUMENT_OPEN": "Đang thực hiện"}
_WEEKDAYS_VI = ("Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật")


@dataclass(frozen=True)
class Col:
    """`total`: "sum", a (top, bottom, ...) ratio of summed columns by key, or a ready figure."""

    key: str
    title: str
    width: float
    kind: Kind
    value: Callable[[Any], Any]
    total: Any = None
    tone: Callable[[Any], Tone | None] | None = None


class _Book:
    """A workbook with cached cell formats and the few shapes both reports are made of."""

    def __init__(self, wb: xlsxwriter.Workbook, report: KeyReport) -> None:
        self.wb = wb
        self.report = report
        self._formats: dict[tuple[tuple[str, Any], ...], Any] = {}
        self._names: set[str] = set()

    def fmt(self, **props: Any) -> Any:
        key = tuple(sorted(props.items()))
        if key not in self._formats:
            base = {"font_name": "Calibri", "font_size": 10, "font_color": COLOR_TEXT_MAIN, "valign": "vcenter"}
            self._formats[key] = self.wb.add_format({**base, **props})
        return self._formats[key]

    def cell(self, kind: Kind, *, odd: bool = False, tone: Tone | None = None) -> Any:
        props = {"border": 1, "border_color": COLOR_BORDER, "bg_color": ZEBRA[odd], **_KIND[kind]}
        return self.fmt(**{**props, **(_TONE[tone] if tone else {})})

    def sheet(self, name: str, *, columns: int, tab: str) -> Any:
        number = len(self._names) + 1
        ws = self.wb.add_worksheet(sanitize_sheet_name(f"{number:02d}. {name}", self._names))
        ws.hide_gridlines(2)
        ws.set_tab_color(tab)
        report = self.report
        last = columns - 1
        ws.set_row(0, 32)
        ws.merge_range(
            0,
            0,
            0,
            last,
            safe_excel_text(f"{report.title.upper()} — {name.upper()}"),
            self.fmt(bold=True, font_size=15, font_color="#FFFFFF", bg_color=COLOR_NAVY, indent=1),
        )
        ws.set_row(1, 21)
        ws.merge_range(
            1,
            0,
            1,
            last,
            safe_excel_text(
                f"Áp dụng: {report.scope_label}   |   Kỳ dữ liệu: {report.period_label}   |   "
                f"Người xuất: {report.exported_by}   |   Xuất lúc {format_datetime_vn(report.exported_at)}"
            ),
            self.fmt(font_size=10, font_color="#E2E8F0", bg_color=COLOR_NAVY_SUB, indent=1),
        )
        ws.set_row(2, 8)
        apply_standard_print_setup(ws, report_title=f"{report.title} — {report.scope_label} — {report.period_label}")
        return ws

    def section(self, ws: Any, row: int, columns: int, title: str, *, color: str = COLOR_COBALT) -> int:
        ws.set_row(row, 23)
        look = self.fmt(bold=True, font_size=11.5, font_color="#FFFFFF", bg_color=color, indent=1)
        ws.merge_range(row, 0, row, columns - 1, safe_excel_text(title), look)
        return row + 1

    def note(self, ws: Any, row: int, columns: int, text: str, *, tone: Tone | None = None) -> int:
        colors = {"bg_color": "#F8FAFC", "font_color": COLOR_TEXT_MUTED}
        if tone:
            colors = {key: _TONE[tone].get(key, colors[key]) for key in colors}
        look = self.fmt(italic=not tone, text_wrap=True, indent=1, border=1, border_color=COLOR_BORDER, **colors)
        ws.merge_range(row, 0, row, columns - 1, safe_excel_text(text), look)
        return row + 1

    def table(
        self,
        ws: Any,
        row: int,
        cols: Sequence[Col],
        rows: Sequence[Any],
        *,
        main: bool = False,
        pinned: int = 0,
        total: bool = True,
        set_widths: bool = True,
    ) -> int:
        """Write a table and return the first free row. `main` gets the filter, the frozen header and print titles."""
        ws.set_row(row, 32)
        for index, col in enumerate(cols):
            if set_widths:
                ws.set_column(index, index, col.width)
            align = _KIND[col.kind]["align"]
            look = self.fmt(
                bold=True,
                font_color="#FFFFFF",
                bg_color=COLOR_NAVY,
                border=1,
                border_color=COLOR_NAVY_SUB,
                text_wrap=True,
                align="center" if align == "right" else align,
                **({"indent": 1} if align == "left" else {}),
            )
            ws.write_string(row, index, safe_excel_text(col.title), look)
        first = row + 1
        for offset, item in enumerate(rows):
            line, odd = first + offset, bool(offset % 2)
            wrapped = []
            for index, col in enumerate(cols):
                value = offset + 1 if col.kind == "index" else col.value(item)
                self.put(ws, line, index, value, self.cell(col.kind, odd=odd, tone=col.tone(item) if col.tone else None))
                if col.kind in ("text", "note") and value:
                    wrapped.append((str(value), col.width * _TEXT_FIT))
            ws.set_row(line, estimate_wrapped_row_height(wrapped, min_height=20))
        end = first + len(rows)
        if not rows:
            ws.merge_range(
                first,
                0,
                first,
                len(cols) - 1,
                "Chưa có số liệu cho mục này trong kỳ đã chọn.",
                self.fmt(italic=True, align="center", font_color=COLOR_TEXT_MUTED, border=1, border_color=COLOR_BORDER),
            )
            ws.set_row(first, 26)
            end = first + 1
        elif total and any(col.total is not None for col in cols):
            self._total_row(ws, end, cols, rows, first=first)
            end += 1
        if main:
            ws.freeze_panes(first, pinned)
            ws.repeat_rows(row)
            if rows:
                ws.autofilter(row, 0, first + len(rows) - 1, len(cols) - 1)
        return end + 1

    def put(self, ws: Any, row: int, col: int, value: Any, look: Any) -> None:
        if value is None or value == "":
            ws.write_blank(row, col, None, look)
        elif isinstance(value, str):
            ws.write_string(row, col, safe_excel_text(value), look)
        elif hasattr(value, "year"):
            ws.write_datetime(row, col, value, look)
        else:
            ws.write_number(row, col, value, look)

    def _total_row(self, ws: Any, row: int, cols: Sequence[Col], rows: Sequence[Any], *, first: int) -> None:
        """Sums follow the filter; ratios are recomputed from those sums, never averaged from the rows."""
        ws.set_row(row, 25)
        base = {
            "bold": True,
            "bg_color": COLOR_COBALT_SOFT,
            "font_color": COLOR_NAVY,
            "left": 1,
            "right": 1,
            "left_color": COLOR_BORDER,
            "right_color": COLOR_BORDER,
            "top": 1,
            "top_color": COLOR_NAVY,
            "bottom": 6,
            "bottom_color": COLOR_NAVY,
        }
        summed = {
            col.key: sum(value for item in rows if (value := col.value(item)) is not None)
            for col in cols
            if col.total == "sum"
        }
        spans = {
            col.key: f"SUBTOTAL(109,{xl_range(first, index, row - 1, index)})"
            for index, col in enumerate(cols)
            if col.total == "sum"
        }
        label_to = next(index for index, col in enumerate(cols) if col.total is not None)
        label = self.fmt(**base, align="left", indent=1)
        if label_to > 1:
            ws.merge_range(row, 0, row, label_to - 1, "TỔNG CỘNG / BÌNH QUÂN", label)
        else:
            ws.write_string(row, 0, "TỔNG CỘNG / BÌNH QUÂN", label)
        for index, col in enumerate(cols[label_to:], start=label_to):
            kind = {key: value for key, value in _KIND[col.kind].items() if key in ("align", "indent", "num_format")}
            look = self.fmt(**{**base, **kind})
            if col.total == "sum":
                ws.write_formula(row, index, f"={spans[col.key]}", look, summed[col.key])
            elif isinstance(col.total, tuple):
                top, *bottom = col.total
                whole = sum(summed[key] for key in bottom)
                formula = f"=IFERROR({spans[top]}/({'+'.join(spans[key] for key in bottom)}),0)"
                ws.write_formula(row, index, formula, look, summed[top] / whole if whole else 0)
            else:
                self.put(ws, row, index, col.total, look)


def render_key_report_xlsx(report: KeyReport) -> bytes:
    buffer = io.BytesIO()
    wb = create_workbook(
        buffer,
        title=f"{report.title} — {report.scope_label}",
        subject=f"Kỳ {report.period_label}",
        snapshot_token=snapshot_token(report),
        data_classification=report.result.data_classification,
    )
    book = _Book(wb, report)
    chain = report.place is None
    has_cost = report.result.can_view_cost
    _write_first_page(book, "Tổng quan điều hành" if chain else "Tổng quan cơ sở")
    if chain and len(report.result.branches) > 0:
        _write_branches(book)
    if chain:
        _write_period(book, "Doanh thu & Lãi lỗ kỳ" if has_cost else "Doanh thu theo kỳ")
        _write_products(book, "Mặt hàng & Biên lãi" if has_cost else "Mặt hàng bán ra")
    else:
        _write_period(book, "Doanh thu theo ngày" if report.result.grain == "day" else "Doanh thu theo kỳ")
        _write_products(book, "Mặt hàng & Lãi lỗ cơ sở" if has_cost else "Mặt hàng cơ sở")
    if report.can_view_stock:
        _write_stock(book, "Tồn kho Cơ sở & Kho tổng" if chain else "Tồn kho cơ sở & Kho tổng")
    if report.can_view_decisions or report.forecasts:
        _write_decisions(book, "Dự báo & Quyết định" if chain else "Việc cần quyết định")
    _write_reference(book)
    wb.close()
    return buffer.getvalue()


# --- Small helpers shared by the sheets -------------------------------------------------------------------------


def _ratio(points: float | None) -> float | None:
    return None if points is None else round(points / 100, 6)


def _arrow(value: float | None, *, unit: str = "%") -> str | None:
    """Direction as a triangle: a cell may not start with a sign, which Excel would read as a formula."""
    if value is None:
        return None
    if abs(value) < 0.05:
        return "Không đổi"
    mark = "▲" if value > 0 else "▼"
    return f"{mark} {abs(value):.1f}{unit}".replace(".", ",")


def _growth_tone(points: float | None) -> Tone | None:
    if points is None or abs(points) < 0.05:
        return None
    return "good" if points > 0 else "bad"


def _margin_tone(row: ProfitFigures) -> Tone | None:
    if row.gross_margin_pct is None:
        return None
    if row.gross_margin_pct < 0:
        return "bad"
    return "warn" if row.gross_margin_pct < THIN_MARGIN_PCT else "good"


def _loss_tone(row: ProfitFigures) -> Tone | None:
    return "bad" if row.gross_profit is not None and row.gross_profit < 0 else None


def _money_cols(report: KeyReport, *, previous: Callable[[Any], tuple[int | None, float | None]] | None) -> list[Col]:
    """Revenue, returns, net revenue, change, and the cost columns when this account may see them."""
    result = report.result
    cols = [Col("revenue", "Doanh thu bán hàng", 20, "vnd", lambda r: r.revenue, "sum")]
    if result.totals.returned_revenue is not None:
        cols.append(Col("returned", "Hàng trả lại", 18, "vnd", lambda r: r.returned_revenue or 0, "sum"))
    cols.append(Col("net", "Doanh thu thuần", 20, "vnd", lambda r: r.net_revenue, "sum"))
    if previous is not None and result.previous is not None:
        cols += [
            Col("before", "Kỳ trước", 20, "vnd", lambda r: previous(r)[0], "sum"),
            Col(
                "change",
                "Tăng / giảm",
                13,
                "growth",
                lambda r: _ratio(previous(r)[1]),
                _ratio(result.previous.net_revenue_growth_pct),
                lambda r: _growth_tone(previous(r)[1]),
            ),
        ]
    if result.can_view_cost:
        cols += [
            Col("cogs", "Giá vốn hàng bán", 20, "vnd", lambda r: r.cogs, "sum"),
            Col("profit", "Lãi gộp / Lỗ gộp", 20, "vnd", lambda r: r.gross_profit, "sum", _loss_tone),
            Col(
                "margin",
                "Biên lãi gộp",
                13,
                "pct",
                lambda r: _ratio(r.gross_margin_pct),
                ("profit", "profit", "cogs"),
                _margin_tone,
            ),
        ]
    return cols


# --- 01. The page to read first ----------------------------------------------------------------------------------

_PAGE_WIDTHS = (6, 11, 25, 20, 13, 14, 20, 13, 13, 15, 30)


def _write_first_page(book: _Book, name: str) -> None:
    report, result = book.report, book.report.result
    width = len(_PAGE_WIDTHS)
    ws = book.sheet(name, columns=width, tab=COLOR_NAVY)
    for index, size in enumerate(_PAGE_WIDTHS):
        ws.set_column(index, index, size)
    row = _write_cards(book, ws, 3)
    row = book.note(ws, row, width, _summary_sentence(report))
    ws.set_row(row - 1, 34)
    ws.set_row(row, 8)
    row += 1
    if report.place is None:
        row = book.section(ws, row, width, "TÓM TẮT CHI NHÁNH")
        row = _branch_summary(book, ws, row)
    else:
        row = book.section(ws, row, width, "SO VỚI KỲ TRƯỚC")
        row = _against_before(book, ws, row)
    row = _write_charts(book, ws, row)
    if report.can_view_decisions:
        row = book.section(ws, row, width, "VẤN ĐỀ ƯU TIÊN CẦN QUYẾT ĐỊNH", color=COLOR_TEAL)
        _priority_rows(book, ws, row)
    ws.freeze_panes(3, 0)


def _write_cards(book: _Book, ws: Any, row: int) -> int:
    report, result = book.report, book.report.result
    totals, before = result.totals, result.previous
    compared = "Chưa có kỳ trước để so sánh"

    def change(value: float | None, unit: str = "%") -> str:
        text = _arrow(value, unit=unit)
        return f"{text} so với kỳ trước" if text else compared

    waiting = f"{report.urgent_count} việc khẩn cấp" if report.can_view_decisions else "Không thuộc quyền xem"
    decisions = ("VIỆC CẦN QUYẾT ĐỊNH", len(report.decisions) if report.can_view_decisions else None, "#,##0", waiting)
    revenue = ("DOANH THU THUẦN", totals.net_revenue, VND, change(before.net_revenue_growth_pct if before else None))
    orders = ("SỐ ĐƠN HÀNG", totals.orders_count, "#,##0", f"Trung bình {format_vnd_text(totals.aov)} mỗi đơn")
    if result.can_view_cost:
        cards = [
            revenue,
            ("LÃI GỘP", totals.gross_profit, VND, change(before.gross_profit_growth_pct if before else None)),
            (
                "BIÊN LÃI GỘP",
                _ratio(totals.gross_margin_pct),
                "0.0%",
                change(before.margin_change_points if before else None, " điểm %"),
            ),
            orders,
        ]
    else:
        cards = [
            revenue,
            orders,
            ("SỐ LƯỢNG BÁN", totals.units_sold, "#,##0", "Tổng sản phẩm bán ra"),
            ("TRUNG BÌNH MỖI ĐƠN", totals.aov, VND, "Doanh thu chia cho số đơn"),
        ]
    if report.place is not None:
        cards.append(("TỶ LỆ HOÀN TRẢ", _ratio(totals.return_rate_pct), "0.0%", "Giá trị trả lại trên doanh thu"))
    else:
        cards.append(decisions)
    looks = (
        (COLOR_COBALT_SOFT, "#1D4ED8"),
        (COLOR_SUCCESS_BG, COLOR_SUCCESS_TEXT),
        (COLOR_WARNING_BG, COLOR_WARNING_TEXT),
        (VIOLET_SOFT, VIOLET),
        (COLOR_COBALT_SOFT, "#1D4ED8"),
    )
    spans = ((0, 2), (3, 4), (5, 6), (7, 9), (10, 10))
    for offset, height in enumerate((20, 32, 20)):
        ws.set_row(row + offset, height)
    for (label, value, number, below), (fill, ink), (left, right) in zip(cards, looks, spans, strict=True):
        if label == "LÃI GỘP" and value is not None and value < 0:
            fill, ink = COLOR_DANGER_BG, COLOR_DANGER_TEXT
        box = {"bg_color": fill, "indent": 1, "left": 5, "right": 5, "left_color": "#FFFFFF", "right_color": "#FFFFFF"}
        lines = (
            (label, book.fmt(**box, bold=True, font_size=9.5, font_color="#475569", top=5, top_color=ink)),
            (
                value if value is not None else "Chưa có số liệu",
                book.fmt(**box, bold=True, font_size=16, font_color=ink, num_format=number, align="left"),
            ),
            (below, book.fmt(**box, font_size=9.5, font_color="#475569")),
        )
        for offset, (content, look) in enumerate(lines):
            if left != right:
                ws.merge_range(row + offset, left, row + offset, right, "", look)
            book.put(ws, row + offset, left, content, look)
    ws.set_row(row + 3, 8)
    return row + 4


def _summary_sentence(report: KeyReport) -> str:
    result = report.result
    parts = [f"Doanh thu thuần kỳ này là {format_vnd_text(result.totals.net_revenue)}"]
    growth = result.previous.net_revenue_growth_pct if result.previous else None
    if growth is not None:
        parts[0] += f", {'tăng' if growth > 0 else 'giảm'} {abs(growth):.1f}% so với kỳ trước".replace(".", ",", 1)
    if result.previous is not None and not result.comparison_is_complete:
        parts.append("Kỳ trước chưa đủ ngày số liệu nên mức tăng giảm chỉ để tham khảo")
    ranked = [b for b in result.branches if b.previous and b.previous.net_revenue_growth_pct is not None]
    if report.place is None and len(ranked) > 1:
        ranked.sort(key=lambda b: b.previous.net_revenue_growth_pct)  # type: ignore[union-attr, arg-type, return-value]
        low, high = ranked[0], ranked[-1]
        parts.append(
            f"{high.location_name} thay đổi tốt nhất ({format_growth(high.previous.net_revenue_growth_pct)}), "  # type: ignore[union-attr]
            f"{low.location_name} kém nhất ({format_growth(low.previous.net_revenue_growth_pct)})"  # type: ignore[union-attr]
        )
    if report.can_view_decisions:
        parts.append(f"Có {len(report.decisions)} việc chờ quyết định, trong đó {report.urgent_count} việc khẩn cấp")
    return ". ".join(parts) + "."


def _page_cols(cols: list[Col]) -> list[Col]:
    """The first page keeps its own column widths, so cards and tables line up."""
    return [Col(c.key, c.title, _PAGE_WIDTHS[i], c.kind, c.value, c.total, c.tone) for i, c in enumerate(cols)]


def _branch_summary(book: _Book, ws: Any, row: int) -> int:
    report, result = book.report, book.report.result
    waiting: dict[str | None, int] = {}
    for card in report.decisions:
        waiting[card.location_id] = waiting.get(card.location_id, 0) + 1
    has_cost = result.can_view_cost
    cols = [
        Col("stt", "STT", 0, "index", lambda b: None),
        Col("code", "Mã cơ sở", 0, "code", lambda b: b.location_code),
        Col("name", "Cơ sở", 0, "text", lambda b: b.location_name),
        Col("net", "Doanh thu thuần", 0, "vnd", lambda b: b.net_revenue, "sum"),
        Col("share", "Tỷ trọng", 0, "pct", lambda b: _ratio(b.revenue_share_pct), "sum"),
        Col(
            "change",
            "So với kỳ trước",
            0,
            "growth",
            lambda b: _ratio(b.previous.net_revenue_growth_pct) if b.previous else None,
            _ratio(result.previous.net_revenue_growth_pct) if result.previous else None,
            lambda b: _growth_tone(b.previous.net_revenue_growth_pct if b.previous else None),
        ),
        Col("profit", "Lãi gộp", 0, "vnd", lambda b: b.gross_profit, "sum", _loss_tone)
        if has_cost
        else Col("units", "Số lượng bán", 0, "int", lambda b: b.units_sold, "sum"),
        Col(
            "margin",
            "Biên lãi gộp",
            0,
            "pct",
            lambda b: _ratio(b.gross_margin_pct),
            _ratio(result.totals.gross_margin_pct),
            _margin_tone,
        )
        if has_cost
        else Col("aov", "TB mỗi đơn", 0, "int", lambda b: b.aov, result.totals.aov),
        Col("orders", "Số đơn", 0, "int", lambda b: b.orders_count, "sum"),
        Col("todo", "Việc cần quyết định", 0, "int", lambda b: waiting.get(b.location_id, 0), "sum"),
        Col("view", "Đánh giá", 0, "note", _branch_comment),
    ]
    return book.table(ws, row, _page_cols(cols), result.branches, set_widths=False)


def _branch_comment(branch: Any) -> str:
    if branch.orders_count == 0:
        return "Không có đơn trong kỳ"
    notes = []
    growth = branch.previous.net_revenue_growth_pct if branch.previous else None
    if growth is not None:
        notes.append("Doanh thu tăng" if growth >= 5 else "Doanh thu giảm" if growth <= -5 else "Doanh thu ổn định")
    if branch.gross_margin_pct is not None:
        notes.append(
            "đang lỗ gộp"
            if branch.gross_margin_pct < 0
            else "biên lãi mỏng"
            if branch.gross_margin_pct < THIN_MARGIN_PCT
            else "biên lãi tốt"
        )
    text = ", ".join(notes) or "Đang theo dõi"
    return text[0].upper() + text[1:]


def _against_before(book: _Book, ws: Any, row: int) -> int:
    """Indicator, this period, the one before, the difference. Spread over the page's own columns."""
    totals, before = book.report.result.totals, book.report.result.previous
    lines: list[tuple[str, Any, Any, float | None, Kind]] = [
        (
            "Doanh thu thuần",
            totals.net_revenue,
            before.net_revenue if before else None,
            before.net_revenue_growth_pct if before else None,
            "vnd",
        ),
        (
            "Số đơn hàng",
            totals.orders_count,
            before.orders_count if before else None,
            before.orders_growth_pct if before else None,
            "int",
        ),
    ]
    if book.report.result.can_view_cost:
        lines += [
            (
                "Lãi gộp",
                totals.gross_profit,
                before.gross_profit if before else None,
                before.gross_profit_growth_pct if before else None,
                "vnd",
            ),
            (
                "Biên lãi gộp",
                _ratio(totals.gross_margin_pct),
                _ratio(before.gross_margin_pct) if before else None,
                before.margin_change_points if before else None,
                "pct",
            ),
        ]
    spans = ((0, 2), (3, 4), (5, 6), (7, 9), (10, 10))
    head = book.fmt(
        bold=True, font_color="#FFFFFF", bg_color=COLOR_NAVY, border=1, border_color=COLOR_NAVY_SUB, align="center"
    )
    ws.set_row(row, 30)
    for title, (left, right) in zip(("Chỉ tiêu", "Kỳ này", "Kỳ trước", "Chênh lệch", "Tăng / giảm"), spans, strict=True):
        if left != right:
            ws.merge_range(row, left, row, right, title, head)
        else:
            ws.write_string(row, left, title, head)
    for offset, (label, now, past, change, kind) in enumerate(lines, start=1):
        line, odd = row + offset, bool(offset % 2 == 0)
        ws.set_row(line, 22)
        gap = now - past if now is not None and past is not None else None
        tone = _growth_tone(change)
        percent: Any = _ratio(change)
        if kind == "pct":
            # A margin moves in points, so the last column says so instead of showing a second percentage
            percent = _arrow(change, unit=" điểm %")
        cells = (
            (label, "text", None),
            (now, kind, None),
            (past, kind, None),
            (gap, "growth" if kind == "pct" else kind, tone),
            (percent, "center" if kind == "pct" else "growth", tone),
        )
        for (value, look, mark), (left, right) in zip(cells, spans, strict=True):
            style = book.cell(look, odd=odd, tone=mark)  # type: ignore[arg-type]
            if left != right:
                ws.merge_range(line, left, line, right, "", style)
            book.put(ws, line, left, value, style)
    return row + len(lines) + 2


def _write_charts(book: _Book, ws: Any, row: int) -> int:
    """Two native charts that read a small data block kept outside the printed page."""
    report, result = book.report, book.report.result
    if not result.points or result.totals.orders_count == 0:
        return row
    anchor = len(_PAGE_WIDTHS) + 2
    has_cost = result.can_view_cost
    titles = ("Doanh thu thuần", *(("Lãi gộp",) if has_cost else ()))
    faint = book.fmt(font_color="#94A3B8", font_size=8, num_format="#,##0")
    sheet = ws.get_name()

    def block(column: int, header: Sequence[str], lines: Sequence[Sequence[Any]]) -> None:
        for index, title in enumerate(header):
            ws.write_string(2, column + index, title, faint)
        for offset, line in enumerate(lines, start=3):
            for index, value in enumerate(line):
                book.put(ws, offset, column + index, value, faint)

    def refs(column: int, index: int, count: int) -> list[Any]:
        return [sheet, 3, column + index, 2 + count, column + index]

    trend = [
        (point.start_date.strftime("%d/%m"), point.net_revenue, *((point.gross_profit,) if has_cost else ()))
        for point in result.points
    ]
    block(anchor, ("Ngày", *titles), trend)
    chart = book.wb.add_chart({"type": "column"})
    chart.add_series(
        {
            "name": "Doanh thu thuần",
            "categories": refs(anchor, 0, len(trend)),
            "values": refs(anchor, 1, len(trend)),
            "fill": {"color": COLOR_COBALT},
            "gap": 60,
        }
    )
    if has_cost:
        line = book.wb.add_chart({"type": "line"})
        line.add_series(
            {
                "name": "Lãi gộp",
                "categories": refs(anchor, 0, len(trend)),
                "values": refs(anchor, 2, len(trend)),
                "line": {"color": "#059669", "width": 2.25},
            }
        )
        chart.combine(line)
    _dress(
        chart,
        "Doanh thu và lãi gộp theo thời gian" if has_cost else "Doanh thu theo thời gian",
        top=max(point.net_revenue for point in result.points),
        labels=len(trend),
    )
    if report.place is None and len(result.branches) > 1:
        shown = [b for b in result.branches if b.location_id]
        other = anchor + 4
        block(
            other,
            ("Cơ sở", *titles),
            [
                (b.location_name.removeprefix("Cơ sở "), b.net_revenue, *((b.gross_profit,) if has_cost else ()))
                for b in shown
            ],
        )
        bars = book.wb.add_chart({"type": "column"})
        for index, (title, color) in enumerate(zip(titles, (COLOR_COBALT, "#059669")), start=1):
            bars.add_series(
                {
                    "name": title,
                    "categories": refs(other, 0, len(shown)),
                    "values": refs(other, index, len(shown)),
                    "fill": {"color": color},
                    "gap": 70,
                }
            )
        _dress(bars, "So sánh các cơ sở", top=max(b.net_revenue for b in shown))
        bars.set_size({"width": 610, "height": 330})
        chart.set_size({"width": 710, "height": 330})
        ws.insert_chart(row, 0, bars, {"x_offset": 6, "y_offset": 6})
        ws.insert_chart(row, 5, chart, {"x_offset": 40, "y_offset": 6})
    else:
        chart.set_size({"width": 1300, "height": 330})
        ws.insert_chart(row, 0, chart, {"x_offset": 6, "y_offset": 6})
    ws.print_area(0, 0, row + 40, len(_PAGE_WIDTHS) - 1)
    for line in range(row, row + 14):
        ws.set_row(line, 19)
    return row + 15


def _dress(chart: Any, title: str, *, top: int, labels: int = 0) -> None:
    text = {"name": "Calibri", "size": 9, "color": COLOR_TEXT_MUTED}
    chart.set_title(
        {"name": title, "name_font": {"name": "Calibri", "size": 12, "bold": True, "color": COLOR_NAVY}, "overlay": False}
    )
    chart.set_legend({"position": "bottom", "font": text})
    chart.set_x_axis(
        {
            "num_font": {**text, "rotation": 0},
            "line": {"color": COLOR_BORDER},
            "interval_unit": max(1, -(-labels // 10)),
            "interval_tick": max(1, -(-labels // 10)),
        }
    )
    chart.set_y_axis(
        {
            "num_font": text,
            "num_format": '#,##0,," tr"' if top >= 10_000_000 else '#,##0.0,," tr"',
            "major_gridlines": {"visible": True, "line": {"color": "#E2E8F0", "width": 0.75}},
            "line": {"none": True},
        }
    )
    chart.set_chartarea({"border": {"color": COLOR_BORDER}})


def _priority_rows(book: _Book, ws: Any, row: int) -> None:
    """The ten most urgent decisions; the full list has its own sheet."""
    cards = book.report.decisions[:10]
    titles = (
        ("STT", 0, 0),
        ("Mã hàng", 1, 1),
        ("Mặt hàng", 2, 3),
        ("Mức độ", 4, 4),
        ("Việc cần làm", 5, 5),
        ("Cơ sở", 6, 6),
        ("Tồn cơ sở", 7, 7),
        ("Tồn Kho tổng", 8, 8),
        ("Đề xuất", 9, 10),
    )
    head = book.fmt(
        bold=True,
        font_color="#FFFFFF",
        bg_color=COLOR_NAVY,
        border=1,
        border_color=COLOR_NAVY_SUB,
        align="center",
        text_wrap=True,
    )
    ws.set_row(row, 30)
    for title, left, right in titles:
        if left != right:
            ws.merge_range(row, left, row, right, title, head)
        else:
            ws.write_string(row, left, title, head)
    for offset, card in enumerate(cards):
        line, odd = row + 1 + offset, bool(offset % 2)
        tone: Tone | None = {"CRITICAL": "bad", "WARNING": "warn"}.get(card.severity)  # type: ignore[assignment]
        values: tuple[tuple[Any, Kind, Tone | None], ...] = (
            (offset + 1, "index", None),
            (card.product_code or "", "code", None),
            (card.product_name, "text", None),
            (_SEVERITY_VI[card.severity], "center", tone),
            (_LANE_VI[card.lane], "center", None),
            (card.location_name, "text", None),
            (card.sellable_units, "int", "bad" if card.sellable_units == 0 else None),
            (card.central_units, "int", None),
            (card.proposal_vi, "note", None),
        )
        for (value, kind, mark), (_, left, right) in zip(values, titles, strict=True):
            look = book.cell(kind, odd=odd, tone=mark)
            if left != right:
                ws.merge_range(line, left, line, right, "", look)
            book.put(ws, line, left, value, look)
        ws.set_row(line, estimate_wrapped_row_height([(card.product_name, 45 * _TEXT_FIT), (card.proposal_vi, 45 * _TEXT_FIT)], min_height=22))
    end = row + 1 + len(cards)
    if not cards:
        end = book.note(ws, row + 1, len(_PAGE_WIDTHS), "Không có việc nào chờ quyết định trong phạm vi này.")
    elif len(book.report.decisions) > len(cards):
        end = book.note(
            ws,
            end,
            len(_PAGE_WIDTHS),
            f"Còn {len(book.report.decisions) - len(cards)} việc khác ở trang {'“Dự báo & Quyết định”' if book.report.place is None else '“Việc cần quyết định”'}.",
        )
    ws.print_area(0, 0, end, len(_PAGE_WIDTHS) - 1)


# --- The detail sheets -------------------------------------------------------------------------------------------


def _write_branches(book: _Book) -> None:
    result = book.report.result
    cols = [
        Col("stt", "STT", 6, "index", lambda b: None),
        Col("code", "Mã cơ sở", 11, "code", lambda b: b.location_code),
        Col("name", "Cơ sở", 28, "text", lambda b: b.location_name),
        Col("orders", "Số đơn", 11, "int", lambda b: b.orders_count, "sum"),
        Col("units", "Số lượng bán", 13, "int", lambda b: b.units_sold, "sum"),
        Col("aov", "Trung bình mỗi đơn", 18, "vnd", lambda b: b.aov, ("revenue", "orders")),
        *_money_cols(
            book.report,
            previous=lambda b: (
                (b.previous.net_revenue, b.previous.net_revenue_growth_pct) if b.previous else (None, None)
            ),
        ),
        Col("share", "Tỷ trọng doanh thu", 13, "pct", lambda b: _ratio(b.revenue_share_pct), "sum"),
    ]
    if result.can_view_cost:
        cols.append(Col("pshare", "Tỷ trọng lãi gộp", 13, "pct", lambda b: _ratio(b.profit_share_pct), "sum"))
    if result.totals.returned_revenue is not None:
        cols.append(
            Col("rate", "Tỷ lệ hoàn trả", 13, "pct", lambda b: _ratio(b.return_rate_pct), ("returned", "revenue"))
        )
    cols.append(Col("view", "Đánh giá", 34, "note", _branch_comment))
    ws = book.sheet("Hiệu suất chi nhánh", columns=len(cols), tab=COLOR_COBALT)
    row = book.section(ws, 3, len(cols), "KẾT QUẢ TỪNG CƠ SỞ")
    book.table(ws, row, cols, result.branches, main=True, pinned=3)


def _write_period(book: _Book, name: str) -> None:
    report, result = book.report, book.report.result
    unit = {"day": "Ngày", "week": "Tuần từ ngày", "month": "Tháng từ ngày"}[result.grain]

    def before(point: Any) -> tuple[int | None, float | None]:
        past = point.previous_net_revenue
        return past, round((point.net_revenue - past) * 100 / past, 2) if past else None

    cols = [
        Col("stt", "STT", 6, "index", lambda p: None),
        Col("start", unit, 14, "date", lambda p: p.start_date),
        Col("weekday", "Thứ", 13, "center", lambda p: _WEEKDAYS_VI[p.start_date.weekday()])
        if result.grain == "day"
        else Col("end", "Đến ngày", 14, "date", lambda p: p.end_date),
        Col("orders", "Số đơn", 11, "int", lambda p: p.orders_count, "sum"),
        Col("units", "Số lượng bán", 13, "int", lambda p: p.units_sold, "sum"),
        *_money_cols(report, previous=before),
    ]
    ws = book.sheet(name, columns=len(cols), tab=COLOR_TEAL)
    grains = {"day": "NGÀY", "week": "TUẦN", "month": "THÁNG"}
    row = book.section(ws, 3, len(cols), f"DIỄN BIẾN THEO {grains[result.grain]}")
    row = book.table(ws, row, cols, result.points, main=True, pinned=2)

    groups = [
        Col("stt", "STT", 6, "index", lambda c: None),
        Col("name", "Nhóm hàng", 0, "text", lambda c: c.category),
        Col("orders", "Số đơn", 11, "int", lambda c: c.orders_count, result.totals.orders_count),
        Col("units", "Số lượng bán", 13, "int", lambda c: c.units_sold, "sum"),
        *_money_cols(report, previous=None),
        Col("share", "Tỷ trọng doanh thu", 13, "pct", lambda c: _ratio(c.revenue_share_pct), "sum"),
    ]
    # The group name needs the room of the two narrow date columns above it
    row = book.section(ws, row, len(cols), "THEO NHÓM HÀNG", color=COLOR_TEAL)
    _wide_name_table(book, ws, row, groups, result.categories)


def _wide_name_table(book: _Book, ws: Any, row: int, cols: Sequence[Col], rows: Sequence[Any]) -> None:
    """Like `table`, with the second column merged over two sheet columns so long names stay readable."""
    head = book.fmt(
        bold=True,
        font_color="#FFFFFF",
        bg_color=COLOR_NAVY,
        border=1,
        border_color=COLOR_NAVY_SUB,
        align="center",
        text_wrap=True,
    )
    places = [0, 1, *range(3, len(cols) + 1)]
    ws.set_row(row, 32)
    for col, left in zip(cols, places, strict=True):
        if left == 1:
            ws.merge_range(row, 1, row, 2, col.title, head)
        else:
            ws.write_string(row, left, col.title, head)
    for offset, item in enumerate(rows):
        line, odd = row + 1 + offset, bool(offset % 2)
        for col, left in zip(cols, places, strict=True):
            look = book.cell(col.kind, odd=odd, tone=col.tone(item) if col.tone else None)
            value = offset + 1 if col.kind == "index" else col.value(item)
            if left == 1:
                ws.merge_range(line, 1, line, 2, "", look)
                ws.set_row(line, estimate_wrapped_row_height([(str(value), 27 * _TEXT_FIT)], min_height=20))
            book.put(ws, line, left, value, look)
    if not rows:
        return
    end = row + 1 + len(rows)
    ws.set_row(end, 25)
    base = {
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
    }
    ws.merge_range(end, 0, end, 2, "TỔNG CỘNG / BÌNH QUÂN", book.fmt(**base, align="left", indent=1))
    at = {col.key: left for col, left in zip(cols, places, strict=True)}
    for col, left in zip(cols[2:], places[2:], strict=True):
        kind = {key: value for key, value in _KIND[col.kind].items() if key in ("align", "indent", "num_format")}
        look = book.fmt(**{**base, **kind})
        if col.total == "sum":
            total = sum(value for item in rows if (value := col.value(item)) is not None)
            ws.write_formula(end, left, f"=SUM({xl_range(row + 1, left, end - 1, left)})", look, total)
        elif isinstance(col.total, tuple):
            top, *bottom = (xl_rowcol_to_cell(end, at[key]) for key in col.total)
            values = [
                sum(value for item in rows if (value := next(c for c in cols if c.key == key).value(item)) is not None)
                for key in col.total
            ]
            whole = sum(values[1:])
            ws.write_formula(
                end, left, f"=IFERROR({top}/({'+'.join(bottom)}),0)", look, values[0] / whole if whole else 0
            )
        else:
            book.put(ws, end, left, col.total, look)


def _write_products(book: _Book, name: str) -> None:
    report, result = book.report, book.report.result

    def comment(product: Any) -> str:
        if product.gross_margin_pct is None:
            return "Chưa có giá vốn" if result.can_view_cost else ""
        if product.gross_margin_pct < 0:
            return "Bán lỗ — xem lại giá"
        if is_poor_earner(product):
            return "Biên mỏng — xem lại giá"
        return "Lãi tốt" if product.gross_margin_pct >= 25 else "Ổn định"

    cols = [
        Col("stt", "STT", 7, "index", lambda p: None),
        Col("code", "Mã hàng", 12, "code", lambda p: p.product_code or p.product_id),
        Col("name", "Mặt hàng", 44, "text", lambda p: p.product_name),
        Col("group", "Nhóm hàng", 26, "text", lambda p: p.category),
        Col("orders", "Số đơn", 11, "int", lambda p: p.orders_count, result.totals.orders_count),
        Col("units", "Số lượng bán", 13, "int", lambda p: p.units_sold, "sum"),
        *_money_cols(report, previous=None),
        Col("share", "Tỷ trọng doanh thu", 13, "pct", lambda p: _ratio(p.revenue_share_pct), "sum"),
    ]
    if result.previous is not None:
        cols.append(
            Col(
                "change",
                "So với kỳ trước",
                13,
                "growth",
                lambda p: _ratio(p.growth_pct),
                _ratio(result.previous.net_revenue_growth_pct),
                lambda p: _growth_tone(p.growth_pct),
            )
        )
    if result.can_view_cost:
        cols.append(Col("view", "Nhận xét", 26, "note", comment, None, _margin_tone))
    ws = book.sheet(name, columns=len(cols), tab="#7C3AED")
    row = book.section(ws, 3, len(cols), "TẤT CẢ MẶT HÀNG CÓ BÁN TRONG KỲ — XẾP THEO DOANH THU")
    row = book.table(ws, row, cols, report.products, main=True, pinned=3)
    book.note(ws, row, len(cols), "Số đơn không cộng dồn theo dòng, vì một đơn có thể gồm nhiều mặt hàng.")


def _write_stock(book: _Book, name: str) -> None:
    report, stock = book.report, book.report.stock
    period = report.result.period
    days = (period.end_date - period.start_date).days + 1 if period else 0
    sold = {product.product_code: product.units_sold / days for product in report.products} if days else {}

    def at(place: StockPlace) -> Callable[[StockLine], Any]:
        return lambda line: stock.units.get(line.pk, {}).get(place.pk)

    def store_tone(place: StockPlace) -> Callable[[StockLine], Tone | None]:
        def tone(line: StockLine) -> Tone | None:
            units = stock.units.get(line.pk, {}).get(place.pk)
            if units == 0:
                return "bad"
            return "warn" if stock.is_short(line.pk, place, product_minimum=line.minimum) else None

        return tone

    def status(line: StockLine) -> str:
        held = [place for place in stock.stores if place.pk in stock.units.get(line.pk, {})]
        out = [place for place in held if stock.at(line.pk, place) == 0]
        short = [p for p in held if p not in out and stock.is_short(line.pk, p, product_minimum=line.minimum)]
        if report.place is not None:
            return "Hết hàng" if out else "Sắp hết hàng" if short else "Đủ hàng"
        parts = []
        if out:
            parts.append(f"Hết hàng tại {len(out)} cơ sở")
        if short:
            parts.append(f"Sắp hết tại {len(short)} cơ sở")
        return "; ".join(parts) or "Đủ hàng"

    def status_tone(line: StockLine) -> Tone:
        text = status(line)
        return "bad" if text.startswith("Hết") else "warn" if text.startswith("Sắp") else "good"

    def cover(line: StockLine) -> float | None:
        daily = sold.get(line.product_code)
        return round(stock.in_stores(line.pk) / daily, 1) if daily else None

    cols = [
        Col("stt", "STT", 7, "index", lambda s: None),
        Col("code", "Mã hàng", 12, "code", lambda s: s.product_code),
        Col("name", "Mặt hàng", 44, "text", lambda s: s.product_name),
        Col("group", "Nhóm hàng", 26, "text", lambda s: s.category),
        Col("unit", "Đơn vị tính", 11, "center", lambda s: s.unit),
        *(
            Col(place.location_id, f"Tồn {place.name.removeprefix('Cơ sở ')}", 14, "int", at(place), "sum", store_tone(place))
            for place in stock.stores
        ),
    ]
    if len(stock.stores) > 1:
        cols.append(Col("stores", "Tổng các cơ sở", 14, "int", lambda s: stock.in_stores(s.pk), "sum"))
    if stock.central:
        cols.append(
            Col("central", f"Tồn {stock.central_name}", 16, "int", lambda s: stock.at_central(s.pk), "sum")
        )
    cols += [
        Col("minimum", "Tồn tối thiểu", 12, "int", lambda s: s.minimum),
        Col("daily", "Bán mỗi ngày", 12, "dec", lambda s: sold.get(s.product_code)),
        Col("cover", "Đủ bán (ngày)", 12, "dec", cover),
        Col("view", "Trạng thái", 28, "note", status, None, status_tone),
    ]
    ws = book.sheet(name, columns=len(cols), tab="#D97706")
    row = book.section(ws, 3, len(cols), "HÀNG CÓ THỂ BÁN NGAY — MẶT HÀNG THIẾU XẾP TRÊN CÙNG")
    book.table(ws, row, cols, report.stock_lines, main=True, pinned=3)


def _write_decisions(book: _Book, name: str) -> None:
    report = book.report
    cols = [
        Col("stt", "STT", 7, "index", lambda c: None),
        Col(
            "level",
            "Mức độ",
            14,
            "center",
            lambda c: _SEVERITY_VI[c.severity],
            None,
            lambda c: {"CRITICAL": "bad", "WARNING": "warn"}.get(c.severity),  # type: ignore[arg-type, return-value]
        ),
        Col("lane", "Việc cần làm", 16, "center", lambda c: _LANE_VI[c.lane]),
        Col("code", "Mã hàng", 12, "code", lambda c: c.product_code or ""),
        Col("name", "Mặt hàng", 42, "text", lambda c: c.product_name),
        Col("place", "Cơ sở", 26, "text", lambda c: c.location_name),
        Col(
            "stock",
            "Tồn cơ sở",
            12,
            "int",
            lambda c: c.sellable_units,
            None,
            lambda c: "bad" if c.sellable_units == 0 else None,
        ),
        Col("central", "Tồn Kho tổng", 13, "int", lambda c: c.central_units),
        Col("daily", "Sức bán mỗi ngày", 13, "dec", lambda c: c.daily_units),
        Col("cover", "Đủ bán (ngày)", 12, "dec", lambda c: c.days_of_cover),
        Col("proposal", "Đề xuất", 56, "note", lambda c: c.proposal_vi),
        Col("state", "Tình trạng", 18, "center", lambda c: _STATE_VI[c.state]),
    ]
    ws = book.sheet(name, columns=len(cols), tab="#DC2626")
    for index, col in enumerate(cols):
        ws.set_column(index, index, col.width)
    row = 3
    if report.forecasts:
        row = book.section(ws, row, len(cols), f"DỰ BÁO DOANH THU {len(report.forecasts[0].days)} NGÀY TỚI", color=COLOR_TEAL)
        row = _forecast_table(book, ws, row, report.forecasts)
    if report.forecast_note_vi:
        row = book.note(ws, row, len(cols), report.forecast_note_vi, tone="warn") + 1
    if report.can_view_decisions:
        row = book.section(ws, row, len(cols), f"{len(report.decisions)} VIỆC CẦN QUYẾT ĐỊNH — VIỆC GẤP XẾP TRÊN CÙNG")
        _decision_table(book, ws, row, cols, report.decisions)


def _decision_table(book: _Book, ws: Any, row: int, cols: Sequence[Col], cards: Sequence[PolicyCard]) -> None:
    book.table(ws, row, cols, cards, set_widths=False)
    if cards:
        ws.autofilter(row, 0, row + len(cards), len(cols) - 1)
    ws.freeze_panes(3, 0)


def _forecast_table(book: _Book, ws: Any, row: int, forecasts: Sequence[PlaceForecast]) -> int:
    """One line per place, one column per day: a week reads left to right."""
    days = [point.day for point in forecasts[0].days]
    head = book.fmt(
        bold=True, font_color="#FFFFFF", bg_color=COLOR_NAVY, border=1, border_color=COLOR_NAVY_SUB, align="center",
        text_wrap=True,
    )
    ws.set_row(row, 32)
    ws.merge_range(row, 0, row, 3, "Phạm vi", head)
    for index, day in enumerate(days, start=4):
        ws.write_string(row, index, f"{_WEEKDAYS_VI[day.weekday()]}\n{day:%d/%m}", head)
    total_at = 4 + len(days)
    ws.write_string(row, total_at, "Tổng 7 ngày", head)
    for offset, forecast in enumerate(forecasts, start=1):
        line, odd = row + offset, bool(offset % 2 == 0)
        ws.set_row(line, 24)
        chain = forecast.place is None
        look = {"border": 1, "border_color": COLOR_BORDER, "bg_color": COLOR_COBALT_SOFT if chain else ZEBRA[odd]}
        ws.merge_range(
            line,
            0,
            line,
            3,
            "Toàn chuỗi" if chain else safe_excel_text(forecast.place.location_name),  # type: ignore[union-attr]
            book.fmt(**look, bold=chain, indent=1),
        )
        money = book.fmt(**look, bold=chain, align="right", num_format=VND)
        for index, point in enumerate(forecast.days, start=4):
            ws.write_number(line, index, point.expected, money)
        span = xl_range(line, 4, line, 3 + len(forecast.days))
        total = book.fmt(**{**look, "bg_color": "#ECFDF5"}, bold=True, align="right", num_format=VND)
        ws.write_formula(line, total_at, f"=SUM({span})", total, sum(point.expected for point in forecast.days))
    return row + len(forecasts) + 2


def _write_reference(book: _Book) -> None:
    """Where the figures come from, how each one is worked out, and proof that the sheets agree."""
    report, result = book.report, book.report.result
    ws = book.sheet("Thông tin đối chiếu", columns=4, tab="#64748B")
    for index, size in enumerate((34, 30, 30, 60)):
        ws.set_column(index, index, size)
    row = book.section(ws, 3, 4, "PHẠM VI BÁO CÁO")
    compared = result.comparison_period
    facts = [
        ("Phạm vi cơ sở", report.scope_label),
        ("Kỳ dữ liệu", report.period_label),
        (
            "Kỳ so sánh",
            f"{format_date_vi(compared.start_date)} – {format_date_vi(compared.end_date)}" if compared else "Không so sánh",
        ),
        ("Nhóm hàng", report.filters.category or "Tất cả nhóm hàng"),
        ("Số liệu cập nhật lúc", format_datetime_vn(result.updated_at)),
        ("Người xuất", report.exported_by),
        ("Thời điểm xuất", format_datetime_vn(report.exported_at)),
        ("Nguồn số liệu", "Giao dịch bán hàng, phiếu trả hàng và sổ kho trong hệ thống"),
        ("Mã đối chiếu tệp", snapshot_token(report)),
    ]
    row = _pairs(book, ws, row, facts)

    row = book.section(ws, row, 4, "KIỂM TRA KHỚP SỐ GIỮA CÁC TRANG", color=COLOR_TEAL)
    checks = [("Cộng theo thời gian", sum(point.net_revenue for point in result.points))]
    if report.place is None and result.branches:
        checks.append(("Cộng theo cơ sở", sum(branch.net_revenue for branch in result.branches)))
    checks += [
        ("Cộng theo nhóm hàng", sum(group.net_revenue for group in result.categories)),
        ("Cộng theo mặt hàng", sum(product.net_revenue for product in report.products)),
    ]
    total = result.totals.net_revenue
    cols = [
        Col("name", "Cách cộng", 34, "text", lambda c: c[0]),
        Col("sum", "Doanh thu thuần", 30, "vnd", lambda c: c[1]),
        Col("gap", "Chênh so với tổng", 30, "vnd", lambda c: c[1] - total),
        Col(
            "ok",
            "Kết quả",
            60,
            "note",
            lambda c: "Khớp" if c[1] == total else "Lệch, cần kiểm tra lại",
            None,
            lambda c: "good" if c[1] == total else "bad",
        ),
    ]
    row = book.table(ws, row, cols, checks, set_widths=False)

    row = book.section(ws, row, 4, "CÁCH TÍNH TỪNG CHỈ TIÊU")
    meanings = [
        ("Doanh thu thuần", "Doanh thu bán hàng trừ giá trị hàng khách trả lại, tính theo ngày nhận hàng trả."),
        ("Số đơn hàng", "Mỗi đơn chỉ đếm một lần, dù đơn có nhiều mặt hàng."),
        ("Tồn có thể bán", "Tồn thực tế trừ hàng đang giữ cho đơn và hàng hỏng hoặc quá hạn."),
        ("Đủ bán (ngày)", "Tồn có thể bán chia cho số lượng bán trung bình mỗi ngày."),
        ("Dự báo 7 ngày", "Ước tính từ lịch sử bán hàng, có sai số; dùng để chuẩn bị hàng, không phải cam kết."),
    ]
    if result.can_view_cost:
        coverage = result.totals.cost_coverage_pct
        meanings[1:1] = [
            ("Giá vốn hàng bán", "Giá vốn bình quân của hàng đã bán, đã trừ phần hàng trả nhập lại kho."),
            (
                "Lãi gộp / Lỗ gộp",
                "Doanh thu thuần trừ giá vốn hàng bán. Chưa trừ tiền thuê mặt bằng, điện nước, lương và thuế."
                + ("" if coverage is None or coverage >= 99.995 else f" Tính trên {coverage:.1f}% doanh thu đã có giá vốn."),
            ),
            ("Biên lãi gộp", "Lãi gộp chia cho doanh thu thuần đã có giá vốn."),
        ]
    _pairs(book, ws, row, meanings)


def _pairs(book: _Book, ws: Any, row: int, pairs: Sequence[tuple[str, str]]) -> int:
    for offset, (label, text) in enumerate(pairs):
        odd = bool(offset % 2)
        look = {"border": 1, "border_color": COLOR_BORDER, "bg_color": ZEBRA[odd], "indent": 1}
        ws.write_string(row, 0, label, book.fmt(**look, bold=True, font_color=COLOR_NAVY))
        ws.merge_range(row, 1, row, 3, safe_excel_text(text), book.fmt(**look, text_wrap=True))
        ws.set_row(row, estimate_wrapped_row_height([(text, 120 * _TEXT_FIT)], min_height=21))
        row += 1
    return row + 1
