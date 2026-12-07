"""SQLAlchemy 3NF models for SAAS-70 plans, subscriptions, billing provider configs, usage metering, invoices, signed webhooks & white-label brand/domains."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SaasPlan(Base):
    """Catalog of subscription tiers, VND pricing, included resource limits, SLA targets, and feature entitlements."""

    __tablename__ = "saas_plans"
    __table_args__ = (
        CheckConstraint(
            "plan_code IN ('STANDARD_LOCAL', 'FREE', 'PRO', 'ENTERPRISE')",
            name="ck_saas_plans_code",
        ),
        CheckConstraint(
            "monthly_price_vnd >= 0 AND yearly_price_vnd >= 0",
            name="ck_saas_plans_price_nonneg",
        ),
        CheckConstraint(
            "unit_price_ai_request_vnd >= 0 AND unit_price_job_run_vnd >= 0 "
            "AND unit_price_extra_workspace_vnd >= 0 AND unit_price_extra_user_vnd >= 0",
            name="ck_saas_plans_unit_prices_nonneg",
        ),
        CheckConstraint(
            "sla_uptime_target_pct >= 90.00 AND sla_uptime_target_pct <= 100.00",
            name="ck_saas_plans_sla_bounds",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    plan_code: Mapped[str] = mapped_column(String(24), nullable=False, unique=True)
    plan_name_vi: Mapped[str] = mapped_column(String(120), nullable=False)
    description_vi: Mapped[str] = mapped_column(String(320), nullable=False, default="")
    monthly_price_vnd: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default=sa.text("0")
    )
    yearly_price_vnd: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default=sa.text("0")
    )
    unit_price_ai_request_vnd: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default=sa.text("0")
    )
    unit_price_job_run_vnd: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default=sa.text("0")
    )
    unit_price_extra_workspace_vnd: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default=sa.text("0")
    )
    unit_price_extra_user_vnd: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default=sa.text("0")
    )
    max_workspaces: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    max_users: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    max_locations: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    max_data_sources: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    max_knowledge_docs: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    max_ai_requests_per_day: Mapped[int] = mapped_column(Integer, nullable=False, default=200)
    max_jobs_per_day: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    sla_uptime_target_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("99.50")
    )
    entitlements_json: Mapped[str] = mapped_column(
        Text, nullable=False, default="{}", server_default=sa.text("'{}'")
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=sa.text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class TenantSubscription(Base):
    """Per-tenant subscription lifecycle state linked to SaasPlan and honest billing provider status."""

    __tablename__ = "tenant_subscriptions"
    __table_args__ = (
        CheckConstraint(
            "billing_cycle IN ('MONTHLY', 'YEARLY')",
            name="ck_tenant_sub_cycle",
        ),
        CheckConstraint(
            "status IN ('TRIALING', 'ACTIVE', 'PAST_DUE', 'GRACE_PERIOD', 'CANCELED', 'EXPIRED')",
            name="ck_tenant_sub_status",
        ),
        CheckConstraint(
            "provider_code IN ('UNCONFIGURED', 'VNPAY_SIGNED', 'STRIPE_SIGNED', 'CUSTOM_HMAC')",
            name="ck_tenant_sub_provider",
        ),
        CheckConstraint(
            "current_period_end >= current_period_start",
            name="ck_tenant_sub_period_order",
        ),
        Index("ix_tenant_sub_status_end", "status", "current_period_end"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    plan_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("saas_plans.id", ondelete="RESTRICT"),
        nullable=False,
    )
    billing_cycle: Mapped[str] = mapped_column(
        String(16), nullable=False, default="MONTHLY", server_default=sa.text("'MONTHLY'")
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="ACTIVE", server_default=sa.text("'ACTIVE'")
    )
    provider_code: Mapped[str] = mapped_column(
        String(24), nullable=False, default="UNCONFIGURED", server_default=sa.text("'UNCONFIGURED'")
    )
    provider_customer_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    provider_subscription_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    current_period_start: Mapped[date] = mapped_column(Date, nullable=False)
    current_period_end: Mapped[date] = mapped_column(Date, nullable=False)
    cancel_at_period_end: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa.text("false")
    )
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    grace_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    live_billing_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa.text("false")
    )
    updated_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class SaasBillingProviderConfig(Base):
    """Encrypted per-tenant payment webhook secret & endpoint policy (never exported in backups/portability)."""

    __tablename__ = "saas_billing_provider_configs"
    __table_args__ = (
        CheckConstraint(
            "provider_code IN ('UNCONFIGURED', 'VNPAY_SIGNED', 'STRIPE_SIGNED', 'CUSTOM_HMAC')",
            name="ck_saas_bpc_provider",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    provider_code: Mapped[str] = mapped_column(
        String(24), nullable=False, default="UNCONFIGURED", server_default=sa.text("'UNCONFIGURED'")
    )
    is_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa.text("false")
    )
    checkout_endpoint_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    webhook_secret_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    webhook_secret_preview: Mapped[str | None] = mapped_column(String(32), nullable=True)
    live_mode_declared: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa.text("false")
    )
    last_webhook_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class SaasUsageRecord(Base):
    """Observed resource usage metering per tenant and billing period with real VND overage breakdown."""

    __tablename__ = "saas_usage_records"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "metric_code",
            "period_start",
            "period_end",
            name="uq_saas_usage_tenant_metric_period",
        ),
        CheckConstraint(
            "metric_code IN ('AI_REQUESTS', 'BACKGROUND_JOBS', 'WORKSPACES', 'ACTIVE_USERS', 'KNOWLEDGE_DOCS', 'DATA_SOURCES', 'REPORT_EXPORTS')",
            name="ck_saas_usage_metric",
        ),
        CheckConstraint("period_end >= period_start", name="ck_saas_usage_period_order"),
        CheckConstraint(
            "included_units >= 0 AND observed_units >= 0 AND billable_extra_units >= 0 AND unit_price_vnd >= 0 AND amount_vnd >= 0",
            name="ck_saas_usage_nonneg",
        ),
        Index("ix_saas_usage_tenant_period", "tenant_id", "period_start", "period_end"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
    )
    subscription_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tenant_subscriptions.id", ondelete="CASCADE"),
        nullable=False,
    )
    metric_code: Mapped[str] = mapped_column(String(32), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    included_units: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    observed_units: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    billable_extra_units: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    unit_price_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    metering_source_note_vi: Mapped[str] = mapped_column(String(240), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )


class SaasInvoice(Base):
    """Per-tenant VND invoice whose PAID state strictly requires verified signed provider event (or 0 VND tier)."""

    __tablename__ = "saas_invoices"
    __table_args__ = (
        CheckConstraint("billing_cycle IN ('MONTHLY', 'YEARLY')", name="ck_saas_invoices_cycle"),
        CheckConstraint("period_end >= period_start", name="ck_saas_invoices_period_order"),
        CheckConstraint("currency = 'VND'", name="ck_saas_invoices_currency_vnd"),
        CheckConstraint(
            "base_amount_vnd >= 0 AND usage_amount_vnd >= 0 AND total_amount_vnd = base_amount_vnd + usage_amount_vnd",
            name="ck_saas_invoices_amounts",
        ),
        CheckConstraint(
            "financial_status IN ('DRAFT', 'ISSUED_AWAITING_PROVIDER', 'PAID_ZERO_TIER', 'PAID_PROVIDER_VERIFIED', 'PAYMENT_FAILED', 'PAST_DUE', 'VOID')",
            name="ck_saas_invoices_status",
        ),
        CheckConstraint(
            "financial_status <> 'PAID_ZERO_TIER' OR total_amount_vnd = 0",
            name="ck_saas_invoices_zero_paid_only",
        ),
        CheckConstraint(
            "financial_status <> 'PAID_PROVIDER_VERIFIED' OR (provider_invoice_ref IS NOT NULL AND webhook_event_id IS NOT NULL)",
            name="ck_saas_invoices_paid_requires_webhook",
        ),
        Index(
            "uq_saas_invoices_provider_ref",
            "provider_code",
            "provider_invoice_ref",
            unique=True,
            postgresql_where=text("provider_invoice_ref IS NOT NULL"),
        ),
        Index("ix_saas_invoices_tenant_issued", "tenant_id", "issued_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    invoice_number: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
    )
    subscription_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tenant_subscriptions.id", ondelete="CASCADE"),
        nullable=False,
    )
    plan_code: Mapped[str] = mapped_column(String(24), nullable=False)
    billing_cycle: Mapped[str] = mapped_column(String(16), nullable=False, default="MONTHLY")
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="VND")
    base_amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    usage_amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    total_amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    financial_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="ISSUED_AWAITING_PROVIDER"
    )
    provider_code: Mapped[str] = mapped_column(String(24), nullable=False, default="UNCONFIGURED")
    provider_invoice_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    webhook_event_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes_vi: Mapped[str | None] = mapped_column(String(400), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class SaasBillingWebhookEvent(Base):
    """Idempotent HMAC-SHA256 verified billing webhook event log preventing replay & duplicate invoicing."""

    __tablename__ = "saas_billing_webhook_events"
    __table_args__ = (
        UniqueConstraint(
            "provider_code",
            "provider_event_id",
            name="uq_saas_webhook_provider_event",
        ),
        CheckConstraint(
            "provider_code IN ('VNPAY_SIGNED', 'STRIPE_SIGNED', 'CUSTOM_HMAC')",
            name="ck_saas_webhook_provider",
        ),
        CheckConstraint(
            "event_type IN ('invoice.paid', 'invoice.payment_failed', 'subscription.canceled', 'subscription.renewed')",
            name="ck_saas_webhook_event_type",
        ),
        CheckConstraint(
            "processing_status IN ('PROCESSED', 'DUPLICATE_IGNORED', 'REJECTED')",
            name="ck_saas_webhook_proc_status",
        ),
        Index("ix_saas_webhook_tenant_received", "tenant_id", "received_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider_code: Mapped[str] = mapped_column(String(24), nullable=False)
    provider_event_id: Mapped[str] = mapped_column(String(120), nullable=False)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    signature_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    processing_status: Mapped[str] = mapped_column(String(24), nullable=False, default="PROCESSED")
    linked_invoice_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("saas_invoices.id", ondelete="SET NULL"),
        nullable=True,
    )
    summary_vi: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )


class TenantBrandDomain(Base):
    """Per-tenant white-label branding configuration and custom domain DNS/TLS verification policy."""

    __tablename__ = "tenant_brand_domains"
    __table_args__ = (
        CheckConstraint(
            "char_length(primary_color_hex) = 7 AND char_length(secondary_color_hex) = 7 AND char_length(accent_color_hex) = 7",
            name="ck_tenant_brand_hex_len",
        ),
        CheckConstraint(
            "domain_status IN ('NOT_CONFIGURED', 'PENDING_DNS_TXT', 'VERIFIED_DOMAIN_POLICY')",
            name="ck_tenant_brand_domain_status",
        ),
        CheckConstraint(
            "tls_policy_mode IN ('MANAGED_TLS_REQUIRED', 'LOCAL_DEV_HTTP')",
            name="ck_tenant_brand_tls_policy",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    brand_display_name: Mapped[str] = mapped_column(
        String(120), nullable=False, default="Retail Decision AI"
    )
    brand_tagline_vi: Mapped[str] = mapped_column(
        String(160), nullable=False, default="Hiểu dữ liệu. Vững quyết định."
    )
    primary_color_hex: Mapped[str] = mapped_column(
        String(7), nullable=False, default="#2457D6", server_default=sa.text("'#2457D6'")
    )
    secondary_color_hex: Mapped[str] = mapped_column(
        String(7), nullable=False, default="#0F766E", server_default=sa.text("'#0F766E'")
    )
    accent_color_hex: Mapped[str] = mapped_column(
        String(7), nullable=False, default="#102A43", server_default=sa.text("'#102A43'")
    )
    logo_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    report_header_footer_vi: Mapped[str | None] = mapped_column(String(200), nullable=True)
    custom_domain: Mapped[str | None] = mapped_column(String(160), nullable=True, unique=True)
    domain_verification_token: Mapped[str | None] = mapped_column(String(96), nullable=True)
    domain_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="NOT_CONFIGURED",
        server_default=sa.text("'NOT_CONFIGURED'"),
    )
    tls_policy_mode: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="MANAGED_TLS_REQUIRED",
        server_default=sa.text("'MANAGED_TLS_REQUIRED'"),
    )
    tls_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa.text("false")
    )
    enforce_brand_on_reports: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=sa.text("true")
    )
    updated_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, server_default=sa.func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )
