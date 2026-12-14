from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil

import duckdb
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    GoldDatasetNotReadyError,
    LakehouseIntegrityError,
    LakehouseRetentionProtectedError,
    LakehouseSnapshotNotFoundError,
    LakehouseValidationError,
    LocationAccessDeniedError,
)
from app.data_pipeline.aggregation.gold import _verify_staged_gold_invariants
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import (
    ResolvedGoldSnapshot,
    compute_file_sha256,
    load_active_gold_snapshot,
    resolve_safe_lakehouse_path,
)
from app.data_pipeline.schemas import BronzeBatchMetadata, DataQualityReport, LineageRecord
import app.ml.repository as forecast_repository
from app.modules.analytics.repository import probe_operational_db_status
from app.modules.analytics.schemas import (
    CategoryBreakdownItem,
    RevenueTrendPoint,
    TopProductItem,
)
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.jobs.models import PlatformJob
from app.modules.lakehouse.dictionary import (
    DATASET_DICTIONARY,
    OPTIONAL_ADDITIVE_COLUMNS,
    CatalogLayer,
    DatasetDictionaryEntry,
)
from app.modules.lakehouse.models import (
    LakehouseGovernanceEvent,
    LakehouseRetentionPolicy,
)
from app.modules.lakehouse.schemas import (
    ActivateSnapshotRequest,
    ActivateSnapshotResponse,
    ApplyRetentionRequest,
    ApplyRetentionResponse,
    AsOfSummaryMetrics,
    CatalogColumnItem,
    CatalogDatasetItem,
    ForecastAlignmentStatus,
    GovernanceEventItem,
    LakehouseCatalogResponse,
    LakehouseLineageResponse,
    LineageEdgeItem,
    LineageNodeItem,
    LinkedMetricItem,
    RetentionCandidateItem,
    RetentionPlanResponse,
    RetentionPolicyPublic,
    SchemaCompatibilityStatus,
    SnapshotAsOfResponse,
    SnapshotComparisonDelta,
    SnapshotIntegrityStatus,
    SnapshotProtectionReason,
    SnapshotsListResponse,
    SnapshotSummaryItem,
    StorageArchitectureSummary,
    UpdateRetentionPolicyRequest,
)
from app.modules.metrics.registry import METRIC_DEFINITIONS, METRIC_REGISTRY_VERSION
from app.modules.organization.access import (
    UserLocationScope,
    resolve_user_location_scope_from_session,
)
from app.modules.products.models import Product
from app.modules.sales.models import SalesImportJob, SalesOrder, SalesPublishState
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.scenarios.models import WhatIfScenario

_SNAPSHOT_REF_RE = re.compile(
    r"^(snap_[a-zA-Z0-9_-]{4,60}|gold_[0-9]{8}T[0-9]{6,15}Z_[0-9a-f]{6,16})$"
)

