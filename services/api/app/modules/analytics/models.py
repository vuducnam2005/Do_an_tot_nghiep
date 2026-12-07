from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class BusinessTarget(Base):
    """Business revenue/orders/units target scoped by period, location, and category."""

    __tablename__ = "business_targets"
    __table_args__ = (
        CheckConstraint(
            "period_type IN ('MONTH', 'QUARTER', 'YEAR', 'CUSTOM')",
            name="ck_business_targets_period_type",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'ARCHIVED')",
            name="ck_business_targets_status",
        ),
        CheckConstraint(
            "period_end >= period_start",
            name="ck_business_targets_period_order",
        ),
        CheckConstraint(
            "target_revenue_vnd > 0",
            name="ck_business_targets_revenue_pos",
        ),
        CheckConstraint(
            "target_orders IS NULL OR target_orders > 0",
            name="ck_business_targets_orders_pos",
        ),
        CheckConstraint(
            "target_units IS NULL OR target_units > 0",
            name="ck_business_targets_units_pos",
        ),
        Index(
            "ix_business_targets_ns_status_dates",
            "source_namespace",
            "status",
            "period_start",
            "period_end",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    period_type: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default=text("'MONTH'"),
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    location_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    category: Mapped[str | None] = mapped_column(String(120), nullable=True)
    target_revenue_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    target_orders: Mapped[int | None] = mapped_column(Integer, nullable=True)
    target_units: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default=text("'ACTIVE'"),
    )
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class AnalyticsSavedView(Base):
    """User-saved or manager-shared filter and tab preset for Business Analytics."""

    __tablename__ = "analytics_saved_views"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "owner_user_id",
            "view_name",
            name="uq_analytics_saved_view_owner_name",
        ),
        Index(
            "ix_analytics_saved_views_ns_shared",
            "source_namespace",
            "is_shared",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    owner_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    view_name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_shared: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    filters_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class ReportTemplate(Base):
    """Saved report configuration with explicit versioning and location/role ACL."""

    __tablename__ = "report_templates"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "owner_user_id",
            "template_name",
            name="uq_report_templates_owner_name",
        ),
        CheckConstraint(
            "default_format IN ('xlsx', 'csv')",
            name="ck_report_templates_format",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'ARCHIVED')",
            name="ck_report_templates_status",
        ),
        CheckConstraint(
            "current_version >= 1",
            name="ck_report_templates_ver_pos",
        ),
        Index(
            "ix_report_templates_ns_status_shared",
            "source_namespace",
            "status",
            "is_shared",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    owner_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    template_name: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str | None] = mapped_column(String(400), nullable=True)
    report_type: Mapped[str] = mapped_column(String(48), nullable=False)
    default_format: Mapped[str] = mapped_column(
        String(12),
        nullable=False,
        server_default=text("'xlsx'"),
    )
    filters_json: Mapped[str] = mapped_column(Text, nullable=False)
    location_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    is_shared: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default=text("'ACTIVE'"),
    )
    current_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("1"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class ReportTemplateVersion(Base):
    """Immutable version snapshot recorded each time a report template is created or revised."""

    __tablename__ = "report_template_versions"
    __table_args__ = (
        UniqueConstraint(
            "template_id",
            "version_number",
            name="uq_report_template_versions_num",
        ),
        CheckConstraint(
            "version_number >= 1",
            name="ck_report_template_versions_pos",
        ),
        Index("ix_report_template_versions_tpl", "template_id", "version_number"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    template_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("report_templates.id", ondelete="CASCADE"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    report_type: Mapped[str] = mapped_column(String(48), nullable=False)
    default_format: Mapped[str] = mapped_column(String(12), nullable=False)
    filters_json: Mapped[str] = mapped_column(Text, nullable=False)
    change_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class ReportExportRun(Base):
    """Durable audit & artifact ledger for interactive, queued, and scheduled report exports."""

    __tablename__ = "report_export_runs"
    __table_args__ = (
        CheckConstraint(
            "export_format IN ('xlsx', 'csv')",
            name="ck_report_export_runs_format",
        ),
        CheckConstraint(
            "trigger_type IN ('INTERACTIVE', 'QUEUED_JOB', 'SCHEDULED_JOB')",
            name="ck_report_export_runs_trigger",
        ),
        CheckConstraint(
            "status IN ('QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED')",
            name="ck_report_export_runs_status",
        ),
        CheckConstraint(
            "delivery_status IN ('NOT_REQUESTED', 'PENDING', 'BLOCKED_SERVICE_DISABLED', "
            "'BLOCKED_POLICY_DISABLED', 'BLOCKED_RECIPIENT_NOT_AUTHORIZED', 'FAILED_PROVIDER', 'DELIVERED')",
            name="ck_report_export_runs_delivery_status",
        ),
        Index(
            "ix_report_export_runs_ns_created",
            "source_namespace",
            "created_at",
            "id",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    template_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("report_templates.id", ondelete="SET NULL"),
        nullable=True,
    )
    template_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    platform_job_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("platform_jobs.id", ondelete="SET NULL"),
        nullable=True,
    )
    report_type: Mapped[str] = mapped_column(String(48), nullable=False)
    report_title: Mapped[str] = mapped_column(String(180), nullable=False)
    export_format: Mapped[str] = mapped_column(String(12), nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(24), nullable=False)
    filters_json: Mapped[str] = mapped_column(Text, nullable=False)
    location_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    source_layer: Mapped[str | None] = mapped_column(String(32), nullable=True)
    data_classification: Mapped[str | None] = mapped_column(String(32), nullable=True)
    metric_registry_version: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        server_default=text("'1.0.0'"),
    )
    snapshot_token: Mapped[str | None] = mapped_column(String(128), nullable=True)
    snapshot_label: Mapped[str | None] = mapped_column(String(200), nullable=True)
    row_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    file_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    artifact_relpath: Mapped[str | None] = mapped_column(String(255), nullable=True)
    artifact_filename: Mapped[str | None] = mapped_column(String(160), nullable=True)
    artifact_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default=text("'QUEUED'"),
    )
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    delivery_status: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        server_default=text("'NOT_REQUESTED'"),
    )
    delivery_detail: Mapped[str | None] = mapped_column(String(500), nullable=True)
    requested_recipients_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class ReportDeliveryPolicy(Base):
    """Per-namespace email delivery authorization policy and recipient allowlist."""

    __tablename__ = "report_delivery_policies"
    __table_args__ = (
        UniqueConstraint("source_namespace", name="uq_report_delivery_policy_ns"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    is_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    authorized_recipients_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("'[]'"),
    )
    require_non_empty_rows: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )
    notes: Mapped[str | None] = mapped_column(String(400), nullable=True)
    updated_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class ReportDeliveryLog(Base):
    """Immutable audit log of report email delivery attempts; provider failures never mark DELIVERED."""

    __tablename__ = "report_delivery_logs"
    __table_args__ = (
        CheckConstraint(
            "delivery_status IN ('BLOCKED_SERVICE_DISABLED', 'BLOCKED_POLICY_DISABLED', "
            "'BLOCKED_RECIPIENT_NOT_AUTHORIZED', 'FAILED_PROVIDER', 'DELIVERED')",
            name="ck_report_delivery_logs_status",
        ),
        CheckConstraint(
            "delivery_status <> 'DELIVERED' OR delivered_at IS NOT NULL",
            name="ck_report_delivery_logs_delivered_ts",
        ),
        Index(
            "ix_report_delivery_logs_ns_created",
            "source_namespace",
            "attempted_at",
            "id",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    export_run_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("report_export_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    recipient_email: Mapped[str] = mapped_column(String(180), nullable=False)
    subject: Mapped[str] = mapped_column(String(240), nullable=False)
    delivery_status: Mapped[str] = mapped_column(String(40), nullable=False)
    status_reason: Mapped[str] = mapped_column(String(500), nullable=False)
    requested_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class DashboardLayout(Base):
    """User-owned or ACL-shared personalized dashboard layout with widget order/sizes and filters."""

    __tablename__ = "dashboard_layouts"
    __table_args__ = (
        CheckConstraint(
            "target_role IS NULL OR target_role IN ('admin', 'manager', 'analyst', 'viewer')",
            name="ck_dashboard_layouts_target_role",
        ),
        CheckConstraint(
            "share_mode IN ('PRIVATE', 'ROLES', 'USERS')",
            name="ck_dashboard_layouts_share_mode",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'ARCHIVED')",
            name="ck_dashboard_layouts_status",
        ),
        CheckConstraint(
            "current_version >= 1",
            name="ck_dashboard_layouts_version_pos",
        ),
        UniqueConstraint(
            "source_namespace",
            "owner_user_id",
            "layout_name",
            name="uq_dashboard_layouts_owner_name",
        ),
        Index(
            "ix_dashboard_layouts_ns_share_status",
            "source_namespace",
            "share_mode",
            "status",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    owner_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    layout_name: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str | None] = mapped_column(String(400), nullable=True)
    target_role: Mapped[str | None] = mapped_column(String(24), nullable=True)
    location_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    widgets_json: Mapped[str] = mapped_column(Text, nullable=False)
    filters_json: Mapped[str] = mapped_column(Text, nullable=False)
    share_mode: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default=text("'PRIVATE'"),
    )
    shared_roles_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("'[]'"),
    )
    shared_user_ids_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("'[]'"),
    )
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default=text("'ACTIVE'"),
    )
    current_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("1"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class DashboardLayoutVersion(Base):
    """Immutable version snapshot of a saved dashboard layout."""

    __tablename__ = "dashboard_layout_versions"
    __table_args__ = (
        CheckConstraint(
            "version_number >= 1",
            name="ck_dashboard_layout_versions_num_pos",
        ),
        UniqueConstraint(
            "layout_id",
            "version_number",
            name="uq_dashboard_layout_version_num",
        ),
        Index(
            "ix_dashboard_layout_versions_layout",
            "layout_id",
            "version_number",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    layout_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("dashboard_layouts.id", ondelete="CASCADE"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    widgets_json: Mapped[str] = mapped_column(Text, nullable=False)
    filters_json: Mapped[str] = mapped_column(Text, nullable=False)
    change_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class UserDashboardPreference(Base):
    """Per-user active dashboard layout selection per source namespace, resettable to executive default."""

    __tablename__ = "user_dashboard_preferences"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "source_namespace",
            name="uq_user_dashboard_pref_ns",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    active_layout_code: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        server_default=text("'preset_executive_default'"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class DashboardSnapshot(Base):
    """Authenticated ACL-scoped point-in-time dashboard snapshot view (sanitized, never public or secret-bearing)."""

    __tablename__ = "dashboard_snapshots"
    __table_args__ = (
        CheckConstraint(
            "share_mode IN ('PRIVATE', 'ROLES', 'USERS')",
            name="ck_dashboard_snapshots_share_mode",
        ),
        Index(
            "ix_dashboard_snapshots_ns_created",
            "source_namespace",
            "created_at",
            "id",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    owner_user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
    )
    snapshot_title: Mapped[str] = mapped_column(String(160), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    location_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    gold_snapshot_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    metric_registry_version: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        server_default=text("'1.0.0'"),
    )
    share_mode: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default=text("'PRIVATE'"),
    )
    shared_roles_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("'[]'"),
    )
    shared_user_ids_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        server_default=text("'[]'"),
    )
    widgets_json: Mapped[str] = mapped_column(Text, nullable=False)
    filters_json: Mapped[str] = mapped_column(Text, nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
