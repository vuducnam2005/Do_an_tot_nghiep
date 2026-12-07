"""Regression tests verifying ML forecasting methodology, leakage guards, and data contracts."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from app.core.config import Settings
from app.ml.artifacts import ModelArtifactManager
from app.ml.baselines import MovingAverageForecaster, NaiveForecaster, SeasonalNaiveForecaster
from app.ml.dataset import ForecastingDatasetBuilder
from app.ml.evaluation import (
    CALIBRATION_METHOD,
    calibrate_prediction_intervals,
    compare_models,
    compute_metrics,
    evaluate_interval_coverage,
)
from app.ml.features import FeatureEngineer
from app.ml.schemas import (
    PROTOCOL_VERSION,
    DataReadinessStatus,
    EvaluationDetailResponse,
    ForecastPoint,
    ForecastResponse,
    HistoricalContextPoint,
    IntervalStatus,
    ModelMetadata,
    ModelStatus,
    ModelType,
)
from app.ml.split import DEFAULT_SPLIT_CONFIG, TimeSeriesDataSplitter
from app.ml.training import run_training_pipeline


def _make_daily_df(values: list[int], start: date = date(2026, 1, 1)) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "date": [start + timedelta(days=i) for i in range(len(values))],
            "revenue": values,
        }
    )


def test_seasonal_naive_exact_7_step_nonlinear_series() -> None:
    warmup_prefix = [10] * 7
    last_week = [100, 200, 400, 800, 1600, 3200, 6400]
    future_targets = [999] * 7
    df = _make_daily_df(warmup_prefix + last_week + future_targets)

    X, _, _ = FeatureEngineer.build_direct_forecasting_dataset(
        df, horizon=7, min_history_required=14
    )
    preds = SeasonalNaiveForecaster().predict(X.iloc[[0]], horizon=7)
    np.testing.assert_allclose(preds[0], np.array(last_week, dtype=float))

    naive_preds = NaiveForecaster().predict(X.iloc[[0]], horizon=7)
    np.testing.assert_allclose(naive_preds[0], np.full(7, 6400.0))

    ma_preds = MovingAverageForecaster().predict(X.iloc[[0]], horizon=7)
    np.testing.assert_allclose(ma_preds[0], np.full(7, float(np.mean(last_week))))


def test_features_invariant_to_future_mutations_and_rejects_short_cutoff() -> None:
    base_values = [1_000_000 + i * 10_000 for i in range(40)]
    mutated_values = list(base_values)
    for idx in range(20, 40):
        mutated_values[idx] = 999_999_999

    df_base = _make_daily_df(base_values)
    df_mut = _make_daily_df(mutated_values)

    X_base, _, dates_base = FeatureEngineer.build_direct_forecasting_dataset(df_base, horizon=7)
    X_mut, _, dates_mut = FeatureEngineer.build_direct_forecasting_dataset(df_mut, horizon=7)

    assert dates_base[:7] == dates_mut[:7]
    pd.testing.assert_frame_equal(X_base.iloc[:7], X_mut.iloc[:7])

    with pytest.raises(ValueError, match="cutoff_idx >= 13"):
        FeatureEngineer.extract_features_at_cutoff(
            df_base["revenue"], pd.to_datetime(df_base["date"]), cutoff_idx=12
        )


def test_target_aware_split_enforces_embargo_on_target_dates() -> None:
    df = _make_daily_df([1_000_000 + i * 5_000 for i in range(93)])
    X, Y, cutoff_dates = FeatureEngineer.build_direct_forecasting_dataset(
        df, horizon=7, min_history_required=14
    )
    split = TimeSeriesDataSplitter.split(X, Y, cutoff_dates)

    assert max(split.target_dates_train) < min(split.dates_val)
    assert max(split.target_dates_val) < min(split.dates_cal)
    assert max(split.target_dates_cal) < min(split.dates_test)
    assert split.dropped_boundary_origins == 21
    assert len(split.dates_train) == 10
    assert len(split.dates_val) == 14
    assert len(split.dates_cal) == 14
    assert len(split.dates_test) == 14

    # Sentinel target near boundary must never appear in later split
    assert max(split.target_dates_train) == pd.Timestamp("2026-01-30")
    assert min(split.dates_val) == pd.Timestamp("2026-01-31")


def test_readiness_matches_target_aware_split_threshold() -> None:
    empty_df = pd.DataFrame(columns=["date", "revenue"])
    st_empty, _, days_empty = ForecastingDatasetBuilder.evaluate_readiness(empty_df)
    assert st_empty == DataReadinessStatus.NOT_READY
    assert days_empty == 0

    df_30 = _make_daily_df([1_000_000] * 30)
    status_30, _, days_30 = ForecastingDatasetBuilder.evaluate_readiness(df_30)
    assert status_30 == DataReadinessStatus.INSUFFICIENT_DATA
    assert days_30 == 30

    df_92 = _make_daily_df([1_000_000] * 92)
    status_92, _, days_92 = ForecastingDatasetBuilder.evaluate_readiness(df_92)
    assert status_92 == DataReadinessStatus.INSUFFICIENT_DATA
    assert days_92 == 92

    df_93 = _make_daily_df([1_000_000] * 93)
    status_93, _, days_93 = ForecastingDatasetBuilder.evaluate_readiness(df_93)
    assert status_93 == DataReadinessStatus.READY
    assert days_93 == 93
    assert DEFAULT_SPLIT_CONFIG.minimum_required_days == 93


def test_metrics_validation_wape_zero_and_hand_calculated_values() -> None:
    # Hand-calculated 2x2: y_true = [[100, 0], [300, 0]], y_pred = [[80, 20], [350, 0]]
    # abs_diff = [[20, 20], [50, 0]], sum(|err|) = 90, mean = 22.5, rmse = sqrt((400+400+2500+0)/4)=sqrt(825)=28.72
    # total_true = 400 => wape = 90/400 = 0.225
    # non_zero actuals = [100, 300] (2 valid, 2 skipped), pct_errs = [0.2, 50/300=0.166667] => mape = 18.33%
    yt = np.array([[100.0, 0.0], [300.0, 0.0]])
    yp = np.array([[80.0, 20.0], [350.0, 0.0]])
    m = compute_metrics(yt, yp, date(2026, 1, 1), date(2026, 1, 2))
    assert m.mae == 22.5
    assert m.rmse == round(float(np.sqrt(825.0)), 2)
    assert m.wape == 0.225
    assert m.mape_valid_count == 2
    assert m.mape_skipped_count == 2
    assert m.mape == 18.33
    assert m.horizon_step_metrics[0].wape == 70 / 400
    assert m.horizon_step_metrics[1].wape is None

    # All-zero actual => wape is None even when prediction is 0
    y_true_zero = np.zeros((2, 3), dtype=float)
    m_zero = compute_metrics(y_true_zero, np.zeros((2, 3), dtype=float), date(2026, 1, 1), date(2026, 1, 2))
    assert m_zero.wape is None
    assert m_zero.mape is None
    assert all(sm.wape is None for sm in m_zero.horizon_step_metrics)

    # Invalid shape / NaN / inf rejected
    with pytest.raises(ValueError):
        compute_metrics(np.array([[1.0, np.nan]]), np.array([[1.0, 1.0]]), date(2026, 1, 1), date(2026, 1, 1))
    with pytest.raises(ValueError):
        compute_metrics(np.array([[1.0, 2.0]]), np.array([[1.0]]), date(2026, 1, 1), date(2026, 1, 1))


def test_validation_champion_preserved_on_test_table() -> None:
    class _ConstModel:
        def __init__(self, val: float) -> None:
            self.val = val

        def predict(self, X: pd.DataFrame) -> np.ndarray:
            return np.full((len(X), 2), self.val, dtype=float)

    X_eval = pd.DataFrame({"lag_1": [10.0, 10.0]})
    Y_eval = pd.DataFrame({"y_step_1": [200.0, 200.0], "y_step_2": [200.0, 200.0]})
    dates = [pd.Timestamp("2026-03-01"), pd.Timestamp("2026-03-02")]

    candidates = {
        "naive": ("Naive", _ConstModel(50.0)),
        "ridge": ("Ridge", _ConstModel(100.0)),
        "hist_gradient_boosting": ("HGB", _ConstModel(200.0)),
    }
    table, best_id, _ = compare_models(
        candidates,
        X_eval,
        Y_eval,
        dates,
        champion_model_id="ridge",
    )
    assert best_id == "ridge"
    champ_rows = [row for row in table if row.is_champion]
    assert len(champ_rows) == 1
    assert champ_rows[0].model_type == "ridge"
    hgb_row = next(row for row in table if row.model_type == "hist_gradient_boosting")
    assert hgb_row.model_family == "ml"
    assert hgb_row.selection_role == "candidate"


def test_calibration_and_coverage_hand_calculated() -> None:
    class _ConstModel:
        def __init__(self, val: float) -> None:
            self.val = val

        def predict(self, X: pd.DataFrame) -> np.ndarray:
            return np.full((len(X), 2), self.val, dtype=float)

    model = _ConstModel(100.0)
    # 5 cal origins, residuals step1: [10, 20, 30, 40, 50], step2: [5, 5, 5, 5, 5]
    # q_level = ceil(6 * 0.8) / 5 = 5 / 5 = 1.0 => half_widths = [50.0, 5.0]
    X_cal = pd.DataFrame({"lag_1": [1.0] * 5})
    Y_cal = pd.DataFrame({
        "y_step_1": [110.0, 120.0, 70.0, 140.0, 50.0],
        "y_step_2": [105.0, 95.0, 105.0, 95.0, 105.0],
    })
    half_widths, status, method, n_cal = calibrate_prediction_intervals(
        model, X_cal, Y_cal, nominal_level=0.80
    )
    assert status == IntervalStatus.CALIBRATED
    assert method == CALIBRATION_METHOD
    assert n_cal == 5
    assert half_widths == [50.0, 5.0]

    # 2 test origins:
    # step1 bounds [50, 150]: y=[150, 151] => 1/2 covered
    # step2 bounds [95, 105]: y=[100, 105] => 2/2 covered
    # overall coverage = 3 / 4 = 0.75
    X_test = pd.DataFrame({"lag_1": [1.0, 1.0]})
    Y_test = pd.DataFrame({"y_step_1": [150.0, 151.0], "y_step_2": [100.0, 105.0]})
    report = evaluate_interval_coverage(
        model, X_test, Y_test, half_widths=half_widths, nominal_level=0.80,
        interval_status=status, interval_method=method, calibration_sample_count=n_cal,
    )
    assert report.empirical_coverage == 0.75
    assert report.step_coverage[0].covered_count == 1
    assert report.step_coverage[1].covered_count == 2

    # Insufficient calibration origins (< 5) => UNAVAILABLE
    _, unavail_status, unavail_method, _ = calibrate_prediction_intervals(
        model, X_cal.iloc[:4], Y_cal.iloc[:4], nominal_level=0.80
    )
    assert unavail_status == IntervalStatus.UNAVAILABLE
    assert unavail_method is None


def test_csv_and_parquet_silver_rules_currency_and_missing_days(tmp_path: Path) -> None:
    # 1. Unsupported currency (GBP) rejected
    gbp_csv = tmp_path / "gbp.csv"
    gbp_csv.write_text(
        "order_id,order_date,product_id,product_name,quantity,unit_price,currency\n"
        "O1,2026-05-01,SKU1,Item 1,2,12.50,GBP\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="VND|GBP|tiền tệ"):
        ForecastingDatasetBuilder.load_from_csv(gbp_csv, data_classification="EXTERNAL_RESEARCH_DATA")

    # 2. Mixed currency rejected
    mixed_csv = tmp_path / "mixed.csv"
    mixed_csv.write_text(
        "order_id,order_date,product_id,product_name,quantity,unit_price,currency\n"
        "O1,2026-05-01,SKU1,Item 1,2,50000,VND\n"
        "O2,2026-05-01,SKU2,Item 2,1,10,GBP\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="trộn nhiều"):
        ForecastingDatasetBuilder.load_from_csv(mixed_csv, data_classification="EXTERNAL_RESEARCH_DATA")

    # 3. Silver rules: cancelled, duplicate, negative qty quarantined & reported; zero-price promo retained
    silver_csv = tmp_path / "silver_rules.csv"
    silver_csv.write_text(
        "order_id,order_date,product_id,product_name,quantity,unit_price,currency,order_status\n"
        "O1,2026-05-01,SKU1,Item 1,2,50000,VND,completed\n"
        "O1,2026-05-01,SKU1,Item 1,2,50000,VND,completed\n"
        "O2,2026-05-02,SKU2,Promo,1,0,VND,completed\n"
        "O3,2026-05-02,SKU3,Cancel,1,30000,VND,cancelled\n"
        "O4,2026-05-03,SKU4,Neg,-1,30000,VND,completed\n"
        "O5,2026-05-03,SKU5,Valid,3,10000,VND,completed\n",
        encoding="utf-8",
    )
    df_clean, report = ForecastingDatasetBuilder.load_from_csv_with_report(
        silver_csv, data_classification="REAL_DATA"
    )
    assert list(df_clean["revenue"]) == [100_000, 0, 30_000]
    assert report.data_classification == "REAL_DATA"
    assert report.rejected_row_count == 3
    assert report.excluded_cancelled_count == 1
    assert report.error_breakdown["DUPLICATE_LINE_ITEM"] == 1
    assert report.error_breakdown["CANCELLED_TRANSACTION"] == 1
    assert report.error_breakdown["NEGATIVE_QUANTITY_UNCONFIRMED_RETURN"] == 1
    assert report.warning_breakdown["ZERO_PRICE_PROMO_WARNING"] == 1

    # 4. Missing observation days rejected by default
    gap_csv = tmp_path / "gap.csv"
    gap_csv.write_text(
        "order_id,order_date,product_id,product_name,quantity,unit_price,currency\n"
        "O1,2026-05-01,SKU1,Item 1,2,50000,VND\n"
        "O2,2026-05-03,SKU1,Item 1,1,50000,VND\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="ngày thiếu"):
        ForecastingDatasetBuilder.load_from_csv(gap_csv, data_classification="REAL_DATA")

    # 5. Parquet SKU-level forecasting_dataset.parquet rejected; Gold daily_revenue.parquet with provenance accepted
    sku_pq = tmp_path / "forecasting_dataset.parquet"
    pq.write_table(
        pa.table({"date": [date(2026, 5, 1)], "product_id": ["SKU1"], "historical_revenue": [100_000]}),
        sku_pq,
    )
    with pytest.raises(ValueError, match="forecasting_dataset"):
        ForecastingDatasetBuilder.load_from_parquet(sku_pq)

    daily_pq = tmp_path / "daily_revenue.parquet"
    pq.write_table(
        pa.table(
            {
                "date": [date(2026, 5, 2), date(2026, 5, 1)],
                "revenue": [200_000, 100_000],
                "currency": ["VND", "VND"],
                "data_classification": ["DEMO_SYNTHETIC_DATA", "DEMO_SYNTHETIC_DATA"],
            }
        ),
        daily_pq,
    )
    loaded_pq = ForecastingDatasetBuilder.load_from_parquet(daily_pq)
    assert list(loaded_pq["revenue"]) == [100_000, 200_000]

    # 6. Duplicate dates in daily_revenue.parquet rejected
    dup_pq = tmp_path / "dup_daily.parquet"
    pq.write_table(
        pa.table(
            {
                "date": [date(2026, 5, 1), date(2026, 5, 1)],
                "revenue": [100_000, 200_000],
                "currency": ["VND", "VND"],
                "data_classification": ["DEMO_SYNTHETIC_DATA", "DEMO_SYNTHETIC_DATA"],
            }
        ),
        dup_pq,
    )
    with pytest.raises(ValueError, match="trùng lặp"):
        ForecastingDatasetBuilder.load_from_parquet(dup_pq)


def test_training_pipeline_selects_baseline_when_better_on_validation(tmp_path: Path) -> None:
    # Strictly repeating weekly cycle: Seasonal Naive achieves 0 error on validation & test!
    weekly_pattern = [1_000_000, 1_200_000, 900_000, 1_500_000, 2_000_000, 3_000_000, 2_800_000]
    csv_path = tmp_path / "periodic_100d.csv"
    lines = ["order_id,order_date,product_id,product_name,category,quantity,unit_price,currency"]
    start = date(2026, 1, 1)
    for i in range(100):
        d = (start + timedelta(days=i)).isoformat()
        rev = weekly_pattern[i % 7]
        lines.append(f"O-{i},{d},SKU1,Test Product,Đồ uống,1,{rev},VND")
    csv_path.write_text("\n".join(lines), encoding="utf-8")

    models_dir = tmp_path / "models_periodic"
    res = run_training_pipeline(
        source_path=csv_path,
        models_dir=models_dir,
        preferred_model="auto",
        data_classification="DEMO_SYNTHETIC_DATA",
    )
    assert res["status"] == "RELEASED"
    assert res["model_type"] == "seasonal_naive"

    eval_data = json.loads((models_dir / "latest_evaluation.json").read_text(encoding="utf-8"))
    assert eval_data["evaluation_window"]["protocol_version"] == PROTOCOL_VERSION
    assert eval_data["interval_calibration"]["status"] == "CALIBRATED"
    assert eval_data["interval_calibration"]["calibration_sample_count"] == 14
    assert eval_data["residual_analysis"]["mean_residual"] == 0.0


def test_training_pipeline_signed_mean_residual_and_calibration(tmp_path: Path) -> None:
    csv_path = tmp_path / "sales_100d.csv"
    lines = ["order_id,order_date,product_id,product_name,category,quantity,unit_price,currency"]
    start = date(2026, 1, 1)
    for i in range(100):
        d = (start + timedelta(days=i)).isoformat()
        qty = 2 + (i % 7)
        lines.append(f"O-{i},{d},SKU1,Test Product,Đồ uống,{qty},100000,VND")
    csv_path.write_text("\n".join(lines), encoding="utf-8")

    models_dir = tmp_path / "models_out"
    res = run_training_pipeline(
        source_path=csv_path,
        models_dir=models_dir,
        preferred_model="naive",
        data_classification="DEMO_SYNTHETIC_DATA",
    )
    assert res["status"] == "RELEASED"
    assert res["selection_mode"] == "preferred_override"

    eval_data = json.loads((models_dir / "latest_evaluation.json").read_text(encoding="utf-8"))
    naive_row = next(r for r in eval_data["comparison_table"] if r["model_type"] == "naive")
    assert eval_data["residual_analysis"]["mean_residual"] != naive_row["mae"]
    assert eval_data["evaluation_window"]["protocol_version"] == PROTOCOL_VERSION
    assert eval_data["interval_calibration"]["status"] == "CALIBRATED"
    assert eval_data["interval_calibration"]["calibration_sample_count"] == 14


def test_publish_run_outputs_failure_does_not_corrupt_active_pointer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mgr = ModelArtifactManager(models_dir=tmp_path / "models")
    old_meta = ModelMetadata(
        model_id="old_model",
        model_type=ModelType.NAIVE,
        display_name="Old Naive",
        protocol_version=PROTOCOL_VERSION,
        trained_at=pd.Timestamp("2026-01-01T00:00:00Z"),
        dataset_name="old.csv",
        dataset_checksum="old",
        total_days=100,
        train_days=37,
        val_days=14,
        cal_days=14,
        test_days=14,
        features_list=["lag_1"],
        metrics=compute_metrics(
            np.array([[100.0] * 7]), np.array([[100.0] * 7]), date(2026, 1, 1), date(2026, 1, 1)
        ),
        artifact_filename="old_model.joblib",
        artifact_checksum="",
        status=ModelStatus.RELEASED,
    )
    mgr.save_artifact(NaiveForecaster(), old_meta)
    old_ptr_content = (mgr.models_dir / "active_model.json").read_text(encoding="utf-8")

    new_meta = old_meta.model_copy(
        update={"model_id": "new_model", "artifact_filename": "new_model.joblib"}
    )
    fc = ForecastResponse(
        forecast_id="fc_new",
        model_id="new_model",
        model_type="naive",
        model_display_name="New Naive",
        generated_at=pd.Timestamp("2026-01-02T00:00:00Z"),
        cutoff_date=date(2026, 1, 1),
        forecast_start_date=date(2026, 1, 2),
        forecast_end_date=date(2026, 1, 8),
        total_forecast_revenue=700,
        interval_status=IntervalStatus.UNAVAILABLE,
        predictions=[
            ForecastPoint(step=h, date=date(2026, 1, 1) + timedelta(days=h), predicted_revenue=100)
            for h in range(1, 8)
        ],
        historical_context=[HistoricalContextPoint(date=date(2026, 1, 1), actual_revenue=100)],
        metrics_summary={"protocol_version": PROTOCOL_VERSION},
    )
    ev = EvaluationDetailResponse(
        model_id="new_model",
        model_type="naive",
        display_name="New Naive",
        comparison_table=[],
        step_metrics=[],
        evaluation_window={"protocol_version": PROTOCOL_VERSION},
        residual_analysis={},
        limitations=[],
        disclaimer="test",
    )

    from app.ml import artifacts as artifacts_mod

    orig_write = artifacts_mod._atomic_write_text

    def fail_on_active_ptr(target: Path, content: str) -> None:
        if target.name == "active_model.json":
            raise OSError("Simulated disk failure")
        orig_write(target, content)

    monkeypatch.setattr(artifacts_mod, "_atomic_write_text", fail_on_active_ptr)
    with pytest.raises(OSError, match="Simulated disk failure"):
        mgr.publish_run_outputs(NaiveForecaster(), new_meta, fc, ev)

    assert (mgr.models_dir / "active_model.json").read_text(encoding="utf-8") == old_ptr_content
    assert not (mgr.models_dir / "latest_forecast.json").exists()
    assert not (mgr.models_dir / "latest_evaluation.json").exists()


def test_r1_finite_sample_quantile_exact_order_statistic_and_k_gt_n() -> None:
    class _ZeroModel:
        def predict(self, X: pd.DataFrame) -> np.ndarray:
            return np.zeros((len(X), 2), dtype=float)

    model = _ZeroModel()
    # n=14, residuals [1..14] (shuffled in step 1, reversed with duplicates in step 2)
    # p=0.8 => k = ceil(15 * 0.8) = 12 => 12th smallest order statistic!
    step1 = np.array([10, 2, 14, 1, 8, 12, 5, 13, 3, 7, 11, 4, 9, 6], dtype=float)
    step2 = np.array([14, 14, 12, 12, 10, 10, 8, 8, 6, 6, 4, 4, 2, 2], dtype=float)
    X_cal = pd.DataFrame({"lag_1": np.ones(14)})
    Y_cal = pd.DataFrame({"y_step_1": step1, "y_step_2": step2})

    hw, status, _, n_cal = calibrate_prediction_intervals(model, X_cal, Y_cal, nominal_level=0.80)
    assert status == IntervalStatus.CALIBRATED
    assert n_cal == 14
    assert hw == [12.0, 12.0]

    # When k > n (e.g. n=5, nominal=0.90 => ceil(6*0.9)=6 > 5), must return UNAVAILABLE
    X_small = pd.DataFrame({"lag_1": np.ones(5)})
    Y_small = pd.DataFrame({
        "y_step_1": [10.0, 20.0, 30.0, 40.0, 50.0],
        "y_step_2": [5.0, 15.0, 25.0, 35.0, 45.0],
    })
    hw_unavail, status_unavail, method_unavail, n_small = calibrate_prediction_intervals(
        model, X_small, Y_small, nominal_level=0.90
    )
    assert status_unavail == IntervalStatus.UNAVAILABLE
    assert hw_unavail is None
    assert method_unavail is None
    assert n_small == 5

    # Boundary n=5, p=0.80 => ceil(6*0.8)=5 <= 5 => calibrated max order statistic
    hw_5, status_5, _, _ = calibrate_prediction_intervals(model, X_small, Y_small, nominal_level=0.80)
    assert status_5 == IntervalStatus.CALIBRATED
    assert hw_5 == [50.0, 45.0]

    # Boundary p outside (0, 1) raises ValueError
    for bad_p in (0.0, 1.0, -0.1):
        with pytest.raises(ValueError, match="nominal_level"):
            calibrate_prediction_intervals(model, X_small, Y_small, nominal_level=bad_p)


def test_r2_parquet_row_provenance_conflict_and_missing_metadata(tmp_path: Path) -> None:
    # 1. Parquet with row-level GBP + EXTERNAL_RESEARCH_DATA and NO manifest must reject GBP
    gbp_pq = tmp_path / "external_gbp.parquet"
    pq.write_table(
        pa.table(
            {
                "date": [date(2026, 5, 1), date(2026, 5, 2)],
                "revenue": [100, 200],
                "currency": ["GBP", "GBP"],
                "data_classification": ["EXTERNAL_RESEARCH_DATA", "EXTERNAL_RESEARCH_DATA"],
            }
        ),
        gbp_pq,
    )
    with pytest.raises(ValueError, match="GBP|VND"):
        ForecastingDatasetBuilder.load_from_parquet_with_report(gbp_pq)

    # 2. Parquet with row-level EXTERNAL_RESEARCH_DATA + VND must reject conflicting DEMO classification
    ext_vnd_pq = tmp_path / "external_vnd.parquet"
    pq.write_table(
        pa.table(
            {
                "date": [date(2026, 5, 1), date(2026, 5, 2)],
                "revenue": [100_000, 200_000],
                "currency": ["VND", "VND"],
                "data_classification": ["EXTERNAL_RESEARCH_DATA", "EXTERNAL_RESEARCH_DATA"],
            }
        ),
        ext_vnd_pq,
    )
    _, summary = ForecastingDatasetBuilder.load_from_parquet_with_report(ext_vnd_pq)
    assert summary.currency == "VND"
    assert summary.data_classification == "EXTERNAL_RESEARCH_DATA"

    with pytest.raises(ValueError, match="mâu thuẫn|conflict|EXTERNAL_RESEARCH_DATA"):
        ForecastingDatasetBuilder.load_from_parquet_with_report(
            ext_vnd_pq, data_classification="DEMO_SYNTHETIC_DATA"
        )

    # 3. Bare Parquet lacking provenance without explicit inputs must fail closed
    bare_pq = tmp_path / "bare.parquet"
    pq.write_table(pa.table({"date": [date(2026, 5, 1)], "revenue": [100_000]}), bare_pq)
    with pytest.raises(ValueError, match="provenance|currency|data_classification|thiếu"):
        ForecastingDatasetBuilder.load_from_parquet_with_report(bare_pq)


def test_r3_unknown_missing_day_policy_rejected_at_runtime(tmp_path: Path) -> None:
    gap_csv = tmp_path / "gap.csv"
    gap_csv.write_text(
        "order_id,order_date,product_id,product_name,quantity,unit_price,currency\n"
        "O1,2026-01-01,SKU1,Item 1,1,100,VND\n"
        "O2,2026-01-03,SKU1,Item 1,2,100,VND\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="missing_day_policy"):
        ForecastingDatasetBuilder.load_from_csv_with_report(
            gap_csv,
            missing_day_policy="TYPO",  # type: ignore[arg-type]
            data_classification="DEMO_SYNTHETIC_DATA",
        )
    with pytest.raises(ValueError, match="missing_day_policy"):
        ForecastingDatasetBuilder.load_from_csv_with_report(
            gap_csv,
            missing_day_policy=None,  # type: ignore[arg-type]
            data_classification="DEMO_SYNTHETIC_DATA",
        )


def test_r2_r3_exhaustive_provenance_corrupt_manifest_and_policy_edges(tmp_path: Path) -> None:
    # 1. Mixed row-level classification in Parquet -> rejected
    mix_cls_pq = tmp_path / "mixed_cls.parquet"
    pq.write_table(
        pa.table(
            {
                "date": [date(2026, 5, 1), date(2026, 5, 2)],
                "revenue": [100_000, 200_000],
                "currency": ["VND", "VND"],
                "data_classification": ["REAL_DATA", "DEMO_SYNTHETIC_DATA"],
            }
        ),
        mix_cls_pq,
    )
    with pytest.raises(ValueError, match="trộn nhiều phân loại"):
        ForecastingDatasetBuilder.load_from_parquet_with_report(mix_cls_pq)

    # 2. Corrupt Gold manifest must NOT be swallowed
    gold_dir = tmp_path / "lake" / "gold"
    meta_dir = tmp_path / "metadata"
    gold_dir.mkdir(parents=True)
    meta_dir.mkdir(parents=True)
    gold_daily = gold_dir / "daily_revenue.parquet"
    pq.write_table(
        pa.table(
            {
                "date": [date(2026, 5, 1), date(2026, 5, 2)],
                "revenue": [100_000, 200_000],
                "data_classification": ["DEMO_SYNTHETIC_DATA", "DEMO_SYNTHETIC_DATA"],
            }
        ),
        gold_daily,
    )
    bad_manifest = meta_dir / "published_gold_manifest.json"
    bad_manifest.write_text("{corrupt-json", encoding="utf-8")
    with pytest.raises(ValueError, match="Manifest Gold không hợp lệ"):
        ForecastingDatasetBuilder.load_from_parquet_with_report(gold_daily, manifest_path=bad_manifest)

    # 3. Manifest/row conflict rejected
    valid_manifest = meta_dir / "valid_manifest.json"
    valid_manifest.write_text(
        json.dumps(
            {
                "gold_run_id": "g1",
                "silver_run_id": "s1",
                "bronze_batch_id": "b1",
                "silver_valid_parquet_relpath": "silver/valid.parquet",
                "silver_rejected_parquet_relpath": "silver/rejected.parquet",
                "source_name": "real.csv",
                "source_checksum_sha256": "abc",
                "data_classification": "REAL_DATA",
                "currency": "VND",
                "period_start": "2026-05-01",
                "period_end": "2026-05-02",
                "published_at": "2026-05-03T00:00:00Z",
                "gold_checks_passed": True,
                "datasets": [
                    {
                        "dataset_name": "daily_revenue",
                        "parquet_relpath": "gold/daily_revenue.parquet",
                        "row_count": 2,
                        "schema_columns": ["date", "revenue"],
                        "status": "PUBLISHED",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Mâu thuẫn phân loại dữ liệu"):
        ForecastingDatasetBuilder.load_from_parquet_with_report(gold_daily, manifest_path=valid_manifest)

    # 4. Real Gold demo 14d built from data/demo_sales.csv remains valid and loads VND + DEMO_SYNTHETIC_DATA
    from app.core.config import DEFAULT_DATA_PATH
    from app.data_pipeline.aggregation.gold import build_and_publish_gold
    from app.data_pipeline.config import PipelinePaths
    from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
    from app.data_pipeline.transformation.silver import transform_bronze_to_silver

    demo_settings = Settings(
        data_source_path=DEFAULT_DATA_PATH,
        lakehouse_dir=tmp_path / "demo_lake",
        metadata_dir=tmp_path / "demo_meta",
        quality_dir=tmp_path / "demo_quality",
        analytics_source_mode="gold",
    )
    demo_paths = PipelinePaths.from_settings(demo_settings)
    demo_bronze = ingest_csv_to_bronze(source_path=DEFAULT_DATA_PATH, paths=demo_paths, force_new_batch=True)
    demo_silver = transform_bronze_to_silver(bronze=demo_bronze, paths=demo_paths, max_rejection_rate=0.0)
    build_and_publish_gold(bronze=demo_bronze, silver=demo_silver, paths=demo_paths)

    demo_df, demo_summary = ForecastingDatasetBuilder.load_configured_source(demo_settings)
    assert len(demo_df) == 14
    assert demo_summary.currency == "VND"
    assert demo_summary.data_classification == "DEMO_SYNTHETIC_DATA"

    # 5. CSV missing currency outside demo must fail closed unless explicit expected_currency="VND"
    no_curr_csv = tmp_path / "external_no_curr.csv"
    no_curr_csv.write_text(
        "order_id,order_date,product_id,product_name,quantity,unit_price\n"
        "O1,2026-05-01,SKU1,Item 1,1,100000\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="thiếu cột 'currency'"):
        ForecastingDatasetBuilder.load_from_csv_with_report(
            no_curr_csv, data_classification="REAL_DATA"
        )
    # Without data_classification outside demo also rejected
    with pytest.raises(ValueError, match="Thiếu phân loại dữ liệu"):
        ForecastingDatasetBuilder.load_from_csv_with_report(
            no_curr_csv, expected_currency="VND"
        )

    # 6. Unknown missing_day_policy rejected even on continuous/empty datasets and Parquet/helpers
    continuous_csv = tmp_path / "cont.csv"
    continuous_csv.write_text(
        "order_id,order_date,product_id,product_name,quantity,unit_price,currency\n"
        "O1,2026-05-01,SKU1,Item 1,1,100000,VND\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="missing_day_policy"):
        ForecastingDatasetBuilder.load_from_csv(
            continuous_csv,
            missing_day_policy="TYPO",  # type: ignore[arg-type]
            data_classification="REAL_DATA",
        )
    with pytest.raises(ValueError, match="missing_day_policy"):
        ForecastingDatasetBuilder.load_from_parquet(
            mix_cls_pq,
            missing_day_policy="TYPO",  # type: ignore[arg-type]
        )
    with pytest.raises(ValueError, match="missing_day_policy"):
        ForecastingDatasetBuilder._build_continuous_daily_df(
            {}, missing_day_policy="TYPO"  # type: ignore[arg-type]
        )
    with pytest.raises(ValueError, match="missing_day_policy"):
        run_training_pipeline(
            source_path=continuous_csv,
            models_dir=tmp_path / "m",
            data_classification="REAL_DATA",
            missing_day_policy="TYPO",  # type: ignore[arg-type]
        )

    # 7. Real/External training preserves provenance without relabeling to DEMO
    ext_100d = tmp_path / "external_100d.csv"
    ext_lines = ["order_id,order_date,product_id,product_name,category,quantity,unit_price,currency"]
    for i in range(100):
        d = (date(2026, 1, 1) + timedelta(days=i)).isoformat()
        ext_lines.append(f"E-{i},{d},SKU1,External Item,Cat,2,100000,VND")
    ext_100d.write_text("\n".join(ext_lines), encoding="utf-8")
    ext_models = tmp_path / "ext_models"
    ext_res = run_training_pipeline(
        source_path=ext_100d,
        models_dir=ext_models,
        preferred_model="naive",
        data_classification="EXTERNAL_RESEARCH_DATA",
    )
    assert ext_res["status"] == "RELEASED"
    ext_fc = json.loads((ext_models / "latest_forecast.json").read_text(encoding="utf-8"))
    assert ext_fc["data_classification"] == "EXTERNAL_RESEARCH_DATA"
    assert ext_fc["is_demo"] is True


