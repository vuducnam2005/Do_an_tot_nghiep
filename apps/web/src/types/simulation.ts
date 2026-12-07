import type { UserRole } from "@/types/auth";
import type { DataMode } from "@/types/dashboard";
import type {
  ScenarioAiExplanationPayload,
  ScenarioScopeFilters,
  ScenarioShareMode,
  ScenarioShareRecipientOption,
  ShareScenarioPayload,
} from "@/types/scenarios";

export type SimulationStudyKind =
  | "MONTE_CARLO_SCENARIO"
  | "STOCK_BUDGET_OPTIMIZATION";

export type SimulationObjectiveMetric =
  | "REVENUE_VND"
  | "GROSS_PROFIT_VND"
  | "NET_CASH_BENEFIT_VND"
  | "FILL_RATE_PCT";

export type DistributionFamily =
  | "NORMAL_TRUNCATED"
  | "LOGNORMAL"
  | "TRIANGULAR"
  | "EMPIRICAL_BOOTSTRAP";

export type RiskAversionProfile =
  | "RISK_NEUTRAL"
  | "BALANCED"
  | "CONSERVATIVE";

export type FeasibilityStatus =
  | "FEASIBLE"
  | "INFEASIBLE_EMPTY_SET"
  | "EMPTY_ELIGIBLE_CANDIDATES";

export type CostProvenanceStatus =
  | "NOT_REQUIRED_REVENUE_ONLY"
  | "VERIFIED_SYSTEM_COST"
  | "MIXED_DECLARED_ASSUMPTION"
  | "USER_DECLARED_ASSUMPTION"
  | "MISSING_UNVERIFIED_COST";

export type AllocationLineEligibility =
  | "ALLOCATED_OPTIMAL"
  | "ZERO_ALLOCATION_FEASIBLE"
  | "EXCLUDED_MISSING_INPUTS"
  | "INFEASIBLE_BLOCKED";

export type SimulationHorizonDays = 7 | 14 | 30;

export interface MonteCarloAssumptionsInput {
  random_seed: number;
  num_trials: number;
  horizon_days: SimulationHorizonDays;
  objective_metric: SimulationObjectiveMetric;
  distribution_family: DistributionFamily;
  base_price_change_pct: number | string;
  base_volume_change_pct: number | string;
  demand_volatility_pct: number | string;
  price_volatility_pct: number | string;
  cost_volatility_pct: number | string;
  lead_time_max_delay_days: number;
  corr_price_demand: number | string;
  corr_cost_price: number | string;
  corr_demand_lead_time: number | string;
  target_threshold_value?: number | string | null;
  declared_unit_cost_vnd?: number | string | null;
  declared_lead_time_days?: number | null;
  declared_promo_fixed_cost_vnd?: number | string;
  linked_causal_experiment_id?: string | null;
}

export interface OptimizationDeclaredOverrideItem {
  location_id?: string | null;
  external_product_id: string;
  declared_unit_cost_vnd?: number | string | null;
  declared_lead_time_days?: number | null;
  declared_moq_units: number;
  declared_order_multiple_units: number;
}

export interface OptimizationAssumptionsInput {
  random_seed: number;
  num_trials: number;
  horizon_days: SimulationHorizonDays;
  budget_cap_vnd: number | string;
  max_total_units_capacity?: number | null;
  max_units_per_location?: number | null;
  allow_internal_transfer: boolean;
  transfer_unit_cost_vnd: number | string;
  holding_cost_pct_of_unit_cost: number | string;
  stockout_penalty_pct_of_margin: number | string;
  mandatory_min_fill_rate_pct?: number | string | null;
  weight_expected_profit: number | string;
  weight_service_fill: number | string;
  weight_downside_risk: number | string;
  risk_aversion_profile: RiskAversionProfile;
  demand_volatility_pct: number | string;
  lead_time_max_delay_days?: number;
  declared_overrides: OptimizationDeclaredOverrideItem[];
}

export interface SeparatedActualBaseline {
  is_actual_observed: true;
  currency: string;
  period_start: string | null;
  period_end: string | null;
  observed_days: number;
  actual_revenue_vnd: number;
  actual_orders: number;
  actual_units: number;
  actual_daily_revenue_vnd: number;
  actual_daily_units: number;
  actual_avg_unit_price_vnd: number | null;
  verified_unit_cost_vnd: number | null;
  verified_gross_profit_vnd: number | null;
  cost_coverage_status: CostProvenanceStatus;
  supplier_lead_time_days: number | null;
  current_inventory_position_units: number | null;
}

