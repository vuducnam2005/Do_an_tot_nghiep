"""FastAPI router for Machine Learning retail forecasting (Phase 04 + FORECAST-33A/33B + MODEL-48)."""

from __future__ import annotations

import json
import re
import secrets
from typing import Annotated, cast

from fastapi import APIRouter, Depends, HTTPException, Path as FastApiPath, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import JobScheduleConflictError, LocationAccessDeniedError
from app.db.session import get_db_session
from app.ml.registry_schemas import (
    ForecastMonitoringResponse,
    HistoricalForecastLedgerResponse,
    MlMonitoringPolicyPublic,
    MlRegistryActionResponse,
    MlRegistryWorkspaceResponse,
    MlRetrainScheduleItem,
    MlRunComparisonResponse,
    PromoteMlSuiteRunRequest,
    RejectMlSuiteRunRequest,
    RollbackMlSuiteRunRequest,
    UpdateMlMonitoringPolicyRequest,
    UpsertMlRetrainScheduleRequest,
)
from app.ml.registry_service import (
    compare_suite_runs,
    get_forecast_monitoring,
    get_historical_forecasts_ledger,
    get_ml_registry_workspace,
    promote_suite_run,
    reject_suite_run,
    rollback_suite_run,
    update_monitoring_policy,
    upsert_retrain_schedule_with_review,
)
from app.ml.repository import ForecastRepository
from app.ml.research_schemas import (
    ForecastResearchOverviewSummaryResponse,
    ForecastResearchWorkspaceResponse,
    RunForecastResearchRequest,
    RunForecastResearchResponse,
)
from app.ml.schemas import (
    BaselineComparison,
    EvaluationDetailResponse,
    ForecastResponse,
    ForecastStatusResponse,
)
from app.ml.scoped import ScopedForecastRepository
from app.ml.scoped_choices import list_forecast_choices
from app.ml.scoped_schemas import (
    ForecastHorizon,
    ForecastScopeType,
    ForecastTargetMetric,
    ScopedEvaluationResponse,
    ScopedForecastCapabilitiesResponse,
    ScopedForecastChoicesResponse,
    ScopedForecastResponse,
    TriggerScopedForecastTrainRequest,
    TriggerScopedForecastTrainResponse,
)
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.jobs.models import PlatformJob
from app.modules.organization.access import (
    UserLocationScope,
    resolve_user_location_scope,
    resolve_user_location_scope_from_session,
)
from app.modules.sales.profiles import resolve_sales_source_profile


