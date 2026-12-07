import type {
  CategoryBreakdownItem,
  RevenueTrendPoint,
  TopProductItem,
} from "@/types/dashboard";

export type CatalogLayerCode = "OPERATIONAL" | "BRONZE" | "SILVER" | "GOLD";
export type CatalogLayerFilterKey = "ALL" | "L0" | "L1" | "L2" | "L3";

export type ForecastAlignmentStatus =
  | "ALIGNED"
  | "SOURCE_MISMATCH"
  | "NO_ACTIVE_MODEL";

export type SchemaCompatibilityStatus =
  | "COMPATIBLE"
  | "SCHEMA_DRIFT_DETECTED"
  | "NOT_MATERIALIZED"
  | "OPERATIONAL_TABLE";

export type SnapshotIntegrityStatus =
  | "VERIFIED"
  | "SKIPPED_OPTIONAL"
  | "CORRUPT_OR_MISSING";

export type SnapshotProtectionReason =
  | "ACTIVE_SNAPSHOT"
  | "REFERENCED_BY_FORECAST"
  | "REFERENCED_BY_PUBLISH_STATE"
  | "REFERENCED_BY_RUNNING_JOB"
  | "WITHIN_MIN_VERSIONS_WINDOW"
  | "WITHIN_MIN_DAYS_WINDOW";

export type LineageStageCode =
  | "SOURCE"
  | "BRONZE"
  | "SILVER"
  | "GOLD"
  | "CONSUMER";

export type GovernanceEventType =
  | "SNAPSHOT_PROMOTED"
  | "SNAPSHOT_ROLLED_BACK"
  | "RETENTION_POLICY_UPDATED"
  | "RETENTION_CLEANUP_EXECUTED"
  | "RETENTION_DRY_RUN"
  | "STORAGE_TARGET_UPDATED"
  | "SOURCE_SEMANTICS_UPDATED"
  | "SCHEMA_EVOLUTION_DECIDED"
  | "COMPACTION_EXECUTED"
  | "MIGRATION_EXECUTED"
  | "MIGRATION_ROLLED_BACK";

export interface StorageArchitectureSummary {
  architecture_mode: "LIGHTWEIGHT_LOCAL_LAKEHOUSE";
  iceberg_enabled: boolean;
  spark_enabled?: boolean;
  streaming_enabled?: boolean;
  distributed_catalog_enabled: boolean;
  upgrade_target_code: string;
  upgrade_provisioning_status?:
    | "NOT_PROVISIONED"
    | "PREFLIGHT_BLOCKED"
    | "READY_ISOLATED";
  duckdb_local_compatible?: boolean;
  pinned_duckdb_version?: string;
  pinned_pyarrow_version?: string;
  active_semantics_version?: number | null;
  source_namespace: string;
  data_classification: string;
  currency: string;
  metric_registry_version: string;
  operational_db_status: string;
  active_snapshot_id: string | null;
  active_snapshot_version: number | null;
  active_gold_run_id: string | null;
  active_published_at: string | null;
  forecast_alignment_status: ForecastAlignmentStatus;
  active_forecast_snapshot_id: string | null;
  bronze_batch_count: number;
  gold_snapshot_count: number;
}

export interface CatalogColumnItem {
  column_name: string;
  display_name: string;
  friendly_type: string;
  storage_type: string;
  nullable: boolean;
  present_in_snapshot: boolean;
  description: string;
  transformation_rule: string;
}

export interface LinkedMetricItem {
  metric_id: string;
  version: string;
  display_name: string;
  unit: string;
}

export interface CatalogDatasetItem {
  dataset_id: string;
  layer: CatalogLayerCode;
  layer_label: string;
  display_name: string;
  business_description: string;
  grain_description: string;
  update_cadence_label: string;
  source_namespace: string;
  snapshot_id: string | null;
  snapshot_version: number | null;
  status: string;
  row_count: number | null;
  column_count: number;
  declared_column_count: number;
  schema_compatibility: SchemaCompatibilityStatus;
  missing_columns: string[];
  extra_columns: string[];
  checksum_verified: boolean;
  updated_at: string | null;
  upstream_ids: string[];
  downstream_ids: string[];
  linked_metrics: LinkedMetricItem[];
  columns: CatalogColumnItem[];
}

