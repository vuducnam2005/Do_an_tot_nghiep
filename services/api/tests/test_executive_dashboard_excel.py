"""Focused tests for redesigned Executive Dashboard APIs & multi-sheet executive_overview Excel report."""

from __future__ import annotations

from datetime import date
import io
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings, get_settings
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.main import app
from app.modules.analytics import executive_xlsx_builder as exec_builder
from app.modules.analytics.xlsx_writer import XLSX_MEDIA_TYPE
from app.modules.auth.dependencies import require_business_user
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS

_NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_NS = {"s": _NS_MAIN}


def _make_user(role: str = "admin", *, extra_removed_perms: set[str] | None = None) -> AuthUserPublic:
    perms = [p for p in ROLE_PERMISSIONS[role] if not extra_removed_perms or p not in extra_removed_perms]  # type: ignore[index]
    return AuthUserPublic(
        id=42 if role == "admin" else 43,
        username=f"exec_{role}",
        display_name=f"Exec {role}",
        role=role,  # type: ignore[arg-type]
        is_admin=(role == "admin"),
        must_change_password=False,
        permissions=perms,
    )


def _write_rich_sales_fixture(tmp_path: Path) -> Settings:
    """Fixture with leading-zero SKU, formula injection, negative GP, missing cost, and 0 previous period."""
    csv_path = tmp_path / "exec_sales_fixture.csv"
    lines = [
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,unit_cost,channel",
        # Period 1 (Jan 2026) - only SKU 00123 sells (so SKU P-NEG and P-NOCOST have 0 previous period!)
        "O-001,2026-01-10,00123,Cà phê Robusta Đặc Biệt,Đồ uống,5,100000,60000,Cửa hàng Q1",
        "O-002,2026-01-15,00123,Cà phê Robusta Đặc Biệt,Đồ uống,3,100000,60000,Sàn TMĐT",
        # Period 2 (Feb 2026) - leading-zero SKU, formula injection name, negative GP item, missing cost item
        "O-003,2026-02-01,00123,Cà phê Robusta Đặc Biệt,Đồ uống,10,100000,60000,Cửa hàng Q1",
        "O-003,2026-02-01,P-NEG,=SUM(1+1) Trà Sữa Lỗ Vốn,Đồ uống,4,50000,75000,Cửa hàng Q1",
        "O-004,2026-02-05,P-NOCOST,+1+1 Bánh Quy Chưa Có Giá Vốn,Bánh kẹo,6,80000,,Sàn TMĐT",
        "O-005,2026-02-10,00123,Cà phê Robusta Đặc Biệt,Đồ uống,2,100000,60000,Sàn TMĐT",
        "O-006,2026-02-12,P-NEG,=SUM(1+1) Trà Sữa Lỗ Vốn,Đồ uống,2,50000,75000,Cửa hàng Q3",
    ]
    csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    settings = Settings(
        data_source_path=csv_path,
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "metadata",
        quality_dir=tmp_path / "quality",
        forecast_models_dir=tmp_path / "models",
        analytics_source_mode="gold",
        database_url="",
    )
    paths = PipelinePaths.from_settings(settings)
    bronze = ingest_csv_to_bronze(source_path=csv_path, paths=paths)
    silver = transform_bronze_to_silver(bronze=bronze, paths=paths, max_rejection_rate=0.5)
    build_and_publish_gold(
        bronze=bronze,
        silver=silver,
        paths=paths,
        source_namespace=settings.sales_default_namespace,
        source_origin="postgresql_sales",
        snapshot_id="snap_exec_test_01",
        snapshot_version=1,
        min_forecasting_days=1,
    )
    return settings


