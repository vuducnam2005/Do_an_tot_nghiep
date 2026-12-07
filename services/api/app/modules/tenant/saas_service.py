"""Business logic for SAAS-70 plans, entitlements, metered VND billing, signed HMAC webhooks, SLA telemetry & white-label brand/domains."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import secrets
from typing import Any, Callable, Iterable
from urllib.parse import urlsplit

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    RolePermissionDeniedError,
    TenantAccessDeniedError,
    TenantConflictError,
    TenantNotFoundError,
    TenantValidationError,
    WebhookAuthError,
)
from app.modules.analytics.models import ReportExportRun
from app.modules.audit.writer import record_central_audit_event_safe
from app.modules.auth.schemas import AuthUserPublic
from app.modules.ops.models import OpsTelemetryRollup
from app.modules.sources.security import (
    decrypt_source_secret,
    encrypt_source_secret,
    mask_secret,
    verify_webhook_hmac_signature,
)
from app.modules.tenant.context import (
    TenantExecutionContext,
    compute_tenant_usage_counts,
    resolve_execution_tenant_context,
)
from app.modules.tenant.models import (
    Tenant,
    TenantQuota,
    TenantResourceBinding,
    TenantWorkspace,
)
from app.modules.tenant.saas_models import (
    SaasBillingProviderConfig,
    SaasBillingWebhookEvent,
    SaasInvoice,
    SaasPlan,
    SaasUsageRecord,
    TenantBrandDomain,
    TenantSubscription,
)
from app.modules.tenant.saas_schemas import (
    BillingProviderConfigPublic,
    BillingWebhookReceiptResponse,
    EffectiveRoleCapabilityItem,
    MeterAndIssueInvoiceRequest,
    PlanCode,
    PlanEntitlementsPublic,
    SaasCapabilitiesResponse,
    SaasInvoicePublic,
    SaasPlanPublic,
    SaasSlaMonitoringSummary,
    SaasSubscriptionPublic,
    SaasUsageLineItem,
    SaasWebhookEventItem,
    SaasWorkspaceResponse,
    SignedBillingWebhookPayload,
    TenantBrandDomainPublic,
    UpdateBillingProviderRequest,
    UpdateBrandDomainRequest,
    UpdateSubscriptionRequest,
    VerifyDomainPolicyRequest,
    validate_public_custom_domain,
)


def _validate_public_web_url(raw_url: str) -> str:
    """Validate optional logo or external checkout URL without hitting external DNS offline while blocking SSRF/local hosts."""
    cleaned = raw_url.strip()
    parsed = urlsplit(cleaned)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise TenantValidationError(
            "Địa chỉ liên kết phải bắt đầu bằng http:// hoặc https:// và có tên miền hợp lệ.",
            error_code="SAAS_INVALID_PUBLIC_URL",
        )
    if parsed.username or parsed.password:
        raise TenantValidationError(
            "Không cho phép chứa thông tin xác thực trong URL.",
            error_code="SAAS_INVALID_PUBLIC_URL",
        )
    try:
        validate_public_custom_domain(parsed.hostname)
    except ValueError as exc:
        raise TenantValidationError(str(exc), error_code="SAAS_INVALID_PUBLIC_URL") from exc
    return cleaned.rstrip("/")

DEFAULT_PLAN_SPECS: tuple[dict[str, Any], ...] = (
    {
        "public_id": "pln_standard_local",
        "plan_code": "STANDARD_LOCAL",
        "plan_name_vi": "Tiêu chuẩn nội bộ",
        "description_vi": "Gói vận hành mặc định cho môi trường nội bộ, mở đầy đủ công cụ phân tích, mô phỏng và báo cáo.",
        "monthly_price_vnd": 0,
        "yearly_price_vnd": 0,
        "unit_price_ai_request_vnd": 0,
        "unit_price_job_run_vnd": 0,
        "unit_price_extra_workspace_vnd": 0,
        "unit_price_extra_user_vnd": 0,
        "max_workspaces": 10,
        "max_users": 200,
        "max_locations": 50,
        "max_data_sources": 30,
        "max_knowledge_docs": 300,
        "max_ai_requests_per_day": 500,
        "max_jobs_per_day": 150,
        "sla_uptime_target_pct": 99.50,
        "entitlements": {
            "custom_branding": True,
            "custom_domain": True,
            "scheduled_reports": True,
            "ai_assistant": True,
            "advanced_forecasting": True,
            "simulation_optimization": True,
            "portability_export": True,
            "cross_org_aggregation": True,
            "max_export_rows": 100000,
        },
    },
    {
        "public_id": "pln_free_starter",
        "plan_code": "FREE",
        "plan_name_vi": "Cơ bản (0 ₫)",
        "description_vi": "Khởi đầu theo dõi doanh thu và tồn kho cốt lõi; giới hạn thương hiệu riêng, tên miền và lịch gửi báo cáo.",
        "monthly_price_vnd": 0,
        "yearly_price_vnd": 0,
        "unit_price_ai_request_vnd": 0,
        "unit_price_job_run_vnd": 0,
        "unit_price_extra_workspace_vnd": 0,
        "unit_price_extra_user_vnd": 0,
        "max_workspaces": 2,
        "max_users": 10,
        "max_locations": 3,
        "max_data_sources": 3,
        "max_knowledge_docs": 25,
        "max_ai_requests_per_day": 50,
        "max_jobs_per_day": 20,
        "sla_uptime_target_pct": 99.00,
        "entitlements": {
            "custom_branding": False,
            "custom_domain": False,
            "scheduled_reports": False,
            "ai_assistant": True,
            "advanced_forecasting": False,
            "simulation_optimization": False,
            "portability_export": True,
            "cross_org_aggregation": False,
            "max_export_rows": 5000,
        },
    },
    {
        "public_id": "pln_pro_growth",
        "plan_code": "PRO",
        "plan_name_vi": "Chuyên nghiệp",
        "description_vi": "Dành cho chuỗi bán lẻ đa điểm bán với dự báo nâng cao, mô phỏng phương án, thương hiệu riêng và định mức mở rộng.",
        "monthly_price_vnd": 1490000,
        "yearly_price_vnd": 14900000,
        "unit_price_ai_request_vnd": 500,
        "unit_price_job_run_vnd": 1000,
        "unit_price_extra_workspace_vnd": 150000,
        "unit_price_extra_user_vnd": 50000,
        "max_workspaces": 10,
        "max_users": 100,
        "max_locations": 30,
        "max_data_sources": 25,
        "max_knowledge_docs": 250,
        "max_ai_requests_per_day": 500,
        "max_jobs_per_day": 120,
        "sla_uptime_target_pct": 99.50,
        "entitlements": {
            "custom_branding": True,
            "custom_domain": True,
            "scheduled_reports": True,
            "ai_assistant": True,
            "advanced_forecasting": True,
            "simulation_optimization": True,
            "portability_export": True,
            "cross_org_aggregation": True,
            "max_export_rows": 50000,
        },
    },
    {
        "public_id": "pln_enterprise_scale",
        "plan_code": "ENTERPRISE",
        "plan_name_vi": "Doanh nghiệp",
        "description_vi": "Quy mô đa công ty với định mức lớn, tên miền riêng, cam kết mức độ sẵn sàng 99,90% và tổng hợp liên đơn vị.",
        "monthly_price_vnd": 4990000,
        "yearly_price_vnd": 49900000,
        "unit_price_ai_request_vnd": 300,
        "unit_price_job_run_vnd": 700,
        "unit_price_extra_workspace_vnd": 100000,
        "unit_price_extra_user_vnd": 40000,
        "max_workspaces": 50,
        "max_users": 1000,
        "max_locations": 250,
        "max_data_sources": 100,
        "max_knowledge_docs": 1500,
        "max_ai_requests_per_day": 5000,
        "max_jobs_per_day": 1000,
        "sla_uptime_target_pct": 99.90,
        "entitlements": {
            "custom_branding": True,
            "custom_domain": True,
            "scheduled_reports": True,
            "ai_assistant": True,
            "advanced_forecasting": True,
            "simulation_optimization": True,
            "portability_export": True,
            "cross_org_aggregation": True,
            "max_export_rows": 250000,
        },
    },
)

DnsTxtLookupFn = Callable[[str], list[str]]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _current_billing_period(today: date | None = None) -> tuple[date, date]:
    d = today or _utc_now().date()
    start = d.replace(day=1)
    if start.month == 12:
        next_month = start.replace(year=start.year + 1, month=1, day=1)
    else:
        next_month = start.replace(month=start.month + 1, day=1)
    return start, next_month - timedelta(days=1)


def _parse_entitlements(raw_json: str) -> PlanEntitlementsPublic:
    try:
        parsed = json.loads(raw_json or "{}")
    except json.JSONDecodeError:
        parsed = {}
    return PlanEntitlementsPublic(
        custom_branding=bool(parsed.get("custom_branding", False)),
        custom_domain=bool(parsed.get("custom_domain", False)),
        scheduled_reports=bool(parsed.get("scheduled_reports", False)),
        ai_assistant=bool(parsed.get("ai_assistant", True)),
        advanced_forecasting=bool(parsed.get("advanced_forecasting", False)),
        simulation_optimization=bool(parsed.get("simulation_optimization", False)),
        portability_export=bool(parsed.get("portability_export", True)),
        cross_org_aggregation=bool(parsed.get("cross_org_aggregation", False)),
        max_export_rows=max(100, int(parsed.get("max_export_rows", 5000))),
    )


def _serialize_plan(row: SaasPlan) -> SaasPlanPublic:
    return SaasPlanPublic(
        plan_id=row.public_id,
        plan_code=row.plan_code,  # type: ignore[arg-type]
        plan_name_vi=row.plan_name_vi,
        description_vi=row.description_vi,
        monthly_price_vnd=int(row.monthly_price_vnd),
        yearly_price_vnd=int(row.yearly_price_vnd),
        unit_price_ai_request_vnd=int(row.unit_price_ai_request_vnd),
        unit_price_job_run_vnd=int(row.unit_price_job_run_vnd),
        unit_price_extra_workspace_vnd=int(row.unit_price_extra_workspace_vnd),
        unit_price_extra_user_vnd=int(row.unit_price_extra_user_vnd),
        max_workspaces=int(row.max_workspaces),
        max_users=int(row.max_users),
        max_locations=int(row.max_locations),
        max_data_sources=int(row.max_data_sources),
        max_knowledge_docs=int(row.max_knowledge_docs),
        max_ai_requests_per_day=int(row.max_ai_requests_per_day),
        max_jobs_per_day=int(row.max_jobs_per_day),
        sla_uptime_target_pct=float(row.sla_uptime_target_pct),
        entitlements=_parse_entitlements(row.entitlements_json),
    )


def ensure_saas_plans_in_tx(session: Session) -> dict[str, SaasPlan]:
    """Idempotently seed standard SAAS-70 plan rows inside current transaction."""
    existing = {p.plan_code: p for p in session.scalars(select(SaasPlan))}
    if len(existing) < len(DEFAULT_PLAN_SPECS):
        session.execute(
            text("SELECT pg_advisory_xact_lock(:key)"),
            {"key": 70_041_001},
        )
        existing = {p.plan_code: p for p in session.scalars(select(SaasPlan))}
        for spec in DEFAULT_PLAN_SPECS:
            code = str(spec["plan_code"])
            if code in existing:
                continue
            plan = SaasPlan(
                public_id=str(spec["public_id"]),
                plan_code=code,
                plan_name_vi=str(spec["plan_name_vi"]),
                description_vi=str(spec["description_vi"]),
                monthly_price_vnd=int(spec["monthly_price_vnd"]),
                yearly_price_vnd=int(spec["yearly_price_vnd"]),
                unit_price_ai_request_vnd=int(spec["unit_price_ai_request_vnd"]),
                unit_price_job_run_vnd=int(spec["unit_price_job_run_vnd"]),
                unit_price_extra_workspace_vnd=int(spec["unit_price_extra_workspace_vnd"]),
                unit_price_extra_user_vnd=int(spec["unit_price_extra_user_vnd"]),
                max_workspaces=int(spec["max_workspaces"]),
                max_users=int(spec["max_users"]),
                max_locations=int(spec["max_locations"]),
                max_data_sources=int(spec["max_data_sources"]),
                max_knowledge_docs=int(spec["max_knowledge_docs"]),
                max_ai_requests_per_day=int(spec["max_ai_requests_per_day"]),
                max_jobs_per_day=int(spec["max_jobs_per_day"]),
                sla_uptime_target_pct=spec["sla_uptime_target_pct"],
                entitlements_json=json.dumps(spec["entitlements"], ensure_ascii=False),
                is_active=True,
            )
            session.add(plan)
            existing[code] = plan
        session.flush()
    return existing


def ensure_tenant_saas_bootstrap_in_tx(
    session: Session,
    *,
    tenant: Tenant,
) -> tuple[SaasPlan, TenantSubscription, SaasBillingProviderConfig, TenantBrandDomain]:
    """Lazily initialize subscription, provider config (UNCONFIGURED), and brand/domain row for a tenant."""
    plans = ensure_saas_plans_in_tx(session)
    sub = session.scalar(
        select(TenantSubscription).where(TenantSubscription.tenant_id == tenant.id)
    )
    if sub is None:
        session.execute(
            text("SELECT pg_advisory_xact_lock(:key)"),
            {"key": 70_041_100 + int(tenant.id)},
        )
        sub = session.scalar(
            select(TenantSubscription).where(TenantSubscription.tenant_id == tenant.id)
        )
        if sub is None:
            target_plan = plans.get(tenant.tier) or plans["STANDARD_LOCAL"]
            p_start, p_end = _current_billing_period()
            sub = TenantSubscription(
                public_id=_gen_id("sub"),
                tenant_id=tenant.id,
                plan_id=target_plan.id,
                billing_cycle="MONTHLY",
                status="ACTIVE",
                provider_code="UNCONFIGURED",
                current_period_start=p_start,
                current_period_end=p_end,
                cancel_at_period_end=False,
                live_billing_verified=False,
            )
            session.add(sub)
            session.flush()

    plan = next((p for p in plans.values() if p.id == sub.plan_id), None) or plans["STANDARD_LOCAL"]

    bpc = session.scalar(
        select(SaasBillingProviderConfig).where(SaasBillingProviderConfig.tenant_id == tenant.id)
    )
    if bpc is None:
        bpc = SaasBillingProviderConfig(
            public_id=_gen_id("bpc"),
            tenant_id=tenant.id,
            provider_code="UNCONFIGURED",
            is_enabled=False,
            live_mode_declared=False,
        )
        session.add(bpc)
        session.flush()

    brand = session.scalar(
        select(TenantBrandDomain).where(TenantBrandDomain.tenant_id == tenant.id)
    )
    if brand is None:
        brand = TenantBrandDomain(
            public_id=_gen_id("brd"),
            tenant_id=tenant.id,
            brand_display_name="Retail Decision AI",
            brand_tagline_vi="Hiểu dữ liệu. Vững quyết định.",
            primary_color_hex="#2457D6",
            secondary_color_hex="#0F766E",
            accent_color_hex="#102A43",
            domain_status="NOT_CONFIGURED",
            tls_policy_mode="MANAGED_TLS_REQUIRED",
            tls_verified=False,
            enforce_brand_on_reports=True,
        )
        session.add(brand)
        session.flush()

    return plan, sub, bpc, brand


def get_effective_tenant_entitlements(
    session: Session,
    *,
    tenant_db_id: int,
) -> tuple[SaasPlan, PlanEntitlementsPublic, TenantBrandDomain]:
    """Resolve current plan, entitlements, and brand domain for a tenant."""
    tenant = session.get(Tenant, tenant_db_id)
    if tenant is None:
        raise TenantNotFoundError()
    plan, _sub, _bpc, brand = ensure_tenant_saas_bootstrap_in_tx(session, tenant=tenant)
    return plan, _parse_entitlements(plan.entitlements_json), brand


def assert_tenant_entitlement(
    session: Session,
    *,
    tenant_ctx: TenantExecutionContext | None,
    feature_key: str,
    feature_label_vi: str,
) -> PlanEntitlementsPublic | None:
    """Fail closed with HTTP 403 TENANT_ENTITLEMENT_REQUIRED if tenant plan lacks the requested capability."""
    if tenant_ctx is None:
        return None
    plan, entitlements, _brand = get_effective_tenant_entitlements(
        session,
        tenant_db_id=tenant_ctx.tenant_db_id,
    )
    allowed = bool(getattr(entitlements, feature_key, False))
    if not allowed:
        raise TenantAccessDeniedError(
            f"Gói '{plan.plan_name_vi}' chưa mở khóa tính năng: {feature_label_vi}.",
            error_code="TENANT_ENTITLEMENT_REQUIRED",
        )
    return entitlements


def _serialize_subscription(
    sub: TenantSubscription,
    *,
    tenant: Tenant,
    plan: SaasPlan,
) -> SaasSubscriptionPublic:
    if sub.live_billing_verified:
        truth_vi = "Đã nhận sự kiện xác nhận thanh toán có chữ ký từ cổng thu hộ."
    elif plan.monthly_price_vnd == 0 and plan.yearly_price_vnd == 0:
        truth_vi = "Gói chi phí 0 ₫ không phát sinh giao dịch thu tiền trực tuyến."
    elif sub.provider_code == "UNCONFIGURED":
        truth_vi = "Chưa cấu hình cổng thanh toán trực tuyến; hóa đơn giữ trạng thái chờ xác nhận, không tự thu tiền."
    else:
        truth_vi = "Đã khai báo cấu hình cổng thanh toán; chờ sự kiện xác thực chữ ký cho kỳ hiện tại."
    return SaasSubscriptionPublic(
        subscription_id=sub.public_id,
        tenant_id=tenant.public_id,
        plan_code=plan.plan_code,  # type: ignore[arg-type]
        plan_name_vi=plan.plan_name_vi,
        billing_cycle=sub.billing_cycle,  # type: ignore[arg-type]
        status=sub.status,  # type: ignore[arg-type]
        provider_code=sub.provider_code,  # type: ignore[arg-type]
        current_period_start=sub.current_period_start,
        current_period_end=sub.current_period_end,
        cancel_at_period_end=bool(sub.cancel_at_period_end),
        canceled_at=sub.canceled_at,
        grace_until=sub.grace_until,
        live_billing_verified=bool(sub.live_billing_verified),
        billing_truth_note_vi=truth_vi,
        updated_at=sub.updated_at,
    )


def _serialize_provider_config(
    bpc: SaasBillingProviderConfig,
    *,
    tenant: Tenant,
    live_billing_verified: bool,
) -> BillingProviderConfigPublic:
    secret_ok = bool(bpc.webhook_secret_ciphertext and bpc.webhook_secret_ciphertext.strip())
    if not bpc.is_enabled or bpc.provider_code == "UNCONFIGURED":
        disclosure = "Cổng thanh toán chưa kích hoạt; hệ thống không tự thu phí và không tự xác nhận thanh toán khi chưa có đối soát."
    elif live_billing_verified:
        disclosure = "Cổng ký xác thực đã tiếp nhận ít nhất 1 sự kiện hợp lệ cho tổ chức này."
    else:
        disclosure = "Đã cấu hình khóa ký xác thực cục bộ, chưa phát sinh giao dịch thanh toán thực tế trên cổng ngoài."
    return BillingProviderConfigPublic(
        config_id=bpc.public_id,
        tenant_id=tenant.public_id,
        provider_code=bpc.provider_code,  # type: ignore[arg-type]
        is_enabled=bool(bpc.is_enabled),
        checkout_endpoint_url=bpc.checkout_endpoint_url,
        secret_configured=secret_ok,
        webhook_secret_preview=bpc.webhook_secret_preview if secret_ok else None,
        live_mode_declared=bool(bpc.live_mode_declared),
        live_billing_verified=bool(live_billing_verified),
        webhook_intake_path=f"/api/v1/billing/webhooks/{tenant.public_id}/{bpc.provider_code}",
        last_webhook_verified_at=bpc.last_webhook_verified_at,
        honesty_disclosure_vi=disclosure,
        updated_at=bpc.updated_at,
    )


def _serialize_brand_domain(
    brand: TenantBrandDomain,
    *,
    tenant: Tenant,
) -> TenantBrandDomainPublic:
    if brand.domain_status == "NOT_CONFIGURED" or not brand.custom_domain:
        note = "Đang sử dụng địa chỉ vận hành mặc định của hệ thống."
    elif brand.tls_verified:
        note = "Tên miền tùy chỉnh và chính sách chứng chỉ đã được xác minh."
    else:
        note = (
            "Đã cấu hình tên miền và tạo mã bản ghi DNS TXT; chứng chỉ đường truyền trực tuyến chưa được "
            "cấp phát tự động tại môi trường cục bộ."
        )
    return TenantBrandDomainPublic(
        brand_id=brand.public_id,
        tenant_id=tenant.public_id,
        brand_display_name=brand.brand_display_name,
        brand_tagline_vi=brand.brand_tagline_vi,
        primary_color_hex=brand.primary_color_hex,
        secondary_color_hex=brand.secondary_color_hex,
        accent_color_hex=brand.accent_color_hex,
        logo_url=brand.logo_url,
        report_header_footer_vi=brand.report_header_footer_vi,
        custom_domain=brand.custom_domain,
        domain_verification_token=brand.domain_verification_token,
        domain_status=brand.domain_status,  # type: ignore[arg-type]
        tls_policy_mode=brand.tls_policy_mode,  # type: ignore[arg-type]
        tls_verified=bool(brand.tls_verified),
        enforce_brand_on_reports=bool(brand.enforce_brand_on_reports),
        domain_honesty_note_vi=note,
        updated_at=brand.updated_at,
    )


def _serialize_invoice(
    inv: SaasInvoice,
    *,
    tenant_public_id: str,
) -> SaasInvoicePublic:
    return SaasInvoicePublic(
        invoice_id=inv.public_id,
        invoice_number=inv.invoice_number,
        tenant_id=tenant_public_id,
        plan_code=inv.plan_code,  # type: ignore[arg-type]
        billing_cycle=inv.billing_cycle,  # type: ignore[arg-type]
        period_start=inv.period_start,
        period_end=inv.period_end,
        currency="VND",
        base_amount_vnd=int(inv.base_amount_vnd),
        usage_amount_vnd=int(inv.usage_amount_vnd),
        total_amount_vnd=int(inv.total_amount_vnd),
        financial_status=inv.financial_status,  # type: ignore[arg-type]
        provider_code=inv.provider_code,  # type: ignore[arg-type]
        provider_invoice_ref=inv.provider_invoice_ref,
        webhook_event_id=inv.webhook_event_id,
        issued_at=inv.issued_at,
        paid_at=inv.paid_at,
        notes_vi=inv.notes_vi,
    )


def _compute_period_usage_lines(
    session: Session,
    *,
    tenant: Tenant,
    plan: SaasPlan,
    period_start: date,
    period_end: date,
) -> list[SaasUsageLineItem]:
    """Compute real observed metrics from PostgreSQL records without fabrication."""
    counts = compute_tenant_usage_counts(
        session,
        tenant_id=tenant.id,
        tenant_code=tenant.tenant_code,
    )
    start_dt = datetime(period_start.year, period_start.month, period_start.day, tzinfo=timezone.utc)
    end_dt = datetime(period_end.year, period_end.month, period_end.day, 23, 59, 59, 999999, tzinfo=timezone.utc)

    ai_period = int(
        session.scalar(
            select(func.count(TenantResourceBinding.id)).where(
                TenantResourceBinding.tenant_id == tenant.id,
                TenantResourceBinding.resource_type == "AI_CACHE_NS",
                TenantResourceBinding.resource_ref_id.like("req:%"),
                TenantResourceBinding.created_at >= start_dt,
                TenantResourceBinding.created_at <= end_dt,
            )
        )
        or 0
    )
    jobs_period = int(
        session.scalar(
            select(func.count(TenantResourceBinding.id)).where(
                TenantResourceBinding.tenant_id == tenant.id,
                TenantResourceBinding.resource_type == "JOB",
                TenantResourceBinding.created_at >= start_dt,
                TenantResourceBinding.created_at <= end_dt,
            )
        )
        or 0
    )

    ws_namespaces = sorted(
        {
            ns
            for ns in session.scalars(
                select(TenantWorkspace.bound_source_namespace).where(
                    TenantWorkspace.tenant_id == tenant.id,
                    TenantWorkspace.status == "ACTIVE",
                )
            )
            if ns
        }
    )
    report_exports_period = (
        int(
            session.scalar(
                select(func.count(ReportExportRun.id)).where(
                    ReportExportRun.source_namespace.in_(ws_namespaces),
                    ReportExportRun.created_at >= start_dt,
                    ReportExportRun.created_at <= end_dt,
                )
            )
            or 0
        )
        if ws_namespaces
        else 0
    )

    specs: list[tuple[str, str, str, int, int, int, str]] = [
        (
            "WORKSPACES",
            "Không gian làm việc hoạt động",
            "không gian",
            int(plan.max_workspaces),
            int(counts["workspaces_count"]),
            int(plan.unit_price_extra_workspace_vnd),
            "Đếm trực tiếp không gian làm việc đang hoạt động thuộc tổ chức.",
        ),
        (
            "ACTIVE_USERS",
            "Thành viên đang hoạt động",
            "thành viên",
            int(plan.max_users),
            int(counts["users_count"]),
            int(plan.unit_price_extra_user_vnd),
            "Đếm trực tiếp tư cách thành viên đang hiệu lực của tổ chức.",
        ),
        (
            "AI_REQUESTS",
            "Lượt sử dụng trợ lý phân tích trong kỳ",
            "lượt",
            int(plan.max_ai_requests_per_day),
            ai_period,
            int(plan.unit_price_ai_request_vnd),
            "Đếm từ nhật ký ghi nhận truy vấn trợ lý thuộc tổ chức trong kỳ.",
        ),
        (
            "BACKGROUND_JOBS",
            "Tác vụ nền phát sinh trong kỳ",
            "tác vụ",
            int(plan.max_jobs_per_day),
            jobs_period,
            int(plan.unit_price_job_run_vnd),
            "Đếm từ các tác vụ nền đã gắn quyền sở hữu tổ chức trong kỳ.",
        ),
        (
            "DATA_SOURCES",
            "Nguồn kết nối dữ liệu",
            "nguồn",
            int(plan.max_data_sources),
            int(counts["data_sources_count"]),
            0,
            "Số nguồn dữ liệu hiện có trong tổ chức (thuộc định mức gói).",
        ),
        (
            "KNOWLEDGE_DOCS",
            "Tài liệu tri thức nội bộ",
            "tài liệu",
            int(plan.max_knowledge_docs),
            int(counts["knowledge_docs_count"]),
            0,
            "Số tài liệu quy chuẩn thuộc sở hữu tổ chức.",
        ),
        (
            "REPORT_EXPORTS",
            "Lượt kết xuất báo cáo trong kỳ",
            "lượt",
            int(_parse_entitlements(plan.entitlements_json).max_export_rows),
            report_exports_period,
            0,
            "Số lượt kết xuất báo cáo từ kho dữ liệu gắn với các không gian của tổ chức.",
        ),
    ]

    lines: list[SaasUsageLineItem] = []
    for code, label_vi, unit_vi, inc, obs, u_price, note in specs:
        extra = max(0, obs - inc)
        amount = extra * max(0, u_price)
        lines.append(
            SaasUsageLineItem(
                metric_code=code,
                metric_label_vi=label_vi,
                unit_label_vi=unit_vi,
                included_units=inc,
                observed_units=obs,
                billable_extra_units=extra,
                unit_price_vnd=u_price,
                amount_vnd=amount,
                metering_source_note_vi=note,
            )
        )
    return lines


def _build_sla_monitoring_summary(
    session: Session,
    *,
    tenant_id: int,
    target_uptime_pct: float,
) -> SaasSlaMonitoringSummary:
    """Measure genuine service-level availability & latency from OpsTelemetryRollup for tenant namespaces."""
    ws_namespaces = sorted(
        {
            ns
            for ns in session.scalars(
                select(TenantWorkspace.bound_source_namespace).where(
                    TenantWorkspace.tenant_id == tenant_id,
                    TenantWorkspace.status == "ACTIVE",
                )
            )
            if ns
        }
    )
    rollups = (
        list(
            session.scalars(
                select(OpsTelemetryRollup)
                .where(OpsTelemetryRollup.source_namespace.in_(ws_namespaces))
                .order_by(OpsTelemetryRollup.recorded_at.desc(), OpsTelemetryRollup.id.desc())
                .limit(50)
            )
        )
        if ws_namespaces
        else []
    )
    total_req = sum(int(r.request_count) for r in rollups)
    total_5xx = sum(int(r.server_5xx_count) for r in rollups)
    if total_req <= 0:
        return SaasSlaMonitoringSummary(
            target_uptime_pct=target_uptime_pct,
            observed_uptime_pct=None,
            avg_latency_p95_ms=None,
            sample_rollups_count=len(rollups),
            total_requests_observed=0,
            total_5xx_observed=0,
            sla_status="INSUFFICIENT_TELEMETRY",
            sla_note_vi="Chưa có đủ bản ghi đo lường vận hành để đối chiếu cam kết mức độ sẵn sàng.",
        )

    observed_uptime = round(((total_req - total_5xx) / total_req) * 100.0, 3)
    avg_p95 = round(sum(float(r.latency_p95_ms) for r in rollups) / len(rollups), 2)
    meets = observed_uptime >= target_uptime_pct
    return SaasSlaMonitoringSummary(
        target_uptime_pct=target_uptime_pct,
        observed_uptime_pct=observed_uptime,
        avg_latency_p95_ms=avg_p95,
        sample_rollups_count=len(rollups),
        total_requests_observed=total_req,
        total_5xx_observed=total_5xx,
        sla_status="MEETS_TARGET" if meets else "BELOW_TARGET",
        sla_note_vi=(
            f"Đo từ {len(rollups)} bản ghi tổng hợp vận hành thật: {observed_uptime:.3f}% thành công không lỗi hệ thống (mục tiêu {target_uptime_pct:.2f}%)."
        ),
    )


def get_saas_plans(session: Session) -> list[SaasPlanPublic]:
    plans = ensure_saas_plans_in_tx(session)
    order = {"STANDARD_LOCAL": 0, "FREE": 1, "PRO": 2, "ENTERPRISE": 3}
    sorted_plans = sorted(plans.values(), key=lambda p: order.get(p.plan_code, 9))
    return [_serialize_plan(p) for p in sorted_plans]


def get_saas_capabilities(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> SaasCapabilitiesResponse:
    """Return non-secret role + tenant entitlement capabilities & active branding for /dashboard & AppShell."""
    exec_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
        allow_suspended=True,
    )
    assert exec_ctx is not None
    tenant = session.get(Tenant, exec_ctx.tenant_db_id)
    workspace = session.get(TenantWorkspace, exec_ctx.workspace_db_id)
    if tenant is None or workspace is None:
        raise TenantNotFoundError()

    plan, sub, _bpc, brand = ensure_tenant_saas_bootstrap_in_tx(session, tenant=tenant)
    ent = _parse_entitlements(plan.entitlements_json)
    perms = set(current_user.permissions or ())

    cap_defs: list[tuple[str, str, bool, str]] = [
        (
            "analytics_core",
            "Phân tích doanh thu & đơn hàng",
            "analytics:view" in perms,
            "Vai trò hiện tại không có quyền xem phân tích.",
        ),
        (
            "scheduled_reports",
            "Xuất báo cáo mở rộng & lịch gửi",
            ent.scheduled_reports and ("reports:manage" in perms or "analytics:view" in perms),
            (
                f"Gói '{plan.plan_name_vi}' chưa bao gồm xuất báo cáo nâng cao."
                if not ent.scheduled_reports
                else "Vai trò hiện tại chỉ có quyền xem, chưa có quyền lập lịch báo cáo."
            ),
        ),
        (
            "ai_assistant",
            "Trợ lý phân tích số liệu thông minh",
            ent.ai_assistant and "assistant:use" in perms,
            (
                f"Gói '{plan.plan_name_vi}' chưa mở trợ lý phân tích."
                if not ent.ai_assistant
                else "Vai trò hiện tại không có quyền dùng trợ lý phân tích."
            ),
        ),
        (
            "simulation_optimization",
            "Mô phỏng phương án & tối ưu ngân sách",
            ent.simulation_optimization and "scenarios:simulate" in perms,
            (
                f"Gói '{plan.plan_name_vi}' chưa mở mô phỏng tối ưu nâng cao."
                if not ent.simulation_optimization
                else "Vai trò hiện tại chưa có quyền chạy mô phỏng phương án."
            ),
        ),
        (
            "custom_branding",
            "Thương hiệu & tiêu đề báo cáo riêng",
            ent.custom_branding and ("saas:manage" in perms or bool(current_user.is_admin)),
            (
                f"Gói '{plan.plan_name_vi}' sử dụng nhận diện chuẩn mặc định."
                if not ent.custom_branding
                else "Chỉ quản trị viên gói dịch vụ (saas:manage) mới được chỉnh cấu hình thương hiệu."
            ),
        ),
        (
            "cross_org_aggregation",
            "Tổng hợp liên đơn vị tổ chức",
            ent.cross_org_aggregation and exec_ctx.can_cross_org_aggregate,
            (
                f"Gói '{plan.plan_name_vi}' chưa mở tổng hợp liên đơn vị."
                if not ent.cross_org_aggregation
                else "Tài khoản chưa được cấp quyền xem tổng hợp liên tổ chức."
            ),
        ),
    ]
    role_caps = [
        EffectiveRoleCapabilityItem(
            capability_key=k,
            label_vi=lbl,
            allowed=ok,
            blocked_reason_vi=None if ok else reason,
        )
        for k, lbl, ok, reason in cap_defs
    ]

    custom_brand_active = bool(
        ent.custom_branding
        and (
            brand.brand_display_name != "Retail Decision AI"
            or brand.primary_color_hex != "#2457D6"
            or brand.custom_domain is not None
        )
    )
    return SaasCapabilitiesResponse(
        tenant_id=tenant.public_id,
        tenant_name=tenant.tenant_name,
        workspace_id=workspace.public_id,
        workspace_name=workspace.workspace_name,
        plan_code=plan.plan_code,  # type: ignore[arg-type]
        plan_name_vi=plan.plan_name_vi,
        subscription_status=sub.status,  # type: ignore[arg-type]
        user_role=current_user.role,
        entitlements=ent,
        role_capabilities=role_caps,
        brand_display_name=brand.brand_display_name if ent.custom_branding else "Retail Decision AI",
        brand_tagline_vi=brand.brand_tagline_vi if ent.custom_branding else "Hiểu dữ liệu. Vững quyết định.",
        primary_color_hex=brand.primary_color_hex if ent.custom_branding else "#2457D6",
        secondary_color_hex=brand.secondary_color_hex if ent.custom_branding else "#0F766E",
        accent_color_hex=brand.accent_color_hex if ent.custom_branding else "#102A43",
        logo_url=brand.logo_url if ent.custom_branding else None,
        report_header_footer_vi=brand.report_header_footer_vi if ent.custom_branding else None,
        custom_domain=brand.custom_domain if ent.custom_domain else None,
        domain_status=brand.domain_status if ent.custom_domain else "NOT_CONFIGURED",  # type: ignore[arg-type]
        custom_branding_active=custom_brand_active,
    )


def get_saas_workspace(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> SaasWorkspaceResponse:
    if "saas:view" not in current_user.permissions:
        raise RolePermissionDeniedError()
    exec_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
        allow_suspended=True,
    )
    assert exec_ctx is not None
    tenant = session.get(Tenant, exec_ctx.tenant_db_id)
    if tenant is None:
        raise TenantNotFoundError()

    plan, sub, bpc, brand = ensure_tenant_saas_bootstrap_in_tx(session, tenant=tenant)
    usage_lines = _compute_period_usage_lines(
        session,
        tenant=tenant,
        plan=plan,
        period_start=sub.current_period_start,
        period_end=sub.current_period_end,
    )
    est_base = int(plan.yearly_price_vnd if sub.billing_cycle == "YEARLY" else plan.monthly_price_vnd)
    est_usage = sum(item.amount_vnd for item in usage_lines)

    inv_rows = list(
        session.scalars(
            select(SaasInvoice)
            .where(SaasInvoice.tenant_id == tenant.id)
            .order_by(SaasInvoice.issued_at.desc(), SaasInvoice.id.desc())
            .limit(20)
        )
    )
    wh_rows = list(
        session.scalars(
            select(SaasBillingWebhookEvent)
            .where(SaasBillingWebhookEvent.tenant_id == tenant.id)
            .order_by(SaasBillingWebhookEvent.received_at.desc(), SaasBillingWebhookEvent.id.desc())
            .limit(25)
        )
    )
    inv_id_map = {row.id: row.public_id for row in inv_rows}
    if wh_rows:
        missing_inv_ids = {w.linked_invoice_id for w in wh_rows if w.linked_invoice_id and w.linked_invoice_id not in inv_id_map}
        if missing_inv_ids:
            for extra_inv in session.scalars(select(SaasInvoice).where(SaasInvoice.id.in_(missing_inv_ids))):
                inv_id_map[extra_inv.id] = extra_inv.public_id

    sla = _build_sla_monitoring_summary(
        session,
        tenant_id=tenant.id,
        target_uptime_pct=float(plan.sla_uptime_target_pct),
    )

    return SaasWorkspaceResponse(
        tenant_id=tenant.public_id,
        tenant_name=tenant.tenant_name,
        can_manage_saas=("saas:manage" in current_user.permissions or bool(current_user.is_admin)),
        plans=get_saas_plans(session),
        subscription=_serialize_subscription(sub, tenant=tenant, plan=plan),
        entitlements=_parse_entitlements(plan.entitlements_json),
        billing_provider=_serialize_provider_config(
            bpc,
            tenant=tenant,
            live_billing_verified=bool(sub.live_billing_verified),
        ),
        usage_period_start=sub.current_period_start,
        usage_period_end=sub.current_period_end,
        usage_lines=usage_lines,
        estimated_base_vnd=est_base,
        estimated_usage_vnd=est_usage,
        estimated_total_vnd=est_base + est_usage,
        invoices=[_serialize_invoice(r, tenant_public_id=tenant.public_id) for r in inv_rows],
        webhook_events=[
            SaasWebhookEventItem(
                event_log_id=w.public_id,
                provider_code=w.provider_code,  # type: ignore[arg-type]
                provider_event_id=w.provider_event_id,
                event_type=w.event_type,  # type: ignore[arg-type]
                payload_sha256=w.payload_sha256,
                signature_verified=bool(w.signature_verified),
                processing_status=w.processing_status,  # type: ignore[arg-type]
                linked_invoice_id=inv_id_map.get(w.linked_invoice_id) if w.linked_invoice_id else None,
                summary_vi=w.summary_vi,
                received_at=w.received_at,
            )
            for w in wh_rows
        ],
        brand_domain=_serialize_brand_domain(brand, tenant=tenant),
        sla_monitoring=sla,
    )


def _sync_tenant_quota_to_plan(
    session: Session,
    *,
    tenant: Tenant,
    plan: SaasPlan,
    actor_user_id: int,
) -> None:
    tenant.tier = plan.plan_code
    tenant.updated_at = _utc_now()
    quota = session.get(TenantQuota, tenant.id)
    if quota is None:
        quota = TenantQuota(tenant_id=tenant.id)
        session.add(quota)
    quota.max_workspaces = int(plan.max_workspaces)
    quota.max_users = int(plan.max_users)
    quota.max_locations = int(plan.max_locations)
    quota.max_data_sources = int(plan.max_data_sources)
    quota.max_knowledge_docs = int(plan.max_knowledge_docs)
    quota.max_ai_requests_per_day = int(plan.max_ai_requests_per_day)
    quota.max_jobs_per_day = int(plan.max_jobs_per_day)
    quota.updated_by_user_id = actor_user_id
    quota.updated_at = _utc_now()
    session.flush()


def _issue_invoice_for_period_in_tx(
    session: Session,
    *,
    tenant: Tenant,
    sub: TenantSubscription,
    plan: SaasPlan,
    usage_lines: Iterable[SaasUsageLineItem],
    notes_vi: str | None = None,
) -> SaasInvoice:
    now = _utc_now()
    line_list = list(usage_lines)
    for line in line_list:
        existing_u = session.scalar(
            select(SaasUsageRecord).where(
                SaasUsageRecord.tenant_id == tenant.id,
                SaasUsageRecord.metric_code == line.metric_code,
                SaasUsageRecord.period_start == sub.current_period_start,
                SaasUsageRecord.period_end == sub.current_period_end,
            )
        )
        if existing_u is None:
            session.add(
                SaasUsageRecord(
                    public_id=_gen_id("usg"),
                    tenant_id=tenant.id,
                    subscription_id=sub.id,
                    metric_code=line.metric_code,
                    period_start=sub.current_period_start,
                    period_end=sub.current_period_end,
                    included_units=line.included_units,
                    observed_units=line.observed_units,
                    billable_extra_units=line.billable_extra_units,
                    unit_price_vnd=line.unit_price_vnd,
                    amount_vnd=line.amount_vnd,
                    metering_source_note_vi=line.metering_source_note_vi,
                    captured_at=now,
                )
            )
        else:
            existing_u.subscription_id = sub.id
            existing_u.included_units = line.included_units
            existing_u.observed_units = line.observed_units
            existing_u.billable_extra_units = line.billable_extra_units
            existing_u.unit_price_vnd = line.unit_price_vnd
            existing_u.amount_vnd = line.amount_vnd
            existing_u.metering_source_note_vi = line.metering_source_note_vi
            existing_u.captured_at = now

    base_amt = int(plan.yearly_price_vnd if sub.billing_cycle == "YEARLY" else plan.monthly_price_vnd)
    usage_amt = sum(int(item.amount_vnd) for item in line_list)
    total_amt = base_amt + usage_amt

    existing_paid = session.scalar(
        select(SaasInvoice).where(
            SaasInvoice.tenant_id == tenant.id,
            SaasInvoice.period_start == sub.current_period_start,
            SaasInvoice.period_end == sub.current_period_end,
            SaasInvoice.plan_code == plan.plan_code,
            SaasInvoice.billing_cycle == sub.billing_cycle,
            SaasInvoice.financial_status == "PAID_PROVIDER_VERIFIED",
        )
    )
    if existing_paid is not None and int(existing_paid.total_amount_vnd) == total_amt:
        return existing_paid

    # Reuse existing pending/unpaid invoice for exact same period/plan/cycle (never double-invoice!),
    # never mutate an already PAID_PROVIDER_VERIFIED invoice.
    existing_open = session.scalar(
        select(SaasInvoice).where(
            SaasInvoice.tenant_id == tenant.id,
            SaasInvoice.period_start == sub.current_period_start,
            SaasInvoice.period_end == sub.current_period_end,
            SaasInvoice.plan_code == plan.plan_code,
            SaasInvoice.billing_cycle == sub.billing_cycle,
            SaasInvoice.financial_status.in_(("DRAFT", "ISSUED_AWAITING_PROVIDER", "PAID_ZERO_TIER")),
        )
    )
    target_status = "PAID_ZERO_TIER" if total_amt == 0 else "ISSUED_AWAITING_PROVIDER"
    if existing_open is not None:
        existing_open.base_amount_vnd = base_amt
        existing_open.usage_amount_vnd = usage_amt
        existing_open.total_amount_vnd = total_amt
        existing_open.financial_status = target_status
        existing_open.provider_code = sub.provider_code
        existing_open.paid_at = now if target_status == "PAID_ZERO_TIER" else None
        if notes_vi is not None:
            existing_open.notes_vi = notes_vi
        existing_open.updated_at = now
        session.flush()
        return existing_open

    seq_num = int(session.scalar(select(func.count(SaasInvoice.id))) or 0) + 1
    inv_num = f"INV-{sub.current_period_start.strftime('%Y%m')}-{seq_num:04d}-{secrets.token_hex(2).upper()}"
    inv = SaasInvoice(
        public_id=_gen_id("inv"),
        invoice_number=inv_num,
        tenant_id=tenant.id,
        subscription_id=sub.id,
        plan_code=plan.plan_code,
        billing_cycle=sub.billing_cycle,
        period_start=sub.current_period_start,
        period_end=sub.current_period_end,
        currency="VND",
        base_amount_vnd=base_amt,
        usage_amount_vnd=usage_amt,
        total_amount_vnd=total_amt,
        financial_status=target_status,
        provider_code=sub.provider_code,
        issued_at=now,
        paid_at=now if target_status == "PAID_ZERO_TIER" else None,
        notes_vi=notes_vi or (
            "Gói chi phí 0 ₫, không phát sinh giao dịch thanh toán."
            if total_amt == 0
            else "Bảng kê phát hành theo định mức sử dụng thật; chờ xác nhận thanh toán từ cổng thu hộ."
        ),
    )
    session.add(inv)
    session.flush()
    return inv


def update_tenant_subscription(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: UpdateSubscriptionRequest,
    client_ip: str | None = None,
) -> SaasWorkspaceResponse:
    if "saas:manage" not in current_user.permissions and not current_user.is_admin:
        raise RolePermissionDeniedError()
    exec_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
        allow_suspended=False,
    )
    assert exec_ctx is not None
    tenant = session.get(Tenant, exec_ctx.tenant_db_id)
    if tenant is None:
        raise TenantNotFoundError()

    plans = ensure_saas_plans_in_tx(session)
    target_plan = plans.get(payload.plan_code)
    if target_plan is None or not target_plan.is_active:
        raise TenantNotFoundError("Không tìm thấy gói thuê bao yêu cầu.")

    _prev_plan, sub, _bpc, _brand = ensure_tenant_saas_bootstrap_in_tx(session, tenant=tenant)
    sub.plan_id = target_plan.id
    sub.billing_cycle = payload.billing_cycle
    sub.cancel_at_period_end = payload.cancel_at_period_end
    sub.canceled_at = _utc_now() if payload.cancel_at_period_end else None
    sub.live_billing_verified = False if (target_plan.monthly_price_vnd > 0 or target_plan.yearly_price_vnd > 0) else sub.live_billing_verified
    sub.updated_by_user_id = current_user.id
    sub.updated_at = _utc_now()

    _sync_tenant_quota_to_plan(
        session,
        tenant=tenant,
        plan=target_plan,
        actor_user_id=current_user.id,
    )
    usage_lines = _compute_period_usage_lines(
        session,
        tenant=tenant,
        plan=target_plan,
        period_start=sub.current_period_start,
        period_end=sub.current_period_end,
    )
    inv = _issue_invoice_for_period_in_tx(
        session,
        tenant=tenant,
        sub=sub,
        plan=target_plan,
        usage_lines=usage_lines,
        notes_vi=f"Chuyển đổi sang gói {target_plan.plan_name_vi} ({payload.billing_cycle}).",
    )
    record_central_audit_event_safe(
        session,
        source_namespace=exec_ctx.bound_source_namespace,
        event_domain="OPERATIONS",
        event_action="SAAS_SUBSCRIPTION_UPDATED",
        severity="INFO",
        outcome="SUCCEEDED",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        client_ip=client_ip,
        target_type="TENANT_SUBSCRIPTION",
        target_id=sub.public_id,
        summary_vi=f"Cập nhật gói thuê bao {tenant.tenant_code} -> {target_plan.plan_code} ({inv.financial_status}).",
    )
    session.flush()
    return get_saas_workspace(session, settings=settings, current_user=current_user)


def meter_usage_and_issue_invoice(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: MeterAndIssueInvoiceRequest,
    client_ip: str | None = None,
) -> SaasInvoicePublic:
    if "saas:manage" not in current_user.permissions and not current_user.is_admin:
        raise RolePermissionDeniedError()
    exec_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
        allow_suspended=False,
    )
    assert exec_ctx is not None
    tenant = session.get(Tenant, exec_ctx.tenant_db_id)
    if tenant is None:
        raise TenantNotFoundError()

    plan, sub, _bpc, _brand = ensure_tenant_saas_bootstrap_in_tx(session, tenant=tenant)
    usage_lines = _compute_period_usage_lines(
        session,
        tenant=tenant,
        plan=plan,
        period_start=sub.current_period_start,
        period_end=sub.current_period_end,
    )
    inv = _issue_invoice_for_period_in_tx(
        session,
        tenant=tenant,
        sub=sub,
        plan=plan,
        usage_lines=usage_lines,
        notes_vi=payload.notes_vi.strip() if payload.notes_vi and payload.notes_vi.strip() else None,
    )
    record_central_audit_event_safe(
        session,
        source_namespace=exec_ctx.bound_source_namespace,
        event_domain="OPERATIONS",
        event_action="SAAS_INVOICE_ISSUED",
        severity="INFO",
        outcome="SUCCEEDED",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        client_ip=client_ip,
        target_type="SAAS_INVOICE",
        target_id=inv.public_id,
        summary_vi=f"Chốt bảng kê định lượng sử dụng {inv.invoice_number} ({inv.total_amount_vnd} VND).",
    )
    session.flush()
    return _serialize_invoice(inv, tenant_public_id=tenant.public_id)


def update_billing_provider_config(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: UpdateBillingProviderRequest,
    client_ip: str | None = None,
) -> BillingProviderConfigPublic:
    if "saas:manage" not in current_user.permissions and not current_user.is_admin:
        raise RolePermissionDeniedError()
    exec_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
        allow_suspended=False,
    )
    assert exec_ctx is not None
    tenant = session.get(Tenant, exec_ctx.tenant_db_id)
    if tenant is None:
        raise TenantNotFoundError()

    _plan, sub, bpc, _brand = ensure_tenant_saas_bootstrap_in_tx(session, tenant=tenant)

    if payload.checkout_endpoint_url and payload.checkout_endpoint_url.strip():
        validated_url = _validate_public_web_url(payload.checkout_endpoint_url)
    else:
        validated_url = None

    raw_secret = (payload.webhook_secret or "").strip()
    if payload.provider_code == "UNCONFIGURED":
        bpc.provider_code = "UNCONFIGURED"
        bpc.is_enabled = False
        bpc.checkout_endpoint_url = None
        bpc.webhook_secret_ciphertext = None
        bpc.webhook_secret_preview = None
        bpc.live_mode_declared = False
        sub.provider_code = "UNCONFIGURED"
        sub.live_billing_verified = False
    else:
        if raw_secret:
            bpc.webhook_secret_ciphertext = encrypt_source_secret(raw_secret, settings=settings)
            bpc.webhook_secret_preview = mask_secret(raw_secret)
        elif payload.is_enabled and not bpc.webhook_secret_ciphertext:
            raise TenantValidationError(
                "Cần cung cấp khóa bí mật ký xác thực khi kích hoạt nhà cung cấp thanh toán.",
                error_code="SAAS_WEBHOOK_SECRET_REQUIRED",
            )
        bpc.provider_code = payload.provider_code
        bpc.is_enabled = bool(payload.is_enabled)
        bpc.checkout_endpoint_url = validated_url
        bpc.live_mode_declared = bool(payload.live_mode_declared)
        sub.provider_code = payload.provider_code if payload.is_enabled else "UNCONFIGURED"

    bpc.updated_by_user_id = current_user.id
    bpc.updated_at = _utc_now()
    sub.updated_at = _utc_now()

    record_central_audit_event_safe(
        session,
        source_namespace=exec_ctx.bound_source_namespace,
        event_domain="OPERATIONS",
        event_action="SAAS_BILLING_PROVIDER_UPDATED",
        severity="INFO",
        outcome="SUCCEEDED",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        client_ip=client_ip,
        target_type="SAAS_BILLING_PROVIDER",
        target_id=bpc.public_id,
        summary_vi=f"Cập nhật cấu hình cổng thu hộ ({bpc.provider_code}, enabled={bpc.is_enabled}).",
    )
    session.flush()
    return _serialize_provider_config(
        bpc,
        tenant=tenant,
        live_billing_verified=bool(sub.live_billing_verified),
    )


def process_billing_webhook(
    session: Session,
    *,
    settings: Settings,
    tenant_public_id: str,
    provider_code: str,
    timestamp_header: str | None,
    signature_header: str | None,
    raw_body: bytes,
    payload: SignedBillingWebhookPayload,
    client_ip: str | None = None,
) -> BillingWebhookReceiptResponse:
    """Verify HMAC-SHA256 signed billing webhook cleanly, enforcing strict idempotency & zero cross-tenant leak."""
    if provider_code not in {"VNPAY_SIGNED", "STRIPE_SIGNED", "CUSTOM_HMAC"}:
        raise TenantValidationError("Mã nhà cung cấp thanh toán không hợp lệ.")

    tenant = session.scalar(select(Tenant).where(Tenant.public_id == tenant_public_id))
    if tenant is None:
        raise TenantNotFoundError("Không tìm thấy đơn vị tổ chức nhận thông báo thanh toán.")

    bpc = session.scalar(
        select(SaasBillingProviderConfig).where(SaasBillingProviderConfig.tenant_id == tenant.id)
    )
    if (
        bpc is None
        or not bpc.is_enabled
        or bpc.provider_code != provider_code
        or not bpc.webhook_secret_ciphertext
    ):
        raise TenantAccessDeniedError(
            "Cổng thanh toán chưa được kích hoạt hoặc không khớp cấu hình cho tổ chức này.",
            error_code="BILLING_WEBHOOK_NOT_CONFIGURED",
        )

    webhook_secret = decrypt_source_secret(bpc.webhook_secret_ciphertext, settings=settings)
    verify_webhook_hmac_signature(
        webhook_secret=webhook_secret,
        timestamp_header=timestamp_header,
        signature_header=signature_header,
        raw_body=raw_body,
    )

    body_sha256 = hashlib.sha256(raw_body).hexdigest()
    lock_seed = int.from_bytes(
        hashlib.sha256(f"{provider_code}:{payload.event_id}".encode("utf-8")).digest()[:7],
        "big",
    )
    session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock_seed})

    existing_event = session.scalar(
        select(SaasBillingWebhookEvent).where(
            SaasBillingWebhookEvent.provider_code == provider_code,
            SaasBillingWebhookEvent.provider_event_id == payload.event_id,
        )
    )
    if existing_event is not None:
        if existing_event.tenant_id != tenant.id or existing_event.payload_sha256 != body_sha256:
            raise TenantConflictError(
                "Mã sự kiện thông báo từ cổng thanh toán đã tồn tại với nội dung hoặc tổ chức khác.",
                error_code="BILLING_WEBHOOK_CONFLICT",
            )
        linked_inv = (
            session.get(SaasInvoice, existing_event.linked_invoice_id)
            if existing_event.linked_invoice_id
            else None
        )
        return BillingWebhookReceiptResponse(
            event_log_id=existing_event.public_id,
            provider_code=provider_code,  # type: ignore[arg-type]
            provider_event_id=existing_event.provider_event_id,
            processing_status="DUPLICATE_IGNORED",
            invoice_id=linked_inv.public_id if linked_inv else None,
            financial_status=linked_inv.financial_status if linked_inv else None,  # type: ignore[arg-type]
            message_vi="Sự kiện thông báo đã được xử lý trước đó; bỏ qua ghi nhận lặp.",
        )

    _plan, sub, _bpc2, _brand = ensure_tenant_saas_bootstrap_in_tx(session, tenant=tenant)
    target_invoice: SaasInvoice | None = None
    now = _utc_now()

    if payload.event_type in {"invoice.paid", "invoice.payment_failed"}:
        if not payload.invoice_id:
            raise TenantValidationError(
                "Sự kiện hóa đơn bắt buộc cung cấp mã invoice_id hợp lệ.",
                error_code="SAAS_WEBHOOK_INVOICE_REQUIRED",
            )
        target_invoice = session.scalar(
            select(SaasInvoice)
            .where(SaasInvoice.public_id == payload.invoice_id)
            .with_for_update()
        )
        if target_invoice is None:
            raise TenantNotFoundError("Không tìm thấy hóa đơn được tham chiếu trong thông báo.")
        if target_invoice.tenant_id != tenant.id:
            raise TenantAccessDeniedError(
                "Từ chối cập nhật hóa đơn thuộc đơn vị tổ chức khác.",
                error_code="TENANT_CROSS_ACCESS_DENIED",
            )
        if target_invoice.financial_status == "VOID":
            raise TenantConflictError(
                "Không thể ghi nhận thanh toán lên hóa đơn đã hủy.",
                error_code="SAAS_INVOICE_VOID",
            )

    if payload.event_type == "invoice.paid":
        assert target_invoice is not None
        if not payload.provider_invoice_ref:
            raise TenantValidationError(
                "Sự kiện thanh toán thành công bắt buộc có mã tham chiếu hóa đơn từ nhà cung cấp.",
                error_code="SAAS_WEBHOOK_REF_REQUIRED",
            )
        if payload.amount_vnd is None or int(payload.amount_vnd) != int(target_invoice.total_amount_vnd):
            raise TenantValidationError(
                "Số tiền xác nhận từ cổng thanh toán không khớp tổng tiền bảng kê VND.",
                error_code="SAAS_INVOICE_AMOUNT_MISMATCH",
            )
        if (
            target_invoice.financial_status == "PAID_PROVIDER_VERIFIED"
            and target_invoice.provider_invoice_ref != payload.provider_invoice_ref
        ):
            raise TenantConflictError(
                "Bảng kê này đã được xác nhận thanh toán với mã tham chiếu khác.",
                error_code="SAAS_INVOICE_ALREADY_PAID",
            )
        target_invoice.financial_status = "PAID_PROVIDER_VERIFIED"
        target_invoice.provider_code = provider_code
        target_invoice.provider_invoice_ref = payload.provider_invoice_ref
        target_invoice.webhook_event_id = payload.event_id
        target_invoice.paid_at = now
        target_invoice.updated_at = now
        sub.status = "ACTIVE"
        sub.live_billing_verified = True
        sub.updated_at = now
        summary_vi = f"Xác nhận thanh toán hợp lệ cho {target_invoice.invoice_number} ({target_invoice.total_amount_vnd} VND)."
    elif payload.event_type == "invoice.payment_failed":
        assert target_invoice is not None
        if target_invoice.financial_status == "PAID_PROVIDER_VERIFIED":
            raise TenantConflictError(
                "Bảng kê đã thanh toán thành công; không thể ghi đè trạng thái thất bại.",
                error_code="SAAS_INVOICE_ALREADY_PAID",
            )
        target_invoice.financial_status = "PAYMENT_FAILED"
        target_invoice.webhook_event_id = payload.event_id
        target_invoice.updated_at = now
        sub.status = "PAST_DUE"
        sub.grace_until = now.date() + timedelta(days=7)
        sub.updated_at = now
        summary_vi = f"Ghi nhận thanh toán thất bại cho {target_invoice.invoice_number}; thuê bao chuyển sang quá hạn."
    elif payload.event_type == "subscription.canceled":
        sub.status = "CANCELED"
        sub.canceled_at = now
        sub.updated_at = now
        summary_vi = f"Ghi nhận hủy gia hạn thuê bao từ sự kiện cổng {provider_code}."
    else:  # subscription.renewed
        new_start, new_end = _current_billing_period(now.date())
        sub.status = "ACTIVE"
        sub.current_period_start = new_start
        sub.current_period_end = new_end
        sub.cancel_at_period_end = False
        sub.canceled_at = None
        sub.updated_at = now
        summary_vi = f"Ghi nhận gia hạn chu kỳ mới từ sự kiện cổng {provider_code}."

    bpc.last_webhook_verified_at = now
    bpc.updated_at = now

    ev_log = SaasBillingWebhookEvent(
        public_id=_gen_id("bwe"),
        tenant_id=tenant.id,
        provider_code=provider_code,
        provider_event_id=payload.event_id,
        event_type=payload.event_type,
        payload_sha256=body_sha256,
        signature_verified=True,
        processing_status="PROCESSED",
        linked_invoice_id=target_invoice.id if target_invoice is not None else None,
        summary_vi=summary_vi,
        received_at=now,
    )
    session.add(ev_log)
    try:
        session.flush()
    except IntegrityError as exc:
        raise TenantConflictError(
            "Trùng mã tham chiếu hoặc sự kiện thông báo thanh toán.",
            error_code="BILLING_WEBHOOK_CONFLICT",
        ) from exc

    default_ws = session.scalar(
        select(TenantWorkspace).where(TenantWorkspace.tenant_id == tenant.id).order_by(TenantWorkspace.is_default.desc(), TenantWorkspace.id.asc())
    )
    audit_ns = default_ws.bound_source_namespace if default_ws else "default_retail"
    record_central_audit_event_safe(
        session,
        source_namespace=audit_ns,
        event_domain="OPERATIONS",
        event_action="SAAS_BILLING_WEBHOOK_PROCESSED",
        severity="INFO",
        outcome="SUCCEEDED",
        actor_user_id=None,
        actor_username=f"billing_webhook:{provider_code}",
        actor_role="system",
        client_ip=client_ip,
        target_type="SAAS_BILLING_WEBHOOK",
        target_id=ev_log.public_id,
        summary_vi=summary_vi,
    )

    return BillingWebhookReceiptResponse(
        event_log_id=ev_log.public_id,
        provider_code=provider_code,  # type: ignore[arg-type]
        provider_event_id=ev_log.provider_event_id,
        processing_status="PROCESSED",
        invoice_id=target_invoice.public_id if target_invoice else None,
        financial_status=target_invoice.financial_status if target_invoice else None,  # type: ignore[arg-type]
        message_vi=summary_vi,
    )


def update_tenant_brand_domain(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: UpdateBrandDomainRequest,
    client_ip: str | None = None,
) -> TenantBrandDomainPublic:
    if "saas:manage" not in current_user.permissions and not current_user.is_admin:
        raise RolePermissionDeniedError()
    exec_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
        allow_suspended=False,
    )
    assert exec_ctx is not None
    tenant = session.get(Tenant, exec_ctx.tenant_db_id)
    if tenant is None:
        raise TenantNotFoundError()

    assert_tenant_entitlement(
        session,
        tenant_ctx=exec_ctx,
        feature_key="custom_branding",
        feature_label_vi="Tùy chỉnh thương hiệu tổ chức",
    )
    if payload.custom_domain is not None:
        assert_tenant_entitlement(
            session,
            tenant_ctx=exec_ctx,
            feature_key="custom_domain",
            feature_label_vi="Tên miền riêng cho tổ chức",
        )
        conflict_dom = session.scalar(
            select(TenantBrandDomain).where(
                TenantBrandDomain.custom_domain == payload.custom_domain,
                TenantBrandDomain.tenant_id != tenant.id,
            )
        )
        if conflict_dom is not None:
            raise TenantConflictError(
                "Tên miền tùy chỉnh này đã được gắn cho một đơn vị tổ chức khác.",
                error_code="SAAS_DOMAIN_CONFLICT",
            )

    clean_logo: str | None = None
    if payload.logo_url and payload.logo_url.strip():
        clean_logo = _validate_public_web_url(payload.logo_url)

    _plan, _sub, _bpc, brand = ensure_tenant_saas_bootstrap_in_tx(session, tenant=tenant)
    brand.brand_display_name = payload.brand_display_name
    brand.brand_tagline_vi = payload.brand_tagline_vi
    brand.primary_color_hex = payload.primary_color_hex
    brand.secondary_color_hex = payload.secondary_color_hex
    brand.accent_color_hex = payload.accent_color_hex
    brand.logo_url = clean_logo
    brand.report_header_footer_vi = (
        payload.report_header_footer_vi.strip()
        if payload.report_header_footer_vi and payload.report_header_footer_vi.strip()
        else None
    )
    brand.tls_policy_mode = payload.tls_policy_mode
    brand.enforce_brand_on_reports = bool(payload.enforce_brand_on_reports)

    if payload.custom_domain is None:
        brand.custom_domain = None
        brand.domain_verification_token = None
        brand.domain_status = "NOT_CONFIGURED"
        brand.tls_verified = False
        tenant.primary_domain = None
    elif payload.custom_domain != brand.custom_domain:
        brand.custom_domain = payload.custom_domain
        brand.domain_verification_token = f"rdai-verify-{secrets.token_hex(12)}"
        brand.domain_status = "PENDING_DNS_TXT"
        brand.tls_verified = False
        tenant.primary_domain = payload.custom_domain

    brand.updated_by_user_id = current_user.id
    brand.updated_at = _utc_now()
    tenant.updated_at = _utc_now()

    record_central_audit_event_safe(
        session,
        source_namespace=exec_ctx.bound_source_namespace,
        event_domain="OPERATIONS",
        event_action="SAAS_BRAND_DOMAIN_UPDATED",
        severity="INFO",
        outcome="SUCCEEDED",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        client_ip=client_ip,
        target_type="TENANT_BRAND_DOMAIN",
        target_id=brand.public_id,
        summary_vi=f"Cập nhật cấu hình thương hiệu/tên miền cho tổ chức {tenant.tenant_code}.",
    )
    session.flush()
    return _serialize_brand_domain(brand, tenant=tenant)


def verify_domain_policy(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: VerifyDomainPolicyRequest,
    dns_txt_lookup: DnsTxtLookupFn | None = None,
) -> TenantBrandDomainPublic:
    """Verify domain TXT ownership safely without claiming false live TLS issuance in local dev."""
    if "saas:manage" not in current_user.permissions and not current_user.is_admin:
        raise RolePermissionDeniedError()
    exec_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
        allow_suspended=False,
    )
    assert exec_ctx is not None
    tenant = session.get(Tenant, exec_ctx.tenant_db_id)
    if tenant is None:
        raise TenantNotFoundError()

    assert_tenant_entitlement(
        session,
        tenant_ctx=exec_ctx,
        feature_key="custom_domain",
        feature_label_vi="Xác minh tên miền riêng",
    )
    _plan, _sub, _bpc, brand = ensure_tenant_saas_bootstrap_in_tx(session, tenant=tenant)
    if not brand.custom_domain or not brand.domain_verification_token:
        raise TenantValidationError(
            "Chưa cấu hình tên miền tùy chỉnh để thực hiện kiểm tra chính sách xác minh.",
            error_code="SAAS_DOMAIN_NOT_CONFIGURED",
        )

    matched = False
    if dns_txt_lookup is not None:
        records = dns_txt_lookup(brand.custom_domain)
        matched = any(brand.domain_verification_token in rec for rec in records)
    elif payload.declared_txt_record and brand.domain_verification_token in payload.declared_txt_record.strip():
        # Policy syntax validation only; keep tls_verified=False unless real external DNS resolver verified.
        brand.domain_status = "VERIFIED_DOMAIN_POLICY"
        brand.tls_verified = False
        brand.updated_by_user_id = current_user.id
        brand.updated_at = _utc_now()
        session.flush()
        return _serialize_brand_domain(brand, tenant=tenant)

    if matched:
        brand.domain_status = "VERIFIED_DOMAIN_POLICY"
        brand.tls_verified = False
    else:
        brand.domain_status = "PENDING_DNS_TXT"
        brand.tls_verified = False
    brand.updated_by_user_id = current_user.id
    brand.updated_at = _utc_now()
    session.flush()
    return _serialize_brand_domain(brand, tenant=tenant)


def get_invoice_for_export(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    invoice_public_id: str,
) -> dict[str, Any]:
    if "saas:view" not in current_user.permissions:
        raise RolePermissionDeniedError()
    exec_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
        allow_suspended=True,
    )
    assert exec_ctx is not None
    inv = session.scalar(select(SaasInvoice).where(SaasInvoice.public_id == invoice_public_id))
    if inv is None:
        raise TenantNotFoundError("Không tìm thấy bảng kê hóa đơn yêu cầu.")
    if inv.tenant_id != exec_ctx.tenant_db_id:
        raise TenantAccessDeniedError(
            "Bạn không có quyền truy cập bảng kê hóa đơn của tổ chức khác.",
            error_code="TENANT_CROSS_ACCESS_DENIED",
        )
    tenant = session.get(Tenant, exec_ctx.tenant_db_id)
    assert tenant is not None
    usage_rows = list(
        session.scalars(
            select(SaasUsageRecord).where(
                SaasUsageRecord.tenant_id == tenant.id,
                SaasUsageRecord.period_start == inv.period_start,
                SaasUsageRecord.period_end == inv.period_end,
            )
        )
    )
    return {
        "invoice": _serialize_invoice(inv, tenant_public_id=tenant.public_id).model_dump(mode="json"),
        "tenant": {
            "tenant_id": tenant.public_id,
            "tenant_code": tenant.tenant_code,
            "tenant_name": tenant.tenant_name,
        },
        "usage_breakdown": [
            {
                "metric_code": u.metric_code,
                "included_units": int(u.included_units),
                "observed_units": int(u.observed_units),
                "billable_extra_units": int(u.billable_extra_units),
                "unit_price_vnd": int(u.unit_price_vnd),
                "amount_vnd": int(u.amount_vnd),
            }
            for u in usage_rows
        ],
        "contains_billing_secrets": False,
    }
