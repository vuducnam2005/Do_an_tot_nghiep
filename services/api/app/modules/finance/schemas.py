from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ReturnItemCondition = Literal["RESTOCKABLE", "DAMAGED"]
# An online order can be refunded without the goods coming back.
RecordedReturnCondition = Literal["RESTOCKABLE", "DAMAGED", "NOT_RETURNED"]
ReturnReasonCategory = Literal[
    "DEFECTIVE_PRODUCT",
    "WRONG_ITEM",
    "CUSTOMER_CHANGED_MIND",
    "PACKAGING_DAMAGE",
    "EXPIRY_ISSUE",
    "OTHER",
]
CustomerRefundMethod = Literal[
    "CASH_MANUAL",
    "BANK_TRANSFER_MANUAL",
    "CARD_POS_MANUAL",
    "EWALLET_MANUAL",
    "STORE_CREDIT_MANUAL",
    "NONE_UNPAID_ORDER",
]
CustomerRefundStatus = Literal[
    "PENDING_MANUAL",
    "REFUNDED_MANUAL",
    "NO_REFUND_UNPAID_ORDER",
]
# Returns of online orders are refunded on the order itself, so nobody can choose these for a counter return.
RecordedRefundMethod = CustomerRefundMethod | Literal["ONLINE_ORDER_REFUND"]
RecordedRefundStatus = CustomerRefundStatus | Literal["FOLLOW_ONLINE_ORDER"]
RefundExecutionMode = Literal["MANUAL_RECORD_ONLY_NO_LIVE_BANK"]
OriginalCostBasisStatus = Literal[
    "VERIFIED_WEIGHTED_AVG",
    "PARTIAL_OPENING_UNVERIFIED",
    "UNVERIFIED_OPENING_ONLY",
]
ProfitabilityCostCoverageStatus = Literal[
    "FULL_VERIFIED",
    "PARTIAL_VERIFIED",
    "NO_VERIFIED_COST",
    "NO_SALES_ACTIVITY",
]
ProfitMetricBasis = Literal["GROSS_PROFIT_PRE_OPERATING_EXPENSE_UNAPPROVED"]
ValuationMethodCode = Literal["WEIGHTED_AVERAGE_AT_ISSUE"]
OpeningValuationStatusCode = Literal["UNVERIFIED_OPENING_COST_UNKNOWN"]

_IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")


def _clean_text(value: str, *, field_label: str, min_len: int, max_len: int) -> str:
    if any(ord(ch) < 32 and ch not in ("\n", "\t") for ch in value):
        raise ValueError(f"{field_label} chứa ký tự điều khiển không hợp lệ.")
    cleaned = " ".join(value.strip().split())
    if len(cleaned) < min_len:
        raise ValueError(f"{field_label} cần tối thiểu {min_len} ký tự.")
    if len(cleaned) > max_len:
        raise ValueError(f"{field_label} không được vượt quá {max_len} ký tự.")
    return cleaned


def _clean_optional_text(value: str | None, *, field_label: str, max_len: int) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    return _clean_text(stripped, field_label=field_label, min_len=1, max_len=max_len)


def _parse_nonneg_int_vnd(raw: Any, *, field_label: str) -> Decimal:
    if isinstance(raw, bool) or isinstance(raw, float):
        raise ValueError(f"{field_label} không chấp nhận kiểu số thực dấu phẩy động (float/bool).")
    if isinstance(raw, int):
        val = Decimal(raw)
    elif isinstance(raw, Decimal):
        val = raw
    elif isinstance(raw, str):
        stripped = raw.strip()
        if not stripped:
            raise ValueError(f"{field_label} không được để trống.")
        try:
            val = Decimal(stripped)
        except InvalidOperation as exc:
            raise ValueError(f"{field_label} không phải số tiền VND hợp lệ.") from exc
    else:
        raise ValueError(f"{field_label} không hợp lệ.")
    if not val.is_finite() or val < 0:
        raise ValueError(f"{field_label} phải lớn hơn hoặc bằng 0.")
    if val != val.to_integral_value():
        raise ValueError(f"{field_label} VND phải là số nguyên (1 VND).")
    if val > Decimal("999999999999"):
        raise ValueError(f"{field_label} vượt quá giới hạn cho phép.")
    return val


class ReturnableSaleLineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sale_line_id: str
    line_number: int = Field(ge=1)
    product_id: str
    external_product_id_snapshot: str
    product_name_snapshot: str
    category_name_snapshot: str
    selling_unit_snapshot: str
    base_stock_unit_snapshot: str
    unit_conversion_factor_snapshot: int = Field(ge=1)
    unit_price_snapshot: str
    quantity_sold: int = Field(ge=1)
    issued_base_qty: int = Field(ge=1)
    already_returned_qty_sold: int = Field(ge=0)
    remaining_returnable_qty_sold: int = Field(ge=0)
    line_net_revenue_amount: str
    line_tax_amount: str
    line_grand_total_amount: str
    already_reversed_net_revenue_amount: str
    already_reversed_tax_amount: str
    remaining_refundable_line_amount: str
    cost_basis_status_at_issue: OriginalCostBasisStatus
    verified_unit_cost_base_at_issue: str | None = None
    verified_cogs_amount_at_issue: str | None = None


class ReturnableSaleOrderItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sale_id: str
    sale_code: str
    sale_date: date
    location_id: str
    location_code: str
    location_name: str
    customer_display_label: str
    currency: str = "VND"
    payment_method: str
    payment_status: Literal["UNPAID_MANUAL", "PAID_MANUAL"]
    net_revenue_amount: str
    tax_amount: str
    grand_total_amount: str
    already_refunded_amount: str
    remaining_order_refundable_amount: str
    outstanding_amount: str
    returns_count: int = Field(ge=0)
    has_remaining_returnable_qty: bool
    lines: list[ReturnableSaleLineItem] = Field(default_factory=list)


class ReturnableSalesListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ReturnableSaleOrderItem] = Field(default_factory=list)
    total: int = Field(ge=0)


class CustomerReturnLineInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sale_line_id: str = Field(min_length=5, max_length=36)
    item_condition: ReturnItemCondition = "RESTOCKABLE"
    return_quantity_sold: int = Field(ge=1, le=100_000)
    line_note: str | None = Field(default=None, max_length=300)

    @field_validator("return_quantity_sold", mode="before")
    @classmethod
    def _v_qty(cls, v: Any) -> int:
        if isinstance(v, bool) or isinstance(v, float) or not isinstance(v, int):
            raise ValueError("Số lượng trả hàng phải là số nguyên dương hợp lệ.")
        return v

    @field_validator("line_note")
    @classmethod
    def _v_note(cls, v: str | None) -> str | None:
        return _clean_optional_text(v, field_label="Ghi chú dòng trả hàng", max_len=300)


class CustomerReturnQuoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sale_id: str = Field(min_length=5, max_length=36)
    return_date: date | None = None
    refund_method: CustomerRefundMethod | None = None
    refund_status: CustomerRefundStatus | None = None
    refund_amount: Decimal | None = None
    lines: list[CustomerReturnLineInput] = Field(min_length=1, max_length=100)

    @field_validator("refund_amount", mode="before")
    @classmethod
    def _v_refund_amt(cls, v: Any) -> Decimal | None:
        if v is None or v == "":
            return None
        return _parse_nonneg_int_vnd(v, field_label="Số tiền hoàn thủ công")

    @model_validator(mode="after")
    def _v_unique_line_condition(self) -> CustomerReturnQuoteRequest:
        seen: set[tuple[str, str]] = set()
        for line in self.lines:
            key = (line.sale_line_id.strip(), line.item_condition)
            if key in seen:
                raise ValueError(
                    f"Dòng đơn bán '{line.sale_line_id}' với tình trạng '{line.item_condition}' bị lặp lại trong cùng phiếu trả."
                )
            seen.add(key)
        return self


