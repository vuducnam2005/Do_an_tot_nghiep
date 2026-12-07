from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.ai.router import get_ai_provider
from app.ai.schemas import AiProviderStatus
from app.core.config import Settings, get_settings
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.main import app
from app.modules.analytics.xlsx_writer import XLSX_MEDIA_TYPE, build_openxml_workbook_bytes
from app.modules.auth.dependencies import require_business_user
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS
from app.modules.sales.xlsx_parser import parse_xlsx_workbook


def _make_user(role: str = "admin") -> AuthUserPublic:
    return AuthUserPublic(
        id=1,
        username=f"u_{role}",
        display_name=f"User {role}",
        role=role,  # type: ignore[arg-type]
        is_admin=(role == "admin"),
        must_change_password=False,
        permissions=list(ROLE_PERMISSIONS[role]),  # type: ignore[index]
    )


def _write_sales_fixture(tmp_path: Path) -> tuple[Settings, Path]:
    csv_path = tmp_path / "sales_fixture.csv"
    lines = [
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel",
        "O-01,2026-01-05,P-01,Cà phê hạt đặc sản,Đồ uống,4,150000,Cửa hàng Q1",
        "O-02,2026-01-18,P-02,=SUM(1+1) Trà Ô Long,Đồ uống,2,120000,Sàn TMĐT",
        "O-03,2026-02-03,P-01,Cà phê hạt đặc sản,Đồ uống,6,160000,Cửa hàng Q1",
        "O-04,2026-02-12,P-03,Bánh quy bơ Pháp,Bánh kẹo,5,90000,Sàn TMĐT",
        "O-05,2026-02-15,P-02,=SUM(1+1) Trà Ô Long,Đồ uống,3,125000,Cửa hàng Q1",
    ]
    csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    settings = Settings(
        data_source_path=csv_path,
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "metadata",
        quality_dir=tmp_path / "quality",
        forecast_models_dir=tmp_path / "models",
        analytics_source_mode="gold",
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
        snapshot_id="snap_r46_01",
        snapshot_version=1,
        min_forecasting_days=1,
    )
    return settings, csv_path


class _StubAiProvider:
    @property
    def provider_name(self) -> str:
        return "mock_gemini"

    @property
    def model_name(self) -> str:
        return "mock-model"

    @property
    def is_configured(self) -> bool:
        return True

    def get_status(self) -> AiProviderStatus:
        return AiProviderStatus(
            provider="mock_gemini",
            configured=True,
            sdk_installed=True,
            model_configured=True,
            generation_enabled=True,
            can_generate=True,
            status="READY_WITH_API_KEY",
            message="OK",
        )

    def generate_insight(self, system_prompt: str, user_prompt: str) -> str:
        return "Báo cáo đã đối chiếu số liệu từ nguồn dữ liệu hiện hành."


def test_openxml_xlsx_writer_roundtrip_utf8_numbers_and_formula_neutralization() -> None:
    raw_bytes = build_openxml_workbook_bytes(
        data_sheet_title="Báo cáo doanh thu Việt Nam",
        headers=["Mặt hàng", "Doanh thu (VND)", "Tỷ trọng (%)"],
        rows=[
            ["Cà phê sữa đá\x00\x07", 1850000, 62.5],
            ["=CMD|' /C calc'!A0", 950000, 37.5],
            ["  +AT_RISK", 0, None],
        ],
        metadata_rows=[
            ("Tên báo cáo", "Báo cáo doanh thu Việt Nam"),
            ("Phiên bản bộ chỉ số", "1.0.0"),
        ],
    )
    assert raw_bytes[:4] == b"PK\x03\x04", "Workbook must be a genuine ZIP/OpenXML archive"

    wb_data = parse_xlsx_workbook(raw_bytes=raw_bytes, filename="bao-cao.xlsx")
    assert len(wb_data.sheet_names) == 2
    assert wb_data.sheet_names[1] == "Thông tin đối chiếu"
    assert wb_data.headers == ("Mặt hàng", "Doanh thu (VND)", "Tỷ trọng (%)")
    assert wb_data.rows[0] == ("Cà phê sữa đá", "1850000", "62.5")
    # Formula payload must be neutralized as literal string prefixed with apostrophe, never <f> formula
    assert wb_data.formula_cells_count == 0
    assert wb_data.rows[1][0].startswith("'=")
    assert wb_data.rows[2][0].startswith("'")

    wb_meta = parse_xlsx_workbook(
        raw_bytes=raw_bytes,
        filename="bao-cao.xlsx",
        sheet_name="Thông tin đối chiếu",
    )
    assert wb_meta.headers == ("Thuộc tính báo cáo", "Giá trị ghi nhận")
    assert ("Phiên bản bộ chỉ số", "1.0.0") in wb_meta.rows


