"""Strict Pydantic schemas for Market Basket Association Rules, Cross/Up-Sell, Personalized Ranking & Temporal Top-K Evaluation (RECOMMEND-63)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.data_pipeline.schemas import DataClassification

_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

RecommendationMode = Literal[
    "BASKET_CROSS_SELL",
    "BASKET_UP_SELL",
    "PERSONALIZED_HYBRID",
    "COLD_START_FALLBACK",
]

PersonalizedStrategy = Literal[
    "HYBRID_MMR",
    "COLLABORATIVE_ITEM_KNN",
    "CONTENT_AFFINITY",
    "POPULARITY_BASELINE",
]

FeedbackVerdict = Literal["HELPFUL", "NOT_RELEVANT", "DO_NOT_PAIR"]
MerchandisingRuleType = Literal["BLOCK_PAIR", "BOOST_PAIR"]
MerchandisingRuleStatus = Literal["ACTIVE", "DISABLED"]
InStockStatus = Literal["IN_STOCK", "OUT_OF_STOCK", "UNTRACKED_LEDGER"]
EvalScopeType = Literal["BASKET_ANONYMOUS_SAFE", "CUSTOMER_PERSONALIZED"]
EvalReadinessStatus = Literal["READY", "INSUFFICIENT_DATA"]


def _clean_str(raw: str, *, max_len: int = 160, field_label: str = "Giá trị") -> str:
    if not isinstance(raw, str):
        raise ValueError(f"{field_label} không hợp lệ.")
    cleaned = _CTRL_RE.sub("", raw).strip()
    if not cleaned:
        raise ValueError(f"{field_label} không được để trống.")
    if len(cleaned) > max_len:
        raise ValueError(f"{field_label} không được vượt quá {max_len} ký tự.")
    return cleaned


def _clean_opt_str(raw: str | None, *, max_len: int = 300) -> str | None:
    if raw is None:
        return None
    if not isinstance(raw, str):
        raise ValueError("Chuỗi văn bản không hợp lệ.")
    cleaned = _CTRL_RE.sub("", raw).strip()
    if not cleaned:
        return None
    if len(cleaned) > max_len:
        raise ValueError(f"Chuỗi văn bản không được vượt quá {max_len} ký tự.")
    return cleaned


def _parse_decimal(raw: object, *, label: str) -> Decimal:
    if isinstance(raw, (bool, float)):
        raise ValueError(f"{label} phải là chuỗi thập phân hoặc số nguyên chính xác (không nhận float/bool).")
    try:
        dec = Decimal(str(raw).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{label} không hợp lệ.") from exc
    if not dec.is_finite():
        raise ValueError(f"{label} phải là số hữu hạn.")
    return dec


class RecommenderPermissionsPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    can_view: bool
    can_manage: bool
    can_operate_sales: bool


class RecommenderPolicyPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: str
    source_namespace: str
    min_pair_support_count: int
    min_confidence: str
    min_lift: str
    upsell_min_price_ratio: str
    upsell_max_price_ratio: str
    default_top_k: int
    mmr_diversity_lambda: str
    exclude_out_of_stock: bool
    lookback_days: int
    updated_at: datetime | None = None


class UpdateRecommenderPolicyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_pair_support_count: int = Field(ge=1, le=1000)
    min_confidence: str = Field(min_length=1, max_length=16)
    min_lift: str = Field(min_length=1, max_length=16)
    upsell_min_price_ratio: str = Field(min_length=1, max_length=16)
    upsell_max_price_ratio: str = Field(min_length=1, max_length=16)
    default_top_k: int = Field(ge=1, le=20)
    mmr_diversity_lambda: str = Field(min_length=1, max_length=16)
    exclude_out_of_stock: bool = True
    lookback_days: int = Field(ge=30, le=730)

    @model_validator(mode="after")
    def _validate_policy_bounds(self) -> UpdateRecommenderPolicyRequest:
        conf = _parse_decimal(self.min_confidence, label="Độ tin cậy tối thiểu")
        lift = _parse_decimal(self.min_lift, label="Hệ số đồng xuất hiện tối thiểu")
        u_min = _parse_decimal(self.upsell_min_price_ratio, label="Tỷ lệ giá gợi ý nâng cấp tối thiểu")
        u_max = _parse_decimal(self.upsell_max_price_ratio, label="Tỷ lệ giá gợi ý nâng cấp tối đa")
        mmr = _parse_decimal(self.mmr_diversity_lambda, label="Hệ số cân bằng đa dạng danh mục")

        if conf <= Decimal("0") or conf > Decimal("1"):
            raise ValueError("Độ tin cậy tối thiểu phải nằm trong khoảng (0, 1].")
        if lift < Decimal("0.1") or lift > Decimal("100"):
            raise ValueError("Hệ số đồng xuất hiện tối thiểu phải nằm trong khoảng [0.1, 100].")
        if u_min <= Decimal("1.00") or u_max < u_min or u_max > Decimal("10.00"):
            raise ValueError("Khoảng tỷ lệ giá nâng cấp phải lớn hơn 1.00 và tối đa 10.00.")
        if mmr < Decimal("0") or mmr > Decimal("1"):
            raise ValueError("Hệ số đa dạng danh mục phải nằm trong đoạn [0, 1].")
        return self


class RecommenderLocationOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_code: str
    location_name: str


class RecommenderCatalogProductOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str
    external_product_id: str
    product_name: str
    category: str
    unit: str
    selling_price_vnd: str
    in_stock_status: InStockStatus
    sellable_qty: int | None = None
    active_campaign_badge_vi: str | None = None
    orders_count_in_window: int = 0


class RecommenderCustomerOption(BaseModel):
    """Strictly PII-free customer option for testing/operating personalized suggestions."""

    model_config = ConfigDict(extra="forbid")

    customer_id: str
    customer_code: str
    privacy_status: str
    consent_status: str
    is_personalization_allowed: bool
    orders_count: int
    distinct_products_count: int


class BasketAssociationRuleItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_rank: int
    anchor_product_id: str
    anchor_external_product_id: str
    anchor_product_name: str
    anchor_category: str
    anchor_selling_price_vnd: str
    recommended_product_id: str
    recommended_external_product_id: str
    recommended_product_name: str
    recommended_category: str
    recommended_unit: str
    recommended_selling_price_vnd: str
    recommended_sellable_qty: int | None = None
    in_stock_status: InStockStatus
    active_campaign_badge_vi: str | None = None
    pair_orders_count: int
    anchor_orders_count: int
    target_orders_count: int
    total_baskets_count: int
    support_pct: str
    confidence_pct: str
    lift_ratio: str
    is_cross_category: bool
    merchandising_flag: Literal["NONE", "BOOSTED", "BLOCKED"] = "NONE"
    catalog_deep_link: str
    explanation_vi: str


class ProductSuggestionCard(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rank: int
    recommendation_mode: Literal["BASKET_CROSS_SELL", "COLD_START_FALLBACK"]
    product_id: str
    external_product_id: str
    product_name: str
    category: str
    unit: str
    selling_price_vnd: str
    in_stock_status: InStockStatus
    sellable_qty: int | None = None
    active_campaign_badge_vi: str | None = None
    matched_anchor_external_id: str | None = None
    matched_anchor_name: str | None = None
    pair_orders_count: int
    support_pct: str | None = None
    confidence_pct: str | None = None
    lift_ratio: str | None = None
    relevance_score: str
    mmr_final_score: str
    merchandising_boosted: bool = False
    helpful_feedback_count: int = 0
    catalog_deep_link: str
    explanation_vi: str


class UpsellSuggestionCard(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rank: int
    recommendation_mode: Literal["BASKET_UP_SELL"] = "BASKET_UP_SELL"
    anchor_product_id: str
    anchor_external_product_id: str
    anchor_product_name: str
    anchor_selling_price_vnd: str
    product_id: str
    external_product_id: str
    product_name: str
    category: str
    unit: str
    selling_price_vnd: str
    price_delta_vnd: str
    price_ratio: str
    target_orders_count: int
    in_stock_status: InStockStatus
    sellable_qty: int | None = None
    active_campaign_badge_vi: str | None = None
    catalog_deep_link: str
    explanation_vi: str


class BasketSuggestionsRequest(BaseModel):
    """Basket suggestion query — works for 100% anonymous carts without any customer ID."""

    model_config = ConfigDict(extra="forbid")

    cart_product_ids: list[str] = Field(min_length=1, max_length=20)
    location_id: str | None = Field(default=None, max_length=40)
    as_of_date: date | None = None
    top_k: int | None = Field(default=None, ge=1, le=15)
    include_upsell: bool = True

    @field_validator("cart_product_ids")
    @classmethod
    def _clean_cart_ids(cls, raw_ids: list[str]) -> list[str]:
        cleaned: list[str] = []
        for pid in raw_ids:
            val = _clean_str(pid, max_len=64, field_label="Mã sản phẩm trong giỏ")
            if val not in cleaned:
                cleaned.append(val)
        if not cleaned:
            raise ValueError("Giỏ hàng cần tối thiểu 1 sản phẩm hợp lệ.")
        return cleaned

    @field_validator("location_id")
    @classmethod
    def _clean_loc(cls, val: str | None) -> str | None:
        return _clean_opt_str(val, max_len=40)


class BasketSuggestionsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    data_classification: DataClassification
    is_demo: bool
    currency: str = "VND"
    as_of_date: date | None = None
    location_id: str | None = None
    location_label_vi: str
    customer_id_required: Literal[False] = False
    execution_mode: Literal["SUGGESTION_ONLY_NO_AUTO_TRANSACTION"] = "SUGGESTION_ONLY_NO_AUTO_TRANSACTION"
    is_causal_lift: Literal[False] = False
    total_baskets_analyzed: int
    multi_item_baskets_count: int
    cold_start_triggered: bool
    suppressed_by_rules_count: int
    category_diversity_pct: str
    anchor_items: list[RecommenderCatalogProductOption]
    cross_sell_items: list[ProductSuggestionCard]
    upsell_items: list[UpsellSuggestionCard]
    methodology_note_vi: str


class PersonalizedSuggestionsRequest(BaseModel):
    """Personalized suggestion query — strictly requires a valid consenting customer ID."""

    model_config = ConfigDict(extra="forbid")

    customer_id: str | None = Field(default=None, max_length=64)
    strategy: PersonalizedStrategy = "HYBRID_MMR"
    exclude_already_purchased: bool = True
    cart_product_ids: list[str] = Field(default_factory=list, max_length=20)
    location_id: str | None = Field(default=None, max_length=40)
    as_of_date: date | None = None
    top_k: int | None = Field(default=None, ge=1, le=15)

    @field_validator("customer_id")
    @classmethod
    def _clean_cust_id(cls, val: str | None) -> str | None:
        return _clean_opt_str(val, max_len=64)

    @field_validator("location_id")
    @classmethod
    def _clean_loc_id(cls, val: str | None) -> str | None:
        return _clean_opt_str(val, max_len=40)

    @field_validator("cart_product_ids")
    @classmethod
    def _clean_opt_cart(cls, raw_ids: list[str]) -> list[str]:
        out: list[str] = []
        for pid in raw_ids:
            val = _clean_str(pid, max_len=64, field_label="Mã sản phẩm")
            if val not in out:
                out.append(val)
        return out


class PersonalizedSuggestionCard(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rank: int
    recommendation_mode: Literal["PERSONALIZED_HYBRID", "COLD_START_FALLBACK"]
    product_id: str
    external_product_id: str
    product_name: str
    category: str
    unit: str
    selling_price_vnd: str
    in_stock_status: InStockStatus
    sellable_qty: int | None = None
    active_campaign_badge_vi: str | None = None
    already_purchased_before: bool
    collaborative_score: str
    content_affinity_score: str
    popularity_score: str
    mmr_final_score: str
    catalog_deep_link: str
    explanation_vi: str


class PersonalizedSuggestionsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    data_classification: DataClassification
    is_demo: bool
    currency: str = "VND"
    as_of_date: date | None = None
    location_id: str | None = None
    location_label_vi: str
    customer_id: str
    customer_code: str
    consent_status: str
    historical_orders_count: int
    distinct_products_bought: int
    top_historical_categories: list[str]
    cold_start_status: Literal["WARM_HISTORY", "COLD_START_POPULAR_DIVERSIFIED"]
    selected_strategy: PersonalizedStrategy
    exclude_already_purchased: bool
    execution_mode: Literal["SUGGESTION_ONLY_NO_AUTO_TRANSACTION"] = "SUGGESTION_ONLY_NO_AUTO_TRANSACTION"
    pii_exposed_to_ranker: Literal[False] = False
    category_diversity_pct: str
    items: list[PersonalizedSuggestionCard]
    methodology_note_vi: str


class CandidateEvalMetricsItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_code: str
    model_label_vi: str
    is_baseline: bool
    is_champion: bool
    evaluated_cases: int
    precision_at_k_pct: str
    recall_at_k_pct: str
    hit_rate_at_k_pct: str
    ndcg_at_k_pct: str
    catalog_coverage_pct: str
    avg_category_diversity_pct: str


class RecommenderEvalRunPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    eval_run_id: str
    eval_scope: EvalScopeType
    eval_protocol: Literal["TEMPORAL_CHRONOLOGICAL_SPLIT_V1"] = "TEMPORAL_CHRONOLOGICAL_SPLIT_V1"
    eval_status: EvalReadinessStatus
    top_k: int
    cutoff_date: date | None = None
    train_start_date: date | None = None
    train_end_date: date | None = None
    test_start_date: date | None = None
    test_end_date: date | None = None
    train_orders_count: int
    test_cases_count: int
    catalog_size: int
    leakage_check_passed: bool = True
    online_ctr_status: Literal["NOT_TRACKED_NO_STOREFRONT_TELEMETRY"] = "NOT_TRACKED_NO_STOREFRONT_TELEMETRY"
    online_conversion_lift_status: Literal["NOT_CLAIMED_OFFLINE_EVAL_ONLY"] = "NOT_CLAIMED_OFFLINE_EVAL_ONLY"
    champion_model_code: str | None = None
    champion_model_label_vi: str | None = None
    candidates: list[CandidateEvalMetricsItem]
    note_vi: str
    created_at: datetime | None = None


class TriggerRecommenderEvalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str | None = Field(default=None, max_length=40)
    top_k: int = Field(default=5, ge=1, le=20)
    as_of_date: date | None = None

    @field_validator("location_id")
    @classmethod
    def _clean_eval_loc(cls, val: str | None) -> str | None:
        return _clean_opt_str(val, max_len=40)


class RecommenderEvaluationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    data_classification: DataClassification
    is_demo: bool
    location_id: str | None = None
    location_label_vi: str
    top_k: int
    online_ctr_status: Literal["NOT_TRACKED_NO_STOREFRONT_TELEMETRY"] = "NOT_TRACKED_NO_STOREFRONT_TELEMETRY"
    online_conversion_lift_status: Literal["NOT_CLAIMED_OFFLINE_EVAL_ONLY"] = "NOT_CLAIMED_OFFLINE_EVAL_ONLY"
    basket_temporal_eval: RecommenderEvalRunPublic
    personalized_temporal_eval: RecommenderEvalRunPublic
    recent_runs: list[RecommenderEvalRunPublic]


class CreateMerchandisingRuleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    anchor_product_id: str = Field(min_length=1, max_length=64)
    target_product_id: str = Field(min_length=1, max_length=64)
    rule_type: MerchandisingRuleType
    reason_note: str | None = Field(default=None, max_length=300)

    @field_validator("anchor_product_id", "target_product_id")
    @classmethod
    def _clean_prod_id(cls, val: str) -> str:
        return _clean_str(val, max_len=64, field_label="Mã sản phẩm")

    @field_validator("reason_note")
    @classmethod
    def _clean_rule_note(cls, val: str | None) -> str | None:
        return _clean_opt_str(val, max_len=300)


class UpdateMerchandisingRuleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_type: MerchandisingRuleType | None = None
    status: MerchandisingRuleStatus | None = None
    reason_note: str | None = Field(default=None, max_length=300)

    @field_validator("reason_note")
    @classmethod
    def _clean_upd_note(cls, val: str | None) -> str | None:
        return _clean_opt_str(val, max_len=300)

    @model_validator(mode="after")
    def _require_any_change(self) -> UpdateMerchandisingRuleRequest:
        if self.rule_type is None and self.status is None and self.reason_note is None:
            raise ValueError("Cần cung cấp ít nhất một thông tin cập nhật quy tắc.")
        return self


class MerchandisingRulePublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_id: str
    anchor_product_id: str
    anchor_external_product_id: str
    anchor_product_name: str
    target_product_id: str
    target_external_product_id: str
    target_product_name: str
    rule_type: MerchandisingRuleType
    status: MerchandisingRuleStatus
    reason_note: str | None = None
    created_by_display_name: str
    updated_at: datetime


class SubmitRecommenderFeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recommendation_mode: RecommendationMode
    anchor_external_product_id: str | None = Field(default=None, max_length=64)
    recommended_external_product_id: str = Field(min_length=1, max_length=64)
    customer_id: str | None = Field(default=None, max_length=64)
    location_id: str | None = Field(default=None, max_length=40)
    verdict: FeedbackVerdict
    reason_note: str | None = Field(default=None, max_length=400)

    @field_validator("recommended_external_product_id")
    @classmethod
    def _clean_rec_ext(cls, val: str) -> str:
        return _clean_str(val, max_len=64, field_label="Mã sản phẩm được gợi ý")

    @field_validator("anchor_external_product_id", "customer_id")
    @classmethod
    def _clean_opt_ids(cls, val: str | None) -> str | None:
        return _clean_opt_str(val, max_len=64)

    @field_validator("location_id")
    @classmethod
    def _clean_fb_loc(cls, val: str | None) -> str | None:
        return _clean_opt_str(val, max_len=40)

    @field_validator("reason_note")
    @classmethod
    def _clean_fb_note(cls, val: str | None) -> str | None:
        return _clean_opt_str(val, max_len=400)


class RecommenderFeedbackPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    feedback_id: str
    recommendation_mode: RecommendationMode
    anchor_external_product_id: str | None = None
    anchor_product_name: str | None = None
    recommended_external_product_id: str
    recommended_product_name: str
    customer_code: str | None = None
    verdict: FeedbackVerdict
    reason_note: str | None = None
    actor_display_name: str
    created_at: datetime


class ProductRecommenderOverviewSummaryResponse(BaseModel):
    """Lightweight scope-aware overview summary for Dashboard widget `product_recommendations` (0 passive AI calls)."""

    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    data_classification: DataClassification
    is_demo: bool
    currency: str = "VND"
    as_of_date: date | None = None
    location_id: str | None = None
    location_label_vi: str
    execution_mode: Literal["SUGGESTION_ONLY_NO_AUTO_TRANSACTION"] = "SUGGESTION_ONLY_NO_AUTO_TRANSACTION"
    is_causal_lift: Literal[False] = False
    online_ctr_status: Literal["NOT_TRACKED_NO_STOREFRONT_TELEMETRY"] = "NOT_TRACKED_NO_STOREFRONT_TELEMETRY"
    total_orders_in_window: int
    multi_item_baskets_count: int
    multi_item_basket_share_pct: str | None = None
    active_association_rules_count: int
    active_catalog_products_count: int
    consenting_customers_count: int
    personalization_readiness_status: Literal["READY", "ANONYMOUS_BASKET_ONLY"]
    helpful_feedback_count: int
    suppressed_pairs_count: int
    basket_eval_status: EvalReadinessStatus
    basket_champion_label_vi: str | None = None
    basket_hit_rate_at_5_pct: str | None = None
    basket_ndcg_at_5_pct: str | None = None
    top_pairs: list[BasketAssociationRuleItem]


class ProductRecommenderWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    data_classification: DataClassification
    is_demo: bool
    currency: str = "VND"
    as_of_date: date | None = None
    location_id: str | None = None
    location_label_vi: str
    execution_mode: Literal["SUGGESTION_ONLY_NO_AUTO_TRANSACTION"] = "SUGGESTION_ONLY_NO_AUTO_TRANSACTION"
    is_causal_lift: Literal[False] = False
    online_ctr_status: Literal["NOT_TRACKED_NO_STOREFRONT_TELEMETRY"] = "NOT_TRACKED_NO_STOREFRONT_TELEMETRY"
    online_conversion_lift_status: Literal["NOT_CLAIMED_OFFLINE_EVAL_ONLY"] = "NOT_CLAIMED_OFFLINE_EVAL_ONLY"
    permissions: RecommenderPermissionsPublic
    policy: RecommenderPolicyPublic
    overview: ProductRecommenderOverviewSummaryResponse
    top_association_rules: list[BasketAssociationRuleItem]
    merchandising_rules: list[MerchandisingRulePublic]
    recent_feedback: list[RecommenderFeedbackPublic]
    latest_basket_eval: RecommenderEvalRunPublic
    latest_personalized_eval: RecommenderEvalRunPublic
    filter_options: RecommenderFilterOptions


class RecommenderFilterOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    locations: list[RecommenderLocationOption]
    categories: list[str]
    products: list[RecommenderCatalogProductOption]
    eligible_customers: list[RecommenderCustomerOption]


ProductRecommenderWorkspaceResponse.model_rebuild()
