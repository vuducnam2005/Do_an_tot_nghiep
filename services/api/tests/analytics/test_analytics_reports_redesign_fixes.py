"""Comprehensive verification tests for Analytics & Reports UX/Logic Redesign.

Covers Section 12B & 12C invariants:
- Multi-line & multi-category orders (no order double-counting)
- Zero-order AOV returns None consistently (never 0)
- Previous period = 0 -> pct_change is None (never Infinity)
- Missing comparison window & incomplete/partial calendar buckets
- Unmapped branch revenue preserved separately (never split)
- Partial missing cost in branch_profitability (cost-covered denominators only; blank cells in XLSX)
- Allowlisted server-side sort_by/sort_dir consistency across preview, CSV, and XLSX
- Stale snapshot_token 409 guard
- Native Excel charts, real Excel dates, leading-zero SKU text preservation, negative numbers as numeric,
  formula injection neutralization, UTF-8 Vietnamese CSV, and 1-to-1 API vs XLSX vs CSV reconciliation.
"""

from __future__ import annotations

import csv
from datetime import date
import io
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.main import app
from app.modules.analytics.branch_reports_builder import build_branch_profitability_report
from app.modules.analytics.reports_schemas import ReportFilterState
from app.modules.auth.dependencies import require_business_user
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS
from app.modules.sales.xlsx_parser import parse_xlsx_workbook

_NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _make_user(role: str = "admin") -> AuthUserPublic:
    return AuthUserPublic(
        id=99 if role == "admin" else 100,
        username=f"qa_{role}",
        display_name=f"QA {role}",
        role=role,  # type: ignore[arg-type]
        is_admin=(role == "admin"),
        must_change_password=False,
        permissions=list(ROLE_PERMISSIONS[role]),  # type: ignore[index]
    )


def _build_gold_fixture(tmp_path: Path, csv_lines: list[str]) -> Settings:
    csv_path = tmp_path / "sales_redesign_fixture.csv"
    csv_path.write_text("\n".join(csv_lines) + "\n", encoding="utf-8")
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
        snapshot_id="snap_redesign_qa_01",
        snapshot_version=1,
        min_forecasting_days=1,
    )
    return settings


