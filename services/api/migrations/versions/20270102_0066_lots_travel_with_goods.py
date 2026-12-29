"""Remember which lots a transfer carries, and let a product require an expiry date on receipt.

Revision ID: 20270102_0066
Revises: 20270101_0065

Stock, lots and costs are not changed. Goods already on the way get their lots only from the lot movements the
previous release wrote when they left; where there is no such proof they stay without a lot.
"""

from __future__ import annotations

from alembic import op


revision = "20270102_0066"
down_revision = "20270101_0065"
branch_labels = None
depends_on = None

_RULES = {
    "inventory_lots": {
        "ck_inventory_lots_source_type": (
            "CHECK (source_type IN ('MANUAL_ENTRY', 'CSV_IMPORT', 'PURCHASE_RECEIPT', 'OPENING_ASSIGNMENT', "
            "'TRANSFER_RECEIPT', 'CUSTOMER_RETURN'))"
        ),
    },
    "inventory_lot_movements": {
        "ck_inventory_lot_movements_type": (
            "CHECK (movement_type IN ('LOT_RECEIPT', 'LOT_ASSIGN_EXISTING', 'FEFO_SALE_ALLOCATION', 'LOT_ADJUSTMENT', "
            "'LOT_TRANSFER_OUT', 'LOT_TRANSFER_IN', 'LOT_TRANSFER_RETURN', 'LOT_SUPPLIER_RETURN', 'LOT_RETURN_RESTOCK', "
            "'LOT_RETURN_QUARANTINE', 'LOT_QUARANTINE', 'LOT_UNQUARANTINE', 'LOT_INSPECTION'))"
        ),
    },
}

_LINKS = (
    ("fk_stock_trf_line_lots_line", "transfer_line_id", "stock_transfer_lines", "CASCADE"),
    ("fk_stock_trf_line_lots_lot", "source_lot_id", "inventory_lots", "RESTRICT"),
    ("fk_stock_trf_line_lots_ledger", "dispatch_ledger_entry_id", "stock_ledger_entries", "RESTRICT"),
)


def upgrade() -> None:
    op.execute("ALTER TABLE products ADD COLUMN IF NOT EXISTS expiry_required BOOLEAN NOT NULL DEFAULT false")
    op.execute(
        "ALTER TABLE inventory_lot_movements ADD COLUMN IF NOT EXISTS quarantined_delta INTEGER NOT NULL DEFAULT 0"
    )
    for table, rules in _RULES.items():
        for name, rule in rules.items():
            op.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {name}")
            op.execute(f"ALTER TABLE {table} ADD CONSTRAINT {name} {rule}")
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS stock_transfer_line_lots (
            id BIGSERIAL PRIMARY KEY,
            transfer_line_id BIGINT NOT NULL,
            source_lot_id BIGINT NOT NULL,
            dispatch_ledger_entry_id BIGINT NOT NULL,
            lot_code VARCHAR(64) NOT NULL,
            manufactured_date DATE,
            expiry_date DATE,
            expiry_date_type VARCHAR(24) NOT NULL,
            dispatched_qty INTEGER NOT NULL,
            received_qty INTEGER NOT NULL DEFAULT 0,
            returned_to_source_qty INTEGER NOT NULL DEFAULT 0,
            transit_loss_qty INTEGER NOT NULL DEFAULT 0,
            CONSTRAINT uq_stock_trf_line_lots_line_lot UNIQUE (transfer_line_id, source_lot_id),
            CONSTRAINT ck_stock_trf_line_lots_sent_pos CHECK (dispatched_qty > 0),
            CONSTRAINT ck_stock_trf_line_lots_parts CHECK (
                received_qty >= 0 AND returned_to_source_qty >= 0 AND transit_loss_qty >= 0
                AND received_qty + returned_to_source_qty + transit_loss_qty <= dispatched_qty
            )
        )
        """
    )
    for name, column, target, on_delete in _LINKS:
        op.execute(  # rows whose document vanished in a deeper downgrade describe nothing any more
            f"DELETE FROM stock_transfer_line_lots p WHERE NOT EXISTS (SELECT 1 FROM {target} t WHERE t.id = p.{column})"
        )
        op.execute(f"ALTER TABLE stock_transfer_line_lots DROP CONSTRAINT IF EXISTS {name}")
        op.execute(
            f"ALTER TABLE stock_transfer_line_lots ADD CONSTRAINT {name} "
            f"FOREIGN KEY ({column}) REFERENCES {target} (id) ON DELETE {on_delete}"
        )
    op.execute("CREATE INDEX IF NOT EXISTS ix_stock_trf_line_lots_lot ON stock_transfer_line_lots (source_lot_id)")
    op.execute(
        """
        INSERT INTO stock_transfer_line_lots (
            transfer_line_id, source_lot_id, dispatch_ledger_entry_id, lot_code, manufactured_date, expiry_date,
            expiry_date_type, dispatched_qty
        )
        SELECT line.id, lot.id, entry.id, lot.lot_code, lot.manufactured_date, lot.expiry_date, lot.expiry_date_type,
               -SUM(move.quantity_delta)
        FROM stock_transfers t
        JOIN stock_transfer_lines line ON line.transfer_id = t.id
        JOIN stock_ledger_entries entry ON entry.source_namespace = t.source_namespace
            AND entry.reference_doc_type = 'TRANSFER' AND entry.reference_doc_id = t.public_id
            AND entry.movement_type = 'TRANSFER_OUT' AND entry.product_id = line.product_id
        JOIN inventory_lot_movements move ON move.stock_ledger_entry_id = entry.id
            AND move.movement_type = 'LOT_TRANSFER_OUT'
        JOIN inventory_lots lot ON lot.id = move.lot_id
        WHERE t.status = 'IN_TRANSIT'
          AND NOT EXISTS (SELECT 1 FROM stock_transfer_line_lots known WHERE known.transfer_line_id = line.id)
        GROUP BY line.id, lot.id, entry.id
        HAVING SUM(move.quantity_delta) < 0
        """
    )


def downgrade() -> None:
    """Let the previous release run again without losing the lots recorded since.

    It never reads the new table and columns, and every row it writes still satisfies the wider rules, so all stay.
    Only the links go, so older migrations can still drop the tables they made; upgrading puts the links back.
    """
    for name, _column, _target, _on_delete in _LINKS:
        op.execute(f"ALTER TABLE stock_transfer_line_lots DROP CONSTRAINT IF EXISTS {name}")
