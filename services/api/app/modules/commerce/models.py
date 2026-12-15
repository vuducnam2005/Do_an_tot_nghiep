"""SQLAlchemy 2.0 ORM models for Commerce, Storefront Customer Identity, Reservations, Orders, VNPAY, Returns & Refunds."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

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
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class StorefrontCustomerAccount(Base):
    """Public storefront customer login principal — strictly separate from internal auth_users."""

    __tablename__ = "storefront_customer_accounts"
    __table_args__ = (
        UniqueConstraint("source_namespace", "email_normalized", name="uq_sf_cust_ns_email"),
        CheckConstraint("status IN ('ACTIVE', 'SUSPENDED', 'DELETED')", name="ck_sf_cust_status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"), index=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    customer_profile_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("customer_profiles.id", ondelete="SET NULL"), index=True
    )
    email_normalized: Mapped[str] = mapped_column(String(180), nullable=False)
    phone_normalized: Mapped[str | None] = mapped_column(String(32), index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    email_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    phone_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class StorefrontCustomerSession(Base):
    """Server-side opaque session for Storefront customers (SHA-256 token_hash only)."""

    __tablename__ = "storefront_customer_sessions"
    __table_args__ = (
        Index("ix_sf_cust_ses_account_active", "customer_account_id", "revoked_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    customer_account_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("storefront_customer_accounts.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    client_ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StorefrontCustomerAddress(Base):
    """Saved delivery address book owned strictly by one StorefrontCustomerAccount."""

    __tablename__ = "storefront_customer_addresses"
    __table_args__ = (
        Index("ix_sf_cust_addr_owner", "customer_account_id", "is_default"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"))
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    customer_account_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("storefront_customer_accounts.id", ondelete="CASCADE"), nullable=False
    )
    label: Mapped[str] = mapped_column(String(60), nullable=False, default="Nhà riêng")
    recipient_name: Mapped[str] = mapped_column(String(120), nullable=False)
    recipient_phone: Mapped[str] = mapped_column(String(24), nullable=False)
    city_name: Mapped[str] = mapped_column(String(80), nullable=False)
    district_name: Mapped[str] = mapped_column(String(80), nullable=False)
    ward_name: Mapped[str | None] = mapped_column(String(80))
    street_address: Mapped[str] = mapped_column(String(255), nullable=False)
    delivery_note: Mapped[str | None] = mapped_column(String(255))
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommerceProductProfile(Base):
    """Online publication metadata extending canonical products without duplicating SKU/cost/stock."""

    __tablename__ = "commerce_product_profiles"
    __table_args__ = (
        UniqueConstraint("source_namespace", "product_id", name="uq_com_prod_profile_prod"),
        UniqueConstraint("source_namespace", "slug", name="uq_com_prod_profile_slug"),
        CheckConstraint("tax_rate_pct >= 0 AND tax_rate_pct <= 100", name="ck_com_prod_tax_rate"),
        CheckConstraint("weight_grams >= 0", name="ck_com_prod_weight"),
        CheckConstraint("min_shelf_life_days >= 0", name="ck_com_prod_shelf_life"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"))
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    slug: Mapped[str] = mapped_column(String(160), nullable=False)
    is_published_online: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    is_featured: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    allow_preorder: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    short_description: Mapped[str | None] = mapped_column(String(320))
    description_text: Mapped[str | None] = mapped_column(Text)
    specifications_json: Mapped[str | None] = mapped_column(Text)
    policy_note: Mapped[str | None] = mapped_column(Text)
    tax_rate_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.00"))
    weight_grams: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    min_shelf_life_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_by_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommerceProductMedia(Base):
    """Validated product images stored strictly outside public web directory."""

    __tablename__ = "commerce_product_media"
    __table_args__ = (
        Index("ix_com_media_product_sort", "product_id", "sort_order"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"))
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    variant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("product_variants.id", ondelete="SET NULL"))
    storage_relpath: Mapped[str] = mapped_column(String(255), nullable=False)
    thumbnail_relpath: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_hex: Mapped[str] = mapped_column(String(64), nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    alt_text: Mapped[str] = mapped_column(String(180), nullable=False, default="")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    uploaded_by_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommerceStoreConfig(Base):
    """Per-branch online fulfillment, operating hours, pickup cutoff, and shipping zone config."""

    __tablename__ = "commerce_store_configs"
    __table_args__ = (
        UniqueConstraint("source_namespace", "location_id", name="uq_com_store_cfg_loc"),
        CheckConstraint("prep_time_minutes >= 5 AND prep_time_minutes <= 1440", name="ck_com_store_prep"),
        CheckConstraint("pickup_hold_hours >= 1 AND pickup_hold_hours <= 336", name="ck_com_store_hold_hrs"),
        CheckConstraint("max_daily_online_orders >= 0", name="ck_com_store_max_orders"),
        CheckConstraint("base_shipping_fee_vnd >= 0", name="ck_com_store_ship_fee"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"))
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=False)
    is_online_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    accepting_new_orders: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    pickup_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    delivery_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    contact_phone: Mapped[str | None] = mapped_column(String(32))
    open_time_hhmm: Mapped[str] = mapped_column(String(5), nullable=False, default="08:00")
    close_time_hhmm: Mapped[str] = mapped_column(String(5), nullable=False, default="21:00")
    order_cutoff_hhmm: Mapped[str] = mapped_column(String(5), nullable=False, default="19:30")
    prep_time_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    pickup_hold_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=48)
    max_daily_online_orders: Mapped[int] = mapped_column(Integer, nullable=False, default=200)
    base_shipping_fee_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False, default=Decimal("25000"))
    free_shipping_threshold_vnd: Mapped[Decimal | None] = mapped_column(Numeric(18, 0))
    delivery_districts_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    local_notice_text: Mapped[str | None] = mapped_column(String(500))
    updated_by_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommerceBranchListing(Base):
    """Per-branch listing toggle and prep constraint for a published product."""

    __tablename__ = "commerce_branch_listings"
    __table_args__ = (
        UniqueConstraint("source_namespace", "location_id", "product_id", name="uq_com_branch_listing"),
        CheckConstraint("max_qty_per_order >= 1 AND max_qty_per_order <= 1000", name="ck_com_bl_max_qty"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"))
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    location_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=False)
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    is_listed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    allow_preorder_local: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    prep_time_minutes_override: Mapped[int | None] = mapped_column(Integer)
    max_qty_per_order: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    updated_by_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommerceSiteContentVersion(Base):
    """Structured CMS content blocks (banners, nav, homepage sections, policies) with Draft/Preview/Publish/Rollback."""

    __tablename__ = "commerce_site_content_versions"
    __table_args__ = (
        UniqueConstraint("source_namespace", "content_key", "version_number", name="uq_com_cms_key_ver"),
        CheckConstraint(
            "content_type IN ('HOMEPAGE_BLOCKS', 'HERO_BANNERS', 'POLICY_PAGE', 'NAV_MENU', 'BRANCH_LOCAL_NOTICE')",
            name="ck_com_cms_type",
        ),
        CheckConstraint("status IN ('DRAFT', 'PUBLISHED', 'ARCHIVED')", name="ck_com_cms_status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"))
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    content_key: Mapped[str] = mapped_column(String(80), nullable=False)
    content_type: Mapped[str] = mapped_column(String(32), nullable=False)
    location_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("org_locations.id", ondelete="RESTRICT"))
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_by_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"))
    published_by_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommerceCart(Base):
    """Customer shopping cart (does NOT reserve inventory until checkout order creation)."""

    __tablename__ = "commerce_carts"
    __table_args__ = (
        UniqueConstraint("source_namespace", "customer_account_id", name="uq_com_cart_customer"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"))
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    customer_account_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("storefront_customer_accounts.id", ondelete="CASCADE"), nullable=False
    )
    selected_location_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("org_locations.id", ondelete="SET NULL")
    )
    applied_coupon_code: Mapped[str | None] = mapped_column(String(64))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommerceCartItem(Base):
    __tablename__ = "commerce_cart_items"
    __table_args__ = (
        UniqueConstraint("cart_id", "product_id", "variant_key", name="uq_com_cart_item_prod"),
        CheckConstraint("quantity >= 1 AND quantity <= 500", name="ck_com_cart_item_qty"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    cart_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("commerce_carts.id", ondelete="CASCADE"), nullable=False)
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    variant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("product_variants.id", ondelete="SET NULL"))
    variant_key: Mapped[str] = mapped_column(String(40), nullable=False, default="BASE")
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommerceOrder(Base):
    """Single-store online order with strictly separated Order, Payment, and Fulfillment state axes."""

    __tablename__ = "commerce_orders"
    __table_args__ = (
        UniqueConstraint("source_namespace", "order_code", name="uq_com_orders_code"),
        UniqueConstraint("source_namespace", "customer_account_id", "idempotency_key", name="uq_com_orders_idemp"),
        CheckConstraint(
            "fulfillment_mode IN ('PICKUP_IN_STOCK', 'TRANSFER_PICKUP', 'PREORDER_PICKUP', 'DELIVERY')",
            name="ck_com_orders_fmode",
        ),
        CheckConstraint(
            "order_status IN ('DRAFT_PREORDER', 'AWAITING_CUSTOMER_ACCEPT', 'AWAITING_PAYMENT', 'CONFIRMED', 'COMPLETED', 'CANCELLED', 'EXPIRED', 'EXCEPTION_REVIEW')",
            name="ck_com_orders_ostatus",
        ),
        CheckConstraint(
            "payment_status IN ('NOT_PAYABLE_YET', 'UNPAID', 'PENDING', 'PAID', 'FAILED', 'EXPIRED', 'REFUND_PENDING', 'PARTIALLY_REFUNDED', 'REFUNDED', 'OVERPAID_REVIEW')",
            name="ck_com_orders_pstatus",
        ),
        CheckConstraint(
            "fulfillment_status IN ('AWAITING_CONFIRMATION', 'WAITING_STOCK_TRANSFER', 'WAITING_PREORDER_SUPPLY', 'PREPARING', 'READY_FOR_PICKUP', 'PICKUP_OVERDUE', 'PICKED_UP', 'PACKED_READY_TO_SHIP', 'HANDED_TO_CARRIER', 'DELIVERED', 'DELIVERY_FAILED', 'RETURN_REQUESTED', 'RETURNED', 'CANCELLED')",
            name="ck_com_orders_fstatus",
        ),
        CheckConstraint("environment_mode IN ('SANDBOX_TEST', 'LIVE_PRODUCTION')", name="ck_com_orders_env"),
        CheckConstraint("total_payable_vnd >= 0 AND paid_amount_vnd >= 0 AND refunded_amount_vnd >= 0", name="ck_com_orders_amounts"),
        CheckConstraint("refunded_amount_vnd <= paid_amount_vnd", name="ck_com_orders_refund_cap"),
        Index("ix_com_orders_loc_created", "fulfilling_location_id", "created_at"),
        Index("ix_com_orders_cust_created", "customer_account_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    order_code: Mapped[str] = mapped_column(String(32), nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"), index=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    data_classification: Mapped[str] = mapped_column(String(32), nullable=False, default="DEMO_SYNTHETIC_DATA")
    environment_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="SANDBOX_TEST")
    channel: Mapped[str] = mapped_column(String(32), nullable=False, default="ONLINE_STOREFRONT")
    customer_account_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("storefront_customer_accounts.id", ondelete="RESTRICT"), nullable=False
    )
    customer_profile_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("customer_profiles.id", ondelete="SET NULL")
    )
    fulfilling_location_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=False
    )
    source_location_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("org_locations.id", ondelete="RESTRICT")
    )
    linked_transfer_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("stock_transfers.id", ondelete="SET NULL")
    )
    synced_sales_order_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("sales_orders.id", ondelete="SET NULL")
    )
    fulfillment_mode: Mapped[str] = mapped_column(String(24), nullable=False)
    selected_payment_method: Mapped[str] = mapped_column(String(32), nullable=False, default="BANK_TRANSFER_MANUAL")
    order_status: Mapped[str] = mapped_column(String(28), nullable=False)
    payment_status: Mapped[str] = mapped_column(String(24), nullable=False)
    fulfillment_status: Mapped[str] = mapped_column(String(28), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="VND")
    subtotal_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    discount_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False, default=Decimal("0"))
    shipping_fee_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False, default=Decimal("0"))
    tax_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False, default=Decimal("0"))
    total_payable_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    paid_amount_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False, default=Decimal("0"))
    settled_amount_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False, default=Decimal("0"))
    gateway_fee_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False, default=Decimal("0"))
    refunded_amount_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False, default=Decimal("0"))
    coupon_code: Mapped[str | None] = mapped_column(String(64))
    campaign_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("marketing_campaigns.id", ondelete="SET NULL"))
    shipping_snapshot_json: Mapped[str | None] = mapped_column(Text)
    customer_note: Mapped[str | None] = mapped_column(String(500))
    carrier_name: Mapped[str | None] = mapped_column(String(80))
    tracking_code: Mapped[str | None] = mapped_column(String(80))
    delivery_attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_delivery_failure_reason: Mapped[str | None] = mapped_column(String(255))
    invoice_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    invoice_status: Mapped[str] = mapped_column(String(40), nullable=False, default="NONE")
    invoice_info_json: Mapped[str | None] = mapped_column(Text)
    stock_deducted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    promised_ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reservation_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pickup_ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pickup_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(String(255))
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommerceOrderItem(Base):
    """Immutable price/tax/discount snapshot per online order line."""

    __tablename__ = "commerce_order_items"
    __table_args__ = (
        CheckConstraint("quantity >= 1", name="ck_com_oi_qty"),
        CheckConstraint("base_quantity >= 1", name="ck_com_oi_base_qty"),
        CheckConstraint("line_net_vnd >= 0 AND line_discount_vnd >= 0", name="ck_com_oi_amounts"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("commerce_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    variant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("product_variants.id", ondelete="SET NULL"))
    sku_snapshot: Mapped[str] = mapped_column(String(128), nullable=False)
    product_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    category_snapshot: Mapped[str | None] = mapped_column(String(128))
    unit_label_snapshot: Mapped[str | None] = mapped_column(String(32))
    unit_conversion_factor: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False, default=Decimal("1.0000"))
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    base_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    line_subtotal_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    line_discount_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False, default=Decimal("0"))
    line_tax_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False, default=Decimal("0"))
    line_net_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    returned_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class CommerceStockReservation(Base):
    """Timed checkout inventory hold coupled cleanly to StockBalance.reserved_quantity."""

    __tablename__ = "commerce_stock_reservations"
    __table_args__ = (
        CheckConstraint("quantity >= 1", name="ck_com_resv_qty"),
        CheckConstraint("status IN ('ACTIVE', 'COMMITTED', 'RELEASED', 'EXPIRED')", name="ck_com_resv_status"),
        Index("ix_com_resv_active_expiry", "status", "expires_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"))
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    order_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("commerce_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    order_item_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("commerce_order_items.id", ondelete="CASCADE"), nullable=False)
    location_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=False)
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ACTIVE")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    release_reason: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommerceOrderEvent(Base):
    """Immutable audit timeline for every order, payment, and fulfillment state transition."""

    __tablename__ = "commerce_order_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("commerce_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_type: Mapped[str] = mapped_column(String(20), nullable=False)  # CUSTOMER | STAFF | PROVIDER | SYSTEM
    actor_ref_id: Mapped[str | None] = mapped_column(String(64))
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    summary_vi: Mapped[str] = mapped_column(String(300), nullable=False)
    details_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommerceOrderScheduleHistory(Base):
    """Schedule proposals/delays requiring explicit customer acceptance for Transfer/Preorder/Overdue."""

    __tablename__ = "commerce_order_schedule_histories"
    __table_args__ = (
        CheckConstraint("customer_decision IN ('PENDING', 'ACCEPTED', 'CANCEL_REQUESTED')", name="ck_com_sched_decision"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    order_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("commerce_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    proposed_ready_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason_vi: Mapped[str] = mapped_column(String(255), nullable=False)
    customer_decision: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING")
    created_by_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommercePickupToken(Base):
    """One-time pickup verification code stored encrypted for owning customer + HMAC hash for brute-force-safe verify."""

    __tablename__ = "commerce_pickup_tokens"
    __table_args__ = (
        UniqueConstraint("order_id", name="uq_com_pickup_order"),
        CheckConstraint("status IN ('ACTIVE', 'CONSUMED', 'LOCKED', 'EXPIRED', 'REVOKED')", name="ck_com_pickup_status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    order_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("commerce_orders.id", ondelete="CASCADE"), nullable=False)
    code_hmac_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    code_ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ACTIVE")
    failed_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consumed_by_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommercePaymentAttempt(Base):
    """Individual VNPAY payment attempt — multiple attempts never double-book order or revenue."""

    __tablename__ = "commerce_payment_attempts"
    __table_args__ = (
        UniqueConstraint("vnp_txn_ref", name="uq_com_pay_txn_ref"),
        CheckConstraint("environment_mode IN ('SANDBOX_TEST', 'LIVE_PRODUCTION')", name="ck_com_pay_env"),
        CheckConstraint(
            "status IN ('PENDING', 'PAID', 'FAILED', 'EXPIRED', 'SUSPECTED_FRAUD', 'DUPLICATE_PAID_EXCEPTION', 'LATE_PAID_EXCEPTION')",
            name="ck_com_pay_status",
        ),
        CheckConstraint("amount_vnd > 0 AND vnp_amount_x100 = amount_vnd * 100", name="ck_com_pay_amount_x100"),
        Index("uq_com_pay_vnp_txno", "vnp_tmn_code", "vnp_transaction_no", unique=True,
              postgresql_where=text("vnp_transaction_no IS NOT NULL")),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"))
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    order_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("commerce_orders.id", ondelete="RESTRICT"), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(24), nullable=False, default="VNPAY")
    environment_mode: Mapped[str] = mapped_column(String(20), nullable=False)
    vnp_tmn_code: Mapped[str] = mapped_column(String(16), nullable=False)
    vnp_txn_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    vnp_create_date: Mapped[str] = mapped_column(String(14), nullable=False)
    vnp_expire_date: Mapped[str] = mapped_column(String(14), nullable=False)
    amount_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    vnp_amount_x100: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="VND")
    bank_code: Mapped[str | None] = mapped_column(String(24))
    card_type: Mapped[str | None] = mapped_column(String(24))
    vnp_transaction_no: Mapped[str | None] = mapped_column(String(24))
    vnp_response_code: Mapped[str | None] = mapped_column(String(4))
    vnp_transaction_status: Mapped[str | None] = mapped_column(String(4))
    vnp_pay_date: Mapped[str | None] = mapped_column(String(14))
    status: Mapped[str] = mapped_column(String(28), nullable=False, default="PENDING")
    settlement_status: Mapped[str] = mapped_column(String(20), nullable=False, default="UNSETTLED")
    gateway_fee_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False, default=Decimal("0"))
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_query_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommercePaymentWebhookLog(Base):
    """Sanitized IPN/QueryDr audit record — never stores hash secret or raw signature."""

    __tablename__ = "commerce_payment_webhook_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(String(24), nullable=False, default="VNPAY")
    environment_mode: Mapped[str] = mapped_column(String(20), nullable=False)
    vnp_txn_ref: Mapped[str | None] = mapped_column(String(64), index=True)
    vnp_transaction_no: Mapped[str | None] = mapped_column(String(24))
    vnp_response_code: Mapped[str | None] = mapped_column(String(4))
    vnp_transaction_status: Mapped[str | None] = mapped_column(String(4))
    signature_valid: Mapped[bool] = mapped_column(Boolean, nullable=False)
    ack_rsp_code: Mapped[str] = mapped_column(String(4), nullable=False)
    outcome_note: Mapped[str] = mapped_column(String(120), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommerceReconciliationException(Base):
    """Queue for late payments, duplicate paid attempts, amount mismatches, suspected fraud, or refunds needing review."""

    __tablename__ = "commerce_reconciliation_exceptions"
    __table_args__ = (
        CheckConstraint("status IN ('OPEN', 'IN_REVIEW', 'RESOLVED')", name="ck_com_recon_status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"))
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    order_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("commerce_orders.id", ondelete="SET NULL"))
    payment_attempt_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("commerce_payment_attempts.id", ondelete="SET NULL")
    )
    exception_type: Mapped[str] = mapped_column(String(40), nullable=False)
    amount_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False, default=Decimal("0"))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="OPEN")
    summary_vi: Mapped[str] = mapped_column(String(300), nullable=False)
    resolution_note: Mapped[str | None] = mapped_column(String(500))
    resolved_by_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommerceReturnRequest(Base):
    """Line-level return/cancel request separating QC/restock from financial refund."""

    __tablename__ = "commerce_return_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('REQUESTED', 'APPROVED_AWAITING_RETURN', 'QC_COMPLETED', 'REJECTED', 'CANCELLED', 'CLOSED')",
            name="ck_com_ret_status",
        ),
        CheckConstraint("request_type IN ('CANCEL_BEFORE_SHIP', 'RETURN_AFTER_DELIVERY', 'PICKUP_NO_SHOW', 'DELIVERY_FAILED_RETURN')", name="ck_com_ret_type"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"))
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    order_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("commerce_orders.id", ondelete="RESTRICT"), nullable=False, index=True)
    customer_account_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("storefront_customer_accounts.id", ondelete="RESTRICT"), nullable=False
    )
    location_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=False)
    request_type: Mapped[str] = mapped_column(String(32), nullable=False)
    reason_vi: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(28), nullable=False, default="REQUESTED")
    approved_refund_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False, default=Decimal("0"))
    staff_note: Mapped[str | None] = mapped_column(String(500))
    reviewed_by_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommerceReturnLine(Base):
    __tablename__ = "commerce_return_lines"
    __table_args__ = (
        CheckConstraint("quantity >= 1", name="ck_com_retl_qty"),
        CheckConstraint("qc_disposition IN ('PENDING_QC', 'RESTOCK_SELLABLE', 'QUARANTINE_DAMAGED', 'NO_PHYSICAL_RETURN')", name="ck_com_retl_qc"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    return_request_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("commerce_return_requests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_item_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("commerce_order_items.id", ondelete="RESTRICT"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    refundable_amount_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    qc_disposition: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING_QC")
    restocked_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class CommerceRefund(Base):
    """Separate financial refund execution record with step-up audit and VNPAY idempotency."""

    __tablename__ = "commerce_refunds"
    __table_args__ = (
        UniqueConstraint("source_namespace", "idempotency_key", name="uq_com_refund_idemp"),
        UniqueConstraint("vnp_request_id", name="uq_com_refund_req_id"),
        CheckConstraint("refund_type IN ('FULL', 'PARTIAL')", name="ck_com_refund_type"),
        CheckConstraint("refund_channel IN ('VNPAY', 'BANK_TRANSFER_MANUAL')", name="ck_com_refund_channel"),
        CheckConstraint("amount_vnd > 0", name="ck_com_refund_amount"),
        CheckConstraint(
            "status IN ('APPROVED_PENDING_PROVIDER', 'APPROVED_PENDING_MANUAL_PAYOUT', 'PROVIDER_PROCESSING', 'REFUNDED', 'REJECTED_BY_PROVIDER', 'FAILED')",
            name="ck_com_refund_status",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"))
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    order_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("commerce_orders.id", ondelete="RESTRICT"), nullable=False, index=True)
    payment_attempt_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("commerce_payment_attempts.id", ondelete="RESTRICT")
    )
    return_request_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("commerce_return_requests.id", ondelete="SET NULL")
    )
    refund_type: Mapped[str] = mapped_column(String(12), nullable=False)
    refund_channel: Mapped[str] = mapped_column(String(32), nullable=False, default="VNPAY")
    amount_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    reason_vi: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    vnp_request_id: Mapped[str] = mapped_column(String(32), nullable=False)
    vnp_transaction_no: Mapped[str | None] = mapped_column(String(24))
    vnp_response_code: Mapped[str | None] = mapped_column(String(4))
    vnp_transaction_status: Mapped[str | None] = mapped_column(String(4))
    payout_reference: Mapped[str | None] = mapped_column(String(120))
    payout_confirmed_by_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"))
    requested_by_user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="RESTRICT"), nullable=False)
    approved_by_user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="RESTRICT"), nullable=False)
    step_up_verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommerceOutboxEvent(Base):
    """Durable transactional outbox synced by CommerceOutboxWorker using SKIP LOCKED + lease fencing."""

    __tablename__ = "commerce_outbox_events"
    __table_args__ = (
        UniqueConstraint("dedup_key", name="uq_com_outbox_dedup"),
        CheckConstraint("status IN ('PENDING', 'PROCESSING', 'DONE', 'FAILED_RETRY', 'DEAD_LETTER')", name="ck_com_outbox_status"),
        Index("ix_com_outbox_poll", "status", "next_retry_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    aggregate_type: Mapped[str] = mapped_column(String(32), nullable=False)
    aggregate_id: Mapped[str] = mapped_column(String(64), nullable=False)
    dedup_key: Mapped[str] = mapped_column(String(128), nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    lease_token: Mapped[str | None] = mapped_column(String(40))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_retry_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_error: Mapped[str | None] = mapped_column(String(500))
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommerceReview(Base):
    """Verified post-purchase review tied to a completed CommerceOrderItem."""

    __tablename__ = "commerce_reviews"
    __table_args__ = (
        UniqueConstraint("order_item_id", name="uq_com_review_order_item"),
        CheckConstraint("rating >= 1 AND rating <= 5", name="ck_com_review_rating"),
        CheckConstraint("moderation_status IN ('PUBLISHED', 'HIDDEN_SPAM', 'FLAGGED')", name="ck_com_review_mod"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"))
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True)
    order_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("commerce_orders.id", ondelete="RESTRICT"), nullable=False)
    order_item_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("commerce_order_items.id", ondelete="RESTRICT"), nullable=False)
    customer_account_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("storefront_customer_accounts.id", ondelete="RESTRICT"), nullable=False
    )
    author_display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    comment_text: Mapped[str] = mapped_column(String(1200), nullable=False)
    moderation_status: Mapped[str] = mapped_column(String(20), nullable=False, default="PUBLISHED")
    moderation_reason: Mapped[str | None] = mapped_column(String(255))
    moderated_by_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"))
    store_reply_text: Mapped[str | None] = mapped_column(String(800))
    store_replied_by_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"))
    store_replied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommerceFunnelEvent(Base):
    """Deduplicated, bot-filtered conversion funnel event for online channel analytics."""

    __tablename__ = "commerce_funnel_events"
    __table_args__ = (
        UniqueConstraint("event_dedup_key", name="uq_com_funnel_dedup"),
        CheckConstraint(
            "event_type IN ('PRODUCT_VIEW', 'ADD_TO_CART', 'CHECKOUT_START', 'PAYMENT_PAID', 'ORDER_COMPLETED')",
            name="ck_com_funnel_type",
        ),
        Index("ix_com_funnel_ns_date", "source_namespace", "event_date"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    event_date: Mapped[date] = mapped_column(Date, nullable=False)
    event_type: Mapped[str] = mapped_column(String(24), nullable=False)
    event_dedup_key: Mapped[str] = mapped_column(String(96), nullable=False)
    session_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    product_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("products.id", ondelete="SET NULL"))
    location_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("org_locations.id", ondelete="SET NULL"))
    is_bot_filtered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommerceBankTransferRequest(Base):
    """Manual bank transfer instruction snapshot & staff statement-verification record."""

    __tablename__ = "commerce_bank_transfer_requests"
    __table_args__ = (
        UniqueConstraint("source_namespace", "transfer_reference", name="uq_com_btr_ns_ref"),
        CheckConstraint(
            "payment_method IN ('BANK_TRANSFER_MANUAL')",
            name="ck_com_btr_method",
        ),
        CheckConstraint(
            "status IN ('AWAITING_TRANSFER', 'CUSTOMER_REPORTED', 'VERIFIED_PAID', 'RECONCILIATION_REQUIRED', 'REJECTED', 'EXPIRED', 'CANCELLED')",
            name="ck_com_btr_status",
        ),
        CheckConstraint(
            "expected_amount_vnd > 0 AND (received_amount_vnd IS NULL OR received_amount_vnd >= 0)",
            name="ck_com_btr_amounts",
        ),
        Index(
            "uq_com_btr_ns_bank_tx_ref",
            "source_namespace",
            text("lower(btrim(bank_transaction_ref))"),
            unique=True,
            postgresql_where=text("bank_transaction_ref IS NOT NULL AND btrim(bank_transaction_ref) <> ''"),
        ),
        Index("ix_com_btr_ns_status_created", "source_namespace", "status", "created_at"),
        Index("ix_com_btr_order", "order_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"))
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    order_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("commerce_orders.id", ondelete="RESTRICT"), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(32), nullable=False, default="BANK_TRANSFER_MANUAL")
    bank_bin: Mapped[str] = mapped_column(String(16), nullable=False)
    bank_short_name: Mapped[str] = mapped_column(String(24), nullable=False)
    bank_name: Mapped[str] = mapped_column(String(120), nullable=False)
    account_number: Mapped[str] = mapped_column(String(48), nullable=False)
    account_name: Mapped[str] = mapped_column(String(120), nullable=False)
    qr_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    qr_is_static: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    expected_amount_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    received_amount_vnd: Mapped[Decimal | None] = mapped_column(Numeric(18, 0))
    transfer_reference: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="AWAITING_TRANSFER")
    bank_transaction_ref: Mapped[str | None] = mapped_column(String(120))
    bank_statement_note: Mapped[str | None] = mapped_column(String(500))
    transfer_occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    customer_reported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    customer_report_note: Mapped[str | None] = mapped_column(String(300))
    verified_by_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
