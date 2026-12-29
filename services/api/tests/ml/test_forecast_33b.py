"""Comprehensive pytest suite for FORECAST-33B: SKU, store, order_count, H=30 & demand-regime policies."""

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
from app.db.session import dispose_cached_engines
from app.main import app
from app.ml.backtest import MultiWindowBacktester, plan_chronological_folds
from app.ml.baselines import CrostonSBAForecaster
from app.ml.features import (
    FEATURE_SPECS_H30,
    FEATURE_SPECS_INTERMITTENT_H14,
    FeatureEngineer,
    compute_causal_croston_sba,
)
from app.ml.schemas import DataReadinessStatus, IntervalStatus
from app.ml.scoped import (
    SPLIT_CONFIG_BY_HORIZON,
    ScopedForecastRepository,
    extract_snapshot_series_catalog,
    run_scoped_forecast_suite,
)
from app.ml.scoped_schemas import PROTOCOL_VERSION_H30_V2
from app.ml.source import pin_active_snapshot
from app.modules.auth.service import bootstrap_admin_user
from app.modules.jobs.worker import PlatformJobWorker
from app.modules.organization.models import (
    OrgBusinessCalendarDay,
    OrgChannelLocationMapping,
    OrgLocation,
    UserLocationMembership,
)
from tests.auth.pg_test_guard import (
    OwnedSchemaRegistry,
    ValidatedTestTarget,
    build_schema_scoped_dsn,
    create_owned_test_schema,
    drop_owned_test_schema,
    validate_test_database_url,
)

_API_DIR = Path(__file__).resolve().parents[2]


