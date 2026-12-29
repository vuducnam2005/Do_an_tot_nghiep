"""Pydantic schemas for grounded inventory-aware decision support."""

from __future__ import annotations

from datetime import date, datetime
import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.analytics.schemas import DataClassification, DateRange

WindowDays = Literal[7, 14, 30]
OverviewStatus = Literal["READY", "PARTIAL", "EMPTY"]
RuleId = Literal["R1", "R2", "R3"]
RuleCode = Literal[
    "REVENUE_DECLINE",
    "PRODUCT_REVENUE_CONCENTRATION",
    "CATEGORY_REVENUE_CONCENTRATION",
]
RuleStatus = Literal["TRIGGERED", "NOT_TRIGGERED", "INSUFFICIENT_DATA", "NOT_APPLICABLE"]
RuleSeverity = Literal["WARNING", "INFO"]

InventorySnapshotStatus = Literal[
    "READY",
    "NO_PRODUCTS",
    "NO_INVENTORY_SNAPSHOT",
    "UNAVAILABLE",
    "SOURCE_MISMATCH",
]
ProvenanceAlignmentStatus = Literal["MATCHED", "SOURCE_MISMATCH", "UNAVAILABLE"]
ProductAlertType = Literal[
    "OUT_OF_STOCK_WITH_DEMAND",
    "OUT_OF_STOCK",
    "HIGH_DEMAND_LOW_STOCK",
    "BELOW_REORDER_POINT",
    "MISSING_PRODUCT_DATA",
    "SLOW_MOVING_HIGH_STOCK",
    "HEALTHY",
]
ProductAlertSeverity = Literal["CRITICAL", "WARNING", "INFO", "INSUFFICIENT_DATA"]
AlertFilter = Literal[
    "ALL",
    "ATTENTION",
    "OUT_OF_STOCK",
    "LOW_STOCK",
    "MISSING_DATA",
    "HIGH_STOCK",
]
ForecastContextStatus = Literal["READY", "SOURCE_MISMATCH", "NOT_TRAINED", "UNAVAILABLE"]

_TARGET_KEY_PATTERN = re.compile(r"^PRODUCT:[A-Za-z0-9._:-]{1,128}$")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class AppliedRecommendationsFilter(BaseModel):
    """Normalized query filters applied to rule evaluation."""

    window_days: WindowDays = 7
    as_of_date: date | None = None
    category: str | None = None


class AppliedProductAlertFilter(BaseModel):
    """Normalized query filters applied to product/inventory alert list."""

    q: str | None = None
    alert_filter: AlertFilter = "ALL"


class PeriodSummary(BaseModel):
    """Aggregated retail summary for a single contiguous comparison window."""

    start_date: date | None = None
    end_date: date | None = None
    expected_days: int
    observed_days: int
    total_revenue: int
    total_orders: int
    total_units_sold: int
    total_records: int
    average_order_value: int


class RevenueDeclineEvidence(BaseModel):
    """Quantitative evidence comparing current and previous period revenues."""

    evidence_type: Literal["REVENUE_COMPARISON"] = "REVENUE_COMPARISON"
    currency: str
    current_revenue: int
    previous_revenue: int
    absolute_change: int
    change_percent: float | None = None
    current_observed_days: int
    previous_observed_days: int
    expected_days: int


class ConcentrationEvidence(BaseModel):
    """Quantitative evidence showing top product or category share in current period."""

    evidence_type: Literal["PRODUCT_CONCENTRATION", "CATEGORY_CONCENTRATION"]
    currency: str
    entity_id: str | None = None
    entity_name: str
    category: str | None = None
    entity_revenue: int
    total_revenue: int
    share_percent: float
    entity_units_sold: int
    observed_days: int
    expected_days: int


RuleEvidence = Annotated[
    RevenueDeclineEvidence | ConcentrationEvidence,
    Field(discriminator="evidence_type"),
]


class RuleEvaluationItem(BaseModel):
    """Evaluation result of one deterministic statistical decision-support rule."""

    rule_id: RuleId
    rule_code: RuleCode
    title: str
    status: RuleStatus
    reason_code: str | None = None
    severity: RuleSeverity
    metric_name: str
    threshold_label: str
    threshold_value: float
    observed_value: float | None = None
    summary: str
    suggested_actions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    evidence: RuleEvidence | None = None


class InventorySummary(BaseModel):
    """Operational inventory snapshot summary aligned against active sales scope."""

    status: InventorySnapshotStatus = "UNAVAILABLE"
    has_snapshot: bool = False
    provenance_status: ProvenanceAlignmentStatus = "UNAVAILABLE"
    provenance_message: str | None = None
    snapshot_date: date | None = None
    total_active_products: int = 0
    total_catalog_products: int = 0
    total_on_hand_units: int | None = None
    ledger_active: bool = False
    total_in_transit_units: int = 0
    total_pending_po_inbound_units: int = 0
    total_owned_units: int | None = None
    locations_count: int = 0
    out_of_stock_count: int = 0
    low_stock_count: int = 0
    attention_count: int = 0
    high_stock_count: int = 0
    missing_data_count: int = 0
    unmatched_sales_products_count: int = 0


