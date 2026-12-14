"""Pydantic schemas for the 6-pillar Business Health Engine and On-Demand AI Diagnosis (V5-P5)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.ai.conversational_schemas import (
    AssistantCitationItem,
    AssistantVerificationStatus,
)
from app.data_pipeline.schemas import DataClassification
from app.modules.analytics.dashboard_schemas import DashboardBranchOptionItem
from app.modules.analytics.schemas import DateRange

HealthGrade = Literal["EXCELLENT", "GOOD", "WATCH", "CRITICAL"]
HealthDataAvailability = Literal["FULL", "PARTIAL", "LIMITED"]
HealthPillarKey = Literal[
    "revenue_growth",
    "profitability_margin",
    "inventory_supply",
    "portfolio_balance",
    "operational_stability",
    "data_and_forecast",
]
HealthScopeMode = Literal["ALL_BRANCHES", "SINGLE_BRANCH"]
HealthCostVisibility = Literal["VISIBLE", "RESTRICTED"]


class HealthSubMetricItem(BaseModel):
    """Single transparent input metric contributing to a health pillar."""

    model_config = ConfigDict(extra="forbid")

    key: str
    label_vi: str
    formatted_value: str
    raw_value: float | None = None
    unit: str
    benchmark_vi: str
    score: float | None = Field(default=None, ge=0.0, le=100.0)
    weight_pct: float = Field(ge=0.0, le=100.0)
    available: bool = True


class HealthPillarScore(BaseModel):
    """Deterministic score and breakdown of one retail health pillar."""

    model_config = ConfigDict(extra="forbid")

    pillar_key: HealthPillarKey
    label_vi: str
    weight_pct: float = Field(gt=0.0, le=100.0)
    score: float = Field(ge=0.0, le=100.0)
    status: HealthGrade
    status_label_vi: str
    summary_vi: str
    metrics: list[HealthSubMetricItem] = Field(default_factory=list)
    formula_note_vi: str
    data_availability: HealthDataAvailability


class HealthRedFlagItem(BaseModel):
    """Prioritized business health risk detected deterministically from the 6 pillars."""

    model_config = ConfigDict(extra="forbid")

    flag_id: str
    severity: Literal["HIGH", "MEDIUM"]
    pillar_key: HealthPillarKey
    title_vi: str
    evidence_vi: str
    action_label_vi: str
    action_href: str


class HealthStrengthItem(BaseModel):
    """Notable positive health signal derived from pillar performance."""

    model_config = ConfigDict(extra="forbid")

    pillar_key: HealthPillarKey
    title_vi: str
    evidence_vi: str


class BranchHealthScorecardItem(BaseModel):
    """Per-branch 6-pillar health comparison row for Head Office or own-branch view."""

    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_code: str
    location_name: str
    location_type: str
    overall_score: float = Field(ge=0.0, le=100.0)
    health_grade: HealthGrade
    health_grade_label_vi: str
    revenue: int = Field(ge=0)
    gross_margin_pct: float | None = None
    pillar_scores: dict[HealthPillarKey, float]
    weakest_pillar_key: HealthPillarKey
    weakest_pillar_label_vi: str
    weakest_pillar_score: float = Field(ge=0.0, le=100.0)
    red_flags_count: int = Field(ge=0)


class HealthHistoryPoint(BaseModel):
    """Historical snapshot point of overall business health score."""

    model_config = ConfigDict(extra="forbid")

    as_of_date: date
    overall_score: float = Field(ge=0.0, le=100.0)
    health_grade: HealthGrade
    red_flags_count: int = Field(ge=0)


class BusinessHealthOverviewResponse(BaseModel):
    """Deterministic Tier-1 Business Health overview (0 LLM calls)."""

    model_config = ConfigDict(extra="forbid")

    formula_version: str = "health-v1.0"
    source_namespace: str
    data_classification: DataClassification
    scope_mode: HealthScopeMode
    location_access_mode: Literal["ALL_LOCATIONS", "SCOPED"]
    selected_location_id: str | None = None
    selected_location_name: str | None = None
    scope_label_vi: str
    window_days: Literal[7, 30, 90]
    effective_period: DateRange | None = None
    as_of_date: date
    cost_visibility: HealthCostVisibility
    overall_score: float = Field(ge=0.0, le=100.0)
    health_grade: HealthGrade
    health_grade_label_vi: str
    summary_vi: str
    pillars: list[HealthPillarScore]
    red_flags: list[HealthRedFlagItem] = Field(default_factory=list)
    strengths: list[HealthStrengthItem] = Field(default_factory=list)
    branch_scorecard: list[BranchHealthScorecardItem] = Field(default_factory=list)
    available_branches: list[DashboardBranchOptionItem] = Field(default_factory=list)
    history: list[HealthHistoryPoint] = Field(default_factory=list)
    snapshot_id: str
    computed_at: datetime


class BusinessHealthAiDiagnosisRequest(BaseModel):
    """On-demand Tier-2 AI Business Health Diagnosis request."""

    model_config = ConfigDict(extra="forbid")

    window_days: Literal[7, 30, 90] = 30
    start_date: date | None = None
    end_date: date | None = None
    location_id: str | None = Field(default=None, max_length=40)
    focus_question: str | None = Field(default=None, max_length=400)

    @model_validator(mode="after")
    def _validate_dates(self) -> BusinessHealthAiDiagnosisRequest:
        if (
            self.start_date is not None
            and self.end_date is not None
            and self.start_date > self.end_date
        ):
            raise ValueError("Ngày bắt đầu không được lớn hơn ngày kết thúc.")
        return self


class BusinessHealthAiDiagnosisResponse(BaseModel):
    """Structured, citation-verified Tier-2 AI Business Health Diagnosis output."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["OK", "NO_DATA", "ABSTAINED", "PROVIDER_UNAVAILABLE"]
    analysis_surface: Literal["BUSINESS_HEALTH_AI"] = "BUSINESS_HEALTH_AI"
    scope_label_vi: str
    overall_score: float = Field(ge=0.0, le=100.0)
    health_grade: HealthGrade
    health_grade_label_vi: str
    executive_diagnosis_vi: str
    root_causes: list[str] = Field(default_factory=list)
    branch_comparison_notes: list[str] = Field(default_factory=list)
    action_plan_7d: list[str] = Field(default_factory=list)
    action_plan_30d: list[str] = Field(default_factory=list)
    verification_status: AssistantVerificationStatus
    verification_summary_vi: str
    citations: list[AssistantCitationItem] = Field(default_factory=list)
    disclaimer: str
    snapshot_id: str
    cached: bool = False
    generated_at: datetime
