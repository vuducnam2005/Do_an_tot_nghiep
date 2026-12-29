import type { UserRole } from "@/types/auth";

export type LocationAccessMode = "ALL_LOCATIONS" | "SCOPED";

export type AlertSeverity = "CRITICAL" | "WARNING" | "INFO";
export type AlertLifecycleStatus = "OPEN" | "ACKNOWLEDGED" | "RESOLVED";
export type AlertRuleCapability = "AVAILABLE" | "AWAITING_SOURCE_MODULE";
export type AlertTriageAction = "ACKNOWLEDGE" | "RESOLVE" | "REOPEN";
export type OperationalTaskPriority = "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";
export type OperationalTaskStatus = "OPEN" | "IN_PROGRESS" | "RESOLVED";
export type OperationalTaskEventType =
  | "CREATED"
  | "STATUS_CHANGED"
  | "ASSIGNEE_CHANGED"
  | "DUE_DATE_CHANGED"
  | "PRIORITY_CHANGED"
  | "NOTE_ADDED";
export type AlertChannelType = "WEB_INBOX" | "EMAIL_SMTP" | "MOBILE_PUSH";
export type AlertDeliveryStatus =
  | "DELIVERED_IN_APP"
  | "SKIPPED_NOT_OPTED_IN"
  | "BLOCKED_PROVIDER_DISABLED"
  | "BLOCKED_NO_DEVICE_TOKEN"
  | "FAILED_TRANSPORT"
  | "SENT_SMTP";
export type MobilePermissionState =
  | "NOT_SUPPORTED_WEB_ONLY"
  | "PERMISSION_NOT_GRANTED"
  | "DEVICE_REGISTERED";

export interface AlertRuleConfigItem {
  rule_id: string;
  rule_code: string;
  name_vi: string;
  description_vi: string;
  source_domain: string;
  source_domain_label_vi: string;
  required_permission: string;
  capability_status: AlertRuleCapability;
  unavailable_reason_vi: string | null;
  is_enabled: boolean;
  severity: AlertSeverity;
  severity_label_vi: string;
  threshold_value: number | null;
  threshold_unit_label_vi: string | null;
  dedupe_window_hours: number;
  cooldown_minutes: number;
  updated_by_username: string | null;
  updated_at: string;
}

export interface UpdateAlertRuleConfigPayload {
  is_enabled?: boolean;
  severity?: AlertSeverity;
  threshold_value?: number | null;
  dedupe_window_hours?: number;
  cooldown_minutes?: number;
}

export interface AlertInboxItem {
  alert_id: string;
  rule_code: string;
  rule_name_vi: string;
  source_domain: string;
  source_domain_label_vi: string;
  severity: AlertSeverity;
  severity_label_vi: string;
  lifecycle_status: AlertLifecycleStatus;
  lifecycle_label_vi: string;
  signal_active: boolean;
  is_read: boolean;
  read_at: string | null;
  is_snoozed: boolean;
  snoozed_until: string | null;
  snooze_reason: string | null;
  location_public_id: string | null;
  location_name: string | null;
  category_name: string | null;
  product_public_id: string | null;
  headline_vi: string;
  summary_vi: string;
  source_ref_type: string;
  source_ref_id: string | null;
  source_link_path: string;
  source_link_label_vi: string;
  evidence: Record<string, unknown>;
  occurrence_count: number;
  first_seen_at: string;
  last_seen_at: string;
  acknowledged_by_username: string | null;
  acknowledged_at: string | null;
  acknowledge_note: string | null;
  resolved_by_username: string | null;
  resolved_at: string | null;
  resolution_note: string | null;
  linked_tasks_count: number;
  open_tasks_count: number;
}

export interface AlertInboxSummaryResponse {
  source_namespace: string;
  data_classification: string;
  unread_count: number;
  unread_critical_count?: number;
  unread_warning_count?: number;
  unread_info_count?: number;
  active_open_count: number;
  acknowledged_count: number;
  unresolved_count?: number;
  read_but_unresolved_count?: number;
  snoozed_count: number;
  assigned_open_tasks_count: number;
  overdue_tasks_count: number;
  highest_unread_severity?: AlertSeverity | null;
  latest_unread_alert_id?: string | null;
  latest_unread_alert_at?: string | null;
  items: AlertInboxItem[];
  generated_at: string;
}

export interface NavigationAlertsCounts {
  can_view: boolean;
  unread_count: number;
  unread_critical_count: number;
  unread_warning_count: number;
  unread_info_count: number;
  active_open_count: number;
  acknowledged_count: number;
  unresolved_count: number;
  read_but_unresolved_count: number;
  assigned_open_tasks_count: number;
  overdue_tasks_count: number;
  highest_unread_severity: AlertSeverity | null;
  latest_unread_alert_id: string | null;
  latest_unread_alert_at: string | null;
  stockout_open_count?: number;
  surge_open_count?: number;
}

export interface NavigationMessagesCounts {
  can_use: boolean;
  unread_messages_count: number;
  unread_conversations_count: number;
  unacked_announcements_count: number;
  latest_event_id: number;
}

export interface NavigationDecisionsCounts {
  can_view: boolean;
  can_approve: boolean;
  pending_proposals_count: number;
  pending_plans_count?: number;
}

export interface NavigationBranchOpsCounts {
  can_view: boolean;
  can_review_closings: boolean;
  can_approve_requests: boolean;
  pending_closings_count: number;
  discrepancy_closings_count: number;
  pending_requests_count: number;
  total_pending_count: number;
}

