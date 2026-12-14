from __future__ import annotations

from datetime import datetime, timezone
from email.message import EmailMessage
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import smtplib
from typing import Callable

from fastapi import status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    InvalidReportFilterError,
    LocationAccessDeniedError,
    ReportDeliveryBlockedError,
    ReportExportRunNotFoundError,
    ReportTemplateConflictError,
    ReportTemplateForbiddenError,
    ReportTemplateNotFoundError,
    RolePermissionDeniedError,
)
from app.data_pipeline.gold_manifest import resolve_safe_lakehouse_path
from app.modules.analytics.models import (
    ReportDeliveryLog,
    ReportDeliveryPolicy,
    ReportExportRun,
    ReportTemplate,
    ReportTemplateVersion,
)
from app.modules.analytics.reports_schemas import (
    CreateReportTemplateRequest,
    EnqueueReportExportRequest,
    ReportBrandProfilePublic,
    ReportDeliveryAttemptStatus,
    ReportDeliveryLogItem,
    ReportDeliveryPolicyPublic,
    ReportDeliveryProviderStatus,
    ReportExportFormat,
    ReportExportRunItem,
    ReportFilterState,
    ReportPreviewResponse,
    ReportScheduleSummary,
    ReportsWorkspaceResponse,
    ReportTemplateItem,
    ReportTemplateVersionItem,
    ReportType,
    TriggerReportDeliveryRequest,
    UpdateReportDeliveryPolicyRequest,
    UpdateReportTemplateRequest,
    VALID_REPORT_TYPES,
)
from app.modules.analytics.reports_service import (
    REPORT_TITLES,
    _resolve_report_location_scope,
    ensure_user_can_access_report,
    required_permissions_for_report,
    validate_report_filters,
)
from app.modules.analytics.xlsx_writer import XLSX_MEDIA_TYPE
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.jobs.models import JobSchedule, PlatformJob
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_name_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.tenant.context import resolve_execution_tenant_context
from app.modules.tenant.saas_service import (
    assert_tenant_entitlement,
    get_effective_tenant_entitlements,
)

