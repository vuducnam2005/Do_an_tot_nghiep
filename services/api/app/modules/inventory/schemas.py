from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.inventory.lot_schemas import LotLabel

StockCutoverStatus = Literal["STAGED", "APPLIED", "CANCELLED"]
StockCutoverReconcileStatus = Literal["RECONCILED_OK", "MISMATCH_BLOCKED"]
StockCutoverMappingStatus = Literal[
    "VERIFIED_LOCATION",
    "UNMAPPED_TO_UNKNOWN",
    "RESIDUAL_TO_UNKNOWN",
]
StockLedgerMovementType = Literal[
    "OPENING_CUTOVER",
    "STOCKTAKE_GAIN",
    "STOCKTAKE_LOSS",
    "TRANSFER_OUT",
    "TRANSFER_IN",
    "TRANSFER_RETURN_IN",
    "DAMAGE_LOSS",
    "DISCREPANCY_IN",
    "DISCREPANCY_OUT",
    "REVERSAL_IN",
    "REVERSAL_OUT",
    "LEGACY_ADJUSTMENT",
    "SNAPSHOT_RECONCILE",
    "PURCHASE_RECEIPT",
    "VENDOR_RETURN_OUT",
    "SALE_ISSUE",
    "CUSTOMER_RETURN_RESTOCK",
    "CUSTOMER_RETURN_DAMAGED_IN",
    "CUSTOMER_RETURN_DAMAGE_WRITEOFF",
    "COST_DECLARATION",
]
CostCoverageStatus = Literal[
    "FULL_VERIFIED",
    "PARTIAL_OPENING_UNVERIFIED",
    "UNVERIFIED_OPENING_ONLY",
    "ZERO_ON_HAND",
]
StocktakeStatus = Literal["DRAFT", "POSTED", "CANCELLED"]
StocktakeConflictResolution = Literal["KEEP_DIFFERENCE", "KEEP_COUNT"]
StockTransferStatus = Literal[
    "DRAFT",
    "IN_TRANSIT",
    "PARTIALLY_RECEIVED",
    "RECEIVED",
    "CANCELLED",
]
TransferDiscrepancyResolution = Literal["WRITE_OFF_TRANSIT_LOSS", "RETURN_TO_SOURCE"]
StockAdjustmentDocType = Literal[
    "DAMAGE_WRITE_OFF",
    "DISCREPANCY_ADJUSTMENT",
    "TRANSIT_DISCREPANCY_WRITE_OFF",
    "REVERSAL",
]
StockAdjustmentDocStatus = Literal["POSTED", "REVERSED"]
LedgerStockLevelFilter = Literal["ALL", "IN_STOCK", "LOW_STOCK", "OUT_OF_STOCK", "IN_TRANSIT"]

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
    cleaned = _clean_text(value, field_label=field_label, min_len=1, max_len=max_len)
    return cleaned if cleaned else None


class StockLocationOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_code: str
    location_name: str
    location_type: str
    is_system_unknown: bool = False


class StockCutoverLineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_name: str
    product_id: str
    external_product_id: str
    product_name: str
    raw_snapshot_location: str
    mapping_status: StockCutoverMappingStatus
    snapshot_date: date | None = None
    opening_quantity: int = Field(ge=0)
    reorder_level: int | None = None
    unit_cost: str | None = None
    reference_catalog_cost: str | None = None


class StockCutoverRunSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cutover_id: str
    cutover_code: str
    status: StockCutoverStatus
    reconcile_status: StockCutoverReconcileStatus
    snapshot_date: date | None = None
    locations_count: int = Field(ge=0)
    products_count: int = Field(ge=0)
    total_snapshot_qty: int = Field(ge=0)
    total_inventory_item_qty: int = Field(ge=0)
    unmapped_locations_count: int = Field(ge=0)
    unknown_bucket_qty: int = Field(ge=0)
    historical_sales_deducted: bool = False
    opening_cost_status: Literal["UNVERIFIED_OPENING_COST"] = "UNVERIFIED_OPENING_COST"
    notes: str | None = None
    staged_at: datetime
    applied_at: datetime | None = None


class StageCutoverRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notes: str | None = Field(default=None, max_length=500)

    @field_validator("notes")
    @classmethod
    def _v_notes(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Ghi chú mở sổ", max_len=500)


class CutoverResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cutover: StockCutoverRunSummary | None = None
    idempotent_replay: bool = False
    lines_preview: list[StockCutoverLineItem] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


class StockReconcileLocationCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_name: str
    ledger_opening_total: int = Field(ge=0)
    ledger_posted_net_total: int
    ledger_on_hand_total: int = Field(ge=0)
    legacy_snapshot_location_total: int | None = None
    inbound_in_transit_total: int = Field(ge=0)
    outbound_in_transit_total: int = Field(ge=0)
    equation_balanced: bool


class StockReconcileResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    cutover_status: str
    equation_all_balanced: bool
    in_transit_symmetrical: bool
    legacy_inventory_items_match: bool
    total_opening_units: int = Field(ge=0)
    total_posted_net_units: int
    total_on_hand_units: int = Field(ge=0)
    total_legacy_items_units: int = Field(ge=0)
    total_inbound_in_transit_units: int = Field(ge=0)
    total_outbound_in_transit_units: int = Field(ge=0)
    total_owned_units: int = Field(ge=0)
    historical_sales_deducted: bool = False
    opening_cost_status: Literal["UNVERIFIED_OPENING_COST"] = "UNVERIFIED_OPENING_COST"
    by_location: list[StockReconcileLocationCheck] = Field(default_factory=list)


class StockBalanceRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_code: str
    location_name: str
    location_type: str
    is_system_unknown: bool = False
    product_id: str
    product_code: str | None = None
    external_product_id: str
    product_name: str
    category: str
    unit: str | None = None
    opening_quantity: int = Field(ge=0)
    posted_movements_net: int
    on_hand_quantity: int = Field(ge=0)
    reserved_quantity: int = Field(ge=0)
    non_sellable_quantity: int = Field(default=0, ge=0)
    expired_quantity: int = Field(default=0, ge=0)
    quarantined_quantity: int = Field(default=0, ge=0)
    # Goods on the shelf whose lot and expiry nobody recorded.
    unlotted_quantity: int = Field(default=0, ge=0)
    sellable_quantity: int = Field(ge=0)
    inbound_in_transit_quantity: int = Field(ge=0)
    outbound_in_transit_quantity: int = Field(ge=0)
    pending_po_inbound_quantity: int = Field(default=0, ge=0)
    owned_quantity_at_location: int = Field(ge=0)
    reorder_level: int | None = None
    stock_status: Literal["OUT_OF_STOCK", "LOW_STOCK", "IN_STOCK", "THRESHOLD_NOT_SET"]
    product_status: str = "ACTIVE"
    opening_cost_status: Literal["UNVERIFIED_OPENING_COST"] = "UNVERIFIED_OPENING_COST"
    verified_costed_quantity: int = Field(default=0, ge=0)
    latest_verified_unit_cost: str | None = None
    verified_weighted_avg_unit_cost: str | None = None
    cost_coverage_status: CostCoverageStatus = "ZERO_ON_HAND"
    reference_catalog_cost: str | None = None
    cutover_snapshot_date: date | None = None
    last_movement_at: datetime | None = None


class StockBalancesListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)
    items: list[StockBalanceRow] = Field(default_factory=list)


class StockLedgerMovementItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ledger_entry_id: str
    location_id: str
    location_name: str
    product_id: str
    product_code: str | None = None
    external_product_id: str
    product_name: str
    movement_type: StockLedgerMovementType
    quantity_before: int = Field(ge=0)
    quantity_delta: int
    quantity_after: int = Field(ge=0)
    unit_cost: str | None = None
    cost_basis_status: Literal[
        "UNVERIFIED_OPENING_COST",
        "NOT_APPLICABLE_NO_COST",
        "VERIFIED_RECEIPT_COST",
    ]
    reference_doc_type: str
    reference_doc_id: str
    reference_code: str
    counterparty_location_id: str | None = None
    counterparty_location_name: str | None = None
    reason: str
    actor_display_name: str | None = None
    occurred_at: datetime


class StockMovementsListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)
    items: list[StockLedgerMovementItem] = Field(default_factory=list)


class StockSnapshotHistoryEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_date: date
    raw_location: str
    quantity_on_hand: int = Field(ge=0)
    reorder_level: int | None = None
    import_batch_id: str | None = None
    created_at: datetime


class StockBalanceReceiptLinkItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    receipt_id: str
    receipt_code: str
    transfer_id: str
    transfer_code: str
    source_location_name: str
    received_qty: int = Field(ge=0)
    discrepancy_qty: int = Field(ge=0)
    discrepancy_resolution: TransferDiscrepancyResolution | None = None
    received_at: datetime


class StockBalancePurchaseReceiptLinkItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    receipt_id: str
    receipt_code: str
    purchase_order_id: str
    po_code: str
    supplier_name: str
    accepted_base_qty: int = Field(ge=0)
    damaged_base_qty: int = Field(ge=0)
    shortage_base_qty: int = Field(ge=0)
    actual_unit_cost_base: str | None = None
    received_at: datetime


class StockBalanceDetailResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    balance: StockBalanceRow
    equation_verified: bool
    movements: list[StockLedgerMovementItem] = Field(default_factory=list)
    snapshot_history: list[StockSnapshotHistoryEntry] = Field(default_factory=list)
    receipts_linkage: list[StockBalanceReceiptLinkItem] = Field(default_factory=list)
    purchase_receipts_linkage: list[StockBalancePurchaseReceiptLinkItem] = Field(
        default_factory=list
    )


class StocktakeLineInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=1, max_length=128)
    counted_quantity: int = Field(ge=0, le=1_000_000)
    line_note: str | None = Field(default=None, max_length=300)

    @field_validator("line_note")
    @classmethod
    def _v_note(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Ghi chú kiểm kê", max_len=300)


class CreateStocktakeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str = Field(min_length=3, max_length=36)
    notes: str | None = Field(default=None, max_length=500)
    lines: list[StocktakeLineInput] = Field(min_length=1, max_length=200)

    @field_validator("notes")
    @classmethod
    def _v_notes(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Ghi chú phiên kiểm kê", max_len=500)

    @model_validator(mode="after")
    def _v_unique_products(self) -> CreateStocktakeRequest:
        seen: set[str] = set()
        for line in self.lines:
            key = line.product_id.strip()
            if key in seen:
                raise ValueError(f"Sản phẩm '{key}' bị lặp lại trong cùng phiếu kiểm kê.")
            seen.add(key)
        return self


class PostStocktakeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # What to do when stock moved after the count. KEEP_COUNT also needs the token of the conflict the user looked at.
    conflict_resolution: StocktakeConflictResolution | None = None
    conflict_token: str | None = Field(default=None, pattern=r"^[0-9a-f]{16}$")
    idempotency_key: str | None = Field(default=None, pattern=_IDEMPOTENCY_RE)


class StocktakeLineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str
    product_code: str | None = None
    external_product_id: str
    product_name: str
    book_quantity: int = Field(ge=0)
    counted_quantity: int = Field(ge=0)
    variance_quantity: int
    posted_delta: int | None = None
    line_note: str | None = None


class StocktakeConflictMovement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    movement_type: StockLedgerMovementType
    quantity_delta: int
    reference_code: str
    occurred_at: datetime


class StocktakeConflictLine(BaseModel):
    """One product whose stock moved between the count and now."""

    model_config = ConfigDict(extra="forbid")

    product_id: str
    product_code: str | None = None
    product_name: str
    counted_quantity: int = Field(ge=0)
    book_quantity: int = Field(ge=0)
    current_quantity: int = Field(ge=0)
    quantity_if_keep_difference: int
    quantity_if_keep_count: int = Field(ge=0)
    movements: list[StocktakeConflictMovement] = Field(default_factory=list)
    movements_total: int = Field(ge=0)
    # Part of the change that the ledger rows since the count do not explain. Shown, never hidden.
    unexplained_delta: int = 0


class StocktakeConflict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str
    can_keep_difference: bool
    lines: list[StocktakeConflictLine] = Field(default_factory=list)


class StocktakeSessionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stocktake_id: str
    stocktake_code: str
    location_id: str
    location_name: str
    status: StocktakeStatus
    notes: str | None = None
    created_by_display_name: str
    posted_by_display_name: str | None = None
    freeze_book_at: datetime
    posted_at: datetime | None = None
    created_at: datetime
    total_counted_units: int = Field(ge=0)
    total_variance_units: int
    idempotent_replay: bool = False
    lines: list[StocktakeLineItem] = Field(default_factory=list)
    # Only on the detail of a draft whose stock moved after the count.
    conflict: StocktakeConflict | None = None


class StocktakeListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[StocktakeSessionItem] = Field(default_factory=list)
    total: int = Field(ge=0)


class TransferLineInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=1, max_length=128)
    requested_qty: int = Field(ge=1, le=1_000_000)
    line_note: str | None = Field(default=None, max_length=300)

    @field_validator("line_note")
    @classmethod
    def _v_note(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Ghi chú dòng chuyển kho", max_len=300)


class CreateTransferRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_location_id: str = Field(min_length=3, max_length=36)
    destination_location_id: str = Field(min_length=3, max_length=36)
    note: str | None = Field(default=None, max_length=500)
    lines: list[TransferLineInput] = Field(min_length=1, max_length=200)

    @field_validator("note")
    @classmethod
    def _v_note(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Ghi chú phiếu chuyển kho", max_len=500)

    @model_validator(mode="after")
    def _v_locations_and_lines(self) -> CreateTransferRequest:
        if self.source_location_id.strip() == self.destination_location_id.strip():
            raise ValueError("Kho xuất và kho nhận phải là hai đơn vị khác nhau.")
        seen: set[str] = set()
        for line in self.lines:
            key = line.product_id.strip()
            if key in seen:
                raise ValueError(f"Sản phẩm '{key}' bị lặp lại trong cùng phiếu chuyển kho.")
            seen.add(key)
        return self


class TransferLotChoice(BaseModel):
    """Units of one lot that really leave. Without `lot_id` they are goods nobody recorded a lot for."""

    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=1, max_length=128)
    lot_id: str | None = Field(default=None, max_length=32)
    quantity: int = Field(ge=1, le=1_000_000)


class DispatchTransferRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idempotency_key: str | None = Field(default=None, pattern=_IDEMPOTENCY_RE)
    # Products left out here take the lot that expires first.
    lot_allocations: list[TransferLotChoice] = Field(default_factory=list, max_length=1000)


class CancelTransferRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=200)

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, value: str) -> str:
        cleaned = _clean_optional_text(value, field_label="Lý do hủy phiếu", max_len=200)
        if cleaned is None or len(cleaned) < 3:
            raise ValueError("Vui lòng nhập lý do hủy phiếu (ít nhất 3 ký tự).")
        return cleaned


class ReceivedLotInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lot_id: str | None = Field(default=None, max_length=32)
    received_qty: int = Field(default=0, ge=0, le=1_000_000)
    discrepancy_qty: int = Field(default=0, ge=0, le=1_000_000)


class TransferReceiptLineInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=1, max_length=128)
    received_qty: int = Field(ge=0, le=1_000_000)
    discrepancy_qty: int = Field(default=0, ge=0, le=1_000_000)
    discrepancy_resolution: TransferDiscrepancyResolution | None = None
    discrepancy_reason: str | None = Field(default=None, max_length=300)
    # Needed only when several lots of the product are on the way and just a part of them arrived.
    lots: list[ReceivedLotInput] | None = Field(default=None, max_length=200)

    @field_validator("discrepancy_reason")
    @classmethod
    def _v_disc_reason(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Lý do chênh lệch nhận hàng", max_len=300)

    @model_validator(mode="after")
    def _v_qty(self) -> TransferReceiptLineInput:
        if self.received_qty + self.discrepancy_qty <= 0:
            raise ValueError("Mỗi dòng nhận hàng cần số lượng thực nhận hoặc chênh lệch lớn hơn 0.")
        if self.discrepancy_qty > 0 and self.discrepancy_resolution is None:
            raise ValueError("Cần chọn cách xử lý chênh lệch khi hàng nhận thiếu so với số lượng đối soát.")
        if self.discrepancy_qty == 0 and self.discrepancy_resolution is not None:
            raise ValueError("Không chọn cách xử lý chênh lệch khi số lượng chênh lệch bằng 0.")
        if self.discrepancy_qty > 0 and not self.discrepancy_reason:
            raise ValueError("Vui lòng nhập lý do chênh lệch khi ghi nhận thiếu hoặc trả lại hàng đi đường.")
        return self


class ReceiveTransferRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str | None = Field(default=None, max_length=500)
    idempotency_key: str | None = Field(default=None, pattern=_IDEMPOTENCY_RE)
    lines: list[TransferReceiptLineInput] = Field(min_length=1, max_length=200)

    @field_validator("note")
    @classmethod
    def _v_note(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Ghi chú phiếu nhận kho", max_len=500)

    @model_validator(mode="after")
    def _v_unique(self) -> ReceiveTransferRequest:
        seen: set[str] = set()
        for line in self.lines:
            key = line.product_id.strip()
            if key in seen:
                raise ValueError(f"Sản phẩm '{key}' bị lặp lại trong phiếu nhận hàng.")
            seen.add(key)
        return self


class StockTransferLotItem(LotLabel):
    dispatched_qty: int = Field(ge=1)
    received_qty: int = Field(ge=0)
    returned_to_source_qty: int = Field(ge=0)
    transit_loss_qty: int = Field(ge=0)
    remaining_in_transit_qty: int = Field(ge=0)


class TransferLotOption(LotLabel):
    available_qty: int = Field(ge=0)
    suggested_qty: int = Field(ge=0)


class TransferLotOptionsLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str
    product_code: str | None = None
    product_name: str
    requested_qty: int
    sellable_qty: int
    lots: list[TransferLotOption] = Field(default_factory=list)
    unlotted_available_qty: int = Field(ge=0)
    unlotted_suggested_qty: int = Field(ge=0)


class TransferLotOptionsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transfer_id: str
    lines: list[TransferLotOptionsLine] = Field(default_factory=list)


class StockTransferLineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str
    product_code: str | None = None
    external_product_id: str
    product_name: str
    requested_qty: int = Field(ge=1)
    dispatched_qty: int = Field(ge=0)
    received_qty: int = Field(ge=0)
    returned_to_source_qty: int = Field(ge=0)
    transit_loss_qty: int = Field(ge=0)
    remaining_in_transit_qty: int = Field(ge=0)
    lots: list[StockTransferLotItem] = Field(default_factory=list)
    unlotted_dispatched_qty: int = Field(default=0, ge=0)
    unlotted_in_transit_qty: int = Field(default=0, ge=0)
    line_note: str | None = None


class StockTransferReceiptLineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str
    product_code: str | None = None
    external_product_id: str
    product_name: str
    received_qty: int = Field(ge=0)
    discrepancy_qty: int = Field(ge=0)
    discrepancy_resolution: TransferDiscrepancyResolution | None = None
    discrepancy_reason: str | None = None
    linked_adjustment_doc_id: str | None = None


class StockTransferReceiptItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    receipt_id: str
    receipt_code: str
    received_by_display_name: str
    note: str | None = None
    received_at: datetime
    lines: list[StockTransferReceiptLineItem] = Field(default_factory=list)


class StockTransferItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transfer_id: str
    transfer_code: str
    source_location_id: str
    source_location_name: str
    destination_location_id: str
    destination_location_name: str
    status: StockTransferStatus
    note: str | None = None
    created_by_display_name: str
    dispatched_by_display_name: str | None = None
    dispatched_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    total_requested_units: int = Field(ge=1)
    total_dispatched_units: int = Field(ge=0)
    total_received_units: int = Field(ge=0)
    total_in_transit_units: int = Field(ge=0)
    idempotent_replay: bool = False
    line_count: int = Field(default=0, ge=0, description="Số mặt hàng trên phiếu, kể cả khi danh sách không kèm dòng hàng")
    lines: list[StockTransferLineItem] = Field(default_factory=list)
    receipts: list[StockTransferReceiptItem] = Field(default_factory=list)


class StockTransferListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[StockTransferItem] = Field(default_factory=list)
    total: int = Field(ge=0)


QuickTransferMode = Literal["EXECUTE_IMMEDIATELY", "DISPATCH_IN_TRANSIT"]


class QuickExecuteTransferLineInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=1, max_length=128)
    quantity: int = Field(ge=1, le=1_000_000)
    line_note: str | None = Field(default=None, max_length=300)

    @field_validator("line_note")
    @classmethod
    def _v_note(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Ghi chú dòng điều chuyển", max_len=300)


class QuickExecuteTransferRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_location_id: str = Field(min_length=3, max_length=36)
    destination_location_id: str = Field(min_length=3, max_length=36)
    mode: QuickTransferMode = "EXECUTE_IMMEDIATELY"
    note: str | None = Field(default=None, max_length=500)
    idempotency_key: str | None = Field(default=None, pattern=_IDEMPOTENCY_RE)
    lines: list[QuickExecuteTransferLineInput] = Field(min_length=1, max_length=200)

    @field_validator("note")
    @classmethod
    def _v_note(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Ghi chú điều chuyển", max_len=500)

    @model_validator(mode="after")
    def _v_locations_and_lines(self) -> QuickExecuteTransferRequest:
        if self.source_location_id.strip() == self.destination_location_id.strip():
            raise ValueError("Kho xuất và cơ sở nhận phải là hai đơn vị khác nhau.")
        seen: set[str] = set()
        for line in self.lines:
            key = line.product_id.strip()
            if key in seen:
                raise ValueError(f"Sản phẩm '{key}' bị lặp lại trong cùng phiếu điều chuyển.")
            seen.add(key)
        return self


class QuickExecuteTransferResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transfer: StockTransferItem
    mode: QuickTransferMode
    cash_outflow_vnd: str = "0"
    summary_vi: str
    idempotent_replay: bool = False


class AdjustmentDocLineInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=1, max_length=128)
    quantity_delta: int
    line_reason: str | None = Field(default=None, max_length=300)

    @field_validator("quantity_delta")
    @classmethod
    def _v_delta(cls, value: int) -> int:
        if value == 0 or abs(value) > 1_000_000:
            raise ValueError("Số lượng biến động phải khác 0 và trong phạm vi cho phép.")
        return value

    @field_validator("line_reason")
    @classmethod
    def _v_reason(cls, value: str | None) -> str | None:
        return _clean_optional_text(value, field_label="Lý do chi tiết", max_len=300)


class CreateAdjustmentDocRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str = Field(min_length=3, max_length=36)
    doc_type: Literal["DAMAGE_WRITE_OFF", "DISCREPANCY_ADJUSTMENT"]
    reason: str = Field(min_length=3, max_length=500)
    idempotency_key: str | None = Field(default=None, pattern=_IDEMPOTENCY_RE)
    lines: list[AdjustmentDocLineInput] = Field(min_length=1, max_length=200)

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, value: str) -> str:
        return _clean_text(value, field_label="Lý do chứng từ kho", min_len=3, max_len=500)

    @model_validator(mode="after")
    def _v_lines(self) -> CreateAdjustmentDocRequest:
        seen: set[str] = set()
        for line in self.lines:
            key = line.product_id.strip()
            if key in seen:
                raise ValueError(f"Sản phẩm '{key}' bị lặp lại trong cùng chứng từ kho.")
            seen.add(key)
            if self.doc_type == "DAMAGE_WRITE_OFF" and line.quantity_delta >= 0:
                raise ValueError("Chứng từ xuất hủy / hư hỏng chỉ nhận số lượng biến động âm (< 0).")
        return self


class ReverseAdjustmentDocRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=500)
    idempotency_key: str | None = Field(default=None, pattern=_IDEMPOTENCY_RE)

    @field_validator("reason")
    @classmethod
    def _v_reason(cls, value: str) -> str:
        return _clean_text(value, field_label="Lý do đảo bút toán", min_len=3, max_len=500)


class StockAdjustmentDocLineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str
    product_code: str | None = None
    external_product_id: str
    product_name: str
    quantity_before: int = Field(ge=0)
    quantity_delta: int
    quantity_after: int = Field(ge=0)
    line_reason: str | None = None


class StockAdjustmentDocItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_id: str
    doc_code: str
    doc_type: StockAdjustmentDocType
    status: StockAdjustmentDocStatus
    location_id: str
    location_name: str
    reverses_doc_id: str | None = None
    reversed_by_doc_id: str | None = None
    reason: str
    created_by_display_name: str
    created_at: datetime
    reversed_at: datetime | None = None
    idempotent_replay: bool = False
    lines: list[StockAdjustmentDocLineItem] = Field(default_factory=list)


class StockAdjustmentDocsListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[StockAdjustmentDocItem] = Field(default_factory=list)
    total: int = Field(ge=0)


class StockWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    ledger_active: bool
    cutover: StockCutoverRunSummary | None = None
    locations: list[StockLocationOption] = Field(default_factory=list)
    total_on_hand_units: int = Field(ge=0)
    total_reserved_units: int = Field(ge=0)
    total_non_sellable_units: int = Field(default=0, ge=0)
    total_expired_units: int = Field(default=0, ge=0)
    total_quarantined_units: int = Field(default=0, ge=0)
    total_sellable_units: int = Field(ge=0)
    total_inbound_in_transit_units: int = Field(ge=0)
    total_outbound_in_transit_units: int = Field(ge=0)
    total_owned_units: int = Field(ge=0)
    distinct_products_count: int = Field(ge=0)
    out_of_stock_pairs_count: int = Field(ge=0)
    low_stock_pairs_count: int = Field(ge=0)
    stockout_rate_pct: float | None = None
    inventory_turnover_status: Literal["AWAITING_VERIFIED_COST_AND_SALES_LEDGER"] = (
        "AWAITING_VERIFIED_COST_AND_SALES_LEDGER"
    )
    inventory_turnover_note_vi: str
    active_transfers_count: int = Field(ge=0)
    draft_stocktakes_count: int = Field(ge=0)
    pending_po_inbound_units: int = Field(default=0, ge=0)
    open_purchase_orders_count: int = Field(default=0, ge=0)
    supplier_receipt_capability_status: Literal[
        "DEFERRED_TO_PURCHASE_29",
        "AVAILABLE_PURCHASE_29",
    ] = "AVAILABLE_PURCHASE_29"
    supplier_receipt_note_vi: str
    opening_cost_note_vi: str


class DashboardOverduePurchaseOrderItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purchase_order_id: str
    po_code: str
    supplier_name: str
    destination_location_name: str
    expected_delivery_date: date
    days_overdue: int = Field(ge=1)
    remaining_base_units: int = Field(ge=0)


class DashboardInventoryAlertItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_name: str
    product_id: str
    product_code: str | None = None
    external_product_id: str
    product_name: str
    category: str
    on_hand_quantity: int = Field(ge=0)
    sellable_quantity: int = Field(ge=0)
    reorder_level: int | None = None
    inbound_in_transit_quantity: int = Field(ge=0)
    stock_status: Literal["OUT_OF_STOCK", "LOW_STOCK", "IN_STOCK", "THRESHOLD_NOT_SET"]


class DashboardProfitOverviewBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profit_metric_basis: Literal["GROSS_PROFIT_PRE_OPERATING_EXPENSE_UNAPPROVED"] = (
        "GROSS_PROFIT_PRE_OPERATING_EXPENSE_UNAPPROVED"
    )
    is_net_profit: bool = False
    is_enterprise_approved_accounting_standard: bool = False
    cost_coverage_status: Literal[
        "FULL_VERIFIED",
        "PARTIAL_VERIFIED",
        "NO_VERIFIED_COST",
        "NO_SALES_ACTIVITY",
    ] = "NO_SALES_ACTIVITY"
    cost_coverage_revenue_pct: float | None = None
    gross_sales_revenue_vnd: str = "0"
    net_revenue_after_returns_vnd: str = "0"
    customer_returns_revenue_vnd: str = "0"
    customer_returns_count: int = Field(default=0, ge=0)
    return_rate_units_pct: float | None = None
    verified_scope_net_revenue_vnd: str = "0"
    verified_net_cogs_vnd: str | None = None
    verified_gross_profit_vnd: str | None = None
    verified_gross_margin_pct: float | None = None
    total_gross_profit_vnd: str | None = None
    unverified_scope_net_revenue_vnd: str = "0"


class DashboardInventoryOverviewSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ledger_active: bool
    cutover_snapshot_date: date | None = None
    total_on_hand_units: int = Field(ge=0)
    total_sellable_units: int = Field(ge=0)
    total_in_transit_units: int = Field(ge=0)
    total_owned_units: int = Field(ge=0)
    out_of_stock_count: int = Field(ge=0)
    low_stock_count: int = Field(ge=0)
    stockout_rate_pct: float | None = None
    in_transit_transfers_count: int = Field(ge=0)
    draft_stocktakes_count: int = Field(ge=0)
    open_purchase_orders_count: int = Field(default=0, ge=0)
    pending_po_inbound_units: int = Field(default=0, ge=0)
    overdue_purchase_orders_count: int = Field(default=0, ge=0)
    verified_cost_pairs_count: int = Field(default=0, ge=0)
    replenishment_ready_products_count: int = Field(default=0, ge=0)
    inventory_turnover_status: Literal[
        "AWAITING_VERIFIED_COST_AND_SALES_LEDGER",
        "PARTIAL_VERIFIED_LEDGER_COGS",
        "VERIFIED_LEDGER_COGS_READY",
    ] = "AWAITING_VERIFIED_COST_AND_SALES_LEDGER"
    opening_cost_status: Literal["UNVERIFIED_OPENING_COST"] = "UNVERIFIED_OPENING_COST"
    profit_overview: DashboardProfitOverviewBlock | None = None
    low_stock_items: list[DashboardInventoryAlertItem] = Field(default_factory=list)
    active_transfers: list[StockTransferItem] = Field(default_factory=list)
    late_purchase_orders: list[DashboardOverduePurchaseOrderItem] = Field(default_factory=list)
