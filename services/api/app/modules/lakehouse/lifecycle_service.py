"""Advanced Lakehouse Lifecycle Service (LAKE-72): pinned runtime probe, isolated targets,
multi-source versioned semantics, schema evolution compatibility, non-destructive partitioned
compaction, shadow-verify/staged-backfill/rollback, and live restore evidence."""

from __future__ import annotations

from datetime import date, datetime, timezone
import hashlib
import importlib.metadata
import importlib.util
import json
from pathlib import Path
import re
import secrets
import shutil
from typing import Any
from urllib.parse import urlparse

import duckdb
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import REPO_ROOT as _REPO_ROOT, Settings
from app.core.errors import (
    GoldDatasetNotReadyError,
    LakehouseIntegrityError,
    LakehouseSnapshotNotFoundError,
    LakehouseUpgradeNotProvisionedError,
    LakehouseValidationError,
    LocationAccessDeniedError,
)
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import (
    ResolvedGoldSnapshot,
    compute_file_sha256,
    load_active_gold_snapshot,
    resolve_safe_lakehouse_path,
)
from app.modules.audit.writer import record_central_audit_event_safe
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.lakehouse.dictionary import DATASET_DICTIONARY
from app.modules.lakehouse.models import (
    LakehouseCompactionRun,
    LakehouseGovernanceEvent,
    LakehouseMigrationRun,
    LakehouseSchemaEvolution,
    LakehouseSourceSemantics,
    LakehouseStorageTarget,
)
from app.modules.lakehouse.schemas import (
    CompactionRunItem,
    CreateSourceSemanticsRequest,
    DecideSchemaEvolutionRequest,
    LakehouseLifecycleWorkspaceResponse,
    LakehouseOverviewSummaryResponse,
    LakehouseRuntimeCompatibility,
    MigrationRunItem,
    PartitionHealthSummary,
    PartitionSliceSummary,
    ProposeSchemaEvolutionRequest,
    RestoreEvidenceSummary,
    RollbackMigrationRequest,
    RuntimeToolCompatibilityItem,
    SchemaColumnSpec,
    SchemaCompatResult,
    SchemaEvolutionItem,
    SourceSemanticsItem,
    StorageTargetItem,
    TriggerCompactionRequest,
    TriggerMigrationRequest,
    UpdateStorageTargetRequest,
)
from app.modules.lakehouse.service import (
    _advisory_lock_key,
    _build_architecture_summary,
    _discover_namespace_manifests,
    _load_bronze_batches,
    _namespace_matches,
    _sql_literal,
    get_retention_plan,
    resolve_manifest_snapshot,
)
from app.modules.metrics.registry import METRIC_REGISTRY_VERSION
from app.modules.organization.access import resolve_user_location_scope_from_session
from app.modules.sales.profiles import resolve_sales_source_profile

_SMALL_FILE_THRESHOLD_BYTES = 1_048_576
_FORBIDDEN_CANONICAL_PORTS = {3000, 8000, 5433, 20128}
_COMPAT_TYPE_GROUPS: dict[str, str] = {
    "INTEGER": "INT",
    "INT": "INT",
    "BIGINT": "INT",
    "DECIMAL": "NUMERIC",
    "NUMERIC": "NUMERIC",
    "DOUBLE": "FLOAT",
    "FLOAT": "FLOAT",
    "VARCHAR": "STRING",
    "TEXT": "STRING",
    "STRING": "STRING",
    "DATE": "DATE",
    "TIMESTAMP": "TIMESTAMP",
    "BOOLEAN": "BOOL",
    "BOOL": "BOOL",
}
_SAFE_URI_SCHEMES_CATALOG = {"http", "https"}
_SAFE_URI_SCHEMES_WAREHOUSE = {"s3", "s3a", "gcs", "abfs"}
_SAFE_PLAN_REF_RE = re.compile(r"^[A-Za-z0-9._:/-]{3,80}$")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _normalize_storage_type(raw: str) -> str:
    base = raw.strip().upper().split("(")[0].strip()
    return _COMPAT_TYPE_GROUPS.get(base, base)


def _is_widening_type_change(old_raw: str, new_raw: str) -> bool:
    o = old_raw.strip().upper().split("(")[0].strip()
    n = new_raw.strip().upper().split("(")[0].strip()
    if o == n:
        return True
    if o in ("INT", "INTEGER") and n == "BIGINT":
        return True
    if o == "FLOAT" and n == "DOUBLE":
        return True
    if o == "DATE" and n == "TIMESTAMP":
        return True
    return False


def _read_requirements_pins() -> dict[str, str]:
    req_path = _REPO_ROOT / "services" / "api" / "requirements.txt"
    pins: dict[str, str] = {}
    if not req_path.is_file():
        return pins
    for line in req_path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "==" not in s:
            continue
        pkg_raw, ver = s.split("==", 1)
        pkg_name = pkg_raw.split("[", 1)[0].strip().lower()
        pins[pkg_name] = ver.strip()
    return pins


def _installed_pkg_version(dist_name: str, import_name: str) -> tuple[bool, str | None]:
    if importlib.util.find_spec(import_name) is None:
        return False, None
    try:
        return True, importlib.metadata.version(dist_name)
    except importlib.metadata.PackageNotFoundError:
        return True, None


def probe_lakehouse_runtime_compatibility() -> LakehouseRuntimeCompatibility:
    """Inspect real installed Python packages, pinned requirements, and DuckDB extensions honestly."""
    pins = _read_requirements_pins()
    core_specs = [
        ("duckdb", "duckdb", "CORE_LOCAL", "Công cụ truy vấn và tổng hợp tệp phân tích cục bộ"),
        ("pyarrow", "pyarrow", "CORE_LOCAL", "Thư viện đọc/ghi định dạng cột nén tốc độ cao"),
        ("pandas", "pandas", "CORE_LOCAL", "Xử lý khung dữ liệu kiểm định và dự báo"),
        ("sqlalchemy", "sqlalchemy", "CORE_LOCAL", "Lớp kết nối sổ giao dịch và siêu dữ liệu vận hành"),
        ("psycopg", "psycopg", "CORE_LOCAL", "Trình điều khiển kết nối cơ sở dữ liệu vận hành"),
    ]
    optional_specs = [
        ("pyiceberg", "pyiceberg", "OPTIONAL_DISTRIBUTED", "0.8.1", "Trình điều khiển định dạng bảng phân tán (chỉ môi trường tách biệt)"),
        ("s3fs", "s3fs", "OPTIONAL_DISTRIBUTED", "2024.12.0", "Kết nối kho lưu trữ đối tượng tương thích S3/MinIO"),
        ("boto3", "boto3", "OPTIONAL_DISTRIBUTED", "1.35.99", "Bộ kết nối dịch vụ kho đối tượng chuẩn S3"),
    ]

    tools: list[RuntimeToolCompatibilityItem] = []
    all_core_ok = True
    for dist_name, imp_name, scope, note in core_specs:
        installed, ver = _installed_pkg_version(dist_name, imp_name)
        pinned = pins.get(dist_name.lower())
        pinned_ok = bool(installed and pinned and ver == pinned)
        if not installed:
            status = "NOT_INSTALLED"
            all_core_ok = False
        elif pinned and ver and ver != pinned:
            status = "VERSION_MISMATCH"
            all_core_ok = False
        else:
            status = "READY"
        tools.append(
            RuntimeToolCompatibilityItem(
                tool_name=dist_name,
                role_scope="CORE_LOCAL",
                installed=installed,
                installed_version=ver,
                pinned_version=pinned,
                version_pinned_ok=pinned_ok,
                status=status,
                notes=note,
            )
        )

    optional_installed_map: dict[str, bool] = {}
    for dist_name, imp_name, _scope, target_pin, note in optional_specs:
        installed, ver = _installed_pkg_version(dist_name, imp_name)
        optional_installed_map[dist_name] = installed
        tools.append(
            RuntimeToolCompatibilityItem(
                tool_name=dist_name,
                role_scope="OPTIONAL_DISTRIBUTED",
                installed=installed,
                installed_version=ver,
                pinned_version=target_pin,
                version_pinned_ok=(installed and ver == target_pin),
                status="READY" if installed else "NOT_INSTALLED",
                notes=note,
            )
        )

    ext_map: dict[str, bool] = {"parquet": False, "json": False, "iceberg": False, "httpfs": False}
    conn = duckdb.connect(":memory:")
    try:
        rows = conn.execute(
            "SELECT extension_name, installed FROM duckdb_extensions() "
            "WHERE extension_name IN ('parquet', 'json', 'iceberg', 'httpfs')"
        ).fetchall()
        for ext_name, ext_installed in rows:
            ext_map[str(ext_name)] = bool(ext_installed)
    except Exception:
        pass
    finally:
        conn.close()

    compose_blueprint = _REPO_ROOT / "infra" / "compose.lakehouse-iceberg.yml"
    iceberg_drivers_ready = bool(
        optional_installed_map.get("pyiceberg")
        and (optional_installed_map.get("s3fs") or optional_installed_map.get("boto3"))
        and ext_map.get("iceberg")
        and ext_map.get("httpfs")
    )

    return LakehouseRuntimeCompatibility(
        active_engine_mode="LIGHTWEIGHT_LOCAL_DUCKDB_PARQUET",
        iceberg_enabled=False,
        spark_enabled=False,
        streaming_enabled=False,
        distributed_catalog_enabled=False,
        object_store_deployed=False if not iceberg_drivers_ready else False,
        duckdb_extensions=ext_map,
        isolated_compose_blueprint_path="infra/compose.lakehouse-iceberg.yml",
        isolated_compose_present=compose_blueprint.is_file(),
        all_core_pins_ok=all_core_ok,
        tools=tools,
    )