export interface LakehouseCatalogResponse {
  architecture: StorageArchitectureSummary;
  query: string;
  layer_filter: CatalogLayerCode | null;
  total_datasets: number;
  matched_datasets: number;
  items: CatalogDatasetItem[];
}

export interface LineageNodeItem {
  node_id: string;
  stage: LineageStageCode;
  stage_label: string;
  title: string;
  subtitle: string;
  status: "READY" | "WARNING" | "STALE" | "INACTIVE";
  version_tag: string | null;
  record_count: number | null;
  updated_at: string | null;
  target_href: string | null;
}

export interface LineageEdgeItem {
  from_node_id: string;
  to_node_id: string;
  relation_label: string;
}

export interface LakehouseLineageResponse {
  source_namespace: string;
  snapshot_id: string | null;
  snapshot_version: number | null;
  gold_run_id: string | null;
  silver_run_id: string | null;
  bronze_batch_id: string | null;
  data_classification: string;
  period_start: string | null;
  period_end: string | null;
  published_at: string | null;
  is_active_snapshot: boolean;
  forecast_alignment_status: ForecastAlignmentStatus;
  nodes: LineageNodeItem[];
  edges: LineageEdgeItem[];
}

export interface SnapshotSummaryItem {
  snapshot_id: string;
  gold_run_id: string;
  silver_run_id: string;
  bronze_batch_id: string;
  snapshot_version: number;
  manifest_version: number;
  source_namespace: string;
  source_origin: string | null;
  data_classification: string;
  currency: string;
  period_start: string | null;
  period_end: string | null;
  published_at: string;
  is_active: boolean;
  is_referenced_by_forecast: boolean;
  is_referenced_by_publish_state: boolean;
  integrity_status: SnapshotIntegrityStatus;
  can_activate: boolean;
  total_revenue: number | null;
  total_orders: number | null;
  total_quantity_sold: number | null;
  published_dataset_count: number;
  protection_reasons: SnapshotProtectionReason[];
}

export interface SnapshotsListResponse {
  architecture: StorageArchitectureSummary;
  active_snapshot_id: string | null;
  total: number;
  items: SnapshotSummaryItem[];
}

export interface AsOfSummaryMetrics {
  period_start: string | null;
  period_end: string | null;
  total_revenue: number;
  total_orders: number;
  total_quantity_sold: number;
  average_order_value: number | null;
  total_valid_records: number;
  currency: string;
}

export interface SnapshotComparisonDelta {
  compared_snapshot_id: string;
  compared_snapshot_version: number;
  compared_published_at: string;
  compared_total_revenue: number;
  compared_total_orders: number;
  compared_total_quantity_sold: number;
  revenue_delta: number;
  orders_delta: number;
  quantity_delta: number;
}

export interface SnapshotAsOfResponse {
  snapshot: SnapshotSummaryItem;
  applied_location_scope: "ALL_LOCATIONS" | "SCOPED";
  summary: AsOfSummaryMetrics;
  daily_trend: RevenueTrendPoint[];
  top_products: TopProductItem[];
  categories: CategoryBreakdownItem[];
  comparison: SnapshotComparisonDelta | null;
}

export interface ActivateSnapshotRequestPayload {
  reason: string;
  expected_active_snapshot_id?: string | null;
}

export interface GovernanceEventItem {
  event_id: string;
  event_type: GovernanceEventType;
  from_snapshot_id: string | null;
  to_snapshot_id: string | null;
  from_snapshot_version: number | null;
  to_snapshot_version: number | null;
  forecast_guard_status: ForecastAlignmentStatus | null;
  reason: string;
  actor_username: string | null;
  created_at: string;
}

export interface ActivateSnapshotResponse {
  action: "PROMOTED" | "ROLLED_BACK";
  active_snapshot: SnapshotSummaryItem;
  previous_snapshot_id: string | null;
  forecast_alignment_status: ForecastAlignmentStatus;
  governance_event: GovernanceEventItem;
}

