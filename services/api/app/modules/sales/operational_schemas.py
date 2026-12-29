from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.commerce.pack_photos import PhotoStatus

OperationalSaleStatus = Literal["DRAFT", "CONFIRMED", "CANCELLED"]
CustomerMode = Literal["ANONYMOUS", "EXTERNAL_REF"]
DiscountType = Literal["NONE", "PERCENT", "FIXED_AMOUNT"]
TaxMode = Literal["TAX_EXEMPT_OR_EXCLUDED", "VAT_EXCLUSIVE"]
RoundingPolicy = Literal["VND_INTEGER_HALF_UP"]
ManualPaymentMethod = Literal[
    "CASH_MANUAL",
    "BANK_TRANSFER_MANUAL",
    "CARD_POS_MANUAL",
    "EWALLET_MANUAL",
]
ManualPaymentStatus = Literal["UNPAID_MANUAL", "PAID_MANUAL"]
PaymentExecutionMode = Literal["MANUAL_RECORD_ONLY_NO_LIVE_BANK"]
# NOTHING_DUE: not sold yet, or everything unpaid came back.
SaleCollectionStatus = Literal["NOTHING_DUE", "UNPAID", "PARTIAL", "PAID"]
OperationalPublishStatus = Literal[
    "NOT_APPLICABLE",
    "PENDING",
    "PUBLISHING",
    "PUBLISHED",
    "FAILED_PUBLISH",
]
PriceSourceSnapshot = Literal[
    "LOCATION_PRICE_LIST",
    "CHANNEL_PRICE_LIST",
    "GLOBAL_PRICE_LIST",
    "VARIANT_BASE",
    "PRODUCT_BASE",
    "MANUAL_OVERRIDE",
]
CostBasisStatusAtIssue = Literal[
    "NOT_ISSUED",
    "VERIFIED_WEIGHTED_AVG",
    "PARTIAL_OPENING_UNVERIFIED",
    "UNVERIFIED_OPENING_ONLY",
]
OperationalSaleEventType = Literal[
    "DRAFT_CREATED",
    "DRAFT_UPDATED",
    "CONFIRMED_AND_ISSUED",
    "PUBLISH_REQUESTED",
    "CANCELLED",
    "CUSTOMER_RETURN_POSTED",
]

_IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")
_CODE_REF_RE = re.compile(r"^[A-Za-z0-9._:/@-]{1,64}$")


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


def _parse_nonneg_decimal(
    raw: Any,
    *,
    field_label: str,
    integer_only: bool = False,
) -> Decimal:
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
            raise ValueError(f"{field_label} không phải số hợp lệ.") from exc
    else:
        raise ValueError(f"{field_label} không hợp lệ.")

    if not val.is_finite() or val < 0:
        raise ValueError(f"{field_label} phải lớn hơn hoặc bằng 0.")
    if integer_only and val != val.to_integral_value():
        raise ValueError(f"{field_label} phải là số nguyên đồng (VND).")
    if val.as_tuple().exponent < -2:
        raise ValueError(f"{field_label} tối đa 2 chữ số thập phân.")
    return val


class OperationalSaleLineInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=1, max_length=128)
    variant_id: str | None = Field(default=None, max_length=36)
    quantity_sold: int = Field(ge=1, le=100_000)
    unit_price_override: Decimal | None = Field(default=None)
    line_discount_type: DiscountType = "NONE"
    line_discount_value: Decimal = Field(default=Decimal("0"))
    note: str | None = Field(default=None, max_length=255)

    @field_validator("quantity_sold", mode="before")
    @classmethod
    def reject_bool_or_float_qty(cls, value: Any) -> int:
        if isinstance(value, bool) or isinstance(value, float):
            raise ValueError("Số lượng bán phải là số nguyên dương.")
        if isinstance(value, int):
            return value
        if isinstance(value, str) and value.strip().isdigit():
            return int(value.strip())
        raise ValueError("Số lượng bán phải là số nguyên dương.")

    @field_validator("unit_price_override", mode="before")
    @classmethod
    def validate_override_price(cls, value: Any) -> Decimal | None:
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return _parse_nonneg_decimal(value, field_label="Đơn giá bán tùy chỉnh", integer_only=True)

    @field_validator("line_discount_value", mode="before")
    @classmethod
    def validate_line_disc_val(cls, value: Any) -> Decimal:
        if value is None or (isinstance(value, str) and not value.strip()):
            return Decimal("0")
        return _parse_nonneg_decimal(value, field_label="Giá trị chiết khấu dòng")

    @field_validator("note")
    @classmethod
    def clean_note(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Ghi chú dòng", max_len=255)

    @model_validator(mode="after")
    def check_discount_bounds(self) -> "OperationalSaleLineInput":
        if self.line_discount_type == "NONE":
            if self.line_discount_value != Decimal("0"):
                raise ValueError("Khi không áp dụng chiết khấu dòng, giá trị chiết khấu phải bằng 0.")
        elif self.line_discount_type == "PERCENT":
            if self.line_discount_value > Decimal("100"):
                raise ValueError("Tỷ lệ chiết khấu dòng không được vượt quá 100%.")
        elif self.line_discount_type == "FIXED_AMOUNT":
            if self.line_discount_value != self.line_discount_value.to_integral_value():
                raise ValueError("Số tiền chiết khấu dòng phải là số nguyên đồng (VND).")
        return self


class _OperationalSaleOrderPayloadBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str = Field(min_length=3, max_length=36)
    sale_date: date
    customer_mode: CustomerMode = "ANONYMOUS"
    external_customer_ref: str | None = Field(default=None, max_length=64)
    customer_display_label: str | None = Field(default=None, max_length=120)
    external_campaign_code: str | None = Field(default=None, max_length=64)
    order_discount_type: DiscountType = "NONE"
    order_discount_value: Decimal = Field(default=Decimal("0"))
    tax_mode: TaxMode = "TAX_EXEMPT_OR_EXCLUDED"
    tax_rate_pct: Decimal = Field(default=Decimal("0"))
    payment_method: ManualPaymentMethod = "CASH_MANUAL"
    payment_status: ManualPaymentStatus = "PAID_MANUAL"
    cash_received_amount: Decimal | None = Field(default=None)
    manual_payment_ref: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=1000)
    lines: list[OperationalSaleLineInput] = Field(min_length=1, max_length=100)

    @field_validator("sale_date")
    @classmethod
    def check_min_date(cls, value: date) -> date:
        if value < date(2000, 1, 1):
            raise ValueError("Ngày bán hàng phải từ năm 2000 trở đi.")
        return value

    @field_validator("external_customer_ref")
    @classmethod
    def clean_customer_ref(cls, value: str | None) -> str | None:
        cleaned = _clean_optional_text(value, field_label="Mã tham chiếu khách hàng", max_len=64)
        if cleaned is not None and not _CODE_REF_RE.fullmatch(cleaned):
            raise ValueError("Mã tham chiếu khách hàng chỉ gồm chữ, số hoặc các ký tự . _ : / @ -.")
        return cleaned

    @field_validator("customer_display_label")
    @classmethod
    def clean_customer_label(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Tên hiển thị khách hàng", max_len=120)

    @field_validator("external_campaign_code")
    @classmethod
    def clean_campaign_code(cls, value: str | None) -> str | None:
        cleaned = _clean_optional_text(value, field_label="Mã chương trình khuyến mãi", max_len=64)
        if cleaned is not None and not _CODE_REF_RE.fullmatch(cleaned):
            raise ValueError("Mã chương trình khuyến mãi chỉ gồm chữ, số hoặc các ký tự . _ : / @ -.")
        return cleaned

    @field_validator("order_discount_value", mode="before")
    @classmethod
    def validate_order_disc(cls, value: Any) -> Decimal:
        if value is None or (isinstance(value, str) and not value.strip()):
            return Decimal("0")
        return _parse_nonneg_decimal(value, field_label="Giá trị chiết khấu toàn đơn")

    @field_validator("tax_rate_pct", mode="before")
    @classmethod
    def validate_tax_rate(cls, value: Any) -> Decimal:
        if value is None or (isinstance(value, str) and not value.strip()):
            return Decimal("0")
        return _parse_nonneg_decimal(value, field_label="Thuế suất GTGT (%)")

    @field_validator("cash_received_amount", mode="before")
    @classmethod
    def validate_cash_recv(cls, value: Any) -> Decimal | None:
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return _parse_nonneg_decimal(value, field_label="Tiền khách đưa", integer_only=True)

    @field_validator("manual_payment_ref")
    @classmethod
    def clean_payment_ref(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Mã chứng từ thanh toán thủ công", max_len=120)

    @field_validator("note")
    @classmethod
    def clean_order_note(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Ghi chú đơn hàng", max_len=1000)

    @model_validator(mode="after")
    def validate_order_policies(self) -> "_OperationalSaleOrderPayloadBase":
        if self.customer_mode == "ANONYMOUS" and self.external_customer_ref is not None:
            raise ValueError("Đơn bán khách lẻ ẩn danh không được gắn mã định danh khách hàng.")
        if self.customer_mode == "EXTERNAL_REF" and self.external_customer_ref is None:
            raise ValueError("Vui lòng nhập mã tham chiếu khách hàng khi chọn chế độ khách có mã.")

        if self.order_discount_type == "NONE" and self.order_discount_value != Decimal("0"):
            raise ValueError("Khi không áp dụng chiết khấu toàn đơn, giá trị chiết khấu phải bằng 0.")
        if self.order_discount_type == "PERCENT" and self.order_discount_value > Decimal("100"):
            raise ValueError("Tỷ lệ chiết khấu toàn đơn không được vượt quá 100%.")
        if (
            self.order_discount_type == "FIXED_AMOUNT"
            and self.order_discount_value != self.order_discount_value.to_integral_value()
        ):
            raise ValueError("Số tiền chiết khấu toàn đơn phải là số nguyên đồng (VND).")

        if self.tax_mode == "TAX_EXEMPT_OR_EXCLUDED" and self.tax_rate_pct != Decimal("0"):
            raise ValueError("Khi chọn không tính thuế GTGT tách riêng, thuế suất phải bằng 0%.")
        if self.tax_mode == "VAT_EXCLUSIVE" and self.tax_rate_pct > Decimal("20"):
            raise ValueError("Thuế suất GTGT không được vượt quá 20%.")

        if self.payment_method != "CASH_MANUAL" and self.cash_received_amount is not None:
            raise ValueError("Trường tiền khách đưa chỉ áp dụng cho phương thức tiền mặt tại quầy.")
        return self


class QuoteOperationalSaleRequest(_OperationalSaleOrderPayloadBase):
    """Server-side dry-run calculation of price snapshots, discounts, tax, rounding, and stock check."""


class _SavedOperationalSalePayload(_OperationalSaleOrderPayloadBase):
    # Total shown by the last quote; a different live total is refused instead of silently saved.
    expected_grand_total_amount: Decimal | None = Field(default=None, ge=0)


class CreateOperationalSaleRequest(_SavedOperationalSalePayload):
    """Create a DRAFT operational sale order without deducting stock."""

    idempotency_key: str | None = Field(default=None, max_length=64)

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        cleaned = value.strip()
        if not _IDEMPOTENCY_RE.fullmatch(cleaned):
            raise ValueError("Khóa chống gửi lặp không đúng định dạng.")
        return cleaned


class UpdateOperationalSaleRequest(_SavedOperationalSalePayload):
    """Update a DRAFT operational sale order (blocked if CONFIRMED or CANCELLED)."""


class ConfirmOperationalSaleRequest(BaseModel):
    """Confirm a DRAFT operational sale, atomically issue stock, and queue Gold publication."""

    model_config = ConfigDict(extra="forbid")

    idempotency_key: str | None = Field(default=None, max_length=64)
    payment_method: ManualPaymentMethod | None = None
    payment_status: ManualPaymentStatus | None = None
    cash_received_amount: Decimal | None = None
    manual_payment_ref: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=500)
    # Needed when the goods leave before the money arrives and the draft has no name yet.
    customer_display_label: str | None = Field(default=None, max_length=120)
    # Needed only when the sale date is before the current Vietnam day.
    backdate_reason: str | None = Field(default=None, max_length=200)

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        cleaned = value.strip()
        if not _IDEMPOTENCY_RE.fullmatch(cleaned):
            raise ValueError("Khóa chống gửi lặp không đúng định dạng.")
        return cleaned

    @field_validator("cash_received_amount", mode="before")
    @classmethod
    def validate_cash_recv(cls, value: Any) -> Decimal | None:
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return _parse_nonneg_decimal(value, field_label="Tiền khách đưa", integer_only=True)

    @field_validator("manual_payment_ref")
    @classmethod
    def clean_payment_ref(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Mã chứng từ thanh toán thủ công", max_len=120)

    @field_validator("note")
    @classmethod
    def clean_note(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Ghi chú xác nhận", max_len=500)

    @field_validator("customer_display_label")
    @classmethod
    def clean_customer_label(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Tên khách hàng", max_len=120)

    @field_validator("backdate_reason")
    @classmethod
    def clean_backdate_reason(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Lý do ghi lùi ngày", max_len=200)


class CancelOperationalSaleRequest(BaseModel):
    """Cancel a DRAFT operational sale without issuing stock."""

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=2, max_length=500)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str) -> str:
        return _clean_text(value, field_label="Lý do hủy đơn nháp", min_len=2, max_len=500)


class PublishOperationalSaleRequest(BaseModel):
    """Trigger or retry Gold analytical snapshot publication for a CONFIRMED operational sale."""

    model_config = ConfigDict(extra="forbid")


class OperationalStoreOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_code: str
    location_name: str
    location_type: str
    sales_channel: str
    address: str | None = None


class OperationalVariantOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    variant_id: str
    product_code: str | None = None
    variant_sku: str
    variant_name: str
    selling_unit: str
    unit_conversion_factor: int = Field(ge=1)
    selling_price: str | None = None
    price_by_location: dict[str, str] = Field(default_factory=dict)


class OperationalCatalogProductOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str
    product_code: str | None = None
    external_product_id: str
    product_name: str
    category_name: str
    brand_name: str | None = None
    barcode: str | None = None
    pack_spec: str | None = None
    thumbnail_url: str | None = None
    photo_status: PhotoStatus = "MISSING"
    base_unit: str
    base_selling_price: str | None = None
    price_by_location: dict[str, str] = Field(default_factory=dict)
    sellable_by_location: dict[str, int] = Field(default_factory=dict)
    variants: list[OperationalVariantOption] = Field(default_factory=list)


class OperationalSalesWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    currency: str = "VND"
    ledger_active: bool
    active_snapshot_id: str | None = None
    stores: list[OperationalStoreOption]
    products: list[OperationalCatalogProductOption]
    draft_orders_count: int = Field(ge=0)
    confirmed_orders_count: int = Field(ge=0)
    cancelled_orders_count: int = Field(ge=0)
    publish_pending_count: int = Field(ge=0)
    confirmed_net_revenue_vnd: str
    confirmed_grand_total_vnd: str
    total_issued_base_units: int = Field(ge=0)
    rounding_policy: RoundingPolicy = "VND_INTEGER_HALF_UP"
    payment_execution_mode: PaymentExecutionMode = "MANUAL_RECORD_ONLY_NO_LIVE_BANK"
    historical_import_stock_deduction: Literal[False] = False
    can_override_price: bool = False
    business_date: date  # current Vietnam day on the server
    policy_note_vi: str


class OperationalSaleLineView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    line_id: str
    line_number: int = Field(ge=1)
    product_id: str
    product_code: str | None = None
    external_product_id_snapshot: str
    product_name_snapshot: str
    category_name_snapshot: str
    thumbnail_url: str | None = None
    photo_status: PhotoStatus = "MISSING"
    variant_id: str | None = None
    variant_sku_snapshot: str | None = None
    selling_unit_snapshot: str
    base_stock_unit_snapshot: str
    unit_conversion_factor_snapshot: int = Field(ge=1)
    price_source_snapshot: PriceSourceSnapshot
    applied_price_list_name_snapshot: str | None = None
    catalog_unit_price_snapshot: str | None = None
    unit_price_snapshot: str
    quantity_sold: int = Field(ge=1)
    issued_base_qty: int = Field(ge=1)
    current_sellable_base_qty: int | None = None
    stock_sufficient: bool = True
    line_subtotal_amount: str
    line_discount_type: DiscountType
    line_discount_value: str
    line_discount_amount: str
    allocated_order_discount_amount: str
    line_net_revenue_amount: str
    line_tax_amount: str
    line_grand_total_amount: str
    cost_basis_status_at_issue: CostBasisStatusAtIssue = "NOT_ISSUED"
    verified_unit_cost_at_issue: str | None = None
    ledger_entry_public_id: str | None = None
    note: str | None = None


class OperationalSaleEventView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    event_type: OperationalSaleEventType
    from_status: OperationalSaleStatus | None = None
    to_status: OperationalSaleStatus
    summary_vi: str
    actor_display_name: str
    created_at: datetime


class OperationalSaleQuoteResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_name: str
    sales_channel_snapshot: str
    sale_date: date
    currency: str = "VND"
    rounding_policy: RoundingPolicy = "VND_INTEGER_HALF_UP"
    tax_mode: TaxMode
    tax_rate_pct: str
    total_items_count: int = Field(ge=1)
    total_quantity_sold: int = Field(ge=1)
    total_issued_base_qty: int = Field(ge=1)
    subtotal_amount: str
    line_discount_total_amount: str
    order_discount_amount: str
    total_discount_amount: str
    net_revenue_amount: str
    tax_amount: str
    grand_total_amount: str
    cash_received_amount: str | None = None
    change_due_amount: str | None = None
    all_stock_sufficient: bool
    ledger_active: bool
    lines: list[OperationalSaleLineView]


class CollectSalePaymentRequest(BaseModel):
    """Record money received for a confirmed sale that was left unpaid."""

    model_config = ConfigDict(extra="forbid")

    amount: Decimal
    payment_method: ManualPaymentMethod = "CASH_MANUAL"
    payment_ref: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=500)
    idempotency_key: str = Field(max_length=64)

    @field_validator("amount", mode="before")
    @classmethod
    def validate_amount(cls, value: Any) -> Decimal:
        amount = _parse_nonneg_decimal(value, field_label="Số tiền thu", integer_only=True)
        if amount == 0:
            raise ValueError("Số tiền thu phải lớn hơn 0.")
        return amount

    @field_validator("payment_ref")
    @classmethod
    def validate_ref(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Mã tham chiếu", max_len=120)

    @field_validator("note")
    @classmethod
    def validate_note(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Ghi chú", max_len=500)

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency(cls, value: str) -> str:
        cleaned = value.strip()
        if not _IDEMPOTENCY_RE.fullmatch(cleaned):
            raise ValueError("Khóa chống gửi lặp không đúng định dạng.")
        return cleaned


class ReverseSaleCollectionRequest(BaseModel):
    """Undo a receipt recorded by mistake."""

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(max_length=200)

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        return _clean_text(value, field_label="Lý do", min_len=3, max_len=200)


class SaleCollectionView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    collection_id: str
    collection_code: str
    collected_on: date
    amount: str  # negative when this receipt undoes another one
    payment_method: ManualPaymentMethod
    payment_ref: str | None = None
    note: str | None = None
    reverses_code: str | None = None
    is_reversed: bool = False
    collected_by_display_name: str
    created_at: datetime


class OperationalSaleOrderSummaryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sale_id: str
    sale_code: str
    status: OperationalSaleStatus
    location_id: str
    location_code: str
    location_name: str
    sales_channel_snapshot: str
    sale_date: date
    currency: str = "VND"
    customer_mode: CustomerMode
    customer_display_label: str
    external_customer_ref: str | None = None
    external_campaign_code: str | None = None
    total_items_count: int = Field(ge=1)
    total_quantity_sold: int = Field(ge=1)
    total_issued_base_qty: int = Field(ge=1)
    subtotal_amount: str
    total_discount_amount: str
    net_revenue_amount: str
    tax_mode: TaxMode
    tax_rate_pct: str
    tax_amount: str
    grand_total_amount: str
    payment_method: ManualPaymentMethod
    payment_status: ManualPaymentStatus
    collection_status: SaleCollectionStatus
    collected_amount: str
    outstanding_amount: str
    payment_execution_mode: PaymentExecutionMode = "MANUAL_RECORD_ONLY_NO_LIVE_BANK"
    publish_status: OperationalPublishStatus
    published_snapshot_id: str | None = None
    linked_sales_order_id: str | None = None
    created_by_display_name: str
    confirmed_by_display_name: str | None = None
    created_at: datetime
    confirmed_at: datetime | None = None
    stock_issued_at: datetime | None = None
    cancelled_at: datetime | None = None


class OperationalSaleOrderDetail(OperationalSaleOrderSummaryItem):
    model_config = ConfigDict(extra="forbid")

    order_discount_type: DiscountType
    order_discount_value: str
    line_discount_total_amount: str
    order_discount_amount: str
    rounding_policy: RoundingPolicy = "VND_INTEGER_HALF_UP"
    cash_received_amount: str | None = None
    change_due_amount: str | None = None
    manual_payment_ref: str | None = None
    note: str | None = None
    cancel_reason: str | None = None
    business_date: date  # Vietnam day on the server when this answer was made
    is_immutable: bool
    idempotent_replay: bool = False
    collections: list[SaleCollectionView] = Field(default_factory=list)
    lines: list[OperationalSaleLineView]
    events: list[OperationalSaleEventView]


class OperationalSaleOrderListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[OperationalSaleOrderSummaryItem]
    total_outstanding_amount: str  # over every order of this filter, not only this page
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)


class OperationalSaleReceiptResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_title_vi: str
    business_name: str
    sale_id: str
    sale_code: str
    status: OperationalSaleStatus
    is_official_confirmed_receipt: bool
    location_code: str
    location_name: str
    location_address: str | None = None
    sales_channel_snapshot: str
    sale_date: date
    printed_at: datetime
    confirmed_at: datetime | None = None
    cashier_display_name: str
    customer_mode: CustomerMode
    customer_display_label: str
    external_customer_ref: str | None = None
    external_campaign_code: str | None = None
    currency: str = "VND"
    rounding_policy: RoundingPolicy = "VND_INTEGER_HALF_UP"
    subtotal_amount: str
    line_discount_total_amount: str
    order_discount_amount: str
    total_discount_amount: str
    net_revenue_amount: str
    tax_mode: TaxMode
    tax_rate_pct: str
    tax_amount: str
    grand_total_amount: str
    payment_method: ManualPaymentMethod
    payment_status: ManualPaymentStatus
    collection_status: SaleCollectionStatus
    collected_amount: str
    outstanding_amount: str
    payment_execution_mode: PaymentExecutionMode = "MANUAL_RECORD_ONLY_NO_LIVE_BANK"
    cash_received_amount: str | None = None
    change_due_amount: str | None = None
    manual_payment_ref: str | None = None
    stock_issue_summary_vi: str
    payment_disclaimer_vi: str
    lines: list[OperationalSaleLineView]