def resolve_forecast_user_scope(
    current_user: Annotated[AuthUserPublic, Depends(require_permission("forecasting:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> UserLocationScope:
    profile = resolve_sales_source_profile(settings, None)
    return resolve_user_location_scope(
        settings,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )


def ensure_forecast_all_locations_scope(
    scope: Annotated[UserLocationScope, Depends(resolve_forecast_user_scope)],
) -> UserLocationScope:
    """Block legacy company-wide forecast endpoints from leaking to branch-restricted accounts."""
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError(
            "Dự báo tổng toàn hệ thống yêu cầu quyền truy cập tất cả chi nhánh."
        )
    return scope


def _assert_scoped_forecast_query_permitted(
    scope: UserLocationScope,
    *,
    scope_type: ForecastScopeType,
    location_id: str | None,
) -> None:
    """Enforce ORG-45 location isolation on scoped forecast & evaluation queries."""
    if not scope.enforced or scope.has_all_access:
        return
    if not scope.allowed_location_public_ids:
        raise LocationAccessDeniedError(
            "Tài khoản chưa được gán đơn vị hoạt động nào để truy cập dữ liệu dự báo."
        )
    if scope_type != "location":
        raise LocationAccessDeniedError(
            "Tài khoản giới hạn theo chi nhánh chỉ được xem dự báo của các đơn vị được phân quyền."
        )
    lid_clean = (location_id or "").strip()
    if not lid_clean or lid_clean not in scope.allowed_location_public_ids:
        raise LocationAccessDeniedError(
            "Đơn vị yêu cầu nằm ngoài phạm vi chi nhánh được phân quyền."
        )


forecast_router = APIRouter(
    prefix="/api/v1/forecast",
    tags=["AI Forecasting"],
    dependencies=[Depends(require_permission("forecasting:view"))],
)


def get_forecast_repository(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ForecastRepository:
    return ForecastRepository(settings=settings)


def get_scoped_forecast_repository(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ScopedForecastRepository:
    return ScopedForecastRepository(settings=settings)


@forecast_router.get(
    "/status",
    response_model=ForecastStatusResponse,
    dependencies=[Depends(ensure_forecast_all_locations_scope)],
    summary="Kiểm tra trạng thái mô hình dự báo AI và mức độ sẵn sàng dữ liệu",
)
def get_forecast_status(
    repo: Annotated[ForecastRepository, Depends(get_forecast_repository)],
) -> ForecastStatusResponse:
    """Return status of active forecasting model, evaluation metrics, and data readiness."""
    return repo.get_status()


@forecast_router.get(
    "/latest",
    response_model=ForecastResponse,
    dependencies=[Depends(ensure_forecast_all_locations_scope)],
    summary="Lấy kết quả dự báo 7 ngày mới nhất kèm khoảng tin cậy",
)
def get_latest_forecast(
    repo: Annotated[ForecastRepository, Depends(get_forecast_repository)],
) -> ForecastResponse:
    """Return 7-step forecast predictions, prediction intervals, and historical context."""
    return repo.get_latest_forecast()


@forecast_router.get(
    "/models",
    response_model=list[BaselineComparison],
    dependencies=[Depends(ensure_forecast_all_locations_scope)],
    summary="Bảng so sánh hiệu năng các mô hình ML và Baselines (MAE, RMSE, WAPE)",
)
def get_models_comparison(
    repo: Annotated[ForecastRepository, Depends(get_forecast_repository)],
) -> list[BaselineComparison]:
    """Return benchmark comparison table between Naive, Seasonal Naive, Moving Average, and ML models."""
    return repo.get_models_comparison()


@forecast_router.get(
    "/evaluation",
    response_model=EvaluationDetailResponse,
    dependencies=[Depends(ensure_forecast_all_locations_scope)],
    summary="Chi tiết đánh giá mô hình, sai số theo từng bước horizon và phân tích giới hạn",
)
def get_evaluation_detail(
    repo: Annotated[ForecastRepository, Depends(get_forecast_repository)],
) -> EvaluationDetailResponse:
    """Return detailed step-by-step evaluation metrics, backtesting window, and model limitations."""
    return repo.get_evaluation_detail()


@forecast_router.get(
    "/capabilities",
    response_model=ScopedForecastCapabilitiesResponse,
    summary="Năng lực dự báo mở rộng theo phạm vi, chỉ tiêu, kỳ hạn (7/14/30 ngày) và mức sẵn sàng từng chuỗi",
)
def get_scoped_forecast_capabilities(
    scoped_repo: Annotated[ScopedForecastRepository, Depends(get_scoped_forecast_repository)],
    scope: Annotated[UserLocationScope, Depends(resolve_forecast_user_scope)],
) -> ScopedForecastCapabilitiesResponse:
    """Return active snapshot readiness across permitted scopes for H=7, H=14, and H=30."""
    if scope.enforced and not scope.has_all_access and not scope.allowed_location_public_ids:
        raise LocationAccessDeniedError(
            "Tài khoản chưa được gán đơn vị hoạt động nào để truy cập năng lực dự báo."
        )
    return scoped_repo.get_capabilities(location_scope=scope)


def _validate_supported_horizon(horizon: int) -> ForecastHorizon:
    if horizon not in (7, 14, 30):
        raise HTTPException(
            status_code=422,
            detail="Kỳ hạn dự báo hiện hỗ trợ 7 ngày, 14 ngày hoặc 30 ngày.",
        )
    return cast(ForecastHorizon, horizon)


@forecast_router.get(
    "/scoped/latest",
    response_model=ScopedForecastResponse,
    summary="Lấy kết quả dự báo theo phạm vi (toàn hệ thống/danh mục/mặt hàng/chi nhánh), chỉ tiêu và kỳ hạn (7/14/30 ngày)",
)
def get_scoped_latest_forecast(
    scoped_repo: Annotated[ScopedForecastRepository, Depends(get_scoped_forecast_repository)],
    scope: Annotated[UserLocationScope, Depends(resolve_forecast_user_scope)],
    scope_type: Annotated[
        ForecastScopeType,
        Query(description="overall | category | product | location"),
    ] = "overall",
    category: Annotated[str | None, Query(max_length=120)] = None,
    product_id: Annotated[str | None, Query(max_length=120)] = None,
    location_id: Annotated[str | None, Query(max_length=64)] = None,
    target_metric: Annotated[
        ForecastTargetMetric,
        Query(description="revenue | quantity | order_count"),
    ] = "revenue",
    horizon: Annotated[int, Query(description="7 | 14 | 30")] = 7,
) -> ScopedForecastResponse:
    """Return verified scoped forecast predictions, intervals, demand regime, and historical context."""
    validated_horizon = _validate_supported_horizon(horizon)
    _assert_scoped_forecast_query_permitted(
        scope,
        scope_type=scope_type,
        location_id=location_id,
    )
    return scoped_repo.get_scoped_latest(
        scope_type=scope_type,
        category=category,
        product_id=product_id,
        location_id=location_id,
        target_metric=target_metric,
        horizon=validated_horizon,
    )


@forecast_router.get(
    "/scoped/choices",
    response_model=ScopedForecastChoicesResponse,
    summary="So sánh dự báo giữa các cơ sở và liệt kê nhóm hàng, mặt hàng đã có dự báo",
)
def get_forecast_choices(
    scoped_repo: Annotated[ScopedForecastRepository, Depends(get_scoped_forecast_repository)],
    scope: Annotated[UserLocationScope, Depends(resolve_forecast_user_scope)],
    target_metric: Annotated[
        ForecastTargetMetric,
        Query(description="revenue | quantity | order_count"),
    ] = "revenue",
    horizon: Annotated[int, Query(description="7 | 14 | 30")] = 7,
) -> ScopedForecastChoicesResponse:
    """The stores this account may see with their forecast, plus every category and product that has one."""
    if scope.enforced and not scope.has_all_access and not scope.allowed_location_public_ids:
        raise LocationAccessDeniedError(
            "Tài khoản chưa được gán đơn vị hoạt động nào để truy cập dữ liệu dự báo."
        )
    return list_forecast_choices(
        scoped_repo,
        scope,
        target_metric=target_metric,
        horizon=_validate_supported_horizon(horizon),
    )


@forecast_router.get(
    "/scoped/evaluation",
    response_model=ScopedEvaluationResponse,
    summary="Chi tiết kiểm chứng lùi nhiều cửa sổ (mở rộng & trượt), đối chứng baseline, tính sẵn có biến ngoại sinh và độ phủ",
)
def get_scoped_forecast_evaluation(
    scoped_repo: Annotated[ScopedForecastRepository, Depends(get_scoped_forecast_repository)],
    scope: Annotated[UserLocationScope, Depends(resolve_forecast_user_scope)],
    scope_type: Annotated[
        ForecastScopeType,
        Query(description="overall | category | product | location"),
    ] = "overall",
    category: Annotated[str | None, Query(max_length=120)] = None,
    product_id: Annotated[str | None, Query(max_length=120)] = None,
    location_id: Annotated[str | None, Query(max_length=64)] = None,
    target_metric: Annotated[
        ForecastTargetMetric,
        Query(description="revenue | quantity | order_count"),
    ] = "revenue",
    horizon: Annotated[int, Query(description="7 | 14 | 30")] = 7,
) -> ScopedEvaluationResponse:
    """Return multi-window expanding & rolling backtest folds, holdout comparison, and interval coverage."""
    validated_horizon = _validate_supported_horizon(horizon)
    _assert_scoped_forecast_query_permitted(
        scope,
        scope_type=scope_type,
        location_id=location_id,
    )
    return scoped_repo.get_scoped_evaluation(
        scope_type=scope_type,
        category=category,
        product_id=product_id,
        location_id=location_id,
        target_metric=target_metric,
        horizon=validated_horizon,
    )


@forecast_router.post(
    "/scoped/train",
    response_model=TriggerScopedForecastTrainResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Đưa yêu cầu huấn luyện & kiểm chứng lùi nhiều cửa sổ vào hàng đợi nền",
)
def trigger_scoped_forecast_training(
    request: Request,
    payload: TriggerScopedForecastTrainRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("jobs:manage"))],
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TriggerScopedForecastTrainResponse:
    """Enqueue a durable background ML_FORECAST_RETRAIN (mode=scoped) job without blocking HTTP."""
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )

    clean_scopes = [
        s
        for s in ("overall", "category", "product", "location")
        if s in payload.scopes
    ] or ["overall", "category", "product", "location"]
    clean_horizons = sorted({int(h) for h in payload.horizons if h in (7, 14, 30)})
    clean_targets = [
        t for t in ("revenue", "quantity", "order_count") if t in payload.targets
    ]
    clean_cats = (
        [c.strip() for c in payload.categories if c and c.strip()]
        if payload.categories is not None
        else None
    )
    clean_prods = (
        [p.strip() for p in payload.product_ids if p and p.strip()]
        if payload.product_ids is not None
        else None
    )
    clean_locs = (
        [lid.strip() for lid in payload.location_ids if lid and lid.strip()]
        if payload.location_ids is not None
        else None
    )

    if scope.enforced and not scope.has_all_access:
        allowed_set = set(scope.allowed_location_public_ids)
        if (
            not allowed_set
            or set(clean_scopes) != {"location"}
            or not clean_locs
            or not set(clean_locs).issubset(allowed_set)
        ):
            raise LocationAccessDeniedError(
                "Tài khoản giới hạn theo chi nhánh chỉ được yêu cầu cập nhật dự báo cho đúng đơn vị được phân quyền."
            )

    existing_running = session.scalar(
        select(PlatformJob).where(
            PlatformJob.source_namespace == profile.source_namespace,
            PlatformJob.job_type == "ML_FORECAST_RETRAIN",
            PlatformJob.status.in_(["QUEUED", "RUNNING"]),
        )
    )
    if existing_running is not None:
        raise JobScheduleConflictError(
            "Đang có tiến trình cập nhật dự báo trong hàng đợi hoặc đang xử lý; vui lòng đợi hoàn tất.",
            error_code="FORECAST_RETRAIN_IN_PROGRESS",
        )

    job = PlatformJob(
        public_id=f"pjob_{secrets.token_hex(10)}",
        source_namespace=profile.source_namespace,
        schedule_id=None,
        job_type="ML_FORECAST_RETRAIN",
        trigger_type="MANUAL",
        target_ref="scoped_candidate" if payload.stage_as_candidate else "scoped_suite",
        location_id=None,
        params_json=json.dumps(
            {
                "mode": "scoped",
                "scopes": clean_scopes,
                "horizons": clean_horizons or [7, 14, 30],
                "targets": clean_targets or ["revenue", "quantity", "order_count"],
                "categories": clean_cats,
                "product_ids": clean_prods,
                "location_ids": clean_locs,
                "products_limit": payload.products_limit,
                "stage_as_candidate": payload.stage_as_candidate,
                "require_review": payload.stage_as_candidate,
            },
            ensure_ascii=False,
        ),
        status="QUEUED",
        checkpoint="QUEUED",
        attempt_count=0,
        max_attempts=2,
        requested_by_user_id=current_user.id,
    )
    session.add(job)
    session.commit()
    session.refresh(job)

    worker = getattr(request.app.state, "platform_worker", None) or getattr(
        request.app.state, "platform_job_worker", None
    )
    if worker is not None:
        worker.wake()

    return TriggerScopedForecastTrainResponse(
        job_id=job.public_id,
        status=job.status,
        staged_as_candidate=payload.stage_as_candidate,
        message_vi=(
            "Đã đưa yêu cầu huấn luyện phiên ứng viên (chờ xét duyệt thủ công, không tự kích hoạt) vào hàng đợi nền."
            if payload.stage_as_candidate
            else "Đã đưa tiến trình huấn luyện và kiểm chứng lùi dự báo mở rộng vào hàng đợi nền."
        ),
    )


_SUITE_RUN_ID_RE = re.compile(r"^[A-Za-z0-9._-]{4,96}$")


def _validate_suite_run_id_param(raw: str) -> str:
    cleaned = raw.strip()
    if not _SUITE_RUN_ID_RE.fullmatch(cleaned):
        raise HTTPException(status_code=422, detail="Mã định danh phiên dự báo không hợp lệ.")
    return cleaned


def _ensure_all_locations_manage_scope(
    session: Session,
    current_user: AuthUserPublic,
    settings: Settings,
) -> None:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError(
            "Thao tác quản trị phiên bản dự báo toàn hệ thống yêu cầu quyền truy cập tất cả chi nhánh."
        )


@forecast_router.get(
    "/registry",
    response_model=MlRegistryWorkspaceResponse,
    dependencies=[Depends(ensure_forecast_all_locations_scope)],
    summary="Sổ đăng ký phiên bản dự báo, phê duyệt ứng viên, lịch sử kiểm toán và lịch huấn luyện lại",
)
def get_forecast_registry(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MlRegistryWorkspaceResponse:
    return get_ml_registry_workspace(session, settings)


@forecast_router.get(
    "/registry/compare",
    response_model=MlRunComparisonResponse,
    dependencies=[Depends(ensure_forecast_all_locations_scope)],
    summary="Đối chiếu công bằng phiên ứng viên với bản chính thức theo sai số kiểm chứng lùi đa cửa sổ",
)
def get_forecast_registry_comparison(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    candidate_run_id: Annotated[str, Query(min_length=4, max_length=96)],
    base_run_id: Annotated[str | None, Query(max_length=96)] = None,
    scope_type: Annotated[ForecastScopeType, Query()] = "overall",
    category: Annotated[str | None, Query(max_length=120)] = None,
    product_id: Annotated[str | None, Query(max_length=120)] = None,
    location_id: Annotated[str | None, Query(max_length=64)] = None,
    target_metric: Annotated[ForecastTargetMetric, Query()] = "revenue",
    horizon: Annotated[int, Query()] = 7,
) -> MlRunComparisonResponse:
    validated_horizon = _validate_supported_horizon(horizon)
    clean_cand = _validate_suite_run_id_param(candidate_run_id)
    clean_base = _validate_suite_run_id_param(base_run_id) if base_run_id else None
    return compare_suite_runs(
        session,
        settings,
        candidate_run_id=clean_cand,
        base_run_id=clean_base,
        scope_type=scope_type,
        category=category,
        product_id=product_id,
        location_id=location_id,
        target_metric=target_metric,
        horizon=validated_horizon,
    )


@forecast_router.post(
    "/registry/runs/{suite_run_id}/promote",
    response_model=MlRegistryActionResponse,
    summary="Phê duyệt và kích hoạt nguyên tử một phiên dự báo đã kiểm chứng lên làm bản chính thức",
)
def promote_forecast_suite_run(
    suite_run_id: Annotated[str, FastApiPath(min_length=4, max_length=96)],
    payload: PromoteMlSuiteRunRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("forecasting:manage"))],
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MlRegistryActionResponse:
    _ensure_all_locations_manage_scope(session, current_user, settings)
    clean_id = _validate_suite_run_id_param(suite_run_id)
    return promote_suite_run(
        session,
        settings,
        current_user=current_user,
        suite_run_id=clean_id,
        payload=payload,
    )


@forecast_router.post(
    "/registry/runs/{suite_run_id}/reject",
    response_model=MlRegistryActionResponse,
    summary="Từ chối xét duyệt một phiên dự báo ứng viên và giữ nguyên hồ sơ kiểm toán lịch sử",
)
def reject_forecast_suite_run(
    suite_run_id: Annotated[str, FastApiPath(min_length=4, max_length=96)],
    payload: RejectMlSuiteRunRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("forecasting:manage"))],
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MlRegistryActionResponse:
    _ensure_all_locations_manage_scope(session, current_user, settings)
    clean_id = _validate_suite_run_id_param(suite_run_id)
    return reject_suite_run(
        session,
        settings,
        current_user=current_user,
        suite_run_id=clean_id,
        payload=payload,
    )


@forecast_router.post(
    "/registry/rollback",
    response_model=MlRegistryActionResponse,
    summary="Khôi phục nguyên tử về phiên dự báo trước đó sau khi kiểm tra khớp nguồn và mã băm SHA-256",
)
def rollback_forecast_suite_run(
    payload: RollbackMlSuiteRunRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("forecasting:manage"))],
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MlRegistryActionResponse:
    _ensure_all_locations_manage_scope(session, current_user, settings)
    return rollback_suite_run(
        session,
        settings,
        current_user=current_user,
        payload=payload,
    )


@forecast_router.post(
    "/registry/retrain-schedules",
    response_model=MlRetrainScheduleItem,
    status_code=status.HTTP_201_CREATED,
    summary="Thiết lập lịch huấn luyện lại định kỳ ở chế độ ứng viên bắt buộc xét duyệt thủ công",
)
def create_or_update_forecast_retrain_schedule(
    payload: UpsertMlRetrainScheduleRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("forecasting:manage"))],
    _jobs_perm: Annotated[AuthUserPublic, Depends(require_permission("jobs:manage"))],
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MlRetrainScheduleItem:
    _ensure_all_locations_manage_scope(session, current_user, settings)
    return upsert_retrain_schedule_with_review(
        session,
        settings,
        current_user=current_user,
        payload=payload,
    )


@forecast_router.get(
    "/historical",
    response_model=HistoricalForecastLedgerResponse,
    summary="Lịch sử các kỳ dự báo đã phát hành neo cứng ngày chốt và đối chiếu thực tế (cutoff_date < target_date)",
)
def get_forecast_historical_ledger(
    scope: Annotated[UserLocationScope, Depends(resolve_forecast_user_scope)],
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    scope_type: Annotated[ForecastScopeType, Query()] = "overall",
    category: Annotated[str | None, Query(max_length=120)] = None,
    product_id: Annotated[str | None, Query(max_length=120)] = None,
    location_id: Annotated[str | None, Query(max_length=64)] = None,
    target_metric: Annotated[ForecastTargetMetric, Query()] = "revenue",
    horizon: Annotated[int, Query()] = 7,
) -> HistoricalForecastLedgerResponse:
    validated_horizon = _validate_supported_horizon(horizon)
    _assert_scoped_forecast_query_permitted(
        scope, scope_type=scope_type, location_id=location_id
    )
    return get_historical_forecasts_ledger(
        session,
        settings,
        scope_type=scope_type,
        category=category,
        product_id=product_id,
        location_id=location_id,
        target_metric=target_metric,
        horizon=validated_horizon,
    )


@forecast_router.get(
    "/monitoring",
    response_model=ForecastMonitoringResponse,
    summary="Giám sát sai số thực tế sau ngày chốt, độ chệch, độ mới dữ liệu và độ nhạy chất lượng dữ liệu (F10-09)",
)
def get_forecast_monitoring_report(
    scope: Annotated[UserLocationScope, Depends(resolve_forecast_user_scope)],
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    scope_type: Annotated[ForecastScopeType, Query()] = "overall",
    category: Annotated[str | None, Query(max_length=120)] = None,
    product_id: Annotated[str | None, Query(max_length=120)] = None,
    location_id: Annotated[str | None, Query(max_length=64)] = None,
    target_metric: Annotated[ForecastTargetMetric, Query()] = "revenue",
    horizon: Annotated[int, Query()] = 7,
    include_dq_sensitivity: Annotated[bool, Query()] = True,
) -> ForecastMonitoringResponse:
    validated_horizon = _validate_supported_horizon(horizon)
    _assert_scoped_forecast_query_permitted(
        scope, scope_type=scope_type, location_id=location_id
    )
    return get_forecast_monitoring(
        session,
        settings,
        scope_type=scope_type,
        category=category,
        product_id=product_id,
        location_id=location_id,
        target_metric=target_metric,
        horizon=validated_horizon,
        include_dq_sensitivity=include_dq_sensitivity,
    )


@forecast_router.put(
    "/monitoring/policy",
    response_model=MlMonitoringPolicyPublic,
    summary="Cập nhật ngưỡng cảnh báo giám sát sai số, độ chệch và số ngày mẫu tối thiểu",
)
def put_forecast_monitoring_policy(
    payload: UpdateMlMonitoringPolicyRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("forecasting:manage"))],
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MlMonitoringPolicyPublic:
    _ensure_all_locations_manage_scope(session, current_user, settings)
    return update_monitoring_policy(
        session,
        settings,
        current_user=current_user,
        payload=payload,
    )


