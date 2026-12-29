from __future__ import annotations

from datetime import date, datetime, timezone
import json
from pathlib import Path
import secrets
from typing import Any

import duckdb
from sqlalchemy import delete, select, text, update
from sqlalchemy.orm import Session

from app.core.config import REPO_ROOT, Settings
from app.core.errors import (
    AnomalyEventNotFoundError,
    GoldDatasetNotReadyError,
    InvalidAnomalyConfigError,
    LocationAccessDeniedError,
)
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import load_active_gold_snapshot
from app.modules.anomalies.engine import (
    DETECTOR_LABELS_VI,
    DIRECTION_LABELS_VI,
    GUARDRAIL_BANNER_VI,
    KIND_LABELS_VI,
    METRIC_LABELS_VI,
    SENSITIVITY_LABELS_VI,
    SEVERITY_LABELS_VI,
    atomic_write_anomaly_artifact,
    run_evaluated_anomaly_scan,
)
from app.modules.anomalies.models import (
    AnomalyCalibrationPolicy,
    AnomalyDetectorRun,
    AnomalyEvent,
    AnomalyFeedbackLabel,
)
from app.modules.anomalies.schemas import (
    ANOMALY_DETECTOR_VERSION,
    ANOMALY_PROTOCOL_VERSION,
    AnomalyCalibrationPolicyPublic,
    AnomalyContextPoint,
    AnomalyDetectorMethod,
    AnomalyDetectorRunSummary,
    AnomalyDirection,
    AnomalyEvaluationResponse,
    AnomalyEventDetailResponse,
    AnomalyEventItem,
    AnomalyEvidenceItem,
    AnomalyFeedbackSummary,
    AnomalyFeedbackVerdict,
    AnomalyKpiCounts,
    AnomalyMetricId,
    AnomalyOverviewResponse,
    AnomalyPipelineGateSummary,
    AnomalyScopeType,
    AnomalySensitivityMode,
    AnomalySeverity,
    AnomalyTrendMarker,
    BenchmarkScenarioSummary,
    DetectorBenchmarkMethodRow,
    EmpiricalFeedbackEvaluationSummary,
    PipelineGateStatus,
    SubmitAnomalyFeedbackRequest,
    SuppressedGateDiagnosticItem,
    TriggerAnomalyScanRequest,
    UpdateAnomalyPolicyRequest,
)
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.organization.access import (
    UserLocationScope,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.quality.service import get_quality_overview
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sources.models import SourceSyncRun

VERDICT_LABELS_VI: dict[AnomalyFeedbackVerdict, str] = {
    "CONFIRMED_ANOMALY": "Đúng bất thường vận hành",
    "FALSE_ALARM": "Báo động nhầm",
    "KNOWN_BUSINESS_EVENT": "Sự kiện kinh doanh đã biết",
    "DATA_QUALITY_ISSUE": "Ảnh hưởng từ dữ liệu nguồn",
}

GATE_LABELS_VI: dict[PipelineGateStatus, str] = {
    "HEALTHY": "Đã qua cổng chất lượng & lịch nghỉ",
    "WARNING_DEGRADED": "Đang theo dõi độ mới dữ liệu",
    "OUTAGE_OR_HALTED": "Đang bật khóa chặn cảnh báo sụt giảm do sự cố nạp dữ liệu",
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _resolve_anomaly_artifacts_root(settings: Settings, source_namespace: str) -> Path:
    base = Path(settings.forecast_models_dir)
    if source_namespace and source_namespace != "default" and base.name != source_namespace:
        return base / source_namespace / "anomalies"
    return base / "anomalies"


def _acquire_namespace_advisory_lock(session: Session, source_namespace: str) -> None:
    lock_key = f"anomaly_49_ns_lock:{source_namespace}"
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {"lock_key": lock_key},
    )


def _get_or_create_policy(
    session: Session,
    source_namespace: str,
) -> AnomalyCalibrationPolicy:
    row = session.scalar(
        select(AnomalyCalibrationPolicy).where(
            AnomalyCalibrationPolicy.source_namespace == source_namespace
        )
    )
    if row is not None:
        return row
    _acquire_namespace_advisory_lock(session, source_namespace)
    row = session.scalar(
        select(AnomalyCalibrationPolicy).where(
            AnomalyCalibrationPolicy.source_namespace == source_namespace
        )
    )
    if row is not None:
        return row
    row = AnomalyCalibrationPolicy(
        source_namespace=source_namespace,
        sensitivity_mode="BALANCED",
        max_validation_false_alert_rate=0.05,
        min_history_days=42,
        max_product_segments=30,
        suppress_on_pipeline_outage=True,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def _policy_to_public(row: AnomalyCalibrationPolicy) -> AnomalyCalibrationPolicyPublic:
    mode: AnomalySensitivityMode = row.sensitivity_mode  # type: ignore[assignment]
    return AnomalyCalibrationPolicyPublic(
        source_namespace=row.source_namespace,
        sensitivity_mode=mode,
        sensitivity_label_vi=SENSITIVITY_LABELS_VI.get(mode, SENSITIVITY_LABELS_VI["BALANCED"]),
        max_validation_false_alert_rate=round(float(row.max_validation_false_alert_rate), 4),
        min_history_days=int(row.min_history_days),
        max_product_segments=int(row.max_product_segments),
        suppress_on_pipeline_outage=bool(row.suppress_on_pipeline_outage),
        updated_at=row.updated_at,
    )


def _evaluate_pipeline_health_gate(
    session: Session,
    *,
    settings: Settings,
    source_namespace: str,
) -> tuple[PipelineGateStatus, bool, str, str]:
    """Inspect QUALITY-42 overview and latest sync runs so pipeline outages are never misclassified as business drops."""
    quality_gate_passed = True
    freshness_sla = "WITHIN_SLA"
    has_halted_batch = False
    has_contract_breach = False
    try:
        qo = get_quality_overview(session, settings=settings)
        quality_gate_passed = bool(qo.quality_gate_passed)
        freshness_sla = str(qo.freshness.sla_status)
        has_halted_batch = qo.halted_batch_alert is not None
        has_contract_breach = any(
            getattr(ce, "compliance_status", getattr(ce, "status", ""))
            in ("THRESHOLD_BREACHED", "DRIFT_DETECTED", "NON_COMPLIANT", "FAILED")
            for ce in qo.contract_evaluations
        )
    except Exception:
        pass

    has_failed_latest_sync = False
    try:
        latest_sync = session.scalar(
            select(SourceSyncRun)
            .where(SourceSyncRun.source_namespace == source_namespace)
            .order_by(SourceSyncRun.started_at.desc(), SourceSyncRun.id.desc())
            .limit(1)
        )
        if latest_sync is not None and str(latest_sync.status).upper() == "FAILED":
            has_failed_latest_sync = True
    except Exception:
        has_failed_latest_sync = False

    if (not quality_gate_passed) or has_halted_batch or has_contract_breach or has_failed_latest_sync:
        return (
            "OUTAGE_OR_HALTED",
            quality_gate_passed,
            freshness_sla,
            "Phát hiện lô nạp dữ liệu tạm dừng, vi phạm hợp đồng cấu trúc hoặc lỗi đồng bộ gần nhất — "
            "hệ thống tự động chặn cảnh báo sụt giảm doanh thu ở đuôi kỳ để tránh báo động sai.",
        )

    if freshness_sla in ("WARNING", "BREACHED"):
        return (
            "WARNING_DEGRADED",
            quality_gate_passed,
            freshness_sla,
            "Phiên chụp hiện tại đạt chuẩn kiểm định cấu trúc nhưng chưa được làm mới gần đây; "
            "các biến động được đánh giá trong phạm vi kỳ dữ liệu đã xuất bản.",
        )

    return (
        "HEALTHY",
        quality_gate_passed,
        freshness_sla,
        "Luồng dữ liệu đạt chuẩn kiểm định và lịch nghỉ cửa hàng đã được đối chiếu trước khi chấm điểm bất thường.",
    )


def _execute_and_persist_detector_run(
    session: Session,
    *,
    settings: Settings,
    source_namespace: str,
    policy: AnomalyCalibrationPolicy,
    trigger_type: str,
    actor_user_id: int | None,
) -> AnomalyDetectorRun:
    paths = PipelinePaths.from_settings(settings)
    snapshot = load_active_gold_snapshot(paths, verify_checksums=True)
    gate_status, _q_ok, _fresh_sla, gate_summary_vi = _evaluate_pipeline_health_gate(
        session,
        settings=settings,
        source_namespace=source_namespace,
    )

    engine_res = run_evaluated_anomaly_scan(
        snapshot,
        settings=settings,
        session=session,
        sensitivity_mode=policy.sensitivity_mode,  # type: ignore[arg-type]
        max_validation_false_alert_rate=float(policy.max_validation_false_alert_rate),
        min_history_days=int(policy.min_history_days),
        max_product_segments=int(policy.max_product_segments),
        pipeline_gate_status=gate_status,
        suppress_on_pipeline_outage=bool(policy.suppress_on_pipeline_outage),
    )

    ts = _utc_now().strftime("%Y%m%d_%H%M%S_%f")
    detector_run_id = f"arun_{ts}_{secrets.token_hex(3)}"
    artifacts_root = _resolve_anomaly_artifacts_root(settings, source_namespace)
    artifact_file = artifacts_root / "runs" / detector_run_id / "detector_reference.json"

    benchmark_payload = {
        "detector_run_id": detector_run_id,
        "protocol_version": engine_res.protocol_version,
        "detector_version": engine_res.detector_version,
        "snapshot_id": engine_res.snapshot_id,
        "gold_run_id": engine_res.gold_run_id,
        "data_fingerprint": engine_res.data_fingerprint,
        "champion_detector": engine_res.champion_detector,
        "sensitivity_mode": policy.sensitivity_mode,
        "validation_threshold": engine_res.validation_threshold,
        "baseline_validation_threshold": engine_res.baseline_validation_threshold,
        "split_summary": engine_res.split_summary,
        "method_comparisons": [m.model_dump(mode="json") for m in engine_res.method_comparisons],
        "scenario_results": [s.model_dump(mode="json") for s in engine_res.scenario_results],
    }
    gate_payload = {
        "gate_status": gate_status,
        "summary_vi": gate_summary_vi,
        "suppressed_missing_days_count": engine_res.suppressed_missing_days_count,
        "suppressed_calendar_closed_days_count": engine_res.suppressed_calendar_closed_days_count,
        "suppressed_pipeline_drop_count": engine_res.suppressed_pipeline_drop_count,
        "suppressed_samples": [
            s.model_dump(mode="json") for s in engine_res.suppressed_samples
        ],
    }

    artifact_sha256 = atomic_write_anomaly_artifact(
        artifact_file,
        {
            "benchmark": benchmark_payload,
            "pipeline_gate": gate_payload,
            "detected_events_count": len(engine_res.events),
        },
    )
    try:
        rel_path = artifact_file.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:
        rel_path = artifact_file.name

    # Supersede older ACTIVE runs for this namespace and prune old event rows from superseded runs to keep DB lean
    old_active_ids = list(
        session.scalars(
            select(AnomalyDetectorRun.id).where(
                AnomalyDetectorRun.source_namespace == source_namespace,
                AnomalyDetectorRun.lifecycle_status == "ACTIVE",
            )
        )
    )
    if old_active_ids:
        session.execute(
            update(AnomalyDetectorRun)
            .where(AnomalyDetectorRun.id.in_(old_active_ids))
            .values(lifecycle_status="SUPERSEDED")
        )
        # Keep only the latest 3 historical runs' event rows; feedback lives independently in anomaly_feedback_labels!
        stale_run_ids = list(
            session.scalars(
                select(AnomalyDetectorRun.id)
                .where(
                    AnomalyDetectorRun.source_namespace == source_namespace,
                    AnomalyDetectorRun.lifecycle_status == "SUPERSEDED",
                )
                .order_by(AnomalyDetectorRun.created_at.desc(), AnomalyDetectorRun.id.desc())
                .offset(2)
            )
        )
        if stale_run_ids:
            session.execute(
                delete(AnomalyEvent).where(AnomalyEvent.detector_run_pk.in_(stale_run_ids))
            )

    run_row = AnomalyDetectorRun(
        public_id=_gen_id("adtr"),
        source_namespace=source_namespace,
        detector_run_id=detector_run_id,
        protocol_version=engine_res.protocol_version,
        detector_version=engine_res.detector_version,
        lifecycle_status="ACTIVE",
        trigger_type=trigger_type,
        snapshot_id=engine_res.snapshot_id,
        gold_run_id=engine_res.gold_run_id,
        data_fingerprint=engine_res.data_fingerprint,
        data_classification=engine_res.data_classification,
        currency=engine_res.currency,
        store_period_start=engine_res.store_period_start,
        store_period_end=engine_res.store_period_end,
        champion_detector=engine_res.champion_detector,
        baseline_detector="seasonal_mad_baseline",
        sensitivity_mode=policy.sensitivity_mode,
        validation_threshold=engine_res.validation_threshold,
        baseline_validation_threshold=engine_res.baseline_validation_threshold,
        holdout_precision=engine_res.holdout_precision,
        holdout_recall=engine_res.holdout_recall,
        holdout_f1=engine_res.holdout_f1,
        holdout_false_alert_rate=engine_res.holdout_false_alert_rate,
        holdout_detection_delay_days=engine_res.holdout_detection_delay_days,
        outage_false_drop_rate=engine_res.outage_false_drop_rate,
        pipeline_gate_status=gate_status,
        suppressed_missing_days_count=engine_res.suppressed_missing_days_count,
        suppressed_calendar_closed_days_count=engine_res.suppressed_calendar_closed_days_count,
        suppressed_pipeline_drop_count=engine_res.suppressed_pipeline_drop_count,
        detected_events_count=len(engine_res.events),
        benchmark_json=json.dumps(benchmark_payload, ensure_ascii=False, default=str),
        gate_diagnostics_json=json.dumps(gate_payload, ensure_ascii=False, default=str),
        artifact_rel_path=rel_path[:255],
        artifact_sha256=artifact_sha256,
        created_by_user_id=actor_user_id,
    )
    session.add(run_row)
    session.flush()

    for ev in engine_res.events:
        ev_pub = _gen_id("aevt")
        session.add(
            AnomalyEvent(
                public_id=ev_pub,
                source_namespace=source_namespace,
                detector_run_pk=int(run_row.id),
                detector_run_id=detector_run_id,
                snapshot_id=engine_res.snapshot_id,
                episode_fingerprint=ev.episode_fingerprint,
                scope_type=ev.scope_type,
                segment_key=ev.segment_key,
                segment_label_vi=ev.segment_label_vi,
                category_name=ev.category_name,
                product_public_id=ev.product_public_id,
                location_public_id=ev.location_public_id,
                metric_id=ev.metric_id,
                unit_code=ev.unit_code,
                anomaly_kind=ev.anomaly_kind,
                direction=ev.direction,
                severity=ev.severity,
                detector_method=ev.detector_method,
                start_date=ev.start_date,
                end_date=ev.end_date,
                peak_date=ev.peak_date,
                duration_days=ev.duration_days,
                observed_value=ev.observed_value,
                expected_value=ev.expected_value,
                expected_lower=ev.expected_lower,
                expected_upper=ev.expected_upper,
                impact_delta=ev.impact_delta,
                cumulative_impact_delta=ev.cumulative_impact_delta,
                impact_pct=ev.impact_pct,
                anomaly_score=ev.anomaly_score,
                calibrated_threshold=ev.calibrated_threshold,
                headline_vi=ev.headline_vi,
                summary_vi=ev.summary_vi,
                guardrail_note_vi=ev.guardrail_note_vi,
                evidence_json=json.dumps(
                    [item.model_dump(mode="json") for item in ev.evidence_items],
                    ensure_ascii=False,
                ),
                inspection_suggestions_json=json.dumps(
                    ev.inspection_suggestions,
                    ensure_ascii=False,
                ),
                context_series_json=json.dumps(
                    [pt.model_dump(mode="json") for pt in ev.context_series],
                    ensure_ascii=False,
                ),
            )
        )

    session.commit()
    session.refresh(run_row)
    return run_row


def ensure_active_detector_run(
    session: Session,
    *,
    settings: Settings,
    source_namespace: str,
) -> tuple[AnomalyDetectorRun | None, AnomalyCalibrationPolicy]:
    """Return the active AnomalyDetectorRun aligned with the current Gold snapshot & pipeline gate, bootstrapping if needed."""
    policy = _get_or_create_policy(session, source_namespace)
    paths = PipelinePaths.from_settings(settings)
    try:
        snapshot = load_active_gold_snapshot(paths, verify_checksums=True)
    except GoldDatasetNotReadyError:
        session.commit()
        return None, policy

    live_gate_status, _, _, _ = _evaluate_pipeline_health_gate(
        session,
        settings=settings,
        source_namespace=source_namespace,
    )

    active_run = session.scalar(
        select(AnomalyDetectorRun)
        .where(
            AnomalyDetectorRun.source_namespace == source_namespace,
            AnomalyDetectorRun.lifecycle_status == "ACTIVE",
        )
        .order_by(AnomalyDetectorRun.created_at.desc(), AnomalyDetectorRun.id.desc())
        .limit(1)
    )
    snap_id_val = str(snapshot.manifest.snapshot_id or snapshot.manifest.gold_run_id)
    if (
        active_run is not None
        and active_run.snapshot_id == snap_id_val
        and active_run.pipeline_gate_status == live_gate_status
    ):
        return active_run, policy

    # Serialize concurrent initial bootstrap across parallel requests (/dashboard + /anomalies)
    _acquire_namespace_advisory_lock(session, source_namespace)
    active_run_recheck = session.scalar(
        select(AnomalyDetectorRun)
        .where(
            AnomalyDetectorRun.source_namespace == source_namespace,
            AnomalyDetectorRun.lifecycle_status == "ACTIVE",
        )
        .order_by(AnomalyDetectorRun.created_at.desc(), AnomalyDetectorRun.id.desc())
        .limit(1)
    )
    if (
        active_run_recheck is not None
        and active_run_recheck.snapshot_id == snap_id_val
        and active_run_recheck.pipeline_gate_status == live_gate_status
    ):
        return active_run_recheck, policy

    daily_row_count = 0
    if snapshot.daily_parquet.is_file():
        con = duckdb.connect(":memory:")
        try:
            cnt_r = con.execute(
                "SELECT COUNT(*) FROM read_parquet(?)",
                [str(snapshot.daily_parquet)],
            ).fetchone()
            daily_row_count = int(cnt_r[0]) if cnt_r else 0
        finally:
            con.close()

    if daily_row_count == 0:
        stale_actives = session.scalars(
            select(AnomalyDetectorRun).where(
                AnomalyDetectorRun.source_namespace == source_namespace,
                AnomalyDetectorRun.lifecycle_status == "ACTIVE",
            )
        ).all()
        for stale in stale_actives:
            stale.lifecycle_status = "SUPERSEDED"
        session.commit()
        return None, policy

    new_run = _execute_and_persist_detector_run(
        session,
        settings=settings,
        source_namespace=source_namespace,
        policy=policy,
        trigger_type="AUTO_SNAPSHOT_SYNC",
        actor_user_id=None,
    )
    return new_run, policy


def _load_feedback_map(
    session: Session,
    source_namespace: str,
    fingerprints: list[str],
) -> dict[str, AnomalyFeedbackSummary]:
    if not fingerprints:
        return {}
    rows = session.execute(
        select(AnomalyFeedbackLabel, AuthUser.username)
        .outerjoin(AuthUser, AnomalyFeedbackLabel.actor_user_id == AuthUser.id)
        .where(
            AnomalyFeedbackLabel.source_namespace == source_namespace,
            AnomalyFeedbackLabel.episode_fingerprint.in_(fingerprints),
        )
    ).all()
    out: dict[str, AnomalyFeedbackSummary] = {}
    for fb_row, uname in rows:
        verdict: AnomalyFeedbackVerdict = fb_row.verdict  # type: ignore[assignment]
        out[str(fb_row.episode_fingerprint)] = AnomalyFeedbackSummary(
            feedback_id=str(fb_row.public_id),
            verdict=verdict,
            verdict_label_vi=VERDICT_LABELS_VI.get(verdict, verdict),
            note=fb_row.note,
            actor_username=str(uname) if uname else None,
            updated_at=fb_row.updated_at,
        )
    return out


def _event_row_to_item(
    row: AnomalyEvent,
    feedback_map: dict[str, AnomalyFeedbackSummary],
) -> AnomalyEventItem:
    evidence_raw = json.loads(row.evidence_json) if row.evidence_json else []
    suggestions_raw = (
        json.loads(row.inspection_suggestions_json)
        if row.inspection_suggestions_json
        else []
    )
    m_id: AnomalyMetricId = row.metric_id  # type: ignore[assignment]
    kind: AnomalyKind = row.anomaly_kind  # type: ignore[assignment]
    direction: AnomalyDirection = row.direction  # type: ignore[assignment]
    severity: AnomalySeverity = row.severity  # type: ignore[assignment]
    method: AnomalyDetectorMethod = row.detector_method  # type: ignore[assignment]

    return AnomalyEventItem(
        event_id=row.public_id,
        episode_fingerprint=row.episode_fingerprint,
        detector_run_id=row.detector_run_id,
        snapshot_id=row.snapshot_id,
        scope_type=row.scope_type,  # type: ignore[arg-type]
        segment_key=row.segment_key,
        segment_label_vi=row.segment_label_vi,
        category=row.category_name,
        product_id=row.product_public_id,
        location_id=row.location_public_id,
        metric_id=m_id,
        metric_label_vi=METRIC_LABELS_VI.get(m_id, m_id),
        unit_code=row.unit_code,  # type: ignore[arg-type]
        anomaly_kind=kind,
        anomaly_kind_label_vi=KIND_LABELS_VI.get(kind, kind),
        direction=direction,
        direction_label_vi=DIRECTION_LABELS_VI.get(direction, direction),
        severity=severity,
        severity_label_vi=SEVERITY_LABELS_VI.get(severity, severity),
        detector_method=method,
        detector_method_label_vi=DETECTOR_LABELS_VI.get(method, method),
        start_date=row.start_date,
        end_date=row.end_date,
        peak_date=row.peak_date,
        duration_days=int(row.duration_days),
        observed_value=float(row.observed_value),
        expected_value=float(row.expected_value),
        expected_lower=float(row.expected_lower),
        expected_upper=float(row.expected_upper),
        impact_delta=float(row.impact_delta),
        cumulative_impact_delta=float(row.cumulative_impact_delta),
        impact_pct=float(row.impact_pct) if row.impact_pct is not None else None,
        anomaly_score=float(row.anomaly_score),
        calibrated_threshold=float(row.calibrated_threshold),
        headline_vi=row.headline_vi,
        summary_vi=row.summary_vi,
        guardrail_note_vi=row.guardrail_note_vi,
        evidence_items=[AnomalyEvidenceItem.model_validate(x) for x in evidence_raw],
        inspection_suggestions=[str(s) for s in suggestions_raw],
        feedback=feedback_map.get(row.episode_fingerprint),
    )


def _enforce_scope_for_overview_filters(
    scope: UserLocationScope,
    *,
    scope_type: AnomalyScopeType | None,
    location_id: str | None,
) -> tuple[AnomalyScopeType | None, tuple[str, ...] | None]:
    if not scope.enforced or scope.has_all_access:
        return scope_type, (location_id,) if location_id else None

    if not scope.allowed_location_public_ids:
        raise LocationAccessDeniedError(
            "Tài khoản chưa được gán quyền truy cập chi nhánh để xem bất thường."
        )

    if scope_type in ("overall", "category", "product"):
        raise LocationAccessDeniedError(
            "Tài khoản phân quyền theo chi nhánh chỉ được xem bất thường cấp chi nhánh được phép."
        )

    if location_id:
        if location_id not in scope.allowed_location_public_ids:
            raise LocationAccessDeniedError(
                "Tài khoản không có quyền xem bất thường của chi nhánh đã chọn."
            )
        return "location", (location_id,)

    return "location", tuple(scope.allowed_location_public_ids)


def _assert_event_permitted_for_scope(row: AnomalyEvent, scope: UserLocationScope) -> None:
    if not scope.enforced or scope.has_all_access:
        return
    if (
        row.scope_type != "location"
        or not row.location_public_id
        or row.location_public_id not in scope.allowed_location_public_ids
    ):
        raise LocationAccessDeniedError(
            "Tài khoản không có quyền truy cập sự kiện bất thường ngoài phạm vi chi nhánh được phân công."
        )


def get_anomalies_overview(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    scope_type: AnomalyScopeType | None = None,
    category: str | None = None,
    product_id: str | None = None,
    location_id: str | None = None,
    metric_id: AnomalyMetricId | None = None,
    severity: AnomalySeverity | None = None,
    direction: AnomalyDirection | None = None,
    feedback_filter: str = "ALL",
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = 80,
) -> AnomalyOverviewResponse:
    if start_date and end_date and start_date > end_date:
        raise InvalidAnomalyConfigError("Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc.")

    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    eff_scope_type, eff_loc_ids = _enforce_scope_for_overview_filters(
        scope,
        scope_type=scope_type,
        location_id=location_id,
    )

    active_run, policy = ensure_active_detector_run(
        session,
        settings=settings,
        source_namespace=ns,
    )
    live_gate_status, q_ok, fresh_sla, gate_summary_vi = _evaluate_pipeline_health_gate(
        session,
        settings=settings,
        source_namespace=ns,
    )

    loc_rows = list(
        session.scalars(
            select(OrgLocation)
            .where(
                OrgLocation.source_namespace == ns,
                OrgLocation.is_system_unknown.is_(False),
                OrgLocation.status == "ACTIVE",
            )
            .order_by(OrgLocation.location_name.asc())
        )
    )
    available_locations = [
        {"location_id": str(l.public_id), "location_name": str(l.location_name)}
        for l in loc_rows
        if (not scope.enforced or scope.has_all_access or str(l.public_id) in scope.allowed_location_public_ids)
    ]

    if active_run is None:
        return AnomalyOverviewResponse(
            source_namespace=ns,
            snapshot_id=None,
            data_classification=profile.data_classification,
            is_demo=(profile.data_classification != "REAL_DATA"),
            currency="VND",
            detector_run_id=None,
            protocol_version=ANOMALY_PROTOCOL_VERSION,
            detector_version=ANOMALY_DETECTOR_VERSION,
            champion_detector="hybrid_calibrated_champion",
            champion_detector_label_vi=DETECTOR_LABELS_VI["hybrid_calibrated_champion"],
            guardrail_banner_vi=GUARDRAIL_BANNER_VI,
            counts=AnomalyKpiCounts(
                total_events=0,
                high_severity_count=0,
                medium_severity_count=0,
                low_severity_count=0,
                spike_count=0,
                drop_count=0,
                mismatch_count=0,
                unreviewed_count=0,
                confirmed_count=0,
                false_alarm_count=0,
            ),
            pipeline_gate=AnomalyPipelineGateSummary(
                gate_status=live_gate_status,
                gate_label_vi=GATE_LABELS_VI[live_gate_status],
                summary_vi="Chưa có phiên chụp dữ liệu xuất bản để chạy bộ dò bất thường.",
                suppressed_missing_days_count=0,
                suppressed_calendar_closed_days_count=0,
                suppressed_pipeline_drop_count=0,
                quality_gate_passed=q_ok,
                freshness_sla_status=fresh_sla,
                suppressed_samples=[],
            ),
            policy=_policy_to_public(policy),
            items=[],
            trend_markers=[],
            available_categories=[],
            available_locations=available_locations,
        )

    stmt = select(AnomalyEvent).where(
        AnomalyEvent.source_namespace == ns,
        AnomalyEvent.detector_run_pk == active_run.id,
    )
    if eff_scope_type is not None:
        stmt = stmt.where(AnomalyEvent.scope_type == eff_scope_type)
    if eff_loc_ids is not None:
        stmt = stmt.where(AnomalyEvent.location_public_id.in_(eff_loc_ids))
    if category:
        stmt = stmt.where(AnomalyEvent.category_name == category.strip())
    if product_id:
        stmt = stmt.where(AnomalyEvent.product_public_id == product_id.strip())
    if metric_id:
        stmt = stmt.where(AnomalyEvent.metric_id == metric_id)
    if severity:
        stmt = stmt.where(AnomalyEvent.severity == severity)
    if direction:
        stmt = stmt.where(AnomalyEvent.direction == direction)
    if start_date:
        stmt = stmt.where(AnomalyEvent.end_date >= start_date)
    if end_date:
        stmt = stmt.where(AnomalyEvent.start_date <= end_date)

    stmt = stmt.order_by(AnomalyEvent.peak_date.desc(), AnomalyEvent.anomaly_score.desc())
    all_matching_rows = list(session.scalars(stmt))

    # Available categories for filter dropdown (only for ALL_LOCATIONS users)
    available_categories: list[str] = []
    if not scope.enforced or scope.has_all_access:
        cat_vals = session.scalars(
            select(AnomalyEvent.category_name)
            .where(
                AnomalyEvent.source_namespace == ns,
                AnomalyEvent.detector_run_pk == active_run.id,
                AnomalyEvent.category_name.is_not(None),
            )
            .distinct()
        )
        available_categories = sorted({str(c) for c in cat_vals if c})

    fb_map = _load_feedback_map(
        session,
        ns,
        [r.episode_fingerprint for r in all_matching_rows],
    )
    all_items = [_event_row_to_item(r, fb_map) for r in all_matching_rows]

    norm_fb = (feedback_filter or "ALL").strip().upper()
    if norm_fb == "UNREVIEWED":
        filtered_items = [it for it in all_items if it.feedback is None]
    elif norm_fb in VERDICT_LABELS_VI:
        filtered_items = [
            it for it in all_items if it.feedback is not None and it.feedback.verdict == norm_fb
        ]
    else:
        filtered_items = all_items

    counts = AnomalyKpiCounts(
        total_events=len(filtered_items),
        high_severity_count=sum(1 for x in filtered_items if x.severity == "HIGH"),
        medium_severity_count=sum(1 for x in filtered_items if x.severity == "MEDIUM"),
        low_severity_count=sum(1 for x in filtered_items if x.severity == "LOW"),
        spike_count=sum(1 for x in filtered_items if x.direction == "SPIKE"),
        drop_count=sum(1 for x in filtered_items if x.direction == "DROP"),
        mismatch_count=sum(1 for x in filtered_items if x.direction == "MISMATCH"),
        unreviewed_count=sum(1 for x in filtered_items if x.feedback is None),
        confirmed_count=sum(
            1
            for x in filtered_items
            if x.feedback is not None and x.feedback.verdict == "CONFIRMED_ANOMALY"
        ),
        false_alarm_count=sum(
            1
            for x in filtered_items
            if x.feedback is not None and x.feedback.verdict == "FALSE_ALARM"
        ),
    )

    # Trend markers exclude items explicitly marked FALSE_ALARM or DATA_QUALITY_ISSUE so charts stay clean!
    trend_markers = [
        AnomalyTrendMarker(
            event_id=it.event_id,
            date=it.peak_date,
            start_date=it.start_date,
            end_date=it.end_date,
            metric_id=it.metric_id,
            direction=it.direction,
            severity=it.severity,
            observed_value=it.observed_value,
            expected_value=it.expected_value,
            impact_delta=it.impact_delta,
            impact_pct=it.impact_pct,
            headline_vi=it.headline_vi,
        )
        for it in filtered_items
        if it.feedback is None or it.feedback.verdict not in ("FALSE_ALARM", "DATA_QUALITY_ISSUE")
    ][:40]

    gate_raw = json.loads(active_run.gate_diagnostics_json) if active_run.gate_diagnostics_json else {}
    raw_samples = [
        SuppressedGateDiagnosticItem.model_validate(s)
        for s in gate_raw.get("suppressed_samples", [])
        if (not scope.enforced or scope.has_all_access or s.get("scope_type") == "location")
    ]

    champ: AnomalyDetectorMethod = active_run.champion_detector  # type: ignore[assignment]
    return AnomalyOverviewResponse(
        source_namespace=ns,
        snapshot_id=active_run.snapshot_id,
        data_classification=active_run.data_classification,  # type: ignore[arg-type]
        is_demo=(active_run.data_classification != "REAL_DATA"),
        currency=active_run.currency,
        detector_run_id=active_run.detector_run_id,
        protocol_version=active_run.protocol_version,
        detector_version=active_run.detector_version,
        champion_detector=champ,
        champion_detector_label_vi=DETECTOR_LABELS_VI.get(champ, champ),
        store_period_start=active_run.store_period_start,
        store_period_end=active_run.store_period_end,
        guardrail_banner_vi=GUARDRAIL_BANNER_VI,
        counts=counts,
        pipeline_gate=AnomalyPipelineGateSummary(
            gate_status=live_gate_status,
            gate_label_vi=GATE_LABELS_VI[live_gate_status],
            summary_vi=gate_summary_vi,
            suppressed_missing_days_count=int(active_run.suppressed_missing_days_count),
            suppressed_calendar_closed_days_count=int(
                active_run.suppressed_calendar_closed_days_count
            ),
            suppressed_pipeline_drop_count=int(active_run.suppressed_pipeline_drop_count),
            quality_gate_passed=q_ok,
            freshness_sla_status=fresh_sla,
            suppressed_samples=raw_samples,
        ),
        policy=_policy_to_public(policy),
        items=filtered_items[: max(1, min(limit, 200))],
        trend_markers=trend_markers,
        available_categories=available_categories,
        available_locations=available_locations,
    )


def get_anomaly_event_detail(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    event_public_id: str,
) -> AnomalyEventDetailResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )

    row = session.scalar(
        select(AnomalyEvent).where(
            AnomalyEvent.source_namespace == ns,
            AnomalyEvent.public_id == event_public_id,
        )
    )
    if row is None:
        raise AnomalyEventNotFoundError()

    _assert_event_permitted_for_scope(row, scope)

    run_row = session.scalar(
        select(AnomalyDetectorRun).where(AnomalyDetectorRun.id == row.detector_run_pk)
    )
    fb_map = _load_feedback_map(session, ns, [row.episode_fingerprint])
    base_item = _event_row_to_item(row, fb_map)
    ctx_raw = json.loads(row.context_series_json) if row.context_series_json else []
    data_cls = (
        run_row.data_classification if run_row is not None else profile.data_classification
    )

    return AnomalyEventDetailResponse(
        **base_item.model_dump(),
        currency=run_row.currency if run_row is not None else "VND",
        data_classification=data_cls,  # type: ignore[arg-type]
        is_demo=(data_cls != "REAL_DATA"),
        protocol_version=(
            run_row.protocol_version if run_row is not None else ANOMALY_PROTOCOL_VERSION
        ),
        detector_version=(
            run_row.detector_version if run_row is not None else ANOMALY_DETECTOR_VERSION
        ),
        context_series=[AnomalyContextPoint.model_validate(pt) for pt in ctx_raw],
    )


def submit_anomaly_feedback(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    event_public_id: str,
    payload: SubmitAnomalyFeedbackRequest,
) -> AnomalyEventDetailResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )

    row = session.scalar(
        select(AnomalyEvent).where(
            AnomalyEvent.source_namespace == ns,
            AnomalyEvent.public_id == event_public_id,
        )
    )
    if row is None:
        raise AnomalyEventNotFoundError()

    _assert_event_permitted_for_scope(row, scope)

    existing = session.scalar(
        select(AnomalyFeedbackLabel)
        .where(
            AnomalyFeedbackLabel.source_namespace == ns,
            AnomalyFeedbackLabel.episode_fingerprint == row.episode_fingerprint,
        )
        .with_for_update()
    )
    if existing is None:
        fb = AnomalyFeedbackLabel(
            public_id=_gen_id("afbk"),
            source_namespace=ns,
            episode_fingerprint=row.episode_fingerprint,
            latest_event_public_id=row.public_id,
            scope_type=row.scope_type,
            location_public_id=row.location_public_id,
            verdict=payload.verdict,
            note=payload.note,
            actor_user_id=current_user.id,
        )
        session.add(fb)
    else:
        existing.latest_event_public_id = row.public_id
        existing.verdict = payload.verdict
        existing.note = payload.note
        existing.actor_user_id = current_user.id
        existing.updated_at = _utc_now()

    session.commit()
    return get_anomaly_event_detail(
        session,
        settings=settings,
        current_user=current_user,
        event_public_id=event_public_id,
    )