def _inspect_xlsx_zip(raw_bytes: bytes) -> dict[str, object]:
    """Parse OpenXML archive structure, shared strings, sheets, formulas, and charts."""
    assert raw_bytes[:4] == b"PK\x03\x04", "Not a valid ZIP/OpenXML file"
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        names = zf.namelist()
        wb_xml = ET.fromstring(zf.read("xl/workbook.xml"))
        sheet_names = [
            el.attrib["name"]
            for el in wb_xml.findall(".//s:sheets/s:sheet", _NS)
        ]

        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in names:
            ss_xml = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in ss_xml.findall("s:si", _NS):
                text_parts = [t.text or "" for t in si.findall(".//s:t", _NS)]
                shared_strings.append("".join(text_parts))

        chart_files = [n for n in names if n.startswith("xl/charts/chart") and n.endswith(".xml")]
        sheet_files = sorted(
            [n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")],
            key=lambda s: int(s.split("sheet")[-1].split(".")[0]),
        )

        sheets_data: dict[str, list[dict[str, object]]] = {}
        formula_errors: list[str] = []
        formulas_missing_cache: list[str] = []
        untrusted_formulas: list[str] = []

        for s_name, s_file in zip(sheet_names, sheet_files):
            s_xml = ET.fromstring(zf.read(s_file))
            cells_out: list[dict[str, object]] = []
            for c in s_xml.findall(".//s:sheetData/s:row/s:c", _NS):
                ref = c.attrib.get("r", "")
                c_type = c.attrib.get("t", "n")
                f_el = c.find("s:f", _NS)
                v_el = c.find("s:v", _NS)
                is_el = c.find("s:is", _NS)
                val: str | None = None
                if c_type == "s" and v_el is not None and v_el.text is not None:
                    val = shared_strings[int(v_el.text)]
                elif c_type == "inlineStr" and is_el is not None:
                    val = "".join(t.text or "" for t in is_el.findall(".//s:t", _NS))
                elif v_el is not None:
                    val = v_el.text

                if c_type == "e" or (val in {"#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!"}):
                    formula_errors.append(f"{s_name}!{ref}={val}")
                if f_el is not None:
                    f_text = f_el.text or ""
                    if "Trà Sữa" in f_text or "CMD" in f_text or "Bánh Quy" in f_text:
                        untrusted_formulas.append(f"{s_name}!{ref}={f_text}")
                    if v_el is None:
                        formulas_missing_cache.append(f"{s_name}!{ref}={f_text}")

                cells_out.append({"ref": ref, "type": c_type, "formula": f_el.text if f_el is not None else None, "value": val})
            sheets_data[s_name] = cells_out

    return {
        "sheet_names": sheet_names,
        "chart_files": chart_files,
        "shared_strings": shared_strings,
        "sheets_data": sheets_data,
        "formula_errors": formula_errors,
        "formulas_missing_cache": formulas_missing_cache,
        "untrusted_formulas": untrusted_formulas,
    }


def test_executive_overview_preview_xlsx_reconciliation_and_edge_cases(tmp_path: Path) -> None:
    settings = _write_rich_sales_fixture(tmp_path)
    prev_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[require_business_user] = lambda: _make_user("admin")
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            params = {
                "start_date": "2026-02-01",
                "end_date": "2026-02-15",
                "compare_mode": "previous_period",
            }
            # 1) Dashboard APIs (analytics/overview + metrics/query)
            r_ov = client.get("/api/v1/analytics/overview", params={"start_date": "2026-02-01", "end_date": "2026-02-15"})
            assert r_ov.status_code == 200, r_ov.text
            ov = r_ov.json()
            assert len(ov["channel_breakdown"]) == 3
            assert sum(ch["revenue"] for ch in ov["channel_breakdown"]) == ov["total_revenue"]
            # Admin retains cost fields on analytics/overview
            assert ov["total_cogs"] is not None
            assert ov["total_gross_profit"] is not None

            r_mq = client.post(
                "/api/v1/metrics/query",
                json={
                    "metric_ids": ["gross_revenue", "distinct_orders", "units_sold", "average_order_value"],
                    "grain": "day",
                    "filters": {"start_date": "2026-02-01", "end_date": "2026-02-15"},
                    "compare_mode": "previous_period",
                },
            )
            assert r_mq.status_code == 200, r_mq.text
            mq = r_mq.json()

            # 2) Executive report preview
            r_prev = client.get(
                "/api/v1/reports/preview",
                params={"report_type": "executive_overview", **params},
            )
            assert r_prev.status_code == 200, r_prev.text
            prev = r_prev.json()
            assert prev["report_type"] == "executive_overview"
            assert prev["summary"]["total_revenue"] == mq["metrics"]["gross_revenue"]["value"] == ov["total_revenue"]
            assert prev["summary"]["total_distinct_orders"] == mq["metrics"]["distinct_orders"]["value"] == ov["total_orders"]
            assert prev["summary"]["total_units_sold"] == mq["metrics"]["units_sold"]["value"] == ov["total_units_sold"]
            snap_tok = prev["snapshot_token"]
            assert snap_tok

            # 3) Stale snapshot token returns 409 REPORT_SNAPSHOT_CHANGED
            r_stale = client.get(
                "/api/v1/reports/export.xlsx",
                params={"report_type": "executive_overview", **params, "expected_snapshot_token": "wrong_token"},
            )
            assert r_stale.status_code == 409
            assert r_stale.json()["error_code"] == "REPORT_SNAPSHOT_CHANGED"

            # 4) Export full Executive XLSX workbook
            r_xlsx = client.get(
                "/api/v1/reports/export.xlsx",
                params={"report_type": "executive_overview", **params, "expected_snapshot_token": snap_tok},
            )
            assert r_xlsx.status_code == 200, r_xlsx.text
            assert r_xlsx.headers["content-type"] == XLSX_MEDIA_TYPE
            assert r_xlsx.headers["x-report-snapshot-token"] == snap_tok

            info = _inspect_xlsx_zip(r_xlsx.content)
            sheet_names = info["sheet_names"]
            assert isinstance(sheet_names, list)
            assert "Tổng quan" in sheet_names
            assert "Xu hướng" in sheet_names
            assert "Sản phẩm" in sheet_names
            assert "Nhóm hàng" in sheet_names
            assert "Chi nhánh" in sheet_names
            assert "Tồn kho & hạn dùng" in sheet_names
            assert "Việc ưu tiên" in sheet_names
            assert "Thông tin báo cáo" in sheet_names

            # Editable native Excel charts must exist (Overview trend + structure + Trend line + Category bar)
            assert len(info["chart_files"]) >= 4, f"Expected >=4 native charts, got {info['chart_files']}"
            assert info["formula_errors"] == []
            assert info["formulas_missing_cache"] == []
            assert info["untrusted_formulas"] == []

            # Verify Sản phẩm sheet specifics
            prod_cells = info["sheets_data"]["Sản phẩm"]  # type: ignore[index]
            cell_values = [c["value"] for c in prod_cells if c["value"] is not None]
            # Leading-zero SKU preserved strictly as text "00123"
            sku_cells = [c for c in prod_cells if c["value"] == "00123"]
            assert len(sku_cells) >= 1 and sku_cells[0]["type"] in ("s", "inlineStr")
            # Formula injection neutralized with leading apostrophe
            assert any(str(v).startswith("'=") and "Trà Sữa Lỗ Vốn" in str(v) for v in cell_values)
            assert any(str(v).startswith("'+") and "Bánh Quy Chưa Có Giá Vốn" in str(v) for v in cell_values)
            # Distinct orders NOT summed from per-product rows
            assert any("Không cộng dồn" in str(v) for v in cell_values)
            # Negative gross profit preserved (P-NEG: rev 300,000 - cogs 450,000 = -150,000)
            assert any(c["type"] == "n" and c["value"] == "-150000" for c in prod_cells)
            # Total revenue reconciles 1-to-1 with Dashboard (1,980,000 VND)
            expected_rev = str(ov["total_revenue"])
            assert any(c["value"] == expected_rev for c in prod_cells)
            # Missing cost row (P-NOCOST) MUST leave COGS/GP cells empty, NOT 0
            nocost_row_num = next(
                c["ref"][1:] for c in prod_cells if c["value"] == "P-NOCOST"
            )
            nocost_row_cells = {c["ref"][0]: c for c in prod_cells if c["ref"][1:] == nocost_row_num}
            # Columns K (COGS), L (GP), M (Margin) should not contain numeric 0
            for col_letter in ("K", "L", "M"):
                cell = nocost_row_cells.get(col_letter)
                assert cell is None or cell["value"] is None, f"Missing cost cell {col_letter}{nocost_row_num} must be blank, got {cell}"
    finally:
        app.dependency_overrides = prev_overrides


def test_executive_rbac_strips_cost_branch_inventory_for_viewer_and_overview_cost_gate(tmp_path: Path) -> None:
    settings = _write_rich_sales_fixture(tmp_path)
    prev_overrides = app.dependency_overrides.copy()
    viewer = _make_user(
        "viewer",
        extra_removed_perms={"finance:view_cost", "org:view", "inventory:view"},
    )
    app.dependency_overrides[require_business_user] = lambda: viewer
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            # 1) analytics/overview strictly strips all cost fields when lacking finance:view_cost
            r_ov = client.get("/api/v1/analytics/overview", params={"start_date": "2026-02-01", "end_date": "2026-02-15"})
            assert r_ov.status_code == 200, r_ov.text
            ov = r_ov.json()
            assert ov["total_cogs"] is None
            assert ov["total_gross_profit"] is None
            assert ov["gross_margin_pct"] is None
            assert ov["cost_coverage_pct"] is None
            assert all(p["total_cogs"] is None and p["total_gross_profit"] is None for p in ov["product_breakdown"])
            assert all(c["total_cogs"] is None and c["total_gross_profit"] is None for c in ov["category_breakdown"])

            # 2) executive_overview XLSX omits Chi nhánh, Tồn kho & hạn dùng, and all cost columns
            r_xlsx = client.get(
                "/api/v1/reports/export.xlsx",
                params={"report_type": "executive_overview", "start_date": "2026-02-01", "end_date": "2026-02-15"},
            )
            assert r_xlsx.status_code == 200, r_xlsx.text
            info = _inspect_xlsx_zip(r_xlsx.content)
            sheet_names = info["sheet_names"]
            assert "Chi nhánh" not in sheet_names
            assert "Tồn kho & hạn dùng" not in sheet_names
            assert "Tổng quan" in sheet_names
            assert "Sản phẩm" in sheet_names
            # Ensure no COGS / gross profit column headers leaked on Sản phẩm or Nhóm hàng
            prod_strings = [str(c["value"]) for c in info["sheets_data"]["Sản phẩm"] if c["value"]]  # type: ignore[index]
            assert not any("Giá vốn" in s or "Lãi gộp" in s for s in prod_strings)
            assert info["formula_errors"] == []
    finally:
        app.dependency_overrides = prev_overrides


def test_executive_overview_empty_range_and_row_limit_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _write_rich_sales_fixture(tmp_path)
    prev_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[require_business_user] = lambda: _make_user("admin")
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            # Empty date range outside available data -> valid workbook with zero formula errors
            r_empty = client.get(
                "/api/v1/reports/export.xlsx",
                params={
                    "report_type": "executive_overview",
                    "start_date": "2020-01-01",
                    "end_date": "2020-01-07",
                },
            )
            assert r_empty.status_code == 200, r_empty.text
            info_empty = _inspect_xlsx_zip(r_empty.content)
            assert info_empty["formula_errors"] == []

            # Row limit exceeded -> explicit 422, never silent Top-N truncation
            monkeypatch.setattr(exec_builder, "MAX_EXECUTIVE_PRODUCT_ROWS", 2)
            r_limit = client.get(
                "/api/v1/reports/export.xlsx",
                params={
                    "report_type": "executive_overview",
                    "start_date": "2026-02-01",
                    "end_date": "2026-02-15",
                },
            )
            assert r_limit.status_code == 422
            assert "vượt quá giới hạn" in r_limit.json()["message"].lower()
    finally:
        app.dependency_overrides = prev_overrides


# ---------------------------------------------------------------------------
# PostgreSQL-backed SCOPED branch isolation, real lots/actions & advisor filters
# ---------------------------------------------------------------------------

from tests.test_business_advisor_and_lots import (  # noqa: E402, F401
    _make_client as _make_pg_client,
    isolated_env,
)


def test_executive_overview_pg_scoped_branch_isolation_lots_and_advisor_filters(
    isolated_env: dict,  # noqa: F811
) -> None:
    client = _make_pg_client(isolated_env["settings"])
    h_admin = {"Authorization": f"Bearer {isolated_env['tok_admin']}"}
    h_bm_a = {"Authorization": f"Bearer {isolated_env['tok_bm_a']}"}
    h_viewer = {"Authorization": f"Bearer {isolated_env['tok_viewer']}"}

    # 1) SCOPED branch manager cannot export unauthorized Branch B (403)
    r_denied = client.get(
        "/api/v1/reports/export.xlsx",
        params={"report_type": "executive_overview", "location_id": isolated_env["loc_b_pub"]},
        headers=h_bm_a,
    )
    assert r_denied.status_code == 403, f"Expected 403 for unauthorized branch, got {r_denied.status_code}: {r_denied.text}"

    # 2) SCOPED branch manager exporting Branch A succeeds and NEVER leaks Branch B
    r_bm_ok = client.get(
        "/api/v1/reports/export.xlsx",
        params={"report_type": "executive_overview", "location_id": isolated_env["loc_a_pub"]},
        headers=h_bm_a,
    )
    assert r_bm_ok.status_code == 200, r_bm_ok.text
    bm_info = _inspect_xlsx_zip(r_bm_ok.content)
    assert bm_info["formula_errors"] == []
    assert not any("Chi nhánh B" in s for s in bm_info["shared_strings"])  # type: ignore[union-attr]

    # 3) Admin full workbook includes real lots, expiry dates, priority actions, and zero errors
    r_adm = client.get(
        "/api/v1/reports/export.xlsx",
        params={"report_type": "executive_overview", "compare_mode": "previous_period"},
        headers=h_admin,
    )
    assert r_adm.status_code == 200, r_adm.text
    adm_info = _inspect_xlsx_zip(r_adm.content)
    assert adm_info["formula_errors"] == []
    assert adm_info["formulas_missing_cache"] == []
    assert set(adm_info["sheet_names"]) == {  # type: ignore[arg-type]
        "Tổng quan",
        "Xu hướng",
        "Sản phẩm",
        "Nhóm hàng",
        "Chi nhánh",
        "Tồn kho & hạn dùng",
        "Việc ưu tiên",
        "Thông tin báo cáo",
    }
    inv_cells = adm_info["sheets_data"]["Tồn kho & hạn dùng"]  # type: ignore[index]
    assert any("SKU-BEST" == c["value"] for c in inv_cells)

    # 4) Viewer has org:view & inventory:view, but lacks finance:view_cost -> ZERO cost/profit columns on any business sheet
    r_vw = client.get(
        "/api/v1/reports/export.xlsx",
        params={"report_type": "executive_overview"},
        headers=h_viewer,
    )
    assert r_vw.status_code == 200, r_vw.text
    vw_info = _inspect_xlsx_zip(r_vw.content)
    assert vw_info["formula_errors"] == []
    for biz_sheet in ("Tổng quan", "Xu hướng", "Sản phẩm", "Nhóm hàng", "Chi nhánh", "Tồn kho & hạn dùng", "Việc ưu tiên"):
        if biz_sheet in vw_info["sheets_data"]:  # type: ignore[operator]
            vals = [str(c["value"]) for c in vw_info["sheets_data"][biz_sheet] if c["value"]]  # type: ignore[index]
            assert not any("Giá vốn" in v or "Lãi gộp" in v or "LÃI GỘP" in v for v in vals), (
                f"Cost/profit leaked into viewer sheet {biz_sheet}: {vals}"
            )

    # 5) advisor/overview supports channel & product_id filters and returns slow_or_declining_products
    r_adv = client.get(
        "/api/v1/advisor/overview",
        params={"period_days": 30, "product_id": "SKU-BEST"},
        headers=h_admin,
    )
    assert r_adv.status_code == 200, r_adv.text
    adv = r_adv.json()
    assert all(p["product_id"] == "SKU-BEST" for p in adv["top_products"])
    assert isinstance(adv["slow_or_declining_products"], list)
    assert isinstance(adv["channel_mix"], list)

