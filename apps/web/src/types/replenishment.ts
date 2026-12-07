export type ReplenishmentScopeMode = "LOCATION" | "CHAIN_SKU";
export type ReplenishmentHorizonDays = 7 | 14 | 30;
export type ServiceLevelCode = "SL_80" | "SL_90" | "SL_95";

export type ReplenishmentPlanStatus =
  | "DRAFT"
  | "PENDING_APPROVAL"
  | "APPROVED"
  | "REJECTED"
  | "SUPERSEDED"
  | "CANCELLED";

export type ReplenishmentExecutionStatus = "NOT_EXECUTED" | "DRAFTS_CREATED";

export type ReplenishmentEligibilityStatus =
  | "RECOMMENDED_BUY"
  | "RECOMMENDED_TRANSFER"
  | "RECOMMENDED_MIXED"
  | "SUFFICIENT_INVENTORY_POSITION"
  | "ABSTAINED_MISSING_INPUTS"
  | "BUDGET_DEFERRED";

export type ReplenishmentBlockingReason =
  | "STOCK_LEDGER_NOT_APPLIED"
  | "PRODUCT_INACTIVE"
  | "UNKNOWN_SYSTEM_LOCATION"
  | "MISSING_VERIFIED_LOCATION_MAPPING"
  | "INSUFFICIENT_QUANTITY_FORECAST_HISTORY"
  | "FORECAST_NOT_READY_OR_MISMATCH"
  | "MISSING_SUPPLIER_TERMS"
  | "UNEXPLAINED_STORE_CALENDAR_GAPS";

export type ReplenishmentRiskFlag =
  | "STOCKOUT_IMMINENT"
  | "INTERMITTENT_OR_SPARSE_DEMAND"
  | "HIGH_MOQ_OR_MULTIPLE_ROUNDING_UPLIFT"
  | "CONTRACT_PRICE_ABOVE_VERIFIED_AVG_COST"
  | "UNVERIFIED_OPENING_STOCK_COST"
  | "OPEN_OVERDUE_SUPPLIER_PO"
  | "BUDGET_TRIMMED_OR_DEFERRED";

export type PriorityTierCode = "P1_CRITICAL" | "P2_HIGH" | "P3_MODERATE";
export type RiskLevelCode = "LOW" | "MEDIUM" | "HIGH";
export type ForecastScopeKind =
  | "STORE_PRODUCT_QUANTITY"
  | "PRODUCT_CHAIN_QUANTITY"
  | "UNAVAILABLE";
export type UnitCostBasisSource =
  | "SUPPLIER_CONTRACT_TERM"
  | "VERIFIED_WEIGHTED_AVG_STOCK"
  | "UNAVAILABLE";
export type VersionChangeKind =
  | "INITIAL_COMPUTATION"
  | "MANAGER_ADJUSTMENT"
  | "SNAPSHOT_REFRESH";
export type PlanEventType =
  | "CREATED_DRAFT"
  | "ADJUSTED_VERSION"
  | "SNAPSHOT_REFRESHED"
  | "SUBMITTED"
  | "APPROVED"
  | "REJECTED"
  | "CANCELLED"
  | "DRAFTS_GENERATED"
  | "OUTCOME_RECORDED";

export interface ServiceLevelAssumptionOption {
  code: ServiceLevelCode;
  label_vi: string;
  nominal_coverage_pct: number;
  safety_factor_z: string;
  assumption_note_vi: string;
}

export interface ReplenishmentLocationOption {
  location_id: string;
  location_code: string;
  location_name: string;
  location_type: string;
  mapping_verified: boolean;
  mapped_channels: string[];
}

