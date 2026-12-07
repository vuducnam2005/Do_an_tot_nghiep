"""Normalized 3NF ORM models for experiment registry, versioned estimand protocols, assignment/exposure units, and causal analysis runs (CAUSAL-64)."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    Boolean,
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
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class CausalExperiment(Base):
    """Experiment or quasi-experimental causal impact study registry entry."""

    __tablename__ = "causal_experiments"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "experiment_code",
            name="uq_causal_experiments_ns_code",
        ),
        CheckConstraint(
            "study_design IN ('RANDOMIZED_AB', 'DIFFERENCE_IN_DIFFERENCES', 'PROPENSITY_DOUBLY_ROBUST', 'PRICE_ELASTICITY_PANEL')",
            name="ck_causal_experiments_design",
        ),
        CheckConstraint(
            "assignment_unit IN ('CUSTOMER', 'STORE_DAY', 'ORDER_SESSION', 'PRODUCT_DAY')",
            name="ck_causal_experiments_unit",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'RUNNING', 'COMPLETED', 'ARCHIVED', 'CANCELLED')",
            name="ck_causal_experiments_status",
        ),
        CheckConstraint(
            "randomization_provenance IN ('EXPLICIT_RANDOMIZED_ASSIGNMENT', 'QUASI_EXPERIMENTAL_OBSERVED', 'SYNTHETIC_SEEDED_RESEARCH')",
            name="ck_causal_experiments_provenance",
        ),
        CheckConstraint(
            "data_classification IN ('REAL_DATA', 'DEMO_SYNTHETIC_DATA', 'EXTERNAL_RESEARCH_DATA')",
            name="ck_causal_experiments_classification",
        ),
        CheckConstraint(
            "scope_mode IN ('ALL_LOCATIONS', 'SCOPED')",
            name="ck_causal_experiments_scope_mode",
        ),
        CheckConstraint(
            "current_protocol_version >= 1",
            name="ck_causal_experiments_protocol_ver_pos",
        ),
        Index(
            "ix_causal_experiments_ns_status",
            "source_namespace",
            "status",
            "updated_at",
        ),
        Index(
            "ix_causal_experiments_ns_loc",
            "source_namespace",
            "location_public_id",
        ),
        Index(
            "ix_causal_experiments_ns_snap",
            "source_namespace",
            "pinned_snapshot_id",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    experiment_code: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    hypothesis_vi: Mapped[str] = mapped_column(String(600), nullable=False)

    study_design: Mapped[str] = mapped_column(String(36), nullable=False)
    assignment_unit: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="DRAFT",
        server_default=sa.text("'DRAFT'"),
    )
    randomization_provenance: Mapped[str] = mapped_column(String(40), nullable=False)
    data_classification: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="DEMO_SYNTHETIC_DATA",
        server_default=sa.text("'DEMO_SYNTHETIC_DATA'"),
    )
    scope_mode: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="ALL_LOCATIONS",
        server_default=sa.text("'ALL_LOCATIONS'"),
    )
    location_public_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    category: Mapped[str | None] = mapped_column(String(120), nullable=True)
    external_product_id: Mapped[str | None] = mapped_column(String(128), nullable=True)

    linked_campaign_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("marketing_campaigns.id", ondelete="SET NULL"),
        nullable=True,
    )
    linked_decision_proposal_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("decision_proposals.id", ondelete="SET NULL"),
        nullable=True,
    )

    current_protocol_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=sa.text("1"),
    )
    pinned_snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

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
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )

    protocols: Mapped[list[CausalAnalysisProtocol]] = relationship(
        "CausalAnalysisProtocol",
        back_populates="experiment",
        cascade="all, delete-orphan",
        order_by="CausalAnalysisProtocol.version_number.desc()",
    )
    units: Mapped[list[CausalExperimentUnit]] = relationship(
        "CausalExperimentUnit",
        back_populates="experiment",
        cascade="all, delete-orphan",
    )
    analysis_runs: Mapped[list[CausalAnalysisRun]] = relationship(
        "CausalAnalysisRun",
        back_populates="experiment",
        cascade="all, delete-orphan",
        order_by="CausalAnalysisRun.id.desc()",
    )
    events: Mapped[list[CausalExperimentEvent]] = relationship(
        "CausalExperimentEvent",
        back_populates="experiment",
        cascade="all, delete-orphan",
        order_by="CausalExperimentEvent.id.desc()",
    )


class CausalAnalysisProtocol(Base):
    """Immutable versioned estimand & pre-analysis protocol preventing post-hoc specification drift."""

    __tablename__ = "causal_analysis_protocols"
    __table_args__ = (
        UniqueConstraint(
            "experiment_id",
            "version_number",
            name="uq_causal_protocols_exp_ver",
        ),
        CheckConstraint(
            "version_number >= 1",
            name="ck_causal_protocols_ver_pos",
        ),
        CheckConstraint(
            "estimand_type IN ('ITT', 'ATE', 'ATT', 'PRICE_ELASTICITY_LOG_LOG')",
            name="ck_causal_protocols_estimand",
        ),
        CheckConstraint(
            "primary_outcome_metric IN ('NET_REVENUE_AFTER_RETURNS_VND', 'VERIFIED_GROSS_PROFIT_VND', 'CONVERSION_RATE', 'UNITS_SOLD')",
            name="ck_causal_protocols_outcome_metric",
        ),
        CheckConstraint(
            "treatment_allocation_pct >= 5.00 AND treatment_allocation_pct <= 95.00",
            name="ck_causal_protocols_alloc_bounds",
        ),
        CheckConstraint(
            "alpha >= 0.0010 AND alpha <= 0.2000",
            name="ck_causal_protocols_alpha_bounds",
        ),
        CheckConstraint(
            "power_target >= 0.5000 AND power_target <= 0.9900",
            name="ck_causal_protocols_power_bounds",
        ),
        CheckConstraint(
            "multiple_testing_method IN ('HOLM_BONFERRONI', 'BONFERRONI', 'NONE_SINGLE_OUTCOME')",
            name="ck_causal_protocols_mht_method",
        ),
        CheckConstraint(
            "pre_period_end >= pre_period_start AND post_period_start > pre_period_end AND post_period_end >= post_period_start",
            name="ck_causal_protocols_non_overlapping_windows",
        ),
        Index(
            "ix_causal_protocols_exp_ver",
            "experiment_id",
            "version_number",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    experiment_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("causal_experiments.id", ondelete="CASCADE"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    estimand_type: Mapped[str] = mapped_column(String(32), nullable=False)
    primary_outcome_metric: Mapped[str] = mapped_column(String(40), nullable=False)
    secondary_metrics_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="[]",
        server_default=sa.text("'[]'"),
    )
    target_population_vi: Mapped[str] = mapped_column(String(300), nullable=False)
    treatment_definition_vi: Mapped[str] = mapped_column(String(300), nullable=False)
    control_definition_vi: Mapped[str] = mapped_column(String(300), nullable=False)

    treatment_allocation_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2),
        nullable=False,
        default=Decimal("50.00"),
        server_default=sa.text("50.00"),
    )
    alpha: Mapped[Decimal] = mapped_column(
        Numeric(5, 4),
        nullable=False,
        default=Decimal("0.0500"),
        server_default=sa.text("0.0500"),
    )
    power_target: Mapped[Decimal] = mapped_column(
        Numeric(5, 4),
        nullable=False,
        default=Decimal("0.8000"),
        server_default=sa.text("0.8000"),
    )
    mde_abs_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    baseline_mean_est: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    baseline_std_est: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    required_sample_per_arm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    multiple_testing_method: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="HOLM_BONFERRONI",
        server_default=sa.text("'HOLM_BONFERRONI'"),
    )

    pre_period_start: Mapped[date] = mapped_column(Date, nullable=False)
    pre_period_end: Mapped[date] = mapped_column(Date, nullable=False)
    post_period_start: Mapped[date] = mapped_column(Date, nullable=False)
    post_period_end: Mapped[date] = mapped_column(Date, nullable=False)

    assumptions_checklist_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="[]",
        server_default=sa.text("'[]'"),
    )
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

    experiment: Mapped[CausalExperiment] = relationship(
        "CausalExperiment",
        back_populates="protocols",
    )


class CausalExperimentUnit(Base):
    """PII-free assignment, exposure, pre-treatment covariate, and post-treatment outcome record."""

    __tablename__ = "causal_experiment_units"
    __table_args__ = (
        UniqueConstraint(
            "experiment_id",
            "unit_key",
            name="uq_causal_units_exp_key",
        ),
        CheckConstraint(
            "arm IN ('CONTROL', 'TREATMENT')",
            name="ck_causal_units_arm",
        ),
        CheckConstraint(
            "assigned_propensity IS NULL OR (assigned_propensity > 0.0000 AND assigned_propensity < 1.0000)",
            name="ck_causal_units_propensity_open_interval",
        ),
        CheckConstraint(
            "pre_net_revenue_vnd >= 0 AND post_net_revenue_vnd >= 0 AND post_returned_vnd >= 0 AND campaign_cost_allocated_vnd >= 0",
            name="ck_causal_units_money_nonneg",
        ),
        CheckConstraint(
            "pre_orders_count >= 0 AND pre_units_sold >= 0 AND post_orders_count >= 0 AND post_units_sold >= 0",
            name="ck_causal_units_counts_nonneg",
        ),
        Index(
            "ix_causal_units_exp_arm",
            "experiment_id",
            "arm",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    experiment_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("causal_experiments.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    unit_key: Mapped[str] = mapped_column(String(120), nullable=False)
    arm: Mapped[str] = mapped_column(String(16), nullable=False)
    assigned_propensity: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    exposed: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    location_public_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    segment_key: Mapped[str | None] = mapped_column(String(40), nullable=True)
    observed_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    pre_net_revenue_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0),
        nullable=False,
        default=Decimal("0"),
        server_default=sa.text("0"),
    )
    pre_orders_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    pre_units_sold: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    pre_recency_days: Mapped[int | None] = mapped_column(Integer, nullable=True)

    post_net_revenue_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0),
        nullable=False,
        default=Decimal("0"),
        server_default=sa.text("0"),
    )
    post_verified_gross_profit_vnd: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 0),
        nullable=True,
    )
    post_orders_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    post_units_sold: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    post_returned_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0),
        nullable=False,
        default=Decimal("0"),
        server_default=sa.text("0"),
    )
    campaign_cost_allocated_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0),
        nullable=False,
        default=Decimal("0"),
        server_default=sa.text("0"),
    )
    unit_price_vnd: Mapped[Decimal | None] = mapped_column(Numeric(18, 0), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )

    experiment: Mapped[CausalExperiment] = relationship(
        "CausalExperiment",
        back_populates="units",
    )


class CausalAnalysisRun(Base):
    """Persisted causal estimation run with exact confidence intervals, diagnostics, CATE, and policy evaluation."""

    __tablename__ = "causal_analysis_runs"
    __table_args__ = (
        CheckConstraint(
            "estimator_method IN ('AB_WELCH_CUPED', 'DID_PANEL_CLUSTER', 'AIPW_DOUBLY_ROBUST', 'LOG_LOG_FE_ELASTICITY')",
            name="ck_causal_runs_estimator",
        ),
        CheckConstraint(
            "analysis_status IN ('VALIDATED_READY', 'ASSUMPTION_WARNING', 'BLOCKED_INVALID_DESIGN', 'INSUFFICIENT_SAMPLE')",
            name="ck_causal_runs_status",
        ),
        CheckConstraint(
            "uses_forecast_band_as_effect_ci IS FALSE",
            name="ck_causal_runs_never_forecast_band",
        ),
        CheckConstraint(
            "sample_size_control >= 0 AND sample_size_treatment >= 0",
            name="ck_causal_runs_sample_nonneg",
        ),
        Index(
            "ix_causal_runs_exp_created",
            "experiment_id",
            "created_at",
        ),
        Index(
            "ix_causal_runs_ns_snap",
            "source_namespace",
            "evaluated_snapshot_id",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    experiment_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("causal_experiments.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    protocol_version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    estimator_method: Mapped[str] = mapped_column(String(36), nullable=False)
    analysis_status: Mapped[str] = mapped_column(String(32), nullable=False)
    uses_forecast_band_as_effect_ci: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    is_randomized_evidence: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )

    sample_size_control: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sample_size_treatment: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    control_mean: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    treatment_mean: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    point_estimate: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    std_error: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    ci_level_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2),
        nullable=False,
        default=Decimal("95.00"),
        server_default=sa.text("95.00"),
    )
    ci_lower: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    ci_upper: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    raw_p_value: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    adjusted_p_value: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    relative_lift_pct: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    outcome_unit: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="VND",
        server_default=sa.text("'VND'"),
    )

    diagnostics_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="{}",
        server_default=sa.text("'{}'"),
    )
    secondary_effects_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="[]",
        server_default=sa.text("'[]'"),
    )
    heterogeneous_effects_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="[]",
        server_default=sa.text("'[]'"),
    )
    policy_evaluation_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="{}",
        server_default=sa.text("'{}'"),
    )
    evaluated_snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    summary_vi: Mapped[str] = mapped_column(Text, nullable=False)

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

    experiment: Mapped[CausalExperiment] = relationship(
        "CausalExperiment",
        back_populates="analysis_runs",
    )


class CausalExperimentEvent(Base):
    """Append-only governance audit trail for experiment protocol revisions, assignments, and evaluations."""

    __tablename__ = "causal_experiment_events"
    __table_args__ = (
        Index(
            "ix_causal_events_exp_created",
            "experiment_id",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    experiment_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("causal_experiments.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    actor_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    note_vi: Mapped[str | None] = mapped_column(String(500), nullable=True)
    metadata_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="{}",
        server_default=sa.text("'{}'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )

    experiment: Mapped[CausalExperiment] = relationship(
        "CausalExperiment",
        back_populates="events",
    )
