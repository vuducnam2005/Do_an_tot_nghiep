from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.data_pipeline.schemas import DataClassification

FileFormat = Literal["CSV", "XLSX"]
FormulaPolicy = Literal["REJECT", "CACHED_VALUE_ONLY"]
CanonicalSalesField = Literal[
    "order_id",
    "order_date",
    "product_id",
    "product_name",
    "category",
    "quantity",
    "unit_price",
    "channel",
    "branch_code",
    "currency",
    "order_status",
]

ImportStatus = Literal[
    "PREVIEW_VALID",
    "PREVIEW_INVALID",
    "QUEUED",
    "COMMITTING",
    "COMMITTED",
    "FAILED_COMMIT",
]
PublishStatus = Literal[
    "NOT_STARTED",
    "PENDING",
    "PUBLISHING",
    "PUBLISHED",
    "FAILED_PUBLISH",
]
JobType = Literal["COMMIT_AND_PUBLISH", "PUBLISH_ONLY"]
JobStatus = Literal["QUEUED", "RUNNING", "SUCCEEDED", "FAILED"]
JobCheckpoint = Literal[
    "ENQUEUED",
    "DB_COMMITTED",
    "SNAPSHOT_EXPORTED",
    "GOLD_PUBLISHED",
]
OrderAction = Literal["NEW", "DUPLICATE_SKIP", "CONFLICT"]
SalesOrderOrigin = Literal["HISTORICAL_IMPORT", "OPERATIONAL_POS", "ONLINE_STOREFRONT"]
SalesOrderOriginFilter = Literal["ALL", "HISTORICAL_IMPORT", "OPERATIONAL_POS", "ONLINE_STOREFRONT"]
OrderSortOption = Literal[
    "order_date_desc",
    "order_date_asc",
    "total_revenue_desc",
    "total_revenue_asc",
    "created_at_desc",
]


def format_decimal_vnd(value: Decimal | int) -> str:
    """Serialize integer VND Decimal deterministically without floating-point or exponent notation."""
    if isinstance(value, int):
        return str(value)
    return str(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


class SalesImportPreviewRequest(BaseModel):
    """JSON payload submitted to preview/validate a CSV or XLSX file prior to confirmation."""

    model_config = ConfigDict(extra="forbid")

    filename: str = Field(min_length=1, max_length=255)
    csv_text: str | None = Field(default=None)
    file_content_base64: str | None = Field(default=None)
    sheet_name: str | None = Field(default=None, max_length=120)
    formula_policy: FormulaPolicy = Field(default="REJECT")
    column_mapping: dict[str, str] | None = Field(default=None)
    mapping_profile_id: str | None = Field(default=None, max_length=32)
    batch_group_id: str | None = Field(default=None, max_length=32)
    source_profile: str = Field(default="standard_retail_vnd", min_length=1, max_length=64)
    source_confirmed: bool = Field(default=True)

    @field_validator("source_confirmed")
    @classmethod
    def require_source_confirmed(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Vui lòng đánh dấu xác nhận nguồn dữ liệu trước khi kiểm tra tệp.")
        return value

    @model_validator(mode="after")
    def validate_single_payload_source(self) -> "SalesImportPreviewRequest":
        has_csv = self.csv_text is not None and len(self.csv_text) > 0
        has_b64 = self.file_content_base64 is not None and len(self.file_content_base64.strip()) > 0
        if has_csv and has_b64:
            raise ValueError("Chỉ được gửi một trong hai trường csv_text hoặc file_content_base64.")
        if not has_csv and not has_b64:
            raise ValueError("Cần cung cấp nội dung tệp csv_text hoặc file_content_base64.")
        return self


class SalesEmptyBodyRequest(BaseModel):
    """Strict empty JSON object for commit/retry commands (never accepts rows from client)."""

    model_config = ConfigDict(extra="forbid")


class SalesImportWarning(BaseModel):
    """Non-blocking validation or deduplication warning for preview/audit display."""

    code: str
    message: str
    count: int = Field(default=1, ge=1)


class SalesPreviewRow(BaseModel):
    """Bounded normalized preview row returned to the UI before commit."""

    row_number: int = Field(ge=2)
    order_id: str
    order_date: date
    product_id: str
    product_name: str
    category: str
    channel: str
    branch_code: str | None = None
    currency: str
    quantity: int = Field(ge=1)
    unit_price: str
    line_revenue: str
    order_action: OrderAction


class SalesImportErrorItem(BaseModel):
    """Safe per-row validation or order-conflict error without internal paths or raw payloads."""

    row_number: int = Field(ge=1)
    field_name: str | None = None
    error_code: str
    message: str
    order_id_ref: str | None = None
    product_id_ref: str | None = None


class SalesImportErrorListResponse(BaseModel):
    """Paginated row-level error list for an import batch."""

    import_id: str
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)
    items: list[SalesImportErrorItem]


class SalesImportJobInfo(BaseModel):
    """Durable background job status and checkpoint snapshot."""

    job_id: str
    job_type: JobType
    status: JobStatus
    checkpoint: JobCheckpoint
    attempt_count: int = Field(ge=0)
    max_attempts: int = Field(ge=1)
    step_label: str
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    db_committed_at: datetime | None = None
    finished_at: datetime | None = None
    updated_at: datetime


class SalesImportBatchSummary(BaseModel):
    """Summary metadata and dual status for a sales CSV import batch."""

    import_id: str
    filename: str
    source_profile: str
    source_label: str
    source_namespace: str
    data_classification: DataClassification
    provenance_confirmed_by: str | None = None
    currency: str
    file_format: FileFormat = "CSV"
    selected_sheet_name: str | None = None
    formula_policy: FormulaPolicy = "REJECT"
    mapping_profile_id: str | None = None
    applied_mapping: dict[str, str] = Field(default_factory=dict)
    batch_group_id: str | None = None
    file_checksum_sha256: str
    file_size_bytes: int = Field(ge=1)
    import_status: ImportStatus
    publish_status: PublishStatus
    total_rows: int = Field(ge=0)
    valid_rows: int = Field(ge=0)
    error_rows: int = Field(ge=0)
    warning_count: int = Field(ge=0)
    total_orders_in_file: int = Field(ge=0)
    new_orders_count: int = Field(ge=0)
    duplicate_orders_count: int = Field(ge=0)
    conflict_orders_count: int = Field(ge=0)
    invalid_orders_count: int = Field(default=0, ge=0)
    inserted_orders_count: int = Field(ge=0)
    inserted_items_count: int = Field(ge=0)
    skipped_duplicate_orders_count: int = Field(ge=0)
    error_code: str | None = None
    error_message: str | None = None
    gold_run_id: str | None = None
    snapshot_id: str | None = None
    snapshot_watermark: int | None = None
    created_by_username: str
    can_commit: bool
    can_retry: bool
    created_at: datetime
    committed_at: datetime | None = None
    published_at: datetime | None = None


class SalesImportPreviewResponse(SalesImportBatchSummary):
    """Response returned by POST /api/v1/sales/imports/preview."""

    warnings: list[SalesImportWarning]
    preview_rows: list[SalesPreviewRow]
    errors_preview: list[SalesImportErrorItem]
    has_more_errors: bool


class SalesImportDetailResponse(BaseModel):
    """Detailed status of an import batch, preview excerpt, errors excerpt, and job checkpoint."""

    batch: SalesImportBatchSummary
    warnings: list[SalesImportWarning]
    preview_rows: list[SalesPreviewRow]
    errors_preview: list[SalesImportErrorItem]
    has_more_errors: bool
    latest_job: SalesImportJobInfo | None = None


class SalesImportListResponse(BaseModel):
    """Paginated import history list."""

    items: list[SalesImportBatchSummary]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)


