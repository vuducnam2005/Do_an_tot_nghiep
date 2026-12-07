from __future__ import annotations

import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Path as FastApiPath, Request, Response, status
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse, PayloadTooLargeError, UnsupportedMediaTypeError
from app.db.session import session_scope
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.sources.governance_service import (
    acknowledge_schema_drift,
    discover_source_schema,
    execute_pull_connector_sync,
    get_source_governance,
    get_sources_overview_summary,
    process_cdc_event_batch,
    resolve_dead_letter_event,
    run_source_reconciliation,
)
from app.modules.sources.schemas import (
    AcknowledgeSchemaDriftRequest,
    CdcBatchIntakeRequest,
    CdcBatchIntakeResponse,
    ConnectorCatalogResponse,
    CreateIntegrationApiKeyRequest,
    CreateIntegrationApiKeyResponse,
    CreateSourceRequest,
    DataSourcePublic,
    IntegrationApiKeyListResponse,
    ReplayDeadLetterRequest,
    ReplayDeadLetterResponse,
    SourceDiscoveryResponse,
    SourceGovernanceResponse,
    SourceListResponse,
    SourceReconciliationRunItem,
    SourceRunListResponse,
    SourceSchemaSnapshotItem,
    SourceSyncRunItem,
    SourceTestConnectionResponse,
    SourcesOverviewSummaryResponse,
    TriggerBackfillRequest,
    TriggerReconciliationRequest,
    TriggerSourceSyncRequest,
    UpdateSourceRequest,
    WebhookIntakeRequest,
    WebhookIntakeResponse,
)
from app.modules.sources.service import (
    build_connector_catalog,
    create_integration_api_key,
    create_source,
    list_integration_api_keys,
    list_source_runs,
    list_sources,
    process_signed_webhook,
    revoke_integration_api_key,
    test_source_connection,
    trigger_rest_source_sync,
    update_source,
)

sources_router = APIRouter(
    prefix="/api/v1/sources",
    tags=["Data Sources & Connectors"],
)

_require_sources_view = require_permission("sources:view")
_require_sources_manage = require_permission("sources:manage")

_SOURCE_ID_PATTERN = r"^src_[0-9a-f]{16,24}$"
_KEY_ID_PATTERN = r"^ikey_[0-9a-f]{16,24}$"
_SNAP_ID_PATTERN = r"^sch_[0-9a-f]{16,24}$"
_DLQ_ID_PATTERN = r"^dlq_[0-9a-f]{16,24}$"
_MAX_WEBHOOK_BYTES = 524_288


def _resolve_wake_callback(request: Request) -> Any:
    worker = getattr(request.app.state, "sales_worker", None)
    if worker is not None and hasattr(worker, "wake"):
        return worker.wake
    return None


@sources_router.get(
    "/connector-catalog",
    response_model=ConnectorCatalogResponse,
    summary="Danh mục đầu nối hỗ trợ thực tế, trạng thái trình điều khiển và năng lực tăng dần/CDC",
)
def get_connector_catalog(
    _: Annotated[AuthUserPublic, Depends(_require_sources_view)],
) -> ConnectorCatalogResponse:
    return build_connector_catalog()


