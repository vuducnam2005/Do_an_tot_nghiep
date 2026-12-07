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


class ReplenishmentPlan(Base):
    """Governed replenishment & transfer-vs-buy plan with immutable version snapshots and draft linkage."""

    __tablename__ = "replenishment_plans"
    __table_args__ = (
        UniqueConstraint("source_namespace", "plan_code", name="uq_replenishment_plans_ns_code"),
        Index(
            "uq_replenishment_plans_create_idem",
            "source_namespace",
            "create_idempotency_key",
            unique=True,
            postgresql_where=sa.text("create_idempotency_key IS NOT NULL"),
        ),
        Index(
            "uq_replenishment_plans_approve_idem",
            "source_namespace",
            "approval_idempotency_key",
            unique=True,
            postgresql_where=sa.text("approval_idempotency_key IS NOT NULL"),
        ),
        Index(
            "uq_replenishment_plans_exec_idem",
            "source_namespace",
            "execution_idempotency_key",
            unique=True,
            postgresql_where=sa.text("execution_idempotency_key IS NOT NULL"),
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'SUPERSEDED', 'CANCELLED')",
            name="ck_replenishment_plans_status",
        ),
        CheckConstraint(
            "scope_mode IN ('LOCATION', 'CHAIN_SKU')",
            name="ck_replenishment_plans_scope_mode",
        ),
        CheckConstraint(
            "review_horizon_days IN (7, 14, 30)",
            name="ck_replenishment_plans_horizon",
        ),
        CheckConstraint(
            "target_service_level IN ('SL_80', 'SL_90', 'SL_95')",
            name="ck_replenishment_plans_service_level",
        ),
        CheckConstraint(
            "safety_factor_z > 0 AND safety_factor_z <= 4",
            name="ck_replenishment_plans_z_bounds",
        ),
        CheckConstraint(
            "budget_cap_vnd IS NULL OR budget_cap_vnd >= 0",
            name="ck_replenishment_plans_budget_nonneg",
        ),
        CheckConstraint(
            "current_version >= 1",
            name="ck_replenishment_plans_version_pos",
        ),
        CheckConstraint(
            "execution_status IN ('NOT_EXECUTED', 'DRAFTS_CREATED')",
            name="ck_replenishment_plans_exec_status",
        ),
        CheckConstraint(
            "evaluated_lines_count >= 0 AND actionable_lines_count >= 0 AND abstained_lines_count >= 0",
            name="ck_replenishment_plans_counts_nonneg",
        ),
        CheckConstraint(
            "recommended_transfer_base_qty >= 0 AND recommended_buy_base_qty >= 0 AND estimated_total_buy_cost_vnd >= 0",
            name="ck_replenishment_plans_totals_nonneg",
        ),
        Index("ix_replenishment_plans_ns_status_created", "source_namespace", "status", "created_at"),
        Index("ix_replenishment_plans_ns_snap", "source_namespace", "pinned_snapshot_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    plan_code: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="DRAFT",
        server_default=sa.text("'DRAFT'"),
    )
    scope_mode: Mapped[str] = mapped_column(String(24), nullable=False)
    target_location_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="RESTRICT"),
        nullable=True,
    )
    category_filter: Mapped[str | None] = mapped_column(String(120), nullable=True)
    formula_version: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="replenish-policy-v1.0",
        server_default=sa.text("'replenish-policy-v1.0'"),
    )
    review_horizon_days: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    target_service_level: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="SL_90",
        server_default=sa.text("'SL_90'"),
    )
    safety_factor_z: Mapped[Decimal] = mapped_column(Numeric(6, 4), nullable=False)
    budget_cap_vnd: Mapped[Decimal | None] = mapped_column(Numeric(18, 0), nullable=True)
    include_open_drafts_in_position: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
    )
    allow_internal_transfer_before_buy: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
    )

    pinned_snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pinned_data_fingerprint: Mapped[str | None] = mapped_column(String(128), nullable=True)
    pinned_forecast_suite_run_id: Mapped[str | None] = mapped_column(String(80), nullable=True)

    evaluated_lines_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    actionable_lines_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    abstained_lines_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    budget_deferred_lines_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    recommended_transfer_base_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    recommended_buy_base_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_total_buy_cost_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0),
        nullable=False,
        default=Decimal("0"),
        server_default=sa.text("0"),
    )

    current_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=sa.text("1"),
    )
    execution_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="NOT_EXECUTED",
        server_default=sa.text("'NOT_EXECUTED'"),
    )
    create_idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    create_payload_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    approval_idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    execution_idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)

    linked_decision_proposal_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("decision_proposals.id", ondelete="SET NULL"),
        nullable=True,
    )
    outcome_evaluated_snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    outcome_summary_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)

    created_by_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    submitted_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    executed_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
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

    lines: Mapped[list[ReplenishmentPlanLine]] = relationship(
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="ReplenishmentPlanLine.line_order.asc()",
    )
    versions: Mapped[list[ReplenishmentPlanVersion]] = relationship(
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="ReplenishmentPlanVersion.version_number.desc()",
    )
    events: Mapped[list[ReplenishmentPlanEvent]] = relationship(
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="ReplenishmentPlanEvent.id.desc()",
    )


