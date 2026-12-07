"""Read-only diagnostics for the orchestration audit; findings are not passing tests.

Run from any directory with services/api/.venv/Scripts/python.exe and this file's
absolute path. All mutable fixtures stay in TemporaryDirectory. No training,
network call, real model write, or source edit is performed.
"""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "services" / "api"))

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app
from app.ml.baselines import SeasonalNaiveForecaster
from app.ml.dataset import ForecastingDatasetBuilder
from app.ml.evaluation import compute_metrics
from app.ml.features import FeatureEngineer
from app.ml.repository import ForecastRepository
from app.ml.router import get_forecast_repository
from app.ml.split import TimeSeriesDataSplitter


def run() -> dict[str, object]:
    result: dict[str, object] = {}
    frame = pd.DataFrame({
        "date": [date(2026, 1, 1) + timedelta(days=i) for i in range(120)],
        "revenue": np.arange(120) ** 2,
    })
    features, targets, dates = FeatureEngineer.build_direct_forecasting_dataset(frame)
    assert len(features) == len(targets) == len(dates)
    split = TimeSeriesDataSplitter.split(features, targets, dates)
    result["target_overlap"] = {
        "last_train_origin": str(split.dates_train[-1].date()),
        "last_train_target": str((split.dates_train[-1] + timedelta(days=7)).date()),
        "first_validation_origin": str(split.dates_val[0].date()),
        "last_validation_target": str((split.dates_val[-1] + timedelta(days=7)).date()),
        "first_test_origin": str(split.dates_test[0].date()),
    }
    cutoff_features = pd.DataFrame([FeatureEngineer.extract_features_at_cutoff(
        frame.revenue, pd.to_datetime(frame.date), 13,
    )])
    result["seasonal_naive"] = {
        "observed": SeasonalNaiveForecaster().predict(cutoff_features)[0].tolist(),
        "expected": frame.revenue.iloc[7:14].tolist(),
    }
    short = frame.head(30)
    readiness, _, _ = ForecastingDatasetBuilder.evaluate_readiness(short)
    try:
        x, y, origins = FeatureEngineer.build_direct_forecasting_dataset(short)
        TimeSeriesDataSplitter.split(x, y, origins)
        split_failed = False
    except ValueError:
        split_failed = True
    result["readiness_30_days"] = {
        "status": readiness.value, "split_raises_value_error": split_failed,
    }
    metrics = compute_metrics(
        np.zeros((1, 7)), np.ones((1, 7)), date(2026, 1, 1), date(2026, 1, 7),
    )
    result["zero_actual_nonzero_predictions"] = {"mae": metrics.mae, "wape": metrics.wape}
    with tempfile.TemporaryDirectory(prefix="retail-orchestration-probe-") as temp:
        folder = Path(temp)
        (folder / "latest_evaluation.json").write_text(
            json.dumps({"model_id": "AUDIT_PRIVATE_PATH_MARKER"}), encoding="utf-8",
        )
        repository = ForecastRepository(models_dir=folder, settings=Settings())
        previous = app.dependency_overrides.copy()
        app.dependency_overrides[get_forecast_repository] = lambda: repository
        try:
            response = TestClient(app, raise_server_exceptions=False).get("/api/v1/forecast/evaluation")
            result["malformed_evaluation"] = {
                "status_code": response.status_code,
                "echoes_validation_input": "AUDIT_PRIVATE_PATH_MARKER" in response.text,
            }
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(previous)
        # Exercise uncached path without loading a real joblib artifact.
        repository.artifact_mgr.get_active_model = lambda: (object(), object())
        try:
            repository.get_latest_forecast()
        except Exception as error:
            result["uncached_forecast_exception_type"] = type(error).__name__
    return result


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=True, indent=2))
