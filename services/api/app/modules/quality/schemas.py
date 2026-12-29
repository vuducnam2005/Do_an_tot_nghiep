from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.data_pipeline.schemas import DataClassification, RejectedRecord

ProfileDatasetId = Literal[
    "silver_valid_sales",
    "daily_revenue",
    "product_performance",
    "category_performance",
    "sales_summary",
]

FreshnessSlaStatus = Literal["WITHIN_SLA", "WARNING", "BREACHED", "NO_SNAPSHOT"]
ContractComplianceStatus = Literal[
    "COMPLIANT",
    "DRIFT_DETECTED",
    "THRESHOLD_BREACHED",
    "NOT_MATERIALIZED",
]
ContractRecordStatus = Literal["ACTIVE", "PROPOSED", "SUPERSEDED", "REJECTED"]
SuggestionSourceType = Literal["DETERMINISTIC_DIAGNOSTIC", "AI_GROUNDED_DRAFT"]
SuggestionStatus = Literal["DRAFT", "APPROVED", "DISMISSED"]
ImpactReadinessStatus = Literal[
    "READY",
    "DEGRADED_FRESHNESS",
    "STALE_SNAPSHOT",
    "BLOCKED_GATE_OR_CONTRACT",
]
QualityIssueCategory = Literal[
    "ACTIVE_DATA_ERROR",
    "BLOCKED_IMPORT",
    "OUTLIER_REVIEW",
    "MISSING_DATA",
    "FRESHNESS_DELAY",
]
QualityIssueSeverity = Literal["CRITICAL", "WARNING", "INFO"]
QualityReadinessVerdict = Literal["READY", "ATTENTION", "BLOCKED", "INSUFFICIENT_DATA"]


class QualityIssueItem(BaseModel):
    issue_id: str
    category: QualityIssueCategory
    severity: QualityIssueSeverity
    title: str
    summary: str
    source_label: str
    affected_count: int = Field(ge=0)
    affected_unit: str
    detected_at: datetime | None = None
    impacted_features: list[str] = Field(default_factory=list)
    next_step: str
    action_label: str
    action_href: str
    active_data_preserved: bool = True


class QualityDimensionScore(BaseModel):
    dimension_id: Literal[
        "validity",
        "completeness",
        "uniqueness",
        "contract_compliance",
    ]
    display_name: str
    weight: float = Field(ge=0.0, le=1.0)
    numerator: int = Field(ge=0)
    denominator: int = Field(ge=0)
    score_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    formula_label: str
    scope_note: str


class QualityScoreSummary(BaseModel):
    status: Literal["COMPUTED", "INSUFFICIENT_DATA"]
    overall_score_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    formula_text: str
    denominator_scope: Literal[
        "MATCHED_ACTIVE_SNAPSHOT_BATCH",
        "ACTIVE_GOLD_PARQUET_ONLY",
        "LATEST_UNPUBLISHED_BATCH",
        "NO_DATA",
    ]
    evaluated_snapshot_id: str | None = None
    evaluated_snapshot_version: int | None = None
    evaluated_batch_id: str | None = None
    evaluated_silver_run_id: str | None = None
    dimensions: list[QualityDimensionScore]


class HaltedBatchAlert(BaseModel):
    batch_id: str
    silver_run_id: str
    checked_at: datetime
    input_row_count: int
    valid_row_count: int
    rejected_row_count: int
    rejection_rate_pct: float
    failure_reason: str
    active_gold_preserved: bool = True


class FreshnessMonitorSummary(BaseModel):
    policy_id: str
    source_namespace: str
    freshness_warn_hours: int
    freshness_critical_hours: int
    notes: str | None = None
    evaluated_at: datetime
    snapshot_published_at: datetime | None = None
    snapshot_age_hours: float | None = None
    quality_checked_at: datetime | None = None
    latest_business_date: date | None = None
    last_source_sync_at: datetime | None = None
    sync_schedule_interval_minutes: int | None = None
    sla_status: FreshnessSlaStatus
    sla_explanation: str


class UpdateFreshnessPolicyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    freshness_warn_hours: int = Field(ge=1, le=8760)
    freshness_critical_hours: int = Field(ge=1, le=17520)
    notes: str | None = Field(default=None, max_length=300)


class DistributionBucketItem(BaseModel):
    label: str
    count: int = Field(ge=0)
    share_pct: float = Field(ge=0.0, le=100.0)


class ColumnProfileItem(BaseModel):
    column_name: str
    display_name: str
    friendly_type: str
    is_numeric: bool
    required_by_contract: bool
    total_rows: int = Field(ge=0)
    non_null_count: int = Field(ge=0)
    null_count: int = Field(ge=0)
    null_rate_pct: float = Field(ge=0.0, le=100.0)
    distinct_count: int = Field(ge=0)
    duplicate_count: int = Field(ge=0)
    duplicate_rate_pct: float = Field(ge=0.0, le=100.0)
    min_display: str | None = None
    max_display: str | None = None
    median_display: str | None = None
    p95_display: str | None = None
    outlier_count: int = Field(default=0, ge=0)
    outlier_bounds_label: str | None = None
    outliers_preserved: bool = True
    buckets: list[DistributionBucketItem] = Field(default_factory=list)


