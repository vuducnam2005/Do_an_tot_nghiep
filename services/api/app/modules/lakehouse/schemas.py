from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.data_pipeline.schemas import DataClassification
from app.modules.analytics.schemas import (
    CategoryBreakdownItem,
    RevenueTrendPoint,
    TopProductItem,
)
from app.modules.lakehouse.dictionary import CatalogLayer

ForecastAlignmentStatus = Literal["ALIGNED", "SOURCE_MISMATCH", "NO_ACTIVE_MODEL"]
SchemaCompatibilityStatus = Literal[
    "COMPATIBLE",
    "SCHEMA_DRIFT_DETECTED",
    "NOT_MATERIALIZED",
    "OPERATIONAL_TABLE",
]
SnapshotIntegrityStatus = Literal["VERIFIED", "SKIPPED_OPTIONAL", "CORRUPT_OR_MISSING"]
SnapshotProtectionReason = Literal[
    "ACTIVE_SNAPSHOT",
    "REFERENCED_BY_FORECAST",
    "REFERENCED_BY_PUBLISH_STATE",
    "REFERENCED_BY_RUNNING_JOB",
    "WITHIN_MIN_VERSIONS_WINDOW",
    "WITHIN_MIN_DAYS_WINDOW",
]


class StorageArchitectureSummary(BaseModel):
    """Honest storage architecture descriptor (Lightweight Local Lakehouse, not Iceberg)."""

    architecture_mode: Literal["LIGHTWEIGHT_LOCAL_LAKEHOUSE"] = "LIGHTWEIGHT_LOCAL_LAKEHOUSE"
    iceberg_enabled: bool = False
    spark_enabled: bool = False
    streaming_enabled: bool = False
    distributed_catalog_enabled: bool = False
    upgrade_target_code: str = "LAKE-72"
    upgrade_provisioning_status: Literal[
        "NOT_PROVISIONED",
        "PREFLIGHT_BLOCKED",
        "READY_ISOLATED",
    ] = "NOT_PROVISIONED"
    duckdb_local_compatible: bool = True
    pinned_duckdb_version: str = "1.1.3"
    pinned_pyarrow_version: str = "18.1.0"
    active_semantics_version: int | None = None
    source_namespace: str
    data_classification: DataClassification
    currency: str = "VND"
    metric_registry_version: str
    operational_db_status: str
    active_snapshot_id: str | None = None
    active_snapshot_version: int | None = None
    active_gold_run_id: str | None = None
    active_published_at: datetime | None = None
    forecast_alignment_status: ForecastAlignmentStatus = "NO_ACTIVE_MODEL"
    active_forecast_snapshot_id: str | None = None
    bronze_batch_count: int = Field(default=0, ge=0)
    gold_snapshot_count: int = Field(default=0, ge=0)


class CatalogColumnItem(BaseModel):
    column_name: str
    display_name: str
    friendly_type: str
    storage_type: str
    nullable: bool
    present_in_snapshot: bool
    description: str
    transformation_rule: str


class LinkedMetricItem(BaseModel):
    metric_id: str
    version: str
    display_name: str
    unit: str


class CatalogDatasetItem(BaseModel):
    dataset_id: str
    layer: CatalogLayer
    layer_label: str
    display_name: str
    business_description: str
    grain_description: str
    update_cadence_label: str
    source_namespace: str
    snapshot_id: str | None = None
    snapshot_version: int | None = None
    status: str
    row_count: int | None = None
    column_count: int
    declared_column_count: int
    schema_compatibility: SchemaCompatibilityStatus
    missing_columns: list[str] = Field(default_factory=list)
    extra_columns: list[str] = Field(default_factory=list)
    checksum_verified: bool = False
    updated_at: datetime | None = None
    upstream_ids: list[str] = Field(default_factory=list)
    downstream_ids: list[str] = Field(default_factory=list)
    linked_metrics: list[LinkedMetricItem] = Field(default_factory=list)
    columns: list[CatalogColumnItem] = Field(default_factory=list)


class LakehouseCatalogResponse(BaseModel):
    architecture: StorageArchitectureSummary
    query: str = ""
    layer_filter: CatalogLayer | None = None
    total_datasets: int
    matched_datasets: int
    items: list[CatalogDatasetItem]


class LineageNodeItem(BaseModel):
    node_id: str
    stage: Literal["SOURCE", "BRONZE", "SILVER", "GOLD", "CONSUMER"]
    stage_label: str
    title: str
    subtitle: str
    status: Literal["READY", "WARNING", "STALE", "INACTIVE"]
    version_tag: str | None = None
    record_count: int | None = None
    updated_at: datetime | None = None
    target_href: str | None = None


class LineageEdgeItem(BaseModel):
    from_node_id: str
    to_node_id: str
    relation_label: str


class LakehouseLineageResponse(BaseModel):
    source_namespace: str
    snapshot_id: str | None = None
    snapshot_version: int | None = None
    gold_run_id: str | None = None
    silver_run_id: str | None = None
    bronze_batch_id: str | None = None
    data_classification: DataClassification
    period_start: date | None = None
    period_end: date | None = None
    published_at: datetime | None = None
    is_active_snapshot: bool = False
    forecast_alignment_status: ForecastAlignmentStatus = "NO_ACTIVE_MODEL"
    nodes: list[LineageNodeItem]
    edges: list[LineageEdgeItem]


class SnapshotSummaryItem(BaseModel):
    snapshot_id: str
    gold_run_id: str
    silver_run_id: str
    bronze_batch_id: str
    snapshot_version: int
    manifest_version: int
    source_namespace: str
    source_origin: str | None = None
    data_classification: DataClassification
    currency: str
    period_start: date | None = None
    period_end: date | None = None
    published_at: datetime
    is_active: bool
    is_referenced_by_forecast: bool
    is_referenced_by_publish_state: bool
    integrity_status: SnapshotIntegrityStatus
    can_activate: bool
    total_revenue: int | None = None
    total_orders: int | None = None
    total_quantity_sold: int | None = None
    published_dataset_count: int = 0
    protection_reasons: list[SnapshotProtectionReason] = Field(default_factory=list)


class SnapshotsListResponse(BaseModel):
    architecture: StorageArchitectureSummary
    active_snapshot_id: str | None = None
    total: int
    items: list[SnapshotSummaryItem]


class AsOfSummaryMetrics(BaseModel):
    period_start: date | None = None
    period_end: date | None = None
    total_revenue: int
    total_orders: int
    total_quantity_sold: int
    average_order_value: int | None = None
    total_valid_records: int
    currency: str


class SnapshotComparisonDelta(BaseModel):
    compared_snapshot_id: str
    compared_snapshot_version: int
    compared_published_at: datetime
    compared_total_revenue: int
    compared_total_orders: int
    compared_total_quantity_sold: int
    revenue_delta: int
    orders_delta: int
    quantity_delta: int


class SnapshotAsOfResponse(BaseModel):
    snapshot: SnapshotSummaryItem
    applied_location_scope: Literal["ALL_LOCATIONS", "SCOPED"]
    summary: AsOfSummaryMetrics
    daily_trend: list[RevenueTrendPoint]
    top_products: list[TopProductItem]
    categories: list[CategoryBreakdownItem]
    comparison: SnapshotComparisonDelta | None = None


class ActivateSnapshotRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=4, max_length=300)
    expected_active_snapshot_id: str | None = Field(default=None, max_length=64)


class GovernanceEventItem(BaseModel):
    event_id: str
    event_type: Literal[
        "SNAPSHOT_PROMOTED",
        "SNAPSHOT_ROLLED_BACK",
        "RETENTION_POLICY_UPDATED",
        "RETENTION_CLEANUP_EXECUTED",
        "RETENTION_DRY_RUN",
        "STORAGE_TARGET_UPDATED",
        "SOURCE_SEMANTICS_UPDATED",
        "SCHEMA_EVOLUTION_DECIDED",
        "COMPACTION_EXECUTED",
        "MIGRATION_EXECUTED",
        "MIGRATION_ROLLED_BACK",
    ]
    from_snapshot_id: str | None = None
    to_snapshot_id: str | None = None
    from_snapshot_version: int | None = None
    to_snapshot_version: int | None = None
    forecast_guard_status: ForecastAlignmentStatus | None = None
    reason: str
    actor_username: str | None = None
    created_at: datetime


class ActivateSnapshotResponse(BaseModel):
    action: Literal["PROMOTED", "ROLLED_BACK"]
    active_snapshot: SnapshotSummaryItem
    previous_snapshot_id: str | None = None
    forecast_alignment_status: ForecastAlignmentStatus
    governance_event: GovernanceEventItem


