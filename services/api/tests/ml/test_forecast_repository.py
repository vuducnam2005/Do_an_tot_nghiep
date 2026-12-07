from __future__ import annotations

import hashlib
import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.ml.repository import ForecastRepository
from app.ml.schemas import ForecastPoint
from app.modules.auth.schemas import AuthUserPublic


def test_cached_forecast_and_evaluation_use_active_model(forecast_client: TestClient) -> None:
    forecast = forecast_client.get("/api/v1/forecast/latest")
    assert forecast.status_code == 200
    assert forecast.json()["total_forecast_revenue"] == 700
    assert forecast_client.get("/api/v1/forecast/evaluation").json()["model_id"] == "fixture_naive"


@pytest.mark.parametrize("path", ["latest", "evaluation", "models"])
def test_orphaned_cache_is_not_served(forecast_repo: ForecastRepository, forecast_client: TestClient, path: str) -> None:
    (forecast_repo.models_dir / "active_model.json").unlink()
    response = forecast_client.get(f"/api/v1/forecast/{path}")
    assert response.status_code == 404
    assert response.json()["error_code"] == "HTTP_ERROR"


@pytest.mark.parametrize("payload", ["{invalid-json", '{"model_id":"PRIVATE_SENTINEL"}'])
def test_invalid_evaluation_does_not_echo_input(forecast_repo: ForecastRepository, forecast_client: TestClient, payload: str) -> None:
    (forecast_repo.models_dir / "latest_evaluation.json").write_text(payload, encoding="utf-8")
    response = forecast_client.get("/api/v1/forecast/evaluation")
    assert response.status_code == 500
    assert response.json()["error_code"] == "HTTP_ERROR"
    assert "PRIVATE_SENTINEL" not in response.text
    assert "Field required" not in response.text
    assert str(forecast_repo.models_dir) not in response.text


@pytest.mark.parametrize("filename,path", [("latest_forecast.json", "latest"), ("latest_evaluation.json", "evaluation")])
def test_cache_from_another_model_is_unavailable(forecast_repo: ForecastRepository, forecast_client: TestClient, filename: str, path: str) -> None:
    file = forecast_repo.models_dir / filename
    payload = json.loads(file.read_text(encoding="utf-8"))
    payload["model_id"] = "older_model"
    file.write_text(json.dumps(payload), encoding="utf-8")
    assert forecast_client.get(f"/api/v1/forecast/{path}").status_code == 503


def test_uncached_forecast_does_not_choose_an_unrelated_source(forecast_repo: ForecastRepository, forecast_client: TestClient) -> None:
    (forecast_repo.models_dir / "latest_forecast.json").unlink()
    response = forecast_client.get("/api/v1/forecast/latest")
    assert response.status_code == 503
    assert response.json()["error_code"] == "DATA_SOURCE_UNAVAILABLE"


@pytest.mark.parametrize("path", ["status", "latest", "evaluation", "models"])
def test_corrupt_artifact_rejects_all_cached_results(forecast_repo: ForecastRepository, forecast_client: TestClient, path: str) -> None:
    with (forecast_repo.models_dir / "fixture_naive.joblib").open("ab") as file:
        file.write(b"corrupt")
    response = forecast_client.get(f"/api/v1/forecast/{path}")
    assert response.status_code == 503
    assert "checksum" not in response.text.lower()
    assert str(forecast_repo.models_dir) not in response.text


def test_readiness_describes_configured_source(forecast_client: TestClient) -> None:
    response = forecast_client.get("/api/v1/forecast/status")
    assert response.status_code == 200
    assert response.json()["data_readiness"] == "INSUFFICIENT_DATA"


@pytest.mark.parametrize("pointer", ["[]", '{"active_model_id":"../outside"}', '{"active_model_id":123}'])
def test_invalid_pointer_is_unavailable(forecast_repo: ForecastRepository, forecast_client: TestClient, pointer: str) -> None:
    (forecast_repo.models_dir / "active_model.json").write_text(pointer, encoding="utf-8")
    assert forecast_client.get("/api/v1/forecast/latest").status_code == 503


