from __future__ import annotations

import re
from datetime import date, datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.data_pipeline.schemas import DataClassification
from app.modules.analytics.reports_schemas import (
    ReportPeriodGrain,
    ReportProductStatusFilter,
    ReportSourceLayer,
    ReportStockLevelFilter,
    ReportSummaryMetrics,
    ReportType,
)
from app.modules.analytics.schemas import AnalyticsFilterState
from app.modules.metrics.schemas import MetricCompareMode, MetricReference

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

AiProviderStatusCode = Literal[
    "NOT_CONFIGURED",
    "SDK_MISSING",
    "DISABLED",
    "READY_WITH_API_KEY",
]


def normalize_question_text(raw_question: str) -> str:
    """Strip control characters and normalize whitespace without trusting user instructions."""
    without_ctrl = _CONTROL_CHARS_RE.sub("", raw_question)
    return re.sub(r"\s+", " ", without_ctrl).strip()


class AiProviderStatus(BaseModel):
    """Safe, secret-free readiness status for the configured AI provider."""

    provider: str
    configured: bool
    sdk_installed: bool
    model_configured: bool
    generation_enabled: bool = False
    can_generate: bool = False
    status: AiProviderStatusCode
    capabilities_enabled_in_phase: Literal["GROUNDED_ANALYTICS_INSIGHTS"] = (
        "GROUNDED_ANALYTICS_INSIGHTS"
    )
    message: str


class AiContextProductItem(BaseModel):
    """Bounded product KPI summary sent as grounded context to AI."""

    rank: int
    product_id: str
    product_name: str
    category: str
    units_sold: int
    revenue: int


class AiContextCategoryItem(BaseModel):
    """Bounded category KPI summary sent as grounded context to AI."""

    category: str
    revenue: int
    share_percent: float


class AiContextInventoryAlertItem(BaseModel):
    """Bounded inventory/sales alert summary for one product (no raw orders or PII)."""

    product_id: str
    product_name: str
    category: str
    alert_type: str
    on_hand_quantity: int | None
    reorder_point: int | None
    units_sold_in_window: int
    revenue_in_window: int
    estimated_days_of_cover: float | None = None


class AiDecisionForecastSummary(BaseModel):
    """Bounded forecast summary exposed to AI only when source fingerprint matches."""

    status: str
    scope: Literal["overall_revenue"] = "overall_revenue"
    forecast_horizon: int | None = None
    forecast_start_date: date | None = None
    forecast_end_date: date | None = None
    total_forecast_revenue: int | None = None
    currency: str | None = None


class AiDecisionContextSummary(BaseModel):
    """Bounded inventory and forecast decision summary (never includes raw transactions)."""

    window_days: int
    inventory_status: str
    total_active_products: int
    total_on_hand_units: int | None
    out_of_stock_count: int
    low_stock_count: int
    missing_data_count: int
    top_attention_products: list[AiContextInventoryAlertItem] = Field(default_factory=list)
    forecast_summary: AiDecisionForecastSummary | None = None


class AiReportContextSummary(BaseModel):
    """Bounded summary of one active business report (max 7 sample rows, zero raw PII/orders)."""

    report_type: ReportType
    report_title: str
    snapshot_label: str
    summary: ReportSummaryMetrics
    sample_rows: list[dict[str, str | int | float | None]] = Field(default_factory=list)


class AiContextSummary(BaseModel):
    """PII-free, pre-aggregated analytics context built deterministically in Python/SQL."""

    data_classification: DataClassification
    is_demo: bool
    source_label: str = "Dữ liệu giả lập"
    source_layer: ReportSourceLayer = "csv"
    currency: str
    period_start: date | None
    period_end: date | None
    applied_filters: AnalyticsFilterState = Field(default_factory=AnalyticsFilterState)
    context_built_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    total_revenue: int = Field(description="Doanh thu gộp, chưa trừ hàng trả")
    returned_revenue: int | None = None
    net_revenue: int | None = None
    total_orders: int
    total_units_sold: int
    total_records: int = 0
    average_order_value: int
    daily_points_count: int
    top_products: list[AiContextProductItem]
    top_categories: list[AiContextCategoryItem]
    metric_registry_version: str = "1.0.0"
    metric_references: list[MetricReference] = Field(default_factory=list)
    decision_summary: AiDecisionContextSummary | None = None
    forecast_summary: AiDecisionForecastSummary | None = None
    report_summary: AiReportContextSummary | None = None


class AiInsightRequest(BaseModel):
    """User analytics question and filter scope strictly rejecting unknown fields."""

    model_config = ConfigDict(extra="forbid")

    question: str
    start_date: date | None = None
    end_date: date | None = None
    category: str | None = None
    location_id: str | None = Field(default=None, max_length=36)
    context_scope: Literal["analytics", "decisions", "reports"] = "analytics"
    window_days: Literal[7, 14, 30] | None = None
    report_type: ReportType | None = None
    report_channel: str | None = Field(default=None, max_length=120)
    report_product_id: str | None = Field(default=None, max_length=120)
    report_location_id: str | None = Field(default=None, max_length=32)
    report_location: str | None = None
    report_grain: ReportPeriodGrain | None = None
    report_compare_mode: MetricCompareMode | None = None
    report_stock_level: ReportStockLevelFilter | None = None
    report_status: ReportProductStatusFilter | None = None
    report_q: str | None = None

    @field_validator("question")
    @classmethod
    def validate_and_normalize_question(cls, value: str) -> str:
        normalized = normalize_question_text(value)
        if len(normalized) < 3 or len(normalized) > 500:
            raise ValueError(
                "Câu hỏi phân tích phải có độ dài từ 3 đến 500 ký tự sau chuẩn hóa."
            )
        return normalized

    @field_validator("category")
    @classmethod
    def validate_and_normalize_category(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = _CONTROL_CHARS_RE.sub("", value).strip()
        if not cleaned:
            return None
        if len(cleaned) > 120:
            raise ValueError("Tên danh mục lọc không được vượt quá 120 ký tự.")
        return cleaned

    @model_validator(mode="after")
    def validate_date_order(self) -> AiInsightRequest:
        if (
            self.start_date is not None
            and self.end_date is not None
            and self.start_date > self.end_date
        ):
            raise ValueError("Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc.")
        if self.context_scope == "reports" and self.report_type is None:
            raise ValueError("Vui lòng chọn loại báo cáo để trợ lý AI diễn giải.")
        if self.context_scope != "reports" and (
            self.report_type is not None
            or self.report_channel is not None
            or self.report_product_id is not None
            or self.report_location_id is not None
            or self.report_location is not None
            or self.report_grain is not None
            or self.report_compare_mode is not None
            or self.report_stock_level is not None
            or self.report_status is not None
            or self.report_q is not None
        ):
            raise ValueError("Tham số lọc báo cáo chỉ áp dụng cho phạm vi báo cáo.")
        return self


class AiInsightResponse(BaseModel):
    """Grounded AI insight payload explicitly marked as AI-generated and unverified."""

    provider: str
    model: str
    is_ai_generated: Literal[True] = True
    answer_verification_status: Literal["UNVERIFIED_LLM_OUTPUT"] = (
        "UNVERIFIED_LLM_OUTPUT"
    )
    data_classification: DataClassification
    disclaimer: str
    answer_text: str
    grounded_metrics: AiContextSummary
