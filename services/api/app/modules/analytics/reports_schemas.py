from __future__ import annotations

from datetime import date, datetime
from typing import Literal, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.data_pipeline.schemas import DataClassification
from app.modules.analytics.schemas import DateRange
from app.modules.metrics.schemas import MetricCompareMode

ReportType = Literal[
    "executive_overview",
    "product_catalog",
    "multi_branch_consolidated",
    "branch_profitability",
    "daily_revenue",
    "period_revenue",
    "product_performance",
    "store_performance",
    "variance_comparison",
    "current_inventory",
    "revenue_forecast_7d",
]
VALID_REPORT_TYPES: tuple[ReportType, ...] = (
    "executive_overview",
    "product_catalog",
    "multi_branch_consolidated",
    "branch_profitability",
    "daily_revenue",
    "period_revenue",
    "product_performance",
    "store_performance",
    "variance_comparison",
    "current_inventory",
    "revenue_forecast_7d",
)
ReportExportFormat = Literal["xlsx", "csv"]
ReportPeriodGrain = Literal["week", "month"]
ReportMarginBandFilter = Literal[
    "ALL",
    "LOSS",
    "LOW_MARGIN",
    "HEALTHY_MARGIN",
    "HIGH_MARGIN",
    "MISSING_COST",
]
ReportStockLevelFilter = Literal["ALL", "OUT_OF_STOCK", "LOW_STOCK", "IN_STOCK"]
ReportProductStatusFilter = Literal["ALL", "ACTIVE", "INACTIVE"]
ReportInventoryStatusCode = Literal[
    "OUT_OF_STOCK",
    "LOW_STOCK",
    "IN_STOCK",
    "THRESHOLD_NOT_SET",
]
ReportSourceLayer = Literal[
    "csv",
    "gold_parquet",
    "operational_db",
    "ml_artifact",
]
ReportDeliveryProviderStatus = Literal["READY", "DISABLED", "NOT_CONFIGURED"]
ReportDeliveryAttemptStatus = Literal[
    "NOT_REQUESTED",
    "PENDING",
    "BLOCKED_SERVICE_DISABLED",
    "BLOCKED_POLICY_DISABLED",
    "BLOCKED_RECIPIENT_NOT_AUTHORIZED",
    "FAILED_PROVIDER",
    "DELIVERED",
]


class ReportColumnMeta(BaseModel):
    """Column metadata used by Web and Mobile report renderers."""

    key: str
    label: str
    align: Literal["left", "right", "center"] = "left"


class ReportFilterState(BaseModel):
    """Echoed active filters validated for the requested report type."""

    start_date: date | None = None
    end_date: date | None = None
    category: str | None = None
    channel: str | None = None
    product_id: str | None = None
    location_id: str | None = None
    location: str | None = None
    grain: ReportPeriodGrain | None = None
    compare_mode: MetricCompareMode = "none"
    stock_level: ReportStockLevelFilter = "ALL"
    status: ReportProductStatusFilter = "ALL"
    margin_band: ReportMarginBandFilter = "ALL"
    q: str | None = None
    sort_by: str | None = None
    sort_dir: Literal["asc", "desc"] = "desc"


class ReportAvailableFilters(BaseModel):
    """Valid filter bounds exposed for UI dropdowns/pickers."""

    date_range: DateRange | None = None
    categories: list[str] = Field(default_factory=list)
    channels: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=list)


class ReportSummaryMetrics(BaseModel):
    """Non-duplicated summary metrics computed over the full filtered result set."""

    total_rows: int = Field(ge=0)
    total_revenue: int | None = Field(default=None, ge=0)
    returned_revenue: int | None = Field(default=None, ge=0)
    net_revenue: int | None = None
    total_distinct_orders: int | None = Field(default=None, ge=0)
    total_units_sold: int | None = Field(default=None, ge=0)
    average_order_value: int | None = Field(default=None, ge=0)
    previous_revenue: int | None = Field(default=None, ge=0)
    delta_revenue_vnd: int | None = None
    pct_change: float | None = None
    total_cogs: int | None = Field(default=None, ge=0)
    total_gross_profit: int | None = None
    gross_margin_pct: float | None = None
    cost_coverage_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    reconciliation_delta_vnd: int | None = None
    cost_visibility: Literal["VISIBLE", "RESTRICTED"] | None = None
    coverage_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    mapped_revenue_vnd: int | None = Field(default=None, ge=0)
    unmapped_revenue_vnd: int | None = Field(default=None, ge=0)
    total_products: int | None = Field(default=None, ge=0)
    total_locations: int | None = Field(default=None, ge=0)
    total_location_rows: int | None = Field(default=None, ge=0)
    total_quantity_on_hand: int | None = Field(default=None, ge=0)
    out_of_stock_rows: int | None = Field(default=None, ge=0)
    low_stock_rows: int | None = Field(default=None, ge=0)
    missing_threshold_rows: int | None = Field(default=None, ge=0)
    snapshot_date_min: date | None = None
    snapshot_date_max: date | None = None
    forecast_horizon: int | None = Field(default=None, ge=1)
    forecast_start_date: date | None = None
    forecast_end_date: date | None = None
    total_forecast_revenue: int | None = Field(default=None, ge=0)
    interval_status: str | None = None
    confidence_level: float | None = None
    model_id: str | None = None


class ReportDailyRevenueRow(BaseModel):
    """Daily revenue report row without fabricated zero-fill days."""

    row_kind: Literal["daily_revenue"] = "daily_revenue"
    date: date
    revenue: int = Field(ge=0)
    returned_revenue: int | None = Field(default=None, ge=0)
    net_revenue: int | None = None
    distinct_orders: int = Field(ge=0)
    units_sold: int = Field(ge=0)


class ReportPeriodRevenueRow(BaseModel):
    """Weekly or monthly revenue bucket row with incomplete-period comparison guard."""

    row_kind: Literal["period_revenue"] = "period_revenue"
    period_label: str
    bucket_start: date
    bucket_end: date
    in_scope_days: int = Field(ge=0)
    expected_calendar_days: int = Field(ge=1)
    completeness_label: str
    revenue: int = Field(ge=0)
    distinct_orders: int = Field(ge=0)
    units_sold: int = Field(ge=0)
    average_order_value: int | None = Field(default=None, ge=0)
    comparison_revenue: int | None = Field(default=None, ge=0)
    delta_revenue_vnd: int | None = None
    pct_change: float | None = None
    comparison_status_label: str


class ReportProductPerformanceRow(BaseModel):
    """Per-product aggregated performance row over the filtered period."""

    row_kind: Literal["product_performance"] = "product_performance"
    rank: int = Field(ge=1)
    product_code: str | None = None
    product_id: str
    product_name: str
    category: str
    units_sold: int = Field(ge=0)
    revenue: int = Field(ge=0)
    returned_revenue: int | None = Field(default=None, ge=0)
    net_revenue: int | None = None
    distinct_orders: int = Field(ge=0)


class ReportStorePerformanceRow(BaseModel):
    """Per-store and unmapped-channel performance row reconciled 100% with scope total."""

    row_kind: Literal["store_performance"] = "store_performance"
    store_name: str
    store_code: str
    mapping_label: str
    revenue: int = Field(ge=0)
    share_pct: float = Field(ge=0.0, le=100.0)
    distinct_orders: int = Field(ge=0)
    units_sold: int = Field(ge=0)
    previous_revenue: int | None = Field(default=None, ge=0)
    delta_revenue_vnd: int | None = None
    pct_change: float | None = None


class ReportVarianceComparisonRow(BaseModel):
    """Arithmetic variance bridge step / driver row distinguishing accounting bridge from causality."""

    row_kind: Literal["variance_comparison"] = "variance_comparison"
    bridge_group: str
    item_label: str
    previous_revenue_vnd: int | None = None
    current_revenue_vnd: int | None = None
    delta_revenue_vnd: int
    pct_change: float | None = None
    share_of_change_pct: float | None = None
    interpretation_note: str


class ReportInventoryRow(BaseModel):
    """Latest per-location inventory snapshot row (never extrapolated historically)."""

    row_kind: Literal["current_inventory"] = "current_inventory"
    snapshot_date: date | None = None
    product_code: str | None = None
    product_id: str
    product_name: str
    category: str
    location: str
    unit: str | None = None
    quantity_on_hand: int = Field(ge=0)
    reorder_level: int | None = Field(default=None, ge=0)
    stock_status: ReportInventoryStatusCode
    stock_status_label: str
    product_status: Literal["ACTIVE", "INACTIVE"]


class ReportForecastRow(BaseModel):
    """Overall 7-day revenue forecast step row."""

    row_kind: Literal["revenue_forecast_7d"] = "revenue_forecast_7d"
    step: int = Field(ge=1)
    forecast_date: date
    predicted_revenue: int = Field(ge=0)
    lower_bound: int | None = Field(default=None, ge=0)
    upper_bound: int | None = Field(default=None, ge=0)
    confidence_level: float | None = Field(default=None, gt=0.0, lt=1.0)


class ReportMultiBranchRow(BaseModel):
    """Consolidated per-branch revenue, COGS, gross profit, margin, growth, and latest closing status."""

    row_kind: Literal["multi_branch_consolidated"] = "multi_branch_consolidated"
    rank: int = Field(ge=1)
    location_id: str
    location_code: str
    location_name: str
    location_type: str
    orders_count: int = Field(ge=0)
    units_sold: int = Field(ge=0)
    revenue: int = Field(ge=0)
    cogs: int | None = Field(default=None, ge=0)
    gross_profit: int | None = None
    gross_margin_pct: float | None = None
    cost_coverage_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    aov: int | None = Field(default=None, ge=0)
    revenue_share_pct: float = Field(ge=0.0, le=100.0)
    profit_share_pct: float | None = None
    previous_revenue: int | None = Field(default=None, ge=0)
    revenue_growth_pct: float | None = None
    profit_growth_pct: float | None = None
    latest_closing_status: str = "Chưa chốt sổ"
    latest_closing_date: date | None = None


class ReportBranchProfitabilityRow(BaseModel):
    """Per-product & branch selling price, reference/ledger cost, gross profit, and margin band."""

    row_kind: Literal["branch_profitability"] = "branch_profitability"
    rank: int = Field(ge=1)
    location_id: str
    location_name: str
    product_code: str | None = None
    product_id: str
    product_name: str
    category: str
    avg_cost_price: int | None = Field(default=None, ge=0)
    avg_selling_price: int | None = Field(default=None, ge=0)
    quantity_sold: int = Field(ge=0)
    revenue: int = Field(ge=0)
    cogs: int | None = Field(default=None, ge=0)
    gross_profit: int | None = None
    gross_margin_pct: float | None = None
    margin_band: Literal[
        "LOSS", "LOW_MARGIN", "HEALTHY_MARGIN", "HIGH_MARGIN", "MISSING_COST"
    ]
    cost_basis_source: str


class ReportProductCatalogRow(BaseModel):
    """Standardized product catalog row with business SP code, pricing, stock, and RBAC cost."""

    row_kind: Literal["product_catalog"] = "product_catalog"
    product_code: str
    product_id: str
    product_name: str
    group_name: str
    category: str
    unit: str | None = None
    pack_spec: str | None = None
    list_price_vnd: int | None = None
    current_price_vnd: int | None = None
    promo_label: str | None = None
    on_hand_quantity: int = Field(default=0, ge=0)
    reorder_point: int | None = Field(default=None, ge=0)
    cost_price_vnd: int | None = None
    unit_profit_vnd: int | None = None
    gross_margin_pct: float | None = None
    status: Literal["ACTIVE", "INACTIVE"]
    status_label_vi: str
    has_verified_image: bool = False


class ReportExecutiveOverviewRow(BaseModel):
    """Executive summary preview row accompanying the multi-sheet executive workbook."""

    row_kind: Literal["executive_overview"] = "executive_overview"
    section_vi: str
    metric_label_vi: str
    value_display: str
    comparison_display: str | None = None
    note_vi: str | None = None


ReportRowItem = Union[
    ReportExecutiveOverviewRow,
    ReportProductCatalogRow,
    ReportMultiBranchRow,
    ReportBranchProfitabilityRow,
    ReportDailyRevenueRow,
    ReportPeriodRevenueRow,
    ReportProductPerformanceRow,
    ReportStorePerformanceRow,
    ReportVarianceComparisonRow,
    ReportInventoryRow,
    ReportForecastRow,
]


class ReportPagination(BaseModel):
    """Pagination metadata for preview tables."""

    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)


class ReportPreviewResponse(BaseModel):
    """Structured preview response shared across Web and Mobile clients."""

    report_type: ReportType
    report_title: str
    currency: Literal["VND"] = "VND"
    data_classification: DataClassification
    is_demo: bool
    source_layer: ReportSourceLayer
    source_name: str
    metric_registry_version: str = "1.0.0"
    updated_at: datetime | None = None
    snapshot_token: str
    snapshot_label: str
    applied_filters: ReportFilterState
    available_filters: ReportAvailableFilters
    summary: ReportSummaryMetrics
    columns: list[ReportColumnMeta]
    rows: list[ReportRowItem]
    pagination: ReportPagination


class ReportTemplateVersionItem(BaseModel):
    """Immutable historical revision of a saved report template."""

    version_id: str
    version_number: int = Field(ge=1)
    report_type: ReportType
    default_format: ReportExportFormat
    filters: ReportFilterState
    change_note: str | None = None
    created_by_username: str | None = None
    created_at: datetime


class ReportTemplateItem(BaseModel):
    """Saved report template with current version and revision trail."""

    template_id: str
    source_namespace: str
    template_name: str
    description: str | None = None
    report_type: ReportType
    report_title: str
    default_format: ReportExportFormat
    filters: ReportFilterState
    location_id: str | None = None
    is_shared: bool
    is_owner: bool
    owner_username: str | None = None
    status: Literal["ACTIVE", "ARCHIVED"]
    current_version: int = Field(ge=1)
    versions: list[ReportTemplateVersionItem] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class CreateReportTemplateRequest(BaseModel):
    """Create a saved report template (v1)."""

    model_config = ConfigDict(extra="forbid")

    template_name: str = Field(min_length=2, max_length=140)
    description: str | None = Field(default=None, max_length=400)
    report_type: ReportType
    default_format: ReportExportFormat = "xlsx"
    filters: ReportFilterState = Field(default_factory=ReportFilterState)
    is_shared: bool = False
    change_note: str | None = Field(default=None, max_length=300)


class UpdateReportTemplateRequest(BaseModel):
    """Update a saved report template and record a new immutable version."""

    model_config = ConfigDict(extra="forbid")

    template_name: str | None = Field(default=None, min_length=2, max_length=140)
    description: str | None = Field(default=None, max_length=400)
    report_type: ReportType | None = None
    default_format: ReportExportFormat | None = None
    filters: ReportFilterState | None = None
    is_shared: bool | None = None
    status: Literal["ACTIVE", "ARCHIVED"] | None = None
    change_note: str | None = Field(default=None, max_length=300)


class ReportExportRunItem(BaseModel):
    """History item representing a completed or queued report export run."""

    export_id: str
    source_namespace: str
    template_id: str | None = None
    template_name: str | None = None
    template_version: int | None = None
    job_id: str | None = None
    report_type: ReportType
    report_title: str
    export_format: ReportExportFormat
    trigger_type: Literal["INTERACTIVE", "QUEUED_JOB", "SCHEDULED_JOB"]
    filters: ReportFilterState
    location_id: str | None = None
    source_layer: str | None = None
    data_classification: str | None = None
    metric_registry_version: str
    snapshot_token: str | None = None
    snapshot_label: str | None = None
    row_count: int | None = None
    file_size_bytes: int | None = None
    artifact_filename: str | None = None
    artifact_sha256: str | None = None
    has_download: bool
    status: Literal["QUEUED", "RUNNING", "SUCCEEDED", "FAILED"]
    error_code: str | None = None
    error_message: str | None = None
    delivery_status: ReportDeliveryAttemptStatus
    delivery_detail: str | None = None
    requested_recipients: list[str] = Field(default_factory=list)
    requested_by_username: str | None = None
    created_at: datetime
    completed_at: datetime | None = None


