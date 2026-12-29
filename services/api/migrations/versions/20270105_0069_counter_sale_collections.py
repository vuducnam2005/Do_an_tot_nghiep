"""Money received after a counter sale left the store unpaid, and what it changes in the end-of-day closing.

Revision ID: 20270105_0069
Revises: 20270104_0068

Sales, stock and revenue already recorded are not changed. Closings already saved keep their figures.
"""

from __future__ import annotations

from alembic import op


revision = "20270105_0069"
down_revision = "20270104_0068"
branch_labels = None
depends_on = None

_CLOSING_COLUMNS = ("pos_unpaid_revenue_vnd", "debt_returns_vnd", "debt_collected_cash_vnd", "debt_collected_non_cash_vnd")


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS operational_sale_collections (
            id BIGSERIAL PRIMARY KEY,
            public_id VARCHAR(32) NOT NULL UNIQUE,
            source_namespace VARCHAR(64) NOT NULL,
            collection_code VARCHAR(40) NOT NULL,
            operational_sale_id BIGINT NOT NULL REFERENCES operational_sale_orders(id) ON DELETE RESTRICT,
            location_id BIGINT NOT NULL REFERENCES org_locations(id) ON DELETE RESTRICT,
            collected_on DATE NOT NULL,
            amount NUMERIC(18, 0) NOT NULL,
            payment_method VARCHAR(32) NOT NULL,
            payment_ref VARCHAR(120),
            note VARCHAR(500),
            reverses_id BIGINT REFERENCES operational_sale_collections(id) ON DELETE RESTRICT,
            idempotency_key VARCHAR(64) NOT NULL,
            created_by_user_id BIGINT NOT NULL REFERENCES auth_users(id) ON DELETE RESTRICT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_op_sale_coll_code UNIQUE (source_namespace, collection_code),
            CONSTRAINT uq_op_sale_coll_reverses UNIQUE (reverses_id),
            CONSTRAINT uq_op_sale_coll_idem UNIQUE (operational_sale_id, idempotency_key),
            CONSTRAINT ck_op_sale_coll_sign CHECK (
                (reverses_id IS NULL AND amount > 0) OR (reverses_id IS NOT NULL AND amount < 0 AND note IS NOT NULL)),
            CONSTRAINT ck_op_sale_coll_method CHECK (
                payment_method IN ('CASH_MANUAL', 'BANK_TRANSFER_MANUAL', 'CARD_POS_MANUAL', 'EWALLET_MANUAL'))
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_op_sale_coll_loc_day "
        "ON operational_sale_collections (source_namespace, location_id, collected_on)"
    )
    for column in _CLOSING_COLUMNS:
        op.execute(f"ALTER TABLE branch_daily_closings ADD COLUMN IF NOT EXISTS {column} NUMERIC(18, 0) NOT NULL DEFAULT 0")
    # Empty on closings saved before this release: their difference was taken against the net revenue.
    op.execute("ALTER TABLE branch_daily_closings ADD COLUMN IF NOT EXISTS expected_receipts_vnd NUMERIC(18, 0)")


def downgrade() -> None:
    """Let the previous release run again. Money already recorded stays in its table; that release shows it as unpaid."""
    op.execute(
        """
        DO $$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM operational_sale_collections) THEN
                DROP TABLE operational_sale_collections;
            END IF;
        END $$
        """
    )
