"""Baseline forecasting models for retail sales (including intermittent-demand Croston-SBA)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.ml.features import compute_causal_croston_sba


class NaiveForecaster:
    """Baseline A: Predicts the latest known observation (y_T) for all horizon steps."""

    def __init__(self, horizon: int = 7) -> None:
        if horizon < 1:
            raise ValueError(f"horizon must be >= 1, got {horizon}")
        self.horizon = horizon

    def predict(self, X: pd.DataFrame, horizon: int | None = None) -> np.ndarray:
        effective_horizon = self.horizon if horizon is None else horizon
        if effective_horizon < 1:
            raise ValueError(f"horizon must be >= 1, got {effective_horizon}")
        if "lag_1" not in X.columns:
            raise ValueError("NaiveForecaster requires 'lag_1' column in X.")
        last_val = X["lag_1"].to_numpy(dtype=float)
        return np.repeat(last_val[:, np.newaxis], effective_horizon, axis=1)


class SeasonalNaiveForecaster:
    """Baseline B: Predicts the same day of the previous week (y_{T + h - 7 * ceil(h/7)}).

    For H=7 at origin T, returns [y(T-6), y(T-5), y(T-4), y(T-3), y(T-2), y(T-1), y(T)]
    corresponding to [lag_7, lag_6, lag_5, lag_4, lag_3, lag_2, lag_1].
    For H=14 and H=30, repeats the weekly pattern across steps 1..H using strictly observed lags <= T.
    """

    def __init__(self, horizon: int = 7) -> None:
        if horizon < 1:
            raise ValueError(f"horizon must be >= 1, got {horizon}")
        self.horizon = horizon

    def predict(self, X: pd.DataFrame, horizon: int | None = None) -> np.ndarray:
        effective_horizon = self.horizon if horizon is None else horizon
        if effective_horizon < 1:
            raise ValueError(f"horizon must be >= 1, got {effective_horizon}")
        required = [f"lag_{k}" for k in range(1, 8)]
        missing = [col for col in required if col not in X.columns]
        if missing:
            raise ValueError(
                f"SeasonalNaiveForecaster requires columns {required}; missing {missing}."
            )

        preds = []
        for h in range(1, effective_horizon + 1):
            season_pos = (h - 1) % 7 + 1  # 1..7 repeating weekly
            lag_col = f"lag_{8 - season_pos}"  # h=1 -> lag_7 (T-6), ..., h=7 -> lag_1 (T)
            preds.append(X[lag_col].to_numpy(dtype=float))
        return np.column_stack(preds)


class MovingAverageForecaster:
    """Baseline C: Predicts 7-day historical moving average (rolling_mean_7) for all steps."""

    def __init__(self, horizon: int = 7) -> None:
        if horizon < 1:
            raise ValueError(f"horizon must be >= 1, got {horizon}")
        self.horizon = horizon

    def predict(self, X: pd.DataFrame, horizon: int | None = None) -> np.ndarray:
        effective_horizon = self.horizon if horizon is None else horizon
        if effective_horizon < 1:
            raise ValueError(f"horizon must be >= 1, got {effective_horizon}")
        if "rolling_mean_7" not in X.columns:
            raise ValueError("MovingAverageForecaster requires 'rolling_mean_7' column in X.")
        ma_val = X["rolling_mean_7"].to_numpy(dtype=float)
        return np.repeat(ma_val[:, np.newaxis], effective_horizon, axis=1)


class CrostonSBAForecaster:
    """Baseline D (Intermittent Demand): Syntetos-Boylan Approximation (Croston-SBA).

    Separates non-zero demand size z_t from inter-demand interval p_t strictly up to cutoff T
    and applies the Syntetos-Boylan debiasing factor (1 - alpha / 2) to prevent systematic
    positive bias on sparse/intermittent SKU and store series.
    """

    def __init__(self, horizon: int = 7, alpha: float = 0.20) -> None:
        if horizon < 1:
            raise ValueError(f"horizon must be >= 1, got {horizon}")
        if not (0.0 < alpha < 1.0):
            raise ValueError(f"alpha must be in (0, 1), got {alpha}")
        self.horizon = horizon
        self.alpha = alpha

    def predict(self, X: pd.DataFrame, horizon: int | None = None) -> np.ndarray:
        effective_horizon = self.horizon if horizon is None else horizon
        if effective_horizon < 1:
            raise ValueError(f"horizon must be >= 1, got {effective_horizon}")

        if "croston_sba_28" in X.columns:
            rates = np.maximum(0.0, X["croston_sba_28"].to_numpy(dtype=float))
        elif "croston_sba_14" in X.columns:
            rates = np.maximum(0.0, X["croston_sba_14"].to_numpy(dtype=float))
        else:
            lag_cols = [f"lag_{k}" for k in range(7, 0, -1)]
            missing = [c for c in lag_cols if c not in X.columns]
            if missing:
                raise ValueError(
                    f"CrostonSBAForecaster requires croston_sba_* or {lag_cols}; missing {missing}."
                )
            lag_mat = X[lag_cols].to_numpy(dtype=float)
            rates = np.array(
                [compute_causal_croston_sba(row, alpha=self.alpha) for row in lag_mat],
                dtype=float,
            )

        return np.repeat(rates[:, np.newaxis], effective_horizon, axis=1)
