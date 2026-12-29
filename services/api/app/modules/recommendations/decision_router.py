from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.recommendations.decision_schemas import (
    ApproveDecisionProposalRequest,
    AssignDecisionProposalRequest,
    CreateDecisionProposalRequest,
    CreateProposalVersionRequest,
    DecisionOverviewSummaryResponse,
    DecisionProposalDetailResponse,
    DecisionWorkspaceResponse,
    EvaluateProposalOutcomeRequest,
    ExecuteProposalActionRequest,
    RejectDecisionProposalRequest,
    SubmitDecisionProposalRequest,
)
from app.modules.recommendations.decision_service import (
    approve_decision_proposal,
    assign_decision_proposal,
    create_decision_proposal,
    create_proposal_revision,
    evaluate_decision_proposal_outcome,
    execute_decision_proposal_action,
    get_decision_overview_summary,
    get_decision_proposal_detail,
    get_decision_workspace,
    reject_decision_proposal,
    submit_decision_proposal,
)

_require_decisions_view = require_permission("decisions:view")
_require_decisions_propose = require_permission("decisions:propose")
_require_decisions_approve = require_permission("decisions:approve")

decisions_router = APIRouter(
    prefix="/api/v1/decisions",
    tags=["Decisions Governance"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


@decisions_router.get(
    "/workspace",
    response_model=DecisionWorkspaceResponse,
    summary="Không gian đề xuất quyết định có duyệt, thứ tự ưu tiên và lựa chọn gắn kết",
)
def read_decision_workspace(
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_view)],
    location_id: Annotated[str | None, Query(max_length=40)] = None,
    settings: Settings = Depends(get_settings),
) -> DecisionWorkspaceResponse:
    return get_decision_workspace(settings, current_user, location_id=location_id)


@decisions_router.get(
    "/overview-summary",
    response_model=DecisionOverviewSummaryResponse,
    summary="Tóm tắt đề xuất chờ duyệt, người phụ trách và kết quả theo dõi cho Tổng quan",
)
def read_decision_overview_summary(
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_view)],
    location_id: Annotated[str | None, Query(max_length=40)] = None,
    settings: Settings = Depends(get_settings),
) -> DecisionOverviewSummaryResponse:
    return get_decision_overview_summary(settings, current_user, location_id=location_id)


@decisions_router.post(
    "/proposals",
    response_model=DecisionProposalDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo mới đề xuất quyết định gắn phiên chụp và công thức xếp hạng",
)
def post_create_decision_proposal(
    payload: CreateDecisionProposalRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_propose)],
    settings: Settings = Depends(get_settings),
) -> DecisionProposalDetailResponse:
    return create_decision_proposal(settings, current_user, payload)


@decisions_router.get(
    "/proposals/{proposal_id}",
    response_model=DecisionProposalDetailResponse,
    summary="Xem chi tiết đề xuất, lịch sử phiên bản, nhật ký kiểm toán và kết quả theo dõi",
)
def read_decision_proposal_detail(
    proposal_id: str,
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_view)],
    settings: Settings = Depends(get_settings),
) -> DecisionProposalDetailResponse:
    return get_decision_proposal_detail(settings, current_user, proposal_id)


@decisions_router.post(
    "/proposals/{proposal_id}/versions",
    response_model=DecisionProposalDetailResponse,
    summary="Tạo phiên bản mới bất biến hoặc làm mới căn cứ lên phiên chụp hiện hành",
)
def post_proposal_revision(
    proposal_id: str,
    payload: CreateProposalVersionRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_propose)],
    settings: Settings = Depends(get_settings),
) -> DecisionProposalDetailResponse:
    return create_proposal_revision(settings, current_user, proposal_id, payload)


@decisions_router.post(
    "/proposals/{proposal_id}/submit",
    response_model=DecisionProposalDetailResponse,
    summary="Gửi đề xuất từ Nháp sang Chờ phê duyệt",
)
def post_submit_decision_proposal(
    proposal_id: str,
    payload: SubmitDecisionProposalRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_propose)],
    settings: Settings = Depends(get_settings),
) -> DecisionProposalDetailResponse:
    return submit_decision_proposal(settings, current_user, proposal_id, payload)


@decisions_router.post(
    "/proposals/{proposal_id}/approve",
    response_model=DecisionProposalDetailResponse,
    summary="Phê duyệt đề xuất có kiểm tra stale-snapshot, version concurrency và idempotency",
)
def post_approve_decision_proposal(
    proposal_id: str,
    payload: ApproveDecisionProposalRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_approve)],
    settings: Settings = Depends(get_settings),
) -> DecisionProposalDetailResponse:
    return approve_decision_proposal(settings, current_user, proposal_id, payload)


@decisions_router.post(
    "/proposals/{proposal_id}/reject",
    response_model=DecisionProposalDetailResponse,
    summary="Từ chối đề xuất quyết định kèm lý do kiểm toán",
)
def post_reject_decision_proposal(
    proposal_id: str,
    payload: RejectDecisionProposalRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_approve)],
    settings: Settings = Depends(get_settings),
) -> DecisionProposalDetailResponse:
    return reject_decision_proposal(settings, current_user, proposal_id, payload)


@decisions_router.post(
    "/proposals/{proposal_id}/assign",
    response_model=DecisionProposalDetailResponse,
    summary="Phân công người phụ trách và hạn xử lý cho đề xuất",
)
def post_assign_decision_proposal(
    proposal_id: str,
    payload: AssignDecisionProposalRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_approve)],
    settings: Settings = Depends(get_settings),
) -> DecisionProposalDetailResponse:
    return assign_decision_proposal(settings, current_user, proposal_id, payload)


@decisions_router.post(
    "/proposals/{proposal_id}/execute-action",
    response_model=DecisionProposalDetailResponse,
    summary="Chuyển đề xuất đã duyệt thành tác vụ vận hành thủ công (chặn miền chưa đủ dữ liệu)",
)
def post_execute_proposal_action(
    proposal_id: str,
    payload: ExecuteProposalActionRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_approve)],
    settings: Settings = Depends(get_settings),
) -> DecisionProposalDetailResponse:
    return execute_decision_proposal_action(settings, current_user, proposal_id, payload)


@decisions_router.post(
    "/proposals/{proposal_id}/outcomes/evaluate",
    response_model=DecisionProposalDetailResponse,
    summary="Ghi nhận tuân thủ thực thi, yếu tố nhiễu và đối chiếu kết quả trước–sau (phi nhân quả)",
)
def post_evaluate_proposal_outcome(
    proposal_id: str,
    payload: EvaluateProposalOutcomeRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_propose)],
    settings: Settings = Depends(get_settings),
) -> DecisionProposalDetailResponse:
    return evaluate_decision_proposal_outcome(settings, current_user, proposal_id, payload)
