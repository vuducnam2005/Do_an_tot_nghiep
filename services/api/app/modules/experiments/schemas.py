"""Strict Pydantic request/response contracts for experimentation, causal impact, and policy evaluation (CAUSAL-64)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.data_pipeline.schemas import DataClassification

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_EXP_CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9_-]{2,63}$")

StudyDesignType = Literal[
    "RANDOMIZED_AB",
    "DIFFERENCE_IN_DIFFERENCES",
    "PROPENSITY_DOUBLY_ROBUST",
    "PRICE_ELASTICITY_PANEL",
]

AssignmentUnitType = Literal[
    "CUSTOMER",
    "STORE_DAY",
    "ORDER_SESSION",
    "PRODUCT_DAY",
]

ExperimentStatusType = Literal[
    "DRAFT",
    "RUNNING",
    "COMPLETED",
    "ARCHIVED",
    "CANCELLED",
]

RandomizationProvenanceType = Literal[
    "EXPLICIT_RANDOMIZED_ASSIGNMENT",
    "QUASI_EXPERIMENTAL_OBSERVED",
    "SYNTHETIC_SEEDED_RESEARCH",
]

EstimandType = Literal[
    "ITT",
    "ATE",
    "ATT",
    "PRICE_ELASTICITY_LOG_LOG",
]

OutcomeMetricType = Literal[
    "NET_REVENUE_AFTER_RETURNS_VND",
    "VERIFIED_GROSS_PROFIT_VND",
    "CONVERSION_RATE",
    "UNITS_SOLD",
]

MultipleTestingMethod = Literal[
    "HOLM_BONFERRONI",
    "BONFERRONI",
    "NONE_SINGLE_OUTCOME",
]

EstimatorMethodType = Literal[
    "AB_WELCH_CUPED",
    "DID_PANEL_CLUSTER",
    "AIPW_DOUBLY_ROBUST",
    "LOG_LOG_FE_ELASTICITY",
]

AnalysisStatusType = Literal[
    "VALIDATED_READY",
    "ASSUMPTION_WARNING",
    "BLOCKED_INVALID_DESIGN",
    "INSUFFICIENT_SAMPLE",
]

ArmLiteral = Literal["CONTROL", "TREATMENT"]


def _clean_text(raw: str | None) -> str | None:
    if raw is None:
        return None
    cleaned = _CONTROL_CHARS_RE.sub("", raw).strip()
    return cleaned or None


def _parse_strict_decimal(val: object, field_label: str) -> Decimal:
    if isinstance(val, bool) or val is None:
        raise ValueError(f"{field_label} không hợp lệ.")
    try:
        d = Decimal(str(val).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{field_label} phải là giá trị số hợp lệ.") from exc
    if not d.is_finite():
        raise ValueError(f"{field_label} không được là vô cực hoặc không xác định.")
    return d


class PowerCalculationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome_kind: Literal["CONTINUOUS_METRIC", "CONVERSION_RATE"] = "CONTINUOUS_METRIC"
    baseline_mean: str = Field(default="220000")
    baseline_std: str | None = Field(default="90000")
    mde_abs: str = Field(default="25000")
    treatment_allocation_pct: str = Field(default="50.00")
    alpha: str = Field(default="0.0500")
    power_target: str = Field(default="0.8000")
    num_hypotheses: int = Field(default=1, ge=1, le=20)
    current_total_sample: int | None = Field(default=None, ge=0, le=10_000_000)

    @model_validator(mode="after")
    def _validate_power_inputs(self) -> PowerCalculationRequest:
        b_mean = _parse_strict_decimal(self.baseline_mean, "Giá trị nền trung bình")
        mde = _parse_strict_decimal(self.mde_abs, "Mức thay đổi tối thiểu cần phát hiện")
        alloc = _parse_strict_decimal(self.treatment_allocation_pct, "Tỷ lệ phân bổ nhóm thử nghiệm")
        alp = _parse_strict_decimal(self.alpha, "Ngưỡng sai lầm loại I")
        pwr = _parse_strict_decimal(self.power_target, "Lực thống kê mục tiêu")

        if mde <= 0:
            raise ValueError("Mức thay đổi tối thiểu cần phát hiện phải lớn hơn 0.")
        if alloc < Decimal("5") or alloc > Decimal("95"):
            raise ValueError("Tỷ lệ phân bổ nhóm thử nghiệm phải nằm trong khoảng 5% đến 95%.")
        if alp < Decimal("0.001") or alp > Decimal("0.20"):
            raise ValueError("Ngưỡng ý nghĩa thống kê phải nằm trong khoảng 0,001 đến 0,20.")
        if pwr < Decimal("0.50") or pwr > Decimal("0.99"):
            raise ValueError("Lực thống kê mục tiêu phải nằm trong khoảng 50% đến 99%.")
        if self.outcome_kind == "CONVERSION_RATE":
            if b_mean <= Decimal("0") or b_mean >= Decimal("1"):
                raise ValueError("Tỷ lệ chuyển đổi nền phải nằm trong khoảng (0, 1).")
            if b_mean + mde >= Decimal("1"):
                raise ValueError("Tổng tỷ lệ nền và mức tăng kỳ vọng phải nhỏ hơn 1.")
        else:
            if b_mean < Decimal("0"):
                raise ValueError("Giá trị nền trung bình không được âm.")
            if self.baseline_std is None:
                raise ValueError("Độ lệch chuẩn nền là bắt buộc với chỉ số liên tục.")
            b_std = _parse_strict_decimal(self.baseline_std, "Độ lệch chuẩn nền")
            if b_std <= Decimal("0"):
                raise ValueError("Độ lệch chuẩn nền phải lớn hơn 0.")
        return self


class PowerCalculationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome_kind: Literal["CONTINUOUS_METRIC", "CONVERSION_RATE"]
    effective_alpha: str
    power_target_pct: str
    treatment_allocation_pct: str
    mde_abs: str
    mde_relative_pct: str | None = None
    required_control_units: int
    required_treatment_units: int
    required_total_units: int
    current_total_sample: int | None = None
    achieved_power_pct: str | None = None
    is_adequately_powered: bool | None = None
    multiple_testing_adjusted: bool
    guidance_vi: str


class CreateCausalProtocolSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    estimand_type: EstimandType = "ITT"
    primary_outcome_metric: OutcomeMetricType = "NET_REVENUE_AFTER_RETURNS_VND"
    secondary_metrics: list[OutcomeMetricType] = Field(default_factory=list, max_length=4)
    target_population_vi: str = Field(
        default="Khách hàng hoặc điểm bán đủ điều kiện trong phạm vi lọc",
        min_length=5,
        max_length=300,
    )
    treatment_definition_vi: str = Field(
        default="Áp dụng can thiệp ưu đãi hoặc quyết định điều hành theo giao thức",
        min_length=5,
        max_length=300,
    )
    control_definition_vi: str = Field(
        default="Giữ nguyên điều kiện vận hành chuẩn không áp dụng can thiệp",
        min_length=5,
        max_length=300,
    )
    treatment_allocation_pct: str = Field(default="50.00")
    alpha: str = Field(default="0.0500")
    power_target: str = Field(default="0.8000")
    mde_abs_value: str | None = Field(default="25000")
    baseline_mean_est: str | None = Field(default="220000")
    baseline_std_est: str | None = Field(default="90000")
    multiple_testing_method: MultipleTestingMethod = "HOLM_BONFERRONI"
    pre_period_start: date
    pre_period_end: date
    post_period_start: date
    post_period_end: date
    change_note: str | None = Field(default=None, max_length=300)

    @field_validator(
        "target_population_vi",
        "treatment_definition_vi",
        "control_definition_vi",
    )
    @classmethod
    def _clean_req_str(cls, val: str) -> str:
        cleaned = _clean_text(val)
        if not cleaned or len(cleaned) < 5:
            raise ValueError("Mô tả giao thức cần dài tối thiểu 5 ký tự.")
        return cleaned

    @field_validator("change_note")
    @classmethod
    def _clean_opt_note(cls, val: str | None) -> str | None:
        return _clean_text(val)

    @model_validator(mode="after")
    def _validate_temporal_and_stat_bounds(self) -> CreateCausalProtocolSpec:
        if self.pre_period_end < self.pre_period_start:
            raise ValueError("Ngày kết thúc kỳ nền phải lớn hơn hoặc bằng ngày bắt đầu kỳ nền.")
        if self.post_period_start <= self.pre_period_end:
            raise ValueError(
                "Kỳ đo lường sau can thiệp phải bắt đầu nghiêm ngặt sau ngày kết thúc kỳ nền (chống rò rỉ thời gian)."
            )
        if self.post_period_end < self.post_period_start:
            raise ValueError("Ngày kết thúc kỳ đo lường phải lớn hơn hoặc bằng ngày bắt đầu.")

        alloc = _parse_strict_decimal(self.treatment_allocation_pct, "Tỷ lệ phân bổ")
        alp = _parse_strict_decimal(self.alpha, "Ngưỡng ý nghĩa")
        pwr = _parse_strict_decimal(self.power_target, "Lực thống kê")
        if alloc < Decimal("5") or alloc > Decimal("95"):
            raise ValueError("Tỷ lệ phân bổ nhóm thử nghiệm phải nằm trong khoảng 5%..95%.")
        if alp < Decimal("0.001") or alp > Decimal("0.20"):
            raise ValueError("Ngưỡng ý nghĩa thống kê phải nằm trong khoảng 0,001..0,20.")
        if pwr < Decimal("0.50") or pwr > Decimal("0.99"):
            raise ValueError("Lực thống kê mục tiêu phải nằm trong khoảng 50%..99%.")
        if self.mde_abs_value is not None:
            mde = _parse_strict_decimal(self.mde_abs_value, "Mức thay đổi tối thiểu")
            if mde <= 0:
                raise ValueError("Mức thay đổi tối thiểu phải lớn hơn 0.")
        if self.baseline_mean_est is not None:
            bm = _parse_strict_decimal(self.baseline_mean_est, "Trung bình nền")
            if bm < 0:
                raise ValueError("Trung bình nền không được âm.")
        if self.baseline_std_est is not None:
            bs = _parse_strict_decimal(self.baseline_std_est, "Độ lệch chuẩn nền")
            if bs <= 0:
                raise ValueError("Độ lệch chuẩn nền phải lớn hơn 0.")

        dedup_sec = [m for m in dict.fromkeys(self.secondary_metrics) if m != self.primary_outcome_metric]
        self.secondary_metrics = dedup_sec
        return self


class CreateCausalExperimentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    experiment_code: str = Field(min_length=3, max_length=64)
    title: str = Field(min_length=4, max_length=180)
    hypothesis_vi: str = Field(min_length=8, max_length=600)
    study_design: StudyDesignType = "RANDOMIZED_AB"
    assignment_unit: AssignmentUnitType = "CUSTOMER"
    randomization_provenance: RandomizationProvenanceType = "QUASI_EXPERIMENTAL_OBSERVED"
    location_id: str | None = Field(default=None, max_length=40)
    category: str | None = Field(default=None, max_length=120)
    external_product_id: str | None = Field(default=None, max_length=128)
    linked_campaign_id: str | None = Field(default=None, max_length=32)
    linked_decision_proposal_id: str | None = Field(default=None, max_length=32)
    protocol: CreateCausalProtocolSpec

    @field_validator("experiment_code")
    @classmethod
    def _norm_code(cls, val: str) -> str:
        cleaned = (_clean_text(val) or "").upper()
        if not _EXP_CODE_RE.fullmatch(cleaned):
            raise ValueError(
                "Mã nghiên cứu phải dài 3–64 ký tự và chỉ chứa chữ in hoa, chữ số, gạch ngang hoặc gạch dưới."
            )
        return cleaned

    @field_validator("title", "hypothesis_vi")
    @classmethod
    def _clean_title_hyp(cls, val: str) -> str:
        cleaned = _clean_text(val)
        if not cleaned or len(cleaned) < 4:
            raise ValueError("Tiêu đề và giả thuyết không hợp lệ.")
        return cleaned

    @field_validator(
        "location_id",
        "category",
        "external_product_id",
        "linked_campaign_id",
        "linked_decision_proposal_id",
    )
    @classmethod
    def _clean_opt_refs(cls, val: str | None) -> str | None:
        return _clean_text(val)


class UpdateExperimentStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_status: ExperimentStatusType
    note_vi: str | None = Field(default=None, max_length=400)

    @field_validator("note_vi")
    @classmethod
    def _clean_n(cls, val: str | None) -> str | None:
        return _clean_text(val)


class AssignCustomersRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    salt_key: str = Field(default="causal-v1", min_length=3, max_length=64)
    record_realized_outcomes: bool = True


class ExperimentUnitInputItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    unit_key: str = Field(min_length=2, max_length=120)
    arm: ArmLiteral
    assigned_propensity: str | None = None
    exposed: bool = False
    location_public_id: str | None = Field(default=None, max_length=40)
    segment_key: str | None = Field(default=None, max_length=40)
    observed_date: date | None = None
    pre_net_revenue_vnd: str = "0"
    pre_orders_count: int = Field(default=0, ge=0)
    pre_units_sold: int = Field(default=0, ge=0)
    pre_recency_days: int | None = Field(default=None, ge=0)
    post_net_revenue_vnd: str = "0"
    post_verified_gross_profit_vnd: str | None = None
    post_orders_count: int = Field(default=0, ge=0)
    post_units_sold: int = Field(default=0, ge=0)
    post_returned_vnd: str = "0"
    campaign_cost_allocated_vnd: str = "0"
    unit_price_vnd: str | None = None

    @field_validator("unit_key")
    @classmethod
    def _clean_uk(cls, val: str) -> str:
        cleaned = _clean_text(val)
        if not cleaned or len(cleaned) < 2:
            raise ValueError("Mã đơn vị quan sát không hợp lệ.")
        return cleaned


class ImportExperimentUnitsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_mode: Literal["EXPLICIT_UNITS", "BUILD_OBSERVATIONAL_STORE_PANEL", "BUILD_OBSERVATIONAL_PRICE_PANEL"] = (
        "EXPLICIT_UNITS"
    )
    treated_location_ids: list[str] = Field(default_factory=list, max_length=20)
    control_location_ids: list[str] = Field(default_factory=list, max_length=20)
    units: list[ExperimentUnitInputItem] = Field(default_factory=list, max_length=5000)
    provenance_note_vi: str = Field(
        default="Nhập dữ liệu đơn vị quan sát phục vụ phân tích tác động",
        min_length=4,
        max_length=300,
    )


class RunCausalAnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sync_to_decision_proposal: bool = True


class CausalDiagnosticCheckItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    check_code: str
    label_vi: str
    status: Literal["PASS", "WARNING", "FAIL", "NOT_APPLICABLE"]
    metric_value: str | None = None
    detail_vi: str


class CausalDiagnosticsSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    temporal_leakage_passed: bool = True
    srm_p_value: str | None = None
    srm_passed: bool | None = None
    max_pre_covariate_smd: str | None = None
    max_weighted_smd: str | None = None
    covariate_balance_passed: bool | None = None
    overlap_in_bounds_pct: str | None = None
    ess_control: str | None = None
    ess_treatment: str | None = None
    overlap_passed: bool | None = None
    parallel_trends_p_value: str | None = None
    parallel_trends_passed: bool | None = None
    sutva_interference_status: Literal["SUTVA_CLEAN", "POTENTIAL_SPILLOVER_WARNING"] = "SUTVA_CLEAN"
    cuped_variance_reduction_pct: str | None = None
    achieved_power_pct: str | None = None
    exposed_rate_treatment_pct: str | None = None
    exposed_rate_control_pct: str | None = None
    late_complier_effect: str | None = None
    checks: list[CausalDiagnosticCheckItem] = Field(default_factory=list)


class SecondaryMetricEffectItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metric_code: OutcomeMetricType
    metric_label_vi: str
    unit: str
    control_mean: str
    treatment_mean: str
    point_estimate: str
    ci_lower: str
    ci_upper: str
    raw_p_value: str
    adjusted_p_value: str
    significant_after_mht: bool


class SubgroupCateItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    segment_key: str
    segment_label_vi: str
    control_count: int
    treatment_count: int
    point_estimate: str
    std_error: str
    ci_lower: str
    ci_upper: str
    raw_p_value: str
    adjusted_p_value: str
    significant_after_mht: bool


class PolicyCandidateItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_code: Literal["CONTROL_NONE", "BLANKET_ALL", "TARGETED_POSITIVE_SEGMENTS"]
    policy_label_vi: str
    treated_share_pct: str
    expected_net_gain_per_unit_vnd: str
    expected_total_net_gain_vnd: str
    is_recommended: bool


class SensitivityAndPolicySummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    e_value_point: str | None = None
    e_value_ci_bound: str | None = None
    tipping_point_bias_abs: str | None = None
    sensitivity_note_vi: str
    cost_deducted_total_vnd: str = "0"
    returns_deducted_total_vnd: str = "0"
    verified_profit_coverage_status: Literal["FULL_VERIFIED", "PARTIAL_OR_UNVERIFIED"] = "FULL_VERIFIED"
    recommended_policy_code: str = "CONTROL_NONE"
    recommended_policy_label_vi: str = "Giữ nguyên phương án nền"
    auto_execution_enabled: Literal[False] = False
    policies: list[PolicyCandidateItem] = Field(default_factory=list)


class CausalProtocolPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    protocol_id: str
    version_number: int
    estimand_type: EstimandType
    estimand_label_vi: str
    primary_outcome_metric: OutcomeMetricType
    primary_outcome_label_vi: str
    secondary_metrics: list[OutcomeMetricType]
    target_population_vi: str
    treatment_definition_vi: str
    control_definition_vi: str
    treatment_allocation_pct: str
    alpha: str
    power_target: str
    mde_abs_value: str | None = None
    baseline_mean_est: str | None = None
    baseline_std_est: str | None = None
    required_sample_per_arm: int | None = None
    multiple_testing_method: MultipleTestingMethod
    multiple_testing_label_vi: str
    pre_period_start: date
    pre_period_end: date
    post_period_start: date
    post_period_end: date
    assumptions_checklist_vi: list[str]
    change_note: str | None = None
    created_at: datetime


class CausalAnalysisRunPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    protocol_version_number: int
    estimator_method: EstimatorMethodType
    estimator_label_vi: str
    analysis_status: AnalysisStatusType
    analysis_status_label_vi: str
    uses_forecast_band_as_effect_ci: Literal[False] = False
    is_randomized_evidence: bool
    sample_size_control: int
    sample_size_treatment: int
    control_mean: str | None = None
    treatment_mean: str | None = None
    point_estimate: str | None = None
    std_error: str | None = None
    ci_level_pct: str
    ci_lower: str | None = None
    ci_upper: str | None = None
    raw_p_value: str | None = None
    adjusted_p_value: str | None = None
    significant_after_mht: bool = False
    relative_lift_pct: str | None = None
    outcome_unit: str
    diagnostics: CausalDiagnosticsSummary
    secondary_effects: list[SecondaryMetricEffectItem]
    heterogeneous_effects: list[SubgroupCateItem]
    policy_evaluation: SensitivityAndPolicySummary
    evaluated_snapshot_id: str | None = None
    summary_vi: str
    created_at: datetime


class CausalExperimentEventPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    event_type: str
    actor_display_name: str
    note_vi: str | None = None
    created_at: datetime


class CausalExperimentSummaryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    experiment_id: str
    experiment_code: str
    title: str
    hypothesis_vi: str
    study_design: StudyDesignType
    study_design_label_vi: str
    assignment_unit: AssignmentUnitType
    assignment_unit_label_vi: str
    status: ExperimentStatusType
    status_label_vi: str
    randomization_provenance: RandomizationProvenanceType
    provenance_label_vi: str
    data_classification: DataClassification
    is_demo: bool
    scope_mode: Literal["ALL_LOCATIONS", "SCOPED"]
    location_id: str | None = None
    location_label_vi: str
    category: str | None = None
    external_product_id: str | None = None
    linked_campaign_id: str | None = None
    linked_campaign_name: str | None = None
    linked_decision_proposal_id: str | None = None
    linked_decision_proposal_title: str | None = None
    current_protocol_version: int
    control_units_count: int
    treatment_units_count: int
    latest_run: CausalAnalysisRunPublic | None = None
    updated_at: datetime


class CausalExperimentDetailResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    experiment: CausalExperimentSummaryItem
    active_protocol: CausalProtocolPublic
    protocols: list[CausalProtocolPublic]
    analysis_runs: list[CausalAnalysisRunPublic]
    audit_events: list[CausalExperimentEventPublic]
    forecast_band_separation_note_vi: str


class ExperimentFilterOptionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    code: str
    label: str


class CausalOverviewSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    data_classification: DataClassification
    is_demo: bool
    currency: str = "VND"
    uses_forecast_band_as_effect_ci: Literal[False] = False
    total_studies_count: int
    randomized_studies_count: int
    observational_studies_count: int
    evaluated_studies_count: int
    significant_validated_count: int
    latest_measured_study_id: str | None = None
    latest_measured_title: str | None = None
    latest_study_design: StudyDesignType | None = None
    latest_study_design_label_vi: str | None = None
    latest_analysis_status: AnalysisStatusType | None = None
    latest_analysis_status_label_vi: str | None = None
    latest_outcome_unit: str | None = None
    latest_point_estimate: str | None = None
    latest_ci_level_pct: str | None = None
    latest_ci_lower: str | None = None
    latest_ci_upper: str | None = None
    latest_adjusted_p_value: str | None = None
    latest_is_randomized: bool = False
    methodology_note_vi: str


class CausalWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    data_classification: DataClassification
    is_demo: bool
    currency: str = "VND"
    active_snapshot_id: str | None = None
    can_view: bool
    can_manage: bool
    overview: CausalOverviewSummaryResponse
    experiments: list[CausalExperimentSummaryItem]
    locations: list[ExperimentFilterOptionItem]
    categories: list[str]
    products: list[ExperimentFilterOptionItem]
    campaigns: list[ExperimentFilterOptionItem]
    decision_proposals: list[ExperimentFilterOptionItem]
    methodology_guardrails_vi: list[str]
