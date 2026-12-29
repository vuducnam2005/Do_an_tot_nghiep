from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.data_pipeline.schemas import DataClassification
from app.modules.analytics.schemas import DateRange
from app.modules.metrics.schemas import MetricCompareMode, MetricGrain

AbcClass = Literal["A", "B", "C"]
XyzClass = Literal["X", "Y", "Z", "INSUFFICIENT_WINDOW"]
AssortmentSignal = Literal[
    "CORE_DRIVER",
    "STEADY_CONTRIBUTOR",
    "INTERMITTENT_DEMAND",
    "SLOW_MOVING_REVIEW",
    "ZERO_SALES_IN_SCOPE",
]
BucketCompletenessStatus = Literal["COMPLETE_BUCKET", "PARTIAL_BUCKET"]
BucketComparisonStatus = Literal[
    "NOT_REQUESTED",
    "COMPARABLE",
    "INCOMPLETE_CURRENT_BUCKET",
    "PARTIAL_COMPARISON_BUCKET",
    "ZERO_DENOMINATOR",
    "NO_COMPARISON_DATA",
]
TargetPeriodType = Literal["MONTH", "QUARTER", "YEAR", "CUSTOM"]
TargetRecordStatus = Literal["ACTIVE", "ARCHIVED"]
TargetPacingStatus = Literal[
    "ACHIEVED",
    "ON_TRACK",
    "SLIGHTLY_BEHIND",
    "AT_RISK",
    "NOT_STARTED",
    "UNMAPPED_LOCATION",
]
AnalyticsWorkspaceTab = Literal[
    "overview",
    "abc_xyz",
    "decomposition",
    "seasonality",
    "targets",
]


class DeepAnalyticsFiltersEcho(BaseModel):
    """Echoed filter state for deep analytics queries."""

    start_date: date | None = None
    end_date: date | None = None
    category: str | None = None
    product_id: str | None = None
    channel: str | None = None
    location_id: str | None = None
    grain: MetricGrain = "day"
    compare_mode: MetricCompareMode = "none"


class AbcXyzThresholds(BaseModel):
    """Publicly versioned ABC/XYZ classification thresholds and non-stockout caveat."""

    policy_version: Literal["abc-xyz-v1.0"] = "abc-xyz-v1.0"
    abc_a_cumulative_pct: float = 80.0
    abc_b_cumulative_pct: float = 95.0
    xyz_min_calendar_days: int = 14
    xyz_x_max_cv: float = 0.50
    xyz_x_min_active_day_ratio: float = 0.50
    xyz_y_max_cv: float = 1.00
    sales_absence_caveat: str = (
        "Ngày không phát sinh đơn chỉ phản ánh 0 giao dịch bán ra trong kỳ; "
        "không tự suy diễn là hết hàng tồn kho khi chưa đối chiếu sổ kho theo thời điểm."
    )


class GrainBucketPoint(BaseModel):
    """Time-bucketed sales metrics with incomplete-period comparison guardrails."""

    bucket_start: date
    bucket_end: date
    label: str
    expected_calendar_days: int = Field(ge=1)
    in_scope_days: int = Field(ge=0)
    observed_sales_days: int = Field(ge=0)
    completeness_status: BucketCompletenessStatus
    revenue: int = Field(ge=0)
    orders_count: int = Field(ge=0)
    units_sold: int = Field(ge=0)
    average_order_value: int | None = None
    comparison_revenue: int | None = None
    comparison_orders_count: int | None = None
    comparison_units_sold: int | None = None
    comparison_delta_vnd: int | None = None
    comparison_pct_change: float | None = None
    bucket_comparison_status: BucketComparisonStatus = "NOT_REQUESTED"


class DimensionPerformanceItem(BaseModel):
    """Aggregated performance and period-over-period contribution for a dimension slice."""

    dimension_key: str
    display_name: str
    secondary_code: str | None = None
    revenue: int = Field(ge=0)
    units_sold: int = Field(ge=0)
    orders_count: int = Field(ge=0)
    share_pct: float = Field(ge=0.0, le=100.0)
    previous_revenue: int | None = None
    delta_revenue_vnd: int | None = None
    pct_change: float | None = None
    contribution_to_total_change_pct: float | None = None
    drilldown_sales_query: dict[str, str] = Field(default_factory=dict)