class DecisionReviewSummary(BaseModel):
    """Latest manual internal review / acknowledgement record for a decision alert."""

    review_id: str
    target_key: str
    review_status: Literal["ACKNOWLEDGED"] = "ACKNOWLEDGED"
    alert_type: str
    note: str | None = None
    reviewed_by_username: str
    reviewed_by_display_name: str
    reviewed_at: datetime


class DecisionLocationOption(BaseModel):
    """Permitted active branch/warehouse option for decision filtering."""

    location_id: str
    location_name: str
    location_type: str = "STORE"


class DecisionDailyTrendPoint(BaseModel):
    """Daily sales point used for period-over-period decision trend chart."""

    date: date
    revenue: int
    orders_count: int
    units_sold: int


class ProductBranchStockItem(BaseModel):
    """Branch-level stock breakdown for an alerted product."""

    location_id: str
    location_name: str
    on_hand_quantity: int
    is_low: bool = False
    is_out_of_stock: bool = False


class LinkedDecisionProposalBrief(BaseModel):
    """Summary of an existing active decision proposal linked to an alert/product."""

    proposal_id: str
    proposal_code: str
    title: str
    status: str
    assignee_display_name: str | None = None
    due_date: date | None = None
    linked_task_id: str | None = None
    linked_task_status: str | None = None
    has_outcome: bool = False
    outcome_verdict: str | None = None


class ExpiringLotDecisionItem(BaseModel):
    """Real lot/expiry risk item grounded in inventory_lots."""

    lot_id: str
    lot_code: str
    product_id: str
    product_name: str
    category: str
    unit: str | None = None
    location_id: str
    location_name: str
    expiry_date: date | None = None
    days_left: int | None = None
    bucket: str
    remaining_quantity: int
    linked_proposal: LinkedDecisionProposalBrief | None = None


class DecisionExpiryContext(BaseModel):
    """Lot and expiry availability & summary strictly grounded in valid lot rows."""

    has_lot_data: bool = False
    evaluated_date: date | None = None
    expired_count: int = 0
    expiring_today_count: int = 0
    expiring_7d_count: int = 0
    expiring_30d_count: int = 0
    total_at_risk_count: int = 0
    message_vi: str = "Chưa có dữ liệu lô và hạn sử dụng hợp lệ để đánh giá hàng sắp hết hạn."
    items: list[ExpiringLotDecisionItem] = Field(default_factory=list)


class DecisionProfitabilityContext(BaseModel):
    """Gross margin coverage summary (strictly gated by finance:view_cost; never called net profit)."""

    can_view_cost: bool = False
    has_cost_data: bool = False
    products_with_cost_count: int = 0
    products_missing_cost_count: int = 0
    low_margin_count: int = 0
    note_vi: str = ""


class DecisionWorkSummary(BaseModel):
    """Deduplicated executive work counts across alerts, proposals, tasks, and outcomes."""

    priority_unaddressed_count: int = 0
    priority_with_proposal_count: int = 0
    pending_approval_count: int = 0
    in_progress_count: int = 0
    completed_in_period_count: int = 0
    open_inbox_alerts_count: int = 0
    active_anomalies_count: int = 0
    open_tasks_count: int = 0
    definition_note_vi: str = (
        "Mỗi vấn đề đã lập đề xuất chỉ được tính một lần ở nhóm tiến độ tương ứng, không cộng trùng giữa cảnh báo và đề xuất."
    )


RecommendedActionType = Literal[
    "REPLENISH",
    "TRANSFER",
    "PROMOTE_OR_REVIEW",
    "FIX_DATA",
    "OPEN_PROPOSAL",
    "MONITOR",
]


