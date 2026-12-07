from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.ai.rate_limiter import get_ai_rate_limiter
from app.core.config import Settings
from app.main import app
from app.ml.baselines import NaiveForecaster
from app.ml.evaluation import CALIBRATION_METHOD
from app.ml.repository import ForecastRepository
from app.ml.router import get_forecast_repository
import app.ml.repository as forecast_repository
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
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.rate_limiter import get_login_rate_limiter
from app.modules.auth.schemas import AuthUserPublic


@pytest.fixture(autouse=True)
def isolate_default_model_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every test starts without the developer's active model or cached reports."""
    monkeypatch.delenv("FORECAST_MODELS_DIR", raising=False)
    monkeypatch.setattr(forecast_repository, "DEFAULT_MODELS_DIR", tmp_path / "default_models")


@pytest.fixture(autouse=True)
def reset_ai_rate_limiter() -> Iterator[None]:
    """Ensure local AI rate-limiter state never leaks across tests."""
    limiter = get_ai_rate_limiter()
    limiter.reset()
    try:
        yield
    finally:
        limiter.reset()


@pytest.fixture(autouse=True)
def reset_login_rate_limiter() -> Iterator[None]:
    """Ensure local login rate-limiter state never leaks across tests."""
    limiter = get_login_rate_limiter()
    limiter.reset()
    try:
        yield
    finally:
        limiter.reset()


@pytest.fixture
def auth_user_override() -> Iterator[AuthUserPublic]:
    """Scoped (non-autouse) authenticated user override for business calculation tests."""
    user = AuthUserPublic(
        id=1,
        username="test_business_user",
        display_name="Test Business User",
        is_admin=False,
        must_change_password=False,
    )
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        yield user
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


@pytest.fixture
def forecast_repo(tmp_path: Path) -> ForecastRepository:
    source = tmp_path / "sales.csv"
    source.write_text(
        "order_id,order_date,product_id,product_name,quantity,unit_price,currency\n"
        "O1,2026-01-01,P1,Sample Product,1,100,VND\n",
        encoding="utf-8",
    )
    repository = ForecastRepository(models_dir=tmp_path / "models", settings=Settings(data_source_path=source))
    steps = [StepMetric(step=h, mae=10, rmse=12, wape=0.1) for h in range(1, 8)]
    metadata = ModelMetadata(
        model_id="fixture_naive",
        model_type=ModelType.NAIVE,
        display_name="Naive fixture",
        protocol_version=PROTOCOL_VERSION,
        trained_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        dataset_name=source.name,
        dataset_checksum="fixture-only",
        total_days=120,
        train_days=37,
        val_days=14,
        cal_days=14,
        test_days=14,
        features_list=["lag_1"],
        metrics=EvaluationMetrics(
            mae=10,
            rmse=12,
            wape=0.1,
            eval_period_start=date(2025, 12, 1),
            eval_period_end=date(2025, 12, 14),
            num_eval_points=14,
            horizon_step_metrics=steps,
        ),
        artifact_filename="fixture_naive.joblib",
        artifact_checksum="",
        status=ModelStatus.RELEASED,
        interval_method=CALIBRATION_METHOD,
        nominal_confidence_level=0.80,
        calibration_sample_count=14,
        calibration_half_widths=[10.0] * 7,
    )
    repository.artifact_mgr.save_artifact(NaiveForecaster(), metadata)
    forecast = ForecastResponse(
        forecast_id="fixture_forecast",
        model_id=metadata.model_id,
        model_type=metadata.model_type.value,
        model_display_name=metadata.display_name,
        generated_at=metadata.trained_at,
        cutoff_date=date(2026, 1, 1),
        forecast_start_date=date(2026, 1, 2),
        forecast_end_date=date(2026, 1, 8),
        total_forecast_revenue=700,
        interval_status=IntervalStatus.CALIBRATED,
        interval_method=CALIBRATION_METHOD,
        predictions=[
            ForecastPoint(
                step=h,
                date=date(2026, 1, 1) + timedelta(days=h),
                predicted_revenue=100,
                lower_bound=90,
                upper_bound=110,
                confidence_level=0.80,
            )
            for h in range(1, 8)
        ],
        historical_context=[HistoricalContextPoint(date=date(2026, 1, 1), actual_revenue=100)],
        metrics_summary={
            "protocol_version": PROTOCOL_VERSION,
            "mae": 10,
            "rmse": 12,
            "wape": 0.1,
            "mape": None,
            "test_days": 14,
            "nominal_confidence_level": 0.80,
            "empirical_coverage": 0.7857,
            "calibration_samples": 14,
        },
    )
    comparison = [
        BaselineComparison(
            model_type=model_type,
            display_name=model_type,
            mae=10 + index,
            rmse=12 + index,
            wape=0.1,
            is_champion=index == 0,
            model_family="baseline",
            selection_role="validation_champion" if index == 0 else "baseline",
        )
        for index, model_type in enumerate(["naive", "seasonal_naive", "moving_average"])
    ]
    evaluation = EvaluationDetailResponse(
        model_id=metadata.model_id,
        model_type=metadata.model_type.value,
        display_name=metadata.display_name,
        comparison_table=comparison,
        step_metrics=steps,
        evaluation_window={"protocol_version": PROTOCOL_VERSION, "start": "2025-12-01", "end": "2025-12-14", "points": 14},
        residual_analysis={"mean_residual": 0.0, "method": "fixture", "leakage_guard": "fixture"},
        interval_calibration=IntervalCalibrationReport(
            status=IntervalStatus.CALIBRATED,
            method=CALIBRATION_METHOD,
            nominal_level=0.80,
            calibration_sample_count=14,
            test_sample_count=98,
            empirical_coverage=0.7857,
            step_coverage=[
                StepCoverageMetric(step=h, sample_count=14, covered_count=11, empirical_coverage=11 / 14, half_width=10.0)
                for h in range(1, 8)
            ],
            notes="Fixture calibration report",
        ),
        limitations=["Fixture giả lập chỉ dùng kiểm thử API."],
        disclaimer="MOCK_FOR_TEST_ONLY",
    )
    (repository.models_dir / "latest_forecast.json").write_text(forecast.model_dump_json(), encoding="utf-8")
    (repository.models_dir / "latest_evaluation.json").write_text(evaluation.model_dump_json(), encoding="utf-8")
    return repository


@pytest.fixture
def forecast_client(
    forecast_repo: ForecastRepository,
    auth_user_override: AuthUserPublic,
) -> Iterator[TestClient]:
    del auth_user_override
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_forecast_repository] = lambda: forecast_repo
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
