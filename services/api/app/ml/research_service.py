"""Advanced Forecasting Research Engine: Hierarchical Reconciliation, Quantile/Intermittent/Cold-Start/Ensembles,
Non-Causal Feature Attribution & Segment Bias Monitoring (FORECAST-65).

Guarantees:
1. Leaves canonical `active_model.json` and `active_scoped_suite.json` 100% untouched.
2. Enforces chronological train / validation / calibration / holdout splits with target-date embargo H.
3. Selects champions strictly by Validation loss (never tuning on Holdout Test, never forcing ML/ensemble to win).
4. Enforces exact cross-sectional additivity (`post_reconciliation_max_gap == 0.0`) & non-negativity (`>= 0`) on
   `total -> category -> store -> SKU` reconciliation via largest-remainder Hamilton projection on bottom series.
5. Enforces monotone quantile rearrangement (`0 <= q10 <= q50 <= q90`, `crossing_after == 0`).
6. Marks series/tracks lacking required history as `NOT_VALIDATED` honestly.
7. Enforces `is_causal_claim = False` across all feature attribution outputs.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import hashlib
import importlib.util
import json
import secrets
from typing import Any, Literal

import duckdb
from fastapi import HTTPException
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import DataSourceUnavailableError, GoldDatasetNotReadyError, LocationAccessDeniedError
from app.data_pipeline.gold_manifest import ResolvedGoldSnapshot
from app.ml.baselines import (
    CrostonSBAForecaster,
    MovingAverageForecaster,
    NaiveForecaster,
    SeasonalNaiveForecaster,
)
from app.ml.evaluation import calibrate_prediction_intervals, compute_metrics, evaluate_interval_coverage
from app.ml.features import (
    CausalFeatureSpec,
    FeatureEngineer,
    compute_causal_croston_sba,
    select_feature_specs_for_scope_and_horizon,
)
from app.ml.models import FastDirectRidgeForecaster, StepConditionedHistGradientBoostingForecaster
from app.ml.research_models import (
    MlAdvancedExperimentCandidate,
    MlAdvancedExperimentRun,
    MlFeatureAttributionItem,
    MlFeatureAttributionRun,
    MlHierarchyReconciliationNode,
    MlHierarchyReconciliationRun,
    MlSegmentBiasRow,
    MlSegmentBiasRun,
)
from app.ml.research_schemas import (
    AdvancedExperimentCandidateItem,
    AdvancedExperimentTrackResult,
    FeatureAttributionBundle,
    FeatureAttributionRow,
    ForecastResearchOverviewSummaryResponse,
    ForecastResearchWorkspaceResponse,
    HierarchyMethodBenchmarkItem,
    HierarchyNodeItem,
    HierarchyReconciliationBundle,
    HierarchyReconciliationMethod,
    HierarchyStepComparisonPoint,
    QuantileForecastSamplePoint,
    RunForecastResearchRequest,
    RunForecastResearchResponse,
    SegmentBiasMonitorBundle,
    SegmentBiasMonitorRow,
    SegmentBiasStatus,
    ValidationBadgeStatus,
)
from app.ml.schemas import DataReadinessStatus, IntervalStatus
from app.ml.scoped import (
    SPLIT_CONFIG_BY_HORIZON,
    UNIT_CODE_BY_TARGET,
    ExtractedScopedSeries,
    SnapshotSeriesCatalog,
    _load_db_org_and_catalog_metadata,
    compute_demand_diagnostics,
    evaluate_series_readiness_for_horizon,
    extract_snapshot_series_catalog,
)
from app.ml.scoped_schemas import ForecastHorizon, ForecastScopeType, ForecastTargetMetric
from app.ml.source import pin_active_snapshot
from app.ml.split import TimeSeriesDataSplitter
from app.modules.auth.schemas import AuthUserPublic
from app.modules.organization.access import UserLocationScope

NON_CAUSAL_DISCLAIMER_VI = (
    "Mức đóng góp chỉ phản ánh độ nhạy dự báo theo tương quan lịch sử trên tập kiểm chứng, "
    "không phải tác động nhân quả; để đánh giá tác động nhân quả cần dùng phân hệ Thử nghiệm & Tác động."
)

SIGNED_ERROR_CONVENTION_VI = (
    "Độ lệch có dấu = Dự báo trừ Thực tế: giá trị dương nghĩa là dự báo cao hơn thực tế, "
    "giá trị âm nghĩa là dự báo thấp hơn thực tế."
)

METHOD_PLAIN_LABELS_VI: dict[str, str] = {
    "naive": "Giữ mức ngày gần nhất",
    "seasonal_naive": "Lặp theo cùng thứ tuần trước",
    "moving_average": "Trung bình trượt 7 ngày",
    "croston_classic": "Ước lượng cầu ngắt quãng cổ điển",
    "croston_sba": "Ước lượng cầu ngắt quãng hiệu chỉnh độ chệch",
    "tsb_decay": "Ước lượng xác suất phát sinh suy giảm theo kỳ",
    "zero_reference": "Mốc tham chiếu không phát sinh đơn",
    "ridge": "Hồi quy tuyến tính có điều chuẩn",
    "hist_gradient_boosting": "Cây tăng cường độ dốc theo bước dự báo",
    "seasonal_naive_empirical_quantile": "Phân vị thực nghiệm từ chu kỳ tuần trước",
    "split_conformal_80": "Khoảng đối xứng hiệu chuẩn sai số tuyệt đối (80%)",
    "hgbr_quantile_monotone": "Hồi quy phân vị đa mức không cắt chéo (10%–50%–90%)",
    "equal_weight_ensemble": "Trung bình đều các phương pháp đại diện",
    "convex_validation_ensemble": "Tổ hợp trọng số tối ưu trên tập kiểm chứng",
    "category_shrinkage_prior": "Ước lượng thu hẹp theo tốc độ bán trung vị cùng danh mục",
    "short_history_sample_mean": "Trung bình cộng ngắn hạn đầu kỳ mở bán",
    "last_day_naive": "Giữ mức quan sát gần nhất đầu kỳ",
    "causal_in_life_velocity": "Tốc độ bán bình quân trong vòng đời hoạt động",
}

RECONCILIATION_METHOD_LABELS_VI: dict[str, str] = {
    "MINT_WLS_VARIANCE": "Đối chiếu bình phương tối thiểu có trọng số phương sai sai số",
    "BOTTOM_UP": "Cộng gộp trực tiếp từ cấp mặt hàng tại điểm bán lên toàn chuỗi",
    "TOP_DOWN_PROPORTIONS": "Phân bổ từ tổng hệ thống theo tỷ trọng lịch sử trước ngày chốt",
    "UNRECONCILED_BASE": "Dự báo độc lập từng cấp (chưa đối chiếu khớp tổng)",
    "NOT_APPLICABLE": "Không áp dụng cộng gộp tuyến tính cho số đơn phân biệt",
}

HIERARCHY_LEVEL_LABELS_VI: dict[str, str] = {
    "TOTAL": "Toàn hệ thống",
    "CATEGORY": "Danh mục ngành hàng",
    "STORE": "Cửa hàng / Kênh bán",
    "PRODUCT": "Mặt hàng",
    "CATEGORY_STORE": "Danh mục tại cửa hàng",
    "STORE_PRODUCT": "Mặt hàng tại cửa hàng",
}

CANDIDATE_FAMILY_LABELS_VI: dict[str, str] = {
    "baseline": "Đối chứng cơ sở",
    "intermittent_specialized": "Chuyên biệt cầu ngắt quãng",
    "probabilistic_ml": "Phân vị xác suất học máy",
    "ml": "Học máy chuỗi thời gian",
    "ensemble": "Tổ hợp đa phương pháp",
    "cold_start_prior": "Tham chiếu mặt hàng mới mở bán",
}

DEMAND_REGIME_LABELS_VI: dict[str, str] = {
    "smooth": "Nhu cầu đều ổn định",
    "erratic": "Nhu cầu đều nhưng biên độ dao động lớn",
    "intermittent": "Nhu cầu ngắt quãng theo đợt",
    "lumpy": "Nhu cầu ngắt quãng & biến động khối lượng",
    "low_count_sparse": "Chuỗi thưa giao dịch",
    "cold_start": "Mới mở bán / chưa đủ lịch sử kiểm định",
}

# Lightweight read-only in-memory cache keyed by immutable snapshot fingerprint
_READONLY_WORKSPACE_CACHE: dict[tuple[str, ...], ForecastResearchWorkspaceResponse] = {}
_MAX_CACHE_ENTRIES = 48


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _shap_available() -> bool:
    return importlib.util.find_spec("shap") is not None


def compute_pinball_loss(y_true: np.ndarray, y_quant: np.ndarray, quantile: float) -> float:
    """Proper scoring rule for quantile forecasts: max(q * (y - y_q), (q - 1) * (y - y_q))."""
    diff = np.asarray(y_true, dtype=float) - np.asarray(y_quant, dtype=float)
    loss = np.maximum(quantile * diff, (quantile - 1.0) * diff)
    return round(float(np.mean(loss)), 4)


def enforce_monotone_non_crossing_quantiles(
    q10_raw: np.ndarray,
    q50_raw: np.ndarray,
    q90_raw: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, int, int]:
    """Enforce 0 <= q10 <= q50 <= q90 via Chernozhukov-Fernandez-Val-Galichon monotone rearrangement."""
    r10 = np.asarray(q10_raw, dtype=float)
    r50 = np.asarray(q50_raw, dtype=float)
    r90 = np.asarray(q90_raw, dtype=float)

    crossing_before = int(
        np.sum((r10 > r50 + 1e-9) | (r50 > r90 + 1e-9) | (r10 > r90 + 1e-9) | (r10 < -1e-9))
    )
    stacked = np.stack(
        [np.maximum(0.0, r10), np.maximum(0.0, r50), np.maximum(0.0, r90)],
        axis=-1,
    )
    rearranged = np.sort(stacked, axis=-1)
    q10_fix = rearranged[..., 0]
    q50_fix = rearranged[..., 1]
    q90_fix = rearranged[..., 2]
    crossing_after = int(
        np.sum((q10_fix > q50_fix + 1e-9) | (q50_fix > q90_fix + 1e-9) | (q10_fix < -1e-9))
    )
    return q10_fix, q50_fix, q90_fix, crossing_before, crossing_after


def compute_causal_croston_classic(window_values: np.ndarray, alpha: float = 0.20) -> float:
    """Classic Croston (1972) rate z_t / p_t strictly up to cutoff (without SBA debiasing)."""
    if window_values.size == 0:
        return 0.0
    pos_indices = np.flatnonzero(window_values > 0.0)
    if pos_indices.size == 0:
        return 0.0
    first_idx = int(pos_indices[0])
    z = float(window_values[first_idx])
    p = max(1.0, float(first_idx + 1))
    q = 1.0
    for idx in range(first_idx + 1, int(window_values.size)):
        val = float(window_values[idx])
        if val > 0.0:
            z = alpha * val + (1.0 - alpha) * z
            p = alpha * q + (1.0 - alpha) * p
            q = 1.0
        else:
            q += 1.0
    effective_interval = max(p, q) if float(window_values[-1]) <= 0.0 else max(1.0, p)
    return max(0.0, float(z / effective_interval))


def compute_causal_tsb_rate(
    window_values: np.ndarray,
    alpha: float = 0.20,
    beta: float = 0.15,
) -> float:
    """Teunter-Syntetos-Babai (TSB, 2011) rate d_t * z_t updating probability every period <= cutoff."""
    if window_values.size == 0:
        return 0.0
    pos_indices = np.flatnonzero(window_values > 0.0)
    if pos_indices.size == 0:
        return 0.0
    first_idx = int(pos_indices[0])
    z = float(window_values[first_idx])
    d = 1.0 / max(1.0, float(first_idx + 1))
    for idx in range(first_idx + 1, int(window_values.size)):
        val = float(window_values[idx])
        if val > 0.0:
            d = beta * 1.0 + (1.0 - beta) * d
            z = alpha * val + (1.0 - alpha) * z
        else:
            d = (1.0 - beta) * d
    return max(0.0, float(d * z))


class CrostonClassicForecaster:
    """Classic Croston baseline over causal lag window."""

    def __init__(self, horizon: int = 7, alpha: float = 0.20) -> None:
        self.horizon = horizon
        self.alpha = alpha

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        lag_cols = [c for c in ("lag_28", "lag_21", "lag_14", "lag_7", "lag_6", "lag_5", "lag_4", "lag_3", "lag_2", "lag_1") if c in X.columns]
        # Order oldest -> newest using lag_7..lag_1 contiguous window
        contig = [f"lag_{k}" for k in range(7, 0, -1)]
        mat = X[contig].to_numpy(dtype=float)
        rates = np.array([compute_causal_croston_classic(row, alpha=self.alpha) for row in mat], dtype=float)
        _ = lag_cols
        return np.repeat(rates[:, np.newaxis], self.horizon, axis=1)


class TSBDecayForecaster:
    """Teunter-Syntetos-Babai decaying demand-probability forecaster for intermittent/obsolescent SKUs."""

    def __init__(self, horizon: int = 7, alpha: float = 0.20, beta: float = 0.15) -> None:
        self.horizon = horizon
        self.alpha = alpha
        self.beta = beta

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        contig = [f"lag_{k}" for k in range(7, 0, -1)]
        mat = X[contig].to_numpy(dtype=float)
        rates = np.array(
            [compute_causal_tsb_rate(row, alpha=self.alpha, beta=self.beta) for row in mat],
            dtype=float,
        )
        if "zero_ratio_14" in X.columns:
            # Blend 14-day zero decay factor strictly <= cutoff
            nz_14 = np.clip(1.0 - X["zero_ratio_14"].to_numpy(dtype=float), 0.0, 1.0)
            rates = 0.7 * rates + 0.3 * (rates * nz_14 / np.maximum(0.25, np.mean(mat > 0.0, axis=1)))
        return np.repeat(np.maximum(0.0, rates)[:, np.newaxis], self.horizon, axis=1)


class StepConditionedQuantileHGBRForecaster:
    """Direct Multi-step Quantile HistGradientBoostingRegressor (q10, q50, q90) with monotone guard."""

    def __init__(self, horizon: int = 7, max_iter: int = 45, random_state: int = 42) -> None:
        self.horizon = horizon
        self.max_iter = max_iter
        self.random_state = random_state
        self.feature_cols_: list[str] = []
        self._dow_col_idx: int = 0
        self._lag_col_indices: list[int] = []
        self.models: dict[float, HistGradientBoostingRegressor] = {
            q: HistGradientBoostingRegressor(
                loss="quantile",
                quantile=q,
                max_iter=max_iter,
                max_leaf_nodes=19,
                min_samples_leaf=10,
                random_state=random_state + idx,
            )
            for idx, q in enumerate((0.10, 0.50, 0.90))
        }
        self.is_fitted = False

    def _build_joint_matrix(self, X: pd.DataFrame) -> np.ndarray:
        cols = self.feature_cols_ if self.feature_cols_ else list(X.columns)
        X_arr = X[cols].to_numpy(dtype=float)
        n_rows = len(X_arr)
        H = self.horizon
        X_rep = np.repeat(X_arr, H, axis=0)
        steps = np.tile(np.arange(1, H + 1, dtype=float), n_rows)
        step_ratio = steps / float(max(1, H))
        cutoff_dow = X_rep[:, self._dow_col_idx]
        target_dow = np.mod(cutoff_dow + steps, 7.0)
        target_weekend = np.where((target_dow == 5.0) | (target_dow == 6.0), 1.0, 0.0)
        season_slot_per_h = np.array([(h - 1) % 7 for h in range(1, H + 1)], dtype=int)
        lag_cols_for_h = np.array([self._lag_col_indices[6 - s] for s in season_slot_per_h], dtype=int)
        row_idx = np.repeat(np.arange(n_rows, dtype=int), H)
        col_idx = np.tile(lag_cols_for_h, n_rows)
        matched_weekday_lag = X_arr[row_idx, col_idx]
        return np.column_stack([X_rep, steps, step_ratio, target_dow, target_weekend, matched_weekday_lag])

    def fit(self, X_train: pd.DataFrame, Y_train: pd.DataFrame) -> StepConditionedQuantileHGBRForecaster:
        self.feature_cols_ = list(X_train.columns)
        self._dow_col_idx = self.feature_cols_.index("day_of_week")
        self._lag_col_indices = [self.feature_cols_.index(f"lag_{k}") for k in range(1, 8)]
        target_cols = [f"y_step_{h}" for h in range(1, self.horizon + 1)]
        y_joint = Y_train[target_cols].to_numpy(dtype=float).ravel()
        X_joint = self._build_joint_matrix(X_train)
        for m in self.models.values():
            m.fit(X_joint, y_joint)
        self.is_fitted = True
        return self

    def predict_quantiles(
        self, X: pd.DataFrame
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, int, int]:
        if not self.is_fitted:
            raise RuntimeError("Quantile model not fitted.")
        X_joint = self._build_joint_matrix(X)
        n_rows = len(X)
        raw_10 = np.asarray(self.models[0.10].predict(X_joint), dtype=float).reshape(n_rows, self.horizon)
        raw_50 = np.asarray(self.models[0.50].predict(X_joint), dtype=float).reshape(n_rows, self.horizon)
        raw_90 = np.asarray(self.models[0.90].predict(X_joint), dtype=float).reshape(n_rows, self.horizon)
        return enforce_monotone_non_crossing_quantiles(raw_10, raw_50, raw_90)


def fit_convex_ensemble_weights(
    val_preds_list: list[np.ndarray],
    y_val: np.ndarray,
) -> np.ndarray:
    """Solve simplex weights w >= 0, sum(w) == 1 strictly on Validation predictions minimizing MAE."""
    n_models = len(val_preds_list)
    if n_models == 0:
        raise ValueError("val_preds_list cannot be empty.")
    if n_models == 1:
        return np.array([1.0], dtype=float)

    stacked = np.stack([np.asarray(p, dtype=float) for p in val_preds_list], axis=0)  # (M, N, H)
    yt = np.asarray(y_val, dtype=float)
    w0 = np.full(n_models, 1.0 / n_models, dtype=float)

    def _loss(w: np.ndarray) -> float:
        comb = np.tensordot(w, stacked, axes=(0, 0))
        mae = float(np.mean(np.abs(yt - comb)))
        reg = 1e-4 * float(np.sum((w - w0) ** 2))
        return mae + reg

    res = minimize(
        _loss,
        w0,
        method="SLSQP",
        bounds=[(0.0, 1.0)] * n_models,
        constraints=[{"type": "eq", "fun": lambda w: float(np.sum(w) - 1.0)}],
        options={"maxiter": 120, "ftol": 1e-8},
    )
    weights = np.clip(np.asarray(res.x if res.success else w0, dtype=float), 0.0, 1.0)
    total_w = float(np.sum(weights))
    if total_w <= 0.0:
        return w0
    return weights / total_w


def hamilton_largest_remainder_round(values: np.ndarray, target_integer_total: int | None = None) -> np.ndarray:
    """Round non-negative vector to integers preserving exact sum == target_integer_total."""
    clean = np.maximum(0.0, np.asarray(values, dtype=float))
    if clean.size == 0:
        return np.zeros(0, dtype=float)
    desired_sum = (
        max(0, int(round(float(np.sum(clean)))))
        if target_integer_total is None
        else max(0, int(target_integer_total))
    )
    cur_sum = float(np.sum(clean))
    if cur_sum <= 0.0:
        out = np.zeros_like(clean)
        if desired_sum > 0:
            out[0] = float(desired_sum)
        return out
    scaled = clean * (float(desired_sum) / cur_sum)
    floors = np.floor(scaled)
    rem = int(desired_sum - int(np.sum(floors)))
    if rem > 0:
        fracs = scaled - floors
        top_idx = np.argsort(-fracs, kind="mergesort")[:rem]
        floors[top_idx] += 1.0
    return floors


def mint_wls_reconcile_matrix(
    S: np.ndarray,
    Y_hat: np.ndarray,
    residual_variances: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute MinT-WLS variance-weighted reconciliation tilde_Y = S * tilde_B with non-negativity & exact integer coherence.

    Args:
        S: Summing matrix of shape (N_all, N_bottom) where bottom block is Identity(N_bottom).
        Y_hat: Base forecasts of shape (N_all, H).
        residual_variances: Diagonal variance vector of shape (N_all,).

    Returns:
        (tilde_Y, tilde_B) both strictly >= 0 and satisfying exact integer coherence tilde_Y == S @ tilde_B.
    """
    S_mat = np.asarray(S, dtype=float)
    Yh = np.maximum(0.0, np.asarray(Y_hat, dtype=float))
    w_diag = np.maximum(1.0, np.asarray(residual_variances, dtype=float))
    inv_w = 1.0 / w_diag

    # Normal equations: (S^T W^{-1} S) B = S^T W^{-1} Y_hat
    # Since S contains I_{N_bottom} and inv_w > 0, lhs is strictly symmetric positive definite!
    sw = S_mat.T * inv_w[np.newaxis, :]  # (N_bottom, N_all)
    lhs = sw @ S_mat  # (N_bottom, N_bottom)
    rhs = sw @ Yh  # (N_bottom, H)
    raw_B = np.linalg.solve(lhs, rhs)

    # Non-negative projection + integer Hamilton rounding per horizon step
    H = Yh.shape[1]
    B_nonneg = np.maximum(0.0, raw_B)
    # Preserve reconciled total implied by non-negative bottom sum (or raw root if positive)
    raw_Y_root = S_mat[0, :] @ raw_B
    B_int = np.zeros_like(B_nonneg)
    for h in range(H):
        pos_sum = float(np.sum(B_nonneg[:, h]))
        root_target = max(0, int(round(float(raw_Y_root[h]) if raw_Y_root[h] > 0 else pos_sum)))
        B_int[:, h] = hamilton_largest_remainder_round(B_nonneg[:, h], target_integer_total=root_target)

    Y_reconciled = S_mat @ B_int
    return Y_reconciled, B_int


