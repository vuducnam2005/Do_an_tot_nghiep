"""Add Storefront <-> Decision AI closed-loop tables (back-in-stock alerts, anonymous search miss daily, FEFO expiry markdown offers).

Revision ID: 20270110_0074
Revises: 20270109_0073
Create Date: 2026-12-26 12:25:00+07:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20270110_0074"
down_revision = "20270109_0073"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    # 1. Back-in-Stock shopper demand alerts (deduplicated per WAITING product+location+actor)
    if not insp.has_table("commerce_back_in_stock_alerts"):
        op.create_table(
            "commerce_back_in_stock_alerts",
            sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column("public_id", sa.String(length=36), nullable=False),
            sa.Column("source_namespace", sa.String(length=64), nullable=False),
            sa.Column("product_id", sa.BigInteger(), nullable=False),
            sa.Column("location_id", sa.BigInteger(), nullable=False),
            sa.Column("customer_account_id", sa.BigInteger(), nullable=True),
            sa.Column("session_hash", sa.String(length=64), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default=sa.text("'WAITING'")),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["location_id"], ["org_locations.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["customer_account_id"], ["storefront_customer_accounts.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("public_id", name="uq_com_bis_pub"),
            sa.CheckConstraint(
                "status IN ('WAITING', 'NOTIFIED', 'CANCELLED')",
                name="ck_com_bis_status",
            ),
        )
        op.create_index(
            "uq_com_bis_waiting_cust",
            "commerce_back_in_stock_alerts",
            ["source_namespace", "product_id", "location_id", "customer_account_id"],
            unique=True,
            postgresql_where=sa.text("status = 'WAITING' AND customer_account_id IS NOT NULL"),
        )
        op.create_index(
            "uq_com_bis_waiting_sess",
            "commerce_back_in_stock_alerts",
            ["source_namespace", "product_id", "location_id", "session_hash"],
            unique=True,
            postgresql_where=sa.text("status = 'WAITING' AND customer_account_id IS NULL"),
        )
        op.create_index(
            "ix_com_bis_ns_loc_status",
            "commerce_back_in_stock_alerts",
            ["source_namespace", "location_id", "status", "created_at"],
        )

    # 2. Anonymous daily zero-result search miss counts (strictly zero PII / zero raw IP)
    if not insp.has_table("commerce_search_miss_daily"):
        op.create_table(
            "commerce_search_miss_daily",
            sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column("source_namespace", sa.String(length=64), nullable=False),
            sa.Column("location_id", sa.BigInteger(), nullable=True),
            sa.Column("query_normalized", sa.String(length=120), nullable=False),
            sa.Column("sample_query_text", sa.String(length=120), nullable=False),
            sa.Column("event_date", sa.Date(), nullable=False),
            sa.Column("miss_count", sa.Integer(), nullable=False, server_default=sa.text("1")),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["location_id"], ["org_locations.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
            sa.CheckConstraint("miss_count >= 1", name="ck_com_search_miss_pos"),
        )
        op.execute(
            sa.text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_com_search_miss_daily "
                "ON commerce_search_miss_daily "
                "(source_namespace, COALESCE(location_id, 0), query_normalized, event_date)"
            )
        )
        op.create_index(
            "ix_com_search_miss_ns_date",
            "commerce_search_miss_daily",
            ["source_namespace", "event_date", "miss_count"],
        )

    # 3. FEFO Near-Expiry Markdown Offers linking InventoryLot -> Decision approval -> MarketingCampaign -> Storefront
    if not insp.has_table("commerce_expiry_markdown_offers"):
        op.create_table(
            "commerce_expiry_markdown_offers",
            sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column("public_id", sa.String(length=36), nullable=False),
            sa.Column("source_namespace", sa.String(length=64), nullable=False),
            sa.Column("product_id", sa.BigInteger(), nullable=False),
            sa.Column("location_id", sa.BigInteger(), nullable=False),
            sa.Column("lot_id", sa.BigInteger(), nullable=False),
            sa.Column("campaign_id", sa.BigInteger(), nullable=True),
            sa.Column("lot_code_snapshot", sa.String(length=64), nullable=False),
            sa.Column("expiry_date_snapshot", sa.Date(), nullable=False),
            sa.Column("remaining_qty_snapshot", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("discount_pct", sa.Numeric(5, 2), nullable=False),
            sa.Column("original_price_vnd", sa.Numeric(18, 0), nullable=False, server_default=sa.text("0")),
            sa.Column("markdown_price_vnd", sa.Numeric(18, 0), nullable=False, server_default=sa.text("0")),
            sa.Column("estimated_salvage_vnd", sa.Numeric(18, 0), nullable=False, server_default=sa.text("0")),
            sa.Column("status", sa.String(length=20), nullable=False, server_default=sa.text("'PROPOSED'")),
            sa.Column("proposed_by_user_id", sa.BigInteger(), nullable=True),
            sa.Column("approved_by_user_id", sa.BigInteger(), nullable=True),
            sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("note_vi", sa.String(length=300), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["location_id"], ["org_locations.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["lot_id"], ["inventory_lots.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["campaign_id"], ["marketing_campaigns.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["proposed_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["approved_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("public_id", name="uq_com_exp_md_pub"),
            sa.CheckConstraint("discount_pct > 0 AND discount_pct <= 70", name="ck_com_exp_md_pct"),
            sa.CheckConstraint(
                "remaining_qty_snapshot >= 0 AND original_price_vnd >= 0 AND markdown_price_vnd >= 0 AND estimated_salvage_vnd >= 0",
                name="ck_com_exp_md_nonneg",
            ),
            sa.CheckConstraint(
                "status IN ('PROPOSED', 'APPROVED', 'ACTIVE', 'ENDED')",
                name="ck_com_exp_md_status",
            ),
        )
        op.create_index(
            "uq_com_exp_md_open_lot",
            "commerce_expiry_markdown_offers",
            ["source_namespace", "lot_id"],
            unique=True,
            postgresql_where=sa.text("status IN ('PROPOSED', 'APPROVED', 'ACTIVE')"),
        )
        op.create_index(
            "ix_com_exp_md_ns_loc_status",
            "commerce_expiry_markdown_offers",
            ["source_namespace", "location_id", "status", "expiry_date_snapshot"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if insp.has_table("commerce_expiry_markdown_offers"):
        op.drop_table("commerce_expiry_markdown_offers")
    if insp.has_table("commerce_search_miss_daily"):
        op.drop_table("commerce_search_miss_daily")
    if insp.has_table("commerce_back_in_stock_alerts"):
        op.drop_table("commerce_back_in_stock_alerts")
