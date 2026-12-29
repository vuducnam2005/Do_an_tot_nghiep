from __future__ import annotations

from datetime import datetime
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_USERNAME_PATTERN = re.compile(r"^[a-z0-9._@-]{3,64}$")
MIN_NEW_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128

UserRole = Literal[
    "admin",
    "manager",
    "branch_manager",
    "branch_staff",
    "analyst",
    "viewer",
]
VALID_USER_ROLES: tuple[UserRole, ...] = (
    "admin",
    "manager",
    "branch_manager",
    "branch_staff",
    "analyst",
    "viewer",
)
BRANCH_SCOPED_ONLY_ROLES: tuple[UserRole, ...] = ("branch_manager", "branch_staff")
LocationAccessMode = Literal["ALL_LOCATIONS", "SCOPED"]

SCOPED_MANAGER_REVOKED_PERMISSIONS: frozenset[str] = frozenset(
    {
        "org:manage",
        "sources:manage",
        "jobs:manage",
        "lakehouse:manage",
        "data_quality:manage",
        "assistant:manage",
        "messages:broadcast",
        "website_admin:manage_chain",
        "commerce_refunds:approve",
        "cskh:manage_all",
    }
)

ROLE_PERMISSIONS: dict[UserRole, tuple[str, ...]] = {
    "admin": (
        "dashboard:view",
        "dashboard:share",
        "analytics:view",
        "analytics:manage_targets",
        "reports:manage",
        "forecasting:view",
        "forecasting:manage",
        "anomalies:view",
        "anomalies:feedback",
        "anomalies:manage",
        "alerts:view",
        "alerts:triage",
        "alerts:manage",
        "decisions:view",
        "decisions:propose",
        "decisions:approve",
        "scenarios:view",
        "scenarios:simulate",
        "scenarios:share",
        "data_quality:view",
        "data_quality:manage",
        "assistant:use",
        "assistant:manage",
        "agent_workflows:use",
        "agent_workflows:approve_actions",
        "knowledge:view",
        "knowledge:manage",
        "sales:view",
        "sales:import",
        "sales:operate",
        "customers:view",
        "customers:manage",
        "customers:view_pii",
        "customers:privacy_admin",
        "marketing:view",
        "marketing:manage",
        "recommender:view",
        "recommender:manage",
        "experiments:view",
        "experiments:manage",
        "products:view",
        "products:write",
        "finance:view_cost",
        "inventory:view",
        "inventory:adjust",
        "decisions:acknowledge",
        "org:view",
        "org:manage",
        "branch_closing:view",
        "branch_closing:review",
        "branch_requests:approve",
        "sources:view",
        "sources:manage",
        "jobs:view",
        "jobs:manage",
        "lakehouse:view",
        "lakehouse:manage",
        "users:manage",
        "audit:view",
        "audit:manage",
        "backup:manage",
        "ops:view",
        "ops:manage",
        "identity:manage",
        "saas:view",
        "saas:manage",
        "messages:use",
        "messages:manage_groups",
        "messages:broadcast",
        "website_admin:view",
        "website_admin:manage_chain",
        "website_admin:manage_branch",
        "commerce_orders:view",
        "commerce_orders:fulfill",
        "commerce_payments:reconcile",
        "commerce_refunds:request",
        "commerce_refunds:approve",
        "cskh:use",
        "cskh:manage_all",
    ),
    "manager": (
        "dashboard:view",
        "dashboard:share",
        "analytics:view",
        "analytics:manage_targets",
        "reports:manage",
        "forecasting:view",
        "forecasting:manage",
        "anomalies:view",
        "anomalies:feedback",
        "anomalies:manage",
        "alerts:view",
        "alerts:triage",
        "alerts:manage",
        "decisions:view",
        "decisions:propose",
        "decisions:approve",
        "scenarios:view",
        "scenarios:simulate",
        "scenarios:share",
        "data_quality:view",
        "data_quality:manage",
        "assistant:use",
        "assistant:manage",
        "agent_workflows:use",
        "agent_workflows:approve_actions",
        "knowledge:view",
        "knowledge:manage",
        "sales:view",
        "sales:import",
        "sales:operate",
        "customers:view",
        "customers:manage",
        "customers:view_pii",
        "marketing:view",
        "marketing:manage",
        "recommender:view",
        "recommender:manage",
        "experiments:view",
        "experiments:manage",
        "products:view",
        "products:write",
        "finance:view_cost",
        "inventory:view",
        "inventory:adjust",
        "decisions:acknowledge",
        "org:view",
        "org:manage",
        "branch_closing:view",
        "branch_closing:submit",
        "branch_requests:create",
        "sources:view",
        "sources:manage",
        "jobs:view",
        "jobs:manage",
        "lakehouse:view",
        "lakehouse:manage",
        "audit:view",
        "ops:view",
        "saas:view",
        "messages:use",
        "messages:manage_groups",
        "messages:broadcast",
        "website_admin:view",
        "website_admin:manage_chain",
        "website_admin:manage_branch",
        "commerce_orders:view",
        "commerce_orders:fulfill",
        "commerce_payments:reconcile",
        "commerce_refunds:request",
        "commerce_refunds:approve",
        "cskh:use",
        "cskh:manage_all",
    ),
    "branch_manager": (
        "dashboard:view",
        "dashboard:share",
        "analytics:view",
        "reports:manage",
        "forecasting:view",
        "anomalies:view",
        "anomalies:feedback",
        "alerts:view",
        "alerts:triage",
        "decisions:view",
        "decisions:propose",
        "decisions:acknowledge",
        "scenarios:view",
        "scenarios:simulate",
        "data_quality:view",
        "assistant:use",
        "agent_workflows:use",
        "knowledge:view",
        "sales:view",
        "sales:import",
        "sales:operate",
        "customers:view",
        "customers:manage",
        "marketing:view",
        "recommender:view",
        "products:view",
        "products:write",
        "finance:view_cost",
        "inventory:view",
        "inventory:adjust",
        "org:view",
        "branch_closing:view",
        "branch_closing:submit",
        "branch_requests:create",
        "branch_users:manage_own",
        "messages:use",
        "messages:manage_groups",
        "website_admin:view",
        "website_admin:manage_branch",
        "commerce_orders:view",
        "commerce_orders:fulfill",
        "commerce_payments:reconcile",
        "commerce_refunds:request",
        "cskh:use",
    ),
    "branch_staff": (
        "dashboard:view",
        "sales:view",
        "sales:operate",
        "products:view",
        "inventory:view",
        "org:view",
        "branch_closing:view",
        "messages:use",
        "commerce_orders:view",
        "commerce_orders:fulfill",
    ),
    "analyst": (
        "dashboard:view",
        "analytics:view",
        "forecasting:view",
        "anomalies:view",
        "anomalies:feedback",
        "alerts:view",
        "alerts:triage",
        "decisions:view",
        "decisions:propose",
        "scenarios:view",
        "scenarios:simulate",
        "data_quality:view",
        "assistant:use",
        "agent_workflows:use",
        "agent_workflows:approve_actions",
        "knowledge:view",
        "sales:view",
        "customers:view",
        "marketing:view",
        "recommender:view",
        "experiments:view",
        "products:view",
        "finance:view_cost",
        "inventory:view",
        "org:view",
        "branch_closing:view",
        "sources:view",
        "jobs:view",
        "lakehouse:view",
        "messages:use",
        "commerce_orders:view",
    ),
    "viewer": (
        "dashboard:view",
        "analytics:view",
        "forecasting:view",
        "anomalies:view",
        "alerts:view",
        "decisions:view",
        "scenarios:view",
        "knowledge:view",
        "products:view",
        "inventory:view",
        "org:view",
        "messages:use",
    ),
}


def get_permissions_for_role(
    role: UserRole,
    *,
    location_access_mode: LocationAccessMode = "ALL_LOCATIONS",
) -> list[str]:
    """Return deterministic ordered permissions for a role, narrowing system rights for SCOPED managers."""
    perms = ROLE_PERMISSIONS[role]
    if role == "manager" and location_access_mode == "SCOPED":
        return [p for p in perms if p not in SCOPED_MANAGER_REVOKED_PERMISSIONS]
    return list(perms)


class AssignedLocationSummary(BaseModel):
    """Compact branch reference attached to authenticated user profiles and admin directories."""

    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_code: str
    location_name: str
    location_type: str


def normalize_display_name(raw_value: str) -> str:
    """Validate and trim a human-readable display name."""
    if not isinstance(raw_value, str):
        raise ValueError("Tên hiển thị không hợp lệ.")
    if "\x00" in raw_value or any(ord(ch) < 32 for ch in raw_value):
        raise ValueError("Tên hiển thị chứa ký tự không hợp lệ.")
    cleaned = " ".join(raw_value.strip().split())
    if not cleaned or len(cleaned) > 120:
        raise ValueError("Tên hiển thị phải có độ dài từ 1 đến 120 ký tự.")
    return cleaned


def normalize_username(raw_value: str) -> str:
    """Normalize username by trimming whitespace and lowercasing without requiring email."""
    if not isinstance(raw_value, str):
        raise ValueError("Tên đăng nhập không hợp lệ.")
    normalized = raw_value.strip().lower()
    if not _USERNAME_PATTERN.fullmatch(normalized):
        raise ValueError(
            "Tên đăng nhập phải dài 3–64 ký tự và chỉ gồm chữ thường, số hoặc . _ @ -."
        )
    return normalized


