from __future__ import annotations

from datetime import date, datetime, timezone
import hashlib
import json
import secrets
from typing import Any, Callable

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    LocationAccessDeniedError,
    SalesImportConflictError,
    SourceConflictError,
    SourceNotFoundError,
    SourceValidationError,
    TenantAccessDeniedError,
    WebhookAuthError,
)
from app.data_pipeline.gold_manifest import resolve_safe_lakehouse_path
from app.modules.audit.writer import record_central_audit_event_safe
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.jobs.policy import enforce_and_advance_watermark
from app.modules.organization.access import (
    UserLocationScope,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.sales.models import (
    SalesImportBatch,
    SalesImportJob,
    SalesOrder,
    SalesOrderItem,
    SalesPublishState,
)
from app.modules.sales.parser import normalize_column_mapping, parse_and_validate_sales_csv
from app.modules.sales.profiles import SalesSourceProfile, resolve_sales_source_profile
from app.modules.sales.repository import load_existing_orders_map
from app.modules.sales.service import _atomic_write_bytes
from app.modules.sources.connector import (
    HttpClientFactory,
    records_to_canonical_csv,
)
from app.modules.sources.governance_service import (
    execute_pull_connector_sync,
)
from app.modules.sources.models import (
    DataSource,
    IntegrationApiKey,
    SourceDeadLetterEvent,
    SourceSyncRun,
    SourceWebhookEvent,
)
from app.modules.sources.schemas import (
    ApiKeyScope,
    CdcSourceConfig,
    ConnectorCatalogEntry,
    ConnectorCatalogResponse,
    CreateIntegrationApiKeyRequest,
    CreateIntegrationApiKeyResponse,
    CreateSourceRequest,
    DB_CONNECTOR_TYPES,
    DataSourcePublic,
    DatabaseConnectorConfig,
    IntegrationApiKeyItem,
    IntegrationApiKeyListResponse,
    POS_ERP_CONNECTOR_TYPES,
    PULL_CONNECTOR_TYPES,
    PosErpConnectorConfig,
    RestConnectorConfig,
    SourceListResponse,
    SourceRunListResponse,
    SourceSyncRunItem,
    SourceTestConnectionResponse,
    SyncModeType,
    SyncTriggerType,
    TriggerSourceSyncRequest,
    UpdateSourceRequest,
    WebhookIntakeRequest,
    WebhookIntakeResponse,
    WebhookSourceConfig,
)
from app.modules.sources.sdk import CONNECTOR_REGISTRY, DbConnectionFactory
from app.modules.sources.security import (
    DnsResolverFn,
    decrypt_source_secret,
    encrypt_source_secret,
    generate_integration_key,
    hash_integration_key,
    mask_secret,
    verify_webhook_hmac_signature,
)
from app.modules.tenant.context import (
    assert_resource_accessible_in_tenant,
    bind_resource_to_tenant,
    enforce_tenant_quota,
    filter_accessible_resource_ids,
    resolve_execution_tenant_context,
    tenant_tables_exist,
)
from app.modules.tenant.models import Tenant, TenantResourceBinding


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _generate_public_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _sync_mode_for_connector(connector_type: str) -> SyncModeType:
    if connector_type == "MANUAL_FILE":
        return "MANUAL_BATCH"
    if connector_type == "WEBHOOK_INTAKE":
        return "EVENT_DRIVEN_WEBHOOK"
    if connector_type == "CDC_EVENT_INTAKE":
        return "CDC_EVENT_INTAKE"
    return "BATCH_INCREMENTAL"


def _ensure_valid_iso_date_str(raw: str | None, field_label: str) -> str | None:
    if raw is None or not raw.strip():
        return None
    cleaned = raw.strip()
    try:
        date.fromisoformat(cleaned[:10])
    except ValueError as exc:
        raise SourceValidationError(
            f"Tham số thời gian {field_label} phải theo định dạng YYYY-MM-DD."
        ) from exc
    return cleaned


def _resolve_optional_location(
    session: Session,
    *,
    source_namespace: str,
    location_public_id: str | None,
    scope: UserLocationScope,
) -> OrgLocation | None:
    if location_public_id is None or not location_public_id.strip():
        if scope.enforced and not scope.has_all_access:
            raise LocationAccessDeniedError(
                "Tài khoản phân quyền theo đơn vị phải chọn đơn vị/chi nhánh thuộc phạm vi quản lý."
            )
        return None

    loc = session.scalar(
        select(OrgLocation).where(
            OrgLocation.source_namespace == source_namespace,
            OrgLocation.public_id == location_public_id.strip(),
        )
    )
    if loc is None:
        raise SourceValidationError("Không tìm thấy đơn vị/chi nhánh đã chọn.")
    if scope.enforced and loc.id not in scope.allowed_location_ids:
        raise LocationAccessDeniedError()
    return loc


def _ensure_source_access(
    source: DataSource,
    *,
    scope: UserLocationScope,
    write: bool = False,
) -> None:
    if not scope.enforced or scope.has_all_access:
        return
    if source.location_id is None:
        if write:
            raise LocationAccessDeniedError(
                "Chỉ quản trị viên hoặc tài khoản toàn hệ thống mới có quyền sửa nguồn dữ liệu dùng chung."
            )
        return
    if source.location_id not in scope.allowed_location_ids:
        raise LocationAccessDeniedError()


def _decode_source_config(
    source: DataSource,
) -> tuple[
    RestConnectorConfig | None,
    DatabaseConnectorConfig | None,
    PosErpConnectorConfig | None,
    WebhookSourceConfig | None,
    CdcSourceConfig | None,
]:
    try:
        raw_cfg = json.loads(source.config_json or "{}")
    except (ValueError, TypeError):
        raw_cfg = {}
    if not isinstance(raw_cfg, dict):
        raw_cfg = {}
    if source.connector_type == "REST_API_READ":
        try:
            return RestConnectorConfig.model_validate(raw_cfg), None, None, None, None
        except Exception:
            return None, None, None, None, None
    if source.connector_type in DB_CONNECTOR_TYPES:
        try:
            return None, DatabaseConnectorConfig.model_validate(raw_cfg), None, None, None
        except Exception:
            return None, None, None, None, None
    if source.connector_type in POS_ERP_CONNECTOR_TYPES:
        try:
            return None, None, PosErpConnectorConfig.model_validate(raw_cfg), None, None
        except Exception:
            return None, None, None, None, None
    if source.connector_type == "WEBHOOK_INTAKE":
        try:
            return None, None, None, WebhookSourceConfig.model_validate(raw_cfg), None
        except Exception:
            return None, None, None, WebhookSourceConfig(), None
    if source.connector_type == "CDC_EVENT_INTAKE":
        try:
            return None, None, None, None, CdcSourceConfig.model_validate(raw_cfg)
        except Exception:
            return None, None, None, None, CdcSourceConfig()
    return None, None, None, None, None


def _source_to_public(
    source: DataSource,
    *,
    location_public_id: str | None,
    location_name: str | None,
    created_by_username: str | None,
    pending_dead_letters_count: int = 0,
) -> DataSourcePublic:
    rest_cfg, db_cfg, pos_erp_cfg, webhook_cfg, cdc_cfg = _decode_source_config(source)
    return DataSourcePublic(
        source_id=source.public_id,
        source_namespace=source.source_namespace,
        name=source.name,
        description=source.description,
        connector_type=source.connector_type,  # type: ignore[arg-type]
        provider_profile=source.provider_profile,
        sync_mode=source.sync_mode,  # type: ignore[arg-type]
        schema_drift_policy=source.schema_drift_policy,  # type: ignore[arg-type]
        sla_target_seconds=source.sla_target_seconds,
        observed_latency_ms=source.observed_latency_ms,
        observed_lag_seconds=source.observed_lag_seconds,
        last_schema_fingerprint=source.last_schema_fingerprint,
        schema_drift_blocked=bool(source.schema_drift_blocked),
        status=source.status,  # type: ignore[arg-type]
        data_classification=source.data_classification,  # type: ignore[arg-type]
        location_public_id=location_public_id,
        location_name=location_name,
        rest_config=rest_cfg,
        database_config=db_cfg,
        pos_erp_config=pos_erp_cfg,
        webhook_config=webhook_cfg,
        cdc_config=cdc_cfg,
        secret_configured=bool(source.secret_configured),
        secret_mask=source.secret_mask,
        cursor_value=source.cursor_value,
        last_sync_at=source.last_sync_at,
        last_sync_status=source.last_sync_status,  # type: ignore[arg-type]
        last_error_code=source.last_error_code,
        last_error_message=source.last_error_message,
        total_synced_records=source.total_synced_records,
        pending_dead_letters_count=pending_dead_letters_count,
        created_by_username=created_by_username,
        created_at=source.created_at,
        updated_at=source.updated_at,
    )


def _run_to_item(
    run: SourceSyncRun,
    *,
    source_public_id: str,
    source_name: str,
    batch_public_id: str | None,
    triggered_by_username: str | None,
) -> SourceSyncRunItem:
    return SourceSyncRunItem(
        run_id=run.public_id,
        source_id=source_public_id,
        source_name=source_name,
        trigger_type=run.trigger_type,  # type: ignore[arg-type]
        status=run.status,  # type: ignore[arg-type]
        cursor_before=run.cursor_before,
        cursor_after=run.cursor_after,
        window_start=run.window_start,
        window_end=run.window_end,
        records_fetched=run.records_fetched,
        records_committed=run.records_committed,
        skipped_duplicates=run.skipped_duplicates,
        duration_ms=run.duration_ms,
        source_lag_seconds=run.source_lag_seconds,
        late_events_count=run.late_events_count,
        schema_drift_detected=bool(run.schema_drift_detected),
        is_backfill=bool(run.is_backfill),
        import_id=batch_public_id,
        error_code=run.error_code,
        error_message=run.error_message,
        triggered_by_username=triggered_by_username,
        started_at=run.started_at,
        finished_at=run.finished_at,
    )


def build_connector_catalog() -> ConnectorCatalogResponse:
    """Return honest capability matrix spanning file upload, SDK incremental pull providers, and event intake."""
    entries: list[ConnectorCatalogEntry] = [
        ConnectorCatalogEntry(
            connector_type="MANUAL_FILE",
            title="Tải tệp bảng tính thủ công",
            status="READY",
            driver_installed=True,
            sync_mode="MANUAL_BATCH",
            supports_cursor=False,
            supports_time_window=False,
            supports_cdc=False,
            supports_schema_discovery=False,
            supports_backfill=False,
            read_only_enforced=True,
            documented_contract_summary="Nhập tệp .csv hoặc .xlsx 2 bước có kiểm định, ghép cột và tách dòng lỗi.",
            description="Nhập tệp bán hàng thủ công kèm kiểm tra cấu trúc, chống trùng lặp và báo cáo lỗi.",
        )
    ]
    entries.extend(CONNECTOR_REGISTRY.catalog_entries())
    entries.extend(
        [
            ConnectorCatalogEntry(
                connector_type="WEBHOOK_INTAKE",
                title="Tiếp nhận đẩy sự kiện ký xác thực",
                status="READY",
                driver_installed=True,
                sync_mode="EVENT_DRIVEN_WEBHOOK",
                supports_cursor=False,
                supports_time_window=False,
                supports_cdc=False,
                supports_schema_discovery=False,
                supports_backfill=False,
                read_only_enforced=False,
                documented_contract_summary="Chữ ký HMAC-SHA256 kèm cửa sổ thời gian 5 phút, chống trùng theo mã giao hàng và khóa tích hợp phân quyền.",
                description="Nhận sự kiện đơn hàng JSON đẩy chủ động với xác thực chữ ký và chống phát lại.",
            ),
            ConnectorCatalogEntry(
                connector_type="CDC_EVENT_INTAKE",
                title="Tiếp nhận sự kiện biến động dữ liệu (CDC)",
                status="READY",
                driver_installed=True,
                sync_mode="CDC_EVENT_INTAKE",
                supports_cursor=True,
                supports_time_window=False,
                supports_cdc=True,
                supports_schema_discovery=False,
                supports_backfill=False,
                read_only_enforced=False,
                documented_contract_summary="Tiếp nhận sự kiện INSERT/UPDATE/UPSERT/DELETE/SNAPSHOT có thứ tự, chống trùng event_id, cách ly DELETE tombstone, hàng đợi khôi phục DLQ và đo độ trễ thực.",
                description="Luồng tiếp nhận biến động đơn hàng theo sự kiện có chữ ký xác thực, kiểm soát dữ liệu trễ, phát lại lỗi và đối soát.",
            ),
        ]
    )
    return ConnectorCatalogResponse(items=entries)


def _get_or_create_publish_state_locked(
    session: Session,
    *,
    source_namespace: str,
    currency: str,
    data_classification: str,
) -> SalesPublishState:
    state = session.scalar(
        select(SalesPublishState)
        .where(
            SalesPublishState.source_namespace == source_namespace,
            SalesPublishState.currency == currency,
            SalesPublishState.data_classification == data_classification,
        )
        .with_for_update()
    )
    if state is not None:
        return state
    session.execute(
        text(
            "INSERT INTO sales_publish_state "
            "(source_namespace, currency, data_classification, data_version, published_version) "
            "VALUES (:ns, :curr, :cls, 0, 0) "
            "ON CONFLICT (source_namespace, currency, data_classification) DO NOTHING"
        ),
        {"ns": source_namespace, "curr": currency, "cls": data_classification},
    )
    state = session.scalar(
        select(SalesPublishState)
        .where(
            SalesPublishState.source_namespace == source_namespace,
            SalesPublishState.currency == currency,
            SalesPublishState.data_classification == data_classification,
        )
        .with_for_update()
    )
    assert state is not None
    return state


def _resolve_batch_actor_user_id(
    session: Session,
    preferred_user_id: int | None,
) -> int:
    if preferred_user_id is not None:
        exists = session.scalar(select(AuthUser.id).where(AuthUser.id == preferred_user_id))
        if exists is not None:
            return int(exists)
    fallback = session.scalar(
        select(AuthUser.id)
        .where(AuthUser.is_active.is_(True), AuthUser.role == "admin")
        .order_by(AuthUser.id.asc())
        .limit(1)
    )
    if fallback is None:
        raise SourceValidationError("Không tìm thấy tài khoản hệ thống hợp lệ để ghi nhận phiên đồng bộ.")
    return int(fallback)


def _commit_canonical_csv_in_tx(
    session: Session,
    *,
    settings: Settings,
    profile: SalesSourceProfile,
    actor_user_id: int,
    csv_text: str,
    source_filename: str,
) -> tuple[SalesImportBatch, int, int]:
    """Validate and atomically insert sales orders + enqueue Gold PUBLISH_ONLY job inside active tx."""
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {"lock_key": f"sales_commit:{profile.source_namespace}"},
    )
    initial = parse_and_validate_sales_csv(
        filename=source_filename,
        csv_text=csv_text,
        profile=profile,
        existing_orders={},
    )
    candidate_ids = [entry.order.external_order_id for entry in initial.classified_orders]
    existing_map = load_existing_orders_map(
        session,
        source_namespace=profile.source_namespace,
        external_order_ids=candidate_ids,
    )
    parsed = parse_and_validate_sales_csv(
        filename=source_filename,
        csv_text=csv_text,
        profile=profile,
        existing_orders=existing_map,
    )
    if not parsed.is_valid:
        if parsed.conflict_orders_count > 0:
            raise SalesImportConflictError(
                f"Phát hiện {parsed.conflict_orders_count} đơn hàng xung đột với dữ liệu đã lưu; hủy đồng bộ an toàn.",
                error_code="ORDER_CONFLICT",
            )
        first_msg = parsed.errors[0].message if parsed.errors else "Dữ liệu nguồn không hợp lệ."
        raise SourceValidationError(f"Dữ liệu từ nguồn kết nối không hợp lệ: {first_msg}")

    now = _utc_now()
    batch_public_id = _generate_public_id("imp")
    relpath = f"bronze/sales_uploads/batch={batch_public_id}/raw.csv"
    artifact_abs = resolve_safe_lakehouse_path(settings.lakehouse_dir, relpath)
    _atomic_write_bytes(artifact_abs, parsed.raw_utf8_bytes)

    batch = SalesImportBatch(
        public_id=batch_public_id,
        source_namespace=profile.source_namespace,
        source_profile=profile.profile_id,
        data_classification=profile.data_classification,
        provenance_confirmed_by=profile.provenance_confirmed_by,
        currency=profile.currency,
        file_format="CSV",
        selected_sheet_name=None,
        formula_policy="REJECT",
        mapping_profile_id=None,
        applied_mapping_json=json.dumps(parsed.applied_mapping, ensure_ascii=False),
        batch_group_id=None,
        original_filename=parsed.sanitized_filename,
        file_checksum_sha256=parsed.file_checksum_sha256,
        file_size_bytes=parsed.file_size_bytes,
        raw_artifact_relpath=relpath,
        import_status="COMMITTED",
        publish_status="PENDING",
        total_rows=parsed.total_rows,
        valid_rows=parsed.valid_rows,
        error_rows=0,
        warning_count=parsed.warning_count,
        total_orders_in_file=parsed.total_orders_in_file,
        new_orders_count=parsed.new_orders_count,
        duplicate_orders_count=parsed.duplicate_orders_count,
        conflict_orders_count=0,
        inserted_orders_count=0,
        inserted_items_count=0,
        skipped_duplicate_orders_count=0,
        preview_sample_json=json.dumps(
            [row.model_dump(mode="json") for row in parsed.preview_rows],
            ensure_ascii=False,
        ),
        warnings_json=json.dumps(
            [w.model_dump(mode="json") for w in parsed.warnings],
            ensure_ascii=False,
        ),
        created_by_user_id=actor_user_id,
        committed_at=now,
    )
    session.add(batch)
    session.flush()

    new_order_dates = [
        entry.order.order_date
        for entry in parsed.classified_orders
        if entry.action != "DUPLICATE_SKIP"
    ]
    if new_order_dates:
        enforce_and_advance_watermark(
            session,
            source_namespace=profile.source_namespace,
            min_order_date=min(new_order_dates),
            max_order_date=max(new_order_dates),
            actor_user_id=actor_user_id,
            source_ref=source_filename,
            advance_watermark=True,
        )

    inserted_orders = 0
    inserted_items = 0
    skipped_duplicates = 0
    for entry in parsed.classified_orders:
        if entry.action == "DUPLICATE_SKIP":
            skipped_duplicates += 1
            continue
        order_data = entry.order
        order_row = SalesOrder(
            public_id=_generate_public_id("ord"),
            source_namespace=profile.source_namespace,
            external_order_id=order_data.external_order_id,
            order_date=order_data.order_date,
            channel=order_data.channel,
            currency=order_data.currency,
            data_classification=profile.data_classification,
            item_count=order_data.item_count,
            total_quantity=order_data.total_quantity,
            total_revenue=order_data.total_revenue,
            content_hash_sha256=order_data.content_hash_sha256,
            import_batch_id=batch.id,
        )
        session.add(order_row)
        session.flush()
        inserted_orders += 1

        for item in order_data.items:
            session.add(
                SalesOrderItem(
                    order_id=order_row.id,
                    product_id=item.product_id,
                    product_name=item.product_name,
                    category=item.category,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    line_revenue=item.line_revenue,
                    source_row_number=item.source_row_number,
                )
            )
            inserted_items += 1

    pub_state = _get_or_create_publish_state_locked(
        session,
        source_namespace=profile.source_namespace,
        currency=profile.currency,
        data_classification=profile.data_classification,
    )
    if inserted_orders > 0 or pub_state.data_version == 0:
        pub_state.data_version += 1
    pub_state.updated_at = now
    watermark = pub_state.data_version

    batch.inserted_orders_count = inserted_orders
    batch.inserted_items_count = inserted_items
    batch.skipped_duplicate_orders_count = skipped_duplicates
    batch.snapshot_watermark = watermark

    if inserted_orders > 0:
        session.add(
            SalesImportJob(
                public_id=_generate_public_id("job"),
                batch_id=batch.id,
                job_type="PUBLISH_ONLY",
                status="QUEUED",
                checkpoint="DB_COMMITTED",
                attempt_count=0,
                max_attempts=3,
                snapshot_watermark=watermark,
            )
        )
    else:
        batch.publish_status = "PUBLISHED" if pub_state.published_version >= watermark else "PENDING"

    return batch, inserted_orders, skipped_duplicates


