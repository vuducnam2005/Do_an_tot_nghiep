from __future__ import annotations

import io
import json
import zipfile
from xml.sax.saxutils import escape

import pytest

from app.ai.schemas import AiProviderStatus
from app.core.config import Settings
from app.core.errors import InvalidSalesDataError, PayloadTooLargeError
from app.modules.sales.ai_mapping import suggest_sales_column_mapping
from app.modules.sales.parser import (
    ALLOWED_CANONICAL_FIELDS,
    normalize_column_mapping,
    parse_and_validate_sales_csv,
    sanitize_import_filename,
)
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sales.schemas import SuggestMappingRequest
from app.modules.sales.xlsx_parser import parse_xlsx_workbook


def build_test_xlsx_bytes(
    sheets: list[tuple[str, list[list[object]]]],
    *,
    extra_entries: dict[str, bytes] | None = None,
    with_shared_strings: bool = True,
    date_style_coords: set[tuple[str, int, int]] | None = None,
    formula_cells: dict[tuple[str, int, int], tuple[str, object, str | None]] | None = None,
    doctype_xml: bool = False,
) -> bytes:
    """Build a genuine deterministic OpenXML .xlsx package using Python stdlib zipfile."""
    shared_strings: list[str] = []
    shared_idx: dict[str, int] = {}

    def _intern(val: str) -> int:
        if val not in shared_idx:
            shared_idx[val] = len(shared_strings)
            shared_strings.append(val)
        return shared_idx[val]

    def _col_name(col_0: int) -> str:
        res = ""
        n = col_0 + 1
        while n > 0:
            n, rem = divmod(n - 1, 26)
            res = chr(65 + rem) + res
        return res

    date_coords = date_style_coords or set()
    formulas = formula_cells or {}

    sheet_xml_blobs: list[bytes] = []
    for s_name, grid in sheets:
        row_xmls: list[str] = []
        for r_idx_0, row in enumerate(grid):
            r_num = r_idx_0 + 1
            cell_xmls: list[str] = []
            for c_idx_0, val in enumerate(row):
                ref = f"{_col_name(c_idx_0)}{r_num}"
                is_date_style = (s_name, r_idx_0, c_idx_0) in date_coords
                style_attr = ' s="1"' if is_date_style else ""
                f_spec = formulas.get((s_name, r_idx_0, c_idx_0))
                if f_spec is not None:
                    formula_text, cached_val, cached_type = f_spec
                    t_attr = f' t="{cached_type}"' if cached_type else ""
                    v_xml = "" if cached_val is None else f"<v>{escape(str(cached_val))}</v>"
                    cell_xmls.append(
                        f'<c r="{ref}"{style_attr}{t_attr}><f>{escape(formula_text)}</f>{v_xml}</c>'
                    )
                    continue

                if isinstance(val, str):
                    if with_shared_strings:
                        idx = _intern(val)
                        cell_xmls.append(f'<c r="{ref}" t="s"><v>{idx}</v></c>')
                    else:
                        cell_xmls.append(
                            f'<c r="{ref}" t="inlineStr"><is><t>{escape(val)}</t></is></c>'
                        )
                elif isinstance(val, (int, float)):
                    cell_xmls.append(f'<c r="{ref}"{style_attr}><v>{val}</v></c>')
            row_xmls.append(f'<row r="{r_num}">' + "".join(cell_xmls) + "</row>")

        doctype_hdr = '<!DOCTYPE worksheet [<!ENTITY xxe "bad">]>' if doctype_xml else ""
        ws_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            + doctype_hdr
            + '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            + "<sheetData>"
            + "".join(row_xmls)
            + "</sheetData></worksheet>"
        ).encode("utf-8")
        sheet_xml_blobs.append(ws_xml)

    wb_sheets_xml = "".join(
        f'<sheet name="{escape(s_name)}" sheetId="{idx + 1}" r:id="rId{idx + 1}"/>'
        for idx, (s_name, _) in enumerate(sheets)
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<sheets>{wb_sheets_xml}</sheets></workbook>"
    ).encode("utf-8")

    wb_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(
            f'<Relationship Id="rId{idx + 1}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            f'Target="worksheets/sheet{idx + 1}.xml"/>'
            for idx in range(len(sheets))
        )
        + '<Relationship Id="rIdStyles" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
        'Target="styles.xml"/>'
        + (
            '<Relationship Id="rIdSharedStrings" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" '
            'Target="sharedStrings.xml"/>'
            if with_shared_strings
            else ""
        )
        + "</Relationships>"
    ).encode("utf-8")

    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<numFmts count="1"><numFmt numFmtId="164" formatCode="yyyy-mm-dd"/></numFmts>'
        '<cellXfs count="2">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>'
        '<xf numFmtId="14" fontId="0" fillId="0" borderId="0"/>'
        "</cellXfs></styleSheet>"
    ).encode("utf-8")

    root_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        "</Relationships>"
    ).encode("utf-8")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        zf.writestr("_rels/.rels", root_rels_xml)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels_xml)
        zf.writestr("xl/styles.xml", styles_xml)
        if with_shared_strings:
            sst_items = "".join(f"<si><t>{escape(s)}</t></si>" for s in shared_strings)
            sst_xml = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                f'count="{len(shared_strings)}" uniqueCount="{len(shared_strings)}">{sst_items}</sst>'
            ).encode("utf-8")
            zf.writestr("xl/sharedStrings.xml", sst_xml)
        for idx, blob in enumerate(sheet_xml_blobs):
            zf.writestr(f"xl/worksheets/sheet{idx + 1}.xml", blob)
        if extra_entries:
            for path, blob in extra_entries.items():
                zf.writestr(path, blob)
    return buf.getvalue()


