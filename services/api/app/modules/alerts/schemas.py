from __future__ import annotations

from datetime import date, datetime
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.auth.schemas import LocationAccessMode, UserRole

AlertSeverity = Literal["CRITICAL", "WARNING", "INFO"]
AlertLifecycleStatus = Literal["OPEN", "ACKNOWLEDGED", "RESOLVED"]
AlertRuleCapability = Literal["AVAILABLE", "AWAITING_SOURCE_MODULE"]
AlertTriageAction = Literal["ACKNOWLEDGE", "RESOLVE", "REOPEN"]
OperationalTaskPriority = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
OperationalTaskStatus = Literal["OPEN", "IN_PROGRESS", "RESOLVED"]
OperationalTaskEventType = Literal[
    "CREATED",
    "STATUS_CHANGED",
    "ASSIGNEE_CHANGED",
    "DUE_DATE_CHANGED",
    "PRIORITY_CHANGED",
    "NOTE_ADDED",
]
AlertChannelType = Literal["WEB_INBOX", "EMAIL_SMTP", "MOBILE_PUSH"]
AlertDeliveryStatus = Literal[
    "DELIVERED_IN_APP",
    "SKIPPED_NOT_OPTED_IN",
    "BLOCKED_PROVIDER_DISABLED",
    "BLOCKED_NO_DEVICE_TOKEN",
    "FAILED_TRANSPORT",
    "SENT_SMTP",
]
MobilePermissionState = Literal[
    "NOT_SUPPORTED_WEB_ONLY",
    "PERMISSION_NOT_GRANTED",
    "DEVICE_REGISTERED",
]

_EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s.]+\.[^@\s]{2,63}$")
_SAFE_INTERNAL_PATH_RE = re.compile(r"^/[a-zA-Z0-9/_?=&.%-]{0,240}$")


def _clean_single_line(raw: str) -> str:
    cleaned = " ".join(ch for ch in raw.strip().split() if ch)
    if any(ord(c) < 32 for c in cleaned):
        raise ValueError("Nội dung chứa ký tự điều khiển không hợp lệ.")
    return cleaned


def _clean_multiline(raw: str | None) -> str | None:
    if raw is None:
        return None
    if "\x00" in raw:
        raise ValueError("Nội dung chứa ký tự không hợp lệ.")
    cleaned = raw.strip()
    return cleaned if cleaned else None


class AlertRuleConfigItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_id: str
    rule_code: str
    name_vi: str
    description_vi: str
    source_domain: str
    source_domain_label_vi: str
    required_permission: str
    capability_status: AlertRuleCapability
    unavailable_reason_vi: str | None = None
    is_enabled: bool
    severity: AlertSeverity
    severity_label_vi: str
    threshold_value: float | None = None
    threshold_unit_label_vi: str | None = None
    dedupe_window_hours: int
    cooldown_minutes: int
    updated_by_username: str | None = None
    updated_at: datetime


class UpdateAlertRuleConfigRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_enabled: bool | None = None
    severity: AlertSeverity | None = None
    threshold_value: float | None = Field(default=None, ge=-1000.0, le=1_000_000.0)
    dedupe_window_hours: int | None = Field(default=None, ge=1, le=720)
    cooldown_minutes: int | None = Field(default=None, ge=0, le=10080)

    @model_validator(mode="after")
    def _ensure_non_empty_patch(self) -> "UpdateAlertRuleConfigRequest":
        if (
            self.is_enabled is None
            and self.severity is None
            and self.threshold_value is None
            and self.dedupe_window_hours is None
            and self.cooldown_minutes is None
        ):
            raise ValueError("Cần chỉ rõ ít nhất một thiết lập quy tắc muốn cập nhật.")
        return self


class AlertInboxItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alert_id: str
    rule_code: str
    rule_name_vi: str
    source_domain: str
    source_domain_label_vi: str
    severity: AlertSeverity
    severity_label_vi: str
    lifecycle_status: AlertLifecycleStatus
    lifecycle_label_vi: str
    signal_active: bool
    is_read: bool
    read_at: datetime | None = None
    is_snoozed: bool
    snoozed_until: datetime | None = None
    snooze_reason: str | None = None
    location_public_id: str | None = None
    location_name: str | None = None
    category_name: str | None = None
    product_public_id: str | None = None
    headline_vi: str
    summary_vi: str
    source_ref_type: str
    source_ref_id: str | None = None
    source_link_path: str
    source_link_label_vi: str
    evidence: dict[str, Any] = Field(default_factory=dict)
    occurrence_count: int
    first_seen_at: datetime
    last_seen_at: datetime
    acknowledged_by_username: str | None = None
    acknowledged_at: datetime | None = None
    acknowledge_note: str | None = None
    resolved_by_username: str | None = None
    resolved_at: datetime | None = None
    resolution_note: str | None = None
    linked_tasks_count: int = 0
    open_tasks_count: int = 0


