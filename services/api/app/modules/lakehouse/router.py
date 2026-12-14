from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path as FastApiPath, Query, Request
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse, LocationAccessDeniedError
from app.db.session import get_db_session
from app.modules.auth.dependencies import require_business_user, require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.lakehouse.dictionary import CatalogLayer
from app.modules.lakehouse.schemas import (
    ActivateSnapshotRequest,
    ActivateSnapshotResponse,
    ApplyRetentionRequest,
    ApplyRetentionResponse,
    CompactionRunItem,
    CreateSourceSemanticsRequest,
    DecideSchemaEvolutionRequest,
    GovernanceEventItem,
    LakehouseCatalogResponse,
    LakehouseLifecycleWorkspaceResponse,
    LakehouseLineageResponse,
    LakehouseOverviewSummaryResponse,
    MigrationRunItem,
    ProposeSchemaEvolutionRequest,
    RetentionPlanResponse,
    RetentionPolicyPublic,
    RollbackMigrationRequest,
    SchemaEvolutionItem,
    SnapshotAsOfResponse,
    SnapshotsListResponse,
    SourceSemanticsItem,
    StorageTargetItem,
    TriggerCompactionRequest,
    TriggerMigrationRequest,
    UpdateRetentionPolicyRequest,
    UpdateStorageTargetRequest,
)
from app.modules.lakehouse.lifecycle_service import (
    decide_schema_evolution,
    get_lakehouse_lifecycle_workspace,
    get_lakehouse_overview_summary,
    propose_schema_evolution,
    publish_source_semantics,
    rollback_lakehouse_migration,
    run_lakehouse_migration,
    run_partitioned_compaction,
    update_storage_target,
)
from app.modules.lakehouse.service import (
    activate_snapshot,
    apply_retention_plan,
    get_lakehouse_catalog,
    get_lakehouse_lineage,
    get_retention_plan,
    list_governance_events,
    list_snapshots,
    query_snapshot_as_of,
    update_retention_policy,
)
from app.modules.sales.parser import MAX_JSON_COMMAND_BODY_BYTES
from app.modules.sales.router import read_bounded_json_model

_require_lakehouse_view = require_permission("lakehouse:view")
_require_lakehouse_manage_permission = require_permission("lakehouse:manage")
_require_analytics_view = require_permission("analytics:view")


def _require_lakehouse_manage(
    current_user: Annotated[AuthUserPublic, Depends(require_business_user)],
) -> AuthUserPublic:
    """Preserve the scope denial contract when manager system rights are narrowed."""
    if current_user.role == "manager" and current_user.location_access_mode == "SCOPED":
        raise LocationAccessDeniedError()
    return _require_lakehouse_manage_permission(current_user)


_SNAPSHOT_PATH_PATTERN = r"^(snap_[a-zA-Z0-9_-]{4,60}|gold_[0-9]{8}T[0-9]{6,15}Z_[0-9a-f]{6,16})$"
_EVOLUTION_ID_PATTERN = r"^lsev_[0-9a-f]{16,24}$"
_MIGRATION_ID_PATTERN = r"^lmig_[0-9a-f]{16,24}$"

lakehouse_catalog_router = APIRouter(
    prefix="/api/v1/lakehouse",
    tags=["Lakehouse Catalog & Snapshots"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


def _optional_db_session(
    settings: Annotated[Settings, Depends(get_settings)],
):
    """Yield a DB session when DATABASE_URL is configured; yield None in pure file-only unit tests."""
    if not settings.database_url.strip():
        yield None
        return
    yield from get_db_session(settings)


@lakehouse_catalog_router.get(
    "/catalog",
    response_model=LakehouseCatalogResponse,
    summary="Tra cứu danh mục tập dữ liệu, từ điển trường và đối chiếu cấu trúc bảng",
)
def get_catalog_endpoint(
    _: Annotated[AuthUserPublic, Depends(_require_lakehouse_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session | None, Depends(_optional_db_session)],
    q: Annotated[str | None, Query(max_length=120)] = None,
    layer: Annotated[CatalogLayer | None, Query()] = None,
) -> LakehouseCatalogResponse:
    return get_lakehouse_catalog(session, settings=settings, query=q, layer=layer)


@lakehouse_catalog_router.get(
    "/lineage",
    response_model=LakehouseLineageResponse,
    summary="Truy vết dòng chảy dữ liệu hai chiều từ nguồn tiếp nhận tới báo cáo và dự báo",
)
def get_lineage_endpoint(
    _: Annotated[AuthUserPublic, Depends(_require_lakehouse_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    snapshot_ref: Annotated[str | None, Query(max_length=80)] = None,
) -> LakehouseLineageResponse:
    return get_lakehouse_lineage(settings=settings, snapshot_ref=snapshot_ref)


@lakehouse_catalog_router.get(
    "/snapshots",
    response_model=SnapshotsListResponse,
    summary="Danh sách các phiên chụp dữ liệu theo không gian nguồn kèm trạng thái toàn vẹn và bảo vệ",
)
def get_snapshots_endpoint(
    _: Annotated[AuthUserPublic, Depends(_require_lakehouse_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session | None, Depends(_optional_db_session)],
) -> SnapshotsListResponse:
    return list_snapshots(session, settings=settings)


@lakehouse_catalog_router.get(
    "/snapshots/{snapshot_ref}/as-of",
    response_model=SnapshotAsOfResponse,
    summary="Tra cứu nhất quán số liệu tại thời điểm một phiên chụp lịch sử và đối chiếu chênh lệch",
)
def get_snapshot_as_of_endpoint(
    snapshot_ref: Annotated[str, FastApiPath(pattern=_SNAPSHOT_PATH_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_lakehouse_view)],
    _: Annotated[AuthUserPublic, Depends(_require_analytics_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session | None, Depends(_optional_db_session)],
    start_date: Annotated[date | None, Query()] = None,
    end_date: Annotated[date | None, Query()] = None,
    category: Annotated[str | None, Query(max_length=120)] = None,
    top_limit: Annotated[int, Query(ge=1, le=20)] = 5,
    compare_with: Annotated[str | None, Query(max_length=80)] = None,
) -> SnapshotAsOfResponse:
    return query_snapshot_as_of(
        session,
        settings=settings,
        current_user=current_user,
        snapshot_ref=snapshot_ref,
        start_date=start_date,
        end_date=end_date,
        category=category,
        top_limit=top_limit,
        compare_with=compare_with,
    )


@lakehouse_catalog_router.post(
    "/snapshots/{snapshot_ref}/activate",
    response_model=ActivateSnapshotResponse,
    summary="Kích hoạt hoặc khôi phục phiên chụp có kiểm tra toàn vẹn nguyên tử và lưu kiểm toán",
)
async def post_activate_snapshot_endpoint(
    request: Request,
    snapshot_ref: Annotated[str, FastApiPath(pattern=_SNAPSHOT_PATH_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_lakehouse_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> ActivateSnapshotResponse:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=ActivateSnapshotRequest,
    )
    return activate_snapshot(
        session,
        settings=settings,
        current_user=current_user,
        snapshot_ref=snapshot_ref,
        payload=payload,
    )


@lakehouse_catalog_router.get(
    "/retention-plan",
    response_model=RetentionPlanResponse,
    summary="Kế hoạch bảo lưu không xóa dữ liệu gốc hoặc phiên chụp đang được tham chiếu",
)
def get_retention_plan_endpoint(
    _: Annotated[AuthUserPublic, Depends(_require_lakehouse_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> RetentionPlanResponse:
    return get_retention_plan(session, settings=settings)


@lakehouse_catalog_router.put(
    "/retention-policy",
    response_model=RetentionPolicyPublic,
    summary="Cập nhật ngưỡng bảo lưu phiên chụp theo số phiên bản và số ngày",
)
async def put_retention_policy_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_lakehouse_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> RetentionPolicyPublic:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=UpdateRetentionPolicyRequest,
    )
    return update_retention_policy(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )


@lakehouse_catalog_router.post(
    "/retention-plan/apply",
    response_model=ApplyRetentionResponse,
    summary="Chạy kiểm thử (dry-run) hoặc thu hồi các phiên chụp cũ không còn tham chiếu",
)
async def post_apply_retention_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_lakehouse_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> ApplyRetentionResponse:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=ApplyRetentionRequest,
    )
    return apply_retention_plan(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )


@lakehouse_catalog_router.get(
    "/governance-events",
    response_model=list[GovernanceEventItem],
    summary="Nhật ký kiểm toán kích hoạt, khôi phục phiên chụp và chính sách bảo lưu",
)
def get_governance_events_endpoint(
    _: Annotated[AuthUserPublic, Depends(_require_lakehouse_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> list[GovernanceEventItem]:
    return list_governance_events(session, settings=settings, limit=limit)


@lakehouse_catalog_router.get(
    "/overview-summary",
    response_model=LakehouseOverviewSummaryResponse,
    summary="Tóm tắt trạng thái vòng đời kho dữ liệu, ngữ nghĩa và khôi phục cho Tổng quan",
)
def get_lakehouse_overview_summary_endpoint(
    _: Annotated[AuthUserPublic, Depends(_require_lakehouse_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> LakehouseOverviewSummaryResponse:
    return get_lakehouse_overview_summary(session, settings=settings)


@lakehouse_catalog_router.get(
    "/lifecycle/workspace",
    response_model=LakehouseLifecycleWorkspaceResponse,
    summary="Không gian quản trị vòng đời Lakehouse (tương thích gói ghim, phân vùng, compaction, tiến hóa cấu trúc, ngữ nghĩa, di chuyển)",
)
def get_lakehouse_lifecycle_workspace_endpoint(
    _: Annotated[AuthUserPublic, Depends(_require_lakehouse_view)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> LakehouseLifecycleWorkspaceResponse:
    return get_lakehouse_lifecycle_workspace(session, settings=settings)


@lakehouse_catalog_router.put(
    "/lifecycle/storage-targets",
    response_model=StorageTargetItem,
    summary="Cấu hình hoặc kiểm tra tiền điều kiện đích lưu trữ cục bộ / tách biệt (chặn 503 nếu hạ tầng chưa cấp phát)",
)
async def put_storage_target_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_lakehouse_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> StorageTargetItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=UpdateStorageTargetRequest,
    )
    return update_storage_target(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )


@lakehouse_catalog_router.post(
    "/lifecycle/source-semantics",
    response_model=SourceSemanticsItem,
    summary="Ban hành phiên bản mới của hợp đồng ngữ nghĩa đa nguồn gắn với bộ chỉ số dùng chung",
)
async def post_source_semantics_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_lakehouse_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> SourceSemanticsItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=CreateSourceSemanticsRequest,
    )
    return publish_source_semantics(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )


@lakehouse_catalog_router.post(
    "/lifecycle/schema-evolutions",
    response_model=SchemaEvolutionItem,
    summary="Đề xuất và phân loại mức độ tương thích tiến hóa cấu trúc tập dữ liệu",
)
async def post_propose_schema_evolution_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_lakehouse_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> SchemaEvolutionItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=ProposeSchemaEvolutionRequest,
    )
    return propose_schema_evolution(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )


@lakehouse_catalog_router.post(
    "/lifecycle/schema-evolutions/{evolution_id}/decide",
    response_model=SchemaEvolutionItem,
    summary="Phê duyệt hoặc từ chối tiến hóa cấu trúc (chặn thay đổi phá vỡ thiếu kế hoạch chuyển đổi)",
)
async def post_decide_schema_evolution_endpoint(
    request: Request,
    evolution_id: Annotated[str, FastApiPath(pattern=_EVOLUTION_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_lakehouse_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> SchemaEvolutionItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=DecideSchemaEvolutionRequest,
    )
    return decide_schema_evolution(
        session,
        settings=settings,
        current_user=current_user,
        evolution_id=evolution_id,
        payload=payload,
    )


@lakehouse_catalog_router.post(
    "/lifecycle/compaction-runs",
    response_model=CompactionRunItem,
    summary="Kiểm tra thử hoặc nén gộp phân vùng không phá hủy giữ nguyên tệp gốc và phiên đang chạy",
)
async def post_compaction_run_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_lakehouse_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> CompactionRunItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=TriggerCompactionRequest,
    )
    return run_partitioned_compaction(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )


@lakehouse_catalog_router.post(
    "/lifecycle/migrations",
    response_model=MigrationRunItem,
    summary="Chạy đối chiếu song song, tái dựng lát lịch sử cô lập hoặc kiểm tra tiền điều kiện hạ tầng tách biệt",
)
async def post_migration_run_endpoint(
    request: Request,
    current_user: Annotated[AuthUserPublic, Depends(_require_lakehouse_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> MigrationRunItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=TriggerMigrationRequest,
    )
    return run_lakehouse_migration(
        session,
        settings=settings,
        current_user=current_user,
        payload=payload,
    )


@lakehouse_catalog_router.post(
    "/lifecycle/migrations/{migration_id}/rollback",
    response_model=MigrationRunItem,
    summary="Hoàn nguyên phiên chuyển đổi/backfill về chế độ phân tích cục bộ và xác minh lại toàn vẹn",
)
async def post_rollback_migration_endpoint(
    request: Request,
    migration_id: Annotated[str, FastApiPath(pattern=_MIGRATION_ID_PATTERN)],
    current_user: Annotated[AuthUserPublic, Depends(_require_lakehouse_manage)],
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db_session)],
) -> MigrationRunItem:
    payload = await read_bounded_json_model(
        request,
        max_bytes=MAX_JSON_COMMAND_BODY_BYTES,
        model_cls=RollbackMigrationRequest,
    )
    return rollback_lakehouse_migration(
        session,
        settings=settings,
        current_user=current_user,
        migration_id=migration_id,
        payload=payload,
    )
