from __future__ import annotations

from datetime import date, datetime, timezone

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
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


class LakehouseRetentionPolicy(Base):
    """Namespace-scoped retention guardrails protecting Bronze and referenced Gold snapshots."""

    __tablename__ = "lakehouse_retention_policies"
    __table_args__ = (
        UniqueConstraint("source_namespace", name="uq_lakehouse_retention_ns"),
        CheckConstraint(
            "min_retain_versions >= 2 AND min_retain_versions <= 100",
            name="ck_lakehouse_retention_min_versions",
        ),
        CheckConstraint(
            "min_retain_days >= 1 AND min_retain_days <= 3650",
            name="ck_lakehouse_retention_min_days",
        ),
        CheckConstraint(
            "keep_bronze_immutable IS TRUE",
            name="ck_lakehouse_retention_bronze_immutable",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    min_retain_versions: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=5,
        server_default=sa.text("5"),
    )
    min_retain_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=30,
        server_default=sa.text("30"),
    )
    keep_bronze_immutable: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
    )
    notes: Mapped[str | None] = mapped_column(String(300), nullable=True)
    updated_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class LakehouseGovernanceEvent(Base):
    """Immutable audit log for snapshot promotions, rollbacks, retention, and LAKE-72 lifecycle actions."""

    __tablename__ = "lakehouse_governance_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('SNAPSHOT_PROMOTED', 'SNAPSHOT_ROLLED_BACK', "
            "'RETENTION_POLICY_UPDATED', 'RETENTION_CLEANUP_EXECUTED', 'RETENTION_DRY_RUN', "
            "'STORAGE_TARGET_UPDATED', 'SOURCE_SEMANTICS_UPDATED', 'SCHEMA_EVOLUTION_DECIDED', "
            "'COMPACTION_EXECUTED', 'MIGRATION_EXECUTED', 'MIGRATION_ROLLED_BACK')",
            name="ck_lakehouse_gov_events_type",
        ),
        Index("ix_lakehouse_gov_events_ns_created", "source_namespace", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)

    from_snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    to_snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    from_gold_run_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    to_gold_run_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    from_snapshot_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    to_snapshot_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    forecast_guard_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    summary_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason: Mapped[str] = mapped_column(String(300), nullable=False)

    actor_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )


class LakehouseStorageTarget(Base):
    """3NF storage target profile distinguishing local DuckDB/Parquet from isolated Iceberg/S3 upgrade targets."""

    __tablename__ = "lakehouse_storage_targets"
    __table_args__ = (
        UniqueConstraint("source_namespace", "target_code", name="uq_lakehouse_targets_ns_code"),
        CheckConstraint(
            "target_code IN ('LOCAL_DUCKDB_PARQUET', 'ISOLATED_ICEBERG_REST_S3')",
            name="ck_lakehouse_targets_code",
        ),
        CheckConstraint(
            "environment_scope IN ('LOCAL_CANONICAL', 'ISOLATED_STAGING')",
            name="ck_lakehouse_targets_env_scope",
        ),
        CheckConstraint(
            "table_format IN ('PARQUET_VERSIONED_V2', 'APACHE_ICEBERG_V2')",
            name="ck_lakehouse_targets_table_format",
        ),
        CheckConstraint(
            "catalog_type IN ('LOCAL_FILE_MANIFEST', 'ICEBERG_REST_CATALOG')",
            name="ck_lakehouse_targets_catalog_type",
        ),
        CheckConstraint(
            "provisioning_status IN ('ACTIVE_LOCAL', 'NOT_PROVISIONED', 'PREFLIGHT_BLOCKED', 'READY_ISOLATED')",
            name="ck_lakehouse_targets_prov_status",
        ),
        CheckConstraint(
            "NOT (target_code = 'ISOLATED_ICEBERG_REST_S3' AND provisioning_status = 'ACTIVE_LOCAL')",
            name="ck_lakehouse_targets_iceberg_not_local",
        ),
        CheckConstraint(
            "NOT (target_code = 'ISOLATED_ICEBERG_REST_S3' AND is_active IS TRUE AND provisioning_status != 'READY_ISOLATED')",
            name="ck_lakehouse_targets_no_unprovisioned_active",
        ),
        Index(
            "uq_lakehouse_targets_single_active",
            "source_namespace",
            unique=True,
            postgresql_where=sa.text("is_active IS TRUE"),
        ),
        Index("ix_lakehouse_targets_ns", "source_namespace"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    target_code: Mapped[str] = mapped_column(String(40), nullable=False)
    display_name: Mapped[str] = mapped_column(String(140), nullable=False)
    environment_scope: Mapped[str] = mapped_column(String(32), nullable=False)
    table_format: Mapped[str] = mapped_column(String(32), nullable=False)
    catalog_type: Mapped[str] = mapped_column(String(32), nullable=False)
    catalog_uri: Mapped[str | None] = mapped_column(String(300), nullable=True)
    warehouse_uri: Mapped[str | None] = mapped_column(String(300), nullable=True)
    provisioning_status: Mapped[str] = mapped_column(String(32), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    pinned_versions_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="{}",
        server_default=sa.text("'{}'"),
    )
    last_preflight_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_preflight_summary_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class LakehouseSourceSemantics(Base):
    """3NF versioned multi-source semantic contract per source_namespace."""

    __tablename__ = "lakehouse_source_semantics"
    __table_args__ = (
        UniqueConstraint("source_namespace", "semantics_version", name="uq_lakehouse_semantics_ns_ver"),
        CheckConstraint("semantics_version >= 1", name="ck_lakehouse_semantics_ver_pos"),
        CheckConstraint("status IN ('ACTIVE', 'SUPERSEDED')", name="ck_lakehouse_semantics_status"),
        CheckConstraint(
            "dedup_strategy IN ('STRICT_REJECT_DUPLICATE', 'ORDER_PRODUCT_LAST_WRITE_WINS')",
            name="ck_lakehouse_semantics_dedup",
        ),
        CheckConstraint(
            "cancellation_policy IN ('EXCLUDE_CANCELLED', 'FLAG_SEPARATE_METRIC')",
            name="ck_lakehouse_semantics_cancel",
        ),
        CheckConstraint(
            "currency_policy IN ('SINGLE_CURRENCY_VND', 'PRESERVE_SOURCE_CURRENCY')",
            name="ck_lakehouse_semantics_currency",
        ),
        CheckConstraint(
            "late_arrival_mode IN ('WATERMARK_QUARANTINE', 'WATERMARK_REBUILD_SNAPSHOT')",
            name="ck_lakehouse_semantics_late",
        ),
        Index(
            "uq_lakehouse_semantics_single_active",
            "source_namespace",
            unique=True,
            postgresql_where=sa.text("status = 'ACTIVE'"),
        ),
        Index("ix_lakehouse_semantics_ns_created", "source_namespace", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    semantics_version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    dedup_strategy: Mapped[str] = mapped_column(String(40), nullable=False)
    cancellation_policy: Mapped[str] = mapped_column(String(40), nullable=False)
    currency_policy: Mapped[str] = mapped_column(String(40), nullable=False)
    late_arrival_mode: Mapped[str] = mapped_column(String(40), nullable=False)
    metric_registry_version: Mapped[str] = mapped_column(String(32), nullable=False)
    supported_connector_types_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="[]",
        server_default=sa.text("'[]'"),
    )
    linked_contract_versions_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="{}",
        server_default=sa.text("'{}'"),
    )
    change_summary: Mapped[str] = mapped_column(String(300), nullable=False)
    actor_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )


class LakehouseSchemaEvolution(Base):
    """3NF versioned schema evolution ledger with compatibility classification and breaking-change gate."""

    __tablename__ = "lakehouse_schema_evolutions"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "dataset_id",
            "evolution_version",
            name="uq_lakehouse_sev_ns_ds_ver",
        ),
        CheckConstraint("evolution_version >= 1", name="ck_lakehouse_sev_ver_pos"),
        CheckConstraint(
            "compatibility_mode IN ('BACKWARD_COMPATIBLE', 'FULL_COMPATIBLE', 'STRICT_NO_BREAKING')",
            name="ck_lakehouse_sev_compat_mode",
        ),
        CheckConstraint(
            "compatibility_result IN ('UNCHANGED', 'ADDITIVE_COMPATIBLE', 'BREAKING_INCOMPATIBLE')",
            name="ck_lakehouse_sev_compat_res",
        ),
        CheckConstraint(
            "status IN ('PROPOSED', 'APPROVED', 'REJECTED', 'SUPERSEDED')",
            name="ck_lakehouse_sev_status",
        ),
        Index(
            "uq_lakehouse_sev_single_approved",
            "source_namespace",
            "dataset_id",
            unique=True,
            postgresql_where=sa.text("status = 'APPROVED'"),
        ),
        Index("ix_lakehouse_sev_ns_ds", "source_namespace", "dataset_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    dataset_id: Mapped[str] = mapped_column(String(64), nullable=False)
    evolution_version: Mapped[int] = mapped_column(Integer, nullable=False)
    compatibility_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    compatibility_result: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PROPOSED")
    base_columns_json: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_columns_json: Mapped[str] = mapped_column(Text, nullable=False)
    diff_json: Mapped[str] = mapped_column(Text, nullable=False)
    change_summary: Mapped[str] = mapped_column(String(300), nullable=False)
    migration_plan_ref: Mapped[str | None] = mapped_column(String(80), nullable=True)
    proposed_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    review_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LakehouseCompactionRun(Base):
    """3NF non-destructive partitioned Parquet compaction run audit record."""

    __tablename__ = "lakehouse_compaction_runs"
    __table_args__ = (
        CheckConstraint(
            "partition_granularity IN ('YEAR_MONTH', 'DATE')",
            name="ck_lakehouse_cmp_granularity",
        ),
        CheckConstraint(
            "compression_codec IN ('ZSTD', 'SNAPPY')",
            name="ck_lakehouse_cmp_codec",
        ),
        CheckConstraint(
            "status IN ('DRY_RUN_PLANNED', 'SUCCEEDED', 'FAILED')",
            name="ck_lakehouse_cmp_status",
        ),
        CheckConstraint("files_before >= 0 AND files_after >= 0", name="ck_lakehouse_cmp_files_nn"),
        CheckConstraint("bytes_before >= 0 AND bytes_after >= 0", name="ck_lakehouse_cmp_bytes_nn"),
        CheckConstraint("partitions_written >= 0", name="ck_lakehouse_cmp_parts_nn"),
        Index("ix_lakehouse_cmp_ns_created", "source_namespace", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    source_snapshot_id: Mapped[str] = mapped_column(String(64), nullable=False)
    source_gold_run_id: Mapped[str] = mapped_column(String(80), nullable=False)
    partition_granularity: Mapped[str] = mapped_column(String(20), nullable=False)
    compression_codec: Mapped[str] = mapped_column(String(16), nullable=False)
    dry_run: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    files_before: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    files_after: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bytes_before: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    bytes_after: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    partitions_written: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_verified: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    revenue_verified: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    output_relpath: Mapped[str | None] = mapped_column(String(255), nullable=True)
    manifest_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    summary_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="{}",
        server_default=sa.text("'{}'"),
    )
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    actor_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )


class LakehouseMigrationRun(Base):
    """3NF migration, shadow parity verification, staged backfill, and rollback ledger."""

    __tablename__ = "lakehouse_migration_runs"
    __table_args__ = (
        CheckConstraint(
            "target_code IN ('LOCAL_DUCKDB_PARQUET', 'ISOLATED_ICEBERG_REST_S3')",
            name="ck_lakehouse_mig_target_code",
        ),
        CheckConstraint(
            "operation_type IN ('DUAL_WRITE_SHADOW_VERIFY', 'BACKFILL_REBUILD_STAGING', "
            "'ICEBERG_TARGET_PREFLIGHT', 'ROLLBACK_TO_LOCAL')",
            name="ck_lakehouse_mig_op_type",
        ),
        CheckConstraint(
            "status IN ('SUCCEEDED', 'BLOCKED_INFRA_NOT_PROVISIONED', 'FAILED', 'ROLLED_BACK')",
            name="ck_lakehouse_mig_status",
        ),
        CheckConstraint(
            "duckdb_local_compatible IS TRUE OR operation_type != 'ROLLBACK_TO_LOCAL'",
            name="ck_lakehouse_mig_rollback_local_compat",
        ),
        CheckConstraint(
            "NOT (operation_type = 'ICEBERG_TARGET_PREFLIGHT' AND status = 'SUCCEEDED' AND parity_verified IS FALSE)",
            name="ck_lakehouse_mig_preflight_parity",
        ),
        Index("ix_lakehouse_mig_ns_created", "source_namespace", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    target_code: Mapped[str] = mapped_column(String(40), nullable=False)
    operation_type: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(36), nullable=False)
    dry_run: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    baseline_snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    target_snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    backfill_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    backfill_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    parity_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    duckdb_local_compatible: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
    )
    staging_output_relpath: Mapped[str | None] = mapped_column(String(255), nullable=True)
    checksum_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    summary_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="{}",
        server_default=sa.text("'{}'"),
    )
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    rolled_back_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rolled_back_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