export interface RetentionPolicyPublic {
  policy_id: string;
  source_namespace: string;
  min_retain_versions: number;
  min_retain_days: number;
  keep_bronze_immutable: boolean;
  notes: string | null;
  updated_at: string;
}

export interface UpdateRetentionPolicyPayload {
  min_retain_versions: number;
  min_retain_days: number;
  notes?: string | null;
}

export interface RetentionCandidateItem {
  snapshot_id: string;
  gold_run_id: string;
  snapshot_version: number;
  published_at: string;
  status: "PROTECTED" | "ELIGIBLE_FOR_CLEANUP";
  protection_reasons: SnapshotProtectionReason[];
}

export interface RetentionPlanResponse {
  policy: RetentionPolicyPublic;
  bronze_batches_protected_count: number;
  total_snapshots: number;
  protected_snapshots_count: number;
  eligible_cleanup_count: number;
  candidates: RetentionCandidateItem[];
}

export interface ApplyRetentionPayload {
  dry_run: boolean;
  reason: string;
}

export interface ApplyRetentionResponse {
  dry_run: boolean;
  evaluated_count: number;
  protected_count: number;
  removed_snapshot_ids: string[];
  bronze_untouched: boolean;
  governance_event: GovernanceEventItem;
}

export const CATALOG_LAYER_FILTER_OPTIONS: readonly {
  key: CatalogLayerFilterKey;
  label: string;
}[] = [
  { key: "ALL", label: "Tất cả các tầng dữ liệu" },
  { key: "L0", label: "Tầng giao dịch vận hành" },
  { key: "L1", label: "Tầng tiếp nhận nguyên bản" },
  { key: "L2", label: "Tầng chuẩn hóa và kiểm định" },
  { key: "L3", label: "Tầng tổng hợp phân tích" },
] as const;

export function mapLayerFilterToCode(
  key: CatalogLayerFilterKey,
): CatalogLayerCode | undefined {
  switch (key) {
    case "L0":
      return "OPERATIONAL";
    case "L1":
      return "BRONZE";
    case "L2":
      return "SILVER";
    case "L3":
      return "GOLD";
    default:
      return undefined;
  }
}

export function getForecastAlignmentDisplay(status: ForecastAlignmentStatus): {
  label: string;
  variant: "success" | "warning" | "neutral";
  detail: string;
  isStale: boolean;
} {
  if (status === "ALIGNED") {
    return {
      label: "Dự báo khớp phiên chụp",
      variant: "success",
      detail:
        "Kết quả dự báo hiện hành được tạo từ đúng phiên chụp đang hoạt động.",
      isStale: false,
    };
  }
  if (status === "SOURCE_MISMATCH") {
    return {
      label: "Cần cập nhật lại dự báo",
      variant: "warning",
      detail:
        "Phiên chụp đang hoạt động đã thay đổi so với bản dự báo đã lưu; hệ thống tạm khóa hiển thị dự báo cũ cho tới khi huấn luyện lại.",
      isStale: true,
    };
  }
  return {
    label: "Chưa kích hoạt dự báo",
    variant: "neutral",
    detail: "Chưa có bản dự báo doanh thu được kích hoạt cho phạm vi nguồn này.",
    isStale: false,
  };
}

export function getSchemaCompatibilityDisplay(
  status: SchemaCompatibilityStatus,
): {
  label: string;
  variant: "success" | "danger" | "default" | "neutral";
} {
  if (status === "COMPATIBLE") {
    return { label: "Cấu trúc tương thích", variant: "success" };
  }
  if (status === "SCHEMA_DRIFT_DETECTED") {
    return { label: "Phát hiện lệch trường", variant: "danger" };
  }
  if (status === "OPERATIONAL_TABLE") {
    return { label: "Bảng giao dịch trực tiếp", variant: "default" };
  }
  return { label: "Chưa tổng hợp tệp", variant: "neutral" };
}

