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
        CheckConstraint(
            "geo_verification_status IN ('UNVERIFIED', 'VERIFIED', 'GPS_PINNED', 'PIN_ADJUSTED', 'VERIFIED_VIETMAP', 'GPS_REVERSE_VIETMAP', 'PIN_ADJUSTED_VIETMAP')",
            name="ck_sf_cust_addr_geo_status",
        ),
        CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR (latitude IS NOT NULL AND longitude IS NOT NULL AND latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180)",
            name="ck_sf_cust_addr_coords_valid",
        ),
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
    normalized_address: Mapped[str | None] = mapped_column(String(320))
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    vietmap_ref_id: Mapped[str | None] = mapped_column(String(255))
    geo_verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="UNVERIFIED", server_default=text("'UNVERIFIED'")
    )
    geo_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    address_detail_note: Mapped[str | None] = mapped_column(String(255))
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
        CheckConstraint("min_order_qty >= 1 AND min_order_qty <= 1000", name="ck_com_prod_min_qty"),
        CheckConstraint("max_order_qty >= min_order_qty AND max_order_qty <= 1000", name="ck_com_prod_max_qty"),
        CheckConstraint("qty_step >= 1 AND qty_step <= 100", name="ck_com_prod_qty_step"),
        Index(
            "ix_com_prod_profile_ns_pub_feat",
            "source_namespace",
            "is_published_online",
            "is_featured",
            "display_order",
        ),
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
    min_order_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    max_order_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    qty_step: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    search_keywords_normalized: Mapped[str | None] = mapped_column(String(320))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_by_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommerceProductMedia(Base):
    """Validated product images stored strictly outside public web directory."""

    __tablename__ = "commerce_product_media"
    __table_args__ = (
        Index("ix_com_media_product_sort", "product_id", "sort_order"),
        Index("ix_com_media_ns_sha256", "source_namespace", "sha256_hex"),
        CheckConstraint(
            "source_type IN ('PROJECT_ASSET', 'MANUFACTURER_OFFICIAL', 'LICENSED_STOCK', 'AI_GENERATED_STUDIO', 'UPLOAD_STAFF')",
            name="ck_com_media_source_type",
        ),
        CheckConstraint(
            "match_level IN ('EXACT_BRANDED_SKU', 'GENERIC_UNBRANDED_SKU_EXACT_PACK', 'CATEGORY_ILLUSTRATION', 'STAFF_UPLOADED', 'UNVERIFIED')",
            name="ck_com_media_match_level",
        ),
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
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="UPLOAD_STAFF")
    source_ref: Mapped[str | None] = mapped_column(String(500))
    license_note: Mapped[str | None] = mapped_column(String(255))
    match_level: Mapped[str] = mapped_column(String(40), nullable=False, default="UNVERIFIED")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_by_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"))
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
        CheckConstraint(
            "service_radius_km IS NULL OR (service_radius_km > 0 AND service_radius_km <= 200)",
            name="ck_com_store_service_radius",
        ),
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
    service_radius_km: Mapped[Decimal | None] = mapped_column(
        Numeric(6, 2), default=Decimal("25.00"), server_default=text("25.00")
    )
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
    added_unit_price_vnd: Mapped[Decimal | None] = mapped_column(Numeric(18, 0))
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
            "order_status IN ('DRAFT_PREORDER', 'AWAITING_CUSTOMER_ACCEPT', 'AWAITING_PAYMENT', 'PAYMENT_PENDING', 'PAID', 'CONFIRMED', 'COMPLETED', 'CANCELLED', 'EXPIRED', 'OUT_OF_STOCK', 'EXCEPTION_REVIEW')",
            name="ck_com_orders_ostatus",
        ),
        CheckConstraint(
            "payment_status IN ('NOT_PAYABLE_YET', 'UNPAID', 'PENDING', 'PAID', 'FAILED', 'EXPIRED', 'REFUND_PENDING', 'PARTIALLY_REFUNDED', 'REFUNDED', 'OVERPAID_REVIEW', 'RECONCILIATION_REQUIRED', 'LATE_PAYMENT_EXCEPTION')",
            name="ck_com_orders_pstatus",
        ),
        CheckConstraint(
            "fulfillment_status IN ('AWAITING_CONFIRMATION', 'WAITING_STOCK_TRANSFER', 'WAITING_PREORDER_SUPPLY', 'PREPARING', 'READY_FOR_PICKUP', 'PICKUP_OVERDUE', 'PICKED_UP', 'PACKED_READY_TO_SHIP', 'HANDED_TO_CARRIER', 'DELIVERED', 'DELIVERY_FAILED', 'RETURN_REQUESTED', 'RETURNED', 'CANCELLED')",
            name="ck_com_orders_fstatus",
        ),
        CheckConstraint("environment_mode IN ('SANDBOX_TEST', 'LIVE_PRODUCTION')", name="ck_com_orders_env"),
        CheckConstraint("total_payable_vnd >= 0 AND paid_amount_vnd >= 0 AND refunded_amount_vnd >= 0", name="ck_com_orders_amounts"),
        CheckConstraint("refunded_amount_vnd <= paid_amount_vnd", name="ck_com_orders_refund_cap"),
        CheckConstraint("loyalty_points_redeemed >= 0 AND loyalty_discount_vnd >= 0", name="ck_com_orders_loyalty_nonneg"),
        Index("ix_com_orders_loc_created", "fulfilling_location_id", "created_at"),
        Index("ix_com_orders_cust_created", "customer_account_id", "created_at"),
        Index("ix_com_orders_ns_status_exp", "source_namespace", "order_status", "reservation_expires_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    order_code: Mapped[str] = mapped_column(String(32), nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"), index=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    data_classification: Mapped[str] = mapped_column(String(32), nullable=False, default="DEMO_SYNTHETIC_DATA")
    environment_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="SANDBOX_TEST")
    channel: Mapped[str] = mapped_column(String(32), nullable=False, default="ONLINE_STOREFRONT")
    checkout_source: Mapped[str] = mapped_column(String(16), nullable=False, default="CART")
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
    payment_status: Mapped[str] = mapped_column(String(28), nullable=False)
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
    delivery_slot_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    delivery_slot_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    delivery_slot_label_vi: Mapped[str | None] = mapped_column(String(120), nullable=True)
    loyalty_points_redeemed: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    loyalty_discount_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0), nullable=False, default=Decimal("0"), server_default=text("0")
    )
    shipping_quote_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    shipping_policy_version: Mapped[int | None] = mapped_column(Integer)
    shipping_distance_basis: Mapped[str | None] = mapped_column(String(32))
    shipping_distance_m: Mapped[int | None] = mapped_column(Integer)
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
    original_unit_price_vnd: Mapped[Decimal | None] = mapped_column(Numeric(18, 0), nullable=True)
    promo_discount_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0"))
    promo_discount_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False, default=Decimal("0"))
    applied_campaign_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("marketing_campaigns.id", ondelete="SET NULL"), nullable=True
    )
    applied_campaign_code_snapshot: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # What was sold and where the price came from (NULL on orders placed before migration 20261230_0063).
    variant_sku_snapshot: Mapped[str | None] = mapped_column(String(128), nullable=True)
    variant_name_snapshot: Mapped[str | None] = mapped_column(String(255), nullable=True)
    pack_spec_snapshot: Mapped[str | None] = mapped_column(String(120), nullable=True)
    base_unit_snapshot: Mapped[str | None] = mapped_column(String(32), nullable=True)
    price_source_snapshot: Mapped[str | None] = mapped_column(String(32), nullable=True)
    applied_price_list_name_snapshot: Mapped[str | None] = mapped_column(String(160), nullable=True)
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
        CheckConstraint(
            "status IN ('ACTIVE', 'COMMITTED', 'RELEASED', 'EXPIRED', 'CANCELLED', 'EXCEPTION_REVIEW')",
            name="ck_com_resv_status",
        ),
        Index("ix_com_resv_active_expiry", "status", "expires_at"),
        Index(
            "uq_com_resv_active_order_item",
            "order_id",
            "order_item_id",
            "location_id",
            unique=True,
            postgresql_where=text("status = 'ACTIVE'"),
        ),
        Index(
            "uq_com_resv_ns_idemp",
            "source_namespace",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        Index(
            "ix_com_resv_ns_loc_prod_status",
            "source_namespace",
            "location_id",
            "product_id",
            "status",
            "expires_at",
        ),
        Index("ix_com_resv_tenant_status_exp", "tenant_id", "status", "expires_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"))
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    order_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("commerce_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    order_item_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("commerce_order_items.id", ondelete="CASCADE"), nullable=False)
    location_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=False)
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    variant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("product_variants.id", ondelete="SET NULL"))
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(28), nullable=False, default="ACTIVE")
    idempotency_key: Mapped[str | None] = mapped_column(String(80))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    release_reason: Mapped[str | None] = mapped_column(String(64))
    # The document that brought the held goods, when one did (goods receipt, transfer receipt).
    supply_doc_type: Mapped[str | None] = mapped_column(String(32))
    supply_doc_code: Mapped[str | None] = mapped_column(String(48))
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
        CheckConstraint(
            "customer_decision IN ('PENDING', 'ACCEPTED', 'CANCEL_REQUESTED', 'DECLINED', 'SUPERSEDED', 'EXPIRED')",
            name="ck_com_sched_decision",
        ),
        Index("uq_com_sched_order_version", "order_id", "version_no", unique=True),
        # Only one proposal of an order can be answered at a time.
        Index("uq_com_sched_one_open", "order_id", unique=True, postgresql_where=text("customer_decision = 'PENDING'")),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    order_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("commerce_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    proposed_ready_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    respond_by: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The store the goods would come from (transfer pickup only).
    source_location_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("org_locations.id", ondelete="RESTRICT"))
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
        Index(
            "uq_com_pay_order_idemp",
            "order_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        Index(
            "uq_com_pay_single_pending_order",
            "order_id",
            unique=True,
            postgresql_where=text("status = 'PENDING'"),
        ),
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
    idempotency_key: Mapped[str | None] = mapped_column(String(64))
    payment_url: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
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
        Index(
            "uq_com_ret_open_cancel_order",
            "order_id",
            unique=True,
            postgresql_where=text(
                "request_type = 'CANCEL_BEFORE_SHIP' AND status IN ('REQUESTED', 'APPROVED_AWAITING_RETURN')"
            ),
        ),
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
        CheckConstraint("qc_disposition IN ('PENDING_QC', 'RESTOCK_SELLABLE', 'QUARANTINE_DAMAGED', 'NO_PHYSICAL_RETURN', 'REJECTED')", name="ck_com_retl_qc"),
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
            "status IN ('APPROVED_PENDING_PROVIDER', 'APPROVED_PENDING_MANUAL_PAYOUT', 'PROVIDER_UNKNOWN', "
            "'PROVIDER_PROCESSING', 'REFUNDED', 'REJECTED_BY_PROVIDER', 'FAILED')",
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
    # When the request left for the gateway. Empty means it never did, so sending it is still safe.
    provider_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    provider_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status_note_vi: Mapped[str | None] = mapped_column(String(300))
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


