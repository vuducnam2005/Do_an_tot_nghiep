"""FORECAST-19 regressions: all sources, models and calendar packs are test-owned."""
from __future__ import annotations

from datetime import date, timedelta
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.errors import DataSourceUnavailableError, ForecastSourceMismatchError
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import compute_file_sha256
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.ml.dataset import ForecastingDatasetBuilder
from app.ml.repository import ForecastRepository
from app.ml.schemas import DataReadinessStatus
from app.ml.source import pin_active_snapshot, snapshot_identity, verify_calendar_pack
from app.ml.training import run_training_pipeline
from app.modules.analytics.repository import resolve_analytics_repository
from app.modules.recommendations.service import build_recommendations_overview


def _rehash_pack(pack: Path) -> None:
    manifest = json.loads((pack / "manifest.json").read_text(encoding="utf-8"))
    manifest["checksums"] = {
        name: {"sha256": compute_file_sha256(pack / name), "size_bytes": (pack / name).stat().st_size}
        for name in ("sales_valid_batch_a.csv", "sales_valid_batch_b.csv", "expected_results.json", "generate_dataset.py")
    }
    (pack / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (pack / "SHA256SUMS.txt").write_text("\n".join(f"{compute_file_sha256(pack / n)}  {n}" for n in [*manifest["checksums"], "manifest.json"]), encoding="utf-8")


@pytest.fixture
def refresh_source(tmp_path):
    settings = Settings(
        analytics_source_mode="gold", lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "metadata", quality_dir=tmp_path / "quality",
        forecast_models_dir=tmp_path / "models", sales_worker_enabled=False,
    )
    pack = tmp_path / "pack"
    pack.mkdir()
    start = date(2026, 1, 1)
    end = start + timedelta(days=99)
    header = "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency\n"
    rows = [f"O{i},{start+timedelta(days=i)},P1,Product,Category,1,{100+i%7},POS,VND\n" for i in range(100) if i != 10]
    (pack / "sales_valid_batch_a.csv").write_text(header + "".join(rows[:50]), encoding="utf-8")
    (pack / "sales_valid_batch_b.csv").write_text(header + "".join(rows[50:]), encoding="utf-8")
    source = tmp_path / "all.csv"
    source.write_text(header + "".join(rows), encoding="utf-8")
    paths = PipelinePaths.from_settings(settings)
    bronze = ingest_csv_to_bronze(source_path=source, paths=paths)
    silver = transform_bronze_to_silver(bronze=bronze, paths=paths, max_rejection_rate=0)
    build_and_publish_gold(bronze=bronze, silver=silver, paths=paths, source_namespace="default_retail", source_origin="postgresql_sales", snapshot_id="fixture_snapshot", snapshot_version=1)
    (pack / "generate_dataset.py").write_text("# TEST-OWNED synthetic fixture observation calendar\n", encoding="utf-8")
    (pack / "expected_results.json").write_text(json.dumps({"sales_date_range": {
        "fixture_start": str(start), "fixture_end": str(end), "missing_day_count": 1,
        "days_without_a_or_b_orders": [str(start+timedelta(days=10))],
    }}), encoding="utf-8")
    (pack / "manifest.json").write_text(json.dumps({"data_classification": "DEMO_SYNTHETIC_DATA", "date_range": {"start": str(start), "end": str(end)}}), encoding="utf-8")
    _rehash_pack(pack)
    snapshot = pin_active_snapshot(settings)
    return settings, snapshot, pack


def _train(source):
    settings, snapshot, pack = source
    return run_training_pipeline(
        snapshot.daily_parquet, models_dir=settings.forecast_models_dir,
        source_snapshot=snapshot, calendar_evidence=verify_calendar_pack(snapshot, pack),
        missing_day_policy="explicit_zero_fill", settings=settings,
    )


def test_verified_calendar_train_readiness_and_atomic_cache_refresh(refresh_source):
    settings, snapshot, pack = refresh_source
    raw_hash = compute_file_sha256(snapshot.daily_parquet)
    proof = verify_calendar_pack(snapshot, pack)
    with pytest.raises(ValueError, match="ngày thiếu"):
        ForecastingDatasetBuilder.load_from_parquet_with_report(snapshot.daily_parquet, pinned_snapshot=snapshot)
    df, report = ForecastingDatasetBuilder.load_from_parquet_with_report(snapshot.daily_parquet, pinned_snapshot=snapshot, missing_day_policy="explicit_zero_fill", calendar_evidence=proof)
    assert len(df) == 100 and report.missing_days_count == 1
    assert ForecastingDatasetBuilder.evaluate_readiness(df)[0] == DataReadinessStatus.READY
    repo = ForecastRepository(settings=settings)
    first = _train(refresh_source)
    assert repo.get_status().data_readiness == DataReadinessStatus.READY
    assert repo.get_latest_forecast().model_id == first["model_id"]
    metadata = repo._active_metadata()
    assert metadata.dataset_checksum == raw_hash != metadata.source_identity["data_fingerprint"]
    assert metadata.calendar_evidence == proof
    second = _train(refresh_source)
    assert second["model_id"] != first["model_id"]
    assert repo.get_latest_forecast().model_id == second["model_id"]
    assert repo.get_evaluation_detail().model_id == second["model_id"]
    assert (settings.forecast_models_dir / "runs" / first["model_id"]).is_dir()
    assert compute_file_sha256(snapshot.daily_parquet) == raw_hash


@pytest.mark.parametrize("mutation", ["checksum", "transactions", "calendar", "range"])
def test_calendar_pack_requires_exact_evidence(refresh_source, mutation):
    _, snapshot, pack = refresh_source
    if mutation in {"checksum", "transactions"}:
        file = pack / "sales_valid_batch_a.csv"
        file.write_text(file.read_text(encoding="utf-8").replace(",100,POS", ",101,POS", 1), encoding="utf-8")
    elif mutation == "calendar":
        file = pack / "expected_results.json"
        d = json.loads(file.read_text(encoding="utf-8")); d["sales_date_range"]["days_without_a_or_b_orders"] = []
        file.write_text(json.dumps(d), encoding="utf-8")
    else:
        file = pack / "manifest.json"
        d = json.loads(file.read_text(encoding="utf-8")); d["date_range"]["start"] = "2025-12-31"
        file.write_text(json.dumps(d), encoding="utf-8")
    if mutation != "checksum":
        _rehash_pack(pack)
    with pytest.raises(ValueError):
        verify_calendar_pack(snapshot, pack)


@pytest.mark.parametrize("field,value", [("source_namespace", "another"), ("data_fingerprint", "0"*64), ("currency", "USD"), ("data_classification", "REAL_DATA")])
def test_zero_fill_proof_is_scoped_to_snapshot(refresh_source, field, value):
    _, snapshot, pack = refresh_source
    proof = verify_calendar_pack(snapshot, pack)
    proof["source_identity"][field] = value
    with pytest.raises(ValueError, match="does not authorize"):
        ForecastingDatasetBuilder.load_from_parquet_with_report(snapshot.daily_parquet, pinned_snapshot=snapshot, missing_day_policy="explicit_zero_fill", calendar_evidence=proof)


def test_unconfirmed_days_do_not_publish_or_report_ready(refresh_source):
    settings, snapshot, _ = refresh_source
    repo = ForecastRepository(settings=settings)
    status = repo.get_status()
    assert status.data_readiness == DataReadinessStatus.NOT_READY
    assert status.observed_data_days == 99 and status.missing_days_count == 1
    with pytest.raises(ValueError):
        run_training_pipeline(snapshot.daily_parquet, models_dir=settings.forecast_models_dir, source_snapshot=snapshot, settings=settings)
    assert not (settings.forecast_models_dir / "active_model.json").exists()
    with pytest.raises(ValueError, match="requires verified"):
        run_training_pipeline(snapshot.daily_parquet, missing_day_policy="explicit_zero_fill")


def test_source_change_during_training_preserves_previous_pointer(refresh_source, monkeypatch):
    settings, _, _ = refresh_source
    _train(refresh_source)
    pointer = settings.forecast_models_dir / "active_model.json"
    old = pointer.read_bytes()
    from app.ml import training
    original = training.calibrate_prediction_intervals
    def change_source(*args, **kwargs):
        result = original(*args, **kwargs)
        path = PipelinePaths.from_settings(settings).published_gold_manifest_path
        d = json.loads(path.read_text(encoding="utf-8")); d.update(snapshot_id="changed_snapshot", data_fingerprint="changed_sales")
        path.write_text(json.dumps(d), encoding="utf-8")
        return result
    monkeypatch.setattr(training, "calibrate_prediction_intervals", change_source)
    with pytest.raises(ValueError, match="changed during training"):
        _train(refresh_source)
    assert pointer.read_bytes() == old
    repo = ForecastRepository(settings=settings)
    assert repo.get_status().status == "SOURCE_MISMATCH"
    for read in (repo.get_latest_forecast, repo.get_evaluation_detail):
        with pytest.raises(ForecastSourceMismatchError):
            read()


def test_republishing_the_same_sales_keeps_the_forecast(refresh_source, tmp_path):
    """A publish that only adds returns gives new snapshot ids; the sales the model learned from did not change."""
    settings, before, _ = refresh_source
    _train(refresh_source)
    trained_on = snapshot_identity(before)
    paths = PipelinePaths.from_settings(settings)
    source = tmp_path / "all.csv"

    def publish(version):
        bronze = ingest_csv_to_bronze(source_path=source, paths=paths)
        silver = transform_bronze_to_silver(bronze=bronze, paths=paths, max_rejection_rate=0)
        build_and_publish_gold(bronze=bronze, silver=silver, paths=paths, source_namespace="default_retail", source_origin="postgresql_sales", snapshot_id=f"republished_{version}", snapshot_version=version)

    publish(2)
    now = snapshot_identity(pin_active_snapshot(settings))
    assert now["snapshot_id"] != trained_on["snapshot_id"]
    assert now["data_fingerprint"] == trained_on["data_fingerprint"]
    repo = ForecastRepository(settings=settings)
    status = repo.get_status()
    assert (status.status, status.data_readiness) == ("READY", DataReadinessStatus.READY)
    assert repo.get_latest_forecast().model_id == repo.get_evaluation_detail().model_id
    overview = build_recommendations_overview(resolve_analytics_repository(settings), settings=settings)
    assert overview.forecast_context.status == "READY"

    # One more sale is different sales data: the old forecast must stop being served.
    with source.open("a", encoding="utf-8") as fh:
        fh.write(f"O-new,{date(2026, 4, 10)},P1,Product,Category,1,100,POS,VND\n")
    publish(3)
    assert ForecastRepository(settings=settings).get_status().status == "SOURCE_MISMATCH"


def test_failed_activation_keeps_old_pointer(refresh_source, monkeypatch):
    settings, _, _ = refresh_source
    _train(refresh_source)
    pointer = settings.forecast_models_dir / "active_model.json"
    old = pointer.read_bytes()
    from app.ml import artifacts
    original = artifacts._atomic_write_text
    def fail_write(path, content):
        if path == pointer:
            raise OSError("test-owned disk failure")
        return original(path, content)
    monkeypatch.setattr(artifacts, "_atomic_write_text", fail_write)
    with pytest.raises(OSError, match="disk failure"):
        _train(refresh_source)
    assert pointer.read_bytes() == old
    assert ForecastRepository(settings=settings).get_status().status == "READY"


def test_source_change_at_activation_rolls_back_pointer(refresh_source, monkeypatch):
    settings, _, _ = refresh_source
    _train(refresh_source)
    pointer = settings.forecast_models_dir / "active_model.json"
    old = pointer.read_bytes()
    from app.ml import artifacts
    original = artifacts._atomic_write_text
    changed = False
    def change_after_swap(path, content):
        nonlocal changed
        original(path, content)
        if path == pointer and not changed:
            changed = True
            manifest = PipelinePaths.from_settings(settings).published_gold_manifest_path
            d = json.loads(manifest.read_text(encoding="utf-8")); d["snapshot_id"] = "changed_at_activation"
            manifest.write_text(json.dumps(d), encoding="utf-8")
    monkeypatch.setattr(artifacts, "_atomic_write_text", change_after_swap)
    with pytest.raises(ValueError, match="changed during training"):
        _train(refresh_source)
    assert pointer.read_bytes() == old


@pytest.mark.parametrize("filename", ["latest_forecast.json", "latest_evaluation.json", "calendar_evidence.json", "training_daily.csv", "artifact", "metadata"])
def test_all_run_files_are_integrity_checked(refresh_source, filename):
    settings, _, _ = refresh_source
    result = _train(refresh_source)
    root = settings.forecast_models_dir / "runs" / result["model_id"]
    filename = f"{result['model_id']}.joblib" if filename == "artifact" else f"{result['model_id']}_metadata.json" if filename == "metadata" else filename
    with (root / filename).open("ab") as f:
        f.write(b"corruption")
    repo = ForecastRepository(settings=settings)
    for read in (repo.get_status, repo.get_latest_forecast, repo.get_evaluation_detail):
        with pytest.raises(DataSourceUnavailableError):
            read()


def test_decision_scope_and_snapshot_consistency(refresh_source):
    settings, snapshot, _ = refresh_source
    _train(refresh_source)
    overview = build_recommendations_overview(resolve_analytics_repository(settings), settings=settings)
    assert overview.forecast_context.status == "READY"
    assert overview.forecast_context.source_fingerprint == snapshot_identity(snapshot)["data_fingerprint"]
    for filters in ({"category": "Category"}, {"q": "P1"}, {"as_of_date": date(2026, 3, 15)}):
        result = build_recommendations_overview(resolve_analytics_repository(settings), settings=settings, **filters)
        assert result.forecast_context.status == "UNAVAILABLE"
        assert result.forecast_context.total_forecast_revenue is None
    repo = resolve_analytics_repository(settings)
    repo.get_business_analytics()
    path = PipelinePaths.from_settings(settings).published_gold_manifest_path
    d = json.loads(path.read_text(encoding="utf-8")); d.update(snapshot_id="changed", data_fingerprint="changed_sales")
    path.write_text(json.dumps(d), encoding="utf-8")
    assert build_recommendations_overview(repo, settings=settings).forecast_context.status == "SOURCE_MISMATCH"


def test_assistant_receives_only_matching_overall_forecast(refresh_source, auth_user_override):
    from app.main import app
    from app.ai.router import get_ai_provider
    from tests.ai.test_ai_insights import _FakeAiProvider
    settings, _, _ = refresh_source
    result = _train(refresh_source)
    provider = _FakeAiProvider(reply="Tổng doanh thu dự kiến cần đối chiếu với hoạt động bán hàng.")
    old = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_ai_provider] = lambda: provider
    try:
        with TestClient(app) as client:
            response = client.post("/api/v1/ai/insights", json={"question": "Tổng doanh thu sắp tới thế nào?"})
            assert response.status_code == 200
            summary = response.json()["grounded_metrics"]["forecast_summary"]
            assert summary["status"] == "READY" and summary["scope"] == "overall_revenue"
            assert summary["total_forecast_revenue"] == result["forecast_total"]
            assert str(settings.lakehouse_dir) not in provider.last_user_prompt
            assert '"order_id"' not in provider.last_user_prompt
            assert '"DEMO_SYNTHETIC_DATA"' in provider.last_user_prompt
            for filters in ({"category": "Category"}, {"start_date": "2026-03-01"}):
                response = client.post("/api/v1/ai/insights", json={"question": "Doanh thu trong kỳ?", **filters})
                assert response.status_code == 200
                assert response.json()["grounded_metrics"]["forecast_summary"] is None
            path = PipelinePaths.from_settings(settings).published_gold_manifest_path
            d = json.loads(path.read_text(encoding="utf-8")); d.update(snapshot_id="changed", data_fingerprint="changed_sales")
            path.write_text(json.dumps(d), encoding="utf-8")
            response = client.post("/api/v1/ai/insights", json={"question": "Doanh thu sắp tới?"})
            assert response.status_code == 200
            assert response.json()["grounded_metrics"]["forecast_summary"]["status"] == "SOURCE_MISMATCH"
            assert response.json()["grounded_metrics"]["forecast_summary"]["total_forecast_revenue"] is None
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(old)
