from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
from typing import Iterator

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import joblib
import pytest
from sqlalchemy import Engine, create_engine, func, pool, select, text, update
from sqlalchemy.orm import Session

from app.ai.providers.base import AiProvider
from app.ai.router import get_ai_provider
from app.ai.schemas import AiProviderStatus
from app.core.config import Settings, get_settings
from app.core.errors import AiProviderTimeoutError
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.pipeline import run_medallion_pipeline
from app.db.session import dispose_cached_engines
from app.main import app
import app.ml.repository as forecast_repository
from app.ml.schemas import (
    PROTOCOL_VERSION,
    EvaluationMetrics,
    ForecastPoint,
    ForecastResponse,
    HistoricalContextPoint,
    IntervalStatus,
    ModelMetadata,
    ModelStatus,
    ModelType,
    StepMetric,
)
from app.modules.auth.models import AuthUser
from app.modules.auth.service import bootstrap_admin_user, create_member_user
from app.modules.products.models import InventoryAdjustment, InventoryItem, Product
from app.modules.recommendations.models import DecisionAlertReview
from tests.auth.pg_test_guard import (
    OwnedSchemaRegistry,
    ValidatedTestTarget,
    build_schema_scoped_dsn,
    create_owned_test_schema,
    drop_owned_test_schema,
    validate_test_database_url,
)

pytestmark = pytest.mark.postgres_integration

_API_DIR = Path(__file__).resolve().parents[2]


class _DecisionsPgCtx:
    def __init__(self, scoped_dsn: str, schema_name: str, tmp_path: Path) -> None:
        self.scoped_dsn = scoped_dsn
        self.schema_name = schema_name
        self.tmp_path = tmp_path


class _StubAiProvider:
    """MOCK_FOR_TEST_ONLY: deterministic stub AiProvider for PostgreSQL decision AI tests."""

    def __init__(
        self,
        *,
        reply: str = "Sản phẩm bán tốt tồn thấp cần xem xét là Trà đào cam sả.",
        error_to_raise: Exception | None = None,
    ) -> None:
        self._reply = reply
        self._error_to_raise = error_to_raise
        self.last_user_prompt = ""
        self.call_count = 0

    @property
    def provider_name(self) -> str:
        return "google_gemini"

    @property
    def model_name(self) -> str:
        return "gemini-2.5-flash"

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
            message="MOCK_FOR_TEST_ONLY ready",
        )

    def generate_insight(self, system_prompt: str, user_prompt: str) -> str:
        del system_prompt
        self.call_count += 1
        self.last_user_prompt = user_prompt
        if self._error_to_raise is not None:
            raise self._error_to_raise
        return self._reply


@pytest.fixture
def decisions_pg_schema(tmp_path: Path) -> Iterator[_DecisionsPgCtx]:
    raw_test_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not raw_test_url:
        pytest.fail("TEST_DATABASE_URL is required for PostgreSQL decision tests.")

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
        schema_engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with schema_engine.connect() as mig_conn:
                mig_conn.execute(text(f'SET search_path TO "{schema_name}"'))
                mig_conn.commit()
                cfg = Config(str(_API_DIR / "alembic.ini"))
                cfg.set_main_option("script_location", str(_API_DIR / "migrations"))
                cfg.attributes["skip_logging_config"] = True
                cfg.attributes["connection"] = mig_conn
                cfg.attributes["target_schema"] = schema_name
                cfg.attributes["database_url"] = scoped_dsn
                command.upgrade(cfg, "head")
        finally:
            schema_engine.dispose()

        yield _DecisionsPgCtx(scoped_dsn=scoped_dsn, schema_name=schema_name, tmp_path=tmp_path)
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
        dispose_cached_engines()
        if schema_name is not None and registry.is_owned(run_id, target, schema_name):
            with admin_engine.connect() as cleanup_conn:
                drop_owned_test_schema(
                    cleanup_conn,
                    target=target,
                    registry=registry,
                    run_id=run_id,
                    schema_name=schema_name,
                )
        admin_engine.dispose()