def _run_row_to_summary(row: AnomalyDetectorRun) -> AnomalyDetectorRunSummary:
    champ: AnomalyDetectorMethod = row.champion_detector  # type: ignore[assignment]
    return AnomalyDetectorRunSummary(
        detector_run_id=row.detector_run_id,
        lifecycle_status=row.lifecycle_status,  # type: ignore[arg-type]
        trigger_type=row.trigger_type,
        protocol_version=row.protocol_version,
        detector_version=row.detector_version,
        snapshot_id=row.snapshot_id,
        data_fingerprint=row.data_fingerprint,
        champion_detector=champ,
        champion_detector_label_vi=DETECTOR_LABELS_VI.get(champ, champ),
        sensitivity_mode=row.sensitivity_mode,  # type: ignore[arg-type]
        validation_threshold=float(row.validation_threshold),
        holdout_precision=float(row.holdout_precision),
        holdout_recall=float(row.holdout_recall),
        holdout_f1=float(row.holdout_f1),
        holdout_false_alert_rate=float(row.holdout_false_alert_rate),
        holdout_detection_delay_days=float(row.holdout_detection_delay_days),
        outage_false_drop_rate=float(row.outage_false_drop_rate),
        detected_events_count=int(row.detected_events_count),
        artifact_sha256=row.artifact_sha256,
        created_at=row.created_at,
    )


