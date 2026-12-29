"""Contracts of the policy board: what is running out, selling faster or ageing, and what to do about it."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator

from app.modules.replenishment.schemas import (
    _IDEMPOTENCY_RE,
    _clean_opt_text,
    ServiceLevelCode,
)


def _coerce_policy_horizon_days(value: object) -> int:
    if isinstance(value, bool) or isinstance(value, float):
        raise ValueError("Kỳ rà soát quyết định phải là Hôm nay (1), 7, 14 hoặc 30 ngày.")
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped.isdigit():
            raise ValueError("Kỳ rà soát quyết định phải là Hôm nay (1), 7, 14 hoặc 30 ngày.")
        value = int(stripped)
    if not isinstance(value, int) or value not in (1, 7, 14, 30):
        raise ValueError("Kỳ rà soát quyết định phải là Hôm nay (1), 7, 14 hoặc 30 ngày.")
    return value


PolicyHorizonDays = Annotated[Literal[1, 7, 14, 30], BeforeValidator(_coerce_policy_horizon_days)]

PolicyGroup = Literal["STOCKOUT", "SURGE", "OVERSTOCK_EXPIRY", "THIN_MARGIN"]
# The four columns of the board. RAISE_MIN_STOCK sits with RESTOCK: both are about goods that will not last.
PolicyLane = Literal["RESTOCK", "TRANSFER", "CLEAR_STOCK", "REVIEW_PRICE"]
PolicyKind = Literal["RESTOCK", "RAISE_MIN_STOCK", "CLEAR_STOCK", "REVIEW_PRICE"]
PolicyActionCode = Literal[
    "TRANSFER", "BUY", "REFERENCE_SHORTFALL", "RAISE_MIN_STOCK", "PRIORITIZE_STOCK", "PAUSE_BUYING", "CLEAR_STOCK", "REVIEW_PRICE"
]
PolicySeverity = Literal["CRITICAL", "WARNING", "INFO"]
# READY: can be approved now. NEEDS_SETUP: an input is missing. DOCUMENT_OPEN: drafts or a decision already exist.
PolicyCardState = Literal["READY", "NEEDS_SETUP", "DOCUMENT_OPEN"]
DemandBasis = Literal["FORECAST", "RECENT_SALES", "BENCHMARK"]
FulfillmentMode = Literal[
    "TRANSFER_FROM_CENTRAL",
    "TRANSFER_FROM_PEER_STORE",
    "HYBRID_TRANSFER_AND_BUY",
    "BUY_FROM_SUPPLIER",
]
ConflictCode = Literal["NEAR_EXPIRY", "SELLING_AT_LOSS"]


class PolicyFulfillmentPlan(BaseModel):
    """3-tier capital-optimal waterfall: Central Warehouse (0 ₫) -> Surplus Peer Store (0 ₫) -> Supplier Buy."""

    model_config = ConfigDict(extra="forbid")

    mode: FulfillmentMode
    required_units: int = Field(ge=0)
    target_stock_units: int = Field(ge=0)
    transfer_qty: int = Field(default=0, ge=0)
    central_transfer_qty: int = Field(default=0, ge=0)
    peer_transfer_qty: int = Field(default=0, ge=0)
    buy_qty: int = Field(default=0, ge=0)
    central_location_id: str | None = None
    central_location_name: str | None = None
    central_available_before: int = Field(default=0, ge=0)
    central_remaining_after: int = Field(default=0, ge=0)
    peer_location_id: str | None = None
    peer_location_name: str | None = None
    peer_surplus_before: int = Field(default=0, ge=0)
    peer_remaining_after: int = Field(default=0, ge=0)
    transfer_source_id: str | None = None
    transfer_source_name: str | None = None
    branch_stock_after: int = Field(default=0, ge=0)
    branch_cover_days_after: float | None = None
    supplier_id: str | None = None
    supplier_name: str | None = None
    unit_cost_vnd: int | None = None
    estimated_buy_cost_vnd: int | None = None
    estimated_savings_vnd: int | None = None
    expected_gross_margin_pct: float | None = None
    summary_vi: str


class PolicyDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["TRANSFER", "PURCHASE_ORDER", "PLAN", "PROPOSAL"]
    document_id: str
    code: str
    status: str
    status_label_vi: str
    href: str


class PolicyConflict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: ConflictCode
    message_vi: str


class PolicyActionLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: PolicyActionCode
    text_vi: str
    base_qty: int | None = Field(default=None, ge=0)
    purchase_qty: int | None = Field(default=None, ge=0)
    purchase_unit: str | None = None
    unit_conversion_factor: int | None = None
    min_purchase_qty: int | None = None
    purchase_multiple: int | None = None
    source_location_id: str | None = None
    source_location_name: str | None = None
    source_surplus_units: int | None = Field(default=None, ge=0)
    lead_time_days: int | None = Field(default=None, ge=0)
    supplier_name: str | None = None
    estimated_cost_vnd: str | None = None


class PolicySurge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    window_days: int
    current_units: int
    previous_units: int
    current_orders: int
    previous_orders: int
    growth_pct: float | None = None


class PolicyCard(BaseModel):
    model_config = ConfigDict(extra="forbid")

    card_id: str
    kind: PolicyKind
    lane: PolicyLane
    groups: list[PolicyGroup]
    severity: PolicySeverity
    badge_vi: str
    proposal_vi: str
    image_url: str | None = None
    product_id: str
    product_public_id: str
    product_code: str | None = None
    product_name: str
    category: str
    unit: str
    location_id: str | None = None
    location_name: str
    headline_vi: str
    sellable_units: int = Field(ge=0)
    inbound_units: int = Field(ge=0)
    open_draft_units: int = Field(ge=0)
    daily_units: float | None = None
    daily_basis: DemandBasis | None = None
    horizon_days: int
    demand_in_horizon_units: float | None = None
    days_of_cover: float | None = None
    near_expiry_units: int = Field(default=0, ge=0)
    earliest_expiry_date: date | None = None
    minimum_stock_units: int = Field(default=0, ge=0)
    excess_units: int = Field(default=0, ge=0)
    central_units: int | None = Field(default=None, ge=0)
    central_location_id: str | None = None
    central_name: str | None = None
    fulfillment_plan: PolicyFulfillmentPlan | None = None
    financial_impact_vnd: int | None = Field(default=None, ge=0)
    financial_impact_label_vi: str | None = None
    capital_saved_vnd: int | None = Field(default=None, ge=0)
    online_waiting_customers: int = Field(default=0, ge=0)
    unit_cost_vnd: int | None = Field(default=None, ge=0)
    growth_pct: float | None = None
    recent_daily_units: list[int] = Field(default_factory=list)
    surge: PolicySurge | None = None
    gross_margin_pct: float | None = None
    average_price_vnd: int | None = None
    list_price_vnd: int | None = None
    suggested_price_vnd: int | None = None
    suggested_discount_pct: int | None = None
    policy_title_vi: str
    actions: list[PolicyActionLine]
    conflicts: list[PolicyConflict] = Field(default_factory=list)
    state: PolicyCardState
    state_note_vi: str | None = None
    setup_href: str | None = None
    setup_label_vi: str | None = None
    documents: list[PolicyDocument] = Field(default_factory=list)


class PolicyBoardKpis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stockout_count: int = Field(ge=0)
    stockout_critical_count: int = Field(ge=0)
    surge_count: int = Field(ge=0)
    pending_approval_count: int = Field(ge=0)
    in_progress_count: int = Field(ge=0)
    revenue_at_risk_vnd: int = Field(default=0, ge=0)
    zero_cost_transfer_count: int = Field(default=0, ge=0)
    zero_cost_capital_saved_vnd: int | None = Field(default=None, ge=0)
    clearance_and_price_count: int = Field(default=0, ge=0)
    clearance_salvage_vnd: int = Field(default=0, ge=0)
    executed_recent_count: int = Field(default=0, ge=0)
    executed_protected_vnd: int = Field(default=0, ge=0)


class PolicyBoardLocation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_code: str
    location_name: str
    is_store: bool
    undecided_count: int = Field(ge=0)
    urgent_count: int = Field(ge=0)


class PolicyBoardResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    generated_at: datetime
    as_of_sales_date: date | None = None
    data_classification: str
    horizon_days: int
    service_level: ServiceLevelCode
    surge_threshold_pct: float
    imminent_days: float
    cost_visible: bool
    can_approve: bool
    can_submit: bool
    notice_vi: str | None = None
    kpis: PolicyBoardKpis
    group_counts: dict[PolicyGroup, int]
    lane_counts: dict[PolicyLane, int]
    undecided_count: int = Field(ge=0)
    chain_undecided_count: int = Field(ge=0)
    total: int = Field(ge=0)
    hidden_overstock_count: int = Field(default=0, ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    cards: list[PolicyCard]
    locations: list[PolicyBoardLocation]


class PolicyEvidenceDay(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: date
    sold_units: int | None = None
    forecast_units: float | None = None
    projected_stock_units: float | None = None


class PolicyEvidenceLot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lot_code: str
    remaining_units: int
    expiry_date: date | None = None
    days_left: int | None = None
    status_label_vi: str


class PolicyFormulaRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label_vi: str
    expression_vi: str
    value_vi: str


class PolicyEvidenceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    card: PolicyCard
    as_of_sales_date: date | None = None
    data_classification: str
    minimum_stock_units: int | None = None
    target_stock_units: int | None = None
    days: list[PolicyEvidenceDay]
    lots: list[PolicyEvidenceLot]
    formulas: list[PolicyFormulaRow]
    forecast_method_vi: str | None = None
    forecast_error_pct: float | None = None
    verification_note_vi: str


class PolicyDecisionRequest(BaseModel):
    """One product at one location. Quantities left out keep the suggested ones."""

    model_config = ConfigDict(extra="forbid")

    kind: PolicyKind
    product_id: str = Field(min_length=1, max_length=128)
    location_id: str | None = Field(default=None, max_length=40)
    horizon_days: PolicyHorizonDays = 7
    service_level: ServiceLevelCode = "SL_90"
    transfer_base_qty: int | None = Field(default=None, ge=0, le=1_000_000, strict=True)
    buy_purchase_qty: int | None = Field(default=None, ge=0, le=1_000_000, strict=True)
    # Pillar 2 closed-loop real execution inputs
    new_selling_price_vnd: int | None = Field(default=None, ge=500, le=1_000_000_000, strict=True)
    discount_pct: int | None = Field(default=None, ge=5, le=70, strict=True)
    publish_to_shop: bool = True
    notify_branch_managers: bool = True
    new_reorder_level: int | None = Field(default=None, ge=1, le=1_000_000, strict=True)
    acknowledge_conflicts: bool = False
    note: str | None = Field(default=None, max_length=400)
    idempotency_key: str = Field(min_length=8, max_length=48)

    @field_validator("note")
    @classmethod
    def _v_note(cls, val: str | None) -> str | None:
        return _clean_opt_text(val, label="Ghi chú", max_len=400)

    @field_validator("idempotency_key")
    @classmethod
    def _v_idem(cls, val: str) -> str:
        cleaned = val.strip()
        if not _IDEMPOTENCY_RE.fullmatch(cleaned):
            raise ValueError("Khóa chống gửi lặp không hợp lệ.")
        return cleaned


class PolicyDecisionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome: Literal["APPROVED", "SUBMITTED"]
    replayed: bool = False
    message_vi: str
    documents: list[PolicyDocument]
    execution_summary_vi: str | None = None
    price_audit_id: str | None = None
    previous_selling_price_vnd: int | None = None
    applied_selling_price_vnd: int | None = None
    campaign_code: str | None = None
    expiry_offer_id: str | None = None
    applied_reorder_level: int | None = None
    directive_code: str | None = None


class PolicyPriceRevertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    price_audit_id: str = Field(min_length=4, max_length=48)
    reason: str | None = Field(default=None, max_length=250)


class PolicyPriceRevertResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str
    product_name: str
    reverted_from_vnd: int
    restored_price_vnd: int
    price_audit_id: str
    message_vi: str


BatchActionType = Literal[
    "TRANSFER_CENTRAL",
    "TRANSFER_PEER",
    "BUY_SUPPLIER",
    "REVIEW_PRICE",
    "CLEAR_STOCK",
    "RAISE_MIN_STOCK",
]


class OptimizeBatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    budget_vnd: int = Field(ge=0, le=100_000_000_000)
    location_id: str | None = Field(default=None, max_length=40)
    horizon_days: PolicyHorizonDays = 7
    service_level: ServiceLevelCode = "SL_90"
    include_zero_cost_actions: bool = True


class OptimizeBatchItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_key: str
    action_type: BatchActionType
    kind: PolicyKind
    selected: bool = True
    product_id: str
    product_public_id: str
    product_code: str | None = None
    product_name: str
    unit: str
    location_id: str
    location_name: str
    source_location_id: str | None = None
    source_location_name: str | None = None
    supplier_id: str | None = None
    supplier_name: str | None = None
    quantity: int = Field(default=0, ge=0)
    max_available_qty: int | None = None
    unit_cost_vnd: int | None = None
    estimated_cash_out_vnd: int = Field(default=0, ge=0)
    capital_saved_vnd: int = Field(default=0, ge=0)
    protected_revenue_vnd: int = Field(default=0, ge=0)
    suggested_price_vnd: int | None = None
    suggested_discount_pct: int | None = None
    suggested_reorder_level: int | None = None
    priority_score: float = 0.0
    severity: PolicySeverity
    reason_vi: str


class OptimizeBatchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    budget_vnd: int
    available_cashflow_vnd: int | None = None
    cost_visible: bool
    zero_cost_items: list[OptimizeBatchItem]
    selected_buy_items: list[OptimizeBatchItem]
    deferred_buy_items: list[OptimizeBatchItem]
    total_buy_cost_vnd: int = Field(ge=0)
    remaining_budget_vnd: int = Field(ge=0)
    total_capital_saved_vnd: int = Field(ge=0)
    total_protected_revenue_vnd: int = Field(ge=0)
    zero_cost_count: int = Field(ge=0)
    selected_buy_count: int = Field(ge=0)
    deferred_buy_count: int = Field(ge=0)


class ExecuteBatchItemInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_key: str = Field(min_length=2, max_length=160)
    action_type: BatchActionType
    kind: PolicyKind
    product_id: str = Field(min_length=1, max_length=128)
    location_id: str = Field(min_length=1, max_length=40)
    source_location_id: str | None = Field(default=None, max_length=40)
    supplier_id: str | None = Field(default=None, max_length=40)
    quantity: int = Field(default=0, ge=0, le=1_000_000)
    unit_cost_vnd: int | None = Field(default=None, ge=0, le=1_000_000_000)
    new_selling_price_vnd: int | None = Field(default=None, ge=500, le=1_000_000_000)
    discount_pct: int | None = Field(default=None, ge=5, le=70)
    new_reorder_level: int | None = Field(default=None, ge=1, le=1_000_000)


class ExecuteBatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ExecuteBatchItemInput] = Field(min_length=1, max_length=80)
    horizon_days: PolicyHorizonDays = 7
    service_level: ServiceLevelCode = "SL_90"
    payment_mode: Literal["PAY_FULL", "PAY_PARTIAL", "RECORD_PAYABLE"] = "PAY_FULL"
    publish_clearances_to_shop: bool = True
    notify_branch_managers: bool = True
    note: str | None = Field(default=None, max_length=400)
    idempotency_key: str = Field(min_length=8, max_length=48)

    @field_validator("idempotency_key")
    @classmethod
    def _v_batch_idem(cls, val: str) -> str:
        cleaned = val.strip()
        if not _IDEMPOTENCY_RE.fullmatch(cleaned):
            raise ValueError("Khóa chống gửi lặp không hợp lệ.")
        return cleaned


class ExecuteBatchResultItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_key: str
    action_type: BatchActionType
    status: Literal["EXECUTED", "SKIPPED", "FAILED"]
    code: str | None = None
    href: str | None = None
    message_vi: str
    cash_deducted_vnd: int = 0
    capital_saved_vnd: int = 0


class ExecuteBatchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    executed_count: int
    skipped_count: int
    failed_count: int
    total_cash_deducted_vnd: int
    total_capital_saved_vnd: int
    created_transfer_codes: list[str] = Field(default_factory=list)
    created_receipt_codes: list[str] = Field(default_factory=list)
    updated_price_count: int = 0
    published_clearance_count: int = 0
    updated_reorder_count: int = 0
    results: list[ExecuteBatchResultItem]
    message_vi: str


class PolicyAiAdviseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: PolicyKind
    product_id: str = Field(min_length=1, max_length=128)
    location_id: str | None = Field(default=None, max_length=40)
    horizon_days: PolicyHorizonDays = 7
    service_level: ServiceLevelCode = "SL_90"
    what_if_qty: int | None = Field(default=None, ge=0, le=1_000_000)
    what_if_discount_pct: int | None = Field(default=None, ge=0, le=80)
    what_if_price_vnd: int | None = Field(default=None, ge=0, le=1_000_000_000)


AutoOutcomeCategory = Literal["TRANSFER", "PURCHASE", "PRICE_UPDATE", "CLEARANCE", "REORDER_LEVEL"]


class AutoOutcomeItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str
    category: AutoOutcomeCategory
    category_label_vi: str
    code: str
    product_id: str | None = None
    product_name: str
    location_name: str
    executed_at: datetime
    before_summary_vi: str
    after_summary_vi: str
    capital_saved_vnd: int | None = None
    post_revenue_vnd: int = 0
    rescued: bool = False
    status_label_vi: str
    href: str


class AutoOutcomeScoreboardResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    window_days: int
    cost_visible: bool
    total_executed_count: int = Field(ge=0)
    total_capital_saved_vnd: int | None = None
    post_decision_revenue_vnd: int = Field(ge=0)
    rescued_items_count: int = Field(ge=0)
    transfer_count: int = Field(ge=0)
    purchase_count: int = Field(ge=0)
    price_update_count: int = Field(ge=0)
    clearance_count: int = Field(ge=0)
    reorder_update_count: int = Field(ge=0)
    items: list[AutoOutcomeItem]


PipelineStage = Literal["PENDING", "IN_PROGRESS"]


class PolicyPipelineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["PLAN", "PROPOSAL"]
    item_id: str
    code: str
    title: str
    stage: PipelineStage
    status: str
    status_label_vi: str
    version: int
    location_name: str
    summary_vi: str
    created_by_name: str | None = None
    created_at: datetime
    decided_at: datetime | None = None
    href: str
    documents: list[PolicyDocument] = Field(default_factory=list)


class PolicyPipelineResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    can_approve: bool
    pending_count: int = Field(ge=0)
    in_progress_count: int = Field(ge=0)
    items: list[PolicyPipelineItem]
