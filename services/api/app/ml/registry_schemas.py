"""Pydantic schemas for ML Forecast Registry, Promote/Rollback, Historical Forecasts & Drift Monitoring (MODEL-48)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.ml.scoped_schemas import (
    ForecastHorizon,
    ForecastScopeType,
    ForecastTargetMetric,
    ForecastUnitCode,
)

RunLifecycleStatus = Literal[
    "CANDIDATE",
    "ACTIVE_CHAMPION",
    "SUPERSEDED",
    "ROLLED_BACK",
    "REJECTED",
]
RunApprovalStatus = Literal[
    "PENDING_REVIEW",
    "APPROVED",
    "REJECTED",
    "AUTO_INITIAL",
]
RunTriggerType = Literal["MANUAL", "SCHEDULED", "DISK_SYNC"]
SourceAlignmentStatus = Literal["ALIGNED", "SOURCE_MISMATCH", "SNAPSHOT_UNAVAILABLE"]
ChecksumStatus = Literal["VERIFIED", "MISMATCH_OR_MISSING"]

MonitoringHealthStatus = Literal[
    "HEALTHY",
    "AWAITING_ACTUALS",
    "SOURCE_CHANGED",
    "DATA_FRESHNESS_STALE",
    "MODEL_DEGRADATION",
    "BIAS_DRIFT",
    "NOT_READY",
]
DriftSeverityLevel = Literal["LOW", "MODERATE", "HIGH"]
PromotionDecisionStatus = Literal[
    "ELIGIBLE_FOR_HUMAN_PROMOTION",
    "NOT_RECOMMENDED_CV_REGRESSION",
    "BLOCKED_SOURCE_MISMATCH",
    "BLOCKED_CHECKSUM_INVALID",
    "BLOCKED_INCOMPATIBLE_PROTOCOL",
    "ALREADY_ACTIVE",
]


class MlRunSummaryMetrics(BaseModel):
    overall_revenue_h7_cv_wape: float | None = None
    overall_revenue_h7_holdout_wape: float | None = None
    overall_revenue_h14_cv_wape: float | None = None
    overall_revenue_h30_cv_wape: float | None = None
    overall_revenue_h30_holdout_wape: float | None = None
    median_slot_cv_wape: float | None = None
    median_slot_holdout_wape: float | None = None
    ml_champion_slots: int = 0
    baseline_champion_slots: int = 0
    champion_counts: dict[str, int] = Field(default_factory=dict)


class MlSuiteRunItem(BaseModel):
    registry_id: str
    suite_run_id: str
    run_kind: Literal["SCOPED_SUITE", "LEGACY_OVERALL"] = "SCOPED_SUITE"
    lifecycle_status: RunLifecycleStatus
    approval_status: RunApprovalStatus
    trigger_type: RunTriggerType
    snapshot_id: str
    gold_run_id: str | None = None
    data_fingerprint: str
    daily_parquet_sha256: str | None = None
    silver_parquet_sha256: str | None = None
    data_classification: str
    is_demo: bool
    currency: str = "VND"
    store_period_start: date | None = None
    store_period_end: date | None = None
    store_observed_days: int = 0
    manifest_sha256: str
    checksum_status: ChecksumStatus
    source_alignment: SourceAlignmentStatus
    ready_slots_count: int = 0
    insufficient_slots_count: int = 0
    summary_metrics: MlRunSummaryMetrics
    created_by_username: str | None = None
    reviewed_by_username: str | None = None
    review_note: str | None = None
    trained_at: datetime
    reviewed_at: datetime | None = None
    activated_at: datetime | None = None
    deactivated_at: datetime | None = None


class LegacyRootModelSummary(BaseModel):
    model_id: str
    model_type: str
    protocol_version: str
    trained_at: datetime | None = None
    snapshot_id: str | None = None
    dataset_checksum: str | None = None
    artifact_checksum: str
    checksum_verified: bool
    validation_mae: float | None = None
    holdout_wape: float | None = None


class MlRegistryEventItem(BaseModel):
    event_id: str
    event_type: str
    suite_run_id: str | None = None
    previous_active_run_id: str | None = None
    new_active_run_id: str | None = None
    snapshot_id: str | None = None
    data_fingerprint: str | None = None
    manifest_sha256: str | None = None
    reason: str | None = None
    actor_username: str | None = None
    created_at: datetime


class MlMonitoringPolicyPublic(BaseModel):
    policy_id: str
    min_live_sample_days: int = Field(ge=5, le=60)
    degradation_wape_ratio_threshold: float = Field(ge=1.05, le=5.0)
    degradation_wape_delta_threshold: float = Field(ge=0.01, le=1.0)
    bias_alert_pct_threshold: float = Field(ge=0.05, le=1.0)
    freshness_max_age_days: int = Field(ge=1, le=90)
    require_human_review_on_retrain: bool = True
    updated_at: datetime


class UpdateMlMonitoringPolicyRequest(BaseModel):
    min_live_sample_days: int = Field(default=7, ge=5, le=60)
    degradation_wape_ratio_threshold: float = Field(default=1.35, ge=1.05, le=5.0)
    degradation_wape_delta_threshold: float = Field(default=0.05, ge=0.01, le=1.0)
    bias_alert_pct_threshold: float = Field(default=0.20, ge=0.05, le=1.0)
    freshness_max_age_days: int = Field(default=3, ge=1, le=90)


class MlRetrainScheduleItem(BaseModel):
    schedule_id: str
    name: str
    description: str | None = None
    interval_minutes: int
    is_enabled: bool
    require_review: bool = True
    scopes: list[ForecastScopeType]
    horizons: list[ForecastHorizon]
    targets: list[ForecastTargetMetric]
    next_run_at: datetime | None = None
    last_run_at: datetime | None = None
    last_status: str
    updated_at: datetime


class UpsertMlRetrainScheduleRequest(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    description: str | None = Field(default=None, max_length=300)
    interval_minutes: int = Field(default=1440, ge=15, le=43200)
    is_enabled: bool = True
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


class MlRegistryWorkspaceResponse(BaseModel):
    source_namespace: str
    active_snapshot_id: str | None = None
    active_data_fingerprint: str | None = None
    data_classification: str
    is_demo: bool
    active_suite_run: MlSuiteRunItem | None = None
    rollback_target_run_id: str | None = None
    pending_candidate_count: int = 0
    legacy_root_model: LegacyRootModelSummary | None = None
    runs: list[MlSuiteRunItem]
    governance_events: list[MlRegistryEventItem]
    retrain_schedules: list[MlRetrainScheduleItem]
    monitoring_policy: MlMonitoringPolicyPublic


class SlotComparisonDetail(BaseModel):
    scope_type: ForecastScopeType
    segment_key: str
    segment_label_vi: str
    target_metric: ForecastTargetMetric
    unit_code: ForecastUnitCode
    horizon: ForecastHorizon
    protocol_compatible: bool
    same_snapshot: bool
    same_eval_window: bool
    base_protocol_version: str | None = None
    candidate_protocol_version: str | None = None
    base_model_type: str | None = None
    candidate_model_type: str | None = None
    base_cv_mean_wape: float | None = None
    candidate_cv_mean_wape: float | None = None
    cv_wape_delta: float | None = None
    cv_improved_or_equal: bool | None = None
    base_holdout_wape: float | None = None
    candidate_holdout_wape: float | None = None
    holdout_wape_delta: float | None = None
    base_empirical_coverage: float | None = None
    candidate_empirical_coverage: float | None = None


class MlRunComparisonResponse(BaseModel):
    base_run: MlSuiteRunItem
    candidate_run: MlSuiteRunItem
    comparison_basis: Literal[
        "SAME_SNAPSHOT_FAIR_PROTOCOL",
        "CROSS_SNAPSHOT_SHIFTED_WINDOW",
        "INCOMPATIBLE_PROTOCOL",
    ]
    selection_criterion_note_vi: str
    promotion_decision: PromotionDecisionStatus
    promotion_reason_vi: str
    comparable_ready_slots: int
    candidate_cv_better_or_equal_slots: int
    candidate_cv_worse_slots: int
    focused_slot: SlotComparisonDetail | None = None
    sample_slot_comparisons: list[SlotComparisonDetail]


class PromoteMlSuiteRunRequest(BaseModel):
    reason: str = Field(min_length=4, max_length=500)
    acknowledge_cv_regression: bool = False


class RejectMlSuiteRunRequest(BaseModel):
    reason: str = Field(min_length=4, max_length=500)


class RollbackMlSuiteRunRequest(BaseModel):
    target_suite_run_id: str | None = Field(default=None, max_length=96)
    reason: str = Field(min_length=4, max_length=500)


class MlRegistryActionResponse(BaseModel):
    action: Literal["PROMOTED", "REJECTED", "ROLLED_BACK"]
    active_suite_run_id: str | None = None
    affected_suite_run_id: str
    previous_active_run_id: str | None = None
    manifest_sha256: str
    snapshot_id: str
    message_vi: str


class HistoricalForecastPointJoin(BaseModel):
    target_date: date
    step: int = Field(ge=1, le=30)
    predicted_value: float
    lower_bound: float | None = None
    upper_bound: float | None = None
    actual_value: float | None = None
    signed_error: float | None = None
    abs_error: float | None = None
    within_interval: bool | None = None


class HistoricalForecastIssueBatchItem(BaseModel):
    issue_id: str
    suite_run_id: str
    lifecycle_status: str | None = None
    scope_type: ForecastScopeType
    segment_key: str
    target_metric: ForecastTargetMetric
    unit_code: ForecastUnitCode
    currency: str = "VND"
    horizon: ForecastHorizon
    protocol_version: str
    model_id: str
    model_type: str
    champion_is_ml: bool
    snapshot_id: str
    cutoff_date: date
    forecast_start_date: date
    forecast_end_date: date
    issued_at: datetime
    total_predicted_value: float
    realized_days_count: int = 0
    realized_wape: float | None = None
    realized_mae: float | None = None
    realized_signed_bias: float | None = None
    realized_coverage: float | None = None
    points: list[HistoricalForecastPointJoin]


class HistoricalForecastLedgerResponse(BaseModel):
    scope_type: ForecastScopeType
    segment_key: str
    target_metric: ForecastTargetMetric
    unit_code: ForecastUnitCode
    currency: str = "VND"
    horizon: ForecastHorizon
    active_snapshot_max_date: date | None = None
    strict_cutoff_join_rule_vi: str
    batches: list[HistoricalForecastIssueBatchItem]


class LivePostCutoffPoint(BaseModel):
    target_date: date
    cutoff_date: date
    step: int = Field(ge=1, le=30)
    suite_run_id: str
    predicted_value: float
    lower_bound: float | None = None
    upper_bound: float | None = None
    actual_value: float
    signed_error: float
    abs_error: float
    within_interval: bool | None = None


class DataDriftSummary(BaseModel):
    window_days: int
    reference_mean: float
    reference_std: float
    reference_zero_ratio: float
    recent_mean: float
    recent_std: float
    recent_zero_ratio: float
    mean_shift_pct: float | None = None
    mean_shift_zscore: float
    zero_ratio_delta: float
    drift_level: DriftSeverityLevel
    summary_vi: str


class DqErrorStratumSummary(BaseModel):
    stratum_code: str
    stratum_label_vi: str
    slot_count: int
    median_cv_wape: float | None = None
    median_holdout_wape: float | None = None
    median_empirical_coverage: float | None = None


class DqSensitivityScenarioItem(BaseModel):
    scenario_code: str
    scenario_label_vi: str
    perturbation_rule_vi: str
    evaluated_origins: int
    mae: float
    wape: float | None = None
    signed_bias_pct: float | None = None
    wape_delta_vs_clean: float | None = None


class DqForecastSensitivityReport(BaseModel):
    protocol_note_vi: str
    same_batch_quality_score_pct: float | None = None
    same_batch_rejected_rows: int = 0
    halted_batch_detected: bool = False
    strata: list[DqErrorStratumSummary]
    perturbation_scenarios: list[DqSensitivityScenarioItem]


class ForecastMonitoringResponse(BaseModel):
    health_status: MonitoringHealthStatus
    health_headline_vi: str
    health_detail_vi: str
    recommended_action_vi: str

    scope_type: ForecastScopeType
    segment_key: str
    segment_label_vi: str
    target_metric: ForecastTargetMetric
    unit_code: ForecastUnitCode
    currency: str = "VND"
    horizon: ForecastHorizon

    active_suite_run_id: str | None = None
    active_model_id: str | None = None
    active_model_type: str | None = None
    protocol_version: str | None = None
    model_cutoff_date: date | None = None
    trained_at: datetime | None = None

    active_snapshot_id: str | None = None
    active_snapshot_max_date: date | None = None
    source_aligned: bool = True
    freshness_status: Literal["FRESH", "STALE", "HALTED_BATCH", "UNKNOWN"] = "FRESH"
    freshness_lag_days: int = 0
    pending_candidate_count: int = 0

    min_required_live_days: int = 7
    matched_post_cutoff_days: int = 0
    sufficient_live_window: bool = False

    reference_cv_wape: float | None = None
    reference_holdout_wape: float | None = None
    reference_holdout_mae: float | None = None
    reference_coverage: float | None = None

    live_wape: float | None = None
    live_mae: float | None = None
    live_rmse: float | None = None
    live_signed_bias: float | None = None
    live_bias_pct: float | None = None
    live_empirical_coverage: float | None = None
    wape_degradation_ratio: float | None = None

    live_comparison_points: list[LivePostCutoffPoint] = Field(default_factory=list)
    data_drift: DataDriftSummary | None = None
    dq_sensitivity: DqForecastSensitivityReport | None = None
    policy: MlMonitoringPolicyPublic
    data_classification: str
    is_demo: bool
