"""FastAPI router for deterministic Business Health overview and on-demand AI diagnosis (V5-P5)."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response

from app.ai.providers.base import AiProvider
from app.ai.rate_limiter import LocalAiRateLimiter, get_ai_rate_limiter
from app.ai.router import get_ai_provider
from app.core.config import Settings, get_settings
from app.core.errors import AnalyticsValidationError
from app.db.session import session_scope
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.health.schemas import (
    BusinessHealthAiDiagnosisRequest,
    BusinessHealthAiDiagnosisResponse,
    BusinessHealthOverviewResponse,
)
from app.modules.health.service import (
    generate_business_health_ai_diagnosis,
    get_business_health_overview,
)

health_router = APIRouter(
    prefix="/api/v1/health-analytics",
    tags=["Business Health Analytics"],
)


@health_router.get(
    "/overview",
    response_model=BusinessHealthOverviewResponse,
    summary="Điểm sức khỏe doanh nghiệp & chi nhánh 6 trụ cột (tất định, 0 lượt gọi AI)",
)
def read_business_health_overview(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("analytics:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    window_days: Annotated[int, Query(ge=7, le=90)] = 30,
    start_date: Annotated[date | None, Query()] = None,
    end_date: Annotated[date | None, Query()] = None,
    location_id: Annotated[str | None, Query(max_length=40)] = None,
) -> BusinessHealthOverviewResponse:
    if window_days not in (7, 30, 90):
        raise AnalyticsValidationError("Cửa sổ phân tích chỉ hỗ trợ 7, 30 hoặc 90 ngày.")
    typed_window: Literal[7, 30, 90] = window_days  # type: ignore[assignment]
    response.headers["Cache-Control"] = "no-store"
    if settings.database_url.strip():
        with session_scope(settings) as session:
            result = get_business_health_overview(
                session,
                settings=settings,
                current_user=current_user,
                window_days=typed_window,
                start_date=start_date,
                end_date=end_date,
                location_id=location_id,
            )
            session.commit()
            return result
    return get_business_health_overview(
        None,
        settings=settings,
        current_user=current_user,
        window_days=typed_window,
        start_date=start_date,
        end_date=end_date,
        location_id=location_id,
    )


@health_router.post(
    "/ai-diagnosis",
    response_model=BusinessHealthAiDiagnosisResponse,
    summary="Chẩn đoán sức khỏe doanh nghiệp bằng AI theo yêu cầu (có đối chiếu dẫn chứng)",
)
def run_business_health_ai_diagnosis(
    payload: BusinessHealthAiDiagnosisRequest,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("analytics:view"))],
    _assistant_user: Annotated[AuthUserPublic, Depends(require_permission("assistant:use"))],
    settings: Annotated[Settings, Depends(get_settings)],
    provider: Annotated[AiProvider, Depends(get_ai_provider)],
    rate_limiter: Annotated[LocalAiRateLimiter, Depends(get_ai_rate_limiter)],
) -> BusinessHealthAiDiagnosisResponse:
    response.headers["Cache-Control"] = "no-store"
    return generate_business_health_ai_diagnosis(
        settings=settings,
        current_user=current_user,
        payload=payload,
        provider=provider,
        rate_limiter=rate_limiter,
    )
