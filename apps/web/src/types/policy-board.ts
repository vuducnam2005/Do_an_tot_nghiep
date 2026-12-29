export type PolicyGroup = "STOCKOUT" | "SURGE" | "OVERSTOCK_EXPIRY" | "THIN_MARGIN";
export type PolicyKind = "RESTOCK" | "RAISE_MIN_STOCK" | "CLEAR_STOCK" | "REVIEW_PRICE";
export type PolicyLane = "RESTOCK" | "TRANSFER" | "CLEAR_STOCK" | "REVIEW_PRICE";
export type PolicyActionCode =
  | "TRANSFER"
  | "BUY"
  | "REFERENCE_SHORTFALL"
  | "RAISE_MIN_STOCK"
  | "PRIORITIZE_STOCK"
  | "PAUSE_BUYING"
  | "CLEAR_STOCK"
  | "REVIEW_PRICE";
export type PolicyServiceLevel = "SL_80" | "SL_90" | "SL_95";
export type PolicyHorizon = 1 | 7 | 14 | 30;
export type DemandBasis = "FORECAST" | "RECENT_SALES" | "BENCHMARK";
export type FulfillmentMode =
  | "TRANSFER_FROM_CENTRAL"
  | "TRANSFER_FROM_PEER_STORE"
  | "HYBRID_TRANSFER_AND_BUY"
  | "BUY_FROM_SUPPLIER";

export interface PolicyFulfillmentPlan {
  mode: FulfillmentMode;
  required_units: number;
  target_stock_units: number;
  transfer_qty: number;
  central_transfer_qty?: number;
  peer_transfer_qty?: number;
  buy_qty: number;
  central_location_id: string | null;
  central_location_name: string | null;
  central_available_before: number;
  central_remaining_after: number;
  peer_location_id?: string | null;
  peer_location_name?: string | null;
  peer_surplus_before?: number;
  peer_remaining_after?: number;
  transfer_source_id?: string | null;
  transfer_source_name?: string | null;
  branch_stock_after: number;
  branch_cover_days_after: number | null;
  supplier_id: string | null;
  supplier_name: string | null;
  unit_cost_vnd: number | null;
  estimated_buy_cost_vnd: number | null;
  estimated_savings_vnd: number | null;
  expected_gross_margin_pct: number | null;
  summary_vi: string;
}

export interface PolicyDocument {
  kind: "TRANSFER" | "PURCHASE_ORDER" | "PLAN" | "PROPOSAL";
  document_id: string;
  code: string;
  status: string;
  status_label_vi: string;
  href: string;
}

export interface PolicyConflict {
  code: "NEAR_EXPIRY" | "SELLING_AT_LOSS";
  message_vi: string;
}

export interface PolicyActionLine {
  action: PolicyActionCode;
  text_vi: string;
  base_qty: number | null;
  purchase_qty: number | null;
  purchase_unit: string | null;
  unit_conversion_factor: number | null;
  min_purchase_qty: number | null;
  purchase_multiple: number | null;
  source_location_id: string | null;
  source_location_name: string | null;
  source_surplus_units: number | null;
  lead_time_days: number | null;
  supplier_name: string | null;
  estimated_cost_vnd: string | null;
}

export interface PolicySurge {
  window_days: number;
  current_units: number;
  previous_units: number;
  current_orders: number;
  previous_orders: number;
  growth_pct: number | null;
}

export interface PolicyCard {
  card_id: string;
  kind: PolicyKind;
  lane: PolicyLane;
  groups: PolicyGroup[];
  severity: "CRITICAL" | "WARNING" | "INFO";
  badge_vi: string;
  proposal_vi: string;
  image_url: string | null;
  product_id: string;
  product_public_id: string;
  product_code: string | null;
  product_name: string;
  category: string;
  unit: string;
  location_id: string | null;
  location_name: string;
  headline_vi: string;
  sellable_units: number;
  inbound_units: number;
  open_draft_units: number;
  daily_units: number | null;
  daily_basis: DemandBasis | null;
  horizon_days: number;
  demand_in_horizon_units: number | null;
  days_of_cover: number | null;
  near_expiry_units: number;
  earliest_expiry_date: string | null;
  minimum_stock_units: number;
  excess_units: number;
  /** Stock at the central warehouse, the usual source of a transfer. */
  central_units: number | null;
  central_location_id?: string | null;
  central_name: string | null;
  fulfillment_plan?: PolicyFulfillmentPlan | null;
  financial_impact_vnd?: number | null;
  financial_impact_label_vi?: string | null;
  capital_saved_vnd?: number | null;
  online_waiting_customers?: number;
  unit_cost_vnd?: number | null;
  growth_pct: number | null;
  recent_daily_units: number[];
  surge: PolicySurge | null;
  gross_margin_pct: number | null;
  average_price_vnd: number | null;
  list_price_vnd: number | null;
  suggested_price_vnd: number | null;
  suggested_discount_pct: number | null;
  policy_title_vi: string;
  actions: PolicyActionLine[];
  conflicts: PolicyConflict[];
  state: "READY" | "NEEDS_SETUP" | "DOCUMENT_OPEN";
  state_note_vi: string | null;
  setup_href: string | null;
  setup_label_vi: string | null;
  documents: PolicyDocument[];
}

