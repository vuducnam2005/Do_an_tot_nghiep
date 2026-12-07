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


class AnomalyCalibrationPolicy(Base):
    """Per-source-namespace calibration & false-alert budget policy for anomaly detection."""

    __tablename__ = "anomaly_calibration_policies"
    __table_args__ = (
        UniqueConstraint("source_namespace", name="uq_anomaly_cal_policy_ns"),
        CheckConstraint(
            "sensitivity_mode IN ('CONSERVATIVE', 'BALANCED', 'SENSITIVE')",
            name="ck_anomaly_cal_policy_sensitivity",
        ),
        CheckConstraint(
            "max_validation_false_alert_rate >= 0.005 AND max_validation_false_alert_rate <= 0.25",
            name="ck_anomaly_cal_policy_far",
        ),
        CheckConstraint(
            "min_history_days >= 28 AND min_history_days <= 180",
            name="ck_anomaly_cal_policy_min_days",
        ),
        CheckConstraint(
            "max_product_segments >= 5 AND max_product_segments <= 200",
            name="ck_anomaly_cal_policy_max_prod",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    sensitivity_mode: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="BALANCED",
        server_default=sa.text("'BALANCED'"),
    )
    max_validation_false_alert_rate: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.05,
        server_default=sa.text("0.05"),
    )
    min_history_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=42,
        server_default=sa.text("42"),
    )
    max_product_segments: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=30,
        server_default=sa.text("30"),
    )
    suppress_on_pipeline_outage: Mapped[bool] = mapped_column(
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


class AnomalyDetectorRun(Base):
    """Versioned anomaly detector calibration, benchmark evaluation, and scan metadata."""

    __tablename__ = "anomaly_detector_runs"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "detector_run_id",
            name="uq_anomaly_detector_runs_ns_run_id",
        ),
        CheckConstraint(
            "lifecycle_status IN ('ACTIVE', 'SUPERSEDED', 'FAILED')",
            name="ck_anomaly_detector_runs_status",
        ),
        CheckConstraint(
            "pipeline_gate_status IN ('HEALTHY', 'WARNING_DEGRADED', 'OUTAGE_OR_HALTED')",
            name="ck_anomaly_detector_runs_gate_status",
        ),
        Index(
            "ix_anomaly_detector_runs_ns_status",
            "source_namespace",
            "lifecycle_status",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    detector_run_id: Mapped[str] = mapped_column(String(96), nullable=False)
    protocol_version: Mapped[str] = mapped_column(String(48), nullable=False)
    detector_version: Mapped[str] = mapped_column(String(48), nullable=False)
    lifecycle_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="ACTIVE",
        server_default=sa.text("'ACTIVE'"),
    )
    trigger_type: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="AUTO_BOOTSTRAP",
        server_default=sa.text("'AUTO_BOOTSTRAP'"),
    )
    snapshot_id: Mapped[str] = mapped_column(String(96), nullable=False)
    gold_run_id: Mapped[str | None] = mapped_column(String(96), nullable=True)
    data_fingerprint: Mapped[str] = mapped_column(String(96), nullable=False)
    data_classification: Mapped[str] = mapped_column(String(48), nullable=False)
    currency: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="VND",
        server_default=sa.text("'VND'"),
    )
    store_period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    store_period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    champion_detector: Mapped[str] = mapped_column(String(48), nullable=False)
    baseline_detector: Mapped[str] = mapped_column(
        String(48),
        nullable=False,
        default="seasonal_mad_baseline",
        server_default=sa.text("'seasonal_mad_baseline'"),
    )
    sensitivity_mode: Mapped[str] = mapped_column(String(24), nullable=False)
    validation_threshold: Mapped[float] = mapped_column(Float, nullable=False)
    baseline_validation_threshold: Mapped[float] = mapped_column(Float, nullable=False)
    holdout_precision: Mapped[float] = mapped_column(Float, nullable=False)
    holdout_recall: Mapped[float] = mapped_column(Float, nullable=False)
    holdout_f1: Mapped[float] = mapped_column(Float, nullable=False)
    holdout_false_alert_rate: Mapped[float] = mapped_column(Float, nullable=False)
    holdout_detection_delay_days: Mapped[float] = mapped_column(Float, nullable=False)
    outage_false_drop_rate: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.0,
        server_default=sa.text("0.0"),
    )
    pipeline_gate_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="HEALTHY",
        server_default=sa.text("'HEALTHY'"),
    )
    suppressed_missing_days_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    suppressed_calendar_closed_days_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    suppressed_pipeline_drop_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    detected_events_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    benchmark_json: Mapped[str] = mapped_column(Text, nullable=False)
    gate_diagnostics_json: Mapped[str] = mapped_column(Text, nullable=False)
    artifact_rel_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    artifact_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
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