export interface SimulatedRiskSummary {
  is_simulated_output: true;
  actual_and_simulated_mixed: false;
  objective_metric: SimulationObjectiveMetric;
  objective_label_vi: string;
  unit_code: "VND" | "PCT";
  random_seed: number;
  num_trials: number;
  horizon_days: number;
  distribution_family: DistributionFamily;
  empirical_bootstrap_used: boolean;
  cost_provenance_status: CostProvenanceStatus;
  reference_actual_horizon_value: number;
  mean_value: number;
  std_dev_value: number;
  p05_var95_value: number;
  p10_value: number;
  p25_value: number;
  p50_median_value: number;
  p75_value: number;
  p90_value: number;
  p95_best_value: number;
  cvar95_expected_shortfall_value: number;
  downside_prob_vs_reference_pct: number;
  threshold_value: number | null;
  threshold_attainment_prob_pct: number | null;
  expected_stockout_prob_pct: number | null;
  expected_unfulfilled_units: number | null;
  risk_adjusted_neutral: number;
  risk_adjusted_balanced: number;
  risk_adjusted_conservative: number;
  causal_anchor_label_vi: string | null;
  correlation_disclosure_vi: string;
  probability_disclosure_vi: string;
}

export interface HistogramBinItem {
  bin_index: number;
  bin_label_vi: string;
  lower_bound: number;
  upper_bound: number;
  trial_count: number;
  share_pct: number;
  is_tail_risk_bin: boolean;
}

export interface TornadoSensitivityItem {
  driver_code: string;
  driver_label_vi: string;
  low_input_label_vi: string;
  high_input_label_vi: string;
  low_case_outcome: number;
  base_case_outcome: number;
  high_case_outcome: number;
  swing_abs: number;
  spearman_rank_corr: number;
  variance_share_pct: number;
}

export interface ConstraintVerificationReport {
  feasibility_status: FeasibilityStatus;
  all_constraints_satisfied: boolean;
  non_negative_quantities_verified: boolean;
  budget_cap_verified: boolean;
  capacity_cap_verified: boolean;
  moq_and_multiples_verified: boolean;
  donor_surplus_verified: boolean;
  mandatory_fill_floor_verified: boolean;
  eligible_candidates_count: number;
  excluded_missing_inputs_count: number;
  budget_cap_vnd: number | null;
  allocated_budget_vnd: number;
  remaining_budget_vnd: number | null;
  max_total_units_capacity: number | null;
  allocated_total_units: number;
  achieved_expected_fill_rate_pct: number | null;
  mandatory_min_fill_rate_pct: number | null;
  minimum_budget_for_floor_vnd: number | null;
  minimum_capacity_for_floor_units: number | null;
  infeasibility_reasons_vi: string[];
}

export interface PolicyBenchmarkItem {
  policy_code:
    | "DO_NOTHING_BASELINE"
    | "SIMPLE_SHORTAGE_PRIORITY_POLICY"
    | "MILP_MULTI_OBJECTIVE_OPTIMIZED";
  policy_label_vi: string;
  allocated_budget_vnd: number;
  total_buy_base_units: number;
  total_transfer_base_units: number;
  expected_net_benefit_vnd: number;
  p05_var95_net_benefit_vnd: number;
  cvar95_net_benefit_vnd: number;
  expected_fill_rate_pct: number;
  stockout_prob_pct: number;
  risk_adjusted_utility_vnd: number;
  is_recommended: boolean;
  recommendation_note_vi: string;
}

export interface OptimizationAllocationLineItem {
  line_order: number;
  location_id: string;
  location_name: string;
  external_product_id: string;
  product_name: string;
  category: string;
  base_unit: string;
  eligibility_status: AllocationLineEligibility;
  cost_provenance: "VERIFIED_SYSTEM_COST" | "USER_DECLARED_ASSUMPTION" | "MISSING";
  lead_time_provenance: "SUPPLIER_TERM" | "USER_DECLARED_ASSUMPTION" | "MISSING";
  inventory_position_qty: number;
  expected_demand_units: number;
  lead_time_days: number | null;
  unit_selling_price_vnd: number;
  unit_cost_base_vnd: number | null;
  moq_base_units: number | null;
  order_multiple_base_units: number | null;
  recommended_transfer_qty: number;
  recommended_buy_base_qty: number;
  recommended_promo_budget_vnd: number;
  allocated_spend_vnd: number;
  expected_net_benefit_vnd: number;
  simulated_fill_rate_pct: number;
  simulated_stockout_prob_pct: number;
  simple_policy_buy_base_qty: number;
  simple_policy_net_benefit_vnd: number;
  blocking_or_note_vi: string | null;
}

