"""FastAPI router for /api/v1/ops/* — readiness, telemetry, load/security baselines, and release events."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from app.ai.providers.base import AiProvider
from app.ai.router import get_ai_provider
from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.db.session import session_scope
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.ops.key_data import OpsKeyDataResponse, get_ops_key_data
from app.modules.ops.schemas import (
    OpsCompatContractResponse,
    OpsDeploymentEventItem,
    OpsOverviewResponse,
    OpsOverviewSummaryResponse,
    OpsReadinessResponse,
    OpsTelemetryRollupItem,
    OpsVerificationRunItem,
    RecordDeploymentEventRequest,
    RunLoadBaselineRequest,
    StockReconciliationResponse,
)
from app.modules.ops.service import (
    flush_telemetry_snapshot,
    get_ops_compat_contract,
    get_ops_overview,
    get_ops_overview_summary,
    get_stock_reconciliation_status,
    record_deployment_event,
    run_and_record_load_baseline,
    run_and_record_release_repro,
    run_and_record_security_scan,
)
from app.modules.ops.telemetry import evaluate_dependency_readiness

ops_router = APIRouter(
    prefix="/api/v1/ops",
    tags=["Observability & Deployment"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)

_NO_STORE = {"Cache-Control": "private, no-store"}


@ops_router.get(
    "/readiness",
    response_model=OpsReadinessResponse,
    summary="Kiểm tra mức độ sẵn sàng phụ thuộc thực tế theo quyền vận hành",
)
def get_ops_readiness_endpoint(
    request: Request,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("ops:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OpsReadinessResponse:
    del current_user
    response.headers.update(_NO_STORE)
    return evaluate_dependency_readiness(settings, app_state=request.app.state)


@ops_router.get(
    "/overview",
    response_model=OpsOverviewResponse,
    summary="Toàn cảnh đo lường độ trễ, lỗi, tài nguyên, hàng đợi, kiểm định và lịch sử phát hành",
)
def get_ops_overview_endpoint(
    request: Request,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("ops:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OpsOverviewResponse:
    response.headers.update(_NO_STORE)
    paths_cnt = len(getattr(request.app, "routes", []))
    with session_scope(settings) as session:
        return get_ops_overview(
            session,
            settings=settings,
            current_user=current_user,
            app_state=request.app.state,
            openapi_paths_count=paths_cnt,
        )


@ops_router.get(
    "/overview-summary",
    response_model=OpsOverviewSummaryResponse,
    summary="Tóm tắt tình trạng vận hành, độ trễ và phát hành theo quyền cho Tổng quan",
)
def get_ops_overview_summary_endpoint(
    request: Request,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("ops:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OpsOverviewSummaryResponse:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return get_ops_overview_summary(
            session,
            settings=settings,
            current_user=current_user,
            app_state=request.app.state,
        )


@ops_router.get(
    "/key-data",
    response_model=OpsKeyDataResponse,
    summary="Chính sách đã ban hành và tiếp nhận, trợ lý AI và các thao tác quan trọng trong 30 ngày",
)
def get_ops_key_data_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("ops:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    provider: Annotated[AiProvider, Depends(get_ai_provider)],
) -> OpsKeyDataResponse:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return get_ops_key_data(
            session,
            settings=settings,
            current_user=current_user,
            assistant_ready=provider.get_status().can_generate,
        )


@ops_router.get(
    "/stock-reconciliation",
    response_model=StockReconciliationResponse,
    summary="Kết quả đối soát tồn kho gần nhất",
)
def get_stock_reconciliation_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("ops:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> StockReconciliationResponse:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return get_stock_reconciliation_status(session, settings=settings, current_user=current_user)


@ops_router.get(
    "/compat",
    response_model=OpsCompatContractResponse,
    summary="Kiểm tra hợp đồng tương thích phiên bản và chính sách bộ nhớ đệm",
)
def get_ops_compat_endpoint(
    request: Request,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("ops:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OpsCompatContractResponse:
    del current_user
    response.headers.update(_NO_STORE)
    paths_cnt = len(getattr(request.app, "routes", []))
    return get_ops_compat_contract(settings, openapi_paths_count=paths_cnt)


@ops_router.post(
    "/telemetry/flush",
    response_model=OpsTelemetryRollupItem,
    status_code=status.HTTP_201_CREATED,
    summary="Lưu ảnh chụp đo lường độ trễ, tỷ lệ lỗi và tài nguyên hiện tại",
)
def post_flush_telemetry_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("ops:manage"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OpsTelemetryRollupItem:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return flush_telemetry_snapshot(session, settings=settings, current_user=current_user)


@ops_router.post(
    "/verify/security-scan",
    response_model=OpsVerificationRunItem,
    status_code=status.HTTP_201_CREATED,
    summary="Chạy quét bảo mật, phát hiện lộ bí mật, vệ sinh AST và ghim phiên bản thư viện",
)
def post_verify_security_scan_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("ops:manage"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OpsVerificationRunItem:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return run_and_record_security_scan(session, settings=settings, current_user=current_user)


@ops_router.post(
    "/verify/load-baseline",
    response_model=OpsVerificationRunItem,
    status_code=status.HTTP_201_CREATED,
    summary="Chạy đo tải & độ trễ cơ sở nội bộ",
)
def post_verify_load_baseline_endpoint(
    request: Request,
    response: Response,
    payload: RunLoadBaselineRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("ops:manage"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OpsVerificationRunItem:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return run_and_record_load_baseline(
            session,
            settings=settings,
            current_user=current_user,
            asgi_app=request.app,
            rounds=payload.rounds,
        )


@ops_router.post(
    "/verify/release-repro",
    response_model=OpsVerificationRunItem,
    status_code=status.HTTP_201_CREATED,
    summary="Kiểm thử đóng gói phát hành sạch và tái lập giải nén không chứa bí mật",
)
def post_verify_release_repro_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("ops:manage"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OpsVerificationRunItem:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return run_and_record_release_repro(session, settings=settings, current_user=current_user)


@ops_router.post(
    "/deployments",
    response_model=OpsDeploymentEventItem,
    status_code=status.HTTP_201_CREATED,
    summary="Ghi nhận sự kiện phát hành, kiểm tra staging hoặc hoàn nguyên theo sự kiện thực tế",
)
def post_record_deployment_event_endpoint(
    response: Response,
    payload: RecordDeploymentEventRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("ops:manage"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OpsDeploymentEventItem:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return record_deployment_event(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )
