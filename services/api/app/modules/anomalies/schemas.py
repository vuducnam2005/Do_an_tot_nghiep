from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.data_pipeline.schemas import DataClassification

ANOMALY_PROTOCOL_VERSION = "causal-anomaly-eval-v1"
ANOMALY_DETECTOR_VERSION = "anomaly-ensemble-v1.0"

AnomalyScopeType = Literal["overall", "category", "product", "location"]
AnomalyMetricId = Literal["revenue", "order_count", "quantity"]
AnomalyUnitCode = Literal["VND", "ORDERS", "UNITS"]
AnomalyDirection = Literal["SPIKE", "DROP", "MISMATCH"]
AnomalySeverity = Literal["HIGH", "MEDIUM", "LOW"]
AnomalyKind = Literal[
    "SEASONAL_SPIKE",
    "SEASONAL_DROP",
    "REGIME_SHIFT_UP",
    "REGIME_SHIFT_DOWN",
    "MULTIVARIATE_MISMATCH",
]
AnomalyDetectorMethod = Literal[
    "seasonal_mad_baseline",
    "cusum_regime_shift",
    "iforest_multivariate_ml",
    "hybrid_calibrated_champion",
]
AnomalyFeedbackVerdict = Literal[
    "CONFIRMED_ANOMALY",
    "FALSE_ALARM",
    "KNOWN_BUSINESS_EVENT",
    "DATA_QUALITY_ISSUE",
]
AnomalySensitivityMode = Literal["CONSERVATIVE", "BALANCED", "SENSITIVE"]
PipelineGateStatus = Literal["HEALTHY", "WARNING_DEGRADED", "OUTAGE_OR_HALTED"]


def _strip_ctrl(raw: str) -> str:
    return "".join(ch for ch in raw if ch in ("\t", "\n") or ord(ch) >= 32).strip()


class AnomalyEvidenceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label_vi: str
    value_vi: str
    detail_vi: str


class AnomalyContextPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: date
    observed_value: float | None = None
    expected_value: float
    expected_lower: float
    expected_upper: float
    anomaly_score: float
    is_episode_day: bool = False
    is_calendar_closed: bool = False
    is_missing_observation: bool = False


class AnomalyFeedbackSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    feedback_id: str
    verdict: AnomalyFeedbackVerdict
    verdict_label_vi: str
    note: str | None = None
    actor_username: str | None = None
    updated_at: datetime


class AnomalyEventItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    episode_fingerprint: str
    detector_run_id: str
    snapshot_id: str
    scope_type: AnomalyScopeType
    segment_key: str
    segment_label_vi: str
    category: str | None = None
    product_id: str | None = None
    location_id: str | None = None
    metric_id: AnomalyMetricId
    metric_label_vi: str
    unit_code: AnomalyUnitCode
    anomaly_kind: AnomalyKind
    anomaly_kind_label_vi: str
    direction: AnomalyDirection
    direction_label_vi: str
    severity: AnomalySeverity
    severity_label_vi: str
    detector_method: AnomalyDetectorMethod
    detector_method_label_vi: str
    start_date: date
    end_date: date
    peak_date: date
    duration_days: int = Field(ge=1)
    observed_value: float
    expected_value: float
    expected_lower: float
    expected_upper: float
    impact_delta: float
    cumulative_impact_delta: float
    impact_pct: float | None = None
    anomaly_score: float
    calibrated_threshold: float
    headline_vi: str
    summary_vi: str
    guardrail_note_vi: str
    evidence_items: list[AnomalyEvidenceItem] = Field(default_factory=list)
    inspection_suggestions: list[str] = Field(default_factory=list)
    feedback: AnomalyFeedbackSummary | None = None


class AnomalyEventDetailResponse(AnomalyEventItem):
    model_config = ConfigDict(extra="forbid")

    currency: str = "VND"
    data_classification: DataClassification
    is_demo: bool
    protocol_version: str
    detector_version: str
    context_series: list[AnomalyContextPoint] = Field(default_factory=list)


class AnomalyTrendMarker(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    date: date
    start_date: date
    end_date: date
    metric_id: AnomalyMetricId
    direction: AnomalyDirection
    severity: AnomalySeverity
    observed_value: float
    expected_value: float
    impact_delta: float
    impact_pct: float | None = None
    headline_vi: str


class SuppressedGateDiagnosticItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gate_type: Literal[
        "MISSING_OBSERVATION_DAY",
        "CALENDAR_CLOSED_DAY",
        "PIPELINE_HEALTH_GATE",
    ]
    scope_type: AnomalyScopeType
    segment_label_vi: str
    affected_date: date
    reason_vi: str


class AnomalyPipelineGateSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gate_status: PipelineGateStatus
    gate_label_vi: str
    summary_vi: str
    suppressed_missing_days_count: int = Field(ge=0)
    suppressed_calendar_closed_days_count: int = Field(ge=0)
    suppressed_pipeline_drop_count: int = Field(ge=0)
    quality_gate_passed: bool = True
    freshness_sla_status: str = "HEALTHY"
    suppressed_samples: list[SuppressedGateDiagnosticItem] = Field(default_factory=list)


class AnomalyKpiCounts(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_events: int = Field(ge=0)
    high_severity_count: int = Field(ge=0)
    medium_severity_count: int = Field(ge=0)
    low_severity_count: int = Field(ge=0)
    spike_count: int = Field(ge=0)
    drop_count: int = Field(ge=0)
    mismatch_count: int = Field(ge=0)
    unreviewed_count: int = Field(ge=0)
    confirmed_count: int = Field(ge=0)
    false_alarm_count: int = Field(ge=0)


class AnomalyCalibrationPolicyPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    sensitivity_mode: AnomalySensitivityMode
    sensitivity_label_vi: str
    max_validation_false_alert_rate: float
    min_history_days: int
    max_product_segments: int
    suppress_on_pipeline_outage: bool
    updated_at: datetime | None = None


class AnomalyOverviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    snapshot_id: str | None = None
    data_classification: DataClassification
    is_demo: bool
    currency: str = "VND"
    detector_run_id: str | None = None
    protocol_version: str = ANOMALY_PROTOCOL_VERSION
    detector_version: str = ANOMALY_DETECTOR_VERSION
    champion_detector: AnomalyDetectorMethod = "hybrid_calibrated_champion"
    champion_detector_label_vi: str
    store_period_start: date | None = None
    store_period_end: date | None = None
    guardrail_banner_vi: str
    counts: AnomalyKpiCounts
    pipeline_gate: AnomalyPipelineGateSummary
    policy: AnomalyCalibrationPolicyPublic
    items: list[AnomalyEventItem] = Field(default_factory=list)
    trend_markers: list[AnomalyTrendMarker] = Field(default_factory=list)
    available_categories: list[str] = Field(default_factory=list)
    available_locations: list[dict[str, str]] = Field(default_factory=list)


class DetectorBenchmarkMethodRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    detector_method: AnomalyDetectorMethod
    label_vi: str
    family: Literal["baseline", "change_point", "multivariate_ml", "ensemble"]
    is_baseline_reference: bool = False
    is_selected_champion: bool = False
    validation_threshold: float
    validation_precision: float
    validation_recall: float
    validation_f1: float
    validation_false_alert_rate: float
    holdout_precision: float
    holdout_recall: float
    holdout_f1: float
    holdout_false_alert_rate: float
    holdout_detection_delay_days: float
    outage_false_drop_rate: float


class BenchmarkScenarioSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_code: str
    scenario_label_vi: str
    split_role: Literal["validation", "holdout_test"]
    injected_episodes: int = Field(ge=0)
    detected_episodes: int = Field(ge=0)
    false_business_drop_alerts: int = Field(ge=0)
    mean_delay_days: float = Field(ge=0.0)
    note_vi: str


class EmpiricalFeedbackEvaluationSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reviewed_total: int = Field(ge=0)
    confirmed_anomaly_count: int = Field(ge=0)
    false_alarm_count: int = Field(ge=0)
    known_business_event_count: int = Field(ge=0)
    data_quality_issue_count: int = Field(ge=0)
    empirical_precision: float | None = None
    empirical_false_alarm_rate: float | None = None
    note_vi: str


class AnomalyDetectorRunSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    detector_run_id: str
    lifecycle_status: Literal["ACTIVE", "SUPERSEDED", "FAILED"]
    trigger_type: str
    protocol_version: str
    detector_version: str
    snapshot_id: str
    data_fingerprint: str
    champion_detector: AnomalyDetectorMethod
    champion_detector_label_vi: str
    sensitivity_mode: AnomalySensitivityMode
    validation_threshold: float
    holdout_precision: float
    holdout_recall: float
    holdout_f1: float
    holdout_false_alert_rate: float
    holdout_detection_delay_days: float
    outage_false_drop_rate: float
    detected_events_count: int
    artifact_sha256: str | None = None
    created_at: datetime


class AnomalyEvaluationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    snapshot_id: str | None = None
    data_classification: DataClassification
    is_demo: bool
    protocol_version: str
    detector_version: str
    threshold_selection_rule_vi: str
    leakage_guard_summary_vi: str
    split_summary: dict[str, int]
    active_run: AnomalyDetectorRunSummary | None = None
    method_comparisons: list[DetectorBenchmarkMethodRow] = Field(default_factory=list)
    scenario_results: list[BenchmarkScenarioSummary] = Field(default_factory=list)
    empirical_feedback: EmpiricalFeedbackEvaluationSummary
    recent_runs: list[AnomalyDetectorRunSummary] = Field(default_factory=list)
    policy: AnomalyCalibrationPolicyPublic


class SubmitAnomalyFeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verdict: AnomalyFeedbackVerdict
    note: str | None = Field(default=None, max_length=500)

    @field_validator("note")
    @classmethod
    def _clean_note(cls, val: str | None) -> str | None:
        if val is None:
            return None
        cleaned = _strip_ctrl(val)
        return cleaned if cleaned else None


class UpdateAnomalyPolicyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sensitivity_mode: AnomalySensitivityMode | None = None
    max_validation_false_alert_rate: float | None = Field(default=None, ge=0.005, le=0.25)
    min_history_days: int | None = Field(default=None, ge=28, le=180)
    max_product_segments: int | None = Field(default=None, ge=5, le=200)
    suppress_on_pipeline_outage: bool | None = None

    @model_validator(mode="after")
    def _require_at_least_one_field(self) -> UpdateAnomalyPolicyRequest:
        if (
            self.sensitivity_mode is None
            and self.max_validation_false_alert_rate is None
            and self.min_history_days is None
            and self.max_product_segments is None
            and self.suppress_on_pipeline_outage is None
        ):
            raise ValueError("Cần cung cấp ít nhất một thông số chính sách cần cập nhật.")
        return self


class TriggerAnomalyScanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=240)

    @field_validator("reason")
    @classmethod
    def _clean_reason(cls, val: str | None) -> str | None:
        if val is None:
            return None
        cleaned = _strip_ctrl(val)
        return cleaned if cleaned else None
