export type PlanCode = "STANDARD_LOCAL" | "FREE" | "PRO" | "ENTERPRISE";
export type BillingCycle = "MONTHLY" | "YEARLY";
export type SubscriptionStatus =
  | "TRIALING"
  | "ACTIVE"
  | "PAST_DUE"
  | "GRACE_PERIOD"
  | "CANCELED"
  | "EXPIRED";
export type BillingProviderCode =
  | "UNCONFIGURED"
  | "VNPAY_SIGNED"
  | "STRIPE_SIGNED"
  | "CUSTOM_HMAC";
export type InvoiceFinancialStatus =
  | "DRAFT"
  | "ISSUED_AWAITING_PROVIDER"
  | "PAID_ZERO_TIER"
  | "PAID_PROVIDER_VERIFIED"
  | "PAYMENT_FAILED"
  | "PAST_DUE"
  | "VOID";
export type DomainStatus =
  | "NOT_CONFIGURED"
  | "PENDING_DNS_TXT"
  | "VERIFIED_DOMAIN_POLICY";
export type TlsPolicyMode = "MANAGED_TLS_REQUIRED" | "LOCAL_DEV_HTTP";

export interface PlanEntitlementsPublic {
  custom_branding: boolean;
  custom_domain: boolean;
  scheduled_reports: boolean;
  ai_assistant: boolean;
  advanced_forecasting: boolean;
  simulation_optimization: boolean;
  portability_export: boolean;
  cross_org_aggregation: boolean;
  max_export_rows: number;
}

export interface SaasPlanPublic {
  plan_id: string;
  plan_code: PlanCode;
  plan_name_vi: string;
  description_vi: string;
  monthly_price_vnd: number;
  yearly_price_vnd: number;
  unit_price_ai_request_vnd: number;
  unit_price_job_run_vnd: number;
  unit_price_extra_workspace_vnd: number;
  unit_price_extra_user_vnd: number;
  max_workspaces: number;
  max_users: number;
  max_locations: number;
  max_data_sources: number;
  max_knowledge_docs: number;
  max_ai_requests_per_day: number;
  max_jobs_per_day: number;
  sla_uptime_target_pct: number;
  entitlements: PlanEntitlementsPublic;
  is_active: boolean;
}

export interface SaasSubscriptionPublic {
  subscription_id: string;
  tenant_id: string;
  plan_code: PlanCode;
  plan_name_vi: string;
  billing_cycle: BillingCycle;
  status: SubscriptionStatus;
  provider_code: BillingProviderCode;
  current_period_start: string;
  current_period_end: string;
  cancel_at_period_end: boolean;
  canceled_at: string | null;
  grace_until: string | null;
  live_billing_verified: boolean;
  billing_truth_note_vi: string;
  updated_at: string;
}

export interface BillingProviderConfigPublic {
  config_id: string;
  tenant_id: string;
  provider_code: BillingProviderCode;
  is_enabled: boolean;
  checkout_endpoint_url: string | null;
  secret_configured: boolean;
  webhook_secret_preview: string | null;
  live_mode_declared: boolean;
  live_billing_verified: boolean;
  webhook_intake_path: string;
  last_webhook_verified_at: string | null;
  honesty_disclosure_vi: string;
  updated_at: string;
}

export interface SaasUsageLineItem {
  metric_code: string;
  metric_label_vi: string;
  unit_label_vi: string;
  included_units: number;
  observed_units: number;
  billable_extra_units: number;
  unit_price_vnd: number;
  amount_vnd: number;
  metering_source_note_vi: string;
}

export interface SaasInvoicePublic {
  invoice_id: string;
  invoice_number: string;
  tenant_id: string;
  plan_code: PlanCode;
  billing_cycle: BillingCycle;
  period_start: string;
  period_end: string;
  currency: "VND";
  base_amount_vnd: number;
  usage_amount_vnd: number;
  total_amount_vnd: number;
  financial_status: InvoiceFinancialStatus;
  provider_code: BillingProviderCode;
  provider_invoice_ref: string | null;
  webhook_event_id: string | null;
  issued_at: string;
  paid_at: string | null;
  notes_vi: string | null;
}

export interface SaasWebhookEventItem {
  event_log_id: string;
  provider_code: BillingProviderCode;
  provider_event_id: string;
  event_type: string;
  payload_sha256: string;
  signature_verified: boolean;
  processing_status: "PROCESSED" | "DUPLICATE_IGNORED" | "REJECTED";
  linked_invoice_id: string | null;
  summary_vi: string;
  received_at: string;
}

export interface TenantBrandDomainPublic {
  brand_id: string;
  tenant_id: string;
  brand_display_name: string;
  brand_tagline_vi: string;
  primary_color_hex: string;
  secondary_color_hex: string;
  accent_color_hex: string;
  logo_url: string | null;
  report_header_footer_vi: string | null;
  custom_domain: string | null;
  domain_verification_token: string | null;
  domain_status: DomainStatus;
  tls_policy_mode: TlsPolicyMode;
  tls_verified: boolean;
  enforce_brand_on_reports: boolean;
  domain_honesty_note_vi: string;
  updated_at: string;
}

export interface SaasSlaMonitoringSummary {
  target_uptime_pct: number;
  observed_uptime_pct: number | null;
  avg_latency_p95_ms: number | null;
  sample_rollups_count: number;
  total_requests_observed: number;
  total_5xx_observed: number;
  sla_status: "MEETS_TARGET" | "BELOW_TARGET" | "INSUFFICIENT_TELEMETRY";
  sla_note_vi: string;
}

export interface EffectiveRoleCapabilityItem {
  capability_key: string;
  label_vi: string;
  allowed: boolean;
  blocked_reason_vi: string | null;
}

export interface SaasCapabilitiesResponse {
  tenant_id: string;
  tenant_name: string;
  workspace_id: string;
  workspace_name: string;
  plan_code: PlanCode;
  plan_name_vi: string;
  subscription_status: SubscriptionStatus;
  user_role: string;
  entitlements: PlanEntitlementsPublic;
  role_capabilities: EffectiveRoleCapabilityItem[];
  brand_display_name: string;
  brand_tagline_vi: string;
  primary_color_hex: string;
  secondary_color_hex: string;
  accent_color_hex: string;
  logo_url: string | null;
  report_header_footer_vi: string | null;
  custom_domain: string | null;
  domain_status: DomainStatus;
  custom_branding_active: boolean;
}

export interface SaasWorkspaceResponse {
  tenant_id: string;
  tenant_name: string;
  can_manage_saas: boolean;
  plans: SaasPlanPublic[];
  subscription: SaasSubscriptionPublic;
  entitlements: PlanEntitlementsPublic;
  billing_provider: BillingProviderConfigPublic;
  usage_period_start: string;
  usage_period_end: string;
  usage_lines: SaasUsageLineItem[];
  estimated_base_vnd: number;
  estimated_usage_vnd: number;
  estimated_total_vnd: number;
  invoices: SaasInvoicePublic[];
  webhook_events: SaasWebhookEventItem[];
  brand_domain: TenantBrandDomainPublic;
  sla_monitoring: SaasSlaMonitoringSummary;
}

export interface UpdateSubscriptionPayload {
  plan_code: PlanCode;
  billing_cycle: BillingCycle;
  cancel_at_period_end: boolean;
}

export interface UpdateBillingProviderPayload {
  provider_code: BillingProviderCode;
  is_enabled: boolean;
  checkout_endpoint_url?: string | null;
  webhook_secret?: string | null;
  live_mode_declared: boolean;
}

export interface UpdateBrandDomainPayload {
  brand_display_name: string;
  brand_tagline_vi: string;
  primary_color_hex: string;
  secondary_color_hex: string;
  accent_color_hex: string;
  logo_url?: string | null;
  report_header_footer_vi?: string | null;
  custom_domain?: string | null;
  tls_policy_mode: TlsPolicyMode;
  enforce_brand_on_reports: boolean;
}
