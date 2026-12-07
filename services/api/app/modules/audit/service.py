"""Business service for centralized audit queries, privacy policy, access reviews, threat reviews, and backups (AUDIT-67)."""

from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
import io
import json
import secrets
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    AuditConflictError,
    AuditResourceNotFoundError,
    AuditValidationError,
    LocationAccessDeniedError,
)
from app.modules.audit.backup import (
    create_consistent_backup_bundle,
    run_isolated_restore_verification,
)
from app.modules.audit.models import (
    AccessReviewAttestation,
    BackupRecoveryManifest,
    CentralAuditEvent,
    PrivacyAccessReviewPolicy,
    SecurityThreatReview,
)
from app.modules.audit.schemas import (
    AccessReviewAttestationItem,
    AccessReviewType,
    AuditOverviewSummaryResponse,
    AuditWorkspaceResponse,
    BackupRecoveryManifestItem,
    CentralAuditEventItem,
    CentralAuditEventsResponse,
    ChainVerificationResponse,
    CreateBackupRequest,
    DecideAccessReviewRequest,
    PrivacyAccessReviewPolicyPublic,
    SecurityThreatReviewItem,
    UpdatePrivacyPolicyRequest,
    VerifyThreatReviewRequest,
)
from app.modules.audit.writer import record_central_audit_event, verify_central_audit_chain
from app.modules.auth.models import AuthSession, AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.customers.models import CustomerPiiIdentity
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.sales.profiles import resolve_sales_source_profile

_DEFAULT_THREAT_MATRIX: tuple[tuple[str, str, str, str, str, str, str], ...] = (
    (
        "AUTH",
        "Xác thực & Phiên đăng nhập",
        "BROKEN_ACCESS_CONTROL",
        "P0",
        "MITIGATED",
        "Mật khẩu băm Argon2id, khóa chống dò timing, giới hạn đăng nhập sai cục bộ, Bearer token SHA-256 thu hồi tức thời và cookie HttpOnly.",
        "app/modules/auth/",
    ),
    (
        "ORG_SCOPE",
        "Phân quyền RBAC & Cô lập Chi nhánh",
        "BROKEN_ACCESS_CONTROL",
        "P0",
        "MITIGATED",
        "Mọi truy vấn đọc/ghi/xuất dữ liệu đều kiểm tra quyền vai trò và UserLocationScope theo chi nhánh phía máy chủ, từ chối chéo phạm vi HTTP 403.",
        "app/modules/organization/access.py",
    ),
    (
        "SALES_FINANCE",
        "Bán hàng, Giá vốn & Hoàn trả",
        "DATA_TAMPERING",
        "P0",
        "MITIGATED",
        "Khóa dòng SELECT FOR UPDATE tăng dần, bất biến ảnh chụp giá vốn lúc xuất, chặn trả/hoàn vượt và chống trùng khóa idempotency.",
        "app/modules/sales/, app/modules/finance/",
    ),
    (
        "INVENTORY_PURCHASING",
        "Sổ kho, Chuyển kho & Mua hàng",
        "DATA_TAMPERING",
        "P0",
        "MITIGATED",
        "Phương trình sổ kho có CheckConstraint chống âm kho, chứng từ nhận/điều chuyển 2 bước và không tự đặt hàng ngầm.",
        "app/modules/inventory/, app/modules/purchasing/",
    ),
    (
        "CUSTOMERS_PII",
        "Dữ liệu Khách hàng & Quyền riêng tư",
        "PII_LEAK",
        "P0",
        "MITIGATED",
        "Cô lập thông tin liên hệ sang bảng riêng che giấu mặc định, ghi nhật ký mở xem PII, hỗ trợ từ chối phân nhóm và xóa ẩn danh vĩnh viễn.",
        "app/modules/customers/",
    ),
    (
        "AI_RAG_AGENTS",
        "Trợ lý AI, Tài liệu & Quy trình Agent",
        "INJECTION",
        "P0",
        "MITIGATED_WITH_LIMITS",
        "Cấm SQL tự do, cô lập dữ liệu tài liệu bằng thẻ đánh dấu không tin cậy, chặn trích xuất PII/bí mật và hậu kiểm số học.",
        "app/ai/",
    ),
    (
        "LAKEHOUSE_ML",
        "Kho dữ liệu tổng hợp & Dự báo",
        "DATA_TAMPERING",
        "P1",
        "MITIGATED",
        "Khóa phiên chụp bảo lưu không xóa khi còn tham chiếu, kiểm định toàn vẹn hồ sơ và chặn rò rỉ dữ liệu tương lai.",
        "app/modules/lakehouse/, app/ml/",
    ),
    (
        "BACKUP_DR",
        "Sao lưu Đồng bộ & Khôi phục Cô lập",
        "BACKUP_TAMPERING",
        "P0",
        "MITIGATED",
        "Gói sao lưu REPEATABLE READ kèm băm SHA-256, tách riêng mã hóa CTR-HMAC phân vùng xác thực, không đóng gói .env và kiểm thử khôi phục trên lược đồ tạm.",
        "app/modules/audit/backup.py",
    ),
)

