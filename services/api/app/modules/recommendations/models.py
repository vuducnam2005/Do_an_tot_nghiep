from __future__ import annotations

from datetime import date, datetime, timezone

from decimal import Decimal
import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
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


class DecisionAlertReview(Base):
    """Manual internal acknowledgement and review note for a decision-support alert."""

    __tablename__ = "decision_alert_reviews"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "target_key",
            name="uq_decision_alert_reviews_ns_target",
        ),
        CheckConstraint(
            "review_status IN ('ACKNOWLEDGED')",
            name="ck_decision_alert_reviews_status",
        ),
        CheckConstraint(
            "window_days IN (7, 14, 30)",
            name="ck_decision_alert_reviews_window_days",
        ),
        Index(
            "ix_decision_alert_reviews_ns_reviewed_at",
            "source_namespace",
            "reviewed_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    target_key: Mapped[str] = mapped_column(String(160), nullable=False)
    external_product_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    alert_type: Mapped[str] = mapped_column(String(64), nullable=False)
    window_days: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    as_of_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    review_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="ACKNOWLEDGED",
    )
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    reviewed_by_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class DecisionProposal(Base):
    """Governed decision proposal linking alerts, scenarios, and targets with approval workflow."""

    __tablename__ = "decision_proposals"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "proposal_code",
            name="uq_decision_proposals_ns_code",
        ),
        CheckConstraint(
            "proposal_type IN ('PRICE_ADJUSTMENT', 'ASSORTMENT_FOCUS', 'TARGET_PACING_RECOVERY', 'DATA_HYGIENE_ACTION', 'STOCK_REPLENISHMENT_ADVISORY', 'PROMOTION_CAMPAIGN_ADVISORY')",
            name="ck_decision_proposals_type",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'SUPERSEDED', 'CANCELLED')",
            name="ck_decision_proposals_status",
        ),
        CheckConstraint(
            "execution_mode IN ('MANUAL_TASK_EXECUTION', 'DRAFT_ONLY_UNSUPPORTED_DOMAIN')",
            name="ck_decision_proposals_exec_mode",
        ),
        CheckConstraint(
            "scope_mode IN ('ALL_LOCATIONS', 'SCOPED')",
            name="ck_decision_proposals_scope_mode",
        ),
        CheckConstraint(
            "current_version >= 1",
            name="ck_decision_proposals_version_pos",
        ),
        Index(
            "ix_decision_proposals_ns_status",
            "source_namespace",
            "status",
            "updated_at",
        ),
        Index(
            "ix_decision_proposals_ns_loc",
            "source_namespace",
            "location_public_id",
        ),
        Index(
            "ix_decision_proposals_ns_snap",
            "source_namespace",
            "pinned_snapshot_id",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    proposal_code: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    proposal_type: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="DRAFT",
        server_default=text("'DRAFT'"),
    )
    execution_mode: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="MANUAL_TASK_EXECUTION",
        server_default=text("'MANUAL_TASK_EXECUTION'"),
    )
    scope_mode: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="ALL_LOCATIONS",
        server_default=text("'ALL_LOCATIONS'"),
    )
    location_public_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    category: Mapped[str | None] = mapped_column(String(120), nullable=True)
    external_product_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source_alert_target_key: Mapped[str | None] = mapped_column(String(160), nullable=True)
    linked_scenario_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("what_if_scenarios.id", ondelete="SET NULL"),
        nullable=True,
    )
    linked_scenario_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    linked_target_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("business_targets.id", ondelete="SET NULL"),
        nullable=True,
    )
    linked_task_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("alert_operational_tasks.id", ondelete="SET NULL"),
        nullable=True,
    )
    current_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )
    pinned_snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pinned_source_fingerprint: Mapped[str | None] = mapped_column(String(128), nullable=True)
    proposer_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    assignee_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    decided_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    approval_idempotency_key: Mapped[str | None] = mapped_column(String(96), nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    action_executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    action_executed_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )

    versions: Mapped[list[DecisionProposalVersion]] = relationship(
        "DecisionProposalVersion",
        back_populates="proposal",
        cascade="all, delete-orphan",
        order_by="DecisionProposalVersion.version_number.desc()",
    )
    audit_events: Mapped[list[DecisionAuditEvent]] = relationship(
        "DecisionAuditEvent",
        back_populates="proposal",
        cascade="all, delete-orphan",
        order_by="DecisionAuditEvent.id.desc()",
    )
    outcome_evaluation: Mapped[DecisionOutcomeEvaluation | None] = relationship(
        "DecisionOutcomeEvaluation",
        back_populates="proposal",
        cascade="all, delete-orphan",
        uselist=False,
    )


