import type { AssistantCitationItem } from "@/types/ai";
import type { DateRange } from "@/types/dashboard";
import type { MetricCompareMode, MetricGrain } from "@/types/metrics";
import type { CostVisibility, MarginBand } from "@/types/products";

export type AdvisorTabKey =
  | "overview"
  | "sales"
  | "inventory"
  | "profit"
  | "actions";

export type AdvisorSalesViewMode =
  | "all"
  | "best_sellers"
  | "slow_movers"
  | "no_sales"
  | "rising"
  | "declining";

export type AdvisorSalesSortBy =
  | "revenue"
  | "quantity"
  | "distinct_orders"
  | "growth_pct"
  | "revenue_share_pct";

export type AdvisorProfitFilter =
  | "all"
  | "loss"
  | "low_margin"
  | "healthy"
  | "missing_cost";

export type AdvisorStockFilter =
  | "all"
  | "out_of_stock"
  | "low_stock"
  | "overstock"
  | "expiry_risk"
  | "untracked_expiry";

export type AdvisorActionCode =
  | "CHECK_EXPIRY_OR_DATA"
  | "CONSIDER_RESTOCK"
  | "ADJUST_SELLING_OR_PRICE"
  | "PAUSE_RESTOCK"
  | "REVIEW_DISCONTINUE"
  | "CONTINUE_SELL"
  | "INSUFFICIENT_EVIDENCE";

export type AdvisorPriorityLevel = "HIGH" | "MEDIUM" | "LOW";

export type SalesTierCode =
  | "BEST_SELLER"
  | "STEADY"
  | "SLOW_MOVING"
  | "NO_SALES_IN_PERIOD"
  | "OUT_OF_STOCK_NO_SALES"
  | "NEW_PRODUCT_OBSERVING"
  | "DISCONTINUED";

export type GrowthStatusCode =
  | "COMPARABLE"
  | "ZERO_PREVIOUS_PERIOD"
  | "NEGATIVE_BASE"
  | "PARTIAL_PERIOD"
  | "NO_COMPARISON";

export type ExpiryBucketCode =
  | "EXPIRED"
  | "EXPIRING_TODAY"
  | "EXPIRING_7D"
  | "EXPIRING_30D"
  | "HEALTHY"
  | "NO_EXPIRY";

export type ExpiryDateType = "EXPIRY" | "BEST_BEFORE" | "NONE";
export type LotStatusCode =
  | "ACTIVE"
  | "QUARANTINED"
  | "DEPLETED"
  | "EXPIRED_BLOCKED";

export interface AdvisorBranchOption {
  location_id: string;
  location_code: string;
  location_name: string;
  location_type: string;
}

export interface AdvisorScopeEcho {
  rule_version: string;
  snapshot_id: string;
  data_classification: string;
  effective_period: DateRange | null;
  period_days: number;
  period_label_mode: "LATEST_AVAILABLE_DATA" | "CUSTOM_RANGE";
  period_label_vi: string;
  comparison_mode: MetricCompareMode;
  comparison_period: DateRange | null;
  comparison_status:
    | "COMPARABLE"
    | "PARTIAL_PERIOD"
    | "NO_COMPARISON_DATA"
    | "NOT_REQUESTED";
  comparison_note_vi: string | null;
  inventory_as_of_date: string;
  expiry_evaluation_date: string;
  scope_mode: "ALL_LOCATIONS" | "SINGLE_LOCATION" | "SCOPED_MULTI_LOCATION";
  location_id: string | null;
  location_name: string;
  category: string | null;
  search: string | null;
  cost_visibility: CostVisibility;
  available_date_range: DateRange | null;
  available_branches: AdvisorBranchOption[];
  available_categories: string[];
}

export interface AdvisorEvidenceChip {
  label_vi: string;
  value_vi: string;
  tone: "neutral" | "positive" | "warning" | "danger";
}

export interface AdvisorActionItem {
  action_key: string;
  action_code: AdvisorActionCode;
  action_label_vi: string;
  priority_level: AdvisorPriorityLevel;
  priority_score: number;
  is_probability_of_success: false;
  product_id: string;
  product_name: string;
  category: string;
  unit: string | null;
  location_id: string | null;
  location_name: string;
  summary_reason_vi: string;
  evidence_metrics: AdvisorEvidenceChip[];
  conflict_codes: string[];
  conflict_notes_vi: string[];
  missing_inputs_vi: string[];
  next_step_vi: string;
  handoff_proposal_type: string;
  can_handoff_proposal: boolean;
  rule_version: string;
  as_of_sales_end: string | null;
  as_of_inventory_date: string;
}

export interface AdvisorCompactHealthSummary {
  available: boolean;
  overall_score: number | null;
  health_grade: string | null;
  health_grade_label_vi: string | null;
  strongest_pillar_vi: string | null;
  weakest_pillar_vi: string | null;
  red_flags_count: number;
  detail_href: string;
}

export interface AdvisorOverviewResponse {
  scope: AdvisorScopeEcho;
  total_revenue_vnd: number;
  previous_revenue_vnd: number | null;
  revenue_growth_pct: number | null;
  revenue_growth_status: GrowthStatusCode;
  total_distinct_orders: number;
  previous_distinct_orders: number | null;
  orders_growth_pct: number | null;
  average_order_value_vnd: number | null;
  active_catalog_products_count: number;
  sold_products_count: number;
  unsold_in_stock_count: number;
  out_of_stock_products_count: number;
  low_stock_products_count: number;
  overstock_products_count?: number;
  expired_or_near_7d_lots_count: number;
  near_30d_lots_count: number;
  has_lot_data: boolean;
  lot_coverage_pct: number | null;
  total_gross_profit_vnd: number | null;
  gross_margin_pct: number | null;
  previous_gross_margin_pct: number | null;
  margin_delta_pp: number | null;
  cost_coverage_pct: number | null;
  cost_basis_label_vi: string | null;
  loss_making_products_count: number | null;
  low_margin_products_count?: number | null;
  health_summary: AdvisorCompactHealthSummary;
  trend_series?: AdvisorTrendPoint[];
  top_categories?: AdvisorCategoryMixItem[];
  channel_mix?: AdvisorChannelBranchMixItem[];
  top_products?: AdvisorSalesProductItem[];
  slow_or_declining_products?: AdvisorSalesProductItem[];
  top_opportunities_vi: string[];
  top_risks_vi: string[];
  priority_actions: AdvisorActionItem[];
  data_honesty_notes_vi: string[];
}

export interface AdvisorTrendPoint {
  bucket_key: string;
  label: string;
  bucket_start: string;
  bucket_end: string;
  observed: boolean;
  is_partial: boolean;
  revenue_vnd: number | null;
  orders_count: number | null;
  units_sold: number | null;
  comparison_revenue_vnd: number | null;
  comparison_orders_count: number | null;
  forecast_revenue_vnd: number | null;
}

export interface AdvisorCategoryMixItem {
  category: string;
  is_other_bucket: boolean;
  revenue_vnd: number;
  revenue_share_pct: number | null;
  distinct_orders: number;
  order_penetration_pct: number | null;
  previous_revenue_vnd: number | null;
  revenue_growth_pct: number | null;
  growth_status: GrowthStatusCode;
}

export interface AdvisorChannelBranchMixItem {
  key: string;
  label: string;
  revenue_vnd: number;
  revenue_share_pct: number | null;
  distinct_orders: number;
}

export interface AdvisorSalesProductItem {
  rank: number;
  product_id: string;
  product_name: string;
  category: string;
  unit: string | null;
  product_status: "ACTIVE" | "INACTIVE";
  sales_tier: SalesTierCode;
  sales_tier_label_vi: string;
  tier_basis_vi: string;
  revenue_vnd: number;
  units_sold: number;
  distinct_orders: number;
  active_sales_days: number;
  revenue_share_pct: number | null;
  order_penetration_pct: number | null;
  previous_revenue_vnd: number | null;
  revenue_growth_pct: number | null;
  growth_status: GrowthStatusCode;
  on_hand_quantity: number | null;
  stock_status: string | null;
  period_gross_margin_pct: number | null;
  period_gross_profit_vnd: number | null;
}

export interface AdvisorSalesTrendResponse {
  scope: AdvisorScopeEcho;
  grain: MetricGrain;
  view_mode: AdvisorSalesViewMode;
  sort_by: AdvisorSalesSortBy;
  sort_dir: "asc" | "desc";
  total_revenue_vnd: number;
  total_distinct_orders: number;
  total_units_sold: number;
  unit_compatibility: "SINGLE_UNIT" | "MIXED_UNITS" | "NO_UNITS";
  distinct_units: string[];
  unit_compatibility_note_vi: string;
  order_penetration_note_vi: string;
  tier_counts: Record<SalesTierCode, number>;
  trend_series: AdvisorTrendPoint[];
  forecast_series_note_vi: string | null;
  category_mix: AdvisorCategoryMixItem[];
  category_mix_can_use_pie: boolean;
  branch_mix: AdvisorChannelBranchMixItem[];
  channel_mix: AdvisorChannelBranchMixItem[];
  top_chart_items: AdvisorSalesProductItem[];
  total_items: number;
  page: number;
  page_size: number;
  total_pages: number;
  items: AdvisorSalesProductItem[];
}

export interface ExpiryBucketSummaryItem {
  bucket: ExpiryBucketCode;
  label_vi: string;
  lots_count: number;
  distinct_products_count: number;
  units_quantity: number;
  estimated_value_vnd: number | null;
}

export interface InventoryLotItem {
  public_id: string;
  location_id: string;
  location_name: string;
  product_id: string;
  product_name: string;
  category: string;
  unit: string | null;
  lot_code: string;
  manufactured_date: string | null;
  expiry_date: string | null;
  expiry_date_type: ExpiryDateType;
  received_date: string;
  initial_quantity: number;
  remaining_quantity: number;
  quarantined_quantity: number;
  sellable_lot_quantity: number;
  status: LotStatusCode;
  expiry_bucket: ExpiryBucketCode;
  expiry_bucket_label_vi: string;
  days_until_expiry: number | null;
  estimated_stock_value_vnd: number | null;
  cost_basis_label_vi: string | null;
  source_type: string;
  note: string | null;
  last_inspected_at: string | null;
  updated_at: string;
}

export interface AdvisorStockRiskItem {
  product_id: string;
  product_name: string;
  category: string;
  unit: string | null;
  location_id: string | null;
  location_name: string;
  on_hand_quantity: number;
  reserved_quantity: number;
  sellable_quantity: number;
  inbound_in_transit_quantity: number;
  pending_po_inbound_quantity: number;
  reorder_level: number | null;
  historical_daily_velocity: number;
  estimated_days_of_cover: number | null;
  days_of_cover_basis_vi: string;
  stock_risk_status:
    | "OUT_OF_STOCK"
    | "LOW_STOCK"
    | "OVERSTOCK"
    | "HEALTHY"
    | "NO_REORDER_POINT";
  stock_risk_label_vi: string;
  suggested_order_qty: number | null;
  missing_supply_inputs_vi: string[];
  tracked_lot_units: number;
  untracked_stock_units: number;
  expired_units: number;
  near_expiry_7d_units: number;
  near_expiry_14d_units?: number;
  near_expiry_30d_units: number;
  earliest_expiry_date: string | null;
}

export interface AdvisorInventoryExpiryResponse {
  scope: AdvisorScopeEcho;
  inventory_as_of_note_vi: string;
  total_on_hand_units: number;
  total_reserved_units: number;
  total_sellable_units: number;
  total_inbound_units: number;
  out_of_stock_count: number;
  low_stock_count: number;
  overstock_count: number;
  supplier_terms_configured_count: number;
  has_lot_data: boolean;
  total_tracked_lot_units: number;
  untracked_stock_units: number;
  untracked_products_count: number;
  lot_coverage_pct: number | null;
  expiry_buckets: ExpiryBucketSummaryItem[];
  near_14d_lots_count?: number;
  near_14d_units?: number;
  stock_filter: AdvisorStockFilter;
  total_stock_items: number;
  page: number;
  page_size: number;
  total_pages: number;
  stock_items: AdvisorStockRiskItem[];
  urgent_lots: InventoryLotItem[];
}

export interface AdvisorCategoryProfitItem {
  category: string;
  net_revenue_vnd: number;
  cost_covered_revenue_vnd: number;
  uncovered_revenue_vnd: number;
  cogs_vnd: number | null;
  gross_profit_vnd: number | null;
  gross_margin_pct: number | null;
  cost_coverage_pct: number | null;
  products_count: number;
  loss_products_count: number;
}

export interface AdvisorProfitProductItem {
  rank: number;
  product_id: string;
  product_name: string;
  category: string;
  unit: string | null;
  units_sold: number;
  catalog_selling_price_vnd: number | null;
  catalog_cost_price_vnd: number | null;
  reference_unit_profit_vnd: number | null;
  reference_margin_pct: number | null;
  period_net_revenue_vnd: number;
  period_cost_covered_revenue_vnd: number;
  period_uncovered_revenue_vnd: number;
  period_cogs_vnd: number | null;
  period_gross_profit_vnd: number | null;
  period_gross_margin_pct: number | null;
  previous_gross_margin_pct: number | null;
  margin_delta_pp: number | null;
  margin_band: MarginBand;
  margin_band_label_vi: string;
  cost_basis_source: string;
  cost_basis_label_vi: string;
}

export interface AdvisorProfitabilityResponse {
  scope: AdvisorScopeEcho;
  profit_filter: AdvisorProfitFilter;
  accounting_boundary_note_vi: string;
  total_net_revenue_vnd: number;
  cost_covered_revenue_vnd: number;
  uncovered_revenue_vnd: number;
  total_cogs_vnd: number | null;
  total_gross_profit_vnd: number | null;
  group_gross_margin_pct: number | null;
  previous_group_gross_margin_pct: number | null;
  margin_delta_pp: number | null;
  cost_coverage_pct: number | null;
  cost_basis_label_vi: string;
  loss_products_count: number;
  low_margin_products_count: number;
  missing_cost_products_count: number;
  can_use_profit_share_pie: boolean;
  category_profitability: AdvisorCategoryProfitItem[];
  top_signed_products: AdvisorProfitProductItem[];
  total_items: number;
  page: number;
  page_size: number;
  total_pages: number;
  items: AdvisorProfitProductItem[];
}

export interface AdvisorActionsResponse {
  scope: AdvisorScopeEcho;
  action_filter: string;
  priority_filter: string;
  total_actions: number;
  counts_by_code: Record<AdvisorActionCode, number>;
  counts_by_priority: Record<AdvisorPriorityLevel, number>;
  page: number;
  page_size: number;
  total_pages: number;
  items: AdvisorActionItem[];
}

export interface AdvisorItemDetailResponse {
  scope: AdvisorScopeEcho;
  sales: AdvisorSalesProductItem;
  daily_trend: AdvisorTrendPoint[];
  stock: AdvisorStockRiskItem | null;
  lots: InventoryLotItem[];
  profitability: AdvisorProfitProductItem | null;
  recommendation: AdvisorActionItem;
  cross_links: Record<string, string>;
}

export interface CreateInventoryLotPayload {
  location_id: string;
  product_id: string;
  lot_code: string;
  quantity: number;
  manufactured_date?: string | null;
  expiry_date?: string | null;
  expiry_date_type?: ExpiryDateType;
  received_date?: string | null;
  source_type?:
    | "MANUAL_ENTRY"
    | "CSV_IMPORT"
    | "PURCHASE_RECEIPT"
    | "OPENING_ASSIGNMENT";
  note?: string | null;
  idempotency_key?: string;
}

export interface UpdateInventoryLotStatusPayload {
  action: "QUARANTINE" | "RELEASE" | "INSPECT";
  quarantined_quantity?: number | null;
  note: string;
}

export interface LotCsvRowPreview {
  row_number: number;
  location_id: string | null;
  location_name: string | null;
  product_id: string | null;
  product_name: string | null;
  lot_code: string | null;
  quantity: number | null;
  manufactured_date: string | null;
  expiry_date: string | null;
  expiry_date_type: ExpiryDateType;
  status: "VALID" | "ERROR";
  error_message_vi: string | null;
}

export interface LotCsvImportPreviewResponse {
  total_rows: number;
  valid_rows: number;
  error_rows: number;
  can_commit: boolean;
  rows: LotCsvRowPreview[];
}

export interface LotCsvImportCommitResponse {
  idempotency_key: string;
  replayed: boolean;
  created_lots_count: number;
  total_assigned_units: number;
  lots: InventoryLotItem[];
}

export interface AdvisorActionHandoffPayload {
  product_id: string;
  action_code: AdvisorActionCode;
  location_id?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  period_days?: number;
  note?: string | null;
  idempotency_key: string;
}

export interface AdvisorActionHandoffResponse {
  replayed: boolean;
  proposal_id: string;
  proposal_code: string;
  proposal_status: string;
  title: string;
  decisions_href: string;
  note_vi: string;
}

export interface AdvisorAiTurn {
  role: "user" | "assistant";
  content: string;
}

export interface AdvisorAiExplainPayload {
  question: string;
  active_tab: AdvisorTabKey;
  start_date?: string | null;
  end_date?: string | null;
  period_days?: number;
  compare_mode?: MetricCompareMode;
  location_id?: string | null;
  category?: string | null;
  product_id?: string | null;
  history?: AdvisorAiTurn[];
  force_refresh?: boolean;
}

export interface AdvisorAiExplainResponse {
  summary_vi: string;
  key_findings_vi: string[];
  priority_actions_vi: string[];
  missing_data_notes_vi: string[];
  citations: AssistantCitationItem[];
  verification_status: string;
  verification_note_vi: string;
  provider_name: string;
  model_name: string | null;
  cache_hit: boolean;
  context_fingerprint: string;
  scope_summary_vi: string;
  cost_visibility: CostVisibility;
  disclaimer_vi: string;
  generated_at: string;
}