class RetentionPolicyPublic(BaseModel):
    policy_id: str
    source_namespace: str
    min_retain_versions: int
    min_retain_days: int
    keep_bronze_immutable: bool = True
    notes: str | None = None
    updated_at: datetime


class UpdateRetentionPolicyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_retain_versions: int = Field(ge=2, le=100)
    min_retain_days: int = Field(ge=1, le=3650)
    notes: str | None = Field(default=None, max_length=300)


class RetentionCandidateItem(BaseModel):
    snapshot_id: str
    gold_run_id: str
    snapshot_version: int
    published_at: datetime
    status: Literal["PROTECTED", "ELIGIBLE_FOR_CLEANUP"]
    protection_reasons: list[SnapshotProtectionReason] = Field(default_factory=list)


class RetentionPlanResponse(BaseModel):
    policy: RetentionPolicyPublic
    bronze_batches_protected_count: int
    total_snapshots: int
    protected_snapshots_count: int
    eligible_cleanup_count: int
    candidates: list[RetentionCandidateItem]


class ApplyRetentionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dry_run: bool = True
    reason: str = Field(min_length=4, max_length=300)


class ApplyRetentionResponse(BaseModel):
    dry_run: bool
    evaluated_count: int
    protected_count: int
    removed_snapshot_ids: list[str]
    bronze_untouched: bool = True
    governance_event: GovernanceEventItem


StorageTargetCode = Literal["LOCAL_DUCKDB_PARQUET", "ISOLATED_ICEBERG_REST_S3"]
StorageProvisioningStatus = Literal[
    "ACTIVE_LOCAL",
    "NOT_PROVISIONED",
    "PREFLIGHT_BLOCKED",
    "READY_ISOLATED",
]
DedupStrategyCode = Literal["STRICT_REJECT_DUPLICATE", "ORDER_PRODUCT_LAST_WRITE_WINS"]
CancellationPolicyCode = Literal["EXCLUDE_CANCELLED", "FLAG_SEPARATE_METRIC"]
CurrencyPolicyCode = Literal["SINGLE_CURRENCY_VND", "PRESERVE_SOURCE_CURRENCY"]
LateArrivalModeCode = Literal["WATERMARK_QUARANTINE", "WATERMARK_REBUILD_SNAPSHOT"]
SchemaCompatMode = Literal["BACKWARD_COMPATIBLE", "FULL_COMPATIBLE", "STRICT_NO_BREAKING"]
SchemaCompatResult = Literal["UNCHANGED", "ADDITIVE_COMPATIBLE", "BREAKING_INCOMPATIBLE"]
SchemaEvolutionStatus = Literal["PROPOSED", "APPROVED", "REJECTED", "SUPERSEDED"]
PartitionGranularity = Literal["YEAR_MONTH", "DATE"]
CompressionCodec = Literal["ZSTD", "SNAPPY"]
MigrationOperationType = Literal[
    "DUAL_WRITE_SHADOW_VERIFY",
    "BACKFILL_REBUILD_STAGING",
    "ICEBERG_TARGET_PREFLIGHT",
    "ROLLBACK_TO_LOCAL",
]
MigrationRunStatus = Literal[
    "SUCCEEDED",
    "BLOCKED_INFRA_NOT_PROVISIONED",
    "FAILED",
    "ROLLED_BACK",
]


class RuntimeToolCompatibilityItem(BaseModel):
    tool_name: str
    role_scope: Literal["CORE_LOCAL", "OPTIONAL_DISTRIBUTED"]
    installed: bool
    installed_version: str | None = None
    pinned_version: str | None = None
    version_pinned_ok: bool
    status: Literal["READY", "NOT_INSTALLED", "VERSION_MISMATCH"]
    notes: str


class LakehouseRuntimeCompatibility(BaseModel):
    active_engine_mode: Literal["LIGHTWEIGHT_LOCAL_DUCKDB_PARQUET"] = "LIGHTWEIGHT_LOCAL_DUCKDB_PARQUET"
    iceberg_enabled: bool = False
    spark_enabled: bool = False
    streaming_enabled: bool = False
    distributed_catalog_enabled: bool = False
    object_store_deployed: bool = False
    duckdb_extensions: dict[str, bool] = Field(default_factory=dict)
    isolated_compose_blueprint_path: str = "infra/compose.lakehouse-iceberg.yml"
    isolated_compose_present: bool = False
    all_core_pins_ok: bool = True
    tools: list[RuntimeToolCompatibilityItem] = Field(default_factory=list)