export interface ReplenishmentPolicyAssumptions {
  formula_version: "replenish-policy-v1.0";
  quantity_unit_basis: "BASE_STOCK_UNITS_AND_INTEGER_PURCHASE_PACKS";
  forecast_metric_basis: "QUANTITY_UNITS_SAME_SCOPE_ONLY";
  revenue_forecast_divided_to_sku: false;
  currency: "VND";
  money_rounding_policy: "VND_INTEGER_HALF_UP";
  time_unit: "CALENDAR_DAYS";
  scope_mode: ReplenishmentScopeMode;
  review_horizon_days: ReplenishmentHorizonDays;
  target_service_level: ServiceLevelCode;
  safety_factor_z: string;
  is_guaranteed_fill_rate: false;
  is_probability_of_success_score: false;
  auto_order_execution_enabled: false;
  budget_cap_vnd: string | null;
  include_open_drafts_in_position: boolean;
  allow_internal_transfer_before_buy: boolean;
  inventory_position_formula_vi: string;
  target_stock_formula_vi: string;
  rounding_and_budget_formula_vi: string;
}

export interface DoubleCountIntegritySummary {
  open_po_balance_reconciled: boolean;
  in_transit_excluded_from_sellable: true;
  outbound_in_transit_not_subtracted_twice: true;
  donor_surplus_never_double_allocated: true;
  draft_orders_separated_from_confirmed_inbound: true;
}

export interface ReplenishmentWorkspaceResponse {
  source_namespace: string;
  ledger_active: boolean;
  active_snapshot_id: string | null;
  active_data_fingerprint: string | null;
  active_forecast_suite_run_id: string | null;
  formula_version: "replenish-policy-v1.0";
  no_auto_order_disclosure_vi: string;
  same_scope_forecast_disclosure_vi: string;
  locations: ReplenishmentLocationOption[];
  categories: string[];
  service_level_options: ServiceLevelAssumptionOption[];
  active_suppliers_count: number;
  active_terms_count: number;
  draft_plans_count: number;
  pending_approval_plans_count: number;
  approved_plans_count: number;
  drafts_created_plans_count: number;
  stale_pending_plans_count: number;
}

export interface ReplenishmentPolicyPayload {
  scope_mode?: ReplenishmentScopeMode;
  target_location_id?: string | null;
  category?: string | null;
  product_id?: string | null;
  review_horizon_days?: ReplenishmentHorizonDays;
  target_service_level?: ServiceLevelCode;
  budget_cap_vnd?: string | number | null;
  include_open_drafts_in_position?: boolean;
  allow_internal_transfer_before_buy?: boolean;
}

export interface ReplenishmentEvaluatedLine {
  line_id: string | null;
  destination_location_id: string;
  destination_location_code: string;
  destination_location_name: string;
  product_id: string;
  external_product_id: string;
  product_name: string;
  category: string;
  base_unit: string;
  eligibility_status: ReplenishmentEligibilityStatus;
  blocking_reasons: ReplenishmentBlockingReason[];

  on_hand_qty: number;
  reserved_qty: number;
  sellable_qty: number;
  inbound_in_transit_qty: number;
  confirmed_open_po_inbound_qty: number;
  open_draft_po_inbound_qty: number;
  open_draft_transfer_inbound_qty: number;
  inventory_position_qty: number;

  forecast_scope_kind: ForecastScopeKind;
  forecast_horizon_days: number;
  forecast_model_type: string | null;
  forecast_window_units: number | null;
  forecast_daily_demand_rate: number | null;
  forecast_daily_uncertainty_sd: number | null;
  forecast_wape_pct: number | null;

  supplier_id: string | null;
  supplier_code: string | null;
  supplier_name: string | null;
  supplier_term_id: string | null;
  purchase_unit: string | null;
  unit_conversion_factor: number | null;
  moq_purchase_units: number | null;
  moq_base_units: number | null;
  order_multiple_purchase_units: number | null;
  lead_time_days: number | null;
  protection_window_days: number | null;
  configured_safety_stock_units: number | null;
  computed_buffer_safety_stock_units: number | null;
  effective_safety_stock_units: number | null;
  target_stock_level_units: number | null;
  raw_shortage_base_qty: number | null;

  donor_location_id: string | null;
  donor_location_name: string | null;
  donor_surplus_available_qty: number | null;
  system_suggested_transfer_base_qty: number | null;
  unconstrained_buy_purchase_qty: number | null;
  system_suggested_buy_purchase_qty: number | null;
  system_suggested_buy_base_qty: number | null;
  rounding_uplift_base_qty: number | null;

