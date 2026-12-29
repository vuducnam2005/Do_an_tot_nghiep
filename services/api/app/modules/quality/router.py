from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path as FastApiPath, Query, Request
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.db.session import get_db_session
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.quality.schemas import (
    CreateContractProposalRequest,
    DataContractVersionItem,
    DatasetProfileResponse,
    FreshnessMonitorSummary,
    GenerateQualitySuggestionsRequest,
    ProfileDatasetId,
    QualityOverviewResponse,
    QualitySuggestionItem,
    ReviewContractProposalRequest,
    ReviewQualitySuggestionRequest,
    UpdateFreshnessPolicyRequest,
)
from app.modules.quality.service import (
    create_contract_proposal,
    generate_quality_suggestions,
    get_quality_overview,
    profile_dataset_columns,
    review_contract_proposal,
    review_quality_suggestion,
    update_freshness_policy,
)
from app.modules.sales.parser import MAX_JSON_COMMAND_BODY_BYTES
from app.modules.sales.router import read_bounded_json_model

_require_quality_view = require_permission("data_quality:view")
_require_quality_manage = require_permission("data_quality:manage")

_CONTRACT_ID_PATTERN = r"^dcon_[0-9a-f]{16,24}$"
_SUGGESTION_ID_PATTERN = r"^qsug_[0-9a-f]{16,24}$"

quality_router = APIRouter(
    prefix="/api/v1/quality",
    tags=["Data Quality, Profiling & Contracts"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


def _optional_db_session(
    settings: Annotated[Settings, Depends(get_settings)],
):
    if not settings.database_url.strip():
        yield None
        return
    yield from get_db_session(settings)


@quality_router.get(
    "/overview",
    response_model=QualityOverviewResponse,
    summary="Tổng quan điểm chất lượng theo công thức, độ mới SLA, hợp đồng cấu trúc, tác động phụ thuộc và gợi ý nháp",
)
def get_quality_overview_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_quality_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session | None, Depends(_optional_db_session)],
) -> QualityOverviewResponse:
    return get_quality_overview(session, settings=settings, current_user=current_user)


@quality_router.get(
    "/profiling",
    response_model=DatasetProfileResponse,
    summary="Phân tích phân phối cột (rỗng, trùng, khoảng giá trị, phân vị và điểm ngoại lai giữ nguyên)",
)
def get_quality_profiling_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(_require_quality_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session | None, Depends(_optional_db_session)],
    dataset_id: Annotated[ProfileDatasetId, Query()] = "daily_revenue",
) -> DatasetProfileResponse:
    return profile_dataset_columns(
        session,
        settings=settings,
        dataset_id=dataset_id,
        current_user=current_user,
    )


@quality_router.put(
    "/freshness-policy",
    response_model=FreshnessMonitorSummary,
    summary="Cập nhật ngưỡng nhắc nhở và quá hạn độ mới dữ liệu (SLA giờ)",
)
async def put_freshness_policy_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_quality_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> FreshnessMonitorSummary:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=UpdateFreshnessPolicyRequest,
    )
    return update_freshness_policy(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )


@quality_router.post(
    "/contracts/proposals",
    response_model=DataContractVersionItem,
    summary="Tạo đề xuất phiên bản mới cho hợp đồng cấu trúc và ngưỡng chất lượng dữ liệu",
)
async def post_contract_proposal_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_quality_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> DataContractVersionItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=CreateContractProposalRequest,
    )
    return create_contract_proposal(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )


@quality_router.post(
    "/contracts/proposals/{contract_id}/review",
    response_model=DataContractVersionItem,
    summary="Phê duyệt hoặc từ chối đề xuất thay đổi hợp đồng cấu trúc dữ liệu",
)
async def post_review_contract_proposal_endpoint(
    request: Request,
    contract_id: Annotated[str, FastApiPath(pattern=_CONTRACT_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_quality_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> DataContractVersionItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=ReviewContractProposalRequest,
    )
    return review_contract_proposal(
        session,
        settings=settings,
        current_user=current_user,
        contract_id=contract_id,
        payload=payload,
    )


@quality_router.post(
    "/suggestions/generate",
    response_model=list[QualitySuggestionItem],
    summary="Sinh bản nháp gợi ý cải thiện chất lượng dữ liệu có dẫn chứng và chờ duyệt",
)
async def post_generate_suggestions_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_quality_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> list[QualitySuggestionItem]:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=GenerateQualitySuggestionsRequest,
    )
    return generate_quality_suggestions(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )


@quality_router.post(
    "/suggestions/{suggestion_id}/review",
    response_model=QualitySuggestionItem,
    summary="Phê duyệt hoặc bỏ qua bản nháp gợi ý chất lượng dữ liệu",
)
async def post_review_suggestion_endpoint(
    request: Request,
    suggestion_id: Annotated[str, FastApiPath(pattern=_SUGGESTION_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_quality_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> QualitySuggestionItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=ReviewQualitySuggestionRequest,
    )
    return review_quality_suggestion(
        session,
        settings=settings,
        current_user=current_user,
        suggestion_id=suggestion_id,
        payload=payload,
    )