@sources_router.get(
    "/overview-summary",
    response_model=SourcesOverviewSummaryResponse,
    summary="Tóm tắt đồng bộ, độ trễ thực đo và trạng thái đối soát nối vào Tổng quan",
)
def get_sources_overview_summary_route(
    current_user: Annotated[AuthUserPublic, Depends(_require_sources_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SourcesOverviewSummaryResponse:
    with session_scope(settings) as session:
        return get_sources_overview_summary(
            session,
            settings=settings,
            current_user=current_user,
        )


@sources_router.get(
    "/api-keys",
    response_model=IntegrationApiKeyListResponse,
    summary="Danh sách khóa tích hợp phân quyền theo nguồn (đã che khóa gốc)",
)
def get_integration_api_keys(
    current_user: Annotated[AuthUserPublic, Depends(_require_sources_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> IntegrationApiKeyListResponse:
    with session_scope(settings) as session:
        return list_integration_api_keys(
            session,
            settings=settings,
            current_user=current_user,
        )


@sources_router.post(
    "/api-keys",
    status_code=status.HTTP_201_CREATED,
    response_model=CreateIntegrationApiKeyResponse,
    summary="Tạo khóa tích hợp có giới hạn phạm vi quyền (hiển thị một lần)",
    responses={403: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
def post_integration_api_key(
    payload: CreateIntegrationApiKeyRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_sources_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CreateIntegrationApiKeyResponse:
    with session_scope(settings) as session:
        return create_integration_api_key(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@sources_router.delete(
    "/api-keys/{key_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Thu hồi khóa tích hợp",
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
def delete_integration_api_key(
    key_id: Annotated[str, FastApiPath(pattern=_KEY_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_sources_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    with session_scope(settings) as session:
        revoke_integration_api_key(
            session,
            settings=settings,
            current_user=current_user,
            key_public_id=key_id,
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@sources_router.get(
    "",
    response_model=SourceListResponse,
    summary="Danh sách nguồn dữ liệu, trạng thái kết nối và lịch sử đồng bộ gần đây",
)
def get_sources(
    current_user: Annotated[AuthUserPublic, Depends(_require_sources_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SourceListResponse:
    with session_scope(settings) as session:
        return list_sources(
            session,
            settings=settings,
            current_user=current_user,
        )


@sources_router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=DataSourcePublic,
    summary="Đăng ký nguồn dữ liệu hoặc đầu nối CSDL/POS/ERP/CDC mới (mã hóa bí mật phía server)",
    responses={403: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def post_source(
    payload: CreateSourceRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_sources_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DataSourcePublic:
    with session_scope(settings) as session:
        return create_source(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@sources_router.patch(
    "/{source_id}",
    response_model=DataSourcePublic,
    summary="Cập nhật cấu hình nguồn dữ liệu hoặc xoay vòng bí mật kết nối",
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def patch_source(
    source_id: Annotated[str, FastApiPath(pattern=_SOURCE_ID_PATTERN)],
    payload: UpdateSourceRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_sources_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DataSourcePublic:
    with session_scope(settings) as session:
        return update_source(
            session,
            settings=settings,
            current_user=current_user,
            source_public_id=source_id,
            payload=payload,
        )


@sources_router.post(
    "/{source_id}/test-connection",
    response_model=SourceTestConnectionResponse,
    summary="Kiểm tra kết nối chỉ đọc tới nguồn CSDL/POS/ERP/REST (chặn SSRF/redirect/TLS yếu)",
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}, 502: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
def post_test_source_connection(
    source_id: Annotated[str, FastApiPath(pattern=_SOURCE_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_sources_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SourceTestConnectionResponse:
    with session_scope(settings) as session:
        return test_source_connection(
            session,
            settings=settings,
            current_user=current_user,
            source_public_id=source_id,
        )


@sources_router.post(
    "/{source_id}/discover",
    response_model=SourceDiscoveryResponse,
    summary="Khảo sát cấu trúc cột trong đúng phạm vi được cấp và phân loại thay đổi cấu trúc",
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}, 502: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
def post_discover_source_schema(
    source_id: Annotated[str, FastApiPath(pattern=_SOURCE_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_sources_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SourceDiscoveryResponse:
    with session_scope(settings) as session:
        return discover_source_schema(
            session,
            settings=settings,
            current_user=current_user,
            source_public_id=source_id,
        )


@sources_router.get(
    "/{source_id}/governance",
    response_model=SourceGovernanceResponse,
    summary="Chi tiết vận hành nguồn: watermark, lịch sử cấu trúc, sự kiện CDC, hàng đợi lỗi và đối soát",
    responses={404: {"model": ErrorResponse}},
)
def get_source_governance_route(
    source_id: Annotated[str, FastApiPath(pattern=_SOURCE_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_sources_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SourceGovernanceResponse:
    with session_scope(settings) as session:
        return get_source_governance(
            session,
            settings=settings,
            current_user=current_user,
            source_public_id=source_id,
        )


@sources_router.post(
    "/{source_id}/sync",
    response_model=SourceSyncRunItem,
    summary="Chạy đồng bộ tăng dần có con trỏ và watermark cho nguồn CSDL/POS/ERP/REST",
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}, 502: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
def post_trigger_source_sync(
    source_id: Annotated[str, FastApiPath(pattern=_SOURCE_ID_PATTERN)],
    payload: TriggerSourceSyncRequest,
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_sources_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SourceSyncRunItem:
    wake_cb = _resolve_wake_callback(request)
    return trigger_rest_source_sync(
        settings=settings,
        current_user=current_user,
        source_public_id=source_id,
        payload=payload,
        wake_worker=wake_cb,
    )


@sources_router.post(
    "/{source_id}/backfill",
    response_model=SourceSyncRunItem,
    summary="Kéo bù dữ liệu kỳ cũ theo khung ngày mà không kéo lùi dấu mốc tăng dần hiện tại",
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}, 502: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
def post_trigger_source_backfill(
    source_id: Annotated[str, FastApiPath(pattern=_SOURCE_ID_PATTERN)],
    payload: TriggerBackfillRequest,
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_sources_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SourceSyncRunItem:
    wake_cb = _resolve_wake_callback(request)
    return execute_pull_connector_sync(
        settings=settings,
        current_user=current_user,
        source_public_id=source_id,
        payload=payload,
        trigger_type="BACKFILL",
        is_backfill=True,
        preserve_watermark=payload.preserve_watermark,
        wake_worker=wake_cb,
    )


@sources_router.get(
    "/{source_id}/runs",
    response_model=SourceRunListResponse,
    summary="Lịch sử các lần đồng bộ, kéo bù, khảo sát và kiểm tra kết nối của một nguồn",
    responses={404: {"model": ErrorResponse}},
)
def get_source_runs(
    source_id: Annotated[str, FastApiPath(pattern=_SOURCE_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_sources_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SourceRunListResponse:
    with session_scope(settings) as session:
        return list_source_runs(
            session,
            settings=settings,
            current_user=current_user,
            source_public_id=source_id,
        )


@sources_router.post(
    "/{source_id}/schema-snapshots/{snapshot_id}/acknowledge",
    response_model=SourceSchemaSnapshotItem,
    summary="Xác nhận thay đổi cấu trúc cột để mở khóa đồng bộ an toàn",
    responses={404: {"model": ErrorResponse}},
)
def post_acknowledge_schema_drift(
    source_id: Annotated[str, FastApiPath(pattern=_SOURCE_ID_PATTERN)],
    snapshot_id: Annotated[str, FastApiPath(pattern=_SNAP_ID_PATTERN)],
    payload: AcknowledgeSchemaDriftRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_sources_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SourceSchemaSnapshotItem:
    with session_scope(settings) as session:
        return acknowledge_schema_drift(
            session,
            settings=settings,
            current_user=current_user,
            source_public_id=source_id,
            snapshot_public_id=snapshot_id,
            payload=payload,
        )


@sources_router.post(
    "/{source_id}/dead-letters/{dlq_id}/replay",
    response_model=ReplayDeadLetterResponse,
    summary="Phát lại an toàn hoặc đóng bản ghi trong hàng đợi khôi phục lỗi",
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def post_replay_dead_letter(
    source_id: Annotated[str, FastApiPath(pattern=_SOURCE_ID_PATTERN)],
    dlq_id: Annotated[str, FastApiPath(pattern=_DLQ_ID_PATTERN)],
    payload: ReplayDeadLetterRequest,
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_sources_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ReplayDeadLetterResponse:
    wake_cb = _resolve_wake_callback(request)
    with session_scope(settings) as session:
        return resolve_dead_letter_event(
            session,
            settings=settings,
            current_user=current_user,
            source_public_id=source_id,
            dlq_public_id=dlq_id,
            payload=payload,
            wake_worker=wake_cb,
        )


@sources_router.post(
    "/{source_id}/reconcile",
    response_model=SourceReconciliationRunItem,
    summary="Chạy đối soát số đơn và tổng doanh thu giữa nguồn và sổ bán hàng trên nền tảng",
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def post_reconcile_source(
    source_id: Annotated[str, FastApiPath(pattern=_SOURCE_ID_PATTERN)],
    payload: TriggerReconciliationRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_sources_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SourceReconciliationRunItem:
    with session_scope(settings) as session:
        return run_source_reconciliation(
            session,
            settings=settings,
            current_user=current_user,
            source_public_id=source_id,
            payload=payload,
        )


async def _read_bounded_json_body(request: Request) -> bytes:
    ctype = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    if ctype != "application/json":
        raise UnsupportedMediaTypeError()
    chunks: list[bytes] = []
    received = 0
    async for chunk in request.stream():
        if not chunk:
            continue
        received += len(chunk)
        if received > _MAX_WEBHOOK_BYTES:
            raise PayloadTooLargeError("Dữ liệu gửi lên vượt quá giới hạn tối đa 512 KiB.")
        chunks.append(chunk)
    raw_bytes = b"".join(chunks)
    if not raw_bytes.strip():
        raise RequestValidationError(
            [{"loc": ("body",), "msg": "Thiếu nội dung dữ liệu JSON.", "type": "missing"}]
        )
    return raw_bytes


@sources_router.post(
    "/{source_id}/webhook",
    response_model=WebhookIntakeResponse,
    summary="Điểm tiếp nhận Webhook dữ liệu bán hàng có chữ ký HMAC-SHA256 và chống phát lại",
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 413: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def post_source_webhook_intake(
    source_id: Annotated[str, FastApiPath(pattern=_SOURCE_ID_PATTERN)],
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    x_webhook_delivery: Annotated[str | None, Header(alias="X-Webhook-Delivery")] = None,
    x_webhook_timestamp: Annotated[str | None, Header(alias="X-Webhook-Timestamp")] = None,
    x_webhook_signature: Annotated[str | None, Header(alias="X-Webhook-Signature")] = None,
    x_integration_key: Annotated[str | None, Header(alias="X-Integration-Key")] = None,
) -> WebhookIntakeResponse:
    raw_bytes = await _read_bounded_json_body(request)
    try:
        parsed_json = json.loads(raw_bytes.decode("utf-8"))
        payload = WebhookIntakeRequest.model_validate(parsed_json)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RequestValidationError(
            [{"loc": ("body",), "msg": "Payload JSON Webhook không hợp lệ.", "type": "json_invalid"}]
        ) from exc
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from None

    wake_cb = _resolve_wake_callback(request)
    with session_scope(settings) as session:
        return process_signed_webhook(
            session,
            settings=settings,
            source_public_id=source_id,
            delivery_id=x_webhook_delivery or "",
            timestamp_header=x_webhook_timestamp,
            signature_header=x_webhook_signature,
            integration_key_header=x_integration_key,
            raw_body=raw_bytes,
            payload=payload,
            wake_worker=wake_cb,
        )


@sources_router.post(
    "/{source_id}/cdc-events",
    response_model=CdcBatchIntakeResponse,
    summary="Điểm tiếp nhận sự kiện biến động dữ liệu (CDC) có chữ ký HMAC, chống trùng và cách ly DELETE",
    responses={401: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 413: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def post_source_cdc_events(
    source_id: Annotated[str, FastApiPath(pattern=_SOURCE_ID_PATTERN)],
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    x_webhook_timestamp: Annotated[str | None, Header(alias="X-Webhook-Timestamp")] = None,
    x_webhook_signature: Annotated[str | None, Header(alias="X-Webhook-Signature")] = None,
    x_integration_key: Annotated[str | None, Header(alias="X-Integration-Key")] = None,
) -> CdcBatchIntakeResponse:
    raw_bytes = await _read_bounded_json_body(request)
    try:
        parsed_json = json.loads(raw_bytes.decode("utf-8"))
        payload = CdcBatchIntakeRequest.model_validate(parsed_json)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RequestValidationError(
            [{"loc": ("body",), "msg": "Payload JSON CDC không hợp lệ.", "type": "json_invalid"}]
        ) from exc
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from None

    wake_cb = _resolve_wake_callback(request)
    with session_scope(settings) as session:
        return process_cdc_event_batch(
            session,
            settings=settings,
            source_public_id=source_id,
            timestamp_header=x_webhook_timestamp,
            signature_header=x_webhook_signature,
            integration_key_header=x_integration_key,
            raw_body=raw_bytes,
            payload=payload,
            wake_worker=wake_cb,
        )