class CommerceOrderServiceReview(Base):
    """Post-delivery service quality review attached 1:1 to a completed CommerceOrder."""

    __tablename__ = "commerce_order_service_reviews"
    __table_args__ = (
        UniqueConstraint("order_id", name="uq_com_order_service_review"),
        CheckConstraint(
            "overall_service_rating >= 1 AND overall_service_rating <= 5",
            name="ck_com_osrv_overall_rating",
        ),
        CheckConstraint(
            "packaging_rating >= 1 AND packaging_rating <= 5",
            name="ck_com_osrv_packaging_rating",
        ),
        CheckConstraint(
            "delivery_speed_rating >= 1 AND delivery_speed_rating <= 5",
            name="ck_com_osrv_delivery_rating",
        ),
        Index("ix_com_order_srv_rev_ns_loc_created", "source_namespace", "location_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    order_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("commerce_orders.id", ondelete="CASCADE"), nullable=False
    )
    customer_account_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("storefront_customer_accounts.id", ondelete="CASCADE"), nullable=False
    )
    location_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=False
    )
    overall_service_rating: Mapped[int] = mapped_column(Integer, nullable=False)
    packaging_rating: Mapped[int] = mapped_column(Integer, nullable=False)
    delivery_speed_rating: Mapped[int] = mapped_column(Integer, nullable=False)
    quick_tags_json: Mapped[str | None] = mapped_column(Text)
    comment_text: Mapped[str | None] = mapped_column(String(1200))
    store_reply_text: Mapped[str | None] = mapped_column(String(800))
    store_replied_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL")
    )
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


