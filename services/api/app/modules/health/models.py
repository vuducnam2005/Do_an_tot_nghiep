"""ORM model for persisted deterministic Business Health snapshots (V5-P5)."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class BusinessHealthSnapshot(Base):
    """Idempotent daily snapshot of deterministic 6-pillar business health scores."""

    __tablename__ = "business_health_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "scope_key",
            "as_of_date",
            "window_days",
            name="uq_bhs_ns_scope_date_window",
        ),
        CheckConstraint(
            "window_days IN (7, 30, 90)",
            name="ck_bhs_window_days",
        ),
        CheckConstraint(
            "overall_score >= 0 AND overall_score <= 100",
            name="ck_bhs_overall_score_bounds",
        ),
        CheckConstraint(
            "health_grade IN ('EXCELLENT', 'GOOD', 'WATCH', 'CRITICAL')",
            name="ck_bhs_health_grade",
        ),
        CheckConstraint(
            "red_flags_count >= 0",
            name="ck_bhs_red_flags_nonneg",
        ),
        Index(
            "ix_bhs_ns_scope_date",
            "source_namespace",
            "scope_key",
            "as_of_date",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    location_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="CASCADE"),
        nullable=True,
    )
    scope_key: Mapped[str] = mapped_column(String(64), nullable=False)
    as_of_date: Mapped[date] = mapped_column(Date, nullable=False)
    window_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    formula_version: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="health-v1.0",
        server_default=sa.text("'health-v1.0'"),
    )
    overall_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    health_grade: Mapped[str] = mapped_column(String(24), nullable=False)
    pillars_json: Mapped[str] = mapped_column(Text, nullable=False)
    red_flags_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    snapshot_id: Mapped[str] = mapped_column(String(128), nullable=False)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
