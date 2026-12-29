from __future__ import annotations

import csv
import io
import os
import secrets
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Iterator

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, pool, text
from sqlalchemy.orm import Session

from app.ai.providers.gemini import GeminiProvider
from app.ai.router import get_ai_provider
from app.ai.schemas import AiProviderStatus
from app.core.config import Settings, get_settings
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.pipeline import run_medallion_pipeline
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.db.session import dispose_cached_engines
from app.main import app
from app.ml.baselines import NaiveForecaster
from app.ml.evaluation import CALIBRATION_METHOD
from app.ml.repository import ForecastRepository
from app.ml.schemas import (
    PROTOCOL_VERSION,
    BaselineComparison,
    EvaluationDetailResponse,
    EvaluationMetrics,
    ForecastPoint,
    ForecastResponse,
    HistoricalContextPoint,
    IntervalCalibrationReport,
    IntervalStatus,
    ModelMetadata,
    ModelStatus,
    ModelType,
    StepCoverageMetric,
    StepMetric,
)
from app.modules.auth.dependencies import require_business_user
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS
from app.modules.auth.service import hash_password
from app.modules.products.models import (
    InventoryItem,
    InventoryLocationStock,
    Product,
    ProductCategory,
)
from tests.auth.pg_test_guard import (
    OwnedSchemaRegistry,
    build_schema_scoped_dsn,
    create_owned_test_schema,
    drop_owned_test_schema,
    validate_test_database_url,
)

_API_DIR = Path(__file__).resolve().parents[2]


def _make_user(role: str = "manager") -> AuthUserPublic:
    return AuthUserPublic(
        id=99,
        username=f"test_{role}",
        display_name=f"Test {role}",
        role=role,  # type: ignore[arg-type]
        is_admin=(role == "admin"),
        must_change_password=False,
        permissions=list(ROLE_PERMISSIONS[role]),  # type: ignore[index]
    )


def _write_csv(path: Path, lines: list[str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _make_gold_settings(tmp_path: Path, source_csv: Path, *, mode: str = "gold") -> Settings:
    return Settings(
        data_source_path=source_csv,
        lakehouse_dir=tmp_path / "data" / "lake",
        metadata_dir=tmp_path / "data" / "metadata",
        quality_dir=tmp_path / "data" / "quality",
        forecast_models_dir=tmp_path / "data" / "models",
        analytics_source_mode=mode,  # type: ignore[arg-type]
    )


def _publish_gold_with_namespace(settings: Settings, source_csv: Path) -> None:
    paths = PipelinePaths.from_settings(settings)
    bronze = ingest_csv_to_bronze(source_path=source_csv, paths=paths)
    silver = transform_bronze_to_silver(bronze=bronze, paths=paths, max_rejection_rate=0.5)
    build_and_publish_gold(
        bronze=bronze,
        silver=silver,
        paths=paths,
        source_namespace=settings.sales_default_namespace,
        source_origin="postgresql_sales",
        snapshot_id="fixture_snap_1",
        snapshot_version=1,
        min_forecasting_days=1,
    )


class _MockAiProvider:
    def __init__(self, reply: str = "Tóm tắt báo cáo ngắn gọn bằng tiếng Việt.") -> None:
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
            message="Mock active",
        )

    def generate_insight(self, system_prompt: str, user_prompt: str) -> str:
        self.last_user_prompt = user_prompt
        return self._reply


def _override_user_and_settings(
    user: AuthUserPublic,
    settings: Settings,
    mock_ai: _MockAiProvider | None = None,
) -> dict[object, object]:
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[require_business_user] = lambda: user
    app.dependency_overrides[get_settings] = lambda: settings
    if mock_ai is not None:
        app.dependency_overrides[get_ai_provider] = lambda: mock_ai
    return previous


def _restore_overrides(previous: dict[object, object]) -> None:
    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous)


def _decode_csv_bytes(raw_bytes: bytes) -> list[list[str]]:
    assert raw_bytes.startswith(b"\xef\xbb\xbf"), "CSV must include UTF-8 BOM for Excel"
    text_body = raw_bytes.decode("utf-8-sig")
    return list(csv.reader(io.StringIO(text_body)))


