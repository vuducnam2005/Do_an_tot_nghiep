"""Multi-window chronological time-series backtesting (Expanding & Rolling windows).

Implements F17-02, F17-05, F17-07, F17-08, and F17-10:
- Strict target-date embargo at every fold boundary: max(train_target_dates) < min(eval_origin_dates).
- Independent per-fold refit of StandardScaler + Ridge + Step-Conditioned HistGradientBoosting (zero cross-fold leakage).
- Intermittent-demand Croston-SBA baseline & low-count baseline-only policy when series are sparse.
- Explicit accounting of evaluated cells vs distinct target dates vs overlapping target cells.
- Honest champion selection where a baseline wins whenever ML fails to beat it on CV.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np
import pandas as pd

from app.ml.baselines import (
    CrostonSBAForecaster,
    MovingAverageForecaster,
    NaiveForecaster,
    SeasonalNaiveForecaster,
)
from app.ml.evaluation import compute_metrics
from app.ml.models import (
    FastDirectRidgeForecaster,
    StepConditionedHistGradientBoostingForecaster,
)
from app.ml.schemas import ModelType, StepMetric
from app.ml.scoped_schemas import (
    BacktestAggregateCandidateSummary,
    BacktestCandidateFoldMetric,
    BacktestFoldResult,
    BacktestWindowStrategy,
    MultiWindowBacktestSuiteResult,
)

BASELINE_MODEL_TYPES: frozenset[ModelType] = frozenset(
    {
        ModelType.NAIVE,
        ModelType.SEASONAL_NAIVE,
        ModelType.MOVING_AVERAGE,
        ModelType.CROSTON_SBA,
    }
)
ML_MODEL_TYPES: frozenset[ModelType] = frozenset(
    {ModelType.RIDGE, ModelType.HIST_GRADIENT_BOOSTING}
)

CANDIDATE_ORDER: tuple[ModelType, ...] = (
    ModelType.NAIVE,
    ModelType.SEASONAL_NAIVE,
    ModelType.MOVING_AVERAGE,
    ModelType.RIDGE,
    ModelType.HIST_GRADIENT_BOOSTING,
)


def resolve_candidate_order(
    *,
    include_intermittent_baseline: bool = False,
    allow_ml_candidates: bool = True,
) -> tuple[ModelType, ...]:
    """Resolve ordered candidate tuple according to series demand regime & low-count policy."""
    baselines: list[ModelType] = [
        ModelType.NAIVE,
        ModelType.SEASONAL_NAIVE,
        ModelType.MOVING_AVERAGE,
    ]
    if include_intermittent_baseline:
        baselines.append(ModelType.CROSTON_SBA)
    if not allow_ml_candidates:
        return tuple(baselines)
    return (*baselines, ModelType.RIDGE, ModelType.HIST_GRADIENT_BOOSTING)


@dataclass(frozen=True)
class FoldSlicePlan:
    fold_index: int
    train_indices: list[int]
    eval_indices: list[int]


def plan_chronological_folds(
    cutoff_dates: list[pd.Timestamp],
    *,
    horizon: int,
    strategy: BacktestWindowStrategy,
    max_folds: int = 4,
    fold_eval_origins: int = 14,
    min_train_origins: int = 10,
    rolling_window_origins: int = 120,
) -> tuple[list[FoldSlicePlan], int | None]:
    """Build strictly chronological (train, eval) fold index slices with target-date embargo."""
    n = len(cutoff_dates)
    if horizon < 1 or max_folds < 1 or fold_eval_origins < 1 or min_train_origins < 1:
        raise ValueError("Invalid fold planning parameters.")
    for idx in range(1, n):
        if cutoff_dates[idx] <= cutoff_dates[idx - 1]:
            raise ValueError("cutoff_dates must be strictly increasing.")

    min_needed_single = min_train_origins + horizon + fold_eval_origins
    if n < min_needed_single:
        raise ValueError(
            f"Development pool has {n} origins, fewer than minimum {min_needed_single} "
            f"(min_train={min_train_origins} + embargo={horizon} + eval={fold_eval_origins})."
        )

    available_after_min_train = n - (min_train_origins + horizon)
    n_folds = min(max_folds, max(1, available_after_min_train // fold_eval_origins))

    spare_origins = n - (min_train_origins + horizon + n_folds * fold_eval_origins)
    initial_train_len = min_train_origins + min(max(0, spare_origins // 2), 110)

    first_eval_start = initial_train_len + horizon
    last_eval_start = n - fold_eval_origins
    if n_folds == 1 or first_eval_start >= last_eval_start:
        eval_starts = [last_eval_start]
        n_folds = 1
    else:
        raw_starts = np.linspace(first_eval_start, last_eval_start, num=n_folds)
        eval_starts = sorted({int(round(val)) for val in raw_starts})
        n_folds = len(eval_starts)

    effective_rolling: int | None = None
    if strategy == "rolling":
        effective_rolling = max(min_train_origins, min(rolling_window_origins, initial_train_len))

    plans: list[FoldSlicePlan] = []
    for k_idx, eval_start in enumerate(eval_starts, start=1):
        eval_end = min(n, eval_start + fold_eval_origins)
        eval_indices = list(range(eval_start, eval_end))
        min_eval_origin = pd.Timestamp(cutoff_dates[eval_indices[0]])

        eligible_train = [
            i
            for i in range(eval_start)
            if (pd.Timestamp(cutoff_dates[i]) + pd.Timedelta(days=horizon)) < min_eval_origin
        ]
        if len(eligible_train) < min_train_origins:
            raise ValueError(
                f"Fold {k_idx} has only {len(eligible_train)} embargo-safe train origins (< {min_train_origins})."
            )

        if strategy == "rolling" and effective_rolling is not None:
            train_indices = eligible_train[-effective_rolling:]
        else:
            train_indices = eligible_train

        plans.append(
            FoldSlicePlan(
                fold_index=k_idx,
                train_indices=train_indices,
                eval_indices=eval_indices,
            )
        )

    return plans, effective_rolling


def build_fresh_candidate_factories(
    horizon: int,
    *,
    hgbr_max_iter: int = 60,
) -> dict[ModelType, Callable[[], object]]:
    """Return zero-state candidate constructors so each fold fits independently from scratch."""
    return {
        ModelType.NAIVE: lambda: NaiveForecaster(horizon=horizon),
        ModelType.SEASONAL_NAIVE: lambda: SeasonalNaiveForecaster(horizon=horizon),
        ModelType.MOVING_AVERAGE: lambda: MovingAverageForecaster(horizon=horizon),
        ModelType.CROSTON_SBA: lambda: CrostonSBAForecaster(horizon=horizon, alpha=0.20),
        ModelType.RIDGE: lambda: FastDirectRidgeForecaster(horizon=horizon, alpha=10.0),
        ModelType.HIST_GRADIENT_BOOSTING: lambda: StepConditionedHistGradientBoostingForecaster(
            horizon=horizon,
            max_iter=hgbr_max_iter,
            max_leaf_nodes=23,
            min_samples_leaf=8,
            random_state=42,
        ),
    }


class MultiWindowBacktester:
    """Executes chronological expanding & rolling-window backtests on the pre-Calibration pool."""

    @classmethod
    def run_suite(
        cls,
        X_dev: pd.DataFrame,
        Y_dev: pd.DataFrame,
        dates_dev: list[pd.Timestamp],
        *,
        horizon: int,
        strategy: BacktestWindowStrategy,
        max_folds: int = 4,
        fold_eval_origins: int = 14,
        min_train_origins: int = 10,
        rolling_window_origins: int = 120,
        hgbr_max_iter: int = 60,
        include_intermittent_baseline: bool = False,
        allow_ml_candidates: bool = True,
    ) -> MultiWindowBacktestSuiteResult:
        plans, effective_rolling = plan_chronological_folds(
            dates_dev,
            horizon=horizon,
            strategy=strategy,
            max_folds=max_folds,
            fold_eval_origins=fold_eval_origins,
            min_train_origins=min_train_origins,
            rolling_window_origins=rolling_window_origins,
        )
        active_candidates = resolve_candidate_order(
            include_intermittent_baseline=include_intermittent_baseline,
            allow_ml_candidates=allow_ml_candidates,
        )
        factories = build_fresh_candidate_factories(horizon, hgbr_max_iter=hgbr_max_iter)

        fold_results: list[BacktestFoldResult] = []
        per_candidate_maes: dict[ModelType, list[float]] = {m: [] for m in active_candidates}
        per_candidate_rmses: dict[ModelType, list[float]] = {m: [] for m in active_candidates}
        per_candidate_wapes: dict[ModelType, list[float]] = {m: [] for m in active_candidates}
        per_candidate_steps: dict[ModelType, dict[int, list[StepMetric]]] = {
            m: {h: [] for h in range(1, horizon + 1)} for m in active_candidates
        }
        fold_wins: dict[ModelType, int] = {m: 0 for m in active_candidates}

        for plan in plans:
            X_tr = X_dev.iloc[plan.train_indices].reset_index(drop=True)
            Y_tr = Y_dev.iloc[plan.train_indices].reset_index(drop=True)
            X_ev = X_dev.iloc[plan.eval_indices].reset_index(drop=True)
            Y_ev = Y_dev.iloc[plan.eval_indices].reset_index(drop=True)
            y_true = Y_ev.to_numpy(dtype=float)

            train_origin_start = pd.Timestamp(dates_dev[plan.train_indices[0]]).date()
            train_origin_end = pd.Timestamp(dates_dev[plan.train_indices[-1]]).date()
            train_target_end = (
                pd.Timestamp(dates_dev[plan.train_indices[-1]]) + pd.Timedelta(days=horizon)
            ).date()

            eval_origin_start = pd.Timestamp(dates_dev[plan.eval_indices[0]]).date()
            eval_origin_end = pd.Timestamp(dates_dev[plan.eval_indices[-1]]).date()
            eval_target_start = (
                pd.Timestamp(dates_dev[plan.eval_indices[0]]) + pd.Timedelta(days=1)
            ).date()
            eval_target_end = (
                pd.Timestamp(dates_dev[plan.eval_indices[-1]]) + pd.Timedelta(days=horizon)
            ).date()

            distinct_dates = {
                (pd.Timestamp(dates_dev[idx]) + pd.Timedelta(days=h)).date()
                for idx in plan.eval_indices
                for h in range(1, horizon + 1)
            }
            origin_count = len(plan.eval_indices)
            evaluated_cells = origin_count * horizon
            distinct_target_dates = len(distinct_dates)
            overlapping_target_cells = evaluated_cells - distinct_target_dates

            cand_metrics: list[BacktestCandidateFoldMetric] = []
            for mtype in active_candidates:
                estimator = factories[mtype]()
                if hasattr(estimator, "fit"):
                    estimator.fit(X_tr, Y_tr)  # type: ignore[attr-defined]
                y_pred = np.maximum(0.0, np.asarray(estimator.predict(X_ev), dtype=float))  # type: ignore[attr-defined]
                eval_m = compute_metrics(
                    y_true,
                    y_pred,
                    start_date=eval_origin_start,
                    end_date=eval_origin_end,
                )
                mae = eval_m.mae
                rmse = eval_m.rmse
                wape = eval_m.wape
                steps = eval_m.horizon_step_metrics
                family = "baseline" if mtype in BASELINE_MODEL_TYPES else "ml"

                per_candidate_maes[mtype].append(mae)
                per_candidate_rmses[mtype].append(rmse)
                if wape is not None:
                    per_candidate_wapes[mtype].append(wape)
                for sm in steps:
                    per_candidate_steps[mtype][sm.step].append(sm)

                cand_metrics.append(
                    BacktestCandidateFoldMetric(
                        model_type=mtype,
                        model_family=family,
                        mae=mae,
                        rmse=rmse,
                        wape=wape,
                        step_metrics=steps,
                    )
                )

            best_fold_cand = min(
                cand_metrics,
                key=lambda c: (
                    c.wape if c.wape is not None else float("inf"),
                    c.mae,
                    c.rmse,
                    0 if c.model_family == "baseline" else 1,
                ),
            )
            fold_wins[best_fold_cand.model_type] += 1

            fold_results.append(
                BacktestFoldResult(
                    fold_index=plan.fold_index,
                    strategy=strategy,
                    train_origin_start=train_origin_start,
                    train_origin_end=train_origin_end,
                    train_target_end=train_target_end,
                    train_origins=len(plan.train_indices),
                    embargo_days=horizon,
                    eval_origin_start=eval_origin_start,
                    eval_origin_end=eval_origin_end,
                    eval_target_start=eval_target_start,
                    eval_target_end=eval_target_end,
                    origin_count=origin_count,
                    evaluated_cells=evaluated_cells,
                    distinct_target_dates=distinct_target_dates,
                    overlapping_target_cells=overlapping_target_cells,
                    candidates=cand_metrics,
                )
            )

        naive_mean_wape = (
            float(np.mean(per_candidate_wapes[ModelType.NAIVE]))
            if len(per_candidate_wapes[ModelType.NAIVE]) == len(plans)
            else None
        )

        agg_raw: list[BacktestAggregateCandidateSummary] = []
        for mtype in active_candidates:
            family = "baseline" if mtype in BASELINE_MODEL_TYPES else "ml"
            maes = per_candidate_maes[mtype]
            rmses = per_candidate_rmses[mtype]
            wapes = per_candidate_wapes[mtype]

            mean_mae = round(float(np.mean(maes)), 4)
            std_mae = round(float(np.std(maes, ddof=0)), 4)
            mean_rmse = round(float(np.mean(rmses)), 4)
            std_rmse = round(float(np.std(rmses, ddof=0)), 4)
            mean_wape = round(float(np.mean(wapes)), 6) if len(wapes) == len(plans) else None
            std_wape = round(float(np.std(wapes, ddof=0)), 6) if len(wapes) == len(plans) else None

            imp_vs_naive: float | None = None
            if naive_mean_wape is not None and naive_mean_wape > 0.0 and mean_wape is not None:
                imp_vs_naive = round(((naive_mean_wape - mean_wape) / naive_mean_wape) * 100.0, 2)

            mean_steps: list[StepMetric] = []
            for h in range(1, horizon + 1):
                step_list = per_candidate_steps[mtype][h]
                s_mae = round(float(np.mean([s.mae for s in step_list])), 4)
                s_rmse = round(float(np.mean([s.rmse for s in step_list])), 4)
                s_wapes = [s.wape for s in step_list if s.wape is not None]
                s_wape = (
                    round(float(np.mean(s_wapes)), 6)
                    if len(s_wapes) == len(step_list)
                    else None
                )
                mean_steps.append(StepMetric(step=h, mae=s_mae, rmse=s_rmse, wape=s_wape))

            agg_raw.append(
                BacktestAggregateCandidateSummary(
                    model_type=mtype,
                    model_family=family,
                    mean_mae=mean_mae,
                    std_mae=std_mae,
                    mean_rmse=mean_rmse,
                    std_rmse=std_rmse,
                    mean_wape=mean_wape,
                    std_wape=std_wape,
                    fold_wins=fold_wins[mtype],
                    improvement_vs_naive_pct=imp_vs_naive,
                    is_cv_champion=False,
                    mean_step_metrics=mean_steps,
                )
            )

        best_baseline = min(
            [c for c in agg_raw if c.model_family == "baseline"],
            key=lambda c: (c.mean_wape if c.mean_wape is not None else float("inf"), c.mean_mae, c.mean_rmse),
        )
        ml_candidates = [c for c in agg_raw if c.model_family == "ml"]
        best_ml = (
            min(
                ml_candidates,
                key=lambda c: (c.mean_wape if c.mean_wape is not None else float("inf"), c.mean_mae, c.mean_rmse),
            )
            if ml_candidates
            else None
        )

        # Honest champion selection: ML only wins if ML candidates are allowed AND strictly improve over best baseline!
        eps = 1e-9
        if best_ml is None:
            ml_beats_best_baseline = False
            selected_champion = best_baseline.model_type
            champion_is_ml = False
        else:
            if best_ml.mean_wape is not None and best_baseline.mean_wape is not None:
                ml_beats_best_baseline = best_ml.mean_wape < (best_baseline.mean_wape - eps)
            else:
                ml_beats_best_baseline = best_ml.mean_mae < (best_baseline.mean_mae - eps)
            selected_champion = (
                best_ml.model_type if ml_beats_best_baseline else best_baseline.model_type
            )
            champion_is_ml = ml_beats_best_baseline

        final_agg: list[BacktestAggregateCandidateSummary] = []
        for item in agg_raw:
            final_agg.append(
                item.model_copy(update={"is_cv_champion": item.model_type == selected_champion})
            )

        return MultiWindowBacktestSuiteResult(
            strategy=strategy,
            n_folds=len(plans),
            rolling_window_origins=effective_rolling,
            embargo_days=horizon,
            total_evaluated_origins=sum(f.origin_count for f in fold_results),
            total_evaluated_cells=sum(f.evaluated_cells for f in fold_results),
            total_overlapping_cells=sum(f.overlapping_target_cells for f in fold_results),
            selected_champion_type=selected_champion,
            champion_is_ml=champion_is_ml,
            ml_beats_best_baseline=ml_beats_best_baseline,
            best_ml_wape=best_ml.mean_wape if best_ml is not None else None,
            best_baseline_wape=best_baseline.mean_wape,
            folds=fold_results,
            aggregated_candidates=final_agg,
        )