def _prepare_connector_config(
    connector_type: str,
    *,
    rest_config: RestConnectorConfig | None,
    database_config: DatabaseConnectorConfig | None,
    pos_erp_config: PosErpConnectorConfig | None,
    webhook_config: WebhookSourceConfig | None,
    cdc_config: CdcSourceConfig | None,
    settings: Settings,
    dns_resolver: DnsResolverFn | None = None,
) -> tuple[dict[str, Any], str | None]:
    if connector_type == "REST_API_READ":
        assert rest_config is not None
        normalized = rest_config.model_copy(
            update={"field_mapping": normalize_column_mapping(rest_config.field_mapping)}
        )
        validated = CONNECTOR_REGISTRY.get("REST_API_READ").validate_config(
            normalized.model_dump(mode="json"),
            settings=settings,
            dns_resolver=dns_resolver,
        )
        return validated, "REST_JSON_V1"
    if connector_type in DB_CONNECTOR_TYPES:
        assert database_config is not None
        normalized = database_config.model_copy(
            update={"field_mapping": normalize_column_mapping(database_config.field_mapping)}
        )
        validated = CONNECTOR_REGISTRY.get(connector_type).validate_config(
            normalized.model_dump(mode="json"),
            settings=settings,
            dns_resolver=dns_resolver,
        )
        return validated, connector_type
    if connector_type in POS_ERP_CONNECTOR_TYPES:
        assert pos_erp_config is not None
        normalized = pos_erp_config.model_copy(
            update={"field_mapping": normalize_column_mapping(pos_erp_config.field_mapping)}
        )
        validated = CONNECTOR_REGISTRY.get(connector_type).validate_config(
            normalized.model_dump(mode="json"),
            settings=settings,
            dns_resolver=dns_resolver,
        )
        return validated, str(validated.get("provider_profile") or connector_type)
    if connector_type == "WEBHOOK_INTAKE":
        wh_cfg = (webhook_config or WebhookSourceConfig()).model_copy(
            update={
                "field_mapping": normalize_column_mapping(
                    webhook_config.field_mapping if webhook_config else None
                )
            }
        )
        return wh_cfg.model_dump(mode="json"), "WEBHOOK_HMAC_V1"
    if connector_type == "CDC_EVENT_INTAKE":
        c_cfg = (cdc_config or CdcSourceConfig()).model_copy(
            update={
                "field_mapping": normalize_column_mapping(
                    cdc_config.field_mapping if cdc_config else None
                )
            }
        )
        return c_cfg.model_dump(mode="json"), "CDC_SIGNED_V1"
    return {}, None