class DecisionProposalVersion(Base):
    """Immutable snapshot-pinned version of a decision proposal's evidence, rank, and action plan."""

    __tablename__ = "decision_proposal_versions"
    __table_args__ = (
        UniqueConstraint(
            "proposal_id",
            "version_number",
            name="uq_decision_proposal_version_num",
        ),
        CheckConstraint(
            "version_number >= 1",
            name="ck_decision_proposal_versions_num_pos",
        ),
        Index(
            "ix_decision_proposal_versions_proposal",
            "proposal_id",
            "version_number",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    proposal_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("decision_proposals.id", ondelete="CASCADE"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    scope_filters_json: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_bundle_json: Mapped[str] = mapped_column(Text, nullable=False)
    ranking_score_json: Mapped[str] = mapped_column(Text, nullable=False)
    action_plan_json: Mapped[str] = mapped_column(Text, nullable=False)
    pinned_snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pinned_source_fingerprint: Mapped[str | None] = mapped_column(String(128), nullable=True)
    change_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )

    proposal: Mapped[DecisionProposal] = relationship(
        "DecisionProposal",
        back_populates="versions",
    )


class DecisionAuditEvent(Base):
    """Append-only governance audit trail for proposal revisions, decisions, and outcomes."""

    __tablename__ = "decision_audit_events"
    __table_args__ = (
        Index(
            "ix_decision_audit_events_proposal",
            "proposal_id",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    proposal_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("decision_proposals.id", ondelete="CASCADE"),
        nullable=False,
    )
    proposal_version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    actor_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(96), nullable=True)
    previous_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    new_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    metadata_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="{}",
        server_default=text("'{}'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )

    proposal: Mapped[DecisionProposal] = relationship(
        "DecisionProposal",
        back_populates="audit_events",
    )


class DecisionOutcomeEvaluation(Base):
    """Post-approval before-after observational outcome and execution adherence ledger."""

    __tablename__ = "decision_outcome_evaluations"
    __table_args__ = (
        UniqueConstraint(
            "proposal_id",
            name="uq_decision_outcome_evaluations_proposal",
        ),
        CheckConstraint(
            "execution_status IN ('NOT_STARTED', 'PARTIALLY_EXECUTED', 'EXECUTED_AS_PLANNED', 'DEVIATED', 'CANCELLED')",
            name="ck_decision_outcome_exec_status",
        ),
        CheckConstraint(
            "adherence_pct >= 0 AND adherence_pct <= 100",
            name="ck_decision_outcome_adherence_bounds",
        ),
        CheckConstraint(
            "window_days IN (7, 14, 30)",
            name="ck_decision_outcome_window_days",
        ),
        CheckConstraint(
            "baseline_end_date >= baseline_start_date AND outcome_start_date > baseline_end_date AND outcome_end_date >= outcome_start_date",
            name="ck_decision_outcome_non_overlapping_windows",
        ),
        CheckConstraint(
            "evaluation_status IN ('AWAITING_OUTCOME_WINDOW', 'PARTIAL_WINDOW_OBSERVED', 'OBSERVATIONAL_READY', 'INSUFFICIENT_EVIDENCE')",
            name="ck_decision_outcome_eval_status",
        ),
        CheckConstraint(
            "attribution_type = 'OBSERVATIONAL_BEFORE_AFTER_ONLY'",
            name="ck_decision_outcome_non_causal",
        ),
        CheckConstraint(
            "outcome_verdict IN ('POSITIVE_OBSERVED', 'NEUTRAL_OR_MIXED', 'NEGATIVE_OBSERVED', 'PENDING_OBSERVATION', 'INCONCLUSIVE')",
            name="ck_decision_outcome_verdict",
        ),
        Index(
            "ix_decision_outcome_ns_snap",
            "source_namespace",
            "evaluated_snapshot_id",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    proposal_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("decision_proposals.id", ondelete="CASCADE"),
        nullable=False,
    )
    proposal_version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    execution_status: Mapped[str] = mapped_column(String(32), nullable=False)
    adherence_pct: Mapped[Decimal] = mapped_column(
        Numeric(6, 2),
        nullable=False,
        default=Decimal("0.00"),
    )
    window_days: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    baseline_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    baseline_end_date: Mapped[date] = mapped_column(Date, nullable=False)
    outcome_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    outcome_end_date: Mapped[date] = mapped_column(Date, nullable=False)
    evaluation_status: Mapped[str] = mapped_column(String(32), nullable=False)
    evaluated_snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    metrics_before_json: Mapped[str] = mapped_column(Text, nullable=False)
    metrics_after_json: Mapped[str] = mapped_column(Text, nullable=False)
    delta_summary_json: Mapped[str] = mapped_column(Text, nullable=False)
    attribution_type: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="OBSERVATIONAL_BEFORE_AFTER_ONLY",
        server_default=text("'OBSERVATIONAL_BEFORE_AFTER_ONLY'"),
    )
    causal_design_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="DEFERRED_TO_CAUSAL_64",
        server_default=text("'DEFERRED_TO_CAUSAL_64'"),
    )
    confounders_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="[]",
        server_default=text("'[]'"),
    )
    outcome_verdict: Mapped[str] = mapped_column(String(32), nullable=False)
    feedback_summary: Mapped[str | None] = mapped_column(String(800), nullable=True)
    lessons_learned: Mapped[str | None] = mapped_column(String(800), nullable=True)
    evaluated_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )

    proposal: Mapped[DecisionProposal] = relationship(
        "DecisionProposal",
        back_populates="outcome_evaluation",
    )
