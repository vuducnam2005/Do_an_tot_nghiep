from __future__ import annotations

import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.data_pipeline.schemas import DataClassification
from app.modules.analytics.schemas import DateRange

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

MetricId = Literal[
    "gross_revenue",
    "distinct_orders",
    "units_sold",
    "average_order_value",
    "total_cogs",
    "gross_profit",
    "gross_margin_pct",
    "cost_coverage_pct",
    "returned_revenue",
    "net_revenue",
    "cogs_after_returns",
    "gross_profit_after_returns",
]
MetricGrain = Literal["day", "week", "month", "year"]
MetricCompareMode = Literal["none", "previous_period", "same_period_last_year"]
MetricNullPolicy = Literal[
    "ZERO_WHEN_EMPTY",
    "NULL_WHEN_ZERO_DENOMINATOR",
    "NULL_WHEN_COST_UNAVAILABLE",
    "NULL_WHEN_RETURNS_UNAVAILABLE",
]
MetricNullReason = Literal["ZERO_DENOMINATOR", "COST_UNAVAILABLE", "RETURNS_UNAVAILABLE"]
ComparisonStatus = Literal[
    "READY",
    "PARTIAL_COVERAGE",
    "INSUFFICIENT_HISTORY",
    "NO_DATA_IN_COMPARISON_PERIOD",
    "ZERO_DENOMINATOR",
]
PctChangeStatus = Literal["COMPUTED", "ZERO_DENOMINATOR", "UNAVAILABLE"]

ALL_METRIC_IDS: tuple[MetricId, ...] = (
    "gross_revenue",
    "distinct_orders",
    "units_sold",
    "average_order_value",
)
PROFIT_METRIC_IDS: tuple[MetricId, ...] = (
    "total_cogs",
    "gross_profit",
    "gross_margin_pct",
    "cost_coverage_pct",
)
AFTER_RETURNS_METRIC_IDS: tuple[MetricId, ...] = (
    "returned_revenue",
    "net_revenue",
    "cogs_after_returns",
    "gross_profit_after_returns",
)
ALL_EXTENDED_METRIC_IDS: tuple[MetricId, ...] = ALL_METRIC_IDS + PROFIT_METRIC_IDS + AFTER_RETURNS_METRIC_IDS


def _normalize_filter_text(raw: str | None, max_len: int, field_label: str) -> str | None:
    if raw is None:
        return None
    cleaned = _CONTROL_CHARS_RE.sub("", raw).strip()
    if not cleaned:
        return None
    if len(cleaned) > max_len:
        raise ValueError(f"{field_label} không được vượt quá {max_len} ký tự.")
    return cleaned


class MetricDefinition(BaseModel):
    """Static declarative definition for one business metric in the semantic registry."""

    metric_id: MetricId
    version: str
    display_name: str
    description: str
    formula_summary: str
    unit: str
    currency: str | None = None
    supported_grains: list[MetricGrain]
    supported_dimensions: list[str]
    null_policy: MetricNullPolicy
    missing_day_policy: str
    scope_note: str
    owner: str
    effective_date: date
    required_permission: str


class MetricDefinitionsResponse(BaseModel):
    """Catalog of governed metrics and currently available query dimensions."""

    registry_version: str
    data_mode: DataClassification
    source_layer: Literal["csv", "gold_parquet"]
    snapshot_id: str | None = None
    currency_default: Literal["VND"] = "VND"
    available_date_range: DateRange | None = None
    available_categories: list[str] = Field(default_factory=list)
    available_channels: list[str] = Field(default_factory=list)
    definitions: list[MetricDefinition]


