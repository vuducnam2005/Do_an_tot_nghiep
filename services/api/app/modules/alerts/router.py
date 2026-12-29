from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path as FastApiPath, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse, LocationAccessDeniedError
from app.db.session import get_db_session
from app.modules.alerts.schemas import (
    AddOperationalTaskNoteRequest,
    AlertChannelDeliveryLogItem,
    AlertChannelPreferencePublic,
    AlertEvaluationSummaryResponse,
    AlertInboxItem,
    AlertInboxSummaryResponse,
    AlertLifecycleStatus,
    AlertRuleConfigItem,
    AlertSeverity,
    AlertsWorkspaceResponse,
    CreateOperationalTaskRequest,
    MarkAlertReadRequest,
    MarkAllAlertsReadResponse,
    NavigationNotificationSummaryResponse,
    OperationalTaskItem,
    OperationalTaskListResponse,
    OperationalTaskStatus,
    SnoozeAlertRequest,
    ChannelDispatchCheckRequest,
    TriageAlertRequest,
    TriggerAlertEvaluationRequest,
    UpdateAlertChannelPreferenceRequest,
    UpdateAlertRuleConfigRequest,
    UpdateOperationalTaskRequest,
)
from app.modules.alerts.service import (
    add_operational_task_note,
    create_operational_task,
    dispatch_alert_channel_check,
    get_alerts_workspace,
    get_inbox_summary,
    get_navigation_notification_summary,
    get_operational_task_detail,
    list_operational_tasks,
    mark_alert_read_state,
    mark_all_visible_alerts_read,
    run_alert_evaluation_scan,
    snooze_alert_for_user,
    triage_alert_event,
    update_alert_rule_config,
    update_channel_preferences,
    update_operational_task,
)
from app.modules.auth.dependencies import require_business_user, require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.organization.access import resolve_user_location_scope_from_session
from app.modules.sales.parser import MAX_JSON_COMMAND_BODY_BYTES
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sales.router import read_bounded_json_model

alerts_router = APIRouter(
    prefix="/api/v1/alerts",
    tags=["Alerts & Operational Tasks"],
    responses={
        401: {"model": ErrorResponse, "description": "Yêu cầu đăng nhập hợp lệ"},
        403: {"model": ErrorResponse, "description": "Không có quyền truy cập"},
        404: {"model": ErrorResponse, "description": "Không tìm thấy cảnh báo hoặc công việc"},
        409: {"model": ErrorResponse, "description": "Xung đột trạng thái hoặc nguồn chưa triển khai"},
        422: {"model": ErrorResponse, "description": "Tham số không hợp lệ"},
    },
)


def _set_no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Vary"] = "Authorization"


@alerts_router.get(
    "/navigation-summary",
    response_model=NavigationNotificationSummaryResponse,
    summary="Tổng hợp số đếm thông báo, tin nhắn, cảnh báo và hàng chờ xử lý theo đúng quyền người dùng",
)
def read_navigation_notification_summary(
    response: Response,
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
) -> NavigationNotificationSummaryResponse:
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Authorization"
    return get_navigation_notification_summary(
        session,
        settings=settings,
        current_user=current_user,
    )


@alerts_router.get(
    "/inbox/summary",
    response_model=AlertInboxSummaryResponse,
    summary="Tra cứu số lượng thông báo chưa đọc thực tế và danh sách nhanh cho chuông Header D01",
)
def read_alerts_inbox_summary(
    response: Response,
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_permission("alerts:view"))],
    location_id: Annotated[str | None, Query(max_length=36)] = None,
    limit: Annotated[int, Query(ge=1, le=25)] = 8,
) -> AlertInboxSummaryResponse:
    _set_no_store(response)
    return get_inbox_summary(
        session,
        settings=settings,
        current_user=current_user,
        location_id=location_id,
        limit=limit,
    )


@alerts_router.get(
    "/workspace",
    response_model=AlertsWorkspaceResponse,
    summary="Không gian làm việc hộp thư cảnh báo, giao việc vận hành, quy tắc và kênh nhận thông báo",
)
def read_alerts_workspace(
    response: Response,
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_permission("alerts:view"))],
    location_id: Annotated[str | None, Query(max_length=36)] = None,
    severity: Annotated[AlertSeverity | None, Query()] = None,
    lifecycle_status: Annotated[AlertLifecycleStatus | None, Query()] = None,
    source_domain: Annotated[str | None, Query(max_length=40)] = None,
    inbox_filter: Annotated[str | None, Query(max_length=24)] = None,
    task_status: Annotated[OperationalTaskStatus | None, Query()] = None,
    assignee_filter: Annotated[str | None, Query(max_length=24)] = None,
) -> AlertsWorkspaceResponse:
    _set_no_store(response)
    return get_alerts_workspace(
        session,
        settings=settings,
        current_user=current_user,
        location_id=location_id,
        severity=severity,
        lifecycle_status=lifecycle_status,
        source_domain=source_domain,
        inbox_filter=inbox_filter,
        task_status=task_status,
        assignee_filter=assignee_filter,
    )


