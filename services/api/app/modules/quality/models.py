from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class DataContractVersion(Base):
    """Versioned dataset schema & business-rule contract with human approval workflow."""

    __tablename__ = "data_contract_versions"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "dataset_id",
            "version_number",
            name="uq_data_contract_ns_ds_ver",
        ),
        CheckConstraint("version_number >= 1", name="ck_data_contract_version_pos"),
        CheckConstraint(
            "status IN ('ACTIVE', 'PROPOSED', 'SUPERSEDED', 'REJECTED')",
            name="ck_data_contract_status",
        ),
        CheckConstraint(
            "max_rejection_rate >= 0.0 AND max_rejection_rate <= 1.0",
            name="ck_data_contract_max_rej_rate",
        ),
        CheckConstraint(
            "max_null_rate >= 0.0 AND max_null_rate <= 1.0",
            name="ck_data_contract_max_null_rate",
        ),
        Index(
            "uq_data_contract_single_active",
            "source_namespace",
            "dataset_id",
            unique=True,
            postgresql_where=text("status = 'ACTIVE'"),
        ),
        Index("ix_data_contract_ns_status", "source_namespace", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    dataset_id: Mapped[str] = mapped_column(String(64), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    required_columns_json: Mapped[str] = mapped_column(Text, nullable=False)
    allowed_extra_columns_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="[]",
        server_default=text("'[]'"),
    )
    business_rules_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="[]",
        server_default=text("'[]'"),
    )
    max_rejection_rate: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.5,
        server_default=text("0.5"),
    )
    max_null_rate: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.05,
        server_default=text("0.05"),
    )
    change_summary: Mapped[str] = mapped_column(String(300), nullable=False)
    proposed_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    review_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=func.now(),
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class QualityFreshnessPolicy(Base):
    """Per-namespace freshness SLA warning and critical hour thresholds."""

    __tablename__ = "quality_freshness_policies"
    __table_args__ = (
        UniqueConstraint("source_namespace", name="uq_quality_freshness_ns"),
        CheckConstraint(
            "freshness_warn_hours >= 1 AND freshness_warn_hours <= 8760",
            name="ck_quality_freshness_warn_bounds",
        ),
        CheckConstraint(
            "freshness_critical_hours >= freshness_warn_hours AND freshness_critical_hours <= 17520",
            name="ck_quality_freshness_crit_bounds",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    freshness_warn_hours: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=48,
        server_default=text("48"),
    )
    freshness_critical_hours: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=168,
        server_default=text("168"),
    )
    notes: Mapped[str | None] = mapped_column(String(300), nullable=True)
    updated_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=func.now(),
    )


class QualitySuggestionDraft(Base):
    """Evidence-backed quality suggestion draft requiring explicit human review (never auto-mutates Bronze)."""

    __tablename__ = "quality_suggestion_drafts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT', 'APPROVED', 'DISMISSED')",
            name="ck_quality_suggestion_status",
        ),
        CheckConstraint(
            "source_type IN ('DETERMINISTIC_DIAGNOSTIC', 'AI_GROUNDED_DRAFT')",
            name="ck_quality_suggestion_source_type",
        ),
        CheckConstraint(
            "requires_human_approval IS TRUE",
            name="ck_quality_suggestion_human_approval_required",
        ),
        Index("ix_quality_suggestion_ns_created", "source_namespace", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    snapshot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    silver_run_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    target_dataset_id: Mapped[str] = mapped_column(String(64), nullable=False)
    finding_code: Mapped[str] = mapped_column(String(64), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="DRAFT",
        server_default=text("'DRAFT'"),
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    evidence_summary: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_action: Mapped[str] = mapped_column(Text, nullable=False)
    requires_human_approval: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    review_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=func.now(),
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
