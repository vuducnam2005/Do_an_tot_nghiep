"""FastAPI router for /api/v1/audit/* — centralized audit, privacy, access review, threat matrix, and backup/restore."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path as FastApiPath, Query, Response, status

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.db.session import session_scope
from app.modules.audit.schemas import (
    AccessReviewAttestationItem,
    AuditOverviewSummaryResponse,
    AuditWorkspaceResponse,
    BackupRecoveryManifestItem,
    CentralAuditEventsResponse,
    ChainVerificationResponse,
    CreateBackupRequest,
    DecideAccessReviewRequest,
    PrivacyAccessReviewPolicyPublic,
    RunAccessReviewRequest,
    SecurityThreatReviewItem,
    UpdatePrivacyPolicyRequest,
    VerifyThreatReviewRequest,
)
from app.modules.audit.service import (
    create_backup_manifest_entry,
    decide_access_review,
    export_audit_events_csv,
    get_audit_overview_summary,
    get_audit_workspace,
    list_audit_events,
    run_access_review_scan,
    run_verify_audit_chain,
    update_privacy_policy,
    verify_backup_isolated_restore,
    verify_threat_review,
)
from app.modules.auth.dependencies import extract_optional_bearer_token, require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.auth.service import hash_session_token
from app.modules.identity.abac import enforce_abac_access

audit_router = APIRouter(
    prefix="/api/v1/audit",
    tags=["Security & Audit"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)

_ID_PATTERN = r"^[a-z]{4}_[0-9a-f]{12,32}$"
_NO_STORE = {"Cache-Control": "private, no-store"}


@audit_router.get(
    "/overview-summary",
    response_model=AuditOverviewSummaryResponse,
    summary="Tóm tắt nhật ký kiểm toán và tình trạng sao lưu theo quyền cho Tổng quan",
)
def get_overview_summary_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("audit:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuditOverviewSummaryResponse:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return get_audit_overview_summary(
            session, settings=settings, current_user=current_user
        )


@audit_router.get(
    "/workspace",
    response_model=AuditWorkspaceResponse,
    summary="Không gian tập trung nhật ký kiểm toán, chính sách riêng tư, rà soát quyền và sao lưu",
)
def get_workspace_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("audit:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    limit: Annotated[int, Query(ge=1, le=250)] = 80,
) -> AuditWorkspaceResponse:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return get_audit_workspace(
            session, settings=settings, current_user=current_user, limit=limit
        )


@audit_router.get(
    "/events",
    response_model=CentralAuditEventsResponse,
    summary="Danh sách sự kiện kiểm toán bất biến đã che thông tin nhạy cảm theo phạm vi",
)
def list_events_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("audit:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    event_domain: Annotated[str | None, Query(max_length=32)] = None,
    severity: Annotated[str | None, Query(max_length=16)] = None,
    outcome: Annotated[str | None, Query(max_length=16)] = None,
    location_id: Annotated[str | None, Query(max_length=32)] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> CentralAuditEventsResponse:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return list_audit_events(
            session,
            settings=settings,
            current_user=current_user,
            event_domain=event_domain,
            severity=severity,
            outcome=outcome,
            location_id=location_id,
            q=q,
            limit=limit,
        )


@audit_router.get(
    "/events/export",
    summary="Xuất tệp CSV nhật ký kiểm toán đã che thông tin nhạy cảm theo phạm vi",
)
def export_events_csv_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(require_permission("audit:view"))],
    token: Annotated[str | None, Depends(extract_optional_bearer_token)],
    settings: Annotated[Settings, Depends(get_settings)],
    event_domain: Annotated[str | None, Query(max_length=32)] = None,
    severity: Annotated[str | None, Query(max_length=16)] = None,
    location_id: Annotated[str | None, Query(max_length=32)] = None,
) -> Response:
    with session_scope(settings) as session:
        enforce_abac_access(
            session,
            settings=settings,
            current_user=current_user,
            resource_domain="REPORTS_EXPORT",
            action_scope="EXPORT",
            token_hash=hash_session_token(token) if token else None,
        )
        csv_text, _ = export_audit_events_csv(
            session,
            settings=settings,
            current_user=current_user,
            event_domain=event_domain,
            severity=severity,
            location_id=location_id,
        )
    return Response(
        content=csv_text.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            **_NO_STORE,
            "Content-Disposition": 'attachment; filename="nhat-ky-kiem-toan.csv"',
        },
    )


@audit_router.post(
    "/verify-chain",
    response_model=ChainVerificationResponse,
    summary="Kiểm tra toàn vẹn chuỗi băm SHA-256 của nhật ký kiểm toán (chỉ Quản trị viên)",
)
def verify_chain_endpoint(
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("audit:manage"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ChainVerificationResponse:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return run_verify_audit_chain(
            session, settings=settings, current_user=current_user
        )


@audit_router.patch(
    "/privacy-policy",
    response_model=PrivacyAccessReviewPolicyPublic,
    summary="Cập nhật chính sách che giấu, giới hạn xuất dữ liệu và thời hạn lưu giữ (chỉ Quản trị viên)",
)
def update_privacy_policy_endpoint(
    payload: UpdatePrivacyPolicyRequest,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("audit:manage"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PrivacyAccessReviewPolicyPublic:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return update_privacy_policy(
            session, settings=settings, current_user=current_user, payload=payload
        )


@audit_router.post(
    "/access-reviews/run",
    response_model=AccessReviewAttestationItem,
    status_code=status.HTTP_201_CREATED,
    summary="Quét vệ sinh tài khoản, phiên đăng nhập và tạo hồ sơ rà soát quyền (chỉ Quản trị viên)",
)
def run_access_review_endpoint(
    payload: RunAccessReviewRequest,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("audit:manage"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AccessReviewAttestationItem:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return run_access_review_scan(
            session,
            settings=settings,
            current_user=current_user,
            review_type=payload.review_type,
        )


@audit_router.post(
    "/access-reviews/{review_id}/decide",
    response_model=AccessReviewAttestationItem,
    summary="Phê duyệt hoặc thu hồi hồ sơ rà soát quyền truy cập (chỉ Quản trị viên)",
)
def decide_access_review_endpoint(
    review_id: Annotated[str, FastApiPath(pattern=_ID_PATTERN)],
    payload: DecideAccessReviewRequest,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("audit:manage"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AccessReviewAttestationItem:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return decide_access_review(
            session,
            settings=settings,
            current_user=current_user,
            review_id=review_id,
            payload=payload,
        )


@audit_router.post(
    "/threat-reviews/{review_id}/verify",
    response_model=SecurityThreatReviewItem,
    summary="Xác nhận trạng thái kiểm soát rủi ro theo phân hệ (chỉ Quản trị viên)",
)
def verify_threat_review_endpoint(
    review_id: Annotated[str, FastApiPath(pattern=_ID_PATTERN)],
    payload: VerifyThreatReviewRequest,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("audit:manage"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SecurityThreatReviewItem:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return verify_threat_review(
            session,
            settings=settings,
            current_user=current_user,
            review_id=review_id,
            payload=payload,
        )


@audit_router.post(
    "/backups",
    response_model=BackupRecoveryManifestItem,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo gói sao lưu đồng bộ CSDL, Gold và mô hình kèm mã hóa phân vùng xác thực (chỉ Quản trị viên)",
)
def create_backup_endpoint(
    payload: CreateBackupRequest,
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("backup:manage"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> BackupRecoveryManifestItem:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return create_backup_manifest_entry(
            session, settings=settings, current_user=current_user, payload=payload
        )


@audit_router.post(
    "/backups/{backup_id}/verify-restore",
    response_model=BackupRecoveryManifestItem,
    summary="Chạy kiểm thử khôi phục trên lược đồ tạm cô lập và đối chiếu mã kiểm tra (chỉ Quản trị viên)",
)
def verify_backup_restore_endpoint(
    backup_id: Annotated[str, FastApiPath(pattern=_ID_PATTERN)],
    response: Response,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("backup:manage"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> BackupRecoveryManifestItem:
    response.headers.update(_NO_STORE)
    with session_scope(settings) as session:
        return verify_backup_isolated_restore(
            session,
            settings=settings,
            current_user=current_user,
            backup_id=backup_id,
        )