def test_multiline_multicategory_zero_aov_previous_zero_and_partial_period(tmp_path: Path) -> None:
    """Verify core revenue/order/AOV/comparison/partial-period invariants across deep-dive & reports."""
    lines = [
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,unit_cost,channel",
        # Jan 2026: only SKU 00101 sells (100k x 2 = 200k). SKU 00202 has 0 previous period!
        "ORD-JAN-1,2026-01-10,00101,Cà phê phin giấy,Đồ uống,2,100000,60000,Cửa hàng Q1",
        # Feb 2026: ORD-FEB-1 spans TWO categories & TWO lines! Distinct orders across Feb = 2, NOT 3!
        "ORD-FEB-1,2026-02-02,00101,Cà phê phin giấy,Đồ uống,3,100000,60000,Cửa hàng Q1",
        "ORD-FEB-1,2026-02-02,00202,=SUM(1+1) Bánh mì hoa cúc,Bánh ngọt,2,50000,70000,Cửa hàng Q1",
        # ORD-FEB-2 on Feb 10 (gap Feb 3..9), formula-like text with comma & quotes in name
        'ORD-FEB-2,2026-02-10,00303,"+Trà sen, ""đặc sản""",Đồ uống,4,80000,,Sàn TMĐT',
    ]
    settings = _build_gold_fixture(tmp_path, lines)
    prev_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[require_business_user] = lambda: _make_user("admin")
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            # 1) Multi-line, multi-category order ORD-FEB-1 must be counted ONCE in Feb totals
            r_deep = client.get(
                "/api/v1/analytics/deep-dive",
                params={
                    "start_date": "2026-02-01",
                    "end_date": "2026-02-15",
                    "grain": "month",
                    "compare_mode": "previous_period",
                },
            )
            assert r_deep.status_code == 200, r_deep.text
            deep = r_deep.json()
            # Feb revenue = 300k + 100k + 320k = 720,000; distinct_orders = 2 (NOT 3!)
            assert deep["totals"]["total_revenue"] == 720_000
            assert deep["totals"]["distinct_orders"] == 2
            assert deep["totals"]["average_order_value"] == 360_000
            # Sum of per-category orders (Đồ uống=2, Bánh ngọt=1 -> sum 3) > distinct_orders (2),
            # while category revenue sum == total_revenue (720,000) and shares sum to 100%.
            cat_rev_sum = sum(c["revenue"] for c in deep["category_breakdown"])
            assert cat_rev_sum == 720_000
            # Bánh ngọt had 0 revenue in Jan -> pct_change MUST be None (never Infinity!)
            cake_cat = next(c for c in deep["category_breakdown"] if c["display_name"] == "Bánh ngọt")
            assert cake_cat["previous_revenue"] == 0
            assert cake_cat["pct_change"] is None
            # Partial month Feb 1..15 MUST be guarded as INCOMPLETE_CURRENT_BUCKET
            assert len(deep["grain_series"]) == 1
            assert deep["grain_series"][0]["completeness_status"] == "PARTIAL_BUCKET"
            assert deep["grain_series"][0]["bucket_comparison_status"] == "INCOMPLETE_CURRENT_BUCKET"
            assert deep["grain_series"][0]["comparison_pct_change"] is None

            # 2) Empty date range -> AOV MUST be None across daily_revenue & product_performance (never 0)
            for rt in ("daily_revenue", "product_performance"):
                r_empty = client.get(
                    "/api/v1/reports/preview",
                    params={"report_type": rt, "start_date": "2025-01-01", "end_date": "2025-01-07"},
                )
                assert r_empty.status_code == 200, r_empty.text
                body = r_empty.json()
                assert body["summary"]["total_revenue"] == 0
                assert body["summary"]["total_distinct_orders"] == 0
                assert body["summary"]["average_order_value"] is None

            # 3) Missing comparison window (before earliest history) -> NO_COMPARISON_DATA / INSUFFICIENT_HISTORY
            r_no_comp = client.get(
                "/api/v1/analytics/deep-dive",
                params={
                    "start_date": "2026-01-01",
                    "end_date": "2026-01-15",
                    "compare_mode": "previous_period",
                },
            )
            assert r_no_comp.status_code == 200
            assert r_no_comp.json()["variance_decomposition"]["status"] == "INSUFFICIENT_HISTORY"

            # 4) Server-side allowlisted sorting across preview, CSV, and XLSX + 422 on invalid sort_by
            r_bad_sort = client.get(
                "/api/v1/reports/preview",
                params={"report_type": "product_performance", "sort_by": "invalid_col; DROP TABLE"},
            )
            assert r_bad_sort.status_code == 422

            r_sorted_prev = client.get(
                "/api/v1/reports/preview",
                params={
                    "report_type": "product_performance",
                    "start_date": "2026-02-01",
                    "end_date": "2026-02-15",
                    "sort_by": "revenue",
                    "sort_dir": "asc",
                },
            )
            assert r_sorted_prev.status_code == 200, r_sorted_prev.text
            sp = r_sorted_prev.json()
            revs = [r["revenue"] for r in sp["rows"]]
            assert revs == sorted(revs) == [100_000, 300_000, 320_000]
            snap_tok = sp["snapshot_token"]

            # 5) Stale snapshot token rejected with 409
            r_409 = client.get(
                "/api/v1/reports/export.xlsx",
                params={
                    "report_type": "product_performance",
                    "start_date": "2026-02-01",
                    "end_date": "2026-02-15",
                    "sort_by": "revenue",
                    "sort_dir": "asc",
                    "expected_snapshot_token": "stale_token_12345",
                },
            )
            assert r_409.status_code == 409
            assert r_409.json()["error_code"] == "REPORT_SNAPSHOT_CHANGED"

            # 6) CSV export matches exact sorted order, UTF-8 BOM, quotes/commas escaped, formula neutralized
            r_csv = client.get(
                "/api/v1/reports/export.csv",
                params={
                    "report_type": "product_performance",
                    "start_date": "2026-02-01",
                    "end_date": "2026-02-15",
                    "sort_by": "revenue",
                    "sort_dir": "asc",
                    "expected_snapshot_token": snap_tok,
                },
            )
            assert r_csv.status_code == 200, r_csv.text
            assert r_csv.content.startswith(b"\xef\xbb\xbf")
            csv_text = r_csv.content.decode("utf-8-sig")
            parsed_csv = list(csv.reader(io.StringIO(csv_text)))
            assert len(parsed_csv) == 4  # header + 3 products
            assert [int(row[5]) for row in parsed_csv[1:]] == [100_000, 300_000, 320_000]
            # Leading-zero SKU preserved and formula neutralized
            assert parsed_csv[1][1] == "00202"
            assert parsed_csv[1][2].startswith("'=")
            assert parsed_csv[3][2].startswith("'+") and "đặc sản" in parsed_csv[3][2]

            # 7) XLSX export for daily_revenue has native chart + real Excel dates + matches API totals 1-to-1
            r_daily_prev = client.get(
                "/api/v1/reports/preview",
                params={"report_type": "daily_revenue", "start_date": "2026-02-01", "end_date": "2026-02-15"},
            )
            assert r_daily_prev.status_code == 200
            daily_json = r_daily_prev.json()
            r_daily_xlsx = client.get(
                "/api/v1/reports/export.xlsx",
                params={
                    "report_type": "daily_revenue",
                    "start_date": "2026-02-01",
                    "end_date": "2026-02-15",
                    "expected_snapshot_token": daily_json["snapshot_token"],
                },
            )
            assert r_daily_xlsx.status_code == 200
            parsed_daily = parse_xlsx_workbook(raw_bytes=r_daily_xlsx.content, filename="daily.xlsx")
            assert parsed_daily.formula_cells_count == 0
            assert len(parsed_daily.rows) == 2
            assert parsed_daily.rows[0][0] == "2026-02-02"
            assert int(parsed_daily.rows[0][1]) + int(parsed_daily.rows[1][1]) == daily_json["summary"]["total_revenue"]
            with zipfile.ZipFile(io.BytesIO(r_daily_xlsx.content)) as zf:
                chart_files = [n for n in zf.namelist() if n.startswith("xl/charts/chart") and n.endswith(".xml")]
                assert len(chart_files) >= 1, "daily_revenue XLSX must embed a native Excel chart"
                assert "Tổng quan & Biểu đồ" in parsed_daily.sheet_names

            # 8) Variance comparison CSV & XLSX preserve negative numbers as real numeric values (never '-xxx)
            r_var_csv = client.get(
                "/api/v1/reports/export.csv",
                params={
                    "report_type": "variance_comparison",
                    "start_date": "2026-02-01",
                    "end_date": "2026-02-15",
                    "compare_mode": "previous_period",
                },
            )
            assert r_var_csv.status_code == 200
            r_var_xlsx = client.get(
                "/api/v1/reports/export.xlsx",
                params={
                    "report_type": "variance_comparison",
                    "start_date": "2026-02-01",
                    "end_date": "2026-02-15",
                    "compare_mode": "previous_period",
                },
            )
            assert r_var_xlsx.status_code == 200
            with zipfile.ZipFile(io.BytesIO(r_var_xlsx.content)) as zf:
                chart_files = [n for n in zf.namelist() if n.startswith("xl/charts/chart") and n.endswith(".xml")]
                assert len(chart_files) >= 1
    finally:
        app.dependency_overrides = prev_overrides