export interface NavigationWebsiteAdminCounts {
  can_view: boolean;
  can_cskh: boolean;
  can_reconcile: boolean;
  can_fulfill: boolean;
  cskh_unread_messages_count: number;
  cskh_unread_tickets_count: number;
  pending_bank_transfers_count: number;
  pending_orders_count: number;
  missing_image_published_count: number;
  total_actionable_count: number;
  latest_cskh_event_id: number;
}

export interface NavigationPoliciesCounts {
  can_view: boolean;
  unconfirmed_count: number;
  newest: {
    directive_id: string;
    title: string;
    priority: "URGENT" | "IMPORTANT" | "ROUTINE";
    issued_at: string;
  }[];
}

export interface NavigationNotificationSummaryResponse {
  user_id: number;
  source_namespace: string;
  alerts: NavigationAlertsCounts;
  messages: NavigationMessagesCounts;
  policies?: NavigationPoliciesCounts;
  decisions: NavigationDecisionsCounts;
  branch_ops: NavigationBranchOpsCounts;
  website_admin: NavigationWebsiteAdminCounts;
  generated_at: string;
}

export interface MarkAllAlertsReadResponse {
  marked_count: number;
  unread_count_after: number;
}

export interface AlertEvaluationSummaryResponse {
  source_namespace: string;
  evaluated_rules_count: number;
  skipped_unbuilt_rules_count: number;
  active_signals_found: number;
  created_events_count: number;
  deduplicated_existing_count: number;
  suppressed_cooldown_count: number;
  evaluated_at: string;
}

export interface AssignableUserOption {
  user_id: number;
  username: string;
  display_name: string;
  role: UserRole;
  location_access_mode: LocationAccessMode;
}

export interface OperationalTaskEventItem {
  event_id: string;
  event_type: OperationalTaskEventType;
  event_label_vi: string;
  from_status: OperationalTaskStatus | null;
  to_status: OperationalTaskStatus | null;
  note: string | null;
  actor_username: string | null;
  actor_display_name: string | null;
  created_at: string;
}

export interface OperationalTaskItem {
  task_id: string;
  alert_id: string | null;
  alert_headline_vi: string | null;
  alert_lifecycle_status: AlertLifecycleStatus | null;
  location_public_id: string | null;
  location_name: string | null;
  title: string;
  description: string | null;
  priority: OperationalTaskPriority;
  priority_label_vi: string;
  status: OperationalTaskStatus;
  status_label_vi: string;
  is_overdue: boolean;
  source_module: string;
  source_ref_id: string | null;
  source_link_path: string;
  source_link_label_vi: string;
  assignee_user_id: number | null;
  assignee_username: string | null;
  assignee_display_name: string | null;
  due_date: string | null;
  resolution_note: string | null;
  created_by_username: string | null;
  resolved_by_username: string | null;
  resolved_at: string | null;
  created_at: string;
  updated_at: string;
  events: OperationalTaskEventItem[];
}

export interface CreateOperationalTaskPayload {
  title: string;
  description?: string | null;
  priority?: OperationalTaskPriority;
  assignee_user_id?: number | null;
  due_date?: string | null;
  location_public_id?: string | null;
  alert_id?: string | null;
  source_module?: string | null;
  source_ref_id?: string | null;
  source_link_path?: string | null;
  source_link_label_vi?: string | null;
}

export interface UpdateOperationalTaskPayload {
  title?: string;
  description?: string | null;
  priority?: OperationalTaskPriority;
  status?: OperationalTaskStatus;
  assignee_user_id?: number;
  due_date?: string | null;
  clear_due_date?: boolean;
  note?: string | null;
}

export interface AlertChannelReadinessSummary {
  web_inbox_ready: boolean;
  web_inbox_status_vi: string;
  email_provider_configured: boolean;
  email_delivery_enabled: boolean;
  email_status_vi: string;
  mobile_push_supported: boolean;
  mobile_status_vi: string;
}

export interface AlertChannelPreferencePublic {
  preference_id: string;
  web_in_app_enabled: boolean;
  email_enabled: boolean;
  email_address: string | null;
  email_min_severity: AlertSeverity;
  email_consent_granted_at: string | null;
  mobile_push_enabled: boolean;
  mobile_min_severity: AlertSeverity;
  mobile_permission_state: MobilePermissionState;
  updated_at: string;
}

export interface UpdateAlertChannelPreferencePayload {
  email_enabled?: boolean;
  email_address?: string | null;
  email_min_severity?: AlertSeverity;
  mobile_push_enabled?: boolean;
  mobile_min_severity?: AlertSeverity;
}

export interface AlertChannelDeliveryLogItem {
  delivery_id: string;
  alert_id: string | null;
  channel: AlertChannelType;
  channel_label_vi: string;
  delivery_status: AlertDeliveryStatus;
  delivery_status_label_vi: string;
  recipient_redacted: string | null;
  reason_code: string | null;
  reason_vi: string;
  created_at: string;
}

export interface AlertsWorkspaceCounts {
  unread_count: number;
  open_alerts_count: number;
  acknowledged_alerts_count: number;
  resolved_alerts_count: number;
  snoozed_alerts_count: number;
  open_tasks_count: number;
  in_progress_tasks_count: number;
  resolved_tasks_count: number;
  overdue_tasks_count: number;
  assigned_to_me_open_count: number;
}

export interface AlertsWorkspaceResponse {
  source_namespace: string;
  data_classification: string;
  counts: AlertsWorkspaceCounts;
  alerts: AlertInboxItem[];
  tasks: OperationalTaskItem[];
  rules: AlertRuleConfigItem[];
  assignable_users: AssignableUserOption[];
  channel_preferences: AlertChannelPreferencePublic;
  channel_readiness: AlertChannelReadinessSummary;
  delivery_logs: AlertChannelDeliveryLogItem[];
  generated_at: string;
}
