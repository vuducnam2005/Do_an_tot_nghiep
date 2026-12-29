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


class SaleLineCostSnapshot(Base):
    """Cost at issue and cumulative returns of one sold line: a counter sale line or an online order line."""

    __tablename__ = "sale_line_cost_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "operational_sale_line_id",
            name="uq_sale_line_cost_snapshots_line_id",
        ),
        UniqueConstraint(
            "commerce_order_item_id",
            name="uq_sale_line_cost_snapshots_order_item",
        ),
        CheckConstraint(
            "(operational_sale_id IS NOT NULL AND operational_sale_line_id IS NOT NULL "
            "AND commerce_order_id IS NULL AND commerce_order_item_id IS NULL) "
            "OR (operational_sale_id IS NULL AND operational_sale_line_id IS NULL "
            "AND commerce_order_id IS NOT NULL AND commerce_order_item_id IS NOT NULL)",
            name="ck_slcs_one_source_document",
        ),
        CheckConstraint(
            "valuation_method IN ('WEIGHTED_AVERAGE_AT_ISSUE')",
            name="ck_slcs_valuation_method",
        ),
        CheckConstraint(
            "cost_basis_status IN ('VERIFIED_WEIGHTED_AVG', 'PARTIAL_OPENING_UNVERIFIED', 'UNVERIFIED_OPENING_ONLY')",
            name="ck_slcs_cost_basis_status",
        ),
        CheckConstraint("quantity_sold_snapshot >= 1", name="ck_slcs_qty_sold_pos"),
        CheckConstraint("issued_base_qty >= 1", name="ck_slcs_issued_base_pos"),
        CheckConstraint(
            "(cost_basis_status = 'VERIFIED_WEIGHTED_AVG' AND unit_cost_base_at_issue IS NOT NULL AND cogs_amount_at_issue IS NOT NULL) "
            "OR (cost_basis_status <> 'VERIFIED_WEIGHTED_AVG' AND unit_cost_base_at_issue IS NULL AND cogs_amount_at_issue IS NULL)",
            name="ck_slcs_verified_cost_nullability",
        ),
        CheckConstraint(
            "unit_cost_base_at_issue IS NULL OR unit_cost_base_at_issue >= 0",
            name="ck_slcs_unit_cost_nonneg",
        ),
        CheckConstraint(
            "cogs_amount_at_issue IS NULL OR cogs_amount_at_issue >= 0",
            name="ck_slcs_cogs_amt_nonneg",
        ),
        CheckConstraint(
            "returned_qty_sold >= 0 AND returned_qty_sold <= quantity_sold_snapshot",
            name="ck_slcs_returned_qty_bounds",
        ),
        CheckConstraint(
            "returned_base_qty >= 0 AND returned_base_qty <= issued_base_qty",
            name="ck_slcs_returned_base_bounds",
        ),
        CheckConstraint("restocked_base_qty >= 0", name="ck_slcs_restocked_nonneg"),
        CheckConstraint("damaged_base_qty >= 0", name="ck_slcs_damaged_nonneg"),
        CheckConstraint(
            "returned_base_qty = restocked_base_qty + damaged_base_qty",
            name="ck_slcs_returned_split_math",
        ),
        CheckConstraint(
            "reversed_net_revenue_amount >= 0",
            name="ck_slcs_rev_net_nonneg",
        ),
        CheckConstraint(
            "reversed_tax_amount >= 0",
            name="ck_slcs_rev_tax_nonneg",
        ),
        CheckConstraint(
            "restocked_cogs_reversed_amount IS NULL OR restocked_cogs_reversed_amount >= 0",
            name="ck_slcs_restock_cogs_nonneg",
        ),
        CheckConstraint(
            "damaged_return_cost_amount IS NULL OR damaged_return_cost_amount >= 0",
            name="ck_slcs_damaged_cost_nonneg",
        ),
        CheckConstraint(
            "cogs_amount_at_issue IS NULL OR "
            "(COALESCE(restocked_cogs_reversed_amount, 0) + COALESCE(damaged_return_cost_amount, 0) <= cogs_amount_at_issue)",
            name="ck_slcs_cogs_reversal_le_issue",
        ),
        Index("ix_slcs_ns_sale_id", "source_namespace", "operational_sale_id"),
        Index("ix_slcs_ns_loc_prod", "source_namespace", "location_id", "product_id"),
        Index("ix_slcs_commerce_order", "commerce_order_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    operational_sale_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("operational_sale_orders.id", ondelete="CASCADE"),
        nullable=True,
    )
    operational_sale_line_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("operational_sale_lines.id", ondelete="CASCADE"),
        nullable=True,
    )
    commerce_order_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("commerce_orders.id", ondelete="CASCADE"),
        nullable=True,
    )
    commerce_order_item_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("commerce_order_items.id", ondelete="CASCADE"),
        nullable=True,
    )
    issue_ledger_entry_public_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    location_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    valuation_method: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="WEIGHTED_AVERAGE_AT_ISSUE",
        server_default=sa.text("'WEIGHTED_AVERAGE_AT_ISSUE'"),
    )
    cost_basis_status: Mapped[str] = mapped_column(String(32), nullable=False)
    quantity_sold_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)
    issued_base_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost_base_at_issue: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 4),
        nullable=True,
    )
    cogs_amount_at_issue: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 0),
        nullable=True,
    )
    returned_qty_sold: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    returned_base_qty: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    restocked_base_qty: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    damaged_base_qty: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    reversed_net_revenue_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 0),
        nullable=False,
        default=Decimal("0"),
        server_default=sa.text("0"),
    )
    reversed_tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 0),
        nullable=False,
        default=Decimal("0"),
        server_default=sa.text("0"),
    )
    restocked_cogs_reversed_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 0),
        nullable=True,
    )
    damaged_return_cost_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 0),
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


