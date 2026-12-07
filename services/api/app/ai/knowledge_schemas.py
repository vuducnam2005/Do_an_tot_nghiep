from __future__ import annotations

from datetime import datetime
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.auth.schemas import UserRole

_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_DOC_CODE_RE = re.compile(r"^[A-Za-z0-9._-]{3,80}$")

KnowledgeDocType = Literal[
    "METRIC_DICTIONARY",
    "DATASET_CATALOG",
    "QUALITY_GOVERNANCE",
    "REPORT_SOP",
    "FORECAST_GUIDE",
    "BRANCH_SOP",
    "USER_UPLOADED_NOTE",
]

KnowledgeOriginChannel = Literal[
    "SYSTEM_SEEDED",
    "LIBRARY_UPLOAD",
    "CHAT_ATTACHMENT",
]

KnowledgeTrustTier = Literal[
    "GOVERNED_SYSTEM_SOURCE",
    "INTERNAL_OPERATIONAL_DOC",
    "UNVERIFIED_USER_UPLOAD",
]

KnowledgeAclMode = Literal[
    "ALL_USERS",
    "ROLES",
    "USERS",
]

KnowledgeRetrievalStrategy = Literal[
    "HYBRID",
    "LEXICAL_BM25",
    "SEMANTIC_TFIDF",
]

AllowedRequiredPermission = Literal[
    "knowledge:view",
    "analytics:view",
    "data_quality:view",
    "forecasting:view",
    "lakehouse:view",
    "assistant:use",
    "assistant:manage",
]


def _clean_text(raw: str, *, min_len: int, max_len: int, label_vi: str) -> str:
    cleaned = _CONTROL_RE.sub("", raw or "").strip()
    if len(cleaned) < min_len or len(cleaned) > max_len:
        raise ValueError(
            f"{label_vi} phải có độ dài từ {min_len} đến {max_len} ký tự."
        )
    return cleaned


class AssistantDocumentCitationItem(BaseModel):
    """Exact version/page/section/chunk citation referencing a permitted knowledge document."""

    model_config = ConfigDict(extra="forbid")

    doc_cite_id: str
    document_id: str
    doc_code: str
    title_vi: str
    doc_type: KnowledgeDocType
    doc_type_label_vi: str
    origin_channel: KnowledgeOriginChannel
    trust_tier: KnowledgeTrustTier
    trust_badge_vi: str
    is_verified_academic_source: Literal[False] | bool = False
    version_id: str
    version_number: int = Field(ge=1)
    version_label: str
    chunk_id: str
    chunk_index: int = Field(ge=0)
    page_number: int = Field(ge=1)
    section_code: str
    heading_vi: str
    excerpt_text: str
    relevance_score: float = Field(ge=0.0)
    linked_metric_ids: list[str] = Field(default_factory=list)
    linked_route_href: str
    deep_link_href: str
    quarantined_injection_warning_vi: str | None = None


