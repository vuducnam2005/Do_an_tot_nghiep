from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import duckdb
import pyarrow.parquet as pq
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import load_active_gold_snapshot
from app.data_pipeline.ingestion.bronze import compute_sha256
from app.data_pipeline.pipeline import run_medallion_pipeline
from app.main import app
from app.modules.auth.schemas import AuthUserPublic


def _make_settings(tmp_path: Path, source_csv: Path, mode: str = "auto") -> Settings:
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


def test_valid_csv_full_medallion_pipeline_and_lineage(tmp_path: Path) -> None:
    source = _write_csv(
        tmp_path / "input" / "sales.csv",
        [
            "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel",
            "  ORD-1 ,2026-11-01, SKU-1 ,  Cà phê A , Đồ uống ,2,50000, Cửa hàng Q1 ",
            "ORD-1,2026-11-01,SKU-2,Trà B,,3,30000,",
            "ORD-2,2026-11-02,SKU-1,Cà phê A,Đồ uống,1,50000,Trực tuyến",
        ],
    )
    settings = _make_settings(tmp_path, source)
    paths = PipelinePaths.from_settings(settings)

    result = run_medallion_pipeline(
        source_path=source,
        settings=settings,
        data_classification="DEMO_SYNTHETIC_DATA",
    )

    assert result.status == "SUCCEEDED"
    assert result.bronze.status == "INGESTED"
    assert result.bronze.input_row_count == 3
    assert result.bronze.data_classification == "DEMO_SYNTHETIC_DATA"
    assert result.bronze.source_checksum_sha256 == compute_sha256(source)

    bronze_raw = paths.lakehouse_dir / result.bronze.raw_file_relpath
    assert bronze_raw.is_file()
    assert compute_sha256(bronze_raw) == result.bronze.source_checksum_sha256

    # Silver normalization & valid Parquet checks
    assert result.silver.quality_report.valid_row_count == 3
    assert result.silver.quality_report.rejected_row_count == 0
    valid_table = pq.read_table(paths.lakehouse_dir / result.silver.valid_parquet_relpath)
    assert valid_table.num_rows == 3
    categories = valid_table.column("category").to_pylist()
    channels = valid_table.column("channel").to_pylist()
    assert "Chưa phân loại" in categories
    assert "Không xác định" in channels

    # Gold Parquet checks via DuckDB SQL
    assert result.lineage is not None
    assert result.lineage.bronze_batch_id == result.bronze.batch_id
    assert result.lineage.silver_run_id == result.silver.silver_run_id
    assert result.lineage.gold_checks_passed is True
    assert result.lineage.manifest_version == 2
    assert result.lineage.gold_version_dir_relpath is not None

    snapshot = load_active_gold_snapshot(paths, verify_checksums=True)
    conn = duckdb.connect(":memory:")
    try:
        summary = conn.execute(
            f"SELECT total_revenue, total_orders, total_quantity_sold FROM read_parquet('{snapshot.summary_parquet.as_posix()}')"
        ).fetchone()
        assert summary == (240000, 2, 6)

        daily_sum = conn.execute(
            f"SELECT SUM(revenue), SUM(quantity_sold) FROM read_parquet('{snapshot.daily_parquet.as_posix()}')"
        ).fetchone()
        assert daily_sum == (240000, 6)

        top_prod = conn.execute(
            f"SELECT product_id, total_revenue FROM read_parquet('{snapshot.product_parquet.as_posix()}') ORDER BY total_revenue DESC LIMIT 1"
        ).fetchone()
        assert top_prod == ("SKU-1", 150000)
    finally:
        conn.close()

    # Forecasting skipped on 2 days (< 30 days)
    forecast_meta = next(
        ds for ds in result.lineage.datasets if ds.dataset_name == "forecasting_dataset"
    )
    assert forecast_meta.status == "SKIPPED_INSUFFICIENT_HISTORY"
    assert snapshot.forecasting_parquet is None

    # Lineage files exist
    assert paths.published_gold_manifest_path.is_file()
    assert (paths.lineage_dir / f"{result.lineage.gold_run_id}.json").is_file()