class AnomalyEvent(Base):
    """Grouped business anomaly episode persisted for filtering, dashboard markers, and human feedback."""

    __tablename__ = "anomaly_events"
    __table_args__ = (
        UniqueConstraint(
            "detector_run_pk",
            "episode_fingerprint",
            name="uq_anomaly_events_run_episode",
        ),
        CheckConstraint(
            "scope_type IN ('overall', 'category', 'product', 'location')",
            name="ck_anomaly_events_scope_type",
        ),
        CheckConstraint(
            "metric_id IN ('revenue', 'order_count', 'quantity')",
            name="ck_anomaly_events_metric_id",
        ),
        CheckConstraint(
            "direction IN ('SPIKE', 'DROP', 'MISMATCH')",
            name="ck_anomaly_events_direction",
        ),
        CheckConstraint(
            "severity IN ('HIGH', 'MEDIUM', 'LOW')",
            name="ck_anomaly_events_severity",
        ),
        CheckConstraint(
            "anomaly_kind IN ('SEASONAL_SPIKE', 'SEASONAL_DROP', 'REGIME_SHIFT_UP', 'REGIME_SHIFT_DOWN', 'MULTIVARIATE_MISMATCH')",
            name="ck_anomaly_events_kind",
        ),
        Index(
            "ix_anomaly_events_ns_scope_dates",
            "source_namespace",
            "detector_run_pk",
            "scope_type",
            "peak_date",
        ),
        Index(
            "ix_anomaly_events_ns_loc",
            "source_namespace",
            "location_public_id",
            "peak_date",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    detector_run_pk: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("anomaly_detector_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    detector_run_id: Mapped[str] = mapped_column(String(96), nullable=False)
    snapshot_id: Mapped[str] = mapped_column(String(96), nullable=False)
    episode_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    scope_type: Mapped[str] = mapped_column(String(24), nullable=False)
    segment_key: Mapped[str] = mapped_column(String(160), nullable=False)
    segment_label_vi: Mapped[str] = mapped_column(String(200), nullable=False)
    category_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    product_public_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    location_public_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    metric_id: Mapped[str] = mapped_column(String(24), nullable=False)
    unit_code: Mapped[str] = mapped_column(String(16), nullable=False)
    anomaly_kind: Mapped[str] = mapped_column(String(36), nullable=False)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    detector_method: Mapped[str] = mapped_column(String(48), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    peak_date: Mapped[date] = mapped_column(Date, nullable=False)
    duration_days: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    observed_value: Mapped[float] = mapped_column(Float, nullable=False)
    expected_value: Mapped[float] = mapped_column(Float, nullable=False)
    expected_lower: Mapped[float] = mapped_column(Float, nullable=False)
    expected_upper: Mapped[float] = mapped_column(Float, nullable=False)
    impact_delta: Mapped[float] = mapped_column(Float, nullable=False)
    cumulative_impact_delta: Mapped[float] = mapped_column(Float, nullable=False)
    impact_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    anomaly_score: Mapped[float] = mapped_column(Float, nullable=False)
    calibrated_threshold: Mapped[float] = mapped_column(Float, nullable=False)
    headline_vi: Mapped[str] = mapped_column(String(255), nullable=False)
    summary_vi: Mapped[str] = mapped_column(Text, nullable=False)
    guardrail_note_vi: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_json: Mapped[str] = mapped_column(Text, nullable=False)
    inspection_suggestions_json: Mapped[str] = mapped_column(Text, nullable=False)
    context_series_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=sa.func.now(),
    )


class AnomalyFeedbackLabel(Base):
    """Human review / feedback label keyed by durable episode_fingerprint so feedback survives rescans."""

    __tablename__ = "anomaly_feedback_labels"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "episode_fingerprint",
            name="uq_anomaly_feedback_ns_episode",
        ),
        CheckConstraint(
            "verdict IN ('CONFIRMED_ANOMALY', 'FALSE_ALARM', 'KNOWN_BUSINESS_EVENT', 'DATA_QUALITY_ISSUE')",
            name="ck_anomaly_feedback_verdict",
        ),
        Index(
            "ix_anomaly_feedback_ns_verdict",
            "source_namespace",
            "verdict",
            "updated_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    episode_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    latest_event_public_id: Mapped[str] = mapped_column(String(32), nullable=False)
    scope_type: Mapped[str] = mapped_column(String(24), nullable=False)
    location_public_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    verdict: Mapped[str] = mapped_column(String(32), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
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
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
        server_default=sa.func.now(),
    )
