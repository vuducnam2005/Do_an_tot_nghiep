"""ORM models for branch-specific daily closings, 2-level requests, and price overrides (V5-P3)."""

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
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class BranchDailyClosing(Base):
    """Per-branch end-of-day revenue/profit & cash-transfer reconciliation ledger."""

    __tablename__ = "branch_daily_closings"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "location_id",
            "closing_date",
            name="uq_branch_daily_closings_ns_loc_date",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'SUBMITTED', 'VERIFIED', 'DISCREPANCY_FLAGGED')",
            name="ck_branch_daily_closings_status",
        ),
        CheckConstraint("system_orders_count >= 0", name="ck_bdc_orders_nonneg"),
        CheckConstraint("system_gross_revenue_vnd >= 0", name="ck_bdc_gross_rev_nonneg"),
        CheckConstraint("system_returns_amount_vnd >= 0", name="ck_bdc_returns_nonneg"),
        CheckConstraint(
            "system_cogs_vnd IS NULL OR system_cogs_vnd >= 0",
            name="ck_bdc_cogs_nonneg",
        ),
        CheckConstraint(
            "cost_coverage_pct >= 0 AND cost_coverage_pct <= 100",
            name="ck_bdc_cost_cov_bounds",
        ),
        CheckConstraint("declared_cash_vnd >= 0", name="ck_bdc_cash_nonneg"),
        CheckConstraint("declared_transfer_vnd >= 0", name="ck_bdc_transfer_nonneg"),
        CheckConstraint(
            "reconciliation_scope IN ('REVENUE_DECLARATION_ONLY', 'POS_PAYMENT_BREAKDOWN_REFERENCE')",
            name="ck_bdc_reconciliation_scope",
        ),
        CheckConstraint("revision_number >= 1", name="ck_bdc_revision_pos"),
        Index(
            "ix_branch_daily_closings_ns_date_status",
            "source_namespace",
            "closing_date",
            "status",
        ),
        Index("ix_branch_daily_closings_loc_date", "location_id", "closing_date"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    location_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    closing_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="DRAFT",
        server_default=sa.text("'DRAFT'"),
    )
    system_orders_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    system_gross_revenue_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0),
        nullable=False,
        default=Decimal("0"),
        server_default=sa.text("0"),
    )
    system_returns_amount_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0),
        nullable=False,
        default=Decimal("0"),
        server_default=sa.text("0"),
    )
    system_net_revenue_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0),
        nullable=False,
        default=Decimal("0"),
        server_default=sa.text("0"),
    )
    system_cogs_vnd: Mapped[Decimal | None] = mapped_column(Numeric(18, 0), nullable=True)
    system_gross_profit_vnd: Mapped[Decimal | None] = mapped_column(Numeric(18, 0), nullable=True)
    cost_coverage_pct: Mapped[Decimal] = mapped_column(
        Numeric(6, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=sa.text("0"),
    )
    declared_cash_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0),
        nullable=False,
        default=Decimal("0"),
        server_default=sa.text("0"),
    )
    declared_transfer_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0),
        nullable=False,
        default=Decimal("0"),
        server_default=sa.text("0"),
    )
    variance_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0),
        nullable=False,
        default=Decimal("0"),
        server_default=sa.text("0"),
    )
    variance_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    operational_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reconciliation_scope: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="REVENUE_DECLARATION_ONLY",
        server_default=sa.text("'REVENUE_DECLARATION_ONLY'"),
    )
    pos_cash_revenue_vnd: Mapped[Decimal | None] = mapped_column(Numeric(18, 0), nullable=True)
    pos_non_cash_revenue_vnd: Mapped[Decimal | None] = mapped_column(Numeric(18, 0), nullable=True)
    pos_unpaid_revenue_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0), nullable=False, default=Decimal("0"), server_default=sa.text("0")
    )
    debt_returns_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0), nullable=False, default=Decimal("0"), server_default=sa.text("0")
    )
    debt_collected_cash_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0), nullable=False, default=Decimal("0"), server_default=sa.text("0")
    )
    debt_collected_non_cash_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0), nullable=False, default=Decimal("0"), server_default=sa.text("0")
    )
    # Empty on closings saved before receipts existed: their difference was taken against the net revenue.
    expected_receipts_vnd: Mapped[Decimal | None] = mapped_column(Numeric(18, 0), nullable=True)
    pos_orders_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    imported_orders_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    revision_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=sa.text("1"),
    )
    submitted_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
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


