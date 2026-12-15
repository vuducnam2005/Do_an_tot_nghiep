export type UserRole =
  | "admin"
  | "manager"
  | "branch_manager"
  | "branch_staff"
  | "analyst"
  | "viewer";

export interface AssignedLocationSummary {
  location_id: string;
  location_code: string;
  location_name: string;
  location_type: string;
  status?: string;
}

export interface AuthUserPublic {
  id: number;
  username: string;
  display_name: string;
  role: UserRole;
  is_admin: boolean;
  is_active: boolean;
  must_change_password: boolean;
  location_access_mode?: "ALL_LOCATIONS" | "SCOPED";
  assigned_locations?: AssignedLocationSummary[];
  permissions: string[];
}

export interface LoginResponse {
  access_token: string;
  token_type: "bearer";
  expires_at: string;
  user: AuthUserPublic;
}

export interface MfaLoginChallengeResponse {
  mfa_required: true;
  challenge_token: string;
  challenge_expires_at?: string;
  expires_at?: string;
  factors?: string[];
  username?: string;
  message?: string;
}

export type LoginOrChallengeResponse = LoginResponse | MfaLoginChallengeResponse;

export function isMfaChallengeResponse(
  res: LoginOrChallengeResponse,
): res is MfaLoginChallengeResponse {
  return "mfa_required" in res && res.mfa_required === true;
}

export interface DateRange {
  start_date: string;
  end_date: string;
}

export type MobilePlatform = "IOS" | "ANDROID" | "EXPO_WEB_PREVIEW";
export type MobileBiometricType = "NONE" | "FACE_ID" | "TOUCH_ID" | "BIOMETRICS";
export type MobilePushProvider = "EXPO_PUSH" | "FCM" | "APNS" | "NONE";
export type MobilePushPermissionStatus = "NOT_DETERMINED" | "DENIED" | "GRANTED";
export type AlertSeverity = "CRITICAL" | "WARNING" | "INFO";

export interface MobileDeepLinkRouteSpec {
  route_key: string;
  url_pattern: string;
  required_permission: string;
  label_vi: string;
}

export interface MobilePushProviderSummary {
  provider_status: "UNCONFIGURED" | "CONFIGURED";
  configured_providers: MobilePushProvider[];
  live_push_delivery_enabled: boolean;
  honest_note_vi: string;
}

export interface MobileOfflineCachePolicy {
  read_first_enabled: boolean;
  max_stale_minutes: number;
  allow_offline_writes: boolean;
  clear_cache_on_logout_or_401: boolean;
  clear_cache_on_tenant_switch: boolean;
  cache_secrets_allowed: boolean;
}

export interface MobileBiometricPolicy {
  local_unlock_only: boolean;
  requires_live_server_session_check: boolean;
  bypasses_revocation: boolean;
  policy_note_vi: string;
}

export interface MobileCompatibilityResponse {
  api_contract_version: string;
  server_app_version: string;
  min_supported_mobile_app_version: string;
  recommended_mobile_app_version: string;
  shared_backend_single_origin: boolean;
  supported_deep_link_schemes: string[];
  deep_link_routes: MobileDeepLinkRouteSpec[];
  push_provider: MobilePushProviderSummary;
  offline_cache_policy: MobileOfflineCachePolicy;
  biometric_policy: MobileBiometricPolicy;
  checked_at: string;
}

export interface MobilePushSubscriptionItem {
  public_id: string;
  provider: MobilePushProvider;
  permission_status: MobilePushPermissionStatus;
  has_registered_token: boolean;
  token_fingerprint_masked: string | null;
  min_severity: AlertSeverity;
  is_enabled: boolean;
  last_registered_at: string | null;
  revoked_at: string | null;
}

export interface MobileDeviceItem {
  public_id: string;
  device_install_id: string;
  platform: MobilePlatform;
  device_name: string;
  os_version: string;
  app_version: string;
  contract_version: string;
  biometric_unlock_enabled: boolean;
  biometric_type: MobileBiometricType;
  status: "ACTIVE" | "REVOKED";
  is_current_session_device: boolean;
  linked_session_active: boolean;
  last_seen_at: string;
  revoked_at: string | null;
  revoked_reason: string | null;
  push_subscription: MobilePushSubscriptionItem | null;
}

