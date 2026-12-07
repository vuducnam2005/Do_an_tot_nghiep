from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path as FastApiPath, Query, Request
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.db.session import get_db_session
from app.modules.anomalies.schemas import (
    AnomalyDirection,
    AnomalyEvaluationResponse,
    AnomalyEventDetailResponse,
    AnomalyMetricId,
    AnomalyOverviewResponse,
    AnomalyScopeType,
    AnomalySeverity,
    SubmitAnomalyFeedbackRequest,
    TriggerAnomalyScanRequest,
    UpdateAnomalyPolicyRequest,
)
from app.modules.anomalies.service import (
    get_anomalies_overview,
    get_anomaly_evaluation,
    get_anomaly_event_detail,
    submit_anomaly_feedback,
    trigger_manual_anomaly_scan,
    update_anomaly_calibration_policy,
)
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.sales.parser import MAX_JSON_COMMAND_BODY_BYTES
from app.modules.sales.router import read_bounded_json_model

anomalies_router = APIRouter(
    prefix="/api/v1/anomalies",
    tags=["Anomalies"],
    responses={
        401: {"model": ErrorResponse, "description": "Yêu cầu đăng nhập hợp lệ"},
        403: {"model": ErrorResponse, "description": "Không có quyền truy cập"},
        404: {"model": ErrorResponse, "description": "Không tìm thấy sự kiện bất thường"},
        422: {"model": ErrorResponse, "description": "Tham số không hợp lệ"},
        503: {"model": ErrorResponse, "description": "Dữ liệu nguồn chưa sẵn sàng"},
    },
)


@anomalies_router.get(
    "/overview",
    response_model=AnomalyOverviewResponse,
    summary="Tra cứu tổng quan sự kiện bất thường, cổng chất lượng và điểm đánh dấu xu hướng",
)
def read_anomalies_overview(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_permission("anomalies:view"))],
    scope_type: Annotated[AnomalyScopeType | None, Query()] = None,
    category: Annotated[str | None, Query(max_length=120)] = None,
    product_id: Annotated[str | None, Query(max_length=120)] = None,
    location_id: Annotated[str | None, Query(max_length=36)] = None,
    metric_id: Annotated[AnomalyMetricId | None, Query()] = None,
    severity: Annotated[AnomalySeverity | None, Query()] = None,
    direction: Annotated[AnomalyDirection | None, Query()] = None,
    feedback_filter: Annotated[str, Query(max_length=36)] = "ALL",
    start_date: Annotated[date | None, Query()] = None,
    end_date: Annotated[date | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 80,
) -> AnomalyOverviewResponse:
    return get_anomalies_overview(
        session,
        settings=settings,
        current_user=current_user,
        scope_type=scope_type,
        category=category,
        product_id=product_id,
        location_id=location_id,
        metric_id=metric_id,
        severity=severity,
        direction=direction,
        feedback_filter=feedback_filter,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
    )


@anomalies_router.get(
    "/events/{event_id}",
    response_model=AnomalyEventDetailResponse,
    summary="Xem chi tiết sự kiện bất thường, chuỗi đối chiếu kỳ vọng và gợi ý kiểm tra",
)
def read_anomaly_event_detail(
    event_id: Annotated[
        str,
        FastApiPath(pattern=r"^aevt_[0-9a-f]{16,24}$"),
    ],
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_permission("anomalies:view"))],
) -> AnomalyEventDetailResponse:
    return get_anomaly_event_detail(
        session,
        settings=settings,
        current_user=current_user,
        event_public_id=event_id,
    )


@anomalies_router.post(
    "/events/{event_id}/feedback",
    response_model=AnomalyEventDetailResponse,
    summary="Gửi phản hồi xác nhận thực tế hoặc báo động nhầm cho sự kiện bất thường",
)
async def post_anomaly_feedback(
    request: Request,
    event_id: Annotated[
        str,
        FastApiPath(pattern=r"^aevt_[0-9a-f]{16,24}$"),
    ],
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("anomalies:feedback"))
    ],
) -> AnomalyEventDetailResponse:
    payload = await read_bounded_json_model(
        request,
        model_cls=SubmitAnomalyFeedbackRequest,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
    )
    return submit_anomaly_feedback(
        session,
        settings=settings,
        current_user=current_user,
        event_public_id=event_id,
        payload=payload,
    )


@anomalies_router.get(
    "/evaluation",
    response_model=AnomalyEvaluationResponse,
    summary="Xem bảng đối sánh phương pháp dò bất thường, ngưỡng hiệu chuẩn và đánh giá phản hồi",
)
def read_anomaly_evaluation(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_permission("anomalies:view"))],
) -> AnomalyEvaluationResponse:
    return get_anomaly_evaluation(
        session,
        settings=settings,
        current_user=current_user,
    )


@anomalies_router.post(
    "/runs/scan",
    response_model=AnomalyEvaluationResponse,
    summary="Chạy hiệu chuẩn và quét phiên bản bộ dò bất thường mới trên phiên chụp hiện hành",
)
async def post_anomaly_scan(
    request: Request,
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("anomalies:manage"))
    ],
) -> AnomalyEvaluationResponse:
    payload = await read_bounded_json_model(
        request,
        model_cls=TriggerAnomalyScanRequest,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
    )
    return trigger_manual_anomaly_scan(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )


@anomalies_router.put(
    "/policy",
    response_model=AnomalyEvaluationResponse,
    summary="Cập nhật chính sách độ nhạy và trần tỷ lệ báo nhầm của bộ dò bất thường",
)
async def put_anomaly_policy(
    request: Request,
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("anomalies:manage"))
    ],
) -> AnomalyEvaluationResponse:
    payload = await read_bounded_json_model(
        request,
        model_cls=UpdateAnomalyPolicyRequest,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
    )
    return update_anomaly_calibration_policy(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )
