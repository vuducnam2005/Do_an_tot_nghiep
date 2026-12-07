"""FastAPI router for Monte Carlo risk simulation, cost-aware MILP optimization,
risk-adjusted comparisons, grounded AI explanations, and DecisionProposal handoff (SIMULATION-66).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.ai.providers.base import AiProvider
from app.ai.rate_limiter import LocalAiRateLimiter, get_ai_rate_limiter
from app.ai.router import get_ai_provider
from app.core.config import Settings, get_settings
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.scenarios.schemas import ShareScenarioRequest
from app.modules.simulation.schemas import (
    CreateSimulationStudyRequest,
    ExplainSimulationRequest,
    MonteCarloPreviewRequest,
    MonteCarloPreviewResponse,
    OptimizationPreviewRequest,
    OptimizationPreviewResponse,
    ProposeSimulationDecisionRequest,
    ProposeSimulationDecisionResponse,
    SimulationComparisonRequest,
    SimulationComparisonResponse,
    SimulationExplainResponse,
    SimulationOverviewSummaryResponse,
    SimulationStudyDetailResponse,
    SimulationStudySummaryItem,
    SimulationWorkspaceResponse,
    UpdateSimulationStudyRequest,
)
from app.modules.simulation.service import (
    archive_simulation_study,
    compare_simulation_studies,
    create_simulation_study,
    explain_simulation_grounded,
    get_simulation_overview_summary,
    get_simulation_study_detail,
    get_simulation_workspace,
    preview_monte_carlo,
    preview_optimization,
    propose_decision_from_simulation,
    share_simulation_study,
    update_simulation_study,
)

simulation_router = APIRouter(
    prefix="/api/v1/simulation",
    tags=["Monte Carlo & Optimization"],
    dependencies=[Depends(require_permission("scenarios:view"))],
)


def _set_no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"


@simulation_router.get(
    "/workspace",
    response_model=SimulationWorkspaceResponse,
    summary="Không gian mô phỏng Monte Carlo, kiểm tra sẵn sàng giá vốn – thời gian giao và phương án tối ưu đã lưu",
)
def read_simulation_workspace(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("scenarios:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: Annotated[str | None, Query(max_length=40)] = None,
    category: Annotated[str | None, Query(max_length=120)] = None,
    product_id: Annotated[str | None, Query(max_length=128)] = None,
) -> SimulationWorkspaceResponse:
    _set_no_store(response)
    return get_simulation_workspace(
        settings,
        current_user,
        location_id=location_id,
        category=category,
        product_id=product_id,
    )


@simulation_router.get(
    "/overview-summary",
    response_model=SimulationOverviewSummaryResponse,
    summary="Tóm tắt Tổng quan tách biệt Thực tế vs Mô phỏng và liên kết chuỗi Phương án -> Đề xuất -> Kết quả (0 LLM call)",
)
def read_simulation_overview_summary(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("scenarios:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: Annotated[str | None, Query(max_length=40)] = None,
) -> SimulationOverviewSummaryResponse:
    _set_no_store(response)
    return get_simulation_overview_summary(settings, current_user, location_id=location_id)


@simulation_router.post(
    "/monte-carlo/preview",
    response_model=MonteCarloPreviewResponse,
    summary="Chạy mô phỏng Monte Carlo hạt giống tất định, ma trận tương quan Copula và độ nhạy Tornado",
)
def post_monte_carlo_preview(
    response: Response,
    payload: MonteCarloPreviewRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("scenarios:simulate"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MonteCarloPreviewResponse:
    _set_no_store(response)
    return preview_monte_carlo(settings, current_user, payload)


@simulation_router.post(
    "/optimization/preview",
    response_model=OptimizationPreviewResponse,
    summary="Chạy tối ưu quy hoạch nguyên hỗn hợp ngân sách – tồn kho có kiểm định tập khả thi và đối chứng chính sách đơn giản",
)
def post_optimization_preview(
    response: Response,
    payload: OptimizationPreviewRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("scenarios:simulate"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OptimizationPreviewResponse:
    _set_no_store(response)
    return preview_optimization(settings, current_user, payload)


@simulation_router.post(
    "/studies",
    response_model=SimulationStudyDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Lưu phương án mô phỏng rủi ro hoặc tối ưu ngân sách gắn cứng phiên chụp và hạt giống",
)
def post_create_simulation_study(
    response: Response,
    payload: CreateSimulationStudyRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("scenarios:simulate"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SimulationStudyDetailResponse:
    _set_no_store(response)
    return create_simulation_study(settings, current_user, payload)


@simulation_router.get(
    "/studies/{study_id}",
    response_model=SimulationStudyDetailResponse,
    summary="Xem chi tiết phương án mô phỏng/tối ưu, các dòng phân bổ và lịch sử phiên bản",
)
def read_simulation_study(
    study_id: str,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("scenarios:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SimulationStudyDetailResponse:
    _set_no_store(response)
    return get_simulation_study_detail(settings, current_user, study_id)


@simulation_router.put(
    "/studies/{study_id}",
    response_model=SimulationStudyDetailResponse,
    summary="Cập nhật phương án thành phiên bản bất biến mới (v2, v3, ...) hoặc ghim lên Tổng quan",
)
def put_update_simulation_study(
    study_id: str,
    response: Response,
    payload: UpdateSimulationStudyRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("scenarios:simulate"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SimulationStudyDetailResponse:
    _set_no_store(response)
    return update_simulation_study(settings, current_user, study_id, payload)


@simulation_router.delete(
    "/studies/{study_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Lưu trữ (xóa mềm) phương án mô phỏng/tối ưu thuộc sở hữu cá nhân",
)
def delete_simulation_study_route(
    study_id: str,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("scenarios:simulate"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    archive_simulation_study(settings, current_user, study_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@simulation_router.put(
    "/studies/{study_id}/share",
    response_model=SimulationStudySummaryItem,
    summary="Cập nhật quyền chia sẻ phương án mô phỏng/tối ưu theo vai trò hoặc thành viên",
)
def put_share_simulation_study(
    study_id: str,
    response: Response,
    payload: ShareScenarioRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("scenarios:share"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SimulationStudySummaryItem:
    _set_no_store(response)
    return share_simulation_study(settings, current_user, study_id, payload)


@simulation_router.post(
    "/studies/{study_id}/propose-decision",
    response_model=ProposeSimulationDecisionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Chuyển phương án khả thi thành Đề xuất quyết định chờ phê duyệt (không tự thực thi)",
)
def post_propose_simulation_decision(
    study_id: str,
    response: Response,
    payload: ProposeSimulationDecisionRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("decisions:propose"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProposeSimulationDecisionResponse:
    _set_no_store(response)
    return propose_decision_from_simulation(settings, current_user, study_id, payload)


@simulation_router.post(
    "/comparisons",
    response_model=SimulationComparisonResponse,
    summary="So sánh cạnh nhau và xếp hạng điều chỉnh rủi ro (Mean–CVaR) giữa 2..4 phương án",
)
def post_compare_simulation_studies(
    response: Response,
    payload: SimulationComparisonRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("scenarios:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SimulationComparisonResponse:
    _set_no_store(response)
    return compare_simulation_studies(settings, current_user, payload)


@simulation_router.post(
    "/explain",
    response_model=SimulationExplainResponse,
    summary="Giải thích phương án hoặc bảng đối chiếu rủi ro có kiểm chứng số học qua Gemini AI",
)
def post_explain_simulation(
    response: Response,
    payload: ExplainSimulationRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("scenarios:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    provider: Annotated[AiProvider, Depends(get_ai_provider)],
    rate_limiter: Annotated[LocalAiRateLimiter, Depends(get_ai_rate_limiter)],
) -> SimulationExplainResponse:
    _set_no_store(response)
    return explain_simulation_grounded(
        settings=settings,
        current_user=current_user,
        provider=provider,
        rate_limiter=rate_limiter,
        payload=payload,
    )
