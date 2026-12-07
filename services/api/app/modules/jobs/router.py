from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path as FastApiPath, Request, Response, status

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.db.session import get_db_session
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.jobs.schemas import (
    CreateScheduleRequest,
    EnqueueJobRequest,
    IngestionPolicyPublic,
    JobScheduleItem,
    JobsOverviewResponse,
    PlatformJobItem,
    ReopenWatermarkRequest,
    UnifiedTaskItem,
    UpdateIngestionPolicyRequest,
    UpdateScheduleRequest,
)
from app.modules.jobs.service import (
    cancel_unified_job,
    create_schedule,
    enqueue_platform_job,
    get_job_artifact,
    get_job_artifact_csv,
    list_jobs_overview,
    reopen_ingestion_watermark,
    retry_unified_job,
    trigger_schedule_now,
    update_ingestion_policy,
    update_schedule,
)
from app.modules.sales.parser import MAX_JSON_COMMAND_BODY_BYTES
from app.modules.sales.router import read_bounded_json_model

_require_jobs_view = require_permission("jobs:view")
_require_jobs_manage = require_permission("jobs:manage")

_SCHEDULE_ID_PATTERN = r"^jsch_[0-9a-f]{16,24}$"
_UNIFIED_JOB_ID_PATTERN = r"^(pjob|job)_[0-9a-f]{16,24}$"

