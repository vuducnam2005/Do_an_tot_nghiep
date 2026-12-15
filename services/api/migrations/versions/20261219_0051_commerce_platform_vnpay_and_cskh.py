"""Additive Commerce platform, Storefront customer identity, VNPAY orders/refunds & CSKH tables.

Revision ID: 20261219_0051
Revises: 20261218_0050
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261219_0051"
down_revision = "20261218_0050"
branch_labels = None
depends_on = None

_COMMERCE_AND_CSKH_TABLES = (
    "cskh_assignment_audits",
    "cskh_realtime_events",
    "cskh_attachments",
    "cskh_messages",
    "cskh_conversations",
    "commerce_funnel_events",
    "commerce_reviews",
    "commerce_outbox_events",
    "commerce_refunds",
    "commerce_return_lines",
    "commerce_return_requests",
    "commerce_reconciliation_exceptions",
    "commerce_payment_webhook_logs",
    "commerce_payment_attempts",
    "commerce_pickup_tokens",
    "commerce_order_schedule_histories",
    "commerce_order_events",
    "commerce_stock_reservations",
    "commerce_order_items",
    "commerce_orders",
    "commerce_cart_items",
    "commerce_carts",
    "commerce_site_content_versions",
    "commerce_branch_listings",
    "commerce_store_configs",
    "commerce_product_media",
    "commerce_product_profiles",
    "storefront_customer_addresses",
    "storefront_customer_sessions",
    "storefront_customer_accounts",
)


def upgrade() -> None:
    # Ensure ORM tables are created strictly from registered metadata (idempotent, additive only).
    from app.db.base import Base
    import app.modules.commerce.models  # noqa: F401
    import app.modules.cskh.models  # noqa: F401

    bind = op.get_bind()
    target_names = set(_COMMERCE_AND_CSKH_TABLES)
    tables_to_create = [
        tbl for tbl in Base.metadata.sorted_tables if tbl.name in target_names
    ]
    Base.metadata.create_all(bind=bind, tables=tables_to_create, checkfirst=True)

    # Extend check constraints additively where existing tables track online origins/channels.
    op.execute(
        "ALTER TABLE customer_profiles DROP CONSTRAINT IF EXISTS ck_customer_profiles_origin"
    )
    op.execute(
        "ALTER TABLE customer_profiles ADD CONSTRAINT ck_customer_profiles_origin "
        "CHECK (profile_origin IN ('MANUAL_REGISTRATION', 'OPERATIONAL_POS_AUTO_REF', 'CSV_RESEARCH_IMPORT', 'ONLINE_STOREFRONT'))"
    )
    op.execute(
        "ALTER TABLE customer_order_links DROP CONSTRAINT IF EXISTS ck_cust_order_links_source"
    )
    op.execute(
        "ALTER TABLE customer_order_links ADD CONSTRAINT ck_cust_order_links_source "
        "CHECK (link_source IN ('OPERATIONAL_POS_REF', 'EXPLICIT_CSV_IMPORT', 'MANUAL_VERIFIED_LINK', 'ONLINE_STOREFRONT'))"
    )
    op.execute(
        "ALTER TABLE marketing_campaigns DROP CONSTRAINT IF EXISTS ck_mkt_campaigns_exposure_channel"
    )
    op.execute(
        "ALTER TABLE marketing_campaigns ADD CONSTRAINT ck_mkt_campaigns_exposure_channel "
        "CHECK (exposure_channel IN ('IN_STORE_SIGNAGE', 'POS_CASHIER_PROMPT', 'MEMBER_LOOKUP_MANUAL', 'RESEARCH_OBSERVED', 'ONLINE_STOREFRONT', 'OMNICHANNEL'))"
    )


def downgrade() -> None:
    bind = op.get_bind()
    op.execute(
        "ALTER TABLE marketing_campaigns DROP CONSTRAINT IF EXISTS ck_mkt_campaigns_exposure_channel"
    )
    op.execute(
        "ALTER TABLE marketing_campaigns ADD CONSTRAINT ck_mkt_campaigns_exposure_channel "
        "CHECK (exposure_channel IN ('IN_STORE_SIGNAGE', 'POS_CASHIER_PROMPT', 'MEMBER_LOOKUP_MANUAL', 'RESEARCH_OBSERVED'))"
    )
    op.execute(
        "ALTER TABLE customer_order_links DROP CONSTRAINT IF EXISTS ck_cust_order_links_source"
    )
    op.execute(
        "ALTER TABLE customer_order_links ADD CONSTRAINT ck_cust_order_links_source "
        "CHECK (link_source IN ('OPERATIONAL_POS_REF', 'EXPLICIT_CSV_IMPORT', 'MANUAL_VERIFIED_LINK'))"
    )
    op.execute(
        "ALTER TABLE customer_profiles DROP CONSTRAINT IF EXISTS ck_customer_profiles_origin"
    )
    op.execute(
        "ALTER TABLE customer_profiles ADD CONSTRAINT ck_customer_profiles_origin "
        "CHECK (profile_origin IN ('MANUAL_REGISTRATION', 'OPERATIONAL_POS_AUTO_REF', 'CSV_RESEARCH_IMPORT'))"
    )
    for table_name in _COMMERCE_AND_CSKH_TABLES:
        op.execute(sa.text(f"DROP TABLE IF EXISTS {table_name} CASCADE"))
    _ = bind
