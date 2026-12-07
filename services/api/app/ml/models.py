"""Scikit-learn Machine Learning forecasters using Direct Multi-step strategy."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler


class DirectRidgeForecaster:
    """Direct Multi-step forecasting using Ridge Regression with StandardScaler."""

    def __init__(self, alpha: float = 1.0, horizon: int = 7) -> None:
        self.alpha = alpha
        self.horizon = horizon
        self.scaler = StandardScaler()
        self.models: list[Ridge] = [Ridge(alpha=alpha) for _ in range(horizon)]
        self.is_fitted = False
        self.residual_stds: np.ndarray = np.zeros(horizon)

    def fit(self, X_train: pd.DataFrame, Y_train: pd.DataFrame) -> DirectRidgeForecaster:
        X_scaled = self.scaler.fit_transform(X_train)
        residuals = []
        for h in range(self.horizon):
            target_col = f"y_step_{h + 1}"
            y_col = Y_train[target_col].to_numpy()
            self.models[h].fit(X_scaled, y_col)
            preds = self.models[h].predict(X_scaled)
            res = y_col - preds
            residuals.append(float(np.std(res, ddof=1)) if len(res) > 1 else 0.0)

        self.residual_stds = np.array(residuals)
        self.is_fitted = True
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        if not self.is_fitted:
            raise RuntimeError("Model is not fitted yet.")
        X_scaled = self.scaler.transform(X)
        step_preds = [self.models[h].predict(X_scaled) for h in range(self.horizon)]
        matrix = np.column_stack(step_preds)
        return np.maximum(0.0, matrix)


class FastDirectRidgeForecaster:
    """Vectorized multi-output Direct Ridge forecaster (exact closed-form across all H steps)."""

    def __init__(self, alpha: float = 10.0, horizon: int = 7) -> None:
        self.alpha = alpha
        self.horizon = horizon
        self.scaler = StandardScaler()
        self.model = Ridge(alpha=alpha)
        self.feature_cols_: list[str] = []
        self.is_fitted = False
        self.residual_stds: np.ndarray = np.zeros(horizon)

    def fit(self, X_train: pd.DataFrame, Y_train: pd.DataFrame) -> FastDirectRidgeForecaster:
        self.feature_cols_ = list(X_train.columns)
        X_arr = X_train.to_numpy(dtype=float)
        target_cols = [f"y_step_{h}" for h in range(1, self.horizon + 1)]
        Y_arr = Y_train[target_cols].to_numpy(dtype=float)
        X_scaled = self.scaler.fit_transform(X_arr)
        self.model.fit(X_scaled, Y_arr)
        preds = np.asarray(self.model.predict(X_scaled), dtype=float).reshape(len(X_arr), self.horizon)
        res = Y_arr - preds
        self.residual_stds = (
            np.std(res, axis=0, ddof=1) if len(X_arr) > 1 else np.zeros(self.horizon)
        )
        self.is_fitted = True
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        if not self.is_fitted:
            raise RuntimeError("Model is not fitted yet.")
        X_arr = X[self.feature_cols_].to_numpy(dtype=float) if self.feature_cols_ else X.to_numpy(dtype=float)
        X_scaled = self.scaler.transform(X_arr)
        matrix = np.asarray(self.model.predict(X_scaled), dtype=float).reshape(len(X_arr), self.horizon)
        return np.maximum(0.0, matrix)


class DirectHistGradientBoostingForecaster:
    """Direct Multi-step forecasting using HistGradientBoostingRegressor (Phase 04 compatible)."""

    def __init__(
        self,
        max_iter: int = 100,
        min_samples_leaf: int = 5,
        random_state: int = 42,
        horizon: int = 7,
    ) -> None:
        self.max_iter = max_iter
        self.min_samples_leaf = min_samples_leaf
        self.random_state = random_state
        self.horizon = horizon
        self.models: list[HistGradientBoostingRegressor] = [
            HistGradientBoostingRegressor(
                max_iter=max_iter,
                min_samples_leaf=min_samples_leaf,
                random_state=random_state + h,
            )
            for h in range(horizon)
        ]
        self.is_fitted = False
        self.residual_stds: np.ndarray = np.zeros(horizon)

    def fit(self, X_train: pd.DataFrame, Y_train: pd.DataFrame) -> DirectHistGradientBoostingForecaster:
        residuals = []
        for h in range(self.horizon):
            target_col = f"y_step_{h + 1}"
            y_col = Y_train[target_col].to_numpy()
            self.models[h].fit(X_train, y_col)
            preds = self.models[h].predict(X_train)
            res = y_col - preds
            residuals.append(float(np.std(res, ddof=1)) if len(res) > 1 else 0.0)

        self.residual_stds = np.array(residuals)
        self.is_fitted = True
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        if not self.is_fitted:
            raise RuntimeError("Model is not fitted yet.")
        step_preds = [self.models[h].predict(X) for h in range(self.horizon)]
        matrix = np.column_stack(step_preds)
        return np.maximum(0.0, matrix)


class StepConditionedHistGradientBoostingForecaster:
    """Joint Step-Conditioned Direct HistGradientBoostingRegressor across steps 1..H.

    Strictly causal (zero future leakage): conditions on X_cutoff (<= T), deterministic
    step index h in 1..H, deterministic target weekday/weekend at (T + h), and the exact
    matching weekday lag observed at <= T. Pools statistical strength across horizons
    while running ~40x faster than fitting 30 disconnected GBDT ensembles per fold.
    """

    def __init__(
        self,
        max_iter: int = 60,
        max_leaf_nodes: int = 23,
        min_samples_leaf: int = 10,
        random_state: int = 42,
        horizon: int = 7,
    ) -> None:
        self.max_iter = max_iter
        self.max_leaf_nodes = max_leaf_nodes
        self.min_samples_leaf = min_samples_leaf
        self.random_state = random_state
        self.horizon = horizon
        self.feature_cols_: list[str] = []
        self._dow_col_idx: int = 0
        self._lag_col_indices: list[int] = []
        self.model = HistGradientBoostingRegressor(
            max_iter=max_iter,
            max_leaf_nodes=max_leaf_nodes,
            min_samples_leaf=min_samples_leaf,
            random_state=random_state,
        )
        self.is_fitted = False
        self.residual_stds: np.ndarray = np.zeros(horizon)

    def _build_joint_design_matrix(self, X: pd.DataFrame) -> np.ndarray:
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

        # Matching weekday lag strictly <= T: step h maps to lag_{8 - ((h-1)%7 + 1)}
        season_slot_per_h = np.array([(h - 1) % 7 for h in range(1, H + 1)], dtype=int)
        lag_cols_for_h = np.array([self._lag_col_indices[6 - s] for s in season_slot_per_h], dtype=int)
        row_idx = np.repeat(np.arange(n_rows, dtype=int), H)
        col_idx = np.tile(lag_cols_for_h, n_rows)
        matched_weekday_lag = X_arr[row_idx, col_idx]

        return np.column_stack(
            [X_rep, steps, step_ratio, target_dow, target_weekend, matched_weekday_lag]
        )

    def fit(
        self, X_train: pd.DataFrame, Y_train: pd.DataFrame
    ) -> StepConditionedHistGradientBoostingForecaster:
        self.feature_cols_ = list(X_train.columns)
        self._dow_col_idx = self.feature_cols_.index("day_of_week")
        self._lag_col_indices = [self.feature_cols_.index(f"lag_{k}") for k in range(1, 8)]

        target_cols = [f"y_step_{h}" for h in range(1, self.horizon + 1)]
        Y_arr = Y_train[target_cols].to_numpy(dtype=float)

        X_joint = self._build_joint_design_matrix(X_train)
        y_joint = Y_arr.ravel()
        self.model.fit(X_joint, y_joint)

        preds = np.maximum(
            0.0, np.asarray(self.model.predict(X_joint), dtype=float).reshape(len(X_train), self.horizon)
        )
        res = Y_arr - preds
        self.residual_stds = (
            np.std(res, axis=0, ddof=1) if len(X_train) > 1 else np.zeros(self.horizon)
        )
        self.is_fitted = True
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        if not self.is_fitted:
            raise RuntimeError("Model is not fitted yet.")
        X_joint = self._build_joint_design_matrix(X)
        preds = np.asarray(self.model.predict(X_joint), dtype=float).reshape(len(X), self.horizon)
        return np.maximum(0.0, preds)
