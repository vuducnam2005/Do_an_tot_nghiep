"""ML Forecast Suite Registry, Fair Comparison, Promote/Rollback, Historical Ledger & Drift Monitoring (MODEL-48)."""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import secrets
from statistics import median
from typing import Any, Literal, cast

import numpy as np
import pandas as pd
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import REPO_ROOT, Settings
from app.core.errors import (
    GoldDatasetNotReadyError,
    MlMonitoringConfigError,
    MlRegistryConflictError,
    MlSuiteRunNotFoundError,
)
from app.data_pipeline.gold_manifest import ResolvedGoldSnapshot, compute_file_sha256
from app.ml.artifacts import DEFAULT_MODELS_DIR, ModelArtifactManager
from app.ml.backtest import build_fresh_candidate_factories
from app.ml.features import FeatureEngineer, select_feature_specs_for_scope_and_horizon
from app.ml.registry_models import (
    MlHistoricalForecast,
    MlMonitoringPolicy,
    MlRegistryEvent,
    MlSuiteRun,
)
from app.ml.registry_schemas import (
    ChecksumStatus,
    DataDriftSummary,
    DriftSeverityLevel,
    DqErrorStratumSummary,
    DqForecastSensitivityReport,
    DqSensitivityScenarioItem,
    ForecastMonitoringResponse,
    HistoricalForecastIssueBatchItem,
    HistoricalForecastLedgerResponse,
    HistoricalForecastPointJoin,
    LegacyRootModelSummary,
    LivePostCutoffPoint,
    MlMonitoringPolicyPublic,
    MlRegistryActionResponse,
    MlRegistryEventItem,
    MlRegistryWorkspaceResponse,
    MlRetrainScheduleItem,
    MlRunComparisonResponse,
    MlRunSummaryMetrics,
    MlSuiteRunItem,
    MonitoringHealthStatus,
    PromoteMlSuiteRunRequest,
    PromotionDecisionStatus,
    RejectMlSuiteRunRequest,
    RollbackMlSuiteRunRequest,
    RunApprovalStatus,
    RunLifecycleStatus,
    RunTriggerType,
    SlotComparisonDetail,
    SourceAlignmentStatus,
    UpdateMlMonitoringPolicyRequest,
    UpsertMlRetrainScheduleRequest,
)
from app.ml.schemas import DataReadinessStatus, ModelType
from app.ml.scoped import (
    SPLIT_CONFIG_BY_HORIZON,
    ExtractedScopedSeries,
    _atomic_write_json,
    compute_demand_diagnostics,
    extract_snapshot_series_catalog,
    make_series_slot_key,
)
from app.ml.scoped_schemas import (
    ForecastHorizon,
    ForecastScopeType,
    ForecastTargetMetric,
    ForecastUnitCode,
)
from app.ml.source import pin_active_snapshot
from app.ml.split import TimeSeriesDataSplitter
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.jobs.models import JobSchedule
from app.modules.quality.service import get_quality_overview
from app.modules.sales.profiles import resolve_sales_source_profile

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def resolve_unit_code(target_metric: ForecastTargetMetric) -> ForecastUnitCode:
    if target_metric == "quantity":
        return "UNITS"
    if target_metric == "order_count":
        return "ORDERS"
    return "VND"


def _gen_public_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(8)}"


def _acquire_registry_lock(session: Session, source_namespace: str) -> None:
    digest = hashlib.sha256(f"ml_registry:{source_namespace}".encode("utf-8")).digest()
    lock_key = int.from_bytes(digest[:8], byteorder="big", signed=True)
    session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": lock_key})


def _resolve_models_dir(settings: Settings, models_dir: Path | None = None) -> Path:
    return (models_dir or settings.forecast_models_dir or DEFAULT_MODELS_DIR).resolve()


def _parse_iso_dt(raw: Any, fallback: datetime | None = None) -> datetime:
    if isinstance(raw, datetime):
        return raw if raw.tzinfo is not None else raw.replace(tzinfo=timezone.utc)
    if isinstance(raw, str) and raw.strip():
        try:
            dt = datetime.fromisoformat(raw.strip())
            return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return fallback or _utc_now()


def _parse_iso_date(raw: Any) -> date | None:
    if isinstance(raw, date) and not isinstance(raw, datetime):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            return date.fromisoformat(raw.strip()[:10])
        except ValueError:
            return None
    return None


def _summarize_manifest_metrics(manifest: dict[str, Any]) -> MlRunSummaryMetrics:
    slots: dict[str, dict[str, Any]] = manifest.get("slots", {}) or {}
    champ_counts: Counter[str] = Counter()
    ml_count = 0
    bl_count = 0
    cv_wapes: list[float] = []
    ho_wapes: list[float] = []

    for smeta in slots.values():
        if smeta.get("status") != "READY":
            continue
        mtype = str(smeta.get("model_type") or "unknown")
        champ_counts[mtype] += 1
        if smeta.get("champion_is_ml"):
            ml_count += 1
        else:
            bl_count += 1
        cv_w = smeta.get("cv_mean_wape")
        if isinstance(cv_w, (int, float)) and math.isfinite(float(cv_w)):
            cv_wapes.append(float(cv_w))
        ho_w = smeta.get("holdout_wape")
        if isinstance(ho_w, (int, float)) and math.isfinite(float(ho_w)):
            ho_wapes.append(float(ho_w))

    def _slot_metric(skey: str, field: str) -> float | None:
        val = (slots.get(skey) or {}).get(field)
        return float(val) if isinstance(val, (int, float)) and math.isfinite(float(val)) else None

    k_h7 = make_series_slot_key("overall", "ALL", "revenue", 7)
    k_h14 = make_series_slot_key("overall", "ALL", "revenue", 14)
    k_h30 = make_series_slot_key("overall", "ALL", "revenue", 30)

    return MlRunSummaryMetrics(
        overall_revenue_h7_cv_wape=_slot_metric(k_h7, "cv_mean_wape"),
        overall_revenue_h7_holdout_wape=_slot_metric(k_h7, "holdout_wape"),
        overall_revenue_h14_cv_wape=_slot_metric(k_h14, "cv_mean_wape"),
        overall_revenue_h30_cv_wape=_slot_metric(k_h30, "cv_mean_wape"),
        overall_revenue_h30_holdout_wape=_slot_metric(k_h30, "holdout_wape"),
        median_slot_cv_wape=round(float(median(cv_wapes)), 6) if cv_wapes else None,
        median_slot_holdout_wape=round(float(median(ho_wapes)), 6) if ho_wapes else None,
        ml_champion_slots=ml_count,
        baseline_champion_slots=bl_count,
        champion_counts=dict(champ_counts),
    )


def _verify_suite_directory_checksums(
    run_dir: Path,
    expected_manifest_sha256: str | None = None,
    *,
    deep_verify_slots: bool = False,
) -> tuple[bool, dict[str, Any] | None, str]:
    manifest_path = run_dir / "suite_manifest.json"
    if not manifest_path.is_file():
        return False, None, ""
    actual_sha = compute_file_sha256(manifest_path)
    if expected_manifest_sha256 and actual_sha != expected_manifest_sha256:
        return False, None, actual_sha
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception:
        return False, None, actual_sha
    if not isinstance(manifest, dict):
        return False, None, actual_sha

    if deep_verify_slots:
        slots = manifest.get("slots", {})
        if not isinstance(slots, dict):
            return False, manifest, actual_sha
        for smeta in slots.values():
            if not isinstance(smeta, dict) or smeta.get("status") != "READY":
                continue
            rel = smeta.get("slot_relpath")
            if not isinstance(rel, str) or not _SAFE_ID_RE.match(rel):
                return False, manifest, actual_sha
            sdir = (run_dir / rel).resolve()
            try:
                sdir.relative_to(run_dir.resolve())
            except ValueError:
                return False, manifest, actual_sha
            for fname, sha_field in (
                ("model.joblib", "model_joblib_sha256"),
                ("forecast.json", "forecast_json_sha256"),
                ("evaluation.json", "evaluation_json_sha256"),
            ):
                fpath = sdir / fname
                exp_digest = smeta.get(sha_field)
                if not fpath.is_file() or not isinstance(exp_digest, str):
                    return False, manifest, actual_sha
                if compute_file_sha256(fpath) != exp_digest:
                    return False, manifest, actual_sha

    return True, manifest, actual_sha


def _ensure_historical_forecasts_for_run(
    session: Session,
    *,
    source_namespace: str,
    suite_run_id: str,
    run_dir: Path,
    manifest: dict[str, Any],
    issued_at: datetime,
) -> int:
    existing_keys = set(
        session.scalars(
            select(MlHistoricalForecast.slot_key).where(
                MlHistoricalForecast.source_namespace == source_namespace,
                MlHistoricalForecast.suite_run_id == suite_run_id,
            )
        )
    )
    slots: dict[str, dict[str, Any]] = manifest.get("slots", {}) or {}
    to_insert: list[MlHistoricalForecast] = []

    for skey, smeta in slots.items():
        if skey in existing_keys or smeta.get("status") != "READY":
            continue
        rel = smeta.get("slot_relpath")
        if not isinstance(rel, str) or not _SAFE_ID_RE.match(rel):
            continue
        fc_path = (run_dir / rel / "forecast.json").resolve()
        try:
            fc_path.relative_to(run_dir.resolve())
        except ValueError:
            continue
        if not fc_path.is_file():
            continue
        try:
            fc = json.loads(fc_path.read_text(encoding="utf-8"))
        except Exception:
            continue

        cutoff_dt = _parse_iso_date(fc.get("cutoff_date"))
        start_dt = _parse_iso_date(fc.get("forecast_start_date"))
        end_dt = _parse_iso_date(fc.get("forecast_end_date"))
        preds = fc.get("predictions") or []
        if not cutoff_dt or not start_dt or not end_dt or not preds or not (cutoff_dt < start_dt <= end_dt):
            continue

        to_insert.append(
            MlHistoricalForecast(
                public_id=_gen_public_id("fiss"),
                source_namespace=source_namespace,
                suite_run_id=suite_run_id,
                slot_key=skey[:160],
                scope_type=str(fc.get("scope_type") or smeta.get("scope_type") or "overall"),
                segment_key=str(fc.get("segment_key") or smeta.get("segment_key") or "ALL")[:140],
                category=fc.get("category"),
                product_id=fc.get("product_id"),
                location_id=fc.get("location_id"),
                target_metric=str(fc.get("target_metric") or smeta.get("target_metric") or "revenue"),
                unit_code=str(fc.get("unit_code") or "VND"),
                currency=str(fc.get("currency") or "VND"),
                horizon=int(fc.get("horizon") or smeta.get("horizon") or 7),
                protocol_version=str(fc.get("protocol_version") or "target-aware-h7-multifold-v2"),
                model_id=str(fc.get("model_id") or smeta.get("model_id") or suite_run_id)[:120],
                model_type=str(fc.get("model_type") or smeta.get("model_type") or "naive"),
                champion_is_ml=bool(fc.get("champion_is_ml")),
                snapshot_id=str(fc.get("snapshot_id") or manifest.get("snapshot_id") or "unknown"),
                data_fingerprint=str(
                    fc.get("data_fingerprint") or manifest.get("data_fingerprint") or "unknown"
                ),
                cutoff_date=cutoff_dt,
                forecast_start_date=start_dt,
                forecast_end_date=end_dt,
                total_predicted_value=float(fc.get("total_predicted_value") or 0.0),
                cv_mean_wape=(
                    float(fc["cv_mean_wape"])
                    if isinstance(fc.get("cv_mean_wape"), (int, float))
                    else None
                ),
                holdout_wape=(
                    float(fc["holdout_wape"])
                    if isinstance(fc.get("holdout_wape"), (int, float))
                    else None
                ),
                nominal_coverage=(
                    float(fc["nominal_coverage"])
                    if isinstance(fc.get("nominal_coverage"), (int, float))
                    else None
                ),
                empirical_coverage=(
                    float(fc["empirical_coverage"])
                    if isinstance(fc.get("empirical_coverage"), (int, float))
                    else None
                ),
                predictions_json=json.dumps(preds, ensure_ascii=False, separators=(",", ":")),
                issued_at=_parse_iso_dt(fc.get("generated_at"), issued_at),
            )
        )

    if to_insert:
        session.add_all(to_insert)
    return len(to_insert)


def get_or_create_monitoring_policy(
    session: Session,
    source_namespace: str,
) -> MlMonitoringPolicy:
    row = session.scalar(
        select(MlMonitoringPolicy).where(MlMonitoringPolicy.source_namespace == source_namespace)
    )
    if row is not None:
        return row
    row = MlMonitoringPolicy(
        public_id=_gen_public_id("mpol"),
        source_namespace=source_namespace,
        min_live_sample_days=7,
        degradation_wape_ratio_threshold=1.35,
        degradation_wape_delta_threshold=0.05,
        bias_alert_pct_threshold=0.20,
        freshness_max_age_days=3,
        require_human_review_on_retrain=True,
    )
    session.add(row)
    session.flush()
    return row


def _policy_to_public(row: MlMonitoringPolicy) -> MlMonitoringPolicyPublic:
    return MlMonitoringPolicyPublic(
        policy_id=row.public_id,
        min_live_sample_days=row.min_live_sample_days,
        degradation_wape_ratio_threshold=row.degradation_wape_ratio_threshold,
        degradation_wape_delta_threshold=row.degradation_wape_delta_threshold,
        bias_alert_pct_threshold=row.bias_alert_pct_threshold,
        freshness_max_age_days=row.freshness_max_age_days,
        require_human_review_on_retrain=row.require_human_review_on_retrain,
        updated_at=row.updated_at,
    )