class BranchDailyClosingEvent(Base):
    """Immutable audit trail for every draft/submit/explanation/review action on a daily closing."""

    __tablename__ = "branch_daily_closing_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('DRAFT_SAVED', 'SUBMITTED', 'RESUBMITTED_EXPLANATION', 'VERIFIED', 'DISCREPANCY_FLAGGED')",
            name="ck_bdc_events_type",
        ),
        Index("ix_bdc_events_closing_created", "closing_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    closing_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("branch_daily_closings.id", ondelete="CASCADE"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    declared_cash_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    declared_transfer_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    variance_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    note: Mapped[str | None] = mapped_column(String(800), nullable=True)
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


class BranchOperationalRequest(Base):
    """Two-level operational request raised by a branch manager for Head Office approval."""

    __tablename__ = "branch_operational_requests"
    __table_args__ = (
        Index(
            "uq_branch_op_req_ns_idem",
            "source_namespace",
            "idempotency_key",
            unique=True,
            postgresql_where=sa.text("idempotency_key IS NOT NULL"),
        ),
        CheckConstraint(
            "request_type IN ('REPLENISHMENT_REQUEST', 'STOCK_TRANSFER_REQUEST', "
            "'LOCAL_PRICE_CHANGE', 'STAFF_ACCOUNT_REQUEST', 'EXPIRY_DAMAGE_HANDLING')",
            name="ck_branch_op_req_type",
        ),
        CheckConstraint(
            "status IN ('PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'CANCELLED')",
            name="ck_branch_op_req_status",
        ),
        CheckConstraint(
            "priority_level IN ('LOW', 'MEDIUM', 'HIGH', 'URGENT')",
            name="ck_branch_op_req_priority",
        ),
        CheckConstraint(
            "execution_status IN ('NOT_APPLICABLE', 'PENDING_EXECUTION', 'IN_PROGRESS', 'COMPLETED', 'VERIFIED_OUTCOME')",
            name="ck_branch_op_req_exec_status",
        ),
        CheckConstraint(
            "estimated_value_vnd IS NULL OR estimated_value_vnd >= 0",
            name="ck_branch_op_req_est_val_nonneg",
        ),
        Index(
            "ix_branch_op_req_ns_status_created",
            "source_namespace",
            "status",
            "created_at",
        ),
        Index("ix_branch_op_req_loc_status", "location_id", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    location_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    request_type: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="PENDING_APPROVAL",
        server_default=sa.text("'PENDING_APPROVAL'"),
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    reason_vi: Mapped[str] = mapped_column(Text, nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    estimated_value_vnd: Mapped[Decimal | None] = mapped_column(Numeric(18, 0), nullable=True)
    requested_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    decided_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    decision_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    linked_artifact_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    linked_artifact_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    priority_level: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="MEDIUM",
        server_default=sa.text("'MEDIUM'"),
    )
    product_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="SET NULL"),
        nullable=True,
    )
    lot_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("inventory_lots.id", ondelete="SET NULL"),
        nullable=True,
    )
    assigned_to_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    evidence_summary_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    attachment_ids_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_message_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    execution_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="NOT_APPLICABLE",
        server_default=sa.text("'NOT_APPLICABLE'"),
    )
    execution_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    execution_doc_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    executed_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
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


class BranchPriceOverride(Base):
    """Approved branch-local selling price override (never alters chain-wide catalog cost_price)."""

    __tablename__ = "branch_price_overrides"
    __table_args__ = (
        CheckConstraint(
            "override_selling_price >= 0",
            name="ck_bpo_selling_price_nonneg",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="ck_bpo_effective_dates",
        ),
        Index(
            "ix_branch_price_overrides_ns_loc_prod_active",
            "source_namespace",
            "location_id",
            "product_id",
            "is_active",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    location_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    override_selling_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    approved_request_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("branch_operational_requests.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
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
