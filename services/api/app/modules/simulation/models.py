"""Normalized 3NF ORM models for Monte Carlo risk simulations, cost-aware MILP optimizations,
risk-adjusted comparisons, and closed-loop DecisionProposal linkage (SIMULATION-66).
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import sqlalchemy as sa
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


class SimulationStudy(Base):
    """Saved Monte Carlo scenario risk study or cost-aware MILP optimization study."""

    __tablename__ = "simulation_studies"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "study_code",
            name="uq_simulation_studies_ns_code",
        ),
        Index(
            "uq_simulation_studies_ns_prop_idem",
            "source_namespace",
            "proposal_idempotency_key",
            unique=True,
            postgresql_where=sa.text("proposal_idempotency_key IS NOT NULL"),
        ),
        CheckConstraint(
            "study_kind IN ('MONTE_CARLO_SCENARIO', 'STOCK_BUDGET_OPTIMIZATION')",
            name="ck_sim_studies_kind",
        ),
        CheckConstraint(
            "objective_metric IN ('REVENUE_VND', 'GROSS_PROFIT_VND', 'NET_CASH_BENEFIT_VND', 'FILL_RATE_PCT')",
            name="ck_sim_studies_objective",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'ARCHIVED')",
            name="ck_sim_studies_status",
        ),
        CheckConstraint(
            "share_mode IN ('PRIVATE', 'ROLES', 'USERS')",
            name="ck_sim_studies_share_mode",
        ),
        CheckConstraint(
            "scope_mode IN ('ALL_LOCATIONS', 'SCOPED')",
            name="ck_sim_studies_scope_mode",
        ),
        CheckConstraint(
            "feasibility_status IN ('FEASIBLE', 'INFEASIBLE_EMPTY_SET', 'EMPTY_ELIGIBLE_CANDIDATES')",
            name="ck_sim_studies_feasibility",
        ),
        CheckConstraint(
            "cost_provenance_status IN ('NOT_REQUIRED_REVENUE_ONLY', 'VERIFIED_SYSTEM_COST', 'MIXED_DECLARED_ASSUMPTION', 'USER_DECLARED_ASSUMPTION', 'MISSING_UNVERIFIED_COST')",
            name="ck_sim_studies_cost_prov",
        ),
        CheckConstraint(
            "execution_mode IN ('PROPOSAL_ONLY_NO_AUTO_EXECUTION')",
            name="ck_sim_studies_exec_mode",
        ),
        CheckConstraint(
            "auto_execution_enabled IS FALSE",
            name="ck_sim_studies_never_auto_exec",
        ),
        CheckConstraint(
            "random_seed >= 1 AND random_seed <= 2147483647",
            name="ck_sim_studies_seed_bounds",
        ),
        CheckConstraint(
            "num_trials >= 200 AND num_trials <= 10000",
            name="ck_sim_studies_trials_bounds",
        ),
        CheckConstraint(
            "current_version >= 1",
            name="ck_sim_studies_ver_pos",
        ),
        Index(
            "ix_sim_studies_ns_status_updated",
            "source_namespace",
            "status",
            "updated_at",
        ),
        Index(
            "ix_sim_studies_ns_snap",
            "source_namespace",
            "pinned_snapshot_id",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    study_code: Mapped[str] = mapped_column(String(48), nullable=False)
    owner_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)

    study_kind: Mapped[str] = mapped_column(String(36), nullable=False)
    objective_metric: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="ACTIVE",
        server_default=sa.text("'ACTIVE'"),
    )
    share_mode: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="PRIVATE",
        server_default=sa.text("'PRIVATE'"),
    )
    shared_roles_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="[]",
        server_default=sa.text("'[]'"),
    )
    shared_user_ids_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="[]",
        server_default=sa.text("'[]'"),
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

    pinned_snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pinned_gold_run_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pinned_source_fingerprint: Mapped[str | None] = mapped_column(String(128), nullable=True)
    data_classification: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="DEMO_SYNTHETIC_DATA",
        server_default=sa.text("'DEMO_SYNTHETIC_DATA'"),
    )

    random_seed: Mapped[int] = mapped_column(Integer, nullable=False, default=42)
    num_trials: Mapped[int] = mapped_column(Integer, nullable=False, default=2000)
    feasibility_status: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
        default="FEASIBLE",
        server_default=sa.text("'FEASIBLE'"),
    )
    cost_provenance_status: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
        default="NOT_REQUIRED_REVENUE_ONLY",
        server_default=sa.text("'NOT_REQUIRED_REVENUE_ONLY'"),
    )
    execution_mode: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="PROPOSAL_ONLY_NO_AUTO_EXECUTION",
        server_default=sa.text("'PROPOSAL_ONLY_NO_AUTO_EXECUTION'"),
    )
    auto_execution_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    is_pinned_to_overview: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    current_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=sa.text("1"),
    )

    linked_scenario_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("what_if_scenarios.id", ondelete="SET NULL"),
        nullable=True,
    )
    linked_causal_experiment_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("causal_experiments.id", ondelete="SET NULL"),
        nullable=True,
    )
    linked_decision_proposal_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("decision_proposals.id", ondelete="SET NULL"),
        nullable=True,
    )
    proposal_idempotency_key: Mapped[str | None] = mapped_column(String(80), nullable=True)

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

    versions: Mapped[list[SimulationStudyVersion]] = relationship(
        "SimulationStudyVersion",
        back_populates="study",
        cascade="all, delete-orphan",
        order_by="SimulationStudyVersion.version_number.desc()",
    )
    events: Mapped[list[SimulationAuditEvent]] = relationship(
        "SimulationAuditEvent",
        back_populates="study",
        cascade="all, delete-orphan",
        order_by="SimulationAuditEvent.id.desc()",
    )


class SimulationStudyVersion(Base):
    """Immutable snapshot of assumptions, separated actual baseline, simulated risk metrics, and benchmarks."""

    __tablename__ = "simulation_study_versions"
    __table_args__ = (
        UniqueConstraint(
            "study_id",
            "version_number",
            name="uq_sim_study_versions_num",
        ),
        CheckConstraint(
            "version_number >= 1",
            name="ck_sim_study_versions_num_pos",
        ),
        CheckConstraint(
            "budget_cap_vnd IS NULL OR budget_cap_vnd >= 0",
            name="ck_sim_study_ver_budget_nonneg",
        ),
        CheckConstraint(
            "allocated_budget_vnd >= 0",
            name="ck_sim_study_ver_alloc_nonneg",
        ),
        CheckConstraint(
            "budget_cap_vnd IS NULL OR allocated_budget_vnd <= budget_cap_vnd",
            name="ck_sim_study_ver_no_budget_exceed",
        ),
        CheckConstraint(
            "downside_prob_pct >= 0 AND downside_prob_pct <= 100",
            name="ck_sim_study_ver_downside_bounds",
        ),
        Index(
            "ix_sim_study_versions_study_ver",
            "study_id",
            "version_number",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    study_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("simulation_studies.id", ondelete="CASCADE"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    pinned_snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    random_seed: Mapped[int] = mapped_column(Integer, nullable=False)
    num_trials: Mapped[int] = mapped_column(Integer, nullable=False)

    scope_filters_json: Mapped[str] = mapped_column(Text, nullable=False)
    assumptions_json: Mapped[str] = mapped_column(Text, nullable=False)
    baseline_actuals_json: Mapped[str] = mapped_column(Text, nullable=False)
    simulated_summary_json: Mapped[str] = mapped_column(Text, nullable=False)
    histogram_and_tornado_json: Mapped[str] = mapped_column(Text, nullable=False)
    constraint_verification_json: Mapped[str] = mapped_column(Text, nullable=False)
    policy_benchmarks_json: Mapped[str] = mapped_column(Text, nullable=False)
    ai_explanation_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    expected_outcome_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    p05_var95_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    p50_median_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    p95_best_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    cvar95_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    downside_prob_pct: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    risk_adjusted_score_balanced: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)

    budget_cap_vnd: Mapped[Decimal | None] = mapped_column(Numeric(18, 0), nullable=True)
    allocated_budget_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0),
        nullable=False,
        default=Decimal("0"),
        server_default=sa.text("0"),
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

    study: Mapped[SimulationStudy] = relationship(
        "SimulationStudy",
        back_populates="versions",
    )
    allocation_lines: Mapped[list[SimulationAllocationLine]] = relationship(
        "SimulationAllocationLine",
        back_populates="version",
        cascade="all, delete-orphan",
        order_by="SimulationAllocationLine.line_order.asc()",
    )


class SimulationAllocationLine(Base):
    """Per-(location, product) 3NF allocation & simple-policy benchmark line for optimization versions."""

    __tablename__ = "simulation_allocation_lines"
    __table_args__ = (
        UniqueConstraint(
            "version_id",
            "destination_location_id",
            "product_id",
            name="uq_sim_alloc_lines_ver_loc_prod",
        ),
        CheckConstraint(
            "eligibility_status IN ('ALLOCATED_OPTIMAL', 'ZERO_ALLOCATION_FEASIBLE', 'EXCLUDED_MISSING_INPUTS', 'INFEASIBLE_BLOCKED')",
            name="ck_sim_alloc_lines_eligibility",
        ),
        CheckConstraint(
            "cost_provenance IN ('VERIFIED_SYSTEM_COST', 'USER_DECLARED_ASSUMPTION', 'MISSING')",
            name="ck_sim_alloc_lines_cost_prov",
        ),
        CheckConstraint(
            "lead_time_provenance IN ('SUPPLIER_TERM', 'USER_DECLARED_ASSUMPTION', 'MISSING')",
            name="ck_sim_alloc_lines_lead_prov",
        ),
        CheckConstraint(
            "inventory_position_qty >= 0 AND recommended_transfer_qty >= 0 AND recommended_buy_base_qty >= 0 AND recommended_promo_budget_vnd >= 0 AND allocated_spend_vnd >= 0 AND simple_policy_buy_base_qty >= 0",
            name="ck_sim_alloc_lines_nonneg",
        ),
        Index("ix_sim_alloc_lines_ver_order", "version_id", "line_order"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    version_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("simulation_study_versions.id", ondelete="CASCADE"),
        nullable=False,
    )
    line_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    destination_location_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    external_product_id_snapshot: Mapped[str] = mapped_column(String(128), nullable=False)
    product_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    category_snapshot: Mapped[str] = mapped_column(String(120), nullable=False)
    base_unit_snapshot: Mapped[str] = mapped_column(String(32), nullable=False)

    eligibility_status: Mapped[str] = mapped_column(String(36), nullable=False)
    cost_provenance: Mapped[str] = mapped_column(String(32), nullable=False)
    lead_time_provenance: Mapped[str] = mapped_column(String(32), nullable=False)

    inventory_position_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expected_demand_units: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False,
        default=Decimal("0.00"),
    )
    lead_time_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    unit_selling_price_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0),
        nullable=False,
        default=Decimal("0"),
    )
    unit_cost_base_vnd: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    moq_base_units: Mapped[int | None] = mapped_column(Integer, nullable=True)
    order_multiple_base_units: Mapped[int | None] = mapped_column(Integer, nullable=True)

    recommended_transfer_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    recommended_buy_base_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    recommended_promo_budget_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0),
        nullable=False,
        default=Decimal("0"),
    )
    allocated_spend_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0),
        nullable=False,
        default=Decimal("0"),
    )
    expected_net_benefit_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0),
        nullable=False,
        default=Decimal("0"),
    )
    simulated_fill_rate_pct: Mapped[Decimal] = mapped_column(
        Numeric(6, 2),
        nullable=False,
        default=Decimal("0.00"),
    )
    simulated_stockout_prob_pct: Mapped[Decimal] = mapped_column(
        Numeric(6, 2),
        nullable=False,
        default=Decimal("0.00"),
    )

    simple_policy_buy_base_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    simple_policy_net_benefit_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0),
        nullable=False,
        default=Decimal("0"),
    )
    blocking_or_note_vi: Mapped[str | None] = mapped_column(String(400), nullable=True)

    version: Mapped[SimulationStudyVersion] = relationship(
        "SimulationStudyVersion",
        back_populates="allocation_lines",
    )


class SimulationComparisonSet(Base):
    """Saved risk-adjusted side-by-side comparison across 2..4 simulation/optimization studies."""

    __tablename__ = "simulation_comparison_sets"
    __table_args__ = (
        CheckConstraint(
            "risk_aversion_profile IN ('RISK_NEUTRAL', 'BALANCED', 'CONSERVATIVE')",
            name="ck_sim_comp_profile",
        ),
        CheckConstraint(
            "risk_aversion_lambda >= 0 AND risk_aversion_lambda <= 2",
            name="ck_sim_comp_lambda_bounds",
        ),
        Index(
            "ix_sim_comp_ns_owner_created",
            "source_namespace",
            "owner_user_id",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    owner_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    risk_aversion_profile: Mapped[str] = mapped_column(String(24), nullable=False)
    risk_aversion_lambda: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    compared_study_ids_json: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_study_public_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    comparison_payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    ai_explanation_json: Mapped[str | None] = mapped_column(Text, nullable=True)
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


class SimulationAuditEvent(Base):
    """Append-only audit trail for simulation/optimization studies and proposal handoff."""

    __tablename__ = "simulation_audit_events"
    __table_args__ = (
        Index("ix_sim_audit_study_created", "study_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    study_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("simulation_studies.id", ondelete="CASCADE"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    actor_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    note_vi: Mapped[str | None] = mapped_column(String(400), nullable=True)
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

    study: Mapped[SimulationStudy] = relationship(
        "SimulationStudy",
        back_populates="events",
    )