def sync_disk_runs_into_registry(
    session: Session,
    settings: Settings,
    *,
    models_dir: Path | None = None,
) -> str:
    """Idempotently index immutable scoped suite runs on disk into PostgreSQL without mutating disk files."""
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    _acquire_registry_lock(session, ns)

    resolved_dir = _resolve_models_dir(settings, models_dir)
    scoped_root = resolved_dir / "scoped"
    runs_root = scoped_root / "runs"

    active_disk_run_id: str | None = None
    active_ptr_updated_at: datetime | None = None
    ptr_file = scoped_root / "active_scoped_suite.json"
    if ptr_file.is_file():
        try:
            ptr_payload = json.loads(ptr_file.read_text(encoding="utf-8"))
            rid = ptr_payload.get("active_suite_run_id")
            if isinstance(rid, str) and _SAFE_ID_RE.match(rid):
                active_disk_run_id = rid
            active_ptr_updated_at = _parse_iso_dt(ptr_payload.get("updated_at"))
        except Exception:
            active_disk_run_id = None

    existing_rows = {
        r.suite_run_id: r
        for r in session.scalars(
            select(MlSuiteRun).where(
                MlSuiteRun.source_namespace == ns,
                MlSuiteRun.run_kind == "SCOPED_SUITE",
            )
        )
    }

    if runs_root.is_dir():
        disk_dirs = sorted(
            [
                d
                for d in runs_root.iterdir()
                if d.is_dir() and not d.name.startswith(".") and _SAFE_ID_RE.match(d.name)
            ],
            key=lambda p: p.name,
        )
        for dpath in disk_dirs:
            run_id = dpath.name
            ok, manifest, manifest_sha = _verify_suite_directory_checksums(dpath)
            if not ok or manifest is None:
                continue

            trained_dt = _parse_iso_dt(manifest.get("trained_at"))
            if run_id not in existing_rows:
                is_active_now = run_id == active_disk_run_id
                if is_active_now:
                    l_status: RunLifecycleStatus = "ACTIVE_CHAMPION"
                    a_status: RunApprovalStatus = "AUTO_INITIAL"
                elif active_disk_run_id is not None and run_id < active_disk_run_id:
                    l_status = "SUPERSEDED"
                    a_status = "AUTO_INITIAL"
                else:
                    l_status = "CANDIDATE"
                    a_status = "PENDING_REVIEW"

                summary_metrics = _summarize_manifest_metrics(manifest)
                rel_manifest = str((dpath / "suite_manifest.json").relative_to(resolved_dir)).replace(
                    "\\", "/"
                )

                # Ensure no duplicate ACTIVE_CHAMPION before inserting
                if l_status == "ACTIVE_CHAMPION":
                    for prev_row in existing_rows.values():
                        if prev_row.lifecycle_status == "ACTIVE_CHAMPION":
                            prev_row.lifecycle_status = "SUPERSEDED"
                            prev_row.deactivated_at = active_ptr_updated_at or _utc_now()
                    session.flush()

                new_row = MlSuiteRun(
                    public_id=_gen_public_id("mrun"),
                    source_namespace=ns,
                    suite_run_id=run_id,
                    run_kind="SCOPED_SUITE",
                    lifecycle_status=l_status,
                    approval_status=a_status,
                    trigger_type="DISK_SYNC",
                    snapshot_id=str(manifest.get("snapshot_id") or "unknown"),
                    gold_run_id=(
                        str(manifest["gold_run_id"])
                        if manifest.get("gold_run_id") is not None
                        else None
                    ),
                    data_fingerprint=str(manifest.get("data_fingerprint") or "unknown"),
                    daily_parquet_sha256=manifest.get("daily_parquet_sha256"),
                    silver_parquet_sha256=manifest.get("silver_parquet_sha256"),
                    data_classification=str(
                        manifest.get("data_classification") or settings.sales_default_classification
                    ),
                    currency=str(manifest.get("currency") or "VND"),
                    store_period_start=_parse_iso_date(manifest.get("store_period_start")),
                    store_period_end=_parse_iso_date(manifest.get("store_period_end")),
                    store_observed_days=int(manifest.get("store_observed_days") or 0),
                    manifest_relpath=rel_manifest[:255],
                    manifest_sha256=manifest_sha,
                    ready_slots_count=int(manifest.get("trained_slots_count") or 0),
                    insufficient_slots_count=int(manifest.get("insufficient_slots_count") or 0),
                    summary_metrics_json=summary_metrics.model_dump_json(),
                    trained_at=trained_dt,
                    activated_at=(active_ptr_updated_at or trained_dt) if is_active_now else None,
                )
                session.add(new_row)
                session.flush()
                existing_rows[run_id] = new_row

                _ensure_historical_forecasts_for_run(
                    session,
                    source_namespace=ns,
                    suite_run_id=run_id,
                    run_dir=dpath,
                    manifest=manifest,
                    issued_at=trained_dt,
                )
                session.add(
                    MlRegistryEvent(
                        public_id=_gen_public_id("mevt"),
                        source_namespace=ns,
                        event_type="RUN_REGISTERED" if is_active_now else "CANDIDATE_STAGED",
                        suite_run_id=run_id,
                        new_active_run_id=run_id if is_active_now else None,
                        snapshot_id=new_row.snapshot_id,
                        data_fingerprint=new_row.data_fingerprint,
                        manifest_sha256=manifest_sha,
                        reason="Đồng bộ tự động phiên dự báo bất biến đã kiểm tra mã băm.",
                    )
                )

    # Reconcile DB ACTIVE_CHAMPION if disk pointer moved via direct CLI/training
    if active_disk_run_id and active_disk_run_id in existing_rows:
        target_active = existing_rows[active_disk_run_id]
        if target_active.lifecycle_status != "ACTIVE_CHAMPION":
            for r in existing_rows.values():
                if r.lifecycle_status == "ACTIVE_CHAMPION" and r.suite_run_id != active_disk_run_id:
                    r.lifecycle_status = "SUPERSEDED"
                    r.deactivated_at = _utc_now()
            session.flush()
            target_active.lifecycle_status = "ACTIVE_CHAMPION"
            if target_active.approval_status == "PENDING_REVIEW":
                target_active.approval_status = "APPROVED"
            target_active.activated_at = active_ptr_updated_at or _utc_now()
            target_active.deactivated_at = None

    get_or_create_monitoring_policy(session, ns)
    session.flush()
    return ns


def register_completed_suite_run(
    session: Session,
    settings: Settings,
    *,
    suite_run_id: str,
    activated: bool,
    trigger_type: RunTriggerType,
    platform_job_id: int | None = None,
    actor_user_id: int | None = None,
    models_dir: Path | None = None,
) -> MlSuiteRun:
    """Explicitly register a newly completed suite run from worker/API into the PostgreSQL registry."""
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    _acquire_registry_lock(session, ns)
    sync_disk_runs_into_registry(session, settings, models_dir=models_dir)

    resolved_dir = _resolve_models_dir(settings, models_dir)
    run_dir = resolved_dir / "scoped" / "runs" / suite_run_id
    ok, manifest, manifest_sha = _verify_suite_directory_checksums(run_dir)
    if not ok or manifest is None:
        raise MlRegistryConflictError(
            "Không thể xác thực toàn vẹn tệp mô tả của phiên dự báo vừa tạo.",
            error_code="ARTIFACT_CHECKSUM_MISMATCH",
        )

    row = session.scalar(
        select(MlSuiteRun).where(
            MlSuiteRun.source_namespace == ns,
            MlSuiteRun.suite_run_id == suite_run_id,
        )
    )
    now = _utc_now()
    prev_active_id: str | None = None
    if activated:
        prev_actives = list(
            session.scalars(
                select(MlSuiteRun).where(
                    MlSuiteRun.source_namespace == ns,
                    MlSuiteRun.run_kind == "SCOPED_SUITE",
                    MlSuiteRun.lifecycle_status == "ACTIVE_CHAMPION",
                    MlSuiteRun.suite_run_id != suite_run_id,
                )
            )
        )
        for p in prev_actives:
            prev_active_id = p.suite_run_id
            p.lifecycle_status = "SUPERSEDED"
            p.deactivated_at = now
        session.flush()

    if row is not None:
        row.trigger_type = trigger_type
        row.platform_job_id = platform_job_id
        if actor_user_id is not None and row.created_by_user_id is None:
            row.created_by_user_id = actor_user_id
        if activated:
            row.lifecycle_status = "ACTIVE_CHAMPION"
            row.approval_status = "APPROVED"
            row.activated_at = row.activated_at or now
            row.deactivated_at = None
        else:
            row.lifecycle_status = "CANDIDATE"
            row.approval_status = "PENDING_REVIEW"
        row.updated_at = now
    else:
        summary_metrics = _summarize_manifest_metrics(manifest)
        trained_dt = _parse_iso_dt(manifest.get("trained_at"), now)
        row = MlSuiteRun(
            public_id=_gen_public_id("mrun"),
            source_namespace=ns,
            suite_run_id=suite_run_id,
            run_kind="SCOPED_SUITE",
            lifecycle_status="ACTIVE_CHAMPION" if activated else "CANDIDATE",
            approval_status="APPROVED" if activated else "PENDING_REVIEW",
            trigger_type=trigger_type,
            platform_job_id=platform_job_id,
            snapshot_id=str(manifest.get("snapshot_id") or "unknown"),
            gold_run_id=(
                str(manifest["gold_run_id"]) if manifest.get("gold_run_id") is not None else None
            ),
            data_fingerprint=str(manifest.get("data_fingerprint") or "unknown"),
            daily_parquet_sha256=manifest.get("daily_parquet_sha256"),
            silver_parquet_sha256=manifest.get("silver_parquet_sha256"),
            data_classification=str(
                manifest.get("data_classification") or settings.sales_default_classification
            ),
            currency=str(manifest.get("currency") or "VND"),
            store_period_start=_parse_iso_date(manifest.get("store_period_start")),
            store_period_end=_parse_iso_date(manifest.get("store_period_end")),
            store_observed_days=int(manifest.get("store_observed_days") or 0),
            manifest_relpath=f"scoped/runs/{suite_run_id}/suite_manifest.json",
            manifest_sha256=manifest_sha,
            ready_slots_count=int(manifest.get("trained_slots_count") or 0),
            insufficient_slots_count=int(manifest.get("insufficient_slots_count") or 0),
            summary_metrics_json=summary_metrics.model_dump_json(),
            created_by_user_id=actor_user_id,
            reviewed_by_user_id=actor_user_id if activated else None,
            trained_at=trained_dt,
            reviewed_at=now if activated else None,
            activated_at=now if activated else None,
        )
        session.add(row)
        session.flush()

    _ensure_historical_forecasts_for_run(
        session,
        source_namespace=ns,
        suite_run_id=suite_run_id,
        run_dir=run_dir,
        manifest=manifest,
        issued_at=row.trained_at,
    )
    session.add(
        MlRegistryEvent(
            public_id=_gen_public_id("mevt"),
            source_namespace=ns,
            event_type="RUN_REGISTERED" if activated else "CANDIDATE_STAGED",
            suite_run_id=suite_run_id,
            previous_active_run_id=prev_active_id,
            new_active_run_id=suite_run_id if activated else None,
            snapshot_id=row.snapshot_id,
            data_fingerprint=row.data_fingerprint,
            manifest_sha256=manifest_sha,
            reason=(
                "Tạo và kích hoạt phiên dự báo theo yêu cầu quản trị."
                if activated
                else "Tạo phiên dự báo ứng viên chờ xét duyệt thủ công (không tự động kích hoạt)."
            ),
            actor_user_id=actor_user_id,
        )
    )
    session.flush()
    return row


def _load_legacy_root_model_summary(models_dir: Path) -> LegacyRootModelSummary | None:
    ptr = models_dir / "active_model.json"
    if not ptr.is_file():
        return None
    try:
        mgr = ModelArtifactManager(models_dir)
        _, meta = mgr.get_active_model() or (None, None)
        if meta is None:
            return None
        resolved_dir = mgr.resolve_active_directory()
        fc_path = resolved_dir / "latest_forecast.json"
        ho_wape: float | None = None
        if fc_path.is_file():
            fc_data = json.loads(fc_path.read_text(encoding="utf-8"))
            ms = fc_data.get("metrics_summary") or {}
            if isinstance(ms.get("wape"), (int, float)):
                ho_wape = float(ms["wape"])
        snap_id = (meta.source_identity or {}).get("snapshot_id") if meta.source_identity else None
        val_metrics_obj = getattr(meta, "validation_metrics", None)
        val_mae = getattr(val_metrics_obj, "mae", None) if val_metrics_obj is not None else None
        metrics_obj = getattr(meta, "metrics", None)
        if val_mae is None and metrics_obj is not None:
            if isinstance(metrics_obj, dict):
                raw_m = metrics_obj.get("validation_mae") or metrics_obj.get("mae")
                if isinstance(raw_m, (int, float)):
                    val_mae = float(raw_m)
            elif isinstance(getattr(metrics_obj, "mae", None), (int, float)):
                val_mae = float(metrics_obj.mae)
        return LegacyRootModelSummary(
            model_id=meta.model_id,
            model_type=meta.model_type.value,
            protocol_version=meta.protocol_version,
            trained_at=meta.trained_at,
            snapshot_id=str(snap_id) if snap_id else None,
            dataset_checksum=meta.dataset_checksum,
            artifact_checksum=meta.artifact_checksum,
            checksum_verified=True,
            validation_mae=val_mae,
            holdout_wape=ho_wape,
        )
    except Exception:
        return None