def _write_forecast_artifacts(
    settings: Settings,
    *,
    calibrated: bool = True,
    source_checksum: str | None = None,
) -> ForecastRepository:
    from app.data_pipeline.config import PipelinePaths
    from app.data_pipeline.gold_manifest import load_active_gold_snapshot
    from app.ml.source import snapshot_identity

    repo = ForecastRepository(models_dir=settings.forecast_models_dir, settings=settings)
    if source_checksum is None:
        snapshot = load_active_gold_snapshot(PipelinePaths.from_settings(settings), verify_checksums=True)
        ident = snapshot_identity(snapshot)
        source_checksum = str(ident["daily_revenue_sha256"])
    else:
        ident = {"daily_revenue_sha256": source_checksum, "data_fingerprint": source_checksum}

    steps = [StepMetric(step=h, mae=1000, rmse=1200, wape=0.08) for h in range(1, 8)]
    eval_metrics = EvaluationMetrics(
        mae=1000,
        rmse=1200,
        wape=0.08,
        mape=8.0,
        eval_period_start=date(2026, 10, 1),
        eval_period_end=date(2026, 10, 15),
        num_eval_points=10,
        horizon_step_metrics=steps,
    )
    metadata = ModelMetadata(
        model_id="rep_fc_model_1",
        model_type=ModelType.RIDGE,
        display_name="Mô hình chuẩn",
        protocol_version=PROTOCOL_VERSION if calibrated else "legacy-v0",
        trained_at=datetime(2026, 11, 20, 8, 0, tzinfo=timezone.utc),
        dataset_name="test_gold",
        dataset_checksum=source_checksum,
        source_identity=ident,
        total_days=120,
        train_days=80,
        val_days=15,
        cal_days=10 if calibrated else 0,
        test_days=15,
        forecast_horizon=7,
        features_list=["lag_1", "lag_7"],
        metrics=eval_metrics,
        artifact_filename="model.joblib",
        artifact_checksum="abc123",
        status=ModelStatus.RELEASED,
        is_demo=True,
        interval_method=CALIBRATION_METHOD if calibrated else None,
        nominal_confidence_level=0.80 if calibrated else None,
        calibration_sample_count=10 if calibrated else 0,
        calibration_half_widths=[5000.0] * 7 if calibrated else None,
    )
    points = [
        ForecastPoint(
            step=h,
            date=date(2026, 11, 24 + h - 1),
            predicted_revenue=100_000 + h * 1_000,
            lower_bound=(95_000 + h * 1_000) if calibrated else None,
            upper_bound=(105_000 + h * 1_000) if calibrated else None,
            confidence_level=0.80 if calibrated else None,
        )
        for h in range(1, 8)
    ]
    forecast_resp = ForecastResponse(
        forecast_id="fc_1",
        model_id="rep_fc_model_1",
        model_type="ridge",
        model_display_name="Mô hình chuẩn",
        generated_at=datetime(2026, 11, 23, 12, 0, tzinfo=timezone.utc),
        cutoff_date=date(2026, 11, 23),
        forecast_start_date=date(2026, 11, 24),
        forecast_end_date=date(2026, 11, 30),
        forecast_horizon=7,
        total_forecast_revenue=sum(p.predicted_revenue for p in points),
        data_classification="DEMO_SYNTHETIC_DATA",
        is_demo=True,
        currency="VND",
        source_identity=metadata.source_identity,
        interval_status=IntervalStatus.CALIBRATED if calibrated else IntervalStatus.UNAVAILABLE,
        interval_method=CALIBRATION_METHOD if calibrated else None,
        historical_context=[
            HistoricalContextPoint(date=date(2026, 11, 23), actual_revenue=98_000),
        ],
        predictions=points,
        metrics_summary={
            "mae": 1000,
            "rmse": 1200,
            "wape": 0.08,
            "protocol_version": PROTOCOL_VERSION if calibrated else "legacy-v0",
        },
        disclaimer="Chỉ phục vụ tham khảo.",
    )
    eval_report = EvaluationDetailResponse(
        model_id="rep_fc_model_1",
        source_identity=metadata.source_identity,
        model_type="ridge",
        display_name="Mô hình chuẩn",
        comparison_table=[
            BaselineComparison(
                model_type="naive",
                display_name="Naive",
                mae=1200,
                rmse=1500,
                wape=0.10,
                mae_improvement_pct=0.0,
            ),
            BaselineComparison(
                model_type="ridge",
                display_name="Mô hình chuẩn",
                mae=1000,
                rmse=1200,
                wape=0.08,
                mae_improvement_pct=16.67,
                is_champion=True,
            ),
        ],
        step_metrics=steps,
        evaluation_window={"start": "2026-10-01", "end": "2026-10-15"},
        residual_analysis={"mean_error": 0.0},
        interval_calibration=IntervalCalibrationReport(
            status=IntervalStatus.CALIBRATED if calibrated else IntervalStatus.UNAVAILABLE,
            method=CALIBRATION_METHOD if calibrated else None,
            nominal_level=0.80 if calibrated else None,
            calibration_sample_count=10 if calibrated else 0,
            test_sample_count=15 * 7,
            empirical_coverage=0.81 if calibrated else None,
            step_coverage=[
                StepCoverageMetric(step=1, sample_count=15, covered_count=12, empirical_coverage=0.8, half_width=5000.0)
            ]
            if calibrated
            else [],
        ),
        limitations=["Dữ liệu thử nghiệm"],
        disclaimer="Chỉ phục vụ tham khảo.",
    )
    repo.artifact_mgr.publish_run_outputs(NaiveForecaster(), metadata, forecast_resp, eval_report)
    return repo


def test_sales_reports_multi_sku_distinct_orders_full_csv_and_formula_injection(
    tmp_path: Path,
) -> None:
    # Build 28 distinct products across 2 categories so CSV proves full dataset > page_size=25 & > Top 20.
    # Include multi-item orders across categories AND Excel formula injection strings.
    lines = [
        "order_id,order_date,product_id,product_name,category,quantity,unit_price",
        'O-001,2026-11-01,SKU-INJ,"=SUM(1,1) ""Cà phê"" Đắk Lắk",CatA,2,50000',
        "O-001,2026-11-01,SKU-002,+cmd|calc,CatB,1,40000",
        'O-002,2026-11-02,SKU-INJ,"=SUM(1,1) ""Cà phê"" Đắk Lắk",CatA,1,50000',
        "O-002,2026-11-02,SKU-003,-2+3,@CatA,3,20000",
        "O-003,2026-11-03,SKU-002,+cmd|calc,CatB,2,40000",
    ]
    # Note: 2026-11-02 has NO CatB rows; filtering CatB must NOT zero-fill 2026-11-02!
    # Add 25 more distinct SKUs on 2026-11-04..2026-11-05 (28 SKUs total)
    for idx in range(4, 29):
        pid = f"SKU-{idx:03d}"
        pname = f"  =FormulaSpace {idx}" if idx == 4 else (f"\t=TabFormula {idx}" if idx == 5 else f"Sản phẩm {idx}")
        lines.append(
            f"O-{idx:03d},2026-11-04,{pid},{pname},CatA,1,10000"
        )

    from dataclasses import replace as dc_replace
    source = _write_csv(tmp_path / "input" / "sales.csv", lines)
    settings = _make_gold_settings(tmp_path, source, mode="gold")
    run_res = run_medallion_pipeline(source_path=source, settings=settings)
    assert run_res.status == "SUCCEEDED"

    prev = _override_user_and_settings(_make_user("manager"), settings)
    try:
        client = TestClient(app)

        # 1. Daily revenue unfiltered
        daily_prev = client.get("/api/v1/reports/preview?report_type=daily_revenue&page=1&page_size=2")
        assert daily_prev.status_code == 200
        dj = daily_prev.json()
        assert dj["summary"]["total_rows"] == 4
        assert dj["summary"]["total_distinct_orders"] == 28
        assert dj["summary"]["total_revenue"] == 330_000 + 25 * 10_000
        assert len(dj["rows"]) == 2
        assert dj["pagination"]["total_pages"] == 2

        # 2. Daily revenue filtered to CatB must NOT zero-fill 2026-11-02
        catb_prev = client.get("/api/v1/reports/preview?report_type=daily_revenue&category=CatB")
        assert catb_prev.status_code == 200
        cbj = catb_prev.json()
        assert [r["date"] for r in cbj["rows"]] == ["2026-11-01", "2026-11-03"]
        assert cbj["summary"]["total_distinct_orders"] == 2
        assert cbj["summary"]["total_revenue"] == 120_000

        # 3. Product performance preview (page_size=10) vs full CSV (all 28 products!)
        prod_prev = client.get("/api/v1/reports/preview?report_type=product_performance&page=1&page_size=10")
        assert prod_prev.status_code == 200
        pj = prod_prev.json()
        assert pj["summary"]["total_products"] == 28
        assert pj["summary"]["total_distinct_orders"] == 28
        assert len(pj["rows"]) == 10
        top_row = pj["rows"][0]
        assert top_row["product_id"] == "SKU-INJ"
        assert top_row["distinct_orders"] == 2
        assert top_row["revenue"] == 150_000

        # Download CSV using snapshot_token from preview -> MUST return ALL 28 products!
        csv_resp = client.get(
            f"/api/v1/reports/export.csv?report_type=product_performance&expected_snapshot_token={pj['snapshot_token']}"
        )
        assert csv_resp.status_code == 200
        assert "text/csv" in csv_resp.headers["content-type"]
        assert csv_resp.headers["cache-control"] == "no-store"
        assert csv_resp.headers["content-disposition"].startswith('attachment; filename="bao-cao-hieu-qua-san-pham-')

        rows = _decode_csv_bytes(csv_resp.content)
        assert rows[0] == [
            "Hạng",
            "Mã sản phẩm",
            "Tên sản phẩm",
            "Danh mục",
            "Số lượng bán",
            "Doanh thu (VND)",
            "Hàng trả lại (VND)",
            "Doanh thu thuần (VND)",
            "Số đơn có sản phẩm",
        ]
        # 1 header + 28 product rows (NOT capped at page_size=10 or Top 20)
        assert len(rows) == 29

        by_pid = {r[1]: r for r in rows[1:]}
        assert by_pid["SKU-INJ"][2].startswith("'=SUM(1,1)")
        assert "Đắk Lắk" in by_pid["SKU-INJ"][2]
        assert by_pid["SKU-INJ"][5] == "150000"  # integer VND without commas or symbols
        assert by_pid["SKU-002"][2].startswith("'+cmd|calc")
        assert by_pid["SKU-003"][2].startswith("'-2+3")
        assert by_pid["SKU-003"][3].startswith("'@CatA")
        assert by_pid["SKU-004"][2].startswith("'  =FormulaSpace") or by_pid["SKU-004"][2].startswith("'=FormulaSpace")
        assert by_pid["SKU-005"][2].startswith("'\t=TabFormula") or by_pid["SKU-005"][2].startswith("'=TabFormula")

        # 4. Snapshot conflict check (409 REPORT_SNAPSHOT_CHANGED)
        stale_resp = client.get(
            "/api/v1/reports/export.csv?report_type=product_performance&expected_snapshot_token=deadbeef"
        )
        assert stale_resp.status_code == 409
        assert stale_resp.json()["error_code"] == "REPORT_SNAPSHOT_CHANGED"
    finally:
        _restore_overrides(prev)


def test_report_filter_validation_and_forecast_calibration_and_mismatch(tmp_path: Path) -> None:
    from dataclasses import replace as dc_replace
    source = _write_csv(
        tmp_path / "input" / "sales.csv",
        [
            "order_id,order_date,product_id,product_name,category,quantity,unit_price",
            "O-1,2026-11-22,P-1,Sản phẩm A,Cà phê,2,50000",
            "O-2,2026-11-23,P-2,Sản phẩm B,Trà,1,40000",
        ],
    )
    settings = _make_gold_settings(tmp_path, source, mode="gold")
    _publish_gold_with_namespace(settings, source)
    _write_forecast_artifacts(settings, calibrated=True)

    mock_ai = _MockAiProvider("Tổng doanh thu dự kiến 7 ngày tới là 728.000 VND.")
    prev = _override_user_and_settings(_make_user("analyst"), settings, mock_ai=mock_ai)
    try:
        client = TestClient(app)

        # Invalid date order
        assert client.get("/api/v1/reports/preview?report_type=daily_revenue&start_date=2026-11-10&end_date=2026-11-01").status_code == 422
        # Inventory forbids historical date filtering
        inv_bad = client.get("/api/v1/reports/preview?report_type=current_inventory&start_date=2026-11-01")
        assert inv_bad.status_code == 422
        assert inv_bad.json()["error_code"] == "INVALID_REPORT_FILTERS"
        # Forecast forbids category / location / search
        fc_bad = client.get("/api/v1/reports/preview?report_type=revenue_forecast_7d&category=C%C3%A0%20ph%C3%AA")
        assert fc_bad.status_code == 422

        # Calibrated forecast includes lower_bound / upper_bound
        fc_prev = client.get("/api/v1/reports/preview?report_type=revenue_forecast_7d")
        assert fc_prev.status_code == 200
        fj = fc_prev.json()
        assert fj["summary"]["interval_status"] == "CALIBRATED"
        assert fj["rows"][0]["lower_bound"] == 96_000
        assert fj["rows"][0]["upper_bound"] == 106_000

        fc_csv = client.get("/api/v1/reports/export.csv?report_type=revenue_forecast_7d")
        assert fc_csv.status_code == 200
        parsed_fc = _decode_csv_bytes(fc_csv.content)
        assert len(parsed_fc) == 8
        assert parsed_fc[1][3] == "96000"
        assert parsed_fc[1][4] == "106000"
        assert parsed_fc[1][5] == "80%"

        # On-demand AI report summary
        ai_resp = client.post(
            "/api/v1/ai/insights",
            json={
                "question": "Tóm tắt dự báo 7 ngày tới",
                "start_date": None,
                "end_date": None,
                "category": None,
                "context_scope": "reports",
                "report_type": "revenue_forecast_7d",
            },
        )
        assert ai_resp.status_code == 200
        assert ai_resp.json()["grounded_metrics"]["report_summary"]["report_type"] == "revenue_forecast_7d"
        assert "revenue_forecast_7d" in mock_ai.last_user_prompt

        # Uncalibrated forecast leaves bounds empty (never fabricated)
        _write_forecast_artifacts(settings, calibrated=False)
        unc_prev = client.get("/api/v1/reports/preview?report_type=revenue_forecast_7d")
        assert unc_prev.status_code == 200
        uj = unc_prev.json()
        assert uj["summary"]["interval_status"] == "LEGACY_UNVERIFIED"
        assert uj["rows"][0]["lower_bound"] is None
        assert uj["rows"][0]["upper_bound"] is None

        unc_csv = client.get("/api/v1/reports/export.csv?report_type=revenue_forecast_7d")
        assert unc_csv.status_code == 200
        parsed_unc = _decode_csv_bytes(unc_csv.content)
        assert parsed_unc[1][3] == ""
        assert parsed_unc[1][4] == ""

        # Mismatched Gold vs model source fails closed 503 FORECAST_SOURCE_MISMATCH
        _write_forecast_artifacts(settings, calibrated=True, source_checksum="wrong-checksum")
        mismatch_resp = client.get("/api/v1/reports/preview?report_type=revenue_forecast_7d")
        assert mismatch_resp.status_code == 503
        assert mismatch_resp.json()["error_code"] == "FORECAST_SOURCE_MISMATCH"
    finally:
        _restore_overrides(prev)


def test_ai_reports_empty_filter_fails_closed_with_422(tmp_path: Path) -> None:
    from dataclasses import replace as dc_replace
    source = _write_csv(
        tmp_path / "input" / "sales.csv",
        [
            "order_id,order_date,product_id,product_name,category,quantity,unit_price",
            "O-1,2026-11-22,P-1,Cà phê sữa,Cà phê,2,50000",
        ],
    )
    settings = _make_gold_settings(tmp_path, source, mode="gold")
    run_medallion_pipeline(source_path=source, settings=settings)
    prev = _override_user_and_settings(_make_user("manager"), settings, mock_ai=_MockAiProvider())
    try:
        client = TestClient(app)
        resp = client.post(
            "/api/v1/ai/insights",
            json={
                "question": "Tóm tắt sản phẩm không tồn tại",
                "start_date": None,
                "end_date": None,
                "category": "Danh mục không có",
                "context_scope": "reports",
                "report_type": "product_performance",
            },
        )
        assert resp.status_code == 422
        assert resp.json()["error_code"] == "AI_CONTEXT_EMPTY"
    finally:
        _restore_overrides(prev)


@pytest.fixture
def reports_pg_schema(tmp_path: Path) -> Iterator[tuple[Settings, dict[str, AuthUser]]]:
    raw_test_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not raw_test_url:
        pytest.fail("TEST_DATABASE_URL is required for PostgreSQL Reports integration tests.")

    target = validate_test_database_url(raw_test_url, raw_app_url=os.getenv("DATABASE_URL", ""))
    run_id = secrets.token_hex(8)
    registry = OwnedSchemaRegistry()
    admin_engine: Engine = create_engine(target.dsn, poolclass=pool.NullPool, future=True)
    schema_name: str | None = None
    previous_overrides = app.dependency_overrides.copy()

    from dataclasses import replace as dc_replace
    source = _write_csv(
        tmp_path / "input" / "sales.csv",
        [
            "order_id,order_date,product_id,product_name,category,quantity,unit_price",
            "O-1,2026-11-22,P-1,Cà phê rang xay,Cà phê,2,50000",
        ],
    )
    settings = Settings(
        data_source_path=source,
        lakehouse_dir=tmp_path / "data" / "lake",
        metadata_dir=tmp_path / "data" / "metadata",
        quality_dir=tmp_path / "data" / "quality",
        forecast_models_dir=tmp_path / "data" / "models",
        analytics_source_mode="gold",
        database_url=target.dsn,
        sales_default_namespace="ns_primary",
        sales_default_classification="DEMO_SYNTHETIC_DATA",
    )
    _publish_gold_with_namespace(settings, source)
    _write_forecast_artifacts(settings, calibrated=True)

    try:
        with admin_engine.connect() as conn:
            schema_name = create_owned_test_schema(conn, target=target, registry=registry, run_id=run_id)
        scoped_dsn = build_schema_scoped_dsn(target.dsn, schema_name)
        settings = dc_replace(settings, database_url=scoped_dsn)

        schema_engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with schema_engine.connect() as mig_conn:
                mig_conn.execute(text(f'SET search_path TO "{schema_name}"'))
                mig_conn.commit()
                alembic_cfg = Config(str(_API_DIR / "alembic.ini"))
                alembic_cfg.set_main_option("script_location", str(_API_DIR / "migrations"))
                alembic_cfg.attributes["connection"] = mig_conn
                command.upgrade(alembic_cfg, "head")

            users: dict[str, AuthUser] = {}
            with Session(schema_engine) as session:
                for role in ("admin", "manager", "analyst", "viewer"):
                    u = AuthUser(
                        username=f"rep_{role}",
                        password_hash=hash_password("Pass123456!"),
                        display_name=f"User {role}",
                        role=role,
                        is_admin=(role == "admin"),
                        is_active=True,
                        location_access_mode="ALL_LOCATIONS",
                        must_change_password=False,
                    )
                    session.add(u)
                    users[role] = u

                cat_a = ProductCategory(
                    source_namespace="ns_primary",
                    name="Cà phê",
                    normalized_name="ca phe",
                )
                cat_other = ProductCategory(
                    source_namespace="ns_other",
                    name="Bánh ngọt",
                    normalized_name="banh ngot",
                )
                session.add_all([cat_a, cat_other])
                session.flush()

                p1 = Product(
                    public_id="prd_0000000000000001",
                    source_namespace="ns_primary",
                    data_classification="DEMO_SYNTHETIC_DATA",
                    external_product_id="SKU-1",
                    product_name="=EVIL(1) Cà phê hạt",
                    category_id=cat_a.id,
                    unit="gói",
                    selling_price=Decimal("50000"),
                    reorder_point=10,
                    status="ACTIVE",
                )
                p2 = Product(
                    public_id="prd_0000000000000002",
                    source_namespace="ns_primary",
                    data_classification="DEMO_SYNTHETIC_DATA",
                    external_product_id="SKU-2",
                    product_name="Trà xanh túi lọc",
                    category_id=cat_a.id,
                    unit="hộp",
                    selling_price=Decimal("30000"),
                    reorder_point=None,
                    status="INACTIVE",
                )
                p_other = Product(
                    public_id="prd_0000000000000099",
                    source_namespace="ns_other",
                    data_classification="DEMO_SYNTHETIC_DATA",
                    external_product_id="SKU-OTHER",
                    product_name="Bánh bí mật khác namespace",
                    category_id=cat_other.id,
                    unit="hộp",
                    selling_price=Decimal("90000"),
                    reorder_point=5,
                    status="ACTIVE",
                )
                session.add_all([p1, p2, p_other])
                session.flush()

                session.add_all(
                    [
                        InventoryItem(
                            product_id=p1.id,
                            source_namespace="ns_primary",
                            on_hand_quantity=25,
                        ),
                        InventoryItem(
                            product_id=p2.id,
                            source_namespace="ns_primary",
                            on_hand_quantity=7,
                        ),
                        InventoryItem(
                            product_id=p_other.id,
                            source_namespace="ns_other",
                            on_hand_quantity=999,
                        ),
                        InventoryLocationStock(
                            source_namespace="ns_primary",
                            product_id=p1.id,
                            location="Kho trung tâm",
                            snapshot_date=date(2026, 11, 23),
                            quantity_on_hand=20,
                            reorder_level=10,
                            unit="gói",
                        ),
                        InventoryLocationStock(
                            source_namespace="ns_primary",
                            product_id=p1.id,
                            location="Cửa hàng An Bình",
                            snapshot_date=date(2026, 11, 23),
                            quantity_on_hand=5,
                            reorder_level=10,
                            unit="gói",
                        ),
                        # p2 intentionally has NO InventoryLocationStock -> tests fallback without inflating p1!
                        InventoryLocationStock(
                            source_namespace="ns_other",
                            product_id=p_other.id,
                            location="Kho ngoài",
                            snapshot_date=date(2026, 11, 23),
                            quantity_on_hand=999,
                            reorder_level=5,
                            unit="hộp",
                        ),
                    ]
                )
                session.commit()
        finally:
            schema_engine.dispose()

        yield settings, users
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
        dispose_cached_engines()
        if schema_name is not None:
            with admin_engine.connect() as cleanup_conn:
                drop_owned_test_schema(cleanup_conn, target=target, registry=registry, run_id=run_id, schema_name=schema_name)
        admin_engine.dispose()


