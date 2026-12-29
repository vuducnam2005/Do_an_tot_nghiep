"""Pydantic v2 contracts for Inventory Lot & Expiry tracking (BUSINESS-ADVISOR)."""

from __future__ import annotations

from datetime import date, datetime
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_LOT_CODE_RE = re.compile(r"^[A-Za-z0-9._/-]{1,64}$")

ExpiryBucketCode = Literal[
    "EXPIRED",
    "EXPIRING_TODAY",
    "EXPIRING_7D",
    "EXPIRING_30D",
    "HEALTHY",
    "NO_EXPIRY",
]
ExpiryDateType = Literal["EXPIRY", "BEST_BEFORE", "NONE"]
LotStatusCode = Literal["ACTIVE", "QUARANTINED", "DEPLETED", "EXPIRED_BLOCKED"]
LotSourceType = Literal[
    "MANUAL_ENTRY",
    "CSV_IMPORT",
    "PURCHASE_RECEIPT",
    "OPENING_ASSIGNMENT",
    "TRANSFER_RECEIPT",
    "CUSTOMER_RETURN",
]
LotStatusAction = Literal["QUARANTINE", "RELEASE", "INSPECT"]


def clean_lot_code(value: str) -> str:
    cleaned = value.strip()
    if not _LOT_CODE_RE.fullmatch(cleaned):
        raise ValueError("Mã lô chỉ được chứa chữ cái, chữ số và ký tự . _ / - (tối đa 64 ký tự).")
    return cleaned


class LotLabel(BaseModel):
    """What the label on the goods says, plus how close the expiry is today."""

    model_config = ConfigDict(extra="forbid")

    lot_id: str
    lot_code: str
    manufactured_date: date | None = None
    expiry_date: date | None = None
    expiry_date_type: ExpiryDateType
    expiry_bucket: ExpiryBucketCode
    days_until_expiry: int | None = None


class DocumentLotItem(LotLabel):
    """Units of a lot on one document line, and how many of that lot are left in the branch today."""

    quantity: int = Field(ge=1)
    remaining_quantity: int = Field(ge=0)


class ReceivedLotLine(BaseModel):
    """A lot as printed on the goods being received."""

    model_config = ConfigDict(extra="forbid")

    lot_code: str = Field(min_length=1, max_length=64)
    quantity: int = Field(ge=1, le=10_000_000)
    manufactured_date: date | None = None
    expiry_date: date | None = None
    expiry_date_type: ExpiryDateType = "EXPIRY"

    @field_validator("lot_code")
    @classmethod
    def _v_code(cls, value: str) -> str:
        return clean_lot_code(value)

    @model_validator(mode="after")
    def _v_dates(self) -> ReceivedLotLine:
        if self.manufactured_date and self.expiry_date and self.manufactured_date > self.expiry_date:
            raise ValueError(f"Lô {self.lot_code}: ngày sản xuất không được sau hạn dùng.")
        if self.expiry_date is None:
            self.expiry_date_type = "NONE"
        elif self.expiry_date_type == "NONE":
            raise ValueError(f"Lô {self.lot_code}: vui lòng chọn loại hạn dùng.")
        return self


class ReturnedLotLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lot_id: str | None = Field(default=None, max_length=32)
    quantity: int = Field(ge=1, le=10_000_000)


class CreateOrAssignLotRequest(BaseModel):
    """Create or assign a lot against reconcilable stock at a permitted branch/warehouse."""

    model_config = ConfigDict(extra="forbid")

    location_id: str = Field(min_length=4, max_length=40)
    product_id: str = Field(min_length=1, max_length=128)
    lot_code: str = Field(min_length=1, max_length=64)
    quantity: int = Field(ge=1, le=1_000_000)
    manufactured_date: date | None = None
    expiry_date: date | None = None
    expiry_date_type: ExpiryDateType = "EXPIRY"
    received_date: date | None = None
    source_type: LotSourceType = "OPENING_ASSIGNMENT"
    source_ref_id: str | None = Field(default=None, max_length=64)
    note: str | None = Field(default=None, max_length=500)
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=80)

    @field_validator("lot_code")
    @classmethod
    def _validate_lot_code(cls, value: str) -> str:
        return clean_lot_code(value)

    @field_validator("note")
    @classmethod
    def _clean_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def _validate_dates(self) -> CreateOrAssignLotRequest:
        if (
            self.manufactured_date is not None
            and self.expiry_date is not None
            and self.manufactured_date > self.expiry_date
        ):
            raise ValueError("Ngày sản xuất không được lớn hơn ngày hết hạn.")
        if self.expiry_date is None and self.expiry_date_type != "NONE":
            self.expiry_date_type = "NONE"
        return self


