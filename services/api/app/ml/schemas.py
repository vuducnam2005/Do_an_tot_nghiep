"""Pydantic schemas and data contracts for Machine Learning forecasting."""

from __future__ import annotations

from datetime import date as dt_date, datetime as dt_datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

PROTOCOL_VERSION = "target-aware-h7-v1"


class ModelType(str, Enum):
    NAIVE = "naive"
    SEASONAL_NAIVE = "seasonal_naive"
    MOVING_AVERAGE = "moving_average"
    CROSTON_SBA = "croston_sba"
    RIDGE = "ridge"
    HIST_GRADIENT_BOOSTING = "hist_gradient_boosting"


class ModelStatus(str, Enum):
    NOT_TRAINED = "NOT_TRAINED"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    TRAINED = "TRAINED"
    VALIDATED = "VALIDATED"
    RELEASED = "RELEASED"
    FAILED = "FAILED"


class DataReadinessStatus(str, Enum):
    NOT_READY = "NOT_READY"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    READY = "READY"


class IntervalStatus(str, Enum):
    CALIBRATED = "CALIBRATED"
    UNAVAILABLE = "UNAVAILABLE"
    LEGACY_UNVERIFIED = "LEGACY_UNVERIFIED"


class StepMetric(BaseModel):
    step: int = Field(ge=1, le=30, description="Horizon step (1 to H)")
    mae: float = Field(ge=0.0, description="Mean Absolute Error at this horizon step")
    rmse: float = Field(ge=0.0, description="Root Mean Squared Error at this horizon step")
    mape: float | None = None
    mape_valid_count: int | None = Field(default=None, ge=0)
    mape_skipped_count: int | None = Field(default=None, ge=0)
    wape: float | None = Field(
        default=None,
        ge=0.0,
        description="Weighted Absolute Percentage Error ratio at this step (null when actual sum is 0)",
    )


class EvaluationMetrics(BaseModel):
    mae: float = Field(ge=0.0, description="Overall Mean Absolute Error across all evaluation points")
    rmse: float = Field(ge=0.0, description="Overall Root Mean Squared Error")
    wape: float | None = Field(
        default=None,
        ge=0.0,
        description="Weighted Absolute Percentage Error ratio (null when total actual is 0)",
    )
    mape: float | None = Field(default=None, description="Mean Absolute Percentage Error (%) if zero-safe")
    mape_valid_count: int | None = Field(default=None, ge=0, description="Count of cells with actual > 0 used in MAPE")
    mape_skipped_count: int | None = Field(default=None, ge=0, description="Count of cells with actual <= 0 skipped by MAPE")
    eval_period_start: dt_date = Field(description="Start date of evaluation window")
    eval_period_end: dt_date = Field(description="End date of evaluation window")
    num_eval_points: int = Field(ge=1, description="Number of evaluation origins evaluated")
    horizon_step_metrics: list[StepMetric] = Field(
        default_factory=list,
        description="Detailed metric breakdown by horizon step 1..H",
    )


class BaselineComparison(BaseModel):
    model_type: str = Field(description="Model type identifier")
    display_name: str = Field(description="Friendly display name in Vietnamese")
    mae: float = Field(ge=0.0, description="Mean Absolute Error in VND")
    rmse: float = Field(ge=0.0, description="Root Mean Squared Error in VND")
    wape: float | None = Field(
        default=None,
        ge=0.0,
        description="Weighted Absolute Percentage Error ratio (null when total actual is 0)",
    )
    mae_improvement_pct: float | None = Field(
        default=None,
        description="Percentage improvement of MAE compared to Naive baseline (> 0 is better)",
    )
    is_champion: bool = Field(
        default=False,
        description="Whether this model is the validation-selected champion (preserved on test table)",
    )
    model_family: str = Field(
        default="unknown",
        description="Candidate family: baseline | ml | unknown",
    )
    selection_role: str | None = Field(
        default=None,
        description="Role in evaluation: validation_champion | preferred_override | candidate | baseline",
    )


class StepCoverageMetric(BaseModel):
    step: int = Field(ge=1, le=30, description="Horizon step (1 to H)")
    sample_count: int = Field(ge=0, description="Number of test origins evaluated at this step")
    covered_count: int = Field(ge=0, description="Number of test observations falling within calibrated bounds")
    empirical_coverage: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Measured empirical coverage ratio on holdout test at this step",
    )
    half_width: float | None = Field(
        default=None,
        ge=0.0,
        description="Calibrated symmetric half-width (VND) for this step",
    )


class IntervalCalibrationReport(BaseModel):
    status: IntervalStatus = Field(description="Calibration status for prediction intervals")
    method: str | None = Field(default=None, description="Calibration method identifier")
    nominal_level: float | None = Field(
        default=None,
        gt=0.0,
        lt=1.0,
        description="Target nominal coverage level (e.g. 0.80)",
    )
    calibration_sample_count: int = Field(default=0, ge=0, description="Origins in dedicated calibration split")
    test_sample_count: int = Field(default=0, ge=0, description="Total origin x horizon cells evaluated on test")
    empirical_coverage: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Overall measured empirical coverage ratio on holdout test",
    )
    step_coverage: list[StepCoverageMetric] = Field(default_factory=list)
    notes: str | None = Field(default=None, description="Method description and sample-size/dependence limitations")


class ModelMetadata(BaseModel):
    model_config = ConfigDict(extra="ignore")

    model_id: str
    model_type: ModelType
    display_name: str
    version: str = "1.0.0"
    protocol_version: str | None = None
    trained_at: dt_datetime
    dataset_name: str
    dataset_checksum: str
    source_identity: dict[str, Any] | None = None
    calendar_evidence: dict[str, Any] | None = None
    data_classification: str = "DEMO_SYNTHETIC_DATA"
    source_currency: str = "VND"
    total_days: int
    train_days: int
    val_days: int
    cal_days: int = 0
    test_days: int
    forecast_horizon: int = 7
    features_list: list[str]
    metrics: EvaluationMetrics
    artifact_filename: str
    artifact_checksum: str
    status: ModelStatus = ModelStatus.VALIDATED
    is_demo: bool = True
    selection_mode: str | None = None
    validation_champion_id: str | None = None
    interval_method: str | None = None
    nominal_confidence_level: float | None = None
    calibration_sample_count: int = 0
    calibration_half_widths: list[float] | None = None
    split_config: dict[str, Any] | None = None
    disclaimer: str = "Kết quả đánh giá trên tập dữ liệu thử nghiệm/giả lập, không phải cam kết doanh thu thực tế."


class ForecastPoint(BaseModel):
    step: int = Field(ge=1, le=30, description="Step in forecast horizon (1 = tomorrow)")
    date: dt_date = Field(description="Forecast date YYYY-MM-DD")
    predicted_revenue: int = Field(ge=0, description="Predicted revenue in VND")
    lower_bound: int | None = Field(default=None, ge=0, description="Lower prediction bound (nullable when uncalibrated)")
    upper_bound: int | None = Field(default=None, ge=0, description="Upper prediction bound (nullable when uncalibrated)")
    confidence_level: float | None = Field(
        default=None,
        gt=0.0,
        lt=1.0,
        description="Nominal confidence interval level in (0, 1) when calibrated",
    )

    @model_validator(mode="after")
    def _validate_interval_consistency(self) -> ForecastPoint:
        fields = (self.lower_bound, self.upper_bound, self.confidence_level)
        if all(item is None for item in fields):
            return self
        if any(item is None for item in fields):
            raise ValueError("lower_bound, upper_bound, and confidence_level must all be provided or all be null")
        assert self.lower_bound is not None and self.upper_bound is not None
        if not (0 <= self.lower_bound <= self.predicted_revenue <= self.upper_bound):
            raise ValueError("Prediction interval must satisfy 0 <= lower_bound <= predicted_revenue <= upper_bound")
        return self


class HistoricalContextPoint(BaseModel):
    date: dt_date
    actual_revenue: int


class ForecastResponse(BaseModel):
    forecast_id: str
    model_id: str
    model_type: str
    model_display_name: str
    generated_at: dt_datetime
    cutoff_date: dt_date
    forecast_start_date: dt_date
    forecast_end_date: dt_date
    forecast_horizon: int = 7
    total_forecast_revenue: int = Field(ge=0, description="Sum of predicted revenue over horizon")
    currency: str = "VND"
    source_identity: dict[str, Any] | None = None
    interval_status: IntervalStatus = Field(
        default=IntervalStatus.LEGACY_UNVERIFIED,
        description="Interval calibration verification state",
    )
    interval_method: str | None = Field(
        default=None,
        description="Method used for calibrated intervals, or null when unavailable/legacy",
    )
    predictions: list[ForecastPoint]
    historical_context: list[HistoricalContextPoint]
    metrics_summary: dict[str, Any]
    data_classification: str = "DEMO_SYNTHETIC_DATA"
    is_demo: bool = True
    disclaimer: str = (
        "Dự báo được tính toán từ mô hình Machine Learning trên dữ liệu thử nghiệm. "
        "Số liệu chỉ mang tính chất tham khảo cho vận hành, không phải doanh thu cam kết."
    )


class ForecastStatusResponse(BaseModel):
    status: str
    model_status: ModelStatus
    data_readiness: DataReadinessStatus
    active_model_id: str | None = None
    active_model_type: str | None = None
    active_model_name: str | None = None
    protocol_version: str | None = None
    last_trained_at: dt_datetime | None = None
    training_data_days: int | None = None
    observed_data_days: int | None = None
    missing_days_count: int = 0
    calendar_policy: str = "reject"
    forecast_horizon: int = 7
    active_mae: float | None = None
    active_wape: float | None = None
    data_classification: str = "DEMO_SYNTHETIC_DATA"
    message: str


class EvaluationDetailResponse(BaseModel):
    model_id: str
    source_identity: dict[str, Any] | None = None
    candidate_metrics: dict[str, Any] = Field(default_factory=dict)
    model_type: str
    display_name: str
    comparison_table: list[BaselineComparison]
    step_metrics: list[StepMetric]
    evaluation_window: dict[str, Any]
    residual_analysis: dict[str, Any]
    interval_calibration: IntervalCalibrationReport | None = None
    limitations: list[str]
    disclaimer: str