_REQUIRED_GOLD_COLUMNS: dict[str, tuple[str, ...]] = {
    "daily_revenue": ("date", "revenue", "order_count", "quantity_sold"),
    "product_performance": (
        "product_id",
        "product_name",
        "category",
        "total_quantity_sold",
        "total_revenue",
        "order_count",
    ),
    "category_performance": (
        "category",
        "total_revenue",
        "total_quantity_sold",
        "order_count",
        "product_count",
        "revenue_share_pct",
    ),
    "sales_summary": (
        "period_start",
        "period_end",
        "total_revenue",
        "total_orders",
        "total_quantity_sold",
        "total_valid_records",
    ),
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _atomic_write_bytes(target: Path, payload: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(f".{target.name}.{secrets.token_hex(4)}.tmp")
    try:
        with tmp_path.open("wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def _advisory_lock_key(namespace: str) -> int:
    digest = hashlib.sha256(f"lakehouse_gov:{namespace}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], byteorder="big", signed=True)


def validate_snapshot_ref(raw_ref: str) -> str:
    """Validate snapshot_id or gold_run_id format, blocking path traversal before I/O."""
    if not isinstance(raw_ref, str):
        raise LakehouseValidationError("Mã phiên chụp không hợp lệ.")
    cleaned = raw_ref.strip()
    if not cleaned or "\x00" in cleaned or "/" in cleaned or "\\" in cleaned or ".." in cleaned:
        raise LakehouseValidationError("Mã phiên chụp chứa ký tự đường dẫn không được phép.")
    if not _SNAPSHOT_REF_RE.fullmatch(cleaned):
        raise LakehouseValidationError("Định dạng mã phiên chụp dữ liệu không hợp lệ.")
    return cleaned


def _namespace_matches(manifest: LineageRecord, active_namespace: str) -> bool:
    if manifest.source_namespace is None:
        return active_namespace == "default_retail"
    return manifest.source_namespace == active_namespace


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _load_bronze_batches(paths: PipelinePaths) -> list[BronzeBatchMetadata]:
    if not paths.bronze_index_path.is_file():
        return []
    try:
        raw_index = json.loads(paths.bronze_index_path.read_text(encoding="utf-8"))
        if not isinstance(raw_index, list):
            return []
        return [BronzeBatchMetadata.model_validate(item) for item in raw_index]
    except (OSError, ValueError, TypeError):
        return []


def _load_latest_quality_report(paths: PipelinePaths) -> DataQualityReport | None:
    if not paths.latest_quality_report_path.is_file():
        return None
    try:
        return DataQualityReport.model_validate_json(
            paths.latest_quality_report_path.read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return None


def _discover_namespace_manifests(
    paths: PipelinePaths,
    source_namespace: str,
) -> list[LineageRecord]:
    by_gold_run_id: dict[str, LineageRecord] = {}

    if paths.lineage_dir.is_dir():
        for entry in sorted(paths.lineage_dir.glob("*.json")):
            try:
                safe_file = resolve_safe_lakehouse_path(paths.metadata_dir, f"lineage/{entry.name}")
                manifest = LineageRecord.model_validate_json(
                    safe_file.read_text(encoding="utf-8")
                )
            except Exception:
                continue
            if _namespace_matches(manifest, source_namespace):
                by_gold_run_id[manifest.gold_run_id] = manifest

    if paths.published_gold_manifest_path.is_file():
        try:
            active_manifest = LineageRecord.model_validate_json(
                paths.published_gold_manifest_path.read_text(encoding="utf-8")
            )
            if _namespace_matches(active_manifest, source_namespace):
                by_gold_run_id.setdefault(active_manifest.gold_run_id, active_manifest)
        except Exception:
            pass

    items = list(by_gold_run_id.values())
    items.sort(
        key=lambda m: (
            int(m.snapshot_version or 0),
            _ensure_utc(m.published_at),
            m.gold_run_id,
        ),
        reverse=True,
    )
    return items


def resolve_manifest_snapshot(
    paths: PipelinePaths,
    manifest: LineageRecord,
    *,
    expected_namespace: str,
    verify_checksums: bool = True,
    verify_invariants: bool = False,
) -> ResolvedGoldSnapshot:
    """Resolve and strictly validate a historical or active LineageRecord inside lakehouse_dir."""
    if not _namespace_matches(manifest, expected_namespace):
        raise LakehouseIntegrityError(
            "Phiên chụp thuộc không gian nguồn khác, không được phép truy cập hoặc kích hoạt.",
            error_code="SNAPSHOT_NAMESPACE_MISMATCH",
        )
    if not manifest.gold_checks_passed:
        raise LakehouseIntegrityError(
            "Phiên chụp chưa vượt qua cổng kiểm tra toàn vẹn dữ liệu.",
            error_code="SNAPSHOT_CHECKS_NOT_PASSED",
        )

    version_dir: Path | None = None
    if manifest.manifest_version >= 2:
        if not manifest.gold_version_dir_relpath:
            raise LakehouseIntegrityError("Hồ sơ phiên bản thiếu đường dẫn thư mục lưu trữ.")
        try:
            version_dir = resolve_safe_lakehouse_path(
                paths.lakehouse_dir,
                manifest.gold_version_dir_relpath,
            )
            versions_root = paths.gold_versions_dir.resolve()
            version_dir.relative_to(versions_root)
        except (GoldDatasetNotReadyError, ValueError) as exc:
            raise LakehouseIntegrityError(
                "Đường dẫn thư mục phiên bản nằm ngoài vùng cho phép."
            ) from exc
        if not version_dir.is_dir():
            raise LakehouseIntegrityError("Thư mục lưu trữ của phiên chụp không tồn tại.")

    artifacts_by_name = {ds.dataset_name: ds for ds in manifest.datasets}

    def _resolve_ds(name: str, *, required: bool) -> Path | None:
        art = artifacts_by_name.get(name)
        if art is None or art.status != "PUBLISHED":
            if required:
                raise LakehouseIntegrityError(f"Thiếu bảng tổng hợp bắt buộc ({name}).")
            return None
        if not art.parquet_relpath:
            raise LakehouseIntegrityError(f"Thiếu đường dẫn lưu trữ cho bảng ({name}).")
        try:
            resolved = resolve_safe_lakehouse_path(paths.lakehouse_dir, art.parquet_relpath)
        except GoldDatasetNotReadyError as exc:
            raise LakehouseIntegrityError("Đường dẫn tệp dữ liệu vượt ngoài phạm vi kho.") from exc

        if version_dir is not None:
            try:
                resolved.relative_to(version_dir)
            except ValueError as exc:
                raise LakehouseIntegrityError(
                    "Tệp dữ liệu không nằm trong thư mục phiên bản đã khai báo."
                ) from exc

        if not resolved.is_file():
            raise LakehouseIntegrityError(f"Tệp dữ liệu của bảng ({name}) không tồn tại trên ổ đĩa.")

        required_cols = _REQUIRED_GOLD_COLUMNS.get(name, ())
        missing = [c for c in required_cols if c not in set(art.schema_columns)]
        if missing:
            raise LakehouseIntegrityError(
                f"Cấu trúc cột của bảng ({name}) thiếu trường bắt buộc."
            )

        if verify_checksums:
            if not art.sha256:
                raise LakehouseIntegrityError(f"Bảng ({name}) thiếu mã kiểm tra toàn vẹn.")
            if compute_file_sha256(resolved) != art.sha256:
                raise LakehouseIntegrityError(
                    "Mã kiểm tra toàn vẹn của tệp dữ liệu không khớp (phát hiện sai lệch tệp).",
                    error_code="SNAPSHOT_CHECKSUM_MISMATCH",
                )
        return resolved

    summary_p = _resolve_ds("sales_summary", required=True)
    daily_p = _resolve_ds("daily_revenue", required=True)
    product_p = _resolve_ds("product_performance", required=True)
    category_p = _resolve_ds("category_performance", required=False)
    forecast_p = _resolve_ds("forecasting_dataset", required=False)
    assert summary_p is not None and daily_p is not None and product_p is not None

    if verify_invariants and category_p is not None:
        conn = duckdb.connect(":memory:")
        try:
            _verify_staged_gold_invariants(
                conn,
                daily_p,
                product_p,
                category_p,
                summary_p,
            )
        except Exception as exc:
            raise LakehouseIntegrityError(
                "Đối chiếu tổng chéo giữa các bảng phân tích trong phiên chụp không khớp.",
                error_code="SNAPSHOT_INVARIANT_MISMATCH",
            ) from exc
        finally:
            conn.close()

    silver_rel = (
        manifest.silver_valid_parquet_relpath
        or f"silver/sales/batch={manifest.bronze_batch_id}/valid_sales.parquet"
    )
    silver_valid_p: Path | None = None
    try:
        cand = resolve_safe_lakehouse_path(paths.lakehouse_dir, silver_rel)
        if cand.is_file():
            silver_valid_p = cand
    except GoldDatasetNotReadyError:
        silver_valid_p = None

    silver_rej_p: Path | None = None
    if manifest.silver_rejected_parquet_relpath:
        try:
            cand_r = resolve_safe_lakehouse_path(
                paths.lakehouse_dir,
                manifest.silver_rejected_parquet_relpath,
            )
            if cand_r.is_file():
                silver_rej_p = cand_r
        except GoldDatasetNotReadyError:
            silver_rej_p = None

    return ResolvedGoldSnapshot(
        manifest=manifest,
        manifest_version=manifest.manifest_version,
        version_dir=version_dir,
        summary_parquet=summary_p,
        daily_parquet=daily_p,
        product_parquet=product_p,
        category_parquet=category_p,
        forecasting_parquet=forecast_p,
        silver_valid_parquet=silver_valid_p,
        silver_rejected_parquet=silver_rej_p,
    )


def _inspect_forecast_references(
    settings: Settings,
) -> tuple[ForecastAlignmentStatus, str | None, set[str], set[str]]:
    """Return (alignment_status, active_model_snapshot_id, referenced_snapshot_ids, referenced_gold_run_ids)."""
    ref_snap_ids: set[str] = set()
    ref_gold_ids: set[str] = set()
    primary_dir = settings.forecast_models_dir or forecast_repository.DEFAULT_MODELS_DIR
    candidate_dirs: list[Path] = [primary_dir]
    if primary_dir.is_dir():
        try:
            for child in sorted(primary_dir.iterdir()):
                if child.is_dir() and child.name != "runs" and (child / "active_model.json").is_file():
                    candidate_dirs.append(child)
        except OSError:
            pass

    active_model_snap_id: str | None = None
    for mdir in candidate_dirs:
        pointer = mdir / "active_model.json"
        if not pointer.is_file():
            continue
        extracted_sid: str | None = None
        try:
            repo_cand = forecast_repository.ForecastRepository(models_dir=mdir, settings=settings)
            meta = repo_cand._active_metadata()
            if meta is not None and isinstance(meta.source_identity, dict):
                sid = meta.source_identity.get("snapshot_id")
                gid = meta.source_identity.get("gold_run_id")
                if isinstance(sid, str) and sid:
                    ref_snap_ids.add(sid)
                    extracted_sid = sid
                if isinstance(gid, str) and gid:
                    ref_gold_ids.add(gid)
        except Exception:
            meta = None

        if extracted_sid is None:
            try:
                ptr_data = json.loads(pointer.read_text(encoding="utf-8"))
                model_id = str(ptr_data.get("active_model_id", "")).strip()
                if not model_id or "/" in model_id or "\\" in model_id or ".." in model_id:
                    continue
                meta_candidates = [
                    mdir / "runs" / model_id / f"{model_id}_metadata.json",
                    mdir / f"{model_id}_metadata.json",
                    mdir / model_id / "metadata.json",
                ]
                meta_path = next((p for p in meta_candidates if p.is_file()), None)
                if meta_path is None:
                    continue
                meta_json = json.loads(meta_path.read_text(encoding="utf-8"))
                src_ident = meta_json.get("source_identity")
                if isinstance(src_ident, dict):
                    sid = src_ident.get("snapshot_id")
                    gid = src_ident.get("gold_run_id")
                    if isinstance(sid, str) and sid:
                        ref_snap_ids.add(sid)
                        extracted_sid = sid
                    if isinstance(gid, str) and gid:
                        ref_gold_ids.add(gid)
            except Exception:
                continue

        if mdir == primary_dir and extracted_sid is not None:
            active_model_snap_id = extracted_sid

    alignment: ForecastAlignmentStatus = "NO_ACTIVE_MODEL"
    try:
        if (primary_dir / "active_model.json").is_file():
            repo = forecast_repository.ForecastRepository(
                models_dir=primary_dir,
                settings=settings,
            )
            f_status = repo.get_status()
            if f_status.status == "SOURCE_MISMATCH":
                alignment = "SOURCE_MISMATCH"
            elif f_status.status == "READY" or f_status.active_model_id is not None:
                alignment = "ALIGNED"
            if active_model_snap_id is None and ref_snap_ids:
                active_model_snap_id = sorted(ref_snap_ids)[0]
    except Exception:
        alignment = "NO_ACTIVE_MODEL"

    return alignment, active_model_snap_id, ref_snap_ids, ref_gold_ids


def _read_summary_totals(summary_parquet: Path) -> tuple[int | None, int | None, int | None]:
    if not summary_parquet.is_file():
        return None, None, None
    conn = duckdb.connect(":memory:")
    try:
        row = conn.execute(
            f"""
            SELECT total_revenue, total_orders, total_quantity_sold
            FROM read_parquet({_sql_literal(summary_parquet.as_posix())})
            LIMIT 1
            """
        ).fetchone()
        if row is None:
            return None, None, None
        return (
            int(row[0]) if row[0] is not None else None,
            int(row[1]) if row[1] is not None else None,
            int(row[2]) if row[2] is not None else None,
        )
    except Exception:
        return None, None, None
    finally:
        conn.close()


def get_or_create_retention_policy(
    session: Session,
    *,
    source_namespace: str,
) -> LakehouseRetentionPolicy:
    row = session.scalar(
        select(LakehouseRetentionPolicy).where(
            LakehouseRetentionPolicy.source_namespace == source_namespace
        )
    )
    if row is not None:
        return row
    row = LakehouseRetentionPolicy(
        public_id=_gen_id("lpol"),
        source_namespace=source_namespace,
        min_retain_versions=5,
        min_retain_days=30,
        keep_bronze_immutable=True,
    )
    session.add(row)
    session.flush()
    return row


def _policy_to_public(row: LakehouseRetentionPolicy) -> RetentionPolicyPublic:
    return RetentionPolicyPublic(
        policy_id=row.public_id,
        source_namespace=row.source_namespace,
        min_retain_versions=int(row.min_retain_versions),
        min_retain_days=int(row.min_retain_days),
        keep_bronze_immutable=True,
        notes=row.notes,
        updated_at=row.updated_at,
    )


def _gov_event_to_item(
    ev: LakehouseGovernanceEvent,
    *,
    actor_username: str | None,
) -> GovernanceEventItem:
    return GovernanceEventItem(
        event_id=ev.public_id,
        event_type=ev.event_type,  # type: ignore[arg-type]
        from_snapshot_id=ev.from_snapshot_id,
        to_snapshot_id=ev.to_snapshot_id,
        from_snapshot_version=ev.from_snapshot_version,
        to_snapshot_version=ev.to_snapshot_version,
        forecast_guard_status=ev.forecast_guard_status,  # type: ignore[arg-type]
        reason=ev.reason,
        actor_username=actor_username,
        created_at=ev.created_at,
    )


def _build_architecture_summary(
    *,
    settings: Settings,
    paths: PipelinePaths,
    source_namespace: str,
    default_classification: str,
    active_manifest: LineageRecord | None,
    bronze_count: int,
    snapshot_count: int,
) -> StorageArchitectureSummary:
    alignment, forecast_snap_id, _, _ = _inspect_forecast_references(settings)
    op_status = probe_operational_db_status(settings)
    return StorageArchitectureSummary(
        architecture_mode="LIGHTWEIGHT_LOCAL_LAKEHOUSE",
        iceberg_enabled=False,
        distributed_catalog_enabled=False,
        upgrade_target_code="LAKE-72",
        source_namespace=source_namespace,
        data_classification=(
            active_manifest.data_classification
            if active_manifest is not None
            else default_classification  # type: ignore[arg-type]
        ),
        currency=active_manifest.currency if active_manifest is not None else "VND",
        metric_registry_version=METRIC_REGISTRY_VERSION,
        operational_db_status=op_status,
        active_snapshot_id=(
            active_manifest.snapshot_id or active_manifest.gold_run_id
            if active_manifest is not None
            else None
        ),
        active_snapshot_version=(
            active_manifest.snapshot_version if active_manifest is not None else None
        ),
        active_gold_run_id=active_manifest.gold_run_id if active_manifest is not None else None,
        active_published_at=active_manifest.published_at if active_manifest is not None else None,
        forecast_alignment_status=alignment,
        active_forecast_snapshot_id=forecast_snap_id,
        bronze_batch_count=bronze_count,
        gold_snapshot_count=snapshot_count,
    )


def _collect_db_references(
    session: Session | None,
    *,
    source_namespace: str,
) -> tuple[set[str], set[str], bool, int | None, int | None]:
    """Return (pub_snap_ids, pub_gold_ids, has_running_jobs, sales_orders_cnt, products_cnt)."""
    pub_snap_ids: set[str] = set()
    pub_gold_ids: set[str] = set()
    has_running_jobs = False
    sales_orders_cnt: int | None = None
    products_cnt: int | None = None
    if session is None:
        return pub_snap_ids, pub_gold_ids, has_running_jobs, sales_orders_cnt, products_cnt

    states = session.scalars(
        select(SalesPublishState).where(SalesPublishState.source_namespace == source_namespace)
    ).all()
    for st in states:
        if st.published_snapshot_id:
            pub_snap_ids.add(st.published_snapshot_id)
        if st.published_gold_run_id:
            pub_gold_ids.add(st.published_gold_run_id)

    try:
        scenario_refs = session.execute(
            select(
                WhatIfScenario.pinned_snapshot_id,
                WhatIfScenario.pinned_gold_run_id,
            ).where(
                WhatIfScenario.source_namespace == source_namespace,
                WhatIfScenario.status == "ACTIVE",
            )
        ).all()
        for scen_snap_id, scen_gold_id in scenario_refs:
            if scen_snap_id:
                pub_snap_ids.add(scen_snap_id)
            if scen_gold_id:
                pub_gold_ids.add(scen_gold_id)
    except Exception:
        # Backward compatibility when running unit/migration suites prior to table 0024.
        pass

    try:
        from app.modules.recommendations.models import (
            DecisionOutcomeEvaluation,
            DecisionProposal,
        )

        dec_refs = session.execute(
            select(
                DecisionProposal.pinned_snapshot_id,
            ).where(
                DecisionProposal.source_namespace == source_namespace,
                DecisionProposal.status.in_(["DRAFT", "PENDING_APPROVAL", "APPROVED"]),
            )
        ).scalars().all()
        for dec_snap_id in dec_refs:
            if dec_snap_id:
                pub_snap_ids.add(dec_snap_id)

        out_refs = session.execute(
            select(
                DecisionOutcomeEvaluation.evaluated_snapshot_id,
            ).where(
                DecisionOutcomeEvaluation.source_namespace == source_namespace,
            )
        ).scalars().all()
        for out_snap_id in out_refs:
            if out_snap_id:
                pub_snap_ids.add(out_snap_id)
    except Exception:
        # Backward compatibility when running unit/migration suites prior to table 0025.
        pass

    try:
        from app.modules.replenishment.models import ReplenishmentPlan

        rep_refs = session.execute(
            select(
                ReplenishmentPlan.pinned_snapshot_id,
                ReplenishmentPlan.outcome_evaluated_snapshot_id,
            ).where(
                ReplenishmentPlan.source_namespace == source_namespace,
                ReplenishmentPlan.status.in_(["DRAFT", "PENDING_APPROVAL", "APPROVED"]),
            )
        ).all()
        for r_pin, r_out in rep_refs:
            if r_pin:
                pub_snap_ids.add(r_pin)
            if r_out:
                pub_snap_ids.add(r_out)
    except Exception:
        # Backward compatibility when running unit/migration suites prior to table 0030.
        pass

    try:
        from app.modules.experiments.models import CausalAnalysisRun, CausalExperiment

        exp_refs = session.execute(
            select(CausalExperiment.pinned_snapshot_id).where(
                CausalExperiment.source_namespace == source_namespace,
                CausalExperiment.status.in_(["DRAFT", "RUNNING", "COMPLETED"]),
            )
        ).scalars().all()
        for e_pin in exp_refs:
            if e_pin:
                pub_snap_ids.add(e_pin)

        crun_refs = session.execute(
            select(CausalAnalysisRun.evaluated_snapshot_id).where(
                CausalAnalysisRun.source_namespace == source_namespace,
            )
        ).scalars().all()
        for c_snap in crun_refs:
            if c_snap:
                pub_snap_ids.add(c_snap)
    except Exception:
        # Backward compatibility when running unit/migration suites prior to table 0034.
        pass

    try:
        from app.modules.simulation.models import SimulationStudy

        sim_refs = session.execute(
            select(
                SimulationStudy.pinned_snapshot_id,
                SimulationStudy.pinned_gold_run_id,
            ).where(
                SimulationStudy.source_namespace == source_namespace,
                SimulationStudy.status == "ACTIVE",
            )
        ).all()
        for s_snap, s_gold in sim_refs:
            if s_snap:
                pub_snap_ids.add(s_snap)
            if s_gold:
                pub_gold_ids.add(s_gold)
    except Exception:
        # Backward compatibility when running unit/migration suites prior to table 0036.
        pass

    try:
        from app.modules.audit.models import BackupRecoveryManifest

        bk_refs = session.execute(
            select(BackupRecoveryManifest.gold_snapshot_id).where(
                BackupRecoveryManifest.source_namespace == source_namespace,
                BackupRecoveryManifest.gold_snapshot_id.is_not(None),
            )
        ).scalars().all()
        for bk_snap in bk_refs:
            if bk_snap:
                pub_snap_ids.add(bk_snap)
    except Exception:
        # Backward compatibility prior to migration 0037.
        pass

    try:
        from app.modules.lakehouse.models import (
            LakehouseCompactionRun,
            LakehouseMigrationRun,
        )

        cmp_refs = session.execute(
            select(
                LakehouseCompactionRun.source_snapshot_id,
                LakehouseCompactionRun.source_gold_run_id,
            ).where(
                LakehouseCompactionRun.source_namespace == source_namespace,
                LakehouseCompactionRun.status == "SUCCEEDED",
            )
        ).all()
        for c_snap, c_gold in cmp_refs:
            if c_snap:
                pub_snap_ids.add(c_snap)
            if c_gold:
                pub_gold_ids.add(c_gold)

        mig_refs = session.execute(
            select(
                LakehouseMigrationRun.baseline_snapshot_id,
                LakehouseMigrationRun.target_snapshot_id,
            ).where(
                LakehouseMigrationRun.source_namespace == source_namespace,
                LakehouseMigrationRun.status == "SUCCEEDED",
            )
        ).all()
        for m_base, m_tgt in mig_refs:
            if m_base:
                pub_snap_ids.add(m_base)
            if m_tgt:
                pub_snap_ids.add(m_tgt)
    except Exception:
        # Backward compatibility prior to migration 0043.
        pass

    running_pjobs = int(
        session.scalar(
            select(func.count(PlatformJob.id)).where(
                PlatformJob.source_namespace == source_namespace,
                PlatformJob.status.in_(["QUEUED", "RUNNING"]),
            )
        )
        or 0
    )
    running_sjobs = int(
        session.scalar(
            select(func.count(SalesImportJob.id)).where(
                SalesImportJob.status.in_(["QUEUED", "RUNNING"])
            )
        )
        or 0
    )
    has_running_jobs = (running_pjobs + running_sjobs) > 0
    sales_orders_cnt = int(
        session.scalar(
            select(func.count(SalesOrder.id)).where(
                SalesOrder.source_namespace == source_namespace
            )
        )
        or 0
    )
    products_cnt = int(
        session.scalar(
            select(func.count(Product.id)).where(Product.source_namespace == source_namespace)
        )
        or 0
    )
    return pub_snap_ids, pub_gold_ids, has_running_jobs, sales_orders_cnt, products_cnt


def _compute_protection_reasons(
    manifest: LineageRecord,
    *,
    rank_idx: int,
    active_gold_run_id: str | None,
    ref_forecast_snap_ids: set[str],
    ref_forecast_gold_ids: set[str],
    pub_snap_ids: set[str],
    pub_gold_ids: set[str],
    has_running_jobs: bool,
    min_retain_versions: int,
    min_retain_days: int,
    now_utc: datetime,
) -> list[SnapshotProtectionReason]:
    reasons: list[SnapshotProtectionReason] = []
    snap_id = manifest.snapshot_id or manifest.gold_run_id
    if active_gold_run_id and manifest.gold_run_id == active_gold_run_id:
        reasons.append("ACTIVE_SNAPSHOT")
    if snap_id in ref_forecast_snap_ids or manifest.gold_run_id in ref_forecast_gold_ids:
        reasons.append("REFERENCED_BY_FORECAST")
    if snap_id in pub_snap_ids or manifest.gold_run_id in pub_gold_ids:
        reasons.append("REFERENCED_BY_PUBLISH_STATE")
    if has_running_jobs and rank_idx == 0:
        reasons.append("REFERENCED_BY_RUNNING_JOB")
    if rank_idx < min_retain_versions:
        reasons.append("WITHIN_MIN_VERSIONS_WINDOW")
    cutoff = now_utc - timedelta(days=min_retain_days)
    if _ensure_utc(manifest.published_at) >= cutoff:
        reasons.append("WITHIN_MIN_DAYS_WINDOW")
    return reasons


def _manifest_to_snapshot_summary(
    paths: PipelinePaths,
    manifest: LineageRecord,
    *,
    expected_namespace: str,
    active_gold_run_id: str | None,
    ref_forecast_snap_ids: set[str],
    ref_forecast_gold_ids: set[str],
    pub_snap_ids: set[str],
    pub_gold_ids: set[str],
    protection_reasons: list[SnapshotProtectionReason],
    verify_checksums: bool = False,
) -> SnapshotSummaryItem:
    snap_id = manifest.snapshot_id or manifest.gold_run_id
    integrity: SnapshotIntegrityStatus = "VERIFIED"
    total_rev: int | None = None
    total_ord: int | None = None
    total_qty: int | None = None
    can_activate = False

    try:
        resolved = resolve_manifest_snapshot(
            paths,
            manifest,
            expected_namespace=expected_namespace,
            verify_checksums=verify_checksums,
            verify_invariants=False,
        )
        total_rev, total_ord, total_qty = _read_summary_totals(resolved.summary_parquet)
        can_activate = (
            manifest.manifest_version >= 2
            and resolved.version_dir is not None
            and manifest.gold_run_id != active_gold_run_id
        )
    except LakehouseIntegrityError:
        integrity = "CORRUPT_OR_MISSING"
        can_activate = False

    pub_count = sum(1 for ds in manifest.datasets if ds.status == "PUBLISHED")
    return SnapshotSummaryItem(
        snapshot_id=snap_id,
        gold_run_id=manifest.gold_run_id,
        silver_run_id=manifest.silver_run_id,
        bronze_batch_id=manifest.bronze_batch_id,
        snapshot_version=int(manifest.snapshot_version or 1),
        manifest_version=int(manifest.manifest_version),
        source_namespace=manifest.source_namespace or expected_namespace,
        source_origin=manifest.source_origin,
        data_classification=manifest.data_classification,
        currency=manifest.currency,
        period_start=manifest.period_start,
        period_end=manifest.period_end,
        published_at=manifest.published_at,
        is_active=(manifest.gold_run_id == active_gold_run_id),
        is_referenced_by_forecast=(
            snap_id in ref_forecast_snap_ids or manifest.gold_run_id in ref_forecast_gold_ids
        ),
        is_referenced_by_publish_state=(
            snap_id in pub_snap_ids or manifest.gold_run_id in pub_gold_ids
        ),
        integrity_status=integrity,
        can_activate=can_activate,
        total_revenue=total_rev,
        total_orders=total_ord,
        total_quantity_sold=total_qty,
        published_dataset_count=pub_count,
        protection_reasons=protection_reasons,
    )


def get_lakehouse_catalog(
    session: Session | None,
    *,
    settings: Settings,
    query: str | None = None,
    layer: CatalogLayer | None = None,
) -> LakehouseCatalogResponse:
    profile = resolve_sales_source_profile(settings, None)
    paths = PipelinePaths.from_settings(settings)
    bronze_batches = _load_bronze_batches(paths)
    quality_report = _load_latest_quality_report(paths)
    manifests = _discover_namespace_manifests(paths, profile.source_namespace)

    active_snapshot: ResolvedGoldSnapshot | None = None
    active_manifest: LineageRecord | None = None
    try:
        cand_snap = load_active_gold_snapshot(paths, verify_checksums=False)
        if _namespace_matches(cand_snap.manifest, profile.source_namespace):
            active_snapshot = cand_snap
            active_manifest = cand_snap.manifest
    except GoldDatasetNotReadyError:
        active_snapshot = None

    _, _, _, sales_orders_cnt, products_cnt = _collect_db_references(
        session,
        source_namespace=profile.source_namespace,
    )

    arch = _build_architecture_summary(
        settings=settings,
        paths=paths,
        source_namespace=profile.source_namespace,
        default_classification=profile.data_classification,
        active_manifest=active_manifest,
        bronze_count=len(bronze_batches),
        snapshot_count=len(manifests),
    )

    gold_art_by_name = (
        {ds.dataset_name: ds for ds in active_manifest.datasets}
        if active_manifest is not None
        else {}
    )

    normalized_q = (query or "").strip().lower()
    if len(normalized_q) > 120:
        raise LakehouseValidationError("Từ khóa tìm kiếm danh mục không được vượt quá 120 ký tự.")

    all_items: list[CatalogDatasetItem] = []
    for entry in DATASET_DICTIONARY:
        item = _build_catalog_dataset_item(
            entry=entry,
            source_namespace=profile.source_namespace,
            active_manifest=active_manifest,
            active_snapshot=active_snapshot,
            gold_art_by_name=gold_art_by_name,
            bronze_batches=bronze_batches,
            quality_report=quality_report,
            sales_orders_cnt=sales_orders_cnt,
            products_cnt=products_cnt,
        )
        all_items.append(item)

    filtered: list[CatalogDatasetItem] = []
    for item in all_items:
        if layer is not None and item.layer != layer:
            continue
        if normalized_q:
            haystack = " ".join(
                [
                    item.dataset_id,
                    item.display_name,
                    item.business_description,
                    item.layer_label,
                    *(c.column_name for c in item.columns),
                    *(c.display_name for c in item.columns),
                    *(c.description for c in item.columns),
                    *(m.display_name for m in item.linked_metrics),
                ]
            ).lower()
            if normalized_q not in haystack:
                continue
        filtered.append(item)

    return LakehouseCatalogResponse(
        architecture=arch,
        query=query.strip() if query else "",
        layer_filter=layer,
        total_datasets=len(all_items),
        matched_datasets=len(filtered),
        items=filtered,
    )


def _build_catalog_dataset_item(
    *,
    entry: DatasetDictionaryEntry,
    source_namespace: str,
    active_manifest: LineageRecord | None,
    active_snapshot: ResolvedGoldSnapshot | None,
    gold_art_by_name: dict[str, object],
    bronze_batches: list[BronzeBatchMetadata],
    quality_report: DataQualityReport | None,
    sales_orders_cnt: int | None,
    products_cnt: int | None,
) -> CatalogDatasetItem:
    linked_metrics: list[LinkedMetricItem] = []
    for mid in entry.metric_ids:
        mdef = METRIC_DEFINITIONS.get(mid)  # type: ignore[arg-type]
        if mdef is not None:
            linked_metrics.append(
                LinkedMetricItem(
                    metric_id=mdef.metric_id,
                    version=mdef.version,
                    display_name=mdef.display_name,
                    unit=mdef.unit,
                )
            )

    actual_columns: list[str] | None = None
    row_count: int | None = None
    status = "NOT_READY"
    compat: SchemaCompatibilityStatus = "NOT_MATERIALIZED"
    checksum_verified = False
    updated_at: datetime | None = None
    snap_id = (
        active_manifest.snapshot_id or active_manifest.gold_run_id
        if active_manifest is not None
        else None
    )
    snap_ver = active_manifest.snapshot_version if active_manifest is not None else None

    if entry.layer == "OPERATIONAL":
        compat = "OPERATIONAL_TABLE"
        status = "ACTIVE"
        snap_id = None
        snap_ver = None
        if entry.dataset_id == "operational_sales_orders":
            row_count = sales_orders_cnt
        elif entry.dataset_id == "operational_products_inventory":
            row_count = products_cnt
        actual_columns = [c.column_name for c in entry.columns]
    elif entry.layer == "BRONZE":
        if bronze_batches:
            latest_b = bronze_batches[-1]
            status = "IMMUTABLE_STORED"
            compat = "COMPATIBLE"
            row_count = sum(b.input_row_count for b in bronze_batches)
            updated_at = latest_b.ingested_at
            checksum_verified = True
            actual_columns = [c.column_name for c in entry.columns]
    elif entry.layer == "SILVER":
        if entry.dataset_id == "silver_valid_sales":
            if active_snapshot is not None and active_snapshot.silver_valid_parquet is not None:
                status = "VALIDATED"
                row_count = quality_report.valid_row_count if quality_report else None
                updated_at = quality_report.checked_at if quality_report else (
                    active_manifest.published_at if active_manifest else None
                )
                actual_columns = _describe_parquet_cols_safe(active_snapshot.silver_valid_parquet)
                compat = "COMPATIBLE"
        elif entry.dataset_id == "silver_rejected_records":
            if quality_report is not None:
                status = "QUARANTINED_READY"
                row_count = quality_report.rejected_row_count
                updated_at = quality_report.checked_at
                actual_columns = [c.column_name for c in entry.columns]
                compat = "COMPATIBLE"
    elif entry.layer == "GOLD":
        art = gold_art_by_name.get(entry.dataset_id)
        if art is not None and active_manifest is not None:
            from app.data_pipeline.schemas import GoldDatasetArtifact

            assert isinstance(art, GoldDatasetArtifact)
            status = art.status
            row_count = art.row_count
            updated_at = active_manifest.published_at
            actual_columns = list(art.schema_columns)
            checksum_verified = bool(art.sha256)
            if art.status == "PUBLISHED":
                compat = "COMPATIBLE"
            else:
                compat = "NOT_MATERIALIZED"

    declared_names = [c.column_name for c in entry.columns]
    missing_cols: list[str] = []
    extra_cols: list[str] = []
    if actual_columns is not None and entry.layer in ("SILVER", "GOLD") and status in ("PUBLISHED", "VALIDATED"):
        actual_set = set(actual_columns)
        declared_set = set(declared_names)
        allowed_set = declared_set | set(OPTIONAL_ADDITIVE_COLUMNS.get(entry.dataset_id, ()))
        missing_cols = [c for c in declared_names if c not in actual_set]
        extra_cols = [c for c in actual_columns if c not in allowed_set]
        if missing_cols or extra_cols:
            compat = "SCHEMA_DRIFT_DETECTED"
        else:
            compat = "COMPATIBLE"

    col_items = [
        CatalogColumnItem(
            column_name=c.column_name,
            display_name=c.display_name,
            friendly_type=c.friendly_type,
            storage_type=c.storage_type,
            nullable=c.nullable,
            present_in_snapshot=(
                True if actual_columns is None else (c.column_name in set(actual_columns))
            ),
            description=c.description,
            transformation_rule=c.transformation_rule,
        )
        for c in entry.columns
    ]

    return CatalogDatasetItem(
        dataset_id=entry.dataset_id,
        layer=entry.layer,
        layer_label=entry.layer_label,
        display_name=entry.display_name,
        business_description=entry.business_description,
        grain_description=entry.grain_description,
        update_cadence_label=entry.update_cadence_label,
        source_namespace=source_namespace,
        snapshot_id=snap_id,
        snapshot_version=snap_ver,
        status=status,
        row_count=row_count,
        column_count=len(actual_columns) if actual_columns is not None else len(col_items),
        declared_column_count=len(col_items),
        schema_compatibility=compat,
        missing_columns=missing_cols,
        extra_columns=extra_cols,
        checksum_verified=checksum_verified,
        updated_at=updated_at,
        upstream_ids=list(entry.upstream_ids),
        downstream_ids=list(entry.downstream_ids),
        linked_metrics=linked_metrics,
        columns=col_items,
    )


def _describe_parquet_cols_safe(parquet_path: Path) -> list[str] | None:
    if not parquet_path.is_file():
        return None
    conn = duckdb.connect(":memory:")
    try:
        rows = conn.execute(
            f"DESCRIBE SELECT * FROM read_parquet({_sql_literal(parquet_path.as_posix())}, hive_partitioning=false)"
        ).fetchall()
        return [str(r[0]) for r in rows]
    except Exception:
        return None
    finally:
        conn.close()


def _find_manifest_by_ref(
    paths: PipelinePaths,
    *,
    source_namespace: str,
    snapshot_ref: str,
) -> LineageRecord:
    cleaned = validate_snapshot_ref(snapshot_ref)
    manifests = _discover_namespace_manifests(paths, source_namespace)
    for m in manifests:
        if m.gold_run_id == cleaned or m.snapshot_id == cleaned:
            return m

    # Check if file exists directly under another namespace so we return 409 namespace error instead of 404
    if paths.lineage_dir.is_dir():
        for entry in paths.lineage_dir.glob("*.json"):
            try:
                other = LineageRecord.model_validate_json(entry.read_text(encoding="utf-8"))
                if other.gold_run_id == cleaned or other.snapshot_id == cleaned:
                    raise LakehouseIntegrityError(
                        "Phiên chụp thuộc không gian nguồn khác, không được phép truy cập.",
                        error_code="SNAPSHOT_NAMESPACE_MISMATCH",
                    )
            except LakehouseIntegrityError:
                raise
            except Exception:
                continue

    raise LakehouseSnapshotNotFoundError()


def get_lakehouse_lineage(
    *,
    settings: Settings,
    snapshot_ref: str | None = None,
) -> LakehouseLineageResponse:
    profile = resolve_sales_source_profile(settings, None)
    paths = PipelinePaths.from_settings(settings)
    alignment, _, _, _ = _inspect_forecast_references(settings)
    quality = _load_latest_quality_report(paths)

    active_gold_run_id: str | None = None
    active_manifest: LineageRecord | None = None
    if paths.published_gold_manifest_path.is_file():
        try:
            cand = LineageRecord.model_validate_json(
                paths.published_gold_manifest_path.read_text(encoding="utf-8")
            )
            if _namespace_matches(cand, profile.source_namespace):
                active_manifest = cand
                active_gold_run_id = cand.gold_run_id
        except Exception:
            active_manifest = None

    target_manifest = (
        _find_manifest_by_ref(
            paths,
            source_namespace=profile.source_namespace,
            snapshot_ref=snapshot_ref,
        )
        if snapshot_ref
        else active_manifest
    )

    if target_manifest is None:
        return LakehouseLineageResponse(
            source_namespace=profile.source_namespace,
            data_classification=profile.data_classification,
            forecast_alignment_status=alignment,
            nodes=[],
            edges=[],
        )

    is_active = target_manifest.gold_run_id == active_gold_run_id
    ds_map = {ds.dataset_name: ds for ds in target_manifest.datasets}
    summary_rows = ds_map.get("sales_summary")
    daily_ds = ds_map.get("daily_revenue")
    product_ds = ds_map.get("product_performance")
    forecast_ds = ds_map.get("forecasting_dataset")

    valid_cnt = (
        quality.valid_row_count
        if quality and quality.silver_run_id == target_manifest.silver_run_id
        else None
    )
    rej_cnt = (
        quality.rejected_row_count
        if quality and quality.silver_run_id == target_manifest.silver_run_id
        else None
    )

    nodes: list[LineageNodeItem] = [
        LineageNodeItem(
            node_id="source_origin",
            stage="SOURCE",
            stage_label="Nguồn tiếp nhận",
            title="Sổ đơn hàng và tệp bán hàng xác thực",
            subtitle=f"Phạm vi nguồn: {target_manifest.source_namespace or profile.source_namespace}",
            status="READY",
            version_tag="Sổ đơn hàng" if target_manifest.source_origin == "postgresql_sales" else "Tệp bán hàng",
            target_href="/sales",
        ),
        LineageNodeItem(
            node_id="bronze_batch",
            stage="BRONZE",
            stage_label="Tiếp nhận nguyên bản",
            title="Gói lưu trữ gốc bất biến",
            subtitle=f"Mã kiểm tra: {target_manifest.source_checksum_sha256[:12]}",
            status="READY",
            version_tag="Bất biến",
            updated_at=target_manifest.published_at,
        ),
        LineageNodeItem(
            node_id="silver_validation",
            stage="SILVER",
            stage_label="Chuẩn hóa & kiểm định",
            title="Kiểm tra quy tắc & tách bản ghi cách ly",
            subtitle=(
                f"Hợp lệ: {valid_cnt} · Cách ly: {rej_cnt}"
                if valid_cnt is not None and rej_cnt is not None
                else "Đã đối chiếu quy tắc chất lượng"
            ),
            status="READY",
            version_tag="Đã kiểm định",
            record_count=valid_cnt,
            target_href="/data-quality",
        ),
        LineageNodeItem(
            node_id="gold_snapshot",
            stage="GOLD",
            stage_label="Tổng hợp phân tích",
            title=f"Phiên chụp #{target_manifest.snapshot_version or 1}",
            subtitle=(
                f"Mã phiên: {target_manifest.snapshot_id}"
                if target_manifest.snapshot_id
                else f"Phiên bản #{target_manifest.snapshot_version or 1}"
            ),
            status="READY" if is_active else "INACTIVE",
            version_tag=f"v{target_manifest.snapshot_version or 1}",
            record_count=(daily_ds.row_count if daily_ds else (summary_rows.row_count if summary_rows else 0)),
            updated_at=target_manifest.published_at,
        ),
        LineageNodeItem(
            node_id="consumer_metrics",
            stage="CONSUMER",
            stage_label="Khai thác số liệu",
            title="Tổng quan, Phân tích & Báo cáo",
            subtitle=(
                f"Bộ chỉ số dùng chung v{METRIC_REGISTRY_VERSION} · "
                f"{product_ds.row_count if product_ds else 0} mặt hàng"
            ),
            status="READY",
            version_tag=f"v{METRIC_REGISTRY_VERSION}",
            target_href="/dashboard",
        ),
        LineageNodeItem(
            node_id="consumer_forecast",
            stage="CONSUMER",
            stage_label="Dự báo doanh thu",
            title="Dự báo 7 ngày tiếp theo",
            subtitle=(
                "Đang khớp với phiên chụp hiện hành"
                if alignment == "ALIGNED" and is_active
                else (
                    "Cần huấn luyện lại do phiên chụp đã thay đổi"
                    if alignment == "SOURCE_MISMATCH"
                    else (
                        "Chuỗi lịch sử đủ điều kiện dự báo"
                        if forecast_ds and forecast_ds.status == "PUBLISHED"
                        else "Chưa có bản dự báo đang kích hoạt"
                    )
                )
            ),
            status=(
                "STALE"
                if alignment == "SOURCE_MISMATCH"
                else ("READY" if alignment == "ALIGNED" else "WARNING")
            ),
            target_href="/forecasting",
        ),
    ]

    edges = [
        LineageEdgeItem(
            from_node_id="source_origin",
            to_node_id="bronze_batch",
            relation_label="Sao lưu nguyên trạng kèm mã toàn vẹn",
        ),
        LineageEdgeItem(
            from_node_id="bronze_batch",
            to_node_id="silver_validation",
            relation_label="Kiểm tra ngày, số lượng, giá và trùng đơn",
        ),
        LineageEdgeItem(
            from_node_id="silver_validation",
            to_node_id="gold_snapshot",
            relation_label="Tổng hợp và kiểm tra đối chiếu chéo",
        ),
        LineageEdgeItem(
            from_node_id="gold_snapshot",
            to_node_id="consumer_metrics",
            relation_label="Cung cấp số liệu đồng nhất cùng một phiên chụp",
        ),
        LineageEdgeItem(
            from_node_id="gold_snapshot",
            to_node_id="consumer_forecast",
            relation_label="Neo danh tính nguồn chống lệch phiên bản",
        ),
    ]

    return LakehouseLineageResponse(
        source_namespace=profile.source_namespace,
        snapshot_id=target_manifest.snapshot_id or target_manifest.gold_run_id,
        snapshot_version=target_manifest.snapshot_version,
        gold_run_id=target_manifest.gold_run_id,
        silver_run_id=target_manifest.silver_run_id,
        bronze_batch_id=target_manifest.bronze_batch_id,
        data_classification=target_manifest.data_classification,
        period_start=target_manifest.period_start,
        period_end=target_manifest.period_end,
        published_at=target_manifest.published_at,
        is_active_snapshot=is_active,
        forecast_alignment_status=alignment,
        nodes=nodes,
        edges=edges,
    )


def list_snapshots(
    session: Session | None,
    *,
    settings: Settings,
) -> SnapshotsListResponse:
    profile = resolve_sales_source_profile(settings, None)
    paths = PipelinePaths.from_settings(settings)
    bronze_batches = _load_bronze_batches(paths)
    manifests = _discover_namespace_manifests(paths, profile.source_namespace)

    active_manifest: LineageRecord | None = None
    active_gold_run_id: str | None = None
    if paths.published_gold_manifest_path.is_file():
        try:
            cand = LineageRecord.model_validate_json(
                paths.published_gold_manifest_path.read_text(encoding="utf-8")
            )
            if _namespace_matches(cand, profile.source_namespace):
                active_manifest = cand
                active_gold_run_id = cand.gold_run_id
        except Exception:
            active_manifest = None

    _, _, ref_forecast_snap_ids, ref_forecast_gold_ids = _inspect_forecast_references(settings)
    pub_snap_ids, pub_gold_ids, has_running_jobs, _, _ = _collect_db_references(
        session,
        source_namespace=profile.source_namespace,
    )

    min_versions = 5
    min_days = 30
    if session is not None:
        pol = session.scalar(
            select(LakehouseRetentionPolicy).where(
                LakehouseRetentionPolicy.source_namespace == profile.source_namespace
            )
        )
        if pol is not None:
            min_versions = int(pol.min_retain_versions)
            min_days = int(pol.min_retain_days)

    now_utc = _utc_now()
    items: list[SnapshotSummaryItem] = []
    for idx, manifest in enumerate(manifests):
        reasons = _compute_protection_reasons(
            manifest,
            rank_idx=idx,
            active_gold_run_id=active_gold_run_id,
            ref_forecast_snap_ids=ref_forecast_snap_ids,
            ref_forecast_gold_ids=ref_forecast_gold_ids,
            pub_snap_ids=pub_snap_ids,
            pub_gold_ids=pub_gold_ids,
            has_running_jobs=has_running_jobs,
            min_retain_versions=min_versions,
            min_retain_days=min_days,
            now_utc=now_utc,
        )
        items.append(
            _manifest_to_snapshot_summary(
                paths,
                manifest,
                expected_namespace=profile.source_namespace,
                active_gold_run_id=active_gold_run_id,
                ref_forecast_snap_ids=ref_forecast_snap_ids,
                ref_forecast_gold_ids=ref_forecast_gold_ids,
                pub_snap_ids=pub_snap_ids,
                pub_gold_ids=pub_gold_ids,
                protection_reasons=reasons,
                verify_checksums=False,
            )
        )

    arch = _build_architecture_summary(
        settings=settings,
        paths=paths,
        source_namespace=profile.source_namespace,
        default_classification=profile.data_classification,
        active_manifest=active_manifest,
        bronze_count=len(bronze_batches),
        snapshot_count=len(items),
    )

    return SnapshotsListResponse(
        architecture=arch,
        active_snapshot_id=arch.active_snapshot_id,
        total=len(items),
        items=items,
    )


def query_snapshot_as_of(
    session: Session | None,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    snapshot_ref: str,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
    top_limit: int = 5,
    compare_with: str | None = None,
) -> SnapshotAsOfResponse:
    """Execute a consistent as-of time-travel query pinned to a single verified Gold snapshot."""
    if start_date is not None and end_date is not None and start_date > end_date:
        raise LakehouseValidationError("Từ ngày không được lớn hơn Đến ngày.")

    profile = resolve_sales_source_profile(settings, None)
    paths = PipelinePaths.from_settings(settings)

    scope = UserLocationScope(
        enforced=False,
        has_all_access=True,
        location_access_mode="ALL_LOCATIONS",
        allowed_location_ids=(),
        allowed_location_public_ids=(),
        allowed_location_names=(),
        allowed_inventory_location_names=(),
        allowed_sales_channels=None,
    )
    if session is not None:
        scope = resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=profile.source_namespace,
        )
        if scope.enforced and not scope.has_all_access and not scope.allowed_sales_channels:
            raise LocationAccessDeniedError(
                "Tài khoản phân quyền theo đơn vị chưa được gán kênh bán hàng để tra cứu phiên chụp."
            )

    manifest = _find_manifest_by_ref(
        paths,
        source_namespace=profile.source_namespace,
        snapshot_ref=snapshot_ref,
    )
    resolved = resolve_manifest_snapshot(
        paths,
        manifest,
        expected_namespace=profile.source_namespace,
        verify_checksums=True,
        verify_invariants=True,
    )

    summary, daily_trend, top_products, categories = _execute_pinned_snapshot_query(
        resolved,
        start_date=start_date,
        end_date=end_date,
        category=category.strip() if category and category.strip() else None,
        top_limit=top_limit,
        allowed_channels=scope.allowed_sales_channels if (scope.enforced and not scope.has_all_access) else None,
    )

    comparison_delta: SnapshotComparisonDelta | None = None
    if compare_with and compare_with.strip():
        comp_manifest = _find_manifest_by_ref(
            paths,
            source_namespace=profile.source_namespace,
            snapshot_ref=compare_with.strip(),
        )
        comp_resolved = resolve_manifest_snapshot(
            paths,
            comp_manifest,
            expected_namespace=profile.source_namespace,
            verify_checksums=True,
            verify_invariants=True,
        )
        comp_summary, _, _, _ = _execute_pinned_snapshot_query(
            comp_resolved,
            start_date=start_date,
            end_date=end_date,
            category=category.strip() if category and category.strip() else None,
            top_limit=1,
            allowed_channels=scope.allowed_sales_channels if (scope.enforced and not scope.has_all_access) else None,
        )
        comparison_delta = SnapshotComparisonDelta(
            compared_snapshot_id=comp_manifest.snapshot_id or comp_manifest.gold_run_id,
            compared_snapshot_version=int(comp_manifest.snapshot_version or 1),
            compared_published_at=comp_manifest.published_at,
            compared_total_revenue=comp_summary.total_revenue,
            compared_total_orders=comp_summary.total_orders,
            compared_total_quantity_sold=comp_summary.total_quantity_sold,
            revenue_delta=summary.total_revenue - comp_summary.total_revenue,
            orders_delta=summary.total_orders - comp_summary.total_orders,
            quantity_delta=summary.total_quantity_sold - comp_summary.total_quantity_sold,
        )

    active_gold_run_id: str | None = None
    if paths.published_gold_manifest_path.is_file():
        try:
            act = LineageRecord.model_validate_json(
                paths.published_gold_manifest_path.read_text(encoding="utf-8")
            )
            if _namespace_matches(act, profile.source_namespace):
                active_gold_run_id = act.gold_run_id
        except Exception:
            active_gold_run_id = None

    _, _, ref_f_snaps, ref_f_golds = _inspect_forecast_references(settings)
    pub_snaps, pub_golds, _, _, _ = _collect_db_references(
        session,
        source_namespace=profile.source_namespace,
    )
    snap_summary = _manifest_to_snapshot_summary(
        paths,
        manifest,
        expected_namespace=profile.source_namespace,
        active_gold_run_id=active_gold_run_id,
        ref_forecast_snap_ids=ref_f_snaps,
        ref_forecast_gold_ids=ref_f_golds,
        pub_snap_ids=pub_snaps,
        pub_gold_ids=pub_golds,
        protection_reasons=[],
        verify_checksums=False,
    )

    return SnapshotAsOfResponse(
        snapshot=snap_summary,
        applied_location_scope="SCOPED" if (scope.enforced and not scope.has_all_access) else "ALL_LOCATIONS",
        summary=summary,
        daily_trend=daily_trend,
        top_products=top_products,
        categories=categories,
        comparison=comparison_delta,
    )


def _execute_pinned_snapshot_query(
    snapshot: ResolvedGoldSnapshot,
    *,
    start_date: date | None,
    end_date: date | None,
    category: str | None,
    top_limit: int,
    allowed_channels: tuple[str, ...] | None,
) -> tuple[
    AsOfSummaryMetrics,
    list[RevenueTrendPoint],
    list[TopProductItem],
    list[CategoryBreakdownItem],
]:
    manifest = snapshot.manifest
    needs_silver = (
        start_date is not None
        or end_date is not None
        or category is not None
        or allowed_channels is not None
    )

    conn = duckdb.connect(":memory:")
    try:
        if needs_silver:
            if snapshot.silver_valid_parquet is None or not snapshot.silver_valid_parquet.is_file():
                raise LakehouseIntegrityError(
                    "Phiên chụp này không có bảng giao dịch chi tiết để lọc sâu theo ngày/ngành hàng/đơn vị."
                )
            s_lit = _sql_literal(snapshot.silver_valid_parquet.as_posix())
            where_clauses: list[str] = ["1=1"]
            params: list[object] = []
            if start_date is not None:
                where_clauses.append("order_date >= ?")
                params.append(start_date)
            if end_date is not None:
                where_clauses.append("order_date <= ?")
                params.append(end_date)
            if category is not None:
                where_clauses.append("LOWER(TRIM(CAST(category AS VARCHAR))) = LOWER(?)")
                params.append(category)
            if allowed_channels is not None:
                placeholders = ", ".join("?" for _ in allowed_channels)
                where_clauses.append(f"TRIM(CAST(channel AS VARCHAR)) IN ({placeholders})")
                params.extend(allowed_channels)

            where_sql = " AND ".join(where_clauses)
            sum_row = conn.execute(
                f"""
                SELECT
                    MIN(order_date),
                    MAX(order_date),
                    COALESCE(CAST(SUM(line_revenue) AS BIGINT), 0),
                    COALESCE(CAST(COUNT(DISTINCT order_id) AS BIGINT), 0),
                    COALESCE(CAST(SUM(quantity) AS BIGINT), 0),
                    COALESCE(CAST(COUNT(*) AS BIGINT), 0)
                FROM read_parquet({s_lit})
                WHERE {where_sql}
                """,
                params,
            ).fetchone()
            assert sum_row is not None
            p_start, p_end, rev, orders, qty, recs = sum_row
            rev_i, ord_i, qty_i, rec_i = int(rev), int(orders), int(qty), int(recs)
            aov = int(round(rev_i / ord_i)) if ord_i > 0 else None

            daily_rows = conn.execute(
                f"""
                SELECT
                    order_date AS date,
                    CAST(SUM(line_revenue) AS BIGINT) AS revenue,
                    CAST(COUNT(DISTINCT order_id) AS BIGINT) AS order_count,
                    CAST(SUM(quantity) AS BIGINT) AS quantity_sold
                FROM read_parquet({s_lit})
                WHERE {where_sql}
                GROUP BY order_date
                ORDER BY order_date ASC
                """,
                params,
            ).fetchall()

            prod_rows = conn.execute(
                f"""
                SELECT
                    product_id,
                    MAX(product_name) AS product_name,
                    MAX(category) AS category,
                    CAST(SUM(quantity) AS BIGINT) AS total_quantity_sold,
                    CAST(SUM(line_revenue) AS BIGINT) AS total_revenue,
                    CAST(COUNT(DISTINCT order_id) AS BIGINT) AS order_count
                FROM read_parquet({s_lit})
                WHERE {where_sql}
                GROUP BY product_id
                ORDER BY total_revenue DESC, total_quantity_sold DESC, product_name ASC
                LIMIT ?
                """,
                [*params, top_limit],
            ).fetchall()

            cat_rows = conn.execute(
                f"""
                SELECT
                    category,
                    CAST(SUM(line_revenue) AS BIGINT) AS total_revenue,
                    CAST(SUM(quantity) AS BIGINT) AS total_quantity_sold,
                    CAST(COUNT(DISTINCT order_id) AS BIGINT) AS order_count,
                    CAST(COUNT(DISTINCT product_id) AS BIGINT) AS product_count
                FROM read_parquet({s_lit})
                WHERE {where_sql}
                GROUP BY category
                ORDER BY total_revenue DESC, category ASC
                """,
                params,
            ).fetchall()

            categories = [
                CategoryBreakdownItem(
                    category=str(r[0]),
                    revenue=int(r[1]),
                    units_sold=int(r[2]),
                    orders_count=int(r[3]),
                    product_count=int(r[4]),
                    share_percent=(
                        round(int(r[1]) * 100.0 / rev_i, 2) if rev_i > 0 else 0.0
                    ),
                )
                for r in cat_rows
            ]
        else:
            sum_lit = _sql_literal(snapshot.summary_parquet.as_posix())
            d_lit = _sql_literal(snapshot.daily_parquet.as_posix())
            p_lit = _sql_literal(snapshot.product_parquet.as_posix())
            sum_row = conn.execute(
                f"""
                SELECT
                    period_start,
                    period_end,
                    total_revenue,
                    total_orders,
                    total_quantity_sold,
                    total_valid_records
                FROM read_parquet({sum_lit})
                LIMIT 1
                """
            ).fetchone()
            if sum_row is None:
                raise LakehouseIntegrityError("Bảng tổng hợp của phiên chụp rỗng.")
            p_start, p_end, rev, orders, qty, recs = sum_row
            rev_i, ord_i, qty_i, rec_i = int(rev), int(orders), int(qty), int(recs)
            aov = int(round(rev_i / ord_i)) if ord_i > 0 else None

            daily_rows = conn.execute(
                f"""
                SELECT date, revenue, order_count, quantity_sold
                FROM read_parquet({d_lit})
                ORDER BY date ASC
                """
            ).fetchall()

            prod_rows = conn.execute(
                f"""
                SELECT
                    product_id,
                    product_name,
                    category,
                    total_quantity_sold,
                    total_revenue,
                    order_count
                FROM read_parquet({p_lit})
                ORDER BY total_revenue DESC, total_quantity_sold DESC, product_name ASC
                LIMIT ?
                """,
                [top_limit],
            ).fetchall()

            categories = []
            if snapshot.category_parquet is not None and snapshot.category_parquet.is_file():
                c_lit = _sql_literal(snapshot.category_parquet.as_posix())
                c_rows = conn.execute(
                    f"""
                    SELECT
                        category,
                        total_revenue,
                        total_quantity_sold,
                        order_count,
                        product_count,
                        revenue_share_pct
                    FROM read_parquet({c_lit})
                    ORDER BY total_revenue DESC, category ASC
                    """
                ).fetchall()
                categories = [
                    CategoryBreakdownItem(
                        category=str(r[0]),
                        revenue=int(r[1]),
                        units_sold=int(r[2]),
                        orders_count=int(r[3]),
                        product_count=int(r[4]),
                        share_percent=float(r[5]),
                    )
                    for r in c_rows
                ]

        daily_trend = [
            RevenueTrendPoint(
                date=r[0],
                revenue=int(r[1]),
                orders_count=int(r[2]),
                units_sold=int(r[3]),
            )
            for r in daily_rows
        ]
        top_products = [
            TopProductItem(
                rank=idx + 1,
                product_id=str(r[0]),
                product_name=str(r[1]),
                category=str(r[2]),
                units_sold=int(r[3]),
                revenue=int(r[4]),
            )
            for idx, r in enumerate(prod_rows)
        ]
        summary = AsOfSummaryMetrics(
            period_start=p_start,
            period_end=p_end,
            total_revenue=rev_i,
            total_orders=ord_i,
            total_quantity_sold=qty_i,
            average_order_value=aov,
            total_valid_records=rec_i,
            currency=manifest.currency,
        )
        return summary, daily_trend, top_products, categories
    finally:
        conn.close()


def activate_snapshot(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    snapshot_ref: str,
    payload: ActivateSnapshotRequest,
    fail_before_db_commit_for_test: bool = False,
) -> ActivateSnapshotResponse:
    """Atomically promote or roll back active Gold snapshot with full validation & audit rollback."""
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError(
            "Thao tác chuyển đổi hoặc khôi phục phiên chụp yêu cầu quyền phạm vi toàn hệ thống."
        )

    reason_clean = payload.reason.strip()
    if len(reason_clean) < 4:
        raise LakehouseValidationError("Lý do chuyển đổi phiên chụp phải dài tối thiểu 4 ký tự.")

    paths = PipelinePaths.from_settings(settings)
    session.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": _advisory_lock_key(profile.source_namespace)},
    )

    target_manifest = _find_manifest_by_ref(
        paths,
        source_namespace=profile.source_namespace,
        snapshot_ref=snapshot_ref,
    )
    if target_manifest.manifest_version < 2 or not target_manifest.gold_version_dir_relpath:
        raise LakehouseIntegrityError(
            "Chỉ cho phép kích hoạt các phiên chụp có thư mục phiên bản bất biến độc lập."
        )

    # Full cryptographic SHA-256 + path containment + DuckDB cross-dataset invariant check BEFORE touching pointer
    resolved_target = resolve_manifest_snapshot(
        paths,
        target_manifest,
        expected_namespace=profile.source_namespace,
        verify_checksums=True,
        verify_invariants=True,
    )

    old_manifest_bytes: bytes | None = None
    prev_manifest: LineageRecord | None = None
    if paths.published_gold_manifest_path.is_file():
        old_manifest_bytes = paths.published_gold_manifest_path.read_bytes()
        try:
            cand = LineageRecord.model_validate_json(old_manifest_bytes.decode("utf-8"))
            if _namespace_matches(cand, profile.source_namespace):
                prev_manifest = cand
        except Exception:
            prev_manifest = None

    prev_snap_id = (
        prev_manifest.snapshot_id or prev_manifest.gold_run_id
        if prev_manifest is not None
        else None
    )
    prev_ver = int(prev_manifest.snapshot_version or 0) if prev_manifest is not None else 0
    target_snap_id = target_manifest.snapshot_id or target_manifest.gold_run_id
    target_ver = int(target_manifest.snapshot_version or 1)

    if (
        payload.expected_active_snapshot_id
        and payload.expected_active_snapshot_id.strip() != (prev_snap_id or "")
    ):
        raise LakehouseIntegrityError(
            "Phiên chụp đang hoạt động đã thay đổi bởi thao tác khác. Vui lòng làm mới trước khi thực hiện.",
            error_code="ACTIVE_SNAPSHOT_CHANGED",
        )

    if prev_manifest is not None and prev_manifest.gold_run_id == target_manifest.gold_run_id:
        raise LakehouseIntegrityError(
            "Phiên chụp này đang là phiên bản hoạt động hiện tại.",
            error_code="SNAPSHOT_ALREADY_ACTIVE",
        )

    # Read canonical lineage JSON bytes so formatting/fields stay byte-identical to original immutable lineage
    lineage_file = resolve_safe_lakehouse_path(
        paths.metadata_dir,
        f"lineage/{target_manifest.gold_run_id}.json",
    )
    new_manifest_bytes = (
        lineage_file.read_bytes()
        if lineage_file.is_file()
        else (resolved_target.manifest.model_dump_json(indent=2) + "\n").encode("utf-8")
    )

    is_rollback = prev_manifest is not None and target_ver < prev_ver
    event_type = "SNAPSHOT_ROLLED_BACK" if is_rollback else "SNAPSHOT_PROMOTED"
    action_label = "ROLLED_BACK" if is_rollback else "PROMOTED"

    manifest_swapped = False
    try:
        pub_state = session.scalar(
            select(SalesPublishState)
            .where(
                SalesPublishState.source_namespace == profile.source_namespace,
                SalesPublishState.currency == target_manifest.currency,
                SalesPublishState.data_classification == target_manifest.data_classification,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        now = _utc_now()
        if pub_state is not None:
            pub_state.published_gold_run_id = target_manifest.gold_run_id
            pub_state.published_snapshot_id = target_snap_id
            pub_state.published_version = max(int(pub_state.published_version), target_ver)
            pub_state.last_published_at = now
            pub_state.updated_at = now

        _atomic_write_bytes(paths.published_gold_manifest_path, new_manifest_bytes)
        manifest_swapped = True

        if fail_before_db_commit_for_test:
            raise RuntimeError("Simulated failure after pointer swap before DB commit")

        alignment, _, ref_f_snaps, ref_f_golds = _inspect_forecast_references(settings)

        gov_ev = LakehouseGovernanceEvent(
            public_id=_gen_id("lgov"),
            source_namespace=profile.source_namespace,
            event_type=event_type,
            from_snapshot_id=prev_snap_id,
            to_snapshot_id=target_snap_id,
            from_gold_run_id=prev_manifest.gold_run_id if prev_manifest else None,
            to_gold_run_id=target_manifest.gold_run_id,
            from_snapshot_version=prev_ver if prev_manifest else None,
            to_snapshot_version=target_ver,
            forecast_guard_status=alignment,
            reason=reason_clean,
            actor_user_id=current_user.id,
            created_at=now,
        )
        session.add(gov_ev)
        session.commit()
        session.refresh(gov_ev)
    except Exception:
        session.rollback()
        if manifest_swapped:
            if old_manifest_bytes is not None:
                _atomic_write_bytes(paths.published_gold_manifest_path, old_manifest_bytes)
            elif paths.published_gold_manifest_path.exists():
                paths.published_gold_manifest_path.unlink(missing_ok=True)
        raise

    pub_snaps, pub_golds, _, _, _ = _collect_db_references(
        session,
        source_namespace=profile.source_namespace,
    )
    active_item = _manifest_to_snapshot_summary(
        paths,
        target_manifest,
        expected_namespace=profile.source_namespace,
        active_gold_run_id=target_manifest.gold_run_id,
        ref_forecast_snap_ids=ref_f_snaps,
        ref_forecast_gold_ids=ref_f_golds,
        pub_snap_ids=pub_snaps,
        pub_gold_ids=pub_golds,
        protection_reasons=["ACTIVE_SNAPSHOT"],
        verify_checksums=False,
    )
    return ActivateSnapshotResponse(
        action=action_label,  # type: ignore[arg-type]
        active_snapshot=active_item,
        previous_snapshot_id=prev_snap_id,
        forecast_alignment_status=alignment,
        governance_event=_gov_event_to_item(gov_ev, actor_username=current_user.username),
    )


def get_retention_plan(
    session: Session,
    *,
    settings: Settings,
) -> RetentionPlanResponse:
    profile = resolve_sales_source_profile(settings, None)
    paths = PipelinePaths.from_settings(settings)
    policy = get_or_create_retention_policy(session, source_namespace=profile.source_namespace)
    session.commit()

    bronze_batches = _load_bronze_batches(paths)
    manifests = _discover_namespace_manifests(paths, profile.source_namespace)

    active_gold_run_id: str | None = None
    if paths.published_gold_manifest_path.is_file():
        try:
            act = LineageRecord.model_validate_json(
                paths.published_gold_manifest_path.read_text(encoding="utf-8")
            )
            if _namespace_matches(act, profile.source_namespace):
                active_gold_run_id = act.gold_run_id
        except Exception:
            active_gold_run_id = None

    _, _, ref_f_snaps, ref_f_golds = _inspect_forecast_references(settings)
    pub_snaps, pub_golds, has_running_jobs, _, _ = _collect_db_references(
        session,
        source_namespace=profile.source_namespace,
    )

    now_utc = _utc_now()
    candidates: list[RetentionCandidateItem] = []
    protected_cnt = 0
    eligible_cnt = 0
    for idx, m in enumerate(manifests):
        reasons = _compute_protection_reasons(
            m,
            rank_idx=idx,
            active_gold_run_id=active_gold_run_id,
            ref_forecast_snap_ids=ref_f_snaps,
            ref_forecast_gold_ids=ref_f_golds,
            pub_snap_ids=pub_snaps,
            pub_gold_ids=pub_golds,
            has_running_jobs=has_running_jobs,
            min_retain_versions=int(policy.min_retain_versions),
            min_retain_days=int(policy.min_retain_days),
            now_utc=now_utc,
        )
        is_prot = len(reasons) > 0
        if is_prot:
            protected_cnt += 1
        else:
            eligible_cnt += 1
        candidates.append(
            RetentionCandidateItem(
                snapshot_id=m.snapshot_id or m.gold_run_id,
                gold_run_id=m.gold_run_id,
                snapshot_version=int(m.snapshot_version or 1),
                published_at=m.published_at,
                status="PROTECTED" if is_prot else "ELIGIBLE_FOR_CLEANUP",
                protection_reasons=reasons,
            )
        )

    return RetentionPlanResponse(
        policy=_policy_to_public(policy),
        bronze_batches_protected_count=len(bronze_batches),
        total_snapshots=len(candidates),
        protected_snapshots_count=protected_cnt,
        eligible_cleanup_count=eligible_cnt,
        candidates=candidates,
    )


def update_retention_policy(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: UpdateRetentionPolicyRequest,
) -> RetentionPolicyPublic:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError(
            "Cập nhật chính sách bảo lưu kho dữ liệu yêu cầu quyền phạm vi toàn hệ thống."
        )

    session.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": _advisory_lock_key(profile.source_namespace)},
    )
    policy = get_or_create_retention_policy(session, source_namespace=profile.source_namespace)
    now = _utc_now()
    policy.min_retain_versions = int(payload.min_retain_versions)
    policy.min_retain_days = int(payload.min_retain_days)
    policy.keep_bronze_immutable = True
    policy.notes = payload.notes.strip() if payload.notes and payload.notes.strip() else None
    policy.updated_by_user_id = current_user.id
    policy.updated_at = now

    session.add(
        LakehouseGovernanceEvent(
            public_id=_gen_id("lgov"),
            source_namespace=profile.source_namespace,
            event_type="RETENTION_POLICY_UPDATED",
            reason=(
                policy.notes
                or f"Cập nhật giữ tối thiểu {policy.min_retain_versions} phiên bản và {policy.min_retain_days} ngày."
            ),
            summary_json=json.dumps(
                {
                    "min_retain_versions": policy.min_retain_versions,
                    "min_retain_days": policy.min_retain_days,
                    "keep_bronze_immutable": True,
                }
            ),
            actor_user_id=current_user.id,
            created_at=now,
        )
    )
    session.commit()
    session.refresh(policy)
    return _policy_to_public(policy)


def apply_retention_plan(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: ApplyRetentionRequest,
) -> ApplyRetentionResponse:
    """Execute dry-run or safe cleanup of strictly unreferenced Gold snapshots; NEVER touches Bronze or Silver."""
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError(
            "Thực thi dọn dẹp theo chính sách lưu giữ yêu cầu quyền phạm vi toàn hệ thống."
        )

    session.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": _advisory_lock_key(profile.source_namespace)},
    )
    plan = get_retention_plan(session, settings=settings)
    paths = PipelinePaths.from_settings(settings)
    manifests_by_gold = {
        m.gold_run_id: m for m in _discover_namespace_manifests(paths, profile.source_namespace)
    }

    removed_ids: list[str] = []
    if not payload.dry_run:
        for cand in plan.candidates:
            if cand.status != "ELIGIBLE_FOR_CLEANUP" or cand.protection_reasons:
                continue
            m = manifests_by_gold.get(cand.gold_run_id)
            if m is None:
                continue
            # Extra defense-in-depth fail-closed check
            if m.gold_version_dir_relpath:
                ver_dir = resolve_safe_lakehouse_path(paths.lakehouse_dir, m.gold_version_dir_relpath)
                ver_dir.relative_to(paths.gold_versions_dir.resolve())
                if ver_dir.is_dir():
                    shutil.rmtree(ver_dir)
            lin_file = resolve_safe_lakehouse_path(
                paths.metadata_dir,
                f"lineage/{m.gold_run_id}.json",
            )
            if lin_file.is_file():
                lin_file.unlink()
            removed_ids.append(cand.snapshot_id)
    else:
        removed_ids = [
            c.snapshot_id for c in plan.candidates if c.status == "ELIGIBLE_FOR_CLEANUP"
        ]

    now = _utc_now()
    gov_ev = LakehouseGovernanceEvent(
        public_id=_gen_id("lgov"),
        source_namespace=profile.source_namespace,
        event_type="RETENTION_DRY_RUN" if payload.dry_run else "RETENTION_CLEANUP_EXECUTED",
        summary_json=json.dumps(
            {
                "dry_run": payload.dry_run,
                "candidate_ids": removed_ids,
                "protected_count": plan.protected_snapshots_count,
                "bronze_untouched": True,
            }
        ),
        reason=payload.reason.strip(),
        actor_user_id=current_user.id,
        created_at=now,
    )
    session.add(gov_ev)
    session.commit()
    session.refresh(gov_ev)

    return ApplyRetentionResponse(
        dry_run=payload.dry_run,
        evaluated_count=plan.total_snapshots,
        protected_count=plan.protected_snapshots_count,
        removed_snapshot_ids=removed_ids,
        bronze_untouched=True,
        governance_event=_gov_event_to_item(gov_ev, actor_username=current_user.username),
    )


def assert_cannot_delete_protected_snapshot(
    session: Session,
    *,
    settings: Settings,
    snapshot_ref: str,
) -> None:
    """Explicit guard raising 409 SNAPSHOT_PROTECTED_IN_USE if caller targets a protected snapshot."""
    plan = get_retention_plan(session, settings=settings)
    cleaned = validate_snapshot_ref(snapshot_ref)
    for cand in plan.candidates:
        if cand.snapshot_id == cleaned or cand.gold_run_id == cleaned:
            if cand.status == "PROTECTED" or cand.protection_reasons:
                raise LakehouseRetentionProtectedError()
            return
    raise LakehouseSnapshotNotFoundError()


def list_governance_events(
    session: Session,
    *,
    settings: Settings,
    limit: int = 30,
) -> list[GovernanceEventItem]:
    profile = resolve_sales_source_profile(settings, None)
    rows = session.execute(
        select(LakehouseGovernanceEvent, AuthUser.username)
        .outerjoin(AuthUser, LakehouseGovernanceEvent.actor_user_id == AuthUser.id)
        .where(LakehouseGovernanceEvent.source_namespace == profile.source_namespace)
        .order_by(LakehouseGovernanceEvent.created_at.desc(), LakehouseGovernanceEvent.id.desc())
        .limit(max(1, min(limit, 100)))
    ).all()
    return [_gov_event_to_item(ev, actor_username=uname) for ev, uname in rows]
