"""Pydantic request/response schemas for marketing campaigns, coupons, conflict-safe discount preview, and observational analytics (MARKETING-62)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.data_pipeline.schemas import DataClassification

_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9_-]{2,63}$")
_COUPON_CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9_-]{2,47}$")

CampaignType = Literal[
    "PERCENT_DISCOUNT",
    "FIXED_AMOUNT_DISCOUNT",
    "THRESHOLD_ORDER_DISCOUNT",
    "PRICE_LIST_PROMO",
]
CampaignStatus = Literal[
    "DRAFT",
    "SCHEDULED",
    "ACTIVE",
    "PAUSED",
    "ENDED",
    "CANCELLED",
]
ConflictPolicy = Literal[
    "EXCLUSIVE_NO_STACK",
    "BEST_DISCOUNT_WINS",
    "STACKABLE_CAPPED",
]
LocationScopeMode = Literal["ALL_LOCATIONS", "SELECTED_LOCATIONS"]
TargetScopeMode = Literal["ALL_CATALOG", "CATEGORY", "PRODUCT"]
ExposureChannel = Literal[
    "IN_STORE_SIGNAGE",
    "POS_CASHIER_PROMPT",
    "MEMBER_LOOKUP_MANUAL",
    "RESEARCH_OBSERVED",
    "ONLINE_STOREFRONT",
    "OMNICHANNEL",
]
CouponStatus = Literal["ACTIVE", "DISABLED", "EXPIRED"]
AttributionMode = Literal["OBSERVATIONAL_BEFORE_DURING_AFTER_ONLY"]
DeliveryExecutionMode = Literal["NO_AUTO_CUSTOMER_DELIVERY"]
WindowCompleteness = Literal["FULL_OBSERVED", "PARTIAL_OBSERVED", "NOT_YET_OBSERVED"]
CostCoverageStatus = Literal[
    "FULL_VERIFIED",
    "PARTIAL_VERIFIED",
    "NO_VERIFIED_COST",
    "NO_ATTRIBUTED_SALES",
]
CampaignForecastReadiness = Literal[
    "SCOPED_FORECAST_AVAILABLE",
    "INSUFFICIENT_CAMPAIGN_HISTORY",
]


def _clean_text(raw: str | None, max_len: int = 500) -> str | None:
    if raw is None:
        return None
    cleaned = _CTRL_RE.sub("", raw).strip()
    if not cleaned:
        return None
    if len(cleaned) > max_len:
        raise ValueError(f"Nội dung không được vượt quá {max_len} ký tự.")
    return cleaned


def normalize_promo_code(raw: str, *, max_len: int = 64, label: str = "Mã chương trình") -> str:
    cleaned = _CTRL_RE.sub("", raw).strip().upper()
    pattern = _COUPON_CODE_RE if max_len <= 48 else _CODE_RE
    if not pattern.fullmatch(cleaned):
        raise ValueError(
            f"{label} phải gồm 3–{max_len} ký tự chữ in hoa, chữ số, dấu gạch ngang (-) hoặc gạch dưới (_)."
        )
    return cleaned


class MarketingPermissionsContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    can_view: bool
    can_manage: bool


class MarketingLocationOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_code: str
    location_name: str
    location_type: str


class MarketingProductOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str
    external_product_id: str
    product_name: str
    category_name: str
    selling_price_vnd: str | None = None
    unit: str


class MarketingPriceListOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    price_list_id: str
    price_list_code: str
    price_list_name: str
    scope_type: str


class MarketingFilterOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    locations: list[MarketingLocationOption] = Field(default_factory=list)
    categories: list[str] = Field(default_factory=list)
    products: list[MarketingProductOption] = Field(default_factory=list)
    price_lists: list[MarketingPriceListOption] = Field(default_factory=list)
    customer_segments: list[dict[str, str]] = Field(default_factory=list)


class CampaignTargetInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_type: Literal["CATEGORY", "PRODUCT"]
    category_name: str | None = Field(default=None, max_length=120)
    product_id: str | None = Field(default=None, max_length=64)
    variant_id: str | None = Field(default=None, max_length=64)
    min_quantity: int = Field(default=1, ge=1, le=100_000)
    override_discount_value: Decimal | None = Field(default=None, ge=Decimal("0"))

    @field_validator("category_name", "product_id", "variant_id")
    @classmethod
    def _clean_opt(cls, v: str | None) -> str | None:
        return _clean_text(v, 120)

    @model_validator(mode="after")
    def _check_target_ref(self) -> CampaignTargetInput:
        if self.target_type == "CATEGORY":
            if not self.category_name:
                raise ValueError("Mục tiêu theo danh mục bắt buộc chọn tên danh mục.")
            self.product_id = None
            self.variant_id = None
        else:
            if not self.product_id:
                raise ValueError("Mục tiêu theo mặt hàng bắt buộc chọn mã sản phẩm.")
            self.category_name = None
        return self


class CampaignTargetView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_id: str
    target_type: Literal["CATEGORY", "PRODUCT"]
    category_name: str | None = None
    product_id: str | None = None
    external_product_id: str | None = None
    product_name: str | None = None
    variant_id: str | None = None
    variant_sku: str | None = None
    min_quantity: int
    override_discount_value: str | None = None


class CreateMarketingCampaignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    campaign_code: str = Field(min_length=3, max_length=64)
    campaign_name: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=500)
    campaign_type: CampaignType = "PERCENT_DISCOUNT"
    status: Literal["DRAFT", "SCHEDULED", "ACTIVE"] = "ACTIVE"
    start_date: date
    end_date: date
    discount_value: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    min_order_subtotal_vnd: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    max_discount_amount_vnd: Decimal | None = Field(default=None, gt=Decimal("0"))
    conflict_policy: ConflictPolicy = "BEST_DISCOUNT_WINS"
    priority_rank: int = Field(default=100, ge=1, le=1000)
    max_stack_discount_pct: Decimal = Field(default=Decimal("50.00"), gt=Decimal("0"), le=Decimal("100"))
    usage_limit_total: int | None = Field(default=None, ge=1, le=10_000_000)
    per_customer_limit: int | None = Field(default=None, ge=1, le=100_000)
    budget_cap_vnd: Decimal | None = Field(default=None, ge=Decimal("0"))
    fixed_campaign_cost_vnd: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    variable_cost_per_order_vnd: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    location_scope_mode: LocationScopeMode = "ALL_LOCATIONS"
    location_ids: list[str] = Field(default_factory=list, max_length=100)
    target_scope_mode: TargetScopeMode = "ALL_CATALOG"
    targets: list[CampaignTargetInput] = Field(default_factory=list, max_length=200)
    target_customer_segment: str | None = Field(default=None, max_length=32)
    exposure_channel: ExposureChannel = "IN_STORE_SIGNAGE"
    linked_price_list_id: str | None = Field(default=None, max_length=40)
    dispatch_customer_notifications: bool = False

    @field_validator("campaign_code")
    @classmethod
    def _val_code(cls, v: str) -> str:
        return normalize_promo_code(v, max_len=64, label="Mã chiến dịch")

    @field_validator("campaign_name")
    @classmethod
    def _val_name(cls, v: str) -> str:
        cleaned = _clean_text(v, 160)
        if not cleaned or len(cleaned) < 2:
            raise ValueError("Tên chiến dịch cần tối thiểu 2 ký tự.")
        return cleaned

    @field_validator("description")
    @classmethod
    def _val_desc(cls, v: str | None) -> str | None:
        return _clean_text(v, 500)

    @field_validator("target_customer_segment", "linked_price_list_id")
    @classmethod
    def _val_opt_code(cls, v: str | None) -> str | None:
        return _clean_text(v, 40)

    @model_validator(mode="after")
    def _validate_campaign(self) -> CreateMarketingCampaignRequest:
        if self.end_date < self.start_date:
            raise ValueError("Ngày kết thúc chiến dịch phải lớn hơn hoặc bằng ngày bắt đầu.")
        if self.campaign_type == "PERCENT_DISCOUNT" and self.discount_value > Decimal("100"):
            raise ValueError("Mức chiết khấu phần trăm không được vượt quá 100%.")
        if self.campaign_type in ("PERCENT_DISCOUNT", "FIXED_AMOUNT_DISCOUNT", "THRESHOLD_ORDER_DISCOUNT"):
            if self.discount_value <= Decimal("0"):
                raise ValueError("Giá trị ưu đãi giảm giá phải lớn hơn 0.")
        if self.campaign_type == "PRICE_LIST_PROMO" and not self.linked_price_list_id:
            raise ValueError("Chiến dịch theo bảng giá ưu đãi cần liên kết một bảng giá hiệu lực.")
        if self.location_scope_mode == "SELECTED_LOCATIONS" and not self.location_ids:
            raise ValueError("Vui lòng chọn ít nhất một cửa hàng áp dụng khi giới hạn theo điểm bán.")
        if self.target_scope_mode in ("CATEGORY", "PRODUCT") and not self.targets:
            raise ValueError("Vui lòng khai báo ít nhất một danh mục hoặc sản phẩm mục tiêu.")
        return self


class UpdateMarketingCampaignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    campaign_name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=500)
    start_date: date | None = None
    end_date: date | None = None
    discount_value: Decimal | None = Field(default=None, ge=Decimal("0"))
    min_order_subtotal_vnd: Decimal | None = Field(default=None, ge=Decimal("0"))
    max_discount_amount_vnd: Decimal | None = Field(default=None, gt=Decimal("0"))
    conflict_policy: ConflictPolicy | None = None
    priority_rank: int | None = Field(default=None, ge=1, le=1000)
    max_stack_discount_pct: Decimal | None = Field(default=None, gt=Decimal("0"), le=Decimal("100"))
    usage_limit_total: int | None = Field(default=None, ge=1, le=10_000_000)
    per_customer_limit: int | None = Field(default=None, ge=1, le=100_000)
    budget_cap_vnd: Decimal | None = Field(default=None, ge=Decimal("0"))
    fixed_campaign_cost_vnd: Decimal | None = Field(default=None, ge=Decimal("0"))
    variable_cost_per_order_vnd: Decimal | None = Field(default=None, ge=Decimal("0"))
    location_scope_mode: LocationScopeMode | None = None
    location_ids: list[str] | None = Field(default=None, max_length=100)
    target_scope_mode: TargetScopeMode | None = None
    targets: list[CampaignTargetInput] | None = Field(default=None, max_length=200)
    target_customer_segment: str | None = Field(default=None, max_length=32)
    exposure_channel: ExposureChannel | None = None
    linked_price_list_id: str | None = Field(default=None, max_length=40)

    @field_validator("campaign_name")
    @classmethod
    def _clean_opt_name(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = _clean_text(v, 160)
        if not cleaned or len(cleaned) < 2:
            raise ValueError("Tên chiến dịch cần tối thiểu 2 ký tự.")
        return cleaned

    @field_validator("description")
    @classmethod
    def _clean_opt_desc(cls, v: str | None) -> str | None:
        return _clean_text(v, 500)


class TransitionCampaignStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_status: CampaignStatus
    reason_note: str | None = Field(default=None, max_length=300)
    dispatch_customer_notifications: bool = False

    @field_validator("reason_note")
    @classmethod
    def _clean_reason(cls, v: str | None) -> str | None:
        return _clean_text(v, 300)


class CreateMarketingCouponRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    coupon_code: str = Field(min_length=3, max_length=48)
    coupon_label: str | None = Field(default=None, max_length=160)
    min_order_subtotal_vnd: Decimal | None = Field(default=None, ge=Decimal("0"))
    max_redemptions: int | None = Field(default=None, ge=1, le=10_000_000)
    per_customer_limit: int | None = Field(default=None, ge=1, le=100_000)

    @field_validator("coupon_code")
    @classmethod
    def _val_coupon(cls, v: str) -> str:
        return normalize_promo_code(v, max_len=48, label="Mã ưu đãi")

    @field_validator("coupon_label")
    @classmethod
    def _val_lbl(cls, v: str | None) -> str | None:
        return _clean_text(v, 160)


class UpdateMarketingCouponRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: CouponStatus | None = None
    coupon_label: str | None = Field(default=None, max_length=160)
    min_order_subtotal_vnd: Decimal | None = Field(default=None, ge=Decimal("0"))
    max_redemptions: int | None = Field(default=None, ge=1, le=10_000_000)
    per_customer_limit: int | None = Field(default=None, ge=1, le=100_000)

    @field_validator("coupon_label")
    @classmethod
    def _val_lbl(cls, v: str | None) -> str | None:
        return _clean_text(v, 160)


class MarketingCouponItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    coupon_id: str
    campaign_id: str
    campaign_code: str
    campaign_name: str
    coupon_code: str
    coupon_label: str | None = None
    status: CouponStatus
    min_order_subtotal_vnd: str | None = None
    max_redemptions: int | None = None
    redeemed_count: int
    remaining_redemptions: int | None = None
    per_customer_limit: int | None = None
    created_at: datetime


class DiscountPreviewLineInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=1, max_length=120)
    variant_id: str | None = Field(default=None, max_length=64)
    quantity: int = Field(ge=1, le=100_000)
    unit_price_override_vnd: Decimal | None = Field(default=None, ge=Decimal("0"))

    @field_validator("product_id", "variant_id")
    @classmethod
    def _clean_ref(cls, v: str | None) -> str | None:
        return _clean_text(v, 120)


class DiscountPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str = Field(min_length=1, max_length=64)
    sale_date: date
    promo_codes: list[str] = Field(default_factory=list, max_length=20)
    include_auto_active_campaigns: bool = True
    external_customer_ref: str | None = Field(default=None, max_length=64)
    stacking_override_mode: ConflictPolicy | None = None
    lines: list[DiscountPreviewLineInput] = Field(min_length=1, max_length=100)

    @field_validator("location_id", "external_customer_ref")
    @classmethod
    def _clean_str(cls, v: str | None) -> str | None:
        return _clean_text(v, 64)

    @field_validator("promo_codes")
    @classmethod
    def _clean_codes(cls, codes: list[str]) -> list[str]:
        out: list[str] = []
        for raw in codes:
            c = _CTRL_RE.sub("", raw).strip().upper()
            if c and c not in out:
                out.append(c)
        return out


class CandidateRuleEvaluationItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    campaign_id: str
    campaign_code: str
    campaign_name: str
    matched_coupon_code: str | None = None
    campaign_type: CampaignType
    conflict_policy: ConflictPolicy
    priority_rank: int
    outcome: Literal["APPLIED", "SUPERSEDED_CONFLICT", "INELIGIBLE"]
    candidate_discount_vnd: str
    applied_discount_vnd: str
    reason_vi: str


class DiscountPreviewLineResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    line_number: int
    product_id: str
    external_product_id: str
    product_name: str
    category_name: str
    quantity: int
    catalog_unit_price_vnd: str
    effective_unit_price_vnd: str
    price_source: str
    gross_line_amount_vnd: str
    allocated_discount_vnd: str
    net_line_amount_vnd: str
    applied_campaign_codes: list[str] = Field(default_factory=list)


class DiscountPreviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    currency: str = "VND"
    rounding_policy: str = "VND_INTEGER_HALF_UP"
    location_id: str
    location_name: str
    sale_date: date
    customer_segment_code: str | None = None
    effective_conflict_policy: ConflictPolicy
    gross_subtotal_vnd: str
    total_discount_vnd: str
    net_subtotal_vnd: str
    effective_discount_pct: float
    non_negative_floor_enforced: bool
    discount_capped_by_cap_or_floor: bool
    recommended_pos_campaign_code: str | None = None
    recommended_order_discount_vnd: str
    applied_campaign_codes: list[str] = Field(default_factory=list)
    evaluations: list[CandidateRuleEvaluationItem] = Field(default_factory=list)
    lines: list[DiscountPreviewLineResult] = Field(default_factory=list)
    operational_write_executed: bool = False
    policy_note_vi: str


class CampaignWindowMetricSlice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    window_code: Literal["BEFORE", "DURING", "AFTER"]
    window_label_vi: str
    start_date: date
    end_date: date
    window_days: int
    observed_days: int
    completeness: WindowCompleteness
    exposed_scope_orders: int
    exposed_scope_units: int
    exposed_scope_net_revenue_after_returns_vnd: str
    attributed_orders: int
    attributed_units: int
    attributed_gross_subtotal_vnd: str
    attributed_discount_vnd: str
    attributed_returns_reversed_vnd: str
    attributed_net_revenue_after_returns_vnd: str
    daily_avg_exposed_net_revenue_vnd: str | None = None
    redemption_rate_pct: float | None = None


class CampaignDailySeriesPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    obs_date: date
    window_code: Literal["BEFORE", "DURING", "AFTER"]
    exposed_net_revenue_after_returns_vnd: int
    attributed_net_revenue_after_returns_vnd: int
    attributed_discount_vnd: int
    exposed_orders: int
    attributed_orders: int


class CampaignProfitabilitySummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cost_coverage_status: CostCoverageStatus
    cost_coverage_revenue_pct: float | None = None
    attributed_gross_subtotal_vnd: str
    attributed_discount_given_vnd: str
    attributed_returns_reversed_vnd: str
    attributed_net_revenue_after_returns_vnd: str
    returned_orders_count: int
    return_rate_pct: float | None = None
    verified_scope_net_revenue_vnd: str
    verified_scope_cogs_after_returns_vnd: str | None = None
    verified_scope_gross_profit_vnd: str | None = None
    unverified_cost_net_revenue_vnd: str
    fixed_campaign_cost_vnd: str
    variable_redemption_cost_vnd: str
    total_campaign_cost_vnd: str
    total_gross_profit_after_returns_vnd: str | None = None
    net_campaign_contribution_vnd: str | None = None
    cost_note_vi: str


class CampaignCohortRepeatSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["OBSERVED", "ANONYMOUS_ONLY_ABSTAINED", "POST_WINDOW_PENDING"]
    attributed_orders_total: int
    attributed_identified_orders: int
    attributed_anonymous_orders: int
    identified_customers_acquired_or_engaged: int
    new_to_brand_customers_count: int
    existing_customers_count: int
    repeat_within_30d_customers_count: int | None = None
    repeat_within_30d_rate_pct: float | None = None
    cohort_note_vi: str


class CampaignDemandForecastSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    readiness_status: CampaignForecastReadiness
    scope_label_vi: str
    horizon_days: int = 7
    projected_scope_baseline_revenue_7d_vnd: str | None = None
    completed_campaigns_in_scope_count: int
    is_causal_campaign_uplift_forecast: bool = False
    readiness_note_vi: str


class CampaignAttributedOrderItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attribution_id: str
    order_code: str
    order_origin: Literal["OPERATIONAL_POS", "HISTORICAL_IMPORT"]
    order_date: date
    location_name: str
    matched_code: str
    attribution_source: str
    gross_subtotal_vnd: str
    attributed_discount_vnd: str
    returned_revenue_vnd: str
    net_revenue_after_returns_vnd: str
    customer_mode_label_vi: str


class MarketingCampaignEventView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    campaign_id: str | None = None
    event_type: str
    summary_vi: str
    actor_display_name: str
    created_at: datetime


class MarketingCampaignSummaryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    campaign_id: str
    campaign_code: str
    campaign_name: str
    description: str | None = None
    campaign_type: CampaignType
    status: CampaignStatus
    start_date: date
    end_date: date
    window_days: int
    discount_value: str
    min_order_subtotal_vnd: str
    max_discount_amount_vnd: str | None = None
    conflict_policy: ConflictPolicy
    priority_rank: int
    max_stack_discount_pct: str
    usage_limit_total: int | None = None
    redeemed_orders_count: int
    per_customer_limit: int | None = None
    budget_cap_vnd: str | None = None
    fixed_campaign_cost_vnd: str
    variable_cost_per_order_vnd: str
    location_scope_mode: LocationScopeMode
    location_ids: list[str] = Field(default_factory=list)
    location_names: list[str] = Field(default_factory=list)
    target_scope_mode: TargetScopeMode
    target_summary_vi: str
    target_customer_segment: str | None = None
    exposure_channel: ExposureChannel
    linked_price_list_id: str | None = None
    linked_price_list_name: str | None = None
    coupons_count: int
    exposed_scope_orders_during: int
    attributed_orders_during: int
    redemption_rate_pct: float | None = None
    attributed_discount_vnd: str
    attributed_net_revenue_after_returns_vnd: str
    total_campaign_cost_vnd: str
    cost_coverage_status: CostCoverageStatus
    net_campaign_contribution_vnd: str | None = None
    observational_during_vs_before_pct: float | None = None
    delivery_execution_mode: DeliveryExecutionMode = "NO_AUTO_CUSTOMER_DELIVERY"
    attribution_mode: AttributionMode = "OBSERVATIONAL_BEFORE_DURING_AFTER_ONLY"
    is_causal_uplift: bool = False
    data_classification: DataClassification = "DEMO_SYNTHETIC_DATA"
    created_at: datetime
    updated_at: datetime


class MarketingCampaignDetailResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    campaign: MarketingCampaignSummaryItem
    targets: list[CampaignTargetView] = Field(default_factory=list)
    coupons: list[MarketingCouponItem] = Field(default_factory=list)
    windows: list[CampaignWindowMetricSlice] = Field(default_factory=list)
    daily_series: list[CampaignDailySeriesPoint] = Field(default_factory=list)
    profitability: CampaignProfitabilitySummary
    cohort_repeat: CampaignCohortRepeatSummary
    demand_forecast: CampaignDemandForecastSummary
    attributed_orders: list[CampaignAttributedOrderItem] = Field(default_factory=list)
    events: list[MarketingCampaignEventView] = Field(default_factory=list)
    methodology_notice_vi: str
    outbound_safety_notice_vi: str


class MarketingOverviewSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    currency: str = "VND"
    as_of_date: date | None = None
    window_days: int = 90
    total_campaigns_count: int
    active_campaigns_count: int
    scheduled_campaigns_count: int
    ended_campaigns_count: int
    active_coupons_count: int
    exposed_scope_orders_in_window: int
    attributed_orders_in_window: int
    redemption_rate_pct: float | None = None
    total_discount_given_vnd: str
    attributed_net_revenue_after_returns_vnd: str
    total_campaign_cost_vnd: str
    cost_coverage_status: CostCoverageStatus
    verified_net_contribution_vnd: str | None = None
    top_campaigns: list[MarketingCampaignSummaryItem] = Field(default_factory=list)
    attribution_mode: AttributionMode = "OBSERVATIONAL_BEFORE_DURING_AFTER_ONLY"
    is_causal_uplift: bool = False
    delivery_execution_mode: DeliveryExecutionMode = "NO_AUTO_CUSTOMER_DELIVERY"
    methodology_note_vi: str
    data_classification: DataClassification = "DEMO_SYNTHETIC_DATA"
    is_demo: bool = True


class MarketingWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    currency: str = "VND"
    as_of_date: date | None = None
    permissions: MarketingPermissionsContext
    overview: MarketingOverviewSummaryResponse
    campaigns: list[MarketingCampaignSummaryItem] = Field(default_factory=list)
    coupons: list[MarketingCouponItem] = Field(default_factory=list)
    filter_options: MarketingFilterOptions
    recent_events: list[MarketingCampaignEventView] = Field(default_factory=list)
    methodology_notice_vi: str
    outbound_safety_notice_vi: str
    data_classification: DataClassification = "DEMO_SYNTHETIC_DATA"
    is_demo: bool = True


class MarketingPriceAllocationFactRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fact_date: date
    location_id: str | None = None
    location_name: str
    product_id: str
    external_product_id: str
    product_name: str
    category_name: str
    catalog_base_price_vnd: str | None = None
    effective_list_price_vnd: str | None = None
    price_audit_changed_on_day: bool
    realized_avg_unit_price_vnd: str
    gross_subtotal_vnd: str
    allocated_discount_vnd: str
    effective_discount_depth_pct: float
    active_campaign_codes: list[str] = Field(default_factory=list)
    attributed_orders_count: int
    unattributed_orders_count: int
    attributed_units_sold: int
    unattributed_units_sold: int
    returned_units_count: int
    net_revenue_after_returns_vnd: str
    verified_unit_cost_vnd: str | None = None
    cost_coverage_status: Literal["FULL_VERIFIED", "PARTIAL_VERIFIED", "NO_VERIFIED_COST"]


class MarketingResearchFactsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    currency: str = "VND"
    start_date: date | None = None
    end_date: date | None = None
    total_rows: int
    price_audit_events_count: int
    rows: list[MarketingPriceAllocationFactRow] = Field(default_factory=list)
    leakage_guard_note_vi: str
    downstream_consumer_note_vi: str
    data_classification: DataClassification = "DEMO_SYNTHETIC_DATA"


class ImportMarketingAttributionsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    csv_text: str = Field(min_length=10, max_length=2_000_000)
    provenance_note: str = Field(min_length=5, max_length=300)
    data_classification: Literal["DEMO_SYNTHETIC_DATA", "EXTERNAL_RESEARCH_DATA", "REAL_DATA"] = (
        "DEMO_SYNTHETIC_DATA"
    )

    @field_validator("provenance_note")
    @classmethod
    def _val_prov(cls, v: str) -> str:
        cleaned = _clean_text(v, 300)
        if not cleaned or len(cleaned) < 5:
            raise ValueError("Ghi chú nguồn gốc dữ liệu cần tối thiểu 5 ký tự.")
        return cleaned


class ImportMarketingAttributionsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    imported_count: int
    skipped_duplicate_count: int
    rejected_count: int
    rejected_reasons: list[str] = Field(default_factory=list)
    data_classification: DataClassification