class StorageTargetItem(BaseModel):
    target_id: str
    source_namespace: str
    target_code: StorageTargetCode
    display_name: str
    environment_scope: Literal["LOCAL_CANONICAL", "ISOLATED_STAGING"]
    table_format: Literal["PARQUET_VERSIONED_V2", "APACHE_ICEBERG_V2"]
    catalog_type: Literal["LOCAL_FILE_MANIFEST", "ICEBERG_REST_CATALOG"]
    catalog_uri: str | None = None
    warehouse_uri: str | None = None
    provisioning_status: StorageProvisioningStatus
    is_active: bool
    pinned_versions: dict[str, str] = Field(default_factory=dict)
    last_preflight_at: datetime | None = None
    missing_prerequisites: list[str] = Field(default_factory=list)
    updated_at: datetime


class UpdateStorageTargetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_code: StorageTargetCode
    display_name: str | None = Field(default=None, min_length=3, max_length=140)
    catalog_uri: str | None = Field(default=None, max_length=300)
    warehouse_uri: str | None = Field(default=None, max_length=300)
    activate: bool = False
    run_preflight: bool = True
    reason: str = Field(min_length=4, max_length=300)


class SourceSemanticsItem(BaseModel):
    semantics_id: str
    source_namespace: str
    semantics_version: int
    status: Literal["ACTIVE", "SUPERSEDED"]
    dedup_strategy: DedupStrategyCode
    cancellation_policy: CancellationPolicyCode
    currency_policy: CurrencyPolicyCode
    late_arrival_mode: LateArrivalModeCode
    metric_registry_version: str
    supported_connector_types: list[str] = Field(default_factory=list)
    linked_contract_versions: dict[str, int] = Field(default_factory=dict)
    change_summary: str
    actor_username: str | None = None
    created_at: datetime


class CreateSourceSemanticsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dedup_strategy: DedupStrategyCode
    cancellation_policy: CancellationPolicyCode
    currency_policy: CurrencyPolicyCode
    late_arrival_mode: LateArrivalModeCode
    change_summary: str = Field(min_length=4, max_length=300)


class SchemaColumnSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    column_name: str = Field(min_length=1, max_length=64, pattern=r"^[a-z][a-z0-9_]{0,63}$")
    storage_type: str = Field(min_length=2, max_length=40)
    nullable: bool = True


class SchemaEvolutionItem(BaseModel):
    evolution_id: str
    source_namespace: str
    dataset_id: str
    evolution_version: int
    compatibility_mode: SchemaCompatMode
    compatibility_result: SchemaCompatResult
    status: SchemaEvolutionStatus
    added_columns: list[str] = Field(default_factory=list)
    removed_columns: list[str] = Field(default_factory=list)
    type_changes: list[str] = Field(default_factory=list)
    nullability_tightened: list[str] = Field(default_factory=list)
    change_summary: str
    migration_plan_ref: str | None = None
    proposed_by_username: str | None = None
    reviewed_by_username: str | None = None
    review_note: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None


class ProposeSchemaEvolutionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(min_length=2, max_length=64)
    compatibility_mode: SchemaCompatMode = "BACKWARD_COMPATIBLE"
    proposed_columns: list[SchemaColumnSpec] = Field(min_length=1, max_length=64)
    change_summary: str = Field(min_length=4, max_length=300)
    migration_plan_ref: str | None = Field(default=None, max_length=80)


class DecideSchemaEvolutionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["APPROVE", "REJECT"]
    review_note: str = Field(min_length=4, max_length=300)
    migration_plan_ref: str | None = Field(default=None, max_length=80)


class PartitionSliceSummary(BaseModel):
    partition_key: str
    row_count: int
    total_revenue: int
    order_count: int


class PartitionHealthSummary(BaseModel):
    active_snapshot_id: str | None = None
    silver_file_count: int = 0
    silver_total_bytes: int = 0
    gold_version_dir_count: int = 0
    gold_total_bytes: int = 0
    compacted_run_dir_count: int = 0
    small_files_count: int = 0
    small_file_threshold_bytes: int = 1_048_576
    logical_month_partitions: list[PartitionSliceSummary] = Field(default_factory=list)


