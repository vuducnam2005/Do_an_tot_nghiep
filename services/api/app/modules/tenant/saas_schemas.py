"""Pydantic schemas for SAAS-70 plans, entitlements, metered usage, invoices, signed billing webhooks & white-label brand/domains."""

from __future__ import annotations

from datetime import date, datetime
import ipaddress
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PlanCode = Literal["STANDARD_LOCAL", "FREE", "PRO", "ENTERPRISE"]
BillingCycle = Literal["MONTHLY", "YEARLY"]
SubscriptionStatus = Literal["TRIALING", "ACTIVE", "PAST_DUE", "GRACE_PERIOD", "CANCELED", "EXPIRED"]
BillingProviderCode = Literal["UNCONFIGURED", "VNPAY_SIGNED", "STRIPE_SIGNED", "CUSTOM_HMAC"]
InvoiceFinancialStatus = Literal[
    "DRAFT",
    "ISSUED_AWAITING_PROVIDER",
    "PAID_ZERO_TIER",
    "PAID_PROVIDER_VERIFIED",
    "PAYMENT_FAILED",
    "PAST_DUE",
    "VOID",
]
WebhookEventType = Literal[
    "invoice.paid",
    "invoice.payment_failed",
    "subscription.canceled",
    "subscription.renewed",
]
DomainStatus = Literal["NOT_CONFIGURED", "PENDING_DNS_TXT", "VERIFIED_DOMAIN_POLICY"]
TlsPolicyMode = Literal["MANAGED_TLS_REQUIRED", "LOCAL_DEV_HTTP"]

_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_DOMAIN_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_BLOCKED_DOMAIN_SUFFIXES = (".local", ".internal", ".localhost", ".arpa", ".lan", ".home")
_BLOCKED_EXACT_DOMAINS = frozenset({"localhost", "localdomain", "metadata.google.internal"})


def validate_public_custom_domain(raw_domain: str | None) -> str | None:
    """Validate optional custom domain hostname syntax blocking schemes, paths, IPs, and internal hosts."""
    if raw_domain is None:
        return None
    cleaned = raw_domain.strip().lower()
    if not cleaned:
        return None
    if len(cleaned) > 160:
        raise ValueError("Tên miền tùy chỉnh tối đa 160 ký tự.")
    if any(ch in cleaned for ch in ("/", "\\", ":", "?", "#", "@", " ", "\t", "_")):
        raise ValueError("Chỉ nhập tên miền thuần túy (ví dụ: phantichthuonghieu.doanhnghiep.vn), không kèm giao thức hay đường dẫn.")
    if cleaned.endswith(".") or cleaned.startswith("."):
        raise ValueError("Tên miền không hợp lệ ở dấu chấm đầu hoặc cuối.")
    if cleaned in _BLOCKED_EXACT_DOMAINS or any(cleaned.endswith(sfx) for sfx in _BLOCKED_DOMAIN_SUFFIXES):
        raise ValueError("Không cho phép gắn tên miền nội bộ (.local, .internal, localhost).")
    try:
        ipaddress.ip_address(cleaned)
        raise ValueError("Không hỗ trợ dùng địa chỉ IP trực tiếp làm tên miền thương hiệu.")
    except ValueError as exc:
        if "địa chỉ IP" in str(exc):
            raise
    parts = cleaned.split(".")
    if len(parts) < 2 or len(parts[-1]) < 2 or not parts[-1].isalpha():
        raise ValueError("Tên miền tùy chỉnh phải gồm ít nhất 2 phần hợp lệ (ví dụ: analytics.congty.vn).")
    for label in parts:
        if not _DOMAIN_LABEL_RE.fullmatch(label):
            raise ValueError("Mỗi phân đoạn tên miền chỉ gồm chữ thường, số và dấu gạch nối giữa.")
    return cleaned


class PlanEntitlementsPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    custom_branding: bool
    custom_domain: bool
    scheduled_reports: bool
    ai_assistant: bool
    advanced_forecasting: bool
    simulation_optimization: bool
    portability_export: bool
    cross_org_aggregation: bool
    max_export_rows: int


class SaasPlanPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_id: str
    plan_code: PlanCode
    plan_name_vi: str
    description_vi: str
    monthly_price_vnd: int
    yearly_price_vnd: int
    unit_price_ai_request_vnd: int
    unit_price_job_run_vnd: int
    unit_price_extra_workspace_vnd: int
    unit_price_extra_user_vnd: int
    max_workspaces: int
    max_users: int
    max_locations: int
    max_data_sources: int
    max_knowledge_docs: int
    max_ai_requests_per_day: int
    max_jobs_per_day: int
    sla_uptime_target_pct: float
    entitlements: PlanEntitlementsPublic


class SaasSubscriptionPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subscription_id: str
    tenant_id: str
    plan_code: PlanCode
    plan_name_vi: str
    billing_cycle: BillingCycle
    status: SubscriptionStatus
    provider_code: BillingProviderCode
    current_period_start: date
    current_period_end: date
    cancel_at_period_end: bool
    canceled_at: datetime | None = None
    grace_until: date | None = None
    live_billing_verified: bool
    billing_truth_note_vi: str
    updated_at: datetime


class BillingProviderConfigPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    config_id: str
    tenant_id: str
    provider_code: BillingProviderCode
    is_enabled: bool
    checkout_endpoint_url: str | None = None
    secret_configured: bool
    webhook_secret_preview: str | None = None
    live_mode_declared: bool
    live_billing_verified: bool
    webhook_intake_path: str
    last_webhook_verified_at: datetime | None = None
    honesty_disclosure_vi: str
    updated_at: datetime


class SaasUsageLineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metric_code: str
    metric_label_vi: str
    unit_label_vi: str
    included_units: int
    observed_units: int
    billable_extra_units: int
    unit_price_vnd: int
    amount_vnd: int
    metering_source_note_vi: str


class SaasInvoicePublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    invoice_id: str
    invoice_number: str
    tenant_id: str
    plan_code: PlanCode
    billing_cycle: BillingCycle
    period_start: date
    period_end: date
    currency: Literal["VND"] = "VND"
    base_amount_vnd: int
    usage_amount_vnd: int
    total_amount_vnd: int
    financial_status: InvoiceFinancialStatus
    provider_code: BillingProviderCode
    provider_invoice_ref: str | None = None
    webhook_event_id: str | None = None
    issued_at: datetime
    paid_at: datetime | None = None
    notes_vi: str | None = None


class SaasWebhookEventItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_log_id: str
    provider_code: BillingProviderCode
    provider_event_id: str
    event_type: WebhookEventType
    payload_sha256: str
    signature_verified: bool
    processing_status: Literal["PROCESSED", "DUPLICATE_IGNORED", "REJECTED"]
    linked_invoice_id: str | None = None
    summary_vi: str
    received_at: datetime


class TenantBrandDomainPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    brand_id: str
    tenant_id: str
    brand_display_name: str
    brand_tagline_vi: str
    primary_color_hex: str
    secondary_color_hex: str
    accent_color_hex: str
    logo_url: str | None = None
    report_header_footer_vi: str | None = None
    custom_domain: str | None = None
    domain_verification_token: str | None = None
    domain_status: DomainStatus
    tls_policy_mode: TlsPolicyMode
    tls_verified: bool
    enforce_brand_on_reports: bool
    domain_honesty_note_vi: str
    updated_at: datetime


class SaasSlaMonitoringSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_uptime_pct: float
    observed_uptime_pct: float | None = None
    avg_latency_p95_ms: float | None = None
    sample_rollups_count: int
    total_requests_observed: int
    total_5xx_observed: int
    sla_status: Literal["MEETS_TARGET", "BELOW_TARGET", "INSUFFICIENT_TELEMETRY"]
    sla_note_vi: str


class EffectiveRoleCapabilityItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    capability_key: str
    label_vi: str
    allowed: bool
    blocked_reason_vi: str | None = None


class SaasCapabilitiesResponse(BaseModel):
    """Non-secret capability & branding projection for /dashboard and AppShell (never leaks billing/invoices)."""

    model_config = ConfigDict(extra="forbid")

    tenant_id: str
    tenant_name: str
    workspace_id: str
    workspace_name: str
    plan_code: PlanCode
    plan_name_vi: str
    subscription_status: SubscriptionStatus
    user_role: str
    entitlements: PlanEntitlementsPublic
    role_capabilities: list[EffectiveRoleCapabilityItem]
    brand_display_name: str
    brand_tagline_vi: str
    primary_color_hex: str
    secondary_color_hex: str
    accent_color_hex: str
    logo_url: str | None = None
    report_header_footer_vi: str | None = None
    custom_domain: str | None = None
    domain_status: DomainStatus
    custom_branding_active: bool


class SaasWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str
    tenant_name: str
    can_manage_saas: bool
    plans: list[SaasPlanPublic]
    subscription: SaasSubscriptionPublic
    entitlements: PlanEntitlementsPublic
    billing_provider: BillingProviderConfigPublic
    usage_period_start: date
    usage_period_end: date
    usage_lines: list[SaasUsageLineItem]
    estimated_base_vnd: int
    estimated_usage_vnd: int
    estimated_total_vnd: int
    invoices: list[SaasInvoicePublic]
    webhook_events: list[SaasWebhookEventItem]
    brand_domain: TenantBrandDomainPublic
    sla_monitoring: SaasSlaMonitoringSummary


class UpdateSubscriptionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_code: PlanCode
    billing_cycle: BillingCycle = "MONTHLY"
    cancel_at_period_end: bool = False


class MeterAndIssueInvoiceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notes_vi: str | None = Field(default=None, max_length=320)


class UpdateBillingProviderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_code: BillingProviderCode
    is_enabled: bool = False
    checkout_endpoint_url: str | None = Field(default=None, max_length=300)
    webhook_secret: str | None = Field(default=None, max_length=512)
    live_mode_declared: bool = False

    @model_validator(mode="after")
    def _validate_provider_fields(self) -> UpdateBillingProviderRequest:
        if self.provider_code == "UNCONFIGURED" and self.is_enabled:
            raise ValueError("Vui lòng chọn nhà cung cấp thanh toán hợp lệ trước khi kích hoạt.")
        if self.webhook_secret is not None and self.webhook_secret.strip():
            if len(self.webhook_secret.strip()) < 16:
                raise ValueError("Khóa bí mật ký xác thực webhook thanh toán cần tối thiểu 16 ký tự.")
        return self


class SignedBillingWebhookPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(min_length=4, max_length=120)
    event_type: WebhookEventType
    invoice_id: str | None = Field(default=None, min_length=6, max_length=32)
    provider_invoice_ref: str | None = Field(default=None, min_length=4, max_length=120)
    amount_vnd: int | None = Field(default=None, ge=0)
    notes_vi: str | None = Field(default=None, max_length=300)


class BillingWebhookReceiptResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_log_id: str
    provider_code: BillingProviderCode
    provider_event_id: str
    processing_status: Literal["PROCESSED", "DUPLICATE_IGNORED"]
    invoice_id: str | None = None
    financial_status: InvoiceFinancialStatus | None = None
    message_vi: str


class UpdateBrandDomainRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    brand_display_name: str = Field(min_length=2, max_length=120)
    brand_tagline_vi: str = Field(min_length=2, max_length=160)
    primary_color_hex: str = Field(default="#2457D6")
    secondary_color_hex: str = Field(default="#0F766E")
    accent_color_hex: str = Field(default="#102A43")
    logo_url: str | None = Field(default=None, max_length=300)
    report_header_footer_vi: str | None = Field(default=None, max_length=200)
    custom_domain: str | None = Field(default=None, max_length=160)
    tls_policy_mode: TlsPolicyMode = "MANAGED_TLS_REQUIRED"
    enforce_brand_on_reports: bool = True

    @field_validator("brand_display_name", "brand_tagline_vi")
    @classmethod
    def _clean_text(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Nội dung thương hiệu phải có ít nhất 2 ký tự.")
        return cleaned

    @field_validator("primary_color_hex", "secondary_color_hex", "accent_color_hex")
    @classmethod
    def _val_hex(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not _HEX_COLOR_RE.fullmatch(cleaned):
            raise ValueError("Mã màu thương hiệu phải theo chuẩn hex 6 ký tự (#RRGGBB).")
        return cleaned

    @field_validator("custom_domain")
    @classmethod
    def _val_domain(cls, value: str | None) -> str | None:
        return validate_public_custom_domain(value)


class VerifyDomainPolicyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    declared_txt_record: str | None = Field(default=None, max_length=180)
