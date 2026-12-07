from __future__ import annotations

import json
from pathlib import Path
import shutil

import pytest

from app.core.config import DEFAULT_DATA_PATH, Settings
from app.core.errors import ForecastSourceMismatchError, GoldDatasetNotReadyError
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import (
    load_active_gold_snapshot,
    resolve_safe_lakehouse_path,
)
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.schemas import LineageRecord
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.ml.repository import ForecastRepository
from app.ml.schemas import ModelStatus
from app.modules.analytics.repository import (
    GoldDuckDbAnalyticsRepository,
    resolve_analytics_repository,
)


def _write_sales_csv(path: Path, rows: list[str]) -> Path:
    header = "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency\n"
    path.write_text(header + "\n".join(rows) + "\n", encoding="utf-8")
    return path


def _make_settings(tmp_path: Path, **overrides: object) -> Settings:
    return Settings(
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "metadata",
        quality_dir=tmp_path / "quality",
        analytics_source_mode="gold",
        **overrides,  # type: ignore[arg-type]
    )


def test_versioned_gold_snapshot_atomic_manifest_and_failed_guard(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    paths = PipelinePaths.from_settings(settings)

    csv_v1 = _write_sales_csv(
        tmp_path / "v1.csv",
        [
            "O-1,2026-11-10,P-1,Cà phê đen,Đồ uống,2,30000,POS,VND",
            "O-2,2026-11-11,P-2,Bánh mì,Bánh ngọt,1,25000,Online,VND",
        ],
    )
    bronze1 = ingest_csv_to_bronze(source_path=csv_v1, paths=paths, force_new_batch=True)
    silver1 = transform_bronze_to_silver(bronze=bronze1, paths=paths, max_rejection_rate=0.0)
    lineage1 = build_and_publish_gold(
        bronze=bronze1,
        silver=silver1,
        paths=paths,
        expected_totals=(85_000, 2, 3),
        source_namespace="operational_sales",
        snapshot_id="snap_v1",
        snapshot_version=1,
        source_origin="postgresql_sales",
    )

    assert lineage1.manifest_version == 2
    assert lineage1.gold_version_dir_relpath == f"gold/versions/{lineage1.gold_run_id}"
    published_ds = [ds for ds in lineage1.datasets if ds.status == "PUBLISHED"]
    assert len(published_ds) >= 4
    assert all(ds.sha256 for ds in published_ds)

    snap1 = load_active_gold_snapshot(paths, verify_checksums=True)
    assert snap1.manifest.gold_run_id == lineage1.gold_run_id
    assert snap1.version_dir == (paths.gold_versions_dir / lineage1.gold_run_id).resolve()
    assert snap1.summary_parquet.is_file()
    assert not (paths.gold_dir / "sales_summary.parquet").exists()

    # Attempt a failing Gold publication (expected_totals intentionally wrong) -> preserves snap1
    csv_v2 = _write_sales_csv(
        tmp_path / "v2.csv",
        ["O-3,2026-11-12,P-1,Cà phê đen,Đồ uống,3,30000,POS,VND"],
    )
    bronze2 = ingest_csv_to_bronze(source_path=csv_v2, paths=paths, force_new_batch=True)
    silver2 = transform_bronze_to_silver(bronze=bronze2, paths=paths, max_rejection_rate=0.0)
    with pytest.raises(ValueError, match="không khớp snapshot"):
        build_and_publish_gold(
            bronze=bronze2,
            silver=silver2,
            paths=paths,
            expected_totals=(999_999, 99, 99),
            source_namespace="operational_sales",
            snapshot_id="snap_v2_fail",
            snapshot_version=2,
            source_origin="postgresql_sales",
        )

    active_after_fail = load_active_gold_snapshot(paths, verify_checksums=True)
    assert active_after_fail.manifest.gold_run_id == lineage1.gold_run_id
    # Only the successful version directory remains in gold/versions
    version_dirs = [p.name for p in paths.gold_versions_dir.iterdir() if p.is_dir()]
    assert version_dirs == [lineage1.gold_run_id]


def test_legacy_v1_manifest_remains_readable_without_modifying_files(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[4]
    src_manifest = repo_root / "data" / "metadata" / "published_gold_manifest.json"
    legacy_gold_files = [repo_root / "data" / "lake" / "gold" / f"{name}.parquet" for name in (
        "daily_revenue", "product_performance", "category_performance", "sales_summary", "forecasting_dataset"
    )]

    settings = _make_settings(tmp_path)
    paths = PipelinePaths.from_settings(settings)
    paths.ensure_directories()

    if src_manifest.is_file() and json.loads(src_manifest.read_text(encoding="utf-8")).get("manifest_version", 1) == 1:
        legacy_manifest_data = json.loads(src_manifest.read_text(encoding="utf-8"))
        for ds in legacy_manifest_data["datasets"]:
            rel = ds.get("parquet_relpath")
            if not rel:
                continue
            src_file = repo_root / "data" / "lake" / rel
            if src_file.is_file():
                dst = paths.lakehouse_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_file, dst)

        silver_rel = legacy_manifest_data.get("silver_valid_parquet_relpath")
        if silver_rel and (repo_root / "data" / "lake" / silver_rel).is_file():
            dst_silver = paths.lakehouse_dir / silver_rel
            dst_silver.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(repo_root / "data" / "lake" / silver_rel, dst_silver)

        paths.published_gold_manifest_path.write_text(
            src_manifest.read_text(encoding="utf-8"),
            encoding="utf-8",
        )
    else:
        # Workspace data/ has been promoted to manifest_version=2 by live imports:
        # construct a genuine v1 flat gold layout in tmp_path from data/demo_sales.csv to test v1 compatibility.
        build_settings = _make_settings(tmp_path / "seed")
        build_paths = PipelinePaths.from_settings(build_settings)
        bronze = ingest_csv_to_bronze(source_path=DEFAULT_DATA_PATH, paths=build_paths, force_new_batch=True)
        silver = transform_bronze_to_silver(bronze=bronze, paths=build_paths, max_rejection_rate=0.0)
        lineage_v2 = build_and_publish_gold(bronze=bronze, silver=silver, paths=build_paths)

        v1_datasets: list[dict[str, object]] = []
        for ds in lineage_v2.datasets:
            if not ds.parquet_relpath:
                v1_datasets.append({
                    "dataset_name": ds.dataset_name,
                    "parquet_relpath": None,
                    "row_count": ds.row_count,
                    "schema_columns": ds.schema_columns,
                    "status": ds.status,
                })
                continue
            flat_rel = f"gold/{ds.dataset_name}.parquet"
            src_pq = build_paths.lakehouse_dir / ds.parquet_relpath
            dst_pq = paths.lakehouse_dir / flat_rel
            dst_pq.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_pq, dst_pq)
            v1_datasets.append({
                "dataset_name": ds.dataset_name,
                "parquet_relpath": flat_rel,
                "row_count": ds.row_count,
                "schema_columns": ds.schema_columns,
                "status": ds.status,
            })
        dst_silver = paths.lakehouse_dir / lineage_v2.silver_valid_parquet_relpath
        dst_silver.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(build_paths.lakehouse_dir / lineage_v2.silver_valid_parquet_relpath, dst_silver)

        v1_payload = {
            "gold_run_id": lineage_v2.gold_run_id,
            "silver_run_id": lineage_v2.silver_run_id,
            "bronze_batch_id": lineage_v2.bronze_batch_id,
            "silver_valid_parquet_relpath": lineage_v2.silver_valid_parquet_relpath,
            "silver_rejected_parquet_relpath": lineage_v2.silver_rejected_parquet_relpath,
            "source_name": "demo_sales.csv",
            "source_checksum_sha256": bronze.source_checksum_sha256,
            "data_classification": "DEMO_SYNTHETIC_DATA",
            "currency": "VND",
            "period_start": lineage_v2.period_start.isoformat(),
            "period_end": lineage_v2.period_end.isoformat(),
            "published_at": lineage_v2.published_at.isoformat(),
            "gold_checks_passed": True,
            "datasets": v1_datasets,
        }
        paths.published_gold_manifest_path.write_text(json.dumps(v1_payload), encoding="utf-8")

    before_bytes = paths.published_gold_manifest_path.read_bytes()

    snapshot = load_active_gold_snapshot(paths, verify_checksums=True)
    assert snapshot.manifest_version == 1
    assert snapshot.version_dir is None
    assert snapshot.summary_parquet.is_file()
    assert paths.published_gold_manifest_path.read_bytes() == before_bytes

    repo = resolve_analytics_repository(settings)
    assert isinstance(repo, GoldDuckDbAnalyticsRepository)
    summary = repo.get_summary()
    assert summary.total_orders > 0