class SalesImportCommitResponse(BaseModel):
    """202 Accepted response when commit or publish retry job is enqueued."""

    import_id: str
    job_id: str
    import_status: ImportStatus
    publish_status: PublishStatus
    job_status: JobStatus
    checkpoint: JobCheckpoint
    step_label: str
    status_url: str
    idempotent_replay: bool
    message: str


class SalesOrderLocationOption(BaseModel):
    """Permitted branch/store filter option for GET /api/v1/sales/orders."""

    location_id: str
    location_code: str
    location_name: str


class SalesOrderSummaryItem(BaseModel):
    """Order row in paginated GET /api/v1/sales/orders."""

    order_id: str
    external_order_id: str
    order_origin: SalesOrderOrigin = "HISTORICAL_IMPORT"
    operational_sale_id: str | None = None
    order_date: date
    channel: str
    location_id: str | None = None
    branch_code: str | None = None
    location_name: str | None = None
    customer_name: str | None = None
    order_status: str | None = None
    payment_status: str | None = None
    stock_issue_status: str | None = None
    publish_status: PublishStatus | None = None
    currency: str
    item_count: int = Field(ge=1)
    total_quantity: int = Field(ge=1)
    total_revenue: str
    import_id: str
    created_at: datetime


class SalesOrderListSummary(BaseModel):
    """Filtered totals across all matched orders in PostgreSQL."""

    total_orders: int = Field(ge=0)
    total_quantity: int = Field(ge=0)
    total_revenue: str
    currency: str


class SalesOrderListResponse(BaseModel):
    """Paginated sales order listing with server-side filters and totals."""

    items: list[SalesOrderSummaryItem]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)
    summary: SalesOrderListSummary
    available_channels: list[str]
    available_locations: list[SalesOrderLocationOption] = Field(default_factory=list)
    pending_draft_orders_count: int = Field(default=0, ge=0)
    unpublished_orders_count: int = Field(default=0, ge=0)


class SalesOrderLineItem(BaseModel):
    """Historical or synced SKU line item belonging to a committed sales order."""

    product_id: str
    product_code: str | None = None
    product_name: str
    category: str
    thumbnail_url: str | None = None
    unit: str | None = None
    quantity: int = Field(ge=1)
    unit_price: str
    line_revenue: str
    source_row_number: int = Field(ge=2)