jobs_router = APIRouter(
    prefix="/api/v1/jobs",
    tags=["Schedules & Job Center"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


def _wake_platform_worker(request: Request) -> None:
    worker = getattr(request.app.state, "platform_worker", None)
    if worker is not None:
        worker.wake()


def _wake_sales_worker(request: Request) -> None:
    worker = getattr(request.app.state, "sales_worker", None)
    if worker is not None:
        worker.wake()


@jobs_router.get(
    "",
    response_model=JobsOverviewResponse,
    summary="Danh sách lịch xử lý, hàng đợi tác vụ, độ tươi dữ liệu và chính sách mốc ngày",
)
def get_jobs_overview(
    current_user: Annotated[AuthUserPublic, Depends(_require_jobs_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session=Depends(get_db_session),
) -> JobsOverviewResponse:
    return list_jobs_overview(session, settings=settings, current_user=current_user)


@jobs_router.post(
    "/schedules",
    response_model=JobScheduleItem,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo lịch xử lý định kỳ cho năng lực hệ thống đã triển khai",
)
async def post_schedule(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_jobs_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session=Depends(get_db_session),
) -> JobScheduleItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=CreateScheduleRequest,
    )
    return create_schedule(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )


@jobs_router.patch(
    "/schedules/{schedule_id}",
    response_model=JobScheduleItem,
    summary="Cập nhật chu kỳ, bật/tắt hoặc cấu hình thử lại lịch xử lý",
)
async def patch_schedule(
    request: Request,
    schedule_id: Annotated[str, FastApiPath(pattern=_SCHEDULE_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_jobs_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session=Depends(get_db_session),
) -> JobScheduleItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=UpdateScheduleRequest,
    )
    return update_schedule(
        session,
        settings=settings,
        current_user=current_user,
        schedule_public_id=schedule_id,
        payload=payload,
    )


@jobs_router.post(
    "/schedules/{schedule_id}/trigger",
    response_model=PlatformJobItem,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Xếp hàng chạy ngay một lịch xử lý qua worker nền",
)
def post_trigger_schedule(
    request: Request,
    schedule_id: Annotated[str, FastApiPath(pattern=_SCHEDULE_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_jobs_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session=Depends(get_db_session),
) -> PlatformJobItem:
    return trigger_schedule_now(
        session,
        settings=settings,
        current_user=current_user,
        schedule_public_id=schedule_id,
        wake_worker=lambda: _wake_platform_worker(request),
    )


@jobs_router.post(
    "",
    response_model=PlatformJobItem,
    status_code=status.HTTP_201_CREATED,
    summary="Đưa một tác vụ nền mới vào hàng đợi (không chạy nặng trực tiếp trong HTTP)",
)
async def post_enqueue_job(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_jobs_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session=Depends(get_db_session),
) -> PlatformJobItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=EnqueueJobRequest,
    )
    return enqueue_platform_job(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
        wake_worker=lambda: _wake_platform_worker(request),
    )


@jobs_router.post(
    "/{job_id}/retry",
    response_model=UnifiedTaskItem,
    summary="Thử lại tác vụ thất bại hoặc đã hủy mà vẫn giữ checkpoint an toàn",
)
def post_retry_job(
    request: Request,
    job_id: Annotated[str, FastApiPath(pattern=_UNIFIED_JOB_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_jobs_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session=Depends(get_db_session),
) -> UnifiedTaskItem:
    return retry_unified_job(
        session,
        settings=settings,
        current_user=current_user,
        job_public_id=job_id,
        wake_platform_worker=lambda: _wake_platform_worker(request),
        wake_sales_worker=lambda: _wake_sales_worker(request),
    )


@jobs_router.post(
    "/{job_id}/cancel",
    response_model=UnifiedTaskItem,
    summary="Hủy tác vụ đang chờ trong hàng đợi hoặc yêu cầu dừng an toàn tác vụ đang chạy",
)
def post_cancel_job(
    job_id: Annotated[str, FastApiPath(pattern=_UNIFIED_JOB_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_jobs_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session=Depends(get_db_session),
) -> UnifiedTaskItem:
    return cancel_unified_job(
        session,
        settings=settings,
        current_user=current_user,
        job_public_id=job_id,
    )


@jobs_router.get(
    "/{job_id}/artifact",
    summary="Tải tệp báo cáo (.xlsx hoặc .csv) đã tạo bởi tác vụ nền (theo quyền và phạm vi)",
)
def get_artifact_file(
    job_id: Annotated[str, FastApiPath(pattern=r"^pjob_[0-9a-f]{16,24}$")],
    current_user: Annotated[AuthUserPublic, Depends(_require_jobs_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session=Depends(get_db_session),
) -> Response:
    raw_bytes, safe_filename, media_type = get_job_artifact(
        session,
        settings=settings,
        current_user=current_user,
        job_public_id=job_id,
    )
    return Response(
        content=raw_bytes,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{safe_filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@jobs_router.get(
    "/{job_id}/artifact.csv",
    summary="Tải tệp báo cáo đã tạo bởi tác vụ nền (tương thích đường dẫn cũ)",
)
def get_artifact_csv(
    job_id: Annotated[str, FastApiPath(pattern=r"^pjob_[0-9a-f]{16,24}$")],
    current_user: Annotated[AuthUserPublic, Depends(_require_jobs_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session=Depends(get_db_session),
) -> Response:
    raw_bytes, safe_filename, media_type = get_job_artifact(
        session,
        settings=settings,
        current_user=current_user,
        job_public_id=job_id,
    )
    return Response(
        content=raw_bytes,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{safe_filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@jobs_router.put(
    "/policy",
    response_model=IngestionPolicyPublic,
    summary="Cập nhật chính sách xử lý dữ liệu trễ hạn so với mốc watermark",
)
async def put_ingestion_policy(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_jobs_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session=Depends(get_db_session),
) -> IngestionPolicyPublic:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=UpdateIngestionPolicyRequest,
    )
    return update_ingestion_policy(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )


@jobs_router.post(
    "/policy/reopen",
    response_model=IngestionPolicyPublic,
    summary="Mở khóa có thời hạn tiếp nhận dữ liệu bổ sung cho kỳ đã chốt",
)
async def post_reopen_watermark(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_jobs_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session=Depends(get_db_session),
) -> IngestionPolicyPublic:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=ReopenWatermarkRequest,
    )
    return reopen_ingestion_watermark(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )
