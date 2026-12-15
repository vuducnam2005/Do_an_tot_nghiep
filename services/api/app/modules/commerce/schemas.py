"""Pydantic v2 request/response schemas for Storefront public API, customer auth, checkout, VNPAY & Website Admin."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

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
    district_name: str = Field(min_length=2, max_length=80)
    ward_name: str | None = Field(default=None, max_length=80)
    street_address: str = Field(min_length=4, max_length=255)
    delivery_note: str | None = Field(default=None, max_length=255)
    is_default: bool = False


class CustomerAddressItem(CustomerAddressInput):
    address_id: str
    created_at: datetime
    updated_at: datetime


# --- Public Storefront Catalog & Stores (strictly ZERO cost/margin/supplier fields) ---
class PublicMediaItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    media_id: str
    url: str
    thumbnail_url: str
    alt_text: str
    is_primary: bool
    sort_order: int


class PublicStoreItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location_id: str
    location_code: str
    location_name: str
    city_name: str | None = None
    district_name: str | None = None
    address_line: str | None = None
    contact_phone: str | None = None
    accepting_new_orders: bool
    pickup_enabled: bool
    delivery_enabled: bool
    open_time_hhmm: str
    close_time_hhmm: str
    order_cutoff_hhmm: str
    prep_time_minutes: int
    pickup_hold_hours: int
    base_shipping_fee_vnd: int
    free_shipping_threshold_vnd: int | None = None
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
    product_id: str  # external_product_id (SKU) or public_id
    sku: str
    slug: str
    product_name: str
    category: str | None = None
    unit: str | None = None
    selling_price_vnd: int
    short_description: str | None = None
    is_featured: bool = False
    allow_preorder: bool = False
    primary_image_url: str | None = None
    avg_rating: float | None = None
    review_count: int = 0
    sold_count: int = 0
    in_stock_any_branch: bool = False
    total_sellable_qty: int = 0


class PublicVariantItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    variant_id: str
    variant_sku: str
    variant_name: str
    selling_unit: str | None = None
    unit_conversion_factor: float
    selling_price_vnd: int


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


class PublicCatalogListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[PublicProductCard]
    categories: list[str]
    total: int
    page: int
    page_size: int
    total_pages: int


class PublicContentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content_key: str
    content_type: ContentType
    version_number: int
    title: str
    payload: dict[str, Any]
    published_at: datetime | None = None


# --- Cart & Checkout ---
class CartItemUpsertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_sku: str = Field(min_length=1, max_length=128)
    variant_id: str | None = Field(default=None, max_length=40)
    quantity: int = Field(ge=1, le=500)


class CartMetaUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    selected_location_id: str | None = Field(default=None, max_length=40)
    applied_coupon_code: str | None = Field(default=None, max_length=64)


class CartLineView(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item_id: int
    product_sku: str
    slug: str
    product_name: str
    variant_id: str | None = None
    variant_name: str | None = None
    unit_label: str | None = None
    unit_conversion_factor: float
    quantity: int
    base_quantity: int
    unit_price_vnd: int
    line_subtotal_vnd: int
    image_url: str | None = None
    available_qty_at_selected_store: int | None = None
    can_fulfill_in_stock: bool | None = None
    can_transfer_from_branch: str | None = None
    allow_preorder: bool = False


class CartViewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    selected_location_id: str | None = None
    applied_coupon_code: str | None = None
    items: list[CartLineView]
    subtotal_vnd: int
    total_items_count: int


class CheckoutPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location_id: str = Field(min_length=1, max_length=40)
    fulfillment_mode: FulfillmentMode
    address_id: str | None = Field(default=None, max_length=40)
    coupon_code: str | None = Field(default=None, max_length=64)


class CheckoutLineDiagnosis(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_sku: str
    product_name: str
    quantity: int
    base_quantity: int
    unit_price_vnd: int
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
    blocking_reasons_vi: list[str] = Field(default_factory=list)
    alternative_branches: list[dict[str, str]] = Field(default_factory=list)


class CheckoutCreateOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location_id: str = Field(min_length=1, max_length=40)
    fulfillment_mode: FulfillmentMode
    address_id: str | None = Field(default=None, max_length=40)
    coupon_code: str | None = Field(default=None, max_length=64)
    customer_note: str | None = Field(default=None, max_length=500)
    idempotency_key: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9._:-]+$")
    payment_method: PaymentMethodCode | None = None
    invoice_requested: bool = False
    invoice_company_name: str | None = Field(default=None, max_length=180)
    invoice_tax_code: str | None = Field(default=None, max_length=32)
    invoice_email: str | None = Field(default=None, max_length=180)
    invoice_address: str | None = Field(default=None, max_length=255)


class OrderItemPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_item_id: int
    sku: str
    product_name: str
    unit_label: str | None = None
    quantity: int
    base_quantity: int
    unit_price_vnd: int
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
    proposed_ready_at: datetime
    reason_vi: str
    customer_decision: str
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


class CommerceOrderPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str
    order_code: str
    environment_mode: str
    location_id: str
    location_name: str
    source_location_name: str | None = None
    fulfillment_mode: FulfillmentMode
    selected_payment_method: str = "BANK_TRANSFER_MANUAL"
    order_status: str
    payment_status: str
    fulfillment_status: str
    currency: str
    subtotal_vnd: int
    discount_vnd: int
    shipping_fee_vnd: int
    tax_vnd: int
    total_payable_vnd: int
    paid_amount_vnd: int
    refunded_amount_vnd: int
    coupon_code: str | None = None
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
    bank_transfer: BankTransferPublicInfo | None = None
    items: list[OrderItemPublic] = Field(default_factory=list)
    events: list[OrderEventPublic] = Field(default_factory=list)
    schedule_proposals: list[ScheduleProposalPublic] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class CreatePaymentAttemptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bank_code: str | None = Field(default=None, max_length=20)
    env_mode: Literal["sandbox", "live"] = "sandbox"


class PaymentAttemptCreatedResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    attempt_id: str
    order_id: str
    vnp_txn_ref: str
    environment_mode: str
    amount_vnd: int
    payment_url: str
    expires_at: datetime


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


class ScheduleDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["ACCEPTED", "CANCEL_REQUESTED"]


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

    @field_validator("slug")
    @classmethod
    def _val_slug(cls, v: str) -> str:
        s = v.strip().lower()
        if not _SLUG_RE.fullmatch(s):
            raise ValueError("Đường dẫn (slug) chỉ gồm chữ thường, số và dấu gạch ngang.")
        return s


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
    base_shipping_fee_vnd: int = Field(default=25000, ge=0, le=10_000_000)
    free_shipping_threshold_vnd: int | None = Field(default=None, ge=0, le=100_000_000)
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
        "CANCEL_UNPAID",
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


class AdminBankTransferVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["CONFIRM_RECEIVED", "MARK_RECONCILIATION", "REJECT"]
    bank_transaction_ref: str | None = Field(default=None, max_length=120)
    received_amount_vnd: int | None = Field(default=None, ge=0, le=9_999_999_999)
    transfer_occurred_at: datetime | None = None
    bank_statement_note: str | None = Field(default=None, max_length=500)


class AdminManualRefundPayoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    payout_reference: str = Field(min_length=4, max_length=120)
    note_vi: str | None = Field(default=None, max_length=300)
    current_password: str = Field(min_length=1, max_length=128)
    mfa_code: str | None = Field(default=None, max_length=12)
