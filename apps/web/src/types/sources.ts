import type { DataMode } from "@/types/dashboard";

export type ConnectorType =
  | "MANUAL_FILE"
  | "REST_API_READ"
  | "WEBHOOK_INTAKE"
  | "POSTGRES_READ"
  | "MYSQL_READ"
  | "SQLSERVER_READ"
  | "POS_HTTP_READ"
  | "ERP_HTTP_READ"
  | "CDC_EVENT_INTAKE";

export type SourceStatus = "ACTIVE" | "PAUSED" | "ERROR" | "UNCONFIGURED";
export type SyncRunStatus = "NEVER_RUN" | "RUNNING" | "SUCCEEDED" | "FAILED";
export type SyncTriggerType =
  | "MANUAL"
  | "TEST_CONNECTION"
  | "WEBHOOK"
  | "SCHEDULED"
  | "BACKFILL"
  | "CDC"
  | "REPLAY"
  | "DISCOVERY";
export type SyncModeType =
  | "MANUAL_BATCH"
  | "BATCH_INCREMENTAL"
  | "EVENT_DRIVEN_WEBHOOK"
  | "CDC_EVENT_INTAKE";
export type SchemaDriftPolicy =
  | "ALLOW_ADDITIVE"
  | "WARN_ON_DRIFT"
  | "BLOCK_ON_BREAKING";
export type SchemaDriftStatus =
  | "INITIAL"
  | "UNCHANGED"
  | "ADDITIVE"
  | "BREAKING";
export type ApiKeyScope =
  | "sources:webhook_ingest"
  | "sources:cdc_ingest"
  | "sources:read";
export type DatabaseTlsMode =
  | "REQUIRE"
  | "VERIFY_CA"
  | "VERIFY_FULL"
  | "PREFER_DEV_LOOPBACK";
export type CdcOperationType =
  | "INSERT"
  | "UPDATE"
  | "UPSERT"
  | "DELETE"
  | "SNAPSHOT";
export type CdcEventStatus =
  | "COMMITTED"
  | "DUPLICATE_IGNORED"
  | "QUARANTINED"
  | "DEAD_LETTERED"
  | "REPLAYED";
export type DeadLetterStage =
  | "VALIDATION"
  | "SCHEMA_DRIFT"
  | "LATE_ARRIVAL"
  | "CONFLICT"
  | "TOMBSTONE"
  | "COMMIT";
export type DeadLetterStatus = "PENDING" | "REPLAYED" | "DISMISSED";
export type ReconciliationStatus =
  | "MATCHED"
  | "DISCREPANCY_FOUND"
  | "SOURCE_UNAVAILABLE";

export interface RestConnectorConfig {
  base_url: string;
  endpoint_path: string;
  items_json_path: string;
  next_cursor_json_path?: string | null;
  cursor_param: string;
  from_param: string;
  to_param: string;
  auth_header_name: string;
  auth_scheme: "Bearer" | "ApiKey" | "None";
  proxy_url?: string | null;
  field_mapping: Record<string, string>;
}

export interface DatabaseConnectorConfig {
  host: string;
  port: number;
  database_name: string;
  username: string;
  allowed_schema: string;
  source_table: string;
  watermark_column: string;
  tiebreaker_column: string;
  order_date_column: string;
  tls_mode: DatabaseTlsMode;
  connect_timeout_seconds: number;
  statement_timeout_ms: number;
  batch_size: number;
  field_mapping: Record<string, string>;
}

export interface PosErpConnectorConfig {
  provider_profile: string;
  base_url: string;
  endpoint_path: string;
  items_json_path: string;
  lines_json_path?: string | null;
  next_cursor_json_path?: string | null;
  cursor_param: string;
  from_param: string;
  to_param: string;
  auth_header_name: string;
  auth_scheme: "Bearer" | "ApiKey" | "None";
  proxy_url?: string | null;
  status_field: string;
  exclude_statuses: string[];
  default_channel: string;
  field_mapping: Record<string, string>;
}

export interface WebhookSourceConfig {
  event_types: string[];
  field_mapping: Record<string, string>;
}

export interface CdcSourceConfig {
  stream_name: string;
  allowed_operations: CdcOperationType[];
  expected_schema_version: string;
  max_lateness_seconds: number;
  field_mapping: Record<string, string>;
}

