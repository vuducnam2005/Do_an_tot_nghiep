"""Full training, validation, calibration, holdout test, and model selection pipeline."""

from __future__ import annotations

import logging
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from app.data_pipeline.schemas import DataClassification
from app.data_pipeline.gold_manifest import ResolvedGoldSnapshot
from app.core.config import Settings
from app.ml.artifacts import ModelArtifactManager
from app.ml.baselines import MovingAverageForecaster, NaiveForecaster, SeasonalNaiveForecaster
from app.ml.dataset import (
    ForecastingDatasetBuilder,
    MissingDayPolicy,
    validate_data_classification,
    validate_missing_day_policy,
)
from app.ml.evaluation import (
    calibrate_prediction_intervals,
    compare_models,
    evaluate_interval_coverage,
)
from app.ml.features import FeatureEngineer
from app.ml.forecast import ForecastGenerator
from app.ml.models import DirectHistGradientBoostingForecaster, DirectRidgeForecaster
from app.ml.schemas import (
    PROTOCOL_VERSION,
    DataReadinessStatus,
    EvaluationDetailResponse,
    ModelMetadata,
    ModelStatus,
    ModelType,
)
from app.ml.split import DEFAULT_SPLIT_CONFIG, SplitConfig, TimeSeriesDataSplitter

logger = logging.getLogger(__name__)


