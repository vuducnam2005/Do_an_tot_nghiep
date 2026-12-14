from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
import io
import re
from typing import Sequence, Union
from xml.sax.saxutils import escape as xml_escape
import zipfile

XLSX_MEDIA_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)

XlsxCellValue = Union[str, int, float, Decimal, date, datetime, None]


@dataclass(frozen=True)
class WorkbookSheetSpec:
    """Single worksheet definition for multi-sheet OpenXML (.xlsx) workbook generation."""

    title: str
    headers: Sequence[str]
    rows: Sequence[Sequence[XlsxCellValue]]

_ILLEGAL_XML_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_FORMULA_PREFIX_CHARS = ("=", "+", "-", "@")
_RAW_CONTROL_PREFIX_CHARS = ("\t", "\r")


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


def _col_letter(col_idx_1based: int) -> str:
    """Convert 1-based column index (1 -> A, 27 -> AA) to SpreadsheetML column letters."""
    idx = col_idx_1based
    letters: list[str] = []
    while idx > 0:
        idx, rem = divmod(idx - 1, 26)
        letters.append(chr(ord("A") + rem))
    return "".join(reversed(letters))


def _sanitize_sheet_title(raw_title: str, fallback: str) -> str:
    cleaned = _ILLEGAL_XML_CHARS_RE.sub("", raw_title or "").strip()
    cleaned = re.sub(r"[:\\/?*\[\]]", "-", cleaned).strip("'")
    if not cleaned:
        return fallback
    return cleaned[:31]


def _render_worksheet_xml(
    headers: Sequence[str],
    rows: Sequence[Sequence[XlsxCellValue]],
) -> bytes:
    num_cols = max(len(headers), 1)
    widths: list[int] = [max(len(str(h)) + 4, 12) for h in headers] or [18]

    row_xml_parts: list[str] = []

    # Row 1: Header row (style s="1")
    header_cells: list[str] = []
    for c_idx, h_text in enumerate(headers, start=1):
        ref = f"{_col_letter(c_idx)}1"
        safe_h = xml_escape(sanitize_xlsx_text_cell(h_text))
        header_cells.append(
            f'<c r="{ref}" s="1" t="inlineStr"><is><t xml:space="preserve">{safe_h}</t></is></c>'
        )
    row_xml_parts.append(f'<row r="1" ht="22" customHeight="1">{"".join(header_cells)}</row>')

    # Data rows (2..N+1)
    for r_offset, row_vals in enumerate(rows, start=2):
        cell_parts: list[str] = []
        for c_idx in range(1, len(headers) + 1):
            val = row_vals[c_idx - 1] if c_idx - 1 < len(row_vals) else None
            ref = f"{_col_letter(c_idx)}{r_offset}"
            if val is None:
                cell_parts.append(
                    f'<c r="{ref}" t="inlineStr"><is><t></t></is></c>'
                )
                continue

            if isinstance(val, bool):
                text_val = "Có" if val else "Không"
                safe_txt = xml_escape(sanitize_xlsx_text_cell(text_val))
                widths[c_idx - 1] = min(56, max(widths[c_idx - 1], len(text_val) + 3))
                cell_parts.append(
                    f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{safe_txt}</t></is></c>'
                )
            elif isinstance(val, int):
                num_str = str(val)
                widths[c_idx - 1] = min(56, max(widths[c_idx - 1], len(num_str) + 5))
                cell_parts.append(f'<c r="{ref}" s="2"><v>{num_str}</v></c>')
            elif isinstance(val, Decimal):
                if val == val.to_integral_value():
                    num_str = format(val.quantize(Decimal("1")), "f")
                    style_id = "2"
                else:
                    num_str = format(val.normalize(), "f")
                    style_id = "3"
                widths[c_idx - 1] = min(56, max(widths[c_idx - 1], len(num_str) + 5))
                cell_parts.append(f'<c r="{ref}" s="{style_id}"><v>{num_str}</v></c>')
            elif isinstance(val, float):
                num_str = f"{val:.4f}".rstrip("0").rstrip(".") or "0"
                style_id = "2" if "." not in num_str else "3"
                widths[c_idx - 1] = min(56, max(widths[c_idx - 1], len(num_str) + 5))
                cell_parts.append(f'<c r="{ref}" s="{style_id}"><v>{num_str}</v></c>')
            elif isinstance(val, datetime):
                iso_str = val.isoformat()
                widths[c_idx - 1] = min(56, max(widths[c_idx - 1], len(iso_str) + 3))
                cell_parts.append(
                    f'<c r="{ref}" t="inlineStr"><is><t>{xml_escape(iso_str)}</t></is></c>'
                )
            elif isinstance(val, date):
                iso_str = val.isoformat()
                widths[c_idx - 1] = min(56, max(widths[c_idx - 1], len(iso_str) + 3))
                cell_parts.append(
                    f'<c r="{ref}" t="inlineStr"><is><t>{xml_escape(iso_str)}</t></is></c>'
                )
            else:
                clean_txt = sanitize_xlsx_text_cell(str(val))
                widths[c_idx - 1] = min(56, max(widths[c_idx - 1], len(clean_txt) + 3))
                safe_txt = xml_escape(clean_txt)
                cell_parts.append(
                    f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{safe_txt}</t></is></c>'
                )

        row_xml_parts.append(f'<row r="{r_offset}">{"".join(cell_parts)}</row>')

    cols_xml = "".join(
        f'<col min="{i}" max="{i}" width="{widths[i - 1]}" customWidth="1"/>'
        for i in range(1, num_cols + 1)
    )
    last_ref = f"{_col_letter(num_cols)}{len(rows) + 1}"

    xml_str = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<dimension ref="A1:{last_ref}"/>'
        '<sheetViews><sheetView workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        "</sheetView></sheetViews>"
        '<sheetFormatPr defaultRowHeight="18"/>'
        f"<cols>{cols_xml}</cols>"
        f'<sheetData>{"".join(row_xml_parts)}</sheetData>'
        "</worksheet>"
    )
    return xml_str.encode("utf-8")