def _compute_iceberg_missing_prerequisites(
    runtime: LakehouseRuntimeCompatibility,
    catalog_uri: str | None,
    warehouse_uri: str | None,
) -> list[str]:
    missing: list[str] = []
    tools_by_name = {t.tool_name: t for t in runtime.tools}
    if not tools_by_name.get("pyiceberg") or not tools_by_name["pyiceberg"].installed:
        missing.append("MISSING_DRIVER:pyiceberg==0.8.1")
    if not (
        (tools_by_name.get("s3fs") and tools_by_name["s3fs"].installed)
        or (tools_by_name.get("boto3") and tools_by_name["boto3"].installed)
    ):
        missing.append("MISSING_DRIVER:s3fs_or_boto3")
    if not runtime.duckdb_extensions.get("iceberg", False):
        missing.append("MISSING_DUCKDB_EXTENSION:iceberg")
    if not runtime.duckdb_extensions.get("httpfs", False):
        missing.append("MISSING_DUCKDB_EXTENSION:httpfs")
    if not catalog_uri:
        missing.append("MISSING_CONFIG:isolated_catalog_uri")
    if not warehouse_uri:
        missing.append("MISSING_CONFIG:isolated_warehouse_uri")
    missing.append("INFRA_NOT_PROVISIONED:isolated_catalog_and_object_store_not_verified_live")
    return missing


def _validate_isolated_uris(catalog_uri: str | None, warehouse_uri: str | None) -> tuple[str | None, str | None]:
    clean_cat = catalog_uri.strip() if catalog_uri and catalog_uri.strip() else None
    clean_wh = warehouse_uri.strip() if warehouse_uri and warehouse_uri.strip() else None

    if clean_cat is not None:
        if any(ch in clean_cat for ch in (" ", "\n", "\r", "\t", "@")):
            raise LakehouseValidationError("Địa chỉ danh mục tách biệt không được chứa khoảng trắng hoặc thông tin đăng nhập.")
        parsed = urlparse(clean_cat)
        if parsed.scheme.lower() not in _SAFE_URI_SCHEMES_CATALOG or not parsed.hostname:
            raise LakehouseValidationError("Địa chỉ danh mục tách biệt phải dùng giao thức http/https hợp lệ.")
        if parsed.port in _FORBIDDEN_CANONICAL_PORTS:
            raise LakehouseValidationError("Địa chỉ danh mục tách biệt không được dùng chung cổng dịch vụ chính.")

    if clean_wh is not None:
        if any(ch in clean_wh for ch in (" ", "\n", "\r", "\t", "@", "..")):
            raise LakehouseValidationError("Đường dẫn kho đối tượng chứa ký tự hoặc thông tin không hợp lệ.")
        parsed_wh = urlparse(clean_wh)
        if parsed_wh.scheme.lower() not in _SAFE_URI_SCHEMES_WAREHOUSE or not parsed_wh.netloc:
            raise LakehouseValidationError("Đường dẫn kho đối tượng tách biệt phải có dạng s3://<bucket>/<prefix>.")

    return clean_cat, clean_wh


def _require_full_org_scope(session: Session, *, current_user: AuthUserPublic, source_namespace: str) -> None:
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=source_namespace,
    )
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError(
            "Thao tác quản trị vòng đời kho dữ liệu yêu cầu quyền phạm vi toàn hệ thống."
        )


def _lookup_usernames(session: Session, user_ids: set[int]) -> dict[int, str]:
    if not user_ids:
        return {}
    rows = session.execute(
        select(AuthUser.id, AuthUser.username).where(AuthUser.id.in_(sorted(user_ids)))
    ).all()
    return {int(uid): str(uname) for uid, uname in rows}


def _collect_linked_connectors_and_contracts(
    session: Session,
    *,
    source_namespace: str,
) -> tuple[list[str], dict[str, int]]:
    connectors: set[str] = {"CSV_MANUAL"}
    try:
        from app.modules.sources.models import DataSource

        rows = session.execute(
            select(DataSource.connector_type).where(
                DataSource.source_namespace == source_namespace,
                DataSource.status != "ARCHIVED",
            )
        ).scalars().all()
        for ct in rows:
            if ct:
                connectors.add(str(ct))
    except Exception:
        pass

    contracts: dict[str, int] = {}
    try:
        from app.modules.quality.models import DataContractVersion

        c_rows = session.execute(
            select(DataContractVersion.dataset_id, DataContractVersion.version_number).where(
                DataContractVersion.source_namespace == source_namespace,
                DataContractVersion.status == "ACTIVE",
            )
        ).all()
        for ds_id, ver in c_rows:
            contracts[str(ds_id)] = int(ver)
    except Exception:
        pass

    return sorted(connectors), contracts


def _ensure_bootstrap_targets_and_semantics(
    session: Session,
    *,
    source_namespace: str,
    runtime: LakehouseRuntimeCompatibility,
    commit: bool = False,
) -> tuple[list[LakehouseStorageTarget], LakehouseSourceSemantics]:
    existing_targets = session.scalars(
        select(LakehouseStorageTarget)
        .where(LakehouseStorageTarget.source_namespace == source_namespace)
        .order_by(LakehouseStorageTarget.id.asc())
    ).all()
    by_code = {t.target_code: t for t in existing_targets}
    changed = False
    pinned_local = {
        t.tool_name: t.installed_version or (t.pinned_version or "unknown")
        for t in runtime.tools
        if t.role_scope == "CORE_LOCAL"
    }
    pinned_iceberg = {
        "duckdb": pinned_local.get("duckdb", "1.1.3"),
        "pyarrow": pinned_local.get("pyarrow", "18.1.0"),
        "pyiceberg": "0.8.1",
        "s3fs": "2024.12.0",
        "iceberg_rest_image": "tabulario/iceberg-rest:1.6.0",
        "minio_image": "minio/minio:RELEASE.2025-02-28T09-55-16Z",
    }

    if "LOCAL_DUCKDB_PARQUET" not in by_code:
        local_t = LakehouseStorageTarget(
            public_id=_gen_id("ltgt"),
            source_namespace=source_namespace,
            target_code="LOCAL_DUCKDB_PARQUET",
            display_name="Kho phân tích cục bộ (chế độ vận hành chính)",
            environment_scope="LOCAL_CANONICAL",
            table_format="PARQUET_VERSIONED_V2",
            catalog_type="LOCAL_FILE_MANIFEST",
            catalog_uri=None,
            warehouse_uri=None,
            provisioning_status="ACTIVE_LOCAL",
            is_active=True,
            pinned_versions_json=json.dumps(pinned_local, ensure_ascii=False),
        )
        session.add(local_t)
        changed = True

    if "ISOLATED_ICEBERG_REST_S3" not in by_code:
        missing = _compute_iceberg_missing_prerequisites(runtime, None, None)
        ice_t = LakehouseStorageTarget(
            public_id=_gen_id("ltgt"),
            source_namespace=source_namespace,
            target_code="ISOLATED_ICEBERG_REST_S3",
            display_name="Đích nâng cấp bảng phân tán & kho đối tượng tách biệt",
            environment_scope="ISOLATED_STAGING",
            table_format="APACHE_ICEBERG_V2",
            catalog_type="ICEBERG_REST_CATALOG",
            catalog_uri=None,
            warehouse_uri=None,
            provisioning_status="NOT_PROVISIONED",
            is_active=False,
            pinned_versions_json=json.dumps(pinned_iceberg, ensure_ascii=False),
            last_preflight_summary_json=json.dumps(
                {"missing_prerequisites": missing}, ensure_ascii=False
            ),
        )
        session.add(ice_t)
        changed = True

    active_sem = session.scalar(
        select(LakehouseSourceSemantics).where(
            LakehouseSourceSemantics.source_namespace == source_namespace,
            LakehouseSourceSemantics.status == "ACTIVE",
        )
    )
    if active_sem is None:
        connectors, contracts = _collect_linked_connectors_and_contracts(
            session, source_namespace=source_namespace
        )
        active_sem = LakehouseSourceSemantics(
            public_id=_gen_id("lsem"),
            source_namespace=source_namespace,
            semantics_version=1,
            status="ACTIVE",
            dedup_strategy="STRICT_REJECT_DUPLICATE",
            cancellation_policy="EXCLUDE_CANCELLED",
            currency_policy="SINGLE_CURRENCY_VND",
            late_arrival_mode="WATERMARK_QUARANTINE",
            metric_registry_version=METRIC_REGISTRY_VERSION,
            supported_connector_types_json=json.dumps(connectors, ensure_ascii=False),
            linked_contract_versions_json=json.dumps(contracts, ensure_ascii=False),
            change_summary="Khởi tạo hợp đồng ngữ nghĩa chuẩn đồng bộ với bộ chỉ số dùng chung",
        )
        session.add(active_sem)
        changed = True

    if changed:
        session.flush()
        if commit:
            session.commit()

    targets = list(
        session.scalars(
            select(LakehouseStorageTarget)
            .where(LakehouseStorageTarget.source_namespace == source_namespace)
            .order_by(LakehouseStorageTarget.is_active.desc(), LakehouseStorageTarget.id.asc())
        ).all()
    )
    return targets, active_sem


def _target_to_item(row: LakehouseStorageTarget, runtime: LakehouseRuntimeCompatibility) -> StorageTargetItem:
    try:
        pinned = json.loads(row.pinned_versions_json or "{}")
        if not isinstance(pinned, dict):
            pinned = {}
    except Exception:
        pinned = {}
    missing: list[str] = []
    if row.target_code == "ISOLATED_ICEBERG_REST_S3":
        missing = _compute_iceberg_missing_prerequisites(runtime, row.catalog_uri, row.warehouse_uri)
    return StorageTargetItem(
        target_id=row.public_id,
        source_namespace=row.source_namespace,
        target_code=row.target_code,  # type: ignore[arg-type]
        display_name=row.display_name,
        environment_scope=row.environment_scope,  # type: ignore[arg-type]
        table_format=row.table_format,  # type: ignore[arg-type]
        catalog_type=row.catalog_type,  # type: ignore[arg-type]
        catalog_uri=row.catalog_uri,
        warehouse_uri=row.warehouse_uri,
        provisioning_status=row.provisioning_status,  # type: ignore[arg-type]
        is_active=bool(row.is_active),
        pinned_versions={str(k): str(v) for k, v in pinned.items()},
        last_preflight_at=row.last_preflight_at,
        missing_prerequisites=missing,
        updated_at=row.updated_at,
    )


