"""create operational sale orders, lines, events, and stock issue ledger constraints

Revision ID: 20261126_0028
Revises: 20261126_0027
Create Date: 2026-11-26 09:15:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261126_0028"
down_revision = "20261126_0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_stock_ledger_movement_type", "stock_ledger_entries", type_="check")
    op.drop_constraint("ck_stock_ledger_ref_doc_type", "stock_ledger_entries", type_="check")
    op.create_check_constraint(
        "ck_stock_ledger_movement_type",
        "stock_ledger_entries",
        "movement_type IN ('OPENING_CUTOVER', 'STOCKTAKE_GAIN', 'STOCKTAKE_LOSS', 'TRANSFER_OUT', 'TRANSFER_IN', 'TRANSFER_RETURN_IN', 'DAMAGE_LOSS', 'DISCREPANCY_IN', 'DISCREPANCY_OUT', 'REVERSAL_IN', 'REVERSAL_OUT', 'LEGACY_ADJUSTMENT', 'SNAPSHOT_RECONCILE', 'PURCHASE_RECEIPT', 'VENDOR_RETURN_OUT', 'SALE_ISSUE')",
    )
    op.create_check_constraint(
        "ck_stock_ledger_ref_doc_type",
        "stock_ledger_entries",
        "reference_doc_type IN ('CUTOVER', 'STOCKTAKE', 'TRANSFER', 'TRANSFER_RECEIPT', 'ADJUSTMENT_DOC', 'LEGACY_ADJUSTMENT', 'INVENTORY_IMPORT', 'GOODS_RECEIPT', 'VENDOR_RETURN', 'OPERATIONAL_SALE')",
    )

    op.create_table(
        "operational_sale_orders",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("sale_code", sa.String(length=40), nullable=False),
        sa.Column(
            "location_id",
            sa.BigInteger(),
            sa.ForeignKey("org_locations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("sales_channel_snapshot", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default=sa.text("'DRAFT'")),
        sa.Column("sale_date", sa.Date(), nullable=False),
        sa.Column("currency", sa.String(length=16), nullable=False, server_default=sa.text("'VND'")),
        sa.Column("customer_mode", sa.String(length=24), nullable=False, server_default=sa.text("'ANONYMOUS'")),
        sa.Column("external_customer_ref", sa.String(length=64), nullable=True),
        sa.Column("customer_display_label", sa.String(length=120), nullable=True),
        sa.Column("external_campaign_code", sa.String(length=64), nullable=True),
        sa.Column("order_discount_type", sa.String(length=24), nullable=False, server_default=sa.text("'NONE'")),
        sa.Column("order_discount_value", sa.Numeric(18, 2), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "tax_mode",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'TAX_EXEMPT_OR_EXCLUDED'"),
        ),
        sa.Column("tax_rate_pct", sa.Numeric(5, 2), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "rounding_policy",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'VND_INTEGER_HALF_UP'"),
        ),
        sa.Column("subtotal_amount", sa.Numeric(18, 0), nullable=False),
        sa.Column("line_discount_total_amount", sa.Numeric(18, 0), nullable=False),
        sa.Column("order_discount_amount", sa.Numeric(18, 0), nullable=False),
        sa.Column("total_discount_amount", sa.Numeric(18, 0), nullable=False),
        sa.Column("net_revenue_amount", sa.Numeric(18, 0), nullable=False),
        sa.Column("tax_amount", sa.Numeric(18, 0), nullable=False),
        sa.Column("grand_total_amount", sa.Numeric(18, 0), nullable=False),
        sa.Column(
            "payment_method",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'CASH_MANUAL'"),
        ),
        sa.Column(
            "payment_status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'PAID_MANUAL'"),
        ),
        sa.Column(
            "payment_execution_mode",
            sa.String(length=40),
            nullable=False,
            server_default=sa.text("'MANUAL_RECORD_ONLY_NO_LIVE_BANK'"),
        ),
        sa.Column("cash_received_amount", sa.Numeric(18, 0), nullable=True),
        sa.Column("change_due_amount", sa.Numeric(18, 0), nullable=True),
        sa.Column("manual_payment_ref", sa.String(length=120), nullable=True),
        sa.Column("total_items_count", sa.Integer(), nullable=False),
        sa.Column("total_quantity_sold", sa.Integer(), nullable=False),
        sa.Column("total_issued_base_qty", sa.Integer(), nullable=False),
        sa.Column("create_idempotency_key", sa.String(length=64), nullable=True),
        sa.Column("create_payload_hash", sa.String(length=64), nullable=True),
        sa.Column("confirm_idempotency_key", sa.String(length=64), nullable=True),
        sa.Column(
            "linked_sales_order_id",
            sa.BigInteger(),
            sa.ForeignKey("sales_orders.id", ondelete="RESTRICT"),
            nullable=True,
            unique=True,
        ),
        sa.Column(
            "linked_import_batch_id",
            sa.BigInteger(),
            sa.ForeignKey("sales_import_batches.id", ondelete="RESTRICT"),
            nullable=True,
            unique=True,
        ),
        sa.Column(
            "publish_status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'NOT_APPLICABLE'"),
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("cancel_reason", sa.String(length=500), nullable=True),
        sa.Column(
            "created_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "confirmed_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "cancelled_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("stock_issued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("source_namespace", "sale_code", name="uq_op_sales_ns_code"),
        sa.CheckConstraint("status IN ('DRAFT', 'CONFIRMED', 'CANCELLED')", name="ck_op_sales_status"),
        sa.CheckConstraint("currency IN ('VND')", name="ck_op_sales_currency_vnd"),
        sa.CheckConstraint("customer_mode IN ('ANONYMOUS', 'EXTERNAL_REF')", name="ck_op_sales_customer_mode"),
        sa.CheckConstraint(
            "(customer_mode = 'ANONYMOUS' AND external_customer_ref IS NULL) "
            "OR (customer_mode = 'EXTERNAL_REF' AND external_customer_ref IS NOT NULL)",
            name="ck_op_sales_customer_ref_consistency",
        ),
        sa.CheckConstraint(
            "order_discount_type IN ('NONE', 'PERCENT', 'FIXED_AMOUNT')",
            name="ck_op_sales_order_disc_type",
        ),
        sa.CheckConstraint("order_discount_value >= 0", name="ck_op_sales_order_disc_val_nonneg"),
        sa.CheckConstraint(
            "tax_mode IN ('TAX_EXEMPT_OR_EXCLUDED', 'VAT_EXCLUSIVE')",
            name="ck_op_sales_tax_mode",
        ),
        sa.CheckConstraint("tax_rate_pct >= 0 AND tax_rate_pct <= 20", name="ck_op_sales_tax_rate_bounds"),
        sa.CheckConstraint(
            "(tax_mode = 'TAX_EXEMPT_OR_EXCLUDED' AND tax_rate_pct = 0 AND tax_amount = 0) "
            "OR (tax_mode = 'VAT_EXCLUSIVE')",
            name="ck_op_sales_tax_consistency",
        ),
        sa.CheckConstraint("rounding_policy IN ('VND_INTEGER_HALF_UP')", name="ck_op_sales_rounding_policy"),
        sa.CheckConstraint("subtotal_amount >= 0", name="ck_op_sales_subtotal_nonneg"),
        sa.CheckConstraint("line_discount_total_amount >= 0", name="ck_op_sales_line_disc_nonneg"),
        sa.CheckConstraint("order_discount_amount >= 0", name="ck_op_sales_ord_disc_amt_nonneg"),
        sa.CheckConstraint(
            "total_discount_amount = line_discount_total_amount + order_discount_amount",
            name="ck_op_sales_tot_disc_math",
        ),
        sa.CheckConstraint("total_discount_amount <= subtotal_amount", name="ck_op_sales_disc_le_subtotal"),
        sa.CheckConstraint(
            "net_revenue_amount = subtotal_amount - total_discount_amount",
            name="ck_op_sales_net_rev_math",
        ),
        sa.CheckConstraint("tax_amount >= 0", name="ck_op_sales_tax_amt_nonneg"),
        sa.CheckConstraint(
            "grand_total_amount = net_revenue_amount + tax_amount",
            name="ck_op_sales_grand_total_math",
        ),
        sa.CheckConstraint(
            "payment_method IN ('CASH_MANUAL', 'BANK_TRANSFER_MANUAL', 'CARD_POS_MANUAL', 'EWALLET_MANUAL')",
            name="ck_op_sales_payment_method",
        ),
        sa.CheckConstraint(
            "payment_status IN ('UNPAID_MANUAL', 'PAID_MANUAL')",
            name="ck_op_sales_payment_status",
        ),
        sa.CheckConstraint(
            "payment_execution_mode IN ('MANUAL_RECORD_ONLY_NO_LIVE_BANK')",
            name="ck_op_sales_payment_no_live_bank",
        ),
        sa.CheckConstraint(
            "cash_received_amount IS NULL OR cash_received_amount >= 0",
            name="ck_op_sales_cash_recv_nonneg",
        ),
        sa.CheckConstraint(
            "change_due_amount IS NULL OR change_due_amount >= 0",
            name="ck_op_sales_change_due_nonneg",
        ),
        sa.CheckConstraint("total_items_count >= 1", name="ck_op_sales_items_pos"),
        sa.CheckConstraint("total_quantity_sold >= 1", name="ck_op_sales_qty_pos"),
        sa.CheckConstraint("total_issued_base_qty >= 1", name="ck_op_sales_base_qty_pos"),
        sa.CheckConstraint(
            "publish_status IN ('NOT_APPLICABLE', 'PENDING', 'PUBLISHING', 'PUBLISHED', 'FAILED_PUBLISH')",
            name="ck_op_sales_publish_status",
        ),
    )
    op.create_index("ix_op_sales_ns_status_date", "operational_sale_orders", ["source_namespace", "status", "sale_date", "id"])
    op.create_index("ix_op_sales_ns_loc_status", "operational_sale_orders", ["source_namespace", "location_id", "status"])
    op.create_index(
        "uq_op_sales_ns_create_idem",
        "operational_sale_orders",
        ["source_namespace", "create_idempotency_key"],
        unique=True,
        postgresql_where=sa.text("create_idempotency_key IS NOT NULL"),
    )

    op.create_table(
        "operational_sale_lines",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "operational_sale_id",
            sa.BigInteger(),
            sa.ForeignKey("operational_sale_orders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("line_number", sa.Integer(), nullable=False),
        sa.Column(
            "product_id",
            sa.BigInteger(),
            sa.ForeignKey("products.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "variant_id",
            sa.BigInteger(),
            sa.ForeignKey("product_variants.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("external_product_id_snapshot", sa.String(length=128), nullable=False),
        sa.Column("product_name_snapshot", sa.String(length=255), nullable=False),
        sa.Column("category_name_snapshot", sa.String(length=120), nullable=False),
        sa.Column("variant_sku_snapshot", sa.String(length=128), nullable=True),
        sa.Column("selling_unit_snapshot", sa.String(length=32), nullable=False),
        sa.Column("base_stock_unit_snapshot", sa.String(length=32), nullable=False),
        sa.Column("unit_conversion_factor_snapshot", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("price_source_snapshot", sa.String(length=32), nullable=False),
        sa.Column("applied_price_list_name_snapshot", sa.String(length=160), nullable=True),
        sa.Column("catalog_unit_price_snapshot", sa.Numeric(18, 0), nullable=True),
        sa.Column("unit_price_snapshot", sa.Numeric(18, 0), nullable=False),
        sa.Column("quantity_sold", sa.Integer(), nullable=False),
        sa.Column("issued_base_qty", sa.Integer(), nullable=False),
        sa.Column("line_subtotal_amount", sa.Numeric(18, 0), nullable=False),
        sa.Column("line_discount_type", sa.String(length=24), nullable=False, server_default=sa.text("'NONE'")),
        sa.Column("line_discount_value", sa.Numeric(18, 2), nullable=False, server_default=sa.text("0")),
        sa.Column("line_discount_amount", sa.Numeric(18, 0), nullable=False),
        sa.Column("allocated_order_discount_amount", sa.Numeric(18, 0), nullable=False),
        sa.Column("line_net_revenue_amount", sa.Numeric(18, 0), nullable=False),
        sa.Column("line_tax_amount", sa.Numeric(18, 0), nullable=False),
        sa.Column("line_grand_total_amount", sa.Numeric(18, 0), nullable=False),
        sa.Column(
            "cost_basis_status_at_issue",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'NOT_ISSUED'"),
        ),
        sa.Column("verified_unit_cost_at_issue", sa.Numeric(18, 2), nullable=True),
        sa.Column("ledger_entry_public_id", sa.String(length=32), nullable=True),
        sa.Column("note", sa.String(length=255), nullable=True),
        sa.UniqueConstraint("operational_sale_id", "product_id", name="uq_op_sale_lines_order_prod"),
        sa.CheckConstraint("line_number >= 1", name="ck_op_sale_lines_num_pos"),
        sa.CheckConstraint("unit_conversion_factor_snapshot >= 1", name="ck_op_sale_lines_conv_pos"),
        sa.CheckConstraint("quantity_sold >= 1", name="ck_op_sale_lines_qty_pos"),
        sa.CheckConstraint(
            "issued_base_qty = quantity_sold * unit_conversion_factor_snapshot",
            name="ck_op_sale_lines_conv_math",
        ),
        sa.CheckConstraint(
            "price_source_snapshot IN ('LOCATION_PRICE_LIST', 'CHANNEL_PRICE_LIST', 'GLOBAL_PRICE_LIST', 'VARIANT_BASE', 'PRODUCT_BASE', 'MANUAL_OVERRIDE')",
            name="ck_op_sale_lines_price_source",
        ),
        sa.CheckConstraint(
            "catalog_unit_price_snapshot IS NULL OR catalog_unit_price_snapshot >= 0",
            name="ck_op_sale_lines_cat_price_nonneg",
        ),
        sa.CheckConstraint("unit_price_snapshot >= 0", name="ck_op_sale_lines_price_nonneg"),
        sa.CheckConstraint(
            "line_subtotal_amount = quantity_sold * unit_price_snapshot",
            name="ck_op_sale_lines_subtotal_math",
        ),
        sa.CheckConstraint(
            "line_discount_type IN ('NONE', 'PERCENT', 'FIXED_AMOUNT')",
            name="ck_op_sale_lines_disc_type",
        ),
        sa.CheckConstraint("line_discount_value >= 0", name="ck_op_sale_lines_disc_val_nonneg"),
        sa.CheckConstraint("line_discount_amount >= 0", name="ck_op_sale_lines_disc_amt_nonneg"),
        sa.CheckConstraint("allocated_order_discount_amount >= 0", name="ck_op_sale_lines_ord_disc_nonneg"),
        sa.CheckConstraint(
            "line_discount_amount + allocated_order_discount_amount <= line_subtotal_amount",
            name="ck_op_sale_lines_disc_le_sub",
        ),
        sa.CheckConstraint(
            "line_net_revenue_amount = line_subtotal_amount - line_discount_amount - allocated_order_discount_amount",
            name="ck_op_sale_lines_net_rev_math",
        ),
        sa.CheckConstraint("line_tax_amount >= 0", name="ck_op_sale_lines_tax_nonneg"),
        sa.CheckConstraint(
            "line_grand_total_amount = line_net_revenue_amount + line_tax_amount",
            name="ck_op_sale_lines_grand_math",
        ),
        sa.CheckConstraint(
            "cost_basis_status_at_issue IN ('NOT_ISSUED', 'VERIFIED_WEIGHTED_AVG', 'PARTIAL_OPENING_UNVERIFIED', 'UNVERIFIED_OPENING_ONLY')",
            name="ck_op_sale_lines_cost_status",
        ),
        sa.CheckConstraint(
            "verified_unit_cost_at_issue IS NULL OR verified_unit_cost_at_issue >= 0",
            name="ck_op_sale_lines_cost_nonneg",
        ),
    )
    op.create_index("ix_op_sale_lines_order_id", "operational_sale_lines", ["operational_sale_id"])
    op.create_index("ix_op_sale_lines_product_id", "operational_sale_lines", ["product_id"])

    op.create_table(
        "operational_sale_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "operational_sale_id",
            sa.BigInteger(),
            sa.ForeignKey("operational_sale_orders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("from_status", sa.String(length=24), nullable=True),
        sa.Column("to_status", sa.String(length=24), nullable=False),
        sa.Column("summary_vi", sa.String(length=500), nullable=False),
        sa.Column(
            "actor_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "event_type IN ('DRAFT_CREATED', 'DRAFT_UPDATED', 'CONFIRMED_AND_ISSUED', 'PUBLISH_REQUESTED', 'CANCELLED')",
            name="ck_op_sale_events_type",
        ),
    )
    op.create_index("ix_op_sale_events_order_created", "operational_sale_events", ["operational_sale_id", "created_at", "id"])


def downgrade() -> None:
    op.drop_index("ix_op_sale_events_order_created", table_name="operational_sale_events")
    op.drop_table("operational_sale_events")

    op.drop_index("ix_op_sale_lines_product_id", table_name="operational_sale_lines")
    op.drop_index("ix_op_sale_lines_order_id", table_name="operational_sale_lines")
    op.drop_table("operational_sale_lines")

    op.execute(
        sa.text(
            "DELETE FROM sales_orders WHERE id IN ("
            "SELECT linked_sales_order_id FROM operational_sale_orders WHERE linked_sales_order_id IS NOT NULL"
            ")"
        )
    )
    op.execute(
        sa.text(
            "UPDATE operational_sale_orders SET linked_sales_order_id = NULL, linked_import_batch_id = NULL"
        )
    )
    op.execute(
        sa.text(
            "DELETE FROM sales_import_batches WHERE raw_artifact_relpath LIKE 'bronze/operational_sales/%'"
        )
    )

    op.drop_index("uq_op_sales_ns_create_idem", table_name="operational_sale_orders")
    op.drop_index("ix_op_sales_ns_loc_status", table_name="operational_sale_orders")
    op.drop_index("ix_op_sales_ns_status_date", table_name="operational_sale_orders")
    op.drop_table("operational_sale_orders")

    op.execute(
        sa.text(
            "DELETE FROM stock_ledger_entries WHERE movement_type = 'SALE_ISSUE' "
            "OR reference_doc_type = 'OPERATIONAL_SALE'"
        )
    )
    op.drop_constraint("ck_stock_ledger_ref_doc_type", "stock_ledger_entries", type_="check")
    op.drop_constraint("ck_stock_ledger_movement_type", "stock_ledger_entries", type_="check")
    op.create_check_constraint(
        "ck_stock_ledger_movement_type",
        "stock_ledger_entries",
        "movement_type IN ('OPENING_CUTOVER', 'STOCKTAKE_GAIN', 'STOCKTAKE_LOSS', 'TRANSFER_OUT', 'TRANSFER_IN', 'TRANSFER_RETURN_IN', 'DAMAGE_LOSS', 'DISCREPANCY_IN', 'DISCREPANCY_OUT', 'REVERSAL_IN', 'REVERSAL_OUT', 'LEGACY_ADJUSTMENT', 'SNAPSHOT_RECONCILE', 'PURCHASE_RECEIPT', 'VENDOR_RETURN_OUT')",
    )
    op.create_check_constraint(
        "ck_stock_ledger_ref_doc_type",
        "stock_ledger_entries",
        "reference_doc_type IN ('CUTOVER', 'STOCKTAKE', 'TRANSFER', 'TRANSFER_RECEIPT', 'ADJUSTMENT_DOC', 'LEGACY_ADJUSTMENT', 'INVENTORY_IMPORT', 'GOODS_RECEIPT', 'VENDOR_RETURN')",
    )