def run_training_pipeline(
    source_path: Path,
    models_dir: Path | None = None,
    preferred_model: str = "auto",
    data_classification: DataClassification | None = None,
    expected_currency: str | None = None,
    missing_day_policy: MissingDayPolicy = "reject",
    split_config: SplitConfig = DEFAULT_SPLIT_CONFIG,
    seed: int = 42,
    nominal_confidence_level: float = 0.80,
    source_snapshot: ResolvedGoldSnapshot | None = None,
    calendar_evidence: dict | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Execute end-to-end target-aware forecasting training, validation, calibration, and test."""
    logger.info("Starting ML forecasting training pipeline on %s", source_path)
    policy = validate_missing_day_policy(missing_day_policy)
    if data_classification is not None:
        validate_data_classification(data_classification)
    if policy == "explicit_zero_fill" and (source_snapshot is None or calendar_evidence is None):
        raise ValueError("Training zero-fill requires verified snapshot calendar evidence")
    source_identity = None
    if source_snapshot is not None:
        from app.ml.source import snapshot_identity, assert_snapshot_unchanged
        if settings is None or models_dir is None or preferred_model != "auto":
            raise ValueError("Snapshot refresh requires explicit settings/output and validation selection")
        source_identity = snapshot_identity(source_snapshot)
        assert_snapshot_unchanged(settings, source_identity)

    # 1. Load & validate data source (Gold daily_revenue.parquet or Silver-validated CSV)
    if source_path.suffix.lower() == ".parquet":
        daily_df, val_summary = ForecastingDatasetBuilder.load_from_parquet_with_report(
            source_path,
            missing_day_policy=policy,
            data_classification=data_classification,
            expected_currency=expected_currency,
            pinned_snapshot=source_snapshot,
            calendar_evidence=calendar_evidence,
        )
    else:
        daily_df, val_summary = ForecastingDatasetBuilder.load_from_csv_with_report(
            source_path,
            missing_day_policy=policy,
            data_classification=data_classification,
            expected_currency=expected_currency,
        )

    # 2. Check data readiness using exact same split config
    readiness_status, readiness_msg, total_days = ForecastingDatasetBuilder.evaluate_readiness(
        daily_df,
        split_config=split_config,
    )
    if readiness_status != DataReadinessStatus.READY:
        logger.warning("Data readiness check failed: %s", readiness_msg)
        return {
            "status": ModelStatus.INSUFFICIENT_DATA.value,
            "data_readiness": readiness_status.value,
            "message": readiness_msg,
            "total_days": total_days,
            "active_model_id": None,
            "protocol_version": PROTOCOL_VERSION,
        }

    dataset_checksum = ForecastingDatasetBuilder.compute_file_checksum(source_path)

    # 3. Feature engineering (strictly <= origin T)
    horizon = split_config.horizon
    X, Y, cutoff_dates = FeatureEngineer.build_direct_forecasting_dataset(
        daily_df,
        horizon=horizon,
        min_history_required=split_config.warmup_days,
    )

    # 4. Target-aware Chronological Split: Train -> Val -> Cal -> Test
    split_data = TimeSeriesDataSplitter.split(
        X,
        Y,
        cutoff_dates,
        test_size=split_config.test_origins,
        val_size=split_config.val_origins,
        cal_size=split_config.cal_origins,
        min_train_size=split_config.min_train_origins,
        horizon=horizon,
    )

    # 5. Initialize Baselines & Fit Candidate ML Models strictly on Train
    naive = NaiveForecaster()
    seasonal = SeasonalNaiveForecaster()
    moving_avg = MovingAverageForecaster()

    ridge = DirectRidgeForecaster(alpha=1.0, horizon=horizon)
    ridge.fit(split_data.X_train, split_data.Y_train)

    hist_gb = DirectHistGradientBoostingForecaster(
        max_iter=100,
        min_samples_leaf=5,
        random_state=seed,
        horizon=horizon,
    )
    hist_gb.fit(split_data.X_train, split_data.Y_train)

    candidates: dict[str, tuple[str, Any]] = {
        "naive": ("Naive (Quan sát gần nhất)", naive),
        "seasonal_naive": ("Seasonal Naive (Cùng ngày tuần trước)", seasonal),
        "moving_average": ("Moving Average (Trung bình 7 ngày)", moving_avg),
        "ridge": ("Ridge Regression (Tuyến tính chính quy hóa)", ridge),
        "hist_gradient_boosting": ("HistGradientBoosting (Cây quyết định tăng cường)", hist_gb),
    }

    # 6. Model Selection strictly on Validation Set
    _, val_champion_id, val_metrics = compare_models(
        candidates,
        split_data.X_val,
        split_data.Y_val,
        split_data.dates_val,
    )
    logger.info("Validation Champion: %s (MAE: %.2f)", val_champion_id, val_metrics[val_champion_id].mae)

    if preferred_model != "auto":
        if preferred_model not in candidates:
            raise ValueError(f"Unsupported preferred_model: {preferred_model}")
        selected_id = preferred_model
        selection_mode = "preferred_override"
    else:
        selected_id = val_champion_id
        selection_mode = "validation_champion"

    selected_name, selected_obj = candidates[selected_id]

    # 7. Calibrate Prediction Intervals strictly on separate Calibration Split for selected model
    half_widths, interval_status, interval_method, cal_sample_count = calibrate_prediction_intervals(
        selected_obj,
        split_data.X_cal,
        split_data.Y_cal,
        nominal_level=nominal_confidence_level,
    )

    # 8. Unbiased Final Evaluation on Holdout Test Set (preserving validation champion identity)
    test_comparison, _, test_metrics = compare_models(
        candidates,
        split_data.X_test,
        split_data.Y_test,
        split_data.dates_test,
        champion_model_id=val_champion_id,
        selected_model_id=selected_id,
        selection_mode=selection_mode,
    )

    selected_test_metric = test_metrics[selected_id]
    interval_calibration = evaluate_interval_coverage(
        selected_obj,
        split_data.X_test,
        split_data.Y_test,
        half_widths=half_widths,
        nominal_level=nominal_confidence_level if half_widths is not None else None,
        interval_status=interval_status,
        interval_method=interval_method,
        calibration_sample_count=cal_sample_count,
    )

    y_test_arr = split_data.Y_test.to_numpy(dtype=float)
    y_test_pred = np.asarray(selected_obj.predict(split_data.X_test), dtype=float)
    signed_residuals = y_test_arr - y_test_pred
    mean_residual = round(float(np.mean(signed_residuals)), 2)

    type_map = {
        "naive": ModelType.NAIVE,
        "seasonal_naive": ModelType.SEASONAL_NAIVE,
        "moving_average": ModelType.MOVING_AVERAGE,
        "ridge": ModelType.RIDGE,
        "hist_gradient_boosting": ModelType.HIST_GRADIENT_BOOSTING,
    }
    selected_enum = type_map[selected_id]

    now_utc = datetime.now(timezone.utc)
    model_id = f"model_{selected_id}_{now_utc.strftime('%Y%m%d_%H%M%S_%f')}_{uuid.uuid4().hex[:6]}"
    is_demo = val_summary.data_classification != "REAL_DATA"

    disclaimer = (
        f"Mô hình {selected_name} được chọn trên validation và đánh giá trên holdout test "
        f"({total_days} ngày, {val_summary.data_classification}). "
        "Kết quả chỉ dùng tham khảo kỹ thuật, không phải doanh thu cam kết thực tế."
    )

    split_info = {
        "protocol_version": PROTOCOL_VERSION,
        "seed": seed,
        "calendar_policy": policy,
        "observed_days": val_summary.valid_row_count,
        "zero_filled_days": val_summary.missing_days_count,
        "horizon": horizon,
        "warmup_days": split_config.warmup_days,
        "embargo_days": horizon,
        "dropped_boundary_origins": split_data.dropped_boundary_origins,
        "train_origins": len(split_data.dates_train),
        "val_origins": len(split_data.dates_val),
        "cal_origins": len(split_data.dates_cal),
        "test_origins": len(split_data.dates_test),
        "test_target_cells": int(y_test_arr.size),
        "train_origin_start": split_data.dates_train[0].date().isoformat(),
        "train_origin_end": split_data.dates_train[-1].date().isoformat(),
        "train_target_start": split_data.target_dates_train[0].date().isoformat(),
        "train_target_end": split_data.target_dates_train[-1].date().isoformat(),
        "val_origin_start": split_data.dates_val[0].date().isoformat(),
        "val_origin_end": split_data.dates_val[-1].date().isoformat(),
        "val_target_start": split_data.target_dates_val[0].date().isoformat(),
        "val_target_end": split_data.target_dates_val[-1].date().isoformat(),
        "cal_origin_start": split_data.dates_cal[0].date().isoformat() if split_data.dates_cal else None,
        "cal_origin_end": split_data.dates_cal[-1].date().isoformat() if split_data.dates_cal else None,
        "cal_target_start": split_data.target_dates_cal[0].date().isoformat() if split_data.target_dates_cal else None,
        "cal_target_end": split_data.target_dates_cal[-1].date().isoformat() if split_data.target_dates_cal else None,
        "test_origin_start": split_data.dates_test[0].date().isoformat(),
        "test_origin_end": split_data.dates_test[-1].date().isoformat(),
        "test_target_start": split_data.target_dates_test[0].date().isoformat(),
        "test_target_end": split_data.target_dates_test[-1].date().isoformat(),
    }

    metadata = ModelMetadata(
        model_id=model_id,
        model_type=selected_enum,
        display_name=selected_name,
        version="2.0.0",
        protocol_version=PROTOCOL_VERSION,
        trained_at=now_utc,
        dataset_name=source_path.name,
        dataset_checksum=dataset_checksum,
        source_identity=source_identity,
        calendar_evidence=calendar_evidence,
        data_classification=val_summary.data_classification,
        source_currency=val_summary.currency,
        total_days=total_days,
        train_days=len(split_data.dates_train),
        val_days=len(split_data.dates_val),
        cal_days=len(split_data.dates_cal),
        test_days=len(split_data.dates_test),
        forecast_horizon=horizon,
        features_list=list(X.columns),
        metrics=selected_test_metric,
        artifact_filename=f"{model_id}.joblib",
        artifact_checksum="",
        status=ModelStatus.RELEASED,
        is_demo=is_demo,
        selection_mode=selection_mode,
        validation_champion_id=val_champion_id,
        interval_method=interval_method,
        nominal_confidence_level=nominal_confidence_level if half_widths is not None else None,
        calibration_sample_count=cal_sample_count,
        calibration_half_widths=half_widths,
        split_config=split_info,
        disclaimer=disclaimer,
    )

    forecast_res = ForecastGenerator.generate(
        selected_obj,
        metadata,
        daily_df,
        horizon=horizon,
        confidence_level=nominal_confidence_level,
        half_widths=half_widths,
        interval_status=interval_status,
        interval_method=interval_method,
        empirical_coverage=interval_calibration.empirical_coverage,
        calibration_samples=cal_sample_count,
    )

    limitations = [
        "Chưa tích hợp biến số khuyến mãi, giá vốn, tồn kho hoặc lead time nhà cung cấp nên chưa dùng để tính trực tiếp lượng nhập hàng.",
        (
            "Đánh giá rolling-origin trên các cửa sổ 7 ngày liên tiếp có target chồng lấp trong từng tập; "
            "cỡ mẫu nhỏ và tự tương quan chuỗi thời gian làm giới hạn độ ổn định của sai số và độ phủ khoảng dự báo."
        ),
        (
            f"Nguồn dữ liệu ({val_summary.data_classification}, {val_summary.source_type}): "
            f"bản ghi loại bỏ Silver = {val_summary.rejected_row_count}, ngày thiếu quan sát = {val_summary.missing_days_count} "
            f"(chính sách: {val_summary.missing_day_policy})."
        ),
    ]
    if is_demo:
        limitations.append(
            "Dữ liệu benchmark là giả lập (DEMO_SYNTHETIC_DATA), không chứng minh hiệu năng trên dữ liệu doanh nghiệp thực tế."
        )

    eval_detail = EvaluationDetailResponse(
        model_id=model_id,
        source_identity=source_identity,
        candidate_metrics={
            "validation": {key: metric.model_dump(mode="json") for key, metric in val_metrics.items()},
            "test": {key: metric.model_dump(mode="json") for key, metric in test_metrics.items()},
        },
        model_type=selected_id,
        display_name=selected_name,
        comparison_table=test_comparison,
        step_metrics=selected_test_metric.horizon_step_metrics,
        evaluation_window={
            "start": selected_test_metric.eval_period_start.isoformat(),
            "end": selected_test_metric.eval_period_end.isoformat(),
            "points": selected_test_metric.num_eval_points,
            "train_points": len(split_data.dates_train),
            "val_points": len(split_data.dates_val),
            "cal_points": len(split_data.dates_cal),
            "selection_mode": selection_mode,
            "validation_champion_id": val_champion_id,
            **split_info,
        },
        residual_analysis={
            "mean_residual": mean_residual,
            "residuals_definition": "actual - prediction",
            "method": "Direct multi-step forecasting (mô hình riêng cho từng bước h=1..H) hoặc baseline đối chứng",
            "leakage_guard": "Target-aware chronological split với embargo theo horizon (max target trước < min origin sau) và đặc trưng chỉ dùng quan sát <= cutoff T",
            "selection_mode": selection_mode,
            "validation_champion_id": val_champion_id,
        },
        interval_calibration=interval_calibration,
        limitations=limitations,
        disclaimer=disclaimer,
    )

    artifact_mgr = ModelArtifactManager(models_dir=models_dir)
    if source_snapshot is not None:
        assert settings is not None and source_identity is not None
        run_files = {
            "snapshot_manifest.json": source_snapshot.manifest.model_dump_json(indent=2),
            "training_daily.csv": daily_df.to_csv(index=False),
            "calendar_evidence.json": json.dumps(calendar_evidence, indent=2),
        }
        artifact_path = artifact_mgr.publish_snapshot_run(
            selected_obj, metadata, forecast_res, eval_detail, run_files=run_files,
            before_activate=lambda: assert_snapshot_unchanged(settings, source_identity),
            settings=settings,
        )
    else:
        artifact_path = artifact_mgr.publish_run_outputs(selected_obj, metadata, forecast_res, eval_detail)
    logger.info("Published validated ML run outputs to %s", artifact_path)

    return {
        "status": ModelStatus.RELEASED.value,
        "data_readiness": DataReadinessStatus.READY.value,
        "protocol_version": PROTOCOL_VERSION,
        "source_identity": source_identity,
        "calendar_policy": policy,
        "model_id": model_id,
        "model_type": selected_id,
        "display_name": selected_name,
        "selection_mode": selection_mode,
        "validation_champion_id": val_champion_id,
        "mae": selected_test_metric.mae,
        "rmse": selected_test_metric.rmse,
        "wape": selected_test_metric.wape,
        "interval_status": interval_status.value,
        "empirical_coverage": interval_calibration.empirical_coverage,
        "comparison": [c.model_dump() for c in test_comparison],
        "forecast_total": forecast_res.total_forecast_revenue,
        "message": f"Huấn luyện và đánh giá thành công mô hình {selected_name}.",
    }
