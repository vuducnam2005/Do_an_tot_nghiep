"""Widen marketing exposure_channel for online storefront, add order line promo snapshots, checkout_source, and customer analytics indexes.

Revision ID: 20261224_0057
Revises: 20261223_0056
"""

from __future__ import annotations

from alembic import op

revision = "20261224_0057"
down_revision = "20261223_0056"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Widen marketing_campaigns exposure_channel to allow ONLINE_STOREFRONT & OMNICHANNEL
    op.execute("ALTER TABLE marketing_campaigns DROP CONSTRAINT IF EXISTS ck_mkt_campaigns_exposure_channel")
    op.execute(
        "ALTER TABLE marketing_campaigns ADD CONSTRAINT ck_mkt_campaigns_exposure_channel "
        "CHECK (exposure_channel IN ("
        "'IN_STORE_SIGNAGE', 'POS_CASHIER_PROMPT', 'MEMBER_LOOKUP_MANUAL', "
        "'RESEARCH_OBSERVED', 'ONLINE_STOREFRONT', 'OMNICHANNEL'"
        "))"
    )
    op.execute("ALTER TABLE marketing_campaigns ADD COLUMN IF NOT EXISTS banner_badge_text VARCHAR(60)")
    op.execute("ALTER TABLE marketing_campaigns ADD COLUMN IF NOT EXISTS sale_banner_subtitle VARCHAR(240)")
    op.execute(
        "ALTER TABLE marketing_campaigns ADD COLUMN IF NOT EXISTS is_featured_sale BOOLEAN NOT NULL DEFAULT false"
    )

    # 2. Track checkout_source ('CART' | 'BUY_NOW') on commerce_orders for safe cart preservation
    op.execute(
        "ALTER TABLE commerce_orders ADD COLUMN IF NOT EXISTS checkout_source VARCHAR(16) NOT NULL DEFAULT 'CART'"
    )
    op.execute("ALTER TABLE commerce_orders DROP CONSTRAINT IF EXISTS ck_com_orders_checkout_source")
    op.execute(
        "ALTER TABLE commerce_orders ADD CONSTRAINT ck_com_orders_checkout_source "
        "CHECK (checkout_source IN ('CART', 'BUY_NOW'))"
    )

    # 3. Immutable per-line pricing/promotion snapshot columns on commerce_order_items
    op.execute("ALTER TABLE commerce_order_items ADD COLUMN IF NOT EXISTS original_unit_price_vnd NUMERIC(18, 0)")
    op.execute(
        "ALTER TABLE commerce_order_items ADD COLUMN IF NOT EXISTS promo_discount_pct NUMERIC(5, 2) NOT NULL DEFAULT 0"
    )
    op.execute(
        "ALTER TABLE commerce_order_items ADD COLUMN IF NOT EXISTS promo_discount_vnd NUMERIC(18, 0) NOT NULL DEFAULT 0"
    )
    op.execute(
        "ALTER TABLE commerce_order_items ADD COLUMN IF NOT EXISTS applied_campaign_id BIGINT "
        "REFERENCES marketing_campaigns(id) ON DELETE SET NULL"
    )
    op.execute(
        "ALTER TABLE commerce_order_items ADD COLUMN IF NOT EXISTS applied_campaign_code_snapshot VARCHAR(64)"
    )
    # Backfill original_unit_price_vnd for historical order items safely
    op.execute(
        "UPDATE commerce_order_items SET original_unit_price_vnd = unit_price_vnd "
        "WHERE original_unit_price_vnd IS NULL"
    )

    # 4. Analytical indexes for customer management & behavior analytics
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_com_orders_ns_cust_status_created "
        "ON commerce_orders (source_namespace, customer_account_id, order_status, payment_status, created_at)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_sf_cust_ns_status_created "
        "ON storefront_customer_accounts (source_namespace, status, created_at)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_com_order_items_applied_camp "
        "ON commerce_order_items (applied_campaign_id)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_com_order_items_applied_camp")
    op.execute("DROP INDEX IF EXISTS ix_sf_cust_ns_status_created")
    op.execute("DROP INDEX IF EXISTS ix_com_orders_ns_cust_status_created")

    op.execute("ALTER TABLE commerce_order_items DROP COLUMN IF EXISTS applied_campaign_code_snapshot")
    op.execute("ALTER TABLE commerce_order_items DROP COLUMN IF EXISTS applied_campaign_id")
    op.execute("ALTER TABLE commerce_order_items DROP COLUMN IF EXISTS promo_discount_vnd")
    op.execute("ALTER TABLE commerce_order_items DROP COLUMN IF EXISTS promo_discount_pct")
    op.execute("ALTER TABLE commerce_order_items DROP COLUMN IF EXISTS original_unit_price_vnd")

    op.execute("ALTER TABLE commerce_orders DROP CONSTRAINT IF EXISTS ck_com_orders_checkout_source")
    op.execute("ALTER TABLE commerce_orders DROP COLUMN IF EXISTS checkout_source")

    op.execute("ALTER TABLE marketing_campaigns DROP COLUMN IF EXISTS is_featured_sale")
    op.execute("ALTER TABLE marketing_campaigns DROP COLUMN IF EXISTS sale_banner_subtitle")
    op.execute("ALTER TABLE marketing_campaigns DROP COLUMN IF EXISTS banner_badge_text")
    op.execute(
        "UPDATE marketing_campaigns SET exposure_channel = 'IN_STORE_SIGNAGE' "
        "WHERE exposure_channel IN ('ONLINE_STOREFRONT', 'OMNICHANNEL')"
    )
    op.execute("ALTER TABLE marketing_campaigns DROP CONSTRAINT IF EXISTS ck_mkt_campaigns_exposure_channel")
    op.execute(
        "ALTER TABLE marketing_campaigns ADD CONSTRAINT ck_mkt_campaigns_exposure_channel "
        "CHECK (exposure_channel IN ('IN_STORE_SIGNAGE', 'POS_CASHIER_PROMPT', 'MEMBER_LOOKUP_MANUAL', 'RESEARCH_OBSERVED'))"
    )
