"""Target-aware chronological time-series splitting with horizon embargo."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

DEFAULT_HORIZON = 7
DEFAULT_WARMUP_DAYS = 14
DEFAULT_MIN_TRAIN_ORIGINS = 10
DEFAULT_VAL_ORIGINS = 14
DEFAULT_CAL_ORIGINS = 14
DEFAULT_TEST_ORIGINS = 14


@dataclass(frozen=True)
class SplitConfig:
    """Shared split & readiness configuration so readiness and training never diverge."""

    horizon: int = DEFAULT_HORIZON
    warmup_days: int = DEFAULT_WARMUP_DAYS
    min_train_origins: int = DEFAULT_MIN_TRAIN_ORIGINS
    val_origins: int = DEFAULT_VAL_ORIGINS
    cal_origins: int = DEFAULT_CAL_ORIGINS
    test_origins: int = DEFAULT_TEST_ORIGINS

    @property
    def num_boundaries(self) -> int:
        return 3 if self.cal_origins > 0 else 2

    @property
    def embargo_origins_per_boundary(self) -> int:
        # Conservative invariant: max(target_date of prev) < min(origin_date of next).
        # With daily spacing and target horizon H, max_target = origin + H => gap = H origins.
        return self.horizon

    @property
    def minimum_required_origins(self) -> int:
        return (
            self.min_train_origins
            + self.val_origins
            + self.cal_origins
            + self.test_origins
            + self.num_boundaries * self.embargo_origins_per_boundary
        )

    @property
    def minimum_required_days(self) -> int:
        # First valid origin index is (warmup_days - 1); last origin needs +horizon target days.
        return (self.warmup_days - 1) + self.horizon + self.minimum_required_origins


DEFAULT_SPLIT_CONFIG = SplitConfig()


@dataclass(frozen=True)
class TimeSeriesSplitData:
    X_train: pd.DataFrame
    Y_train: pd.DataFrame
    dates_train: list[pd.Timestamp]
    target_dates_train: list[pd.Timestamp]

    X_val: pd.DataFrame
    Y_val: pd.DataFrame
    dates_val: list[pd.Timestamp]
    target_dates_val: list[pd.Timestamp]

    X_cal: pd.DataFrame
    Y_cal: pd.DataFrame
    dates_cal: list[pd.Timestamp]
    target_dates_cal: list[pd.Timestamp]

    X_test: pd.DataFrame
    Y_test: pd.DataFrame
    dates_test: list[pd.Timestamp]
    target_dates_test: list[pd.Timestamp]

    dropped_boundary_origins: int
    horizon: int


def _slice_split(
    X: pd.DataFrame,
    Y: pd.DataFrame,
    cutoff_dates: list[pd.Timestamp],
    per_origin_targets: list[list[pd.Timestamp]],
    indices: list[int],
) -> tuple[pd.DataFrame, pd.DataFrame, list[pd.Timestamp], list[pd.Timestamp]]:
    if not indices:
        return (
            X.iloc[0:0].copy().reset_index(drop=True),
            Y.iloc[0:0].copy().reset_index(drop=True),
            [],
            [],
        )
    X_sub = X.iloc[indices].copy().reset_index(drop=True)
    Y_sub = Y.iloc[indices].copy().reset_index(drop=True)
    origin_list = [cutoff_dates[i] for i in indices]
    flat_targets = [td for i in indices for td in per_origin_targets[i]]
    return X_sub, Y_sub, origin_list, flat_targets


class TimeSeriesDataSplitter:
    """Partitions time-series features/targets chronologically: Train -> Val -> Cal -> Test.

    Enforces conservative target-date embargo at every split boundary:
        max(target_dates of earlier split) < min(origin_dates of later split).
    """

    @classmethod
    def split(
        cls,
        X: pd.DataFrame,
        Y: pd.DataFrame,
        cutoff_dates: list[pd.Timestamp],
        test_size: int = DEFAULT_TEST_ORIGINS,
        val_size: int = DEFAULT_VAL_ORIGINS,
        cal_size: int = DEFAULT_CAL_ORIGINS,
        min_train_size: int = DEFAULT_MIN_TRAIN_ORIGINS,
        horizon: int = DEFAULT_HORIZON,
        target_dates: list[list[pd.Timestamp]] | None = None,
    ) -> TimeSeriesSplitData:
        n_samples = len(X)
        if len(Y) != n_samples or len(cutoff_dates) != n_samples:
            raise ValueError("X, Y, and cutoff_dates must have identical lengths.")
        if horizon < 1 or test_size < 1 or val_size < 1 or cal_size < 0 or min_train_size < 1:
            raise ValueError("Invalid split sizes or horizon.")
        if n_samples == 0:
            raise ValueError("Cannot split empty dataset.")

        # Ensure strictly increasing cutoff_dates
        for idx in range(1, n_samples):
            if cutoff_dates[idx] <= cutoff_dates[idx - 1]:
                raise ValueError("cutoff_dates must be strictly chronologically ordered.")

        if target_dates is not None:
            if len(target_dates) != n_samples:
                raise ValueError("target_dates must match length of cutoff_dates.")
            per_origin_targets = target_dates
        else:
            per_origin_targets = [
                [pd.Timestamp(d) + pd.Timedelta(days=h) for h in range(1, horizon + 1)]
                for d in cutoff_dates
            ]

        max_target_per_origin = [max(row) for row in per_origin_targets]

        if n_samples < test_size:
            raise ValueError(f"Sample count ({n_samples}) is smaller than test_size ({test_size}).")

        test_indices = list(range(n_samples - test_size, n_samples))
        min_test_origin = cutoff_dates[test_indices[0]]

        if cal_size > 0:
            eligible_cal = [
                i for i in range(test_indices[0])
                if max_target_per_origin[i] < min_test_origin
            ]
            if len(eligible_cal) < cal_size:
                raise ValueError(
                    f"Not enough origins before test embargo for cal_size={cal_size} "
                    f"(available={len(eligible_cal)}, horizon={horizon})."
                )
            cal_indices = eligible_cal[-cal_size:]
            min_cal_origin = cutoff_dates[cal_indices[0]]
        else:
            cal_indices = []
            min_cal_origin = min_test_origin

        eligible_val = [
            i for i in range(cal_indices[0] if cal_indices else test_indices[0])
            if max_target_per_origin[i] < min_cal_origin
        ]
        if len(eligible_val) < val_size:
            raise ValueError(
                f"Not enough origins before calibration/test embargo for val_size={val_size} "
                f"(available={len(eligible_val)}, horizon={horizon})."
            )
        val_indices = eligible_val[-val_size:]
        min_val_origin = cutoff_dates[val_indices[0]]

        train_indices = [
            i for i in range(val_indices[0])
            if max_target_per_origin[i] < min_val_origin
        ]
        if len(train_indices) < min_train_size:
            raise ValueError(
                f"Train origins ({len(train_indices)}) below minimum required ({min_train_size}) "
                f"after target-aware embargo (horizon={horizon})."
            )

        X_train, Y_train, dates_train, target_dates_train = _slice_split(
            X, Y, cutoff_dates, per_origin_targets, train_indices
        )
        X_val, Y_val, dates_val, target_dates_val = _slice_split(
            X, Y, cutoff_dates, per_origin_targets, val_indices
        )
        X_cal, Y_cal, dates_cal, target_dates_cal = _slice_split(
            X, Y, cutoff_dates, per_origin_targets, cal_indices
        )
        X_test, Y_test, dates_test, target_dates_test = _slice_split(
            X, Y, cutoff_dates, per_origin_targets, test_indices
        )

        # Verify target-aware boundary invariants explicitly
        if max(target_dates_train) >= min(dates_val):
            raise ValueError("Target-date leakage detected at Train/Validation boundary.")
        if cal_indices:
            if max(target_dates_val) >= min(dates_cal):
                raise ValueError("Target-date leakage detected at Validation/Calibration boundary.")
            if max(target_dates_cal) >= min(dates_test):
                raise ValueError("Target-date leakage detected at Calibration/Test boundary.")
        else:
            if max(target_dates_val) >= min(dates_test):
                raise ValueError("Target-date leakage detected at Validation/Test boundary.")

        used_origins = len(train_indices) + len(val_indices) + len(cal_indices) + len(test_indices)
        dropped_boundary_origins = n_samples - used_origins

        return TimeSeriesSplitData(
            X_train=X_train,
            Y_train=Y_train,
            dates_train=dates_train,
            target_dates_train=target_dates_train,
            X_val=X_val,
            Y_val=Y_val,
            dates_val=dates_val,
            target_dates_val=target_dates_val,
            X_cal=X_cal,
            Y_cal=Y_cal,
            dates_cal=dates_cal,
            target_dates_cal=target_dates_cal,
            X_test=X_test,
            Y_test=Y_test,
            dates_test=dates_test,
            target_dates_test=target_dates_test,
            dropped_boundary_origins=dropped_boundary_origins,
            horizon=horizon,
        )