def _semantics_to_item(
    row: LakehouseSourceSemantics,
    usernames: dict[int, str],
) -> SourceSemanticsItem:
    try:
        connectors = json.loads(row.supported_connector_types_json or "[]")
        if not isinstance(connectors, list):
            connectors = []
    except Exception:
        connectors = []
    try:
        contracts = json.loads(row.linked_contract_versions_json or "{}")
        if not isinstance(contracts, dict):
            contracts = {}
    except Exception:
        contracts = {}
    return SourceSemanticsItem(
        semantics_id=row.public_id,
        source_namespace=row.source_namespace,
        semantics_version=int(row.semantics_version),
        status=row.status,  # type: ignore[arg-type]
        dedup_strategy=row.dedup_strategy,  # type: ignore[arg-type]
        cancellation_policy=row.cancellation_policy,  # type: ignore[arg-type]
        currency_policy=row.currency_policy,  # type: ignore[arg-type]
        late_arrival_mode=row.late_arrival_mode,  # type: ignore[arg-type]
        metric_registry_version=row.metric_registry_version,
        supported_connector_types=[str(x) for x in connectors],
        linked_contract_versions={str(k): int(v) for k, v in contracts.items()},
        change_summary=row.change_summary,
        actor_username=usernames.get(int(row.actor_user_id)) if row.actor_user_id else None,
        created_at=row.created_at,
    )


def _evolution_to_item(
    row: LakehouseSchemaEvolution,
    usernames: dict[int, str],
) -> SchemaEvolutionItem:
    try:
        diff = json.loads(row.diff_json or "{}")
        if not isinstance(diff, dict):
            diff = {}
    except Exception:
        diff = {}
    return SchemaEvolutionItem(
        evolution_id=row.public_id,
        source_namespace=row.source_namespace,
        dataset_id=row.dataset_id,
        evolution_version=int(row.evolution_version),
        compatibility_mode=row.compatibility_mode,  # type: ignore[arg-type]
        compatibility_result=row.compatibility_result,  # type: ignore[arg-type]
        status=row.status,  # type: ignore[arg-type]
        added_columns=[str(c) for c in diff.get("added_columns", [])],
        removed_columns=[str(c) for c in diff.get("removed_columns", [])],
        type_changes=[str(c) for c in diff.get("type_changes", [])],
        nullability_tightened=[str(c) for c in diff.get("nullability_tightened", [])],
        change_summary=row.change_summary,
        migration_plan_ref=row.migration_plan_ref,
        proposed_by_username=usernames.get(int(row.proposed_by_user_id)) if row.proposed_by_user_id else None,
        reviewed_by_username=usernames.get(int(row.reviewed_by_user_id)) if row.reviewed_by_user_id else None,
        review_note=row.review_note,
        created_at=row.created_at,
        reviewed_at=row.reviewed_at,
    )


def _compaction_to_item(
    row: LakehouseCompactionRun,
    usernames: dict[int, str],
) -> CompactionRunItem:
    return CompactionRunItem(
        compaction_id=row.public_id,
        source_namespace=row.source_namespace,
        source_snapshot_id=row.source_snapshot_id,
        source_gold_run_id=row.source_gold_run_id,
        partition_granularity=row.partition_granularity,  # type: ignore[arg-type]
        compression_codec=row.compression_codec,  # type: ignore[arg-type]
        dry_run=bool(row.dry_run),
        status=row.status,  # type: ignore[arg-type]
        files_before=int(row.files_before),
        files_after=int(row.files_after),
        bytes_before=int(row.bytes_before),
        bytes_after=int(row.bytes_after),
        partitions_written=int(row.partitions_written),
        rows_verified=int(row.rows_verified),
        revenue_verified=int(row.revenue_verified),
        canonical_untouched=True,
        manifest_sha256=row.manifest_sha256,
        reason=row.reason,
        actor_username=usernames.get(int(row.actor_user_id)) if row.actor_user_id else None,
        created_at=row.created_at,
    )


def _migration_to_item(
    row: LakehouseMigrationRun,
    usernames: dict[int, str],
) -> MigrationRunItem:
    try:
        summary = json.loads(row.summary_json or "{}")
        if not isinstance(summary, dict):
            summary = {}
    except Exception:
        summary = {}
    return MigrationRunItem(
        migration_id=row.public_id,
        source_namespace=row.source_namespace,
        target_code=row.target_code,  # type: ignore[arg-type]
        operation_type=row.operation_type,  # type: ignore[arg-type]
        status=row.status,  # type: ignore[arg-type]
        dry_run=bool(row.dry_run),
        baseline_snapshot_id=row.baseline_snapshot_id,
        target_snapshot_id=row.target_snapshot_id,
        backfill_start_date=row.backfill_start_date,
        backfill_end_date=row.backfill_end_date,
        parity_verified=bool(row.parity_verified),
        duckdb_local_compatible=bool(row.duckdb_local_compatible),
        checksum_sha256=row.checksum_sha256,
        missing_prerequisites=[str(x) for x in summary.get("missing_prerequisites", [])],
        summary_notes=str(summary["note"]) if summary.get("note") else None,
        reason=row.reason,
        rolled_back_at=row.rolled_back_at,
        actor_username=usernames.get(int(row.actor_user_id)) if row.actor_user_id else None,
        created_at=row.created_at,
    )


def inspect_partition_health(
    paths: PipelinePaths,
    active_snapshot: ResolvedGoldSnapshot | None,
) -> PartitionHealthSummary:
    """Inspect real on-disk Parquet sizes, small-file count, and logical month partitions."""
    silver_files = 0
    silver_bytes = 0
    small_files = 0
    if paths.silver_sales_dir.is_dir():
        for p in paths.silver_sales_dir.rglob("*.parquet"):
            if p.is_file():
                sz = p.stat().st_size
                silver_files += 1
                silver_bytes += sz
                if sz < _SMALL_FILE_THRESHOLD_BYTES:
                    small_files += 1

    gold_ver_dirs = 0
    gold_bytes = 0
    if paths.gold_versions_dir.is_dir():
        for child in paths.gold_versions_dir.iterdir():
            if child.is_dir():
                gold_ver_dirs += 1
                for p in child.rglob("*.parquet"):
                    if p.is_file():
                        sz = p.stat().st_size
                        gold_bytes += sz
                        if sz < _SMALL_FILE_THRESHOLD_BYTES:
                            small_files += 1

    compacted_root = paths.lakehouse_dir / "silver" / "compacted"
    compacted_runs = 0
    if compacted_root.is_dir():
        compacted_runs = sum(1 for d in compacted_root.iterdir() if d.is_dir())

    slices: list[PartitionSliceSummary] = []
    snap_id = None
    if active_snapshot is not None:
        snap_id = active_snapshot.manifest.snapshot_id or active_snapshot.manifest.gold_run_id
        if active_snapshot.silver_valid_parquet is not None and active_snapshot.silver_valid_parquet.is_file():
            conn = duckdb.connect(":memory:")
            try:
                rows = conn.execute(
                    f"""
                    SELECT
                        strftime(order_date, '%Y-%m') AS ym,
                        CAST(COUNT(*) AS BIGINT) AS row_cnt,
                        CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT) AS rev,
                        CAST(COUNT(DISTINCT order_id) AS BIGINT) AS ord_cnt
                    FROM read_parquet({_sql_literal(active_snapshot.silver_valid_parquet.as_posix())})
                    GROUP BY ym
                    ORDER BY ym DESC
                    LIMIT 24
                    """
                ).fetchall()
                slices = [
                    PartitionSliceSummary(
                        partition_key=str(r[0]),
                        row_count=int(r[1]),
                        total_revenue=int(r[2]),
                        order_count=int(r[3]),
                    )
                    for r in rows
                ]
            except Exception:
                slices = []
            finally:
                conn.close()

    return PartitionHealthSummary(
        active_snapshot_id=snap_id,
        silver_file_count=silver_files,
        silver_total_bytes=silver_bytes,
        gold_version_dir_count=gold_ver_dirs,
        gold_total_bytes=gold_bytes,
        compacted_run_dir_count=compacted_runs,
        small_files_count=small_files,
        small_file_threshold_bytes=_SMALL_FILE_THRESHOLD_BYTES,
        logical_month_partitions=slices,
    )


def get_latest_restore_evidence(
    session: Session | None,
    *,
    source_namespace: str,
) -> RestoreEvidenceSummary:
    if session is None:
        return RestoreEvidenceSummary()
    try:
        from app.modules.audit.models import BackupRecoveryManifest

        row = session.scalar(
            select(BackupRecoveryManifest)
            .where(BackupRecoveryManifest.source_namespace == source_namespace)
            .order_by(BackupRecoveryManifest.created_at.desc(), BackupRecoveryManifest.id.desc())
            .limit(1)
        )
        if row is None:
            return RestoreEvidenceSummary()
        return RestoreEvidenceSummary(
            has_backup_manifest=True,
            latest_backup_code=row.bundle_code,
            latest_backup_created_at=row.created_at,
            latest_restore_verified=(row.restore_verification_status == "PASSED"),
            latest_restore_status=row.restore_verification_status or "NOT_VERIFIED",
            latest_restore_checked_at=row.restore_tested_at,
            gold_snapshot_id=row.gold_snapshot_id,
        )
    except Exception:
        return RestoreEvidenceSummary()


def _load_active_snapshot_safe(
    paths: PipelinePaths,
    source_namespace: str,
) -> ResolvedGoldSnapshot | None:
    try:
        cand = load_active_gold_snapshot(paths, verify_checksums=False)
        if _namespace_matches(cand.manifest, source_namespace):
            return cand
    except GoldDatasetNotReadyError:
        return None
    return None


