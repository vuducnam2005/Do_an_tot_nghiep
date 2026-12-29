from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import secrets
from typing import Callable

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    AppServiceError,
    JobNotFoundError,
    JobScheduleConflictError,
    JobValidationError,
    LocationAccessDeniedError,
    RolePermissionDeniedError,
    SalesImportConflictError,
)
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import load_active_gold_snapshot, resolve_safe_lakehouse_path
from app.ml.repository import ForecastRepository
from app.modules.analytics.reports_schemas import ReportExportFormat, ReportType
from app.modules.analytics.reports_service import REPORT_TITLES, ensure_user_can_access_report
from app.modules.analytics.xlsx_writer import XLSX_MEDIA_TYPE
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS
from app.modules.jobs.models import (
    IngestionReopenEvent,
    JobSchedule,
    PlatformJob,
)
from app.modules.jobs.policy import get_or_create_ingestion_policy, is_reopen_window_active
from app.modules.jobs.schemas import (
    CapabilityItem,
    CreateScheduleRequest,
    DomainFreshnessSummary,
    EnqueueJobRequest,
    IngestionPolicyPublic,
    JobScheduleItem,
    JobsOverviewResponse,
    MultiFileQueueGroupItem,
    PlatformJobItem,
    PlatformJobType,
    ReopenEventItem,
    ReopenWatermarkRequest,
    ScheduleJobType,
    UnifiedTaskItem,
    UpdateIngestionPolicyRequest,
    UpdateScheduleRequest,
)
from app.modules.organization.access import UserLocationScope, resolve_user_location_scope_from_session
from app.modules.organization.models import OrgLocation
from app.modules.sales.models import SalesImportBatch, SalesImportJob, SalesPublishState
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sales.service import enqueue_import_retry
from app.modules.sources.models import DataSource
from app.modules.sources.schemas import PULL_CONNECTOR_TYPES
from app.modules.tenant.context import (
    TenantExecutionContext,
    assert_resource_accessible_in_tenant,
    bind_resource_to_tenant,
    enforce_tenant_quota,
    filter_accessible_resource_ids,
    resolve_execution_tenant_context,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


_REPORT_LABELS: dict[ReportType, str] = dict(REPORT_TITLES)

_JOB_TYPE_TITLES: dict[PlatformJobType, str] = {
    "SOURCE_SYNC": "Đồng bộ nguồn kết nối ngoài",
    "REPORT_SNAPSHOT": "Chụp nhanh báo cáo định kỳ",
    "ML_FORECAST_RETRAIN": "Huấn luyện lại dự báo doanh thu",
    "ALERT_EVALUATION": "Quét và cập nhật hộp thư cảnh báo",
    "STOCK_RECONCILIATION": "Đối soát tồn kho",
}


def _resolve_location_if_given(
    session: Session,
    *,
    source_namespace: str,
    location_public_id: str | None,
    scope: UserLocationScope,
) -> OrgLocation | None:
    if not location_public_id or not location_public_id.strip():
        if scope.enforced and not scope.has_all_access:
            raise LocationAccessDeniedError(
                "Tài khoản phân quyền theo chi nhánh cần chọn cụ thể một chi nhánh thuộc phạm vi phụ trách."
            )
        return None
    loc = session.scalar(
        select(OrgLocation).where(
            OrgLocation.source_namespace == source_namespace,
            OrgLocation.public_id == location_public_id.strip(),
        )
    )
    if loc is None:
        raise JobValidationError("Không tìm thấy đơn vị hoặc chi nhánh đã chọn.")
    if scope.enforced and not scope.has_all_access and loc.id not in scope.allowed_location_ids:
        raise LocationAccessDeniedError("Bạn không có quyền thao tác với đơn vị này.")
    return loc


def _ensure_job_scope_access(location_id: int | None, *, scope: UserLocationScope) -> None:
    if not scope.enforced or scope.has_all_access:
        return
    if location_id is None or location_id not in scope.allowed_location_ids:
        raise LocationAccessDeniedError("Bạn không có quyền truy cập lịch hoặc tác vụ này.")


def _validate_target_binding(
    session: Session,
    *,
    source_namespace: str,
    job_type: PlatformJobType,
    target_ref: str | None,
    report_type: ReportType | None,
    export_format: ReportExportFormat = "csv",
    scope: UserLocationScope,
    current_user: AuthUserPublic,
    tenant_ctx: TenantExecutionContext | None = None,
) -> tuple[str | None, dict[str, object]]:
    if job_type == "SOURCE_SYNC":
        src = session.scalar(
            select(DataSource).where(
                DataSource.source_namespace == source_namespace,
                DataSource.public_id == (target_ref or "").strip(),
            )
        )
        if src is None:
            raise JobValidationError("Không tìm thấy nguồn dữ liệu đã chọn.")
        assert_resource_accessible_in_tenant(
            session,
            tenant_ctx=tenant_ctx,
            resource_type="SOURCE",
            resource_ref_id=src.public_id,
        )
        if src.connector_type not in PULL_CONNECTOR_TYPES:
            raise JobValidationError("Chỉ hỗ trợ lập lịch kéo dữ liệu cho các đầu nối đọc tăng dần.")
        if scope.enforced and not scope.has_all_access:
            if src.location_id is None or src.location_id not in scope.allowed_location_ids:
                raise LocationAccessDeniedError("Bạn không có quyền lập lịch cho nguồn dữ liệu ngoài phạm vi chi nhánh.")
        return src.public_id, {"source_name": src.name}

    if job_type == "REPORT_SNAPSHOT":
        chosen_report: ReportType = (report_type or target_ref)  # type: ignore[assignment]
        ensure_user_can_access_report(current_user, chosen_report)
        if (
            chosen_report == "revenue_forecast_7d"
            and scope.enforced
            and not scope.has_all_access
        ):
            raise LocationAccessDeniedError(
                "Báo cáo toàn hệ thống yêu cầu quyền truy cập tất cả chi nhánh."
            )
        return chosen_report, {
            "report_type": chosen_report,
            "export_format": export_format,
        }

    if job_type == "ALERT_EVALUATION":
        if scope.enforced and not scope.has_all_access:
            raise LocationAccessDeniedError(
                "Quét quy tắc cảnh báo toàn hệ thống yêu cầu quyền truy cập tất cả chi nhánh."
            )
        return "alert_rules", {"deduplicated": True}

    if job_type == "STOCK_RECONCILIATION":
        if scope.enforced and not scope.has_all_access:
            raise LocationAccessDeniedError("Đối soát tồn kho toàn chuỗi yêu cầu quyền truy cập tất cả chi nhánh.")
        return "stock", {}

    # ML_FORECAST_RETRAIN applies system-wide to active Gold snapshot -> forbidden for strictly scoped branch users
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError("Huấn luyện lại mô hình toàn hệ thống yêu cầu quyền truy cập tất cả chi nhánh.")
    return "active_snapshot", {"missing_day_policy": "reject"}


def _decode_json_dict(raw: str | None) -> dict[str, object] | None:
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except (ValueError, TypeError):
        return None


def _schedule_to_item(
    row: JobSchedule,
    *,
    source_name_map: dict[str, str],
    location_pub: str | None,
    location_name: str | None,
    created_by_username: str | None,
) -> JobScheduleItem:
    target_label: str | None = None
    if row.job_type == "SOURCE_SYNC" and row.target_ref:
        target_label = source_name_map.get(row.target_ref, row.target_ref)
    elif row.job_type == "REPORT_SNAPSHOT" and row.target_ref:
        target_label = _REPORT_LABELS.get(row.target_ref, row.target_ref)  # type: ignore[arg-type]
    elif row.job_type == "ML_FORECAST_RETRAIN":
        target_label = "Phiên bản dữ liệu bán hàng đang kích hoạt"

    return JobScheduleItem(
        schedule_id=row.public_id,
        name=row.name,
        description=row.description,
        job_type=row.job_type,  # type: ignore[arg-type]
        target_ref=row.target_ref,
        target_label=target_label,
        location_public_id=location_pub,
        location_name=location_name,
        interval_minutes=row.interval_minutes,
        timezone=row.timezone,
        is_enabled=row.is_enabled,
        max_retries=row.max_retries,
        retry_backoff_seconds=row.retry_backoff_seconds,
        next_run_at=row.next_run_at,
        last_run_at=row.last_run_at,
        last_success_at=row.last_success_at,
        last_status=row.last_status,  # type: ignore[arg-type]
        last_duration_ms=row.last_duration_ms,
        last_error_code=row.last_error_code,
        last_error_message=row.last_error_message,
        consecutive_failures=row.consecutive_failures,
        created_by_username=created_by_username,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _platform_job_to_item(
    row: PlatformJob,
    *,
    schedule_pub: str | None,
    schedule_name: str | None,
    location_pub: str | None,
    location_name: str | None,
    requested_by_username: str | None,
) -> PlatformJobItem:
    return PlatformJobItem(
        job_id=row.public_id,
        job_type=row.job_type,  # type: ignore[arg-type]
        trigger_type=row.trigger_type,  # type: ignore[arg-type]
        target_ref=row.target_ref,
        schedule_id=schedule_pub,
        schedule_name=schedule_name,
        location_public_id=location_pub,
        location_name=location_name,
        status=row.status,  # type: ignore[arg-type]
        checkpoint=row.checkpoint,  # type: ignore[arg-type]
        attempt_count=row.attempt_count,
        max_attempts=row.max_attempts,
        duration_ms=row.duration_ms,
        summary=_decode_json_dict(row.result_summary_json),
        has_artifact=bool(row.artifact_relpath),
        artifact_filename=row.artifact_filename,
        error_code=row.error_code,
        error_message=row.error_message,
        requested_by_username=requested_by_username,
        created_at=row.created_at,
        started_at=row.started_at,
        finished_at=row.finished_at,
    )


def _platform_to_unified(item: PlatformJobItem) -> UnifiedTaskItem:
    title = _JOB_TYPE_TITLES[item.job_type]
    if item.schedule_name:
        title = f"{title} · {item.schedule_name}"
    elif item.job_type == "REPORT_SNAPSHOT" and item.target_ref in _REPORT_LABELS:
        title = f"{title} ({_REPORT_LABELS[item.target_ref]})"  # type: ignore[index]

    return UnifiedTaskItem(
        task_id=item.job_id,
        task_source="PLATFORM",
        job_type=item.job_type,
        trigger_type=item.trigger_type,
        title=title,
        target_ref=item.target_ref,
        schedule_id=item.schedule_id,
        schedule_name=item.schedule_name,
        batch_id=None,
        batch_group_id=None,
        location_public_id=item.location_public_id,
        location_name=item.location_name,
        status=item.status,
        checkpoint=item.checkpoint,
        attempt_count=item.attempt_count,
        max_attempts=item.max_attempts,
        duration_ms=item.duration_ms,
        summary=item.summary,
        has_artifact=item.has_artifact,
        artifact_filename=item.artifact_filename,
        error_code=item.error_code,
        error_message=item.error_message,
        requested_by_username=item.requested_by_username,
        created_at=item.created_at,
        started_at=item.started_at,
        finished_at=item.finished_at,
        can_retry=item.status in ("FAILED", "CANCELLED"),
        can_cancel=item.status in ("QUEUED", "RUNNING"),
    )


def _policy_to_public(policy, *, now: datetime | None = None) -> IngestionPolicyPublic:
    ref_now = now or _utc_now()
    active_win = is_reopen_window_active(
        policy,
        min_date=policy.reopen_start_date or date_min_fallback(ref_now),
        max_date=policy.reopen_end_date or date_min_fallback(ref_now),
        now=ref_now,
    )
    # Check strictly expiration timestamp when reopen window is set even if dates are broad
    window_active = bool(
        policy.reopen_expires_at is not None and policy.reopen_expires_at > ref_now
    ) and active_win
    return IngestionPolicyPublic(
        policy_id=policy.public_id,
        source_namespace=policy.source_namespace,
        watermark_date=policy.watermark_date,
        late_arrival_lookback_days=policy.late_arrival_lookback_days,
        late_arrival_action=policy.late_arrival_action,
        reopen_window_active=window_active,
        reopen_start_date=policy.reopen_start_date,
        reopen_end_date=policy.reopen_end_date,
        reopen_expires_at=policy.reopen_expires_at,
        reopen_reason=policy.reopen_reason,
        updated_at=policy.updated_at,
    )


def date_min_fallback(now: datetime):
    return now.date()


def create_schedule(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateScheduleRequest,
) -> JobScheduleItem:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    loc = _resolve_location_if_given(
        session,
        source_namespace=profile.source_namespace,
        location_public_id=payload.location_public_id,
        scope=scope,
    )
    tenant_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
    )
    target_ref, extra_params = _validate_target_binding(
        session,
        source_namespace=profile.source_namespace,
        job_type=payload.job_type,
        target_ref=payload.target_ref,
        report_type=payload.report_type,
        export_format=payload.export_format,
        scope=scope,
        current_user=current_user,
        tenant_ctx=tenant_ctx,
    )
    if loc is not None:
        extra_params["location_id"] = loc.public_id

    now = _utc_now()
    row = JobSchedule(
        public_id=_gen_id("jsch"),
        source_namespace=profile.source_namespace,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        job_type=payload.job_type,
        target_ref=target_ref,
        location_id=loc.id if loc else None,
        params_json=json.dumps(extra_params, ensure_ascii=False),
        interval_minutes=payload.interval_minutes,
        timezone="Asia/Ho_Chi_Minh",
        is_enabled=payload.is_enabled,
        max_retries=payload.max_retries,
        retry_backoff_seconds=payload.retry_backoff_seconds,
        next_run_at=(now + timedelta(minutes=payload.interval_minutes)) if payload.is_enabled else None,
        created_by_user_id=current_user.id,
        updated_by_user_id=current_user.id,
    )
    session.add(row)
    try:
        session.flush()
        if tenant_ctx is not None:
            bind_resource_to_tenant(
                session,
                tenant_db_id=tenant_ctx.tenant_db_id,
                workspace_db_id=tenant_ctx.workspace_db_id,
                resource_type="JOB",
                resource_ref_id=row.public_id,
                source_namespace=row.source_namespace,
            )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise JobScheduleConflictError(
            f"Tên lịch xử lý '{payload.name.strip()}' đã tồn tại."
        ) from exc
    session.refresh(row)

    src_map: dict[str, str] = {}
    if row.job_type == "SOURCE_SYNC" and row.target_ref and "source_name" in extra_params:
        src_map[row.target_ref] = str(extra_params["source_name"])

    return _schedule_to_item(
        row,
        source_name_map=src_map,
        location_pub=loc.public_id if loc else None,
        location_name=loc.location_name if loc else None,
        created_by_username=current_user.username,
    )


def update_schedule(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    schedule_public_id: str,
    payload: UpdateScheduleRequest,
) -> JobScheduleItem:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    row = session.scalar(
        select(JobSchedule)
        .where(
            JobSchedule.source_namespace == profile.source_namespace,
            JobSchedule.public_id == schedule_public_id,
        )
        .with_for_update()
    )
    if row is None:
        raise JobNotFoundError("Không tìm thấy lịch xử lý.")
    _ensure_job_scope_access(row.location_id, scope=scope)
    tenant_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
    )
    assert_resource_accessible_in_tenant(
        session,
        tenant_ctx=tenant_ctx,
        resource_type="JOB",
        resource_ref_id=row.public_id,
    )

    now = _utc_now()
    if payload.name is not None:
        row.name = payload.name.strip()
    if payload.description is not None:
        row.description = payload.description.strip() or None
    if payload.interval_minutes is not None:
        row.interval_minutes = payload.interval_minutes
        if row.is_enabled:
            row.next_run_at = now + timedelta(minutes=payload.interval_minutes)
    if payload.is_enabled is not None:
        row.is_enabled = payload.is_enabled
        row.next_run_at = (
            (now + timedelta(minutes=row.interval_minutes)) if payload.is_enabled else None
        )
    if payload.max_retries is not None:
        row.max_retries = payload.max_retries
    if payload.retry_backoff_seconds is not None:
        row.retry_backoff_seconds = payload.retry_backoff_seconds

    row.updated_by_user_id = current_user.id
    row.updated_at = now
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise JobScheduleConflictError("Tên lịch xử lý bị trùng.") from exc
    session.refresh(row)

    loc = (
        session.scalar(select(OrgLocation).where(OrgLocation.id == row.location_id))
        if row.location_id is not None
        else None
    )
    src_map: dict[str, str] = {}
    if row.job_type == "SOURCE_SYNC" and row.target_ref:
        src_name = session.scalar(
            select(DataSource.name).where(DataSource.public_id == row.target_ref)
        )
        if src_name:
            src_map[row.target_ref] = str(src_name)
    return _schedule_to_item(
        row,
        source_name_map=src_map,
        location_pub=loc.public_id if loc else None,
        location_name=loc.location_name if loc else None,
        created_by_username=current_user.username,
    )


def trigger_schedule_now(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    schedule_public_id: str,
    wake_worker: Callable[[], None] | None = None,
) -> PlatformJobItem:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    sched = session.scalar(
        select(JobSchedule)
        .where(
            JobSchedule.source_namespace == profile.source_namespace,
            JobSchedule.public_id == schedule_public_id,
        )
        .with_for_update()
    )
    if sched is None:
        raise JobNotFoundError("Không tìm thấy lịch xử lý.")
    _ensure_job_scope_access(sched.location_id, scope=scope)
    tenant_ctx_guard = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
    )
    assert_resource_accessible_in_tenant(
        session,
        tenant_ctx=tenant_ctx_guard,
        resource_type="JOB",
        resource_ref_id=sched.public_id,
    )

    active = session.scalar(
        select(PlatformJob).where(
            PlatformJob.schedule_id == sched.id,
            PlatformJob.status.in_(["QUEUED", "RUNNING"]),
        )
    )
    if active is not None:
        raise JobScheduleConflictError(
            "Lịch xử lý này đang có tác vụ chờ hoặc đang chạy; vui lòng đợi hoàn tất.",
            error_code="SCHEDULE_RUN_IN_PROGRESS",
        )

    now = _utc_now()
    tenant_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
    )
    enforce_tenant_quota(session, tenant_ctx=tenant_ctx, resource_kind="job")
    job = PlatformJob(
        public_id=_gen_id("pjob"),
        source_namespace=profile.source_namespace,
        schedule_id=sched.id,
        job_type=sched.job_type,
        trigger_type="MANUAL",
        target_ref=sched.target_ref,
        location_id=sched.location_id,
        params_json=sched.params_json,
        status="QUEUED",
        checkpoint="QUEUED",
        attempt_count=0,
        max_attempts=max(1, sched.max_retries + 1),
        requested_by_user_id=current_user.id,
    )
    sched.last_run_at = now
    sched.last_status = "QUEUED"
    sched.updated_at = now
    session.add(job)
    session.flush()
    if tenant_ctx is not None:
        bind_resource_to_tenant(
            session,
            tenant_db_id=tenant_ctx.tenant_db_id,
            workspace_db_id=tenant_ctx.workspace_db_id,
            resource_type="JOB",
            resource_ref_id=job.public_id,
            source_namespace=job.source_namespace,
        )
    session.commit()
    session.refresh(job)
    if wake_worker is not None:
        wake_worker()

    loc = (
        session.scalar(select(OrgLocation).where(OrgLocation.id == job.location_id))
        if job.location_id is not None
        else None
    )
    return _platform_job_to_item(
        job,
        schedule_pub=sched.public_id,
        schedule_name=sched.name,
        location_pub=loc.public_id if loc else None,
        location_name=loc.location_name if loc else None,
        requested_by_username=current_user.username,
    )


