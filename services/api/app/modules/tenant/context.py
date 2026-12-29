"""Fail-closed multi-tenant context resolution, anti-spoofing dependency, resource bindings & quota guard (TENANT-69)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextvars import ContextVar, Token
from dataclasses import dataclass
from datetime import datetime, timezone
import inspect
import json
import secrets
from typing import Annotated, Literal

from fastapi import Depends, Request
from sqlalchemy import func, inspect as sa_inspect, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings, get_settings
from app.core.errors import (
    AuthenticationRequiredError,
    DatabaseUnavailableError,
    TenantAccessDeniedError,
    TenantNotFoundError,
    TenantQuotaExceededError,
)
from app.db.session import session_scope
from app.modules.audit.writer import record_central_audit_event_safe
from app.modules.auth.dependencies import (
    extract_optional_bearer_token,
    get_current_user,
    require_admin_business_user,
    require_business_user,
)
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.auth.service import sanitize_client_ip, verify_bearer_token
from app.modules.identity.models import IdentitySecurityPolicy
from app.modules.organization.models import OrgLocation
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.tenant.models import (
    Tenant,
    TenantLifecycleEvent,
    TenantMembership,
    TenantQuota,
    TenantResourceBinding,
    TenantUserActiveContext,
    TenantWorkspace,
)

QuotaResourceKind = Literal[
    "workspace",
    "user",
    "location",
    "source",
    "knowledge_doc",
    "ai_request",
    "job",
]

DEFAULT_TENANT_PUBLIC_ID = "ten_default_retail"
DEFAULT_TENANT_CODE = "default_retail"
DEFAULT_WORKSPACE_PUBLIC_ID = "wsp_default_main"
DEFAULT_WORKSPACE_CODE = "main"
_DEFAULT_TENANT_LOCK_KEY = 40006901

_TENANT_CTX_VAR: ContextVar[TenantExecutionContext | None] = ContextVar(
    "tenant_execution_context",
    default=None,
)


@dataclass(frozen=True)
class TenantExecutionContext:
    """Authoritative server-resolved active tenant & workspace boundary for the current request."""

    tenant_db_id: int
    tenant_public_id: str
    tenant_code: str
    tenant_name: str
    tenant_tier: str
    tenant_status: str
    workspace_db_id: int
    workspace_public_id: str
    workspace_code: str
    workspace_name: str
    bound_source_namespace: str
    tenant_role: str
    can_export_portability: bool
    can_cross_org_aggregate: bool
    context_epoch: int
    cache_scope_key: str


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(8)}"


def get_current_tenant_execution_context() -> TenantExecutionContext | None:
    """Return active request TenantExecutionContext when set by dependency/service."""
    return _TENANT_CTX_VAR.get()


def set_current_tenant_execution_context(
    ctx: TenantExecutionContext | None,
) -> Token[TenantExecutionContext | None]:
    return _TENANT_CTX_VAR.set(ctx)


def reset_current_tenant_execution_context(
    token: Token[TenantExecutionContext | None],
) -> None:
    _TENANT_CTX_VAR.reset(token)


_VERIFIED_TENANT_SCHEMA_KEYS: set[tuple[int, str]] = set()
_VERIFIED_TABLE_KEYS: set[tuple[int, str, str]] = set()


def clear_verified_table_caches() -> None:
    """Clear positive table-existence caches when test engines are disposed."""
    _VERIFIED_TENANT_SCHEMA_KEYS.clear()
    _VERIFIED_TABLE_KEYS.clear()


def _bind_cache_prefix(session: Session) -> tuple[int, str] | None:
    bind = session.get_bind()
    if bind is None:
        return None
    url_obj = getattr(bind, "url", None)
    url_key = (
        url_obj.render_as_string(hide_password=True)
        if hasattr(url_obj, "render_as_string")
        else str(url_obj or "")
    )
    return (id(bind), url_key)


def tenant_tables_exist(session: Session) -> bool:
    """Return True only when migration 20261127_0040 tenant tables exist in current schema."""
    prefix = _bind_cache_prefix(session)
    if prefix is None:
        return False
    if prefix in _VERIFIED_TENANT_SCHEMA_KEYS:
        return True
    exists = bool(
        session.execute(
            text(
                "SELECT to_regclass('tenants') IS NOT NULL "
                "AND to_regclass('tenant_workspaces') IS NOT NULL "
                "AND to_regclass('tenant_memberships') IS NOT NULL "
                "AND to_regclass('tenant_user_active_contexts') IS NOT NULL "
                "AND to_regclass('tenant_quotas') IS NOT NULL "
                "AND to_regclass('tenant_resource_bindings') IS NOT NULL"
            )
        ).scalar()
    )
    if exists:
        _VERIFIED_TENANT_SCHEMA_KEYS.add(prefix)
    return exists


def _safe_table_exists(session: Session, table_name: str) -> bool:
    prefix = _bind_cache_prefix(session)
    if prefix is None:
        return False
    cache_key = (prefix[0], prefix[1], table_name)
    if cache_key in _VERIFIED_TABLE_KEYS:
        return True
    exists = session.execute(
        text("SELECT to_regclass(:tname)"),
        {"tname": table_name},
    ).scalar() is not None
    if exists:
        _VERIFIED_TABLE_KEYS.add(cache_key)
    return exists


def ensure_default_tenant_in_tx(
    session: Session,
    *,
    settings: Settings,
) -> tuple[Tenant, TenantWorkspace]:
    """Lazily initialize default_retail tenant, main workspace, and default quota without touching historical tables."""
    tenant = session.scalar(select(Tenant).where(Tenant.tenant_code == DEFAULT_TENANT_CODE))
    if tenant is None:
        session.execute(
            text("SELECT pg_advisory_xact_lock(:lock_key)"),
            {"lock_key": _DEFAULT_TENANT_LOCK_KEY},
        )
        tenant = session.scalar(select(Tenant).where(Tenant.tenant_code == DEFAULT_TENANT_CODE))
        if tenant is None:
            tenant = Tenant(
                public_id=DEFAULT_TENANT_PUBLIC_ID,
                tenant_code=DEFAULT_TENANT_CODE,
                tenant_name="Hệ thống Bán lẻ Mặc định",
                tier="STANDARD_LOCAL",
                status="ACTIVE",
                isolation_mode="SHARED_SCHEMA_TENANT_SCOPED",
                retention_days=365,
                notes="Tổ chức mặc định gắn với không gian vận hành hiện hành.",
            )
            session.add(tenant)
            session.flush()

    quota = session.get(TenantQuota, tenant.id)
    if quota is None:
        session.add(
            TenantQuota(
                tenant_id=tenant.id,
                max_workspaces=10,
                max_users=200,
                max_locations=50,
                max_data_sources=30,
                max_knowledge_docs=300,
                max_ai_requests_per_day=500,
                max_jobs_per_day=150,
                enforce_quotas=True,
            )
        )
        session.flush()

    workspace = session.scalar(
        select(TenantWorkspace)
        .where(
            TenantWorkspace.tenant_id == tenant.id,
            TenantWorkspace.status == "ACTIVE",
        )
        .order_by(TenantWorkspace.is_default.desc(), TenantWorkspace.id.asc())
    )
    if workspace is None:
        workspace = TenantWorkspace(
            public_id=DEFAULT_WORKSPACE_PUBLIC_ID,
            tenant_id=tenant.id,
            workspace_code=DEFAULT_WORKSPACE_CODE,
            workspace_name="Không gian vận hành chính",
            workspace_type="PRODUCTION",
            bound_source_namespace=settings.sales_default_namespace,
            status="ACTIVE",
            is_default=True,
        )
        session.add(workspace)
        session.flush()

    return tenant, workspace


def _default_tenant_role_for_user(user: AuthUserPublic) -> tuple[str, bool, bool]:
    if user.is_admin or user.role == "admin":
        can_cross = getattr(user, "location_access_mode", "ALL_LOCATIONS") == "ALL_LOCATIONS"
        return "TENANT_OWNER", True, can_cross
    if user.role == "manager" and getattr(user, "location_access_mode", "ALL_LOCATIONS") == "ALL_LOCATIONS":
        return "TENANT_ADMIN", False, False
    return "MEMBER", False, False


def _ensure_user_membership_and_context_in_tx(
    session: Session,
    *,
    settings: Settings,
    user: AuthUserPublic,
) -> tuple[Tenant, TenantWorkspace, str, bool, bool, int]:
    default_tenant, default_workspace = ensure_default_tenant_in_tx(session, settings=settings)

    db_user = session.get(AuthUser, user.id)
    if db_user is None:
        role_name, can_export, can_cross = _default_tenant_role_for_user(user)
        return (
            default_tenant,
            default_workspace,
            role_name,
            can_export,
            can_cross,
            1,
        )

    own_memberships = (
        select(TenantMembership).where(TenantMembership.user_id == db_user.id).order_by(TenantMembership.id.asc())
    )
    memberships = list(session.scalars(own_memberships))
    if not memberships or session.get(TenantUserActiveContext, db_user.id) is None:
        # A new account often sends its first requests together: one of them sets it up, the others wait and read.
        session.execute(select(AuthUser.id).where(AuthUser.id == db_user.id).with_for_update(key_share=True))
        memberships = list(session.scalars(own_memberships))
    active_memberships = [m for m in memberships if m.is_active]

    if not memberships:
        role_name, can_export, can_cross = _default_tenant_role_for_user(user)
        created = TenantMembership(
            public_id=_gen_id("tmem"),
            tenant_id=default_tenant.id,
            user_id=db_user.id,
            tenant_role=role_name,
            default_workspace_id=default_workspace.id,
            can_export_portability=can_export,
            can_cross_org_aggregate=can_cross,
            is_active=True,
            granted_by_user_id=db_user.id,
        )
        session.add(created)
        session.flush()
        active_memberships = [created]
    elif not active_memberships:
        raise TenantAccessDeniedError(
            "Tài khoản hiện không còn tư cách thành viên hoạt động trong đơn vị tổ chức nào.",
            error_code="TENANT_MEMBERSHIP_REQUIRED",
        )

    active_ctx = session.get(TenantUserActiveContext, db_user.id)
    if active_ctx is None:
        preferred = next(
            (m for m in active_memberships if m.tenant_id == default_tenant.id),
            active_memberships[0],
        )
        pref_workspace = _resolve_workspace_for_tenant(
            session,
            tenant_id=preferred.tenant_id,
            preferred_workspace_db_id=preferred.default_workspace_id,
        )
        active_ctx = TenantUserActiveContext(
            user_id=db_user.id,
            active_tenant_id=preferred.tenant_id,
            active_workspace_id=pref_workspace.id,
            context_epoch=1,
            switched_at=_utc_now(),
        )
        session.add(active_ctx)
        session.flush()
        selected_membership = preferred
        selected_tenant = session.get(Tenant, preferred.tenant_id) or default_tenant
        selected_workspace = pref_workspace
    else:
        selected_membership = next(
            (m for m in active_memberships if m.tenant_id == active_ctx.active_tenant_id),
            None,
        )
        if selected_membership is None:
            selected_membership = active_memberships[0]
            selected_tenant = session.get(Tenant, selected_membership.tenant_id)
            if selected_tenant is None:
                raise TenantNotFoundError()
            selected_workspace = _resolve_workspace_for_tenant(
                session,
                tenant_id=selected_tenant.id,
                preferred_workspace_db_id=selected_membership.default_workspace_id,
            )
            active_ctx.active_tenant_id = selected_tenant.id
            active_ctx.active_workspace_id = selected_workspace.id
            active_ctx.context_epoch += 1
            active_ctx.switched_at = _utc_now()
            session.flush()
        else:
            selected_tenant = session.get(Tenant, selected_membership.tenant_id)
            if selected_tenant is None:
                raise TenantNotFoundError()
            selected_workspace = _resolve_workspace_for_tenant(
                session,
                tenant_id=selected_tenant.id,
                preferred_workspace_db_id=active_ctx.active_workspace_id
                or selected_membership.default_workspace_id,
            )
            if active_ctx.active_workspace_id != selected_workspace.id:
                active_ctx.active_workspace_id = selected_workspace.id
                session.flush()

    return (
        selected_tenant,
        selected_workspace,
        selected_membership.tenant_role,
        bool(selected_membership.can_export_portability),
        bool(selected_membership.can_cross_org_aggregate),
        int(active_ctx.context_epoch),
    )


def _resolve_workspace_for_tenant(
    session: Session,
    *,
    tenant_id: int,
    preferred_workspace_db_id: int | None = None,
) -> TenantWorkspace:
    if preferred_workspace_db_id is not None:
        candidate = session.scalar(
            select(TenantWorkspace).where(
                TenantWorkspace.id == preferred_workspace_db_id,
                TenantWorkspace.tenant_id == tenant_id,
                TenantWorkspace.status == "ACTIVE",
            )
        )
        if candidate is not None:
            return candidate
    fallback = session.scalar(
        select(TenantWorkspace)
        .where(
            TenantWorkspace.tenant_id == tenant_id,
            TenantWorkspace.status == "ACTIVE",
        )
        .order_by(TenantWorkspace.is_default.desc(), TenantWorkspace.id.asc())
    )
    if fallback is None:
        raise TenantNotFoundError(
            "Đơn vị tổ chức chưa có không gian làm việc hoạt động.",
            error_code="TENANT_WORKSPACE_NOT_FOUND",
        )
    return fallback


def _record_spoof_attempt_committed(
    *,
    settings: Settings,
    actor_user: AuthUserPublic | None,
    requested_tenant_id: str | None,
    requested_workspace_id: str | None,
    reason_code: str,
    summary_vi: str,
    request_path: str,
    client_ip: str | None,
) -> None:
    if not settings.database_url.strip():
        return
    try:
        with session_scope(settings) as audit_session:
            if not tenant_tables_exist(audit_session):
                return
            default_tenant, _ = ensure_default_tenant_in_tx(audit_session, settings=settings)
            actor_tenant_id = default_tenant.id
            actor_ns = settings.sales_default_namespace
            if actor_user is not None:
                active_row = audit_session.scalar(
                    select(TenantMembership).where(
                        TenantMembership.user_id == actor_user.id,
                        TenantMembership.is_active.is_(True),
                    )
                )
                if active_row is not None:
                    actor_tenant_id = active_row.tenant_id
            audit_session.add(
                TenantLifecycleEvent(
                    public_id=_gen_id("tevt"),
                    tenant_id=actor_tenant_id,
                    workspace_id=None,
                    actor_user_id=actor_user.id if actor_user is not None else None,
                    action_type="CROSS_TENANT_SPOOF_BLOCKED",
                    summary_vi=summary_vi[:400],
                    details_json=json.dumps(
                        {
                            "reason_code": reason_code,
                            "requested_tenant_id": requested_tenant_id or None,
                            "requested_workspace_id": requested_workspace_id or None,
                            "request_path": request_path[:180],
                        },
                        ensure_ascii=False,
                    ),
                )
            )
            record_central_audit_event_safe(
                audit_session,
                source_namespace=actor_ns,
                event_domain="ACCESS_CONTROL",
                event_action="CROSS_TENANT_SPOOF_BLOCKED",
                summary_vi=summary_vi[:240],
                severity="HIGH",
                actor_user_id=actor_user.id if actor_user is not None else None,
                actor_username=actor_user.username if actor_user is not None else "anonymous",
                actor_role=actor_user.role if actor_user is not None else "anonymous",
                target_type="TENANT",
                target_id=requested_tenant_id or requested_workspace_id or "UNKNOWN",
                outcome="DENIED",
                client_ip=sanitize_client_ip(client_ip),
                details={
                    "reason_code": reason_code,
                    "requested_tenant_id": requested_tenant_id or None,
                    "requested_workspace_id": requested_workspace_id or None,
                    "request_path": request_path[:180],
                },
            )
            audit_session.commit()
    except Exception:
        # Never hide primary 403/404 response if secondary audit persistence encounters an unrelated error.
        return


def _to_execution_context(
    *,
    tenant: Tenant,
    workspace: TenantWorkspace,
    tenant_role: str,
    can_export_portability: bool,
    can_cross_org_aggregate: bool,
    context_epoch: int,
) -> TenantExecutionContext:
    return TenantExecutionContext(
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
        tenant_role=tenant_role,
        can_export_portability=can_export_portability,
        can_cross_org_aggregate=can_cross_org_aggregate,
        context_epoch=int(context_epoch),
        cache_scope_key=f"{tenant.public_id}:{workspace.public_id}",
    )


def resolve_execution_tenant_context(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic | None = None,
    explicit_tenant_id: str | None = None,
    explicit_workspace_id: str | None = None,
    allow_suspended: bool = False,
) -> TenantExecutionContext | None:
    """Resolve authoritative TenantExecutionContext against PostgreSQL, enforcing membership and status."""
    if not tenant_tables_exist(session):
        return None

    override_ctx = get_current_tenant_execution_context()
    if (
        override_ctx is not None
        and not explicit_tenant_id
        and not explicit_workspace_id
        and current_user is None
    ):
        return override_ctx

    if current_user is None:
        if override_ctx is not None and not explicit_tenant_id and not explicit_workspace_id:
            return override_ctx
        default_tenant, default_workspace = ensure_default_tenant_in_tx(session, settings=settings)
        if explicit_tenant_id and explicit_tenant_id != default_tenant.public_id:
            raise TenantAccessDeniedError(
                "Không thể chỉ định đơn vị tổ chức khi chưa xác thực.",
                error_code="TENANT_CROSS_ACCESS_DENIED",
            )
        return _to_execution_context(
            tenant=default_tenant,
            workspace=default_workspace,
            tenant_role="MEMBER",
            can_export_portability=False,
            can_cross_org_aggregate=False,
            context_epoch=1,
        )

    if explicit_tenant_id is None and explicit_workspace_id is None and override_ctx is not None:
        # Respect request-verified context set by enforce_request_tenant_headers (supports X-Tenant-ID for valid members).
        if not allow_suspended and override_ctx.tenant_status in {"SUSPENDED", "ARCHIVED"}:
            raise TenantAccessDeniedError(
                "Đơn vị tổ chức đang tạm khóa hoặc lưu trữ; mọi truy cập nghiệp vụ bị từ chối.",
                error_code="TENANT_SUSPENDED",
            )
        return override_ctx

    (
        active_tenant,
        active_workspace,
        tenant_role,
        can_export,
        can_cross,
        epoch,
    ) = _ensure_user_membership_and_context_in_tx(
        session,
        settings=settings,
        user=current_user,
    )

    target_tenant = active_tenant
    if explicit_tenant_id:
        candidate_tenant = session.scalar(
            select(Tenant).where(Tenant.public_id == explicit_tenant_id)
        )
        if candidate_tenant is None:
            raise TenantNotFoundError(
                "Không tìm thấy đơn vị tổ chức được yêu cầu.",
                error_code="TENANT_NOT_FOUND",
            )
        db_user = session.get(AuthUser, current_user.id)
        if db_user is None:
            if candidate_tenant.public_id != DEFAULT_TENANT_PUBLIC_ID:
                raise TenantAccessDeniedError(
                    "Từ chối truy cập chéo tổ chức từ tiêu đề yêu cầu không hợp lệ.",
                    error_code="TENANT_CROSS_ACCESS_DENIED",
                )
        else:
            membership = session.scalar(
                select(TenantMembership).where(
                    TenantMembership.tenant_id == candidate_tenant.id,
                    TenantMembership.user_id == db_user.id,
                    TenantMembership.is_active.is_(True),
                )
            )
            if membership is None:
                raise TenantAccessDeniedError(
                    "Từ chối truy cập chéo tổ chức: bạn không phải thành viên hoạt động của đơn vị tổ chức này.",
                    error_code="TENANT_CROSS_ACCESS_DENIED",
                )
            tenant_role = membership.tenant_role
            can_export = bool(membership.can_export_portability)
            can_cross = bool(membership.can_cross_org_aggregate)
        target_tenant = candidate_tenant

    if not allow_suspended and target_tenant.status in {"SUSPENDED", "ARCHIVED"}:
        raise TenantAccessDeniedError(
            "Đơn vị tổ chức đang tạm khóa hoặc lưu trữ; vui lòng kích hoạt lại hoặc chuyển sang tổ chức khác.",
            error_code="TENANT_SUSPENDED",
        )

    target_workspace = active_workspace
    if explicit_workspace_id:
        ws = session.scalar(
            select(TenantWorkspace).where(TenantWorkspace.public_id == explicit_workspace_id)
        )
        if ws is None:
            raise TenantNotFoundError(
                "Không tìm thấy không gian làm việc được yêu cầu.",
                error_code="TENANT_WORKSPACE_NOT_FOUND",
            )
        if ws.tenant_id != target_tenant.id:
            raise TenantAccessDeniedError(
                "Không gian làm việc không thuộc về đơn vị tổ chức đã chọn.",
                error_code="TENANT_WORKSPACE_MISMATCH",
            )
        if ws.status != "ACTIVE":
            raise TenantAccessDeniedError(
                "Không gian làm việc đã bị lưu trữ.",
                error_code="TENANT_WORKSPACE_INACTIVE",
            )
        target_workspace = ws
    elif target_tenant.id != active_tenant.id:
        target_workspace = _resolve_workspace_for_tenant(
            session,
            tenant_id=target_tenant.id,
        )

    return _to_execution_context(
        tenant=target_tenant,
        workspace=target_workspace,
        tenant_role=tenant_role,
        can_export_portability=can_export,
        can_cross_org_aggregate=can_cross,
        context_epoch=epoch,
    )


def _resolve_override_user(request: Request) -> AuthUserPublic | None:
    overrides = getattr(request.app, "dependency_overrides", {}) or {}
    for dep in (require_admin_business_user, require_business_user, get_current_user):
        fn = overrides.get(dep)
        if fn is None or not callable(fn):
            continue
        try:
            sig = inspect.signature(fn)
            required_params = [
                p
                for p in sig.parameters.values()
                if p.default is inspect.Parameter.empty
                and p.kind
                in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
            ]
            if not required_params:
                result = fn()
                if isinstance(result, AuthUserPublic):
                    return result
        except Exception:
            continue
    return None


_DIAGNOSTIC_PROBE_PATHS = frozenset({"/health", "/health/ready", "/api/v1/lakehouse/status"})
_CUSTOMER_BEARER_PREFIXES = ("/api/v1/storefront/", "/api/v1/cskh/customer/")


def _resolve_request_tenant_ctx_sync(
    *,
    settings: Settings,
    actor_user: AuthUserPublic | None,
    optional_token: str | None,
    req_tenant_id: str,
    req_workspace_id: str,
    has_override_header: bool,
    request_method: str,
    request_path: str,
    client_ip: str | None,
) -> tuple[TenantExecutionContext | None, tuple[str, AuthUserPublic] | None]:
    resolved_user = actor_user
    verified_for_reuse: tuple[str, AuthUserPublic] | None = None
    is_diagnostic_probe = (not has_override_header) and (request_path in _DIAGNOSTIC_PROBE_PATHS)

    if not settings.database_url.strip():
        if has_override_header and resolved_user is None:
            raise AuthenticationRequiredError(
                "Yêu cầu chứa định danh tổ chức nhưng thiếu phiên đăng nhập hợp lệ."
            )
        if has_override_header and req_tenant_id not in {"", DEFAULT_TENANT_PUBLIC_ID}:
            raise TenantAccessDeniedError(
                "Từ chối truy cập chéo tổ chức trong môi trường chưa cấu hình cơ sở dữ liệu.",
                error_code="TENANT_CROSS_ACCESS_DENIED",
            )
        return None, None

    try:
        with session_scope(settings) as session:
            if resolved_user is None and optional_token:
                try:
                    active_ns = resolve_sales_source_profile(settings, None).source_namespace
                    resolved_user, _ = verify_bearer_token(
                        session,
                        raw_token=optional_token,
                        source_namespace=active_ns,
                    )
                    sec_pol = (
                        session.scalar(
                            select(IdentitySecurityPolicy).where(
                                IdentitySecurityPolicy.policy_key == "default_policy"
                            )
                        )
                        if _safe_table_exists(session, "identity_security_policies")
                        else None
                    )
                    if sec_pol is None or not sec_pol.lock_on_ip_change:
                        verified_for_reuse = (optional_token, resolved_user)
                except AuthenticationRequiredError:
                    if has_override_header:
                        raise
                    resolved_user = None

            if has_override_header and resolved_user is None:
                _record_spoof_attempt_committed(
                    settings=settings,
                    actor_user=None,
                    requested_tenant_id=req_tenant_id,
                    requested_workspace_id=req_workspace_id,
                    reason_code="UNAUTHENTICATED_TENANT_HEADER",
                    summary_vi="Chặn yêu cầu gửi tiêu đề tổ chức/không gian làm việc khi chưa xác thực hợp lệ.",
                    request_path=request_path,
                    client_ip=client_ip,
                )
                raise AuthenticationRequiredError(
                    "Yêu cầu chứa định danh tổ chức nhưng thiếu phiên đăng nhập hợp lệ."
                )

            if resolved_user is None:
                return None, None

            if not tenant_tables_exist(session):
                return None, verified_for_reuse
            allow_suspended = (
                request_path.startswith("/api/v1/tenant/admin/tenants/")
                and request_method in {"GET", "PATCH"}
            ) or request_path.startswith("/api/v1/tenant/context")
            try:
                ctx = resolve_execution_tenant_context(
                    session,
                    settings=settings,
                    current_user=resolved_user,
                    explicit_tenant_id=req_tenant_id or None,
                    explicit_workspace_id=req_workspace_id or None,
                    allow_suspended=allow_suspended,
                )
            except (TenantAccessDeniedError, TenantNotFoundError) as exc:
                _record_spoof_attempt_committed(
                    settings=settings,
                    actor_user=resolved_user,
                    requested_tenant_id=req_tenant_id,
                    requested_workspace_id=req_workspace_id,
                    reason_code=exc.error_code,
                    summary_vi=f"Chặn yêu cầu truy cập tổ chức/không gian không hợp lệ ({exc.error_code}).",
                    request_path=request_path,
                    client_ip=client_ip,
                )
                raise
            session.commit()
            return ctx, verified_for_reuse
    except (DatabaseUnavailableError, SQLAlchemyError):
        if is_diagnostic_probe:
            return None, verified_for_reuse
        raise


async def enforce_request_tenant_headers(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    optional_token: Annotated[str | None, Depends(extract_optional_bearer_token)],
) -> AsyncIterator[None]:
    """Global FastAPI guard preventing X-Tenant-ID / X-Workspace-ID / ?tenant_id= spoofing and setting request TenantContext."""
    req_tenant_id = (
        request.headers.get("x-tenant-id")
        or request.query_params.get("tenant_id")
        or ""
    ).strip()
    req_workspace_id = (
        request.headers.get("x-workspace-id")
        or request.query_params.get("workspace_id")
        or ""
    ).strip()
    has_override_header = bool(req_tenant_id or req_workspace_id)
    req_path = request.url.path
    actor_user = _resolve_override_user(request)

    # Fast-path 1: completely anonymous request with no tenant override headers -> zero threadpool or DB work.
    if actor_user is None and not optional_token and not has_override_header:
        yield
        return

    # Fast-path 2: customer-scoped storefront/cskh routes carry customer tokens (not staff auth_sessions).
    # When no tenant override header is present, skip futile staff token lookup and let require_customer verify.
    if (
        actor_user is None
        and not has_override_header
        and req_path.startswith(_CUSTOMER_BEARER_PREFIXES)
    ):
        yield
        return

    client_ip = request.client.host if request.client else None
    ctx, verified_pair = await run_in_threadpool(
        _resolve_request_tenant_ctx_sync,
        settings=settings,
        actor_user=actor_user,
        optional_token=optional_token,
        req_tenant_id=req_tenant_id,
        req_workspace_id=req_workspace_id,
        has_override_header=has_override_header,
        request_method=request.method,
        request_path=req_path,
        client_ip=client_ip,
    )
    if verified_pair is not None:
        request.state._verified_bearer_pair = verified_pair
    if ctx is None:
        yield
        return

    token = set_current_tenant_execution_context(ctx)
    try:
        yield
    finally:
        reset_current_tenant_execution_context(token)


def bind_resource_to_tenant(
    session: Session,
    *,
    tenant_db_id: int,
    workspace_db_id: int | None,
    resource_type: str,
    resource_ref_id: str,
    source_namespace: str,
) -> TenantResourceBinding | None:
    """Explicitly bind a created domain artifact (SOURCE, JOB, KNOWLEDGE_DOC, etc.) to a Tenant."""
    if not _safe_table_exists(session, "tenant_resource_bindings"):
        return None
    existing = session.scalar(
        select(TenantResourceBinding).where(
            TenantResourceBinding.resource_type == resource_type,
            TenantResourceBinding.resource_ref_id == resource_ref_id,
        )
    )
    if existing is not None:
        if existing.tenant_id != tenant_db_id:
            raise TenantAccessDeniedError(
                "Tài nguyên đã được gắn cố định cho một đơn vị tổ chức khác.",
                error_code="TENANT_CROSS_ACCESS_DENIED",
            )
        if workspace_db_id is not None and existing.workspace_id is None:
            existing.workspace_id = workspace_db_id
        existing.is_active = True
        session.flush()
        return existing

    binding = TenantResourceBinding(
        public_id=_gen_id("tres"),
        tenant_id=tenant_db_id,
        workspace_id=workspace_db_id,
        resource_type=resource_type,
        resource_ref_id=resource_ref_id,
        source_namespace=source_namespace,
        is_active=True,
    )
    session.add(binding)
    session.flush()
    return binding


def assert_resource_accessible_in_tenant(
    session: Session,
    *,
    tenant_ctx: TenantExecutionContext | None,
    resource_type: str,
    resource_ref_id: str,
    default_tenant_fallback: bool = True,
) -> None:
    """Fail-closed ownership check preventing Tenant B from accessing Tenant A or unbound legacy resources."""
    if tenant_ctx is None or not _safe_table_exists(session, "tenant_resource_bindings"):
        return
    binding = session.scalar(
        select(TenantResourceBinding).where(
            TenantResourceBinding.resource_type == resource_type,
            TenantResourceBinding.resource_ref_id == resource_ref_id,
            TenantResourceBinding.is_active.is_(True),
        )
    )
    if binding is not None:
        if binding.tenant_id != tenant_ctx.tenant_db_id:
            raise TenantAccessDeniedError(
                "Tài nguyên thuộc về đơn vị tổ chức khác; đã chặn truy cập chéo tổ chức.",
                error_code="TENANT_CROSS_ACCESS_DENIED",
            )
        return

    if not default_tenant_fallback:
        raise TenantAccessDeniedError(
            "Tài nguyên chưa được gán quyền sở hữu cho tổ chức hiện tại.",
            error_code="TENANT_CROSS_ACCESS_DENIED",
        )
    if tenant_ctx.tenant_code != DEFAULT_TENANT_CODE:
        raise TenantAccessDeniedError(
            "Tài nguyên không thuộc về đơn vị tổ chức hiện tại.",
            error_code="TENANT_CROSS_ACCESS_DENIED",
        )


def filter_accessible_resource_ids(
    session: Session,
    *,
    tenant_ctx: TenantExecutionContext | None,
    resource_type: str,
    candidate_ids: list[str],
    allow_unbound_system_ids: set[str] | None = None,
) -> set[str]:
    """Return subset of candidate_ids visible to tenant_ctx using strict resource bindings."""
    if not candidate_ids:
        return set()
    if tenant_ctx is None or not _safe_table_exists(session, "tenant_resource_bindings"):
        return set(candidate_ids)

    bindings = list(
        session.scalars(
            select(TenantResourceBinding).where(
                TenantResourceBinding.resource_type == resource_type,
                TenantResourceBinding.resource_ref_id.in_(candidate_ids),
                TenantResourceBinding.is_active.is_(True),
            )
        )
    )
    bound_map = {b.resource_ref_id: b.tenant_id for b in bindings}
    system_ids = allow_unbound_system_ids or set()
    allowed: set[str] = set()
    for ref_id in candidate_ids:
        owner_tenant_id = bound_map.get(ref_id)
        if owner_tenant_id is not None:
            if owner_tenant_id == tenant_ctx.tenant_db_id:
                allowed.add(ref_id)
        else:
            if tenant_ctx.tenant_code == DEFAULT_TENANT_CODE or ref_id in system_ids:
                allowed.add(ref_id)
    return allowed


def compute_tenant_usage_counts(
    session: Session,
    *,
    tenant_id: int,
    tenant_code: str,
) -> dict[str, int]:
    """Compute exact per-tenant usage counts without leaking sibling tenants' records."""
    workspaces_count = int(
        session.scalar(
            select(func.count(TenantWorkspace.id)).where(
                TenantWorkspace.tenant_id == tenant_id,
                TenantWorkspace.status == "ACTIVE",
            )
        )
        or 0
    )
    users_count = int(
        session.scalar(
            select(func.count(TenantMembership.id)).where(
                TenantMembership.tenant_id == tenant_id,
                TenantMembership.is_active.is_(True),
            )
        )
        or 0
    )

    ws_namespaces = sorted(
        {
            ns
            for ns in session.scalars(
                select(TenantWorkspace.bound_source_namespace).where(
                    TenantWorkspace.tenant_id == tenant_id,
                    TenantWorkspace.status == "ACTIVE",
                )
            )
            if ns
        }
    )

    bound_loc_count = int(
        session.scalar(
            select(func.count(TenantResourceBinding.id)).where(
                TenantResourceBinding.tenant_id == tenant_id,
                TenantResourceBinding.resource_type == "LOCATION",
                TenantResourceBinding.is_active.is_(True),
            )
        )
        or 0
    )
    if tenant_code == DEFAULT_TENANT_CODE and ws_namespaces:
        bound_loc_refs = select(TenantResourceBinding.resource_ref_id).where(
            TenantResourceBinding.resource_type == "LOCATION",
            TenantResourceBinding.is_active.is_(True),
        )
        legacy_locs = int(
            session.scalar(
                select(func.count(OrgLocation.id)).where(
                    OrgLocation.source_namespace.in_(ws_namespaces),
                    OrgLocation.is_system_unknown.is_(False),
                    OrgLocation.status == "ACTIVE",
                    ~OrgLocation.public_id.in_(bound_loc_refs),
                )
            )
            or 0
        )
        locations_count = bound_loc_count + legacy_locs
    else:
        locations_count = bound_loc_count

    data_sources_count = _count_scoped_domain_objects(
        session,
        tenant_id=tenant_id,
        tenant_code=tenant_code,
        resource_type="SOURCE",
        domain_table_name="data_sources",
        ref_column_name="public_id",
    )
    knowledge_docs_count = _count_scoped_domain_objects(
        session,
        tenant_id=tenant_id,
        tenant_code=tenant_code,
        resource_type="KNOWLEDGE_DOC",
        domain_table_name="knowledge_documents",
        ref_column_name="doc_code",
    )

    day_start = _utc_now().replace(hour=0, minute=0, second=0, microsecond=0)
    ai_requests_today = int(
        session.scalar(
            select(func.count(TenantResourceBinding.id)).where(
                TenantResourceBinding.tenant_id == tenant_id,
                TenantResourceBinding.resource_type == "AI_CACHE_NS",
                TenantResourceBinding.resource_ref_id.like("req:%"),
                TenantResourceBinding.created_at >= day_start,
            )
        )
        or 0
    )
    jobs_today = int(
        session.scalar(
            select(func.count(TenantResourceBinding.id)).where(
                TenantResourceBinding.tenant_id == tenant_id,
                TenantResourceBinding.resource_type == "JOB",
                TenantResourceBinding.created_at >= day_start,
            )
        )
        or 0
    )

    return {
        "workspaces_count": workspaces_count,
        "users_count": users_count,
        "locations_count": locations_count,
        "data_sources_count": data_sources_count,
        "knowledge_docs_count": knowledge_docs_count,
        "ai_requests_today": ai_requests_today,
        "jobs_today": jobs_today,
    }


