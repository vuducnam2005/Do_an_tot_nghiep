"""ORM models for ops_telemetry_rollups, ops_deployment_events, and ops_verification_runs (OPS-39)."""

from __future__ import annotations

from datetime import datetime, timezone

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class OpsTelemetryRollup(Base):
    """Persisted point-in-time snapshot of HTTP latency percentiles, errors, and process resources."""

    __tablename__ = "ops_telemetry_rollups"
    __table_args__ = (
        UniqueConstraint("public_id", name="uq_ops_telemetry_rollups_pub"),
        CheckConstraint("request_count >= 0", name="ck_ops_rollups_req_nonneg"),
        CheckConstraint("server_5xx_count >= 0", name="ck_ops_rollups_5xx_nonneg"),
        CheckConstraint("latency_p95_ms >= 0.0", name="ck_ops_rollups_lat_nonneg"),
        Index("ix_ops_rollups_ns_time", "source_namespace", "recorded_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    window_label: Mapped[str] = mapped_column(
        String(32), nullable=False, default="ROLLING_SNAPSHOT", server_default=sa.text("'ROLLING_SNAPSHOT'")
    )
    route_group: Mapped[str] = mapped_column(
        String(32), nullable=False, default="ALL", server_default=sa.text("'ALL'")
    )
    request_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=sa.text("0"))
    success_2xx_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=sa.text("0"))
    client_4xx_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=sa.text("0"))
    server_5xx_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=sa.text("0"))
    latency_p50_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default=sa.text("0.0"))
    latency_p95_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default=sa.text("0.0"))
    latency_p99_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default=sa.text("0.0"))
    avg_latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default=sa.text("0.0"))
    process_rss_mb: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default=sa.text("0.0"))
    process_cpu_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default=sa.text("0.0"))
    disk_free_mb: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default=sa.text("0.0"))
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )


class OpsDeploymentEvent(Base):
    """Explicit event ledger for local release packages, staging preflight, readiness checks, and rollbacks."""

    __tablename__ = "ops_deployment_events"
    __table_args__ = (
        UniqueConstraint("public_id", name="uq_ops_deployment_events_pub"),
        CheckConstraint(
            "environment_name IN ('development', 'staging', 'local_release')",
            name="ck_ops_deploy_env",
        ),
        CheckConstraint(
            "event_type IN ('RELEASE_PACKAGED', 'STAGING_PREFLIGHT', 'READINESS_VERIFIED', 'DEPLOY_STARTED', 'DEPLOY_SUCCEEDED', 'DEPLOY_FAILED', 'ROLLBACK_EXECUTED')",
            name="ck_ops_deploy_event_type",
        ),
        CheckConstraint(
            "status IN ('RECORDED', 'VERIFIED', 'FAILED', 'ROLLED_BACK')",
            name="ck_ops_deploy_status",
        ),
        Index("ix_ops_deploy_ns_time", "source_namespace", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    environment_name: Mapped[str] = mapped_column(String(24), nullable=False)
    release_version: Mapped[str] = mapped_column(String(64), nullable=False)
    git_revision: Mapped[str | None] = mapped_column(String(64), nullable=True)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    target_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    artifact_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    notes_vi: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_live_cloud_deploy: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa.text("false")
    )
    actor_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_username: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )


class OpsVerificationRun(Base):
    """Persisted verification record for load baselines, security/dependency scans, and release repro."""

    __tablename__ = "ops_verification_runs"
    __table_args__ = (
        UniqueConstraint("public_id", name="uq_ops_verification_runs_pub"),
        CheckConstraint(
            "run_kind IN ('LOAD_BASELINE', 'SECURITY_SCAN', 'RELEASE_REPRO', 'CI_LOCAL_GATE', 'COMPAT_CHECK')",
            name="ck_ops_verif_kind",
        ),
        CheckConstraint(
            "status IN ('PASSED', 'FAILED', 'PARTIAL')",
            name="ck_ops_verif_status",
        ),
        CheckConstraint("duration_ms >= 0", name="ck_ops_verif_dur_nonneg"),
        Index("ix_ops_verif_ns_time", "source_namespace", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    run_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    summary_json: Mapped[str] = mapped_column(
        Text, nullable=False, default="{}", server_default=sa.text("'{}'")
    )
    artifact_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=sa.text("0"))
    actor_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_username: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )
