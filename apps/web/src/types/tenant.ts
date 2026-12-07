export type TenantTier = "STANDARD_LOCAL" | "FREE" | "PRO" | "ENTERPRISE";
export type TenantStatus = "ACTIVE" | "ONBOARDING" | "SUSPENDED" | "ARCHIVED";
export type TenantIsolationMode =
  | "SHARED_SCHEMA_TENANT_SCOPED"
  | "DEDICATED_NAMESPACE_BOUND";
export type WorkspaceType = "PRODUCTION" | "SANDBOX" | "REGIONAL_UNIT";
export type WorkspaceStatus = "ACTIVE" | "ARCHIVED";
export type TenantRole =
  | "TENANT_OWNER"
  | "TENANT_ADMIN"
  | "MEMBER"
  | "CROSS_ORG_AUDITOR";

export interface TenantPublic {
  tenant_id: string;
  tenant_code: string;
  tenant_name: string;
  tier: TenantTier;
  status: TenantStatus;
  isolation_mode: TenantIsolationMode;
  retention_days: number;
  primary_domain: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface TenantWorkspacePublic {
  workspace_id: string;
  tenant_id: string;
  workspace_code: string;
  workspace_name: string;
  workspace_type: WorkspaceType;
  bound_source_namespace: string;
  status: WorkspaceStatus;
  is_default: boolean;
  created_at: string;
}

export interface TenantQuotaPublic {
  max_workspaces: number;
  max_users: number;
  max_locations: number;
  max_data_sources: number;
  max_knowledge_docs: number;
  max_ai_requests_per_day: number;
  max_jobs_per_day: number;
  enforce_quotas: boolean;
}

export interface TenantUsageSummary {
  workspaces_count: number;
  users_count: number;
  locations_count: number;
  data_sources_count: number;
  knowledge_docs_count: number;
  ai_requests_today: number;
  jobs_today: number;
}

export interface AccessibleTenantSummary {
  tenant_id: string;
  tenant_code: string;
  tenant_name: string;
  tier: TenantTier;
  status: TenantStatus;
  tenant_role: TenantRole;
  can_export_portability: boolean;
  can_cross_org_aggregate: boolean;
}

export interface TenantContextResponse {
  active_tenant: TenantPublic;
  active_workspace: TenantWorkspacePublic;
  membership_role: TenantRole;
  context_epoch: number;
  can_manage_tenant: boolean;
  can_export_portability: boolean;
  cross_org_aggregation_allowed: boolean;
  isolation_note_vi: string;
  accessible_tenants: AccessibleTenantSummary[];
  workspaces_in_active_tenant: TenantWorkspacePublic[];
  quota: TenantQuotaPublic;
  usage: TenantUsageSummary;
}

export interface TenantMembershipItem {
  membership_id: string;
  tenant_id: string;
  user_id: number;
  username: string;
  display_name: string;
  global_role: string;
  tenant_role: TenantRole;
  default_workspace_id: string | null;
  can_export_portability: boolean;
  can_cross_org_aggregate: boolean;
  is_active: boolean;
  updated_at: string;
}

export interface TenantPortabilityBundleItem {
  bundle_id: string;
  tenant_id: string;
  bundle_type: "TENANT_PORTABILITY_EXPORT" | "RETENTION_ARCHIVE";
  status: "COMPLETED" | "FAILED";
  manifest_sha256: string;
  records_count: number;
  retention_days_applied: number;
  redacted_secrets_excluded: boolean;
  created_at: string;
}

export interface TenantRetentionRunResponse {
  tenant_id: string;
  retention_days: number;
  dry_run: boolean;
  expired_portability_bundles_count: number;
  expired_knowledge_notes_count: number;
  immutable_audit_events_preserved: number;
  message_vi: string;
}

export interface TenantLifecycleEventItem {
  event_id: string;
  tenant_id: string;
  action_type: string;
  summary_vi: string;
  created_at: string;
}

export interface TenantAdminWorkspaceResponse {
  context: TenantContextResponse;
  memberships: TenantMembershipItem[];
  resource_bindings_count_by_type: Record<string, number>;
  portability_bundles: TenantPortabilityBundleItem[];
  lifecycle_events: TenantLifecycleEventItem[];
}

export interface CrossOrgAggregationItem {
  tenant_id: string;
  tenant_code: string;
  tenant_name: string;
  status: TenantStatus;
  workspaces_count: number;
  locations_count: number;
  active_members_count: number;
  sources_count: number;
  docs_count: number;
  jobs_today: number;
}

export interface CrossOrgAggregationResponse {
  scope_note_vi: string;
  permitted_tenants_count: number;
  total_workspaces: number;
  total_locations: number;
  total_active_members: number;
  items: CrossOrgAggregationItem[];
}

export interface CreateTenantPayload {
  tenant_code: string;
  tenant_name: string;
  tier?: TenantTier;
  retention_days?: number;
  primary_domain?: string | null;
  initial_workspace_name?: string;
  initial_source_namespace?: string;
  notes?: string | null;
}

export interface UpdateTenantPayload {
  tenant_name?: string;
  tier?: TenantTier;
  status?: TenantStatus;
  retention_days?: number;
  primary_domain?: string | null;
  notes?: string | null;
}

export interface CreateWorkspacePayload {
  workspace_code: string;
  workspace_name: string;
  workspace_type?: WorkspaceType;
  bound_source_namespace?: string;
}

export interface UpsertTenantMembershipPayload {
  user_id: number;
  tenant_role: TenantRole;
  default_workspace_id?: string | null;
  can_export_portability: boolean;
  can_cross_org_aggregate: boolean;
  is_active: boolean;
}

export interface UpdateTenantQuotaPayload {
  max_workspaces: number;
  max_users: number;
  max_locations: number;
  max_data_sources: number;
  max_knowledge_docs: number;
  max_ai_requests_per_day: number;
  max_jobs_per_day: number;
  enforce_quotas: boolean;
}
