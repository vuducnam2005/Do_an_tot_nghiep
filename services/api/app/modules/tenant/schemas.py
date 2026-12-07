"""Pydantic schemas for TENANT-69 multi-tenant context, provisioning, quotas, portability & cross-org summary."""

from __future__ import annotations

from datetime import datetime
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_CODE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,62}$")
_SAFE_NS_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{1,62}$")

TenantTier = Literal["STANDARD_LOCAL", "FREE", "PRO", "ENTERPRISE"]
TenantStatus = Literal["ACTIVE", "ONBOARDING", "SUSPENDED", "ARCHIVED"]
TenantIsolationMode = Literal["SHARED_SCHEMA_TENANT_SCOPED", "DEDICATED_NAMESPACE_BOUND"]
WorkspaceType = Literal["PRODUCTION", "SANDBOX", "REGIONAL_UNIT"]
WorkspaceStatus = Literal["ACTIVE", "ARCHIVED"]
TenantRole = Literal["TENANT_OWNER", "TENANT_ADMIN", "MEMBER", "CROSS_ORG_AUDITOR"]


def _norm_code(raw: str) -> str:
    cleaned = raw.strip().lower()
    if not _CODE_RE.fullmatch(cleaned):
        raise ValueError("Mã chỉ gồm chữ thường, số, gạch nối hoặc gạch dưới (2–63 ký tự).")
    return cleaned


class TenantPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str
    tenant_code: str
    tenant_name: str
    tier: TenantTier
    status: TenantStatus
    isolation_mode: TenantIsolationMode
    retention_days: int
    primary_domain: str | None = None
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class TenantWorkspacePublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: str
    tenant_id: str
    workspace_code: str
    workspace_name: str
    workspace_type: WorkspaceType
    bound_source_namespace: str
    status: WorkspaceStatus
    is_default: bool
    created_at: datetime


class TenantQuotaPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_workspaces: int
    max_users: int
    max_locations: int
    max_data_sources: int
    max_knowledge_docs: int
    max_ai_requests_per_day: int
    max_jobs_per_day: int
    enforce_quotas: bool


class TenantUsageSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspaces_count: int
    users_count: int
    locations_count: int
    data_sources_count: int
    knowledge_docs_count: int
    ai_requests_today: int
    jobs_today: int


class AccessibleTenantSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str
    tenant_code: str
    tenant_name: str
    tier: TenantTier
    status: TenantStatus
    tenant_role: TenantRole
    can_export_portability: bool
    can_cross_org_aggregate: bool


class TenantContextResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    active_tenant: TenantPublic
    active_workspace: TenantWorkspacePublic
    membership_role: TenantRole
    context_epoch: int
    can_manage_tenant: bool
    can_export_portability: bool
    cross_org_aggregation_allowed: bool
    isolation_note_vi: str
    accessible_tenants: list[AccessibleTenantSummary]
    workspaces_in_active_tenant: list[TenantWorkspacePublic]
    quota: TenantQuotaPublic
    usage: TenantUsageSummary


class SwitchTenantContextRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str = Field(min_length=6, max_length=32)
    workspace_id: str | None = Field(default=None, min_length=6, max_length=32)


class CreateTenantRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_code: str = Field(min_length=2, max_length=63)
    tenant_name: str = Field(min_length=2, max_length=160)
    tier: TenantTier = "PRO"
    isolation_mode: TenantIsolationMode = "SHARED_SCHEMA_TENANT_SCOPED"
    retention_days: int = Field(default=365, ge=30, le=3650)
    primary_domain: str | None = Field(default=None, max_length=160)
    initial_workspace_name: str = Field(default="Không gian chính", min_length=2, max_length=140)
    initial_source_namespace: str = Field(default="default_retail", min_length=2, max_length=63)
    notes: str | None = Field(default=None, max_length=400)

    @field_validator("tenant_code")
    @classmethod
    def _val_code(cls, v: str) -> str:
        return _norm_code(v)

    @field_validator("tenant_name", "initial_workspace_name")
    @classmethod
    def _val_name(cls, v: str) -> str:
        c = v.strip()
        if len(c) < 2:
            raise ValueError("Tên hiển thị quá ngắn.")
        return c

    @field_validator("initial_source_namespace")
    @classmethod
    def _val_ns(cls, v: str) -> str:
        c = v.strip()
        if not _SAFE_NS_RE.fullmatch(c):
            raise ValueError("Tên không gian dữ liệu nguồn không hợp lệ.")
        return c


class UpdateTenantRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_name: str | None = Field(default=None, min_length=2, max_length=160)
    tier: TenantTier | None = None
    status: TenantStatus | None = None
    retention_days: int | None = Field(default=None, ge=30, le=3650)
    primary_domain: str | None = Field(default=None, max_length=160)
    notes: str | None = Field(default=None, max_length=400)


class CreateWorkspaceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_code: str = Field(min_length=2, max_length=63)
    workspace_name: str = Field(min_length=2, max_length=140)
    workspace_type: WorkspaceType = "PRODUCTION"
    bound_source_namespace: str = Field(default="default_retail", min_length=2, max_length=63)

    @field_validator("workspace_code")
    @classmethod
    def _val_code(cls, v: str) -> str:
        return _norm_code(v)

    @field_validator("bound_source_namespace")
    @classmethod
    def _val_ns(cls, v: str) -> str:
        c = v.strip()
        if not _SAFE_NS_RE.fullmatch(c):
            raise ValueError("Tên không gian dữ liệu nguồn không hợp lệ.")
        return c


class TenantMembershipItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    membership_id: str
    tenant_id: str
    user_id: int
    username: str
    display_name: str
    global_role: str
    tenant_role: TenantRole
    default_workspace_id: str | None = None
    can_export_portability: bool
    can_cross_org_aggregate: bool
    is_active: bool
    updated_at: datetime


class UpsertTenantMembershipRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: int = Field(ge=1)
    tenant_role: TenantRole = "MEMBER"
    default_workspace_id: str | None = Field(default=None, min_length=6, max_length=32)
    can_export_portability: bool = False
    can_cross_org_aggregate: bool = False
    is_active: bool = True


class UpdateTenantQuotaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_workspaces: int = Field(ge=1, le=500)
    max_users: int = Field(ge=1, le=10000)
    max_locations: int = Field(ge=1, le=5000)
    max_data_sources: int = Field(ge=1, le=500)
    max_knowledge_docs: int = Field(ge=1, le=5000)
    max_ai_requests_per_day: int = Field(ge=1, le=100000)
    max_jobs_per_day: int = Field(ge=1, le=10000)
    enforce_quotas: bool = True


class TenantPortabilityBundleItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bundle_id: str
    tenant_id: str
    bundle_type: Literal["TENANT_PORTABILITY_EXPORT", "RETENTION_ARCHIVE"]
    status: Literal["COMPLETED", "FAILED"]
    manifest_sha256: str
    records_count: int
    retention_days_applied: int
    redacted_secrets_excluded: bool
    created_at: datetime


class CreatePortabilityBundleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bundle_type: Literal["TENANT_PORTABILITY_EXPORT", "RETENTION_ARCHIVE"] = (
        "TENANT_PORTABILITY_EXPORT"
    )
    include_workspaces: bool = True
    include_lifecycle_events: bool = True


class TenantRetentionRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dry_run: bool = True


class TenantRetentionRunResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str
    retention_days: int
    dry_run: bool
    expired_portability_bundles_count: int
    expired_knowledge_notes_count: int
    immutable_audit_events_preserved: int
    message_vi: str


class TenantLifecycleEventItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    tenant_id: str
    action_type: str
    summary_vi: str
    created_at: datetime


class TenantAdminWorkspaceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    context: TenantContextResponse
    memberships: list[TenantMembershipItem]
    resource_bindings_count_by_type: dict[str, int]
    portability_bundles: list[TenantPortabilityBundleItem]
    lifecycle_events: list[TenantLifecycleEventItem]


class CrossOrgAggregationItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str
    tenant_code: str
    tenant_name: str
    status: TenantStatus
    workspaces_count: int
    locations_count: int
    active_members_count: int
    sources_count: int
    docs_count: int
    jobs_today: int


class CrossOrgAggregationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope_note_vi: str
    permitted_tenants_count: int
    total_workspaces: int
    total_locations: int
    total_active_members: int
    items: list[CrossOrgAggregationItem]