class CommerceShippingPolicy(Base):
    """Versioned distance-based delivery pricing policy (historical orders stay pinned to their snapshot)."""

    __tablename__ = "commerce_shipping_policies"
    __table_args__ = (
        UniqueConstraint("source_namespace", "version_number", name="uq_com_ship_pol_ns_ver"),
        Index(
            "uq_com_ship_pol_single_active",
            "source_namespace",
            unique=True,
            postgresql_where=text("is_active IS TRUE"),
        ),
        CheckConstraint("distance_basis IN ('HAVERSINE_GEODESIC')", name="ck_com_ship_pol_basis"),
        CheckConstraint("rounding_mode IN ('CEIL')", name="ck_com_ship_pol_round"),
        CheckConstraint(
            "free_radius_m >= 0 AND step_distance_m >= 100 AND fee_per_step_vnd >= 0 "
            "AND max_delivery_distance_m >= free_radius_m AND pickup_fee_vnd >= 0 "
            "AND quote_ttl_seconds BETWEEN 60 AND 86400",
            name="ck_com_ship_pol_bounds",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"))
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    policy_name: Mapped[str] = mapped_column(String(160), nullable=False)
    distance_basis: Mapped[str] = mapped_column(
        String(32), nullable=False, default="HAVERSINE_GEODESIC", server_default=text("'HAVERSINE_GEODESIC'")
    )
    free_radius_m: Mapped[int] = mapped_column(Integer, nullable=False, default=3000, server_default=text("3000"))
    step_distance_m: Mapped[int] = mapped_column(Integer, nullable=False, default=1000, server_default=text("1000"))
    fee_per_step_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0), nullable=False, default=Decimal("5000"), server_default=text("5000")
    )
    rounding_mode: Mapped[str] = mapped_column(
        String(16), nullable=False, default="CEIL", server_default=text("'CEIL'")
    )
    max_delivery_distance_m: Mapped[int] = mapped_column(
        Integer, nullable=False, default=25000, server_default=text("25000")
    )
    pickup_fee_vnd: Mapped[Decimal] = mapped_column(
        Numeric(18, 0), nullable=False, default=Decimal("0"), server_default=text("0")
    )
    quote_ttl_seconds: Mapped[int] = mapped_column(
        Integer, nullable=False, default=900, server_default=text("900")
    )
    notes_vi: Mapped[str | None] = mapped_column(String(500))
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_by_user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommerceShippingQuote(Base):
    """Server-side timed shipping quote bound to customer, store, verified address, cart & policy version."""

    __tablename__ = "commerce_shipping_quotes"
    __table_args__ = (
        CheckConstraint(
            "fulfillment_mode IN ('PICKUP_IN_STOCK', 'TRANSFER_PICKUP', 'PREORDER_PICKUP', 'DELIVERY')",
            name="ck_com_sqt_fmode",
        ),
        CheckConstraint("status IN ('ACTIVE', 'CONSUMED', 'INVALIDATED', 'EXPIRED')", name="ck_com_sqt_status"),
        CheckConstraint(
            "distance_m >= 0 AND chargeable_extra_km >= 0 AND shipping_fee_vnd >= 0",
            name="ck_com_sqt_nonneg",
        ),
        Index("ix_com_sqt_cust_status_exp", "customer_account_id", "status", "expires_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"))
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    customer_account_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("storefront_customer_accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cart_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("commerce_carts.id", ondelete="SET NULL"))
    cart_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    location_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=False
    )
    address_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("storefront_customer_addresses.id", ondelete="SET NULL")
    )
    fulfillment_mode: Mapped[str] = mapped_column(String(24), nullable=False)
    policy_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("commerce_shipping_policies.id", ondelete="RESTRICT"), nullable=False
    )
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    distance_basis: Mapped[str] = mapped_column(String(32), nullable=False)
    store_lat: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    store_lng: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    dest_lat: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    dest_lng: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    dest_vietmap_ref_id: Mapped[str | None] = mapped_column(String(255))
    dest_normalized_address: Mapped[str | None] = mapped_column(String(320))
    distance_m: Mapped[int] = mapped_column(Integer, nullable=False)
    chargeable_extra_km: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    shipping_fee_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ACTIVE")
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_order_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("commerce_orders.id", ondelete="SET NULL", use_alter=True, name="fk_com_sqt_consumed_order"),
    )


