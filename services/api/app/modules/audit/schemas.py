"""Strict Pydantic schemas for centralized audit, privacy/access reviews, threat matrix, and backup/restore (AUDIT-67)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

AuditEventDomain = Literal[
    "AUTH",
    "ACCESS_CONTROL",
    "APPROVAL",
    "DATA_PRIVACY",
    "DATA_PIPELINE",
    "BACKUP_RECOVERY",
    "OPERATIONS",
    "AI_GOVERNANCE",
]
AuditSeverity = Literal["INFO", "WARNING", "HIGH", "CRITICAL"]
AuditOutcome = Literal["SUCCEEDED", "DENIED", "FAILED"]
AccessReviewType = Literal[
    "ROLE_PERMISSION_REVIEW",
    "LOCATION_SCOPE_AUDIT",
    "PII_ACCESS_AUDIT",
    "PRIVILEGE_CHANGE_APPROVAL",
]
AccessReviewStatus = Literal["PENDING_REVIEW", "APPROVED", "REJECTED", "REVOKED"]
AccessReviewDecision = Literal["APPROVED", "REJECTED", "REVOKED"]
ThreatControlStatus = Literal["MITIGATED", "MITIGATED_WITH_LIMITS", "OPEN_GAP"]
BackupBundleScope = Literal[
    "FULL_SYSTEM_CONSISTENT",
    "ANALYTICAL_GOLD_MODELS",
    "OPERATIONAL_NO_AUTH",
]
BackupManifestStatus = Literal[
    "CREATED",
    "VERIFIED",
    "RESTORE_TEST_PASSED",
    "RESTORE_TEST_FAILED",
    "INVALID_CHECKSUM",
]
RestoreVerificationStatus = Literal["NOT_TESTED", "PASSED", "FAILED"]


class CentralAuditEventItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    audit_id: str
    sequence_no: int
    prev_entry_hash: str
    entry_hash: str
    event_domain: AuditEventDomain
    event_action: str
    severity: AuditSeverity
    actor_username_redacted: str
    actor_role: str
    location_id: str | None = None
    location_name: str | None = None
    target_type: str
    target_id: str | None = None
    outcome: AuditOutcome
    ip_masked: str | None = None
    summary_vi: str
    details_redacted_json: str
    redaction_applied: bool
    retention_until: datetime
    created_at: datetime


class CentralAuditEventsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    applied_location_scope: Literal["ALL_LOCATIONS", "SCOPED"]
    chain_verified: bool
    total_count: int
    events: list[CentralAuditEventItem] = Field(default_factory=list)


class ChainVerificationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    chain_verified: bool
    checked_events_count: int
    first_broken_audit_id: str | None = None
    verified_at: datetime
    message_vi: str


class PrivacyAccessReviewPolicyPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: str
    source_namespace: str
    audit_retention_days: int
    mask_ip_addresses: bool
    mask_pii_in_exports: bool
    export_max_rows_scoped: int
    export_require_scope_check: bool
    auth_backup_encryption_required: bool
    backup_retention_count: int
    last_access_review_at: datetime | None = None
    last_threat_review_at: datetime | None = None
    updated_at: datetime


class UpdatePrivacyPolicyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    audit_retention_days: int | None = Field(default=None, ge=90, le=3650)
    mask_ip_addresses: bool | None = None
    mask_pii_in_exports: bool | None = None
    export_max_rows_scoped: int | None = Field(default=None, ge=100, le=100000)
    export_require_scope_check: bool | None = None
    backup_retention_count: int | None = Field(default=None, ge=1, le=90)


class AccessReviewAttestationItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_id: str
    review_type: AccessReviewType
    subject_user_id: int | None = None
    subject_username: str | None = None
    requested_role: str | None = None
    requested_location_mode: str | None = None
    status: AccessReviewStatus
    findings_summary_vi: str
    findings: dict[str, object] = Field(default_factory=dict)
    reviewed_by_username: str | None = None
    review_note: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None


class RunAccessReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_type: AccessReviewType = "ROLE_PERMISSION_REVIEW"


class DecideAccessReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: AccessReviewDecision
    review_note: str | None = Field(default=None, max_length=300)

    @field_validator("review_note")
    @classmethod
    def _clean_note(cls, v: str | None) -> str | None:
        if v is None:
            return None
        c = v.strip()
        return c or None


class SecurityThreatReviewItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_id: str
    module_code: str
    module_label_vi: str
    threat_category: str
    severity: Literal["P0", "P1", "P2"]
    control_status: ThreatControlStatus
    mitigation_summary_vi: str
    evidence_ref: str
    last_verified_at: datetime
    verified_by_username: str | None = None


class VerifyThreatReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    control_status: ThreatControlStatus | None = None
    mitigation_summary_vi: str | None = Field(default=None, min_length=10, max_length=500)


class BackupRecoveryManifestItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    backup_id: str
    bundle_code: str
    bundle_scope: BackupBundleScope
    status: BackupManifestStatus
    bundle_relpath: str
    manifest_sha256: str
    db_dump_sha256: str
    auth_partition_included: bool
    auth_partition_encrypted: bool
    auth_partition_policy_note: str
    gold_snapshot_id: str | None = None
    gold_manifest_sha256: str | None = None
    active_model_run_id: str | None = None
    active_model_sha256: str | None = None
    db_tables_count: int
    db_total_rows: int
    artifact_bytes: int
    restore_tested_at: datetime | None = None
    restore_verification_status: RestoreVerificationStatus
    restore_report: dict[str, object] = Field(default_factory=dict)
    created_by_username: str | None = None
    created_at: datetime


class CreateBackupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bundle_scope: BackupBundleScope = "FULL_SYSTEM_CONSISTENT"
    include_auth_partition: bool = True


class AuditOverviewSummaryResponse(BaseModel):
    """Compact privacy-safe audit & recovery status summary for dashboard authorized admins/managers."""

    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    applied_location_scope: Literal["ALL_LOCATIONS", "SCOPED"]
    can_manage_audit: bool
    can_manage_backups: bool
    chain_verified: bool
    events_last_24h: int
    denied_or_failed_24h: int
    pending_access_reviews: int
    open_p0_gaps: int
    latest_backup_status: BackupManifestStatus | None = None
    latest_restore_status: RestoreVerificationStatus | None = None
    latest_restore_tested_at: datetime | None = None
    latest_events: list[CentralAuditEventItem] = Field(default_factory=list)


class AuditWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    applied_location_scope: Literal["ALL_LOCATIONS", "SCOPED"]
    can_manage_audit: bool
    can_manage_backups: bool
    append_only_enforced: bool = True
    chain_verified: bool
    total_events_count: int
    events: list[CentralAuditEventItem] = Field(default_factory=list)
    policy: PrivacyAccessReviewPolicyPublic
    access_reviews: list[AccessReviewAttestationItem] = Field(default_factory=list)
    threat_reviews: list[SecurityThreatReviewItem] = Field(default_factory=list)
    backups: list[BackupRecoveryManifestItem] = Field(default_factory=list)