def get_lakehouse_lifecycle_workspace(
    session: Session,
    *,
    settings: Settings,
) -> LakehouseLifecycleWorkspaceResponse:
    profile = resolve_sales_source_profile(settings, None)
    paths = PipelinePaths.from_settings(settings)
    runtime = probe_lakehouse_runtime_compatibility()

    targets, active_sem = _ensure_bootstrap_targets_and_semantics(
        session,
        source_namespace=profile.source_namespace,
        runtime=runtime,
        commit=True,
    )

    active_snapshot = _load_active_snapshot_safe(paths, profile.source_namespace)
    bronze_batches = _load_bronze_batches(paths)
    manifests = _discover_namespace_manifests(paths, profile.source_namespace)
    arch = _build_architecture_summary(
        settings=settings,
        paths=paths,
        source_namespace=profile.source_namespace,
        default_classification=profile.data_classification,
        active_manifest=active_snapshot.manifest if active_snapshot else None,
        bronze_count=len(bronze_batches),
        snapshot_count=len(manifests),
    )
    arch.active_semantics_version = int(active_sem.semantics_version)
    ice_t = next((t for t in targets if t.target_code == "ISOLATED_ICEBERG_REST_S3"), None)
    if ice_t is not None and ice_t.provisioning_status in ("NOT_PROVISIONED", "PREFLIGHT_BLOCKED", "READY_ISOLATED"):
        arch.upgrade_provisioning_status = ice_t.provisioning_status  # type: ignore[assignment]

    sem_rows = list(
        session.scalars(
            select(LakehouseSourceSemantics)
            .where(LakehouseSourceSemantics.source_namespace == profile.source_namespace)
            .order_by(LakehouseSourceSemantics.semantics_version.desc())
            .limit(20)
        ).all()
    )
    sev_rows = list(
        session.scalars(
            select(LakehouseSchemaEvolution)
            .where(LakehouseSchemaEvolution.source_namespace == profile.source_namespace)
            .order_by(LakehouseSchemaEvolution.created_at.desc(), LakehouseSchemaEvolution.id.desc())
            .limit(30)
        ).all()
    )
    cmp_rows = list(
        session.scalars(
            select(LakehouseCompactionRun)
            .where(LakehouseCompactionRun.source_namespace == profile.source_namespace)
            .order_by(LakehouseCompactionRun.created_at.desc(), LakehouseCompactionRun.id.desc())
            .limit(20)
        ).all()
    )
    mig_rows = list(
        session.scalars(
            select(LakehouseMigrationRun)
            .where(LakehouseMigrationRun.source_namespace == profile.source_namespace)
            .order_by(LakehouseMigrationRun.created_at.desc(), LakehouseMigrationRun.id.desc())
            .limit(20)
        ).all()
    )

    uids: set[int] = set()
    for r in sem_rows:
        if r.actor_user_id:
            uids.add(int(r.actor_user_id))
    for r in sev_rows:
        if r.proposed_by_user_id:
            uids.add(int(r.proposed_by_user_id))
        if r.reviewed_by_user_id:
            uids.add(int(r.reviewed_by_user_id))
    for r in cmp_rows:
        if r.actor_user_id:
            uids.add(int(r.actor_user_id))
    for r in mig_rows:
        if r.actor_user_id:
            uids.add(int(r.actor_user_id))
    usernames = _lookup_usernames(session, uids)

    return LakehouseLifecycleWorkspaceResponse(
        architecture=arch,
        runtime_compatibility=runtime,
        storage_targets=[_target_to_item(t, runtime) for t in targets],
        partition_health=inspect_partition_health(paths, active_snapshot),
        active_semantics=_semantics_to_item(active_sem, usernames),
        semantics_history=[_semantics_to_item(r, usernames) for r in sem_rows],
        schema_evolutions=[_evolution_to_item(r, usernames) for r in sev_rows],
        compaction_runs=[_compaction_to_item(r, usernames) for r in cmp_rows],
        migration_runs=[_migration_to_item(r, usernames) for r in mig_rows],
        restore_evidence=get_latest_restore_evidence(
            session, source_namespace=profile.source_namespace
        ),
    )


def get_lakehouse_overview_summary(
    session: Session,
    *,
    settings: Settings,
) -> LakehouseOverviewSummaryResponse:
    """Compact secret-free lifecycle summary for /dashboard preserving semantic/source contracts."""
    profile = resolve_sales_source_profile(settings, None)
    paths = PipelinePaths.from_settings(settings)
    runtime = probe_lakehouse_runtime_compatibility()
    targets, active_sem = _ensure_bootstrap_targets_and_semantics(
        session,
        source_namespace=profile.source_namespace,
        runtime=runtime,
        commit=True,
    )
    active_snapshot = _load_active_snapshot_safe(paths, profile.source_namespace)
    partition_health = inspect_partition_health(paths, active_snapshot)
    retention_plan = get_retention_plan(session, settings=settings)
    restore_ev = get_latest_restore_evidence(session, source_namespace=profile.source_namespace)

    approved_sev_cnt = int(
        session.scalar(
            select(func.count(LakehouseSchemaEvolution.id)).where(
                LakehouseSchemaEvolution.source_namespace == profile.source_namespace,
                LakehouseSchemaEvolution.status == "APPROVED",
            )
        )
        or 0
    )
    pending_sev_cnt = int(
        session.scalar(
            select(func.count(LakehouseSchemaEvolution.id)).where(
                LakehouseSchemaEvolution.source_namespace == profile.source_namespace,
                LakehouseSchemaEvolution.status == "PROPOSED",
            )
        )
        or 0
    )
    cmp_cnt = int(
        session.scalar(
            select(func.count(LakehouseCompactionRun.id)).where(
                LakehouseCompactionRun.source_namespace == profile.source_namespace
            )
        )
        or 0
    )
    latest_cmp = session.scalar(
        select(LakehouseCompactionRun)
        .where(LakehouseCompactionRun.source_namespace == profile.source_namespace)
        .order_by(LakehouseCompactionRun.created_at.desc(), LakehouseCompactionRun.id.desc())
        .limit(1)
    )
    latest_mig = session.scalar(
        select(LakehouseMigrationRun)
        .where(LakehouseMigrationRun.source_namespace == profile.source_namespace)
        .order_by(LakehouseMigrationRun.created_at.desc(), LakehouseMigrationRun.id.desc())
        .limit(1)
    )
    ice_t = next((t for t in targets if t.target_code == "ISOLATED_ICEBERG_REST_S3"), None)
    upgrade_status = ice_t.provisioning_status if ice_t is not None else "NOT_PROVISIONED"

    return LakehouseOverviewSummaryResponse(
        source_namespace=profile.source_namespace,
        active_snapshot_id=(
            active_snapshot.manifest.snapshot_id or active_snapshot.manifest.gold_run_id
            if active_snapshot
            else None
        ),
        active_snapshot_version=(
            int(active_snapshot.manifest.snapshot_version or 1) if active_snapshot else None
        ),
        metric_registry_version=METRIC_REGISTRY_VERSION,
        active_engine_mode="LIGHTWEIGHT_LOCAL_DUCKDB_PARQUET",
        active_engine_label_vi="Kho phân tích cục bộ (tương thích sẵn sàng)",
        iceberg_enabled=False,
        spark_enabled=False,
        streaming_enabled=False,
        distributed_catalog_enabled=False,
        upgrade_target_status=upgrade_status,  # type: ignore[arg-type]
        duckdb_local_compatible=True,
        semantics_version=int(active_sem.semantics_version),
        semantics_aligned_with_contracts=(active_sem.metric_registry_version == METRIC_REGISTRY_VERSION),
        approved_schema_evolutions_count=approved_sev_cnt,
        pending_schema_evolutions_count=pending_sev_cnt,
        partition_count=len(partition_health.logical_month_partitions),
        small_files_count=partition_health.small_files_count,
        compaction_runs_count=cmp_cnt,
        latest_compaction_status=latest_cmp.status if latest_cmp else None,
        latest_compaction_at=latest_cmp.created_at if latest_cmp else None,
        latest_migration_status=latest_mig.status if latest_mig else None,
        protected_snapshots_count=retention_plan.protected_snapshots_count,
        bronze_batches_protected_count=retention_plan.bronze_batches_protected_count,
        latest_restore_verified=restore_ev.latest_restore_verified,
        latest_restore_status=restore_ev.latest_restore_status,
    )


def update_storage_target(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: UpdateStorageTargetRequest,
) -> StorageTargetItem:
    """Configure or preflight a storage target; fails closed 503 if activating unprovisioned Iceberg."""
    profile = resolve_sales_source_profile(settings, None)
    _require_full_org_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    clean_cat, clean_wh = _validate_isolated_uris(payload.catalog_uri, payload.warehouse_uri)
    runtime = probe_lakehouse_runtime_compatibility()

    session.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": _advisory_lock_key(profile.source_namespace)},
    )
    targets, _ = _ensure_bootstrap_targets_and_semantics(
        session,
        source_namespace=profile.source_namespace,
        runtime=runtime,
    )
    target = next((t for t in targets if t.target_code == payload.target_code), None)
    if target is None:
        raise LakehouseValidationError("Không tìm thấy hồ sơ đích lưu trữ được yêu cầu.")

    now = _utc_now()
    if payload.display_name:
        target.display_name = payload.display_name.strip()

    if payload.target_code == "ISOLATED_ICEBERG_REST_S3":
        target.catalog_uri = clean_cat
        target.warehouse_uri = clean_wh
        missing = _compute_iceberg_missing_prerequisites(runtime, clean_cat, clean_wh)
        target.last_preflight_at = now if payload.run_preflight else target.last_preflight_at
        target.last_preflight_summary_json = json.dumps(
            {"missing_prerequisites": missing, "checked_at": now.isoformat()},
            ensure_ascii=False,
        )
        target.provisioning_status = "PREFLIGHT_BLOCKED" if (clean_cat or clean_wh or payload.activate) else "NOT_PROVISIONED"
        target.is_active = False
        target.updated_by_user_id = current_user.id
        target.updated_at = now

        session.add(
            LakehouseGovernanceEvent(
                public_id=_gen_id("lgov"),
                source_namespace=profile.source_namespace,
                event_type="STORAGE_TARGET_UPDATED",
                reason=payload.reason.strip(),
                summary_json=json.dumps(
                    {
                        "target_code": target.target_code,
                        "provisioning_status": target.provisioning_status,
                        "activate_requested": payload.activate,
                        "missing_prerequisites": missing,
                    },
                    ensure_ascii=False,
                ),
                actor_user_id=current_user.id,
                created_at=now,
            )
        )
        record_central_audit_event_safe(
            session,
            source_namespace=profile.source_namespace,
            event_domain="DATA_PIPELINE",
            event_action="LAKEHOUSE_STORAGE_TARGET_PREFLIGHT",
            outcome="DENIED" if payload.activate else "SUCCEEDED",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            target_type="lakehouse_storage_target",
            target_id=target.public_id,
            summary_vi=payload.reason.strip(),
        )
        session.commit()
        session.refresh(target)
        if payload.activate:
            raise LakehouseUpgradeNotProvisionedError(
                "Không thể kích hoạt đích bảng phân tán tách biệt vì hạ tầng và trình điều khiển ghim chưa được cấp phát; "
                "hệ thống giữ nguyên chế độ kho cục bộ an toàn."
            )
        return _target_to_item(target, runtime)

    # LOCAL_DUCKDB_PARQUET always remains compatible and activatable
    for other in targets:
        if other.id != target.id and other.is_active:
            other.is_active = False
            other.updated_at = now
    target.provisioning_status = "ACTIVE_LOCAL"
    target.is_active = True
    target.last_preflight_at = now
    target.updated_by_user_id = current_user.id
    target.updated_at = now
    session.add(
        LakehouseGovernanceEvent(
            public_id=_gen_id("lgov"),
            source_namespace=profile.source_namespace,
            event_type="STORAGE_TARGET_UPDATED",
            reason=payload.reason.strip(),
            summary_json=json.dumps({"target_code": "LOCAL_DUCKDB_PARQUET", "active": True}),
            actor_user_id=current_user.id,
            created_at=now,
        )
    )
    record_central_audit_event_safe(
        session,
        source_namespace=profile.source_namespace,
        event_domain="DATA_PIPELINE",
        event_action="LAKEHOUSE_STORAGE_TARGET_UPDATED",
        outcome="SUCCEEDED",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="lakehouse_storage_target",
        target_id=target.public_id,
        summary_vi=payload.reason.strip(),
    )
    session.commit()
    session.refresh(target)
    return _target_to_item(target, runtime)


def publish_source_semantics(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateSourceSemanticsRequest,
) -> SourceSemanticsItem:
    """Publish next immutable version of multi-source semantics for the active namespace."""
    profile = resolve_sales_source_profile(settings, None)
    _require_full_org_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    runtime = probe_lakehouse_runtime_compatibility()

    session.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": _advisory_lock_key(profile.source_namespace)},
    )
    _, current_active = _ensure_bootstrap_targets_and_semantics(
        session,
        source_namespace=profile.source_namespace,
        runtime=runtime,
    )
    max_ver = int(
        session.scalar(
            select(func.coalesce(func.max(LakehouseSourceSemantics.semantics_version), 0)).where(
                LakehouseSourceSemantics.source_namespace == profile.source_namespace
            )
        )
        or 0
    )
    current_active.status = "SUPERSEDED"
    session.flush()

    connectors, contracts = _collect_linked_connectors_and_contracts(
        session, source_namespace=profile.source_namespace
    )
    now = _utc_now()
    new_sem = LakehouseSourceSemantics(
        public_id=_gen_id("lsem"),
        source_namespace=profile.source_namespace,
        semantics_version=max_ver + 1,
        status="ACTIVE",
        dedup_strategy=payload.dedup_strategy,
        cancellation_policy=payload.cancellation_policy,
        currency_policy=payload.currency_policy,
        late_arrival_mode=payload.late_arrival_mode,
        metric_registry_version=METRIC_REGISTRY_VERSION,
        supported_connector_types_json=json.dumps(connectors, ensure_ascii=False),
        linked_contract_versions_json=json.dumps(contracts, ensure_ascii=False),
        change_summary=payload.change_summary.strip(),
        actor_user_id=current_user.id,
        created_at=now,
    )
    session.add(new_sem)
    session.add(
        LakehouseGovernanceEvent(
            public_id=_gen_id("lgov"),
            source_namespace=profile.source_namespace,
            event_type="SOURCE_SEMANTICS_UPDATED",
            reason=payload.change_summary.strip(),
            summary_json=json.dumps(
                {
                    "from_version": int(current_active.semantics_version),
                    "to_version": int(new_sem.semantics_version),
                    "dedup_strategy": new_sem.dedup_strategy,
                    "metric_registry_version": METRIC_REGISTRY_VERSION,
                },
                ensure_ascii=False,
            ),
            actor_user_id=current_user.id,
            created_at=now,
        )
    )
    record_central_audit_event_safe(
        session,
        source_namespace=profile.source_namespace,
        event_domain="DATA_PIPELINE",
        event_action="LAKEHOUSE_SOURCE_SEMANTICS_PUBLISHED",
        outcome="SUCCEEDED",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="lakehouse_source_semantics",
        target_id=new_sem.public_id,
        summary_vi=f"v{new_sem.semantics_version}: {payload.change_summary.strip()}",
    )
    session.commit()
    session.refresh(new_sem)
    return _semantics_to_item(new_sem, {current_user.id: current_user.username})


def _classify_schema_evolution(
    base_cols: list[dict[str, Any]],
    proposed_cols: list[SchemaColumnSpec],
) -> tuple[SchemaCompatResult, dict[str, list[str]]]:
    base_map = {str(c["column_name"]): c for c in base_cols}
    prop_map = {c.column_name: c for c in proposed_cols}
    if len(prop_map) != len(proposed_cols):
        raise LakehouseValidationError("Danh sách cột đề xuất không được chứa tên cột trùng lặp.")

    added = [c.column_name for c in proposed_cols if c.column_name not in base_map]
    removed = [name for name in base_map if name not in prop_map]
    type_changes: list[str] = []
    nullability_tightened: list[str] = []
    breaking = False

    if removed:
        breaking = True
    for name, b_col in base_map.items():
        if name not in prop_map:
            continue
        p_col = prop_map[name]
        b_type = str(b_col.get("storage_type", "VARCHAR"))
        p_type = p_col.storage_type.strip().upper()
        if _normalize_storage_type(b_type) != _normalize_storage_type(p_type):
            if not _is_widening_type_change(b_type, p_type):
                breaking = True
                type_changes.append(f"{name}: {b_type} -> {p_type}")
            else:
                type_changes.append(f"{name}: {b_type} -> {p_type} (mở rộng tương thích)")
        if bool(b_col.get("nullable", True)) and not p_col.nullable:
            breaking = True
            nullability_tightened.append(name)

    for col_name in added:
        if not prop_map[col_name].nullable:
            # Adding a non-nullable column without default breaks historical Parquet files
            breaking = True
            nullability_tightened.append(col_name)

    if breaking:
        res: SchemaCompatResult = "BREAKING_INCOMPATIBLE"
    elif added or type_changes:
        res = "ADDITIVE_COMPATIBLE"
    else:
        res = "UNCHANGED"

    return res, {
        "added_columns": added,
        "removed_columns": removed,
        "type_changes": type_changes,
        "nullability_tightened": nullability_tightened,
    }


def propose_schema_evolution(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: ProposeSchemaEvolutionRequest,
) -> SchemaEvolutionItem:
    profile = resolve_sales_source_profile(settings, None)
    _require_full_org_scope(session, current_user=current_user, source_namespace=profile.source_namespace)

    ds_entry = next((d for d in DATASET_DICTIONARY if d.dataset_id == payload.dataset_id), None)
    if ds_entry is None:
        raise LakehouseValidationError("Mã tập dữ liệu không tồn tại trong từ điển kho dữ liệu.")

    if payload.migration_plan_ref and not _SAFE_PLAN_REF_RE.fullmatch(payload.migration_plan_ref.strip()):
        raise LakehouseValidationError("Mã kế hoạch chuyển đổi chứa ký tự không hợp lệ.")

    session.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": _advisory_lock_key(profile.source_namespace)},
    )
    latest_approved = session.scalar(
        select(LakehouseSchemaEvolution).where(
            LakehouseSchemaEvolution.source_namespace == profile.source_namespace,
            LakehouseSchemaEvolution.dataset_id == payload.dataset_id,
            LakehouseSchemaEvolution.status == "APPROVED",
        )
    )
    if latest_approved is not None:
        base_cols = json.loads(latest_approved.proposed_columns_json)
    else:
        base_cols = [
            {
                "column_name": c.column_name,
                "storage_type": c.storage_type,
                "nullable": c.nullable,
            }
            for c in ds_entry.columns
        ]

    compat_res, diff_obj = _classify_schema_evolution(base_cols, payload.proposed_columns)
    max_ver = int(
        session.scalar(
            select(func.coalesce(func.max(LakehouseSchemaEvolution.evolution_version), 0)).where(
                LakehouseSchemaEvolution.source_namespace == profile.source_namespace,
                LakehouseSchemaEvolution.dataset_id == payload.dataset_id,
            )
        )
        or 0
    )

    now = _utc_now()
    row = LakehouseSchemaEvolution(
        public_id=_gen_id("lsev"),
        source_namespace=profile.source_namespace,
        dataset_id=payload.dataset_id,
        evolution_version=max_ver + 1,
        compatibility_mode=payload.compatibility_mode,
        compatibility_result=compat_res,
        status="PROPOSED",
        base_columns_json=json.dumps(base_cols, ensure_ascii=False),
        proposed_columns_json=json.dumps(
            [c.model_dump() for c in payload.proposed_columns], ensure_ascii=False
        ),
        diff_json=json.dumps(diff_obj, ensure_ascii=False),
        change_summary=payload.change_summary.strip(),
        migration_plan_ref=payload.migration_plan_ref.strip() if payload.migration_plan_ref else None,
        proposed_by_user_id=current_user.id,
        created_at=now,
    )
    session.add(row)
    record_central_audit_event_safe(
        session,
        source_namespace=profile.source_namespace,
        event_domain="DATA_PIPELINE",
        event_action="LAKEHOUSE_SCHEMA_EVOLUTION_PROPOSED",
        outcome="SUCCEEDED",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="lakehouse_schema_evolution",
        target_id=row.public_id,
        summary_vi=f"{payload.dataset_id} v{row.evolution_version} ({compat_res})",
    )
    session.commit()
    session.refresh(row)
    return _evolution_to_item(row, {current_user.id: current_user.username})