class SalesCustomerReturn(Base):
    """Posted customer return of a counter sale or an online order; the money of online returns stays on the order."""

    __tablename__ = "sales_customer_returns"
    __table_args__ = (
        UniqueConstraint("source_namespace", "return_code", name="uq_cust_returns_ns_code"),
        Index(
            "uq_cust_returns_ns_idem",
            "source_namespace",
            "idempotency_key",
            unique=True,
            postgresql_where=sa.text("idempotency_key IS NOT NULL"),
        ),
        CheckConstraint("status IN ('POSTED')", name="ck_cust_returns_status"),
        CheckConstraint("currency IN ('VND')", name="ck_cust_returns_currency_vnd"),
        CheckConstraint(
            "return_reason_category IN ('DEFECTIVE_PRODUCT', 'WRONG_ITEM', 'CUSTOMER_CHANGED_MIND', 'PACKAGING_DAMAGE', 'EXPIRY_ISSUE', 'OTHER')",
            name="ck_cust_returns_reason_cat",
        ),
        CheckConstraint("total_returned_items_count >= 1", name="ck_cust_returns_items_pos"),
        CheckConstraint("total_returned_qty_sold >= 1", name="ck_cust_returns_qty_sold_pos"),
        CheckConstraint("total_returned_base_qty >= 1", name="ck_cust_returns_base_qty_pos"),
        CheckConstraint("total_restocked_base_qty >= 0", name="ck_cust_returns_restock_nonneg"),
        CheckConstraint("total_damaged_base_qty >= 0", name="ck_cust_returns_damaged_nonneg"),
        CheckConstraint("total_not_returned_base_qty >= 0", name="ck_cust_returns_not_returned_nonneg"),
        CheckConstraint(
            "total_returned_base_qty = "
            "total_restocked_base_qty + total_damaged_base_qty + total_not_returned_base_qty",
            name="ck_cust_returns_split_math",
        ),
        CheckConstraint(
            "(operational_sale_id IS NOT NULL AND commerce_order_id IS NULL AND commerce_return_request_id IS NULL) "
            "OR (operational_sale_id IS NULL AND commerce_order_id IS NOT NULL AND commerce_return_request_id IS NOT NULL)",
            name="ck_cust_returns_one_source",
        ),
        UniqueConstraint("commerce_return_request_id", name="uq_cust_returns_online_request"),
        CheckConstraint("reversed_net_revenue_amount >= 0", name="ck_cust_returns_rev_net_nonneg"),
        CheckConstraint("reversed_tax_amount >= 0", name="ck_cust_returns_rev_tax_nonneg"),
        CheckConstraint(
            "max_refundable_amount = reversed_net_revenue_amount + reversed_tax_amount",
            name="ck_cust_returns_max_refund_math",
        ),
        CheckConstraint(
            "refund_amount >= 0 AND refund_amount <= max_refundable_amount",
            name="ck_cust_returns_no_over_refund",
        ),
        CheckConstraint(
            "refund_method IN ('CASH_MANUAL', 'BANK_TRANSFER_MANUAL', 'CARD_POS_MANUAL', 'EWALLET_MANUAL', 'STORE_CREDIT_MANUAL', 'NONE_UNPAID_ORDER', 'ONLINE_ORDER_REFUND')",
            name="ck_cust_returns_refund_method",
        ),
        CheckConstraint(
            "refund_status IN ('PENDING_MANUAL', 'REFUNDED_MANUAL', 'NO_REFUND_UNPAID_ORDER', 'FOLLOW_ONLINE_ORDER')",
            name="ck_cust_returns_refund_status",
        ),
        CheckConstraint(
            "refund_execution_mode IN ('MANUAL_RECORD_ONLY_NO_LIVE_BANK')",
            name="ck_cust_returns_no_live_bank",
        ),
        CheckConstraint(
            "(refund_status = 'NO_REFUND_UNPAID_ORDER' AND refund_amount = 0) OR (refund_status <> 'NO_REFUND_UNPAID_ORDER')",
            name="ck_cust_returns_unpaid_zero_refund",
        ),
        Index("ix_cust_returns_ns_date_id", "source_namespace", "return_date", "id"),
        Index("ix_cust_returns_ns_loc_date", "source_namespace", "location_id", "return_date"),
        Index("ix_cust_returns_sale_id", "operational_sale_id"),
        Index("ix_cust_returns_commerce_order", "commerce_order_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    return_code: Mapped[str] = mapped_column(String(40), nullable=False)
    operational_sale_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("operational_sale_orders.id", ondelete="RESTRICT"),
        nullable=True,
    )
    commerce_order_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("commerce_orders.id", ondelete="RESTRICT"),
        nullable=True,
    )
    commerce_return_request_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("commerce_return_requests.id", ondelete="RESTRICT"),
        nullable=True,
    )
    publication_batch_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("sales_import_batches.id", ondelete="SET NULL"),
        nullable=True,
    )
    location_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="POSTED",
        server_default=sa.text("'POSTED'"),
    )
    return_date: Mapped[date] = mapped_column(Date, nullable=False)
    currency: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="VND",
        server_default=sa.text("'VND'"),
    )
    return_reason_category: Mapped[str] = mapped_column(String(32), nullable=False)
    return_reason: Mapped[str] = mapped_column(String(500), nullable=False)

    total_returned_items_count: Mapped[int] = mapped_column(Integer, nullable=False)
    total_returned_qty_sold: Mapped[int] = mapped_column(Integer, nullable=False)
    total_returned_base_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    total_restocked_base_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    total_damaged_base_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    total_not_returned_base_qty: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=sa.text("0")
    )

    reversed_net_revenue_amount: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    reversed_tax_amount: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    max_refundable_amount: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    refund_amount: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)

    refund_method: Mapped[str] = mapped_column(String(32), nullable=False)
    refund_status: Mapped[str] = mapped_column(String(32), nullable=False)
    refund_execution_mode: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="MANUAL_RECORD_ONLY_NO_LIVE_BANK",
        server_default=sa.text("'MANUAL_RECORD_ONLY_NO_LIVE_BANK'"),
    )
    manual_refund_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    refund_settlement_idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    refunded_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )

    has_unverified_cost_lines: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    verified_restocked_cogs_reversed_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 0),
        nullable=True,
    )
    verified_damaged_cost_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 0),
        nullable=True,
    )

    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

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
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )

    lines: Mapped[list[SalesCustomerReturnLine]] = relationship(
        back_populates="customer_return",
        cascade="all, delete-orphan",
        order_by="SalesCustomerReturnLine.id.asc()",
    )


