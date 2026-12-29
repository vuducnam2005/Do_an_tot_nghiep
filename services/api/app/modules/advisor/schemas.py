"""Strict Pydantic v2 schemas for Business Advisor endpoints (/api/v1/advisor/*)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.ai.conversational_schemas import AssistantCitationItem
from app.modules.analytics.dashboard_schemas import DashboardBranchOptionItem
from app.modules.analytics.schemas import DateRange
from app.modules.inventory.lot_schemas import ExpiryBucketSummaryItem, InventoryLotItem
from app.modules.metrics.schemas import MetricCompareMode, MetricGrain
from app.modules.products.profitability import CostVisibility, MarginBand
from app.modules.recommendations.decision_schemas import DecisionProposalType

ADVISOR_RULE_VERSION = "advisor-rules-v1.0"

AdvisorTabKey = Literal["overview", "sales", "inventory", "profit", "actions"]
AdvisorSalesViewMode = Literal["all", "best_sellers", "slow_movers", "no_sales", "rising", "declining"]
AdvisorStockFilter = Literal[
    "all",
    "out_of_stock",
    "low_stock",
    "overstock",
    "healthy",
    "expiry_risk",
    "untracked_expiry",
]
AdvisorSalesSortBy = Literal[
    "revenue",
    "quantity",
    "distinct_orders",
    "growth_pct",
    "revenue_share_pct",
]
AdvisorProfitFilter = Literal["all", "loss", "low_margin", "healthy", "missing_cost"]
AdvisorActionCode = Literal[
    "CHECK_EXPIRY_OR_DATA",
    "CONSIDER_RESTOCK",
    "ADJUST_SELLING_OR_PRICE",
    "PAUSE_RESTOCK",
    "REVIEW_DISCONTINUE",
    "CONTINUE_SELL",
    "INSUFFICIENT_EVIDENCE",
]
AdvisorPriorityLevel = Literal["HIGH", "MEDIUM", "LOW"]
SalesTierCode = Literal[
    "BEST_SELLER",
    "STEADY",
    "SLOW_MOVING",
    "NO_SALES_IN_PERIOD",
    "OUT_OF_STOCK_NO_SALES",
    "NEW_PRODUCT_OBSERVING",
    "DISCONTINUED",
]
GrowthStatusCode = Literal[
    "COMPARABLE",
    "ZERO_PREVIOUS_PERIOD",
    "NEGATIVE_BASE",
    "PARTIAL_PERIOD",
    "NO_COMPARISON",
]
PeriodLabelMode = Literal["LATEST_AVAILABLE_DATA", "CUSTOM_RANGE"]
ComparisonStatusCode = Literal[
    "COMPARABLE",
    "PARTIAL_PERIOD",
    "NO_COMPARISON_DATA",
    "NOT_REQUESTED",
]
UnitCompatibilityCode = Literal["SINGLE_UNIT", "MIXED_UNITS", "NO_UNITS"]


class AdvisorScopeEcho(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_version: str = ADVISOR_RULE_VERSION
    snapshot_id: str
    data_classification: str
    effective_period: DateRange | None = None
    period_days: int = Field(ge=0)
    period_label_mode: PeriodLabelMode
    period_label_vi: str
    comparison_mode: MetricCompareMode
    comparison_period: DateRange | None = None
    comparison_status: ComparisonStatusCode
    comparison_note_vi: str | None = None
    inventory_as_of_date: date
    expiry_evaluation_date: date
    scope_mode: Literal["ALL_LOCATIONS", "SINGLE_LOCATION", "SCOPED_MULTI_LOCATION"]
    location_id: str | None = None
    location_name: str
    category: str | None = None
    search: str | None = None
    cost_visibility: CostVisibility
    available_date_range: DateRange | None = None
    available_branches: list[DashboardBranchOptionItem]
    available_categories: list[str]


class AdvisorEvidenceChip(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label_vi: str
    value_vi: str
    tone: Literal["neutral", "positive", "warning", "danger"] = "neutral"


class AdvisorExistingProposalSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposal_id: str
    proposal_code: str
    proposal_status: str
    title: str
    decisions_href: str


class AdvisorActionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action_key: str
    action_code: AdvisorActionCode
    action_label_vi: str
    priority_level: AdvisorPriorityLevel
    priority_score: float = Field(ge=0.0, le=100.0)
    is_probability_of_success: Literal[False] = False
    product_code: str | None = None
    product_id: str
    product_name: str
    category: str
    unit: str | None = None
    location_id: str | None = None
    location_name: str
    summary_reason_vi: str
    evidence_metrics: list[AdvisorEvidenceChip]
    conflict_codes: list[str]
    conflict_notes_vi: list[str]
    missing_inputs_vi: list[str]
    next_step_vi: str
    handoff_proposal_type: DecisionProposalType
    can_handoff_proposal: bool
    existing_proposal: AdvisorExistingProposalSummary | None = None
    rule_version: str = ADVISOR_RULE_VERSION
    as_of_sales_end: date | None = None
    as_of_inventory_date: date


class AdvisorCompactHealthSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    available: bool
    overall_score: float | None = None
    health_grade: str | None = None
    health_grade_label_vi: str | None = None
    strongest_pillar_vi: str | None = None
    weakest_pillar_vi: str | None = None
    red_flags_count: int = Field(ge=0, default=0)
    detail_href: str = "/analytics?tab=health"


class AdvisorMixItem(BaseModel):
    """Products by how they are doing; every product is counted once."""

    model_config = ConfigDict(extra="forbid")

    key: Literal["BEST_SELLER", "STEADY", "SLOW", "STOCK_ACTION"]
    label_vi: str
    products_count: int = Field(ge=0)


class AdvisorCoverBucketItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: Literal["EMPTY", "UNDER_7", "DAYS_7_14", "DAYS_14_30", "DAYS_30_60", "OVER_60"]
    label_vi: str
    count: int = Field(ge=0)


class AdvisorOverviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope: AdvisorScopeEcho
    total_revenue_vnd: int
    returned_revenue_vnd: int = Field(default=0, ge=0)
    net_revenue_vnd: int = 0
    previous_revenue_vnd: int | None = None
    revenue_growth_pct: float | None = None
    revenue_growth_status: GrowthStatusCode
    total_distinct_orders: int = Field(ge=0)
    previous_distinct_orders: int | None = None
    orders_growth_pct: float | None = None
    average_order_value_vnd: int | None = None
    active_catalog_products_count: int = Field(ge=0)
    sold_products_count: int = Field(ge=0)
    unsold_in_stock_count: int = Field(ge=0)
    out_of_stock_products_count: int = Field(ge=0)
    low_stock_products_count: int = Field(ge=0)
    overstock_products_count: int = Field(default=0, ge=0)
    expired_or_near_7d_lots_count: int = Field(ge=0)
    near_30d_lots_count: int = Field(ge=0)
    has_lot_data: bool
    lot_coverage_pct: float | None = None
    # Finance fields strictly None when cost_visibility == RESTRICTED
    total_gross_profit_vnd: int | None = None
    gross_margin_pct: float | None = None
    previous_gross_margin_pct: float | None = None
    margin_delta_pp: float | None = None
    cost_coverage_pct: float | None = None
    cost_basis_label_vi: str | None = None
    loss_making_products_count: int | None = None
    low_margin_products_count: int | None = None
    health_summary: AdvisorCompactHealthSummary
    trend_series: list[AdvisorTrendPoint] = Field(default_factory=list)
    top_categories: list[AdvisorCategoryMixItem] = Field(default_factory=list)
    channel_mix: list[AdvisorChannelBranchMixItem] = Field(default_factory=list)
    top_products: list[AdvisorSalesProductItem] = Field(default_factory=list)
    slow_or_declining_products: list[AdvisorSalesProductItem] = Field(default_factory=list)
    largest_gain: AdvisorSalesProductItem | None = None
    operating_mix: list[AdvisorMixItem] = Field(default_factory=list)
    short_products_count: int = Field(ge=0, default=0)
    top_opportunities_vi: list[str]
    top_risks_vi: list[str]
    priority_actions: list[AdvisorActionItem]
    executive_summary_vi: str = ""
    data_honesty_notes_vi: list[str]


class AdvisorTrendPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bucket_key: str
    label: str
    bucket_start: date
    bucket_end: date
    observed: bool
    is_partial: bool = False
    revenue_vnd: int | None = None
    orders_count: int | None = None
    units_sold: int | None = None
    comparison_revenue_vnd: int | None = None
    comparison_orders_count: int | None = None
    forecast_revenue_vnd: int | None = None


class AdvisorCategoryMixItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str
    is_other_bucket: bool = False
    revenue_vnd: int
    revenue_share_pct: float | None = None
    distinct_orders: int = Field(ge=0)
    order_penetration_pct: float | None = None
    previous_revenue_vnd: int | None = None
    revenue_growth_pct: float | None = None
    growth_status: GrowthStatusCode


class AdvisorChannelBranchMixItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    label: str
    revenue_vnd: int
    revenue_share_pct: float | None = None
    distinct_orders: int = Field(ge=0)


class AdvisorSalesProductItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rank: int = Field(ge=1)
    product_code: str | None = None
    product_id: str
    product_name: str
    category: str
    unit: str | None = None
    product_status: Literal["ACTIVE", "INACTIVE"]
    sales_tier: SalesTierCode
    sales_tier_label_vi: str
    tier_basis_vi: str
    revenue_vnd: int
    units_sold: int = Field(ge=0)
    distinct_orders: int = Field(ge=0)
    active_sales_days: int = Field(ge=0)
    revenue_share_pct: float | None = None
    order_penetration_pct: float | None = None
    previous_revenue_vnd: int | None = None
    revenue_growth_pct: float | None = None
    growth_status: GrowthStatusCode
    on_hand_quantity: int | None = None
    stock_status: str | None = None
    # Strictly None when RESTRICTED
    period_gross_margin_pct: float | None = None
    period_gross_profit_vnd: int | None = None


class AdvisorSalesTrendResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope: AdvisorScopeEcho
    grain: MetricGrain
    view_mode: AdvisorSalesViewMode
    sort_by: AdvisorSalesSortBy
    sort_dir: Literal["asc", "desc"]
    total_revenue_vnd: int
    total_distinct_orders: int = Field(ge=0)
    total_units_sold: int = Field(ge=0)
    unit_compatibility: UnitCompatibilityCode
    distinct_units: list[str]
    unit_compatibility_note_vi: str
    order_penetration_note_vi: str
    tier_counts: dict[SalesTierCode, int]
    view_mode_counts: dict[AdvisorSalesViewMode, int] = Field(default_factory=dict)
    trend_series: list[AdvisorTrendPoint]
    forecast_series_note_vi: str | None = None
    category_mix: list[AdvisorCategoryMixItem]
    category_mix_can_use_pie: bool
    branch_mix: list[AdvisorChannelBranchMixItem]
    channel_mix: list[AdvisorChannelBranchMixItem]
    top_chart_items: list[AdvisorSalesProductItem]
    largest_drops: list[AdvisorSalesProductItem] = Field(default_factory=list)
    total_items: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)
    items: list[AdvisorSalesProductItem]


class AdvisorStockRiskItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_code: str | None = None
    product_id: str
    product_name: str
    category: str
    unit: str | None = None
    location_id: str | None = None
    location_name: str
    on_hand_quantity: int = Field(ge=0)
    reserved_quantity: int = Field(ge=0)
    sellable_quantity: int = Field(ge=0)
    inbound_in_transit_quantity: int = Field(ge=0)
    pending_po_inbound_quantity: int = Field(ge=0)
    reorder_level: int | None = None
    historical_daily_velocity: float = Field(ge=0.0)
    estimated_days_of_cover: float | None = None
    days_of_cover_basis_vi: str
    stock_risk_status: Literal[
        "OUT_OF_STOCK",
        "LOW_STOCK",
        "OVERSTOCK",
        "HEALTHY",
        "NO_REORDER_POINT",
    ]
    stock_risk_label_vi: str
    suggested_order_qty: int | None = None
    missing_supply_inputs_vi: list[str]
    tracked_lot_units: int = Field(ge=0)
    untracked_stock_units: int = Field(ge=0)
    expired_units: int = Field(ge=0)
    near_expiry_7d_units: int = Field(ge=0)
    near_expiry_14d_units: int = Field(ge=0, default=0)
    near_expiry_30d_units: int = Field(ge=0)
    earliest_expiry_date: date | None = None


class AdvisorExpiryWindowItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    window_key: Literal[
        "EXPIRED",
        "DAYS_0_7",
        "DAYS_8_14",
        "DAYS_15_30",
        "DAYS_GT_30",
        "NO_EXPIRY",
    ]
    label_vi: str
    lots_count: int = Field(ge=0)
    products_count: int = Field(ge=0)
    units_count: int = Field(ge=0)
    is_cumulative: Literal[False] = False


class AdvisorInventoryExpiryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope: AdvisorScopeEcho
    inventory_as_of_note_vi: str
    total_on_hand_units: int = Field(ge=0)
    total_reserved_units: int = Field(ge=0)
    total_sellable_units: int = Field(ge=0)
    total_inbound_units: int = Field(ge=0)
    out_of_stock_count: int = Field(ge=0)
    low_stock_count: int = Field(ge=0)
    overstock_count: int = Field(ge=0)
    healthy_stock_count: int = Field(ge=0, default=0)
    no_reorder_point_count: int = Field(ge=0, default=0)
    expiry_risk_products_count: int = Field(ge=0, default=0)
    untracked_expiry_products_count: int = Field(ge=0, default=0)
    total_catalog_stock_items: int = Field(ge=0, default=0)
    supplier_terms_configured_count: int = Field(ge=0)
    has_lot_data: bool
    total_tracked_lot_units: int = Field(ge=0)
    untracked_stock_units: int = Field(ge=0)
    untracked_products_count: int = Field(ge=0)
    lot_coverage_pct: float | None = None
    expiry_buckets: list[ExpiryBucketSummaryItem]
    expiry_windows: list[AdvisorExpiryWindowItem] = Field(default_factory=list)
    expiry_window_basis_note_vi: str = (
        "Các khoảng hạn sử dụng được tách không chồng lấn theo ngày đánh giá hiện tại."
    )
    near_14d_lots_count: int = Field(ge=0, default=0)
    near_14d_units: int = Field(ge=0, default=0)
    cover_buckets: list[AdvisorCoverBucketItem] = Field(default_factory=list)
    unsold_store_products_count: int = Field(ge=0, default=0)
    stock_filter: AdvisorStockFilter
    total_stock_items: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)
    stock_items: list[AdvisorStockRiskItem]
    urgent_lots: list[InventoryLotItem]


class AdvisorCategoryProfitItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str
    net_revenue_vnd: int
    cost_covered_revenue_vnd: int
    uncovered_revenue_vnd: int
    cogs_vnd: int | None = None
    gross_profit_vnd: int | None = None
    gross_margin_pct: float | None = None
    cost_coverage_pct: float | None = None
    products_count: int = Field(ge=0)
    loss_products_count: int = Field(ge=0)


class AdvisorProfitProductItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rank: int = Field(ge=1)
    product_code: str | None = None
    product_id: str
    product_name: str
    category: str
    unit: str | None = None
    units_sold: int = Field(ge=0)
    catalog_selling_price_vnd: int | None = None
    catalog_cost_price_vnd: int | None = None
    reference_unit_profit_vnd: int | None = None
    reference_margin_pct: float | None = None
    period_net_revenue_vnd: int
    period_cost_covered_revenue_vnd: int
    period_uncovered_revenue_vnd: int
    period_cogs_vnd: int | None = None
    period_gross_profit_vnd: int | None = None
    period_gross_margin_pct: float | None = None
    previous_gross_margin_pct: float | None = None
    margin_delta_pp: float | None = None
    margin_band: MarginBand
    margin_band_label_vi: str
    cost_basis_source: str
    cost_basis_label_vi: str


class AdvisorProfitabilityResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope: AdvisorScopeEcho
    profit_filter: AdvisorProfitFilter
    accounting_boundary_note_vi: str
    total_net_revenue_vnd: int
    cost_covered_revenue_vnd: int
    uncovered_revenue_vnd: int
    total_cogs_vnd: int | None = None
    total_gross_profit_vnd: int | None = None
    group_gross_margin_pct: float | None = None
    previous_group_gross_margin_pct: float | None = None
    margin_delta_pp: float | None = None
    cost_coverage_pct: float | None = None
    cost_basis_label_vi: str
    loss_products_count: int = Field(ge=0)
    low_margin_products_count: int = Field(ge=0)
    healthy_products_count: int = Field(ge=0, default=0)
    missing_cost_products_count: int = Field(ge=0)
    total_profit_products_count: int = Field(ge=0, default=0)
    can_use_profit_share_pie: bool
    category_profitability: list[AdvisorCategoryProfitItem]
    top_signed_products: list[AdvisorProfitProductItem]
    total_items: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)
    items: list[AdvisorProfitProductItem]


class AdvisorActionsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope: AdvisorScopeEcho
    action_filter: str
    priority_filter: str
    total_actions: int = Field(ge=0)
    counts_by_code: dict[AdvisorActionCode, int]
    counts_by_priority: dict[AdvisorPriorityLevel, int]
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)
    items: list[AdvisorActionItem]


class AdvisorItemDetailResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope: AdvisorScopeEcho
    sales: AdvisorSalesProductItem
    daily_trend: list[AdvisorTrendPoint]
    stock: AdvisorStockRiskItem | None = None
    lots: list[InventoryLotItem]
    profitability: AdvisorProfitProductItem | None = None
    recommendation: AdvisorActionItem
    cross_links: dict[str, str]


class AdvisorActionHandoffRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=1, max_length=128)
    action_code: AdvisorActionCode
    location_id: str | None = Field(default=None, max_length=40)
    start_date: date | None = None
    end_date: date | None = None
    period_days: int = Field(default=30, ge=1, le=365)
    note: str | None = Field(default=None, max_length=500)
    idempotency_key: str = Field(min_length=6, max_length=80)

    @field_validator("note")
    @classmethod
    def _clean_note(cls, val: str | None) -> str | None:
        if val is None:
            return None
        c = val.strip()
        return c or None


class AdvisorActionHandoffResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    replayed: bool
    proposal_id: str
    proposal_code: str
    proposal_status: str
    title: str
    decisions_href: str
    note_vi: str


class AdvisorAiTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=1500)


class AdvisorAiExplainRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=3, max_length=600)
    active_tab: AdvisorTabKey = "overview"
    start_date: date | None = None
    end_date: date | None = None
    period_days: int = Field(default=30, ge=1, le=365)
    compare_mode: MetricCompareMode = "previous_period"
    location_id: str | None = Field(default=None, max_length=40)
    category: str | None = Field(default=None, max_length=120)
    product_id: str | None = Field(default=None, max_length=128)
    history: list[AdvisorAiTurn] = Field(default_factory=list, max_length=8)
    force_refresh: bool = False

    @field_validator("question")
    @classmethod
    def _clean_q(cls, val: str) -> str:
        c = val.strip()
        if len(c) < 3:
            raise ValueError("Vui lòng nhập câu hỏi ít nhất 3 ký tự.")
        return c


class AdvisorAiExplainResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary_vi: str
    key_findings_vi: list[str]
    priority_actions_vi: list[str]
    missing_data_notes_vi: list[str]
    citations: list[AssistantCitationItem]
    verification_status: str
    verification_note_vi: str
    provider_name: str
    model_name: str | None = None
    cache_hit: bool = False
    context_fingerprint: str
    scope_summary_vi: str
    cost_visibility: CostVisibility
    disclaimer_vi: str
    generated_at: datetime


AdvisorOverviewResponse.model_rebuild()