class CompactionRunItem(BaseModel):
    compaction_id: str
    source_namespace: str
    source_snapshot_id: str
    source_gold_run_id: str
    partition_granularity: PartitionGranularity
    compression_codec: CompressionCodec
    dry_run: bool
    status: Literal["DRY_RUN_PLANNED", "SUCCEEDED", "FAILED"]
    files_before: int
    files_after: int
    bytes_before: int
    bytes_after: int
    partitions_written: int
    rows_verified: int
    revenue_verified: int
    canonical_untouched: bool = True
    manifest_sha256: str | None = None
    reason: str
    actor_username: str | None = None
    created_at: datetime


class TriggerCompactionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    partition_granularity: PartitionGranularity = "YEAR_MONTH"
    compression_codec: CompressionCodec = "ZSTD"
    dry_run: bool = True
    reason: str = Field(min_length=4, max_length=300)


class MigrationRunItem(BaseModel):
    migration_id: str
    source_namespace: str
    target_code: StorageTargetCode
    operation_type: MigrationOperationType
    status: MigrationRunStatus
    dry_run: bool
    baseline_snapshot_id: str | None = None
    target_snapshot_id: str | None = None
    backfill_start_date: date | None = None
    backfill_end_date: date | None = None
    parity_verified: bool
    duckdb_local_compatible: bool
    checksum_sha256: str | None = None
    missing_prerequisites: list[str] = Field(default_factory=list)
    summary_notes: str | None = None
    reason: str
    rolled_back_at: datetime | None = None
    actor_username: str | None = None
    created_at: datetime


class TriggerMigrationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_code: StorageTargetCode = "LOCAL_DUCKDB_PARQUET"
    operation_type: Literal[
        "DUAL_WRITE_SHADOW_VERIFY",
        "BACKFILL_REBUILD_STAGING",
        "ICEBERG_TARGET_PREFLIGHT",
    ] = "DUAL_WRITE_SHADOW_VERIFY"
    dry_run: bool = True
    backfill_start_date: date | None = None
    backfill_end_date: date | None = None
    reason: str = Field(min_length=4, max_length=300)


class RollbackMigrationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=4, max_length=300)


class RestoreEvidenceSummary(BaseModel):
    has_backup_manifest: bool = False
    latest_backup_code: str | None = None
    latest_backup_created_at: datetime | None = None
    latest_restore_verified: bool = False
    latest_restore_status: str = "NOT_VERIFIED"
    latest_restore_checked_at: datetime | None = None
    gold_snapshot_id: str | None = None


class LakehouseLifecycleWorkspaceResponse(BaseModel):
    architecture: StorageArchitectureSummary
    runtime_compatibility: LakehouseRuntimeCompatibility
    storage_targets: list[StorageTargetItem]
    partition_health: PartitionHealthSummary
    active_semantics: SourceSemanticsItem
    semantics_history: list[SourceSemanticsItem]
    schema_evolutions: list[SchemaEvolutionItem]
    compaction_runs: list[CompactionRunItem]
    migration_runs: list[MigrationRunItem]
    restore_evidence: RestoreEvidenceSummary


class LakehouseOverviewSummaryResponse(BaseModel):
    source_namespace: str
    active_snapshot_id: str | None = None
    active_snapshot_version: int | None = None
    metric_registry_version: str
    active_engine_mode: Literal["LIGHTWEIGHT_LOCAL_DUCKDB_PARQUET"] = "LIGHTWEIGHT_LOCAL_DUCKDB_PARQUET"
    active_engine_label_vi: str
    iceberg_enabled: bool = False
    spark_enabled: bool = False
    streaming_enabled: bool = False
    distributed_catalog_enabled: bool = False
    upgrade_target_status: StorageProvisioningStatus = "NOT_PROVISIONED"
    duckdb_local_compatible: bool = True
    semantics_version: int
    semantics_aligned_with_contracts: bool
    approved_schema_evolutions_count: int
    pending_schema_evolutions_count: int
    partition_count: int
    small_files_count: int
    compaction_runs_count: int
    latest_compaction_status: str | None = None
    latest_compaction_at: datetime | None = None
    latest_migration_status: str | None = None
    protected_snapshots_count: int
    bronze_batches_protected_count: int
    latest_restore_verified: bool
    latest_restore_status: str
