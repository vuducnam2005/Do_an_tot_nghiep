"""Keep the pack and the price source on every online order line.

Revision ID: 20261230_0063
Revises: 20261229_0062

Existing lines keep NULL: what was sold is unknown for them, so nothing is filled in afterwards.
"""

from __future__ import annotations

from alembic import op


revision = "20261230_0063"
down_revision = "20261229_0062"
branch_labels = None
depends_on = None

_COLUMNS = {
    "variant_sku_snapshot": "VARCHAR(128)",
    "variant_name_snapshot": "VARCHAR(255)",
    "pack_spec_snapshot": "VARCHAR(120)",
    "base_unit_snapshot": "VARCHAR(32)",
    "price_source_snapshot": "VARCHAR(32)",
    "applied_price_list_name_snapshot": "VARCHAR(160)",
}


def upgrade() -> None:
    # Earlier revisions build commerce tables from the current models, so on a new database the columns may exist.
    for name, sql_type in _COLUMNS.items():
        op.execute(f"ALTER TABLE commerce_order_items ADD COLUMN IF NOT EXISTS {name} {sql_type}")


def downgrade() -> None:
    for name in reversed(_COLUMNS):
        op.execute(f"ALTER TABLE commerce_order_items DROP COLUMN IF EXISTS {name}")