export interface DataSourcePublic {
  source_id: string;
  source_namespace: string;
  name: string;
  description: string | null;
  connector_type: ConnectorType;
  provider_profile: string | null;
  sync_mode: SyncModeType;
  schema_drift_policy: SchemaDriftPolicy;
  sla_target_seconds: number | null;
  observed_latency_ms: number | null;
  observed_lag_seconds: number | null;
  last_schema_fingerprint: string | null;
  schema_drift_blocked: boolean;
  status: SourceStatus;
  data_classification: DataMode;
  location_public_id: string | null;
  location_name: string | null;
  rest_config: RestConnectorConfig | null;
  database_config: DatabaseConnectorConfig | null;
  pos_erp_config: PosErpConnectorConfig | null;
  webhook_config: WebhookSourceConfig | null;
  cdc_config: CdcSourceConfig | null;
  secret_configured: boolean;
  secret_mask: string | null;
  cursor_value: string | null;
  last_sync_at: string | null;
  last_sync_status: SyncRunStatus;
  last_error_code: string | null;
  last_error_message: string | null;
  total_synced_records: number;
  pending_dead_letters_count: number;
  created_by_username: string | null;
  created_at: string;
  updated_at: string;
}

export interface SourceSyncRunItem {
  run_id: string;
  source_id: string;
  source_name: string;
  trigger_type: SyncTriggerType;
  status: "RUNNING" | "SUCCEEDED" | "FAILED";
  cursor_before: string | null;
  cursor_after: string | null;
  window_start: string | null;
  window_end: string | null;
  records_fetched: number;
  records_committed: number;
  skipped_duplicates: number;
  duration_ms: number | null;
  source_lag_seconds: number | null;
  late_events_count: number;
  schema_drift_detected: boolean;
  is_backfill: boolean;
  import_id: string | null;
  error_code: string | null;
  error_message: string | null;
  triggered_by_username: string | null;
  started_at: string;
  finished_at: string | null;
}

export interface SourceListResponse {
  items: DataSourcePublic[];
  total: number;
  recent_runs: SourceSyncRunItem[];
  has_active_external_sync: boolean;
}

export interface SourceRunListResponse {
  source_id: string;
  items: SourceSyncRunItem[];
  total: number;
}

export interface CreateSourcePayload {
  name: string;
  description?: string | null;
  connector_type: ConnectorType;
  location_public_id?: string | null;
  schema_drift_policy?: SchemaDriftPolicy;
  sla_target_seconds?: number | null;
  rest_config?: RestConnectorConfig | null;
  database_config?: DatabaseConnectorConfig | null;
  pos_erp_config?: PosErpConnectorConfig | null;
  webhook_config?: WebhookSourceConfig | null;
  cdc_config?: CdcSourceConfig | null;
  secret_value?: string | null;
}

export interface UpdateSourcePayload {
  name?: string;
  description?: string | null;
  status?: "ACTIVE" | "PAUSED";
  location_public_id?: string | null;
  schema_drift_policy?: SchemaDriftPolicy;
  sla_target_seconds?: number | null;
  rest_config?: RestConnectorConfig | null;
  database_config?: DatabaseConnectorConfig | null;
  pos_erp_config?: PosErpConnectorConfig | null;
  webhook_config?: WebhookSourceConfig | null;
  cdc_config?: CdcSourceConfig | null;
  secret_value?: string | null;
}

export interface SourceTestConnectionResponse {
  source_id: string;
  ok: boolean;
  http_status: number | null;
  observed_latency_ms: number | null;
  records_detected: number;
  detected_fields: string[];
  message: string;
}

export interface TriggerSourceSyncPayload {
  window_start?: string | null;
  window_end?: string | null;
  idempotency_key?: string | null;
}

export interface TriggerBackfillPayload {
  window_start: string;
  window_end: string;
  idempotency_key?: string | null;
  preserve_watermark?: boolean;
}

export interface ConnectorCatalogEntry {
  connector_type: string;
  title: string;
  status: "READY" | "OPTIONAL_DRIVER_MISSING" | "PLANNED_NOT_IMPLEMENTED";
  target_prompt_code: string | null;
  driver_package: string | null;
  driver_installed: boolean;
  sync_mode: SyncModeType;
  supports_cursor: boolean;
  supports_time_window: boolean;
  supports_cdc: boolean;
  supports_schema_discovery: boolean;
  supports_backfill: boolean;
  read_only_enforced: boolean;
  documented_contract_summary: string;
  description: string;
}

export interface ConnectorCatalogResponse {
  items: ConnectorCatalogEntry[];
}

export interface IntegrationApiKeyItem {
  key_id: string;
  name: string;
  key_prefix: string;
  scopes: ApiKeyScope[];
  location_public_id: string | null;
  location_name: string | null;
  is_active: boolean;
  expires_at: string | null;
  last_used_at: string | null;
  revoked_at: string | null;
  created_by_username: string | null;
  created_at: string;
}

export interface IntegrationApiKeyListResponse {
  items: IntegrationApiKeyItem[];
  total: number;
}

export interface CreateIntegrationApiKeyPayload {
  name: string;
  scopes: ApiKeyScope[];
  location_public_id?: string | null;
}

