export type DataMode =
  | "REAL_DATA"
  | "DEMO_SYNTHETIC_DATA"
  | "EXTERNAL_RESEARCH_DATA";

export type SourceLayer = "csv" | "gold_parquet";

export interface HealthDependencyCheck {
  component: string;
  label_vi: string;
  status: "HEALTHY" | "DEGRADED" | "UNHEALTHY" | "NOT_CONFIGURED";
  latency_ms?: number | null;
  detail_vi: string;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  service: string;
  version: string;
  environment: string;
  data_mode: DataMode;
  auth_status: "IMPLEMENTED";
  timestamp: string;
  readiness_status?: "READY" | "DEGRADED" | "NOT_READY";
  latency_ms?: number | null;
  checks?: HealthDependencyCheck[];
}

export interface DateRange {
  start_date: string;
  end_date: string;
}

export interface TopProductItem {
  rank: number;
  product_id: string;
  product_name: string;
  category: string;
  units_sold: number;
  revenue: number;
  total_cogs?: number | null;
  total_gross_profit?: number | null;
  gross_margin_pct?: number | null;
  cost_coverage_pct?: number | null;
}

export interface DashboardSummaryResponse {
  data_mode: DataMode;
  is_demo: boolean;
  source_label: string;
  source_name: string;
  source_layer?: SourceLayer;
  updated_at?: string | null;
  currency: string;
  date_range: DateRange | null;
  total_revenue: number;
  total_orders: number;
  total_units_sold: number;
  total_records: number;
  top_products: TopProductItem[];
}

export interface RevenueTrendPoint {
  date: string;
  revenue: number;
  orders_count: number;
  units_sold: number;
  total_cogs?: number | null;
  total_gross_profit?: number | null;
  gross_margin_pct?: number | null;
  cost_coverage_pct?: number | null;
}

export interface RevenueTrendResponse {
  data_mode: DataMode;
  is_demo: boolean;
  source_label: string;
  source_name: string;
  source_layer?: SourceLayer;
  updated_at?: string | null;
  currency: string;
  date_range: DateRange | null;
  points: RevenueTrendPoint[];
}

export interface CategoryBreakdownItem {
  category: string;
  revenue: number;
  units_sold: number;
  orders_count: number;
  product_count: number;
  share_percent: number;
  total_cogs?: number | null;
  total_gross_profit?: number | null;
  gross_margin_pct?: number | null;
  cost_coverage_pct?: number | null;
}

export interface ChannelBreakdownItem {
  channel: string;
  revenue: number;
  units_sold: number;
  orders_count: number;
  share_percent: number;
}

export interface AnalyticsFilterState {
  start_date: string | null;
  end_date: string | null;
  category: string | null;
  product_id?: string | null;
  channel?: string | null;
}

export interface BusinessAnalyticsResponse {
  data_mode: DataMode;
  is_demo: boolean;
  source_label: string;
  source_name: string;
  source_layer: SourceLayer;
  updated_at: string | null;
  currency: string;
  available_date_range: DateRange | null;
  available_categories: string[];
  available_channels?: string[];
  applied_filters: AnalyticsFilterState;
  total_revenue: number;
  total_orders: number;
  total_units_sold: number;
  total_records: number;
  average_order_value: number;
  total_cogs?: number | null;
  total_gross_profit?: number | null;
  gross_margin_pct?: number | null;
  cost_coverage_pct?: number | null;
  daily_trend: RevenueTrendPoint[];
  category_breakdown: CategoryBreakdownItem[];
  channel_breakdown?: ChannelBreakdownItem[];
  product_breakdown: TopProductItem[];
}

export type DashboardBranchScopeMode = "ALL_BRANCHES" | "SINGLE_BRANCH";

export interface DashboardBranchOptionItem {
  location_id: string;
  location_code: string;
  location_name: string;
  location_type: string;
}

export interface DashboardBranchSummaryTotals {
  revenue: number;
  orders_count: number;
  units_sold: number;
  aov: number;
  cogs: number | null;
  gross_profit: number | null;
  gross_margin_pct: number | null;
  cost_coverage_pct: number | null;
  previous_revenue: number | null;
  revenue_delta_vnd: number | null;
  revenue_growth_pct: number | null;
  previous_orders_count: number | null;
  orders_growth_pct: number | null;
  previous_gross_profit: number | null;
  gross_profit_delta_vnd: number | null;
  gross_profit_growth_pct: number | null;
}

