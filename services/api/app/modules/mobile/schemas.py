"""Pydantic schemas for the shared Mobile API contract (/api/v1/mobile/*) (MOBILE-54)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.data_pipeline.schemas import DataClassification
from app.modules.alerts.schemas import AlertInboxSummaryResponse, AlertSeverity
from app.modules.analytics.schemas import (
    BusinessAnalyticsResponse,
    DateRange,
)
from app.modules.auth.schemas import AuthUserPublic
from app.modules.metrics.schemas import MetricQueryResponse
from app.modules.recommendations.decision_schemas import DecisionOverviewSummaryResponse

MobilePlatform = Literal["IOS", "ANDROID", "EXPO_WEB_PREVIEW"]
MobileBiometricType = Literal["NONE", "FACE_ID", "TOUCH_ID", "BIOMETRICS"]
MobileDeviceStatus = Literal["ACTIVE", "REVOKED"]
MobilePushProvider = Literal["EXPO_PUSH", "FCM", "APNS", "NONE"]
MobilePushPermissionStatus = Literal["NOT_DETERMINED", "DENIED", "GRANTED"]
MobilePushDeliveryStatus = Literal[
    "BLOCKED_PROVIDER_UNCONFIGURED",
    "BLOCKED_PERMISSION_DENIED",
    "BLOCKED_DEVICE_REVOKED",
    "BLOCKED_NO_ACTIVE_SUBSCRIPTION",
    "SENT_LIVE",
]


class MobileDeepLinkRouteSpec(BaseModel):
    route_key: str
    url_pattern: str
    required_permission: str
    label_vi: str


class MobileOfflineCachePolicy(BaseModel):
    read_first_enabled: bool = True
    max_stale_minutes: int = 60
    allow_offline_writes: bool = False
    clear_cache_on_logout_or_401: bool = True
    clear_cache_on_tenant_switch: bool = True
    cache_secrets_allowed: bool = False


class MobileBiometricPolicy(BaseModel):
    local_unlock_only: bool = True
    requires_live_server_session_check: bool = True
    bypasses_revocation: bool = False
    policy_note_vi: str


class MobilePushProviderSummary(BaseModel):
    provider_status: Literal["UNCONFIGURED", "CONFIGURED"]
    configured_providers: list[MobilePushProvider] = Field(default_factory=list)
    live_push_delivery_enabled: bool = False
    honest_note_vi: str


class MobileCompatibilityResponse(BaseModel):
    api_contract_version: str = "v1"
    server_app_version: str
    min_supported_mobile_app_version: str = "1.0.0"
    recommended_mobile_app_version: str = "1.0.0"
    shared_backend_single_origin: bool = True
    supported_deep_link_schemes: list[str]
    deep_link_routes: list[MobileDeepLinkRouteSpec]
    push_provider: MobilePushProviderSummary
    offline_cache_policy: MobileOfflineCachePolicy
    biometric_policy: MobileBiometricPolicy
    checked_at: datetime


class MobilePushSubscriptionItem(BaseModel):
    public_id: str
    provider: MobilePushProvider
    permission_status: MobilePushPermissionStatus
    has_registered_token: bool
    token_fingerprint_masked: str | None = None
    min_severity: AlertSeverity
    is_enabled: bool
    last_registered_at: datetime | None = None
    revoked_at: datetime | None = None


class MobileDeviceItem(BaseModel):
    public_id: str
    device_install_id: str
    platform: MobilePlatform
    device_name: str
    os_version: str
    app_version: str
    contract_version: str
    biometric_unlock_enabled: bool
    biometric_type: MobileBiometricType
    status: MobileDeviceStatus
    is_current_session_device: bool = False
    linked_session_active: bool = False
    last_seen_at: datetime
    revoked_at: datetime | None = None
    revoked_reason: str | None = None
    push_subscription: MobilePushSubscriptionItem | None = None


class MobilePushDispatchLogItem(BaseModel):
    public_id: str
    device_public_id: str | None = None
    provider: MobilePushProvider
    external_provider_configured: bool
    delivery_status: MobilePushDeliveryStatus
    deep_link_url: str
    title_vi: str
    recipient_fingerprint_masked: str | None = None
    reason_code: str
    reason_vi: str
    created_at: datetime


class MobileDevicesWorkspaceResponse(BaseModel):
    devices: list[MobileDeviceItem]
    push_provider: MobilePushProviderSummary
    recent_dispatch_logs: list[MobilePushDispatchLogItem]
    biometric_policy: MobileBiometricPolicy


class RegisterMobileDeviceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_install_id: str = Field(min_length=8, max_length=80, pattern=r"^[A-Za-z0-9._-]{8,80}$")
    platform: MobilePlatform
    device_name: str = Field(min_length=2, max_length=120)
    os_version: str = Field(min_length=1, max_length=48)
    app_version: str = Field(min_length=1, max_length=32)
    contract_version: str = Field(default="v1", min_length=2, max_length=16)
    biometric_unlock_enabled: bool = False
    biometric_type: MobileBiometricType = "NONE"


class RevokeMobileDeviceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(
        default="Người dùng thu hồi quyền truy cập của thiết bị di động.",
        min_length=3,
        max_length=240,
    )


class UpsertMobilePushSubscriptionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: MobilePushProvider = "EXPO_PUSH"
    permission_status: MobilePushPermissionStatus
    push_token: str | None = Field(default=None, min_length=10, max_length=512)
    min_severity: AlertSeverity = "CRITICAL"
    is_enabled: bool = False


class TestMobilePushDispatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_id: str | None = Field(default=None, pattern=r"^mdev_[0-9a-f]{12,24}$")
    title_vi: str = Field(
        default="Kiểm tra luồng cảnh báo bán lẻ trên di động",
        min_length=3,
        max_length=160,
    )
    deep_link_url: str = Field(
        default="retaildecision://alerts",
        min_length=12,
        max_length=240,
    )


class TestMobilePushDispatchResponse(BaseModel):
    sent_live: bool
    external_provider_configured: bool
    delivery_status: MobilePushDeliveryStatus
    deep_link_url: str
    reason_code: str
    reason_vi: str
    log_item: MobilePushDispatchLogItem


class MobileTenantSummary(BaseModel):
    tenant_public_id: str
    tenant_name: str
    workspace_public_id: str
    workspace_name: str
    cache_scope_key: str


class MobileBootstrapResponse(BaseModel):
    session_verified_live: bool = True
    verified_at: datetime
    user: AuthUserPublic
    tenant: MobileTenantSummary | None = None
    source_namespace: str
    data_mode: DataClassification
    metric_registry_version: str
    active_snapshot_id: str | None = None
    active_date_range: DateRange | None = None
    unread_alerts_count: int = 0
    pending_decisions_count: int = 0
    active_devices_count: int = 0
    current_device: MobileDeviceItem | None = None
    compatibility: MobileCompatibilityResponse


class MobileForecastHighlight(BaseModel):
    status: str
    horizon_days: int | None = None
    confidence_level: float | None = None
    champion_model_label: str | None = None
    total_forecast_revenue: float | None = None
    validation_wape_pct: float | None = None
    forecast_start_date: str | None = None
    forecast_end_date: str | None = None
    points: list[dict[str, object]] = Field(default_factory=list)
    note_vi: str | None = None


class MobileReportCatalogItem(BaseModel):
    report_type: str
    title_vi: str
    description_vi: str


class MobileCommerceOpsSummary(BaseModel):
    awaiting_prep_count: int = 0
    ready_for_pickup_count: int = 0
    pickup_overdue_count: int = 0
    transfer_pending_count: int = 0
    pending_returns_qc_count: int = 0


class MobileCskhSummary(BaseModel):
    open_tickets_count: int = 0
    unread_tickets_count: int = 0
    unassigned_tickets_count: int = 0


class MobileReadSyncBundleResponse(BaseModel):
    not_modified: bool = False
    snapshot_token: str
    synced_at: datetime
    cache_ttl_seconds: int = 3600
    read_only_offline_scope: bool = True
    tenant_context_key: str
    source_namespace: str
    data_mode: DataClassification
    metric_registry_version: str
    active_snapshot_id: str | None = None
    metrics_overview: MetricQueryResponse | None = None
    analytics_overview: BusinessAnalyticsResponse | None = None
    forecast_highlight: MobileForecastHighlight | None = None
    alerts_summary: AlertInboxSummaryResponse | None = None
    decisions_summary: DecisionOverviewSummaryResponse | None = None
    commerce_ops_summary: MobileCommerceOpsSummary | None = None
    cskh_summary: MobileCskhSummary | None = None
    available_reports: list[MobileReportCatalogItem] = Field(default_factory=list)
