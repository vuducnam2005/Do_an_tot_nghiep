from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.data_pipeline.schemas import DataClassification
from app.modules.sources.security import validate_sql_identifier

ConnectorType = Literal[
    "MANUAL_FILE",
    "REST_API_READ",
    "WEBHOOK_INTAKE",
    "POSTGRES_READ",
    "MYSQL_READ",
    "SQLSERVER_READ",
    "POS_HTTP_READ",
    "ERP_HTTP_READ",
    "CDC_EVENT_INTAKE",
]
PULL_CONNECTOR_TYPES: tuple[str, ...] = (
    "REST_API_READ",
    "POSTGRES_READ",
    "MYSQL_READ",
    "SQLSERVER_READ",
    "POS_HTTP_READ",
    "ERP_HTTP_READ",
)
DB_CONNECTOR_TYPES: tuple[str, ...] = (
    "POSTGRES_READ",
    "MYSQL_READ",
    "SQLSERVER_READ",
)
POS_ERP_CONNECTOR_TYPES: tuple[str, ...] = (
    "POS_HTTP_READ",
    "ERP_HTTP_READ",
)

SourceStatus = Literal["ACTIVE", "PAUSED", "ERROR", "UNCONFIGURED"]
SyncRunStatus = Literal["NEVER_RUN", "RUNNING", "SUCCEEDED", "FAILED"]
SyncTriggerType = Literal[
    "MANUAL",
    "TEST_CONNECTION",
    "WEBHOOK",
    "SCHEDULED",
    "BACKFILL",
    "CDC",
    "REPLAY",
    "DISCOVERY",
]
SyncModeType = Literal[
    "MANUAL_BATCH",
    "BATCH_INCREMENTAL",
    "EVENT_DRIVEN_WEBHOOK",
    "CDC_EVENT_INTAKE",
]
SchemaDriftPolicy = Literal["ALLOW_ADDITIVE", "WARN_ON_DRIFT", "BLOCK_ON_BREAKING"]
SchemaDriftStatus = Literal["INITIAL", "UNCHANGED", "ADDITIVE", "BREAKING"]
ApiKeyScope = Literal["sources:webhook_ingest", "sources:cdc_ingest", "sources:read"]
WebhookEventStatus = Literal["ACCEPTED", "COMMITTED", "DUPLICATE_IGNORED", "REJECTED"]
CdcOperationType = Literal["INSERT", "UPDATE", "UPSERT", "DELETE", "SNAPSHOT"]
CdcEventStatus = Literal["COMMITTED", "DUPLICATE_IGNORED", "QUARANTINED", "DEAD_LETTERED", "REPLAYED"]
DeadLetterStage = Literal["VALIDATION", "SCHEMA_DRIFT", "LATE_ARRIVAL", "CONFLICT", "TOMBSTONE", "COMMIT"]
DeadLetterStatus = Literal["PENDING", "REPLAYED", "DISMISSED"]
ReconciliationStatus = Literal["MATCHED", "DISCREPANCY_FOUND", "SOURCE_UNAVAILABLE"]
DatabaseTlsMode = Literal["REQUIRE", "VERIFY_CA", "VERIFY_FULL", "PREFER_DEV_LOOPBACK"]
PosProviderProfile = Literal["KIOTVIET_V1", "SAPO_POS_V1", "HARAVAN_POS_V1", "GENERIC_POS_V1"]
ErpProviderProfile = Literal["MISA_AMIS_V1", "ODOO_REST_V1", "SAP_ODATA_READ_V1", "GENERIC_ERP_V1"]


