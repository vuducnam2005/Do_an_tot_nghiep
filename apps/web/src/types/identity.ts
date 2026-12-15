import type { UserRole } from "@/types/auth";

export type SelfRegistrationMode = "DISABLED_ADMIN_ONLY" | "APPROVAL_REQUIRED";
export type RecoveryMode = "CONTROLLED_ADMIN_HANDOFF" | "SMTP_EMAIL_AND_ADMIN";
export type SafeRegistrableRole = "viewer" | "analyst";
export type OidcProviderKey = "google" | "microsoft";
export type AccessRequestType = "ROLE_ELEVATION" | "LOCATION_SCOPE" | "ABAC_EXCEPTION";
export type AccessRequestStatus = "PENDING" | "APPROVED" | "REJECTED" | "REVOKED";
export type AbacEffect = "ALLOW" | "DENY";
export type AbacDomain =
  | "REPORTS_EXPORT"
  | "SENSITIVE_PII"
  | "ANALYTICS"
  | "FINANCE"
  | "OPS"
  | "ALL";
export type AbacActionScope = "READ" | "WRITE" | "EXPORT" | "ALL";

export interface PublicOidcProviderSummary {
  provider_key: OidcProviderKey;
  display_name: string;
  configured: boolean;
  enabled: boolean;
  live_verified: boolean;
}

export interface PublicAuthOptionsResponse {
  self_registration_mode: SelfRegistrationMode;
  default_registration_role: SafeRegistrableRole;
  recovery_mode: RecoveryMode;
  oidc_providers: PublicOidcProviderSummary[];
}

export interface SelfRegisterPayload {
  username: string;
  display_name: string;
  email?: string | null;
  requested_reason?: string | null;
  password: string;
}

export interface SelfRegisterResponse {
  accepted: true;
  message_vi: string;
}

export interface RecoveryInitiateResponse {
  accepted: true;
  message_vi: string;
}

export interface RecoveryConfirmPayload {
  username: string;
  recovery_token: string;
  new_password: string;
}

export interface RecoveryConfirmResponse {
  success: true;
  revoked_sessions_count: number;
  message_vi: string;
}

export interface AdminRecoveryHandoffResponse {
  recovery_token_id: string;
  username: string;
  one_time_recovery_code: string;
  expires_at: string;
  delivery_channel: string;
}

export interface IdentityUserProfilePublic {
  user_id: number;
  username: string;
  display_name: string;
  avatar_url?: string | null;
  role: UserRole;
  location_access_mode: "ALL_LOCATIONS" | "SCOPED";
  email: string | null;
  phone_masked: string | null;
  department: string | null;
  job_title: string | null;
  preferred_locale: string;
  preferred_timezone: string;
  self_updated_at: string | null;
}

export interface UpdateSelfProfilePayload {
  display_name?: string | null;
  email?: string | null;
  phone_masked?: string | null;
  department?: string | null;
  job_title?: string | null;
  preferred_locale?: "vi-VN" | "en-US" | null;
  preferred_timezone?: string | null;
}

export interface MfaStatusPublic {
  is_enabled: boolean;
  has_pending_enrollment: boolean;
  factor_label: string;
  remaining_recovery_codes: number;
  required_by_org_policy: boolean;
  enrolled_at: string | null;
}

export interface MfaEnrollStartResponse {
  factor_label: string;
  manual_secret_base32: string;
  otpauth_uri: string;
}

export interface MfaEnrollConfirmResponse {
  mfa_enabled: true;
  recovery_codes_once: string[];
  notice_vi: string;
}

export interface MfaDisableResponse {
  mfa_enabled: false;
  message_vi: string;
}

export interface IdentitySessionDeviceItem {
  session_id: string;
  device_label: string;
  user_agent_summary: string | null;
  auth_method: string;
  mfa_verified: boolean;
  client_ip: string | null;
  created_at: string;
  last_seen_at: string;
  expires_at: string;
  is_current: boolean;
}

export interface IdentitySsoLinkPublic {
  link_id: string;
  provider_key: OidcProviderKey;
  display_name: string;
  external_email: string | null;
  last_login_at: string | null;
  created_at: string;
}

export interface IdentityOidcProviderPublic {
  provider_key: OidcProviderKey;
  display_name: string;
  is_enabled: boolean;
  configured: boolean;
  client_id_preview: string | null;
  has_client_secret: boolean;
  issuer_url: string;
  authorization_endpoint: string;
  token_endpoint: string;
  jwks_uri: string;
  redirect_uri: string;
  allowed_domains: string[];
  auto_link_by_verified_email: boolean;
  live_verified: boolean;
}

