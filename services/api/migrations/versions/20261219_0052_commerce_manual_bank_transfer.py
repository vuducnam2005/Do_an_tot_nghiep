"""Add manual bank transfer QR verification table, selected payment method, and manual refund channel.

Revision ID: 20261219_0052
Revises: 20261219_0051
"""

from __future__ import annotations

from alembic import op

revision = "20261219_0052"
down_revision = "20261219_0051"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE commerce_orders "
        "ADD COLUMN IF NOT EXISTS selected_payment_method VARCHAR(32) NOT NULL DEFAULT 'BANK_TRANSFER_MANUAL'"
    )
    op.execute(
        "ALTER TABLE commerce_refunds "
        "ADD COLUMN IF NOT EXISTS refund_channel VARCHAR(32) NOT NULL DEFAULT 'VNPAY'"
    )
    op.execute(
        "ALTER TABLE commerce_refunds "
        "ADD COLUMN IF NOT EXISTS payout_reference VARCHAR(120)"
    )
    op.execute(
        "ALTER TABLE commerce_refunds "
        "ADD COLUMN IF NOT EXISTS payout_confirmed_by_user_id BIGINT REFERENCES auth_users(id) ON DELETE SET NULL"
    )
    op.execute("ALTER TABLE commerce_refunds DROP CONSTRAINT IF EXISTS ck_com_refund_channel")
    op.execute(
        "ALTER TABLE commerce_refunds ADD CONSTRAINT ck_com_refund_channel "
        "CHECK (refund_channel IN ('VNPAY', 'BANK_TRANSFER_MANUAL'))"
    )
    op.execute("ALTER TABLE commerce_refunds DROP CONSTRAINT IF EXISTS ck_com_refund_status")
    op.execute(
        "ALTER TABLE commerce_refunds ADD CONSTRAINT ck_com_refund_status "
        "CHECK (status IN ('APPROVED_PENDING_PROVIDER', 'APPROVED_PENDING_MANUAL_PAYOUT', "
        "'PROVIDER_PROCESSING', 'REFUNDED', 'REJECTED_BY_PROVIDER', 'FAILED'))"
    )

    from app.db.base import Base
    import app.modules.commerce.models as commerce_models  # noqa: F401

    bind = op.get_bind()
    Base.metadata.create_all(
        bind=bind,
        tables=[commerce_models.CommerceBankTransferRequest.__table__],
        checkfirst=True,
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_com_btr_ns_bank_tx_ref "
        "ON commerce_bank_transfer_requests (source_namespace, lower(btrim(bank_transaction_ref))) "
        "WHERE bank_transaction_ref IS NOT NULL AND btrim(bank_transaction_ref) <> ''"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_com_btr_ns_status_created "
        "ON commerce_bank_transfer_requests (source_namespace, status, created_at)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_com_btr_order "
        "ON commerce_bank_transfer_requests (order_id)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_com_btr_order")
    op.execute("DROP INDEX IF EXISTS ix_com_btr_ns_status_created")
    op.execute("DROP INDEX IF EXISTS uq_com_btr_ns_bank_tx_ref")
    op.execute("DROP TABLE IF EXISTS commerce_bank_transfer_requests")

    op.execute("ALTER TABLE commerce_refunds DROP CONSTRAINT IF EXISTS ck_com_refund_status")
    op.execute(
        "ALTER TABLE commerce_refunds ADD CONSTRAINT ck_com_refund_status "
        "CHECK (status IN ('APPROVED_PENDING_PROVIDER', 'PROVIDER_PROCESSING', 'REFUNDED', 'REJECTED_BY_PROVIDER', 'FAILED'))"
    )
    op.execute("ALTER TABLE commerce_refunds DROP CONSTRAINT IF EXISTS ck_com_refund_channel")
    op.execute("ALTER TABLE commerce_refunds DROP COLUMN IF EXISTS payout_confirmed_by_user_id")
    op.execute("ALTER TABLE commerce_refunds DROP COLUMN IF EXISTS payout_reference")
    op.execute("ALTER TABLE commerce_refunds DROP COLUMN IF EXISTS refund_channel")
    op.execute("ALTER TABLE commerce_orders DROP COLUMN IF EXISTS selected_payment_method")
