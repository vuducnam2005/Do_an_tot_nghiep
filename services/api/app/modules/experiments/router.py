"""REST API router under /api/v1/experiments for experimentation and causal impact evaluation (CAUSAL-64)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.core.config import Settings, get_settings
from app.db.session import session_scope
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.experiments.schemas import (
    AssignCustomersRequest,
    CausalExperimentDetailResponse,
    CausalOverviewSummaryResponse,
    CausalWorkspaceResponse,
    CreateCausalExperimentRequest,
    CreateCausalProtocolSpec,
    ImportExperimentUnitsRequest,
    PowerCalculationRequest,
    PowerCalculationResponse,
    RunCausalAnalysisRequest,
    StudyDesignType,
    UpdateExperimentStatusRequest,
)
from app.modules.experiments.service import (
    append_protocol_version,
    assign_consenting_customers_to_experiment,
    compute_power_and_sample_size,
    create_causal_experiment,
    get_causal_experiment_detail,
    get_causal_overview_summary,
    get_causal_workspace,
    import_or_build_experiment_units,
    run_causal_impact_analysis,
    update_experiment_status,
)

experiments_router = APIRouter(prefix="/api/v1/experiments", tags=["Causal & Experiments"])


def _set_no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"


@experiments_router.get(
    "/workspace",
    response_model=CausalWorkspaceResponse,
    summary="Không gian quản lý thử nghiệm đối chứng, giao thức ước lượng và kết quả tác động",
)
def read_experiments_workspace(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("experiments:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=40),
    study_design: StudyDesignType | None = Query(default=None),
) -> CausalWorkspaceResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        result = get_causal_workspace(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
            study_design=study_design,
        )
        session.commit()
        return result


@experiments_router.get(
    "/overview-summary",
    response_model=CausalOverviewSummaryResponse,
    summary="Tóm tắt kết quả đo lường có đối chứng và khoảng ước lượng phục vụ khối D20 trên Tổng quan",
)
def read_experiments_overview_summary(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("experiments:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: str | None = Query(default=None, max_length=40),
) -> CausalOverviewSummaryResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        result = get_causal_overview_summary(
            session,
            settings=settings,
            current_user=current_user,
            location_id=location_id,
        )
        session.commit()
        return result


@experiments_router.post(
    "/power-check",
    response_model=PowerCalculationResponse,
    summary="Tính cỡ mẫu tối thiểu và lực thống kê theo mức thay đổi kỳ vọng & kiểm soát đa kiểm định",
)
def post_power_check(
    response: Response,
    payload: PowerCalculationRequest,
    _current_user: Annotated[AuthUserPublic, Depends(require_permission("experiments:view"))],
) -> PowerCalculationResponse:
    _set_no_store(response)
    return compute_power_and_sample_size(payload)


@experiments_router.post(
    "",
    response_model=CausalExperimentDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Khởi tạo nghiên cứu thử nghiệm hoặc đánh giá tác động kèm giao thức phân tích v1",
)
def post_create_experiment(
    response: Response,
    payload: CreateCausalExperimentRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("experiments:manage"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CausalExperimentDetailResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        result = create_causal_experiment(
            session,
            settings=settings,
            current_user=current_user,
            payload=payload,
        )
        session.commit()
        return result


@experiments_router.get(
    "/{experiment_id}",
    response_model=CausalExperimentDetailResponse,
    summary="Chi tiết nghiên cứu, phiên bản giao thức bất biến, kiểm định giả định và đánh giá chính sách",
)
def read_experiment_detail(
    experiment_id: str,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("experiments:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CausalExperimentDetailResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        return get_causal_experiment_detail(
            session,
            settings=settings,
            current_user=current_user,
            experiment_id=experiment_id,
        )


@experiments_router.post(
    "/{experiment_id}/protocols",
    response_model=CausalExperimentDetailResponse,
    summary="Tạo phiên bản giao thức phân tích bất biến kế tiếp kèm lý do điều chỉnh",
)
def post_append_protocol_version(
    experiment_id: str,
    response: Response,
    payload: CreateCausalProtocolSpec,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("experiments:manage"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CausalExperimentDetailResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        result = append_protocol_version(
            session,
            settings=settings,
            current_user=current_user,
            experiment_id=experiment_id,
            payload=payload,
        )
        session.commit()
        return result


@experiments_router.post(
    "/{experiment_id}/status",
    response_model=CausalExperimentDetailResponse,
    summary="Cập nhật trạng thái vòng đời của nghiên cứu thử nghiệm",
)
def post_update_experiment_status(
    experiment_id: str,
    response: Response,
    payload: UpdateExperimentStatusRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("experiments:manage"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CausalExperimentDetailResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        result = update_experiment_status(
            session,
            settings=settings,
            current_user=current_user,
            experiment_id=experiment_id,
            payload=payload,
        )
        session.commit()
        return result


@experiments_router.post(
    "/{experiment_id}/assign-customers",
    response_model=CausalExperimentDetailResponse,
    summary="Phân bổ băm tất định các hồ sơ khách hàng đã đồng thuận vào hai nhóm đối chứng / can thiệp",
)
def post_assign_customers(
    experiment_id: str,
    response: Response,
    payload: AssignCustomersRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("experiments:manage"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CausalExperimentDetailResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        result = assign_consenting_customers_to_experiment(
            session,
            settings=settings,
            current_user=current_user,
            experiment_id=experiment_id,
            payload=payload,
        )
        session.commit()
        return result


@experiments_router.post(
    "/{experiment_id}/units/import",
    response_model=CausalExperimentDetailResponse,
    summary="Nạp dữ liệu đơn vị thử nghiệm hoặc trích xuất bảng đối chiếu cửa hàng / mức giá không rò rỉ",
)
def post_import_units(
    experiment_id: str,
    response: Response,
    payload: ImportExperimentUnitsRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("experiments:manage"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CausalExperimentDetailResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        result = import_or_build_experiment_units(
            session,
            settings=settings,
            current_user=current_user,
            experiment_id=experiment_id,
            payload=payload,
        )
        session.commit()
        return result


@experiments_router.post(
    "/{experiment_id}/analyze",
    response_model=CausalExperimentDetailResponse,
    summary="Thực thi bộ ước lượng tác động, kiểm định giả định, hiệu chỉnh đa kiểm định và đánh giá chính sách",
)
def post_analyze_experiment(
    experiment_id: str,
    response: Response,
    payload: RunCausalAnalysisRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("experiments:manage"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CausalExperimentDetailResponse:
    _set_no_store(response)
    with session_scope(settings) as session:
        result = run_causal_impact_analysis(
            session,
            settings=settings,
            current_user=current_user,
            experiment_id=experiment_id,
            payload=payload,
        )
        session.commit()
        return result
