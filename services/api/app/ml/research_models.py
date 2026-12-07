"""Normalized 3NF PostgreSQL ORM models for Advanced Forecasting Research & Reconciliation (FORECAST-65)."""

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


class MlHierarchyReconciliationRun(Base):
    """Header record for a multi-level hierarchical forecast reconciliation run (F17-10)."""

    __tablename__ = "ml_hierarchy_reconciliation_runs"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "run_code",
            name="uq_ml_hier_rec_runs_ns_code",
        ),
        CheckConstraint(
            "hierarchy_kind IN ('CATALOG_TOTAL_CATEGORY_PRODUCT', 'STORE_TOTAL_LOCATION', 'FULL_TOTAL_CATEGORY_STORE_PRODUCT')",
            name="ck_ml_hier_rec_runs_kind",
        ),
        CheckConstraint(
            "target_metric IN ('revenue', 'quantity', 'order_count')",
            name="ck_ml_hier_rec_runs_target",
        ),
        CheckConstraint(
            "horizon IN (7, 14, 30)",
            name="ck_ml_hier_rec_runs_horizon",
        ),
        CheckConstraint(
            "validation_status IN ('VALIDATED', 'NOT_VALIDATED')",
            name="ck_ml_hier_rec_runs_val_status",
        ),
        CheckConstraint(
            "selected_method IN ('BOTTOM_UP', 'TOP_DOWN_PROPORTIONS', 'MINT_WLS_VARIANCE', 'UNRECONCILED_BASE', 'NOT_APPLICABLE')",
            name="ck_ml_hier_rec_runs_method",
        ),
        CheckConstraint(
            "post_reconciliation_max_gap >= 0.0 AND post_reconciliation_max_gap <= 0.001",
            name="ck_ml_hier_rec_runs_coherent_gap",
        ),
        CheckConstraint(
            "non_negative_verified IS TRUE",
            name="ck_ml_hier_rec_runs_non_negative",
        ),
        Index(
            "ix_ml_hier_rec_runs_lookup",
            "source_namespace",
            "target_metric",
            "horizon",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    run_code: Mapped[str] = mapped_column(String(96), nullable=False)
    hierarchy_kind: Mapped[str] = mapped_column(String(48), nullable=False)
    target_metric: Mapped[str] = mapped_column(String(24), nullable=False)
    unit_code: Mapped[str] = mapped_column(String(24), nullable=False)
    currency: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="VND",
        server_default=sa.text("'VND'"),
    )
    horizon: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_id: Mapped[str] = mapped_column(String(96), nullable=False)
    data_fingerprint: Mapped[str] = mapped_column(String(96), nullable=False)
    data_classification: Mapped[str] = mapped_column(String(48), nullable=False)
    cutoff_date: Mapped[date] = mapped_column(Date, nullable=False)
    forecast_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    forecast_end_date: Mapped[date] = mapped_column(Date, nullable=False)

    validation_status: Mapped[str] = mapped_column(String(24), nullable=False)
    selected_method: Mapped[str] = mapped_column(String(32), nullable=False)
    total_nodes_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ready_nodes_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cold_start_nodes_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unmapped_channel_share: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    pre_reconciliation_max_gap: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    post_reconciliation_max_gap: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    non_negative_verified: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
    )

    val_base_wape: Mapped[float | None] = mapped_column(Float, nullable=True)
    val_bottom_up_wape: Mapped[float | None] = mapped_column(Float, nullable=True)
    val_top_down_wape: Mapped[float | None] = mapped_column(Float, nullable=True)
    val_mint_wls_wape: Mapped[float | None] = mapped_column(Float, nullable=True)
    test_base_wape: Mapped[float | None] = mapped_column(Float, nullable=True)
    test_reconciled_wape: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes_vi: Mapped[str] = mapped_column(Text, nullable=False, default="")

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