def test_silver_rejects_bad_types_missing_fields_and_duplicates_without_dropping(
    tmp_path: Path,
) -> None:
    source = _write_csv(
        tmp_path / "input" / "mixed.csv",
        [
            "order_id,order_date,product_id,product_name,category,quantity,unit_price",
            "ORD-1,2026-11-01,SKU-1,Sản phẩm A,Nhóm,2,50000",
            "ORD-1,2026-11-01,SKU-1,Sản phẩm A,Nhóm,2,50000",  # DUPLICATE_LINE_ITEM
            ",2026-11-01,SKU-2,Sản phẩm B,Nhóm,1,30000",  # MISSING_REQUIRED_FIELD
            "ORD-2,not-a-date,SKU-2,Sản phẩm B,Nhóm,1,30000",  # INVALID_DATE
            "ORD-3,2026-11-02,SKU-2,Sản phẩm B,Nhóm,-3,30000",  # NEGATIVE_QUANTITY_UNCONFIRMED_RETURN
            "ORD-4,2026-11-02,SKU-2,Sản phẩm B,Nhóm,1,abc",  # INVALID_UNIT_PRICE
            "ORD-5,2026-11-02,SKU-3,Quà tặng,Khuyến mãi,2,0",  # Valid + ZERO_PRICE_PROMO_WARNING
            "ORD-6,2026-11-03,SKU-4,Sản phẩm C,Nhóm,3,20000",
            "ORD-7,2026-11-03,SKU-5,Sản phẩm D,Nhóm,4,10000",
            "ORD-8,2026-11-04,SKU-6,Sản phẩm E,Nhóm,5,10000",
            "ORD-9,2026-11-04,SKU-7,Sản phẩm F,Nhóm,2,25000",
        ],
    )
    settings = _make_settings(tmp_path, source)
    paths = PipelinePaths.from_settings(settings)

    result = run_medallion_pipeline(
        source_path=source,
        settings=settings,
        max_rejection_rate=0.5,
    )

    assert result.status == "SUCCEEDED"
    qr = result.silver.quality_report
    assert qr.input_row_count == 11
    assert qr.valid_row_count == 6
    assert qr.rejected_row_count == 5
    assert qr.error_breakdown == {
        "DUPLICATE_LINE_ITEM": 1,
        "INVALID_DATE": 1,
        "INVALID_UNIT_PRICE": 1,
        "MISSING_REQUIRED_FIELD": 1,
        "NEGATIVE_QUANTITY_UNCONFIRMED_RETURN": 1,
    }
    assert qr.warning_breakdown == {"ZERO_PRICE_PROMO_WARNING": 1}

    rejected_table = pq.read_table(
        paths.lakehouse_dir / result.silver.rejected_parquet_relpath
    )
    assert rejected_table.num_rows == 5


def test_missing_columns_and_empty_dataset_block_gold_publish_preserving_prior_gold(
    tmp_path: Path,
) -> None:
    # Step 1: Publish a valid Gold baseline
    good_csv = _write_csv(
        tmp_path / "input" / "good.csv",
        [
            "order_id,order_date,product_id,product_name,category,quantity,unit_price",
            "ORD-1,2026-11-01,SKU-1,Sản phẩm A,Nhóm,2,50000",
        ],
    )
    settings = _make_settings(tmp_path, good_csv)
    paths = PipelinePaths.from_settings(settings)
    first_run = run_medallion_pipeline(source_path=good_csv, settings=settings)
    assert first_run.status == "SUCCEEDED"
    assert first_run.lineage is not None
    original_gold_run_id = first_run.lineage.gold_run_id

    # Step 2: Run pipeline on empty CSV -> must FAIL and preserve first Gold
    empty_csv = _write_csv(
        tmp_path / "input" / "empty.csv",
        ["order_id,order_date,product_id,product_name,category,quantity,unit_price"],
    )
    empty_run = run_medallion_pipeline(source_path=empty_csv, settings=settings)
    assert empty_run.status == "FAILED"
    assert empty_run.lineage is None
    assert empty_run.silver.quality_report.quality_gate_passed is False

    # Step 3: Run pipeline on missing required columns -> must FAIL and preserve first Gold
    missing_col_csv = _write_csv(
        tmp_path / "input" / "bad_schema.csv",
        [
            "order_id,order_date,product_id,quantity,unit_price",
            "ORD-2,2026-11-02,SKU-1,1,50000",
        ],
    )
    schema_run = run_medallion_pipeline(source_path=missing_col_csv, settings=settings)
    assert schema_run.status == "FAILED"
    assert "MISSING_REQUIRED_COLUMNS" in schema_run.silver.quality_report.error_breakdown

    # Verify active Gold manifest was NOT overwritten by failed runs
    manifest_text = paths.published_gold_manifest_path.read_text(encoding="utf-8")
    assert original_gold_run_id in manifest_text


