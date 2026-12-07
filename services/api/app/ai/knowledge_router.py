from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.ai.knowledge_schemas import (
    CreateKnowledgeDocumentRequest,
    CreateKnowledgeVersionRequest,
    DeleteKnowledgeDocumentResponse,
    KnowledgeDocumentDetailResponse,
    KnowledgeDocumentSummaryItem,
    KnowledgeEvalRunDetailResponse,
    KnowledgeOverviewReferenceResponse,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
    KnowledgeWorkspaceResponse,
    PurgeExpiredKnowledgeResponse,
    TriggerKnowledgeEvalRequest,
    UpdateKnowledgeDocumentGovernanceRequest,
)
from app.ai.knowledge_service import (
    create_knowledge_document,
    delete_knowledge_document,
    get_knowledge_document_detail,
    get_knowledge_eval_run_detail,
    get_knowledge_workspace,
    get_overview_knowledge_references,
    publish_knowledge_document_version,
    purge_expired_knowledge_documents,
    run_knowledge_evaluation,
    search_knowledge_documents,
    update_knowledge_document_governance,
)
from app.core.config import Settings, get_settings
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic

knowledge_router = APIRouter(
    prefix="/api/v1/knowledge",
    tags=["Knowledge & Governed RAG"],
    dependencies=[Depends(require_permission("knowledge:view"))],
)


@knowledge_router.get(
    "/workspace",
    response_model=KnowledgeWorkspaceResponse,
    summary="Không gian thư viện tài liệu được phân quyền & lịch sử đánh giá tìm kiếm (0 LLM call)",
)
def read_knowledge_workspace(
    current_user: Annotated[AuthUserPublic, Depends(require_permission("knowledge:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> KnowledgeWorkspaceResponse:
    return get_knowledge_workspace(settings, current_user)


@knowledge_router.get(
    "/overview-references",
    response_model=KnowledgeOverviewReferenceResponse,
    summary="Nguồn tài liệu đối chiếu cho thẻ D19 trên Tổng quan (0 LLM call)",
)
def read_overview_knowledge_references(
    current_user: Annotated[AuthUserPublic, Depends(require_permission("knowledge:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    location_id: Annotated[str | None, Query(max_length=40)] = None,
    compare_mode: Annotated[str, Query(max_length=40)] = "none",
    limit: Annotated[int, Query(ge=1, le=6)] = 3,
) -> KnowledgeOverviewReferenceResponse:
    return get_overview_knowledge_references(
        settings,
        current_user,
        location_id=location_id,
        compare_mode=compare_mode,
        limit=limit,
    )


@knowledge_router.post(
    "/search",
    response_model=KnowledgeSearchResponse,
    summary="Tìm kiếm kết hợp ngữ nghĩa & từ khóa có lọc ACL trước khi xếp hạng",
)
def post_search_knowledge_documents(
    payload: KnowledgeSearchRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("knowledge:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> KnowledgeSearchResponse:
    return search_knowledge_documents(settings, current_user, payload)


@knowledge_router.post(
    "/documents",
    response_model=KnowledgeDocumentDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Nạp tài liệu mới có quét khóa bí mật, chia trang/mục và kiểm soát nguồn gốc",
)
def post_create_knowledge_document(
    payload: CreateKnowledgeDocumentRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("knowledge:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> KnowledgeDocumentDetailResponse:
    return create_knowledge_document(settings, current_user, payload)


@knowledge_router.get(
    "/documents/{document_id}",
    response_model=KnowledgeDocumentDetailResponse,
    summary="Xem chi tiết tài liệu, lịch sử phiên bản và từng đoạn văn bản theo trang/mục",
)
def read_knowledge_document_detail(
    document_id: str,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("knowledge:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
    version: Annotated[str | None, Query(max_length=24)] = None,
) -> KnowledgeDocumentDetailResponse:
    return get_knowledge_document_detail(
        settings,
        current_user,
        document_id,
        version_label=version,
    )


@knowledge_router.post(
    "/documents/{document_id}/versions",
    response_model=KnowledgeDocumentDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Phát hành phiên bản bất biến mới (v2, v3, ...) và tự động làm mới bộ nhớ đệm",
)
def post_publish_knowledge_document_version(
    document_id: str,
    payload: CreateKnowledgeVersionRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("knowledge:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> KnowledgeDocumentDetailResponse:
    return publish_knowledge_document_version(
        settings,
        current_user,
        document_id,
        payload,
    )


@knowledge_router.put(
    "/documents/{document_id}/governance",
    response_model=KnowledgeDocumentSummaryItem,
    summary="Cập nhật danh sách phân quyền (ACL), phạm vi chi nhánh và thời hạn lưu trữ",
)
def put_knowledge_document_governance(
    document_id: str,
    payload: UpdateKnowledgeDocumentGovernanceRequest,
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("knowledge:manage"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> KnowledgeDocumentSummaryItem:
    return update_knowledge_document_governance(
        settings,
        current_user,
        document_id,
        payload,
    )


@knowledge_router.delete(
    "/documents/{document_id}",
    response_model=DeleteKnowledgeDocumentResponse,
    summary="Xóa tài liệu người dùng/nghiệp vụ, dọn sạch đoạn trích và làm mới bộ nhớ đệm",
)
def remove_knowledge_document(
    document_id: str,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("knowledge:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DeleteKnowledgeDocumentResponse:
    return delete_knowledge_document(settings, current_user, document_id)


@knowledge_router.post(
    "/retention/purge-expired",
    response_model=PurgeExpiredKnowledgeResponse,
    summary="Thực thi dọn dẹp các tài liệu đã quá thời hạn lưu trữ",
)
def post_purge_expired_knowledge(
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("knowledge:manage"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PurgeExpiredKnowledgeResponse:
    return purge_expired_knowledge_documents(settings, current_user)


@knowledge_router.post(
    "/eval-runs",
    response_model=KnowledgeEvalRunDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Thực thi bộ đánh giá chất lượng truy xuất, trích dẫn phiên bản/trang, ACL & chống tiêm lệnh",
)
def post_trigger_knowledge_eval(
    payload: TriggerKnowledgeEvalRequest,
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("knowledge:manage"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> KnowledgeEvalRunDetailResponse:
    return run_knowledge_evaluation(
        settings,
        current_user,
        strategy=payload.strategy,
    )


@knowledge_router.get(
    "/eval-runs/{eval_run_id}",
    response_model=KnowledgeEvalRunDetailResponse,
    summary="Xem chi tiết kết quả một đợt đánh giá truy xuất và trích dẫn tài liệu",
)
def read_knowledge_eval_run(
    eval_run_id: str,
    current_user: Annotated[
        AuthUserPublic, Depends(require_permission("knowledge:manage"))
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> KnowledgeEvalRunDetailResponse:
    return get_knowledge_eval_run_detail(settings, current_user, eval_run_id)
