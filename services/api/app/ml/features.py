"""Feature engineering for time-series retail forecasting (revenue, quantity, order_count).

Strictly enforces zero future data leakage through controlled causal feature specs,
shifted lags, rolling windows, and causal Croston-SBA states computed strictly at or before cutoff T.
Strategy: Direct Multi-step Forecasting (H = 7, H = 14, or H = 30).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class CausalFeatureSpec:
    """Controlled causal metadata proving zero future leakage for each feature (F17-08)."""

    name: str
    label_vi: str
    source_kind: Literal["calendar_at_cutoff", "target_history_up_to_cutoff"]
    min_offset_from_cutoff: int
    max_offset_from_cutoff: int
    required_warmup_days: int


FEATURE_SPECS: tuple[CausalFeatureSpec, ...] = (
    CausalFeatureSpec("day_of_week", "Thứ trong tuần tại ngày chốt", "calendar_at_cutoff", 0, 0, 1),
    CausalFeatureSpec("day_of_month", "Ngày trong tháng tại ngày chốt", "calendar_at_cutoff", 0, 0, 1),
    CausalFeatureSpec("month", "Tháng tại ngày chốt", "calendar_at_cutoff", 0, 0, 1),
    CausalFeatureSpec("is_weekend", "Cuối tuần tại ngày chốt", "calendar_at_cutoff", 0, 0, 1),
    CausalFeatureSpec("lag_1", "Giá trị quan sát ngày chốt (T)", "target_history_up_to_cutoff", 0, 0, 1),
    CausalFeatureSpec("lag_2", "Giá trị trễ 1 ngày trước chốt (T-1)", "target_history_up_to_cutoff", -1, -1, 2),
    CausalFeatureSpec("lag_3", "Giá trị trễ 2 ngày trước chốt (T-2)", "target_history_up_to_cutoff", -2, -2, 3),
    CausalFeatureSpec("lag_4", "Giá trị trễ 3 ngày trước chốt (T-3)", "target_history_up_to_cutoff", -3, -3, 4),
    CausalFeatureSpec("lag_5", "Giá trị trễ 4 ngày trước chốt (T-4)", "target_history_up_to_cutoff", -4, -4, 5),
    CausalFeatureSpec("lag_6", "Giá trị trễ 5 ngày trước chốt (T-5)", "target_history_up_to_cutoff", -5, -5, 6),
    CausalFeatureSpec("lag_7", "Giá trị cùng thứ tuần trước (T-6)", "target_history_up_to_cutoff", -6, -6, 7),
    CausalFeatureSpec("lag_14", "Giá trị cùng thứ 2 tuần trước (T-13)", "target_history_up_to_cutoff", -13, -13, 14),
    CausalFeatureSpec("rolling_mean_7", "Trung bình trượt 7 ngày đến ngày chốt (T-6..T)", "target_history_up_to_cutoff", -6, 0, 7),
    CausalFeatureSpec("rolling_std_7", "Độ lệch chuẩn 7 ngày đến ngày chốt (T-6..T)", "target_history_up_to_cutoff", -6, 0, 7),
)

FEATURE_SPECS_INTERMITTENT_H14: tuple[CausalFeatureSpec, ...] = (
    *FEATURE_SPECS,
    CausalFeatureSpec(
        "zero_ratio_14",
        "Tỷ lệ ngày không phát sinh giao dịch trong 14 ngày đến ngày chốt (T-13..T)",
        "target_history_up_to_cutoff",
        -13,
        0,
        14,
    ),
    CausalFeatureSpec(
        "croston_sba_14",
        "Nhịp cầu ngắt quãng hiệu chỉnh Syntetos-Boylan trên 14 ngày đến ngày chốt (T-13..T)",
        "target_history_up_to_cutoff",
        -13,
        0,
        14,
    ),
)

FEATURE_SPECS_H30: tuple[CausalFeatureSpec, ...] = (
    *FEATURE_SPECS,
    CausalFeatureSpec("lag_21", "Giá trị cùng thứ 3 tuần trước (T-20)", "target_history_up_to_cutoff", -20, -20, 21),
    CausalFeatureSpec("lag_28", "Giá trị cùng thứ 4 tuần trước (T-27)", "target_history_up_to_cutoff", -27, -27, 28),
    CausalFeatureSpec(
        "rolling_mean_14",
        "Trung bình trượt 14 ngày đến ngày chốt (T-13..T)",
        "target_history_up_to_cutoff",
        -13,
        0,
        14,
    ),
    CausalFeatureSpec(
        "rolling_mean_28",
        "Trung bình trượt 28 ngày đến ngày chốt (T-27..T)",
        "target_history_up_to_cutoff",
        -27,
        0,
        28,
    ),
    CausalFeatureSpec(
        "rolling_std_28",
        "Độ lệch chuẩn 28 ngày đến ngày chốt (T-27..T)",
        "target_history_up_to_cutoff",
        -27,
        0,
        28,
    ),
    CausalFeatureSpec(
        "zero_ratio_28",
        "Tỷ lệ ngày không phát sinh giao dịch trong 28 ngày đến ngày chốt (T-27..T)",
        "target_history_up_to_cutoff",
        -27,
        0,
        28,
    ),
    CausalFeatureSpec(
        "croston_sba_28",
        "Nhịp cầu ngắt quãng hiệu chỉnh Syntetos-Boylan trên 28 ngày đến ngày chốt (T-27..T)",
        "target_history_up_to_cutoff",
        -27,
        0,
        28,
    ),
)

FEATURE_NAMES = [spec.name for spec in FEATURE_SPECS]


def compute_causal_croston_sba(window_values: np.ndarray, alpha: float = 0.20) -> float:
    """Compute Syntetos-Boylan Approximation (Croston-SBA) rate strictly over window_values (<= cutoff)."""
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
    sba_factor = 1.0 - (alpha / 2.0)
    return max(0.0, float(sba_factor * (z / effective_interval)))


def select_feature_specs_for_scope_and_horizon(
    *,
    horizon: int,
    use_intermittent_covariates: bool = False,
) -> tuple[CausalFeatureSpec, ...]:
    """Return horizon- and regime-appropriate causal feature registry."""
    if horizon >= 30:
        return FEATURE_SPECS_H30
    if use_intermittent_covariates:
        return FEATURE_SPECS_INTERMITTENT_H14
    return FEATURE_SPECS


class FeatureEngineer:
    """Extracts calendar, lag, rolling, and intermittent-demand features strictly from past data (t <= cutoff)."""

    @staticmethod
    def verify_causal_feature_specs(specs: tuple[CausalFeatureSpec, ...] = FEATURE_SPECS) -> int:
        """Verify that every registered feature strictly accesses offsets <= 0 relative to cutoff T."""
        if not specs:
            raise ValueError("Feature specification registry must not be empty.")
        seen: set[str] = set()
        max_warmup = 1
        for spec in specs:
            if spec.name in seen:
                raise ValueError(f"Duplicate feature name in registry: {spec.name}")
            seen.add(spec.name)
            if spec.max_offset_from_cutoff > 0 or spec.min_offset_from_cutoff > spec.max_offset_from_cutoff:
                raise ValueError(
                    f"Causal leakage violation in feature '{spec.name}': "
                    f"offsets [{spec.min_offset_from_cutoff}, {spec.max_offset_from_cutoff}] exceed cutoff 0."
                )
            expected_warmup = abs(spec.min_offset_from_cutoff) + 1
            if spec.required_warmup_days < expected_warmup:
                raise ValueError(
                    f"Feature '{spec.name}' declares warmup {spec.required_warmup_days} < {expected_warmup}."
                )
            max_warmup = max(max_warmup, spec.required_warmup_days)
        return max_warmup

    @classmethod
    def extract_features_at_cutoff(
        cls,
        series: pd.Series,
        date_series: pd.Series,
        cutoff_idx: int,
        *,
        specs: tuple[CausalFeatureSpec, ...] = FEATURE_SPECS,
    ) -> dict[str, float]:
        """Extract feature dictionary at cutoff_idx strictly using values at <= cutoff_idx."""
        required_warmup = cls.verify_causal_feature_specs(specs)
        if cutoff_idx < required_warmup - 1:
            raise ValueError(
                f"Need at least {required_warmup} historical days before/including cutoff "
                f"(cutoff_idx >= {required_warmup - 1}), got {cutoff_idx}."
            )
        if cutoff_idx >= len(series):
            raise IndexError(f"cutoff_idx {cutoff_idx} out of bounds for length {len(series)}.")

        cutoff_date = date_series.iloc[cutoff_idx]
        dow = cutoff_date.weekday()
        dom = cutoff_date.day
        month = cutoff_date.month
        is_weekend = 1.0 if dow in (5, 6) else 0.0

        arr = series.iloc[: cutoff_idx + 1].to_numpy(dtype=float)
        lags = {f"lag_{k}": float(arr[cutoff_idx - (k - 1)]) for k in range(1, 8)}
        lags["lag_14"] = float(arr[cutoff_idx - 13])

        window_7 = arr[cutoff_idx - 6 : cutoff_idx + 1]
        rolling_mean_7 = float(np.mean(window_7))
        rolling_std_7 = float(np.std(window_7, ddof=1)) if window_7.size > 1 else 0.0

        row: dict[str, float] = {
            "day_of_week": float(dow),
            "day_of_month": float(dom),
            "month": float(month),
            "is_weekend": is_weekend,
            **lags,
            "rolling_mean_7": rolling_mean_7,
            "rolling_std_7": rolling_std_7,
        }

        spec_names = {s.name for s in specs}
        if "zero_ratio_14" in spec_names or "croston_sba_14" in spec_names or "rolling_mean_14" in spec_names:
            window_14 = arr[cutoff_idx - 13 : cutoff_idx + 1]
            if "rolling_mean_14" in spec_names:
                row["rolling_mean_14"] = float(np.mean(window_14))
            if "zero_ratio_14" in spec_names:
                row["zero_ratio_14"] = float(np.mean(window_14 <= 0.0))
            if "croston_sba_14" in spec_names:
                row["croston_sba_14"] = compute_causal_croston_sba(window_14)

        if (
            "lag_21" in spec_names
            or "lag_28" in spec_names
            or "rolling_mean_28" in spec_names
            or "rolling_std_28" in spec_names
            or "zero_ratio_28" in spec_names
            or "croston_sba_28" in spec_names
        ):
            window_28 = arr[cutoff_idx - 27 : cutoff_idx + 1]
            if "lag_21" in spec_names:
                row["lag_21"] = float(arr[cutoff_idx - 20])
            if "lag_28" in spec_names:
                row["lag_28"] = float(arr[cutoff_idx - 27])
            if "rolling_mean_28" in spec_names:
                row["rolling_mean_28"] = float(np.mean(window_28))
            if "rolling_std_28" in spec_names:
                row["rolling_std_28"] = float(np.std(window_28, ddof=1)) if window_28.size > 1 else 0.0
            if "zero_ratio_28" in spec_names:
                row["zero_ratio_28"] = float(np.mean(window_28 <= 0.0))
            if "croston_sba_28" in spec_names:
                row["croston_sba_28"] = compute_causal_croston_sba(window_28)

        return {s.name: row[s.name] for s in specs}

    @classmethod
    def build_direct_forecasting_dataset(
        cls,
        df: pd.DataFrame,
        horizon: int = 7,
        min_history_required: int | None = None,
        *,
        target_col: str = "revenue",
        specs: tuple[CausalFeatureSpec, ...] = FEATURE_SPECS,
    ) -> tuple[pd.DataFrame, pd.DataFrame, list[pd.Timestamp]]:
        """Construct X (features at cutoff t) and Y (targets for t+1 .. t+H) with vectorized numpy slicing.

        Ensures that for any observation row t:
        - X[t] is computed strictly from series values <= t.
        - Y[t, h] is the actual target value at t + h for h in [1..horizon].
        """
        required_warmup = cls.verify_causal_feature_specs(specs)
        eff_min_history = required_warmup if min_history_required is None else min_history_required
        if horizon < 1:
            raise ValueError(f"horizon must be >= 1, got {horizon}")
        if eff_min_history < required_warmup:
            raise ValueError(
                f"min_history_required must be >= {required_warmup} for causal feature registry, got {eff_min_history}"
            )
        if target_col not in df.columns:
            raise ValueError(f"Missing target column '{target_col}' in DataFrame.")
        if len(df) < eff_min_history + horizon:
            raise ValueError(
                f"Data length ({len(df)}) is too short to construct features (needs >= {eff_min_history + horizon})"
            )

        vals = df[target_col].to_numpy(dtype=float)
        date_series = pd.to_datetime(df["date"]).reset_index(drop=True)
        if not date_series.is_monotonic_increasing or date_series.duplicated().any():
            raise ValueError("Input series dates must be strictly increasing and unique.")

        start_idx = eff_min_history - 1
        end_exclusive = len(df) - horizon
        t_idx = np.arange(start_idx, end_exclusive, dtype=int)
        cutoff_dates = [date_series.iloc[int(t)] for t in t_idx]

        dts = date_series.iloc[t_idx]
        dow = dts.dt.weekday.to_numpy(dtype=float)
        dom = dts.dt.day.to_numpy(dtype=float)
        month = dts.dt.month.to_numpy(dtype=float)
        is_weekend = np.where((dow == 5.0) | (dow == 6.0), 1.0, 0.0)

        cols_data: dict[str, np.ndarray] = {
            "day_of_week": dow,
            "day_of_month": dom,
            "month": month,
            "is_weekend": is_weekend,
        }
        for k in range(1, 8):
            cols_data[f"lag_{k}"] = vals[t_idx - (k - 1)]
        cols_data["lag_14"] = vals[t_idx - 13]

        s_pd = pd.Series(vals)
        cols_data["rolling_mean_7"] = s_pd.rolling(7).mean().to_numpy(dtype=float)[t_idx]
        cols_data["rolling_std_7"] = s_pd.rolling(7).std(ddof=1).fillna(0.0).to_numpy(dtype=float)[t_idx]

        spec_names = {s.name for s in specs}
        if "rolling_mean_14" in spec_names:
            cols_data["rolling_mean_14"] = s_pd.rolling(14).mean().to_numpy(dtype=float)[t_idx]
        if "zero_ratio_14" in spec_names:
            z14 = pd.Series((vals <= 0.0).astype(float)).rolling(14).mean().to_numpy(dtype=float)[t_idx]
            cols_data["zero_ratio_14"] = z14
        if "croston_sba_14" in spec_names:
            cols_data["croston_sba_14"] = np.array(
                [compute_causal_croston_sba(vals[int(t) - 13 : int(t) + 1]) for t in t_idx],
                dtype=float,
            )

        if "lag_21" in spec_names:
            cols_data["lag_21"] = vals[t_idx - 20]
        if "lag_28" in spec_names:
            cols_data["lag_28"] = vals[t_idx - 27]
        if "rolling_mean_28" in spec_names:
            cols_data["rolling_mean_28"] = s_pd.rolling(28).mean().to_numpy(dtype=float)[t_idx]
        if "rolling_std_28" in spec_names:
            cols_data["rolling_std_28"] = s_pd.rolling(28).std(ddof=1).fillna(0.0).to_numpy(dtype=float)[t_idx]
        if "zero_ratio_28" in spec_names:
            z28 = pd.Series((vals <= 0.0).astype(float)).rolling(28).mean().to_numpy(dtype=float)[t_idx]
            cols_data["zero_ratio_28"] = z28
        if "croston_sba_28" in spec_names:
            cols_data["croston_sba_28"] = np.array(
                [compute_causal_croston_sba(vals[int(t) - 27 : int(t) + 1]) for t in t_idx],
                dtype=float,
            )

        ordered_names = [s.name for s in specs]
        X_df = pd.DataFrame({name: cols_data[name] for name in ordered_names}, columns=ordered_names)
        Y_df = pd.DataFrame(
            {f"y_step_{h}": vals[t_idx + h] for h in range(1, horizon + 1)}
        )
        return X_df, Y_df, cutoff_dates
