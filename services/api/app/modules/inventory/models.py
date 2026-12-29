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


class StockCutoverRun(Base):
    """Opening cutover staging, reconciliation, and apply header per source_namespace."""

    __tablename__ = "stock_cutover_runs"
    __table_args__ = (
        UniqueConstraint("source_namespace", "cutover_code", name="uq_stock_cutover_runs_ns_code"),
        Index(
            "uq_stock_cutover_single_applied",
            "source_namespace",
            unique=True,
            postgresql_where=sa.text("status = 'APPLIED'"),
        ),
        CheckConstraint(
            "status IN ('STAGED', 'APPLIED', 'CANCELLED')",
            name="ck_stock_cutover_runs_status",
        ),
        CheckConstraint(
            "reconcile_status IN ('RECONCILED_OK', 'MISMATCH_BLOCKED')",
            name="ck_stock_cutover_runs_reconcile",
        ),
        CheckConstraint("locations_count >= 0", name="ck_stock_cutover_runs_loc_nonneg"),
        CheckConstraint("products_count >= 0", name="ck_stock_cutover_runs_prod_nonneg"),
        CheckConstraint("total_snapshot_qty >= 0", name="ck_stock_cutover_runs_snap_qty_nonneg"),
        CheckConstraint("total_inventory_item_qty >= 0", name="ck_stock_cutover_runs_item_qty_nonneg"),
        CheckConstraint("unmapped_locations_count >= 0", name="ck_stock_cutover_runs_unmapped_nonneg"),
        CheckConstraint("unknown_bucket_qty >= 0", name="ck_stock_cutover_runs_unknown_nonneg"),
        CheckConstraint(
            "historical_sales_deducted IS FALSE",
            name="ck_stock_cutover_no_historical_sales_deduction",
        ),
        CheckConstraint(
            "opening_cost_status IN ('UNVERIFIED_OPENING_COST')",
            name="ck_stock_cutover_opening_cost_status",
        ),
        Index("ix_stock_cutover_runs_ns_status", "source_namespace", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    cutover_code: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="STAGED")
    reconcile_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="RECONCILED_OK",
    )
    snapshot_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    locations_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    products_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_snapshot_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_inventory_item_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unmapped_locations_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unknown_bucket_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    historical_sales_deducted: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    opening_cost_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="UNVERIFIED_OPENING_COST",
        server_default=sa.text("'UNVERIFIED_OPENING_COST'"),
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reconcile_summary_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    staged_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    applied_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    staged_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    lines: Mapped[list[StockCutoverLine]] = relationship(
        back_populates="cutover_run",
        cascade="all, delete-orphan",
    )


