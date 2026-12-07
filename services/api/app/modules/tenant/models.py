"""SQLAlchemy 3NF models for multi-tenant organization, workspaces, memberships, quotas, bindings, portability & lifecycle audit (TENANT-69)."""

from __future__ import annotations

from datetime import datetime, timezone

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Tenant(Base):
    """Explicit organization / tenant security boundary independent of data-provenance source_namespace."""

    __tablename__ = "tenants"
    __table_args__ = (
        CheckConstraint(
            "tenant_code = lower(btrim(tenant_code)) AND char_length(tenant_code) >= 2",
            name="ck_tenants_code_norm",
        ),
        CheckConstraint(
            "tier IN ('STANDARD_LOCAL', 'FREE', 'PRO', 'ENTERPRISE')",
            name="ck_tenants_tier",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'ONBOARDING', 'SUSPENDED', 'ARCHIVED')",
            name="ck_tenants_status",
        ),
        CheckConstraint(
            "isolation_mode IN ('SHARED_SCHEMA_TENANT_SCOPED', 'DEDICATED_NAMESPACE_BOUND')",
            name="ck_tenants_isolation_mode",
        ),
        CheckConstraint(
            "retention_days BETWEEN 30 AND 3650",
            name="ck_tenants_retention_bounds",
        ),
        Index("ix_tenants_status_updated", "status", "updated_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    tenant_code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    tenant_name: Mapped[str] = mapped_column(String(160), nullable=False)
    tier: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="STANDARD_LOCAL",
        server_default=sa.text("'STANDARD_LOCAL'"),
    )
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="ACTIVE",
        server_default=sa.text("'ACTIVE'"),
    )
    isolation_mode: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
        default="SHARED_SCHEMA_TENANT_SCOPED",
        server_default=sa.text("'SHARED_SCHEMA_TENANT_SCOPED'"),
    )
    retention_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=365,
        server_default=sa.text("365"),
    )
    primary_domain: Mapped[str | None] = mapped_column(String(160), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(400), nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )

    workspaces: Mapped[list[TenantWorkspace]] = relationship(
        back_populates="tenant",
        cascade="all, delete-orphan",
    )


class TenantWorkspace(Base):
    """Explicit operational workspace under a Tenant referencing provenance source_namespace."""

    __tablename__ = "tenant_workspaces"
    __table_args__ = (
        UniqueConstraint("tenant_id", "workspace_code", name="uq_tenant_workspaces_code"),
        CheckConstraint(
            "workspace_code = lower(btrim(workspace_code)) AND char_length(workspace_code) >= 2",
            name="ck_tenant_workspaces_code_norm",
        ),
        CheckConstraint(
            "workspace_type IN ('PRODUCTION', 'SANDBOX', 'REGIONAL_UNIT')",
            name="ck_tenant_workspaces_type",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'ARCHIVED')",
            name="ck_tenant_workspaces_status",
        ),
        Index("ix_tenant_workspaces_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
    )
    workspace_code: Mapped[str] = mapped_column(String(64), nullable=False)
    workspace_name: Mapped[str] = mapped_column(String(140), nullable=False)
    workspace_type: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="PRODUCTION",
        server_default=sa.text("'PRODUCTION'"),
    )
    bound_source_namespace: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="default_retail",
        server_default=sa.text("'default_retail'"),
    )
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="ACTIVE",
        server_default=sa.text("'ACTIVE'"),
    )
    is_default: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )

    tenant: Mapped[Tenant] = relationship(back_populates="workspaces")