def build_multi_sheet_workbook_bytes(
    sheets: Sequence[WorkbookSheetSpec],
) -> bytes:
    """Generate a valid N-sheet OpenXML (.xlsx) workbook in memory using Python stdlib."""
    if not sheets:
        raise ValueError("Workbook requires at least one sheet.")

    used_titles: set[str] = set()
    rendered_sheets: list[tuple[str, bytes]] = []
    for idx, spec in enumerate(sheets, start=1):
        base_title = _sanitize_sheet_title(spec.title, f"Sheet_{idx}")
        candidate = base_title
        suffix = 2
        while candidate.lower() in used_titles:
            tail = f"_{suffix}"
            candidate = f"{base_title[: max(1, 31 - len(tail))]}{tail}"
            suffix += 1
        used_titles.add(candidate.lower())
        rendered_sheets.append(
            (xml_escape(candidate), _render_worksheet_xml(spec.headers, spec.rows))
        )

    sheet_overrides = "".join(
        f'<Override PartName="/xl/worksheets/sheet{idx}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for idx in range(1, len(rendered_sheets) + 1)
    )
    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        f"{sheet_overrides}"
        "</Types>"
    ).encode("utf-8")

    root_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        "</Relationships>"
    ).encode("utf-8")

    workbook_sheets_xml = "".join(
        f'<sheet name="{title}" sheetId="{idx}" r:id="rId{idx}"/>'
        for idx, (title, _) in enumerate(rendered_sheets, start=1)
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<sheets>{workbook_sheets_xml}</sheets>"
        "</workbook>"
    ).encode("utf-8")

    sheet_rels_xml = "".join(
        f'<Relationship Id="rId{idx}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        f'Target="worksheets/sheet{idx}.xml"/>'
        for idx in range(1, len(rendered_sheets) + 1)
    )
    style_rid = len(rendered_sheets) + 1
    workbook_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f"{sheet_rels_xml}"
        f'<Relationship Id="rId{style_rid}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
        'Target="styles.xml"/>'
        "</Relationships>"
    ).encode("utf-8")

    # Styles:
    # xf 0: default text
    # xf 1: bold white header on Navy #102A43
    # xf 2: integer #,##0 (numFmtId=3)
    # xf 3: decimal #,##0.00 (numFmtId=4)
    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="2">'
        '<font><sz val="11"/><color rgb="FF132238"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>'
        "</fonts>"
        '<fills count="3">'
        '<fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF102A43"/><bgColor indexed="64"/></patternFill></fill>'
        "</fills>"
        '<borders count="2">'
        "<border><left/><right/><top/><bottom/><diagonal/></border>"
        '<border>'
        '<left style="thin"><color rgb="FFDCE5EF"/></left>'
        '<right style="thin"><color rgb="FFDCE5EF"/></right>'
        '<top style="thin"><color rgb="FFDCE5EF"/></top>'
        '<bottom style="thin"><color rgb="FFDCE5EF"/></bottom>'
        "<diagonal/>"
        "</border>"
        "</borders>"
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="4">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1"/>'
        '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1"/>'
        '<xf numFmtId="3" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1"/>'
        '<xf numFmtId="4" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1"/>'
        "</cellXfs>"
        "</styleSheet>"
    ).encode("utf-8")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", root_rels_xml)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", workbook_rels_xml)
        zf.writestr("xl/styles.xml", styles_xml)
        for idx, (_, sheet_bytes) in enumerate(rendered_sheets, start=1):
            zf.writestr(f"xl/worksheets/sheet{idx}.xml", sheet_bytes)
    return buf.getvalue()


def build_openxml_workbook_bytes(
    *,
    data_sheet_title: str = "Báo cáo chi tiết",
    headers: Sequence[str],
    rows: Sequence[Sequence[XlsxCellValue]],
    metadata_rows: Sequence[tuple[str, XlsxCellValue]] | None = None,
) -> bytes:
    """Generate a valid 2-sheet OpenXML (.xlsx) workbook in memory using Python stdlib."""
    meta_pairs = list(metadata_rows or ())
    return build_multi_sheet_workbook_bytes(
        [
            WorkbookSheetSpec(
                title=data_sheet_title or "Bao cao chi tiet",
                headers=headers,
                rows=rows,
            ),
            WorkbookSheetSpec(
                title="Thông tin đối chiếu",
                headers=("Thuộc tính báo cáo", "Giá trị ghi nhận"),
                rows=[(k, v) for k, v in meta_pairs],
            ),
        ]
    )
