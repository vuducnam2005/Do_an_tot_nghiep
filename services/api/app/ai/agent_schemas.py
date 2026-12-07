from __future__ import annotations

from datetime import date, datetime
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.ai.conversational_schemas import (
    AssistantCitationItem,
    AssistantNumericVerificationReport,
    AssistantScopeState,
    AssistantVerificationStatus,
)
from app.ai.knowledge_schemas import AssistantDocumentCitationItem
from app.ai.llmops_schemas import (
    CostStatusType,
    UsageStatusType,
)

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

AgentWorkflowPreset = Literal[
    "COMPREHENSIVE_DIAGNOSIS",
    "FORECAST_AND_DRIFT_AUDIT",
    "QUALITY_AND_REPORT_PACK",
    "CUSTOM_BOUNDED_GOAL",
]

AgentRunStatus = Literal[
    "RUNNING",
    "AWAITING_APPROVAL",
    "COMPLETED",
    "CANCELLED",
    "TIMED_OUT",
    "BUDGET_EXCEEDED",
    "FAILED",
    "ABSTAINED",
]

AgentSpecialistRole = Literal[
    "PLANNER_COORDINATOR",
    "ANALYTICS_AGENT",
    "FORECAST_MONITORING_AGENT",
    "DATA_QUALITY_AGENT",
    "KNOWLEDGE_RAG_AGENT",
    "REPORT_ACTION_AGENT",
]

AgentStepType = Literal[
    "PLAN",
    "READ_TOOL",
    "HANDOFF",
    "SYNTHESIS_VERIFY",
    "ACTION_PROPOSAL",
]

AgentStepStatus = Literal[
    "SUCCEEDED",
    "SKIPPED",
    "ACCESS_DENIED",
    "CANCELLED",
    "TIMED_OUT",
    "BUDGET_EXCEEDED",
    "FAILED",
]

AgentActionType = Literal[
    "CREATE_OPERATIONAL_TASK",
    "SAVE_REPORT_TEMPLATE",
    "UNSUPPORTED_FUTURE_DOMAIN",
]

AgentActionStatus = Literal[
    "PENDING_APPROVAL",
    "APPROVED_EXECUTED",
    "REJECTED",
    "EXPIRED_OR_CANCELLED",
    "BLOCKED_UNSUPPORTED",
]


def _clean_single_line(raw: str, *, max_len: int = 600) -> str:
    cleaned = _CONTROL_CHARS_RE.sub("", raw or "")
    cleaned = " ".join(cleaned.strip().split())
    return cleaned[:max_len]


class AgentHandoffPacket(BaseModel):
    """
    Typed acyclic handoff packet transferred between specialist nodes along a fixed DAG.
    Carries ONLY grounded identifiers, pinned snapshot reference, and typed scope —
    NEVER raw untrusted prompt text or retrieved passage text.
    """

    model_config = ConfigDict(extra="forbid")

    from_role: AgentSpecialistRole
    to_role: AgentSpecialistRole
    pinned_snapshot_id: str | None = Field(default=None, max_length=64)
    scope_state: AssistantScopeState
    verified_cite_ids: list[str] = Field(default_factory=list, max_length=24)
    doc_cite_ids: list[str] = Field(default_factory=list, max_length=12)
    focus_tags: list[str] = Field(default_factory=list, max_length=12)


class CreateAgentRunRequest(BaseModel):
    """Request to launch a bounded multi-step in-product analysis & proposal workflow."""

    model_config = ConfigDict(extra="forbid")

    workflow_preset: AgentWorkflowPreset = "COMPREHENSIVE_DIAGNOSIS"
    goal_text: str = Field(default="", max_length=600)
    scope_override: AssistantScopeState | None = None
    conversation_id: str | None = Field(default=None, max_length=32)
    max_steps: int = Field(default=6, ge=1, le=6)
    max_tool_calls: int = Field(default=4, ge=1, le=6)
    timeout_seconds: int = Field(default=25, ge=1, le=60)
    propose_operational_task: bool = False
    propose_report_template: bool = False
    task_assignee_user_id: int | None = Field(default=None, ge=1)
    task_due_date: date | None = None

    @field_validator("goal_text")
    @classmethod
    def _clean_goal(cls, val: str) -> str:
        return _clean_single_line(val, max_len=600)

    @field_validator("conversation_id")
    @classmethod
    def _clean_conv_id(cls, val: str | None) -> str | None:
        if val is None:
            return None
        cleaned = _clean_single_line(val, max_len=32)
        return cleaned if cleaned else None


class CancelAgentRunRequest(BaseModel):
    """Explicit cancel request for an active or approval-pending workflow run."""

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(default="", max_length=250)

    @field_validator("reason")
    @classmethod
    def _clean_reason(cls, val: str) -> str:
        return _clean_single_line(val, max_len=250)