def get_anomaly_evaluation(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> AnomalyEvaluationResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    if scope.enforced and not scope.has_all_access and not scope.allowed_location_public_ids:
        raise LocationAccessDeniedError(
            "Tài khoản chưa được cấp quyền chi nhánh để tra cứu đánh giá bộ dò bất thường."
        )

    active_run, policy = ensure_active_detector_run(
        session,
        settings=settings,
        source_namespace=ns,
    )

    fb_stmt = select(AnomalyFeedbackLabel).where(
        AnomalyFeedbackLabel.source_namespace == ns
    )
    if scope.enforced and not scope.has_all_access:
        fb_stmt = fb_stmt.where(
            AnomalyFeedbackLabel.scope_type == "location",
            AnomalyFeedbackLabel.location_public_id.in_(scope.allowed_location_public_ids),
        )
    fb_rows = list(session.scalars(fb_stmt))
    c_conf = sum(1 for r in fb_rows if r.verdict == "CONFIRMED_ANOMALY")
    c_fa = sum(1 for r in fb_rows if r.verdict == "FALSE_ALARM")
    c_known = sum(1 for r in fb_rows if r.verdict == "KNOWN_BUSINESS_EVENT")
    c_dq = sum(1 for r in fb_rows if r.verdict == "DATA_QUALITY_ISSUE")
    rev_total = len(fb_rows)

    valid_business_denom = c_conf + c_known + c_fa + c_dq
    emp_prec = (
        round((c_conf + c_known) / valid_business_denom, 4)
        if valid_business_denom > 0
        else None
    )
    emp_far = (
        round((c_fa + c_dq) / valid_business_denom, 4)
        if valid_business_denom > 0
        else None
    )
    emp_summary = EmpiricalFeedbackEvaluationSummary(
        reviewed_total=rev_total,
        confirmed_anomaly_count=c_conf,
        false_alarm_count=c_fa,
        known_business_event_count=c_known,
        data_quality_issue_count=c_dq,
        empirical_precision=emp_prec,
        empirical_false_alarm_rate=emp_far,
        note_vi=(
            f"Tổng hợp từ {rev_total} sự kiện đã được người dùng xác nhận trực tiếp trên hệ thống."
            if rev_total > 0
            else "Chưa có sự kiện nào được gắn nhãn phản hồi thực tế; hãy xác nhận trực tiếp trên từng sự kiện để theo dõi tỷ lệ báo nhầm vận hành."
        ),
    )

    threshold_rule_vi = (
        "Ngưỡng phát hiện được tối ưu hoàn toàn trên tập hiệu chuẩn trung gian dưới ràng buộc trần "
        "tỷ lệ báo nhầm cho phép; tuyệt đối không tinh chỉnh ngưỡng trực tiếp trên tập kiểm tra độc lập cuối kỳ."
    )
    leakage_rule_vi = (
        "Kỳ vọng mùa vụ và độ biến thiên tại mỗi ngày t chỉ đọc các ngày mở cửa trước ngày t (< t), "
        "không dùng trung bình trượt hai phía và tự động cách ly ngày thiếu dữ liệu hoặc ngày nghỉ."
    )

    if active_run is None:
        return AnomalyEvaluationResponse(
            source_namespace=ns,
            snapshot_id=None,
            data_classification=profile.data_classification,
            is_demo=(profile.data_classification != "REAL_DATA"),
            protocol_version=ANOMALY_PROTOCOL_VERSION,
            detector_version=ANOMALY_DETECTOR_VERSION,
            threshold_selection_rule_vi=threshold_rule_vi,
            leakage_guard_summary_vi=leakage_rule_vi,
            split_summary={},
            active_run=None,
            method_comparisons=[],
            scenario_results=[],
            empirical_feedback=emp_summary,
            recent_runs=[],
            policy=_policy_to_public(policy),
        )

    bench = json.loads(active_run.benchmark_json) if active_run.benchmark_json else {}
    methods = [
        DetectorBenchmarkMethodRow.model_validate(m)
        for m in bench.get("method_comparisons", [])
    ]
    scenarios = [
        BenchmarkScenarioSummary.model_validate(s)
        for s in bench.get("scenario_results", [])
    ]
    split_sum = {str(k): int(v) for k, v in bench.get("split_summary", {}).items()}

    recent_rows = list(
        session.scalars(
            select(AnomalyDetectorRun)
            .where(AnomalyDetectorRun.source_namespace == ns)
            .order_by(AnomalyDetectorRun.created_at.desc(), AnomalyDetectorRun.id.desc())
            .limit(8)
        )
    )

    return AnomalyEvaluationResponse(
        source_namespace=ns,
        snapshot_id=active_run.snapshot_id,
        data_classification=active_run.data_classification,  # type: ignore[arg-type]
        is_demo=(active_run.data_classification != "REAL_DATA"),
        protocol_version=active_run.protocol_version,
        detector_version=active_run.detector_version,
        threshold_selection_rule_vi=threshold_rule_vi,
        leakage_guard_summary_vi=leakage_rule_vi,
        split_summary=split_sum,
        active_run=_run_row_to_summary(active_run),
        method_comparisons=methods,
        scenario_results=scenarios,
        empirical_feedback=emp_summary,
        recent_runs=[_run_row_to_summary(r) for r in recent_rows],
        policy=_policy_to_public(policy),
    )


def trigger_manual_anomaly_scan(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: TriggerAnomalyScanRequest,
) -> AnomalyEvaluationResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError(
            "Chỉ quản lý hoặc quản trị viên phạm vi toàn hệ thống mới được chạy hiệu chuẩn bộ dò toàn chuỗi."
        )

    policy = _get_or_create_policy(session, ns)
    _execute_and_persist_detector_run(
        session,
        settings=settings,
        source_namespace=ns,
        policy=policy,
        trigger_type="MANUAL_RECALIBRATE",
        actor_user_id=current_user.id,
    )
    return get_anomaly_evaluation(
        session,
        settings=settings,
        current_user=current_user,
    )


def update_anomaly_calibration_policy(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: UpdateAnomalyPolicyRequest,
) -> AnomalyEvaluationResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError(
            "Chỉ quản lý hoặc quản trị viên phạm vi toàn hệ thống mới được thay đổi chính sách hiệu chuẩn bất thường."
        )

    policy = _get_or_create_policy(session, ns)
    if payload.sensitivity_mode is not None:
        policy.sensitivity_mode = payload.sensitivity_mode
    if payload.max_validation_false_alert_rate is not None:
        policy.max_validation_false_alert_rate = float(payload.max_validation_false_alert_rate)
    if payload.min_history_days is not None:
        policy.min_history_days = int(payload.min_history_days)
    if payload.max_product_segments is not None:
        policy.max_product_segments = int(payload.max_product_segments)
    if payload.suppress_on_pipeline_outage is not None:
        policy.suppress_on_pipeline_outage = bool(payload.suppress_on_pipeline_outage)
    policy.updated_by_user_id = current_user.id
    policy.updated_at = _utc_now()
    session.flush()

    try:
        _execute_and_persist_detector_run(
            session,
            settings=settings,
            source_namespace=ns,
            policy=policy,
            trigger_type="POLICY_UPDATE",
            actor_user_id=current_user.id,
        )
    except GoldDatasetNotReadyError:
        session.commit()

    return get_anomaly_evaluation(
        session,
        settings=settings,
        current_user=current_user,
    )


def build_dashboard_anomaly_snapshot_summary(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    scope_type: AnomalyScopeType | None = None,
    category: str | None = None,
    product_id: str | None = None,
    location_id: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict[str, Any]:
    """Sanitized point-in-time capture for D13 anomaly_summary widget in dashboard snapshots."""
    overview = get_anomalies_overview(
        session,
        settings=settings,
        current_user=current_user,
        scope_type=scope_type,
        category=category,
        product_id=product_id,
        location_id=location_id,
        start_date=start_date,
        end_date=end_date,
        limit=5,
    )
    return {
        "detector_run_id": overview.detector_run_id,
        "gate_status": overview.pipeline_gate.gate_status,
        "total_events": overview.counts.total_events,
        "high_severity_count": overview.counts.high_severity_count,
        "top_events": [
            {
                "event_id": it.event_id,
                "headline_vi": it.headline_vi,
                "severity": it.severity,
                "direction": it.direction,
                "peak_date": it.peak_date.isoformat(),
                "impact_delta": it.impact_delta,
                "unit_code": it.unit_code,
            }
            for it in overview.items[:4]
        ],
    }
