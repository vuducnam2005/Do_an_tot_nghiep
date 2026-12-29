"""Normalized 3NF ORM models for marketing campaigns, coupons, target scopes, attributions, and audit events (MARKETING-62)."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class MarketingCampaign(Base):
    """Promotion campaign definition with explicit conflict policy, cost structure, and no-auto-delivery guard."""

    __tablename__ = "marketing_campaigns"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "campaign_code",
            name="uq_mkt_campaigns_ns_code",
        ),
        CheckConstraint(
            "campaign_type IN ('PERCENT_DISCOUNT', 'FIXED_AMOUNT_DISCOUNT', 'THRESHOLD_ORDER_DISCOUNT', 'PRICE_LIST_PROMO')",
            name="ck_mkt_campaigns_type",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'SCHEDULED', 'ACTIVE', 'PAUSED', 'ENDED', 'CANCELLED')",
            name="ck_mkt_campaigns_status",
        ),
        CheckConstraint(
            "end_date >= start_date",
            name="ck_mkt_campaigns_date_range",
        ),
        CheckConstraint(
            "discount_value >= 0",
            name="ck_mkt_campaigns_disc_val_nonneg",
        ),
        CheckConstraint(
            "(campaign_type NOT IN ('PERCENT_DISCOUNT') OR discount_value <= 100)",
            name="ck_mkt_campaigns_pct_cap_100",
        ),
        CheckConstraint(
            "min_order_subtotal_vnd >= 0",
            name="ck_mkt_campaigns_min_subtotal_nonneg",
        ),
        CheckConstraint(
            "max_discount_amount_vnd IS NULL OR max_discount_amount_vnd > 0",
            name="ck_mkt_campaigns_max_disc_pos",
        ),
        CheckConstraint(
            "conflict_policy IN ('EXCLUSIVE_NO_STACK', 'BEST_DISCOUNT_WINS', 'STACKABLE_CAPPED')",
            name="ck_mkt_campaigns_conflict_policy",
        ),
        CheckConstraint(
            "priority_rank >= 1 AND priority_rank <= 1000",
            name="ck_mkt_campaigns_priority_bounds",
        ),
        CheckConstraint(
            "max_stack_discount_pct > 0 AND max_stack_discount_pct <= 100",
            name="ck_mkt_campaigns_stack_pct_bounds",
        ),
        CheckConstraint(
            "usage_limit_total IS NULL OR usage_limit_total >= 1",
            name="ck_mkt_campaigns_usage_limit_pos",
        ),
        CheckConstraint(
            "redeemed_orders_count >= 0",
            name="ck_mkt_campaigns_redeemed_nonneg",
        ),
        CheckConstraint(
            "usage_limit_total IS NULL OR redeemed_orders_count <= usage_limit_total",
            name="ck_mkt_campaigns_redeemed_le_limit",
        ),
        CheckConstraint(
            "per_customer_limit IS NULL OR per_customer_limit >= 1",
            name="ck_mkt_campaigns_cust_limit_pos",
        ),
        CheckConstraint(
            "budget_cap_vnd IS NULL OR budget_cap_vnd >= 0",
            name="ck_mkt_campaigns_budget_nonneg",
        ),
        CheckConstraint(
            "fixed_campaign_cost_vnd >= 0",
            name="ck_mkt_campaigns_fixed_cost_nonneg",
        ),
        CheckConstraint(
            "variable_cost_per_order_vnd >= 0",
            name="ck_mkt_campaigns_var_cost_nonneg",
        ),
        CheckConstraint(
            "location_scope_mode IN ('ALL_LOCATIONS', 'SELECTED_LOCATIONS')",
            name="ck_mkt_campaigns_loc_scope_mode",
        ),
        CheckConstraint(
            "target_scope_mode IN ('ALL_CATALOG', 'CATEGORY', 'PRODUCT')",
            name="ck_mkt_campaigns_target_scope_mode",
        ),
        CheckConstraint(
            "exposure_channel IN ('IN_STORE_SIGNAGE', 'POS_CASHIER_PROMPT', 'MEMBER_LOOKUP_MANUAL', 'RESEARCH_OBSERVED', 'ONLINE_STOREFRONT', 'OMNICHANNEL')",
            name="ck_mkt_campaigns_exposure_channel",
        ),
        CheckConstraint(
            "delivery_execution_mode IN ('NO_AUTO_CUSTOMER_DELIVERY')",
            name="ck_mkt_campaigns_no_auto_delivery",
        ),
        CheckConstraint(
            "currency IN ('VND')",
            name="ck_mkt_campaigns_currency_vnd",
        ),
        CheckConstraint(
            "data_classification IN ('REAL_DATA', 'DEMO_SYNTHETIC_DATA', 'EXTERNAL_RESEARCH_DATA')",
            name="ck_mkt_campaigns_classification",
        ),
        Index(
            "ix_mkt_campaigns_ns_status_dates",
            "source_namespace",
            "status",
            "start_date",
            "end_date",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    campaign_code: Mapped[str] = mapped_column(String(64), nullable=False)
    campaign_name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)

    campaign_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="DRAFT",
        server_default=sa.text("'DRAFT'"),
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)

    currency: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="VND",
        server_default=sa.text("'VND'"),
    )
    discount_value: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False,
        default=Decimal("0.00"),
        server_default=sa.text("0"),
    )
    min_order_subtotal_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0),
        nullable=False,
        default=Decimal("0"),
        server_default=sa.text("0"),
    )
    max_discount_amount_vnd: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 0),
        nullable=True,
    )

    conflict_policy: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="BEST_DISCOUNT_WINS",
        server_default=sa.text("'BEST_DISCOUNT_WINS'"),
    )
    priority_rank: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=100,
        server_default=sa.text("100"),
    )
    max_stack_discount_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2),
        nullable=False,
        default=Decimal("50.00"),
        server_default=sa.text("50.00"),
    )

    usage_limit_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    redeemed_orders_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    per_customer_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    budget_cap_vnd: Mapped[Decimal | None] = mapped_column(Numeric(18, 0), nullable=True)
    fixed_campaign_cost_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0),
        nullable=False,
        default=Decimal("0"),
        server_default=sa.text("0"),
    )
    variable_cost_per_order_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0),
        nullable=False,
        default=Decimal("0"),
        server_default=sa.text("0"),
    )

    location_scope_mode: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="ALL_LOCATIONS",
        server_default=sa.text("'ALL_LOCATIONS'"),
    )
    target_scope_mode: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="ALL_CATALOG",
        server_default=sa.text("'ALL_CATALOG'"),
    )
    target_customer_segment: Mapped[str | None] = mapped_column(String(32), nullable=True)
    exposure_channel: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="IN_STORE_SIGNAGE",
        server_default=sa.text("'IN_STORE_SIGNAGE'"),
    )
    linked_price_list_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("product_price_lists.id", ondelete="SET NULL"),
        nullable=True,
    )
    delivery_execution_mode: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="NO_AUTO_CUSTOMER_DELIVERY",
        server_default=sa.text("'NO_AUTO_CUSTOMER_DELIVERY'"),
    )
    banner_badge_text: Mapped[str | None] = mapped_column(String(60), nullable=True)
    sale_banner_subtitle: Mapped[str | None] = mapped_column(String(240), nullable=True)
    is_featured_sale: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    data_classification: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="DEMO_SYNTHETIC_DATA",
        server_default=sa.text("'DEMO_SYNTHETIC_DATA'"),
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )

    locations: Mapped[list[MarketingCampaignLocation]] = relationship(
        back_populates="campaign",
        cascade="all, delete-orphan",
    )
    targets: Mapped[list[MarketingCampaignTarget]] = relationship(
        back_populates="campaign",
        cascade="all, delete-orphan",
    )
    coupons: Mapped[list[MarketingCoupon]] = relationship(
        back_populates="campaign",
        cascade="all, delete-orphan",
    )
    attributions: Mapped[list[MarketingOrderAttribution]] = relationship(
        back_populates="campaign",
        cascade="all, delete-orphan",
    )


class MarketingCampaignLocation(Base):
    """3NF bridge mapping a campaign to specific organization locations (ORG-45)."""

    __tablename__ = "marketing_campaign_locations"
    __table_args__ = (
        UniqueConstraint(
            "campaign_id",
            "location_id",
            name="uq_mkt_campaign_locations_pair",
        ),
        Index("ix_mkt_campaign_locations_loc", "location_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("marketing_campaigns.id", ondelete="CASCADE"),
        nullable=False,
    )
    location_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )

    campaign: Mapped[MarketingCampaign] = relationship(back_populates="locations")


class MarketingCampaignTarget(Base):
    """3NF product or category eligibility rule belonging to a campaign."""

    __tablename__ = "marketing_campaign_targets"
    __table_args__ = (
        CheckConstraint(
            "target_type IN ('CATEGORY', 'PRODUCT')",
            name="ck_mkt_campaign_targets_type",
        ),
        CheckConstraint(
            "(target_type = 'CATEGORY' AND category_name IS NOT NULL AND product_id IS NULL) "
            "OR (target_type = 'PRODUCT' AND product_id IS NOT NULL)",
            name="ck_mkt_campaign_targets_ref_consistency",
        ),
        CheckConstraint(
            "min_quantity >= 1",
            name="ck_mkt_campaign_targets_min_qty_pos",
        ),
        CheckConstraint(
            "override_discount_value IS NULL OR override_discount_value >= 0",
            name="ck_mkt_campaign_targets_override_nonneg",
        ),
        Index("ix_mkt_campaign_targets_camp", "campaign_id"),
        Index("ix_mkt_campaign_targets_prod", "product_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    campaign_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("marketing_campaigns.id", ondelete="CASCADE"),
        nullable=False,
    )
    target_type: Mapped[str] = mapped_column(String(16), nullable=False)
    category_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    product_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=True,
    )
    variant_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("product_variants.id", ondelete="SET NULL"),
        nullable=True,
    )
    min_quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=sa.text("1"),
    )
    override_discount_value: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 2),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )

    campaign: Mapped[MarketingCampaign] = relationship(back_populates="targets")


class MarketingCoupon(Base):
    """Redeemable coupon / promo code linked to a MarketingCampaign."""

    __tablename__ = "marketing_coupons"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "coupon_code",
            name="uq_mkt_coupons_ns_code",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'DISABLED', 'EXPIRED')",
            name="ck_mkt_coupons_status",
        ),
        CheckConstraint(
            "min_order_subtotal_vnd IS NULL OR min_order_subtotal_vnd >= 0",
            name="ck_mkt_coupons_min_subtotal_nonneg",
        ),
        CheckConstraint(
            "max_redemptions IS NULL OR max_redemptions >= 1",
            name="ck_mkt_coupons_max_redemptions_pos",
        ),
        CheckConstraint(
            "redeemed_count >= 0",
            name="ck_mkt_coupons_redeemed_nonneg",
        ),
        CheckConstraint(
            "max_redemptions IS NULL OR redeemed_count <= max_redemptions",
            name="ck_mkt_coupons_redeemed_le_max",
        ),
        CheckConstraint(
            "per_customer_limit IS NULL OR per_customer_limit >= 1",
            name="ck_mkt_coupons_cust_limit_pos",
        ),
        CheckConstraint(
            "ends_at IS NULL OR starts_at IS NULL OR ends_at > starts_at",
            name="ck_mkt_coupons_time_window",
        ),
        CheckConstraint(
            "total_claim_limit IS NULL OR total_claim_limit >= 1",
            name="ck_mkt_coupons_claim_limit_pos",
        ),
        CheckConstraint(
            "claimed_count >= 0",
            name="ck_mkt_coupons_claimed_nonneg",
        ),
        CheckConstraint(
            "total_claim_limit IS NULL OR claimed_count <= total_claim_limit",
            name="ck_mkt_coupons_claimed_le_limit",
        ),
        Index("ix_mkt_coupons_campaign", "campaign_id", "status"),
        Index(
            "ix_mkt_coupons_ns_public_window",
            "source_namespace",
            "status",
            "is_public_listed",
            "starts_at",
            "ends_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    campaign_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("marketing_campaigns.id", ondelete="CASCADE"),
        nullable=False,
    )
    coupon_code: Mapped[str] = mapped_column(String(48), nullable=False)
    coupon_label: Mapped[str | None] = mapped_column(String(160), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="ACTIVE",
        server_default=sa.text("'ACTIVE'"),
    )
    min_order_subtotal_vnd: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 0),
        nullable=True,
    )
    max_redemptions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    redeemed_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    per_customer_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    total_claim_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    claimed_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    icon_key: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="emerald-percent",
        server_default=sa.text("'emerald-percent'"),
    )
    custom_icon_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_public_listed: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )

    campaign: Mapped[MarketingCampaign] = relationship(back_populates="coupons")


class MarketingOrderAttribution(Base):
    """Explicit 3NF campaign/coupon order redemption & attribution record without mutating confirmed sale snapshots."""

    __tablename__ = "marketing_order_attributions"
    __table_args__ = (
        UniqueConstraint(
            "campaign_id",
            "operational_sale_id",
            name="uq_mkt_attr_campaign_op_sale",
        ),
        UniqueConstraint(
            "campaign_id",
            "sales_order_id",
            name="uq_mkt_attr_campaign_sales_order",
        ),
        Index(
            "uq_mkt_attr_ns_idempotency",
            "source_namespace",
            "idempotency_key",
            unique=True,
            postgresql_where=sa.text("idempotency_key IS NOT NULL"),
        ),
        CheckConstraint(
            "operational_sale_id IS NOT NULL OR sales_order_id IS NOT NULL",
            name="ck_mkt_attr_has_order_target",
        ),
        CheckConstraint(
            "attribution_source IN ('POS_CAMPAIGN_CODE', 'POS_COUPON_REDEMPTION', 'EXPLICIT_RESEARCH_IMPORT')",
            name="ck_mkt_attr_source",
        ),
        CheckConstraint(
            "gross_subtotal_vnd >= 0 AND attributed_discount_vnd >= 0 AND net_revenue_vnd >= 0",
            name="ck_mkt_attr_amounts_nonneg",
        ),
        CheckConstraint(
            "attributed_discount_vnd <= gross_subtotal_vnd",
            name="ck_mkt_attr_disc_le_subtotal",
        ),
        CheckConstraint(
            "data_classification IN ('REAL_DATA', 'DEMO_SYNTHETIC_DATA', 'EXTERNAL_RESEARCH_DATA')",
            name="ck_mkt_attr_classification",
        ),
        Index("ix_mkt_attr_ns_camp_date", "source_namespace", "campaign_id", "order_date"),
        Index("ix_mkt_attr_ns_cust_ref", "source_namespace", "external_customer_ref"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    campaign_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("marketing_campaigns.id", ondelete="CASCADE"),
        nullable=False,
    )
    coupon_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("marketing_coupons.id", ondelete="SET NULL"),
        nullable=True,
    )
    operational_sale_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("operational_sale_orders.id", ondelete="CASCADE"),
        nullable=True,
    )
    sales_order_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("sales_orders.id", ondelete="CASCADE"),
        nullable=True,
    )
    location_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="SET NULL"),
        nullable=True,
    )
    order_date: Mapped[date] = mapped_column(Date, nullable=False)
    external_customer_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    gross_subtotal_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    attributed_discount_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    net_revenue_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    attribution_source: Mapped[str] = mapped_column(String(32), nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    provenance_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    data_classification: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="DEMO_SYNTHETIC_DATA",
        server_default=sa.text("'DEMO_SYNTHETIC_DATA'"),
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )

    campaign: Mapped[MarketingCampaign] = relationship(back_populates="attributions")


class MarketingCampaignEvent(Base):
    """Immutable audit log of campaign lifecycle, coupon, redemption, and outbound-block actions."""

    __tablename__ = "marketing_campaign_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ("
            "'CREATED', 'UPDATED', 'STATUS_CHANGED', 'COUPON_CREATED', "
            "'COUPON_STATUS_CHANGED', 'REDEMPTION_RECORDED', "
            "'RESEARCH_ATTRIBUTIONS_IMPORTED', 'OUTBOUND_DISPATCH_BLOCKED'"
            ")",
            name="ck_mkt_campaign_events_type",
        ),
        Index("ix_mkt_campaign_events_ns_created", "source_namespace", "created_at", "id"),
        Index("ix_mkt_campaign_events_camp", "campaign_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    campaign_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("marketing_campaigns.id", ondelete="SET NULL"),
        nullable=True,
    )
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    summary_vi: Mapped[str] = mapped_column(String(500), nullable=False)
    details_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