def decide_schema_evolution(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    evolution_id: str,
    payload: DecideSchemaEvolutionRequest,
) -> SchemaEvolutionItem:
    profile = resolve_sales_source_profile(settings, None)
    _require_full_org_scope(session, current_user=current_user, source_namespace=profile.source_namespace)

    session.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": _advisory_lock_key(profile.source_namespace)},
    )
    row = session.scalar(
        select(LakehouseSchemaEvolution)
        .where(
            LakehouseSchemaEvolution.source_namespace == profile.source_namespace,
            LakehouseSchemaEvolution.public_id == evolution_id,
        )
        .with_for_update()
    )
    if row is None:
        raise LakehouseSnapshotNotFoundError("Không tìm thấy đề xuất tiến hóa cấu trúc dữ liệu yêu cầu.")
    if row.status != "PROPOSED":
        raise LakehouseIntegrityError(
            "Đề xuất tiến hóa cấu trúc này đã được xử lý trước đó.",
            error_code="SCHEMA_EVOLUTION_ALREADY_DECIDED",
        )

    plan_ref = (
        payload.migration_plan_ref.strip()
        if payload.migration_plan_ref and payload.migration_plan_ref.strip()
        else row.migration_plan_ref
    )
    if plan_ref and not _SAFE_PLAN_REF_RE.fullmatch(plan_ref):
        raise LakehouseValidationError("Mã kế hoạch chuyển đổi chứa ký tự không hợp lệ.")

    now = _utc_now()
    if payload.decision == "APPROVE":
        if row.compatibility_result == "BREAKING_INCOMPATIBLE":
            if row.compatibility_mode == "STRICT_NO_BREAKING":
                raise LakehouseIntegrityError(
                    "Chế độ tương thích nghiêm ngặt cấm phê duyệt thay đổi cấu trúc phá vỡ.",
                    error_code="SCHEMA_STRICT_MODE_BLOCKS_BREAKING",
                )
            if not plan_ref:
                raise LakehouseIntegrityError(
                    "Thay đổi cấu trúc phá vỡ bắt buộc phải gắn mã kế hoạch chuyển đổi/backfill trước khi phê duyệt.",
                    error_code="SCHEMA_BREAKING_REQUIRES_MIGRATION_PLAN",
                )

        prev_approved = session.scalar(
            select(LakehouseSchemaEvolution).where(
                LakehouseSchemaEvolution.source_namespace == profile.source_namespace,
                LakehouseSchemaEvolution.dataset_id == row.dataset_id,
                LakehouseSchemaEvolution.status == "APPROVED",
            )
        )
        if prev_approved is not None:
            prev_approved.status = "SUPERSEDED"
            session.flush()
        row.status = "APPROVED"
        row.migration_plan_ref = plan_ref
    else:
        row.status = "REJECTED"

    row.reviewed_by_user_id = current_user.id
    row.review_note = payload.review_note.strip()
    row.reviewed_at = now

    session.add(
        LakehouseGovernanceEvent(
            public_id=_gen_id("lgov"),
            source_namespace=profile.source_namespace,
            event_type="SCHEMA_EVOLUTION_DECIDED",
            reason=f"{row.dataset_id} v{row.evolution_version} -> {row.status}: {payload.review_note.strip()}"[:300],
            summary_json=json.dumps(
                {
                    "evolution_id": row.public_id,
                    "dataset_id": row.dataset_id,
                    "decision": row.status,
                    "compatibility_result": row.compatibility_result,
                },
                ensure_ascii=False,
            ),
            actor_user_id=current_user.id,
            created_at=now,
        )
    )
    record_central_audit_event_safe(
        session,
        source_namespace=profile.source_namespace,
        event_domain="DATA_PIPELINE",
        event_action="LAKEHOUSE_SCHEMA_EVOLUTION_DECIDED",
        outcome="SUCCEEDED",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="lakehouse_schema_evolution",
        target_id=row.public_id,
        summary_vi=f"{row.dataset_id} v{row.evolution_version} -> {row.status}",
    )
    session.commit()
    session.refresh(row)
    uids = {current_user.id}
    if row.proposed_by_user_id:
        uids.add(int(row.proposed_by_user_id))
    return _evolution_to_item(row, _lookup_usernames(session, uids))