def _row_to_suite_item(
    row: MlSuiteRun,
    *,
    models_dir: Path,
    active_fingerprint: str | None,
    usernames_by_id: dict[int, str],
) -> MlSuiteRunItem:
    run_dir = models_dir / "scoped" / "runs" / row.suite_run_id
    ok, _, _ = _verify_suite_directory_checksums(run_dir, row.manifest_sha256)
    chk_status: ChecksumStatus = "VERIFIED" if ok else "MISMATCH_OR_MISSING"

    if active_fingerprint is None:
        src_align: SourceAlignmentStatus = "SNAPSHOT_UNAVAILABLE"
    elif row.data_fingerprint == active_fingerprint:
        src_align = "ALIGNED"
    else:
        src_align = "SOURCE_MISMATCH"

    try:
        metrics_obj = MlRunSummaryMetrics.model_validate_json(row.summary_metrics_json)
    except Exception:
        metrics_obj = MlRunSummaryMetrics()

    return MlSuiteRunItem(
        registry_id=row.public_id,
        suite_run_id=row.suite_run_id,
        run_kind=cast(Literal["SCOPED_SUITE", "LEGACY_OVERALL"], row.run_kind),
        lifecycle_status=cast(RunLifecycleStatus, row.lifecycle_status),
        approval_status=cast(RunApprovalStatus, row.approval_status),
        trigger_type=cast(RunTriggerType, row.trigger_type),
        snapshot_id=row.snapshot_id,
        gold_run_id=row.gold_run_id,
        data_fingerprint=row.data_fingerprint,
        daily_parquet_sha256=row.daily_parquet_sha256,
        silver_parquet_sha256=row.silver_parquet_sha256,
        data_classification=row.data_classification,
        is_demo=row.data_classification != "REAL_DATA",
        currency=row.currency,
        store_period_start=row.store_period_start,
        store_period_end=row.store_period_end,
        store_observed_days=row.store_observed_days,
        manifest_sha256=row.manifest_sha256,
        checksum_status=chk_status,
        source_alignment=src_align,
        ready_slots_count=row.ready_slots_count,
        insufficient_slots_count=row.insufficient_slots_count,
        summary_metrics=metrics_obj,
        created_by_username=(
            usernames_by_id.get(row.created_by_user_id) if row.created_by_user_id else None
        ),
        reviewed_by_username=(
            usernames_by_id.get(row.reviewed_by_user_id) if row.reviewed_by_user_id else None
        ),
        review_note=row.review_note,
        trained_at=row.trained_at,
        reviewed_at=row.reviewed_at,
        activated_at=row.activated_at,
        deactivated_at=row.deactivated_at,
    )


def _load_usernames(session: Session, user_ids: set[int]) -> dict[int, str]:
    clean_ids = [uid for uid in user_ids if uid is not None]
    if not clean_ids:
        return {}
    rows = session.execute(
        select(AuthUser.id, AuthUser.username).where(AuthUser.id.in_(clean_ids))
    ).all()
    return {int(r[0]): str(r[1]) for r in rows}


def get_ml_registry_workspace(
    session: Session,
    settings: Settings,
    *,
    models_dir: Path | None = None,
) -> MlRegistryWorkspaceResponse:
    ns = sync_disk_runs_into_registry(session, settings, models_dir=models_dir)
    resolved_dir = _resolve_models_dir(settings, models_dir)

    active_snap_id: str | None = None
    active_fp: str | None = None
    data_cls = settings.sales_default_classification
    try:
        snap = pin_active_snapshot(settings)
        active_snap_id = snap.manifest.snapshot_id or snap.manifest.gold_run_id
        active_fp = snap.manifest.data_fingerprint
        data_cls = snap.manifest.data_classification
    except (GoldDatasetNotReadyError, ValueError):
        pass

    run_rows = list(
        session.scalars(
            select(MlSuiteRun)
            .where(MlSuiteRun.source_namespace == ns)
            .order_by(MlSuiteRun.trained_at.desc(), MlSuiteRun.id.desc())
        )
    )
    event_rows = list(
        session.scalars(
            select(MlRegistryEvent)
            .where(MlRegistryEvent.source_namespace == ns)
            .order_by(MlRegistryEvent.created_at.desc(), MlRegistryEvent.id.desc())
            .limit(40)
        )
    )
    sched_rows = list(
        session.scalars(
            select(JobSchedule)
            .where(
                JobSchedule.source_namespace == ns,
                JobSchedule.job_type == "ML_FORECAST_RETRAIN",
            )
            .order_by(JobSchedule.updated_at.desc(), JobSchedule.id.desc())
        )
    )
    policy_row = get_or_create_monitoring_policy(session, ns)

    uids: set[int] = set()
    for r in run_rows:
        if r.created_by_user_id:
            uids.add(r.created_by_user_id)
        if r.reviewed_by_user_id:
            uids.add(r.reviewed_by_user_id)
    for ev in event_rows:
        if ev.actor_user_id:
            uids.add(ev.actor_user_id)
    usernames = _load_usernames(session, uids)

    items = [
        _row_to_suite_item(
            r,
            models_dir=resolved_dir,
            active_fingerprint=active_fp,
            usernames_by_id=usernames,
        )
        for r in run_rows
    ]
    active_item = next((i for i in items if i.lifecycle_status == "ACTIVE_CHAMPION"), None)
    pending_count = sum(
        1 for i in items if i.lifecycle_status == "CANDIDATE" and i.approval_status == "PENDING_REVIEW"
    )

    rollback_target_id: str | None = None
    rb_file = resolved_dir / "scoped" / "rollback_scoped_suite.json"
    if rb_file.is_file():
        try:
            rb_data = json.loads(rb_file.read_text(encoding="utf-8"))
            cand_rb = rb_data.get("rollback_suite_run_id")
            if isinstance(cand_rb, str) and any(
                i.suite_run_id == cand_rb and i.suite_run_id != (active_item.suite_run_id if active_item else "")
                for i in items
            ):
                rollback_target_id = cand_rb
        except Exception:
            rollback_target_id = None
    if rollback_target_id is None:
        fallback_sup = next(
            (
                i.suite_run_id
                for i in items
                if i.lifecycle_status in ("SUPERSEDED", "ROLLED_BACK")
                and i.source_alignment == "ALIGNED"
                and i.checksum_status == "VERIFIED"
            ),
            None,
        )
        rollback_target_id = fallback_sup

    sched_items: list[MlRetrainScheduleItem] = []
    for s in sched_rows:
        try:
            p = json.loads(s.params_json or "{}")
        except Exception:
            p = {}
        raw_sc = p.get("scopes") if isinstance(p.get("scopes"), list) else ["overall", "category", "product", "location"]
        raw_hz = p.get("horizons") if isinstance(p.get("horizons"), list) else [7, 14, 30]
        raw_tg = p.get("targets") if isinstance(p.get("targets"), list) else ["revenue", "quantity", "order_count"]
        sched_items.append(
            MlRetrainScheduleItem(
                schedule_id=s.public_id,
                name=s.name,
                description=s.description,
                interval_minutes=s.interval_minutes,
                is_enabled=s.is_enabled,
                require_review=True,
                scopes=[x for x in raw_sc if x in ("overall", "category", "product", "location")],  # type: ignore[misc]
                horizons=[int(x) for x in raw_hz if int(x) in (7, 14, 30)],  # type: ignore[misc]
                targets=[x for x in raw_tg if x in ("revenue", "quantity", "order_count")],  # type: ignore[misc]
                next_run_at=s.next_run_at,
                last_run_at=s.last_run_at,
                last_status=s.last_status,
                updated_at=s.updated_at,
            )
        )

    ev_items = [
        MlRegistryEventItem(
            event_id=e.public_id,
            event_type=e.event_type,
            suite_run_id=e.suite_run_id,
            previous_active_run_id=e.previous_active_run_id,
            new_active_run_id=e.new_active_run_id,
            snapshot_id=e.snapshot_id,
            data_fingerprint=e.data_fingerprint,
            manifest_sha256=e.manifest_sha256,
            reason=e.reason,
            actor_username=usernames.get(e.actor_user_id) if e.actor_user_id else None,
            created_at=e.created_at,
        )
        for e in event_rows
    ]

    session.commit()
    return MlRegistryWorkspaceResponse(
        source_namespace=ns,
        active_snapshot_id=active_snap_id,
        active_data_fingerprint=active_fp,
        data_classification=data_cls,
        is_demo=data_cls != "REAL_DATA",
        active_suite_run=active_item,
        rollback_target_run_id=rollback_target_id,
        pending_candidate_count=pending_count,
        legacy_root_model=_load_legacy_root_model_summary(resolved_dir),
        runs=items,
        governance_events=ev_items,
        retrain_schedules=sched_items,
        monitoring_policy=_policy_to_public(policy_row),
    )


def _format_segment_label_vi(scope_type: str, smeta: dict[str, Any]) -> str:
    if scope_type == "overall":
        return "Toàn hệ thống"
    if scope_type == "category":
        return f"Danh mục: {smeta.get('category') or smeta.get('segment_key')}"
    if scope_type == "product":
        return f"Mặt hàng: {smeta.get('product_id') or smeta.get('segment_key')}"
    return f"Chi nhánh: {smeta.get('location_id') or smeta.get('segment_key')}"


