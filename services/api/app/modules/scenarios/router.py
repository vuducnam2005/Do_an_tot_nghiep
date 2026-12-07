from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.ai.providers.base import AiProvider
from app.ai.rate_limiter import LocalAiRateLimiter, get_ai_rate_limiter
from app.ai.router import get_ai_provider
from app.core.config import Settings, get_settings
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.scenarios.schemas import (
    CompareScenariosRequest,
    CreateScenarioRequest,
    ExplainScenarioRequest,
    ScenarioComparisonResponse,
    ScenarioDetailResponse,
    ScenarioExplainResponse,
    ScenarioOverviewSelectionResponse,
    ScenarioPreviewRequest,
    ScenarioPreviewResponse,
    ScenarioSummaryItem,
    ScenarioWorkspaceResponse,
    ShareScenarioRequest,
    UpdateOverviewScenarioSelectionRequest,
    UpdateScenarioRequest,
)
from app.modules.scenarios.service import (
    compare_what_if_scenarios,
    create_what_if_scenario,
    delete_what_if_scenario,
    explain_what_if_scenario,
    get_overview_scenario_selection,
    get_scenarios_workspace,
    get_what_if_scenario_detail,
    preview_what_if_scenario,
    share_what_if_scenario,
    update_overview_scenario_selection,
    update_what_if_scenario,
)

scenarios_router = APIRouter(
    prefix="/api/v1/scenarios",
    tags=["What-If Scenarios"],
    dependencies=[Depends(require_permission("scenarios:view"))],
)


@scenarios_router.get(
    "/workspace",
    response_model=ScenarioWorkspaceResponse,
    summary="Không gian mô phỏng phương án, bộ lọc được phép và danh sách đã lưu",
)
def read_scenarios_workspace(
    current_user: Annotated[AuthUserPublic, Depends(require_permission("scenarios:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ScenarioWorkspaceResponse:
    return get_scenarios_workspace(settings, current_user)


@scenarios_router.get(
    "/overview-selection",
    response_model=ScenarioOverviewSelectionResponse,
    summary="Lấy phương án đã lưu được chọn hiển thị trên Tổng quan (0 LLM call)",
)
def read_overview_scenario_selection(
    current_user: Annotated[AuthUserPublic, Depends(require_permission("scenarios:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    scenario_id: Annotated[str | None, Query(max_length=32)] = None,
) -> ScenarioOverviewSelectionResponse:
    return get_overview_scenario_selection(
        settings,
        current_user,
        requested_scenario_id=scenario_id,
    )


@scenarios_router.put(
    "/overview-selection",
    response_model=ScenarioOverviewSelectionResponse,
    summary="Ghim hoặc bỏ ghim một phương án đã lưu lên Tổng quan",
)
def put_overview_scenario_selection(
    payload: UpdateOverviewScenarioSelectionRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("scenarios:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ScenarioOverviewSelectionResponse:
    return update_overview_scenario_selection(settings, current_user, payload)


@scenarios_router.post(
    "/preview",
    response_model=ScenarioPreviewResponse,
    summary="Chạy mô phỏng giả định giá – sản lượng – doanh thu tất định (chỉ đọc)",
)
def post_preview_scenario(
    payload: ScenarioPreviewRequest,
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("scenarios:simulate"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ScenarioPreviewResponse:
    return preview_what_if_scenario(settings, current_user, payload)


@scenarios_router.post(
    "",
    response_model=ScenarioDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Lưu phương án mô phỏng gắn cứng phiên chụp và kết quả nền",
)
def post_create_scenario(
    payload: CreateScenarioRequest,
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("scenarios:simulate"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ScenarioDetailResponse:
    return create_what_if_scenario(settings, current_user, payload)


@scenarios_router.post(
    "/compare",
    response_model=ScenarioComparisonResponse,
    summary="So sánh cạnh nhau nhiều phương án mô phỏng được phép truy cập",
)
def post_compare_scenarios(
    payload: CompareScenariosRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("scenarios:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ScenarioComparisonResponse:
    return compare_what_if_scenarios(settings, current_user, payload)


@scenarios_router.post(
    "/explain",
    response_model=ScenarioExplainResponse,
    summary="Giải thích giả định mô phỏng có đối chiếu số liệu qua Gemini AI",
)
def post_explain_scenario(
    payload: ExplainScenarioRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("scenarios:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    provider: Annotated[AiProvider, Depends(get_ai_provider)],
    rate_limiter: Annotated[LocalAiRateLimiter, Depends(get_ai_rate_limiter)],
) -> ScenarioExplainResponse:
    return explain_what_if_scenario(
        settings=settings,
        current_user=current_user,
        provider=provider,
        rate_limiter=rate_limiter,
        payload=payload,
    )


@scenarios_router.get(
    "/{scenario_id}",
    response_model=ScenarioDetailResponse,
    summary="Xem chi tiết phương án mô phỏng đã lưu và lịch sử phiên bản",
)
def read_scenario_detail(
    scenario_id: str,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("scenarios:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ScenarioDetailResponse:
    return get_what_if_scenario_detail(settings, current_user, scenario_id)


@scenarios_router.put(
    "/{scenario_id}",
    response_model=ScenarioDetailResponse,
    summary="Cập nhật phương án mô phỏng thành phiên bản mới bất biến (v2, v3, ...)",
)
def put_update_scenario(
    scenario_id: str,
    payload: UpdateScenarioRequest,
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("scenarios:simulate"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ScenarioDetailResponse:
    return update_what_if_scenario(settings, current_user, scenario_id, payload)


@scenarios_router.delete(
    "/{scenario_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Xóa mềm (lưu trữ) phương án mô phỏng thuộc sở hữu cá nhân",
)
def remove_scenario(
    scenario_id: str,
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("scenarios:simulate"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    delete_what_if_scenario(settings, current_user, scenario_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@scenarios_router.put(
    "/{scenario_id}/share",
    response_model=ScenarioSummaryItem,
    summary="Chia sẻ phương án mô phỏng theo vai trò hoặc danh sách tài khoản",
)
def put_share_scenario(
    scenario_id: str,
    payload: ShareScenarioRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("scenarios:share"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ScenarioSummaryItem:
    return share_what_if_scenario(settings, current_user, scenario_id, payload)