def test_xlsx_parser_handles_shared_strings_dates_decimals_and_sheet_selection() -> None:
    xlsx_bytes = build_test_xlsx_bytes(
        [
            (
                "Summary",
                [["ghi_chu"], ["sheet nay chi de tong hop"]],
            ),
            (
                "BanHang_T11",
                [
                    [
                        "Mã đơn",
                        "Ngày bán",
                        "Mã hàng",
                        "Tên hàng",
                        "Nhóm hàng",
                        "SL",
                        "Đơn giá",
                        "Kênh bán",
                    ],
                    [
                        "ORD-XLS-01",
                        46350,  # Excel serial date for 2026-11-24
                        "SP-01",
                        "Áo thun Cotton",
                        "Thời trang",
                        2,
                        199000.0,
                        "Online",
                    ],
                ],
            ),
        ],
        date_style_coords={("BanHang_T11", 1, 1)},
    )
    wb = parse_xlsx_workbook(
        filename="thang11.xlsx",
        raw_bytes=xlsx_bytes,
        sheet_name="BanHang_T11",
        formula_policy="REJECT",
    )
    assert wb.sheet_names == ("Summary", "BanHang_T11")
    assert wb.selected_sheet == "BanHang_T11"
    assert wb.rows[0][0] == "ORD-XLS-01"
    assert wb.rows[0][1] == "2026-11-24"
    assert wb.rows[0][5] == "2"
    assert wb.rows[0][6] == "199000"

    profile = resolve_sales_source_profile(Settings(), None)
    parsed = parse_and_validate_sales_csv(
        filename="thang11.xlsx",
        csv_text=wb.csv_text,
        profile=profile,
        existing_orders={},
        column_mapping={
            "Mã đơn": "order_id",
            "Ngày bán": "order_date",
            "Mã hàng": "product_id",
            "Tên hàng": "product_name",
            "Nhóm hàng": "category",
            "SL": "quantity",
            "Đơn giá": "unit_price",
            "Kênh bán": "channel",
        },
        raw_bytes_override=xlsx_bytes,
        raw_filename_override="thang11.xlsx",
    )
    assert parsed.is_valid is True
    assert parsed.file_size_bytes == len(xlsx_bytes)
    assert parsed.preview_rows[0].order_date.isoformat() == "2026-11-24"
    assert parsed.preview_rows[0].line_revenue == "398000"


def test_xlsx_security_rejects_macros_xlsm_external_links_doctype_and_zip_bomb() -> None:
    with pytest.raises(InvalidSalesDataError):
        sanitize_import_filename("evil.xlsm")

    macro_xlsx = build_test_xlsx_bytes(
        [("Sheet1", [["order_id"], ["ORD-1"]])],
        extra_entries={"xl/vbaProject.bin": b"VBA_PAYLOAD"},
    )
    with pytest.raises(InvalidSalesDataError, match="macro"):
        parse_xlsx_workbook(filename="macro.xlsx", raw_bytes=macro_xlsx)

    ext_xlsx = build_test_xlsx_bytes(
        [("Sheet1", [["order_id"], ["ORD-1"]])],
        extra_entries={"xl/externalLinks/externalLink1.xml": b"<externalLink/>"},
    )
    with pytest.raises(InvalidSalesDataError, match="bên ngoài"):
        parse_xlsx_workbook(filename="ext.xlsx", raw_bytes=ext_xlsx)

    xxe_xlsx = build_test_xlsx_bytes(
        [("Sheet1", [["order_id"], ["ORD-1"]])],
        doctype_xml=True,
    )
    with pytest.raises(InvalidSalesDataError, match="XML không an toàn"):
        parse_xlsx_workbook(filename="xxe.xlsx", raw_bytes=xxe_xlsx)

    # Oversized uncompressed XML payload (>10 MiB) triggers PayloadTooLargeError (zip-bomb guard)
    huge_text = "A" * (11 * 1024 * 1024)
    bomb_xlsx = build_test_xlsx_bytes(
        [("Sheet1", [["order_id"], ["ORD-1"]])],
        extra_entries={"xl/sharedStrings.xml": f'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><t>{huge_text}</t></si></sst>'.encode("utf-8")},
        with_shared_strings=False,
    )
    with pytest.raises(PayloadTooLargeError):
        parse_xlsx_workbook(filename="bomb.xlsx", raw_bytes=bomb_xlsx)


def test_xlsx_formula_policy_reject_vs_cached_value_only() -> None:
    grid = [
        ["order_id", "order_date", "product_id", "product_name", "quantity", "unit_price"],
        ["ORD-F1", "2026-11-24", "SKU-1", "Sản phẩm A", 2, 0],
    ]
    formula_xlsx = build_test_xlsx_bytes(
        [("Sheet1", grid)],
        formula_cells={("Sheet1", 1, 5): ("1000*50", "50000", None)},
    )
    with pytest.raises(InvalidSalesDataError, match="công thức"):
        parse_xlsx_workbook(filename="f.xlsx", raw_bytes=formula_xlsx, formula_policy="REJECT")

    wb_cached = parse_xlsx_workbook(
        filename="f.xlsx",
        raw_bytes=formula_xlsx,
        formula_policy="CACHED_VALUE_ONLY",
    )
    assert wb_cached.formula_cells_count == 1
    assert wb_cached.cached_formula_cells_count == 1
    assert wb_cached.rows[0][5] == "50000"

    error_formula_xlsx = build_test_xlsx_bytes(
        [("Sheet1", grid)],
        formula_cells={("Sheet1", 1, 5): ("1/0", "#DIV/0!", "e")},
    )
    with pytest.raises(InvalidSalesDataError, match="giá trị đã tính"):
        parse_xlsx_workbook(
            filename="f_err.xlsx",
            raw_bytes=error_formula_xlsx,
            formula_policy="CACHED_VALUE_ONLY",
        )


def test_column_mapping_validation_and_controlled_ai_suggestion_never_leaks_rows() -> None:
    with pytest.raises(InvalidSalesDataError):
        normalize_column_mapping({"A": "not_allowed_field"})
    with pytest.raises(InvalidSalesDataError):
        normalize_column_mapping({"Col1": "order_id", "Col2": "order_id"})

    captured_prompts: list[str] = []

    class _MockAiProvider:
        provider_name = "gemini"
        model_name = "gemini-2.5-flash"

        def get_status(self) -> AiProviderStatus:
            return AiProviderStatus(
                provider="gemini",
                model=self.model_name,
                configured=True,
                sdk_installed=True,
                model_configured=True,
                generation_enabled=True,
                can_generate=True,
                status="READY_WITH_API_KEY",
                message="OK",
            )

        def generate_insight(self, system_instruction: str, prompt: str) -> str:
            captured_prompts.append(system_instruction + "\n" + prompt)
            # Even if provider hallucinates an unknown key or forbidden field, validator filters it out!
            return json.dumps(
                {
                    "MaKhachHang": "drop_table_secret",
                    "NgayChungTu": "order_date",
                    "UnknownHeader": "unit_price",
                }
            )

    res = suggest_sales_column_mapping(
        SuggestMappingRequest(
            headers=["order_id", "NgayChungTu", "MaKhachHang", "TenHangHoa"],
            file_format="XLSX",
            sheet_name="POS",
        ),
        settings=Settings(),
        provider=_MockAiProvider(),  # type: ignore[arg-type]
    )
    assert res.requires_confirmation is True
    assert res.ai_assisted is True
    assert res.suggested_mapping["order_id"] == "order_id"
    assert res.suggested_mapping["NgayChungTu"] == "order_date"
    # Disallowed target or hallucinated header never slips through
    assert "MaKhachHang" not in res.suggested_mapping
    assert "UnknownHeader" not in res.suggested_mapping
    assert all(val in ALLOWED_CANONICAL_FIELDS for val in res.suggested_mapping.values())
    # Ensure prompt contains only headers/field schema, never sample rows or secrets
    assert len(captured_prompts) == 1
    assert "NgayChungTu" in captured_prompts[0]
    assert "sample_rows" not in captured_prompts[0]
