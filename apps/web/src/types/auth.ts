export type UserRole =
  | "admin"
  | "manager"
  | "branch_manager"
  | "branch_staff"
  | "analyst"
  | "viewer";

export type LocationAccessMode = "ALL_LOCATIONS" | "SCOPED";

export interface AssignedLocationSummary {
  location_id: string;
  location_code: string;
  location_name: string;
  location_type: string;
  status: string;
}

export interface AuthUserPublic {
  id: number;
  username: string;
  display_name: string;
  avatar_url?: string | null;
  is_admin: boolean;
  role: UserRole;
  is_active?: boolean;
  must_change_password: boolean;
  location_access_mode?: LocationAccessMode;
  assigned_locations?: readonly AssignedLocationSummary[];
  permissions: readonly string[];
}

export interface LoginRequestPayload {
  username: string;
  password: string;
}

export interface ChangePasswordRequestPayload {
  current_password: string;
  new_password: string;
}

export interface BffAuthSessionResponse {
  user: AuthUserPublic;
  expires_at: string;
}

export interface BffMfaChallengeResponse {
  mfa_required: true;
  challenge_expires_at: string;
  factors: ("TOTP" | "RECOVERY_CODE")[];
  username: string;
}

export type BffLoginResult = BffAuthSessionResponse | BffMfaChallengeResponse;

export interface LogoutResponsePayload {
  success: true;
}

export interface AuthUserSummary {
  id: number;
  username: string;
  display_name: string;
  role: UserRole;
  is_admin: boolean;
  is_active: boolean;
  must_change_password: boolean;
  location_access_mode: LocationAccessMode;
  assigned_locations: AssignedLocationSummary[];
  active_sessions_count: number;
  created_at: string;
  updated_at: string;
}

export interface AuthUserListResponse {
  items: AuthUserSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface CreateUserRequestPayload {
  username: string;
  display_name: string;
  role: UserRole;
  temporary_password: string;
  location_access_mode?: LocationAccessMode;
  location_ids?: string[];
}

export interface UpdateUserRequestPayload {
  display_name?: string;
  role?: UserRole;
  is_active?: boolean;
  location_access_mode?: LocationAccessMode;
  location_ids?: string[];
}

export interface AuthSessionItem {
  session_id: string;
  created_at: string;
  expires_at: string;
  client_ip: string | null;
  is_current: boolean;
}

export interface AuthSessionListResponse {
  items: AuthSessionItem[];
  total: number;
}

export interface RevokeSessionsResponsePayload {
  revoked_count: number;
  revoked_current: boolean;
}
