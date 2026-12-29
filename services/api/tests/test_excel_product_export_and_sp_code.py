"""Comprehensive unit & PostgreSQL integration tests for:
1. Standardized business product code SP0001... (monotonic beyond SP9999, atomic concurrency,
   no reuse after deactivate/delete, independent variant codes, idempotent migration & rollback,
   legacy code mapping & search compatibility).
2. Unified XlsxWriter redesign & offline verified image embedding across:
   - GET /api/v1/products/export.xlsx
   - GET /api/v1/inventory/export.xlsx
   - GET /api/v1/reports/export.xlsx (product_catalog, current_inventory, executive_overview, etc.)
   - GET /api/v1/advisor/export.xlsx
   - Background/scheduled PlatformJobWorker REPORT_SNAPSHOT (.xlsx)
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import io
import os
from pathlib import Path
import secrets
import time
from typing import Iterator
import xml.etree.ElementTree as ET
import zipfile

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from PIL import Image
import pytest
from sqlalchemy import Engine, create_engine, pool, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.db.session import dispose_cached_engines
from app.main import app
from app.modules.analytics.product_catalog_xlsx import (
    CatalogExportBundle,
    CatalogExportRow,
    gather_product_catalog_export_bundle,
    render_product_catalog_xlsx_bytes,
)
from app.modules.analytics.xlsx_media import (
    PreparedExcelMediaContext,
    prepare_excel_media_context,
)
from app.modules.analytics.xlsx_styles import (
    pct_points_to_excel_ratio,
    safe_excel_text,
    sanitize_sheet_name,
)
from app.modules.analytics.xlsx_writer import XLSX_MEDIA_TYPE
from app.modules.auth.dependencies import require_business_user
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS
from app.modules.auth.service import bootstrap_admin_user
from app.modules.commerce.models import CommerceProductMedia, CommerceProductProfile
from app.modules.inventory.models import StockBalance
from app.modules.jobs.models import PlatformJob
from app.modules.jobs.worker import PlatformJobWorker
from app.modules.organization.models import OrgLocation
from app.modules.products.code_allocator import (
    format_product_code,
    normalize_product_code_query,
)
from app.modules.products.models import (
    InventoryItem,
    InventoryLocationStock,
    Product,
    ProductCategory,
    ProductCodeCounter,
    ProductCodeMapping,
    ProductVariant,
)
from app.modules.products.repository import resolve_product_by_identifier
from app.modules.products.schemas import CreateProductRequest, CreateVariantRequest
from app.modules.products.service import create_product, create_product_variant
from tests.auth.pg_test_guard import (
    OwnedSchemaRegistry,
    ValidatedTestTarget,
    build_schema_scoped_dsn,
    create_owned_test_schema,
    drop_owned_test_schema,
    validate_test_database_url,
)

_API_DIR = Path(__file__).resolve().parents[1]
_NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_NS_DRAW = "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"
_NS = {"s": _NS_MAIN, "xdr": _NS_DRAW}


def _make_user(
    role: str = "admin",
    *,
    user_id: int = 1,
    extra_removed_perms: set[str] | None = None,
) -> AuthUserPublic:
    perms = [
        p
        for p in ROLE_PERMISSIONS[role]  # type: ignore[index]
        if not extra_removed_perms or p not in extra_removed_perms
    ]
    return AuthUserPublic(
        id=user_id,
        username=f"test_{role}_{user_id}",
        display_name=f"Test {role}",
        role=role,  # type: ignore[arg-type]
        is_admin=(role == "admin"),
        must_change_password=False,
        permissions=perms,
    )


def _inspect_xlsx(raw_bytes: bytes) -> dict[str, object]:
    """Deep-inspect OpenXML workbook structure, cells, formats, media, anchors, and formulas."""
    assert raw_bytes[:4] == b"PK\x03\x04", "Output is not a valid ZIP/XLSX archive"
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        names = zf.namelist()
        wb_xml = ET.fromstring(zf.read("xl/workbook.xml"))
        sheet_names = [el.attrib["name"] for el in wb_xml.findall(".//s:sheets/s:sheet", _NS)]

        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in names:
            ss_xml = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in ss_xml.findall("s:si", _NS):
                shared_strings.append("".join(t.text or "" for t in si.findall(".//s:t", _NS)))

        # Parse cellXfs -> numFmtId mapping from styles.xml
        numfmt_by_style: dict[int, tuple[int, str]] = {}
        custom_numfmts: dict[int, str] = {}
        if "xl/styles.xml" in names:
            st_xml = ET.fromstring(zf.read("xl/styles.xml"))
            for nf in st_xml.findall(".//s:numFmts/s:numFmt", _NS):
                custom_numfmts[int(nf.attrib["numFmtId"])] = nf.attrib.get("formatCode", "")
            for idx, xf in enumerate(st_xml.findall(".//s:cellXfs/s:xf", _NS)):
                nfid = int(xf.attrib.get("numFmtId", "0"))
                numfmt_by_style[idx] = (nfid, custom_numfmts.get(nfid, ""))

        sheet_files = sorted(
            [n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")],
            key=lambda s: int(s.split("sheet")[-1].split(".")[0]),
        )
        media_files = [n for n in names if n.startswith("xl/media/")]
        drawing_files = [n for n in names if n.startswith("xl/drawings/drawing") and n.endswith(".xml")]

        anchors_count = 0
        two_cell_anchors = 0
        for df in drawing_files:
            d_xml = ET.fromstring(zf.read(df))
            two_anchors = d_xml.findall("xdr:twoCellAnchor", _NS)
            one_anchors = d_xml.findall("xdr:oneCellAnchor", _NS)
            anchors_count += len(two_anchors) + len(one_anchors)
            two_cell_anchors += len(two_anchors)

        sheets: dict[str, dict[str, object]] = {}
        formula_errors: list[str] = []
        for s_name, s_file in zip(sheet_names, sheet_files):
            s_xml = ET.fromstring(zf.read(s_file))
            cells: list[dict[str, object]] = []
            row_heights: dict[int, float] = {}
            for row_el in s_xml.findall(".//s:sheetData/s:row", _NS):
                r_idx = int(row_el.attrib.get("r", "0"))
                if "ht" in row_el.attrib:
                    row_heights[r_idx] = float(row_el.attrib["ht"])
                for c in row_el.findall("s:c", _NS):
                    ref = c.attrib.get("r", "")
                    c_type = c.attrib.get("t", "n")
                    style_idx = int(c.attrib.get("s", "0"))
                    nfid, nfcode = numfmt_by_style.get(style_idx, (0, ""))
                    f_el = c.find("s:f", _NS)
                    v_el = c.find("s:v", _NS)
                    is_el = c.find("s:is", _NS)
                    val: object = None
                    if c_type == "s" and v_el is not None and v_el.text is not None:
                        val = shared_strings[int(v_el.text)]
                    elif c_type == "inlineStr" and is_el is not None:
                        val = "".join(t.text or "" for t in is_el.findall(".//s:t", _NS))
                    elif v_el is not None:
                        val = v_el.text
                    if c_type == "e" or (isinstance(val, str) and val.startswith("#")):
                        formula_errors.append(f"{s_name}!{ref}={val}")
                    cells.append(
                        {
                            "ref": ref,
                            "type": c_type,
                            "value": val,
                            "formula": f_el.text if f_el is not None else None,
                            "num_fmt_id": nfid,
                            "num_fmt_code": nfcode,
                        }
                    )
            has_autofilter = s_xml.find(".//s:autoFilter", _NS) is not None
            has_freeze = s_xml.find(".//s:pane[@state='frozen']", _NS) is not None
            hyperlinks = [
                h.attrib.get("location") or h.attrib.get("display") or ""
                for h in s_xml.findall(".//s:hyperlinks/s:hyperlink", _NS)
            ]
            sheets[s_name] = {
                "cells": cells,
                "row_heights": row_heights,
                "has_autofilter": has_autofilter,
                "has_freeze": has_freeze,
                "hyperlinks": hyperlinks,
            }

        return {
            "sheet_names": sheet_names,
            "sheets": sheets,
            "shared_strings": shared_strings,
            "media_files": media_files,
            "anchors_count": anchors_count,
            "two_cell_anchors": two_cell_anchors,
            "formula_errors": formula_errors,
            "all_zip_names": names,
        }


def _create_sample_png(path: Path, color: tuple[int, int, int] = (36, 87, 214), size: tuple[int, int] = (240, 320)) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", size, color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    raw = buf.getvalue()
    path.write_bytes(raw)
    return raw


# =============================================================================
# 1. PURE UNIT TESTS (No DB required)
# =============================================================================


def test_format_product_code_monotonic_beyond_9999() -> None:
    assert format_product_code(1) == "SP0001"
    assert format_product_code(42) == "SP0042"
    assert format_product_code(999) == "SP0999"
    assert format_product_code(9999) == "SP9999"
    assert format_product_code(10000) == "SP10000"
    assert format_product_code(123456) == "SP123456"
    with pytest.raises(ValueError):
        format_product_code(0)
    assert normalize_product_code_query("  sp0001 ") == "SP0001"
    assert normalize_product_code_query("SP10000") == "SP10000"
    assert normalize_product_code_query("DA22-P-0001") is None


def test_excel_helpers_percentage_ratio_formula_neutralization_and_sheet_names() -> None:
    # 23.64% stored as percentage points MUST become 0.2364 (NOT 23.64!)
    assert pct_points_to_excel_ratio(23.64) == pytest.approx(0.2364, abs=1e-6)
    assert pct_points_to_excel_ratio(-12.5) == pytest.approx(-0.125, abs=1e-6)
    assert pct_points_to_excel_ratio(None) is None

    # Formula injection neutralization on untrusted text
    assert safe_excel_text("=SUM(A1:A5)").startswith("'=")
    assert safe_excel_text("+cmd|' /C calc'!A0").startswith("'+")
    assert safe_excel_text("@evil()").startswith("'@")
    assert safe_excel_text("-1+1").startswith("'-")
    assert safe_excel_text("Nước ngọt Coca-Cola 330ml") == "Nước ngọt Coca-Cola 330ml"

    # Sheet name sanitization: valid <=31 chars, unique, strips illegal chars
    used: set[str] = set()
    n1 = sanitize_sheet_name("Đồ uống / Nước giải khát: Lốc & Thùng [2026]", used)
    n2 = sanitize_sheet_name("Đồ uống / Nước giải khát: Lốc & Thùng [2026]", used)
    assert len(n1) <= 31 and len(n2) <= 31
    assert n1 != n2
    for ch in "[]:*?/\\":
        assert ch not in n1 and ch not in n2


def test_product_catalog_xlsx_edge_cases_empty_single_multi_rbac_and_perf(tmp_path: Path) -> None:
    # A) 0 products -> valid compact workbook with empty notice
    empty_bundle = CatalogExportBundle(
        report_title="Danh mục sản phẩm & Bảng giá kinh doanh",
        source_namespace="test_ns",
        data_classification="DEMO_SYNTHETIC_DATA",
        currency="VND",
        generated_at_vn=datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc),
        latest_updated_at=None,
        branch_scope_label="Toàn chuỗi",
        filter_summary_items=[("Chi nhánh", "Toàn chuỗi")],
        can_view_cost=True,
        has_active_promotions=False,
        snapshot_token="tok_empty",
        rows=[],
        media_ctx=PreparedExcelMediaContext(),
    )
    info_empty = _inspect_xlsx(render_product_catalog_xlsx_bytes(empty_bundle))
    assert info_empty["sheet_names"] == ["Tổng quan", "Danh mục sản phẩm", "Thông tin báo cáo"]
    assert info_empty["formula_errors"] == []

    # B) 1 product with active promo, 23.64% margin -> no redundant category sheet, exact 0.2364 ratio
    single_row = CatalogExportRow(
        product_db_id=1,
        product_code="SP0001",
        external_product_id="LEGACY-001",
        product_name="Sữa tươi tiệt trùng Vinamilk 100% không đường hộp 1 lít",
        group_name="Sữa & Chế phẩm sữa",
        category_name="Sữa tươi",
        unit="Hộp",
        pack_spec="Hộp 1 lít",
        list_price_vnd=Decimal("36000"),
        current_price_vnd=Decimal("33000"),
        promo_label="-8% (KM-TET)",
        on_hand_quantity=120,
        reorder_point=20,
        cost_price_vnd=Decimal("25200"),
        unit_profit_vnd=Decimal("7800"),
        gross_margin_ratio=pct_points_to_excel_ratio(23.64),
        status_code="ACTIVE",
        status_label_vi="Đang kinh doanh",
    )
    single_bundle = CatalogExportBundle(
        report_title="Danh mục sản phẩm & Bảng giá kinh doanh",
        source_namespace="test_ns",
        data_classification="DEMO_SYNTHETIC_DATA",
        currency="VND",
        generated_at_vn=datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc),
        latest_updated_at=datetime(2026, 12, 19, 9, 0, tzinfo=timezone.utc),
        branch_scope_label="Chi nhánh Q1",
        filter_summary_items=[("Chi nhánh", "Chi nhánh Q1")],
        can_view_cost=True,
        has_active_promotions=True,
        snapshot_token="tok_single",
        rows=[single_row],
        media_ctx=PreparedExcelMediaContext(total_products_checked=1, missing_media_count=1),
    )
    info_single = _inspect_xlsx(render_product_catalog_xlsx_bytes(single_bundle))
    assert info_single["sheet_names"] == ["Tổng quan", "Danh mục sản phẩm", "Thông tin báo cáo"]
    assert info_single["formula_errors"] == []
    cat_sheet = info_single["sheets"]["Danh mục sản phẩm"]  # type: ignore[index]
    cat_cells = cat_sheet["cells"]  # type: ignore[index]
    # Check SP0001 stored as text string and margin stored as ~0.2364 (NOT 23.64!)
    sp_cell = next(c for c in cat_cells if c["value"] == "SP0001")
    assert sp_cell["type"] in ("s", "inlineStr")
    pct_cells = [c for c in cat_cells if "%" in str(c["num_fmt_code"]) and c["value"] is not None]
    assert pct_cells, "Expected formatted percentage cell"
    for pc in pct_cells:
        val_f = float(str(pc["value"]))
        assert -1.5 <= val_f <= 1.5, f"Percentage ratio looks x100 wrong: {pc}"

    # C) Multi-group + long name + 12-digit value + negative margin + missing cost + formula injection + viewer RBAC
    png_bytes = _create_sample_png(tmp_path / "img1.png", color=(20, 120, 80))
    media_ctx = PreparedExcelMediaContext(
        thumbnails_by_product_id={1: ("sp_001.png", png_bytes)},
        thumbnails_by_external_id={"OLD-1": ("sp_001.png", png_bytes)},
        thumbnails_by_product_code={"SP0001": ("sp_001.png", png_bytes)},
        total_products_checked=4,
        valid_embedded_count=1,
        missing_media_count=2,
        excluded_shared_pack_variant_count=1,
    )
    multi_rows = [
        CatalogExportRow(
            product_db_id=1,
            product_code="SP0001",
            external_product_id="OLD-1",
            product_name="Combo Quà Tết Thượng Hạng Nước Ngọt Coca-Cola & Trà Ô Long Không Đường Thùng 24 Lon Kèm Ly Thủy Tinh Phiên Bản Giới Hạn 2026 Siêu Tiết Kiệm",
            group_name="Đồ uống",
            category_name="Nước giải khát",
            unit="Thùng",
            pack_spec="Thùng 24 lon 320ml",
            list_price_vnd=Decimal("123456789000"),
            current_price_vnd=Decimal("123456789000"),
            promo_label=None,
            on_hand_quantity=50,
            reorder_point=10,
            cost_price_vnd=Decimal("100000000000"),
            unit_profit_vnd=Decimal("23456789000"),
            gross_margin_ratio=0.19,
            status_code="ACTIVE",
            status_label_vi="Đang kinh doanh",
        ),
        CatalogExportRow(
            product_db_id=2,
            product_code="SP0002",
            external_product_id="OLD-2",
            product_name="=SUM(1+1) Bánh quy bơ bán lỗ vốn xả kho",
            group_name="Bánh kẹo",
            category_name="Bánh quy",
            unit="Hộp",
            pack_spec="Hộp thiếc 454g",
            list_price_vnd=Decimal("100000"),
            current_price_vnd=Decimal("100000"),
            promo_label=None,
            on_hand_quantity=0,
            reorder_point=5,
            cost_price_vnd=Decimal("150000"),
            unit_profit_vnd=Decimal("-50000"),
            gross_margin_ratio=-0.5,
            status_code="INACTIVE",
            status_label_vi="Ngừng kinh doanh",
        ),
        CatalogExportRow(
            product_db_id=3,
            product_code="SP0003",
            external_product_id="OLD-3",
            product_name="+cmd|' /C calc'!A0 Gạo ST25 túi 5kg thiếu giá vốn",
            group_name="Gạo và thực phẩm",
            category_name="Gạo đặc sản",
            unit="Túi",
            pack_spec="Túi 5kg",
            list_price_vnd=Decimal("185000"),
            current_price_vnd=Decimal("185000"),
            promo_label=None,
            on_hand_quantity=8,
            reorder_point=10,
            cost_price_vnd=None,
            unit_profit_vnd=None,
            gross_margin_ratio=None,
            status_code="ACTIVE",
            status_label_vi="Đang kinh doanh",
        ),
    ]

    admin_bundle = CatalogExportBundle(
        report_title="Danh mục sản phẩm & Bảng giá kinh doanh",
        source_namespace="test_ns",
        data_classification="DEMO_SYNTHETIC_DATA",
        currency="VND",
        generated_at_vn=datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc),
        latest_updated_at=datetime(2026, 12, 19, 9, 0, tzinfo=timezone.utc),
        branch_scope_label="Toàn chuỗi",
        filter_summary_items=[("Chi nhánh", "Toàn chuỗi")],
        can_view_cost=True,
        has_active_promotions=False,
        snapshot_token="tok_multi_admin",
        rows=multi_rows,
        media_ctx=media_ctx,
    )
    info_admin = _inspect_xlsx(render_product_catalog_xlsx_bytes(admin_bundle))
    assert info_admin["formula_errors"] == []
    assert "Tổng quan" in info_admin["sheet_names"]  # type: ignore[operator]
    assert "Danh mục sản phẩm" in info_admin["sheet_names"]  # type: ignore[operator]
    assert "Đồ uống" in info_admin["sheet_names"]  # type: ignore[operator]
    assert "Bánh kẹo" in info_admin["sheet_names"]  # type: ignore[operator]
    assert "Gạo và thực phẩm" in info_admin["sheet_names"]  # type: ignore[operator]
    assert "Thông tin báo cáo" in info_admin["sheet_names"]  # type: ignore[operator]
    # Embedded image deduplicated in ZIP (appears on Danh mục sản phẩm AND Đồ uống -> 1 binary, 2 anchors!)
    assert len(info_admin["media_files"]) == 1  # type: ignore[arg-type]
    assert int(info_admin["anchors_count"]) == 2  # type: ignore[arg-type]
    assert int(info_admin["two_cell_anchors"]) == 2  # type: ignore[arg-type]

    # Check Overview TOC links & Neutral copy (zero demo/synthetic/mock labels in visible sheets!)
    ov_sheet = info_admin["sheets"]["Tổng quan"]  # type: ignore[index]
    assert len(ov_sheet["hyperlinks"]) >= 4  # type: ignore[arg-type]
    all_visible_text = " ".join(
        str(c["value"])
        for sh_n, sh_d in info_admin["sheets"].items()  # type: ignore[union-attr]
        if sh_n != "Thông tin báo cáo"
        for c in sh_d["cells"]
        if c["value"] is not None
    ).lower()
    for forbidden in ("giả lập", "dữ liệu mẫu", "synthetic", "mock"):
        assert forbidden not in all_visible_text, f"Forbidden visible label '{forbidden}' found"

    # Check Master sheet features: AutoFilter, Freeze Panes, tall row for long name, negative profit preserved,
    # formula injection neutralized, missing cost left blank (NOT 0)
    master = info_admin["sheets"]["Danh mục sản phẩm"]  # type: ignore[index]
    assert master["has_autofilter"] is True
    assert master["has_freeze"] is True
    row_heights: dict[int, float] = master["row_heights"]  # type: ignore[assignment]
    # Row 5 (1-indexed) is SP0001 with image + 140-char name -> must be >= 58pt
    assert row_heights.get(5, 0) >= 58.0
    master_cells = master["cells"]  # type: ignore[index]
    assert any(
        c["type"] == "n" and c["value"] is not None and abs(float(str(c["value"])) - (-50000.0)) < 1e-6
        for c in master_cells
    )
    assert any(str(c["value"]).startswith("'=") and "Bánh quy bơ" in str(c["value"]) for c in master_cells)
    assert any(str(c["value"]).startswith("'+") and "Gạo ST25" in str(c["value"]) for c in master_cells)
    assert any(c["value"] == "Chưa có ảnh" for c in master_cells)
    # SP0003 missing cost -> row 7 col L/M/N (Giá vốn / Lãi gộp / Biên lãi) must be blank, NOT 0
    sp3_row_num = next(c["ref"][1:] for c in master_cells if c["value"] == "SP0003")
    header_map = {
        str(c["value"]): c["ref"][0]
        for c in master_cells
        if c["ref"][1:] == "4" and c["value"] is not None
    }
    for cost_hdr in ("Giá vốn (VND)", "Lãi gộp / SP (VND)", "Biên lãi gộp"):
        col_l = header_map[cost_hdr]
        cell = next((c for c in master_cells if c["ref"] == f"{col_l}{sp3_row_num}"), None)
        assert cell is None or cell["value"] is None, f"Missing cost cell {cost_hdr} must be blank, got {cell}"

    # D) Viewer WITHOUT finance:view_cost -> cost/margin headers completely stripped from ALL sheets
    viewer_bundle = CatalogExportBundle(
        report_title=admin_bundle.report_title,
        source_namespace=admin_bundle.source_namespace,
        data_classification=admin_bundle.data_classification,
        currency=admin_bundle.currency,
        generated_at_vn=admin_bundle.generated_at_vn,
        latest_updated_at=admin_bundle.latest_updated_at,
        branch_scope_label=admin_bundle.branch_scope_label,
        filter_summary_items=admin_bundle.filter_summary_items,
        can_view_cost=False,
        has_active_promotions=False,
        snapshot_token="tok_multi_viewer",
        rows=[
            CatalogExportRow(
                **{
                    **r.__dict__,
                    "cost_price_vnd": None,
                    "unit_profit_vnd": None,
                    "gross_margin_ratio": None,
                }
            )
            for r in multi_rows
        ],
        media_ctx=media_ctx,
    )
    info_viewer = _inspect_xlsx(render_product_catalog_xlsx_bytes(viewer_bundle))
    viewer_all_strings = " ".join(str(s) for s in info_viewer["shared_strings"])  # type: ignore[arg-type]
    assert "Giá vốn (VND)" not in viewer_all_strings
    assert "Lãi gộp/đơn vị (VND)" not in viewer_all_strings
    assert "Biên lãi gộp (%)" not in viewer_all_strings

    # E) Large catalog performance check (500 SKUs, 5 groups, reused images)
    large_rows = [
        CatalogExportRow(
            product_db_id=i,
            product_code=format_product_code(i),
            external_product_id=f"SKU-{i:04d}",
            product_name=f"Sản phẩm kiểm thử hiệu năng số {i} quy cách tiêu chuẩn",
            group_name=f"Nhóm hàng {(i % 5) + 1}",
            category_name=f"Danh mục {(i % 10) + 1}",
            unit="Hộp",
            pack_spec="Hộp 500g",
            list_price_vnd=Decimal(str(20000 + i * 100)),
            current_price_vnd=Decimal(str(20000 + i * 100)),
            promo_label=None,
            on_hand_quantity=i % 40,
            reorder_point=10,
            cost_price_vnd=Decimal(str(14000 + i * 70)),
            unit_profit_vnd=Decimal(str(6000 + i * 30)),
            gross_margin_ratio=0.3,
            status_code="ACTIVE",
            status_label_vi="Đang kinh doanh",
        )
        for i in range(1, 501)
    ]
    large_media = PreparedExcelMediaContext(
        thumbnails_by_product_id={i: ("sp_shared.png", png_bytes) for i in range(1, 101)},
        total_products_checked=500,
        valid_embedded_count=100,
        missing_media_count=400,
    )
    large_bundle = CatalogExportBundle(
        report_title="Danh mục 500 sản phẩm",
        source_namespace="test_ns",
        data_classification="DEMO_SYNTHETIC_DATA",
        currency="VND",
        generated_at_vn=datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc),
        latest_updated_at=None,
        branch_scope_label="Toàn chuỗi",
        filter_summary_items=[("Chi nhánh", "Toàn chuỗi")],
        can_view_cost=True,
        has_active_promotions=False,
        snapshot_token="tok_large",
        rows=large_rows,
        media_ctx=large_media,
    )
    t0 = time.perf_counter()
    large_bytes = render_product_catalog_xlsx_bytes(large_bundle)
    elapsed = time.perf_counter() - t0
    assert elapsed < 15.0, f"500-row workbook took too long: {elapsed:.2f}s"
    info_large = _inspect_xlsx(large_bytes)
    assert info_large["formula_errors"] == []
    assert len(info_large["media_files"]) == 1  # type: ignore[arg-type]


# =============================================================================
# 2. POSTGRESQL INTEGRATION TESTS (Migration, Concurrency, Media Honesty, Unified Endpoints)
# =============================================================================


class _PgExportCtx:
    def __init__(self, scoped_dsn: str, schema_name: str, tmp_path: Path) -> None:
        self.scoped_dsn = scoped_dsn
        self.schema_name = schema_name
        self.tmp_path = tmp_path


@pytest.fixture
def pg_export_schema(tmp_path: Path) -> Iterator[_PgExportCtx]:
    raw_test_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not raw_test_url:
        pytest.skip("TEST_DATABASE_URL not set; skipping PostgreSQL integration test.")

    target: ValidatedTestTarget = validate_test_database_url(
        raw_test_url,
        raw_app_url=os.getenv("DATABASE_URL", ""),
    )
    run_id = secrets.token_hex(8)
    registry = OwnedSchemaRegistry()
    admin_engine: Engine = create_engine(target.dsn, poolclass=pool.NullPool, future=True)
    schema_name: str | None = None
    previous_overrides = app.dependency_overrides.copy()

    try:
        with admin_engine.connect() as setup_conn:
            schema_name = create_owned_test_schema(
                setup_conn,
                target=target,
                registry=registry,
                run_id=run_id,
            )
        scoped_dsn = build_schema_scoped_dsn(target.dsn, schema_name)
        yield _PgExportCtx(scoped_dsn=scoped_dsn, schema_name=schema_name, tmp_path=tmp_path)
    finally:
        app.dependency_overrides = previous_overrides
        dispose_cached_engines()
        if schema_name is not None:
            with admin_engine.connect() as teardown_conn:
                # Drop tables in small committed batches first to stay well below
                # PostgreSQL's default max_locks_per_transaction=64 on 70+ table schemas.
                table_names = [
                    str(r[0])
                    for r in teardown_conn.execute(
                        text(
                            "SELECT tablename FROM pg_tables WHERE schemaname = :sch ORDER BY tablename"
                        ),
                        {"sch": schema_name},
                    ).fetchall()
                ]
                teardown_conn.commit()
                for i in range(0, len(table_names), 15):
                    batch = table_names[i : i + 15]
                    quoted = ", ".join(f'"{schema_name}"."{t}"' for t in batch)
                    teardown_conn.execute(text(f"DROP TABLE IF EXISTS {quoted} CASCADE"))
                    teardown_conn.commit()
                drop_owned_test_schema(
                    teardown_conn,
                    target=target,
                    registry=registry,
                    run_id=run_id,
                    schema_name=schema_name,
                )
        admin_engine.dispose()


def _run_alembic(scoped_dsn: str, schema_name: str, action: str, revision: str) -> None:
    eng = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with eng.connect() as conn:
            conn.execute(text(f'SET search_path TO "{schema_name}"'))
            conn.commit()
            cfg = Config(str(_API_DIR / "alembic.ini"))
            cfg.set_main_option("script_location", str(_API_DIR / "migrations"))
            cfg.attributes["connection"] = conn
            cfg.attributes["target_schema"] = schema_name
            cfg.attributes["skip_logging_config"] = True
            if action == "upgrade":
                command.upgrade(cfg, revision)
            else:
                command.downgrade(cfg, revision)
    finally:
        eng.dispose()


@pytest.mark.postgres_integration
def test_sp_code_migration_idempotency_rollback_no_reuse_and_concurrency(
    pg_export_schema: _PgExportCtx,
) -> None:
    dsn = pg_export_schema.scoped_dsn
    schema = pg_export_schema.schema_name

    # 1) Migrate to revision RIGHT BEFORE 20261228_0061 and insert legacy products
    _run_alembic(dsn, schema, "upgrade", "20261227_0060")
    eng = create_engine(dsn, poolclass=pool.NullPool, future=True)
    try:
        with eng.begin() as conn:
            conn.execute(text(f'SET search_path TO "{schema}"'))
            conn.execute(
                text(
                    """
                    INSERT INTO product_categories (public_id, source_namespace, name, normalized_name, is_active)
                    VALUES ('cat_t001', 'test_sp_ns', 'Đồ uống', 'do uong', true)
                    """
                )
            )
            cat_id = conn.execute(
                text("SELECT id FROM product_categories WHERE public_id = 'cat_t001'")
            ).scalar_one()
            base_ts = datetime(2026, 1, 1, 8, 0, tzinfo=timezone.utc)
            for idx, (pub, ext, name) in enumerate(
                [
                    ("prd_t001", "DA22-P-0001", "Nước suối Aquafina 500ml"),
                    ("prd_t002", "DA22-P-0002", "Trà xanh Không Độ 455ml"),
                    ("prd_t003", "DA22-P-0001-V02", "Nước suối Aquafina 500ml - Lốc 6 chai"),
                ]
            ):
                conn.execute(
                    text(
                        """
                        INSERT INTO products (
                            public_id, source_namespace, external_product_id, product_name,
                            category_id, currency, status, data_classification, created_at, updated_at
                        )
                        VALUES (:pub, 'test_sp_ns', :ext, :name, :cid, 'VND', 'ACTIVE', 'DEMO_SYNTHETIC_DATA', :ts, :ts)
                        """
                    ),
                    {"pub": pub, "ext": ext, "name": name, "cid": cat_id, "ts": base_ts + timedelta(minutes=idx)},
                )

        # 2) Upgrade to 20261228_0061 -> deterministic SP0001, SP0002, SP0003
        _run_alembic(dsn, schema, "upgrade", "head")
        with eng.connect() as conn:
            conn.execute(text(f'SET search_path TO "{schema}"'))
            assigned = conn.execute(
                text(
                    """
                    SELECT external_product_id, product_code
                    FROM products
                    WHERE source_namespace = 'test_sp_ns'
                    ORDER BY id ASC
                    """
                )
            ).all()
            assert assigned == [
                ("DA22-P-0001", "SP0001"),
                ("DA22-P-0002", "SP0002"),
                ("DA22-P-0001-V02", "SP0003"),
            ]
            mapping_rows = conn.execute(
                text(
                    """
                    SELECT legacy_code, product_code
                    FROM product_code_mappings
                    WHERE source_namespace = 'test_sp_ns'
                    ORDER BY product_code ASC
                    """
                )
            ).all()
            assert mapping_rows == [
                ("DA22-P-0001", "SP0001"),
                ("DA22-P-0002", "SP0002"),
                ("DA22-P-0001-V02", "SP0003"),
            ]
            counter_val = conn.execute(
                text("SELECT last_number FROM product_code_counters WHERE source_namespace = 'test_sp_ns'")
            ).scalar_one()
            assert counter_val == 3

        # 3) Downgrade safely and re-upgrade -> idempotent deterministic assignment restored!
        _run_alembic(dsn, schema, "downgrade", "20261227_0060")
        _run_alembic(dsn, schema, "upgrade", "head")
        with eng.connect() as conn:
            conn.execute(text(f'SET search_path TO "{schema}"'))
            re_assigned = conn.execute(
                text(
                    """
                    SELECT external_product_id, product_code
                    FROM products
                    WHERE source_namespace = 'test_sp_ns'
                    ORDER BY id ASC
                    """
                )
            ).all()
            assert re_assigned == [
                ("DA22-P-0001", "SP0001"),
                ("DA22-P-0002", "SP0002"),
                ("DA22-P-0001-V02", "SP0003"),
            ]

        # 4) Legacy & SP code lookup + No code reuse after delete + independent variant code
        SessionLocal = sessionmaker(bind=eng, autoflush=False, autocommit=False)
        with SessionLocal() as sess:
            admin_orm, _ = bootstrap_admin_user(
                sess,
                username="sp_admin",
                display_name="SP Admin",
                password="StrongPassword!123",
            )
            sess.commit()
            admin_user = _make_user("admin", user_id=int(admin_orm.id))

            sp_settings = replace(
                get_settings(),
                database_url=dsn,
                sales_default_namespace="test_sp_ns",
            )
            by_old = resolve_product_by_identifier(sess, source_namespace="test_sp_ns", product_ref="DA22-P-0001")
            by_new = resolve_product_by_identifier(sess, source_namespace="test_sp_ns", product_ref="sp0001")
            assert by_old is not None and by_new is not None and by_old.id == by_new.id

            # Delete SP0002 -> next created product MUST get SP0004 (never reuse SP0002!)
            sp2 = sess.scalar(select(Product).where(Product.product_code == "SP0002"))
            assert sp2 is not None
            sess.delete(sp2)
            sess.commit()

            created_sp4 = create_product(
                sess,
                settings=sp_settings,
                current_user=admin_user,
                payload=CreateProductRequest(
                    product_name="Sữa đậu nành Fami 200ml",
                    category="Đồ uống",
                    selling_price="7000",
                    cost_price="5000",
                ),
            )
            assert created_sp4.product_code == "SP0004"
            assert created_sp4.external_product_id == "SP0004"

            # Variant on SP0001 gets its own independent SP0005
            variant_sp5 = create_product_variant(
                sess,
                settings=sp_settings,
                product_ref="SP0001",
                current_user=admin_user,
                payload=CreateVariantRequest(
                    variant_sku="AQF-THUNG24",
                    variant_name="Thùng 24 chai 500ml",
                    selling_unit="Thùng",
                    selling_price="105000",
                    cost_price="82000",
                ),
            )
            assert variant_sp5.product_code == "SP0005"

        # 5) High-concurrency allocation test: 12 threads inserting 24 products simultaneously
        pool_eng = create_engine(dsn, pool_size=15, max_overflow=10, future=True)
        try:
            PoolSession = sessionmaker(bind=pool_eng, autoflush=False, autocommit=False)

            def _worker_create(idx: int) -> str:
                with PoolSession() as ws:
                    res = create_product(
                        ws,
                        settings=sp_settings,
                        current_user=admin_user,
                        payload=CreateProductRequest(
                            product_name=f"Sản phẩm đồng thời #{idx:02d}",
                            category="Đồ uống",
                            selling_price="15000",
                            cost_price="10000",
                        ),
                    )
                    return res.product_code

            with ThreadPoolExecutor(max_workers=12) as pool_exec:
                codes = list(pool_exec.map(_worker_create, range(1, 25)))

            assert len(codes) == 24
            assert len(set(codes)) == 24, f"Duplicate codes under concurrency: {codes}"
            nums = sorted(int(c[2:]) for c in codes)
            assert nums == list(range(6, 30)), f"Non-consecutive codes: {nums}"
        finally:
            pool_eng.dispose()
    finally:
        eng.dispose()


@pytest.mark.postgres_integration
def test_unified_excel_endpoints_media_honesty_security_rbac_and_scheduled_worker(
    pg_export_schema: _PgExportCtx,
) -> None:
    dsn = pg_export_schema.scoped_dsn
    schema = pg_export_schema.schema_name
    tmp_path = pg_export_schema.tmp_path
    _run_alembic(dsn, schema, "upgrade", "head")

    commerce_dir = tmp_path / "commerce_storage"
    lake_dir = tmp_path / "lake"
    meta_dir = tmp_path / "metadata"

    # Write 1 valid image + 1 corrupt file inside commerce_storage, and 1 outside-root secret file
    valid_rel = "products/valid_sp1.png"
    _create_sample_png(commerce_dir / valid_rel, color=(15, 118, 110))
    corrupt_rel = "products/corrupt_sp4.png"
    (commerce_dir / corrupt_rel).parent.mkdir(parents=True, exist_ok=True)
    (commerce_dir / corrupt_rel).write_bytes(b"THIS IS CORRUPT IMAGE DATA")
    outside_secret = tmp_path / "secret_outside.png"
    _create_sample_png(outside_secret, color=(200, 0, 0))

    settings = Settings(
        database_url=dsn,
        commerce_storage_dir=commerce_dir,
        lakehouse_dir=lake_dir,
        metadata_dir=meta_dir,
        quality_dir=tmp_path / "quality",
        sales_default_namespace="test_excel_ns",
        analytics_source_mode="csv",
    )

    eng = create_engine(dsn, poolclass=pool.NullPool, future=True)
    SessionLocal = sessionmaker(bind=eng, autoflush=False, autocommit=False)
    try:
        with SessionLocal() as sess:
            admin_orm, _ = bootstrap_admin_user(
                sess,
                username="excel_admin",
                display_name="Excel Admin",
                password="StrongPassword!123",
            )
            sess.flush()
            admin_user = _make_user("admin", user_id=int(admin_orm.id))
            viewer_user = _make_user(
                "viewer",
                user_id=int(admin_orm.id),
                extra_removed_perms={"finance:view_cost"},
            )

            loc = OrgLocation(
                public_id="loc_0011223344556677",
                source_namespace="test_excel_ns",
                location_code="CN-Q1",
                location_name="Chi nhánh Quận 1",
                location_type="STORE",
                status="ACTIVE",
            )
            sess.add(loc)
            sess.flush()

            # 4 products testing every media rule:
            # 1) SP0001: Base product with valid dedicated photo
            p1_res = create_product(
                sess,
                settings=settings,
                current_user=admin_user,
                payload=CreateProductRequest(
                    external_product_id="DA22-P-0001",
                    product_name="Nước tinh khiết Aquafina 500ml",
                    category="Đồ uống",
                    unit="Chai",
                    selling_price="6000",
                    cost_price="4582",  # margin = (6000-4582)/6000 = 23.63%
                    reorder_point=20,
                    initial_stock=100,
                ),
            )
            # 2) SP0002: Pack variant sharing base photo (`brand-pack-variant:...`) -> MUST BE EXCLUDED!
            p2_res = create_product(
                sess,
                settings=settings,
                current_user=admin_user,
                payload=CreateProductRequest(
                    external_product_id="DA22-P-0001-V02",
                    product_name="Nước tinh khiết Aquafina 500ml - Lốc 6 chai",
                    category="Đồ uống",
                    unit="Lốc",
                    selling_price="34000",
                    cost_price="26000",
                    reorder_point=10,
                    initial_stock=25,
                ),
            )
            # 3) SP0003: Path traversal media relpath -> MUST BE BLOCKED!
            p3_res = create_product(
                sess,
                settings=settings,
                current_user=admin_user,
                payload=CreateProductRequest(
                    external_product_id="DA22-P-0003",
                    product_name="Bánh quy bơ Danisa 454g",
                    category="Bánh kẹo",
                    unit="Hộp",
                    selling_price="145000",
                    cost_price=None,
                    reorder_point=5,
                    initial_stock=0,
                ),
            )
            # 4) SP0004: Corrupt image file -> MUST fallback gracefully to 'Chưa có ảnh'!
            p4_res = create_product(
                sess,
                settings=settings,
                current_user=admin_user,
                payload=CreateProductRequest(
                    external_product_id="DA22-P-0004",
                    product_name="Nước mắm Nam Ngư 750ml",
                    category="Gia vị",
                    unit="Chai",
                    selling_price="45000",
                    cost_price="50000",  # negative margin!
                    reorder_point=15,
                    initial_stock=5,
                ),
            )

            p1 = sess.scalar(select(Product).where(Product.public_id == p1_res.product_id))
            p2 = sess.scalar(select(Product).where(Product.public_id == p2_res.product_id))
            p3 = sess.scalar(select(Product).where(Product.public_id == p3_res.product_id))
            p4 = sess.scalar(select(Product).where(Product.public_id == p4_res.product_id))
            assert p1 and p2 and p3 and p4

            # Attach media rows
            sess.add_all(
                [
                    CommerceProductMedia(
                        public_id="cmed_0000000000000001",
                        source_namespace="test_excel_ns",
                        product_id=p1.id,
                        storage_relpath=valid_rel,
                        thumbnail_relpath=valid_rel,
                        mime_type="image/png",
                        size_bytes=500,
                        sha256_hex="aaa111",
                        width=240,
                        height=320,
                        is_primary=True,
                        sort_order=0,
                        source_type="PROJECT_ASSET",
                        source_ref="studio-verified",
                        match_level="EXACT_BRANDED_SKU",
                        created_at=datetime.now(timezone.utc),
                    ),
                    CommerceProductMedia(
                        public_id="cmed_0000000000000002",
                        source_namespace="test_excel_ns",
                        product_id=p2.id,
                        storage_relpath=valid_rel,
                        thumbnail_relpath=valid_rel,
                        mime_type="image/png",
                        size_bytes=500,
                        sha256_hex="aaa111",
                        width=240,
                        height=320,
                        is_primary=True,
                        sort_order=0,
                        source_type="PROJECT_ASSET",
                        source_ref="brand-pack-variant:DA22-P-0001",
                        match_level="EXACT_BRANDED_SKU",
                        created_at=datetime.now(timezone.utc),
                    ),
                    CommerceProductMedia(
                        public_id="cmed_0000000000000003",
                        source_namespace="test_excel_ns",
                        product_id=p3.id,
                        storage_relpath="../secret_outside.png",
                        thumbnail_relpath="../secret_outside.png",
                        mime_type="image/png",
                        size_bytes=500,
                        sha256_hex="bbb222",
                        width=240,
                        height=320,
                        is_primary=True,
                        sort_order=0,
                        source_type="PROJECT_ASSET",
                        source_ref="evil-path",
                        match_level="EXACT_BRANDED_SKU",
                        created_at=datetime.now(timezone.utc),
                    ),
                    CommerceProductMedia(
                        public_id="cmed_0000000000000004",
                        source_namespace="test_excel_ns",
                        product_id=p4.id,
                        storage_relpath=corrupt_rel,
                        thumbnail_relpath=corrupt_rel,
                        mime_type="image/png",
                        size_bytes=26,
                        sha256_hex="ccc333",
                        width=240,
                        height=320,
                        is_primary=True,
                        sort_order=0,
                        source_type="PROJECT_ASSET",
                        source_ref="corrupt",
                        match_level="EXACT_BRANDED_SKU",
                        created_at=datetime.now(timezone.utc),
                    ),
                ]
            )

            # Seed StockBalance & InventoryLocationStock for /inventory/export.xlsx and current_inventory
            for p_obj, qty_v in [(p1, 100), (p2, 25), (p3, 0), (p4, 5)]:
                sess.add(
                    StockBalance(
                        source_namespace="test_excel_ns",
                        location_id=loc.id,
                        product_id=p_obj.id,
                        opening_quantity=qty_v,
                        on_hand_quantity=qty_v,
                        reorder_level=p_obj.reorder_point,
                    )
                )
                sess.add(
                    InventoryLocationStock(
                        source_namespace="test_excel_ns",
                        product_id=p_obj.id,
                        location=loc.location_name,
                        snapshot_date=date(2026, 12, 19),
                        quantity_on_hand=qty_v,
                        reorder_level=p_obj.reorder_point,
                        unit=p_obj.unit,
                    )
                )
            sess.commit()

            # Direct verification of prepare_excel_media_context security & honesty
            media_audit = prepare_excel_media_context(
                sess,
                settings=settings,
                source_namespace="test_excel_ns",
                product_db_ids=[p1.id, p2.id, p3.id, p4.id],
            )
            assert media_audit.total_products_checked == 4
            assert media_audit.valid_embedded_count == 1
            assert media_audit.excluded_shared_pack_variant_count == 1
            assert media_audit.corrupt_or_unreadable_count == 2  # path traversal blocked + corrupt file
            assert media_audit.get_for_product(product_code="SP0001") is not None
            assert media_audit.get_for_product(product_code="SP0002") is None
            assert media_audit.get_for_product(product_code="SP0003") is None
            assert media_audit.get_for_product(product_code="SP0004") is None

        # Wire FastAPI TestClient overrides
        app.dependency_overrides[get_settings] = lambda: settings
        app.dependency_overrides[require_business_user] = lambda: admin_user
        with TestClient(app) as client:
            # 1) GET /api/v1/products/export.xlsx (Admin)
            r_prod = client.get("/api/v1/products/export.xlsx")
            assert r_prod.status_code == 200, r_prod.text
            assert r_prod.headers["content-type"] == XLSX_MEDIA_TYPE
            prod_info = _inspect_xlsx(r_prod.content)
            assert prod_info["formula_errors"] == []
            assert "Tổng quan" in prod_info["sheet_names"]  # type: ignore[operator]
            assert "Danh mục sản phẩm" in prod_info["sheet_names"]  # type: ignore[operator]
            assert "Đồ uống" in prod_info["sheet_names"]  # type: ignore[operator]
            assert "Bánh kẹo" in prod_info["sheet_names"]  # type: ignore[operator]
            assert "Gia vị" in prod_info["sheet_names"]  # type: ignore[operator]
            assert len(prod_info["media_files"]) == 1  # Only SP0001 embedded!
            # SP0001..SP0004 present on Danh mục sản phẩm
            master_vals = {c["value"] for c in prod_info["sheets"]["Danh mục sản phẩm"]["cells"]}  # type: ignore[index]
            assert {"SP0001", "SP0002", "SP0003", "SP0004"}.issubset(master_vals)
            assert "Đang kinh doanh" in master_vals
            assert "Chưa có ảnh" in master_vals

            # 2) GET /api/v1/reports/preview + export.xlsx?report_type=product_catalog (snapshot_token parity!)
            r_prev = client.get("/api/v1/reports/preview", params={"report_type": "product_catalog"})
            assert r_prev.status_code == 200, r_prev.text
            prev_json = r_prev.json()
            assert prev_json["summary"]["total_products"] == 4
            snap_tok = prev_json["snapshot_token"]
            r_rep_cat = client.get(
                "/api/v1/reports/export.xlsx",
                params={"report_type": "product_catalog", "expected_snapshot_token": snap_tok},
            )
            assert r_rep_cat.status_code == 200, r_rep_cat.text
            assert r_rep_cat.headers["x-report-snapshot-token"] == snap_tok
            rep_cat_info = _inspect_xlsx(r_rep_cat.content)
            assert rep_cat_info["sheet_names"] == prod_info["sheet_names"]

            # Stale token rejected with 409
            r_stale = client.get(
                "/api/v1/reports/export.xlsx",
                params={"report_type": "product_catalog", "expected_snapshot_token": "wrong_token"},
            )
            assert r_stale.status_code == 409

            # 3) GET /api/v1/inventory/export.xlsx -> uses SP0001..SP0004 & embeds SP0001 photo!
            r_inv = client.get("/api/v1/inventory/export.xlsx")
            assert r_inv.status_code == 200, r_inv.text
            assert r_inv.headers["content-type"] == XLSX_MEDIA_TYPE
            inv_info = _inspect_xlsx(r_inv.content)
            assert inv_info["formula_errors"] == []
            assert len(inv_info["media_files"]) == 1  # SP0001 photo embedded!
            inv_all_vals = {
                c["value"]
                for sh in inv_info["sheets"].values()  # type: ignore[union-attr]
                for c in sh["cells"]
            }
            assert {"SP0001", "SP0002", "SP0003", "SP0004"}.issubset(inv_all_vals)

            # 4) GET /api/v1/reports/export.xlsx?report_type=current_inventory -> unified SP codes & photo!
            r_rep_inv = client.get("/api/v1/reports/export.xlsx", params={"report_type": "current_inventory"})
            assert r_rep_inv.status_code == 200, r_rep_inv.text
            rep_inv_info = _inspect_xlsx(r_rep_inv.content)
            assert rep_inv_info["formula_errors"] == []
            assert len(rep_inv_info["media_files"]) == 1

            # 5) Viewer WITHOUT finance:view_cost -> cost columns stripped from /products/export.xlsx!
            app.dependency_overrides[require_business_user] = lambda: viewer_user
            r_v_prod = client.get("/api/v1/products/export.xlsx")
            assert r_v_prod.status_code == 200, r_v_prod.text
            v_info = _inspect_xlsx(r_v_prod.content)
            v_strings = " ".join(str(s) for s in v_info["shared_strings"])  # type: ignore[arg-type]
            assert "Giá vốn (VND)" not in v_strings
            assert "Biên lãi gộp" not in v_strings

            # Viewer denied advisor profit XLSX export (403)
            r_v_adv = client.get("/api/v1/advisor/export.xlsx", params={"tab": "profit"})
            assert r_v_adv.status_code == 403

            # 6) Background PlatformJobWorker REPORT_SNAPSHOT (.xlsx) for product_catalog!
            app.dependency_overrides[require_business_user] = lambda: admin_user
            r_enq = client.post(
                "/api/v1/reports/exports",
                json={
                    "report_type": "product_catalog",
                    "export_format": "xlsx",
                    "filters": {},
                },
            )
            assert r_enq.status_code == 201, r_enq.text
            job_worker = PlatformJobWorker(lambda: settings)
            job_worker.run_once(settings)
            export_id = r_enq.json()["export_id"]
            # Allow either the lifespan worker or our explicit run_once to finalize
            r_dl = None
            for _ in range(25):
                r_dl = client.get(f"/api/v1/reports/exports/{export_id}/download")
                if r_dl.status_code == 200:
                    break
                job_worker.run_once(settings)
                time.sleep(0.15)
            assert r_dl is not None and r_dl.status_code == 200, (r_dl.text if r_dl is not None else "no response")
            assert r_dl.headers["content-type"] == XLSX_MEDIA_TYPE
            sched_info = _inspect_xlsx(r_dl.content)
            assert sched_info["formula_errors"] == []
            assert "Danh mục sản phẩm" in sched_info["sheet_names"]  # type: ignore[operator]
            assert len(sched_info["media_files"]) == 1
    finally:
        eng.dispose()
