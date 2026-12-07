from __future__ import annotations

from pathlib import Path

import duckdb
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.ai.providers.gemini import GeminiProvider
from app.ai.schemas import AiProviderStatus
from app.ai.service import AiInsightService
from app.core.config import Settings, get_settings
from app.core.errors import AiProviderNotConfiguredError
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import load_active_gold_snapshot
from app.data_pipeline.pipeline import run_medallion_pipeline
from app.main import app
from app.modules.auth.schemas import AuthUserPublic


def _make_settings(tmp_path: Path, source_csv: Path, mode: str = "gold") -> Settings:
    return Settings(
        data_source_path=source_csv,
        lakehouse_dir=tmp_path / "data" / "lake",
        metadata_dir=tmp_path / "data" / "metadata",
        quality_dir=tmp_path / "data" / "quality",
        analytics_source_mode=mode,  # type: ignore[arg-type]
    )


def _write_csv(path: Path, lines: list[str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


class _MockAiProvider:
    def __init__(self, reply: str = "Phân tích giả lập từ mock AI.") -> None:
        self._reply = reply
        self.last_user_prompt = ""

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
            provider=self.provider_name,
            configured=True,
            sdk_installed=True,
            model_configured=True,
            generation_enabled=True,
            can_generate=True,
            status="READY_WITH_API_KEY",
            message="Mock provider active",
        )

    def generate_insight(self, system_prompt: str, user_prompt: str) -> str:
        self.last_user_prompt = user_prompt
        return self._reply


def test_deterministic_gold_dashboard_and_business_analytics_consistency(
    tmp_path: Path,
    auth_user_override: AuthUserPublic,
) -> None:
    del auth_user_override
    # Deterministic hand-computed fixture:
    # O-1 (2026-11-01): SKU-A (Cat1, 2*50000=100000) + SKU-B (Cat2, 1*40000=40000) => rev=140000
    # O-2 (2026-11-02): SKU-A (Cat1, 1*50000=50000) + SKU-C (Cat1, 3*20000=60000) => rev=110000
    # O-3 (2026-11-03): SKU-B (Cat2, 2*40000=80000) => rev=80000
    # Total: revenue=330000, orders=3, units=9, AOV=110000
    # Cat1: rev=210000 (SKU-A 150000 + SKU-C 60000), Cat2: rev=120000
    source = _write_csv(
        tmp_path / "input" / "fixture.csv",
        [
            "order_id,order_date,product_id,product_name,category,quantity,unit_price",
            "O-1,2026-11-01,SKU-A,Sản phẩm A,Cat1,2,50000",
            "O-1,2026-11-01,SKU-B,Sản phẩm B,Cat2,1,40000",
            "O-2,2026-11-02,SKU-A,Sản phẩm A,Cat1,1,50000",
            "O-2,2026-11-02,SKU-C,Sản phẩm C,Cat1,3,20000",
            "O-3,2026-11-03,SKU-B,Sản phẩm B,Cat2,2,40000",
        ],
    )
    settings = _make_settings(tmp_path, source, mode="gold")
    paths = PipelinePaths.from_settings(settings)

    run_res = run_medallion_pipeline(source_path=source, settings=settings)
    assert run_res.status == "SUCCEEDED"

    # Cross-check directly against Gold Parquet via DuckDB
    snapshot = load_active_gold_snapshot(paths, verify_checksums=True)
    assert snapshot.category_parquet is not None
    conn = duckdb.connect(":memory:")
    try:
        cat_rows = conn.execute(
            f"SELECT category, total_revenue, revenue_share_pct FROM read_parquet('{snapshot.category_parquet.as_posix()}') ORDER BY total_revenue DESC"
        ).fetchall()
        assert cat_rows[0][0] == "Cat1"
        assert cat_rows[0][1] == 210000
        assert cat_rows[1][0] == "Cat2"
        assert cat_rows[1][1] == 120000
    finally:
        conn.close()

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        client = TestClient(app)
        dash = client.get("/api/v1/dashboard/summary").json()
        analytics = client.get("/api/v1/analytics/overview").json()

        # Dashboard and Business Analytics unfiltered totals must match Gold 100%
        assert dash["total_revenue"] == analytics["total_revenue"] == 330000
        assert dash["total_orders"] == analytics["total_orders"] == 3
        assert dash["total_units_sold"] == analytics["total_units_sold"] == 9
        assert analytics["average_order_value"] == 110000
        assert dash["top_products"][0]["product_id"] == analytics["product_breakdown"][0]["product_id"] == "SKU-A"
        assert len(analytics["category_breakdown"]) == 2
        assert analytics["category_breakdown"][0]["category"] == "Cat1"

        # Date filter: 2026-11-01..2026-11-02 => O-1 (140k) + O-2 (110k) = 250k, 2 distinct orders
        filtered = client.get(
            "/api/v1/analytics/overview?start_date=2026-11-01&end_date=2026-11-02"
        ).json()
        assert filtered["total_revenue"] == 250000
        assert filtered["total_orders"] == 2
        assert filtered["total_units_sold"] == 7
        assert filtered["average_order_value"] == 125000

        # Category filter: Cat1 => O-1 (100k) + O-2 (110k) = 210k, 2 orders, 6 units
        cat_filtered = client.get("/api/v1/analytics/overview?category=Cat1").json()
        assert cat_filtered["total_revenue"] == 210000
        assert cat_filtered["total_orders"] == 2
        assert cat_filtered["total_units_sold"] == 6

        # Out-of-range filter => genuine Empty state (0 totals, empty lists)
        empty_res = client.get(
            "/api/v1/analytics/overview?start_date=2026-12-01&end_date=2026-12-10"
        )
        assert empty_res.status_code == 200
        empty_data = empty_res.json()
        assert empty_data["total_revenue"] == 0
        assert empty_data["daily_trend"] == []
        assert empty_data["category_breakdown"] == []
        assert empty_data["product_breakdown"] == []

        # Invalid range => 422
        invalid_range = client.get(
            "/api/v1/analytics/overview?start_date=2026-11-10&end_date=2026-11-01"
        )
        assert invalid_range.status_code == 422
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_aliases_cancellation_currency_preservation_and_mixed_currency_guard(
    tmp_path: Path,
    auth_user_override: AuthUserPublic,
) -> None:
    del auth_user_override
    # Aliased retail dataset in GBP with one cancelled order and one 0-qty invalid line
    gbp_csv = _write_csv(
        tmp_path / "input" / "uk_retail.csv",
        [
            "Transaction ID,InvoiceNo,InvoiceDate,StockCode,Description,Quantity,UnitPrice,Currency,Status",
            "TX-1,INV-10,2026-11-01T10:15:00,SKU-1,Tea Mug,2,10,GBP,Completed",
            "TX-2,INV-11,2026-11-02 09:00:00,SKU-2,Kettle,1,25,GBP,Cancelled",
            "TX-3,INV-12,2026-11-02,SKU-3,Cup,0,15,GBP,Completed",
            "TX-4,INV-13,2026-11-03,SKU-4,Spoon,4,5,GBP,Completed",
        ],
    )
    settings = _make_settings(tmp_path, gbp_csv, mode="gold")
    res = run_medallion_pipeline(
        source_path=gbp_csv,
        settings=settings,
        data_classification="EXTERNAL_RESEARCH_DATA",
        max_rejection_rate=0.6,
    )

    assert res.status == "SUCCEEDED"
    qr = res.silver.quality_report
    assert qr.valid_row_count == 2
    assert qr.rejected_row_count == 2
    assert qr.excluded_cancelled_count == 1
    assert qr.currencies_detected == ["GBP"]
    assert qr.error_breakdown == {
        "CANCELLED_TRANSACTION": 1,
        "INVALID_QUANTITY": 1,
    }
    assert res.lineage is not None
    # GBP must NEVER be silently converted to VND
    assert res.lineage.currency == "GBP"

    previous_gbp = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        client = TestClient(app)
        lh = client.get("/api/v1/lakehouse/status").json()
        assert lh["bronze_batch_count"] == 1
        assert len(lh["rejected_records_preview"]) == 2
        assert lh["published_manifest"]["currency"] == "GBP"
        analytics = client.get("/api/v1/analytics/overview").json()
        assert analytics["currency"] == "GBP"
        assert analytics["total_revenue"] == 40
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_gbp)

    # Mixed currencies (GBP + VND) without FX rate must fail quality gate
    mixed_csv = _write_csv(
        tmp_path / "input" / "mixed_fx.csv",
        [
            "order_id,order_date,product_id,product_name,category,quantity,unit_price,currency",
            "O-1,2026-11-01,SKU-1,Item A,Cat,1,10,GBP",
            "O-2,2026-11-02,SKU-2,Item B,Cat,1,50000,VND",
        ],
    )
    mixed_res = run_medallion_pipeline(source_path=mixed_csv, settings=settings)
    assert mixed_res.status == "FAILED"
    assert (
        "MIXED_CURRENCY_WITHOUT_FX_RATE"
        in mixed_res.silver.quality_report.error_breakdown
    )