def _normalize_email_list(values: list[str]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in values:
        addr = (raw or "").strip().lower()
        if not addr:
            continue
        if "@" not in addr or "." not in addr.split("@", 1)[-1] or len(addr) > 160:
            raise ValueError(f"Địa chỉ thư điện tử không hợp lệ: {raw}")
        if any(ch.isspace() for ch in addr):
            raise ValueError(f"Địa chỉ thư điện tử không hợp lệ: {raw}")
        if addr not in seen:
            seen.add(addr)
            cleaned.append(addr)
    return cleaned


class EnqueueReportExportRequest(BaseModel):
    """Queue an asynchronous report generation job via PlatformJobWorker."""

    model_config = ConfigDict(extra="forbid")

    report_type: ReportType
    export_format: ReportExportFormat = "xlsx"
    template_id: str | None = Field(default=None, max_length=32)
    filters: ReportFilterState = Field(default_factory=ReportFilterState)
    recipients: list[str] = Field(default_factory=list, max_length=10)
    idempotency_key: str | None = Field(default=None, max_length=120)

    @field_validator("recipients")
    @classmethod
    def normalize_recipients(cls, values: list[str]) -> list[str]:
        return _normalize_email_list(values)


class ReportDeliveryPolicyPublic(BaseModel):
    """Readiness and authorization policy for report email delivery."""

    policy_id: str
    source_namespace: str
    provider_status: ReportDeliveryProviderStatus
    provider_message: str
    sender_address: str | None = None
    is_enabled: bool
    authorized_recipients: list[str] = Field(default_factory=list)
    require_non_empty_rows: bool
    notes: str | None = None
    updated_at: datetime


class UpdateReportDeliveryPolicyRequest(BaseModel):
    """Update email delivery policy and authorized recipient allowlist."""

    model_config = ConfigDict(extra="forbid")

    is_enabled: bool
    authorized_recipients: list[str] = Field(default_factory=list, max_length=30)
    require_non_empty_rows: bool = True
    notes: str | None = Field(default=None, max_length=400)

    @field_validator("authorized_recipients")
    @classmethod
    def normalize_emails(cls, values: list[str]) -> list[str]:
        return _normalize_email_list(values)


class TriggerReportDeliveryRequest(BaseModel):
    """Attempt email delivery of an existing report export run to authorized recipients."""

    model_config = ConfigDict(extra="forbid")

    recipients: list[str] = Field(min_length=1, max_length=10)

    @field_validator("recipients")
    @classmethod
    def normalize_recipients(cls, values: list[str]) -> list[str]:
        normalized = _normalize_email_list(values)
        if not normalized:
            raise ValueError("Cần nhập ít nhất một địa chỉ thư điện tử hợp lệ.")
        return normalized


class ReportDeliveryLogItem(BaseModel):
    """Immutable audit record of a report email delivery attempt."""

    delivery_id: str
    export_id: str
    recipient_email: str
    subject: str
    delivery_status: Literal[
        "BLOCKED_SERVICE_DISABLED",
        "BLOCKED_POLICY_DISABLED",
        "BLOCKED_RECIPIENT_NOT_AUTHORIZED",
        "FAILED_PROVIDER",
        "DELIVERED",
    ]
    status_reason: str
    requested_by_username: str | None = None
    attempted_at: datetime
    delivered_at: datetime | None = None


class ReportScheduleSummary(BaseModel):
    """Recurring REPORT_SNAPSHOT schedule item exposed in the reports governance workspace."""

    schedule_id: str
    name: str
    description: str | None = None
    job_type: Literal["SOURCE_SYNC", "REPORT_SNAPSHOT", "ML_FORECAST_RETRAIN"] = (
        "REPORT_SNAPSHOT"
    )
    target_ref: str | None = None
    target_label: str | None = None
    location_public_id: str | None = None
    location_name: str | None = None
    interval_minutes: int
    timezone: str
    is_enabled: bool
    max_retries: int
    retry_backoff_seconds: int
    next_run_at: datetime | None = None
    last_run_at: datetime | None = None
    last_success_at: datetime | None = None
    last_status: str
    last_duration_ms: int | None = None
    last_error_code: str | None = None
    last_error_message: str | None = None
    consecutive_failures: int
    created_by_username: str | None = None
    created_at: datetime
    updated_at: datetime


class ReportBrandProfilePublic(BaseModel):
    """Secret-free organization branding applied to analytical reports and print/export headers."""

    brand_display_name: str
    brand_tagline_vi: str | None = None
    primary_color_hex: str
    secondary_color_hex: str
    accent_color_hex: str
    logo_url: str | None = None
    report_header_footer_vi: str | None = None
    enforce_brand_on_reports: bool = True


class ReportsWorkspaceResponse(BaseModel):
    """Complete governance workspace for templates, export history, schedules, and email policy."""

    source_namespace: str
    templates: list[ReportTemplateItem] = Field(default_factory=list)
    export_runs: list[ReportExportRunItem] = Field(default_factory=list)
    schedules: list[ReportScheduleSummary] = Field(default_factory=list)
    delivery_policy: ReportDeliveryPolicyPublic
    delivery_logs: list[ReportDeliveryLogItem] = Field(default_factory=list)
    brand_profile: ReportBrandProfilePublic | None = None