class UpdateLotStatusRequest(BaseModel):
    """Quarantine, release, or record an inspection check on a lot (never deletes stock silently)."""

    model_config = ConfigDict(extra="forbid")

    action: LotStatusAction
    quarantined_quantity: int | None = Field(default=None, ge=0, le=1_000_000)
    note: str = Field(min_length=3, max_length=500)

    @field_validator("note")
    @classmethod
    def _clean_note(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("Vui lòng nhập ghi chú kiểm tra ít nhất 3 ký tự.")
        return cleaned


class LotMovementItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    public_id: str
    movement_type: str
    movement_label_vi: str
    quantity_delta: int
    remaining_after: int
    stock_ledger_entry_id: int | None = None
    actor_name: str | None = None
    note: str | None = None
    created_at: datetime


class InventoryLotItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    public_id: str
    location_id: str
    location_name: str
    product_id: str
    product_code: str | None = None
    product_name: str
    category: str
    unit: str | None = None
    lot_code: str
    manufactured_date: date | None = None
    expiry_date: date | None = None
    expiry_date_type: ExpiryDateType
    received_date: date
    initial_quantity: int
    remaining_quantity: int
    quarantined_quantity: int
    sellable_lot_quantity: int
    status: LotStatusCode
    expiry_bucket: ExpiryBucketCode
    expiry_bucket_label_vi: str
    days_until_expiry: int | None = None
    estimated_stock_value_vnd: int | None = None
    cost_basis_label_vi: str | None = None
    source_type: LotSourceType
    note: str | None = None
    last_inspected_at: datetime | None = None
    updated_at: datetime


class ExpiryBucketSummaryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bucket: ExpiryBucketCode
    label_vi: str
    lots_count: int = Field(ge=0)
    distinct_products_count: int = Field(ge=0)
    units_quantity: int = Field(ge=0)
    estimated_value_vnd: int | None = None


class InventoryLotsListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expiry_evaluation_date: date
    timezone_name: str = "Asia/Ho_Chi_Minh"
    warning_days_short: int = 7
    warning_days_medium: int = 30
    cost_visibility: Literal["VISIBLE", "RESTRICTED"]
    total_on_hand_units: int = Field(ge=0)
    total_tracked_lot_units: int = Field(ge=0)
    untracked_stock_units: int = Field(ge=0)
    untracked_products_count: int = Field(ge=0)
    lot_coverage_pct: float | None = None
    has_any_lot_data: bool
    bucket_summary: list[ExpiryBucketSummaryItem]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)
    items: list[InventoryLotItem]


class LotCsvImportPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    csv_content: str = Field(min_length=5, max_length=1_500_000)
    default_location_id: str | None = Field(default=None, max_length=40)


class LotCsvRowPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    row_number: int
    location_id: str | None = None
    location_name: str | None = None
    product_id: str | None = None
    product_name: str | None = None
    lot_code: str | None = None
    quantity: int | None = None
    manufactured_date: date | None = None
    expiry_date: date | None = None
    expiry_date_type: ExpiryDateType = "EXPIRY"
    status: Literal["VALID", "ERROR"]
    error_message_vi: str | None = None


class LotCsvImportPreviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_rows: int = Field(ge=0)
    valid_rows: int = Field(ge=0)
    error_rows: int = Field(ge=0)
    can_commit: bool
    rows: list[LotCsvRowPreview]


class LotCsvImportCommitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    csv_content: str = Field(min_length=5, max_length=1_500_000)
    default_location_id: str | None = Field(default=None, max_length=40)
    idempotency_key: str = Field(min_length=4, max_length=80)


class LotCsvImportCommitResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idempotency_key: str
    replayed: bool
    created_lots_count: int = Field(ge=0)
    total_assigned_units: int = Field(ge=0)
    lots: list[InventoryLotItem]
