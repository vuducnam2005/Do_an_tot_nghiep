import type {
  AssistantCitationItem,
  AssistantNumericVerificationReport,
  AssistantTurnTelemetrySummary,
  AssistantVerificationStatus,
} from "@/types/ai";
import type { UserRole } from "@/types/auth";
import type { DataMode } from "@/types/dashboard";

export type ScenarioType =
  | "PRICE_VOLUME_REVENUE"
  | "PROMOTION_CAMPAIGN"
  | "INVENTORY_REPLENISHMENT";

export type ScenarioVolumeMode =
  | "INDEPENDENT_ASSUMPTION"
  | "USER_DECLARED_RATIO";

export type ScenarioShareMode = "PRIVATE" | "ROLES" | "USERS";

export type ScenarioAssumptionNature =
  | "INDEPENDENT_USER_PARAMETERS"
  | "USER_DECLARED_SENSITIVITY_RATIO";

export interface ScenarioCapabilityItem {
  scenario_type: ScenarioType;
  status: "ENABLED" | "DISABLED_MISSING_CONTRACT";
  title_vi: string;
  description_vi: string;
  blocking_reason_vi: string | null;
}

export interface ScenarioFilterOptions {
  categories: string[];
  channels: string[];
  products: Array<{ product_id: string; product_name: string }>;
  locations: Array<{ location_id: string; location_name: string }>;
  available_date_range: [string, string] | null;
  active_snapshot_id: string | null;
  active_gold_run_id: string | null;
  active_source_fingerprint: string | null;
  available_snapshots: Array<{
    snapshot_id: string;
    gold_run_id: string;
    published_at: string;
    is_active: string;
  }>;
}

export interface ScenarioShareRecipientOption {
  user_id: number;
  username: string;
  display_name: string;
  role: UserRole;
}

export interface ScenarioScopeFilters {
  start_date?: string | null;
  end_date?: string | null;
  category?: string | null;
  product_id?: string | null;
  channel?: string | null;
  location_id?: string | null;
  pinned_snapshot_id?: string | null;
}

export interface ScenarioAssumptionsInput {
  price_change_pct: number | string;
  volume_mode: ScenarioVolumeMode;
  volume_change_pct: number | string;
  declared_price_to_volume_ratio: number | string;
  exogenous_volume_shift_pct: number | string;
  optimistic_volume_upside_pct: number | string;
  optimistic_price_delta_pct: number | string;
  pessimistic_volume_downside_pct: number | string;
  pessimistic_price_delta_pct: number | string;
}

export interface ScenarioBaselineSummary {
  currency: string;
  baseline_revenue_vnd: number;
  baseline_orders: number;
  baseline_units: number;
  baseline_aov_vnd: number | null;
  baseline_avg_unit_price_vnd: number | null;
  baseline_units_per_order: number | null;
  observed_days: number;
  period_start: string | null;
  period_end: string | null;
  zero_baseline: boolean;
  unmapped_location_warning: boolean;
  passive_inventory_product_id: string | null;
  passive_inventory_product_name: string | null;
  passive_inventory_on_hand_units: number | null;
  passive_inventory_note_vi: string | null;
}

export interface ScenarioCaseOutcome {
  case_key: "worst" | "base" | "best";
  case_label_vi: string;
  applied_price_change_pct: number;
  applied_volume_change_pct: number;
  projected_revenue_vnd: number;
  revenue_delta_vnd: number;
  revenue_delta_pct: number | null;
  projected_units: number;
  units_delta: number;
  projected_orders: number;
  orders_delta: number;
  projected_aov_vnd: number | null;
  projected_avg_unit_price_vnd: number | null;
  pure_price_effect_vnd: number;
  pure_volume_effect_vnd: number;
  interaction_and_rounding_effect_vnd: number;
}

export interface ScenarioSensitivityPoint {
  change_pct: number;
  projected_revenue_vnd: number;
  revenue_delta_vnd: number;
  revenue_delta_pct: number | null;
  projected_units: number;
  projected_orders: number;
}

export interface ScenarioMatrixCell {
  price_change_pct: number;
  volume_change_pct: number;
  projected_revenue_vnd: number;
  revenue_delta_pct: number | null;
}

export interface ScenarioComputationResult {
  effective_volume_change_pct: number;
  assumption_nature: ScenarioAssumptionNature;
  is_learned_elasticity: false;
  assumption_disclosure_vi: string;
  break_even_volume_change_pct: number | null;
  break_even_note_vi: string;
  base_case: ScenarioCaseOutcome;
  best_case: ScenarioCaseOutcome;
  worst_case: ScenarioCaseOutcome;
  price_sensitivity_series: ScenarioSensitivityPoint[];
  volume_sensitivity_series: ScenarioSensitivityPoint[];
  sensitivity_matrix: ScenarioMatrixCell[];
}

export interface ScenarioPreviewPayload {
  scenario_type: ScenarioType;
  filters: ScenarioScopeFilters;
  assumptions: ScenarioAssumptionsInput;
}