def test_idempotent_rerun_and_bronze_immutability(tmp_path: Path) -> None:
    source = _write_csv(
        tmp_path / "input" / "sales.csv",
        [
            "order_id,order_date,product_id,product_name,category,quantity,unit_price",
            "ORD-1,2026-11-01,SKU-1,Sản phẩm A,Nhóm,2,50000",
        ],
    )
    settings = _make_settings(tmp_path, source)
    paths = PipelinePaths.from_settings(settings)

    run1 = run_medallion_pipeline(source_path=source, settings=settings)
    run2 = run_medallion_pipeline(source_path=source, settings=settings)
    run3_forced = run_medallion_pipeline(
        source_path=source,
        settings=settings,
        force_new_batch=True,
    )

    assert run1.status == "SUCCEEDED"
    assert run2.status == "SUCCEEDED"
    assert run3_forced.status == "SUCCEEDED"

    # Reusing unmodified batch does not duplicate Bronze or double Gold metrics
    assert run2.bronze.status == "REUSED_EXISTING_BATCH"
    assert run2.bronze.batch_id == run1.bronze.batch_id

    # Forced run creates a separate Bronze batch while keeping first batch intact
    assert run3_forced.bronze.batch_id != run1.bronze.batch_id
    assert (paths.lakehouse_dir / run1.bronze.raw_file_relpath).is_file()
    assert (paths.lakehouse_dir / run3_forced.bronze.raw_file_relpath).is_file()

    # Gold totals remain 100000 across reruns (never doubled to 200000 or 300000)
    snapshot = load_active_gold_snapshot(paths, verify_checksums=True)
    conn = duckdb.connect(":memory:")
    try:
        total_rev = conn.execute(
            f"SELECT total_revenue FROM read_parquet('{snapshot.summary_parquet.as_posix()}')"
        ).fetchone()
        assert total_rev == (100000,)
    finally:
        conn.close()


def test_forecasting_dataset_generated_when_minimum_days_met(tmp_path: Path) -> None:
    start = date(2026, 10, 1)
    lines = ["order_id,order_date,product_id,product_name,category,quantity,unit_price"]
    for idx in range(32):
        day_str = (start + timedelta(days=idx)).isoformat()
        lines.append(f"ORD-{idx+1},{day_str},SKU-1,Sản phẩm A,Nhóm,2,45000")

    source = _write_csv(tmp_path / "input" / "32days.csv", lines)
    settings = _make_settings(tmp_path, source)
    paths = PipelinePaths.from_settings(settings)

    result = run_medallion_pipeline(
        source_path=source,
        settings=settings,
        min_forecasting_days=30,
    )

    assert result.status == "SUCCEEDED"
    assert result.lineage is not None
    forecast_meta = next(
        ds for ds in result.lineage.datasets if ds.dataset_name == "forecasting_dataset"
    )
    assert forecast_meta.status == "PUBLISHED"
    assert forecast_meta.row_count == 32
    snapshot = load_active_gold_snapshot(paths, verify_checksums=True)
    assert snapshot.forecasting_parquet is not None
    assert snapshot.forecasting_parquet.is_file()


def test_fastapi_gold_integration_and_not_ready_handling(
    tmp_path: Path,
    auth_user_override: AuthUserPublic,
) -> None:
    del auth_user_override
    source = _write_csv(
        tmp_path / "input" / "sales.csv",
        [
            "order_id,order_date,product_id,product_name,category,quantity,unit_price",
            "ORD-1,2026-11-01,SKU-1,Sản phẩm A,Nhóm,3,50000",
            "ORD-2,2026-11-02,SKU-2,Sản phẩm B,Nhóm,2,75000",
        ],
    )
    settings = _make_settings(tmp_path, source, mode="gold")
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: settings

    try:
        client = TestClient(app)

        # Before Gold is published -> 503 LAKEHOUSE_NOT_READY without path leaks
        not_ready = client.get("/api/v1/dashboard/summary")
        assert not_ready.status_code == 503
        assert not_ready.json()["error_code"] == "LAKEHOUSE_NOT_READY"
        assert str(tmp_path) not in not_ready.text

        status_before = client.get("/api/v1/lakehouse/status")
        assert status_before.status_code == 200
        assert status_before.json()["gold_ready"] is False

        # Publish Gold via pipeline
        run_result = run_medallion_pipeline(source_path=source, settings=settings)
        assert run_result.status == "SUCCEEDED"

        # Now FastAPI serves Gold Parquet via DuckDB with preserved Phase 01 contract
        summary_res = client.get("/api/v1/dashboard/summary")
        assert summary_res.status_code == 200
        summary = summary_res.json()
        assert summary["source_layer"] == "gold_parquet"
        assert summary["total_revenue"] == 300000
        assert summary["total_orders"] == 2
        assert summary["total_units_sold"] == 5
        assert summary["updated_at"] is not None

        trend_res = client.get("/api/v1/dashboard/revenue-trend?days=1")
        assert trend_res.status_code == 200
        assert len(trend_res.json()["points"]) == 1
        assert trend_res.json()["points"][0]["date"] == "2026-11-02"

        lh_status = client.get("/api/v1/lakehouse/status")
        assert lh_status.status_code == 200
        assert lh_status.json()["gold_ready"] is True
        assert (
            lh_status.json()["published_manifest"]["bronze_batch_id"]
            == run_result.bronze.batch_id
        )

        gold_products = client.get("/api/v1/lakehouse/gold/products")
        assert gold_products.status_code == 200
        assert len(gold_products.json()) == 2

        quality_res = client.get("/api/v1/lakehouse/quality/latest")
        assert quality_res.status_code == 200
        assert quality_res.json()["quality_gate_passed"] is True
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
