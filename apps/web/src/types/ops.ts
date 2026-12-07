export type DependencyComponent =
  | "operational_db"
  | "schema_alignment"
  | "analytics_store"
  | "background_workers";

export type DependencyProbeStatus =
  | "HEALTHY"
  | "DEGRADED"
  | "UNHEALTHY"
  | "NOT_CONFIGURED";

export type OpsReadinessStatus = "READY" | "DEGRADED" | "NOT_READY";
export type OpsEnvName = "development" | "staging" | "local_release";
export type OpsDeployEventType =
  | "RELEASE_PACKAGED"
  | "STAGING_PREFLIGHT"
  | "READINESS_VERIFIED"
  | "DEPLOY_STARTED"
  | "DEPLOY_SUCCEEDED"
  | "DEPLOY_FAILED"
  | "ROLLBACK_EXECUTED";
export type OpsDeployStatus = "RECORDED" | "VERIFIED" | "FAILED" | "ROLLED_BACK";
export type OpsVerificationKind =
  | "LOAD_BASELINE"
  | "SECURITY_SCAN"
  | "RELEASE_REPRO"
  | "CI_LOCAL_GATE"
  | "COMPAT_CHECK";
export type OpsVerificationStatus = "PASSED" | "FAILED" | "PARTIAL";

export interface DependencyProbeItem {
  component: DependencyComponent;
  label_vi: string;
  status: DependencyProbeStatus;
  latency_ms: number | null;
  detail_vi: string;
}

export interface OpsReadinessResponse {
  readiness_status: OpsReadinessStatus;
  service: string;
  version: string;
  environment: string;
  checked_at: string;
  total_latency_ms: number;
  checks: DependencyProbeItem[];
}

export interface OpsRouteGroupStats {
  route_group: string;
  request_count: number;
  success_2xx_count: number;
  client_4xx_count: number;
  server_5xx_count: number;
  latency_p50_ms: number;
  latency_p95_ms: number;
  latency_p99_ms: number;
  avg_latency_ms: number;
}

export interface OpsTelemetrySummary {
  window_samples: number;
  buffer_capacity: number;
  request_count: number;
  success_2xx_count: number;
  client_4xx_count: number;
  server_5xx_count: number;
  error_5xx_rate_pct: number;
  latency_p50_ms: number;
  latency_p95_ms: number;
  latency_p99_ms: number;
  avg_latency_ms: number;
  by_group: OpsRouteGroupStats[];
}

export interface OpsResourceMetrics {
  process_rss_mb: number;
  process_cpu_seconds: number;
  uptime_seconds: number;
  active_threads: number;
  disk_free_mb: number;
  disk_used_pct: number;
}

export interface OpsQueueTelemetry {
  platform_queued: number;
  platform_running: number;
  platform_failed: number;
  platform_stale_leases: number;
  sales_imports_queued: number;
  sales_imports_failed: number;
  enabled_schedules_count: number;
  sales_worker_alive: boolean | null;
  platform_worker_alive: boolean | null;
}

export interface OpsTelemetryRollupItem {
  rollup_id: string;
  window_label: string;
  route_group: string;
  request_count: number;
  server_5xx_count: number;
  latency_p50_ms: number;
  latency_p95_ms: number;
  latency_p99_ms: number;
  process_rss_mb: number;
  disk_free_mb: number;
  recorded_at: string;
}

export interface OpsDeploymentEventItem {
  event_id: string;
  environment_name: OpsEnvName;
  release_version: string;
  git_revision: string | null;
  event_type: OpsDeployEventType;
  status: OpsDeployStatus;
  target_ref: string | null;
  artifact_sha256: string | null;
  notes_vi: string | null;
  is_live_cloud_deploy: boolean;
  actor_username: string;
  created_at: string;
}

export interface OpsVerificationRunItem {
  run_id: string;
  run_kind: OpsVerificationKind;
  status: OpsVerificationStatus;
  summary: Record<string, unknown>;
  artifact_sha256: string | null;
  duration_ms: number;
  actor_username: string;
  created_at: string;
}

export interface OpsCompatContractResponse {
  api_prefix: string;
  app_version: string;
  openapi_paths_count: number;
  required_headers: string[];
  cache_control_sensitive: string;
  cache_control_static: string;
  staging_isolation_verified: boolean;
  remote_ci_status: string;
}

export interface OpsOverviewResponse {
  can_manage_ops: boolean;
  readiness: OpsReadinessResponse;
  telemetry: OpsTelemetrySummary;
  resources: OpsResourceMetrics;
  queues: OpsQueueTelemetry;
  compat_contract: OpsCompatContractResponse;
  recent_rollups: OpsTelemetryRollupItem[];
  recent_deployments: OpsDeploymentEventItem[];
  recent_verifications: OpsVerificationRunItem[];
}

export interface OpsOverviewSummaryResponse {
  can_manage_ops: boolean;
  readiness_status: OpsReadinessStatus;
  request_count: number;
  server_5xx_count: number;
  latency_p50_ms: number;
  latency_p95_ms: number;
  queued_total: number;
  failed_jobs_total: number;
  latest_deploy_event_type: string | null;
  latest_deploy_status: string | null;
  latest_deploy_at: string | null;
  latest_security_scan_status: string | null;
  latest_load_status: string | null;
  checked_at: string;
}

export interface RecordDeploymentEventPayload {
  environment_name: OpsEnvName;
  release_version: string;
  git_revision?: string | null;
  event_type: OpsDeployEventType;
  status: OpsDeployStatus;
  target_ref?: string | null;
  artifact_sha256?: string | null;
  notes_vi?: string | null;
}