export interface MonteCarloPreviewPayload {
  filters: ScenarioScopeFilters;
  assumptions: MonteCarloAssumptionsInput;
}

export interface MonteCarloPreviewResponse {
  study_kind: "MONTE_CARLO_SCENARIO";
  pinned_snapshot_id: string | null;
  pinned_gold_run_id: string | null;
  pinned_source_fingerprint: string | null;
  data_classification: DataMode;
  scope_summary_vi: string;
  filters: ScenarioScopeFilters;
  assumptions: MonteCarloAssumptionsInput;
  actual_baseline: SeparatedActualBaseline;
  simulated_risk: SimulatedRiskSummary;
  histogram_bins: HistogramBinItem[];
  tornado_sensitivity: TornadoSensitivityItem[];
  constraint_verification: ConstraintVerificationReport;
  auto_execution_enabled: false;
  operational_write_executed: false;
}

export interface OptimizationPreviewPayload {
  filters: ScenarioScopeFilters;
  assumptions: OptimizationAssumptionsInput;
}

export interface OptimizationPreviewResponse {
  study_kind: "STOCK_BUDGET_OPTIMIZATION";
  pinned_snapshot_id: string | null;
  pinned_gold_run_id: string | null;
  pinned_source_fingerprint: string | null;
  data_classification: DataMode;
  scope_summary_vi: string;
  filters: ScenarioScopeFilters;
  assumptions: OptimizationAssumptionsInput;
  actual_baseline: SeparatedActualBaseline;
  simulated_risk: SimulatedRiskSummary;
  histogram_bins: HistogramBinItem[];
  tornado_sensitivity: TornadoSensitivityItem[];
  constraint_verification: ConstraintVerificationReport;
  policy_benchmarks: PolicyBenchmarkItem[];
  allocation_lines: OptimizationAllocationLineItem[];
  recommended_policy_code: string;
  auto_execution_enabled: false;
  operational_write_executed: false;
}

export interface ClosedLoopLinkageSummary {
  overview_href: string;
  scenario_study_href: string;
  linked_proposal_id: string | null;
  linked_proposal_code: string | null;
  linked_proposal_status: string | null;
  linked_proposal_href: string | null;
  linked_outcome_verdict: string | null;
  linked_outcome_href: string | null;
  linked_causal_experiment_id: string | null;
  linked_causal_href: string | null;
  separation_note_vi: string;
}

export interface CreateSimulationStudyPayload {
  title: string;
  description?: string | null;
  study_kind: SimulationStudyKind;
  filters: ScenarioScopeFilters;
  monte_carlo_assumptions?: MonteCarloAssumptionsInput | null;
  optimization_assumptions?: OptimizationAssumptionsInput | null;
  linked_scenario_id?: string | null;
  pin_to_overview?: boolean;
  change_note?: string | null;
}

export interface UpdateSimulationStudyPayload {
  title?: string | null;
  description?: string | null;
  filters?: ScenarioScopeFilters | null;
  monte_carlo_assumptions?: MonteCarloAssumptionsInput | null;
  optimization_assumptions?: OptimizationAssumptionsInput | null;
  pin_to_overview?: boolean | null;
  rebind_to_active_snapshot?: boolean;
  change_note?: string | null;
}

export interface SimulationStudySummaryItem {
  study_id: string;
  study_code: string;
  title: string;
  description: string | null;
  study_kind: SimulationStudyKind;
  objective_metric: SimulationObjectiveMetric;
  objective_label_vi: string;
  unit_code: "VND" | "PCT";
  feasibility_status: FeasibilityStatus;
  cost_provenance_status: CostProvenanceStatus;
  owner_user_id: number;
  owner_username: string | null;
  is_owner: boolean;
  can_edit: boolean;
  can_share: boolean;
  share_mode: ScenarioShareMode;
  shared_roles: UserRole[];
  shared_user_ids: number[];
  scope_mode: "ALL_LOCATIONS" | "SCOPED";
  location_id: string | null;
  scope_summary_vi: string;
  pinned_snapshot_id: string | null;
  is_snapshot_stale: boolean;
  is_pinned_to_overview: boolean;
  current_version: number;
  random_seed: number;
  num_trials: number;
  actual_reference_value: number;
  expected_outcome_value: number;
  p05_var95_value: number;
  p95_best_value: number;
  cvar95_value: number;
  downside_prob_pct: number;
  risk_adjusted_score_balanced: number;
  budget_cap_vnd: number | null;
  allocated_budget_vnd: number;
  closed_loop: ClosedLoopLinkageSummary;
  auto_execution_enabled: false;
  created_at: string;
  updated_at: string;
}

export interface SimulationStudyVersionDetail {
  version_id: string;
  version_number: number;
  pinned_snapshot_id: string | null;
  random_seed: number;
  num_trials: number;
  filters: ScenarioScopeFilters;
  monte_carlo_assumptions: MonteCarloAssumptionsInput | null;
  optimization_assumptions: OptimizationAssumptionsInput | null;
  actual_baseline: SeparatedActualBaseline;
  simulated_risk: SimulatedRiskSummary;
  histogram_bins: HistogramBinItem[];
  tornado_sensitivity: TornadoSensitivityItem[];
  constraint_verification: ConstraintVerificationReport;
  policy_benchmarks: PolicyBenchmarkItem[];
  allocation_lines: OptimizationAllocationLineItem[];
  ai_explanation: ScenarioAiExplanationPayload | null;
  change_note: string | null;
  created_by_username: string | null;
  created_at: string;
}

export interface SimulationAuditEventItem {
  event_id: string;
  version_number: number;
  event_type: string;
  actor_username: string | null;
  note_vi: string | null;
  created_at: string;
}

export interface SimulationStudyDetailResponse {
  study: SimulationStudySummaryItem;
  active_version: SimulationStudyVersionDetail;
  versions: SimulationStudyVersionDetail[];
  audit_events: SimulationAuditEventItem[];
  auto_execution_enabled: false;
  operational_write_executed: false;
}

export interface CandidateReadinessOption {
  location_id: string;
  location_name: string;
  external_product_id: string;
  product_name: string;
  category: string;
  base_unit: string;
  inventory_position_qty: number;
  unit_selling_price_vnd: number;
  verified_unit_cost_vnd: number | null;
  supplier_lead_time_days: number | null;
  moq_base_units: number | null;
  order_multiple_base_units: number | null;
  ready_without_override: boolean;
  missing_reason_vi: string | null;
}

export interface SimulationComparisonRowItem {
  study: SimulationStudySummaryItem;
  risk_adjusted_utility: number;
  rank_order: number;
  is_recommended: boolean;
  rationale_vi: string;
}

export interface SimulationComparisonPayload {
  study_ids: string[];
  risk_aversion_profile: RiskAversionProfile;
  save_comparison?: boolean;
  comparison_title?: string | null;
}

export interface SimulationComparisonResponse {
  comparison_id: string | null;
  title: string;
  risk_aversion_profile: RiskAversionProfile;
  risk_aversion_lambda: number;
  recommended_study_id: string | null;
  recommended_summary_vi: string;
  cross_snapshot_warning: boolean;
  cross_scope_warning: boolean;
  cross_metric_warning: boolean;
  unverified_cost_override_warning: boolean;
  warnings_vi: string[];
  items: SimulationComparisonRowItem[];
  ai_explanation: ScenarioAiExplanationPayload | null;
  created_at: string | null;
}

export interface ProposeSimulationDecisionPayload {
  proposal_title?: string | null;
  assignee_user_id?: number | null;
  due_date?: string | null;
  submit_immediately?: boolean;
  idempotency_key?: string | null;
}

export interface ProposeSimulationDecisionResponse {
  study_id: string;
  proposal_id: string;
  proposal_code: string;
  proposal_status: string;
  proposal_href: string;
  outcome_href: string;
  idempotent_replay: boolean;
  auto_execution_enabled: false;
  operational_write_executed: false;
  message_vi: string;
}

export interface ExplainSimulationPayload {
  study_id?: string | null;
  comparison_id?: string | null;
  focus_question?: string | null;
}

export interface SimulationExplainResponse {
  study_id: string | null;
  comparison_id: string | null;
  persisted: boolean;
  explanation: ScenarioAiExplanationPayload;
  disclaimer_vi: string;
}

export interface SimulationWorkspaceResponse {
  can_simulate: boolean;
  can_share: boolean;
  can_propose_decision: boolean;
  can_use_ai_explain: boolean;
  active_snapshot_id: string | null;
  candidates_readiness: CandidateReadinessOption[];
  causal_experiment_options: Array<{ experiment_id: string; label_vi: string }>;
  share_recipients: ScenarioShareRecipientOption[];
  studies: SimulationStudySummaryItem[];
  saved_comparisons: SimulationComparisonResponse[];
}

export interface SimulationOverviewSummaryResponse {
  has_active_study: boolean;
  total_studies_count: number;
  feasible_optimizations_count: number;
  linked_proposals_count: number;
  evaluated_outcomes_count: number;
  featured_study: SimulationStudySummaryItem | null;
  actual_vs_simulated_banner_vi: string;
  closed_loop: ClosedLoopLinkageSummary;
}

export type ShareSimulationStudyPayload = ShareScenarioPayload;
