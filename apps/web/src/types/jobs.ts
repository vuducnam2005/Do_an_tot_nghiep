export type ScheduleJobType =
  | "SOURCE_SYNC"
  | "REPORT_SNAPSHOT"
  | "ML_FORECAST_RETRAIN"
  | "ALERT_EVALUATION";

export type UnifiedTaskCategory =
  | ScheduleJobType
  | "SALES_IMPORT_PUBLISH";

export type JobStatus =
  | "QUEUED"
  | "RUNNING"
  | "SUCCEEDED"
  | "FAILED"
  | "CANCELLED";

export type ScheduleLastStatus = "NEVER_RUN" | JobStatus;
export type LateArrivalAction =
  | "ACCEPT_AND_REPUBLISH"
  | "REQUIRE_REOPEN"
  | "REJECT_LATE";

export type ReportSnapshotTarget =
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

export interface JobScheduleItem {
  schedule_id: string;
  name: string;
  description: string | null;
  job_type: ScheduleJobType;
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
  last_status: ScheduleLastStatus;
  last_duration_ms: number | null;
  last_error_code: string | null;
  last_error_message: string | null;
  consecutive_failures: number;
  created_by_username: string | null;
  created_at: string;
  updated_at: string;
}

export interface CreateSchedulePayload {
  name: string;
  description?: string | null;
  job_type: ScheduleJobType;
  target_ref?: string | null;
  location_public_id?: string | null;
  interval_minutes: number;
  is_enabled?: boolean;
  max_retries?: number;
  retry_backoff_seconds?: number;
  report_type?: ReportSnapshotTarget | null;
  export_format?: "xlsx" | "csv";
}

export interface UpdateSchedulePayload {
  name?: string;
  description?: string | null;
  interval_minutes?: number;
  is_enabled?: boolean;
  max_retries?: number;
  retry_backoff_seconds?: number;
}

export interface EnqueueJobPayload {
  job_type: ScheduleJobType;
  target_ref?: string | null;
  location_public_id?: string | null;
  report_type?: ReportSnapshotTarget | null;
  export_format?: "xlsx" | "csv";
  max_attempts?: number;
  idempotency_key?: string | null;
}

export interface PlatformJobItem {
  job_id: string;
  job_type: ScheduleJobType;
  trigger_type: "MANUAL" | "SCHEDULED";
  target_ref: string | null;
  schedule_id: string | null;
  schedule_name: string | null;
  location_public_id: string | null;
  location_name: string | null;
  status: JobStatus;
  checkpoint: string;
  attempt_count: number;
  max_attempts: number;
  duration_ms: number | null;
  summary: Record<string, unknown> | null;
  has_artifact: boolean;
  artifact_filename: string | null;
  error_code: string | null;
  error_message: string | null;
  requested_by_username: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface UnifiedTaskItem {
  task_id: string;
  task_source: "PLATFORM" | "SALES_IMPORT";
  job_type: UnifiedTaskCategory;
  trigger_type: string;
  title: string;
  target_ref: string | null;
  schedule_id: string | null;
  schedule_name: string | null;
  batch_id: string | null;
  batch_group_id: string | null;
  location_public_id: string | null;
  location_name: string | null;
  status: JobStatus;
  checkpoint: string;
  attempt_count: number;
  max_attempts: number;
  duration_ms: number | null;
  summary: Record<string, unknown> | null;
  has_artifact: boolean;
  artifact_filename: string | null;
  error_code: string | null;
  error_message: string | null;
  requested_by_username: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  can_retry: boolean;
  can_cancel: boolean;
}

export interface MultiFileQueueGroupItem {
  batch_group_id: string;
  total_files: number;
  queued_count: number;
  running_count: number;
  succeeded_count: number;
  failed_count: number;
  cancelled_count: number;
  total_orders_committed: number;
  latest_snapshot_watermark: number | null;
  filenames: string[];
  created_at: string;
}

export interface IngestionPolicyPublic {
  policy_id: string;
  source_namespace: string;
  watermark_date: string | null;
  late_arrival_lookback_days: number;
  late_arrival_action: LateArrivalAction;
  reopen_window_active: boolean;
  reopen_start_date: string | null;
  reopen_end_date: string | null;
  reopen_expires_at: string | null;
  reopen_reason: string | null;
  updated_at: string;
}

export interface UpdateIngestionPolicyPayload {
  late_arrival_lookback_days: number;
  late_arrival_action: LateArrivalAction;
  reason?: string | null;
}

export interface ReopenWatermarkPayload {
  reopen_start_date: string;
  reopen_end_date?: string | null;
  duration_hours: number;
  reason: string;
}

export interface ReopenEventItem {
  event_id: string;
  event_type:
    | "POLICY_UPDATED"
    | "WINDOW_REOPENED"
    | "LATE_ARRIVAL_ACCEPTED"
    | "LATE_ARRIVAL_BLOCKED";
  min_order_date: string | null;
  max_order_date: string | null;
  watermark_before: string | null;
  watermark_after: string | null;
  late_days_behind: number | null;
  source_ref: string | null;
  reason: string;
  actor_username: string | null;
  created_at: string;
}

export interface CapabilityItem {
  job_type: UnifiedTaskCategory;
  title: string;
  schedulable: boolean;
  available: boolean;
  reason_if_unavailable: string | null;
}

export interface DomainFreshnessSummary {
  gold_published_at: string | null;
  gold_snapshot_id: string | null;
  gold_version: number | null;
  forecast_generated_at: string | null;
  forecast_status: string | null;
  forecast_model_id: string | null;
  source_last_sync_at: string | null;
  source_last_sync_status: string | null;
  active_schedule_count: number;
  active_15m_sync_schedule: boolean;
  sync_schedule_interval_minutes: number | null;
  next_scheduled_run_at: string | null;
  queued_jobs_count: number;
  running_jobs_count: number;
  failed_jobs_count: number;
  last_job_duration_ms: number | null;
}

export interface JobsOverviewResponse {
  schedules: JobScheduleItem[];
  tasks: UnifiedTaskItem[];
  multi_file_queues: MultiFileQueueGroupItem[];
  policy: IngestionPolicyPublic;
  reopen_events: ReopenEventItem[];
  freshness: DomainFreshnessSummary;
  capabilities: CapabilityItem[];
}
