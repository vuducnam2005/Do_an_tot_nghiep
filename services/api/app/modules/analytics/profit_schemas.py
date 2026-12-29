"""What one period earned, after customer returns: the shape every screen, report and workbook reads."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.analytics.schemas import DateRange
from app.modules.metrics.schemas import MetricCompareMode
from app.data_pipeline.schemas import DataClassification

ProfitGrain = Literal["day", "week", "month"]


class ProfitFigures(BaseModel):
    """`revenue` is what was sold; every profit figure is taken after returned goods."""

    model_config = ConfigDict(extra="forbid")

    revenue: int = 0
    # None when the published sales data does not hold returns yet
    returned_revenue: int | None = None
    net_revenue: int = 0
    orders_count: int = Field(default=0, ge=0)
    units_sold: int = Field(default=0, ge=0)
    aov: int | None = None
    return_rate_pct: float | None = None
    # The four below stay empty without finance:view_cost, and when no cost is known
    cogs: int | None = None
    gross_profit: int | None = None
    gross_margin_pct: float | None = None
    cost_coverage_pct: float | None = None


class ProfitChange(BaseModel):
    """Against the previous window of the same length."""

    model_config = ConfigDict(extra="forbid")

    revenue: int = 0
    net_revenue: int = 0
    orders_count: int = 0
    gross_profit: int | None = None
    gross_margin_pct: float | None = None
    net_revenue_growth_pct: float | None = None
    orders_growth_pct: float | None = None
    gross_profit_growth_pct: float | None = None
    margin_change_points: float | None = None


class ProfitPoint(ProfitFigures):
    start_date: date
    end_date: date
    previous_net_revenue: int | None = None


class IntradayHourPoint(ProfitFigures):
    """One hour bucket (00:00..23:00 Asia/Ho_Chi_Minh) of today's live revenue ledger."""

    hour: int = Field(ge=0, le=23)
    label: str
    previous_net_revenue: int | None = None


class LatestSalePulse(BaseModel):
    """Latest recorded sale or customer return today within the caller's RBAC scope."""

    model_config = ConfigDict(extra="forbid")

    event_id: str
    event_kind: Literal["SALE", "RETURN"] = "SALE"
    order_code: str
    amount_delta_vnd: int
    location_id: str | None = None
    location_name: str
    channel: str
    channel_label_vi: str
    occurred_at: datetime
    occurred_time_vi: str


class ProfitBranch(ProfitFigures):
    # Empty for sales that name no store
    location_id: str | None = None
    location_code: str
    location_name: str
    revenue_share_pct: float = 0.0
    profit_share_pct: float | None = None
    previous: ProfitChange | None = None


class ProfitCategory(ProfitFigures):
    category: str
    product_count: int = 0
    revenue_share_pct: float = 0.0
    profit_share_pct: float | None = None


class ProfitProduct(ProfitFigures):
    product_id: str
    product_public_id: str | None = None
    product_code: str | None = None
    product_name: str
    category: str
    image_url: str | None = None
    revenue_share_pct: float = 0.0
    growth_pct: float | None = None


class ProfitPlace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_code: str
    location_name: str


class ProfitOverviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    data_classification: DataClassification
    is_demo: bool
    snapshot_id: str | None = None
    updated_at: datetime | None = None
    currency: str = "VND"
    can_view_cost: bool
    can_view_all_stores: bool
    selected: ProfitPlace | None = None
    stores: list[ProfitPlace] = Field(default_factory=list)
    categories_available: list[str] = Field(default_factory=list)
    available_range: DateRange | None = None
    period: DateRange | None = None
    comparison_period: DateRange | None = None
    # False when the earlier window is only partly inside the recorded history
    comparison_is_complete: bool = False
    compare_mode: MetricCompareMode = "previous_period"
    grain: ProfitGrain = "day"
    totals: ProfitFigures
    previous: ProfitChange | None = None
    points: list[ProfitPoint] = Field(default_factory=list)
    branches: list[ProfitBranch] = Field(default_factory=list)
    categories: list[ProfitCategory] = Field(default_factory=list)
    product_count: int = 0
    best_sellers: list[ProfitProduct] = Field(default_factory=list)
    top_profit: list[ProfitProduct] = Field(default_factory=list)
    # Sold at a loss, or repeatedly sold with less than the margin the decision board asks for
    needs_attention: list[ProfitProduct] = Field(default_factory=list)
    needs_attention_count: int = 0
    # Optional fields populated in real-time "Hôm nay" mode (backward compatible)
    is_live_today: bool = False
    intraday_hourly_points: list[IntradayHourPoint] = Field(default_factory=list)
    latest_sale_event: LatestSalePulse | None = None
    live_cursor: str | None = None
