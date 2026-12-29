"""One open cancel request per online order, and a REJECTED result for single return lines.

Revision ID: 20261229_0062
Revises: 20261228_0061

The upgrade changes no existing row. When an order already has several open cancel requests it stops and names
those orders, so an authorised person can close the extra requests before running it again.
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import text

revision = "20261229_0062"
down_revision = "20261228_0061"
branch_labels = None
depends_on = None

_OPEN_CANCEL = "request_type = 'CANCEL_BEFORE_SHIP' AND status IN ('REQUESTED', 'APPROVED_AWAITING_RETURN')"
_OLD_DISPOSITIONS = "'PENDING_QC', 'RESTOCK_SELLABLE', 'QUARANTINE_DAMAGED', 'NO_PHYSICAL_RETURN'"


def upgrade() -> None:
    duplicates = op.get_bind().execute(
        text(
            "SELECT o.order_code, count(*) FROM commerce_return_requests r "
            "JOIN commerce_orders o ON o.id = r.order_id "
            f"WHERE {_OPEN_CANCEL.replace('request_type', 'r.request_type').replace('status', 'r.status')} "
            "GROUP BY o.order_code HAVING count(*) > 1 ORDER BY o.order_code"
        )
    ).fetchall()
    if duplicates:
        listed = ", ".join(f"{code} ({count})" for code, count in duplicates)
        raise RuntimeError(
            f"{len(duplicates)} order(s) have more than one open cancel request: {listed}. "
            "Nothing was changed. Close the extra requests, then run the migration again."
        )
    op.execute(
        f"CREATE UNIQUE INDEX IF NOT EXISTS uq_com_ret_open_cancel_order ON commerce_return_requests (order_id) WHERE {_OPEN_CANCEL}"
    )
    op.execute("ALTER TABLE commerce_return_lines DROP CONSTRAINT IF EXISTS ck_com_retl_qc")
    op.execute(
        "ALTER TABLE commerce_return_lines ADD CONSTRAINT ck_com_retl_qc "
        f"CHECK (qc_disposition IN ({_OLD_DISPOSITIONS}, 'REJECTED'))"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_com_ret_open_cancel_order")
    op.execute("ALTER TABLE commerce_return_lines DROP CONSTRAINT IF EXISTS ck_com_retl_qc")
    op.execute(
        "ALTER TABLE commerce_return_lines ADD CONSTRAINT ck_com_retl_qc "
        f"CHECK (qc_disposition IN ({_OLD_DISPOSITIONS}))"
    )
