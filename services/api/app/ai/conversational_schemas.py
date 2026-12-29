from __future__ import annotations

from datetime import date, datetime
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.ai.knowledge_schemas import AssistantDocumentCitationItem
from app.ai.llmops_schemas import (
    AiMessageFeedbackItem,
    AssistantTurnTelemetrySummary,
)
from app.ai.schemas import normalize_question_text
from app.data_pipeline.schemas import DataClassification
from app.modules.analytics.reports_schemas import ReportType
from app.modules.metrics.schemas import MetricCompareMode, MetricGrain

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

AssistantOriginSurface = Literal[
    "assistant",
    "dashboard",
    "analytics",
    "reports",
    "forecasting",
    "quality",
]

AssistantToolId = Literal[
    "query_semantic_metrics",
    "query_deep_analytics_breakdown",
    "preview_business_report",
    "query_scoped_forecast",
    "query_data_quality_and_source_trust",
    "search_governed_knowledge_docs",
    "query_forecast_and_anomaly_monitoring",
    "query_customer_segments_overview",
    "query_marketing_campaigns_overview",
    "query_product_recommendations_overview",
    "query_causal_impact_overview",
    "query_profitability_overview",
    "analyze_business_health",
    "query_open_decisions",
    "query_live_sales_and_products_snapshot",
    "query_live_inventory_and_product_lookup",
    "query_purchasing_and_cashflow_overview",
    "query_online_orders_reviews_and_cskh",
]

AssistantToolCallStatus = Literal[
    "SUCCEEDED",
    "EMPTY_DATA",
    "ACCESS_DENIED",
    "BUDGET_EXCEEDED",
    "TOOL_NOT_ALLOWLISTED",
    "VALIDATION_FAILED",
    "SOURCE_MISMATCH",
    "UNAVAILABLE",
]

AssistantTurnOutcomeStatus = Literal[
    "USER_INPUT",
    "ANSWERED",
    "ABSTAINED",
]

AssistantVerificationStatus = Literal[
    "NOT_APPLICABLE",
    "VERIFIED_GROUNDED",
    "PARTIAL_UNVERIFIED",
    "NUMERIC_MISMATCH_BLOCKED",
    "ABSTAINED_INSUFFICIENT_EVIDENCE",
]

AssistantChartType = Literal["line", "bar"]
AssistantChartUnit = Literal["VND", "ORDERS", "UNITS", "PERCENT"]


def _clean_optional_str(raw: str | None, max_len: int = 120) -> str | None:
    if raw is None:
        return None
    cleaned = _CONTROL_CHARS_RE.sub("", raw).strip()
    if not cleaned:
        return None
    if len(cleaned) > max_len:
        raise ValueError(f"Giá trị lọc không được vượt quá {max_len} ký tự.")
    return cleaned


class AssistantScopeState(BaseModel):
    """Typed, PII-free scope state inherited across conversation turns."""

    model_config = ConfigDict(extra="forbid")

    start_date: date | None = None
    end_date: date | None = None
    category: str | None = None
    product_id: str | None = None
    channel: str | None = None
    location_id: str | None = None
    grain: MetricGrain = "day"
    compare_mode: MetricCompareMode = "none"
    report_type: ReportType | None = None
    forecast_horizon: Literal[7, 14, 30] = 7

    @field_validator("category", "product_id", "channel")
    @classmethod
    def _clean_text_fields(cls, value: str | None) -> str | None:
        return _clean_optional_str(value, 120)

    @field_validator("location_id")
    @classmethod
    def _clean_location_id(cls, value: str | None) -> str | None:
        return _clean_optional_str(value, 40)

    @model_validator(mode="after")
    def _validate_date_range(self) -> AssistantScopeState:
        if (
            self.start_date is not None
            and self.end_date is not None
            and self.start_date > self.end_date
        ):
            raise ValueError("Ngày bắt đầu không được lớn hơn ngày kết thúc.")
        return self


class AssistantCitationItem(BaseModel):
    """Claim-level grounded citation referencing a deterministic Backend metric or tool fact."""

    model_config = ConfigDict(extra="forbid")

    cite_id: str
    fact_id: str
    source_tool: AssistantToolId
    source_tool_label_vi: str
    label_vi: str
    formatted_value: str
    raw_value: int | float | None = None
    unit: str
    currency: str | None = None
    period_label: str | None = None
    scope_label_vi: str
    snapshot_id: str | None = None
    deep_link_href: str


class AssistantToolCallAudit(BaseModel):
    """Audit record of an allowlisted read-tool invocation within the per-turn budget."""

    model_config = ConfigDict(extra="forbid")

    call_index: int = Field(ge=1)
    tool_id: str
    tool_label_vi: str
    status: AssistantToolCallStatus
    arguments_summary_vi: str
    snapshot_id: str | None = None
    facts_emitted_count: int = Field(default=0, ge=0)
    note_vi: str | None = None


class AssistantNumericClaimCheck(BaseModel):
    """Result of cross-checking one extracted numeric claim from LLM output against EvidenceLedger."""

    model_config = ConfigDict(extra="forbid")

    raw_token: str
    parsed_value: float
    detected_kind: Literal["currency", "percent", "count"]
    matched: bool
    matched_cite_id: str | None = None
    matched_label_vi: str | None = None


class AssistantNumericVerificationReport(BaseModel):
    """Transparent post-generation verification summary (distinct from basic text length check)."""

    model_config = ConfigDict(extra="forbid")

    verifier_version: str = "numeric-ledger-v1"
    provider_text_length_valid: bool = True
    checked_claims_count: int = Field(default=0, ge=0)
    matched_claims_count: int = Field(default=0, ge=0)
    unmatched_claims: list[str] = Field(default_factory=list)
    claims_detail: list[AssistantNumericClaimCheck] = Field(default_factory=list)
    abstain_code: str | None = None
    summary_vi: str


class AssistantChartPoint(BaseModel):
    """Single data point in a controlled chart draft (always populated by Python, never LLM)."""

    model_config = ConfigDict(extra="forbid")

    label: str
    primary_value: float | int
    comparison_value: float | int | None = None
    lower_bound: float | int | None = None
    upper_bound: float | int | None = None


class AssistantChartDraft(BaseModel):
    """Controlled chart specification built deterministically from governed Backend series."""

    model_config = ConfigDict(extra="forbid")

    chart_type: AssistantChartType
    title_vi: str
    subtitle_vi: str
    primary_series_label_vi: str
    comparison_series_label_vi: str | None = None
    unit: AssistantChartUnit
    currency: str | None = "VND"
    snapshot_id: str | None = None
    deep_link_href: str
    points: list[AssistantChartPoint] = Field(default_factory=list)


class AssistantReportDraftColumn(BaseModel):
    """Column metadata for a controlled report draft preview."""

    model_config = ConfigDict(extra="forbid")

    key: str
    label_vi: str
    align: Literal["left", "right"] = "left"


class AssistantReportDraft(BaseModel):
    """Controlled report draft pinned to a governed ReportType and active snapshot."""

    model_config = ConfigDict(extra="forbid")

    report_type: ReportType
    title_vi: str
    subtitle_vi: str
    applied_filters_summary_vi: str
    snapshot_label: str
    snapshot_id: str | None = None
    total_rows: int = Field(ge=0)
    columns: list[AssistantReportDraftColumn] = Field(default_factory=list)
    preview_rows: list[dict[str, str | int | float | None]] = Field(default_factory=list)
    supported_formats: list[Literal["xlsx", "csv", "pdf"]] = Field(
        default_factory=lambda: ["xlsx", "csv", "pdf"]
    )
    can_save_template: bool = False
    suggested_template_name: str
    template_payload: dict[str, Any] = Field(default_factory=dict)
    deep_link_href: str


class AssistantMessageItem(BaseModel):
    """Single persisted user or assistant message inside an owner-isolated conversation."""

    model_config = ConfigDict(extra="forbid")

    message_id: str
    turn_index: int
    role: Literal["user", "assistant"]
    content_text: str
    outcome_status: AssistantTurnOutcomeStatus
    verification_status: AssistantVerificationStatus
    verification_label_vi: str
    provider_name: str | None = None
    model_name: str | None = None
    data_classification: DataClassification | None = None
    disclaimer_text: str | None = None
    scope_snapshot: AssistantScopeState = Field(default_factory=AssistantScopeState)
    tool_calls: list[AssistantToolCallAudit] = Field(default_factory=list)
    citations: list[AssistantCitationItem] = Field(default_factory=list)
    document_citations: list[AssistantDocumentCitationItem] = Field(default_factory=list)
    numeric_verification: AssistantNumericVerificationReport | None = None
    chart_draft: AssistantChartDraft | None = None
    report_draft: AssistantReportDraft | None = None
    follow_up_suggestions: list[str] = Field(default_factory=list)
    feedback: AiMessageFeedbackItem | None = None
    created_at: datetime


class AssistantConversationSummaryItem(BaseModel):
    """Summary row for listing an owner's active (non-expired) conversations."""

    model_config = ConfigDict(extra="forbid")

    conversation_id: str
    title: str
    origin_surface: AssistantOriginSurface
    origin_surface_label_vi: str
    origin_widget_id: str | None = None
    scope: AssistantScopeState
    scope_summary_text: str
    pinned_snapshot_id: str | None = None
    message_count: int = Field(ge=0)
    expires_at: datetime
    last_message_at: datetime
    created_at: datetime


