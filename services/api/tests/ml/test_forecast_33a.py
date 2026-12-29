"""Comprehensive pytest suite for FORECAST-33A: multi-window backtest & category/horizon forecasting."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets

from alembic import command
from alembic.config import Config
import duckdb
from fastapi.testclient import TestClient
import numpy as np
import pandas as pd
import pytest
from sqlalchemy import Engine, create_engine, pool, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import DataSourceUnavailableError
from app.db.session import dispose_cached_engines
from app.main import app
from app.ml import scoped
from app.ml.backtest import MultiWindowBacktester, plan_chronological_folds
from app.ml.baselines import (
    MovingAverageForecaster,
    NaiveForecaster,
    SeasonalNaiveForecaster,
)
from app.ml.features import CausalFeatureSpec, FeatureEngineer
from app.ml.models import DirectRidgeForecaster
from app.ml.schemas import DataReadinessStatus
from app.ml.scoped import (
    SPLIT_CONFIG_BY_HORIZON,
    ScopedForecastRepository,
    run_scoped_forecast_suite,
)
from app.modules.auth.service import bootstrap_admin_user
from app.modules.jobs.worker import PlatformJobWorker
from app.modules.organization.models import OrgLocation, UserLocationMembership
from tests.auth.pg_test_guard import (
    OwnedSchemaRegistry,
    ValidatedTestTarget,
    build_schema_scoped_dsn,
    create_owned_test_schema,
    drop_owned_test_schema,
    validate_test_database_url,
)

_API_DIR = Path(__file__).resolve().parents[2]


def _build_synthetic_lakehouse(
    tmp_path: Path,
    *,
    total_days: int = 150,
    seed: int = 2026,
) -> Settings:
    """Create an isolated verified Gold + Silver Parquet lakehouse with 3 distinct category profiles:
    - 'Ngành hàng Chủ lực': active all `total_days` (150 days >= 125 => READY for both H=7 and H=14)
    - 'Ngành hàng Trung hạn': active latest 105 days (93 <= 105 < 125 => READY for H=7, INSUFFICIENT_DATA for H=14)
    - 'Ngành hàng Mới mở': active latest 60 days (< 93 => INSUFFICIENT_DATA for both H=7 and H=14, 90 pre-intro days)
    """
    rng = np.random.default_rng(seed)
    lh_dir = tmp_path / "lake"
    meta_dir = tmp_path / "metadata"
    qual_dir = tmp_path / "quality"
    models_dir = tmp_path / "models"

    gold_ver_rel = "gold/versions/gold_test_v1"
    gold_ver_dir = lh_dir / gold_ver_rel
    silver_dir = lh_dir / "silver" / "sales"
    gold_ver_dir.mkdir(parents=True, exist_ok=True)
    silver_dir.mkdir(parents=True, exist_ok=True)
    meta_dir.mkdir(parents=True, exist_ok=True)
    qual_dir.mkdir(parents=True, exist_ok=True)
    models_dir.mkdir(parents=True, exist_ok=True)

    start_d = date(2026, 1, 1)
    dates = [start_d + timedelta(days=i) for i in range(total_days)]

    silver_rows: list[dict[str, object]] = []
    daily_rows: list[dict[str, object]] = []
    oid = 1

    for idx, d in enumerate(dates):
        dow_boost = 1.35 if d.weekday() in (5, 6) else 1.0
        # Category A: strong weekly cycle across all 150 days
        qty_a = max(5, int(round(20 * dow_boost + (idx % 7) * 2 + rng.integers(-2, 3))))
        price_a = 50_000
        rev_a = qty_a * price_a
        silver_rows.append(
            {
                "transaction_id": f"TX_{oid}",
                "order_id": f"ORD_{oid}",
                "order_date": d,
                "product_id": "P_A",
                "product_name": "Sản phẩm A",
                "category": "Ngành hàng Chủ lực",
                "channel": "Cửa hàng",
                "currency": "VND",
                "quantity": qty_a,
                "unit_price": price_a,
                "line_revenue": rev_a,
                "bronze_batch_id": "batch_1",
                "data_classification": "DEMO_SYNTHETIC_DATA",
                "source_row_number": oid,
                "batch": "b1",
            }
        )
        oid += 1

        rev_b = 0
        qty_b = 0
        if idx >= total_days - 105:
            qty_b = max(3, int(round(12 * dow_boost + rng.integers(-2, 3))))
            price_b = 40_000
            rev_b = qty_b * price_b
            silver_rows.append(
                {
                    "transaction_id": f"TX_{oid}",
                    "order_id": f"ORD_{oid}",
                    "order_date": d,
                    "product_id": "P_B",
                    "product_name": "Sản phẩm B",
                    "category": "Ngành hàng Trung hạn",
                    "channel": "Cửa hàng",
                    "currency": "VND",
                    "quantity": qty_b,
                    "unit_price": price_b,
                    "line_revenue": rev_b,
                    "bronze_batch_id": "batch_1",
                    "data_classification": "DEMO_SYNTHETIC_DATA",
                    "source_row_number": oid,
                    "batch": "b1",
                }
            )
            oid += 1

        rev_c = 0
        qty_c = 0
        if idx >= total_days - 60 and (idx % 5 != 0):  # includes in-life zero-sales days!
            qty_c = max(2, int(round(6 + rng.integers(-1, 2))))
            price_c = 30_000
            rev_c = qty_c * price_c
            silver_rows.append(
                {
                    "transaction_id": f"TX_{oid}",
                    "order_id": f"ORD_{oid}",
                    "order_date": d,
                    "product_id": "P_C",
                    "product_name": "Sản phẩm C",
                    "category": "Ngành hàng Mới mở",
                    "channel": "Cửa hàng",
                    "currency": "VND",
                    "quantity": qty_c,
                    "unit_price": price_c,
                    "line_revenue": rev_c,
                    "bronze_batch_id": "batch_1",
                    "data_classification": "DEMO_SYNTHETIC_DATA",
                    "source_row_number": oid,
                    "batch": "b1",
                }
            )
            oid += 1

        daily_rows.append(
            {
                "date": d,
                "revenue": rev_a + rev_b + rev_c,
                "order_count": (1 if rev_a > 0 else 0)
                + (1 if rev_b > 0 else 0)
                + (1 if rev_c > 0 else 0),
                "quantity_sold": qty_a + qty_b + qty_c,
                "data_classification": "DEMO_SYNTHETIC_DATA",
                "silver_run_id": "srun_1",
                "bronze_batch_id": "batch_1",
            }
        )

    silver_df = pd.DataFrame(silver_rows)
    daily_df = pd.DataFrame(daily_rows)
    prod_df = (
        silver_df.groupby(["product_id", "product_name", "category"], as_index=False)
        .agg(
            total_quantity_sold=("quantity", "sum"),
            total_revenue=("line_revenue", "sum"),
            order_count=("order_id", "nunique"),
        )
    )
    prod_df["data_classification"] = "DEMO_SYNTHETIC_DATA"
    prod_df["silver_run_id"] = "srun_1"
    prod_df["bronze_batch_id"] = "batch_1"

    cat_df = (
        silver_df.groupby("category", as_index=False)
        .agg(
            total_revenue=("line_revenue", "sum"),
            total_quantity_sold=("quantity", "sum"),
            order_count=("order_id", "nunique"),
            product_count=("product_id", "nunique"),
        )
    )
    total_rev_all = float(cat_df["total_revenue"].sum())
    cat_df["revenue_share_pct"] = (cat_df["total_revenue"] / total_rev_all * 100.0).round(2)
    cat_df["currency"] = "VND"
    cat_df["data_classification"] = "DEMO_SYNTHETIC_DATA"
    cat_df["silver_run_id"] = "srun_1"
    cat_df["bronze_batch_id"] = "batch_1"

    summary_df = pd.DataFrame(
        [
            {
                "period_start": dates[0],
                "period_end": dates[-1],
                "total_revenue": int(daily_df["revenue"].sum()),
                "total_orders": int(daily_df["order_count"].sum()),
                "total_quantity_sold": int(daily_df["quantity_sold"].sum()),
                "total_valid_records": len(silver_df),
                "currency": "VND",
                "data_classification": "DEMO_SYNTHETIC_DATA",
                "silver_run_id": "srun_1",
                "bronze_batch_id": "batch_1",
                "published_at": datetime.now(timezone.utc).isoformat(),
            }
        ]
    )

    silver_rel = "silver/sales/silver_valid_sales.parquet"
    daily_rel = f"{gold_ver_rel}/daily_revenue.parquet"
    prod_rel = f"{gold_ver_rel}/product_performance.parquet"
    cat_rel = f"{gold_ver_rel}/category_performance.parquet"
    sum_rel = f"{gold_ver_rel}/sales_summary.parquet"

    con = duckdb.connect()
    try:
        for df_obj, target_path in [
            (silver_df, lh_dir / silver_rel),
            (daily_df, lh_dir / daily_rel),
            (prod_df, lh_dir / prod_rel),
            (cat_df, lh_dir / cat_rel),
            (summary_df, lh_dir / sum_rel),
        ]:
            con.register("tmp_df", df_obj)
            con.execute(f"COPY tmp_df TO {str(target_path)!r} (FORMAT PARQUET)")
            con.unregister("tmp_df")
    finally:
        con.close()

    def _sha(p: Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest()

    manifest = {
        "manifest_version": 2,
        "gold_run_id": "gold_test_v1",
        "silver_run_id": "srun_1",
        "bronze_batch_id": "batch_1",
        "gold_version_dir_relpath": gold_ver_rel,
        "silver_valid_parquet_relpath": silver_rel,
        "silver_rejected_parquet_relpath": None,
        "source_name": "synthetic_test",
        "source_checksum_sha256": _sha(lh_dir / silver_rel),
        "data_classification": "DEMO_SYNTHETIC_DATA",
        "currency": "VND",
        "period_start": dates[0].isoformat(),
        "period_end": dates[-1].isoformat(),
        "published_at": datetime.now(timezone.utc).isoformat(),
        "gold_checks_passed": True,
        "source_namespace": "test_ns_33a",
        "snapshot_id": "snap_test_33a",
        "snapshot_version": 1,
        "source_origin": "test",
        "data_fingerprint": "fp_test_33a_v1",
        "datasets": [
            {
                "dataset_name": "sales_summary",
                "parquet_relpath": sum_rel,
                "row_count": 1,
                "schema_columns": list(summary_df.columns),
                "sha256": _sha(lh_dir / sum_rel),
                "status": "PUBLISHED",
            },
            {
                "dataset_name": "daily_revenue",
                "parquet_relpath": daily_rel,
                "row_count": len(daily_df),
                "schema_columns": list(daily_df.columns),
                "sha256": _sha(lh_dir / daily_rel),
                "status": "PUBLISHED",
            },
            {
                "dataset_name": "product_performance",
                "parquet_relpath": prod_rel,
                "row_count": len(prod_df),
                "schema_columns": list(prod_df.columns),
                "sha256": _sha(lh_dir / prod_rel),
                "status": "PUBLISHED",
            },
            {
                "dataset_name": "category_performance",
                "parquet_relpath": cat_rel,
                "row_count": len(cat_df),
                "schema_columns": list(cat_df.columns),
                "sha256": _sha(lh_dir / cat_rel),
                "status": "PUBLISHED",
            },
        ],
    }
    (meta_dir / "published_gold_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )

    return Settings(
        sales_default_namespace="test_ns_33a",
        lakehouse_dir=lh_dir,
        metadata_dir=meta_dir,
        quality_dir=qual_dir,
        forecast_models_dir=models_dir,
        analytics_source_mode="gold",
    )


def test_causal_feature_registry_and_zero_future_leakage() -> None:
    max_warmup = FeatureEngineer.verify_causal_feature_specs()
    assert max_warmup == 14

    # Any feature spec peeking into > 0 must be rejected immediately
    bad_spec = (
        CausalFeatureSpec(
            name="leaked_tomorrow",
            label_vi="Rò rỉ ngày mai",
            source_kind="target_history_up_to_cutoff",
            min_offset_from_cutoff=0,
            max_offset_from_cutoff=1,
            required_warmup_days=1,
        ),
    )
    with pytest.raises(ValueError, match="Causal leakage violation"):
        FeatureEngineer.verify_causal_feature_specs(bad_spec)

    # Perturbing future values after cutoff T must change 0.0 bits of X at <= T
    dates = [date(2026, 1, 1) + timedelta(days=i) for i in range(60)]
    base_df = pd.DataFrame(
        {
            "date": dates,
            "revenue": [1_000_000 + i * 10_000 for i in range(60)],
            "quantity": [50 + (i % 7) * 3 for i in range(60)],
        }
    )
    perturbed_df = base_df.copy()
    # Spike days 30..59 by +999,999,999
    perturbed_df.loc[30:, "revenue"] = 999_999_999
    perturbed_df.loc[30:, "quantity"] = 999_999

    for target_col in ("revenue", "quantity"):
        X_base, _, cutoffs_base = FeatureEngineer.build_direct_forecasting_dataset(
            base_df, horizon=14, target_col=target_col
        )
        X_pert, _, cutoffs_pert = FeatureEngineer.build_direct_forecasting_dataset(
            perturbed_df, horizon=14, target_col=target_col
        )
        # Cutoff index 29 corresponds to date[29]; row index in X is 29 - 13 = 16
        safe_rows = [
            i for i, dt in enumerate(cutoffs_base) if dt.date() <= dates[29]
        ]
        assert len(safe_rows) == 17
        assert cutoffs_base[:17] == cutoffs_pert[:17]
        pd.testing.assert_frame_equal(X_base.iloc[safe_rows], X_pert.iloc[safe_rows])


def test_baselines_h14_and_scaler_fit_on_train_only() -> None:
    dates = [date(2026, 1, 1) + timedelta(days=i) for i in range(160)]
    df = pd.DataFrame(
        {
            "date": dates,
            "revenue": [1_000_000 + (i % 7) * 100_000 for i in range(160)],
        }
    )
    X, Y, cutoffs = FeatureEngineer.build_direct_forecasting_dataset(df, horizon=14)
    for bl_cls in (NaiveForecaster, SeasonalNaiveForecaster, MovingAverageForecaster):
        bl = bl_cls(horizon=14)
        preds = bl.predict(X.iloc[:5])
        assert preds.shape == (5, 14)

    # Spike X_test to huge values and prove DirectRidgeForecaster scaler ignores X_test
    X_train = X.iloc[:60].copy()
    Y_train = Y.iloc[:60].copy()
    X_test_spiked = X.iloc[80:95].copy() * 10_000.0

    ridge = DirectRidgeForecaster(horizon=14, alpha=5.0)
    ridge.fit(X_train, Y_train)
    expected_mean = X_train.to_numpy(dtype=float).mean(axis=0)
    np.testing.assert_allclose(ridge.scaler.mean_, expected_mean, rtol=1e-9)
    _ = ridge.predict(X_test_spiked)
    np.testing.assert_allclose(ridge.scaler.mean_, expected_mean, rtol=1e-9)


def test_multi_window_expanding_and_rolling_embargo_and_overlap_cells() -> None:
    dates = [date(2025, 1, 1) + timedelta(days=i) for i in range(320)]
    rng = np.random.default_rng(7)
    df = pd.DataFrame(
        {
            "date": dates,
            "revenue": [
                int(2_000_000 + (d.weekday() in (5, 6)) * 500_000 + rng.integers(-80_000, 80_000))
                for d in dates
            ],
        }
    )
    for hz, expected_overlap in ((7, 78), (14, 169)):
        X, Y, cutoffs = FeatureEngineer.build_direct_forecasting_dataset(df, horizon=hz)
        exp_plans, exp_roll = plan_chronological_folds(
            cutoffs, horizon=hz, strategy="expanding", max_folds=4, rolling_window_origins=60
        )
        roll_plans, roll_win = plan_chronological_folds(
            cutoffs, horizon=hz, strategy="rolling", max_folds=4, rolling_window_origins=60
        )
        assert exp_roll is None
        assert roll_win == 60
        assert len(exp_plans) == 4
        assert len(roll_plans) == 4

        # Expanding train sizes strictly grow across folds; Rolling stays capped at 60
        exp_sizes = [len(p.train_indices) for p in exp_plans]
        roll_sizes = [len(p.train_indices) for p in roll_plans]
        assert exp_sizes == sorted(exp_sizes) and exp_sizes[-1] > exp_sizes[0]
        assert all(sz == 60 for sz in roll_sizes)

        exp_bt = MultiWindowBacktester.run_suite(
            X, Y, cutoffs, horizon=hz, strategy="expanding", max_folds=4, hgbr_max_iter=20
        )
        for fold in exp_bt.folds:
            assert fold.train_target_end < fold.eval_origin_start
            assert fold.origin_count == 14
            assert fold.evaluated_cells == 14 * hz
            assert fold.overlapping_target_cells == expected_overlap
            assert (
                fold.evaluated_cells
                == fold.distinct_target_dates + fold.overlapping_target_cells
            )


def test_honest_baseline_selection_when_ml_loses_on_constant_series() -> None:
    """On a flat constant series where Naive achieves 0.0 error and tree/regularized models have >=0 error,
    baseline must win CV fairly (ml_beats_best_baseline == False, champion_is_ml == False)."""
    dates = [date(2025, 1, 1) + timedelta(days=i) for i in range(180)]
    df = pd.DataFrame({"date": dates, "revenue": [1_500_000 for _ in range(180)]})
    X, Y, cutoffs = FeatureEngineer.build_direct_forecasting_dataset(df, horizon=7)
    bt = MultiWindowBacktester.run_suite(
        X, Y, cutoffs, horizon=7, strategy="expanding", max_folds=3, hgbr_max_iter=20
    )
    assert bt.ml_beats_best_baseline is False
    assert bt.champion_is_ml is False
    assert bt.selected_champion_type.value in ("naive", "seasonal_naive", "moving_average")


def test_scoped_suite_readiness_failure_isolation_and_tamper_guard(tmp_path: Path) -> None:
    settings = _build_synthetic_lakehouse(tmp_path, total_days=150)
    assert settings.forecast_models_dir is not None

    # Create a sentinel root active_model.json to prove scoped runs NEVER modify it
    sentinel_root_pointer = settings.forecast_models_dir / "active_model.json"
    sentinel_bytes = b'{"active_model_id": "protected_legacy_h7"}\n'
    sentinel_root_pointer.write_bytes(sentinel_bytes)
    sentinel_sha = hashlib.sha256(sentinel_bytes).hexdigest()

    res = run_scoped_forecast_suite(
        settings=settings,
        scopes=("overall", "category"),
        horizons=(7, 14),
        targets=("revenue", "quantity"),
        hgbr_max_iter=20,
    )
    # Ready slots:
    # - overall: H7 (rev, qty) + H14 (rev, qty) = 4
    # - Ngành hàng Chủ lực (150d): H7 (2) + H14 (2) = 4
    # - Ngành hàng Trung hạn (105d): H7 (2) READY, H14 (2) INSUFFICIENT_DATA (<125d)
    # - Ngành hàng Mới mở (60d): H7 (2) + H14 (2) INSUFFICIENT_DATA (<93d)
    assert res["trained_in_this_run"] == 10
    assert res["insufficient_in_this_run"] == 6
    assert hashlib.sha256(sentinel_root_pointer.read_bytes()).hexdigest() == sentinel_sha

    repo = ScopedForecastRepository(settings=settings)
    caps = repo.get_capabilities()
    assert caps.status == "READY"
    assert caps.minimum_days_h7 == SPLIT_CONFIG_BY_HORIZON[7].minimum_required_days == 93
    assert caps.minimum_days_h14 == SPLIT_CONFIG_BY_HORIZON[14].minimum_required_days == 125
    assert caps.minimum_days_h30 == SPLIT_CONFIG_BY_HORIZON[30].minimum_required_days == 231
    assert caps.supported_horizons == [7, 14, 30]
    assert caps.sku_scope_supported is True
    assert caps.location_scope_supported is True

    by_cat = {c.category: c for c in caps.categories}
    assert by_cat["Ngành hàng Chủ lực"].readiness_h7 == DataReadinessStatus.READY
    assert by_cat["Ngành hàng Chủ lực"].readiness_h14 == DataReadinessStatus.READY

    assert by_cat["Ngành hàng Trung hạn"].readiness_h7 == DataReadinessStatus.READY
    assert by_cat["Ngành hàng Trung hạn"].readiness_h14 == DataReadinessStatus.INSUFFICIENT_DATA
    assert by_cat["Ngành hàng Trung hạn"].pre_introduction_days == 45
    assert by_cat["Ngành hàng Trung hạn"].observed_in_life_days == 105

    assert by_cat["Ngành hàng Mới mở"].readiness_h7 == DataReadinessStatus.INSUFFICIENT_DATA
    assert by_cat["Ngành hàng Mới mở"].readiness_h14 == DataReadinessStatus.INSUFFICIENT_DATA
    assert by_cat["Ngành hàng Mới mở"].pre_introduction_days == 91
    assert by_cat["Ngành hàng Mới mở"].observed_in_life_days == 59
    assert by_cat["Ngành hàng Mới mở"].in_life_zero_days == 11

    # Verify H=7 works for 'Ngành hàng Trung hạn' while H=14 honestly reports INSUFFICIENT_DATA
    fc_mid_h7 = repo.get_scoped_latest(
        scope_type="category",
        category="Ngành hàng Trung hạn",
        target_metric="revenue",
        horizon=7,
    )
    assert fc_mid_h7.status == "READY"
    assert len(fc_mid_h7.predictions) == 7

    fc_mid_h14 = repo.get_scoped_latest(
        scope_type="category",
        category="Ngành hàng Trung hạn",
        target_metric="revenue",
        horizon=14,
    )
    assert fc_mid_h14.status == "INSUFFICIENT_DATA"
    assert fc_mid_h14.predictions == []

    # Failure isolation: a strict failed H=14 retrain MUST NOT overwrite active H=7 forecasts!
    active_suite_before = fc_mid_h7.suite_run_id
    with pytest.raises(ValueError):
        run_scoped_forecast_suite(
            settings=settings,
            horizons=(14,),
            categories_filter=["Ngành hàng Trung hạn"],
            include_overall=False,
            strict_require_ready=True,
            hgbr_max_iter=20,
        )

    fc_mid_h7_after = repo.get_scoped_latest(
        scope_type="category",
        category="Ngành hàng Trung hạn",
        target_metric="revenue",
        horizon=7,
    )
    assert fc_mid_h7_after.status == "READY"
    assert fc_mid_h7_after.suite_run_id == active_suite_before
    assert fc_mid_h7_after.evaluated_as_of_date is not None
    assert fc_mid_h7_after.forecast_window_status in {"UPCOMING", "PARTIAL_PAST", "HISTORICAL_PAST"}
    if fc_mid_h7_after.forecast_window_status != "UPCOMING":
        assert fc_mid_h7_after.forecast_window_note_vi is not None
    assert hashlib.sha256(sentinel_root_pointer.read_bytes()).hexdigest() == sentinel_sha

    # Tamper detection: corrupting forecast.json must fail closed with DataSourceUnavailableError
    active_ptr = json.loads(
        (settings.forecast_models_dir / "scoped" / "active_scoped_suite.json").read_text("utf-8")
    )
    run_dir = settings.forecast_models_dir / "scoped" / "runs" / active_ptr["active_suite_run_id"]
    overall_fc_file = run_dir / "overall__ALL__revenue__h7" / "forecast.json"
    overall_fc_file.write_text('{"corrupted": true}', encoding="utf-8")
    with pytest.raises(DataSourceUnavailableError):
        repo.get_scoped_latest(scope_type="overall", target_metric="revenue", horizon=7)


def test_read_catalog_is_reused_until_something_it_depends_on_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _build_synthetic_lakehouse(tmp_path)
    snapshot = scoped.pin_active_snapshot(settings)
    products: dict[str, tuple[str, str, str]] = {}
    monkeypatch.setattr(
        scoped, "_load_db_org_and_catalog_metadata", lambda *_a, **_k: (set(), {}, [], {}, dict(products))
    )

    def read() -> scoped.SnapshotSeriesCatalog:
        return scoped.extract_snapshot_series_catalog(snapshot, settings=settings, allow_empty=True)

    first = read()
    assert read() is first
    products["SKU-RENAMED"] = ("Tên mới", "Nhóm mới", "ACTIVE")
    changed = read()
    assert changed is not first and "SKU-RENAMED" in changed.product_series
    # Training always reads the files again.
    assert scoped.extract_snapshot_series_catalog(snapshot, settings=settings) is not changed


@pytest.mark.postgres_integration
def test_scoped_forecast_api_rbac_location_isolation_and_worker_postgres(tmp_path: Path) -> None:
    raw_test_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not raw_test_url:
        pytest.fail("TEST_DATABASE_URL is required for PostgreSQL forecast integration test.")

    target: ValidatedTestTarget = validate_test_database_url(
        raw_test_url,
        raw_app_url=os.getenv("DATABASE_URL", ""),
    )
    run_id = secrets.token_hex(8)
    registry = OwnedSchemaRegistry()
    admin_engine: Engine = create_engine(target.dsn, poolclass=pool.NullPool, future=True)
    schema_name: str | None = None
    prev_overrides = app.dependency_overrides.copy()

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

        base_lh_settings = _build_synthetic_lakehouse(tmp_path, total_days=140)
        test_settings = Settings(
            api_env="development",
            sales_default_namespace="test_ns_33a",
            lakehouse_dir=base_lh_settings.lakehouse_dir,
            metadata_dir=base_lh_settings.metadata_dir,
            quality_dir=base_lh_settings.quality_dir,
            forecast_models_dir=base_lh_settings.forecast_models_dir,
            analytics_source_mode="gold",
            database_url=scoped_dsn,
            sales_worker_enabled=False,
            platform_job_worker_enabled=False,
        )

        seed_engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(seed_engine) as db:
                admin_user, _ = bootstrap_admin_user(
                    db,
                    username="admin_33a",
                    password="AdminPassword#2026!",
                    display_name="Admin 33A",
                )
                admin_user.must_change_password = False
                db.commit()
        finally:
            seed_engine.dispose()

        app.dependency_overrides[get_settings] = lambda: test_settings
        with TestClient(app) as client:
            # 1. Unauthenticated rejected with 401
            assert client.get("/api/v1/forecast/capabilities").status_code == 401
            assert client.get("/api/v1/forecast/scoped/latest").status_code == 401
            assert client.post("/api/v1/forecast/scoped/train", json={}).status_code == 401

            def _login(u: str, p: str) -> dict[str, str]:
                r = client.post(
                    "/api/v1/auth/login",
                    json={"username": u, "password": p},
                )
                assert r.status_code == 200, r.text
                tok = r.json()["access_token"]
                return {"Authorization": f"Bearer {tok}"}

            admin_h = _login("admin_33a", "AdminPassword#2026!")

            # Provision viewer_all and mgr_branch_only via /api/v1/auth/users
            for uname, role_name in (("viewer_all", "viewer"), ("mgr_branch_only", "manager")):
                rc = client.post(
                    "/api/v1/auth/users",
                    headers=admin_h,
                    json={
                        "username": uname,
                        "display_name": uname,
                        "role": role_name,
                        "temporary_password": "TempPassword#2026!",
                    },
                )
                assert rc.status_code == 201, rc.text

            scope_engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
            try:
                with Session(scope_engine) as db:
                    db.execute(
                        text("UPDATE auth_users SET must_change_password = false WHERE username IN ('viewer_all', 'mgr_branch_only')")
                    )
                    db.execute(
                        text("UPDATE auth_users SET location_access_mode = 'ALL_LOCATIONS' WHERE username = 'viewer_all'")
                    )
                    mgr_id = int(
                        db.execute(
                            text("SELECT id FROM auth_users WHERE username = 'mgr_branch_only'")
                        ).scalar_one()
                    )
                    loc = OrgLocation(
                        public_id="loc_branch_01",
                        source_namespace="test_ns_33a",
                        location_code="CN01",
                        location_name="Chi nhánh Quận 1",
                        location_type="STORE",
                        status="ACTIVE",
                        is_system_unknown=False,
                    )
                    db.add(loc)
                    db.flush()
                    db.execute(
                        text("UPDATE auth_users SET location_access_mode = 'SCOPED' WHERE id = :uid"),
                        {"uid": mgr_id},
                    )
                    db.add(
                        UserLocationMembership(
                            user_id=mgr_id,
                            location_id=loc.id,
                            source_namespace="test_ns_33a",
                        )
                    )
                    db.commit()
            finally:
                scope_engine.dispose()

            viewer_h = _login("viewer_all", "TempPassword#2026!")
            scoped_h = _login("mgr_branch_only", "TempPassword#2026!")

            # 2. Branch-restricted user blocked with 403 LOCATION_ACCESS_DENIED on company-wide endpoints,
            # while /capabilities only exposes scoped location metadata (zero company-wide leakage)
            for ep in (
                "/api/v1/forecast/scoped/latest",
                "/api/v1/forecast/status",
            ):
                r_sc = client.get(ep, headers=scoped_h)
                assert r_sc.status_code == 403
                assert r_sc.json()["error_code"] == "LOCATION_ACCESS_DENIED"

            r_sc_cap = client.get("/api/v1/forecast/capabilities", headers=scoped_h)
            assert r_sc_cap.status_code == 200
            sc_cap_body = r_sc_cap.json()
            assert sc_cap_body["location_access_mode"] == "SCOPED"
            assert sc_cap_body["supported_scopes"] == ["location"]
            assert sc_cap_body["categories"] == []
            assert sc_cap_body["products"] == []
            assert sc_cap_body["store_observed_days"] == 0

            assert (
                client.post(
                    "/api/v1/forecast/scoped/train",
                    headers=scoped_h,
                    json={"horizons": [7]},
                ).status_code
                == 403
            )

            # 3. Viewer can view capabilities (NOT_TRAINED initially), but cannot trigger train (403)
            r_cap_init = client.get("/api/v1/forecast/capabilities", headers=viewer_h)
            assert r_cap_init.status_code == 200
            assert r_cap_init.json()["status"] == "NOT_TRAINED"
            assert (
                client.post("/api/v1/forecast/scoped/train", headers=viewer_h, json={}).status_code
                == 403
            )

            # 4. Admin enqueues scoped background training job (202) and duplicate while queued is 409
            r_train = client.post(
                "/api/v1/forecast/scoped/train",
                headers=admin_h,
                json={
                    "horizons": [7, 14],
                    "targets": ["revenue", "quantity"],
                    "categories": ["Ngành hàng Chủ lực"],
                },
            )
            assert r_train.status_code == 202
            assert r_train.json()["status"] == "QUEUED"

            r_dup = client.post(
                "/api/v1/forecast/scoped/train",
                headers=admin_h,
                json={"horizons": [7]},
            )
            assert r_dup.status_code == 409

            # Execute queued PlatformJob via PlatformJobWorker.run_once
            worker = PlatformJobWorker(lambda: test_settings)
            assert worker.run_once(test_settings) is True

            # 5. Viewer now reads READY scoped forecast & multi-window evaluation for both H=7 and H=14!
            for hz in (7, 14):
                r_lat = client.get(
                    f"/api/v1/forecast/scoped/latest?scope_type=category&category=Ngành+hàng+Chủ+lực&target_metric=quantity&horizon={hz}",
                    headers=viewer_h,
                )
                assert r_lat.status_code == 200
                body = r_lat.json()
                assert body["status"] == "READY"
                assert body["unit_code"] == "UNITS"
                assert len(body["predictions"]) == hz

                r_ev = client.get(
                    f"/api/v1/forecast/scoped/evaluation?scope_type=category&category=Ngành+hàng+Chủ+lực&target_metric=quantity&horizon={hz}",
                    headers=viewer_h,
                )
                assert r_ev.status_code == 200
                ev_body = r_ev.json()
                assert ev_body["expanding_backtest"]["n_folds"] >= 1
                assert ev_body["rolling_backtest"]["n_folds"] >= 1
                assert len(ev_body["holdout_step_metrics"]) == hz

            # Reject unsupported H=45 via strict horizon validation (422), while H=30 (<231d here) returns INSUFFICIENT_DATA
            r_h45 = client.get(
                "/api/v1/forecast/scoped/latest?horizon=45",
                headers=viewer_h,
            )
            assert r_h45.status_code in (400, 422)
            r_h30_short = client.get(
                "/api/v1/forecast/scoped/latest?horizon=30",
                headers=viewer_h,
            )
            assert r_h30_short.status_code == 200
            assert r_h30_short.json()["status"] == "INSUFFICIENT_DATA"
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev_overrides)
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