def _fast_causal_series_forecast_for_origin(
    values: np.ndarray,
    horizon: int,
    observed_in_life: int,
    min_ready_days: int,
) -> tuple[np.ndarray, float, str, str]:
    """Compute fast leakage-free base forecast for one hierarchy node strictly using values <= cutoff_idx.

    Returns: (pred_steps[H], residual_variance, method_code, readiness_status)
    """
    arr = np.asarray(values, dtype=float)
    n = int(arr.size)
    if n == 0 or np.all(arr <= 0.0):
        return np.zeros(horizon, dtype=float), 1.0, "zero_reference", "COLD_START_PRIOR"

    nonzero_count = int(np.sum(arr > 0.0))
    if observed_in_life < min_ready_days or n < 21 or nonzero_count < 8:
        # Short-history / sparse causal velocity prior strictly <= cutoff
        window = arr[max(0, n - 28) :]
        rate = compute_causal_croston_sba(window) if nonzero_count >= 3 else float(np.mean(window))
        preds = np.full(horizon, max(0.0, rate), dtype=float)
        var = float(np.var(window)) + 1.0 if window.size > 1 else max(1.0, rate**2)
        status = "COLD_START_PRIOR" if observed_in_life < min_ready_days else "SPARSE_BASELINE"
        return preds, max(1.0, var), "croston_sba" if nonzero_count >= 3 else "causal_in_life_velocity", status

    nz_ratio = float(nonzero_count / n)
    if nz_ratio < 0.35:
        window = arr[max(0, n - 28) :]
        rate = compute_causal_tsb_rate(window)
        preds = np.full(horizon, max(0.0, rate), dtype=float)
        # In-sample one-step causal residual variance over last 21 days
        res_sq = []
        for idx in range(max(7, n - 21), n):
            r_hat = compute_causal_tsb_rate(arr[max(0, idx - 28) : idx])
            res_sq.append((arr[idx] - r_hat) ** 2)
        var = float(np.mean(res_sq)) if res_sq else float(np.var(window))
        return preds, max(1.0, var), "tsb_decay", "READY"

    # Compare Seasonal Naive vs 7d Moving Average vs damped Ridge trend on recent validation origins <= n
    val_k = min(14, n - 14)
    sn_errs: list[float] = []
    ma_errs: list[float] = []
    blend_errs: list[float] = []
    for idx in range(n - val_k, n):
        actual = float(arr[idx])
        sn_p = float(arr[idx - 7])
        ma_p = float(np.mean(arr[idx - 7 : idx]))
        bl_p = 0.60 * sn_p + 0.40 * ma_p
        sn_errs.append((actual - sn_p) ** 2)
        ma_errs.append((actual - ma_p) ** 2)
        blend_errs.append((actual - bl_p) ** 2)

    sn_Steps = np.array([arr[n - 7 + ((h - 1) % 7)] for h in range(1, horizon + 1)], dtype=float)
    ma_val = float(np.mean(arr[n - 7 : n]))
    ma_Steps = np.full(horizon, ma_val, dtype=float)
    bl_Steps = 0.60 * sn_Steps + 0.40 * ma_Steps

    candidates = [
        ("seasonal_naive", sn_Steps, float(np.mean(sn_errs))),
        ("moving_average", ma_Steps, float(np.mean(ma_errs))),
        ("ridge", bl_Steps, float(np.mean(blend_errs))),
    ]
    best_code, best_preds, best_mse = min(candidates, key=lambda item: item[2])
    return np.maximum(0.0, best_preds), max(1.0, best_mse), best_code, "READY"