  unit_cost_basis_source: UnitCostBasisSource;
  verified_weighted_avg_base_cost_vnd: string | null;
  contract_purchase_unit_price_vnd: string | null;
  estimated_buy_cost_vnd: string | null;

  manager_transfer_base_qty: number | null;
  manager_buy_purchase_qty: number | null;
  manager_buy_base_qty: number | null;
  manager_override_reason: string | null;
  effective_transfer_base_qty: number | null;
  effective_buy_purchase_qty: number | null;
  effective_buy_base_qty: number | null;
  effective_buy_cost_vnd: string | null;

  priority_score: number;
  priority_tier: PriorityTierCode;
  is_probability_of_success: false;
  risk_level: RiskLevelCode;
  risk_flags: ReplenishmentRiskFlag[];
  explanation_vi: string;

  generated_po_id: string | null;
  generated_po_code: string | null;
  generated_po_status: string | null;
  generated_transfer_id: string | null;
  generated_transfer_code: string | null;
  generated_transfer_status: string | null;
}

export interface ReplenishmentComputationResult {
  source_namespace: string;
  snapshot_id: string | null;
  data_fingerprint: string | null;
  forecast_suite_run_id: string | null;
  assumptions: ReplenishmentPolicyAssumptions;
  double_count_guards: DoubleCountIntegritySummary;
  evaluated_lines_count: number;
  actionable_lines_count: number;
  transfer_recommended_lines_count: number;
  buy_recommended_lines_count: number;
  sufficient_stock_lines_count: number;
  abstained_missing_data_lines_count: number;
  budget_deferred_lines_count: number;
  total_recommended_transfer_base_qty: number;
  total_recommended_buy_base_qty: number;
  estimated_total_buy_cost_vnd: string;
  budget_cap_vnd: string | null;
  budget_remaining_vnd: string | null;
  budget_utilization_pct: number | null;
  lines: ReplenishmentEvaluatedLine[];
}

export interface CreateReplenishmentPlanPayload extends ReplenishmentPolicyPayload {
  title: string;
  notes?: string | null;
  submit_immediately?: boolean;
  idempotency_key?: string | null;
}

export interface ReplenishmentLineAdjustmentInput {
  line_id: string;
  manager_transfer_base_qty?: number | null;
  manager_buy_purchase_qty?: number | null;
  override_reason: string;
}

export interface AdjustReplenishmentPlanPayload {
  expected_version: number;
  budget_cap_vnd?: string | number | null;
  clear_budget_cap?: boolean;
  refresh_from_active_snapshot?: boolean;
  change_note: string;
  adjustments: ReplenishmentLineAdjustmentInput[];
}

export interface ApproveReplenishmentPlanPayload {
  expected_version: number;
  idempotency_key: string;
  decision_reason?: string | null;
  link_decision_proposal?: boolean;
  create_drafts_immediately?: boolean;
}

export interface RejectReplenishmentPlanPayload {
  expected_version?: number | null;
  decision_reason: string;
}

export interface CreateReplenishmentDraftsPayload {
  idempotency_key: string;
  note?: string | null;
}

export interface EvaluateReplenishmentOutcomePayload {
  window_days?: ReplenishmentHorizonDays;
  feedback_summary?: string | null;
}

export interface GeneratedPurchaseOrderDraftSummary {
  purchase_order_id: string;
  po_code: string;
  supplier_name: string;
  destination_location_name: string;
  status: string;
  total_ordered_base_qty: number;
  total_ordered_amount_vnd: string;
}

export interface GeneratedTransferDraftSummary {
  transfer_id: string;
  transfer_code: string;
  source_location_name: string;
  destination_location_name: string;
  status: string;
  total_requested_qty: number;
}

