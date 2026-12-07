"""Create normalized 3NF marketing campaign, coupon, target, attribution, and audit tables (MARKETING-62).

Revision ID: 20261126_0032
Revises: 20261126_0031
Create Date: 2026-11-26 16:30:00+07:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261126_0032"
down_revision = "20261126_0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "marketing_campaigns",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("campaign_code", sa.String(length=64), nullable=False),
        sa.Column("campaign_name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("campaign_type", sa.String(length=32), nullable=False),
        sa.Column(
            "status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'DRAFT'"),
        ),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column(
            "currency",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'VND'"),
        ),
        sa.Column(
            "discount_value",
            sa.Numeric(18, 2),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "min_order_subtotal_vnd",
            sa.Numeric(18, 0),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("max_discount_amount_vnd", sa.Numeric(18, 0), nullable=True),
        sa.Column(
            "conflict_policy",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'BEST_DISCOUNT_WINS'"),
        ),
        sa.Column(
            "priority_rank",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("100"),
        ),
        sa.Column(
            "max_stack_discount_pct",
            sa.Numeric(5, 2),
            nullable=False,
            server_default=sa.text("50.00"),
        ),
        sa.Column("usage_limit_total", sa.Integer(), nullable=True),
        sa.Column(
            "redeemed_orders_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("per_customer_limit", sa.Integer(), nullable=True),
        sa.Column("budget_cap_vnd", sa.Numeric(18, 0), nullable=True),
        sa.Column(
            "fixed_campaign_cost_vnd",
            sa.Numeric(18, 0),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "variable_cost_per_order_vnd",
            sa.Numeric(18, 0),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "location_scope_mode",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'ALL_LOCATIONS'"),
        ),
        sa.Column(
            "target_scope_mode",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'ALL_CATALOG'"),
        ),
        sa.Column("target_customer_segment", sa.String(length=32), nullable=True),
        sa.Column(
            "exposure_channel",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'IN_STORE_SIGNAGE'"),
        ),
        sa.Column(
            "linked_price_list_id",
            sa.BigInteger(),
            sa.ForeignKey("product_price_lists.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "delivery_execution_mode",
            sa.String(length=40),
            nullable=False,
            server_default=sa.text("'NO_AUTO_CUSTOMER_DELIVERY'"),
        ),
        sa.Column(
            "data_classification",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'DEMO_SYNTHETIC_DATA'"),
        ),
        sa.Column(
            "created_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "source_namespace",
            "campaign_code",
            name="uq_mkt_campaigns_ns_code",
        ),
        sa.CheckConstraint(
            "campaign_type IN ('PERCENT_DISCOUNT', 'FIXED_AMOUNT_DISCOUNT', 'THRESHOLD_ORDER_DISCOUNT', 'PRICE_LIST_PROMO')",
            name="ck_mkt_campaigns_type",
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'SCHEDULED', 'ACTIVE', 'PAUSED', 'ENDED', 'CANCELLED')",
            name="ck_mkt_campaigns_status",
        ),
        sa.CheckConstraint(
            "end_date >= start_date",
            name="ck_mkt_campaigns_date_range",
        ),
        sa.CheckConstraint(
            "discount_value >= 0",
            name="ck_mkt_campaigns_disc_val_nonneg",
        ),
        sa.CheckConstraint(
            "(campaign_type NOT IN ('PERCENT_DISCOUNT') OR discount_value <= 100)",
            name="ck_mkt_campaigns_pct_cap_100",
        ),
        sa.CheckConstraint(
            "min_order_subtotal_vnd >= 0",
            name="ck_mkt_campaigns_min_subtotal_nonneg",
        ),
        sa.CheckConstraint(
            "max_discount_amount_vnd IS NULL OR max_discount_amount_vnd > 0",
            name="ck_mkt_campaigns_max_disc_pos",
        ),
        sa.CheckConstraint(
            "conflict_policy IN ('EXCLUSIVE_NO_STACK', 'BEST_DISCOUNT_WINS', 'STACKABLE_CAPPED')",
            name="ck_mkt_campaigns_conflict_policy",
        ),
        sa.CheckConstraint(
            "priority_rank >= 1 AND priority_rank <= 1000",
            name="ck_mkt_campaigns_priority_bounds",
        ),
        sa.CheckConstraint(
            "max_stack_discount_pct > 0 AND max_stack_discount_pct <= 100",
            name="ck_mkt_campaigns_stack_pct_bounds",
        ),
        sa.CheckConstraint(
            "usage_limit_total IS NULL OR usage_limit_total >= 1",
            name="ck_mkt_campaigns_usage_limit_pos",
        ),
        sa.CheckConstraint(
            "redeemed_orders_count >= 0",
            name="ck_mkt_campaigns_redeemed_nonneg",
        ),
        sa.CheckConstraint(
            "usage_limit_total IS NULL OR redeemed_orders_count <= usage_limit_total",
            name="ck_mkt_campaigns_redeemed_le_limit",
        ),
        sa.CheckConstraint(
            "per_customer_limit IS NULL OR per_customer_limit >= 1",
            name="ck_mkt_campaigns_cust_limit_pos",
        ),
        sa.CheckConstraint(
            "budget_cap_vnd IS NULL OR budget_cap_vnd >= 0",
            name="ck_mkt_campaigns_budget_nonneg",
        ),
        sa.CheckConstraint(
            "fixed_campaign_cost_vnd >= 0",
            name="ck_mkt_campaigns_fixed_cost_nonneg",
        ),
        sa.CheckConstraint(
            "variable_cost_per_order_vnd >= 0",
            name="ck_mkt_campaigns_var_cost_nonneg",
        ),
        sa.CheckConstraint(
            "location_scope_mode IN ('ALL_LOCATIONS', 'SELECTED_LOCATIONS')",
            name="ck_mkt_campaigns_loc_scope_mode",
        ),
        sa.CheckConstraint(
            "target_scope_mode IN ('ALL_CATALOG', 'CATEGORY', 'PRODUCT')",
            name="ck_mkt_campaigns_target_scope_mode",
        ),
        sa.CheckConstraint(
            "exposure_channel IN ('IN_STORE_SIGNAGE', 'POS_CASHIER_PROMPT', 'MEMBER_LOOKUP_MANUAL', 'RESEARCH_OBSERVED')",
            name="ck_mkt_campaigns_exposure_channel",
        ),
        sa.CheckConstraint(
            "delivery_execution_mode IN ('NO_AUTO_CUSTOMER_DELIVERY')",
            name="ck_mkt_campaigns_no_auto_delivery",
        ),
        sa.CheckConstraint(
            "currency IN ('VND')",
            name="ck_mkt_campaigns_currency_vnd",
        ),
        sa.CheckConstraint(
            "data_classification IN ('REAL_DATA', 'DEMO_SYNTHETIC_DATA', 'EXTERNAL_RESEARCH_DATA')",
            name="ck_mkt_campaigns_classification",
        ),
    )
    op.create_index(
        "ix_mkt_campaigns_ns_status_dates",
        "marketing_campaigns",
        ["source_namespace", "status", "start_date", "end_date"],
    )

    op.create_table(
        "marketing_campaign_locations",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "campaign_id",
            sa.BigInteger(),
            sa.ForeignKey("marketing_campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "location_id",
            sa.BigInteger(),
            sa.ForeignKey("org_locations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "campaign_id",
            "location_id",
            name="uq_mkt_campaign_locations_pair",
        ),
    )
    op.create_index(
        "ix_mkt_campaign_locations_loc",
        "marketing_campaign_locations",
        ["location_id"],
    )

    op.create_table(
        "marketing_campaign_targets",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "campaign_id",
            sa.BigInteger(),
            sa.ForeignKey("marketing_campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("target_type", sa.String(length=16), nullable=False),
        sa.Column("category_name", sa.String(length=120), nullable=True),
        sa.Column(
            "product_id",
            sa.BigInteger(),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "variant_id",
            sa.BigInteger(),
            sa.ForeignKey("product_variants.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "min_quantity",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
        sa.Column("override_discount_value", sa.Numeric(18, 2), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "target_type IN ('CATEGORY', 'PRODUCT')",
            name="ck_mkt_campaign_targets_type",
        ),
        sa.CheckConstraint(
            "(target_type = 'CATEGORY' AND category_name IS NOT NULL AND product_id IS NULL) "
            "OR (target_type = 'PRODUCT' AND product_id IS NOT NULL)",
            name="ck_mkt_campaign_targets_ref_consistency",
        ),
        sa.CheckConstraint(
            "min_quantity >= 1",
            name="ck_mkt_campaign_targets_min_qty_pos",
        ),
        sa.CheckConstraint(
            "override_discount_value IS NULL OR override_discount_value >= 0",
            name="ck_mkt_campaign_targets_override_nonneg",
        ),
    )
    op.create_index(
        "ix_mkt_campaign_targets_camp",
        "marketing_campaign_targets",
        ["campaign_id"],
    )
    op.create_index(
        "ix_mkt_campaign_targets_prod",
        "marketing_campaign_targets",
        ["product_id"],
    )

    op.create_table(
        "marketing_coupons",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "campaign_id",
            sa.BigInteger(),
            sa.ForeignKey("marketing_campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("coupon_code", sa.String(length=48), nullable=False),
        sa.Column("coupon_label", sa.String(length=160), nullable=True),
        sa.Column(
            "status",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'ACTIVE'"),
        ),
        sa.Column("min_order_subtotal_vnd", sa.Numeric(18, 0), nullable=True),
        sa.Column("max_redemptions", sa.Integer(), nullable=True),
        sa.Column(
            "redeemed_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("per_customer_limit", sa.Integer(), nullable=True),
        sa.Column(
            "created_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "source_namespace",
            "coupon_code",
            name="uq_mkt_coupons_ns_code",
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'DISABLED', 'EXPIRED')",
            name="ck_mkt_coupons_status",
        ),
        sa.CheckConstraint(
            "min_order_subtotal_vnd IS NULL OR min_order_subtotal_vnd >= 0",
            name="ck_mkt_coupons_min_subtotal_nonneg",
        ),
        sa.CheckConstraint(
            "max_redemptions IS NULL OR max_redemptions >= 1",
            name="ck_mkt_coupons_max_redemptions_pos",
        ),
        sa.CheckConstraint(
            "redeemed_count >= 0",
            name="ck_mkt_coupons_redeemed_nonneg",
        ),
        sa.CheckConstraint(
            "max_redemptions IS NULL OR redeemed_count <= max_redemptions",
            name="ck_mkt_coupons_redeemed_le_max",
        ),
        sa.CheckConstraint(
            "per_customer_limit IS NULL OR per_customer_limit >= 1",
            name="ck_mkt_coupons_cust_limit_pos",
        ),
    )
    op.create_index(
        "ix_mkt_coupons_campaign",
        "marketing_coupons",
        ["campaign_id", "status"],
    )

    op.create_table(
        "marketing_order_attributions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "campaign_id",
            sa.BigInteger(),
            sa.ForeignKey("marketing_campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "coupon_id",
            sa.BigInteger(),
            sa.ForeignKey("marketing_coupons.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "operational_sale_id",
            sa.BigInteger(),
            sa.ForeignKey("operational_sale_orders.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "sales_order_id",
            sa.BigInteger(),
            sa.ForeignKey("sales_orders.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "location_id",
            sa.BigInteger(),
            sa.ForeignKey("org_locations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("order_date", sa.Date(), nullable=False),
        sa.Column("external_customer_ref", sa.String(length=64), nullable=True),
        sa.Column("gross_subtotal_vnd", sa.Numeric(18, 0), nullable=False),
        sa.Column("attributed_discount_vnd", sa.Numeric(18, 0), nullable=False),
        sa.Column("net_revenue_vnd", sa.Numeric(18, 0), nullable=False),
        sa.Column("attribution_source", sa.String(length=32), nullable=False),
        sa.Column("idempotency_key", sa.String(length=64), nullable=True),
        sa.Column("provenance_note", sa.String(length=300), nullable=True),
        sa.Column(
            "data_classification",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'DEMO_SYNTHETIC_DATA'"),
        ),
        sa.Column(
            "created_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "campaign_id",
            "operational_sale_id",
            name="uq_mkt_attr_campaign_op_sale",
        ),
        sa.UniqueConstraint(
            "campaign_id",
            "sales_order_id",
            name="uq_mkt_attr_campaign_sales_order",
        ),
        sa.CheckConstraint(
            "operational_sale_id IS NOT NULL OR sales_order_id IS NOT NULL",
            name="ck_mkt_attr_has_order_target",
        ),
        sa.CheckConstraint(
            "attribution_source IN ('POS_CAMPAIGN_CODE', 'POS_COUPON_REDEMPTION', 'EXPLICIT_RESEARCH_IMPORT')",
            name="ck_mkt_attr_source",
        ),
        sa.CheckConstraint(
            "gross_subtotal_vnd >= 0 AND attributed_discount_vnd >= 0 AND net_revenue_vnd >= 0",
            name="ck_mkt_attr_amounts_nonneg",
        ),
        sa.CheckConstraint(
            "attributed_discount_vnd <= gross_subtotal_vnd",
            name="ck_mkt_attr_disc_le_subtotal",
        ),
        sa.CheckConstraint(
            "data_classification IN ('REAL_DATA', 'DEMO_SYNTHETIC_DATA', 'EXTERNAL_RESEARCH_DATA')",
            name="ck_mkt_attr_classification",
        ),
    )
    op.create_index(
        "uq_mkt_attr_ns_idempotency",
        "marketing_order_attributions",
        ["source_namespace", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.create_index(
        "ix_mkt_attr_ns_camp_date",
        "marketing_order_attributions",
        ["source_namespace", "campaign_id", "order_date"],
    )
    op.create_index(
        "ix_mkt_attr_ns_cust_ref",
        "marketing_order_attributions",
        ["source_namespace", "external_customer_ref"],
    )

    op.create_table(
        "marketing_campaign_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "campaign_id",
            sa.BigInteger(),
            sa.ForeignKey("marketing_campaigns.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("summary_vi", sa.String(length=500), nullable=False),
        sa.Column("details_json", sa.Text(), nullable=True),
        sa.Column(
            "actor_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "event_type IN ("
            "'CREATED', 'UPDATED', 'STATUS_CHANGED', 'COUPON_CREATED', "
            "'COUPON_STATUS_CHANGED', 'REDEMPTION_RECORDED', "
            "'RESEARCH_ATTRIBUTIONS_IMPORTED', 'OUTBOUND_DISPATCH_BLOCKED'"
            ")",
            name="ck_mkt_campaign_events_type",
        ),
    )
    op.create_index(
        "ix_mkt_campaign_events_ns_created",
        "marketing_campaign_events",
        ["source_namespace", "created_at", "id"],
    )
    op.create_index(
        "ix_mkt_campaign_events_camp",
        "marketing_campaign_events",
        ["campaign_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_mkt_campaign_events_camp", table_name="marketing_campaign_events")
    op.drop_index("ix_mkt_campaign_events_ns_created", table_name="marketing_campaign_events")
    op.drop_table("marketing_campaign_events")

    op.drop_index("ix_mkt_attr_ns_cust_ref", table_name="marketing_order_attributions")
    op.drop_index("ix_mkt_attr_ns_camp_date", table_name="marketing_order_attributions")
    op.drop_index("uq_mkt_attr_ns_idempotency", table_name="marketing_order_attributions")
    op.drop_table("marketing_order_attributions")

    op.drop_index("ix_mkt_coupons_campaign", table_name="marketing_coupons")
    op.drop_table("marketing_coupons")

    op.drop_index("ix_mkt_campaign_targets_prod", table_name="marketing_campaign_targets")
    op.drop_index("ix_mkt_campaign_targets_camp", table_name="marketing_campaign_targets")
    op.drop_table("marketing_campaign_targets")

    op.drop_index("ix_mkt_campaign_locations_loc", table_name="marketing_campaign_locations")
    op.drop_table("marketing_campaign_locations")

    op.drop_index("ix_mkt_campaigns_ns_status_dates", table_name="marketing_campaigns")
    op.drop_table("marketing_campaigns")
