"""Create LAKE-72 advanced lakehouse lifecycle tables (storage targets, semantics, schema evolutions, compaction, migrations).

Revision ID: 20261128_0043
Revises: 20261127_0042
Create Date: 2026-11-28 07:15:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261128_0043"
down_revision = "20261127_0042"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_lakehouse_gov_events_type", "lakehouse_governance_events", type_="check")
    op.create_check_constraint(
        "ck_lakehouse_gov_events_type",
        "lakehouse_governance_events",
        "event_type IN ('SNAPSHOT_PROMOTED', 'SNAPSHOT_ROLLED_BACK', "
        "'RETENTION_POLICY_UPDATED', 'RETENTION_CLEANUP_EXECUTED', 'RETENTION_DRY_RUN', "
        "'STORAGE_TARGET_UPDATED', 'SOURCE_SEMANTICS_UPDATED', 'SCHEMA_EVOLUTION_DECIDED', "
        "'COMPACTION_EXECUTED', 'MIGRATION_EXECUTED', 'MIGRATION_ROLLED_BACK')",
    )

    op.create_table(
        "lakehouse_storage_targets",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("target_code", sa.String(length=40), nullable=False),
        sa.Column("display_name", sa.String(length=140), nullable=False),
        sa.Column("environment_scope", sa.String(length=32), nullable=False),
        sa.Column("table_format", sa.String(length=32), nullable=False),
        sa.Column("catalog_type", sa.String(length=32), nullable=False),
        sa.Column("catalog_uri", sa.String(length=300), nullable=True),
        sa.Column("warehouse_uri", sa.String(length=300), nullable=True),
        sa.Column("provisioning_status", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("pinned_versions_json", sa.Text(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("last_preflight_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_preflight_summary_json", sa.Text(), nullable=True),
        sa.Column(
            "updated_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("source_namespace", "target_code", name="uq_lakehouse_targets_ns_code"),
        sa.CheckConstraint(
            "target_code IN ('LOCAL_DUCKDB_PARQUET', 'ISOLATED_ICEBERG_REST_S3')",
            name="ck_lakehouse_targets_code",
        ),
        sa.CheckConstraint(
            "environment_scope IN ('LOCAL_CANONICAL', 'ISOLATED_STAGING')",
            name="ck_lakehouse_targets_env_scope",
        ),
        sa.CheckConstraint(
            "table_format IN ('PARQUET_VERSIONED_V2', 'APACHE_ICEBERG_V2')",
            name="ck_lakehouse_targets_table_format",
        ),
        sa.CheckConstraint(
            "catalog_type IN ('LOCAL_FILE_MANIFEST', 'ICEBERG_REST_CATALOG')",
            name="ck_lakehouse_targets_catalog_type",
        ),
        sa.CheckConstraint(
            "provisioning_status IN ('ACTIVE_LOCAL', 'NOT_PROVISIONED', 'PREFLIGHT_BLOCKED', 'READY_ISOLATED')",
            name="ck_lakehouse_targets_prov_status",
        ),
        sa.CheckConstraint(
            "NOT (target_code = 'ISOLATED_ICEBERG_REST_S3' AND provisioning_status = 'ACTIVE_LOCAL')",
            name="ck_lakehouse_targets_iceberg_not_local",
        ),
        sa.CheckConstraint(
            "NOT (target_code = 'ISOLATED_ICEBERG_REST_S3' AND is_active IS TRUE AND provisioning_status != 'READY_ISOLATED')",
            name="ck_lakehouse_targets_no_unprovisioned_active",
        ),
    )
    op.create_index(
        "uq_lakehouse_targets_single_active",
        "lakehouse_storage_targets",
        ["source_namespace"],
        unique=True,
        postgresql_where=sa.text("is_active IS TRUE"),
    )
    op.create_index("ix_lakehouse_targets_ns", "lakehouse_storage_targets", ["source_namespace"])

    op.create_table(
        "lakehouse_source_semantics",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("semantics_version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default=sa.text("'ACTIVE'")),
        sa.Column("dedup_strategy", sa.String(length=40), nullable=False),
        sa.Column("cancellation_policy", sa.String(length=40), nullable=False),
        sa.Column("currency_policy", sa.String(length=40), nullable=False),
        sa.Column("late_arrival_mode", sa.String(length=40), nullable=False),
        sa.Column("metric_registry_version", sa.String(length=32), nullable=False),
        sa.Column(
            "supported_connector_types_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
        sa.Column(
            "linked_contract_versions_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
        sa.Column("change_summary", sa.String(length=300), nullable=False),
        sa.Column(
            "actor_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("source_namespace", "semantics_version", name="uq_lakehouse_semantics_ns_ver"),
        sa.CheckConstraint("semantics_version >= 1", name="ck_lakehouse_semantics_ver_pos"),
        sa.CheckConstraint("status IN ('ACTIVE', 'SUPERSEDED')", name="ck_lakehouse_semantics_status"),
        sa.CheckConstraint(
            "dedup_strategy IN ('STRICT_REJECT_DUPLICATE', 'ORDER_PRODUCT_LAST_WRITE_WINS')",
            name="ck_lakehouse_semantics_dedup",
        ),
        sa.CheckConstraint(
            "cancellation_policy IN ('EXCLUDE_CANCELLED', 'FLAG_SEPARATE_METRIC')",
            name="ck_lakehouse_semantics_cancel",
        ),
        sa.CheckConstraint(
            "currency_policy IN ('SINGLE_CURRENCY_VND', 'PRESERVE_SOURCE_CURRENCY')",
            name="ck_lakehouse_semantics_currency",
        ),
        sa.CheckConstraint(
            "late_arrival_mode IN ('WATERMARK_QUARANTINE', 'WATERMARK_REBUILD_SNAPSHOT')",
            name="ck_lakehouse_semantics_late",
        ),
    )
    op.create_index(
        "uq_lakehouse_semantics_single_active",
        "lakehouse_source_semantics",
        ["source_namespace"],
        unique=True,
        postgresql_where=sa.text("status = 'ACTIVE'"),
    )
    op.create_index(
        "ix_lakehouse_semantics_ns_created",
        "lakehouse_source_semantics",
        ["source_namespace", "created_at"],
    )

    op.create_table(
        "lakehouse_schema_evolutions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("dataset_id", sa.String(length=64), nullable=False),
        sa.Column("evolution_version", sa.Integer(), nullable=False),
        sa.Column("compatibility_mode", sa.String(length=32), nullable=False),
        sa.Column("compatibility_result", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default=sa.text("'PROPOSED'")),
        sa.Column("base_columns_json", sa.Text(), nullable=False),
        sa.Column("proposed_columns_json", sa.Text(), nullable=False),
        sa.Column("diff_json", sa.Text(), nullable=False),
        sa.Column("change_summary", sa.String(length=300), nullable=False),
        sa.Column("migration_plan_ref", sa.String(length=80), nullable=True),
        sa.Column(
            "proposed_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "reviewed_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("review_note", sa.String(length=300), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "source_namespace",
            "dataset_id",
            "evolution_version",
            name="uq_lakehouse_sev_ns_ds_ver",
        ),
        sa.CheckConstraint("evolution_version >= 1", name="ck_lakehouse_sev_ver_pos"),
        sa.CheckConstraint(
            "compatibility_mode IN ('BACKWARD_COMPATIBLE', 'FULL_COMPATIBLE', 'STRICT_NO_BREAKING')",
            name="ck_lakehouse_sev_compat_mode",
        ),
        sa.CheckConstraint(
            "compatibility_result IN ('UNCHANGED', 'ADDITIVE_COMPATIBLE', 'BREAKING_INCOMPATIBLE')",
            name="ck_lakehouse_sev_compat_res",
        ),
        sa.CheckConstraint(
            "status IN ('PROPOSED', 'APPROVED', 'REJECTED', 'SUPERSEDED')",
            name="ck_lakehouse_sev_status",
        ),
    )
    op.create_index(
        "uq_lakehouse_sev_single_approved",
        "lakehouse_schema_evolutions",
        ["source_namespace", "dataset_id"],
        unique=True,
        postgresql_where=sa.text("status = 'APPROVED'"),
    )
    op.create_index(
        "ix_lakehouse_sev_ns_ds",
        "lakehouse_schema_evolutions",
        ["source_namespace", "dataset_id", "created_at"],
    )

    op.create_table(
        "lakehouse_compaction_runs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("source_snapshot_id", sa.String(length=64), nullable=False),
        sa.Column("source_gold_run_id", sa.String(length=80), nullable=False),
        sa.Column("partition_granularity", sa.String(length=20), nullable=False),
        sa.Column("compression_codec", sa.String(length=16), nullable=False),
        sa.Column("dry_run", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("files_before", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("files_after", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("bytes_before", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("bytes_after", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("partitions_written", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("rows_verified", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("revenue_verified", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("output_relpath", sa.String(length=255), nullable=True),
        sa.Column("manifest_sha256", sa.String(length=64), nullable=True),
        sa.Column("summary_json", sa.Text(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("reason", sa.String(length=300), nullable=False),
        sa.Column(
            "actor_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "partition_granularity IN ('YEAR_MONTH', 'DATE')",
            name="ck_lakehouse_cmp_granularity",
        ),
        sa.CheckConstraint(
            "compression_codec IN ('ZSTD', 'SNAPPY')",
            name="ck_lakehouse_cmp_codec",
        ),
        sa.CheckConstraint(
            "status IN ('DRY_RUN_PLANNED', 'SUCCEEDED', 'FAILED')",
            name="ck_lakehouse_cmp_status",
        ),
        sa.CheckConstraint("files_before >= 0 AND files_after >= 0", name="ck_lakehouse_cmp_files_nn"),
        sa.CheckConstraint("bytes_before >= 0 AND bytes_after >= 0", name="ck_lakehouse_cmp_bytes_nn"),
        sa.CheckConstraint("partitions_written >= 0", name="ck_lakehouse_cmp_parts_nn"),
    )
    op.create_index(
        "ix_lakehouse_cmp_ns_created",
        "lakehouse_compaction_runs",
        ["source_namespace", "created_at"],
    )

    op.create_table(
        "lakehouse_migration_runs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("target_code", sa.String(length=40), nullable=False),
        sa.Column("operation_type", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=36), nullable=False),
        sa.Column("dry_run", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("baseline_snapshot_id", sa.String(length=64), nullable=True),
        sa.Column("target_snapshot_id", sa.String(length=64), nullable=True),
        sa.Column("backfill_start_date", sa.Date(), nullable=True),
        sa.Column("backfill_end_date", sa.Date(), nullable=True),
        sa.Column("parity_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "duckdb_local_compatible",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("staging_output_relpath", sa.String(length=255), nullable=True),
        sa.Column("checksum_sha256", sa.String(length=64), nullable=True),
        sa.Column("summary_json", sa.Text(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("reason", sa.String(length=300), nullable=False),
        sa.Column("rolled_back_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "rolled_back_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "actor_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "target_code IN ('LOCAL_DUCKDB_PARQUET', 'ISOLATED_ICEBERG_REST_S3')",
            name="ck_lakehouse_mig_target_code",
        ),
        sa.CheckConstraint(
            "operation_type IN ('DUAL_WRITE_SHADOW_VERIFY', 'BACKFILL_REBUILD_STAGING', "
            "'ICEBERG_TARGET_PREFLIGHT', 'ROLLBACK_TO_LOCAL')",
            name="ck_lakehouse_mig_op_type",
        ),
        sa.CheckConstraint(
            "status IN ('SUCCEEDED', 'BLOCKED_INFRA_NOT_PROVISIONED', 'FAILED', 'ROLLED_BACK')",
            name="ck_lakehouse_mig_status",
        ),
        sa.CheckConstraint(
            "duckdb_local_compatible IS TRUE OR operation_type != 'ROLLBACK_TO_LOCAL'",
            name="ck_lakehouse_mig_rollback_local_compat",
        ),
        sa.CheckConstraint(
            "NOT (operation_type = 'ICEBERG_TARGET_PREFLIGHT' AND status = 'SUCCEEDED' AND parity_verified IS FALSE)",
            name="ck_lakehouse_mig_preflight_parity",
        ),
    )
    op.create_index(
        "ix_lakehouse_mig_ns_created",
        "lakehouse_migration_runs",
        ["source_namespace", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_lakehouse_mig_ns_created", table_name="lakehouse_migration_runs")
    op.drop_table("lakehouse_migration_runs")

    op.drop_index("ix_lakehouse_cmp_ns_created", table_name="lakehouse_compaction_runs")
    op.drop_table("lakehouse_compaction_runs")

    op.drop_index("ix_lakehouse_sev_ns_ds", table_name="lakehouse_schema_evolutions")
    op.drop_index("uq_lakehouse_sev_single_approved", table_name="lakehouse_schema_evolutions")
    op.drop_table("lakehouse_schema_evolutions")

    op.drop_index("ix_lakehouse_semantics_ns_created", table_name="lakehouse_source_semantics")
    op.drop_index("uq_lakehouse_semantics_single_active", table_name="lakehouse_source_semantics")
    op.drop_table("lakehouse_source_semantics")

    op.drop_index("ix_lakehouse_targets_ns", table_name="lakehouse_storage_targets")
    op.drop_index("uq_lakehouse_targets_single_active", table_name="lakehouse_storage_targets")
    op.drop_table("lakehouse_storage_targets")

    op.execute(
        "DELETE FROM lakehouse_governance_events WHERE event_type NOT IN ("
        "'SNAPSHOT_PROMOTED', 'SNAPSHOT_ROLLED_BACK', 'RETENTION_POLICY_UPDATED', "
        "'RETENTION_CLEANUP_EXECUTED', 'RETENTION_DRY_RUN')"
    )
    op.drop_constraint("ck_lakehouse_gov_events_type", "lakehouse_governance_events", type_="check")
    op.create_check_constraint(
        "ck_lakehouse_gov_events_type",
        "lakehouse_governance_events",
        "event_type IN ('SNAPSHOT_PROMOTED', 'SNAPSHOT_ROLLED_BACK', "
        "'RETENTION_POLICY_UPDATED', 'RETENTION_CLEANUP_EXECUTED', 'RETENTION_DRY_RUN')",
    )