class MlHierarchyReconciliationNode(Base):
    """Per-node base vs reconciled forecast values across total-category-store-SKU levels."""

    __tablename__ = "ml_hierarchy_reconciliation_nodes"
    __table_args__ = (
        UniqueConstraint(
            "reconciliation_run_id",
            "node_key",
            name="uq_ml_hier_rec_nodes_run_key",
        ),
        CheckConstraint(
            "hierarchy_level IN ('TOTAL', 'CATEGORY', 'STORE', 'PRODUCT', 'CATEGORY_STORE', 'STORE_PRODUCT')",
            name="ck_ml_hier_rec_nodes_level",
        ),
        CheckConstraint(
            "reconciled_forecast_total >= 0.0",
            name="ck_ml_hier_rec_nodes_nonneg",
        ),
        Index(
            "ix_ml_hier_rec_nodes_run_level",
            "reconciliation_run_id",
            "hierarchy_level",
        ),
        Index(
            "ix_ml_hier_rec_nodes_loc",
            "reconciliation_run_id",
            "location_id",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    reconciliation_run_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("ml_hierarchy_reconciliation_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    hierarchy_level: Mapped[str] = mapped_column(String(24), nullable=False)
    node_key: Mapped[str] = mapped_column(String(180), nullable=False)
    parent_node_key: Mapped[str | None] = mapped_column(String(180), nullable=True)
    display_label_vi: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str | None] = mapped_column(String(120), nullable=True)
    location_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    product_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    readiness_status: Mapped[str] = mapped_column(String(32), nullable=False)
    base_method: Mapped[str] = mapped_column(String(48), nullable=False)
    historical_share: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    base_forecast_total: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    reconciled_forecast_total: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    adjustment_delta: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    val_base_mae: Mapped[float | None] = mapped_column(Float, nullable=True)
    val_reconciled_mae: Mapped[float | None] = mapped_column(Float, nullable=True)
    step_reconciled_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="[]",
        server_default=sa.text("'[]'"),
    )


class MlAdvancedExperimentRun(Base):
    """Separated advanced forecasting research experiment run (F17-11)."""

    __tablename__ = "ml_advanced_experiment_runs"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "experiment_code",
            name="uq_ml_adv_exp_runs_ns_code",
        ),
        CheckConstraint(
            "track_code IN ('QUANTILE_PROBABILISTIC', 'INTERMITTENT_SPARSE', 'COLD_START_SHORT_HISTORY', 'VALIDATION_WEIGHTED_ENSEMBLE')",
            name="ck_ml_adv_exp_runs_track",
        ),
        CheckConstraint(
            "scope_type IN ('overall', 'category', 'product', 'location')",
            name="ck_ml_adv_exp_runs_scope",
        ),
        CheckConstraint(
            "target_metric IN ('revenue', 'quantity', 'order_count')",
            name="ck_ml_adv_exp_runs_target",
        ),
        CheckConstraint(
            "horizon IN (7, 14, 30)",
            name="ck_ml_adv_exp_runs_horizon",
        ),
        CheckConstraint(
            "validation_status IN ('VALIDATED', 'NOT_VALIDATED')",
            name="ck_ml_adv_exp_runs_val_status",
        ),
        CheckConstraint(
            "quantile_crossing_before_count >= 0 AND quantile_crossing_after_count = 0",
            name="ck_ml_adv_exp_runs_no_crossing",
        ),
        Index(
            "ix_ml_adv_exp_runs_lookup",
            "source_namespace",
            "track_code",
            "target_metric",
            "horizon",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    experiment_code: Mapped[str] = mapped_column(String(96), nullable=False)
    track_code: Mapped[str] = mapped_column(String(40), nullable=False)
    scope_type: Mapped[str] = mapped_column(String(24), nullable=False)
    segment_key: Mapped[str] = mapped_column(String(140), nullable=False)
    location_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    target_metric: Mapped[str] = mapped_column(String(24), nullable=False)
    unit_code: Mapped[str] = mapped_column(String(24), nullable=False)
    horizon: Mapped[int] = mapped_column(Integer, nullable=False)

    snapshot_id: Mapped[str] = mapped_column(String(96), nullable=False)
    data_fingerprint: Mapped[str] = mapped_column(String(96), nullable=False)
    data_classification: Mapped[str] = mapped_column(String(48), nullable=False)

    validation_status: Mapped[str] = mapped_column(String(24), nullable=False)
    availability_policy_code: Mapped[str] = mapped_column(String(64), nullable=False)
    evaluated_series_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    abstained_series_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    primary_loss_name: Mapped[str] = mapped_column(String(48), nullable=False)
    selected_champion_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    champion_is_baseline: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=sa.text("true"),
    )
    quantile_crossing_before_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    quantile_crossing_after_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=sa.text("0"),
    )
    nominal_coverage: Mapped[float | None] = mapped_column(Float, nullable=True)
    empirical_coverage: Mapped[float | None] = mapped_column(Float, nullable=True)
    summary_note_vi: Mapped[str] = mapped_column(Text, nullable=False, default="")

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


