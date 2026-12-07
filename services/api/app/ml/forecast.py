"""Forecast generation and calibrated prediction intervals."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
import pandas as pd

from app.ml.features import FEATURE_NAMES, FeatureEngineer
from app.ml.schemas import (
    PROTOCOL_VERSION,
    ForecastPoint,
    ForecastResponse,
    HistoricalContextPoint,
    IntervalStatus,
    ModelMetadata,
)


class ForecastGenerator:
    """Generates H-day future revenue forecasts from a selected model and optional calibration."""

    @classmethod
    def generate(
        cls,
        model_obj: Any,
        metadata: ModelMetadata,
        historical_df: pd.DataFrame,
        horizon: int = 7,
        confidence_level: float = 0.80,
        half_widths: list[float] | None = None,
        interval_status: IntervalStatus | None = None,
        interval_method: str | None = None,
        empirical_coverage: float | None = None,
        calibration_samples: int | None = None,
    ) -> ForecastResponse:
        """Produce H-step forecast starting from the day after the last historical date."""
        if len(historical_df) < 14:
            raise ValueError(
                f"Need at least 14 days of history to extract forecast features, got {len(historical_df)}"
            )

        series = historical_df["revenue"].reset_index(drop=True)
        date_series = pd.to_datetime(historical_df["date"]).reset_index(drop=True)

        cutoff_idx = len(historical_df) - 1
        cutoff_date = date_series.iloc[cutoff_idx].date()

        feats = FeatureEngineer.extract_features_at_cutoff(series, date_series, cutoff_idx=cutoff_idx)
        feature_cols = metadata.features_list or FEATURE_NAMES
        X_cutoff = pd.DataFrame([{col: feats[col] for col in feature_cols}], columns=feature_cols)

        preds_matrix = np.asarray(model_obj.predict(X_cutoff), dtype=float)
        preds_1d = preds_matrix[0]
        if len(preds_1d) != horizon:
            raise ValueError(f"Model predicted {len(preds_1d)} steps, expected horizon={horizon}.")

        resolved_widths = half_widths
        if resolved_widths is None and metadata.protocol_version == PROTOCOL_VERSION:
            resolved_widths = metadata.calibration_half_widths

        if resolved_widths is not None and len(resolved_widths) == horizon:
            resolved_status = interval_status or IntervalStatus.CALIBRATED
            resolved_method = interval_method or metadata.interval_method
            resolved_conf = metadata.nominal_confidence_level or confidence_level
        else:
            resolved_status = IntervalStatus.UNAVAILABLE
            resolved_method = None
            resolved_widths = None
            resolved_conf = None

        forecast_points: list[ForecastPoint] = []
        for h in range(horizon):
            step = h + 1
            f_date = cutoff_date + timedelta(days=step)
            pred_val = max(0, int(round(float(preds_1d[h]))))

            if resolved_status == IntervalStatus.CALIBRATED and resolved_widths is not None:
                margin = float(resolved_widths[h])
                lower: int | None = max(0, int(round(pred_val - margin)))
                upper: int | None = max(pred_val, int(round(pred_val + margin)))
                point_conf: float | None = resolved_conf
            else:
                lower = None
                upper = None
                point_conf = None

            forecast_points.append(
                ForecastPoint(
                    step=step,
                    date=f_date,
                    predicted_revenue=pred_val,
                    lower_bound=lower,
                    upper_bound=upper,
                    confidence_level=point_conf,
                )
            )

        hist_slice = historical_df.tail(14)
        hist_points = [
            HistoricalContextPoint(
                date=row["date"],
                actual_revenue=int(row["revenue"]),
            )
            for _, row in hist_slice.iterrows()
        ]

        total_rev = sum(p.predicted_revenue for p in forecast_points)

        return ForecastResponse(
            forecast_id=f"fc_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}",
            model_id=metadata.model_id,
            model_type=metadata.model_type.value,
            model_display_name=metadata.display_name,
            generated_at=datetime.now(timezone.utc),
            cutoff_date=cutoff_date,
            forecast_start_date=cutoff_date + timedelta(days=1),
            forecast_end_date=cutoff_date + timedelta(days=horizon),
            forecast_horizon=horizon,
            total_forecast_revenue=total_rev,
            currency=metadata.source_currency,
            source_identity=metadata.source_identity,
            interval_status=resolved_status,
            interval_method=resolved_method,
            predictions=forecast_points,
            historical_context=hist_points,
            metrics_summary={
                "protocol_version": PROTOCOL_VERSION,
                "mae": metadata.metrics.mae,
                "rmse": metadata.metrics.rmse,
                "wape": metadata.metrics.wape,
                "mape": metadata.metrics.mape,
                "test_days": metadata.test_days,
                "test_origins": metadata.test_days,
                "nominal_confidence_level": resolved_conf,
                "empirical_coverage": empirical_coverage,
                "calibration_samples": calibration_samples if calibration_samples is not None else metadata.calibration_sample_count,
            },
            data_classification=metadata.data_classification,
            is_demo=metadata.is_demo,
            disclaimer=metadata.disclaimer,
        )