@forecast_router.get(
    "/research/overview-summary",
    response_model=ForecastResearchOverviewSummaryResponse,
    summary="Tóm tắt năng lực dự báo đa cấp, khoảng phân vị không cắt chéo và yếu tố đóng góp phi nhân quả cho Tổng quan (D05/D06/D12)",
)
def get_forecast_research_overview_summary(
    scope: Annotated[UserLocationScope, Depends(resolve_forecast_user_scope)],
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    scope_type: Annotated[ForecastScopeType, Query()] = "overall",
    category: Annotated[str | None, Query(max_length=120)] = None,
    product_id: Annotated[str | None, Query(max_length=120)] = None,
    location_id: Annotated[str | None, Query(max_length=64)] = None,
    target_metric: Annotated[ForecastTargetMetric, Query()] = "revenue",
    horizon: Annotated[int, Query()] = 7,
) -> ForecastResearchOverviewSummaryResponse:
    validated_horizon = _validate_supported_horizon(horizon)
    _assert_scoped_forecast_query_permitted(
        scope, scope_type=scope_type, location_id=location_id
    )
    from app.ml.research_service import build_forecast_research_overview_summary

    return build_forecast_research_overview_summary(
        session,
        settings,
        location_scope=scope,
        scope_type=scope_type,
        category=category,
        product_id=product_id,
        location_id=location_id,
        target_metric=target_metric,
        horizon=validated_horizon,
    )


@forecast_router.get(
    "/research/workspace",
    response_model=ForecastResearchWorkspaceResponse,
    summary="Không gian đối chiếu đa cấp khớp tổng, 4 thực nghiệm chuyên biệt, đóng góp yếu tố phi nhân quả và độ lệch phân khúc (FORECAST-65)",
)
def get_forecast_research_workspace(
    scope: Annotated[UserLocationScope, Depends(resolve_forecast_user_scope)],
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    scope_type: Annotated[ForecastScopeType, Query()] = "overall",
    category: Annotated[str | None, Query(max_length=120)] = None,
    product_id: Annotated[str | None, Query(max_length=120)] = None,
    location_id: Annotated[str | None, Query(max_length=64)] = None,
    target_metric: Annotated[ForecastTargetMetric, Query()] = "revenue",
    horizon: Annotated[int, Query()] = 7,
) -> ForecastResearchWorkspaceResponse:
    validated_horizon = _validate_supported_horizon(horizon)
    _assert_scoped_forecast_query_permitted(
        scope, scope_type=scope_type, location_id=location_id
    )
    from app.ml.research_service import build_forecast_research_workspace

    return build_forecast_research_workspace(
        session,
        settings,
        location_scope=scope,
        scope_type=scope_type,
        category=category,
        product_id=product_id,
        location_id=location_id,
        target_metric=target_metric,
        horizon=validated_horizon,
    )


@forecast_router.post(
    "/research/run",
    response_model=RunForecastResearchResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Thực thi và lưu hồ sơ kiểm chứng đối chiếu đa cấp, phân vị xác suất, cầu ngắt quãng, tổ hợp và đóng góp yếu tố phi nhân quả",
)
def post_forecast_research_run(
    payload: RunForecastResearchRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("forecasting:manage"))],
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> RunForecastResearchResponse:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    validated_horizon = _validate_supported_horizon(payload.horizon)
    _assert_scoped_forecast_query_permitted(
        scope, scope_type=payload.scope_type, location_id=payload.location_id
    )
    normalized_payload = payload.model_copy(update={"horizon": validated_horizon})
    from app.ml.research_service import persist_forecast_research_run

    return persist_forecast_research_run(
        session,
        settings,
        current_user=current_user,
        location_scope=scope,
        payload=normalized_payload,
    )
