"""Add voucher time-window, claim-limit, 3D icon fields to marketing_coupons and create storefront_customer_vouchers.

Revision ID: 20270118_0076
Revises: 20270117_0075
Create Date: 2026-12-28 11:55:00+07:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20270118_0076"
down_revision = "20270117_0075"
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

    # 1. Extend marketing_coupons additively & idempotently
    coupon_columns = [
        ("starts_at", sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True)),
        ("ends_at", sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True)),
        ("total_claim_limit", sa.Column("total_claim_limit", sa.Integer(), nullable=True)),
        (
            "claimed_count",
            sa.Column("claimed_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        ),
        (
            "icon_key",
            sa.Column(
                "icon_key",
                sa.String(length=64),
                nullable=False,
                server_default=sa.text("'emerald-percent'"),
            ),
        ),
        ("custom_icon_url", sa.Column("custom_icon_url", sa.String(length=500), nullable=True)),
        (
            "is_public_listed",
            sa.Column(
                "is_public_listed",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("true"),
            ),
        ),
    ]
    for col_name, col_def in coupon_columns:
        if not _has_column(insp, "marketing_coupons", col_name):
            op.add_column("marketing_coupons", col_def)

    # Backfill starts_at / ends_at from linked marketing_campaigns (Asia/Ho_Chi_Minh UTC+7)
    op.execute(
        sa.text(
            """
            UPDATE marketing_coupons AS mc
            SET
                starts_at = COALESCE(
                    mc.starts_at,
                    (c.start_date::timestamp AT TIME ZONE 'Asia/Ho_Chi_Minh')
                ),
                ends_at = COALESCE(
                    mc.ends_at,
                    ((c.end_date::timestamp + INTERVAL '23 hours 59 minutes 59 seconds') AT TIME ZONE 'Asia/Ho_Chi_Minh')
                )
            FROM marketing_campaigns AS c
            WHERE mc.campaign_id = c.id
              AND (mc.starts_at IS NULL OR mc.ends_at IS NULL)
            """
        )
    )

    insp = sa.inspect(bind)
    coupon_checks = [
        ("ck_mkt_coupons_time_window", "ends_at IS NULL OR starts_at IS NULL OR ends_at > starts_at"),
        ("ck_mkt_coupons_claim_limit_pos", "total_claim_limit IS NULL OR total_claim_limit >= 1"),
        ("ck_mkt_coupons_claimed_nonneg", "claimed_count >= 0"),
        ("ck_mkt_coupons_claimed_le_limit", "total_claim_limit IS NULL OR claimed_count <= total_claim_limit"),
    ]
    for ck_name, ck_sql in coupon_checks:
        if not _has_check(insp, "marketing_coupons", ck_name):
            op.create_check_constraint(ck_name, "marketing_coupons", ck_sql)

    if not _has_index(insp, "marketing_coupons", "ix_mkt_coupons_ns_public_window"):
        op.create_index(
            "ix_mkt_coupons_ns_public_window",
            "marketing_coupons",
            ["source_namespace", "status", "is_public_listed", "starts_at", "ends_at"],
        )

    # 2. Create storefront_customer_vouchers idempotently
    if not insp.has_table("storefront_customer_vouchers"):
        op.create_table(
            "storefront_customer_vouchers",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("public_id", sa.String(length=36), nullable=False, unique=True),
            sa.Column("source_namespace", sa.String(length=64), nullable=False),
            sa.Column(
                "customer_account_id",
                sa.BigInteger(),
                sa.ForeignKey("storefront_customer_accounts.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "coupon_id",
                sa.BigInteger(),
                sa.ForeignKey("marketing_coupons.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "status",
                sa.String(length=20),
                nullable=False,
                server_default=sa.text("'SAVED'"),
            ),
            sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("redeemed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "redeemed_order_id",
                sa.BigInteger(),
                sa.ForeignKey("commerce_orders.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.UniqueConstraint("customer_account_id", "coupon_id", name="uq_sf_customer_voucher_once"),
            sa.CheckConstraint(
                "status IN ('SAVED', 'REDEEMED', 'EXPIRED', 'REVOKED')",
                name="ck_sf_customer_vouchers_status",
            ),
        )
        op.create_index(
            "ix_storefront_customer_vouchers_source_namespace",
            "storefront_customer_vouchers",
            ["source_namespace"],
        )
        op.create_index(
            "ix_sf_cust_vouchers_account_status",
            "storefront_customer_vouchers",
            ["customer_account_id", "status"],
        )
        op.create_index(
            "ix_sf_cust_vouchers_coupon_status",
            "storefront_customer_vouchers",
            ["coupon_id", "status"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if insp.has_table("storefront_customer_vouchers"):
        op.drop_table("storefront_customer_vouchers")

    if _has_index(insp, "marketing_coupons", "ix_mkt_coupons_ns_public_window"):
        op.drop_index("ix_mkt_coupons_ns_public_window", table_name="marketing_coupons")

    for ck_name in (
        "ck_mkt_coupons_claimed_le_limit",
        "ck_mkt_coupons_claimed_nonneg",
        "ck_mkt_coupons_claim_limit_pos",
        "ck_mkt_coupons_time_window",
    ):
        if _has_check(insp, "marketing_coupons", ck_name):
            op.drop_constraint(ck_name, "marketing_coupons", type_="check")

    for col_name in (
        "is_public_listed",
        "custom_icon_url",
        "icon_key",
        "claimed_count",
        "total_claim_limit",
        "ends_at",
        "starts_at",
    ):
        if _has_column(insp, "marketing_coupons", col_name):
            op.drop_column("marketing_coupons", col_name)