_BASELINE_AUDIT_EVENTS: tuple[tuple[str, str, str, str], ...] = (
    (
        "ACCESS_CONTROL",
        "CENTRAL_AUDIT_INITIALIZED",
        "INFO",
        "Khởi tạo sổ nhật ký kiểm toán tập trung chỉ thêm mới kèm chuỗi băm kiểm tra toàn vẹn.",
    ),
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _resolve_ns_and_scope(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> tuple[str, UserLocationScope]:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    return profile.source_namespace, scope


def _require_all_locations_admin(current_user: AuthUserPublic, scope: UserLocationScope) -> None:
    if not current_user.is_admin or current_user.role != "admin" or (scope.enforced and not scope.has_all_access):
        raise LocationAccessDeniedError(
            "Thao tác quản trị kiểm toán, chính sách riêng tư hoặc sao lưu toàn hệ thống yêu cầu quyền Quản trị viên."
        )


def ensure_audit_governance_baseline(
    session: Session,
    *,
    source_namespace: str,
    actor: AuthUserPublic | None = None,
) -> PrivacyAccessReviewPolicy:
    """Idempotently initialize privacy policy and 8 per-module threat reviews for source_namespace."""
    now = _utc_now()
    policy = session.scalar(
        select(PrivacyAccessReviewPolicy).where(
            PrivacyAccessReviewPolicy.source_namespace == source_namespace
        )
    )
    if policy is None:
        policy = PrivacyAccessReviewPolicy(
            public_id=_gen_id("privpol"),
            source_namespace=source_namespace,
            audit_retention_days=365,
            mask_ip_addresses=True,
            mask_pii_in_exports=True,
            export_max_rows_scoped=10000,
            export_require_scope_check=True,
            auth_backup_encryption_required=True,
            backup_retention_count=7,
            last_threat_review_at=now,
            updated_by_user_id=actor.id if actor else None,
            created_at=now,
            updated_at=now,
        )
        session.add(policy)
        session.flush()

    existing_modules = set(
        session.scalars(
            select(SecurityThreatReview.module_code).where(
                SecurityThreatReview.source_namespace == source_namespace
            )
        )
    )
    for mod_code, label_vi, cat, sev, ctrl, mit_vi, ev_ref in _DEFAULT_THREAT_MATRIX:
        if mod_code in existing_modules:
            continue
        session.add(
            SecurityThreatReview(
                public_id=_gen_id("thrt"),
                source_namespace=source_namespace,
                module_code=mod_code,
                module_label_vi=label_vi,
                threat_category=cat,
                severity=sev,
                control_status=ctrl,
                mitigation_summary_vi=mit_vi,
                evidence_ref=ev_ref,
                last_verified_at=now,
                verified_by_user_id=actor.id if actor else None,
                created_at=now,
                updated_at=now,
            )
        )

    ev_count = int(
        session.scalar(
            select(func.count(CentralAuditEvent.id)).where(
                CentralAuditEvent.source_namespace == source_namespace
            )
        )
        or 0
    )
    if ev_count == 0:
        for domain, action, sev, summary_vi in _BASELINE_AUDIT_EVENTS:
            record_central_audit_event(
                session,
                source_namespace=source_namespace,
                event_domain=domain,
                event_action=action,
                severity=sev,
                actor_user_id=actor.id if actor else None,
                actor_username=actor.username if actor else "system",
                actor_role=actor.role if actor else "system",
                target_type="AUDIT_LEDGER",
                target_id=source_namespace,
                outcome="SUCCEEDED",
                summary_vi=summary_vi,
                details={"append_only": True, "hash_chain": "SHA-256"},
                now=now,
            )
    session.flush()
    return policy


def _location_maps(
    session: Session,
    *,
    source_namespace: str,
) -> tuple[dict[int, OrgLocation], dict[str, OrgLocation]]:
    locs = list(
        session.scalars(
            select(OrgLocation).where(OrgLocation.source_namespace == source_namespace)
        )
    )
    return {int(l.id): l for l in locs}, {l.public_id: l for l in locs}


def _to_event_item(
    row: CentralAuditEvent,
    *,
    loc_by_id: dict[int, OrgLocation],
) -> CentralAuditEventItem:
    loc = loc_by_id.get(int(row.location_id)) if row.location_id is not None else None
    return CentralAuditEventItem(
        audit_id=row.public_id,
        sequence_no=int(row.sequence_no),
        prev_entry_hash=row.prev_entry_hash,
        entry_hash=row.entry_hash,
        event_domain=row.event_domain,  # type: ignore[arg-type]
        event_action=row.event_action,
        severity=row.severity,  # type: ignore[arg-type]
        actor_username_redacted=row.actor_username_redacted,
        actor_role=row.actor_role,
        location_id=loc.public_id if loc else None,
        location_name=loc.location_name if loc else None,
        target_type=row.target_type,
        target_id=row.target_id,
        outcome=row.outcome,  # type: ignore[arg-type]
        ip_masked=row.ip_masked,
        summary_vi=row.summary_vi,
        details_redacted_json=row.details_redacted_json,
        redaction_applied=bool(row.redaction_applied),
        retention_until=row.retention_until,
        created_at=row.created_at,
    )


def _to_policy_public(row: PrivacyAccessReviewPolicy) -> PrivacyAccessReviewPolicyPublic:
    return PrivacyAccessReviewPolicyPublic(
        policy_id=row.public_id,
        source_namespace=row.source_namespace,
        audit_retention_days=int(row.audit_retention_days),
        mask_ip_addresses=bool(row.mask_ip_addresses),
        mask_pii_in_exports=bool(row.mask_pii_in_exports),
        export_max_rows_scoped=int(row.export_max_rows_scoped),
        export_require_scope_check=bool(row.export_require_scope_check),
        auth_backup_encryption_required=bool(row.auth_backup_encryption_required),
        backup_retention_count=int(row.backup_retention_count),
        last_access_review_at=row.last_access_review_at,
        last_threat_review_at=row.last_threat_review_at,
        updated_at=row.updated_at,
    )


def _to_review_item(
    row: AccessReviewAttestation,
    *,
    usernames_by_id: dict[int, str],
) -> AccessReviewAttestationItem:
    try:
        parsed = json.loads(row.findings_json) if row.findings_json else {}
    except Exception:  # noqa: BLE001
        parsed = {}
    return AccessReviewAttestationItem(
        review_id=row.public_id,
        review_type=row.review_type,  # type: ignore[arg-type]
        subject_user_id=row.subject_user_id,
        subject_username=(
            usernames_by_id.get(int(row.subject_user_id))
            if row.subject_user_id is not None
            else None
        ),
        requested_role=row.requested_role,
        requested_location_mode=row.requested_location_mode,
        status=row.status,  # type: ignore[arg-type]
        findings_summary_vi=row.findings_summary_vi,
        findings=parsed if isinstance(parsed, dict) else {},
        reviewed_by_username=(
            usernames_by_id.get(int(row.reviewed_by_user_id))
            if row.reviewed_by_user_id is not None
            else None
        ),
        review_note=row.review_note,
        created_at=row.created_at,
        reviewed_at=row.reviewed_at,
    )


def _to_threat_item(
    row: SecurityThreatReview,
    *,
    usernames_by_id: dict[int, str],
) -> SecurityThreatReviewItem:
    return SecurityThreatReviewItem(
        review_id=row.public_id,
        module_code=row.module_code,
        module_label_vi=row.module_label_vi,
        threat_category=row.threat_category,
        severity=row.severity,  # type: ignore[arg-type]
        control_status=row.control_status,  # type: ignore[arg-type]
        mitigation_summary_vi=row.mitigation_summary_vi,
        evidence_ref=row.evidence_ref,
        last_verified_at=row.last_verified_at,
        verified_by_username=(
            usernames_by_id.get(int(row.verified_by_user_id))
            if row.verified_by_user_id is not None
            else None
        ),
    )


def _to_backup_item(
    row: BackupRecoveryManifest,
    *,
    usernames_by_id: dict[int, str],
) -> BackupRecoveryManifestItem:
    try:
        parsed_report = json.loads(row.restore_report_json) if row.restore_report_json else {}
    except Exception:  # noqa: BLE001
        parsed_report = {}
    return BackupRecoveryManifestItem(
        backup_id=row.public_id,
        bundle_code=row.bundle_code,
        bundle_scope=row.bundle_scope,  # type: ignore[arg-type]
        status=row.status,  # type: ignore[arg-type]
        bundle_relpath=row.bundle_relpath,
        manifest_sha256=row.manifest_sha256,
        db_dump_sha256=row.db_dump_sha256,
        auth_partition_included=bool(row.auth_partition_included),
        auth_partition_encrypted=bool(row.auth_partition_encrypted),
        auth_partition_policy_note=row.auth_partition_policy_note,
        gold_snapshot_id=row.gold_snapshot_id,
        gold_manifest_sha256=row.gold_manifest_sha256,
        active_model_run_id=row.active_model_run_id,
        active_model_sha256=row.active_model_sha256,
        db_tables_count=int(row.db_tables_count),
        db_total_rows=int(row.db_total_rows),
        artifact_bytes=int(row.artifact_bytes),
        restore_tested_at=row.restore_tested_at,
        restore_verification_status=row.restore_verification_status,  # type: ignore[arg-type]
        restore_report=parsed_report if isinstance(parsed_report, dict) else {},
        created_by_username=(
            usernames_by_id.get(int(row.created_by_user_id))
            if row.created_by_user_id is not None
            else None
        ),
        created_at=row.created_at,
    )


def _build_scoped_event_filters(
    *,
    source_namespace: str,
    scope: UserLocationScope,
    loc_by_pub: dict[str, OrgLocation],
    event_domain: str | None = None,
    severity: str | None = None,
    outcome: str | None = None,
    location_id: str | None = None,
    q: str | None = None,
) -> list[Any]:
    filters: list[Any] = [CentralAuditEvent.source_namespace == source_namespace]
    if scope.enforced and not scope.has_all_access:
        if location_id and location_id.strip():
            assert_location_id_permitted(scope, location_id.strip())
            loc_obj = loc_by_pub.get(location_id.strip())
            if loc_obj is None:
                raise LocationAccessDeniedError("Không tìm thấy đơn vị hợp lệ trong phạm vi.")
            filters.append(CentralAuditEvent.location_id == loc_obj.id)
        elif scope.allowed_location_ids:
            filters.append(CentralAuditEvent.location_id.in_(list(scope.allowed_location_ids)))
        else:
            filters.append(CentralAuditEvent.id == -1)
    elif location_id and location_id.strip():
        loc_obj = loc_by_pub.get(location_id.strip())
        if loc_obj is not None:
            filters.append(CentralAuditEvent.location_id == loc_obj.id)
        else:
            filters.append(CentralAuditEvent.id == -1)

    if event_domain and event_domain.strip():
        filters.append(CentralAuditEvent.event_domain == event_domain.strip())
    if severity and severity.strip():
        filters.append(CentralAuditEvent.severity == severity.strip())
    if outcome and outcome.strip():
        filters.append(CentralAuditEvent.outcome == outcome.strip())
    if q and q.strip():
        like = f"%{q.strip()}%"
        filters.append(
            or_(
                CentralAuditEvent.event_action.ilike(like),
                CentralAuditEvent.summary_vi.ilike(like),
                CentralAuditEvent.actor_username_redacted.ilike(like),
                CentralAuditEvent.target_id.ilike(like),
            )
        )
    return filters


def get_audit_overview_summary(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> AuditOverviewSummaryResponse:
    """Return permission/scope-aware summary for authorized managers/admins on /dashboard."""
    source_namespace, scope = _resolve_ns_and_scope(
        session, settings=settings, current_user=current_user
    )
    ensure_audit_governance_baseline(session, source_namespace=source_namespace, actor=current_user)
    session.commit()

    is_admin_all = bool(
        current_user.is_admin and current_user.role == "admin" and not (scope.enforced and not scope.has_all_access)
    )
    loc_by_id, loc_by_pub = _location_maps(session, source_namespace=source_namespace)
    filters = _build_scoped_event_filters(
        source_namespace=source_namespace,
        scope=scope,
        loc_by_pub=loc_by_pub,
    )
    since_24h = _utc_now() - timedelta(hours=24)

    events_24h = int(
        session.scalar(
            select(func.count(CentralAuditEvent.id)).where(
                *filters, CentralAuditEvent.created_at >= since_24h
            )
        )
        or 0
    )
    denied_24h = int(
        session.scalar(
            select(func.count(CentralAuditEvent.id)).where(
                *filters,
                CentralAuditEvent.created_at >= since_24h,
                CentralAuditEvent.outcome.in_(("DENIED", "FAILED")),
            )
        )
        or 0
    )
    latest_rows = list(
        session.scalars(
            select(CentralAuditEvent)
            .where(*filters)
            .order_by(CentralAuditEvent.sequence_no.desc(), CentralAuditEvent.id.desc())
            .limit(4)
        )
    )

    chain_ok, _, _ = verify_central_audit_chain(session, source_namespace=source_namespace)
    pending_reviews = 0
    open_p0 = 0
    latest_bk: BackupRecoveryManifest | None = None
    if is_admin_all:
        pending_reviews = int(
            session.scalar(
                select(func.count(AccessReviewAttestation.id)).where(
                    AccessReviewAttestation.source_namespace == source_namespace,
                    AccessReviewAttestation.status == "PENDING_REVIEW",
                )
            )
            or 0
        )
        open_p0 = int(
            session.scalar(
                select(func.count(SecurityThreatReview.id)).where(
                    SecurityThreatReview.source_namespace == source_namespace,
                    SecurityThreatReview.severity == "P0",
                    SecurityThreatReview.control_status == "OPEN_GAP",
                )
            )
            or 0
        )
        latest_bk = session.scalar(
            select(BackupRecoveryManifest)
            .where(BackupRecoveryManifest.source_namespace == source_namespace)
            .order_by(BackupRecoveryManifest.created_at.desc(), BackupRecoveryManifest.id.desc())
            .limit(1)
        )

    return AuditOverviewSummaryResponse(
        source_namespace=source_namespace,
        applied_location_scope="SCOPED" if (scope.enforced and not scope.has_all_access) else "ALL_LOCATIONS",
        can_manage_audit="audit:manage" in current_user.permissions and is_admin_all,
        can_manage_backups="backup:manage" in current_user.permissions and is_admin_all,
        chain_verified=chain_ok,
        events_last_24h=events_24h,
        denied_or_failed_24h=denied_24h,
        pending_access_reviews=pending_reviews,
        open_p0_gaps=open_p0,
        latest_backup_status=latest_bk.status if latest_bk else None,  # type: ignore[arg-type]
        latest_restore_status=latest_bk.restore_verification_status if latest_bk else None,  # type: ignore[arg-type]
        latest_restore_tested_at=latest_bk.restore_tested_at if latest_bk else None,
        latest_events=[_to_event_item(r, loc_by_id=loc_by_id) for r in latest_rows],
    )


def get_audit_workspace(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    limit: int = 80,
) -> AuditWorkspaceResponse:
    """Return full security/audit/privacy/backup workspace scoped to user permissions."""
    source_namespace, scope = _resolve_ns_and_scope(
        session, settings=settings, current_user=current_user
    )
    policy = ensure_audit_governance_baseline(
        session, source_namespace=source_namespace, actor=current_user
    )
    session.commit()

    is_admin_all = bool(
        current_user.is_admin and current_user.role == "admin" and not (scope.enforced and not scope.has_all_access)
    )
    loc_by_id, loc_by_pub = _location_maps(session, source_namespace=source_namespace)
    filters = _build_scoped_event_filters(
        source_namespace=source_namespace, scope=scope, loc_by_pub=loc_by_pub
    )

    total_events = int(
        session.scalar(select(func.count(CentralAuditEvent.id)).where(*filters)) or 0
    )
    events_rows = list(
        session.scalars(
            select(CentralAuditEvent)
            .where(*filters)
            .order_by(CentralAuditEvent.sequence_no.desc(), CentralAuditEvent.id.desc())
            .limit(max(1, min(limit, 250)))
        )
    )
    chain_ok, _, _ = verify_central_audit_chain(session, source_namespace=source_namespace)

    usernames_by_id = {
        int(u.id): u.username
        for u in session.scalars(select(AuthUser))
    }

    access_reviews: list[AccessReviewAttestationItem] = []
    threat_reviews: list[SecurityThreatReviewItem] = []
    backups: list[BackupRecoveryManifestItem] = []
    if is_admin_all:
        access_rows = list(
            session.scalars(
                select(AccessReviewAttestation)
                .where(AccessReviewAttestation.source_namespace == source_namespace)
                .order_by(AccessReviewAttestation.created_at.desc(), AccessReviewAttestation.id.desc())
                .limit(50)
            )
        )
        access_reviews = [
            _to_review_item(r, usernames_by_id=usernames_by_id) for r in access_rows
        ]
        threat_rows = list(
            session.scalars(
                select(SecurityThreatReview)
                .where(SecurityThreatReview.source_namespace == source_namespace)
                .order_by(SecurityThreatReview.severity.asc(), SecurityThreatReview.module_code.asc())
            )
        )
        threat_reviews = [
            _to_threat_item(r, usernames_by_id=usernames_by_id) for r in threat_rows
        ]
        backup_rows = list(
            session.scalars(
                select(BackupRecoveryManifest)
                .where(BackupRecoveryManifest.source_namespace == source_namespace)
                .order_by(BackupRecoveryManifest.created_at.desc(), BackupRecoveryManifest.id.desc())
                .limit(30)
            )
        )
        backups = [_to_backup_item(r, usernames_by_id=usernames_by_id) for r in backup_rows]

    return AuditWorkspaceResponse(
        source_namespace=source_namespace,
        applied_location_scope="SCOPED" if (scope.enforced and not scope.has_all_access) else "ALL_LOCATIONS",
        can_manage_audit="audit:manage" in current_user.permissions and is_admin_all,
        can_manage_backups="backup:manage" in current_user.permissions and is_admin_all,
        append_only_enforced=True,
        chain_verified=chain_ok,
        total_events_count=total_events,
        events=[_to_event_item(r, loc_by_id=loc_by_id) for r in events_rows],
        policy=_to_policy_public(policy),
        access_reviews=access_reviews,
        threat_reviews=threat_reviews,
        backups=backups,
    )


def list_audit_events(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    event_domain: str | None = None,
    severity: str | None = None,
    outcome: str | None = None,
    location_id: str | None = None,
    q: str | None = None,
    limit: int = 100,
) -> CentralAuditEventsResponse:
    """List append-only central audit events strictly honoring ORG-45 location scope."""
    source_namespace, scope = _resolve_ns_and_scope(
        session, settings=settings, current_user=current_user
    )
    ensure_audit_governance_baseline(session, source_namespace=source_namespace, actor=current_user)
    loc_by_id, loc_by_pub = _location_maps(session, source_namespace=source_namespace)
    filters = _build_scoped_event_filters(
        source_namespace=source_namespace,
        scope=scope,
        loc_by_pub=loc_by_pub,
        event_domain=event_domain,
        severity=severity,
        outcome=outcome,
        location_id=location_id,
        q=q,
    )
    total = int(session.scalar(select(func.count(CentralAuditEvent.id)).where(*filters)) or 0)
    rows = list(
        session.scalars(
            select(CentralAuditEvent)
            .where(*filters)
            .order_by(CentralAuditEvent.sequence_no.desc(), CentralAuditEvent.id.desc())
            .limit(max(1, min(limit, 500)))
        )
    )
    chain_ok, _, _ = verify_central_audit_chain(session, source_namespace=source_namespace)
    session.commit()
    return CentralAuditEventsResponse(
        source_namespace=source_namespace,
        applied_location_scope="SCOPED" if (scope.enforced and not scope.has_all_access) else "ALL_LOCATIONS",
        chain_verified=chain_ok,
        total_count=total,
        events=[_to_event_item(r, loc_by_id=loc_by_id) for r in rows],
    )


def _safe_csv_cell(val: str) -> str:
    if val and val[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + val
    return val


def export_audit_events_csv(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    event_domain: str | None = None,
    severity: str | None = None,
    location_id: str | None = None,
) -> tuple[str, int]:
    """Export redacted, branch-scoped audit events as formula-safe UTF-8 CSV and audit the export."""
    source_namespace, scope = _resolve_ns_and_scope(
        session, settings=settings, current_user=current_user
    )
    policy = ensure_audit_governance_baseline(
        session, source_namespace=source_namespace, actor=current_user
    )
    loc_by_id, loc_by_pub = _location_maps(session, source_namespace=source_namespace)
    filters = _build_scoped_event_filters(
        source_namespace=source_namespace,
        scope=scope,
        loc_by_pub=loc_by_pub,
        event_domain=event_domain,
        severity=severity,
        location_id=location_id,
    )
    row_limit = int(policy.export_max_rows_scoped)
    rows = list(
        session.scalars(
            select(CentralAuditEvent)
            .where(*filters)
            .order_by(CentralAuditEvent.sequence_no.desc(), CentralAuditEvent.id.desc())
            .limit(row_limit)
        )
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "sequence_no",
            "audit_id",
            "created_at_utc",
            "event_domain",
            "event_action",
            "severity",
            "outcome",
            "actor_username_redacted",
            "actor_role",
            "target_type",
            "target_id",
            "location_name",
            "ip_masked",
            "summary_vi",
            "entry_hash",
        ]
    )
    for r in rows:
        loc_obj = loc_by_id.get(int(r.location_id)) if r.location_id is not None else None
        writer.writerow(
            [
                str(r.sequence_no),
                _safe_csv_cell(r.public_id),
                r.created_at.astimezone(timezone.utc).isoformat(),
                _safe_csv_cell(r.event_domain),
                _safe_csv_cell(r.event_action),
                _safe_csv_cell(r.severity),
                _safe_csv_cell(r.outcome),
                _safe_csv_cell(r.actor_username_redacted),
                _safe_csv_cell(r.actor_role),
                _safe_csv_cell(r.target_type),
                _safe_csv_cell(r.target_id or ""),
                _safe_csv_cell(loc_obj.location_name if loc_obj else "Toàn hệ thống"),
                _safe_csv_cell(r.ip_masked or ""),
                _safe_csv_cell(r.summary_vi),
                _safe_csv_cell(r.entry_hash),
            ]
        )

    record_central_audit_event(
        session,
        source_namespace=source_namespace,
        event_domain="DATA_PRIVACY",
        event_action="AUDIT_CSV_EXPORTED",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="AUDIT_EXPORT",
        target_id=source_namespace,
        outcome="SUCCEEDED",
        summary_vi=f"Đã xuất tệp CSV nhật ký kiểm toán ({len(rows)} dòng, đã che thông tin nhạy cảm).",
        details={"exported_rows": len(rows), "scope_enforced": scope.enforced},
    )
    session.commit()
    return "\ufeff" + buf.getvalue(), len(rows)


def run_verify_audit_chain(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> ChainVerificationResponse:
    """Verify hash-chain integrity across all central_audit_events (admin only)."""
    source_namespace, scope = _resolve_ns_and_scope(
        session, settings=settings, current_user=current_user
    )
    _require_all_locations_admin(current_user, scope)
    ensure_audit_governance_baseline(session, source_namespace=source_namespace, actor=current_user)
    ok, count, broken_id = verify_central_audit_chain(session, source_namespace=source_namespace)
    now = _utc_now()
    msg = (
        f"Toàn bộ {count} bản ghi nhật ký kiểm toán giữ nguyên vẹn chuỗi băm SHA-256."
        if ok
        else f"Phát hiện bất nhất chuỗi băm tại bản ghi {broken_id}."
    )
    record_central_audit_event(
        session,
        source_namespace=source_namespace,
        event_domain="ACCESS_CONTROL",
        event_action="AUDIT_CHAIN_VERIFIED",
        severity="INFO" if ok else "CRITICAL",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="AUDIT_LEDGER",
        target_id=source_namespace,
        outcome="SUCCEEDED" if ok else "FAILED",
        summary_vi=msg,
        details={"checked_events_count": count, "first_broken_audit_id": broken_id},
        now=now,
    )
    session.commit()
    return ChainVerificationResponse(
        source_namespace=source_namespace,
        chain_verified=ok,
        checked_events_count=count,
        first_broken_audit_id=broken_id,
        verified_at=now,
        message_vi=msg,
    )


def update_privacy_policy(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: UpdatePrivacyPolicyRequest,
) -> PrivacyAccessReviewPolicyPublic:
    """Update retention/masking/export policy (admin only)."""
    source_namespace, scope = _resolve_ns_and_scope(
        session, settings=settings, current_user=current_user
    )
    _require_all_locations_admin(current_user, scope)
    policy = ensure_audit_governance_baseline(
        session, source_namespace=source_namespace, actor=current_user
    )
    now = _utc_now()
    if payload.audit_retention_days is not None:
        policy.audit_retention_days = payload.audit_retention_days
    if payload.mask_ip_addresses is not None:
        policy.mask_ip_addresses = payload.mask_ip_addresses
    if payload.mask_pii_in_exports is not None:
        policy.mask_pii_in_exports = payload.mask_pii_in_exports
    if payload.export_max_rows_scoped is not None:
        policy.export_max_rows_scoped = payload.export_max_rows_scoped
    if payload.export_require_scope_check is not None:
        policy.export_require_scope_check = payload.export_require_scope_check
    if payload.backup_retention_count is not None:
        policy.backup_retention_count = payload.backup_retention_count
    policy.updated_by_user_id = current_user.id
    policy.updated_at = now

    record_central_audit_event(
        session,
        source_namespace=source_namespace,
        event_domain="DATA_PRIVACY",
        event_action="PRIVACY_POLICY_UPDATED",
        severity="WARNING",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="PRIVACY_POLICY",
        target_id=policy.public_id,
        outcome="SUCCEEDED",
        summary_vi=f"Cập nhật chính sách lưu giữ & che giấu (lưu {policy.audit_retention_days} ngày, tối đa {policy.export_max_rows_scoped} dòng xuất).",
        details={
            "audit_retention_days": policy.audit_retention_days,
            "mask_ip_addresses": policy.mask_ip_addresses,
            "mask_pii_in_exports": policy.mask_pii_in_exports,
            "export_max_rows_scoped": policy.export_max_rows_scoped,
        },
        now=now,
    )
    session.commit()
    session.refresh(policy)
    return _to_policy_public(policy)


def run_access_review_scan(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    review_type: AccessReviewType,
) -> AccessReviewAttestationItem:
    """Scan AuthUser, AuthSession, UserLocationMembership, and PII vault to open a formal access review."""
    source_namespace, scope = _resolve_ns_and_scope(
        session, settings=settings, current_user=current_user
    )
    _require_all_locations_admin(current_user, scope)
    policy = ensure_audit_governance_baseline(
        session, source_namespace=source_namespace, actor=current_user
    )
    now = _utc_now()

    users = list(session.scalars(select(AuthUser)))
    active_users = [u for u in users if u.is_active]
    admin_users = [u for u in active_users if u.role == "admin"]
    all_loc_non_admin = [
        u.username for u in active_users if u.role != "admin" and u.location_access_mode == "ALL_LOCATIONS"
    ]
    must_change_users = [u.username for u in active_users if u.must_change_password]
    active_sessions = int(
        session.scalar(
            select(func.count(AuthSession.id)).where(
                AuthSession.revoked_at.is_(None), AuthSession.expires_at > now
            )
        )
        or 0
    )
    scoped_memberships = int(
        session.scalar(
            select(func.count(UserLocationMembership.id)).where(
                UserLocationMembership.source_namespace == source_namespace,
                UserLocationMembership.is_active.is_(True),
            )
        )
        or 0
    )
    pii_identities_count = int(
        session.scalar(select(func.count(CustomerPiiIdentity.id))) or 0
    )

    findings = {
        "total_users": len(users),
        "active_users": len(active_users),
        "active_admins": len(admin_users),
        "all_locations_non_admin_count": len(all_loc_non_admin),
        "must_change_password_pending_count": len(must_change_users),
        "active_sessions_count": active_sessions,
        "active_location_memberships_count": scoped_memberships,
        "isolated_customer_pii_records_count": pii_identities_count,
    }
    summary_vi = (
        f"Rà soát quyền truy cập ({review_type}): {len(active_users)} tài khoản hoạt động, "
        f"{len(admin_users)} quản trị viên, {len(all_loc_non_admin)} tài khoản ngoài quản trị có phạm vi toàn chuỗi, "
        f"{active_sessions} phiên đang mở."
    )
    rev = AccessReviewAttestation(
        public_id=_gen_id("arev"),
        source_namespace=source_namespace,
        review_type=review_type,
        subject_user_id=None,
        requested_role=None,
        requested_location_mode=None,
        status="PENDING_REVIEW",
        findings_summary_vi=summary_vi[:400],
        findings_json=json.dumps(findings, ensure_ascii=False, sort_keys=True),
        created_by_user_id=current_user.id,
        created_at=now,
    )
    policy.last_access_review_at = now
    session.add(rev)

    record_central_audit_event(
        session,
        source_namespace=source_namespace,
        event_domain="ACCESS_CONTROL",
        event_action="ACCESS_REVIEW_SCANNED",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="ACCESS_REVIEW",
        target_id=rev.public_id,
        outcome="SUCCEEDED",
        summary_vi=summary_vi[:400],
        details=findings,
        now=now,
    )
    session.commit()
    session.refresh(rev)
    usernames_by_id = {int(u.id): u.username for u in users}
    return _to_review_item(rev, usernames_by_id=usernames_by_id)


def decide_access_review(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    review_id: str,
    payload: DecideAccessReviewRequest,
) -> AccessReviewAttestationItem:
    """Approve, reject, or revoke a formal access review attestation (F2-10, admin only)."""
    source_namespace, scope = _resolve_ns_and_scope(
        session, settings=settings, current_user=current_user
    )
    _require_all_locations_admin(current_user, scope)
    row = session.scalar(
        select(AccessReviewAttestation)
        .where(
            AccessReviewAttestation.public_id == review_id,
            AccessReviewAttestation.source_namespace == source_namespace,
        )
        .with_for_update()
    )
    if row is None:
        raise AuditResourceNotFoundError("Không tìm thấy hồ sơ rà soát quyền được yêu cầu.")
    if row.status != "PENDING_REVIEW":
        raise AuditConflictError(
            "Hồ sơ rà soát quyền này đã được chốt quyết định trước đó.",
            error_code="ACCESS_REVIEW_ALREADY_DECIDED",
        )

    now = _utc_now()
    row.status = payload.decision
    row.reviewed_by_user_id = current_user.id
    row.review_note = payload.review_note
    row.reviewed_at = now

    record_central_audit_event(
        session,
        source_namespace=source_namespace,
        event_domain="APPROVAL",
        event_action="ACCESS_REVIEW_DECIDED",
        severity="INFO" if payload.decision == "APPROVED" else "WARNING",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="ACCESS_REVIEW",
        target_id=row.public_id,
        outcome="SUCCEEDED",
        summary_vi=f"Đã chốt hồ sơ rà soát quyền {row.public_id}: {payload.decision}.",
        details={"decision": payload.decision, "review_type": row.review_type},
        now=now,
    )
    session.commit()
    session.refresh(row)
    usernames_by_id = {int(u.id): u.username for u in session.scalars(select(AuthUser))}
    return _to_review_item(row, usernames_by_id=usernames_by_id)


def verify_threat_review(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    review_id: str,
    payload: VerifyThreatReviewRequest,
) -> SecurityThreatReviewItem:
    """Confirm or update mitigation status of a per-module threat review entry (admin only)."""
    source_namespace, scope = _resolve_ns_and_scope(
        session, settings=settings, current_user=current_user
    )
    _require_all_locations_admin(current_user, scope)
    policy = ensure_audit_governance_baseline(
        session, source_namespace=source_namespace, actor=current_user
    )
    row = session.scalar(
        select(SecurityThreatReview).where(
            SecurityThreatReview.public_id == review_id,
            SecurityThreatReview.source_namespace == source_namespace,
        )
    )
    if row is None:
        raise AuditResourceNotFoundError("Không tìm thấy đánh giá rủi ro phân hệ.")

    now = _utc_now()
    if payload.control_status is not None:
        row.control_status = payload.control_status
    if payload.mitigation_summary_vi is not None:
        row.mitigation_summary_vi = payload.mitigation_summary_vi.strip()
    row.last_verified_at = now
    row.verified_by_user_id = current_user.id
    row.updated_at = now
    policy.last_threat_review_at = now

    record_central_audit_event(
        session,
        source_namespace=source_namespace,
        event_domain="ACCESS_CONTROL",
        event_action="THREAT_REVIEW_VERIFIED",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="THREAT_REVIEW",
        target_id=row.module_code,
        outcome="SUCCEEDED",
        summary_vi=f"Xác nhận kiểm soát rủi ro phân hệ {row.module_label_vi}: {row.control_status}.",
        details={"module_code": row.module_code, "control_status": row.control_status},
        now=now,
    )
    session.commit()
    session.refresh(row)
    usernames_by_id = {int(u.id): u.username for u in session.scalars(select(AuthUser))}
    return _to_threat_item(row, usernames_by_id=usernames_by_id)


def create_backup_manifest_entry(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateBackupRequest,
) -> BackupRecoveryManifestItem:
    """Create consistent DB + Gold + Model backup bundle with encrypted auth partition (admin only)."""
    source_namespace, scope = _resolve_ns_and_scope(
        session, settings=settings, current_user=current_user
    )
    _require_all_locations_admin(current_user, scope)
    policy = ensure_audit_governance_baseline(
        session, source_namespace=source_namespace, actor=current_user
    )
    if policy.auth_backup_encryption_required and payload.bundle_scope == "FULL_SYSTEM_CONSISTENT" and not payload.include_auth_partition:
        raise AuditValidationError(
            "Gói sao lưu toàn hệ thống yêu cầu bật tách phân vùng xác thực có mã hóa."
        )
    row = create_consistent_backup_bundle(
        session,
        settings=settings,
        current_user=current_user,
        source_namespace=source_namespace,
        bundle_scope=payload.bundle_scope,
        include_auth_partition=payload.include_auth_partition,
    )
    usernames_by_id = {int(u.id): u.username for u in session.scalars(select(AuthUser))}
    return _to_backup_item(row, usernames_by_id=usernames_by_id)


def verify_backup_isolated_restore(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    backup_id: str,
) -> BackupRecoveryManifestItem:
    """Run real non-destructive restore test into isolated temporary DB schema & directory (admin only)."""
    source_namespace, scope = _resolve_ns_and_scope(
        session, settings=settings, current_user=current_user
    )
    _require_all_locations_admin(current_user, scope)
    row = run_isolated_restore_verification(
        session,
        settings=settings,
        current_user=current_user,
        source_namespace=source_namespace,
        backup_public_id=backup_id,
    )
    usernames_by_id = {int(u.id): u.username for u in session.scalars(select(AuthUser))}
    return _to_backup_item(row, usernames_by_id=usernames_by_id)
