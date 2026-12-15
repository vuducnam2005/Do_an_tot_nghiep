import type { DataMode, DateRange } from "@/types/dashboard";
import type { MetricCompareMode } from "@/types/metrics";

export type ReportType =
  | "executive_overview"
  | "multi_branch_consolidated"
  | "branch_profitability"
  | "daily_revenue"
  | "period_revenue"
  | "product_performance"
  | "store_performance"
  | "variance_comparison"
  | "data_quality_governance"
  | "current_inventory"
  | "revenue_forecast_7d";

export type ReportMarginBandFilter =
  | "ALL"
  | "LOSS"
  | "LOW_MARGIN"
  | "HEALTHY_MARGIN"
  | "HIGH_MARGIN"
  | "MISSING_COST";

export type ReportMarginBandCode = Exclude<ReportMarginBandFilter, "ALL">;

export type ReportExportFormat = "xlsx" | "csv";
export type ReportPeriodGrain = "week" | "month";

export type ReportStockLevelFilter =
  | "ALL"
  | "OUT_OF_STOCK"
  | "LOW_STOCK"
  | "IN_STOCK";

export type ReportProductStatusFilter = "ALL" | "ACTIVE" | "INACTIVE";

export type ReportInventoryStatusCode =
  | "OUT_OF_STOCK"
  | "LOW_STOCK"
  | "IN_STOCK"
  | "THRESHOLD_NOT_SET";

export type ReportSourceLayer =
  | "csv"
  | "gold_parquet"
  | "operational_db"
  | "ml_artifact"
  | "quality_governance";

export type ReportDeliveryProviderStatus =
  | "READY"
  | "DISABLED"
  | "NOT_CONFIGURED";

export type ReportDeliveryAttemptStatus =
  | "NOT_REQUESTED"
  | "PENDING"
  | "BLOCKED_SERVICE_DISABLED"
  | "BLOCKED_POLICY_DISABLED"
  | "BLOCKED_RECIPIENT_NOT_AUTHORIZED"
  | "FAILED_PROVIDER"
  | "DELIVERED";

export type ReportsWorkspaceTab = "preview" | "templates" | "history";

export interface ReportColumnMeta {
  key: string;
  label: string;
  align: "left" | "right" | "center";
}

export interface ReportFilterState {
  start_date: string | null;
  end_date: string | null;
  category: string | null;
  channel: string | null;
  product_id: string | null;
  location_id: string | null;
  location: string | null;
  grain: ReportPeriodGrain | null;
  compare_mode: MetricCompareMode;
  stock_level: ReportStockLevelFilter;
  status: ReportProductStatusFilter;
  margin_band?: ReportMarginBandFilter;
  q: string | null;
}

export interface ReportAvailableFilters {
  date_range: DateRange | null;
  categories: string[];
  channels: string[];
  locations: string[];
}

export interface ReportSummaryMetrics {
  total_rows: number;
  total_revenue: number | null;
  total_distinct_orders: number | null;
  total_units_sold: number | null;
  average_order_value: number | null;
  previous_revenue: number | null;
  delta_revenue_vnd: number | null;
  pct_change: number | null;
  coverage_pct: number | null;
  mapped_revenue_vnd: number | null;
  unmapped_revenue_vnd: number | null;
  quality_overall_score_pct: number | null;
  contracts_compliant_count: number | null;
  contracts_total_count: number | null;
  freshness_sla_status: string | null;
  total_products: number | null;
  total_locations: number | null;
  total_location_rows: number | null;
  total_quantity_on_hand: number | null;
  out_of_stock_rows: number | null;
  low_stock_rows: number | null;
  missing_threshold_rows: number | null;
  snapshot_date_min: string | null;
  snapshot_date_max: string | null;
  forecast_horizon: number | null;
  forecast_start_date: string | null;
  forecast_end_date: string | null;
  total_forecast_revenue: number | null;
  interval_status: string | null;
  confidence_level: number | null;
  model_id: string | null;
  total_cogs?: number | null;
  total_gross_profit?: number | null;
  gross_margin_pct?: number | null;
  cost_coverage_pct?: number | null;
  reconciliation_delta_vnd?: number | null;
  cost_visibility?: "VISIBLE" | "RESTRICTED" | null;
}

export interface ReportDailyRevenueRow {
  row_kind: "daily_revenue";
  date: string;
  revenue: number;
  distinct_orders: number;
  units_sold: number;
}

export interface ReportPeriodRevenueRow {
  row_kind: "period_revenue";
  period_label: string;
  bucket_start: string;
  bucket_end: string;
  in_scope_days: number;
  expected_calendar_days: number;
  completeness_label: string;
  revenue: number;
  distinct_orders: number;
  units_sold: number;
  average_order_value: number | null;
  comparison_revenue: number | null;
  delta_revenue_vnd: number | null;
  pct_change: number | null;
  comparison_status_label: string;
}

export interface ReportProductPerformanceRow {
  row_kind: "product_performance";
  rank: number;
  product_id: string;
  product_name: string;
  category: string;
  units_sold: number;
  revenue: number;
  distinct_orders: number;
}

export interface ReportStorePerformanceRow {
  row_kind: "store_performance";
  store_name: string;
  store_code: string;
  mapping_label: string;
  revenue: number;
  share_pct: number;
  distinct_orders: number;
  units_sold: number;
  previous_revenue: number | null;
  delta_revenue_vnd: number | null;
  pct_change: number | null;
}

export interface ReportVarianceComparisonRow {
  row_kind: "variance_comparison";
  bridge_group: string;
  item_label: string;
  previous_revenue_vnd: number | null;
  current_revenue_vnd: number | null;
  delta_revenue_vnd: number;
  pct_change: number | null;
  share_of_change_pct: number | null;
  interpretation_note: string;
}

export interface ReportDataQualityRow {
  row_kind: "data_quality_governance";
  dataset_key: string;
  dataset_label: string;
  contract_version: string;
  compliance_label: string;
  row_count: number;
  max_null_pct: number;
  duplicate_key_rows: number;
  freshness_label: string;
  detail_note: string;
}

export interface ReportInventoryRow {
  row_kind: "current_inventory";
  snapshot_date: string | null;
  product_id: string;
  product_name: string;
  category: string;
  location: string;
  unit: string | null;
  quantity_on_hand: number;
  reorder_level: number | null;
  stock_status: ReportInventoryStatusCode;
  stock_status_label: string;
  product_status: "ACTIVE" | "INACTIVE";
}

export interface ReportForecastRow {
  row_kind: "revenue_forecast_7d";
  step: number;
  forecast_date: string;
  predicted_revenue: number;
  lower_bound: number | null;
  upper_bound: number | null;
  confidence_level: number | null;
}

export interface ReportMultiBranchRow {
  row_kind: "multi_branch_consolidated";
  rank: number;
  location_id: string;
  location_code: string;
  location_name: string;
  location_type: string;
  orders_count: number;
  units_sold: number;
  revenue: number;
  cogs: number | null;
  gross_profit: number | null;
  gross_margin_pct: number | null;
  cost_coverage_pct: number | null;
  aov: number | null;
  revenue_share_pct: number;
  profit_share_pct: number | null;
  previous_revenue: number | null;
  revenue_growth_pct: number | null;
  profit_growth_pct: number | null;
  latest_closing_status: string;
  latest_closing_date: string | null;
}

export interface ReportBranchProfitabilityRow {
  row_kind: "branch_profitability";
  rank: number;
  location_id: string;
  location_name: string;
  product_id: string;
  product_name: string;
  category: string;
  avg_cost_price: number | null;
  avg_selling_price: number | null;
  quantity_sold: number;
  revenue: number;
  cogs: number | null;
  gross_profit: number | null;
  gross_margin_pct: number | null;
  margin_band: ReportMarginBandCode;
  cost_basis_source: string;
}

export interface ReportExecutiveOverviewRow {
  row_kind: "executive_overview";
  section_vi: string;
  metric_label_vi: string;
  value_display: string;
  comparison_display: string | null;
  note_vi: string | null;
}

export type ReportRowItem =
  | ReportExecutiveOverviewRow
  | ReportMultiBranchRow
  | ReportBranchProfitabilityRow
  | ReportDailyRevenueRow
  | ReportPeriodRevenueRow
  | ReportProductPerformanceRow
  | ReportStorePerformanceRow
  | ReportVarianceComparisonRow
  | ReportDataQualityRow
  | ReportInventoryRow
  | ReportForecastRow;

export interface ReportPagination {
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ReportPreviewResponse {
  report_type: ReportType;
  report_title: string;
  currency: string;
  data_classification: DataMode;
  is_demo: boolean;
  source_layer: ReportSourceLayer;
  source_name: string;
  metric_registry_version: string;
  updated_at: string | null;
  snapshot_token: string;
  snapshot_label: string;
  applied_filters: ReportFilterState;
  available_filters: ReportAvailableFilters;
  summary: ReportSummaryMetrics;
  columns: ReportColumnMeta[];
  rows: ReportRowItem[];
  pagination: ReportPagination;
}

export interface ReportTemplateVersionItem {
  version_id: string;
  version_number: number;
  report_type: ReportType;
  default_format: ReportExportFormat;
  filters: ReportFilterState;
  change_note: string | null;
  created_by_username: string | null;
  created_at: string;
}

export interface ReportTemplateItem {
  template_id: string;
  source_namespace: string;
  template_name: string;
  description: string | null;
  report_type: ReportType;
  report_title: string;
  default_format: ReportExportFormat;
  filters: ReportFilterState;
  location_id: string | null;
  is_shared: boolean;
  is_owner: boolean;
  owner_username: string | null;
  status: "ACTIVE" | "ARCHIVED";
  current_version: number;
  versions: ReportTemplateVersionItem[];
  created_at: string;
  updated_at: string;
}

export interface CreateReportTemplatePayload {
  template_name: string;
  description?: string | null;
  report_type: ReportType;
  default_format?: ReportExportFormat;
  filters?: Partial<ReportFilterState>;
  is_shared?: boolean;
  change_note?: string | null;
}

export interface UpdateReportTemplatePayload {
  template_name?: string;
  description?: string | null;
  report_type?: ReportType;
  default_format?: ReportExportFormat;
  filters?: Partial<ReportFilterState>;
  is_shared?: boolean;
  status?: "ACTIVE" | "ARCHIVED";
  change_note?: string | null;
}

export interface ReportExportRunItem {
  export_id: string;
  source_namespace: string;
  template_id: string | null;
  template_name: string | null;
  template_version: number | null;
  job_id: string | null;
  report_type: ReportType;
  report_title: string;
  export_format: ReportExportFormat;
  trigger_type: "INTERACTIVE" | "QUEUED_JOB" | "SCHEDULED_JOB";
  filters: ReportFilterState;
  location_id: string | null;
  source_layer: string | null;
  data_classification: string | null;
  metric_registry_version: string;
  snapshot_token: string | null;
  snapshot_label: string | null;
  row_count: number | null;
  file_size_bytes: number | null;
  artifact_filename: string | null;
  artifact_sha256: string | null;
  has_download: boolean;
  status: "QUEUED" | "RUNNING" | "SUCCEEDED" | "FAILED";
  error_code: string | null;
  error_message: string | null;
  delivery_status: ReportDeliveryAttemptStatus;
  delivery_detail: string | null;
  requested_recipients: string[];
  requested_by_username: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface EnqueueReportExportPayload {
  report_type: ReportType;
  export_format?: ReportExportFormat;
  template_id?: string | null;
  filters?: Partial<ReportFilterState>;
  recipients?: string[];
  idempotency_key?: string | null;
}

export interface ReportDeliveryPolicyPublic {
  policy_id: string;
  source_namespace: string;
  provider_status: ReportDeliveryProviderStatus;
  provider_message: string;
  sender_address: string | null;
  is_enabled: boolean;
  authorized_recipients: string[];
  require_non_empty_rows: boolean;
  notes: string | null;
  updated_at: string;
}

export interface UpdateReportDeliveryPolicyPayload {
  is_enabled: boolean;
  authorized_recipients: string[];
  require_non_empty_rows: boolean;
  notes?: string | null;
}

export interface TriggerReportDeliveryPayload {
  recipients: string[];
}

export interface ReportDeliveryLogItem {
  delivery_id: string;
  export_id: string;
  recipient_email: string;
  subject: string;
  delivery_status:
    | "BLOCKED_SERVICE_DISABLED"
    | "BLOCKED_POLICY_DISABLED"
    | "BLOCKED_RECIPIENT_NOT_AUTHORIZED"
    | "FAILED_PROVIDER"
    | "DELIVERED";
  status_reason: string;
  requested_by_username: string | null;
  attempted_at: string;
  delivered_at: string | null;
}

export interface ReportScheduleSummary {
  schedule_id: string;
  name: string;
  description: string | null;
  job_type:
    | "SOURCE_SYNC"
    | "REPORT_SNAPSHOT"
    | "ML_FORECAST_RETRAIN"
    | "ALERT_EVALUATION";
  target_ref: string | null;
  target_label: string | null;
  location_public_id: string | null;
  location_name: string | null;
  interval_minutes: number;
  timezone: string;
  is_enabled: boolean;
  max_retries: number;
  retry_backoff_seconds: number;
  next_run_at: string | null;
  last_run_at: string | null;
  last_success_at: string | null;
  last_status: string;
  last_duration_ms: number | null;
  last_error_code: string | null;
  last_error_message: string | null;
  consecutive_failures: number;
  created_by_username: string | null;
  created_at: string;
  updated_at: string;
}

export interface ReportBrandProfilePublic {
  brand_display_name: string;
  brand_tagline_vi: string | null;
  primary_color_hex: string;
  secondary_color_hex: string;
  accent_color_hex: string;
  logo_url: string | null;
  report_header_footer_vi: string | null;
  enforce_brand_on_reports: boolean;
}

export interface ReportsWorkspaceResponse {
  source_namespace: string;
  templates: ReportTemplateItem[];
  export_runs: ReportExportRunItem[];
  schedules: ReportScheduleSummary[];
  delivery_policy: ReportDeliveryPolicyPublic;
  delivery_logs: ReportDeliveryLogItem[];
  brand_profile?: ReportBrandProfilePublic | null;
}