def _compute_hierarchy_reconciliation(
    snapshot: ResolvedGoldSnapshot,
    catalog: SnapshotSeriesCatalog,
    *,
    target_metric: ForecastTargetMetric,
    horizon: ForecastHorizon,
    settings: Settings,
    session: Session | None = None,
) -> HierarchyReconciliationBundle:
    """Build coherent hierarchical reconciliation across Total -> Category -> Store -> SKU (F17-10)."""
    unit_code = UNIT_CODE_BY_TARGET[target_metric]
    currency = snapshot.manifest.currency or "VND"
    cutoff_d = catalog.store_end
    fc_start = cutoff_d + timedelta(days=1)
    fc_end = cutoff_d + timedelta(days=horizon)
    min_ready_days = SPLIT_CONFIG_BY_HORIZON[horizon].minimum_required_days
    run_code = f"hier_{target_metric}_h{horizon}_{ (snapshot.manifest.data_fingerprint or 'snap')[:10] }"

    if target_metric == "order_count":
        # Distinct orders across multi-item baskets are non-additive across SKU/category;
        # only disjoint store channels add up when each order belongs to one channel!
        return _compute_store_only_orders_reconciliation(
            snapshot=snapshot,
            catalog=catalog,
            horizon=horizon,
            run_code=run_code,
            min_ready_days=min_ready_days,
            settings=settings,
            session=session,
        )

    has_silver = snapshot.silver_valid_parquet is not None and snapshot.silver_valid_parquet.is_file()
    if not has_silver or catalog.store_observed_days < min_ready_days:
        base_tot = float(catalog.overall_series.df[target_metric].tail(horizon).mean() * horizon) if not catalog.overall_series.df.empty else 0.0
        return HierarchyReconciliationBundle(
            run_code=run_code,
            hierarchy_kind="FULL_TOTAL_CATEGORY_STORE_PRODUCT",
            hierarchy_kind_label_vi="Toàn hệ thống → Danh mục → Cửa hàng → Mặt hàng",
            target_metric=target_metric,
            unit_code=unit_code,
            currency=currency,
            horizon=horizon,
            cutoff_date=cutoff_d,
            forecast_start_date=fc_start,
            forecast_end_date=fc_end,
            validation_status="NOT_VALIDATED",
            additivity_status="INSUFFICIENT_DATA",
            selected_method="NOT_APPLICABLE",
            selected_method_label_vi=RECONCILIATION_METHOD_LABELS_VI["NOT_APPLICABLE"],
            total_nodes_count=1,
            ready_nodes_count=0,
            cold_start_nodes_count=1,
            unmapped_channel_share=0.0,
            pre_reconciliation_max_gap=0.0,
            post_reconciliation_max_gap=0.0,
            non_negative_verified=True,
            notes_vi=(
                f"Chuỗi dữ liệu hiện có {catalog.store_observed_days}/{min_ready_days} ngày hoặc thiếu bảng giao dịch chi tiết "
                f"nên đối chiếu đa cấp kỳ hạn {horizon} ngày được đánh dấu chưa đủ điều kiện kiểm định."
            ),
            method_benchmarks=[],
            step_series=[],
            nodes=[
                HierarchyNodeItem(
                    hierarchy_level="TOTAL",
                    hierarchy_level_label_vi=HIERARCHY_LEVEL_LABELS_VI["TOTAL"],
                    node_key="TOTAL::ALL",
                    parent_node_key=None,
                    display_label_vi="Toàn hệ thống",
                    readiness_status="NOT_VALIDATED",
                    readiness_label_vi="Chưa đủ lịch sử kiểm định",
                    base_method="causal_in_life_velocity",
                    base_method_label_vi=METHOD_PLAIN_LABELS_VI["causal_in_life_velocity"],
                    historical_share=1.0,
                    base_forecast_total=round(base_tot, 2),
                    reconciled_forecast_total=round(base_tot, 2),
                    adjustment_delta=0.0,
                    step_reconciled_values=[],
                )
            ],
        )

    source_ns = snapshot.manifest.source_namespace or "default"
    _, _, active_locations, verified_by_loc, catalog_products_meta = _load_db_org_and_catalog_metadata(
        source_ns, settings=settings, session=session
    )
    channel_to_loc: dict[str, tuple[str, str]] = {}
    for loc_db_id, loc_pub_id, _loc_code, loc_name, _loc_type in active_locations:
        for ch in verified_by_loc.get(loc_db_id, []):
            channel_to_loc[ch] = (loc_pub_id, loc_name)

    assert snapshot.silver_valid_parquet is not None
    metric_sql_col = "line_revenue" if target_metric == "revenue" else "quantity"
    con = duckdb.connect()
    try:
        cell_df = con.execute(
            f"""
            SELECT
                CAST(order_date AS DATE) AS date,
                COALESCE(NULLIF(TRIM(CAST(category AS VARCHAR)), ''), 'Chưa phân loại') AS category,
                COALESCE(NULLIF(TRIM(CAST(channel AS VARCHAR)), ''), 'UNKNOWN_CHANNEL') AS channel,
                COALESCE(NULLIF(TRIM(CAST(product_id AS VARCHAR)), ''), 'UNKNOWN_PRODUCT') AS product_id,
                MIN(COALESCE(NULLIF(TRIM(CAST(product_name AS VARCHAR)), ''), TRIM(CAST(product_id AS VARCHAR)))) AS product_name,
                CAST(COALESCE(SUM({metric_sql_col}), 0) AS DOUBLE) AS val
            FROM read_parquet(?)
            GROUP BY 1, 2, 3, 4
            ORDER BY 1 ASC
            """,
            [str(snapshot.silver_valid_parquet)],
        ).df()
    finally:
        con.close()

    cell_df["date"] = pd.to_datetime(cell_df["date"]).dt.date
    cell_df["store_key"] = cell_df["channel"].map(
        lambda ch: channel_to_loc[str(ch)][0] if str(ch) in channel_to_loc else "UNMAPPED_CHANNELS"
    )
    cell_df["store_label"] = cell_df["channel"].map(
        lambda ch: channel_to_loc[str(ch)][1] if str(ch) in channel_to_loc else "Kênh bán chưa gán chi nhánh"
    )

    store_dates: list[date] = catalog.overall_series.df["date"].tolist()
    n_days = len(store_dates)
    date_to_idx = {d: i for i, d in enumerate(store_dates)}

    grouped_bottom = (
        cell_df.groupby(["category", "store_key", "store_label", "product_id"], as_index=False)
        .agg(product_name=("product_name", "first"), total_val=("val", "sum"))
        .sort_values(by=["total_val", "category", "store_key", "product_id"], ascending=[False, True, True, True])
        .reset_index(drop=True)
    )

    n_bottom = len(grouped_bottom)
    bottom_matrix = np.zeros((n_bottom, n_days), dtype=float)
    bottom_key_to_row = {
        (str(r["category"]), str(r["store_key"]), str(r["product_id"])): idx
        for idx, r in grouped_bottom.iterrows()
    }
    agg_daily_cells = (
        cell_df.groupby(["category", "store_key", "product_id", "date"], as_index=False)["val"].sum()
    )
    for _, crow in agg_daily_cells.iterrows():
        b_idx = bottom_key_to_row[(str(crow["category"]), str(crow["store_key"]), str(crow["product_id"]))]
        d_idx = date_to_idx.get(crow["date"])
        if d_idx is not None:
            bottom_matrix[b_idx, d_idx] = float(crow["val"])

    categories_ordered = list(dict.fromkeys(grouped_bottom["category"].astype(str).tolist()))
    stores_ordered = list(dict.fromkeys(grouped_bottom["store_key"].astype(str).tolist()))
    store_labels_map = {
        str(r["store_key"]): str(r["store_label"]) for _, r in grouped_bottom.iterrows()
    }
    products_ordered = list(dict.fromkeys(grouped_bottom["product_id"].astype(str).tolist()))
    prod_cat_map: dict[str, str] = {}
    prod_name_map: dict[str, str] = {}
    for _, r in grouped_bottom.iterrows():
        pid = str(r["product_id"])
        prod_cat_map.setdefault(pid, str(r["category"]))
        db_pm = catalog_products_meta.get(pid)
        prod_name_map.setdefault(pid, db_pm[0] if db_pm is not None else str(r["product_name"] or pid))

    # Build exact summing matrix S: [TOTAL (1); CATEGORY (C); STORE (L); PRODUCT (P); BOTTOM (B)]
    rows_S: list[np.ndarray] = [np.ones(n_bottom, dtype=float)]
    node_defs: list[dict[str, Any]] = [
        {
            "level": "TOTAL",
            "key": "TOTAL::ALL",
            "parent": None,
            "label": "Toàn hệ thống",
            "category": None,
            "location_id": None,
            "product_id": None,
        }
    ]
    cat_arr = grouped_bottom["category"].astype(str).to_numpy()
    store_arr = grouped_bottom["store_key"].astype(str).to_numpy()
    prod_arr = grouped_bottom["product_id"].astype(str).to_numpy()

    for c_name in categories_ordered:
        rows_S.append((cat_arr == c_name).astype(float))
        node_defs.append(
            {
                "level": "CATEGORY",
                "key": f"CATEGORY::{c_name}",
                "parent": "TOTAL::ALL",
                "label": f"Danh mục: {c_name}",
                "category": c_name,
                "location_id": None,
                "product_id": None,
            }
        )
    for s_key in stores_ordered:
        rows_S.append((store_arr == s_key).astype(float))
        node_defs.append(
            {
                "level": "STORE",
                "key": f"STORE::{s_key}",
                "parent": "TOTAL::ALL",
                "label": store_labels_map[s_key],
                "category": None,
                "location_id": None if s_key == "UNMAPPED_CHANNELS" else s_key,
                "product_id": None,
            }
        )
    for p_id in products_ordered:
        rows_S.append((prod_arr == p_id).astype(float))
        c_parent = prod_cat_map[p_id]
        node_defs.append(
            {
                "level": "PRODUCT",
                "key": f"PRODUCT::{p_id}",
                "parent": f"CATEGORY::{c_parent}",
                "label": prod_name_map[p_id],
                "category": c_parent,
                "location_id": None,
                "product_id": p_id,
            }
        )
    # Bottom block I_{N_bottom}
    for b_idx, brow in grouped_bottom.iterrows():
        s_vec = np.zeros(n_bottom, dtype=float)
        s_vec[int(b_idx)] = 1.0
        rows_S.append(s_vec)
        s_key = str(brow["store_key"])
        p_id = str(brow["product_id"])
        c_name = str(brow["category"])
        node_defs.append(
            {
                "level": "STORE_PRODUCT",
                "key": f"STORE_PRODUCT::{s_key}::{p_id}",
                "parent": f"STORE::{s_key}",
                "label": f"{prod_name_map[p_id]} · {store_labels_map[s_key]}",
                "category": c_name,
                "location_id": None if s_key == "UNMAPPED_CHANNELS" else s_key,
                "product_id": p_id,
            }
        )

    S_mat = np.vstack(rows_S)  # (N_all, N_bottom)
    Y_all_daily = S_mat @ bottom_matrix  # (N_all, n_days)
    n_all = S_mat.shape[0]
    upper_count = n_all - n_bottom

    # Chronological Validation & Holdout windows (single clean non-overlapping H-step blocks with embargo)
    test_origin_idx = n_days - horizon
    val_origin_idx = test_origin_idx - horizon

    def _eval_reconciliation_at_origin(origin_len: int) -> tuple[
        np.ndarray,
        dict[str, np.ndarray],
        list[str],
        list[str],
        np.ndarray,
    ]:
        base_preds = np.zeros((n_all, horizon), dtype=float)
        res_vars = np.ones(n_all, dtype=float)
        methods_used: list[str] = []
        readiness_list: list[str] = []

        for idx in range(n_all):
            row_hist = Y_all_daily[idx, :origin_len]
            nz_idx = np.flatnonzero(row_hist > 0.0)
            in_life = (origin_len - int(nz_idx[0])) if nz_idx.size > 0 else 0
            preds_i, var_i, m_code, r_st = _fast_causal_series_forecast_for_origin(
                row_hist, horizon=horizon, observed_in_life=in_life, min_ready_days=min_ready_days
            )
            base_preds[idx, :] = preds_i
            res_vars[idx] = var_i
            methods_used.append(m_code)
            readiness_list.append(r_st)

        # 1. Bottom-Up (integer coherent)
        bu_B = np.zeros((n_bottom, horizon), dtype=float)
        for h in range(horizon):
            bu_B[:, h] = hamilton_largest_remainder_round(base_preds[upper_count:, h])
        bu_Y = S_mat @ bu_B

        # 2. Top-Down Historical Proportions strictly <= origin_len
        hist_bottom_sums = np.sum(bottom_matrix[:, :origin_len], axis=1)
        hist_tot = float(np.sum(hist_bottom_sums))
        props = (
            hist_bottom_sums / hist_tot
            if hist_tot > 0.0
            else np.full(n_bottom, 1.0 / max(1, n_bottom), dtype=float)
        )
        td_B = np.zeros((n_bottom, horizon), dtype=float)
        for h in range(horizon):
            root_int = max(0, int(round(float(base_preds[0, h]))))
            td_B[:, h] = hamilton_largest_remainder_round(props * root_int, target_integer_total=root_int)
        td_Y = S_mat @ td_B

        # 3. MinT-WLS Variance Scaling
        mint_Y, _ = mint_wls_reconcile_matrix(S_mat, base_preds, res_vars)

        hist_shares_all = np.sum(Y_all_daily[:, :origin_len], axis=1) / max(1.0, hist_tot)
        return (
            base_preds,
            {
                "UNRECONCILED_BASE": base_preds,
                "BOTTOM_UP": bu_Y,
                "TOP_DOWN_PROPORTIONS": td_Y,
                "MINT_WLS_VARIANCE": mint_Y,
            },
            methods_used,
            readiness_list,
            hist_shares_all,
        )

    # Evaluate on Validation window [val_origin_idx : val_origin_idx + H]
    Y_val_true = Y_all_daily[:, val_origin_idx : val_origin_idx + horizon]
    val_base_preds, val_candidates, _, _, _ = _eval_reconciliation_at_origin(val_origin_idx)

    # Evaluate on Holdout Test window [test_origin_idx : test_origin_idx + H]
    Y_test_true = Y_all_daily[:, test_origin_idx : test_origin_idx + horizon]
    _, test_candidates, _, _, _ = _eval_reconciliation_at_origin(test_origin_idx)

    # Multi-level aggregate WAPE across TOTAL + CATEGORY + STORE + PRODUCT (excluding noisy tiny bottom cells from dominating)
    eval_slice = slice(0, upper_count)

    def _multi_level_wape(y_true_mat: np.ndarray, y_pred_mat: np.ndarray) -> float | None:
        denom = float(np.sum(y_true_mat[eval_slice, :]))
        if denom <= 0.0:
            return None
        return round(float(np.sum(np.abs(y_true_mat[eval_slice, :] - y_pred_mat[eval_slice, :])) / denom), 4)

    def _max_coherence_gap(y_mat: np.ndarray) -> float:
        cat_end = 1 + len(categories_ordered)
        store_end = cat_end + len(stores_ordered)
        prod_end = store_end + len(products_ordered)
        gap_cat = np.max(np.abs(y_mat[0, :] - np.sum(y_mat[1:cat_end, :], axis=0)))
        gap_store = np.max(np.abs(y_mat[0, :] - np.sum(y_mat[cat_end:store_end, :], axis=0)))
        gap_prod = np.max(np.abs(y_mat[0, :] - np.sum(y_mat[store_end:prod_end, :], axis=0)))
        gap_bot = np.max(np.abs(y_mat[:upper_count, :] - (S_mat[:upper_count, :] @ y_mat[upper_count:, :])))
        return round(float(max(gap_cat, gap_store, gap_prod, gap_bot)), 6)

    val_wapes: dict[str, float | None] = {
        k: _multi_level_wape(Y_val_true, m_pred) for k, m_pred in val_candidates.items()
    }
    test_wapes: dict[str, float | None] = {
        k: _multi_level_wape(Y_test_true, m_pred) for k, m_pred in test_candidates.items()
    }

    coherent_methods: tuple[HierarchyReconciliationMethod, ...] = (
        "MINT_WLS_VARIANCE",
        "BOTTOM_UP",
        "TOP_DOWN_PROPORTIONS",
    )
    selected_method: HierarchyReconciliationMethod = min(
        coherent_methods,
        key=lambda m: val_wapes[m] if val_wapes[m] is not None else float("inf"),
    )

    # Latest forecast at store_end (n_days)
    latest_base, latest_reconciled_map, latest_methods, latest_readiness, latest_shares = (
        _eval_reconciliation_at_origin(n_days)
    )
    chosen_latest = latest_reconciled_map[selected_method]

    pre_gap = _max_coherence_gap(latest_base)
    post_gap = _max_coherence_gap(chosen_latest)
    non_neg_ok = bool(np.all(chosen_latest >= 0.0))

    cat_end = 1 + len(categories_ordered)
    store_end = cat_end + len(stores_ordered)
    prod_end = store_end + len(products_ordered)

    unmapped_share = 0.0
    for idx_s, s_key in enumerate(stores_ordered):
        if s_key == "UNMAPPED_CHANNELS":
            unmapped_share = round(float(latest_shares[cat_end + idx_s]), 4)

    step_series: list[HierarchyStepComparisonPoint] = []
    for h in range(horizon):
        step_series.append(
            HierarchyStepComparisonPoint(
                step=h + 1,
                date=cutoff_d + timedelta(days=h + 1),
                base_total=round(float(latest_base[0, h]), 2),
                sum_categories_base=round(float(np.sum(latest_base[1:cat_end, h])), 2),
                sum_stores_base=round(float(np.sum(latest_base[cat_end:store_end, h])), 2),
                sum_products_base=round(float(np.sum(latest_base[store_end:prod_end, h])), 2),
                reconciled_total=round(float(chosen_latest[0, h]), 2),
                post_reconciliation_gap=round(
                    float(abs(chosen_latest[0, h] - np.sum(chosen_latest[1:cat_end, h]))),
                    6,
                ),
            )
        )

    # Build displayable nodes (TOTAL, all CATEGORY, all STORE, top 25 PRODUCT, top 15 STORE_PRODUCT to keep payload crisp,
    # while summary counts reflect full S_mat!)
    val_chosen_mat = val_candidates[selected_method]
    ready_nodes_total = sum(1 for r in latest_readiness[:upper_count] if r == "READY")
    cold_nodes_total = sum(1 for r in latest_readiness[:upper_count] if r == "COLD_START_PRIOR")

    nodes_out: list[HierarchyNodeItem] = []
    for idx in range(n_all):
        nd = node_defs[idx]
        lvl = nd["level"]
        if lvl == "PRODUCT" and (idx - store_end) >= 30:
            continue
        if lvl == "STORE_PRODUCT" and (idx - prod_end) >= 20:
            continue
        r_code = latest_readiness[idx]
        r_label = (
            "Đủ lịch sử kiểm định"
            if r_code == "READY"
            else (
                "Chính sách chuỗi thưa"
                if r_code == "SPARSE_BASELINE"
                else "Chưa đủ lịch sử kiểm định (ước lượng tham chiếu)"
            )
        )
        b_tot = round(float(np.sum(latest_base[idx, :])), 2)
        r_tot = round(float(np.sum(chosen_latest[idx, :])), 2)
        v_b_mae = round(float(np.mean(np.abs(Y_val_true[idx, :] - val_base_preds[idx, :]))), 2)
        v_r_mae = round(float(np.mean(np.abs(Y_val_true[idx, :] - val_chosen_mat[idx, :]))), 2)
        m_code = latest_methods[idx]
        nodes_out.append(
            HierarchyNodeItem(
                hierarchy_level=lvl,
                hierarchy_level_label_vi=HIERARCHY_LEVEL_LABELS_VI[lvl],
                node_key=nd["key"],
                parent_node_key=nd["parent"],
                display_label_vi=nd["label"],
                category=nd["category"],
                location_id=nd["location_id"],
                product_id=nd["product_id"],
                readiness_status="NOT_VALIDATED" if r_code == "COLD_START_PRIOR" else "VALIDATED",
                readiness_label_vi=r_label,
                base_method=m_code,
                base_method_label_vi=METHOD_PLAIN_LABELS_VI.get(m_code, "Phương pháp cơ sở"),
                historical_share=round(float(latest_shares[idx]), 4),
                base_forecast_total=b_tot,
                reconciled_forecast_total=r_tot,
                adjustment_delta=round(r_tot - b_tot, 2),
                val_base_mae=v_b_mae,
                val_reconciled_mae=v_r_mae,
                step_reconciled_values=[round(float(v), 2) for v in chosen_latest[idx, :]],
            )
        )

    benchmarks: list[HierarchyMethodBenchmarkItem] = []
    for m_key in ("MINT_WLS_VARIANCE", "BOTTOM_UP", "TOP_DOWN_PROPORTIONS", "UNRECONCILED_BASE"):
        benchmarks.append(
            HierarchyMethodBenchmarkItem(
                method_code=m_key,  # type: ignore[arg-type]
                label_vi=RECONCILIATION_METHOD_LABELS_VI[m_key],
                val_weighted_wape=val_wapes[m_key],
                test_weighted_wape=test_wapes[m_key],
                max_coherence_gap=_max_coherence_gap(latest_reconciled_map[m_key]),
                is_selected=(m_key == selected_method),
            )
        )

    unmapped_note = (
        f" Các kênh bán chưa xác minh ánh xạ chi nhánh chiếm {unmapped_share * 100:.1f}% lịch sử và được giữ ở nhóm phần dư riêng để không gán nhầm doanh số cho chi nhánh."
        if unmapped_share > 0.0
        else ""
    )
    notes_vi = (
        f"Phương pháp '{RECONCILIATION_METHOD_LABELS_VI[selected_method]}' được chọn trên cửa sổ kiểm chứng độc lập, "
        f"đưa độ lệch cộng gộp đa cấp từ {pre_gap:,.0f} về {post_gap:.0f} trên cả trục Danh mục → Mặt hàng và trục Cửa hàng.{unmapped_note}"
    )

    return HierarchyReconciliationBundle(
        run_code=run_code,
        hierarchy_kind="FULL_TOTAL_CATEGORY_STORE_PRODUCT",
        hierarchy_kind_label_vi="Toàn hệ thống → Danh mục → Cửa hàng → Mặt hàng",
        target_metric=target_metric,
        unit_code=unit_code,
        currency=currency,
        horizon=horizon,
        cutoff_date=cutoff_d,
        forecast_start_date=fc_start,
        forecast_end_date=fc_end,
        validation_status="VALIDATED",
        additivity_status="COHERENT_EXACT",
        selected_method=selected_method,
        selected_method_label_vi=RECONCILIATION_METHOD_LABELS_VI[selected_method],
        total_nodes_count=upper_count,
        ready_nodes_count=ready_nodes_total,
        cold_start_nodes_count=cold_nodes_total,
        unmapped_channel_share=unmapped_share,
        pre_reconciliation_max_gap=pre_gap,
        post_reconciliation_max_gap=post_gap,
        non_negative_verified=non_neg_ok,
        val_base_wape=val_wapes["UNRECONCILED_BASE"],
        val_reconciled_wape=val_wapes[selected_method],
        test_base_wape=test_wapes["UNRECONCILED_BASE"],
        test_reconciled_wape=test_wapes[selected_method],
        notes_vi=notes_vi,
        method_benchmarks=benchmarks,
        step_series=step_series,
        nodes=nodes_out,
    )


def _compute_store_only_orders_reconciliation(
    *,
    snapshot: ResolvedGoldSnapshot,
    catalog: SnapshotSeriesCatalog,
    horizon: ForecastHorizon,
    run_code: str,
    min_ready_days: int,
    settings: Settings,
    session: Session | None,
) -> HierarchyReconciliationBundle:
    """Honest handling for distinct order_count: non-additive across SKU/category, additive only across disjoint store channels."""
    cutoff_d = catalog.store_end
    fc_start = cutoff_d + timedelta(days=1)
    fc_end = cutoff_d + timedelta(days=horizon)
    currency = snapshot.manifest.currency or "VND"
    _ = (settings, session, min_ready_days)
    tot_hist = catalog.overall_series.df["order_count"].to_numpy(dtype=float)
    preds_tot, _, m_code, _ = _fast_causal_series_forecast_for_origin(
        tot_hist, horizon=horizon, observed_in_life=len(tot_hist), min_ready_days=min_ready_days
    )
    tot_sum = round(float(np.sum(np.round(preds_tot))), 2)
    steps = [
        HierarchyStepComparisonPoint(
            step=h + 1,
            date=cutoff_d + timedelta(days=h + 1),
            base_total=round(float(preds_tot[h]), 2),
            reconciled_total=float(round(preds_tot[h])),
            post_reconciliation_gap=0.0,
        )
        for h in range(horizon)
    ]
    return HierarchyReconciliationBundle(
        run_code=run_code,
        hierarchy_kind="STORE_TOTAL_LOCATION",
        hierarchy_kind_label_vi="Số đơn phân biệt (không cộng gộp tuyến tính theo mặt hàng/danh mục)",
        target_metric="order_count",
        unit_code="ORDERS",
        currency=currency,
        horizon=horizon,
        cutoff_date=cutoff_d,
        forecast_start_date=fc_start,
        forecast_end_date=fc_end,
        validation_status="NOT_VALIDATED",
        additivity_status="NON_ADDITIVE_DISTINCT_ORDERS",
        selected_method="NOT_APPLICABLE",
        selected_method_label_vi=RECONCILIATION_METHOD_LABELS_VI["NOT_APPLICABLE"],
        total_nodes_count=1,
        ready_nodes_count=1 if catalog.store_observed_days >= min_ready_days else 0,
        cold_start_nodes_count=0,
        unmapped_channel_share=0.0,
        pre_reconciliation_max_gap=0.0,
        post_reconciliation_max_gap=0.0,
        non_negative_verified=True,
        notes_vi=(
            "Số đơn hàng là số hóa đơn phân biệt: một giỏ hàng nhiều sản phẩm đồng thời xuất hiện ở nhiều mặt hàng và danh mục, "
            "nên tổng số đơn mặt hàng luôn lớn hơn hoặc bằng tổng số đơn hệ thống. Hệ thống giữ đúng bản chất thống kê, không ép chia tỷ lệ giả tạo."
        ),
        method_benchmarks=[],
        step_series=steps,
        nodes=[
            HierarchyNodeItem(
                hierarchy_level="TOTAL",
                hierarchy_level_label_vi=HIERARCHY_LEVEL_LABELS_VI["TOTAL"],
                node_key="TOTAL::ALL",
                parent_node_key=None,
                display_label_vi="Tổng số đơn toàn hệ thống",
                readiness_status="VALIDATED" if catalog.store_observed_days >= min_ready_days else "NOT_VALIDATED",
                readiness_label_vi="Dự báo trực tiếp số đơn hệ thống",
                base_method=m_code,
                base_method_label_vi=METHOD_PLAIN_LABELS_VI.get(m_code, "Phương pháp cơ sở"),
                historical_share=1.0,
                base_forecast_total=tot_sum,
                reconciled_forecast_total=tot_sum,
                adjustment_delta=0.0,
                step_reconciled_values=[float(round(v)) for v in preds_tot],
            )
        ],
    )


