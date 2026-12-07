"""create knowledge rag documents, versions, chunks, and retrieval evaluation tables

Revision ID: 20261125_0022
Revises: 20261125_0021
Create Date: 2026-11-25 18:45:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261125_0022"
down_revision = "20261125_0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "knowledge_documents",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("doc_code", sa.String(length=80), nullable=False),
        sa.Column("title_vi", sa.String(length=200), nullable=False),
        sa.Column(
            "summary_vi",
            sa.String(length=400),
            nullable=False,
            server_default=sa.text("''"),
        ),
        sa.Column("doc_type", sa.String(length=32), nullable=False),
        sa.Column("origin_channel", sa.String(length=24), nullable=False),
        sa.Column("trust_tier", sa.String(length=32), nullable=False),
        sa.Column(
            "is_verified_academic_source",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "acl_mode",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'ALL_USERS'"),
        ),
        sa.Column(
            "allowed_roles_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
        sa.Column(
            "allowed_user_ids_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
        sa.Column(
            "required_permission",
            sa.String(length=64),
            nullable=False,
            server_default=sa.text("'knowledge:view'"),
        ),
        sa.Column("location_id", sa.String(length=40), nullable=True),
        sa.Column(
            "requires_all_locations_scope",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "owner_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "active_version_number",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
        sa.Column(
            "retention_days",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("365"),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "is_deleted",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "doc_type IN ('METRIC_DICTIONARY', 'DATASET_CATALOG', 'QUALITY_GOVERNANCE', 'REPORT_SOP', 'FORECAST_GUIDE', 'BRANCH_SOP', 'USER_UPLOADED_NOTE')",
            name="ck_knowledge_docs_doc_type",
        ),
        sa.CheckConstraint(
            "origin_channel IN ('SYSTEM_SEEDED', 'LIBRARY_UPLOAD', 'CHAT_ATTACHMENT')",
            name="ck_knowledge_docs_origin_channel",
        ),
        sa.CheckConstraint(
            "trust_tier IN ('GOVERNED_SYSTEM_SOURCE', 'INTERNAL_OPERATIONAL_DOC', 'UNVERIFIED_USER_UPLOAD')",
            name="ck_knowledge_docs_trust_tier",
        ),
        sa.CheckConstraint(
            "NOT (origin_channel = 'CHAT_ATTACHMENT' AND (trust_tier = 'GOVERNED_SYSTEM_SOURCE' OR is_verified_academic_source = true))",
            name="ck_knowledge_docs_chat_non_academic",
        ),
        sa.CheckConstraint(
            "NOT (doc_type = 'USER_UPLOADED_NOTE' AND (trust_tier = 'GOVERNED_SYSTEM_SOURCE' OR is_verified_academic_source = true))",
            name="ck_knowledge_docs_user_note_non_governed",
        ),
        sa.CheckConstraint(
            "acl_mode IN ('ALL_USERS', 'ROLES', 'USERS')",
            name="ck_knowledge_docs_acl_mode",
        ),
        sa.CheckConstraint(
            "active_version_number >= 1",
            name="ck_knowledge_docs_active_ver_pos",
        ),
        sa.CheckConstraint(
            "retention_days >= 1 AND retention_days <= 3650",
            name="ck_knowledge_docs_retention_bounds",
        ),
    )
    op.create_index(
        "uq_knowledge_docs_ns_code_active",
        "knowledge_documents",
        ["source_namespace", "doc_code"],
        unique=True,
        postgresql_where=sa.text("is_deleted = false"),
    )
    op.create_index(
        "ix_knowledge_docs_ns_deleted_exp",
        "knowledge_documents",
        ["source_namespace", "is_deleted", "expires_at"],
    )

    op.create_table(
        "knowledge_document_versions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "document_id",
            sa.BigInteger(),
            sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("version_label", sa.String(length=24), nullable=False),
        sa.Column(
            "status",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'ACTIVE'"),
        ),
        sa.Column("source_filename", sa.String(length=180), nullable=True),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "char_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "page_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
        sa.Column(
            "chunk_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "secret_scan_status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'CLEAN'"),
        ),
        sa.Column(
            "change_note_vi",
            sa.String(length=300),
            nullable=False,
            server_default=sa.text("''"),
        ),
        sa.Column(
            "created_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "document_id",
            "version_number",
            name="uq_knowledge_doc_versions_doc_ver",
        ),
        sa.CheckConstraint(
            "version_number >= 1",
            name="ck_knowledge_doc_versions_ver_pos",
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'SUPERSEDED', 'PURGED')",
            name="ck_knowledge_doc_versions_status",
        ),
        sa.CheckConstraint(
            "char_count >= 0 AND page_count >= 1 AND chunk_count >= 0",
            name="ck_knowledge_doc_versions_counts",
        ),
        sa.CheckConstraint(
            "secret_scan_status IN ('CLEAN', 'REDACTED_PII')",
            name="ck_knowledge_doc_versions_scan_status",
        ),
    )
    op.create_index(
        "uq_knowledge_doc_single_active_version",
        "knowledge_document_versions",
        ["document_id"],
        unique=True,
        postgresql_where=sa.text("status = 'ACTIVE'"),
    )

    op.create_table(
        "knowledge_document_chunks",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "document_id",
            sa.BigInteger(),
            sa.ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "version_id",
            sa.BigInteger(),
            sa.ForeignKey("knowledge_document_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column(
            "page_number",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
        sa.Column(
            "section_code",
            sa.String(length=64),
            nullable=False,
            server_default=sa.text("''"),
        ),
        sa.Column("heading_vi", sa.String(length=200), nullable=False),
        sa.Column("content_text", sa.Text(), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("char_count", sa.Integer(), nullable=False),
        sa.Column("token_estimate", sa.Integer(), nullable=False),
        sa.Column(
            "linked_metric_ids_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
        sa.Column(
            "linked_route_href",
            sa.String(length=160),
            nullable=False,
            server_default=sa.text("'/knowledge'"),
        ),
        sa.Column(
            "contains_injection_pattern",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "version_id",
            "chunk_index",
            name="uq_knowledge_chunks_ver_idx",
        ),
        sa.CheckConstraint(
            "chunk_index >= 0 AND page_number >= 1 AND char_count >= 1 AND token_estimate >= 1",
            name="ck_knowledge_chunks_bounds",
        ),
    )
    op.create_index(
        "ix_knowledge_chunks_doc_ver",
        "knowledge_document_chunks",
        ["document_id", "version_id"],
    )

    op.create_table(
        "knowledge_eval_runs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("suite_version", sa.String(length=32), nullable=False),
        sa.Column("strategy_name", sa.String(length=48), nullable=False),
        sa.Column("corpus_signature", sa.String(length=64), nullable=False),
        sa.Column("total_cases", sa.Integer(), nullable=False),
        sa.Column("passed_cases", sa.Integer(), nullable=False),
        sa.Column("recall_at_3", sa.Numeric(6, 4), nullable=False),
        sa.Column("precision_at_3", sa.Numeric(6, 4), nullable=False),
        sa.Column("mrr_score", sa.Numeric(6, 4), nullable=False),
        sa.Column("citation_exactness_rate", sa.Numeric(6, 4), nullable=False),
        sa.Column("acl_isolation_pass_rate", sa.Numeric(6, 4), nullable=False),
        sa.Column("injection_neutralization_rate", sa.Numeric(6, 4), nullable=False),
        sa.Column("hallucination_guard_pass_rate", sa.Numeric(6, 4), nullable=False),
        sa.Column(
            "case_results_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
        sa.Column("limitation_note_vi", sa.Text(), nullable=False),
        sa.Column(
            "triggered_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "total_cases >= 1 AND passed_cases >= 0 AND passed_cases <= total_cases",
            name="ck_knowledge_eval_runs_counts",
        ),
    )
    op.create_index(
        "ix_knowledge_eval_runs_ns_created",
        "knowledge_eval_runs",
        ["source_namespace", "created_at"],
    )
    op.add_column(
        "ai_conversation_messages",
        sa.Column(
            "document_citations_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
    )


def downgrade() -> None:
    op.drop_column("ai_conversation_messages", "document_citations_json")
    op.drop_index("ix_knowledge_eval_runs_ns_created", table_name="knowledge_eval_runs")
    op.drop_table("knowledge_eval_runs")
    op.drop_index("ix_knowledge_chunks_doc_ver", table_name="knowledge_document_chunks")
    op.drop_table("knowledge_document_chunks")
    op.drop_index(
        "uq_knowledge_doc_single_active_version",
        table_name="knowledge_document_versions",
    )
    op.drop_table("knowledge_document_versions")
    op.drop_index("ix_knowledge_docs_ns_deleted_exp", table_name="knowledge_documents")
    op.drop_index("uq_knowledge_docs_ns_code_active", table_name="knowledge_documents")
    op.drop_table("knowledge_documents")
