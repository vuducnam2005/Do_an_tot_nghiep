"""Normalized 3NF ORM models for centralized append-only audit, privacy policies, access reviews, threat reviews, and backups (AUDIT-67)."""

from __future__ import annotations

from datetime import datetime, timezone

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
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


class CentralAuditEvent(Base):
    """Append-only, hash-chained central security and business audit record (immutable via DB trigger)."""

    __tablename__ = "central_audit_events"
    __table_args__ = (
        UniqueConstraint("source_namespace", "sequence_no", name="uq_central_audit_ns_seq"),
        CheckConstraint(
            "event_domain IN ('AUTH', 'ACCESS_CONTROL', 'APPROVAL', 'DATA_PRIVACY', "
            "'DATA_PIPELINE', 'BACKUP_RECOVERY', 'OPERATIONS', 'AI_GOVERNANCE')",
            name="ck_central_audit_domain",
        ),
        CheckConstraint(
            "severity IN ('INFO', 'WARNING', 'HIGH', 'CRITICAL')",
            name="ck_central_audit_severity",
        ),
        CheckConstraint(
            "outcome IN ('SUCCEEDED', 'DENIED', 'FAILED')",
            name="ck_central_audit_outcome",
        ),
        Index("ix_central_audit_ns_created", "source_namespace", "created_at"),
        Index("ix_central_audit_ns_loc", "source_namespace", "location_id"),
        Index("ix_central_audit_domain_sev", "event_domain", "severity"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    sequence_no: Mapped[int] = mapped_column(BigInteger, nullable=False)
    prev_entry_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    entry_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    event_domain: Mapped[str] = mapped_column(String(32), nullable=False)
    event_action: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="INFO")
    actor_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_username_redacted: Mapped[str] = mapped_column(String(80), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False, default="system")
    location_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="SET NULL"),
        nullable=True,
    )
    target_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_id: Mapped[str | None] = mapped_column(String(96), nullable=True)
    outcome: Mapped[str] = mapped_column(String(16), nullable=False, default="SUCCEEDED")
    ip_masked: Mapped[str | None] = mapped_column(String(64), nullable=True)
    summary_vi: Mapped[str] = mapped_column(String(400), nullable=False)
    details_redacted_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    redaction_applied: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=sa.text("true")
    )
    retention_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )


class PrivacyAccessReviewPolicy(Base):
    """Per-namespace privacy redaction, audit retention, export ceiling, and backup encryption policy."""

    __tablename__ = "privacy_access_review_policies"
    __table_args__ = (
        UniqueConstraint("source_namespace", name="uq_priv_audit_policies_ns"),
        CheckConstraint(
            "audit_retention_days >= 90 AND audit_retention_days <= 3650",
            name="ck_priv_audit_ret_days",
        ),
        CheckConstraint(
            "export_max_rows_scoped >= 100 AND export_max_rows_scoped <= 100000",
            name="ck_priv_export_rows",
        ),
        CheckConstraint(
            "backup_retention_count >= 1 AND backup_retention_count <= 90",
            name="ck_priv_backup_ret",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    audit_retention_days: Mapped[int] = mapped_column(
        Integer, nullable=False, default=365, server_default=sa.text("365")
    )
    mask_ip_addresses: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=sa.text("true")
    )
    mask_pii_in_exports: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=sa.text("true")
    )
    export_max_rows_scoped: Mapped[int] = mapped_column(
        Integer, nullable=False, default=10000, server_default=sa.text("10000")
    )
    export_require_scope_check: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=sa.text("true")
    )
    auth_backup_encryption_required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=sa.text("true")
    )
    backup_retention_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=7, server_default=sa.text("7")
    )
    last_access_review_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_threat_review_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class AccessReviewAttestation(Base):
    """Formal access control review and privilege approval workflow record (F2-10)."""

    __tablename__ = "access_review_attestations"
    __table_args__ = (
        CheckConstraint(
            "review_type IN ('ROLE_PERMISSION_REVIEW', 'LOCATION_SCOPE_AUDIT', "
            "'PII_ACCESS_AUDIT', 'PRIVILEGE_CHANGE_APPROVAL')",
            name="ck_access_review_type",
        ),
        CheckConstraint(
            "status IN ('PENDING_REVIEW', 'APPROVED', 'REJECTED', 'REVOKED')",
            name="ck_access_review_status",
        ),
        Index("ix_access_review_ns_status", "source_namespace", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    review_type: Mapped[str] = mapped_column(String(36), nullable=False)
    subject_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    requested_role: Mapped[str | None] = mapped_column(String(32), nullable=True)
    requested_location_mode: Mapped[str | None] = mapped_column(String(24), nullable=True)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="PENDING_REVIEW", server_default=sa.text("'PENDING_REVIEW'")
    )
    findings_summary_vi: Mapped[str] = mapped_column(String(400), nullable=False)
    findings_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    reviewed_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    review_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SecurityThreatReview(Base):
    """Per-module threat model, control coverage, and P0 security gap tracking (AUDIT-67)."""

    __tablename__ = "security_threat_reviews"
    __table_args__ = (
        UniqueConstraint("source_namespace", "module_code", name="uq_sec_threat_ns_module"),
        CheckConstraint(
            "threat_category IN ('BROKEN_ACCESS_CONTROL', 'SECRET_EXPOSURE', 'DATA_TAMPERING', "
            "'INJECTION', 'BACKUP_TAMPERING', 'PII_LEAK')",
            name="ck_sec_threat_category",
        ),
        CheckConstraint(
            "severity IN ('P0', 'P1', 'P2')",
            name="ck_sec_threat_severity",
        ),
        CheckConstraint(
            "control_status IN ('MITIGATED', 'MITIGATED_WITH_LIMITS', 'OPEN_GAP')",
            name="ck_sec_threat_control_status",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    module_code: Mapped[str] = mapped_column(String(48), nullable=False)
    module_label_vi: Mapped[str] = mapped_column(String(120), nullable=False)
    threat_category: Mapped[str] = mapped_column(String(36), nullable=False)
    severity: Mapped[str] = mapped_column(String(8), nullable=False)
    control_status: Mapped[str] = mapped_column(String(28), nullable=False)
    mitigation_summary_vi: Mapped[str] = mapped_column(String(500), nullable=False)
    evidence_ref: Mapped[str] = mapped_column(String(200), nullable=False)
    last_verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )
    verified_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class BackupRecoveryManifest(Base):
    """Consistent DB + Gold + Active Model backup bundle metadata and isolated restore drill proof."""

    __tablename__ = "backup_recovery_manifests"
    __table_args__ = (
        UniqueConstraint("source_namespace", "bundle_code", name="uq_backup_ns_bundle"),
        CheckConstraint(
            "bundle_scope IN ('FULL_SYSTEM_CONSISTENT', 'ANALYTICAL_GOLD_MODELS', 'OPERATIONAL_NO_AUTH')",
            name="ck_backup_scope",
        ),
        CheckConstraint(
            "status IN ('CREATED', 'VERIFIED', 'RESTORE_TEST_PASSED', 'RESTORE_TEST_FAILED', 'INVALID_CHECKSUM')",
            name="ck_backup_status",
        ),
        CheckConstraint(
            "restore_verification_status IN ('NOT_TESTED', 'PASSED', 'FAILED')",
            name="ck_backup_restore_status",
        ),
        CheckConstraint(
            "(NOT auth_partition_included) OR auth_partition_encrypted",
            name="ck_backup_auth_must_be_encrypted",
        ),
        Index("ix_backup_ns_created", "source_namespace", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    bundle_code: Mapped[str] = mapped_column(String(64), nullable=False)
    bundle_scope: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(28), nullable=False)
    bundle_relpath: Mapped[str] = mapped_column(String(240), nullable=False)
    manifest_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    db_dump_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    auth_partition_included: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=sa.text("true")
    )
    auth_partition_encrypted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=sa.text("true")
    )
    auth_partition_policy_note: Mapped[str] = mapped_column(String(240), nullable=False)
    gold_snapshot_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    gold_manifest_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    active_model_run_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    active_model_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    db_tables_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    db_total_rows: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    artifact_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    restore_tested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    restore_verification_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="NOT_TESTED", server_default=sa.text("'NOT_TESTED'")
    )
    restore_report_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )
