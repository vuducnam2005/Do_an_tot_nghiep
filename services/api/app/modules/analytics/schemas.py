from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.data_pipeline.schemas import (
    BronzeBatchMetadata,
    DataClassification,
    DataQualityReport,
    LineageRecord,
    RejectedRecord,
)


class HealthDependencyCheck(BaseModel):
    """Sanitized status for one runtime dependency check without secrets or internal paths."""

    component: str
    label_vi: str
    status: Literal["HEALTHY", "DEGRADED", "UNHEALTHY", "NOT_CONFIGURED"]
    latency_ms: float | None = None
    detail_vi: str


class HealthResponse(BaseModel):
    """Service health metadata without sensitive runtime details."""

    status: Literal["ok", "degraded"]
    service: str
    version: str
    environment: str
    data_mode: DataClassification
    auth_status: Literal["IMPLEMENTED"]
    timestamp: datetime
    readiness_status: Literal["READY", "DEGRADED", "NOT_READY"] = "DEGRADED"
    latency_ms: float | None = None
    checks: list[HealthDependencyCheck] = Field(default_factory=list)


class DateRange(BaseModel):
    """Inclusive date span covered by the loaded dataset."""

    start_date: date
    end_date: date


class TopProductItem(BaseModel):
    """Aggregated top-selling product row computed from sales line items."""

    rank: int = Field(ge=1)
    product_id: str
    product_name: str
    category: str
    units_sold: int = Field(ge=0)
    revenue: int = Field(ge=0, description="Total product revenue in VND")
    returned_revenue: int | None = Field(default=None, description="Hàng khách trả trong kỳ; trống khi chưa có số liệu")
    net_revenue: int | None = Field(default=None, description="Doanh thu gộp trừ hàng trả; có thể âm")
    total_cogs: int | None = None
    total_gross_profit: int | None = None
    gross_margin_pct: float | None = None
    cost_coverage_pct: float | None = None


class DashboardSummaryResponse(BaseModel):
    """Summary KPI and top products computed dynamically from sales data or Gold Parquet."""

    data_mode: DataClassification = "DEMO_SYNTHETIC_DATA"
    is_demo: bool = True
    source_label: str = "Dữ liệu giả lập"
    source_name: str = "data/demo_sales.csv"
    source_layer: Literal["csv", "gold_parquet"] = "csv"
    updated_at: datetime | None = None
    currency: Literal["VND"] = "VND"
    date_range: DateRange | None = None
    total_revenue: int = Field(ge=0, description="Sum of quantity * unit_price in VND")
    returned_revenue: int | None = Field(default=None, description="Hàng khách trả trong kỳ; trống khi chưa có số liệu")
    net_revenue: int | None = Field(default=None, description="Doanh thu gộp trừ hàng trả; có thể âm")
    total_orders: int = Field(ge=0, description="Count of unique order_id values")
    total_units_sold: int = Field(ge=0, description="Sum of quantity across all line items")
    total_records: int = Field(ge=0, description="Number of valid line-item records")
    top_products: list[TopProductItem]


class RevenueTrendPoint(BaseModel):
    """Daily aggregated sales metrics."""

    date: date
    revenue: int = Field(ge=0, description="Daily revenue in VND")
    returned_revenue: int | None = Field(default=None, description="Hàng khách trả trong kỳ; trống khi chưa có số liệu")
    net_revenue: int | None = Field(default=None, description="Doanh thu gộp trừ hàng trả; có thể âm")
    orders_count: int = Field(ge=0)
    units_sold: int = Field(ge=0)
    total_cogs: int | None = None
    total_gross_profit: int | None = None
    cost_coverage_pct: float | None = None


class RevenueTrendResponse(BaseModel):
    """Chronological daily revenue series for chart visualization."""

    data_mode: DataClassification = "DEMO_SYNTHETIC_DATA"
    is_demo: bool = True
    source_label: str = "Dữ liệu giả lập"
    source_name: str = "data/demo_sales.csv"
    source_layer: Literal["csv", "gold_parquet"] = "csv"
    updated_at: datetime | None = None
    currency: Literal["VND"] = "VND"
    date_range: DateRange | None = None
    points: list[RevenueTrendPoint]


