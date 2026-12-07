import type { DataMode, DateRange, SourceLayer } from "@/types/dashboard";

export type WindowDays = 7 | 14 | 30;
export type OverviewStatus = "READY" | "PARTIAL" | "EMPTY";
export type RuleId = "R1" | "R2" | "R3";
export type RuleCode =
  | "REVENUE_DECLINE"
  | "PRODUCT_REVENUE_CONCENTRATION"
  | "CATEGORY_REVENUE_CONCENTRATION";
export type RuleStatus =
  | "TRIGGERED"
  | "NOT_TRIGGERED"
  | "INSUFFICIENT_DATA"
  | "NOT_APPLICABLE";
export type RuleSeverity = "WARNING" | "INFO";

export type InventorySnapshotStatus =
  | "READY"
  | "NO_PRODUCTS"
  | "NO_INVENTORY_SNAPSHOT"
  | "UNAVAILABLE"
  | "SOURCE_MISMATCH";

export type ProvenanceAlignmentStatus = "MATCHED" | "SOURCE_MISMATCH" | "UNAVAILABLE";

export type ProductAlertType =
  | "OUT_OF_STOCK_WITH_DEMAND"
  | "OUT_OF_STOCK"
  | "HIGH_DEMAND_LOW_STOCK"
  | "BELOW_REORDER_POINT"
  | "MISSING_PRODUCT_DATA"
  | "SLOW_MOVING_HIGH_STOCK"
  | "HEALTHY";

export type ProductAlertSeverity =
  | "CRITICAL"
  | "WARNING"
  | "INFO"
  | "INSUFFICIENT_DATA";

export type AlertFilter =
  | "ALL"
  | "ATTENTION"
  | "OUT_OF_STOCK"
  | "LOW_STOCK"
  | "MISSING_DATA"
  | "HIGH_STOCK";

export type ForecastContextStatus =
  | "READY"
  | "SOURCE_MISMATCH"
  | "NOT_TRAINED"
  | "UNAVAILABLE";

export interface AppliedRecommendationsFilter {
  window_days: WindowDays;
  as_of_date: string | null;
  category: string | null;
}

export interface AppliedProductAlertFilter {
  q: string | null;
  alert_filter: AlertFilter;
}

export interface PeriodSummary {
  start_date: string | null;
  end_date: string | null;
  expected_days: number;
  observed_days: number;
  total_revenue: number;
  total_orders: number;
  total_units_sold: number;
  total_records: number;
  average_order_value: number;
}

export interface RevenueDeclineEvidence {
  evidence_type: "REVENUE_COMPARISON";
  currency: string;
  current_revenue: number;
  previous_revenue: number;
  absolute_change: number;
  change_percent: number | null;
  current_observed_days: number;
  previous_observed_days: number;
  expected_days: number;
}

export interface ConcentrationEvidence {
  evidence_type: "PRODUCT_CONCENTRATION" | "CATEGORY_CONCENTRATION";
  currency: string;
  entity_id: string | null;
  entity_name: string;
  category: string | null;
  entity_revenue: number;
  total_revenue: number;
  share_percent: number;
  entity_units_sold: number;
  observed_days: number;
  expected_days: number;
}

export type RuleEvidence = RevenueDeclineEvidence | ConcentrationEvidence;

export interface RuleEvaluationItem {
  rule_id: RuleId;
  rule_code: RuleCode;
  title: string;
  status: RuleStatus;
  reason_code: string | null;
  severity: RuleSeverity;
  metric_name: string;
  threshold_label: string;
  threshold_value: number;
  observed_value: number | null;
  summary: string;
  suggested_actions: string[];
  limitations: string[];
  evidence: RuleEvidence | null;
}

export interface InventorySummary {
  status: InventorySnapshotStatus;
  has_snapshot: boolean;
  provenance_status: ProvenanceAlignmentStatus;
  provenance_message: string | null;
  snapshot_date: string | null;
  total_active_products: number;
  total_catalog_products: number;
  total_on_hand_units: number | null;
  ledger_active?: boolean;
  total_in_transit_units?: number;
  total_pending_po_inbound_units?: number;
  total_owned_units?: number | null;
  locations_count: number;
  out_of_stock_count: number;
  low_stock_count: number;
  attention_count: number;
  high_stock_count: number;
  missing_data_count: number;
  unmatched_sales_products_count: number;
}

export interface DecisionReviewSummary {
  review_id: string;
  target_key: string;
  review_status: "ACKNOWLEDGED";
  alert_type: string;
  note: string | null;
  reviewed_by_username: string;
  reviewed_by_display_name: string;
  reviewed_at: string;
}

export interface ProductDecisionAlertItem {
  target_key: string;
  product_id: string;
  catalog_public_id: string | null;
  product_name: string;
  category: string;
  unit: string | null;
  product_status: "ACTIVE" | "INACTIVE" | "MISSING_IN_CATALOG";
  alert_type: ProductAlertType;
  severity: ProductAlertSeverity;
  alert_label: string;
  summary: string;
  on_hand_quantity: number | null;
  sellable_quantity?: number | null;
  in_transit_inbound_quantity?: number;
  pending_po_inbound_quantity?: number;
  preferred_supplier_name?: string | null;
  preferred_lead_time_days?: number | null;
  preferred_moq_base_units?: number | null;
  preferred_safety_stock_units?: number | null;
  reorder_point: number | null;
  threshold_gap: number | null;
  units_sold_in_window: number;
  revenue_in_window: number;
  avg_daily_units_sold: number;
  estimated_days_of_cover: number | null;
  observed_days: number;
  expected_days: number;
  selling_price: string | null;
  cost_price: string | null;
  currency: string;
  suggested_order_quantity: number | null;
  suggested_order_note: string;
  limitations: string[];
  review: DecisionReviewSummary | null;
}

export interface ForecastContextSummary {
  status: ForecastContextStatus;
  forecast_horizon: number | null;
  forecast_start_date: string | null;
  forecast_end_date: string | null;
  cutoff_date: string | null;
  total_forecast_revenue: number | null;
  currency: string | null;
  data_classification: string | null;
  source_fingerprint: string | null;
  message: string;
}

export interface DecisionReviewRequestPayload {
  target_key: string;
  external_product_id?: string | null;
  alert_type: ProductAlertType;
  window_days: WindowDays;
  as_of_date?: string | null;
  note?: string | null;
}

export interface RecommendationsOverviewResponse {
  data_mode: DataMode;
  is_demo: boolean;
  source_label: string;
  source_layer: SourceLayer;
  updated_at: string | null;
  currency: string;
  rule_set_version: "ds-06-v1";
  inventory_rule_set_version?: "decisions-18-v2";
  method: "RULE_BASED";
  status: OverviewStatus;
  available_date_range: DateRange | null;
  available_categories: string[];
  applied_filters: AppliedRecommendationsFilter;
  applied_product_filters?: AppliedProductAlertFilter;
  current_period: PeriodSummary;
  previous_period: PeriodSummary;
  triggered_count: number;
  rules: RuleEvaluationItem[];
  inventory_summary: InventorySummary;
  product_alerts: ProductDecisionAlertItem[];
  total_product_alerts: number;
  forecast_context: ForecastContextSummary;
  limitations: string[];
  disclaimer: string;
}