class MlAdvancedExperimentCandidate(Base):
    """Candidate benchmark row inside a separated advanced forecasting experiment."""

    __tablename__ = "ml_advanced_experiment_candidates"
    __table_args__ = (
        UniqueConstraint(
            "experiment_run_id",
            "candidate_code",
            name="uq_ml_adv_exp_cands_run_code",
        ),
        CheckConstraint(
            "candidate_family IN ('baseline', 'intermittent_specialized', 'probabilistic_ml', 'ml', 'ensemble', 'cold_start_prior')",
            name="ck_ml_adv_exp_cands_family",
        ),
        Index("ix_ml_adv_exp_cands_run", "experiment_run_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    experiment_run_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("ml_advanced_experiment_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    candidate_code: Mapped[str] = mapped_column(String(64), nullable=False)
    display_label_vi: Mapped[str] = mapped_column(String(180), nullable=False)
    candidate_family: Mapped[str] = mapped_column(String(32), nullable=False)
    is_validation_champion: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    val_primary_loss: Mapped[float | None] = mapped_column(Float, nullable=True)
    test_primary_loss: Mapped[float | None] = mapped_column(Float, nullable=True)
    val_mae: Mapped[float | None] = mapped_column(Float, nullable=True)
    test_mae: Mapped[float | None] = mapped_column(Float, nullable=True)
    test_rmse: Mapped[float | None] = mapped_column(Float, nullable=True)
    test_wape: Mapped[float | None] = mapped_column(Float, nullable=True)
    pinball_q10: Mapped[float | None] = mapped_column(Float, nullable=True)
    pinball_q50: Mapped[float | None] = mapped_column(Float, nullable=True)
    pinball_q90: Mapped[float | None] = mapped_column(Float, nullable=True)
    interval_width_mean: Mapped[float | None] = mapped_column(Float, nullable=True)
    empirical_coverage: Mapped[float | None] = mapped_column(Float, nullable=True)
    ensemble_weight: Mapped[float | None] = mapped_column(Float, nullable=True)
    forecast_sample_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="[]",
        server_default=sa.text("'[]'"),
    )


class MlFeatureAttributionRun(Base):
    """Non-causal predictive feature attribution snapshot for a forecast scope/horizon (F17-12)."""

    __tablename__ = "ml_feature_attribution_runs"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "attribution_code",
            name="uq_ml_feat_attr_runs_ns_code",
        ),
        CheckConstraint(
            "scope_type IN ('overall', 'category', 'product', 'location')",
            name="ck_ml_feat_attr_runs_scope",
        ),
        CheckConstraint(
            "target_metric IN ('revenue', 'quantity', 'order_count')",
            name="ck_ml_feat_attr_runs_target",
        ),
        CheckConstraint(
            "horizon IN (7, 14, 30)",
            name="ck_ml_feat_attr_runs_horizon",
        ),
        CheckConstraint(
            "validation_status IN ('VALIDATED', 'NOT_VALIDATED')",
            name="ck_ml_feat_attr_runs_val_status",
        ),
        CheckConstraint(
            "is_causal_claim IS FALSE",
            name="ck_ml_feat_attr_runs_non_causal",
        ),
        Index(
            "ix_ml_feat_attr_runs_lookup",
            "source_namespace",
            "scope_type",
            "segment_key",
            "target_metric",
            "horizon",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    attribution_code: Mapped[str] = mapped_column(String(96), nullable=False)
    scope_type: Mapped[str] = mapped_column(String(24), nullable=False)
    segment_key: Mapped[str] = mapped_column(String(140), nullable=False)
    location_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    target_metric: Mapped[str] = mapped_column(String(24), nullable=False)
    horizon: Mapped[int] = mapped_column(Integer, nullable=False)

    snapshot_id: Mapped[str] = mapped_column(String(96), nullable=False)
    data_fingerprint: Mapped[str] = mapped_column(String(96), nullable=False)
    evaluated_model_type: Mapped[str] = mapped_column(String(48), nullable=False)
    attribution_method: Mapped[str] = mapped_column(String(64), nullable=False)
    shap_toolchain_status: Mapped[str] = mapped_column(String(64), nullable=False)
    validation_status: Mapped[str] = mapped_column(String(24), nullable=False)
    is_causal_claim: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=sa.text("false"),
    )
    disclaimer_vi: Mapped[str] = mapped_column(Text, nullable=False)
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