class RestConnectorConfig(BaseModel):
    """Non-secret configuration for the read-only REST API JSON connector."""

    model_config = ConfigDict(extra="forbid")

    base_url: str = Field(min_length=8, max_length=300)
    endpoint_path: str = Field(default="/orders", min_length=1, max_length=200)
    items_json_path: str = Field(default="items", min_length=1, max_length=80)
    next_cursor_json_path: str | None = Field(default="next_cursor", max_length=80)
    cursor_param: str = Field(default="cursor", min_length=1, max_length=64)
    from_param: str = Field(default="from", min_length=1, max_length=64)
    to_param: str = Field(default="to", min_length=1, max_length=64)
    auth_header_name: str = Field(default="Authorization", min_length=1, max_length=64)
    auth_scheme: Literal["Bearer", "ApiKey", "None"] = "Bearer"
    proxy_url: str | None = Field(default=None, max_length=300)
    field_mapping: dict[str, str] = Field(default_factory=dict)

    @field_validator("endpoint_path")
    @classmethod
    def validate_endpoint_path(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned.startswith("/"):
            cleaned = "/" + cleaned
        if "://" in cleaned or "?" in cleaned or "#" in cleaned:
            raise ValueError("Đường dẫn nguồn không được chứa giao thức hoặc query fragment.")
        return cleaned


class DatabaseConnectorConfig(BaseModel):
    """Strictly scoped read-only incremental database connector configuration (no raw SQL or DB scanning)."""

    model_config = ConfigDict(extra="forbid")

    host: str = Field(min_length=2, max_length=200)
    port: int = Field(default=5432, ge=1, le=65535)
    database_name: str = Field(min_length=1, max_length=63)
    username: str = Field(min_length=1, max_length=64)
    allowed_schema: str = Field(default="public", min_length=1, max_length=63)
    source_table: str = Field(min_length=1, max_length=63)
    watermark_column: str = Field(default="updated_at", min_length=1, max_length=63)
    tiebreaker_column: str = Field(default="order_id", min_length=1, max_length=63)
    order_date_column: str = Field(default="order_date", min_length=1, max_length=63)
    tls_mode: DatabaseTlsMode = "REQUIRE"
    connect_timeout_seconds: int = Field(default=8, ge=2, le=15)
    statement_timeout_ms: int = Field(default=10_000, ge=1000, le=15_000)
    batch_size: int = Field(default=500, ge=1, le=2000)
    field_mapping: dict[str, str] = Field(default_factory=dict)

    @field_validator(
        "database_name",
        "allowed_schema",
        "source_table",
        "watermark_column",
        "tiebreaker_column",
        "order_date_column",
    )
    @classmethod
    def validate_identifiers(cls, value: str, info: Any) -> str:
        return validate_sql_identifier(value, label=str(info.field_name))


class PosErpConnectorConfig(BaseModel):
    """Documented HTTPS read-only incremental connector contract for POS and ERP providers."""

    model_config = ConfigDict(extra="forbid")

    provider_profile: str = Field(default="GENERIC_POS_V1", min_length=3, max_length=48)
    base_url: str = Field(min_length=8, max_length=300)
    endpoint_path: str = Field(default="/invoices", min_length=1, max_length=200)
    items_json_path: str = Field(default="data", min_length=1, max_length=80)
    lines_json_path: str | None = Field(default="invoiceDetails", max_length=80)
    next_cursor_json_path: str | None = Field(default="next_cursor", max_length=80)
    cursor_param: str = Field(default="cursor", min_length=1, max_length=64)
    from_param: str = Field(default="updated_from", min_length=1, max_length=64)
    to_param: str = Field(default="updated_to", min_length=1, max_length=64)
    auth_header_name: str = Field(default="Authorization", min_length=1, max_length=64)
    auth_scheme: Literal["Bearer", "ApiKey", "None"] = "Bearer"
    proxy_url: str | None = Field(default=None, max_length=300)
    status_field: str = Field(default="status", min_length=1, max_length=64)
    exclude_statuses: list[str] = Field(default_factory=lambda: ["CANCELLED", "VOID", "DRAFT"])
    default_channel: str = Field(default="POS tại quầy", min_length=1, max_length=64)
    field_mapping: dict[str, str] = Field(default_factory=dict)

    @field_validator("endpoint_path")
    @classmethod
    def validate_endpoint_path(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned.startswith("/"):
            cleaned = "/" + cleaned
        if "://" in cleaned or "?" in cleaned or "#" in cleaned:
            raise ValueError("Đường dẫn nguồn POS/ERP không được chứa giao thức hoặc query fragment.")
        return cleaned


class WebhookSourceConfig(BaseModel):
    """Non-secret configuration for HMAC-signed webhook sales intake."""

    model_config = ConfigDict(extra="forbid")

    event_types: list[str] = Field(default_factory=lambda: ["sales.order.created"])
    field_mapping: dict[str, str] = Field(default_factory=dict)


class CdcSourceConfig(BaseModel):
    """Configuration for signed Change Data Capture / event-driven intake."""

    model_config = ConfigDict(extra="forbid")

    stream_name: str = Field(default="sales_orders", min_length=2, max_length=63)
    allowed_operations: list[CdcOperationType] = Field(
        default_factory=lambda: ["INSERT", "UPDATE", "UPSERT", "DELETE", "SNAPSHOT"]
    )
    expected_schema_version: str = Field(default="v1", min_length=1, max_length=32)
    max_lateness_seconds: int = Field(default=86400, ge=60, le=2_592_000)
    field_mapping: dict[str, str] = Field(default_factory=dict)

    @field_validator("stream_name")
    @classmethod
    def validate_stream(cls, value: str) -> str:
        return validate_sql_identifier(value, label="stream_name")


class CreateSourceRequest(BaseModel):
    """Create a registered source or connector with server-side secret encryption."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=300)
    connector_type: ConnectorType
    location_public_id: str | None = Field(default=None, max_length=32)
    schema_drift_policy: SchemaDriftPolicy = "WARN_ON_DRIFT"
    sla_target_seconds: int | None = Field(default=900, ge=60, le=604800)
    rest_config: RestConnectorConfig | None = None
    database_config: DatabaseConnectorConfig | None = None
    pos_erp_config: PosErpConnectorConfig | None = None
    webhook_config: WebhookSourceConfig | None = None
    cdc_config: CdcSourceConfig | None = None
    secret_value: str | None = Field(default=None, max_length=2048)

    @model_validator(mode="after")
    def validate_type_specific_config(self) -> "CreateSourceRequest":
        if self.connector_type == "REST_API_READ" and self.rest_config is None:
            raise ValueError("Nguồn REST cần cung cấp cấu hình kết nối rest_config.")
        if self.connector_type in DB_CONNECTOR_TYPES and self.database_config is None:
            raise ValueError("Nguồn cơ sở dữ liệu cần cung cấp cấu hình database_config chỉ đọc.")
        if self.connector_type in POS_ERP_CONNECTOR_TYPES and self.pos_erp_config is None:
            raise ValueError("Nguồn POS/ERP cần cung cấp cấu hình pos_erp_config.")
        if self.connector_type in ("WEBHOOK_INTAKE", "CDC_EVENT_INTAKE"):
            if not self.secret_value or len(self.secret_value.strip()) < 16:
                raise ValueError("Nguồn tiếp nhận sự kiện cần khóa bí mật ký xác thực tối thiểu 16 ký tự.")
        return self


class UpdateSourceRequest(BaseModel):
    """Update connector metadata, non-secret config, pause status, or rotate secret cleanly."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=300)
    status: Literal["ACTIVE", "PAUSED"] | None = None
    location_public_id: str | None = Field(default=None, max_length=32)
    schema_drift_policy: SchemaDriftPolicy | None = None
    sla_target_seconds: int | None = Field(default=None, ge=60, le=604800)
    rest_config: RestConnectorConfig | None = None
    database_config: DatabaseConnectorConfig | None = None
    pos_erp_config: PosErpConnectorConfig | None = None
    webhook_config: WebhookSourceConfig | None = None
    cdc_config: CdcSourceConfig | None = None
    secret_value: str | None = Field(default=None, max_length=2048)


class DataSourcePublic(BaseModel):
    """Sanitized source projection safe for UI, audit logs, and OpenAPI (never exposes secrets)."""

    source_id: str
    source_namespace: str
    name: str
    description: str | None = None
    connector_type: ConnectorType
    provider_profile: str | None = None
    sync_mode: SyncModeType
    schema_drift_policy: SchemaDriftPolicy
    sla_target_seconds: int | None = None
    observed_latency_ms: int | None = None
    observed_lag_seconds: int | None = None
    last_schema_fingerprint: str | None = None
    schema_drift_blocked: bool = False
    status: SourceStatus
    data_classification: DataClassification
    location_public_id: str | None = None
    location_name: str | None = None
    rest_config: RestConnectorConfig | None = None
    database_config: DatabaseConnectorConfig | None = None
    pos_erp_config: PosErpConnectorConfig | None = None
    webhook_config: WebhookSourceConfig | None = None
    cdc_config: CdcSourceConfig | None = None
    secret_configured: bool
    secret_mask: str | None = None
    cursor_value: str | None = None
    last_sync_at: datetime | None = None
    last_sync_status: SyncRunStatus
    last_error_code: str | None = None
    last_error_message: str | None = None
    total_synced_records: int = Field(ge=0)
    pending_dead_letters_count: int = Field(default=0, ge=0)
    created_by_username: str | None = None
    created_at: datetime
    updated_at: datetime


class SourceSyncRunItem(BaseModel):
    """Single historical sync, backfill, discovery, CDC, or test-connection execution record."""

    run_id: str
    source_id: str
    source_name: str
    trigger_type: SyncTriggerType
    status: Literal["RUNNING", "SUCCEEDED", "FAILED"]
    cursor_before: str | None = None
    cursor_after: str | None = None
    window_start: str | None = None
    window_end: str | None = None
    records_fetched: int = Field(ge=0)
    records_committed: int = Field(ge=0)
    skipped_duplicates: int = Field(ge=0)
    duration_ms: int | None = None
    source_lag_seconds: int | None = None
    late_events_count: int = Field(default=0, ge=0)
    schema_drift_detected: bool = False
    is_backfill: bool = False
    import_id: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    triggered_by_username: str | None = None
    started_at: datetime
    finished_at: datetime | None = None


class SourceTestConnectionResponse(BaseModel):
    """Read-only probe response returned by POST /api/v1/sources/{source_id}/test-connection."""

    source_id: str
    ok: bool
    http_status: int | None = None
    observed_latency_ms: int | None = None
    records_detected: int = Field(ge=0)
    detected_fields: list[str]
    message: str


class TriggerSourceSyncRequest(BaseModel):
    """Optional date window / idempotency key for triggering a bounded incremental pull sync."""

    model_config = ConfigDict(extra="forbid")

    window_start: str | None = Field(default=None, max_length=32)
    window_end: str | None = Field(default=None, max_length=32)
    idempotency_key: str | None = Field(default=None, max_length=120)


class TriggerBackfillRequest(BaseModel):
    """Bounded historical backfill request that preserves monotonic forward watermark."""

    model_config = ConfigDict(extra="forbid")

    window_start: str = Field(min_length=10, max_length=32)
    window_end: str = Field(min_length=10, max_length=32)
    idempotency_key: str | None = Field(default=None, max_length=120)
    preserve_watermark: bool = True


class SourceListResponse(BaseModel):
    items: list[DataSourcePublic]
    total: int = Field(ge=0)
    recent_runs: list[SourceSyncRunItem]
    has_active_external_sync: bool


class SourceRunListResponse(BaseModel):
    source_id: str
    items: list[SourceSyncRunItem]
    total: int = Field(ge=0)


class ConnectorCatalogEntry(BaseModel):
    """Honest capability descriptor showing runtime driver status and supported connector features."""

    connector_type: str
    title: str
    status: Literal["READY", "OPTIONAL_DRIVER_MISSING", "PLANNED_NOT_IMPLEMENTED"]
    target_prompt_code: str | None = None
    driver_package: str | None = None
    driver_installed: bool = True
    sync_mode: SyncModeType = "BATCH_INCREMENTAL"
    supports_cursor: bool
    supports_time_window: bool
    supports_cdc: bool = False
    supports_schema_discovery: bool = False
    supports_backfill: bool = False
    read_only_enforced: bool
    documented_contract_summary: str = ""
    description: str


class ConnectorCatalogResponse(BaseModel):
    items: list[ConnectorCatalogEntry]


class IntegrationApiKeyItem(BaseModel):
    key_id: str
    name: str
    key_prefix: str
    scopes: list[ApiKeyScope]
    location_public_id: str | None = None
    location_name: str | None = None
    is_active: bool
    expires_at: datetime | None = None
    last_used_at: datetime | None = None
    revoked_at: datetime | None = None
    created_by_username: str | None = None
    created_at: datetime


class IntegrationApiKeyListResponse(BaseModel):
    items: list[IntegrationApiKeyItem]
    total: int = Field(ge=0)


class CreateIntegrationApiKeyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    scopes: list[ApiKeyScope] = Field(min_length=1, max_length=3)
    location_public_id: str | None = Field(default=None, max_length=32)


class CreateIntegrationApiKeyResponse(IntegrationApiKeyItem):
    """Returned ONCE upon creation with plaintext token; never stored or retrievable later."""

    plaintext_key: str


class WebhookIntakeRequest(BaseModel):
    """Bounded signed webhook JSON intake payload."""

    model_config = ConfigDict(extra="forbid")

    event_type: str = Field(min_length=1, max_length=80)
    rows: list[dict[str, object]] = Field(min_length=1, max_length=500)


class WebhookIntakeResponse(BaseModel):
    event_id: str
    source_id: str
    delivery_id: str
    status: WebhookEventStatus
    records_committed: int = Field(ge=0)
    skipped_duplicates: int = Field(ge=0)
    import_id: str | None = None
    message: str


class SourceSchemaColumn(BaseModel):
    name: str
    data_type: str
    nullable: bool = True


class SourceSchemaDriftSummary(BaseModel):
    added_columns: list[str] = Field(default_factory=list)
    removed_columns: list[str] = Field(default_factory=list)
    type_changed_columns: list[str] = Field(default_factory=list)
    missing_required_fields: list[str] = Field(default_factory=list)


class SourceSchemaSnapshotItem(BaseModel):
    snapshot_id: str
    source_id: str
    stream_name: str
    schema_version: int
    fingerprint_sha256: str
    columns: list[SourceSchemaColumn]
    drift_status: SchemaDriftStatus
    drift_summary: SourceSchemaDriftSummary
    acknowledged_by_username: str | None = None
    acknowledged_at: datetime | None = None
    detected_at: datetime


class SourceDiscoveryResponse(BaseModel):
    source_id: str
    scope_label: str
    observed_latency_ms: int
    records_sampled: int = Field(ge=0)
    snapshot: SourceSchemaSnapshotItem
    drift_blocked: bool
    message: str


class SourceWatermarkItem(BaseModel):
    watermark_id: str
    stream_name: str
    watermark_column: str | None = None
    watermark_value: str | None = None
    tiebreaker_column: str | None = None
    tiebreaker_value: str | None = None
    last_sequence_no: int | None = None
    last_event_ts: datetime | None = None
    last_committed_at: datetime | None = None
    observed_lag_seconds: int | None = None
    late_events_total: int = Field(ge=0)
    out_of_order_total: int = Field(ge=0)
    updated_at: datetime


class SourceCdcEventItem(BaseModel):
    cdc_event_id: str
    stream_name: str
    event_id: str
    sequence_no: int | None = None
    operation: CdcOperationType
    event_ts: datetime
    received_at: datetime
    observed_lag_seconds: int | None = None
    is_late_event: bool
    is_out_of_order: bool
    schema_version_label: str | None = None
    status: CdcEventStatus
    import_id: str | None = None
    error_code: str | None = None
    error_message: str | None = None


class SourceDeadLetterItem(BaseModel):
    dlq_id: str
    source_id: str
    event_key: str
    failure_stage: DeadLetterStage
    error_code: str
    error_message: str
    sanitized_payload: dict[str, Any]
    retry_count: int = Field(ge=0)
    status: DeadLetterStatus
    resolved_by_username: str | None = None
    resolved_note: str | None = None
    created_at: datetime
    resolved_at: datetime | None = None


class SourceReconciliationRunItem(BaseModel):
    reconciliation_id: str
    source_id: str
    window_start: str | None = None
    window_end: str | None = None
    source_record_count: int = Field(ge=0)
    platform_record_count: int = Field(ge=0)
    missing_in_platform_count: int = Field(ge=0)
    duplicate_ignored_count: int = Field(ge=0)
    quarantined_or_dlq_count: int = Field(ge=0)
    source_total_revenue: float | None = None
    platform_total_revenue: float | None = None
    revenue_delta: float | None = None
    reconciliation_status: ReconciliationStatus
    details: dict[str, Any] = Field(default_factory=dict)
    triggered_by_username: str | None = None
    created_at: datetime


class SourceGovernanceResponse(BaseModel):
    source: DataSourcePublic
    watermarks: list[SourceWatermarkItem]
    schema_snapshots: list[SourceSchemaSnapshotItem]
    recent_cdc_events: list[SourceCdcEventItem]
    dead_letters: list[SourceDeadLetterItem]
    reconciliations: list[SourceReconciliationRunItem]


class CdcEventEnvelopeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(min_length=2, max_length=128)
    sequence_no: int | None = Field(default=None, ge=0)
    operation: CdcOperationType
    event_ts: datetime
    schema_version: str | None = Field(default="v1", max_length=64)
    stream_name: str | None = Field(default=None, max_length=63)
    after: dict[str, Any] | None = None
    before: dict[str, Any] | None = None


class CdcBatchIntakeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    events: list[CdcEventEnvelopeInput] = Field(min_length=1, max_length=200)


class CdcEventIntakeResultItem(BaseModel):
    cdc_event_id: str
    event_id: str
    operation: CdcOperationType
    status: CdcEventStatus
    is_late_event: bool
    is_out_of_order: bool
    observed_lag_seconds: int | None = None
    records_committed: int = Field(ge=0)
    dlq_id: str | None = None
    message: str


class CdcBatchIntakeResponse(BaseModel):
    source_id: str
    run_id: str
    events_received: int = Field(ge=0)
    committed_count: int = Field(ge=0)
    duplicate_ignored_count: int = Field(ge=0)
    quarantined_count: int = Field(ge=0)
    dead_lettered_count: int = Field(ge=0)
    late_events_count: int = Field(ge=0)
    out_of_order_count: int = Field(ge=0)
    observed_latency_ms: int = Field(ge=0)
    max_observed_lag_seconds: int | None = None
    results: list[CdcEventIntakeResultItem]


class AcknowledgeSchemaDriftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str | None = Field(default=None, max_length=300)


class ReplayDeadLetterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["REPLAY", "DISMISS"] = "REPLAY"
    note: str | None = Field(default=None, max_length=300)


class ReplayDeadLetterResponse(BaseModel):
    dlq_id: str
    status: DeadLetterStatus
    records_committed: int = Field(ge=0)
    import_id: str | None = None
    message: str


class TriggerReconciliationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    window_start: str | None = Field(default=None, max_length=32)
    window_end: str | None = Field(default=None, max_length=32)


class SourcesOverviewSummaryResponse(BaseModel):
    """Honest overview telemetry for /dashboard with observed latency and real batch vs event-driven distinction."""

    total_sources: int = Field(ge=0)
    active_sources: int = Field(ge=0)
    database_sources_count: int = Field(ge=0)
    pos_erp_sources_count: int = Field(ge=0)
    event_intake_sources_count: int = Field(ge=0)
    ingestion_mode: Literal["MANUAL_FILE_ONLY", "BATCH_INCREMENTAL", "SCHEDULED_BATCH", "EVENT_DRIVEN_ACTIVE"]
    ingestion_mode_label_vi: str
    has_live_event_source: bool
    observed_avg_sync_ms: int | None = None
    observed_last_lag_seconds: int | None = None
    sla_status: Literal["WITHIN_SLA", "SLA_BREACHED", "UNMEASURED"]
    sla_label_vi: str
    last_ingested_at: datetime | None = None
    cdc_events_committed_total: int = Field(ge=0)
    pending_dead_letters_total: int = Field(ge=0)
    drift_blocked_sources_count: int = Field(ge=0)
    latest_reconciliation_status: ReconciliationStatus | None = None
    latest_reconciliation_at: datetime | None = None