class CategoryBreakdownItem(BaseModel):
    """Aggregated revenue and volume breakdown by product category."""

    category: str
    revenue: int = Field(ge=0)
    returned_revenue: int | None = Field(default=None, description="Hàng khách trả trong kỳ; trống khi chưa có số liệu")
    net_revenue: int | None = Field(default=None, description="Doanh thu gộp trừ hàng trả; có thể âm")
    units_sold: int = Field(ge=0)
    orders_count: int = Field(ge=0)
    product_count: int = Field(ge=0)
    share_percent: float = Field(ge=0.0, le=100.0)
    total_cogs: int | None = None
    total_gross_profit: int | None = None
    gross_margin_pct: float | None = None
    cost_coverage_pct: float | None = None


class ChannelBreakdownItem(BaseModel):
    """Aggregated revenue and volume breakdown by sales channel."""

    channel: str
    revenue: int = Field(ge=0)
    returned_revenue: int | None = Field(default=None, description="Hàng khách trả trong kỳ; trống khi chưa có số liệu")
    net_revenue: int | None = Field(default=None, description="Doanh thu gộp trừ hàng trả; có thể âm")
    units_sold: int = Field(ge=0)
    orders_count: int = Field(ge=0)
    share_percent: float = Field(ge=0.0, le=100.0)


class AnalyticsFilterState(BaseModel):
    """Echoed query filters applied to AI and legacy analytics payloads."""

    start_date: date | None = None
    end_date: date | None = None
    category: str | None = None


class BusinessAnalyticsFilterState(AnalyticsFilterState):
    """Echoed query filters applied to business analytics query."""

    product_id: str | None = None
    channel: str | None = None
    location_id: str | None = None


class BusinessAnalyticsResponse(BaseModel):
    """Filtered business analytics payload for Business Analytics MVP view."""

    data_mode: DataClassification = "DEMO_SYNTHETIC_DATA"
    source_fingerprint: str | None = None
    is_demo: bool = True
    source_label: str = "Dữ liệu giả lập"
    source_name: str = "data/demo_sales.csv"
    source_layer: Literal["csv", "gold_parquet"] = "csv"
    updated_at: datetime | None = None
    currency: str = "VND"
    available_date_range: DateRange | None = None
    available_categories: list[str]
    available_channels: list[str] = Field(default_factory=list)
    applied_filters: BusinessAnalyticsFilterState
    total_revenue: int = Field(ge=0)
    returned_revenue: int | None = Field(default=None, description="Hàng khách trả trong kỳ; trống khi chưa có số liệu")
    net_revenue: int | None = Field(default=None, description="Doanh thu gộp trừ hàng trả; có thể âm")
    total_orders: int = Field(ge=0)
    total_units_sold: int = Field(ge=0)
    total_records: int = Field(ge=0)
    average_order_value: int = Field(ge=0)
    total_cogs: int | None = None
    total_gross_profit: int | None = None
    cogs_after_returns: int | None = None
    gross_profit_after_returns: int | None = None
    gross_margin_pct: float | None = None
    cost_coverage_pct: float | None = None
    daily_trend: list[RevenueTrendPoint]
    category_breakdown: list[CategoryBreakdownItem]
    channel_breakdown: list[ChannelBreakdownItem] = Field(default_factory=list)
    product_breakdown: list[TopProductItem]

    @field_validator("applied_filters", mode="before")
    @classmethod
    def _coerce_legacy_applied_filters(cls, value: object) -> object:
        if isinstance(value, AnalyticsFilterState) and not isinstance(
            value, BusinessAnalyticsFilterState
        ):
            return BusinessAnalyticsFilterState(
                start_date=value.start_date,
                end_date=value.end_date,
                category=value.category,
            )
        return value


OperationalDbStatus = Literal[
    "READY",
    "NOT_CONFIGURED",
    "SCHEMA_NOT_READY",
    "UNAVAILABLE",
]


class LakehouseStatusResponse(BaseModel):
    """Read-only status of the Lightweight Medallion Lakehouse and quality reports."""

    lakehouse_mode: Literal["LIGHTWEIGHT_MEDALLION"] = "LIGHTWEIGHT_MEDALLION"
    storage_engine: str = "DuckDB + Apache Parquet"
    operational_db_status: OperationalDbStatus = "NOT_CONFIGURED"
    gold_ready: bool
    bronze_batch_count: int = Field(default=0, ge=0)
    bronze_batches: list[BronzeBatchMetadata] = Field(default_factory=list)
    published_manifest: LineageRecord | None = None
    latest_quality_report: DataQualityReport | None = None
    rejected_records_preview: list[RejectedRecord] = Field(default_factory=list)
