"""CONNECT-71 governance, incremental multi-provider sync, CDC intake, schema drift, DLQ replay & reconciliation."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
import secrets
import time
from typing import Any, Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    LateArrivalPolicyError,
    SalesImportConflictError,
    SourceConflictError,
    SourceNotFoundError,
    SourceValidationError,
    TenantAccessDeniedError,
    WebhookAuthError,
)
from app.db.session import session_scope
from app.modules.audit.writer import record_central_audit_event_safe
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.jobs.models import JobSchedule
from app.modules.organization.access import resolve_user_location_scope_from_session
from app.modules.organization.models import OrgLocation
from app.modules.sales.models import SalesImportBatch, SalesOrder
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sources.connector import HttpClientFactory, records_to_canonical_csv
from app.modules.sources.models import (
    DataSource,
    IntegrationApiKey,
    SourceCdcEvent,
    SourceDeadLetterEvent,
    SourceReconciliationRun,
    SourceSchemaSnapshot,
    SourceSyncRun,
    SourceWatermark,
)
from app.modules.sources.schemas import (
    AcknowledgeSchemaDriftRequest,
    CdcBatchIntakeRequest,
    CdcBatchIntakeResponse,
    CdcEventIntakeResultItem,
    DB_CONNECTOR_TYPES,
    POS_ERP_CONNECTOR_TYPES,
    PULL_CONNECTOR_TYPES,
    ReplayDeadLetterRequest,
    ReplayDeadLetterResponse,
    SourceCdcEventItem,
    SourceDeadLetterItem,
    SourceDiscoveryResponse,
    SourceGovernanceResponse,
    SourceReconciliationRunItem,
    SourceSchemaColumn,
    SourceSchemaDriftSummary,
    SourceSchemaSnapshotItem,
    SourceSyncRunItem,
    SourceWatermarkItem,
    SourcesOverviewSummaryResponse,
    SyncTriggerType,
    TriggerBackfillRequest,
    TriggerReconciliationRequest,
    TriggerSourceSyncRequest,
)
from app.modules.sources.sdk import (
    CONNECTOR_REGISTRY,
    DbConnectionFactory,
    classify_schema_drift,
    compute_schema_fingerprint,
)
from app.modules.sources.security import (
    DnsResolverFn,
    decrypt_source_secret,
    hash_integration_key,
    sanitize_dlq_payload,
    verify_webhook_hmac_signature,
)
from app.modules.tenant.context import (
    assert_resource_accessible_in_tenant,
    filter_accessible_resource_ids,
    resolve_execution_tenant_context,
    tenant_tables_exist,
)
from app.modules.tenant.models import Tenant, TenantResourceBinding


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _extract_field_mapping(source: DataSource) -> dict[str, str]:
    try:
        raw_cfg = json.loads(source.config_json or "{}")
    except (ValueError, TypeError):
        return {}
    if isinstance(raw_cfg, dict) and isinstance(raw_cfg.get("field_mapping"), dict):
        return {str(k): str(v) for k, v in raw_cfg["field_mapping"].items()}
    return {}


def _extract_stream_name(source: DataSource) -> str:
    try:
        raw_cfg = json.loads(source.config_json or "{}")
    except (ValueError, TypeError):
        raw_cfg = {}
    if isinstance(raw_cfg, dict):
        if source.connector_type == "CDC_EVENT_INTAKE" and raw_cfg.get("stream_name"):
            return str(raw_cfg["stream_name"])
        if source.connector_type in DB_CONNECTOR_TYPES and raw_cfg.get("source_table"):
            return str(raw_cfg["source_table"])
    return "sales_orders"


def _load_scoped_source(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    source_public_id: str,
    write: bool = False,
    for_update: bool = False,
) -> DataSource:
    from app.modules.sources.service import _ensure_source_access

    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    stmt = select(DataSource).where(
        DataSource.source_namespace == profile.source_namespace,
        DataSource.public_id == source_public_id,
    )
    if for_update:
        stmt = stmt.with_for_update()
    source = session.scalar(stmt)
    if source is None:
        raise SourceNotFoundError()
    _ensure_source_access(source, scope=scope, write=write)
    tenant_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
    )
    assert_resource_accessible_in_tenant(
        session,
        tenant_ctx=tenant_ctx,
        resource_type="SOURCE",
        resource_ref_id=source.public_id,
    )
    return source


def _get_or_create_watermark(
    session: Session,
    *,
    source: DataSource,
    stream_name: str,
    watermark_column: str | None = None,
    tiebreaker_column: str | None = None,
) -> SourceWatermark:
    wm = session.scalar(
        select(SourceWatermark)
        .where(
            SourceWatermark.source_id == source.id,
            SourceWatermark.stream_name == stream_name,
        )
        .with_for_update()
    )
    if wm is not None:
        return wm
    wm = SourceWatermark(
        public_id=_gen_id("swm"),
        source_id=source.id,
        source_namespace=source.source_namespace,
        stream_name=stream_name,
        watermark_column=watermark_column,
        tiebreaker_column=tiebreaker_column,
        late_events_total=0,
        out_of_order_total=0,
    )
    session.add(wm)
    session.flush()
    return wm


def _snapshot_to_item(
    snap: SourceSchemaSnapshot,
    *,
    source_public_id: str,
    acknowledged_by_username: str | None = None,
) -> SourceSchemaSnapshotItem:
    try:
        cols_raw = json.loads(snap.columns_json or "[]")
        cols = [SourceSchemaColumn.model_validate(c) for c in cols_raw] if isinstance(cols_raw, list) else []
    except Exception:
        cols = []
    try:
        drift_raw = json.loads(snap.drift_summary_json or "{}")
        drift = SourceSchemaDriftSummary.model_validate(drift_raw) if isinstance(drift_raw, dict) else SourceSchemaDriftSummary()
    except Exception:
        drift = SourceSchemaDriftSummary()
    return SourceSchemaSnapshotItem(
        snapshot_id=snap.public_id,
        source_id=source_public_id,
        stream_name=snap.stream_name,
        schema_version=snap.schema_version,
        fingerprint_sha256=snap.fingerprint_sha256,
        columns=cols,
        drift_status=snap.drift_status,  # type: ignore[arg-type]
        drift_summary=drift,
        acknowledged_by_username=acknowledged_by_username,
        acknowledged_at=snap.acknowledged_at,
        detected_at=snap.detected_at,
    )


def _record_schema_snapshot_in_tx(
    session: Session,
    *,
    source: DataSource,
    stream_name: str,
    columns: list[SourceSchemaColumn] | tuple[SourceSchemaColumn, ...],
) -> tuple[SourceSchemaSnapshot, bool]:
    latest = session.scalar(
        select(SourceSchemaSnapshot)
        .where(
            SourceSchemaSnapshot.source_id == source.id,
            SourceSchemaSnapshot.stream_name == stream_name,
        )
        .order_by(SourceSchemaSnapshot.schema_version.desc())
        .limit(1)
    )
    prev_cols: list[SourceSchemaColumn] | None = None
    if latest is not None:
        try:
            prev_cols = [SourceSchemaColumn.model_validate(c) for c in json.loads(latest.columns_json or "[]")]
        except Exception:
            prev_cols = None

    drift_status, drift_summary = classify_schema_drift(
        previous_columns=prev_cols,
        current_columns=columns,
        field_mapping=_extract_field_mapping(source),
    )
    fingerprint = compute_schema_fingerprint(columns)
    next_version = (latest.schema_version + 1) if latest is not None else 1

    # Reuse existing snapshot version if fingerprint unchanged and no drift
    if latest is not None and latest.fingerprint_sha256 == fingerprint and drift_status == "UNCHANGED":
        latest.detected_at = _utc_now()
        source.last_schema_fingerprint = fingerprint
        return latest, False

    snap = SourceSchemaSnapshot(
        public_id=_gen_id("sch"),
        source_id=source.id,
        source_namespace=source.source_namespace,
        stream_name=stream_name,
        schema_version=next_version,
        fingerprint_sha256=fingerprint,
        columns_json=json.dumps([c.model_dump(mode="json") for c in columns], ensure_ascii=False),
        drift_status=drift_status,
        drift_summary_json=json.dumps(drift_summary.model_dump(mode="json"), ensure_ascii=False),
        detected_at=_utc_now(),
    )
    session.add(snap)
    session.flush()
    source.last_schema_fingerprint = fingerprint

    should_block = drift_status == "BREAKING" and source.schema_drift_policy == "BLOCK_ON_BREAKING"
    if should_block:
        source.schema_drift_blocked = True
    return snap, should_block


def discover_source_schema(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    source_public_id: str,
    dns_resolver: DnsResolverFn | None = None,
    http_client_factory: HttpClientFactory | None = None,
    db_connection_factory: DbConnectionFactory | None = None,
) -> SourceDiscoveryResponse:
    """Discover schema strictly inside the configured table/endpoint scope and detect drift."""
    source = _load_scoped_source(
        session,
        settings=settings,
        current_user=current_user,
        source_public_id=source_public_id,
        write=True,
        for_update=True,
    )
    if not CONNECTOR_REGISTRY.has(source.connector_type):
        raise SourceValidationError(
            "Chỉ đầu nối đọc chủ động mới hỗ trợ khảo sát cấu trúc cột trong phạm vi được cấp."
        )

    connector = CONNECTOR_REGISTRY.get(source.connector_type)
    raw_cfg = json.loads(source.config_json or "{}")
    secret_plain = (
        decrypt_source_secret(source.secret_ciphertext, settings=settings)
        if source.secret_configured and source.secret_ciphertext
        else None
    )
    started_at = _utc_now()
    try:
        disc = connector.probe_and_discover(
            raw_cfg,
            secret_plaintext=secret_plain,
            settings=settings,
            dns_resolver=dns_resolver,
            http_client_factory=http_client_factory,
            db_connection_factory=db_connection_factory,
        )
    except Exception as exc:
        err_code = str(getattr(exc, "error_code", "SOURCE_DISCOVERY_FAILED"))[:64]
        err_msg = str(getattr(exc, "message", "Không thể khảo sát cấu trúc cột từ nguồn."))[:500]
        session.add(
            SourceSyncRun(
                public_id=_gen_id("srun"),
                source_id=source.id,
                source_namespace=source.source_namespace,
                trigger_type="DISCOVERY",
                status="FAILED",
                cursor_before=source.cursor_value,
                cursor_after=source.cursor_value,
                error_code=err_code,
                error_message=err_msg,
                triggered_by_user_id=current_user.id,
                started_at=started_at,
                finished_at=_utc_now(),
            )
        )
        session.commit()
        raise

    stream_name = _extract_stream_name(source)
    snap, drift_blocked = _record_schema_snapshot_in_tx(
        session,
        source=source,
        stream_name=stream_name,
        columns=disc.columns,
    )
    source.observed_latency_ms = disc.observed_latency_ms
    if drift_blocked:
        session.add(
            SourceDeadLetterEvent(
                public_id=_gen_id("dlq"),
                source_id=source.id,
                source_namespace=source.source_namespace,
                event_key=f"schema_drift:{snap.public_id}",
                failure_stage="SCHEMA_DRIFT",
                error_code="SOURCE_SCHEMA_DRIFT_BLOCKED",
                error_message="Phát hiện thay đổi cấu trúc cột làm gián đoạn ánh xạ; đã khóa đồng bộ chờ xác nhận.",
                sanitized_payload_json=snap.drift_summary_json,
                status="PENDING",
            )
        )

    session.add(
        SourceSyncRun(
            public_id=_gen_id("srun"),
            source_id=source.id,
            source_namespace=source.source_namespace,
            trigger_type="DISCOVERY",
            status="SUCCEEDED",
            cursor_before=source.cursor_value,
            cursor_after=source.cursor_value,
            records_fetched=disc.records_sampled,
            records_committed=0,
            skipped_duplicates=0,
            duration_ms=disc.observed_latency_ms,
            schema_drift_detected=(snap.drift_status in ("ADDITIVE", "BREAKING")),
            triggered_by_user_id=current_user.id,
            started_at=started_at,
            finished_at=_utc_now(),
        )
    )
    record_central_audit_event_safe(
        session,
        source_namespace=source.source_namespace,
        event_domain="DATA_PIPELINE",
        event_action="SOURCE_SCHEMA_DISCOVERED",
        summary_vi=f"Khảo sát cấu trúc cột nguồn '{source.name}' ({len(disc.columns)} cột, trạng thái {snap.drift_status}).",
        severity="WARNING" if snap.drift_status == "BREAKING" else "INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="SOURCE",
        target_id=source.public_id,
        outcome="SUCCEEDED",
    )
    session.commit()
    session.refresh(snap)

    drift_msg_map = {
        "INITIAL": f"Đã ghi nhận cấu trúc ban đầu gồm {len(disc.columns)} cột trong phạm vi được cấp.",
        "UNCHANGED": f"Cấu trúc nguồn ổn định ({len(disc.columns)} cột, không thay đổi).",
        "ADDITIVE": f"Phát hiện bổ sung cột mới ({len(disc.columns)} cột); đồng bộ vẫn an toàn.",
        "BREAKING": (
            "Phát hiện thay đổi cấu trúc cột quan trọng; đã tạm khóa đồng bộ chờ quản trị xác nhận."
            if drift_blocked
            else "Phát hiện thay đổi cấu trúc cột quan trọng; cần rà soát lại ánh xạ trường."
        ),
    }
    return SourceDiscoveryResponse(
        source_id=source.public_id,
        scope_label=disc.scope_label,
        observed_latency_ms=disc.observed_latency_ms,
        records_sampled=disc.records_sampled,
        snapshot=_snapshot_to_item(snap, source_public_id=source.public_id),
        drift_blocked=bool(source.schema_drift_blocked),
        message=drift_msg_map[snap.drift_status],
    )


def execute_pull_connector_sync(
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    source_public_id: str,
    payload: TriggerSourceSyncRequest | TriggerBackfillRequest,
    trigger_type: SyncTriggerType = "MANUAL",
    is_backfill: bool = False,
    preserve_watermark: bool = True,
    wake_worker: Callable[[], None] | None = None,
    dns_resolver: DnsResolverFn | None = None,
    http_client_factory: HttpClientFactory | None = None,
    db_connection_factory: DbConnectionFactory | None = None,
) -> SourceSyncRunItem:
    """Execute bounded incremental pull or historical backfill for any Connector SDK provider."""
    from app.modules.sources.service import (
        _commit_canonical_csv_in_tx,
        _ensure_valid_iso_date_str,
        _run_to_item,
    )

    win_start = _ensure_valid_iso_date_str(payload.window_start, "từ ngày")
    win_end = _ensure_valid_iso_date_str(payload.window_end, "đến ngày")
    if win_start and win_end and win_start > win_end:
        raise SourceValidationError("Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc.")
    idemp_key = payload.idempotency_key.strip() if payload.idempotency_key else None

    profile = resolve_sales_source_profile(settings, None)
    started_at = _utc_now()
    perf_t0 = time.perf_counter()

    with session_scope(settings) as session:
        source = _load_scoped_source(
            session,
            settings=settings,
            current_user=current_user,
            source_public_id=source_public_id,
            write=True,
            for_update=True,
        )
        if source.connector_type not in PULL_CONNECTOR_TYPES:
            raise SourceValidationError("Nguồn dữ liệu này không hỗ trợ kéo đồng bộ chủ động.")
        if source.status == "PAUSED":
            raise SourceConflictError("Nguồn dữ liệu đang tạm dừng.", error_code="SOURCE_PAUSED")
        if source.schema_drift_blocked:
            raise SourceConflictError(
                "Nguồn đang tạm khóa do thay đổi cấu trúc cột quan trọng; hãy xác nhận cấu trúc trước khi chạy lại.",
                error_code="SOURCE_SCHEMA_DRIFT_BLOCKED",
            )

        if idemp_key:
            existing_run = session.scalar(
                select(SourceSyncRun).where(
                    SourceSyncRun.source_id == source.id,
                    SourceSyncRun.idempotency_key == idemp_key,
                    SourceSyncRun.status == "SUCCEEDED",
                )
            )
            if existing_run is not None:
                batch_pub = (
                    session.scalar(
                        select(SalesImportBatch.public_id).where(
                            SalesImportBatch.id == existing_run.sales_import_batch_id
                        )
                    )
                    if existing_run.sales_import_batch_id is not None
                    else None
                )
                return _run_to_item(
                    existing_run,
                    source_public_id=source.public_id,
                    source_name=source.name,
                    batch_public_id=str(batch_pub) if batch_pub else None,
                    triggered_by_username=current_user.username,
                )

        stream_name = _extract_stream_name(source)
        raw_cfg = json.loads(source.config_json or "{}")
        wm = session.scalar(
            select(SourceWatermark).where(
                SourceWatermark.source_id == source.id,
                SourceWatermark.stream_name == stream_name,
            )
        )
        secret_plain = (
            decrypt_source_secret(source.secret_ciphertext, settings=settings)
            if source.secret_configured and source.secret_ciphertext
            else None
        )
        connector_type = source.connector_type
        cursor_before = source.cursor_value
        wm_before = wm.watermark_value if wm is not None else source.cursor_value
        tb_before = wm.tiebreaker_value if wm is not None else None
        source_db_id = source.id
        source_name_str = source.name
        source_pub_str = source.public_id
        field_mapping = _extract_field_mapping(source)

    connector = CONNECTOR_REGISTRY.get(connector_type)
    try:
        fetch_res = connector.fetch_incremental(
            raw_cfg,
            secret_plaintext=secret_plain,
            settings=settings,
            cursor=cursor_before,
            watermark_value=wm_before,
            tiebreaker_value=tb_before,
            window_start=win_start,
            window_end=win_end,
            is_backfill=is_backfill,
            dns_resolver=dns_resolver,
            http_client_factory=http_client_factory,
            db_connection_factory=db_connection_factory,
        )

        with session_scope(settings) as tx:
            src_locked = tx.scalar(
                select(DataSource).where(DataSource.id == source_db_id).with_for_update()
            )
            assert src_locked is not None
            now = _utc_now()
            total_duration_ms = max(fetch_res.observed_latency_ms, int((time.perf_counter() - perf_t0) * 1000))
            lag_seconds = (
                max(0, int((now - fetch_res.max_source_event_ts).total_seconds()))
                if fetch_res.max_source_event_ts is not None
                else None
            )

            drift_detected = False
            if fetch_res.detected_columns:
                snap, drift_blocked = _record_schema_snapshot_in_tx(
                    tx,
                    source=src_locked,
                    stream_name=stream_name,
                    columns=fetch_res.detected_columns,
                )
                drift_detected = snap.drift_status in ("ADDITIVE", "BREAKING")
                if drift_blocked:
                    tx.add(
                        SourceDeadLetterEvent(
                            public_id=_gen_id("dlq"),
                            source_id=src_locked.id,
                            source_namespace=src_locked.source_namespace,
                            event_key=f"sync_drift:{snap.public_id}",
                            failure_stage="SCHEMA_DRIFT",
                            error_code="SOURCE_SCHEMA_DRIFT_BLOCKED",
                            error_message="Thay đổi cấu trúc cột nguồn vi phạm chính sách BLOCK_ON_BREAKING.",
                            sanitized_payload_json=snap.drift_summary_json,
                            status="PENDING",
                        )
                    )
                    tx.commit()
                    raise SourceConflictError(
                        "Phát hiện thay đổi cấu trúc cột quan trọng; đã tạm dừng đồng bộ chờ xác nhận.",
                        error_code="SOURCE_SCHEMA_DRIFT_BLOCKED",
                    )

            wm_col = str(raw_cfg.get("watermark_column")) if isinstance(raw_cfg, dict) and raw_cfg.get("watermark_column") else None
            tb_col = str(raw_cfg.get("tiebreaker_column")) if isinstance(raw_cfg, dict) and raw_cfg.get("tiebreaker_column") else None
            wm_row = _get_or_create_watermark(
                tx,
                source=src_locked,
                stream_name=stream_name,
                watermark_column=wm_col,
                tiebreaker_column=tb_col,
            )

            inserted_orders = 0
            skipped_dups = 0
            batch_db_id: int | None = None
            batch_public_id: str | None = None

            if len(fetch_res.rows) > 0:
                csv_text = records_to_canonical_csv(
                    fetch_res.rows,
                    field_mapping=field_mapping,
                )
                batch, inserted_orders, skipped_dups = _commit_canonical_csv_in_tx(
                    tx,
                    settings=settings,
                    profile=profile,
                    actor_user_id=current_user.id,
                    csv_text=csv_text,
                    source_filename=f"sync_{src_locked.public_id}.csv",
                )
                batch_db_id = batch.id
                batch_public_id = batch.public_id

            # Monotonic cursor/watermark advancement (backfill with preserve_watermark never regresses cursor)
            if is_backfill and preserve_watermark:
                next_cursor = src_locked.cursor_value
            else:
                next_cursor = fetch_res.next_cursor or src_locked.cursor_value
                src_locked.cursor_value = next_cursor
                if fetch_res.watermark_value:
                    wm_row.watermark_value = fetch_res.watermark_value
                if fetch_res.tiebreaker_value:
                    wm_row.tiebreaker_value = fetch_res.tiebreaker_value

            if fetch_res.max_source_event_ts is not None:
                if wm_row.last_event_ts is None or fetch_res.max_source_event_ts > wm_row.last_event_ts:
                    wm_row.last_event_ts = fetch_res.max_source_event_ts
            wm_row.last_committed_at = now
            wm_row.observed_lag_seconds = lag_seconds
            wm_row.updated_at = now

            src_locked.last_sync_at = now
            src_locked.last_sync_status = "SUCCEEDED"
            src_locked.status = "ACTIVE"
            src_locked.last_error_code = None
            src_locked.last_error_message = None
            src_locked.observed_latency_ms = total_duration_ms
            if lag_seconds is not None:
                src_locked.observed_lag_seconds = lag_seconds
            src_locked.total_synced_records += inserted_orders

            run_row = SourceSyncRun(
                public_id=_gen_id("srun"),
                source_id=src_locked.id,
                source_namespace=src_locked.source_namespace,
                trigger_type="BACKFILL" if is_backfill else trigger_type,
                status="SUCCEEDED",
                cursor_before=cursor_before,
                cursor_after=next_cursor,
                window_start=win_start,
                window_end=win_end,
                records_fetched=len(fetch_res.rows),
                records_committed=inserted_orders,
                skipped_duplicates=skipped_dups,
                duration_ms=total_duration_ms,
                source_lag_seconds=lag_seconds,
                late_events_count=0,
                schema_drift_detected=drift_detected,
                is_backfill=is_backfill,
                sales_import_batch_id=batch_db_id,
                idempotency_key=idemp_key,
                triggered_by_user_id=current_user.id,
                started_at=started_at,
                finished_at=now,
            )
            tx.add(run_row)
            record_central_audit_event_safe(
                tx,
                source_namespace=src_locked.source_namespace,
                event_domain="DATA_PIPELINE",
                event_action="SOURCE_BACKFILL_SUCCEEDED" if is_backfill else "SOURCE_SYNC_SUCCEEDED",
                summary_vi=(
                    f"{'Kéo bù kỳ cũ' if is_backfill else 'Đồng bộ'} nguồn '{src_locked.name}': "
                    f"đọc {len(fetch_res.rows)}, lưu {inserted_orders} đơn mới, bỏ qua {skipped_dups} trùng lặp ({total_duration_ms} ms)."
                ),
                severity="INFO",
                actor_user_id=current_user.id,
                actor_username=current_user.username,
                actor_role=current_user.role,
                target_type="SOURCE",
                target_id=src_locked.public_id,
                outcome="SUCCEEDED",
            )
            tx.commit()
            tx.refresh(run_row)

        if wake_worker is not None and inserted_orders > 0:
            wake_worker()

        return _run_to_item(
            run_row,
            source_public_id=source_pub_str,
            source_name=source_name_str,
            batch_public_id=batch_public_id,
            triggered_by_username=current_user.username,
        )
    except Exception as exc:
        err_code = str(getattr(exc, "error_code", "SOURCE_SYNC_FAILED"))[:64]
        err_msg = str(getattr(exc, "message", "Đồng bộ thất bại; con trỏ dữ liệu được giữ nguyên."))[:500]
        total_duration_ms = max(1, int((time.perf_counter() - perf_t0) * 1000))
        with session_scope(settings) as err_tx:
            src_err = err_tx.scalar(select(DataSource).where(DataSource.id == source_db_id))
            if src_err is not None:
                src_err.last_sync_at = _utc_now()
                src_err.last_sync_status = "FAILED"
                src_err.last_error_code = err_code
                src_err.last_error_message = err_msg
                src_err.observed_latency_ms = total_duration_ms
                failed_run = SourceSyncRun(
                    public_id=_gen_id("srun"),
                    source_id=src_err.id,
                    source_namespace=src_err.source_namespace,
                    trigger_type="BACKFILL" if is_backfill else trigger_type,
                    status="FAILED",
                    cursor_before=cursor_before,
                    cursor_after=cursor_before,
                    window_start=win_start,
                    window_end=win_end,
                    duration_ms=total_duration_ms,
                    is_backfill=is_backfill,
                    error_code=err_code,
                    error_message=err_msg,
                    triggered_by_user_id=current_user.id,
                    started_at=started_at,
                    finished_at=_utc_now(),
                )
                err_tx.add(failed_run)
                err_tx.flush()
                if isinstance(exc, (SalesImportConflictError, LateArrivalPolicyError, SourceValidationError)):
                    stage = (
                        "CONFLICT"
                        if isinstance(exc, SalesImportConflictError)
                        else ("LATE_ARRIVAL" if isinstance(exc, LateArrivalPolicyError) else "VALIDATION")
                    )
                    err_tx.add(
                        SourceDeadLetterEvent(
                            public_id=_gen_id("dlq"),
                            source_id=src_err.id,
                            source_namespace=src_err.source_namespace,
                            sync_run_id=failed_run.id,
                            event_key=f"sync_run:{failed_run.public_id}",
                            failure_stage=stage,
                            error_code=err_code,
                            error_message=err_msg,
                            sanitized_payload_json=json.dumps(
                                {"window_start": win_start, "window_end": win_end, "cursor_before": cursor_before},
                                ensure_ascii=False,
                            ),
                            status="PENDING",
                        )
                    )
                err_tx.commit()
        raise


def _verify_machine_integration_key(
    session: Session,
    *,
    source: DataSource,
    integration_key_header: str | None,
    required_scopes: tuple[str, ...],
) -> int | None:
    if integration_key_header is None or not integration_key_header.strip():
        return None
    digest = hash_integration_key(integration_key_header)
    key_row = session.scalar(
        select(IntegrationApiKey).where(IntegrationApiKey.key_hash_sha256 == digest)
    )
    now = _utc_now()
    if (
        key_row is None
        or not key_row.is_active
        or key_row.source_namespace != source.source_namespace
        or (key_row.expires_at is not None and key_row.expires_at <= now)
    ):
        raise WebhookAuthError("Khóa tích hợp X-Integration-Key không hợp lệ hoặc đã thu hồi.")
    try:
        key_scopes = json.loads(key_row.scopes_json)
    except (ValueError, TypeError):
        key_scopes = []
    if not any(sc in key_scopes for sc in required_scopes):
        raise WebhookAuthError("Khóa tích hợp không có phạm vi quyền tiếp nhận sự kiện.")
    if (
        key_row.location_id is not None
        and source.location_id is not None
        and key_row.location_id != source.location_id
    ):
        raise WebhookAuthError("Khóa tích hợp không thuộc phạm vi chi nhánh của nguồn tiếp nhận.")
    if tenant_tables_exist(session):
        src_binding = session.scalar(
            select(TenantResourceBinding.tenant_id).where(
                TenantResourceBinding.resource_type == "SOURCE",
                TenantResourceBinding.resource_ref_id == source.public_id,
                TenantResourceBinding.is_active.is_(True),
            )
        )
        key_binding = session.scalar(
            select(TenantResourceBinding.tenant_id).where(
                TenantResourceBinding.resource_type == "API_KEY",
                TenantResourceBinding.resource_ref_id == key_row.public_id,
                TenantResourceBinding.is_active.is_(True),
            )
        )
        if src_binding is not None or key_binding is not None:
            default_tid = session.scalar(
                select(Tenant.id).where(Tenant.tenant_code == "default_retail")
            )
            eff_src_tid = src_binding if src_binding is not None else default_tid
            eff_key_tid = key_binding if key_binding is not None else default_tid
            if eff_src_tid != eff_key_tid:
                raise TenantAccessDeniedError(
                    "Khóa tích hợp thuộc tổ chức khác; đã từ chối tiếp nhận sự kiện CDC.",
                    error_code="TENANT_CROSS_ACCESS_DENIED",
                )
    key_row.last_used_at = now
    return key_row.created_by_user_id


def process_cdc_event_batch(
    session: Session,
    *,
    settings: Settings,
    source_public_id: str,
    timestamp_header: str | None,
    signature_header: str | None,
    integration_key_header: str | None,
    raw_body: bytes,
    payload: CdcBatchIntakeRequest,
    wake_worker: Callable[[], None] | None = None,
) -> CdcBatchIntakeResponse:
    """Authenticate signed CDC batch, enforce exactly-once event_id, ordering, late-event & DLQ rules."""
    from app.modules.sources.service import (
        _commit_canonical_csv_in_tx,
        _resolve_batch_actor_user_id,
    )

    perf_t0 = time.perf_counter()
    started_at = _utc_now()
    profile = resolve_sales_source_profile(settings, None)
    source = session.scalar(
        select(DataSource)
        .where(
            DataSource.source_namespace == profile.source_namespace,
            DataSource.public_id == source_public_id,
        )
        .with_for_update()
    )
    if source is None:
        raise SourceNotFoundError()
    if source.connector_type != "CDC_EVENT_INTAKE":
        raise SourceValidationError("Nguồn này không phải đầu nối tiếp nhận sự kiện CDC.")
    if source.status == "PAUSED":
        raise SourceConflictError("Nguồn tiếp nhận sự kiện đang tạm dừng.", error_code="SOURCE_PAUSED")
    if not source.secret_configured or not source.secret_ciphertext:
        raise WebhookAuthError("Nguồn CDC chưa cấu hình khóa bí mật ký xác thực.")

    webhook_secret = decrypt_source_secret(source.secret_ciphertext, settings=settings)
    verify_webhook_hmac_signature(
        webhook_secret=webhook_secret,
        timestamp_header=timestamp_header,
        signature_header=signature_header,
        raw_body=raw_body,
    )
    api_key_owner_id = _verify_machine_integration_key(
        session,
        source=source,
        integration_key_header=integration_key_header,
        required_scopes=("sources:cdc_ingest", "sources:webhook_ingest"),
    )

    try:
        cdc_cfg = json.loads(source.config_json or "{}")
    except (ValueError, TypeError):
        cdc_cfg = {}
    default_stream = str(cdc_cfg.get("stream_name") or "sales_orders")
    expected_schema_ver = str(cdc_cfg.get("expected_schema_version") or "v1")
    max_lateness_seconds = int(cdc_cfg.get("max_lateness_seconds") or 86400)
    allowed_ops = set(cdc_cfg.get("allowed_operations") or ["INSERT", "UPDATE", "UPSERT", "DELETE", "SNAPSHOT"])
    field_mapping = _extract_field_mapping(source)
    actor_id = _resolve_batch_actor_user_id(session, api_key_owner_id or source.created_by_user_id)

    wm = _get_or_create_watermark(
        session,
        source=source,
        stream_name=default_stream,
        watermark_column="event_ts",
        tiebreaker_column="sequence_no",
    )

    now = _utc_now()
    results: list[CdcEventIntakeResultItem] = []
    committed_count = 0
    duplicate_count = 0
    quarantined_count = 0
    dead_lettered_count = 0
    late_count = 0
    out_of_order_count = 0
    total_orders_inserted = 0
    max_lag_seen: int | None = None

    for item in payload.events:
        cleaned_event_id = item.event_id.strip()
        event_ts = (
            item.event_ts.astimezone(timezone.utc)
            if item.event_ts.tzinfo
            else item.event_ts.replace(tzinfo=timezone.utc)
        )
        stream_name = item.stream_name or default_stream
        lag_sec = max(0, int((now - event_ts).total_seconds()))
        if max_lag_seen is None or lag_sec > max_lag_seen:
            max_lag_seen = lag_sec

        # 1. Exactly-once idempotency by (source_id, event_id)
        existing_evt = session.scalar(
            select(SourceCdcEvent).where(
                SourceCdcEvent.source_id == source.id,
                SourceCdcEvent.event_id == cleaned_event_id,
            )
        )
        if existing_evt is not None:
            duplicate_count += 1
            results.append(
                CdcEventIntakeResultItem(
                    cdc_event_id=existing_evt.public_id,
                    event_id=cleaned_event_id,
                    operation=item.operation,
                    status="DUPLICATE_IGNORED",
                    is_late_event=bool(existing_evt.is_late_event),
                    is_out_of_order=bool(existing_evt.is_out_of_order),
                    observed_lag_seconds=existing_evt.observed_lag_seconds,
                    records_committed=0,
                    message="Sự kiện đã được ghi nhận trước đó; bỏ qua phát lại an toàn.",
                )
            )
            continue

        is_out_of_order = False
        if item.sequence_no is not None and wm.last_sequence_no is not None and item.sequence_no <= wm.last_sequence_no:
            is_out_of_order = True
        elif wm.last_event_ts is not None and event_ts < wm.last_event_ts:
            is_out_of_order = True

        is_late = lag_sec > max_lateness_seconds or (
            wm.last_event_ts is not None and event_ts < (wm.last_event_ts - timedelta(seconds=60))
        )
        if is_out_of_order:
            out_of_order_count += 1
            wm.out_of_order_total += 1
        if is_late:
            late_count += 1
            wm.late_events_total += 1

        event_payload_sha = hashlib.sha256(
            json.dumps(item.model_dump(mode="json"), sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()

        # 2. Check allowed operation & schema version policy
        if item.operation not in allowed_ops:
            evt_row = SourceCdcEvent(
                public_id=_gen_id("cdc"),
                source_id=source.id,
                source_namespace=source.source_namespace,
                stream_name=stream_name,
                event_id=cleaned_event_id,
                sequence_no=item.sequence_no,
                operation=item.operation,
                event_ts=event_ts,
                received_at=now,
                observed_lag_seconds=lag_sec,
                is_late_event=is_late,
                is_out_of_order=is_out_of_order,
                schema_version_label=item.schema_version,
                payload_sha256=event_payload_sha,
                status="DEAD_LETTERED",
                error_code="CDC_OPERATION_NOT_ALLOWED",
                error_message=f"Thao tác {item.operation} không nằm trong danh sách cho phép.",
            )
            session.add(evt_row)
            session.flush()
            dlq_row = SourceDeadLetterEvent(
                public_id=_gen_id("dlq"),
                source_id=source.id,
                source_namespace=source.source_namespace,
                cdc_event_id=evt_row.id,
                event_key=cleaned_event_id,
                failure_stage="VALIDATION",
                error_code="CDC_OPERATION_NOT_ALLOWED",
                error_message=evt_row.error_message or "",
                sanitized_payload_json=json.dumps(sanitize_dlq_payload(item.model_dump(mode="json")), ensure_ascii=False),
                status="PENDING",
            )
            session.add(dlq_row)
            dead_lettered_count += 1
            results.append(
                CdcEventIntakeResultItem(
                    cdc_event_id=evt_row.public_id,
                    event_id=cleaned_event_id,
                    operation=item.operation,
                    status="DEAD_LETTERED",
                    is_late_event=is_late,
                    is_out_of_order=is_out_of_order,
                    observed_lag_seconds=lag_sec,
                    records_committed=0,
                    dlq_id=dlq_row.public_id,
                    message="Thao tác sự kiện không được phép; đã chuyển hàng đợi xử lý lại.",
                )
            )
            continue

        if (
            item.schema_version
            and expected_schema_ver
            and item.schema_version != expected_schema_ver
            and source.schema_drift_policy == "BLOCK_ON_BREAKING"
        ):
            evt_row = SourceCdcEvent(
                public_id=_gen_id("cdc"),
                source_id=source.id,
                source_namespace=source.source_namespace,
                stream_name=stream_name,
                event_id=cleaned_event_id,
                sequence_no=item.sequence_no,
                operation=item.operation,
                event_ts=event_ts,
                received_at=now,
                observed_lag_seconds=lag_sec,
                is_late_event=is_late,
                is_out_of_order=is_out_of_order,
                schema_version_label=item.schema_version,
                payload_sha256=event_payload_sha,
                status="DEAD_LETTERED",
                error_code="CDC_SCHEMA_VERSION_MISMATCH",
                error_message=f"Phiên bản cấu trúc sự kiện '{item.schema_version}' khác mức kỳ vọng '{expected_schema_ver}'.",
            )
            session.add(evt_row)
            session.flush()
            dlq_row = SourceDeadLetterEvent(
                public_id=_gen_id("dlq"),
                source_id=source.id,
                source_namespace=source.source_namespace,
                cdc_event_id=evt_row.id,
                event_key=cleaned_event_id,
                failure_stage="SCHEMA_DRIFT",
                error_code="CDC_SCHEMA_VERSION_MISMATCH",
                error_message=evt_row.error_message or "",
                sanitized_payload_json=json.dumps(sanitize_dlq_payload(item.model_dump(mode="json")), ensure_ascii=False),
                status="PENDING",
            )
            session.add(dlq_row)
            dead_lettered_count += 1
            results.append(
                CdcEventIntakeResultItem(
                    cdc_event_id=evt_row.public_id,
                    event_id=cleaned_event_id,
                    operation=item.operation,
                    status="DEAD_LETTERED",
                    is_late_event=is_late,
                    is_out_of_order=is_out_of_order,
                    observed_lag_seconds=lag_sec,
                    records_committed=0,
                    dlq_id=dlq_row.public_id,
                    message="Lệch phiên bản cấu trúc sự kiện; đã đưa vào hàng đợi chờ xác nhận.",
                )
            )
            continue

        # 3. DELETE tombstones never silently erase historical retail transactions -> quarantine + DLQ
        if item.operation == "DELETE":
            evt_row = SourceCdcEvent(
                public_id=_gen_id("cdc"),
                source_id=source.id,
                source_namespace=source.source_namespace,
                stream_name=stream_name,
                event_id=cleaned_event_id,
                sequence_no=item.sequence_no,
                operation="DELETE",
                event_ts=event_ts,
                received_at=now,
                observed_lag_seconds=lag_sec,
                is_late_event=is_late,
                is_out_of_order=is_out_of_order,
                schema_version_label=item.schema_version,
                payload_sha256=event_payload_sha,
                status="QUARANTINED",
                error_code="CDC_DELETE_TOMBSTONE_QUARANTINED",
                error_message="Yêu cầu xóa giao dịch lịch sử được cách ly để đối soát thay vì xóa âm thầm.",
            )
            session.add(evt_row)
            session.flush()
            dlq_row = SourceDeadLetterEvent(
                public_id=_gen_id("dlq"),
                source_id=source.id,
                source_namespace=source.source_namespace,
                cdc_event_id=evt_row.id,
                event_key=cleaned_event_id,
                failure_stage="TOMBSTONE",
                error_code="CDC_DELETE_TOMBSTONE_QUARANTINED",
                error_message=evt_row.error_message or "",
                sanitized_payload_json=json.dumps(sanitize_dlq_payload(item.before or item.after or {}), ensure_ascii=False),
                status="PENDING",
            )
            session.add(dlq_row)
            quarantined_count += 1
            results.append(
                CdcEventIntakeResultItem(
                    cdc_event_id=evt_row.public_id,
                    event_id=cleaned_event_id,
                    operation="DELETE",
                    status="QUARANTINED",
                    is_late_event=is_late,
                    is_out_of_order=is_out_of_order,
                    observed_lag_seconds=lag_sec,
                    records_committed=0,
                    dlq_id=dlq_row.public_id,
                    message="Sự kiện xóa đã được cách ly sang danh sách đối soát, không xóa giao dịch lịch sử.",
                )
            )
            continue

        # 4. INSERT / UPDATE / UPSERT / SNAPSHOT -> atomic per-event savepoint commit
        if not item.after or not isinstance(item.after, dict):
            evt_row = SourceCdcEvent(
                public_id=_gen_id("cdc"),
                source_id=source.id,
                source_namespace=source.source_namespace,
                stream_name=stream_name,
                event_id=cleaned_event_id,
                sequence_no=item.sequence_no,
                operation=item.operation,
                event_ts=event_ts,
                received_at=now,
                observed_lag_seconds=lag_sec,
                is_late_event=is_late,
                is_out_of_order=is_out_of_order,
                schema_version_label=item.schema_version,
                payload_sha256=event_payload_sha,
                status="DEAD_LETTERED",
                error_code="CDC_MISSING_AFTER_PAYLOAD",
                error_message="Sự kiện thiếu dữ liệu bản ghi mới (after).",
            )
            session.add(evt_row)
            session.flush()
            dlq_row = SourceDeadLetterEvent(
                public_id=_gen_id("dlq"),
                source_id=source.id,
                source_namespace=source.source_namespace,
                cdc_event_id=evt_row.id,
                event_key=cleaned_event_id,
                failure_stage="VALIDATION",
                error_code="CDC_MISSING_AFTER_PAYLOAD",
                error_message=evt_row.error_message or "",
                sanitized_payload_json="{}",
                status="PENDING",
            )
            session.add(dlq_row)
            dead_lettered_count += 1
            results.append(
                CdcEventIntakeResultItem(
                    cdc_event_id=evt_row.public_id,
                    event_id=cleaned_event_id,
                    operation=item.operation,
                    status="DEAD_LETTERED",
                    is_late_event=is_late,
                    is_out_of_order=is_out_of_order,
                    observed_lag_seconds=lag_sec,
                    records_committed=0,
                    dlq_id=dlq_row.public_id,
                    message="Thiếu nội dung đơn hàng; đã chuyển sang hàng đợi khôi phục.",
                )
            )
            continue

        try:
            with session.begin_nested():
                csv_text = records_to_canonical_csv([item.after], field_mapping=field_mapping)
                batch, inserted_orders, _skipped = _commit_canonical_csv_in_tx(
                    session,
                    settings=settings,
                    profile=profile,
                    actor_user_id=actor_id,
                    csv_text=csv_text,
                    source_filename=f"cdc_{source.public_id}_{cleaned_event_id[:24]}.csv",
                )
            evt_row = SourceCdcEvent(
                public_id=_gen_id("cdc"),
                source_id=source.id,
                source_namespace=source.source_namespace,
                stream_name=stream_name,
                event_id=cleaned_event_id,
                sequence_no=item.sequence_no,
                operation=item.operation,
                event_ts=event_ts,
                received_at=now,
                observed_lag_seconds=lag_sec,
                is_late_event=is_late,
                is_out_of_order=is_out_of_order,
                schema_version_label=item.schema_version,
                payload_sha256=event_payload_sha,
                status="COMMITTED",
                sales_import_batch_id=batch.id,
            )
            session.add(evt_row)
            session.flush()
            committed_count += 1
            total_orders_inserted += inserted_orders
            if item.sequence_no is not None and (wm.last_sequence_no is None or item.sequence_no > wm.last_sequence_no):
                wm.last_sequence_no = item.sequence_no
            if wm.last_event_ts is None or event_ts > wm.last_event_ts:
                wm.last_event_ts = event_ts
                wm.watermark_value = event_ts.isoformat()
            if item.sequence_no is not None:
                wm.tiebreaker_value = str(wm.last_sequence_no)
            wm.last_committed_at = now
            wm.observed_lag_seconds = lag_sec
            wm.updated_at = now
            results.append(
                CdcEventIntakeResultItem(
                    cdc_event_id=evt_row.public_id,
                    event_id=cleaned_event_id,
                    operation=item.operation,
                    status="COMMITTED",
                    is_late_event=is_late,
                    is_out_of_order=is_out_of_order,
                    observed_lag_seconds=lag_sec,
                    records_committed=inserted_orders,
                    message="Đã ghi nhận sự kiện vào sổ bán hàng an toàn.",
                )
            )
        except (SalesImportConflictError, LateArrivalPolicyError, SourceValidationError) as exc:
            stage = (
                "CONFLICT"
                if isinstance(exc, SalesImportConflictError)
                else ("LATE_ARRIVAL" if isinstance(exc, LateArrivalPolicyError) else "VALIDATION")
            )
            err_code = str(getattr(exc, "error_code", "CDC_EVENT_REJECTED"))[:64]
            err_msg = str(getattr(exc, "message", "Sự kiện không vượt qua kiểm định dữ liệu."))[:500]
            evt_row = SourceCdcEvent(
                public_id=_gen_id("cdc"),
                source_id=source.id,
                source_namespace=source.source_namespace,
                stream_name=stream_name,
                event_id=cleaned_event_id,
                sequence_no=item.sequence_no,
                operation=item.operation,
                event_ts=event_ts,
                received_at=now,
                observed_lag_seconds=lag_sec,
                is_late_event=is_late,
                is_out_of_order=is_out_of_order,
                schema_version_label=item.schema_version,
                payload_sha256=event_payload_sha,
                status="DEAD_LETTERED",
                error_code=err_code,
                error_message=err_msg,
            )
            session.add(evt_row)
            session.flush()
            dlq_row = SourceDeadLetterEvent(
                public_id=_gen_id("dlq"),
                source_id=source.id,
                source_namespace=source.source_namespace,
                cdc_event_id=evt_row.id,
                event_key=cleaned_event_id,
                failure_stage=stage,
                error_code=err_code,
                error_message=err_msg,
                sanitized_payload_json=json.dumps(sanitize_dlq_payload(item.after), ensure_ascii=False),
                status="PENDING",
            )
            session.add(dlq_row)
            dead_lettered_count += 1
            results.append(
                CdcEventIntakeResultItem(
                    cdc_event_id=evt_row.public_id,
                    event_id=cleaned_event_id,
                    operation=item.operation,
                    status="DEAD_LETTERED",
                    is_late_event=is_late,
                    is_out_of_order=is_out_of_order,
                    observed_lag_seconds=lag_sec,
                    records_committed=0,
                    dlq_id=dlq_row.public_id,
                    message=err_msg,
                )
            )

    duration_ms = max(1, int((time.perf_counter() - perf_t0) * 1000))
    source.last_sync_at = now
    source.last_sync_status = "SUCCEEDED"
    source.last_error_code = None
    source.last_error_message = None
    source.observed_latency_ms = duration_ms
    if max_lag_seen is not None:
        source.observed_lag_seconds = max_lag_seen
    source.cursor_value = wm.watermark_value or source.cursor_value
    source.total_synced_records += total_orders_inserted

    run_row = SourceSyncRun(
        public_id=_gen_id("srun"),
        source_id=source.id,
        source_namespace=source.source_namespace,
        trigger_type="CDC",
        status="SUCCEEDED",
        cursor_before=wm.watermark_value,
        cursor_after=wm.watermark_value,
        records_fetched=len(payload.events),
        records_committed=total_orders_inserted,
        skipped_duplicates=duplicate_count,
        duration_ms=duration_ms,
        source_lag_seconds=max_lag_seen,
        late_events_count=late_count,
        triggered_by_user_id=actor_id,
        started_at=started_at,
        finished_at=now,
    )
    session.add(run_row)
    record_central_audit_event_safe(
        session,
        source_namespace=source.source_namespace,
        event_domain="DATA_PIPELINE",
        event_action="SOURCE_CDC_BATCH_PROCESSED",
        summary_vi=(
            f"Tiếp nhận lô CDC nguồn '{source.name}': {len(payload.events)} sự kiện "
            f"(ghi nhận {committed_count}, trùng {duplicate_count}, cách ly {quarantined_count}, lỗi {dead_lettered_count})."
        ),
        severity="WARNING" if (dead_lettered_count > 0 or quarantined_count > 0) else "INFO",
        actor_user_id=actor_id,
        actor_username="cdc_intake",
        actor_role="system",
        target_type="SOURCE",
        target_id=source.public_id,
        outcome="SUCCEEDED",
    )
    session.commit()

    if wake_worker is not None and total_orders_inserted > 0:
        wake_worker()

    return CdcBatchIntakeResponse(
        source_id=source.public_id,
        run_id=run_row.public_id,
        events_received=len(payload.events),
        committed_count=committed_count,
        duplicate_ignored_count=duplicate_count,
        quarantined_count=quarantined_count,
        dead_lettered_count=dead_lettered_count,
        late_events_count=late_count,
        out_of_order_count=out_of_order_count,
        observed_latency_ms=duration_ms,
        max_observed_lag_seconds=max_lag_seen,
        results=results,
    )


def get_source_governance(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    source_public_id: str,
) -> SourceGovernanceResponse:
    from app.modules.sources.service import _source_to_public

    source = _load_scoped_source(
        session,
        settings=settings,
        current_user=current_user,
        source_public_id=source_public_id,
        write=False,
    )
    loc = session.scalar(select(OrgLocation).where(OrgLocation.id == source.location_id)) if source.location_id else None
    creator = session.scalar(select(AuthUser.username).where(AuthUser.id == source.created_by_user_id)) if source.created_by_user_id else None

    wm_rows = session.scalars(
        select(SourceWatermark)
        .where(SourceWatermark.source_id == source.id)
        .order_by(SourceWatermark.updated_at.desc())
    ).all()
    snap_rows = session.execute(
        select(SourceSchemaSnapshot, AuthUser.username)
        .outerjoin(AuthUser, SourceSchemaSnapshot.acknowledged_by_user_id == AuthUser.id)
        .where(SourceSchemaSnapshot.source_id == source.id)
        .order_by(SourceSchemaSnapshot.schema_version.desc())
        .limit(20)
    ).all()
    cdc_rows = session.execute(
        select(SourceCdcEvent, SalesImportBatch.public_id)
        .outerjoin(SalesImportBatch, SourceCdcEvent.sales_import_batch_id == SalesImportBatch.id)
        .where(SourceCdcEvent.source_id == source.id)
        .order_by(SourceCdcEvent.received_at.desc(), SourceCdcEvent.id.desc())
        .limit(30)
    ).all()
    dlq_rows = session.execute(
        select(SourceDeadLetterEvent, AuthUser.username)
        .outerjoin(AuthUser, SourceDeadLetterEvent.resolved_by_user_id == AuthUser.id)
        .where(SourceDeadLetterEvent.source_id == source.id)
        .order_by(SourceDeadLetterEvent.created_at.desc(), SourceDeadLetterEvent.id.desc())
        .limit(30)
    ).all()
    recon_rows = session.execute(
        select(SourceReconciliationRun, AuthUser.username)
        .outerjoin(AuthUser, SourceReconciliationRun.triggered_by_user_id == AuthUser.id)
        .where(SourceReconciliationRun.source_id == source.id)
        .order_by(SourceReconciliationRun.created_at.desc(), SourceReconciliationRun.id.desc())
        .limit(20)
    ).all()

    pending_dlq = sum(1 for row, _ in dlq_rows if row.status == "PENDING")

    return SourceGovernanceResponse(
        source=_source_to_public(
            source,
            location_public_id=loc.public_id if loc else None,
            location_name=loc.location_name if loc else None,
            created_by_username=str(creator) if creator else None,
            pending_dead_letters_count=pending_dlq,
        ),
        watermarks=[
            SourceWatermarkItem(
                watermark_id=w.public_id,
                stream_name=w.stream_name,
                watermark_column=w.watermark_column,
                watermark_value=w.watermark_value,
                tiebreaker_column=w.tiebreaker_column,
                tiebreaker_value=w.tiebreaker_value,
                last_sequence_no=w.last_sequence_no,
                last_event_ts=w.last_event_ts,
                last_committed_at=w.last_committed_at,
                observed_lag_seconds=w.observed_lag_seconds,
                late_events_total=w.late_events_total,
                out_of_order_total=w.out_of_order_total,
                updated_at=w.updated_at,
            )
            for w in wm_rows
        ],
        schema_snapshots=[
            _snapshot_to_item(
                snap,
                source_public_id=source.public_id,
                acknowledged_by_username=str(uname) if uname else None,
            )
            for snap, uname in snap_rows
        ],
        recent_cdc_events=[
            SourceCdcEventItem(
                cdc_event_id=evt.public_id,
                stream_name=evt.stream_name,
                event_id=evt.event_id,
                sequence_no=evt.sequence_no,
                operation=evt.operation,  # type: ignore[arg-type]
                event_ts=evt.event_ts,
                received_at=evt.received_at,
                observed_lag_seconds=evt.observed_lag_seconds,
                is_late_event=bool(evt.is_late_event),
                is_out_of_order=bool(evt.is_out_of_order),
                schema_version_label=evt.schema_version_label,
                status=evt.status,  # type: ignore[arg-type]
                import_id=str(batch_pub) if batch_pub else None,
                error_code=evt.error_code,
                error_message=evt.error_message,
            )
            for evt, batch_pub in cdc_rows
        ],
        dead_letters=[
            SourceDeadLetterItem(
                dlq_id=d.public_id,
                source_id=source.public_id,
                event_key=d.event_key,
                failure_stage=d.failure_stage,  # type: ignore[arg-type]
                error_code=d.error_code,
                error_message=d.error_message,
                sanitized_payload=json.loads(d.sanitized_payload_json or "{}"),
                retry_count=d.retry_count,
                status=d.status,  # type: ignore[arg-type]
                resolved_by_username=str(uname) if uname else None,
                resolved_note=d.resolved_note,
                created_at=d.created_at,
                resolved_at=d.resolved_at,
            )
            for d, uname in dlq_rows
        ],
        reconciliations=[
            SourceReconciliationRunItem(
                reconciliation_id=r.public_id,
                source_id=source.public_id,
                window_start=r.window_start,
                window_end=r.window_end,
                source_record_count=r.source_record_count,
                platform_record_count=r.platform_record_count,
                missing_in_platform_count=r.missing_in_platform_count,
                duplicate_ignored_count=r.duplicate_ignored_count,
                quarantined_or_dlq_count=r.quarantined_or_dlq_count,
                source_total_revenue=float(r.source_total_revenue) if r.source_total_revenue is not None else None,
                platform_total_revenue=float(r.platform_total_revenue) if r.platform_total_revenue is not None else None,
                revenue_delta=float(r.revenue_delta) if r.revenue_delta is not None else None,
                reconciliation_status=r.reconciliation_status,  # type: ignore[arg-type]
                details=json.loads(r.details_json or "{}"),
                triggered_by_username=str(uname) if uname else None,
                created_at=r.created_at,
            )
            for r, uname in recon_rows
        ],
    )


def acknowledge_schema_drift(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    source_public_id: str,
    snapshot_public_id: str,
    payload: AcknowledgeSchemaDriftRequest,
) -> SourceSchemaSnapshotItem:
    source = _load_scoped_source(
        session,
        settings=settings,
        current_user=current_user,
        source_public_id=source_public_id,
        write=True,
        for_update=True,
    )
    snap = session.scalar(
        select(SourceSchemaSnapshot)
        .where(
            SourceSchemaSnapshot.source_id == source.id,
            SourceSchemaSnapshot.public_id == snapshot_public_id,
        )
        .with_for_update()
    )
    if snap is None:
        raise SourceNotFoundError("Không tìm thấy ảnh chụp cấu trúc cột tương ứng.")

    now = _utc_now()
    snap.acknowledged_by_user_id = current_user.id
    snap.acknowledged_at = now
    source.schema_drift_blocked = False
    record_central_audit_event_safe(
        session,
        source_namespace=source.source_namespace,
        event_domain="DATA_PIPELINE",
        event_action="SOURCE_SCHEMA_DRIFT_ACKNOWLEDGED",
        summary_vi=f"Xác nhận thay đổi cấu trúc cột phiên bản #{snap.schema_version} của nguồn '{source.name}'.",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="SOURCE",
        target_id=source.public_id,
        outcome="SUCCEEDED",
    )
    session.commit()
    session.refresh(snap)
    return _snapshot_to_item(
        snap,
        source_public_id=source.public_id,
        acknowledged_by_username=current_user.username,
    )


def resolve_dead_letter_event(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    source_public_id: str,
    dlq_public_id: str,
    payload: ReplayDeadLetterRequest,
    wake_worker: Callable[[], None] | None = None,
) -> ReplayDeadLetterResponse:
    from app.modules.sources.service import _commit_canonical_csv_in_tx

    source = _load_scoped_source(
        session,
        settings=settings,
        current_user=current_user,
        source_public_id=source_public_id,
        write=True,
        for_update=True,
    )
    dlq = session.scalar(
        select(SourceDeadLetterEvent)
        .where(
            SourceDeadLetterEvent.source_id == source.id,
            SourceDeadLetterEvent.public_id == dlq_public_id,
        )
        .with_for_update()
    )
    if dlq is None:
        raise SourceNotFoundError("Không tìm thấy bản ghi lỗi trong hàng đợi khôi phục.")
    if dlq.status != "PENDING":
        return ReplayDeadLetterResponse(
            dlq_id=dlq.public_id,
            status=dlq.status,  # type: ignore[arg-type]
            records_committed=0,
            import_id=None,
            message="Bản ghi này đã được xử lý trước đó.",
        )

    now = _utc_now()
    if payload.action == "DISMISS":
        dlq.status = "DISMISSED"
        dlq.resolved_by_user_id = current_user.id
        dlq.resolved_note = (payload.note or "Đã rà soát và đóng bản ghi đối soát.")[:300]
        dlq.resolved_at = now
        record_central_audit_event_safe(
            session,
            source_namespace=source.source_namespace,
            event_domain="DATA_PIPELINE",
            event_action="SOURCE_DLQ_DISMISSED",
            summary_vi=f"Đóng bản ghi chờ khôi phục '{dlq.event_key}' của nguồn '{source.name}'.",
            severity="INFO",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            target_type="SOURCE",
            target_id=source.public_id,
            outcome="SUCCEEDED",
        )
        session.commit()
        return ReplayDeadLetterResponse(
            dlq_id=dlq.public_id,
            status="DISMISSED",
            records_committed=0,
            import_id=None,
            message="Đã đóng bản ghi đối soát kèm nhật ký kiểm toán.",
        )

    # REPLAY action
    if dlq.failure_stage in ("TOMBSTONE", "SCHEMA_DRIFT"):
        raise SourceValidationError(
            "Bản ghi cách ly xóa hoặc lệch cấu trúc cần được rà soát đối soát rồi đóng (DISMISS), không phát lại trực tiếp thành đơn mới."
        )

    dlq.retry_count += 1
    try:
        saved_payload = json.loads(dlq.sanitized_payload_json or "{}")
    except (ValueError, TypeError):
        saved_payload = {}
    if not isinstance(saved_payload, dict) or not saved_payload or "order_id" not in saved_payload and not _extract_field_mapping(source):
        session.commit()
        raise SourceValidationError(
            "Bản ghi lỗi không chứa đầy đủ dòng giao dịch bán hàng để phát lại trực tiếp; hãy chạy kéo bù kỳ cũ (backfill)."
        )

    profile = resolve_sales_source_profile(settings, None)
    csv_text = records_to_canonical_csv([saved_payload], field_mapping=_extract_field_mapping(source))
    batch, inserted_orders, skipped_dups = _commit_canonical_csv_in_tx(
        session,
        settings=settings,
        profile=profile,
        actor_user_id=current_user.id,
        csv_text=csv_text,
        source_filename=f"replay_{source.public_id}_{dlq.public_id}.csv",
    )
    dlq.status = "REPLAYED"
    dlq.resolved_by_user_id = current_user.id
    dlq.resolved_note = (payload.note or f"Phát lại thành công (lưu {inserted_orders}, bỏ qua trùng {skipped_dups}).")[:300]
    dlq.resolved_at = now
    source.total_synced_records += inserted_orders

    if dlq.cdc_event_id is not None:
        cdc_evt = session.get(SourceCdcEvent, dlq.cdc_event_id)
        if cdc_evt is not None:
            cdc_evt.status = "REPLAYED"
            cdc_evt.sales_import_batch_id = batch.id

    session.add(
        SourceSyncRun(
            public_id=_gen_id("srun"),
            source_id=source.id,
            source_namespace=source.source_namespace,
            trigger_type="REPLAY",
            status="SUCCEEDED",
            cursor_before=source.cursor_value,
            cursor_after=source.cursor_value,
            records_fetched=1,
            records_committed=inserted_orders,
            skipped_duplicates=skipped_dups,
            sales_import_batch_id=batch.id,
            triggered_by_user_id=current_user.id,
            started_at=now,
            finished_at=now,
        )
    )
    record_central_audit_event_safe(
        session,
        source_namespace=source.source_namespace,
        event_domain="DATA_PIPELINE",
        event_action="SOURCE_DLQ_REPLAYED",
        summary_vi=f"Phát lại thành công bản ghi lỗi '{dlq.event_key}' của nguồn '{source.name}' (lưu {inserted_orders} đơn).",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="SOURCE",
        target_id=source.public_id,
        outcome="SUCCEEDED",
    )
    session.commit()
    if wake_worker is not None and inserted_orders > 0:
        wake_worker()

    return ReplayDeadLetterResponse(
        dlq_id=dlq.public_id,
        status="REPLAYED",
        records_committed=inserted_orders,
        import_id=batch.public_id,
        message=f"Đã phát lại an toàn bản ghi lỗi (lưu {inserted_orders} đơn hàng mới, bỏ qua {skipped_dups} trùng lặp).",
    )


def run_source_reconciliation(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    source_public_id: str,
    payload: TriggerReconciliationRequest,
    dns_resolver: DnsResolverFn | None = None,
    http_client_factory: HttpClientFactory | None = None,
    db_connection_factory: DbConnectionFactory | None = None,
) -> SourceReconciliationRunItem:
    """Reconcile source ledger / live pull window against committed sales_orders & DLQ."""
    from app.modules.sources.service import _ensure_valid_iso_date_str

    win_start = _ensure_valid_iso_date_str(payload.window_start, "từ ngày")
    win_end = _ensure_valid_iso_date_str(payload.window_end, "đến ngày")
    if win_start and win_end and win_start > win_end:
        raise SourceValidationError("Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc.")

    source = _load_scoped_source(
        session,
        settings=settings,
        current_user=current_user,
        source_public_id=source_public_id,
        write=True,
    )

    # Platform side: all sales_orders committed by batches originating from this source
    batch_ids = list(
        session.scalars(
            select(SourceSyncRun.sales_import_batch_id).where(
                SourceSyncRun.source_id == source.id,
                SourceSyncRun.sales_import_batch_id.is_not(None),
            )
        )
    )
    cdc_batch_ids = list(
        session.scalars(
            select(SourceCdcEvent.sales_import_batch_id).where(
                SourceCdcEvent.source_id == source.id,
                SourceCdcEvent.sales_import_batch_id.is_not(None),
            )
        )
    )
    all_batch_ids = sorted({int(bid) for bid in (batch_ids + cdc_batch_ids) if bid is not None})

    platform_orders: list[tuple[str, Decimal]] = []
    if all_batch_ids:
        order_stmt = select(SalesOrder.external_order_id, SalesOrder.total_revenue).where(
            SalesOrder.source_namespace == source.source_namespace,
            SalesOrder.import_batch_id.in_(all_batch_ids),
        )
        if win_start:
            order_stmt = order_stmt.where(SalesOrder.order_date >= date.fromisoformat(win_start[:10]))
        if win_end:
            order_stmt = order_stmt.where(SalesOrder.order_date <= date.fromisoformat(win_end[:10]))
        platform_orders = [
            (str(oid), Decimal(str(rev or 0)))
            for oid, rev in session.execute(order_stmt).all()
        ]
    platform_order_ids = {oid for oid, _ in platform_orders}
    platform_count = len(platform_order_ids)
    platform_rev = sum((rev for _, rev in platform_orders), Decimal("0.00"))

    pending_dlq_count = int(
        session.scalar(
            select(func.count(SourceDeadLetterEvent.id)).where(
                SourceDeadLetterEvent.source_id == source.id,
                SourceDeadLetterEvent.status == "PENDING",
            )
        )
        or 0
    )
    dup_ignored = int(
        session.scalar(
            select(func.coalesce(func.sum(SourceSyncRun.skipped_duplicates), 0)).where(
                SourceSyncRun.source_id == source.id,
                SourceSyncRun.status == "SUCCEEDED",
            )
        )
        or 0
    )

    source_count = platform_count
    missing_count = 0
    source_rev: Decimal | None = platform_rev
    rev_delta: Decimal | None = Decimal("0.00")
    recon_status = "MATCHED"
    details: dict[str, Any] = {"mode": "LEDGER_AUDIT"}

    if source.connector_type in PULL_CONNECTOR_TYPES and CONNECTOR_REGISTRY.has(source.connector_type):
        raw_cfg = json.loads(source.config_json or "{}")
        secret_plain = (
            decrypt_source_secret(source.secret_ciphertext, settings=settings)
            if source.secret_configured and source.secret_ciphertext
            else None
        )
        try:
            fetch_res = CONNECTOR_REGISTRY.get(source.connector_type).fetch_incremental(
                raw_cfg,
                secret_plaintext=secret_plain,
                settings=settings,
                cursor=None,
                watermark_value=None,
                tiebreaker_value=None,
                window_start=win_start,
                window_end=win_end,
                is_backfill=True,
                dns_resolver=dns_resolver,
                http_client_factory=http_client_factory,
                db_connection_factory=db_connection_factory,
            )
            field_map = _extract_field_mapping(source)
            rev_map = {dst: src for src, dst in field_map.items()}
            oid_key = rev_map.get("order_id", "order_id")
            qty_key = rev_map.get("quantity", "quantity")
            price_key = rev_map.get("unit_price", "unit_price")
            src_order_ids: set[str] = set()
            calc_src_rev = Decimal("0.00")
            for r in fetch_res.rows:
                lower_r = {str(k).strip().lower(): v for k, v in r.items()}
                oid = str(lower_r.get(oid_key.lower()) or lower_r.get("order_id") or "").strip()
                if oid:
                    src_order_ids.add(oid)
                try:
                    raw_q = lower_r.get(qty_key.lower())
                    if raw_q is None:
                        raw_q = lower_r.get("quantity", 0)
                    raw_p = lower_r.get(price_key.lower())
                    if raw_p is None:
                        raw_p = lower_r.get("unit_price", 0)
                    q = Decimal(str(raw_q))
                    p = Decimal(str(raw_p))
                    calc_src_rev += q * p
                except Exception:
                    pass
            source_count = len(src_order_ids)
            missing_ids = sorted(src_order_ids - platform_order_ids)
            missing_count = len(missing_ids)
            source_rev = calc_src_rev.quantize(Decimal("0.01"))
            rev_delta = (source_rev - platform_rev).quantize(Decimal("0.01"))
            recon_status = (
                "MATCHED"
                if missing_count == 0 and pending_dlq_count == 0 and rev_delta == Decimal("0.00")
                else "DISCREPANCY_FOUND"
            )
            details = {
                "mode": "LIVE_SOURCE_RECONCILIATION",
                "sample_missing_order_ids": missing_ids[:15],
                "observed_fetch_latency_ms": fetch_res.observed_latency_ms,
            }
        except Exception as exc:  # noqa: BLE001
            recon_status = "SOURCE_UNAVAILABLE"
            source_rev = None
            rev_delta = None
            details = {
                "mode": "SOURCE_UNAVAILABLE_FALLBACK",
                "error_code": str(getattr(exc, "error_code", "SOURCE_UNREACHABLE")),
                "reason_vi": "Không thể kết nối trực tiếp tới nguồn ngoài tại thời điểm đối soát.",
            }
    else:
        # Event-driven (CDC/Webhook) or manual: reconcile received events vs committed platform orders + pending DLQ
        cdc_total = int(
            session.scalar(
                select(func.count(SourceCdcEvent.id)).where(
                    SourceCdcEvent.source_id == source.id,
                    SourceCdcEvent.status.in_(["COMMITTED", "REPLAYED", "QUARANTINED", "DEAD_LETTERED"]),
                )
            )
            or 0
        )
        source_count = max(platform_count, cdc_total)
        missing_count = pending_dlq_count
        recon_status = "MATCHED" if pending_dlq_count == 0 else "DISCREPANCY_FOUND"
        details = {
            "mode": "EVENT_LEDGER_RECONCILIATION",
            "cdc_events_tracked": cdc_total,
        }

    row = SourceReconciliationRun(
        public_id=_gen_id("srec"),
        source_id=source.id,
        source_namespace=source.source_namespace,
        window_start=win_start,
        window_end=win_end,
        source_record_count=source_count,
        platform_record_count=platform_count,
        missing_in_platform_count=missing_count,
        duplicate_ignored_count=dup_ignored,
        quarantined_or_dlq_count=pending_dlq_count,
        source_total_revenue=source_rev,
        platform_total_revenue=platform_rev,
        revenue_delta=rev_delta,
        reconciliation_status=recon_status,
        details_json=json.dumps(details, ensure_ascii=False),
        triggered_by_user_id=current_user.id,
        created_at=_utc_now(),
    )
    session.add(row)
    record_central_audit_event_safe(
        session,
        source_namespace=source.source_namespace,
        event_domain="DATA_PIPELINE",
        event_action="SOURCE_RECONCILIATION_RUN",
        summary_vi=f"Đối soát nguồn '{source.name}': kết quả {recon_status} (nguồn {source_count}, nền tảng {platform_count}, thiếu {missing_count}).",
        severity="WARNING" if recon_status != "MATCHED" else "INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="SOURCE",
        target_id=source.public_id,
        outcome="SUCCEEDED",
    )
    session.commit()
    session.refresh(row)

    return SourceReconciliationRunItem(
        reconciliation_id=row.public_id,
        source_id=source.public_id,
        window_start=row.window_start,
        window_end=row.window_end,
        source_record_count=row.source_record_count,
        platform_record_count=row.platform_record_count,
        missing_in_platform_count=row.missing_in_platform_count,
        duplicate_ignored_count=row.duplicate_ignored_count,
        quarantined_or_dlq_count=row.quarantined_or_dlq_count,
        source_total_revenue=float(row.source_total_revenue) if row.source_total_revenue is not None else None,
        platform_total_revenue=float(row.platform_total_revenue) if row.platform_total_revenue is not None else None,
        revenue_delta=float(row.revenue_delta) if row.revenue_delta is not None else None,
        reconciliation_status=row.reconciliation_status,  # type: ignore[arg-type]
        details=details,
        triggered_by_username=current_user.username,
        created_at=row.created_at,
    )


def get_sources_overview_summary(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> SourcesOverviewSummaryResponse:
    """Honest overview summary for /dashboard with observed latency and real batch vs event-driven labels."""
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    stmt = select(DataSource).where(DataSource.source_namespace == profile.source_namespace)
    if scope.enforced and not scope.has_all_access:
        if scope.allowed_location_ids:
            stmt = stmt.where(
                (DataSource.location_id.is_(None))
                | (DataSource.location_id.in_(list(scope.allowed_location_ids)))
            )
        else:
            stmt = stmt.where(DataSource.location_id.is_(None))

    sources = list(session.scalars(stmt).all())
    tenant_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
    )
    allowed_ids = filter_accessible_resource_ids(
        session,
        tenant_ctx=tenant_ctx,
        resource_type="SOURCE",
        candidate_ids=[s.public_id for s in sources],
    )
    sources = [s for s in sources if s.public_id in allowed_ids]
    source_db_ids = [s.id for s in sources]

    active_sources = [s for s in sources if s.status == "ACTIVE"]
    db_count = sum(1 for s in sources if s.connector_type in DB_CONNECTOR_TYPES)
    pos_erp_count = sum(1 for s in sources if s.connector_type in POS_ERP_CONNECTOR_TYPES)
    event_count = sum(1 for s in sources if s.connector_type in ("WEBHOOK_INTAKE", "CDC_EVENT_INTAKE"))
    drift_blocked_count = sum(1 for s in sources if s.schema_drift_blocked)

    has_live_event_source = any(
        s.connector_type in ("WEBHOOK_INTAKE", "CDC_EVENT_INTAKE")
        and s.status == "ACTIVE"
        and s.last_sync_at is not None
        for s in sources
    )
    has_active_sync_schedule = bool(
        session.scalar(
            select(func.count(JobSchedule.id)).where(
                JobSchedule.source_namespace == profile.source_namespace,
                JobSchedule.job_type == "SOURCE_SYNC",
                JobSchedule.is_enabled.is_(True),
            )
        )
        or 0
    )
    has_active_pull = any(s.connector_type in PULL_CONNECTOR_TYPES for s in active_sources)

    if has_live_event_source:
        ingestion_mode = "EVENT_DRIVEN_ACTIVE"
        ingestion_mode_label_vi = "Tiếp nhận sự kiện định danh (có đo độ trễ)"
    elif has_active_sync_schedule:
        ingestion_mode = "SCHEDULED_BATCH"
        ingestion_mode_label_vi = "Đồng bộ theo lô định kỳ"
    elif has_active_pull:
        ingestion_mode = "BATCH_INCREMENTAL"
        ingestion_mode_label_vi = "Đồng bộ tăng dần chủ động"
    else:
        ingestion_mode = "MANUAL_FILE_ONLY"
        ingestion_mode_label_vi = "Cập nhật qua nhập tệp bảng tính"

    observed_avg_ms: int | None = None
    observed_last_lag: int | None = None
    last_ingested_at: datetime | None = None
    cdc_committed_total = 0
    pending_dlq_total = 0
    latest_recon_status = None
    latest_recon_at = None

    if source_db_ids:
        avg_val = session.scalar(
            select(func.avg(SourceSyncRun.duration_ms)).where(
                SourceSyncRun.source_id.in_(source_db_ids),
                SourceSyncRun.status == "SUCCEEDED",
                SourceSyncRun.duration_ms.is_not(None),
            )
        )
        if avg_val is not None:
            observed_avg_ms = max(1, int(round(float(avg_val))))

        latest_lag_row = session.scalar(
            select(SourceSyncRun)
            .where(
                SourceSyncRun.source_id.in_(source_db_ids),
                SourceSyncRun.status == "SUCCEEDED",
                SourceSyncRun.source_lag_seconds.is_not(None),
            )
            .order_by(SourceSyncRun.finished_at.desc(), SourceSyncRun.id.desc())
            .limit(1)
        )
        if latest_lag_row is not None:
            observed_last_lag = latest_lag_row.source_lag_seconds

        last_ingested_at = max((s.last_sync_at for s in sources if s.last_sync_at is not None), default=None)

        cdc_committed_total = int(
            session.scalar(
                select(func.count(SourceCdcEvent.id)).where(
                    SourceCdcEvent.source_id.in_(source_db_ids),
                    SourceCdcEvent.status.in_(["COMMITTED", "REPLAYED"]),
                )
            )
            or 0
        )
        pending_dlq_total = int(
            session.scalar(
                select(func.count(SourceDeadLetterEvent.id)).where(
                    SourceDeadLetterEvent.source_id.in_(source_db_ids),
                    SourceDeadLetterEvent.status == "PENDING",
                )
            )
            or 0
        )
        latest_recon = session.scalar(
            select(SourceReconciliationRun)
            .where(SourceReconciliationRun.source_id.in_(source_db_ids))
            .order_by(SourceReconciliationRun.created_at.desc(), SourceReconciliationRun.id.desc())
            .limit(1)
        )
        if latest_recon is not None:
            latest_recon_status = latest_recon.reconciliation_status
            latest_recon_at = latest_recon.created_at

    # Honest SLA status based strictly on observed measurements
    sla_status: str = "UNMEASURED"
    sla_label_vi = "Chưa phát sinh phép đo độ trễ nguồn"
    measured_sources = [s for s in active_sources if s.observed_lag_seconds is not None and s.sla_target_seconds is not None]
    if measured_sources:
        if any((s.observed_lag_seconds or 0) > (s.sla_target_seconds or 900) for s in measured_sources):
            sla_status = "SLA_BREACHED"
            sla_label_vi = "Vượt ngưỡng độ trễ mục tiêu"
        else:
            sla_status = "WITHIN_SLA"
            sla_label_vi = "Đạt ngưỡng độ trễ mục tiêu"
    elif observed_avg_ms is not None:
        sla_status = "WITHIN_SLA"
        sla_label_vi = f"Đã ghi nhận độ trễ thực đo ({observed_avg_ms} ms)"

    return SourcesOverviewSummaryResponse(
        total_sources=len(sources),
        active_sources=len(active_sources),
        database_sources_count=db_count,
        pos_erp_sources_count=pos_erp_count,
        event_intake_sources_count=event_count,
        ingestion_mode=ingestion_mode,  # type: ignore[arg-type]
        ingestion_mode_label_vi=ingestion_mode_label_vi,
        has_live_event_source=has_live_event_source,
        observed_avg_sync_ms=observed_avg_ms,
        observed_last_lag_seconds=observed_last_lag,
        sla_status=sla_status,  # type: ignore[arg-type]
        sla_label_vi=sla_label_vi,
        last_ingested_at=last_ingested_at,
        cdc_events_committed_total=cdc_committed_total,
        pending_dead_letters_total=pending_dlq_total,
        drift_blocked_sources_count=drift_blocked_count,
        latest_reconciliation_status=latest_recon_status,  # type: ignore[arg-type]
        latest_reconciliation_at=latest_recon_at,
    )