class DecideAgentActionRequest(BaseModel):
    """Approval or rejection payload for a pending workflow action proposal."""

    model_config = ConfigDict(extra="forbid")

    decision_note: str = Field(default="", max_length=250)

    @field_validator("decision_note")
    @classmethod
    def _clean_note(cls, val: str) -> str:
        return _clean_single_line(val, max_len=250)


class AgentPresetCatalogItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preset_id: AgentWorkflowPreset
    title_vi: str
    description_vi: str
    default_goal_vi: str
    planned_tools_vi: list[str]
    supports_task_proposal: bool
    supports_report_proposal: bool


class AgentArchitectureMetadata(BaseModel):
    """
    Honest architectural boundary statement distinguishing in-product bounded retail workflows
    from external software-engineering coding helpers.
    """

    model_config = ConfigDict(extra="forbid")

    architecture_mode: Literal["BOUNDED_ACYCLIC_PRODUCT_WORKFLOWS"] = (
        "BOUNDED_ACYCLIC_PRODUCT_WORKFLOWS"
    )
    headline_vi: str
    product_vs_coding_distinction_vi: str
    dag_nodes_order: list[AgentSpecialistRole]
    max_handoffs_per_run: int = 4
    max_provider_calls_per_run: int = 1
    write_approval_policy_vi: str
    supported_write_actions_vi: list[str]
    unsupported_domains_vi: list[str]


class AgentRunStepItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step_id: str
    step_order: int
    specialist_role: AgentSpecialistRole
    specialist_label_vi: str
    step_type: AgentStepType
    step_type_label_vi: str
    status: AgentStepStatus
    status_label_vi: str
    tool_id: str | None = None
    tool_label_vi: str | None = None
    input_summary_vi: str
    output_summary_vi: str
    handoff_from_role: AgentSpecialistRole | None = None
    handoff_to_role: AgentSpecialistRole | None = None
    handoff_packet: AgentHandoffPacket | None = None
    facts_emitted_count: int = 0
    latency_ms: int = 0
    created_at: datetime


class AgentActionProposalItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action_id: str
    run_id: str
    action_type: AgentActionType
    action_type_label_vi: str
    target_module: str
    status: AgentActionStatus
    status_label_vi: str
    required_permission: str
    can_current_user_decide: bool = False
    location_id: str | None = None
    pinned_snapshot_id: str | None = None
    title_vi: str
    preview_summary_vi: str
    payload_preview: dict[str, Any] = Field(default_factory=dict)
    blocked_reason_vi: str | None = None
    executed_resource_type: str | None = None
    executed_resource_id: str | None = None
    executed_deep_link: str | None = None
    decision_note: str = ""
    decided_at: datetime | None = None
    created_at: datetime


class AgentRunSummaryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    workflow_preset: AgentWorkflowPreset
    workflow_preset_label_vi: str
    title_vi: str
    goal_text: str
    scope_summary_vi: str
    pinned_snapshot_id: str | None = None
    status: AgentRunStatus
    status_label_vi: str
    used_steps: int
    max_steps: int
    used_tool_calls: int
    max_tool_calls: int
    used_provider_calls: int
    max_provider_calls: int
    timeout_seconds: int
    verification_status: AssistantVerificationStatus
    verification_label_vi: str
    pending_proposals_count: int = 0
    blocked_proposals_count: int = 0
    executed_proposals_count: int = 0
    usage_status: UsageStatusType
    total_tokens: int | None = None
    cost_status: CostStatusType
    cost_usd: float | None = None
    started_at: datetime
    completed_at: datetime | None = None
    cancelled_at: datetime | None = None
    created_at: datetime


class AgentRunDetailResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: AgentRunSummaryItem
    final_summary_text: str
    citations: list[AssistantCitationItem] = Field(default_factory=list)
    document_citations: list[AssistantDocumentCitationItem] = Field(default_factory=list)
    numeric_verification: AssistantNumericVerificationReport | None = None
    steps: list[AgentRunStepItem] = Field(default_factory=list)
    proposals: list[AgentActionProposalItem] = Field(default_factory=list)
    can_cancel: bool = False
    cancel_reason_vi: str | None = None


class AgentActionDecisionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: AgentActionProposalItem
    run: AgentRunDetailResponse
    idempotent_replay: bool = False
    message_vi: str


class AgentWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    architecture: AgentArchitectureMetadata
    presets: list[AgentPresetCatalogItem]
    can_approve_actions: bool
    can_create_operational_tasks: bool
    can_save_report_templates: bool
    pending_approvals_count: int = 0
    recent_runs: list[AgentRunSummaryItem] = Field(default_factory=list)
    latest_run_detail: AgentRunDetailResponse | None = None