class SalesCustomerReturnLine(Base):
    """Per-line customer return preserving condition (RESTOCKABLE | DAMAGED) and historical cost reversal."""

    __tablename__ = "sales_customer_return_lines"
    __table_args__ = (
        UniqueConstraint(
            "customer_return_id",
            "operational_sale_line_id",
            "item_condition",
            name="uq_cust_return_lines_ret_saleline_cond",
        ),
        UniqueConstraint(
            "customer_return_id",
            "commerce_order_item_id",
            "item_condition",
            name="uq_cust_return_lines_ret_item_cond",
        ),
        CheckConstraint(
            "(operational_sale_line_id IS NULL) <> (commerce_order_item_id IS NULL)",
            name="ck_cust_return_lines_one_source",
        ),
        CheckConstraint(
            "item_condition IN ('RESTOCKABLE', 'DAMAGED', 'NOT_RETURNED')",
            name="ck_cust_return_lines_condition",
        ),
        CheckConstraint("unit_conversion_factor_snapshot >= 1", name="ck_cust_return_lines_conv_pos"),
        CheckConstraint("return_quantity_sold >= 1", name="ck_cust_return_lines_qty_pos"),
        CheckConstraint(
            "return_base_qty = return_quantity_sold * unit_conversion_factor_snapshot",
            name="ck_cust_return_lines_base_math",
        ),
        CheckConstraint("reversed_net_revenue_amount >= 0", name="ck_cust_return_lines_rev_net_nonneg"),
        CheckConstraint("reversed_tax_amount >= 0", name="ck_cust_return_lines_rev_tax_nonneg"),
        CheckConstraint(
            "max_refundable_line_amount = reversed_net_revenue_amount + reversed_tax_amount",
            name="ck_cust_return_lines_max_ref_math",
        ),
        CheckConstraint(
            "original_cost_basis_status IN ('VERIFIED_WEIGHTED_AVG', 'PARTIAL_OPENING_UNVERIFIED', 'UNVERIFIED_OPENING_ONLY')",
            name="ck_cust_return_lines_cost_status",
        ),
        CheckConstraint(
            "(original_cost_basis_status = 'VERIFIED_WEIGHTED_AVG' AND original_unit_cost_base IS NOT NULL AND original_line_cost_amount IS NOT NULL) "
            "OR (original_cost_basis_status <> 'VERIFIED_WEIGHTED_AVG' AND original_unit_cost_base IS NULL AND original_line_cost_amount IS NULL AND restocked_cogs_reversed_amount IS NULL AND damaged_return_cost_amount IS NULL)",
            name="ck_cust_return_lines_cost_nullability",
        ),
        CheckConstraint(
            "original_unit_cost_base IS NULL OR original_unit_cost_base >= 0",
            name="ck_cust_return_lines_unit_cost_nonneg",
        ),
        CheckConstraint(
            "original_line_cost_amount IS NULL OR original_line_cost_amount >= 0",
            name="ck_cust_return_lines_orig_cost_nonneg",
        ),
        Index("ix_cust_return_lines_ret_id", "customer_return_id"),
        Index("ix_cust_return_lines_sale_line_id", "operational_sale_line_id"),
        Index("ix_cust_return_lines_prod_id", "product_id"),
        Index("ix_cust_return_lines_order_item", "commerce_order_item_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    customer_return_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("sales_customer_returns.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    operational_sale_line_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("operational_sale_lines.id", ondelete="RESTRICT"),
        nullable=True,
    )
    commerce_order_item_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("commerce_order_items.id", ondelete="RESTRICT"),
        nullable=True,
    )
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    external_product_id_snapshot: Mapped[str] = mapped_column(String(128), nullable=False)
    product_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    category_name_snapshot: Mapped[str] = mapped_column(String(120), nullable=False)
    selling_unit_snapshot: Mapped[str] = mapped_column(String(32), nullable=False)
    base_stock_unit_snapshot: Mapped[str] = mapped_column(String(32), nullable=False)
    unit_conversion_factor_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)

    item_condition: Mapped[str] = mapped_column(String(24), nullable=False)
    return_quantity_sold: Mapped[int] = mapped_column(Integer, nullable=False)
    return_base_qty: Mapped[int] = mapped_column(Integer, nullable=False)

    reversed_net_revenue_amount: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    reversed_tax_amount: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    max_refundable_line_amount: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)

    original_cost_basis_status: Mapped[str] = mapped_column(String(32), nullable=False)
    original_unit_cost_base: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    original_line_cost_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 0), nullable=True)
    restocked_cogs_reversed_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 0), nullable=True)
    damaged_return_cost_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 0), nullable=True)

    restock_ledger_entry_public_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    damage_writeoff_ledger_entry_public_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    line_note: Mapped[str | None] = mapped_column(String(300), nullable=True)

    customer_return: Mapped[SalesCustomerReturn] = relationship(back_populates="lines")


class StockCostDeclaration(Base):
    """Unit cost someone declared, with evidence, for goods that had none. Quantities per location are in the ledger."""

    __tablename__ = "stock_cost_declarations"
    __table_args__ = (
        UniqueConstraint("source_namespace", "idempotency_key", name="uq_stock_cost_declarations_idemp"),
        CheckConstraint("unit_cost > 0", name="ck_stock_cost_declarations_cost_pos"),
        CheckConstraint(
            "(status = 'POSTED' AND voided_at IS NULL) OR (status = 'VOIDED' AND voided_at IS NOT NULL)",
            name="ck_stock_cost_declarations_status",
        ),
        Index("ix_stock_cost_declarations_product", "source_namespace", "product_id", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    declaration_code: Mapped[str] = mapped_column(String(48), nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    evidence_reference: Mapped[str] = mapped_column(String(120), nullable=False)
    evidence_date: Mapped[date] = mapped_column(Date, nullable=False)
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )
    voided_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True
    )
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    void_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
