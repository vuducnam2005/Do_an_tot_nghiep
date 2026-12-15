"""Isolated merchant sandbox attempts; preserve manual POS payment invariants."""

from alembic import op
import sqlalchemy as sa

revision = "20261218_0050"
down_revision = "20261217_0049"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "vnpay_sandbox_attempts",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("public_id", sa.String(32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(64), nullable=False),
        sa.Column("tenant_id", sa.BigInteger(), sa.ForeignKey("tenants.id", ondelete="RESTRICT")),
        sa.Column("sale_order_id", sa.BigInteger(), sa.ForeignKey("operational_sale_orders.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_by_user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reference", sa.String(40), nullable=False),
        sa.Column("merchant_code", sa.String(8), nullable=False),
        sa.Column("idempotency_key", sa.String(64), nullable=False),
        sa.Column("amount_vnd", sa.Numeric(18, 0), nullable=False),
        sa.Column("bank_code", sa.String(20)),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("review_reason", sa.String(40)),
        sa.Column("provider_transaction_no", sa.String(15)),
        sa.Column("response_code", sa.String(2)),
        sa.Column("transaction_status", sa.String(2)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("source_namespace", "sale_order_id", "idempotency_key", name="uq_vnps_sale_idempotency"),
        sa.UniqueConstraint("reference", name="uq_vnps_reference"),
        sa.CheckConstraint("amount_vnd > 0 AND amount_vnd <= 9999999999", name="ck_vnps_amount"),
        sa.CheckConstraint("status IN ('PENDING', 'SUCCEEDED', 'FAILED', 'REQUIRES_REVIEW')", name="ck_vnps_status"),
    )
    op.create_index("ix_vnps_sale", "vnpay_sandbox_attempts", ["sale_order_id"])
    op.create_index("uq_vnps_provider_transaction", "vnpay_sandbox_attempts", ["merchant_code", "provider_transaction_no"],
                    unique=True, postgresql_where=sa.text("provider_transaction_no IS NOT NULL"))


def downgrade() -> None:
    op.drop_table("vnpay_sandbox_attempts")