def test_all_four_new_report_types_preview_xlsx_snapshot_guard_and_ai(tmp_path: Path) -> None:
    settings, _ = _write_sales_fixture(tmp_path)
    prev_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[require_business_user] = lambda: _make_user("admin")
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_ai_provider] = lambda: _StubAiProvider()
    try:
        with TestClient(app) as client:
            # 1) period_revenue (monthly + previous_period -> incomplete Feb 2026 bucket guard!)
            r_period = client.get(
                "/api/v1/reports/preview",
                params={
                    "report_type": "period_revenue",
                    "grain": "month",
                    "compare_mode": "previous_period",
                    "start_date": "2026-01-01",
                    "end_date": "2026-02-15",
                },
            )
            assert r_period.status_code == 200, r_period.text
            period_json = r_period.json()
            assert period_json["metric_registry_version"] == "1.0.0"
            assert len(period_json["rows"]) == 2
            feb_row = next(
                r for r in period_json["rows"] if r["bucket_start"] == "2026-02-01"
            )
            assert feb_row["pct_change"] is None
            assert "kỳ chưa trọn" in feb_row["comparison_status_label"].lower()

            # XLSX export with matching snapshot_token succeeds and round-trips cleanly
            snap_tok = period_json["snapshot_token"]
            r_xlsx = client.get(
                "/api/v1/reports/export.xlsx",
                params={
                    "report_type": "period_revenue",
                    "grain": "month",
                    "compare_mode": "previous_period",
                    "start_date": "2026-01-01",
                    "end_date": "2026-02-15",
                    "expected_snapshot_token": snap_tok,
                },
            )
            assert r_xlsx.status_code == 200
            assert r_xlsx.headers["content-type"] == XLSX_MEDIA_TYPE
            assert r_xlsx.headers["cache-control"] == "no-store"
            assert r_xlsx.headers["x-content-type-options"] == "nosniff"
            assert r_xlsx.headers["x-report-snapshot-token"] == snap_tok
            parsed_period_xlsx = parse_xlsx_workbook(
                raw_bytes=r_xlsx.content, filename="period.xlsx"
            )
            assert len(parsed_period_xlsx.rows) == 2

            # Stale snapshot token returns 409 REPORT_SNAPSHOT_CHANGED
            r_stale = client.get(
                "/api/v1/reports/export.xlsx",
                params={
                    "report_type": "period_revenue",
                    "grain": "month",
                    "expected_snapshot_token": "stale_token_mismatch",
                },
            )
            assert r_stale.status_code == 409
            assert r_stale.json()["error_code"] == "REPORT_SNAPSHOT_CHANGED"

            # 2) store_performance reconciles mapped + unmapped == total_revenue
            r_store = client.get(
                "/api/v1/reports/preview",
                params={"report_type": "store_performance", "compare_mode": "previous_period"},
            )
            assert r_store.status_code == 200, r_store.text
            store_json = r_store.json()
            sum_rows_rev = sum(r["revenue"] for r in store_json["rows"])
            assert sum_rows_rev == store_json["summary"]["total_revenue"]
            assert (
                (store_json["summary"]["mapped_revenue_vnd"] or 0)
                + (store_json["summary"]["unmapped_revenue_vnd"] or 0)
                == store_json["summary"]["total_revenue"]
            )

            # 3) variance_comparison exposes non-causal accounting bridge and neutralizes formula product name in XLSX
            r_var = client.get(
                "/api/v1/reports/preview",
                params={
                    "report_type": "variance_comparison",
                    "start_date": "2026-02-01",
                    "end_date": "2026-02-15",
                    "compare_mode": "previous_period",
                },
            )
            assert r_var.status_code == 200, r_var.text
            var_json = r_var.json()
            assert var_json["summary"]["total_rows"] >= 4
            assert all(
                "không suy diễn nhân quả" in r["interpretation_note"].lower()
                for r in var_json["rows"]
            )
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
            wb_var = parse_xlsx_workbook(raw_bytes=r_var_xlsx.content, filename="variance.xlsx")
            assert wb_var.formula_cells_count == 0

            # 4) data_quality_governance preview + XLSX + RBAC check (viewer lacks data_quality:view)
            r_dq = client.get(
                "/api/v1/reports/preview",
                params={"report_type": "data_quality_governance"},
            )
            assert r_dq.status_code == 200, r_dq.text
            dq_json = r_dq.json()
            assert dq_json["source_layer"] == "quality_governance"
            assert dq_json["summary"]["contracts_total_count"] >= 4

            r_dq_xlsx = client.get(
                "/api/v1/reports/export.xlsx",
                params={"report_type": "data_quality_governance"},
            )
            assert r_dq_xlsx.status_code == 200
            wb_dq = parse_xlsx_workbook(raw_bytes=r_dq_xlsx.content, filename="dq.xlsx")
            assert len(wb_dq.rows) == dq_json["summary"]["total_rows"]

            # 5) Grounded AI report insight supports the new report types
            r_ai = client.post(
                "/api/v1/ai/insights",
                json={
                    "question": "Tóm tắt biến động doanh thu kỳ này",
                    "context_scope": "reports",
                    "report_type": "variance_comparison",
                    "start_date": "2026-02-01",
                    "end_date": "2026-02-15",
                    "report_compare_mode": "previous_period",
                },
            )
            assert r_ai.status_code == 200, r_ai.text
            assert r_ai.json()["grounded_metrics"]["report_summary"]["report_type"] == "variance_comparison"

            # Viewer cannot preview or export data_quality_governance (lacks data_quality:view), while store_performance works
            app.dependency_overrides[require_business_user] = lambda: _make_user("viewer")
            assert (
                client.get("/api/v1/reports/preview", params={"report_type": "data_quality_governance"}).status_code
                == 403
            )
            assert (
                client.get("/api/v1/reports/export.xlsx", params={"report_type": "data_quality_governance"}).status_code
                == 403
            )
            assert (
                client.get("/api/v1/reports/preview", params={"report_type": "store_performance"}).status_code
                == 200
            )
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev_overrides)
