"""create suppliers, supplier terms, purchase orders, goods receipts, vendor returns, and cost snapshots tables

Revision ID: 20261126_0027
Revises: 20261126_0026
Create Date: 2026-11-26 07:20:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261126_0027"
down_revision = "20261126_0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "stock_balances",
        sa.Column("pending_po_inbound_quantity", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "stock_balances",
        sa.Column("verified_costed_quantity", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "stock_balances",
        sa.Column(
            "verified_cost_pool_amount",
            sa.Numeric(18, 2),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.add_column(
        "stock_balances",
        sa.Column("latest_verified_unit_cost", sa.Numeric(18, 4), nullable=True),
    )
    op.create_check_constraint(
        "ck_stock_balances_pending_po_nonneg",
        "stock_balances",
        "pending_po_inbound_quantity >= 0",
    )
    op.create_check_constraint(
        "ck_stock_balances_verified_cost_qty_nonneg",
        "stock_balances",
        "verified_costed_quantity >= 0",
    )
    op.create_check_constraint(
        "ck_stock_balances_verified_cost_pool_nonneg",
        "stock_balances",
        "verified_cost_pool_amount >= 0",
    )
    op.create_check_constraint(
        "ck_stock_balances_latest_cost_nonneg",
        "stock_balances",
        "latest_verified_unit_cost IS NULL OR latest_verified_unit_cost >= 0",
    )

    op.drop_constraint("ck_stock_ledger_movement_type", "stock_ledger_entries", type_="check")
    op.drop_constraint("ck_stock_ledger_cost_status", "stock_ledger_entries", type_="check")
    op.drop_constraint("ck_stock_ledger_ref_doc_type", "stock_ledger_entries", type_="check")
    op.create_check_constraint(
        "ck_stock_ledger_movement_type",
        "stock_ledger_entries",
        "movement_type IN ('OPENING_CUTOVER', 'STOCKTAKE_GAIN', 'STOCKTAKE_LOSS', 'TRANSFER_OUT', 'TRANSFER_IN', 'TRANSFER_RETURN_IN', 'DAMAGE_LOSS', 'DISCREPANCY_IN', 'DISCREPANCY_OUT', 'REVERSAL_IN', 'REVERSAL_OUT', 'LEGACY_ADJUSTMENT', 'SNAPSHOT_RECONCILE', 'PURCHASE_RECEIPT', 'VENDOR_RETURN_OUT')",
    )
    op.create_check_constraint(
        "ck_stock_ledger_cost_status",
        "stock_ledger_entries",
        "cost_basis_status IN ('UNVERIFIED_OPENING_COST', 'NOT_APPLICABLE_NO_COST', 'VERIFIED_RECEIPT_COST')",
    )
    op.create_check_constraint(
        "ck_stock_ledger_ref_doc_type",
        "stock_ledger_entries",
        "reference_doc_type IN ('CUTOVER', 'STOCKTAKE', 'TRANSFER', 'TRANSFER_RECEIPT', 'ADJUSTMENT_DOC', 'LEGACY_ADJUSTMENT', 'INVENTORY_IMPORT', 'GOODS_RECEIPT', 'VENDOR_RETURN')",
    )

    op.create_table(
        "suppliers",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("supplier_code", sa.String(length=48), nullable=False),
        sa.Column("supplier_name", sa.String(length=200), nullable=False),
        sa.Column("contact_name", sa.String(length=120), nullable=True),
        sa.Column("phone", sa.String(length=40), nullable=True),
        sa.Column("email", sa.String(length=160), nullable=True),
        sa.Column("address", sa.String(length=300), nullable=True),
        sa.Column("tax_code", sa.String(length=48), nullable=True),
        sa.Column("default_lead_time_days", sa.Integer(), nullable=False, server_default=sa.text("3")),
        sa.Column("payment_terms_days", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("payment_terms_note", sa.String(length=300), nullable=True),
        sa.Column("currency", sa.String(length=16), nullable=False, server_default=sa.text("'VND'")),
        sa.Column("status", sa.String(length=24), nullable=False, server_default=sa.text("'ACTIVE'")),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("source_namespace", "supplier_code", name="uq_suppliers_ns_code"),
        sa.CheckConstraint("status IN ('ACTIVE', 'INACTIVE')", name="ck_suppliers_status"),
        sa.CheckConstraint("default_lead_time_days >= 0 AND default_lead_time_days <= 365", name="ck_suppliers_lead_time_bounds"),
        sa.CheckConstraint("payment_terms_days >= 0 AND payment_terms_days <= 365", name="ck_suppliers_payment_terms_bounds"),
        sa.CheckConstraint("currency IN ('VND')", name="ck_suppliers_currency_vnd"),
    )
    op.create_index("ix_suppliers_ns_status_name", "suppliers", ["source_namespace", "status", "supplier_name"])

    op.create_table(
        "supplier_product_terms",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("supplier_id", sa.BigInteger(), sa.ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("supplier_product_code", sa.String(length=80), nullable=True),
        sa.Column("purchase_unit", sa.String(length=32), nullable=False),
        sa.Column("base_stock_unit", sa.String(length=32), nullable=False),
        sa.Column("unit_conversion_factor", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("contract_unit_price", sa.Numeric(18, 2), nullable=False),
        sa.Column("lead_time_days", sa.Integer(), nullable=False, server_default=sa.text("3")),
        sa.Column("moq_purchase_units", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("order_multiple_purchase_units", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("safety_stock_units", sa.Integer(), nullable=True),
        sa.Column("is_preferred", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("notes", sa.String(length=400), nullable=True),
        sa.Column("created_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("source_namespace", "supplier_id", "product_id", name="uq_spt_ns_sup_prod"),
        sa.CheckConstraint("unit_conversion_factor >= 1 AND unit_conversion_factor <= 100000", name="ck_spt_conv_bounds"),
        sa.CheckConstraint("contract_unit_price >= 0", name="ck_spt_price_nonneg"),
        sa.CheckConstraint("lead_time_days >= 0 AND lead_time_days <= 365", name="ck_spt_lead_time_bounds"),
        sa.CheckConstraint("moq_purchase_units >= 1 AND moq_purchase_units <= 1000000", name="ck_spt_moq_pos"),
        sa.CheckConstraint("order_multiple_purchase_units >= 1 AND order_multiple_purchase_units <= 100000", name="ck_spt_multiple_pos"),
        sa.CheckConstraint("safety_stock_units IS NULL OR (safety_stock_units >= 0 AND safety_stock_units <= 1000000)", name="ck_spt_safety_nonneg"),
    )
    op.create_index("ix_spt_ns_prod_active", "supplier_product_terms", ["source_namespace", "product_id", "is_active"])
    op.create_index("ix_spt_ns_sup_active", "supplier_product_terms", ["source_namespace", "supplier_id", "is_active"])
    op.create_index(
        "uq_spt_preferred_per_product",
        "supplier_product_terms",
        ["source_namespace", "product_id"],
        unique=True,
        postgresql_where=sa.text("is_preferred IS TRUE AND is_active IS TRUE"),
    )

    op.create_table(
        "purchase_orders",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("po_code", sa.String(length=40), nullable=False),
        sa.Column("supplier_id", sa.BigInteger(), sa.ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("destination_location_id", sa.BigInteger(), sa.ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default=sa.text("'DRAFT'")),
        sa.Column("order_date", sa.Date(), nullable=False),
        sa.Column("expected_delivery_date", sa.Date(), nullable=False),
        sa.Column("currency", sa.String(length=16), nullable=False, server_default=sa.text("'VND'")),
        sa.Column("over_receipt_policy", sa.String(length=32), nullable=False, server_default=sa.text("'STRICT_NO_OVER_RECEIPT'")),
        sa.Column("payment_settlement_status", sa.String(length=32), nullable=False, server_default=sa.text("'UNTRACKED_NO_AP_SCOPE'")),
        sa.Column("payment_terms_days_snapshot", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("total_ordered_amount", sa.Numeric(18, 2), nullable=False, server_default=sa.text("0")),
        sa.Column("total_received_actual_amount", sa.Numeric(18, 2), nullable=False, server_default=sa.text("0")),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("cancel_or_close_reason", sa.String(length=500), nullable=True),
        sa.Column("create_idempotency_key", sa.String(length=64), nullable=True),
        sa.Column("create_payload_hash", sa.String(length=64), nullable=True),
        sa.Column("approve_idempotency_key", sa.String(length=64), nullable=True),
        sa.Column("created_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("submitted_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("closed_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("cancelled_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("source_namespace", "po_code", name="uq_purchase_orders_ns_code"),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'SUBMITTED', 'APPROVED', 'PARTIALLY_RECEIVED', 'RECEIVED', 'CLOSED', 'CANCELLED')",
            name="ck_purchase_orders_status",
        ),
        sa.CheckConstraint("expected_delivery_date >= order_date", name="ck_purchase_orders_delivery_after_order"),
        sa.CheckConstraint("currency IN ('VND')", name="ck_purchase_orders_currency_vnd"),
        sa.CheckConstraint("over_receipt_policy IN ('STRICT_NO_OVER_RECEIPT')", name="ck_purchase_orders_over_receipt_policy"),
        sa.CheckConstraint("payment_settlement_status IN ('UNTRACKED_NO_AP_SCOPE')", name="ck_purchase_orders_payment_untracked"),
        sa.CheckConstraint("payment_terms_days_snapshot >= 0 AND payment_terms_days_snapshot <= 365", name="ck_purchase_orders_payment_terms_bounds"),
        sa.CheckConstraint("total_ordered_amount >= 0", name="ck_purchase_orders_ordered_amt_nonneg"),
        sa.CheckConstraint("total_received_actual_amount >= 0", name="ck_purchase_orders_received_amt_nonneg"),
    )
    op.create_index("ix_purchase_orders_ns_status_created", "purchase_orders", ["source_namespace", "status", "created_at"])
    op.create_index("ix_purchase_orders_ns_loc_status", "purchase_orders", ["source_namespace", "destination_location_id", "status"])
    op.create_index(
        "uq_purchase_orders_ns_create_idemp",
        "purchase_orders",
        ["source_namespace", "create_idempotency_key"],
        unique=True,
        postgresql_where=sa.text("create_idempotency_key IS NOT NULL"),
    )

    op.create_table(
        "purchase_order_lines",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("purchase_order_id", sa.BigInteger(), sa.ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("supplier_term_id", sa.BigInteger(), sa.ForeignKey("supplier_product_terms.id", ondelete="SET NULL"), nullable=True),
        sa.Column("purchase_unit", sa.String(length=32), nullable=False),
        sa.Column("base_stock_unit", sa.String(length=32), nullable=False),
        sa.Column("unit_conversion_factor", sa.Integer(), nullable=False),
        sa.Column("ordered_purchase_qty", sa.Integer(), nullable=False),
        sa.Column("ordered_base_qty", sa.Integer(), nullable=False),
        sa.Column("po_unit_price_purchase", sa.Numeric(18, 2), nullable=False),
        sa.Column("po_unit_cost_base", sa.Numeric(18, 4), nullable=False),
        sa.Column("line_ordered_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("lead_time_days_snapshot", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("moq_purchase_units_snapshot", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("received_accepted_base_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("damaged_at_receipt_base_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("shortage_at_receipt_base_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("closed_unfulfilled_base_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("remaining_base_qty", sa.Integer(), nullable=False),
        sa.Column("returned_to_vendor_base_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("line_note", sa.String(length=300), nullable=True),
        sa.UniqueConstraint("purchase_order_id", "product_id", name="uq_po_lines_po_prod"),
        sa.CheckConstraint("unit_conversion_factor >= 1", name="ck_po_lines_conv_pos"),
        sa.CheckConstraint("ordered_purchase_qty >= 1", name="ck_po_lines_ord_purch_pos"),
        sa.CheckConstraint("ordered_base_qty = ordered_purchase_qty * unit_conversion_factor", name="ck_po_lines_conv_math"),
        sa.CheckConstraint("po_unit_price_purchase >= 0", name="ck_po_lines_price_purch_nonneg"),
        sa.CheckConstraint("po_unit_cost_base >= 0", name="ck_po_lines_cost_base_nonneg"),
        sa.CheckConstraint("line_ordered_amount >= 0", name="ck_po_lines_amt_nonneg"),
        sa.CheckConstraint("lead_time_days_snapshot >= 0", name="ck_po_lines_lead_nonneg"),
        sa.CheckConstraint("moq_purchase_units_snapshot >= 1", name="ck_po_lines_moq_pos"),
        sa.CheckConstraint("received_accepted_base_qty >= 0", name="ck_po_lines_recv_nonneg"),
        sa.CheckConstraint("damaged_at_receipt_base_qty >= 0", name="ck_po_lines_dmg_nonneg"),
        sa.CheckConstraint("shortage_at_receipt_base_qty >= 0", name="ck_po_lines_short_nonneg"),
        sa.CheckConstraint("closed_unfulfilled_base_qty >= 0", name="ck_po_lines_closed_nonneg"),
        sa.CheckConstraint("remaining_base_qty >= 0", name="ck_po_lines_rem_nonneg"),
        sa.CheckConstraint(
            "received_accepted_base_qty + closed_unfulfilled_base_qty + remaining_base_qty = ordered_base_qty",
            name="ck_po_lines_conservation",
        ),
        sa.CheckConstraint(
            "returned_to_vendor_base_qty >= 0 AND returned_to_vendor_base_qty <= received_accepted_base_qty",
            name="ck_po_lines_returned_bounds",
        ),
    )

    op.create_table(
        "purchase_order_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("purchase_order_id", sa.BigInteger(), sa.ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("from_status", sa.String(length=24), nullable=True),
        sa.Column("to_status", sa.String(length=24), nullable=False),
        sa.Column("reference_code", sa.String(length=48), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=False),
        sa.Column("actor_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "event_type IN ('CREATED_DRAFT', 'SUBMITTED', 'APPROVED', 'RECEIPT_POSTED', 'VENDOR_RETURN_POSTED', 'REMAINING_CLOSED', 'CANCELLED')",
            name="ck_po_events_type",
        ),
    )
    op.create_index("ix_po_events_po_created", "purchase_order_events", ["purchase_order_id", "created_at"])

    op.create_table(
        "goods_receipts",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("receipt_code", sa.String(length=40), nullable=False),
        sa.Column("purchase_order_id", sa.BigInteger(), sa.ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("supplier_id", sa.BigInteger(), sa.ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("destination_location_id", sa.BigInteger(), sa.ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default=sa.text("'POSTED'")),
        sa.Column("supplier_delivery_ref", sa.String(length=80), nullable=True),
        sa.Column("total_accepted_base_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("total_damaged_base_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("total_shortage_base_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("total_actual_cost_amount", sa.Numeric(18, 2), nullable=False, server_default=sa.text("0")),
        sa.Column("payment_settlement_status", sa.String(length=32), nullable=False, server_default=sa.text("'UNTRACKED_NO_AP_SCOPE'")),
        sa.Column("idempotency_key", sa.String(length=64), nullable=True),
        sa.Column("payload_hash", sa.String(length=64), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("received_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("source_namespace", "receipt_code", name="uq_goods_receipts_ns_code"),
        sa.CheckConstraint("status IN ('POSTED')", name="ck_goods_receipts_status"),
        sa.CheckConstraint("total_accepted_base_qty >= 0", name="ck_goods_receipts_acc_nonneg"),
        sa.CheckConstraint("total_damaged_base_qty >= 0", name="ck_goods_receipts_dmg_nonneg"),
        sa.CheckConstraint("total_shortage_base_qty >= 0", name="ck_goods_receipts_short_nonneg"),
        sa.CheckConstraint(
            "total_accepted_base_qty + total_damaged_base_qty + total_shortage_base_qty > 0",
            name="ck_goods_receipts_any_pos",
        ),
        sa.CheckConstraint("total_actual_cost_amount >= 0", name="ck_goods_receipts_cost_nonneg"),
        sa.CheckConstraint("payment_settlement_status IN ('UNTRACKED_NO_AP_SCOPE')", name="ck_goods_receipts_payment_untracked"),
    )
    op.create_index("ix_goods_receipts_ns_po_recv", "goods_receipts", ["source_namespace", "purchase_order_id", "received_at"])
    op.create_index("ix_goods_receipts_ns_loc_recv", "goods_receipts", ["source_namespace", "destination_location_id", "received_at"])
    op.create_index(
        "uq_goods_receipts_po_idemp",
        "goods_receipts",
        ["purchase_order_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    op.create_table(
        "goods_receipt_lines",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("goods_receipt_id", sa.BigInteger(), sa.ForeignKey("goods_receipts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("purchase_order_line_id", sa.BigInteger(), sa.ForeignKey("purchase_order_lines.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("purchase_unit", sa.String(length=32), nullable=False),
        sa.Column("base_stock_unit", sa.String(length=32), nullable=False),
        sa.Column("unit_conversion_factor", sa.Integer(), nullable=False),
        sa.Column("accepted_base_qty", sa.Integer(), nullable=False),
        sa.Column("damaged_base_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("shortage_base_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("close_discrepancy_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("returned_base_qty", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("po_unit_cost_base_snapshot", sa.Numeric(18, 4), nullable=False),
        sa.Column("actual_unit_price_purchase", sa.Numeric(18, 2), nullable=False),
        sa.Column("landed_extra_cost_amount", sa.Numeric(18, 2), nullable=False, server_default=sa.text("0")),
        sa.Column("actual_unit_cost_base", sa.Numeric(18, 4), nullable=False),
        sa.Column("actual_line_total_cost", sa.Numeric(18, 2), nullable=False),
        sa.Column("discrepancy_note", sa.String(length=300), nullable=True),
        sa.Column("ledger_entry_public_id", sa.String(length=32), nullable=True),
        sa.UniqueConstraint("goods_receipt_id", "product_id", name="uq_grn_lines_grn_prod"),
        sa.CheckConstraint("unit_conversion_factor >= 1", name="ck_grn_lines_conv_pos"),
        sa.CheckConstraint("accepted_base_qty >= 0", name="ck_grn_lines_acc_nonneg"),
        sa.CheckConstraint("damaged_base_qty >= 0", name="ck_grn_lines_dmg_nonneg"),
        sa.CheckConstraint("shortage_base_qty >= 0", name="ck_grn_lines_short_nonneg"),
        sa.CheckConstraint("accepted_base_qty + damaged_base_qty + shortage_base_qty > 0", name="ck_grn_lines_any_pos"),
        sa.CheckConstraint("close_discrepancy_qty >= 0 AND close_discrepancy_qty <= damaged_base_qty + shortage_base_qty", name="ck_grn_lines_close_disc_bounds"),
        sa.CheckConstraint("returned_base_qty >= 0 AND returned_base_qty <= accepted_base_qty", name="ck_grn_lines_returned_bounds"),
        sa.CheckConstraint("po_unit_cost_base_snapshot >= 0", name="ck_grn_lines_po_cost_nonneg"),
        sa.CheckConstraint("actual_unit_price_purchase >= 0", name="ck_grn_lines_actual_purch_nonneg"),
        sa.CheckConstraint("landed_extra_cost_amount >= 0", name="ck_grn_lines_landed_nonneg"),
        sa.CheckConstraint("actual_unit_cost_base >= 0", name="ck_grn_lines_actual_base_nonneg"),
        sa.CheckConstraint("actual_line_total_cost >= 0", name="ck_grn_lines_total_cost_nonneg"),
    )

    op.create_table(
        "purchase_vendor_returns",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("return_code", sa.String(length=40), nullable=False),
        sa.Column("goods_receipt_id", sa.BigInteger(), sa.ForeignKey("goods_receipts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("purchase_order_id", sa.BigInteger(), sa.ForeignKey("purchase_orders.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("supplier_id", sa.BigInteger(), sa.ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("location_id", sa.BigInteger(), sa.ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default=sa.text("'POSTED'")),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("total_returned_base_qty", sa.Integer(), nullable=False),
        sa.Column("total_reversed_cost_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("payment_settlement_status", sa.String(length=32), nullable=False, server_default=sa.text("'UNTRACKED_NO_AP_SCOPE'")),
        sa.Column("idempotency_key", sa.String(length=64), nullable=True),
        sa.Column("payload_hash", sa.String(length=64), nullable=True),
        sa.Column("created_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("returned_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("source_namespace", "return_code", name="uq_vendor_returns_ns_code"),
        sa.CheckConstraint("status IN ('POSTED')", name="ck_vendor_returns_status"),
        sa.CheckConstraint("total_returned_base_qty > 0", name="ck_vendor_returns_qty_pos"),
        sa.CheckConstraint("total_reversed_cost_amount >= 0", name="ck_vendor_returns_cost_nonneg"),
        sa.CheckConstraint("payment_settlement_status IN ('UNTRACKED_NO_AP_SCOPE')", name="ck_vendor_returns_payment_untracked"),
    )
    op.create_index("ix_vendor_returns_ns_grn", "purchase_vendor_returns", ["source_namespace", "goods_receipt_id", "returned_at"])
    op.create_index(
        "uq_vendor_returns_grn_idemp",
        "purchase_vendor_returns",
        ["goods_receipt_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    op.create_table(
        "purchase_vendor_return_lines",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("vendor_return_id", sa.BigInteger(), sa.ForeignKey("purchase_vendor_returns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("goods_receipt_line_id", sa.BigInteger(), sa.ForeignKey("goods_receipt_lines.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("return_base_qty", sa.Integer(), nullable=False),
        sa.Column("unit_cost_base", sa.Numeric(18, 4), nullable=False),
        sa.Column("reversed_cost_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("line_reason", sa.String(length=300), nullable=True),
        sa.Column("ledger_entry_public_id", sa.String(length=32), nullable=False),
        sa.UniqueConstraint("vendor_return_id", "product_id", name="uq_vret_lines_ret_prod"),
        sa.CheckConstraint("return_base_qty > 0", name="ck_vret_lines_qty_pos"),
        sa.CheckConstraint("unit_cost_base >= 0", name="ck_vret_lines_cost_nonneg"),
        sa.CheckConstraint("reversed_cost_amount >= 0", name="ck_vret_lines_amt_nonneg"),
    )

    op.create_table(
        "purchase_cost_snapshots",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("location_id", sa.BigInteger(), sa.ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("supplier_id", sa.BigInteger(), sa.ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("purchase_order_id", sa.BigInteger(), sa.ForeignKey("purchase_orders.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("goods_receipt_id", sa.BigInteger(), sa.ForeignKey("goods_receipts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("source_doc_code", sa.String(length=48), nullable=False),
        sa.Column("quantity_delta_base", sa.Integer(), nullable=False),
        sa.Column("unit_cost_base", sa.Numeric(18, 4), nullable=False),
        sa.Column("line_total_cost_delta", sa.Numeric(18, 2), nullable=False),
        sa.Column("weighted_avg_verified_cost_after", sa.Numeric(18, 4), nullable=True),
        sa.Column("verified_costed_qty_after", sa.Integer(), nullable=False),
        sa.Column("verified_cost_pool_after", sa.Numeric(18, 2), nullable=False),
        sa.Column("cost_basis_status", sa.String(length=32), nullable=False, server_default=sa.text("'VERIFIED_RECEIPT_COST'")),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("event_type IN ('RECEIPT_COSTED', 'VENDOR_RETURN_COST_REVERSAL')", name="ck_pcs_event_type"),
        sa.CheckConstraint("quantity_delta_base <> 0", name="ck_pcs_qty_delta_nonzero"),
        sa.CheckConstraint("unit_cost_base >= 0", name="ck_pcs_unit_cost_nonneg"),
        sa.CheckConstraint("verified_costed_qty_after >= 0", name="ck_pcs_qty_after_nonneg"),
        sa.CheckConstraint("verified_cost_pool_after >= 0", name="ck_pcs_pool_after_nonneg"),
        sa.CheckConstraint("cost_basis_status IN ('VERIFIED_RECEIPT_COST')", name="ck_pcs_cost_basis_verified"),
    )
    op.create_index("ix_pcs_ns_loc_prod_occurred", "purchase_cost_snapshots", ["source_namespace", "location_id", "product_id", "occurred_at", "id"])


def downgrade() -> None:
    op.drop_index("ix_pcs_ns_loc_prod_occurred", table_name="purchase_cost_snapshots")
    op.drop_table("purchase_cost_snapshots")

    op.drop_table("purchase_vendor_return_lines")
    op.drop_index("uq_vendor_returns_grn_idemp", table_name="purchase_vendor_returns")
    op.drop_index("ix_vendor_returns_ns_grn", table_name="purchase_vendor_returns")
    op.drop_table("purchase_vendor_returns")

    op.drop_table("goods_receipt_lines")
    op.drop_index("uq_goods_receipts_po_idemp", table_name="goods_receipts")
    op.drop_index("ix_goods_receipts_ns_loc_recv", table_name="goods_receipts")
    op.drop_index("ix_goods_receipts_ns_po_recv", table_name="goods_receipts")
    op.drop_table("goods_receipts")

    op.drop_index("ix_po_events_po_created", table_name="purchase_order_events")
    op.drop_table("purchase_order_events")
    op.drop_table("purchase_order_lines")
    op.drop_index("uq_purchase_orders_ns_create_idemp", table_name="purchase_orders")
    op.drop_index("ix_purchase_orders_ns_loc_status", table_name="purchase_orders")
    op.drop_index("ix_purchase_orders_ns_status_created", table_name="purchase_orders")
    op.drop_table("purchase_orders")

    op.drop_index("uq_spt_preferred_per_product", table_name="supplier_product_terms")
    op.drop_index("ix_spt_ns_sup_active", table_name="supplier_product_terms")
    op.drop_index("ix_spt_ns_prod_active", table_name="supplier_product_terms")
    op.drop_table("supplier_product_terms")

    op.drop_index("ix_suppliers_ns_status_name", table_name="suppliers")
    op.drop_table("suppliers")

    op.execute(
        sa.text(
            "DELETE FROM stock_ledger_entries WHERE movement_type IN ('PURCHASE_RECEIPT', 'VENDOR_RETURN_OUT') "
            "OR cost_basis_status = 'VERIFIED_RECEIPT_COST' "
            "OR reference_doc_type IN ('GOODS_RECEIPT', 'VENDOR_RETURN')"
        )
    )
    op.drop_constraint("ck_stock_ledger_ref_doc_type", "stock_ledger_entries", type_="check")
    op.drop_constraint("ck_stock_ledger_cost_status", "stock_ledger_entries", type_="check")
    op.drop_constraint("ck_stock_ledger_movement_type", "stock_ledger_entries", type_="check")
    op.create_check_constraint(
        "ck_stock_ledger_movement_type",
        "stock_ledger_entries",
        "movement_type IN ('OPENING_CUTOVER', 'STOCKTAKE_GAIN', 'STOCKTAKE_LOSS', 'TRANSFER_OUT', 'TRANSFER_IN', 'TRANSFER_RETURN_IN', 'DAMAGE_LOSS', 'DISCREPANCY_IN', 'DISCREPANCY_OUT', 'REVERSAL_IN', 'REVERSAL_OUT', 'LEGACY_ADJUSTMENT', 'SNAPSHOT_RECONCILE')",
    )
    op.create_check_constraint(
        "ck_stock_ledger_cost_status",
        "stock_ledger_entries",
        "cost_basis_status IN ('UNVERIFIED_OPENING_COST', 'NOT_APPLICABLE_NO_COST')",
    )
    op.create_check_constraint(
        "ck_stock_ledger_ref_doc_type",
        "stock_ledger_entries",
        "reference_doc_type IN ('CUTOVER', 'STOCKTAKE', 'TRANSFER', 'TRANSFER_RECEIPT', 'ADJUSTMENT_DOC', 'LEGACY_ADJUSTMENT', 'INVENTORY_IMPORT')",
    )

    op.drop_constraint("ck_stock_balances_latest_cost_nonneg", "stock_balances", type_="check")
    op.drop_constraint("ck_stock_balances_verified_cost_pool_nonneg", "stock_balances", type_="check")
    op.drop_constraint("ck_stock_balances_verified_cost_qty_nonneg", "stock_balances", type_="check")
    op.drop_constraint("ck_stock_balances_pending_po_nonneg", "stock_balances", type_="check")
    op.drop_column("stock_balances", "latest_verified_unit_cost")
    op.drop_column("stock_balances", "verified_cost_pool_amount")
    op.drop_column("stock_balances", "verified_costed_quantity")
    op.drop_column("stock_balances", "pending_po_inbound_quantity")