def compare_suite_runs(
    session: Session,
    settings: Settings,
    *,
    candidate_run_id: str,
    base_run_id: str | None = None,
    scope_type: ForecastScopeType = "overall",
    category: str | None = None,
    product_id: str | None = None,
    location_id: str | None = None,
    target_metric: ForecastTargetMetric = "revenue",
    horizon: ForecastHorizon = 7,
    models_dir: Path | None = None,
) -> MlRunComparisonResponse:
    """Compare candidate suite against base suite using fair Validation CV protocol (never Holdout peeking)."""
    ns = sync_disk_runs_into_registry(session, settings, models_dir=models_dir)
    resolved_dir = _resolve_models_dir(settings, models_dir)

    active_fp: str | None = None
    try:
        active_fp = pin_active_snapshot(settings).manifest.data_fingerprint
    except Exception:
        active_fp = None

    cand_row = session.scalar(
        select(MlSuiteRun).where(
            MlSuiteRun.source_namespace == ns,
            MlSuiteRun.suite_run_id == candidate_run_id,
        )
    )
    if cand_row is None:
        raise MlSuiteRunNotFoundError()

    if base_run_id:
        base_row = session.scalar(
            select(MlSuiteRun).where(
                MlSuiteRun.source_namespace == ns,
                MlSuiteRun.suite_run_id == base_run_id,
            )
        )
    else:
        base_row = session.scalar(
            select(MlSuiteRun).where(
                MlSuiteRun.source_namespace == ns,
                MlSuiteRun.lifecycle_status == "ACTIVE_CHAMPION",
            )
        )
        if base_row is None:
            base_row = cand_row
    if base_row is None:
        raise MlSuiteRunNotFoundError("Không tìm thấy phiên dự báo cơ sở để đối chiếu.")

    uids = {
        u
        for u in (
            cand_row.created_by_user_id,
            cand_row.reviewed_by_user_id,
            base_row.created_by_user_id,
            base_row.reviewed_by_user_id,
        )
        if u
    }
    usernames = _load_usernames(session, uids)
    base_item = _row_to_suite_item(
        base_row, models_dir=resolved_dir, active_fingerprint=active_fp, usernames_by_id=usernames
    )
    cand_item = _row_to_suite_item(
        cand_row, models_dir=resolved_dir, active_fingerprint=active_fp, usernames_by_id=usernames
    )

    base_dir = resolved_dir / "scoped" / "runs" / base_row.suite_run_id
    cand_dir = resolved_dir / "scoped" / "runs" / cand_row.suite_run_id
    base_ok, base_manifest, _ = _verify_suite_directory_checksums(base_dir, base_row.manifest_sha256)
    cand_ok, cand_manifest, _ = _verify_suite_directory_checksums(cand_dir, cand_row.manifest_sha256)

    if not cand_ok or cand_manifest is None or not base_ok or base_manifest is None:
        session.commit()
        return MlRunComparisonResponse(
            base_run=base_item,
            candidate_run=cand_item,
            comparison_basis="INCOMPATIBLE_PROTOCOL",
            selection_criterion_note_vi="Xét duyệt dựa trên sai số kiểm chứng lùi đa cửa sổ (không chọn theo tập kiểm tra cuối kỳ).",
            promotion_decision="BLOCKED_CHECKSUM_INVALID",
            promotion_reason_vi="Một trong hai phiên dự báo không vượt qua kiểm tra mã băm toàn vẹn.",
            comparable_ready_slots=0,
            candidate_cv_better_or_equal_slots=0,
            candidate_cv_worse_slots=0,
            focused_slot=None,
            sample_slot_comparisons=[],
        )

    same_snap = base_row.data_fingerprint == cand_row.data_fingerprint
    base_slots: dict[str, dict[str, Any]] = base_manifest.get("slots", {}) or {}
    cand_slots: dict[str, dict[str, Any]] = cand_manifest.get("slots", {}) or {}

    if scope_type == "overall":
        focus_seg = "ALL"
    elif scope_type == "category":
        focus_seg = (category or "").strip()
    elif scope_type == "product":
        focus_seg = (product_id or "").strip()
    else:
        focus_seg = (location_id or "").strip()
    focus_key = make_series_slot_key(scope_type, focus_seg, target_metric, horizon) if focus_seg else ""

    def _build_slot_cmp(skey: str, b_meta: dict[str, Any], c_meta: dict[str, Any]) -> SlotComparisonDetail:
        sc_t = cast(ForecastScopeType, c_meta.get("scope_type") or b_meta.get("scope_type") or "overall")
        tm_t = cast(ForecastTargetMetric, c_meta.get("target_metric") or b_meta.get("target_metric") or "revenue")
        hz_t = cast(ForecastHorizon, int(c_meta.get("horizon") or b_meta.get("horizon") or 7))

        b_proto = f"target-aware-h{hz_t}-multifold-v2"
        c_proto = f"target-aware-h{hz_t}-multifold-v2"
        same_win = same_snap

        # Load exact evaluation window from slot forecast/evaluation if present
        b_rel = b_meta.get("slot_relpath")
        c_rel = c_meta.get("slot_relpath")
        b_cov: float | None = None
        c_cov: float | None = None
        if isinstance(b_rel, str) and isinstance(c_rel, str):
            try:
                bfc = json.loads((base_dir / b_rel / "forecast.json").read_text(encoding="utf-8"))
                cfc = json.loads((cand_dir / c_rel / "forecast.json").read_text(encoding="utf-8"))
                b_proto = str(bfc.get("protocol_version") or b_proto)
                c_proto = str(cfc.get("protocol_version") or c_proto)
                same_win = bfc.get("cutoff_date") == cfc.get("cutoff_date")
                if isinstance(bfc.get("empirical_coverage"), (int, float)):
                    b_cov = float(bfc["empirical_coverage"])
                if isinstance(cfc.get("empirical_coverage"), (int, float)):
                    c_cov = float(cfc["empirical_coverage"])
            except Exception:
                pass

        proto_ok = (b_proto == c_proto) and (
            b_meta.get("target_metric") == c_meta.get("target_metric")
            and b_meta.get("horizon") == c_meta.get("horizon")
        )
        b_cv = float(b_meta["cv_mean_wape"]) if isinstance(b_meta.get("cv_mean_wape"), (int, float)) else None
        c_cv = float(c_meta["cv_mean_wape"]) if isinstance(c_meta.get("cv_mean_wape"), (int, float)) else None
        cv_delta = round(c_cv - b_cv, 6) if (b_cv is not None and c_cv is not None) else None
        cv_ok = (c_cv <= b_cv + 1e-6) if (b_cv is not None and c_cv is not None) else None

        b_ho = float(b_meta["holdout_wape"]) if isinstance(b_meta.get("holdout_wape"), (int, float)) else None
        c_ho = float(c_meta["holdout_wape"]) if isinstance(c_meta.get("holdout_wape"), (int, float)) else None
        ho_delta = round(c_ho - b_ho, 6) if (b_ho is not None and c_ho is not None) else None

        return SlotComparisonDetail(
            scope_type=sc_t,
            segment_key=str(c_meta.get("segment_key") or b_meta.get("segment_key") or "ALL"),
            segment_label_vi=_format_segment_label_vi(sc_t, c_meta),
            target_metric=tm_t,
            unit_code=resolve_unit_code(tm_t),
            horizon=hz_t,
            protocol_compatible=proto_ok,
            same_snapshot=same_snap,
            same_eval_window=same_win,
            base_protocol_version=b_proto,
            candidate_protocol_version=c_proto,
            base_model_type=b_meta.get("model_type"),
            candidate_model_type=c_meta.get("model_type"),
            base_cv_mean_wape=b_cv,
            candidate_cv_mean_wape=c_cv,
            cv_wape_delta=cv_delta,
            cv_improved_or_equal=cv_ok,
            base_holdout_wape=b_ho,
            candidate_holdout_wape=c_ho,
            holdout_wape_delta=ho_delta,
            base_empirical_coverage=b_cov,
            candidate_empirical_coverage=c_cov,
        )

    common_ready_keys = [
        k
        for k, cm in cand_slots.items()
        if cm.get("status") == "READY" and (base_slots.get(k) or {}).get("status") == "READY"
    ]
    better_or_eq = 0
    worse = 0
    incompatible_any = False
    sample_list: list[SlotComparisonDetail] = []
    focused_detail: SlotComparisonDetail | None = None

    # Prioritize overall + category + focused_key in sample display while counting across ALL common slots
    priority_keys = [
        k
        for k in common_ready_keys
        if k == focus_key or k.startswith("overall__") or k.startswith("category__")
    ]
    other_keys = [k for k in common_ready_keys if k not in set(priority_keys)]
    ordered_keys = priority_keys + other_keys

    for idx, skey in enumerate(ordered_keys):
        b_m = base_slots[skey]
        c_m = cand_slots[skey]
        b_cv = b_m.get("cv_mean_wape")
        c_cv = c_m.get("cv_mean_wape")
        if b_m.get("target_metric") != c_m.get("target_metric") or b_m.get("horizon") != c_m.get("horizon"):
            incompatible_any = True
        if isinstance(b_cv, (int, float)) and isinstance(c_cv, (int, float)):
            if float(c_cv) <= float(b_cv) + 1e-6:
                better_or_eq += 1
            else:
                worse += 1

        if skey == focus_key or idx < 18:
            detail = _build_slot_cmp(skey, b_m, c_m)
            if skey == focus_key:
                focused_detail = detail
            if len(sample_list) < 18:
                sample_list.append(detail)

    if cand_row.lifecycle_status == "ACTIVE_CHAMPION":
        decision: PromotionDecisionStatus = "ALREADY_ACTIVE"
        reason_vi = "Phiên dự báo này đang là bản chính thức phục vụ toàn hệ thống."
    elif active_fp is not None and cand_row.data_fingerprint != active_fp:
        decision = "BLOCKED_SOURCE_MISMATCH"
        reason_vi = "Phiên ứng viên được huấn luyện trên phiên chụp dữ liệu cũ, không khớp nguồn hiện hành nên bị chặn kích hoạt."
    elif incompatible_any:
        decision = "BLOCKED_INCOMPATIBLE_PROTOCOL"
        reason_vi = "Phát hiện tổ hợp dự báo không cùng giao thức đánh giá hoặc đơn vị chỉ tiêu."
    elif worse > better_or_eq and (better_or_eq + worse) > 0:
        decision = "NOT_RECOMMENDED_CV_REGRESSION"
        reason_vi = (
            f"Trên tiêu chuẩn kiểm chứng lùi đa cửa sổ công bằng, ứng viên có {worse}/{better_or_eq + worse} chuỗi sai lệch cao hơn bản gốc "
            "(hệ thống không cho phép tự động kích hoạt dựa vào kết quả kiểm tra cuối kỳ)."
        )
    else:
        decision = "ELIGIBLE_FOR_HUMAN_PROMOTION"
        reason_vi = (
            "Đạt kiểm tra mã băm, khớp nguồn dữ liệu hiện hành và giữ vững/cải thiện sai số kiểm chứng lùi đa cửa sổ; "
            "đủ điều kiện để quản trị viên phê duyệt kích hoạt."
        )

    basis: Literal[
        "SAME_SNAPSHOT_FAIR_PROTOCOL",
        "CROSS_SNAPSHOT_SHIFTED_WINDOW",
        "INCOMPATIBLE_PROTOCOL",
    ] = (
        "INCOMPATIBLE_PROTOCOL"
        if incompatible_any
        else ("SAME_SNAPSHOT_FAIR_PROTOCOL" if same_snap else "CROSS_SNAPSHOT_SHIFTED_WINDOW")
    )

    session.commit()
    return MlRunComparisonResponse(
        base_run=base_item,
        candidate_run=cand_item,
        comparison_basis=basis,
        selection_criterion_note_vi=(
            "Tiêu chuẩn xét duyệt công bằng chỉ dựa trên sai số kiểm chứng lùi đa cửa sổ thời gian; "
            "tuyệt đối không tự động kích hoạt sau khi nhìn sai số trên tập kiểm tra độc lập cuối kỳ."
        ),
        promotion_decision=decision,
        promotion_reason_vi=reason_vi,
        comparable_ready_slots=len(common_ready_keys),
        candidate_cv_better_or_equal_slots=better_or_eq,
        candidate_cv_worse_slots=worse,
        focused_slot=focused_detail,
        sample_slot_comparisons=sample_list,
    )


def promote_suite_run(
    session: Session,
    settings: Settings,
    *,
    current_user: AuthUserPublic,
    suite_run_id: str,
    payload: PromoteMlSuiteRunRequest,
    models_dir: Path | None = None,
) -> MlRegistryActionResponse:
    """Atomically promote a validated candidate/historical suite run with checksum, source & CV guards."""
    ns = sync_disk_runs_into_registry(session, settings, models_dir=models_dir)
    resolved_dir = _resolve_models_dir(settings, models_dir)
    scoped_root = resolved_dir / "scoped"

    row = session.scalar(
        select(MlSuiteRun)
        .where(MlSuiteRun.source_namespace == ns, MlSuiteRun.suite_run_id == suite_run_id)
        .with_for_update()
    )
    if row is None:
        raise MlSuiteRunNotFoundError()
    if row.lifecycle_status == "REJECTED":
        raise MlRegistryConflictError(
            "Phiên ứng viên đã bị từ chối xét duyệt nên không thể kích hoạt làm bản chính thức.",
            error_code="ML_REGISTRY_CONFLICT",
        )
    if row.lifecycle_status == "ACTIVE_CHAMPION":
        raise MlRegistryConflictError(
            "Phiên dự báo này đang là bản chính thức hoạt động.",
            error_code="ML_REGISTRY_CONFLICT",
        )

    try:
        active_snap = pin_active_snapshot(settings)
    except (GoldDatasetNotReadyError, ValueError) as exc:
        raise MlRegistryConflictError(
            "Nguồn dữ liệu phân tích hiện chưa sẵn sàng để đối chiếu kích hoạt.",
            error_code="SOURCE_MISMATCH",
        ) from exc

    if row.data_fingerprint != active_snap.manifest.data_fingerprint:
        raise MlRegistryConflictError(
            "Phiên dự báo không khớp với phiên chụp dữ liệu đang hoạt động; cần huấn luyện bản mới trên nguồn hiện hành.",
            error_code="SOURCE_MISMATCH",
        )

    run_dir = scoped_root / "runs" / row.suite_run_id
    ok, cand_manifest, actual_sha = _verify_suite_directory_checksums(
        run_dir, row.manifest_sha256, deep_verify_slots=True
    )
    if not ok or cand_manifest is None:
        raise MlRegistryConflictError(
            "Kiểm tra mã băm toàn vẹn thất bại đối với phiên dự báo yêu cầu kích hoạt.",
            error_code="ARTIFACT_CHECKSUM_MISMATCH",
        )

    current_active = session.scalar(
        select(MlSuiteRun)
        .where(
            MlSuiteRun.source_namespace == ns,
            MlSuiteRun.run_kind == "SCOPED_SUITE",
            MlSuiteRun.lifecycle_status == "ACTIVE_CHAMPION",
        )
        .with_for_update()
    )

    # Fair CV regression check against current active champion on the same snapshot
    if current_active is not None and current_active.data_fingerprint == row.data_fingerprint:
        cur_dir = scoped_root / "runs" / current_active.suite_run_id
        cur_ok, cur_manifest, _ = _verify_suite_directory_checksums(cur_dir)
        if cur_ok and cur_manifest is not None:
            b_slots = cur_manifest.get("slots", {}) or {}
            c_slots = cand_manifest.get("slots", {}) or {}
            better_eq = 0
            worse = 0
            for skey, cm in c_slots.items():
                bm = b_slots.get(skey) or {}
                if cm.get("status") == "READY" and bm.get("status") == "READY":
                    b_cv = bm.get("cv_mean_wape")
                    c_cv = cm.get("cv_mean_wape")
                    if isinstance(b_cv, (int, float)) and isinstance(c_cv, (int, float)):
                        if float(c_cv) <= float(b_cv) + 1e-6:
                            better_eq += 1
                        else:
                            worse += 1
            if worse > better_eq and not payload.acknowledge_cv_regression:
                raise MlRegistryConflictError(
                    f"Phiên ứng viên có {worse}/{better_eq + worse} chuỗi sai lệch kiểm chứng lùi cao hơn bản đang chạy. "
                    "Hệ thống chặn kích hoạt tự động theo tập kiểm tra cuối kỳ; cần xác nhận ghi đè có lý do nếu vẫn muốn chuyển đổi.",
                    error_code="FAIR_PROTOCOL_CV_REGRESSION",
                )

    now = _utc_now()
    prev_active_id = current_active.suite_run_id if current_active is not None else None
    clean_reason = payload.reason.strip()

    ptr_path = scoped_root / "active_scoped_suite.json"
    rb_path = scoped_root / "rollback_scoped_suite.json"
    old_ptr_text = ptr_path.read_text(encoding="utf-8") if ptr_path.is_file() else None
    old_rb_text = rb_path.read_text(encoding="utf-8") if rb_path.is_file() else None

    try:
        if current_active is not None:
            current_active.lifecycle_status = "SUPERSEDED"
            current_active.deactivated_at = now
            current_active.updated_at = now
            session.flush()

        row.lifecycle_status = "ACTIVE_CHAMPION"
        row.approval_status = "APPROVED"
        row.reviewed_by_user_id = current_user.id
        row.review_note = clean_reason
        row.reviewed_at = now
        row.activated_at = now
        row.deactivated_at = None
        row.updated_at = now

        session.add(
            MlRegistryEvent(
                public_id=_gen_public_id("mevt"),
                source_namespace=ns,
                event_type="RUN_APPROVED_PROMOTED",
                suite_run_id=row.suite_run_id,
                previous_active_run_id=prev_active_id,
                new_active_run_id=row.suite_run_id,
                snapshot_id=row.snapshot_id,
                data_fingerprint=row.data_fingerprint,
                manifest_sha256=actual_sha,
                reason=clean_reason,
                details_json=json.dumps(
                    {"acknowledge_cv_regression": payload.acknowledge_cv_regression},
                    ensure_ascii=False,
                ),
                actor_user_id=current_user.id,
            )
        )

        if prev_active_id:
            _atomic_write_json(
                rb_path,
                {
                    "rollback_suite_run_id": prev_active_id,
                    "recorded_at": now.isoformat(),
                },
            )
        _atomic_write_json(
            ptr_path,
            {
                "active_suite_run_id": row.suite_run_id,
                "suite_manifest_sha256": actual_sha,
                "snapshot_id": row.snapshot_id,
                "data_fingerprint": row.data_fingerprint,
                "updated_at": now.isoformat(),
            },
        )
        session.commit()
    except Exception:
        session.rollback()
        if old_ptr_text is None:
            ptr_path.unlink(missing_ok=True)
        else:
            ptr_path.write_text(old_ptr_text, encoding="utf-8")
        if old_rb_text is None:
            rb_path.unlink(missing_ok=True)
        else:
            rb_path.write_text(old_rb_text, encoding="utf-8")
        raise

    return MlRegistryActionResponse(
        action="PROMOTED",
        active_suite_run_id=row.suite_run_id,
        affected_suite_run_id=row.suite_run_id,
        previous_active_run_id=prev_active_id,
        manifest_sha256=actual_sha,
        snapshot_id=row.snapshot_id,
        message_vi=f"Đã phê duyệt và kích hoạt nguyên tử phiên dự báo {row.suite_run_id} làm bản chính thức.",
    )