def test_path_traversal_checksum_tamper_and_no_silent_csv_fallback(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    paths = PipelinePaths.from_settings(settings)
    paths.ensure_directories()

    for bad_rel in ("../secret.parquet", "gold/../../secret.parquet", "/etc/passwd", ""):
        with pytest.raises(GoldDatasetNotReadyError):
            resolve_safe_lakehouse_path(paths.lakehouse_dir, bad_rel)

    csv_v1 = _write_sales_csv(
        tmp_path / "v1.csv",
        ["O-1,2026-11-10,P-1,Cà phê,Đồ uống,1,30000,POS,VND"],
    )
    bronze = ingest_csv_to_bronze(source_path=csv_v1, paths=paths, force_new_batch=True)
    silver = transform_bronze_to_silver(bronze=bronze, paths=paths, max_rejection_rate=0.0)
    lineage = build_and_publish_gold(bronze=bronze, silver=silver, paths=paths)

    # Checksum mismatch raises GoldDatasetNotReadyError when verify_checksums=True
    manifest = LineageRecord.model_validate_json(
        paths.published_gold_manifest_path.read_text(encoding="utf-8")
    )
    manifest.datasets[0].sha256 = "0" * 64
    paths.published_gold_manifest_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    with pytest.raises(GoldDatasetNotReadyError):
        load_active_gold_snapshot(paths, verify_checksums=True)

    # Even in analytics_source_mode="auto" with DEFAULT_DATA_PATH, corrupt manifest MUST NOT silently fall back to CSV
    corrupt_settings = Settings(
        lakehouse_dir=paths.lakehouse_dir,
        metadata_dir=paths.metadata_dir,
        quality_dir=paths.quality_dir,
        data_source_path=DEFAULT_DATA_PATH,
        analytics_source_mode="auto",
    )
    paths.published_gold_manifest_path.write_text("{corrupt", encoding="utf-8")
    repo = resolve_analytics_repository(corrupt_settings)
    assert isinstance(repo, GoldDuckDbAnalyticsRepository)
    with pytest.raises(GoldDatasetNotReadyError):
        repo.get_summary()
    assert lineage.gold_run_id


def test_forecast_repository_reports_source_mismatch_for_operational_gold(
    tmp_path: Path,
    forecast_repo: ForecastRepository,
) -> None:
    models_before = {
        p.name: p.read_bytes()
        for p in forecast_repo.models_dir.iterdir()
        if p.is_file()
    }

    settings = Settings(
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "metadata",
        quality_dir=tmp_path / "quality",
        analytics_source_mode="gold",
        data_source_path=DEFAULT_DATA_PATH,
    )
    paths = PipelinePaths.from_settings(settings)
    csv_v1 = _write_sales_csv(
        tmp_path / "ops.csv",
        ["O-1,2026-11-10,P-1,Cà phê đen,Đồ uống,2,35000,POS,VND"],
    )
    bronze = ingest_csv_to_bronze(source_path=csv_v1, paths=paths, force_new_batch=True)
    silver = transform_bronze_to_silver(bronze=bronze, paths=paths, max_rejection_rate=0.0)
    build_and_publish_gold(
        bronze=bronze,
        silver=silver,
        paths=paths,
        source_namespace="operational_sales",
        snapshot_id="snap_ops",
        snapshot_version=1,
        source_origin="postgresql_sales",
    )

    isolated_forecast_repo = ForecastRepository(
        models_dir=forecast_repo.models_dir,
        settings=settings,
    )
    status_resp = isolated_forecast_repo.get_status()
    assert status_resp.status == "SOURCE_MISMATCH"
    assert status_resp.model_status == ModelStatus.NOT_TRAINED
    assert status_resp.training_data_days == 1

    with pytest.raises(ForecastSourceMismatchError) as exc_info:
        isolated_forecast_repo.get_latest_forecast()
    assert exc_info.value.status_code == 503

    with pytest.raises(ForecastSourceMismatchError):
        isolated_forecast_repo.get_evaluation_detail()

    # Model artifacts on disk remain byte-for-byte untouched
    models_after = {
        p.name: p.read_bytes()
        for p in forecast_repo.models_dir.iterdir()
        if p.is_file()
    }
    assert models_after == models_before
