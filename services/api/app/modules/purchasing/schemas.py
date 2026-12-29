from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.inventory.lot_schemas import DocumentLotItem, ReceivedLotLine, ReturnedLotLine

SupplierStatus = Literal["ACTIVE", "INACTIVE"]
PurchaseOrderStatus = Literal[
    "DRAFT",
    "SUBMITTED",
    "APPROVED",
    "PARTIALLY_RECEIVED",
    "RECEIVED",
    "CLOSED",
    "CANCELLED",
]
PurchaseOrderEventType = Literal[
    "CREATED_DRAFT",
    "SUBMITTED",
    "APPROVED",
    "RECEIPT_POSTED",
    "VENDOR_RETURN_POSTED",
    "REMAINING_CLOSED",
    "CANCELLED",
]
PaymentSettlementStatus = Literal[
    "UNPAID",
    "PARTIALLY_PAID",
    "PAID",
    "UNTRACKED_NO_AP_SCOPE",
]
SettlementMode = Literal["PAY_FULL", "PAY_PARTIAL", "CREDIT_PAY_LATER"]
DisbursementEntryType = Literal["DISBURSEMENT", "VENDOR_REFUND"]
DisbursementPaymentMethod = Literal["BANK_TRANSFER", "CASH"]
CashflowPeriodPreset = Literal["today", "7d", "30d", "mtd", "all", "custom"]
OverReceiptPolicy = Literal["STRICT_NO_OVER_RECEIPT"]
CostSnapshotEventType = Literal["RECEIPT_COSTED", "VENDOR_RETURN_COST_REVERSAL"]

_SUP_CODE_RE = re.compile(r"^[A-Za-z0-9._-]{2,48}$")
_IDEMPOTENCY_RE = r"^[A-Za-z0-9._:-]{1,64}$"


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


def _parse_nonneg_decimal(value: Decimal | int | float | str, *, field_label: str) -> Decimal:
    try:
        dec = Decimal(str(value).strip())
    except Exception as exc:
        raise ValueError(f"{field_label} không phải số hợp lệ.") from exc
    if not dec.is_finite() or dec < Decimal("0"):
        raise ValueError(f"{field_label} phải là số không âm.")
    if dec > Decimal("999999999999.99"):
        raise ValueError(f"{field_label} vượt quá giới hạn cho phép.")
    return dec.quantize(Decimal("0.01"))


class PurchasingLocationOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_code: str
    location_name: str
    location_type: str


class PurchasingProductOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str
    external_product_id: str
    product_code: str | None = None
    product_name: str
    category: str
    base_unit: str
    default_purchase_unit: str | None = None
    default_conversion_factor: int = 1
    selling_price: str | None = None
    reference_cost_price: str | None = None
    preferred_supplier_id: str | None = None
    preferred_supplier_name: str | None = None
    preferred_contract_unit_cost: str | None = None
    expiry_required: bool = False
    reorder_point: int | None = None


class PurchasingWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    ledger_active: bool
    payment_settlement_status: PaymentSettlementStatus = "UNTRACKED_NO_AP_SCOPE"
    payment_scope_note_vi: str
    locations: list[PurchasingLocationOption] = Field(default_factory=list)
    products: list[PurchasingProductOption] = Field(default_factory=list)
    active_suppliers_count: int = Field(ge=0)
    active_terms_count: int = Field(ge=0)
    draft_or_submitted_pos_count: int = Field(ge=0)
    approved_or_partial_pos_count: int = Field(ge=0)
    overdue_pos_count: int = Field(ge=0)
    pending_po_inbound_units: int = Field(ge=0)
    total_receipts_count: int = Field(ge=0)
    total_vendor_returns_count: int = Field(ge=0)
    replenishment_ready_products_count: int = Field(ge=0)
    verified_cost_pairs_count: int = Field(ge=0)


class CreateSupplierRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_code: str = Field(min_length=2, max_length=48)
    supplier_name: str = Field(min_length=2, max_length=200)
    contact_name: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=160)
    address: str | None = Field(default=None, max_length=300)
    tax_code: str | None = Field(default=None, max_length=48)
    default_lead_time_days: int = Field(default=3, ge=0, le=365)
    payment_terms_days: int = Field(default=0, ge=0, le=365)
    payment_terms_note: str | None = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("supplier_code")
    @classmethod
    def _v_code(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not _SUP_CODE_RE.fullmatch(cleaned):
            raise ValueError("Mã nhà cung cấp chỉ gồm chữ, số và ký tự . _ - (2–48 ký tự).")
        return cleaned

    @field_validator("supplier_name")
    @classmethod
    def _v_name(cls, value: str) -> str:
        return _clean_text(value, field_label="Tên nhà cung cấp", min_len=2, max_len=200)

    @field_validator("contact_name", "phone", "email", "address", "tax_code", "payment_terms_note", "notes")
    @classmethod
    def _v_opt(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Thông tin nhà cung cấp", max_len=1000)


class UpdateSupplierRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_name: str | None = Field(default=None, min_length=2, max_length=200)
    contact_name: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=160)
    address: str | None = Field(default=None, max_length=300)
    tax_code: str | None = Field(default=None, max_length=48)
    default_lead_time_days: int | None = Field(default=None, ge=0, le=365)
    payment_terms_days: int | None = Field(default=None, ge=0, le=365)
    payment_terms_note: str | None = Field(default=None, max_length=300)
    status: SupplierStatus | None = None
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("supplier_name")
    @classmethod
    def _v_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_text(value, field_label="Tên nhà cung cấp", min_len=2, max_len=200)

    @field_validator("contact_name", "phone", "email", "address", "tax_code", "payment_terms_note", "notes")
    @classmethod
    def _v_opt(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Thông tin nhà cung cấp", max_len=1000)


class SupplierItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_id: str
    supplier_code: str
    supplier_name: str
    contact_name: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    tax_code: str | None = None
    default_lead_time_days: int
    payment_terms_days: int
    payment_terms_note: str | None = None
    currency: str = "VND"
    status: SupplierStatus
    notes: str | None = None
    active_terms_count: int = 0
    open_pos_count: int = 0
    created_at: datetime
    updated_at: datetime


class SupplierListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[SupplierItem] = Field(default_factory=list)
    total: int = Field(ge=0)


class CreateSupplierTermRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_id: str = Field(min_length=5, max_length=36)
    product_id: str = Field(min_length=1, max_length=128)
    supplier_product_code: str | None = Field(default=None, max_length=80)
    purchase_unit: str = Field(min_length=1, max_length=32)
    base_stock_unit: str | None = Field(default=None, max_length=32)
    unit_conversion_factor: int = Field(default=1, ge=1, le=100_000)
    contract_unit_price: Decimal | int | float | str
    lead_time_days: int = Field(default=3, ge=0, le=365)
    moq_purchase_units: int = Field(default=1, ge=1, le=1_000_000)
    order_multiple_purchase_units: int = Field(default=1, ge=1, le=100_000)
    safety_stock_units: int | None = Field(default=None, ge=0, le=1_000_000)
    is_preferred: bool = False
    is_active: bool = True
    notes: str | None = Field(default=None, max_length=400)

    @field_validator("purchase_unit")
    @classmethod
    def _v_pu(cls, value: str) -> str:
        return _clean_text(value, field_label="Đơn vị đặt mua", min_len=1, max_len=32)

    @field_validator("base_stock_unit", "supplier_product_code", "notes")
    @classmethod
    def _v_opt(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Thông tin điều khoản", max_len=400)

    @field_validator("contract_unit_price")
    @classmethod
    def _v_price(cls, value: Decimal | int | float | str) -> Decimal:
        return _parse_nonneg_decimal(value, field_label="Đơn giá hợp đồng theo đơn vị mua")


class UpdateSupplierTermRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_product_code: str | None = Field(default=None, max_length=80)
    purchase_unit: str | None = Field(default=None, min_length=1, max_length=32)
    base_stock_unit: str | None = Field(default=None, min_length=1, max_length=32)
    unit_conversion_factor: int | None = Field(default=None, ge=1, le=100_000)
    contract_unit_price: Decimal | int | float | str | None = None
    lead_time_days: int | None = Field(default=None, ge=0, le=365)
    moq_purchase_units: int | None = Field(default=None, ge=1, le=1_000_000)
    order_multiple_purchase_units: int | None = Field(default=None, ge=1, le=100_000)
    safety_stock_units: int | None = Field(default=None, ge=0, le=1_000_000)
    clear_safety_stock: bool = False
    is_preferred: bool | None = None
    is_active: bool | None = None
    notes: str | None = Field(default=None, max_length=400)

    @field_validator("purchase_unit", "base_stock_unit")
    @classmethod
    def _v_unit(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_text(value, field_label="Đơn vị tính", min_len=1, max_len=32)

    @field_validator("supplier_product_code", "notes")
    @classmethod
    def _v_opt(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Thông tin điều khoản", max_len=400)

    @field_validator("contract_unit_price")
    @classmethod
    def _v_price(cls, value: Decimal | int | float | str | None) -> Decimal | None:
        if value is None:
            return None
        return _parse_nonneg_decimal(value, field_label="Đơn giá hợp đồng theo đơn vị mua")


class SupplierProductTermItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    term_id: str
    supplier_id: str
    supplier_code: str
    supplier_name: str
    product_id: str
    external_product_id: str
    product_code: str | None = None
    product_name: str
    category: str
    supplier_product_code: str | None = None
    purchase_unit: str
    base_stock_unit: str
    unit_conversion_factor: int
    contract_unit_price: str | None = None
    contract_base_unit_cost: str | None = None
    lead_time_days: int
    moq_purchase_units: int
    moq_base_units: int
    order_multiple_purchase_units: int
    safety_stock_units: int | None = None
    is_preferred: bool
    is_active: bool
    notes: str | None = None
    updated_at: datetime


class SupplierTermListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[SupplierProductTermItem] = Field(default_factory=list)
    total: int = Field(ge=0)


class PurchaseOrderLineInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=1, max_length=128)
    ordered_purchase_qty: int = Field(ge=1, le=1_000_000)
    po_unit_price_purchase: Decimal | int | float | str | None = None
    line_note: str | None = Field(default=None, max_length=300)

    @field_validator("po_unit_price_purchase")
    @classmethod
    def _v_price(cls, value: Decimal | int | float | str | None) -> Decimal | None:
        if value is None:
            return None
        return _parse_nonneg_decimal(value, field_label="Đơn giá đặt mua")

    @field_validator("line_note")
    @classmethod
    def _v_note(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Ghi chú dòng đơn mua", max_len=300)


class CreatePurchaseOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_id: str = Field(min_length=5, max_length=36)
    destination_location_id: str = Field(min_length=5, max_length=36)
    order_date: date | None = None
    expected_delivery_date: date | None = None
    note: str | None = Field(default=None, max_length=1000)
    idempotency_key: str | None = Field(default=None, pattern=_IDEMPOTENCY_RE)
    lines: list[PurchaseOrderLineInput] = Field(min_length=1, max_length=200)

    @field_validator("note")
    @classmethod
    def _v_note(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Ghi chú đơn mua hàng", max_len=1000)

    @model_validator(mode="after")
    def _v_unique_and_dates(self) -> CreatePurchaseOrderRequest:
        if self.order_date and self.expected_delivery_date and self.expected_delivery_date < self.order_date:
            raise ValueError("Ngày dự kiến giao hàng không được nhỏ hơn ngày lập đơn.")
        seen: set[str] = set()
        for line in self.lines:
            key = line.product_id.strip()
            if key in seen:
                raise ValueError(f"Sản phẩm '{key}' bị lặp lại trong cùng đơn mua hàng.")
            seen.add(key)
        return self


class PurchaseOrderActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=500)
    idempotency_key: str | None = Field(default=None, pattern=_IDEMPOTENCY_RE)

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Lý do thao tác đơn mua", max_len=500)


class PurchaseOrderLineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str
    external_product_id: str
    product_code: str | None = None
    product_name: str
    purchase_unit: str
    base_stock_unit: str
    unit_conversion_factor: int
    ordered_purchase_qty: int
    ordered_base_qty: int
    po_unit_price_purchase: str | None = None
    po_unit_cost_base: str | None = None
    line_ordered_amount: str | None = None
    lead_time_days_snapshot: int
    moq_purchase_units_snapshot: int
    received_accepted_base_qty: int
    damaged_at_receipt_base_qty: int
    shortage_at_receipt_base_qty: int
    closed_unfulfilled_base_qty: int
    remaining_base_qty: int
    returned_to_vendor_base_qty: int
    expiry_required: bool = False
    line_note: str | None = None


class PurchaseOrderEventItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    event_type: PurchaseOrderEventType
    from_status: str | None = None
    to_status: str
    reference_code: str | None = None
    note: str
    actor_display_name: str
    created_at: datetime


class GoodsReceiptLineInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=1, max_length=128)
    accepted_base_qty: int = Field(ge=0, le=10_000_000)
    damaged_base_qty: int = Field(default=0, ge=0, le=10_000_000)
    shortage_base_qty: int = Field(default=0, ge=0, le=10_000_000)
    close_discrepancy_qty: int = Field(default=0, ge=0, le=10_000_000)
    actual_unit_price_purchase: Decimal | int | float | str | None = None
    landed_extra_cost_amount: Decimal | int | float | str = Decimal("0.00")
    discrepancy_note: str | None = Field(default=None, max_length=300)
    # Units of `accepted_base_qty` by lot. Units not listed are received without a known lot.
    lots: list[ReceivedLotLine] = Field(default_factory=list, max_length=50)

    @field_validator("actual_unit_price_purchase")
    @classmethod
    def _v_actual_price(cls, value: Decimal | int | float | str | None) -> Decimal | None:
        if value is None:
            return None
        return _parse_nonneg_decimal(value, field_label="Đơn giá thực tế theo đơn vị mua")

    @field_validator("landed_extra_cost_amount")
    @classmethod
    def _v_landed(cls, value: Decimal | int | float | str) -> Decimal:
        return _parse_nonneg_decimal(value, field_label="Chi phí nhập hàng bổ sung")

    @field_validator("discrepancy_note")
    @classmethod
    def _v_note(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Ghi chú chênh lệch nhận hàng", max_len=300)

    @model_validator(mode="after")
    def _v_line_math(self) -> GoodsReceiptLineInput:
        if sum(lot.quantity for lot in self.lots) > self.accepted_base_qty:
            raise ValueError("Tổng số lượng các lô không được vượt quá số lượng nhận tốt.")
        if len({lot.lot_code.lower() for lot in self.lots}) != len(self.lots):
            raise ValueError("Một mã lô chỉ được nhập một lần cho mỗi sản phẩm.")
        disc_total = self.damaged_base_qty + self.shortage_base_qty
        if self.accepted_base_qty + disc_total <= 0:
            raise ValueError("Mỗi dòng phiếu nhận phải có số lượng nhận tốt, hỏng hoặc thiếu lớn hơn 0.")
        if self.close_discrepancy_qty > disc_total:
            raise ValueError("Số lượng đóng chênh lệch không được vượt quá tổng số hàng hỏng và thiếu giao.")
        if disc_total > 0 and not self.discrepancy_note:
            raise ValueError("Vui lòng nhập ghi chú lý do khi ghi nhận hàng hỏng hoặc giao thiếu.")
        if self.accepted_base_qty == 0 and self.landed_extra_cost_amount > Decimal("0"):
            raise ValueError("Không phân bổ chi phí nhập thêm khi dòng nhận không có sản phẩm đạt chuẩn nhập kho.")
        return self


class PostGoodsReceiptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_delivery_ref: str | None = Field(default=None, max_length=80)
    note: str | None = Field(default=None, max_length=500)
    idempotency_key: str | None = Field(default=None, pattern=_IDEMPOTENCY_RE)
    settlement_mode: SettlementMode | None = None
    payment_method: DisbursementPaymentMethod = "BANK_TRANSFER"
    upfront_paid_vnd: Decimal | int | float | str | None = None
    payment_due_date: date | None = None
    payment_note: str | None = Field(default=None, max_length=300)
    lines: list[GoodsReceiptLineInput] = Field(min_length=1, max_length=200)

    @field_validator("supplier_delivery_ref", "note")
    @classmethod
    def _v_opt(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Thông tin phiếu nhận hàng", max_len=500)

    @field_validator("payment_note")
    @classmethod
    def _v_pnote(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Ghi chú thanh toán", max_len=300)

    @field_validator("upfront_paid_vnd")
    @classmethod
    def _v_upfront(cls, value: Decimal | int | float | str | None) -> Decimal | None:
        if value is None:
            return None
        return _parse_nonneg_decimal(value, field_label="Số tiền trả trước")

    @model_validator(mode="after")
    def _v_unique(self) -> PostGoodsReceiptRequest:
        seen: set[str] = set()
        for line in self.lines:
            key = line.product_id.strip()
            if key in seen:
                raise ValueError(f"Sản phẩm '{key}' bị lặp lại trong cùng phiếu nhận hàng.")
            seen.add(key)
        if self.settlement_mode == "PAY_PARTIAL" and (
            self.upfront_paid_vnd is None or self.upfront_paid_vnd <= Decimal("0")
        ):
            raise ValueError("Khi chọn trả trước một phần, vui lòng nhập số tiền trả trước lớn hơn 0 ₫.")
        return self


class GoodsReceiptLineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str
    external_product_id: str
    product_code: str | None = None
    product_name: str
    purchase_unit: str
    base_stock_unit: str
    unit_conversion_factor: int
    accepted_base_qty: int
    damaged_base_qty: int
    shortage_base_qty: int
    close_discrepancy_qty: int
    returned_base_qty: int
    returnable_remaining_base_qty: int
    po_unit_cost_base_snapshot: str | None = None
    actual_unit_price_purchase: str | None = None
    landed_extra_cost_amount: str | None = None
    actual_unit_cost_base: str | None = None
    actual_line_total_cost: str | None = None
    discrepancy_note: str | None = None
    ledger_entry_public_id: str | None = None
    lots: list[DocumentLotItem] = Field(default_factory=list)


class GoodsReceiptItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    receipt_id: str
    receipt_code: str
    purchase_order_id: str
    po_code: str
    supplier_id: str
    supplier_name: str
    destination_location_id: str
    destination_location_name: str
    status: Literal["POSTED"] = "POSTED"
    supplier_delivery_ref: str | None = None
    total_accepted_base_qty: int
    total_damaged_base_qty: int
    total_shortage_base_qty: int
    total_actual_cost_amount: str | None = None
    paid_amount_vnd: str | None = None
    returned_credit_amount_vnd: str | None = None
    remaining_payable_vnd: str | None = None
    payment_due_date: date | None = None
    payment_settlement_status: PaymentSettlementStatus = "UNTRACKED_NO_AP_SCOPE"
    note: str | None = None
    received_by_display_name: str
    received_at: datetime
    idempotent_replay: bool = False
    lines: list[GoodsReceiptLineItem] = Field(default_factory=list)


class GoodsReceiptListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[GoodsReceiptItem] = Field(default_factory=list)
    total: int = Field(ge=0)


class VendorReturnLineInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=1, max_length=128)
    return_base_qty: int = Field(ge=1, le=10_000_000)
    line_reason: str | None = Field(default=None, max_length=300)
    # Needed only when the receipt brought several lots and just a part of them goes back.
    lots: list[ReturnedLotLine] | None = Field(default=None, max_length=50)

    @field_validator("line_reason")
    @classmethod
    def _v_reason(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Lý do trả hàng chi tiết", max_len=300)


class PostVendorReturnRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=500)
    idempotency_key: str | None = Field(default=None, pattern=_IDEMPOTENCY_RE)
    lines: list[VendorReturnLineInput] = Field(min_length=1, max_length=200)

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, value: str) -> str:
        return _clean_text(value, field_label="Lý do trả hàng nhà cung cấp", min_len=3, max_len=500)

    @model_validator(mode="after")
    def _v_unique(self) -> PostVendorReturnRequest:
        seen: set[str] = set()
        for line in self.lines:
            key = line.product_id.strip()
            if key in seen:
                raise ValueError(f"Sản phẩm '{key}' bị lặp lại trong cùng phiếu trả hàng.")
            seen.add(key)
        return self


class VendorReturnLineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str
    external_product_id: str
    product_code: str | None = None
    product_name: str
    return_base_qty: int
    unit_cost_base: str | None = None
    reversed_cost_amount: str | None = None  # what the supplier credits, at the receipt price
    inventory_value_amount: str | None = None  # stock value that left, at the average cost
    cost_difference_amount: str | None = None  # stock value minus supplier credit
    line_reason: str | None = None
    ledger_entry_public_id: str
    lots: list[DocumentLotItem] = Field(default_factory=list)


class VendorReturnItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    return_id: str
    return_code: str
    goods_receipt_id: str
    receipt_code: str
    purchase_order_id: str
    po_code: str
    supplier_id: str
    supplier_name: str
    location_id: str
    location_name: str
    status: Literal["POSTED"] = "POSTED"
    reason: str
    total_returned_base_qty: int
    total_reversed_cost_amount: str | None = None
    total_inventory_value_amount: str | None = None
    total_cost_difference_amount: str | None = None
    payment_settlement_status: PaymentSettlementStatus = "UNTRACKED_NO_AP_SCOPE"
    created_by_display_name: str
    returned_at: datetime
    idempotent_replay: bool = False
    lines: list[VendorReturnLineItem] = Field(default_factory=list)


class VendorReturnListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[VendorReturnItem] = Field(default_factory=list)
    total: int = Field(ge=0)


class PurchaseOrderItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purchase_order_id: str
    po_code: str
    supplier_id: str
    supplier_code: str
    supplier_name: str
    destination_location_id: str
    destination_location_code: str
    destination_location_name: str
    status: PurchaseOrderStatus
    order_date: date
    expected_delivery_date: date
    is_overdue: bool = False
    days_overdue: int = 0
    currency: str = "VND"
    over_receipt_policy: OverReceiptPolicy = "STRICT_NO_OVER_RECEIPT"
    payment_settlement_status: PaymentSettlementStatus = "UNTRACKED_NO_AP_SCOPE"
    payment_terms_days_snapshot: int
    total_ordered_amount: str | None = None
    total_received_actual_amount: str | None = None
    total_ordered_base_units: int
    total_received_base_units: int
    total_remaining_base_units: int
    note: str | None = None
    cancel_or_close_reason: str | None = None
    created_by_display_name: str
    submitted_by_display_name: str | None = None
    approved_by_display_name: str | None = None
    closed_by_display_name: str | None = None
    cancelled_by_display_name: str | None = None
    submitted_at: datetime | None = None
    approved_at: datetime | None = None
    completed_at: datetime | None = None
    closed_at: datetime | None = None
    cancelled_at: datetime | None = None
    created_at: datetime
    idempotent_replay: bool = False
    lines: list[PurchaseOrderLineItem] = Field(default_factory=list)
    receipts: list[GoodsReceiptItem] = Field(default_factory=list)
    vendor_returns: list[VendorReturnItem] = Field(default_factory=list)
    events: list[PurchaseOrderEventItem] = Field(default_factory=list)


class PurchaseOrderListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[PurchaseOrderItem] = Field(default_factory=list)
    total: int = Field(ge=0)


class PurchaseCostSnapshotItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: str
    location_id: str
    location_name: str
    product_id: str
    external_product_id: str
    product_code: str | None = None
    product_name: str
    supplier_id: str
    supplier_name: str
    purchase_order_id: str
    po_code: str
    goods_receipt_id: str
    receipt_code: str
    event_type: CostSnapshotEventType
    source_doc_code: str
    quantity_delta_base: int
    unit_cost_base: str | None = None
    line_total_cost_delta: str | None = None
    weighted_avg_verified_cost_after: str | None = None
    verified_costed_qty_after: int
    verified_cost_pool_after: str | None = None
    cost_basis_status: Literal["VERIFIED_RECEIPT_COST"] = "VERIFIED_RECEIPT_COST"
    occurred_at: datetime


class PurchaseCostSnapshotListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[PurchaseCostSnapshotItem] = Field(default_factory=list)
    total: int = Field(ge=0)


class QuickReceiptLineInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=1, max_length=128)
    quantity: int = Field(ge=1, le=10_000_000)
    unit_cost_vnd: Decimal | int | float | str
    landed_extra_cost_amount: Decimal | int | float | str = Decimal("0.00")
    new_selling_price_vnd: Decimal | int | float | str | None = None
    confirm_cost_above_selling_price: bool = False
    line_note: str | None = Field(default=None, max_length=300)
    lots: list[ReceivedLotLine] = Field(default_factory=list, max_length=50)

    @field_validator("unit_cost_vnd")
    @classmethod
    def _v_unit_cost(cls, value: Decimal | int | float | str) -> Decimal:
        dec = _parse_nonneg_decimal(value, field_label="Đơn giá nhập")
        if dec <= Decimal("0"):
            raise ValueError("Đơn giá nhập phải lớn hơn 0 ₫.")
        return dec

    @field_validator("landed_extra_cost_amount")
    @classmethod
    def _v_landed(cls, value: Decimal | int | float | str) -> Decimal:
        return _parse_nonneg_decimal(value, field_label="Chi phí vận chuyển / bốc xếp bổ sung")

    @field_validator("new_selling_price_vnd")
    @classmethod
    def _v_new_sell(cls, value: Decimal | int | float | str | None) -> Decimal | None:
        if value is None:
            return None
        dec = _parse_nonneg_decimal(value, field_label="Giá bán mới")
        if dec <= Decimal("0"):
            raise ValueError("Giá bán mới phải lớn hơn 0 ₫.")
        return dec

    @field_validator("line_note")
    @classmethod
    def _v_note(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Ghi chú dòng nhập hàng", max_len=300)

    @model_validator(mode="after")
    def _v_lots(self) -> QuickReceiptLineInput:
        if sum(lot.quantity for lot in self.lots) > self.quantity:
            raise ValueError("Tổng số lượng các lô không được vượt quá số lượng nhập kho.")
        if len({lot.lot_code.lower() for lot in self.lots}) != len(self.lots):
            raise ValueError("Một mã lô chỉ được nhập một lần cho mỗi sản phẩm.")
        return self


class CreateQuickReceiptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    destination_location_id: str = Field(min_length=5, max_length=36)
    supplier_id: str | None = Field(default=None, max_length=36)
    settlement_mode: SettlementMode = "PAY_FULL"
    payment_method: DisbursementPaymentMethod = "BANK_TRANSFER"
    upfront_paid_vnd: Decimal | int | float | str | None = None
    payment_due_date: date | None = None
    supplier_delivery_ref: str | None = Field(default=None, max_length=80)
    note: str | None = Field(default=None, max_length=500)
    idempotency_key: str | None = Field(default=None, pattern=_IDEMPOTENCY_RE)
    lines: list[QuickReceiptLineInput] = Field(min_length=1, max_length=200)

    @field_validator("supplier_id")
    @classmethod
    def _v_sup(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return value.strip()

    @field_validator("supplier_delivery_ref", "note")
    @classmethod
    def _v_opt(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Thông tin phiếu nhập nhanh", max_len=500)

    @field_validator("upfront_paid_vnd")
    @classmethod
    def _v_upfront(cls, value: Decimal | int | float | str | None) -> Decimal | None:
        if value is None:
            return None
        return _parse_nonneg_decimal(value, field_label="Số tiền trả trước")

    @model_validator(mode="after")
    def _v_all(self) -> CreateQuickReceiptRequest:
        seen: set[str] = set()
        for line in self.lines:
            key = line.product_id.strip()
            if key in seen:
                raise ValueError(f"Sản phẩm '{key}' bị lặp lại trong cùng phiếu nhập nhanh.")
            seen.add(key)
        if self.settlement_mode == "PAY_PARTIAL" and (
            self.upfront_paid_vnd is None or self.upfront_paid_vnd <= Decimal("0")
        ):
            raise ValueError("Khi chọn trả trước một phần, vui lòng nhập số tiền trả trước lớn hơn 0 ₫.")
        if self.settlement_mode == "CREDIT_PAY_LATER" and (
            self.upfront_paid_vnd is not None and self.upfront_paid_vnd > Decimal("0")
        ):
            raise ValueError("Phiếu ghi nợ trả sau không nhận số tiền trả trước; hãy chọn 'Trả trước một phần'.")
        return self


class SupplierDisbursementItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    disbursement_id: str
    disbursement_code: str
    supplier_id: str
    supplier_name: str
    goods_receipt_id: str | None = None
    receipt_code: str | None = None
    purchase_order_id: str | None = None
    po_code: str | None = None
    location_id: str
    location_code: str
    location_name: str
    entry_type: DisbursementEntryType
    payment_method: DisbursementPaymentMethod
    amount_vnd: str
    reference_note: str | None = None
    paid_at: datetime
    recorded_by_display_name: str
    created_at: datetime


class SupplierDisbursementListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[SupplierDisbursementItem] = Field(default_factory=list)
    total: int = Field(ge=0)
    total_disbursed_vnd: str = "0"
    total_refunded_vnd: str = "0"
    net_disbursed_vnd: str = "0"


class QuickReceiptResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purchase_order_id: str
    po_code: str
    receipt: GoodsReceiptItem
    disbursement: SupplierDisbursementItem | None = None
    idempotent_replay: bool = False


class CreateReceiptPaymentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount_vnd: Decimal | int | float | str
    payment_method: DisbursementPaymentMethod = "BANK_TRANSFER"
    reference_note: str | None = Field(default=None, max_length=300)
    paid_at: datetime | None = None
    idempotency_key: str | None = Field(default=None, pattern=_IDEMPOTENCY_RE)

    @field_validator("amount_vnd")
    @classmethod
    def _v_amt(cls, value: Decimal | int | float | str) -> Decimal:
        dec = _parse_nonneg_decimal(value, field_label="Số tiền chi trả nợ")
        if dec <= Decimal("0"):
            raise ValueError("Số tiền chi trả phải lớn hơn 0 ₫.")
        return dec

    @field_validator("reference_note")
    @classmethod
    def _v_note(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Ghi chú phiếu chi", max_len=300)


class ReceiptPaymentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    disbursement: SupplierDisbursementItem
    receipt: GoodsReceiptItem
    idempotent_replay: bool = False


class LocationCashflowBreakdown(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_code: str
    location_name: str
    location_type: str
    sales_cash_in_vnd: str
    purchase_cash_out_vnd: str
    net_operating_cashflow_vnd: str
    purchase_goods_value_vnd: str
    outstanding_payable_vnd: str
    inventory_capital_value_vnd: str


class PurchasingCashflowSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    currency: str = "VND"
    start_date: date
    end_date: date
    preset: CashflowPeriodPreset
    location_id: str | None = None
    location_name: str
    can_view_all_locations: bool
    sales_cash_in_vnd: str
    purchase_cash_out_vnd: str
    net_operating_cashflow_vnd: str
    purchase_goods_value_vnd: str
    outstanding_payable_vnd: str
    unpaid_receipts_count: int = Field(ge=0)
    disbursements_count: int = Field(ge=0)
    inventory_capital_value_vnd: str
    by_location: list[LocationCashflowBreakdown] = Field(default_factory=list)
    recent_disbursements: list[SupplierDisbursementItem] = Field(default_factory=list)