@pytest.mark.parametrize("field,value", [
    ("forecast_horizon", 6), ("data_classification", "REAL_DATA"), ("is_demo", False),
    ("total_forecast_revenue", 701), ("forecast_start_date", "2026-01-03"),
])
def test_inconsistent_forecast_is_unavailable(forecast_repo: ForecastRepository, forecast_client: TestClient, field: str, value: object) -> None:
    file = forecast_repo.models_dir / "latest_forecast.json"
    payload = json.loads(file.read_text(encoding="utf-8"))
    payload[field] = value
    file.write_text(json.dumps(payload), encoding="utf-8")
    assert forecast_client.get("/api/v1/forecast/latest").status_code == 503


def test_missing_evaluation_returns_safe_not_found(forecast_repo: ForecastRepository, forecast_client: TestClient) -> None:
    (forecast_repo.models_dir / "latest_evaluation.json").unlink()
    response = forecast_client.get("/api/v1/forecast/evaluation")
    assert response.status_code == 404
    assert response.json()["error_code"] == "HTTP_ERROR"


def test_missing_source_reports_not_ready_without_losing_active_model(forecast_repo: ForecastRepository, forecast_client: TestClient) -> None:
    forecast_repo.settings.data_source_path.unlink()
    response = forecast_client.get("/api/v1/forecast/status")
    assert response.status_code == 200
    assert response.json()["data_readiness"] == "NOT_READY"
    assert response.json()["active_model_id"] == "fixture_naive"


@pytest.mark.parametrize("path", ["latest", "evaluation", "models"])
def test_empty_default_model_directory_returns_not_found(
    path: str,
    auth_user_override: AuthUserPublic,
) -> None:
    del auth_user_override
    with TestClient(app) as client:
        response = client.get(f"/api/v1/forecast/{path}")
    assert response.status_code == 404
    assert response.json()["error_code"] == "HTTP_ERROR"


def test_legacy_cache_returns_legacy_unverified_without_rewriting_disk(
    forecast_repo: ForecastRepository,
    forecast_client: TestClient,
) -> None:
    meta_file = forecast_repo.models_dir / "fixture_naive_metadata.json"
    meta_payload = json.loads(meta_file.read_text(encoding="utf-8"))
    meta_payload.pop("protocol_version", None)
    meta_file.write_text(json.dumps(meta_payload), encoding="utf-8")

    fc_file = forecast_repo.models_dir / "latest_forecast.json"
    fc_payload = json.loads(fc_file.read_text(encoding="utf-8"))
    fc_payload.pop("interval_status", None)
    fc_payload.pop("interval_method", None)
    fc_payload["metrics_summary"].pop("protocol_version", None)
    fc_file.write_text(json.dumps(fc_payload), encoding="utf-8")
    disk_hash_before = hashlib.sha256(fc_file.read_bytes()).hexdigest()

    res = forecast_client.get("/api/v1/forecast/latest")
    assert res.status_code == 200
    data = res.json()
    assert data["interval_status"] == "LEGACY_UNVERIFIED"
    assert data["interval_method"] is None
    assert all(
        p["lower_bound"] is None and p["upper_bound"] is None and p["confidence_level"] is None
        for p in data["predictions"]
    )
    assert hashlib.sha256(fc_file.read_bytes()).hexdigest() == disk_hash_before


def test_inconsistent_interval_status_vs_bounds_rejected(
    forecast_repo: ForecastRepository,
    forecast_client: TestClient,
) -> None:
    fc_file = forecast_repo.models_dir / "latest_forecast.json"
    payload = json.loads(fc_file.read_text(encoding="utf-8"))
    payload["interval_status"] = "CALIBRATED"
    payload["predictions"][0]["lower_bound"] = None
    payload["predictions"][0]["upper_bound"] = None
    payload["predictions"][0]["confidence_level"] = None
    fc_file.write_text(json.dumps(payload), encoding="utf-8")
    assert forecast_client.get("/api/v1/forecast/latest").status_code == 503


def test_forecast_point_rejects_partial_or_inverted_bounds() -> None:
    with pytest.raises(ValidationError):
        ForecastPoint(
            step=1,
            date="2026-01-02",
            predicted_revenue=100,
            lower_bound=90,
            upper_bound=None,
            confidence_level=0.80,
        )
    with pytest.raises(ValidationError):
        ForecastPoint(
            step=1,
            date="2026-01-02",
            predicted_revenue=100,
            lower_bound=120,
            upper_bound=130,
            confidence_level=0.80,
        )
    with pytest.raises(ValidationError):
        ForecastPoint(
            step=1,
            date="2026-01-02",
            predicted_revenue=100,
            lower_bound=90,
            upper_bound=110,
            confidence_level=1.0,
        )
