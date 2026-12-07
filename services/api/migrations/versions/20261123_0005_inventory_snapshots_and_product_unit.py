"""add product unit, repaired_products_count, and inventory CSV snapshot tables

Revision ID: 20261123_0005
Revises: 20261123_0004
Create Date: 2026-11-23 15:30:00+07:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261123_0005"
down_revision = "20261123_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("products", sa.Column("unit", sa.String(length=32), nullable=True))
    op.add_column(
        "product_import_batches",
        sa.Column(
            "repaired_products_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )

    op.drop_constraint("ck_inventory_adjustments_type", "inventory_adjustments", type_="check")
    op.create_check_constraint(
        "ck_inventory_adjustments_type",
        "inventory_adjustments",
        "adjustment_type IN ('INITIAL_IMPORT', 'RESTOCK', 'CORRECTION', 'DAMAGE_LOSS', 'STOCKTAKE', 'IMPORT_SYNC', 'SNAPSHOT_IMPORT')",
    )

    op.create_table(
        "inventory_import_batches",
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
        sa.Column("snapshot_date_min", sa.Date(), nullable=True),
        sa.Column("snapshot_date_max", sa.Date(), nullable=True),
        sa.Column("locations_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("total_rows", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("valid_rows", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("error_rows", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("warning_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("new_snapshots_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("duplicate_rows_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("conflict_rows_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("updated_products_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("adjustments_created_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("total_quantity_in_file", sa.Integer(), nullable=False, server_default=sa.text("0")),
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
            name="ck_inventory_import_batches_classification",
        ),
        sa.CheckConstraint(
            "import_status IN ('PREVIEW_VALID', 'PREVIEW_INVALID', 'COMMITTED', 'FAILED_COMMIT')",
            name="ck_inventory_import_batches_status",
        ),
        sa.CheckConstraint("file_size_bytes > 0", name="ck_inventory_import_batches_size_pos"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["auth_users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id", name="uq_inventory_import_batches_public_id"),
    )
    op.create_index(
        "ix_inventory_import_batches_ns_checksum",
        "inventory_import_batches",
        ["source_namespace", "file_checksum_sha256"],
        unique=False,
    )

    op.create_table(
        "inventory_import_errors",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("batch_id", sa.BigInteger(), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("field_name", sa.String(length=64), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=False),
        sa.Column("message", sa.String(length=500), nullable=False),
        sa.Column("product_id_ref", sa.String(length=128), nullable=True),
        sa.CheckConstraint("row_number >= 1", name="ck_inventory_import_errors_row_pos"),
        sa.ForeignKeyConstraint(["batch_id"], ["inventory_import_batches.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_inventory_import_errors_batch_row",
        "inventory_import_errors",
        ["batch_id", "row_number", "id"],
        unique=False,
    )

    op.create_table(
        "inventory_location_stocks",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("product_id", sa.BigInteger(), nullable=False),
        sa.Column("location", sa.String(length=120), nullable=False),
        sa.Column("snapshot_date", sa.Date(), nullable=False),
        sa.Column("quantity_on_hand", sa.Integer(), nullable=False),
        sa.Column("reorder_level", sa.Integer(), nullable=True),
        sa.Column("unit", sa.String(length=32), nullable=True),
        sa.Column("currency", sa.String(length=16), nullable=False),
        sa.Column("last_import_batch_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("quantity_on_hand >= 0", name="ck_inv_loc_stocks_qty_nonneg"),
        sa.CheckConstraint(
            "reorder_level IS NULL OR reorder_level >= 0",
            name="ck_inv_loc_stocks_reorder_nonneg",
        ),
        sa.ForeignKeyConstraint(["last_import_batch_id"], ["inventory_import_batches.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_namespace",
            "product_id",
            "location",
            name="uq_inv_loc_stocks_ns_prod_loc",
        ),
    )

    op.create_table(
        "inventory_snapshot_records",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("snapshot_date", sa.Date(), nullable=False),
        sa.Column("product_id", sa.BigInteger(), nullable=False),
        sa.Column("location", sa.String(length=120), nullable=False),
        sa.Column("quantity_on_hand", sa.Integer(), nullable=False),
        sa.Column("reorder_level", sa.Integer(), nullable=True),
        sa.Column("unit", sa.String(length=32), nullable=True),
        sa.Column("currency", sa.String(length=16), nullable=False),
        sa.Column("import_batch_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("quantity_on_hand >= 0", name="ck_inv_snap_records_qty_nonneg"),
        sa.CheckConstraint(
            "reorder_level IS NULL OR reorder_level >= 0",
            name="ck_inv_snap_records_reorder_nonneg",
        ),
        sa.ForeignKeyConstraint(["import_batch_id"], ["inventory_import_batches.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_namespace",
            "snapshot_date",
            "product_id",
            "location",
            name="uq_inv_snap_records_ns_date_prod_loc",
        ),
    )


def downgrade() -> None:
    op.drop_table("inventory_snapshot_records")
    op.drop_table("inventory_location_stocks")
    op.drop_index("ix_inventory_import_errors_batch_row", table_name="inventory_import_errors")
    op.drop_table("inventory_import_errors")
    op.drop_index("ix_inventory_import_batches_ns_checksum", table_name="inventory_import_batches")
    op.drop_table("inventory_import_batches")

    op.drop_constraint("ck_inventory_adjustments_type", "inventory_adjustments", type_="check")
    op.create_check_constraint(
        "ck_inventory_adjustments_type",
        "inventory_adjustments",
        "adjustment_type IN ('INITIAL_IMPORT', 'RESTOCK', 'CORRECTION', 'DAMAGE_LOSS', 'STOCKTAKE', 'IMPORT_SYNC')",
    )

    op.drop_column("product_import_batches", "repaired_products_count")
    op.drop_column("products", "unit")
