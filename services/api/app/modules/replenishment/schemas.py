from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import re
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator, model_validator


def _coerce_horizon_days(value: object) -> int:
    if isinstance(value, bool) or isinstance(value, float):
        raise ValueError("Kỳ rà soát bổ sung phải là 7, 14 hoặc 30 ngày.")
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped.isdigit():
            raise ValueError("Kỳ rà soát bổ sung phải là 7, 14 hoặc 30 ngày.")
        value = int(stripped)
    if not isinstance(value, int) or value not in (7, 14, 30):
        raise ValueError("Kỳ rà soát bổ sung phải là 7, 14 hoặc 30 ngày.")
    return value


ReplenishmentScopeMode = Literal["LOCATION", "CHAIN_SKU"]
ReplenishmentHorizonDays = Annotated[Literal[7, 14, 30], BeforeValidator(_coerce_horizon_days)]
ServiceLevelCode = Literal["SL_80", "SL_90", "SL_95"]
ReplenishmentPlanStatus = Literal[
    "DRAFT",
    "PENDING_APPROVAL",
    "APPROVED",
    "REJECTED",
    "SUPERSEDED",
    "CANCELLED",
]
ReplenishmentExecutionStatus = Literal["NOT_EXECUTED", "DRAFTS_CREATED"]
ReplenishmentEligibilityStatus = Literal[
    "RECOMMENDED_BUY",
    "RECOMMENDED_TRANSFER",
    "RECOMMENDED_MIXED",
    "SUFFICIENT_INVENTORY_POSITION",
    "ABSTAINED_MISSING_INPUTS",
    "BUDGET_DEFERRED",
]
ReplenishmentBlockingReason = Literal[
    "STOCK_LEDGER_NOT_APPLIED",
    "PRODUCT_INACTIVE",
    "UNKNOWN_SYSTEM_LOCATION",
    "MISSING_VERIFIED_LOCATION_MAPPING",
    "INSUFFICIENT_QUANTITY_FORECAST_HISTORY",
    "FORECAST_NOT_READY_OR_MISMATCH",
    "MISSING_SUPPLIER_TERMS",
    "UNEXPLAINED_STORE_CALENDAR_GAPS",
]
ReplenishmentRiskFlag = Literal[
    "STOCKOUT_IMMINENT",
    "INTERMITTENT_OR_SPARSE_DEMAND",
    "HIGH_MOQ_OR_MULTIPLE_ROUNDING_UPLIFT",
    "CONTRACT_PRICE_ABOVE_VERIFIED_AVG_COST",
    "UNVERIFIED_OPENING_STOCK_COST",
    "OPEN_OVERDUE_SUPPLIER_PO",
    "BUDGET_TRIMMED_OR_DEFERRED",
]
PriorityTierCode = Literal["P1_CRITICAL", "P2_HIGH", "P3_MODERATE"]
RiskLevelCode = Literal["LOW", "MEDIUM", "HIGH"]
ForecastScopeKind = Literal["STORE_PRODUCT_QUANTITY", "PRODUCT_CHAIN_QUANTITY", "UNAVAILABLE"]
ReferenceShortfallBasis = Literal["FORECAST_DEMAND", "STOCK_THRESHOLD"]
REFERENCE_SHORTFALL_NOTE_VI = (
    "Ước tính lượng thiếu theo dự báo/nhịp bán — cần cấu hình điều khoản NCC để chốt quy cách đặt hàng"
)
UnitCostBasisSource = Literal[
    "SUPPLIER_CONTRACT_TERM",
    "VERIFIED_WEIGHTED_AVG_STOCK",
    "UNAVAILABLE",
]
VersionChangeKind = Literal["INITIAL_COMPUTATION", "MANAGER_ADJUSTMENT", "SNAPSHOT_REFRESH"]
PlanEventType = Literal[
    "CREATED_DRAFT",
    "ADJUSTED_VERSION",
    "SNAPSHOT_REFRESHED",
    "SUBMITTED",
    "APPROVED",
    "REJECTED",
    "CANCELLED",
    "DRAFTS_GENERATED",
    "OUTCOME_RECORDED",
]

SERVICE_LEVEL_Z_FACTORS: dict[ServiceLevelCode, Decimal] = {
    "SL_80": Decimal("0.8416"),
    "SL_90": Decimal("1.2816"),
    "SL_95": Decimal("1.6449"),
}

_IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9._:-]{2,64}$")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _clean_text(val: str, *, label: str, min_len: int, max_len: int) -> str:
    if _CONTROL_CHARS_RE.search(val):
        raise ValueError(f"{label} chứa ký tự điều khiển không hợp lệ.")
    cleaned = " ".join(val.strip().split())
    if len(cleaned) < min_len:
        raise ValueError(f"{label} cần tối thiểu {min_len} ký tự.")
    if len(cleaned) > max_len:
        raise ValueError(f"{label} không được vượt quá {max_len} ký tự.")
    return cleaned


def _clean_opt_text(val: str | None, *, label: str, max_len: int) -> str | None:
    if val is None:
        return None
    stripped = val.strip()
    if not stripped:
        return None
    return _clean_text(stripped, label=label, min_len=1, max_len=max_len)


def _parse_nonneg_int_vnd(value: Any, *, label: str) -> Decimal:
    if isinstance(value, bool) or isinstance(value, float):
        raise ValueError(f"{label} phải là số nguyên đồng (VND) không âm.")
    try:
        dec = Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{label} không phải số tiền VND hợp lệ.") from exc
    if not dec.is_finite() or dec < Decimal("0"):
        raise ValueError(f"{label} không được âm.")
    if dec > Decimal("999999999999"):
        raise ValueError(f"{label} vượt quá giới hạn cho phép.")
    if dec != dec.to_integral_value():
        raise ValueError(f"{label} phải là số nguyên đồng (1 VND).")
    return dec.quantize(Decimal("1"))


class ServiceLevelAssumptionOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: ServiceLevelCode
    label_vi: str
    nominal_coverage_pct: int
    safety_factor_z: str
    assumption_note_vi: str


class ReplenishmentLocationOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_code: str
    location_name: str
    location_type: str
    mapping_verified: bool
    mapped_channels: list[str] = Field(default_factory=list)


class ReplenishmentPolicyAssumptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    formula_version: Literal["replenish-policy-v1.0"] = "replenish-policy-v1.0"
    quantity_unit_basis: Literal["BASE_STOCK_UNITS_AND_INTEGER_PURCHASE_PACKS"] = (
        "BASE_STOCK_UNITS_AND_INTEGER_PURCHASE_PACKS"
    )
    forecast_metric_basis: Literal["QUANTITY_UNITS_SAME_SCOPE_ONLY"] = (
        "QUANTITY_UNITS_SAME_SCOPE_ONLY"
    )
    revenue_forecast_divided_to_sku: Literal[False] = False
    currency: Literal["VND"] = "VND"
    money_rounding_policy: Literal["VND_INTEGER_HALF_UP"] = "VND_INTEGER_HALF_UP"
    time_unit: Literal["CALENDAR_DAYS"] = "CALENDAR_DAYS"
    scope_mode: ReplenishmentScopeMode
    review_horizon_days: ReplenishmentHorizonDays
    target_service_level: ServiceLevelCode
    safety_factor_z: str
    is_guaranteed_fill_rate: Literal[False] = False
    is_probability_of_success_score: Literal[False] = False
    auto_order_execution_enabled: Literal[False] = False
    budget_cap_vnd: str | None = None
    include_open_drafts_in_position: bool
    allow_internal_transfer_before_buy: bool
    inventory_position_formula_vi: str
    target_stock_formula_vi: str
    rounding_and_budget_formula_vi: str


class DoubleCountIntegritySummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    open_po_balance_reconciled: bool
    in_transit_excluded_from_sellable: Literal[True] = True
    outbound_in_transit_not_subtracted_twice: Literal[True] = True
    donor_surplus_never_double_allocated: Literal[True] = True
    draft_orders_separated_from_confirmed_inbound: Literal[True] = True


class ReplenishmentWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    ledger_active: bool
    active_snapshot_id: str | None = None
    active_data_fingerprint: str | None = None
    active_forecast_suite_run_id: str | None = None
    formula_version: Literal["replenish-policy-v1.0"] = "replenish-policy-v1.0"
    no_auto_order_disclosure_vi: str
    same_scope_forecast_disclosure_vi: str
    locations: list[ReplenishmentLocationOption] = Field(default_factory=list)
    categories: list[str] = Field(default_factory=list)
    service_level_options: list[ServiceLevelAssumptionOption] = Field(default_factory=list)
    active_suppliers_count: int = Field(ge=0)
    active_terms_count: int = Field(ge=0)
    draft_plans_count: int = Field(ge=0)
    pending_approval_plans_count: int = Field(ge=0)
    approved_plans_count: int = Field(ge=0)
    drafts_created_plans_count: int = Field(ge=0)
    stale_pending_plans_count: int = Field(ge=0)


class ReplenishmentPolicyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope_mode: ReplenishmentScopeMode = "LOCATION"
    target_location_id: str | None = Field(default=None, max_length=40)
    category: str | None = Field(default=None, max_length=120)
    product_id: str | None = Field(default=None, max_length=128)
    review_horizon_days: ReplenishmentHorizonDays = 7
    target_service_level: ServiceLevelCode = "SL_90"
    budget_cap_vnd: Decimal | None = None
    include_open_drafts_in_position: bool = True
    allow_internal_transfer_before_buy: bool = True

    @field_validator("target_location_id", "category", "product_id")
    @classmethod
    def _v_opt(cls, val: str | None) -> str | None:
        return _clean_opt_text(val, label="Bộ lọc phạm vi bổ sung hàng", max_len=128)

    @field_validator("budget_cap_vnd", mode="before")
    @classmethod
    def _v_budget(cls, val: Any) -> Decimal | None:
        if val is None or val == "":
            return None
        return _parse_nonneg_int_vnd(val, label="Trần ngân sách đặt mua")

    @model_validator(mode="after")
    def _v_chain_target(self) -> ReplenishmentPolicyRequest:
        if self.scope_mode == "CHAIN_SKU" and not self.target_location_id:
            raise ValueError(
                "Chế độ bổ sung cấp chuỗi yêu cầu chọn kho hoặc cửa hàng nhận hàng đích."
            )
        return self


class ReplenishmentEvaluatedLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    line_id: str | None = None
    destination_location_id: str
    destination_location_code: str
    destination_location_name: str
    product_id: str
    external_product_id: str
    product_name: str
    category: str
    base_unit: str
    eligibility_status: ReplenishmentEligibilityStatus
    blocking_reasons: list[ReplenishmentBlockingReason] = Field(default_factory=list)

    # Inventory position breakdown
    on_hand_qty: int = Field(ge=0)
    reserved_qty: int = Field(ge=0)
    sellable_qty: int = Field(ge=0)
    inbound_in_transit_qty: int = Field(ge=0)
    confirmed_open_po_inbound_qty: int = Field(ge=0)
    open_draft_po_inbound_qty: int = Field(ge=0)
    open_draft_transfer_inbound_qty: int = Field(ge=0)
    inventory_position_qty: int = Field(ge=0)

    # Same-scope quantity forecast
    forecast_scope_kind: ForecastScopeKind
    forecast_horizon_days: int
    forecast_model_type: str | None = None
    forecast_window_units: float | None = None
    forecast_daily_demand_rate: float | None = None
    forecast_daily_uncertainty_sd: float | None = None
    forecast_wape_pct: float | None = None

    # Supplier & safety stock parameters
    supplier_id: str | None = None
    supplier_code: str | None = None
    supplier_name: str | None = None
    supplier_term_id: str | None = None
    purchase_unit: str | None = None
    unit_conversion_factor: int | None = None
    moq_purchase_units: int | None = None
    moq_base_units: int | None = None
    order_multiple_purchase_units: int | None = None
    lead_time_days: int | None = None
    protection_window_days: int | None = None
    configured_safety_stock_units: int | None = None
    computed_buffer_safety_stock_units: int | None = None
    effective_safety_stock_units: int | None = None
    target_stock_level_units: int | None = None
    raw_shortage_base_qty: int | None = None

    # Transfer-vs-Buy & Rounding
    donor_location_id: str | None = None
    donor_location_name: str | None = None
    donor_surplus_available_qty: int | None = None
    system_suggested_transfer_base_qty: int | None = None
    unconstrained_buy_purchase_qty: int | None = None
    system_suggested_buy_purchase_qty: int | None = None
    system_suggested_buy_base_qty: int | None = None
    rounding_uplift_base_qty: int | None = None

    # Costing
    unit_cost_basis_source: UnitCostBasisSource
    verified_weighted_avg_base_cost_vnd: str | None = None
    contract_purchase_unit_price_vnd: str | None = None
    estimated_buy_cost_vnd: str | None = None

    # Manager review overrides & effective quantities
    manager_transfer_base_qty: int | None = None
    manager_buy_purchase_qty: int | None = None
    manager_buy_base_qty: int | None = None
    manager_override_reason: str | None = None
    effective_transfer_base_qty: int | None = None
    effective_buy_purchase_qty: int | None = None
    effective_buy_base_qty: int | None = None
    effective_buy_cost_vnd: str | None = None

    # Priority, risk, explanation & execution draft links
    priority_score: float = Field(ge=0.0, le=100.0)
    priority_tier: PriorityTierCode
    is_probability_of_success: Literal[False] = False
    risk_level: RiskLevelCode
    risk_flags: list[ReplenishmentRiskFlag] = Field(default_factory=list)
    explanation_vi: str

    # How much is missing when no order quantity can be stated yet (never an order suggestion)
    reference_shortfall_units: int | None = Field(default=None, ge=0)
    reference_shortfall_basis: ReferenceShortfallBasis | None = None
    reference_shortfall_note_vi: str | None = None

    generated_po_id: str | None = None
    generated_po_code: str | None = None
    generated_po_status: str | None = None
    generated_transfer_id: str | None = None
    generated_transfer_code: str | None = None
    generated_transfer_status: str | None = None


class ReplenishmentComputationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    snapshot_id: str | None = None
    data_fingerprint: str | None = None
    forecast_suite_run_id: str | None = None
    assumptions: ReplenishmentPolicyAssumptions
    double_count_guards: DoubleCountIntegritySummary
    evaluated_lines_count: int = Field(ge=0)
    actionable_lines_count: int = Field(ge=0)
    transfer_recommended_lines_count: int = Field(ge=0)
    buy_recommended_lines_count: int = Field(ge=0)
    sufficient_stock_lines_count: int = Field(ge=0)
    abstained_missing_data_lines_count: int = Field(ge=0)
    budget_deferred_lines_count: int = Field(ge=0)
    total_recommended_transfer_base_qty: int = Field(ge=0)
    total_recommended_buy_base_qty: int = Field(ge=0)
    estimated_total_buy_cost_vnd: str | None = None
    budget_cap_vnd: str | None = None
    budget_remaining_vnd: str | None = None
    budget_utilization_pct: float | None = None
    lines: list[ReplenishmentEvaluatedLine] = Field(default_factory=list)


class CreateReplenishmentPlanRequest(ReplenishmentPolicyRequest):
    title: str = Field(min_length=3, max_length=180)
    notes: str | None = Field(default=None, max_length=1000)
    submit_immediately: bool = False
    idempotency_key: str | None = Field(default=None, max_length=64)

    @field_validator("title")
    @classmethod
    def _v_title(cls, val: str) -> str:
        return _clean_text(val, label="Tiêu đề kế hoạch bổ sung hàng", min_len=3, max_len=180)

    @field_validator("notes")
    @classmethod
    def _v_notes(cls, val: str | None) -> str | None:
        return _clean_opt_text(val, label="Ghi chú kế hoạch", max_len=1000)

    @field_validator("idempotency_key")
    @classmethod
    def _v_idem(cls, val: str | None) -> str | None:
        if val is None or not val.strip():
            return None
        cleaned = val.strip()
        if not _IDEMPOTENCY_RE.fullmatch(cleaned):
            raise ValueError("Khóa chống gửi lặp kế hoạch không hợp lệ.")
        return cleaned


class ReplenishmentLineAdjustmentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    line_id: str = Field(min_length=5, max_length=36)
    manager_transfer_base_qty: int | None = Field(default=None, ge=0, le=1_000_000)
    manager_buy_purchase_qty: int | None = Field(default=None, ge=0, le=1_000_000)
    override_reason: str = Field(min_length=3, max_length=400)

    @field_validator("manager_transfer_base_qty", "manager_buy_purchase_qty", mode="before")
    @classmethod
    def _v_int_qty(cls, val: Any) -> int | None:
        if val is None or val == "":
            return None
        if isinstance(val, bool) or isinstance(val, float) or not isinstance(val, int):
            raise ValueError("Số lượng điều chỉnh phải là số nguyên không âm.")
        return val

    @field_validator("override_reason")
    @classmethod
    def _v_reason(cls, val: str) -> str:
        return _clean_text(val, label="Lý do điều chỉnh dòng bổ sung", min_len=3, max_len=400)


class AdjustReplenishmentPlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(ge=1)
    budget_cap_vnd: Decimal | None = None
    clear_budget_cap: bool = False
    refresh_from_active_snapshot: bool = False
    change_note: str = Field(min_length=3, max_length=400)
    adjustments: list[ReplenishmentLineAdjustmentInput] = Field(default_factory=list, max_length=200)

    @field_validator("budget_cap_vnd", mode="before")
    @classmethod
    def _v_bcap(cls, val: Any) -> Decimal | None:
        if val is None or val == "":
            return None
        return _parse_nonneg_int_vnd(val, label="Trần ngân sách đặt mua")

    @field_validator("change_note")
    @classmethod
    def _v_cnote(cls, val: str) -> str:
        return _clean_text(val, label="Ghi chú phiên bản điều chỉnh", min_len=3, max_len=400)


class SubmitReplenishmentPlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str | None = Field(default=None, max_length=400)

    @field_validator("note")
    @classmethod
    def _v_note(cls, val: str | None) -> str | None:
        return _clean_opt_text(val, label="Ghi chú trình duyệt", max_len=400)


class ApproveReplenishmentPlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(ge=1)
    idempotency_key: str = Field(min_length=3, max_length=64)
    decision_reason: str | None = Field(default=None, max_length=500)
    link_decision_proposal: bool = True
    create_drafts_immediately: bool = False

    @field_validator("idempotency_key")
    @classmethod
    def _v_idem(cls, val: str) -> str:
        cleaned = val.strip()
        if not _IDEMPOTENCY_RE.fullmatch(cleaned):
            raise ValueError("Khóa chống gửi lặp phê duyệt không hợp lệ.")
        return cleaned

    @field_validator("decision_reason")
    @classmethod
    def _v_reason(cls, val: str | None) -> str | None:
        return _clean_opt_text(val, label="Ghi chú phê duyệt", max_len=500)


class RejectReplenishmentPlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: int | None = Field(default=None, ge=1)
    decision_reason: str = Field(min_length=5, max_length=500)

    @field_validator("decision_reason")
    @classmethod
    def _v_reason(cls, val: str) -> str:
        return _clean_text(val, label="Lý do từ chối kế hoạch", min_len=5, max_len=500)


class CreateReplenishmentDraftsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idempotency_key: str = Field(min_length=3, max_length=64)
    note: str | None = Field(default=None, max_length=400)

    @field_validator("idempotency_key")
    @classmethod
    def _v_idem(cls, val: str) -> str:
        cleaned = val.strip()
        if not _IDEMPOTENCY_RE.fullmatch(cleaned):
            raise ValueError("Khóa chống tạo trùng chứng từ nháp không hợp lệ.")
        return cleaned

    @field_validator("note")
    @classmethod
    def _v_note(cls, val: str | None) -> str | None:
        return _clean_opt_text(val, label="Ghi chú khởi tạo chứng từ nháp", max_len=400)


class EvaluateReplenishmentOutcomeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    window_days: ReplenishmentHorizonDays = 7
    feedback_summary: str | None = Field(default=None, max_length=800)

    @field_validator("feedback_summary")
    @classmethod
    def _v_fb(cls, val: str | None) -> str | None:
        return _clean_opt_text(val, label="Nhận xét thực thi bổ sung hàng", max_len=800)


class GeneratedPurchaseOrderDraftSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purchase_order_id: str
    po_code: str
    supplier_name: str
    destination_location_name: str
    status: str
    total_ordered_base_qty: int
    total_ordered_amount_vnd: str | None = None


class GeneratedTransferDraftSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transfer_id: str
    transfer_code: str
    source_location_name: str
    destination_location_name: str
    status: str
    total_requested_qty: int


class ReplenishmentOutcomeSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attribution_type: Literal["OBSERVATIONAL_BEFORE_AFTER_ONLY"] = (
        "OBSERVATIONAL_BEFORE_AFTER_ONLY"
    )
    causal_claim_allowed: Literal[False] = False
    window_days: ReplenishmentHorizonDays
    baseline_start_date: date
    baseline_end_date: date
    outcome_start_date: date
    outcome_end_date: date
    planned_buy_base_qty: int
    received_buy_base_qty: int
    planned_transfer_base_qty: int
    received_transfer_base_qty: int
    execution_adherence_pct: float
    stockout_pairs_current: int
    units_sold_before: int
    units_sold_after: int
    observed_days_after: int
    evaluation_status: Literal["AWAITING_OUTCOME_WINDOW", "PARTIAL_WINDOW_OBSERVED", "OBSERVATIONAL_READY"]
    evaluated_snapshot_id: str | None = None
    disclosure_vi: str
    feedback_summary: str | None = None
    evaluated_at: datetime


class ReplenishmentPlanVersionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: str
    version_number: int
    change_kind: VersionChangeKind
    pinned_snapshot_id: str | None = None
    change_note: str | None = None
    created_by_display_name: str
    created_at: datetime


class ReplenishmentPlanEventItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    version_number: int
    event_type: PlanEventType
    note: str | None = None
    actor_display_name: str
    created_at: datetime


class ReplenishmentPlanSummaryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_id: str
    plan_code: str
    title: str
    status: ReplenishmentPlanStatus
    execution_status: ReplenishmentExecutionStatus
    scope_mode: ReplenishmentScopeMode
    target_location_id: str | None = None
    target_location_name: str | None = None
    review_horizon_days: ReplenishmentHorizonDays
    target_service_level: ServiceLevelCode
    current_version: int
    pinned_snapshot_id: str | None = None
    is_snapshot_stale: bool
    actionable_lines_count: int
    abstained_lines_count: int
    recommended_transfer_base_qty: int
    recommended_buy_base_qty: int
    estimated_total_buy_cost_vnd: str | None = None
    budget_cap_vnd: str | None = None
    linked_decision_proposal_id: str | None = None
    created_by_display_name: str
    decided_by_display_name: str | None = None
    decided_at: datetime | None = None
    executed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ReplenishmentPlansListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ReplenishmentPlanSummaryItem] = Field(default_factory=list)
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)


class ReplenishmentPlanDetailResponse(ReplenishmentPlanSummaryItem):
    assumptions: ReplenishmentPolicyAssumptions
    double_count_guards: DoubleCountIntegritySummary
    notes: str | None = None
    decision_reason: str | None = None
    idempotent_replay: bool = False
    lines: list[ReplenishmentEvaluatedLine] = Field(default_factory=list)
    generated_po_drafts: list[GeneratedPurchaseOrderDraftSummary] = Field(default_factory=list)
    generated_transfer_drafts: list[GeneratedTransferDraftSummary] = Field(default_factory=list)
    versions: list[ReplenishmentPlanVersionItem] = Field(default_factory=list)
    events: list[ReplenishmentPlanEventItem] = Field(default_factory=list)
    outcome: ReplenishmentOutcomeSummary | None = None


class DashboardReplenishmentCandidateItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    destination_location_id: str
    destination_location_name: str
    external_product_id: str
    product_name: str
    base_unit: str
    eligibility_status: ReplenishmentEligibilityStatus
    priority_tier: PriorityTierCode
    priority_score: float = Field(ge=0.0, le=100.0)
    is_probability_of_success: Literal[False] = False
    inventory_position_qty: int = Field(ge=0)
    forecast_window_units: float | None = None
    recommended_transfer_base_qty: int | None = None
    recommended_buy_base_qty: int | None = None
    recommended_buy_purchase_qty: int | None = None
    purchase_unit: str | None = None
    donor_location_name: str | None = None
    supplier_name: str | None = None
    estimated_buy_cost_vnd: str | None = None
    evidence_summary_vi: str


class ReplenishmentOverviewSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    ledger_active: bool
    formula_version: Literal["replenish-policy-v1.0"] = "replenish-policy-v1.0"
    is_probability_of_success: Literal[False] = False
    pending_approval_plans_count: int = Field(ge=0)
    approved_plans_count: int = Field(ge=0)
    drafts_created_plans_count: int = Field(ge=0)
    actionable_candidates_count: int = Field(ge=0)
    abstained_missing_inputs_count: int = Field(ge=0)
    status_note_vi: str
    top_candidates: list[DashboardReplenishmentCandidateItem] = Field(default_factory=list)
