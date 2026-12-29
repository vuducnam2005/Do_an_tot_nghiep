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
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SalesImportBatch(Base):
    """Operational metadata and audit summary for each CSV sales preview/import batch."""

    __tablename__ = "sales_import_batches"
    __table_args__ = (
        CheckConstraint(
            "data_classification IN ('REAL_DATA', 'DEMO_SYNTHETIC_DATA', 'EXTERNAL_RESEARCH_DATA')",
            name="ck_sales_import_batches_classification",
        ),
        CheckConstraint(
            "import_status IN ('PREVIEW_VALID', 'PREVIEW_INVALID', 'QUEUED', 'COMMITTING', 'COMMITTED', 'FAILED_COMMIT')",
            name="ck_sales_import_batches_import_status",
        ),
        CheckConstraint(
            "publish_status IN ('NOT_STARTED', 'PENDING', 'PUBLISHING', 'PUBLISHED', 'FAILED_PUBLISH')",
            name="ck_sales_import_batches_publish_status",
        ),
        CheckConstraint(
            "file_format IN ('CSV', 'XLSX')",
            name="ck_sales_import_batches_format",
        ),
        CheckConstraint(
            "formula_policy IN ('REJECT', 'CACHED_VALUE_ONLY')",
            name="ck_sales_import_batches_formula",
        ),
        CheckConstraint("file_size_bytes > 0", name="ck_sales_import_batches_size_pos"),
        Index("ix_sales_import_batches_created_at_id", "created_at", "id"),
        Index("ix_sales_import_batches_ns_checksum", "source_namespace", "file_checksum_sha256"),
        Index("ix_sales_import_batches_user_created", "created_by_user_id", "created_at"),
        Index("ix_sales_import_batches_group_id", "batch_group_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    source_profile: Mapped[str] = mapped_column(String(64), nullable=False)
    data_classification: Mapped[str] = mapped_column(String(32), nullable=False)
    provenance_confirmed_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    currency: Mapped[str] = mapped_column(String(16), nullable=False, default="VND")
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_artifact_relpath: Mapped[str] = mapped_column(String(512), nullable=False)

    import_status: Mapped[str] = mapped_column(String(32), nullable=False)
    publish_status: Mapped[str] = mapped_column(String(32), nullable=False, default="NOT_STARTED")
    file_format: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="CSV",
        server_default=sa.text("'CSV'"),
    )
    selected_sheet_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    formula_policy: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="REJECT",
        server_default=sa.text("'REJECT'"),
    )
    mapping_profile_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("sales_import_mapping_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    applied_mapping_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    batch_group_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    default_location_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="SET NULL"),
        nullable=True,
    )

    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    warning_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_orders_in_file: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    new_orders_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_orders_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    conflict_orders_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    inserted_orders_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    inserted_items_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped_duplicate_orders_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    preview_sample_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    warnings_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)

    bronze_batch_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    silver_run_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    gold_run_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    snapshot_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    snapshot_watermark: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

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
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    errors: Mapped[list[SalesImportError]] = relationship(
        back_populates="batch",
        cascade="all, delete-orphan",
    )
    jobs: Mapped[list[SalesImportJob]] = relationship(
        back_populates="batch",
        cascade="all, delete-orphan",
    )
    orders: Mapped[list[SalesOrder]] = relationship(back_populates="import_batch")


class SalesImportError(Base):
    """Sanitized per-row validation or order-conflict detail for an import batch."""

    __tablename__ = "sales_import_errors"
    __table_args__ = (
        CheckConstraint("row_number >= 1", name="ck_sales_import_errors_row_pos"),
        Index("ix_sales_import_errors_batch_row", "batch_id", "row_number", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    batch_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("sales_import_batches.id", ondelete="CASCADE"),
        nullable=False,
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    field_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    order_id_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    product_id_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)

    batch: Mapped[SalesImportBatch] = relationship(back_populates="errors")


class SalesOrder(Base):
    """Committed retail sales order header stored in PostgreSQL."""

    __tablename__ = "sales_orders"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "external_order_id",
            name="uq_sales_orders_namespace_external_id",
        ),
        CheckConstraint("item_count > 0", name="ck_sales_orders_item_count_pos"),
        CheckConstraint("total_quantity > 0", name="ck_sales_orders_total_qty_pos"),
        CheckConstraint("total_revenue >= 0", name="ck_sales_orders_total_rev_nonneg"),
        CheckConstraint(
            "branch_attribution_basis IN ('EXPLICIT_ORDER', 'OPERATIONAL_POS', "
            "'CHANNEL_MAPPING', 'HISTORICAL_SYNTHETIC_SPLIT', 'UNMAPPED')",
            name="ck_sales_orders_branch_attribution",
        ),
        Index("ix_sales_orders_date_id", "order_date", "id"),
        Index("ix_sales_orders_channel_date", "channel", "order_date"),
        Index("ix_sales_orders_import_batch_id", "import_batch_id"),
        Index("ix_sales_orders_ns_loc_date", "source_namespace", "location_id", "order_date"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    external_order_id: Mapped[str] = mapped_column(String(128), nullable=False)
    order_date: Mapped[date] = mapped_column(Date, nullable=False)
    channel: Mapped[str] = mapped_column(String(120), nullable=False)
    location_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="RESTRICT"),
        nullable=True,
    )
    branch_attribution_basis: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="UNMAPPED",
        server_default=sa.text("'UNMAPPED'"),
    )
    currency: Mapped[str] = mapped_column(String(16), nullable=False)
    data_classification: Mapped[str] = mapped_column(String(32), nullable=False)
    item_count: Mapped[int] = mapped_column(Integer, nullable=False)
    total_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    total_revenue: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    content_hash_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    import_batch_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("sales_import_batches.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )

    import_batch: Mapped[SalesImportBatch] = relationship(back_populates="orders")
    items: Mapped[list[SalesOrderItem]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="SalesOrderItem.source_row_number",
    )


class SalesOrderItem(Base):
    """Committed retail sales order line item preserving historical SKU name/price."""

    __tablename__ = "sales_order_items"
    __table_args__ = (
        UniqueConstraint(
            "order_id",
            "product_id",
            name="uq_sales_order_items_order_product",
        ),
        CheckConstraint("quantity > 0", name="ck_sales_order_items_qty_pos"),
        CheckConstraint("unit_price >= 0", name="ck_sales_order_items_price_nonneg"),
        CheckConstraint("line_revenue >= 0", name="ck_sales_order_items_rev_nonneg"),
        CheckConstraint("source_row_number >= 2", name="ck_sales_order_items_row_ge_2"),
        CheckConstraint(
            "unit_cost_snapshot IS NULL OR unit_cost_snapshot >= 0",
            name="ck_sales_order_items_cost_nonneg",
        ),
        CheckConstraint(
            "line_cogs IS NULL OR line_cogs >= 0",
            name="ck_sales_order_items_cogs_nonneg",
        ),
        CheckConstraint(
            "cost_basis_source IN ('VERIFIED_LEDGER_WAC', 'CATALOG_REFERENCE_COST', 'UNVERIFIED_MISSING_COST')",
            name="ck_sales_order_items_cost_basis",
        ),
        Index("ix_sales_order_items_product_id", "product_id"),
        Index("ix_sales_order_items_product_name", "product_name"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("sales_orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[str] = mapped_column(String(128), nullable=False)
    product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(120), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    line_revenue: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    unit_cost_snapshot: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    line_cogs: Mapped[Decimal | None] = mapped_column(Numeric(18, 0), nullable=True)
    line_gross_profit: Mapped[Decimal | None] = mapped_column(Numeric(18, 0), nullable=True)
    cost_basis_source: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="UNVERIFIED_MISSING_COST",
        server_default=sa.text("'UNVERIFIED_MISSING_COST'"),
    )
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False)

    order: Mapped[SalesOrder] = relationship(back_populates="items")


class SalesImportJob(Base):
    """Durable background job tracking commit & Gold publish checkpoints."""

    __tablename__ = "sales_import_jobs"
    __table_args__ = (
        CheckConstraint(
            "job_type IN ('COMMIT_AND_PUBLISH', 'PUBLISH_ONLY')",
            name="ck_sales_import_jobs_type",
        ),
        CheckConstraint(
            "status IN ('QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED', 'CANCELLED')",
            name="ck_sales_import_jobs_status",
        ),
        CheckConstraint(
            "checkpoint IN ('ENQUEUED', 'DB_COMMITTED', 'SNAPSHOT_EXPORTED', 'GOLD_PUBLISHED')",
            name="ck_sales_import_jobs_checkpoint",
        ),
        Index("ix_sales_import_jobs_status_lease_created", "status", "lease_expires_at", "created_at"),
        Index(
            "uq_sales_import_jobs_active_batch",
            "batch_id",
            unique=True,
            postgresql_where=sa.text("status IN ('QUEUED', 'RUNNING')"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    batch_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("sales_import_batches.id", ondelete="CASCADE"),
        nullable=False,
    )
    job_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="QUEUED")
    checkpoint: Mapped[str] = mapped_column(String(32), nullable=False, default="ENQUEUED")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    worker_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lease_token: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    snapshot_watermark: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    db_committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )

    batch: Mapped[SalesImportBatch] = relationship(back_populates="jobs")


class SalesPublishState(Base):
    """Per-scope monotonic watermark and fencing lease for serialized Gold publication."""

    __tablename__ = "sales_publish_state"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "currency",
            "data_classification",
            name="uq_sales_publish_state_scope",
        ),
        CheckConstraint("data_version >= 0", name="ck_sales_publish_state_data_ver"),
        CheckConstraint("published_version >= 0", name="ck_sales_publish_state_pub_ver"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    currency: Mapped[str] = mapped_column(String(16), nullable=False)
    data_classification: Mapped[str] = mapped_column(String(32), nullable=False)
    data_version: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    published_version: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    published_gold_run_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    published_snapshot_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    active_publisher_lease_token: Mapped[str | None] = mapped_column(String(64), nullable=True)
    active_publisher_lease_expires_at: Mapped[datetime | None] = mapped_column(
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


class SalesImportMappingProfile(Base):
    """Saved per-source column mapping and Excel import policy template."""

    __tablename__ = "sales_import_mapping_profiles"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "profile_name",
            name="uq_sales_mapping_profiles_ns_name",
        ),
        CheckConstraint(
            "file_format IN ('CSV', 'XLSX')",
            name="ck_sales_mapping_profiles_format",
        ),
        CheckConstraint(
            "formula_policy IN ('REJECT', 'CACHED_VALUE_ONLY')",
            name="ck_sales_mapping_profiles_formula",
        ),
        Index("ix_sales_mapping_profiles_ns_updated", "source_namespace", "updated_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    source_profile: Mapped[str] = mapped_column(String(64), nullable=False)
    profile_name: Mapped[str] = mapped_column(String(120), nullable=False)
    file_format: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="CSV",
        server_default=sa.text("'CSV'"),
    )
    sheet_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    formula_policy: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="REJECT",
        server_default=sa.text("'REJECT'"),
    )
    column_mapping_json: Mapped[str] = mapped_column(Text, nullable=False)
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


class OperationalSaleOrder(Base):
    """Operational POS / store sale order separated from historical CSV/XLSX imports."""

    __tablename__ = "operational_sale_orders"
    __table_args__ = (
        UniqueConstraint("source_namespace", "sale_code", name="uq_op_sales_ns_code"),
        Index(
            "uq_op_sales_ns_create_idem",
            "source_namespace",
            "create_idempotency_key",
            unique=True,
            postgresql_where=sa.text("create_idempotency_key IS NOT NULL"),
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'CONFIRMED', 'CANCELLED')",
            name="ck_op_sales_status",
        ),
        CheckConstraint("currency IN ('VND')", name="ck_op_sales_currency_vnd"),
        CheckConstraint(
            "customer_mode IN ('ANONYMOUS', 'EXTERNAL_REF')",
            name="ck_op_sales_customer_mode",
        ),
        CheckConstraint(
            "(customer_mode = 'ANONYMOUS' AND external_customer_ref IS NULL) "
            "OR (customer_mode = 'EXTERNAL_REF' AND external_customer_ref IS NOT NULL)",
            name="ck_op_sales_customer_ref_consistency",
        ),
        CheckConstraint(
            "order_discount_type IN ('NONE', 'PERCENT', 'FIXED_AMOUNT')",
            name="ck_op_sales_order_disc_type",
        ),
        CheckConstraint("order_discount_value >= 0", name="ck_op_sales_order_disc_val_nonneg"),
        CheckConstraint(
            "tax_mode IN ('TAX_EXEMPT_OR_EXCLUDED', 'VAT_EXCLUSIVE')",
            name="ck_op_sales_tax_mode",
        ),
        CheckConstraint(
            "tax_rate_pct >= 0 AND tax_rate_pct <= 20",
            name="ck_op_sales_tax_rate_bounds",
        ),
        CheckConstraint(
            "(tax_mode = 'TAX_EXEMPT_OR_EXCLUDED' AND tax_rate_pct = 0 AND tax_amount = 0) "
            "OR (tax_mode = 'VAT_EXCLUSIVE')",
            name="ck_op_sales_tax_consistency",
        ),
        CheckConstraint(
            "rounding_policy IN ('VND_INTEGER_HALF_UP')",
            name="ck_op_sales_rounding_policy",
        ),
        CheckConstraint("subtotal_amount >= 0", name="ck_op_sales_subtotal_nonneg"),
        CheckConstraint("line_discount_total_amount >= 0", name="ck_op_sales_line_disc_nonneg"),
        CheckConstraint("order_discount_amount >= 0", name="ck_op_sales_ord_disc_amt_nonneg"),
        CheckConstraint(
            "total_discount_amount = line_discount_total_amount + order_discount_amount",
            name="ck_op_sales_tot_disc_math",
        ),
        CheckConstraint(
            "total_discount_amount <= subtotal_amount",
            name="ck_op_sales_disc_le_subtotal",
        ),
        CheckConstraint(
            "net_revenue_amount = subtotal_amount - total_discount_amount",
            name="ck_op_sales_net_rev_math",
        ),
        CheckConstraint("tax_amount >= 0", name="ck_op_sales_tax_amt_nonneg"),
        CheckConstraint(
            "grand_total_amount = net_revenue_amount + tax_amount",
            name="ck_op_sales_grand_total_math",
        ),
        CheckConstraint(
            "payment_method IN ('CASH_MANUAL', 'BANK_TRANSFER_MANUAL', 'CARD_POS_MANUAL', 'EWALLET_MANUAL')",
            name="ck_op_sales_payment_method",
        ),
        CheckConstraint(
            "payment_status IN ('UNPAID_MANUAL', 'PAID_MANUAL')",
            name="ck_op_sales_payment_status",
        ),
        CheckConstraint(
            "payment_execution_mode IN ('MANUAL_RECORD_ONLY_NO_LIVE_BANK')",
            name="ck_op_sales_payment_no_live_bank",
        ),
        CheckConstraint(
            "cash_received_amount IS NULL OR cash_received_amount >= 0",
            name="ck_op_sales_cash_recv_nonneg",
        ),
        CheckConstraint(
            "change_due_amount IS NULL OR change_due_amount >= 0",
            name="ck_op_sales_change_due_nonneg",
        ),
        CheckConstraint("total_items_count >= 1", name="ck_op_sales_items_pos"),
        CheckConstraint("total_quantity_sold >= 1", name="ck_op_sales_qty_pos"),
        CheckConstraint("total_issued_base_qty >= 1", name="ck_op_sales_base_qty_pos"),
        CheckConstraint(
            "publish_status IN ('NOT_APPLICABLE', 'PENDING', 'PUBLISHING', 'PUBLISHED', 'FAILED_PUBLISH')",
            name="ck_op_sales_publish_status",
        ),
        Index("ix_op_sales_ns_status_date", "source_namespace", "status", "sale_date", "id"),
        Index("ix_op_sales_ns_loc_status", "source_namespace", "location_id", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    sale_code: Mapped[str] = mapped_column(String(40), nullable=False)
    location_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    sales_channel_snapshot: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="DRAFT",
        server_default=sa.text("'DRAFT'"),
    )
    sale_date: Mapped[date] = mapped_column(Date, nullable=False)
    currency: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="VND",
        server_default=sa.text("'VND'"),
    )

    customer_mode: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="ANONYMOUS",
        server_default=sa.text("'ANONYMOUS'"),
    )
    external_customer_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    customer_display_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    external_campaign_code: Mapped[str | None] = mapped_column(String(64), nullable=True)

    order_discount_type: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="NONE",
        server_default=sa.text("'NONE'"),
    )
    order_discount_value: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=sa.text("0"),
    )
    tax_mode: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="TAX_EXEMPT_OR_EXCLUDED",
        server_default=sa.text("'TAX_EXEMPT_OR_EXCLUDED'"),
    )
    tax_rate_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=sa.text("0"),
    )
    rounding_policy: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="VND_INTEGER_HALF_UP",
        server_default=sa.text("'VND_INTEGER_HALF_UP'"),
    )

    subtotal_amount: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    line_discount_total_amount: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    order_discount_amount: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    total_discount_amount: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    net_revenue_amount: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    grand_total_amount: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)

    payment_method: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="CASH_MANUAL",
        server_default=sa.text("'CASH_MANUAL'"),
    )
    payment_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="PAID_MANUAL",
        server_default=sa.text("'PAID_MANUAL'"),
    )
    payment_execution_mode: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="MANUAL_RECORD_ONLY_NO_LIVE_BANK",
        server_default=sa.text("'MANUAL_RECORD_ONLY_NO_LIVE_BANK'"),
    )
    cash_received_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 0), nullable=True)
    change_due_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 0), nullable=True)
    manual_payment_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)

    total_items_count: Mapped[int] = mapped_column(Integer, nullable=False)
    total_quantity_sold: Mapped[int] = mapped_column(Integer, nullable=False)
    total_issued_base_qty: Mapped[int] = mapped_column(Integer, nullable=False)

    create_idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    create_payload_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    confirm_idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)

    linked_sales_order_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("sales_orders.id", ondelete="RESTRICT"),
        nullable=True,
        unique=True,
    )
    linked_import_batch_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("sales_import_batches.id", ondelete="RESTRICT"),
        nullable=True,
        unique=True,
    )
    publish_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="NOT_APPLICABLE",
        server_default=sa.text("'NOT_APPLICABLE'"),
    )

    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)

    created_by_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    confirmed_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    cancelled_by_user_id: Mapped[int | None] = mapped_column(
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
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stock_issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )

    lines: Mapped[list[OperationalSaleLine]] = relationship(
        back_populates="sale_order",
        cascade="all, delete-orphan",
        order_by="OperationalSaleLine.line_number.asc(), OperationalSaleLine.id.asc()",
    )
    events: Mapped[list[OperationalSaleEvent]] = relationship(
        back_populates="sale_order",
        cascade="all, delete-orphan",
        order_by="OperationalSaleEvent.created_at.desc(), OperationalSaleEvent.id.desc()",
    )


class OperationalSaleLine(Base):
    """Per-product line item of an operational sale preserving store/product/price snapshot."""

    __tablename__ = "operational_sale_lines"
    __table_args__ = (
        UniqueConstraint("operational_sale_id", "product_id", name="uq_op_sale_lines_order_prod"),
        CheckConstraint("line_number >= 1", name="ck_op_sale_lines_num_pos"),
        CheckConstraint("unit_conversion_factor_snapshot >= 1", name="ck_op_sale_lines_conv_pos"),
        CheckConstraint("quantity_sold >= 1", name="ck_op_sale_lines_qty_pos"),
        CheckConstraint(
            "issued_base_qty = quantity_sold * unit_conversion_factor_snapshot",
            name="ck_op_sale_lines_conv_math",
        ),
        CheckConstraint(
            "price_source_snapshot IN ('LOCATION_PRICE_LIST', 'CHANNEL_PRICE_LIST', 'GLOBAL_PRICE_LIST', 'VARIANT_BASE', 'PRODUCT_BASE', 'MANUAL_OVERRIDE')",
            name="ck_op_sale_lines_price_source",
        ),
        CheckConstraint(
            "catalog_unit_price_snapshot IS NULL OR catalog_unit_price_snapshot >= 0",
            name="ck_op_sale_lines_cat_price_nonneg",
        ),
        CheckConstraint("unit_price_snapshot >= 0", name="ck_op_sale_lines_price_nonneg"),
        CheckConstraint(
            "line_subtotal_amount = quantity_sold * unit_price_snapshot",
            name="ck_op_sale_lines_subtotal_math",
        ),
        CheckConstraint(
            "line_discount_type IN ('NONE', 'PERCENT', 'FIXED_AMOUNT')",
            name="ck_op_sale_lines_disc_type",
        ),
        CheckConstraint("line_discount_value >= 0", name="ck_op_sale_lines_disc_val_nonneg"),
        CheckConstraint("line_discount_amount >= 0", name="ck_op_sale_lines_disc_amt_nonneg"),
        CheckConstraint("allocated_order_discount_amount >= 0", name="ck_op_sale_lines_ord_disc_nonneg"),
        CheckConstraint(
            "line_discount_amount + allocated_order_discount_amount <= line_subtotal_amount",
            name="ck_op_sale_lines_disc_le_sub",
        ),
        CheckConstraint(
            "line_net_revenue_amount = line_subtotal_amount - line_discount_amount - allocated_order_discount_amount",
            name="ck_op_sale_lines_net_rev_math",
        ),
        CheckConstraint("line_tax_amount >= 0", name="ck_op_sale_lines_tax_nonneg"),
        CheckConstraint(
            "line_grand_total_amount = line_net_revenue_amount + line_tax_amount",
            name="ck_op_sale_lines_grand_math",
        ),
        CheckConstraint(
            "cost_basis_status_at_issue IN ('NOT_ISSUED', 'VERIFIED_WEIGHTED_AVG', 'PARTIAL_OPENING_UNVERIFIED', 'UNVERIFIED_OPENING_ONLY')",
            name="ck_op_sale_lines_cost_status",
        ),
        CheckConstraint(
            "verified_unit_cost_at_issue IS NULL OR verified_unit_cost_at_issue >= 0",
            name="ck_op_sale_lines_cost_nonneg",
        ),
        Index("ix_op_sale_lines_order_id", "operational_sale_id"),
        Index("ix_op_sale_lines_product_id", "product_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    operational_sale_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("operational_sale_orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    variant_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("product_variants.id", ondelete="RESTRICT"),
        nullable=True,
    )

    external_product_id_snapshot: Mapped[str] = mapped_column(String(128), nullable=False)
    product_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    category_name_snapshot: Mapped[str] = mapped_column(String(120), nullable=False)
    variant_sku_snapshot: Mapped[str | None] = mapped_column(String(128), nullable=True)
    selling_unit_snapshot: Mapped[str] = mapped_column(String(32), nullable=False)
    base_stock_unit_snapshot: Mapped[str] = mapped_column(String(32), nullable=False)
    unit_conversion_factor_snapshot: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    price_source_snapshot: Mapped[str] = mapped_column(String(32), nullable=False)
    applied_price_list_name_snapshot: Mapped[str | None] = mapped_column(String(160), nullable=True)
    catalog_unit_price_snapshot: Mapped[Decimal | None] = mapped_column(Numeric(18, 0), nullable=True)
    unit_price_snapshot: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)

    quantity_sold: Mapped[int] = mapped_column(Integer, nullable=False)
    issued_base_qty: Mapped[int] = mapped_column(Integer, nullable=False)

    line_subtotal_amount: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    line_discount_type: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="NONE",
        server_default=sa.text("'NONE'"),
    )
    line_discount_value: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=sa.text("0"),
    )
    line_discount_amount: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    allocated_order_discount_amount: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    line_net_revenue_amount: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    line_tax_amount: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    line_grand_total_amount: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)

    cost_basis_status_at_issue: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="NOT_ISSUED",
        server_default=sa.text("'NOT_ISSUED'"),
    )
    verified_unit_cost_at_issue: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    ledger_entry_public_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)

    sale_order: Mapped[OperationalSaleOrder] = relationship(back_populates="lines")


class OperationalSaleEvent(Base):
    """Append-only audit trail for operational sale lifecycle transitions."""

    __tablename__ = "operational_sale_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('DRAFT_CREATED', 'DRAFT_UPDATED', 'CONFIRMED_AND_ISSUED', 'PUBLISH_REQUESTED', 'CANCELLED', 'CUSTOMER_RETURN_POSTED')",
            name="ck_op_sale_events_type",
        ),
        Index("ix_op_sale_events_order_created", "operational_sale_id", "created_at", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    operational_sale_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("operational_sale_orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    to_status: Mapped[str] = mapped_column(String(24), nullable=False)
    summary_vi: Mapped[str] = mapped_column(String(500), nullable=False)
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

    sale_order: Mapped[OperationalSaleOrder] = relationship(back_populates="events")


class OperationalSaleCollection(Base):
    """Money received for a sale confirmed as unpaid. Never edited: a mistake is undone by a second, negative receipt."""

    __tablename__ = "operational_sale_collections"
    __table_args__ = (
        UniqueConstraint("source_namespace", "collection_code", name="uq_op_sale_coll_code"),
        UniqueConstraint("reverses_id", name="uq_op_sale_coll_reverses"),
        UniqueConstraint("operational_sale_id", "idempotency_key", name="uq_op_sale_coll_idem"),
        CheckConstraint(
            "(reverses_id IS NULL AND amount > 0) OR (reverses_id IS NOT NULL AND amount < 0 AND note IS NOT NULL)",
            name="ck_op_sale_coll_sign",
        ),
        CheckConstraint(
            "payment_method IN ('CASH_MANUAL', 'BANK_TRANSFER_MANUAL', 'CARD_POS_MANUAL', 'EWALLET_MANUAL')",
            name="ck_op_sale_coll_method",
        ),
        Index("ix_op_sale_coll_loc_day", "source_namespace", "location_id", "collected_on"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    collection_code: Mapped[str] = mapped_column(String(40), nullable=False)
    operational_sale_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("operational_sale_orders.id", ondelete="RESTRICT"), nullable=False
    )
    location_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=False)
    collected_on: Mapped[date] = mapped_column(Date, nullable=False)  # Vietnam day on the server
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(32), nullable=False)
    payment_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    reverses_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("operational_sale_collections.id", ondelete="RESTRICT"), nullable=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by_user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )
