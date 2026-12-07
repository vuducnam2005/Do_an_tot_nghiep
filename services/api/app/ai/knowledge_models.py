from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class KnowledgeDocument(Base):
    """Governed document metadata, ACL rules, provenance tier, and retention policy."""

    __tablename__ = "knowledge_documents"
    __table_args__ = (
        CheckConstraint(
            "doc_type IN ('METRIC_DICTIONARY', 'DATASET_CATALOG', 'QUALITY_GOVERNANCE', 'REPORT_SOP', 'FORECAST_GUIDE', 'BRANCH_SOP', 'USER_UPLOADED_NOTE')",
            name="ck_knowledge_docs_doc_type",
        ),
        CheckConstraint(
            "origin_channel IN ('SYSTEM_SEEDED', 'LIBRARY_UPLOAD', 'CHAT_ATTACHMENT')",
            name="ck_knowledge_docs_origin_channel",
        ),
        CheckConstraint(
            "trust_tier IN ('GOVERNED_SYSTEM_SOURCE', 'INTERNAL_OPERATIONAL_DOC', 'UNVERIFIED_USER_UPLOAD')",
            name="ck_knowledge_docs_trust_tier",
        ),
        CheckConstraint(
            "NOT (origin_channel = 'CHAT_ATTACHMENT' AND (trust_tier = 'GOVERNED_SYSTEM_SOURCE' OR is_verified_academic_source = true))",
            name="ck_knowledge_docs_chat_non_academic",
        ),
        CheckConstraint(
            "NOT (doc_type = 'USER_UPLOADED_NOTE' AND (trust_tier = 'GOVERNED_SYSTEM_SOURCE' OR is_verified_academic_source = true))",
            name="ck_knowledge_docs_user_note_non_governed",
        ),
        CheckConstraint(
            "acl_mode IN ('ALL_USERS', 'ROLES', 'USERS')",
            name="ck_knowledge_docs_acl_mode",
        ),
        CheckConstraint(
            "active_version_number >= 1",
            name="ck_knowledge_docs_active_ver_pos",
        ),
        CheckConstraint(
            "retention_days >= 1 AND retention_days <= 3650",
            name="ck_knowledge_docs_retention_bounds",
        ),
        Index(
            "uq_knowledge_docs_ns_code_active",
            "source_namespace",
            "doc_code",
            unique=True,
            postgresql_where=text("is_deleted = false"),
        ),
        Index(
            "ix_knowledge_docs_ns_deleted_exp",
            "source_namespace",
            "is_deleted",
            "expires_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    doc_code: Mapped[str] = mapped_column(String(80), nullable=False)
    title_vi: Mapped[str] = mapped_column(String(200), nullable=False)
    summary_vi: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    doc_type: Mapped[str] = mapped_column(String(32), nullable=False)
    origin_channel: Mapped[str] = mapped_column(String(24), nullable=False)
    trust_tier: Mapped[str] = mapped_column(String(32), nullable=False)
    is_verified_academic_source: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )
    acl_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="ALL_USERS")
    allowed_roles_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    allowed_user_ids_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    required_permission: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="knowledge:view",
    )
    location_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    requires_all_locations_scope: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )
    owner_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    active_version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    retention_days: Mapped[int] = mapped_column(Integer, nullable=False, default=365)
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
    )

    versions: Mapped[list[KnowledgeDocumentVersion]] = relationship(
        "KnowledgeDocumentVersion",
        back_populates="document",
        cascade="all, delete-orphan",
        order_by="KnowledgeDocumentVersion.version_number.desc()",
    )


class KnowledgeDocumentVersion(Base):
    """Immutable version snapshot of a knowledge document with SHA-256 and secret-scan status."""

    __tablename__ = "knowledge_document_versions"
    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "version_number",
            name="uq_knowledge_doc_versions_doc_ver",
        ),
        CheckConstraint(
            "version_number >= 1",
            name="ck_knowledge_doc_versions_ver_pos",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'SUPERSEDED', 'PURGED')",
            name="ck_knowledge_doc_versions_status",
        ),
        CheckConstraint(
            "char_count >= 0 AND page_count >= 1 AND chunk_count >= 0",
            name="ck_knowledge_doc_versions_counts",
        ),
        CheckConstraint(
            "secret_scan_status IN ('CLEAN', 'REDACTED_PII')",
            name="ck_knowledge_doc_versions_scan_status",
        ),
        Index(
            "uq_knowledge_doc_single_active_version",
            "document_id",
            unique=True,
            postgresql_where=text("status = 'ACTIVE'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    document_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    version_label: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ACTIVE")
    source_filename: Mapped[str | None] = mapped_column(String(180), nullable=True)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    secret_scan_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="CLEAN",
    )
    change_note_vi: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )

    document: Mapped[KnowledgeDocument] = relationship(
        "KnowledgeDocument",
        back_populates="versions",
    )
    chunks: Mapped[list[KnowledgeDocumentChunk]] = relationship(
        "KnowledgeDocumentChunk",
        back_populates="version",
        cascade="all, delete-orphan",
        order_by="KnowledgeDocumentChunk.chunk_index.asc()",
    )


class KnowledgeDocumentChunk(Base):
    """Referenced passage with exact version, page, section, and metric cross-links."""

    __tablename__ = "knowledge_document_chunks"
    __table_args__ = (
        UniqueConstraint(
            "version_id",
            "chunk_index",
            name="uq_knowledge_chunks_ver_idx",
        ),
        CheckConstraint(
            "chunk_index >= 0 AND page_number >= 1 AND char_count >= 1 AND token_estimate >= 1",
            name="ck_knowledge_chunks_bounds",
        ),
        Index(
            "ix_knowledge_chunks_doc_ver",
            "document_id",
            "version_id",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    document_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    version_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("knowledge_document_versions.id", ondelete="CASCADE"),
        nullable=False,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    section_code: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    heading_vi: Mapped[str] = mapped_column(String(200), nullable=False)
    content_text: Mapped[str] = mapped_column(Text, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False)
    token_estimate: Mapped[int] = mapped_column(Integer, nullable=False)
    linked_metric_ids_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    linked_route_href: Mapped[str] = mapped_column(
        String(160),
        nullable=False,
        default="/knowledge",
    )
    contains_injection_pattern: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )

    version: Mapped[KnowledgeDocumentVersion] = relationship(
        "KnowledgeDocumentVersion",
        back_populates="chunks",
    )


class KnowledgeEvalRun(Base):
    """Persisted retrieval & grounded citation benchmark run (MRR, Recall@3, ACL & injection checks)."""

    __tablename__ = "knowledge_eval_runs"
    __table_args__ = (
        CheckConstraint(
            "total_cases >= 1 AND passed_cases >= 0 AND passed_cases <= total_cases",
            name="ck_knowledge_eval_runs_counts",
        ),
        Index(
            "ix_knowledge_eval_runs_ns_created",
            "source_namespace",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    suite_version: Mapped[str] = mapped_column(String(32), nullable=False)
    strategy_name: Mapped[str] = mapped_column(String(48), nullable=False)
    corpus_signature: Mapped[str] = mapped_column(String(64), nullable=False)
    total_cases: Mapped[int] = mapped_column(Integer, nullable=False)
    passed_cases: Mapped[int] = mapped_column(Integer, nullable=False)
    recall_at_3: Mapped[Decimal] = mapped_column(Numeric(6, 4), nullable=False)
    precision_at_3: Mapped[Decimal] = mapped_column(Numeric(6, 4), nullable=False)
    mrr_score: Mapped[Decimal] = mapped_column(Numeric(6, 4), nullable=False)
    citation_exactness_rate: Mapped[Decimal] = mapped_column(Numeric(6, 4), nullable=False)
    acl_isolation_pass_rate: Mapped[Decimal] = mapped_column(Numeric(6, 4), nullable=False)
    injection_neutralization_rate: Mapped[Decimal] = mapped_column(
        Numeric(6, 4),
        nullable=False,
    )
    hallucination_guard_pass_rate: Mapped[Decimal] = mapped_column(
        Numeric(6, 4),
        nullable=False,
    )
    case_results_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    limitation_note_vi: Mapped[str] = mapped_column(Text, nullable=False)
    triggered_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