def _validate_raw_password(raw_value: str, *, field_label: str, min_len: int) -> str:
    if not isinstance(raw_value, str):
        raise ValueError(f"{field_label} không hợp lệ.")
    if "\x00" in raw_value:
        raise ValueError(f"{field_label} chứa ký tự không hợp lệ.")
    # Do not trim passwords so caller secrets are preserved verbatim.
    if len(raw_value) < min_len or len(raw_value) > MAX_PASSWORD_LENGTH:
        raise ValueError(
            f"{field_label} phải có độ dài từ {min_len} đến {MAX_PASSWORD_LENGTH} ký tự."
        )
    if not raw_value.strip():
        raise ValueError(f"{field_label} không được chỉ gồm khoảng trắng.")
    return raw_value


class AuthUserPublic(BaseModel):
    """Public user projection returned by auth endpoints (never exposes hashes/tokens)."""

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: int
    username: str
    display_name: str
    avatar_url: str | None = None
    is_admin: bool
    role: UserRole = "analyst"
    is_active: bool = True
    must_change_password: bool
    location_access_mode: LocationAccessMode = "ALL_LOCATIONS"
    assigned_locations: list[AssignedLocationSummary] = Field(default_factory=list)
    permissions: list[str] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _sync_role_defaults(cls, value: Any) -> Any:
        if isinstance(value, dict):
            updated = dict(value)
            is_admin_flag = bool(updated.get("is_admin", False))
            if updated.get("role") is None:
                updated["role"] = "admin" if is_admin_flag else "analyst"
            elif updated["role"] == "admin":
                updated["is_admin"] = True
            return updated
        return value

    @model_validator(mode="after")
    def _populate_permissions(self) -> AuthUserPublic:
        if self.is_admin and self.role != "admin":
            self.role = "admin"
        elif self.role == "admin" and not self.is_admin:
            self.is_admin = True
        if self.role in BRANCH_SCOPED_ONLY_ROLES:
            self.location_access_mode = "SCOPED"
        elif self.role == "admin":
            self.location_access_mode = "ALL_LOCATIONS"
        if not self.permissions:
            self.permissions = get_permissions_for_role(
                self.role,
                location_access_mode=self.location_access_mode,
            )
        return self


class LoginRequest(BaseModel):
    """Credential payload for POST /api/v1/auth/login."""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)

    @field_validator("username")
    @classmethod
    def _normalize_username(cls, value: str) -> str:
        return normalize_username(value)

    @field_validator("password")
    @classmethod
    def _validate_password(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("Mật khẩu chứa ký tự không hợp lệ.")
        if len(value) < 1 or len(value) > MAX_PASSWORD_LENGTH:
            raise ValueError(f"Mật khẩu phải có độ dài từ 1 đến {MAX_PASSWORD_LENGTH} ký tự.")
        return value


class LoginResponse(BaseModel):
    """Bearer session response returned directly by FastAPI (Web BFF strips access_token)."""

    model_config = ConfigDict(extra="forbid")

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
    user: AuthUserPublic


class MfaLoginChallengeResponse(BaseModel):
    """Returned when primary credentials pass and an active MFA factor requires step-2 verification."""

    model_config = ConfigDict(extra="forbid")

    mfa_required: Literal[True] = True
    challenge_token: str
    challenge_expires_at: datetime
    factors: list[Literal["TOTP", "RECOVERY_CODE"]]
    username: str


class LogoutResponse(BaseModel):
    """Confirmation payload for POST /api/v1/auth/logout."""

    model_config = ConfigDict(extra="forbid")

    success: Literal[True] = True


class ChangePasswordRequest(BaseModel):
    """Password rotation payload for POST /api/v1/auth/change-password."""

    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)
    new_password: str = Field(
        min_length=MIN_NEW_PASSWORD_LENGTH,
        max_length=MAX_PASSWORD_LENGTH,
    )

    @field_validator("current_password")
    @classmethod
    def _validate_current_password(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("Mật khẩu hiện tại chứa ký tự không hợp lệ.")
        if len(value) < 1 or len(value) > MAX_PASSWORD_LENGTH:
            raise ValueError("Mật khẩu hiện tại không hợp lệ.")
        return value

    @field_validator("new_password")
    @classmethod
    def _validate_new_password(cls, value: str) -> str:
        return _validate_raw_password(
            value,
            field_label="Mật khẩu mới",
            min_len=MIN_NEW_PASSWORD_LENGTH,
        )

    @model_validator(mode="after")
    def _ensure_password_changed(self) -> ChangePasswordRequest:
        if self.new_password == self.current_password:
            raise ValueError("Mật khẩu mới phải khác mật khẩu hiện tại.")
        return self


class AuthUserSummary(BaseModel):
    """Safe user record returned to administrators in GET/POST/PATCH /auth/users."""

    model_config = ConfigDict(extra="forbid")

    id: int
    username: str
    display_name: str
    role: UserRole
    is_admin: bool
    is_active: bool
    must_change_password: bool
    location_access_mode: LocationAccessMode = "SCOPED"
    assigned_locations: list[AssignedLocationSummary] = Field(default_factory=list)
    active_sessions_count: int = Field(ge=0)
    created_at: datetime
    updated_at: datetime


class AuthUserListResponse(BaseModel):
    """Paginated user directory returned to administrators."""

    model_config = ConfigDict(extra="forbid")

    items: list[AuthUserSummary]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=1)