export interface MobilePushDispatchLogItem {
  public_id: string;
  device_public_id: string | null;
  provider: MobilePushProvider;
  external_provider_configured: boolean;
  delivery_status: string;
  deep_link_url: string;
  title_vi: string;
  recipient_fingerprint_masked: string | null;
  reason_code: string;
  reason_vi: string;
  created_at: string;
}

export interface MobileDevicesWorkspaceResponse {
  devices: MobileDeviceItem[];
  push_provider: MobilePushProviderSummary;
  recent_dispatch_logs: MobilePushDispatchLogItem[];
  biometric_policy: MobileBiometricPolicy;
}

export interface TestMobilePushDispatchResponse {
  sent_live: boolean;
  external_provider_configured: boolean;
  delivery_status: string;
  deep_link_url: string;
  reason_code: string;
  reason_vi: string;
  log_item: MobilePushDispatchLogItem;
}

export interface MobileTenantSummary {
  tenant_public_id: string;
  tenant_name: string;
  workspace_public_id: string;
  workspace_name: string;
  cache_scope_key: string;
}

export interface MobileBootstrapResponse {
  session_verified_live: boolean;
  verified_at: string;
  user: AuthUserPublic;
  tenant: MobileTenantSummary | null;
  source_namespace: string;
  data_mode: string;
  metric_registry_version: string;
  active_snapshot_id: string | null;
  active_date_range: DateRange | null;
  unread_alerts_count: number;
  pending_decisions_count: number;
  active_devices_count: number;
  current_device: MobileDeviceItem | null;
  compatibility: MobileCompatibilityResponse;
}

export interface MetricSummaryValue {
  metric_id: string;
  display_name: string;
  value: number | null;
  unit: string;
  comparison?: {
    comparison_status: string;
    previous_value: number | null;
    delta: number | null;
    pct_change: number | null;
    pct_change_status: string;
  } | null;
}

export interface MetricQueryResponse {
  registry_version: string;
  snapshot_id: string | null;
  resolved_period: DateRange | null;
  metrics: Record<string, MetricSummaryValue>;
  series: Array<{
    bucket_start: string;
    bucket_end: string;
    label: string;
    values: Record<string, number | null>;
  }>;
}

export interface TopProductItem {
  rank?: number;
  product_id: string;
  product_name: string;
  category: string;
  revenue: number;
  units_sold: number;
}

export interface CategoryBreakdownItem {
  category: string;
  revenue: number;
  share_percent: number;
  units_sold: number;
  orders_count: number;
}

export interface RevenuePoint {
  date: string;
  revenue: number;
  orders_count: number;
  units_sold: number;
}

export interface BusinessAnalyticsResponse {
  source_fingerprint: string | null;
  currency: string;
  available_date_range: DateRange | null;
  total_revenue: number;
  total_orders: number;
  total_units_sold: number;
  average_order_value: number | null;
  daily_trend: RevenuePoint[];
  category_breakdown: CategoryBreakdownItem[];
  product_breakdown: TopProductItem[];
}

export interface MobileForecastHighlight {
  status: string;
  horizon_days: number | null;
  confidence_level: number | null;
  champion_model_label: string | null;
  total_forecast_revenue: number | null;
  validation_wape_pct: number | null;
  forecast_start_date: string | null;
  forecast_end_date: string | null;
  points: Array<{
    date: string;
    predicted_revenue: number;
    lower_bound: number | null;
    upper_bound: number | null;
  }>;
  note_vi: string | null;
}

export interface AlertInboxItem {
  alert_id: string;
  rule_code: string;
  severity: AlertSeverity;
  lifecycle_status: "OPEN" | "ACKNOWLEDGED" | "RESOLVED";
  headline_vi: string;
  summary_vi: string;
  is_read: boolean;
  last_seen_at: string;
  location_name: string | null;
}

export interface AlertInboxSummaryResponse {
  unread_count: number;
  active_open_count?: number;
  acknowledged_count?: number;
  items: AlertInboxItem[];
}