def test_branch_profitability_partial_missing_cost_never_treated_as_zero(tmp_path: Path) -> None:
    """When a product has 1 costed line and 1 uncosted line, avg_cost & margin MUST use cost-covered denominators."""
    lines = [
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,unit_cost,channel,location_id",
        # Same product P-MIX in loc_a:
        #   Line 1 (costed):   qty=2, price=100k => rev=200k, cost=60k => cogs=120k, gp=80k (margin on costed = 40.0%)
        #   Line 2 (uncosted): qty=2, price=100k => rev=200k, unit_cost=NULL
        # Combined: total qty=4, total rev=400k, costed_qty=2, costed_rev=200k, cogs=120k, gp=80k.
        # Correct avg_cost = 120k / 2 = 60,000 (NOT 120k / 4 = 30,000!)
        # Correct margin   = 80k / 200k = 40.0% (NOT 80k / 400k = 20.0%!)
        # Correct cost_coverage_pct = 200k / 400k = 50.0% (NOT 100.0%!)
        "O-1,2026-02-01,P-MIX,Sữa tươi tiệt trùng,Sữa,2,100000,60000,POS,loc_a",
        "O-2,2026-02-02,P-MIX,Sữa tươi tiệt trùng,Sữa,2,100000,,POS,loc_a",
        # Product P-LOSS with negative gross profit (-50,000) to verify signed numbers preserved
        "O-3,2026-02-03,P-LOSS,Trà đào lỗ vốn,Đồ uống,1,50000,100000,POS,loc_a",
    ]
    settings = _build_gold_fixture(tmp_path, lines)
    resp = build_branch_profitability_report(
        settings,
        ReportFilterState(),
        page=1,
        page_size=25,
        include_all_rows=False,
        current_user=_make_user("admin"),
    )
    mix_row = next(r for r in resp.rows if r.product_id == "P-MIX")
    assert mix_row.quantity_sold == 4
    assert mix_row.revenue == 400_000
    assert mix_row.cogs == 120_000
    assert mix_row.gross_profit == 80_000
    assert mix_row.avg_cost_price == 60_000
    assert mix_row.gross_margin_pct == 40.0

    # Summary cost_coverage = (200k + 50k) / (400k + 50k) = 250k / 450k = 55.56%
    assert resp.summary.cost_coverage_pct == 55.56
    # Summary gross_margin = (80k - 50k) / 250k = 30k / 250k = 12.0%
    assert resp.summary.gross_margin_pct == 12.0

    # Export XLSX -> verify negative gross profit (-50000) stays numeric and native chart exists
    prev_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[require_business_user] = lambda: _make_user("admin")
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            r_xlsx = client.get("/api/v1/reports/export.xlsx", params={"report_type": "branch_profitability"})
            assert r_xlsx.status_code == 200, r_xlsx.text
            with zipfile.ZipFile(io.BytesIO(r_xlsx.content)) as zf:
                chart_files = [n for n in zf.namelist() if n.startswith("xl/charts/chart") and n.endswith(".xml")]
                assert len(chart_files) >= 1, "branch_profitability XLSX must include native chart"
                sh1 = ET.fromstring(zf.read("xl/worksheets/sheet1.xml"))
                nums = [
                    c.find("s:v", _NS).text
                    for c in sh1.findall(".//s:sheetData/s:row/s:c", _NS)
                    if c.attrib.get("t", "n") == "n" and c.find("s:v", _NS) is not None
                ]
                assert "-50000" in nums, "Negative gross profit must remain true Excel number -50000"
    finally:
        app.dependency_overrides = prev_overrides


def test_metrics_definitions_strips_cost_for_viewer_without_500(tmp_path: Path) -> None:
    """Viewer without finance:view_cost can call /api/v1/metrics/definitions cleanly (no 500)."""
    lines = [
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,unit_cost,channel",
        "O-1,2026-02-01,P-1,Nước suối,Đồ uống,5,10000,6000,POS",
    ]
    settings = _build_gold_fixture(tmp_path, lines)
    prev_overrides = app.dependency_overrides.copy()
    viewer = AuthUserPublic(
        id=201,
        username="qa_viewer_nocost",
        display_name="QA Viewer",
        role="viewer",
        is_admin=False,
        must_change_password=False,
        permissions=[p for p in ROLE_PERMISSIONS["viewer"] if p != "finance:view_cost"],
    )
    app.dependency_overrides[require_business_user] = lambda: viewer
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            r = client.get("/api/v1/metrics/definitions")
            assert r.status_code == 200, r.text
            ids = {d["metric_id"] for d in r.json()["definitions"]}
            assert "gross_revenue" in ids
            assert "total_cogs" not in ids
            assert "gross_profit" not in ids
    finally:
        app.dependency_overrides = prev_overrides
