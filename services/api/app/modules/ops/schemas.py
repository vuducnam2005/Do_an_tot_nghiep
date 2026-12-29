"""Pydantic schemas for dependency-aware readiness, observability telemetry, and ops verification (OPS-39)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

DependencyComponent = Literal[
    "operational_db",
    "schema_alignment",
    "analytics_store",
    "background_workers",
]
DependencyProbeStatus = Literal["HEALTHY", "DEGRADED", "UNHEALTHY", "NOT_CONFIGURED"]
ReadinessStatus = Literal["READY", "DEGRADED", "NOT_READY"]

OpsEnvName = Literal["development", "staging", "local_release"]
OpsDeployEventType = Literal[
    "RELEASE_PACKAGED",
    "STAGING_PREFLIGHT",
    "READINESS_VERIFIED",
    "DEPLOY_STARTED",
    "DEPLOY_SUCCEEDED",
    "DEPLOY_FAILED",
    "ROLLBACK_EXECUTED",
]
OpsDeployStatus = Literal["RECORDED", "VERIFIED", "FAILED", "ROLLED_BACK"]
OpsVerificationKind = Literal[
    "LOAD_BASELINE",
    "SECURITY_SCAN",
    "RELEASE_REPRO",
    "CI_LOCAL_GATE",
    "COMPAT_CHECK",
]
OpsVerificationStatus = Literal["PASSED", "FAILED", "PARTIAL"]


class DependencyProbeItem(BaseModel):
    """Sanitized status of an internal runtime dependency without DSNs, keys, or filesystem paths."""

    component: DependencyComponent
    label_vi: str
    status: DependencyProbeStatus
    latency_ms: float | None = None
    detail_vi: str


class OpsReadinessResponse(BaseModel):
    """Dependency-aware service readiness payload."""

    readiness_status: ReadinessStatus
    service: str
    version: str
    environment: str
    checked_at: datetime
    total_latency_ms: float
    checks: list[DependencyProbeItem]


class OpsRouteGroupStats(BaseModel):
    route_group: str
    request_count: int
    success_2xx_count: int
    client_4xx_count: int
    server_5xx_count: int
    latency_p50_ms: float
    latency_p95_ms: float
    latency_p99_ms: float
    avg_latency_ms: float


class OpsTelemetrySummary(BaseModel):
    window_samples: int
    buffer_capacity: int
    request_count: int
    success_2xx_count: int
    client_4xx_count: int
    server_5xx_count: int
    error_5xx_rate_pct: float
    latency_p50_ms: float
    latency_p95_ms: float
    latency_p99_ms: float
    avg_latency_ms: float
    by_group: list[OpsRouteGroupStats]


class OpsResourceMetrics(BaseModel):
    process_rss_mb: float
    process_cpu_seconds: float
    uptime_seconds: float
    active_threads: int
    disk_free_mb: float
    disk_used_pct: float


class OpsQueueTelemetry(BaseModel):
    platform_queued: int
    platform_running: int
    platform_failed: int
    platform_stale_leases: int
    sales_imports_queued: int
    sales_imports_failed: int
    enabled_schedules_count: int
    sales_worker_alive: bool | None = None
    platform_worker_alive: bool | None = None


class OpsTelemetryRollupItem(BaseModel):
    rollup_id: str
    window_label: str
    route_group: str
    request_count: int
    server_5xx_count: int
    latency_p50_ms: float
    latency_p95_ms: float
    latency_p99_ms: float
    process_rss_mb: float
    disk_free_mb: float
    recorded_at: datetime


class OpsDeploymentEventItem(BaseModel):
    event_id: str
    environment_name: OpsEnvName
    release_version: str
    git_revision: str | None = None
    event_type: OpsDeployEventType
    status: OpsDeployStatus
    target_ref: str | None = None
    artifact_sha256: str | None = None
    notes_vi: str | None = None
    is_live_cloud_deploy: bool
    actor_username: str
    created_at: datetime


class OpsVerificationRunItem(BaseModel):
    run_id: str
    run_kind: OpsVerificationKind
    status: OpsVerificationStatus
    summary: dict[str, Any]
    artifact_sha256: str | None = None
    duration_ms: int
    actor_username: str
    created_at: datetime


class OpsCompatContractResponse(BaseModel):
    """API version, schema compatibility, and caching contract summary (F25-06)."""

    api_prefix: str
    app_version: str
    openapi_paths_count: int
    required_headers: list[str]
    cache_control_sensitive: str
    cache_control_static: str
    staging_isolation_verified: bool
    remote_ci_status: str


class OpsOverviewResponse(BaseModel):
    can_manage_ops: bool
    readiness: OpsReadinessResponse
    telemetry: OpsTelemetrySummary
    resources: OpsResourceMetrics
    queues: OpsQueueTelemetry
    compat_contract: OpsCompatContractResponse
    recent_rollups: list[OpsTelemetryRollupItem]
    recent_deployments: list[OpsDeploymentEventItem]
    recent_verifications: list[OpsVerificationRunItem]


class OpsOverviewSummaryResponse(BaseModel):
    """Lightweight permission-gated summary for D03/D17 on /dashboard."""

    can_manage_ops: bool
    readiness_status: ReadinessStatus
    request_count: int
    server_5xx_count: int
    latency_p50_ms: float
    latency_p95_ms: float
    queued_total: int
    failed_jobs_total: int
    latest_deploy_event_type: str | None = None
    latest_deploy_status: str | None = None
    latest_deploy_at: datetime | None = None
    latest_security_scan_status: str | None = None
    latest_load_status: str | None = None
    checked_at: datetime


class StockCheckExample(BaseModel):
    code: str
    name: str
    location: str | None = None
    expected: int
    actual: int
    problem_vi: str


class StockCheckResult(BaseModel):
    key: str
    title_vi: str
    issue_count: int
    examples: list[StockCheckExample]


class StockReconciliationResponse(BaseModel):
    """Latest finished stock check. ``checks`` is empty until the first one has finished."""

    checked_at: datetime | None = None
    issue_count: int = 0
    checks: list[StockCheckResult] = []
    is_running: bool = False
    last_run_failed: bool = False
    # True when the last result is too old to be trusted, for example because the nightly run has stopped.
    is_overdue: bool = False
    can_run: bool = False


class RunLoadBaselineRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rounds: int = Field(default=30, ge=10, le=120)


class RecordDeploymentEventRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment_name: OpsEnvName
    release_version: str = Field(min_length=2, max_length=64)
    git_revision: str | None = Field(default=None, max_length=64)
    event_type: OpsDeployEventType
    status: OpsDeployStatus
    target_ref: str | None = Field(default=None, max_length=120)
    artifact_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    notes_vi: str | None = Field(default=None, max_length=500)