export interface PolicyBoardKpis {
  stockout_count: number;
  stockout_critical_count: number;
  surge_count: number;
  pending_approval_count: number;
  in_progress_count: number;
  revenue_at_risk_vnd?: number;
  zero_cost_transfer_count?: number;
  zero_cost_capital_saved_vnd?: number | null;
  clearance_and_price_count?: number;
  clearance_salvage_vnd?: number;
  executed_recent_count?: number;
  executed_protected_vnd?: number;
}

export interface PolicyBoardLocation {
  location_id: string;
  location_code: string;
  location_name: string;
  is_store: boolean;
  undecided_count: number;
  urgent_count: number;
}

export interface PolicyBoardResponse {
  generated_at: string;
  as_of_sales_date: string | null;
  data_classification: string;
  horizon_days: number;
  service_level: PolicyServiceLevel;
  surge_threshold_pct: number;
  imminent_days: number;
  cost_visible: boolean;
  can_approve: boolean;
  can_submit: boolean;
  notice_vi: string | null;
  kpis: PolicyBoardKpis;
  group_counts: Partial<Record<PolicyGroup, number>>;
  lane_counts: Partial<Record<PolicyLane, number>>;
  undecided_count: number;
  chain_undecided_count: number;
  total: number;
  hidden_overstock_count: number;
  page: number;
  page_size: number;
  cards: PolicyCard[];
  locations: PolicyBoardLocation[];
}

export interface PolicyEvidenceDay {
  date: string;
  sold_units: number | null;
  forecast_units: number | null;
  projected_stock_units: number | null;
}

export interface PolicyEvidenceResponse {
  card: PolicyCard;
  as_of_sales_date: string | null;
  data_classification: string;
  minimum_stock_units: number | null;
  target_stock_units: number | null;
  days: PolicyEvidenceDay[];
  lots: {
    lot_code: string;
    remaining_units: number;
    expiry_date: string | null;
    days_left: number | null;
    status_label_vi: string;
  }[];
  formulas: { label_vi: string; expression_vi: string; value_vi: string }[];
  forecast_method_vi: string | null;
  forecast_error_pct: number | null;
  verification_note_vi: string;
}

export interface PolicyDecisionPayload {
  kind: PolicyKind;
  product_id: string;
  location_id: string | null;
  horizon_days: PolicyHorizon;
  service_level: PolicyServiceLevel;
  transfer_base_qty: number | null;
  buy_purchase_qty: number | null;
  new_selling_price_vnd?: number | null;
  discount_pct?: number | null;
  publish_to_shop?: boolean;
  notify_branch_managers?: boolean;
  new_reorder_level?: number | null;
  acknowledge_conflicts: boolean;
  note: string | null;
  idempotency_key: string;
}

export interface PolicyDecisionResponse {
  outcome: "APPROVED" | "SUBMITTED";
  replayed: boolean;
  message_vi: string;
  documents: PolicyDocument[];
  execution_summary_vi?: string | null;
  price_audit_id?: string | null;
  previous_selling_price_vnd?: number | null;
  applied_selling_price_vnd?: number | null;
  campaign_code?: string | null;
  expiry_offer_id?: string | null;
  applied_reorder_level?: number | null;
  directive_code?: string | null;
}

export interface PolicyPriceRevertResponse {
  product_id: string;
  product_name: string;
  reverted_from_vnd: number;
  restored_price_vnd: number;
  price_audit_id: string;
  message_vi: string;
}

export type BatchActionType =
  | "TRANSFER_CENTRAL"
  | "TRANSFER_PEER"
  | "BUY_SUPPLIER"
  | "REVIEW_PRICE"
  | "CLEAR_STOCK"
  | "RAISE_MIN_STOCK";

export interface OptimizeBatchItem {
  item_key: string;
  action_type: BatchActionType;
  kind: PolicyKind;
  selected: boolean;
  product_id: string;
  product_public_id: string;
  product_code: string | null;
  product_name: string;
  unit: string;
  location_id: string;
  location_name: string;
  source_location_id: string | null;
  source_location_name: string | null;
  supplier_id: string | null;
  supplier_name: string | null;
  quantity: number;
  max_available_qty: number | null;
  unit_cost_vnd: number | null;
  estimated_cash_out_vnd: number;
  capital_saved_vnd: number;
  protected_revenue_vnd: number;
  suggested_price_vnd: number | null;
  suggested_discount_pct: number | null;
  suggested_reorder_level: number | null;
  priority_score: number;
  severity: "CRITICAL" | "WARNING" | "INFO";
  reason_vi: string;
}

export interface OptimizeBatchResponse {
  budget_vnd: number;
  available_cashflow_vnd: number | null;
  cost_visible: boolean;
  zero_cost_items: OptimizeBatchItem[];
  selected_buy_items: OptimizeBatchItem[];
  deferred_buy_items: OptimizeBatchItem[];
  total_buy_cost_vnd: number;
  remaining_budget_vnd: number;
  total_capital_saved_vnd: number;
  total_protected_revenue_vnd: number;
  zero_cost_count: number;
  selected_buy_count: number;
  deferred_buy_count: number;
}

export interface ExecuteBatchItemInput {
  item_key: string;
  action_type: BatchActionType;
  kind: PolicyKind;
  product_id: string;
  location_id: string;
  source_location_id?: string | null;
  supplier_id?: string | null;
  quantity: number;
  unit_cost_vnd?: number | null;
  new_selling_price_vnd?: number | null;
  discount_pct?: number | null;
  new_reorder_level?: number | null;
}

export interface ExecuteBatchRequest {
  items: ExecuteBatchItemInput[];
  horizon_days: PolicyHorizon;
  service_level: PolicyServiceLevel;
  payment_mode: "PAY_FULL" | "PAY_PARTIAL" | "RECORD_PAYABLE";
  publish_clearances_to_shop: boolean;
  notify_branch_managers: boolean;
  note?: string | null;
  idempotency_key: string;
}

export interface ExecuteBatchResultItem {
  item_key: string;
  action_type: BatchActionType;
  status: "EXECUTED" | "SKIPPED" | "FAILED";
  code: string | null;
  href: string | null;
  message_vi: string;
  cash_deducted_vnd: number;
  capital_saved_vnd: number;
}

export interface ExecuteBatchResponse {
  executed_count: number;
  skipped_count: number;
  failed_count: number;
  total_cash_deducted_vnd: number;
  total_capital_saved_vnd: number;
  created_transfer_codes: string[];
  created_receipt_codes: string[];
  updated_price_count: number;
  published_clearance_count: number;
  updated_reorder_count: number;
  results: ExecuteBatchResultItem[];
  message_vi: string;
}

export interface PolicyAiAdviseRequest {
  kind: PolicyKind;
  product_id: string;
  location_id: string | null;
  horizon_days: PolicyHorizon;
  service_level?: PolicyServiceLevel;
  what_if_qty?: number | null;
  what_if_discount_pct?: number | null;
  what_if_price_vnd?: number | null;
}

export type AutoOutcomeCategory =
  | "TRANSFER"
  | "PURCHASE"
  | "PRICE_UPDATE"
  | "CLEARANCE"
  | "REORDER_LEVEL";

export interface AutoOutcomeItem {
  item_id: string;
  category: AutoOutcomeCategory;
  category_label_vi: string;
  code: string;
  product_id: string | null;
  product_name: string;
  location_name: string;
  executed_at: string;
  before_summary_vi: string;
  after_summary_vi: string;
  capital_saved_vnd: number | null;
  post_revenue_vnd: number;
  rescued: boolean;
  status_label_vi: string;
  href: string;
}

export interface AutoOutcomeScoreboardResponse {
  window_days: number;
  cost_visible: boolean;
  total_executed_count: number;
  total_capital_saved_vnd: number | null;
  post_decision_revenue_vnd: number;
  rescued_items_count: number;
  transfer_count: number;
  purchase_count: number;
  price_update_count: number;
  clearance_count: number;
  reorder_update_count: number;
  items: AutoOutcomeItem[];
}

export interface PolicyPipelineItem {
  kind: "PLAN" | "PROPOSAL";
  item_id: string;
  code: string;
  title: string;
  stage: "PENDING" | "IN_PROGRESS";
  status: string;
  status_label_vi: string;
  version: number;
  location_name: string;
  summary_vi: string;
  created_by_name: string | null;
  created_at: string;
  decided_at: string | null;
  href: string;
  documents: PolicyDocument[];
}

export interface PolicyPipelineResponse {
  can_approve: boolean;
  pending_count: number;
  in_progress_count: number;
  items: PolicyPipelineItem[];
}