def _count_scoped_domain_objects(
    session: Session,
    *,
    tenant_id: int,
    tenant_code: str,
    resource_type: str,
    domain_table_name: str,
    ref_column_name: str,
) -> int:
    bound_count = int(
        session.scalar(
            select(func.count(TenantResourceBinding.id)).where(
                TenantResourceBinding.tenant_id == tenant_id,
                TenantResourceBinding.resource_type == resource_type,
                TenantResourceBinding.is_active.is_(True),
            )
        )
        or 0
    )
    if tenant_code != DEFAULT_TENANT_CODE or not _safe_table_exists(session, domain_table_name):
        return bound_count

    extra_filter = (
        " AND is_deleted = false AND origin_channel != 'SYSTEM_SEEDED'"
        if domain_table_name == "knowledge_documents"
        else ""
    )
    sql = text(
        f"SELECT COUNT(*) FROM {domain_table_name} "
        f"WHERE {ref_column_name} NOT IN ("
        "SELECT resource_ref_id FROM tenant_resource_bindings "
        "WHERE resource_type = :rtype AND is_active = true"
        f"){extra_filter}"
    )
    legacy_count = int(session.execute(sql, {"rtype": resource_type}).scalar() or 0)
    return bound_count + legacy_count


def enforce_tenant_quota(
    session: Session,
    *,
    tenant_ctx: TenantExecutionContext | None,
    resource_kind: QuotaResourceKind,
) -> None:
    """Enforce per-tenant resource caps (HTTP 429 TENANT_QUOTA_EXCEEDED) cleanly across workspaces, users, sources, docs, AI & jobs."""
    if tenant_ctx is None or not _safe_table_exists(session, "tenant_quotas"):
        return
    quota = session.get(TenantQuota, tenant_ctx.tenant_db_id)
    if quota is None or not quota.enforce_quotas:
        return

    usage = compute_tenant_usage_counts(
        session,
        tenant_id=tenant_ctx.tenant_db_id,
        tenant_code=tenant_ctx.tenant_code,
    )
    limits_map: dict[QuotaResourceKind, tuple[int, int, str]] = {
        "workspace": (
            usage["workspaces_count"],
            int(quota.max_workspaces),
            "không gian làm việc",
        ),
        "user": (usage["users_count"], int(quota.max_users), "thành viên"),
        "location": (usage["locations_count"], int(quota.max_locations), "chi nhánh"),
        "source": (usage["data_sources_count"], int(quota.max_data_sources), "nguồn dữ liệu"),
        "knowledge_doc": (
            usage["knowledge_docs_count"],
            int(quota.max_knowledge_docs),
            "tài liệu tri thức",
        ),
        "ai_request": (
            usage["ai_requests_today"],
            int(quota.max_ai_requests_per_day),
            "lượt hỏi trợ lý phân tích trong ngày",
        ),
        "job": (
            usage["jobs_today"],
            int(quota.max_jobs_per_day),
            "tác vụ nền trong ngày",
        ),
    }
    used, max_allowed, label_vi = limits_map[resource_kind]
    if used >= max_allowed:
        raise TenantQuotaExceededError(
            f"Đơn vị tổ chức '{tenant_ctx.tenant_name}' đã đạt hạn mức tối đa ({used}/{max_allowed}) cho {label_vi}.",
            error_code="TENANT_QUOTA_EXCEEDED",
        )


def record_tenant_ai_request_usage(
    session: Session,
    *,
    tenant_ctx: TenantExecutionContext | None,
    trace_id: str,
    source_namespace: str,
) -> None:
    """Record daily AI invocation count against tenant quota without touching cache state."""
    if tenant_ctx is None or not _safe_table_exists(session, "tenant_resource_bindings"):
        return
    bind_resource_to_tenant(
        session,
        tenant_db_id=tenant_ctx.tenant_db_id,
        workspace_db_id=tenant_ctx.workspace_db_id,
        resource_type="AI_CACHE_NS",
        resource_ref_id=f"req:{trace_id[:80]}",
        source_namespace=source_namespace,
    )
