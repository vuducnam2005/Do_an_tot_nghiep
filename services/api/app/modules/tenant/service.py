"""Business service for TENANT-69: context switch, tenant/workspace provisioning, quotas, retention, portability & cross-org summary."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import secrets
import zipfile

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.knowledge_models import KnowledgeDocument
from app.core.config import Settings
from app.core.errors import (
    RolePermissionDeniedError,
    TenantAccessDeniedError,
    TenantConflictError,
    TenantNotFoundError,
    TenantQuotaExceededError,
    TenantValidationError,
    UserNotFoundError,
)
from app.modules.audit.models import CentralAuditEvent
from app.modules.audit.redaction import sanitize_audit_text
from app.modules.audit.writer import record_central_audit_event_safe
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.sources.models import DataSource
from app.modules.tenant.context import (
    DEFAULT_TENANT_CODE,
    TenantExecutionContext,
    compute_tenant_usage_counts,
    enforce_tenant_quota,
    ensure_default_tenant_in_tx,
    resolve_execution_tenant_context,
)
from app.modules.tenant.models import (
    Tenant,
    TenantLifecycleEvent,
    TenantMembership,
    TenantPortabilityBundle,
    TenantQuota,
    TenantResourceBinding,
    TenantUserActiveContext,
    TenantWorkspace,
)
from app.modules.tenant.saas_service import (
    _compute_period_usage_lines,
    _issue_invoice_for_period_in_tx,
    _sync_tenant_quota_to_plan,
    ensure_saas_plans_in_tx,
    ensure_tenant_saas_bootstrap_in_tx,
)
from app.modules.tenant.schemas import (
    AccessibleTenantSummary,
    CreatePortabilityBundleRequest,
    CreateTenantRequest,
    CreateWorkspaceRequest,
    CrossOrgAggregationItem,
    CrossOrgAggregationResponse,
    SwitchTenantContextRequest,
    TenantAdminWorkspaceResponse,
    TenantContextResponse,
    TenantLifecycleEventItem,
    TenantMembershipItem,
    TenantPortabilityBundleItem,
    TenantPublic,
    TenantQuotaPublic,
    TenantRetentionRunRequest,
    TenantRetentionRunResponse,
    TenantUsageSummary,
    TenantWorkspacePublic,
    UpdateTenantQuotaRequest,
    UpdateTenantRequest,
    UpsertTenantMembershipRequest,
)

_TIER_QUOTA_DEFAULTS: dict[str, dict[str, int]] = {
    "STANDARD_LOCAL": {
        "max_workspaces": 10,
        "max_users": 200,
        "max_locations": 50,
        "max_data_sources": 30,
        "max_knowledge_docs": 300,
        "max_ai_requests_per_day": 500,
        "max_jobs_per_day": 150,
    },
    "FREE": {
        "max_workspaces": 2,
        "max_users": 10,
        "max_locations": 3,
        "max_data_sources": 3,
        "max_knowledge_docs": 25,
        "max_ai_requests_per_day": 50,
        "max_jobs_per_day": 20,
    },
    "PRO": {
        "max_workspaces": 10,
        "max_users": 100,
        "max_locations": 30,
        "max_data_sources": 25,
        "max_knowledge_docs": 250,
        "max_ai_requests_per_day": 500,
        "max_jobs_per_day": 120,
    },
    "ENTERPRISE": {
        "max_workspaces": 50,
        "max_users": 1000,
        "max_locations": 250,
        "max_data_sources": 100,
        "max_knowledge_docs": 1500,
        "max_ai_requests_per_day": 5000,
        "max_jobs_per_day": 1000,
    },
}

_FORBIDDEN_PORTABILITY_TOKENS = (
    "password_hash",
    "totp_secret",
    "secret_ciphertext",
    "webhook_secret",
    "billing_secret",
    "recovery_code",
    "token_hash",
    "client_secret",
    "database_url",
    "private_key",
    "argon2",
)
_SECRET_LEAK_RE = re.compile(
    r"(AIzaSy[0-9A-Za-z_-]{12,}|rdai_live_[0-9a-f]{12,}|ses_[0-9a-f]{16,}|Bearer\s+[A-Za-z0-9._~+/=-]{8,}|-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----)",
    re.IGNORECASE,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(8)}"


def _portability_root(settings: Settings) -> Path:
    return (settings.lakehouse_dir.parent / "tenant_bundles").resolve()


def _to_tenant_public(row: Tenant) -> TenantPublic:
    return TenantPublic(
        tenant_id=row.public_id,
        tenant_code=row.tenant_code,
        tenant_name=row.tenant_name,
        tier=row.tier,  # type: ignore[arg-type]
        status=row.status,  # type: ignore[arg-type]
        isolation_mode=row.isolation_mode,  # type: ignore[arg-type]
        retention_days=int(row.retention_days),
        primary_domain=row.primary_domain,
        notes=row.notes,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _to_workspace_public(row: TenantWorkspace, *, tenant_public_id: str) -> TenantWorkspacePublic:
    return TenantWorkspacePublic(
        workspace_id=row.public_id,
        tenant_id=tenant_public_id,
        workspace_code=row.workspace_code,
        workspace_name=row.workspace_name,
        workspace_type=row.workspace_type,  # type: ignore[arg-type]
        bound_source_namespace=row.bound_source_namespace,
        status=row.status,  # type: ignore[arg-type]
        is_default=bool(row.is_default),
        created_at=row.created_at,
    )


def _append_lifecycle_event(
    session: Session,
    *,
    tenant_id: int,
    workspace_id: int | None,
    actor_user_id: int | None,
    action_type: str,
    summary_vi: str,
    details: dict[str, object] | None = None,
) -> TenantLifecycleEvent:
    row = TenantLifecycleEvent(
        public_id=_gen_id("tevt"),
        tenant_id=tenant_id,
        workspace_id=workspace_id,
        actor_user_id=actor_user_id,
        action_type=action_type,
        summary_vi=summary_vi[:400],
        details_json=json.dumps(details or {}, ensure_ascii=False),
    )
    session.add(row)
    session.flush()
    return row


def _resolve_target_tenant_for_management(
    session: Session,
    *,
    current_user: AuthUserPublic,
    tenant_public_id: str,
    require_owner_or_admin: bool = True,
) -> tuple[Tenant, TenantMembership]:
    tenant = session.scalar(select(Tenant).where(Tenant.public_id == tenant_public_id))
    if tenant is None:
        raise TenantNotFoundError(
            "Không tìm thấy đơn vị tổ chức được chỉ định.",
            error_code="TENANT_NOT_FOUND",
        )
    membership = session.scalar(
        select(TenantMembership).where(
            TenantMembership.tenant_id == tenant.id,
            TenantMembership.user_id == current_user.id,
            TenantMembership.is_active.is_(True),
        )
    )
    if membership is None:
        raise TenantAccessDeniedError(
            "Bạn không phải thành viên hoạt động của đơn vị tổ chức này.",
            error_code="TENANT_CROSS_ACCESS_DENIED",
        )
    if current_user.role == "viewer":
        raise RolePermissionDeniedError(
            "Vai trò hiện tại chỉ có quyền xem, không được quản trị đơn vị tổ chức."
        )
    if require_owner_or_admin:
        is_tenant_manager = membership.tenant_role in {"TENANT_OWNER", "TENANT_ADMIN"}
        if not (current_user.is_admin or is_tenant_manager):
            raise RolePermissionDeniedError(
                "Thao tác này yêu cầu quyền chủ sở hữu hoặc quản trị viên đơn vị tổ chức."
            )
    return tenant, membership


def _build_context_response(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    exec_ctx: TenantExecutionContext,
) -> TenantContextResponse:
    tenant = session.get(Tenant, exec_ctx.tenant_db_id)
    workspace = session.get(TenantWorkspace, exec_ctx.workspace_db_id)
    if tenant is None or workspace is None:
        raise TenantNotFoundError()

    memberships = list(
        session.scalars(
            select(TenantMembership)
            .where(
                TenantMembership.user_id == current_user.id,
                TenantMembership.is_active.is_(True),
            )
            .order_by(TenantMembership.id.asc())
        )
    )
    tenant_ids = [m.tenant_id for m in memberships]
    tenant_rows = {
        t.id: t
        for t in session.scalars(select(Tenant).where(Tenant.id.in_(tenant_ids)))
    } if tenant_ids else {}

    accessible: list[AccessibleTenantSummary] = []
    any_cross_org = False
    for mem in memberships:
        t_row = tenant_rows.get(mem.tenant_id)
        if t_row is None:
            continue
        if mem.can_cross_org_aggregate:
            any_cross_org = True
        accessible.append(
            AccessibleTenantSummary(
                tenant_id=t_row.public_id,
                tenant_code=t_row.tenant_code,
                tenant_name=t_row.tenant_name,
                tier=t_row.tier,  # type: ignore[arg-type]
                status=t_row.status,  # type: ignore[arg-type]
                tenant_role=mem.tenant_role,  # type: ignore[arg-type]
                can_export_portability=bool(mem.can_export_portability),
                can_cross_org_aggregate=bool(mem.can_cross_org_aggregate),
            )
        )

    ws_rows = list(
        session.scalars(
            select(TenantWorkspace)
            .where(
                TenantWorkspace.tenant_id == tenant.id,
                TenantWorkspace.status == "ACTIVE",
            )
            .order_by(TenantWorkspace.is_default.desc(), TenantWorkspace.id.asc())
        )
    )

    quota = session.get(TenantQuota, tenant.id)
    if quota is None:
        defaults = _TIER_QUOTA_DEFAULTS.get(tenant.tier, _TIER_QUOTA_DEFAULTS["PRO"])
        quota = TenantQuota(tenant_id=tenant.id, **defaults, enforce_quotas=True)
        session.add(quota)
        session.flush()

    usage_dict = compute_tenant_usage_counts(
        session,
        tenant_id=tenant.id,
        tenant_code=tenant.tenant_code,
    )
    can_manage = (
        current_user.role != "viewer"
        and (
            current_user.is_admin
            or exec_ctx.tenant_role in {"TENANT_OWNER", "TENANT_ADMIN"}
        )
    )

    return TenantContextResponse(
        active_tenant=_to_tenant_public(tenant),
        active_workspace=_to_workspace_public(workspace, tenant_public_id=tenant.public_id),
        membership_role=exec_ctx.tenant_role,  # type: ignore[arg-type]
        context_epoch=exec_ctx.context_epoch,
        can_manage_tenant=can_manage,
        can_export_portability=bool(exec_ctx.can_export_portability or current_user.is_admin),
        cross_org_aggregation_allowed=bool(any_cross_org),
        isolation_note_vi=(
            "Ranh giới tổ chức và không gian làm việc được thực thi độc lập phía máy chủ; "
            "nhãn nguồn dữ liệu chỉ phục vụ truy vết xuất xứ."
        ),
        accessible_tenants=accessible,
        workspaces_in_active_tenant=[
            _to_workspace_public(ws, tenant_public_id=tenant.public_id) for ws in ws_rows
        ],
        quota=TenantQuotaPublic(
            max_workspaces=int(quota.max_workspaces),
            max_users=int(quota.max_users),
            max_locations=int(quota.max_locations),
            max_data_sources=int(quota.max_data_sources),
            max_knowledge_docs=int(quota.max_knowledge_docs),
            max_ai_requests_per_day=int(quota.max_ai_requests_per_day),
            max_jobs_per_day=int(quota.max_jobs_per_day),
            enforce_quotas=bool(quota.enforce_quotas),
        ),
        usage=TenantUsageSummary(**usage_dict),
    )


def get_tenant_context(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> TenantContextResponse:
    exec_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
        allow_suspended=True,
    )
    assert exec_ctx is not None
    return _build_context_response(
        session,
        settings=settings,
        current_user=current_user,
        exec_ctx=exec_ctx,
    )


def switch_tenant_context(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: SwitchTenantContextRequest,
    client_ip: str | None = None,
) -> TenantContextResponse:
    ensure_default_tenant_in_tx(session, settings=settings)
    target_tenant = session.scalar(
        select(Tenant).where(Tenant.public_id == payload.tenant_id.strip())
    )
    if target_tenant is None:
        raise TenantNotFoundError(
            "Không tìm thấy đơn vị tổ chức muốn chuyển sang.",
            error_code="TENANT_NOT_FOUND",
        )
    membership = session.scalar(
        select(TenantMembership).where(
            TenantMembership.tenant_id == target_tenant.id,
            TenantMembership.user_id == current_user.id,
            TenantMembership.is_active.is_(True),
        )
    )
    if membership is None:
        raise TenantAccessDeniedError(
            "Bạn không có tư cách thành viên hoạt động tại đơn vị tổ chức đích.",
            error_code="TENANT_CROSS_ACCESS_DENIED",
        )
    if target_tenant.status in {"SUSPENDED", "ARCHIVED"}:
        raise TenantAccessDeniedError(
            "Không thể chuyển vào đơn vị tổ chức đang tạm khóa hoặc lưu trữ.",
            error_code="TENANT_SUSPENDED",
        )

    target_ws: TenantWorkspace | None = None
    if payload.workspace_id:
        target_ws = session.scalar(
            select(TenantWorkspace).where(TenantWorkspace.public_id == payload.workspace_id.strip())
        )
        if target_ws is None:
            raise TenantNotFoundError(
                "Không tìm thấy không gian làm việc yêu cầu.",
                error_code="TENANT_WORKSPACE_NOT_FOUND",
            )
        if target_ws.tenant_id != target_tenant.id:
            raise TenantAccessDeniedError(
                "Không gian làm việc không thuộc về đơn vị tổ chức đích.",
                error_code="TENANT_WORKSPACE_MISMATCH",
            )
        if target_ws.status != "ACTIVE":
            raise TenantAccessDeniedError(
                "Không gian làm việc đã lưu trữ không thể kích hoạt.",
                error_code="TENANT_WORKSPACE_INACTIVE",
            )
    else:
        target_ws = session.scalar(
            select(TenantWorkspace)
            .where(
                TenantWorkspace.tenant_id == target_tenant.id,
                TenantWorkspace.status == "ACTIVE",
            )
            .order_by(TenantWorkspace.is_default.desc(), TenantWorkspace.id.asc())
        )
        if target_ws is None:
            raise TenantNotFoundError(
                "Đơn vị tổ chức chưa có không gian làm việc hoạt động.",
                error_code="TENANT_WORKSPACE_NOT_FOUND",
            )

    active_ctx = session.get(TenantUserActiveContext, current_user.id)
    if active_ctx is None:
        active_ctx = TenantUserActiveContext(
            user_id=current_user.id,
            active_tenant_id=target_tenant.id,
            active_workspace_id=target_ws.id,
            context_epoch=1,
            switched_at=_utc_now(),
        )
        session.add(active_ctx)
    else:
        active_ctx.active_tenant_id = target_tenant.id
        active_ctx.active_workspace_id = target_ws.id
        active_ctx.context_epoch = int(active_ctx.context_epoch) + 1
        active_ctx.switched_at = _utc_now()
    session.flush()

    _append_lifecycle_event(
        session,
        tenant_id=target_tenant.id,
        workspace_id=target_ws.id,
        actor_user_id=current_user.id,
        action_type="CONTEXT_SWITCHED",
        summary_vi=f"Chuyển ngữ cảnh làm việc sang '{target_tenant.tenant_name}' / '{target_ws.workspace_name}'.",
        details={
            "tenant_id": target_tenant.public_id,
            "workspace_id": target_ws.public_id,
            "context_epoch": int(active_ctx.context_epoch),
        },
    )
    record_central_audit_event_safe(
        session,
        source_namespace=target_ws.bound_source_namespace,
        event_domain="ACCESS_CONTROL",
        event_action="TENANT_CONTEXT_SWITCHED",
        summary_vi=f"Người dùng chuyển ngữ cảnh tổ chức sang {target_tenant.tenant_code}/{target_ws.workspace_code}.",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="TENANT",
        target_id=target_tenant.public_id,
        client_ip=client_ip,
    )

    exec_ctx = TenantExecutionContext(
        tenant_db_id=int(target_tenant.id),
        tenant_public_id=target_tenant.public_id,
        tenant_code=target_tenant.tenant_code,
        tenant_name=target_tenant.tenant_name,
        tenant_tier=target_tenant.tier,
        tenant_status=target_tenant.status,
        workspace_db_id=int(target_ws.id),
        workspace_public_id=target_ws.public_id,
        workspace_code=target_ws.workspace_code,
        workspace_name=target_ws.workspace_name,
        bound_source_namespace=target_ws.bound_source_namespace,
        tenant_role=membership.tenant_role,
        can_export_portability=bool(membership.can_export_portability),
        can_cross_org_aggregate=bool(membership.can_cross_org_aggregate),
        context_epoch=int(active_ctx.context_epoch),
        cache_scope_key=f"{target_tenant.public_id}:{target_ws.public_id}",
    )
    return _build_context_response(
        session,
        settings=settings,
        current_user=current_user,
        exec_ctx=exec_ctx,
    )


def get_tenant_admin_workspace(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> TenantAdminWorkspaceResponse:
    if current_user.role == "viewer":
        raise RolePermissionDeniedError(
            "Vai trò hiện tại không có quyền mở màn hình quản trị tổ chức."
        )
    exec_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
        allow_suspended=True,
    )
    assert exec_ctx is not None
    if not (
        current_user.is_admin
        or exec_ctx.tenant_role in {"TENANT_OWNER", "TENANT_ADMIN"}
    ):
        raise RolePermissionDeniedError(
            "Bạn chưa được phân quyền quản trị tại đơn vị tổ chức hiện tại."
        )

    context_resp = _build_context_response(
        session,
        settings=settings,
        current_user=current_user,
        exec_ctx=exec_ctx,
    )

    mem_rows = list(
        session.scalars(
            select(TenantMembership)
            .where(TenantMembership.tenant_id == exec_ctx.tenant_db_id)
            .order_by(TenantMembership.id.asc())
        )
    )
    user_ids = [m.user_id for m in mem_rows]
    user_map = {
        u.id: u for u in session.scalars(select(AuthUser).where(AuthUser.id.in_(user_ids)))
    } if user_ids else {}
    ws_map = {
        ws.id: ws.public_id
        for ws in session.scalars(
            select(TenantWorkspace).where(TenantWorkspace.tenant_id == exec_ctx.tenant_db_id)
        )
    }

    memberships_out: list[TenantMembershipItem] = []
    for mem in mem_rows:
        u = user_map.get(mem.user_id)
        if u is None:
            continue
        memberships_out.append(
            TenantMembershipItem(
                membership_id=mem.public_id,
                tenant_id=exec_ctx.tenant_public_id,
                user_id=int(u.id),
                username=u.username,
                display_name=u.display_name,
                global_role=u.role,
                tenant_role=mem.tenant_role,  # type: ignore[arg-type]
                default_workspace_id=(
                    ws_map.get(mem.default_workspace_id)
                    if mem.default_workspace_id is not None
                    else None
                ),
                can_export_portability=bool(mem.can_export_portability),
                can_cross_org_aggregate=bool(mem.can_cross_org_aggregate),
                is_active=bool(mem.is_active),
                updated_at=mem.updated_at,
            )
        )

    binding_counts_rows = session.execute(
        select(
            TenantResourceBinding.resource_type,
            func.count(TenantResourceBinding.id),
        )
        .where(
            TenantResourceBinding.tenant_id == exec_ctx.tenant_db_id,
            TenantResourceBinding.is_active.is_(True),
        )
        .group_by(TenantResourceBinding.resource_type)
    ).all()
    resource_counts = {str(rtype): int(cnt) for rtype, cnt in binding_counts_rows}

    bundles = list(
        session.scalars(
            select(TenantPortabilityBundle)
            .where(TenantPortabilityBundle.tenant_id == exec_ctx.tenant_db_id)
            .order_by(TenantPortabilityBundle.created_at.desc(), TenantPortabilityBundle.id.desc())
            .limit(20)
        )
    )
    events = list(
        session.scalars(
            select(TenantLifecycleEvent)
            .where(TenantLifecycleEvent.tenant_id == exec_ctx.tenant_db_id)
            .order_by(TenantLifecycleEvent.created_at.desc(), TenantLifecycleEvent.id.desc())
            .limit(40)
        )
    )

    return TenantAdminWorkspaceResponse(
        context=context_resp,
        memberships=memberships_out,
        resource_bindings_count_by_type=resource_counts,
        portability_bundles=[
            TenantPortabilityBundleItem(
                bundle_id=b.public_id,
                tenant_id=exec_ctx.tenant_public_id,
                bundle_type=b.bundle_type,  # type: ignore[arg-type]
                status=b.status,  # type: ignore[arg-type]
                manifest_sha256=b.manifest_sha256,
                records_count=int(b.records_count),
                retention_days_applied=int(b.retention_days_applied),
                redacted_secrets_excluded=bool(b.redacted_secrets_excluded),
                created_at=b.created_at,
            )
            for b in bundles
        ],
        lifecycle_events=[
            TenantLifecycleEventItem(
                event_id=e.public_id,
                tenant_id=exec_ctx.tenant_public_id,
                action_type=e.action_type,
                summary_vi=e.summary_vi,
                created_at=e.created_at,
            )
            for e in events
        ],
    )


def create_tenant_with_workspace(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateTenantRequest,
    client_ip: str | None = None,
) -> TenantContextResponse:
    if not current_user.is_admin or current_user.role != "admin":
        raise RolePermissionDeniedError("Chỉ quản trị viên hệ thống mới được khởi tạo đơn vị tổ chức mới.")

    ensure_default_tenant_in_tx(session, settings=settings)
    dup = session.scalar(select(Tenant).where(Tenant.tenant_code == payload.tenant_code))
    if dup is not None:
        raise TenantConflictError(
            f"Mã đơn vị tổ chức '{payload.tenant_code}' đã tồn tại.",
            error_code="TENANT_CODE_EXISTS",
        )

    tenant = Tenant(
        public_id=_gen_id("ten"),
        tenant_code=payload.tenant_code,
        tenant_name=payload.tenant_name,
        tier=payload.tier,
        status="ACTIVE",
        isolation_mode=payload.isolation_mode,
        retention_days=payload.retention_days,
        primary_domain=payload.primary_domain.strip() if payload.primary_domain else None,
        notes=payload.notes.strip() if payload.notes else None,
        created_by_user_id=current_user.id,
    )
    session.add(tenant)
    session.flush()

    defaults = _TIER_QUOTA_DEFAULTS.get(payload.tier, _TIER_QUOTA_DEFAULTS["PRO"])
    quota = TenantQuota(
        tenant_id=tenant.id,
        **defaults,
        enforce_quotas=True,
        updated_by_user_id=current_user.id,
    )
    session.add(quota)

    workspace = TenantWorkspace(
        public_id=_gen_id("wsp"),
        tenant_id=tenant.id,
        workspace_code="main",
        workspace_name=payload.initial_workspace_name,
        workspace_type="PRODUCTION",
        bound_source_namespace=payload.initial_source_namespace,
        status="ACTIVE",
        is_default=True,
    )
    session.add(workspace)
    session.flush()

    can_cross = getattr(current_user, "location_access_mode", "ALL_LOCATIONS") == "ALL_LOCATIONS"
    membership = TenantMembership(
        public_id=_gen_id("tmem"),
        tenant_id=tenant.id,
        user_id=current_user.id,
        tenant_role="TENANT_OWNER",
        default_workspace_id=workspace.id,
        can_export_portability=True,
        can_cross_org_aggregate=bool(can_cross),
        is_active=True,
        granted_by_user_id=current_user.id,
    )
    session.add(membership)
    session.flush()
    ensure_tenant_saas_bootstrap_in_tx(session, tenant=tenant)

    active_ctx = session.get(TenantUserActiveContext, current_user.id)
    if active_ctx is None:
        active_ctx = TenantUserActiveContext(
            user_id=current_user.id,
            active_tenant_id=tenant.id,
            active_workspace_id=workspace.id,
            context_epoch=1,
            switched_at=_utc_now(),
        )
        session.add(active_ctx)
    else:
        active_ctx.active_tenant_id = tenant.id
        active_ctx.active_workspace_id = workspace.id
        active_ctx.context_epoch = int(active_ctx.context_epoch) + 1
        active_ctx.switched_at = _utc_now()
    session.flush()

    _append_lifecycle_event(
        session,
        tenant_id=tenant.id,
        workspace_id=workspace.id,
        actor_user_id=current_user.id,
        action_type="ONBOARDED",
        summary_vi=f"Khởi tạo đơn vị tổ chức '{tenant.tenant_name}' và không gian '{workspace.workspace_name}'.",
        details={
            "tenant_id": tenant.public_id,
            "tenant_code": tenant.tenant_code,
            "tier": tenant.tier,
            "bound_source_namespace": workspace.bound_source_namespace,
        },
    )
    record_central_audit_event_safe(
        session,
        source_namespace=workspace.bound_source_namespace,
        event_domain="ACCESS_CONTROL",
        event_action="TENANT_ONBOARDED",
        summary_vi=f"Khởi tạo đơn vị tổ chức mới '{tenant.tenant_code}'.",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="TENANT",
        target_id=tenant.public_id,
        client_ip=client_ip,
    )

    exec_ctx = TenantExecutionContext(
        tenant_db_id=int(tenant.id),
        tenant_public_id=tenant.public_id,
        tenant_code=tenant.tenant_code,
        tenant_name=tenant.tenant_name,
        tenant_tier=tenant.tier,
        tenant_status=tenant.status,
        workspace_db_id=int(workspace.id),
        workspace_public_id=workspace.public_id,
        workspace_code=workspace.workspace_code,
        workspace_name=workspace.workspace_name,
        bound_source_namespace=workspace.bound_source_namespace,
        tenant_role=membership.tenant_role,
        can_export_portability=True,
        can_cross_org_aggregate=bool(membership.can_cross_org_aggregate),
        context_epoch=int(active_ctx.context_epoch),
        cache_scope_key=f"{tenant.public_id}:{workspace.public_id}",
    )
    return _build_context_response(
        session,
        settings=settings,
        current_user=current_user,
        exec_ctx=exec_ctx,
    )


def update_tenant(
    session: Session,
    *,
    current_user: AuthUserPublic,
    tenant_public_id: str,
    payload: UpdateTenantRequest,
    client_ip: str | None = None,
) -> TenantPublic:
    tenant, _ = _resolve_target_tenant_for_management(
        session,
        current_user=current_user,
        tenant_public_id=tenant_public_id,
        require_owner_or_admin=True,
    )
    prev_status = tenant.status
    if payload.tenant_name is not None:
        cleaned = payload.tenant_name.strip()
        if len(cleaned) < 2:
            raise TenantValidationError("Tên đơn vị tổ chức quá ngắn.")
        tenant.tenant_name = cleaned
    if payload.tier is not None and payload.tier != tenant.tier:
        if not current_user.is_admin and "saas:manage" not in current_user.permissions:
            raise RolePermissionDeniedError(
                "Thao tác thay đổi bậc gói dịch vụ yêu cầu quyền quản trị gói thuê bao (saas:manage)."
            )
        plans = ensure_saas_plans_in_tx(session)
        _cur_plan, sub, _bpc, _brand = ensure_tenant_saas_bootstrap_in_tx(session, tenant=tenant)
        target_plan = plans.get(payload.tier)
        if target_plan is None:
            raise TenantValidationError("Mã gói dịch vụ không hợp lệ.")
        if int(sub.plan_id) != int(target_plan.id):
            sub.plan_id = target_plan.id
            if int(target_plan.monthly_price_vnd) > 0 or int(target_plan.yearly_price_vnd) > 0:
                sub.live_billing_verified = False
            sub.updated_at = _utc_now()
        _sync_tenant_quota_to_plan(
            session,
            tenant=tenant,
            plan=target_plan,
            actor_user_id=current_user.id,
        )
        usage_lines = _compute_period_usage_lines(
            session,
            tenant=tenant,
            plan=target_plan,
            period_start=sub.current_period_start,
            period_end=sub.current_period_end,
        )
        _issue_invoice_for_period_in_tx(
            session,
            tenant=tenant,
            sub=sub,
            plan=target_plan,
            usage_lines=usage_lines,
        )
    if payload.status is not None:
        if tenant.tenant_code == DEFAULT_TENANT_CODE and payload.status in {"SUSPENDED", "ARCHIVED"}:
            raise TenantConflictError(
                "Không thể tạm khóa hoặc lưu trữ tổ chức mặc định của hệ thống.",
                error_code="DEFAULT_TENANT_PROTECTED",
            )
        tenant.status = payload.status
    if payload.retention_days is not None:
        tenant.retention_days = int(payload.retention_days)
    if payload.primary_domain is not None:
        tenant.primary_domain = payload.primary_domain.strip() or None
    if payload.notes is not None:
        tenant.notes = payload.notes.strip() or None
    tenant.updated_at = _utc_now()
    session.flush()

    if payload.status is not None and payload.status != prev_status:
        action = "SUSPENDED" if payload.status in {"SUSPENDED", "ARCHIVED"} else "REACTIVATED"
        _append_lifecycle_event(
            session,
            tenant_id=tenant.id,
            workspace_id=None,
            actor_user_id=current_user.id,
            action_type=action,
            summary_vi=f"Chuyển trạng thái đơn vị tổ chức '{tenant.tenant_code}' từ {prev_status} sang {tenant.status}.",
        )
        record_central_audit_event_safe(
            session,
            source_namespace="default_retail",
            event_domain="ACCESS_CONTROL",
            event_action=f"TENANT_{action}",
            summary_vi=f"Cập nhật trạng thái tổ chức {tenant.tenant_code}: {prev_status} -> {tenant.status}.",
            severity="WARNING" if action == "SUSPENDED" else "INFO",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            target_type="TENANT",
            target_id=tenant.public_id,
            client_ip=client_ip,
        )
    return _to_tenant_public(tenant)


def create_workspace(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    tenant_public_id: str,
    payload: CreateWorkspaceRequest,
) -> TenantWorkspacePublic:
    tenant, membership = _resolve_target_tenant_for_management(
        session,
        current_user=current_user,
        tenant_public_id=tenant_public_id,
        require_owner_or_admin=True,
    )
    if tenant.status in {"SUSPENDED", "ARCHIVED"}:
        raise TenantAccessDeniedError(
            "Không thể tạo không gian làm việc trong tổ chức đang tạm khóa.",
            error_code="TENANT_SUSPENDED",
        )

    exec_ctx = resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
        explicit_tenant_id=tenant.public_id,
    )
    enforce_tenant_quota(session, tenant_ctx=exec_ctx, resource_kind="workspace")

    dup = session.scalar(
        select(TenantWorkspace).where(
            TenantWorkspace.tenant_id == tenant.id,
            TenantWorkspace.workspace_code == payload.workspace_code,
        )
    )
    if dup is not None:
        raise TenantConflictError(
            f"Mã không gian '{payload.workspace_code}' đã tồn tại trong đơn vị tổ chức này.",
            error_code="WORKSPACE_CODE_EXISTS",
        )

    ws = TenantWorkspace(
        public_id=_gen_id("wsp"),
        tenant_id=tenant.id,
        workspace_code=payload.workspace_code,
        workspace_name=payload.workspace_name.strip(),
        workspace_type=payload.workspace_type,
        bound_source_namespace=payload.bound_source_namespace,
        status="ACTIVE",
        is_default=False,
    )
    session.add(ws)
    session.flush()

    _append_lifecycle_event(
        session,
        tenant_id=tenant.id,
        workspace_id=ws.id,
        actor_user_id=current_user.id,
        action_type="WORKSPACE_CREATED",
        summary_vi=f"Tạo không gian làm việc '{ws.workspace_name}' ({ws.workspace_code}).",
        details={
            "workspace_id": ws.public_id,
            "workspace_type": ws.workspace_type,
            "actor_role": membership.tenant_role,
        },
    )
    return _to_workspace_public(ws, tenant_public_id=tenant.public_id)


def upsert_tenant_membership(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    tenant_public_id: str,
    payload: UpsertTenantMembershipRequest,
    client_ip: str | None = None,
) -> TenantMembershipItem:
    tenant, actor_membership = _resolve_target_tenant_for_management(
        session,
        current_user=current_user,
        tenant_public_id=tenant_public_id,
        require_owner_or_admin=True,
    )
    is_global_admin = bool(current_user.is_admin and current_user.role == "admin")
    is_owner = bool(actor_membership is not None and actor_membership.tenant_role == "TENANT_OWNER")
    if not is_global_admin and not is_owner:
        if payload.user_id == current_user.id:
            raise RolePermissionDeniedError(
                "Quản trị viên tổ chức không thể tự thay đổi hoặc tự nâng quyền thành viên của chính mình."
            )
        if (
            payload.tenant_role == "TENANT_OWNER"
            or payload.can_export_portability
            or payload.can_cross_org_aggregate
        ):
            raise RolePermissionDeniedError(
                "Chỉ chủ sở hữu tổ chức hoặc quản trị viên hệ thống mới được cấp quyền TENANT_OWNER, xuất dữ liệu hoặc tổng hợp liên tổ chức."
            )
    target_user = session.get(AuthUser, payload.user_id)
    if target_user is None:
        raise UserNotFoundError("Không tìm thấy tài khoản người dùng được phân quyền.")

    default_ws_id: int | None = None
    default_ws_pub: str | None = None
    if payload.default_workspace_id:
        ws = session.scalar(
            select(TenantWorkspace).where(
                TenantWorkspace.public_id == payload.default_workspace_id.strip()
            )
        )
        if ws is None:
            raise TenantNotFoundError(
                "Không tìm thấy không gian làm việc mặc định.",
                error_code="TENANT_WORKSPACE_NOT_FOUND",
            )
        if ws.tenant_id != tenant.id:
            raise TenantAccessDeniedError(
                "Không gian làm việc chỉ định không thuộc đơn vị tổ chức này.",
                error_code="TENANT_WORKSPACE_MISMATCH",
            )
        default_ws_id = ws.id
        default_ws_pub = ws.public_id

    existing = session.scalar(
        select(TenantMembership).where(
            TenantMembership.tenant_id == tenant.id,
            TenantMembership.user_id == target_user.id,
        )
    )
    if existing is None or (not existing.is_active and payload.is_active):
        exec_ctx = resolve_execution_tenant_context(
            session,
            settings=settings,
            current_user=current_user,
            explicit_tenant_id=tenant.public_id,
            allow_suspended=True,
        )
        enforce_tenant_quota(session, tenant_ctx=exec_ctx, resource_kind="user")

    if existing is not None and existing.tenant_role == "TENANT_OWNER" and existing.is_active:
        demoting = (not payload.is_active) or (payload.tenant_role != "TENANT_OWNER")
        if demoting:
            other_owners = int(
                session.scalar(
                    select(func.count(TenantMembership.id)).where(
                        TenantMembership.tenant_id == tenant.id,
                        TenantMembership.tenant_role == "TENANT_OWNER",
                        TenantMembership.is_active.is_(True),
                        TenantMembership.id != existing.id,
                    )
                )
                or 0
            )
            if other_owners == 0:
                raise TenantConflictError(
                    "Không thể thu hồi hoặc hạ cấp chủ sở hữu duy nhất còn lại của đơn vị tổ chức.",
                    error_code="LAST_TENANT_OWNER_PROTECTED",
                )

    if existing is None:
        existing = TenantMembership(
            public_id=_gen_id("tmem"),
            tenant_id=tenant.id,
            user_id=target_user.id,
            tenant_role=payload.tenant_role,
            default_workspace_id=default_ws_id,
            can_export_portability=payload.can_export_portability,
            can_cross_org_aggregate=payload.can_cross_org_aggregate,
            is_active=payload.is_active,
            granted_by_user_id=current_user.id,
        )
        session.add(existing)
    else:
        existing.tenant_role = payload.tenant_role
        existing.default_workspace_id = default_ws_id
        existing.can_export_portability = payload.can_export_portability
        existing.can_cross_org_aggregate = payload.can_cross_org_aggregate
        existing.is_active = payload.is_active
        existing.granted_by_user_id = current_user.id
        existing.updated_at = _utc_now()
    session.flush()

    _append_lifecycle_event(
        session,
        tenant_id=tenant.id,
        workspace_id=default_ws_id,
        actor_user_id=current_user.id,
        action_type="MEMBERSHIP_UPDATED",
        summary_vi=f"Cập nhật phân quyền thành viên '{target_user.username}' -> {payload.tenant_role} (active={payload.is_active}).",
        details={
            "target_user_id": int(target_user.id),
            "tenant_role": payload.tenant_role,
            "can_export_portability": payload.can_export_portability,
            "can_cross_org_aggregate": payload.can_cross_org_aggregate,
            "is_active": payload.is_active,
        },
    )
    record_central_audit_event_safe(
        session,
        source_namespace="default_retail",
        event_domain="ACCESS_CONTROL",
        event_action="TENANT_MEMBERSHIP_UPDATED",
        summary_vi=f"Cập nhật quyền tổ chức {tenant.tenant_code} cho {target_user.username}: {payload.tenant_role}.",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="TENANT",
        target_id=tenant.public_id,
        client_ip=client_ip,
    )

    return TenantMembershipItem(
        membership_id=existing.public_id,
        tenant_id=tenant.public_id,
        user_id=int(target_user.id),
        username=target_user.username,
        display_name=target_user.display_name,
        global_role=target_user.role,
        tenant_role=existing.tenant_role,  # type: ignore[arg-type]
        default_workspace_id=default_ws_pub,
        can_export_portability=bool(existing.can_export_portability),
        can_cross_org_aggregate=bool(existing.can_cross_org_aggregate),
        is_active=bool(existing.is_active),
        updated_at=existing.updated_at,
    )


def update_tenant_quota(
    session: Session,
    *,
    current_user: AuthUserPublic,
    tenant_public_id: str,
    payload: UpdateTenantQuotaRequest,
) -> TenantQuotaPublic:
    if not current_user.is_admin or current_user.role != "admin":
        raise RolePermissionDeniedError("Chỉ quản trị viên hệ thống mới được điều chỉnh hạn mức tổ chức.")
    tenant, _ = _resolve_target_tenant_for_management(
        session,
        current_user=current_user,
        tenant_public_id=tenant_public_id,
        require_owner_or_admin=True,
    )
    quota = session.get(TenantQuota, tenant.id)
    if quota is None:
        quota = TenantQuota(tenant_id=tenant.id)
        session.add(quota)
    quota.max_workspaces = payload.max_workspaces
    quota.max_users = payload.max_users
    quota.max_locations = payload.max_locations
    quota.max_data_sources = payload.max_data_sources
    quota.max_knowledge_docs = payload.max_knowledge_docs
    quota.max_ai_requests_per_day = payload.max_ai_requests_per_day
    quota.max_jobs_per_day = payload.max_jobs_per_day
    quota.enforce_quotas = payload.enforce_quotas
    quota.updated_by_user_id = current_user.id
    quota.updated_at = _utc_now()
    session.flush()

    _append_lifecycle_event(
        session,
        tenant_id=tenant.id,
        workspace_id=None,
        actor_user_id=current_user.id,
        action_type="QUOTA_UPDATED",
        summary_vi=f"Cập nhật hạn mức tài nguyên tổ chức '{tenant.tenant_code}' (enforce={payload.enforce_quotas}).",
        details=payload.model_dump(),
    )
    return TenantQuotaPublic(
        max_workspaces=int(quota.max_workspaces),
        max_users=int(quota.max_users),
        max_locations=int(quota.max_locations),
        max_data_sources=int(quota.max_data_sources),
        max_knowledge_docs=int(quota.max_knowledge_docs),
        max_ai_requests_per_day=int(quota.max_ai_requests_per_day),
        max_jobs_per_day=int(quota.max_jobs_per_day),
        enforce_quotas=bool(quota.enforce_quotas),
    )


def run_tenant_retention(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    tenant_public_id: str,
    payload: TenantRetentionRunRequest,
) -> TenantRetentionRunResponse:
    tenant, _ = _resolve_target_tenant_for_management(
        session,
        current_user=current_user,
        tenant_public_id=tenant_public_id,
        require_owner_or_admin=True,
    )
    cutoff = _utc_now() - timedelta(days=int(tenant.retention_days))

    expired_bundles = list(
        session.scalars(
            select(TenantPortabilityBundle).where(
                TenantPortabilityBundle.tenant_id == tenant.id,
                TenantPortabilityBundle.created_at < cutoff,
            )
        )
    )

    bound_doc_codes = list(
        session.scalars(
            select(TenantResourceBinding.resource_ref_id).where(
                TenantResourceBinding.tenant_id == tenant.id,
                TenantResourceBinding.resource_type == "KNOWLEDGE_DOC",
                TenantResourceBinding.is_active.is_(True),
            )
        )
    )
    expired_docs: list[KnowledgeDocument] = []
    if bound_doc_codes:
        expired_docs = list(
            session.scalars(
                select(KnowledgeDocument).where(
                    KnowledgeDocument.doc_code.in_(bound_doc_codes),
                    KnowledgeDocument.doc_type == "USER_UPLOADED_NOTE",
                    KnowledgeDocument.is_deleted.is_(False),
                    KnowledgeDocument.created_at < cutoff,
                )
            )
        )

    ws_namespaces = sorted(
        {
            ws.bound_source_namespace
            for ws in session.scalars(
                select(TenantWorkspace).where(TenantWorkspace.tenant_id == tenant.id)
            )
        }
    )
    immutable_audit_count = (
        int(
            session.scalar(
                select(func.count(CentralAuditEvent.id)).where(
                    CentralAuditEvent.source_namespace.in_(ws_namespaces)
                )
            )
            or 0
        )
        if ws_namespaces
        else 0
    )

    if not payload.dry_run:
        bundle_root = _portability_root(settings)
        for bundle in expired_bundles:
            target_file = (bundle_root / bundle.archive_relpath).resolve()
            if target_file.is_relative_to(bundle_root) and target_file.exists():
                target_file.unlink(missing_ok=True)
            session.delete(bundle)
        for doc in expired_docs:
            doc.is_deleted = True
            doc.deleted_at = _utc_now()
            doc.updated_at = _utc_now()
        _append_lifecycle_event(
            session,
            tenant_id=tenant.id,
            workspace_id=None,
            actor_user_id=current_user.id,
            action_type="RETENTION_APPLIED",
            summary_vi=(
                f"Thực thi lưu giữ dữ liệu {tenant.retention_days} ngày: dọn {len(expired_bundles)} gói xuất cũ, "
                f"vô hiệu hóa {len(expired_docs)} ghi chú hết hạn; giữ nguyên {immutable_audit_count} bản ghi nhật ký kiểm toán."
            ),
        )
        session.flush()

    mode_label = "Chạy thử (chưa xóa)" if payload.dry_run else "Đã thực thi"
    return TenantRetentionRunResponse(
        tenant_id=tenant.public_id,
        retention_days=int(tenant.retention_days),
        dry_run=payload.dry_run,
        expired_portability_bundles_count=len(expired_bundles),
        expired_knowledge_notes_count=len(expired_docs),
        immutable_audit_events_preserved=immutable_audit_count,
        message_vi=(
            f"{mode_label} chính sách lưu giữ {tenant.retention_days} ngày: "
            f"{len(expired_bundles)} gói xuất cũ, {len(expired_docs)} ghi chú hết hạn, "
            f"bảo toàn {immutable_audit_count} bản ghi nhật ký bất biến."
        ),
    )


def _assert_portability_payload_secret_free(raw_text: str) -> None:
    lowered = raw_text.casefold()
    for token in _FORBIDDEN_PORTABILITY_TOKENS:
        if token in lowered:
            raise TenantValidationError(
                f"Phát hiện trường nhạy cảm '{token}' trong gói xuất dữ liệu; đã chặn xuất để bảo đảm an toàn.",
                error_code="TENANT_PORTABILITY_SECRET_BLOCKED",
            )
    if _SECRET_LEAK_RE.search(raw_text):
        raise TenantValidationError(
            "Phát hiện chuỗi bí mật hoặc khóa xác thực trong gói xuất dữ liệu; đã chặn xuất.",
            error_code="TENANT_PORTABILITY_SECRET_BLOCKED",
        )


def create_portability_bundle(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    tenant_public_id: str,
    payload: CreatePortabilityBundleRequest,
    client_ip: str | None = None,
) -> TenantPortabilityBundleItem:
    tenant, membership = _resolve_target_tenant_for_management(
        session,
        current_user=current_user,
        tenant_public_id=tenant_public_id,
        require_owner_or_admin=False,
    )
    if not (
        membership.can_export_portability
        or current_user.is_admin
        or membership.tenant_role == "TENANT_OWNER"
    ):
        raise TenantAccessDeniedError(
            "Bạn chưa được cấp quyền xuất gói chuyển đổi dữ liệu cho đơn vị tổ chức này.",
            error_code="TENANT_EXPORT_FORBIDDEN",
        )

    workspaces = list(
        session.scalars(
            select(TenantWorkspace)
            .where(TenantWorkspace.tenant_id == tenant.id)
            .order_by(TenantWorkspace.id.asc())
        )
    )
    memberships = list(
        session.scalars(
            select(TenantMembership)
            .where(TenantMembership.tenant_id == tenant.id)
            .order_by(TenantMembership.id.asc())
        )
    )
    user_ids = [m.user_id for m in memberships]
    user_map = {
        u.id: u for u in session.scalars(select(AuthUser).where(AuthUser.id.in_(user_ids)))
    } if user_ids else {}
    quota = session.get(TenantQuota, tenant.id)
    bindings = list(
        session.scalars(
            select(TenantResourceBinding)
            .where(
                TenantResourceBinding.tenant_id == tenant.id,
                TenantResourceBinding.is_active.is_(True),
            )
            .order_by(TenantResourceBinding.id.asc())
        )
    )
    source_refs = [b.resource_ref_id for b in bindings if b.resource_type == "SOURCE"]
    safe_sources = []
    if source_refs:
        for src in session.scalars(select(DataSource).where(DataSource.public_id.in_(source_refs))):
            safe_sources.append(
                {
                    "source_id": src.public_id,
                    "name": src.name,
                    "connector_type": src.connector_type,
                    "status": src.status,
                    "source_namespace": src.source_namespace,
                    "secret_redacted": True,
                }
            )
    events = (
        list(
            session.scalars(
                select(TenantLifecycleEvent)
                .where(TenantLifecycleEvent.tenant_id == tenant.id)
                .order_by(TenantLifecycleEvent.id.asc())
                .limit(200)
            )
        )
        if payload.include_lifecycle_events
        else []
    )

    plan_meta, _sub_meta, _bpc_meta, brand_meta = ensure_tenant_saas_bootstrap_in_tx(
        session,
        tenant=tenant,
    )
    safe_payload = {
        "schema_version": "tenant-portability-v1",
        "generated_at_utc": _utc_now().isoformat(),
        "data_classification": settings.sales_default_classification,
        "redacted_secrets_excluded": True,
        "tenant": {
            "tenant_id": tenant.public_id,
            "tenant_code": tenant.tenant_code,
            "tenant_name": tenant.tenant_name,
            "tier": tenant.tier,
            "status": tenant.status,
            "isolation_mode": tenant.isolation_mode,
            "retention_days": int(tenant.retention_days),
            "primary_domain": tenant.primary_domain,
        },
        "subscription_and_branding": {
            "plan_code": plan_meta.plan_code,
            "plan_name_vi": plan_meta.plan_name_vi,
            "brand_display_name": brand_meta.brand_display_name,
            "brand_tagline_vi": brand_meta.brand_tagline_vi,
            "primary_color_hex": brand_meta.primary_color_hex,
            "secondary_color_hex": brand_meta.secondary_color_hex,
            "accent_color_hex": brand_meta.accent_color_hex,
            "custom_domain": brand_meta.custom_domain,
            "domain_status": brand_meta.domain_status,
            "payment_credentials_excluded": True,
        },
        "workspaces": (
            [
                {
                    "workspace_id": ws.public_id,
                    "workspace_code": ws.workspace_code,
                    "workspace_name": ws.workspace_name,
                    "workspace_type": ws.workspace_type,
                    "bound_source_namespace": ws.bound_source_namespace,
                    "status": ws.status,
                    "is_default": bool(ws.is_default),
                }
                for ws in workspaces
            ]
            if payload.include_workspaces
            else []
        ),
        "memberships": [
            {
                "membership_id": mem.public_id,
                "username": user_map[mem.user_id].username if mem.user_id in user_map else "unknown",
                "display_name": (
                    user_map[mem.user_id].display_name if mem.user_id in user_map else "unknown"
                ),
                "tenant_role": mem.tenant_role,
                "is_active": bool(mem.is_active),
                "can_export_portability": bool(mem.can_export_portability),
                "can_cross_org_aggregate": bool(mem.can_cross_org_aggregate),
            }
            for mem in memberships
        ],
        "quota": (
            {
                "max_workspaces": int(quota.max_workspaces),
                "max_users": int(quota.max_users),
                "max_locations": int(quota.max_locations),
                "max_data_sources": int(quota.max_data_sources),
                "max_knowledge_docs": int(quota.max_knowledge_docs),
                "max_ai_requests_per_day": int(quota.max_ai_requests_per_day),
                "max_jobs_per_day": int(quota.max_jobs_per_day),
                "enforce_quotas": bool(quota.enforce_quotas),
            }
            if quota is not None
            else {}
        ),
        "resource_bindings": [
            {
                "binding_id": b.public_id,
                "resource_type": b.resource_type,
                "resource_ref_id": b.resource_ref_id,
                "source_namespace": b.source_namespace,
            }
            for b in bindings
            if b.resource_type != "API_KEY"
        ],
        "data_sources_metadata": safe_sources,
        "lifecycle_events": [
            {
                "event_id": ev.public_id,
                "action_type": ev.action_type,
                "summary_vi": sanitize_audit_text(ev.summary_vi)[0] or "",
                "created_at": ev.created_at.isoformat(),
            }
            for ev in events
        ],
    }

    payload_json = json.dumps(safe_payload, ensure_ascii=False, indent=2)
    _assert_portability_payload_secret_free(payload_json)
    payload_sha256 = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()

    bundle_public_id = _gen_id("tbnd")
    records_count = (
        len(safe_payload["workspaces"])
        + len(safe_payload["memberships"])
        + len(safe_payload["resource_bindings"])
        + len(safe_payload["lifecycle_events"])
    )
    manifest_doc = {
        "bundle_id": bundle_public_id,
        "tenant_id": tenant.public_id,
        "tenant_code": tenant.tenant_code,
        "bundle_type": payload.bundle_type,
        "generated_at_utc": safe_payload["generated_at_utc"],
        "retention_days_applied": int(tenant.retention_days),
        "redacted_secrets_excluded": True,
        "records_count": records_count,
        "files": [
            {
                "path": "tenant_portability.json",
                "sha256": payload_sha256,
                "bytes": len(payload_json.encode("utf-8")),
            }
        ],
    }
    manifest_json = json.dumps(manifest_doc, ensure_ascii=False, indent=2)

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", manifest_json.encode("utf-8"))
        zf.writestr("tenant_portability.json", payload_json.encode("utf-8"))
    zip_bytes = zip_buffer.getvalue()
    zip_sha256 = hashlib.sha256(zip_bytes).hexdigest()

    root_dir = _portability_root(settings)
    rel_path = f"{tenant.public_id}/{bundle_public_id}.zip"
    target_path = (root_dir / rel_path).resolve()
    if not target_path.is_relative_to(root_dir):
        raise TenantValidationError("Đường dẫn xuất gói chuyển đổi không hợp lệ.")
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_bytes(zip_bytes)

    row = TenantPortabilityBundle(
        public_id=bundle_public_id,
        tenant_id=tenant.id,
        workspace_id=workspaces[0].id if workspaces else None,
        bundle_type=payload.bundle_type,
        status="COMPLETED",
        archive_relpath=rel_path,
        manifest_sha256=zip_sha256,
        records_count=records_count,
        retention_days_applied=int(tenant.retention_days),
        redacted_secrets_excluded=True,
        created_by_user_id=current_user.id,
    )
    session.add(row)
    session.flush()

    _append_lifecycle_event(
        session,
        tenant_id=tenant.id,
        workspace_id=None,
        actor_user_id=current_user.id,
        action_type="EXPORT_PORTABILITY_CREATED",
        summary_vi=f"Tạo gói xuất dữ liệu chuyển đổi '{bundle_public_id}' ({records_count} bản ghi, đã loại bỏ bí mật).",
        details={"bundle_id": bundle_public_id, "manifest_sha256": zip_sha256},
    )
    record_central_audit_event_safe(
        session,
        source_namespace=workspaces[0].bound_source_namespace if workspaces else "default_retail",
        event_domain="DATA_PRIVACY",
        event_action="TENANT_PORTABILITY_EXPORT_CREATED",
        summary_vi=f"Xuất gói chuyển đổi dữ liệu tổ chức {tenant.tenant_code} ({bundle_public_id}).",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="TENANT",
        target_id=bundle_public_id,
        client_ip=client_ip,
    )

    return TenantPortabilityBundleItem(
        bundle_id=row.public_id,
        tenant_id=tenant.public_id,
        bundle_type=row.bundle_type,  # type: ignore[arg-type]
        status=row.status,  # type: ignore[arg-type]
        manifest_sha256=row.manifest_sha256,
        records_count=int(row.records_count),
        retention_days_applied=int(row.retention_days_applied),
        redacted_secrets_excluded=bool(row.redacted_secrets_excluded),
        created_at=row.created_at,
    )


def get_portability_bundle_bytes(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    tenant_public_id: str,
    bundle_public_id: str,
) -> tuple[bytes, str, str]:
    tenant, membership = _resolve_target_tenant_for_management(
        session,
        current_user=current_user,
        tenant_public_id=tenant_public_id,
        require_owner_or_admin=False,
    )
    if not (
        membership.can_export_portability
        or current_user.is_admin
        or membership.tenant_role == "TENANT_OWNER"
    ):
        raise TenantAccessDeniedError(
            "Bạn không có quyền tải gói xuất chuyển đổi dữ liệu này.",
            error_code="TENANT_EXPORT_FORBIDDEN",
        )

    bundle = session.scalar(
        select(TenantPortabilityBundle).where(
            TenantPortabilityBundle.public_id == bundle_public_id.strip()
        )
    )
    if bundle is None:
        raise TenantNotFoundError(
            "Không tìm thấy gói xuất dữ liệu chuyển đổi.",
            error_code="TENANT_BUNDLE_NOT_FOUND",
        )
    if bundle.tenant_id != tenant.id:
        raise TenantAccessDeniedError(
            "Gói xuất dữ liệu thuộc đơn vị tổ chức khác; đã chặn tải chéo tổ chức.",
            error_code="TENANT_CROSS_ACCESS_DENIED",
        )

    root_dir = _portability_root(settings)
    target_path = (root_dir / bundle.archive_relpath).resolve()
    if not target_path.is_relative_to(root_dir) or not target_path.is_file():
        raise TenantNotFoundError(
            "Tệp gói xuất dữ liệu không tồn tại trên ổ đĩa.",
            error_code="TENANT_BUNDLE_FILE_MISSING",
        )
    raw_bytes = target_path.read_bytes()
    actual_sha = hashlib.sha256(raw_bytes).hexdigest()
    if actual_sha != bundle.manifest_sha256:
        raise TenantConflictError(
            "Mã kiểm chứng SHA-256 của gói xuất không khớp; từ chối tải xuống để bảo đảm toàn vẹn.",
            error_code="TENANT_BUNDLE_CHECKSUM_MISMATCH",
        )
    filename = f"{tenant.tenant_code}-{bundle.public_id}.zip"
    return raw_bytes, filename, actual_sha


def get_cross_org_aggregation(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> CrossOrgAggregationResponse:
    resolve_execution_tenant_context(
        session,
        settings=settings,
        current_user=current_user,
        allow_suspended=False,
    )
    permitted_memberships = list(
        session.scalars(
            select(TenantMembership)
            .where(
                TenantMembership.user_id == current_user.id,
                TenantMembership.is_active.is_(True),
                TenantMembership.can_cross_org_aggregate.is_(True),
            )
            .order_by(TenantMembership.id.asc())
        )
    )
    if not permitted_memberships:
        raise TenantAccessDeniedError(
            "Tài khoản chưa được cấp quyền tổng hợp dữ liệu liên đơn vị tổ chức.",
            error_code="TENANT_CROSS_ORG_FORBIDDEN",
        )

    tenant_ids = [m.tenant_id for m in permitted_memberships]
    active_tenants = list(
        session.scalars(
            select(Tenant)
            .where(
                Tenant.id.in_(tenant_ids),
                Tenant.status == "ACTIVE",
            )
            .order_by(Tenant.id.asc())
        )
    )
    items: list[CrossOrgAggregationItem] = []
    total_workspaces = 0
    total_locations = 0
    total_members = 0
    for tenant in active_tenants:
        usage = compute_tenant_usage_counts(
            session,
            tenant_id=tenant.id,
            tenant_code=tenant.tenant_code,
        )
        items.append(
            CrossOrgAggregationItem(
                tenant_id=tenant.public_id,
                tenant_code=tenant.tenant_code,
                tenant_name=tenant.tenant_name,
                status=tenant.status,  # type: ignore[arg-type]
                workspaces_count=usage["workspaces_count"],
                locations_count=usage["locations_count"],
                active_members_count=usage["users_count"],
                sources_count=usage["data_sources_count"],
                docs_count=usage["knowledge_docs_count"],
                jobs_today=usage["jobs_today"],
            )
        )
        total_workspaces += usage["workspaces_count"]
        total_locations += usage["locations_count"]
        total_members += usage["users_count"]

    return CrossOrgAggregationResponse(
        scope_note_vi=(
            "Tổng hợp có kiểm soát chỉ bao gồm các đơn vị tổ chức đang hoạt động mà tài khoản "
            "được cấp quyền xem liên tổ chức; không rò rỉ dữ liệu ngoài phạm vi."
        ),
        permitted_tenants_count=len(items),
        total_workspaces=total_workspaces,
        total_locations=total_locations,
        total_active_members=total_members,
        items=items,
    )
