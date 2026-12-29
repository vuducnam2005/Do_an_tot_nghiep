"""Pydantic schemas for /api/v1/branch-ops/* endpoints (V5-P3)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.auth.schemas import (
    AssignedLocationSummary,
    AuthUserSummary,
    MAX_PASSWORD_LENGTH,
    MIN_NEW_PASSWORD_LENGTH,
    normalize_display_name,
    normalize_username,
)

DailyClosingStatus = Literal["DRAFT", "SUBMITTED", "VERIFIED", "DISCREPANCY_FLAGGED"]
TodayClosingBoardStatus = Literal[
    "NOT_SUBMITTED",
    "DRAFT",
    "SUBMITTED",
    "VERIFIED",
    "DISCREPANCY_FLAGGED",
]
BranchRequestType = Literal[
    "REPLENISHMENT_REQUEST",
    "STOCK_TRANSFER_REQUEST",
    "LOCAL_PRICE_CHANGE",
    "STAFF_ACCOUNT_REQUEST",
    "EXPIRY_DAMAGE_HANDLING",
]
BranchRequestStatus = Literal["PENDING_APPROVAL", "APPROVED", "REJECTED", "CANCELLED"]
BranchRequestPriority = Literal["LOW", "MEDIUM", "HIGH", "URGENT"]
BranchRequestExecutionStatus = Literal[
    "NOT_APPLICABLE",
    "PENDING_EXECUTION",
    "IN_PROGRESS",
    "COMPLETED",
    "VERIFIED_OUTCOME",
]
ClosingReconciliationScope = Literal[
    "REVENUE_DECLARATION_ONLY",
    "POS_PAYMENT_BREAKDOWN_REFERENCE",
]


def _clean_text(value: str, *, field_label: str, min_len: int, max_len: int) -> str:
    if "\x00" in value or any(ord(ch) < 32 and ch not in ("\n", "\r", "\t") for ch in value):
        raise ValueError(f"{field_label} chứa ký tự không hợp lệ.")
    cleaned = " ".join(value.strip().split())
    if len(cleaned) < min_len:
        raise ValueError(f"{field_label} cần tối thiểu {min_len} ký tự.")
    if len(cleaned) > max_len:
        raise ValueError(f"{field_label} không được vượt quá {max_len} ký tự.")
    return cleaned


class BranchDailyClosingPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str = Field(min_length=4, max_length=40)
    closing_date: date


class BranchDailyClosingPreviewResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_code: str
    location_name: str
    closing_date: date
    system_orders_count: int = Field(ge=0)
    system_gross_revenue_vnd: str
    system_returns_amount_vnd: str
    system_net_revenue_vnd: str
    system_cogs_vnd: str | None = None
    system_gross_profit_vnd: str | None = None
    cost_coverage_pct: float = Field(ge=0, le=100)
    reconciliation_scope: ClosingReconciliationScope = "REVENUE_DECLARATION_ONLY"
    reconciliation_scope_note_vi: str = (
        "Phạm vi chốt doanh thu và khai báo thực thu (chưa bao gồm sổ quỹ tiền mặt đầu ca, thu chi lẻ hoặc nộp quỹ)."
    )
    pos_cash_revenue_vnd: str | None = None
    pos_non_cash_revenue_vnd: str | None = None
    pos_unpaid_revenue_vnd: str = "0"  # sold that day, not paid at the counter
    debt_returns_vnd: str = "0"  # goods of unpaid sales brought back without a refund
    debt_collected_cash_vnd: str = "0"
    debt_collected_non_cash_vnd: str = "0"
    expected_receipts_vnd: str
    pos_orders_count: int = Field(default=0, ge=0)
    imported_orders_count: int = Field(default=0, ge=0)
    existing_closing_id: str | None = None
    existing_status: DailyClosingStatus | None = None


class UpsertBranchDailyClosingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str = Field(min_length=4, max_length=40)
    closing_date: date
    declared_cash_vnd: Decimal = Field(ge=0, le=Decimal("999999999999999"))
    declared_transfer_vnd: Decimal = Field(ge=0, le=Decimal("999999999999999"))
    variance_note: str | None = Field(default=None, max_length=500)
    operational_notes: str | None = Field(default=None, max_length=2000)
    submit_now: bool = True

    @field_validator("variance_note")
    @classmethod
    def _clean_var_note(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _clean_text(value, field_label="Ghi chú chênh lệch", min_len=1, max_len=500)

    @field_validator("operational_notes")
    @classmethod
    def _clean_ops_note(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _clean_text(value, field_label="Ghi chú vận hành", min_len=1, max_len=2000)


class ReviewBranchDailyClosingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["VERIFIED", "DISCREPANCY_FLAGGED"]
    review_note: str | None = Field(default=None, max_length=500)

    @field_validator("review_note")
    @classmethod
    def _clean_review_note(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _clean_text(value, field_label="Ghi chú đối soát", min_len=1, max_len=500)

    @model_validator(mode="after")
    def _require_note_on_flag(self) -> ReviewBranchDailyClosingRequest:
        if self.decision == "DISCREPANCY_FLAGGED" and (
            not self.review_note or len(self.review_note) < 3
        ):
            raise ValueError("Vui lòng nhập lý do đối soát (tối thiểu 3 ký tự) khi gắn cờ chênh lệch.")
        return self


class BranchDailyClosingEventItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    event_type: str
    from_status: str | None = None
    to_status: str
    revision_number: int = Field(ge=1)
    declared_cash_vnd: str
    declared_transfer_vnd: str
    variance_vnd: str
    note: str | None = None
    actor_display_name: str | None = None
    created_at: datetime


class BranchDailyClosingItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    closing_id: str
    location_id: str
    location_code: str
    location_name: str
    closing_date: date
    status: DailyClosingStatus
    system_orders_count: int = Field(ge=0)
    system_gross_revenue_vnd: str
    system_returns_amount_vnd: str
    system_net_revenue_vnd: str
    system_cogs_vnd: str | None = None
    system_gross_profit_vnd: str | None = None
    cost_coverage_pct: float = Field(ge=0, le=100)
    reconciliation_scope: ClosingReconciliationScope = "REVENUE_DECLARATION_ONLY"
    reconciliation_scope_note_vi: str = (
        "Phạm vi chốt doanh thu và khai báo thực thu (chưa bao gồm đối soát tồn két quỹ tiền mặt đầy đủ)."
    )
    pos_cash_revenue_vnd: str | None = None
    pos_non_cash_revenue_vnd: str | None = None
    pos_unpaid_revenue_vnd: str = "0"  # sold that day, not paid at the counter
    debt_returns_vnd: str = "0"  # goods of unpaid sales brought back without a refund
    debt_collected_cash_vnd: str = "0"
    debt_collected_non_cash_vnd: str = "0"
    expected_receipts_vnd: str
    pos_orders_count: int = Field(default=0, ge=0)
    imported_orders_count: int = Field(default=0, ge=0)
    revision_number: int = Field(default=1, ge=1)
    declared_cash_vnd: str
    declared_transfer_vnd: str
    variance_vnd: str
    variance_note: str | None = None
    operational_notes: str | None = None
    submitted_by_username: str | None = None
    submitted_by_display_name: str | None = None
    submitted_at: datetime | None = None
    reviewed_by_username: str | None = None
    reviewed_by_display_name: str | None = None
    reviewed_at: datetime | None = None
    review_note: str | None = None
    cost_visibility: Literal["VISIBLE", "RESTRICTED"] = "VISIBLE"
    events: list[BranchDailyClosingEventItem] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class BranchTodayClosingStatusItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_code: str
    location_name: str
    closing_date: date
    closing_id: str | None = None
    status: TodayClosingBoardStatus
    system_net_revenue_vnd: str
    variance_vnd: str | None = None


class BranchDailyClosingListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[BranchDailyClosingItem]
    total: int = Field(ge=0)
    today_date: date
    today_board: list[BranchTodayClosingStatusItem]


class CreateBranchRequestPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str = Field(min_length=4, max_length=40)
    request_type: BranchRequestType
    title: str = Field(min_length=3, max_length=160)
    reason_vi: str = Field(min_length=5, max_length=1500)
    payload: dict[str, Any] = Field(default_factory=dict)
    estimated_value_vnd: Decimal | None = Field(default=None, ge=0, le=Decimal("999999999999999"))
    priority_level: BranchRequestPriority = "MEDIUM"
    product_id: str | None = Field(default=None, max_length=128)
    lot_id: str | None = Field(default=None, max_length=40)
    assigned_to_user_id: int | None = Field(default=None, ge=1)
    evidence_summary: dict[str, Any] | None = None
    attachment_ids: list[str] = Field(default_factory=list, max_length=5)
    source_message_id: str | None = Field(default=None, max_length=32)
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=64)

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        return _clean_text(value, field_label="Tiêu đề đề xuất", min_len=3, max_len=160)

    @field_validator("reason_vi")
    @classmethod
    def _clean_reason(cls, value: str) -> str:
        return _clean_text(value, field_label="Lý do đề xuất", min_len=5, max_len=1500)


class DecideBranchRequestPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["APPROVED", "REJECTED"]
    decision_note: str | None = Field(default=None, max_length=500)

    @field_validator("decision_note")
    @classmethod
    def _clean_note(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _clean_text(value, field_label="Ghi chú phê duyệt", min_len=1, max_len=500)

    @model_validator(mode="after")
    def _require_note_on_reject(self) -> DecideBranchRequestPayload:
        if self.decision == "REJECTED" and (
            not self.decision_note or len(self.decision_note) < 3
        ):
            raise ValueError("Vui lòng nhập lý do từ chối (tối thiểu 3 ký tự).")
        return self


class UpdateBranchRequestExecutionPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    execution_status: Literal["IN_PROGRESS", "COMPLETED", "VERIFIED_OUTCOME"]
    execution_note: str | None = Field(default=None, max_length=500)
    execution_doc_ref: str | None = Field(default=None, max_length=64)

    @field_validator("execution_note")
    @classmethod
    def _clean_exec_note(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _clean_text(value, field_label="Ghi chú thực hiện", min_len=1, max_len=500)


class BranchOperationalRequestItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str
    location_id: str
    location_code: str
    location_name: str
    request_type: BranchRequestType
    status: BranchRequestStatus
    priority_level: BranchRequestPriority = "MEDIUM"
    title: str
    reason_vi: str
    payload: dict[str, Any]
    estimated_value_vnd: str | None = None
    requested_by_username: str | None = None
    requested_by_display_name: str | None = None
    decided_by_username: str | None = None
    decided_by_display_name: str | None = None
    decision_note: str | None = None
    decided_at: datetime | None = None
    linked_artifact_type: str | None = None
    linked_artifact_id: str | None = None
    assigned_to_display_name: str | None = None
    evidence_summary: dict[str, Any] | None = None
    attachment_ids: list[str] = Field(default_factory=list)
    source_message_id: str | None = None
    execution_status: BranchRequestExecutionStatus = "NOT_APPLICABLE"
    execution_note: str | None = None
    execution_doc_ref: str | None = None
    executed_by_display_name: str | None = None
    executed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class BranchOperationalRequestListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[BranchOperationalRequestItem]
    total: int = Field(ge=0)
    pending_count: int = Field(ge=0)
    approved_count: int = Field(ge=0)
    rejected_count: int = Field(ge=0)


class CreateBranchStaffRequest(BaseModel):
    """Payload for branch_manager provisioning a branch_staff account strictly in their own branch."""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=64)
    display_name: str = Field(min_length=1, max_length=120)
    temporary_password: str = Field(
        min_length=MIN_NEW_PASSWORD_LENGTH,
        max_length=MAX_PASSWORD_LENGTH,
    )
    location_id: str = Field(min_length=4, max_length=40)
    role: str = Field(default="branch_staff", max_length=32)

    @field_validator("username")
    @classmethod
    def _normalize_uname(cls, value: str) -> str:
        return normalize_username(value)

    @field_validator("display_name")
    @classmethod
    def _normalize_dname(cls, value: str) -> str:
        return normalize_display_name(value)

    @field_validator("temporary_password")
    @classmethod
    def _validate_pw(cls, value: str) -> str:
        if "\x00" in value or not value.strip():
            raise ValueError("Mật khẩu tạm không hợp lệ.")
        return value


class UpdateBranchStaffRequest(BaseModel):
    """Payload for branch_manager managing a branch_staff account within their own branch."""

    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    is_active: bool | None = None
    revoke_sessions: bool = False
    role: str | None = Field(default=None, max_length=32)
    location_id: str | None = Field(default=None, max_length=40)

    @field_validator("display_name")
    @classmethod
    def _normalize_dname(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return normalize_display_name(value)

    @model_validator(mode="after")
    def _require_any_change(self) -> UpdateBranchStaffRequest:
        if (
            self.display_name is None
            and self.is_active is None
            and not self.revoke_sessions
            and self.role is None
            and self.location_id is None
        ):
            raise ValueError("Cần cung cấp ít nhất một thay đổi cho tài khoản nhân viên.")
        return self


class BranchStaffListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[AuthUserSummary]
    total: int = Field(ge=0)
    allowed_locations: list[AssignedLocationSummary]


class ManagerActionQueueItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str
    category: Literal[
        "CLOSING_MISSING",
        "CLOSING_DISCREPANCY",
        "REQUEST_PENDING",
        "REQUEST_REJECTED",
        "REQUEST_EXECUTION",
        "LOW_STOCK",
        "EXPIRY_ALERT",
        "TASK_ASSIGNED",
        "UNREAD_MESSAGE",
        "ANNOUNCEMENT_ACK",
    ]
    severity: Literal["CRITICAL", "HIGH", "MEDIUM", "INFO"]
    title: str
    detail_vi: str
    location_name: str | None = None
    due_label_vi: str | None = None
    status_label_vi: str
    target_href: str


class StoreAttentionSummaryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_code: str
    location_name: str
    today_closing_status: TodayClosingBoardStatus
    pending_requests_count: int = 0
    flagged_closings_count: int = 0
    open_tasks_count: int = 0
    low_stock_count: int = 0
    near_expiry_lots_count: int = 0
    manager_user_id: int | None = None
    manager_display_name: str | None = None


class BranchManagerWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    as_of_date: date
    generated_at: datetime
    is_scoped_mode: bool
    has_assigned_locations: bool
    active_location: AssignedLocationSummary | None = None
    assigned_locations: list[AssignedLocationSummary] = Field(default_factory=list)
    coordinator_user_id: int | None = None
    coordinator_display_name: str | None = None
    today_closing: BranchTodayClosingStatusItem | None = None
    pending_requests: list[BranchOperationalRequestItem] = Field(default_factory=list)
    recent_decided_requests: list[BranchOperationalRequestItem] = Field(default_factory=list)
    today_actions: list[ManagerActionQueueItem] = Field(default_factory=list)
    unread_messages_count: int = 0
    unacked_announcements_count: int = 0
    open_tasks_count: int = 0
    low_stock_count: int = 0
    expired_lots_count: int = 0
    near_expiry_14d_lots_count: int = 0
    untracked_stock_units: int = 0
    store_attention_board: list[StoreAttentionSummaryItem] = Field(default_factory=list)
