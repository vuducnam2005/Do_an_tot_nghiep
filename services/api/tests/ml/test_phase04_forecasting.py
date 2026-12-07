"""Core tests for Phase 04 Machine Learning Forecasting."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.ml.artifacts import ModelArtifactManager
from app.ml.baselines import MovingAverageForecaster, NaiveForecaster, SeasonalNaiveForecaster
from app.ml.dataset import ForecastingDatasetBuilder
from app.ml.evaluation import CALIBRATION_METHOD, compare_models, compute_metrics
from app.ml.features import FEATURE_NAMES, FeatureEngineer
from app.ml.forecast import ForecastGenerator
from app.ml.models import DirectHistGradientBoostingForecaster, DirectRidgeForecaster
from app.ml.repository import ForecastRepository
from app.ml.schemas import DataReadinessStatus, IntervalStatus, ModelMetadata, ModelStatus, ModelType
from app.ml.split import TimeSeriesDataSplitter


def _create_synthetic_series(num_days: int = 100, seed: int = 123) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    start = date(2026, 1, 1)
    dates = [start + timedelta(days=i) for i in range(num_days)]
    base = 2_000_000
    revs = []
    for d in dates:
        weekend = 1.3 if d.weekday() in (5, 6) else 1.0
        val = int(base * weekend + rng.integers(-200_000, 200_000))
        revs.append(max(500_000, val))

    return pd.DataFrame({"date": dates, "revenue": revs})


def test_dataset_builder_and_readiness_checks(tmp_path: Path) -> None:
    # 1. Dataset < 93 days (14 or 45 days) cannot support default Train/Val/Cal/Test + embargo => INSUFFICIENT_DATA
    short_df = _create_synthetic_series(num_days=14)
    status, msg, days = ForecastingDatasetBuilder.evaluate_readiness(short_df)
    assert status == DataReadinessStatus.INSUFFICIENT_DATA
    assert days == 14
    assert "INSUFFICIENT_DATA" in msg

    mid_df = _create_synthetic_series(num_days=45)
    status_mid, _, days_mid = ForecastingDatasetBuilder.evaluate_readiness(mid_df)
    assert status_mid == DataReadinessStatus.INSUFFICIENT_DATA
    assert days_mid == 45

    # 2. Dataset >= 93 days returns READY
    long_df = _create_synthetic_series(num_days=95)
    status_ready, _, days_ready = ForecastingDatasetBuilder.evaluate_readiness(long_df)
    assert status_ready == DataReadinessStatus.READY
    assert days_ready == 95

    # 3. CSV with missing observation days rejects by default and fills 0 only when policy is explicit
    csv_file = tmp_path / "gap_sales.csv"
    csv_file.write_text(
        "order_id,order_date,product_id,product_name,quantity,unit_price,currency\n"
        "O1,2026-05-01,SKU1,Product 1,2,50000,VND\n"
        "O2,2026-05-03,SKU1,Product 1,1,50000,VND\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="ngày thiếu"):
        ForecastingDatasetBuilder.load_from_csv(
            csv_file, data_classification="DEMO_SYNTHETIC_DATA"
        )

    loaded, report = ForecastingDatasetBuilder.load_from_csv_with_report(
        csv_file,
        missing_day_policy="explicit_zero_fill",
        data_classification="DEMO_SYNTHETIC_DATA",
    )
    assert len(loaded) == 3
    assert loaded.iloc[1]["date"] == date(2026, 5, 2)
    assert loaded.iloc[1]["revenue"] == 0
    assert report.missing_days_count == 1
    assert report.missing_day_policy == "explicit_zero_fill"


def test_feature_engineering_strict_leakage_guard() -> None:
    df = _create_synthetic_series(num_days=30)
    horizon = 7

    X, Y, cutoff_dates = FeatureEngineer.build_direct_forecasting_dataset(
        df,
        horizon=horizon,
        min_history_required=14,
    )

    assert len(X) == len(Y) == len(cutoff_dates)
    assert list(X.columns) == FEATURE_NAMES
    assert Y.shape[1] == horizon

    series = df["revenue"].reset_index(drop=True)
    date_series = pd.to_datetime(df["date"]).reset_index(drop=True)

    feats = FeatureEngineer.extract_features_at_cutoff(series, date_series, cutoff_idx=15)
    assert feats["lag_1"] == float(series.iloc[15])
    assert feats["lag_2"] == float(series.iloc[14])
    assert feats["lag_7"] == float(series.iloc[9])
    assert feats["lag_14"] == float(series.iloc[2])
    expected_mean = float(series.iloc[9:16].mean())
    assert abs(feats["rolling_mean_7"] - expected_mean) < 1e-4


def test_time_series_splitter_chronological_ordering() -> None:
    df = _create_synthetic_series(num_days=100)
    X, Y, cutoff_dates = FeatureEngineer.build_direct_forecasting_dataset(df, horizon=7)

    split = TimeSeriesDataSplitter.split(X, Y, cutoff_dates)

    assert len(split.dates_test) == 14
    assert len(split.dates_cal) == 14
    assert len(split.dates_val) == 14
    assert len(split.dates_train) == len(X) - 14 - 14 - 14 - 21
    assert split.dropped_boundary_origins == 21

    # Strict target-aware chronological ordering across all boundaries
    assert max(split.target_dates_train) < min(split.dates_val)
    assert max(split.target_dates_val) < min(split.dates_cal)
    assert max(split.target_dates_cal) < min(split.dates_test)


def test_baselines_and_ml_models_fit_predict() -> None:
    df = _create_synthetic_series(num_days=100)
    X, Y, cutoff_dates = FeatureEngineer.build_direct_forecasting_dataset(df, horizon=7)
    split = TimeSeriesDataSplitter.split(X, Y, cutoff_dates)

    naive = NaiveForecaster()
    p_naive = naive.predict(split.X_test, horizon=7)
    assert p_naive.shape == (14, 7)

    seasonal = SeasonalNaiveForecaster()
    p_seasonal = seasonal.predict(split.X_test, horizon=7)
    assert p_seasonal.shape == (14, 7)

    ma = MovingAverageForecaster()
    p_ma = ma.predict(split.X_test, horizon=7)
    assert p_ma.shape == (14, 7)

    ridge = DirectRidgeForecaster(alpha=1.0, horizon=7)
    ridge.fit(split.X_train, split.Y_train)
    p_ridge = ridge.predict(split.X_test)
    assert p_ridge.shape == (14, 7)
    assert np.all(p_ridge >= 0)

    hgb = DirectHistGradientBoostingForecaster(max_iter=20, min_samples_leaf=2, horizon=7)
    hgb.fit(split.X_train, split.Y_train)
    p_hgb = hgb.predict(split.X_test)
    assert p_hgb.shape == (14, 7)
    assert np.all(p_hgb >= 0)

    candidates = {
        "naive": ("Naive", naive),
        "ridge": ("Ridge", ridge),
    }
    comp_table, champ, metrics_map = compare_models(
        candidates, split.X_test, split.Y_test, split.dates_test
    )
    assert len(comp_table) == 2
    assert champ in candidates
    assert metrics_map[champ].mae > 0


def test_artifact_manager_save_load_and_checksum_tamper_detection(tmp_path: Path) -> None:
    mgr = ModelArtifactManager(models_dir=tmp_path / "models")
    ridge = DirectRidgeForecaster(alpha=1.0, horizon=7)
    df = _create_synthetic_series(num_days=45)
    X, Y, _ = FeatureEngineer.build_direct_forecasting_dataset(df, horizon=7)
    ridge.fit(X, Y)

    dummy_metrics = compute_metrics(
        Y.to_numpy(),
        ridge.predict(X),
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 10),
    )

    metadata = ModelMetadata(
        model_id="test_model_001",
        model_type=ModelType.RIDGE,
        display_name="Test Ridge Model",
        version="2.0.0",
        trained_at=pd.Timestamp.now(tz="UTC"),
        dataset_name="synthetic.csv",
        dataset_checksum="dummy_checksum_123",
        data_classification="DEMO_SYNTHETIC_DATA",
        total_days=45,
        train_days=30,
        val_days=7,
        test_days=8,
        forecast_horizon=7,
        features_list=list(X.columns),
        metrics=dummy_metrics,
        artifact_filename="test_model_001.joblib",
        artifact_checksum="",
        status=ModelStatus.RELEASED,
        is_demo=True,
    )

    art_path = mgr.save_artifact(ridge, metadata)
    assert art_path.exists()

    loaded_obj, loaded_meta = mgr.load_artifact("test_model_001")
    assert loaded_meta.model_id == "test_model_001"
    assert loaded_obj.is_fitted is True

    active = mgr.get_active_model()
    assert active is not None
    assert active[1].model_id == "test_model_001"

    with art_path.open("ab") as f:
        f.write(b"corrupted_bytes")

    with pytest.raises(ValueError, match="Artifact checksum mismatch"):
        mgr.load_artifact("test_model_001")


def test_forecast_generator_output_structure() -> None:
    df = _create_synthetic_series(num_days=45)
    X, Y, _ = FeatureEngineer.build_direct_forecasting_dataset(df, horizon=7)
    ridge = DirectRidgeForecaster(alpha=1.0, horizon=7).fit(X, Y)

    m = compute_metrics(
        Y.to_numpy(),
        ridge.predict(X),
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 10),
    )
    meta = ModelMetadata(
        model_id="test_fc_model",
        model_type=ModelType.RIDGE,
        display_name="Ridge Forecaster",
        trained_at=pd.Timestamp.now(tz="UTC"),
        dataset_name="test.csv",
        dataset_checksum="abc",
        total_days=45,
        train_days=30,
        val_days=7,
        test_days=8,
        features_list=list(X.columns),
        metrics=m,
        artifact_filename="test_fc_model.joblib",
        artifact_checksum="abc",
    )

    # Without calibration => interval_status is UNAVAILABLE and bounds are None
    fc_uncal = ForecastGenerator.generate(ridge, meta, df, horizon=7, confidence_level=0.80)
    assert fc_uncal.interval_status == IntervalStatus.UNAVAILABLE
    assert all(p.lower_bound is None and p.upper_bound is None and p.confidence_level is None for p in fc_uncal.predictions)

    # With calibration => interval_status is CALIBRATED and bounds are valid
    fc_cal = ForecastGenerator.generate(
        ridge,
        meta,
        df,
        horizon=7,
        confidence_level=0.80,
        half_widths=[50_000.0] * 7,
        interval_status=IntervalStatus.CALIBRATED,
        interval_method=CALIBRATION_METHOD,
    )
    assert fc_cal.interval_status == IntervalStatus.CALIBRATED
    assert fc_cal.forecast_horizon == 7
    assert len(fc_cal.predictions) == 7
    assert fc_cal.total_forecast_revenue == sum(p.predicted_revenue for p in fc_cal.predictions)
    for p in fc_cal.predictions:
        assert p.lower_bound is not None and p.upper_bound is not None and p.confidence_level == 0.80
        assert 0 <= p.lower_bound <= p.predicted_revenue <= p.upper_bound


def test_fastapi_forecast_endpoints(forecast_client: TestClient) -> None:
    client = forecast_client

    res_status = client.get("/api/v1/forecast/status")
    assert res_status.status_code == 200
    st_data = res_status.json()
    assert st_data["forecast_horizon"] == 7
    assert "data_classification" in st_data

    res_latest = client.get("/api/v1/forecast/latest")
    assert res_latest.status_code == 200
    fc_data = res_latest.json()
    assert "predictions" in fc_data
    assert len(fc_data["predictions"]) == 7
    assert fc_data["total_forecast_revenue"] > 0
    assert fc_data["interval_status"] == "CALIBRATED"
    assert "historical_context" in fc_data

    res_models = client.get("/api/v1/forecast/models")
    assert res_models.status_code == 200
    models_list = res_models.json()
    assert len(models_list) >= 3
    champions = [m for m in models_list if m["is_champion"]]
    assert len(champions) == 1

    res_eval = client.get("/api/v1/forecast/evaluation")
    assert res_eval.status_code == 200
    eval_data = res_eval.json()
    assert len(eval_data["step_metrics"]) == 7
    assert "residual_analysis" in eval_data
    assert eval_data["interval_calibration"]["status"] == "CALIBRATED"
    assert len(eval_data["limitations"]) > 0


def test_forecast_repository_handles_not_trained(tmp_path: Path) -> None:
    empty_dir = tmp_path / "empty_models"
    empty_dir.mkdir(parents=True, exist_ok=True)
    repo = ForecastRepository(models_dir=empty_dir)

    status = repo.get_status()
    assert status.status == "NOT_TRAINED"
    assert status.model_status == ModelStatus.NOT_TRAINED

    with pytest.raises(HTTPException) as error:
        repo.get_latest_forecast()
    assert error.value.status_code == 404
