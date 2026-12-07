"""PostgreSQL ORM models for ML Forecast Registry, Historical Forecasts, and Monitoring (MODEL-48)."""

from __future__ import annotations

from datetime import date, datetime, timezone

import sqlalchemy as sa
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class MlSuiteRun(Base):
    """Registered immutable ML forecast run with candidate/champion lifecycle and lineage."""

    __tablename__ = "ml_suite_runs"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "suite_run_id",
            name="uq_ml_suite_runs_ns_run_id",
        ),
        CheckConstraint(
            "run_kind IN ('SCOPED_SUITE', 'LEGACY_OVERALL')",
            name="ck_ml_suite_runs_kind",
        ),
        CheckConstraint(
            "lifecycle_status IN ('CANDIDATE', 'ACTIVE_CHAMPION', 'SUPERSEDED', 'ROLLED_BACK', 'REJECTED')",
            name="ck_ml_suite_runs_lifecycle",
        ),
        CheckConstraint(
            "approval_status IN ('PENDING_REVIEW', 'APPROVED', 'REJECTED', 'AUTO_INITIAL')",
            name="ck_ml_suite_runs_approval",
        ),
        CheckConstraint(
            "trigger_type IN ('MANUAL', 'SCHEDULED', 'DISK_SYNC')",
            name="ck_ml_suite_runs_trigger",
        ),
        CheckConstraint(
            "ready_slots_count >= 0 AND insufficient_slots_count >= 0",
            name="ck_ml_suite_runs_slot_counts",
        ),
        Index(
            "uq_ml_suite_runs_single_active",
            "source_namespace",
            "run_kind",
            unique=True,
            postgresql_where=sa.text("lifecycle_status = 'ACTIVE_CHAMPION'"),
        ),
        Index("ix_ml_suite_runs_ns_trained", "source_namespace", "trained_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    suite_run_id: Mapped[str] = mapped_column(String(96), nullable=False)
    run_kind: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="SCOPED_SUITE",
        server_default=sa.text("'SCOPED_SUITE'"),
    )
    lifecycle_status: Mapped[str] = mapped_column(String(24), nullable=False)
    approval_status: Mapped[str] = mapped_column(String(24), nullable=False)
    trigger_type: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="MANUAL",
        server_default=sa.text("'MANUAL'"),
    )
    platform_job_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("platform_jobs.id", ondelete="SET NULL"),
        nullable=True,
    )

    snapshot_id: Mapped[str] = mapped_column(String(96), nullable=False)
    gold_run_id: Mapped[str | None] = mapped_column(String(96), nullable=True)
    data_fingerprint: Mapped[str] = mapped_column(String(96), nullable=False)
    daily_parquet_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    silver_parquet_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    data_classification: Mapped[str] = mapped_column(String(48), nullable=False)
    currency: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="VND",
        server_default=sa.text("'VND'"),
    )

    store_period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    store_period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    store_observed_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )

    manifest_relpath: Mapped[str] = mapped_column(String(255), nullable=False)
    manifest_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    ready_slots_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    insufficient_slots_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    summary_metrics_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="{}",
        server_default=sa.text("'{}'"),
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
    review_note: Mapped[str | None] = mapped_column(String(500), nullable=True)

    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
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


