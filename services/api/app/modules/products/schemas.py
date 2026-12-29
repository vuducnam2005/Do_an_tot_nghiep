from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from app.data_pipeline.schemas import DataClassification
from app.modules.products.profitability import (
    CostVisibility,
    MarginBand,
    MarginBandFilter,
)

ProductStatus = Literal["ACTIVE", "INACTIVE"]
StockLevelFilter = Literal["ALL", "IN_STOCK", "LOW_STOCK", "OUT_OF_STOCK", "NEEDS_STOCK", "HIGH_STOCK"]
PublishedOnlineFilter = Literal["ALL", "PUBLISHED", "UNPUBLISHED"]
IncompleteProductFilter = Literal[
    "ALL",
    "ANY",
    "missing_image",
    "missing_cost",
    "missing_price",
    "missing_spec",
]
ProductSortOption = Literal[
    "code_asc",
    "code_desc",
    "name_asc",
    "name_desc",
    "updated_at_desc",
    "selling_price_desc",
    "stock_asc",
    "stock_desc",
    "margin_desc",
    "margin_asc",
    "unit_profit_desc",
    "period_profit_desc",
]
AdjustmentType = Literal[
    "INITIAL_IMPORT",
    "RESTOCK",
    "CORRECTION",
    "DAMAGE_LOSS",
    "STOCKTAKE",
    "IMPORT_SYNC",
    "SNAPSHOT_IMPORT",
]
ManualAdjustmentType = Literal["RESTOCK", "CORRECTION", "DAMAGE_LOSS", "STOCKTAKE"]
ProductImportStatus = Literal[
    "PREVIEW_VALID",
    "PREVIEW_INVALID",
    "COMMITTED",
    "FAILED_COMMIT",
]
ProductRowAction = Literal["NEW", "REPAIR_UPDATE", "DUPLICATE_SKIP", "CONFLICT"]
InventoryRowAction = Literal["NEW_SNAPSHOT", "UPDATE_SNAPSHOT", "DUPLICATE_SKIP", "CONFLICT"]
AttentionReason = Literal[
    "OUT_OF_STOCK",
    "LOW_STOCK",
    "MISSING_SELLING_PRICE",
    "MISSING_COST_PRICE",
    "SELLING_BELOW_COST",
    "LOW_MARGIN_ALERT",
]

MAX_MONETARY_AMOUNT = Decimal("999999999999999.99")
_CTRL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
_EXTERNAL_ID_RE = re.compile(r"^[A-Za-z0-9._:/-]{1,128}$")
_IDEMPOTENCY_KEY_RE = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")


def format_decimal_amount(value: Decimal | int | None) -> str | None:
    """Serialize numeric currency Decimal canonically without scientific notation."""
    if value is None:
        return None
    if isinstance(value, int):
        return str(value)
    quantized = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if quantized == quantized.to_integral_value():
        return str(quantized.to_integral_value())
    return format(quantized.normalize(), "f")


def parse_optional_decimal_price(
    raw: Decimal | int | str | None,
    *,
    field_label: str,
) -> Decimal | None:
    """Validate optional VND price as exact Decimal >= 0 with max 2 decimal places."""
    if raw is None:
        return None
    if isinstance(raw, bool):
        raise ValueError(f"{field_label} không hợp lệ.")
    if isinstance(raw, float):
        raise ValueError(f"{field_label} phải truyền dạng số chính xác hoặc chuỗi thập phân.")
    text = str(raw).strip()
    if not text:
        return None
    try:
        dec = Decimal(text)
    except InvalidOperation:
        raise ValueError(f"{field_label} không phải số hợp lệ.") from None
    if not dec.is_finite():
        raise ValueError(f"{field_label} không hợp lệ.")
    if dec < 0:
        raise ValueError(f"{field_label} không được nhỏ hơn 0.")
    if dec > MAX_MONETARY_AMOUNT:
        raise ValueError(f"{field_label} vượt quá giới hạn cho phép.")
    exponent = dec.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -2:
        raise ValueError(f"{field_label} chỉ hỗ trợ tối đa 2 chữ số thập phân.")
    return dec.quantize(Decimal("0.01"))


def parse_unit_conversion_factor(
    raw: Decimal | int | str | None,
    *,
    field_label: str = "Hệ số quy đổi đơn vị",
) -> Decimal:
    """Validate the whole number of base stock units in one purchase or selling unit."""
    if raw is None:
        return Decimal("1.0000")
    if isinstance(raw, bool):
        raise ValueError(f"{field_label} không hợp lệ.")
    if isinstance(raw, float):
        raise ValueError(f"{field_label} phải truyền dạng số chính xác hoặc chuỗi thập phân.")
    text = str(raw).strip()
    if not text:
        return Decimal("1.0000")
    try:
        dec = Decimal(text)
    except InvalidOperation:
        raise ValueError(f"{field_label} không phải số hợp lệ.") from None
    if not dec.is_finite() or dec <= 0:
        raise ValueError(f"{field_label} phải lớn hơn 0.")
    if dec > Decimal("1000000"):
        raise ValueError(f"{field_label} vượt quá giới hạn cho phép.")
    if dec != dec.to_integral_value():
        raise ValueError(f"{field_label} phải là số nguyên vì tồn kho tính theo từng đơn vị gốc.")
    return dec.quantize(Decimal("0.0001"))