SmtpSenderFn = Callable[[Settings, EmailMessage], None]
_SAFE_NS_RE = re.compile(r"[^a-zA-Z0-9._-]+")
_SYSTEM_WIDE_REPORT_TYPES: tuple[ReportType, ...] = (
    "revenue_forecast_7d",
    "data_quality_governance",
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _atomic_write_bytes(target: Path, payload: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".tmp_{target.name}_{secrets.token_hex(4)}")
    try:
        tmp.write_bytes(payload)
        os.replace(tmp, target)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def _user_has_report_permission(user: AuthUserPublic, report_type: str) -> bool:
    if report_type not in VALID_REPORT_TYPES:
        return False
    return all(
        perm in user.permissions
        for perm in required_permissions_for_report(report_type)  # type: ignore[arg-type]
    )


def _parse_filters_json(raw: str | None) -> ReportFilterState:
    if not raw:
        return ReportFilterState()
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return ReportFilterState.model_validate(data)
    except Exception:
        pass
    return ReportFilterState()


def _parse_str_list_json(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        loaded = json.loads(raw)
        if isinstance(loaded, list):
            return [str(v) for v in loaded if isinstance(v, str) and v.strip()]
    except Exception:
        pass
    return []


def _validate_and_normalize_template_filters(
    report_type: ReportType,
    raw_filters: ReportFilterState,
) -> ReportFilterState:
    return validate_report_filters(
        report_type,
        start_date=raw_filters.start_date,
        end_date=raw_filters.end_date,
        category=raw_filters.category,
        channel=raw_filters.channel,
        product_id=raw_filters.product_id,
        location_id=raw_filters.location_id,
        location=raw_filters.location,
        grain=raw_filters.grain,
        compare_mode=raw_filters.compare_mode,
        stock_level=raw_filters.stock_level,
        status=raw_filters.status,
        margin_band=raw_filters.margin_band,
        q=raw_filters.q,
    )


def _resolve_pinned_location_for_scope(
    session: Session,
    *,
    source_namespace: str,
    scope: UserLocationScope,
    report_type: ReportType,
    filters: ReportFilterState,
    require_explicit_for_artifact: bool,
) -> tuple[ReportFilterState, OrgLocation | None]:
    """Enforce ORG-45 location scope for saved templates and persisted report artifacts."""
    if report_type in _SYSTEM_WIDE_REPORT_TYPES:
        if scope.enforced and not scope.has_all_access:
            raise LocationAccessDeniedError(
                "Báo cáo toàn hệ thống yêu cầu tài khoản có phạm vi toàn bộ đơn vị."
            )
        return filters, None

    if report_type == "current_inventory":
        assert_location_name_permitted(scope, filters.location)
        if (
            require_explicit_for_artifact
            and scope.enforced
            and not scope.has_all_access
            and not filters.location
        ):
            if len(scope.allowed_inventory_location_names) == 1:
                updated = filters.model_copy(
                    update={"location": scope.allowed_inventory_location_names[0]}
                )
                return updated, None
            raise LocationAccessDeniedError(
                "Tài khoản phân quyền theo chi nhánh cần chọn cụ thể địa điểm kho được phép khi tạo tệp lưu trữ."
            )
        return filters, None

    eff_loc_pub = filters.location_id
    if not eff_loc_pub and scope.enforced and not scope.has_all_access:
        if len(scope.allowed_location_public_ids) == 1:
            eff_loc_pub = scope.allowed_location_public_ids[0]
            filters = filters.model_copy(update={"location_id": eff_loc_pub})
        elif require_explicit_for_artifact:
            raise LocationAccessDeniedError(
                "Tài khoản phân quyền theo chi nhánh cần chọn một đơn vị thuộc phạm vi phụ trách."
            )

    if not eff_loc_pub:
        return filters, None

    loc_row = session.scalar(
        select(OrgLocation).where(
            OrgLocation.source_namespace == source_namespace,
            OrgLocation.public_id == eff_loc_pub,
        )
    )
    if loc_row is None:
        raise InvalidReportFilterError("Không tìm thấy đơn vị đã chọn trong không gian dữ liệu hiện tại.")
    if scope.enforced and not scope.has_all_access and loc_row.id not in scope.allowed_location_ids:
        raise LocationAccessDeniedError("Bạn không có quyền truy cập đơn vị đã chọn.")
    return filters, loc_row


def _can_user_view_template(
    tpl: ReportTemplate,
    *,
    current_user: AuthUserPublic,
    scope: UserLocationScope,
) -> bool:
    if not _user_has_report_permission(current_user, tpl.report_type):
        return False
    if tpl.owner_user_id != current_user.id and not tpl.is_shared:
        return False
    if scope.enforced and not scope.has_all_access:
        if tpl.report_type in _SYSTEM_WIDE_REPORT_TYPES:
            return False
        if tpl.location_id and tpl.location_id not in scope.allowed_location_public_ids:
            return False
        parsed = _parse_filters_json(tpl.filters_json)
        if parsed.location and parsed.location not in scope.allowed_inventory_location_names:
            return False
    return True


def _assert_user_can_access_export_run(
    run: ReportExportRun,
    *,
    current_user: AuthUserPublic,
    scope: UserLocationScope,
) -> None:
    """Re-verify live RBAC permission and ORG-45 location scope before reading/downloading/emailing an export run."""
    if run.report_type not in VALID_REPORT_TYPES:
        raise ReportExportRunNotFoundError()
    ensure_user_can_access_report(current_user, run.report_type)  # type: ignore[arg-type]

    if not scope.enforced or scope.has_all_access:
        return

    if run.report_type in _SYSTEM_WIDE_REPORT_TYPES:
        raise LocationAccessDeniedError(
            "Tài khoản phân quyền theo chi nhánh không được tải báo cáo toàn hệ thống."
        )
    if run.report_type == "current_inventory":
        parsed = _parse_filters_json(run.filters_json)
        if parsed.location and parsed.location in scope.allowed_inventory_location_names:
            return
        if run.location_id and run.location_id in scope.allowed_location_public_ids:
            return
        raise LocationAccessDeniedError(
            "Tệp báo cáo tồn kho này không thuộc phạm vi địa điểm được phân quyền hiện tại."
        )

    if not run.location_id or run.location_id not in scope.allowed_location_public_ids:
        raise LocationAccessDeniedError(
            "Tệp báo cáo này thuộc đơn vị ngoài phạm vi chi nhánh hiện tại của tài khoản."
        )


def _can_user_view_export_run(
    run: ReportExportRun,
    *,
    current_user: AuthUserPublic,
    scope: UserLocationScope,
) -> bool:
    try:
        _assert_user_can_access_export_run(run, current_user=current_user, scope=scope)
        return True
    except (RolePermissionDeniedError, LocationAccessDeniedError, ReportExportRunNotFoundError):
        return False


def resolve_delivery_provider_status(
    settings: Settings,
) -> tuple[ReportDeliveryProviderStatus, str, str | None]:
    """Return honest, secret-free readiness of the SMTP email delivery provider."""
    host = settings.report_smtp_host.strip()
    sender = settings.report_smtp_sender.strip()
    if not host or not sender:
        return (
            "NOT_CONFIGURED",
            "Chưa cấu hình máy chủ gửi thư điện tử. Hệ thống lưu chính sách ủy quyền và hỗ trợ xem trước nội dung thư, chỉ gửi khi máy chủ thư được kích hoạt.",
            None,
        )
    if not settings.report_email_delivery_enabled:
        return (
            "DISABLED",
            "Máy chủ thư điện tử đã khai báo nhưng đang tắt cờ kích hoạt gửi thư ra ngoài.",
            sender,
        )
    return (
        "READY",
        "Dịch vụ gửi thư điện tử sẵn sàng gửi tới các địa chỉ nằm trong danh sách ủy quyền.",
        sender,
    )


def get_or_create_delivery_policy(
    session: Session,
    *,
    source_namespace: str,
    for_update: bool = False,
) -> ReportDeliveryPolicy:
    stmt = select(ReportDeliveryPolicy).where(
        ReportDeliveryPolicy.source_namespace == source_namespace
    )
    if for_update:
        stmt = stmt.with_for_update()
    row = session.scalar(stmt)
    if row is not None:
        return row
    row = ReportDeliveryPolicy(
        public_id=_gen_id("rdpl"),
        source_namespace=source_namespace,
        is_enabled=False,
        authorized_recipients_json="[]",
        require_non_empty_rows=True,
        notes=None,
    )
    session.add(row)
    session.flush()
    return row


def _policy_to_public(
    row: ReportDeliveryPolicy,
    *,
    settings: Settings,
) -> ReportDeliveryPolicyPublic:
    p_status, p_msg, sender = resolve_delivery_provider_status(settings)
    return ReportDeliveryPolicyPublic(
        policy_id=row.public_id,
        source_namespace=row.source_namespace,
        provider_status=p_status,
        provider_message=p_msg,
        sender_address=sender,
        is_enabled=bool(row.is_enabled),
        authorized_recipients=_parse_str_list_json(row.authorized_recipients_json),
        require_non_empty_rows=bool(row.require_non_empty_rows),
        notes=row.notes,
        updated_at=row.updated_at or _utc_now(),
    )


def _template_to_item(
    tpl: ReportTemplate,
    *,
    current_user_id: int,
    owner_username: str | None,
    version_rows: list[tuple[ReportTemplateVersion, str | None]],
) -> ReportTemplateItem:
    rtype: ReportType = (
        tpl.report_type if tpl.report_type in VALID_REPORT_TYPES else "daily_revenue"  # type: ignore[assignment]
    )
    versions = [
        ReportTemplateVersionItem(
            version_id=v.public_id,
            version_number=v.version_number,
            report_type=(
                v.report_type if v.report_type in VALID_REPORT_TYPES else rtype  # type: ignore[arg-type]
            ),
            default_format="xlsx" if v.default_format == "xlsx" else "csv",
            filters=_parse_filters_json(v.filters_json),
            change_note=v.change_note,
            created_by_username=v_user,
            created_at=v.created_at,
        )
        for v, v_user in version_rows
    ]
    return ReportTemplateItem(
        template_id=tpl.public_id,
        source_namespace=tpl.source_namespace,
        template_name=tpl.template_name,
        description=tpl.description,
        report_type=rtype,
        report_title=REPORT_TITLES.get(rtype, tpl.template_name),
        default_format="xlsx" if tpl.default_format == "xlsx" else "csv",
        filters=_parse_filters_json(tpl.filters_json),
        location_id=tpl.location_id,
        is_shared=bool(tpl.is_shared),
        is_owner=(tpl.owner_user_id == current_user_id),
        owner_username=owner_username,
        status="ARCHIVED" if tpl.status == "ARCHIVED" else "ACTIVE",
        current_version=tpl.current_version,
        versions=versions,
        created_at=tpl.created_at,
        updated_at=tpl.updated_at,
    )


def _export_run_to_item(
    run: ReportExportRun,
    *,
    template_pub: str | None,
    template_name: str | None,
    job_pub: str | None,
    requested_by_username: str | None,
) -> ReportExportRunItem:
    rtype: ReportType = (
        run.report_type if run.report_type in VALID_REPORT_TYPES else "daily_revenue"  # type: ignore[assignment]
    )
    return ReportExportRunItem(
        export_id=run.public_id,
        source_namespace=run.source_namespace,
        template_id=template_pub,
        template_name=template_name,
        template_version=run.template_version,
        job_id=job_pub,
        report_type=rtype,
        report_title=run.report_title or REPORT_TITLES.get(rtype, rtype),
        export_format="xlsx" if run.export_format == "xlsx" else "csv",
        trigger_type=(
            run.trigger_type  # type: ignore[arg-type]
            if run.trigger_type in ("INTERACTIVE", "QUEUED_JOB", "SCHEDULED_JOB")
            else "INTERACTIVE"
        ),
        filters=_parse_filters_json(run.filters_json),
        location_id=run.location_id,
        source_layer=run.source_layer,
        data_classification=run.data_classification,
        metric_registry_version=run.metric_registry_version or "1.0.0",
        snapshot_token=run.snapshot_token,
        snapshot_label=run.snapshot_label,
        row_count=run.row_count,
        file_size_bytes=run.file_size_bytes,
        artifact_filename=run.artifact_filename,
        artifact_sha256=run.artifact_sha256,
        has_download=bool(run.status == "SUCCEEDED" and run.artifact_relpath and run.artifact_filename),
        status=(
            run.status  # type: ignore[arg-type]
            if run.status in ("QUEUED", "RUNNING", "SUCCEEDED", "FAILED")
            else "FAILED"
        ),
        error_code=run.error_code,
        error_message=run.error_message,
        delivery_status=run.delivery_status,  # type: ignore[arg-type]
        delivery_detail=run.delivery_detail,
        requested_recipients=_parse_str_list_json(run.requested_recipients_json),
        requested_by_username=requested_by_username,
        created_at=run.created_at,
        completed_at=run.completed_at,
    )


def get_reports_workspace(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> ReportsWorkspaceResponse:
    """Return RBAC- and scope-filtered report templates, export history, schedules, and delivery policy."""
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )

    tpl_rows = session.execute(
        select(ReportTemplate, AuthUser.username)
        .outerjoin(AuthUser, ReportTemplate.owner_user_id == AuthUser.id)
        .where(
            ReportTemplate.source_namespace == profile.source_namespace,
            ReportTemplate.status == "ACTIVE",
            or_(
                ReportTemplate.owner_user_id == current_user.id,
                ReportTemplate.is_shared.is_(True),
            ),
        )
        .order_by(ReportTemplate.updated_at.desc(), ReportTemplate.id.desc())
        .limit(60)
    ).all()

    visible_tpls = [
        (tpl, uname)
        for tpl, uname in tpl_rows
        if _can_user_view_template(tpl, current_user=current_user, scope=scope)
    ]
    tpl_ids = [tpl.id for tpl, _ in visible_tpls]
    versions_by_tpl: dict[int, list[tuple[ReportTemplateVersion, str | None]]] = {}
    if tpl_ids:
        ver_rows = session.execute(
            select(ReportTemplateVersion, AuthUser.username)
            .outerjoin(AuthUser, ReportTemplateVersion.created_by_user_id == AuthUser.id)
            .where(ReportTemplateVersion.template_id.in_(tpl_ids))
            .order_by(ReportTemplateVersion.version_number.desc())
        ).all()
        for v_row, v_uname in ver_rows:
            versions_by_tpl.setdefault(v_row.template_id, []).append(
                (v_row, str(v_uname) if v_uname else None)
            )

    templates = [
        _template_to_item(
            tpl,
            current_user_id=current_user.id,
            owner_username=str(uname) if uname else None,
            version_rows=versions_by_tpl.get(tpl.id, []),
        )
        for tpl, uname in visible_tpls
    ]

    exp_rows = session.execute(
        select(
            ReportExportRun,
            ReportTemplate.public_id,
            ReportTemplate.template_name,
            PlatformJob.public_id,
            AuthUser.username,
        )
        .outerjoin(ReportTemplate, ReportExportRun.template_id == ReportTemplate.id)
        .outerjoin(PlatformJob, ReportExportRun.platform_job_id == PlatformJob.id)
        .outerjoin(AuthUser, ReportExportRun.requested_by_user_id == AuthUser.id)
        .where(ReportExportRun.source_namespace == profile.source_namespace)
        .order_by(ReportExportRun.created_at.desc(), ReportExportRun.id.desc())
        .limit(60)
    ).all()

    visible_runs: list[ReportExportRun] = []
    export_items: list[ReportExportRunItem] = []
    for run, tpl_pub, tpl_name, job_pub, uname in exp_rows:
        if not _can_user_view_export_run(run, current_user=current_user, scope=scope):
            continue
        visible_runs.append(run)
        export_items.append(
            _export_run_to_item(
                run,
                template_pub=str(tpl_pub) if tpl_pub else None,
                template_name=str(tpl_name) if tpl_name else None,
                job_pub=str(job_pub) if job_pub else None,
                requested_by_username=str(uname) if uname else None,
            )
        )

    schedules: list[ReportScheduleSummary] = []
    if "jobs:view" in current_user.permissions:
        sched_stmt = (
            select(JobSchedule, OrgLocation.public_id, OrgLocation.location_name, AuthUser.username)
            .outerjoin(OrgLocation, JobSchedule.location_id == OrgLocation.id)
            .outerjoin(AuthUser, JobSchedule.created_by_user_id == AuthUser.id)
            .where(
                JobSchedule.source_namespace == profile.source_namespace,
                JobSchedule.job_type == "REPORT_SNAPSHOT",
            )
            .order_by(JobSchedule.is_enabled.desc(), JobSchedule.updated_at.desc(), JobSchedule.id.desc())
            .limit(30)
        )
        if scope.enforced and not scope.has_all_access:
            if scope.allowed_location_ids:
                sched_stmt = sched_stmt.where(
                    JobSchedule.location_id.in_(list(scope.allowed_location_ids))
                )
            else:
                sched_stmt = sched_stmt.where(JobSchedule.id == -1)
        for srow, loc_pub, loc_name, uname in session.execute(sched_stmt).all():
            if srow.target_ref and not _user_has_report_permission(current_user, srow.target_ref):
                continue
            schedules.append(
                ReportScheduleSummary(
                    schedule_id=srow.public_id,
                    name=srow.name,
                    description=srow.description,
                    job_type="REPORT_SNAPSHOT",
                    target_ref=srow.target_ref,
                    target_label=REPORT_TITLES.get(srow.target_ref, srow.target_ref)  # type: ignore[arg-type]
                    if srow.target_ref
                    else None,
                    location_public_id=str(loc_pub) if loc_pub else None,
                    location_name=str(loc_name) if loc_name else None,
                    interval_minutes=srow.interval_minutes,
                    timezone=srow.timezone,
                    is_enabled=bool(srow.is_enabled),
                    max_retries=srow.max_retries,
                    retry_backoff_seconds=srow.retry_backoff_seconds,
                    next_run_at=srow.next_run_at,
                    last_run_at=srow.last_run_at,
                    last_success_at=srow.last_success_at,
                    last_status=srow.last_status,
                    last_duration_ms=srow.last_duration_ms,
                    last_error_code=srow.last_error_code,
                    last_error_message=srow.last_error_message,
                    consecutive_failures=srow.consecutive_failures,
                    created_by_username=str(uname) if uname else None,
                    created_at=srow.created_at,
                    updated_at=srow.updated_at,
                )
            )

    policy = get_or_create_delivery_policy(session, source_namespace=profile.source_namespace)
    tenant_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
        allow_suspended=True,
    )
    brand_profile: ReportBrandProfilePublic | None = None
    if tenant_ctx is not None:
        _plan, _ent, brand = get_effective_tenant_entitlements(
            session,
            tenant_db_id=tenant_ctx.tenant_db_id,
        )
        brand_profile = ReportBrandProfilePublic(
            brand_display_name=brand.brand_display_name,
            brand_tagline_vi=brand.brand_tagline_vi,
            primary_color_hex=brand.primary_color_hex,
            secondary_color_hex=brand.secondary_color_hex,
            accent_color_hex=brand.accent_color_hex,
            logo_url=brand.logo_url,
            report_header_footer_vi=brand.report_header_footer_vi,
            enforce_brand_on_reports=bool(brand.enforce_brand_on_reports),
        )
    session.commit()
    session.refresh(policy)

    delivery_logs: list[ReportDeliveryLogItem] = []
    visible_run_ids = [r.id for r in visible_runs]
    if visible_run_ids:
        log_rows = session.execute(
            select(ReportDeliveryLog, ReportExportRun.public_id, AuthUser.username)
            .join(ReportExportRun, ReportDeliveryLog.export_run_id == ReportExportRun.id)
            .outerjoin(AuthUser, ReportDeliveryLog.requested_by_user_id == AuthUser.id)
            .where(
                ReportDeliveryLog.source_namespace == profile.source_namespace,
                ReportDeliveryLog.export_run_id.in_(visible_run_ids),
            )
            .order_by(ReportDeliveryLog.attempted_at.desc(), ReportDeliveryLog.id.desc())
            .limit(40)
        ).all()
        for lrow, exp_pub, uname in log_rows:
            delivery_logs.append(
                ReportDeliveryLogItem(
                    delivery_id=lrow.public_id,
                    export_id=str(exp_pub),
                    recipient_email=lrow.recipient_email,
                    subject=lrow.subject,
                    delivery_status=lrow.delivery_status,  # type: ignore[arg-type]
                    status_reason=lrow.status_reason,
                    requested_by_username=str(uname) if uname else None,
                    attempted_at=lrow.attempted_at,
                    delivered_at=lrow.delivered_at,
                )
            )

    return ReportsWorkspaceResponse(
        source_namespace=profile.source_namespace,
        templates=templates,
        export_runs=export_items,
        schedules=schedules,
        delivery_policy=_policy_to_public(policy, settings=settings),
        delivery_logs=delivery_logs,
        brand_profile=brand_profile,
    )


def create_report_template(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateReportTemplateRequest,
    commit: bool = True,
) -> ReportTemplateItem:
    """Create a saved report template at v1 with validated filters and RBAC/scope check."""
    ensure_user_can_access_report(current_user, payload.report_type)
    if payload.is_shared and "reports:manage" not in current_user.permissions:
        raise ReportTemplateForbiddenError(
            "Chỉ tài khoản quản lý báo cáo mới được chia sẻ mẫu báo cáo dùng chung."
        )

    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    norm_filters = _validate_and_normalize_template_filters(payload.report_type, payload.filters)
    norm_filters, _ = _resolve_pinned_location_for_scope(
        session,
        source_namespace=profile.source_namespace,
        scope=scope,
        report_type=payload.report_type,
        filters=norm_filters,
        require_explicit_for_artifact=False,
    )
    # Also verify channel-to-location compatibility when org scope is active
    _resolve_report_location_scope(
        settings,
        report_type=payload.report_type,
        filters=norm_filters,
        current_user=current_user,
        db_session=session,
    )

    filters_serialized = norm_filters.model_dump_json()
    now = _utc_now()
    tpl = ReportTemplate(
        public_id=_gen_id("rtpl"),
        source_namespace=profile.source_namespace,
        owner_user_id=current_user.id,
        template_name=payload.template_name.strip(),
        description=payload.description.strip() if payload.description and payload.description.strip() else None,
        report_type=payload.report_type,
        default_format=payload.default_format,
        filters_json=filters_serialized,
        location_id=norm_filters.location_id,
        is_shared=payload.is_shared,
        status="ACTIVE",
        current_version=1,
        created_at=now,
        updated_at=now,
    )
    session.add(tpl)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise ReportTemplateConflictError(
            f"Mẫu báo cáo '{payload.template_name.strip()}' đã tồn tại trong tài khoản của bạn."
        ) from exc

    v1 = ReportTemplateVersion(
        public_id=_gen_id("rtpv"),
        template_id=tpl.id,
        version_number=1,
        report_type=payload.report_type,
        default_format=payload.default_format,
        filters_json=filters_serialized,
        change_note=(
            payload.change_note.strip()
            if payload.change_note and payload.change_note.strip()
            else "Khởi tạo mẫu báo cáo (phiên bản 1)."
        ),
        created_by_user_id=current_user.id,
        created_at=now,
    )
    session.add(v1)
    if commit:
        session.commit()
        session.refresh(tpl)
        session.refresh(v1)
    else:
        session.flush()
    return _template_to_item(
        tpl,
        current_user_id=current_user.id,
        owner_username=current_user.username,
        version_rows=[(v1, current_user.username)],
    )


def update_report_template(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    template_public_id: str,
    payload: UpdateReportTemplateRequest,
) -> ReportTemplateItem:
    """Revise a report template and append an immutable incremented version snapshot."""
    profile = resolve_sales_source_profile(settings, None)
    tpl = session.scalar(
        select(ReportTemplate)
        .where(
            ReportTemplate.source_namespace == profile.source_namespace,
            ReportTemplate.public_id == template_public_id,
        )
        .with_for_update()
    )
    if tpl is None:
        raise ReportTemplateNotFoundError()

    is_owner = tpl.owner_user_id == current_user.id
    can_manage = "reports:manage" in current_user.permissions
    if not is_owner and not (tpl.is_shared and can_manage):
        raise ReportTemplateForbiddenError()
    if payload.is_shared is True and not can_manage:
        raise ReportTemplateForbiddenError(
            "Chỉ tài khoản quản lý báo cáo mới được bật chia sẻ mẫu dùng chung."
        )

    next_report_type: ReportType = (
        payload.report_type
        if payload.report_type is not None
        else (tpl.report_type if tpl.report_type in VALID_REPORT_TYPES else "daily_revenue")  # type: ignore[assignment]
    )
    ensure_user_can_access_report(current_user, next_report_type)

    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    raw_filters = (
        payload.filters if payload.filters is not None else _parse_filters_json(tpl.filters_json)
    )
    norm_filters = _validate_and_normalize_template_filters(next_report_type, raw_filters)
    norm_filters, _ = _resolve_pinned_location_for_scope(
        session,
        source_namespace=profile.source_namespace,
        scope=scope,
        report_type=next_report_type,
        filters=norm_filters,
        require_explicit_for_artifact=False,
    )
    _resolve_report_location_scope(
        settings,
        report_type=next_report_type,
        filters=norm_filters,
        current_user=current_user,
        db_session=session,
    )

    next_format: ReportExportFormat = (
        payload.default_format
        if payload.default_format is not None
        else ("xlsx" if tpl.default_format == "xlsx" else "csv")
    )
    if payload.template_name is not None:
        tpl.template_name = payload.template_name.strip()
    if payload.description is not None:
        tpl.description = payload.description.strip() or None
    if payload.is_shared is not None:
        tpl.is_shared = payload.is_shared
    if payload.status is not None:
        tpl.status = payload.status

    now = _utc_now()
    filters_serialized = norm_filters.model_dump_json()
    next_ver_num = int(tpl.current_version) + 1
    tpl.report_type = next_report_type
    tpl.default_format = next_format
    tpl.filters_json = filters_serialized
    tpl.location_id = norm_filters.location_id
    tpl.current_version = next_ver_num
    tpl.updated_at = now

    ver_row = ReportTemplateVersion(
        public_id=_gen_id("rtpv"),
        template_id=tpl.id,
        version_number=next_ver_num,
        report_type=next_report_type,
        default_format=next_format,
        filters_json=filters_serialized,
        change_note=(
            payload.change_note.strip()
            if payload.change_note and payload.change_note.strip()
            else f"Cập nhật cấu hình mẫu sang phiên bản {next_ver_num}."
        ),
        created_by_user_id=current_user.id,
        created_at=now,
    )
    session.add(ver_row)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise ReportTemplateConflictError(
            "Tên mẫu báo cáo bị trùng trong không gian dữ liệu hiện tại."
        ) from exc

    owner_uname = session.scalar(
        select(AuthUser.username).where(AuthUser.id == tpl.owner_user_id)
    )
    ver_rows = session.execute(
        select(ReportTemplateVersion, AuthUser.username)
        .outerjoin(AuthUser, ReportTemplateVersion.created_by_user_id == AuthUser.id)
        .where(ReportTemplateVersion.template_id == tpl.id)
        .order_by(ReportTemplateVersion.version_number.desc())
    ).all()
    return _template_to_item(
        tpl,
        current_user_id=current_user.id,
        owner_username=str(owner_uname) if owner_uname else None,
        version_rows=[(v, str(u) if u else None) for v, u in ver_rows],
    )


def delete_report_template(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    template_public_id: str,
) -> None:
    profile = resolve_sales_source_profile(settings, None)
    tpl = session.scalar(
        select(ReportTemplate)
        .where(
            ReportTemplate.source_namespace == profile.source_namespace,
            ReportTemplate.public_id == template_public_id,
        )
        .with_for_update()
    )
    if tpl is None:
        raise ReportTemplateNotFoundError()
    is_owner = tpl.owner_user_id == current_user.id
    can_manage = "reports:manage" in current_user.permissions
    if not is_owner and not (tpl.is_shared and can_manage):
        raise ReportTemplateForbiddenError()
    session.delete(tpl)
    session.commit()


def record_interactive_export_run(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    export_format: ReportExportFormat,
    artifact_bytes: bytes,
    safe_filename: str,
    full_report: ReportPreviewResponse,
    template_public_id: str | None = None,
) -> ReportExportRun:
    """Persist an interactive XLSX/CSV export artifact and audit record into report_export_runs."""
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    pinned_filters, _ = _resolve_pinned_location_for_scope(
        session,
        source_namespace=profile.source_namespace,
        scope=scope,
        report_type=full_report.report_type,
        filters=full_report.applied_filters,
        require_explicit_for_artifact=True,
    )

    tpl_id: int | None = None
    tpl_ver: int | None = None
    if template_public_id:
        tpl = session.scalar(
            select(ReportTemplate).where(
                ReportTemplate.source_namespace == profile.source_namespace,
                ReportTemplate.public_id == template_public_id,
            )
        )
        if tpl is not None and _can_user_view_template(tpl, current_user=current_user, scope=scope):
            tpl_id = tpl.id
            tpl_ver = tpl.current_version

    export_pub = _gen_id("rexp")
    ns_slug = _SAFE_NS_RE.sub("_", profile.source_namespace)
    relpath = f"reports_snapshots/{ns_slug}/{export_pub}_{safe_filename}"
    abs_target = resolve_safe_lakehouse_path(settings.lakehouse_dir, relpath)
    _atomic_write_bytes(abs_target, artifact_bytes)
    sha256_hex = hashlib.sha256(artifact_bytes).hexdigest()
    now = _utc_now()

    run = ReportExportRun(
        public_id=export_pub,
        source_namespace=profile.source_namespace,
        template_id=tpl_id,
        template_version=tpl_ver,
        platform_job_id=None,
        report_type=full_report.report_type,
        report_title=full_report.report_title,
        export_format=export_format,
        trigger_type="INTERACTIVE",
        filters_json=pinned_filters.model_dump_json(),
        location_id=pinned_filters.location_id,
        source_layer=full_report.source_layer,
        data_classification=full_report.data_classification,
        metric_registry_version=full_report.metric_registry_version,
        snapshot_token=full_report.snapshot_token,
        snapshot_label=full_report.snapshot_label,
        row_count=full_report.summary.total_rows,
        file_size_bytes=len(artifact_bytes),
        artifact_relpath=relpath,
        artifact_filename=safe_filename,
        artifact_sha256=sha256_hex,
        status="SUCCEEDED",
        delivery_status="NOT_REQUESTED",
        requested_recipients_json="[]",
        requested_by_user_id=current_user.id,
        created_at=now,
        completed_at=now,
    )
    session.add(run)
    session.commit()
    session.refresh(run)
    return run


def enqueue_report_export_job(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: EnqueueReportExportRequest,
    wake_worker: Callable[[], None] | None = None,
) -> ReportExportRunItem:
    """Queue an asynchronous REPORT_SNAPSHOT job via PlatformJobWorker with full filter/version lineage."""
    ensure_user_can_access_report(current_user, payload.report_type)
    if payload.recipients and "reports:manage" not in current_user.permissions:
        raise ReportTemplateForbiddenError(
            "Chỉ tài khoản quản lý báo cáo mới được đính kèm người nhận thư điện tử khi tạo tác vụ xuất nền."
        )

    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )

    tpl: ReportTemplate | None = None
    effective_report_type = payload.report_type
    effective_format = payload.export_format
    raw_filters = payload.filters
    if payload.template_id:
        tpl = session.scalar(
            select(ReportTemplate).where(
                ReportTemplate.source_namespace == profile.source_namespace,
                ReportTemplate.public_id == payload.template_id,
            )
        )
        if tpl is None:
            raise ReportTemplateNotFoundError()
        if not _can_user_view_template(tpl, current_user=current_user, scope=scope):
            raise ReportTemplateForbiddenError()
        effective_report_type = tpl.report_type  # type: ignore[assignment]
        ensure_user_can_access_report(current_user, effective_report_type)
        if raw_filters == ReportFilterState():
            raw_filters = _parse_filters_json(tpl.filters_json)

    norm_filters = _validate_and_normalize_template_filters(effective_report_type, raw_filters)
    norm_filters, loc_row = _resolve_pinned_location_for_scope(
        session,
        source_namespace=profile.source_namespace,
        scope=scope,
        report_type=effective_report_type,
        filters=norm_filters,
        require_explicit_for_artifact=True,
    )
    _resolve_report_location_scope(
        settings,
        report_type=effective_report_type,
        filters=norm_filters,
        current_user=current_user,
        db_session=session,
    )

    if payload.idempotency_key and payload.idempotency_key.strip():
        existing_job = session.scalar(
            select(PlatformJob).where(
                PlatformJob.source_namespace == profile.source_namespace,
                PlatformJob.idempotency_key == payload.idempotency_key.strip(),
            )
        )
        if existing_job is not None:
            existing_run = session.scalar(
                select(ReportExportRun).where(
                    ReportExportRun.platform_job_id == existing_job.id
                )
            )
            if existing_run is not None:
                return _export_run_to_item(
                    existing_run,
                    template_pub=tpl.public_id if tpl else None,
                    template_name=tpl.template_name if tpl else None,
                    job_pub=existing_job.public_id,
                    requested_by_username=current_user.username,
                )

    export_pub = _gen_id("rexp")
    job_params = {
        "report_type": effective_report_type,
        "export_format": effective_format,
        "filters": json.loads(norm_filters.model_dump_json()),
        "export_run_public_id": export_pub,
        "template_public_id": tpl.public_id if tpl else None,
        "template_version": tpl.current_version if tpl else None,
        "recipients": payload.recipients,
    }
    now = _utc_now()
    pjob = PlatformJob(
        public_id=_gen_id("pjob"),
        source_namespace=profile.source_namespace,
        schedule_id=None,
        job_type="REPORT_SNAPSHOT",
        trigger_type="MANUAL",
        target_ref=effective_report_type,
        location_id=loc_row.id if loc_row else None,
        params_json=json.dumps(job_params, ensure_ascii=False),
        status="QUEUED",
        checkpoint="QUEUED",
        attempt_count=0,
        max_attempts=2,
        idempotency_key=(
            payload.idempotency_key.strip()
            if payload.idempotency_key and payload.idempotency_key.strip()
            else None
        ),
        requested_by_user_id=current_user.id,
        created_at=now,
        updated_at=now,
    )
    session.add(pjob)
    session.flush()

    initial_delivery: ReportDeliveryAttemptStatus = (
        "PENDING" if payload.recipients else "NOT_REQUESTED"
    )
    run = ReportExportRun(
        public_id=export_pub,
        source_namespace=profile.source_namespace,
        template_id=tpl.id if tpl else None,
        template_version=tpl.current_version if tpl else None,
        platform_job_id=pjob.id,
        report_type=effective_report_type,
        report_title=REPORT_TITLES[effective_report_type],
        export_format=effective_format,
        trigger_type="QUEUED_JOB",
        filters_json=norm_filters.model_dump_json(),
        location_id=norm_filters.location_id,
        metric_registry_version="1.0.0",
        status="QUEUED",
        delivery_status=initial_delivery,
        requested_recipients_json=json.dumps(payload.recipients, ensure_ascii=False),
        requested_by_user_id=current_user.id,
        created_at=now,
    )
    session.add(run)
    session.commit()
    session.refresh(run)
    session.refresh(pjob)

    if wake_worker is not None:
        wake_worker()

    return _export_run_to_item(
        run,
        template_pub=tpl.public_id if tpl else None,
        template_name=tpl.template_name if tpl else None,
        job_pub=pjob.public_id,
        requested_by_username=current_user.username,
    )


