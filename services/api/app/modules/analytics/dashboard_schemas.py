from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.data_pipeline.schemas import DataClassification
from app.modules.analytics.schemas import DateRange
from app.modules.auth.schemas import UserRole, VALID_USER_ROLES
from app.modules.metrics.schemas import MetricCompareMode, MetricGrain

DashboardWidgetId = Literal[
    "kpi_summary_strip",
    "revenue_trend_chart",
    "top_products_table",
    "branch_performance",
    "target_progress",
    "variance_drivers",
    "category_breakdown",
    "priority_recommendations",
    "anomaly_summary",
    "forecast_summary",
    "data_quality_summary",
    "source_sync_status",
    "inventory_operations",
    "customer_analytics",
    "marketing_campaigns",
    "product_recommendations",
    "assistant_workspace",
]

VALID_DASHBOARD_WIDGET_IDS: tuple[DashboardWidgetId, ...] = (
    "kpi_summary_strip",
    "revenue_trend_chart",
    "top_products_table",
    "branch_performance",
    "target_progress",
    "variance_drivers",
    "category_breakdown",
    "priority_recommendations",
    "anomaly_summary",
    "forecast_summary",
    "data_quality_summary",
    "source_sync_status",
    "inventory_operations",
    "customer_analytics",
    "marketing_campaigns",
    "product_recommendations",
    "assistant_workspace",
)

DashboardWidgetSize = Literal["third", "narrow", "half", "wide", "full"]
VALID_DASHBOARD_WIDGET_SIZES: tuple[DashboardWidgetSize, ...] = (
    "third",
    "narrow",
    "half",
    "wide",
    "full",
)

WIDGET_SIZE_COL_SPANS: dict[DashboardWidgetSize, int] = {
    "third": 4,
    "narrow": 5,
    "half": 6,
    "wide": 7,
    "full": 12,
}

DashboardShareMode = Literal["PRIVATE", "ROLES", "USERS"]
DashboardPresetCode = Literal[
    "preset_executive_default",
    "preset_store_operations",
    "preset_analyst_deep",
    "preset_viewer_compact",
]

VALID_DASHBOARD_PRESET_CODES: tuple[DashboardPresetCode, ...] = (
    "preset_executive_default",
    "preset_store_operations",
    "preset_analyst_deep",
    "preset_viewer_compact",
)


def _strip_ctrl(val: str) -> str:
    return "".join(ch for ch in val if ch in ("\t", "\n") or ord(ch) >= 32).strip()


class DashboardWidgetCatalogItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    widget_id: DashboardWidgetId
    title: str
    description: str
    category_label: str
    default_size: DashboardWidgetSize
    allowed_sizes: list[DashboardWidgetSize]
    col_span_by_size: dict[DashboardWidgetSize, int]


class DashboardWidgetPlacement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    widget_id: DashboardWidgetId
    visible: bool = True
    size: DashboardWidgetSize


class DashboardSavedFilterState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_date: date | None = None
    end_date: date | None = None
    category: str | None = Field(default=None, max_length=120)
    product_id: str | None = Field(default=None, max_length=120)
    channel: str | None = Field(default=None, max_length=120)
    location_id: str | None = Field(default=None, max_length=36)
    grain: MetricGrain = "day"
    compare_mode: MetricCompareMode = "none"

    @field_validator("category", "product_id", "channel", "location_id")
    @classmethod
    def _clean_optional_str(cls, val: str | None) -> str | None:
        if val is None:
            return None
        cleaned = _strip_ctrl(val)
        return cleaned if cleaned else None

    @model_validator(mode="after")
    def _check_dates(self) -> DashboardSavedFilterState:
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc.")
        return self


class DashboardRolePresetItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preset_code: DashboardPresetCode
    preset_name: str
    description: str
    recommended_roles: list[UserRole]
    widgets: list[DashboardWidgetPlacement]
    default_filters: DashboardSavedFilterState


class DashboardShareRecipientOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: int
    username: str
    display_name: str
    role: UserRole


class DashboardLayoutVersionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: str
    version_number: int
    widgets: list[DashboardWidgetPlacement]
    filters: DashboardSavedFilterState
    change_note: str | None = None
    created_by_username: str | None = None
    created_at: datetime


class DashboardLayoutItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    layout_id: str
    layout_name: str
    description: str | None = None
    owner_user_id: int
    owner_username: str | None = None
    is_owner: bool
    can_edit: bool
    target_role: UserRole | None = None
    location_id: str | None = None
    share_mode: DashboardShareMode
    shared_roles: list[UserRole] = Field(default_factory=list)
    shared_user_ids: list[int] = Field(default_factory=list)
    status: Literal["ACTIVE", "ARCHIVED"]
    current_version: int
    widgets: list[DashboardWidgetPlacement]
    filters: DashboardSavedFilterState
    versions: list[DashboardLayoutVersionItem] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class CreateDashboardLayoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    layout_name: str = Field(min_length=2, max_length=140)
    description: str | None = Field(default=None, max_length=400)
    target_role: UserRole | None = None
    widgets: list[DashboardWidgetPlacement] = Field(min_length=1, max_length=20)
    filters: DashboardSavedFilterState = Field(default_factory=DashboardSavedFilterState)
    share_mode: DashboardShareMode = "PRIVATE"
    shared_roles: list[UserRole] = Field(default_factory=list, max_length=4)
    shared_user_ids: list[int] = Field(default_factory=list, max_length=50)
    change_note: str | None = Field(default=None, max_length=300)
    set_active: bool = True

    @field_validator("layout_name")
    @classmethod
    def _clean_name(cls, val: str) -> str:
        cleaned = _strip_ctrl(val)
        if len(cleaned) < 2:
            raise ValueError("Tên bố cục cần tối thiểu 2 ký tự.")
        return cleaned

    @field_validator("description", "change_note")
    @classmethod
    def _clean_note(cls, val: str | None) -> str | None:
        if val is None:
            return None
        cleaned = _strip_ctrl(val)
        return cleaned if cleaned else None

    @field_validator("shared_roles")
    @classmethod
    def _dedup_roles(cls, roles: list[UserRole]) -> list[UserRole]:
        seen: list[UserRole] = []
        for r in roles:
            if r in VALID_USER_ROLES and r not in seen:
                seen.append(r)
        return seen

    @field_validator("shared_user_ids")
    @classmethod
    def _dedup_users(cls, uids: list[int]) -> list[int]:
        seen: list[int] = []
        for uid in uids:
            if isinstance(uid, int) and uid > 0 and uid not in seen:
                seen.append(uid)
        return seen


class UpdateDashboardLayoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    layout_name: str | None = Field(default=None, min_length=2, max_length=140)
    description: str | None = Field(default=None, max_length=400)
    target_role: UserRole | None = None
    widgets: list[DashboardWidgetPlacement] | None = Field(default=None, min_length=1, max_length=20)
    filters: DashboardSavedFilterState | None = None
    share_mode: DashboardShareMode | None = None
    shared_roles: list[UserRole] | None = Field(default=None, max_length=4)
    shared_user_ids: list[int] | None = Field(default=None, max_length=50)
    status: Literal["ACTIVE", "ARCHIVED"] | None = None
    change_note: str | None = Field(default=None, max_length=300)

    @field_validator("layout_name")
    @classmethod
    def _clean_opt_name(cls, val: str | None) -> str | None:
        if val is None:
            return None
        cleaned = _strip_ctrl(val)
        if len(cleaned) < 2:
            raise ValueError("Tên bố cục cần tối thiểu 2 ký tự.")
        return cleaned

    @field_validator("description", "change_note")
    @classmethod
    def _clean_opt_note(cls, val: str | None) -> str | None:
        if val is None:
            return None
        return _strip_ctrl(val)


class UpdateDashboardPreferenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    active_layout_code: str = Field(min_length=3, max_length=64)

    @field_validator("active_layout_code")
    @classmethod
    def _clean_code(cls, val: str) -> str:
        return _strip_ctrl(val)


class DashboardPreferencePublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    active_layout_code: str
    scope_cache_key: str
    effective_widgets: list[DashboardWidgetPlacement]
    effective_filters: DashboardSavedFilterState


class CreateDashboardSnapshotRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_title: str = Field(min_length=2, max_length=160)
    note: str | None = Field(default=None, max_length=500)
    widgets: list[DashboardWidgetPlacement] = Field(min_length=1, max_length=20)
    filters: DashboardSavedFilterState = Field(default_factory=DashboardSavedFilterState)
    share_mode: DashboardShareMode = "PRIVATE"
    shared_roles: list[UserRole] = Field(default_factory=list, max_length=4)
    shared_user_ids: list[int] = Field(default_factory=list, max_length=50)

    @field_validator("snapshot_title")
    @classmethod
    def _clean_title(cls, val: str) -> str:
        cleaned = _strip_ctrl(val)
        if len(cleaned) < 2:
            raise ValueError("Tiêu đề bản chụp cần tối thiểu 2 ký tự.")
        return cleaned

    @field_validator("note")
    @classmethod
    def _clean_snap_note(cls, val: str | None) -> str | None:
        if val is None:
            return None
        cleaned = _strip_ctrl(val)
        return cleaned if cleaned else None


class UpdateDashboardSnapshotAclRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str | None = Field(default=None, max_length=500)
    share_mode: DashboardShareMode
    shared_roles: list[UserRole] = Field(default_factory=list, max_length=4)
    shared_user_ids: list[int] = Field(default_factory=list, max_length=50)

    @field_validator("note")
    @classmethod
    def _clean_acl_note(cls, val: str | None) -> str | None:
        if val is None:
            return None
        cleaned = _strip_ctrl(val)
        return cleaned if cleaned else None


class DashboardSnapshotSummaryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: str
    snapshot_title: str
    note: str | None = None
    owner_user_id: int
    owner_username: str | None = None
    is_owner: bool
    can_manage_acl: bool
    location_id: str | None = None
    gold_snapshot_id: str | None = None
    metric_registry_version: str
    share_mode: DashboardShareMode
    shared_roles: list[UserRole] = Field(default_factory=list)
    shared_user_ids: list[int] = Field(default_factory=list)
    widget_count: int
    widgets: list[DashboardWidgetPlacement]
    filters: DashboardSavedFilterState
    created_at: datetime
    updated_at: datetime


class DashboardSnapshotDetailResponse(DashboardSnapshotSummaryItem):
    model_config = ConfigDict(extra="forbid")

    currency: str = "VND"
    data_classification: DataClassification = "DEMO_SYNTHETIC_DATA"
    is_demo: bool = True
    captured_widgets: dict[str, dict[str, Any]] = Field(default_factory=dict)


class DashboardWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    scope_cache_key: str
    active_layout_code: str
    can_share: bool
    effective_widgets: list[DashboardWidgetPlacement]
    effective_filters: DashboardSavedFilterState
    widget_catalog: list[DashboardWidgetCatalogItem]
    role_presets: list[DashboardRolePresetItem]
    saved_layouts: list[DashboardLayoutItem]
    snapshots: list[DashboardSnapshotSummaryItem]
    shareable_users: list[DashboardShareRecipientOption]


DashboardBranchScopeMode = Literal["ALL_BRANCHES", "SINGLE_BRANCH"]


class DashboardBranchOptionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_code: str
    location_name: str
    location_type: str


class DashboardBranchSummaryTotals(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revenue: int = Field(ge=0)
    orders_count: int = Field(ge=0)
    units_sold: int = Field(ge=0)
    aov: int = Field(ge=0)
    cogs: int | None = None
    gross_profit: int | None = None
    gross_margin_pct: float | None = None
    cost_coverage_pct: float | None = None
    previous_revenue: int | None = None
    revenue_delta_vnd: int | None = None
    revenue_growth_pct: float | None = None
    previous_orders_count: int | None = None
    orders_growth_pct: float | None = None
    previous_gross_profit: int | None = None
    gross_profit_delta_vnd: int | None = None
    gross_profit_growth_pct: float | None = None


class DashboardBranchOverviewItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rank: int = Field(ge=1)
    location_id: str
    location_code: str
    location_name: str
    location_type: str
    revenue: int = Field(ge=0)
    orders_count: int = Field(ge=0)
    units_sold: int = Field(ge=0)
    aov: int = Field(ge=0)
    cogs: int | None = None
    gross_profit: int | None = None
    gross_margin_pct: float | None = None
    cost_coverage_pct: float | None = None
    revenue_share_pct: float = Field(ge=0.0, le=100.0)
    profit_share_pct: float | None = None
    previous_revenue: int | None = None
    growth_pct: float | None = None


class DashboardBranchOverviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    scope_mode: DashboardBranchScopeMode
    location_access_mode: Literal["ALL_LOCATIONS", "SCOPED"]
    selected_location_id: str | None = None
    selected_location_name: str | None = None
    currency: str = "VND"
    data_classification: DataClassification = "DEMO_SYNTHETIC_DATA"
    is_demo: bool = True
    gold_snapshot_id: str | None = None
    updated_at: datetime | None = None
    available_date_range: DateRange | None = None
    effective_period: DateRange | None = None
    comparison_period: DateRange | None = None
    compare_mode: MetricCompareMode = "none"
    grain: MetricGrain = "day"
    comparison_status: Literal[
        "COMPUTED",
        "PARTIAL_COMPARISON_WARNING",
        "INSUFFICIENT_HISTORY",
        "NOT_REQUESTED",
    ] = "NOT_REQUESTED"
    coverage_pct: float = Field(ge=0.0, le=100.0)
    mapped_revenue: int = Field(ge=0)
    unmapped_revenue: int = Field(ge=0)
    reconciliation_delta: int = 0
    summary: DashboardBranchSummaryTotals
    branches: list[DashboardBranchOverviewItem] = Field(default_factory=list)
    unknown_bucket: DashboardBranchOverviewItem | None = None
    available_branches: list[DashboardBranchOptionItem] = Field(default_factory=list)
    available_categories: list[str] = Field(default_factory=list)
    available_channels: list[str] = Field(default_factory=list)
