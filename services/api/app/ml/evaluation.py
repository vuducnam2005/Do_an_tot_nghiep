"""Evaluation metrics, baseline comparison, and split-conformal interval calibration."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_CEILING
from typing import Any

import numpy as np
import pandas as pd

from app.ml.schemas import (
    BaselineComparison,
    EvaluationMetrics,
    IntervalCalibrationReport,
    IntervalStatus,
    StepCoverageMetric,
    StepMetric,
)

BASELINE_MODEL_IDS = frozenset({"naive", "seasonal_naive", "moving_average", "croston_sba"})
CALIBRATION_METHOD = "split_conformal_abs_residual_per_step"
MIN_CALIBRATION_ORIGINS = 5


def _validate_prediction_arrays(y_true: np.ndarray, y_pred: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    yt = np.asarray(y_true, dtype=float)
    yp = np.asarray(y_pred, dtype=float)
    if yt.ndim != 2 or yp.ndim != 2:
        raise ValueError(f"Expected 2D arrays (n_origins, horizon), got shapes {yt.shape} and {yp.shape}.")
    if yt.shape != yp.shape:
        raise ValueError(f"Shape mismatch between y_true {yt.shape} and y_pred {yp.shape}.")
    if yt.shape[0] == 0 or yt.shape[1] == 0:
        raise ValueError(f"Evaluation arrays must be non-empty, got shape {yt.shape}.")
    if not np.all(np.isfinite(yt)) or not np.all(np.isfinite(yp)):
        raise ValueError("Evaluation arrays contain NaN or infinite values.")
    return yt, yp


def compute_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    start_date: date,
    end_date: date,
) -> EvaluationMetrics:
    """Compute overall and step-by-step MAE, RMSE, WAPE (null if zero sum), and zero-safe MAPE."""
    yt, yp = _validate_prediction_arrays(y_true, y_pred)

    diff = yt - yp
    abs_diff = np.abs(diff)
    sq_diff = diff ** 2

    mae = float(np.mean(abs_diff))
    rmse = float(np.sqrt(np.mean(sq_diff)))

    total_true = float(np.sum(yt))
    wape = round(float(np.sum(abs_diff) / total_true), 4) if total_true > 0.0 else None

    non_zero = yt > 0.0
    mape_valid_count = int(np.sum(non_zero))
    mape_skipped_count = int(np.sum(~non_zero))
    if mape_valid_count > 0:
        mape = round(float(np.mean(abs_diff[non_zero] / yt[non_zero]) * 100.0), 2)
    else:
        mape = None

    horizon = yt.shape[1]
    step_metrics: list[StepMetric] = []
    for h in range(horizon):
        step_abs = abs_diff[:, h]
        step_sq = sq_diff[:, h]
        step_true = yt[:, h]
        step_total = float(np.sum(step_true))
        step_wape = round(float(np.sum(step_abs) / step_total), 4) if step_total > 0.0 else None

        step_metrics.append(
            StepMetric(
                step=h + 1,
                mae=float(np.mean(step_abs)),
                rmse=float(np.sqrt(np.mean(step_sq))),
                wape=step_wape,
                mape=round(float(np.mean(step_abs[step_true > 0] / step_true[step_true > 0]) * 100), 2) if np.any(step_true > 0) else None,
                mape_valid_count=int(np.sum(step_true > 0)),
                mape_skipped_count=int(np.sum(step_true <= 0)),
            )
        )

    return EvaluationMetrics(
        mae=round(mae, 2),
        rmse=round(rmse, 2),
        wape=wape,
        mape=mape,
        mape_valid_count=mape_valid_count,
        mape_skipped_count=mape_skipped_count,
        eval_period_start=start_date,
        eval_period_end=end_date,
        num_eval_points=yt.shape[0],
        horizon_step_metrics=step_metrics,
    )


def compare_models(
    models_dict: dict[str, tuple[str, Any]],
    X_eval: pd.DataFrame,
    Y_eval: pd.DataFrame,
    eval_dates: list[pd.Timestamp],
    champion_model_id: str | None = None,
    selected_model_id: str | None = None,
    selection_mode: str = "validation_champion",
) -> tuple[list[BaselineComparison], str, dict[str, EvaluationMetrics]]:
    """Evaluate all models and baselines on the same dataset.

    If `champion_model_id` is supplied (e.g. from validation selection), `is_champion`
    is preserved on that identity even when another model gets lower test MAE.
    """
    if not models_dict:
        raise ValueError("models_dict must not be empty.")
    if len(X_eval) == 0 or len(eval_dates) == 0:
        raise ValueError("Evaluation dataset must not be empty.")

    y_true = Y_eval.to_numpy(dtype=float)
    start_date = eval_dates[0].date()
    end_date = eval_dates[-1].date()

    metrics_map: dict[str, EvaluationMetrics] = {}
    naive_mae: float | None = None

    for model_id, (_, forecaster) in models_dict.items():
        preds = forecaster.predict(X_eval)
        m = compute_metrics(y_true, preds, start_date=start_date, end_date=end_date)
        metrics_map[model_id] = m
        if model_id == "naive":
            naive_mae = m.mae

    if champion_model_id is not None:
        if champion_model_id not in metrics_map:
            raise ValueError(f"champion_model_id '{champion_model_id}' not found in candidates.")
        resolved_champion_id = champion_model_id
    else:
        resolved_champion_id = min(metrics_map.keys(), key=lambda k: metrics_map[k].mae)

    comparison_table: list[BaselineComparison] = []
    for model_id, (name, _) in models_dict.items():
        m = metrics_map[model_id]
        improvement: float | None = None
        if naive_mae is not None and naive_mae > 0 and model_id != "naive":
            improvement = round(((naive_mae - m.mae) / naive_mae) * 100.0, 2)

        family = "baseline" if model_id in BASELINE_MODEL_IDS else "ml"
        is_champ = model_id == resolved_champion_id
        if selected_model_id == model_id and selection_mode == "preferred_override" and not is_champ:
            role = "preferred_override"
        elif is_champ:
            role = "validation_champion"
        elif family == "baseline":
            role = "baseline"
        else:
            role = "candidate"

        comparison_table.append(
            BaselineComparison(
                model_type=model_id,
                display_name=name,
                mae=m.mae,
                rmse=m.rmse,
                wape=m.wape,
                mae_improvement_pct=improvement,
                is_champion=is_champ,
                model_family=family,
                selection_role=role,
            )
        )

    comparison_table.sort(key=lambda c: c.mae)
    return comparison_table, resolved_champion_id, metrics_map


def calibrate_prediction_intervals(
    forecaster: Any,
    X_cal: pd.DataFrame | None,
    Y_cal: pd.DataFrame | None,
    nominal_level: float = 0.80,
) -> tuple[list[float] | None, IntervalStatus, str | None, int]:
    """Calibrate per-step symmetric half-widths from out-of-train calibration residuals."""
    if not (0.0 < nominal_level < 1.0):
        raise ValueError(f"nominal_level must be in (0, 1), got {nominal_level}")

    if X_cal is None or Y_cal is None or len(X_cal) < MIN_CALIBRATION_ORIGINS:
        sample_count = len(X_cal) if X_cal is not None else 0
        return None, IntervalStatus.UNAVAILABLE, None, sample_count

    y_cal = Y_cal.to_numpy(dtype=float)
    preds_cal = np.asarray(forecaster.predict(X_cal), dtype=float)
    yt, yp = _validate_prediction_arrays(y_cal, preds_cal)

    n_cal, horizon = yt.shape
    # Finite-sample split conformal rank: k = ceil((n + 1) * p), using Decimal to avoid IEEE-754 ceiling drift.
    rank_k = int(
        (Decimal(n_cal + 1) * Decimal(str(nominal_level))).to_integral_value(
            rounding=ROUND_CEILING
        )
    )
    if rank_k < 1 or rank_k > n_cal:
        return None, IntervalStatus.UNAVAILABLE, None, n_cal

    abs_residuals = np.abs(yt - yp)
    half_widths = [
        round(float(np.sort(abs_residuals[:, h])[rank_k - 1]), 2)
        for h in range(horizon)
    ]
    return half_widths, IntervalStatus.CALIBRATED, CALIBRATION_METHOD, n_cal


def evaluate_interval_coverage(
    forecaster: Any,
    X_test: pd.DataFrame,
    Y_test: pd.DataFrame,
    half_widths: list[float] | None,
    nominal_level: float | None = 0.80,
    interval_status: IntervalStatus = IntervalStatus.CALIBRATED,
    interval_method: str | None = CALIBRATION_METHOD,
    calibration_sample_count: int = 0,
) -> IntervalCalibrationReport:
    """Measure empirical coverage of calibrated intervals on holdout test without retuning."""
    y_test = Y_test.to_numpy(dtype=float)
    if interval_status != IntervalStatus.CALIBRATED or half_widths is None or nominal_level is None:
        return IntervalCalibrationReport(
            status=IntervalStatus.UNAVAILABLE,
            method=None,
            nominal_level=None,
            calibration_sample_count=calibration_sample_count,
            test_sample_count=int(y_test.size),
            empirical_coverage=None,
            step_coverage=[],
            notes=(
                "Khoảng tin cậy chưa khả dụng do thiếu tập calibration riêng đủ cỡ mẫu "
                f"(tối thiểu {MIN_CALIBRATION_ORIGINS} origins và ceil((n+1)*p) <= n, hiện có {calibration_sample_count})."
            ),
        )

    preds_test = np.asarray(forecaster.predict(X_test), dtype=float)
    yt, yp = _validate_prediction_arrays(y_test, preds_test)
    n_test, horizon = yt.shape
    if len(half_widths) != horizon:
        raise ValueError(f"half_widths length ({len(half_widths)}) does not match horizon ({horizon}).")

    total_covered = 0
    step_coverage: list[StepCoverageMetric] = []
    for h in range(horizon):
        hw = float(half_widths[h])
        covered_h = 0
        for i in range(n_test):
            pred_int = max(0, int(round(yp[i, h])))
            lower = max(0, int(round(pred_int - hw)))
            upper = max(pred_int, int(round(pred_int + hw)))
            if lower <= yt[i, h] <= upper:
                covered_h += 1
        total_covered += covered_h
        step_coverage.append(
            StepCoverageMetric(
                step=h + 1,
                sample_count=n_test,
                covered_count=covered_h,
                empirical_coverage=round(covered_h / n_test, 4),
                half_width=round(hw, 2),
            )
        )

    total_cells = n_test * horizon
    overall_cov = round(total_covered / total_cells, 4) if total_cells > 0 else None
    notes = (
        f"Hiệu chuẩn bằng split conformal trên {calibration_sample_count} calibration origins "
        f"(phân vị bậc mẫu hữu hạn ceil((n+1)*{nominal_level:.2f})/n trên sai số tuyệt đối từng bước). "
        f"Độ phủ thực nghiệm đo trên {n_test} test origins ({total_cells} ô origin x bước). "
        "Lưu ý: chuỗi thời gian có tự tương quan và cỡ mẫu calibration nhỏ nên không bảo đảm độ phủ tương lai đạt đúng mức danh nghĩa."
    )
    return IntervalCalibrationReport(
        status=IntervalStatus.CALIBRATED,
        method=interval_method,
        nominal_level=nominal_level,
        calibration_sample_count=calibration_sample_count,
        test_sample_count=total_cells,
        empirical_coverage=overall_cov,
        step_coverage=step_coverage,
        notes=notes,
    )