def reject_suite_run(
    session: Session,
    settings: Settings,
    *,
    current_user: AuthUserPublic,
    suite_run_id: str,
    payload: RejectMlSuiteRunRequest,
    models_dir: Path | None = None,
) -> MlRegistryActionResponse:
    """Reject a candidate suite run while preserving its immutable directory and audit history."""
    ns = sync_disk_runs_into_registry(session, settings, models_dir=models_dir)
    row = session.scalar(
        select(MlSuiteRun)
        .where(MlSuiteRun.source_namespace == ns, MlSuiteRun.suite_run_id == suite_run_id)
        .with_for_update()
    )
    if row is None:
        raise MlSuiteRunNotFoundError()
    if row.lifecycle_status == "ACTIVE_CHAMPION":
        raise MlRegistryConflictError(
            "Không thể từ chối phiên đang là bản chính thức hoạt động; hãy dùng chức năng khôi phục phiên trước.",
            error_code="ML_REGISTRY_CONFLICT",
        )

    now = _utc_now()
    clean_reason = payload.reason.strip()
    row.lifecycle_status = "REJECTED"
    row.approval_status = "REJECTED"
    row.reviewed_by_user_id = current_user.id
    row.review_note = clean_reason
    row.reviewed_at = now
    row.updated_at = now

    active_row = session.scalar(
        select(MlSuiteRun).where(
            MlSuiteRun.source_namespace == ns,
            MlSuiteRun.lifecycle_status == "ACTIVE_CHAMPION",
        )
    )
    session.add(
        MlRegistryEvent(
            public_id=_gen_public_id("mevt"),
            source_namespace=ns,
            event_type="RUN_REJECTED",
            suite_run_id=row.suite_run_id,
            previous_active_run_id=active_row.suite_run_id if active_row else None,
            new_active_run_id=active_row.suite_run_id if active_row else None,
            snapshot_id=row.snapshot_id,
            data_fingerprint=row.data_fingerprint,
            manifest_sha256=row.manifest_sha256,
            reason=clean_reason,
            actor_user_id=current_user.id,
        )
    )
    session.commit()
    return MlRegistryActionResponse(
        action="REJECTED",
        active_suite_run_id=active_row.suite_run_id if active_row else None,
        affected_suite_run_id=row.suite_run_id,
        previous_active_run_id=active_row.suite_run_id if active_row else None,
        manifest_sha256=row.manifest_sha256,
        snapshot_id=row.snapshot_id,
        message_vi=f"Đã từ chối phiên ứng viên {row.suite_run_id} và lưu giữ hồ sơ đối chứng lịch sử.",
    )


def rollback_suite_run(
    session: Session,
    settings: Settings,
    *,
    current_user: AuthUserPublic,
    payload: RollbackMlSuiteRunRequest,
    models_dir: Path | None = None,
) -> MlRegistryActionResponse:
    """Atomically roll back active pointer to a verified historical suite, checking source alignment & SHA-256."""
    ns = sync_disk_runs_into_registry(session, settings, models_dir=models_dir)
    resolved_dir = _resolve_models_dir(settings, models_dir)
    scoped_root = resolved_dir / "scoped"

    current_active = session.scalar(
        select(MlSuiteRun)
        .where(
            MlSuiteRun.source_namespace == ns,
            MlSuiteRun.run_kind == "SCOPED_SUITE",
            MlSuiteRun.lifecycle_status == "ACTIVE_CHAMPION",
        )
        .with_for_update()
    )
    if current_active is None:
        raise MlRegistryConflictError(
            "Hiện chưa có phiên dự báo chính thức nào đang hoạt động để thực hiện khôi phục.",
            error_code="ROLLBACK_TARGET_UNAVAILABLE",
        )

    target_id = (payload.target_suite_run_id or "").strip() or None
    if target_id is None:
        rb_file = scoped_root / "rollback_scoped_suite.json"
        if rb_file.is_file():
            try:
                rb_data = json.loads(rb_file.read_text(encoding="utf-8"))
                cand = rb_data.get("rollback_suite_run_id")
                if isinstance(cand, str) and cand != current_active.suite_run_id:
                    target_id = cand
            except Exception:
                target_id = None
    if target_id is None:
        prior = session.scalar(
            select(MlSuiteRun)
            .where(
                MlSuiteRun.source_namespace == ns,
                MlSuiteRun.run_kind == "SCOPED_SUITE",
                MlSuiteRun.suite_run_id != current_active.suite_run_id,
                MlSuiteRun.lifecycle_status.in_(["SUPERSEDED", "ROLLED_BACK"]),
            )
            .order_by(MlSuiteRun.trained_at.desc(), MlSuiteRun.id.desc())
        )
        if prior is not None:
            target_id = prior.suite_run_id

    if not target_id:
        raise MlRegistryConflictError(
            "Không tìm thấy phiên dự báo lịch sử hợp lệ trước đó để khôi phục.",
            error_code="ROLLBACK_TARGET_UNAVAILABLE",
        )
    if target_id == current_active.suite_run_id:
        raise MlRegistryConflictError(
            "Phiên đích khôi phục trùng với phiên đang hoạt động.",
            error_code="ML_REGISTRY_CONFLICT",
        )

    target_row = session.scalar(
        select(MlSuiteRun)
        .where(MlSuiteRun.source_namespace == ns, MlSuiteRun.suite_run_id == target_id)
        .with_for_update()
    )
    if target_row is None:
        raise MlSuiteRunNotFoundError("Không tìm thấy phiên dự báo lịch sử cần khôi phục.")
    if target_row.lifecycle_status in ("CANDIDATE", "REJECTED"):
        raise MlRegistryConflictError(
            "Chỉ được phép khôi phục về một phiên lịch sử đã từng được duyệt kích hoạt (không khôi phục sang ứng viên chưa duyệt hoặc đã từ chối).",
            error_code="ML_REGISTRY_CONFLICT",
        )

    try:
        active_snap = pin_active_snapshot(settings)
    except (GoldDatasetNotReadyError, ValueError) as exc:
        raise MlRegistryConflictError(
            "Nguồn dữ liệu phân tích hiện chưa sẵn sàng để kiểm tra tương thích khi khôi phục.",
            error_code="SOURCE_MISMATCH",
        ) from exc

    if target_row.data_fingerprint != active_snap.manifest.data_fingerprint:
        raise MlRegistryConflictError(
            "Phiên lịch sử cần khôi phục không khớp với phiên chụp dữ liệu đang hoạt động; không thể khôi phục chéo nguồn dữ liệu.",
            error_code="SOURCE_MISMATCH",
        )

    target_dir = scoped_root / "runs" / target_row.suite_run_id
    ok, _, actual_sha = _verify_suite_directory_checksums(
        target_dir, target_row.manifest_sha256, deep_verify_slots=True
    )
    if not ok:
        raise MlRegistryConflictError(
            "Kiểm tra mã băm toàn vẹn thất bại đối với phiên lịch sử cần khôi phục.",
            error_code="ARTIFACT_CHECKSUM_MISMATCH",
        )

    now = _utc_now()
    clean_reason = payload.reason.strip()
    outgoing_id = current_active.suite_run_id

    ptr_path = scoped_root / "active_scoped_suite.json"
    rb_path = scoped_root / "rollback_scoped_suite.json"
    old_ptr_text = ptr_path.read_text(encoding="utf-8") if ptr_path.is_file() else None
    old_rb_text = rb_path.read_text(encoding="utf-8") if rb_path.is_file() else None

    try:
        current_active.lifecycle_status = "ROLLED_BACK"
        current_active.deactivated_at = now
        current_active.updated_at = now
        session.flush()

        target_row.lifecycle_status = "ACTIVE_CHAMPION"
        target_row.reviewed_by_user_id = current_user.id
        target_row.review_note = clean_reason
        target_row.reviewed_at = now
        target_row.activated_at = now
        target_row.deactivated_at = None
        target_row.updated_at = now

        session.add(
            MlRegistryEvent(
                public_id=_gen_public_id("mevt"),
                source_namespace=ns,
                event_type="SUITE_ROLLED_BACK",
                suite_run_id=target_row.suite_run_id,
                previous_active_run_id=outgoing_id,
                new_active_run_id=target_row.suite_run_id,
                snapshot_id=target_row.snapshot_id,
                data_fingerprint=target_row.data_fingerprint,
                manifest_sha256=actual_sha,
                reason=clean_reason,
                actor_user_id=current_user.id,
            )
        )

        _atomic_write_json(
            rb_path,
            {
                "rollback_suite_run_id": outgoing_id,
                "recorded_at": now.isoformat(),
            },
        )
        _atomic_write_json(
            ptr_path,
            {
                "active_suite_run_id": target_row.suite_run_id,
                "suite_manifest_sha256": actual_sha,
                "snapshot_id": target_row.snapshot_id,
                "data_fingerprint": target_row.data_fingerprint,
                "updated_at": now.isoformat(),
            },
        )
        session.commit()
    except Exception:
        session.rollback()
        if old_ptr_text is None:
            ptr_path.unlink(missing_ok=True)
        else:
            ptr_path.write_text(old_ptr_text, encoding="utf-8")
        if old_rb_text is None:
            rb_path.unlink(missing_ok=True)
        else:
            rb_path.write_text(old_rb_text, encoding="utf-8")
        raise

    return MlRegistryActionResponse(
        action="ROLLED_BACK",
        active_suite_run_id=target_row.suite_run_id,
        affected_suite_run_id=outgoing_id,
        previous_active_run_id=outgoing_id,
        manifest_sha256=actual_sha,
        snapshot_id=target_row.snapshot_id,
        message_vi=(
            f"Đã khôi phục nguyên tử về phiên dự báo {target_row.suite_run_id} "
            f"(giữ nguyên hồ sơ phiên {outgoing_id} và nhật ký kiểm toán)."
        ),
    )


def update_monitoring_policy(
    session: Session,
    settings: Settings,
    *,
    current_user: AuthUserPublic,
    payload: UpdateMlMonitoringPolicyRequest,
    models_dir: Path | None = None,
) -> MlMonitoringPolicyPublic:
    ns = sync_disk_runs_into_registry(session, settings, models_dir=models_dir)
    if payload.min_live_sample_days < 5:
        raise MlMonitoringConfigError("Số ngày thực tế tối thiểu để đánh giá giám sát phải từ 5 ngày trở lên.")
    row = get_or_create_monitoring_policy(session, ns)
    row.min_live_sample_days = payload.min_live_sample_days
    row.degradation_wape_ratio_threshold = payload.degradation_wape_ratio_threshold
    row.degradation_wape_delta_threshold = payload.degradation_wape_delta_threshold
    row.bias_alert_pct_threshold = payload.bias_alert_pct_threshold
    row.freshness_max_age_days = payload.freshness_max_age_days
    row.require_human_review_on_retrain = True
    row.updated_by_user_id = current_user.id
    row.updated_at = _utc_now()

    session.add(
        MlRegistryEvent(
            public_id=_gen_public_id("mevt"),
            source_namespace=ns,
            event_type="POLICY_UPDATED",
            reason="Cập nhật ngưỡng giám sát sai số, độ chệch và độ mới dữ liệu dự báo.",
            details_json=payload.model_dump_json(),
            actor_user_id=current_user.id,
        )
    )
    session.commit()
    return _policy_to_public(row)


