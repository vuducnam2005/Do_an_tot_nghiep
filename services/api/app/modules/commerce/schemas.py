"""Pydantic v2 request/response schemas for Storefront public API, customer auth, checkout, VNPAY & Website Admin."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,140}$")
_HHMM_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")

FulfillmentMode = Literal["PICKUP_IN_STOCK", "TRANSFER_PICKUP", "PREORDER_PICKUP", "DELIVERY"]
PaymentMethodCode = Literal["BANK_TRANSFER_MANUAL", "VNPAY", "SEPAY"]
BankTransferStatus = Literal[
    "AWAITING_TRANSFER",
    "CUSTOMER_REPORTED",
    "VERIFIED_PAID",
    "RECONCILIATION_REQUIRED",
    "REJECTED",
    "EXPIRED",
    "CANCELLED",
]
ContentType = Literal["HOMEPAGE_BLOCKS", "HERO_BANNERS", "POLICY_PAGE", "NAV_MENU", "BRANCH_LOCAL_NOTICE"]
FunnelEventType = Literal["PRODUCT_VIEW", "ADD_TO_CART", "CHECKOUT_START", "PAYMENT_PAID", "ORDER_COMPLETED"]


# --- Customer Auth & Account ---
class CustomerRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=5, max_length=180)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=24)

    @field_validator("email")
    @classmethod
    def _val_email(cls, v: str) -> str:
        s = v.strip().lower()
        if not _EMAIL_RE.fullmatch(s):
            raise ValueError("Địa chỉ email không hợp lệ.")
        return s

    @field_validator("password")
    @classmethod
    def _val_pw(cls, v: str) -> str:
        if not v.strip() or "\x00" in v:
            raise ValueError("Mật khẩu không hợp lệ.")
        return v


class CustomerLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=5, max_length=180)
    password: str = Field(min_length=1, max_length=128)


class CustomerChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class CustomerPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str
    email: str
    full_name: str
    phone: str | None = None
    status: str


class CustomerAuthResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    customer: CustomerPublic


class CustomerAddressInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(default="Nhà riêng", min_length=1, max_length=60)
    recipient_name: str = Field(min_length=2, max_length=120)
    recipient_phone: str = Field(min_length=8, max_length=24)
    city_name: str = Field(min_length=2, max_length=80)
    district_name: str = Field(min_length=1, max_length=80)
    ward_name: str | None = Field(default=None, max_length=80)
    street_address: str = Field(min_length=4, max_length=255)
    normalized_address: str | None = Field(default=None, max_length=320)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    vietmap_ref_id: str | None = Field(default=None, max_length=255)
    geo_verification_status: Literal[
        "UNVERIFIED",
        "VERIFIED",
        "GPS_PINNED",
        "PIN_ADJUSTED",
        "VERIFIED_VIETMAP",
        "GPS_REVERSE_VIETMAP",
        "PIN_ADJUSTED_VIETMAP",
    ] = "UNVERIFIED"
    address_detail_note: str | None = Field(default=None, max_length=255)
    delivery_note: str | None = Field(default=None, max_length=255)
    is_default: bool = False

    @model_validator(mode="after")
    def _val_coords_consistency(self) -> CustomerAddressInput:
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Cần cung cấp đầy đủ cả vĩ độ và kinh độ.")
        if self.geo_verification_status != "UNVERIFIED" and self.latitude is None:
            raise ValueError("Địa chỉ đã xác minh phải có tọa độ hợp lệ.")
        return self


class CustomerAddressItem(CustomerAddressInput):
    address_id: str
    geo_verified_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


# --- Public Storefront Catalog & Stores (strictly ZERO cost/margin/supplier fields) ---
class PublicMediaItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    media_id: str
    variant_id: str | None = None
    url: str
    thumbnail_url: str
    alt_text: str
    is_primary: bool
    sort_order: int


class PublicCategorySummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    count: int


class PublicSearchSuggestionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: str
    product_code: str | None = None
    sku: str
    slug: str
    product_name: str
    category: str | None = None
    brand_name: str | None = None
    pack_spec: str | None = None
    unit: str | None = None
    selling_price_vnd: int
    original_price_vnd: int | None = None
    promo_discount_pct: int | None = None
    active_promo_label: str | None = None
    thumbnail_url: str | None = None
    photo_status: Literal["OK", "MISSING", "WRONG_PACK"] = "MISSING"
    price_is_from: bool = False
    price_unit_label: str | None = None
    in_stock: bool = False
    sellable_qty: int = 0
    has_variants: bool = False
    allow_preorder: bool = False


class PublicSearchSuggestResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str
    normalized_query: str
    location_id: str | None = None
    suggestions: list[PublicSearchSuggestionItem]
    matched_categories: list[PublicCategorySummary] = Field(default_factory=list)


class PublicStoreItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location_id: str
    location_code: str
    location_name: str
    city_name: str | None = None
    district_name: str | None = None
    ward_name: str | None = None
    address_line: str | None = None
    normalized_address: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    geo_verification_status: str = "UNVERIFIED"
    contact_phone: str | None = None
    accepting_new_orders: bool
    pickup_enabled: bool
    delivery_enabled: bool
    open_time_hhmm: str
    close_time_hhmm: str
    order_cutoff_hhmm: str
    prep_time_minutes: int
    pickup_hold_hours: int
    service_radius_km: float = 25.0
    base_shipping_fee_vnd: int = 0
    free_shipping_threshold_vnd: int | None = None
    shipping_free_radius_m: int = 3000
    shipping_fee_per_km_vnd: int = 5000
    shipping_policy_summary_vi: str | None = None
    delivery_districts: list[str] = Field(default_factory=list)
    local_notice_text: str | None = None
    is_past_cutoff_today: bool = False


class PublicBranchAvailabilityItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location_id: str
    location_name: str
    accepting_new_orders: bool
    is_listed: bool
    sellable_quantity: int
    in_stock: bool
    can_transfer_from_other_branch: bool
    transfer_source_branch_name: str | None = None
    allow_preorder: bool
    prep_time_minutes: int
    max_qty_per_order: int
    fulfillment_options: list[FulfillmentMode]


class PublicProductCard(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: str  # public_id
    product_code: str | None = None
    sku: str
    slug: str
    product_name: str
    category: str | None = None
    brand_name: str | None = None
    pack_spec: str | None = None
    unit: str | None = None
    selling_price_vnd: int
    price_is_from: bool = False  # cheapest pack on sale; the buyer still has to choose one
    price_unit_label: str | None = None
    short_description: str | None = None
    is_featured: bool = False
    allow_preorder: bool = False
    min_order_qty: int = 1
    max_order_qty: int = 50
    qty_step: int = 1
    has_variants: bool = False
    primary_image_url: str | None = None
    photo_status: Literal["OK", "MISSING", "WRONG_PACK"] = "MISSING"
    avg_rating: float | None = None
    review_count: int = 0
    sold_count: int = 0
    in_stock_any_branch: bool = False
    total_sellable_qty: int = 0
    branch_sellable_qty: int | None = None
    branch_is_listed: bool = True
    original_price_vnd: int | None = None
    promo_discount_pct: int | None = None
    promo_discount_vnd: int | None = None
    active_promo_label: str | None = None
    promo_ends_at: datetime | None = None


class PublicBrandSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    count: int


class PublicPromotionSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    campaign_id: str
    campaign_code: str
    campaign_name: str
    description: str | None = None
    campaign_type: str
    discount_value: float
    start_date: str
    end_date: str
    ends_at: datetime
    banner_badge_text: str | None = None
    sale_banner_subtitle: str | None = None
    is_featured_sale: bool = False
    affected_count: int = 0
    is_ending_soon: bool = False
    items: list[PublicProductCard] = Field(default_factory=list)


class PublicSaleCatalogResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    active_campaigns: list[PublicPromotionSummary] = Field(default_factory=list)
    ending_soon_items: list[PublicProductCard] = Field(default_factory=list)
    items: list[PublicProductCard] = Field(default_factory=list)
    categories: list[str] = Field(default_factory=list)
    category_counts: list[PublicCategorySummary] = Field(default_factory=list)
    max_discount_pct: int = 0
    nearest_ends_at: datetime | None = None
    total: int
    page: int
    page_size: int
    total_pages: int
    offset: int = 0
    has_more: bool = False
    next_offset: int | None = None


class PublicHomepageShelf(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: str
    total_count: int
    items: list[PublicProductCard] = Field(default_factory=list)


class PublicVariantItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    variant_id: str
    product_code: str | None = None
    variant_sku: str
    variant_name: str
    selling_unit: str | None = None
    unit_conversion_factor: float
    pack_label_vi: str = ""
    selling_price_vnd: int | None = None
    original_price_vnd: int | None = None
    promo_discount_pct: int | None = None
    price_status: Literal["OK", "MISSING"] = "OK"
    in_stock: bool = False


class PublicReviewItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    review_id: str
    author_display_name: str
    rating: int
    comment_text: str
    store_reply_text: str | None = None
    store_replied_at: datetime | None = None
    verified_purchase: bool = True
    created_at: datetime


class PublicProductDetail(PublicProductCard):
    description_text: str | None = None
    specifications: dict[str, str] = Field(default_factory=dict)
    policy_note: str | None = None
    tax_rate_pct: float = 0.0
    media: list[PublicMediaItem] = Field(default_factory=list)
    variants: list[PublicVariantItem] = Field(default_factory=list)
    branch_availability: list[PublicBranchAvailabilityItem] = Field(default_factory=list)
    reviews: list[PublicReviewItem] = Field(default_factory=list)
    related_products: list[PublicProductCard] = Field(default_factory=list)


class PublicFrequentProductCard(PublicProductCard):
    last_ordered_at: datetime
    times_ordered: int = Field(ge=1)


RecommendationSourceCode = Literal[
    "MERCHANDISING_PIN",
    "HYBRID_CO_PURCHASE",
    "NEED_STATE_COMPLEMENT",
    "SIMILAR_SUBTYPE",
    "POPULAR_FALLBACK",
]


class PublicRecommendedProductCard(PublicProductCard):
    recommendation_reason_vi: str
    recommendation_source: RecommendationSourceCode
    sub_type_label_vi: str | None = None


class PublicProductRecommendationsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    anchor_sku: str
    anchor_slug: str
    anchor_product_name: str
    anchor_sub_type: str
    anchor_need_group_vi: str
    location_id: str | None = None
    complementary_items: list[PublicRecommendedProductCard] = Field(default_factory=list)
    similar_items: list[PublicRecommendedProductCard] = Field(default_factory=list)
    engine_version: str = "hybrid-need-basket-v1"


class PublicCartRecommendationsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_skus: list[str] = Field(min_length=1, max_length=30)
    location_id: str | None = Field(default=None, max_length=64)
    limit: int = Field(default=8, ge=1, le=12)
    max_price_vnd: int | None = Field(default=None, ge=1000, le=50_000_000)


class PublicCartRecommendationsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    anchor_skus: list[str] = Field(default_factory=list)
    location_id: str | None = None
    items: list[PublicRecommendedProductCard] = Field(default_factory=list)
    engine_version: str = "hybrid-need-basket-v1"


class AdminStorefrontRecRuleUpsertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    anchor_product_ref: str = Field(min_length=1, max_length=128)
    target_product_ref: str = Field(min_length=1, max_length=128)
    rule_type: Literal["BOOST_PAIR", "BLOCK_PAIR"]
    reason_note: str | None = Field(default=None, max_length=300)


class AdminStorefrontRecRulePatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rule_type: Literal["BOOST_PAIR", "BLOCK_PAIR"] | None = None
    status: Literal["ACTIVE", "DISABLED"] | None = None
    reason_note: str | None = Field(default=None, max_length=300)
    related_products: list[PublicProductCard] = Field(default_factory=list)


class PublicCatalogListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[PublicProductCard]
    categories: list[str]
    category_counts: list[PublicCategorySummary] = Field(default_factory=list)
    chain_category_counts: list[PublicCategorySummary] = Field(default_factory=list)
    scope_location_id: str | None = None
    has_real_sales_data: bool = False
    has_real_reviews_data: bool = False
    total: int
    page: int
    page_size: int
    total_pages: int
    offset: int = 0
    has_more: bool = False
    next_offset: int | None = None


class PublicContentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content_key: str
    content_type: ContentType
    version_number: int
    title: str
    payload: dict[str, Any]
    published_at: datetime | None = None


class PublicHomepageFeedResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cms: PublicContentResponse | None = None
    categories: list[PublicCategorySummary] = Field(default_factory=list)
    brands: list[PublicBrandSummary] = Field(default_factory=list)
    active_promotions: list[PublicPromotionSummary] = Field(default_factory=list)
    highlight_mode: Literal["best_selling", "featured"]
    highlight_title: str
    highlight_items: list[PublicProductCard] = Field(default_factory=list)
    category_shelves: list[PublicHomepageShelf] = Field(default_factory=list)
    has_real_sales_data: bool = False
    has_real_reviews_data: bool = False


# --- Cart & Checkout ---
class CartItemUpsertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_sku: str = Field(min_length=1, max_length=128)
    variant_id: str | None = Field(default=None, max_length=40)
    quantity: int = Field(ge=1, le=500)


class CartMergeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[CartItemUpsertRequest] = Field(default_factory=list, max_length=50)


class CartMetaUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    selected_location_id: str | None = Field(default=None, max_length=40)
    applied_coupon_code: str | None = Field(default=None, max_length=64)


class CartLineView(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item_id: int
    product_sku: str
    product_code: str | None = None
    slug: str
    product_name: str
    category: str | None = None
    brand_name: str | None = None
    pack_spec: str | None = None
    variant_id: str | None = None
    variant_name: str | None = None
    unit_label: str | None = None
    unit_conversion_factor: float
    quantity: int
    base_quantity: int
    quantity_label_vi: str = ""
    base_quantity_label_vi: str | None = None
    unit_price_vnd: int
    original_unit_price_vnd: int | None = None
    promo_discount_pct: int | None = None
    promo_discount_vnd: int = 0
    line_subtotal_vnd: int
    image_url: str | None = None
    photo_status: Literal["OK", "MISSING", "WRONG_PACK"] = "MISSING"
    specifications: dict[str, str] = Field(default_factory=dict)
    available_qty_at_selected_store: int | None = None
    can_fulfill_in_stock: bool | None = None
    can_transfer_from_branch: str | None = None
    allow_preorder: bool = False
    min_order_qty: int = 1
    max_order_qty: int = 50
    qty_step: int = 1
    price_status: Literal["OK", "MISSING"] = "OK"
    price_changed: bool = False
    previous_unit_price_vnd: int | None = None
    is_available: bool = True
    unavailable_reason_vi: str | None = None


class CartViewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    selected_location_id: str | None = None
    selected_location_inactive: bool = False
    selected_location_name: str | None = None
    applied_coupon_code: str | None = None
    items: list[CartLineView]
    subtotal_vnd: int
    total_items_count: int


class CartMergeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cart: CartViewResponse
    merged_count: int = 0
    skipped_reasons_vi: list[str] = Field(default_factory=list)


class BuyNowItemInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_sku: str | None = Field(default=None, max_length=128)
    product_id: str | None = Field(default=None, max_length=40)
    variant_id: str | None = Field(default=None, max_length=40)
    quantity: int = Field(default=1, ge=1, le=500)

    @model_validator(mode="after")
    def _val_ref(self) -> BuyNowItemInput:
        if not (self.product_sku and self.product_sku.strip()) and not (self.product_id and self.product_id.strip()):
            raise ValueError("Cần cung cấp mã sản phẩm (product_id hoặc product_sku) khi đặt mua ngay.")
        return self


class CheckoutPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location_id: str = Field(min_length=1, max_length=40)
    fulfillment_mode: FulfillmentMode
    address_id: str | None = Field(default=None, max_length=40)
    coupon_code: str | None = Field(default=None, max_length=64)
    shipping_quote_id: str | None = Field(default=None, max_length=40)
    buy_now_item: BuyNowItemInput | None = None
    selected_cart_item_ids: list[int] | None = Field(default=None, min_length=1, max_length=200)
    delivery_slot_date: date | None = None
    delivery_slot_code: str | None = Field(default=None, max_length=40)
    redeem_points: int = Field(default=0, ge=0, le=1_000_000)


class CheckoutLineDiagnosis(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_sku: str
    product_code: str | None = None
    slug: str | None = None
    product_name: str
    category: str | None = None
    brand_name: str | None = None
    pack_spec: str | None = None
    variant_id: str | None = None
    variant_name: str | None = None
    unit_label: str | None = None
    image_url: str | None = None
    photo_status: Literal["OK", "MISSING", "WRONG_PACK"] = "MISSING"
    specifications: dict[str, str] = Field(default_factory=dict)
    quantity: int
    base_quantity: int
    quantity_label_vi: str = ""
    base_quantity_label_vi: str | None = None
    unit_price_vnd: int
    original_unit_price_vnd: int | None = None
    promo_discount_pct: float = 0.0
    promo_discount_vnd: int = 0
    line_subtotal_vnd: int
    line_discount_vnd: int
    line_tax_vnd: int
    line_net_vnd: int
    sellable_qty: int
    status: Literal["OK_IN_STOCK", "TRANSFER_AVAILABLE", "PREORDER_ELIGIBLE", "UNAVAILABLE"]
    note_vi: str


class CheckoutPreviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    can_place_order: bool
    requires_payment_now: bool
    location_id: str
    location_name: str
    fulfillment_mode: FulfillmentMode
    lines: list[CheckoutLineDiagnosis]
    subtotal_vnd: int
    discount_vnd: int
    shipping_fee_vnd: int
    tax_vnd: int
    total_payable_vnd: int
    coupon_applied: str | None = None
    coupon_message_vi: str | None = None
    shipping_quote_id: str | None = None
    shipping_quote_expires_at: datetime | None = None
    shipping_policy_version: int | None = None
    shipping_distance_basis: str | None = None
    shipping_distance_m: int | None = None
    shipping_distance_km: float | None = None
    shipping_chargeable_extra_km: int | None = None
    shipping_policy_summary_vi: str | None = None
    delivery_slot_date: str | None = None
    delivery_slot_code: str | None = None
    delivery_slot_label_vi: str | None = None
    loyalty_available_points: int = 0
    loyalty_max_redeemable_points: int = 0
    loyalty_points_redeemed: int = 0
    loyalty_discount_vnd: int = 0
    loyalty_estimated_earn_points: int = 0
    blocking_reasons_vi: list[str] = Field(default_factory=list)
    alternative_branches: list[dict[str, str]] = Field(default_factory=list)
    # The way to still collect these goods at this store when it lacks some: from another store, or once stock arrives.
    scheduled_pickup_mode: Literal["TRANSFER_PICKUP", "PREORDER_PICKUP"] | None = None


class CheckoutCreateOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location_id: str = Field(min_length=1, max_length=40)
    fulfillment_mode: FulfillmentMode
    address_id: str | None = Field(default=None, max_length=40)
    shipping_quote_id: str | None = Field(default=None, max_length=40)
    coupon_code: str | None = Field(default=None, max_length=64)
    customer_note: str | None = Field(default=None, max_length=500)
    idempotency_key: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9._:-]+$")
    payment_method: PaymentMethodCode | None = None
    # Total the customer saw on the last quote; a different live total is refused instead of silently charged.
    expected_total_vnd: int | None = Field(default=None, ge=0)
    invoice_requested: bool = False
    invoice_company_name: str | None = Field(default=None, max_length=180)
    invoice_tax_code: str | None = Field(default=None, max_length=32)
    invoice_email: str | None = Field(default=None, max_length=180)
    invoice_address: str | None = Field(default=None, max_length=255)
    buy_now_item: BuyNowItemInput | None = None
    selected_cart_item_ids: list[int] | None = Field(default=None, min_length=1, max_length=200)
    delivery_slot_date: date | None = None
    delivery_slot_code: str | None = Field(default=None, max_length=40)
    redeem_points: int = Field(default=0, ge=0, le=1_000_000)


class OrderItemPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_item_id: int
    sku: str
    product_code: str | None = None
    slug: str | None = None
    product_name: str
    category: str | None = None
    brand_name: str | None = None
    pack_spec: str | None = None
    variant_id: str | None = None
    variant_name: str | None = None
    unit_label: str | None = None
    image_url: str | None = None
    photo_status: Literal["OK", "MISSING", "WRONG_PACK"] = "MISSING"
    specifications: dict[str, str] = Field(default_factory=dict)
    quantity: int
    base_quantity: int
    quantity_label_vi: str = ""
    base_quantity_label_vi: str | None = None
    unit_price_vnd: int
    original_unit_price_vnd: int | None = None
    promo_discount_pct: float = 0.0
    promo_discount_vnd: int = 0
    applied_campaign_code: str | None = None
    line_subtotal_vnd: int
    line_discount_vnd: int
    line_tax_vnd: int
    line_net_vnd: int
    returned_quantity: int


class OrderEventPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_type: str
    actor_type: str
    summary_vi: str
    created_at: datetime


class ScheduleProposalPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schedule_id: str
    version_no: int = 1
    proposed_ready_at: datetime
    respond_by: datetime | None = None
    can_respond: bool = False
    reason_vi: str
    customer_decision: str
    decided_at: datetime | None = None
    created_at: datetime


class BankTransferPublicInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str
    order_id: str
    order_code: str
    payment_method: PaymentMethodCode
    bank_bin: str
    bank_short_name: str
    bank_name: str
    account_number: str
    account_name: str
    qr_url: str
    qr_is_static: bool
    dynamic_qr_url: str | None = None
    vietqr_payload: str | None = None
    auto_reconcile_enabled: bool = False
    has_fixed_amount: bool = False
    has_fixed_memo: bool = False
    expected_amount_vnd: int
    received_amount_vnd: int | None = None
    transfer_reference: str
    status: BankTransferStatus
    status_label_vi: str
    guidance_vi: str
    customer_reported_at: datetime | None = None
    verified_at: datetime | None = None
    reservation_expires_at: datetime | None = None


class PaymentMethodOptionPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: PaymentMethodCode
    label_vi: str
    description_vi: str
    enabled: bool
    requires_manual_verification: bool
    bank_info: dict[str, Any] | None = None


class PaymentMethodsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    default_method: PaymentMethodCode | None = None
    methods: list[PaymentMethodOptionPublic]


class BankTransferReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: str | None = Field(default=None, max_length=300)


class OrderServiceReviewPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")
    review_id: str
    order_id: str
    order_code: str
    location_id: str | None = None
    location_name: str | None = None
    author_display_name: str
    overall_service_rating: int = Field(ge=1, le=5)
    packaging_rating: int = Field(ge=1, le=5)
    delivery_speed_rating: int = Field(ge=1, le=5)
    quick_tags: list[str] = Field(default_factory=list)
    comment_text: str | None = None
    store_reply_text: str | None = None
    store_replied_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class OrderItemReviewPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")
    review_id: str
    order_item_id: int
    product_name: str
    rating: int = Field(ge=1, le=5)
    comment_text: str
    store_reply_text: str | None = None
    store_replied_at: datetime | None = None
    created_at: datetime


class CommerceOrderPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str
    order_code: str
    environment_mode: str
    location_id: str
    location_name: str
    source_location_name: str | None = None
    fulfillment_mode: FulfillmentMode
    checkout_source: str = "CART"
    selected_payment_method: str = "BANK_TRANSFER_MANUAL"
    order_status: str
    payment_status: str
    fulfillment_status: str
    lifecycle_state: str = "AWAITING_PAYMENT"
    lifecycle_label_vi: str = "Đang giữ hàng · Chờ thanh toán"
    reservation_ttl_seconds: int | None = None
    currency: str
    subtotal_vnd: int
    discount_vnd: int
    shipping_fee_vnd: int
    tax_vnd: int
    total_payable_vnd: int
    paid_amount_vnd: int
    refunded_amount_vnd: int
    missing_amount_vnd: int = 0  # part of the money came, this much is still expected
    refund_due_vnd: int = 0  # belongs to the customer, no refund covers it yet
    refund_in_progress_vnd: int = 0
    coupon_code: str | None = None
    delivery_slot_date: str | None = None
    delivery_slot_code: str | None = None
    delivery_slot_label_vi: str | None = None
    loyalty_points_redeemed: int = 0
    loyalty_discount_vnd: int = 0
    loyalty_points_earned: int = 0
    shipping_policy_version: int | None = None
    shipping_distance_basis: str | None = None
    shipping_distance_m: int | None = None
    shipping_distance_km: float | None = None
    shipping_snapshot: dict[str, Any] | None = None
    customer_note: str | None = None
    carrier_name: str | None = None
    tracking_code: str | None = None
    invoice_requested: bool
    invoice_status: str
    reservation_expires_at: datetime | None = None
    promised_ready_at: datetime | None = None
    pickup_ready_at: datetime | None = None
    pickup_expires_at: datetime | None = None
    pickup_code: str | None = None  # Only returned to the owning customer!
    pickup_code_status: str | None = None
    cancel_request_status: str | None = None  # Latest customer cancel request of a paid order
    bank_transfer: BankTransferPublicInfo | None = None
    items: list[OrderItemPublic] = Field(default_factory=list)
    events: list[OrderEventPublic] = Field(default_factory=list)
    schedule_proposals: list[ScheduleProposalPublic] = Field(default_factory=list)
    service_review: OrderServiceReviewPublic | None = None
    item_reviews: list[OrderItemReviewPublic] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class CreatePaymentAttemptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bank_code: str | None = Field(default=None, max_length=20)
    env_mode: Literal["sandbox", "live"] = "sandbox"
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=64, pattern=r"^[A-Za-z0-9._:-]+$")


class PaymentAttemptCreatedResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    attempt_id: str
    order_id: str
    vnp_txn_ref: str
    environment_mode: str
    amount_vnd: int
    payment_url: str
    expires_at: datetime
    idempotent_replay: bool = False


class CustomerReturnCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_type: Literal["CANCEL_BEFORE_SHIP", "RETURN_AFTER_DELIVERY", "PICKUP_NO_SHOW"]
    reason_vi: str = Field(min_length=5, max_length=500)
    lines: list[dict[str, int]] = Field(min_length=1)  # [{"order_item_id": ..., "quantity": ...}]


class CustomerReviewCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_item_id: int
    rating: int = Field(ge=1, le=5)
    comment_text: str = Field(min_length=5, max_length=1200)


class OrderItemInlineReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_item_id: int
    rating: int = Field(ge=1, le=5)
    comment_text: str | None = Field(default=None, max_length=1200)


class CustomerOrderServiceReviewCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    overall_service_rating: int = Field(ge=1, le=5)
    packaging_rating: int = Field(ge=1, le=5)
    delivery_speed_rating: int = Field(ge=1, le=5)
    quick_tags: list[str] = Field(default_factory=list, max_length=8)
    comment_text: str | None = Field(default=None, max_length=1200)
    item_reviews: list[OrderItemInlineReviewInput] = Field(default_factory=list, max_length=50)

    @field_validator("quick_tags")
    @classmethod
    def _clean_tags(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in values:
            tag = " ".join(str(raw).strip().split())[:80]
            if tag and tag.lower() not in seen:
                seen.add(tag.lower())
                cleaned.append(tag)
        return cleaned


class AdminServiceReviewReplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    store_reply_text: str = Field(min_length=2, max_length=800)


class ScheduleDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["ACCEPTED", "DECLINED", "CANCEL_REQUESTED"]


class FunnelEventInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_type: FunnelEventType
    session_key: str = Field(min_length=8, max_length=64)
    product_sku: str | None = Field(default=None, max_length=128)
    location_id: str | None = Field(default=None, max_length=40)


# --- Website Admin Schemas ---
class AdminProductProfileUpsert(BaseModel):
    model_config = ConfigDict(extra="forbid")
    slug: str = Field(min_length=2, max_length=140)
    is_published_online: bool
    is_featured: bool = False
    allow_preorder: bool = False
    short_description: str | None = Field(default=None, max_length=320)
    description_text: str | None = Field(default=None, max_length=8000)
    specifications: dict[str, str] = Field(default_factory=dict)
    policy_note: str | None = Field(default=None, max_length=2000)
    tax_rate_pct: Decimal = Field(default=Decimal("0"), ge=0, le=100)
    weight_grams: int = Field(default=0, ge=0, le=500_000)
    min_shelf_life_days: int = Field(default=0, ge=0, le=3650)
    min_order_qty: int = Field(default=1, ge=1, le=1000)
    max_order_qty: int = Field(default=50, ge=1, le=1000)
    qty_step: int = Field(default=1, ge=1, le=100)
    display_order: int = Field(default=0, ge=0, le=100_000)
    search_keywords: str | None = Field(default=None, max_length=320)
    brand_name: str | None = Field(default=None, max_length=120)
    pack_spec: str | None = Field(default=None, max_length=120)

    @field_validator("slug")
    @classmethod
    def _val_slug(cls, v: str) -> str:
        s = v.strip().lower()
        if not _SLUG_RE.fullmatch(s):
            raise ValueError("Đường dẫn (slug) chỉ gồm chữ thường, số và dấu gạch ngang.")
        return s

    @field_validator("max_order_qty")
    @classmethod
    def _val_max_qty(cls, v: int, info: Any) -> int:
        min_q = info.data.get("min_order_qty", 1)
        if isinstance(min_q, int) and v < min_q:
            raise ValueError("Số lượng tối đa phải lớn hơn hoặc bằng số lượng tối thiểu.")
        return v


class AdminProductBulkActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_refs: list[str] = Field(min_length=1, max_length=100)
    action: Literal["PUBLISH", "UNPUBLISH", "FEATURE", "UNFEATURE"]


class AdminProductMediaPatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_primary: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=1000)
    alt_text: str | None = Field(default=None, max_length=180)
    variant_id: str | None = Field(default=None, max_length=40)


class AdminProductMediaReorderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    media_ids: list[str] = Field(min_length=1, max_length=50)


class AdminStoreConfigUpsert(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_online_enabled: bool = True
    accepting_new_orders: bool = True
    pickup_enabled: bool = True
    delivery_enabled: bool = False
    contact_phone: str | None = Field(default=None, max_length=32)
    open_time_hhmm: str = "08:00"
    close_time_hhmm: str = "21:00"
    order_cutoff_hhmm: str = "19:30"
    prep_time_minutes: int = Field(default=30, ge=5, le=1440)
    pickup_hold_hours: int = Field(default=48, ge=1, le=336)
    max_daily_online_orders: int = Field(default=200, ge=0, le=50_000)
    base_shipping_fee_vnd: int = Field(default=0, ge=0, le=10_000_000)
    free_shipping_threshold_vnd: int | None = Field(default=None, ge=0, le=100_000_000)
    service_radius_km: Decimal | None = Field(default=Decimal("25.00"), gt=0, le=200)
    delivery_districts: list[str] = Field(default_factory=list)
    local_notice_text: str | None = Field(default=None, max_length=500)

    @field_validator("open_time_hhmm", "close_time_hhmm", "order_cutoff_hhmm")
    @classmethod
    def _val_hhmm(cls, v: str) -> str:
        s = v.strip()
        if not _HHMM_RE.fullmatch(s):
            raise ValueError("Giờ phải theo định dạng HH:MM (24 giờ).")
        return s


class AdminBranchListingUpsert(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_listed: bool = True
    allow_preorder_local: bool = False
    prep_time_minutes_override: int | None = Field(default=None, ge=5, le=1440)
    max_qty_per_order: int = Field(default=20, ge=1, le=1000)


class AdminSiteContentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content_key: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9_-]+$")
    content_type: ContentType
    location_id: str | None = Field(default=None, max_length=40)
    title: str = Field(min_length=2, max_length=180)
    payload: dict[str, Any]


class AdminFulfillmentTransitionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal[
        "START_PREPARING",
        "MARK_READY_FOR_PICKUP",
        "PACK_READY_TO_SHIP",
        "HAND_TO_CARRIER",
        "MARK_DELIVERED",
        "MARK_DELIVERY_FAILED",
        "PROPOSE_SCHEDULE",
        "INITIATE_TRANSFER",
        "RECHECK_HOLD",
        "CANCEL_UNPAID",
        "REQUEST_CANCEL",
    ]
    note_vi: str | None = Field(default=None, max_length=300)
    carrier_name: str | None = Field(default=None, max_length=80)
    tracking_code: str | None = Field(default=None, max_length=80)
    proposed_ready_at: datetime | None = None
    source_location_id: str | None = Field(default=None, max_length=40)


class AdminVerifyPickupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pickup_code: str = Field(min_length=4, max_length=16)


class AdminReturnQcRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approve: bool
    staff_note: str | None = Field(default=None, max_length=500)
    line_dispositions: list[dict[str, Any]] = Field(default_factory=list)


class AdminRefundExecuteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount_vnd: int = Field(gt=0, le=9_999_999_999)
    reason_vi: str = Field(min_length=4, max_length=255)
    return_request_id: str | None = Field(default=None, max_length=40)
    idempotency_key: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9._:-]+$")
    current_password: str = Field(min_length=1, max_length=128)
    mfa_code: str | None = Field(default=None, max_length=12)
    env_mode: Literal["sandbox", "live"] = "sandbox"


class AdminRefundSendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str = Field(min_length=1, max_length=128)
    mfa_code: str | None = Field(default=None, max_length=12)


class AdminRefundReconcileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outcome: Literal["REFUNDED", "NOT_REFUNDED"]
    evidence_reference: str | None = Field(default=None, max_length=120)
    note_vi: str = Field(min_length=4, max_length=300)
    current_password: str = Field(min_length=1, max_length=128)
    mfa_code: str | None = Field(default=None, max_length=12)


class AdminReviewModerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    moderation_status: Literal["PUBLISHED", "HIDDEN_SPAM", "FLAGGED"] | None = None
    moderation_reason: str | None = Field(default=None, max_length=255)
    store_reply_text: str | None = Field(default=None, max_length=800)


class AdminReconcileResolveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resolution_note: str = Field(min_length=4, max_length=500)
    mark_settled_attempt_id: str | None = None
    gateway_fee_vnd: int = Field(default=0, ge=0, le=100_000_000)


class AdminMoneyDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["CONFIRM_ORDER", "WAIT_FOR_REST", "CANCEL_ORDER"]
    note_vi: str = Field(min_length=4, max_length=255)


class AdminBankTransferVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["CONFIRM_RECEIVED", "MARK_RECONCILIATION", "REJECT"]
    bank_transaction_ref: str | None = Field(default=None, max_length=120)
    received_amount_vnd: int | None = Field(default=None, ge=0, le=9_999_999_999)
    currency: str = Field(default="VND", min_length=3, max_length=8)
    recipient_account_number: str | None = Field(default=None, max_length=48)
    transfer_memo: str | None = Field(default=None, max_length=500)
    transfer_occurred_at: datetime | None = None
    bank_statement_note: str | None = Field(default=None, max_length=500)


class BankTransferIncomingTransactionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bank_transaction_ref: str = Field(min_length=4, max_length=120)
    bank_bin: str = Field(default="970422", min_length=4, max_length=16)
    recipient_account_number: str = Field(min_length=4, max_length=48)
    amount_vnd: int = Field(gt=0, le=9_999_999_999)
    currency: str = Field(default="VND", min_length=3, max_length=8)
    transfer_memo: str = Field(min_length=1, max_length=500)
    occurred_at: datetime | None = None


class AdminBankStatementReconcileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    transactions: list[BankTransferIncomingTransactionInput] = Field(min_length=1, max_length=200)


class AdminManualRefundPayoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    payout_reference: str = Field(min_length=4, max_length=120)
    note_vi: str | None = Field(default=None, max_length=300)
    current_password: str = Field(min_length=1, max_length=128)
    mfa_code: str | None = Field(default=None, max_length=12)


# --- OpenStreetMap & Distance Shipping Schemas ---
class NearestStoreCartItemInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str = Field(min_length=1, max_length=128)
    variant_id: str | None = Field(default=None, max_length=40)
    quantity: int = Field(ge=1, le=500)


class NearestStoresRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    cart_items: list[NearestStoreCartItemInput] = Field(default_factory=list, max_length=100)


class ShippingQuoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location_id: str = Field(min_length=1, max_length=40)
    fulfillment_mode: FulfillmentMode
    address_id: str | None = Field(default=None, max_length=40)
    buy_now_item: BuyNowItemInput | None = None
    selected_cart_item_ids: list[int] | None = Field(default=None, min_length=1, max_length=200)


class AdminStoreGeoUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    address: str | None = Field(default=None, max_length=255)
    normalized_address: str | None = Field(default=None, max_length=320)
    ward_name: str | None = Field(default=None, max_length=120)
    district_name: str | None = Field(default=None, max_length=120)
    city_name: str | None = Field(default=None, max_length=120)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    vietmap_ref_id: str | None = Field(default=None, max_length=255)
    geo_verification_status: Literal[
        "UNVERIFIED",
        "PENDING_VERIFICATION",
        "VERIFIED",
        "MANUAL_REVIEW_REQUIRED",
        "PENDING_VIETMAP_VERIFICATION",
        "VERIFIED_VIETMAP",
    ] | None = None
    geo_match_note: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def _val_geo(self) -> AdminStoreGeoUpdateRequest:
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Cần cung cấp đầy đủ cả vĩ độ và kinh độ.")
        if self.geo_verification_status in ("VERIFIED", "VERIFIED_VIETMAP") and self.latitude is None:
            raise ValueError("Trạng thái đã xác minh yêu cầu có tọa độ hợp lệ.")
        return self


class AdminStoreVerifyGeoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query_text: str | None = Field(default=None, max_length=255)
    ref_id: str | None = Field(default=None, max_length=255)


class AdminShippingPolicyUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    policy_name: str = Field(min_length=3, max_length=160)
    free_radius_m: int = Field(ge=0, le=100_000)
    step_distance_m: int = Field(default=1000, ge=100, le=50_000)
    fee_per_step_vnd: int = Field(ge=0, le=1_000_000)
    max_delivery_distance_m: int = Field(ge=1000, le=200_000)
    quote_ttl_seconds: int = Field(default=900, ge=60, le=86_400)
    notes_vi: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _val_radius(self) -> AdminShippingPolicyUpdateRequest:
        if self.max_delivery_distance_m < self.free_radius_m:
            raise ValueError("Bán kính giao tối đa phải lớn hơn hoặc bằng bán kính miễn phí.")
        return self


class AdminShippingPolicySimulateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    address_text: str | None = Field(default=None, max_length=255)
    ref_id: str | None = Field(default=None, max_length=255)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


# --- Admin Promotions & Sale Schemas ---
PromoCampaignType = Literal["PERCENT_DISCOUNT", "FIXED_AMOUNT_DISCOUNT"]
PromoConflictPolicy = Literal["EXCLUSIVE_NO_STACK", "BEST_DISCOUNT_WINS", "STACKABLE_CAPPED"]
PromoLocationScope = Literal["ALL_LOCATIONS", "SELECTED_LOCATIONS"]
PromoTargetScope = Literal["ALL_CATALOG", "CATEGORY", "PRODUCT"]
PromoExposureChannel = Literal[
    "ONLINE_STOREFRONT",
    "OMNICHANNEL",
    "IN_STORE_SIGNAGE",
    "POS_CASHIER_PROMPT",
    "MEMBER_LOOKUP_MANUAL",
]


class AdminPromotionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    campaign_code: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    campaign_name: str = Field(min_length=3, max_length=160)
    description: str | None = Field(default=None, max_length=500)
    campaign_type: PromoCampaignType = "PERCENT_DISCOUNT"
    status: Literal["DRAFT", "ACTIVE", "PAUSED"] = "DRAFT"
    start_date: date
    end_date: date
    discount_value: Decimal = Field(gt=0)
    min_order_subtotal_vnd: Decimal = Field(default=Decimal("0"), ge=0)
    max_discount_amount_vnd: Decimal | None = Field(default=None, gt=0)
    conflict_policy: PromoConflictPolicy = "BEST_DISCOUNT_WINS"
    priority_rank: int = Field(default=100, ge=1, le=1000)
    max_stack_discount_pct: Decimal = Field(default=Decimal("50"), gt=0, le=100)
    usage_limit_total: int | None = Field(default=None, ge=1, le=1_000_000)
    per_customer_limit: int | None = Field(default=None, ge=1, le=1000)
    location_scope_mode: PromoLocationScope = "ALL_LOCATIONS"
    location_ids: list[str] = Field(default_factory=list, max_length=100)
    target_scope_mode: PromoTargetScope = "ALL_CATALOG"
    product_refs: list[str] = Field(default_factory=list, max_length=500)
    category_names: list[str] = Field(default_factory=list, max_length=100)
    exposure_channel: PromoExposureChannel = "ONLINE_STOREFRONT"
    banner_badge_text: str | None = Field(default=None, max_length=60)
    sale_banner_subtitle: str | None = Field(default=None, max_length=240)
    is_featured_sale: bool = False
    reason: str | None = Field(default=None, max_length=255)


class AdminPromotionUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    campaign_name: str | None = Field(default=None, min_length=3, max_length=160)
    description: str | None = Field(default=None, max_length=500)
    campaign_type: PromoCampaignType | None = None
    start_date: date | None = None
    end_date: date | None = None
    discount_value: Decimal | None = Field(default=None, gt=0)
    min_order_subtotal_vnd: Decimal | None = Field(default=None, ge=0)
    max_discount_amount_vnd: Decimal | None = None
    conflict_policy: PromoConflictPolicy | None = None
    priority_rank: int | None = Field(default=None, ge=1, le=1000)
    max_stack_discount_pct: Decimal | None = Field(default=None, gt=0, le=100)
    usage_limit_total: int | None = None
    per_customer_limit: int | None = None
    location_scope_mode: PromoLocationScope | None = None
    location_ids: list[str] | None = None
    target_scope_mode: PromoTargetScope | None = None
    product_refs: list[str] | None = None
    category_names: list[str] | None = None
    exposure_channel: PromoExposureChannel | None = None
    banner_badge_text: str | None = Field(default=None, max_length=60)
    sale_banner_subtitle: str | None = Field(default=None, max_length=240)
    is_featured_sale: bool | None = None
    reason: str | None = Field(default=None, max_length=255)


class AdminPromotionStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["DRAFT", "ACTIVE", "PAUSED", "ENDED", "CANCELLED"]
    reason: str | None = Field(default=None, max_length=255)


class AdminPromotionPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    exclude_campaign_id: str | None = Field(default=None, max_length=40)
    campaign_code: str | None = Field(default="PREVIEW", max_length=64)
    campaign_name: str | None = Field(default="Xem trước chương trình", max_length=160)
    campaign_type: PromoCampaignType = "PERCENT_DISCOUNT"
    start_date: date
    end_date: date
    discount_value: Decimal = Field(gt=0)
    min_order_subtotal_vnd: Decimal = Field(default=Decimal("0"), ge=0)
    max_discount_amount_vnd: Decimal | None = Field(default=None, gt=0)
    conflict_policy: PromoConflictPolicy = "BEST_DISCOUNT_WINS"
    priority_rank: int = Field(default=100, ge=1, le=1000)
    max_stack_discount_pct: Decimal = Field(default=Decimal("50"), gt=0, le=100)
    location_scope_mode: PromoLocationScope = "ALL_LOCATIONS"
    location_ids: list[str] = Field(default_factory=list)
    target_scope_mode: PromoTargetScope = "ALL_CATALOG"
    product_refs: list[str] = Field(default_factory=list)
    category_names: list[str] = Field(default_factory=list)
    exposure_channel: PromoExposureChannel = "ONLINE_STOREFRONT"
    banner_badge_text: str | None = Field(default=None, max_length=60)


# --- Admin Customer Management Schemas ---
class AdminCustomerStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["ACTIVE", "SUSPENDED"]
    reason: str = Field(min_length=4, max_length=300)


# --- Admin Product Price/Status/Safe Delete Schemas ---
class AdminProductCorePatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_name: str | None = Field(default=None, min_length=2, max_length=255)
    barcode: str | None = Field(default=None, max_length=64)
    category_name: str | None = Field(default=None, max_length=128)
    unit: str | None = Field(default=None, max_length=32)
    # The base unit being renamed; required once the product has stock or transactions (with a reason).
    confirmed_old_unit: str | None = Field(default=None, max_length=32)
    selling_price_vnd: Decimal | None = Field(default=None, gt=0, le=1_000_000_000)
    cost_price_vnd: Decimal | None = Field(default=None, ge=0, le=1_000_000_000)
    status: Literal["ACTIVE", "INACTIVE"] | None = None
    reason: str | None = Field(default=None, max_length=255)


# --- Phase 2 Storefront: Public Vouchers, Shoppable Bundles, Time Slots & Loyalty ---
VoucherClaimState = Literal["CAN_CLAIM", "SAVED", "USED", "EXHAUSTED"]


class PublicVoucherItem(BaseModel):
    """Public storefront voucher card payload — strictly NEVER exposes remaining/total/claimed/redeemed counts."""

    model_config = ConfigDict(extra="forbid")
    coupon_code: str
    campaign_id: str
    campaign_code: str
    title: str
    description: str | None = None
    campaign_type: str
    discount_value: float
    discount_badge_vi: str
    min_order_subtotal_vnd: int
    max_discount_amount_vnd: int | None = None
    starts_at: str
    ends_at: str
    end_date_display: str
    icon_key: str = "emerald-percent"
    icon_url: str = "/images/voucher-icons/emerald-percent.webp"
    is_flash: bool = False
    is_stackable: bool = False
    claim_state: VoucherClaimState = "CAN_CLAIM"
    is_exhausted: bool = False
    claimed_at: str | None = None
    redeemed_at: str | None = None
    is_eligible: bool = True
    amount_needed_vnd: int = 0
    estimated_discount_vnd: int = 0
    is_best_choice: bool = False
    condition_summary_vi: str
    target_scope_mode: Literal["ALL_CATALOG", "CATEGORY", "PRODUCT"] = "ALL_CATALOG"
    target_categories: list[str] = Field(default_factory=list)
    target_product_names: list[str] = Field(default_factory=list)
    target_scope_summary_vi: str = "Tất cả sản phẩm"


class PublicVoucherWalletResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subtotal_vnd: int
    location_id: str | None = None
    server_now: str
    vouchers: list[PublicVoucherItem] = Field(default_factory=list)
    best_voucher_code: str | None = None
    next_threshold_voucher: PublicVoucherItem | None = None


class PublicVoucherClaimResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    coupon_code: str
    claim_state: Literal["SAVED", "USED"]
    claimed_at: str
    voucher: PublicVoucherItem
    message_vi: str


class PublicVoucherClaimBatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    coupon_codes: list[str] = Field(min_length=1, max_length=20)


class PublicVoucherClaimBatchItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    coupon_code: str
    ok: bool
    claim_state: VoucherClaimState | None = None
    error_code: str | None = None
    message_vi: str


class PublicVoucherClaimBatchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    results: list[PublicVoucherClaimBatchItem] = Field(default_factory=list)


class CustomerVoucherWalletResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    server_now: str
    saved: list[PublicVoucherItem] = Field(default_factory=list)
    used: list[PublicVoucherItem] = Field(default_factory=list)
    expired: list[PublicVoucherItem] = Field(default_factory=list)
    saved_count: int = 0


BundleGroupCode = Literal[
    "MEAL_COOKING",
    "BREAKFAST_DRINK",
    "PERSONAL_CARE",
    "HOME_CARE",
    "FAMILY_BABY_PET",
]


class PublicBundleItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    card: PublicProductCard
    default_qty: int = 1
    role_label_vi: str


class PublicShoppableBundle(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bundle_code: str
    title: str
    subtitle: str
    tag_vi: str
    group_code: BundleGroupCode = "MEAL_COOKING"
    group_label_vi: str = "Bữa ăn & Nấu nướng"
    accent_tone: Literal["emerald", "amber", "teal", "rose"] = "emerald"
    items: list[PublicBundleItem] = Field(default_factory=list)
    total_price_vnd: int
    original_total_vnd: int
    savings_vnd: int


class PublicBundlesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location_id: str | None = None
    bundles: list[PublicShoppableBundle] = Field(default_factory=list)


class PublicDeliveryTimeSlot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    slot_date: str
    day_label_vi: str
    slot_code: str
    label_vi: str
    window_text: str
    is_express: bool = False
    available: bool = True
    disabled_reason_vi: str | None = None


class PublicStoreTimeSlotsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location_id: str
    location_name: str
    timezone: str = "Asia/Ho_Chi_Minh"
    open_time_hhmm: str
    close_time_hhmm: str
    order_cutoff_hhmm: str
    prep_time_minutes: int
    slots: list[PublicDeliveryTimeSlot] = Field(default_factory=list)


LoyaltyTierCode = Literal["MEMBER", "SILVER", "GOLD", "DIAMOND"]


class LoyaltyLedgerEntryPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entry_id: str
    entry_type: str
    entry_label_vi: str
    points_delta: int
    balance_after: int
    vnd_value: int
    order_code: str | None = None
    summary_vi: str
    created_at: datetime


class CustomerLoyaltyAccountPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account_id: str
    points_balance: int
    points_balance_vnd: int
    point_value_vnd: int
    earn_step_vnd: int
    max_redeem_pct: int
    lifetime_earned_points: int
    lifetime_redeemed_points: int
    tier_code: LoyaltyTierCode
    tier_label_vi: str
    next_tier_code: LoyaltyTierCode | None = None
    next_tier_label_vi: str | None = None
    points_to_next_tier: int = 0
    tier_progress_pct: float = 0.0
    recent_ledger: list[LoyaltyLedgerEntryPublic] = Field(default_factory=list)


# --- Phase 3 Storefront <-> Retail Decision AI Closed-Loop Schemas ---
class BackInStockAlertCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_sku: str | None = Field(default=None, min_length=1, max_length=80)
    product_id: str | None = Field(default=None, min_length=1, max_length=64)
    location_id: str = Field(min_length=2, max_length=64)
    session_key: str | None = Field(default=None, min_length=4, max_length=128)


class BackInStockAlertResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    alert_id: str
    status: Literal["WAITING", "NOTIFIED", "CANCELLED"]
    already_registered: bool
    product_name: str
    location_name: str
    message_vi: str


class PublicExpiryDealItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    offer_id: str
    lot_code: str
    expiry_date: str
    expiry_date_display: str
    days_until_expiry: int
    lot_remaining_qty: int
    discount_pct: int
    location_id: str
    location_name: str
    card: PublicProductCard


class PublicExpiryDealsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location_id: str | None = None
    location_name: str | None = None
    items: list[PublicExpiryDealItem] = Field(default_factory=list)


class ConciergeHistoryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=600)


class ConciergeChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=2, max_length=500)
    location_id: str | None = Field(default=None, max_length=64)
    history: list[ConciergeHistoryItem] = Field(default_factory=list, max_length=6)


class AdminExpiryMarkdownProposeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lot_id: str | None = Field(default=None, max_length=64)
    location_id: str | None = Field(default=None, max_length=64)
    discount_pct: Decimal | None = Field(default=None, ge=Decimal("5"), le=Decimal("70"))
    min_days_to_expiry: int = Field(default=1, ge=1, le=30)
    max_days_to_expiry: int = Field(default=30, ge=1, le=90)
    note_vi: str | None = Field(default=None, max_length=300)


class AdminExpiryMarkdownApproveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    discount_pct: Decimal | None = Field(default=None, ge=Decimal("5"), le=Decimal("70"))
    note_vi: str | None = Field(default=None, max_length=300)


class AdminExpiryMarkdownEndRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str | None = Field(default=None, max_length=255)


class SepayWebhookPayload(BaseModel):
    """Official SePay bank transaction webhook payload (extra fields ignored for forward compatibility)."""

    model_config = ConfigDict(extra="ignore")
    id: int = Field(ge=1)
    gateway: str = Field(min_length=1, max_length=80)
    transactionDate: str | None = Field(default=None, max_length=64)
    accountNumber: str = Field(min_length=1, max_length=64)
    subAccount: str | None = Field(default=None, max_length=64)
    code: str | None = Field(default=None, max_length=120)
    content: str = Field(default="", max_length=1000)
    transferType: str = Field(min_length=1, max_length=16)
    description: str | None = Field(default=None, max_length=1000)
    transferAmount: Decimal = Field(ge=0)
    accumulated: Decimal | None = None
    referenceCode: str | None = Field(default=None, max_length=120)


# --- Admin Shop Voucher Issuance & Lifecycle Management ---
VoucherIconKey = Literal[
    "emerald-percent",
    "gold-cash",
    "flash-lightning",
    "fresh-basket",
    "vip-crown",
    "freeship-truck",
    "custom",
]


class AdminVoucherCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    coupon_code: str = Field(min_length=3, max_length=48)
    title: str = Field(min_length=3, max_length=160)
    description: str | None = Field(default=None, max_length=500)
    campaign_type: Literal["PERCENT_DISCOUNT", "FIXED_AMOUNT_DISCOUNT"] = "FIXED_AMOUNT_DISCOUNT"
    discount_value: Decimal = Field(gt=0, le=1_000_000_000)
    max_discount_amount_vnd: Decimal | None = Field(default=None, gt=0, le=1_000_000_000)
    min_order_subtotal_vnd: Decimal = Field(default=Decimal("0"), ge=0, le=1_000_000_000)
    total_claim_limit: int = Field(ge=1, le=1_000_000)
    starts_at: datetime
    ends_at: datetime
    icon_key: VoucherIconKey = "emerald-percent"
    custom_icon_url: str | None = Field(default=None, max_length=500)
    is_public_listed: bool = True
    is_flash: bool = False
    conflict_policy: Literal["EXCLUSIVE_NO_STACK", "BEST_DISCOUNT_WINS", "STACKABLE_CAPPED"] = "STACKABLE_CAPPED"
    location_scope_mode: Literal["ALL_LOCATIONS", "SELECTED_LOCATIONS"] = "ALL_LOCATIONS"
    location_ids: list[str] = Field(default_factory=list, max_length=50)
    target_scope_mode: Literal["ALL_CATALOG", "CATEGORY", "PRODUCT"] = "ALL_CATALOG"
    category_names: list[str] = Field(default_factory=list, max_length=100)
    product_refs: list[str] = Field(default_factory=list, max_length=500)
    status: Literal["ACTIVE", "DISABLED"] = "ACTIVE"


class AdminVoucherUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, min_length=3, max_length=160)
    description: str | None = Field(default=None, max_length=500)
    campaign_type: Literal["PERCENT_DISCOUNT", "FIXED_AMOUNT_DISCOUNT"] | None = None
    discount_value: Decimal | None = Field(default=None, gt=0, le=1_000_000_000)
    max_discount_amount_vnd: Decimal | None = Field(default=None, ge=0, le=1_000_000_000)
    min_order_subtotal_vnd: Decimal | None = Field(default=None, ge=0, le=1_000_000_000)
    total_claim_limit: int | None = Field(default=None, ge=1, le=1_000_000)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    icon_key: VoucherIconKey | None = None
    custom_icon_url: str | None = Field(default=None, max_length=500)
    is_public_listed: bool | None = None
    is_flash: bool | None = None
    conflict_policy: Literal["EXCLUSIVE_NO_STACK", "BEST_DISCOUNT_WINS", "STACKABLE_CAPPED"] | None = None
    location_scope_mode: Literal["ALL_LOCATIONS", "SELECTED_LOCATIONS"] | None = None
    location_ids: list[str] | None = Field(default=None, max_length=50)
    target_scope_mode: Literal["ALL_CATALOG", "CATEGORY", "PRODUCT"] | None = None
    category_names: list[str] | None = Field(default=None, max_length=100)
    product_refs: list[str] | None = Field(default=None, max_length=500)


class AdminVoucherStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["ACTIVATE", "PAUSE", "END_NOW"]
    reason: str | None = Field(default=None, max_length=255)