class MetricQueryFilters(BaseModel):
    """Typed allowlisted dimension and date filters for metric queries."""

    model_config = ConfigDict(extra="forbid")

    start_date: date | None = None
    end_date: date | None = None
    category: str | None = None
    product_id: str | None = None
    channel: str | None = None
    location_id: str | None = Field(default=None, max_length=32)

    @field_validator("category")
    @classmethod
    def normalize_category(cls, value: str | None) -> str | None:
        return _normalize_filter_text(value, 120, "Tên danh mục")

    @field_validator("product_id")
    @classmethod
    def normalize_product_id(cls, value: str | None) -> str | None:
        return _normalize_filter_text(value, 120, "Mã sản phẩm")

    @field_validator("channel")
    @classmethod
    def normalize_channel(cls, value: str | None) -> str | None:
        return _normalize_filter_text(value, 120, "Kênh bán hàng")

    @model_validator(mode="after")
    def validate_dates(self) -> MetricQueryFilters:
        if (
            self.start_date is not None
            and self.end_date is not None
            and self.start_date > self.end_date
        ):
            raise ValueError("Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc.")
        return self


class MetricQueryRequest(BaseModel):
    """Typed semantic metric query request rejecting arbitrary expressions or unknown fields."""

    model_config = ConfigDict(extra="forbid")

    metric_ids: list[MetricId] = Field(default_factory=lambda: list(ALL_METRIC_IDS))
    grain: MetricGrain = "day"
    filters: MetricQueryFilters = Field(default_factory=MetricQueryFilters)
    compare_mode: MetricCompareMode = "none"
    fill_missing_days: bool = False

    @field_validator("metric_ids")
    @classmethod
    def validate_metric_ids(cls, value: list[MetricId]) -> list[MetricId]:
        if not value:
            raise ValueError("Vui lòng chọn ít nhất một chỉ số cần truy vấn.")
        deduped: list[MetricId] = []
        seen: set[MetricId] = set()
        for item in value:
            if item not in seen:
                seen.add(item)
                deduped.append(item)
        return deduped


class MetricComparisonResult(BaseModel):
    """Comparison outcome for a metric against previous or prior-year period."""

    compare_mode: MetricCompareMode
    comparison_period: DateRange | None = None
    comparison_status: ComparisonStatus
    previous_value: int | float | None = None
    delta: int | float | None = None
    pct_change: float | None = None
    pct_change_status: PctChangeStatus
    expected_days: int = Field(ge=0)
    observed_days: int = Field(ge=0)
    coverage_ratio: float = Field(ge=0.0, le=1.0)


class MetricValueSummary(BaseModel):
    """Resolved aggregate value and optional period comparison for one metric."""

    metric_id: MetricId
    metric_version: str
    display_name: str
    unit: str
    currency: str | None = None
    value: int | float | None = None
    null_reason: MetricNullReason | None = None
    comparison: MetricComparisonResult | None = None


class MetricReference(BaseModel):
    """Canonical grounded metric citation attached to AI and semantic payloads."""

    ref_id: str
    metric_id: MetricId
    metric_version: str
    display_name: str
    value: int | float | None = None
    unit: str
    currency: str | None = None
    period_start: date | None = None
    period_end: date | None = None
    scope: str


class MetricSeriesPoint(BaseModel):
    """Time-bucketed metric series point using distinct order semantics per bucket."""

    bucket_start: date
    bucket_end: date
    label: str
    values: dict[MetricId, int | float | None]
    is_missing_day: bool = False


class MetricQueryResponse(BaseModel):
    """Consistent snapshot-pinned response for Semantic Metric Query API."""

    registry_version: str
    data_mode: DataClassification
    is_demo: bool
    source_label: str
    source_name: str
    source_layer: Literal["csv", "gold_parquet"]
    snapshot_id: str | None = None
    source_fingerprint: str | None = None
    updated_at: datetime | None = None
    currency: str = "VND"
    grain: MetricGrain
    compare_mode: MetricCompareMode
    applied_filters: MetricQueryFilters
    resolved_period: DateRange | None = None
    expected_days: int = Field(ge=0)
    observed_days: int = Field(ge=0)
    missing_days_count: int = Field(ge=0)
    total_records: int = Field(ge=0)
    metrics: dict[MetricId, MetricValueSummary]
    metric_references: list[MetricReference]
    series: list[MetricSeriesPoint]
    comparison_series: list[MetricSeriesPoint] = Field(default_factory=list)
