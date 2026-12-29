"""Pydantic v2 contracts for Monte Carlo scenario simulation, cost-aware MILP stock/budget optimization,
risk-adjusted comparisons, grounded AI explanations, and closed-loop DecisionProposal linkage (SIMULATION-66).
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.data_pipeline.schemas import DataClassification
from app.modules.auth.schemas import UserRole
from app.modules.scenarios.schemas import (
    ScenarioAiExplanationPayload,
    ScenarioScopeFilters,
    ScenarioShareMode,
    ScenarioShareRecipientOption,
)

SimulationStudyKind = Literal["MONTE_CARLO_SCENARIO", "STOCK_BUDGET_OPTIMIZATION"]
SimulationObjectiveMetric = Literal[
    "REVENUE_VND",
    "GROSS_PROFIT_VND",
    "NET_CASH_BENEFIT_VND",
    "FILL_RATE_PCT",
]
DistributionFamily = Literal[
    "NORMAL_TRUNCATED",
    "LOGNORMAL",
    "TRIANGULAR",
    "EMPIRICAL_BOOTSTRAP",
]
RiskAversionProfile = Literal["RISK_NEUTRAL", "BALANCED", "CONSERVATIVE"]
FeasibilityStatus = Literal[
    "FEASIBLE",
    "INFEASIBLE_EMPTY_SET",
    "EMPTY_ELIGIBLE_CANDIDATES",
]
CostProvenanceStatus = Literal[
    "NOT_REQUIRED_REVENUE_ONLY",
    "VERIFIED_SYSTEM_COST",
    "MIXED_DECLARED_ASSUMPTION",
    "USER_DECLARED_ASSUMPTION",
    "MISSING_UNVERIFIED_COST",
]
AllocationLineEligibility = Literal[
    "ALLOCATED_OPTIMAL",
    "ZERO_ALLOCATION_FEASIBLE",
    "EXCLUDED_MISSING_INPUTS",
    "INFEASIBLE_BLOCKED",
]
HorizonDays = Literal[7, 14, 30]

Q2 = Decimal("0.01")
Q0 = Decimal("1")

RISK_AVERSION_LAMBDAS: dict[RiskAversionProfile, Decimal] = {
    "RISK_NEUTRAL": Decimal("0.00"),
    "BALANCED": Decimal("0.50"),
    "CONSERVATIVE": Decimal("1.00"),
}


def _clean_text(val: str | None) -> str | None:
    if val is None:
        return None
    cleaned = "".join(ch for ch in val if ch == "\t" or ch == "\n" or ord(ch) >= 32).strip()
    return cleaned or None


def _quantize_dec(
    val: Decimal | float | int | str,
    quantum: Decimal,
    label: str,
) -> Decimal:
    try:
        dec = val if isinstance(val, Decimal) else Decimal(str(val))
    except Exception as exc:
        raise ValueError(f"{label} không phải giá trị số hợp lệ.") from exc
    if not dec.is_finite():
        raise ValueError(f"{label} phải là số hữu hạn hợp lệ.")
    return dec.quantize(quantum, rounding=ROUND_HALF_UP)


class MonteCarloAssumptionsInput(BaseModel):
    """Explicit stochastic distribution, correlation, and seed parameters for Monte Carlo simulation."""

    model_config = ConfigDict(extra="forbid")

    random_seed: int = Field(default=42, ge=1, le=2_147_483_647)
    num_trials: int = Field(default=2000, ge=200, le=10_000)
    horizon_days: HorizonDays = 14
    objective_metric: SimulationObjectiveMetric = "REVENUE_VND"
    distribution_family: DistributionFamily = "NORMAL_TRUNCATED"

    base_price_change_pct: Decimal = Field(default=Decimal("0.00"))
    base_volume_change_pct: Decimal = Field(default=Decimal("0.00"))
    demand_volatility_pct: Decimal = Field(default=Decimal("15.00"))
    price_volatility_pct: Decimal = Field(default=Decimal("5.00"))
    cost_volatility_pct: Decimal = Field(default=Decimal("8.00"))
    lead_time_max_delay_days: int = Field(default=3, ge=0, le=30)

    corr_price_demand: Decimal = Field(default=Decimal("-0.35"))
    corr_cost_price: Decimal = Field(default=Decimal("0.25"))
    corr_demand_lead_time: Decimal = Field(default=Decimal("0.15"))

    target_threshold_value: Decimal | None = None
    declared_unit_cost_vnd: Decimal | None = None
    declared_lead_time_days: int | None = Field(default=None, ge=0, le=180)
    declared_promo_fixed_cost_vnd: Decimal = Field(default=Decimal("0"))
    linked_causal_experiment_id: str | None = Field(default=None, max_length=32)

    @field_validator("base_price_change_pct")
    @classmethod
    def _v_base_p(cls, v: Decimal) -> Decimal:
        d = _quantize_dec(v, Q2, "Mức đổi đơn giá cơ sở")
        if d < Decimal("-50.00") or d > Decimal("100.00"):
            raise ValueError("Mức đổi đơn giá cơ sở phải nằm trong khoảng -50,00% đến +100,00%.")
        return d

    @field_validator("base_volume_change_pct")
    @classmethod
    def _v_base_q(cls, v: Decimal) -> Decimal:
        d = _quantize_dec(v, Q2, "Mức đổi sản lượng cơ sở")
        if d < Decimal("-80.00") or d > Decimal("200.00"):
            raise ValueError("Mức đổi sản lượng cơ sở phải nằm trong khoảng -80,00% đến +200,00%.")
        return d

    @field_validator("demand_volatility_pct")
    @classmethod
    def _v_dem_vol(cls, v: Decimal) -> Decimal:
        d = _quantize_dec(v, Q2, "Độ biến động cầu")
        if d < Decimal("0.00") or d > Decimal("150.00"):
            raise ValueError("Độ biến động cầu phải nằm trong khoảng 0,00% đến 150,00%.")
        return d

    @field_validator("price_volatility_pct")
    @classmethod
    def _v_prc_vol(cls, v: Decimal) -> Decimal:
        d = _quantize_dec(v, Q2, "Độ biến động đơn giá thực thu")
        if d < Decimal("0.00") or d > Decimal("50.00"):
            raise ValueError("Độ biến động đơn giá thực thu phải nằm trong khoảng 0,00% đến 50,00%.")
        return d

    @field_validator("cost_volatility_pct")
    @classmethod
    def _v_cst_vol(cls, v: Decimal) -> Decimal:
        d = _quantize_dec(v, Q2, "Độ biến động giá vốn")
        if d < Decimal("0.00") or d > Decimal("80.00"):
            raise ValueError("Độ biến động giá vốn phải nằm trong khoảng 0,00% đến 80,00%.")
        return d

    @field_validator("corr_price_demand", "corr_cost_price", "corr_demand_lead_time")
    @classmethod
    def _v_corr(cls, v: Decimal) -> Decimal:
        d = _quantize_dec(v, Q2, "Hệ số tương quan")
        if d < Decimal("-0.95") or d > Decimal("0.95"):
            raise ValueError("Hệ số tương quan phải nằm trong khoảng -0,95 đến +0,95.")
        return d

    @field_validator("target_threshold_value")
    @classmethod
    def _v_thresh(cls, v: Decimal | None) -> Decimal | None:
        if v is None:
            return None
        d = _quantize_dec(v, Q2, "Ngưỡng mục tiêu đối chiếu")
        if d < Decimal("0"):
            raise ValueError("Ngưỡng mục tiêu đối chiếu không được âm.")
        return d

    @field_validator("declared_unit_cost_vnd")
    @classmethod
    def _v_decl_cost(cls, v: Decimal | None) -> Decimal | None:
        if v is None:
            return None
        d = _quantize_dec(v, Q0, "Đơn giá vốn giả định tự khai báo")
        if d < Decimal("0") or d > Decimal("500000000"):
            raise ValueError("Đơn giá vốn giả định phải nằm trong khoảng 0 đến 500.000.000 ₫.")
        return d

    @field_validator("declared_promo_fixed_cost_vnd")
    @classmethod
    def _v_promo_cost(cls, v: Decimal) -> Decimal:
        d = _quantize_dec(v, Q0, "Chi phí chương trình cố định")
        if d < Decimal("0") or d > Decimal("50000000000"):
            raise ValueError("Chi phí chương trình cố định không hợp lệ.")
        return d

    @field_validator("linked_causal_experiment_id")
    @classmethod
    def _v_exp_id(cls, v: str | None) -> str | None:
        return _clean_text(v)

    @model_validator(mode="after")
    def _validate_copula_matrix(self) -> MonteCarloAssumptionsInput:
        # 4x4 correlation matrix across [demand(0), price(1), cost(2), lead_time(3)]:
        # R01 = corr_price_demand, R12 = corr_cost_price, R03 = corr_demand_lead_time, others = 0.
        # Sylvester's criterion on principal minors:
        r01 = float(self.corr_price_demand)
        r12 = float(self.corr_cost_price)
        r03 = float(self.corr_demand_lead_time)
        minor3 = 1.0 - (r01 * r01) - (r12 * r12)
        det4 = (1.0 - r01 * r01 - r12 * r12) * (1.0 - r03 * r03) - (r03 * r03) * (r12 * r12 - 1.0 + 1.0)
        # Exact 4x4 determinant for edges (0,1)=r01, (1,2)=r12, (0,3)=r03 (a tree graph!):
        # Det of correlation matrix on a tree is 1 - r01^2 - r12^2 - r03^2 + r12^2 * r03^2!
        exact_det = 1.0 - (r01 * r01) - (r12 * r12) - (r03 * r03) + (r12 * r12) * (r03 * r03)
        _ = det4
        if minor3 <= 1e-5 or exact_det <= 1e-5:
            raise ValueError(
                "Tổ hợp hệ số tương quan không tạo thành ma trận xác định dương hợp lệ (tổng bình phương tương quan nối tiếp vượt ngưỡng 1,0)."
            )
        return self


class OptimizationDeclaredOverrideItem(BaseModel):
    """Explicit user-declared unit cost / lead-time / MOQ override stamped as USER_DECLARED_ASSUMPTION."""

    model_config = ConfigDict(extra="forbid")

    location_id: str | None = Field(default=None, max_length=40)
    external_product_id: str = Field(min_length=1, max_length=128)
    declared_unit_cost_vnd: Decimal | None = None
    declared_lead_time_days: int | None = Field(default=None, ge=0, le=180)
    declared_moq_units: int = Field(default=1, ge=1, le=100_000)
    declared_order_multiple_units: int = Field(default=1, ge=1, le=10_000)

    @field_validator("location_id")
    @classmethod
    def _v_loc(cls, v: str | None) -> str | None:
        return _clean_text(v)

    @field_validator("external_product_id")
    @classmethod
    def _v_pid(cls, v: str) -> str:
        cleaned = _clean_text(v)
        if not cleaned:
            raise ValueError("Mã sản phẩm khai báo giả định không được để trống.")
        return cleaned

    @field_validator("declared_unit_cost_vnd")
    @classmethod
    def _v_cost(cls, v: Decimal | None) -> Decimal | None:
        if v is None:
            return None
        d = _quantize_dec(v, Q0, "Đơn giá vốn khai báo")
        if d <= Decimal("0") or d > Decimal("500000000"):
            raise ValueError("Đơn giá vốn khai báo phải lớn hơn 0 ₫.")
        return d


class OptimizationAssumptionsInput(BaseModel):
    """Cost-aware stock, budget, capacity, and multi-objective MILP optimization parameters."""

    model_config = ConfigDict(extra="forbid")

    random_seed: int = Field(default=42, ge=1, le=2_147_483_647)
    num_trials: int = Field(default=1000, ge=200, le=5_000)
    horizon_days: HorizonDays = 14

    budget_cap_vnd: Decimal = Field(default=Decimal("50000000"))
    max_total_units_capacity: int | None = Field(default=None, ge=1, le=10_000_000)
    max_units_per_location: int | None = Field(default=None, ge=1, le=5_000_000)

    allow_internal_transfer: bool = True
    transfer_unit_cost_vnd: Decimal = Field(default=Decimal("1500"))
    holding_cost_pct_of_unit_cost: Decimal = Field(default=Decimal("2.00"))
    stockout_penalty_pct_of_margin: Decimal = Field(default=Decimal("30.00"))
    mandatory_min_fill_rate_pct: Decimal | None = None

    weight_expected_profit: Decimal = Field(default=Decimal("0.55"))
    weight_service_fill: Decimal = Field(default=Decimal("0.30"))
    weight_downside_risk: Decimal = Field(default=Decimal("0.15"))
    risk_aversion_profile: RiskAversionProfile = "BALANCED"
    demand_volatility_pct: Decimal = Field(default=Decimal("15.00"))
    lead_time_max_delay_days: int = Field(default=2, ge=0, le=30)

    declared_overrides: list[OptimizationDeclaredOverrideItem] = Field(
        default_factory=list,
        max_length=200,
    )

    @field_validator("budget_cap_vnd")
    @classmethod
    def _v_bcap(cls, v: Decimal) -> Decimal:
        d = _quantize_dec(v, Q0, "Trần ngân sách tối ưu")
        if d < Decimal("0") or d > Decimal("500000000000"):
            raise ValueError("Trần ngân sách phải nằm trong khoảng 0 đến 500.000.000.000 ₫.")
        return d

    @field_validator("transfer_unit_cost_vnd")
    @classmethod
    def _v_tcost(cls, v: Decimal) -> Decimal:
        d = _quantize_dec(v, Q0, "Chi phí vận chuyển nội bộ đơn vị")
        if d < Decimal("0") or d > Decimal("10000000"):
            raise ValueError("Chi phí vận chuyển nội bộ đơn vị không hợp lệ.")
        return d

    @field_validator("holding_cost_pct_of_unit_cost")
    @classmethod
    def _v_hcost(cls, v: Decimal) -> Decimal:
        d = _quantize_dec(v, Q2, "Tỷ lệ chi phí lưu kho")
        if d < Decimal("0.00") or d > Decimal("50.00"):
            raise ValueError("Tỷ lệ chi phí lưu kho phải nằm trong khoảng 0,00% đến 50,00%.")
        return d

    @field_validator("stockout_penalty_pct_of_margin")
    @classmethod
    def _v_scost(cls, v: Decimal) -> Decimal:
        d = _quantize_dec(v, Q2, "Hệ số chi phí thiếu hàng")
        if d < Decimal("0.00") or d > Decimal("200.00"):
            raise ValueError("Hệ số chi phí thiếu hàng phải nằm trong khoảng 0,00% đến 200,00%.")
        return d

    @field_validator("mandatory_min_fill_rate_pct")
    @classmethod
    def _v_mfill(cls, v: Decimal | None) -> Decimal | None:
        if v is None:
            return None
        d = _quantize_dec(v, Q2, "Ngưỡng tỷ lệ đáp ứng tối thiểu bắt buộc")
        if d <= Decimal("0.00") or d > Decimal("100.00"):
            raise ValueError("Ngưỡng tỷ lệ đáp ứng tối thiểu bắt buộc phải nằm trong khoảng 0,01% đến 100,00%.")
        return d

    @field_validator("weight_expected_profit", "weight_service_fill", "weight_downside_risk")
    @classmethod
    def _v_weights(cls, v: Decimal) -> Decimal:
        d = _quantize_dec(v, Q2, "Trọng số mục tiêu")
        if d < Decimal("0.00") or d > Decimal("1.00"):
            raise ValueError("Trọng số mục tiêu phải nằm trong khoảng 0,00 đến 1,00.")
        return d

    @field_validator("demand_volatility_pct")
    @classmethod
    def _v_dvol(cls, v: Decimal) -> Decimal:
        d = _quantize_dec(v, Q2, "Độ biến động cầu")
        if d < Decimal("0.00") or d > Decimal("150.00"):
            raise ValueError("Độ biến động cầu phải nằm trong khoảng 0,00% đến 150,00%.")
        return d

    @model_validator(mode="after")
    def _validate_positive_weights(self) -> OptimizationAssumptionsInput:
        total = self.weight_expected_profit + self.weight_service_fill + self.weight_downside_risk
        if total <= Decimal("0.00"):
            raise ValueError("Tổng trọng số của các mục tiêu tối ưu phải lớn hơn 0.")
        return self


class SeparatedActualBaseline(BaseModel):
    """Frozen historical Actual metrics strictly separated from Simulated outputs."""

    model_config = ConfigDict(extra="forbid")

    is_actual_observed: Literal[True] = True
    currency: str = "VND"
    period_start: date | None = None
    period_end: date | None = None
    observed_days: int
    actual_revenue_vnd: int
    actual_orders: int
    actual_units: int
    actual_daily_revenue_vnd: int
    actual_daily_units: float
    actual_avg_unit_price_vnd: int | None = None
    verified_unit_cost_vnd: int | None = None
    verified_gross_profit_vnd: int | None = None
    cost_coverage_status: CostProvenanceStatus
    supplier_lead_time_days: int | None = None
    current_inventory_position_units: int | None = None


class SimulatedRiskSummary(BaseModel):
    """Stochastic simulation / optimization distribution & risk metrics (never mixed with Actual)."""

    model_config = ConfigDict(extra="forbid")

    is_simulated_output: Literal[True] = True
    actual_and_simulated_mixed: Literal[False] = False
    objective_metric: SimulationObjectiveMetric
    objective_label_vi: str
    unit_code: Literal["VND", "PCT"]
    random_seed: int
    num_trials: int
    horizon_days: int
    distribution_family: DistributionFamily
    empirical_bootstrap_used: bool = False
    cost_provenance_status: CostProvenanceStatus

    reference_actual_horizon_value: float
    mean_value: float
    std_dev_value: float
    p05_var95_value: float
    p10_value: float
    p25_value: float
    p50_median_value: float
    p75_value: float
    p90_value: float
    p95_best_value: float
    cvar95_expected_shortfall_value: float

    downside_prob_vs_reference_pct: float
    threshold_value: float | None = None
    threshold_attainment_prob_pct: float | None = None
    expected_stockout_prob_pct: float | None = None
    expected_unfulfilled_units: float | None = None

    risk_adjusted_neutral: float
    risk_adjusted_balanced: float
    risk_adjusted_conservative: float

    causal_anchor_label_vi: str | None = None
    correlation_disclosure_vi: str
    probability_disclosure_vi: str


class HistogramBinItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bin_index: int
    bin_label_vi: str
    lower_bound: float
    upper_bound: float
    trial_count: int
    share_pct: float
    is_tail_risk_bin: bool = False


class TornadoSensitivityItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    driver_code: str
    driver_label_vi: str
    low_input_label_vi: str
    high_input_label_vi: str
    low_case_outcome: float
    base_case_outcome: float
    high_case_outcome: float
    swing_abs: float
    spearman_rank_corr: float
    variance_share_pct: float


class ConstraintVerificationReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    feasibility_status: FeasibilityStatus
    all_constraints_satisfied: bool
    non_negative_quantities_verified: bool
    budget_cap_verified: bool
    capacity_cap_verified: bool
    moq_and_multiples_verified: bool
    donor_surplus_verified: bool
    mandatory_fill_floor_verified: bool

    eligible_candidates_count: int = 0
    excluded_missing_inputs_count: int = 0
    budget_cap_vnd: int | None = None
    allocated_budget_vnd: int = 0
    remaining_budget_vnd: int | None = None
    max_total_units_capacity: int | None = None
    allocated_total_units: int = 0
    achieved_expected_fill_rate_pct: float | None = None
    mandatory_min_fill_rate_pct: float | None = None
    minimum_budget_for_floor_vnd: int | None = None
    minimum_capacity_for_floor_units: int | None = None
    infeasibility_reasons_vi: list[str] = Field(default_factory=list)


class PolicyBenchmarkItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_code: Literal[
        "DO_NOTHING_BASELINE",
        "SIMPLE_SHORTAGE_PRIORITY_POLICY",
        "MILP_MULTI_OBJECTIVE_OPTIMIZED",
    ]
    policy_label_vi: str
    allocated_budget_vnd: int
    total_buy_base_units: int
    total_transfer_base_units: int
    expected_net_benefit_vnd: int
    p05_var95_net_benefit_vnd: int
    cvar95_net_benefit_vnd: int
    expected_fill_rate_pct: float
    stockout_prob_pct: float
    risk_adjusted_utility_vnd: int
    is_recommended: bool = False
    recommendation_note_vi: str


class OptimizationAllocationLineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    line_order: int
    location_id: str
    location_name: str
    external_product_id: str
    product_name: str
    category: str
    base_unit: str

    eligibility_status: AllocationLineEligibility
    cost_provenance: Literal["VERIFIED_SYSTEM_COST", "USER_DECLARED_ASSUMPTION", "MISSING"]
    lead_time_provenance: Literal["SUPPLIER_TERM", "USER_DECLARED_ASSUMPTION", "MISSING"]

    inventory_position_qty: int
    expected_demand_units: float
    lead_time_days: int | None = None
    unit_selling_price_vnd: int
    unit_cost_base_vnd: int | None = None
    moq_base_units: int | None = None
    order_multiple_base_units: int | None = None

    recommended_transfer_qty: int
    recommended_buy_base_qty: int
    recommended_promo_budget_vnd: int = 0
    allocated_spend_vnd: int
    expected_net_benefit_vnd: int
    simulated_fill_rate_pct: float
    simulated_stockout_prob_pct: float

    simple_policy_buy_base_qty: int
    simple_policy_net_benefit_vnd: int
    blocking_or_note_vi: str | None = None


class MonteCarloPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filters: ScenarioScopeFilters = Field(default_factory=ScenarioScopeFilters)
    assumptions: MonteCarloAssumptionsInput = Field(default_factory=MonteCarloAssumptionsInput)


class MonteCarloPreviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    study_kind: Literal["MONTE_CARLO_SCENARIO"] = "MONTE_CARLO_SCENARIO"
    pinned_snapshot_id: str | None = None
    pinned_gold_run_id: str | None = None
    pinned_source_fingerprint: str | None = None
    data_classification: DataClassification = "DEMO_SYNTHETIC_DATA"
    scope_summary_vi: str
    filters: ScenarioScopeFilters
    assumptions: MonteCarloAssumptionsInput
    actual_baseline: SeparatedActualBaseline
    simulated_risk: SimulatedRiskSummary
    histogram_bins: list[HistogramBinItem]
    tornado_sensitivity: list[TornadoSensitivityItem]
    constraint_verification: ConstraintVerificationReport
    auto_execution_enabled: Literal[False] = False
    operational_write_executed: Literal[False] = False


class OptimizationPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filters: ScenarioScopeFilters = Field(default_factory=ScenarioScopeFilters)
    assumptions: OptimizationAssumptionsInput = Field(default_factory=OptimizationAssumptionsInput)


class OptimizationPreviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    study_kind: Literal["STOCK_BUDGET_OPTIMIZATION"] = "STOCK_BUDGET_OPTIMIZATION"
    pinned_snapshot_id: str | None = None
    pinned_gold_run_id: str | None = None
    pinned_source_fingerprint: str | None = None
    data_classification: DataClassification = "DEMO_SYNTHETIC_DATA"
    scope_summary_vi: str
    filters: ScenarioScopeFilters
    assumptions: OptimizationAssumptionsInput
    actual_baseline: SeparatedActualBaseline
    simulated_risk: SimulatedRiskSummary
    histogram_bins: list[HistogramBinItem]
    tornado_sensitivity: list[TornadoSensitivityItem]
    constraint_verification: ConstraintVerificationReport
    policy_benchmarks: list[PolicyBenchmarkItem]
    allocation_lines: list[OptimizationAllocationLineItem]
    recommended_policy_code: str
    auto_execution_enabled: Literal[False] = False
    operational_write_executed: Literal[False] = False


class ClosedLoopLinkageSummary(BaseModel):
    """Explicit 4-stage link: Overview -> Scenario/Simulation -> DecisionProposal -> Outcome."""

    model_config = ConfigDict(extra="forbid")

    overview_href: str = "/dashboard"
    scenario_study_href: str
    linked_proposal_id: str | None = None
    linked_proposal_code: str | None = None
    linked_proposal_status: str | None = None
    linked_proposal_href: str | None = None
    linked_outcome_verdict: str | None = None
    linked_outcome_href: str | None = None
    linked_causal_experiment_id: str | None = None
    linked_causal_href: str | None = None
    separation_note_vi: str = (
        "Số liệu Thực tế kỳ nền và Kết quả Mô phỏng giả định được tách riêng hoàn toàn; "
        "phương án không tự thực thi mà chuyển sang Đề xuất phê duyệt và Theo dõi kết quả."
    )


class CreateSimulationStudyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=500)
    study_kind: SimulationStudyKind
    filters: ScenarioScopeFilters = Field(default_factory=ScenarioScopeFilters)
    monte_carlo_assumptions: MonteCarloAssumptionsInput | None = None
    optimization_assumptions: OptimizationAssumptionsInput | None = None
    linked_scenario_id: str | None = Field(default=None, max_length=32)
    pin_to_overview: bool = False
    change_note: str | None = Field(default=None, max_length=300)

    @field_validator("title")
    @classmethod
    def _v_title(cls, v: str) -> str:
        cleaned = _clean_text(v)
        if not cleaned or len(cleaned) < 2:
            raise ValueError("Tên phương án cần dài ít nhất 2 ký tự.")
        return cleaned

    @field_validator("description", "linked_scenario_id", "change_note")
    @classmethod
    def _v_opts(cls, v: str | None) -> str | None:
        return _clean_text(v)

    @model_validator(mode="after")
    def _v_kind_payload(self) -> CreateSimulationStudyRequest:
        if self.study_kind == "MONTE_CARLO_SCENARIO" and self.monte_carlo_assumptions is None:
            self.monte_carlo_assumptions = MonteCarloAssumptionsInput()
        if self.study_kind == "STOCK_BUDGET_OPTIMIZATION" and self.optimization_assumptions is None:
            self.optimization_assumptions = OptimizationAssumptionsInput()
        return self


class UpdateSimulationStudyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=500)
    filters: ScenarioScopeFilters | None = None
    monte_carlo_assumptions: MonteCarloAssumptionsInput | None = None
    optimization_assumptions: OptimizationAssumptionsInput | None = None
    pin_to_overview: bool | None = None
    rebind_to_active_snapshot: bool = False
    change_note: str | None = Field(default=None, max_length=300)

    @field_validator("title")
    @classmethod
    def _v_title_opt(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = _clean_text(v)
        if not cleaned or len(cleaned) < 2:
            raise ValueError("Tên phương án cần dài ít nhất 2 ký tự.")
        return cleaned

    @field_validator("description", "change_note")
    @classmethod
    def _v_note_opt(cls, v: str | None) -> str | None:
        return _clean_text(v)


class SimulationStudySummaryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    study_id: str
    study_code: str
    title: str
    description: str | None = None
    study_kind: SimulationStudyKind
    objective_metric: SimulationObjectiveMetric
    objective_label_vi: str
    unit_code: Literal["VND", "PCT"]
    feasibility_status: FeasibilityStatus
    cost_provenance_status: CostProvenanceStatus
    owner_user_id: int
    owner_username: str | None = None
    is_owner: bool
    can_edit: bool
    can_share: bool
    share_mode: ScenarioShareMode
    shared_roles: list[UserRole]
    shared_user_ids: list[int]
    scope_mode: Literal["ALL_LOCATIONS", "SCOPED"]
    location_id: str | None = None
    scope_summary_vi: str
    pinned_snapshot_id: str | None = None
    is_snapshot_stale: bool = False
    is_pinned_to_overview: bool = False
    current_version: int
    random_seed: int
    num_trials: int
    actual_reference_value: float
    expected_outcome_value: float
    p05_var95_value: float
    p95_best_value: float
    cvar95_value: float
    downside_prob_pct: float
    risk_adjusted_score_balanced: float
    budget_cap_vnd: int | None = None
    allocated_budget_vnd: int = 0
    closed_loop: ClosedLoopLinkageSummary
    auto_execution_enabled: Literal[False] = False
    created_at: datetime
    updated_at: datetime


class SimulationStudyVersionDetail(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: str
    version_number: int
    pinned_snapshot_id: str | None = None
    random_seed: int
    num_trials: int
    filters: ScenarioScopeFilters
    monte_carlo_assumptions: MonteCarloAssumptionsInput | None = None
    optimization_assumptions: OptimizationAssumptionsInput | None = None
    actual_baseline: SeparatedActualBaseline
    simulated_risk: SimulatedRiskSummary
    histogram_bins: list[HistogramBinItem]
    tornado_sensitivity: list[TornadoSensitivityItem]
    constraint_verification: ConstraintVerificationReport
    policy_benchmarks: list[PolicyBenchmarkItem]
    allocation_lines: list[OptimizationAllocationLineItem]
    ai_explanation: ScenarioAiExplanationPayload | None = None
    change_note: str | None = None
    created_by_username: str | None = None
    created_at: datetime


class SimulationAuditEventItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    version_number: int
    event_type: str
    actor_username: str | None = None
    note_vi: str | None = None
    created_at: datetime


class SimulationStudyDetailResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    study: SimulationStudySummaryItem
    active_version: SimulationStudyVersionDetail
    versions: list[SimulationStudyVersionDetail]
    audit_events: list[SimulationAuditEventItem]
    auto_execution_enabled: Literal[False] = False
    operational_write_executed: Literal[False] = False


class CandidateReadinessOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_name: str
    external_product_id: str
    product_name: str
    category: str
    base_unit: str
    inventory_position_qty: int
    unit_selling_price_vnd: int
    verified_unit_cost_vnd: int | None = None
    supplier_lead_time_days: int | None = None
    moq_base_units: int | None = None
    order_multiple_base_units: int | None = None
    ready_without_override: bool
    missing_reason_vi: str | None = None


class SimulationComparisonRowItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    study: SimulationStudySummaryItem
    risk_adjusted_utility: float
    rank_order: int
    is_recommended: bool = False
    rationale_vi: str


class SimulationComparisonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    study_ids: list[str] = Field(min_length=2, max_length=4)
    risk_aversion_profile: RiskAversionProfile = "BALANCED"
    save_comparison: bool = False
    comparison_title: str | None = Field(default=None, max_length=180)

    @field_validator("comparison_title")
    @classmethod
    def _v_ctitle(cls, v: str | None) -> str | None:
        return _clean_text(v)

    @model_validator(mode="after")
    def _v_unique_ids(self) -> SimulationComparisonRequest:
        cleaned = [s.strip() for s in self.study_ids if s and s.strip()]
        if len(set(cleaned)) < 2:
            raise ValueError("Cần chọn tối thiểu 2 phương án khác nhau để so sánh điều chỉnh rủi ro.")
        self.study_ids = cleaned
        if self.save_comparison and not self.comparison_title:
            self.comparison_title = "Bảng đối chiếu phương án điều chỉnh rủi ro"
        return self


class SimulationComparisonResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    comparison_id: str | None = None
    title: str
    risk_aversion_profile: RiskAversionProfile
    risk_aversion_lambda: float
    recommended_study_id: str | None = None
    recommended_summary_vi: str
    cross_snapshot_warning: bool = False
    cross_scope_warning: bool = False
    cross_metric_warning: bool = False
    unverified_cost_override_warning: bool = False
    warnings_vi: list[str] = Field(default_factory=list)
    items: list[SimulationComparisonRowItem]
    ai_explanation: ScenarioAiExplanationPayload | None = None
    created_at: datetime | None = None


class ProposeSimulationDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposal_title: str | None = Field(default=None, max_length=160)
    assignee_user_id: int | None = Field(default=None, ge=1)
    due_date: date | None = None
    submit_immediately: bool = True
    idempotency_key: str | None = Field(default=None, max_length=80)

    @field_validator("proposal_title", "idempotency_key")
    @classmethod
    def _v_prop_txt(cls, v: str | None) -> str | None:
        return _clean_text(v)


class ProposeSimulationDecisionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    study_id: str
    proposal_id: str
    proposal_code: str
    proposal_status: str
    proposal_href: str
    outcome_href: str
    idempotent_replay: bool = False
    auto_execution_enabled: Literal[False] = False
    operational_write_executed: Literal[False] = False
    message_vi: str


class ExplainSimulationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    study_id: str | None = Field(default=None, max_length=32)
    comparison_id: str | None = Field(default=None, max_length=32)
    focus_question: str | None = Field(default=None, max_length=400)

    @field_validator("study_id", "comparison_id", "focus_question")
    @classmethod
    def _v_exp_fields(cls, v: str | None) -> str | None:
        return _clean_text(v)

    @model_validator(mode="after")
    def _v_target_present(self) -> ExplainSimulationRequest:
        if not self.study_id and not self.comparison_id:
            raise ValueError("Cần chỉ định mã phương án mô phỏng hoặc mã bảng so sánh để giải thích.")
        return self


class SimulationExplainResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    study_id: str | None = None
    comparison_id: str | None = None
    persisted: bool = False
    explanation: ScenarioAiExplanationPayload
    disclaimer_vi: str


class SimulationWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    can_simulate: bool
    can_share: bool
    can_propose_decision: bool
    can_use_ai_explain: bool
    active_snapshot_id: str | None = None
    candidates_readiness: list[CandidateReadinessOption]
    causal_experiment_options: list[dict[str, str]]
    share_recipients: list[ScenarioShareRecipientOption]
    studies: list[SimulationStudySummaryItem]
    saved_comparisons: list[SimulationComparisonResponse]
    # Plans shared with this person but left out because their results are profit figures
    cost_restricted_studies_count: int = 0


class SimulationOverviewSummaryResponse(BaseModel):
    """0-LLM-call Dashboard Overview summary strictly separating Actual vs Simulated and linking the 4-stage loop."""

    model_config = ConfigDict(extra="forbid")

    has_active_study: bool
    total_studies_count: int = 0
    feasible_optimizations_count: int = 0
    linked_proposals_count: int = 0
    evaluated_outcomes_count: int = 0
    featured_study: SimulationStudySummaryItem | None = None
    actual_vs_simulated_banner_vi: str
    closed_loop: ClosedLoopLinkageSummary