def _build_synthetic_lakehouse_33b(
    tmp_path: Path,
    *,
    total_days: int = 280,
    drop_dates: set[date] | None = None,
    seed: int = 20261125,
) -> Settings:
    """Create a 280-day Gold + Silver Parquet lakehouse covering every demand regime & channel:
    - SKU_SMOOTH ('Gạo thơm chủ lực'): active 100% of open days (smooth, >=231d -> READY H7/H14/H30)
    - SKU_INTERMITTENT ('Gia vị đặc sản'): active ~45% of open days (intermittent ADI ~2.2 -> READY H7/H14/H30)
    - SKU_LOW_COUNT ('Đồ hộp theo đợt'): active ~14% of open days (8% <= ratio < 25% -> READY baseline_only_sparse!)
    - SKU_ULTRA_SPARSE ('Hàng hiếm nhỏ giọt'): active ~3% of open days (<8% -> ABSTAIN INSUFFICIENT_DATA)
    - SKU_COLD_START ('Mặt hàng mới 40 ngày'): active only in last 40 days (<93d -> ABSTAIN cold_start, 240 pre-intro days)
    - Channels: 'CH_Q1' (branch 1), 'CH_Q3' (branch 2), 'Kenh_Chung' (unmapped online channel).
    """
    rng = np.random.default_rng(seed)
    lh_dir = tmp_path / "lake_33b"
    meta_dir = tmp_path / "metadata_33b"
    qual_dir = tmp_path / "quality_33b"
    models_dir = tmp_path / "models_33b"

    gold_ver_rel = "gold/versions/gold_test_33b_v1"
    gold_ver_dir = lh_dir / gold_ver_rel
    silver_dir = lh_dir / "silver" / "sales"
    gold_ver_dir.mkdir(parents=True, exist_ok=True)
    silver_dir.mkdir(parents=True, exist_ok=True)
    meta_dir.mkdir(parents=True, exist_ok=True)
    qual_dir.mkdir(parents=True, exist_ok=True)
    models_dir.mkdir(parents=True, exist_ok=True)

    start_d = date(2026, 1, 1)
    all_dates = [start_d + timedelta(days=i) for i in range(total_days)]
    omitted = drop_dates or set()

    silver_rows: list[dict[str, object]] = []
    daily_rows: list[dict[str, object]] = []
    tx_seq = 1

    for idx, d in enumerate(all_dates):
        if d in omitted:
            continue

        is_wknd = d.weekday() in (5, 6)
        day_rev = 0
        day_qty = 0
        day_orders: set[str] = set()

        def _emit(
            *,
            order_id: str,
            pid: str,
            pname: str,
            cat: str,
            chan: str,
            qty: int,
            price: int,
        ) -> None:
            nonlocal tx_seq, day_rev, day_qty
            rev = qty * price
            silver_rows.append(
                {
                    "transaction_id": f"TX33B_{tx_seq}",
                    "order_id": order_id,
                    "order_date": d,
                    "product_id": pid,
                    "product_name": pname,
                    "category": cat,
                    "channel": chan,
                    "currency": "VND",
                    "quantity": qty,
                    "unit_price": price,
                    "line_revenue": rev,
                    "bronze_batch_id": "batch_33b",
                    "data_classification": "DEMO_SYNTHETIC_DATA",
                    "source_row_number": tx_seq,
                    "batch": "b33b",
                }
            )
            tx_seq += 1
            day_rev += rev
            day_qty += qty
            day_orders.add(order_id)

        # 1. SKU_SMOOTH across CH_Q1 and CH_Q3 every open day
        q1_orders_today = 3 + (2 if is_wknd else 0)
        for k in range(q1_orders_today):
            oid = f"ORD_{idx}_Q1_{k}"
            qty = int(4 + (idx % 7 == 5) * 3 + rng.integers(0, 3))
            _emit(
                order_id=oid,
                pid="SKU_SMOOTH",
                pname="Gạo thơm chủ lực",
                cat="Thực phẩm thiết yếu",
                chan="CH_Q1",
                qty=qty,
                price=45_000,
            )

        q3_orders_today = 2 + (1 if is_wknd else 0)
        for k in range(q3_orders_today):
            oid = f"ORD_{idx}_Q3_{k}"
            qty = int(3 + rng.integers(0, 3))
            _emit(
                order_id=oid,
                pid="SKU_SMOOTH",
                pname="Gạo thơm chủ lực",
                cat="Thực phẩm thiết yếu",
                chan="CH_Q3",
                qty=qty,
                price=45_000,
            )

        # 2. SKU_INTERMITTENT (~43% active days: active on Tue, Fri, Sat -> 3/7 = 42.8%, ADI ~2.33)
        if d.weekday() in (1, 4, 5):
            oid = f"ORD_{idx}_INT"
            qty = int(6 + rng.integers(0, 5))
            _emit(
                order_id=oid,
                pid="SKU_INTERMITTENT",
                pname="Gia vị đặc sản",
                cat="Thực phẩm thiết yếu",
                chan="CH_Q1",
                qty=qty,
                price=30_000,
            )

        # 3. SKU_LOW_COUNT (~14.3% active days: once every 7 days -> 40/280 days, 0.08 <= 0.143 < 0.25)
        if idx % 7 == 3:
            oid = f"ORD_{idx}_LOW"
            qty = int(5 + rng.integers(0, 3))
            _emit(
                order_id=oid,
                pid="SKU_LOW_COUNT",
                pname="Đồ hộp theo đợt",
                cat="Thực phẩm đóng hộp",
                chan="Kenh_Chung",
                qty=qty,
                price=60_000,
            )
        elif idx % 2 == 0:
            # Keep category 'Thực phẩm đóng hộp' dense while SKU_LOW_COUNT itself stays sparse
            oid = f"ORD_{idx}_CATFILL"
            _emit(
                order_id=oid,
                pid="SKU_CANNED_MAIN",
                pname="Cá hộp tiêu chuẩn",
                cat="Thực phẩm đóng hộp",
                chan="Kenh_Chung",
                qty=4,
                price=35_000,
            )

        # 4. SKU_ULTRA_SPARSE (only 7 active days out of 280 = 2.5% < 8% -> ABSTAIN)
        if idx in (10, 45, 90, 135, 180, 225, 265):
            oid = f"ORD_{idx}_ULTRA"
            _emit(
                order_id=oid,
                pid="SKU_ULTRA_SPARSE",
                pname="Hàng hiếm nhỏ giọt",
                cat="Thực phẩm đóng hộp",
                chan="Kenh_Chung",
                qty=2,
                price=90_000,
            )

        # 5. SKU_COLD_START (launched in last 40 days -> < 93d -> ABSTAIN cold_start)
        if idx >= total_days - 40 and (idx % 2 == 0):
            oid = f"ORD_{idx}_NEW"
            _emit(
                order_id=oid,
                pid="SKU_COLD_START",
                pname="Mặt hàng mới 40 ngày",
                cat="Thực phẩm thiết yếu",
                chan="CH_Q3",
                qty=3,
                price=25_000,
            )

        daily_rows.append(
            {
                "date": d,
                "revenue": day_rev,
                "order_count": len(day_orders),
                "quantity_sold": day_qty,
                "data_classification": "DEMO_SYNTHETIC_DATA",
                "silver_run_id": "srun_33b",
                "bronze_batch_id": "batch_33b",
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
    prod_df["silver_run_id"] = "srun_33b"
    prod_df["bronze_batch_id"] = "batch_33b"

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
    cat_df["silver_run_id"] = "srun_33b"
    cat_df["bronze_batch_id"] = "batch_33b"

    summary_df = pd.DataFrame(
        [
            {
                "period_start": daily_df["date"].min(),
                "period_end": daily_df["date"].max(),
                "total_revenue": int(daily_df["revenue"].sum()),
                "total_orders": int(daily_df["order_count"].sum()),
                "total_quantity_sold": int(daily_df["quantity_sold"].sum()),
                "total_valid_records": len(silver_df),
                "currency": "VND",
                "data_classification": "DEMO_SYNTHETIC_DATA",
                "silver_run_id": "srun_33b",
                "bronze_batch_id": "batch_33b",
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
        "gold_run_id": "gold_test_33b_v1",
        "silver_run_id": "srun_33b",
        "bronze_batch_id": "batch_33b",
        "gold_version_dir_relpath": gold_ver_rel,
        "silver_valid_parquet_relpath": silver_rel,
        "silver_rejected_parquet_relpath": None,
        "source_name": "synthetic_test_33b",
        "source_checksum_sha256": _sha(lh_dir / silver_rel),
        "data_classification": "DEMO_SYNTHETIC_DATA",
        "currency": "VND",
        "period_start": daily_df["date"].min().isoformat(),
        "period_end": daily_df["date"].max().isoformat(),
        "published_at": datetime.now(timezone.utc).isoformat(),
        "gold_checks_passed": True,
        "source_namespace": "test_ns_33b",
        "snapshot_id": "snap_test_33b",
        "snapshot_version": 1,
        "source_origin": "test",
        "data_fingerprint": f"fp_test_33b_{_sha(lh_dir / daily_rel)[:12]}",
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
        sales_default_namespace="test_ns_33b",
        lakehouse_dir=lh_dir,
        metadata_dir=meta_dir,
        quality_dir=qual_dir,
        forecast_models_dir=models_dir,
        analytics_source_mode="gold",
    )


def test_h30_causal_features_croston_sba_and_zero_future_leakage() -> None:
    assert FeatureEngineer.verify_causal_feature_specs(FEATURE_SPECS_INTERMITTENT_H14) == 14
    assert FeatureEngineer.verify_causal_feature_specs(FEATURE_SPECS_H30) == 28

    # Croston-SBA is 0 on all-zero windows and strictly positive & debiased on intermittent windows
    assert compute_causal_croston_sba(np.zeros(28)) == 0.0
    intermittent_win = np.array([0, 0, 10, 0, 0, 0, 10, 0, 0, 0, 10, 0, 0, 10], dtype=float)
    sba_val = compute_causal_croston_sba(intermittent_win, alpha=0.20)
    assert 0.5 < sba_val < 5.0

    # Perturbing future days > cutoff T must change 0.0 bits of X for H=30 across all 3 targets
    dates = [date(2026, 1, 1) + timedelta(days=i) for i in range(110)]
    base_df = pd.DataFrame(
        {
            "date": dates,
            "revenue": [1_200_000 + (i % 7) * 50_000 for i in range(110)],
            "quantity": [0 if i % 3 == 0 else 15 + (i % 5) for i in range(110)],
            "order_count": [0 if i % 3 == 0 else 8 + (i % 4) for i in range(110)],
        }
    )
    pert_df = base_df.copy()
    pert_df.loc[55:, ["revenue", "quantity", "order_count"]] = 888_888_888

    for target_col in ("revenue", "quantity", "order_count"):
        X_base, Y_base, cut_base = FeatureEngineer.build_direct_forecasting_dataset(
            base_df,
            horizon=30,
            min_history_required=28,
            target_col=target_col,
            specs=FEATURE_SPECS_H30,
        )
        X_pert, _, cut_pert = FeatureEngineer.build_direct_forecasting_dataset(
            pert_df,
            horizon=30,
            min_history_required=28,
            target_col=target_col,
            specs=FEATURE_SPECS_H30,
        )
        assert Y_base.shape[1] == 30
        safe_rows = [i for i, dt in enumerate(cut_base) if dt.date() <= dates[54]]
        assert len(safe_rows) == 28  # indices 27..54 inclusive
        assert cut_base[:28] == cut_pert[:28]
        pd.testing.assert_frame_equal(X_base.iloc[safe_rows], X_pert.iloc[safe_rows])

        # Verify vectorized dataset matches row-by-row extract_features_at_cutoff bit-for-bit
        row0_manual = FeatureEngineer.extract_features_at_cutoff(
            base_df[target_col],
            pd.to_datetime(base_df["date"]),
            cutoff_idx=27,
            specs=FEATURE_SPECS_H30,
        )
        for col_name, val in row0_manual.items():
            assert np.isclose(float(X_base.iloc[0][col_name]), val, rtol=1e-12)

        sba_preds = CrostonSBAForecaster(horizon=30).predict(X_base.iloc[:4])
        assert sba_preds.shape == (4, 30)
        assert np.all(sba_preds >= 0.0)


def test_h30_chronological_embargo_and_overlapping_cell_accounting() -> None:
    dates = [date(2025, 1, 1) + timedelta(days=i) for i in range(360)]
    rng = np.random.default_rng(33)
    df = pd.DataFrame(
        {
            "date": dates,
            "order_count": [
                int(45 + (d.weekday() in (5, 6)) * 15 + rng.integers(-4, 5))
                for d in dates
            ],
        }
    )
    X, Y, cutoffs = FeatureEngineer.build_direct_forecasting_dataset(
        df,
        horizon=30,
        min_history_required=28,
        target_col="order_count",
        specs=FEATURE_SPECS_H30,
    )
    exp_plans, _ = plan_chronological_folds(
        cutoffs,
        horizon=30,
        strategy="expanding",
        max_folds=4,
        fold_eval_origins=14,
        min_train_origins=30,
    )
    assert len(exp_plans) == 4
    bt = MultiWindowBacktester.run_suite(
        X,
        Y,
        cutoffs,
        horizon=30,
        strategy="expanding",
        max_folds=4,
        fold_eval_origins=14,
        min_train_origins=30,
        hgbr_max_iter=20,
        include_intermittent_baseline=True,
    )
    for fold in bt.folds:
        assert fold.embargo_days == 30
        assert fold.train_target_end < fold.eval_origin_start
        assert fold.origin_count == 14
        assert fold.evaluated_cells == 420  # 14 * 30
        assert fold.distinct_target_dates == 43  # 14 + 30 - 1
        assert fold.overlapping_target_cells == 377  # 420 - 43


def test_sku_regimes_low_count_policy_missing_day_guard_and_non_decomposition(
    tmp_path: Path,
) -> None:
    # 1. Missing store day WITHOUT calendar evidence must NOT be silently filled with zero
    gap_settings = _build_synthetic_lakehouse_33b(
        tmp_path / "with_gap",
        total_days=120,
        drop_dates={date(2026, 2, 15)},
    )
    gap_snap = pin_active_snapshot(gap_settings)
    with pytest.raises(ValueError, match="ngày thiếu chưa có bằng chứng lịch nghỉ"):
        extract_snapshot_series_catalog(gap_snap, settings=gap_settings)

    # 2. Full 280-day SKU + overall + category suite across H=7, 14, 30 and revenue/quantity/order_count
    settings = _build_synthetic_lakehouse_33b(tmp_path / "clean_280", total_days=280)
    assert SPLIT_CONFIG_BY_HORIZON[30].minimum_required_days == 231

    res = run_scoped_forecast_suite(
        settings=settings,
        scopes=("overall", "category", "product"),
        horizons=(7, 14, 30),
        targets=("revenue", "quantity", "order_count"),
        products_filter=[
            "SKU_SMOOTH",
            "SKU_INTERMITTENT",
            "SKU_LOW_COUNT",
            "SKU_ULTRA_SPARSE",
            "SKU_COLD_START",
        ],
        max_folds=3,
        hgbr_max_iter=20,
        max_workers=2,
    )
    # Ready series in this filtered run:
    # - overall (1) + 2 categories (2) + SKU_SMOOTH, SKU_INTERMITTENT, SKU_LOW_COUNT (3) = 6 series * 3 targets * 3 horizons = 54 READY slots
    # Insufficient series:
    # - SKU_ULTRA_SPARSE (1) + SKU_COLD_START (1) = 2 series * 3 targets * 3 horizons = 18 INSUFFICIENT slots
    assert res["trained_in_this_run"] == 54
    assert res["insufficient_in_this_run"] == 18

    repo = ScopedForecastRepository(settings=settings)
    caps = repo.get_capabilities()
    by_sku = {p.product_id: p for p in caps.products}

    # The nightly run keeps to the products that earn the most
    limited = run_scoped_forecast_suite(
        settings=_build_synthetic_lakehouse_33b(tmp_path / "limited", total_days=120),
        scopes=("product",),
        horizons=(7,),
        targets=("revenue",),
        products_limit=2,
        max_folds=2,
        hgbr_max_iter=5,
        activate_immediately=False,
    )
    assert limited["trained_in_this_run"] + limited["insufficient_in_this_run"] == 2

    assert by_sku["SKU_SMOOTH"].demand_regime in ("smooth", "erratic")
    assert by_sku["SKU_SMOOTH"].policy_mode == "full_competition"
    assert by_sku["SKU_SMOOTH"].readiness_h30 == DataReadinessStatus.READY
    assert by_sku["SKU_SMOOTH"].trained_h30_order_count is True

    assert by_sku["SKU_INTERMITTENT"].demand_regime in ("intermittent", "lumpy")
    assert by_sku["SKU_INTERMITTENT"].policy_mode == "intermittent_and_ml_competition"
    assert by_sku["SKU_INTERMITTENT"].adi is not None and by_sku["SKU_INTERMITTENT"].adi >= 1.32

    # Low-count sparse SKU (14.3% nonzero): READY via baseline_only_sparse (abstains from ML!)
    assert by_sku["SKU_LOW_COUNT"].demand_regime == "low_count_sparse"
    assert by_sku["SKU_LOW_COUNT"].policy_mode == "baseline_only_sparse"
    assert by_sku["SKU_LOW_COUNT"].readiness_h30 == DataReadinessStatus.READY

    ev_low = repo.get_scoped_evaluation(
        scope_type="product",
        product_id="SKU_LOW_COUNT",
        target_metric="quantity",
        horizon=30,
    )
    assert ev_low.policy_mode == "baseline_only_sparse"
    assert ev_low.champion_is_ml is False
    assert all(c.model_family == "baseline" for c in ev_low.holdout_candidates)
    assert any(c.model_type == "croston_sba" for c in ev_low.holdout_candidates)
    assert ev_low.holdout_window.cal_origins == 20
    assert ev_low.holdout_window.test_origins == 20
    assert ev_low.holdout_window.evaluated_cells == 600  # 20 * 30
    assert ev_low.holdout_window.overlapping_target_cells == 551  # 600 - 49

    # Ultra-sparse & Cold-start SKUs abstain honestly (no pre-launch zero padding!)
    assert by_sku["SKU_ULTRA_SPARSE"].policy_mode == "abstain_ultra_sparse"
    assert by_sku["SKU_ULTRA_SPARSE"].readiness_h7 == DataReadinessStatus.INSUFFICIENT_DATA

    assert by_sku["SKU_COLD_START"].demand_regime == "cold_start"
    assert by_sku["SKU_COLD_START"].policy_mode == "abstain_cold_start"
    assert by_sku["SKU_COLD_START"].pre_introduction_days >= 240
    assert by_sku["SKU_COLD_START"].observed_in_life_days <= 40
    fc_cold = repo.get_scoped_latest(
        scope_type="product",
        product_id="SKU_COLD_START",
        target_metric="quantity",
        horizon=7,
    )
    assert fc_cold.status == "INSUFFICIENT_DATA"
    assert fc_cold.predictions == []

    # 3. Verify cutoff date pinning, nominal coverage from artifact, no H7->H30 relabeling,
    #    and independent target/SKU forecasts (not proportional revenue-share division!)
    fc_ov_rev_30 = repo.get_scoped_latest(
        scope_type="overall", target_metric="revenue", horizon=30
    )
    fc_ov_ord_30 = repo.get_scoped_latest(
        scope_type="overall", target_metric="order_count", horizon=30
    )
    fc_sku_rev_30 = repo.get_scoped_latest(
        scope_type="product",
        product_id="SKU_SMOOTH",
        target_metric="revenue",
        horizon=30,
    )
    fc_sku_qty_30 = repo.get_scoped_latest(
        scope_type="product",
        product_id="SKU_SMOOTH",
        target_metric="quantity",
        horizon=30,
    )
    assert fc_ov_rev_30.protocol_version == PROTOCOL_VERSION_H30_V2
    assert fc_ov_ord_30.unit_code == "ORDERS"
    assert len(fc_ov_rev_30.predictions) == 30
    assert len(fc_ov_ord_30.predictions) == 30
    assert fc_ov_rev_30.cutoff_date == date(2026, 1, 1) + timedelta(days=279)
    assert fc_ov_rev_30.forecast_start_date == fc_ov_rev_30.cutoff_date + timedelta(days=1)
    assert fc_ov_rev_30.forecast_end_date == fc_ov_rev_30.cutoff_date + timedelta(days=30)
    assert fc_ov_rev_30.interval_status == IntervalStatus.CALIBRATED
    assert fc_ov_rev_30.nominal_coverage == 0.80

    # Non-decomposition checks:
    # SKU_SMOOTH has constant unit_price 45,000 in synthetic data, yet independent rounded/calibrated
    # predictions & models are trained on separate target series (and SKU share != constant fraction of overall)
    hist_share = by_sku["SKU_SMOOTH"].total_revenue_vnd / sum(
        p.total_revenue_vnd for p in caps.products
    )
    naive_share_alloc = [
        int(round(p.predicted_value * hist_share)) for p in fc_ov_rev_30.predictions
    ]
    actual_sku_preds = [p.predicted_value for p in fc_sku_rev_30.predictions]
    assert actual_sku_preds != naive_share_alloc
    assert fc_sku_qty_30.model_id != fc_sku_rev_30.model_id


@pytest.mark.postgres_integration
def test_store_forecast_calendar_evidence_and_scoped_branch_isolation_postgres(
    tmp_path: Path,
) -> None:
    raw_test_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not raw_test_url:
        pytest.fail("TEST_DATABASE_URL is required for PostgreSQL FORECAST-33B integration test.")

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

        closed_holiday = date(2026, 5, 1)
        base_lh = _build_synthetic_lakehouse_33b(
            tmp_path,
            total_days=260,
            drop_dates={closed_holiday},
        )
        test_settings = Settings(
            api_env="development",
            sales_default_namespace="test_ns_33b",
            lakehouse_dir=base_lh.lakehouse_dir,
            metadata_dir=base_lh.metadata_dir,
            quality_dir=base_lh.quality_dir,
            forecast_models_dir=base_lh.forecast_models_dir,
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
                    username="admin_33b",
                    password="AdminPassword#2026!",
                    display_name="Admin 33B",
                )
                admin_user.must_change_password = False

                # Register org-wide CLOSED holiday evidence for 2026-05-01 so missing store day is evidenced!
                db.add(
                    OrgBusinessCalendarDay(
                        public_id="cal_holiday_0501",
                        source_namespace="test_ns_33b",
                        location_id=None,
                        calendar_date=closed_holiday,
                        day_status="HOLIDAY",
                        label="Nghỉ lễ Quốc tế Lao động",
                    )
                )

                loc_q1 = OrgLocation(
                    public_id="loc_q1_33b",
                    source_namespace="test_ns_33b",
                    location_code="CN_Q1",
                    location_name="Chi nhánh Quận 1",
                    location_type="STORE",
                    status="ACTIVE",
                    is_system_unknown=False,
                )
                loc_q3 = OrgLocation(
                    public_id="loc_q3_33b",
                    source_namespace="test_ns_33b",
                    location_code="CN_Q3",
                    location_name="Chi nhánh Quận 3",
                    location_type="STORE",
                    status="ACTIVE",
                    is_system_unknown=False,
                )
                loc_wh = OrgLocation(
                    public_id="loc_wh_33b",
                    source_namespace="test_ns_33b",
                    location_code="KHO_TT",
                    location_name="Kho Trung Tâm",
                    location_type="WAREHOUSE",
                    status="ACTIVE",
                    is_system_unknown=False,
                )
                db.add_all([loc_q1, loc_q3, loc_wh])
                db.flush()

                # Verify CH_Q1 -> loc_q1_33b and CH_Q3 -> loc_q3_33b, leave loc_wh_33b unmapped
                db.add_all(
                    [
                        OrgChannelLocationMapping(
                            public_id="map_q1_33b",
                            source_namespace="test_ns_33b",
                            legacy_channel="CH_Q1",
                            location_id=loc_q1.id,
                            mapping_status="VERIFIED",
                            confidence_basis="ADMIN_VERIFIED",
                        ),
                        OrgChannelLocationMapping(
                            public_id="map_q3_33b",
                            source_namespace="test_ns_33b",
                            legacy_channel="CH_Q3",
                            location_id=loc_q3.id,
                            mapping_status="VERIFIED",
                            confidence_basis="ADMIN_VERIFIED",
                        ),
                    ]
                )
                db.commit()
        finally:
            seed_engine.dispose()

        app.dependency_overrides[get_settings] = lambda: test_settings
        with TestClient(app) as client:
            def _login(u: str, p: str) -> dict[str, str]:
                r = client.post("/api/v1/auth/login", json={"username": u, "password": p})
                assert r.status_code == 200, r.text
                return {"Authorization": f"Bearer {r.json()['access_token']}"}

            admin_h = _login("admin_33b", "AdminPassword#2026!")

            for uname, role_name in (
                ("mgr_q1", "manager"),
                ("viewer_no_loc", "viewer"),
            ):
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
                        text(
                            "UPDATE auth_users SET must_change_password = false, location_access_mode = 'SCOPED' "
                            "WHERE username IN ('mgr_q1', 'viewer_no_loc')"
                        )
                    )
                    mgr_id = int(
                        db.execute(
                            text("SELECT id FROM auth_users WHERE username = 'mgr_q1'")
                        ).scalar_one()
                    )
                    q1_db_id = int(
                        db.execute(
                            text("SELECT id FROM org_locations WHERE public_id = 'loc_q1_33b'")
                        ).scalar_one()
                    )
                    db.add(
                        UserLocationMembership(
                            user_id=mgr_id,
                            location_id=q1_db_id,
                            source_namespace="test_ns_33b",
                        )
                    )
                    db.commit()
            finally:
                scope_engine.dispose()

            mgr_q1_h = _login("mgr_q1", "TempPassword#2026!")
            no_loc_h = _login("viewer_no_loc", "TempPassword#2026!")

            # 0-location SCOPED user rejected everywhere with 403
            assert client.get("/api/v1/forecast/capabilities", headers=no_loc_h).status_code == 403

            # Admin triggers location + SKU + overall training across 7, 14, 30 and revenue/quantity/order_count
            r_tr = client.post(
                "/api/v1/forecast/scoped/train",
                headers=admin_h,
                json={
                    "scopes": ["overall", "product", "location"],
                    "horizons": [7, 14, 30],
                    "targets": ["revenue", "quantity", "order_count"],
                    "product_ids": ["SKU_SMOOTH", "SKU_COLD_START"],
                    "location_ids": ["loc_q1_33b", "loc_q3_33b", "loc_wh_33b"],
                },
            )
            assert r_tr.status_code == 202
            worker = PlatformJobWorker(lambda: test_settings)
            assert worker.run_once(test_settings) is True

            # Verify calendar_closed_zero_days == 1 and unmapped warehouse == NOT_READY
            admin_caps = client.get("/api/v1/forecast/capabilities", headers=admin_h).json()
            assert admin_caps["calendar_closed_zero_days"] == 1
            by_loc_admin = {loc["location_id"]: loc for loc in admin_caps["locations"]}
            assert by_loc_admin["loc_q1_33b"]["mapping_verified"] is True
            assert by_loc_admin["loc_q1_33b"]["readiness_h30"] == "READY"
            assert by_loc_admin["loc_q1_33b"]["calendar_closed_zero_days"] == 1
            assert by_loc_admin["loc_wh_33b"]["mapping_verified"] is False
            assert by_loc_admin["loc_wh_33b"]["readiness_h7"] == "NOT_READY"

            # SCOPED manager mgr_q1:
            # - Sees ONLY loc_q1_33b in capabilities (zero leakage of loc_q3_33b, products, categories, or store totals)
            mgr_caps = client.get("/api/v1/forecast/capabilities", headers=mgr_q1_h)
            assert mgr_caps.status_code == 200
            mbody = mgr_caps.json()
            assert mbody["location_access_mode"] == "SCOPED"
            assert mbody["supported_scopes"] == ["location"]
            assert [x["location_id"] for x in mbody["locations"]] == ["loc_q1_33b"]
            assert mbody["categories"] == []
            assert mbody["products"] == []
            assert mbody["store_observed_days"] == 0

            # - Allowed (200 OK) on own branch loc_q1_33b for H=30 order_count & revenue!
            r_own = client.get(
                "/api/v1/forecast/scoped/latest?scope_type=location&location_id=loc_q1_33b&target_metric=order_count&horizon=30",
                headers=mgr_q1_h,
            )
            assert r_own.status_code == 200
            own_fc = r_own.json()
            assert own_fc["status"] == "READY"
            assert own_fc["unit_code"] == "ORDERS"
            assert len(own_fc["predictions"]) == 30
            assert own_fc["calendar_closed_zero_days"] == 1

            r_own_ev = client.get(
                "/api/v1/forecast/scoped/evaluation?scope_type=location&location_id=loc_q1_33b&target_metric=order_count&horizon=30",
                headers=mgr_q1_h,
            )
            assert r_own_ev.status_code == 200
            assert len(r_own_ev.json()["covariate_availability"]) >= 4

            # - The figure to compare with is what was really sold in the same number of days just before
            history = [point["actual_value"] for point in own_fc["historical_context"]]
            assert len(history) == 30 and own_fc["previous_total_value"] == sum(history)
            assert own_fc["change_pct"] == round(
                (own_fc["total_predicted_value"] - sum(history)) / sum(history) * 100, 2
            )

            # - The store comparison: every store that sells for the admin, the own store only for the manager
            choices = "/api/v1/forecast/scoped/choices?target_metric=revenue&horizon=7"
            seen = client.get(choices, headers=admin_h).json()
            assert seen["suite_status"] == "READY" and seen["covers_all_locations"] is True
            assert [item["location_id"] for item in seen["branches"]] == ["loc_q1_33b", "loc_q3_33b"]
            week = client.get(
                "/api/v1/forecast/scoped/latest?scope_type=location&location_id=loc_q3_33b&horizon=7", headers=admin_h
            ).json()
            assert len(week["historical_context"]) == 28
            assert seen["branches"][1]["total_predicted_value"] == week["total_predicted_value"]
            assert seen["branches"][1]["change_pct"] == week["change_pct"] is not None
            assert [item["product_id"] for item in seen["products"]] == ["SKU_SMOOTH"], "only what has a forecast"
            own = client.get(choices, headers=mgr_q1_h).json()
            assert [item["location_id"] for item in own["branches"]] == ["loc_q1_33b"]
            assert own["covers_all_locations"] is False and own["categories"] == [] and own["products"] == []
            assert client.get(choices, headers=no_loc_h).status_code == 403

            # - Blocked (403 LOCATION_ACCESS_DENIED) on other branch loc_q3_33b, overall, category, and product!
            for forbidden_url in (
                "/api/v1/forecast/scoped/latest?scope_type=location&location_id=loc_q3_33b&horizon=7",
                "/api/v1/forecast/scoped/latest?scope_type=overall&horizon=7",
                "/api/v1/forecast/scoped/latest?scope_type=product&product_id=SKU_SMOOTH&horizon=7",
                "/api/v1/forecast/scoped/evaluation?scope_type=location&location_id=loc_q3_33b&horizon=7",
            ):
                r_forb = client.get(forbidden_url, headers=mgr_q1_h)
                assert r_forb.status_code == 403
                assert r_forb.json()["error_code"] == "LOCATION_ACCESS_DENIED"

            # - Dashboard snapshot capture for mgr_q1 on permitted loc_q1_33b includes aligned branch forecast!
            r_snap = client.post(
                "/api/v1/dashboard/snapshots",
                headers=mgr_q1_h,
                json={
                    "snapshot_title": "Bản chụp Chi nhánh Quận 1",
                    "widgets": [{"widget_id": "forecast_summary", "size": "third", "visible": True}],
                    "filters": {"location_id": "loc_q1_33b", "grain": "day"},
                    "share_mode": "PRIVATE",
                },
            )
            assert r_snap.status_code == 201, r_snap.text
            snap_fc = r_snap.json()["captured_widgets"]["forecast_summary"]
            assert snap_fc["available"] is True
            assert snap_fc["scope_type"] == "location"
            assert snap_fc["location_id"] == "loc_q1_33b"

            # - Changing verified channel mapping invalidates stale branch slot with SOURCE_MISMATCH!
            drift_engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
            try:
                with Session(drift_engine) as db:
                    q1_id = int(
                        db.execute(
                            text("SELECT id FROM org_locations WHERE public_id = 'loc_q1_33b'")
                        ).scalar_one()
                    )
                    db.execute(
                        text(
                            "UPDATE org_channel_location_mappings SET location_id = :lid WHERE public_id = 'map_q3_33b'"
                        ),
                        {"lid": q1_id},
                    )
                    db.commit()
            finally:
                drift_engine.dispose()

            r_stale_loc = client.get(
                "/api/v1/forecast/scoped/latest?scope_type=location&location_id=loc_q1_33b&target_metric=revenue&horizon=7",
                headers=mgr_q1_h,
            )
            assert r_stale_loc.status_code == 200
            assert r_stale_loc.json()["status"] == "SOURCE_MISMATCH"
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
