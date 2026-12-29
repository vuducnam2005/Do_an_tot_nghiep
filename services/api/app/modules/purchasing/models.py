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


class Supplier(Base):
    """Master supplier entity scoped per source_namespace."""

    __tablename__ = "suppliers"
    __table_args__ = (
        UniqueConstraint("source_namespace", "supplier_code", name="uq_suppliers_ns_code"),
        CheckConstraint("status IN ('ACTIVE', 'INACTIVE')", name="ck_suppliers_status"),
        CheckConstraint(
            "default_lead_time_days >= 0 AND default_lead_time_days <= 365",
            name="ck_suppliers_lead_time_bounds",
        ),
        CheckConstraint(
            "payment_terms_days >= 0 AND payment_terms_days <= 365",
            name="ck_suppliers_payment_terms_bounds",
        ),
        CheckConstraint("currency IN ('VND')", name="ck_suppliers_currency_vnd"),
        Index("ix_suppliers_ns_status_name", "source_namespace", "status", "supplier_name"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    supplier_code: Mapped[str] = mapped_column(String(48), nullable=False)
    supplier_name: Mapped[str] = mapped_column(String(200), nullable=False)
    contact_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    address: Mapped[str | None] = mapped_column(String(300), nullable=True)
    tax_code: Mapped[str | None] = mapped_column(String(48), nullable=True)
    default_lead_time_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=3,
        server_default=sa.text("3"),
    )
    payment_terms_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    payment_terms_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    currency: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="VND",
        server_default=sa.text("'VND'"),
    )
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="ACTIVE",
        server_default=sa.text("'ACTIVE'"),
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_by_user_id: Mapped[int | None] = mapped_column(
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

    terms: Mapped[list[SupplierProductTerm]] = relationship(back_populates="supplier")


class SupplierProductTerm(Base):
    """Per-(supplier, product) commercial terms: unit conversion, lead time, MOQ, order multiple, safety stock."""

    __tablename__ = "supplier_product_terms"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "supplier_id",
            "product_id",
            name="uq_spt_ns_sup_prod",
        ),
        Index(
            "uq_spt_preferred_per_product",
            "source_namespace",
            "product_id",
            unique=True,
            postgresql_where=sa.text("is_preferred IS TRUE AND is_active IS TRUE"),
        ),
        CheckConstraint(
            "unit_conversion_factor >= 1 AND unit_conversion_factor <= 100000",
            name="ck_spt_conv_bounds",
        ),
        CheckConstraint("contract_unit_price >= 0", name="ck_spt_price_nonneg"),
        CheckConstraint(
            "lead_time_days >= 0 AND lead_time_days <= 365",
            name="ck_spt_lead_time_bounds",
        ),
        CheckConstraint(
            "moq_purchase_units >= 1 AND moq_purchase_units <= 1000000",
            name="ck_spt_moq_pos",
        ),
        CheckConstraint(
            "order_multiple_purchase_units >= 1 AND order_multiple_purchase_units <= 100000",
            name="ck_spt_multiple_pos",
        ),
        CheckConstraint(
            "safety_stock_units IS NULL OR (safety_stock_units >= 0 AND safety_stock_units <= 1000000)",
            name="ck_spt_safety_nonneg",
        ),
        Index("ix_spt_ns_prod_active", "source_namespace", "product_id", "is_active"),
        Index("ix_spt_ns_sup_active", "source_namespace", "supplier_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    supplier_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("suppliers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    supplier_product_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    purchase_unit: Mapped[str] = mapped_column(String(32), nullable=False)
    base_stock_unit: Mapped[str] = mapped_column(String(32), nullable=False)
    unit_conversion_factor: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=sa.text("1"),
    )
    contract_unit_price: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False,
    )
    lead_time_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=3,
        server_default=sa.text("3"),
    )
    moq_purchase_units: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=sa.text("1"),
    )
    order_multiple_purchase_units: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=sa.text("1"),
    )
    safety_stock_units: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_preferred: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
    )
    notes: Mapped[str | None] = mapped_column(String(400), nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_by_user_id: Mapped[int | None] = mapped_column(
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

    supplier: Mapped[Supplier] = relationship(back_populates="terms")


class PurchaseOrder(Base):
    """Purchase Order scoped to one destination OrgLocation; explicit AP scope lock."""

    __tablename__ = "purchase_orders"
    __table_args__ = (
        UniqueConstraint("source_namespace", "po_code", name="uq_purchase_orders_ns_code"),
        Index(
            "uq_purchase_orders_ns_create_idemp",
            "source_namespace",
            "create_idempotency_key",
            unique=True,
            postgresql_where=sa.text("create_idempotency_key IS NOT NULL"),
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'SUBMITTED', 'APPROVED', 'PARTIALLY_RECEIVED', 'RECEIVED', 'CLOSED', 'CANCELLED')",
            name="ck_purchase_orders_status",
        ),
        CheckConstraint(
            "expected_delivery_date >= order_date",
            name="ck_purchase_orders_delivery_after_order",
        ),
        CheckConstraint(
            "currency IN ('VND')",
            name="ck_purchase_orders_currency_vnd",
        ),
        CheckConstraint(
            "over_receipt_policy IN ('STRICT_NO_OVER_RECEIPT')",
            name="ck_purchase_orders_over_receipt_policy",
        ),
        CheckConstraint(
            "payment_settlement_status IN ('UNPAID', 'PARTIALLY_PAID', 'PAID', 'UNTRACKED_NO_AP_SCOPE')",
            name="ck_purchase_orders_payment_settlement_status",
        ),
        CheckConstraint(
            "payment_terms_days_snapshot >= 0 AND payment_terms_days_snapshot <= 365",
            name="ck_purchase_orders_payment_terms_bounds",
        ),
        CheckConstraint("total_ordered_amount >= 0", name="ck_purchase_orders_ordered_amt_nonneg"),
        CheckConstraint(
            "total_received_actual_amount >= 0",
            name="ck_purchase_orders_received_amt_nonneg",
        ),
        Index("ix_purchase_orders_ns_status_created", "source_namespace", "status", "created_at"),
        Index("ix_purchase_orders_ns_loc_status", "source_namespace", "destination_location_id", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    po_code: Mapped[str] = mapped_column(String(40), nullable=False)
    supplier_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("suppliers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    destination_location_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="DRAFT",
        server_default=sa.text("'DRAFT'"),
    )
    order_date: Mapped[date] = mapped_column(Date, nullable=False)
    expected_delivery_date: Mapped[date] = mapped_column(Date, nullable=False)
    currency: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="VND",
        server_default=sa.text("'VND'"),
    )
    over_receipt_policy: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="STRICT_NO_OVER_RECEIPT",
        server_default=sa.text("'STRICT_NO_OVER_RECEIPT'"),
    )
    payment_settlement_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="UNTRACKED_NO_AP_SCOPE",
        server_default=sa.text("'UNTRACKED_NO_AP_SCOPE'"),
    )
    payment_terms_days_snapshot: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    total_ordered_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=sa.text("0"),
    )
    total_received_actual_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=sa.text("0"),
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancel_or_close_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    create_idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    create_payload_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    approve_idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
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
    approved_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    closed_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    cancelled_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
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

    lines: Mapped[list[PurchaseOrderLine]] = relationship(
        back_populates="purchase_order",
        cascade="all, delete-orphan",
        order_by="PurchaseOrderLine.id.asc()",
    )
    events: Mapped[list[PurchaseOrderEvent]] = relationship(
        back_populates="purchase_order",
        cascade="all, delete-orphan",
        order_by="PurchaseOrderEvent.created_at.desc(), PurchaseOrderEvent.id.desc()",
    )
    receipts: Mapped[list[GoodsReceipt]] = relationship(
        back_populates="purchase_order",
        cascade="all, delete-orphan",
        order_by="GoodsReceipt.received_at.desc(), GoodsReceipt.id.desc()",
    )