export interface ReplenishmentOutcomeSummary {
  attribution_type: "OBSERVATIONAL_BEFORE_AFTER_ONLY";
  causal_claim_allowed: false;
  window_days: ReplenishmentHorizonDays;
  baseline_start_date: string;
  baseline_end_date: string;
  outcome_start_date: string;
  outcome_end_date: string;
  planned_buy_base_qty: number;
  received_buy_base_qty: number;
  planned_transfer_base_qty: number;
  received_transfer_base_qty: number;
  execution_adherence_pct: number;
  stockout_pairs_current: number;
  units_sold_before: number;
  units_sold_after: number;
  observed_days_after: number;
  evaluation_status:
    | "AWAITING_OUTCOME_WINDOW"
    | "PARTIAL_WINDOW_OBSERVED"
    | "OBSERVATIONAL_READY";
  evaluated_snapshot_id: string | null;
  disclosure_vi: string;
  feedback_summary: string | null;
  evaluated_at: string;
}

export interface ReplenishmentPlanVersionItem {
  version_id: string;
  version_number: number;
  change_kind: VersionChangeKind;
  pinned_snapshot_id: string | null;
  change_note: string | null;
  created_by_display_name: string;
  created_at: string;
}

export interface ReplenishmentPlanEventItem {
  event_id: string;
  version_number: number;
  event_type: PlanEventType;
  note: string | null;
  actor_display_name: string;
  created_at: string;
}

export interface ReplenishmentPlanSummaryItem {
  plan_id: string;
  plan_code: string;
  title: string;
  status: ReplenishmentPlanStatus;
  execution_status: ReplenishmentExecutionStatus;
  scope_mode: ReplenishmentScopeMode;
  target_location_id: string | null;
  target_location_name: string | null;
  review_horizon_days: ReplenishmentHorizonDays;
  target_service_level: ServiceLevelCode;
  current_version: number;
  pinned_snapshot_id: string | null;
  is_snapshot_stale: boolean;
  actionable_lines_count: number;
  abstained_lines_count: number;
  recommended_transfer_base_qty: number;
  recommended_buy_base_qty: number;
  estimated_total_buy_cost_vnd: string;
  budget_cap_vnd: string | null;
  linked_decision_proposal_id: string | null;
  created_by_display_name: string;
  decided_by_display_name: string | null;
  decided_at: string | null;
  executed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ReplenishmentPlansListResponse {
  items: ReplenishmentPlanSummaryItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ReplenishmentPlanDetailResponse
  extends ReplenishmentPlanSummaryItem {
  assumptions: ReplenishmentPolicyAssumptions;
  double_count_guards: DoubleCountIntegritySummary;
  notes: string | null;
  decision_reason: string | null;
  idempotent_replay: boolean;
  lines: ReplenishmentEvaluatedLine[];
  generated_po_drafts: GeneratedPurchaseOrderDraftSummary[];
  generated_transfer_drafts: GeneratedTransferDraftSummary[];
  versions: ReplenishmentPlanVersionItem[];
  events: ReplenishmentPlanEventItem[];
  outcome: ReplenishmentOutcomeSummary | null;
}

export interface DashboardReplenishmentCandidateItem {
  destination_location_id: string;
  destination_location_name: string;
  external_product_id: string;
  product_name: string;
  base_unit: string;
  eligibility_status: ReplenishmentEligibilityStatus;
  priority_tier: PriorityTierCode;
  priority_score: number;
  is_probability_of_success: false;
  inventory_position_qty: number;
  forecast_window_units: number | null;
  recommended_transfer_base_qty: number | null;
  recommended_buy_base_qty: number | null;
  recommended_buy_purchase_qty: number | null;
  purchase_unit: string | null;
  donor_location_name: string | null;
  supplier_name: string | null;
  estimated_buy_cost_vnd: string | null;
  evidence_summary_vi: string;
}

export interface ReplenishmentOverviewSummaryResponse {
  source_namespace: string;
  ledger_active: boolean;
  formula_version: "replenish-policy-v1.0";
  is_probability_of_success: false;
  pending_approval_plans_count: number;
  approved_plans_count: number;
  drafts_created_plans_count: number;
  actionable_candidates_count: number;
  abstained_missing_inputs_count: number;
  status_note_vi: string;
  top_candidates: DashboardReplenishmentCandidateItem[];
}
