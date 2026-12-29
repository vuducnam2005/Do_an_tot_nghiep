from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
import secrets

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


class ProductCategory(Base):
    """Hierarchical retail category tree scoped by source_namespace."""

    __tablename__ = "product_categories"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "normalized_name",
            name="uq_product_categories_ns_norm_name",
        ),
        CheckConstraint(
            "parent_id IS NULL OR parent_id <> id",
            name="ck_product_categories_no_self_parent",
        ),
        Index("ix_product_categories_ns_active", "source_namespace", "is_active"),
        Index(
            "ix_product_categories_ns_parent",
            "source_namespace",
            "parent_id",
            "sort_order",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        unique=True,
        default=lambda: f"cat_{secrets.token_hex(8)}",
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(120), nullable=False)
    parent_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("product_categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sort_order: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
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

    parent: Mapped[ProductCategory | None] = relationship(
        remote_side="ProductCategory.id",
        back_populates="children",
    )
    children: Mapped[list[ProductCategory]] = relationship(back_populates="parent")
    products: Mapped[list[Product]] = relationship(back_populates="category")


class ProductImportBatch(Base):
    """Operational audit batch for two-step CSV product catalog & initial stock imports."""

    __tablename__ = "product_import_batches"
    __table_args__ = (
        CheckConstraint(
            "data_classification IN ('REAL_DATA', 'DEMO_SYNTHETIC_DATA', 'EXTERNAL_RESEARCH_DATA')",
            name="ck_product_import_batches_classification",
        ),
        CheckConstraint(
            "import_status IN ('PREVIEW_VALID', 'PREVIEW_INVALID', 'COMMITTED', 'FAILED_COMMIT')",
            name="ck_product_import_batches_status",
        ),
        CheckConstraint("file_size_bytes > 0", name="ck_product_import_batches_size_pos"),
        Index("ix_product_import_batches_created_at_id", "created_at", "id"),
        Index(
            "ix_product_import_batches_ns_checksum",
            "source_namespace",
            "file_checksum_sha256",
        ),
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

    import_status: Mapped[str] = mapped_column(String(32), nullable=False)
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    warning_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    new_products_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_products_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    conflict_products_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    inserted_products_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    repaired_products_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    skipped_duplicate_products_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    stock_initialized_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    normalized_payload_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    preview_sample_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    warnings_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)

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

    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    errors: Mapped[list[ProductImportError]] = relationship(
        back_populates="batch",
        cascade="all, delete-orphan",
        order_by="ProductImportError.row_number",
    )


class ProductImportError(Base):
    """Per-row validation or conflict detail recorded for a product CSV preview batch."""

    __tablename__ = "product_import_errors"
    __table_args__ = (
        CheckConstraint("row_number >= 1", name="ck_product_import_errors_row_pos"),
        Index("ix_product_import_errors_batch_row", "batch_id", "row_number", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    batch_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("product_import_batches.id", ondelete="CASCADE"),
        nullable=False,
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    field_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_code: Mapped[str] = mapped_column(String(64), nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    product_id_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)

    batch: Mapped[ProductImportBatch] = relationship(back_populates="errors")


class Product(Base):
    """Operational product catalog item scoped by source_namespace."""

    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "external_product_id",
            name="uq_products_ns_external_id",
        ),
        UniqueConstraint(
            "source_namespace",
            "product_code",
            name="uq_products_ns_product_code",
        ),
        CheckConstraint("product_code ~ '^SP[0-9]{4,}$'", name="ck_products_product_code_format"),
        CheckConstraint("status IN ('ACTIVE', 'INACTIVE')", name="ck_products_status"),
        CheckConstraint(
            "selling_price IS NULL OR selling_price >= 0",
            name="ck_products_selling_price_nonneg",
        ),
        CheckConstraint(
            "cost_price IS NULL OR cost_price >= 0",
            name="ck_products_cost_price_nonneg",
        ),
        CheckConstraint(
            "reorder_point IS NULL OR reorder_point >= 0",
            name="ck_products_reorder_point_nonneg",
        ),
        CheckConstraint(
            "data_classification IN ('REAL_DATA', 'DEMO_SYNTHETIC_DATA', 'EXTERNAL_RESEARCH_DATA')",
            name="ck_products_classification",
        ),
        CheckConstraint(
            "unit_conversion_factor > 0",
            name="ck_products_unit_conversion_pos",
        ),
        Index("ix_products_ns_status_name", "source_namespace", "status", "product_name"),
        Index("ix_products_ns_category", "source_namespace", "category_id"),
        Index("ix_products_ns_product_code", "source_namespace", "product_code"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    external_product_id: Mapped[str] = mapped_column(String(128), nullable=False)
    product_code: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default=sa.FetchedValue(),
    )
    product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    brand_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    barcode: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pack_spec: Mapped[str | None] = mapped_column(String(120), nullable=True)
    search_text_normalized: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default=sa.text("''"),
    )
    category_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("product_categories.id", ondelete="RESTRICT"),
        nullable=False,
    )
    unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    purchase_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    unit_conversion_factor: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        nullable=False,
        default=Decimal("1"),
        server_default=sa.text("1"),
    )
    # Goods of this product are refused on receipt unless every unit has a lot with an expiry date.
    expiry_required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa.text("false")
    )
    selling_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    cost_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(16), nullable=False, default="VND")
    reorder_point: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ACTIVE")
    data_classification: Mapped[str] = mapped_column(String(32), nullable=False)
    provenance_confirmed_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    last_import_batch_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("product_import_batches.id", ondelete="SET NULL"),
        nullable=True,
    )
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

    category: Mapped[ProductCategory] = relationship(back_populates="products")
    inventory: Mapped[InventoryItem | None] = relationship(
        back_populates="product",
        uselist=False,
        cascade="all, delete-orphan",
    )
    adjustments: Mapped[list[InventoryAdjustment]] = relationship(
        back_populates="product",
        order_by="InventoryAdjustment.created_at.desc(), InventoryAdjustment.id.desc()",
    )
    variants: Mapped[list[ProductVariant]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="ProductVariant.variant_sku.asc()",
    )


class InventoryItem(Base):
    """Current stock level for each product, isolated for row-level locking."""

    __tablename__ = "inventory_items"
    __table_args__ = (
        UniqueConstraint("product_id", name="uq_inventory_items_product_id"),
        CheckConstraint("on_hand_quantity >= 0", name="ck_inventory_items_qty_nonneg"),
        Index("ix_inventory_items_ns_qty", "source_namespace", "on_hand_quantity"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    on_hand_quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    last_adjusted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_adjusted_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )

    product: Mapped[Product] = relationship(back_populates="inventory")


class InventoryAdjustment(Base):
    """Append-only immutable audit log of every inventory change."""

    __tablename__ = "inventory_adjustments"
    __table_args__ = (
        CheckConstraint(
            "adjustment_type IN ('INITIAL_IMPORT', 'RESTOCK', 'CORRECTION', 'DAMAGE_LOSS', 'STOCKTAKE', 'IMPORT_SYNC', 'SNAPSHOT_IMPORT')",
            name="ck_inventory_adjustments_type",
        ),
        CheckConstraint("quantity_before >= 0", name="ck_inventory_adjustments_before_nonneg"),
        CheckConstraint("quantity_after >= 0", name="ck_inventory_adjustments_after_nonneg"),
        CheckConstraint(
            "quantity_after = quantity_before + quantity_delta",
            name="ck_inventory_adjustments_math",
        ),
        Index(
            "ix_inventory_adjustments_product_created",
            "product_id",
            "created_at",
            "id",
        ),
        Index(
            "uq_inventory_adjustments_idempotency",
            "source_namespace",
            "product_id",
            "idempotency_key",
            unique=True,
            postgresql_where=sa.text("idempotency_key IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
    )
    adjustment_type: Mapped[str] = mapped_column(String(32), nullable=False)
    quantity_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_before: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_after: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    adjusted_by_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    import_batch_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("product_import_batches.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )

    product: Mapped[Product] = relationship(back_populates="adjustments")


class InventoryImportBatch(Base):
    """Operational audit batch for two-step inventory snapshot CSV imports."""

    __tablename__ = "inventory_import_batches"
    __table_args__ = (
        CheckConstraint(
            "data_classification IN ('REAL_DATA', 'DEMO_SYNTHETIC_DATA', 'EXTERNAL_RESEARCH_DATA')",
            name="ck_inventory_import_batches_classification",
        ),
        CheckConstraint(
            "import_status IN ('PREVIEW_VALID', 'PREVIEW_INVALID', 'COMMITTED', 'FAILED_COMMIT')",
            name="ck_inventory_import_batches_status",
        ),
        CheckConstraint("file_size_bytes > 0", name="ck_inventory_import_batches_size_pos"),
        Index(
            "ix_inventory_import_batches_ns_checksum",
            "source_namespace",
            "file_checksum_sha256",
        ),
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
    import_status: Mapped[str] = mapped_column(String(32), nullable=False)

    snapshot_date_min: Mapped[date | None] = mapped_column(Date, nullable=True)
    snapshot_date_max: Mapped[date | None] = mapped_column(Date, nullable=True)
    locations_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    warning_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    new_snapshots_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_rows_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    conflict_rows_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_products_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    adjustments_created_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_quantity_in_file: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    normalized_payload_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    preview_sample_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    warnings_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)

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

    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class InventoryImportError(Base):
    """Per-row error item for inventory snapshot CSV validation/conflict checks."""

    __tablename__ = "inventory_import_errors"
    __table_args__ = (
        CheckConstraint("row_number >= 1", name="ck_inventory_import_errors_row_pos"),
        Index("ix_inventory_import_errors_batch_row", "batch_id", "row_number", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    batch_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("inventory_import_batches.id", ondelete="CASCADE"),
        nullable=False,
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    field_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_code: Mapped[str] = mapped_column(String(64), nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    product_id_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)


class InventoryLocationStock(Base):
    """Current latest stock snapshot per (product, location)."""

    __tablename__ = "inventory_location_stocks"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "product_id",
            "location",
            name="uq_inv_loc_stocks_ns_prod_loc",
        ),
        CheckConstraint("quantity_on_hand >= 0", name="ck_inv_loc_stocks_qty_nonneg"),
        CheckConstraint(
            "reorder_level IS NULL OR reorder_level >= 0",
            name="ck_inv_loc_stocks_reorder_nonneg",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    location: Mapped[str] = mapped_column(String(120), nullable=False)
    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False)
    quantity_on_hand: Mapped[int] = mapped_column(Integer, nullable=False)
    reorder_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    currency: Mapped[str] = mapped_column(String(16), nullable=False, default="VND")
    last_import_batch_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("inventory_import_batches.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class InventorySnapshotRecord(Base):
    """Historical snapshot entry per (snapshot_date, product, location) for duplicate/conflict idempotency."""

    __tablename__ = "inventory_snapshot_records"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "snapshot_date",
            "product_id",
            "location",
            name="uq_inv_snap_records_ns_date_prod_loc",
        ),
        CheckConstraint("quantity_on_hand >= 0", name="ck_inv_snap_records_qty_nonneg"),
        CheckConstraint(
            "reorder_level IS NULL OR reorder_level >= 0",
            name="ck_inv_snap_records_reorder_nonneg",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False)
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    location: Mapped[str] = mapped_column(String(120), nullable=False)
    quantity_on_hand: Mapped[int] = mapped_column(Integer, nullable=False)
    reorder_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    currency: Mapped[str] = mapped_column(String(16), nullable=False, default="VND")
    import_batch_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("inventory_import_batches.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )



class ProductVariant(Base):
    """Explicit sellable product variant with stable public_id and unit conversion."""

    __tablename__ = "product_variants"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "variant_sku",
            name="uq_product_variants_ns_sku",
        ),
        UniqueConstraint(
            "source_namespace",
            "product_code",
            name="uq_product_variants_ns_product_code",
        ),
        CheckConstraint(
            "product_code ~ '^SP[0-9]{4,}$'",
            name="ck_product_variants_product_code_format",
        ),
        CheckConstraint("status IN ('ACTIVE', 'INACTIVE')", name="ck_product_variants_status"),
        CheckConstraint("unit_conversion_factor > 0", name="ck_product_variants_unit_conv_pos"),
        CheckConstraint(
            "selling_price IS NULL OR selling_price >= 0",
            name="ck_product_variants_sell_nonneg",
        ),
        CheckConstraint(
            "cost_price IS NULL OR cost_price >= 0",
            name="ck_product_variants_cost_nonneg",
        ),
        Index("ix_product_variants_product_id", "product_id", "status"),
        Index("ix_product_variants_ns_product_code", "source_namespace", "product_code"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    variant_sku: Mapped[str] = mapped_column(String(128), nullable=False)
    product_code: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default=sa.FetchedValue(),
    )
    variant_name: Mapped[str] = mapped_column(String(255), nullable=False)
    attributes_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    selling_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    purchase_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    unit_conversion_factor: Mapped[Decimal] = mapped_column(
        Numeric(18, 4),
        nullable=False,
        default=Decimal("1"),
        server_default=sa.text("1"),
    )
    selling_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    cost_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    currency: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="VND",
        server_default=sa.text("'VND'"),
    )
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="ACTIVE",
        server_default=sa.text("'ACTIVE'"),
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

    product: Mapped[Product] = relationship(back_populates="variants")


class ProductPriceList(Base):
    """Effective price list scoped globally, by channel, or by organization location."""

    __tablename__ = "product_price_lists"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "price_list_code",
            name="uq_product_price_lists_ns_code",
        ),
        CheckConstraint(
            "scope_type IN ('GLOBAL', 'CHANNEL', 'LOCATION')",
            name="ck_product_price_lists_scope",
        ),
        CheckConstraint("currency = 'VND'", name="ck_product_price_lists_currency"),
        Index("ix_product_price_lists_ns_active", "source_namespace", "is_active"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    price_list_code: Mapped[str] = mapped_column(String(64), nullable=False)
    price_list_name: Mapped[str] = mapped_column(String(160), nullable=False)
    scope_type: Mapped[str] = mapped_column(String(16), nullable=False)
    channel: Mapped[str | None] = mapped_column(String(120), nullable=True)
    location_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="RESTRICT"),
        nullable=True,
    )
    currency: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="VND",
        server_default=sa.text("'VND'"),
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
    )
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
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

    items: Mapped[list[ProductPriceListItem]] = relationship(
        back_populates="price_list",
        cascade="all, delete-orphan",
    )


class ProductPriceListItem(Base):
    """Time-bounded unit price entry belonging to a price list without overlapping intervals."""

    __tablename__ = "product_price_list_items"
    __table_args__ = (
        CheckConstraint("unit_price >= 0", name="ck_product_price_list_items_price_nonneg"),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="ck_product_price_list_items_date_range",
        ),
        Index(
            "ix_product_price_list_items_lookup",
            "price_list_id",
            "product_id",
            "effective_from",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    price_list_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("product_price_lists.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    variant_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("product_variants.id", ondelete="CASCADE"),
        nullable=True,
    )
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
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

    price_list: Mapped[ProductPriceList] = relationship(back_populates="items")


class ProductPriceAudit(Base):
    """Immutable audit log of base, variant, and price-list price changes."""

    __tablename__ = "product_price_audits"
    __table_args__ = (
        CheckConstraint(
            "price_field IN ('BASE_SELLING_PRICE', 'BASE_COST_PRICE', 'VARIANT_SELLING_PRICE', 'VARIANT_COST_PRICE', 'PRICE_LIST_UNIT_PRICE')",
            name="ck_product_price_audits_field",
        ),
        CheckConstraint("old_price IS NULL OR old_price >= 0", name="ck_product_price_audits_old_nonneg"),
        CheckConstraint("new_price IS NULL OR new_price >= 0", name="ck_product_price_audits_new_nonneg"),
        Index("ix_product_price_audits_product_created", "product_id", "created_at", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    variant_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("product_variants.id", ondelete="SET NULL"),
        nullable=True,
    )
    price_list_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("product_price_lists.id", ondelete="SET NULL"),
        nullable=True,
    )
    price_field: Mapped[str] = mapped_column(String(32), nullable=False)
    old_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    new_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    currency: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="VND",
        server_default=sa.text("'VND'"),
    )
    effective_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    changed_by_user_id: Mapped[int | None] = mapped_column(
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


class ProductCodeCounter(Base):
    """Monotonic per-business counter guaranteeing unique SP0001... codes under concurrency."""

    __tablename__ = "product_code_counters"
    __table_args__ = (
        CheckConstraint("last_number >= 0", name="ck_product_code_counters_nonneg"),
    )

    source_namespace: Mapped[str] = mapped_column(String(64), primary_key=True)
    last_number: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class ProductCodeMapping(Base):
    """Immutable audit mapping from legacy SKU/external_product_id to standardized SPxxxx code."""

    __tablename__ = "product_code_mappings"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "entity_type",
            "entity_id",
            name="uq_product_code_mappings_ns_entity",
        ),
        UniqueConstraint(
            "source_namespace",
            "product_code",
            name="uq_product_code_mappings_ns_code",
        ),
        CheckConstraint(
            "entity_type IN ('PRODUCT', 'VARIANT')",
            name="ck_product_code_mappings_entity_type",
        ),
        CheckConstraint(
            "product_code ~ '^SP[0-9]{4,}$'",
            name="ck_product_code_mappings_code_format",
        ),
        Index("ix_product_code_mappings_ns_legacy", "source_namespace", "legacy_code"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(16), nullable=False)
    entity_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    entity_public_id: Mapped[str] = mapped_column(String(32), nullable=False)
    legacy_code: Mapped[str] = mapped_column(String(128), nullable=False)
    product_code: Mapped[str] = mapped_column(String(32), nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )

