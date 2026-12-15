"""Strict Pydantic request/response schemas for IDENTITY-68."""

from __future__ import annotations

from datetime import datetime
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.auth.schemas import (
    LocationAccessMode,
    MAX_PASSWORD_LENGTH,
    MIN_NEW_PASSWORD_LENGTH,
    UserRole,
    normalize_display_name,
    normalize_username,
)

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,120}\.[A-Za-z]{2,24}$")
_SAFE_TIMEZONE_RE = re.compile(r"^[A-Za-z_/+0-9-]{2,64}$")

SelfRegistrationMode = Literal["DISABLED_ADMIN_ONLY", "APPROVAL_REQUIRED"]
RecoveryMode = Literal["CONTROLLED_ADMIN_HANDOFF", "SMTP_EMAIL_AND_ADMIN"]
SafeRegistrableRole = Literal["viewer", "analyst"]
OidcProviderKey = Literal["google", "microsoft"]
AccessRequestType = Literal["ROLE_ELEVATION", "LOCATION_SCOPE", "ABAC_EXCEPTION"]
AccessRequestStatus = Literal["PENDING", "APPROVED", "REJECTED", "REVOKED"]
AbacEffect = Literal["ALLOW", "DENY"]
AbacDomain = Literal["REPORTS_EXPORT", "SENSITIVE_PII", "ANALYTICS", "FINANCE", "OPS", "ALL"]
AbacActionScope = Literal["READ", "WRITE", "EXPORT", "ALL"]


def _clean_optional_text(raw: str | None, *, max_len: int, field_label: str) -> str | None:
    if raw is None:
        return None
    if "\x00" in raw or any(ord(ch) < 32 for ch in raw):
        raise ValueError(f"{field_label} chứa ký tự không hợp lệ.")
    cleaned = " ".join(raw.strip().split())
    if not cleaned:
        return None
    if len(cleaned) > max_len:
        raise ValueError(f"{field_label} không vượt quá {max_len} ký tự.")
    return cleaned


def normalize_optional_email(raw: str | None) -> str | None:
    cleaned = _clean_optional_text(raw, max_len=160, field_label="Thư điện tử")
    if cleaned is None:
        return None
    lowered = cleaned.lower()
    if not _EMAIL_RE.fullmatch(lowered):
        raise ValueError("Địa chỉ thư điện tử không đúng định dạng.")
    return lowered


class PublicOidcProviderSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_key: OidcProviderKey
    display_name: str
    configured: bool
    enabled: bool
    live_verified: bool = False


class PublicAuthOptionsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    self_registration_mode: SelfRegistrationMode
    default_registration_role: SafeRegistrableRole
    recovery_mode: RecoveryMode
    oidc_providers: list[PublicOidcProviderSummary]


class SelfRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=64)
    display_name: str = Field(min_length=1, max_length=120)
    email: str | None = Field(default=None, max_length=160)
    requested_reason: str | None = Field(default=None, max_length=400)
    password: str = Field(min_length=MIN_NEW_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH)

    @field_validator("username")
    @classmethod
    def _val_user(cls, v: str) -> str:
        return normalize_username(v)

    @field_validator("display_name")
    @classmethod
    def _val_disp(cls, v: str) -> str:
        return normalize_display_name(v)

    @field_validator("email")
    @classmethod
    def _val_email(cls, v: str | None) -> str | None:
        return normalize_optional_email(v)

    @field_validator("requested_reason")
    @classmethod
    def _val_reason(cls, v: str | None) -> str | None:
        return _clean_optional_text(v, max_len=400, field_label="Lý do đăng ký")


class SelfRegisterResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accepted: Literal[True] = True
    message_vi: str


class RecoveryInitiateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identifier: str = Field(min_length=3, max_length=160)

    @field_validator("identifier")
    @classmethod
    def _clean_ident(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not cleaned or any(ord(ch) < 32 for ch in cleaned):
            raise ValueError("Tên đăng nhập hoặc thư điện tử không hợp lệ.")
        return cleaned


class RecoveryInitiateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accepted: Literal[True] = True
    message_vi: str


class RecoveryConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=64)
    recovery_token: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=MIN_NEW_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH)

    @field_validator("username")
    @classmethod
    def _val_user(cls, v: str) -> str:
        return normalize_username(v)

    @field_validator("recovery_token")
    @classmethod
    def _val_tok(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned or any(ch.isspace() for ch in cleaned):
            raise ValueError("Mã khôi phục không hợp lệ.")
        return cleaned


class RecoveryConfirmResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    success: Literal[True] = True
    revoked_sessions_count: int = Field(ge=0)
    message_vi: str


class AdminRecoveryHandoffResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recovery_token_id: str
    username: str
    one_time_recovery_code: str
    expires_at: datetime
    delivery_channel: str


class IdentityUserProfilePublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: int
    username: str
    display_name: str
    avatar_url: str | None = None
    role: UserRole
    location_access_mode: LocationAccessMode
    email: str | None = None
    phone_masked: str | None = None
    department: str | None = None
    job_title: str | None = None
    preferred_locale: str = "vi-VN"
    preferred_timezone: str = "Asia/Ho_Chi_Minh"
    self_updated_at: datetime | None = None


class UpdateSelfProfileRequest(BaseModel):
    """Strict self-profile update schema; role/admin/scope keys are forbidden via extra='forbid'."""

    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    email: str | None = Field(default=None, max_length=160)
    phone_masked: str | None = Field(default=None, max_length=32)
    department: str | None = Field(default=None, max_length=80)
    job_title: str | None = Field(default=None, max_length=80)
    preferred_locale: Literal["vi-VN", "en-US"] | None = None
    preferred_timezone: str | None = Field(default=None, max_length=64)

    @field_validator("display_name")
    @classmethod
    def _val_disp(cls, v: str | None) -> str | None:
        return None if v is None else normalize_display_name(v)

    @field_validator("email")
    @classmethod
    def _val_email(cls, v: str | None) -> str | None:
        return normalize_optional_email(v)

    @field_validator("phone_masked")
    @classmethod
    def _val_phone(cls, v: str | None) -> str | None:
        return _clean_optional_text(v, max_len=32, field_label="Số điện thoại")

    @field_validator("department")
    @classmethod
    def _val_dept(cls, v: str | None) -> str | None:
        return _clean_optional_text(v, max_len=80, field_label="Phòng ban")

    @field_validator("job_title")
    @classmethod
    def _val_title(cls, v: str | None) -> str | None:
        return _clean_optional_text(v, max_len=80, field_label="Chức danh")

    @field_validator("preferred_timezone")
    @classmethod
    def _val_tz(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        if not _SAFE_TIMEZONE_RE.fullmatch(cleaned):
            raise ValueError("Múi giờ không hợp lệ.")
        return cleaned


class MfaStatusPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_enabled: bool
    has_pending_enrollment: bool
    factor_label: str
    remaining_recovery_codes: int = Field(ge=0)
    required_by_org_policy: bool = False
    enrolled_at: datetime | None = None


class MfaEnrollStartResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    factor_label: str
    manual_secret_base32: str
    otpauth_uri: str


class MfaEnrollConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=6, max_length=12)
    factor_label: str | None = Field(default=None, max_length=80)

    @field_validator("factor_label")
    @classmethod
    def _val_lbl(cls, v: str | None) -> str | None:
        return _clean_optional_text(v, max_len=80, field_label="Tên phương thức")


class MfaEnrollConfirmResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mfa_enabled: Literal[True] = True
    recovery_codes_once: list[str]
    notice_vi: str


class MfaDisableRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)
    code: str = Field(min_length=6, max_length=24)


class MfaDisableResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mfa_enabled: Literal[False] = False
    message_vi: str


class MfaVerifyLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    challenge_token: str = Field(min_length=12, max_length=256)
    code: str = Field(min_length=6, max_length=24)


class IdentitySessionDeviceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str
    device_label: str
    user_agent_summary: str | None = None
    auth_method: str
    mfa_verified: bool
    client_ip: str | None = None
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    is_current: bool


class IdentitySsoLinkPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    link_id: str
    provider_key: OidcProviderKey
    display_name: str
    external_email: str | None = None
    last_login_at: datetime | None = None
    created_at: datetime


class OidcStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    redirect_uri: str | None = Field(default=None, max_length=512)


class OidcStartResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_key: OidcProviderKey
    state: str
    authorize_url: str
    expires_at: datetime
    live_verified: bool = False


class OidcCallbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state: str = Field(min_length=12, max_length=256)
    code: str = Field(min_length=4, max_length=2048)


class IdentityOidcProviderPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_key: OidcProviderKey
    display_name: str
    is_enabled: bool
    configured: bool
    client_id_preview: str | None = None
    has_client_secret: bool
    issuer_url: str
    authorization_endpoint: str
    token_endpoint: str
    jwks_uri: str
    redirect_uri: str
    allowed_domains: list[str]
    auto_link_by_verified_email: bool
    live_verified: bool = False


class UpsertOidcProviderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(min_length=2, max_length=80)
    is_enabled: bool = False
    client_id: str = Field(default="", max_length=256)
    client_secret: str | None = Field(default=None, max_length=512)
    issuer_url: str = Field(default="", max_length=512)
    authorization_endpoint: str = Field(default="", max_length=512)
    token_endpoint: str = Field(default="", max_length=512)
    jwks_uri: str = Field(default="", max_length=512)
    redirect_uri: str = Field(default="", max_length=512)
    allowed_domains: list[str] = Field(default_factory=list, max_length=20)
    auto_link_by_verified_email: bool = False


class AdminCreateSsoLinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: int = Field(ge=1)
    provider_key: OidcProviderKey
    subject_id: str = Field(min_length=2, max_length=256)
    external_email: str | None = Field(default=None, max_length=160)

    @field_validator("external_email")
    @classmethod
    def _val_email(cls, v: str | None) -> str | None:
        return normalize_optional_email(v)


class IdentitySecurityPolicyPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    self_registration_mode: SelfRegistrationMode
    default_registration_role: SafeRegistrableRole
    recovery_mode: RecoveryMode
    recovery_token_ttl_minutes: int
    session_max_ttl_hours: int
    max_concurrent_sessions_per_user: int
    require_mfa_for_roles: list[UserRole]
    lock_on_ip_change: bool
    abac_enforced: bool
    updated_at: datetime


class UpdateIdentitySecurityPolicyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    self_registration_mode: SelfRegistrationMode
    default_registration_role: SafeRegistrableRole = "viewer"
    recovery_mode: RecoveryMode = "CONTROLLED_ADMIN_HANDOFF"
    recovery_token_ttl_minutes: int = Field(ge=5, le=60)
    session_max_ttl_hours: int = Field(ge=1, le=72)
    max_concurrent_sessions_per_user: int = Field(ge=1, le=50)
    require_mfa_for_roles: list[UserRole] = Field(default_factory=list, max_length=4)
    lock_on_ip_change: bool = False
    abac_enforced: bool = True


class RegistrationRequestItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str
    username: str
    display_name: str
    email: str | None = None
    requested_role: SafeRegistrableRole
    requested_reason: str | None = None
    status: str
    review_note: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None


class DecideRegistrationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["APPROVE", "REJECT"]
    assigned_role: SafeRegistrableRole | None = None
    review_note: str | None = Field(default=None, max_length=400)


class AccessRequestItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str
    requester_user_id: int
    requester_username: str
    target_user_id: int
    target_username: str
    request_type: AccessRequestType
    requested_role: Literal["manager", "analyst", "viewer"] | None = None
    requested_location_mode: LocationAccessMode | None = None
    requested_location_public_ids: list[str]
    justification: str
    status: AccessRequestStatus
    expires_at: datetime | None = None
    review_note: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None
    revoked_at: datetime | None = None


class CreateAccessRequestPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_type: AccessRequestType
    target_user_id: int | None = Field(default=None, ge=1)
    requested_role: Literal["manager", "analyst", "viewer"] | None = None
    requested_location_mode: LocationAccessMode | None = None
    requested_location_public_ids: list[str] = Field(default_factory=list, max_length=50)
    justification: str = Field(min_length=5, max_length=400)
    expires_in_hours: int | None = Field(default=None, ge=1, le=720)

    @model_validator(mode="after")
    def _validate_target_fields(self) -> CreateAccessRequestPayload:
        if self.request_type == "ROLE_ELEVATION" and self.requested_role is None:
            raise ValueError("Yêu cầu nâng quyền phải chỉ rõ vai trò đề xuất.")
        if (
            self.request_type == "LOCATION_SCOPE"
            and self.requested_location_mode is None
            and not self.requested_location_public_ids
        ):
            raise ValueError("Yêu cầu mở phạm vi đơn vị phải chọn chế độ hoặc chi nhánh.")
        return self


class DecideAccessRequestPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["APPROVE", "REJECT"]
    review_note: str | None = Field(default=None, max_length=400)


class RevokeAccessRequestPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_note: str | None = Field(default=None, max_length=400)


class AbacPolicyItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: str
    policy_name: str
    effect: AbacEffect
    target_role: UserRole | None = None
    resource_domain: AbacDomain
    action_scope: AbacActionScope
    condition_location_access_mode: LocationAccessMode | None = None
    condition_require_mfa: bool
    condition_allowed_hour_start: int | None = None
    condition_allowed_hour_end: int | None = None
    priority: int
    is_active: bool
    description_vi: str | None = None
    updated_at: datetime


class CreateAbacPolicyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_name: str = Field(min_length=3, max_length=120)
    effect: AbacEffect = "DENY"
    target_role: UserRole | None = None
    resource_domain: AbacDomain
    action_scope: AbacActionScope = "ALL"
    condition_location_access_mode: LocationAccessMode | None = None
    condition_require_mfa: bool = False
    condition_allowed_hour_start: int | None = Field(default=None, ge=0, le=23)
    condition_allowed_hour_end: int | None = Field(default=None, ge=0, le=23)
    priority: int = Field(default=100, ge=1, le=1000)
    is_active: bool = True
    description_vi: str | None = Field(default=None, max_length=400)


class UpdateAbacPolicyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool | None = None
    effect: AbacEffect | None = None
    condition_require_mfa: bool | None = None
    condition_allowed_hour_start: int | None = Field(default=None, ge=0, le=23)
    condition_allowed_hour_end: int | None = Field(default=None, ge=0, le=23)
    priority: int | None = Field(default=None, ge=1, le=1000)
    description_vi: str | None = Field(default=None, max_length=400)


class AbacEvaluateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: UserRole
    location_access_mode: LocationAccessMode = "SCOPED"
    mfa_verified: bool = False
    resource_domain: AbacDomain
    action_scope: AbacActionScope
    evaluate_hour_utc7: int | None = Field(default=None, ge=0, le=23)


class AbacEvaluateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allowed: bool
    abac_enforced: bool
    matched_policy_id: str | None = None
    matched_policy_name: str | None = None
    reason_vi: str


class IdentityMeWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile: IdentityUserProfilePublic
    mfa: MfaStatusPublic
    sso_links: list[IdentitySsoLinkPublic]
    sessions: list[IdentitySessionDeviceItem]
    session_policy: IdentitySecurityPolicyPublic
    my_access_requests: list[AccessRequestItem]
    abac_policies: list[AbacPolicyItem]


class IdentityAdminWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy: IdentitySecurityPolicyPublic
    oidc_providers: list[IdentityOidcProviderPublic]
    registration_requests: list[RegistrationRequestItem]
    access_requests: list[AccessRequestItem]
    abac_policies: list[AbacPolicyItem]