def upsert_retrain_schedule_with_review(
    session: Session,
    settings: Settings,
    *,
    current_user: AuthUserPublic,
    payload: UpsertMlRetrainScheduleRequest,
    models_dir: Path | None = None,
) -> MlRetrainScheduleItem:
    """Create or update a scheduled ML_FORECAST_RETRAIN job locked to stage_as_candidate=True (human review required)."""
    ns = sync_disk_runs_into_registry(session, settings, models_dir=models_dir)
    clean_name = " ".join(payload.name.strip().split())
    clean_scopes = [
        s for s in ("overall", "category", "product", "location") if s in payload.scopes
    ] or ["overall", "category", "product", "location"]
    clean_horizons = sorted({int(h) for h in payload.horizons if h in (7, 14, 30)}) or [7, 14, 30]
    clean_targets = [
        t for t in ("revenue", "quantity", "order_count") if t in payload.targets
    ] or ["revenue", "quantity", "order_count"]

    params_dict = {
        "mode": "scoped",
        "scopes": clean_scopes,
        "horizons": clean_horizons,
        "targets": clean_targets,
        "stage_as_candidate": True,
        "require_review": True,
    }
    now = _utc_now()
    next_due = (
        now + timedelta(minutes=payload.interval_minutes) if payload.is_enabled else None
    )

    existing = session.scalar(
        select(JobSchedule)
        .where(JobSchedule.source_namespace == ns, JobSchedule.name == clean_name)
        .with_for_update()
    )
    if existing is not None:
        if existing.job_type != "ML_FORECAST_RETRAIN":
            raise MlRegistryConflictError(
                "Tên lịch trình trùng với một lịch đồng bộ không thuộc nhóm dự báo.",
                error_code="ML_REGISTRY_CONFLICT",
            )
        existing.description = (payload.description or "").strip() or None
        existing.params_json = json.dumps(params_dict, ensure_ascii=False)
        existing.interval_minutes = payload.interval_minutes
        existing.is_enabled = payload.is_enabled
        existing.next_run_at = next_due
        existing.updated_by_user_id = current_user.id
        existing.updated_at = now
        sched = existing
    else:
        sched = JobSchedule(
            public_id=_gen_public_id("jsch"),
            source_namespace=ns,
            name=clean_name,
            description=(payload.description or "").strip() or None,
            job_type="ML_FORECAST_RETRAIN",
            target_ref="scoped_candidate_review",
            params_json=json.dumps(params_dict, ensure_ascii=False),
            interval_minutes=payload.interval_minutes,
            is_enabled=payload.is_enabled,
            max_retries=1,
            retry_backoff_seconds=30,
            next_run_at=next_due,
            last_status="NEVER_RUN",
            created_by_user_id=current_user.id,
            updated_by_user_id=current_user.id,
        )
        session.add(sched)
        session.flush()

    session.add(
        MlRegistryEvent(
            public_id=_gen_public_id("mevt"),
            source_namespace=ns,
            event_type="RETRAIN_SCHEDULE_CREATED",
            reason=f"Thiết lập lịch huấn luyện ứng viên có xét duyệt '{clean_name}' ({payload.interval_minutes} phút).",
            details_json=json.dumps(params_dict, ensure_ascii=False),
            actor_user_id=current_user.id,
        )
    )
    session.commit()

    return MlRetrainScheduleItem(
        schedule_id=sched.public_id,
        name=sched.name,
        description=sched.description,
        interval_minutes=sched.interval_minutes,
        is_enabled=sched.is_enabled,
        require_review=True,
        scopes=cast(list[ForecastScopeType], clean_scopes),
        horizons=cast(list[ForecastHorizon], clean_horizons),
        targets=cast(list[ForecastTargetMetric], clean_targets),
        next_run_at=sched.next_run_at,
        last_run_at=sched.last_run_at,
        last_status=sched.last_status,
        updated_at=sched.updated_at,
    )


def _resolve_series_from_catalog(
    snapshot: ResolvedGoldSnapshot | None,
    settings: Settings,
    session: Session,
    *,
    scope_type: ForecastScopeType,
    category: str | None,
    product_id: str | None,
    location_id: str | None,
) -> tuple[str, str, ExtractedScopedSeries | None, date | None]:
    if scope_type == "overall":
        seg_key = "ALL"
        seg_label = "Toàn hệ thống"
    elif scope_type == "category":
        seg_key = (category or "").strip()
        seg_label = f"Danh mục: {seg_key}" if seg_key else "Danh mục"
    elif scope_type == "product":
        seg_key = (product_id or "").strip()
        seg_label = f"Mặt hàng: {seg_key}" if seg_key else "Mặt hàng"
    else:
        seg_key = (location_id or "").strip()
        seg_label = f"Chi nhánh: {seg_key}" if seg_key else "Chi nhánh"

    if snapshot is None or not seg_key:
        return seg_key, seg_label, None, None

    try:
        catalog = extract_snapshot_series_catalog(
            snapshot, settings=settings, session=session, allow_empty=True
        )
    except Exception:
        return seg_key, seg_label, None, None

    s_info: ExtractedScopedSeries | None = None
    if scope_type == "overall":
        s_info = catalog.overall_series
    elif scope_type == "category":
        s_info = catalog.category_series.get(seg_key)
    elif scope_type == "product":
        s_info = catalog.product_series.get(seg_key)
        if s_info and s_info.product_name:
            seg_label = f"Mặt hàng: {s_info.product_name} ({seg_key})"
    elif scope_type == "location":
        s_info = catalog.location_series.get(seg_key)
        if s_info and s_info.location_name:
            seg_label = f"Chi nhánh: {s_info.location_name}"

    return seg_key, seg_label, s_info, catalog.store_end


def get_historical_forecasts_ledger(
    session: Session,
    settings: Settings,
    *,
    scope_type: ForecastScopeType = "overall",
    category: str | None = None,
    product_id: str | None = None,
    location_id: str | None = None,
    target_metric: ForecastTargetMetric = "revenue",
    horizon: ForecastHorizon = 7,
    models_dir: Path | None = None,
) -> HistoricalForecastLedgerResponse:
    """Return historical forecast batches joined against realized actuals strictly where cutoff_date < target_date."""
    ns = sync_disk_runs_into_registry(session, settings, models_dir=models_dir)
    snap: ResolvedGoldSnapshot | None = None
    try:
        snap = pin_active_snapshot(settings)
    except (GoldDatasetNotReadyError, ValueError):
        snap = None

    seg_key, _, s_info, snap_max_date = _resolve_series_from_catalog(
        snap,
        settings,
        session,
        scope_type=scope_type,
        category=category,
        product_id=product_id,
        location_id=location_id,
    )
    unit_code = resolve_unit_code(target_metric)
    currency = snap.manifest.currency if snap and snap.manifest.currency else "VND"

    actuals_by_date: dict[date, float] = {}
    if s_info is not None and not s_info.df.empty and target_metric in s_info.df.columns:
        for _, r in s_info.df.iterrows():
            d_val = pd.Timestamp(r["date"]).date()
            actuals_by_date[d_val] = float(r[target_metric])

    hist_rows = list(
        session.scalars(
            select(MlHistoricalForecast)
            .where(
                MlHistoricalForecast.source_namespace == ns,
                MlHistoricalForecast.scope_type == scope_type,
                MlHistoricalForecast.segment_key == seg_key,
                MlHistoricalForecast.target_metric == target_metric,
                MlHistoricalForecast.horizon == horizon,
            )
            .order_by(MlHistoricalForecast.cutoff_date.desc(), MlHistoricalForecast.issued_at.desc())
            .limit(20)
        )
    )
    run_status_map = {
        r.suite_run_id: r.lifecycle_status
        for r in session.scalars(select(MlSuiteRun).where(MlSuiteRun.source_namespace == ns))
    }

    batches: list[HistoricalForecastIssueBatchItem] = []
    for hrow in hist_rows:
        try:
            raw_preds = json.loads(hrow.predictions_json)
        except Exception:
            raw_preds = []

        pts: list[HistoricalForecastPointJoin] = []
        abs_errs: list[float] = []
        signed_errs: list[float] = []
        actual_sum = 0.0
        cov_hits = 0
        cov_total = 0

        for p in raw_preds:
            td = _parse_iso_date(p.get("date"))
            if td is None:
                continue
            step_val = int(p.get("step") or max(1, (td - hrow.cutoff_date).days))
            pred_v = float(p.get("predicted_value") or 0.0)
            low_v = float(p["lower_bound"]) if isinstance(p.get("lower_bound"), (int, float)) else None
            high_v = float(p["upper_bound"]) if isinstance(p.get("upper_bound"), (int, float)) else None

            # STRICT ISSUE-TIME GUARD: only join actual if hrow.cutoff_date < td!
            act_v: float | None = None
            s_err: float | None = None
            a_err: float | None = None
            in_band: bool | None = None
            if hrow.cutoff_date < td and td in actuals_by_date:
                act_v = actuals_by_date[td]
                s_err = round(act_v - pred_v, 4)
                a_err = round(abs(act_v - pred_v), 4)
                abs_errs.append(a_err)
                signed_errs.append(s_err)
                actual_sum += act_v
                if low_v is not None and high_v is not None:
                    in_band = low_v <= act_v <= high_v
                    cov_total += 1
                    if in_band:
                        cov_hits += 1

            pts.append(
                HistoricalForecastPointJoin(
                    target_date=td,
                    step=min(30, max(1, step_val)),
                    predicted_value=pred_v,
                    lower_bound=low_v,
                    upper_bound=high_v,
                    actual_value=act_v,
                    signed_error=s_err,
                    abs_error=a_err,
                    within_interval=in_band,
                )
            )

        realized_n = len(abs_errs)
        r_mae = round(sum(abs_errs) / realized_n, 4) if realized_n > 0 else None
        r_wape = round(sum(abs_errs) / actual_sum, 6) if (realized_n > 0 and actual_sum > 0) else None
        r_bias = round(sum(signed_errs) / realized_n, 4) if realized_n > 0 else None
        r_cov = round(cov_hits / cov_total, 4) if cov_total > 0 else None

        batches.append(
            HistoricalForecastIssueBatchItem(
                issue_id=hrow.public_id,
                suite_run_id=hrow.suite_run_id,
                lifecycle_status=run_status_map.get(hrow.suite_run_id),
                scope_type=cast(ForecastScopeType, hrow.scope_type),
                segment_key=hrow.segment_key,
                target_metric=cast(ForecastTargetMetric, hrow.target_metric),
                unit_code=cast(ForecastUnitCode, hrow.unit_code),
                currency=hrow.currency,
                horizon=cast(ForecastHorizon, hrow.horizon),
                protocol_version=hrow.protocol_version,
                model_id=hrow.model_id,
                model_type=hrow.model_type,
                champion_is_ml=hrow.champion_is_ml,
                snapshot_id=hrow.snapshot_id,
                cutoff_date=hrow.cutoff_date,
                forecast_start_date=hrow.forecast_start_date,
                forecast_end_date=hrow.forecast_end_date,
                issued_at=hrow.issued_at,
                total_predicted_value=hrow.total_predicted_value,
                realized_days_count=realized_n,
                realized_wape=r_wape,
                realized_mae=r_mae,
                realized_signed_bias=r_bias,
                realized_coverage=r_cov,
                points=pts,
            )
        )

    session.commit()
    return HistoricalForecastLedgerResponse(
        scope_type=scope_type,
        segment_key=seg_key,
        target_metric=target_metric,
        unit_code=unit_code,
        currency=currency,
        horizon=horizon,
        active_snapshot_max_date=snap_max_date,
        strict_cutoff_join_rule_vi=(
            "Chỉ đối chiếu số thực tế với các bản dự báo đã phát hành có ngày chốt lịch sử nhỏ hơn nghiêm ngặt ngày mục tiêu."
        ),
        batches=batches,
    )


def _compute_data_drift_summary(
    s_info: ExtractedScopedSeries,
    target_metric: ForecastTargetMetric,
    horizon: ForecastHorizon,
) -> DataDriftSummary | None:
    if s_info.df.empty or target_metric not in s_info.df.columns:
        return None
    vals = s_info.df[target_metric].to_numpy(dtype=float)
    win = min(28, max(14, horizon * 2))
    if vals.size < win * 2 + 7:
        return None

    recent = vals[-win:]
    ref = vals[:-win]
    ref_mean = float(np.mean(ref))
    ref_std = float(np.std(ref, ddof=1)) if ref.size > 1 else 0.0
    ref_z = float(np.mean(ref <= 0.0))

    rec_mean = float(np.mean(recent))
    rec_std = float(np.std(recent, ddof=1)) if recent.size > 1 else 0.0
    rec_z = float(np.mean(recent <= 0.0))

    shift_pct = ((rec_mean - ref_mean) / ref_mean) if ref_mean > 0 else None
    denom = max(ref_std / math.sqrt(max(1, win)), 1e-6)
    # Standardize shift relative to rolling window standard deviation
    z_val = abs(rec_mean - ref_mean) / max(ref_std, 1.0)
    z_delta = rec_z - ref_z

    if z_val >= 1.5 or abs(z_delta) >= 0.25:
        lvl: DriftSeverityLevel = "HIGH"
        msg = "Phân phối nhu cầu giai đoạn gần nhất dịch chuyển đáng kể so với lịch sử huấn luyện; nên rà soát mùa vụ hoặc cập nhật phiên bản mới."
    elif z_val >= 0.8 or abs(z_delta) >= 0.12:
        lvl = "MODERATE"
        msg = "Biên độ hoặc tần suất phát sinh gần đây có biến động nhẹ so với nền lịch sử."
    else:
        lvl = "LOW"
        msg = "Phân phối dữ liệu đầu vào gần đây ổn định, tương đồng với nền lịch sử huấn luyện."

    return DataDriftSummary(
        window_days=win,
        reference_mean=round(ref_mean, 2),
        reference_std=round(ref_std, 2),
        reference_zero_ratio=round(ref_z, 4),
        recent_mean=round(rec_mean, 2),
        recent_std=round(rec_std, 2),
        recent_zero_ratio=round(rec_z, 4),
        mean_shift_pct=round(shift_pct, 4) if shift_pct is not None else None,
        mean_shift_zscore=round(z_val, 4),
        zero_ratio_delta=round(z_delta, 4),
        drift_level=lvl,
        summary_vi=msg,
    )