class CreateUserRequest(BaseModel):
    """Payload for POST /api/v1/auth/users (admin-only member provisioning with 1-step branch assignment)."""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=64)
    display_name: str = Field(min_length=1, max_length=120)
    role: UserRole = "viewer"
    temporary_password: str = Field(
        min_length=MIN_NEW_PASSWORD_LENGTH,
        max_length=MAX_PASSWORD_LENGTH,
    )
    location_access_mode: LocationAccessMode | None = None
    location_ids: list[str] = Field(default_factory=list, max_length=50)

    @field_validator("username")
    @classmethod
    def _normalize_username(cls, value: str) -> str:
        return normalize_username(value)

    @field_validator("display_name")
    @classmethod
    def _normalize_display_name(cls, value: str) -> str:
        return normalize_display_name(value)

    @field_validator("temporary_password")
    @classmethod
    def _validate_temp_password(cls, value: str) -> str:
        return _validate_raw_password(
            value,
            field_label="Mật khẩu tạm",
            min_len=MIN_NEW_PASSWORD_LENGTH,
        )

    @model_validator(mode="after")
    def _validate_branch_scope(self) -> CreateUserRequest:
        cleaned_ids = list(dict.fromkeys(pid.strip() for pid in self.location_ids if pid and pid.strip()))
        self.location_ids = cleaned_ids
        if self.role == "admin":
            if self.location_access_mode == "SCOPED":
                raise ValueError("Quản trị viên hệ thống luôn có phạm vi truy cập toàn bộ chi nhánh.")
            self.location_access_mode = "ALL_LOCATIONS"
        elif self.role in BRANCH_SCOPED_ONLY_ROLES:
            if self.location_access_mode == "ALL_LOCATIONS":
                raise ValueError("Tài khoản chi nhánh bắt buộc giới hạn trong chi nhánh được phân công.")
            self.location_access_mode = "SCOPED"
            if not cleaned_ids:
                raise ValueError(
                    "Vui lòng chọn ít nhất một chi nhánh đang hoạt động cho tài khoản chi nhánh."
                )
        elif self.location_access_mode is None:
            self.location_access_mode = "SCOPED"
        return self


class UpdateUserRequest(BaseModel):
    """Payload for PATCH /api/v1/auth/users/{user_id}."""

    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    role: UserRole | None = None
    is_active: bool | None = None
    location_access_mode: LocationAccessMode | None = None
    location_ids: list[str] | None = Field(default=None, max_length=50)

    @field_validator("display_name")
    @classmethod
    def _normalize_display_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return normalize_display_name(value)

    @model_validator(mode="after")
    def _require_any_field(self) -> UpdateUserRequest:
        if self.location_ids is not None:
            self.location_ids = list(
                dict.fromkeys(pid.strip() for pid in self.location_ids if pid and pid.strip())
            )
        if (
            self.display_name is None
            and self.role is None
            and self.is_active is None
            and self.location_access_mode is None
            and self.location_ids is None
        ):
            raise ValueError("Cần cung cấp ít nhất một thông tin cần cập nhật.")
        return self


class AuthSessionItem(BaseModel):
    """Safe session metadata exposed to the owning authenticated user."""

    model_config = ConfigDict(extra="forbid")

    session_id: str
    created_at: datetime
    expires_at: datetime
    client_ip: str | None = None
    is_current: bool


class AuthSessionListResponse(BaseModel):
    """List of active sessions belonging to the current user."""

    model_config = ConfigDict(extra="forbid")

    items: list[AuthSessionItem]
    total: int = Field(ge=0)


class DeletedUserResponse(BaseModel):
    """The account that was deleted, by the name it had."""

    model_config = ConfigDict(extra="forbid")

    user_id: int
    username: str


class RevokeSessionsResponse(BaseModel):
    """Confirmation payload after revoking one or more sessions."""

    model_config = ConfigDict(extra="forbid")

    revoked_count: int = Field(ge=0)
    revoked_current: bool = False