class TenantMembership(Base):
    """Explicit user-to-tenant authorization, default workspace, and cross-org / portability capabilities."""

    __tablename__ = "tenant_memberships"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", name="uq_tenant_memberships_tenant_user"),
        CheckConstraint(
            "tenant_role IN ('TENANT_OWNER', 'TENANT_ADMIN', 'MEMBER', 'CROSS_ORG_AUDITOR')",
            name="ck_tenant_memberships_role",
        ),
        Index("ix_tenant_memberships_user_active", "user_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    tenant_role: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="MEMBER",
        server_default=sa.text("'MEMBER'"),
    )
    default_workspace_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("tenant_workspaces.id", ondelete="SET NULL"),
        nullable=True,
    )
    can_export_portability: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    can_cross_org_aggregate: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
    )
    granted_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class TenantUserActiveContext(Base):
    """Persisted server-side active tenant & workspace selection per user."""

    __tablename__ = "tenant_user_active_contexts"

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    active_tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
    )
    active_workspace_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("tenant_workspaces.id", ondelete="SET NULL"),
        nullable=True,
    )
    context_epoch: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=sa.text("1"),
    )
    switched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class TenantQuota(Base):
    """Enforced per-tenant resource caps (billing lifecycle remains separated in SAAS-70)."""

    __tablename__ = "tenant_quotas"
    __table_args__ = (
        CheckConstraint("max_workspaces >= 1", name="ck_tenant_quotas_wsp"),
        CheckConstraint("max_users >= 1", name="ck_tenant_quotas_users"),
        CheckConstraint("max_locations >= 1", name="ck_tenant_quotas_locs"),
        CheckConstraint("max_data_sources >= 1", name="ck_tenant_quotas_sources"),
        CheckConstraint("max_knowledge_docs >= 1", name="ck_tenant_quotas_docs"),
        CheckConstraint("max_ai_requests_per_day >= 1", name="ck_tenant_quotas_ai"),
        CheckConstraint("max_jobs_per_day >= 1", name="ck_tenant_quotas_jobs"),
    )

    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tenants.id", ondelete="CASCADE"),
        primary_key=True,
    )
    max_workspaces: Mapped[int] = mapped_column(
        Integer, nullable=False, default=5, server_default=sa.text("5")
    )
    max_users: Mapped[int] = mapped_column(
        Integer, nullable=False, default=50, server_default=sa.text("50")
    )
    max_locations: Mapped[int] = mapped_column(
        Integer, nullable=False, default=20, server_default=sa.text("20")
    )
    max_data_sources: Mapped[int] = mapped_column(
        Integer, nullable=False, default=10, server_default=sa.text("10")
    )
    max_knowledge_docs: Mapped[int] = mapped_column(
        Integer, nullable=False, default=100, server_default=sa.text("100")
    )
    max_ai_requests_per_day: Mapped[int] = mapped_column(
        Integer, nullable=False, default=200, server_default=sa.text("200")
    )
    max_jobs_per_day: Mapped[int] = mapped_column(
        Integer, nullable=False, default=50, server_default=sa.text("50")
    )
    enforce_quotas: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
    )
    updated_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class TenantResourceBinding(Base):
    """Explicit ownership registry binding operational/AI/source/job/doc artifacts to a Tenant & Workspace."""

    __tablename__ = "tenant_resource_bindings"
    __table_args__ = (
        UniqueConstraint(
            "resource_type",
            "resource_ref_id",
            name="uq_tenant_res_binding_type_ref",
        ),
        CheckConstraint(
            "resource_type IN ('SOURCE', 'JOB', 'KNOWLEDGE_DOC', 'AI_CACHE_NS', 'WEBHOOK', 'LOCATION', 'FORECAST_ARTIFACT', 'API_KEY')",
            name="ck_tenant_res_binding_type",
        ),
        Index(
            "ix_tenant_res_bindings_tenant_type",
            "tenant_id",
            "resource_type",
            "is_active",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
    )
    workspace_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("tenant_workspaces.id", ondelete="SET NULL"),
        nullable=True,
    )
    resource_type: Mapped[str] = mapped_column(String(32), nullable=False)
    resource_ref_id: Mapped[str] = mapped_column(String(128), nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )


class TenantPortabilityBundle(Base):
    """Tenant-scoped secret-free export portability & retention archive metadata with SHA-256 verification."""

    __tablename__ = "tenant_portability_bundles"
    __table_args__ = (
        CheckConstraint(
            "bundle_type IN ('TENANT_PORTABILITY_EXPORT', 'RETENTION_ARCHIVE')",
            name="ck_tenant_portability_type",
        ),
        CheckConstraint(
            "status IN ('COMPLETED', 'FAILED')",
            name="ck_tenant_portability_status",
        ),
        Index("ix_tenant_portability_tenant_created", "tenant_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
    )
    workspace_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("tenant_workspaces.id", ondelete="SET NULL"),
        nullable=True,
    )
    bundle_type: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
        default="TENANT_PORTABILITY_EXPORT",
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="COMPLETED")
    archive_relpath: Mapped[str] = mapped_column(String(300), nullable=False)
    manifest_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    records_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    retention_days_applied: Mapped[int] = mapped_column(Integer, nullable=False, default=365)
    redacted_secrets_excluded: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )


class TenantLifecycleEvent(Base):
    """Append-only governance log tracking onboarding, context switch, quotas, exports, and blocked spoofs."""

    __tablename__ = "tenant_lifecycle_events"
    __table_args__ = (
        CheckConstraint(
            "action_type IN ('ONBOARDED', 'WORKSPACE_CREATED', 'CONTEXT_SWITCHED', 'MEMBERSHIP_UPDATED', 'QUOTA_UPDATED', 'RESOURCE_BOUND', 'RETENTION_APPLIED', 'EXPORT_PORTABILITY_CREATED', 'CROSS_TENANT_SPOOF_BLOCKED', 'SUSPENDED', 'REACTIVATED')",
            name="ck_tenant_lifecycle_action",
        ),
        Index("ix_tenant_lifecycle_tenant_created", "tenant_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    tenant_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
    )
    workspace_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("tenant_workspaces.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    action_type: Mapped[str] = mapped_column(String(36), nullable=False)
    summary_vi: Mapped[str] = mapped_column(String(400), nullable=False)
    details_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="{}",
        server_default=sa.text("'{}'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