def _compute_dq_sensitivity_report(
    session: Session,
    settings: Settings,
    *,
    active_manifest: dict[str, Any] | None,
    s_info: ExtractedScopedSeries | None,
    target_metric: ForecastTargetMetric,
    horizon: ForecastHorizon,
    champion_model_type_str: str | None,
) -> DqForecastSensitivityReport:
    """F10-09: Empirical DQ-vs-Error stratification + controlled out-of-sample perturbation sensitivity."""
    q_score: float | None = None
    q_rejected = 0
    halted = False
    try:
        q_ov = get_quality_overview(session, settings=settings)
        if q_ov.score.status == "COMPUTED":
            q_score = q_ov.score.overall_score_pct
        q_rejected = q_ov.same_batch_rejected_rows
        halted = q_ov.halted_batch_alert is not None
    except Exception:
        pass

    strata: list[DqErrorStratumSummary] = []
    if active_manifest is not None:
        slots = active_manifest.get("slots", {}) or {}
        groups: dict[str, tuple[str, list[dict[str, Any]]]] = {
            "dense_clean": ("Chuỗi đầy đủ & nhu cầu đều (tỷ lệ ngày 0 đơn thấp)", []),
            "intermittent_gaps": ("Chuỗi ngắt quãng trung bình (có ngày 0 đơn xen kẽ)", []),
            "sparse_low_density": ("Chuỗi mật độ thấp / thưa giao dịch (8%–25% ngày có đơn)", []),
        }
        for sm in slots.values():
            if sm.get("status") != "READY":
                continue
            reg = sm.get("demand_regime")
            if reg in ("smooth", "erratic"):
                groups["dense_clean"][1].append(sm)
            elif reg in ("intermittent", "lumpy"):
                groups["intermittent_gaps"][1].append(sm)
            else:
                groups["sparse_low_density"][1].append(sm)

        for code, (label_vi, items) in groups.items():
            if not items:
                continue
            cvs = [float(x["cv_mean_wape"]) for x in items if isinstance(x.get("cv_mean_wape"), (int, float))]
            hos = [float(x["holdout_wape"]) for x in items if isinstance(x.get("holdout_wape"), (int, float))]
            covs = [
                float(x["empirical_coverage"])
                for x in items
                if isinstance(x.get("empirical_coverage"), (int, float))
            ]
            strata.append(
                DqErrorStratumSummary(
                    stratum_code=code,
                    stratum_label_vi=label_vi,
                    slot_count=len(items),
                    median_cv_wape=round(float(median(cvs)), 4) if cvs else None,
                    median_holdout_wape=round(float(median(hos)), 4) if hos else None,
                    median_empirical_coverage=(
                        round(float(median(covs)), 4) if covs else (0.80 if hos else None)
                    ),
                )
            )

    scenarios: list[DqSensitivityScenarioItem] = []
    if (
        s_info is not None
        and not s_info.df.empty
        and champion_model_type_str
        and len(s_info.df) >= SPLIT_CONFIG_BY_HORIZON[horizon].minimum_required_days
    ):
        try:
            mtype = ModelType(champion_model_type_str)
            split_cfg = SPLIT_CONFIG_BY_HORIZON[horizon]
            _, _, demand_regime, _ = compute_demand_diagnostics(s_info, target_metric)
            use_intermittent_covs = (
                s_info.scope_type in ("product", "location")
                or demand_regime in ("intermittent", "lumpy", "low_count_sparse")
            )
            specs = select_feature_specs_for_scope_and_horizon(
                horizon=horizon,
                use_intermittent_covariates=use_intermittent_covs,
            )
            X_clean, Y_clean, c_dates = FeatureEngineer.build_direct_forecasting_dataset(
                s_info.df,
                horizon=horizon,
                min_history_required=split_cfg.warmup_days,
                target_col=target_metric,
                specs=specs,
            )
            sp = TimeSeriesDataSplitter.split(
                X_clean,
                Y_clean,
                c_dates,
                test_size=split_cfg.test_origins,
                val_size=split_cfg.val_origins,
                cal_size=split_cfg.cal_origins,
                min_train_size=split_cfg.min_train_origins,
                horizon=horizon,
            )
            min_cal_origin = pd.Timestamp(sp.dates_cal[0])
            dev_indices = [
                i
                for i, d in enumerate(c_dates)
                if (pd.Timestamp(d) + pd.Timedelta(days=horizon)) < min_cal_origin
            ]
            X_dev = X_clean.iloc[dev_indices].reset_index(drop=True)
            Y_dev = Y_clean.iloc[dev_indices].reset_index(drop=True)

            factories = build_fresh_candidate_factories(horizon, hgbr_max_iter=30)
            champ_dev = factories[mtype]()
            if hasattr(champ_dev, "fit"):
                champ_dev.fit(X_dev, Y_dev)  # type: ignore[attr-defined]

            y_true = sp.Y_test.to_numpy(dtype=float)
            n_orig = int(y_true.shape[0])
            sum_true = float(np.sum(y_true))

            def _eval_X(X_in: pd.DataFrame) -> tuple[float, float | None, float | None]:
                y_hat = np.maximum(0.0, np.asarray(champ_dev.predict(X_in), dtype=float))  # type: ignore[attr-defined]
                abs_e = np.abs(y_true - y_hat)
                mae_v = float(np.mean(abs_e))
                wape_v = float(np.sum(abs_e) / sum_true) if sum_true > 0 else None
                bias_p = float(np.sum(y_true - y_hat) / sum_true) if sum_true > 0 else None
                return round(mae_v, 2), (round(wape_v, 4) if wape_v is not None else None), (
                    round(bias_p, 4) if bias_p is not None else None
                )

            c_mae, c_wape, c_bias = _eval_X(sp.X_test)
            scenarios.append(
                DqSensitivityScenarioItem(
                    scenario_code="clean_baseline",
                    scenario_label_vi="Dữ liệu chuẩn đã qua kiểm định chất lượng",
                    perturbation_rule_vi="Giữ nguyên chuỗi sạch sau bước khử trùng lặp và kiểm tra lịch ngày.",
                    evaluated_origins=n_orig,
                    mae=c_mae,
                    wape=c_wape,
                    signed_bias_pct=c_bias,
                    wape_delta_vs_clean=0.0,
                )
            )

            # Scenario 2: Unflagged missing day at cutoff (lag_1 = 0, rolling_mean_7 drops)
            X_miss = sp.X_test.copy()
            orig_lag1 = X_miss["lag_1"].to_numpy(dtype=float)
            X_miss["lag_1"] = 0.0
            X_miss["rolling_mean_7"] = np.maximum(
                0.0, X_miss["rolling_mean_7"].to_numpy(dtype=float) - orig_lag1 / 7.0
            )
            m_mae, m_wape, m_bias = _eval_X(X_miss)
            scenarios.append(
                DqSensitivityScenarioItem(
                    scenario_code="missing_recent_day_unflagged",
                    scenario_label_vi="Thiếu dữ liệu ngày chốt không gắn lịch nghỉ (rơi về 0)",
                    perturbation_rule_vi="Thử nghiệm kịch bản thiếu giao dịch ngày gần nhất mà không có chứng từ đóng cửa.",
                    evaluated_origins=n_orig,
                    mae=m_mae,
                    wape=m_wape,
                    signed_bias_pct=m_bias,
                    wape_delta_vs_clean=(
                        round(m_wape - c_wape, 4) if (m_wape is not None and c_wape is not None) else None
                    ),
                )
            )

            # Scenario 3: Unquarantined +15% duplicate order inflation in recent 7-day lag window
            X_dup = sp.X_test.copy()
            for col in [f"lag_{k}" for k in range(1, 8)] + ["rolling_mean_7"]:
                if col in X_dup.columns:
                    X_dup[col] = X_dup[col].to_numpy(dtype=float) * 1.15
            d_mae, d_wape, d_bias = _eval_X(X_dup)
            scenarios.append(
                DqSensitivityScenarioItem(
                    scenario_code="duplicate_order_spike_15pct",
                    scenario_label_vi="Nhiễu trùng lặp đơn hàng (+15% trong 7 ngày sát điểm chốt)",
                    perturbation_rule_vi="Thử nghiệm kịch bản bản ghi trùng lặp lọt qua bước kiểm định làm tăng nhu cầu gần nhất.",
                    evaluated_origins=n_orig,
                    mae=d_mae,
                    wape=d_wape,
                    signed_bias_pct=d_bias,
                    wape_delta_vs_clean=(
                        round(d_wape - c_wape, 4) if (d_wape is not None and c_wape is not None) else None
                    ),
                )
            )

            # Scenario 4: 3-day stale ingestion lag (features frozen at t-3)
            X_stale = sp.X_test.copy()
            X_stale["lag_1"] = sp.X_test["lag_4"].to_numpy(dtype=float)
            X_stale["lag_2"] = sp.X_test["lag_5"].to_numpy(dtype=float)
            X_stale["lag_3"] = sp.X_test["lag_6"].to_numpy(dtype=float)
            X_stale["lag_4"] = sp.X_test["lag_7"].to_numpy(dtype=float)
            st_mae, st_wape, st_bias = _eval_X(X_stale)
            scenarios.append(
                DqSensitivityScenarioItem(
                    scenario_code="late_arrival_truncation_3d",
                    scenario_label_vi="Độ trễ đồng bộ nguồn 3 ngày trước điểm chốt",
                    perturbation_rule_vi="Thử nghiệm kịch bản dữ liệu bán hàng cập nhật chậm 3 ngày chưa kịp đẩy vào kho phân tích.",
                    evaluated_origins=n_orig,
                    mae=st_mae,
                    wape=st_wape,
                    signed_bias_pct=st_bias,
                    wape_delta_vs_clean=(
                        round(st_wape - c_wape, 4) if (st_wape is not None and c_wape is not None) else None
                    ),
                )
            )
        except Exception:
            pass

    return DqForecastSensitivityReport(
        protocol_note_vi=(
            "Đánh giá độ nhạy chất lượng dữ liệu trên tập kiểm tra độc lập ngoài mẫu bằng phương pháp cố định (chỉ đọc, tuyệt đối không ghi đè dữ liệu gốc)."
        ),
        same_batch_quality_score_pct=q_score,
        same_batch_rejected_rows=q_rejected,
        halted_batch_detected=halted,
        strata=strata,
        perturbation_scenarios=scenarios,
    )