class ProductAbcXyzItem(BaseModel):
    """Product-level Pareto (ABC), demand regularity (XYZ), and assortment review item."""

    rank: int = Field(ge=1)
    product_id: str
    product_name: str
    category: str
    revenue: int = Field(ge=0)
    units_sold: int = Field(ge=0)
    orders_count: int = Field(ge=0)
    realized_avg_price_vnd: int = Field(ge=0)
    share_pct: float = Field(ge=0.0, le=100.0)
    cumulative_share_pct: float = Field(ge=0.0, le=100.0)
    abc_class: AbcClass
    xyz_class: XyzClass
    combined_class: str
    cv_daily_units: float | None = None
    active_sales_days: int = Field(ge=0)
    calendar_days_in_window: int = Field(ge=0)
    daily_velocity_units: float = Field(ge=0.0)
    current_on_hand_units: int | None = None
    assortment_signal: AssortmentSignal
    signal_label_vi: str
    previous_revenue: int | None = None
    delta_revenue_vnd: int | None = None
    drilldown_sales_query: dict[str, str] = Field(default_factory=dict)


class ParetoSummary(BaseModel):
    """Full Pareto / ABC-XYZ summary with exact revenue reconciliation."""

    thresholds: AbcXyzThresholds
    total_products_in_scope: int = Field(ge=0)
    class_a_count: int = Field(ge=0)
    class_a_revenue_vnd: int = Field(ge=0)
    class_a_revenue_share_pct: float = Field(ge=0.0, le=100.0)
    class_b_count: int = Field(ge=0)
    class_b_revenue_vnd: int = Field(ge=0)
    class_b_revenue_share_pct: float = Field(ge=0.0, le=100.0)
    class_c_count: int = Field(ge=0)
    class_c_revenue_vnd: int = Field(ge=0)
    class_c_revenue_share_pct: float = Field(ge=0.0, le=100.0)
    slow_moving_review_count: int = Field(ge=0)
    items: list[ProductAbcXyzItem] = Field(default_factory=list)


class WaterfallStepItem(BaseModel):
    """Single step in an arithmetic revenue bridge / waterfall."""

    step_id: str
    label: str
    step_type: Literal[
        "START_TOTAL",
        "POSITIVE_DRIVER",
        "NEGATIVE_DRIVER",
        "NEUTRAL_DRIVER",
        "END_TOTAL",
    ]
    amount_vnd: int
    running_total_vnd: int
    share_of_change_pct: float | None = None


class VarianceDecompositionSummary(BaseModel):
    """Arithmetic period-over-period variance bridge and exact Price-Volume-Assortment split."""

    status: Literal[
        "NOT_REQUESTED",
        "COMPUTED",
        "PARTIAL_COMPARISON_WARNING",
        "INSUFFICIENT_HISTORY",
    ]
    interpretation_type: Literal["ARITHMETIC_ACCOUNTING_BRIDGE"] = (
        "ARITHMETIC_ACCOUNTING_BRIDGE"
    )
    non_causal_disclaimer: str = (
        "Phân rã trên là đối chiếu đóng góp số học giữa hai kỳ (lượng bán, đơn giá thực tế "
        "và mặt hàng phát sinh mới/ngừng phát sinh); không phải kết luận nguyên nhân nhân quả "
        "hay độ co giãn cầu theo giá."
    )
    compare_mode: MetricCompareMode
    current_period: DateRange | None = None
    comparison_period: DateRange | None = None
    comparison_coverage_ratio: float = 0.0
    previous_revenue_vnd: int | None = None
    current_revenue_vnd: int = Field(ge=0)
    total_delta_vnd: int | None = None
    total_pct_change: float | None = None
    volume_effect_vnd: int | None = None
    price_effect_vnd: int | None = None
    new_items_effect_vnd: int | None = None
    dropped_items_effect_vnd: int | None = None
    reconciles_exact: bool = True
    price_volume_waterfall: list[WaterfallStepItem] = Field(default_factory=list)
    category_bridge: list[WaterfallStepItem] = Field(default_factory=list)
    top_positive_drivers: list[DimensionPerformanceItem] = Field(default_factory=list)
    top_negative_drivers: list[DimensionPerformanceItem] = Field(default_factory=list)


