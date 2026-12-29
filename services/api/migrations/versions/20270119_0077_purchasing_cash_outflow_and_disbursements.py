"""Unlock purchasing payment settlement states and add supplier_payment_disbursements cash outflow ledger.

Revision ID: 20270119_0077
Revises: 20270118_0076
Create Date: 2026-12-29 10:45:00+07:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20270119_0077"
down_revision = "20270118_0076"
branch_labels = None
depends_on = None


def _has_column(insp: sa.Inspector, table: str, column: str) -> bool:
    return any(col["name"] == column for col in insp.get_columns(table))


def _has_check(insp: sa.Inspector, table: str, name: str) -> bool:
    return any(ck.get("name") == name for ck in insp.get_check_constraints(table))


def _has_index(insp: sa.Inspector, table: str, name: str) -> bool:
    return any(ix.get("name") == name for ix in insp.get_indexes(table))


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    # 1. Unlock payment_settlement_status on purchase_orders
    if _has_check(insp, "purchase_orders", "ck_purchase_orders_payment_untracked"):
        op.drop_constraint(
            "ck_purchase_orders_payment_untracked",
            "purchase_orders",
            type_="check",
        )
    if not _has_check(insp, "purchase_orders", "ck_purchase_orders_payment_settlement_status"):
        op.create_check_constraint(
            "ck_purchase_orders_payment_settlement_status",
            "purchase_orders",
            "payment_settlement_status IN ('UNPAID', 'PARTIALLY_PAID', 'PAID', 'UNTRACKED_NO_AP_SCOPE')",
        )

    # 2. Unlock payment_settlement_status & add settlement tracking columns on goods_receipts
    if _has_check(insp, "goods_receipts", "ck_goods_receipts_payment_untracked"):
        op.drop_constraint(
            "ck_goods_receipts_payment_untracked",
            "goods_receipts",
            type_="check",
        )
    if not _has_check(insp, "goods_receipts", "ck_goods_receipts_payment_settlement_status"):
        op.create_check_constraint(
            "ck_goods_receipts_payment_settlement_status",
            "goods_receipts",
            "payment_settlement_status IN ('UNPAID', 'PARTIALLY_PAID', 'PAID', 'UNTRACKED_NO_AP_SCOPE')",
        )

    grn_columns = [
        (
            "paid_amount_vnd",
            sa.Column(
                "paid_amount_vnd",
                sa.Numeric(18, 2),
                nullable=False,
                server_default=sa.text("0"),
            ),
        ),
        (
            "returned_credit_amount_vnd",
            sa.Column(
                "returned_credit_amount_vnd",
                sa.Numeric(18, 2),
                nullable=False,
                server_default=sa.text("0"),
            ),
        ),
        (
            "payment_due_date",
            sa.Column("payment_due_date", sa.Date(), nullable=True),
        ),
    ]
    for col_name, col_def in grn_columns:
        if not _has_column(insp, "goods_receipts", col_name):
            op.add_column("goods_receipts", col_def)

    insp = sa.inspect(bind)
    if not _has_check(insp, "goods_receipts", "ck_goods_receipts_paid_nonneg"):
        op.create_check_constraint(
            "ck_goods_receipts_paid_nonneg",
            "goods_receipts",
            "paid_amount_vnd >= 0",
        )
    if not _has_check(insp, "goods_receipts", "ck_goods_receipts_returned_credit_nonneg"):
        op.create_check_constraint(
            "ck_goods_receipts_returned_credit_nonneg",
            "goods_receipts",
            "returned_credit_amount_vnd >= 0",
        )

    # 3. Create supplier_payment_disbursements (Phiếu Chi Nhà Cung Cấp)
    if not insp.has_table("supplier_payment_disbursements"):
        op.create_table(
            "supplier_payment_disbursements",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("public_id", sa.String(length=36), nullable=False, unique=True),
            sa.Column("source_namespace", sa.String(length=64), nullable=False),
            sa.Column("disbursement_code", sa.String(length=40), nullable=False),
            sa.Column(
                "supplier_id",
                sa.BigInteger(),
                sa.ForeignKey("suppliers.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "goods_receipt_id",
                sa.BigInteger(),
                sa.ForeignKey("goods_receipts.id", ondelete="CASCADE"),
                nullable=True,
            ),
            sa.Column(
                "purchase_order_id",
                sa.BigInteger(),
                sa.ForeignKey("purchase_orders.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "location_id",
                sa.BigInteger(),
                sa.ForeignKey("org_locations.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column("entry_type", sa.String(length=24), nullable=False),
            sa.Column("payment_method", sa.String(length=24), nullable=False),
            sa.Column("amount_vnd", sa.Numeric(18, 2), nullable=False),
            sa.Column("reference_note", sa.String(length=300), nullable=True),
            sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column(
                "recorded_by_user_id",
                sa.BigInteger(),
                sa.ForeignKey("auth_users.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column("idempotency_key", sa.String(length=64), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
            sa.UniqueConstraint(
                "source_namespace",
                "disbursement_code",
                name="uq_spay_ns_code",
            ),
            sa.CheckConstraint(
                "entry_type IN ('DISBURSEMENT', 'VENDOR_REFUND')",
                name="ck_spay_entry_type",
            ),
            sa.CheckConstraint(
                "payment_method IN ('BANK_TRANSFER', 'CASH')",
                name="ck_spay_payment_method",
            ),
            sa.CheckConstraint("amount_vnd > 0", name="ck_spay_amount_pos"),
        )

    insp = sa.inspect(bind)
    if not _has_index(insp, "supplier_payment_disbursements", "ix_spay_ns_paid_at"):
        op.create_index(
            "ix_spay_ns_paid_at",
            "supplier_payment_disbursements",
            ["source_namespace", "paid_at"],
        )
    if not _has_index(insp, "supplier_payment_disbursements", "ix_spay_ns_loc_paid_at"):
        op.create_index(
            "ix_spay_ns_loc_paid_at",
            "supplier_payment_disbursements",
            ["source_namespace", "location_id", "paid_at"],
        )
    if not _has_index(insp, "supplier_payment_disbursements", "ix_spay_grn_id"):
        op.create_index(
            "ix_spay_grn_id",
            "supplier_payment_disbursements",
            ["goods_receipt_id"],
        )
    if not _has_index(insp, "supplier_payment_disbursements", "uq_spay_ns_idemp"):
        op.create_index(
            "uq_spay_ns_idemp",
            "supplier_payment_disbursements",
            ["source_namespace", "idempotency_key"],
            unique=True,
            postgresql_where=sa.text("idempotency_key IS NOT NULL"),
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if insp.has_table("supplier_payment_disbursements"):
        op.drop_table("supplier_payment_disbursements")

    for ck_name in (
        "ck_goods_receipts_returned_credit_nonneg",
        "ck_goods_receipts_paid_nonneg",
        "ck_goods_receipts_payment_settlement_status",
    ):
        if _has_check(insp, "goods_receipts", ck_name):
            op.drop_constraint(ck_name, "goods_receipts", type_="check")

    for col_name in ("payment_due_date", "returned_credit_amount_vnd", "paid_amount_vnd"):
        if _has_column(insp, "goods_receipts", col_name):
            op.drop_column("goods_receipts", col_name)

    op.execute(
        sa.text(
            "UPDATE goods_receipts SET payment_settlement_status = 'UNTRACKED_NO_AP_SCOPE' "
            "WHERE payment_settlement_status <> 'UNTRACKED_NO_AP_SCOPE'"
        )
    )
    insp = sa.inspect(bind)
    if not _has_check(insp, "goods_receipts", "ck_goods_receipts_payment_untracked"):
        op.create_check_constraint(
            "ck_goods_receipts_payment_untracked",
            "goods_receipts",
            "payment_settlement_status IN ('UNTRACKED_NO_AP_SCOPE')",
        )

    if _has_check(insp, "purchase_orders", "ck_purchase_orders_payment_settlement_status"):
        op.drop_constraint(
            "ck_purchase_orders_payment_settlement_status",
            "purchase_orders",
            type_="check",
        )
    op.execute(
        sa.text(
            "UPDATE purchase_orders SET payment_settlement_status = 'UNTRACKED_NO_AP_SCOPE' "
            "WHERE payment_settlement_status <> 'UNTRACKED_NO_AP_SCOPE'"
        )
    )
    insp = sa.inspect(bind)
    if not _has_check(insp, "purchase_orders", "ck_purchase_orders_payment_untracked"):
        op.create_check_constraint(
            "ck_purchase_orders_payment_untracked",
            "purchase_orders",
            "payment_settlement_status IN ('UNTRACKED_NO_AP_SCOPE')",
        )
