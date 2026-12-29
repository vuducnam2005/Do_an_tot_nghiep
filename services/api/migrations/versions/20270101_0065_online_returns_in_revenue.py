"""Let one return document describe a counter sale or an online order, so both reduce revenue the same way.

Revision ID: 20270101_0065
Revises: 20261231_0064

Existing rows are untouched. Online returns accepted before this release get no entry here:
scripts/list_commerce_reconciliation.py lists them for a person to decide.
"""

from __future__ import annotations

from alembic import op


revision = "20270101_0065"
down_revision = "20261231_0064"
branch_labels = None
depends_on = None

_COLUMNS = {
    "sales_customer_returns": {
        "commerce_order_id": "BIGINT REFERENCES commerce_orders (id) ON DELETE RESTRICT",
        "commerce_return_request_id": "BIGINT REFERENCES commerce_return_requests (id) ON DELETE RESTRICT",
        "publication_batch_id": "BIGINT REFERENCES sales_import_batches (id) ON DELETE SET NULL",
        "total_not_returned_base_qty": "INTEGER NOT NULL DEFAULT 0",
    },
    "sales_customer_return_lines": {
        "commerce_order_item_id": "BIGINT REFERENCES commerce_order_items (id) ON DELETE RESTRICT",
    },
}
_SOURCE_COLUMNS = {
    "sales_customer_returns": "operational_sale_id",
    "sales_customer_return_lines": "operational_sale_line_id",
}
_RULES = {
    "sales_customer_returns": {
        "ck_cust_returns_one_source": (
            "CHECK ((operational_sale_id IS NOT NULL AND commerce_order_id IS NULL AND commerce_return_request_id IS NULL) "
            "OR (operational_sale_id IS NULL AND commerce_order_id IS NOT NULL AND commerce_return_request_id IS NOT NULL))"
        ),
        "uq_cust_returns_online_request": "UNIQUE (commerce_return_request_id)",
        "ck_cust_returns_not_returned_nonneg": "CHECK (total_not_returned_base_qty >= 0)",
        "ck_cust_returns_split_math": (
            "CHECK (total_returned_base_qty = "
            "total_restocked_base_qty + total_damaged_base_qty + total_not_returned_base_qty)"
        ),
        "ck_cust_returns_refund_method": (
            "CHECK (refund_method IN ('CASH_MANUAL', 'BANK_TRANSFER_MANUAL', 'CARD_POS_MANUAL', 'EWALLET_MANUAL', "
            "'STORE_CREDIT_MANUAL', 'NONE_UNPAID_ORDER', 'ONLINE_ORDER_REFUND'))"
        ),
        "ck_cust_returns_refund_status": (
            "CHECK (refund_status IN ('PENDING_MANUAL', 'REFUNDED_MANUAL', 'NO_REFUND_UNPAID_ORDER', "
            "'FOLLOW_ONLINE_ORDER'))"
        ),
    },
    "sales_customer_return_lines": {
        "ck_cust_return_lines_one_source": (
            "CHECK ((operational_sale_line_id IS NULL) <> (commerce_order_item_id IS NULL))"
        ),
        "uq_cust_return_lines_ret_item_cond": "UNIQUE (customer_return_id, commerce_order_item_id, item_condition)",
        "ck_cust_return_lines_condition": "CHECK (item_condition IN ('RESTOCKABLE', 'DAMAGED', 'NOT_RETURNED'))",
    },
}


def upgrade() -> None:
    for table, columns in _COLUMNS.items():
        for name, sql_type in columns.items():
            op.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {name} {sql_type}")
    for table, column in _SOURCE_COLUMNS.items():
        op.execute(f"ALTER TABLE {table} ALTER COLUMN {column} DROP NOT NULL")
    for table, rules in _RULES.items():
        for name, rule in rules.items():
            op.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {name}")
            op.execute(f"ALTER TABLE {table} ADD CONSTRAINT {name} {rule}")
    op.execute("CREATE INDEX IF NOT EXISTS ix_cust_returns_commerce_order ON sales_customer_returns (commerce_order_id)")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_cust_return_lines_order_item ON sales_customer_return_lines (commerce_order_item_id)"
    )


def downgrade() -> None:
    """Let the previous release run again without losing online returns recorded since.

    That release joins returns to counter sales, so it skips online rows. All columns, rows and rules stay: every
    counter return it writes still satisfies them.
    """
