"""Normalized 3NF ORM models for product basket/personalized recommender governance, offline temporal evaluation runs, and operator feedback (RECOMMEND-63)."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    Boolean,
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


class RecommenderPolicy(Base):
    """Per-namespace governed thresholds for basket association mining, up-sell bounds, and MMR diversity."""

    __tablename__ = "recommender_policies"
    __table_args__ = (
        UniqueConstraint("source_namespace", name="uq_recommender_policies_ns"),
        CheckConstraint(
            "min_pair_support_count >= 1 AND min_pair_support_count <= 1000",
            name="ck_rec_policies_min_support_cnt",
        ),
        CheckConstraint(
            "min_confidence > 0 AND min_confidence <= 1",
            name="ck_rec_policies_min_conf",
        ),
        CheckConstraint(
            "min_lift >= 0.1 AND min_lift <= 100",
            name="ck_rec_policies_min_lift",
        ),
        CheckConstraint(
            "upsell_min_price_ratio > 1.00 AND upsell_max_price_ratio >= upsell_min_price_ratio AND upsell_max_price_ratio <= 10.00",
            name="ck_rec_policies_upsell_ratios",
        ),
        CheckConstraint(
            "default_top_k >= 1 AND default_top_k <= 20",
            name="ck_rec_policies_top_k",
        ),
        CheckConstraint(
            "mmr_diversity_lambda >= 0 AND mmr_diversity_lambda <= 1",
            name="ck_rec_policies_mmr_lambda",
        ),
        CheckConstraint(
            "lookback_days >= 30 AND lookback_days <= 730",
            name="ck_rec_policies_lookback",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    min_pair_support_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=3,
        server_default=sa.text("3"),
    )
    min_confidence: Mapped[Decimal] = mapped_column(
        Numeric(6, 4),
        nullable=False,
        default=Decimal("0.0500"),
        server_default=sa.text("0.0500"),
    )
    min_lift: Mapped[Decimal] = mapped_column(
        Numeric(8, 4),
        nullable=False,
        default=Decimal("1.0500"),
        server_default=sa.text("1.0500"),
    )
    upsell_min_price_ratio: Mapped[Decimal] = mapped_column(
        Numeric(6, 2),
        nullable=False,
        default=Decimal("1.10"),
        server_default=sa.text("1.10"),
    )
    upsell_max_price_ratio: Mapped[Decimal] = mapped_column(
        Numeric(6, 2),
        nullable=False,
        default=Decimal("2.50"),
        server_default=sa.text("2.50"),
    )
    default_top_k: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=5,
        server_default=sa.text("5"),
    )
    mmr_diversity_lambda: Mapped[Decimal] = mapped_column(
        Numeric(4, 2),
        nullable=False,
        default=Decimal("0.70"),
        server_default=sa.text("0.70"),
    )
    exclude_out_of_stock: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
    )
    lookback_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=365,
        server_default=sa.text("365"),
    )
    updated_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class RecommenderMerchandisingRule(Base):
    """Manager-curated product pairing guardrails (BOOST_PAIR or BLOCK_PAIR) linked to catalog products."""

    __tablename__ = "recommender_merchandising_rules"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "anchor_product_id",
            "target_product_id",
            name="uq_rec_merch_rules_ns_pair",
        ),
        CheckConstraint(
            "anchor_product_id <> target_product_id",
            name="ck_rec_merch_rules_distinct_products",
        ),
        CheckConstraint(
            "rule_type IN ('BLOCK_PAIR', 'BOOST_PAIR')",
            name="ck_rec_merch_rules_type",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'DISABLED')",
            name="ck_rec_merch_rules_status",
        ),
        Index("ix_rec_merch_rules_ns_status", "source_namespace", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    anchor_product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    target_product_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
    )
    rule_type: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="ACTIVE",
        server_default=sa.text("'ACTIVE'"),
    )
    reason_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )


class RecommenderFeedbackEvent(Base):
    """Internal operator/cashier relevance feedback on product suggestions (never claimed as storefront CTR)."""

    __tablename__ = "recommender_feedback_events"
    __table_args__ = (
        CheckConstraint(
            "recommendation_mode IN ('BASKET_CROSS_SELL', 'BASKET_UP_SELL', 'PERSONALIZED_HYBRID', 'COLD_START_FALLBACK')",
            name="ck_rec_feedback_mode",
        ),
        CheckConstraint(
            "verdict IN ('HELPFUL', 'NOT_RELEVANT', 'DO_NOT_PAIR')",
            name="ck_rec_feedback_verdict",
        ),
        Index("ix_rec_feedback_ns_created", "source_namespace", "created_at", "id"),
        Index(
            "ix_rec_feedback_ns_pair",
            "source_namespace",
            "anchor_external_product_id",
            "recommended_external_product_id",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    location_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="SET NULL"),
        nullable=True,
    )
    recommendation_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    anchor_external_product_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    recommended_external_product_id: Mapped[str] = mapped_column(String(64), nullable=False)
    customer_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("customer_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    verdict: Mapped[str] = mapped_column(String(24), nullable=False)
    reason_note: Mapped[str | None] = mapped_column(String(400), nullable=True)
    actor_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )


class RecommenderEvalRun(Base):
    """Immutable offline chronological Top-K evaluation record (Train <= cutoff_date < Test)."""

    __tablename__ = "recommender_eval_runs"
    __table_args__ = (
        CheckConstraint(
            "eval_scope IN ('BASKET_ANONYMOUS_SAFE', 'CUSTOMER_PERSONALIZED')",
            name="ck_rec_eval_runs_scope",
        ),
        CheckConstraint(
            "eval_protocol = 'TEMPORAL_CHRONOLOGICAL_SPLIT_V1'",
            name="ck_rec_eval_runs_protocol",
        ),
        CheckConstraint(
            "eval_status IN ('READY', 'INSUFFICIENT_DATA')",
            name="ck_rec_eval_runs_status",
        ),
        CheckConstraint(
            "top_k >= 1 AND top_k <= 20",
            name="ck_rec_eval_runs_top_k",
        ),
        CheckConstraint(
            "train_orders_count >= 0 AND test_cases_count >= 0 AND catalog_size >= 0",
            name="ck_rec_eval_runs_counts_nonneg",
        ),
        CheckConstraint(
            "cutoff_date IS NULL OR test_start_date IS NULL OR test_start_date > cutoff_date",
            name="ck_rec_eval_runs_no_temporal_leakage",
        ),
        CheckConstraint(
            "data_classification IN ('REAL_DATA', 'DEMO_SYNTHETIC_DATA', 'EXTERNAL_RESEARCH_DATA')",
            name="ck_rec_eval_runs_classification",
        ),
        Index("ix_rec_eval_runs_ns_created", "source_namespace", "eval_scope", "created_at", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    location_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("org_locations.id", ondelete="SET NULL"),
        nullable=True,
    )
    eval_scope: Mapped[str] = mapped_column(String(32), nullable=False)
    eval_protocol: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="TEMPORAL_CHRONOLOGICAL_SPLIT_V1",
        server_default=sa.text("'TEMPORAL_CHRONOLOGICAL_SPLIT_V1'"),
    )
    eval_status: Mapped[str] = mapped_column(String(24), nullable=False)
    top_k: Mapped[int] = mapped_column(Integer, nullable=False)
    cutoff_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    train_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    train_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    test_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    test_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    train_orders_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    test_cases_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    catalog_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    champion_model_code: Mapped[str | None] = mapped_column(String(48), nullable=True)
    metrics_summary_json: Mapped[str] = mapped_column(Text, nullable=False)
    data_classification: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="DEMO_SYNTHETIC_DATA",
        server_default=sa.text("'DEMO_SYNTHETIC_DATA'"),
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("auth_users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )
