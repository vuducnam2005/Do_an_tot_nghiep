import type { UserRole } from "@/types/auth";

export type SelfRegistrationMode = "DISABLED_ADMIN_ONLY" | "APPROVAL_REQUIRED";
export type RecoveryMode = "CONTROLLED_ADMIN_HANDOFF" | "SMTP_EMAIL_AND_ADMIN";
export type SafeRegistrableRole = "viewer" | "analyst";
export type AccessRequestType = "ROLE_ELEVATION" | "LOCATION_SCOPE" | "ABAC_EXCEPTION";
export type AccessRequestStatus = "PENDING" | "APPROVED" | "REJECTED" | "REVOKED";

export interface PublicAuthOptionsResponse {
  self_registration_mode: SelfRegistrationMode;
  default_registration_role: SafeRegistrableRole;
  recovery_mode: RecoveryMode;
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

export interface IdentityMeWorkspaceResponse {
  profile: IdentityUserProfilePublic;
  mfa: MfaStatusPublic;
  sessions: IdentitySessionDeviceItem[];
  session_policy: IdentitySecurityPolicyPublic;
  my_access_requests: AccessRequestItem[];
}

export interface IdentityAdminWorkspaceResponse {
  policy: IdentitySecurityPolicyPublic;
  registration_requests: RegistrationRequestItem[];
  access_requests: AccessRequestItem[];
}