export interface CreateIntegrationApiKeyResponse extends IntegrationApiKeyItem {
  plaintext_key: string;
}

export interface SourceSchemaColumn {
  name: string;
  data_type: string;
  nullable: boolean;
}

export interface SourceSchemaDriftSummary {
  added_columns: string[];
  removed_columns: string[];
  type_changed_columns: string[];
  missing_required_fields: string[];
}

export interface SourceSchemaSnapshotItem {
  snapshot_id: string;
  source_id: string;
  stream_name: string;
  schema_version: number;
  fingerprint_sha256: string;
  columns: SourceSchemaColumn[];
  drift_status: SchemaDriftStatus;
  drift_summary: SourceSchemaDriftSummary;
  acknowledged_by_username: string | null;
  acknowledged_at: string | null;
  detected_at: string;
}

export interface SourceDiscoveryResponse {
  source_id: string;
  scope_label: string;
  observed_latency_ms: number;
  records_sampled: number;
  snapshot: SourceSchemaSnapshotItem;
  drift_blocked: boolean;
  message: string;
}

export interface SourceWatermarkItem {
  watermark_id: string;
  stream_name: string;
  watermark_column: string | null;
  watermark_value: string | null;
  tiebreaker_column: string | null;
  tiebreaker_value: string | null;
  last_sequence_no: number | null;
  last_event_ts: string | null;
  last_committed_at: string | null;
  observed_lag_seconds: number | null;
  late_events_total: number;
  out_of_order_total: number;
  updated_at: string;
}

export interface SourceCdcEventItem {
  cdc_event_id: string;
  stream_name: string;
  event_id: string;
  sequence_no: number | null;
  operation: CdcOperationType;
  event_ts: string;
  received_at: string;
  observed_lag_seconds: number | null;
  is_late_event: boolean;
  is_out_of_order: boolean;
  schema_version_label: string | null;
  status: CdcEventStatus;
  import_id: string | null;
  error_code: string | null;
  error_message: string | null;
}

export interface SourceDeadLetterItem {
  dlq_id: string;
  source_id: string;
  event_key: string;
  failure_stage: DeadLetterStage;
  error_code: string;
  error_message: string;
  sanitized_payload: Record<string, unknown>;
  retry_count: number;
  status: DeadLetterStatus;
  resolved_by_username: string | null;
  resolved_note: string | null;
  created_at: string;
  resolved_at: string | null;
}

export interface SourceReconciliationRunItem {
  reconciliation_id: string;
  source_id: string;
  window_start: string | null;
  window_end: string | null;
  source_record_count: number;
  platform_record_count: number;
  missing_in_platform_count: number;
  duplicate_ignored_count: number;
  quarantined_or_dlq_count: number;
  source_total_revenue: number | null;
  platform_total_revenue: number | null;
  revenue_delta: number | null;
  reconciliation_status: ReconciliationStatus;
  details: Record<string, unknown>;
  triggered_by_username: string | null;
  created_at: string;
}

export interface SourceGovernanceResponse {
  source: DataSourcePublic;
  watermarks: SourceWatermarkItem[];
  schema_snapshots: SourceSchemaSnapshotItem[];
  recent_cdc_events: SourceCdcEventItem[];
  dead_letters: SourceDeadLetterItem[];
  reconciliations: SourceReconciliationRunItem[];
}

export interface ReplayDeadLetterPayload {
  action: "REPLAY" | "DISMISS";
  note?: string | null;
}

export interface ReplayDeadLetterResponse {
  dlq_id: string;
  status: DeadLetterStatus;
  records_committed: number;
  import_id: string | null;
  message: string;
}

export interface TriggerReconciliationPayload {
  window_start?: string | null;
  window_end?: string | null;
}

export interface SourcesOverviewSummaryResponse {
  total_sources: number;
  active_sources: number;
  database_sources_count: number;
  pos_erp_sources_count: number;
  event_intake_sources_count: number;
  ingestion_mode:
    | "MANUAL_FILE_ONLY"
    | "BATCH_INCREMENTAL"
    | "SCHEDULED_BATCH"
    | "EVENT_DRIVEN_ACTIVE";
  ingestion_mode_label_vi: string;
  has_live_event_source: boolean;
  observed_avg_sync_ms: number | null;
  observed_last_lag_seconds: number | null;
  sla_status: "WITHIN_SLA" | "SLA_BREACHED" | "UNMEASURED";
  sla_label_vi: string;
  last_ingested_at: string | null;
  cdc_events_committed_total: number;
  pending_dead_letters_total: number;
  drift_blocked_sources_count: number;
  latest_reconciliation_status: ReconciliationStatus | null;
  latest_reconciliation_at: string | null;
}
