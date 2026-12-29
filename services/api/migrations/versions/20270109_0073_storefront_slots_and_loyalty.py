"""Add delivery time-slot columns to commerce_orders and storefront loyalty tables.

Revision ID: 20270109_0073
Revises: 20270108_0072
Create Date: 2026-12-26 11:45:00+07:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20270109_0073"
down_revision = "20270108_0072"
branch_labels = None
depends_on = None


def _has_column(insp: sa.Inspector, table: str, col: str) -> bool:
    return any(c["name"] == col for c in insp.get_columns(table))


def _has_constraint(bind: sa.Connection, table: str, name: str) -> bool:
    row = bind.execute(
        sa.text(
            "SELECT 1 FROM pg_constraint c "
            "JOIN pg_class t ON t.oid = c.conrelid "
            "WHERE t.relname = :tbl AND c.conname = :cname AND pg_table_is_visible(t.oid) LIMIT 1"
        ),
        {"tbl": table, "cname": name},
    ).first()
    return row is not None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    # 1. Additive columns on commerce_orders (delivery time-slots + loyalty redemption snapshot)
    if insp.has_table("commerce_orders"):
        if not _has_column(insp, "commerce_orders", "delivery_slot_date"):
            op.add_column("commerce_orders", sa.Column("delivery_slot_date", sa.Date(), nullable=True))
        if not _has_column(insp, "commerce_orders", "delivery_slot_code"):
            op.add_column("commerce_orders", sa.Column("delivery_slot_code", sa.String(length=40), nullable=True))
        if not _has_column(insp, "commerce_orders", "delivery_slot_label_vi"):
            op.add_column("commerce_orders", sa.Column("delivery_slot_label_vi", sa.String(length=120), nullable=True))
        if not _has_column(insp, "commerce_orders", "loyalty_points_redeemed"):
            op.add_column(
                "commerce_orders",
                sa.Column("loyalty_points_redeemed", sa.Integer(), nullable=False, server_default=sa.text("0")),
            )
        if not _has_column(insp, "commerce_orders", "loyalty_discount_vnd"):
            op.add_column(
                "commerce_orders",
                sa.Column("loyalty_discount_vnd", sa.Numeric(18, 0), nullable=False, server_default=sa.text("0")),
            )
        if not _has_constraint(bind, "commerce_orders", "ck_com_orders_loyalty_nonneg"):
            op.create_check_constraint(
                "ck_com_orders_loyalty_nonneg",
                "commerce_orders",
                "loyalty_points_redeemed >= 0 AND loyalty_discount_vnd >= 0",
            )

    # 2. Storefront loyalty accounts table
    if not insp.has_table("storefront_loyalty_accounts"):
        op.create_table(
            "storefront_loyalty_accounts",
            sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column("public_id", sa.String(length=36), nullable=False),
            sa.Column("tenant_id", sa.BigInteger(), nullable=True),
            sa.Column("source_namespace", sa.String(length=64), nullable=False),
            sa.Column("customer_account_id", sa.BigInteger(), nullable=False),
            sa.Column("points_balance", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("lifetime_earned_points", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("lifetime_redeemed_points", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("tier_code", sa.String(length=24), nullable=False, server_default=sa.text("'MEMBER'")),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["customer_account_id"], ["storefront_customer_accounts.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("public_id", name="uq_sf_loyalty_acct_pub"),
            sa.UniqueConstraint("source_namespace", "customer_account_id", name="uq_sf_loyalty_acct_ns_cust"),
            sa.CheckConstraint(
                "points_balance >= 0 AND lifetime_earned_points >= 0 AND lifetime_redeemed_points >= 0",
                name="ck_sf_loyalty_acct_nonneg",
            ),
            sa.CheckConstraint(
                "tier_code IN ('MEMBER', 'SILVER', 'GOLD', 'DIAMOND')",
                name="ck_sf_loyalty_acct_tier",
            ),
        )
        op.create_index(
            "ix_sf_loyalty_acct_ns_tier",
            "storefront_loyalty_accounts",
            ["source_namespace", "tier_code"],
        )

    # 3. Storefront loyalty ledger table (append-only points journal with idempotency_key)
    if not insp.has_table("storefront_loyalty_ledger"):
        op.create_table(
            "storefront_loyalty_ledger",
            sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column("public_id", sa.String(length=36), nullable=False),
            sa.Column("account_id", sa.BigInteger(), nullable=False),
            sa.Column("tenant_id", sa.BigInteger(), nullable=True),
            sa.Column("source_namespace", sa.String(length=64), nullable=False),
            sa.Column("customer_account_id", sa.BigInteger(), nullable=False),
            sa.Column("order_id", sa.BigInteger(), nullable=True),
            sa.Column("order_code_snapshot", sa.String(length=32), nullable=True),
            sa.Column("entry_type", sa.String(length=32), nullable=False),
            sa.Column("points_delta", sa.Integer(), nullable=False),
            sa.Column("balance_after", sa.Integer(), nullable=False),
            sa.Column("vnd_value", sa.Numeric(18, 0), nullable=False, server_default=sa.text("0")),
            sa.Column("summary_vi", sa.String(length=255), nullable=False),
            sa.Column("idempotency_key", sa.String(length=96), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["account_id"], ["storefront_loyalty_accounts.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["customer_account_id"], ["storefront_customer_accounts.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["order_id"], ["commerce_orders.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("public_id", name="uq_sf_loyalty_ledger_pub"),
            sa.UniqueConstraint("source_namespace", "idempotency_key", name="uq_sf_loyalty_ledger_ns_idemp"),
            sa.CheckConstraint(
                "entry_type IN ('EARN_ORDER', 'REDEEM_CHECKOUT', 'REFUND_REDEEM_CANCEL', 'CLAWBACK_REFUND', 'ADMIN_ADJUST')",
                name="ck_sf_loyalty_ledger_type",
            ),
            sa.CheckConstraint("points_delta <> 0", name="ck_sf_loyalty_ledger_delta_nonzero"),
            sa.CheckConstraint("balance_after >= 0", name="ck_sf_loyalty_ledger_bal_nonneg"),
        )
        op.create_index(
            "ix_sf_loyalty_ledger_acct_created",
            "storefront_loyalty_ledger",
            ["account_id", "created_at"],
        )
        op.create_index(
            "ix_sf_loyalty_ledger_order",
            "storefront_loyalty_ledger",
            ["order_id"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if insp.has_table("storefront_loyalty_ledger"):
        op.drop_table("storefront_loyalty_ledger")
    if insp.has_table("storefront_loyalty_accounts"):
        op.drop_table("storefront_loyalty_accounts")
    if insp.has_table("commerce_orders"):
        if _has_constraint(bind, "commerce_orders", "ck_com_orders_loyalty_nonneg"):
            op.drop_constraint("ck_com_orders_loyalty_nonneg", "commerce_orders", type_="check")
        for col in (
            "loyalty_discount_vnd",
            "loyalty_points_redeemed",
            "delivery_slot_label_vi",
            "delivery_slot_code",
            "delivery_slot_date",
        ):
            if _has_column(insp, "commerce_orders", col):
                op.drop_column("commerce_orders", col)
