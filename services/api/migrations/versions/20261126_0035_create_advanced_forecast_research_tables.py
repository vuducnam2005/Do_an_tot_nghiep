"""Create normalized 3NF advanced forecast research, reconciliation, attribution, and segment bias tables (FORECAST-65).

Revision ID: 20261126_0035
Revises: 20261126_0034
Create Date: 2026-11-26 21:45:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261126_0035"
down_revision = "20261126_0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ml_hierarchy_reconciliation_runs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("run_code", sa.String(length=96), nullable=False),
        sa.Column("hierarchy_kind", sa.String(length=48), nullable=False),
        sa.Column("target_metric", sa.String(length=24), nullable=False),
        sa.Column("unit_code", sa.String(length=24), nullable=False),
        sa.Column(
            "currency",
            sa.String(length=16),
            server_default=sa.text("'VND'"),
            nullable=False,
        ),
        sa.Column("horizon", sa.Integer(), nullable=False),
        sa.Column("snapshot_id", sa.String(length=96), nullable=False),
        sa.Column("data_fingerprint", sa.String(length=96), nullable=False),
        sa.Column("data_classification", sa.String(length=48), nullable=False),
        sa.Column("cutoff_date", sa.Date(), nullable=False),
        sa.Column("forecast_start_date", sa.Date(), nullable=False),
        sa.Column("forecast_end_date", sa.Date(), nullable=False),
        sa.Column("validation_status", sa.String(length=24), nullable=False),
        sa.Column("selected_method", sa.String(length=32), nullable=False),
        sa.Column("total_nodes_count", sa.Integer(), nullable=False),
        sa.Column("ready_nodes_count", sa.Integer(), nullable=False),
        sa.Column("cold_start_nodes_count", sa.Integer(), nullable=False),
        sa.Column("unmapped_channel_share", sa.Float(), nullable=False),
        sa.Column("pre_reconciliation_max_gap", sa.Float(), nullable=False),
        sa.Column("post_reconciliation_max_gap", sa.Float(), nullable=False),
        sa.Column(
            "non_negative_verified",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column("val_base_wape", sa.Float(), nullable=True),
        sa.Column("val_bottom_up_wape", sa.Float(), nullable=True),
        sa.Column("val_top_down_wape", sa.Float(), nullable=True),
        sa.Column("val_mint_wls_wape", sa.Float(), nullable=True),
        sa.Column("test_base_wape", sa.Float(), nullable=True),
        sa.Column("test_reconciled_wape", sa.Float(), nullable=True),
        sa.Column("notes_vi", sa.Text(), nullable=False),
        sa.Column("created_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "hierarchy_kind IN ('CATALOG_TOTAL_CATEGORY_PRODUCT', 'STORE_TOTAL_LOCATION', 'FULL_TOTAL_CATEGORY_STORE_PRODUCT')",
            name="ck_ml_hier_rec_runs_kind",
        ),
        sa.CheckConstraint(
            "target_metric IN ('revenue', 'quantity', 'order_count')",
            name="ck_ml_hier_rec_runs_target",
        ),
        sa.CheckConstraint(
            "horizon IN (7, 14, 30)",
            name="ck_ml_hier_rec_runs_horizon",
        ),
        sa.CheckConstraint(
            "validation_status IN ('VALIDATED', 'NOT_VALIDATED')",
            name="ck_ml_hier_rec_runs_val_status",
        ),
        sa.CheckConstraint(
            "selected_method IN ('BOTTOM_UP', 'TOP_DOWN_PROPORTIONS', 'MINT_WLS_VARIANCE', 'UNRECONCILED_BASE', 'NOT_APPLICABLE')",
            name="ck_ml_hier_rec_runs_method",
        ),
        sa.CheckConstraint(
            "post_reconciliation_max_gap >= 0.0 AND post_reconciliation_max_gap <= 0.001",
            name="ck_ml_hier_rec_runs_coherent_gap",
        ),
        sa.CheckConstraint(
            "non_negative_verified IS TRUE",
            name="ck_ml_hier_rec_runs_non_negative",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["auth_users.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint(
            "source_namespace",
            "run_code",
            name="uq_ml_hier_rec_runs_ns_code",
        ),
    )
    op.create_index(
        "ix_ml_hier_rec_runs_lookup",
        "ml_hierarchy_reconciliation_runs",
        ["source_namespace", "target_metric", "horizon", "created_at"],
        unique=False,
    )

    op.create_table(
        "ml_hierarchy_reconciliation_nodes",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("reconciliation_run_id", sa.BigInteger(), nullable=False),
        sa.Column("hierarchy_level", sa.String(length=24), nullable=False),
        sa.Column("node_key", sa.String(length=180), nullable=False),
        sa.Column("parent_node_key", sa.String(length=180), nullable=True),
        sa.Column("display_label_vi", sa.String(length=200), nullable=False),
        sa.Column("category", sa.String(length=120), nullable=True),
        sa.Column("location_id", sa.String(length=64), nullable=True),
        sa.Column("product_id", sa.String(length=120), nullable=True),
        sa.Column("readiness_status", sa.String(length=32), nullable=False),
        sa.Column("base_method", sa.String(length=48), nullable=False),
        sa.Column("historical_share", sa.Float(), nullable=False),
        sa.Column("base_forecast_total", sa.Float(), nullable=False),
        sa.Column("reconciled_forecast_total", sa.Float(), nullable=False),
        sa.Column("adjustment_delta", sa.Float(), nullable=False),
        sa.Column("val_base_mae", sa.Float(), nullable=True),
        sa.Column("val_reconciled_mae", sa.Float(), nullable=True),
        sa.Column(
            "step_reconciled_json",
            sa.Text(),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "hierarchy_level IN ('TOTAL', 'CATEGORY', 'STORE', 'PRODUCT', 'CATEGORY_STORE', 'STORE_PRODUCT')",
            name="ck_ml_hier_rec_nodes_level",
        ),
        sa.CheckConstraint(
            "reconciled_forecast_total >= 0.0",
            name="ck_ml_hier_rec_nodes_nonneg",
        ),
        sa.ForeignKeyConstraint(
            ["reconciliation_run_id"],
            ["ml_hierarchy_reconciliation_runs.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "reconciliation_run_id",
            "node_key",
            name="uq_ml_hier_rec_nodes_run_key",
        ),
    )
    op.create_index(
        "ix_ml_hier_rec_nodes_run_level",
        "ml_hierarchy_reconciliation_nodes",
        ["reconciliation_run_id", "hierarchy_level"],
        unique=False,
    )
    op.create_index(
        "ix_ml_hier_rec_nodes_loc",
        "ml_hierarchy_reconciliation_nodes",
        ["reconciliation_run_id", "location_id"],
        unique=False,
    )

    op.create_table(
        "ml_advanced_experiment_runs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("experiment_code", sa.String(length=96), nullable=False),
        sa.Column("track_code", sa.String(length=40), nullable=False),
        sa.Column("scope_type", sa.String(length=24), nullable=False),
        sa.Column("segment_key", sa.String(length=140), nullable=False),
        sa.Column("location_id", sa.String(length=64), nullable=True),
        sa.Column("target_metric", sa.String(length=24), nullable=False),
        sa.Column("unit_code", sa.String(length=24), nullable=False),
        sa.Column("horizon", sa.Integer(), nullable=False),
        sa.Column("snapshot_id", sa.String(length=96), nullable=False),
        sa.Column("data_fingerprint", sa.String(length=96), nullable=False),
        sa.Column("data_classification", sa.String(length=48), nullable=False),
        sa.Column("validation_status", sa.String(length=24), nullable=False),
        sa.Column("availability_policy_code", sa.String(length=64), nullable=False),
        sa.Column("evaluated_series_count", sa.Integer(), nullable=False),
        sa.Column("abstained_series_count", sa.Integer(), nullable=False),
        sa.Column("primary_loss_name", sa.String(length=48), nullable=False),
        sa.Column("selected_champion_model", sa.String(length=64), nullable=True),
        sa.Column(
            "champion_is_baseline",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "quantile_crossing_before_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "quantile_crossing_after_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("nominal_coverage", sa.Float(), nullable=True),
        sa.Column("empirical_coverage", sa.Float(), nullable=True),
        sa.Column("summary_note_vi", sa.Text(), nullable=False),
        sa.Column("created_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "track_code IN ('QUANTILE_PROBABILISTIC', 'INTERMITTENT_SPARSE', 'COLD_START_SHORT_HISTORY', 'VALIDATION_WEIGHTED_ENSEMBLE')",
            name="ck_ml_adv_exp_runs_track",
        ),
        sa.CheckConstraint(
            "scope_type IN ('overall', 'category', 'product', 'location')",
            name="ck_ml_adv_exp_runs_scope",
        ),
        sa.CheckConstraint(
            "target_metric IN ('revenue', 'quantity', 'order_count')",
            name="ck_ml_adv_exp_runs_target",
        ),
        sa.CheckConstraint(
            "horizon IN (7, 14, 30)",
            name="ck_ml_adv_exp_runs_horizon",
        ),
        sa.CheckConstraint(
            "validation_status IN ('VALIDATED', 'NOT_VALIDATED')",
            name="ck_ml_adv_exp_runs_val_status",
        ),
        sa.CheckConstraint(
            "quantile_crossing_before_count >= 0 AND quantile_crossing_after_count = 0",
            name="ck_ml_adv_exp_runs_no_crossing",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["auth_users.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint(
            "source_namespace",
            "experiment_code",
            name="uq_ml_adv_exp_runs_ns_code",
        ),
    )
    op.create_index(
        "ix_ml_adv_exp_runs_lookup",
        "ml_advanced_experiment_runs",
        ["source_namespace", "track_code", "target_metric", "horizon", "created_at"],
        unique=False,
    )

    op.create_table(
        "ml_advanced_experiment_candidates",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("experiment_run_id", sa.BigInteger(), nullable=False),
        sa.Column("candidate_code", sa.String(length=64), nullable=False),
        sa.Column("display_label_vi", sa.String(length=180), nullable=False),
        sa.Column("candidate_family", sa.String(length=32), nullable=False),
        sa.Column(
            "is_validation_champion",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("val_primary_loss", sa.Float(), nullable=True),
        sa.Column("test_primary_loss", sa.Float(), nullable=True),
        sa.Column("val_mae", sa.Float(), nullable=True),
        sa.Column("test_mae", sa.Float(), nullable=True),
        sa.Column("test_rmse", sa.Float(), nullable=True),
        sa.Column("test_wape", sa.Float(), nullable=True),
        sa.Column("pinball_q10", sa.Float(), nullable=True),
        sa.Column("pinball_q50", sa.Float(), nullable=True),
        sa.Column("pinball_q90", sa.Float(), nullable=True),
        sa.Column("interval_width_mean", sa.Float(), nullable=True),
        sa.Column("empirical_coverage", sa.Float(), nullable=True),
        sa.Column("ensemble_weight", sa.Float(), nullable=True),
        sa.Column(
            "forecast_sample_json",
            sa.Text(),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "candidate_family IN ('baseline', 'intermittent_specialized', 'probabilistic_ml', 'ml', 'ensemble', 'cold_start_prior')",
            name="ck_ml_adv_exp_cands_family",
        ),
        sa.ForeignKeyConstraint(
            ["experiment_run_id"],
            ["ml_advanced_experiment_runs.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "experiment_run_id",
            "candidate_code",
            name="uq_ml_adv_exp_cands_run_code",
        ),
    )
    op.create_index(
        "ix_ml_adv_exp_cands_run",
        "ml_advanced_experiment_candidates",
        ["experiment_run_id"],
        unique=False,
    )

    op.create_table(
        "ml_feature_attribution_runs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("attribution_code", sa.String(length=96), nullable=False),
        sa.Column("scope_type", sa.String(length=24), nullable=False),
        sa.Column("segment_key", sa.String(length=140), nullable=False),
        sa.Column("location_id", sa.String(length=64), nullable=True),
        sa.Column("target_metric", sa.String(length=24), nullable=False),
        sa.Column("horizon", sa.Integer(), nullable=False),
        sa.Column("snapshot_id", sa.String(length=96), nullable=False),
        sa.Column("data_fingerprint", sa.String(length=96), nullable=False),
        sa.Column("evaluated_model_type", sa.String(length=48), nullable=False),
        sa.Column("attribution_method", sa.String(length=64), nullable=False),
        sa.Column("shap_toolchain_status", sa.String(length=64), nullable=False),
        sa.Column("validation_status", sa.String(length=24), nullable=False),
        sa.Column(
            "is_causal_claim",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("disclaimer_vi", sa.Text(), nullable=False),
        sa.Column("created_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "scope_type IN ('overall', 'category', 'product', 'location')",
            name="ck_ml_feat_attr_runs_scope",
        ),
        sa.CheckConstraint(
            "target_metric IN ('revenue', 'quantity', 'order_count')",
            name="ck_ml_feat_attr_runs_target",
        ),
        sa.CheckConstraint(
            "horizon IN (7, 14, 30)",
            name="ck_ml_feat_attr_runs_horizon",
        ),
        sa.CheckConstraint(
            "validation_status IN ('VALIDATED', 'NOT_VALIDATED')",
            name="ck_ml_feat_attr_runs_val_status",
        ),
        sa.CheckConstraint(
            "is_causal_claim IS FALSE",
            name="ck_ml_feat_attr_runs_non_causal",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["auth_users.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint(
            "source_namespace",
            "attribution_code",
            name="uq_ml_feat_attr_runs_ns_code",
        ),
    )
    op.create_index(
        "ix_ml_feat_attr_runs_lookup",
        "ml_feature_attribution_runs",
        [
            "source_namespace",
            "scope_type",
            "segment_key",
            "target_metric",
            "horizon",
            "created_at",
        ],
        unique=False,
    )

    op.create_table(
        "ml_feature_attribution_items",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("attribution_run_id", sa.BigInteger(), nullable=False),
        sa.Column("rank_order", sa.Integer(), nullable=False),
        sa.Column("feature_name", sa.String(length=64), nullable=False),
        sa.Column("feature_label_vi", sa.String(length=200), nullable=False),
        sa.Column("feature_group", sa.String(length=48), nullable=False),
        sa.Column("mean_mae_impact", sa.Float(), nullable=False),
        sa.Column("std_mae_impact", sa.Float(), nullable=False),
        sa.Column("standardized_linear_effect", sa.Float(), nullable=True),
        sa.Column("importance_share_pct", sa.Float(), nullable=False),
        sa.Column("direction_hint", sa.String(length=24), nullable=False),
        sa.CheckConstraint(
            "importance_share_pct >= 0.0 AND importance_share_pct <= 100.0001",
            name="ck_ml_feat_attr_items_share",
        ),
        sa.ForeignKeyConstraint(
            ["attribution_run_id"],
            ["ml_feature_attribution_runs.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "attribution_run_id",
            "feature_name",
            name="uq_ml_feat_attr_items_run_feat",
        ),
    )
    op.create_index(
        "ix_ml_feat_attr_items_run_rank",
        "ml_feature_attribution_items",
        ["attribution_run_id", "rank_order"],
        unique=False,
    )

    op.create_table(
        "ml_segment_bias_runs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("monitor_code", sa.String(length=96), nullable=False),
        sa.Column("target_metric", sa.String(length=24), nullable=False),
        sa.Column("unit_code", sa.String(length=24), nullable=False),
        sa.Column("horizon", sa.Integer(), nullable=False),
        sa.Column("snapshot_id", sa.String(length=96), nullable=False),
        sa.Column("data_fingerprint", sa.String(length=96), nullable=False),
        sa.Column(
            "bias_alert_threshold_pct",
            sa.Float(),
            server_default=sa.text("0.10"),
            nullable=False,
        ),
        sa.Column("flagged_segments_count", sa.Integer(), nullable=False),
        sa.Column("created_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "target_metric IN ('revenue', 'quantity', 'order_count')",
            name="ck_ml_seg_bias_runs_target",
        ),
        sa.CheckConstraint(
            "horizon IN (7, 14, 30)",
            name="ck_ml_seg_bias_runs_horizon",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["auth_users.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint(
            "source_namespace",
            "monitor_code",
            name="uq_ml_seg_bias_runs_ns_code",
        ),
    )
    op.create_index(
        "ix_ml_seg_bias_runs_lookup",
        "ml_segment_bias_runs",
        ["source_namespace", "target_metric", "horizon", "created_at"],
        unique=False,
    )

    op.create_table(
        "ml_segment_bias_rows",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("bias_run_id", sa.BigInteger(), nullable=False),
        sa.Column("segment_dimension", sa.String(length=32), nullable=False),
        sa.Column("segment_key", sa.String(length=140), nullable=False),
        sa.Column("segment_label_vi", sa.String(length=200), nullable=False),
        sa.Column("location_id", sa.String(length=64), nullable=True),
        sa.Column("sample_cells", sa.Integer(), nullable=False),
        sa.Column("validation_status", sa.String(length=24), nullable=False),
        sa.Column("champion_method", sa.String(length=64), nullable=True),
        sa.Column("mae", sa.Float(), nullable=True),
        sa.Column("rmse", sa.Float(), nullable=True),
        sa.Column("wape", sa.Float(), nullable=True),
        sa.Column("mean_signed_error", sa.Float(), nullable=True),
        sa.Column("signed_bias_pct", sa.Float(), nullable=True),
        sa.Column("overforecast_ratio", sa.Float(), nullable=True),
        sa.Column("empirical_coverage", sa.Float(), nullable=True),
        sa.Column("bias_status", sa.String(length=32), nullable=False),
        sa.CheckConstraint(
            "segment_dimension IN ('category', 'location', 'demand_regime', 'day_type', 'horizon_step')",
            name="ck_ml_seg_bias_rows_dim",
        ),
        sa.CheckConstraint(
            "validation_status IN ('VALIDATED', 'NOT_VALIDATED')",
            name="ck_ml_seg_bias_rows_val_status",
        ),
        sa.CheckConstraint(
            "bias_status IN ('BALANCED', 'OVERFORECAST_TENDENCY', 'UNDERFORECAST_TENDENCY', 'NOT_VALIDATED')",
            name="ck_ml_seg_bias_rows_bias_status",
        ),
        sa.ForeignKeyConstraint(
            ["bias_run_id"],
            ["ml_segment_bias_runs.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "bias_run_id",
            "segment_dimension",
            "segment_key",
            name="uq_ml_seg_bias_rows_dim_key",
        ),
    )
    op.create_index(
        "ix_ml_seg_bias_rows_run_dim",
        "ml_segment_bias_rows",
        ["bias_run_id", "segment_dimension"],
        unique=False,
    )
    op.create_index(
        "ix_ml_seg_bias_rows_loc",
        "ml_segment_bias_rows",
        ["bias_run_id", "location_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_ml_seg_bias_rows_loc", table_name="ml_segment_bias_rows")
    op.drop_index("ix_ml_seg_bias_rows_run_dim", table_name="ml_segment_bias_rows")
    op.drop_table("ml_segment_bias_rows")

    op.drop_index("ix_ml_seg_bias_runs_lookup", table_name="ml_segment_bias_runs")
    op.drop_table("ml_segment_bias_runs")

    op.drop_index("ix_ml_feat_attr_items_run_rank", table_name="ml_feature_attribution_items")
    op.drop_table("ml_feature_attribution_items")

    op.drop_index("ix_ml_feat_attr_runs_lookup", table_name="ml_feature_attribution_runs")
    op.drop_table("ml_feature_attribution_runs")

    op.drop_index("ix_ml_adv_exp_cands_run", table_name="ml_advanced_experiment_candidates")
    op.drop_table("ml_advanced_experiment_candidates")

    op.drop_index("ix_ml_adv_exp_runs_lookup", table_name="ml_advanced_experiment_runs")
    op.drop_table("ml_advanced_experiment_runs")

    op.drop_index("ix_ml_hier_rec_nodes_loc", table_name="ml_hierarchy_reconciliation_nodes")
    op.drop_index(
        "ix_ml_hier_rec_nodes_run_level",
        table_name="ml_hierarchy_reconciliation_nodes",
    )
    op.drop_table("ml_hierarchy_reconciliation_nodes")

    op.drop_index("ix_ml_hier_rec_runs_lookup", table_name="ml_hierarchy_reconciliation_runs")
    op.drop_table("ml_hierarchy_reconciliation_runs")
