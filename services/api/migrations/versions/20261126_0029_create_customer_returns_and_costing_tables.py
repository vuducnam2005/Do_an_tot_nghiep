"""Create customer returns, historical cost-at-issue snapshots, and stock ledger constraints (FINANCE-31).

Revision ID: 20261126_0029
Revises: 20261126_0028
Create Date: 2026-11-26 10:50:00+00:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261126_0029"
down_revision = "20261126_0028"
branch_labels = None
depends_on = None

_MOVEMENT_TYPES_0028 = (
    "'OPENING_CUTOVER', 'STOCKTAKE_GAIN', 'STOCKTAKE_LOSS', 'TRANSFER_OUT', "
    "'TRANSFER_IN', 'TRANSFER_RETURN_IN', 'DAMAGE_LOSS', 'DISCREPANCY_IN', "
    "'DISCREPANCY_OUT', 'REVERSAL_IN', 'REVERSAL_OUT', 'LEGACY_ADJUSTMENT', "
    "'SNAPSHOT_RECONCILE', 'PURCHASE_RECEIPT', 'VENDOR_RETURN_OUT', 'SALE_ISSUE'"
)
_MOVEMENT_TYPES_0029 = (
    _MOVEMENT_TYPES_0028
    + ", 'CUSTOMER_RETURN_RESTOCK', 'CUSTOMER_RETURN_DAMAGED_IN', 'CUSTOMER_RETURN_DAMAGE_WRITEOFF'"
)

_REF_DOC_TYPES_0028 = (
    "'CUTOVER', 'STOCKTAKE', 'TRANSFER', 'TRANSFER_RECEIPT', 'ADJUSTMENT_DOC', "
    "'LEGACY_ADJUSTMENT', 'INVENTORY_IMPORT', 'GOODS_RECEIPT', 'VENDOR_RETURN', 'OPERATIONAL_SALE'"
)
_REF_DOC_TYPES_0029 = _REF_DOC_TYPES_0028 + ", 'CUSTOMER_RETURN'"

_OP_SALE_EVENTS_0028 = (
    "'DRAFT_CREATED', 'DRAFT_UPDATED', 'CONFIRMED_AND_ISSUED', 'PUBLISH_REQUESTED', 'CANCELLED'"
)
_OP_SALE_EVENTS_0029 = _OP_SALE_EVENTS_0028 + ", 'CUSTOMER_RETURN_POSTED'"


def upgrade() -> None:
    op.drop_constraint("ck_stock_ledger_movement_type", "stock_ledger_entries", type_="check")
    op.create_check_constraint(
        "ck_stock_ledger_movement_type",
        "stock_ledger_entries",
        f"movement_type IN ({_MOVEMENT_TYPES_0029})",
    )
    op.drop_constraint("ck_stock_ledger_ref_doc_type", "stock_ledger_entries", type_="check")
    op.create_check_constraint(
        "ck_stock_ledger_ref_doc_type",
        "stock_ledger_entries",
        f"reference_doc_type IN ({_REF_DOC_TYPES_0029})",
    )

    op.drop_constraint("ck_op_sale_events_type", "operational_sale_events", type_="check")
    op.create_check_constraint(
        "ck_op_sale_events_type",
        "operational_sale_events",
        f"event_type IN ({_OP_SALE_EVENTS_0029})",
    )

    op.create_table(
        "sale_line_cost_snapshots",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "operational_sale_id",
            sa.BigInteger(),
            sa.ForeignKey("operational_sale_orders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "operational_sale_line_id",
            sa.BigInteger(),
            sa.ForeignKey("operational_sale_lines.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "location_id",
            sa.BigInteger(),
            sa.ForeignKey("org_locations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            sa.BigInteger(),
            sa.ForeignKey("products.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "valuation_method",
            sa.String(length=40),
            nullable=False,
            server_default=sa.text("'WEIGHTED_AVERAGE_AT_ISSUE'"),
        ),
        sa.Column("cost_basis_status", sa.String(length=32), nullable=False),
        sa.Column("quantity_sold_snapshot", sa.Integer(), nullable=False),
        sa.Column("issued_base_qty", sa.Integer(), nullable=False),
        sa.Column("unit_cost_base_at_issue", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("cogs_amount_at_issue", sa.Numeric(precision=18, scale=0), nullable=True),
        sa.Column("returned_qty_sold", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("returned_base_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("restocked_base_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("damaged_base_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "reversed_net_revenue_amount",
            sa.Numeric(precision=18, scale=0),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "reversed_tax_amount",
            sa.Numeric(precision=18, scale=0),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("restocked_cogs_reversed_amount", sa.Numeric(precision=18, scale=0), nullable=True),
        sa.Column("damaged_return_cost_amount", sa.Numeric(precision=18, scale=0), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("operational_sale_line_id", name="uq_sale_line_cost_snapshots_line_id"),
        sa.CheckConstraint(
            "valuation_method IN ('WEIGHTED_AVERAGE_AT_ISSUE')",
            name="ck_slcs_valuation_method",
        ),
        sa.CheckConstraint(
            "cost_basis_status IN ('VERIFIED_WEIGHTED_AVG', 'PARTIAL_OPENING_UNVERIFIED', 'UNVERIFIED_OPENING_ONLY')",
            name="ck_slcs_cost_basis_status",
        ),
        sa.CheckConstraint("quantity_sold_snapshot >= 1", name="ck_slcs_qty_sold_pos"),
        sa.CheckConstraint("issued_base_qty >= 1", name="ck_slcs_issued_base_pos"),
        sa.CheckConstraint(
            "(cost_basis_status = 'VERIFIED_WEIGHTED_AVG' AND unit_cost_base_at_issue IS NOT NULL AND cogs_amount_at_issue IS NOT NULL) "
            "OR (cost_basis_status <> 'VERIFIED_WEIGHTED_AVG' AND unit_cost_base_at_issue IS NULL AND cogs_amount_at_issue IS NULL)",
            name="ck_slcs_verified_cost_nullability",
        ),
        sa.CheckConstraint(
            "unit_cost_base_at_issue IS NULL OR unit_cost_base_at_issue >= 0",
            name="ck_slcs_unit_cost_nonneg",
        ),
        sa.CheckConstraint(
            "cogs_amount_at_issue IS NULL OR cogs_amount_at_issue >= 0",
            name="ck_slcs_cogs_amt_nonneg",
        ),
        sa.CheckConstraint(
            "returned_qty_sold >= 0 AND returned_qty_sold <= quantity_sold_snapshot",
            name="ck_slcs_returned_qty_bounds",
        ),
        sa.CheckConstraint(
            "returned_base_qty >= 0 AND returned_base_qty <= issued_base_qty",
            name="ck_slcs_returned_base_bounds",
        ),
        sa.CheckConstraint("restocked_base_qty >= 0", name="ck_slcs_restocked_nonneg"),
        sa.CheckConstraint("damaged_base_qty >= 0", name="ck_slcs_damaged_nonneg"),
        sa.CheckConstraint(
            "returned_base_qty = restocked_base_qty + damaged_base_qty",
            name="ck_slcs_returned_split_math",
        ),
        sa.CheckConstraint("reversed_net_revenue_amount >= 0", name="ck_slcs_rev_net_nonneg"),
        sa.CheckConstraint("reversed_tax_amount >= 0", name="ck_slcs_rev_tax_nonneg"),
        sa.CheckConstraint(
            "restocked_cogs_reversed_amount IS NULL OR restocked_cogs_reversed_amount >= 0",
            name="ck_slcs_restock_cogs_nonneg",
        ),
        sa.CheckConstraint(
            "damaged_return_cost_amount IS NULL OR damaged_return_cost_amount >= 0",
            name="ck_slcs_damaged_cost_nonneg",
        ),
        sa.CheckConstraint(
            "cogs_amount_at_issue IS NULL OR "
            "(COALESCE(restocked_cogs_reversed_amount, 0) + COALESCE(damaged_return_cost_amount, 0) <= cogs_amount_at_issue)",
            name="ck_slcs_cogs_reversal_le_issue",
        ),
    )
    op.create_index(
        "ix_slcs_ns_sale_id",
        "sale_line_cost_snapshots",
        ["source_namespace", "operational_sale_id"],
    )
    op.create_index(
        "ix_slcs_ns_loc_prod",
        "sale_line_cost_snapshots",
        ["source_namespace", "location_id", "product_id"],
    )

    op.create_table(
        "sales_customer_returns",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("return_code", sa.String(length=40), nullable=False),
        sa.Column(
            "operational_sale_id",
            sa.BigInteger(),
            sa.ForeignKey("operational_sale_orders.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "location_id",
            sa.BigInteger(),
            sa.ForeignKey("org_locations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'POSTED'"),
        ),
        sa.Column("return_date", sa.Date(), nullable=False),
        sa.Column(
            "currency",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'VND'"),
        ),
        sa.Column("return_reason_category", sa.String(length=32), nullable=False),
        sa.Column("return_reason", sa.String(length=500), nullable=False),
        sa.Column("total_returned_items_count", sa.Integer(), nullable=False),
        sa.Column("total_returned_qty_sold", sa.Integer(), nullable=False),
        sa.Column("total_returned_base_qty", sa.Integer(), nullable=False),
        sa.Column("total_restocked_base_qty", sa.Integer(), nullable=False),
        sa.Column("total_damaged_base_qty", sa.Integer(), nullable=False),
        sa.Column("reversed_net_revenue_amount", sa.Numeric(precision=18, scale=0), nullable=False),
        sa.Column("reversed_tax_amount", sa.Numeric(precision=18, scale=0), nullable=False),
        sa.Column("max_refundable_amount", sa.Numeric(precision=18, scale=0), nullable=False),
        sa.Column("refund_amount", sa.Numeric(precision=18, scale=0), nullable=False),
        sa.Column("refund_method", sa.String(length=32), nullable=False),
        sa.Column("refund_status", sa.String(length=32), nullable=False),
        sa.Column(
            "refund_execution_mode",
            sa.String(length=40),
            nullable=False,
            server_default=sa.text("'MANUAL_RECORD_ONLY_NO_LIVE_BANK'"),
        ),
        sa.Column("manual_refund_ref", sa.String(length=120), nullable=True),
        sa.Column("refund_settlement_idempotency_key", sa.String(length=64), nullable=True),
        sa.Column("refunded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "refunded_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "has_unverified_cost_lines",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("verified_restocked_cogs_reversed_amount", sa.Numeric(precision=18, scale=0), nullable=True),
        sa.Column("verified_damaged_cost_amount", sa.Numeric(precision=18, scale=0), nullable=True),
        sa.Column("idempotency_key", sa.String(length=64), nullable=True),
        sa.Column("payload_hash", sa.String(length=64), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("source_namespace", "return_code", name="uq_cust_returns_ns_code"),
        sa.CheckConstraint("status IN ('POSTED')", name="ck_cust_returns_status"),
        sa.CheckConstraint("currency IN ('VND')", name="ck_cust_returns_currency_vnd"),
        sa.CheckConstraint(
            "return_reason_category IN ('DEFECTIVE_PRODUCT', 'WRONG_ITEM', 'CUSTOMER_CHANGED_MIND', 'PACKAGING_DAMAGE', 'EXPIRY_ISSUE', 'OTHER')",
            name="ck_cust_returns_reason_cat",
        ),
        sa.CheckConstraint("total_returned_items_count >= 1", name="ck_cust_returns_items_pos"),
        sa.CheckConstraint("total_returned_qty_sold >= 1", name="ck_cust_returns_qty_sold_pos"),
        sa.CheckConstraint("total_returned_base_qty >= 1", name="ck_cust_returns_base_qty_pos"),
        sa.CheckConstraint("total_restocked_base_qty >= 0", name="ck_cust_returns_restock_nonneg"),
        sa.CheckConstraint("total_damaged_base_qty >= 0", name="ck_cust_returns_damaged_nonneg"),
        sa.CheckConstraint(
            "total_returned_base_qty = total_restocked_base_qty + total_damaged_base_qty",
            name="ck_cust_returns_split_math",
        ),
        sa.CheckConstraint("reversed_net_revenue_amount >= 0", name="ck_cust_returns_rev_net_nonneg"),
        sa.CheckConstraint("reversed_tax_amount >= 0", name="ck_cust_returns_rev_tax_nonneg"),
        sa.CheckConstraint(
            "max_refundable_amount = reversed_net_revenue_amount + reversed_tax_amount",
            name="ck_cust_returns_max_refund_math",
        ),
        sa.CheckConstraint(
            "refund_amount >= 0 AND refund_amount <= max_refundable_amount",
            name="ck_cust_returns_no_over_refund",
        ),
        sa.CheckConstraint(
            "refund_method IN ('CASH_MANUAL', 'BANK_TRANSFER_MANUAL', 'CARD_POS_MANUAL', 'EWALLET_MANUAL', 'STORE_CREDIT_MANUAL', 'NONE_UNPAID_ORDER')",
            name="ck_cust_returns_refund_method",
        ),
        sa.CheckConstraint(
            "refund_status IN ('PENDING_MANUAL', 'REFUNDED_MANUAL', 'NO_REFUND_UNPAID_ORDER')",
            name="ck_cust_returns_refund_status",
        ),
        sa.CheckConstraint(
            "refund_execution_mode IN ('MANUAL_RECORD_ONLY_NO_LIVE_BANK')",
            name="ck_cust_returns_no_live_bank",
        ),
        sa.CheckConstraint(
            "(refund_status = 'NO_REFUND_UNPAID_ORDER' AND refund_amount = 0) OR (refund_status <> 'NO_REFUND_UNPAID_ORDER')",
            name="ck_cust_returns_unpaid_zero_refund",
        ),
    )
    op.create_index(
        "uq_cust_returns_ns_idem",
        "sales_customer_returns",
        ["source_namespace", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.create_index(
        "ix_cust_returns_ns_date_id",
        "sales_customer_returns",
        ["source_namespace", "return_date", "id"],
    )
    op.create_index(
        "ix_cust_returns_ns_loc_date",
        "sales_customer_returns",
        ["source_namespace", "location_id", "return_date"],
    )
    op.create_index(
        "ix_cust_returns_sale_id",
        "sales_customer_returns",
        ["operational_sale_id"],
    )

    op.create_table(
        "sales_customer_return_lines",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "customer_return_id",
            sa.BigInteger(),
            sa.ForeignKey("sales_customer_returns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "operational_sale_line_id",
            sa.BigInteger(),
            sa.ForeignKey("operational_sale_lines.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            sa.BigInteger(),
            sa.ForeignKey("products.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("external_product_id_snapshot", sa.String(length=128), nullable=False),
        sa.Column("product_name_snapshot", sa.String(length=255), nullable=False),
        sa.Column("category_name_snapshot", sa.String(length=120), nullable=False),
        sa.Column("selling_unit_snapshot", sa.String(length=32), nullable=False),
        sa.Column("base_stock_unit_snapshot", sa.String(length=32), nullable=False),
        sa.Column("unit_conversion_factor_snapshot", sa.Integer(), nullable=False),
        sa.Column("item_condition", sa.String(length=24), nullable=False),
        sa.Column("return_quantity_sold", sa.Integer(), nullable=False),
        sa.Column("return_base_qty", sa.Integer(), nullable=False),
        sa.Column("reversed_net_revenue_amount", sa.Numeric(precision=18, scale=0), nullable=False),
        sa.Column("reversed_tax_amount", sa.Numeric(precision=18, scale=0), nullable=False),
        sa.Column("max_refundable_line_amount", sa.Numeric(precision=18, scale=0), nullable=False),
        sa.Column("original_cost_basis_status", sa.String(length=32), nullable=False),
        sa.Column("original_unit_cost_base", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("original_line_cost_amount", sa.Numeric(precision=18, scale=0), nullable=True),
        sa.Column("restocked_cogs_reversed_amount", sa.Numeric(precision=18, scale=0), nullable=True),
        sa.Column("damaged_return_cost_amount", sa.Numeric(precision=18, scale=0), nullable=True),
        sa.Column("restock_ledger_entry_public_id", sa.String(length=32), nullable=True),
        sa.Column("damage_writeoff_ledger_entry_public_id", sa.String(length=32), nullable=True),
        sa.Column("line_note", sa.String(length=300), nullable=True),
        sa.UniqueConstraint(
            "customer_return_id",
            "operational_sale_line_id",
            "item_condition",
            name="uq_cust_return_lines_ret_saleline_cond",
        ),
        sa.CheckConstraint(
            "item_condition IN ('RESTOCKABLE', 'DAMAGED')",
            name="ck_cust_return_lines_condition",
        ),
        sa.CheckConstraint("unit_conversion_factor_snapshot >= 1", name="ck_cust_return_lines_conv_pos"),
        sa.CheckConstraint("return_quantity_sold >= 1", name="ck_cust_return_lines_qty_pos"),
        sa.CheckConstraint(
            "return_base_qty = return_quantity_sold * unit_conversion_factor_snapshot",
            name="ck_cust_return_lines_base_math",
        ),
        sa.CheckConstraint("reversed_net_revenue_amount >= 0", name="ck_cust_return_lines_rev_net_nonneg"),
        sa.CheckConstraint("reversed_tax_amount >= 0", name="ck_cust_return_lines_rev_tax_nonneg"),
        sa.CheckConstraint(
            "max_refundable_line_amount = reversed_net_revenue_amount + reversed_tax_amount",
            name="ck_cust_return_lines_max_ref_math",
        ),
        sa.CheckConstraint(
            "original_cost_basis_status IN ('VERIFIED_WEIGHTED_AVG', 'PARTIAL_OPENING_UNVERIFIED', 'UNVERIFIED_OPENING_ONLY')",
            name="ck_cust_return_lines_cost_status",
        ),
        sa.CheckConstraint(
            "(original_cost_basis_status = 'VERIFIED_WEIGHTED_AVG' AND original_unit_cost_base IS NOT NULL AND original_line_cost_amount IS NOT NULL) "
            "OR (original_cost_basis_status <> 'VERIFIED_WEIGHTED_AVG' AND original_unit_cost_base IS NULL AND original_line_cost_amount IS NULL AND restocked_cogs_reversed_amount IS NULL AND damaged_return_cost_amount IS NULL)",
            name="ck_cust_return_lines_cost_nullability",
        ),
        sa.CheckConstraint(
            "original_unit_cost_base IS NULL OR original_unit_cost_base >= 0",
            name="ck_cust_return_lines_unit_cost_nonneg",
        ),
        sa.CheckConstraint(
            "original_line_cost_amount IS NULL OR original_line_cost_amount >= 0",
            name="ck_cust_return_lines_orig_cost_nonneg",
        ),
    )
    op.create_index(
        "ix_cust_return_lines_ret_id",
        "sales_customer_return_lines",
        ["customer_return_id"],
    )
    op.create_index(
        "ix_cust_return_lines_sale_line_id",
        "sales_customer_return_lines",
        ["operational_sale_line_id"],
    )
    op.create_index(
        "ix_cust_return_lines_prod_id",
        "sales_customer_return_lines",
        ["product_id"],
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "DELETE FROM stock_ledger_entries "
            "WHERE movement_type IN ('CUSTOMER_RETURN_RESTOCK', 'CUSTOMER_RETURN_DAMAGED_IN', 'CUSTOMER_RETURN_DAMAGE_WRITEOFF') "
            "OR reference_doc_type = 'CUSTOMER_RETURN'"
        )
    )
    op.execute(
        sa.text(
            "DELETE FROM operational_sale_events WHERE event_type = 'CUSTOMER_RETURN_POSTED'"
        )
    )

    op.drop_index("ix_cust_return_lines_prod_id", table_name="sales_customer_return_lines")
    op.drop_index("ix_cust_return_lines_sale_line_id", table_name="sales_customer_return_lines")
    op.drop_index("ix_cust_return_lines_ret_id", table_name="sales_customer_return_lines")
    op.drop_table("sales_customer_return_lines")

    op.drop_index("ix_cust_returns_sale_id", table_name="sales_customer_returns")
    op.drop_index("ix_cust_returns_ns_loc_date", table_name="sales_customer_returns")
    op.drop_index("ix_cust_returns_ns_date_id", table_name="sales_customer_returns")
    op.drop_index("uq_cust_returns_ns_idem", table_name="sales_customer_returns")
    op.drop_table("sales_customer_returns")

    op.drop_index("ix_slcs_ns_loc_prod", table_name="sale_line_cost_snapshots")
    op.drop_index("ix_slcs_ns_sale_id", table_name="sale_line_cost_snapshots")
    op.drop_table("sale_line_cost_snapshots")

    op.drop_constraint("ck_op_sale_events_type", "operational_sale_events", type_="check")
    op.create_check_constraint(
        "ck_op_sale_events_type",
        "operational_sale_events",
        f"event_type IN ({_OP_SALE_EVENTS_0028})",
    )

    op.drop_constraint("ck_stock_ledger_ref_doc_type", "stock_ledger_entries", type_="check")
    op.create_check_constraint(
        "ck_stock_ledger_ref_doc_type",
        "stock_ledger_entries",
        f"reference_doc_type IN ({_REF_DOC_TYPES_0028})",
    )
    op.drop_constraint("ck_stock_ledger_movement_type", "stock_ledger_entries", type_="check")
    op.create_check_constraint(
        "ck_stock_ledger_movement_type",
        "stock_ledger_entries",
        f"movement_type IN ({_MOVEMENT_TYPES_0028})",
    )
