from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from zoneinfo import available_timezones

from pydantic import BaseModel, ConfigDict, Field, field_validator

LocationType = Literal["STORE", "WAREHOUSE", "ONLINE", "UNKNOWN"]
LocationStatus = Literal["ACTIVE", "INACTIVE", "ARCHIVED"]
ReportingCalendarType = Literal["GREGORIAN", "RETAIL_7DAY"]
CalendarDayStatus = Literal["OPEN", "CLOSED", "HOLIDAY", "HALF_DAY"]
ChannelMappingStatus = Literal["VERIFIED", "UNMAPPED", "CONFLICT"]
LocationAccessMode = Literal["ALL_LOCATIONS", "SCOPED"]

_VALID_TIMEZONES = available_timezones()


def validate_timezone_name(value: str) -> str:
    cleaned = value.strip()
    if cleaned not in _VALID_TIMEZONES:
        raise ValueError("Múi giờ không thuộc chuẩn IANA hợp lệ (ví dụ: Asia/Ho_Chi_Minh).")
    return cleaned


def validate_currency_code(value: str) -> str:
    cleaned = value.strip().upper()
    if cleaned != "VND":
        raise ValueError("Hệ thống hiện chỉ hỗ trợ đơn vị tiền tệ chuẩn VND.")
    return cleaned


class OrganizationProfileItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    business_name: str
    default_timezone: str
    default_currency: str
    reporting_calendar: ReportingCalendarType
    fiscal_year_start_month: int = Field(ge=1, le=12)
    currency_policy_note: str
    updated_at: datetime


class UpdateOrganizationProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    business_name: str | None = Field(default=None, min_length=2, max_length=160)
    default_timezone: str | None = Field(default=None, min_length=3, max_length=64)
    default_currency: str | None = Field(default=None, min_length=3, max_length=16)
    reporting_calendar: ReportingCalendarType | None = None
    fiscal_year_start_month: int | None = Field(default=None, ge=1, le=12)

    @field_validator("business_name")
    @classmethod
    def _clean_business_name(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = " ".join(v.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Tên doanh nghiệp phải có ít nhất 2 ký tự.")
        return cleaned

    @field_validator("default_timezone")
    @classmethod
    def _check_tz(cls, v: str | None) -> str | None:
        return validate_timezone_name(v) if v is not None else None

    @field_validator("default_currency")
    @classmethod
    def _check_currency(cls, v: str | None) -> str | None:
        return validate_currency_code(v) if v is not None else None


class OrgLocationItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    source_namespace: str
    location_code: str
    location_name: str
    location_type: LocationType
    status: LocationStatus
    region_name: str | None = None
    address: str | None = None
    timezone: str
    currency: str
    is_system_unknown: bool
    legacy_inventory_location: str | None = None
    updated_at: datetime


class OrgLocationsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    location_access_mode: LocationAccessMode
    items: list[OrgLocationItem]
    total: int = Field(ge=0)


class CreateOrgLocationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_code: str = Field(min_length=2, max_length=64)
    location_name: str = Field(min_length=2, max_length=120)
    location_type: Literal["STORE", "WAREHOUSE", "ONLINE"] = "STORE"
    region_name: str | None = Field(default=None, max_length=120)
    address: str | None = Field(default=None, max_length=255)
    timezone: str = "Asia/Ho_Chi_Minh"
    currency: str = "VND"

    @field_validator("location_code")
    @classmethod
    def _clean_code(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if not cleaned or any(ch.isspace() for ch in cleaned):
            raise ValueError("Mã đơn vị không được chứa khoảng trắng.")
        return cleaned

    @field_validator("location_name")
    @classmethod
    def _clean_name(cls, v: str) -> str:
        cleaned = " ".join(v.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Tên đơn vị phải có ít nhất 2 ký tự.")
        return cleaned

    @field_validator("timezone")
    @classmethod
    def _check_tz(cls, v: str) -> str:
        return validate_timezone_name(v)

    @field_validator("currency")
    @classmethod
    def _check_cur(cls, v: str) -> str:
        return validate_currency_code(v)


class UpdateOrgLocationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_name: str | None = Field(default=None, min_length=2, max_length=120)
    location_type: Literal["STORE", "WAREHOUSE", "ONLINE"] | None = None
    status: LocationStatus | None = None
    region_name: str | None = Field(default=None, max_length=120)
    address: str | None = Field(default=None, max_length=255)
    timezone: str | None = Field(default=None, min_length=3, max_length=64)
    currency: str | None = Field(default=None, min_length=3, max_length=16)

    @field_validator("location_name")
    @classmethod
    def _clean_name(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = " ".join(v.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Tên đơn vị phải có ít nhất 2 ký tự.")
        return cleaned

    @field_validator("timezone")
    @classmethod
    def _check_tz(cls, v: str | None) -> str | None:
        return validate_timezone_name(v) if v is not None else None

    @field_validator("currency")
    @classmethod
    def _check_cur(cls, v: str | None) -> str | None:
        return validate_currency_code(v) if v is not None else None


class OrgCalendarDayItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    calendar_id: str
    location_id: str | None = None
    location_name: str
    calendar_date: date
    day_status: CalendarDayStatus
    label: str | None = None


class OrgCalendarResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    items: list[OrgCalendarDayItem]
    total: int = Field(ge=0)


class UpsertCalendarDayRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str | None = Field(default=None, max_length=32)
    calendar_date: date
    day_status: CalendarDayStatus
    label: str | None = Field(default=None, max_length=120)


class OrgChannelMappingItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mapping_id: str
    legacy_channel: str
    location_id: str
    location_code: str
    location_name: str
    mapping_status: ChannelMappingStatus
    confidence_basis: str
    notes: str | None = None
    updated_at: datetime


class OrgChannelMappingsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    verified_count: int = Field(ge=0)
    unmapped_count: int = Field(ge=0)
    items: list[OrgChannelMappingItem]


class UpdateChannelMappingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str = Field(min_length=3, max_length=32)
    mapping_status: Literal["VERIFIED", "UNMAPPED"]
    notes: str | None = Field(default=None, max_length=255)


class UserLocationMembershipView(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: int
    username: str
    display_name: str
    role: str
    is_active: bool
    location_access_mode: LocationAccessMode
    location_ids: list[str]
    location_names: list[str]


class OrgMembershipsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    users: list[UserLocationMembershipView]


class UpdateUserMembershipsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_access_mode: LocationAccessMode
    location_ids: list[str] = Field(default_factory=list)


class UserOrgPreferenceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_namespace: str
    location_access_mode: LocationAccessMode
    selected_location_id: str | None = None
    selected_location_name: str | None = None


class UpdateUserOrgPreferenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selected_location_id: str | None = Field(default=None, max_length=32)


class BranchPerformanceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str
    location_code: str
    location_name: str
    location_type: LocationType
    revenue: int = Field(ge=0)
    orders_count: int = Field(ge=0)
    units_sold: int = Field(ge=0)
    share_pct: float = Field(ge=0.0, le=100.0)
    aov: int = Field(default=0, ge=0)
    cogs: int | None = None
    gross_profit: int | None = None
    gross_margin_pct: float | None = None
    cost_coverage_pct: float | None = None
    profit_share_pct: float | None = None
    growth_pct: float | None = None


class BranchPerformanceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["APPLICABLE", "NOT_APPLICABLE"]
    source_namespace: str
    currency: str = "VND"
    coverage_pct: float = Field(ge=0.0, le=100.0)
    mapped_revenue: int = Field(ge=0)
    unmapped_revenue: int = Field(ge=0)
    total_revenue: int = Field(ge=0)
    total_cogs: int | None = None
    total_gross_profit: int | None = None
    overall_gross_margin_pct: float | None = None
    overall_cost_coverage_pct: float | None = None
    reconciliation_delta: int = 0
    reason: str
    branches: list[BranchPerformanceItem] = Field(default_factory=list)
    unknown_bucket: BranchPerformanceItem | None = None