export function getProtectionReasonLabel(
  reason: SnapshotProtectionReason,
): string {
  switch (reason) {
    case "ACTIVE_SNAPSHOT":
      return "Đang hoạt động";
    case "REFERENCED_BY_FORECAST":
      return "Neo bởi dự báo";
    case "REFERENCED_BY_PUBLISH_STATE":
      return "Neo bởi trạng thái xuất bản";
    case "REFERENCED_BY_RUNNING_JOB":
      return "Có tác vụ đang chạy";
    case "WITHIN_MIN_VERSIONS_WINDOW":
      return "Thuộc ngưỡng phiên bản tối thiểu";
    case "WITHIN_MIN_DAYS_WINDOW":
      return "Thuộc ngưỡng ngày lưu giữ";
  }
}

export function getGovernanceEventLabel(type: GovernanceEventType): {
  label: string;
  variant: "success" | "warning" | "default" | "neutral";
} {
  switch (type) {
    case "SNAPSHOT_PROMOTED":
      return { label: "Kích hoạt phiên chụp", variant: "success" };
    case "SNAPSHOT_ROLLED_BACK":
      return { label: "Khôi phục phiên chụp cũ", variant: "warning" };
    case "RETENTION_POLICY_UPDATED":
      return { label: "Cập nhật chính sách bảo lưu", variant: "default" };
    case "RETENTION_CLEANUP_EXECUTED":
      return { label: "Thu hồi phiên chụp hết hạn", variant: "warning" };
    case "RETENTION_DRY_RUN":
      return { label: "Kiểm tra thử bảo lưu", variant: "neutral" };
    case "STORAGE_TARGET_UPDATED":
      return { label: "Cập nhật đích lưu trữ", variant: "default" };
    case "SOURCE_SEMANTICS_UPDATED":
      return { label: "Ban hành ngữ nghĩa đa nguồn", variant: "success" };
    case "SCHEMA_EVOLUTION_DECIDED":
      return { label: "Phê duyệt tiến hóa cấu trúc", variant: "default" };
    case "COMPACTION_EXECUTED":
      return { label: "Nén gộp phân vùng", variant: "success" };
    case "MIGRATION_EXECUTED":
      return { label: "Chuyển đổi & đối chiếu", variant: "default" };
    case "MIGRATION_ROLLED_BACK":
      return { label: "Hoàn nguyên chế độ cục bộ", variant: "warning" };
  }
}

export type StorageTargetCode =
  | "LOCAL_DUCKDB_PARQUET"
  | "ISOLATED_ICEBERG_REST_S3";
export type StorageProvisioningStatus =
  | "ACTIVE_LOCAL"
  | "NOT_PROVISIONED"
  | "PREFLIGHT_BLOCKED"
  | "READY_ISOLATED";
export type DedupStrategyCode =
  | "STRICT_REJECT_DUPLICATE"
  | "ORDER_PRODUCT_LAST_WRITE_WINS";
export type CancellationPolicyCode =
  | "EXCLUDE_CANCELLED"
  | "FLAG_SEPARATE_METRIC";
export type CurrencyPolicyCode =
  | "SINGLE_CURRENCY_VND"
  | "PRESERVE_SOURCE_CURRENCY";
export type LateArrivalModeCode =
  | "WATERMARK_QUARANTINE"
  | "WATERMARK_REBUILD_SNAPSHOT";
export type SchemaCompatMode =
  | "BACKWARD_COMPATIBLE"
  | "FULL_COMPATIBLE"
  | "STRICT_NO_BREAKING";
export type SchemaCompatResult =
  | "UNCHANGED"
  | "ADDITIVE_COMPATIBLE"
  | "BREAKING_INCOMPATIBLE";
export type SchemaEvolutionStatus =
  | "PROPOSED"
  | "APPROVED"
  | "REJECTED"
  | "SUPERSEDED";
export type PartitionGranularity = "YEAR_MONTH" | "DATE";
export type CompressionCodec = "ZSTD" | "SNAPPY";
export type MigrationOperationType =
  | "DUAL_WRITE_SHADOW_VERIFY"
  | "BACKFILL_REBUILD_STAGING"
  | "ICEBERG_TARGET_PREFLIGHT"
  | "ROLLBACK_TO_LOCAL";
export type MigrationRunStatus =
  | "SUCCEEDED"
  | "BLOCKED_INFRA_NOT_PROVISIONED"
  | "FAILED"
  | "ROLLED_BACK";