def download_report_export_artifact(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    export_public_id: str,
) -> tuple[bytes, str, str, str | None]:
    """Re-verify live permissions + location scope + SHA-256 and return (bytes, filename, media_type, snapshot_token)."""
    profile = resolve_sales_source_profile(settings, None)
    run = session.scalar(
        select(ReportExportRun).where(
            ReportExportRun.source_namespace == profile.source_namespace,
            ReportExportRun.public_id == export_public_id,
        )
    )
    if run is None or run.status != "SUCCEEDED" or not run.artifact_relpath or not run.artifact_filename:
        raise ReportExportRunNotFoundError()

    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    _assert_user_can_access_export_run(run, current_user=current_user, scope=scope)

    abs_path = resolve_safe_lakehouse_path(settings.lakehouse_dir, run.artifact_relpath)
    if not abs_path.is_file():
        raise ReportExportRunNotFoundError("Tệp kết xuất báo cáo không còn tồn tại trong kho lưu trữ.")
    raw_bytes = abs_path.read_bytes()
    if run.artifact_sha256 and hashlib.sha256(raw_bytes).hexdigest() != run.artifact_sha256:
        raise ReportDeliveryBlockedError(
            "Tệp báo cáo lưu trữ không khớp mã kiểm tra toàn vẹn ban đầu.",
            error_code="REPORT_ARTIFACT_CHECKSUM_MISMATCH",
            status_code=status.HTTP_409_CONFLICT,
        )
    media_type = (
        XLSX_MEDIA_TYPE if run.export_format == "xlsx" else "text/csv; charset=utf-8"
    )
    return raw_bytes, run.artifact_filename, media_type, run.snapshot_token


def update_report_delivery_policy(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: UpdateReportDeliveryPolicyRequest,
) -> ReportDeliveryPolicyPublic:
    if "reports:manage" not in current_user.permissions:
        raise RolePermissionDeniedError()
    tenant_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
    )
    assert_tenant_entitlement(
        session,
        tenant_ctx=tenant_ctx,
        feature_key="scheduled_reports",
        feature_label_vi="Chính sách gửi báo cáo định kỳ",
    )
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError(
            "Cập nhật chính sách gửi thư toàn không gian dữ liệu yêu cầu quyền phạm vi toàn hệ thống."
        )

    policy = get_or_create_delivery_policy(
        session,
        source_namespace=profile.source_namespace,
        for_update=True,
    )
    policy.is_enabled = payload.is_enabled
    policy.authorized_recipients_json = json.dumps(
        payload.authorized_recipients,
        ensure_ascii=False,
    )
    policy.require_non_empty_rows = payload.require_non_empty_rows
    policy.notes = payload.notes.strip() if payload.notes and payload.notes.strip() else None
    policy.updated_by_user_id = current_user.id
    policy.updated_at = _utc_now()
    session.commit()
    session.refresh(policy)
    return _policy_to_public(policy, settings=settings)


def _default_smtp_sender(settings: Settings, message: EmailMessage) -> None:
    with smtplib.SMTP(
        settings.report_smtp_host.strip(),
        int(settings.report_smtp_port),
        timeout=10,
    ) as client:
        if settings.report_smtp_use_tls:
            client.starttls()
        if settings.report_smtp_username.strip():
            client.login(
                settings.report_smtp_username.strip(),
                settings.report_smtp_password,
            )
        client.send_message(message)


def attempt_report_email_delivery(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    export_public_id: str,
    payload: TriggerReportDeliveryRequest,
    smtp_sender: SmtpSenderFn | None = None,
    raise_on_failure: bool = True,
) -> list[ReportDeliveryLogItem]:
    """Fail-closed report email delivery: only sends when SMTP READY + policy enabled + recipient allowlisted.

    Provider errors record FAILED_PROVIDER (delivered_at=None) and NEVER mark DELIVERED.
    """
    if "reports:manage" not in current_user.permissions:
        raise RolePermissionDeniedError()

    profile = resolve_sales_source_profile(settings, None)
    run = session.scalar(
        select(ReportExportRun)
        .where(
            ReportExportRun.source_namespace == profile.source_namespace,
            ReportExportRun.public_id == export_public_id,
        )
        .with_for_update()
    )
    if run is None or run.status != "SUCCEEDED" or not run.artifact_relpath or not run.artifact_filename:
        raise ReportExportRunNotFoundError()

    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    _assert_user_can_access_export_run(run, current_user=current_user, scope=scope)

    abs_path = resolve_safe_lakehouse_path(settings.lakehouse_dir, run.artifact_relpath)
    if not abs_path.is_file():
        raise ReportExportRunNotFoundError("Tệp báo cáo đính kèm không còn tồn tại trong kho lưu trữ.")
    artifact_bytes = abs_path.read_bytes()
    if run.artifact_sha256 and hashlib.sha256(artifact_bytes).hexdigest() != run.artifact_sha256:
        raise ReportDeliveryBlockedError(
            "Tệp báo cáo không khớp mã kiểm tra toàn vẹn ban đầu, từ chối gửi thư.",
            error_code="REPORT_ARTIFACT_CHECKSUM_MISMATCH",
            status_code=status.HTTP_409_CONFLICT,
        )

    policy = get_or_create_delivery_policy(session, source_namespace=profile.source_namespace)
    provider_status, provider_msg, sender_addr = resolve_delivery_provider_status(settings)
    allowlist_set = set(_parse_str_list_json(policy.authorized_recipients_json))
    sender_fn = smtp_sender or _default_smtp_sender

    subject = f"[Retail Decision AI] {run.report_title} ({run.export_format.upper()})"
    body_lines = [
        f"Kính gửi,",
        "",
        f"Hệ thống Retail Decision AI gửi đính kèm tệp báo cáo đã kiểm chứng:",
        f"- Báo cáo: {run.report_title}",
        f"- Định dạng: {run.export_format.upper()}",
        f"- Phiên chụp đối chiếu: {run.snapshot_label or 'Theo phiên hiện hành'}",
        f"- Số dòng dữ liệu: {run.row_count if run.row_count is not None else 0}",
        f"- Phiên bản bộ chỉ số: {run.metric_registry_version}",
        "",
        "Trân trọng,",
        "Retail Decision AI",
    ]
    body_text = "\n".join(body_lines)
    maintype, subtype = (
        ("application", "vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        if run.export_format == "xlsx"
        else ("text", "csv")
    )

    created_logs: list[ReportDeliveryLog] = []
    any_failed_provider = False
    first_block_status: ReportDeliveryAttemptStatus | None = None
    first_block_reason: str | None = None

    for recipient in payload.recipients:
        now = _utc_now()
        if provider_status != "READY" or not sender_addr:
            d_status = "BLOCKED_SERVICE_DISABLED"
            reason = provider_msg
            delivered_ts = None
        elif not policy.is_enabled:
            d_status = "BLOCKED_POLICY_DISABLED"
            reason = "Chính sách gửi thư báo cáo đang tắt cho không gian dữ liệu hiện tại."
            delivered_ts = None
        elif policy.require_non_empty_rows and (run.row_count or 0) <= 0:
            d_status = "BLOCKED_POLICY_DISABLED"
            reason = "Báo cáo không có dòng dữ liệu phát sinh trong khi chính sách yêu cầu chỉ gửi khi có số liệu."
            delivered_ts = None
        elif recipient.lower() not in allowlist_set:
            d_status = "BLOCKED_RECIPIENT_NOT_AUTHORIZED"
            reason = f"Địa chỉ '{recipient}' không nằm trong danh sách người nhận được ủy quyền."
            delivered_ts = None
        else:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = sender_addr
            msg["To"] = recipient
            msg.set_content(body_text, charset="utf-8")
            msg.add_attachment(
                artifact_bytes,
                maintype=maintype,
                subtype=subtype,
                filename=run.artifact_filename,
            )
            try:
                sender_fn(settings, msg)
                d_status = "DELIVERED"
                reason = "Đã chuyển giao thành công tới máy chủ thư điện tử được ủy quyền."
                delivered_ts = _utc_now()
            except Exception:
                d_status = "FAILED_PROVIDER"
                reason = "Máy chủ thư điện tử từ chối hoặc gặp lỗi kết nối khi chuyển giao tệp báo cáo."
                delivered_ts = None
                any_failed_provider = True

        if d_status != "DELIVERED" and first_block_status is None:
            first_block_status = d_status  # type: ignore[assignment]
            first_block_reason = reason

        log_row = ReportDeliveryLog(
            public_id=_gen_id("rdlv"),
            source_namespace=profile.source_namespace,
            export_run_id=run.id,
            recipient_email=recipient,
            subject=subject,
            delivery_status=d_status,
            status_reason=reason,
            requested_by_user_id=current_user.id,
            attempted_at=now,
            delivered_at=delivered_ts,
        )
        session.add(log_row)
        created_logs.append(log_row)

    if first_block_status is None:
        run.delivery_status = "DELIVERED"
        run.delivery_detail = f"Đã gửi thành công tới {len(created_logs)} địa chỉ được ủy quyền."
    else:
        run.delivery_status = first_block_status
        run.delivery_detail = first_block_reason

    session.commit()
    for lrow in created_logs:
        session.refresh(lrow)

    out_items = [
        ReportDeliveryLogItem(
            delivery_id=lrow.public_id,
            export_id=run.public_id,
            recipient_email=lrow.recipient_email,
            subject=lrow.subject,
            delivery_status=lrow.delivery_status,  # type: ignore[arg-type]
            status_reason=lrow.status_reason,
            requested_by_username=current_user.username,
            attempted_at=lrow.attempted_at,
            delivered_at=lrow.delivered_at,
        )
        for lrow in created_logs
    ]

    if raise_on_failure and first_block_status is not None:
        http_code = (
            status.HTTP_502_BAD_GATEWAY
            if any_failed_provider
            else status.HTTP_422_UNPROCESSABLE_ENTITY
        )
        raise ReportDeliveryBlockedError(
            first_block_reason or "Chưa thể gửi thư điện tử báo cáo.",
            error_code=first_block_status,
            status_code=http_code,
        )
    return out_items