def enqueue_platform_job(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: EnqueueJobRequest,
    wake_worker: Callable[[], None] | None = None,
) -> PlatformJobItem:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    loc = _resolve_location_if_given(
        session,
        source_namespace=profile.source_namespace,
        location_public_id=payload.location_public_id,
        scope=scope,
    )
    idemp_key = payload.idempotency_key.strip() if payload.idempotency_key else None
    tenant_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
    )
    if idemp_key:
        existing = session.scalar(
            select(PlatformJob).where(
                PlatformJob.source_namespace == profile.source_namespace,
                PlatformJob.idempotency_key == idemp_key,
                PlatformJob.status != "CANCELLED",
            )
        )
        if existing is not None:
            _ensure_job_scope_access(existing.location_id, scope=scope)
            assert_resource_accessible_in_tenant(
                session,
                tenant_ctx=tenant_ctx,
                resource_type="JOB",
                resource_ref_id=existing.public_id,
            )
            return _platform_job_to_item(
                existing,
                schedule_pub=None,
                schedule_name=None,
                location_pub=loc.public_id if loc else None,
                location_name=loc.location_name if loc else None,
                requested_by_username=current_user.username,
            )

    target_ref, extra_params = _validate_target_binding(
        session,
        source_namespace=profile.source_namespace,
        job_type=payload.job_type,
        target_ref=payload.target_ref,
        report_type=payload.report_type,
        export_format=payload.export_format,
        scope=scope,
        current_user=current_user,
        tenant_ctx=tenant_ctx,
    )
    if loc is not None:
        extra_params["location_id"] = loc.public_id

    enforce_tenant_quota(session, tenant_ctx=tenant_ctx, resource_kind="job")
    row = PlatformJob(
        public_id=_gen_id("pjob"),
        source_namespace=profile.source_namespace,
        job_type=payload.job_type,
        trigger_type="MANUAL",
        target_ref=target_ref,
        location_id=loc.id if loc else None,
        params_json=json.dumps(extra_params, ensure_ascii=False),
        status="QUEUED",
        checkpoint="QUEUED",
        attempt_count=0,
        max_attempts=payload.max_attempts,
        idempotency_key=idemp_key,
        requested_by_user_id=current_user.id,
    )
    session.add(row)
    session.flush()
    if tenant_ctx is not None:
        bind_resource_to_tenant(
            session,
            tenant_db_id=tenant_ctx.tenant_db_id,
            workspace_db_id=tenant_ctx.workspace_db_id,
            resource_type="JOB",
            resource_ref_id=row.public_id,
            source_namespace=row.source_namespace,
        )
    session.commit()
    session.refresh(row)
    if wake_worker is not None:
        wake_worker()

    return _platform_job_to_item(
        row,
        schedule_pub=None,
        schedule_name=None,
        location_pub=loc.public_id if loc else None,
        location_name=loc.location_name if loc else None,
        requested_by_username=current_user.username,
    )


def retry_unified_job(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    job_public_id: str,
    wake_platform_worker: Callable[[], None] | None = None,
    wake_sales_worker: Callable[[], None] | None = None,
) -> UnifiedTaskItem:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )

    if job_public_id.startswith("job_"):
        if scope.enforced and not scope.has_all_access:
            raise LocationAccessDeniedError("Phát hành dữ liệu tổng hợp yêu cầu quyền truy cập toàn hệ thống.")
        sjob = session.scalar(
            select(SalesImportJob)
            .join(SalesImportBatch, SalesImportJob.batch_id == SalesImportBatch.id)
            .where(
                SalesImportBatch.source_namespace == profile.source_namespace,
                SalesImportJob.public_id == job_public_id,
            )
        )
        if sjob is None:
            raise JobNotFoundError()
        batch = session.scalar(select(SalesImportBatch).where(SalesImportBatch.id == sjob.batch_id))
        assert batch is not None
        if batch.import_status != "COMMITTED" or batch.publish_status != "FAILED_PUBLISH":
            raise JobScheduleConflictError(
                "Chỉ có thể thử lại tác vụ xuất báo cáo thất bại cho phiên nhập đã lưu đơn hàng.",
                error_code="JOB_NOT_RETRYABLE",
            )
        enqueue_import_retry(
            session,
            settings=settings,
            current_user=current_user,
            import_public_id=batch.public_id,
            wake_worker=wake_sales_worker,
        )
        overview = list_jobs_overview(session, settings=settings, current_user=current_user)
        for item in overview.tasks:
            if item.batch_id == batch.public_id and item.status == "QUEUED":
                return item
        for item in overview.tasks:
            if item.batch_id == batch.public_id:
                return item
        raise JobNotFoundError()

    pjob = session.scalar(
        select(PlatformJob)
        .where(
            PlatformJob.source_namespace == profile.source_namespace,
            PlatformJob.public_id == job_public_id,
        )
        .with_for_update()
    )
    if pjob is None:
        raise JobNotFoundError()
    _ensure_job_scope_access(pjob.location_id, scope=scope)
    tenant_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
    )
    assert_resource_accessible_in_tenant(
        session,
        tenant_ctx=tenant_ctx,
        resource_type="JOB",
        resource_ref_id=pjob.public_id,
    )
    if pjob.status not in ("FAILED", "CANCELLED"):
        raise JobScheduleConflictError(
            "Chỉ có thể thử lại tác vụ ở trạng thái thất bại hoặc đã hủy.",
            error_code="JOB_NOT_RETRYABLE",
        )

    now = _utc_now()
    pjob.status = "QUEUED"
    # Preserve completed checkpoint if output was already ready; otherwise return cleanly to QUEUED
    if pjob.checkpoint in ("LEASED", "EXECUTING"):
        pjob.checkpoint = "QUEUED"
    pjob.attempt_count = 0
    pjob.worker_id = None
    pjob.lease_token = None
    pjob.lease_expires_at = None
    pjob.next_retry_at = None
    pjob.cancel_requested_at = None
    pjob.finished_at = None
    pjob.error_code = None
    pjob.error_message = None
    pjob.updated_at = now
    session.commit()
    session.refresh(pjob)

    if wake_platform_worker is not None:
        wake_platform_worker()

    sched = (
        session.scalar(select(JobSchedule).where(JobSchedule.id == pjob.schedule_id))
        if pjob.schedule_id is not None
        else None
    )
    loc = (
        session.scalar(select(OrgLocation).where(OrgLocation.id == pjob.location_id))
        if pjob.location_id is not None
        else None
    )
    return _platform_to_unified(
        _platform_job_to_item(
            pjob,
            schedule_pub=sched.public_id if sched else None,
            schedule_name=sched.name if sched else None,
            location_pub=loc.public_id if loc else None,
            location_name=loc.location_name if loc else None,
            requested_by_username=current_user.username,
        )
    )


def cancel_unified_job(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    job_public_id: str,
) -> UnifiedTaskItem:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    now = _utc_now()

    if job_public_id.startswith("job_"):
        if scope.enforced and not scope.has_all_access:
            raise LocationAccessDeniedError("Hủy tác vụ nhập liệu tổng hợp yêu cầu quyền toàn hệ thống.")
        sjob = session.scalar(
            select(SalesImportJob)
            .join(SalesImportBatch, SalesImportJob.batch_id == SalesImportBatch.id)
            .where(
                SalesImportBatch.source_namespace == profile.source_namespace,
                SalesImportJob.public_id == job_public_id,
            )
            .with_for_update()
        )
        if sjob is None:
            raise JobNotFoundError()
        if sjob.status != "QUEUED":
            raise JobScheduleConflictError(
                "Chỉ có thể hủy tác vụ nhập dữ liệu khi còn đang nằm trong hàng đợi (chưa bắt đầu ghi).",
                error_code="JOB_NOT_CANCELLABLE",
            )
        batch = session.scalar(
            select(SalesImportBatch).where(SalesImportBatch.id == sjob.batch_id).with_for_update()
        )
        sjob.status = "CANCELLED"
        sjob.error_code = "JOB_CANCELLED_BY_OPERATOR"
        sjob.error_message = "Tác vụ đã được quản trị viên hủy trước khi ghi."
        sjob.finished_at = now
        sjob.updated_at = now
        if batch is not None and batch.import_status in ("QUEUED", "COMMITTING"):
            batch.import_status = "FAILED_COMMIT"
            batch.publish_status = "NOT_STARTED"
            batch.error_code = "JOB_CANCELLED_BY_OPERATOR"
            batch.error_message = "Phiên nhập đã bị hủy khỏi hàng đợi."
            batch.updated_at = now
        session.commit()
        overview = list_jobs_overview(session, settings=settings, current_user=current_user)
        for t in overview.tasks:
            if t.task_id == job_public_id:
                return t
        raise JobNotFoundError()

    pjob = session.scalar(
        select(PlatformJob)
        .where(
            PlatformJob.source_namespace == profile.source_namespace,
            PlatformJob.public_id == job_public_id,
        )
        .with_for_update()
    )
    if pjob is None:
        raise JobNotFoundError()
    _ensure_job_scope_access(pjob.location_id, scope=scope)
    tenant_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
    )
    assert_resource_accessible_in_tenant(
        session,
        tenant_ctx=tenant_ctx,
        resource_type="JOB",
        resource_ref_id=pjob.public_id,
    )
    if pjob.status not in ("QUEUED", "RUNNING"):
        raise JobScheduleConflictError(
            "Không thể hủy tác vụ đã kết thúc.",
            error_code="JOB_NOT_CANCELLABLE",
        )

    pjob.cancel_requested_at = now
    if pjob.status == "QUEUED":
        pjob.status = "CANCELLED"
        pjob.finished_at = now
        pjob.error_code = "JOB_CANCELLED_BY_OPERATOR"
        pjob.error_message = "Tác vụ đã được hủy trước khi chạy."
    pjob.updated_at = now
    session.commit()
    session.refresh(pjob)

    sched = (
        session.scalar(select(JobSchedule).where(JobSchedule.id == pjob.schedule_id))
        if pjob.schedule_id is not None
        else None
    )
    loc = (
        session.scalar(select(OrgLocation).where(OrgLocation.id == pjob.location_id))
        if pjob.location_id is not None
        else None
    )
    return _platform_to_unified(
        _platform_job_to_item(
            pjob,
            schedule_pub=sched.public_id if sched else None,
            schedule_name=sched.name if sched else None,
            location_pub=loc.public_id if loc else None,
            location_name=loc.location_name if loc else None,
            requested_by_username=current_user.username,
        )
    )


def get_job_artifact(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    job_public_id: str,
) -> tuple[bytes, str, str]:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    pjob = session.scalar(
        select(PlatformJob).where(
            PlatformJob.source_namespace == profile.source_namespace,
            PlatformJob.public_id == job_public_id,
        )
    )
    if pjob is None or not pjob.artifact_relpath or not pjob.artifact_filename:
        raise JobNotFoundError("Không tìm thấy tệp báo cáo đã tạo cho tác vụ này.")
    _ensure_job_scope_access(pjob.location_id, scope=scope)
    tenant_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
    )
    assert_resource_accessible_in_tenant(
        session,
        tenant_ctx=tenant_ctx,
        resource_type="JOB",
        resource_ref_id=pjob.public_id,
    )
    if pjob.job_type == "REPORT_SNAPSHOT" and pjob.target_ref:
        ensure_user_can_access_report(current_user, pjob.target_ref)  # type: ignore[arg-type]

    abs_path = resolve_safe_lakehouse_path(settings.lakehouse_dir, pjob.artifact_relpath)
    if not abs_path.is_file():
        raise JobNotFoundError("Tệp kết quả báo cáo không còn tồn tại trên đĩa.")
    raw = abs_path.read_bytes()
    if pjob.artifact_sha256 and hashlib.sha256(raw).hexdigest() != pjob.artifact_sha256:
        raise JobScheduleConflictError(
            "Tệp báo cáo không khớp mã kiểm tra toàn vẹn ban đầu.",
            error_code="ARTIFACT_CHECKSUM_MISMATCH",
        )
    media_type = (
        XLSX_MEDIA_TYPE
        if pjob.artifact_filename.lower().endswith(".xlsx")
        else "text/csv; charset=utf-8"
    )
    return raw, pjob.artifact_filename, media_type


def get_job_artifact_csv(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    job_public_id: str,
) -> tuple[bytes, str]:
    raw, filename, _ = get_job_artifact(
        session,
        settings=settings,
        current_user=current_user,
        job_public_id=job_public_id,
    )
    return raw, filename