export interface RuntimeToolCompatibilityItem {
  tool_name: string;
  role_scope: "CORE_LOCAL" | "OPTIONAL_DISTRIBUTED";
  installed: boolean;
  installed_version: string | null;
  pinned_version: string | null;
  version_pinned_ok: boolean;
  status: "READY" | "NOT_INSTALLED" | "VERSION_MISMATCH";
  notes: string;
}

export interface LakehouseRuntimeCompatibility {
  active_engine_mode: "LIGHTWEIGHT_LOCAL_DUCKDB_PARQUET";
  iceberg_enabled: boolean;
  spark_enabled: boolean;
  streaming_enabled: boolean;
  distributed_catalog_enabled: boolean;
  object_store_deployed: boolean;
  duckdb_extensions: Record<string, boolean>;
  isolated_compose_blueprint_path: string;
  isolated_compose_present: boolean;
  all_core_pins_ok: boolean;
  tools: RuntimeToolCompatibilityItem[];
}

export interface StorageTargetItem {
  target_id: string;
  source_namespace: string;
  target_code: StorageTargetCode;
  display_name: string;
  environment_scope: "LOCAL_CANONICAL" | "ISOLATED_STAGING";
  table_format: "PARQUET_VERSIONED_V2" | "APACHE_ICEBERG_V2";
  catalog_type: "LOCAL_FILE_MANIFEST" | "ICEBERG_REST_CATALOG";
  catalog_uri: string | null;
  warehouse_uri: string | null;
  provisioning_status: StorageProvisioningStatus;
  is_active: boolean;
  pinned_versions: Record<string, string>;
  last_preflight_at: string | null;
  missing_prerequisites: string[];
  updated_at: string;
}

export interface UpdateStorageTargetPayload {
  target_code: StorageTargetCode;
  display_name?: string | null;
  catalog_uri?: string | null;
  warehouse_uri?: string | null;
  activate?: boolean;
  run_preflight?: boolean;
  reason: string;
}

export interface SourceSemanticsItem {
  semantics_id: string;
  source_namespace: string;
  semantics_version: number;
  status: "ACTIVE" | "SUPERSEDED";
  dedup_strategy: DedupStrategyCode;
  cancellation_policy: CancellationPolicyCode;
  currency_policy: CurrencyPolicyCode;
  late_arrival_mode: LateArrivalModeCode;
  metric_registry_version: string;
  supported_connector_types: string[];
  linked_contract_versions: Record<string, number>;
  change_summary: string;
  actor_username: string | null;
  created_at: string;
}

export interface CreateSourceSemanticsPayload {
  dedup_strategy: DedupStrategyCode;
  cancellation_policy: CancellationPolicyCode;
  currency_policy: CurrencyPolicyCode;
  late_arrival_mode: LateArrivalModeCode;
  change_summary: string;
}

export interface SchemaColumnSpec {
  column_name: string;
  storage_type: string;
  nullable: boolean;
}

export interface SchemaEvolutionItem {
  evolution_id: string;
  source_namespace: string;
  dataset_id: string;
  evolution_version: number;
  compatibility_mode: SchemaCompatMode;
  compatibility_result: SchemaCompatResult;
  status: SchemaEvolutionStatus;
  added_columns: string[];
  removed_columns: string[];
  type_changes: string[];
  nullability_tightened: string[];
  change_summary: string;
  migration_plan_ref: string | null;
  proposed_by_username: string | null;
  reviewed_by_username: string | null;
  review_note: string | null;
  created_at: string;
  reviewed_at: string | null;
}

export interface ProposeSchemaEvolutionPayload {
  dataset_id: string;
  compatibility_mode: SchemaCompatMode;
  proposed_columns: SchemaColumnSpec[];
  change_summary: string;
  migration_plan_ref?: string | null;
}

export interface DecideSchemaEvolutionPayload {
  decision: "APPROVE" | "REJECT";
  review_note: string;
  migration_plan_ref?: string | null;
}

export interface PartitionSliceSummary {
  partition_key: string;
  row_count: number;
  total_revenue: number;
  order_count: number;
}