class CreateCustomerReturnRequest(CustomerReturnQuoteRequest):
    return_reason_category: ReturnReasonCategory = "DEFECTIVE_PRODUCT"
    return_reason: str = Field(min_length=3, max_length=500)
    manual_refund_ref: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=1000)
    idempotency_key: str | None = Field(default=None, max_length=64)

    @field_validator("return_reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        return _clean_text(v, field_label="Lý do khách trả hàng", min_len=3, max_len=500)

    @field_validator("manual_refund_ref")
    @classmethod
    def _v_ref(cls, v: str | None) -> str | None:
        return _clean_optional_text(v, field_label="Mã chứng từ hoàn tiền", max_len=120)

    @field_validator("note")
    @classmethod
    def _v_order_note(cls, v: str | None) -> str | None:
        return _clean_optional_text(v, field_label="Ghi chú phiếu trả hàng", max_len=1000)

    @field_validator("idempotency_key")
    @classmethod
    def _v_idem(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        if not _IDEMPOTENCY_RE.fullmatch(cleaned):
            raise ValueError("Khóa chống gửi lặp phiếu trả hàng không hợp lệ.")
        return cleaned


class UpdateCustomerRefundRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refund_status: Literal["PENDING_MANUAL", "REFUNDED_MANUAL"]
    refund_method: Literal[
        "CASH_MANUAL",
        "BANK_TRANSFER_MANUAL",
        "CARD_POS_MANUAL",
        "EWALLET_MANUAL",
        "STORE_CREDIT_MANUAL",
    ] | None = None
    refund_amount: Decimal | None = None
    manual_refund_ref: str | None = Field(default=None, max_length=120)
    idempotency_key: str | None = Field(default=None, max_length=64)

    @field_validator("refund_amount", mode="before")
    @classmethod
    def _v_ref_amt(cls, v: Any) -> Decimal | None:
        if v is None or v == "":
            return None
        return _parse_nonneg_int_vnd(v, field_label="Số tiền hoàn thủ công")

    @field_validator("manual_refund_ref")
    @classmethod
    def _v_ref(cls, v: str | None) -> str | None:
        return _clean_optional_text(v, field_label="Mã chứng từ hoàn tiền", max_len=120)

    @field_validator("idempotency_key")
    @classmethod
    def _v_idem(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        if not _IDEMPOTENCY_RE.fullmatch(cleaned):
            raise ValueError("Khóa chống gửi lặp hoàn tiền không hợp lệ.")
        return cleaned


class CustomerReturnQuoteLineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sale_line_id: str
    external_product_id_snapshot: str
    product_name_snapshot: str
    selling_unit_snapshot: str
    base_stock_unit_snapshot: str
    item_condition: ReturnItemCondition
    return_quantity_sold: int = Field(ge=1)
    return_base_qty: int = Field(ge=1)
    remaining_qty_sold_after: int = Field(ge=0)
    reversed_net_revenue_amount: str
    reversed_tax_amount: str
    max_refundable_line_amount: str
    original_cost_basis_status: OriginalCostBasisStatus
    original_unit_cost_base: str | None = None
    original_line_cost_amount: str | None = None
    restocked_cogs_reversed_amount: str | None = None
    damaged_return_cost_amount: str | None = None


class CustomerReturnQuoteResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sale_id: str
    sale_code: str
    location_id: str
    location_name: str
    return_date: date
    currency: str = "VND"
    total_returned_items_count: int = Field(ge=1)
    total_returned_qty_sold: int = Field(ge=1)
    total_returned_base_qty: int = Field(ge=1)
    total_restocked_base_qty: int = Field(ge=0)
    total_damaged_base_qty: int = Field(ge=0)
    reversed_net_revenue_amount: str
    reversed_tax_amount: str
    max_refundable_amount: str
    effective_refund_amount: str
    effective_refund_method: CustomerRefundMethod
    effective_refund_status: CustomerRefundStatus
    debt_reduction_amount: str  # part of the goods' price taken off what the customer still owes
    outstanding_after_amount: str
    refund_execution_mode: RefundExecutionMode = "MANUAL_RECORD_ONLY_NO_LIVE_BANK"
    has_unverified_cost_lines: bool
    verified_restocked_cogs_reversed_amount: str | None = None
    verified_damaged_cost_amount: str | None = None
    lines: list[CustomerReturnQuoteLineItem] = Field(default_factory=list)


class CustomerReturnLineView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    return_line_id: str
    sale_line_id: str | None = None
    product_id: str
    external_product_id_snapshot: str
    product_name_snapshot: str
    category_name_snapshot: str
    selling_unit_snapshot: str
    base_stock_unit_snapshot: str
    unit_conversion_factor_snapshot: int = Field(ge=1)
    item_condition: RecordedReturnCondition
    return_quantity_sold: int = Field(ge=1)
    return_base_qty: int = Field(ge=1)
    reversed_net_revenue_amount: str
    reversed_tax_amount: str
    max_refundable_line_amount: str
    original_cost_basis_status: OriginalCostBasisStatus
    original_unit_cost_base: str | None = None
    original_line_cost_amount: str | None = None
    restocked_cogs_reversed_amount: str | None = None
    damaged_return_cost_amount: str | None = None
    restock_ledger_entry_public_id: str | None = None
    damage_writeoff_ledger_entry_public_id: str | None = None
    line_note: str | None = None


class CustomerReturnSummaryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    return_id: str
    return_code: str
    status: Literal["POSTED"] = "POSTED"
    sale_origin: Literal["COUNTER", "ONLINE"] = "COUNTER"
    # Counter sale id, empty for a return of an online order; then online_order_id opens the order.
    sale_id: str | None = None
    online_order_id: str | None = None
    sale_code: str
    sale_date: date
    return_date: date
    location_id: str
    location_code: str
    location_name: str
    customer_display_label: str
    currency: str = "VND"
    return_reason_category: ReturnReasonCategory
    return_reason: str
    total_returned_items_count: int = Field(ge=1)
    total_returned_qty_sold: int = Field(ge=1)
    total_returned_base_qty: int = Field(ge=1)
    total_restocked_base_qty: int = Field(ge=0)
    total_damaged_base_qty: int = Field(ge=0)
    total_not_returned_base_qty: int = Field(default=0, ge=0)
    reversed_net_revenue_amount: str
    reversed_tax_amount: str
    max_refundable_amount: str
    refund_amount: str
    refund_method: RecordedRefundMethod
    refund_status: RecordedRefundStatus
    refund_execution_mode: RefundExecutionMode = "MANUAL_RECORD_ONLY_NO_LIVE_BANK"
    manual_refund_ref: str | None = None
    has_unverified_cost_lines: bool
    verified_restocked_cogs_reversed_amount: str | None = None
    verified_damaged_cost_amount: str | None = None
    created_by_display_name: str
    refunded_by_display_name: str | None = None
    refunded_at: datetime | None = None
    created_at: datetime


class CustomerReturnDetailResponse(CustomerReturnSummaryItem):
    note: str | None = None
    idempotent_replay: bool = False
    lines: list[CustomerReturnLineView] = Field(default_factory=list)


class CustomerReturnsListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[CustomerReturnSummaryItem] = Field(default_factory=list)
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)


class ProductProfitabilityRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str
    external_product_id: str
    product_code: str | None = None
    product_name: str
    category: str
    sold_base_units: int = Field(ge=0)
    operational_sold_base_units: int = Field(ge=0)
    returned_base_units: int = Field(ge=0)
    restocked_base_units: int = Field(ge=0)
    damaged_base_units: int = Field(ge=0)
    return_rate_units_pct: float | None = None
    gross_sales_revenue_vnd: str
    customer_returns_revenue_vnd: str
    net_revenue_after_returns_vnd: str
    cost_coverage_status: ProfitabilityCostCoverageStatus
    cost_coverage_revenue_pct: float | None = None
    verified_scope_net_revenue_vnd: str
    unverified_scope_net_revenue_vnd: str
    verified_net_cogs_vnd: str | None = None
    verified_damaged_return_cost_vnd: str | None = None
    verified_gross_profit_vnd: str | None = None
    verified_gross_margin_pct: float | None = None
    total_net_cogs_vnd: str | None = None
    total_gross_profit_vnd: str | None = None
    total_gross_margin_pct: float | None = None


class CategoryProfitabilityRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: str
    sold_base_units: int = Field(ge=0)
    returned_base_units: int = Field(ge=0)
    net_revenue_after_returns_vnd: str
    cost_coverage_status: ProfitabilityCostCoverageStatus
    cost_coverage_revenue_pct: float | None = None
    verified_scope_net_revenue_vnd: str
    unverified_scope_net_revenue_vnd: str
    verified_net_cogs_vnd: str | None = None
    verified_gross_profit_vnd: str | None = None
    verified_gross_margin_pct: float | None = None
    total_gross_profit_vnd: str | None = None


class LocationProfitabilityRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_code: str
    location_name: str
    sold_base_units: int = Field(ge=0)
    returned_base_units: int = Field(ge=0)
    return_rate_units_pct: float | None = None
    gross_sales_revenue_vnd: str
    customer_returns_revenue_vnd: str
    net_revenue_after_returns_vnd: str
    cost_coverage_status: ProfitabilityCostCoverageStatus
    cost_coverage_revenue_pct: float | None = None
    verified_scope_net_revenue_vnd: str
    unverified_scope_net_revenue_vnd: str
    verified_net_cogs_vnd: str | None = None
    verified_gross_profit_vnd: str | None = None
    verified_gross_margin_pct: float | None = None
    total_gross_profit_vnd: str | None = None


class DailyProfitabilityPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: date
    gross_sales_revenue_vnd: str
    customer_returns_revenue_vnd: str
    net_revenue_after_returns_vnd: str
    cost_coverage_status: ProfitabilityCostCoverageStatus
    verified_scope_net_revenue_vnd: str
    verified_net_cogs_vnd: str | None = None
    verified_gross_profit_vnd: str | None = None
    total_gross_profit_vnd: str | None = None


class ProfitabilityReportResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    currency: str = "VND"
    data_classification: str
    is_demo: bool
    start_date: date | None = None
    end_date: date | None = None
    applied_location_id: str | None = None
    applied_category: str | None = None
    applied_product_id: str | None = None

    profit_metric_basis: ProfitMetricBasis = "GROSS_PROFIT_PRE_OPERATING_EXPENSE_UNAPPROVED"
    is_net_profit: bool = False
    is_enterprise_approved_accounting_standard: bool = False
    valuation_method: ValuationMethodCode = "WEIGHTED_AVERAGE_AT_ISSUE"
    opening_valuation_status: OpeningValuationStatusCode = "UNVERIFIED_OPENING_COST_UNKNOWN"
    accounting_scope_note_vi: str

    total_orders_count: int = Field(ge=0)
    confirmed_operational_orders_count: int = Field(ge=0)
    customer_returns_count: int = Field(ge=0)
    sold_base_units: int = Field(ge=0)
    operational_sold_base_units: int = Field(ge=0)
    returned_base_units: int = Field(ge=0)
    restocked_return_base_units: int = Field(ge=0)
    damaged_return_base_units: int = Field(ge=0)
    return_rate_units_pct: float | None = None
    overall_return_rate_revenue_pct: float | None = None

    gross_sales_revenue_vnd: str
    operational_gross_sales_revenue_vnd: str
    online_gross_sales_revenue_vnd: str = "0"
    historical_import_revenue_vnd: str
    customer_returns_revenue_vnd: str
    net_revenue_after_returns_vnd: str

    cost_coverage_status: ProfitabilityCostCoverageStatus
    cost_coverage_revenue_pct: float | None = None
    verified_lines_count: int = Field(ge=0)
    unverified_lines_count: int = Field(ge=0)

    total_net_cogs_vnd: str | None = None
    total_gross_profit_vnd: str | None = None
    total_gross_margin_pct: float | None = None

    verified_scope_gross_revenue_vnd: str
    verified_scope_returns_revenue_vnd: str
    verified_scope_net_revenue_vnd: str
    verified_gross_cogs_issued_vnd: str | None = None
    verified_restock_cogs_reversed_vnd: str | None = None
    verified_damaged_return_cost_vnd: str | None = None
    verified_net_cogs_vnd: str | None = None
    verified_gross_profit_vnd: str | None = None
    verified_gross_margin_pct: float | None = None

    unverified_scope_net_revenue_vnd: str
    unverified_operational_opening_revenue_vnd: str

    by_product: list[ProductProfitabilityRow] = Field(default_factory=list)
    by_category: list[CategoryProfitabilityRow] = Field(default_factory=list)
    by_location: list[LocationProfitabilityRow] = Field(default_factory=list)
    daily_series: list[DailyProfitabilityPoint] = Field(default_factory=list)


class StockValuationCoverageRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_code: str
    location_name: str
    product_id: str
    external_product_id: str
    product_code: str | None = None
    product_name: str
    category: str
    base_unit: str
    on_hand_quantity: int = Field(ge=0)
    opening_quantity: int = Field(ge=0)
    verified_costed_quantity: int = Field(ge=0)
    unverified_quantity: int = Field(ge=0)
    cost_coverage_status: Literal[
        "FULL_VERIFIED",
        "PARTIAL_OPENING_UNVERIFIED",
        "UNVERIFIED_OPENING_ONLY",
        "ZERO_ON_HAND",
    ]
    weighted_avg_verified_unit_cost: str | None = None
    verified_pool_value_vnd: str | None = None
    total_inventory_value_vnd: str | None = None
    reference_catalog_cost: str | None = None


class InventoryValuationCoverageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    currency: str = "VND"
    valuation_method: ValuationMethodCode = "WEIGHTED_AVERAGE_AT_ISSUE"
    opening_valuation_status: OpeningValuationStatusCode = "UNVERIFIED_OPENING_COST_UNKNOWN"
    opening_valuation_note_vi: str
    total_pairs_count: int = Field(ge=0)
    full_verified_pairs_count: int = Field(ge=0)
    partial_unverified_pairs_count: int = Field(ge=0)
    opening_only_unverified_pairs_count: int = Field(ge=0)
    total_on_hand_units: int = Field(ge=0)
    verified_costed_units: int = Field(ge=0)
    unverified_opening_units: int = Field(ge=0)
    unit_cost_coverage_pct: float | None = None
    verified_inventory_value_vnd: str | None = None
    total_inventory_value_vnd: str | None = None
    items: list[StockValuationCoverageRow] = Field(default_factory=list)


class CostDeclarationLineInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str = Field(min_length=1, max_length=36)
    quantity: int = Field(ge=1, strict=True, description="Units covered by the document, in the base stock unit.")


class CreateCostDeclarationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=1, max_length=128)
    unit_cost: Decimal = Field(gt=0, le=Decimal("1000000000"), max_digits=12, decimal_places=2)
    evidence_reference: str
    evidence_date: date
    reason: str
    lines: list[CostDeclarationLineInput] = Field(min_length=1, max_length=200)
    idempotency_key: str

    @field_validator("evidence_reference")
    @classmethod
    def _v_evidence(cls, v: str) -> str:
        return _clean_text(v, field_label="Số chứng từ", min_len=3, max_len=120)

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        return _clean_text(v, field_label="Lý do", min_len=5, max_len=300)

    @field_validator("idempotency_key")
    @classmethod
    def _v_idem(cls, v: str) -> str:
        if not _IDEMPOTENCY_RE.fullmatch(v):
            raise ValueError("Khóa chống gửi lặp không hợp lệ.")
        return v

    @model_validator(mode="after")
    def _v_locations(self) -> "CreateCostDeclarationRequest":
        if len({line.location_id for line in self.lines}) != len(self.lines):
            raise ValueError("Mỗi cửa hàng hoặc kho chỉ được khai một dòng.")
        return self


class VoidCostDeclarationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        return _clean_text(v, field_label="Lý do hủy", min_len=5, max_len=300)


class UncostedStockLocation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_name: str
    on_hand_quantity: int = Field(ge=0)
    uncosted_quantity: int = Field(ge=1)


class CostDeclarationLineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_name: str
    quantity: int = Field(ge=1)


class CostDeclarationItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    declaration_id: str
    declaration_code: str
    status: Literal["POSTED", "VOIDED"]
    unit_cost: str
    evidence_reference: str
    evidence_date: date
    reason: str
    created_by: str | None = None
    created_at: datetime
    voided_by: str | None = None
    voided_at: datetime | None = None
    void_reason: str | None = None
    lines: list[CostDeclarationLineItem] = Field(default_factory=list)
    covers_other_locations: bool = Field(
        default=False, description="True when the reader may not see every location of this declaration."
    )
    idempotent_replay: bool = False


class ProductCostDeclarationsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str
    product_name: str
    base_unit: str
    locations: list[UncostedStockLocation] = Field(default_factory=list)
    declarations: list[CostDeclarationItem] = Field(default_factory=list)


class CostDeclarationFilePreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filename: str = Field(min_length=1, max_length=255)
    file_content_base64: str = Field(min_length=1)
    reason: str

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, v: str) -> str:
        return _clean_text(v, field_label="Lý do", min_len=5, max_len=200)


