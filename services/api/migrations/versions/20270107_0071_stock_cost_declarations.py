"""Declared unit cost for goods that were in stock without a proven cost.

Revision ID: 20270107_0071
Revises: 20270106_0070
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20270107_0071"
down_revision = "20270106_0070"
branch_labels = None
depends_on = None

_MOVES = (
    "'OPENING_CUTOVER', 'STOCKTAKE_GAIN', 'STOCKTAKE_LOSS', 'TRANSFER_OUT', 'TRANSFER_IN', 'TRANSFER_RETURN_IN', "
    "'DAMAGE_LOSS', 'DISCREPANCY_IN', 'DISCREPANCY_OUT', 'REVERSAL_IN', 'REVERSAL_OUT', 'LEGACY_ADJUSTMENT', "
    "'SNAPSHOT_RECONCILE', 'PURCHASE_RECEIPT', 'VENDOR_RETURN_OUT', 'SALE_ISSUE', 'CUSTOMER_RETURN_RESTOCK', "
    "'CUSTOMER_RETURN_DAMAGED_IN', 'CUSTOMER_RETURN_DAMAGE_WRITEOFF'"
)
_DOCS = (
    "'CUTOVER', 'STOCKTAKE', 'TRANSFER', 'TRANSFER_RECEIPT', 'ADJUSTMENT_DOC', 'LEGACY_ADJUSTMENT', "
    "'INVENTORY_IMPORT', 'GOODS_RECEIPT', 'VENDOR_RETURN', 'OPERATIONAL_SALE', 'CUSTOMER_RETURN'"
)


def _ledger_rules(moves: str, docs: str, delta: str) -> None:
    for name, rule in (
        ("ck_stock_ledger_movement_type", f"movement_type IN ({moves})"),
        ("ck_stock_ledger_ref_doc_type", f"reference_doc_type IN ({docs})"),
        ("ck_stock_ledger_delta_nonzero", delta),
    ):
        op.execute(f"ALTER TABLE stock_ledger_entries DROP CONSTRAINT IF EXISTS {name}")
        op.execute(f"ALTER TABLE stock_ledger_entries ADD CONSTRAINT {name} CHECK ({rule})")


def upgrade() -> None:
    op.create_table(
        "stock_cost_declarations",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(32), nullable=False, unique=True),
        sa.Column("declaration_code", sa.String(48), nullable=False),
        sa.Column("source_namespace", sa.String(64), nullable=False),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("unit_cost", sa.Numeric(18, 2), nullable=False),
        sa.Column("evidence_reference", sa.String(120), nullable=False),
        sa.Column("evidence_date", sa.Date(), nullable=False),
        sa.Column("reason", sa.String(300), nullable=False),
        sa.Column("idempotency_key", sa.String(64), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("created_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("voided_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="SET NULL")),
        sa.Column("voided_at", sa.DateTime(timezone=True)),
        sa.Column("void_reason", sa.String(300)),
        sa.UniqueConstraint("source_namespace", "idempotency_key", name="uq_stock_cost_declarations_idemp"),
        sa.CheckConstraint("unit_cost > 0", name="ck_stock_cost_declarations_cost_pos"),
        sa.CheckConstraint(
            "(status = 'POSTED' AND voided_at IS NULL) OR (status = 'VOIDED' AND voided_at IS NOT NULL)",
            name="ck_stock_cost_declarations_status",
        ),
    )
    op.create_index("ix_stock_cost_declarations_product", "stock_cost_declarations", ["source_namespace", "product_id", "id"])
    _ledger_rules(
        f"{_MOVES}, 'COST_DECLARATION'",
        f"{_DOCS}, 'COST_DECLARATION'",
        "quantity_delta <> 0 OR movement_type IN ('OPENING_CUTOVER', 'COST_DECLARATION')",
    )


def downgrade() -> None:
    """Refuse once a cost was declared: sales may rest on it, and the previous release cannot read its ledger rows."""
    if op.get_bind().execute(sa.text("SELECT EXISTS (SELECT 1 FROM stock_cost_declarations)")).scalar():
        raise RuntimeError("Cost declarations exist. Going back would drop evidence behind stock value; fix forward instead.")
    _ledger_rules(_MOVES, _DOCS, "quantity_delta <> 0 OR movement_type = 'OPENING_CUTOVER'")
    op.drop_table("stock_cost_declarations")