export interface AlertsWorkspaceResponse {
  counts: {
    unread?: number;
    open_total?: number;
    open_critical?: number;
    acknowledged?: number;
    resolved?: number;
  };
  alerts: AlertInboxItem[];
}

export interface DecisionProposalItem {
  proposal_id: string;
  title: string;
  summary: string;
  status: string;
  current_version: number;
  is_evidence_stale: boolean;
  assignee_display_name: string | null;
  created_at: string;
}

export interface DecisionOverviewSummaryResponse {
  pending_approval_count: number;
  approved_count: number;
  stale_pending_count: number;
  top_proposals?: DecisionProposalItem[];
}

export interface DecisionWorkspaceResponse {
  proposals: DecisionProposalItem[];
  pending_approval_count?: number;
  approved_count?: number;
}

export interface ReportPreviewColumn {
  key: string;
  label: string;
  align?: string;
}

export interface ReportPreviewResponse {
  report_type: string;
  report_title: string;
  snapshot_token: string;
  pagination: {
    page: number;
    page_size: number;
    total?: number;
    total_rows?: number;
    total_pages: number;
  };
  summary?: {
    total_rows?: number;
  };
  columns: ReportPreviewColumn[];
  rows: Array<Record<string, string | number | null>>;
}

export interface MobileReportCatalogItem {
  report_type: string;
  title_vi: string;
  description_vi: string;
}

export interface MobileCommerceOpsSummary {
  awaiting_prep_count: number;
  ready_for_pickup_count: number;
  pickup_overdue_count: number;
  transfer_pending_count: number;
  pending_returns_qc_count: number;
}

export interface MobileCskhSummary {
  open_tickets_count: number;
  unread_tickets_count: number;
  unassigned_tickets_count: number;
}

export interface MobileCommerceOrderItem {
  order_id: string;
  order_code: string;
  location_name: string;
  fulfillment_mode: string;
  order_status: string;
  payment_status: string;
  fulfillment_status: string;
  total_payable_vnd: number;
  created_at: string;
}

export interface MobileCskhTicketSummary {
  conversation_id: string;
  subject: string;
  ticket_status: string;
  location_name: string | null;
  order_code: string | null;
  customer_display_name: string | null;
  unread_count: number;
  last_message_at: string;
}

export interface MobileCskhTicketDetail extends MobileCskhTicketSummary {
  messages: Array<{
    message_id: string;
    sender_type: string;
    sender_display_name: string;
    visibility: "PUBLIC_THREAD" | "STAFF_INTERNAL_NOTE";
    body_text: string;
    created_at: string;
  }>;
}

export interface MobileReadSyncBundleResponse {
  not_modified: boolean;
  snapshot_token: string;
  synced_at: string;
  cache_ttl_seconds: number;
  read_only_offline_scope: boolean;
  tenant_context_key: string;
  source_namespace: string;
  data_mode: string;
  metric_registry_version: string;
  active_snapshot_id: string | null;
  metrics_overview: MetricQueryResponse | null;
  analytics_overview: BusinessAnalyticsResponse | null;
  forecast_highlight: MobileForecastHighlight | null;
  alerts_summary: AlertInboxSummaryResponse | null;
  decisions_summary: DecisionOverviewSummaryResponse | null;
  commerce_ops_summary?: MobileCommerceOpsSummary | null;
  cskh_summary?: MobileCskhSummary | null;
  available_reports: MobileReportCatalogItem[];
}

export interface AiProviderStatus {
  provider: string;
  configured: boolean;
  generation_enabled: boolean;
  can_generate: boolean;
  status: string;
  message: string;
}

export interface AssistantConversationSummaryItem {
  conversation_id: string;
  title: string;
  message_count: number;
  last_message_at?: string | null;
  created_at: string;
}

export interface AssistantMessageItem {
  message_id: string;
  role: "user" | "assistant";
  content_text: string;
  verification_status?: string | null;
  verification_label_vi?: string | null;
  created_at: string;
}

export interface AssistantConversationDetailResponse {
  conversation: AssistantConversationSummaryItem;
  messages: AssistantMessageItem[];
}
