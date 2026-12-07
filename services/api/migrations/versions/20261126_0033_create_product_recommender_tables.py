"""Create normalized 3NF product recommender policy, merchandising rules, feedback, and offline temporal evaluation tables (RECOMMEND-63).

Revision ID: 20261126_0033
Revises: 20261126_0032
Create Date: 2026-11-26 19:00:00+07:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261126_0033"
down_revision = "20261126_0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "recommender_policies",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "min_pair_support_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("3"),
        ),
        sa.Column(
            "min_confidence",
            sa.Numeric(precision=6, scale=4),
            nullable=False,
            server_default=sa.text("0.0500"),
        ),
        sa.Column(
            "min_lift",
            sa.Numeric(precision=8, scale=4),
            nullable=False,
            server_default=sa.text("1.0500"),
        ),
        sa.Column(
            "upsell_min_price_ratio",
            sa.Numeric(precision=6, scale=2),
            nullable=False,
            server_default=sa.text("1.10"),
        ),
        sa.Column(
            "upsell_max_price_ratio",
            sa.Numeric(precision=6, scale=2),
            nullable=False,
            server_default=sa.text("2.50"),
        ),
        sa.Column(
            "default_top_k",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("5"),
        ),
        sa.Column(
            "mmr_diversity_lambda",
            sa.Numeric(precision=4, scale=2),
            nullable=False,
            server_default=sa.text("0.70"),
        ),
        sa.Column(
            "exclude_out_of_stock",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "lookback_days",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("365"),
        ),
        sa.Column(
            "updated_by_user_id",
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
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("source_namespace", name="uq_recommender_policies_ns"),
        sa.CheckConstraint(
            "min_pair_support_count >= 1 AND min_pair_support_count <= 1000",
            name="ck_rec_policies_min_support_cnt",
        ),
        sa.CheckConstraint(
            "min_confidence > 0 AND min_confidence <= 1",
            name="ck_rec_policies_min_conf",
        ),
        sa.CheckConstraint(
            "min_lift >= 0.1 AND min_lift <= 100",
            name="ck_rec_policies_min_lift",
        ),
        sa.CheckConstraint(
            "upsell_min_price_ratio > 1.00 AND upsell_max_price_ratio >= upsell_min_price_ratio AND upsell_max_price_ratio <= 10.00",
            name="ck_rec_policies_upsell_ratios",
        ),
        sa.CheckConstraint(
            "default_top_k >= 1 AND default_top_k <= 20",
            name="ck_rec_policies_top_k",
        ),
        sa.CheckConstraint(
            "mmr_diversity_lambda >= 0 AND mmr_diversity_lambda <= 1",
            name="ck_rec_policies_mmr_lambda",
        ),
        sa.CheckConstraint(
            "lookback_days >= 30 AND lookback_days <= 730",
            name="ck_rec_policies_lookback",
        ),
    )

    op.create_table(
        "recommender_merchandising_rules",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "anchor_product_id",
            sa.BigInteger(),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "target_product_id",
            sa.BigInteger(),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("rule_type", sa.String(length=24), nullable=False),
        sa.Column(
            "status",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'ACTIVE'"),
        ),
        sa.Column("reason_note", sa.String(length=300), nullable=True),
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
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "source_namespace",
            "anchor_product_id",
            "target_product_id",
            name="uq_rec_merch_rules_ns_pair",
        ),
        sa.CheckConstraint(
            "anchor_product_id <> target_product_id",
            name="ck_rec_merch_rules_distinct_products",
        ),
        sa.CheckConstraint(
            "rule_type IN ('BLOCK_PAIR', 'BOOST_PAIR')",
            name="ck_rec_merch_rules_type",
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'DISABLED')",
            name="ck_rec_merch_rules_status",
        ),
    )
    op.create_index(
        "ix_rec_merch_rules_ns_status",
        "recommender_merchandising_rules",
        ["source_namespace", "status"],
    )

    op.create_table(
        "recommender_feedback_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "location_id",
            sa.BigInteger(),
            sa.ForeignKey("org_locations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("recommendation_mode", sa.String(length=32), nullable=False),
        sa.Column("anchor_external_product_id", sa.String(length=64), nullable=True),
        sa.Column("recommended_external_product_id", sa.String(length=64), nullable=False),
        sa.Column(
            "customer_id",
            sa.BigInteger(),
            sa.ForeignKey("customer_profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("verdict", sa.String(length=24), nullable=False),
        sa.Column("reason_note", sa.String(length=400), nullable=True),
        sa.Column(
            "actor_user_id",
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
            "recommendation_mode IN ('BASKET_CROSS_SELL', 'BASKET_UP_SELL', 'PERSONALIZED_HYBRID', 'COLD_START_FALLBACK')",
            name="ck_rec_feedback_mode",
        ),
        sa.CheckConstraint(
            "verdict IN ('HELPFUL', 'NOT_RELEVANT', 'DO_NOT_PAIR')",
            name="ck_rec_feedback_verdict",
        ),
    )
    op.create_index(
        "ix_rec_feedback_ns_created",
        "recommender_feedback_events",
        ["source_namespace", "created_at", "id"],
    )
    op.create_index(
        "ix_rec_feedback_ns_pair",
        "recommender_feedback_events",
        ["source_namespace", "anchor_external_product_id", "recommended_external_product_id"],
    )

    op.create_table(
        "recommender_eval_runs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=36), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "location_id",
            sa.BigInteger(),
            sa.ForeignKey("org_locations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("eval_scope", sa.String(length=32), nullable=False),
        sa.Column(
            "eval_protocol",
            sa.String(length=40),
            nullable=False,
            server_default=sa.text("'TEMPORAL_CHRONOLOGICAL_SPLIT_V1'"),
        ),
        sa.Column("eval_status", sa.String(length=24), nullable=False),
        sa.Column("top_k", sa.Integer(), nullable=False),
        sa.Column("cutoff_date", sa.Date(), nullable=True),
        sa.Column("train_start_date", sa.Date(), nullable=True),
        sa.Column("train_end_date", sa.Date(), nullable=True),
        sa.Column("test_start_date", sa.Date(), nullable=True),
        sa.Column("test_end_date", sa.Date(), nullable=True),
        sa.Column("train_orders_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("test_cases_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("catalog_size", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("champion_model_code", sa.String(length=48), nullable=True),
        sa.Column("metrics_summary_json", sa.Text(), nullable=False),
        sa.Column(
            "data_classification",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'DEMO_SYNTHETIC_DATA'"),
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
        sa.CheckConstraint(
            "eval_scope IN ('BASKET_ANONYMOUS_SAFE', 'CUSTOMER_PERSONALIZED')",
            name="ck_rec_eval_runs_scope",
        ),
        sa.CheckConstraint(
            "eval_protocol = 'TEMPORAL_CHRONOLOGICAL_SPLIT_V1'",
            name="ck_rec_eval_runs_protocol",
        ),
        sa.CheckConstraint(
            "eval_status IN ('READY', 'INSUFFICIENT_DATA')",
            name="ck_rec_eval_runs_status",
        ),
        sa.CheckConstraint(
            "top_k >= 1 AND top_k <= 20",
            name="ck_rec_eval_runs_top_k",
        ),
        sa.CheckConstraint(
            "train_orders_count >= 0 AND test_cases_count >= 0 AND catalog_size >= 0",
            name="ck_rec_eval_runs_counts_nonneg",
        ),
        sa.CheckConstraint(
            "cutoff_date IS NULL OR test_start_date IS NULL OR test_start_date > cutoff_date",
            name="ck_rec_eval_runs_no_temporal_leakage",
        ),
        sa.CheckConstraint(
            "data_classification IN ('REAL_DATA', 'DEMO_SYNTHETIC_DATA', 'EXTERNAL_RESEARCH_DATA')",
            name="ck_rec_eval_runs_classification",
        ),
    )
    op.create_index(
        "ix_rec_eval_runs_ns_created",
        "recommender_eval_runs",
        ["source_namespace", "eval_scope", "created_at", "id"],
    )


def downgrade() -> None:
    op.drop_index("ix_rec_eval_runs_ns_created", table_name="recommender_eval_runs")
    op.drop_table("recommender_eval_runs")
    op.drop_index("ix_rec_feedback_ns_pair", table_name="recommender_feedback_events")
    op.drop_index("ix_rec_feedback_ns_created", table_name="recommender_feedback_events")
    op.drop_table("recommender_feedback_events")
    op.drop_index("ix_rec_merch_rules_ns_status", table_name="recommender_merchandising_rules")
    op.drop_table("recommender_merchandising_rules")
    op.drop_table("recommender_policies")
