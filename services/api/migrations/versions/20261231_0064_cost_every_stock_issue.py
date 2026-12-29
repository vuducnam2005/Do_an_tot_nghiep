"""Record what every stock move does to the verified cost, and keep the cost of online order lines.

Revision ID: 20261231_0064
Revises: 20261230_0063

Old rows keep NULL: their cost was not recorded, so nothing is filled in afterwards.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261231_0064"
down_revision = "20261230_0063"
branch_labels = None
depends_on = None

_COLUMNS = {
    "stock_ledger_entries": {
        "verified_quantity_delta": "INTEGER",
        "cost_value_before": "NUMERIC(18, 2)",
        "cost_value_delta": "NUMERIC(18, 2)",
        "cost_value_after": "NUMERIC(18, 2)",
        "cost_difference_amount": "NUMERIC(18, 2)",
    },
    "sale_line_cost_snapshots": {
        "commerce_order_id": "BIGINT REFERENCES commerce_orders (id) ON DELETE CASCADE",
        "commerce_order_item_id": "BIGINT REFERENCES commerce_order_items (id) ON DELETE CASCADE",
        "issue_ledger_entry_public_id": "VARCHAR(32)",
    },
    "purchase_vendor_return_lines": {
        "inventory_value_amount": "NUMERIC(18, 2)",
        "cost_difference_amount": "NUMERIC(18, 2)",
    },
}
_BALANCE_RULES = {
    "ck_stock_balances_verified_within_on_hand": "verified_costed_quantity <= on_hand_quantity",
    "ck_stock_balances_no_value_without_goods": "verified_costed_quantity > 0 OR verified_cost_pool_amount = 0",
}
_RULES = {
    "stock_ledger_entries": {
        "ck_stock_ledger_cost_value_math": (
            "CHECK (cost_value_after = cost_value_before + cost_value_delta AND cost_value_after >= 0)"
        ),
    },
    "sale_line_cost_snapshots": {
        "uq_sale_line_cost_snapshots_order_item": "UNIQUE (commerce_order_item_id)",
        "ck_slcs_one_source_document": (
            "CHECK ((operational_sale_id IS NOT NULL AND operational_sale_line_id IS NOT NULL "
            "AND commerce_order_id IS NULL AND commerce_order_item_id IS NULL) "
            "OR (operational_sale_id IS NULL AND operational_sale_line_id IS NULL "
            "AND commerce_order_id IS NOT NULL AND commerce_order_item_id IS NOT NULL))"
        ),
    },
    "stock_balances": {name: f"CHECK ({rule})" for name, rule in _BALANCE_RULES.items()},
}


def _stop_on_unreconciled_balances() -> None:
    bad = " OR ".join(f"NOT ({rule})" for rule in _BALANCE_RULES.values())
    rows = op.get_bind().execute(
        sa.text(
            "SELECT count(*) OVER () AS total, l.location_code, p.external_product_id, b.on_hand_quantity, "
            "b.verified_costed_quantity, b.verified_cost_pool_amount FROM stock_balances b "
            "JOIN org_locations l ON l.id = b.location_id JOIN products p ON p.id = b.product_id "
            f"WHERE {bad} ORDER BY l.location_code, p.external_product_id LIMIT 20"
        )
    ).all()
    if rows:
        listed = "; ".join(
            f"{r.location_code}/{r.external_product_id}: on hand {r.on_hand_quantity}, costed "
            f"{r.verified_costed_quantity}, value {r.verified_cost_pool_amount}"
            for r in rows
        )
        raise RuntimeError(
            f"{rows[0].total} stock balances have a verified cost that does not match the goods. Nothing was changed. "
            f"Reconcile them first (scripts/list_stock_cost_reconciliation.py lists all): {listed}"
        )


def upgrade() -> None:
    _stop_on_unreconciled_balances()
    for table, columns in _COLUMNS.items():
        for name, sql_type in columns.items():
            op.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {name} {sql_type}")
    for column in ("operational_sale_id", "operational_sale_line_id"):
        op.execute(f"ALTER TABLE sale_line_cost_snapshots ALTER COLUMN {column} DROP NOT NULL")
    for table, rules in _RULES.items():
        for name, rule in rules.items():
            op.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {name}")
            op.execute(f"ALTER TABLE {table} ADD CONSTRAINT {name} {rule}")
    op.execute("CREATE INDEX IF NOT EXISTS ix_slcs_commerce_order ON sale_line_cost_snapshots (commerce_order_id)")


def downgrade() -> None:
    """Let the previous release run again without losing costs recorded since.

    The new columns are nullable and online cost rows are ignored by older code, so both stay. Only the balance rules
    go: the previous release does not reduce the verified cost on online sales and would break them.
    """
    for name in _BALANCE_RULES:
        op.execute(f"ALTER TABLE stock_balances DROP CONSTRAINT IF EXISTS {name}")