def list_sources(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> SourceListResponse:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )

    stmt = (
        select(
            DataSource,
            OrgLocation.public_id,
            OrgLocation.location_name,
            AuthUser.username,
        )
        .outerjoin(OrgLocation, DataSource.location_id == OrgLocation.id)
        .outerjoin(AuthUser, DataSource.created_by_user_id == AuthUser.id)
        .where(DataSource.source_namespace == profile.source_namespace)
        .order_by(DataSource.updated_at.desc(), DataSource.id.desc())
    )
    if scope.enforced and not scope.has_all_access:
        if scope.allowed_location_ids:
            stmt = stmt.where(
                (DataSource.location_id.is_(None))
                | (DataSource.location_id.in_(list(scope.allowed_location_ids)))
            )
        else:
            stmt = stmt.where(DataSource.location_id.is_(None))

    rows = session.execute(stmt).all()
    tenant_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
    )
    allowed_source_ids = filter_accessible_resource_ids(
        session,
        tenant_ctx=tenant_ctx,
        resource_type="SOURCE",
        candidate_ids=[src.public_id for src, *_ in rows],
    )
    rows = [row_tuple for row_tuple in rows if row_tuple[0].public_id in allowed_source_ids]

    visible_source_db_ids = [src.id for src, _, _, _ in rows]
    dlq_counts: dict[int, int] = {}
    if visible_source_db_ids:
        for sid, cnt in session.execute(
            select(SourceDeadLetterEvent.source_id, func.count(SourceDeadLetterEvent.id))
            .where(
                SourceDeadLetterEvent.source_id.in_(visible_source_db_ids),
                SourceDeadLetterEvent.status == "PENDING",
            )
            .group_by(SourceDeadLetterEvent.source_id)
        ).all():
            dlq_counts[int(sid)] = int(cnt)

    sources_list = [
        _source_to_public(
            src,
            location_public_id=str(loc_pub) if loc_pub else None,
            location_name=str(loc_name) if loc_name else None,
            created_by_username=str(uname) if uname else None,
            pending_dead_letters_count=dlq_counts.get(src.id, 0),
        )
        for src, loc_pub, loc_name, uname in rows
    ]

    recent_runs: list[SourceSyncRunItem] = []
    if visible_source_db_ids:
        run_rows = session.execute(
            select(
                SourceSyncRun,
                DataSource.public_id,
                DataSource.name,
                SalesImportBatch.public_id,
                AuthUser.username,
            )
            .join(DataSource, SourceSyncRun.source_id == DataSource.id)
            .outerjoin(
                SalesImportBatch,
                SourceSyncRun.sales_import_batch_id == SalesImportBatch.id,
            )
            .outerjoin(AuthUser, SourceSyncRun.triggered_by_user_id == AuthUser.id)
            .where(SourceSyncRun.source_id.in_(visible_source_db_ids))
            .order_by(SourceSyncRun.started_at.desc(), SourceSyncRun.id.desc())
            .limit(15)
        ).all()
        recent_runs = [
            _run_to_item(
                run,
                source_public_id=str(src_pub),
                source_name=str(src_name),
                batch_public_id=str(batch_pub) if batch_pub else None,
                triggered_by_username=str(uname) if uname else None,
            )
            for run, src_pub, src_name, batch_pub, uname in run_rows
        ]

    has_active_external = any(
        s.connector_type != "MANUAL_FILE" and s.status == "ACTIVE"
        for s in sources_list
    )

    return SourceListResponse(
        items=sources_list,
        total=len(sources_list),
        recent_runs=recent_runs,
        has_active_external_sync=has_active_external,
    )


def create_source(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateSourceRequest,
    dns_resolver: DnsResolverFn | None = None,
) -> DataSourcePublic:
    profile = resolve_sales_source_profile(settings, None)
    tenant_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
    )
    enforce_tenant_quota(session, tenant_ctx=tenant_ctx, resource_kind="source")
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    loc = _resolve_optional_location(
        session,
        source_namespace=profile.source_namespace,
        location_public_id=payload.location_public_id,
        scope=scope,
    )

    config_dict, provider_profile = _prepare_connector_config(
        payload.connector_type,
        rest_config=payload.rest_config,
        database_config=payload.database_config,
        pos_erp_config=payload.pos_erp_config,
        webhook_config=payload.webhook_config,
        cdc_config=payload.cdc_config,
        settings=settings,
        dns_resolver=dns_resolver,
    )

    secret_cipher: str | None = None
    secret_mask_val: str | None = None
    secret_configured = False
    if payload.secret_value and payload.secret_value.strip():
        raw_sec = payload.secret_value.strip()
        secret_cipher = encrypt_source_secret(raw_sec, settings=settings)
        secret_mask_val = mask_secret(raw_sec)
        secret_configured = True

    row = DataSource(
        public_id=_generate_public_id("src"),
        source_namespace=profile.source_namespace,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        connector_type=payload.connector_type,
        provider_profile=provider_profile,
        sync_mode=_sync_mode_for_connector(payload.connector_type),
        schema_drift_policy=payload.schema_drift_policy,
        sla_target_seconds=payload.sla_target_seconds,
        status="ACTIVE",
        data_classification=profile.data_classification,
        location_id=loc.id if loc is not None else None,
        config_json=json.dumps(config_dict, ensure_ascii=False),
        secret_ciphertext=secret_cipher,
        secret_mask=secret_mask_val,
        secret_configured=secret_configured,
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
                resource_type="SOURCE",
                resource_ref_id=row.public_id,
                source_namespace=row.source_namespace,
            )
        record_central_audit_event_safe(
            session,
            source_namespace=row.source_namespace,
            event_domain="DATA_PIPELINE",
            event_action="SOURCE_CREATED",
            summary_vi=f"Đăng ký nguồn kết nối '{row.name}' ({row.connector_type}).",
            severity="INFO",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            target_type="SOURCE",
            target_id=row.public_id,
            outcome="SUCCEEDED",
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise SourceConflictError(
            f"Tên nguồn dữ liệu '{payload.name.strip()}' đã tồn tại."
        ) from exc
    session.refresh(row)
    return _source_to_public(
        row,
        location_public_id=loc.public_id if loc else None,
        location_name=loc.location_name if loc else None,
        created_by_username=current_user.username,
    )


def update_source(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    source_public_id: str,
    payload: UpdateSourceRequest,
    dns_resolver: DnsResolverFn | None = None,
) -> DataSourcePublic:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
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
    _ensure_source_access(source, scope=scope, write=True)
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

    if payload.name is not None:
        source.name = payload.name.strip()
    if payload.description is not None:
        source.description = payload.description.strip() or None
    if payload.status is not None:
        source.status = payload.status
    if payload.schema_drift_policy is not None:
        source.schema_drift_policy = payload.schema_drift_policy
    if payload.sla_target_seconds is not None:
        source.sla_target_seconds = payload.sla_target_seconds
    if payload.location_public_id is not None:
        loc = _resolve_optional_location(
            session,
            source_namespace=profile.source_namespace,
            location_public_id=payload.location_public_id or None,
            scope=scope,
        )
        source.location_id = loc.id if loc else None

    if (
        (payload.rest_config is not None and source.connector_type == "REST_API_READ")
        or (payload.database_config is not None and source.connector_type in DB_CONNECTOR_TYPES)
        or (payload.pos_erp_config is not None and source.connector_type in POS_ERP_CONNECTOR_TYPES)
        or (payload.webhook_config is not None and source.connector_type == "WEBHOOK_INTAKE")
        or (payload.cdc_config is not None and source.connector_type == "CDC_EVENT_INTAKE")
    ):
        cfg_dict, prov_prof = _prepare_connector_config(
            source.connector_type,
            rest_config=payload.rest_config,
            database_config=payload.database_config,
            pos_erp_config=payload.pos_erp_config,
            webhook_config=payload.webhook_config,
            cdc_config=payload.cdc_config,
            settings=settings,
            dns_resolver=dns_resolver,
        )
        source.config_json = json.dumps(cfg_dict, ensure_ascii=False)
        if prov_prof:
            source.provider_profile = prov_prof

    rotated_secret = False
    if payload.secret_value is not None and payload.secret_value.strip():
        raw_sec = payload.secret_value.strip()
        source.secret_ciphertext = encrypt_source_secret(raw_sec, settings=settings)
        source.secret_mask = mask_secret(raw_sec)
        source.secret_configured = True
        rotated_secret = True

    source.updated_by_user_id = current_user.id
    record_central_audit_event_safe(
        session,
        source_namespace=source.source_namespace,
        event_domain="DATA_PIPELINE",
        event_action="SOURCE_SECRET_ROTATED" if rotated_secret else "SOURCE_UPDATED",
        summary_vi=f"Cập nhật nguồn kết nối '{source.name}'" + (" (đã xoay khóa bí mật)." if rotated_secret else "."),
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="SOURCE",
        target_id=source.public_id,
        outcome="SUCCEEDED",
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise SourceConflictError("Tên nguồn dữ liệu bị trùng.") from exc
    session.refresh(source)

    loc_row = (
        session.scalar(select(OrgLocation).where(OrgLocation.id == source.location_id))
        if source.location_id is not None
        else None
    )
    return _source_to_public(
        source,
        location_public_id=loc_row.public_id if loc_row else None,
        location_name=loc_row.location_name if loc_row else None,
        created_by_username=current_user.username,
    )


def test_source_connection(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    source_public_id: str,
    dns_resolver: DnsResolverFn | None = None,
    http_client_factory: HttpClientFactory | None = None,
    db_connection_factory: DbConnectionFactory | None = None,
) -> SourceTestConnectionResponse:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    source = session.scalar(
        select(DataSource).where(
            DataSource.source_namespace == profile.source_namespace,
            DataSource.public_id == source_public_id,
        )
    )
    if source is None:
        raise SourceNotFoundError()
    _ensure_source_access(source, scope=scope, write=True)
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

    if source.connector_type not in PULL_CONNECTOR_TYPES or not CONNECTOR_REGISTRY.has(source.connector_type):
        raise SourceValidationError(
            "Chỉ các đầu nối đọc dữ liệu chủ động mới hỗ trợ kiểm tra kết nối."
        )

    raw_cfg = json.loads(source.config_json or "{}")
    secret_plain = (
        decrypt_source_secret(source.secret_ciphertext, settings=settings)
        if source.secret_configured and source.secret_ciphertext
        else None
    )
    started_at = _utc_now()
    try:
        probe = CONNECTOR_REGISTRY.get(source.connector_type).probe_and_discover(
            raw_cfg,
            secret_plaintext=secret_plain,
            settings=settings,
            dns_resolver=dns_resolver,
            http_client_factory=http_client_factory,
            db_connection_factory=db_connection_factory,
        )
    except Exception as exc:
        err_code = getattr(exc, "error_code", "TEST_CONNECTION_FAILED")
        err_msg = getattr(exc, "message", "Kiểm tra kết nối thất bại.")
        session.add(
            SourceSyncRun(
                public_id=_generate_public_id("srun"),
                source_id=source.id,
                source_namespace=source.source_namespace,
                trigger_type="TEST_CONNECTION",
                status="FAILED",
                cursor_before=source.cursor_value,
                cursor_after=source.cursor_value,
                error_code=str(err_code)[:64],
                error_message=str(err_msg)[:500],
                triggered_by_user_id=current_user.id,
                started_at=started_at,
                finished_at=_utc_now(),
            )
        )
        session.commit()
        raise

    source.observed_latency_ms = probe.observed_latency_ms
    session.add(
        SourceSyncRun(
            public_id=_generate_public_id("srun"),
            source_id=source.id,
            source_namespace=source.source_namespace,
            trigger_type="TEST_CONNECTION",
            status="SUCCEEDED",
            cursor_before=source.cursor_value,
            cursor_after=source.cursor_value,
            records_fetched=probe.records_sampled,
            records_committed=0,
            skipped_duplicates=0,
            duration_ms=probe.observed_latency_ms,
            triggered_by_user_id=current_user.id,
            started_at=started_at,
            finished_at=_utc_now(),
        )
    )
    session.commit()

    return SourceTestConnectionResponse(
        source_id=source.public_id,
        ok=True,
        http_status=probe.http_status,
        observed_latency_ms=probe.observed_latency_ms,
        records_detected=probe.records_sampled,
        detected_fields=[c.name for c in probe.columns[:30]],
        message=(
            f"Kết nối chỉ đọc thành công trong {probe.observed_latency_ms} ms; "
            f"phát hiện {probe.records_sampled} bản ghi và {len(probe.columns)} cột trong phạm vi được cấp."
        ),
    )


def trigger_rest_source_sync(
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    source_public_id: str,
    payload: TriggerSourceSyncRequest,
    trigger_type: SyncTriggerType = "MANUAL",
    wake_worker: Callable[[], None] | None = None,
    dns_resolver: DnsResolverFn | None = None,
    http_client_factory: HttpClientFactory | None = None,
    db_connection_factory: DbConnectionFactory | None = None,
) -> SourceSyncRunItem:
    """Execute bounded incremental pull sync across REST, Database (PG/MySQL/SQLServer), and POS/ERP connectors."""
    return execute_pull_connector_sync(
        settings=settings,
        current_user=current_user,
        source_public_id=source_public_id,
        payload=payload,
        trigger_type=trigger_type,
        is_backfill=False,
        preserve_watermark=False,
        wake_worker=wake_worker,
        dns_resolver=dns_resolver,
        http_client_factory=http_client_factory,
        db_connection_factory=db_connection_factory,
    )


def list_source_runs(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    source_public_id: str,
) -> SourceRunListResponse:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    source = session.scalar(
        select(DataSource).where(
            DataSource.source_namespace == profile.source_namespace,
            DataSource.public_id == source_public_id,
        )
    )
    if source is None:
        raise SourceNotFoundError()
    _ensure_source_access(source, scope=scope, write=False)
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

    rows = session.execute(
        select(SourceSyncRun, SalesImportBatch.public_id, AuthUser.username)
        .outerjoin(SalesImportBatch, SourceSyncRun.sales_import_batch_id == SalesImportBatch.id)
        .outerjoin(AuthUser, SourceSyncRun.triggered_by_user_id == AuthUser.id)
        .where(SourceSyncRun.source_id == source.id)
        .order_by(SourceSyncRun.started_at.desc(), SourceSyncRun.id.desc())
        .limit(50)
    ).all()

    items = [
        _run_to_item(
            run,
            source_public_id=source.public_id,
            source_name=source.name,
            batch_public_id=str(batch_pub) if batch_pub else None,
            triggered_by_username=str(uname) if uname else None,
        )
        for run, batch_pub, uname in rows
    ]
    return SourceRunListResponse(source_id=source.public_id, items=items, total=len(items))


def list_integration_api_keys(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> IntegrationApiKeyListResponse:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    stmt = (
        select(IntegrationApiKey, OrgLocation.public_id, OrgLocation.location_name, AuthUser.username)
        .outerjoin(OrgLocation, IntegrationApiKey.location_id == OrgLocation.id)
        .outerjoin(AuthUser, IntegrationApiKey.created_by_user_id == AuthUser.id)
        .where(IntegrationApiKey.source_namespace == profile.source_namespace)
        .order_by(IntegrationApiKey.created_at.desc(), IntegrationApiKey.id.desc())
    )
    if scope.enforced and not scope.has_all_access:
        if scope.allowed_location_ids:
            stmt = stmt.where(IntegrationApiKey.location_id.in_(list(scope.allowed_location_ids)))
        else:
            return IntegrationApiKeyListResponse(items=[], total=0)

    rows = session.execute(stmt).all()
    tenant_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
    )
    allowed_key_ids = filter_accessible_resource_ids(
        session,
        tenant_ctx=tenant_ctx,
        resource_type="API_KEY",
        candidate_ids=[krow.public_id for krow, *_ in rows],
    )
    rows = [row_tuple for row_tuple in rows if row_tuple[0].public_id in allowed_key_ids]
    items: list[IntegrationApiKeyItem] = []
    for krow, loc_pub, loc_name, uname in rows:
        try:
            scopes_list: list[ApiKeyScope] = json.loads(krow.scopes_json)
        except (ValueError, TypeError):
            scopes_list = []
        items.append(
            IntegrationApiKeyItem(
                key_id=krow.public_id,
                name=krow.name,
                key_prefix=krow.key_prefix,
                scopes=scopes_list,
                location_public_id=str(loc_pub) if loc_pub else None,
                location_name=str(loc_name) if loc_name else None,
                is_active=bool(krow.is_active),
                expires_at=krow.expires_at,
                last_used_at=krow.last_used_at,
                revoked_at=krow.revoked_at,
                created_by_username=str(uname) if uname else None,
                created_at=krow.created_at,
            )
        )
    return IntegrationApiKeyListResponse(items=items, total=len(items))


def create_integration_api_key(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateIntegrationApiKeyRequest,
) -> CreateIntegrationApiKeyResponse:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    loc = _resolve_optional_location(
        session,
        source_namespace=profile.source_namespace,
        location_public_id=payload.location_public_id,
        scope=scope,
    )

    unique_scopes: list[ApiKeyScope] = []
    for s in payload.scopes:
        if s not in unique_scopes:
            unique_scopes.append(s)

    plaintext, prefix, digest = generate_integration_key()
    tenant_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
    )
    row = IntegrationApiKey(
        public_id=_generate_public_id("ikey"),
        source_namespace=profile.source_namespace,
        name=payload.name.strip(),
        key_prefix=prefix,
        key_hash_sha256=digest,
        scopes_json=json.dumps(unique_scopes),
        location_id=loc.id if loc else None,
        is_active=True,
        created_by_user_id=current_user.id,
    )
    session.add(row)
    try:
        session.flush()
        if tenant_ctx is not None:
            bind_resource_to_tenant(
                session,
                tenant_db_id=tenant_ctx.tenant_db_id,
                workspace_db_id=tenant_ctx.workspace_db_id,
                resource_type="API_KEY",
                resource_ref_id=row.public_id,
                source_namespace=row.source_namespace,
            )
        record_central_audit_event_safe(
            session,
            source_namespace=row.source_namespace,
            event_domain="ACCESS_CONTROL",
            event_action="INTEGRATION_API_KEY_CREATED",
            summary_vi=f"Phát hành khóa kết nối '{row.name}' ({row.key_prefix}•••).",
            severity="INFO",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            target_type="API_KEY",
            target_id=row.public_id,
            outcome="SUCCEEDED",
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise SourceConflictError(f"Tên khóa tích hợp '{payload.name.strip()}' đã tồn tại.") from exc
    session.refresh(row)

    return CreateIntegrationApiKeyResponse(
        key_id=row.public_id,
        name=row.name,
        key_prefix=row.key_prefix,
        scopes=unique_scopes,
        location_public_id=loc.public_id if loc else None,
        location_name=loc.location_name if loc else None,
        is_active=True,
        expires_at=row.expires_at,
        last_used_at=row.last_used_at,
        revoked_at=row.revoked_at,
        created_by_username=current_user.username,
        created_at=row.created_at,
        plaintext_key=plaintext,
    )


def revoke_integration_api_key(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    key_public_id: str,
) -> None:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    row = session.scalar(
        select(IntegrationApiKey).where(
            IntegrationApiKey.source_namespace == profile.source_namespace,
            IntegrationApiKey.public_id == key_public_id,
        )
    )
    if row is None:
        raise SourceNotFoundError("Không tìm thấy khóa tích hợp tương ứng.")
    if scope.enforced and not scope.has_all_access:
        if row.location_id is None or row.location_id not in scope.allowed_location_ids:
            raise LocationAccessDeniedError()
    tenant_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
    )
    assert_resource_accessible_in_tenant(
        session,
        tenant_ctx=tenant_ctx,
        resource_type="API_KEY",
        resource_ref_id=row.public_id,
    )

    if row.is_active:
        row.is_active = False
        row.revoked_at = _utc_now()
        record_central_audit_event_safe(
            session,
            source_namespace=row.source_namespace,
            event_domain="ACCESS_CONTROL",
            event_action="INTEGRATION_API_KEY_REVOKED",
            summary_vi=f"Thu hồi khóa kết nối '{row.name}' ({row.key_prefix}•••).",
            severity="WARNING",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            target_type="API_KEY",
            target_id=row.public_id,
            outcome="SUCCEEDED",
        )
        session.commit()


def process_signed_webhook(
    session: Session,
    *,
    settings: Settings,
    source_public_id: str,
    delivery_id: str,
    timestamp_header: str | None,
    signature_header: str | None,
    integration_key_header: str | None,
    raw_body: bytes,
    payload: WebhookIntakeRequest,
    wake_worker: Callable[[], None] | None = None,
) -> WebhookIntakeResponse:
    """Authenticate signed webhook event, prevent replay by delivery_id, and commit atomically."""
    cleaned_delivery = (delivery_id or "").strip()
    if not cleaned_delivery or len(cleaned_delivery) > 128:
        raise WebhookAuthError("Thiếu header X-Webhook-Delivery hợp lệ.")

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
    if source.connector_type != "WEBHOOK_INTAKE":
        raise SourceValidationError("Nguồn này không hỗ trợ tiếp nhận Webhook.")
    if source.status == "PAUSED":
        raise SourceConflictError("Nguồn Webhook đang tạm dừng.", error_code="SOURCE_PAUSED")
    if not source.secret_configured or not source.secret_ciphertext:
        raise WebhookAuthError("Nguồn Webhook chưa cấu hình khóa bí mật HMAC.")

    webhook_secret = decrypt_source_secret(source.secret_ciphertext, settings=settings)
    verify_webhook_hmac_signature(
        webhook_secret=webhook_secret,
        timestamp_header=timestamp_header,
        signature_header=signature_header,
        raw_body=raw_body,
    )

    api_key_owner_id: int | None = None
    if integration_key_header is not None and integration_key_header.strip():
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
        if "sources:webhook_ingest" not in key_scopes:
            raise WebhookAuthError("Khóa tích hợp không có quyền 'sources:webhook_ingest'.")
        if (
            key_row.location_id is not None
            and source.location_id is not None
            and key_row.location_id != source.location_id
        ):
            raise WebhookAuthError("Khóa tích hợp không thuộc phạm vi đơn vị của nguồn Webhook.")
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
                        "Khóa tích hợp thuộc về đơn vị tổ chức khác; đã từ chối đẩy dữ liệu vào Webhook.",
                        error_code="TENANT_CROSS_ACCESS_DENIED",
                    )
        key_row.last_used_at = now
        api_key_owner_id = key_row.created_by_user_id

    existing_evt = session.scalar(
        select(SourceWebhookEvent).where(
            SourceWebhookEvent.source_id == source.id,
            SourceWebhookEvent.delivery_id == cleaned_delivery,
        )
    )
    if existing_evt is not None:
        return WebhookIntakeResponse(
            event_id=existing_evt.public_id,
            source_id=source.public_id,
            delivery_id=cleaned_delivery,
            status="DUPLICATE_IGNORED",
            records_committed=0,
            skipped_duplicates=0,
            import_id=None,
            message="Sự kiện Webhook đã được tiếp nhận trước đó (bỏ qua phát lại an toàn).",
        )

    _, _, _, wh_cfg, _ = _decode_source_config(source)
    field_mapping = wh_cfg.field_mapping if wh_cfg else None
    csv_text = records_to_canonical_csv(payload.rows, field_mapping=field_mapping)
    actor_id = _resolve_batch_actor_user_id(
        session,
        api_key_owner_id or source.created_by_user_id,
    )

    batch, inserted_orders, skipped_dups = _commit_canonical_csv_in_tx(
        session,
        settings=settings,
        profile=profile,
        actor_user_id=actor_id,
        csv_text=csv_text,
        source_filename=f"webhook_{source.public_id}.csv",
    )

    now = _utc_now()
    payload_sha = hashlib.sha256(raw_body).hexdigest()
    evt = SourceWebhookEvent(
        public_id=_generate_public_id("whk"),
        source_id=source.id,
        source_namespace=source.source_namespace,
        delivery_id=cleaned_delivery,
        event_type=payload.event_type.strip(),
        signature_verified=True,
        payload_sha256=payload_sha,
        status="COMMITTED",
        sales_import_batch_id=batch.id,
        received_at=now,
    )
    session.add(evt)

    source.last_sync_at = now
    source.last_sync_status = "SUCCEEDED"
    source.last_error_code = None
    source.last_error_message = None
    source.total_synced_records += inserted_orders

    session.add(
        SourceSyncRun(
            public_id=_generate_public_id("srun"),
            source_id=source.id,
            source_namespace=source.source_namespace,
            trigger_type="WEBHOOK",
            status="SUCCEEDED",
            cursor_before=source.cursor_value,
            cursor_after=source.cursor_value,
            records_fetched=len(payload.rows),
            records_committed=inserted_orders,
            skipped_duplicates=skipped_dups,
            sales_import_batch_id=batch.id,
            triggered_by_user_id=actor_id,
            started_at=now,
            finished_at=now,
        )
    )
    session.commit()
    session.refresh(evt)

    if wake_worker is not None and inserted_orders > 0:
        wake_worker()

    return WebhookIntakeResponse(
        event_id=evt.public_id,
        source_id=source.public_id,
        delivery_id=cleaned_delivery,
        status="COMMITTED",
        records_committed=inserted_orders,
        skipped_duplicates=skipped_dups,
        import_id=batch.public_id,
        message=(
            f"Đã xác thực chữ ký và ghi nhận {inserted_orders} đơn hàng mới "
            f"(bỏ qua {skipped_dups} đơn trùng)."
        ),
    )