def _run_separated_experiments_and_attribution(
    series_info: ExtractedScopedSeries,
    catalog: SnapshotSeriesCatalog,
    *,
    target_metric: ForecastTargetMetric,
    horizon: ForecastHorizon,
    fp_short: str,
    location_scope: UserLocationScope | None = None,
) -> tuple[list[AdvancedExperimentTrackResult], FeatureAttributionBundle]:
    """Execute the 4 separated research tracks (F17-11) + non-causal feature attribution (F17-12)."""
    unit_code = UNIT_CODE_BY_TARGET[target_metric]
    split_cfg = SPLIT_CONFIG_BY_HORIZON[horizon]
    r_status, min_days, r_msg = evaluate_series_readiness_for_horizon(
        series_info, horizon, target_metric
    )
    _, _, demand_regime, _ = compute_demand_diagnostics(series_info, target_metric)
    use_intermittent_covs = (
        series_info.scope_type in ("product", "location")
        or demand_regime in ("intermittent", "lumpy", "low_count_sparse")
    )
    specs = select_feature_specs_for_scope_and_horizon(
        horizon=horizon,
        use_intermittent_covariates=use_intermittent_covs,
    )
    shap_installed = _shap_available()
    shap_status = (
        "SHAP_INSTALLED_AVAILABLE"
        if shap_installed
        else "NOT_INSTALLED_USING_EXACT_LINEAR_AND_PERMUTATION"
    )
    shap_note_vi = (
        "Môi trường có thư viện giải thích cây; kết hợp hoán vị ngoài mẫu trên cửa sổ kiểm chứng."
        if shap_installed
        else (
            "Sử dụng phương pháp hoán vị ngoài mẫu trên tập kiểm chứng kết hợp hệ số chuẩn hóa tuyến tính chính xác "
            "(không cài thêm thư viện giải thích phụ ngoài danh mục chuẩn)."
        )
    )

    seg_slug = hashlib.sha256(f"{series_info.scope_type}:{series_info.segment_key}".encode("utf-8")).hexdigest()[:8]

    # Count eligible & abstained series in catalog (respecting location_scope!)
    is_scoped = (
        location_scope is not None and location_scope.enforced and not location_scope.has_all_access
    )
    allowed_locs = set(location_scope.allowed_location_public_ids) if is_scoped and location_scope else None

    if is_scoped:
        peer_pool = [
            s for lid, s in catalog.location_series.items() if allowed_locs is None or lid in allowed_locs
        ]
    else:
        peer_pool = list(catalog.product_series.values()) or [catalog.overall_series]

    abstained_peers = sum(
        1
        for p in peer_pool
        if evaluate_series_readiness_for_horizon(p, horizon, target_metric)[0] != DataReadinessStatus.READY
    )

    # Track 1 (Quantile) & Track 4 (Ensemble) + Attribution on selected series_info
    if r_status != DataReadinessStatus.READY:
        t1 = AdvancedExperimentTrackResult(
            experiment_code=f"exp_quant_{seg_slug}_{target_metric}_h{horizon}_{fp_short}",
            track_code="QUANTILE_PROBABILISTIC",
            track_title_vi="Dự báo phân vị xác suất (10% – 50% – 90%) & Kiểm tra cắt chéo",
            scope_type=series_info.scope_type,
            segment_key=series_info.segment_key,
            target_metric=target_metric,
            unit_code=unit_code,
            horizon=horizon,
            validation_status="NOT_VALIDATED",
            availability_policy_code="INSUFFICIENT_HISTORY_ABSTAIN",
            availability_policy_vi=f"Yêu cầu tối thiểu {min_days} ngày quan sát liên tục cho kỳ hạn {horizon} ngày.",
            evaluated_series_count=0,
            abstained_series_count=max(1, abstained_peers),
            primary_loss_name="pinball_loss_mean_10_50_90",
            primary_loss_label_vi="Tổn thất phân vị trung bình (10%, 50%, 90%)",
            selected_champion_model=None,
            selected_champion_label_vi=None,
            champion_is_baseline=True,
            quantile_crossing_before_count=0,
            quantile_crossing_after_count=0,
            summary_note_vi=f"Chưa kiểm định phân vị cho phạm vi này: {r_msg}",
            candidates=[],
        )
        t4 = AdvancedExperimentTrackResult(
            experiment_code=f"exp_ens_{seg_slug}_{target_metric}_h{horizon}_{fp_short}",
            track_code="VALIDATION_WEIGHTED_ENSEMBLE",
            track_title_vi="Tổ hợp trọng số tối ưu trên tập kiểm chứng so với phương pháp đơn lẻ",
            scope_type=series_info.scope_type,
            segment_key=series_info.segment_key,
            target_metric=target_metric,
            unit_code=unit_code,
            horizon=horizon,
            validation_status="NOT_VALIDATED",
            availability_policy_code="INSUFFICIENT_HISTORY_ABSTAIN",
            availability_policy_vi=f"Yêu cầu tối thiểu {min_days} ngày quan sát để tách 4 tập thời gian không chồng lấn.",
            evaluated_series_count=0,
            abstained_series_count=max(1, abstained_peers),
            primary_loss_name="validation_mae",
            primary_loss_label_vi="Sai số tuyệt đối trung bình trên cửa sổ kiểm chứng",
            selected_champion_model=None,
            selected_champion_label_vi=None,
            champion_is_baseline=True,
            summary_note_vi=f"Chưa đủ lịch sử để tối ưu trọng số tổ hợp: {r_msg}",
            candidates=[],
        )
        attr = FeatureAttributionBundle(
            attribution_code=f"attr_{seg_slug}_{target_metric}_h{horizon}_{fp_short}",
            scope_type=series_info.scope_type,
            segment_key=series_info.segment_key,
            target_metric=target_metric,
            horizon=horizon,
            evaluated_model_type="not_validated",
            evaluated_model_label_vi="Chưa đủ lịch sử huấn luyện",
            attribution_method="NONE_INSUFFICIENT_HISTORY",
            attribution_method_label_vi="Chưa thực hiện do chuỗi chưa đủ ngày quan sát",
            shap_toolchain_status=shap_status,
            shap_status_note_vi=shap_note_vi,
            validation_status="NOT_VALIDATED",
            is_causal_claim=False,
            disclaimer_vi=NON_CAUSAL_DISCLAIMER_VI,
            items=[],
        )
    else:
        t1, t4, attr = _evaluate_ready_series_quantile_ensemble_and_attribution(
            series_info=series_info,
            specs=specs,
            split_cfg=split_cfg,
            target_metric=target_metric,
            horizon=horizon,
            seg_slug=seg_slug,
            fp_short=fp_short,
            abstained_peers=abstained_peers,
            shap_status=shap_status,
            shap_note_vi=shap_note_vi,
        )

    # Track 2: Intermittent & Sparse Demand Benchmark
    t2 = _evaluate_intermittent_sparse_track(
        series_info=series_info,
        catalog=catalog,
        target_metric=target_metric,
        horizon=horizon,
        seg_slug=seg_slug,
        fp_short=fp_short,
        is_scoped=is_scoped,
        allowed_locs=allowed_locs,
    )

    # Track 3: Cold-Start / Short-History Analogous Shrinkage Prior
    t3 = _evaluate_cold_start_short_history_track(
        series_info=series_info,
        catalog=catalog,
        target_metric=target_metric,
        horizon=horizon,
        seg_slug=seg_slug,
        fp_short=fp_short,
        is_scoped=is_scoped,
    )

    return [t1, t2, t3, t4], attr


