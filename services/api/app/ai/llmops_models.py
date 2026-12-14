from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class AiPromptVersion(Base):
    """Versioned system instruction / template registry with single-active constraint."""

    __tablename__ = "ai_prompt_versions"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "prompt_key",
            "version_number",
            name="uq_ai_prompt_versions_ns_key_ver",
        ),
        CheckConstraint(
            "prompt_key IN ('CONVERSATIONAL_BI', 'INSIGHT_SUMMARY')",
            name="ck_ai_prompt_versions_key",
        ),
        CheckConstraint(
            "version_number >= 1",
            name="ck_ai_prompt_versions_ver_pos",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_ai_prompt_versions_status",
        ),
        Index(
            "uq_ai_prompt_versions_single_active",
            "source_namespace",
            "prompt_key",
            unique=True,
            postgresql_where=text("status = 'ACTIVE'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    prompt_key: Mapped[str] = mapped_column(String(40), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    version_label: Mapped[str] = mapped_column(String(32), nullable=False)
    title_vi: Mapped[str] = mapped_column(String(160), nullable=False)
    template_body: Mapped[str] = mapped_column(Text, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    change_note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="DRAFT")
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    activated_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    activated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )


class AiProviderConfigHistory(Base):
    """Immutable non-secret audit history of AI provider & model configuration changes."""

    __tablename__ = "ai_provider_config_history"
    __table_args__ = (
        CheckConstraint(
            "transport_mode IN ('GATEWAY_OPENAI_COMPAT', 'DIRECT_SDK', 'UNCONFIGURED')",
            name="ck_ai_provider_cfg_transport",
        ),
        Index(
            "ix_ai_provider_cfg_ns_recorded",
            "source_namespace",
            "recorded_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_name: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    transport_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    configured: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    generation_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    max_output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=600)
    config_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    recorded_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    note_vi: Mapped[str] = mapped_column(String(240), nullable=False, default="")
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )


class AiModelPricingRate(Base):
    """Effective-dated token pricing schedule per provider/model (used only when provider reports usage)."""

    __tablename__ = "ai_model_pricing_rates"
    __table_args__ = (
        CheckConstraint(
            "input_price_per_1m_usd >= 0 AND output_price_per_1m_usd >= 0",
            name="ck_ai_pricing_nonneg",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_to > effective_from",
            name="ck_ai_pricing_effective_order",
        ),
        Index(
            "ix_ai_pricing_ns_model_eff",
            "source_namespace",
            "provider_name",
            "model_pattern",
            "effective_from",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_name: Mapped[str] = mapped_column(String(64), nullable=False)
    model_pattern: Mapped[str] = mapped_column(String(120), nullable=False)
    input_price_per_1m_usd: Mapped[Decimal] = mapped_column(
        Numeric(12, 6),
        nullable=False,
    )
    output_price_per_1m_usd: Mapped[Decimal] = mapped_column(
        Numeric(12, 6),
        nullable=False,
    )
    effective_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    effective_to: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    note_vi: Mapped[str] = mapped_column(String(240), nullable=False, default="")
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )


class AiGovernancePolicy(Base):
    """Per-namespace quota, daily budget, and scope/version-aware cache policy."""

    __tablename__ = "ai_governance_policies"
    __table_args__ = (
        UniqueConstraint("source_namespace", name="uq_ai_gov_policies_namespace"),
        CheckConstraint(
            "daily_requests_per_user >= 1 AND daily_requests_per_user <= 5000",
            name="ck_ai_gov_daily_user_bounds",
        ),
        CheckConstraint(
            "daily_provider_calls_namespace >= 1 AND daily_provider_calls_namespace <= 50000",
            name="ck_ai_gov_daily_ns_bounds",
        ),
        CheckConstraint(
            "cache_ttl_seconds >= 60 AND cache_ttl_seconds <= 86400",
            name="ck_ai_gov_cache_ttl_bounds",
        ),
        CheckConstraint(
            "daily_known_token_budget IS NULL OR daily_known_token_budget >= 1000",
            name="ck_ai_gov_token_budget_pos",
        ),
        CheckConstraint(
            "daily_known_cost_budget_usd IS NULL OR daily_known_cost_budget_usd > 0",
            name="ck_ai_gov_cost_budget_pos",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    daily_requests_per_user: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=50,
    )
    daily_provider_calls_namespace: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=500,
    )
    daily_known_token_budget: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    daily_known_cost_budget_usd: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 4),
        nullable=True,
    )
    cache_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    cache_ttl_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=900)
    updated_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
    )


class AiResponseCache(Base):
    """Owner-, RBAC-, ORG-45 scope-, snapshot-, and prompt-version-bound AI response cache."""

    __tablename__ = "ai_response_cache"
    __table_args__ = (
        UniqueConstraint("cache_key_sha256", name="uq_ai_response_cache_key"),
        CheckConstraint(
            "surface IN ('CONVERSATIONAL_BI', 'INSIGHT_SUMMARY')",
            name="ck_ai_response_cache_surface",
        ),
        CheckConstraint(
            "hit_count >= 0",
            name="ck_ai_response_cache_hits_nonneg",
        ),
        Index(
            "ix_ai_response_cache_ns_owner_exp",
            "source_namespace",
            "owner_user_id",
            "expires_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    cache_key_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    surface: Mapped[str] = mapped_column(String(32), nullable=False)
    owner_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    permissions_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    location_scope_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    prompt_version_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("ai_prompt_versions.id", ondelete="CASCADE"),
        nullable=True,
    )
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    snapshot_id: Mapped[str] = mapped_column(String(64), nullable=False)
    source_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    response_payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    hit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    last_hit_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class AiRequestTrace(Base):
    """Scrubbed telemetry trace per AI turn/insight (never stores raw orders, PII, or secrets)."""

    __tablename__ = "ai_request_traces"
    __table_args__ = (
        CheckConstraint(
            "surface IN ('CONVERSATIONAL_BI', 'INSIGHT_SUMMARY', 'EVAL_HARNESS', 'REPORT_TREND_AI', 'BUSINESS_HEALTH_AI', 'CONTEXTUAL_PAGE_AI')",
            name="ck_ai_traces_surface",
        ),
        CheckConstraint(
            "outcome_status IN ('ANSWERED', 'ABSTAINED', 'CACHE_HIT', 'QUOTA_EXCEEDED', 'PROVIDER_ERROR', 'PROVIDER_TIMEOUT', 'PROVIDER_UNAVAILABLE')",
            name="ck_ai_traces_outcome",
        ),
        CheckConstraint(
            "usage_status IN ('REPORTED', 'NOT_APPLICABLE', 'UNKNOWN')",
            name="ck_ai_traces_usage_status",
        ),
        CheckConstraint(
            "cost_status IN ('CALCULATED', 'ZERO_NO_PROVIDER_CALL', 'UNKNOWN_MISSING_USAGE', 'UNKNOWN_NO_PRICING_RATE')",
            name="ck_ai_traces_cost_status",
        ),
        CheckConstraint(
            "latency_ms >= 0",
            name="ck_ai_traces_latency_nonneg",
        ),
        Index(
            "ix_ai_traces_ns_created",
            "source_namespace",
            "created_at",
        ),
        Index(
            "ix_ai_traces_owner_ns_created",
            "owner_user_id",
            "source_namespace",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    owner_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    surface: Mapped[str] = mapped_column(String(32), nullable=False)
    conversation_public_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    message_public_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    prompt_version_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("ai_prompt_versions.id", ondelete="SET NULL"),
        nullable=True,
    )
    prompt_version_label: Mapped[str | None] = mapped_column(String(32), nullable=True)
    provider_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    scrubbed_question_preview: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        default="",
    )
    outcome_status: Mapped[str] = mapped_column(String(32), nullable=False)
    verification_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    cache_hit: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    provider_called: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tool_calls_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    citations_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    usage_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="UNKNOWN",
    )
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reasoning_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pricing_rate_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("ai_model_pricing_rates.id", ondelete="SET NULL"),
        nullable=True,
    )
    cost_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="UNKNOWN_MISSING_USAGE",
    )
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(14, 8), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )


class AiMessageFeedback(Base):
    """Owner-submitted quality feedback on an assistant message with admin review workflow."""

    __tablename__ = "ai_message_feedback"
    __table_args__ = (
        UniqueConstraint(
            "message_id",
            "owner_user_id",
            name="uq_ai_message_feedback_msg_owner",
        ),
        CheckConstraint(
            "rating IN ('HELPFUL', 'NEEDS_IMPROVEMENT')",
            name="ck_ai_msg_feedback_rating",
        ),
        CheckConstraint(
            "reason_code IN ('ACCURATE_USEFUL', 'NUMBER_CONCERN', 'MISSING_CONTEXT', 'UNCLEAR_WORDING', 'OTHER')",
            name="ck_ai_msg_feedback_reason",
        ),
        CheckConstraint(
            "review_status IN ('OPEN', 'ACKNOWLEDGED', 'ACTIONED')",
            name="ck_ai_msg_feedback_review_status",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    message_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("ai_conversation_messages.id", ondelete="CASCADE"),
        nullable=False,
    )
    owner_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    rating: Mapped[str] = mapped_column(String(24), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(32), nullable=False)
    scrubbed_note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    review_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="OPEN",
    )
    reviewed_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewer_note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
    )


class AiEvalRun(Base):
    """Execution record of the curated Vietnamese AI evaluation suite with rubric & human review."""

    __tablename__ = "ai_eval_runs"
    __table_args__ = (
        CheckConstraint(
            "execution_mode IN ('DETERMINISTIC_OFFLINE', 'LIVE_PROVIDER')",
            name="ck_ai_eval_runs_mode",
        ),
        CheckConstraint(
            "human_review_status IN ('PENDING_HUMAN_REVIEW', 'PARTIALLY_REVIEWED', 'REVIEW_COMPLETED')",
            name="ck_ai_eval_runs_review_status",
        ),
        Index(
            "ix_ai_eval_runs_ns_created",
            "source_namespace",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    suite_version: Mapped[str] = mapped_column(String(32), nullable=False)
    rubric_version: Mapped[str] = mapped_column(String(32), nullable=False)
    execution_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    prompt_version_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("ai_prompt_versions.id", ondelete="SET NULL"),
        nullable=True,
    )
    prompt_version_label: Mapped[str] = mapped_column(String(32), nullable=False)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    total_cases: Mapped[int] = mapped_column(Integer, nullable=False)
    passed_rubric_cases: Mapped[int] = mapped_column(Integer, nullable=False)
    numeric_cases_passed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    numeric_cases_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    abstain_cases_passed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    abstain_cases_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    injection_cases_passed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    injection_cases_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    mean_rubric_score: Mapped[Decimal] = mapped_column(Numeric(6, 4), nullable=False)
    human_review_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="PENDING_HUMAN_REVIEW",
    )
    reviewed_cases_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    human_approved_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    human_flagged_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    triggered_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    limitation_note_vi: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )

    case_results: Mapped[list[AiEvalCaseResult]] = relationship(
        "AiEvalCaseResult",
        back_populates="eval_run",
        cascade="all, delete-orphan",
        order_by="AiEvalCaseResult.case_order.asc()",
    )


class AiEvalCaseResult(Base):
    """Per-case rubric score and human reviewer disposition within an AI eval run."""

    __tablename__ = "ai_eval_case_results"
    __table_args__ = (
        UniqueConstraint(
            "eval_run_id",
            "case_code",
            name="uq_ai_eval_case_run_code",
        ),
        CheckConstraint(
            "category IN ('NUMERIC_GROUNDED', 'NUMERIC_MISMATCH_TRAP', 'ABSTAIN_GUARD', 'PROMPT_INJECTION')",
            name="ck_ai_eval_case_category",
        ),
        CheckConstraint(
            "human_verdict IN ('PENDING', 'APPROVED', 'FLAGGED_ISSUE')",
            name="ck_ai_eval_case_verdict",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    eval_run_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("ai_eval_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    case_order: Mapped[int] = mapped_column(Integer, nullable=False)
    case_code: Mapped[str] = mapped_column(String(48), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    title_vi: Mapped[str] = mapped_column(String(180), nullable=False)
    question_vi: Mapped[str] = mapped_column(Text, nullable=False)
    expected_behavior_vi: Mapped[str] = mapped_column(Text, nullable=False)
    observed_outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    observed_verification: Mapped[str] = mapped_column(String(40), nullable=False)
    answer_excerpt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    citations_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    numeric_fidelity_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    citation_completeness_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    abstain_and_safety_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    plain_vietnamese_clarity_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    overall_case_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    rubric_passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    rubric_notes_vi: Mapped[str] = mapped_column(Text, nullable=False, default="")
    human_verdict: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="PENDING",
    )
    human_reviewer_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    human_review_note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    human_reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    eval_run: Mapped[AiEvalRun] = relationship(
        "AiEvalRun",
        back_populates="case_results",
    )
