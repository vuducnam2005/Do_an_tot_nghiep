"""`/api/v1/decisions/policy-board`: read the board, open its evidence, approve or submit one card."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from app.ai.providers.base import AiProvider
from app.ai.router import get_ai_provider
from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.db.session import session_scope
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.recommendations.policy_actions import (
    decide_policy,
    list_policy_pipeline,
    revert_policy_price,
)
from app.modules.recommendations.policy_ai_stream import stream_policy_ai_advice
from app.modules.recommendations.policy_board import get_policy_board, get_policy_evidence
from app.modules.recommendations.policy_optimizer import execute_policy_batch, optimize_policy_batch
from app.modules.recommendations.policy_outcomes import get_auto_outcome_scoreboard
from app.modules.recommendations.policy_schemas import (
    AutoOutcomeScoreboardResponse,
    ExecuteBatchRequest,
    ExecuteBatchResponse,
    OptimizeBatchRequest,
    OptimizeBatchResponse,
    PolicyAiAdviseRequest,
    PolicyBoardResponse,
    PolicyDecisionRequest,
    PolicyDecisionResponse,
    PolicyEvidenceResponse,
    PolicyGroup,
    PolicyHorizonDays,
    PolicyKind,
    PolicyLane,
    PolicyPipelineResponse,
    PolicyPriceRevertRequest,
    PolicyPriceRevertResponse,
)
from app.modules.replenishment.schemas import ServiceLevelCode

_view_decisions = require_permission("decisions:view")
_view_inventory = require_permission("inventory:view")
_propose = require_permission("decisions:propose")
_approve = require_permission("decisions:approve")
_adjust_inventory = require_permission("inventory:adjust")

policy_board_router = APIRouter(
    prefix="/api/v1/decisions/policy-board",
    tags=["Policy Board"],
    dependencies=[Depends(_view_decisions), Depends(_view_inventory)],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422, 503)},
)

Reader = Annotated[AuthUserPublic, Depends(_view_decisions)]
AppSettings = Annotated[Settings, Depends(get_settings)]
LocationQuery = Annotated[str | None, Query(max_length=40)]


@policy_board_router.get("", response_model=PolicyBoardResponse, summary="Bảng quyết định nhập – xuất – điều phối")
def read_policy_board(
    current_user: Reader,
    settings: AppSettings,
    location_id: LocationQuery = None,
    group: PolicyGroup | None = None,
    lane: PolicyLane | None = None,
    show_minor: bool = False,
    horizon_days: Annotated[PolicyHorizonDays, Query()] = 7,
    service_level: ServiceLevelCode = "SL_90",
    q: Annotated[str | None, Query(max_length=120)] = None,
    product_id: Annotated[str | None, Query(max_length=128)] = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 10,
) -> PolicyBoardResponse:
    with session_scope(settings) as session:
        return get_policy_board(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            group=group,
            lane=lane,
            show_minor=show_minor,
            horizon_days=horizon_days,
            service_level=service_level,
            search=q,
            product_id=product_id,
            page=page,
            page_size=page_size,
        )


@policy_board_router.get("/evidence", response_model=PolicyEvidenceResponse, summary="Căn cứ và công thức của một thẻ")
def read_policy_evidence(
    current_user: Reader,
    settings: AppSettings,
    kind: PolicyKind,
    product_id: Annotated[str, Query(min_length=1, max_length=128)],
    location_id: LocationQuery = None,
    horizon_days: Annotated[PolicyHorizonDays, Query()] = 7,
    service_level: ServiceLevelCode = "SL_90",
) -> PolicyEvidenceResponse:
    with session_scope(settings) as session:
        return get_policy_evidence(
            session,
            settings=settings,
            current_user=current_user,
            kind=kind,
            product_id=product_id,
            location_id=location_id,
            horizon_days=horizon_days,
            service_level=service_level,
        )


@policy_board_router.get("/pipeline", response_model=PolicyPipelineResponse, summary="Đề xuất chờ duyệt và đang thực hiện")
def read_policy_pipeline(
    current_user: Reader, settings: AppSettings, location_id: LocationQuery = None
) -> PolicyPipelineResponse:
    return list_policy_pipeline(settings, current_user, location_id=location_id)


@policy_board_router.post(
    "/approve",
    response_model=PolicyDecisionResponse,
    dependencies=[Depends(_adjust_inventory)],
    summary="Duyệt một chính sách và tạo phiếu nháp hoặc giao việc",
)
def post_approve_policy(
    payload: PolicyDecisionRequest,
    current_user: Annotated[AuthUserPublic, Depends(_approve)],
    settings: AppSettings,
) -> PolicyDecisionResponse:
    return decide_policy(settings, current_user, payload, approve=True)


@policy_board_router.post(
    "/submit", response_model=PolicyDecisionResponse, summary="Gửi một chính sách chờ người có quyền phê duyệt"
)
def post_submit_policy(
    payload: PolicyDecisionRequest,
    current_user: Annotated[AuthUserPublic, Depends(_propose)],
    settings: AppSettings,
) -> PolicyDecisionResponse:
    return decide_policy(settings, current_user, payload, approve=False)


@policy_board_router.post(
    "/revert-price",
    response_model=PolicyPriceRevertResponse,
    summary="Hoàn tác giá bán vừa thay đổi từ Hỗ trợ quyết định",
)
def post_revert_policy_price(
    payload: PolicyPriceRevertRequest,
    current_user: Annotated[AuthUserPublic, Depends(_approve)],
    settings: AppSettings,
) -> PolicyPriceRevertResponse:
    return revert_policy_price(settings, current_user, payload)


@policy_board_router.post(
    "/optimize-batch",
    response_model=OptimizeBatchResponse,
    summary="Tính phương án tối ưu giỏ quyết định theo ngân sách tiền mặt",
)
def post_optimize_policy_batch(
    payload: OptimizeBatchRequest,
    current_user: Reader,
    settings: AppSettings,
) -> OptimizeBatchResponse:
    with session_scope(settings) as session:
        return optimize_policy_batch(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )


@policy_board_router.post(
    "/execute-batch",
    response_model=ExecuteBatchResponse,
    dependencies=[Depends(_adjust_inventory)],
    summary="Duyệt thực thi gộp các quyết định đã chọn (Điều chuyển 0 ₫, Nhập hàng trừ tiền, Giá & Xả tồn)",
)
def post_execute_policy_batch(
    payload: ExecuteBatchRequest,
    current_user: Annotated[AuthUserPublic, Depends(_approve)],
    settings: AppSettings,
) -> ExecuteBatchResponse:
    return execute_policy_batch(settings, current_user, payload)


@policy_board_router.post(
    "/ai-advise/stream",
    summary="Cố vấn AI phân tích nhanh quyết định theo thời gian thực (SSE streaming)",
)
async def post_stream_policy_ai_advice(
    payload: PolicyAiAdviseRequest,
    current_user: Reader,
    settings: AppSettings,
    provider: Annotated[AiProvider, Depends(get_ai_provider)],
) -> StreamingResponse:
    return StreamingResponse(
        stream_policy_ai_advice(
            settings=settings,
            current_user=current_user,
            provider=provider,
            payload=payload,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@policy_board_router.get(
    "/auto-outcomes",
    response_model=AutoOutcomeScoreboardResponse,
    summary="Bảng điểm tự động đo lường hiệu quả ROI sau quyết định",
)
def read_auto_outcomes(
    current_user: Reader,
    settings: AppSettings,
    window_days: Annotated[int, Query(ge=1, le=90)] = 30,
    location_id: LocationQuery = None,
) -> AutoOutcomeScoreboardResponse:
    with session_scope(settings) as session:
        return get_auto_outcome_scoreboard(
            session,
            settings=settings,
            current_user=current_user,
            window_days=window_days,
            location_id=location_id,
        )
