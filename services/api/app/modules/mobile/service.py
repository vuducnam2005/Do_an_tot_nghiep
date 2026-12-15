"""Business logic for MOBILE-54: compatibility contract, device/biometric revocation enforcement, encrypted push fail-closed, and read-first offline sync bundle."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import os
import re
import secrets
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    AuthenticationRequiredError,
    MobileDeviceConflictError,
    MobileDeviceNotFoundError,
    MobileValidationError,
    RolePermissionDeniedError,
)
from app.ml.repository import ForecastRepository
from app.modules.alerts.models import AlertChannelPreference, AlertEvent, AlertUserState
from app.modules.alerts.schemas import AlertInboxSummaryResponse
from app.modules.analytics.repository import resolve_analytics_repository
from app.modules.audit.redaction import sanitize_audit_text
from app.modules.audit.writer import record_central_audit_event_safe
from app.modules.auth.models import AuthSession
from app.modules.auth.schemas import AuthUserPublic
from app.modules.auth.service import hash_session_token
from app.modules.identity.models import IdentitySessionMetadata
from app.modules.metrics.schemas import MetricQueryFilters, MetricQueryRequest
from app.modules.metrics.service import (
    METRIC_REGISTRY_VERSION,
    execute_metric_query,
    get_metric_definitions_catalog,
)
from app.modules.mobile.models import (
    MobileDevice,
    MobilePushDispatchLog,
    MobilePushSubscription,
)
from app.modules.mobile.schemas import (
    MobileBiometricPolicy,
    MobileBootstrapResponse,
    MobileCommerceOpsSummary,
    MobileCompatibilityResponse,
    MobileCskhSummary,
    MobileDeepLinkRouteSpec,
    MobileDeviceItem,
    MobileDevicesWorkspaceResponse,
    MobileForecastHighlight,
    MobileOfflineCachePolicy,
    MobilePushDispatchLogItem,
    MobilePushProvider,
    MobilePushProviderSummary,
    MobilePushSubscriptionItem,
    MobileReadSyncBundleResponse,
    MobileReportCatalogItem,
    MobileTenantSummary,
    RegisterMobileDeviceRequest,
    TestMobilePushDispatchRequest,
    TestMobilePushDispatchResponse,
    UpsertMobilePushSubscriptionRequest,
)
from app.modules.organization.access import (
    resolve_sales_channels_for_scope,
    resolve_user_location_scope_from_session,
)
from app.modules.recommendations.decision_schemas import DecisionOverviewSummaryResponse
from app.modules.recommendations.models import DecisionProposal
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sources.security import encrypt_source_secret
from app.modules.tenant.context import get_current_tenant_execution_context

MOBILE_API_CONTRACT_VERSION = "v1"
MIN_SUPPORTED_MOBILE_APP_VERSION = "1.0.0"
RECOMMENDED_MOBILE_APP_VERSION = "1.0.0"

_SAFE_DEEP_LINK_RE = re.compile(
    r"^(retaildecision|exp\+retail-decision-mobile)://(dashboard|reports|forecast|alerts|decisions|assistant|orders|support|security)(/[A-Za-z0-9_-]{3,48})?(\?[A-Za-z0-9_=&-]{1,120})?$"
)

_DEEP_LINK_ROUTE_SPECS: tuple[MobileDeepLinkRouteSpec, ...] = (
    MobileDeepLinkRouteSpec(
        route_key="dashboard",
        url_pattern="retaildecision://dashboard",
        required_permission="dashboard:view",
        label_vi="Tổng quan kinh doanh",
    ),
    MobileDeepLinkRouteSpec(
        route_key="reports",
        url_pattern="retaildecision://reports",
        required_permission="analytics:view",
        label_vi="Báo cáo kinh doanh",
    ),
    MobileDeepLinkRouteSpec(
        route_key="forecast",
        url_pattern="retaildecision://forecast",
        required_permission="forecasting:view",
        label_vi="Dự báo doanh thu",
    ),
    MobileDeepLinkRouteSpec(
        route_key="alerts",
        url_pattern="retaildecision://alerts/{alert_id}",
        required_permission="alerts:view",
        label_vi="Cảnh báo & hộp thư",
    ),
    MobileDeepLinkRouteSpec(
        route_key="decisions",
        url_pattern="retaildecision://decisions/{proposal_id}",
        required_permission="decisions:view",
        label_vi="Phê duyệt quyết định",
    ),
    MobileDeepLinkRouteSpec(
        route_key="assistant",
        url_pattern="retaildecision://assistant",
        required_permission="assistant:use",
        label_vi="Trợ lý phân tích",
    ),
    MobileDeepLinkRouteSpec(
        route_key="orders",
        url_pattern="retaildecision://orders/{order_id}",
        required_permission="commerce_orders:view",
        label_vi="Đơn hàng trực tuyến & giao nhận",
    ),
    MobileDeepLinkRouteSpec(
        route_key="support",
        url_pattern="retaildecision://support/{ticket_id}",
        required_permission="cskh:use",
        label_vi="Hộp thư CSKH trực tuyến",
    ),
    MobileDeepLinkRouteSpec(
        route_key="security",
        url_pattern="retaildecision://security",
        required_permission="dashboard:view",
        label_vi="Thiết bị, sinh trắc học & đồng bộ",
    ),
)

_MOBILE_REPORT_CATALOG: tuple[MobileReportCatalogItem, ...] = (
    MobileReportCatalogItem(
        report_type="daily_revenue",
        title_vi="Doanh thu theo ngày",
        description_vi="Tổng hợp doanh thu, số đơn hàng, sản lượng bán và giá trị đơn bình quân theo từng ngày.",
    ),
    MobileReportCatalogItem(
        report_type="product_performance",
        title_vi="Hiệu suất sản phẩm",
        description_vi="Xếp hạng các mặt hàng đóng góp doanh thu và sản lượng cao nhất trong kỳ.",
    ),
    MobileReportCatalogItem(
        report_type="period_revenue",
        title_vi="Doanh thu theo tuần / tháng",
        description_vi="Tổng hợp xu hướng doanh thu theo kỳ tuần hoặc tháng.",
    ),
    MobileReportCatalogItem(
        report_type="current_inventory",
        title_vi="Hiện trạng tồn kho",
        description_vi="Theo dõi mức tồn kho hiện tại và các mặt hàng cần lưu ý bổ sung.",
    ),
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _mask_fingerprint(digest: str | None) -> str | None:
    if not digest:
        return None
    clean = digest.strip()
    if len(clean) <= 10:
        return "tok_***"
    return f"tok_{clean[:6]}...{clean[-4:]}"


def _clean_text(raw: str, max_len: int) -> str:
    cleaned = " ".join(raw.replace("\x00", "").strip().split())
    if not cleaned:
        raise MobileValidationError("Giá trị văn bản không được để trống.")
    return cleaned[:max_len]


def _resolve_push_provider_summary() -> MobilePushProviderSummary:
    configured: list[MobilePushProvider] = []
    if os.getenv("MOBILE_PUSH_EXPO_ACCESS_TOKEN", "").strip():
        configured.append("EXPO_PUSH")
    if os.getenv("MOBILE_PUSH_FCM_SERVER_KEY", "").strip():
        configured.append("FCM")
    if os.getenv("MOBILE_PUSH_APNS_KEY_ID", "").strip():
        configured.append("APNS")
    is_live = len(configured) > 0
    return MobilePushProviderSummary(
        provider_status="CONFIGURED" if is_live else "UNCONFIGURED",
        configured_providers=configured,
        live_push_delivery_enabled=is_live,
        honest_note_vi=(
            "Cổng thông báo đẩy ngoài đã được cấu hình."
            if is_live
            else "Chưa cấu hình cổng thông báo đẩy ngoài; hệ thống tạm chặn gửi trực tuyến và không ghi nhận trạng thái đã gửi."
        ),
    )


def _build_biometric_policy() -> MobileBiometricPolicy:
    return MobileBiometricPolicy(
        local_unlock_only=True,
        requires_live_server_session_check=True,
        bypasses_revocation=False,
        policy_note_vi=(
            "Sinh trắc học chỉ dùng để mở khóa phiên lưu an toàn trên thiết bị. "
            "Mỗi lần mở ứng dụng đều bắt buộc kiểm chứng phiên trực tiếp với máy chủ; "
            "nếu phiên hoặc thiết bị đã bị thu hồi, ứng dụng lập tức đăng xuất và xóa bộ nhớ đệm."
        ),
    )


def get_mobile_compatibility(settings: Settings) -> MobileCompatibilityResponse:
    return MobileCompatibilityResponse(
        api_contract_version=MOBILE_API_CONTRACT_VERSION,
        server_app_version=settings.app_version,
        min_supported_mobile_app_version=MIN_SUPPORTED_MOBILE_APP_VERSION,
        recommended_mobile_app_version=RECOMMENDED_MOBILE_APP_VERSION,
        shared_backend_single_origin=True,
        supported_deep_link_schemes=["retaildecision", "exp+retail-decision-mobile"],
        deep_link_routes=list(_DEEP_LINK_ROUTE_SPECS),
        push_provider=_resolve_push_provider_summary(),
        offline_cache_policy=MobileOfflineCachePolicy(),
        biometric_policy=_build_biometric_policy(),
        checked_at=_utc_now(),
    )


def _find_current_auth_session(session: Session, raw_token: str) -> AuthSession | None:
    token_hash = hash_session_token(raw_token)
    return session.scalar(select(AuthSession).where(AuthSession.token_hash == token_hash))


def _serialize_subscription(sub: MobilePushSubscription | None) -> MobilePushSubscriptionItem | None:
    if sub is None:
        return None
    return MobilePushSubscriptionItem(
        public_id=sub.public_id,
        provider=sub.provider,  # type: ignore[arg-type]
        permission_status=sub.permission_status,  # type: ignore[arg-type]
        has_registered_token=bool(sub.token_ciphertext and sub.token_fingerprint and sub.revoked_at is None),
        token_fingerprint_masked=_mask_fingerprint(sub.token_fingerprint),
        min_severity=sub.min_severity,  # type: ignore[arg-type]
        is_enabled=bool(sub.is_enabled),
        last_registered_at=sub.last_registered_at,
        revoked_at=sub.revoked_at,
    )


def _serialize_device(
    session: Session,
    device: MobileDevice,
    *,
    current_session_id: int | None,
) -> MobileDeviceItem:
    sub = session.scalar(
        select(MobilePushSubscription).where(MobilePushSubscription.device_id == device.id)
    )
    linked_active = False
    if device.session_id is not None:
        auth_ses = session.get(AuthSession, device.session_id)
        if auth_ses is not None and auth_ses.revoked_at is None:
            exp = auth_ses.expires_at
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            linked_active = exp > _utc_now()
    return MobileDeviceItem(
        public_id=device.public_id,
        device_install_id=device.device_install_id,
        platform=device.platform,  # type: ignore[arg-type]
        device_name=device.device_name,
        os_version=device.os_version,
        app_version=device.app_version,
        contract_version=device.contract_version,
        biometric_unlock_enabled=bool(device.biometric_unlock_enabled),
        biometric_type=device.biometric_type,  # type: ignore[arg-type]
        status=device.status,  # type: ignore[arg-type]
        is_current_session_device=(
            current_session_id is not None and device.session_id == current_session_id
        ),
        linked_session_active=linked_active,
        last_seen_at=device.last_seen_at,
        revoked_at=device.revoked_at,
        revoked_reason=device.revoked_reason,
        push_subscription=_serialize_subscription(sub),
    )


def _assert_device_not_revoked(
    session: Session,
    *,
    user_id: int,
    device_install_id: str | None,
) -> MobileDevice | None:
    if not device_install_id:
        return None
    clean_install = device_install_id.strip()
    if not clean_install:
        return None
    device = session.scalar(
        select(MobileDevice).where(
            MobileDevice.user_id == user_id,
            MobileDevice.device_install_id == clean_install,
        )
    )
    if device is not None and device.status == "REVOKED":
        raise AuthenticationRequiredError(
            message="Thiết bị di động này đã bị thu hồi quyền truy cập. Vui lòng đăng nhập lại bằng mật khẩu."
        )
    return device


def register_mobile_device(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    raw_token: str,
    payload: RegisterMobileDeviceRequest,
) -> MobileDeviceItem:
    auth_ses = _find_current_auth_session(session, raw_token)
    if auth_ses is None or auth_ses.revoked_at is not None:
        raise AuthenticationRequiredError()

    tenant_ctx = get_current_tenant_execution_context()
    tenant_public_id = tenant_ctx.tenant_public_id if tenant_ctx else "ten_default_retail"
    now = _utc_now()

    device = session.scalar(
        select(MobileDevice).where(
            MobileDevice.user_id == current_user.id,
            MobileDevice.device_install_id == payload.device_install_id,
        )
    )
    device_name = _clean_text(payload.device_name, 120)
    os_version = _clean_text(payload.os_version, 48)
    app_version = _clean_text(payload.app_version, 32)
    contract_version = _clean_text(payload.contract_version, 16)

    if device is None:
        device = MobileDevice(
            public_id=_gen_id("mdev"),
            user_id=current_user.id,
            session_id=auth_ses.id,
            tenant_public_id=tenant_public_id,
            device_install_id=payload.device_install_id,
            platform=payload.platform,
            device_name=device_name,
            os_version=os_version,
            app_version=app_version,
            contract_version=contract_version,
            biometric_unlock_enabled=payload.biometric_unlock_enabled,
            biometric_type=payload.biometric_type,
            status="ACTIVE",
            last_seen_at=now,
        )
        session.add(device)
        session.flush()
    else:
        if device.status == "REVOKED":
            raise MobileDeviceConflictError(
                "Thiết bị này đã bị thu hồi trước đó. Vui lòng liên hệ quản trị viên để cấp lại quyền truy cập."
            )
        device.session_id = auth_ses.id
        device.tenant_public_id = tenant_public_id
        device.platform = payload.platform
        device.device_name = device_name
        device.os_version = os_version
        device.app_version = app_version
        device.contract_version = contract_version
        device.biometric_unlock_enabled = payload.biometric_unlock_enabled
        device.biometric_type = payload.biometric_type
        device.status = "ACTIVE"
        device.revoked_at = None
        device.revoked_reason = None
        device.last_seen_at = now
        device.updated_at = now
        session.flush()

    meta = session.scalar(
        select(IdentitySessionMetadata).where(IdentitySessionMetadata.session_id == auth_ses.id)
    )
    if meta is not None:
        meta.device_label = f"{device_name} ({payload.platform})"[:120]
        meta.last_seen_at = now

    profile = resolve_sales_source_profile(settings)
    record_central_audit_event_safe(
        session,
        source_namespace=profile.source_namespace,
        event_domain="AUTH",
        event_action="MOBILE_DEVICE_REGISTERED",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="MOBILE_DEVICE",
        target_id=device.public_id,
        outcome="SUCCEEDED",
        summary_vi=f"Đăng ký thiết bị di động {device_name} ({payload.platform}) gắn với phiên làm việc hiện hành.",
        details={
            "platform": payload.platform,
            "app_version": app_version,
            "biometric_unlock_enabled": payload.biometric_unlock_enabled,
            "biometric_type": payload.biometric_type,
        },
    )
    session.commit()
    return _serialize_device(session, device, current_session_id=auth_ses.id)


def list_mobile_devices(
    session: Session,
    *,
    current_user: AuthUserPublic,
    raw_token: str,
) -> MobileDevicesWorkspaceResponse:
    auth_ses = _find_current_auth_session(session, raw_token)
    cur_ses_id = auth_ses.id if auth_ses is not None else None
    devices = list(
        session.scalars(
            select(MobileDevice)
            .where(MobileDevice.user_id == current_user.id)
            .order_by(MobileDevice.status.asc(), MobileDevice.last_seen_at.desc())
        ).all()
    )
    device_id_to_public = {d.id: d.public_id for d in devices}
    logs = list(
        session.scalars(
            select(MobilePushDispatchLog)
            .where(MobilePushDispatchLog.user_id == current_user.id)
            .order_by(MobilePushDispatchLog.created_at.desc())
            .limit(20)
        ).all()
    )
    return MobileDevicesWorkspaceResponse(
        devices=[_serialize_device(session, d, current_session_id=cur_ses_id) for d in devices],
        push_provider=_resolve_push_provider_summary(),
        recent_dispatch_logs=[
            MobilePushDispatchLogItem(
                public_id=log.public_id,
                device_public_id=device_id_to_public.get(log.device_id) if log.device_id else None,
                provider=log.provider,  # type: ignore[arg-type]
                external_provider_configured=bool(log.external_provider_configured),
                delivery_status=log.delivery_status,  # type: ignore[arg-type]
                deep_link_url=log.deep_link_url,
                title_vi=log.title_vi,
                recipient_fingerprint_masked=log.recipient_fingerprint_masked,
                reason_code=log.reason_code,
                reason_vi=log.reason_vi,
                created_at=log.created_at,
            )
            for log in logs
        ],
        biometric_policy=_build_biometric_policy(),
    )


def revoke_mobile_device(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    raw_token: str,
    device_public_id: str,
    reason: str,
) -> MobileDeviceItem:
    device = session.scalar(select(MobileDevice).where(MobileDevice.public_id == device_public_id))
    if device is None:
        raise MobileDeviceNotFoundError()
    if device.user_id != current_user.id and not (current_user.is_admin and current_user.role == "admin"):
        raise RolePermissionDeniedError("Bạn chỉ được thu hồi thiết bị thuộc tài khoản của mình.")

    now = _utc_now()
    clean_reason = _clean_text(reason, 240)
    device.status = "REVOKED"
    device.biometric_unlock_enabled = False
    device.revoked_at = now
    device.revoked_reason = clean_reason
    device.updated_at = now

    # Immediately revoke linked server-side auth session so biometric unlock cannot bypass revocation.
    if device.session_id is not None:
        linked_ses = session.get(AuthSession, device.session_id)
        if linked_ses is not None and linked_ses.revoked_at is None:
            linked_ses.revoked_at = now

    sub = session.scalar(
        select(MobilePushSubscription).where(MobilePushSubscription.device_id == device.id)
    )
    if sub is not None:
        sub.is_enabled = False
        sub.token_ciphertext = None
        sub.revoked_at = now
        sub.updated_at = now

    profile = resolve_sales_source_profile(settings)
    record_central_audit_event_safe(
        session,
        source_namespace=profile.source_namespace,
        event_domain="AUTH",
        event_action="MOBILE_DEVICE_REVOKED",
        severity="WARNING",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="MOBILE_DEVICE",
        target_id=device.public_id,
        outcome="SUCCEEDED",
        summary_vi=f"Thu hồi quyền truy cập thiết bị di động {device.device_name} và hủy phiên liên kết.",
        details={"reason": clean_reason, "session_revoked": device.session_id is not None},
    )
    session.commit()
    auth_ses = _find_current_auth_session(session, raw_token)
    return _serialize_device(session, device, current_session_id=auth_ses.id if auth_ses else None)


def upsert_mobile_push_subscription(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    raw_token: str,
    device_public_id: str,
    payload: UpsertMobilePushSubscriptionRequest,
) -> MobileDeviceItem:
    device = session.scalar(
        select(MobileDevice).where(
            MobileDevice.public_id == device_public_id,
            MobileDevice.user_id == current_user.id,
        )
    )
    if device is None:
        raise MobileDeviceNotFoundError()
    if device.status != "ACTIVE":
        raise MobileDeviceConflictError("Không thể cấu hình thông báo đẩy trên thiết bị đã bị thu hồi.")

    now = _utc_now()
    sub = session.scalar(
        select(MobilePushSubscription).where(MobilePushSubscription.device_id == device.id)
    )
    ciphertext: str | None = sub.token_ciphertext if sub is not None else None
    fingerprint: str | None = sub.token_fingerprint if sub is not None else None

    if payload.push_token is not None:
        raw_push = payload.push_token.strip()
        if any(ch.isspace() for ch in raw_push) or len(raw_push) < 10:
            raise MobileValidationError("Mã định danh nhận thông báo đẩy không hợp lệ.")
        fingerprint = hashlib.sha256(raw_push.encode("utf-8")).hexdigest()
        ciphertext = encrypt_source_secret(raw_push, settings=settings)

    effective_enabled = bool(
        payload.is_enabled and payload.permission_status == "GRANTED" and ciphertext is not None
    )

    if sub is None:
        sub = MobilePushSubscription(
            public_id=_gen_id("mpush"),
            device_id=device.id,
            user_id=current_user.id,
            provider=payload.provider,
            permission_status=payload.permission_status,
            token_ciphertext=ciphertext,
            token_fingerprint=fingerprint,
            min_severity=payload.min_severity,
            is_enabled=effective_enabled,
            last_registered_at=now if ciphertext else None,
            revoked_at=None,
        )
        session.add(sub)
    else:
        sub.provider = payload.provider
        sub.permission_status = payload.permission_status
        sub.token_ciphertext = ciphertext
        sub.token_fingerprint = fingerprint
        sub.min_severity = payload.min_severity
        sub.is_enabled = effective_enabled
        sub.last_registered_at = now if ciphertext else sub.last_registered_at
        sub.revoked_at = None
        sub.updated_at = now

    # Keep ALERTS-36 AlertChannelPreference aligned honestly with mobile permission state.
    profile = resolve_sales_source_profile(settings)
    pref = session.scalar(
        select(AlertChannelPreference).where(
            AlertChannelPreference.source_namespace == profile.source_namespace,
            AlertChannelPreference.user_id == current_user.id,
        )
    )
    if pref is not None:
        pref.mobile_min_severity = payload.min_severity
        pref.mobile_push_enabled = effective_enabled
        pref.mobile_permission_state = (
            "DEVICE_REGISTERED" if effective_enabled else "PERMISSION_NOT_GRANTED"
        )
        pref.updated_at = now

    record_central_audit_event_safe(
        session,
        source_namespace=profile.source_namespace,
        event_domain="AUTH",
        event_action="MOBILE_PUSH_SUBSCRIPTION_UPDATED",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="MOBILE_DEVICE",
        target_id=device.public_id,
        outcome="SUCCEEDED",
        summary_vi=f"Cập nhật trạng thái quyền thông báo đẩy ({payload.permission_status}) cho thiết bị {device.device_name}.",
        details={
            "provider": payload.provider,
            "permission_status": payload.permission_status,
            "is_enabled": effective_enabled,
            "token_fingerprint_masked": _mask_fingerprint(fingerprint),
        },
    )
    session.commit()
    auth_ses = _find_current_auth_session(session, raw_token)
    return _serialize_device(session, device, current_session_id=auth_ses.id if auth_ses else None)


def test_mobile_push_dispatch(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: TestMobilePushDispatchRequest,
) -> TestMobilePushDispatchResponse:
    deep_link = payload.deep_link_url.strip()
    if not _SAFE_DEEP_LINK_RE.fullmatch(deep_link):
        raise MobileValidationError(
            "Liên kết sâu di động không thuộc danh sách đường dẫn an toàn được phép."
        )
    sanitized_title, _ = sanitize_audit_text(_clean_text(payload.title_vi, 160))
    title_vi = sanitized_title or ""
    provider_summary = _resolve_push_provider_summary()

    device: MobileDevice | None = None
    if payload.device_id:
        device = session.scalar(
            select(MobileDevice).where(
                MobileDevice.public_id == payload.device_id,
                MobileDevice.user_id == current_user.id,
            )
        )
        if device is None:
            raise MobileDeviceNotFoundError()
    else:
        device = session.scalar(
            select(MobileDevice)
            .where(MobileDevice.user_id == current_user.id)
            .order_by(MobileDevice.status.asc(), MobileDevice.last_seen_at.desc())
        )

    sub = (
        session.scalar(
            select(MobilePushSubscription).where(MobilePushSubscription.device_id == device.id)
        )
        if device is not None
        else None
    )

    delivery_status: str
    reason_code: str
    reason_vi: str
    provider_name: str = sub.provider if sub is not None else "NONE"

    if device is None:
        delivery_status = "BLOCKED_NO_ACTIVE_SUBSCRIPTION"
        reason_code = "NO_MOBILE_DEVICE_REGISTERED"
        reason_vi = "Chưa có thiết bị di động nào được đăng ký cho tài khoản hiện tại."
    elif device.status != "ACTIVE":
        delivery_status = "BLOCKED_DEVICE_REVOKED"
        reason_code = "MOBILE_DEVICE_REVOKED"
        reason_vi = "Thiết bị di động đã bị thu hồi; hệ thống chặn gửi thông báo đẩy."
    elif sub is None or sub.permission_status != "GRANTED" or not sub.is_enabled or not sub.token_ciphertext:
        delivery_status = (
            "BLOCKED_PERMISSION_DENIED"
            if (sub is not None and sub.permission_status == "DENIED")
            else "BLOCKED_NO_ACTIVE_SUBSCRIPTION"
        )
        reason_code = (
            "OS_NOTIFICATION_PERMISSION_DENIED"
            if delivery_status == "BLOCKED_PERMISSION_DENIED"
            else "PUSH_SUBSCRIPTION_INACTIVE"
        )
        reason_vi = (
            "Thiết bị chưa cấp quyền nhận thông báo hệ điều hành."
            if delivery_status == "BLOCKED_PERMISSION_DENIED"
            else "Thiết bị chưa bật đăng ký hoặc chưa có mã nhận thông báo hợp lệ."
        )
    elif not provider_summary.live_push_delivery_enabled:
        delivery_status = "BLOCKED_PROVIDER_UNCONFIGURED"
        reason_code = "MOBILE_PUSH_PROVIDER_NOT_CONFIGURED"
        reason_vi = (
            "Cổng gửi thông báo đẩy ngoài chưa được cấu hình trên máy chủ; "
            "hệ thống tạm chặn gửi an toàn và không ghi nhận trạng thái đã gửi."
        )
    else:
        # Even if credentials were injected, this endpoint never makes unapproved outbound pushes during test check.
        delivery_status = "BLOCKED_PROVIDER_UNCONFIGURED"
        reason_code = "LIVE_OUTBOUND_PUSH_REQUIRES_EXPLICIT_DISPATCH"
        reason_vi = "Kiểm tra tiền điều kiện thông báo đẩy không tự gửi tin nhắn ra hạ tầng bên ngoài."

    masked_fp = _mask_fingerprint(sub.token_fingerprint if sub is not None else None)
    log = MobilePushDispatchLog(
        public_id=_gen_id("mplog"),
        user_id=current_user.id,
        device_id=device.id if device is not None else None,
        provider=provider_name,
        external_provider_configured=False,
        delivery_status=delivery_status,
        deep_link_url=deep_link,
        title_vi=title_vi,
        recipient_fingerprint_masked=masked_fp,
        reason_code=reason_code,
        reason_vi=reason_vi,
    )
    session.add(log)
    session.flush()

    profile = resolve_sales_source_profile(settings)
    record_central_audit_event_safe(
        session,
        source_namespace=profile.source_namespace,
        event_domain="AUTH",
        event_action="MOBILE_PUSH_DISPATCH_CHECKED",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="MOBILE_PUSH",
        target_id=log.public_id,
        outcome="DENIED",
        summary_vi=f"Kiểm tra gửi thông báo đẩy di động: {delivery_status} ({reason_code}).",
        details={
            "delivery_status": delivery_status,
            "deep_link_url": deep_link,
            "external_provider_configured": False,
        },
    )
    session.commit()

    return TestMobilePushDispatchResponse(
        sent_live=False,
        external_provider_configured=False,
        delivery_status=delivery_status,  # type: ignore[arg-type]
        deep_link_url=deep_link,
        reason_code=reason_code,
        reason_vi=reason_vi,
        log_item=MobilePushDispatchLogItem(
            public_id=log.public_id,
            device_public_id=device.public_id if device is not None else None,
            provider=log.provider,  # type: ignore[arg-type]
            external_provider_configured=False,
            delivery_status=log.delivery_status,  # type: ignore[arg-type]
            deep_link_url=log.deep_link_url,
            title_vi=log.title_vi,
            recipient_fingerprint_masked=log.recipient_fingerprint_masked,
            reason_code=log.reason_code,
            reason_vi=log.reason_vi,
            created_at=log.created_at,
        ),
    )


def _fast_alerts_summary(
    session: Session,
    *,
    source_namespace: str,
    data_classification: str,
    current_user: AuthUserPublic,
    scope: UserLocationScope | None = None,
    location_id: str | None = None,
) -> AlertInboxSummaryResponse:
    """Fast single-session alert summary for mobile bootstrap/sync without triggering heavy cold scans."""
    if scope is not None and scope.enforced and not scope.has_all_access and not scope.allowed_location_public_ids:
        return AlertInboxSummaryResponse(
            source_namespace=source_namespace,
            data_classification=data_classification,  # type: ignore[arg-type]
            unread_count=0,
            active_open_count=0,
            acknowledged_count=0,
            snoozed_count=0,
            assigned_open_tasks_count=0,
            overdue_tasks_count=0,
            items=[],
            generated_at=_utc_now(),
        )
    stmt = (
        select(AlertEvent)
        .where(AlertEvent.source_namespace == source_namespace)
        .order_by(AlertEvent.last_seen_at.desc(), AlertEvent.id.desc())
        .limit(100)
    )
    if location_id:
        stmt = stmt.where(AlertEvent.location_public_id == location_id)
    elif scope is not None and scope.enforced and not scope.has_all_access:
        stmt = stmt.where(AlertEvent.location_public_id.in_(scope.allowed_location_public_ids))
    events = [
        ev
        for ev in session.scalars(stmt).all()
        if ev.required_permission in current_user.permissions
    ]
    event_ids = [int(ev.id) for ev in events]
    read_ids: set[int] = set()
    if event_ids:
        states = session.scalars(
            select(AlertUserState).where(
                AlertUserState.user_id == current_user.id,
                AlertUserState.alert_event_id.in_(event_ids),
            )
        ).all()
        read_ids = {int(st.alert_event_id) for st in states if st.is_read}
    open_events = [ev for ev in events if ev.lifecycle_status == "OPEN"]
    ack_events = [ev for ev in events if ev.lifecycle_status == "ACKNOWLEDGED"]
    unread_count = sum(1 for ev in open_events if int(ev.id) not in read_ids)
    return AlertInboxSummaryResponse(
        source_namespace=source_namespace,
        data_classification=data_classification,  # type: ignore[arg-type]
        unread_count=unread_count,
        active_open_count=len(open_events),
        acknowledged_count=len(ack_events),
        snoozed_count=0,
        assigned_open_tasks_count=0,
        overdue_tasks_count=0,
        items=[],
        generated_at=_utc_now(),
    )


def _fast_decisions_summary(
    session: Session,
    *,
    source_namespace: str,
    active_snapshot_id: str | None,
    scope: UserLocationScope | None = None,
    location_id: str | None = None,
) -> DecisionOverviewSummaryResponse:
    """Fast single-session decision proposal summary without opening nested DB sessions."""
    if scope is not None and scope.enforced and not scope.has_all_access and not scope.allowed_location_public_ids:
        return DecisionOverviewSummaryResponse(
            active_snapshot_id=active_snapshot_id,
            pending_approval_count=0,
            approved_count=0,
            outcomes_recorded_count=0,
            stale_pending_count=0,
            top_proposals=[],
            causal_note_vi=(
                "Kết quả sau thực hiện phản ánh quan sát trước–sau có kiểm soát, không tự khẳng định tác động nhân quả."
            ),
        )
    stmt = select(DecisionProposal).where(DecisionProposal.source_namespace == source_namespace)
    if location_id:
        stmt = stmt.where(DecisionProposal.location_public_id == location_id)
    elif scope is not None and scope.enforced and not scope.has_all_access:
        stmt = stmt.where(DecisionProposal.location_public_id.in_(scope.allowed_location_public_ids))
    proposals = list(session.scalars(stmt).all())
    pending = sum(1 for p in proposals if p.status == "PENDING_APPROVAL")
    approved = sum(1 for p in proposals if p.status == "APPROVED")
    stale_pending = sum(
        1
        for p in proposals
        if p.status in ("DRAFT", "PENDING_APPROVAL")
        and active_snapshot_id
        and p.pinned_snapshot_id
        and p.pinned_snapshot_id != active_snapshot_id
    )
    return DecisionOverviewSummaryResponse(
        active_snapshot_id=active_snapshot_id,
        pending_approval_count=pending,
        approved_count=approved,
        outcomes_recorded_count=0,
        stale_pending_count=stale_pending,
        top_proposals=[],
        causal_note_vi=(
            "Kết quả sau thực hiện phản ánh quan sát trước–sau có kiểm soát, không tự khẳng định tác động nhân quả."
        ),
    )


def get_mobile_bootstrap(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    raw_token: str,
    device_install_id: str | None = None,
) -> MobileBootstrapResponse:
    auth_ses = _find_current_auth_session(session, raw_token)
    cur_ses_id = auth_ses.id if auth_ses is not None else None
    current_device = _assert_device_not_revoked(
        session,
        user_id=current_user.id,
        device_install_id=device_install_id,
    )
    if current_device is not None:
        current_device.last_seen_at = _utc_now()
        session.commit()

    profile = resolve_sales_source_profile(settings)
    repo = resolve_analytics_repository(settings)
    metric_catalog = get_metric_definitions_catalog(repo)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )

    tenant_ctx = get_current_tenant_execution_context()
    tenant_summary = (
        MobileTenantSummary(
            tenant_public_id=tenant_ctx.tenant_public_id,
            tenant_name=tenant_ctx.tenant_name,
            workspace_public_id=tenant_ctx.workspace_public_id,
            workspace_name=tenant_ctx.workspace_name,
            cache_scope_key=tenant_ctx.cache_scope_key,
        )
        if tenant_ctx is not None
        else None
    )

    unread_alerts = 0
    if "alerts:view" in current_user.permissions:
        inbox = _fast_alerts_summary(
            session,
            source_namespace=profile.source_namespace,
            data_classification=str(metric_catalog.data_mode),
            current_user=current_user,
            scope=scope,
        )
        unread_alerts = int(inbox.unread_count)

    pending_decisions = 0
    if "decisions:view" in current_user.permissions:
        dec = _fast_decisions_summary(
            session,
            source_namespace=profile.source_namespace,
            active_snapshot_id=metric_catalog.snapshot_id,
            scope=scope,
        )
        pending_decisions = int(dec.pending_approval_count)

    active_devices_count = int(
        session.scalar(
            select(func.count(MobileDevice.id)).where(
                MobileDevice.user_id == current_user.id,
                MobileDevice.status == "ACTIVE",
            )
        )
        or 0
    )

    return MobileBootstrapResponse(
        session_verified_live=True,
        verified_at=_utc_now(),
        user=current_user,
        tenant=tenant_summary,
        source_namespace=profile.source_namespace,
        data_mode=metric_catalog.data_mode,
        metric_registry_version=METRIC_REGISTRY_VERSION,
        active_snapshot_id=metric_catalog.snapshot_id,
        active_date_range=metric_catalog.available_date_range,
        unread_alerts_count=unread_alerts,
        pending_decisions_count=pending_decisions,
        active_devices_count=active_devices_count,
        current_device=(
            _serialize_device(session, current_device, current_session_id=cur_ses_id)
            if current_device is not None
            else None
        ),
        compatibility=get_mobile_compatibility(settings),
    )


def build_mobile_read_sync_bundle(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    raw_token: str,
    device_install_id: str | None = None,
    client_snapshot_token: str | None = None,
    location_id: str | None = None,
) -> MobileReadSyncBundleResponse:
    del raw_token
    current_device = _assert_device_not_revoked(
        session,
        user_id=current_user.id,
        device_install_id=device_install_id,
    )
    if current_device is not None:
        current_device.last_seen_at = _utc_now()
        session.commit()

    profile = resolve_sales_source_profile(settings)
    repo = resolve_analytics_repository(settings)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    if location_id:
        assert_location_id_permitted(scope, location_id)
    tenant_ctx = get_current_tenant_execution_context()
    tenant_key = tenant_ctx.cache_scope_key if tenant_ctx is not None else "ten_default_retail:wsp_default_main"

    analytics_overview = None
    metrics_overview = None
    resolved_snapshot_id: str | None = None
    if "analytics:view" in current_user.permissions:
        try:
            allowed_channels = resolve_sales_channels_for_scope(
                scope,
                settings=settings,
                source_namespace=profile.source_namespace,
                requested_location_id=location_id,
            )
            allowed_loc_ids = (
                scope.allowed_location_public_ids
                if (scope.enforced and not scope.has_all_access)
                else None
            )
            analytics_overview = repo.get_business_analytics(
                allowed_channels=allowed_channels,
                location_id=location_id,
                allowed_location_ids=allowed_loc_ids,
            )
            metrics_overview = execute_metric_query(
                repo,
                MetricQueryRequest(
                    grain="day",
                    filters=MetricQueryFilters(location_id=location_id),
                    compare_mode="previous_period",
                ),
                allowed_channels=allowed_channels,
                allowed_location_ids=allowed_loc_ids,
            )
            resolved_snapshot_id = metrics_overview.snapshot_id or analytics_overview.source_fingerprint
            if not (current_user.is_admin or "finance:view_cost" in current_user.permissions):
                for cm in ("total_cogs", "gross_profit", "gross_margin_pct", "cost_coverage_pct"):
                    metrics_overview.metrics.pop(cm, None)
        except Exception:
            # Valid branch roles without legacy channel mappings should still receive bootstrap/ops counters.
            analytics_overview = None
            metrics_overview = None

    data_mode_label = str(analytics_overview.data_mode) if analytics_overview is not None else str(profile.data_classification)
    alerts_summary = (
        _fast_alerts_summary(
            session,
            source_namespace=profile.source_namespace,
            data_classification=data_mode_label,
            current_user=current_user,
            scope=scope,
            location_id=location_id,
        )
        if "alerts:view" in current_user.permissions
        else None
    )
    decisions_summary = (
        _fast_decisions_summary(
            session,
            source_namespace=profile.source_namespace,
            active_snapshot_id=resolved_snapshot_id,
            scope=scope,
            location_id=location_id,
        )
        if "decisions:view" in current_user.permissions
        else None
    )

    forecast_highlight: MobileForecastHighlight | None = None
    if "forecasting:view" in current_user.permissions:
        if scope.enforced and not scope.has_all_access:
            forecast_highlight = MobileForecastHighlight(
                status="SCOPED_RESTRICTED",
                note_vi="Tài khoản giới hạn theo chi nhánh chỉ xem dự báo thuộc đơn vị được cấp quyền.",
            )
        else:
            fc_repo = ForecastRepository(settings=settings)
            fc_status = fc_repo.get_status()
            if fc_status.status == "READY":
                fc_latest = fc_repo.get_latest_forecast()
                points: list[dict[str, Any]] = [
                    {
                        "date": str(pt.date),
                        "predicted_revenue": float(pt.predicted_revenue),
                        "lower_bound": float(pt.lower_bound) if pt.lower_bound is not None else None,
                        "upper_bound": float(pt.upper_bound) if pt.upper_bound is not None else None,
                    }
                    for pt in fc_latest.predictions
                ]
                conf_level = next(
                    (pt.confidence_level for pt in fc_latest.predictions if pt.confidence_level is not None),
                    None,
                )
                wape_pct: float | None = None
                if fc_status.active_wape is not None:
                    raw_wape = float(fc_status.active_wape)
                    wape_pct = round(raw_wape * 100.0 if raw_wape <= 1.5 else raw_wape, 2)
                forecast_highlight = MobileForecastHighlight(
                    status="READY",
                    horizon_days=len(fc_latest.predictions),
                    confidence_level=conf_level,
                    champion_model_label=fc_status.active_model_name or fc_latest.model_display_name,
                    total_forecast_revenue=float(fc_latest.total_forecast_revenue),
                    validation_wape_pct=wape_pct,
                    forecast_start_date=str(fc_latest.forecast_start_date),
                    forecast_end_date=str(fc_latest.forecast_end_date),
                    points=points,
                )
            else:
                forecast_highlight = MobileForecastHighlight(
                    status=str(fc_status.status),
                    note_vi="Chưa có bản dự báo hoạt động cho phạm vi hiện tại.",
                )

    commerce_ops_summary: MobileCommerceOpsSummary | None = None
    if current_user.is_admin or "commerce_orders:view" in current_user.permissions:
        from app.modules.commerce.models import CommerceOrder, CommerceReturnRequest

        if not (scope.enforced and not scope.has_all_access and not scope.allowed_location_ids):
            ord_stmt = select(CommerceOrder.fulfillment_status, func.count(CommerceOrder.id)).where(
                CommerceOrder.source_namespace == profile.source_namespace,
                CommerceOrder.order_status.not_in(("COMPLETED", "CANCELLED", "EXPIRED")),
            )
            ret_stmt = select(func.count(CommerceReturnRequest.id)).where(
                CommerceReturnRequest.source_namespace == profile.source_namespace,
                CommerceReturnRequest.status == "REQUESTED",
            )
            if scope.enforced and not scope.has_all_access:
                ord_stmt = ord_stmt.where(CommerceOrder.fulfilling_location_id.in_(scope.allowed_location_ids))
                ret_stmt = ret_stmt.where(CommerceReturnRequest.location_id.in_(scope.allowed_location_ids))
            counts_map = {str(k): int(v) for k, v in session.execute(ord_stmt.group_by(CommerceOrder.fulfillment_status)).all()}
            commerce_ops_summary = MobileCommerceOpsSummary(
                awaiting_prep_count=counts_map.get("PREPARING", 0),
                ready_for_pickup_count=counts_map.get("READY_FOR_PICKUP", 0),
                pickup_overdue_count=counts_map.get("PICKUP_OVERDUE", 0),
                transfer_pending_count=counts_map.get("TRANSFER_PENDING", 0),
                pending_returns_qc_count=int(session.scalar(ret_stmt) or 0),
            )
        else:
            commerce_ops_summary = MobileCommerceOpsSummary()

    cskh_summary: MobileCskhSummary | None = None
    if current_user.is_admin or "cskh:use" in current_user.permissions:
        from app.modules.cskh.models import CskhConversation

        can_all_cskh = bool(
            (current_user.is_admin or "cskh:manage_all" in current_user.permissions)
            and scope.has_all_access
        )
        if can_all_cskh or scope.allowed_location_ids:
            c_stmt = select(CskhConversation).where(
                CskhConversation.source_namespace == profile.source_namespace,
                CskhConversation.ticket_status.not_in(("RESOLVED",)),
            )
            if not can_all_cskh:
                c_stmt = c_stmt.where(CskhConversation.location_id.in_(scope.allowed_location_ids))
            open_rows = list(session.scalars(c_stmt).all())
            cskh_summary = MobileCskhSummary(
                open_tickets_count=len(open_rows),
                unread_tickets_count=sum(1 for t in open_rows if int(t.staff_unread_count) > 0),
                unassigned_tickets_count=sum(1 for t in open_rows if t.location_id is None) if can_all_cskh else 0,
            )
        else:
            cskh_summary = MobileCskhSummary()

    token_seed = "|".join(
        [
            tenant_key,
            profile.source_namespace,
            str(current_user.role),
            str(scope.location_access_mode),
            ",".join(scope.allowed_location_public_ids),
            str(resolved_snapshot_id or "none"),
            str(location_id or "all"),
            str(alerts_summary.unread_count if alerts_summary else 0),
            str(decisions_summary.pending_approval_count if decisions_summary else 0),
            str(commerce_ops_summary.awaiting_prep_count if commerce_ops_summary else 0),
            str(commerce_ops_summary.ready_for_pickup_count if commerce_ops_summary else 0),
            str(cskh_summary.unread_tickets_count if cskh_summary else 0),
            str(forecast_highlight.status if forecast_highlight else "none"),
        ]
    )
    snapshot_token = hashlib.sha256(token_seed.encode("utf-8")).hexdigest()[:32]

    if client_snapshot_token and client_snapshot_token.strip() == snapshot_token:
        return MobileReadSyncBundleResponse(
            not_modified=True,
            snapshot_token=snapshot_token,
            synced_at=_utc_now(),
            cache_ttl_seconds=3600,
            read_only_offline_scope=True,
            tenant_context_key=tenant_key,
            source_namespace=profile.source_namespace,
            data_mode=analytics_overview.data_mode if analytics_overview is not None else profile.data_classification,
            metric_registry_version=METRIC_REGISTRY_VERSION,
            active_snapshot_id=resolved_snapshot_id,
            available_reports=list(_MOBILE_REPORT_CATALOG),
        )

    return MobileReadSyncBundleResponse(
        not_modified=False,
        snapshot_token=snapshot_token,
        synced_at=_utc_now(),
        cache_ttl_seconds=3600,
        read_only_offline_scope=True,
        tenant_context_key=tenant_key,
        source_namespace=profile.source_namespace,
        data_mode=analytics_overview.data_mode if analytics_overview is not None else profile.data_classification,
        metric_registry_version=METRIC_REGISTRY_VERSION,
        active_snapshot_id=resolved_snapshot_id,
        metrics_overview=metrics_overview,
        analytics_overview=analytics_overview,
        forecast_highlight=forecast_highlight,
        alerts_summary=alerts_summary,
        decisions_summary=decisions_summary,
        commerce_ops_summary=commerce_ops_summary,
        cskh_summary=cskh_summary,
        available_reports=list(_MOBILE_REPORT_CATALOG),
    )
