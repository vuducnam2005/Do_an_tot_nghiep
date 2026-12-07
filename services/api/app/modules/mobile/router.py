"""FastAPI router for shared Mobile App contract (/api/v1/mobile/*) (MOBILE-54)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path as FastApiPath, Query, Response
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.db.session import get_db_session
from app.modules.auth.dependencies import extract_bearer_token, require_business_user
from app.modules.auth.schemas import AuthUserPublic
from app.modules.mobile.schemas import (
    MobileBootstrapResponse,
    MobileCompatibilityResponse,
    MobileDeviceItem,
    MobileDevicesWorkspaceResponse,
    MobileReadSyncBundleResponse,
    RegisterMobileDeviceRequest,
    RevokeMobileDeviceRequest,
    TestMobilePushDispatchRequest,
    TestMobilePushDispatchResponse,
    UpsertMobilePushSubscriptionRequest,
)
from app.modules.mobile.service import (
    build_mobile_read_sync_bundle,
    get_mobile_bootstrap,
    get_mobile_compatibility,
    list_mobile_devices,
    register_mobile_device,
    revoke_mobile_device,
    test_mobile_push_dispatch,
    upsert_mobile_push_subscription,
)

mobile_router = APIRouter(
    prefix="/api/v1/mobile",
    tags=["Mobile Shared API"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)

_NO_STORE = {"Cache-Control": "private, no-store"}
_DEVICE_ID_RE = r"^mdev_[0-9a-f]{12,24}$"


@mobile_router.get(
    "/compatibility",
    response_model=MobileCompatibilityResponse,
    summary="Kiểm tra tương thích phiên bản hợp đồng, liên kết sâu, sinh trắc học và trạng thái cổng thông báo đẩy",
)
def read_mobile_compatibility(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> MobileCompatibilityResponse:
    response.headers.update(_NO_STORE)
    return get_mobile_compatibility(settings)


@mobile_router.get(
    "/bootstrap",
    response_model=MobileBootstrapResponse,
    summary="Kiểm chứng phiên máy chủ trực tiếp (bắt buộc sau mở khóa sinh trắc học) và khởi tạo ngữ cảnh di động",
)
def read_mobile_bootstrap(
    response: Response,
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    raw_token: Annotated[str, Depends(extract_bearer_token)],
    x_mobile_device_id: Annotated[str | None, Header(alias="X-Mobile-Device-ID")] = None,
) -> MobileBootstrapResponse:
    response.headers.update(_NO_STORE)
    return get_mobile_bootstrap(
        session,
        settings=settings,
        current_user=current_user,
        raw_token=raw_token,
        device_install_id=x_mobile_device_id,
    )


@mobile_router.get(
    "/devices",
    response_model=MobileDevicesWorkspaceResponse,
    summary="Danh sách thiết bị di động đã đăng ký, trạng thái sinh trắc học và nhật ký kiểm tra thông báo đẩy",
)
def read_mobile_devices(
    response: Response,
    session: Annotated[Session, Depends(get_db_session)],
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    raw_token: Annotated[str, Depends(extract_bearer_token)],
) -> MobileDevicesWorkspaceResponse:
    response.headers.update(_NO_STORE)
    return list_mobile_devices(
        session,
        current_user=current_user,
        raw_token=raw_token,
    )


@mobile_router.post(
    "/devices/register",
    response_model=MobileDeviceItem,
    summary="Đăng ký hoặc cập nhật thiết bị di động gắn với phiên đăng nhập hiện hành",
)
def post_register_mobile_device(
    payload: RegisterMobileDeviceRequest,
    response: Response,
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    raw_token: Annotated[str, Depends(extract_bearer_token)],
) -> MobileDeviceItem:
    response.headers.update(_NO_STORE)
    return register_mobile_device(
        session,
        settings=settings,
        current_user=current_user,
        raw_token=raw_token,
        payload=payload,
    )


@mobile_router.post(
    "/devices/{device_id}/revoke",
    response_model=MobileDeviceItem,
    summary="Thu hồi thiết bị di động và hủy ngay phiên máy chủ liên kết (chặn mở khóa sinh trắc học)",
)
def post_revoke_mobile_device(
    device_id: Annotated[str, FastApiPath(pattern=_DEVICE_ID_RE)],
    payload: RevokeMobileDeviceRequest,
    response: Response,
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    raw_token: Annotated[str, Depends(extract_bearer_token)],
) -> MobileDeviceItem:
    response.headers.update(_NO_STORE)
    return revoke_mobile_device(
        session,
        settings=settings,
        current_user=current_user,
        raw_token=raw_token,
        device_public_id=device_id,
        reason=payload.reason,
    )


@mobile_router.put(
    "/devices/{device_id}/push-subscription",
    response_model=MobileDeviceItem,
    summary="Lưu cấu hình quyền và mã nhận thông báo đẩy đã mã hóa cho thiết bị di động",
)
def put_mobile_push_subscription(
    device_id: Annotated[str, FastApiPath(pattern=_DEVICE_ID_RE)],
    payload: UpsertMobilePushSubscriptionRequest,
    response: Response,
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    raw_token: Annotated[str, Depends(extract_bearer_token)],
) -> MobileDeviceItem:
    response.headers.update(_NO_STORE)
    return upsert_mobile_push_subscription(
        session,
        settings=settings,
        current_user=current_user,
        raw_token=raw_token,
        device_public_id=device_id,
        payload=payload,
    )


@mobile_router.post(
    "/push/test-dispatch",
    response_model=TestMobilePushDispatchResponse,
    summary="Kiểm tra tiền điều kiện thông báo đẩy di động (chặn an toàn khi chưa cấu hình cổng gửi ngoài)",
)
def post_test_mobile_push_dispatch(
    payload: TestMobilePushDispatchRequest,
    response: Response,
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
) -> TestMobilePushDispatchResponse:
    response.headers.update(_NO_STORE)
    return test_mobile_push_dispatch(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )


@mobile_router.get(
    "/sync/read-bundle",
    response_model=MobileReadSyncBundleResponse,
    summary="Gói đồng bộ chỉ đọc cho bộ nhớ đệm ngoại tuyến di động theo cùng ngữ nghĩa chỉ số và phiên chụp Tổng quan",
)
def read_mobile_sync_bundle(
    response: Response,
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
    raw_token: Annotated[str, Depends(extract_bearer_token)],
    client_snapshot_token: Annotated[str | None, Query(max_length=64)] = None,
    location_id: Annotated[str | None, Query(max_length=36)] = None,
    x_mobile_device_id: Annotated[str | None, Header(alias="X-Mobile-Device-ID")] = None,
) -> MobileReadSyncBundleResponse:
    response.headers.update(_NO_STORE)
    return build_mobile_read_sync_bundle(
        session,
        settings=settings,
        current_user=current_user,
        raw_token=raw_token,
        device_install_id=x_mobile_device_id,
        client_snapshot_token=client_snapshot_token,
        location_id=location_id,
    )