export interface PartitionHealthSummary {
  active_snapshot_id: string | null;
  silver_file_count: number;
  silver_total_bytes: number;
  gold_version_dir_count: number;
  gold_total_bytes: number;
  compacted_run_dir_count: number;
  small_files_count: number;
  small_file_threshold_bytes: number;
  logical_month_partitions: PartitionSliceSummary[];
}

export interface CompactionRunItem {
  compaction_id: string;
  source_namespace: string;
  source_snapshot_id: string;
  source_gold_run_id: string;
  partition_granularity: PartitionGranularity;
  compression_codec: CompressionCodec;
  dry_run: boolean;
  status: "DRY_RUN_PLANNED" | "SUCCEEDED" | "FAILED";
  files_before: number;
  files_after: number;
  bytes_before: number;
  bytes_after: number;
  partitions_written: number;
  rows_verified: number;
  revenue_verified: number;
  canonical_untouched: boolean;
  manifest_sha256: string | null;
  reason: string;
  actor_username: string | null;
  created_at: string;
}

export interface TriggerCompactionPayload {
  partition_granularity: PartitionGranularity;
  compression_codec: CompressionCodec;
  dry_run: boolean;
  reason: string;
}

export interface MigrationRunItem {
  migration_id: string;
  source_namespace: string;
  target_code: StorageTargetCode;
  operation_type: MigrationOperationType;
  status: MigrationRunStatus;
  dry_run: boolean;
  baseline_snapshot_id: string | null;
  target_snapshot_id: string | null;
  backfill_start_date: string | null;
  backfill_end_date: string | null;
  parity_verified: boolean;
  duckdb_local_compatible: boolean;
  checksum_sha256: string | null;
  missing_prerequisites: string[];
  summary_notes: string | null;
  reason: string;
  rolled_back_at: string | null;
  actor_username: string | null;
  created_at: string;
}

export interface TriggerMigrationPayload {
  target_code: StorageTargetCode;
  operation_type:
    | "DUAL_WRITE_SHADOW_VERIFY"
    | "BACKFILL_REBUILD_STAGING"
    | "ICEBERG_TARGET_PREFLIGHT";
  dry_run: boolean;
  backfill_start_date?: string | null;
  backfill_end_date?: string | null;
  reason: string;
}

export interface RollbackMigrationPayload {
  reason: string;
}

export interface RestoreEvidenceSummary {
  has_backup_manifest: boolean;
  latest_backup_code: string | null;
  latest_backup_created_at: string | null;
  latest_restore_verified: boolean;
  latest_restore_status: string;
  latest_restore_checked_at: string | null;
  gold_snapshot_id: string | null;
}

export interface LakehouseLifecycleWorkspaceResponse {
  architecture: StorageArchitectureSummary;
  runtime_compatibility: LakehouseRuntimeCompatibility;
  storage_targets: StorageTargetItem[];
  partition_health: PartitionHealthSummary;
  active_semantics: SourceSemanticsItem;
  semantics_history: SourceSemanticsItem[];
  schema_evolutions: SchemaEvolutionItem[];
  compaction_runs: CompactionRunItem[];
  migration_runs: MigrationRunItem[];
  restore_evidence: RestoreEvidenceSummary;
}

export interface LakehouseOverviewSummaryResponse {
  source_namespace: string;
  active_snapshot_id: string | null;
  active_snapshot_version: number | null;
  metric_registry_version: string;
  active_engine_mode: "LIGHTWEIGHT_LOCAL_DUCKDB_PARQUET";
  active_engine_label_vi: string;
  iceberg_enabled: boolean;
  spark_enabled: boolean;
  streaming_enabled: boolean;
  distributed_catalog_enabled: boolean;
  upgrade_target_status: StorageProvisioningStatus;
  duckdb_local_compatible: boolean;
  semantics_version: number;
  semantics_aligned_with_contracts: boolean;
  approved_schema_evolutions_count: number;
  pending_schema_evolutions_count: number;
  partition_count: number;
  small_files_count: number;
  compaction_runs_count: number;
  latest_compaction_status: string | null;
  latest_compaction_at: string | null;
  latest_migration_status: string | null;
  protected_snapshots_count: number;
  bronze_batches_protected_count: number;
  latest_restore_verified: boolean;
  latest_restore_status: string;
}
