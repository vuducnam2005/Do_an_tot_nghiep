export type AuditEventDomain =
  | "AUTH"
  | "ACCESS_CONTROL"
  | "APPROVAL"
  | "DATA_PRIVACY"
  | "DATA_PIPELINE"
  | "BACKUP_RECOVERY"
  | "OPERATIONS"
  | "AI_GOVERNANCE";

export type AuditSeverity = "INFO" | "WARNING" | "HIGH" | "CRITICAL";
export type AuditOutcome = "SUCCEEDED" | "DENIED" | "FAILED";
export type AccessReviewType =
  | "ROLE_PERMISSION_REVIEW"
  | "LOCATION_SCOPE_AUDIT"
  | "PII_ACCESS_AUDIT"
  | "PRIVILEGE_CHANGE_APPROVAL";
export type AccessReviewStatus = "PENDING_REVIEW" | "APPROVED" | "REJECTED" | "REVOKED";
export type AccessReviewDecision = "APPROVED" | "REJECTED" | "REVOKED";
export type ThreatControlStatus = "MITIGATED" | "MITIGATED_WITH_LIMITS" | "OPEN_GAP";
export type BackupBundleScope =
  | "FULL_SYSTEM_CONSISTENT"
  | "ANALYTICAL_GOLD_MODELS"
  | "OPERATIONAL_NO_AUTH";
export type BackupManifestStatus =
  | "CREATED"
  | "VERIFIED"
  | "RESTORE_TEST_PASSED"
  | "RESTORE_TEST_FAILED"
  | "INVALID_CHECKSUM";
export type RestoreVerificationStatus = "NOT_TESTED" | "PASSED" | "FAILED";

export interface CentralAuditEventItem {
  audit_id: string;
  sequence_no: number;
  prev_entry_hash: string;
  entry_hash: string;
  event_domain: AuditEventDomain;
  event_action: string;
  severity: AuditSeverity;
  actor_username_redacted: string;
  actor_role: string;
  location_id: string | null;
  location_name: string | null;
  target_type: string;
  target_id: string | null;
  outcome: AuditOutcome;
  ip_masked: string | null;
  summary_vi: string;
  details_redacted_json: string;
  redaction_applied: boolean;
  retention_until: string;
  created_at: string;
}

export interface CentralAuditEventsResponse {
  source_namespace: string;
  applied_location_scope: "ALL_LOCATIONS" | "SCOPED";
  chain_verified: boolean;
  total_count: number;
  events: CentralAuditEventItem[];
}

export interface ChainVerificationResponse {
  source_namespace: string;
  chain_verified: boolean;
  checked_events_count: number;
  first_broken_audit_id: string | null;
  verified_at: string;
  message_vi: string;
}

export interface PrivacyAccessReviewPolicyPublic {
  policy_id: string;
  source_namespace: string;
  audit_retention_days: number;
  mask_ip_addresses: boolean;
  mask_pii_in_exports: boolean;
  export_max_rows_scoped: number;
  export_require_scope_check: boolean;
  auth_backup_encryption_required: boolean;
  backup_retention_count: number;
  last_access_review_at: string | null;
  last_threat_review_at: string | null;
  updated_at: string;
}

export interface UpdatePrivacyPolicyPayload {
  audit_retention_days?: number;
  mask_ip_addresses?: boolean;
  mask_pii_in_exports?: boolean;
  export_max_rows_scoped?: number;
  export_require_scope_check?: boolean;
  backup_retention_count?: number;
}

export interface AccessReviewAttestationItem {
  review_id: string;
  review_type: AccessReviewType;
  subject_user_id: number | null;
  subject_username: string | null;
  requested_role: string | null;
  requested_location_mode: string | null;
  status: AccessReviewStatus;
  findings_summary_vi: string;
  findings: Record<string, unknown>;
  reviewed_by_username: string | null;
  review_note: string | null;
  created_at: string;
  reviewed_at: string | null;
}

export interface SecurityThreatReviewItem {
  review_id: string;
  module_code: string;
  module_label_vi: string;
  threat_category: string;
  severity: "P0" | "P1" | "P2";
  control_status: ThreatControlStatus;
  mitigation_summary_vi: string;
  evidence_ref: string;
  last_verified_at: string;
  verified_by_username: string | null;
}

export interface BackupRecoveryManifestItem {
  backup_id: string;
  bundle_code: string;
  bundle_scope: BackupBundleScope;
  status: BackupManifestStatus;
  bundle_relpath: string;
  manifest_sha256: string;
  db_dump_sha256: string;
  auth_partition_included: boolean;
  auth_partition_encrypted: boolean;
  auth_partition_policy_note: string;
  gold_snapshot_id: string | null;
  gold_manifest_sha256: string | null;
  active_model_run_id: string | null;
  active_model_sha256: string | null;
  db_tables_count: number;
  db_total_rows: number;
  artifact_bytes: number;
  restore_tested_at: string | null;
  restore_verification_status: RestoreVerificationStatus;
  restore_report: Record<string, unknown>;
  created_by_username: string | null;
  created_at: string;
}

export interface AuditOverviewSummaryResponse {
  source_namespace: string;
  applied_location_scope: "ALL_LOCATIONS" | "SCOPED";
  can_manage_audit: boolean;
  can_manage_backups: boolean;
  chain_verified: boolean;
  events_last_24h: number;
  denied_or_failed_24h: number;
  pending_access_reviews: number;
  open_p0_gaps: number;
  latest_backup_status: BackupManifestStatus | null;
  latest_restore_status: RestoreVerificationStatus | null;
  latest_restore_tested_at: string | null;
  latest_events: CentralAuditEventItem[];
}

export interface AuditWorkspaceResponse {
  source_namespace: string;
  applied_location_scope: "ALL_LOCATIONS" | "SCOPED";
  can_manage_audit: boolean;
  can_manage_backups: boolean;
  append_only_enforced: boolean;
  chain_verified: boolean;
  total_events_count: number;
  events: CentralAuditEventItem[];
  policy: PrivacyAccessReviewPolicyPublic;
  access_reviews: AccessReviewAttestationItem[];
  threat_reviews: SecurityThreatReviewItem[];
  backups: BackupRecoveryManifestItem[];
}