class AlertInboxSummaryResponse(BaseModel):
    """Compact header & dashboard notification summary with accurate RBAC/location-scoped unread count."""

    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    data_classification: str
    unread_count: int = Field(ge=0)
    unread_critical_count: int = Field(default=0, ge=0)
    unread_warning_count: int = Field(default=0, ge=0)
    unread_info_count: int = Field(default=0, ge=0)
    active_open_count: int = Field(ge=0)
    acknowledged_count: int = Field(ge=0)
    unresolved_count: int = Field(default=0, ge=0)
    read_but_unresolved_count: int = Field(default=0, ge=0)
    snoozed_count: int = Field(ge=0)
    assigned_open_tasks_count: int = Field(ge=0)
    overdue_tasks_count: int = Field(ge=0)
    highest_unread_severity: AlertSeverity | None = None
    latest_unread_alert_id: str | None = None
    latest_unread_alert_at: datetime | None = None
    items: list[AlertInboxItem]
    generated_at: datetime


class NavigationAlertsCounts(BaseModel):
    """Strictly separated alert unread, unresolved, and severity pulse counters."""

    model_config = ConfigDict(extra="forbid")

    can_view: bool = False
    unread_count: int = Field(default=0, ge=0)
    unread_critical_count: int = Field(default=0, ge=0)
    unread_warning_count: int = Field(default=0, ge=0)
    unread_info_count: int = Field(default=0, ge=0)
    active_open_count: int = Field(default=0, ge=0)
    acknowledged_count: int = Field(default=0, ge=0)
    unresolved_count: int = Field(default=0, ge=0)
    read_but_unresolved_count: int = Field(default=0, ge=0)
    assigned_open_tasks_count: int = Field(default=0, ge=0)
    overdue_tasks_count: int = Field(default=0, ge=0)
    highest_unread_severity: AlertSeverity | None = None
    latest_unread_alert_id: str | None = None
    latest_unread_alert_at: datetime | None = None
    stockout_open_count: int = Field(default=0, ge=0)
    surge_open_count: int = Field(default=0, ge=0)


class NavigationPolicyItem(BaseModel):
    """A directive this account still has to confirm."""

    model_config = ConfigDict(extra="forbid")

    directive_id: str
    title: str
    priority: Literal["URGENT", "IMPORTANT", "ROUTINE"]
    issued_at: datetime


class NavigationPoliciesCounts(BaseModel):
    """Directives from head office that wait for this account's confirmation."""

    model_config = ConfigDict(extra="forbid")

    can_view: bool = False
    unconfirmed_count: int = Field(default=0, ge=0)
    newest: list[NavigationPolicyItem] = Field(default_factory=list)


class NavigationMessagesCounts(BaseModel):
    """Per-user unread internal messaging counts (own sent messages never counted)."""

    model_config = ConfigDict(extra="forbid")

    can_use: bool = False
    unread_messages_count: int = Field(default=0, ge=0)
    unread_conversations_count: int = Field(default=0, ge=0)
    unacked_announcements_count: int = Field(default=0, ge=0)
    latest_event_id: int = Field(default=0, ge=0)


class NavigationDecisionsCounts(BaseModel):
    """Pending decision governance approvals separated from inbox alerts."""

    model_config = ConfigDict(extra="forbid")

    can_view: bool = False
    can_approve: bool = False
    pending_proposals_count: int = Field(default=0, ge=0)
    pending_plans_count: int = Field(default=0, ge=0)


class NavigationBranchOpsCounts(BaseModel):
    """Pending branch operational reviews and approvals scoped to user permissions & locations."""

    model_config = ConfigDict(extra="forbid")

    can_view: bool = False
    can_review_closings: bool = False
    can_approve_requests: bool = False
    pending_closings_count: int = Field(default=0, ge=0)
    discrepancy_closings_count: int = Field(default=0, ge=0)
    pending_requests_count: int = Field(default=0, ge=0)
    total_pending_count: int = Field(default=0, ge=0)


class NavigationWebsiteAdminCounts(BaseModel):
    """Actionable website admin, CSKH, payment reconciliation, and order queues (branch-scoped)."""

    model_config = ConfigDict(extra="forbid")

    can_view: bool = False
    can_cskh: bool = False
    can_reconcile: bool = False
    can_fulfill: bool = False
    cskh_unread_messages_count: int = Field(default=0, ge=0)
    cskh_unread_tickets_count: int = Field(default=0, ge=0)
    pending_bank_transfers_count: int = Field(default=0, ge=0)
    pending_orders_count: int = Field(default=0, ge=0)
    missing_image_published_count: int = Field(default=0, ge=0)
    total_actionable_count: int = Field(default=0, ge=0)
    latest_cskh_event_id: int = Field(default=0, ge=0)


