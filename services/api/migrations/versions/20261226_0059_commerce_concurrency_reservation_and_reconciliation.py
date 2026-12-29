"""Additive concurrency, reservation idempotency, payment attempt uniqueness & bank reconciliation ledger.

Revision ID: 20261226_0059
Revises: 20261225_0058
"""

from __future__ import annotations

from alembic import op

revision = "20261226_0059"
down_revision = "20261225_0058"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. CommerceStockReservation: variant_id, idempotency_key, expanded statuses, unique active hold & indexes
    op.execute(
        "ALTER TABLE commerce_stock_reservations "
        "ADD COLUMN IF NOT EXISTS variant_id BIGINT REFERENCES product_variants(id) ON DELETE SET NULL"
    )
    op.execute(
        "ALTER TABLE commerce_stock_reservations "
        "ADD COLUMN IF NOT EXISTS idempotency_key VARCHAR(80)"
    )
    op.execute(
        "ALTER TABLE commerce_stock_reservations "
        "ALTER COLUMN status TYPE VARCHAR(28)"
    )
    op.execute("ALTER TABLE commerce_stock_reservations DROP CONSTRAINT IF EXISTS ck_com_resv_status")
    op.execute(
        "ALTER TABLE commerce_stock_reservations ADD CONSTRAINT ck_com_resv_status "
        "CHECK (status IN ('ACTIVE', 'COMMITTED', 'RELEASED', 'EXPIRED', 'CANCELLED', 'EXCEPTION_REVIEW'))"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_com_resv_active_order_item "
        "ON commerce_stock_reservations (order_id, order_item_id) WHERE status = 'ACTIVE'"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_com_resv_ns_idemp "
        "ON commerce_stock_reservations (source_namespace, idempotency_key) WHERE idempotency_key IS NOT NULL"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_com_resv_ns_loc_prod_status "
        "ON commerce_stock_reservations (source_namespace, location_id, product_id, status, expires_at)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_com_resv_tenant_status_exp "
        "ON commerce_stock_reservations (tenant_id, status, expires_at)"
    )

    # 2. CommerceOrder: expand status checks additively & composite expiry index
    op.execute(
        "ALTER TABLE commerce_orders ALTER COLUMN order_status TYPE VARCHAR(28)"
    )
    op.execute(
        "ALTER TABLE commerce_orders ALTER COLUMN payment_status TYPE VARCHAR(28)"
    )
    op.execute("ALTER TABLE commerce_orders DROP CONSTRAINT IF EXISTS ck_com_orders_ostatus")
    op.execute(
        "ALTER TABLE commerce_orders ADD CONSTRAINT ck_com_orders_ostatus "
        "CHECK (order_status IN ("
        "'DRAFT_PREORDER', 'AWAITING_CUSTOMER_ACCEPT', 'AWAITING_PAYMENT', 'PAYMENT_PENDING', "
        "'PAID', 'CONFIRMED', 'COMPLETED', 'CANCELLED', 'EXPIRED', 'OUT_OF_STOCK', 'EXCEPTION_REVIEW'"
        "))"
    )
    op.execute("ALTER TABLE commerce_orders DROP CONSTRAINT IF EXISTS ck_com_orders_pstatus")
    op.execute(
        "ALTER TABLE commerce_orders ADD CONSTRAINT ck_com_orders_pstatus "
        "CHECK (payment_status IN ("
        "'NOT_PAYABLE_YET', 'UNPAID', 'PENDING', 'PAID', 'FAILED', 'EXPIRED', "
        "'REFUND_PENDING', 'PARTIALLY_REFUNDED', 'REFUNDED', 'OVERPAID_REVIEW', "
        "'RECONCILIATION_REQUIRED', 'LATE_PAYMENT_EXCEPTION'"
        "))"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_com_orders_ns_status_exp "
        "ON commerce_orders (source_namespace, order_status, reservation_expires_at)"
    )

    # 3. CommercePaymentAttempt: idempotency_key, payment_url, expires_at & single active PENDING per order
    op.execute(
        "ALTER TABLE commerce_payment_attempts ADD COLUMN IF NOT EXISTS idempotency_key VARCHAR(64)"
    )
    op.execute(
        "ALTER TABLE commerce_payment_attempts ADD COLUMN IF NOT EXISTS payment_url TEXT"
    )
    op.execute(
        "ALTER TABLE commerce_payment_attempts ADD COLUMN IF NOT EXISTS expires_at TIMESTAMPTZ"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_com_pay_order_idemp "
        "ON commerce_payment_attempts (order_id, idempotency_key) WHERE idempotency_key IS NOT NULL"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_com_pay_single_pending_order "
        "ON commerce_payment_attempts (order_id) WHERE status = 'PENDING'"
    )

    # 4. CommerceBankTransferEvent: incoming bank transaction / webhook statement deduplication & audit table
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS commerce_bank_transfer_events (
            id BIGSERIAL PRIMARY KEY,
            public_id VARCHAR(36) NOT NULL UNIQUE,
            tenant_id BIGINT REFERENCES tenants(id) ON DELETE RESTRICT,
            source_namespace VARCHAR(64) NOT NULL,
            bank_transaction_ref VARCHAR(120) NOT NULL,
            bank_bin VARCHAR(16) NOT NULL,
            recipient_account_number VARCHAR(48) NOT NULL,
            amount_vnd NUMERIC(18, 0) NOT NULL,
            currency VARCHAR(8) NOT NULL DEFAULT 'VND',
            transfer_memo VARCHAR(500) NOT NULL,
            parsed_order_code VARCHAR(64),
            matched_order_id BIGINT REFERENCES commerce_orders(id) ON DELETE SET NULL,
            matched_btr_id BIGINT REFERENCES commerce_bank_transfer_requests(id) ON DELETE SET NULL,
            outcome_status VARCHAR(40) NOT NULL,
            summary_vi VARCHAR(300) NOT NULL,
            reconciliation_exception_id BIGINT REFERENCES commerce_reconciliation_exceptions(id) ON DELETE SET NULL,
            occurred_at TIMESTAMPTZ NOT NULL,
            received_at TIMESTAMPTZ NOT NULL,
            CONSTRAINT ck_com_bt_evt_amount_pos CHECK (amount_vnd > 0),
            CONSTRAINT ck_com_bt_evt_outcome CHECK (
                outcome_status IN (
                    'VERIFIED_PAID',
                    'RECONCILIATION_REQUIRED',
                    'OVERPAID_REVIEW',
                    'LATE_PAYMENT_EXCEPTION',
                    'REJECTED_INVALID_ACCOUNT'
                )
            )
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_com_bt_evt_ns_tx_ref "
        "ON commerce_bank_transfer_events (source_namespace, (lower(btrim(bank_transaction_ref))))"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_com_bt_evt_ns_outcome "
        "ON commerce_bank_transfer_events (source_namespace, outcome_status, received_at)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_com_bt_evt_ns_outcome")
    op.execute("DROP INDEX IF EXISTS uq_com_bt_evt_ns_tx_ref")
    op.execute("DROP TABLE IF EXISTS commerce_bank_transfer_events")

    op.execute("DROP INDEX IF EXISTS uq_com_pay_single_pending_order")
    op.execute("DROP INDEX IF EXISTS uq_com_pay_order_idemp")
    op.execute("ALTER TABLE commerce_payment_attempts DROP COLUMN IF EXISTS expires_at")
    op.execute("ALTER TABLE commerce_payment_attempts DROP COLUMN IF EXISTS payment_url")
    op.execute("ALTER TABLE commerce_payment_attempts DROP COLUMN IF EXISTS idempotency_key")

    op.execute("DROP INDEX IF EXISTS ix_com_orders_ns_status_exp")

    op.execute("DROP INDEX IF EXISTS ix_com_resv_tenant_status_exp")
    op.execute("DROP INDEX IF EXISTS ix_com_resv_ns_loc_prod_status")
    op.execute("DROP INDEX IF EXISTS uq_com_resv_ns_idemp")
    op.execute("DROP INDEX IF EXISTS uq_com_resv_active_order_item")
    op.execute("ALTER TABLE commerce_stock_reservations DROP COLUMN IF EXISTS idempotency_key")
    op.execute("ALTER TABLE commerce_stock_reservations DROP COLUMN IF EXISTS variant_id")
