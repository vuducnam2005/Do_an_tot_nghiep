"""Add business_health_snapshots table and expand ai_request_traces.surface check constraint (V5-P5).

Revision ID: 20261216_0047
Revises: 20261215_0046
Create Date: 2026-12-14 09:30:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261216_0047"
down_revision = "20261215_0046"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "business_health_snapshots",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "location_id",
            sa.BigInteger(),
            sa.ForeignKey("org_locations.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("scope_key", sa.String(length=64), nullable=False),
        sa.Column("as_of_date", sa.Date(), nullable=False),
        sa.Column("window_days", sa.Integer(), nullable=False),
        sa.Column(
            "formula_version",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'health-v1.0'"),
        ),
        sa.Column("overall_score", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("health_grade", sa.String(length=24), nullable=False),
        sa.Column("pillars_json", sa.Text(), nullable=False),
        sa.Column(
            "red_flags_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("snapshot_id", sa.String(length=128), nullable=False),
        sa.Column(
            "computed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "source_namespace",
            "scope_key",
            "as_of_date",
            "window_days",
            name="uq_bhs_ns_scope_date_window",
        ),
        sa.CheckConstraint(
            "window_days IN (7, 30, 90)",
            name="ck_bhs_window_days",
        ),
        sa.CheckConstraint(
            "overall_score >= 0 AND overall_score <= 100",
            name="ck_bhs_overall_score_bounds",
        ),
        sa.CheckConstraint(
            "health_grade IN ('EXCELLENT', 'GOOD', 'WATCH', 'CRITICAL')",
            name="ck_bhs_health_grade",
        ),
        sa.CheckConstraint(
            "red_flags_count >= 0",
            name="ck_bhs_red_flags_nonneg",
        ),
    )
    op.create_index(
        "ix_bhs_ns_scope_date",
        "business_health_snapshots",
        ["source_namespace", "scope_key", "as_of_date"],
    )

    op.drop_constraint("ck_ai_traces_surface", "ai_request_traces", type_="check")
    op.create_check_constraint(
        "ck_ai_traces_surface",
        "ai_request_traces",
        "surface IN ('CONVERSATIONAL_BI', 'INSIGHT_SUMMARY', 'EVAL_HARNESS', 'REPORT_TREND_AI', 'BUSINESS_HEALTH_AI', 'CONTEXTUAL_PAGE_AI')",
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE ai_request_traces SET surface = 'INSIGHT_SUMMARY' "
            "WHERE surface IN ('REPORT_TREND_AI', 'BUSINESS_HEALTH_AI', 'CONTEXTUAL_PAGE_AI')"
        )
    )
    op.drop_constraint("ck_ai_traces_surface", "ai_request_traces", type_="check")
    op.create_check_constraint(
        "ck_ai_traces_surface",
        "ai_request_traces",
        "surface IN ('CONVERSATIONAL_BI', 'INSIGHT_SUMMARY', 'EVAL_HARNESS')",
    )

    op.drop_index("ix_bhs_ns_scope_date", table_name="business_health_snapshots")
    op.drop_table("business_health_snapshots")
