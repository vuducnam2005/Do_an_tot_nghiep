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
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class AiAgentRun(Base):
    """Owner-isolated bounded multi-step in-product workflow run with budget, timeout, and cancel controls."""

    __tablename__ = "ai_agent_runs"
    __table_args__ = (
        CheckConstraint(
            "workflow_preset IN ('COMPREHENSIVE_DIAGNOSIS', 'FORECAST_AND_DRIFT_AUDIT', 'QUALITY_AND_REPORT_PACK', 'CUSTOM_BOUNDED_GOAL')",
            name="ck_ai_agent_runs_preset",
        ),
        CheckConstraint(
            "status IN ('RUNNING', 'AWAITING_APPROVAL', 'COMPLETED', 'CANCELLED', 'TIMED_OUT', 'BUDGET_EXCEEDED', 'FAILED', 'ABSTAINED')",
            name="ck_ai_agent_runs_status",
        ),
        CheckConstraint(
            "max_steps >= 1 AND max_steps <= 6 AND used_steps >= 0 AND max_tool_calls >= 1 AND max_tool_calls <= 6 AND used_tool_calls >= 0",
            name="ck_ai_agent_runs_budgets",
        ),
        CheckConstraint(
            "timeout_seconds >= 1 AND timeout_seconds <= 60 AND max_provider_calls >= 0 AND max_provider_calls <= 2 AND used_provider_calls >= 0",
            name="ck_ai_agent_runs_limits",
        ),
        Index(
            "ix_ai_agent_runs_owner_ns_created",
            "owner_user_id",
            "source_namespace",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    owner_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    conversation_public_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    workflow_preset: Mapped[str] = mapped_column(String(40), nullable=False)
    title_vi: Mapped[str] = mapped_column(String(200), nullable=False)
    goal_text: Mapped[str] = mapped_column(Text, nullable=False)
    scope_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    scope_summary_vi: Mapped[str] = mapped_column(Text, nullable=False, default="")
    pinned_snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="RUNNING")
    cancel_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancel_reason_vi: Mapped[str | None] = mapped_column(String(300), nullable=True)
    max_steps: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    used_steps: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_tool_calls: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    used_tool_calls: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=25)
    max_provider_calls: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    used_provider_calls: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    final_summary_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    verification_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="NOT_APPLICABLE"
    )
    citations_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    document_citations_json: Mapped[str] = mapped_column(
        Text, nullable=False, default="[]"
    )
    numeric_verification_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    usage_status: Mapped[str] = mapped_column(String(24), nullable=False, default="NOT_APPLICABLE")
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cost_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="ZERO_NO_PROVIDER_CALL"
    )
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(14, 8), nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    steps: Mapped[list[AiAgentRunStep]] = relationship(
        "AiAgentRunStep",
        back_populates="run",
        cascade="all, delete-orphan",
        order_by="AiAgentRunStep.step_order.asc()",
    )
    proposals: Mapped[list[AiAgentActionProposal]] = relationship(
        "AiAgentActionProposal",
        back_populates="run",
        cascade="all, delete-orphan",
        order_by="AiAgentActionProposal.id.asc()",
    )


class AiAgentRunStep(Base):
    """Audited step & acyclic typed handoff record inside a bounded product agent run."""

    __tablename__ = "ai_agent_run_steps"
    __table_args__ = (
        UniqueConstraint("run_id", "step_order", name="uq_ai_agent_steps_run_order"),
        CheckConstraint(
            "step_order >= 1 AND facts_emitted_count >= 0 AND latency_ms >= 0",
            name="ck_ai_agent_steps_nonneg",
        ),
        CheckConstraint(
            "specialist_role IN ('PLANNER_COORDINATOR', 'ANALYTICS_AGENT', 'FORECAST_MONITORING_AGENT', 'DATA_QUALITY_AGENT', 'KNOWLEDGE_RAG_AGENT', 'REPORT_ACTION_AGENT')",
            name="ck_ai_agent_steps_role",
        ),
        CheckConstraint(
            "step_type IN ('PLAN', 'READ_TOOL', 'HANDOFF', 'SYNTHESIS_VERIFY', 'ACTION_PROPOSAL')",
            name="ck_ai_agent_steps_type",
        ),
        CheckConstraint(
            "status IN ('SUCCEEDED', 'SKIPPED', 'ACCESS_DENIED', 'CANCELLED', 'TIMED_OUT', 'BUDGET_EXCEEDED', 'FAILED')",
            name="ck_ai_agent_steps_status",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    run_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("ai_agent_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    step_order: Mapped[int] = mapped_column(Integer, nullable=False)
    specialist_role: Mapped[str] = mapped_column(String(40), nullable=False)
    step_type: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    tool_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    input_summary_vi: Mapped[str] = mapped_column(String(320), nullable=False, default="")
    output_summary_vi: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    handoff_from_role: Mapped[str | None] = mapped_column(String(40), nullable=True)
    handoff_to_role: Mapped[str | None] = mapped_column(String(40), nullable=True)
    handoff_payload_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    facts_emitted_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    run: Mapped[AiAgentRun] = relationship("AiAgentRun", back_populates="steps")


class AiAgentActionProposal(Base):
    """Action preview awaiting explicit human approval before writing operational records."""

    __tablename__ = "ai_agent_action_proposals"
    __table_args__ = (
        UniqueConstraint("run_id", "idempotency_key", name="uq_ai_agent_action_run_idem"),
        CheckConstraint(
            "action_type IN ('CREATE_OPERATIONAL_TASK', 'SAVE_REPORT_TEMPLATE', 'UNSUPPORTED_FUTURE_DOMAIN')",
            name="ck_ai_agent_action_type",
        ),
        CheckConstraint(
            "status IN ('PENDING_APPROVAL', 'APPROVED_EXECUTED', 'REJECTED', 'EXPIRED_OR_CANCELLED', 'BLOCKED_UNSUPPORTED')",
            name="ck_ai_agent_action_status",
        ),
        Index(
            "ix_ai_agent_actions_ns_owner_status",
            "source_namespace",
            "owner_user_id",
            "status",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    run_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("ai_agent_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    owner_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    action_type: Mapped[str] = mapped_column(String(36), nullable=False)
    target_module: Mapped[str] = mapped_column(String(36), nullable=False)
    status: Mapped[str] = mapped_column(String(28), nullable=False, default="PENDING_APPROVAL")
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    required_permission: Mapped[str] = mapped_column(String(64), nullable=False)
    location_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    pinned_snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    title_vi: Mapped[str] = mapped_column(String(200), nullable=False)
    preview_summary_vi: Mapped[str] = mapped_column(Text, nullable=False)
    action_payload_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    blocked_reason_vi: Mapped[str | None] = mapped_column(Text, nullable=True)
    executed_resource_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    executed_resource_id: Mapped[str | None] = mapped_column(String(48), nullable=True)
    executed_deep_link: Mapped[str | None] = mapped_column(String(160), nullable=True)
    decided_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    decision_note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    run: Mapped[AiAgentRun] = relationship("AiAgentRun", back_populates="proposals")