class StockCutoverLine(Base):
    """Per-(location, product) staged or applied opening balance row with unverified opening cost."""

    __tablename__ = "stock_cutover_lines"
    __table_args__ = (
        UniqueConstraint(
            "cutover_run_id",
            "location_id",
            "product_id",
            name="uq_stock_cutover_lines_run_loc_prod",
        ),
        CheckConstraint(
            "mapping_status IN ('VERIFIED_LOCATION', 'UNMAPPED_TO_UNKNOWN', 'RESIDUAL_TO_UNKNOWN')",
            name="ck_stock_cutover_lines_mapping",
        ),
        CheckConstraint("opening_quantity >= 0", name="ck_stock_cutover_lines_qty_nonneg"),
        CheckConstraint(
            "reorder_level IS NULL OR reorder_level >= 0",
            name="ck_stock_cutover_lines_reorder_nonneg",
        ),
        CheckConstraint("unit_cost IS NULL OR unit_cost >= 0", name="ck_stock_cutover_lines_cost_nonneg"),
        CheckConstraint(
            "reference_catalog_cost IS NULL OR reference_catalog_cost >= 0",
            name="ck_stock_cutover_lines_ref_cost_nonneg",
        ),
        Index("ix_stock_cutover_lines_run_id", "cutover_run_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    cutover_run_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("stock_cutover_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    location_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    raw_snapshot_location: Mapped[str] = mapped_column(String(120), nullable=False)
    mapping_status: Mapped[str] = mapped_column(String(32), nullable=False)
    snapshot_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    opening_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    reorder_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    reference_catalog_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)

    cutover_run: Mapped[StockCutoverRun] = relationship(back_populates="lines")


class StockBalance(Base):
    """Authoritative stock balance per (source_namespace, location_id, product_id)."""

    __tablename__ = "stock_balances"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "location_id",
            "product_id",
            name="uq_stock_balances_ns_loc_prod",
        ),
        CheckConstraint("opening_quantity >= 0", name="ck_stock_balances_opening_nonneg"),
        CheckConstraint("on_hand_quantity >= 0", name="ck_stock_balances_on_hand_nonneg"),
        CheckConstraint(
            "on_hand_quantity = opening_quantity + posted_movements_net",
            name="ck_stock_balances_equation",
        ),
        CheckConstraint(
            "reserved_quantity >= 0 AND reserved_quantity <= on_hand_quantity",
            name="ck_stock_balances_reserved_bounds",
        ),
        CheckConstraint(
            "inbound_in_transit_quantity >= 0",
            name="ck_stock_balances_inbound_nonneg",
        ),
        CheckConstraint(
            "outbound_in_transit_quantity >= 0",
            name="ck_stock_balances_outbound_nonneg",
        ),
        CheckConstraint(
            "pending_po_inbound_quantity >= 0",
            name="ck_stock_balances_pending_po_nonneg",
        ),
        CheckConstraint(
            "verified_costed_quantity >= 0",
            name="ck_stock_balances_verified_cost_qty_nonneg",
        ),
        CheckConstraint(
            "verified_cost_pool_amount >= 0",
            name="ck_stock_balances_verified_cost_pool_nonneg",
        ),
        CheckConstraint(
            "verified_costed_quantity <= on_hand_quantity",
            name="ck_stock_balances_verified_within_on_hand",
        ),
        CheckConstraint(
            "verified_costed_quantity > 0 OR verified_cost_pool_amount = 0",
            name="ck_stock_balances_no_value_without_goods",
        ),
        CheckConstraint(
            "latest_verified_unit_cost IS NULL OR latest_verified_unit_cost >= 0",
            name="ck_stock_balances_latest_cost_nonneg",
        ),
        CheckConstraint(
            "reorder_level IS NULL OR reorder_level >= 0",
            name="ck_stock_balances_reorder_nonneg",
        ),
        Index("ix_stock_balances_ns_loc", "source_namespace", "location_id"),
        Index("ix_stock_balances_ns_prod", "source_namespace", "product_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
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
    opening_quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    posted_movements_net: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    on_hand_quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    reserved_quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    inbound_in_transit_quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    outbound_in_transit_quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    pending_po_inbound_quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    verified_costed_quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    verified_cost_pool_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=sa.text("0"),
    )
    latest_verified_unit_cost: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 4),
        nullable=True,
    )
    reorder_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cutover_snapshot_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_movement_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class StockLedgerEntry(Base):
    """Append-only immutable movement ledger per (location_id, product_id)."""

    __tablename__ = "stock_ledger_entries"
    __table_args__ = (
        CheckConstraint(
            "movement_type IN ('OPENING_CUTOVER', 'STOCKTAKE_GAIN', 'STOCKTAKE_LOSS', 'TRANSFER_OUT', 'TRANSFER_IN', 'TRANSFER_RETURN_IN', 'DAMAGE_LOSS', 'DISCREPANCY_IN', 'DISCREPANCY_OUT', 'REVERSAL_IN', 'REVERSAL_OUT', 'LEGACY_ADJUSTMENT', 'SNAPSHOT_RECONCILE', 'PURCHASE_RECEIPT', 'VENDOR_RETURN_OUT', 'SALE_ISSUE', 'CUSTOMER_RETURN_RESTOCK', 'CUSTOMER_RETURN_DAMAGED_IN', 'CUSTOMER_RETURN_DAMAGE_WRITEOFF', 'COST_DECLARATION')",
            name="ck_stock_ledger_movement_type",
        ),
        CheckConstraint("quantity_before >= 0", name="ck_stock_ledger_before_nonneg"),
        CheckConstraint("quantity_after >= 0", name="ck_stock_ledger_after_nonneg"),
        CheckConstraint(
            "quantity_delta <> 0 OR movement_type IN ('OPENING_CUTOVER', 'COST_DECLARATION')",
            name="ck_stock_ledger_delta_nonzero",
        ),
        CheckConstraint(
            "quantity_after = quantity_before + quantity_delta",
            name="ck_stock_ledger_math",
        ),
        CheckConstraint(
            "cost_basis_status IN ('UNVERIFIED_OPENING_COST', 'NOT_APPLICABLE_NO_COST', 'VERIFIED_RECEIPT_COST')",
            name="ck_stock_ledger_cost_status",
        ),
        CheckConstraint("unit_cost IS NULL OR unit_cost >= 0", name="ck_stock_ledger_unit_cost_nonneg"),
        CheckConstraint(
            "cost_value_after = cost_value_before + cost_value_delta AND cost_value_after >= 0",
            name="ck_stock_ledger_cost_value_math",
        ),
        CheckConstraint(
            "reference_doc_type IN ('CUTOVER', 'STOCKTAKE', 'TRANSFER', 'TRANSFER_RECEIPT', 'ADJUSTMENT_DOC', 'LEGACY_ADJUSTMENT', 'INVENTORY_IMPORT', 'GOODS_RECEIPT', 'VENDOR_RETURN', 'OPERATIONAL_SALE', 'CUSTOMER_RETURN', 'COST_DECLARATION')",
            name="ck_stock_ledger_ref_doc_type",
        ),
        Index(
            "ix_stock_ledger_ns_loc_prod_occurred",
            "source_namespace",
            "location_id",
            "product_id",
            "occurred_at",
            "id",
        ),
        Index(
            "ix_stock_ledger_ns_ref",
            "source_namespace",
            "reference_doc_type",
            "reference_doc_id",
        ),
        Index(
            "uq_stock_ledger_ns_loc_prod_idemp",
            "source_namespace",
            "location_id",
            "product_id",
            "idempotency_key",
            unique=True,
            postgresql_where=sa.text("idempotency_key IS NOT NULL"),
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
    movement_type: Mapped[str] = mapped_column(String(32), nullable=False)
    quantity_before: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_after: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    cost_basis_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="NOT_APPLICABLE_NO_COST",
        server_default=sa.text("'NOT_APPLICABLE_NO_COST'"),
    )
    # What the move did to the proven cost of the balance. NULL only on rows older than migration 20261231_0064.
    verified_quantity_delta: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cost_value_before: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    cost_value_delta: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    cost_value_after: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    # Stock value that left minus the amount on the document (cost of goods sold, supplier credit).
    cost_difference_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    reference_doc_type: Mapped[str] = mapped_column(String(32), nullable=False)
    reference_doc_id: Mapped[str] = mapped_column(String(40), nullable=False)
    reference_code: Mapped[str] = mapped_column(String(48), nullable=False)
    counterparty_location_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="RESTRICT"),
        nullable=True,
    )
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )


class StocktakeSession(Base):
    """Physical count / stocktake session scoped to one OrgLocation."""

    __tablename__ = "stocktake_sessions"
    __table_args__ = (
        UniqueConstraint("source_namespace", "stocktake_code", name="uq_stocktake_ns_code"),
        CheckConstraint(
            "status IN ('DRAFT', 'POSTED', 'CANCELLED')",
            name="ck_stocktake_sessions_status",
        ),
        Index(
            "uq_stocktake_ns_post_idemp",
            "source_namespace",
            "post_idempotency_key",
            unique=True,
            postgresql_where=sa.text("post_idempotency_key IS NOT NULL"),
        ),
        Index("ix_stocktake_ns_loc_created", "source_namespace", "location_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    stocktake_code: Mapped[str] = mapped_column(String(40), nullable=False)
    location_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="DRAFT")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    post_idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_by_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    posted_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    freeze_book_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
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

    lines: Mapped[list[StocktakeLine]] = relationship(
        back_populates="stocktake",
        cascade="all, delete-orphan",
        order_by="StocktakeLine.id.asc()",
    )


class StocktakeLine(Base):
    """Per-product physical count and variance inside a StocktakeSession."""

    __tablename__ = "stocktake_lines"
    __table_args__ = (
        UniqueConstraint("stocktake_id", "product_id", name="uq_stocktake_lines_sess_prod"),
        CheckConstraint("book_quantity >= 0", name="ck_stocktake_lines_book_nonneg"),
        CheckConstraint("counted_quantity >= 0", name="ck_stocktake_lines_counted_nonneg"),
        CheckConstraint(
            "variance_quantity = counted_quantity - book_quantity",
            name="ck_stocktake_lines_variance_math",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    stocktake_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("stocktake_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    book_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    counted_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    variance_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    posted_delta: Mapped[int | None] = mapped_column(Integer, nullable=True)
    line_note: Mapped[str | None] = mapped_column(String(300), nullable=True)

    stocktake: Mapped[StocktakeSession] = relationship(back_populates="lines")


class StockTransfer(Base):
    """Inter-location stock transfer supporting two-step dispatch -> transit -> receive."""

    __tablename__ = "stock_transfers"
    __table_args__ = (
        UniqueConstraint("source_namespace", "transfer_code", name="uq_stock_transfers_ns_code"),
        CheckConstraint(
            "source_location_id <> destination_location_id",
            name="ck_stock_transfers_distinct_locs",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'IN_TRANSIT', 'PARTIALLY_RECEIVED', 'RECEIVED', 'CANCELLED')",
            name="ck_stock_transfers_status",
        ),
        Index(
            "uq_stock_transfers_ns_dispatch_idemp",
            "source_namespace",
            "dispatch_idempotency_key",
            unique=True,
            postgresql_where=sa.text("dispatch_idempotency_key IS NOT NULL"),
        ),
        Index("ix_stock_transfers_ns_status", "source_namespace", "status", "created_at"),
        Index(
            "ix_stock_transfers_commerce_order",
            "commerce_order_id",
            postgresql_where=sa.text("commerce_order_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    transfer_code: Mapped[str] = mapped_column(String(40), nullable=False)
    source_location_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    destination_location_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="DRAFT")
    dispatch_idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # The online order these goods travel for; never changes once set. The database holds the foreign key: orders already
    # point at transfers, and the stock tables must load without the shop's.
    commerce_order_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_by_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    dispatched_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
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

    lines: Mapped[list[StockTransferLine]] = relationship(
        back_populates="transfer",
        cascade="all, delete-orphan",
        order_by="StockTransferLine.id.asc()",
    )
    receipts: Mapped[list[StockTransferReceipt]] = relationship(
        back_populates="transfer",
        cascade="all, delete-orphan",
        order_by="StockTransferReceipt.received_at.desc(), StockTransferReceipt.id.desc()",
    )


class StockTransferLine(Base):
    """Product line in an inter-location StockTransfer."""

    __tablename__ = "stock_transfer_lines"
    __table_args__ = (
        UniqueConstraint("transfer_id", "product_id", name="uq_stock_transfer_lines_trf_prod"),
        CheckConstraint("requested_qty > 0", name="ck_stock_transfer_lines_req_pos"),
        CheckConstraint("dispatched_qty >= 0", name="ck_stock_transfer_lines_disp_nonneg"),
        CheckConstraint("received_qty >= 0", name="ck_stock_transfer_lines_recv_nonneg"),
        CheckConstraint("returned_to_source_qty >= 0", name="ck_stock_transfer_lines_ret_nonneg"),
        CheckConstraint("transit_loss_qty >= 0", name="ck_stock_transfer_lines_loss_nonneg"),
        CheckConstraint(
            "received_qty + returned_to_source_qty + transit_loss_qty <= dispatched_qty",
            name="ck_stock_transfer_lines_resolved_le_dispatched",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    transfer_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("stock_transfers.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    requested_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    dispatched_qty: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    received_qty: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    returned_to_source_qty: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    transit_loss_qty: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    line_note: Mapped[str | None] = mapped_column(String(300), nullable=True)

    transfer: Mapped[StockTransfer] = relationship(back_populates="lines")
    lots: Mapped[list[StockTransferLineLot]] = relationship(
        cascade="all, delete-orphan",
        order_by="StockTransferLineLot.id.asc()",
        lazy="selectin",
    )


class StockTransferLineLot(Base):
    """One lot carried by a transfer line. The dates are copied at dispatch, so they survive the whole trip.

    Units of the line that are in no row here left without a known lot.
    """

    __tablename__ = "stock_transfer_line_lots"
    __table_args__ = (
        UniqueConstraint("transfer_line_id", "source_lot_id", name="uq_stock_trf_line_lots_line_lot"),
        CheckConstraint("dispatched_qty > 0", name="ck_stock_trf_line_lots_sent_pos"),
        CheckConstraint(
            "received_qty >= 0 AND returned_to_source_qty >= 0 AND transit_loss_qty >= 0 "
            "AND received_qty + returned_to_source_qty + transit_loss_qty <= dispatched_qty",
            name="ck_stock_trf_line_lots_parts",
        ),
        Index("ix_stock_trf_line_lots_lot", "source_lot_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    transfer_line_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("stock_transfer_lines.id", ondelete="CASCADE", name="fk_stock_trf_line_lots_line"), nullable=False
    )
    source_lot_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("inventory_lots.id", ondelete="RESTRICT", name="fk_stock_trf_line_lots_lot"), nullable=False
    )
    dispatch_ledger_entry_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("stock_ledger_entries.id", ondelete="RESTRICT", name="fk_stock_trf_line_lots_ledger"), nullable=False
    )
    lot_code: Mapped[str] = mapped_column(String(64), nullable=False)
    manufactured_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_date_type: Mapped[str] = mapped_column(String(24), nullable=False)
    dispatched_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    received_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=sa.text("0"))
    returned_to_source_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=sa.text("0"))
    transit_loss_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=sa.text("0"))


class StockTransferReceipt(Base):
    """Receipt voucher recorded when receiving partial or full transit stock at destination."""

    __tablename__ = "stock_transfer_receipts"
    __table_args__ = (
        UniqueConstraint("source_namespace", "receipt_code", name="uq_stock_trf_receipts_ns_code"),
        Index(
            "uq_stock_trf_receipts_trf_idemp",
            "transfer_id",
            "idempotency_key",
            unique=True,
            postgresql_where=sa.text("idempotency_key IS NOT NULL"),
        ),
        Index("ix_stock_trf_receipts_trf", "transfer_id", "received_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    receipt_code: Mapped[str] = mapped_column(String(40), nullable=False)
    transfer_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("stock_transfers.id", ondelete="CASCADE"),
        nullable=False,
    )
    destination_location_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    received_by_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )

    transfer: Mapped[StockTransfer] = relationship(back_populates="receipts")
    lines: Mapped[list[StockTransferReceiptLine]] = relationship(
        back_populates="receipt",
        cascade="all, delete-orphan",
        order_by="StockTransferReceiptLine.id.asc()",
    )


class StockTransferReceiptLine(Base):
    """Per-item received quantity and transit discrepancy handling inside StockTransferReceipt."""

    __tablename__ = "stock_transfer_receipt_lines"
    __table_args__ = (
        CheckConstraint("received_qty >= 0", name="ck_stock_trf_recv_lines_recv_nonneg"),
        CheckConstraint("discrepancy_qty >= 0", name="ck_stock_trf_recv_lines_disc_nonneg"),
        CheckConstraint("received_qty + discrepancy_qty > 0", name="ck_stock_trf_recv_lines_any_pos"),
        CheckConstraint(
            "discrepancy_resolution IS NULL OR discrepancy_resolution IN ('WRITE_OFF_TRANSIT_LOSS', 'RETURN_TO_SOURCE')",
            name="ck_stock_trf_recv_lines_resolution",
        ),
        CheckConstraint(
            "(discrepancy_qty = 0 AND discrepancy_resolution IS NULL) OR (discrepancy_qty > 0 AND discrepancy_resolution IS NOT NULL)",
            name="ck_stock_trf_recv_lines_disc_consistent",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    receipt_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("stock_transfer_receipts.id", ondelete="CASCADE"),
        nullable=False,
    )
    transfer_line_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("stock_transfer_lines.id", ondelete="RESTRICT"),
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    received_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    discrepancy_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    discrepancy_resolution: Mapped[str | None] = mapped_column(String(32), nullable=True)
    discrepancy_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    linked_adjustment_doc_id: Mapped[str | None] = mapped_column(String(32), nullable=True)

    receipt: Mapped[StockTransferReceipt] = relationship(back_populates="lines")


class StockAdjustmentDoc(Base):
    """Operational document for damage write-off, discrepancy adjustment, or reversal."""

    __tablename__ = "stock_adjustment_docs"
    __table_args__ = (
        UniqueConstraint("source_namespace", "doc_code", name="uq_stock_adj_docs_ns_code"),
        CheckConstraint(
            "doc_type IN ('DAMAGE_WRITE_OFF', 'DISCREPANCY_ADJUSTMENT', 'TRANSIT_DISCREPANCY_WRITE_OFF', 'REVERSAL')",
            name="ck_stock_adj_docs_type",
        ),
        CheckConstraint(
            "status IN ('POSTED', 'REVERSED')",
            name="ck_stock_adj_docs_status",
        ),
        Index(
            "uq_stock_adj_docs_ns_idemp",
            "source_namespace",
            "idempotency_key",
            unique=True,
            postgresql_where=sa.text("idempotency_key IS NOT NULL"),
        ),
        Index("ix_stock_adj_docs_ns_loc_created", "source_namespace", "location_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    doc_code: Mapped[str] = mapped_column(String(40), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="POSTED")
    location_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reverses_doc_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("stock_adjustment_docs.id", ondelete="SET NULL"),
        nullable=True,
    )
    reversed_by_doc_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("stock_adjustment_docs.id", ondelete="SET NULL"),
        nullable=True,
    )
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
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
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    lines: Mapped[list[StockAdjustmentDocLine]] = relationship(
        back_populates="doc",
        cascade="all, delete-orphan",
        order_by="StockAdjustmentDocLine.id.asc()",
    )


class StockAdjustmentDocLine(Base):
    """Per-product ledger delta inside a posted or reversed StockAdjustmentDoc."""

    __tablename__ = "stock_adjustment_doc_lines"
    __table_args__ = (
        UniqueConstraint("doc_id", "product_id", name="uq_stock_adj_doc_lines_doc_prod"),
        CheckConstraint("quantity_before >= 0", name="ck_stock_adj_doc_lines_before_nonneg"),
        CheckConstraint("quantity_delta <> 0", name="ck_stock_adj_doc_lines_delta_nonzero"),
        CheckConstraint("quantity_after >= 0", name="ck_stock_adj_doc_lines_after_nonneg"),
        CheckConstraint(
            "quantity_after = quantity_before + quantity_delta",
            name="ck_stock_adj_doc_lines_math",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    doc_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("stock_adjustment_docs.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    quantity_before: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_after: Mapped[int] = mapped_column(Integer, nullable=False)
    line_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)

    doc: Mapped[StockAdjustmentDoc] = relationship(back_populates="lines")