@alerts_router.post(
    "/evaluate",
    response_model=AlertEvaluationSummaryResponse,
    summary="Quét đánh giá lại các quy tắc cảnh báo đang hoạt động (khử trùng lặp an toàn)",
)
async def post_evaluate_alerts(
    request: Request,
    response: Response,
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_permission("alerts:manage"))],
) -> AlertEvaluationSummaryResponse:
    _set_no_store(response)
    _ = await read_bounded_json_model(
        request,
        model_cls=TriggerAlertEvaluationRequest,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
    )
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError(
            "Quét tổng hợp toàn bộ quy tắc cảnh báo yêu cầu quyền truy cập tất cả chi nhánh."
        )
    return run_alert_evaluation_scan(
        session,
        settings=settings,
        source_namespace=ns,
    )


@alerts_router.post(
    "/inbox/read-all",
    response_model=MarkAllAlertsReadResponse,
    summary="Đánh dấu toàn bộ cảnh báo đang mở thuộc phạm vi được phép là đã đọc",
)
def post_mark_all_alerts_read(
    response: Response,
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_permission("alerts:view"))],
    location_id: Annotated[str | None, Query(max_length=36)] = None,
) -> MarkAllAlertsReadResponse:
    _set_no_store(response)
    return mark_all_visible_alerts_read(
        session,
        settings=settings,
        current_user=current_user,
        location_id=location_id,
    )


@alerts_router.post(
    "/events/{alert_id}/read",
    response_model=AlertInboxItem,
    summary="Đánh dấu đã đọc hoặc chưa đọc cho một thông báo trong hộp thư cá nhân",
)
async def post_mark_alert_read(
    request: Request,
    response: Response,
    alert_id: Annotated[str, FastApiPath(pattern=r"^alrt_[0-9a-f]{16,24}$")],
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_permission("alerts:view"))],
) -> AlertInboxItem:
    _set_no_store(response)
    payload = await read_bounded_json_model(
        request,
        model_cls=MarkAlertReadRequest,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
    )
    return mark_alert_read_state(
        session,
        settings=settings,
        current_user=current_user,
        alert_public_id=alert_id,
        payload=payload,
    )


@alerts_router.post(
    "/events/{alert_id}/snooze",
    response_model=AlertInboxItem,
    summary="Tạm ẩn thông báo cá nhân trong khoảng thời gian chọn (0 phút để bỏ tạm ẩn)",
)
async def post_snooze_alert(
    request: Request,
    response: Response,
    alert_id: Annotated[str, FastApiPath(pattern=r"^alrt_[0-9a-f]{16,24}$")],
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_permission("alerts:view"))],
) -> AlertInboxItem:
    _set_no_store(response)
    payload = await read_bounded_json_model(
        request,
        model_cls=SnoozeAlertRequest,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
    )
    return snooze_alert_for_user(
        session,
        settings=settings,
        current_user=current_user,
        alert_public_id=alert_id,
        payload=payload,
    )


@alerts_router.post(
    "/events/{alert_id}/triage",
    response_model=AlertInboxItem,
    summary="Tiếp nhận (ACKNOWLEDGED), đóng xử lý xong (RESOLVED) hoặc mở lại cảnh báo vận hành",
)
async def post_triage_alert(
    request: Request,
    response: Response,
    alert_id: Annotated[str, FastApiPath(pattern=r"^alrt_[0-9a-f]{16,24}$")],
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_permission("alerts:triage"))],
) -> AlertInboxItem:
    _set_no_store(response)
    payload = await read_bounded_json_model(
        request,
        model_cls=TriageAlertRequest,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
    )
    return triage_alert_event(
        session,
        settings=settings,
        current_user=current_user,
        alert_public_id=alert_id,
        payload=payload,
    )


@alerts_router.get(
    "/tasks",
    response_model=OperationalTaskListResponse,
    summary="Danh sách công việc vận hành được giao theo chi nhánh và trạng thái (phục vụ Tổng quan D10)",
)
def read_operational_tasks(
    response: Response,
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_permission("alerts:view"))],
    location_id: Annotated[str | None, Query(max_length=36)] = None,
    status_filter: Annotated[OperationalTaskStatus | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> OperationalTaskListResponse:
    _set_no_store(response)
    return list_operational_tasks(
        session,
        settings=settings,
        current_user=current_user,
        location_id=location_id,
        status_filter=status_filter,
        limit=limit,
    )


@alerts_router.post(
    "/tasks",
    response_model=OperationalTaskItem,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo và giao công việc xử lý gắn với cảnh báo hoặc phát hiện kinh doanh",
)
async def post_create_operational_task(
    request: Request,
    response: Response,
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_permission("alerts:manage"))],
) -> OperationalTaskItem:
    _set_no_store(response)
    payload = await read_bounded_json_model(
        request,
        model_cls=CreateOperationalTaskRequest,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
    )
    return create_operational_task(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )


@alerts_router.get(
    "/tasks/{task_id}",
    response_model=OperationalTaskItem,
    summary="Xem chi tiết công việc xử lý kèm dòng thời gian lịch sử và ghi chú",
)
def read_operational_task_detail(
    response: Response,
    task_id: Annotated[str, FastApiPath(pattern=r"^otask_[0-9a-f]{16,24}$")],
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_permission("alerts:view"))],
) -> OperationalTaskItem:
    _set_no_store(response)
    return get_operational_task_detail(
        session,
        settings=settings,
        current_user=current_user,
        task_public_id=task_id,
    )


@alerts_router.patch(
    "/tasks/{task_id}",
    response_model=OperationalTaskItem,
    summary="Cập nhật trạng thái (OPEN -> IN_PROGRESS -> RESOLVED), người phụ trách hoặc hạn xử lý",
)
async def patch_operational_task(
    request: Request,
    response: Response,
    task_id: Annotated[str, FastApiPath(pattern=r"^otask_[0-9a-f]{16,24}$")],
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_permission("alerts:triage"))],
) -> OperationalTaskItem:
    _set_no_store(response)
    payload = await read_bounded_json_model(
        request,
        model_cls=UpdateOperationalTaskRequest,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
    )
    return update_operational_task(
        session,
        settings=settings,
        current_user=current_user,
        task_public_id=task_id,
        payload=payload,
    )


@alerts_router.post(
    "/tasks/{task_id}/notes",
    response_model=OperationalTaskItem,
    summary="Thêm ghi chú tiến độ kiểm tra vào công việc vận hành",
)
async def post_operational_task_note(
    request: Request,
    response: Response,
    task_id: Annotated[str, FastApiPath(pattern=r"^otask_[0-9a-f]{16,24}$")],
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_permission("alerts:triage"))],
) -> OperationalTaskItem:
    _set_no_store(response)
    payload = await read_bounded_json_model(
        request,
        model_cls=AddOperationalTaskNoteRequest,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
    )
    return add_operational_task_note(
        session,
        settings=settings,
        current_user=current_user,
        task_public_id=task_id,
        payload=payload,
    )


@alerts_router.put(
    "/rules/{rule_code}",
    response_model=AlertRuleConfigItem,
    summary="Cập nhật ngưỡng kích hoạt, mức độ nghiêm trọng và cửa sổ chống lặp của quy tắc cảnh báo",
)
async def put_alert_rule_config(
    request: Request,
    response: Response,
    rule_code: Annotated[str, FastApiPath(pattern=r"^[A-Z0-9_]{3,48}$")],
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_permission("alerts:manage"))],
) -> AlertRuleConfigItem:
    _set_no_store(response)
    payload = await read_bounded_json_model(
        request,
        model_cls=UpdateAlertRuleConfigRequest,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
    )
    return update_alert_rule_config(
        session,
        settings=settings,
        current_user=current_user,
        rule_code=rule_code,
        payload=payload,
    )


@alerts_router.put(
    "/channels/preferences",
    response_model=AlertChannelPreferencePublic,
    summary="Lưu tùy chọn nhận thông báo cá nhân (Hộp thư Web, Thư điện tử, Di động)",
)
async def put_alert_channel_preferences(
    request: Request,
    response: Response,
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_permission("alerts:view"))],
) -> AlertChannelPreferencePublic:
    _set_no_store(response)
    payload = await read_bounded_json_model(
        request,
        model_cls=UpdateAlertChannelPreferenceRequest,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
    )
    return update_channel_preferences(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )


@alerts_router.post(
    "/channels/test-dispatch",
    response_model=AlertChannelDeliveryLogItem,
    summary="Kiểm tra trạng thái gửi thông báo theo kênh (fail-closed, không tự báo đã gửi khi chưa kết nối)",
)
async def post_test_alert_channel_dispatch(
    request: Request,
    response: Response,
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_permission("alerts:view"))],
) -> AlertChannelDeliveryLogItem:
    _set_no_store(response)
    payload = await read_bounded_json_model(
        request,
        model_cls=ChannelDispatchCheckRequest,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
    )
    return dispatch_alert_channel_check(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )
