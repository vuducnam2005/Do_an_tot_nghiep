"""create sales import batches, errors, orders, order items, jobs, and publish state

Revision ID: 20261122_0002
Revises: 20261122_0001
Create Date: 2026-11-22 21:05:00+07:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261122_0002"
down_revision = "20261122_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sales_import_batches",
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
        sa.Column("raw_artifact_relpath", sa.String(length=512), nullable=False),
        sa.Column("import_status", sa.String(length=32), nullable=False),
        sa.Column("publish_status", sa.String(length=32), nullable=False),
        sa.Column("total_rows", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("valid_rows", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_rows", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("warning_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("total_orders_in_file", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("new_orders_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("duplicate_orders_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("conflict_orders_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("inserted_orders_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("inserted_items_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("skipped_duplicate_orders_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("preview_sample_json", sa.Text(), nullable=True),
        sa.Column("warnings_json", sa.Text(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column("bronze_batch_id", sa.String(length=128), nullable=True),
        sa.Column("silver_run_id", sa.String(length=128), nullable=True),
        sa.Column("gold_run_id", sa.String(length=128), nullable=True),
        sa.Column("snapshot_id", sa.String(length=128), nullable=True),
        sa.Column("snapshot_watermark", sa.BigInteger(), nullable=True),
        sa.Column("created_by_user_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("committed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "data_classification IN ('REAL_DATA', 'DEMO_SYNTHETIC_DATA', 'EXTERNAL_RESEARCH_DATA')",
            name="ck_sales_import_batches_classification",
        ),
        sa.CheckConstraint(
            "import_status IN ('PREVIEW_VALID', 'PREVIEW_INVALID', 'QUEUED', 'COMMITTING', 'COMMITTED', 'FAILED_COMMIT')",
            name="ck_sales_import_batches_import_status",
        ),
        sa.CheckConstraint(
            "publish_status IN ('NOT_STARTED', 'PENDING', 'PUBLISHING', 'PUBLISHED', 'FAILED_PUBLISH')",
            name="ck_sales_import_batches_publish_status",
        ),
        sa.CheckConstraint("file_size_bytes > 0", name="ck_sales_import_batches_size_pos"),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["auth_users.id"],
            name="fk_sales_import_batches_created_by_user_id_auth_users",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_sales_import_batches"),
        sa.UniqueConstraint("public_id", name="uq_sales_import_batches_public_id"),
    )
    op.create_index(
        "ix_sales_import_batches_created_at_id",
        "sales_import_batches",
        ["created_at", "id"],
        unique=False,
    )
    op.create_index(
        "ix_sales_import_batches_ns_checksum",
        "sales_import_batches",
        ["source_namespace", "file_checksum_sha256"],
        unique=False,
    )
    op.create_index(
        "ix_sales_import_batches_user_created",
        "sales_import_batches",
        ["created_by_user_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "sales_import_errors",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("batch_id", sa.BigInteger(), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("field_name", sa.String(length=64), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=False),
        sa.Column("message", sa.String(length=500), nullable=False),
        sa.Column("order_id_ref", sa.String(length=128), nullable=True),
        sa.Column("product_id_ref", sa.String(length=128), nullable=True),
        sa.CheckConstraint("row_number >= 1", name="ck_sales_import_errors_row_pos"),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["sales_import_batches.id"],
            name="fk_sales_import_errors_batch_id_sales_import_batches",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_sales_import_errors"),
    )
    op.create_index(
        "ix_sales_import_errors_batch_row",
        "sales_import_errors",
        ["batch_id", "row_number", "id"],
        unique=False,
    )

    op.create_table(
        "sales_orders",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("external_order_id", sa.String(length=128), nullable=False),
        sa.Column("order_date", sa.Date(), nullable=False),
        sa.Column("channel", sa.String(length=120), nullable=False),
        sa.Column("currency", sa.String(length=16), nullable=False),
        sa.Column("data_classification", sa.String(length=32), nullable=False),
        sa.Column("item_count", sa.Integer(), nullable=False),
        sa.Column("total_quantity", sa.Integer(), nullable=False),
        sa.Column("total_revenue", sa.Numeric(precision=18, scale=0), nullable=False),
        sa.Column("content_hash_sha256", sa.String(length=64), nullable=False),
        sa.Column("import_batch_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("item_count > 0", name="ck_sales_orders_item_count_pos"),
        sa.CheckConstraint("total_quantity > 0", name="ck_sales_orders_total_qty_pos"),
        sa.CheckConstraint("total_revenue >= 0", name="ck_sales_orders_total_rev_nonneg"),
        sa.ForeignKeyConstraint(
            ["import_batch_id"],
            ["sales_import_batches.id"],
            name="fk_sales_orders_import_batch_id_sales_import_batches",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_sales_orders"),
        sa.UniqueConstraint("public_id", name="uq_sales_orders_public_id"),
        sa.UniqueConstraint(
            "source_namespace",
            "external_order_id",
            name="uq_sales_orders_namespace_external_id",
        ),
    )
    op.create_index("ix_sales_orders_date_id", "sales_orders", ["order_date", "id"], unique=False)
    op.create_index("ix_sales_orders_channel_date", "sales_orders", ["channel", "order_date"], unique=False)
    op.create_index("ix_sales_orders_import_batch_id", "sales_orders", ["import_batch_id"], unique=False)

    op.create_table(
        "sales_order_items",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("order_id", sa.BigInteger(), nullable=False),
        sa.Column("product_id", sa.String(length=128), nullable=False),
        sa.Column("product_name", sa.String(length=255), nullable=False),
        sa.Column("category", sa.String(length=120), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=18, scale=0), nullable=False),
        sa.Column("line_revenue", sa.Numeric(precision=18, scale=0), nullable=False),
        sa.Column("source_row_number", sa.Integer(), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_sales_order_items_qty_pos"),
        sa.CheckConstraint("unit_price >= 0", name="ck_sales_order_items_price_nonneg"),
        sa.CheckConstraint("line_revenue >= 0", name="ck_sales_order_items_rev_nonneg"),
        sa.CheckConstraint("source_row_number >= 2", name="ck_sales_order_items_row_ge_2"),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["sales_orders.id"],
            name="fk_sales_order_items_order_id_sales_orders",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_sales_order_items"),
        sa.UniqueConstraint("order_id", "product_id", name="uq_sales_order_items_order_product"),
    )
    op.create_index("ix_sales_order_items_product_id", "sales_order_items", ["product_id"], unique=False)
    op.create_index("ix_sales_order_items_product_name", "sales_order_items", ["product_name"], unique=False)

    op.create_table(
        "sales_import_jobs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("batch_id", sa.BigInteger(), nullable=False),
        sa.Column("job_type", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("checkpoint", sa.String(length=32), nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("max_attempts", sa.Integer(), server_default=sa.text("3"), nullable=False),
        sa.Column("worker_id", sa.String(length=64), nullable=True),
        sa.Column("lease_token", sa.String(length=64), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("snapshot_watermark", sa.BigInteger(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("db_committed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "job_type IN ('COMMIT_AND_PUBLISH', 'PUBLISH_ONLY')",
            name="ck_sales_import_jobs_type",
        ),
        sa.CheckConstraint(
            "status IN ('QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED')",
            name="ck_sales_import_jobs_status",
        ),
        sa.CheckConstraint(
            "checkpoint IN ('ENQUEUED', 'DB_COMMITTED', 'SNAPSHOT_EXPORTED', 'GOLD_PUBLISHED')",
            name="ck_sales_import_jobs_checkpoint",
        ),
        sa.ForeignKeyConstraint(
            ["batch_id"],
            ["sales_import_batches.id"],
            name="fk_sales_import_jobs_batch_id_sales_import_batches",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_sales_import_jobs"),
        sa.UniqueConstraint("public_id", name="uq_sales_import_jobs_public_id"),
    )
    op.create_index(
        "ix_sales_import_jobs_status_lease_created",
        "sales_import_jobs",
        ["status", "lease_expires_at", "created_at"],
        unique=False,
    )
    op.create_index(
        "uq_sales_import_jobs_active_batch",
        "sales_import_jobs",
        ["batch_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('QUEUED', 'RUNNING')"),
    )

    op.create_table(
        "sales_publish_state",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("currency", sa.String(length=16), nullable=False),
        sa.Column("data_classification", sa.String(length=32), nullable=False),
        sa.Column("data_version", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("published_version", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("published_gold_run_id", sa.String(length=128), nullable=True),
        sa.Column("published_snapshot_id", sa.String(length=128), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("active_publisher_lease_token", sa.String(length=64), nullable=True),
        sa.Column("active_publisher_lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("data_version >= 0", name="ck_sales_publish_state_data_ver"),
        sa.CheckConstraint("published_version >= 0", name="ck_sales_publish_state_pub_ver"),
        sa.PrimaryKeyConstraint("id", name="pk_sales_publish_state"),
        sa.UniqueConstraint(
            "source_namespace",
            "currency",
            "data_classification",
            name="uq_sales_publish_state_scope",
        ),
    )


def downgrade() -> None:
    op.drop_table("sales_publish_state")
    op.drop_index("uq_sales_import_jobs_active_batch", table_name="sales_import_jobs")
    op.drop_index("ix_sales_import_jobs_status_lease_created", table_name="sales_import_jobs")
    op.drop_table("sales_import_jobs")
    op.drop_index("ix_sales_order_items_product_name", table_name="sales_order_items")
    op.drop_index("ix_sales_order_items_product_id", table_name="sales_order_items")
    op.drop_table("sales_order_items")
    op.drop_index("ix_sales_orders_import_batch_id", table_name="sales_orders")
    op.drop_index("ix_sales_orders_channel_date", table_name="sales_orders")
    op.drop_index("ix_sales_orders_date_id", table_name="sales_orders")
    op.drop_table("sales_orders")
    op.drop_index("ix_sales_import_errors_batch_row", table_name="sales_import_errors")
    op.drop_table("sales_import_errors")
    op.drop_index("ix_sales_import_batches_user_created", table_name="sales_import_batches")
    op.drop_index("ix_sales_import_batches_ns_checksum", table_name="sales_import_batches")
    op.drop_index("ix_sales_import_batches_created_at_id", table_name="sales_import_batches")
    op.drop_table("sales_import_batches")