def _seed_roles(scoped_dsn: str) -> dict[str, str]:
    engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as session:
            admin_user, _ = bootstrap_admin_user(
                session,
                username="dec_admin",
                password="AdminPass#2026!",
                display_name="Quản trị viên",
            )
            admin_user.must_change_password = False
            for role in ("manager", "analyst", "viewer"):
                create_member_user(
                    session,
                    username=f"dec_{role}",
                    display_name=f"Thành viên {role}",
                    role=role,  # type: ignore[arg-type]
                    temporary_password="MemberPass#2026!",
                    location_access_mode="ALL_LOCATIONS",
                )
            session.execute(update(AuthUser).values(must_change_password=False))
            session.commit()
    finally:
        engine.dispose()
    return {
        "admin": "AdminPass#2026!",
        "manager": "MemberPass#2026!",
        "analyst": "MemberPass#2026!",
        "viewer": "MemberPass#2026!",
    }


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _write_sales_csv_and_publish_gold(tmp_path: Path, rows: list[str]) -> Settings:
    csv_path = tmp_path / "sales_fixture.csv"
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path.write_text(
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,currency\n"
        + "\n".join(rows)
        + "\n",
        encoding="utf-8",
    )
    settings = Settings(
        api_env="development",
        data_source_path=csv_path,
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "metadata",
        quality_dir=tmp_path / "quality",
        analytics_source_mode="gold",
        sales_worker_enabled=False,
    )
    res = run_medallion_pipeline(source_path=csv_path, settings=settings)
    assert res.status == "SUCCEEDED"
    return settings


def _seed_forecast_model(
    models_dir: Path,
    *,
    dataset_checksum: str,
    currency: str = "VND",
    data_classification: str = "DEMO_SYNTHETIC_DATA",
    cutoff_date: date = date(2026, 11, 22),
) -> None:
    models_dir.mkdir(parents=True, exist_ok=True)
    artifact_file = models_dir / "fixture_model.joblib"
    joblib.dump({"type": "naive"}, artifact_file)
    artifact_checksum = hashlib.sha256(artifact_file.read_bytes()).hexdigest()

    steps = [StepMetric(step=h, mae=10.0, rmse=12.0, wape=0.1) for h in range(1, 8)]
    metadata = ModelMetadata(
        model_id="fixture_model",
        model_type=ModelType.NAIVE,
        display_name="Naive fixture",
        protocol_version=PROTOCOL_VERSION,
        trained_at=datetime(2026, 11, 22, tzinfo=timezone.utc),
        dataset_name="fixture.csv",
        dataset_checksum=dataset_checksum,
        data_classification=data_classification,
        source_currency=currency,
        total_days=60,
        train_days=30,
        val_days=10,
        cal_days=10,
        test_days=10,
        features_list=["lag_1"],
        metrics=EvaluationMetrics(
            mae=10.0,
            rmse=12.0,
            wape=0.1,
            eval_period_start=cutoff_date - timedelta(days=9),
            eval_period_end=cutoff_date,
            num_eval_points=10,
            horizon_step_metrics=steps,
        ),
        artifact_filename=artifact_file.name,
        artifact_checksum=artifact_checksum,
        status=ModelStatus.RELEASED,
        is_demo=(data_classification != "REAL_DATA"),
    )
    (models_dir / "fixture_model_metadata.json").write_text(
        metadata.model_dump_json(indent=2),
        encoding="utf-8",
    )
    (models_dir / "active_model.json").write_text(
        json.dumps(
            {
                "active_model_id": "fixture_model",
                "metadata_file": "fixture_model_metadata.json",
                "artifact_file": artifact_file.name,
                "updated_at": "2026-11-22T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )
    predictions = [
        ForecastPoint(
            step=s,
            date=cutoff_date + timedelta(days=s),
            predicted_revenue=100,
            lower_bound=80,
            upper_bound=120,
            confidence_level=0.8,
        )
        for s in range(1, 8)
    ]
    forecast_payload = ForecastResponse(
        forecast_id="fc_fixture_1",
        model_id="fixture_model",
        model_type="naive",
        model_display_name="Naive fixture",
        generated_at=datetime(2026, 11, 22, tzinfo=timezone.utc),
        cutoff_date=cutoff_date,
        forecast_start_date=cutoff_date + timedelta(days=1),
        forecast_end_date=cutoff_date + timedelta(days=7),
        forecast_horizon=7,
        total_forecast_revenue=700,
        currency=currency,
        interval_status=IntervalStatus.CALIBRATED,
        interval_method="symmetric_residual_quantile",
        predictions=predictions,
        historical_context=[HistoricalContextPoint(date=cutoff_date, actual_revenue=100)],
        metrics_summary={"protocol_version": PROTOCOL_VERSION},
        data_classification=data_classification,
        is_demo=(data_classification != "REAL_DATA"),
    )
    (models_dir / "latest_forecast.json").write_text(
        forecast_payload.model_dump_json(indent=2),
        encoding="utf-8",
    )


def test_migration_0006_downgrade_and_upgrade_roundtrip(
    decisions_pg_schema: _DecisionsPgCtx,
) -> None:
    engine = create_engine(decisions_pg_schema.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with engine.connect() as conn:
            conn.execute(text(f'SET search_path TO "{decisions_pg_schema.schema_name}"'))
            conn.commit()
            cfg = Config(str(_API_DIR / "alembic.ini"))
            cfg.set_main_option("script_location", str(_API_DIR / "migrations"))
            cfg.attributes["skip_logging_config"] = True
            cfg.attributes["connection"] = conn
            cfg.attributes["target_schema"] = decisions_pg_schema.schema_name
            cfg.attributes["database_url"] = decisions_pg_schema.scoped_dsn

            command.downgrade(cfg, "20261123_0005")
            command.upgrade(cfg, "head")
    finally:
        engine.dispose()


def test_empty_inventory_never_infers_stock_from_sales(
    decisions_pg_schema: _DecisionsPgCtx,
) -> None:
    passwords = _seed_roles(decisions_pg_schema.scoped_dsn)
    gold_settings = _write_sales_csv_and_publish_gold(
        decisions_pg_schema.tmp_path / "empty_inv",
        [
            "ORD-1,2026-11-22,SKU-101,Cà phê rang xay,Đồ uống,10,50000,VND",
        ],
    )
    runtime_settings = Settings(
        api_env="development",
        database_url=decisions_pg_schema.scoped_dsn,
        data_source_path=gold_settings.data_source_path,
        lakehouse_dir=gold_settings.lakehouse_dir,
        metadata_dir=gold_settings.metadata_dir,
        quality_dir=gold_settings.quality_dir,
        analytics_source_mode="gold",
        sales_worker_enabled=False,
    )
    app.dependency_overrides[get_settings] = lambda: runtime_settings

    with TestClient(app) as client:
        mgr_headers = _login(client, "dec_manager", passwords["manager"])
        # Create catalog product with initial_stock=0 via CSV/API WITHOUT inventory snapshot?
        # Even simpler: create product via POST /api/v1/products without initial_stock (default 0, no adjustment, no snapshot)
        create_res = client.post(
            "/api/v1/products",
            headers=mgr_headers,
            json={
                "external_product_id": "SKU-101",
                "product_name": "Cà phê rang xay",
                "category": "Đồ uống",
                "selling_price": "50000",
                "reorder_point": 15,
                "initial_stock": 0,
            },
        )
        assert create_res.status_code == 201, create_res.text

        res = client.get("/api/v1/recommendations/overview", headers=mgr_headers)
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["inventory_summary"]["status"] == "NO_INVENTORY_SNAPSHOT"
        assert body["inventory_summary"]["has_snapshot"] is False
        assert body["inventory_summary"]["total_on_hand_units"] is None
        assert len(body["product_alerts"]) == 1
        alert = body["product_alerts"][0]
        assert alert["alert_type"] == "MISSING_PRODUCT_DATA"
        assert alert["on_hand_quantity"] is None
        assert alert["suggested_order_quantity"] is None
        assert alert["suggested_order_note"] == "Chưa đủ thông tin để đề xuất"


def test_inventory_cases_source_mismatch_permissions_ai_and_concurrent_nomutation(
    decisions_pg_schema: _DecisionsPgCtx,
) -> None:
    passwords = _seed_roles(decisions_pg_schema.scoped_dsn)

    # Sales across 5 of 7 days (date gaps: missing Nov 18 and Nov 20), plus a missing-in-catalog SKU-MISS
    gold_settings = _write_sales_csv_and_publish_gold(
        decisions_pg_schema.tmp_path / "full_cases",
        [
            "ORD-1,2026-11-16,SKU-HOT-LOW,Trà đào cam sả,Đồ uống,8,35000,VND",
            "ORD-2,2026-11-17,SKU-HOT-LOW,Trà đào cam sả,Đồ uống,7,35000,VND",
            "ORD-3,2026-11-19,SKU-ZERO-DEMAND,Bánh mì chả,Đồ ăn,6,25000,VND",
            "ORD-4,2026-11-21,SKU-HIGH,Nước mắm chai,Gia vị,1,40000,VND",
            "ORD-5,2026-11-22,SKU-MISS,Sản phẩm chưa khai báo,Khác,3,20000,VND",
        ],
    )
    runtime_settings = Settings(
        api_env="development",
        database_url=decisions_pg_schema.scoped_dsn,
        data_source_path=gold_settings.data_source_path,
        lakehouse_dir=gold_settings.lakehouse_dir,
        metadata_dir=gold_settings.metadata_dir,
        quality_dir=gold_settings.quality_dir,
        analytics_source_mode="gold",
        sales_worker_enabled=False,
    )
    app.dependency_overrides[get_settings] = lambda: runtime_settings

    with TestClient(app) as client:
        mgr_headers = _login(client, "dec_manager", passwords["manager"])
        admin_headers = _login(client, "dec_admin", passwords["admin"])
        analyst_headers = _login(client, "dec_analyst", passwords["analyst"])
        viewer_headers = _login(client, "dec_viewer", passwords["viewer"])

        # Unauthenticated blocked 401
        assert client.get("/api/v1/recommendations/overview").status_code == 401

        # Seed 4 catalog products with real stock states via products API
        created_public_ids: dict[str, str] = {}
        for payload in (
            {
                "external_product_id": "SKU-HOT-LOW",
                "product_name": "Trà đào cam sả",
                "category": "Đồ uống",
                "selling_price": "35000",
                "reorder_point": 20,
                "initial_stock": 5,
            },
            {
                "external_product_id": "SKU-ZERO-DEMAND",
                "product_name": "Bánh mì chả",
                "category": "Đồ ăn",
                "selling_price": "25000",
                "reorder_point": 10,
                "initial_stock": 0,
            },
            {
                "external_product_id": "SKU-ZERO-IDLE",
                "product_name": "Cốc giấy",
                "category": "Vật tư",
                "selling_price": "5000",
                "reorder_point": 10,
                "initial_stock": 0,
            },
            {
                "external_product_id": "SKU-HIGH",
                "product_name": "Nước mắm chai",
                "category": "Gia vị",
                "selling_price": "40000",
                "reorder_point": 10,
                "initial_stock": 500,
            },
        ):
            r = client.post("/api/v1/products", headers=mgr_headers, json=payload)
            assert r.status_code == 201, r.text
            created_public_ids[str(payload["external_product_id"])] = r.json()["product_id"]

        # Record a real adjustment so snapshot presence is confirmed even for 0-stock items
        adj = client.post(
            "/api/v1/inventory/adjustments",
            headers=mgr_headers,
            json={
                "product_id": created_public_ids["SKU-HIGH"],
                "adjustment_type": "RESTOCK",
                "quantity_delta": 10,
                "reason": "Kiểm kê bổ sung",
            },
        )
        assert adj.status_code == 200, adj.text

        # 1. Verify mismatched forecast is blocked by SOURCE_MISMATCH
        _seed_forecast_model(
            forecast_repository.DEFAULT_MODELS_DIR,
            dataset_checksum="wrong-checksum-from-older-dataset",
        )
        overview_res = client.get("/api/v1/recommendations/overview?window_days=7", headers=analyst_headers)
        assert overview_res.status_code == 200, overview_res.text
        ov = overview_res.json()

        assert ov["status"] == "PARTIAL"  # 5/7 observed days -> R1 INSUFFICIENT_DATA
        assert ov["current_period"]["observed_days"] == 5
        assert ov["current_period"]["expected_days"] == 7
        assert ov["forecast_context"]["status"] == "SOURCE_MISMATCH"
        assert ov["forecast_context"]["total_forecast_revenue"] is None

        inv_sum = ov["inventory_summary"]
        assert inv_sum["status"] == "READY"
        assert inv_sum["has_snapshot"] is True
        assert inv_sum["total_on_hand_units"] == 515  # 5 + 0 + 0 + 510
        assert inv_sum["out_of_stock_count"] == 2
        assert inv_sum["low_stock_count"] == 1
        assert inv_sum["high_stock_count"] == 1
        assert inv_sum["unmatched_sales_products_count"] == 1

        by_id = {item["product_id"]: item for item in ov["product_alerts"]}
        assert by_id["SKU-ZERO-DEMAND"]["alert_type"] == "OUT_OF_STOCK_WITH_DEMAND"
        assert by_id["SKU-ZERO-DEMAND"]["severity"] == "CRITICAL"
        assert by_id["SKU-ZERO-DEMAND"]["estimated_days_of_cover"] == 0.0
        assert by_id["SKU-ZERO-DEMAND"]["suggested_order_quantity"] is None
        assert by_id["SKU-ZERO-DEMAND"]["suggested_order_note"] == "Chưa đủ thông tin để đề xuất"

        assert by_id["SKU-ZERO-IDLE"]["alert_type"] == "OUT_OF_STOCK"
        assert by_id["SKU-ZERO-IDLE"]["estimated_days_of_cover"] is None

        assert by_id["SKU-HOT-LOW"]["alert_type"] == "HIGH_DEMAND_LOW_STOCK"
        assert by_id["SKU-HOT-LOW"]["severity"] == "CRITICAL"
        assert by_id["SKU-HOT-LOW"]["threshold_gap"] == 15
        assert by_id["SKU-HOT-LOW"]["suggested_order_quantity"] is None

        assert by_id["SKU-HIGH"]["alert_type"] == "SLOW_MOVING_HIGH_STOCK"
        assert by_id["SKU-HIGH"]["severity"] == "INFO"

        assert by_id["SKU-MISS"]["alert_type"] == "MISSING_PRODUCT_DATA"
        assert by_id["SKU-MISS"]["product_status"] == "MISSING_IN_CATALOG"
        assert by_id["SKU-MISS"]["on_hand_quantity"] is None
        assert by_id["SKU-MISS"]["suggested_order_quantity"] is None

        # Search and alert_filter checks
        q_res = client.get("/api/v1/recommendations/overview?q=Tr%C3%A0%20%C4%91%C3%A0o&alert_filter=LOW_STOCK", headers=viewer_headers)
        assert q_res.status_code == 200
        assert [i["product_id"] for i in q_res.json()["product_alerts"]] == ["SKU-HOT-LOW"]

        # 2. Verify matching forecast fingerprint unlocks forecast_context == READY
        manifest_path = PipelinePaths.from_settings(runtime_settings).published_gold_manifest_path
        manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
        _seed_forecast_model(
            forecast_repository.DEFAULT_MODELS_DIR,
            dataset_checksum=manifest_data["source_checksum_sha256"],
        )
        matched_res = client.get("/api/v1/recommendations/overview", headers=analyst_headers)
        assert matched_res.status_code == 200
        assert matched_res.json()["forecast_context"]["status"] == "READY"
        assert matched_res.json()["forecast_context"]["total_forecast_revenue"] == 700

        # 3. RBAC for manual review acknowledgement (manager/admin allowed, analyst/viewer 403)
        review_payload = {
            "target_key": "PRODUCT:SKU-HOT-LOW",
            "external_product_id": "SKU-HOT-LOW",
            "alert_type": "HIGH_DEMAND_LOW_STOCK",
            "window_days": 7,
            "as_of_date": "2026-11-22",
            "note": "Đã kiểm tra kho, chờ nhập bổ sung.",
        }
        assert (
            client.post("/api/v1/recommendations/reviews", headers=analyst_headers, json=review_payload).status_code
            == 403
        )
        assert (
            client.post("/api/v1/recommendations/reviews", headers=viewer_headers, json=review_payload).status_code
            == 403
        )
        ack_res = client.post("/api/v1/recommendations/reviews", headers=mgr_headers, json=review_payload)
        assert ack_res.status_code == 200, ack_res.text
        assert ack_res.json()["review_status"] == "ACKNOWLEDGED"

        # Subsequent GET reflects persisted review
        after_ack = client.get("/api/v1/recommendations/overview", headers=admin_headers)
        assert after_ack.status_code == 200
        hot_after = {i["product_id"]: i for i in after_ack.json()["product_alerts"]}["SKU-HOT-LOW"]
        assert hot_after["review"]["note"] == "Đã kiểm tra kho, chờ nhập bổ sung."

        # 4. AI insights with context_scope="decisions": bounded, no raw ORD-1, fail-closed on timeout
        stub_ai = _StubAiProvider()
        app.dependency_overrides[get_ai_provider] = lambda: stub_ai
        ai_ok = client.post(
            "/api/v1/ai/insights",
            headers=analyst_headers,
            json={
                "question": "Những mặt hàng nào bán tốt nhưng tồn kho thấp?",
                "start_date": "2026-11-16",
                "end_date": "2026-11-22",
                "category": None,
                "context_scope": "decisions",
                "window_days": 7,
            },
        )
        assert ai_ok.status_code == 200, ai_ok.text
        gm = ai_ok.json()["grounded_metrics"]
        assert gm["decision_summary"] is not None
        assert len(gm["decision_summary"]["top_attention_products"]) <= 5
        assert gm["decision_summary"]["forecast_summary"]["status"] == "READY"
        assert "ORD-1" not in stub_ai.last_user_prompt
        assert "ORD-2" not in stub_ai.last_user_prompt
        assert client.post(
            "/api/v1/ai/insights",
            headers=viewer_headers,
            json={
                "question": "Tóm tắt tồn kho?",
                "context_scope": "decisions",
            },
        ).status_code == 403

        # Timeout fails closed 504 AI_PROVIDER_TIMEOUT
        app.dependency_overrides[get_ai_provider] = lambda: _StubAiProvider(
            error_to_raise=AiProviderTimeoutError()
        )
        ai_timeout = client.post(
            "/api/v1/ai/insights",
            headers=analyst_headers,
            json={"question": "Tóm tắt cảnh báo tồn kho?", "context_scope": "decisions"},
        )
        assert ai_timeout.status_code == 504
        assert ai_timeout.json()["error_code"] == "AI_PROVIDER_TIMEOUT"

        # 5. Concurrent GET reads + No mutation check
        engine = create_engine(decisions_pg_schema.scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(engine) as s_before:
                before_counts = (
                    s_before.execute(select(func.count(Product.id))).scalar_one(),
                    s_before.execute(select(func.sum(InventoryItem.on_hand_quantity))).scalar_one(),
                    s_before.execute(select(func.count(InventoryAdjustment.id))).scalar_one(),
                    s_before.execute(select(func.count(DecisionAlertReview.id))).scalar_one(),
                )

            def _concurrent_get(_: int) -> tuple[int, int, int]:
                with TestClient(app) as c:
                    r = c.get("/api/v1/recommendations/overview", headers=analyst_headers)
                    payload = r.json()
                    return (
                        r.status_code,
                        payload["inventory_summary"]["total_on_hand_units"],
                        len(payload["product_alerts"]),
                    )

            with ThreadPoolExecutor(max_workers=6) as pool_exec:
                results = list(pool_exec.map(_concurrent_get, range(6)))

            assert all(item == (200, 515, 5) for item in results)

            with Session(engine) as s_after:
                after_counts = (
                    s_after.execute(select(func.count(Product.id))).scalar_one(),
                    s_after.execute(select(func.sum(InventoryItem.on_hand_quantity))).scalar_one(),
                    s_after.execute(select(func.count(InventoryAdjustment.id))).scalar_one(),
                    s_after.execute(select(func.count(DecisionAlertReview.id))).scalar_one(),
                )
            assert after_counts == before_counts
        finally:
            engine.dispose()

        # 6. Catalog vs Sales classification mismatch triggers SOURCE_MISMATCH
        engine_mut = create_engine(decisions_pg_schema.scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(engine_mut) as s_mut:
                s_mut.execute(text("UPDATE products SET data_classification = 'REAL_DATA'"))
                s_mut.commit()
        finally:
            engine_mut.dispose()

        mismatch_res = client.get("/api/v1/recommendations/overview", headers=analyst_headers)
        assert mismatch_res.status_code == 200
        assert mismatch_res.json()["inventory_summary"]["status"] == "SOURCE_MISMATCH"
        assert mismatch_res.json()["product_alerts"] == []