export interface ScenarioPreviewResponse {
  scenario_type: ScenarioType;
  pinned_snapshot_id: string | null;
  pinned_gold_run_id: string | null;
  pinned_source_fingerprint: string | null;
  data_classification: DataMode;
  scope_summary_vi: string;
  filters: ScenarioScopeFilters;
  assumptions: ScenarioAssumptionsInput;
  baseline: ScenarioBaselineSummary;
  computation: ScenarioComputationResult;
  operational_write_executed: false;
  forecast_actual_mutated: false;
}

export interface ScenarioAiExplanationPayload {
  answer_text: string;
  verification_status: AssistantVerificationStatus;
  verification_summary_vi: string;
  numeric_report: AssistantNumericVerificationReport;
  citations: AssistantCitationItem[];
  telemetry: AssistantTurnTelemetrySummary;
  provider_name: string;
  model_name: string;
  generated_at: string;
}

export interface ScenarioVersionItem {
  version_id: string;
  version_number: number;
  pinned_snapshot_id: string | null;
  filters: ScenarioScopeFilters;
  assumptions: ScenarioAssumptionsInput;
  baseline: ScenarioBaselineSummary;
  computation: ScenarioComputationResult;
  ai_explanation: ScenarioAiExplanationPayload | null;
  change_note: string | null;
  created_by_username: string | null;
  created_at: string;
}

export interface ScenarioSummaryItem {
  scenario_id: string;
  scenario_name: string;
  description: string | null;
  scenario_type: ScenarioType;
  status: "ACTIVE" | "ARCHIVED";
  owner_user_id: number;
  owner_username: string | null;
  is_owner: boolean;
  can_edit: boolean;
  can_share: boolean;
  share_mode: ScenarioShareMode;
  shared_roles: UserRole[];
  shared_user_ids: number[];
  location_id: string | null;
  scope_mode: "ALL_LOCATIONS" | "SCOPED";
  scope_summary_vi: string;
  pinned_snapshot_id: string | null;
  pinned_gold_run_id: string | null;
  active_snapshot_id: string | null;
  is_snapshot_stale: boolean;
  is_pinned_to_overview: boolean;
  data_classification: DataMode;
  origin_surface: string | null;
  origin_context_label: string | null;
  current_version: number;
  base_projected_revenue_vnd: number;
  base_revenue_delta_vnd: number;
  base_revenue_delta_pct: number | null;
  price_change_pct: number;
  effective_volume_change_pct: number;
  created_at: string;
  updated_at: string;
}

export interface ScenarioDetailResponse {
  scenario: ScenarioSummaryItem;
  active_version: ScenarioVersionItem;
  versions: ScenarioVersionItem[];
  snapshot_notice_vi: string | null;
  operational_write_executed: false;
  forecast_actual_mutated: false;
}

export interface ScenarioWorkspaceResponse {
  can_simulate: boolean;
  can_share: boolean;
  can_use_ai_explain: boolean;
  capabilities: ScenarioCapabilityItem[];
  filter_options: ScenarioFilterOptions;
  share_recipients: ScenarioShareRecipientOption[];
  pinned_scenario_id: string | null;
  scenarios: ScenarioSummaryItem[];
}

export interface CreateScenarioPayload {
  scenario_name: string;
  description?: string | null;
  scenario_type?: ScenarioType;
  filters: ScenarioScopeFilters;
  assumptions: ScenarioAssumptionsInput;
  origin_surface?: string | null;
  origin_context_label?: string | null;
  pin_to_overview?: boolean;
  change_note?: string | null;
}

export interface UpdateScenarioPayload {
  scenario_name?: string | null;
  description?: string | null;
  filters?: ScenarioScopeFilters | null;
  assumptions?: ScenarioAssumptionsInput | null;
  rebind_to_active_snapshot?: boolean;
  change_note?: string | null;
}

export interface ShareScenarioPayload {
  share_mode: ScenarioShareMode;
  shared_roles: UserRole[];
  shared_user_ids: number[];
}

export interface ScenarioComparisonItem {
  scenario: ScenarioSummaryItem;
  filters: ScenarioScopeFilters;
  assumptions: ScenarioAssumptionsInput;
  baseline: ScenarioBaselineSummary;
  computation: ScenarioComputationResult;
}

export interface ScenarioComparisonResponse {
  items: ScenarioComparisonItem[];
  highest_base_revenue_scenario_id: string | null;
  lowest_downside_risk_scenario_id: string | null;
  cross_snapshot_warning: boolean;
  cross_scope_warning: boolean;
  comparison_notes_vi: string[];
}

export interface ExplainScenarioPayload {
  scenario_id?: string | null;
  scenario_type?: ScenarioType;
  filters?: ScenarioScopeFilters | null;
  assumptions?: ScenarioAssumptionsInput | null;
  focus_question?: string | null;
}

export interface ScenarioExplainResponse {
  scenario_id: string | null;
  persisted_to_version: boolean;
  explanation: ScenarioAiExplanationPayload;
  disclaimer_vi: string;
}

export interface ScenarioOverviewSelectionResponse {
  pinned_scenario_id: string | null;
  selected_scenario: ScenarioSummaryItem | null;
  selected_version: ScenarioVersionItem | null;
  stale_snapshot_warning_vi: string | null;
}