def update_ingestion_policy(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: UpdateIngestionPolicyRequest,
) -> IngestionPolicyPublic:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError("Chính sách mốc dữ liệu toàn không gian nguồn cần quyền toàn hệ thống.")

    now = _utc_now()
    policy = get_or_create_ingestion_policy(
        session,
        source_namespace=profile.source_namespace,
        for_update=True,
    )
    policy.late_arrival_lookback_days = payload.late_arrival_lookback_days
    policy.late_arrival_action = payload.late_arrival_action
    policy.updated_by_user_id = current_user.id
    policy.updated_at = now
    session.add(
        IngestionReopenEvent(
            public_id=_gen_id("reop"),
            source_namespace=profile.source_namespace,
            event_type="POLICY_UPDATED",
            watermark_before=policy.watermark_date,
            watermark_after=policy.watermark_date,
            reason=(
                payload.reason.strip()
                if payload.reason and payload.reason.strip()
                else f"Cập nhật ngưỡng nhìn lại {payload.late_arrival_lookback_days} ngày ({payload.late_arrival_action})."
            )[:300],
            actor_user_id=current_user.id,
        )
    )
    session.commit()
    session.refresh(policy)
    return _policy_to_public(policy, now=now)


def reopen_ingestion_watermark(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: ReopenWatermarkRequest,
) -> IngestionPolicyPublic:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError("Mở khóa tiếp nhận dữ liệu kỳ cũ yêu cầu quyền toàn hệ thống.")

    now = _utc_now()
    policy = get_or_create_ingestion_policy(
        session,
        source_namespace=profile.source_namespace,
        for_update=True,
    )
    policy.reopen_start_date = payload.reopen_start_date
    policy.reopen_end_date = payload.reopen_end_date
    policy.reopen_expires_at = now + timedelta(hours=payload.duration_hours)
    policy.reopen_reason = payload.reason
    policy.reopened_by_user_id = current_user.id
    policy.updated_by_user_id = current_user.id
    policy.updated_at = now

    session.add(
        IngestionReopenEvent(
            public_id=_gen_id("reop"),
            source_namespace=profile.source_namespace,
            event_type="WINDOW_REOPENED",
            min_order_date=payload.reopen_start_date,
            max_order_date=payload.reopen_end_date,
            watermark_before=policy.watermark_date,
            watermark_after=policy.watermark_date,
            reason=payload.reason,
            actor_user_id=current_user.id,
        )
    )
    session.commit()
    session.refresh(policy)
    return _policy_to_public(policy, now=now)


def list_jobs_overview(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> JobsOverviewResponse:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    now = _utc_now()
    tenant_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
    )

    source_rows = session.execute(
        select(DataSource.public_id, DataSource.name, DataSource.connector_type, DataSource.status, DataSource.last_sync_at, DataSource.last_sync_status, DataSource.location_id)
        .where(DataSource.source_namespace == profile.source_namespace)
    ).all()
    allowed_source_ids = filter_accessible_resource_ids(
        session,
        tenant_ctx=tenant_ctx,
        resource_type="SOURCE",
        candidate_ids=[str(pub) for pub, *_ in source_rows],
    )
    source_rows = [r for r in source_rows if str(r[0]) in allowed_source_ids]
    source_name_map = {str(pub): str(name) for pub, name, *_ in source_rows}
    has_rest_source = any(
        ctype in PULL_CONNECTOR_TYPES
        and status_val != "PAUSED"
        and (
            not scope.enforced
            or scope.has_all_access
            or (loc_id is not None and loc_id in scope.allowed_location_ids)
        )
        for _pub, _name, ctype, status_val, _lsa, _lss, loc_id in source_rows
    )

    latest_sync_at = max((lsa for *_x, lsa, _lss, _loc in source_rows if lsa is not None), default=None)
    latest_sync_status = next(
        (str(lss) for *_x, lsa, lss, _loc in source_rows if lsa == latest_sync_at and latest_sync_at is not None),
        None,
    )

    sched_stmt = (
        select(JobSchedule, OrgLocation.public_id, OrgLocation.location_name, AuthUser.username)
        .outerjoin(OrgLocation, JobSchedule.location_id == OrgLocation.id)
        .outerjoin(AuthUser, JobSchedule.created_by_user_id == AuthUser.id)
        .where(JobSchedule.source_namespace == profile.source_namespace)
        .order_by(JobSchedule.is_enabled.desc(), JobSchedule.updated_at.desc(), JobSchedule.id.desc())
    )
    if scope.enforced and not scope.has_all_access:
        if scope.allowed_location_ids:
            sched_stmt = sched_stmt.where(JobSchedule.location_id.in_(list(scope.allowed_location_ids)))
        else:
            sched_stmt = sched_stmt.where(JobSchedule.id == -1)

    sched_rows = session.execute(sched_stmt).all()
    allowed_sched_ids = filter_accessible_resource_ids(
        session,
        tenant_ctx=tenant_ctx,
        resource_type="JOB",
        candidate_ids=[srow.public_id for srow, *_ in sched_rows],
    )
    sched_rows = [row_tuple for row_tuple in sched_rows if row_tuple[0].public_id in allowed_sched_ids]
    schedules = [
        _schedule_to_item(
            srow,
            source_name_map=source_name_map,
            location_pub=str(loc_pub) if loc_pub else None,
            location_name=str(loc_name) if loc_name else None,
            created_by_username=str(uname) if uname else None,
        )
        for srow, loc_pub, loc_name, uname in sched_rows
    ]

    pjob_stmt = (
        select(
            PlatformJob,
            JobSchedule.public_id,
            JobSchedule.name,
            OrgLocation.public_id,
            OrgLocation.location_name,
            AuthUser.username,
        )
        .outerjoin(JobSchedule, PlatformJob.schedule_id == JobSchedule.id)
        .outerjoin(OrgLocation, PlatformJob.location_id == OrgLocation.id)
        .outerjoin(AuthUser, PlatformJob.requested_by_user_id == AuthUser.id)
        .where(PlatformJob.source_namespace == profile.source_namespace)
        .order_by(PlatformJob.created_at.desc(), PlatformJob.id.desc())
        .limit(40)
    )
    if scope.enforced and not scope.has_all_access:
        if scope.allowed_location_ids:
            pjob_stmt = pjob_stmt.where(PlatformJob.location_id.in_(list(scope.allowed_location_ids)))
        else:
            pjob_stmt = pjob_stmt.where(PlatformJob.id == -1)

    pjob_rows = session.execute(pjob_stmt).all()
    allowed_job_ids = filter_accessible_resource_ids(
        session,
        tenant_ctx=tenant_ctx,
        resource_type="JOB",
        candidate_ids=[prow.public_id for prow, *_ in pjob_rows],
    )
    pjob_rows = [row_tuple for row_tuple in pjob_rows if row_tuple[0].public_id in allowed_job_ids]
    unified_tasks: list[UnifiedTaskItem] = [
        _platform_to_unified(
            _platform_job_to_item(
                prow,
                schedule_pub=str(spub) if spub else None,
                schedule_name=str(sname) if sname else None,
                location_pub=str(lpub) if lpub else None,
                location_name=str(lname) if lname else None,
                requested_by_username=str(uname) if uname else None,
            )
        )
        for prow, spub, sname, lpub, lname, uname in pjob_rows
    ]

    multi_file_queues: list[MultiFileQueueGroupItem] = []
    if not scope.enforced or scope.has_all_access:
        sjob_rows = session.execute(
            select(SalesImportJob, SalesImportBatch, AuthUser.username)
            .join(SalesImportBatch, SalesImportJob.batch_id == SalesImportBatch.id)
            .outerjoin(AuthUser, SalesImportBatch.created_by_user_id == AuthUser.id)
            .where(SalesImportBatch.source_namespace == profile.source_namespace)
            .order_by(SalesImportJob.created_at.desc(), SalesImportJob.id.desc())
            .limit(40)
        ).all()

        for sjob, sbatch, suname in sjob_rows:
            dur_ms: int | None = None
            if sjob.started_at is not None and sjob.finished_at is not None:
                dur_ms = max(0, int((sjob.finished_at - sjob.started_at).total_seconds() * 1000))
            unified_tasks.append(
                UnifiedTaskItem(
                    task_id=sjob.public_id,
                    task_source="SALES_IMPORT",
                    job_type="SALES_IMPORT_PUBLISH",
                    trigger_type=sjob.job_type,
                    title=f"Nhập & xuất dữ liệu bán hàng · {sbatch.original_filename}",
                    target_ref=sbatch.public_id,
                    schedule_id=None,
                    schedule_name=None,
                    batch_id=sbatch.public_id,
                    batch_group_id=sbatch.batch_group_id,
                    location_public_id=None,
                    location_name=None,
                    status=sjob.status,  # type: ignore[arg-type]
                    checkpoint=sjob.checkpoint,
                    attempt_count=sjob.attempt_count,
                    max_attempts=sjob.max_attempts,
                    duration_ms=dur_ms,
                    summary={
                        "inserted_orders": sbatch.inserted_orders_count,
                        "skipped_duplicates": sbatch.skipped_duplicate_orders_count,
                        "snapshot_watermark": sjob.snapshot_watermark,
                    },
                    has_artifact=False,
                    artifact_filename=None,
                    error_code=sjob.error_code,
                    error_message=sjob.error_message,
                    requested_by_username=str(suname) if suname else None,
                    created_at=sjob.created_at,
                    started_at=sjob.started_at,
                    finished_at=sjob.finished_at,
                    can_retry=(
                        sbatch.import_status == "COMMITTED"
                        and sbatch.publish_status == "FAILED_PUBLISH"
                    ),
                    can_cancel=sjob.status == "QUEUED",
                )
            )

        grouped_rows = session.execute(
            select(SalesImportBatch, SalesImportJob.status)
            .outerjoin(SalesImportJob, SalesImportJob.batch_id == SalesImportBatch.id)
            .where(
                SalesImportBatch.source_namespace == profile.source_namespace,
                SalesImportBatch.batch_group_id.is_not(None),
            )
            .order_by(SalesImportBatch.created_at.desc(), SalesImportBatch.id.desc())
            .limit(80)
        ).all()
        groups: dict[str, MultiFileQueueGroupItem] = {}
        seen_batch_in_group: dict[str, set[str]] = {}
        for batch, jstatus in grouped_rows:
            gid = str(batch.batch_group_id)
            if gid not in groups:
                groups[gid] = MultiFileQueueGroupItem(
                    batch_group_id=gid,
                    total_files=0,
                    queued_count=0,
                    running_count=0,
                    succeeded_count=0,
                    failed_count=0,
                    cancelled_count=0,
                    total_orders_committed=0,
                    latest_snapshot_watermark=batch.snapshot_watermark,
                    filenames=[],
                    created_at=batch.created_at,
                )
                seen_batch_in_group[gid] = set()
            if batch.public_id in seen_batch_in_group[gid]:
                continue
            seen_batch_in_group[gid].add(batch.public_id)
            grp = groups[gid]
            grp.total_files += 1
            grp.filenames.append(batch.original_filename)
            grp.total_orders_committed += int(batch.inserted_orders_count or 0)
            if batch.snapshot_watermark is not None:
                if grp.latest_snapshot_watermark is None or batch.snapshot_watermark > grp.latest_snapshot_watermark:
                    grp.latest_snapshot_watermark = batch.snapshot_watermark
            eff_status = jstatus or ("SUCCEEDED" if batch.publish_status == "PUBLISHED" else "QUEUED")
            if eff_status == "QUEUED":
                grp.queued_count += 1
            elif eff_status == "RUNNING":
                grp.running_count += 1
            elif eff_status == "SUCCEEDED":
                grp.succeeded_count += 1
            elif eff_status == "CANCELLED":
                grp.cancelled_count += 1
            else:
                grp.failed_count += 1
        multi_file_queues = list(groups.values())[:10]

    unified_tasks.sort(key=lambda t: t.created_at, reverse=True)
    unified_tasks = unified_tasks[:40]

    policy = get_or_create_ingestion_policy(session, source_namespace=profile.source_namespace)
    reopen_rows = session.execute(
        select(IngestionReopenEvent, AuthUser.username)
        .outerjoin(AuthUser, IngestionReopenEvent.actor_user_id == AuthUser.id)
        .where(IngestionReopenEvent.source_namespace == profile.source_namespace)
        .order_by(IngestionReopenEvent.created_at.desc(), IngestionReopenEvent.id.desc())
        .limit(15)
    ).all()
    reopen_events = [
        ReopenEventItem(
            event_id=erow.public_id,
            event_type=erow.event_type,  # type: ignore[arg-type]
            min_order_date=erow.min_order_date,
            max_order_date=erow.max_order_date,
            watermark_before=erow.watermark_before,
            watermark_after=erow.watermark_after,
            late_days_behind=erow.late_days_behind,
            source_ref=erow.source_ref,
            reason=erow.reason,
            actor_username=str(uname) if uname else None,
            created_at=erow.created_at,
        )
        for erow, uname in reopen_rows
    ]

    # Gold / Forecast freshness
    pub_state = session.scalar(
        select(SalesPublishState).where(
            SalesPublishState.source_namespace == profile.source_namespace,
            SalesPublishState.currency == profile.currency,
            SalesPublishState.data_classification == profile.data_classification,
        )
    )
    gold_ready = False
    gold_snap_id: str | None = pub_state.published_snapshot_id if pub_state else None
    gold_ver: int | None = pub_state.published_version if pub_state and pub_state.published_version > 0 else None
    gold_pub_at = pub_state.published_at if pub_state else None
    try:
        snap = load_active_gold_snapshot(PipelinePaths.from_settings(settings), verify_checksums=False)
        if snap.manifest.source_namespace == profile.source_namespace:
            gold_ready = True
            gold_snap_id = gold_snap_id or snap.manifest.snapshot_id
            gold_ver = gold_ver or snap.manifest.snapshot_version
            gold_pub_at = gold_pub_at or snap.manifest.generated_at
    except Exception:
        pass

    forecast_status_str: str | None = None
    forecast_model_id: str | None = None
    forecast_generated_at: datetime | None = None
    try:
        f_status = ForecastRepository(settings=settings).get_status()
        forecast_status_str = f_status.status
        forecast_model_id = f_status.active_model_id
        forecast_generated_at = f_status.last_trained_at
    except AppServiceError:
        pass

    enabled_schedules = [s for s in schedules if s.is_enabled]
    enabled_sync_schedules = [s for s in enabled_schedules if s.job_type == "SOURCE_SYNC"]
    has_15m_sync = any(s.interval_minutes == 15 for s in enabled_sync_schedules)
    min_sync_interval = min((s.interval_minutes for s in enabled_sync_schedules), default=None)
    next_run_dt = min((s.next_run_at for s in enabled_schedules if s.next_run_at is not None), default=None)

    last_dur = next((t.duration_ms for t in unified_tasks if t.duration_ms is not None), None)
    freshness = DomainFreshnessSummary(
        gold_published_at=gold_pub_at,
        gold_snapshot_id=gold_snap_id,
        gold_version=gold_ver,
        forecast_generated_at=forecast_generated_at,
        forecast_status=forecast_status_str,
        forecast_model_id=forecast_model_id,
        source_last_sync_at=latest_sync_at,
        source_last_sync_status=latest_sync_status,
        active_schedule_count=len(enabled_schedules),
        active_15m_sync_schedule=has_15m_sync,
        sync_schedule_interval_minutes=min_sync_interval,
        next_scheduled_run_at=next_run_dt,
        queued_jobs_count=sum(1 for t in unified_tasks if t.status == "QUEUED"),
        running_jobs_count=sum(1 for t in unified_tasks if t.status == "RUNNING"),
        failed_jobs_count=sum(1 for t in unified_tasks if t.status == "FAILED"),
        last_job_duration_ms=last_dur,
    )

    capabilities = [
        CapabilityItem(
            job_type="SOURCE_SYNC",
            title="Đồng bộ nguồn kết nối ngoài",
            schedulable=True,
            available=has_rest_source,
            reason_if_unavailable=None
            if has_rest_source
            else "Chưa có nguồn kết nối trực tuyến chỉ đọc đang hoạt động.",
        ),
        CapabilityItem(
            job_type="REPORT_SNAPSHOT",
            title="Tạo bản chụp báo cáo bảng tính theo lịch",
            schedulable=True,
            available=gold_ready,
            reason_if_unavailable=None if gold_ready else "Dữ liệu bán hàng tổng hợp chưa sẵn sàng.",
        ),
        CapabilityItem(
            job_type="ML_FORECAST_RETRAIN",
            title="Huấn luyện lại dự báo doanh thu 7 ngày",
            schedulable=True,
            available=gold_ready and (not scope.enforced or scope.has_all_access),
            reason_if_unavailable=None
            if (gold_ready and (not scope.enforced or scope.has_all_access))
            else "Yêu cầu dữ liệu bán hàng sẵn sàng và quyền xem toàn hệ thống.",
        ),
        CapabilityItem(
            job_type="ALERT_EVALUATION",
            title="Quét quy tắc cảnh báo và khử trùng lặp hộp thư",
            schedulable=True,
            available=(not scope.enforced or scope.has_all_access),
            reason_if_unavailable=None
            if (not scope.enforced or scope.has_all_access)
            else "Quét quy tắc cảnh báo tự động yêu cầu quyền toàn hệ thống.",
        ),
        CapabilityItem(
            job_type="STOCK_RECONCILIATION",
            title="Đối soát tồn kho (tự chạy mỗi ngày)",
            schedulable=False,
            available=(not scope.enforced or scope.has_all_access),
            reason_if_unavailable=None
            if (not scope.enforced or scope.has_all_access)
            else "Đối soát tồn kho toàn chuỗi yêu cầu quyền truy cập tất cả chi nhánh.",
        ),
        CapabilityItem(
            job_type="SALES_IMPORT_PUBLISH",
            title="Hàng đợi nhập tệp và cập nhật dữ liệu phân tích",
            schedulable=False,
            available=(not scope.enforced or scope.has_all_access),
            reason_if_unavailable=None
            if (not scope.enforced or scope.has_all_access)
            else "Nhập tệp tổng hợp chỉ khả dụng với quyền toàn hệ thống.",
        ),
    ]

    return JobsOverviewResponse(
        schedules=schedules,
        tasks=unified_tasks,
        multi_file_queues=multi_file_queues,
        policy=_policy_to_public(policy, now=now),
        reopen_events=reopen_events,
        freshness=freshness,
        capabilities=capabilities,
    )


