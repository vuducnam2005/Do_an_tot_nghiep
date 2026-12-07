from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.ai.conversational_schemas import (
    AssistantCitationItem,
    AssistantNumericVerificationReport,
    AssistantTurnTelemetrySummary,
    AssistantVerificationStatus,
)
from app.data_pipeline.schemas import DataClassification
from app.modules.auth.schemas import UserRole, VALID_USER_ROLES

ScenarioType = Literal[
    "PRICE_VOLUME_REVENUE",
    "PROMOTION_CAMPAIGN",
    "INVENTORY_REPLENISHMENT",
]
ScenarioVolumeMode = Literal["INDEPENDENT_ASSUMPTION", "USER_DECLARED_RATIO"]
ScenarioShareMode = Literal["PRIVATE", "ROLES", "USERS"]
ScenarioStatus = Literal["ACTIVE", "ARCHIVED"]
ScenarioAssumptionNature = Literal[
    "INDEPENDENT_USER_PARAMETERS",
    "USER_DECLARED_SENSITIVITY_RATIO",
]

Q2 = Decimal("0.01")


def _clean_text(val: str | None) -> str | None:
    if val is None:
        return None
    cleaned = "".join(ch for ch in val if ch == "\t" or ch == "\n" or ord(ch) >= 32).strip()
    return cleaned or None


def _quantize_pct(val: Decimal | float | int | str, label: str) -> Decimal:
    try:
        dec = val if isinstance(val, Decimal) else Decimal(str(val))
    except Exception as exc:
        raise ValueError(f"{label} không phải giá trị số hợp lệ.") from exc
    if not dec.is_finite():
        raise ValueError(f"{label} phải là số hữu hạn hợp lệ.")
    return dec.quantize(Q2, rounding=ROUND_HALF_UP)


class ScenarioCapabilityItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_type: ScenarioType
    status: Literal["ENABLED", "DISABLED_MISSING_CONTRACT"]
    title_vi: str
    description_vi: str
    blocking_reason_vi: str | None = None


class ScenarioFilterOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    categories: list[str]
    channels: list[str]
    products: list[dict[str, str]]
    locations: list[dict[str, str]]
    available_date_range: tuple[date, date] | None = None
    active_snapshot_id: str | None = None
    active_gold_run_id: str | None = None
    active_source_fingerprint: str | None = None
    available_snapshots: list[dict[str, str]] = Field(default_factory=list)


class ScenarioShareRecipientOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: int
    username: str
    display_name: str
    role: UserRole


class ScenarioScopeFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_date: date | None = None
    end_date: date | None = None
    category: str | None = Field(default=None, max_length=120)
    product_id: str | None = Field(default=None, max_length=120)
    channel: str | None = Field(default=None, max_length=120)
    location_id: str | None = Field(default=None, max_length=40)
    pinned_snapshot_id: str | None = Field(default=None, max_length=64)

    @field_validator("category", "product_id", "channel", "location_id", "pinned_snapshot_id")
    @classmethod
    def _clean_opt_strings(cls, val: str | None) -> str | None:
        return _clean_text(val)

    @model_validator(mode="after")
    def _validate_range(self) -> ScenarioScopeFilters:
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc.")
        return self


class ScenarioAssumptionsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    price_change_pct: Decimal = Field(default=Decimal("0.00"))
    volume_mode: ScenarioVolumeMode = "INDEPENDENT_ASSUMPTION"
    volume_change_pct: Decimal = Field(default=Decimal("0.00"))
    declared_price_to_volume_ratio: Decimal = Field(default=Decimal("-0.50"))
    exogenous_volume_shift_pct: Decimal = Field(default=Decimal("0.00"))
    optimistic_volume_upside_pct: Decimal = Field(default=Decimal("10.00"))
    optimistic_price_delta_pct: Decimal = Field(default=Decimal("0.00"))
    pessimistic_volume_downside_pct: Decimal = Field(default=Decimal("10.00"))
    pessimistic_price_delta_pct: Decimal = Field(default=Decimal("0.00"))

    @field_validator("price_change_pct")
    @classmethod
    def _val_price(cls, v: Decimal) -> Decimal:
        d = _quantize_pct(v, "Mức thay đổi đơn giá")
        if d < Decimal("-50.00") or d > Decimal("100.00"):
            raise ValueError("Mức thay đổi đơn giá phải nằm trong khoảng -50,00% đến +100,00%.")
        return d

    @field_validator("volume_change_pct")
    @classmethod
    def _val_vol(cls, v: Decimal) -> Decimal:
        d = _quantize_pct(v, "Mức thay đổi sản lượng")
        if d < Decimal("-80.00") or d > Decimal("200.00"):
            raise ValueError("Mức thay đổi sản lượng phải nằm trong khoảng -80,00% đến +200,00%.")
        return d

    @field_validator("declared_price_to_volume_ratio")
    @classmethod
    def _val_ratio(cls, v: Decimal) -> Decimal:
        d = _quantize_pct(v, "Tỷ số giả định sản lượng/giá")
        if d < Decimal("-5.00") or d > Decimal("0.00"):
            raise ValueError("Tỷ số giả định sản lượng/giá phải nằm trong khoảng -5,00 đến 0,00.")
        return d

    @field_validator("exogenous_volume_shift_pct")
    @classmethod
    def _val_exo(cls, v: Decimal) -> Decimal:
        d = _quantize_pct(v, "Biến động sản lượng bổ sung")
        if d < Decimal("-50.00") or d > Decimal("100.00"):
            raise ValueError("Biến động sản lượng bổ sung phải nằm trong khoảng -50,00% đến +100,00%.")
        return d

    @field_validator("optimistic_volume_upside_pct")
    @classmethod
    def _val_opt_vol(cls, v: Decimal) -> Decimal:
        d = _quantize_pct(v, "Biên tăng sản lượng phương án thuận lợi")
        if d < Decimal("0.00") or d > Decimal("100.00"):
            raise ValueError("Biên tăng sản lượng phương án thuận lợi phải nằm trong khoảng 0,00% đến +100,00%.")
        return d

    @field_validator("optimistic_price_delta_pct")
    @classmethod
    def _val_opt_price(cls, v: Decimal) -> Decimal:
        d = _quantize_pct(v, "Biên cộng đơn giá phương án thuận lợi")
        if d < Decimal("0.00") or d > Decimal("30.00"):
            raise ValueError("Biên cộng đơn giá phương án thuận lợi phải nằm trong khoảng 0,00% đến +30,00%.")
        return d

    @field_validator("pessimistic_volume_downside_pct")
    @classmethod
    def _val_pes_vol(cls, v: Decimal) -> Decimal:
        d = _quantize_pct(v, "Biên giảm sản lượng phương án thận trọng")
        if d < Decimal("0.00") or d > Decimal("80.00"):
            raise ValueError("Biên giảm sản lượng phương án thận trọng phải nằm trong khoảng 0,00% đến 80,00%.")
        return d

    @field_validator("pessimistic_price_delta_pct")
    @classmethod
    def _val_pes_price(cls, v: Decimal) -> Decimal:
        d = _quantize_pct(v, "Biên trừ đơn giá phương án thận trọng")
        if d < Decimal("-30.00") or d > Decimal("0.00"):
            raise ValueError("Biên trừ đơn giá phương án thận trọng phải nằm trong khoảng -30,00% đến 0,00%.")
        return d

    @model_validator(mode="after")
    def _validate_effective_volume(self) -> ScenarioAssumptionsInput:
        if self.volume_mode == "USER_DECLARED_RATIO":
            effective = (
                self.price_change_pct * self.declared_price_to_volume_ratio
                + self.exogenous_volume_shift_pct
            ).quantize(Q2, rounding=ROUND_HALF_UP)
            if effective < Decimal("-80.00") or effective > Decimal("200.00"):
                raise ValueError(
                    f"Sản lượng quy đổi ({effective}%) vượt ngoài biên an toàn -80,00% đến +200,00%."
                )
        return self


class ScenarioBaselineSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    currency: str = "VND"
    baseline_revenue_vnd: int
    baseline_orders: int
    baseline_units: int
    baseline_aov_vnd: int | None = None
    baseline_avg_unit_price_vnd: int | None = None
    baseline_units_per_order: float | None = None
    observed_days: int
    period_start: date | None = None
    period_end: date | None = None
    zero_baseline: bool = False
    unmapped_location_warning: bool = False
    passive_inventory_product_id: str | None = None
    passive_inventory_product_name: str | None = None
    passive_inventory_on_hand_units: int | None = None
    passive_inventory_note_vi: str | None = None


class ScenarioCaseOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_key: Literal["worst", "base", "best"]
    case_label_vi: str
    applied_price_change_pct: float
    applied_volume_change_pct: float
    projected_revenue_vnd: int
    revenue_delta_vnd: int
    revenue_delta_pct: float | None = None
    projected_units: int
    units_delta: int
    projected_orders: int
    orders_delta: int
    projected_aov_vnd: int | None = None
    projected_avg_unit_price_vnd: int | None = None
    pure_price_effect_vnd: int
    pure_volume_effect_vnd: int
    interaction_and_rounding_effect_vnd: int


class ScenarioSensitivityPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    change_pct: float
    projected_revenue_vnd: int
    revenue_delta_vnd: int
    revenue_delta_pct: float | None = None
    projected_units: int
    projected_orders: int


class ScenarioMatrixCell(BaseModel):
    model_config = ConfigDict(extra="forbid")

    price_change_pct: float
    volume_change_pct: float
    projected_revenue_vnd: int
    revenue_delta_pct: float | None = None


class ScenarioComputationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    effective_volume_change_pct: float
    assumption_nature: ScenarioAssumptionNature
    is_learned_elasticity: Literal[False] = False
    assumption_disclosure_vi: str
    break_even_volume_change_pct: float | None = None
    break_even_note_vi: str
    base_case: ScenarioCaseOutcome
    best_case: ScenarioCaseOutcome
    worst_case: ScenarioCaseOutcome
    price_sensitivity_series: list[ScenarioSensitivityPoint]
    volume_sensitivity_series: list[ScenarioSensitivityPoint]
    sensitivity_matrix: list[ScenarioMatrixCell]


class ScenarioPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_type: ScenarioType = "PRICE_VOLUME_REVENUE"
    filters: ScenarioScopeFilters = Field(default_factory=ScenarioScopeFilters)
    assumptions: ScenarioAssumptionsInput = Field(default_factory=ScenarioAssumptionsInput)


class ScenarioPreviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_type: ScenarioType = "PRICE_VOLUME_REVENUE"
    pinned_snapshot_id: str | None = None
    pinned_gold_run_id: str | None = None
    pinned_source_fingerprint: str | None = None
    data_classification: DataClassification = "DEMO_SYNTHETIC_DATA"
    scope_summary_vi: str
    filters: ScenarioScopeFilters
    assumptions: ScenarioAssumptionsInput
    baseline: ScenarioBaselineSummary
    computation: ScenarioComputationResult
    operational_write_executed: Literal[False] = False
    forecast_actual_mutated: Literal[False] = False


class CreateScenarioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_name: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=500)
    scenario_type: ScenarioType = "PRICE_VOLUME_REVENUE"
    filters: ScenarioScopeFilters = Field(default_factory=ScenarioScopeFilters)
    assumptions: ScenarioAssumptionsInput = Field(default_factory=ScenarioAssumptionsInput)
    origin_surface: str | None = Field(default=None, max_length=64)
    origin_context_label: str | None = Field(default=None, max_length=160)
    pin_to_overview: bool = False
    change_note: str | None = Field(default=None, max_length=300)

    @field_validator("scenario_name")
    @classmethod
    def _clean_name(cls, val: str) -> str:
        cleaned = _clean_text(val)
        if not cleaned or len(cleaned) < 2:
            raise ValueError("Tên phương án cần dài ít nhất 2 ký tự.")
        return cleaned

    @field_validator("description", "origin_surface", "origin_context_label", "change_note")
    @classmethod
    def _clean_desc(cls, val: str | None) -> str | None:
        return _clean_text(val)


class UpdateScenarioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=500)
    filters: ScenarioScopeFilters | None = None
    assumptions: ScenarioAssumptionsInput | None = None
    rebind_to_active_snapshot: bool = False
    change_note: str | None = Field(default=None, max_length=300)

    @field_validator("scenario_name")
    @classmethod
    def _clean_name_opt(cls, val: str | None) -> str | None:
        if val is None:
            return None
        cleaned = _clean_text(val)
        if not cleaned or len(cleaned) < 2:
            raise ValueError("Tên phương án cần dài ít nhất 2 ký tự.")
        return cleaned

    @field_validator("description", "change_note")
    @classmethod
    def _clean_note_opt(cls, val: str | None) -> str | None:
        return _clean_text(val)


class ShareScenarioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    share_mode: ScenarioShareMode
    shared_roles: list[UserRole] = Field(default_factory=list)
    shared_user_ids: list[int] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_targets(self) -> ShareScenarioRequest:
        if self.share_mode == "ROLES" and not self.shared_roles:
            raise ValueError("Cần chọn ít nhất một vai trò khi chia sẻ theo nhóm vai trò.")
        if self.share_mode == "USERS" and not self.shared_user_ids:
            raise ValueError("Cần chọn ít nhất một tài khoản khi chia sẻ cho người dùng cụ thể.")
        for uid in self.shared_user_ids:
            if uid <= 0:
                raise ValueError("Mã tài khoản được chia sẻ không hợp lệ.")
        return self


class ScenarioAiExplanationPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer_text: str
    verification_status: AssistantVerificationStatus
    verification_summary_vi: str
    numeric_report: AssistantNumericVerificationReport
    citations: list[AssistantCitationItem]
    telemetry: AssistantTurnTelemetrySummary
    provider_name: str
    model_name: str
    generated_at: datetime


class ScenarioVersionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: str
    version_number: int
    pinned_snapshot_id: str | None = None
    filters: ScenarioScopeFilters
    assumptions: ScenarioAssumptionsInput
    baseline: ScenarioBaselineSummary
    computation: ScenarioComputationResult
    ai_explanation: ScenarioAiExplanationPayload | None = None
    change_note: str | None = None
    created_by_username: str | None = None
    created_at: datetime


class ScenarioSummaryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: str
    scenario_name: str
    description: str | None = None
    scenario_type: ScenarioType = "PRICE_VOLUME_REVENUE"
    status: ScenarioStatus
    owner_user_id: int
    owner_username: str | None = None
    is_owner: bool
    can_edit: bool
    can_share: bool
    share_mode: ScenarioShareMode
    shared_roles: list[UserRole] = Field(default_factory=list)
    shared_user_ids: list[int] = Field(default_factory=list)
    location_id: str | None = None
    scope_mode: Literal["ALL_LOCATIONS", "SCOPED"]
    scope_summary_vi: str
    pinned_snapshot_id: str | None = None
    pinned_gold_run_id: str | None = None
    active_snapshot_id: str | None = None
    is_snapshot_stale: bool = False
    is_pinned_to_overview: bool = False
    data_classification: DataClassification
    origin_surface: str | None = None
    origin_context_label: str | None = None
    current_version: int
    base_projected_revenue_vnd: int
    base_revenue_delta_vnd: int
    base_revenue_delta_pct: float | None = None
    price_change_pct: float
    effective_volume_change_pct: float
    created_at: datetime
    updated_at: datetime


class ScenarioDetailResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: ScenarioSummaryItem
    active_version: ScenarioVersionItem
    versions: list[ScenarioVersionItem]
    snapshot_notice_vi: str | None = None
    operational_write_executed: Literal[False] = False
    forecast_actual_mutated: Literal[False] = False


class ScenarioWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    can_simulate: bool
    can_share: bool
    can_use_ai_explain: bool
    capabilities: list[ScenarioCapabilityItem]
    filter_options: ScenarioFilterOptions
    share_recipients: list[ScenarioShareRecipientOption] = Field(default_factory=list)
    pinned_scenario_id: str | None = None
    scenarios: list[ScenarioSummaryItem]


class CompareScenariosRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_ids: list[str] = Field(min_length=2, max_length=4)

    @field_validator("scenario_ids")
    @classmethod
    def _clean_ids(cls, vals: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in vals:
            item = (raw or "").strip()
            if not item or item in seen:
                continue
            seen.add(item)
            cleaned.append(item)
        if len(cleaned) < 2:
            raise ValueError("Cần chọn ít nhất 2 phương án khác nhau để so sánh.")
        return cleaned


class ScenarioComparisonItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: ScenarioSummaryItem
    filters: ScenarioScopeFilters
    assumptions: ScenarioAssumptionsInput
    baseline: ScenarioBaselineSummary
    computation: ScenarioComputationResult


class ScenarioComparisonResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ScenarioComparisonItem]
    highest_base_revenue_scenario_id: str | None = None
    lowest_downside_risk_scenario_id: str | None = None
    cross_snapshot_warning: bool = False
    cross_scope_warning: bool = False
    comparison_notes_vi: list[str]


class ExplainScenarioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: str | None = Field(default=None, max_length=32)
    scenario_type: ScenarioType = "PRICE_VOLUME_REVENUE"
    filters: ScenarioScopeFilters | None = None
    assumptions: ScenarioAssumptionsInput | None = None
    focus_question: str | None = Field(default=None, max_length=240)

    @field_validator("scenario_id", "focus_question")
    @classmethod
    def _clean_str(cls, val: str | None) -> str | None:
        return _clean_text(val)


class ScenarioExplainResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: str | None = None
    persisted_to_version: bool = False
    explanation: ScenarioAiExplanationPayload
    disclaimer_vi: str


class UpdateOverviewScenarioSelectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: str | None = Field(default=None, max_length=32)

    @field_validator("scenario_id")
    @classmethod
    def _clean_sid(cls, val: str | None) -> str | None:
        return _clean_text(val)


class ScenarioOverviewSelectionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pinned_scenario_id: str | None = None
    selected_scenario: ScenarioSummaryItem | None = None
    selected_version: ScenarioVersionItem | None = None
    stale_snapshot_warning_vi: str | None = None
