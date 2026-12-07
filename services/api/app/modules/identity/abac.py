"""Server-side Attribute-Based Access Control (ABAC) evaluator & runtime enforcer (IDENTITY-68)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import IdentityForbiddenError
from app.db.session import session_scope
from app.modules.audit.writer import record_central_audit_event_safe
from app.modules.auth.models import AuthSession
from app.modules.auth.schemas import AuthUserPublic, LocationAccessMode, UserRole
from app.modules.identity.models import (
    IdentityAbacPolicy,
    IdentitySecurityPolicy,
    IdentitySessionMetadata,
)
from app.modules.identity.schemas import AbacActionScope, AbacDomain, AbacEvaluateResponse

_UTC_PLUS_7 = timezone(timedelta(hours=7))


def _hour_in_range(hour: int, start: int | None, end: int | None) -> bool:
    if start is None or end is None:
        return True
    if start <= end:
        return start <= hour <= end
    return hour >= start or hour <= end


def _identity_table_exists(session: Session, table_name: str) -> bool:
    bind = session.get_bind()
    if bind is None:
        return False
    schema = session.execute(text("SELECT current_schema()")).scalar()
    return bool(inspect(session.connection()).has_table(table_name, schema=schema))


def evaluate_abac_access(
    session: Session,
    *,
    role: UserRole,
    location_access_mode: LocationAccessMode,
    mfa_verified: bool,
    resource_domain: AbacDomain,
    action_scope: AbacActionScope,
    evaluate_hour_utc7: int | None = None,
) -> AbacEvaluateResponse:
    """Evaluate active ABAC rules deterministically by ascending priority (explicit ALLOW/DENY)."""
    if not _identity_table_exists(session, "identity_abac_policies"):
        return AbacEvaluateResponse(
            allowed=True,
            abac_enforced=False,
            reason_vi="Không có quy tắc thuộc tính nào chặn thao tác này.",
        )

    sec_policy = (
        session.scalar(
            select(IdentitySecurityPolicy).where(IdentitySecurityPolicy.policy_key == "default_policy")
        )
        if _identity_table_exists(session, "identity_security_policies")
        else None
    )
    enforced = True if sec_policy is None else bool(sec_policy.abac_enforced)
    if not enforced:
        return AbacEvaluateResponse(
            allowed=True,
            abac_enforced=False,
            reason_vi="Đánh giá thuộc tính đang tắt theo cấu hình hệ thống.",
        )

    hour = (
        int(evaluate_hour_utc7)
        if evaluate_hour_utc7 is not None
        else datetime.now(_UTC_PLUS_7).hour
    )

    rules = list(
        session.scalars(
            select(IdentityAbacPolicy)
            .where(IdentityAbacPolicy.is_active.is_(True))
            .order_by(IdentityAbacPolicy.priority.asc(), IdentityAbacPolicy.id.asc())
        )
    )

    for rule in rules:
        if rule.resource_domain != "ALL" and rule.resource_domain != resource_domain:
            continue
        if rule.action_scope != "ALL" and rule.action_scope != action_scope:
            continue
        if rule.target_role is not None and rule.target_role != role:
            continue
        if (
            rule.condition_location_access_mode is not None
            and rule.condition_location_access_mode != location_access_mode
        ):
            continue

        outside_hours = not _hour_in_range(
            hour, rule.condition_allowed_hour_start, rule.condition_allowed_hour_end
        )
        missing_mfa = bool(rule.condition_require_mfa) and not mfa_verified

        if rule.effect == "DENY":
            if rule.condition_require_mfa:
                if missing_mfa:
                    return AbacEvaluateResponse(
                        allowed=False,
                        abac_enforced=True,
                        matched_policy_id=rule.public_id,
                        matched_policy_name=rule.policy_name,
                        reason_vi=(
                            rule.description_vi
                            or "Chính sách truy cập yêu cầu phiên đã hoàn tất xác thực hai bước."
                        ),
                    )
                continue
            if rule.condition_allowed_hour_start is not None and rule.condition_allowed_hour_end is not None:
                if outside_hours:
                    return AbacEvaluateResponse(
                        allowed=False,
                        abac_enforced=True,
                        matched_policy_id=rule.public_id,
                        matched_policy_name=rule.policy_name,
                        reason_vi=(
                            rule.description_vi
                            or f"Ngoài khung giờ cho phép ({rule.condition_allowed_hour_start:02d}:00–{rule.condition_allowed_hour_end:02d}:59)."
                        ),
                    )
                continue
            return AbacEvaluateResponse(
                allowed=False,
                abac_enforced=True,
                matched_policy_id=rule.public_id,
                matched_policy_name=rule.policy_name,
                reason_vi=rule.description_vi or f"Bị chặn bởi chính sách {rule.policy_name}.",
            )

        # Explicit ALLOW rule
        if not missing_mfa and not outside_hours:
            return AbacEvaluateResponse(
                allowed=True,
                abac_enforced=True,
                matched_policy_id=rule.public_id,
                matched_policy_name=rule.policy_name,
                reason_vi=rule.description_vi or f"Được phép theo chính sách {rule.policy_name}.",
            )

    return AbacEvaluateResponse(
        allowed=True,
        abac_enforced=True,
        reason_vi="Không có quy tắc thuộc tính nào chặn thao tác này.",
    )


def enforce_abac_access(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    resource_domain: AbacDomain,
    action_scope: AbacActionScope,
    token_hash: str | None = None,
) -> None:
    """Enforce active ABAC policies and emit an immutable audit record when access is denied."""
    if not _identity_table_exists(session, "identity_abac_policies"):
        return

    mfa_verified = False
    if _identity_table_exists(session, "identity_session_metadata"):
        if token_hash:
            meta = session.scalar(
                select(IdentitySessionMetadata)
                .join(AuthSession, AuthSession.id == IdentitySessionMetadata.session_id)
                .where(
                    AuthSession.token_hash == token_hash,
                    AuthSession.user_id == current_user.id,
                )
            )
            mfa_verified = bool(meta is not None and meta.mfa_verified)
        else:
            meta = session.scalar(
                select(IdentitySessionMetadata)
                .join(AuthSession, AuthSession.id == IdentitySessionMetadata.session_id)
                .where(
                    AuthSession.user_id == current_user.id,
                    AuthSession.revoked_at.is_(None),
                )
                .order_by(AuthSession.created_at.desc(), AuthSession.id.desc())
            )
            mfa_verified = bool(meta is not None and meta.mfa_verified)

    result = evaluate_abac_access(
        session,
        role=current_user.role,
        location_access_mode=current_user.location_access_mode,
        mfa_verified=mfa_verified,
        resource_domain=resource_domain,
        action_scope=action_scope,
    )
    if result.allowed:
        return

    auth_ns = settings.sales_default_namespace.strip() or "default_retail"
    with session_scope(settings) as audit_session:
        if (
            record_central_audit_event_safe(
                audit_session,
                source_namespace=auth_ns,
                event_domain="ACCESS_CONTROL",
                event_action="ABAC_ACCESS_DENIED",
                severity="HIGH",
                actor_user_id=current_user.id,
                actor_username=current_user.username,
                actor_role=current_user.role,
                target_type="ABAC_POLICY",
                target_id=result.matched_policy_id or resource_domain,
                outcome="DENIED",
                summary_vi=f"Chặn truy cập {resource_domain}/{action_scope} cho {current_user.username}: {result.reason_vi}",
                details={
                    "resource_domain": resource_domain,
                    "action_scope": action_scope,
                    "mfa_verified": mfa_verified,
                    "policy_name": result.matched_policy_name,
                },
            )
            is not None
        ):
            audit_session.commit()

    raise IdentityForbiddenError(result.reason_vi, error_code="ABAC_POLICY_DENIED")
