"""Remember when a refund left for the payment gateway, and that its result can be unknown.

Revision ID: 20270103_0067
Revises: 20270102_0066

Amounts and states of existing refunds are not changed.
"""

from __future__ import annotations

from alembic import op


revision = "20270103_0067"
down_revision = "20270102_0066"
branch_labels = None
depends_on = None

_STATUSES = (
    "APPROVED_PENDING_PROVIDER",
    "APPROVED_PENDING_MANUAL_PAYOUT",
    "PROVIDER_PROCESSING",
    "REFUNDED",
    "REJECTED_BY_PROVIDER",
    "FAILED",
)


def _allow(statuses: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{s}'" for s in statuses)
    op.execute("ALTER TABLE commerce_refunds DROP CONSTRAINT IF EXISTS ck_com_refund_status")
    op.execute(f"ALTER TABLE commerce_refunds ADD CONSTRAINT ck_com_refund_status CHECK (status IN ({allowed}))")


def upgrade() -> None:
    op.execute("ALTER TABLE commerce_refunds ADD COLUMN IF NOT EXISTS provider_sent_at TIMESTAMPTZ")
    op.execute("ALTER TABLE commerce_refunds ADD COLUMN IF NOT EXISTS provider_checked_at TIMESTAMPTZ")
    op.execute("ALTER TABLE commerce_refunds ADD COLUMN IF NOT EXISTS status_note_vi VARCHAR(300)")
    _allow((*_STATUSES, "PROVIDER_UNKNOWN"))
    # Only a downgrade leaves a sent request in this state with no answer from the gateway.
    op.execute(
        """
        UPDATE commerce_refunds SET status = 'PROVIDER_UNKNOWN'
        WHERE status = 'PROVIDER_PROCESSING' AND provider_sent_at IS NOT NULL AND vnp_response_code IS NULL
        """
    )


def downgrade() -> None:
    """Let the previous release run again without losing a refund request made since.

    It has no "unknown" state, but it treats a processing refund the same way: the amount stays reserved and the
    request is never sent again. The new columns stay, so upgrading again finds the unknown requests.
    """
    op.execute("UPDATE commerce_refunds SET status = 'PROVIDER_PROCESSING' WHERE status = 'PROVIDER_UNKNOWN'")
    _allow(_STATUSES)