class NavigationNotificationSummaryResponse(BaseModel):
    """Single aggregated per-user navigation summary eliminating N+1 sidebar polling."""

    model_config = ConfigDict(extra="forbid")

    user_id: int
    source_namespace: str
    alerts: NavigationAlertsCounts
    messages: NavigationMessagesCounts
    policies: NavigationPoliciesCounts = Field(default_factory=NavigationPoliciesCounts)
    decisions: NavigationDecisionsCounts
    branch_ops: NavigationBranchOpsCounts
    website_admin: NavigationWebsiteAdminCounts
    generated_at: datetime


class MarkAlertReadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_read: bool = True


class MarkAllAlertsReadResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    marked_count: int = Field(ge=0)
    unread_count_after: int = Field(ge=0)


class SnoozeAlertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snooze_minutes: int = Field(ge=0, le=43200)
    reason: str | None = Field(default=None, max_length=240)

    @field_validator("reason")
    @classmethod
    def _clean_reason(cls, val: str | None) -> str | None:
        if val is None:
            return None
        cleaned = _clean_single_line(val)
        return cleaned if cleaned else None


class TriageAlertRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: AlertTriageAction
    note: str | None = Field(default=None, max_length=500)

    @field_validator("note")
    @classmethod
    def _clean_note(cls, val: str | None) -> str | None:
        if val is None:
            return None
        cleaned = _clean_single_line(val)
        return cleaned if cleaned else None


class TriggerAlertEvaluationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idempotency_key: str | None = Field(default=None, max_length=120)


class AlertEvaluationSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    evaluated_rules_count: int = Field(ge=0)
    skipped_unbuilt_rules_count: int = Field(ge=0)
    active_signals_found: int = Field(ge=0)
    created_events_count: int = Field(ge=0)
    deduplicated_existing_count: int = Field(ge=0)
    suppressed_cooldown_count: int = Field(ge=0)
    evaluated_at: datetime


class AssignableUserOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: int
    username: str
    display_name: str
    role: UserRole
    location_access_mode: LocationAccessMode


class OperationalTaskEventItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    event_type: OperationalTaskEventType
    event_label_vi: str
    from_status: OperationalTaskStatus | None = None
    to_status: OperationalTaskStatus | None = None
    note: str | None = None
    actor_username: str | None = None
    actor_display_name: str | None = None
    created_at: datetime


class OperationalTaskItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: str
    alert_id: str | None = None
    alert_headline_vi: str | None = None
    alert_lifecycle_status: AlertLifecycleStatus | None = None
    location_public_id: str | None = None
    location_name: str | None = None
    title: str
    description: str | None = None
    priority: OperationalTaskPriority
    priority_label_vi: str
    status: OperationalTaskStatus
    status_label_vi: str
    is_overdue: bool
    source_module: str
    source_ref_id: str | None = None
    source_link_path: str
    source_link_label_vi: str
    assignee_user_id: int | None = None
    assignee_username: str | None = None
    assignee_display_name: str | None = None
    due_date: date | None = None
    resolution_note: str | None = None
    created_by_username: str | None = None
    resolved_by_username: str | None = None
    resolved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    events: list[OperationalTaskEventItem] = Field(default_factory=list)


class OperationalTaskListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    total_open_count: int = Field(ge=0)
    total_in_progress_count: int = Field(ge=0)
    total_resolved_count: int = Field(ge=0)
    overdue_count: int = Field(ge=0)
    items: list[OperationalTaskItem]


class CreateOperationalTaskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    priority: OperationalTaskPriority = "HIGH"
    assignee_user_id: int | None = Field(default=None, ge=1)
    due_date: date | None = None
    location_public_id: str | None = Field(default=None, max_length=36)
    alert_id: str | None = Field(default=None, max_length=32)
    source_module: str | None = Field(default=None, max_length=40)
    source_ref_id: str | None = Field(default=None, max_length=96)
    source_link_path: str | None = Field(default=None, max_length=255)
    source_link_label_vi: str | None = Field(default=None, max_length=120)

    @field_validator("title")
    @classmethod
    def _clean_title(cls, val: str) -> str:
        cleaned = _clean_single_line(val)
        if len(cleaned) < 3:
            raise ValueError("Tiêu đề công việc cần tối thiểu 3 ký tự.")
        return cleaned

    @field_validator("description")
    @classmethod
    def _clean_desc(cls, val: str | None) -> str | None:
        return _clean_multiline(val)

    @field_validator("source_link_path")
    @classmethod
    def _validate_link_path(cls, val: str | None) -> str | None:
        if val is None:
            return None
        trimmed = val.strip()
        if not trimmed:
            return None
        if trimmed.startswith("//") or ".." in trimmed or not _SAFE_INTERNAL_PATH_RE.fullmatch(trimmed):
            raise ValueError("Đường dẫn liên kết nguồn phải là đường dẫn nội bộ hợp lệ.")
        return trimmed


class UpdateOperationalTaskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    priority: OperationalTaskPriority | None = None
    status: OperationalTaskStatus | None = None
    assignee_user_id: int | None = Field(default=None, ge=0)
    due_date: date | None = None
    clear_due_date: bool = False
    note: str | None = Field(default=None, max_length=500)

    @field_validator("title")
    @classmethod
    def _clean_opt_title(cls, val: str | None) -> str | None:
        if val is None:
            return None
        cleaned = _clean_single_line(val)
        if len(cleaned) < 3:
            raise ValueError("Tiêu đề công việc cần tối thiểu 3 ký tự.")
        return cleaned

    @field_validator("description")
    @classmethod
    def _clean_opt_desc(cls, val: str | None) -> str | None:
        return _clean_multiline(val)

    @field_validator("note")
    @classmethod
    def _clean_opt_note(cls, val: str | None) -> str | None:
        if val is None:
            return None
        cleaned = _clean_single_line(val)
        return cleaned if cleaned else None


class AddOperationalTaskNoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str = Field(min_length=2, max_length=800)

    @field_validator("note")
    @classmethod
    def _clean_note(cls, val: str) -> str:
        cleaned = _clean_single_line(val)
        if len(cleaned) < 2:
            raise ValueError("Nội dung ghi chú cần tối thiểu 2 ký tự.")
        return cleaned


class AlertChannelReadinessSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    web_inbox_ready: bool = True
    web_inbox_status_vi: str
    email_provider_configured: bool
    email_delivery_enabled: bool
    email_status_vi: str
    mobile_push_supported: bool = False
    mobile_status_vi: str


class AlertChannelPreferencePublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preference_id: str
    web_in_app_enabled: bool
    email_enabled: bool
    email_address: str | None = None
    email_min_severity: AlertSeverity
    email_consent_granted_at: datetime | None = None
    mobile_push_enabled: bool
    mobile_min_severity: AlertSeverity
    mobile_permission_state: MobilePermissionState
    updated_at: datetime


class UpdateAlertChannelPreferenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email_enabled: bool | None = None
    email_address: str | None = Field(default=None, max_length=160)
    email_min_severity: AlertSeverity | None = None
    mobile_push_enabled: bool | None = None
    mobile_min_severity: AlertSeverity | None = None

    @field_validator("email_address")
    @classmethod
    def _validate_email(cls, val: str | None) -> str | None:
        if val is None:
            return None
        cleaned = val.strip().lower()
        if not cleaned:
            return None
        if not _EMAIL_RE.fullmatch(cleaned):
            raise ValueError("Địa chỉ thư điện tử nhận cảnh báo không hợp lệ.")
        return cleaned


class ChannelDispatchCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    channel: AlertChannelType
    alert_id: str | None = Field(default=None, max_length=32)


class AlertChannelDeliveryLogItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    delivery_id: str
    alert_id: str | None = None
    channel: AlertChannelType
    channel_label_vi: str
    delivery_status: AlertDeliveryStatus
    delivery_status_label_vi: str
    recipient_redacted: str | None = None
    reason_code: str | None = None
    reason_vi: str
    created_at: datetime


class AlertsWorkspaceCounts(BaseModel):
    model_config = ConfigDict(extra="forbid")

    unread_count: int = Field(ge=0)
    open_alerts_count: int = Field(ge=0)
    acknowledged_alerts_count: int = Field(ge=0)
    resolved_alerts_count: int = Field(ge=0)
    snoozed_alerts_count: int = Field(ge=0)
    open_tasks_count: int = Field(ge=0)
    in_progress_tasks_count: int = Field(ge=0)
    resolved_tasks_count: int = Field(ge=0)
    overdue_tasks_count: int = Field(ge=0)
    assigned_to_me_open_count: int = Field(ge=0)


class AlertsWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    data_classification: str
    counts: AlertsWorkspaceCounts
    alerts: list[AlertInboxItem]
    tasks: list[OperationalTaskItem]
    rules: list[AlertRuleConfigItem]
    assignable_users: list[AssignableUserOption]
    channel_preferences: AlertChannelPreferencePublic
    channel_readiness: AlertChannelReadinessSummary
    delivery_logs: list[AlertChannelDeliveryLogItem]
    generated_at: datetime
