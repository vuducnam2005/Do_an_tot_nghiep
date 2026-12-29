from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

DecisionProposalType = Literal[
    "PRICE_ADJUSTMENT",
    "ASSORTMENT_FOCUS",
    "TARGET_PACING_RECOVERY",
    "DATA_HYGIENE_ACTION",
    "STOCK_REPLENISHMENT_ADVISORY",
    "PROMOTION_CAMPAIGN_ADVISORY",
]

UNSUPPORTED_EXECUTION_PROPOSAL_TYPES: frozenset[str] = frozenset(
    {
        "STOCK_REPLENISHMENT_ADVISORY",
        "PROMOTION_CAMPAIGN_ADVISORY",
    }
)

DecisionProposalStatus = Literal[
    "DRAFT",
    "PENDING_APPROVAL",
    "APPROVED",
    "REJECTED",
    "SUPERSEDED",
    "CANCELLED",
]

DecisionExecutionMode = Literal[
    "MANUAL_TASK_EXECUTION",
    "DRAFT_ONLY_UNSUPPORTED_DOMAIN",
]

DecisionPriorityTier = Literal["P1_CRITICAL", "P2_HIGH", "P3_MODERATE"]
DecisionRiskLevel = Literal["LOW", "MEDIUM", "HIGH"]

DecisionExecutionStatus = Literal[
    "NOT_STARTED",
    "PARTIALLY_EXECUTED",
    "EXECUTED_AS_PLANNED",
    "DEVIATED",
    "CANCELLED",
]

DecisionEvaluationStatus = Literal[
    "AWAITING_OUTCOME_WINDOW",
    "PARTIAL_WINDOW_OBSERVED",
    "OBSERVATIONAL_READY",
    "INSUFFICIENT_EVIDENCE",
]

DecisionOutcomeVerdict = Literal[
    "POSITIVE_OBSERVED",
    "NEUTRAL_OR_MIXED",
    "NEGATIVE_OBSERVED",
    "PENDING_OBSERVATION",
    "INCONCLUSIVE",
]

DecisionConfounderCode = Literal[
    "CALENDAR_HOLIDAY_OR_CLOSED_DAY",
    "INCOMPLETE_OBSERVED_DAYS",
    "NO_SALES_CONTROL_GROUP",
    "EXTERNAL_PROMOTION_OVERLAP",
    "SEASONALITY_SHIFT",
    "COMPETITOR_OR_PRICING_CHANGE",
    "SUPPLY_DISRUPTION",
    "DATA_SYNC_DELAY",
    "STORE_EVENT",
]

WindowDaysLiteral = Literal[7, 14, 30]


def _clean_text(raw: str | None) -> str | None:
    if raw is None:
        return None
    cleaned = _CONTROL_CHARS_RE.sub("", raw).strip()
    return cleaned or None


def _clean_steps(raw_steps: list[str]) -> list[str]:
    out: list[str] = []
    for item in raw_steps:
        cleaned = _clean_text(item)
        if cleaned:
            out.append(cleaned[:240])
    return out[:8]


class DecisionScopeFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str | None = Field(default=None, max_length=40)
    category: str | None = Field(default=None, max_length=120)
    external_product_id: str | None = Field(default=None, max_length=128)
    window_days: WindowDaysLiteral = 7

    @field_validator("location_id", "category", "external_product_id")
    @classmethod
    def _clean_opt(cls, val: str | None) -> str | None:
        return _clean_text(val)


class DecisionRankingBreakdown(BaseModel):
    model_config = ConfigDict(extra="forbid")

    formula_version: Literal["decision-rank-v1.0"] = "decision-rank-v1.0"
    impact_score: float = Field(ge=0.0, le=100.0)
    urgency_score: float = Field(ge=0.0, le=100.0)
    evidence_completeness_score: float = Field(ge=0.0, le=100.0)
    risk_penalty: float = Field(ge=0.0, le=100.0)
    priority_score: float = Field(ge=0.0, le=100.0)
    priority_tier: DecisionPriorityTier
    risk_level: DecisionRiskLevel
    formula_expression_vi: str
    is_probability_of_success: Literal[False] = False
    constraints: list[str]
    missing_cogs_margin_constraint: bool = True
    missing_supply_lead_time_constraint: bool = True


