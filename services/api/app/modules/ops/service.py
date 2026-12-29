"""Business logic for OPS-39 readiness, telemetry rollups, queues, security/load baselines & deploy ledger."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import secrets
import sys
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import REPO_ROOT, Settings
from app.core.errors import LocationAccessDeniedError
from app.modules.audit.redaction import sanitize_audit_text
from app.modules.audit.writer import record_central_audit_event_safe
from app.modules.auth.schemas import AuthUserPublic
from app.modules.jobs.models import JobSchedule, PlatformJob
from app.modules.ops.models import (
    OpsDeploymentEvent,
    OpsTelemetryRollup,
    OpsVerificationRun,
)
from app.modules.ops.schemas import (
    OpsCompatContractResponse,
    OpsDeploymentEventItem,
    OpsOverviewResponse,
    OpsOverviewSummaryResponse,
    OpsQueueTelemetry,
    OpsTelemetryRollupItem,
    OpsVerificationRunItem,
    RecordDeploymentEventRequest,
    StockCheckExample,
    StockCheckResult,
    StockReconciliationResponse,
)
from app.modules.ops.stock_reconciliation import STOCK_CHECKS
from app.modules.ops.telemetry import (
    GLOBAL_OPS_TELEMETRY,
    evaluate_dependency_readiness,
    get_process_resource_metrics,
)
from app.modules.organization.access import (
    UserLocationScope,
    resolve_user_location_scope_from_session,
)
from app.modules.sales.models import SalesImportBatch
from app.modules.sales.profiles import resolve_sales_source_profile

_SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _resolve_ns_and_scope(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> tuple[str, UserLocationScope]:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    return profile.source_namespace, scope


def _require_all_locations_ops_admin(
    current_user: AuthUserPublic,
    scope: UserLocationScope,
) -> None:
    if (
        not current_user.is_admin
        or current_user.role != "admin"
        or "ops:manage" not in current_user.permissions
        or (scope.enforced and not scope.has_all_access)
    ):
        raise LocationAccessDeniedError(
            "Thao tác đo kiểm vận hành, đóng gói và phát hành yêu cầu quyền Quản trị viên toàn hệ thống."
        )


def _can_manage_ops(current_user: AuthUserPublic, scope: UserLocationScope) -> bool:
    return (
        current_user.is_admin
        and current_user.role == "admin"
        and "ops:manage" in current_user.permissions
        and (not scope.enforced or scope.has_all_access)
    )


def _collect_queue_telemetry(
    session: Session,
    *,
    source_namespace: str,
    app_state: Any = None,
) -> OpsQueueTelemetry:
    now = _utc_now()
    p_queued = int(
        session.scalar(
            select(func.count(PlatformJob.id)).where(
                PlatformJob.source_namespace == source_namespace,
                PlatformJob.status == "QUEUED",
            )
        )
        or 0
    )
    p_running = int(
        session.scalar(
            select(func.count(PlatformJob.id)).where(
                PlatformJob.source_namespace == source_namespace,
                PlatformJob.status == "RUNNING",
            )
        )
        or 0
    )
    p_failed = int(
        session.scalar(
            select(func.count(PlatformJob.id)).where(
                PlatformJob.source_namespace == source_namespace,
                PlatformJob.status == "FAILED",
            )
        )
        or 0
    )
    p_stale = int(
        session.scalar(
            select(func.count(PlatformJob.id)).where(
                PlatformJob.source_namespace == source_namespace,
                PlatformJob.status == "RUNNING",
                PlatformJob.lease_expires_at.is_not(None),
                PlatformJob.lease_expires_at < now,
            )
        )
        or 0
    )
    s_queued = int(
        session.scalar(
            select(func.count(SalesImportBatch.id)).where(
                SalesImportBatch.source_namespace == source_namespace,
                SalesImportBatch.import_status.in_(("QUEUED", "COMMITTING")),
            )
        )
        or 0
    )
    s_failed = int(
        session.scalar(
            select(func.count(SalesImportBatch.id)).where(
                SalesImportBatch.source_namespace == source_namespace,
                SalesImportBatch.import_status == "FAILED_COMMIT",
            )
        )
        or 0
    )
    sched_enabled = int(
        session.scalar(
            select(func.count(JobSchedule.id)).where(
                JobSchedule.source_namespace == source_namespace,
                JobSchedule.is_enabled.is_(True),
            )
        )
        or 0
    )

    sw = getattr(app_state, "sales_worker", None) if app_state is not None else None
    pw = getattr(app_state, "platform_worker", None) if app_state is not None else None
    sw_thread = getattr(sw, "_thread", None)
    pw_thread = getattr(pw, "_thread", None)

    return OpsQueueTelemetry(
        platform_queued=p_queued,
        platform_running=p_running,
        platform_failed=p_failed,
        platform_stale_leases=p_stale,
        sales_imports_queued=s_queued,
        sales_imports_failed=s_failed,
        enabled_schedules_count=sched_enabled,
        sales_worker_alive=(bool(sw_thread and sw_thread.is_alive()) if sw is not None else None),
        platform_worker_alive=(bool(pw_thread and pw_thread.is_alive()) if pw is not None else None),
    )


def get_ops_compat_contract(
    settings: Settings,
    *,
    openapi_paths_count: int = 0,
) -> OpsCompatContractResponse:
    staging_file = (REPO_ROOT / "infra" / "compose.staging.yml").resolve()
    staging_isolated = False
    if staging_file.is_file():
        raw = staging_file.read_text(encoding="utf-8")
        staging_isolated = (
            "127.0.0.1:13100:3000" in raw
            and "127.0.0.1:18100:8000" in raw
            and "127.0.0.1:5440:5432" in raw
        )
    return OpsCompatContractResponse(
        api_prefix="/api/v1",
        app_version=settings.app_version,
        openapi_paths_count=int(openapi_paths_count),
        required_headers=["X-Request-ID", "X-Response-Time-Ms", "X-Contract-Version"],
        cache_control_sensitive="private, no-store",
        cache_control_static="public, max-age=31536000, immutable",
        staging_isolation_verified=staging_isolated,
        remote_ci_status="CONFIG_DEFINED_NOT_LOCALLY_REMOTE_PROVEN",
    )


def _serialize_rollup(r: OpsTelemetryRollup) -> OpsTelemetryRollupItem:
    return OpsTelemetryRollupItem(
        rollup_id=r.public_id,
        window_label=r.window_label,
        route_group=r.route_group,
        request_count=r.request_count,
        server_5xx_count=r.server_5xx_count,
        latency_p50_ms=r.latency_p50_ms,
        latency_p95_ms=r.latency_p95_ms,
        latency_p99_ms=r.latency_p99_ms,
        process_rss_mb=r.process_rss_mb,
        disk_free_mb=r.disk_free_mb,
        recorded_at=r.recorded_at,
    )


def _serialize_deploy_event(e: OpsDeploymentEvent) -> OpsDeploymentEventItem:
    return OpsDeploymentEventItem(
        event_id=e.public_id,
        environment_name=e.environment_name,  # type: ignore[arg-type]
        release_version=e.release_version,
        git_revision=e.git_revision,
        event_type=e.event_type,  # type: ignore[arg-type]
        status=e.status,  # type: ignore[arg-type]
        target_ref=e.target_ref,
        artifact_sha256=e.artifact_sha256,
        notes_vi=e.notes_vi,
        is_live_cloud_deploy=bool(e.is_live_cloud_deploy),
        actor_username=e.actor_username,
        created_at=e.created_at,
    )


def _serialize_verification_run(v: OpsVerificationRun) -> OpsVerificationRunItem:
    try:
        summary_dict = json.loads(v.summary_json or "{}")
        if not isinstance(summary_dict, dict):
            summary_dict = {}
    except Exception:  # noqa: BLE001
        summary_dict = {}
    return OpsVerificationRunItem(
        run_id=v.public_id,
        run_kind=v.run_kind,  # type: ignore[arg-type]
        status=v.status,  # type: ignore[arg-type]
        summary=summary_dict,
        artifact_sha256=v.artifact_sha256,
        duration_ms=v.duration_ms,
        actor_username=v.actor_username,
        created_at=v.created_at,
    )


def get_ops_overview(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    app_state: Any = None,
    openapi_paths_count: int = 0,
) -> OpsOverviewResponse:
    ns, scope = _resolve_ns_and_scope(session, settings=settings, current_user=current_user)
    readiness = evaluate_dependency_readiness(settings, app_state=app_state, session=session)
    telemetry = GLOBAL_OPS_TELEMETRY.snapshot()
    resources = get_process_resource_metrics(settings)
    queues = _collect_queue_telemetry(session, source_namespace=ns, app_state=app_state)
    compat = get_ops_compat_contract(settings, openapi_paths_count=openapi_paths_count)

    rollups = list(
        session.scalars(
            select(OpsTelemetryRollup)
            .where(OpsTelemetryRollup.source_namespace == ns)
            .order_by(OpsTelemetryRollup.recorded_at.desc(), OpsTelemetryRollup.id.desc())
            .limit(12)
        ).all()
    )
    deploys = list(
        session.scalars(
            select(OpsDeploymentEvent)
            .where(OpsDeploymentEvent.source_namespace == ns)
            .order_by(OpsDeploymentEvent.created_at.desc(), OpsDeploymentEvent.id.desc())
            .limit(15)
        ).all()
    )
    verifs = list(
        session.scalars(
            select(OpsVerificationRun)
            .where(OpsVerificationRun.source_namespace == ns)
            .order_by(OpsVerificationRun.created_at.desc(), OpsVerificationRun.id.desc())
            .limit(15)
        ).all()
    )

    return OpsOverviewResponse(
        can_manage_ops=_can_manage_ops(current_user, scope),
        readiness=readiness,
        telemetry=telemetry,
        resources=resources,
        queues=queues,
        compat_contract=compat,
        recent_rollups=[_serialize_rollup(r) for r in rollups],
        recent_deployments=[_serialize_deploy_event(d) for d in deploys],
        recent_verifications=[_serialize_verification_run(v) for v in verifs],
    )


def get_ops_overview_summary(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    app_state: Any = None,
) -> OpsOverviewSummaryResponse:
    ns, scope = _resolve_ns_and_scope(session, settings=settings, current_user=current_user)
    readiness = evaluate_dependency_readiness(settings, app_state=app_state, session=session)
    telemetry = GLOBAL_OPS_TELEMETRY.snapshot()
    queues = _collect_queue_telemetry(session, source_namespace=ns, app_state=app_state)

    latest_deploy = session.scalar(
        select(OpsDeploymentEvent)
        .where(OpsDeploymentEvent.source_namespace == ns)
        .order_by(OpsDeploymentEvent.created_at.desc(), OpsDeploymentEvent.id.desc())
        .limit(1)
    )
    latest_sec = session.scalar(
        select(OpsVerificationRun)
        .where(
            OpsVerificationRun.source_namespace == ns,
            OpsVerificationRun.run_kind == "SECURITY_SCAN",
        )
        .order_by(OpsVerificationRun.created_at.desc(), OpsVerificationRun.id.desc())
        .limit(1)
    )
    latest_load = session.scalar(
        select(OpsVerificationRun)
        .where(
            OpsVerificationRun.source_namespace == ns,
            OpsVerificationRun.run_kind == "LOAD_BASELINE",
        )
        .order_by(OpsVerificationRun.created_at.desc(), OpsVerificationRun.id.desc())
        .limit(1)
    )

    return OpsOverviewSummaryResponse(
        can_manage_ops=_can_manage_ops(current_user, scope),
        readiness_status=readiness.readiness_status,
        request_count=telemetry.request_count,
        server_5xx_count=telemetry.server_5xx_count,
        latency_p50_ms=telemetry.latency_p50_ms,
        latency_p95_ms=telemetry.latency_p95_ms,
        queued_total=queues.platform_queued + queues.sales_imports_queued,
        failed_jobs_total=queues.platform_failed + queues.sales_imports_failed,
        latest_deploy_event_type=latest_deploy.event_type if latest_deploy else None,
        latest_deploy_status=latest_deploy.status if latest_deploy else None,
        latest_deploy_at=latest_deploy.created_at if latest_deploy else None,
        latest_security_scan_status=latest_sec.status if latest_sec else None,
        latest_load_status=latest_load.status if latest_load else None,
        checked_at=readiness.checked_at,
    )


_STOCK_PROBLEMS_VI = {
    "LEDGER_DIFFERS": "Tồn đang ghi khác với tổng nhập xuất trong sổ kho",
    "TOTAL_DIFFERS": "Tổng tồn của sản phẩm khác với cộng tồn các cửa hàng",
    "ISSUED_TOO_LITTLE": "Đơn đã hoàn tất nhưng chưa xuất đủ kho",
    "ISSUED_TOO_MUCH": "Xuất kho nhiều hơn số bán trong đơn",
    "ISSUE_WITHOUT_ORDER": "Có xuất kho bán hàng nhưng không tìm thấy đơn",
    "LOTS_EXCEED_STOCK": "Số còn theo lô nhiều hơn tồn",
    "EXPIRY_MISSING": "Hàng bắt buộc có hạn dùng nhưng chưa ghi đủ hạn",
}


def get_stock_reconciliation_status(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> StockReconciliationResponse:
    ns, scope = _resolve_ns_and_scope(session, settings=settings, current_user=current_user)
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError("Kết quả đối soát tồn kho toàn chuỗi yêu cầu quyền truy cập tất cả chi nhánh.")

    def latest(*statuses: str) -> PlatformJob | None:
        return session.scalar(
            select(PlatformJob)
            .where(
                PlatformJob.source_namespace == ns,
                PlatformJob.job_type == "STOCK_RECONCILIATION",
                PlatformJob.status.in_(statuses),
            )
            .order_by(PlatformJob.id.desc())
            .limit(1)
        )

    done, failed = latest("SUCCEEDED"), latest("FAILED")
    summary = json.loads(done.result_summary_json) if done is not None and done.result_summary_json else {}
    titles = {c.key: c.title_vi for c in STOCK_CHECKS}
    checked_at = done.finished_at if done is not None else None
    return StockReconciliationResponse(
        checked_at=checked_at,
        issue_count=summary.get("issue_count", 0),
        checks=[
            StockCheckResult(
                key=c["key"],
                title_vi=titles.get(c["key"], c["key"]),
                issue_count=c["issue_count"],
                examples=[
                    StockCheckExample(**e, problem_vi=_STOCK_PROBLEMS_VI.get(e["problem"], e["problem"]))
                    for e in c["examples"]
                ],
            )
            for c in summary.get("checks", [])
        ],
        is_running=latest("QUEUED", "RUNNING") is not None,
        last_run_failed=failed is not None and (done is None or failed.id > done.id),
        is_overdue=checked_at is not None and _utc_now() - checked_at > timedelta(hours=36),
        can_run="jobs:manage" in current_user.permissions,
    )


def flush_telemetry_snapshot(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> OpsTelemetryRollupItem:
    ns, scope = _resolve_ns_and_scope(session, settings=settings, current_user=current_user)
    _require_all_locations_ops_admin(current_user, scope)

    snap = GLOBAL_OPS_TELEMETRY.snapshot()
    res = get_process_resource_metrics(settings)
    row = OpsTelemetryRollup(
        public_id=_gen_id("otrl"),
        source_namespace=ns,
        window_label="ROLLING_SNAPSHOT",
        route_group="ALL",
        request_count=snap.request_count,
        success_2xx_count=snap.success_2xx_count,
        client_4xx_count=snap.client_4xx_count,
        server_5xx_count=snap.server_5xx_count,
        latency_p50_ms=snap.latency_p50_ms,
        latency_p95_ms=snap.latency_p95_ms,
        latency_p99_ms=snap.latency_p99_ms,
        avg_latency_ms=snap.avg_latency_ms,
        process_rss_mb=res.process_rss_mb,
        process_cpu_pct=res.process_cpu_seconds,
        disk_free_mb=res.disk_free_mb,
        created_by_user_id=current_user.id,
    )
    session.add(row)
    record_central_audit_event_safe(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="OPS_TELEMETRY_FLUSHED",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="OPS_TELEMETRY_ROLLUP",
        target_id=row.public_id,
        summary_vi=f"Lưu mốc đo lường hiệu năng ({row.request_count} lượt gọi, P95={row.latency_p95_ms} ms).",
    )
    session.commit()
    session.refresh(row)
    return _serialize_rollup(row)


def run_and_record_security_scan(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> OpsVerificationRunItem:
    from ops_security_scan import run_security_and_dependency_scan  # type: ignore[import-not-found]

    ns, scope = _resolve_ns_and_scope(session, settings=settings, current_user=current_user)
    _require_all_locations_ops_admin(current_user, scope)

    result = run_security_and_dependency_scan(REPO_ROOT)
    row = OpsVerificationRun(
        public_id=_gen_id("ovrf"),
        source_namespace=ns,
        run_kind="SECURITY_SCAN",
        status=str(result["status"]),
        summary_json=json.dumps(result, ensure_ascii=False),
        artifact_sha256=None,
        duration_ms=int(result.get("duration_ms", 0)),
        actor_user_id=current_user.id,
        actor_username=current_user.username,
    )
    session.add(row)
    record_central_audit_event_safe(
        session,
        source_namespace=ns,
        event_domain="ACCESS_CONTROL",
        event_action="OPS_SECURITY_SCAN",
        severity="INFO" if row.status == "PASSED" else "CRITICAL",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="OPS_VERIFICATION_RUN",
        target_id=row.public_id,
        outcome="SUCCEEDED" if row.status == "PASSED" else "FAILED",
        summary_vi=f"Chạy quét bảo mật & thư viện phụ thuộc ({result.get('files_scanned', 0)} tệp): {row.status}.",
    )
    session.commit()
    session.refresh(row)
    return _serialize_verification_run(row)


def run_and_record_load_baseline(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    asgi_app: Any,
    rounds: int = 30,
) -> OpsVerificationRunItem:
    from ops_load_baseline import run_load_baseline_probe  # type: ignore[import-not-found]

    ns, scope = _resolve_ns_and_scope(session, settings=settings, current_user=current_user)
    _require_all_locations_ops_admin(current_user, scope)

    result = run_load_baseline_probe(
        asgi_app,
        rounds=rounds,
        routes=("/health", "/health/ready", "/openapi.json"),
        trigger_lifespan=False,
    )
    row = OpsVerificationRun(
        public_id=_gen_id("ovrf"),
        source_namespace=ns,
        run_kind="LOAD_BASELINE",
        status=str(result["status"]),
        summary_json=json.dumps(result, ensure_ascii=False),
        artifact_sha256=None,
        duration_ms=int(result.get("duration_ms", 0)),
        actor_user_id=current_user.id,
        actor_username=current_user.username,
    )
    session.add(row)
    record_central_audit_event_safe(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="OPS_LOAD_BASELINE",
        severity="INFO" if row.status == "PASSED" else "WARNING",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="OPS_VERIFICATION_RUN",
        target_id=row.public_id,
        summary_vi=f"Đo tải cơ sở ({rounds} lượt): P95={result.get('latency_p95_ms')} ms, RPS={result.get('throughput_rps')}.",
    )
    session.commit()
    session.refresh(row)
    return _serialize_verification_run(row)


def run_and_record_release_repro(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> OpsVerificationRunItem:
    from ops_verify_release import run_release_repro_verification  # type: ignore[import-not-found]

    ns, scope = _resolve_ns_and_scope(session, settings=settings, current_user=current_user)
    _require_all_locations_ops_admin(current_user, scope)

    result = run_release_repro_verification(REPO_ROOT)
    row = OpsVerificationRun(
        public_id=_gen_id("ovrf"),
        source_namespace=ns,
        run_kind="RELEASE_REPRO",
        status=str(result["status"]),
        summary_json=json.dumps(result, ensure_ascii=False),
        artifact_sha256=result.get("archive_sha256"),
        duration_ms=int(result.get("duration_ms", 0)),
        actor_user_id=current_user.id,
        actor_username=current_user.username,
    )
    session.add(row)
    record_central_audit_event_safe(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="OPS_RELEASE_REPRO",
        severity="INFO" if row.status == "PASSED" else "CRITICAL",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="OPS_VERIFICATION_RUN",
        target_id=row.public_id,
        summary_vi=f"Kiểm chứng đóng gói phát hành sạch ({result.get('files_packaged', 0)} tệp): {row.status}.",
    )
    session.commit()
    session.refresh(row)
    return _serialize_verification_run(row)


def record_deployment_event(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: RecordDeploymentEventRequest,
) -> OpsDeploymentEventItem:
    ns, scope = _resolve_ns_and_scope(session, settings=settings, current_user=current_user)
    _require_all_locations_ops_admin(current_user, scope)

    cleaned_notes, _ = sanitize_audit_text(payload.notes_vi)
    cleaned_target, _ = sanitize_audit_text(payload.target_ref)
    row = OpsDeploymentEvent(
        public_id=_gen_id("odep"),
        source_namespace=ns,
        environment_name=payload.environment_name,
        release_version=payload.release_version.strip(),
        git_revision=payload.git_revision.strip() if payload.git_revision else None,
        event_type=payload.event_type,
        status=payload.status,
        target_ref=cleaned_target[:120] if cleaned_target else None,
        artifact_sha256=payload.artifact_sha256,
        notes_vi=cleaned_notes[:500] if cleaned_notes else None,
        is_live_cloud_deploy=False,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
    )
    session.add(row)
    record_central_audit_event_safe(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action=f"OPS_{payload.event_type}",
        severity="WARNING" if payload.event_type in ("ROLLBACK_EXECUTED", "DEPLOY_FAILED") else "INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="OPS_DEPLOYMENT_EVENT",
        target_id=row.public_id,
        summary_vi=f"Sự kiện phát hành {payload.event_type} ({payload.environment_name} / {row.release_version}): {payload.status}.",
    )
    session.commit()
    session.refresh(row)
    return _serialize_deploy_event(row)