def run_partitioned_compaction(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: TriggerCompactionRequest,
) -> CompactionRunItem:
    """Run dry-run or non-destructive partitioned Parquet compaction without touching canonical Bronze/Gold."""
    profile = resolve_sales_source_profile(settings, None)
    _require_full_org_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    paths = PipelinePaths.from_settings(settings)

    session.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": _advisory_lock_key(profile.source_namespace)},
    )
    active_snap = _load_active_snapshot_safe(paths, profile.source_namespace)
    if active_snap is None or active_snap.silver_valid_parquet is None or not active_snap.silver_valid_parquet.is_file():
        raise GoldDatasetNotReadyError(
            "Chưa có phiên chụp dữ liệu phân tích và bảng giao dịch chuẩn hóa để chạy nén gộp phân vùng."
        )

    # Cryptographically verify active snapshot before reading
    verified = resolve_manifest_snapshot(
        paths,
        active_snap.manifest,
        expected_namespace=profile.source_namespace,
        verify_checksums=True,
        verify_invariants=True,
    )
    assert verified.silver_valid_parquet is not None
    src_parquet = verified.silver_valid_parquet
    snap_id = verified.manifest.snapshot_id or verified.manifest.gold_run_id
    bytes_before = src_parquet.stat().st_size
    run_id = _gen_id("lcmp")
    now = _utc_now()

    conn = duckdb.connect(":memory:")
    try:
        src_lit = _sql_literal(src_parquet.as_posix())
        agg = conn.execute(
            f"""
            SELECT
                CAST(COUNT(*) AS BIGINT),
                CAST(COUNT(DISTINCT order_id) AS BIGINT),
                CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT),
                CAST(COALESCE(SUM(quantity), 0) AS BIGINT)
            FROM read_parquet({src_lit})
            """
        ).fetchone()
        assert agg is not None
        src_rows, src_orders, src_rev, src_qty = int(agg[0]), int(agg[1]), int(agg[2]), int(agg[3])

        part_expr = (
            "strftime(order_date, '%Y-%m')"
            if payload.partition_granularity == "YEAR_MONTH"
            else "strftime(order_date, '%Y-%m-%d')"
        )
        part_keys = [
            str(r[0])
            for r in conn.execute(
                f"SELECT DISTINCT {part_expr} AS pk FROM read_parquet({src_lit}) ORDER BY pk ASC"
            ).fetchall()
        ]

        output_rel: str | None = None
        manifest_sha: str | None = None
        bytes_after = bytes_before
        files_after = len(part_keys)
        status = "DRY_RUN_PLANNED"
        part_checksums: dict[str, str] = {}

        if not payload.dry_run:
            compacted_root = resolve_safe_lakehouse_path(paths.lakehouse_dir, "silver/compacted")
            staging_root = resolve_safe_lakehouse_path(paths.lakehouse_dir, "silver/_staging_compact")
            compacted_root.mkdir(parents=True, exist_ok=True)
            staging_root.mkdir(parents=True, exist_ok=True)
            stage_dir = staging_root / run_id
            stage_dir.mkdir(parents=True, exist_ok=False)
            final_dir = compacted_root / run_id
            try:
                total_out_bytes = 0
                out_files: list[Path] = []
                for pk in part_keys:
                    if payload.partition_granularity == "YEAR_MONTH":
                        yr, mo = pk.split("-", 1)
                        part_dir = stage_dir / f"year={yr}" / f"month={mo}"
                    else:
                        part_dir = stage_dir / f"order_date={pk}"
                    part_dir.mkdir(parents=True, exist_ok=True)
                    out_file = part_dir / "part-000.parquet"
                    conn.execute(
                        f"""
                        COPY (
                            SELECT *
                            FROM read_parquet({src_lit})
                            WHERE {part_expr} = {_sql_literal(pk)}
                            ORDER BY order_date ASC, order_id ASC, product_id ASC
                        ) TO {_sql_literal(out_file.as_posix())}
                        (FORMAT PARQUET, COMPRESSION {payload.compression_codec})
                        """
                    )
                    total_out_bytes += out_file.stat().st_size
                    out_files.append(out_file)
                    rel_part = out_file.relative_to(stage_dir).as_posix()
                    part_checksums[rel_part] = compute_file_sha256(out_file)

                # Verify strict invariant parity reading back ALL compacted partition files
                glob_lit = _sql_literal((stage_dir / "**" / "*.parquet").as_posix())
                chk = conn.execute(
                    f"""
                    SELECT
                        CAST(COUNT(*) AS BIGINT),
                        CAST(COUNT(DISTINCT order_id) AS BIGINT),
                        CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT),
                        CAST(COALESCE(SUM(quantity), 0) AS BIGINT)
                    FROM read_parquet({glob_lit}, hive_partitioning=false)
                    """
                ).fetchone()
                assert chk is not None
                if (int(chk[0]), int(chk[1]), int(chk[2]), int(chk[3])) != (
                    src_rows,
                    src_orders,
                    src_rev,
                    src_qty,
                ):
                    raise LakehouseIntegrityError(
                        "Đối chiếu bất biến sau nén gộp phân vùng không khớp số liệu gốc; đã hủy phiên nén gộp.",
                        error_code="COMPACTION_PARITY_MISMATCH",
                    )

                man_doc = {
                    "compaction_id": run_id,
                    "source_namespace": profile.source_namespace,
                    "source_snapshot_id": snap_id,
                    "source_gold_run_id": verified.manifest.gold_run_id,
                    "partition_granularity": payload.partition_granularity,
                    "compression_codec": payload.compression_codec,
                    "rows_verified": src_rows,
                    "orders_verified": src_orders,
                    "revenue_verified": src_rev,
                    "quantity_verified": src_qty,
                    "partitions": part_checksums,
                    "created_at": now.isoformat(),
                }
                man_bytes = (json.dumps(man_doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
                manifest_sha = hashlib.sha256(man_bytes).hexdigest()
                (stage_dir / "compaction_manifest.json").write_bytes(man_bytes)

                stage_dir.rename(final_dir)
                output_rel = f"silver/compacted/{run_id}"
                bytes_after = total_out_bytes
                files_after = len(out_files)
                status = "SUCCEEDED"
            except Exception:
                if stage_dir.exists():
                    shutil.rmtree(stage_dir, ignore_errors=True)
                raise
    finally:
        conn.close()

    run_row = LakehouseCompactionRun(
        public_id=run_id,
        source_namespace=profile.source_namespace,
        source_snapshot_id=snap_id,
        source_gold_run_id=verified.manifest.gold_run_id,
        partition_granularity=payload.partition_granularity,
        compression_codec=payload.compression_codec,
        dry_run=payload.dry_run,
        status=status,
        files_before=1,
        files_after=files_after,
        bytes_before=bytes_before,
        bytes_after=bytes_after,
        partitions_written=len(part_keys),
        rows_verified=src_rows,
        revenue_verified=src_rev,
        output_relpath=output_rel,
        manifest_sha256=manifest_sha,
        summary_json=json.dumps(
            {
                "orders_verified": src_orders,
                "quantity_verified": src_qty,
                "partition_keys": part_keys[:24],
                "canonical_untouched": True,
            },
            ensure_ascii=False,
        ),
        reason=payload.reason.strip(),
        actor_user_id=current_user.id,
        created_at=now,
    )
    session.add(run_row)
    session.add(
        LakehouseGovernanceEvent(
            public_id=_gen_id("lgov"),
            source_namespace=profile.source_namespace,
            event_type="COMPACTION_EXECUTED",
            from_snapshot_id=snap_id,
            to_snapshot_id=snap_id,
            reason=payload.reason.strip(),
            summary_json=json.dumps(
                {
                    "compaction_id": run_id,
                    "dry_run": payload.dry_run,
                    "partitions_written": len(part_keys),
                    "rows_verified": src_rows,
                    "canonical_untouched": True,
                },
                ensure_ascii=False,
            ),
            actor_user_id=current_user.id,
            created_at=now,
        )
    )
    record_central_audit_event_safe(
        session,
        source_namespace=profile.source_namespace,
        event_domain="DATA_PIPELINE",
        event_action="LAKEHOUSE_COMPACTION_RUN",
        outcome="SUCCEEDED",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="lakehouse_compaction_run",
        target_id=run_id,
        summary_vi=f"{status} ({payload.partition_granularity}, {len(part_keys)} phân vùng)",
    )
    session.commit()
    session.refresh(run_row)
    return _compaction_to_item(run_row, {current_user.id: current_user.username})


def run_lakehouse_migration(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: TriggerMigrationRequest,
) -> MigrationRunItem:
    """Execute shadow parity verification, staged date-bounded backfill, or honest Iceberg preflight."""
    profile = resolve_sales_source_profile(settings, None)
    _require_full_org_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    if (
        payload.backfill_start_date is not None
        and payload.backfill_end_date is not None
        and payload.backfill_start_date > payload.backfill_end_date
    ):
        raise LakehouseValidationError("Ngày bắt đầu backfill không được lớn hơn ngày kết thúc.")

    paths = PipelinePaths.from_settings(settings)
    runtime = probe_lakehouse_runtime_compatibility()

    session.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": _advisory_lock_key(profile.source_namespace)},
    )
    targets, _ = _ensure_bootstrap_targets_and_semantics(
        session,
        source_namespace=profile.source_namespace,
        runtime=runtime,
    )
    active_snap = _load_active_snapshot_safe(paths, profile.source_namespace)
    baseline_snap_id = (
        active_snap.manifest.snapshot_id or active_snap.manifest.gold_run_id
        if active_snap
        else None
    )
    now = _utc_now()
    mig_id = _gen_id("lmig")

    status = "SUCCEEDED"
    parity_verified = False
    staging_rel: str | None = None
    checksum_sha: str | None = None
    summary_dict: dict[str, Any] = {}

    if payload.operation_type == "ICEBERG_TARGET_PREFLIGHT":
        ice_t = next((t for t in targets if t.target_code == "ISOLATED_ICEBERG_REST_S3"), None)
        missing = _compute_iceberg_missing_prerequisites(
            runtime,
            ice_t.catalog_uri if ice_t else None,
            ice_t.warehouse_uri if ice_t else None,
        )
        status = "BLOCKED_INFRA_NOT_PROVISIONED"
        parity_verified = False
        summary_dict = {
            "missing_prerequisites": missing,
            "note": (
                "Hạ tầng bảng phân tán và kho đối tượng tách biệt chưa được cấp phát trên máy cục bộ; "
                "chế độ phân tích cục bộ tiếp tục hoạt động bình thường."
            ),
        }
    elif payload.operation_type == "DUAL_WRITE_SHADOW_VERIFY":
        if active_snap is None or active_snap.silver_valid_parquet is None or not active_snap.silver_valid_parquet.is_file():
            raise GoldDatasetNotReadyError("Chưa có phiên chụp dữ liệu phân tích để đối chiếu song song.")
        verified = resolve_manifest_snapshot(
            paths,
            active_snap.manifest,
            expected_namespace=profile.source_namespace,
            verify_checksums=True,
            verify_invariants=True,
        )
        assert verified.silver_valid_parquet is not None
        conn = duckdb.connect(":memory:")
        try:
            gold_row = conn.execute(
                f"SELECT total_revenue, total_orders, total_quantity_sold FROM read_parquet({_sql_literal(verified.summary_parquet.as_posix())}) LIMIT 1"
            ).fetchone()
            sil_row = conn.execute(
                f"SELECT CAST(COALESCE(SUM(line_revenue),0) AS BIGINT), CAST(COUNT(DISTINCT order_id) AS BIGINT), CAST(COALESCE(SUM(quantity),0) AS BIGINT) FROM read_parquet({_sql_literal(verified.silver_valid_parquet.as_posix())})"
            ).fetchone()
            assert gold_row is not None and sil_row is not None
            g_tuple = (int(gold_row[0]), int(gold_row[1]), int(gold_row[2]))
            s_tuple = (int(sil_row[0]), int(sil_row[1]), int(sil_row[2]))
            if g_tuple != s_tuple:
                raise LakehouseIntegrityError(
                    "Đối chiếu song song giữa bảng tổng hợp và chi tiết chuẩn hóa phát hiện chênh lệch.",
                    error_code="MIGRATION_SHADOW_PARITY_MISMATCH",
                )
            # Also verify latest succeeded compacted dataset if present
            latest_cmp = session.scalar(
                select(LakehouseCompactionRun)
                .where(
                    LakehouseCompactionRun.source_namespace == profile.source_namespace,
                    LakehouseCompactionRun.source_snapshot_id == baseline_snap_id,
                    LakehouseCompactionRun.status == "SUCCEEDED",
                )
                .order_by(LakehouseCompactionRun.created_at.desc())
                .limit(1)
            )
            compacted_checked = False
            if latest_cmp and latest_cmp.output_relpath:
                cmp_dir = resolve_safe_lakehouse_path(paths.lakehouse_dir, latest_cmp.output_relpath)
                if cmp_dir.is_dir():
                    c_row = conn.execute(
                        f"SELECT CAST(COALESCE(SUM(line_revenue),0) AS BIGINT), CAST(COUNT(DISTINCT order_id) AS BIGINT), CAST(COALESCE(SUM(quantity),0) AS BIGINT) FROM read_parquet({_sql_literal((cmp_dir / '**' / '*.parquet').as_posix())}, hive_partitioning=false)"
                    ).fetchone()
                    assert c_row is not None
                    if (int(c_row[0]), int(c_row[1]), int(c_row[2])) != g_tuple:
                        raise LakehouseIntegrityError(
                            "Dữ liệu nén gộp phân vùng lệch số liệu so với phiên chụp đang hoạt động.",
                            error_code="MIGRATION_COMPACTED_PARITY_MISMATCH",
                        )
                    compacted_checked = True
            parity_verified = True
            checksum_sha = compute_file_sha256(verified.summary_parquet)
            summary_dict = {
                "gold_totals": {"revenue": g_tuple[0], "orders": g_tuple[1], "quantity": g_tuple[2]},
                "compacted_parity_checked": compacted_checked,
                "note": "Đối chiếu song song khớp hoàn toàn 100% doanh thu, số đơn và sản lượng.",
            }
        finally:
            conn.close()
    else:
        # BACKFILL_REBUILD_STAGING — non-destructive date-bounded staged rebuild from immutable Silver
        if active_snap is None or active_snap.silver_valid_parquet is None or not active_snap.silver_valid_parquet.is_file():
            raise GoldDatasetNotReadyError("Chưa có dữ liệu nguồn hợp lệ để tái dựng lát lịch sử.")
        verified = resolve_manifest_snapshot(
            paths,
            active_snap.manifest,
            expected_namespace=profile.source_namespace,
            verify_checksums=True,
            verify_invariants=True,
        )
        assert verified.silver_valid_parquet is not None
        conn = duckdb.connect(":memory:")
        try:
            where_parts = ["1=1"]
            params: list[object] = []
            if payload.backfill_start_date is not None:
                where_parts.append("order_date >= ?")
                params.append(payload.backfill_start_date)
            if payload.backfill_end_date is not None:
                where_parts.append("order_date <= ?")
                params.append(payload.backfill_end_date)
            where_sql = " AND ".join(where_parts)
            src_lit = _sql_literal(verified.silver_valid_parquet.as_posix())
            row_stats = conn.execute(
                f"""
                SELECT
                    CAST(COUNT(*) AS BIGINT),
                    CAST(COUNT(DISTINCT order_id) AS BIGINT),
                    CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT),
                    CAST(COALESCE(SUM(quantity), 0) AS BIGINT)
                FROM read_parquet({src_lit})
                WHERE {where_sql}
                """,
                params,
            ).fetchone()
            assert row_stats is not None
            b_rows, b_orders, b_rev, b_qty = (
                int(row_stats[0]),
                int(row_stats[1]),
                int(row_stats[2]),
                int(row_stats[3]),
            )
            if b_rows <= 0:
                raise LakehouseValidationError("Khoảng ngày backfill đã chọn không có dòng giao dịch hợp lệ nào.")

            if not payload.dry_run:
                bf_root = resolve_safe_lakehouse_path(paths.lakehouse_dir, "gold/_staging_backfill")
                bf_root.mkdir(parents=True, exist_ok=True)
                bf_dir = bf_root / mig_id
                bf_dir.mkdir(parents=True, exist_ok=False)
                out_daily = bf_dir / "daily_revenue_backfill.parquet"
                try:
                    # Inline safe ISO date literals because DuckDB COPY doesn't accept bind params directly
                    copy_where = ["1=1"]
                    if payload.backfill_start_date is not None:
                        copy_where.append(f"order_date >= DATE {_sql_literal(payload.backfill_start_date.isoformat())}")
                    if payload.backfill_end_date is not None:
                        copy_where.append(f"order_date <= DATE {_sql_literal(payload.backfill_end_date.isoformat())}")
                    conn.execute(
                        f"""
                        COPY (
                            SELECT
                                order_date AS date,
                                CAST(SUM(line_revenue) AS BIGINT) AS revenue,
                                CAST(COUNT(DISTINCT order_id) AS BIGINT) AS order_count,
                                CAST(SUM(quantity) AS BIGINT) AS quantity_sold
                            FROM read_parquet({src_lit})
                            WHERE {' AND '.join(copy_where)}
                            GROUP BY order_date
                            ORDER BY order_date ASC
                        ) TO {_sql_literal(out_daily.as_posix())} (FORMAT PARQUET, COMPRESSION ZSTD)
                        """
                    )
                    recheck = conn.execute(
                        f"SELECT CAST(COALESCE(SUM(revenue),0) AS BIGINT), CAST(COALESCE(SUM(quantity_sold),0) AS BIGINT) FROM read_parquet({_sql_literal(out_daily.as_posix())})"
                    ).fetchone()
                    assert recheck is not None
                    if (int(recheck[0]), int(recheck[1])) != (b_rev, b_qty):
                        raise LakehouseIntegrityError("Kiểm tra tổng chéo lát backfill không khớp.")
                    checksum_sha = compute_file_sha256(out_daily)
                    staging_rel = f"gold/_staging_backfill/{mig_id}"
                except Exception:
                    if bf_dir.exists():
                        shutil.rmtree(bf_dir, ignore_errors=True)
                    raise
            parity_verified = True
            summary_dict = {
                "rows_in_window": b_rows,
                "orders_in_window": b_orders,
                "revenue_in_window": b_rev,
                "quantity_in_window": b_qty,
                "canonical_untouched": True,
                "note": (
                    f"Đã kiểm tra thử lát lịch sử gồm {b_orders} đơn hàng ({b_rows} dòng)."
                    if payload.dry_run
                    else f"Đã tái dựng an toàn lát lịch sử cô lập gồm {b_orders} đơn hàng; không ảnh hưởng phiên đang chạy."
                ),
            }
        finally:
            conn.close()

    mig_row = LakehouseMigrationRun(
        public_id=mig_id,
        source_namespace=profile.source_namespace,
        target_code=payload.target_code,
        operation_type=payload.operation_type,
        status=status,
        dry_run=payload.dry_run,
        baseline_snapshot_id=baseline_snap_id,
        target_snapshot_id=baseline_snap_id,
        backfill_start_date=payload.backfill_start_date,
        backfill_end_date=payload.backfill_end_date,
        parity_verified=parity_verified,
        duckdb_local_compatible=True,
        staging_output_relpath=staging_rel,
        checksum_sha256=checksum_sha,
        summary_json=json.dumps(summary_dict, ensure_ascii=False),
        reason=payload.reason.strip(),
        actor_user_id=current_user.id,
        created_at=now,
    )
    session.add(mig_row)
    session.add(
        LakehouseGovernanceEvent(
            public_id=_gen_id("lgov"),
            source_namespace=profile.source_namespace,
            event_type="MIGRATION_EXECUTED",
            from_snapshot_id=baseline_snap_id,
            to_snapshot_id=baseline_snap_id,
            reason=payload.reason.strip(),
            summary_json=json.dumps(
                {
                    "migration_id": mig_id,
                    "operation_type": payload.operation_type,
                    "status": status,
                    "parity_verified": parity_verified,
                    "duckdb_local_compatible": True,
                },
                ensure_ascii=False,
            ),
            actor_user_id=current_user.id,
            created_at=now,
        )
    )
    record_central_audit_event_safe(
        session,
        source_namespace=profile.source_namespace,
        event_domain="DATA_PIPELINE",
        event_action="LAKEHOUSE_MIGRATION_RUN",
        outcome="SUCCEEDED" if status == "SUCCEEDED" else "DENIED",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="lakehouse_migration_run",
        target_id=mig_id,
        summary_vi=f"{payload.operation_type} -> {status}",
    )
    session.commit()
    session.refresh(mig_row)
    return _migration_to_item(mig_row, {current_user.id: current_user.username})


def rollback_lakehouse_migration(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    migration_id: str,
    payload: RollbackMigrationRequest,
) -> MigrationRunItem:
    """Safely roll back a migration/backfill run to LOCAL_DUCKDB_PARQUET verifying active snapshot invariants."""
    profile = resolve_sales_source_profile(settings, None)
    _require_full_org_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    paths = PipelinePaths.from_settings(settings)
    runtime = probe_lakehouse_runtime_compatibility()

    session.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": _advisory_lock_key(profile.source_namespace)},
    )
    row = session.scalar(
        select(LakehouseMigrationRun)
        .where(
            LakehouseMigrationRun.source_namespace == profile.source_namespace,
            LakehouseMigrationRun.public_id == migration_id,
        )
        .with_for_update()
    )
    if row is None:
        raise LakehouseSnapshotNotFoundError("Không tìm thấy phiên chuyển đổi/backfill cần hoàn nguyên.")
    if row.status == "ROLLED_BACK":
        raise LakehouseIntegrityError(
            "Phiên chuyển đổi này đã được hoàn nguyên trước đó.",
            error_code="MIGRATION_ALREADY_ROLLED_BACK",
        )

    # Verify active local Gold snapshot checksum & invariants remain 100% healthy
    active_snap = _load_active_snapshot_safe(paths, profile.source_namespace)
    if active_snap is not None:
        resolve_manifest_snapshot(
            paths,
            active_snap.manifest,
            expected_namespace=profile.source_namespace,
            verify_checksums=True,
            verify_invariants=True,
        )

    # Ensure LOCAL_DUCKDB_PARQUET is active and isolated target is inactive
    targets, _ = _ensure_bootstrap_targets_and_semantics(
        session,
        source_namespace=profile.source_namespace,
        runtime=runtime,
    )
    now = _utc_now()
    for t in targets:
        if t.target_code == "LOCAL_DUCKDB_PARQUET":
            t.is_active = True
            t.provisioning_status = "ACTIVE_LOCAL"
            t.updated_at = now
        else:
            t.is_active = False
            t.updated_at = now

    # Clean up ONLY temporary staging_backfill output of THIS run if present (NEVER touches Bronze or active Gold)
    if row.staging_output_relpath and row.staging_output_relpath.startswith("gold/_staging_backfill/"):
        bf_dir = resolve_safe_lakehouse_path(paths.lakehouse_dir, row.staging_output_relpath)
        bf_root = resolve_safe_lakehouse_path(paths.lakehouse_dir, "gold/_staging_backfill")
        try:
            bf_dir.relative_to(bf_root)
            if bf_dir.is_dir():
                shutil.rmtree(bf_dir)
        except ValueError:
            pass

    row.status = "ROLLED_BACK"
    row.duckdb_local_compatible = True
    row.rolled_back_at = now
    row.rolled_back_by_user_id = current_user.id
    try:
        prev_sum = json.loads(row.summary_json or "{}")
        if not isinstance(prev_sum, dict):
            prev_sum = {}
    except Exception:
        prev_sum = {}
    prev_sum["rollback_reason"] = payload.reason.strip()
    prev_sum["note"] = "Đã hoàn nguyên an toàn về chế độ phân tích cục bộ; dữ liệu gốc và phiên chụp hoạt động nguyên vẹn."
    row.summary_json = json.dumps(prev_sum, ensure_ascii=False)

    session.add(
        LakehouseGovernanceEvent(
            public_id=_gen_id("lgov"),
            source_namespace=profile.source_namespace,
            event_type="MIGRATION_ROLLED_BACK",
            from_snapshot_id=row.target_snapshot_id,
            to_snapshot_id=row.baseline_snapshot_id,
            reason=payload.reason.strip(),
            summary_json=json.dumps({"migration_id": row.public_id, "duckdb_local_compatible": True}),
            actor_user_id=current_user.id,
            created_at=now,
        )
    )
    record_central_audit_event_safe(
        session,
        source_namespace=profile.source_namespace,
        event_domain="DATA_PIPELINE",
        event_action="LAKEHOUSE_MIGRATION_ROLLED_BACK",
        outcome="SUCCEEDED",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="lakehouse_migration_run",
        target_id=row.public_id,
        summary_vi=payload.reason.strip(),
    )
    session.commit()
    session.refresh(row)
    uids = {current_user.id}
    if row.actor_user_id:
        uids.add(int(row.actor_user_id))
    return _migration_to_item(row, _lookup_usernames(session, uids))
