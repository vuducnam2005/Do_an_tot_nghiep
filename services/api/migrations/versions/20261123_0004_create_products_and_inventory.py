"""create product catalog and inventory tables

Revision ID: 20261123_0004
Revises: 20261123_0003
Create Date: 2026-11-23 13:30:00+07:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261123_0004"
down_revision = "20261123_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "product_categories",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("normalized_name", sa.String(length=120), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_namespace",
            "normalized_name",
            name="uq_product_categories_ns_norm_name",
        ),
    )
    op.create_index(
        "ix_product_categories_ns_active",
        "product_categories",
        ["source_namespace", "is_active"],
        unique=False,
    )

    op.create_table(
        "product_import_batches",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("source_profile", sa.String(length=64), nullable=False),
        sa.Column("data_classification", sa.String(length=32), nullable=False),
        sa.Column("provenance_confirmed_by", sa.String(length=120), nullable=True),
        sa.Column("currency", sa.String(length=16), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("file_checksum_sha256", sa.String(length=64), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("import_status", sa.String(length=32), nullable=False),
        sa.Column("total_rows", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("valid_rows", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("error_rows", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("warning_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("new_products_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("duplicate_products_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("conflict_products_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("inserted_products_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("skipped_duplicate_products_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("stock_initialized_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("normalized_payload_json", sa.Text(), nullable=True),
        sa.Column("preview_sample_json", sa.Text(), nullable=True),
        sa.Column("warnings_json", sa.Text(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column("created_by_user_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("committed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "data_classification IN ('REAL_DATA', 'DEMO_SYNTHETIC_DATA', 'EXTERNAL_RESEARCH_DATA')",
            name="ck_product_import_batches_classification",
        ),
        sa.CheckConstraint(
            "import_status IN ('PREVIEW_VALID', 'PREVIEW_INVALID', 'COMMITTED', 'FAILED_COMMIT')",
            name="ck_product_import_batches_status",
        ),
        sa.CheckConstraint("file_size_bytes > 0", name="ck_product_import_batches_size_pos"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["auth_users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id", name="uq_product_import_batches_public_id"),
    )
    op.create_index(
        "ix_product_import_batches_created_at_id",
        "product_import_batches",
        ["created_at", "id"],
        unique=False,
    )
    op.create_index(
        "ix_product_import_batches_ns_checksum",
        "product_import_batches",
        ["source_namespace", "file_checksum_sha256"],
        unique=False,
    )

    op.create_table(
        "product_import_errors",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("batch_id", sa.BigInteger(), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("field_name", sa.String(length=64), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=False),
        sa.Column("message", sa.String(length=500), nullable=False),
        sa.Column("product_id_ref", sa.String(length=128), nullable=True),
        sa.CheckConstraint("row_number >= 1", name="ck_product_import_errors_row_pos"),
        sa.ForeignKeyConstraint(["batch_id"], ["product_import_batches.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_product_import_errors_batch_row",
        "product_import_errors",
        ["batch_id", "row_number", "id"],
        unique=False,
    )

    op.create_table(
        "products",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("external_product_id", sa.String(length=128), nullable=False),
        sa.Column("product_name", sa.String(length=255), nullable=False),
        sa.Column("category_id", sa.BigInteger(), nullable=False),
        sa.Column("selling_price", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("cost_price", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=16), nullable=False),
        sa.Column("reorder_point", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("data_classification", sa.String(length=32), nullable=False),
        sa.Column("provenance_confirmed_by", sa.String(length=120), nullable=True),
        sa.Column("last_import_batch_id", sa.BigInteger(), nullable=True),
        sa.Column("created_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column("updated_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("status IN ('ACTIVE', 'INACTIVE')", name="ck_products_status"),
        sa.CheckConstraint(
            "selling_price IS NULL OR selling_price >= 0",
            name="ck_products_selling_price_nonneg",
        ),
        sa.CheckConstraint(
            "cost_price IS NULL OR cost_price >= 0",
            name="ck_products_cost_price_nonneg",
        ),
        sa.CheckConstraint(
            "reorder_point IS NULL OR reorder_point >= 0",
            name="ck_products_reorder_point_nonneg",
        ),
        sa.CheckConstraint(
            "data_classification IN ('REAL_DATA', 'DEMO_SYNTHETIC_DATA', 'EXTERNAL_RESEARCH_DATA')",
            name="ck_products_classification",
        ),
        sa.ForeignKeyConstraint(["category_id"], ["product_categories.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["last_import_batch_id"], ["product_import_batches.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id", name="uq_products_public_id"),
        sa.UniqueConstraint(
            "source_namespace",
            "external_product_id",
            name="uq_products_ns_external_id",
        ),
    )
    op.create_index(
        "ix_products_ns_status_name",
        "products",
        ["source_namespace", "status", "product_name"],
        unique=False,
    )
    op.create_index(
        "ix_products_ns_category",
        "products",
        ["source_namespace", "category_id"],
        unique=False,
    )

    op.create_table(
        "inventory_items",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("product_id", sa.BigInteger(), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "on_hand_quantity",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("last_adjusted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_adjusted_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("on_hand_quantity >= 0", name="ck_inventory_items_qty_nonneg"),
        sa.ForeignKeyConstraint(["last_adjusted_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("product_id", name="uq_inventory_items_product_id"),
    )
    op.create_index(
        "ix_inventory_items_ns_qty",
        "inventory_items",
        ["source_namespace", "on_hand_quantity"],
        unique=False,
    )

    op.create_table(
        "inventory_adjustments",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("product_id", sa.BigInteger(), nullable=False),
        sa.Column("adjustment_type", sa.String(length=32), nullable=False),
        sa.Column("quantity_delta", sa.Integer(), nullable=False),
        sa.Column("quantity_before", sa.Integer(), nullable=False),
        sa.Column("quantity_after", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("idempotency_key", sa.String(length=64), nullable=True),
        sa.Column("adjusted_by_user_id", sa.BigInteger(), nullable=False),
        sa.Column("import_batch_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "adjustment_type IN ('INITIAL_IMPORT', 'RESTOCK', 'CORRECTION', 'DAMAGE_LOSS', 'STOCKTAKE', 'IMPORT_SYNC')",
            name="ck_inventory_adjustments_type",
        ),
        sa.CheckConstraint("quantity_before >= 0", name="ck_inventory_adjustments_before_nonneg"),
        sa.CheckConstraint("quantity_after >= 0", name="ck_inventory_adjustments_after_nonneg"),
        sa.CheckConstraint(
            "quantity_after = quantity_before + quantity_delta",
            name="ck_inventory_adjustments_math",
        ),
        sa.ForeignKeyConstraint(["adjusted_by_user_id"], ["auth_users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["import_batch_id"], ["product_import_batches.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id", name="uq_inventory_adjustments_public_id"),
    )
    op.create_index(
        "ix_inventory_adjustments_product_created",
        "inventory_adjustments",
        ["product_id", "created_at", "id"],
        unique=False,
    )
    op.create_index(
        "uq_inventory_adjustments_idempotency",
        "inventory_adjustments",
        ["source_namespace", "product_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_inventory_adjustments_idempotency", table_name="inventory_adjustments")
    op.drop_index("ix_inventory_adjustments_product_created", table_name="inventory_adjustments")
    op.drop_table("inventory_adjustments")

    op.drop_index("ix_inventory_items_ns_qty", table_name="inventory_items")
    op.drop_table("inventory_items")

    op.drop_index("ix_products_ns_category", table_name="products")
    op.drop_index("ix_products_ns_status_name", table_name="products")
    op.drop_table("products")

    op.drop_index("ix_product_import_errors_batch_row", table_name="product_import_errors")
    op.drop_table("product_import_errors")

    op.drop_index("ix_product_import_batches_ns_checksum", table_name="product_import_batches")
    op.drop_index("ix_product_import_batches_created_at_id", table_name="product_import_batches")
    op.drop_table("product_import_batches")

    op.drop_index("ix_product_categories_ns_active", table_name="product_categories")
    op.drop_table("product_categories")