def get_system_or_owner_user(session: Session, user_id: int | None) -> AuthUserPublic:
    """Resolve live active owner AuthUserPublic; never escalate a deactivated/revoked user to admin."""
    user_row: AuthUser | None = None
    if user_id is not None and user_id > 0:
        user_row = session.scalar(
            select(AuthUser).where(AuthUser.id == user_id, AuthUser.is_active.is_(True))
        )
        if user_row is None:
            raise RolePermissionDeniedError(
                "Tài khoản yêu cầu tác vụ đã bị ngưng hoạt động hoặc thu hồi quyền."
            )
    else:
        user_row = session.scalar(
            select(AuthUser)
            .where(AuthUser.is_active.is_(True), AuthUser.is_admin.is_(True))
            .order_by(AuthUser.id.asc())
            .limit(1)
        )
    if user_row is not None:
        role = user_row.role if user_row.role in ROLE_PERMISSIONS else "viewer"
        return AuthUserPublic(
            id=int(user_row.id),
            username=user_row.username,
            display_name=user_row.display_name,
            is_admin=bool(user_row.is_admin),
            role=role,  # type: ignore[arg-type]
            location_access_mode=user_row.location_access_mode,  # type: ignore[arg-type]
            must_change_password=bool(user_row.must_change_password),
            permissions=list(ROLE_PERMISSIONS[role]),  # type: ignore[index]
        )
    raise JobValidationError("Không tìm thấy tài khoản thực thi hợp lệ cho tác vụ nền.")
