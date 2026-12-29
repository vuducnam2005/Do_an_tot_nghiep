import type { MetricCompareMode } from "@/types/metrics";

export type ReportType =
  | "executive_overview"
  | "product_catalog"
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

export type ReportExportFormat = "xlsx" | "csv";
export type ReportPeriodGrain = "week" | "month";

export type ReportStockLevelFilter =
  | "ALL"
  | "OUT_OF_STOCK"
  | "LOW_STOCK"
  | "IN_STOCK";

export type ReportProductStatusFilter = "ALL" | "ACTIVE" | "INACTIVE";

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
  sort_by?: string | null;
  sort_dir?: "asc" | "desc";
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
