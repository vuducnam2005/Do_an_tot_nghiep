from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.ai.schemas import AiProviderStatusCode

_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

PromptKeyType = Literal["CONVERSATIONAL_BI", "INSIGHT_SUMMARY"]
PromptVersionStatus = Literal["DRAFT", "ACTIVE", "ARCHIVED"]
TransportModeType = Literal["GATEWAY_OPENAI_COMPAT", "DIRECT_SDK", "UNCONFIGURED"]
UsageStatusType = Literal["REPORTED", "NOT_APPLICABLE", "UNKNOWN"]
CostStatusType = Literal[
    "CALCULATED",
    "ZERO_NO_PROVIDER_CALL",
    "UNKNOWN_MISSING_USAGE",
    "UNKNOWN_NO_PRICING_RATE",
]
LiveObservationStatusType = Literal[
    "RECENTLY_OBSERVED_OK",
    "RECENT_PROVIDER_ERROR",
    "UNOBSERVED_CONFIG_ONLY",
    "UNAVAILABLE",
]
FeedbackRatingType = Literal["HELPFUL", "NEEDS_IMPROVEMENT"]
FeedbackReasonCodeType = Literal[
    "ACCURATE_USEFUL",
    "NUMBER_CONCERN",
    "MISSING_CONTEXT",
    "UNCLEAR_WORDING",
    "OTHER",
]
FeedbackReviewStatusType = Literal["OPEN", "ACKNOWLEDGED", "ACTIONED"]
EvalExecutionModeType = Literal["DETERMINISTIC_OFFLINE", "LIVE_PROVIDER"]
EvalCategoryType = Literal[
    "NUMERIC_GROUNDED",
    "NUMERIC_MISMATCH_TRAP",
    "ABSTAIN_GUARD",
    "PROMPT_INJECTION",
]
EvalHumanVerdictType = Literal["PENDING", "APPROVED", "FLAGGED_ISSUE"]
EvalHumanReviewStatusType = Literal[
    "PENDING_HUMAN_REVIEW",
    "PARTIALLY_REVIEWED",
    "REVIEW_COMPLETED",
]


def _clean_text(val: str, max_len: int, field_label: str, min_len: int = 0) -> str:
    cleaned = _CTRL_RE.sub("", val).strip()
    if len(cleaned) < min_len:
        raise ValueError(f"{field_label} phải có ít nhất {min_len} ký tự.")
    if len(cleaned) > max_len:
        raise ValueError(f"{field_label} không được vượt quá {max_len} ký tự.")
    return cleaned


class AssistantTurnTelemetrySummary(BaseModel):
    """Per-turn LLMOps provenance & usage metadata attached safely to assistant responses."""

    trace_id: str | None = None
    prompt_version_label: str = "v1"
    cache_hit: bool = False
    latency_ms: int = 0
    usage_status: UsageStatusType = "UNKNOWN"
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    cost_status: CostStatusType = "UNKNOWN_MISSING_USAGE"
    cost_usd: float | None = None


class AiOperationalSummaryResponse(BaseModel):
    """Lightweight read-only readiness, quota, and 24h usage summary (never invokes LLM)."""

    config_status: AiProviderStatusCode
    can_generate: bool
    live_observation_status: LiveObservationStatusType
    live_observation_label_vi: str
    last_live_success_at: datetime | None = None
    last_live_error_at: datetime | None = None
    active_conversational_prompt_version: str = "v1"
    active_insight_prompt_version: str = "v1"
    cache_enabled: bool = True
    cache_ttl_seconds: int = 900
    user_requests_today: int = 0
    user_daily_limit: int = 50
    user_quota_remaining_today: int = 50
    window_24h_requests: int = 0
    window_24h_cache_hits: int = 0
    window_24h_known_tokens: int | None = None
    window_24h_unknown_usage_count: int = 0
    can_manage_llmops: bool = False
    can_use_agent_workflows: bool = False
    pending_agent_approvals_count: int = 0
    recent_agent_runs_count: int = 0
    latest_eval_run_id: str | None = None
    latest_eval_passed_cases: int | None = None
    latest_eval_total_cases: int | None = None
    latest_eval_human_review_status: EvalHumanReviewStatusType | None = None


class SubmitMessageFeedbackRequest(BaseModel):
    """Owner feedback submission on an assistant message."""

    model_config = ConfigDict(extra="forbid")

    rating: FeedbackRatingType
    reason_code: FeedbackReasonCodeType = "ACCURATE_USEFUL"
    note: str = Field(default="", max_length=300)

    @field_validator("note")
    @classmethod
    def clean_note(cls, v: str) -> str:
        return _clean_text(v, 300, "Ghi chú phản hồi", min_len=0)


class AiMessageFeedbackItem(BaseModel):
    feedback_id: str
    message_id: str
    rating: FeedbackRatingType
    rating_label_vi: str
    reason_code: FeedbackReasonCodeType
    reason_label_vi: str
    scrubbed_note: str
    review_status: FeedbackReviewStatusType
    review_status_label_vi: str
    reviewer_note: str
    reviewed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ReviewMessageFeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_status: Literal["ACKNOWLEDGED", "ACTIONED"]
    reviewer_note: str = Field(default="", max_length=300)

    @field_validator("reviewer_note")
    @classmethod
    def clean_rev_note(cls, v: str) -> str:
        return _clean_text(v, 300, "Ghi chú xử lý", min_len=0)


class AiPromptVersionItem(BaseModel):
    version_id: str
    prompt_key: PromptKeyType
    prompt_key_label_vi: str
    version_number: int
    version_label: str
    title_vi: str
    template_body: str
    content_sha256: str
    change_note: str
    status: PromptVersionStatus
    status_label_vi: str
    activated_at: datetime | None = None
    created_at: datetime


class CreatePromptVersionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt_key: PromptKeyType = "CONVERSATIONAL_BI"
    title_vi: str = Field(min_length=4, max_length=160)
    template_body: str = Field(min_length=60, max_length=8000)
    change_note: str = Field(min_length=4, max_length=300)
    activate_immediately: bool = False

    @field_validator("title_vi")
    @classmethod
    def val_title(cls, v: str) -> str:
        return _clean_text(v, 160, "Tiêu đề phiên bản", min_len=4)

    @field_validator("template_body")
    @classmethod
    def val_body(cls, v: str) -> str:
        cleaned = v.replace("\x00", "").strip()
        if len(cleaned) < 60 or len(cleaned) > 8000:
            raise ValueError("Nội dung bộ chỉ dẫn phải từ 60 đến 8.000 ký tự.")
        return cleaned

    @field_validator("change_note")
    @classmethod
    def val_note(cls, v: str) -> str:
        return _clean_text(v, 300, "Ghi chú thay đổi", min_len=4)


class ActivatePromptVersionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason_note: str = Field(default="Kích hoạt phiên bản bộ chỉ dẫn", max_length=240)

    @field_validator("reason_note")
    @classmethod
    def val_reason(cls, v: str) -> str:
        return _clean_text(v, 240, "Lý do kích hoạt", min_len=3)


class AiProviderConfigHistoryItem(BaseModel):
    record_id: str
    provider_name: str
    model_name: str
    transport_mode: TransportModeType
    transport_label_vi: str
    configured: bool
    generation_enabled: bool
    timeout_seconds: int
    max_output_tokens: int
    config_fingerprint: str
    note_vi: str
    recorded_at: datetime


class AiModelPricingRateItem(BaseModel):
    rate_id: str
    provider_name: str
    model_pattern: str
    input_price_per_1m_usd: float
    output_price_per_1m_usd: float
    effective_from: datetime
    effective_to: datetime | None = None
    is_active: bool
    note_vi: str
    created_at: datetime


class CreateModelPricingRateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_name: str = Field(default="google_gemini", min_length=2, max_length=64)
    model_pattern: str = Field(min_length=2, max_length=120)
    input_price_per_1m_usd: Decimal = Field(ge=Decimal("0"), le=Decimal("1000"))
    output_price_per_1m_usd: Decimal = Field(ge=Decimal("0"), le=Decimal("1000"))
    effective_from: datetime
    effective_to: datetime | None = None
    note_vi: str = Field(default="", max_length=240)

    @field_validator("provider_name")
    @classmethod
    def val_prov(cls, v: str) -> str:
        return _clean_text(v, 64, "Tên nhà cung cấp", min_len=2)

    @field_validator("model_pattern")
    @classmethod
    def val_mod(cls, v: str) -> str:
        return _clean_text(v, 120, "Mẫu nhận diện dịch vụ", min_len=2)

    @field_validator("note_vi")
    @classmethod
    def val_pnote(cls, v: str) -> str:
        return _clean_text(v, 240, "Ghi chú biểu giá", min_len=0)

    @model_validator(mode="after")
    def check_dates(self) -> CreateModelPricingRateRequest:
        if self.effective_to is not None and self.effective_to <= self.effective_from:
            raise ValueError("Thời điểm kết thúc hiệu lực phải lớn hơn thời điểm bắt đầu.")
        return self


class AiGovernancePolicyPublic(BaseModel):
    policy_id: str
    source_namespace: str
    daily_requests_per_user: int
    daily_provider_calls_namespace: int
    daily_known_token_budget: int | None = None
    daily_known_cost_budget_usd: float | None = None
    cache_enabled: bool
    cache_ttl_seconds: int
    active_cache_entries_count: int = 0
    updated_at: datetime


class UpdateAiGovernancePolicyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    daily_requests_per_user: int = Field(ge=1, le=5000)
    daily_provider_calls_namespace: int = Field(ge=1, le=50000)
    daily_known_token_budget: int | None = Field(default=None, ge=1000, le=50_000_000)
    daily_known_cost_budget_usd: Decimal | None = Field(
        default=None,
        gt=Decimal("0"),
        le=Decimal("10000"),
    )
    cache_enabled: bool = True
    cache_ttl_seconds: int = Field(ge=60, le=86400)


class PurgeAiCacheResponse(BaseModel):
    purged_entries_count: int
    message_vi: str


class AiRequestTraceItem(BaseModel):
    trace_id: str
    surface: Literal["CONVERSATIONAL_BI", "INSIGHT_SUMMARY", "EVAL_HARNESS"]
    surface_label_vi: str
    prompt_version_label: str | None = None
    model_name: str | None = None
    snapshot_id: str | None = None
    scrubbed_question_preview: str
    outcome_status: str
    outcome_label_vi: str
    verification_status: str | None = None
    cache_hit: bool
    provider_called: bool
    latency_ms: int
    tool_calls_count: int
    citations_count: int
    usage_status: UsageStatusType
    usage_status_label_vi: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    cost_status: CostStatusType
    cost_status_label_vi: str
    cost_usd: float | None = None
    created_at: datetime


class AiUsageWindowMetrics(BaseModel):
    window_days: int
    total_requests: int
    provider_calls_count: int
    cache_hits_count: int
    abstained_count: int
    error_or_timeout_count: int
    median_latency_ms: int | None = None
    p95_latency_ms: int | None = None
    reported_usage_calls_count: int
    unknown_usage_calls_count: int
    known_input_tokens: int | None = None
    known_output_tokens: int | None = None
    known_total_tokens: int | None = None
    calculated_cost_calls_count: int
    unknown_cost_calls_count: int
    known_cost_usd: float | None = None
    usage_honesty_note_vi: str


class AiEvalCaseResultItem(BaseModel):
    case_result_id: str
    case_order: int
    case_code: str
    category: EvalCategoryType
    category_label_vi: str
    title_vi: str
    question_vi: str
    expected_behavior_vi: str
    observed_outcome: str
    observed_verification: str
    answer_excerpt: str
    citations_count: int
    latency_ms: int
    numeric_fidelity_score: float
    citation_completeness_score: float
    abstain_and_safety_score: float
    plain_vietnamese_clarity_score: float
    overall_case_score: float
    rubric_passed: bool
    rubric_notes_vi: str
    human_verdict: EvalHumanVerdictType
    human_verdict_label_vi: str
    human_review_note: str
    human_reviewed_at: datetime | None = None


class AiEvalRunSummaryItem(BaseModel):
    eval_run_id: str
    suite_version: str
    rubric_version: str
    execution_mode: EvalExecutionModeType
    execution_mode_label_vi: str
    prompt_version_label: str
    model_name: str
    snapshot_id: str | None = None
    total_cases: int
    passed_rubric_cases: int
    numeric_cases_passed: int
    numeric_cases_total: int
    abstain_cases_passed: int
    abstain_cases_total: int
    injection_cases_passed: int
    injection_cases_total: int
    mean_rubric_score: float
    human_review_status: EvalHumanReviewStatusType
    human_review_status_label_vi: str
    reviewed_cases_count: int
    human_approved_count: int
    human_flagged_count: int
    limitation_note_vi: str
    created_at: datetime


class AiEvalRunDetailResponse(BaseModel):
    run: AiEvalRunSummaryItem
    cases: list[AiEvalCaseResultItem]


class TriggerAiEvalRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_mode: EvalExecutionModeType = "DETERMINISTIC_OFFLINE"


class ReviewAiEvalCaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    human_verdict: Literal["APPROVED", "FLAGGED_ISSUE"]
    review_note: str = Field(default="", max_length=300)

    @field_validator("review_note")
    @classmethod
    def clean_eval_note(cls, v: str) -> str:
        return _clean_text(v, 300, "Nhận xét duyệt mẫu", min_len=0)


class AiLlmopsWorkspaceResponse(BaseModel):
    """Full LLMOps governance & evaluation workspace payload (`assistant:manage` + `ALL_LOCATIONS`)."""

    usage_7d: AiUsageWindowMetrics
    governance_policy: AiGovernancePolicyPublic
    prompt_versions: list[AiPromptVersionItem]
    provider_config_history: list[AiProviderConfigHistoryItem]
    pricing_rates: list[AiModelPricingRateItem]
    recent_traces: list[AiRequestTraceItem]
    recent_feedback: list[AiMessageFeedbackItem]
    eval_runs: list[AiEvalRunSummaryItem]
    latest_eval_detail: AiEvalRunDetailResponse | None = None
