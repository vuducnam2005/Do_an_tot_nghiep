"""Request and response schemas for V5-P4 embedded report trend AI analysis."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.ai.conversational_schemas import (
    AssistantCitationItem,
    AssistantVerificationStatus,
)
from app.ai.schemas import normalize_question_text
from app.modules.analytics.reports_schemas import (
    ReportMarginBandFilter,
    ReportPeriodGrain,
    ReportProductStatusFilter,
    ReportStockLevelFilter,
    ReportType,
)
from app.modules.metrics.schemas import MetricCompareMode

ReportTrendAnalysisMode = Literal[
    "trend_overview",
    "branch_comparison",
    "margin_drivers",
    "executive_pdf_brief",
    "custom",
]

ReportTrendAiStatus = Literal[
    "OK",
    "NO_DATA",
    "ABSTAINED",
    "PROVIDER_UNAVAILABLE",
]


class ReportTrendAiRequest(BaseModel):
    """Strict request contract for embedded AI trend analysis inside /reports."""

    model_config = ConfigDict(extra="forbid")

    report_type: ReportType
    start_date: date | None = None
    end_date: date | None = None
    location_id: str | None = Field(default=None, max_length=36)
    category: str | None = Field(default=None, max_length=120)
    channel: str | None = Field(default=None, max_length=120)
    product_id: str | None = Field(default=None, max_length=120)
    location: str | None = Field(default=None, max_length=120)
    grain: ReportPeriodGrain | None = None
    compare_mode: MetricCompareMode = "none"
    stock_level: ReportStockLevelFilter = "ALL"
    status: ReportProductStatusFilter = "ALL"
    margin_band: ReportMarginBandFilter = "ALL"
    q: str | None = Field(default=None, max_length=100)
    analysis_mode: ReportTrendAnalysisMode = "trend_overview"
    custom_question: str | None = Field(default=None, max_length=400)

    @field_validator("custom_question")
    @classmethod
    def _clean_custom_question(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = normalize_question_text(value)
        if not cleaned:
            return None
        if len(cleaned) > 400:
            raise ValueError("Câu hỏi tùy chỉnh không được vượt quá 400 ký tự.")
        return cleaned

    @model_validator(mode="after")
    def _validate_request(self) -> ReportTrendAiRequest:
        if (
            self.start_date is not None
            and self.end_date is not None
            and self.start_date > self.end_date
        ):
            raise ValueError("Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc.")
        if self.analysis_mode == "custom":
            if not self.custom_question or len(self.custom_question) < 3:
                raise ValueError(
                    "Vui lòng nhập câu hỏi phân tích từ 3 đến 400 ký tự cho chế độ hỏi tùy chỉnh."
                )
        return self


class ReportTrendAiResponse(BaseModel):
    """Structured, citation-backed, verifier-checked AI trend analysis for reports."""

    status: ReportTrendAiStatus
    analysis_surface: Literal["REPORT_TREND_AI"] = "REPORT_TREND_AI"
    analysis_mode: ReportTrendAnalysisMode
    report_type: ReportType
    report_title: str
    scope_label_vi: str
    headline_vi: str
    key_trends: list[str] = Field(default_factory=list)
    branch_highlights: list[str] = Field(default_factory=list)
    margin_and_risk_notes: list[str] = Field(default_factory=list)
    recommended_actions: list[str] = Field(default_factory=list)
    verification_status: AssistantVerificationStatus
    verification_summary_vi: str
    citations: list[AssistantCitationItem] = Field(default_factory=list)
    disclaimer: str
    snapshot_id: str
    snapshot_token: str
    cached: bool = False
    generated_at: datetime