@pytest.mark.postgres_integration
def test_inventory_report_multi_namespace_isolation_no_duplication_and_rbac(
    reports_pg_schema: tuple[Settings, dict[str, AuthUser]],
) -> None:
    settings, _users = reports_pg_schema
    mock_ai = _MockAiProvider("Tổng tồn kho hiện tại là 32 đơn vị.")
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_ai_provider] = lambda: mock_ai

    client = TestClient(app)

    def _login(username: str) -> dict[str, str]:
        resp = client.post("/api/v1/auth/login", json={"username": username, "password": "Pass123456!"})
        assert resp.status_code == 200
        return {"Authorization": f"Bearer {resp.json()['access_token']}"}

    manager_headers = _login("rep_manager")
    viewer_headers = _login("rep_viewer")

    # 1. Namespace isolation + per-location detail + zero chain duplication (20 + 5 + 7 = 32, 2 unique products)
    inv_prev = client.get("/api/v1/reports/preview?report_type=current_inventory", headers=manager_headers)
    assert inv_prev.status_code == 200
    ij = inv_prev.json()
    assert ij["summary"]["total_products"] == 2
    assert ij["summary"]["total_location_rows"] == 3
    assert ij["summary"]["total_quantity_on_hand"] == 32
    assert ij["summary"]["low_stock_rows"] == 1
    assert ij["summary"]["missing_threshold_rows"] == 1
    assert all(row["product_id"] != "SKU-OTHER" for row in ij["rows"])

    # Filter by location
    loc_prev = client.get(
        "/api/v1/reports/preview?report_type=current_inventory&location=C%E1%BB%ADa%20h%C3%A0ng%20An%20B%C3%ACnh",
        headers=manager_headers,
    )
    assert loc_prev.status_code == 200
    assert loc_prev.json()["summary"]["total_quantity_on_hand"] == 5

    # CSV neutralizes '=EVIL(1) Cà phê hạt'
    inv_csv = client.get("/api/v1/reports/export.csv?report_type=current_inventory", headers=manager_headers)
    assert inv_csv.status_code == 200
    parsed = _decode_csv_bytes(inv_csv.content)
    assert len(parsed) == 4
    # The file shows the shop code (SP0001), so the product is found by its name
    evil_rows = [r for r in parsed[1:] if "EVIL(1)" in r[2]]
    assert len(evil_rows) == 2
    assert all(r[1].startswith("SP") for r in parsed[1:])
    assert evil_rows[0][2].startswith("'=EVIL(1)")

    # 2. RBAC: viewer can read & export all 4 reports, but is denied AI summary (403)
    for rt in ("daily_revenue", "product_performance", "current_inventory", "revenue_forecast_7d"):
        assert client.get(f"/api/v1/reports/preview?report_type={rt}", headers=viewer_headers).status_code == 200
        assert client.get(f"/api/v1/reports/export.csv?report_type={rt}", headers=viewer_headers).status_code == 200

    viewer_ai = client.post(
        "/api/v1/ai/insights",
        headers=viewer_headers,
        json={
            "question": "Tóm tắt tồn kho",
            "start_date": None,
            "end_date": None,
            "category": None,
            "context_scope": "reports",
            "report_type": "current_inventory",
        },
    )
    assert viewer_ai.status_code == 403

    # Manager CAN run AI summary for current_inventory
    mgr_ai = client.post(
        "/api/v1/ai/insights",
        headers=manager_headers,
        json={
            "question": "Tóm tắt tồn kho hiện tại",
            "start_date": None,
            "end_date": None,
            "category": None,
            "context_scope": "reports",
            "report_type": "current_inventory",
        },
    )
    assert mgr_ai.status_code == 200
    assert mgr_ai.json()["grounded_metrics"]["report_summary"]["summary"]["total_quantity_on_hand"] == 32