class AssistantRetentionPolicyPublic(BaseModel):
    """Namespace retention policy governing conversation expiry and max turn count."""

    model_config = ConfigDict(extra="forbid")

    policy_id: str
    source_namespace: str
    retention_days: int = Field(ge=1, le=365)
    max_messages_per_conversation: int = Field(ge=10, le=200)
    auto_purge_expired: bool = True
    can_manage: bool = False
    updated_at: datetime


class UpdateAssistantRetentionPolicyRequest(BaseModel):
    """Admin/Manager request to update assistant conversation retention settings."""

    model_config = ConfigDict(extra="forbid")

    retention_days: int = Field(ge=1, le=365)
    max_messages_per_conversation: int = Field(default=60, ge=10, le=200)
    auto_purge_expired: bool = True


class AssistantConversationListResponse(BaseModel):
    """Owner-scoped conversation list and active retention policy."""

    model_config = ConfigDict(extra="forbid")

    retention_policy: AssistantRetentionPolicyPublic
    items: list[AssistantConversationSummaryItem] = Field(default_factory=list)


class AssistantConversationDetailResponse(BaseModel):
    """Full owner-scoped conversation detail with messages, scope summary, and citations."""

    model_config = ConfigDict(extra="forbid")

    conversation: AssistantConversationSummaryItem
    retention_policy: AssistantRetentionPolicyPublic
    messages: list[AssistantMessageItem] = Field(default_factory=list)


class CreateAssistantConversationRequest(BaseModel):
    """Explicit request to initialize a new conversation with initial scope."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=200)
    origin_surface: AssistantOriginSurface = "assistant"
    origin_widget_id: str | None = Field(default=None, max_length=48)
    scope: AssistantScopeState = Field(default_factory=AssistantScopeState)

    @field_validator("title", "origin_widget_id")
    @classmethod
    def _clean_opt(cls, value: str | None) -> str | None:
        return _clean_optional_str(value, 200)


class AssistantChatTurnRequest(BaseModel):
    """Send a question to a new or existing conversation with optional scope/draft controls."""

    model_config = ConfigDict(extra="forbid")

    question: str
    conversation_id: str | None = Field(default=None, max_length=40)
    origin_surface: AssistantOriginSurface = "assistant"
    origin_widget_id: str | None = Field(default=None, max_length=48)
    scope_override: AssistantScopeState | None = None
    requested_chart_draft: bool = False
    requested_report_draft: bool = False

    @field_validator("question")
    @classmethod
    def _validate_question(cls, value: str) -> str:
        normalized = normalize_question_text(value)
        if len(normalized) < 3 or len(normalized) > 500:
            raise ValueError(
                "Câu hỏi phân tích phải có độ dài từ 3 đến 500 ký tự sau chuẩn hóa."
            )
        return normalized

    @field_validator("conversation_id", "origin_widget_id")
    @classmethod
    def _clean_ids(cls, value: str | None) -> str | None:
        return _clean_optional_str(value, 48)


class AssistantChatTurnResponse(BaseModel):
    """Response for one conversational BI turn with updated conversation and verified message."""

    model_config = ConfigDict(extra="forbid")

    conversation: AssistantConversationSummaryItem
    user_message: AssistantMessageItem
    assistant_message: AssistantMessageItem
    tool_budget_max_calls: int = 3
    tool_budget_used_calls: int = 0
    telemetry: AssistantTurnTelemetrySummary | None = None


class AssistantToolCatalogItem(BaseModel):
    """Public declarative metadata and JSON Schema for one allowlisted read tool."""

    model_config = ConfigDict(extra="forbid")

    tool_id: AssistantToolId
    display_name_vi: str
    description_vi: str
    required_permissions: list[str]
    requires_all_locations_scope: bool = False
    is_permitted_for_current_user: bool
    input_json_schema: dict[str, Any]


class AssistantToolCatalogResponse(BaseModel):
    """Catalog of allowlisted read-only tools exposed to the conversational planner."""

    model_config = ConfigDict(extra="forbid")

    max_tool_calls_per_turn: int = 3
    max_llm_rounds_per_turn: int = 2
    raw_sql_execution_allowed: Literal[False] = False
    code_execution_allowed: Literal[False] = False
    tools: list[AssistantToolCatalogItem]


class DashboardAssistantSnapshotSummary(BaseModel):
    """Secret-free, token-free summary stored inside DashboardSnapshot for D19 widget."""

    model_config = ConfigDict(extra="forbid")

    status: str
    can_generate: bool
    active_snapshot_id: str | None = None
    scope_summary_vi: str
    available_tools_count: int = Field(ge=0)
    recent_conversations_count: int = Field(default=0, ge=0)
    latest_conversation_title: str | None = None
    latest_verification_label_vi: str | None = None