class DecisionEvidenceBundle(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: str | None = None
    source_fingerprint: str | None = None
    window_days: WindowDaysLiteral = 7
    baseline_revenue_vnd: int = Field(ge=0)
    baseline_orders: int = Field(ge=0)
    baseline_units: int = Field(ge=0)
    observed_days: int = Field(ge=0)
    alert_target_key: str | None = None
    alert_type: str | None = None
    alert_severity: str | None = None
    on_hand_quantity: int | None = None
    reorder_point: int | None = None
    estimated_days_of_cover: float | None = None
    linked_scenario_id: str | None = None
    linked_scenario_name: str | None = None
    linked_scenario_version: int | None = None
    linked_scenario_projected_revenue_vnd: int | None = None
    linked_scenario_delta_pct: float | None = None
    linked_target_id: str | None = None
    linked_target_title: str | None = None
    linked_target_revenue_vnd: int | None = None
    evidence_notes_vi: list[str]


class DecisionActionPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_mode: DecisionExecutionMode
    summary_vi: str
    steps_vi: list[str]
    capability_ready: bool
    blocking_reason_vi: str | None = None


class CreateDecisionProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=160)
    summary: str | None = Field(default=None, max_length=1000)
    proposal_type: DecisionProposalType = "PRICE_ADJUSTMENT"
    scope_filters: DecisionScopeFilters = Field(default_factory=DecisionScopeFilters)
    source_alert_target_key: str | None = Field(default=None, max_length=160)
    linked_scenario_id: str | None = Field(default=None, max_length=32)
    linked_target_id: str | None = Field(default=None, max_length=32)
    impact_hint: float | None = Field(default=None, ge=0.0, le=100.0)
    urgency_hint: float | None = Field(default=None, ge=0.0, le=100.0)
    action_summary_vi: str = Field(min_length=3, max_length=500)
    action_steps_vi: list[str] = Field(default_factory=list)
    assignee_user_id: int | None = Field(default=None, ge=1)
    due_date: date | None = None
    submit_immediately: bool = True
    approve_immediately: bool = False
    create_operational_task: bool = False
    proposed_purchase_quantity: float | int | str | None = None

    @field_validator("title", "action_summary_vi")
    @classmethod
    def _clean_required(cls, val: str) -> str:
        cleaned = _clean_text(val)
        if not cleaned or len(cleaned) < 3:
            raise ValueError("Nội dung cần dài ít nhất 3 ký tự.")
        return cleaned

    @field_validator("summary", "source_alert_target_key", "linked_scenario_id", "linked_target_id")
    @classmethod
    def _clean_optional(cls, val: str | None) -> str | None:
        return _clean_text(val)

    @field_validator("action_steps_vi")
    @classmethod
    def _norm_steps(cls, val: list[str]) -> list[str]:
        return _clean_steps(val)

    @model_validator(mode="after")
    def _forbid_fabricated_purchase_qty(self) -> CreateDecisionProposalRequest:
        if self.proposed_purchase_quantity is not None:
            raise ValueError(
                "Chưa có thời gian giao hàng nhà cung cấp, tồn an toàn và mức đặt tối thiểu nên không được phép nhập hoặc tự sinh số lượng đặt mua."
            )
        return self


class CreateProposalVersionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=3, max_length=160)
    summary: str | None = Field(default=None, max_length=1000)
    scope_filters: DecisionScopeFilters | None = None
    linked_scenario_id: str | None = Field(default=None, max_length=32)
    linked_target_id: str | None = Field(default=None, max_length=32)
    impact_hint: float | None = Field(default=None, ge=0.0, le=100.0)
    urgency_hint: float | None = Field(default=None, ge=0.0, le=100.0)
    action_summary_vi: str | None = Field(default=None, min_length=3, max_length=500)
    action_steps_vi: list[str] | None = None
    rebind_to_active_snapshot: bool = False
    change_note: str = Field(min_length=2, max_length=300)
    proposed_purchase_quantity: float | int | str | None = None

    @field_validator("title", "summary", "linked_scenario_id", "linked_target_id", "action_summary_vi", "change_note")
    @classmethod
    def _clean_opt(cls, val: str | None) -> str | None:
        return _clean_text(val)

    @field_validator("action_steps_vi")
    @classmethod
    def _norm_steps(cls, val: list[str] | None) -> list[str] | None:
        if val is None:
            return None
        return _clean_steps(val)

    @model_validator(mode="after")
    def _forbid_fabricated_purchase_qty(self) -> CreateProposalVersionRequest:
        if self.proposed_purchase_quantity is not None:
            raise ValueError(
                "Chưa có thời gian giao hàng nhà cung cấp, tồn an toàn và mức đặt tối thiểu nên không được phép nhập hoặc tự sinh số lượng đặt mua."
            )
        return self


class SubmitDecisionProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str | None = Field(default=None, max_length=400)

    @field_validator("note")
    @classmethod
    def _clean_note(cls, val: str | None) -> str | None:
        return _clean_text(val)


class ApproveDecisionProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(ge=1)
    idempotency_key: str = Field(min_length=4, max_length=96)
    decision_reason: str | None = Field(default=None, max_length=500)
    assignee_user_id: int | None = Field(default=None, ge=1)
    due_date: date | None = None
    create_operational_task: bool = False

    @field_validator("idempotency_key")
    @classmethod
    def _clean_idem(cls, val: str) -> str:
        cleaned = _clean_text(val)
        if not cleaned or len(cleaned) < 4:
            raise ValueError("Mã chống trùng thao tác phê duyệt không hợp lệ.")
        return cleaned

    @field_validator("decision_reason")
    @classmethod
    def _clean_reason(cls, val: str | None) -> str | None:
        return _clean_text(val)


class RejectDecisionProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: int | None = Field(default=None, ge=1)
    decision_reason: str = Field(min_length=5, max_length=500)

    @field_validator("decision_reason")
    @classmethod
    def _clean_reason(cls, val: str) -> str:
        cleaned = _clean_text(val)
        if not cleaned or len(cleaned) < 5:
            raise ValueError("Vui lòng nhập lý do từ chối dài ít nhất 5 ký tự.")
        return cleaned


class AssignDecisionProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assignee_user_id: int | None = Field(default=None, ge=1)
    due_date: date | None = None
    note: str | None = Field(default=None, max_length=400)

    @field_validator("note")
    @classmethod
    def _clean_note(cls, val: str | None) -> str | None:
        return _clean_text(val)


class ExecuteProposalActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=1500)
    priority: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "HIGH"
    assignee_user_id: int | None = Field(default=None, ge=1)
    due_date: date | None = None

    @field_validator("title", "description")
    @classmethod
    def _clean_opt(cls, val: str | None) -> str | None:
        return _clean_text(val)


class EvaluateProposalOutcomeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_status: DecisionExecutionStatus
    adherence_pct: Decimal = Field(ge=Decimal("0"), le=Decimal("100"))
    window_days: WindowDaysLiteral = 7
    baseline_start_date: date | None = None
    baseline_end_date: date | None = None
    outcome_start_date: date | None = None
    outcome_end_date: date | None = None
    selected_confounders: list[DecisionConfounderCode] = Field(default_factory=list)
    confounder_notes_vi: str | None = Field(default=None, max_length=500)
    outcome_verdict: DecisionOutcomeVerdict | None = None
    feedback_summary: str | None = Field(default=None, max_length=800)
    lessons_learned: str | None = Field(default=None, max_length=800)

    @field_validator("confounder_notes_vi", "feedback_summary", "lessons_learned")
    @classmethod
    def _clean_opt(cls, val: str | None) -> str | None:
        return _clean_text(val)

    @model_validator(mode="after")
    def _validate_windows(self) -> EvaluateProposalOutcomeRequest:
        dates_present = [
            self.baseline_start_date,
            self.baseline_end_date,
            self.outcome_start_date,
            self.outcome_end_date,
        ]
        if any(d is not None for d in dates_present) and not all(d is not None for d in dates_present):
            raise ValueError("Cần nhập đủ 4 mốc ngày trước và sau khi thực hiện nếu tùy chỉnh cửa sổ theo dõi.")
        if all(d is not None for d in dates_present):
            assert self.baseline_start_date is not None
            assert self.baseline_end_date is not None
            assert self.outcome_start_date is not None
            assert self.outcome_end_date is not None
            if self.baseline_end_date < self.baseline_start_date:
                raise ValueError("Ngày kết thúc kỳ nền không được nhỏ hơn ngày bắt đầu kỳ nền.")
            if self.outcome_end_date < self.outcome_start_date:
                raise ValueError("Ngày kết thúc kỳ theo dõi không được nhỏ hơn ngày bắt đầu kỳ theo dõi.")
            if self.outcome_start_date <= self.baseline_end_date:
                raise ValueError("Cửa sổ theo dõi kết quả sau phê duyệt không được chồng lấn lên kỳ nền trước đó.")
        return self


class DecisionProposalVersionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: str
    version_number: int
    pinned_snapshot_id: str | None = None
    pinned_source_fingerprint: str | None = None
    scope_filters: DecisionScopeFilters
    evidence_bundle: DecisionEvidenceBundle
    ranking_score: DecisionRankingBreakdown
    action_plan: DecisionActionPlan
    change_note: str | None = None
    created_by_username: str | None = None
    created_at: datetime


class DecisionAuditEventItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    proposal_version_number: int
    event_type: str
    actor_username: str | None = None
    actor_display_name: str | None = None
    previous_status: str | None = None
    new_status: str | None = None
    note: str | None = None
    created_at: datetime


class DecisionConfounderItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: DecisionConfounderCode
    label_vi: str
    source: Literal["AUTO_DETECTED", "USER_RECORDED"]
    detail_vi: str


class DecisionWindowMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_date: date
    end_date: date
    expected_days: int
    observed_days: int
    revenue_vnd: int
    orders_count: int
    units_sold: int
    aov_vnd: int | None = None


class DecisionOutcomeDeltaSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revenue_delta_vnd: int
    revenue_delta_pct: float | None = None
    orders_delta: int
    orders_delta_pct: float | None = None
    units_delta: int
    units_delta_pct: float | None = None
    aov_delta_vnd: int | None = None
    scenario_expected_delta_pct: float | None = None
    target_revenue_vnd: int | None = None
    comparison_note_vi: str


class DecisionOutcomeEvaluationItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome_id: str
    proposal_id: str
    proposal_version_number: int
    execution_status: DecisionExecutionStatus
    adherence_pct: float
    window_days: WindowDaysLiteral
    evaluation_status: DecisionEvaluationStatus
    evaluated_snapshot_id: str | None = None
    metrics_before: DecisionWindowMetrics
    metrics_after: DecisionWindowMetrics
    delta_summary: DecisionOutcomeDeltaSummary
    attribution_type: Literal["OBSERVATIONAL_BEFORE_AFTER_ONLY"] = "OBSERVATIONAL_BEFORE_AFTER_ONLY"
    causal_claim_allowed: Literal[False] = False
    causal_design_status: Literal["DEFERRED_TO_CAUSAL_64"] = "DEFERRED_TO_CAUSAL_64"
    causal_disclosure_vi: str
    confounders: list[DecisionConfounderItem]
    outcome_verdict: DecisionOutcomeVerdict
    feedback_summary: str | None = None
    lessons_learned: str | None = None
    evaluated_by_username: str | None = None
    evaluated_at: datetime


class DecisionProposalSummaryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposal_id: str
    proposal_code: str
    title: str
    summary: str | None = None
    proposal_type: DecisionProposalType
    status: DecisionProposalStatus
    execution_mode: DecisionExecutionMode
    scope_mode: Literal["ALL_LOCATIONS", "SCOPED"]
    location_id: str | None = None
    location_name: str | None = None
    scope_summary_vi: str
    current_version: int
    pinned_snapshot_id: str | None = None
    active_snapshot_id: str | None = None
    is_evidence_stale: bool = False
    priority_score: float
    priority_tier: DecisionPriorityTier
    risk_level: DecisionRiskLevel
    proposer_username: str | None = None
    proposer_display_name: str | None = None
    assignee_user_id: int | None = None
    assignee_username: str | None = None
    assignee_display_name: str | None = None
    decided_by_display_name: str | None = None
    decided_at: datetime | None = None
    decision_reason: str | None = None
    due_date: date | None = None
    source_alert_target_key: str | None = None
    category: str | None = None
    external_product_id: str | None = None
    linked_scenario_id: str | None = None
    linked_scenario_name: str | None = None
    linked_target_id: str | None = None
    linked_target_title: str | None = None
    linked_task_id: str | None = None
    linked_task_title: str | None = None
    linked_task_status: str | None = None
    action_executed_at: datetime | None = None
    has_outcome: bool = False
    execution_status: DecisionExecutionStatus | None = None
    outcome_verdict: DecisionOutcomeVerdict | None = None
    outcome_evaluated_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class DecisionProposalDetailResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposal: DecisionProposalSummaryItem
    active_version: DecisionProposalVersionItem
    versions: list[DecisionProposalVersionItem]
    audit_events: list[DecisionAuditEventItem]
    outcome: DecisionOutcomeEvaluationItem | None = None
    stale_evidence_warning_vi: str | None = None
    acknowledge_vs_approval_note_vi: str


class DecisionAssigneeOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: int
    username: str
    display_name: str
    role: str
    location_access_mode: str


class DecisionScenarioOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: str
    scenario_name: str
    current_version: int
    scope_summary_vi: str
    base_projected_revenue_vnd: int


class DecisionTargetOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_id: str
    title: str
    period_start: date
    period_end: date
    target_revenue_vnd: int
    location_id: str | None = None


class DecisionWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    active_snapshot_id: str | None = None
    can_propose: bool
    can_approve: bool
    can_manage_tasks: bool
    acknowledge_vs_approval_note_vi: str
    pending_approval_count: int
    approved_count: int
    outcomes_recorded_count: int
    proposals: list[DecisionProposalSummaryItem]
    assignee_options: list[DecisionAssigneeOption]
    scenario_options: list[DecisionScenarioOption]
    target_options: list[DecisionTargetOption]
    location_options: list[dict[str, str]]
    category_options: list[str]
    product_options: list[dict[str, str]]


class DecisionOverviewSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    active_snapshot_id: str | None = None
    pending_approval_count: int = 0
    approved_count: int = 0
    outcomes_recorded_count: int = 0
    stale_pending_count: int = 0
    top_proposals: list[DecisionProposalSummaryItem] = Field(default_factory=list)
    latest_outcome_at: datetime | None = None
    latest_outcome_verdict: DecisionOutcomeVerdict | None = None
    latest_outcome_proposal_id: str | None = None
    latest_outcome_proposal_title: str | None = None
    causal_note_vi: str