class PurchaseOrderLine(Base):
    """Per-product line in a PurchaseOrder with exact unit-conversion conservation constraints."""

    __tablename__ = "purchase_order_lines"
    __table_args__ = (
        UniqueConstraint("purchase_order_id", "product_id", name="uq_po_lines_po_prod"),
        CheckConstraint("unit_conversion_factor >= 1", name="ck_po_lines_conv_pos"),
        CheckConstraint("ordered_purchase_qty >= 1", name="ck_po_lines_ord_purch_pos"),
        CheckConstraint(
            "ordered_base_qty = ordered_purchase_qty * unit_conversion_factor",
            name="ck_po_lines_conv_math",
        ),
        CheckConstraint("po_unit_price_purchase >= 0", name="ck_po_lines_price_purch_nonneg"),
        CheckConstraint("po_unit_cost_base >= 0", name="ck_po_lines_cost_base_nonneg"),
        CheckConstraint("line_ordered_amount >= 0", name="ck_po_lines_amt_nonneg"),
        CheckConstraint("lead_time_days_snapshot >= 0", name="ck_po_lines_lead_nonneg"),
        CheckConstraint("moq_purchase_units_snapshot >= 1", name="ck_po_lines_moq_pos"),
        CheckConstraint("received_accepted_base_qty >= 0", name="ck_po_lines_recv_nonneg"),
        CheckConstraint("damaged_at_receipt_base_qty >= 0", name="ck_po_lines_dmg_nonneg"),
        CheckConstraint("shortage_at_receipt_base_qty >= 0", name="ck_po_lines_short_nonneg"),
        CheckConstraint("closed_unfulfilled_base_qty >= 0", name="ck_po_lines_closed_nonneg"),
        CheckConstraint("remaining_base_qty >= 0", name="ck_po_lines_rem_nonneg"),
        CheckConstraint(
            "received_accepted_base_qty + closed_unfulfilled_base_qty + remaining_base_qty = ordered_base_qty",
            name="ck_po_lines_conservation",
        ),
        CheckConstraint(
            "returned_to_vendor_base_qty >= 0 AND returned_to_vendor_base_qty <= received_accepted_base_qty",
            name="ck_po_lines_returned_bounds",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    purchase_order_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("purchase_orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    supplier_term_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("supplier_product_terms.id", ondelete="SET NULL"),
        nullable=True,
    )
    purchase_unit: Mapped[str] = mapped_column(String(32), nullable=False)
    base_stock_unit: Mapped[str] = mapped_column(String(32), nullable=False)
    unit_conversion_factor: Mapped[int] = mapped_column(Integer, nullable=False)
    ordered_purchase_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    ordered_base_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    po_unit_price_purchase: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    po_unit_cost_base: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    line_ordered_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    lead_time_days_snapshot: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    moq_purchase_units_snapshot: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    received_accepted_base_qty: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    damaged_at_receipt_base_qty: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    shortage_at_receipt_base_qty: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    closed_unfulfilled_base_qty: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    remaining_base_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    returned_to_vendor_base_qty: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    line_note: Mapped[str | None] = mapped_column(String(300), nullable=True)

    purchase_order: Mapped[PurchaseOrder] = relationship(back_populates="lines")


class PurchaseOrderEvent(Base):
    """Immutable audit log event on a PurchaseOrder."""

    __tablename__ = "purchase_order_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('CREATED_DRAFT', 'SUBMITTED', 'APPROVED', 'RECEIPT_POSTED', 'VENDOR_RETURN_POSTED', 'REMAINING_CLOSED', 'CANCELLED')",
            name="ck_po_events_type",
        ),
        Index("ix_po_events_po_created", "purchase_order_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    purchase_order_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("purchase_orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    to_status: Mapped[str] = mapped_column(String(24), nullable=False)
    reference_code: Mapped[str | None] = mapped_column(String(48), nullable=True)
    note: Mapped[str] = mapped_column(String(500), nullable=False)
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

    purchase_order: Mapped[PurchaseOrder] = relationship(back_populates="events")


class GoodsReceipt(Base):
    """Immutable posted supplier Goods Receipt (PNM-...) linked 1:1 with StockLedgerEntry & PurchaseCostSnapshot."""

    __tablename__ = "goods_receipts"
    __table_args__ = (
        UniqueConstraint("source_namespace", "receipt_code", name="uq_goods_receipts_ns_code"),
        Index(
            "uq_goods_receipts_po_idemp",
            "purchase_order_id",
            "idempotency_key",
            unique=True,
            postgresql_where=sa.text("idempotency_key IS NOT NULL"),
        ),
        CheckConstraint("status IN ('POSTED')", name="ck_goods_receipts_status"),
        CheckConstraint("total_accepted_base_qty >= 0", name="ck_goods_receipts_acc_nonneg"),
        CheckConstraint("total_damaged_base_qty >= 0", name="ck_goods_receipts_dmg_nonneg"),
        CheckConstraint("total_shortage_base_qty >= 0", name="ck_goods_receipts_short_nonneg"),
        CheckConstraint(
            "total_accepted_base_qty + total_damaged_base_qty + total_shortage_base_qty > 0",
            name="ck_goods_receipts_any_pos",
        ),
        CheckConstraint(
            "total_actual_cost_amount >= 0",
            name="ck_goods_receipts_cost_nonneg",
        ),
        CheckConstraint(
            "payment_settlement_status IN ('UNPAID', 'PARTIALLY_PAID', 'PAID', 'UNTRACKED_NO_AP_SCOPE')",
            name="ck_goods_receipts_payment_settlement_status",
        ),
        CheckConstraint("paid_amount_vnd >= 0", name="ck_goods_receipts_paid_nonneg"),
        CheckConstraint(
            "returned_credit_amount_vnd >= 0",
            name="ck_goods_receipts_returned_credit_nonneg",
        ),
        Index("ix_goods_receipts_ns_po_recv", "source_namespace", "purchase_order_id", "received_at"),
        Index("ix_goods_receipts_ns_loc_recv", "source_namespace", "destination_location_id", "received_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    receipt_code: Mapped[str] = mapped_column(String(40), nullable=False)
    purchase_order_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("purchase_orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    supplier_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("suppliers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    destination_location_id: Mapped[int] = mapped_column(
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
    supplier_delivery_ref: Mapped[str | None] = mapped_column(String(80), nullable=True)
    total_accepted_base_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_damaged_base_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_shortage_base_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_actual_cost_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False,
        default=Decimal("0.00"),
    )
    payment_settlement_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="UNTRACKED_NO_AP_SCOPE",
        server_default=sa.text("'UNTRACKED_NO_AP_SCOPE'"),
    )
    paid_amount_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=sa.text("0"),
    )
    returned_credit_amount_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=sa.text("0"),
    )
    payment_due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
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
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )

    purchase_order: Mapped[PurchaseOrder] = relationship(back_populates="receipts")
    lines: Mapped[list[GoodsReceiptLine]] = relationship(
        back_populates="receipt",
        cascade="all, delete-orphan",
        order_by="GoodsReceiptLine.id.asc()",
    )
    vendor_returns: Mapped[list[PurchaseVendorReturn]] = relationship(
        back_populates="goods_receipt",
        order_by="PurchaseVendorReturn.returned_at.desc(), PurchaseVendorReturn.id.desc()",
    )
    disbursements: Mapped[list[SupplierPaymentDisbursement]] = relationship(
        back_populates="goods_receipt",
        cascade="all, delete-orphan",
        order_by="SupplierPaymentDisbursement.paid_at.desc(), SupplierPaymentDisbursement.id.desc()",
    )


class GoodsReceiptLine(Base):
    """Per-product line inside a posted GoodsReceipt with actual unit cost & discrepancy tracking."""

    __tablename__ = "goods_receipt_lines"
    __table_args__ = (
        UniqueConstraint("goods_receipt_id", "product_id", name="uq_grn_lines_grn_prod"),
        CheckConstraint("unit_conversion_factor >= 1", name="ck_grn_lines_conv_pos"),
        CheckConstraint("accepted_base_qty >= 0", name="ck_grn_lines_acc_nonneg"),
        CheckConstraint("damaged_base_qty >= 0", name="ck_grn_lines_dmg_nonneg"),
        CheckConstraint("shortage_base_qty >= 0", name="ck_grn_lines_short_nonneg"),
        CheckConstraint(
            "accepted_base_qty + damaged_base_qty + shortage_base_qty > 0",
            name="ck_grn_lines_any_pos",
        ),
        CheckConstraint(
            "close_discrepancy_qty >= 0 AND close_discrepancy_qty <= damaged_base_qty + shortage_base_qty",
            name="ck_grn_lines_close_disc_bounds",
        ),
        CheckConstraint(
            "returned_base_qty >= 0 AND returned_base_qty <= accepted_base_qty",
            name="ck_grn_lines_returned_bounds",
        ),
        CheckConstraint(
            "po_unit_cost_base_snapshot >= 0",
            name="ck_grn_lines_po_cost_nonneg",
        ),
        CheckConstraint(
            "actual_unit_price_purchase >= 0",
            name="ck_grn_lines_actual_purch_nonneg",
        ),
        CheckConstraint(
            "landed_extra_cost_amount >= 0",
            name="ck_grn_lines_landed_nonneg",
        ),
        CheckConstraint(
            "actual_unit_cost_base >= 0",
            name="ck_grn_lines_actual_base_nonneg",
        ),
        CheckConstraint(
            "actual_line_total_cost >= 0",
            name="ck_grn_lines_total_cost_nonneg",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    goods_receipt_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("goods_receipts.id", ondelete="CASCADE"),
        nullable=False,
    )
    purchase_order_line_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("purchase_order_lines.id", ondelete="RESTRICT"),
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    purchase_unit: Mapped[str] = mapped_column(String(32), nullable=False)
    base_stock_unit: Mapped[str] = mapped_column(String(32), nullable=False)
    unit_conversion_factor: Mapped[int] = mapped_column(Integer, nullable=False)
    accepted_base_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    damaged_base_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    shortage_base_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    close_discrepancy_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    returned_base_qty: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    po_unit_cost_base_snapshot: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    actual_unit_price_purchase: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    landed_extra_cost_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False,
        default=Decimal("0.00"),
    )
    actual_unit_cost_base: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    actual_line_total_cost: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    discrepancy_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    ledger_entry_public_id: Mapped[str | None] = mapped_column(String(32), nullable=True)

    receipt: Mapped[GoodsReceipt] = relationship(back_populates="lines")


class PurchaseVendorReturn(Base):
    """Return to vendor (THN-...) posted against an immutable GoodsReceipt."""

    __tablename__ = "purchase_vendor_returns"
    __table_args__ = (
        UniqueConstraint("source_namespace", "return_code", name="uq_vendor_returns_ns_code"),
        Index(
            "uq_vendor_returns_grn_idemp",
            "goods_receipt_id",
            "idempotency_key",
            unique=True,
            postgresql_where=sa.text("idempotency_key IS NOT NULL"),
        ),
        CheckConstraint("status IN ('POSTED')", name="ck_vendor_returns_status"),
        CheckConstraint("total_returned_base_qty > 0", name="ck_vendor_returns_qty_pos"),
        CheckConstraint(
            "total_reversed_cost_amount >= 0",
            name="ck_vendor_returns_cost_nonneg",
        ),
        CheckConstraint(
            "payment_settlement_status IN ('UNTRACKED_NO_AP_SCOPE')",
            name="ck_vendor_returns_payment_untracked",
        ),
        Index("ix_vendor_returns_ns_grn", "source_namespace", "goods_receipt_id", "returned_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    return_code: Mapped[str] = mapped_column(String(40), nullable=False)
    goods_receipt_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("goods_receipts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    purchase_order_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("purchase_orders.id", ondelete="RESTRICT"),
        nullable=False,
    )
    supplier_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("suppliers.id", ondelete="RESTRICT"),
        nullable=False,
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
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    total_returned_base_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    total_reversed_cost_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    payment_settlement_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="UNTRACKED_NO_AP_SCOPE",
        server_default=sa.text("'UNTRACKED_NO_AP_SCOPE'"),
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_by_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    returned_at: Mapped[datetime] = mapped_column(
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

    goods_receipt: Mapped[GoodsReceipt] = relationship(back_populates="vendor_returns")
    lines: Mapped[list[PurchaseVendorReturnLine]] = relationship(
        back_populates="vendor_return",
        cascade="all, delete-orphan",
        order_by="PurchaseVendorReturnLine.id.asc()",
    )


class PurchaseVendorReturnLine(Base):
    """Per-product line returned to a supplier: receipt price credited, and stock value that really left."""

    __tablename__ = "purchase_vendor_return_lines"
    __table_args__ = (
        UniqueConstraint("vendor_return_id", "product_id", name="uq_vret_lines_ret_prod"),
        CheckConstraint("return_base_qty > 0", name="ck_vret_lines_qty_pos"),
        CheckConstraint("unit_cost_base >= 0", name="ck_vret_lines_cost_nonneg"),
        CheckConstraint("reversed_cost_amount >= 0", name="ck_vret_lines_amt_nonneg"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    vendor_return_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("purchase_vendor_returns.id", ondelete="CASCADE"),
        nullable=False,
    )
    goods_receipt_line_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("goods_receipt_lines.id", ondelete="RESTRICT"),
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    return_base_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost_base: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    reversed_cost_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    # NULL only on returns posted before migration 20261231_0064.
    inventory_value_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    cost_difference_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    line_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    ledger_entry_public_id: Mapped[str] = mapped_column(String(32), nullable=False)

    vendor_return: Mapped[PurchaseVendorReturn] = relationship(back_populates="lines")


class PurchaseCostSnapshot(Base):
    """Immutable verified purchase-receipt & vendor-return cost snapshot trail."""

    __tablename__ = "purchase_cost_snapshots"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('RECEIPT_COSTED', 'VENDOR_RETURN_COST_REVERSAL')",
            name="ck_pcs_event_type",
        ),
        CheckConstraint("quantity_delta_base <> 0", name="ck_pcs_qty_delta_nonzero"),
        CheckConstraint("unit_cost_base >= 0", name="ck_pcs_unit_cost_nonneg"),
        CheckConstraint("verified_costed_qty_after >= 0", name="ck_pcs_qty_after_nonneg"),
        CheckConstraint("verified_cost_pool_after >= 0", name="ck_pcs_pool_after_nonneg"),
        CheckConstraint(
            "cost_basis_status IN ('VERIFIED_RECEIPT_COST')",
            name="ck_pcs_cost_basis_verified",
        ),
        Index(
            "ix_pcs_ns_loc_prod_occurred",
            "source_namespace",
            "location_id",
            "product_id",
            "occurred_at",
            "id",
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
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    supplier_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("suppliers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    purchase_order_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("purchase_orders.id", ondelete="RESTRICT"),
        nullable=False,
    )
    goods_receipt_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("goods_receipts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_doc_code: Mapped[str] = mapped_column(String(48), nullable=False)
    quantity_delta_base: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_cost_base: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    line_total_cost_delta: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    weighted_avg_verified_cost_after: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 4),
        nullable=True,
    )
    verified_costed_qty_after: Mapped[int] = mapped_column(Integer, nullable=False)
    verified_cost_pool_after: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    cost_basis_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="VERIFIED_RECEIPT_COST",
        server_default=sa.text("'VERIFIED_RECEIPT_COST'"),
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


class SupplierPaymentDisbursement(Base):
    """Cash outflow voucher paid to a supplier (Phiếu Chi Nhà Cung Cấp) or refund received back."""

    __tablename__ = "supplier_payment_disbursements"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "disbursement_code",
            name="uq_spay_ns_code",
        ),
        Index(
            "uq_spay_ns_idemp",
            "source_namespace",
            "idempotency_key",
            unique=True,
            postgresql_where=sa.text("idempotency_key IS NOT NULL"),
        ),
        CheckConstraint(
            "entry_type IN ('DISBURSEMENT', 'VENDOR_REFUND')",
            name="ck_spay_entry_type",
        ),
        CheckConstraint(
            "payment_method IN ('BANK_TRANSFER', 'CASH')",
            name="ck_spay_payment_method",
        ),
        CheckConstraint("amount_vnd > 0", name="ck_spay_amount_pos"),
        Index("ix_spay_ns_paid_at", "source_namespace", "paid_at"),
        Index("ix_spay_ns_loc_paid_at", "source_namespace", "location_id", "paid_at"),
        Index("ix_spay_grn_id", "goods_receipt_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    disbursement_code: Mapped[str] = mapped_column(String(40), nullable=False)
    supplier_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("suppliers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    goods_receipt_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("goods_receipts.id", ondelete="CASCADE"),
        nullable=True,
    )
    purchase_order_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("purchase_orders.id", ondelete="SET NULL"),
        nullable=True,
    )
    location_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    entry_type: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="DISBURSEMENT",
    )
    payment_method: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="BANK_TRANSFER",
    )
    amount_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    reference_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    paid_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    recorded_by_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )

    goods_receipt: Mapped[GoodsReceipt | None] = relationship(back_populates="disbursements")