class CommerceBankTransferEvent(Base):
    """Deduplicated incoming bank statement / webhook transaction record preventing duplicate pairing across orders."""

    __tablename__ = "commerce_bank_transfer_events"
    __table_args__ = (
        CheckConstraint("amount_vnd > 0", name="ck_com_bt_evt_amount_pos"),
        CheckConstraint(
            "outcome_status IN ('VERIFIED_PAID', 'RECONCILIATION_REQUIRED', 'OVERPAID_REVIEW', "
            "'LATE_PAYMENT_EXCEPTION', 'REJECTED_INVALID_ACCOUNT')",
            name="ck_com_bt_evt_outcome",
        ),
        Index(
            "uq_com_bt_evt_ns_tx_ref",
            "source_namespace",
            text("lower(btrim(bank_transaction_ref))"),
            unique=True,
        ),
        Index("ix_com_bt_evt_ns_outcome", "source_namespace", "outcome_status", "received_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"))
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    bank_transaction_ref: Mapped[str] = mapped_column(String(120), nullable=False)
    bank_bin: Mapped[str] = mapped_column(String(16), nullable=False)
    recipient_account_number: Mapped[str] = mapped_column(String(48), nullable=False)
    amount_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="VND")
    transfer_memo: Mapped[str] = mapped_column(String(500), nullable=False)
    parsed_order_code: Mapped[str | None] = mapped_column(String(64))
    matched_order_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("commerce_orders.id", ondelete="SET NULL"))
    matched_btr_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("commerce_bank_transfer_requests.id", ondelete="SET NULL")
    )
    outcome_status: Mapped[str] = mapped_column(String(40), nullable=False)
    summary_vi: Mapped[str] = mapped_column(String(300), nullable=False)
    reconciliation_exception_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("commerce_reconciliation_exceptions.id", ondelete="SET NULL")
    )
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class StorefrontLoyaltyAccount(Base):
    """Per-customer member loyalty balance and tier (server-side authoritative)."""

    __tablename__ = "storefront_loyalty_accounts"
    __table_args__ = (
        UniqueConstraint("source_namespace", "customer_account_id", name="uq_sf_loyalty_acct_ns_cust"),
        CheckConstraint(
            "points_balance >= 0 AND lifetime_earned_points >= 0 AND lifetime_redeemed_points >= 0",
            name="ck_sf_loyalty_acct_nonneg",
        ),
        CheckConstraint(
            "tier_code IN ('MEMBER', 'SILVER', 'GOLD', 'DIAMOND')",
            name="ck_sf_loyalty_acct_tier",
        ),
        Index("ix_sf_loyalty_acct_ns_tier", "source_namespace", "tier_code"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"))
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    customer_account_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("storefront_customer_accounts.id", ondelete="CASCADE"), nullable=False
    )
    points_balance: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    lifetime_earned_points: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    lifetime_redeemed_points: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    tier_code: Mapped[str] = mapped_column(String(24), nullable=False, default="MEMBER", server_default=text("'MEMBER'"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class StorefrontLoyaltyLedger(Base):
    """Append-only idempotent points journal linked to commerce orders."""

    __tablename__ = "storefront_loyalty_ledger"
    __table_args__ = (
        UniqueConstraint("source_namespace", "idempotency_key", name="uq_sf_loyalty_ledger_ns_idemp"),
        CheckConstraint(
            "entry_type IN ('EARN_ORDER', 'REDEEM_CHECKOUT', 'REFUND_REDEEM_CANCEL', 'CLAWBACK_REFUND', 'ADMIN_ADJUST')",
            name="ck_sf_loyalty_ledger_type",
        ),
        CheckConstraint("points_delta <> 0", name="ck_sf_loyalty_ledger_delta_nonzero"),
        CheckConstraint("balance_after >= 0", name="ck_sf_loyalty_ledger_bal_nonneg"),
        Index("ix_sf_loyalty_ledger_acct_created", "account_id", "created_at"),
        Index("ix_sf_loyalty_ledger_order", "order_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    account_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("storefront_loyalty_accounts.id", ondelete="CASCADE"), nullable=False
    )
    tenant_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("tenants.id", ondelete="RESTRICT"))
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    customer_account_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("storefront_customer_accounts.id", ondelete="CASCADE"), nullable=False
    )
    order_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("commerce_orders.id", ondelete="SET NULL"), nullable=True
    )
    order_code_snapshot: Mapped[str | None] = mapped_column(String(32), nullable=True)
    entry_type: Mapped[str] = mapped_column(String(32), nullable=False)
    points_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)
    vnd_value: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False, default=Decimal("0"), server_default=text("0"))
    summary_vi: Mapped[str] = mapped_column(String(255), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(96), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommerceBackInStockAlert(Base):
    """Shopper back-in-stock demand alert per (product, branch), deduplicated while WAITING."""

    __tablename__ = "commerce_back_in_stock_alerts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('WAITING', 'NOTIFIED', 'CANCELLED')",
            name="ck_com_bis_status",
        ),
        Index(
            "uq_com_bis_waiting_cust",
            "source_namespace",
            "product_id",
            "location_id",
            "customer_account_id",
            unique=True,
            postgresql_where=text("status = 'WAITING' AND customer_account_id IS NOT NULL"),
        ),
        Index(
            "uq_com_bis_waiting_sess",
            "source_namespace",
            "product_id",
            "location_id",
            "session_hash",
            unique=True,
            postgresql_where=text("status = 'WAITING' AND customer_account_id IS NULL"),
        ),
        Index("ix_com_bis_ns_loc_status", "source_namespace", "location_id", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    location_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("org_locations.id", ondelete="CASCADE"), nullable=False)
    customer_account_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("storefront_customer_accounts.id", ondelete="CASCADE"), nullable=True
    )
    session_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="WAITING", server_default=text("'WAITING'"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CommerceSearchMissDaily(Base):
    """Anonymous daily count of zero-result Storefront searches (strictly zero PII / zero raw IP)."""

    __tablename__ = "commerce_search_miss_daily"
    __table_args__ = (
        CheckConstraint("miss_count >= 1", name="ck_com_search_miss_pos"),
        Index("ix_com_search_miss_ns_date", "source_namespace", "event_date", "miss_count"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    location_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("org_locations.id", ondelete="SET NULL"), nullable=True
    )
    query_normalized: Mapped[str] = mapped_column(String(120), nullable=False)
    sample_query_text: Mapped[str] = mapped_column(String(120), nullable=False)
    event_date: Mapped[date] = mapped_column(Date, nullable=False)
    miss_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default=text("1"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CommerceExpiryMarkdownOffer(Base):
    """Decision-approved FEFO near-expiry clearance markdown linking InventoryLot -> MarketingCampaign -> Storefront."""

    __tablename__ = "commerce_expiry_markdown_offers"
    __table_args__ = (
        CheckConstraint("discount_pct > 0 AND discount_pct <= 70", name="ck_com_exp_md_pct"),
        CheckConstraint(
            "remaining_qty_snapshot >= 0 AND original_price_vnd >= 0 AND markdown_price_vnd >= 0 AND estimated_salvage_vnd >= 0",
            name="ck_com_exp_md_nonneg",
        ),
        CheckConstraint(
            "status IN ('PROPOSED', 'APPROVED', 'ACTIVE', 'ENDED')",
            name="ck_com_exp_md_status",
        ),
        Index(
            "uq_com_exp_md_open_lot",
            "source_namespace",
            "lot_id",
            unique=True,
            postgresql_where=text("status IN ('PROPOSED', 'APPROVED', 'ACTIVE')"),
        ),
        Index(
            "ix_com_exp_md_ns_loc_status",
            "source_namespace",
            "location_id",
            "status",
            "expiry_date_snapshot",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    location_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("org_locations.id", ondelete="RESTRICT"), nullable=False)
    lot_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("inventory_lots.id", ondelete="CASCADE"), nullable=False)
    campaign_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("marketing_campaigns.id", ondelete="SET NULL"), nullable=True
    )
    lot_code_snapshot: Mapped[str] = mapped_column(String(64), nullable=False)
    expiry_date_snapshot: Mapped[date] = mapped_column(Date, nullable=False)
    remaining_qty_snapshot: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    discount_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    original_price_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False, default=Decimal("0"), server_default=text("0"))
    markdown_price_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False, default=Decimal("0"), server_default=text("0"))
    estimated_salvage_vnd: Mapped[Decimal] = mapped_column(Numeric(18, 0), nullable=False, default=Decimal("0"), server_default=text("0"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PROPOSED", server_default=text("'PROPOSED'"))
    proposed_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True
    )
    approved_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("auth_users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note_vi: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class StorefrontCustomerVoucher(Base):
    """Saved voucher wallet entry owned strictly by one StorefrontCustomerAccount for one MarketingCoupon."""

    __tablename__ = "storefront_customer_vouchers"
    __table_args__ = (
        UniqueConstraint("customer_account_id", "coupon_id", name="uq_sf_customer_voucher_once"),
        CheckConstraint(
            "status IN ('SAVED', 'REDEEMED', 'EXPIRED', 'REVOKED')",
            name="ck_sf_customer_vouchers_status",
        ),
        Index("ix_sf_cust_vouchers_account_status", "customer_account_id", "status"),
        Index("ix_sf_cust_vouchers_coupon_status", "coupon_id", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    customer_account_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("storefront_customer_accounts.id", ondelete="CASCADE"),
        nullable=False,
    )
    coupon_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("marketing_coupons.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="SAVED",
        server_default=text("'SAVED'"),
    )
    claimed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    redeemed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    redeemed_order_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("commerce_orders.id", ondelete="SET NULL"),
        nullable=True,
    )