class MlFeatureAttributionItem(Base):
    """Per-feature predictive sensitivity / permutation importance row."""

    __tablename__ = "ml_feature_attribution_items"
    __table_args__ = (
        UniqueConstraint(
            "attribution_run_id",
            "feature_name",
            name="uq_ml_feat_attr_items_run_feat",
        ),
        CheckConstraint(
            "importance_share_pct >= 0.0 AND importance_share_pct <= 100.0001",
            name="ck_ml_feat_attr_items_share",
        ),
        Index("ix_ml_feat_attr_items_run_rank", "attribution_run_id", "rank_order"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    attribution_run_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("ml_feature_attribution_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    rank_order: Mapped[int] = mapped_column(Integer, nullable=False)
    feature_name: Mapped[str] = mapped_column(String(64), nullable=False)
    feature_label_vi: Mapped[str] = mapped_column(String(200), nullable=False)
    feature_group: Mapped[str] = mapped_column(String(48), nullable=False)
    mean_mae_impact: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    std_mae_impact: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    standardized_linear_effect: Mapped[float | None] = mapped_column(Float, nullable=True)
    importance_share_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    direction_hint: Mapped[str] = mapped_column(String(24), nullable=False, default="NEUTRAL")


class MlSegmentBiasRun(Base):
    """Header for segment-level forecast accuracy and signed bias monitoring (F17-12)."""

    __tablename__ = "ml_segment_bias_runs"
    __table_args__ = (
        UniqueConstraint(
            "source_namespace",
            "monitor_code",
            name="uq_ml_seg_bias_runs_ns_code",
        ),
        CheckConstraint(
            "target_metric IN ('revenue', 'quantity', 'order_count')",
            name="ck_ml_seg_bias_runs_target",
        ),
        CheckConstraint(
            "horizon IN (7, 14, 30)",
            name="ck_ml_seg_bias_runs_horizon",
        ),
        Index(
            "ix_ml_seg_bias_runs_lookup",
            "source_namespace",
            "target_metric",
            "horizon",
            "created_at",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    public_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    source_namespace: Mapped[str] = mapped_column(String(64), nullable=False)
    monitor_code: Mapped[str] = mapped_column(String(96), nullable=False)
    target_metric: Mapped[str] = mapped_column(String(24), nullable=False)
    unit_code: Mapped[str] = mapped_column(String(24), nullable=False)
    horizon: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_id: Mapped[str] = mapped_column(String(96), nullable=False)
    data_fingerprint: Mapped[str] = mapped_column(String(96), nullable=False)
    bias_alert_threshold_pct: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.10,
        server_default=sa.text("0.10"),
    )
    flagged_segments_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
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


class MlSegmentBiasRow(Base):
    """Normalized segment bias & error row across category, location, regime, day_type, and step."""

    __tablename__ = "ml_segment_bias_rows"
    __table_args__ = (
        UniqueConstraint(
            "bias_run_id",
            "segment_dimension",
            "segment_key",
            name="uq_ml_seg_bias_rows_dim_key",
        ),
        CheckConstraint(
            "segment_dimension IN ('category', 'location', 'demand_regime', 'day_type', 'horizon_step')",
            name="ck_ml_seg_bias_rows_dim",
        ),
        CheckConstraint(
            "validation_status IN ('VALIDATED', 'NOT_VALIDATED')",
            name="ck_ml_seg_bias_rows_val_status",
        ),
        CheckConstraint(
            "bias_status IN ('BALANCED', 'OVERFORECAST_TENDENCY', 'UNDERFORECAST_TENDENCY', 'NOT_VALIDATED')",
            name="ck_ml_seg_bias_rows_bias_status",
        ),
        Index("ix_ml_seg_bias_rows_run_dim", "bias_run_id", "segment_dimension"),
        Index("ix_ml_seg_bias_rows_loc", "bias_run_id", "location_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    bias_run_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("ml_segment_bias_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    segment_dimension: Mapped[str] = mapped_column(String(32), nullable=False)
    segment_key: Mapped[str] = mapped_column(String(140), nullable=False)
    segment_label_vi: Mapped[str] = mapped_column(String(200), nullable=False)
    location_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sample_cells: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    validation_status: Mapped[str] = mapped_column(String(24), nullable=False)
    champion_method: Mapped[str | None] = mapped_column(String(64), nullable=True)
    mae: Mapped[float | None] = mapped_column(Float, nullable=True)
    rmse: Mapped[float | None] = mapped_column(Float, nullable=True)
    wape: Mapped[float | None] = mapped_column(Float, nullable=True)
    mean_signed_error: Mapped[float | None] = mapped_column(Float, nullable=True)
    signed_bias_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    overforecast_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    empirical_coverage: Mapped[float | None] = mapped_column(Float, nullable=True)
    bias_status: Mapped[str] = mapped_column(String(32), nullable=False)