class MlHistoricalForecast(Base):
    """Issue-time pinned forecast batch per slot so realized actuals join strictly where cutoff_date < target_date."""

    __tablename__ = "ml_historical_forecasts"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "suite_run_id",
            "slot_key",
            name="uq_ml_hist_fc_ns_run_slot",
        ),
        CheckConstraint(
            "scope_type IN ('overall', 'category', 'product', 'location')",
            name="ck_ml_hist_fc_scope",
        ),
        CheckConstraint(
            "target_metric IN ('revenue', 'quantity', 'order_count')",
            name="ck_ml_hist_fc_target",
        ),
        CheckConstraint(
            "horizon IN (7, 14, 30)",
            name="ck_ml_hist_fc_horizon",
        ),
        CheckConstraint(
            "cutoff_date < forecast_start_date AND forecast_start_date <= forecast_end_date",
            name="ck_ml_hist_fc_strict_cutoff_order",
        ),
        Index(
            "ix_ml_hist_fc_lookup",
            "source_namespace",
            "scope_type",
            "segment_key",
            "target_metric",
            "horizon",
            "cutoff_date",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    suite_run_id: Mapped[str] = mapped_column(String(96), nullable=False)
    slot_key: Mapped[str] = mapped_column(String(160), nullable=False)

    scope_type: Mapped[str] = mapped_column(String(24), nullable=False)
    segment_key: Mapped[str] = mapped_column(String(140), nullable=False)
    category: Mapped[str | None] = mapped_column(String(120), nullable=True)
    product_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    location_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    target_metric: Mapped[str] = mapped_column(String(24), nullable=False)
    unit_code: Mapped[str] = mapped_column(String(24), nullable=False)
    currency: Mapped[str] = mapped_column(String(16), nullable=False, default="VND")
    horizon: Mapped[int] = mapped_column(Integer, nullable=False)
    protocol_version: Mapped[str] = mapped_column(String(64), nullable=False)
    model_id: Mapped[str] = mapped_column(String(120), nullable=False)
    model_type: Mapped[str] = mapped_column(String(48), nullable=False)
    champion_is_ml: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    snapshot_id: Mapped[str] = mapped_column(String(96), nullable=False)
    data_fingerprint: Mapped[str] = mapped_column(String(96), nullable=False)
    cutoff_date: Mapped[date] = mapped_column(Date, nullable=False)
    forecast_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    forecast_end_date: Mapped[date] = mapped_column(Date, nullable=False)
    total_predicted_value: Mapped[float] = mapped_column(Float, nullable=False)
    cv_mean_wape: Mapped[float | None] = mapped_column(Float, nullable=True)
    holdout_wape: Mapped[float | None] = mapped_column(Float, nullable=True)
    nominal_coverage: Mapped[float | None] = mapped_column(Float, nullable=True)
    empirical_coverage: Mapped[float | None] = mapped_column(Float, nullable=True)
    predictions_json: Mapped[str] = mapped_column(Text, nullable=False)

    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )


class MlRegistryEvent(Base):
    """Immutable audit log of candidate staging, promotion, rejection, rollback, and policy updates."""

    __tablename__ = "ml_registry_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('RUN_REGISTERED', 'CANDIDATE_STAGED', 'RUN_APPROVED_PROMOTED', 'RUN_REJECTED', 'SUITE_ROLLED_BACK', 'POLICY_UPDATED', 'RETRAIN_SCHEDULE_CREATED')",
            name="ck_ml_registry_events_type",
        ),
        Index("ix_ml_registry_events_ns_created", "source_namespace", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    suite_run_id: Mapped[str | None] = mapped_column(String(96), nullable=True)
    previous_active_run_id: Mapped[str | None] = mapped_column(String(96), nullable=True)
    new_active_run_id: Mapped[str | None] = mapped_column(String(96), nullable=True)
    snapshot_id: Mapped[str | None] = mapped_column(String(96), nullable=True)
    data_fingerprint: Mapped[str | None] = mapped_column(String(96), nullable=True)
    manifest_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    details_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="{}",
        server_default=sa.text("'{}'"),
    )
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


class MlMonitoringPolicy(Base):
    """Per-namespace thresholds for forecast drift, bias, minimum sample window, and retrain review."""

    __tablename__ = "ml_monitoring_policies"
    __table_args__ = (
        UniqueConstraint("source_namespace", name="uq_ml_monitoring_policies_ns"),
        CheckConstraint(
            "min_live_sample_days >= 5 AND min_live_sample_days <= 60",
            name="ck_ml_mon_pol_min_days",
        ),
        CheckConstraint(
            "degradation_wape_ratio_threshold >= 1.05 AND degradation_wape_ratio_threshold <= 5.0",
            name="ck_ml_mon_pol_wape_ratio",
        ),
        CheckConstraint(
            "degradation_wape_delta_threshold >= 0.01 AND degradation_wape_delta_threshold <= 1.0",
            name="ck_ml_mon_pol_wape_delta",
        ),
        CheckConstraint(
            "bias_alert_pct_threshold >= 0.05 AND bias_alert_pct_threshold <= 1.0",
            name="ck_ml_mon_pol_bias_pct",
        ),
        CheckConstraint(
            "freshness_max_age_days >= 1 AND freshness_max_age_days <= 90",
            name="ck_ml_mon_pol_freshness_age",
        ),
        CheckConstraint(
            "require_human_review_on_retrain IS TRUE",
            name="ck_ml_mon_pol_require_review",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    min_live_sample_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=7,
        server_default=sa.text("7"),
    )
    degradation_wape_ratio_threshold: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=1.35,
        server_default=sa.text("1.35"),
    )
    degradation_wape_delta_threshold: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.05,
        server_default=sa.text("0.05"),
    )
    bias_alert_pct_threshold: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.20,
        server_default=sa.text("0.20"),
    )
    freshness_max_age_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=3,
        server_default=sa.text("3"),
    )
    require_human_review_on_retrain: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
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
