"""One live pickup schedule per order, holds that say where they come from, and transfers that know their order.

Revision ID: 20270104_0068
Revises: 20270103_0067

Stock, amounts and order states are not changed.
"""

from __future__ import annotations

from alembic import op


revision = "20270104_0068"
down_revision = "20270103_0067"
branch_labels = None
depends_on = None

_DECISIONS = ("PENDING", "ACCEPTED", "CANCEL_REQUESTED")


def _allow(decisions: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{d}'" for d in decisions)
    op.execute("ALTER TABLE commerce_order_schedule_histories DROP CONSTRAINT IF EXISTS ck_com_sched_decision")
    op.execute(
        "ALTER TABLE commerce_order_schedule_histories "
        f"ADD CONSTRAINT ck_com_sched_decision CHECK (customer_decision IN ({allowed}))"
    )


def upgrade() -> None:
    op.execute("ALTER TABLE commerce_order_schedule_histories ADD COLUMN IF NOT EXISTS version_no INTEGER")
    op.execute("ALTER TABLE commerce_order_schedule_histories ADD COLUMN IF NOT EXISTS respond_by TIMESTAMPTZ")
    op.execute(
        "ALTER TABLE commerce_order_schedule_histories ADD COLUMN IF NOT EXISTS source_location_id BIGINT "
        "REFERENCES org_locations(id) ON DELETE RESTRICT"
    )
    _allow((*_DECISIONS, "DECLINED", "SUPERSEDED", "EXPIRED"))
    op.execute(
        """
        UPDATE commerce_order_schedule_histories h SET version_no = n.version_no
        FROM (SELECT id, row_number() OVER (PARTITION BY order_id ORDER BY id) AS version_no
              FROM commerce_order_schedule_histories) n
        WHERE n.id = h.id AND h.version_no IS NULL
        """
    )
    op.execute("ALTER TABLE commerce_order_schedule_histories ALTER COLUMN version_no SET NOT NULL")
    # Only the last proposal of an order can still be answered.
    op.execute(
        """
        UPDATE commerce_order_schedule_histories h SET customer_decision = 'SUPERSEDED'
        WHERE h.customer_decision = 'PENDING' AND EXISTS (
            SELECT 1 FROM commerce_order_schedule_histories later WHERE later.order_id = h.order_id AND later.id > h.id)
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_com_sched_order_version ON commerce_order_schedule_histories (order_id, version_no)"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_com_sched_one_open ON commerce_order_schedule_histories (order_id) "
        "WHERE customer_decision = 'PENDING'"
    )

    # Part of an order can wait at the sending store while the rest already stands at the pickup store.
    op.execute("ALTER TABLE commerce_stock_reservations ADD COLUMN IF NOT EXISTS supply_doc_type VARCHAR(32)")
    op.execute("ALTER TABLE commerce_stock_reservations ADD COLUMN IF NOT EXISTS supply_doc_code VARCHAR(48)")
    op.execute("DROP INDEX IF EXISTS uq_com_resv_active_order_item")
    op.execute(
        "CREATE UNIQUE INDEX uq_com_resv_active_order_item ON commerce_stock_reservations "
        "(order_id, order_item_id, location_id) WHERE status = 'ACTIVE'"
    )

    op.execute(
        "ALTER TABLE stock_transfers ADD COLUMN IF NOT EXISTS commerce_order_id BIGINT "
        "REFERENCES commerce_orders(id) ON DELETE RESTRICT"
    )
    op.execute(
        "UPDATE stock_transfers t SET commerce_order_id = o.id FROM commerce_orders o "
        "WHERE o.linked_transfer_id = t.id AND t.commerce_order_id IS NULL"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_stock_transfers_commerce_order ON stock_transfers (commerce_order_id) "
        "WHERE commerce_order_id IS NOT NULL"
    )


def downgrade() -> None:
    """Let the previous release run again. The new columns stay, so nothing recorded since is lost.

    Goods of one order held at two stores cannot be told apart by the previous release, which would then hand them over
    without taking them out of stock. The downgrade stops and names such orders instead of dropping a hold.
    """
    op.execute(
        """
        DO $$
        DECLARE codes TEXT;
        BEGIN
            SELECT string_agg(DISTINCT o.order_code, ', ') INTO codes
            FROM commerce_orders o
            WHERE o.fulfillment_mode IN ('TRANSFER_PICKUP', 'PREORDER_PICKUP') AND NOT o.stock_deducted
              AND EXISTS (SELECT 1 FROM commerce_stock_reservations r WHERE r.order_id = o.id AND r.status = 'ACTIVE');
            IF codes IS NOT NULL THEN
                RAISE EXCEPTION 'Finish or cancel these transfer/preorder orders before going back: %', codes;
            END IF;
        END $$
        """
    )
    op.execute("DROP INDEX IF EXISTS uq_com_sched_one_open")
    op.execute("DROP INDEX IF EXISTS uq_com_sched_order_version")
    op.execute("ALTER TABLE commerce_order_schedule_histories ALTER COLUMN version_no DROP NOT NULL")
    op.execute(
        "UPDATE commerce_order_schedule_histories SET customer_decision = 'CANCEL_REQUESTED' "
        "WHERE customer_decision IN ('DECLINED', 'SUPERSEDED', 'EXPIRED')"
    )
    _allow(_DECISIONS)
    op.execute("DROP INDEX IF EXISTS uq_com_resv_active_order_item")
    op.execute(
        "CREATE UNIQUE INDEX uq_com_resv_active_order_item ON commerce_stock_reservations (order_id, order_item_id) "
        "WHERE status = 'ACTIVE'"
    )