def format_conversion_factor(value: Decimal | None) -> str:
    if value is None:
        return "1"
    quantized = value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    if quantized == quantized.to_integral_value():
        return str(quantized.to_integral_value())
    return format(quantized.normalize(), "f")


def _clean_text(value: str, *, field_label: str, min_len: int, max_len: int) -> str:
    if _CTRL_CHARS_RE.search(value):
        raise ValueError(f"{field_label} chứa ký tự điều khiển không hợp lệ.")
    cleaned = " ".join(value.strip().split())
    if len(cleaned) < min_len:
        raise ValueError(f"{field_label} cần tối thiểu {min_len} ký tự.")
    if len(cleaned) > max_len:
        raise ValueError(f"{field_label} không được vượt quá {max_len} ký tự.")
    return cleaned


class CreateProductRequest(BaseModel):
    """Payload to create a single product catalog entry and initialize its stock record."""

    model_config = ConfigDict(extra="forbid")

    external_product_id: str | None = Field(default=None, max_length=128)
    product_name: str = Field(min_length=1, max_length=255)
    category: str = Field(default="Chưa phân loại", min_length=1, max_length=120)
    unit: str | None = Field(default=None, max_length=32)
    brand_name: str | None = Field(default=None, max_length=120)
    barcode: str | None = Field(default=None, max_length=64)
    pack_spec: str | None = Field(default=None, max_length=120)
    purchase_unit: str | None = Field(default=None, max_length=32)
    unit_conversion_factor: Decimal | str | int | None = Decimal("1")
    selling_price: Decimal | str | int | None = None
    cost_price: Decimal | str | int | None = None
    currency: str = Field(default="VND", min_length=3, max_length=16)
    reorder_point: int | None = Field(default=None, ge=0, le=1_000_000)
    expiry_required: bool = False
    status: ProductStatus = "ACTIVE"
    initial_stock: int = Field(default=0, ge=0, le=1_000_000)
    initial_stock_reason: str | None = Field(default=None, max_length=500)

    @field_validator("external_product_id")
    @classmethod
    def validate_external_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        if not trimmed:
            return None
        if ".." in trimmed or trimmed.startswith("/") or trimmed.endswith("/") or not _EXTERNAL_ID_RE.fullmatch(trimmed):
            raise ValueError(
                "Mã sản phẩm chỉ dùng chữ, số và các ký tự '-', '_', '.', ':', '/' (tối đa 128 ký tự)."
            )
        return trimmed

    @field_validator("product_name")
    @classmethod
    def validate_product_name(cls, value: str) -> str:
        return _clean_text(value, field_label="Tên sản phẩm", min_len=2, max_len=255)

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: str) -> str:
        return _clean_text(value, field_label="Danh mục", min_len=1, max_len=120)

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str) -> str:
        normalized = value.strip().upper()
        if normalized != "VND":
            raise ValueError("Phiên bản hiện tại chỉ hỗ trợ tiền tệ VND, không tự quy đổi ngoại tệ.")
        return normalized

    @field_validator("selling_price", mode="before")
    @classmethod
    def validate_selling_price(cls, value: Decimal | str | int | None) -> Decimal | None:
        return parse_optional_decimal_price(value, field_label="Giá bán")

    @field_validator("cost_price", mode="before")
    @classmethod
    def validate_cost_price(cls, value: Decimal | str | int | None) -> Decimal | None:
        return parse_optional_decimal_price(value, field_label="Giá vốn")

    @field_validator("unit")
    @classmethod
    def validate_unit(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _clean_text(value, field_label="Đơn vị bán", min_len=1, max_len=32)

    @field_validator("brand_name")
    @classmethod
    def validate_brand_name(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _clean_text(value, field_label="Nhãn hiệu", min_len=1, max_len=120)

    @field_validator("barcode")
    @classmethod
    def validate_barcode(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _clean_text(value, field_label="Mã vạch", min_len=4, max_len=64)

    @field_validator("pack_spec")
    @classmethod
    def validate_pack_spec(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _clean_text(value, field_label="Quy cách", min_len=1, max_len=120)

    @field_validator("purchase_unit")
    @classmethod
    def validate_purchase_unit(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _clean_text(value, field_label="Đơn vị nhập", min_len=1, max_len=32)

    @field_validator("unit_conversion_factor", mode="before")
    @classmethod
    def validate_conversion(cls, value: Decimal | str | int | None) -> Decimal:
        return parse_unit_conversion_factor(value)

    @field_validator("initial_stock_reason")
    @classmethod
    def validate_initial_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = " ".join(value.strip().split())
        if not trimmed:
            return None
        if _CTRL_CHARS_RE.search(trimmed):
            raise ValueError("Lý do nhập tồn đầu chứa ký tự không hợp lệ.")
        return trimmed[:500]

    @model_validator(mode="after")
    def validate_initial_stock_notes(self) -> CreateProductRequest:
        if self.initial_stock > 0 and not self.initial_stock_reason:
            self.initial_stock_reason = "Khai báo tồn kho ban đầu khi tạo sản phẩm"
        return self


class UpdateProductRequest(BaseModel):
    """Partial update payload for catalog metadata and soft status without altering historical Sales rows."""

    model_config = ConfigDict(extra="forbid")

    product_name: str | None = Field(default=None, min_length=1, max_length=255)
    category: str | None = Field(default=None, min_length=1, max_length=120)
    unit: str | None = Field(default=None, max_length=32)
    brand_name: str | None = Field(default=None, max_length=120)
    barcode: str | None = Field(default=None, max_length=64)
    pack_spec: str | None = Field(default=None, max_length=120)
    purchase_unit: str | None = Field(default=None, max_length=32)
    unit_conversion_factor: Decimal | str | int | None = None
    selling_price: Decimal | str | int | None = None
    cost_price: Decimal | str | int | None = None
    reorder_point: int | None = Field(default=None, ge=0, le=1_000_000)
    expiry_required: bool | None = None
    status: ProductStatus | None = None
    price_change_reason: str | None = Field(default=None, max_length=255)
    # Needed to rename the base unit of a product that already has stock or transactions: the unit the person saw,
    # which means "one of the old unit is exactly one of the new unit".
    confirmed_old_unit: str | None = Field(default=None, max_length=32)
    unit_change_reason: str | None = Field(default=None, max_length=200)

    @field_validator("product_name")
    @classmethod
    def validate_product_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_text(value, field_label="Tên sản phẩm", min_len=2, max_len=255)

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_text(value, field_label="Danh mục", min_len=1, max_len=120)

    @field_validator("unit")
    @classmethod
    def validate_unit(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value.strip():
            return None
        return _clean_text(value, field_label="Đơn vị bán", min_len=1, max_len=32)

    @field_validator("brand_name")
    @classmethod
    def validate_brand_name(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _clean_text(value, field_label="Nhãn hiệu", min_len=1, max_len=120)

    @field_validator("barcode")
    @classmethod
    def validate_barcode(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _clean_text(value, field_label="Mã vạch", min_len=4, max_len=64)

    @field_validator("pack_spec")
    @classmethod
    def validate_pack_spec(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _clean_text(value, field_label="Quy cách", min_len=1, max_len=120)

    @field_validator("purchase_unit")
    @classmethod
    def validate_purchase_unit(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value.strip():
            return None
        return _clean_text(value, field_label="Đơn vị nhập", min_len=1, max_len=32)

    @field_validator("unit_conversion_factor", mode="before")
    @classmethod
    def validate_conversion(cls, value: Decimal | str | int | None) -> Decimal | None:
        if value is None:
            return None
        return parse_unit_conversion_factor(value)

    @field_validator("selling_price", mode="before")
    @classmethod
    def validate_selling_price(cls, value: Decimal | str | int | None) -> Decimal | None:
        return parse_optional_decimal_price(value, field_label="Giá bán")

    @field_validator("cost_price", mode="before")
    @classmethod
    def validate_cost_price(cls, value: Decimal | str | int | None) -> Decimal | None:
        return parse_optional_decimal_price(value, field_label="Giá vốn")

    @field_validator("price_change_reason")
    @classmethod
    def validate_reason(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _clean_text(value, field_label="Lý do điều chỉnh giá", min_len=2, max_len=255)


class ProductSalesLinkSummary(BaseModel):
    """Read-only linkage metrics computed from committed Sales orders without modifying historical snapshots."""

    linked_orders_count: int = Field(ge=0)
    linked_quantity_sold: int = Field(ge=0)
    linked_revenue: str
    last_sold_date: date | None = None
    historical_names: list[str] = Field(default_factory=list)
    historical_name_mismatch: bool = False


class ProductStoreStock(BaseModel):
    """Units one store can sell now."""

    location_id: str
    location_name: str
    short_name: str
    units: int = Field(ge=0)
    # Empty or down to the minimum, at a store that stocks the product
    is_short: bool = False


class ProductStoreOption(BaseModel):
    """A store this account may look at, with its stock over every product on sale."""

    location_id: str
    location_code: str
    location_name: str
    units: int = Field(ge=0)
    short_count: int = Field(ge=0)


class ProductSummaryItem(BaseModel):
    """Catalog product projection including current on-hand stock and review signals."""

    product_id: str
    product_code: str
    external_product_id: str
    product_name: str
    brand_name: str | None = None
    barcode: str | None = None
    pack_spec: str | None = None
    primary_image_url: str | None = None
    primary_thumbnail_url: str | None = None
    photo_status: Literal["OK", "MISSING", "WRONG_PACK"] = "MISSING"
    primary_image_alt: str | None = None
    # Price a new sale of one base unit pays today; selling_price is only the declared one.
    current_price: str | None = None
    category: str
    parent_category: str | None = None
    category_path: str | None = None
    unit: str | None = None
    purchase_unit: str | None = None
    unit_conversion_factor: str = "1"
    selling_price: str | None = None
    cost_price: str | None = None
    unit_profit: str | None = None
    gross_margin_pct: float | None = None
    markup_pct: float | None = None
    margin_band: MarginBand | None = None
    period_units_sold: int = Field(default=0, ge=0)
    period_revenue: str | None = None
    period_cogs: str | None = None
    period_gross_profit: str | None = None
    cost_basis_source: str | None = None
    verified_ledger_wac: str | None = None
    cost_visibility: CostVisibility = "VISIBLE"
    currency: str
    reorder_point: int | None = None
    expiry_required: bool = False
    status: ProductStatus
    on_hand_quantity: int = Field(ge=0)
    available_quantity: int | None = Field(default=None, ge=0)
    reserved_quantity: int = Field(default=0, ge=0)
    non_sellable_quantity: int = Field(default=0, ge=0)
    # Every store in the account's scope, then what the central warehouse can still send out
    store_stock: list[ProductStoreStock] = Field(default_factory=list)
    central_stock_units: int | None = Field(default=None, ge=0)
    central_stock_name: str | None = None
    is_published_online: bool = False
    missing_fields: list[str] = Field(default_factory=list)
    last_adjusted_at: datetime | None = None
    needs_attention: bool
    attention_reasons: list[AttentionReason]
    variants_count: int = Field(default=0, ge=0)
    data_classification: DataClassification
    provenance_confirmed_by: str | None = None
    source_namespace: str
    created_at: datetime
    updated_at: datetime


class ProductCatalogSummaryMetrics(BaseModel):
    """Aggregate operational counts for the active catalog namespace."""

    total_products: int = Field(ge=0)
    active_count: int = Field(ge=0)
    inactive_count: int = Field(ge=0)
    out_of_stock_count: int = Field(ge=0)
    low_stock_count: int = Field(ge=0)
    missing_price_count: int = Field(ge=0)
    missing_cost_count: int = Field(ge=0)
    attention_count: int = Field(ge=0)
    published_online_count: int = Field(default=0, ge=0)
    incomplete_info_count: int = Field(default=0, ge=0)
    total_on_hand_units: int = Field(ge=0)
    total_sellable_units: int = Field(default=0, ge=0)
    total_reserved_units: int = Field(default=0, ge=0)
    total_non_sellable_units: int = Field(default=0, ge=0)
    # Stores in view (one store when one is picked) against the central warehouse
    store_sellable_units: int = Field(default=0, ge=0)
    central_sellable_units: int | None = Field(default=None, ge=0)
    short_at_stores_count: int = Field(default=0, ge=0)
    stock_source_mode: Literal["STOCK_LEDGER", "LEGACY_SNAPSHOT"] = "LEGACY_SNAPSHOT"
    products_with_full_pricing_count: int = Field(default=0, ge=0)
    average_gross_margin_pct: float | None = None
    loss_making_products_count: int = Field(default=0, ge=0)
    low_margin_products_count: int = Field(default=0, ge=0)
    healthy_margin_products_count: int = Field(default=0, ge=0)
    high_margin_products_count: int = Field(default=0, ge=0)
    total_inventory_cost_value: str | None = None
    total_inventory_retail_value: str | None = None
    potential_inventory_gross_profit: str | None = None
    cost_visibility: CostVisibility = "VISIBLE"


class UnmatchedSalesProductItem(BaseModel):
    """Read-only product reference present in Sales history that has not been registered in catalog."""

    external_product_id: str
    latest_product_name: str
    latest_category: str
    latest_unit_price: str
    linked_orders_count: int = Field(ge=0)
    linked_quantity_sold: int = Field(ge=0)


class ProductListResponse(BaseModel):
    """Paginated product catalog listing with filter options and read-only Sales linkage gaps."""

    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)
    summary: ProductCatalogSummaryMetrics
    categories: list[str]
    stores: list[ProductStoreOption] = Field(default_factory=list)
    unmatched_sales_count: int = Field(ge=0)
    unmatched_sales_products: list[UnmatchedSalesProductItem]
    items: list[ProductSummaryItem]


class InventoryAdjustmentItem(BaseModel):
    """Immutable inventory adjustment audit log entry."""

    adjustment_id: str
    product_id: str
    product_code: str | None = None
    external_product_id: str
    product_name: str
    adjustment_type: AdjustmentType
    quantity_delta: int
    quantity_before: int = Field(ge=0)
    quantity_after: int = Field(ge=0)
    reason: str
    adjusted_by_username: str
    adjusted_by_display_name: str
    created_at: datetime


class ProductLocationStockItem(BaseModel):
    """Authoritative location-level stock breakdown for a single product."""

    location_id: str | None = None
    location_code: str | None = None
    location: str
    snapshot_date: date
    quantity_on_hand: int = Field(ge=0)
    reserved_quantity: int = Field(default=0, ge=0)
    non_sellable_quantity: int = Field(default=0, ge=0)
    available_quantity: int | None = Field(default=None, ge=0)
    in_transit_quantity: int = Field(default=0, ge=0)
    pending_po_quantity: int = Field(default=0, ge=0)
    reorder_level: int | None = None
    unit: str | None = None
    currency: str
    updated_at: datetime


class ProductDetailResponse(BaseModel):
    """Detailed product view combining catalog attributes, stock, audit history, and Sales linkage."""

    product: ProductSummaryItem
    sales_link: ProductSalesLinkSummary
    location_stocks: list[ProductLocationStockItem] = Field(default_factory=list)
    recent_adjustments: list[InventoryAdjustmentItem]
    variants: list[ProductVariantItem] = Field(default_factory=list)
    price_history: list[ProductPriceAuditItem] = Field(default_factory=list)
    active_price_list_items: list[PriceListItemEntry] = Field(default_factory=list)


class InventoryListItem(BaseModel):
    """Current inventory row for stock monitoring and adjustments."""

    product_id: str
    product_code: str
    external_product_id: str
    product_name: str
    category: str
    status: ProductStatus
    selling_price: str | None = None
    cost_price: str | None = None
    currency: str
    on_hand_quantity: int = Field(ge=0)
    reorder_point: int | None = None
    needs_attention: bool
    attention_reasons: list[AttentionReason]
    last_adjusted_at: datetime | None = None
    linked_orders_count: int = Field(ge=0)
    linked_quantity_sold: int = Field(ge=0)


class InventoryListResponse(BaseModel):
    """Paginated inventory stock overview."""

    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)
    categories: list[str]
    items: list[InventoryListItem]


class CreateInventoryAdjustmentRequest(BaseModel):
    """Manual inventory adjustment command executed under row lock by admin/manager."""

    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=4, max_length=32)
    adjustment_type: ManualAdjustmentType
    quantity_delta: int
    reason: str = Field(min_length=3, max_length=500)
    location_id: str | None = Field(default=None, max_length=36)
    idempotency_key: str | None = Field(default=None, max_length=64)

    @field_validator("quantity_delta")
    @classmethod
    def validate_nonzero_delta(cls, value: int) -> int:
        if value == 0:
            raise ValueError("Số lượng điều chỉnh phải khác 0.")
        if abs(value) > 1_000_000:
            raise ValueError("Số lượng điều chỉnh vượt quá giới hạn an toàn cho phép.")
        return value

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        return _clean_text(value, field_label="Lý do điều chỉnh", min_len=3, max_len=500)

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        if not trimmed:
            return None
        if not _IDEMPOTENCY_KEY_RE.fullmatch(trimmed):
            raise ValueError("Khóa chống lặp điều chỉnh không hợp lệ.")
        return trimmed


class InventoryAdjustmentResponse(BaseModel):
    """Confirmation payload returned after a stock adjustment is committed."""

    idempotent_replay: bool = False
    adjustment: InventoryAdjustmentItem
    on_hand_quantity: int = Field(ge=0)


class InventoryHistoryResponse(BaseModel):
    """Paginated immutable adjustment history for one product."""

    product_id: str
    product_code: str | None = None
    external_product_id: str
    product_name: str
    on_hand_quantity: int = Field(ge=0)
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)
    items: list[InventoryAdjustmentItem]


class ProductImportPreviewRequest(BaseModel):
    """JSON payload submitted to preview/validate a product & initial stock CSV."""

    model_config = ConfigDict(extra="forbid")

    filename: str = Field(min_length=1, max_length=255)
    csv_text: str = Field(min_length=1)
    source_profile: str = Field(default="standard_retail_vnd", min_length=1, max_length=64)
    source_confirmed: bool = Field(default=True)

    @field_validator("source_confirmed")
    @classmethod
    def require_source_confirmed(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Vui lòng đánh dấu xác nhận nguồn dữ liệu trước khi kiểm tra tệp CSV.")
        return value


class ProductEmptyBodyRequest(BaseModel):
    """Strict empty JSON body for preview commit commands."""

    model_config = ConfigDict(extra="forbid")


class ProductImportWarning(BaseModel):
    """Non-blocking warning produced during catalog CSV parsing."""

    code: str
    message: str
    count: int = Field(default=1, ge=1)


class ProductPreviewRow(BaseModel):
    """Normalized preview row displayed to managers prior to confirming import."""

    row_number: int = Field(ge=2)
    external_product_id: str
    product_name: str
    category: str
    parent_category: str | None = None
    unit: str | None = None
    purchase_unit: str | None = None
    unit_conversion_factor: str = "1"
    selling_price: str | None = None
    cost_price: str | None = None
    currency: str
    initial_stock: int = Field(ge=0)
    reorder_point: int | None = None
    status: ProductStatus
    row_action: ProductRowAction


class ProductImportErrorItem(BaseModel):
    """Sanitized per-row CSV validation or conflict error."""

    row_number: int = Field(ge=1)
    field_name: str | None = None
    error_code: str
    message: str
    product_id_ref: str | None = None


class ProductImportBatchSummary(BaseModel):
    """Audit summary for a product CSV preview/commit batch."""

    import_id: str
    original_filename: str
    source_profile: str
    source_namespace: str
    data_classification: DataClassification
    provenance_confirmed_by: str | None = None
    currency: str
    import_status: ProductImportStatus
    total_rows: int = Field(ge=0)
    valid_rows: int = Field(ge=0)
    error_rows: int = Field(ge=0)
    warning_count: int = Field(ge=0)
    new_products_count: int = Field(ge=0)
    repaired_products_count: int = Field(default=0, ge=0)
    duplicate_products_count: int = Field(ge=0)
    conflict_products_count: int = Field(ge=0)
    inserted_products_count: int = Field(ge=0)
    skipped_duplicate_products_count: int = Field(ge=0)
    stock_initialized_count: int = Field(ge=0)
    can_commit: bool
    created_at: datetime
    committed_at: datetime | None = None


class ProductImportPreviewResponse(ProductImportBatchSummary):
    """Preview result including sample rows and bounded initial errors."""

    warnings: list[ProductImportWarning]
    preview_rows: list[ProductPreviewRow]
    errors_preview: list[ProductImportErrorItem]
    has_more_errors: bool


class ProductImportCommitResponse(BaseModel):
    """Commit result confirming atomic catalog insertion and initial stock logging."""

    idempotent_replay: bool = False
    batch: ProductImportBatchSummary


class ProductImportErrorListResponse(BaseModel):
    """Paginated row-level error list for a product preview batch."""

    import_id: str
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)
    items: list[ProductImportErrorItem]


class InventoryImportPreviewRequest(BaseModel):
    """JSON payload submitted to preview/validate an inventory snapshot CSV."""

    model_config = ConfigDict(extra="forbid")

    filename: str = Field(min_length=1, max_length=255)
    csv_text: str = Field(min_length=1)
    source_profile: str = Field(default="standard_retail_vnd", min_length=1, max_length=64)
    source_confirmed: bool = Field(default=True)

    @field_validator("source_confirmed")
    @classmethod
    def require_source_confirmed(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Vui lòng đánh dấu xác nhận nguồn dữ liệu trước khi kiểm tra tệp CSV.")
        return value


class InventoryPreviewRow(BaseModel):
    """Normalized inventory snapshot row previewed prior to commit."""

    row_number: int = Field(ge=2)
    snapshot_date: date
    external_product_id: str
    product_name: str
    location: str
    quantity_on_hand: int = Field(ge=0)
    reorder_level: int | None = None
    unit: str | None = None
    currency: str
    row_action: InventoryRowAction


class InventoryImportBatchSummary(BaseModel):
    """Audit summary for a two-step inventory snapshot CSV batch."""

    import_id: str
    original_filename: str
    source_profile: str
    source_namespace: str
    data_classification: DataClassification
    provenance_confirmed_by: str | None = None
    currency: str
    import_status: ProductImportStatus
    snapshot_date_min: date | None = None
    snapshot_date_max: date | None = None
    locations_count: int = Field(ge=0)
    total_rows: int = Field(ge=0)
    valid_rows: int = Field(ge=0)
    error_rows: int = Field(ge=0)
    warning_count: int = Field(ge=0)
    new_snapshots_count: int = Field(ge=0)
    duplicate_rows_count: int = Field(ge=0)
    conflict_rows_count: int = Field(ge=0)
    updated_products_count: int = Field(ge=0)
    adjustments_created_count: int = Field(ge=0)
    total_quantity_in_file: int = Field(ge=0)
    can_commit: bool
    created_at: datetime
    committed_at: datetime | None = None


class InventoryImportPreviewResponse(InventoryImportBatchSummary):
    """Preview result for an inventory snapshot CSV batch."""

    warnings: list[ProductImportWarning]
    preview_rows: list[InventoryPreviewRow]
    errors_preview: list[ProductImportErrorItem]
    has_more_errors: bool


class InventoryImportCommitRequest(BaseModel):
    """Confirms a checked stock file."""

    model_config = ConfigDict(extra="forbid")

    counted_at: AwareDatetime | None = Field(
        default=None,
        description="Giờ đếm hàng. Bắt buộc khi có hàng nhập, xuất hoặc bán từ ngày chốt đến nay.",
    )


class InventoryImportCommitResponse(BaseModel):
    """Commit result confirming atomic snapshot & stock adjustment logging."""

    idempotent_replay: bool = False
    batch: InventoryImportBatchSummary


class InventoryImportErrorListResponse(BaseModel):
    """Paginated row-level error list for an inventory CSV preview batch."""

    import_id: str
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)
    items: list[ProductImportErrorItem]


PriceSource = Literal[
    "LOCATION_PRICE_LIST", "CHANNEL_PRICE_LIST", "GLOBAL_PRICE_LIST", "VARIANT_BASE", "PRODUCT_BASE", "UNSET"
]
PriceListScopeType = Literal["GLOBAL", "CHANNEL", "LOCATION"]
PriceAuditField = Literal[
    "BASE_SELLING_PRICE",
    "BASE_COST_PRICE",
    "VARIANT_SELLING_PRICE",
    "VARIANT_COST_PRICE",
    "PRICE_LIST_UNIT_PRICE",
]


class CategoryTreeItem(BaseModel):
    category_id: str
    name: str
    parent_category_id: str | None = None
    parent_name: str | None = None
    description: str | None = None
    sort_order: int = 0
    is_active: bool = True
    product_count: int = Field(default=0, ge=0)
    depth: int = Field(default=0, ge=0)
    path_label: str


class CategoryTreeResponse(BaseModel):
    source_namespace: str
    items: list[CategoryTreeItem]
    total: int = Field(ge=0)


class CreateCategoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    parent_category_id: str | None = Field(default=None, max_length=32)
    description: str | None = Field(default=None, max_length=255)
    sort_order: int = Field(default=0, ge=-1000, le=10000)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return _clean_text(value, field_label="Tên danh mục", min_len=1, max_len=120)

    @field_validator("description")
    @classmethod
    def validate_desc(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _clean_text(value, field_label="Mô tả danh mục", min_len=1, max_len=255)


class UpdateCategoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    parent_category_id: str | None = Field(default=None, max_length=32)
    description: str | None = Field(default=None, max_length=255)
    sort_order: int | None = Field(default=None, ge=-1000, le=10000)
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_text(value, field_label="Tên danh mục", min_len=1, max_len=120)

    @field_validator("description")
    @classmethod
    def validate_desc(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _clean_text(value, field_label="Mô tả danh mục", min_len=1, max_len=255)


class ProductVariantItem(BaseModel):
    variant_id: str
    product_id: str
    product_code: str
    variant_sku: str
    variant_name: str
    attributes: dict[str, str] = Field(default_factory=dict)
    selling_unit: str | None = None
    purchase_unit: str | None = None
    unit_conversion_factor: str = "1"
    selling_price: str | None = None
    cost_price: str | None = None
    currency: str = "VND"
    status: ProductStatus
    created_at: datetime
    updated_at: datetime


class CreateVariantRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    variant_sku: str = Field(min_length=1, max_length=128)
    variant_name: str = Field(min_length=2, max_length=255)
    attributes: dict[str, str] = Field(default_factory=dict)
    selling_unit: str | None = Field(default=None, max_length=32)
    purchase_unit: str | None = Field(default=None, max_length=32)
    unit_conversion_factor: Decimal | str | int | None = Decimal("1")
    selling_price: Decimal | str | int | None = None
    cost_price: Decimal | str | int | None = None
    status: ProductStatus = "ACTIVE"
    price_change_reason: str | None = Field(default=None, max_length=255)

    @field_validator("variant_sku")
    @classmethod
    def validate_sku(cls, value: str) -> str:
        trimmed = value.strip()
        if not _EXTERNAL_ID_RE.fullmatch(trimmed):
            raise ValueError("Mã biến thể không hợp lệ.")
        return trimmed

    @field_validator("variant_name")
    @classmethod
    def validate_vname(cls, value: str) -> str:
        return _clean_text(value, field_label="Tên biến thể", min_len=2, max_len=255)

    @field_validator("selling_unit", "purchase_unit")
    @classmethod
    def validate_units(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _clean_text(value, field_label="Đơn vị", min_len=1, max_len=32)

    @field_validator("unit_conversion_factor", mode="before")
    @classmethod
    def validate_conv(cls, value: Decimal | str | int | None) -> Decimal:
        return parse_unit_conversion_factor(value)

    @field_validator("selling_price", mode="before")
    @classmethod
    def validate_sell(cls, value: Decimal | str | int | None) -> Decimal | None:
        return parse_optional_decimal_price(value, field_label="Giá bán biến thể")

    @field_validator("cost_price", mode="before")
    @classmethod
    def validate_cost(cls, value: Decimal | str | int | None) -> Decimal | None:
        return parse_optional_decimal_price(value, field_label="Giá vốn biến thể")


class UpdateVariantRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    variant_name: str | None = Field(default=None, min_length=2, max_length=255)
    attributes: dict[str, str] | None = None
    selling_unit: str | None = Field(default=None, max_length=32)
    purchase_unit: str | None = Field(default=None, max_length=32)
    unit_conversion_factor: Decimal | str | int | None = None
    selling_price: Decimal | str | int | None = None
    cost_price: Decimal | str | int | None = None
    status: ProductStatus | None = None
    price_change_reason: str | None = Field(default=None, max_length=255)

    @field_validator("variant_name")
    @classmethod
    def validate_vname(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_text(value, field_label="Tên biến thể", min_len=2, max_len=255)

    @field_validator("selling_unit", "purchase_unit")
    @classmethod
    def validate_units(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _clean_text(value, field_label="Đơn vị", min_len=1, max_len=32)

    @field_validator("unit_conversion_factor", mode="before")
    @classmethod
    def validate_conv(cls, value: Decimal | str | int | None) -> Decimal | None:
        if value is None:
            return None
        return parse_unit_conversion_factor(value)

    @field_validator("selling_price", mode="before")
    @classmethod
    def validate_sell(cls, value: Decimal | str | int | None) -> Decimal | None:
        return parse_optional_decimal_price(value, field_label="Giá bán biến thể")

    @field_validator("cost_price", mode="before")
    @classmethod
    def validate_cost(cls, value: Decimal | str | int | None) -> Decimal | None:
        return parse_optional_decimal_price(value, field_label="Giá vốn biến thể")


class PriceListItemEntry(BaseModel):
    price_item_id: str
    price_list_id: str
    price_list_code: str
    price_list_name: str
    scope_type: PriceListScopeType
    channel: str | None = None
    location_id: str | None = None
    location_name: str | None = None
    product_id: str
    product_code: str | None = None
    external_product_id: str
    product_name: str
    variant_id: str | None = None
    variant_product_code: str | None = None
    variant_sku: str | None = None
    unit_price: str
    currency: str = "VND"
    effective_from: date
    effective_to: date | None = None
    note: str | None = None
    updated_at: datetime


class PriceListSummary(BaseModel):
    price_list_id: str
    price_list_code: str
    price_list_name: str
    scope_type: PriceListScopeType
    channel: str | None = None
    location_id: str | None = None
    location_name: str | None = None
    currency: str = "VND"
    is_active: bool = True
    description: str | None = None
    items_count: int = Field(default=0, ge=0)
    items: list[PriceListItemEntry] = Field(default_factory=list)
    updated_at: datetime
    # False when the reader's branch scope only lets them see this list.
    can_change_prices: bool = True


class PriceListCollectionResponse(BaseModel):
    source_namespace: str
    # Vietnam day on the server: the first day a price may still be changed.
    business_date: date
    items: list[PriceListSummary]
    total: int = Field(ge=0)


class CreatePriceListRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    price_list_code: str = Field(min_length=2, max_length=64)
    price_list_name: str = Field(min_length=2, max_length=160)
    scope_type: PriceListScopeType
    channel: str | None = Field(default=None, max_length=120)
    location_id: str | None = Field(default=None, max_length=32)
    description: str | None = Field(default=None, max_length=255)

    @field_validator("price_list_code")
    @classmethod
    def validate_code(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not cleaned or any(ch.isspace() for ch in cleaned):
            raise ValueError("Mã bảng giá không được chứa khoảng trắng.")
        return cleaned

    @field_validator("price_list_name")
    @classmethod
    def validate_pl_name(cls, value: str) -> str:
        return _clean_text(value, field_label="Tên bảng giá", min_len=2, max_len=160)

    @model_validator(mode="after")
    def validate_scope_targets(self) -> CreatePriceListRequest:
        if self.scope_type == "CHANNEL" and not (self.channel and self.channel.strip()):
            raise ValueError("Bảng giá theo kênh phải chỉ định tên kênh bán hàng.")
        if self.scope_type == "LOCATION" and not (self.location_id and self.location_id.strip()):
            raise ValueError("Bảng giá theo chi nhánh phải chọn cửa hàng/đơn vị áp dụng.")
        if self.scope_type == "GLOBAL" and (self.channel or self.location_id):
            raise ValueError("Bảng giá toàn hệ thống không gắn kênh hoặc chi nhánh riêng.")
        return self


class UpsertPriceListItemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=1, max_length=128)
    variant_id: str | None = Field(default=None, max_length=32)
    unit_price: Decimal | str | int
    effective_from: date
    effective_to: date | None = None
    note: str | None = Field(default=None, max_length=255)

    @field_validator("unit_price", mode="before")
    @classmethod
    def validate_price(cls, value: Decimal | str | int) -> Decimal:
        parsed = parse_optional_decimal_price(value, field_label="Đơn giá bảng giá")
        if parsed is None:
            raise ValueError("Đơn giá bảng giá không được để trống.")
        return parsed

    @model_validator(mode="after")
    def validate_dates(self) -> UpsertPriceListItemRequest:
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError("Ngày kết thúc hiệu lực phải lớn hơn hoặc bằng ngày bắt đầu.")
        return self


def _clean_price_reason(value: str) -> str:
    return _clean_text(value, field_label="Lý do", min_len=2, max_len=200)


class ReplacePriceListItemRequest(BaseModel):
    """A new price from a day on; the price it replaces stops the day before."""

    model_config = ConfigDict(extra="forbid")

    unit_price: Decimal | str | int
    effective_from: date
    effective_to: date | None = None
    reason: str = Field(max_length=200)

    _price = field_validator("unit_price", mode="before")(UpsertPriceListItemRequest.validate_price.__func__)
    _reason = field_validator("reason")(_clean_price_reason)

    @model_validator(mode="after")
    def validate_dates(self) -> ReplacePriceListItemRequest:
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError("Ngày kết thúc hiệu lực phải lớn hơn hoặc bằng ngày bắt đầu.")
        return self


class EndPriceListItemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # First day the price no longer applies.
    end_from: date
    reason: str = Field(max_length=200)

    _reason = field_validator("reason")(_clean_price_reason)


class EndPriceListItemResponse(BaseModel):
    end_from: date
    # Last day the price applies; None when it had not applied on any earlier day and was taken out of the list.
    last_day: date | None = None
    # What the same place charges from end_from on; None means the pack cannot be sold there.
    next_price: str | None = None
    next_price_source: PriceSource


class ProductPriceAuditItem(BaseModel):
    audit_id: str
    product_id: str
    variant_id: str | None = None
    price_list_id: str | None = None
    price_field: PriceAuditField
    old_price: str | None = None
    new_price: str | None = None
    currency: str = "VND"
    effective_from: date | None = None
    effective_to: date | None = None
    reason: str
    changed_by_username: str
    changed_by_display_name: str
    created_at: datetime


class EffectivePriceResponse(BaseModel):
    product_id: str
    product_code: str | None = None
    external_product_id: str
    variant_id: str | None = None
    effective_on: date
    channel: str | None = None
    location_id: str | None = None
    resolved_price: str | None = None
    currency: str = "VND"
    price_source: PriceSource
    applied_price_list_name: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    historical_sales_preserved: bool = True