def get_forecast_monitoring(
    session: Session,
    settings: Settings,
    *,
    scope_type: ForecastScopeType = "overall",
    category: str | None = None,
    product_id: str | None = None,
    location_id: str | None = None,
    target_metric: ForecastTargetMetric = "revenue",
    horizon: ForecastHorizon = 7,
    include_dq_sensitivity: bool = True,
    models_dir: Path | None = None,
) -> ForecastMonitoringResponse:
    """Monitor post-cutoff forecast performance/bias, separating source change, freshness, sample size & degradation."""
    ns = sync_disk_runs_into_registry(session, settings, models_dir=models_dir)
    resolved_dir = _resolve_models_dir(settings, models_dir)
    policy_row = get_or_create_monitoring_policy(session, ns)
    policy_pub = _policy_to_public(policy_row)
    unit_code = resolve_unit_code(target_metric)

    pending_candidates = int(
        session.scalar(
            select(text("COUNT(*)")).select_from(MlSuiteRun).where(
                MlSuiteRun.source_namespace == ns,
                MlSuiteRun.lifecycle_status == "CANDIDATE",
                MlSuiteRun.approval_status == "PENDING_REVIEW",
            )
        )
        or 0
    )

    snap: ResolvedGoldSnapshot | None = None
    data_cls = settings.sales_default_classification
    currency = "VND"
    try:
        snap = pin_active_snapshot(settings)
        data_cls = snap.manifest.data_classification
        currency = snap.manifest.currency or "VND"
    except (GoldDatasetNotReadyError, ValueError):
        snap = None

    seg_key, seg_label_vi, s_info, snap_max_date = _resolve_series_from_catalog(
        snap,
        settings,
        session,
        scope_type=scope_type,
        category=category,
        product_id=product_id,
        location_id=location_id,
    )

    active_row = session.scalar(
        select(MlSuiteRun).where(
            MlSuiteRun.source_namespace == ns,
            MlSuiteRun.run_kind == "SCOPED_SUITE",
            MlSuiteRun.lifecycle_status == "ACTIVE_CHAMPION",
        )
    )
    if snap is None or active_row is None:
        session.commit()
        return ForecastMonitoringResponse(
            health_status="NOT_READY",
            health_headline_vi="Chưa có phiên dự báo hoạt động hoặc dữ liệu phân tích chưa sẵn sàng",
            health_detail_vi="Cần hoàn tất xuất bản dữ liệu phân tích và kích hoạt một phiên dự báo để bắt đầu giám sát.",
            recommended_action_vi="Kiểm tra tiến trình dữ liệu hoặc tạo phiên dự báo mới.",
            scope_type=scope_type,
            segment_key=seg_key or "ALL",
            segment_label_vi=seg_label_vi,
            target_metric=target_metric,
            unit_code=unit_code,
            currency=currency,
            horizon=horizon,
            min_required_live_days=policy_row.min_live_sample_days,
            pending_candidate_count=pending_candidates,
            policy=policy_pub,
            data_classification=data_cls,
            is_demo=data_cls != "REAL_DATA",
        )

    active_snap_id = snap.manifest.snapshot_id or snap.manifest.gold_run_id
    source_aligned = active_row.data_fingerprint == snap.manifest.data_fingerprint

    # Check Data Freshness & Halted Batch from QUALITY-42
    freshness_status: Literal["FRESH", "STALE", "HALTED_BATCH", "UNKNOWN"] = "FRESH"
    freshness_lag_days = 0
    try:
        q_ov = get_quality_overview(session, settings=settings)
        if q_ov.halted_batch_alert is not None:
            freshness_status = "HALTED_BATCH"
        elif q_ov.freshness.sla_status == "BREACHED":
            freshness_status = "STALE"
        if q_ov.freshness.snapshot_age_hours is not None:
            freshness_lag_days = max(0, int(q_ov.freshness.snapshot_age_hours // 24))
    except Exception:
        freshness_status = "UNKNOWN"

    # Load active slot metadata & reference metrics
    run_dir = resolved_dir / "scoped" / "runs" / active_row.suite_run_id
    ok, active_manifest, _ = _verify_suite_directory_checksums(run_dir, active_row.manifest_sha256)
    skey = make_series_slot_key(scope_type, seg_key, target_metric, horizon)
    slot_meta = ((active_manifest or {}).get("slots") or {}).get(skey) if ok else None

    if scope_type == "location" and s_info is not None and slot_meta is not None:
        if slot_meta.get("mapped_channels") != list(s_info.mapped_channels):
            source_aligned = False

    active_model_id: str | None = None
    active_model_type: str | None = None
    proto_ver: str | None = None
    model_cutoff_dt: date | None = active_row.store_period_end
    ref_cv_wape: float | None = None
    ref_ho_wape: float | None = None
    ref_ho_mae: float | None = None
    ref_cov: float | None = None

    if slot_meta and slot_meta.get("status") == "READY":
        rel = slot_meta.get("slot_relpath")
        if isinstance(rel, str):
            fc_file = run_dir / rel / "forecast.json"
            if fc_file.is_file():
                try:
                    fc_json = json.loads(fc_file.read_text(encoding="utf-8"))
                    active_model_id = fc_json.get("model_id")
                    active_model_type = fc_json.get("model_type")
                    proto_ver = fc_json.get("protocol_version")
                    model_cutoff_dt = _parse_iso_date(fc_json.get("cutoff_date")) or model_cutoff_dt
                    if isinstance(fc_json.get("cv_mean_wape"), (int, float)):
                        ref_cv_wape = float(fc_json["cv_mean_wape"])
                    if isinstance(fc_json.get("holdout_wape"), (int, float)):
                        ref_ho_wape = float(fc_json["holdout_wape"])
                    if isinstance(fc_json.get("holdout_mae"), (int, float)):
                        ref_ho_mae = float(fc_json["holdout_mae"])
                    if isinstance(fc_json.get("empirical_coverage"), (int, float)):
                        ref_cov = float(fc_json["empirical_coverage"])
                except Exception:
                    pass

    # Join post-cutoff actuals strictly where cutoff_date < target_date <= snap_max_date
    actuals_by_date: dict[date, float] = {}
    if s_info is not None and not s_info.df.empty and target_metric in s_info.df.columns:
        for _, r in s_info.df.iterrows():
            actuals_by_date[pd.Timestamp(r["date"]).date()] = float(r[target_metric])

    hist_rows = list(
        session.scalars(
            select(MlHistoricalForecast)
            .where(
                MlHistoricalForecast.source_namespace == ns,
                MlHistoricalForecast.scope_type == scope_type,
                MlHistoricalForecast.segment_key == seg_key,
                MlHistoricalForecast.target_metric == target_metric,
                MlHistoricalForecast.horizon == horizon,
            )
            .order_by(MlHistoricalForecast.cutoff_date.desc(), MlHistoricalForecast.issued_at.desc())
        )
    )

    # For each realized target_date, pick the latest forecast issued strictly BEFORE target_date (cutoff_date < target_date)
    best_point_by_target_date: dict[date, LivePostCutoffPoint] = {}
    for hrow in hist_rows:
        try:
            preds = json.loads(hrow.predictions_json)
        except Exception:
            continue
        for p in preds:
            td = _parse_iso_date(p.get("date"))
            if td is None or not (hrow.cutoff_date < td) or td not in actuals_by_date:
                continue
            if td in best_point_by_target_date:
                continue
            act_v = actuals_by_date[td]
            pred_v = float(p.get("predicted_value") or 0.0)
            low_v = float(p["lower_bound"]) if isinstance(p.get("lower_bound"), (int, float)) else None
            high_v = float(p["upper_bound"]) if isinstance(p.get("upper_bound"), (int, float)) else None
            in_band = (low_v <= act_v <= high_v) if (low_v is not None and high_v is not None) else None
            step_val = int(p.get("step") or max(1, (td - hrow.cutoff_date).days))
            best_point_by_target_date[td] = LivePostCutoffPoint(
                target_date=td,
                cutoff_date=hrow.cutoff_date,
                step=min(30, max(1, step_val)),
                suite_run_id=hrow.suite_run_id,
                predicted_value=pred_v,
                lower_bound=low_v,
                upper_bound=high_v,
                actual_value=act_v,
                signed_error=round(act_v - pred_v, 4),
                abs_error=round(abs(act_v - pred_v), 4),
                within_interval=in_band,
            )

    live_points = sorted(best_point_by_target_date.values(), key=lambda x: x.target_date)
    matched_days = len(live_points)
    min_req_days = policy_row.min_live_sample_days
    sufficient_window = matched_days >= min_req_days

    live_mae: float | None = None
    live_rmse: float | None = None
    live_wape: float | None = None
    live_bias: float | None = None
    live_bias_pct: float | None = None
    live_cov: float | None = None
    deg_ratio: float | None = None

    if matched_days > 0:
        abs_arr = np.array([pt.abs_error for pt in live_points], dtype=float)
        sig_arr = np.array([pt.signed_error for pt in live_points], dtype=float)
        act_sum = float(sum(pt.actual_value for pt in live_points))
        live_mae = round(float(np.mean(abs_arr)), 4)
        live_rmse = round(float(np.sqrt(np.mean(sig_arr**2))), 4)
        live_bias = round(float(np.mean(sig_arr)), 4)
        if act_sum > 0:
            live_wape = round(float(np.sum(abs_arr) / act_sum), 6)
            live_bias_pct = round(float(np.sum(sig_arr) / act_sum), 6)
        cov_pts = [pt.within_interval for pt in live_points if pt.within_interval is not None]
        if cov_pts:
            live_cov = round(sum(1 for x in cov_pts if x) / len(cov_pts), 4)
        base_ref = ref_ho_wape or ref_cv_wape
        if live_wape is not None and base_ref is not None and base_ref > 0:
            deg_ratio = round(live_wape / base_ref, 4)

    drift_summary = (
        _compute_data_drift_summary(s_info, target_metric, horizon)
        if s_info is not None
        else None
    )
    dq_report = (
        _compute_dq_sensitivity_report(
            session,
            settings,
            active_manifest=active_manifest,
            s_info=s_info,
            target_metric=target_metric,
            horizon=horizon,
            champion_model_type_str=active_model_type,
        )
        if include_dq_sensitivity
        else None
    )

    # 4-Way Causal Health Classification (Freshness vs Source Change vs Sample Window vs Model Degradation/Bias)
    base_wape_ref = ref_ho_wape if ref_ho_wape is not None else ref_cv_wape
    is_wape_degraded = (
        sufficient_window
        and live_wape is not None
        and base_wape_ref is not None
        and live_wape >= max(base_wape_ref, 0.01) * policy_row.degradation_wape_ratio_threshold
        and (live_wape - base_wape_ref) >= policy_row.degradation_wape_delta_threshold
    )
    is_bias_drifted = (
        sufficient_window
        and live_bias_pct is not None
        and abs(live_bias_pct) >= policy_row.bias_alert_pct_threshold
    )

    if slot_meta is None or slot_meta.get("status") != "READY":
        health: MonitoringHealthStatus = "NOT_READY"
        headline = "Phạm vi đang chọn chưa có bản dự báo sẵn sàng"
        detail = "Chuỗi dữ liệu chưa đủ lịch sử tối thiểu hoặc đơn vị chưa xác minh kênh bán."
        action_vi = "Chọn phạm vi đủ điều kiện hoặc kiểm tra ánh xạ chi nhánh."
    elif freshness_status in ("HALTED_BATCH", "STALE"):
        health = "DATA_FRESHNESS_STALE"
        headline = (
            "Đợt nhập dữ liệu mới bị chặn kiểm định chất lượng"
            if freshness_status == "HALTED_BATCH"
            else "Dữ liệu bán hàng trễ hạn cập nhật theo ngưỡng cam kết"
        )
        detail = (
            "Hệ thống tách riêng sự cố độ mới/chất lượng nguồn dữ liệu, không quy kết nhầm thành suy giảm phương pháp dự báo."
        )
        action_vi = "Kiểm tra Chất lượng dữ liệu và Tiến trình đồng bộ trước khi đánh giá lại sai số dự báo."
    elif is_wape_degraded:
        health = "MODEL_DEGRADATION"
        headline = "Sai số thực tế sau ngày chốt vượt ngưỡng kiểm soát"
        detail = (
            f"Trên {matched_days} ngày phát sinh sau ngày chốt, tỷ lệ sai lệch thực tế tăng gấp {deg_ratio:.2f} lần so với mức tham chiếu."
            if deg_ratio is not None
            else f"Sai số thực tế trên {matched_days} ngày sau điểm chốt vượt ngưỡng cho phép."
        )
        action_vi = "Tạo phiên dự báo ứng viên mới trên dữ liệu cập nhật và đối chiếu công bằng trước khi phê duyệt."
    elif is_bias_drifted:
        health = "BIAS_DRIFT"
        direction_vi = (
            "thấp hơn thực tế" if (live_bias_pct or 0.0) > 0 else "cao hơn thực tế"
        )
        headline = f"Phát hiện độ chệch hệ thống (dự báo {direction_vi})"
        detail = f"Qua {matched_days} ngày thực tế sau điểm chốt, mức dự báo lệch một chiều vượt ngưỡng cảnh báo."
        action_vi = "Rà soát biến động nhu cầu mới phát sinh và huấn luyện bản ứng viên chờ xét duyệt."
    elif not source_aligned and not sufficient_window:
        health = "SOURCE_CHANGED"
        headline = "Phiên chụp dữ liệu bán hàng hoặc ánh xạ chi nhánh đã thay đổi"
        detail = (
            f"Nguồn dữ liệu hiện hành khác với thời điểm huấn luyện phiên đang chạy (mới có {matched_days}/{min_req_days} ngày sau điểm chốt)."
        )
        action_vi = "Huấn luyện phiên ứng viên mới để đồng bộ với phiên chụp dữ liệu hiện hành."
    elif not sufficient_window:
        health = "AWAITING_ACTUALS"
        headline = f"Chờ đủ cửa sổ thực tế sau ngày chốt ({matched_days}/{min_req_days} ngày)"
        detail = (
            "Bản dự báo đang khớp hoàn toàn với nguồn dữ liệu hiện hành; hệ thống cần tối thiểu "
            f"{min_req_days} ngày giao dịch thực tế phát sinh sau ngày chốt {model_cutoff_dt.isoformat() if model_cutoff_dt else ''} để kết luận độ lệch."
        )
        action_vi = "Tiếp tục theo dõi khi có đợt nhập bán hàng của các ngày tiếp theo."
    else:
        health = "HEALTHY"
        headline = "Chất lượng dự báo thực tế ổn định trong ngưỡng kiểm soát"
        detail = (
            f"Đã đối chiếu {matched_days} ngày thực tế phát sinh sau ngày chốt; sai số và độ chệch đều nằm trong biên độ an toàn."
        )
        action_vi = (
            "Có dữ liệu mới đã nhập; có thể tạo bản ứng viên định kỳ khi cần cập nhật ngày chốt."
            if not source_aligned
            else "Duy trì phiên dự báo chính thức hiện tại và lịch giám sát định kỳ."
        )

    session.commit()
    return ForecastMonitoringResponse(
        health_status=health,
        health_headline_vi=headline,
        health_detail_vi=detail,
        recommended_action_vi=action_vi,
        scope_type=scope_type,
        segment_key=seg_key,
        segment_label_vi=seg_label_vi,
        target_metric=target_metric,
        unit_code=unit_code,
        currency=currency,
        horizon=horizon,
        active_suite_run_id=active_row.suite_run_id,
        active_model_id=active_model_id,
        active_model_type=active_model_type,
        protocol_version=proto_ver,
        model_cutoff_date=model_cutoff_dt,
        trained_at=active_row.trained_at,
        active_snapshot_id=active_snap_id,
        active_snapshot_max_date=snap_max_date,
        source_aligned=source_aligned,
        freshness_status=freshness_status,
        freshness_lag_days=freshness_lag_days,
        pending_candidate_count=pending_candidates,
        min_required_live_days=min_req_days,
        matched_post_cutoff_days=matched_days,
        sufficient_live_window=sufficient_window,
        reference_cv_wape=ref_cv_wape,
        reference_holdout_wape=ref_ho_wape,
        reference_holdout_mae=ref_ho_mae,
        reference_coverage=ref_cov,
        live_wape=live_wape,
        live_mae=live_mae,
        live_rmse=live_rmse,
        live_signed_bias=live_bias,
        live_bias_pct=live_bias_pct,
        live_empirical_coverage=live_cov,
        wape_degradation_ratio=deg_ratio,
        live_comparison_points=live_points,
        data_drift=drift_summary,
        dq_sensitivity=dq_report,
        policy=policy_pub,
        data_classification=data_cls,
        is_demo=data_cls != "REAL_DATA",
    )
