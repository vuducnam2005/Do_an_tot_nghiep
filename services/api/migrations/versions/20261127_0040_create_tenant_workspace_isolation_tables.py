"""Create TENANT-69 3NF tables: tenants, workspaces, memberships, active context, quotas, resource bindings, portability, lifecycle."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261127_0040"
down_revision = "20261127_0039"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tenants",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("tenant_code", sa.String(length=64), nullable=False, unique=True),
        sa.Column("tenant_name", sa.String(length=160), nullable=False),
        sa.Column("tier", sa.String(length=24), nullable=False, server_default=sa.text("'STANDARD_LOCAL'")),
        sa.Column("status", sa.String(length=24), nullable=False, server_default=sa.text("'ACTIVE'")),
        sa.Column(
            "isolation_mode",
            sa.String(length=36),
            nullable=False,
            server_default=sa.text("'SHARED_SCHEMA_TENANT_SCOPED'"),
        ),
        sa.Column("retention_days", sa.Integer(), nullable=False, server_default=sa.text("365")),
        sa.Column("primary_domain", sa.String(length=160), nullable=True),
        sa.Column("notes", sa.String(length=400), nullable=True),
        sa.Column(
            "created_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "tenant_code = lower(btrim(tenant_code)) AND char_length(tenant_code) >= 2",
            name="ck_tenants_code_norm",
        ),
        sa.CheckConstraint("tier IN ('STANDARD_LOCAL', 'FREE', 'PRO', 'ENTERPRISE')", name="ck_tenants_tier"),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'ONBOARDING', 'SUSPENDED', 'ARCHIVED')", name="ck_tenants_status"
        ),
        sa.CheckConstraint(
            "isolation_mode IN ('SHARED_SCHEMA_TENANT_SCOPED', 'DEDICATED_NAMESPACE_BOUND')",
            name="ck_tenants_isolation_mode",
        ),
        sa.CheckConstraint("retention_days BETWEEN 30 AND 3650", name="ck_tenants_retention_bounds"),
    )
    op.create_index("ix_tenants_status_updated", "tenants", ["status", "updated_at"])

    op.create_table(
        "tenant_workspaces",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("tenant_id", sa.BigInteger(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_code", sa.String(length=64), nullable=False),
        sa.Column("workspace_name", sa.String(length=140), nullable=False),
        sa.Column("workspace_type", sa.String(length=24), nullable=False, server_default=sa.text("'PRODUCTION'")),
        sa.Column(
            "bound_source_namespace",
            sa.String(length=64),
            nullable=False,
            server_default=sa.text("'default_retail'"),
        ),
        sa.Column("status", sa.String(length=24), nullable=False, server_default=sa.text("'ACTIVE'")),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "workspace_code", name="uq_tenant_workspaces_code"),
        sa.CheckConstraint(
            "workspace_code = lower(btrim(workspace_code)) AND char_length(workspace_code) >= 2",
            name="ck_tenant_workspaces_code_norm",
        ),
        sa.CheckConstraint(
            "workspace_type IN ('PRODUCTION', 'SANDBOX', 'REGIONAL_UNIT')", name="ck_tenant_workspaces_type"
        ),
        sa.CheckConstraint("status IN ('ACTIVE', 'ARCHIVED')", name="ck_tenant_workspaces_status"),
    )
    op.create_index("ix_tenant_workspaces_tenant_status", "tenant_workspaces", ["tenant_id", "status"])

    op.create_table(
        "tenant_memberships",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("tenant_id", sa.BigInteger(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("auth_users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tenant_role", sa.String(length=24), nullable=False, server_default=sa.text("'MEMBER'")),
        sa.Column(
            "default_workspace_id",
            sa.BigInteger(),
            sa.ForeignKey("tenant_workspaces.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("can_export_portability", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("can_cross_org_aggregate", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "granted_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", "user_id", name="uq_tenant_memberships_tenant_user"),
        sa.CheckConstraint(
            "tenant_role IN ('TENANT_OWNER', 'TENANT_ADMIN', 'MEMBER', 'CROSS_ORG_AUDITOR')",
            name="ck_tenant_memberships_role",
        ),
    )
    op.create_index("ix_tenant_memberships_user_active", "tenant_memberships", ["user_id", "is_active"])

    op.create_table(
        "tenant_user_active_contexts",
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("active_tenant_id", sa.BigInteger(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "active_workspace_id",
            sa.BigInteger(),
            sa.ForeignKey("tenant_workspaces.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("context_epoch", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("switched_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "tenant_quotas",
        sa.Column("tenant_id", sa.BigInteger(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("max_workspaces", sa.Integer(), nullable=False, server_default=sa.text("5")),
        sa.Column("max_users", sa.Integer(), nullable=False, server_default=sa.text("50")),
        sa.Column("max_locations", sa.Integer(), nullable=False, server_default=sa.text("20")),
        sa.Column("max_data_sources", sa.Integer(), nullable=False, server_default=sa.text("10")),
        sa.Column("max_knowledge_docs", sa.Integer(), nullable=False, server_default=sa.text("100")),
        sa.Column("max_ai_requests_per_day", sa.Integer(), nullable=False, server_default=sa.text("200")),
        sa.Column("max_jobs_per_day", sa.Integer(), nullable=False, server_default=sa.text("50")),
        sa.Column("enforce_quotas", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "updated_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("max_workspaces >= 1", name="ck_tenant_quotas_wsp"),
        sa.CheckConstraint("max_users >= 1", name="ck_tenant_quotas_users"),
        sa.CheckConstraint("max_locations >= 1", name="ck_tenant_quotas_locs"),
        sa.CheckConstraint("max_data_sources >= 1", name="ck_tenant_quotas_sources"),
        sa.CheckConstraint("max_knowledge_docs >= 1", name="ck_tenant_quotas_docs"),
        sa.CheckConstraint("max_ai_requests_per_day >= 1", name="ck_tenant_quotas_ai"),
        sa.CheckConstraint("max_jobs_per_day >= 1", name="ck_tenant_quotas_jobs"),
    )

    op.create_table(
        "tenant_resource_bindings",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("tenant_id", sa.BigInteger(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "workspace_id",
            sa.BigInteger(),
            sa.ForeignKey("tenant_workspaces.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("resource_type", sa.String(length=32), nullable=False),
        sa.Column("resource_ref_id", sa.String(length=128), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("resource_type", "resource_ref_id", name="uq_tenant_res_binding_type_ref"),
        sa.CheckConstraint(
            "resource_type IN ('SOURCE', 'JOB', 'KNOWLEDGE_DOC', 'AI_CACHE_NS', 'WEBHOOK', 'LOCATION', 'FORECAST_ARTIFACT', 'API_KEY')",
            name="ck_tenant_res_binding_type",
        ),
    )
    op.create_index(
        "ix_tenant_res_bindings_tenant_type",
        "tenant_resource_bindings",
        ["tenant_id", "resource_type", "is_active"],
    )

    op.create_table(
        "tenant_portability_bundles",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("tenant_id", sa.BigInteger(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "workspace_id",
            sa.BigInteger(),
            sa.ForeignKey("tenant_workspaces.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "bundle_type",
            sa.String(length=36),
            nullable=False,
            server_default=sa.text("'TENANT_PORTABILITY_EXPORT'"),
        ),
        sa.Column("status", sa.String(length=16), nullable=False, server_default=sa.text("'COMPLETED'")),
        sa.Column("archive_relpath", sa.String(length=300), nullable=False),
        sa.Column("manifest_sha256", sa.String(length=64), nullable=False),
        sa.Column("records_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("retention_days_applied", sa.Integer(), nullable=False, server_default=sa.text("365")),
        sa.Column("redacted_secrets_excluded", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "bundle_type IN ('TENANT_PORTABILITY_EXPORT', 'RETENTION_ARCHIVE')",
            name="ck_tenant_portability_type",
        ),
        sa.CheckConstraint("status IN ('COMPLETED', 'FAILED')", name="ck_tenant_portability_status"),
    )
    op.create_index("ix_tenant_portability_tenant_created", "tenant_portability_bundles", ["tenant_id", "created_at"])

    op.create_table(
        "tenant_lifecycle_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("tenant_id", sa.BigInteger(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "workspace_id",
            sa.BigInteger(),
            sa.ForeignKey("tenant_workspaces.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "actor_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("action_type", sa.String(length=36), nullable=False),
        sa.Column("summary_vi", sa.String(length=400), nullable=False),
        sa.Column("details_json", sa.Text(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "action_type IN ('ONBOARDED', 'WORKSPACE_CREATED', 'CONTEXT_SWITCHED', 'MEMBERSHIP_UPDATED', 'QUOTA_UPDATED', 'RESOURCE_BOUND', 'RETENTION_APPLIED', 'EXPORT_PORTABILITY_CREATED', 'CROSS_TENANT_SPOOF_BLOCKED', 'SUSPENDED', 'REACTIVATED')",
            name="ck_tenant_lifecycle_action",
        ),
    )
    op.create_index("ix_tenant_lifecycle_tenant_created", "tenant_lifecycle_events", ["tenant_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_tenant_lifecycle_tenant_created", table_name="tenant_lifecycle_events")
    op.drop_table("tenant_lifecycle_events")
    op.drop_index("ix_tenant_portability_tenant_created", table_name="tenant_portability_bundles")
    op.drop_table("tenant_portability_bundles")
    op.drop_index("ix_tenant_res_bindings_tenant_type", table_name="tenant_resource_bindings")
    op.drop_table("tenant_resource_bindings")
    op.drop_table("tenant_quotas")
    op.drop_table("tenant_user_active_contexts")
    op.drop_index("ix_tenant_memberships_user_active", table_name="tenant_memberships")
    op.drop_table("tenant_memberships")
    op.drop_index("ix_tenant_workspaces_tenant_status", table_name="tenant_workspaces")
    op.drop_table("tenant_workspaces")
    op.drop_index("ix_tenants_status_updated", table_name="tenants")
    op.drop_table("tenants")