class DatasetProfileResponse(BaseModel):
    source_namespace: str
    dataset_id: ProfileDatasetId
    dataset_display_name: str
    snapshot_id: str | None = None
    snapshot_version: int | None = None
    batch_id: str | None = None
    total_rows: int = Field(ge=0)
    business_key_duplicate_rows: int = Field(default=0, ge=0)
    outliers_preserved_note: str
    columns: list[ColumnProfileItem]


class DataContractVersionItem(BaseModel):
    contract_id: str
    source_namespace: str
    dataset_id: ProfileDatasetId
    dataset_display_name: str
    version_number: int
    status: ContractRecordStatus
    required_columns: list[str]
    required_column_labels: list[str]
    allowed_extra_columns: list[str]
    allowed_extra_column_labels: list[str]
    business_rules: list[str]
    max_rejection_rate_pct: float
    max_null_rate_pct: float
    change_summary: str
    proposed_by_username: str | None = None
    reviewed_by_username: str | None = None
    review_note: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None


class DatasetContractEvaluationItem(BaseModel):
    dataset_id: ProfileDatasetId
    dataset_display_name: str
    active_contract: DataContractVersionItem
    compliance_status: ContractComplianceStatus
    actual_row_count: int | None = None
    missing_required_columns: list[str] = Field(default_factory=list)
    unapproved_extra_columns: list[str] = Field(default_factory=list)
    observed_rejection_rate_pct: float | None = None
    observed_max_null_rate_pct: float | None = None
    pending_proposals_count: int = 0


class CreateContractProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: ProfileDatasetId
    required_columns: list[str] = Field(min_length=1, max_length=40)
    allowed_extra_columns: list[str] = Field(default_factory=list, max_length=40)
    max_rejection_rate_pct: float = Field(default=50.0, ge=0.0, le=100.0)
    max_null_rate_pct: float = Field(default=5.0, ge=0.0, le=100.0)
    change_summary: str = Field(min_length=4, max_length=300)


class ReviewContractProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["APPROVE", "REJECT"]
    review_note: str = Field(min_length=4, max_length=300)


class ImpactDependencyItem(BaseModel):
    consumer_id: str
    consumer_name: str
    target_href: str
    depends_on_datasets: list[str]
    linked_dashboard_blocks: list[str]
    readiness_status: ImpactReadinessStatus
    status_label: str
    impact_explanation: str


class QualitySuggestionItem(BaseModel):
    suggestion_id: str
    source_namespace: str
    snapshot_id: str | None = None
    target_dataset_id: str
    target_dataset_name: str
    finding_code: str
    source_type: SuggestionSourceType
    verification_status: Literal["DETERMINISTIC_RULE", "UNVERIFIED_LLM_OUTPUT"]
    status: SuggestionStatus
    title: str
    evidence_summary: str
    proposed_action: str
    requires_human_approval: bool = True
    autonomous_execution_note: str
    created_by_username: str | None = None
    reviewed_by_username: str | None = None
    review_note: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None


class GenerateQualitySuggestionsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    use_ai: bool = False


class ReviewQualitySuggestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["APPROVE", "DISMISS"]
    review_note: str = Field(min_length=4, max_length=300)


class QualityOverviewResponse(BaseModel):
    source_namespace: str
    data_classification: DataClassification
    operational_db_status: str
    bronze_batch_count: int = Field(ge=0)
    active_snapshot_id: str | None = None
    active_snapshot_version: int | None = None
    active_period_start: date | None = None
    active_period_end: date | None = None
    same_batch_input_rows: int = Field(default=0, ge=0)
    same_batch_valid_rows: int = Field(default=0, ge=0)
    same_batch_rejected_rows: int = Field(default=0, ge=0)
    same_batch_excluded_cancelled_rows: int = Field(default=0, ge=0)
    same_batch_pass_rate_pct: float | None = None
    same_batch_rejection_rate_pct: float | None = None
    quality_gate_passed: bool = False
    currencies_detected: list[str] = Field(default_factory=list)
    error_breakdown: dict[str, int] = Field(default_factory=dict)
    assumptions_applied: list[str] = Field(default_factory=list)
    rejected_records_preview: list[RejectedRecord] = Field(default_factory=list)
    halted_batch_alert: HaltedBatchAlert | None = None
    score: QualityScoreSummary
    freshness: FreshnessMonitorSummary
    contract_evaluations: list[DatasetContractEvaluationItem]
    contract_history: list[DataContractVersionItem]
    impact_dependencies: list[ImpactDependencyItem]
    suggestions: list[QualitySuggestionItem]
    evaluation_scope_label: str = "Toàn hệ thống (dữ liệu phân tích tổng hợp)"
    readiness_verdict: QualityReadinessVerdict = "READY"
    readiness_title: str = ""
    readiness_detail: str = ""
    blocked_imports_count: int = Field(default=0, ge=0)
    operational_gaps_count: int = Field(default=0, ge=0)
    issues: list[QualityIssueItem] = Field(default_factory=list)
