"""Create central_audit_events, privacy_access_review_policies, access_review_attestations,
security_threat_reviews, and backup_recovery_manifests tables + append-only DB trigger (AUDIT-67).

Revision ID: 20261127_0037
Revises: 20261126_0036
Create Date: 2026-11-27
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261127_0037"
down_revision = "20261126_0036"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "central_audit_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("sequence_no", sa.BigInteger(), nullable=False),
        sa.Column("prev_entry_hash", sa.String(length=64), nullable=False),
        sa.Column("entry_hash", sa.String(length=64), nullable=False),
        sa.Column("event_domain", sa.String(length=32), nullable=False),
        sa.Column("event_action", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False, server_default=sa.text("'INFO'")),
        sa.Column(
            "actor_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("actor_username_redacted", sa.String(length=80), nullable=False),
        sa.Column("actor_role", sa.String(length=32), nullable=False, server_default=sa.text("'system'")),
        sa.Column(
            "location_id",
            sa.BigInteger(),
            sa.ForeignKey("org_locations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("target_type", sa.String(length=64), nullable=False),
        sa.Column("target_id", sa.String(length=96), nullable=True),
        sa.Column("outcome", sa.String(length=16), nullable=False, server_default=sa.text("'SUCCEEDED'")),
        sa.Column("ip_masked", sa.String(length=64), nullable=True),
        sa.Column("summary_vi", sa.String(length=400), nullable=False),
        sa.Column("details_redacted_json", sa.Text(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("redaction_applied", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("retention_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("public_id", name="uq_central_audit_events_public_id"),
        sa.UniqueConstraint("source_namespace", "sequence_no", name="uq_central_audit_ns_seq"),
        sa.CheckConstraint(
            "event_domain IN ('AUTH', 'ACCESS_CONTROL', 'APPROVAL', 'DATA_PRIVACY', "
            "'DATA_PIPELINE', 'BACKUP_RECOVERY', 'OPERATIONS', 'AI_GOVERNANCE')",
            name="ck_central_audit_domain",
        ),
        sa.CheckConstraint(
            "severity IN ('INFO', 'WARNING', 'HIGH', 'CRITICAL')",
            name="ck_central_audit_severity",
        ),
        sa.CheckConstraint(
            "outcome IN ('SUCCEEDED', 'DENIED', 'FAILED')",
            name="ck_central_audit_outcome",
        ),
    )
    op.create_index(
        "ix_central_audit_ns_created",
        "central_audit_events",
        ["source_namespace", "created_at"],
    )
    op.create_index(
        "ix_central_audit_ns_loc",
        "central_audit_events",
        ["source_namespace", "location_id"],
    )
    op.create_index(
        "ix_central_audit_domain_sev",
        "central_audit_events",
        ["event_domain", "severity"],
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION prevent_central_audit_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'CENTRAL_AUDIT_APPEND_ONLY_IMMUTABLE: central_audit_events records cannot be modified or deleted';
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_central_audit_events_immutable
        BEFORE UPDATE OR DELETE ON central_audit_events
        FOR EACH ROW
        EXECUTE FUNCTION prevent_central_audit_mutation();
        """
    )

    op.create_table(
        "privacy_access_review_policies",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("audit_retention_days", sa.Integer(), nullable=False, server_default=sa.text("365")),
        sa.Column("mask_ip_addresses", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("mask_pii_in_exports", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("export_max_rows_scoped", sa.Integer(), nullable=False, server_default=sa.text("10000")),
        sa.Column("export_require_scope_check", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("auth_backup_encryption_required", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("backup_retention_count", sa.Integer(), nullable=False, server_default=sa.text("7")),
        sa.Column("last_access_review_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_threat_review_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("public_id", name="uq_priv_audit_policies_public_id"),
        sa.UniqueConstraint("source_namespace", name="uq_priv_audit_policies_ns"),
        sa.CheckConstraint(
            "audit_retention_days >= 90 AND audit_retention_days <= 3650",
            name="ck_priv_audit_ret_days",
        ),
        sa.CheckConstraint(
            "export_max_rows_scoped >= 100 AND export_max_rows_scoped <= 100000",
            name="ck_priv_export_rows",
        ),
        sa.CheckConstraint(
            "backup_retention_count >= 1 AND backup_retention_count <= 90",
            name="ck_priv_backup_ret",
        ),
    )

    op.create_table(
        "access_review_attestations",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("review_type", sa.String(length=36), nullable=False),
        sa.Column(
            "subject_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("requested_role", sa.String(length=32), nullable=True),
        sa.Column("requested_location_mode", sa.String(length=24), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default=sa.text("'PENDING_REVIEW'")),
        sa.Column("findings_summary_vi", sa.String(length=400), nullable=False),
        sa.Column("findings_json", sa.Text(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column(
            "reviewed_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("review_note", sa.String(length=300), nullable=True),
        sa.Column(
            "created_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("public_id", name="uq_access_review_public_id"),
        sa.CheckConstraint(
            "review_type IN ('ROLE_PERMISSION_REVIEW', 'LOCATION_SCOPE_AUDIT', "
            "'PII_ACCESS_AUDIT', 'PRIVILEGE_CHANGE_APPROVAL')",
            name="ck_access_review_type",
        ),
        sa.CheckConstraint(
            "status IN ('PENDING_REVIEW', 'APPROVED', 'REJECTED', 'REVOKED')",
            name="ck_access_review_status",
        ),
    )
    op.create_index(
        "ix_access_review_ns_status",
        "access_review_attestations",
        ["source_namespace", "status"],
    )

    op.create_table(
        "security_threat_reviews",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("module_code", sa.String(length=48), nullable=False),
        sa.Column("module_label_vi", sa.String(length=120), nullable=False),
        sa.Column("threat_category", sa.String(length=36), nullable=False),
        sa.Column("severity", sa.String(length=8), nullable=False),
        sa.Column("control_status", sa.String(length=28), nullable=False),
        sa.Column("mitigation_summary_vi", sa.String(length=500), nullable=False),
        sa.Column("evidence_ref", sa.String(length=200), nullable=False),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column(
            "verified_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("public_id", name="uq_sec_threat_public_id"),
        sa.UniqueConstraint("source_namespace", "module_code", name="uq_sec_threat_ns_module"),
        sa.CheckConstraint(
            "threat_category IN ('BROKEN_ACCESS_CONTROL', 'SECRET_EXPOSURE', 'DATA_TAMPERING', "
            "'INJECTION', 'BACKUP_TAMPERING', 'PII_LEAK')",
            name="ck_sec_threat_category",
        ),
        sa.CheckConstraint(
            "severity IN ('P0', 'P1', 'P2')",
            name="ck_sec_threat_severity",
        ),
        sa.CheckConstraint(
            "control_status IN ('MITIGATED', 'MITIGATED_WITH_LIMITS', 'OPEN_GAP')",
            name="ck_sec_threat_control_status",
        ),
    )

    op.create_table(
        "backup_recovery_manifests",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("bundle_code", sa.String(length=64), nullable=False),
        sa.Column("bundle_scope", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=28), nullable=False),
        sa.Column("bundle_relpath", sa.String(length=240), nullable=False),
        sa.Column("manifest_sha256", sa.String(length=64), nullable=False),
        sa.Column("db_dump_sha256", sa.String(length=64), nullable=False),
        sa.Column("auth_partition_included", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("auth_partition_encrypted", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("auth_partition_policy_note", sa.String(length=240), nullable=False),
        sa.Column("gold_snapshot_id", sa.String(length=80), nullable=True),
        sa.Column("gold_manifest_sha256", sa.String(length=64), nullable=True),
        sa.Column("active_model_run_id", sa.String(length=80), nullable=True),
        sa.Column("active_model_sha256", sa.String(length=64), nullable=True),
        sa.Column("db_tables_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("db_total_rows", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("artifact_bytes", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("restore_tested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "restore_verification_status",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'NOT_TESTED'"),
        ),
        sa.Column("restore_report_json", sa.Text(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column(
            "created_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("public_id", name="uq_backup_manifest_public_id"),
        sa.UniqueConstraint("source_namespace", "bundle_code", name="uq_backup_ns_bundle"),
        sa.CheckConstraint(
            "bundle_scope IN ('FULL_SYSTEM_CONSISTENT', 'ANALYTICAL_GOLD_MODELS', 'OPERATIONAL_NO_AUTH')",
            name="ck_backup_scope",
        ),
        sa.CheckConstraint(
            "status IN ('CREATED', 'VERIFIED', 'RESTORE_TEST_PASSED', 'RESTORE_TEST_FAILED', 'INVALID_CHECKSUM')",
            name="ck_backup_status",
        ),
        sa.CheckConstraint(
            "restore_verification_status IN ('NOT_TESTED', 'PASSED', 'FAILED')",
            name="ck_backup_restore_status",
        ),
        sa.CheckConstraint(
            "(NOT auth_partition_included) OR auth_partition_encrypted",
            name="ck_backup_auth_must_be_encrypted",
        ),
    )
    op.create_index(
        "ix_backup_ns_created",
        "backup_recovery_manifests",
        ["source_namespace", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_backup_ns_created", table_name="backup_recovery_manifests")
    op.drop_table("backup_recovery_manifests")
    op.drop_table("security_threat_reviews")
    op.drop_index("ix_access_review_ns_status", table_name="access_review_attestations")
    op.drop_table("access_review_attestations")
    op.drop_table("privacy_access_review_policies")
    op.execute("DROP TRIGGER IF EXISTS trg_central_audit_events_immutable ON central_audit_events")
    op.execute("DROP FUNCTION IF EXISTS prevent_central_audit_mutation()")
    op.drop_index("ix_central_audit_domain_sev", table_name="central_audit_events")
    op.drop_index("ix_central_audit_ns_loc", table_name="central_audit_events")
    op.drop_index("ix_central_audit_ns_created", table_name="central_audit_events")
    op.drop_table("central_audit_events")
