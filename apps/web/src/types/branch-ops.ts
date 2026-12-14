import type { AuthUserSummary } from "@/types/auth";

export type DailyClosingStatus =
  | "DRAFT"
  | "SUBMITTED"
  | "VERIFIED"
  | "DISCREPANCY_FLAGGED";

export type TodayClosingBoardStatus = DailyClosingStatus | "NOT_SUBMITTED";

export type BranchRequestType =
  | "REPLENISHMENT_REQUEST"
  | "STOCK_TRANSFER_REQUEST"
  | "LOCAL_PRICE_CHANGE"
  | "STAFF_ACCOUNT_REQUEST";

export type BranchRequestStatus =
  | "PENDING_APPROVAL"
  | "APPROVED"
  | "REJECTED"
  | "CANCELLED";

export interface BranchDailyClosingPreviewRequest {
  location_id: string;
  closing_date: string;
}

export interface BranchDailyClosingPreviewResponse {
  location_id: string;
  location_code: string;
  location_name: string;
  closing_date: string;
  system_orders_count: number;
  system_gross_revenue_vnd: string;
  system_returns_amount_vnd: string;
  system_net_revenue_vnd: string;
  system_cogs_vnd: string | null;
  system_gross_profit_vnd: string | null;
  cost_coverage_pct: number;
  existing_closing_id: string | null;
  existing_status: DailyClosingStatus | null;
}

export interface UpsertBranchDailyClosingRequest {
  location_id: string;
  closing_date: string;
  declared_cash_vnd: string | number;
  declared_transfer_vnd: string | number;
  variance_note?: string | null;
  operational_notes?: string | null;
  submit_now?: boolean;
}

export interface ReviewBranchDailyClosingRequest {
  decision: "VERIFIED" | "DISCREPANCY_FLAGGED";
  review_note?: string | null;
}

export interface BranchDailyClosingItem {
  closing_id: string;
  location_id: string;
  location_code: string;
  location_name: string;
  closing_date: string;
  status: DailyClosingStatus;
  system_orders_count: number;
  system_gross_revenue_vnd: string;
  system_returns_amount_vnd: string;
  system_net_revenue_vnd: string;
  system_cogs_vnd: string | null;
  system_gross_profit_vnd: string | null;
  cost_coverage_pct: number;
  declared_cash_vnd: string;
  declared_transfer_vnd: string;
  variance_vnd: string;
  variance_note: string | null;
  operational_notes: string | null;
  submitted_by_username: string | null;
  submitted_by_display_name: string | null;
  submitted_at: string | null;
  reviewed_by_username: string | null;
  reviewed_by_display_name: string | null;
  reviewed_at: string | null;
  review_note: string | null;
  cost_visibility: "VISIBLE" | "RESTRICTED";
  created_at: string;
  updated_at: string;
}

export interface BranchTodayClosingStatusItem {
  location_id: string;
  location_code: string;
  location_name: string;
  closing_date: string;
  closing_id: string | null;
  status: TodayClosingBoardStatus;
  system_net_revenue_vnd: string;
  variance_vnd: string | null;
}

export interface BranchDailyClosingListResponse {
  items: BranchDailyClosingItem[];
  total: number;
  today_date: string;
  today_board: BranchTodayClosingStatusItem[];
}

export interface CreateBranchRequestPayload {
  location_id: string;
  request_type: BranchRequestType;
  title: string;
  reason_vi: string;
  payload: Record<string, unknown>;
  estimated_value_vnd?: string | number | null;
  idempotency_key?: string | null;
}

export interface DecideBranchRequestPayload {
  decision: "APPROVED" | "REJECTED";
  decision_note?: string | null;
}

export interface BranchOperationalRequestItem {
  request_id: string;
  location_id: string;
  location_code: string;
  location_name: string;
  request_type: BranchRequestType;
  status: BranchRequestStatus;
  title: string;
  reason_vi: string;
  payload: Record<string, unknown>;
  estimated_value_vnd: string | null;
  requested_by_username: string | null;
  requested_by_display_name: string | null;
  decided_by_username: string | null;
  decided_by_display_name: string | null;
  decision_note: string | null;
  decided_at: string | null;
  linked_artifact_type: string | null;
  linked_artifact_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface BranchOperationalRequestListResponse {
  items: BranchOperationalRequestItem[];
  total: number;
  pending_count: number;
  approved_count: number;
  rejected_count: number;
}

export interface CreateBranchStaffPayload {
  username: string;
  display_name: string;
  temporary_password: string;
  location_id: string;
  role?: "branch_staff";
}

export interface UpdateBranchStaffPayload {
  display_name?: string;
  is_active?: boolean;
  location_id?: string;
  revoke_sessions?: boolean;
}

export interface BranchStaffListResponse {
  items: AuthUserSummary[];
  total: number;
  managed_location_ids: string[];
}