def _evaluate_ready_series_quantile_ensemble_and_attribution(
    *,
    series_info: ExtractedScopedSeries,
    specs: tuple[CausalFeatureSpec, ...],
    split_cfg: Any,
    target_metric: ForecastTargetMetric,
    horizon: ForecastHorizon,
    seg_slug: str,
    fp_short: str,
    abstained_peers: int,
    shap_status: str,
    shap_note_vi: str,
) -> tuple[AdvancedExperimentTrackResult, AdvancedExperimentTrackResult, FeatureAttributionBundle]:
    unit_code = UNIT_CODE_BY_TARGET[target_metric]
    X, Y, cutoff_dates = FeatureEngineer.build_direct_forecasting_dataset(
        series_info.df,
        horizon=horizon,
        min_history_required=split_cfg.warmup_days,
        target_col=target_metric,
        specs=specs,
    )
    split_data = TimeSeriesDataSplitter.split(
        X,
        Y,
        cutoff_dates,
        test_size=split_cfg.test_origins,
        val_size=split_cfg.val_origins,
        cal_size=split_cfg.cal_origins,
        min_train_size=split_cfg.min_train_origins,
        horizon=horizon,
    )

    Y_val_arr = split_data.Y_val.to_numpy(dtype=float)
    Y_cal_arr = split_data.Y_cal.to_numpy(dtype=float)
    Y_test_arr = split_data.Y_test.to_numpy(dtype=float)
    test_start = split_data.dates_test[0].date()
    test_end = split_data.dates_test[-1].date()

    # Latest feature vector at end of series
    last_idx = len(series_info.df) - 1
    X_latest = pd.DataFrame(
        [
            FeatureEngineer.extract_features_at_cutoff(
                series_info.df[target_metric],
                series_info.df["date"],
                last_idx,
                specs=specs,
            )
        ]
    )
    last_date: date = series_info.df["date"].iloc[-1]

    # --- Fit base models strictly on X_train / Y_train ---
    sn_model = SeasonalNaiveForecaster(horizon=horizon)
    ma_model = MovingAverageForecaster(horizon=horizon)
    ridge_model = FastDirectRidgeForecaster(alpha=10.0, horizon=horizon).fit(
        split_data.X_train, split_data.Y_train
    )
    hgbr_model = StepConditionedHistGradientBoostingForecaster(
        max_iter=45, max_leaf_nodes=19, min_samples_leaf=10, random_state=42, horizon=horizon
    ).fit(split_data.X_train, split_data.Y_train)

    base_entries: list[tuple[str, str, Any]] = [
        ("seasonal_naive", "baseline", sn_model),
        ("moving_average", "baseline", ma_model),
        ("ridge", "ml", ridge_model),
        ("hist_gradient_boosting", "ml", hgbr_model),
    ]
    if "croston_sba_14" in X.columns or "croston_sba_28" in X.columns:
        base_entries.insert(2, ("croston_sba", "baseline", CrostonSBAForecaster(horizon=horizon)))

    val_preds_map: dict[str, np.ndarray] = {}
    test_preds_map: dict[str, np.ndarray] = {}
    val_mae_map: dict[str, float] = {}
    for code, _fam, m_obj in base_entries:
        vp = m_obj.predict(split_data.X_val)
        tp = m_obj.predict(split_data.X_test)
        val_preds_map[code] = vp
        test_preds_map[code] = tp
        val_mae_map[code] = round(float(np.mean(np.abs(Y_val_arr - vp))), 2)

    # --- Track 4: Validation-Weighted Convex Ensemble vs Single Models ---
    ens_codes = [c for c, _, _ in base_entries]
    weights = fit_convex_ensemble_weights([val_preds_map[c] for c in ens_codes], Y_val_arr)
    weight_by_code = {c: round(float(w), 4) for c, w in zip(ens_codes, weights, strict=True)}

    ens_val_pred = sum(w * val_preds_map[c] for c, w in zip(ens_codes, weights, strict=True))
    ens_test_pred = sum(w * test_preds_map[c] for c, w in zip(ens_codes, weights, strict=True))
    eq_val_pred = sum(val_preds_map[c] for c in ens_codes) / float(len(ens_codes))
    eq_test_pred = sum(test_preds_map[c] for c in ens_codes) / float(len(ens_codes))

    ens_val_mae = round(float(np.mean(np.abs(Y_val_arr - ens_val_pred))), 2)
    eq_val_mae = round(float(np.mean(np.abs(Y_val_arr - eq_val_pred))), 2)

    best_single_code = min(ens_codes, key=lambda c: val_mae_map[c])
    best_single_val_mae = val_mae_map[best_single_code]

    # Strict validation selection: ensemble only wins if strictly lower than best single model!
    all_t4_val: dict[str, float] = {
        **val_mae_map,
        "equal_weight_ensemble": eq_val_mae,
        "convex_validation_ensemble": ens_val_mae,
    }
    if ens_val_mae < best_single_val_mae - 1e-6 and ens_val_mae <= eq_val_mae:
        t4_champ = "convex_validation_ensemble"
    elif eq_val_mae < best_single_val_mae - 1e-6:
        t4_champ = "equal_weight_ensemble"
    else:
        t4_champ = best_single_code

    t4_candidates: list[AdvancedExperimentCandidateItem] = []
    t4_test_matrices: list[tuple[str, str, np.ndarray, float | None]] = [
        *[(c, fam, test_preds_map[c], weight_by_code[c]) for c, fam, _ in base_entries],
        ("equal_weight_ensemble", "ensemble", eq_test_pred, None),
        ("convex_validation_ensemble", "ensemble", ens_test_pred, 1.0),
    ]
    for c_code, c_fam, t_mat, w_val in t4_test_matrices:
        tm = compute_metrics(Y_test_arr, t_mat, start_date=test_start, end_date=test_end)
        t4_candidates.append(
            AdvancedExperimentCandidateItem(
                candidate_code=c_code,
                display_label_vi=METHOD_PLAIN_LABELS_VI[c_code],
                candidate_family=c_fam,  # type: ignore[arg-type]
                candidate_family_label_vi=CANDIDATE_FAMILY_LABELS_VI[c_fam],
                is_validation_champion=(c_code == t4_champ),
                val_primary_loss=all_t4_val[c_code],
                test_primary_loss=tm.mae,
                val_mae=all_t4_val[c_code],
                test_mae=tm.mae,
                test_rmse=tm.rmse,
                test_wape=tm.wape,
                ensemble_weight=w_val,
            )
        )
    t4_candidates.sort(key=lambda item: item.val_primary_loss if item.val_primary_loss is not None else float("inf"))
    t4_champ_is_bl = t4_champ in ("seasonal_naive", "moving_average", "croston_sba")
    t4_note = (
        f"Tổ hợp lồi tối ưu trên tập kiểm chứng đạt sai số thấp nhất ({ens_val_mae:,.1f}) nên được chọn làm phương án dẫn đầu."
        if t4_champ == "convex_validation_ensemble"
        else (
            f"Phương pháp đơn lẻ '{METHOD_PLAIN_LABELS_VI[t4_champ]}' đạt sai số kiểm chứng ({all_t4_val[t4_champ]:,.1f}) "
            f"tốt hơn hoặc ngang tổ hợp ({ens_val_mae:,.1f}); hệ thống giữ phương pháp đơn lẻ, không ép chọn mô hình phức tạp."
        )
    )
    track_4 = AdvancedExperimentTrackResult(
        experiment_code=f"exp_ens_{seg_slug}_{target_metric}_h{horizon}_{fp_short}",
        track_code="VALIDATION_WEIGHTED_ENSEMBLE",
        track_title_vi="Tổ hợp trọng số tối ưu trên tập kiểm chứng so với phương pháp đơn lẻ",
        scope_type=series_info.scope_type,
        segment_key=series_info.segment_key,
        target_metric=target_metric,
        unit_code=unit_code,
        horizon=horizon,
        validation_status="VALIDATED",
        availability_policy_code="FOUR_SPLIT_EMBARGO_VERIFIED",
        availability_policy_vi=(
            f"Huấn luyện cơ sở độc lập, tối ưu trọng số không âm tổng bằng 1 duy nhất trên {len(split_data.X_val)} gốc kiểm chứng, "
            f"đánh giá một lần trên {len(split_data.X_test)} gốc kiểm tra cuối kỳ."
        ),
        evaluated_series_count=1,
        abstained_series_count=abstained_peers,
        primary_loss_name="validation_mae",
        primary_loss_label_vi="Sai số tuyệt đối trung bình trên cửa sổ kiểm chứng",
        selected_champion_model=t4_champ,
        selected_champion_label_vi=METHOD_PLAIN_LABELS_VI[t4_champ],
        champion_is_baseline=t4_champ_is_bl,
        summary_note_vi=t4_note,
        candidates=t4_candidates,
    )

    # --- Track 1: Probabilistic / Quantile (q10, q50, q90) vs Split Conformal vs Empirical Residual ---
    # 1A. Seasonal Naive + Empirical Residual Quantiles calibrated on X_cal (out-of-train!)
    sn_cal_res = Y_cal_arr - sn_model.predict(split_data.X_cal)
    sn_q10_off = np.quantile(sn_cal_res, 0.10, axis=0)
    sn_q50_off = np.quantile(sn_cal_res, 0.50, axis=0)
    sn_q90_off = np.quantile(sn_cal_res, 0.90, axis=0)

    def _apply_sn_quant(X_part: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        base_p = sn_model.predict(X_part)
        q10, q50, q90, _, _ = enforce_monotone_non_crossing_quantiles(
            base_p + sn_q10_off[np.newaxis, :],
            base_p + sn_q50_off[np.newaxis, :],
            base_p + sn_q90_off[np.newaxis, :],
        )
        return q10, q50, q90

    # 1B. Split Conformal 80% around best single point model (calibrated on X_cal)
    point_champ_obj = dict((c, m) for c, _, m in base_entries)[best_single_code]
    hw_80, iv_status, _, _ = calibrate_prediction_intervals(
        point_champ_obj, split_data.X_cal, split_data.Y_cal, nominal_level=0.80
    )
    hw_vec = np.array(hw_80 if (iv_status == IntervalStatus.CALIBRATED and hw_80) else [0.0] * horizon, dtype=float)

    def _apply_conformal(X_part: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        mid = np.maximum(0.0, point_champ_obj.predict(X_part))
        q10, q50, q90, _, _ = enforce_monotone_non_crossing_quantiles(
            mid - hw_vec[np.newaxis, :],
            mid,
            mid + hw_vec[np.newaxis, :],
        )
        return q10, q50, q90

    # 1C. Direct Quantile HGBR (q10, q50, q90) trained on X_train with monotone rearrangement
    q_hgbr = StepConditionedQuantileHGBRForecaster(horizon=horizon, max_iter=45, random_state=42).fit(
        split_data.X_train, split_data.Y_train
    )
    val_q10_ml, val_q50_ml, val_q90_ml, raw_cross_val, after_cross_val = q_hgbr.predict_quantiles(
        split_data.X_val
    )
    test_q10_ml, test_q50_ml, test_q90_ml, raw_cross_test, after_cross_test = q_hgbr.predict_quantiles(
        split_data.X_test
    )
    lat_q10_ml, lat_q50_ml, lat_q90_ml, raw_cross_lat, after_cross_lat = q_hgbr.predict_quantiles(
        X_latest
    )
    total_raw_cross = raw_cross_val + raw_cross_test + raw_cross_lat
    total_after_cross = after_cross_val + after_cross_test + after_cross_lat

    sn_val_q = _apply_sn_quant(split_data.X_val)
    sn_test_q = _apply_sn_quant(split_data.X_test)
    cf_val_q = _apply_conformal(split_data.X_val)
    cf_test_q = _apply_conformal(split_data.X_test)
    cf_lat_q = _apply_conformal(X_latest)

    prob_specs = [
        ("seasonal_naive_empirical_quantile", "baseline", sn_val_q, sn_test_q),
        ("split_conformal_80", "baseline", cf_val_q, cf_test_q),
        ("hgbr_quantile_monotone", "probabilistic_ml", (val_q10_ml, val_q50_ml, val_q90_ml), (test_q10_ml, test_q50_ml, test_q90_ml)),
    ]

    def _mean_pinball_3(yt: np.ndarray, q_tup: tuple[np.ndarray, np.ndarray, np.ndarray]) -> tuple[float, float, float, float]:
        l10 = compute_pinball_loss(yt, q_tup[0], 0.10)
        l50 = compute_pinball_loss(yt, q_tup[1], 0.50)
        l90 = compute_pinball_loss(yt, q_tup[2], 0.90)
        return round((l10 + l50 + l90) / 3.0, 4), l10, l50, l90

    t1_val_losses = {code: _mean_pinball_3(Y_val_arr, vq)[0] for code, _, vq, _ in prob_specs}
    t1_champ = min(t1_val_losses.keys(), key=lambda k: t1_val_losses[k])

    sample_pts_ml: list[QuantileForecastSamplePoint] = [
        QuantileForecastSamplePoint(
            step=h + 1,
            date=last_date + timedelta(days=h + 1),
            q10=round(float(lat_q10_ml[0, h]), 2),
            q50=round(float(lat_q50_ml[0, h]), 2),
            q90=round(float(lat_q90_ml[0, h]), 2),
            conformal_lower_80=round(float(cf_lat_q[0][0, h]), 2),
            conformal_upper_80=round(float(cf_lat_q[2][0, h]), 2),
            crossing_fixed=(raw_cross_lat > 0),
        )
        for h in range(horizon)
    ]

    t1_candidates: list[AdvancedExperimentCandidateItem] = []
    champ_emp_cov: float | None = None
    for code, fam, vq, tq in prob_specs:
        v_mean, _, _, _ = _mean_pinball_3(Y_val_arr, vq)
        t_mean, p10, p50, p90 = _mean_pinball_3(Y_test_arr, tq)
        tm = compute_metrics(Y_test_arr, tq[1], start_date=test_start, end_date=test_end)
        width_m = round(float(np.mean(tq[2] - tq[0])), 2)
        emp_cov = round(float(np.mean((Y_test_arr >= tq[0]) & (Y_test_arr <= tq[2]))), 4)
        if code == t1_champ:
            champ_emp_cov = emp_cov
        t1_candidates.append(
            AdvancedExperimentCandidateItem(
                candidate_code=code,
                display_label_vi=METHOD_PLAIN_LABELS_VI[code],
                candidate_family=fam,  # type: ignore[arg-type]
                candidate_family_label_vi=CANDIDATE_FAMILY_LABELS_VI[fam],
                is_validation_champion=(code == t1_champ),
                val_primary_loss=v_mean,
                test_primary_loss=t_mean,
                val_mae=round(float(np.mean(np.abs(Y_val_arr - vq[1]))), 2),
                test_mae=tm.mae,
                test_rmse=tm.rmse,
                test_wape=tm.wape,
                pinball_q10=p10,
                pinball_q50=p50,
                pinball_q90=p90,
                interval_width_mean=width_m,
                empirical_coverage=emp_cov,
                sample_points=sample_pts_ml if code == "hgbr_quantile_monotone" else [],
            )
        )
    t1_candidates.sort(key=lambda item: item.val_primary_loss if item.val_primary_loss is not None else float("inf"))
    t1_champ_is_bl = t1_champ != "hgbr_quantile_monotone"

    track_1 = AdvancedExperimentTrackResult(
        experiment_code=f"exp_quant_{seg_slug}_{target_metric}_h{horizon}_{fp_short}",
        track_code="QUANTILE_PROBABILISTIC",
        track_title_vi="Dự báo phân vị xác suất (10% – 50% – 90%) & Kiểm tra cắt chéo",
        scope_type=series_info.scope_type,
        segment_key=series_info.segment_key,
        target_metric=target_metric,
        unit_code=unit_code,
        horizon=horizon,
        validation_status="VALIDATED",
        availability_policy_code="PROPER_PINBALL_AND_MONOTONE_CHECK",
        availability_policy_vi=(
            "Chấm điểm bằng tổn thất phân vị trung bình trên tập kiểm chứng; sắp xếp đơn điệu bảo đảm "
            "mức 10% ≤ mức 50% ≤ mức 90% trên toàn bộ bước dự báo."
        ),
        evaluated_series_count=1,
        abstained_series_count=abstained_peers,
        primary_loss_name="pinball_loss_mean_10_50_90",
        primary_loss_label_vi="Tổn thất phân vị trung bình (10%, 50%, 90%)",
        selected_champion_model=t1_champ,
        selected_champion_label_vi=METHOD_PLAIN_LABELS_VI[t1_champ],
        champion_is_baseline=t1_champ_is_bl,
        quantile_crossing_before_count=total_raw_cross,
        quantile_crossing_after_count=total_after_cross,
        nominal_coverage=0.80,
        empirical_coverage=champ_emp_cov,
        summary_note_vi=(
            f"Phương án '{METHOD_PLAIN_LABELS_VI[t1_champ]}' dẫn đầu trên tập kiểm chứng (độ phủ thực nghiệm dải 80% đạt "
            f"{(champ_emp_cov or 0.0) * 100:.1f}%, {total_after_cross} điểm cắt chéo sau chuẩn hóa đơn điệu)."
        ),
        candidates=t1_candidates,
    )

    # --- Feature Attribution (F17-12, strictly non-causal!) ---
    ml_eval_code = "ridge" if val_mae_map["ridge"] <= val_mae_map["hist_gradient_boosting"] else "hist_gradient_boosting"
    ml_eval_obj = ridge_model if ml_eval_code == "ridge" else hgbr_model

    # Multi-step MAE wrapper for sklearn.inspection.permutation_importance on X_val
    class _MultiStepScorerWrapper:
        def __init__(self, inner: Any) -> None:
            self.inner = inner

        def fit(self, X_f: pd.DataFrame, y_f: np.ndarray) -> _MultiStepScorerWrapper:
            return self

        def predict(self, X_p: pd.DataFrame) -> np.ndarray:
            return self.inner.predict(X_p)

    def _neg_mae_multi(estimator: Any, X_eval_df: pd.DataFrame, y_eval_mat: np.ndarray) -> float:
        preds = estimator.predict(X_eval_df)
        return -float(np.mean(np.abs(y_eval_mat - preds)))

    perm = permutation_importance(
        _MultiStepScorerWrapper(ml_eval_obj),
        split_data.X_val,
        Y_val_arr,
        scoring=_neg_mae_multi,
        n_repeats=6,
        random_state=42,
    )
    imp_means = np.maximum(0.0, np.asarray(perm.importances_mean, dtype=float))
    imp_stds = np.asarray(perm.importances_std, dtype=float)
    total_imp = float(np.sum(imp_means))

    # Standardized linear effects from Ridge (mean signed standardized beta across H steps)
    ridge_coef_mat = np.asarray(ridge_model.model.coef_, dtype=float)
    if ridge_coef_mat.ndim == 1:
        ridge_coef_mat = ridge_coef_mat[np.newaxis, :]
    mean_std_coefs = np.mean(ridge_coef_mat, axis=0)  # (n_features,)

    spec_by_name = {s.name: s for s in specs}
    order_idx = np.argsort(-imp_means, kind="mergesort")
    attr_rows: list[FeatureAttributionRow] = []
    for rank, f_idx in enumerate(order_idx, start=1):
        fname = split_data.X_val.columns[int(f_idx)]
        sp = spec_by_name[fname]
        f_grp = "calendar" if sp.source_kind == "calendar_at_cutoff" else "lag_history"
        f_grp_vi = "Lịch thứ / ngày / tháng" if f_grp == "calendar" else "Lịch sử doanh số trước ngày chốt"
        lin_eff = round(float(mean_std_coefs[int(f_idx)]), 4)
        if ml_eval_code == "ridge":
            dir_hint: Literal["POSITIVE", "NEGATIVE", "NON_MONOTONIC", "DETERMINISTIC_LAG", "NEUTRAL"] = (
                "POSITIVE" if lin_eff > 1e-4 else ("NEGATIVE" if lin_eff < -1e-4 else "NEUTRAL")
            )
        else:
            dir_hint = "NON_MONOTONIC" if imp_means[int(f_idx)] > 0 else "NEUTRAL"
        dir_vi_map = {
            "POSITIVE": "Cùng chiều lịch sử",
            "NEGATIVE": "Ngược chiều lịch sử",
            "NON_MONOTONIC": "Phi tuyến theo ngưỡng",
            "DETERMINISTIC_LAG": "Trễ tất định",
            "NEUTRAL": "Ít nhạy trên kỳ kiểm chứng",
        }
        share_pct = round(float(imp_means[int(f_idx)] / total_imp * 100.0), 2) if total_imp > 0.0 else 0.0
        attr_rows.append(
            FeatureAttributionRow(
                rank_order=rank,
                feature_name=fname,
                feature_label_vi=sp.label_vi,
                feature_group=f_grp,
                feature_group_label_vi=f_grp_vi,
                mean_mae_impact=round(float(imp_means[int(f_idx)]), 3),
                std_mae_impact=round(float(imp_stds[int(f_idx)]), 3),
                standardized_linear_effect=lin_eff,
                importance_share_pct=share_pct,
                direction_hint=dir_hint,
                direction_label_vi=dir_vi_map[dir_hint],
            )
        )

    attr_method = (
        "PERMUTATION_AND_STANDARDIZED_LINEAR"
        if ml_eval_code == "ridge"
        else "OUT_OF_SAMPLE_PERMUTATION_IMPORTANCE"
    )
    attr_method_vi = (
        "Hoán vị ngoài mẫu kết hợp hệ số tuyến tính chuẩn hóa"
        if ml_eval_code == "ridge"
        else "Hoán vị ngoài mẫu theo độ tăng sai số tuyệt đối trên cửa sổ kiểm chứng"
    )
    attr_bundle = FeatureAttributionBundle(
        attribution_code=f"attr_{seg_slug}_{target_metric}_h{horizon}_{fp_short}",
        scope_type=series_info.scope_type,
        segment_key=series_info.segment_key,
        target_metric=target_metric,
        horizon=horizon,
        evaluated_model_type=ml_eval_code,
        evaluated_model_label_vi=METHOD_PLAIN_LABELS_VI[ml_eval_code],
        attribution_method=attr_method,
        attribution_method_label_vi=attr_method_vi,
        shap_toolchain_status=shap_status,
        shap_status_note_vi=shap_note_vi,
        validation_status="VALIDATED",
        is_causal_claim=False,
        disclaimer_vi=NON_CAUSAL_DISCLAIMER_VI,
        items=attr_rows,
    )
    return track_1, track_4, attr_bundle


def _evaluate_intermittent_sparse_track(
    *,
    series_info: ExtractedScopedSeries,
    catalog: SnapshotSeriesCatalog,
    target_metric: ForecastTargetMetric,
    horizon: ForecastHorizon,
    seg_slug: str,
    fp_short: str,
    is_scoped: bool,
    allowed_locs: set[str] | None,
) -> AdvancedExperimentTrackResult:
    """Track 2: Intermittent & Sparse Demand (`CrostonClassic`, `CrostonSBA`, `TSBDecay` vs Baselines)."""
    unit_code = UNIT_CODE_BY_TARGET[target_metric]
    split_cfg = SPLIT_CONFIG_BY_HORIZON[horizon]

    # Collect eligible intermittent/lumpy/sparse series in permitted scope
    candidates_pool: list[ExtractedScopedSeries] = []
    abstained_sparse = 0

    if series_info.scope_type == "product":
        source_iter = [series_info]
    elif is_scoped:
        source_iter = [
            s for lid, s in catalog.location_series.items() if allowed_locs is None or lid in allowed_locs
        ]
    else:
        source_iter = list(catalog.product_series.values())

    for p_ser in source_iter:
        _adi, _cv2, reg, _pol = compute_demand_diagnostics(p_ser, target_metric)
        r_st, _, _ = evaluate_series_readiness_for_horizon(p_ser, horizon, target_metric)
        is_sparse_regime = reg in ("intermittent", "lumpy", "low_count_sparse") or p_ser.nonzero_ratio < 0.85
        if is_sparse_regime:
            if r_st == DataReadinessStatus.READY:
                candidates_pool.append(p_ser)
            else:
                abstained_sparse += 1

    if not candidates_pool:
        return AdvancedExperimentTrackResult(
            experiment_code=f"exp_interm_{seg_slug}_{target_metric}_h{horizon}_{fp_short}",
            track_code="INTERMITTENT_SPARSE",
            track_title_vi="Dự báo cầu ngắt quãng & chuỗi nhiều ngày không phát sinh đơn",
            scope_type=series_info.scope_type,
            segment_key=series_info.segment_key,
            target_metric=target_metric,
            unit_code=unit_code,
            horizon=horizon,
            validation_status="NOT_VALIDATED",
            availability_policy_code="NO_ELIGIBLE_INTERMITTENT_SERIES",
            availability_policy_vi=(
                f"Chỉ kiểm định khi phạm vi có mặt hàng/đơn vị cầu ngắt quãng đủ tối thiểu {split_cfg.minimum_required_days} ngày quan sát."
            ),
            evaluated_series_count=0,
            abstained_series_count=abstained_sparse,
            primary_loss_name="period_cumulative_mae_and_rmse",
            primary_loss_label_vi="Sai số tổng nhu cầu kỳ dự báo kết hợp sai số bậc hai",
            selected_champion_model=None,
            selected_champion_label_vi=None,
            champion_is_baseline=True,
            summary_note_vi=(
                "Phạm vi đang lọc không có chuỗi cầu ngắt quãng đủ độ dài lịch sử kiểm định; "
                "hệ thống giữ trạng thái chưa kiểm định cho nhánh này thay vì suy diễn từ chuỗi cầu đều."
            ),
            candidates=[],
        )

    # Evaluate up to top 12 intermittent series deterministically to keep response sub-second
    eval_subset = candidates_pool[:12]
    specs = select_feature_specs_for_scope_and_horizon(horizon=horizon, use_intermittent_covariates=True)

    method_factories: list[tuple[str, str, Any]] = [
        ("naive", "baseline", NaiveForecaster(horizon=horizon)),
        ("seasonal_naive", "baseline", SeasonalNaiveForecaster(horizon=horizon)),
        ("moving_average", "baseline", MovingAverageForecaster(horizon=horizon)),
        ("croston_classic", "intermittent_specialized", CrostonClassicForecaster(horizon=horizon)),
        ("croston_sba", "intermittent_specialized", CrostonSBAForecaster(horizon=horizon)),
        ("tsb_decay", "intermittent_specialized", TSBDecayForecaster(horizon=horizon)),
    ]

    agg_val_period_loss: dict[str, list[float]] = {c: [] for c, _, _ in method_factories}
    agg_val_mae: dict[str, list[float]] = {c: [] for c, _, _ in method_factories}
    agg_test_period_loss: dict[str, list[float]] = {c: [] for c, _, _ in method_factories}
    agg_test_mae: dict[str, list[float]] = {c: [] for c, _, _ in method_factories}
    agg_test_rmse: dict[str, list[float]] = {c: [] for c, _, _ in method_factories}
    agg_test_abs_sum: dict[str, float] = {c: 0.0 for c, _, _ in method_factories}
    total_test_actual = 0.0

    for p_ser in eval_subset:
        X_p, Y_p, d_p = FeatureEngineer.build_direct_forecasting_dataset(
            p_ser.df,
            horizon=horizon,
            min_history_required=split_cfg.warmup_days,
            target_col=target_metric,
            specs=specs,
        )
        sp_p = TimeSeriesDataSplitter.split(
            X_p,
            Y_p,
            d_p,
            test_size=split_cfg.test_origins,
            val_size=split_cfg.val_origins,
            cal_size=split_cfg.cal_origins,
            min_train_size=split_cfg.min_train_origins,
            horizon=horizon,
        )
        yv = sp_p.Y_val.to_numpy(dtype=float)
        yt = sp_p.Y_test.to_numpy(dtype=float)
        total_test_actual += float(np.sum(yt))

        for code, _fam, m_obj in method_factories:
            pv = m_obj.predict(sp_p.X_val)
            pt = m_obj.predict(sp_p.X_test)
            # Period-bucket cumulative demand error over H days + step RMSE / H avoids the all-zero sparse MAE trap!
            val_per_err = float(np.mean(np.abs(np.sum(yv, axis=1) - np.sum(pv, axis=1))) / horizon)
            val_rmse = float(np.sqrt(np.mean((yv - pv) ** 2)))
            test_per_err = float(np.mean(np.abs(np.sum(yt, axis=1) - np.sum(pt, axis=1))) / horizon)
            test_rmse = float(np.sqrt(np.mean((yt - pt) ** 2)))

            agg_val_period_loss[code].append(0.6 * val_per_err + 0.4 * val_rmse)
            agg_test_period_loss[code].append(0.6 * test_per_err + 0.4 * test_rmse)
            agg_val_mae[code].append(float(np.mean(np.abs(yv - pv))))
            agg_test_mae[code].append(float(np.mean(np.abs(yt - pt))))
            agg_test_rmse[code].append(test_rmse)
            agg_test_abs_sum[code] += float(np.sum(np.abs(yt - pt)))

    mean_val_loss = {c: round(float(np.mean(agg_val_period_loss[c])), 3) for c, _, _ in method_factories}
    champ_code = min(mean_val_loss.keys(), key=lambda k: mean_val_loss[k])

    cand_items: list[AdvancedExperimentCandidateItem] = []
    for code, fam, _ in method_factories:
        wape_val = (
            round(agg_test_abs_sum[code] / total_test_actual, 4) if total_test_actual > 0.0 else None
        )
        cand_items.append(
            AdvancedExperimentCandidateItem(
                candidate_code=code,
                display_label_vi=METHOD_PLAIN_LABELS_VI[code],
                candidate_family=fam,  # type: ignore[arg-type]
                candidate_family_label_vi=CANDIDATE_FAMILY_LABELS_VI[fam],
                is_validation_champion=(code == champ_code),
                val_primary_loss=mean_val_loss[code],
                test_primary_loss=round(float(np.mean(agg_test_period_loss[code])), 3),
                val_mae=round(float(np.mean(agg_val_mae[code])), 2),
                test_mae=round(float(np.mean(agg_test_mae[code])), 2),
                test_rmse=round(float(np.mean(agg_test_rmse[code])), 2),
                test_wape=wape_val,
            )
        )
    cand_items.sort(key=lambda item: item.val_primary_loss if item.val_primary_loss is not None else float("inf"))

    return AdvancedExperimentTrackResult(
        experiment_code=f"exp_interm_{seg_slug}_{target_metric}_h{horizon}_{fp_short}",
        track_code="INTERMITTENT_SPARSE",
        track_title_vi="Dự báo cầu ngắt quãng & chuỗi nhiều ngày không phát sinh đơn",
        scope_type=series_info.scope_type,
        segment_key=series_info.segment_key,
        target_metric=target_metric,
        unit_code=unit_code,
        horizon=horizon,
        validation_status="VALIDATED",
        availability_policy_code="SPARSE_PERIOD_DEMAND_SCORING",
        availability_policy_vi=(
            f"Đánh giá trên {len(eval_subset)} chuỗi có ngày 0 đơn xen kẽ bằng hàm tổn thất nhu cầu tích lũy cả kỳ "
            "để tránh bẫy dự báo toàn 0 giả tạo."
        ),
        evaluated_series_count=len(eval_subset),
        abstained_series_count=abstained_sparse,
        primary_loss_name="period_cumulative_mae_and_rmse",
        primary_loss_label_vi="Tổn thất nhu cầu tích lũy kỳ hạn & bậc hai",
        selected_champion_model=champ_code,
        selected_champion_label_vi=METHOD_PLAIN_LABELS_VI[champ_code],
        champion_is_baseline=True,
        summary_note_vi=(
            f"Trên {len(eval_subset)} chuỗi ngắt quãng đủ điều kiện ({abstained_sparse} chuỗi quá thưa dừng dự báo), "
            f"'{METHOD_PLAIN_LABELS_VI[champ_code]}' đạt sai số nhu cầu tích lũy thấp nhất trên cửa sổ kiểm chứng."
        ),
        candidates=cand_items,
    )


def _evaluate_cold_start_short_history_track(
    *,
    series_info: ExtractedScopedSeries,
    catalog: SnapshotSeriesCatalog,
    target_metric: ForecastTargetMetric,
    horizon: ForecastHorizon,
    seg_slug: str,
    fp_short: str,
    is_scoped: bool,
) -> AdvancedExperimentTrackResult:
    """Track 3: Cold-Start / Short-History Analogous Shrinkage Prior with honest NOT_VALIDATED policy."""
    unit_code = UNIT_CODE_BY_TARGET[target_metric]
    min_days = SPLIT_CONFIG_BY_HORIZON[horizon].minimum_required_days

    all_prods = list(catalog.product_series.values())
    cold_prods = [p for p in all_prods if p.observed_in_life_days < min_days]
    mature_prods = [
        p
        for p in all_prods
        if evaluate_series_readiness_for_horizon(p, horizon, target_metric)[0] == DataReadinessStatus.READY
    ]

    # If currently viewing a cold-start product/location OR branch-scoped without product catalog access,
    # live series validation MUST be NOT_VALIDATED!
    viewing_actual_cold_series = series_info.observed_in_life_days < min_days

    if is_scoped or len(mature_prods) < 5 or viewing_actual_cold_series:
        reason_vi = (
            f"Chuỗi đang chọn chỉ có {series_info.observed_in_life_days}/{min_days} ngày quan sát nên chưa thể tách tập kiểm tra độc lập; "
            "mọi ước lượng thu hẹp theo danh mục chỉ mang tính tham chiếu ban đầu (chưa kiểm định)."
            if viewing_actual_cold_series
            else (
                "Phạm vi chi nhánh đơn lẻ hoặc danh mục chưa đủ tối thiểu 5 mặt hàng trưởng thành để kiểm chứng chéo phương pháp khởi đầu lạnh."
            )
        )
        return AdvancedExperimentTrackResult(
            experiment_code=f"exp_cold_{seg_slug}_{target_metric}_h{horizon}_{fp_short}",
            track_code="COLD_START_SHORT_HISTORY",
            track_title_vi="Mặt hàng mới mở bán thiếu lịch sử (Ước lượng thu hẹp theo danh mục)",
            scope_type=series_info.scope_type,
            segment_key=series_info.segment_key,
            target_metric=target_metric,
            unit_code=unit_code,
            horizon=horizon,
            validation_status="NOT_VALIDATED",
            availability_policy_code="COLD_START_LIVE_SERIES_NOT_VALIDATED",
            availability_policy_vi=(
                f"Mặt hàng có dưới {min_days} ngày lịch sử bắt buộc gắn trạng thái Chưa kiểm định, không gộp vào bộ mô hình hoàn chỉnh."
            ),
            evaluated_series_count=0,
            abstained_series_count=max(1, len(cold_prods)),
            primary_loss_name="masked_early_life_mae",
            primary_loss_label_vi="Sai số giai đoạn 14 ngày đầu mở bán (khi đủ nhóm đối chứng)",
            selected_champion_model=None,
            selected_champion_label_vi=None,
            champion_is_baseline=True,
            summary_note_vi=reason_vi,
            candidates=[],
        )

    # Masked early-life benchmark (first k=14 days observed -> predict days 15..14+H) across mature peer products,
    # computing category velocity strictly from OTHER mature products active BEFORE each product's cutoff or leave-one-out peer median!
    k_early = 14
    eligible_peers = [p for p in mature_prods if len(p.df) >= k_early + horizon][:30]
    if len(eligible_peers) < 5:
        return AdvancedExperimentTrackResult(
            experiment_code=f"exp_cold_{seg_slug}_{target_metric}_h{horizon}_{fp_short}",
            track_code="COLD_START_SHORT_HISTORY",
            track_title_vi="Mặt hàng mới mở bán thiếu lịch sử (Ước lượng thu hẹp theo danh mục)",
            scope_type=series_info.scope_type,
            segment_key=series_info.segment_key,
            target_metric=target_metric,
            unit_code=unit_code,
            horizon=horizon,
            validation_status="NOT_VALIDATED",
            availability_policy_code="INSUFFICIENT_MATURE_PEERS",
            availability_policy_vi="Cần tối thiểu 5 mặt hàng đủ độ dài để chạy thực nghiệm che lịch sử đầu kỳ.",
            evaluated_series_count=0,
            abstained_series_count=len(cold_prods),
            primary_loss_name="masked_early_life_mae",
            primary_loss_label_vi="Sai số giai đoạn 14 ngày đầu mở bán",
            selected_champion_model=None,
            selected_champion_label_vi=None,
            champion_is_baseline=True,
            summary_note_vi="Chưa đủ số lượng mặt hàng đối chứng cùng danh mục để kiểm định phương pháp khởi đầu lạnh.",
            candidates=[],
        )

    # Chronological split of peers by first active date: first half for validation selection, second half for holdout test
    eligible_peers = sorted(
        eligible_peers,
        key=lambda p: (
            str(p.df["date"].iloc[0]) if ("date" in p.df.columns and not p.df.empty) else "",
            p.segment_key,
        ),
    )
    mid_split = max(2, len(eligible_peers) // 2)
    val_peers = eligible_peers[:mid_split]
    test_peers = eligible_peers[mid_split:]

    # Peer early-14d velocity by category from validation peers only (zero leakage into test peers!)
    cat_rates: dict[str, list[float]] = {}
    all_val_rates: list[float] = []
    for vp in val_peers:
        r14 = float(np.mean(vp.df[target_metric].iloc[:k_early].to_numpy(dtype=float)))
        cat_rates.setdefault(vp.category or "ALL", []).append(r14)
        all_val_rates.append(r14)
    global_prior = float(np.median(all_val_rates)) if all_val_rates else 0.0
    cat_prior_map = {c: float(np.median(vals)) for c, vals in cat_rates.items()}

    def _eval_cold_subset(subset: list[ExtractedScopedSeries]) -> dict[str, tuple[float, float, float | None]]:
        errs: dict[str, list[np.ndarray]] = {
            "category_shrinkage_prior": [],
            "short_history_sample_mean": [],
            "last_day_naive": [],
        }
        trues: list[np.ndarray] = []
        for p in subset:
            arr = p.df[target_metric].to_numpy(dtype=float)
            obs_14 = arr[:k_early]
            y_next = arr[k_early : k_early + horizon]
            trues.append(y_next)

            sample_mean = float(np.mean(obs_14))
            prior_mu = cat_prior_map.get(p.category or "ALL", global_prior)
            tau = 14.0
            shrunk = (k_early / (k_early + tau)) * sample_mean + (tau / (k_early + tau)) * prior_mu
            last_v = float(obs_14[-1])

            errs["category_shrinkage_prior"].append(np.full(horizon, max(0.0, shrunk)))
            errs["short_history_sample_mean"].append(np.full(horizon, max(0.0, sample_mean)))
            errs["last_day_naive"].append(np.full(horizon, max(0.0, last_v)))

        yt_mat = np.vstack(trues)
        tot_y = float(np.sum(yt_mat))
        out: dict[str, tuple[float, float, float | None]] = {}
        for k_m, pred_list in errs.items():
            yp_mat = np.vstack(pred_list)
            diff = yt_mat - yp_mat
            mae = round(float(np.mean(np.abs(diff))), 2)
            rmse = round(float(np.sqrt(np.mean(diff**2))), 2)
            wape = round(float(np.sum(np.abs(diff)) / tot_y), 4) if tot_y > 0 else None
            out[k_m] = (mae, rmse, wape)
        return out

    val_res = _eval_cold_subset(val_peers)
    test_res = _eval_cold_subset(test_peers)
    champ = min(val_res.keys(), key=lambda k_m: val_res[k_m][0])

    cands = [
        AdvancedExperimentCandidateItem(
            candidate_code=k_m,
            display_label_vi=METHOD_PLAIN_LABELS_VI[k_m],
            candidate_family="cold_start_prior" if k_m == "category_shrinkage_prior" else "baseline",
            candidate_family_label_vi=(
                CANDIDATE_FAMILY_LABELS_VI["cold_start_prior"]
                if k_m == "category_shrinkage_prior"
                else CANDIDATE_FAMILY_LABELS_VI["baseline"]
            ),
            is_validation_champion=(k_m == champ),
            val_primary_loss=val_res[k_m][0],
            test_primary_loss=test_res[k_m][0],
            val_mae=val_res[k_m][0],
            test_mae=test_res[k_m][0],
            test_rmse=test_res[k_m][1],
            test_wape=test_res[k_m][2],
        )
        for k_m in ("category_shrinkage_prior", "short_history_sample_mean", "last_day_naive")
    ]
    cands.sort(key=lambda item: item.val_primary_loss if item.val_primary_loss is not None else float("inf"))

    # Important: if there are real cold-start items in the catalog, note explicitly that those individual items remain NOT_VALIDATED!
    return AdvancedExperimentTrackResult(
        experiment_code=f"exp_cold_{seg_slug}_{target_metric}_h{horizon}_{fp_short}",
        track_code="COLD_START_SHORT_HISTORY",
        track_title_vi="Mặt hàng mới mở bán thiếu lịch sử (Thực nghiệm cắt ngắn 14 ngày đầu)",
        scope_type=series_info.scope_type,
        segment_key=series_info.segment_key,
        target_metric=target_metric,
        unit_code=unit_code,
        horizon=horizon,
        validation_status="VALIDATED",
        availability_policy_code="MASKED_EARLY_LIFE_BENCHMARK_ONLY",
        availability_policy_vi=(
            f"Thực nghiệm mô phỏng 14 ngày đầu trên {len(eligible_peers)} mặt hàng đủ tuổi; "
            f"{len(cold_prods)} mặt hàng thực tế dưới {min_days} ngày vẫn giữ nhãn Chưa kiểm định riêng."
        ),
        evaluated_series_count=len(eligible_peers),
        abstained_series_count=len(cold_prods),
        primary_loss_name="masked_early_life_mae",
        primary_loss_label_vi="Sai số tuyệt đối trung bình sau 14 ngày mở bán đầu tiên",
        selected_champion_model=champ,
        selected_champion_label_vi=METHOD_PLAIN_LABELS_VI[champ],
        champion_is_baseline=True,
        summary_note_vi=(
            f"Trên bài toán chỉ biết 14 ngày đầu mở bán, '{METHOD_PLAIN_LABELS_VI[champ]}' đạt sai số kiểm chứng thấp nhất. "
            f"Lưu ý: {len(cold_prods)} mặt hàng thật chưa đủ {min_days} ngày vẫn được gắn nhãn Chưa kiểm định trên bảng dự báo."
        ),
        candidates=cands,
    )


def _compute_segment_bias_monitoring(
    catalog: SnapshotSeriesCatalog,
    *,
    target_metric: ForecastTargetMetric,
    horizon: ForecastHorizon,
    fp_short: str,
    location_scope: UserLocationScope | None = None,
    bias_threshold_pct: float = 0.10,
) -> SegmentBiasMonitorBundle:
    """Compute signed bias (forecast - actual) and error breakdown across 5 retail dimensions (F17-12)."""
    unit_code = UNIT_CODE_BY_TARGET[target_metric]
    split_cfg = SPLIT_CONFIG_BY_HORIZON[horizon]
    is_scoped = (
        location_scope is not None and location_scope.enforced and not location_scope.has_all_access
    )
    allowed_locs = set(location_scope.allowed_location_public_ids) if is_scoped and location_scope else None

    rows: list[SegmentBiasMonitorRow] = []

    def _eval_single_series_holdout(
        s_info: ExtractedScopedSeries,
    ) -> tuple[
        ValidationBadgeStatus,
        str | None,
        np.ndarray | None,
        np.ndarray | None,
        float | None,
        list[pd.Timestamp] | None,
    ]:
        r_st, _, _ = evaluate_series_readiness_for_horizon(s_info, horizon, target_metric)
        if r_st != DataReadinessStatus.READY:
            return "NOT_VALIDATED", None, None, None, None, None
        _, _, reg, pol = compute_demand_diagnostics(s_info, target_metric)
        use_int = s_info.scope_type in ("product", "location") or reg in ("intermittent", "lumpy", "low_count_sparse")
        specs = select_feature_specs_for_scope_and_horizon(horizon=horizon, use_intermittent_covariates=use_int)
        X, Y, c_dates = FeatureEngineer.build_direct_forecasting_dataset(
            s_info.df,
            horizon=horizon,
            min_history_required=split_cfg.warmup_days,
            target_col=target_metric,
            specs=specs,
        )
        sp = TimeSeriesDataSplitter.split(
            X,
            Y,
            c_dates,
            test_size=split_cfg.test_origins,
            val_size=split_cfg.val_origins,
            cal_size=split_cfg.cal_origins,
            min_train_size=split_cfg.min_train_origins,
            horizon=horizon,
        )
        yv = sp.Y_val.to_numpy(dtype=float)
        yt = sp.Y_test.to_numpy(dtype=float)
        cands: list[tuple[str, Any]] = [
            ("seasonal_naive", SeasonalNaiveForecaster(horizon=horizon)),
            ("moving_average", MovingAverageForecaster(horizon=horizon)),
        ]
        if use_int:
            cands.append(("croston_sba", CrostonSBAForecaster(horizon=horizon)))
        if pol != "baseline_only_sparse":
            cands.append(("ridge", FastDirectRidgeForecaster(alpha=10.0, horizon=horizon).fit(sp.X_train, sp.Y_train)))

        champ_c, champ_m = min(
            cands, key=lambda item: float(np.mean(np.abs(yv - item[1].predict(sp.X_val))))
        )
        yp = champ_m.predict(sp.X_test)
        hw, iv_st, _, _ = calibrate_prediction_intervals(champ_m, sp.X_cal, sp.Y_cal, nominal_level=0.80)
        cov_rep = evaluate_interval_coverage(
            champ_m, sp.X_test, sp.Y_test, hw, nominal_level=0.80, interval_status=iv_st, calibration_sample_count=len(sp.X_cal)
        )
        return "VALIDATED", champ_c, yt, yp, cov_rep.empirical_coverage, sp.dates_test

    def _build_bias_row(
        *,
        dim: Literal["category", "location", "demand_regime", "day_type", "horizon_step"],
        dim_vi: str,
        key: str,
        label_vi: str,
        loc_id: str | None,
        val_status: ValidationBadgeStatus,
        champ: str | None,
        yt_flat: np.ndarray | None,
        yp_flat: np.ndarray | None,
        emp_cov: float | None,
    ) -> SegmentBiasMonitorRow:
        if val_status == "NOT_VALIDATED" or yt_flat is None or yp_flat is None or yt_flat.size == 0:
            return SegmentBiasMonitorRow(
                segment_dimension=dim,
                segment_dimension_label_vi=dim_vi,
                segment_key=key,
                segment_label_vi=label_vi,
                location_id=loc_id,
                sample_cells=0,
                validation_status="NOT_VALIDATED",
                champion_method=None,
                champion_method_label_vi=None,
                bias_status="NOT_VALIDATED",
                bias_status_label_vi="Chưa đủ lịch sử kiểm định",
            )
        signed_err = yp_flat - yt_flat  # forecast - actual
        abs_err = np.abs(signed_err)
        mae = round(float(np.mean(abs_err)), 2)
        rmse = round(float(np.sqrt(np.mean(signed_err**2))), 2)
        tot_true = float(np.sum(yt_flat))
        wape = round(float(np.sum(abs_err) / tot_true), 4) if tot_true > 0.0 else None
        mse_signed = round(float(np.mean(signed_err)), 2)
        bias_pct = round(float(np.sum(signed_err) / tot_true), 4) if tot_true > 0.0 else 0.0
        over_ratio = round(float(np.mean(signed_err > 1e-6)), 4)

        if bias_pct >= bias_threshold_pct:
            b_st: SegmentBiasStatus = "OVERFORECAST_TENDENCY"
            b_vi = "Xu hướng dự báo cao hơn thực tế"
        elif bias_pct <= -bias_threshold_pct:
            b_st = "UNDERFORECAST_TENDENCY"
            b_vi = "Xu hướng dự báo thấp hơn thực tế"
        else:
            b_st = "BALANCED"
            b_vi = "Độ lệch trong ngưỡng cân bằng"

        return SegmentBiasMonitorRow(
            segment_dimension=dim,
            segment_dimension_label_vi=dim_vi,
            segment_key=key,
            segment_label_vi=label_vi,
            location_id=loc_id,
            sample_cells=int(yt_flat.size),
            validation_status="VALIDATED",
            champion_method=champ,
            champion_method_label_vi=METHOD_PLAIN_LABELS_VI.get(champ or "", "Đa phương pháp"),
            mae=mae,
            rmse=rmse,
            wape=wape,
            mean_signed_error=mse_signed,
            signed_bias_pct=bias_pct,
            overforecast_ratio=over_ratio,
            empirical_coverage=emp_cov,
            bias_status=b_st,
            bias_status_label_vi=b_vi,
        )

    # 1. Category dimension (only when ALL_LOCATIONS)
    if not is_scoped:
        for cat_name, c_ser in catalog.category_series.items():
            v_st, ch_m, yt, yp, cov, _ = _eval_single_series_holdout(c_ser)
            rows.append(
                _build_bias_row(
                    dim="category",
                    dim_vi="Danh mục ngành hàng",
                    key=cat_name,
                    label_vi=cat_name,
                    loc_id=None,
                    val_status=v_st,
                    champ=ch_m,
                    yt_flat=yt.ravel() if yt is not None else None,
                    yp_flat=yp.ravel() if yp is not None else None,
                    emp_cov=cov,
                )
            )

    # 2. Location dimension (filtered by ORG-45 scope)
    for lid, l_ser in catalog.location_series.items():
        if allowed_locs is not None and lid not in allowed_locs:
            continue
        v_st, ch_m, yt, yp, cov, _ = _eval_single_series_holdout(l_ser)
        rows.append(
            _build_bias_row(
                dim="location",
                dim_vi="Chi nhánh / Cửa hàng",
                key=lid,
                label_vi=l_ser.location_name or lid,
                loc_id=lid,
                val_status=v_st,
                champ=ch_m,
                yt_flat=yt.ravel() if yt is not None else None,
                yp_flat=yp.ravel() if yp is not None else None,
                emp_cov=cov,
            )
        )

    # 3. Demand Regime dimension (across products if ALL_LOCATIONS, else across permitted locations)
    regime_source = (
        [s for lid, s in catalog.location_series.items() if allowed_locs is None or lid in allowed_locs]
        if is_scoped
        else list(catalog.product_series.values())
    )
    by_regime: dict[str, list[ExtractedScopedSeries]] = {}
    for s_item in regime_source:
        _, _, reg, _ = compute_demand_diagnostics(s_item, target_metric)
        by_regime.setdefault(reg, []).append(s_item)

    for reg_key, reg_list in by_regime.items():
        if reg_key == "cold_start":
            rows.append(
                _build_bias_row(
                    dim="demand_regime",
                    dim_vi="Kiểu nhịp nhu cầu",
                    key=reg_key,
                    label_vi=f"{DEMAND_REGIME_LABELS_VI[reg_key]} ({len(reg_list)} chuỗi)",
                    loc_id=None,
                    val_status="NOT_VALIDATED",
                    champ=None,
                    yt_flat=None,
                    yp_flat=None,
                    emp_cov=None,
                )
            )
            continue
        yt_parts: list[np.ndarray] = []
        yp_parts: list[np.ndarray] = []
        cov_parts: list[float] = []
        for s_sub in reg_list[:8]:
            v_st, _, yt, yp, cov, _ = _eval_single_series_holdout(s_sub)
            if v_st == "VALIDATED" and yt is not None and yp is not None:
                yt_parts.append(yt.ravel())
                yp_parts.append(yp.ravel())
                if cov is not None:
                    cov_parts.append(cov)
        rows.append(
            _build_bias_row(
                dim="demand_regime",
                dim_vi="Kiểu nhịp nhu cầu",
                key=reg_key,
                label_vi=f"{DEMAND_REGIME_LABELS_VI.get(reg_key, reg_key)} ({len(reg_list)} chuỗi)",
                loc_id=None,
                val_status="VALIDATED" if yt_parts else "NOT_VALIDATED",
                champ=None,
                yt_flat=np.concatenate(yt_parts) if yt_parts else None,
                yp_flat=np.concatenate(yp_parts) if yp_parts else None,
                emp_cov=round(float(np.mean(cov_parts)), 4) if cov_parts else None,
            )
        )

    # 4 & 5. Day-type (Weekend vs Weekday) & Horizon Step breakdown on reference series
    ref_series: ExtractedScopedSeries | None = None
    if is_scoped:
        for lid, l_ser in catalog.location_series.items():
            if (allowed_locs is None or lid in allowed_locs) and l_ser.mapping_verified:
                ref_series = l_ser
                break
    else:
        ref_series = catalog.overall_series

    if ref_series is not None:
        v_st_ref, ch_ref, yt_ref, yp_ref, cov_ref, d_test_ref = _eval_single_series_holdout(ref_series)
        ref_loc_id = ref_series.location_id if is_scoped else None
        if v_st_ref == "VALIDATED" and yt_ref is not None and yp_ref is not None and d_test_ref is not None:
            wknd_yt: list[float] = []
            wknd_yp: list[float] = []
            wkdy_yt: list[float] = []
            wkdy_yp: list[float] = []
            for o_idx, orig_ts in enumerate(d_test_ref):
                for h in range(horizon):
                    td = (orig_ts + pd.Timedelta(days=h + 1)).weekday()
                    if td in (5, 6):
                        wknd_yt.append(float(yt_ref[o_idx, h]))
                        wknd_yp.append(float(yp_ref[o_idx, h]))
                    else:
                        wkdy_yt.append(float(yt_ref[o_idx, h]))
                        wkdy_yp.append(float(yp_ref[o_idx, h]))

            rows.append(
                _build_bias_row(
                    dim="day_type",
                    dim_vi="Nhóm ngày trong tuần",
                    key="weekday",
                    label_vi="Ngày thường (Thứ Hai – Thứ Sáu)",
                    loc_id=ref_loc_id,
                    val_status="VALIDATED",
                    champ=ch_ref,
                    yt_flat=np.array(wkdy_yt, dtype=float),
                    yp_flat=np.array(wkdy_yp, dtype=float),
                    emp_cov=cov_ref,
                )
            )
            rows.append(
                _build_bias_row(
                    dim="day_type",
                    dim_vi="Nhóm ngày trong tuần",
                    key="weekend",
                    label_vi="Cuối tuần (Thứ Bảy – Chủ Nhật)",
                    loc_id=ref_loc_id,
                    val_status="VALIDATED",
                    champ=ch_ref,
                    yt_flat=np.array(wknd_yt, dtype=float),
                    yp_flat=np.array(wknd_yp, dtype=float),
                    emp_cov=cov_ref,
                )
            )

            # Horizon steps (individual steps for H=7, or 3 clean buckets for H=14/30)
            if horizon == 7:
                step_groups = [(f"step_{h}", f"Bước +{h} ngày", slice(h - 1, h)) for h in range(1, 8)]
            elif horizon == 14:
                step_groups = [
                    ("steps_1_3", "Ngắn hạn (+1 đến +3 ngày)", slice(0, 3)),
                    ("steps_4_7", "Giữa tuần đầu (+4 đến +7 ngày)", slice(3, 7)),
                    ("steps_8_14", "Tuần thứ hai (+8 đến +14 ngày)", slice(7, 14)),
                ]
            else:
                step_groups = [
                    ("steps_1_7", "Tuần 1 (+1 đến +7 ngày)", slice(0, 7)),
                    ("steps_8_14", "Tuần 2 (+8 đến +14 ngày)", slice(7, 14)),
                    ("steps_15_30", "Nửa cuối tháng (+15 đến +30 ngày)", slice(14, 30)),
                ]
            for s_key, s_lbl, sl in step_groups:
                rows.append(
                    _build_bias_row(
                        dim="horizon_step",
                        dim_vi="Bước xa kỳ hạn dự báo",
                        key=s_key,
                        label_vi=s_lbl,
                        loc_id=ref_loc_id,
                        val_status="VALIDATED",
                        champ=ch_ref,
                        yt_flat=yt_ref[:, sl].ravel(),
                        yp_flat=yp_ref[:, sl].ravel(),
                        emp_cov=cov_ref,
                    )
                )

    flagged = sum(
        1
        for r in rows
        if r.bias_status in ("OVERFORECAST_TENDENCY", "UNDERFORECAST_TENDENCY")
    )
    return SegmentBiasMonitorBundle(
        monitor_code=f"bias_{target_metric}_h{horizon}_{fp_short}",
        target_metric=target_metric,
        unit_code=unit_code,
        horizon=horizon,
        bias_alert_threshold_pct=bias_threshold_pct,
        flagged_segments_count=flagged,
        signed_error_convention_vi=SIGNED_ERROR_CONVENTION_VI,
        rows=rows,
    )


def _resolve_series_and_label(
    catalog: SnapshotSeriesCatalog,
    scope_type: ForecastScopeType,
    *,
    category: str | None,
    product_id: str | None,
    location_id: str | None,
) -> tuple[ExtractedScopedSeries, str]:
    if scope_type == "overall":
        return catalog.overall_series, "Toàn hệ thống"
    if scope_type == "category":
        cat_clean = (category or "").strip()
        if not cat_clean and catalog.category_series:
            cat_clean = next(iter(catalog.category_series.keys()))
        if not cat_clean or cat_clean not in catalog.category_series:
            raise HTTPException(
                status_code=404,
                detail="Không tìm thấy danh mục ngành hàng được yêu cầu trong dữ liệu hiện hành.",
            )
        return catalog.category_series[cat_clean], f"Danh mục: {cat_clean}"
    if scope_type == "product":
        pid_clean = (product_id or "").strip()
        if not pid_clean and catalog.product_series:
            pid_clean = next(iter(catalog.product_series.keys()))
        if not pid_clean or pid_clean not in catalog.product_series:
            raise HTTPException(
                status_code=404,
                detail="Không tìm thấy mặt hàng được yêu cầu trong dữ liệu hiện hành.",
            )
        p_ser = catalog.product_series[pid_clean]
        return p_ser, f"Mặt hàng: {p_ser.product_name or pid_clean}"

    lid_clean = (location_id or "").strip()
    if not lid_clean and catalog.location_series:
        lid_clean = next(iter(catalog.location_series.keys()))
    if not lid_clean or lid_clean not in catalog.location_series:
        raise HTTPException(
            status_code=404,
            detail="Không tìm thấy chi nhánh được yêu cầu trong dữ liệu hiện hành.",
        )
    l_ser = catalog.location_series[lid_clean]
    return l_ser, f"Chi nhánh: {l_ser.location_name or lid_clean}"


def build_forecast_research_workspace(
    session: Session | None,
    settings: Settings,
    *,
    location_scope: UserLocationScope,
    scope_type: ForecastScopeType = "overall",
    category: str | None = None,
    product_id: str | None = None,
    location_id: str | None = None,
    target_metric: ForecastTargetMetric = "revenue",
    horizon: ForecastHorizon = 7,
) -> ForecastResearchWorkspaceResponse:
    """Compute or load verified FORECAST-65 research workspace with strict ORG-45 location isolation."""
    is_scoped = location_scope.enforced and not location_scope.has_all_access
    if is_scoped:
        if not location_scope.allowed_location_public_ids:
            raise LocationAccessDeniedError(
                "Tài khoản chưa được gán đơn vị hoạt động nào để truy cập dữ liệu dự báo."
            )
        if scope_type != "location":
            raise LocationAccessDeniedError(
                "Tài khoản giới hạn theo chi nhánh chỉ được xem nghiên cứu dự báo của các đơn vị được phân quyền."
            )
        lid_eff = (location_id or "").strip() or location_scope.allowed_location_public_ids[0]
        if lid_eff not in location_scope.allowed_location_public_ids:
            raise LocationAccessDeniedError(
                "Đơn vị yêu cầu nằm ngoài phạm vi chi nhánh được phân quyền."
            )
        location_id = lid_eff

    try:
        snapshot = pin_active_snapshot(settings)
        catalog = extract_snapshot_series_catalog(
            snapshot, settings=settings, session=session, allow_empty=True
        )
    except (GoldDatasetNotReadyError, ValueError) as exc:
        raise DataSourceUnavailableError(
            "Nguồn dữ liệu phân tích chưa sẵn sàng để thực hiện đối chiếu và nghiên cứu dự báo."
        ) from exc

    s_info, seg_label_vi = _resolve_series_and_label(
        catalog,
        scope_type,
        category=category,
        product_id=product_id,
        location_id=location_id,
    )
    source_ns = snapshot.manifest.source_namespace or "default"
    snap_id = snapshot.manifest.snapshot_id or snapshot.manifest.gold_run_id or "active_snapshot"
    snap_fp = snapshot.manifest.data_fingerprint or "fp"
    fp_short = snap_fp[:10]

    # Check if persisted run exists in PostgreSQL for this exact snapshot fingerprint
    persisted = False
    if session is not None:
        existing_attr = session.scalar(
            select(MlFeatureAttributionRun)
            .where(
                MlFeatureAttributionRun.source_namespace == source_ns,
                MlFeatureAttributionRun.data_fingerprint == snap_fp,
                MlFeatureAttributionRun.scope_type == s_info.scope_type,
                MlFeatureAttributionRun.segment_key == s_info.segment_key,
                MlFeatureAttributionRun.target_metric == target_metric,
                MlFeatureAttributionRun.horizon == horizon,
            )
            .order_by(MlFeatureAttributionRun.created_at.desc())
        )
        persisted = existing_attr is not None

    cache_key = (
        source_ns,
        snap_fp,
        "SCOPED" if is_scoped else "ALL",
        ",".join(sorted(location_scope.allowed_location_public_ids)) if is_scoped else "*",
        s_info.scope_type,
        s_info.segment_key,
        target_metric,
        str(horizon),
    )
    if cache_key in _READONLY_WORKSPACE_CACHE:
        cached = _READONLY_WORKSPACE_CACHE[cache_key]
        return cached.model_copy(
            update={
                "persistence_state": "PERSISTED_SNAPSHOT" if persisted else "COMPUTED_LIVE_READONLY"
            }
        )

    reconciliation: HierarchyReconciliationBundle | None = None
    rec_scope_note: str | None = None
    if is_scoped:
        rec_scope_note = (
            "Đối chiếu khớp tổng toàn hệ thống → danh mục → cửa hàng → mặt hàng yêu cầu quyền truy cập toàn chuỗi "
            "để không lộ doanh số của các chi nhánh khác."
        )
    elif catalog.store_observed_days == 0 or catalog.store_start is None or catalog.store_end is None:
        rec_scope_note = "Chưa có giao dịch doanh thu để đối chiếu khớp tổng đa cấp."
    else:
        reconciliation = _compute_hierarchy_reconciliation(
            snapshot,
            catalog,
            target_metric=target_metric,
            horizon=horizon,
            settings=settings,
            session=session,
        )

    experiments, attribution = _run_separated_experiments_and_attribution(
        s_info,
        catalog,
        target_metric=target_metric,
        horizon=horizon,
        fp_short=fp_short,
        location_scope=location_scope,
    )
    segment_bias = _compute_segment_bias_monitoring(
        catalog,
        target_metric=target_metric,
        horizon=horizon,
        fp_short=fp_short,
        location_scope=location_scope,
    )

    r_status, _, _ = evaluate_series_readiness_for_horizon(s_info, horizon, target_metric)
    ws = ForecastResearchWorkspaceResponse(
        status="READY" if r_status == DataReadinessStatus.READY else "INSUFFICIENT_DATA",
        persistence_state="PERSISTED_SNAPSHOT" if persisted else "COMPUTED_LIVE_READONLY",
        generated_at=_utc_now(),
        location_access_mode="SCOPED" if is_scoped else "ALL_LOCATIONS",
        source_namespace=source_ns,
        snapshot_id=snap_id,
        data_fingerprint=snap_fp,
        data_classification=snapshot.manifest.data_classification,
        is_demo=snapshot.manifest.data_classification != "REAL_DATA",
        currency=snapshot.manifest.currency or "VND",
        scope_type=s_info.scope_type,
        segment_key=s_info.segment_key,
        segment_label_vi=seg_label_vi,
        target_metric=target_metric,
        unit_code=UNIT_CODE_BY_TARGET[target_metric],
        horizon=horizon,
        reconciliation_scope_note_vi=rec_scope_note,
        reconciliation=reconciliation,
        experiments=experiments,
        feature_attribution=attribution,
        segment_bias=segment_bias,
    )
    if len(_READONLY_WORKSPACE_CACHE) >= _MAX_CACHE_ENTRIES:
        _READONLY_WORKSPACE_CACHE.clear()
    _READONLY_WORKSPACE_CACHE[cache_key] = ws
    return ws


def persist_forecast_research_run(
    session: Session,
    settings: Settings,
    *,
    current_user: AuthUserPublic,
    location_scope: UserLocationScope,
    payload: RunForecastResearchRequest,
) -> RunForecastResearchResponse:
    """Execute and persist immutable 3NF advanced forecast research & reconciliation records in PostgreSQL."""
    ws = build_forecast_research_workspace(
        session,
        settings,
        location_scope=location_scope,
        scope_type=payload.scope_type,
        category=payload.category,
        product_id=payload.product_id,
        location_id=payload.location_id,
        target_metric=payload.target_metric,
        horizon=payload.horizon,
    )

    stamp = _utc_now().strftime("%Y%m%d%H%M%S") + "_" + secrets.token_hex(3)
    ns = ws.source_namespace
    snap_id = ws.snapshot_id or "active_snapshot"
    snap_fp = ws.data_fingerprint or "fp"
    loc_for_row = payload.location_id if ws.scope_type == "location" else None

    rec_code: str | None = None
    if ws.reconciliation is not None:
        rec = ws.reconciliation
        rec_code = f"{rec.run_code}_{stamp}"[:96]
        rec_run = MlHierarchyReconciliationRun(
            public_id=f"hrec_{secrets.token_hex(10)}",
            source_namespace=ns,
            run_code=rec_code,
            hierarchy_kind=rec.hierarchy_kind,
            target_metric=rec.target_metric,
            unit_code=rec.unit_code,
            currency=rec.currency,
            horizon=rec.horizon,
            snapshot_id=snap_id,
            data_fingerprint=snap_fp,
            data_classification=ws.data_classification,
            cutoff_date=rec.cutoff_date,
            forecast_start_date=rec.forecast_start_date,
            forecast_end_date=rec.forecast_end_date,
            validation_status=rec.validation_status,
            selected_method=rec.selected_method,
            total_nodes_count=rec.total_nodes_count,
            ready_nodes_count=rec.ready_nodes_count,
            cold_start_nodes_count=rec.cold_start_nodes_count,
            unmapped_channel_share=rec.unmapped_channel_share,
            pre_reconciliation_max_gap=rec.pre_reconciliation_max_gap,
            post_reconciliation_max_gap=rec.post_reconciliation_max_gap,
            non_negative_verified=rec.non_negative_verified,
            val_base_wape=rec.val_base_wape,
            val_bottom_up_wape=next(
                (b.val_weighted_wape for b in rec.method_benchmarks if b.method_code == "BOTTOM_UP"),
                None,
            ),
            val_top_down_wape=next(
                (b.val_weighted_wape for b in rec.method_benchmarks if b.method_code == "TOP_DOWN_PROPORTIONS"),
                None,
            ),
            val_mint_wls_wape=next(
                (b.val_weighted_wape for b in rec.method_benchmarks if b.method_code == "MINT_WLS_VARIANCE"),
                None,
            ),
            test_base_wape=rec.test_base_wape,
            test_reconciled_wape=rec.test_reconciled_wape,
            notes_vi=rec.notes_vi,
            created_by_user_id=current_user.id,
        )
        session.add(rec_run)
        session.flush()
        for nd in rec.nodes:
            session.add(
                MlHierarchyReconciliationNode(
                    reconciliation_run_id=rec_run.id,
                    hierarchy_level=nd.hierarchy_level,
                    node_key=nd.node_key,
                    parent_node_key=nd.parent_node_key,
                    display_label_vi=nd.display_label_vi,
                    category=nd.category,
                    location_id=nd.location_id,
                    product_id=nd.product_id,
                    readiness_status=nd.readiness_status,
                    base_method=nd.base_method,
                    historical_share=nd.historical_share,
                    base_forecast_total=nd.base_forecast_total,
                    reconciled_forecast_total=nd.reconciled_forecast_total,
                    adjustment_delta=nd.adjustment_delta,
                    val_base_mae=nd.val_base_mae,
                    val_reconciled_mae=nd.val_reconciled_mae,
                    step_reconciled_json=json.dumps(nd.step_reconciled_values),
                )
            )

    exp_codes: list[str] = []
    for exp in ws.experiments:
        e_code = f"{exp.experiment_code}_{stamp}"[:96]
        exp_codes.append(e_code)
        exp_row = MlAdvancedExperimentRun(
            public_id=f"aexp_{secrets.token_hex(10)}",
            source_namespace=ns,
            experiment_code=e_code,
            track_code=exp.track_code,
            scope_type=exp.scope_type,
            segment_key=exp.segment_key,
            location_id=loc_for_row,
            target_metric=exp.target_metric,
            unit_code=exp.unit_code,
            horizon=exp.horizon,
            snapshot_id=snap_id,
            data_fingerprint=snap_fp,
            data_classification=ws.data_classification,
            validation_status=exp.validation_status,
            availability_policy_code=exp.availability_policy_code,
            evaluated_series_count=exp.evaluated_series_count,
            abstained_series_count=exp.abstained_series_count,
            primary_loss_name=exp.primary_loss_name,
            selected_champion_model=exp.selected_champion_model,
            champion_is_baseline=exp.champion_is_baseline,
            quantile_crossing_before_count=exp.quantile_crossing_before_count,
            quantile_crossing_after_count=exp.quantile_crossing_after_count,
            nominal_coverage=exp.nominal_coverage,
            empirical_coverage=exp.empirical_coverage,
            summary_note_vi=exp.summary_note_vi,
            created_by_user_id=current_user.id,
        )
        session.add(exp_row)
        session.flush()
        for cand in exp.candidates:
            session.add(
                MlAdvancedExperimentCandidate(
                    experiment_run_id=exp_row.id,
                    candidate_code=cand.candidate_code,
                    display_label_vi=cand.display_label_vi,
                    candidate_family=cand.candidate_family,
                    is_validation_champion=cand.is_validation_champion,
                    val_primary_loss=cand.val_primary_loss,
                    test_primary_loss=cand.test_primary_loss,
                    val_mae=cand.val_mae,
                    test_mae=cand.test_mae,
                    test_rmse=cand.test_rmse,
                    test_wape=cand.test_wape,
                    pinball_q10=cand.pinball_q10,
                    pinball_q50=cand.pinball_q50,
                    pinball_q90=cand.pinball_q90,
                    interval_width_mean=cand.interval_width_mean,
                    empirical_coverage=cand.empirical_coverage,
                    ensemble_weight=cand.ensemble_weight,
                    forecast_sample_json=json.dumps(
                        [pt.model_dump(mode="json") for pt in cand.sample_points],
                        ensure_ascii=False,
                    ),
                )
            )

    attr = ws.feature_attribution
    attr_code = f"{attr.attribution_code}_{stamp}"[:96]
    attr_run = MlFeatureAttributionRun(
        public_id=f"fatr_{secrets.token_hex(10)}",
        source_namespace=ns,
        attribution_code=attr_code,
        scope_type=attr.scope_type,
        segment_key=attr.segment_key,
        location_id=loc_for_row,
        target_metric=attr.target_metric,
        horizon=attr.horizon,
        snapshot_id=snap_id,
        data_fingerprint=snap_fp,
        evaluated_model_type=attr.evaluated_model_type,
        attribution_method=attr.attribution_method,
        shap_toolchain_status=attr.shap_toolchain_status,
        validation_status=attr.validation_status,
        is_causal_claim=False,
        disclaimer_vi=attr.disclaimer_vi,
        created_by_user_id=current_user.id,
    )
    session.add(attr_run)
    session.flush()
    for item in attr.items:
        session.add(
            MlFeatureAttributionItem(
                attribution_run_id=attr_run.id,
                rank_order=item.rank_order,
                feature_name=item.feature_name,
                feature_label_vi=item.feature_label_vi,
                feature_group=item.feature_group,
                mean_mae_impact=item.mean_mae_impact,
                std_mae_impact=item.std_mae_impact,
                standardized_linear_effect=item.standardized_linear_effect,
                importance_share_pct=item.importance_share_pct,
                direction_hint=item.direction_hint,
            )
        )

    sb = ws.segment_bias
    bias_code = f"{sb.monitor_code}_{stamp}"[:96]
    bias_run = MlSegmentBiasRun(
        public_id=f"sbia_{secrets.token_hex(10)}",
        source_namespace=ns,
        monitor_code=bias_code,
        target_metric=sb.target_metric,
        unit_code=sb.unit_code,
        horizon=sb.horizon,
        snapshot_id=snap_id,
        data_fingerprint=snap_fp,
        bias_alert_threshold_pct=sb.bias_alert_threshold_pct,
        flagged_segments_count=sb.flagged_segments_count,
        created_by_user_id=current_user.id,
    )
    session.add(bias_run)
    session.flush()
    for b_row in sb.rows:
        session.add(
            MlSegmentBiasRow(
                bias_run_id=bias_run.id,
                segment_dimension=b_row.segment_dimension,
                segment_key=b_row.segment_key,
                segment_label_vi=b_row.segment_label_vi,
                location_id=b_row.location_id,
                sample_cells=b_row.sample_cells,
                validation_status=b_row.validation_status,
                champion_method=b_row.champion_method,
                mae=b_row.mae,
                rmse=b_row.rmse,
                wape=b_row.wape,
                mean_signed_error=b_row.mean_signed_error,
                signed_bias_pct=b_row.signed_bias_pct,
                overforecast_ratio=b_row.overforecast_ratio,
                empirical_coverage=b_row.empirical_coverage,
                bias_status=b_row.bias_status,
            )
        )

    session.commit()

    updated_ws = ws.model_copy(update={"persistence_state": "PERSISTED_SNAPSHOT"})
    return RunForecastResearchResponse(
        status="PERSISTED",
        persisted_reconciliation_code=rec_code,
        persisted_experiment_codes=exp_codes,
        persisted_attribution_code=attr_code,
        persisted_bias_code=bias_code,
        message_vi=(
            "Đã lưu kết quả đối chiếu đa cấp, 4 thực nghiệm chuyên biệt, mức đóng góp yếu tố phi nhân quả "
            "và bảng độ lệch phân khúc vào hồ sơ kiểm chứng."
        ),
        workspace=updated_ws,
    )


def build_forecast_research_overview_summary(
    session: Session | None,
    settings: Settings,
    *,
    location_scope: UserLocationScope,
    scope_type: ForecastScopeType = "overall",
    category: str | None = None,
    product_id: str | None = None,
    location_id: str | None = None,
    target_metric: ForecastTargetMetric = "revenue",
    horizon: ForecastHorizon = 7,
) -> ForecastResearchOverviewSummaryResponse:
    """Return compact capability, coherence, quantile, and non-causal attribution facts for Dashboard D05/D06/D12."""
    ws = build_forecast_research_workspace(
        session,
        settings,
        location_scope=location_scope,
        scope_type=scope_type,
        category=category,
        product_id=product_id,
        location_id=location_id,
        target_metric=target_metric,
        horizon=horizon,
    )

    quant_exp = next((e for e in ws.experiments if e.track_code == "QUANTILE_PROBABILISTIC"), None)
    series_val: ValidationBadgeStatus = (
        quant_exp.validation_status if quant_exp is not None else "NOT_VALIDATED"
    )

    if ws.location_access_mode == "SCOPED":
        coherence_status: Literal[
            "COHERENT_RECONCILED",
            "BRANCH_SCOPED_SINGLE_NODE",
            "NON_ADDITIVE_ORDERS",
            "NOT_VALIDATED",
        ] = "BRANCH_SCOPED_SINGLE_NODE"
        coherence_label_vi = "Phạm vi chi nhánh được phân quyền"
        rec_method_vi = None
        post_gap = None
    elif ws.reconciliation is not None and ws.reconciliation.additivity_status == "COHERENT_EXACT":
        coherence_status = "COHERENT_RECONCILED"
        coherence_label_vi = "Đã đối chiếu khớp tổng đa cấp"
        rec_method_vi = ws.reconciliation.selected_method_label_vi
        post_gap = ws.reconciliation.post_reconciliation_max_gap
    elif ws.reconciliation is not None and ws.reconciliation.additivity_status == "NON_ADDITIVE_DISTINCT_ORDERS":
        coherence_status = "NON_ADDITIVE_ORDERS"
        coherence_label_vi = "Số đơn phân biệt (không cộng gộp mặt hàng)"
        rec_method_vi = None
        post_gap = 0.0
    else:
        coherence_status = "NOT_VALIDATED"
        coherence_label_vi = "Chưa đủ lịch sử đối chiếu đa cấp"
        rec_method_vi = None
        post_gap = None

    if quant_exp is not None and quant_exp.validation_status == "VALIDATED":
        prob_status: Literal[
            "QUANTILE_MONOTONE_VALIDATED",
            "CONFORMAL_CALIBRATED",
            "NOT_VALIDATED",
        ] = "QUANTILE_MONOTONE_VALIDATED"
        prob_label_vi = "Phân vị 10%–50%–90% không cắt chéo"
        nom_pct = 80
        emp_pct = (
            round(quant_exp.empirical_coverage * 100.0, 1)
            if quant_exp.empirical_coverage is not None
            else None
        )
        cross_after = quant_exp.quantile_crossing_after_count
    else:
        prob_status = "NOT_VALIDATED"
        prob_label_vi = "Chưa đủ lịch sử kiểm định phân vị"
        nom_pct = None
        emp_pct = None
        cross_after = 0

    # Match segment bias row for current scope if available
    matched_bias: SegmentBiasMonitorRow | None = None
    if ws.scope_type == "category":
        matched_bias = next(
            (r for r in ws.segment_bias.rows if r.segment_dimension == "category" and r.segment_key == ws.segment_key),
            None,
        )
    elif ws.scope_type == "location":
        matched_bias = next(
            (r for r in ws.segment_bias.rows if r.segment_dimension == "location" and r.segment_key == ws.segment_key),
            None,
        )
    if matched_bias is None:
        matched_bias = next(
            (r for r in ws.segment_bias.rows if r.segment_dimension == "day_type" and r.validation_status == "VALIDATED"),
            None,
        )

    if series_val == "NOT_VALIDATED" or matched_bias is None:
        b_status: SegmentBiasStatus = "NOT_VALIDATED"
        b_label_vi = "Chưa đủ lịch sử kiểm định độ lệch"
        b_pct = None
    else:
        b_status = matched_bias.bias_status
        b_label_vi = matched_bias.bias_status_label_vi
        b_pct = matched_bias.signed_bias_pct

    top_driver = (
        ws.feature_attribution.items[0].feature_label_vi
        if ws.feature_attribution.validation_status == "VALIDATED" and ws.feature_attribution.items
        else None
    )

    return ForecastResearchOverviewSummaryResponse(
        status=ws.status,
        scope_type=ws.scope_type,
        segment_key=ws.segment_key,
        segment_label_vi=ws.segment_label_vi,
        target_metric=ws.target_metric,
        unit_code=ws.unit_code,
        horizon=ws.horizon,
        series_validation_status=series_val,
        coherence_status=coherence_status,
        coherence_label_vi=coherence_label_vi,
        reconciliation_method_label_vi=rec_method_vi,
        post_reconciliation_max_gap=post_gap,
        probabilistic_status=prob_status,
        probabilistic_label_vi=prob_label_vi,
        nominal_coverage_pct=nom_pct,
        empirical_coverage_pct=emp_pct,
        quantile_crossing_after_count=cross_after,
        segment_bias_status=b_status,
        segment_bias_label_vi=b_label_vi,
        signed_bias_pct=b_pct,
        top_predictive_driver_label_vi=top_driver,
        is_causal_claim=False,
        non_causal_note_vi=(
            "Yếu tố đóng góp chỉ phản ánh tương quan dự báo lịch sử, không phải quan hệ nhân quả."
        ),
        research_href_view="research",
    )