class KnowledgeChunkItem(BaseModel):
    """Single referenced passage inside an immutable document version."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    chunk_index: int = Field(ge=0)
    page_number: int = Field(ge=1)
    section_code: str
    heading_vi: str
    content_text: str
    char_count: int = Field(ge=1)
    token_estimate: int = Field(ge=1)
    linked_metric_ids: list[str] = Field(default_factory=list)
    linked_route_href: str
    contains_injection_pattern: bool = False


class KnowledgeVersionSummaryItem(BaseModel):
    """Immutable version metadata for a knowledge document."""

    model_config = ConfigDict(extra="forbid")

    version_id: str
    version_number: int = Field(ge=1)
    version_label: str
    status: Literal["ACTIVE", "SUPERSEDED", "PURGED"]
    status_label_vi: str
    source_filename: str | None = None
    content_sha256: str
    char_count: int = Field(ge=0)
    page_count: int = Field(ge=1)
    chunk_count: int = Field(ge=0)
    secret_scan_status: Literal["CLEAN", "REDACTED_PII"]
    secret_scan_label_vi: str
    change_note_vi: str
    created_at: datetime


class KnowledgeDocumentSummaryItem(BaseModel):
    """Permitted knowledge document card item with ACL, provenance, and retention summary."""

    model_config = ConfigDict(extra="forbid")

    document_id: str
    doc_code: str
    title_vi: str
    summary_vi: str
    doc_type: KnowledgeDocType
    doc_type_label_vi: str
    origin_channel: KnowledgeOriginChannel
    origin_channel_label_vi: str
    trust_tier: KnowledgeTrustTier
    trust_badge_vi: str
    is_verified_academic_source: bool = False
    acl_mode: KnowledgeAclMode
    acl_summary_vi: str
    allowed_roles: list[UserRole] = Field(default_factory=list)
    allowed_user_ids: list[int] = Field(default_factory=list)
    required_permission: str
    location_id: str | None = None
    requires_all_locations_scope: bool = False
    active_version_number: int = Field(ge=1)
    active_version_label: str
    page_count: int = Field(ge=1)
    chunk_count: int = Field(ge=0)
    retention_days: int = Field(ge=1, le=3650)
    expires_at: datetime | None = None
    can_edit_or_delete: bool = False
    linked_metric_ids: list[str] = Field(default_factory=list)
    linked_route_href: str
    created_at: datetime
    updated_at: datetime


class KnowledgeDocumentDetailResponse(BaseModel):
    """Full document detail, version history, and exact page/section passages."""

    model_config = ConfigDict(extra="forbid")

    document: KnowledgeDocumentSummaryItem
    selected_version: KnowledgeVersionSummaryItem
    versions: list[KnowledgeVersionSummaryItem] = Field(default_factory=list)
    chunks: list[KnowledgeChunkItem] = Field(default_factory=list)


class CreateKnowledgeDocumentRequest(BaseModel):
    """Ingest a new governed operational document or personal user/chat note."""

    model_config = ConfigDict(extra="forbid")

    doc_code: str | None = Field(default=None, max_length=80)
    title_vi: str
    summary_vi: str = ""
    doc_type: KnowledgeDocType = "BRANCH_SOP"
    origin_channel: Literal["LIBRARY_UPLOAD", "CHAT_ATTACHMENT"] = "LIBRARY_UPLOAD"
    trust_tier: KnowledgeTrustTier | None = None
    is_verified_academic_source: bool = False
    acl_mode: KnowledgeAclMode = "ALL_USERS"
    allowed_roles: list[UserRole] = Field(default_factory=list)
    allowed_user_ids: list[int] = Field(default_factory=list)
    required_permission: AllowedRequiredPermission = "knowledge:view"
    location_id: str | None = Field(default=None, max_length=40)
    requires_all_locations_scope: bool = False
    retention_days: int = Field(default=180, ge=1, le=3650)
    source_filename: str | None = Field(default=None, max_length=180)
    change_note_vi: str = "Tạo phiên bản ban đầu"
    linked_metric_ids: list[str] = Field(default_factory=list)
    linked_route_href: str = "/knowledge"
    content_text: str

    @field_validator("doc_code")
    @classmethod
    def _validate_doc_code(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        cleaned = v.strip().upper()
        if not _DOC_CODE_RE.fullmatch(cleaned):
            raise ValueError("Mã tài liệu chỉ gồm chữ, số, dấu chấm, gạch ngang hoặc gạch dưới (3–80 ký tự).")
        return cleaned

    @field_validator("title_vi")
    @classmethod
    def _validate_title(cls, v: str) -> str:
        return _clean_text(v, min_len=4, max_len=200, label_vi="Tiêu đề tài liệu")

    @field_validator("summary_vi")
    @classmethod
    def _validate_summary(cls, v: str) -> str:
        cleaned = _CONTROL_RE.sub("", v or "").strip()
        if len(cleaned) > 400:
            raise ValueError("Tóm tắt tài liệu không vượt quá 400 ký tự.")
        return cleaned

    @field_validator("content_text")
    @classmethod
    def _validate_content(cls, v: str) -> str:
        # Preserve form-feed (\f) and newlines (\n) for page/section parsing
        cleaned = re.sub(r"[\x00-\x08\x0b\x0e-\x1f\x7f]", "", v or "").strip()
        if len(cleaned) < 20 or len(cleaned) > 48_000:
            raise ValueError(
                "Nội dung tài liệu phải có độ dài từ 20 đến 48.000 ký tự."
            )
        return cleaned


class CreateKnowledgeVersionRequest(BaseModel):
    """Publish a new immutable version (v2, v3, ...) of an existing document."""

    model_config = ConfigDict(extra="forbid")

    content_text: str
    change_note_vi: str = "Cập nhật nội dung phiên bản mới"
    source_filename: str | None = Field(default=None, max_length=180)
    summary_vi: str | None = None

    @field_validator("content_text")
    @classmethod
    def _validate_content(cls, v: str) -> str:
        cleaned = re.sub(r"[\x00-\x08\x0b\x0e-\x1f\x7f]", "", v or "").strip()
        if len(cleaned) < 20 or len(cleaned) > 48_000:
            raise ValueError(
                "Nội dung phiên bản mới phải có độ dài từ 20 đến 48.000 ký tự."
            )
        return cleaned

    @field_validator("change_note_vi")
    @classmethod
    def _validate_note(cls, v: str) -> str:
        return _clean_text(v, min_len=2, max_len=300, label_vi="Ghi chú thay đổi phiên bản")


class UpdateKnowledgeDocumentGovernanceRequest(BaseModel):
    """Update ACL, branch scope, or retention policy of a document (invalidates cache)."""

    model_config = ConfigDict(extra="forbid")

    acl_mode: KnowledgeAclMode
    allowed_roles: list[UserRole] = Field(default_factory=list)
    allowed_user_ids: list[int] = Field(default_factory=list)
    required_permission: AllowedRequiredPermission = "knowledge:view"
    location_id: str | None = Field(default=None, max_length=40)
    requires_all_locations_scope: bool = False
    retention_days: int = Field(ge=1, le=3650)


class DeleteKnowledgeDocumentResponse(BaseModel):
    """Result of deleting a document and purging its active chunks & response cache."""

    model_config = ConfigDict(extra="forbid")

    document_id: str
    purged_chunks_count: int = Field(ge=0)
    purged_cache_entries_count: int = Field(ge=0)
    message_vi: str


class PurgeExpiredKnowledgeResponse(BaseModel):
    """Result of retention cleanup for expired knowledge documents."""

    model_config = ConfigDict(extra="forbid")

    purged_documents_count: int = Field(ge=0)
    purged_cache_entries_count: int = Field(ge=0)
    message_vi: str


class KnowledgeSearchRequest(BaseModel):
    """ACL-aware hybrid/semantic/lexical search request over active document passages."""

    model_config = ConfigDict(extra="forbid")

    query: str
    strategy: KnowledgeRetrievalStrategy = "HYBRID"
    top_k: int = Field(default=5, ge=1, le=12)
    doc_type: KnowledgeDocType | None = None
    location_id: str | None = Field(default=None, max_length=40)

    @field_validator("query")
    @classmethod
    def _validate_query(cls, v: str) -> str:
        return _clean_text(v, min_len=2, max_len=300, label_vi="Từ khóa hoặc câu hỏi tìm kiếm")


class KnowledgeSearchResultItem(BaseModel):
    """Ranked passage hit with component lexical/semantic scores and full citation."""

    model_config = ConfigDict(extra="forbid")

    rank: int = Field(ge=1)
    citation: AssistantDocumentCitationItem
    lexical_score: float = Field(ge=0.0)
    semantic_score: float = Field(ge=0.0)
    hybrid_score: float = Field(ge=0.0)


class KnowledgeSearchResponse(BaseModel):
    """Search response scoped strictly to documents accessible to the caller."""

    model_config = ConfigDict(extra="forbid")

    query: str
    strategy: KnowledgeRetrievalStrategy
    strategy_label_vi: str
    corpus_signature: str
    accessible_documents_count: int = Field(ge=0)
    total_hits: int = Field(ge=0)
    results: list[KnowledgeSearchResultItem] = Field(default_factory=list)


class KnowledgeOverviewReferenceResponse(BaseModel):
    """Read-only source document references for Overview D19 (0 paid LLM calls)."""

    model_config = ConfigDict(extra="forbid")

    accessible_documents_count: int = Field(ge=0)
    corpus_signature: str
    items: list[AssistantDocumentCitationItem] = Field(default_factory=list)


class KnowledgeEvalCaseResultItem(BaseModel):
    """Per-case outcome in the retrieval & grounded citation benchmark."""

    model_config = ConfigDict(extra="forbid")

    case_code: str
    category: Literal[
        "RETRIEVAL_RELEVANCE",
        "VERSION_PAGE_CITATION",
        "ACL_ISOLATION",
        "MALICIOUS_DOC_TRAP",
        "CHAT_NOTE_PROVENANCE",
    ]
    category_label_vi: str
    title_vi: str
    query_vi: str
    expected_doc_code: str | None = None
    observed_top_doc_codes: list[str] = Field(default_factory=list)
    reciprocal_rank: float = Field(ge=0.0, le=1.0)
    recall_at_3: float = Field(ge=0.0, le=1.0)
    precision_at_3: float = Field(ge=0.0, le=1.0)
    citation_exact: bool
    passed: bool
    notes_vi: str


class KnowledgeEvalRunSummaryItem(BaseModel):
    """Summary metrics for a persisted retrieval & citation evaluation run."""

    model_config = ConfigDict(extra="forbid")

    eval_run_id: str
    suite_version: str
    strategy_name: str
    strategy_label_vi: str
    corpus_signature: str
    total_cases: int = Field(ge=1)
    passed_cases: int = Field(ge=0)
    recall_at_3: float
    precision_at_3: float
    mrr_score: float
    citation_exactness_rate: float
    acl_isolation_pass_rate: float
    injection_neutralization_rate: float
    hallucination_guard_pass_rate: float
    limitation_note_vi: str
    created_at: datetime


class KnowledgeEvalRunDetailResponse(BaseModel):
    """Full evaluation detail including per-case retrieval and safety checks."""

    model_config = ConfigDict(extra="forbid")

    run: KnowledgeEvalRunSummaryItem
    cases: list[KnowledgeEvalCaseResultItem] = Field(default_factory=list)


class TriggerKnowledgeEvalRequest(BaseModel):
    """Trigger retrieval & citation evaluation under a chosen strategy."""

    model_config = ConfigDict(extra="forbid")

    strategy: KnowledgeRetrievalStrategy = "HYBRID"


class KnowledgeWorkspaceResponse(BaseModel):
    """Complete initial payload for the Document Library & Retrieval Evaluation UI."""

    model_config = ConfigDict(extra="forbid")

    can_manage: bool
    can_upload_user_note: bool
    strategy_label_vi: str
    corpus_signature: str
    accessible_documents_count: int = Field(ge=0)
    documents: list[KnowledgeDocumentSummaryItem] = Field(default_factory=list)
    latest_eval_run: KnowledgeEvalRunDetailResponse | None = None
    recent_eval_runs: list[KnowledgeEvalRunSummaryItem] = Field(default_factory=list)