def test_overview56_reports_channel_and_product_id_filters_and_token_binding(
    tmp_path: Path,
) -> None:
    from dataclasses import replace as dc_replace

    source = _write_csv(
        tmp_path / "input" / "sales_channel.csv",
        [
            "order_id,order_date,product_id,product_name,category,channel,quantity,unit_price",
            "O-1,2026-11-10,SKU-A,Cà phê rang,Đồ uống,Tại cửa hàng,2,50000",
            "O-2,2026-11-10,SKU-A,Cà phê rang,Đồ uống,Trực tuyến,1,50000",
            "O-3,2026-11-11,SKU-B,Trà xanh,Đồ uống,Trực tuyến,3,20000",
        ],
    )
    settings = _make_gold_settings(tmp_path, source, mode="gold")
    run_res = run_medallion_pipeline(source_path=source, settings=settings)
    assert run_res.status == "SUCCEEDED"

    prev = _override_user_and_settings(_make_user("analyst"), settings)
    try:
        client = TestClient(app)

        preview = client.get(
            "/api/v1/reports/preview",
            params={
                "report_type": "daily_revenue",
                "channel": "Trực tuyến",
                "product_id": "SKU-A",
            },
        )
        assert preview.status_code == 200
        pj = preview.json()
        assert pj["available_filters"]["channels"] == ["Trực tuyến", "Tại cửa hàng"]
        assert pj["applied_filters"]["channel"] == "Trực tuyến"
        assert pj["applied_filters"]["product_id"] == "SKU-A"
        assert pj["summary"]["total_revenue"] == 50000
        assert pj["summary"]["total_distinct_orders"] == 1

        # Matching snapshot_token exports filtered CSV cleanly
        csv_ok = client.get(
            "/api/v1/reports/export.csv",
            params={
                "report_type": "daily_revenue",
                "channel": "Trực tuyến",
                "product_id": "SKU-A",
                "expected_snapshot_token": pj["snapshot_token"],
            },
        )
        assert csv_ok.status_code == 200
        parsed = _decode_csv_bytes(csv_ok.content)
        assert len(parsed) == 2
        assert parsed[1][0] == "2026-11-10"
        assert parsed[1][1] == "50000"

        # Mismatched filter vs snapshot_token -> 409 conflict
        mismatch = client.get(
            "/api/v1/reports/export.csv",
            params={
                "report_type": "daily_revenue",
                "channel": "Tại cửa hàng",
                "expected_snapshot_token": pj["snapshot_token"],
            },
        )
        assert mismatch.status_code == 409
        assert mismatch.json()["error_code"] == "REPORT_SNAPSHOT_CHANGED"

        # Forecast report must reject channel/product_id
        bad_forecast = client.get(
            "/api/v1/reports/preview",
            params={"report_type": "revenue_forecast_7d", "channel": "Trực tuyến"},
        )
        assert bad_forecast.status_code == 422

        # CSV mode fallback also supports channel/product_id
        csv_settings = dc_replace(settings, analytics_source_mode="csv")
        app.dependency_overrides[get_settings] = lambda: csv_settings
        csv_prev = client.get(
            "/api/v1/reports/preview",
            params={"report_type": "product_performance", "channel": "Trực tuyến"},
        )
        assert csv_prev.status_code == 200
        assert csv_prev.json()["summary"]["total_revenue"] == 110000
        assert [r["product_id"] for r in csv_prev.json()["rows"]] == ["SKU-B", "SKU-A"]
    finally:
        _restore_overrides(prev)
