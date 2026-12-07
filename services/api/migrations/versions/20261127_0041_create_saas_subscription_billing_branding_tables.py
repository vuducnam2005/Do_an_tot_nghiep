"""Create SAAS-70 3NF tables: saas_plans, tenant_subscriptions, saas_billing_provider_configs, saas_usage_records, saas_invoices, saas_billing_webhook_events, tenant_brand_domains."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261127_0041"
down_revision = "20261127_0040"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "saas_plans",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("plan_code", sa.String(length=24), nullable=False, unique=True),
        sa.Column("plan_name_vi", sa.String(length=120), nullable=False),
        sa.Column("description_vi", sa.String(length=320), nullable=False, server_default=sa.text("''")),
        sa.Column("monthly_price_vnd", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("yearly_price_vnd", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("unit_price_ai_request_vnd", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("unit_price_job_run_vnd", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("unit_price_extra_workspace_vnd", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("unit_price_extra_user_vnd", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("max_workspaces", sa.Integer(), nullable=False, server_default=sa.text("5")),
        sa.Column("max_users", sa.Integer(), nullable=False, server_default=sa.text("50")),
        sa.Column("max_locations", sa.Integer(), nullable=False, server_default=sa.text("20")),
        sa.Column("max_data_sources", sa.Integer(), nullable=False, server_default=sa.text("10")),
        sa.Column("max_knowledge_docs", sa.Integer(), nullable=False, server_default=sa.text("100")),
        sa.Column("max_ai_requests_per_day", sa.Integer(), nullable=False, server_default=sa.text("200")),
        sa.Column("max_jobs_per_day", sa.Integer(), nullable=False, server_default=sa.text("50")),
        sa.Column("sla_uptime_target_pct", sa.Numeric(5, 2), nullable=False, server_default=sa.text("99.50")),
        sa.Column("entitlements_json", sa.Text(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "plan_code IN ('STANDARD_LOCAL', 'FREE', 'PRO', 'ENTERPRISE')",
            name="ck_saas_plans_code",
        ),
        sa.CheckConstraint(
            "monthly_price_vnd >= 0 AND yearly_price_vnd >= 0",
            name="ck_saas_plans_price_nonneg",
        ),
        sa.CheckConstraint(
            "unit_price_ai_request_vnd >= 0 AND unit_price_job_run_vnd >= 0 "
            "AND unit_price_extra_workspace_vnd >= 0 AND unit_price_extra_user_vnd >= 0",
            name="ck_saas_plans_unit_prices_nonneg",
        ),
        sa.CheckConstraint(
            "sla_uptime_target_pct >= 90.00 AND sla_uptime_target_pct <= 100.00",
            name="ck_saas_plans_sla_bounds",
        ),
    )

    op.create_table(
        "tenant_subscriptions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "tenant_id",
            sa.BigInteger(),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "plan_id",
            sa.BigInteger(),
            sa.ForeignKey("saas_plans.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("billing_cycle", sa.String(length=16), nullable=False, server_default=sa.text("'MONTHLY'")),
        sa.Column("status", sa.String(length=24), nullable=False, server_default=sa.text("'ACTIVE'")),
        sa.Column("provider_code", sa.String(length=24), nullable=False, server_default=sa.text("'UNCONFIGURED'")),
        sa.Column("provider_customer_ref", sa.String(length=120), nullable=True),
        sa.Column("provider_subscription_ref", sa.String(length=120), nullable=True),
        sa.Column("current_period_start", sa.Date(), nullable=False),
        sa.Column("current_period_end", sa.Date(), nullable=False),
        sa.Column("cancel_at_period_end", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("canceled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("grace_until", sa.Date(), nullable=True),
        sa.Column("live_billing_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "updated_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("billing_cycle IN ('MONTHLY', 'YEARLY')", name="ck_tenant_sub_cycle"),
        sa.CheckConstraint(
            "status IN ('TRIALING', 'ACTIVE', 'PAST_DUE', 'GRACE_PERIOD', 'CANCELED', 'EXPIRED')",
            name="ck_tenant_sub_status",
        ),
        sa.CheckConstraint(
            "provider_code IN ('UNCONFIGURED', 'VNPAY_SIGNED', 'STRIPE_SIGNED', 'CUSTOM_HMAC')",
            name="ck_tenant_sub_provider",
        ),
        sa.CheckConstraint("current_period_end >= current_period_start", name="ck_tenant_sub_period_order"),
    )
    op.create_index("ix_tenant_sub_status_end", "tenant_subscriptions", ["status", "current_period_end"])

    op.create_table(
        "saas_billing_provider_configs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "tenant_id",
            sa.BigInteger(),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("provider_code", sa.String(length=24), nullable=False, server_default=sa.text("'UNCONFIGURED'")),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("checkout_endpoint_url", sa.String(length=300), nullable=True),
        sa.Column("webhook_secret_ciphertext", sa.Text(), nullable=True),
        sa.Column("webhook_secret_preview", sa.String(length=32), nullable=True),
        sa.Column("live_mode_declared", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("last_webhook_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "provider_code IN ('UNCONFIGURED', 'VNPAY_SIGNED', 'STRIPE_SIGNED', 'CUSTOM_HMAC')",
            name="ck_saas_bpc_provider",
        ),
    )

    op.create_table(
        "saas_usage_records",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "tenant_id",
            sa.BigInteger(),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "subscription_id",
            sa.BigInteger(),
            sa.ForeignKey("tenant_subscriptions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("metric_code", sa.String(length=32), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("included_units", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("observed_units", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("billable_extra_units", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("unit_price_vnd", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("amount_vnd", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("metering_source_note_vi", sa.String(length=240), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint(
            "tenant_id", "metric_code", "period_start", "period_end", name="uq_saas_usage_tenant_metric_period"
        ),
        sa.CheckConstraint(
            "metric_code IN ('AI_REQUESTS', 'BACKGROUND_JOBS', 'WORKSPACES', 'ACTIVE_USERS', 'KNOWLEDGE_DOCS', 'DATA_SOURCES', 'REPORT_EXPORTS')",
            name="ck_saas_usage_metric",
        ),
        sa.CheckConstraint("period_end >= period_start", name="ck_saas_usage_period_order"),
        sa.CheckConstraint(
            "included_units >= 0 AND observed_units >= 0 AND billable_extra_units >= 0 AND unit_price_vnd >= 0 AND amount_vnd >= 0",
            name="ck_saas_usage_nonneg",
        ),
    )
    op.create_index("ix_saas_usage_tenant_period", "saas_usage_records", ["tenant_id", "period_start", "period_end"])

    op.create_table(
        "saas_invoices",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("invoice_number", sa.String(length=40), nullable=False, unique=True),
        sa.Column(
            "tenant_id",
            sa.BigInteger(),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "subscription_id",
            sa.BigInteger(),
            sa.ForeignKey("tenant_subscriptions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("plan_code", sa.String(length=24), nullable=False),
        sa.Column("billing_cycle", sa.String(length=16), nullable=False, server_default=sa.text("'MONTHLY'")),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default=sa.text("'VND'")),
        sa.Column("base_amount_vnd", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("usage_amount_vnd", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column("total_amount_vnd", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "financial_status",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'ISSUED_AWAITING_PROVIDER'"),
        ),
        sa.Column("provider_code", sa.String(length=24), nullable=False, server_default=sa.text("'UNCONFIGURED'")),
        sa.Column("provider_invoice_ref", sa.String(length=120), nullable=True),
        sa.Column("webhook_event_id", sa.String(length=120), nullable=True),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes_vi", sa.String(length=400), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("billing_cycle IN ('MONTHLY', 'YEARLY')", name="ck_saas_invoices_cycle"),
        sa.CheckConstraint("period_end >= period_start", name="ck_saas_invoices_period_order"),
        sa.CheckConstraint("currency = 'VND'", name="ck_saas_invoices_currency_vnd"),
        sa.CheckConstraint(
            "base_amount_vnd >= 0 AND usage_amount_vnd >= 0 AND total_amount_vnd = base_amount_vnd + usage_amount_vnd",
            name="ck_saas_invoices_amounts",
        ),
        sa.CheckConstraint(
            "financial_status IN ('DRAFT', 'ISSUED_AWAITING_PROVIDER', 'PAID_ZERO_TIER', 'PAID_PROVIDER_VERIFIED', 'PAYMENT_FAILED', 'PAST_DUE', 'VOID')",
            name="ck_saas_invoices_status",
        ),
        sa.CheckConstraint(
            "financial_status <> 'PAID_ZERO_TIER' OR total_amount_vnd = 0",
            name="ck_saas_invoices_zero_paid_only",
        ),
        sa.CheckConstraint(
            "financial_status <> 'PAID_PROVIDER_VERIFIED' OR (provider_invoice_ref IS NOT NULL AND webhook_event_id IS NOT NULL)",
            name="ck_saas_invoices_paid_requires_webhook",
        ),
    )
    op.create_index(
        "uq_saas_invoices_provider_ref",
        "saas_invoices",
        ["provider_code", "provider_invoice_ref"],
        unique=True,
        postgresql_where=sa.text("provider_invoice_ref IS NOT NULL"),
    )
    op.create_index("ix_saas_invoices_tenant_issued", "saas_invoices", ["tenant_id", "issued_at"])

    op.create_table(
        "saas_billing_webhook_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "tenant_id",
            sa.BigInteger(),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("provider_code", sa.String(length=24), nullable=False),
        sa.Column("provider_event_id", sa.String(length=120), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("payload_sha256", sa.String(length=64), nullable=False),
        sa.Column("signature_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("processing_status", sa.String(length=24), nullable=False, server_default=sa.text("'PROCESSED'")),
        sa.Column(
            "linked_invoice_id",
            sa.BigInteger(),
            sa.ForeignKey("saas_invoices.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("summary_vi", sa.String(length=300), nullable=False, server_default=sa.text("''")),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("provider_code", "provider_event_id", name="uq_saas_webhook_provider_event"),
        sa.CheckConstraint(
            "provider_code IN ('VNPAY_SIGNED', 'STRIPE_SIGNED', 'CUSTOM_HMAC')",
            name="ck_saas_webhook_provider",
        ),
        sa.CheckConstraint(
            "event_type IN ('invoice.paid', 'invoice.payment_failed', 'subscription.canceled', 'subscription.renewed')",
            name="ck_saas_webhook_event_type",
        ),
        sa.CheckConstraint(
            "processing_status IN ('PROCESSED', 'DUPLICATE_IGNORED', 'REJECTED')",
            name="ck_saas_webhook_proc_status",
        ),
    )
    op.create_index("ix_saas_webhook_tenant_received", "saas_billing_webhook_events", ["tenant_id", "received_at"])

    op.create_table(
        "tenant_brand_domains",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "tenant_id",
            sa.BigInteger(),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "brand_display_name",
            sa.String(length=120),
            nullable=False,
            server_default=sa.text("'Retail Decision AI'"),
        ),
        sa.Column(
            "brand_tagline_vi",
            sa.String(length=160),
            nullable=False,
            server_default=sa.text("'Hiểu dữ liệu. Vững quyết định.'"),
        ),
        sa.Column("primary_color_hex", sa.String(length=7), nullable=False, server_default=sa.text("'#2457D6'")),
        sa.Column("secondary_color_hex", sa.String(length=7), nullable=False, server_default=sa.text("'#0F766E'")),
        sa.Column("accent_color_hex", sa.String(length=7), nullable=False, server_default=sa.text("'#102A43'")),
        sa.Column("logo_url", sa.String(length=300), nullable=True),
        sa.Column("report_header_footer_vi", sa.String(length=200), nullable=True),
        sa.Column("custom_domain", sa.String(length=160), nullable=True, unique=True),
        sa.Column("domain_verification_token", sa.String(length=96), nullable=True),
        sa.Column(
            "domain_status",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'NOT_CONFIGURED'"),
        ),
        sa.Column(
            "tls_policy_mode",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'MANAGED_TLS_REQUIRED'"),
        ),
        sa.Column("tls_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("enforce_brand_on_reports", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "updated_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "char_length(primary_color_hex) = 7 AND char_length(secondary_color_hex) = 7 AND char_length(accent_color_hex) = 7",
            name="ck_tenant_brand_hex_len",
        ),
        sa.CheckConstraint(
            "domain_status IN ('NOT_CONFIGURED', 'PENDING_DNS_TXT', 'VERIFIED_DOMAIN_POLICY')",
            name="ck_tenant_brand_domain_status",
        ),
        sa.CheckConstraint(
            "tls_policy_mode IN ('MANAGED_TLS_REQUIRED', 'LOCAL_DEV_HTTP')",
            name="ck_tenant_brand_tls_policy",
        ),
    )


def downgrade() -> None:
    op.drop_table("tenant_brand_domains")
    op.drop_index("ix_saas_webhook_tenant_received", table_name="saas_billing_webhook_events")
    op.drop_table("saas_billing_webhook_events")
    op.drop_index("ix_saas_invoices_tenant_issued", table_name="saas_invoices")
    op.drop_index("uq_saas_invoices_provider_ref", table_name="saas_invoices")
    op.drop_table("saas_invoices")
    op.drop_index("ix_saas_usage_tenant_period", table_name="saas_usage_records")
    op.drop_table("saas_usage_records")
    op.drop_table("saas_billing_provider_configs")
    op.drop_index("ix_tenant_sub_status_end", table_name="tenant_subscriptions")
    op.drop_table("tenant_subscriptions")
    op.drop_table("saas_plans")