class ReplenishmentPlanVersion(Base):
    """Immutable version snapshot freezing assumptions, inventory position, forecast evidence, and line adjustments."""

    __tablename__ = "replenishment_plan_versions"
    __table_args__ = (
        UniqueConstraint("plan_id", "version_number", name="uq_replenishment_plan_version_num"),
        CheckConstraint("version_number >= 1", name="ck_replenishment_plan_version_pos"),
        CheckConstraint(
            "change_kind IN ('INITIAL_COMPUTATION', 'MANAGER_ADJUSTMENT', 'SNAPSHOT_REFRESH')",
            name="ck_replenishment_plan_version_kind",
        ),
        Index("ix_replenishment_plan_versions_plan", "plan_id", "version_number"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    plan_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("replenishment_plans.id", ondelete="CASCADE"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    change_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    pinned_snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pinned_data_fingerprint: Mapped[str | None] = mapped_column(String(128), nullable=True)
    assumptions_json: Mapped[str] = mapped_column(Text, nullable=False)
    summary_json: Mapped[str] = mapped_column(Text, nullable=False)
    lines_snapshot_json: Mapped[str] = mapped_column(Text, nullable=False)
    change_note: Mapped[str | None] = mapped_column(String(400), nullable=True)
    created_by_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )

    plan: Mapped[ReplenishmentPlan] = relationship(back_populates="versions")


class ReplenishmentPlanLine(Base):
    """Per-(destination_location, product) replenishment evaluation, rounding math, manager adjustment, and draft links."""

    __tablename__ = "replenishment_plan_lines"
    __table_args__ = (
        UniqueConstraint(
            "plan_id",
            "destination_location_id",
            "product_id",
            name="uq_replenishment_plan_line_dest_prod",
        ),
        CheckConstraint(
            "eligibility_status IN ('RECOMMENDED_BUY', 'RECOMMENDED_TRANSFER', 'RECOMMENDED_MIXED', 'SUFFICIENT_INVENTORY_POSITION', 'ABSTAINED_MISSING_INPUTS', 'BUDGET_DEFERRED')",
            name="ck_replenishment_line_eligibility",
        ),
        CheckConstraint(
            "on_hand_qty >= 0 AND reserved_qty >= 0 AND sellable_qty >= 0 AND inbound_in_transit_qty >= 0 AND confirmed_open_po_inbound_qty >= 0 AND open_draft_po_inbound_qty >= 0 AND open_draft_transfer_inbound_qty >= 0 AND inventory_position_qty >= 0",
            name="ck_replenishment_line_pos_nonneg",
        ),
        CheckConstraint(
            "priority_score >= 0 AND priority_score <= 100",
            name="ck_replenishment_line_priority_bounds",
        ),
        CheckConstraint(
            "priority_tier IN ('P1_CRITICAL', 'P2_HIGH', 'P3_MODERATE')",
            name="ck_replenishment_line_tier",
        ),
        CheckConstraint(
            "risk_level IN ('LOW', 'MEDIUM', 'HIGH')",
            name="ck_replenishment_line_risk",
        ),
        CheckConstraint(
            "(eligibility_status <> 'ABSTAINED_MISSING_INPUTS') OR (system_suggested_transfer_base_qty IS NULL AND system_suggested_buy_base_qty IS NULL AND system_suggested_buy_purchase_qty IS NULL AND manager_transfer_base_qty IS NULL AND manager_buy_purchase_qty IS NULL)",
            name="ck_replenishment_line_abstain_null_qty",
        ),
        Index("ix_replenishment_plan_lines_plan", "plan_id", "line_order"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    plan_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("replenishment_plans.id", ondelete="CASCADE"),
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

    eligibility_status: Mapped[str] = mapped_column(String(40), nullable=False)
    blocking_reasons_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="[]",
        server_default=sa.text("'[]'"),
    )

    on_hand_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reserved_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sellable_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    inbound_in_transit_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    confirmed_open_po_inbound_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    open_draft_po_inbound_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    open_draft_transfer_inbound_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    inventory_position_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    forecast_scope_kind: Mapped[str] = mapped_column(String(40), nullable=False)
    forecast_horizon_days: Mapped[int] = mapped_column(Integer, nullable=False)
    forecast_model_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    forecast_window_units: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    forecast_daily_demand_rate: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    forecast_daily_uncertainty_sd: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    forecast_wape_pct: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)

    supplier_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("suppliers.id", ondelete="SET NULL"),
        nullable=True,
    )
    supplier_term_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("supplier_product_terms.id", ondelete="SET NULL"),
        nullable=True,
    )
    purchase_unit_snapshot: Mapped[str | None] = mapped_column(String(32), nullable=True)
    unit_conversion_factor_snapshot: Mapped[int | None] = mapped_column(Integer, nullable=True)
    moq_purchase_units_snapshot: Mapped[int | None] = mapped_column(Integer, nullable=True)
    order_multiple_purchase_units_snapshot: Mapped[int | None] = mapped_column(Integer, nullable=True)
    lead_time_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    protection_window_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    configured_safety_stock_units: Mapped[int | None] = mapped_column(Integer, nullable=True)
    computed_buffer_safety_stock_units: Mapped[int | None] = mapped_column(Integer, nullable=True)
    effective_safety_stock_units: Mapped[int | None] = mapped_column(Integer, nullable=True)
    target_stock_level_units: Mapped[int | None] = mapped_column(Integer, nullable=True)
    raw_shortage_base_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)

    donor_location_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="SET NULL"),
        nullable=True,
    )
    donor_surplus_available_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)

    system_suggested_transfer_base_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    unconstrained_buy_purchase_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    system_suggested_buy_purchase_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    system_suggested_buy_base_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rounding_uplift_base_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)

    unit_cost_basis_source: Mapped[str] = mapped_column(String(40), nullable=False)
    verified_weighted_avg_base_cost_vnd: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 4),
        nullable=True,
    )
    contract_purchase_unit_price_vnd: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 2),
        nullable=True,
    )
    estimated_buy_cost_vnd: Mapped[Decimal | None] = mapped_column(Numeric(18, 0), nullable=True)

    manager_transfer_base_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    manager_buy_purchase_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    manager_buy_base_qty: Mapped[int | None] = mapped_column(Integer, nullable=True)
    manager_override_reason: Mapped[str | None] = mapped_column(String(400), nullable=True)

    priority_score: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    priority_tier: Mapped[str] = mapped_column(String(20), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False)
    risk_flags_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="[]",
        server_default=sa.text("'[]'"),
    )
    explanation_vi: Mapped[str] = mapped_column(Text, nullable=False)

    generated_po_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("purchase_orders.id", ondelete="SET NULL"),
        nullable=True,
    )
    generated_transfer_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("stock_transfers.id", ondelete="SET NULL"),
        nullable=True,
    )

    plan: Mapped[ReplenishmentPlan] = relationship(back_populates="lines")


class ReplenishmentPlanEvent(Base):
    """Append-only audit and outcome event log for a replenishment plan."""

    __tablename__ = "replenishment_plan_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('CREATED_DRAFT', 'ADJUSTED_VERSION', 'SNAPSHOT_REFRESHED', 'SUBMITTED', 'APPROVED', 'REJECTED', 'CANCELLED', 'DRAFTS_GENERATED', 'OUTCOME_RECORDED')",
            name="ck_replenishment_plan_event_type",
        ),
        Index("ix_replenishment_plan_events_plan_id", "plan_id", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    plan_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("replenishment_plans.id", ondelete="CASCADE"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    payload_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor_user_id: Mapped[int | None] = mapped_column(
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

    plan: Mapped[ReplenishmentPlan] = relationship(back_populates="events")
