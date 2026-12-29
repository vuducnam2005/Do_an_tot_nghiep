from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path as FastApiPath, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BeforeValidator

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.db.session import session_scope
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.products.parser import MAX_PRODUCT_JSON_COMMAND_BYTES
from app.modules.products.router import _read_bounded_json
from app.modules.replenishment.ready import read_replenishment_preview
from app.modules.replenishment.schemas import (
    _coerce_horizon_days,
    AdjustReplenishmentPlanRequest,
    ApproveReplenishmentPlanRequest,
    CreateReplenishmentDraftsRequest,
    CreateReplenishmentPlanRequest,
    EvaluateReplenishmentOutcomeRequest,
    RejectReplenishmentPlanRequest,
    ReplenishmentComputationResult,
    ReplenishmentOverviewSummaryResponse,
    ReplenishmentPlanDetailResponse,
    ReplenishmentPlansListResponse,
    ReplenishmentPolicyRequest,
    ReplenishmentWorkspaceResponse,
    SubmitReplenishmentPlanRequest,
)
from app.modules.replenishment.service import (
    adjust_replenishment_plan,
    approve_replenishment_plan,
    create_replenishment_drafts,
    create_replenishment_plan,
    evaluate_replenishment_outcome,
    get_replenishment_overview_summary,
    get_replenishment_plan_detail,
    get_replenishment_workspace,
    list_replenishment_plans,
    reject_replenishment_plan,
    submit_replenishment_plan,
)

# Every other status is a line someone has to act on
_PLAN_ID_PATTERN = r"^rpln_[0-9a-f]{16,24}$"

_require_decisions_view = require_permission("decisions:view")
_require_decisions_propose = require_permission("decisions:propose")
_require_decisions_approve = require_permission("decisions:approve")
_require_inventory_view = require_permission("inventory:view")
_require_inventory_adjust = require_permission("inventory:adjust")

replenishment_router = APIRouter(
    prefix="/api/v1/replenishment",
    tags=["Replenishment & Stock Allocation Plans"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


@replenishment_router.get(
    "/workspace",
    response_model=ReplenishmentWorkspaceResponse,
    summary="Không gian cấu hình, giả định mức đệm an toàn và tổng quan kế hoạch bổ sung hàng",
)
def get_workspace_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_view)],
    _: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ReplenishmentWorkspaceResponse:
    with session_scope(settings) as session:
        return get_replenishment_workspace(
            session,
            settings=settings,
            current_user=current_user,
        )


@replenishment_router.get(
    "/overview-summary",
    response_model=ReplenishmentOverviewSummaryResponse,
    summary="Tóm tắt các đề xuất bổ sung/điều chuyển có căn cứ đã xác minh cho khối D10 trên Tổng quan",
)
def get_overview_summary_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_view)],
    _: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=40),
    review_horizon_days: Annotated[
        Literal[7, 14, 30],
        BeforeValidator(_coerce_horizon_days),
        Query(description="Kỳ rà soát bổ sung (7, 14 hoặc 30 ngày)."),
    ] = 7,
) -> ReplenishmentOverviewSummaryResponse:
    with session_scope(settings) as session:
        return get_replenishment_overview_summary(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            review_horizon_days=review_horizon_days,
        )


@replenishment_router.post(
    "/preview",
    response_model=ReplenishmentComputationResult,
    summary="Xem trước tính toán vị thế tồn kho, điều chuyển nội bộ vs đặt mua, MOQ/bội số và ràng buộc ngân sách (không ghi dữ liệu)",
)
async def preview_replenishment_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_view)],
    _: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    lines_per_group: int | None = Query(
        default=None,
        ge=1,
        le=500,
        description="Số dòng tối đa mỗi nhóm (cần bù, thiếu thông tin, đủ hàng); bỏ trống thì trả mọi dòng",
    ),
) -> ReplenishmentComputationResult:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=ReplenishmentPolicyRequest,
    )

    def evaluate() -> ReplenishmentComputationResult:
        with session_scope(settings) as session:
            return read_replenishment_preview(
                session,
                settings=settings,
                current_user=current_user,
                payload=payload,
                lines_per_group=lines_per_group,
            )

    # Off the event loop: a chain-wide calculation takes seconds and must not hold up other requests
    return await run_in_threadpool(evaluate)


@replenishment_router.get(
    "/plans",
    response_model=ReplenishmentPlansListResponse,
    summary="Danh sách kế hoạch bổ sung và phân bổ hàng theo quyền chi nhánh",
)
def list_plans_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_view)],
    _: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    status_filter: str | None = Query(default=None, alias="status", max_length=32),
    location_id: str | None = Query(default=None, max_length=40),
    page: int = Query(default=1, ge=1, le=5000),
    page_size: int = Query(default=20, ge=1, le=100),
) -> ReplenishmentPlansListResponse:
    with session_scope(settings) as session:
        return list_replenishment_plans(
            session,
            settings=settings,
            current_user=current_user,
            status_filter=status_filter,
            location_id=location_id,
            page=page,
            page_size=page_size,
        )


@replenishment_router.post(
    "/plans",
    response_model=ReplenishmentPlanDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Khởi tạo kế hoạch bổ sung hàng kèm bản chụp dẫn chứng bất biến v1",
)
async def create_plan_endpoint(
    request: Request,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_propose)],
    _: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ReplenishmentPlanDetailResponse:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=CreateReplenishmentPlanRequest,
    )
    with session_scope(settings) as session:
        detail, is_replay = create_replenishment_plan(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )
    if is_replay:
        response.status_code = status.HTTP_200_OK
    return detail


@replenishment_router.get(
    "/plans/{plan_id}",
    response_model=ReplenishmentPlanDetailResponse,
    summary="Chi tiết kế hoạch bổ sung hàng, giải trình làm tròn, lịch sử phiên bản và chứng từ nháp đã sinh",
)
def get_plan_detail_endpoint(
    plan_id: Annotated[str, FastApiPath(pattern=_PLAN_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_view)],
    _: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ReplenishmentPlanDetailResponse:
    with session_scope(settings) as session:
        return get_replenishment_plan_detail(
            session,
            settings=settings,
            current_user=current_user,
            plan_id=plan_id,
        )


@replenishment_router.post(
    "/plans/{plan_id}/adjust",
    response_model=ReplenishmentPlanDetailResponse,
    summary="Quản lý điều chỉnh số lượng hoặc làm mới dẫn chứng sang phiên bản bất biến kế tiếp (v2, v3, ...)",
)
async def adjust_plan_endpoint(
    request: Request,
    plan_id: Annotated[str, FastApiPath(pattern=_PLAN_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_propose)],
    _: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ReplenishmentPlanDetailResponse:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=AdjustReplenishmentPlanRequest,
    )
    with session_scope(settings) as session:
        return adjust_replenishment_plan(
            session,
            settings=settings,
            current_user=current_user,
            plan_id=plan_id,
            payload=payload,
        )


@replenishment_router.post(
    "/plans/{plan_id}/submit",
    response_model=ReplenishmentPlanDetailResponse,
    summary="Gửi kế hoạch bổ sung nháp sang trạng thái chờ quản lý phê duyệt",
)
async def submit_plan_endpoint(
    request: Request,
    plan_id: Annotated[str, FastApiPath(pattern=_PLAN_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_propose)],
    _: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ReplenishmentPlanDetailResponse:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=SubmitReplenishmentPlanRequest,
    )
    with session_scope(settings) as session:
        return submit_replenishment_plan(
            session,
            settings=settings,
            current_user=current_user,
            plan_id=plan_id,
            payload=payload,
        )


@replenishment_router.post(
    "/plans/{plan_id}/approve",
    response_model=ReplenishmentPlanDetailResponse,
    summary="Quản lý phê duyệt kế hoạch bổ sung có kiểm tra phiên bản, độ mới dữ liệu và liên kết quyết định",
)
async def approve_plan_endpoint(
    request: Request,
    plan_id: Annotated[str, FastApiPath(pattern=_PLAN_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_approve)],
    _: Annotated[AuthUserPublic, Depends(_require_inventory_adjust)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ReplenishmentPlanDetailResponse:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=ApproveReplenishmentPlanRequest,
    )
    with session_scope(settings) as session:
        detail, _ = approve_replenishment_plan(
            session,
            settings=settings,
            current_user=current_user,
            plan_id=plan_id,
            payload=payload,
        )
    return detail


@replenishment_router.post(
    "/plans/{plan_id}/reject",
    response_model=ReplenishmentPlanDetailResponse,
    summary="Từ chối kế hoạch bổ sung hàng kèm lý do kiểm toán",
)
async def reject_plan_endpoint(
    request: Request,
    plan_id: Annotated[str, FastApiPath(pattern=_PLAN_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_approve)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ReplenishmentPlanDetailResponse:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=RejectReplenishmentPlanRequest,
    )
    with session_scope(settings) as session:
        return reject_replenishment_plan(
            session,
            settings=settings,
            current_user=current_user,
            plan_id=plan_id,
            payload=payload,
        )


@replenishment_router.post(
    "/plans/{plan_id}/create-drafts",
    response_model=ReplenishmentPlanDetailResponse,
    summary="Khởi tạo đơn mua hàng nháp (DMH-...) và phiếu chuyển kho nháp (CK-...) nguyên tử & idempotent từ kế hoạch đã duyệt",
)
async def create_drafts_endpoint(
    request: Request,
    plan_id: Annotated[str, FastApiPath(pattern=_PLAN_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_approve)],
    _: Annotated[AuthUserPublic, Depends(_require_inventory_adjust)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ReplenishmentPlanDetailResponse:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=CreateReplenishmentDraftsRequest,
    )
    with session_scope(settings) as session:
        detail, _ = create_replenishment_drafts(
            session,
            settings=settings,
            current_user=current_user,
            plan_id=plan_id,
            payload=payload,
        )
    return detail


@replenishment_router.post(
    "/plans/{plan_id}/evaluate-outcome",
    response_model=ReplenishmentPlanDetailResponse,
    summary="Đối chiếu tỷ lệ thực nhận phiếu mua/chuyển kho và đánh giá quan sát trước–sau phi nhân quả",
)
async def evaluate_outcome_endpoint(
    request: Request,
    plan_id: Annotated[str, FastApiPath(pattern=_PLAN_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_propose)],
    _: Annotated[AuthUserPublic, Depends(_require_inventory_view)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ReplenishmentPlanDetailResponse:
    payload = await _read_bounded_json(
        request,
        max_bytes=MAX_PRODUCT_JSON_COMMAND_BYTES,
        model_cls=EvaluateReplenishmentOutcomeRequest,
    )
    with session_scope(settings) as session:
        return evaluate_replenishment_outcome(
            session,
            settings=settings,
            current_user=current_user,
            plan_id=plan_id,
            payload=payload,
        )
