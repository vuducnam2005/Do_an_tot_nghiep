"""Pydantic v2 contracts for FORECAST-33A/33B multi-window backtest & multi-scope/horizon forecasting."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.ml.schemas import (
    BaselineComparison,
    DataReadinessStatus,
    IntervalStatus,
    ModelStatus,
    ModelType,
    StepCoverageMetric,
    StepMetric,
)

ForecastScopeType = Literal["overall", "category", "product", "location"]
ForecastTargetMetric = Literal["revenue", "quantity", "order_count"]
ForecastUnitCode = Literal["VND", "UNITS", "ORDERS"]
ForecastHorizon = Literal[7, 14, 30]
BacktestWindowStrategy = Literal["expanding", "rolling"]

DemandRegime = Literal[
    "smooth",
    "erratic",
    "intermittent",
    "lumpy",
    "low_count_sparse",
    "cold_start",
]

ForecastPolicyMode = Literal[
    "full_competition",
    "intermittent_and_ml_competition",
    "baseline_only_sparse",
    "abstain_cold_start",
    "abstain_ultra_sparse",
    "abstain_unmapped",
]

PROTOCOL_VERSION_H7_V2 = "target-aware-h7-multifold-v2"
PROTOCOL_VERSION_H14_V2 = "target-aware-h14-multifold-v2"
PROTOCOL_VERSION_H30_V2 = "target-aware-h30-multifold-v2"


class CausalFeatureSpecItem(BaseModel):
    name: str
    label_vi: str
    source_kind: Literal["calendar_at_cutoff", "target_history_up_to_cutoff"]
    min_offset_from_cutoff: int = Field(le=0)
    max_offset_from_cutoff: int = Field(le=0)
    required_warmup_days: int = Field(ge=1)


class CovariateAvailabilityItem(BaseModel):
    covariate_group: str
    label_vi: str
    available_for_horizon: bool
    availability_basis: Literal[
        "known_at_cutoff",
        "deterministic_calendar",
        "unavailable_future_input",
    ]
    note_vi: str


class BacktestCandidateFoldMetric(BaseModel):
    model_type: ModelType
    model_family: Literal["baseline", "ml"]
    mae: float = Field(ge=0.0)
    rmse: float = Field(ge=0.0)
    wape: float | None = Field(default=None, ge=0.0)
    step_metrics: list[StepMetric] = Field(default_factory=list)


class BacktestFoldResult(BaseModel):
    fold_index: int = Field(ge=1)
    strategy: BacktestWindowStrategy
    train_origin_start: date
    train_origin_end: date
    train_target_end: date
    train_origins: int = Field(ge=1)
    embargo_days: int = Field(ge=1)
    eval_origin_start: date
    eval_origin_end: date
    eval_target_start: date
    eval_target_end: date
    origin_count: int = Field(ge=1)
    evaluated_cells: int = Field(ge=1)
    distinct_target_dates: int = Field(ge=1)
    overlapping_target_cells: int = Field(ge=0)
    candidates: list[BacktestCandidateFoldMetric]

    @model_validator(mode="after")
    def _validate_target_embargo(self) -> BacktestFoldResult:
        if self.train_target_end >= self.eval_origin_start:
            raise ValueError(
                f"Target-date embargo violated: train_target_end={self.train_target_end} "
                f">= eval_origin_start={self.eval_origin_start}"
            )
        if self.evaluated_cells != self.distinct_target_dates + self.overlapping_target_cells:
            raise ValueError(
                "evaluated_cells must equal distinct_target_dates + overlapping_target_cells."
            )
        return self


class BacktestAggregateCandidateSummary(BaseModel):
    model_type: ModelType
    model_family: Literal["baseline", "ml"]
    mean_mae: float = Field(ge=0.0)
    std_mae: float = Field(ge=0.0)
    mean_rmse: float = Field(ge=0.0)
    std_rmse: float = Field(ge=0.0)
    mean_wape: float | None = Field(default=None, ge=0.0)
    std_wape: float | None = Field(default=None, ge=0.0)
    fold_wins: int = Field(ge=0)
    improvement_vs_naive_pct: float | None = None
    is_cv_champion: bool = False
    mean_step_metrics: list[StepMetric] = Field(default_factory=list)


class MultiWindowBacktestSuiteResult(BaseModel):
    strategy: BacktestWindowStrategy
    n_folds: int = Field(ge=1)
    rolling_window_origins: int | None = Field(default=None, ge=1)
    embargo_days: int = Field(ge=1)
    total_evaluated_origins: int = Field(ge=1)
    total_evaluated_cells: int = Field(ge=1)
    total_overlapping_cells: int = Field(ge=0)
    selected_champion_type: ModelType
    champion_is_ml: bool
    ml_beats_best_baseline: bool
    best_ml_wape: float | None = Field(default=None, ge=0.0)
    best_baseline_wape: float | None = Field(default=None, ge=0.0)
    folds: list[BacktestFoldResult]
    aggregated_candidates: list[BacktestAggregateCandidateSummary]


class CategorySeriesReadinessItem(BaseModel):
    category: str
    first_active_date: date | None = None
    last_active_date: date | None = None
    pre_introduction_days: int = Field(ge=0)
    observed_in_life_days: int = Field(ge=0)
    active_sales_days: int = Field(ge=0)
    in_life_zero_days: int = Field(ge=0)
    nonzero_ratio: float = Field(ge=0.0, le=1.0)
    adi: float | None = Field(default=None, ge=1.0)
    cv2: float | None = Field(default=None, ge=0.0)
    demand_regime: DemandRegime = "smooth"
    policy_mode: ForecastPolicyMode = "full_competition"
    total_revenue_vnd: int = Field(ge=0)
    total_quantity_sold: int = Field(ge=0)
    total_orders_count: int = Field(default=0, ge=0)
    readiness_h7: DataReadinessStatus
    readiness_h14: DataReadinessStatus
    readiness_h30: DataReadinessStatus = DataReadinessStatus.NOT_READY
    trained_h7_revenue: bool = False
    trained_h7_quantity: bool = False
    trained_h7_order_count: bool = False
    trained_h14_revenue: bool = False
    trained_h14_quantity: bool = False
    trained_h14_order_count: bool = False
    trained_h30_revenue: bool = False
    trained_h30_quantity: bool = False
    trained_h30_order_count: bool = False
    status_note_vi: str


class ProductSeriesReadinessItem(BaseModel):
    product_id: str
    product_name: str
    category: str
    catalog_status: Literal["ACTIVE", "INACTIVE", "UNLISTED"] = "ACTIVE"
    first_active_date: date | None = None
    last_active_date: date | None = None
    pre_introduction_days: int = Field(ge=0)
    observed_in_life_days: int = Field(ge=0)
    active_sales_days: int = Field(ge=0)
    in_life_zero_days: int = Field(ge=0)
    nonzero_ratio: float = Field(ge=0.0, le=1.0)
    adi: float | None = Field(default=None, ge=1.0)
    cv2: float | None = Field(default=None, ge=0.0)
    demand_regime: DemandRegime
    policy_mode: ForecastPolicyMode
    total_revenue_vnd: int = Field(ge=0)
    total_quantity_sold: int = Field(ge=0)
    total_orders_count: int = Field(ge=0)
    readiness_h7: DataReadinessStatus
    readiness_h14: DataReadinessStatus
    readiness_h30: DataReadinessStatus
    trained_h7_revenue: bool = False
    trained_h7_quantity: bool = False
    trained_h7_order_count: bool = False
    trained_h14_revenue: bool = False
    trained_h14_quantity: bool = False
    trained_h14_order_count: bool = False
    trained_h30_revenue: bool = False
    trained_h30_quantity: bool = False
    trained_h30_order_count: bool = False
    status_note_vi: str


class LocationSeriesReadinessItem(BaseModel):
    location_id: str
    location_code: str
    location_name: str
    location_type: str
    mapping_verified: bool
    mapped_channels: list[str] = Field(default_factory=list)
    calendar_closed_zero_days: int = Field(default=0, ge=0)
    first_active_date: date | None = None
    last_active_date: date | None = None
    pre_introduction_days: int = Field(ge=0)
    observed_in_life_days: int = Field(ge=0)
    active_sales_days: int = Field(ge=0)
    in_life_zero_days: int = Field(ge=0)
    nonzero_ratio: float = Field(ge=0.0, le=1.0)
    adi: float | None = Field(default=None, ge=1.0)
    cv2: float | None = Field(default=None, ge=0.0)
    demand_regime: DemandRegime
    policy_mode: ForecastPolicyMode
    total_revenue_vnd: int = Field(ge=0)
    total_quantity_sold: int = Field(ge=0)
    total_orders_count: int = Field(ge=0)
    readiness_h7: DataReadinessStatus
    readiness_h14: DataReadinessStatus
    readiness_h30: DataReadinessStatus
    trained_h7_revenue: bool = False
    trained_h7_quantity: bool = False
    trained_h7_order_count: bool = False
    trained_h14_revenue: bool = False
    trained_h14_quantity: bool = False
    trained_h14_order_count: bool = False
    trained_h30_revenue: bool = False
    trained_h30_quantity: bool = False
    trained_h30_order_count: bool = False
    status_note_vi: str


class ScopedForecastCapabilitiesResponse(BaseModel):
    status: Literal["READY", "NOT_TRAINED", "SOURCE_MISMATCH", "NOT_READY"]
    location_access_mode: Literal["ALL_LOCATIONS", "SCOPED"] = "ALL_LOCATIONS"
    suite_run_id: str | None = None
    trained_at: datetime | None = None
    snapshot_id: str | None = None
    data_fingerprint: str | None = None
    source_namespace: str | None = None
    data_classification: str
    is_demo: bool
    currency: str = "VND"
    store_period_start: date | None = None
    store_period_end: date | None = None
    store_observed_days: int = Field(ge=0)
    calendar_closed_zero_days: int = Field(default=0, ge=0)
    minimum_days_h7: int = Field(ge=1)
    minimum_days_h14: int = Field(ge=1)
    minimum_days_h30: int = Field(default=231, ge=1)
    overall_readiness_h7: DataReadinessStatus
    overall_readiness_h14: DataReadinessStatus
    overall_readiness_h30: DataReadinessStatus = DataReadinessStatus.NOT_READY
    supported_scopes: list[ForecastScopeType] = Field(
        default_factory=lambda: ["overall", "category", "product", "location"]
    )
    supported_targets: list[ForecastTargetMetric] = Field(
        default_factory=lambda: ["revenue", "quantity", "order_count"]
    )
    supported_horizons: list[ForecastHorizon] = Field(default_factory=lambda: [7, 14, 30])
    unsupported_horizons: list[int] = Field(default_factory=list)
    sku_scope_supported: bool = True
    location_scope_supported: bool = True
    scope_boundary_note_vi: str
    categories: list[CategorySeriesReadinessItem] = Field(default_factory=list)
    products: list[ProductSeriesReadinessItem] = Field(default_factory=list)
    locations: list[LocationSeriesReadinessItem] = Field(default_factory=list)
    covariate_availability_by_horizon: dict[str, list[CovariateAvailabilityItem]] = Field(
        default_factory=dict
    )


class ScopedHistoricalPoint(BaseModel):
    date: date
    actual_value: int = Field(ge=0)


class ScopedForecastPoint(BaseModel):
    step: int = Field(ge=1, le=30)
    date: date
    predicted_value: int = Field(ge=0)
    lower_bound: int | None = Field(default=None, ge=0)
    upper_bound: int | None = Field(default=None, ge=0)
    confidence_level: float | None = Field(default=None, gt=0.0, lt=1.0)
    actual_value: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _validate_bounds(self) -> ScopedForecastPoint:
        fields = (self.lower_bound, self.upper_bound, self.confidence_level)
        present = sum(item is not None for item in fields)
        if present not in (0, 3):
            raise ValueError(
                "lower_bound, upper_bound, and confidence_level must be all set or all None."
            )
        if present == 3:
            assert self.lower_bound is not None and self.upper_bound is not None
            if self.lower_bound > self.predicted_value or self.predicted_value > self.upper_bound:
                raise ValueError(
                    "Interval bounds must satisfy lower_bound <= predicted_value <= upper_bound."
                )
        return self


class ScopedForecastResponse(BaseModel):
    status: Literal["READY", "INSUFFICIENT_DATA", "NOT_TRAINED", "SOURCE_MISMATCH"]
    scope_type: ForecastScopeType
    segment_key: str
    category: str | None = None
    product_id: str | None = None
    product_name: str | None = None
    location_id: str | None = None
    location_name: str | None = None
    target_metric: ForecastTargetMetric
    unit_code: ForecastUnitCode
    currency: str = "VND"
    horizon: ForecastHorizon
    protocol_version: str
    demand_regime: DemandRegime = "smooth"
    policy_mode: ForecastPolicyMode = "full_competition"
    adi: float | None = Field(default=None, ge=1.0)
    cv2: float | None = Field(default=None, ge=0.0)
    suite_run_id: str | None = None
    model_id: str | None = None
    model_type: ModelType | None = None
    model_status: ModelStatus
    champion_is_ml: bool | None = None
    ml_beats_best_baseline_cv: bool | None = None
    ml_beats_best_baseline_holdout: bool | None = None
    data_readiness: DataReadinessStatus
    observed_days: int = Field(ge=0)
    active_sales_days: int = Field(ge=0)
    in_life_zero_days: int = Field(ge=0)
    calendar_closed_zero_days: int = Field(default=0, ge=0)
    pre_introduction_days: int = Field(ge=0)
    minimum_required_days: int = Field(ge=1)
    readiness_message_vi: str
    generated_at: datetime | None = None
    cutoff_date: date | None = None
    forecast_start_date: date | None = None
    forecast_end_date: date | None = None
    evaluated_as_of_date: date | None = None
    forecast_window_status: Literal["UPCOMING", "PARTIAL_PAST", "HISTORICAL_PAST"] | None = None
    forecast_window_note_vi: str | None = None
    total_predicted_value: int | None = Field(default=None, ge=0)
    average_daily_predicted: int | None = Field(default=None, ge=0)
    # Actual sales of the same number of days right before the forecast, and the change against them
    previous_total_value: int | None = Field(default=None, ge=0)
    previous_start_date: date | None = None
    change_pct: float | None = None
    holdout_mae: float | None = Field(default=None, ge=0.0)
    holdout_rmse: float | None = Field(default=None, ge=0.0)
    holdout_wape: float | None = Field(default=None, ge=0.0)
    cv_mean_wape: float | None = Field(default=None, ge=0.0)
    interval_status: IntervalStatus
    interval_method: str | None = None
    nominal_coverage: float | None = Field(default=None, gt=0.0, lt=1.0)
    empirical_coverage: float | None = Field(default=None, ge=0.0, le=1.0)
    snapshot_id: str | None = None
    data_fingerprint: str | None = None
    data_classification: str
    is_demo: bool
    historical_context: list[ScopedHistoricalPoint] = Field(default_factory=list)
    predictions: list[ScopedForecastPoint] = Field(default_factory=list)


class HoldoutEvaluationWindowSummary(BaseModel):
    protocol_version: str
    warmup_days: int = Field(ge=1)
    embargo_days: int = Field(ge=1)
    dev_origins: int = Field(ge=1)
    cal_origins: int = Field(ge=1)
    test_origins: int = Field(ge=1)
    test_origin_start: date
    test_origin_end: date
    test_target_start: date
    test_target_end: date
    evaluated_cells: int = Field(ge=1)
    distinct_target_dates: int = Field(ge=1)
    overlapping_target_cells: int = Field(ge=0)
    calibration_method: str | None = None
    nominal_coverage: float | None = Field(default=None, gt=0.0, lt=1.0)
    empirical_coverage_overall: float | None = Field(default=None, ge=0.0, le=1.0)


class ScopedEvaluationResponse(BaseModel):
    scope_type: ForecastScopeType
    segment_key: str
    category: str | None = None
    product_id: str | None = None
    product_name: str | None = None
    location_id: str | None = None
    location_name: str | None = None
    target_metric: ForecastTargetMetric
    unit_code: ForecastUnitCode
    currency: str = "VND"
    horizon: ForecastHorizon
    protocol_version: str
    demand_regime: DemandRegime = "smooth"
    policy_mode: ForecastPolicyMode = "full_competition"
    suite_run_id: str
    model_id: str
    champion_model_type: ModelType
    champion_is_ml: bool
    ml_beats_best_baseline_cv: bool
    ml_beats_best_baseline_holdout: bool
    honest_assessment_vi: str
    snapshot_id: str | None = None
    data_fingerprint: str | None = None
    data_classification: str
    is_demo: bool
    holdout_window: HoldoutEvaluationWindowSummary
    holdout_candidates: list[BaselineComparison]
    holdout_step_metrics: list[StepMetric]
    step_coverage: list[StepCoverageMetric] = Field(default_factory=list)
    expanding_backtest: MultiWindowBacktestSuiteResult
    rolling_backtest: MultiWindowBacktestSuiteResult
    causal_features: list[CausalFeatureSpecItem]
    covariate_availability: list[CovariateAvailabilityItem] = Field(default_factory=list)
    limitations: list[str]


class TriggerScopedForecastTrainRequest(BaseModel):
    scopes: list[ForecastScopeType] = Field(
        default_factory=lambda: ["overall", "category", "product", "location"],
        min_length=1,
        max_length=4,
    )
    horizons: list[ForecastHorizon] = Field(
        default_factory=lambda: [7, 14, 30],
        min_length=1,
        max_length=3,
    )
    targets: list[ForecastTargetMetric] = Field(
        default_factory=lambda: ["revenue", "quantity", "order_count"],
        min_length=1,
        max_length=3,
    )
    categories: list[str] | None = Field(
        default=None,
        description="Danh sách ngành hàng cần cập nhật; để trống để chạy toàn bộ ngành hàng đủ điều kiện.",
    )
    product_ids: list[str] | None = Field(
        default=None,
        description="Danh sách mã mặt hàng cần cập nhật; để trống để chạy toàn bộ mặt hàng đủ điều kiện.",
    )
    location_ids: list[str] | None = Field(
        default=None,
        description="Danh sách mã đơn vị/chi nhánh cần cập nhật; để trống để chạy toàn bộ chi nhánh đã xác minh.",
    )
    products_limit: int | None = Field(
        default=None,
        ge=1,
        le=500,
        description="Chỉ tính cho ngần này mặt hàng có doanh thu 90 ngày cao nhất; để trống để chạy mọi mặt hàng.",
    )
    stage_as_candidate: bool = Field(
        default=False,
        description="Khi true, lưu phiên mới ở trạng thái Ứng viên chờ phê duyệt mà không tự động kích hoạt đè lên bản đang chạy.",
    )


class TriggerScopedForecastTrainResponse(BaseModel):
    job_id: str
    status: str
    staged_as_candidate: bool = False
    message_vi: str


class BranchForecastItem(BaseModel):
    location_id: str
    location_code: str
    location_name: str
    status: Literal["READY", "INSUFFICIENT_DATA", "NOT_TRAINED", "SOURCE_MISMATCH"]
    total_predicted_value: int | None = Field(default=None, ge=0)
    previous_total_value: int | None = Field(default=None, ge=0)
    change_pct: float | None = None


class ForecastProductChoice(BaseModel):
    product_id: str
    product_name: str


class ScopedForecastChoicesResponse(BaseModel):
    """What can be forecast for one measure and length, and how the stores compare."""

    suite_status: Literal["READY", "NOT_TRAINED", "SOURCE_MISMATCH", "NOT_READY"]
    trained_at: datetime | None = None
    cutoff_date: date | None = None
    covers_all_locations: bool
    target_metric: ForecastTargetMetric
    horizon: ForecastHorizon
    branches: list[BranchForecastItem] = Field(default_factory=list)
    categories: list[str] = Field(default_factory=list)
    products: list[ForecastProductChoice] = Field(default_factory=list)
