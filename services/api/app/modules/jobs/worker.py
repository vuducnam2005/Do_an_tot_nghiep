from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import secrets
import threading
import time
from typing import Callable

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AuthNotConfiguredError, DatabaseUnavailableError
from app.data_pipeline.gold_manifest import resolve_safe_lakehouse_path
from app.db.session import session_scope
import app.ml.repository as forecast_repository
from app.ml.scoped import run_scoped_forecast_suite
from app.ml.source import pin_active_snapshot
from app.ml.training import run_training_pipeline
from app.modules.analytics.models import ReportExportRun
from app.modules.analytics.reports_governance import (
    SmtpSenderFn,
    _resolve_pinned_location_for_scope,
    attempt_report_email_delivery,
)
from app.modules.analytics.reports_schemas import (
    ReportExportFormat,
    ReportFilterState,
    ReportPreviewResponse,
    ReportType,
    TriggerReportDeliveryRequest,
)
from app.modules.analytics.reports_service import (
    REPORT_TITLES,
    build_report_export_artifact,
    ensure_user_can_access_report,
)
from app.modules.auth.schemas import AuthUserPublic
from app.modules.jobs.models import JobSchedule, PlatformJob
from app.modules.jobs.service import get_system_or_owner_user
from app.modules.organization.access import resolve_user_location_scope_from_session
from app.modules.organization.models import OrgLocation
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sources.connector import HttpClientFactory
from app.modules.sources.schemas import TriggerSourceSyncRequest
from app.modules.sources.security import DnsResolverFn
from app.modules.sources.service import trigger_rest_source_sync

logger = logging.getLogger(__name__)
_SAFE_NS_RE = re.compile(r"[^a-zA-Z0-9._-]+")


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


class PlatformJobWorker:
    """Durable background scheduler and leased job runner for platform capabilities."""

    def __init__(
        self,
        settings_provider: Callable[[], Settings],
        *,
        wake_sales_worker: Callable[[], None] | None = None,
        worker_id: str | None = None,
    ) -> None:
        self._settings_provider = settings_provider
        self._wake_sales_worker = wake_sales_worker
        self._worker_id = worker_id or f"platform_worker_{secrets.token_hex(4)}"
        self._stop_event = threading.Event()
        self._wake_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def start(self) -> None:
        settings = self._settings_provider()
        if not settings.platform_job_worker_enabled:
            return
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._wake_event.clear()
            self._thread = threading.Thread(
                target=self._run_loop,
                name="platform-job-worker",
                daemon=True,
            )
            self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop_event.set()
        self._wake_event.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)
        self._thread = None

    def wake(self) -> None:
        self._wake_event.set()

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            settings = self._settings_provider()
            if not settings.platform_job_worker_enabled or not settings.database_url.strip():
                self._wake_event.wait(
                    timeout=max(0.25, settings.platform_job_poll_interval_seconds)
                )
                self._wake_event.clear()
                continue

            processed = False
            try:
                processed = self.run_once(settings)
            except (AuthNotConfiguredError, DatabaseUnavailableError):
                processed = False
            except Exception:
                logger.exception("Unexpected error in PlatformJobWorker loop")
                processed = False

            if not processed:
                self._wake_event.wait(
                    timeout=max(0.25, settings.platform_job_poll_interval_seconds)
                )
                self._wake_event.clear()

    def dispatch_due_schedules(self, settings: Settings) -> int:
        """Enqueue due enabled schedules under FOR UPDATE SKIP LOCKED without overlap."""
        profile = resolve_sales_source_profile(settings, None)
        now = _utc_now()
        enqueued = 0

        with session_scope(settings) as session:
            due_schedules = session.scalars(
                select(JobSchedule)
                .where(
                    JobSchedule.source_namespace == profile.source_namespace,
                    JobSchedule.is_enabled.is_(True),
                    JobSchedule.next_run_at.is_not(None),
                    JobSchedule.next_run_at <= now,
                )
                .order_by(JobSchedule.next_run_at.asc(), JobSchedule.id.asc())
                .limit(10)
                .with_for_update(skip_locked=True)
            ).all()

            for sched in due_schedules:
                existing_active = session.scalar(
                    select(PlatformJob).where(
                        PlatformJob.schedule_id == sched.id,
                        PlatformJob.status.in_(["QUEUED", "RUNNING"]),
                    )
                )
                next_due = now + timedelta(minutes=max(5, int(sched.interval_minutes)))
                sched.next_run_at = next_due
                sched.updated_at = now
                if existing_active is not None:
                    continue

                slot_tag = (
                    int(sched.next_run_at.timestamp())
                    if sched.next_run_at is not None
                    else int(now.timestamp())
                )
                job = PlatformJob(
                    public_id=_gen_id("pjob"),
                    source_namespace=sched.source_namespace,
                    schedule_id=sched.id,
                    job_type=sched.job_type,
                    trigger_type="SCHEDULED",
                    target_ref=sched.target_ref,
                    location_id=sched.location_id,
                    params_json=sched.params_json,
                    status="QUEUED",
                    checkpoint="QUEUED",
                    attempt_count=0,
                    max_attempts=max(1, int(sched.max_retries) + 1),
                    idempotency_key=f"sched:{sched.id}:{now.strftime('%Y%m%d%H%M')}:{slot_tag % 100000}",
                    requested_by_user_id=sched.created_by_user_id,
                )
                session.add(job)
                sched.last_run_at = now
                sched.last_status = "QUEUED"
                enqueued += 1

            session.commit()
        return enqueued

    def run_once(
        self,
        settings: Settings,
        *,
        dns_resolver: DnsResolverFn | None = None,
        http_client_factory: HttpClientFactory | None = None,
        smtp_sender: SmtpSenderFn | None = None,
        simulate_crash_during_execution: bool = False,
        before_finalize_hook: Callable[[int, str], None] | None = None,
    ) -> bool:
        """Dispatch due schedules and execute at most one queued or expired-lease platform job."""
        self.dispatch_due_schedules(settings)
        claimed = self._claim_next_job(settings)
        if claimed is None:
            return False

        (
            job_id,
            lease_token,
            requested_by_user_id,
            job_type,
            target_ref,
            params,
            location_id,
            is_scheduled,
        ) = claimed
        started_perf = time.perf_counter()

        try:
            with session_scope(settings) as exec_session:
                row = exec_session.scalar(
                    select(PlatformJob).where(PlatformJob.id == job_id).with_for_update()
                )
                if (
                    row is None
                    or row.lease_token != lease_token
                    or row.status != "RUNNING"
                ):
                    return True
                if row.cancel_requested_at is not None:
                    self._finalize_cancelled(exec_session, row=row, lease_token=lease_token)
                    return True
                row.checkpoint = "EXECUTING"
                row.heartbeat_at = _utc_now()
                row.updated_at = _utc_now()
                linked_run = exec_session.scalar(
                    select(ReportExportRun)
                    .where(ReportExportRun.platform_job_id == job_id)
                    .with_for_update()
                )
                if linked_run is not None and linked_run.status == "QUEUED":
                    linked_run.status = "RUNNING"
                actor_user = get_system_or_owner_user(exec_session, requested_by_user_id)
                exec_session.commit()

            if simulate_crash_during_execution:
                raise RuntimeError("Simulated worker crash during execution (lease remains stale until reclaimed)")

            summary: dict[str, object]
            artifact_relpath: str | None = None
            artifact_filename: str | None = None
            artifact_sha256: str | None = None
            built_full_report: ReportPreviewResponse | None = None
            built_export_format: ReportExportFormat = "csv"
            built_pinned_filters: ReportFilterState | None = None
            report_recipients: list[str] = []

            if job_type == "SOURCE_SYNC":
                if not target_ref:
                    raise ValueError("Thiếu mã nguồn dữ liệu ngoài cho tác vụ đồng bộ.")
                sync_res = trigger_rest_source_sync(
                    settings=settings,
                    current_user=actor_user,
                    source_public_id=target_ref,
                    payload=TriggerSourceSyncRequest(
                        idempotency_key=f"pjob:{job_id}:{lease_token[:12]}",
                    ),
                    trigger_type="SCHEDULED" if is_scheduled else "MANUAL",
                    wake_worker=self._wake_sales_worker,
                    dns_resolver=dns_resolver,
                    http_client_factory=http_client_factory,
                )
                summary = {
                    "run_id": sync_res.run_id,
                    "records_fetched": sync_res.records_fetched,
                    "records_committed": sync_res.records_committed,
                    "skipped_duplicates": sync_res.skipped_duplicates,
                    "cursor_after": sync_res.cursor_after,
                }
            elif job_type == "REPORT_SNAPSHOT":
                report_type: ReportType = (
                    params.get("report_type") or target_ref or "daily_revenue"
                )  # type: ignore[assignment]
                built_export_format = (
                    "xlsx" if params.get("export_format") == "xlsx" else "csv"
                )
                raw_filters_obj = params.get("filters")
                parsed_filters = (
                    ReportFilterState.model_validate(raw_filters_obj)
                    if isinstance(raw_filters_obj, dict)
                    else ReportFilterState()
                )
                raw_recips = params.get("recipients")
                if isinstance(raw_recips, list):
                    report_recipients = [
                        str(r).strip().lower()
                        for r in raw_recips
                        if isinstance(r, str) and str(r).strip()
                    ]

                # Re-verify live RBAC permission and ORG-45 location scope at execution time
                ensure_user_can_access_report(actor_user, report_type)
                profile = resolve_sales_source_profile(settings, None)
                with session_scope(settings) as loc_session:
                    if location_id is not None and not parsed_filters.location_id:
                        loc_pub = loc_session.scalar(
                            select(OrgLocation.public_id).where(OrgLocation.id == location_id)
                        )
                        if loc_pub:
                            parsed_filters = parsed_filters.model_copy(
                                update={"location_id": str(loc_pub)}
                            )
                    live_scope = resolve_user_location_scope_from_session(
                        loc_session,
                        current_user=actor_user,
                        source_namespace=profile.source_namespace,
                    )
                    pinned_filters, _ = _resolve_pinned_location_for_scope(
                        loc_session,
                        source_namespace=profile.source_namespace,
                        scope=live_scope,
                        report_type=report_type,
                        filters=parsed_filters,
                        require_explicit_for_artifact=True,
                    )
                built_pinned_filters = pinned_filters

                artifact_bytes, safe_filename, _media_type, full_report = (
                    build_report_export_artifact(
                        settings,
                        report_type=report_type,
                        export_format=built_export_format,
                        start_date=pinned_filters.start_date,
                        end_date=pinned_filters.end_date,
                        category=pinned_filters.category,
                        channel=pinned_filters.channel,
                        product_id=pinned_filters.product_id,
                        location_id=pinned_filters.location_id,
                        location=pinned_filters.location,
                        grain=pinned_filters.grain,
                        compare_mode=pinned_filters.compare_mode,
                        stock_level=pinned_filters.stock_level,
                        status=pinned_filters.status,
                        q=pinned_filters.q,
                        current_user=actor_user,
                    )
                )
                built_full_report = full_report
                ns_slug = _SAFE_NS_RE.sub("_", profile.source_namespace)
                relpath = f"reports_snapshots/{ns_slug}/pjob_{job_id}_{safe_filename}"
                abs_target = resolve_safe_lakehouse_path(settings.lakehouse_dir, relpath)
                _atomic_write_bytes(abs_target, artifact_bytes)
                artifact_relpath = relpath
                artifact_filename = safe_filename
                artifact_sha256 = hashlib.sha256(artifact_bytes).hexdigest()
                summary = {
                    "report_type": report_type,
                    "export_format": built_export_format,
                    "snapshot_token": full_report.snapshot_token,
                    "row_count": full_report.summary.total_rows,
                    "size_bytes": len(artifact_bytes),
                }
            elif job_type == "ML_FORECAST_RETRAIN":
                profile = resolve_sales_source_profile(settings, None)
                with session_scope(settings) as ml_loc_session:
                    ml_scope = resolve_user_location_scope_from_session(
                        ml_loc_session,
                        current_user=actor_user,
                        source_namespace=profile.source_namespace,
                    )

                models_dir = settings.forecast_models_dir or forecast_repository.DEFAULT_MODELS_DIR
                if isinstance(params, dict) and params.get("mode") == "scoped":
                    raw_scopes = params.get("scopes")
                    parsed_scopes = tuple(
                        str(s)
                        for s in (
                            raw_scopes
                            if isinstance(raw_scopes, list)
                            else ["overall", "category", "product", "location"]
                        )
                        if str(s) in ("overall", "category", "product", "location")
                    ) or ("overall", "category", "product", "location")

                    raw_horizons = params.get("horizons")
                    parsed_horizons = tuple(
                        int(h)
                        for h in (raw_horizons if isinstance(raw_horizons, list) else [7, 14, 30])
                        if int(h) in (7, 14, 30)
                    )
                    raw_targets = params.get("targets")
                    parsed_targets = tuple(
                        str(t)
                        for t in (
                            raw_targets
                            if isinstance(raw_targets, list)
                            else ["revenue", "quantity", "order_count"]
                        )
                        if str(t) in ("revenue", "quantity", "order_count")
                    )
                    raw_cats = params.get("categories")
                    parsed_cats = (
                        [str(c).strip() for c in raw_cats if isinstance(c, str) and str(c).strip()]
                        if isinstance(raw_cats, list)
                        else None
                    )
                    raw_prods = params.get("product_ids")
                    parsed_prods = (
                        [str(p).strip() for p in raw_prods if isinstance(p, str) and str(p).strip()]
                        if isinstance(raw_prods, list)
                        else None
                    )
                    raw_locs = params.get("location_ids")
                    parsed_locs = (
                        [str(x).strip() for x in raw_locs if isinstance(x, str) and str(x).strip()]
                        if isinstance(raw_locs, list)
                        else None
                    )

                    if ml_scope.enforced and not ml_scope.has_all_access:
                        allowed_locs = set(ml_scope.allowed_location_public_ids)
                        if (
                            not allowed_locs
                            or set(parsed_scopes) != {"location"}
                            or not parsed_locs
                            or not set(parsed_locs).issubset(allowed_locs)
                        ):
                            raise ValueError(
                                "Tài khoản giới hạn theo chi nhánh chỉ được huấn luyện dự báo cho đúng đơn vị được phân quyền."
                            )

                    stage_as_candidate = bool(
                        is_scheduled
                        or params.get("stage_as_candidate") is True
                        or params.get("require_review") is True
                    )
                    suite_res = run_scoped_forecast_suite(
                        settings=settings,
                        models_dir=models_dir,
                        scopes=parsed_scopes,  # type: ignore[arg-type]
                        horizons=parsed_horizons or (7, 14, 30),  # type: ignore[arg-type]
                        targets=parsed_targets or ("revenue", "quantity", "order_count"),  # type: ignore[arg-type]
                        categories_filter=parsed_cats,
                        products_filter=parsed_prods,
                        locations_filter=parsed_locs,
                        activate_immediately=not stage_as_candidate,
                    )
                    suite_run_id_created = str(suite_res.get("suite_run_id") or "")
                    if suite_run_id_created and settings.database_url.strip():
                        from app.ml.registry_service import register_completed_suite_run

                        with session_scope(settings) as reg_session:
                            register_completed_suite_run(
                                reg_session,
                                settings,
                                suite_run_id=suite_run_id_created,
                                activated=not stage_as_candidate,
                                trigger_type="SCHEDULED" if is_scheduled else "MANUAL",
                                platform_job_id=job_id,
                                actor_user_id=requested_by_user_id,
                                models_dir=models_dir,
                            )
                            reg_session.commit()
                    summary = {
                        "mode": "scoped",
                        "suite_run_id": suite_res.get("suite_run_id"),
                        "staged_as_candidate": stage_as_candidate,
                        "activated": not stage_as_candidate,
                        "snapshot_id": suite_res.get("snapshot_id"),
                        "trained_in_this_run": suite_res.get("trained_in_this_run"),
                        "insufficient_in_this_run": suite_res.get("insufficient_in_this_run"),
                        "total_ready_slots": suite_res.get("total_ready_slots"),
                    }
                else:
                    if ml_scope.enforced and not ml_scope.has_all_access:
                        raise ValueError(
                            "Tài khoản giới hạn theo chi nhánh không được huấn luyện dự báo toàn hệ thống."
                        )
                    snapshot = pin_active_snapshot(settings)
                    ml_res = run_training_pipeline(
                        source_path=snapshot.daily_parquet,
                        models_dir=models_dir,
                        preferred_model="auto",
                        missing_day_policy="reject",
                        source_snapshot=snapshot,
                        settings=settings,
                    )
                    summary = {
                        "model_id": ml_res.get("model_id"),
                        "model_type": ml_res.get("model_type"),
                        "wape": ml_res.get("wape"),
                        "mae": ml_res.get("mae"),
                        "forecast_total": ml_res.get("forecast_total"),
                    }
            elif job_type == "ALERT_EVALUATION":
                from app.modules.alerts.service import run_alert_evaluation_scan

                profile = resolve_sales_source_profile(settings, None)
                with session_scope(settings) as alert_session:
                    alert_scope = resolve_user_location_scope_from_session(
                        alert_session,
                        current_user=actor_user,
                        source_namespace=profile.source_namespace,
                    )
                    if alert_scope.enforced and not alert_scope.has_all_access:
                        raise ValueError(
                            "Tài khoản giới hạn theo chi nhánh không được chạy quét quy tắc cảnh báo toàn hệ thống."
                        )
                    eval_res = run_alert_evaluation_scan(
                        alert_session,
                        settings=settings,
                        source_namespace=profile.source_namespace,
                    )
                summary = {
                    "evaluated_rules_count": eval_res.evaluated_rules_count,
                    "skipped_unbuilt_rules_count": eval_res.skipped_unbuilt_rules_count,
                    "active_signals_found": eval_res.active_signals_found,
                    "created_events_count": eval_res.created_events_count,
                    "deduplicated_existing_count": eval_res.deduplicated_existing_count,
                    "suppressed_cooldown_count": eval_res.suppressed_cooldown_count,
                }
            else:
                raise ValueError(f"Unsupported job_type={job_type}")

            if before_finalize_hook is not None:
                before_finalize_hook(job_id, lease_token)

            duration_ms = max(0, int((time.perf_counter() - started_perf) * 1000))
            with session_scope(settings) as fin_session:
                row = fin_session.scalar(
                    select(PlatformJob).where(PlatformJob.id == job_id).with_for_update()
                )
                if row is None or row.lease_token != lease_token or row.status != "RUNNING":
                    return True
                if row.cancel_requested_at is not None:
                    self._finalize_cancelled(fin_session, row=row, lease_token=lease_token)
                    return True

                now = _utc_now()
                row.checkpoint = "COMPLETED"
                row.status = "SUCCEEDED"
                row.result_summary_json = json.dumps(summary, ensure_ascii=False)
                row.artifact_relpath = artifact_relpath
                row.artifact_filename = artifact_filename
                row.artifact_sha256 = artifact_sha256
                row.duration_ms = duration_ms
                row.finished_at = now
                row.heartbeat_at = now
                row.lease_token = None
                row.lease_expires_at = None
                row.error_code = None
                row.error_message = None
                row.updated_at = now

                if row.schedule_id is not None:
                    sched = fin_session.scalar(
                        select(JobSchedule).where(JobSchedule.id == row.schedule_id).with_for_update()
                    )
                    if sched is not None:
                        sched.last_run_at = now
                        sched.last_success_at = now
                        sched.last_status = "SUCCEEDED"
                        sched.last_duration_ms = duration_ms
                        sched.last_error_code = None
                        sched.last_error_message = None
                        sched.consecutive_failures = 0
                        sched.updated_at = now

                export_pub_for_delivery: str | None = None
                if job_type == "REPORT_SNAPSHOT" and built_full_report is not None:
                    exp_run = fin_session.scalar(
                        select(ReportExportRun)
                        .where(ReportExportRun.platform_job_id == row.id)
                        .with_for_update()
                    )
                    eff_filters = built_pinned_filters or built_full_report.applied_filters
                    if exp_run is None:
                        exp_run = ReportExportRun(
                            public_id=_gen_id("rexp"),
                            source_namespace=row.source_namespace,
                            template_id=None,
                            template_version=None,
                            platform_job_id=row.id,
                            report_type=built_full_report.report_type,
                            report_title=REPORT_TITLES.get(
                                built_full_report.report_type,
                                built_full_report.report_title,
                            ),
                            export_format=built_export_format,
                            trigger_type="SCHEDULED_JOB" if is_scheduled else "QUEUED_JOB",
                            filters_json=eff_filters.model_dump_json(),
                            location_id=eff_filters.location_id,
                            metric_registry_version=built_full_report.metric_registry_version,
                            delivery_status=(
                                "PENDING" if report_recipients else "NOT_REQUESTED"
                            ),
                            requested_recipients_json=json.dumps(
                                report_recipients, ensure_ascii=False
                            ),
                            requested_by_user_id=row.requested_by_user_id,
                            created_at=row.created_at,
                        )
                        fin_session.add(exp_run)
                    exp_run.source_layer = built_full_report.source_layer
                    exp_run.data_classification = built_full_report.data_classification
                    exp_run.metric_registry_version = built_full_report.metric_registry_version
                    exp_run.snapshot_token = built_full_report.snapshot_token
                    exp_run.snapshot_label = built_full_report.snapshot_label
                    exp_run.row_count = built_full_report.summary.total_rows
                    exp_run.file_size_bytes = int(summary.get("size_bytes", 0))  # type: ignore[arg-type]
                    exp_run.artifact_relpath = artifact_relpath
                    exp_run.artifact_filename = artifact_filename
                    exp_run.artifact_sha256 = artifact_sha256
                    exp_run.status = "SUCCEEDED"
                    exp_run.error_code = None
                    exp_run.error_message = None
                    exp_run.completed_at = now
                    export_pub_for_delivery = exp_run.public_id

                fin_session.commit()

            if export_pub_for_delivery and report_recipients:
                with session_scope(settings) as deliv_session:
                    attempt_report_email_delivery(
                        deliv_session,
                        settings=settings,
                        current_user=actor_user,
                        export_public_id=export_pub_for_delivery,
                        payload=TriggerReportDeliveryRequest(recipients=report_recipients),
                        smtp_sender=smtp_sender,
                        raise_on_failure=False,
                    )
            return True
        except Exception as exc:
            if simulate_crash_during_execution:
                # Crash test helper leaves row RUNNING with expired lease cleanly for worker 2 takeover
                return True
            logger.warning("Platform job_id=%s failed: %s", job_id, type(exc).__name__)
            err_code = str(getattr(exc, "error_code", "PLATFORM_JOB_FAILED"))[:64]
            err_msg = str(getattr(exc, "message", str(exc) or "Thực thi tác vụ không thành công."))[:500]
            duration_ms = max(0, int((time.perf_counter() - started_perf) * 1000))
            self._handle_job_failure(
                settings=settings,
                job_id=job_id,
                lease_token=lease_token,
                error_code=err_code,
                error_message=err_msg,
                duration_ms=duration_ms,
            )
            return True

    def _claim_next_job(
        self,
        settings: Settings,
    ) -> tuple[int, str, int | None, str, str | None, dict[str, object], int | None, bool] | None:
        profile = resolve_sales_source_profile(settings, None)
        now = _utc_now()
        lease_token = secrets.token_hex(16)
        lease_expires = now + timedelta(seconds=max(10, settings.platform_job_lease_seconds))

        with session_scope(settings) as session:
            job = session.scalar(
                select(PlatformJob)
                .where(
                    PlatformJob.source_namespace == profile.source_namespace,
                    or_(
                        (
                            (PlatformJob.status == "QUEUED")
                            & (
                                PlatformJob.next_retry_at.is_(None)
                                | (PlatformJob.next_retry_at <= now)
                            )
                        ),
                        (PlatformJob.status == "RUNNING")
                        & (PlatformJob.lease_expires_at < now),
                    ),
                )
                .order_by(PlatformJob.created_at.asc(), PlatformJob.id.asc())
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if job is None:
                return None

            params: dict[str, object] = {}
            if job.params_json:
                try:
                    loaded = json.loads(job.params_json)
                    if isinstance(loaded, dict):
                        params = loaded
                except (ValueError, TypeError):
                    params = {}

            job.status = "RUNNING"
            if job.checkpoint == "QUEUED":
                job.checkpoint = "LEASED"
            job.attempt_count += 1
            job.worker_id = self._worker_id
            job.lease_token = lease_token
            job.lease_expires_at = lease_expires
            job.heartbeat_at = now
            if job.started_at is None:
                job.started_at = now
            job.updated_at = now

            if job.schedule_id is not None:
                sched = session.scalar(
                    select(JobSchedule).where(JobSchedule.id == job.schedule_id).with_for_update()
                )
                if sched is not None:
                    sched.last_status = "RUNNING"
                    sched.updated_at = now

            session.commit()
            return (
                job.id,
                lease_token,
                job.requested_by_user_id,
                job.job_type,
                job.target_ref,
                params,
                job.location_id,
                job.trigger_type == "SCHEDULED",
            )

    def _finalize_cancelled(
        self,
        session: Session,
        *,
        row: PlatformJob,
        lease_token: str,
    ) -> None:
        if row.lease_token != lease_token:
            return
        now = _utc_now()
        row.status = "CANCELLED"
        row.finished_at = now
        row.lease_token = None
        row.lease_expires_at = None
        row.error_code = "JOB_CANCELLED_BY_OPERATOR"
        row.error_message = "Tác vụ đã bị hủy theo yêu cầu vận hành."
        row.updated_at = now
        linked_run = session.scalar(
            select(ReportExportRun)
            .where(ReportExportRun.platform_job_id == row.id)
            .with_for_update()
        )
        if linked_run is not None and linked_run.status in ("QUEUED", "RUNNING"):
            linked_run.status = "FAILED"
            linked_run.error_code = "JOB_CANCELLED_BY_OPERATOR"
            linked_run.error_message = row.error_message
            linked_run.completed_at = now
        if row.schedule_id is not None:
            sched = session.scalar(
                select(JobSchedule).where(JobSchedule.id == row.schedule_id).with_for_update()
            )
            if sched is not None:
                sched.last_status = "CANCELLED"
                sched.updated_at = now
        session.commit()

    def _handle_job_failure(
        self,
        *,
        settings: Settings,
        job_id: int,
        lease_token: str,
        error_code: str,
        error_message: str,
        duration_ms: int,
    ) -> None:
        now = _utc_now()
        with session_scope(settings) as session:
            row = session.scalar(
                select(PlatformJob).where(PlatformJob.id == job_id).with_for_update()
            )
            if row is None or row.lease_token != lease_token:
                return
            if row.cancel_requested_at is not None:
                self._finalize_cancelled(session, row=row, lease_token=lease_token)
                return

            backoff_seconds = 15
            sched: JobSchedule | None = None
            if row.schedule_id is not None:
                sched = session.scalar(
                    select(JobSchedule).where(JobSchedule.id == row.schedule_id).with_for_update()
                )
                if sched is not None:
                    backoff_seconds = int(sched.retry_backoff_seconds)

            terminal_acl_error = error_code in (
                "ROLE_PERMISSION_DENIED",
                "LOCATION_ACCESS_DENIED",
                "REPORT_TEMPLATE_FORBIDDEN",
                "INVALID_REPORT_FILTER",
            )
            will_retry = (not terminal_acl_error) and (row.attempt_count < row.max_attempts)
            row.lease_token = None
            row.lease_expires_at = None
            row.duration_ms = duration_ms
            row.error_code = error_code
            row.error_message = error_message
            row.updated_at = now

            if will_retry:
                row.status = "QUEUED"
                row.next_retry_at = now + timedelta(seconds=backoff_seconds)
            else:
                row.status = "FAILED"
                row.finished_at = now
                linked_run = session.scalar(
                    select(ReportExportRun)
                    .where(ReportExportRun.platform_job_id == row.id)
                    .with_for_update()
                )
                if linked_run is not None:
                    linked_run.status = "FAILED"
                    linked_run.error_code = error_code
                    linked_run.error_message = error_message
                    linked_run.completed_at = now

            if sched is not None:
                sched.last_run_at = now
                sched.last_status = "QUEUED" if will_retry else "FAILED"
                sched.last_duration_ms = duration_ms
                sched.last_error_code = error_code
                sched.last_error_message = error_message
                if not will_retry:
                    sched.consecutive_failures += 1
                sched.updated_at = now

            session.commit()