export interface DashboardBranchOverviewItem {
  rank: number;
  location_id: string;
  location_code: string;
  location_name: string;
  location_type: string;
  revenue: number;
  orders_count: number;
  units_sold: number;
  aov: number;
  cogs: number | null;
  gross_profit: number | null;
  gross_margin_pct: number | null;
  cost_coverage_pct: number | null;
  revenue_share_pct: number;
  profit_share_pct: number | null;
  previous_revenue: number | null;
  growth_pct: number | null;
}

export interface DashboardBranchOverviewResponse {
  source_namespace: string;
  scope_mode: DashboardBranchScopeMode;
  location_access_mode: "ALL_LOCATIONS" | "SCOPED";
  selected_location_id: string | null;
  selected_location_name: string | null;
  currency: string;
  data_classification: DataMode;
  is_demo: boolean;
  gold_snapshot_id: string | null;
  updated_at: string | null;
  available_date_range: DateRange | null;
  effective_period: DateRange | null;
  comparison_period: DateRange | null;
  compare_mode: "none" | "previous_period" | "same_period_last_year";
  grain: "day" | "week" | "month";
  comparison_status:
    | "COMPUTED"
    | "PARTIAL_COMPARISON_WARNING"
    | "INSUFFICIENT_HISTORY"
    | "NOT_REQUESTED";
  coverage_pct: number;
  mapped_revenue: number;
  unmapped_revenue: number;
  reconciliation_delta: number;
  summary: DashboardBranchSummaryTotals;
  branches: DashboardBranchOverviewItem[];
  unknown_bucket: DashboardBranchOverviewItem | null;
  available_branches: DashboardBranchOptionItem[];
  available_categories: string[];
  available_channels: string[];
}

export interface BronzeBatchMetadata {
  batch_id: string;
  source_name: string;
  source_format: "csv";
  data_classification: DataMode;
  source_checksum_sha256: string;
  input_row_count: number;
  ingested_at: string;
  status: "INGESTED" | "REUSED_EXISTING_BATCH";
  raw_file_relpath: string;
}

export interface RejectedRecord {
  row_number: number;
  error_code: string;
  error_reason: string;
  raw_order_id: string | null;
  raw_product_id: string | null;
  raw_payload_json: string;
}

export interface DataQualityReport {
  batch_id: string;
  silver_run_id: string;
  source_name: string;
  source_checksum_sha256: string;
  data_classification: DataMode;
  checked_at: string;
  input_row_count: number;
  valid_row_count: number;
  rejected_row_count: number;
  rejection_rate: number;
  warning_count: number;
  error_breakdown: Record<string, number>;
  warning_breakdown: Record<string, number>;
  currencies_detected: string[];
  excluded_cancelled_count: number;
  assumptions_applied: string[];
  quality_gate_passed: boolean;
  failure_reason: string | null;
}

export interface GoldDatasetArtifact {
  dataset_name: string;
  parquet_relpath: string | null;
  row_count: number;
  schema_columns: string[];
  status: "PUBLISHED" | "SKIPPED_INSUFFICIENT_HISTORY";
  notes: string | null;
}

export interface LineageRecord {
  gold_run_id: string;
  silver_run_id: string;
  bronze_batch_id: string;
  silver_valid_parquet_relpath?: string | null;
  silver_rejected_parquet_relpath?: string | null;
  source_name: string;
  source_checksum_sha256: string;
  data_classification: DataMode;
  currency: string;
  period_start: string | null;
  period_end: string | null;
  published_at: string;
  gold_checks_passed: boolean;
  datasets: GoldDatasetArtifact[];
}

export type OperationalDbStatus =
  | "READY"
  | "NOT_CONFIGURED"
  | "SCHEMA_NOT_READY"
  | "UNAVAILABLE";

export interface LakehouseStatusResponse {
  lakehouse_mode: "LIGHTWEIGHT_MEDALLION";
  storage_engine: string;
  operational_db_status: OperationalDbStatus;
  gold_ready: boolean;
  bronze_batch_count: number;
  bronze_batches: BronzeBatchMetadata[];
  published_manifest: LineageRecord | null;
  latest_quality_report: DataQualityReport | null;
  rejected_records_preview: RejectedRecord[];
}

export interface ApiErrorPayload {
  error_code?: string;
  message?: string;
  details?: string[] | null;
}