def test_ai_preparation_status_and_mock_provider_flow(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    auth_user_override: AuthUserPublic,
) -> None:
    del auth_user_override
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.delenv("GEMINI_BASE_URL", raising=False)

    client = TestClient(app)
    status_res = client.get("/api/v1/ai/status")
    assert status_res.status_code == 200
    status_data = status_res.json()
    assert status_data["provider"] == "google_gemini"
    assert status_data["configured"] is False
    assert status_data["status"] == "NOT_CONFIGURED"

    provider = GeminiProvider()
    with pytest.raises(AiProviderNotConfiguredError):
        provider.generate_insight("system", "user")

    # Test grounded context builder + mock provider + guardrails end-to-end
    source = _write_csv(
        tmp_path / "input" / "ai_fixture.csv",
        [
            "order_id,order_date,product_id,product_name,category,quantity,unit_price",
            "O-1,2026-11-01,SKU-1,Cà phê A,Đồ uống,2,50000",
        ],
    )
    settings = _make_settings(tmp_path, source, mode="gold")
    assert run_medallion_pipeline(source_path=source, settings=settings).status == "SUCCEEDED"

    previous_ai = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        analytics_data = client.get("/api/v1/analytics/overview").json()
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_ai)

    from app.modules.analytics.schemas import BusinessAnalyticsResponse

    analytics_model = BusinessAnalyticsResponse.model_validate(analytics_data)
    mock_provider = _MockAiProvider("Doanh thu mẫu đạt 100.000 VND.")
    ai_service = AiInsightService(mock_provider)

    insight = ai_service.generate_grounded_insight(
        "  Tóm tắt doanh thu giúp tôi  ",
        analytics_model,
    )
    assert insight.is_ai_generated is True
    assert insight.data_classification == "DEMO_SYNTHETIC_DATA"
    assert insight.grounded_metrics.is_demo is True
    assert "chưa được xác minh" in insight.disclaimer
    assert "giả lập" not in insight.disclaimer.lower()
    assert "DEMO_SYNTHETIC_DATA" not in insight.disclaimer
    assert insight.grounded_metrics.total_revenue == 100000
    assert "100000" in mock_provider.last_user_prompt

    with pytest.raises(HTTPException) as exc_info:
        ai_service.generate_grounded_insight("ab", analytics_model)
    assert exc_info.value.status_code == 422