class CostDeclarationFileRow(BaseModel):
    """One row of the file worth showing: a mistake, a price above the selling price, or a sample."""

    model_config = ConfigDict(extra="forbid")

    row_number: int = Field(ge=1)
    product_code: str = ""
    product_name: str = ""
    units: int | None = None
    unit_cost: str | None = None
    message: str = ""


class CostDeclarationFilePreviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_rows: int = Field(ge=0)
    unpriced_rows: int = Field(ge=0, description="Rows left without a price; they are skipped.")
    already_costed_rows: int = Field(ge=0, description="Priced rows whose goods all have a cost by now; also skipped.")
    error_rows: int = Field(ge=0)
    above_selling_price_rows: int = Field(ge=0)
    products_count: int = Field(ge=0)
    total_units: int = Field(ge=0)
    total_value: str
    errors: list[CostDeclarationFileRow] = Field(default_factory=list, description="At most 100.")
    above_selling_price: list[CostDeclarationFileRow] = Field(default_factory=list, description="At most 100.")
    sample: list[CostDeclarationFileRow] = Field(default_factory=list, description="First rows as the server read them.")
    entries: list[CreateCostDeclarationRequest] = Field(
        default_factory=list, description="What to send to /cost-declarations/batch, in parts. Empty while rows are wrong."
    )


class CreateCostDeclarationsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[CreateCostDeclarationRequest] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def _v_keys(self) -> "CreateCostDeclarationsRequest":
        if len({item.idempotency_key for item in self.items}) != len(self.items):
            raise ValueError("Mỗi phiếu khai cần một khóa chống gửi lặp riêng.")
        return self


class CostDeclarationBatchResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idempotency_key: str
    declaration_code: str | None = Field(default=None, description="Empty when this one was refused.")
    message: str = ""


class CostDeclarationBatchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    results: list[CostDeclarationBatchResult]