class WeekdaySeasonalityPoint(BaseModel):
    """Day-of-week seasonal profile point."""

    weekday_index: int = Field(ge=0, le=6)
    weekday_label: str
    observed_days: int = Field(ge=0)
    avg_revenue_vnd: int = Field(ge=0)
    avg_orders: float = Field(ge=0.0)
    avg_units: float = Field(ge=0.0)
    seasonal_index: float = Field(ge=0.0)


class DailyDecompositionPoint(BaseModel):
    """Additive daily decomposition (actual = trend_7d + seasonal_dow + residual)."""

    date: date
    actual_revenue_vnd: int
    trend_7d_vnd: int
    seasonal_dow_vnd: int
    residual_vnd: int


class AnalyticsBenchmarkSummary(BaseModel):
    """Evidence-based internal historical benchmarks (never external fabricated numbers)."""

    daily_mean_revenue_vnd: int = Field(ge=0)
    daily_median_revenue_vnd: int = Field(ge=0)
    daily_p75_revenue_vnd: int = Field(ge=0)
    product_median_revenue_vnd: int = Field(ge=0)
    product_top_quartile_revenue_vnd: int = Field(ge=0)
    branch_mean_revenue_vnd: int | None = None
    benchmark_basis_note: str


class SeasonalityAndBenchmarkSummary(BaseModel):
    """Day-of-week seasonality, additive decomposition, and internal benchmarks."""

    status: Literal["COMPUTED", "INSUFFICIENT_HISTORY"]
    min_days_required: int = 14
    calendar_days_analyzed: int = Field(ge=0)
    peak_weekday_label: str | None = None
    low_weekday_label: str | None = None
    weekday_profile: list[WeekdaySeasonalityPoint] = Field(default_factory=list)
    decomposition_series: list[DailyDecompositionPoint] = Field(default_factory=list)
    benchmarks: AnalyticsBenchmarkSummary | None = None


class StoreDrilldownSummary(BaseModel):
    """Store / branch breakdown reconciled with scope total revenue."""

    status: Literal["APPLICABLE", "NOT_APPLICABLE_UNMAPPED", "NO_ORG_SCHEMA"]
    coverage_pct: float = Field(ge=0.0, le=100.0)
    mapped_revenue_vnd: int = Field(ge=0)
    unmapped_revenue_vnd: int = Field(ge=0)
    reconciles_with_scope_total: bool = True
    note: str
    items: list[DimensionPerformanceItem] = Field(default_factory=list)


class DeepAnalyticsScopeTotals(BaseModel):
    """Same-scope non-duplicated totals reconciled across breakdowns."""

    total_revenue: int = Field(ge=0)
    returned_revenue: int | None = Field(default=None, ge=0)
    net_revenue: int | None = None
    distinct_orders: int = Field(ge=0)
    total_units_sold: int = Field(ge=0)
    total_records: int = Field(ge=0)
    average_order_value: int | None = None
    reconciliation_verified: bool = True


class DeepAnalyticsResponse(BaseModel):
    """Comprehensive BI deep-dive payload for /analytics and /dashboard variance/drilldown."""

    source_namespace: str
    data_mode: DataClassification
    is_demo: bool
    source_layer: Literal["csv", "gold_parquet"]
    snapshot_id: str | None = None
    source_fingerprint: str | None = None
    updated_at: datetime | None = None
    currency: str = "VND"
    metric_registry_version: str
    available_date_range: DateRange | None = None
    effective_period: DateRange | None = None
    available_categories: list[str] = Field(default_factory=list)
    available_channels: list[str] = Field(default_factory=list)
    applied_filters: DeepAnalyticsFiltersEcho
    totals: DeepAnalyticsScopeTotals
    grain_series: list[GrainBucketPoint] = Field(default_factory=list)
    category_breakdown: list[DimensionPerformanceItem] = Field(default_factory=list)
    channel_breakdown: list[DimensionPerformanceItem] = Field(default_factory=list)
    store_drilldown: StoreDrilldownSummary
    pareto_abc_xyz: ParetoSummary
    variance_decomposition: VarianceDecompositionSummary
    seasonality: SeasonalityAndBenchmarkSummary


class CreateBusinessTargetRequest(BaseModel):
    """Create a period/location/category business target."""

    title: str = Field(min_length=3, max_length=160)
    period_type: TargetPeriodType = "MONTH"
    period_start: date
    period_end: date
    location_id: str | None = Field(default=None, max_length=36)
    category: str | None = Field(default=None, max_length=120)
    target_revenue_vnd: int = Field(gt=0, le=10_000_000_000_000)
    target_orders: int | None = Field(default=None, gt=0, le=100_000_000)
    target_units: int | None = Field(default=None, gt=0, le=100_000_000)
    notes: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _validate_dates(self) -> CreateBusinessTargetRequest:
        if self.period_end < self.period_start:
            raise ValueError("Ngày kết thúc chỉ tiêu phải lớn hơn hoặc bằng ngày bắt đầu.")
        return self


class UpdateBusinessTargetRequest(BaseModel):
    """Update or archive an existing business target."""

    title: str | None = Field(default=None, min_length=3, max_length=160)
    target_revenue_vnd: int | None = Field(default=None, gt=0, le=10_000_000_000_000)
    target_orders: int | None = Field(default=None, gt=0, le=100_000_000)
    target_units: int | None = Field(default=None, gt=0, le=100_000_000)
    status: TargetRecordStatus | None = None
    notes: str | None = Field(default=None, max_length=500)


class BusinessTargetProgressItem(BaseModel):
    """Business target evaluated against actual sales in the same scope."""

    target_id: str
    source_namespace: str
    title: str
    period_type: TargetPeriodType
    period_start: date
    period_end: date
    location_id: str | None = None
    location_name: str
    category: str | None = None
    status: TargetRecordStatus
    target_revenue_vnd: int
    target_orders: int | None = None
    target_units: int | None = None
    achieved_revenue_vnd: int = Field(ge=0)
    achieved_orders: int = Field(ge=0)
    achieved_units: int = Field(ge=0)
    remaining_revenue_vnd: int = Field(ge=0)
    attainment_pct: float = Field(ge=0.0)
    elapsed_days: int = Field(ge=0)
    total_period_days: int = Field(ge=1)
    elapsed_pct: float = Field(ge=0.0, le=100.0)
    projected_run_rate_vnd: int | None = None
    pacing_status: TargetPacingStatus
    pacing_label_vi: str
    notes: str | None = None
    created_by_username: str | None = None
    updated_at: datetime


class BusinessTargetListResponse(BaseModel):
    """List of business targets with real-time progress evaluation."""

    source_namespace: str
    currency: str = "VND"
    reference_cutoff_date: date | None = None
    items: list[BusinessTargetProgressItem] = Field(default_factory=list)


class AnalyticsSavedViewConfig(BaseModel):
    """Validated filter & workspace tab state stored inside a saved view."""

    start_date: date | None = None
    end_date: date | None = None
    category: str | None = Field(default=None, max_length=120)
    product_id: str | None = Field(default=None, max_length=120)
    channel: str | None = Field(default=None, max_length=120)
    location_id: str | None = Field(default=None, max_length=36)
    grain: MetricGrain = "day"
    compare_mode: MetricCompareMode = "none"
    active_tab: AnalyticsWorkspaceTab = "overview"

    @model_validator(mode="after")
    def _check_dates(self) -> AnalyticsSavedViewConfig:
        if (
            self.start_date is not None
            and self.end_date is not None
            and self.start_date > self.end_date
        ):
            raise ValueError("Ngày bắt đầu trong bộ lọc lưu không được lớn hơn ngày kết thúc.")
        return self


class CreateAnalyticsSavedViewRequest(BaseModel):
    """Create or update a personal or shared analytics view."""

    view_name: str = Field(min_length=2, max_length=120)
    is_shared: bool = False
    config: AnalyticsSavedViewConfig


class AnalyticsSavedViewItem(BaseModel):
    """Saved analytics view returned to authorized users."""

    view_id: str
    source_namespace: str
    view_name: str
    is_shared: bool
    is_owner: bool
    owner_username: str | None = None
    config: AnalyticsSavedViewConfig
    created_at: datetime
    updated_at: datetime


class AnalyticsSavedViewListResponse(BaseModel):
    """List of saved views visible to the current user (personal + shared)."""

    source_namespace: str
    items: list[AnalyticsSavedViewItem] = Field(default_factory=list)