class ProductDecisionAlertItem(BaseModel):
    """Grounded inventory + sales alert for one product with evidence and limitations."""

    target_key: str
    product_id: str
    catalog_public_id: str | None = None
    product_name: str
    category: str
    unit: str | None = None
    product_status: Literal["ACTIVE", "INACTIVE", "MISSING_IN_CATALOG"]
    alert_type: ProductAlertType
    severity: ProductAlertSeverity
    alert_label: str
    summary: str
    on_hand_quantity: int | None = None
    sellable_quantity: int | None = None
    in_transit_inbound_quantity: int = 0
    pending_po_inbound_quantity: int = 0
    preferred_supplier_name: str | None = None
    preferred_lead_time_days: int | None = None
    preferred_moq_base_units: int | None = None
    preferred_safety_stock_units: int | None = None
    reorder_point: int | None = None
    threshold_gap: int | None = None
    units_sold_in_window: int
    revenue_in_window: int
    avg_daily_units_sold: float
    estimated_days_of_cover: float | None = None
    observed_days: int
    expected_days: int
    selling_price: str | None = None
    cost_price: str | None = None
    currency: str
    suggested_order_quantity: int | None = None
    suggested_order_note: str = "Chưa đủ thông tin để đề xuất"
    limitations: list[str] = Field(default_factory=list)
    review: DecisionReviewSummary | None = None
    primary_branch_id: str | None = None
    primary_branch_name: str | None = None
    branch_breakdown: list[ProductBranchStockItem] = Field(default_factory=list)
    linked_proposal: LinkedDecisionProposalBrief | None = None
    recommended_action_type: RecommendedActionType = "MONITOR"
    recommended_action_label: str = ""
    suggested_transfer_source_branch: str | None = None
    estimated_gross_margin_pct: float | None = None


class ForecastContextSummary(BaseModel):
    """Read-only forecast context included only when source fingerprint & provenance match."""

    status: ForecastContextStatus = "UNAVAILABLE"
    scope: Literal["overall_revenue"] = "overall_revenue"
    forecast_horizon: int | None = None
    forecast_start_date: date | None = None
    forecast_end_date: date | None = None
    cutoff_date: date | None = None
    total_forecast_revenue: int | None = None
    currency: str | None = None
    data_classification: str | None = None
    source_fingerprint: str | None = None
    message: str = "Chưa có dữ liệu dự báo doanh thu."


class DecisionReviewRequest(BaseModel):
    """Manual manager/admin acknowledgement request (never mutates stock or orders)."""

    model_config = ConfigDict(extra="forbid")

    target_key: str = Field(min_length=9, max_length=160)
    external_product_id: str | None = Field(default=None, max_length=128)
    alert_type: ProductAlertType
    window_days: WindowDays = 7
    as_of_date: date | None = None
    note: str | None = Field(default=None, max_length=500)

    @field_validator("target_key")
    @classmethod
    def validate_target_key(cls, value: str) -> str:
        cleaned = value.strip()
        if not _TARGET_KEY_PATTERN.fullmatch(cleaned):
            raise ValueError("Mã đối tượng cảnh báo không hợp lệ.")
        return cleaned

    @field_validator("external_product_id")
    @classmethod
    def validate_external_product_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = _CONTROL_CHARS_RE.sub("", value).strip()
        return cleaned or None

    @field_validator("note")
    @classmethod
    def validate_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = _CONTROL_CHARS_RE.sub("", value).strip()
        return cleaned or None


class RecommendationsOverviewResponse(BaseModel):
    """Decision-support overview response grounded in Sales, Inventory, and verified Forecast."""

    data_mode: DataClassification
    is_demo: bool
    source_label: str
    source_layer: Literal["csv", "gold_parquet"]
    updated_at: datetime | None = None
    currency: str
    rule_set_version: Literal["ds-06-v1"] = "ds-06-v1"
    inventory_rule_set_version: Literal["decisions-18-v2"] = "decisions-18-v2"
    method: Literal["RULE_BASED"] = "RULE_BASED"
    status: OverviewStatus
    available_date_range: DateRange | None = None
    available_categories: list[str] = Field(default_factory=list)
    applied_filters: AppliedRecommendationsFilter
    applied_product_filters: AppliedProductAlertFilter = Field(
        default_factory=AppliedProductAlertFilter
    )
    current_period: PeriodSummary
    previous_period: PeriodSummary
    triggered_count: int
    rules: list[RuleEvaluationItem]
    inventory_summary: InventorySummary = Field(default_factory=InventorySummary)
    product_alerts: list[ProductDecisionAlertItem] = Field(default_factory=list)
    total_product_alerts: int = 0
    product_alerts_truncated: bool = False
    has_sales_in_period: bool = False
    scope_location_id: str | None = None
    scope_location_name: str = "Toàn hệ thống"
    available_locations: list[DecisionLocationOption] = Field(default_factory=list)
    current_daily_trend: list[DecisionDailyTrendPoint] = Field(default_factory=list)
    previous_daily_trend: list[DecisionDailyTrendPoint] = Field(default_factory=list)
    expiry_context: DecisionExpiryContext = Field(default_factory=DecisionExpiryContext)
    profitability_context: DecisionProfitabilityContext = Field(
        default_factory=DecisionProfitabilityContext
    )
    work_summary: DecisionWorkSummary = Field(default_factory=DecisionWorkSummary)
    forecast_context: ForecastContextSummary = Field(default_factory=ForecastContextSummary)
    limitations: list[str] = Field(default_factory=list)
    disclaimer: str