export interface UpsertOidcProviderPayload {
  display_name: string;
  is_enabled: boolean;
  client_id: string;
  client_secret?: string | null;
  issuer_url: string;
  authorization_endpoint: string;
  token_endpoint: string;
  jwks_uri: string;
  redirect_uri: string;
  allowed_domains: string[];
  auto_link_by_verified_email: boolean;
}

export interface IdentitySecurityPolicyPublic {
  self_registration_mode: SelfRegistrationMode;
  default_registration_role: SafeRegistrableRole;
  recovery_mode: RecoveryMode;
  recovery_token_ttl_minutes: number;
  session_max_ttl_hours: number;
  max_concurrent_sessions_per_user: number;
  require_mfa_for_roles: UserRole[];
  lock_on_ip_change: boolean;
  abac_enforced: boolean;
  updated_at: string;
}

export interface UpdateIdentitySecurityPolicyPayload {
  self_registration_mode: SelfRegistrationMode;
  default_registration_role: SafeRegistrableRole;
  recovery_mode: RecoveryMode;
  recovery_token_ttl_minutes: number;
  session_max_ttl_hours: number;
  max_concurrent_sessions_per_user: number;
  require_mfa_for_roles: UserRole[];
  lock_on_ip_change: boolean;
  abac_enforced: boolean;
}

export interface RegistrationRequestItem {
  request_id: string;
  username: string;
  display_name: string;
  email: string | null;
  requested_role: SafeRegistrableRole;
  requested_reason: string | null;
  status: string;
  review_note: string | null;
  created_at: string;
  reviewed_at: string | null;
}

export interface AccessRequestItem {
  request_id: string;
  requester_user_id: number;
  requester_username: string;
  target_user_id: number;
  target_username: string;
  request_type: AccessRequestType;
  requested_role: "manager" | "analyst" | "viewer" | null;
  requested_location_mode: "ALL_LOCATIONS" | "SCOPED" | null;
  requested_location_public_ids: string[];
  justification: string;
  status: AccessRequestStatus;
  expires_at: string | null;
  review_note: string | null;
  created_at: string;
  reviewed_at: string | null;
  revoked_at: string | null;
}

export interface CreateAccessRequestPayload {
  request_type: AccessRequestType;
  target_user_id?: number | null;
  requested_role?: "manager" | "analyst" | "viewer" | null;
  requested_location_mode?: "ALL_LOCATIONS" | "SCOPED" | null;
  requested_location_public_ids: string[];
  justification: string;
  expires_in_hours?: number | null;
}

export interface AbacPolicyItem {
  policy_id: string;
  policy_name: string;
  effect: AbacEffect;
  target_role: UserRole | null;
  resource_domain: AbacDomain;
  action_scope: AbacActionScope;
  condition_location_access_mode: "ALL_LOCATIONS" | "SCOPED" | null;
  condition_require_mfa: boolean;
  condition_allowed_hour_start: number | null;
  condition_allowed_hour_end: number | null;
  priority: number;
  is_active: boolean;
  description_vi: string | null;
  updated_at: string;
}

export interface CreateAbacPolicyPayload {
  policy_name: string;
  effect: AbacEffect;
  target_role?: UserRole | null;
  resource_domain: AbacDomain;
  action_scope: AbacActionScope;
  condition_location_access_mode?: "ALL_LOCATIONS" | "SCOPED" | null;
  condition_require_mfa: boolean;
  condition_allowed_hour_start?: number | null;
  condition_allowed_hour_end?: number | null;
  priority: number;
  is_active: boolean;
  description_vi?: string | null;
}

export interface AbacEvaluatePayload {
  role: UserRole;
  location_access_mode: "ALL_LOCATIONS" | "SCOPED";
  mfa_verified: boolean;
  resource_domain: AbacDomain;
  action_scope: AbacActionScope;
  evaluate_hour_utc7?: number | null;
}

export interface AbacEvaluateResponse {
  allowed: boolean;
  abac_enforced: boolean;
  matched_policy_id: string | null;
  matched_policy_name: string | null;
  reason_vi: string;
}

export interface IdentityMeWorkspaceResponse {
  profile: IdentityUserProfilePublic;
  mfa: MfaStatusPublic;
  sso_links: IdentitySsoLinkPublic[];
  sessions: IdentitySessionDeviceItem[];
  session_policy: IdentitySecurityPolicyPublic;
  my_access_requests: AccessRequestItem[];
  abac_policies: AbacPolicyItem[];
}

export interface IdentityAdminWorkspaceResponse {
  policy: IdentitySecurityPolicyPublic;
  oidc_providers: IdentityOidcProviderPublic[];
  registration_requests: RegistrationRequestItem[];
  access_requests: AccessRequestItem[];
  abac_policies: AbacPolicyItem[];
}
