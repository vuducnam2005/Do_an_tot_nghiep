"""Pydantic schemas for Advanced Forecasting Research, Hierarchical Reconciliation & Attribution (FORECAST-65)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.ml.scoped_schemas import (
    ForecastHorizon,
    ForecastScopeType,
    ForecastTargetMetric,
    ForecastUnitCode,
)

HierarchyReconciliationMethod = Literal[
    "BOTTOM_UP",
    "TOP_DOWN_PROPORTIONS",
    "MINT_WLS_VARIANCE",
    "UNRECONCILED_BASE",
    "NOT_APPLICABLE",
]

HierarchyKind = Literal[
    "CATALOG_TOTAL_CATEGORY_PRODUCT",
    "STORE_TOTAL_LOCATION",
    "FULL_TOTAL_CATEGORY_STORE_PRODUCT",
]

HierarchyLevelCode = Literal[
    "TOTAL",
    "CATEGORY",
    "STORE",
    "PRODUCT",
    "CATEGORY_STORE",
    "STORE_PRODUCT",
]

ValidationBadgeStatus = Literal["VALIDATED", "NOT_VALIDATED"]

ExperimentTrackCode = Literal[
    "QUANTILE_PROBABILISTIC",
    "INTERMITTENT_SPARSE",
    "COLD_START_SHORT_HISTORY",
    "VALIDATION_WEIGHTED_ENSEMBLE",
]

SegmentDimensionCode = Literal[
    "category",
    "location",
    "demand_regime",
    "day_type",
    "horizon_step",
]

SegmentBiasStatus = Literal[
    "BALANCED",
    "OVERFORECAST_TENDENCY",
    "UNDERFORECAST_TENDENCY",
    "NOT_VALIDATED",
]


class HierarchyMethodBenchmarkItem(BaseModel):
    method_code: HierarchyReconciliationMethod
    label_vi: str
    val_weighted_wape: float | None = None
    test_weighted_wape: float | None = None
    max_coherence_gap: float = 0.0
    is_selected: bool = False


class HierarchyStepComparisonPoint(BaseModel):
    step: int
    date: date
    base_total: float
    sum_categories_base: float | None = None
    sum_stores_base: float | None = None
    sum_products_base: float | None = None
    reconciled_total: float
    post_reconciliation_gap: float = 0.0


class HierarchyNodeItem(BaseModel):
    hierarchy_level: HierarchyLevelCode
    hierarchy_level_label_vi: str
    node_key: str
    parent_node_key: str | None = None
    display_label_vi: str
    category: str | None = None
    location_id: str | None = None
    product_id: str | None = None
    readiness_status: str
    readiness_label_vi: str
    base_method: str
    base_method_label_vi: str
    historical_share: float = 0.0
    base_forecast_total: float
    reconciled_forecast_total: float
    adjustment_delta: float
    val_base_mae: float | None = None
    val_reconciled_mae: float | None = None
    step_reconciled_values: list[float] = Field(default_factory=list)


class HierarchyReconciliationBundle(BaseModel):
    run_code: str
    hierarchy_kind: HierarchyKind
    hierarchy_kind_label_vi: str
    target_metric: ForecastTargetMetric
    unit_code: ForecastUnitCode
    currency: str = "VND"
    horizon: ForecastHorizon
    cutoff_date: date
    forecast_start_date: date
    forecast_end_date: date
    validation_status: ValidationBadgeStatus
    additivity_status: Literal["COHERENT_EXACT", "NON_ADDITIVE_DISTINCT_ORDERS", "INSUFFICIENT_DATA"]
    selected_method: HierarchyReconciliationMethod
    selected_method_label_vi: str
    total_nodes_count: int
    ready_nodes_count: int
    cold_start_nodes_count: int
    unmapped_channel_share: float = 0.0
    pre_reconciliation_max_gap: float
    post_reconciliation_max_gap: float
    non_negative_verified: bool = True
    val_base_wape: float | None = None
    val_reconciled_wape: float | None = None
    test_base_wape: float | None = None
    test_reconciled_wape: float | None = None
    notes_vi: str
    method_benchmarks: list[HierarchyMethodBenchmarkItem] = Field(default_factory=list)
    step_series: list[HierarchyStepComparisonPoint] = Field(default_factory=list)
    nodes: list[HierarchyNodeItem] = Field(default_factory=list)


class QuantileForecastSamplePoint(BaseModel):
    step: int
    date: date
    q10: float
    q50: float
    q90: float
    conformal_lower_80: float | None = None
    conformal_upper_80: float | None = None
    crossing_fixed: bool = False


class AdvancedExperimentCandidateItem(BaseModel):
    candidate_code: str
    display_label_vi: str
    candidate_family: Literal[
        "baseline",
        "intermittent_specialized",
        "probabilistic_ml",
        "ml",
        "ensemble",
        "cold_start_prior",
    ]
    candidate_family_label_vi: str
    is_validation_champion: bool = False
    val_primary_loss: float | None = None
    test_primary_loss: float | None = None
    val_mae: float | None = None
    test_mae: float | None = None
    test_rmse: float | None = None
    test_wape: float | None = None
    pinball_q10: float | None = None
    pinball_q50: float | None = None
    pinball_q90: float | None = None
    interval_width_mean: float | None = None
    empirical_coverage: float | None = None
    ensemble_weight: float | None = None
    sample_points: list[QuantileForecastSamplePoint] = Field(default_factory=list)


class AdvancedExperimentTrackResult(BaseModel):
    experiment_code: str
    track_code: ExperimentTrackCode
    track_title_vi: str
    scope_type: ForecastScopeType
    segment_key: str
    target_metric: ForecastTargetMetric
    unit_code: ForecastUnitCode
    horizon: ForecastHorizon
    validation_status: ValidationBadgeStatus
    availability_policy_code: str
    availability_policy_vi: str
    evaluated_series_count: int
    abstained_series_count: int
    primary_loss_name: str
    primary_loss_label_vi: str
    selected_champion_model: str | None = None
    selected_champion_label_vi: str | None = None
    champion_is_baseline: bool = True
    quantile_crossing_before_count: int = 0
    quantile_crossing_after_count: int = 0
    nominal_coverage: float | None = None
    empirical_coverage: float | None = None
    summary_note_vi: str
    candidates: list[AdvancedExperimentCandidateItem] = Field(default_factory=list)


class FeatureAttributionRow(BaseModel):
    rank_order: int
    feature_name: str
    feature_label_vi: str
    feature_group: str
    feature_group_label_vi: str
    mean_mae_impact: float
    std_mae_impact: float
    standardized_linear_effect: float | None = None
    importance_share_pct: float
    direction_hint: Literal["POSITIVE", "NEGATIVE", "NON_MONOTONIC", "DETERMINISTIC_LAG", "NEUTRAL"]
    direction_label_vi: str


class FeatureAttributionBundle(BaseModel):
    attribution_code: str
    scope_type: ForecastScopeType
    segment_key: str
    target_metric: ForecastTargetMetric
    horizon: ForecastHorizon
    evaluated_model_type: str
    evaluated_model_label_vi: str
    attribution_method: str
    attribution_method_label_vi: str
    shap_toolchain_status: str
    shap_status_note_vi: str
    validation_status: ValidationBadgeStatus
    is_causal_claim: Literal[False] = False
    disclaimer_vi: str
    items: list[FeatureAttributionRow] = Field(default_factory=list)


class SegmentBiasMonitorRow(BaseModel):
    segment_dimension: SegmentDimensionCode
    segment_dimension_label_vi: str
    segment_key: str
    segment_label_vi: str
    location_id: str | None = None
    sample_cells: int
    validation_status: ValidationBadgeStatus
    champion_method: str | None = None
    champion_method_label_vi: str | None = None
    mae: float | None = None
    rmse: float | None = None
    wape: float | None = None
    mean_signed_error: float | None = None
    signed_bias_pct: float | None = None
    overforecast_ratio: float | None = None
    empirical_coverage: float | None = None
    bias_status: SegmentBiasStatus
    bias_status_label_vi: str


class SegmentBiasMonitorBundle(BaseModel):
    monitor_code: str
    target_metric: ForecastTargetMetric
    unit_code: ForecastUnitCode
    horizon: ForecastHorizon
    bias_alert_threshold_pct: float = 0.10
    flagged_segments_count: int = 0
    signed_error_convention_vi: str
    rows: list[SegmentBiasMonitorRow] = Field(default_factory=list)


class ForecastResearchWorkspaceResponse(BaseModel):
    status: Literal["READY", "INSUFFICIENT_DATA", "NOT_READY"]
    persistence_state: Literal["PERSISTED_SNAPSHOT", "COMPUTED_LIVE_READONLY"]
    generated_at: datetime
    location_access_mode: Literal["ALL_LOCATIONS", "SCOPED"]
    source_namespace: str
    snapshot_id: str | None = None
    data_fingerprint: str | None = None
    data_classification: str
    is_demo: bool
    currency: str = "VND"
    scope_type: ForecastScopeType
    segment_key: str
    segment_label_vi: str
    target_metric: ForecastTargetMetric
    unit_code: ForecastUnitCode
    horizon: ForecastHorizon
    reconciliation_scope_note_vi: str | None = None
    reconciliation: HierarchyReconciliationBundle | None = None
    experiments: list[AdvancedExperimentTrackResult] = Field(default_factory=list)
    feature_attribution: FeatureAttributionBundle
    segment_bias: SegmentBiasMonitorBundle


class RunForecastResearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope_type: ForecastScopeType = "overall"
    category: str | None = Field(default=None, max_length=120)
    product_id: str | None = Field(default=None, max_length=120)
    location_id: str | None = Field(default=None, max_length=64)
    target_metric: ForecastTargetMetric = "revenue"
    horizon: ForecastHorizon = 7


class RunForecastResearchResponse(BaseModel):
    status: Literal["PERSISTED"]
    persisted_reconciliation_code: str | None = None
    persisted_experiment_codes: list[str] = Field(default_factory=list)
    persisted_attribution_code: str
    persisted_bias_code: str
    message_vi: str
    workspace: ForecastResearchWorkspaceResponse


class ForecastResearchOverviewSummaryResponse(BaseModel):
    status: Literal["READY", "INSUFFICIENT_DATA", "NOT_READY"]
    scope_type: ForecastScopeType
    segment_key: str
    segment_label_vi: str
    target_metric: ForecastTargetMetric
    unit_code: ForecastUnitCode
    horizon: ForecastHorizon
    series_validation_status: ValidationBadgeStatus
    coherence_status: Literal[
        "COHERENT_RECONCILED",
        "BRANCH_SCOPED_SINGLE_NODE",
        "NON_ADDITIVE_ORDERS",
        "NOT_VALIDATED",
    ]
    coherence_label_vi: str
    reconciliation_method_label_vi: str | None = None
    post_reconciliation_max_gap: float | None = None
    probabilistic_status: Literal[
        "QUANTILE_MONOTONE_VALIDATED",
        "CONFORMAL_CALIBRATED",
        "NOT_VALIDATED",
    ]
    probabilistic_label_vi: str
    nominal_coverage_pct: int | None = None
    empirical_coverage_pct: float | None = None
    quantile_crossing_after_count: int = 0
    segment_bias_status: SegmentBiasStatus
    segment_bias_label_vi: str
    signed_bias_pct: float | None = None
    top_predictive_driver_label_vi: str | None = None
    is_causal_claim: Literal[False] = False
    non_causal_note_vi: str
    research_href_view: Literal["research"] = "research"