class SalesOrderDetailResponse(BaseModel):
    """Full header, exact totals, and items for GET /api/v1/sales/orders/{id}."""

    order_id: str
    external_order_id: str
    order_origin: SalesOrderOrigin = "HISTORICAL_IMPORT"
    operational_sale_id: str | None = None
    source_namespace: str
    order_date: date
    channel: str
    location_id: str | None = None
    branch_code: str | None = None
    location_name: str | None = None
    customer_name: str | None = None
    order_status: str | None = None
    payment_status: str | None = None
    stock_issue_status: str | None = None
    publish_status: PublishStatus | None = None
    currency: str
    data_classification: DataClassification
    item_count: int = Field(ge=1)
    total_quantity: int = Field(ge=1)
    total_revenue: str
    import_id: str
    created_at: datetime
    items: list[SalesOrderLineItem]


class SalesCanonicalFieldSpec(BaseModel):
    """Metadata describing one canonical target field in the sales import contract."""

    field_name: CanonicalSalesField
    label: str
    required: bool
    description: str


class SalesImportInspectRequest(BaseModel):
    """Inspect CSV or XLSX sheets, column headers, and bounded sample rows before validation."""

    model_config = ConfigDict(extra="forbid")

    filename: str = Field(min_length=1, max_length=255)
    csv_text: str | None = Field(default=None)
    file_content_base64: str | None = Field(default=None)
    sheet_name: str | None = Field(default=None, max_length=120)
    formula_policy: FormulaPolicy = Field(default="REJECT")

    @model_validator(mode="after")
    def validate_single_payload_source(self) -> "SalesImportInspectRequest":
        has_csv = self.csv_text is not None and len(self.csv_text) > 0
        has_b64 = self.file_content_base64 is not None and len(self.file_content_base64.strip()) > 0
        if has_csv and has_b64:
            raise ValueError("Chỉ được gửi một trong hai trường csv_text hoặc file_content_base64.")
        if not has_csv and not has_b64:
            raise ValueError("Cần cung cấp nội dung tệp csv_text hoặc file_content_base64.")
        return self


class SalesImportInspectResponse(BaseModel):
    """Extracted worksheet list, headers, bounded sample rows, and default alias suggestions."""

    filename: str
    file_format: FileFormat
    sheet_names: list[str]
    selected_sheet_name: str | None = None
    headers: list[str]
    sample_rows: list[dict[str, str]]
    suggested_mapping: dict[str, str]
    unmapped_required_fields: list[str]
    formula_cells_count: int = Field(ge=0)
    cached_formula_cells_count: int = Field(ge=0)
    canonical_fields: list[SalesCanonicalFieldSpec]


class MappingProfileItem(BaseModel):
    """Saved column mapping and XLSX policy template scoped by source_namespace."""

    profile_id: str
    source_namespace: str
    source_profile: str
    profile_name: str
    file_format: FileFormat
    sheet_name: str | None = None
    formula_policy: FormulaPolicy
    column_mapping: dict[str, str]
    created_by_username: str | None = None
    created_at: datetime
    updated_at: datetime


class MappingProfileListResponse(BaseModel):
    """Collection of saved column mapping profiles for the active source namespace."""

    items: list[MappingProfileItem]
    total: int = Field(ge=0)


class SaveMappingProfileRequest(BaseModel):
    """Create or update a reusable column mapping template."""

    model_config = ConfigDict(extra="forbid")

    profile_name: str = Field(min_length=2, max_length=120)
    file_format: FileFormat = "CSV"
    sheet_name: str | None = Field(default=None, max_length=120)
    formula_policy: FormulaPolicy = "REJECT"
    column_mapping: dict[str, str] = Field(min_length=1)
    source_profile: str = Field(default="standard_retail_vnd", min_length=1, max_length=64)


class SuggestMappingRequest(BaseModel):
    """Strict header-only payload for controlled AI/alias column mapping suggestions."""

    model_config = ConfigDict(extra="forbid")

    headers: list[str] = Field(min_length=1, max_length=50)
    file_format: FileFormat = "CSV"
    sheet_name: str | None = Field(default=None, max_length=120)


class SuggestMappingResponse(BaseModel):
    """Suggested header mapping that always requires explicit user confirmation."""

    provider_used: str
    ai_assisted: bool
    requires_confirmation: Literal[True] = True
    suggested_mapping: dict[str, str]
    confidence_notes: dict[str, str]
    missing_required_fields: list[str]
    message: str


class BatchCommitRequest(BaseModel):
    """Commit and publish a validated queue of previewed import batches in sequence."""

    model_config = ConfigDict(extra="forbid")

    import_ids: list[str] = Field(min_length=1, max_length=20)


class BatchCommitResponse(BaseModel):
    """202 Accepted summary returned when multiple batches are queued under one group."""

    batch_group_id: str
    queued_count: int = Field(ge=0)
    items: list[SalesImportCommitResponse]
