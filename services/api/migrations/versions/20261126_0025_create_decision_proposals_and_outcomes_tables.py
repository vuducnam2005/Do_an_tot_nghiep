"""create decision proposals, immutable versions, audit trail, and observational outcome evaluations tables

Revision ID: 20261126_0025
Revises: 20261126_0024
Create Date: 2026-11-26 05:05:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261126_0025"
down_revision = "20261126_0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "decision_proposals",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("proposal_code", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("proposal_type", sa.String(length=40), nullable=False),
        sa.Column(
            "status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'DRAFT'"),
        ),
        sa.Column(
            "execution_mode",
            sa.String(length=40),
            nullable=False,
            server_default=sa.text("'MANUAL_TASK_EXECUTION'"),
        ),
        sa.Column(
            "scope_mode",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'ALL_LOCATIONS'"),
        ),
        sa.Column("location_public_id", sa.String(length=40), nullable=True),
        sa.Column("category", sa.String(length=120), nullable=True),
        sa.Column("external_product_id", sa.String(length=128), nullable=True),
        sa.Column("source_alert_target_key", sa.String(length=160), nullable=True),
        sa.Column(
            "linked_scenario_id",
            sa.BigInteger(),
            sa.ForeignKey("what_if_scenarios.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("linked_scenario_version", sa.Integer(), nullable=True),
        sa.Column(
            "linked_target_id",
            sa.BigInteger(),
            sa.ForeignKey("business_targets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "linked_task_id",
            sa.BigInteger(),
            sa.ForeignKey("alert_operational_tasks.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "current_version",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
        sa.Column("pinned_snapshot_id", sa.String(length=64), nullable=True),
        sa.Column("pinned_source_fingerprint", sa.String(length=128), nullable=True),
        sa.Column(
            "proposer_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "assignee_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "decided_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_reason", sa.String(length=500), nullable=True),
        sa.Column("approval_idempotency_key", sa.String(length=96), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("action_executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "action_executed_by_user_id",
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
            "proposal_code",
            name="uq_decision_proposals_ns_code",
        ),
        sa.CheckConstraint(
            "proposal_type IN ('PRICE_ADJUSTMENT', 'ASSORTMENT_FOCUS', 'TARGET_PACING_RECOVERY', 'DATA_HYGIENE_ACTION', 'STOCK_REPLENISHMENT_ADVISORY', 'PROMOTION_CAMPAIGN_ADVISORY')",
            name="ck_decision_proposals_type",
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'SUPERSEDED', 'CANCELLED')",
            name="ck_decision_proposals_status",
        ),
        sa.CheckConstraint(
            "execution_mode IN ('MANUAL_TASK_EXECUTION', 'DRAFT_ONLY_UNSUPPORTED_DOMAIN')",
            name="ck_decision_proposals_exec_mode",
        ),
        sa.CheckConstraint(
            "scope_mode IN ('ALL_LOCATIONS', 'SCOPED')",
            name="ck_decision_proposals_scope_mode",
        ),
        sa.CheckConstraint(
            "current_version >= 1",
            name="ck_decision_proposals_version_pos",
        ),
    )
    op.create_index(
        "ix_decision_proposals_ns_status",
        "decision_proposals",
        ["source_namespace", "status", "updated_at"],
    )
    op.create_index(
        "ix_decision_proposals_ns_loc",
        "decision_proposals",
        ["source_namespace", "location_public_id"],
    )
    op.create_index(
        "ix_decision_proposals_ns_snap",
        "decision_proposals",
        ["source_namespace", "pinned_snapshot_id"],
    )

    op.create_table(
        "decision_proposal_versions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "proposal_id",
            sa.BigInteger(),
            sa.ForeignKey("decision_proposals.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("scope_filters_json", sa.Text(), nullable=False),
        sa.Column("evidence_bundle_json", sa.Text(), nullable=False),
        sa.Column("ranking_score_json", sa.Text(), nullable=False),
        sa.Column("action_plan_json", sa.Text(), nullable=False),
        sa.Column("pinned_snapshot_id", sa.String(length=64), nullable=True),
        sa.Column("pinned_source_fingerprint", sa.String(length=128), nullable=True),
        sa.Column("change_note", sa.String(length=300), nullable=True),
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
            "proposal_id",
            "version_number",
            name="uq_decision_proposal_version_num",
        ),
        sa.CheckConstraint(
            "version_number >= 1",
            name="ck_decision_proposal_versions_num_pos",
        ),
    )
    op.create_index(
        "ix_decision_proposal_versions_proposal",
        "decision_proposal_versions",
        ["proposal_id", "version_number"],
    )

    op.create_table(
        "decision_audit_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "proposal_id",
            sa.BigInteger(),
            sa.ForeignKey("decision_proposals.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("proposal_version_number", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column(
            "actor_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("idempotency_key", sa.String(length=96), nullable=True),
        sa.Column("previous_status", sa.String(length=24), nullable=True),
        sa.Column("new_status", sa.String(length=24), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column(
            "metadata_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_decision_audit_events_proposal",
        "decision_audit_events",
        ["proposal_id", "created_at"],
    )

    op.create_table(
        "decision_outcome_evaluations",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "proposal_id",
            sa.BigInteger(),
            sa.ForeignKey("decision_proposals.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("proposal_version_number", sa.Integer(), nullable=False),
        sa.Column("execution_status", sa.String(length=32), nullable=False),
        sa.Column("adherence_pct", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("window_days", sa.Integer(), nullable=False),
        sa.Column("baseline_start_date", sa.Date(), nullable=False),
        sa.Column("baseline_end_date", sa.Date(), nullable=False),
        sa.Column("outcome_start_date", sa.Date(), nullable=False),
        sa.Column("outcome_end_date", sa.Date(), nullable=False),
        sa.Column("evaluation_status", sa.String(length=32), nullable=False),
        sa.Column("evaluated_snapshot_id", sa.String(length=64), nullable=True),
        sa.Column("metrics_before_json", sa.Text(), nullable=False),
        sa.Column("metrics_after_json", sa.Text(), nullable=False),
        sa.Column("delta_summary_json", sa.Text(), nullable=False),
        sa.Column(
            "attribution_type",
            sa.String(length=40),
            nullable=False,
            server_default=sa.text("'OBSERVATIONAL_BEFORE_AFTER_ONLY'"),
        ),
        sa.Column(
            "causal_design_status",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'DEFERRED_TO_CAUSAL_64'"),
        ),
        sa.Column(
            "confounders_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
        sa.Column("outcome_verdict", sa.String(length=32), nullable=False),
        sa.Column("feedback_summary", sa.String(length=800), nullable=True),
        sa.Column("lessons_learned", sa.String(length=800), nullable=True),
        sa.Column(
            "evaluated_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "evaluated_at",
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
            "proposal_id",
            name="uq_decision_outcome_evaluations_proposal",
        ),
        sa.CheckConstraint(
            "execution_status IN ('NOT_STARTED', 'PARTIALLY_EXECUTED', 'EXECUTED_AS_PLANNED', 'DEVIATED', 'CANCELLED')",
            name="ck_decision_outcome_exec_status",
        ),
        sa.CheckConstraint(
            "adherence_pct >= 0 AND adherence_pct <= 100",
            name="ck_decision_outcome_adherence_bounds",
        ),
        sa.CheckConstraint(
            "window_days IN (7, 14, 30)",
            name="ck_decision_outcome_window_days",
        ),
        sa.CheckConstraint(
            "baseline_end_date >= baseline_start_date AND outcome_start_date > baseline_end_date AND outcome_end_date >= outcome_start_date",
            name="ck_decision_outcome_non_overlapping_windows",
        ),
        sa.CheckConstraint(
            "evaluation_status IN ('AWAITING_OUTCOME_WINDOW', 'PARTIAL_WINDOW_OBSERVED', 'OBSERVATIONAL_READY', 'INSUFFICIENT_EVIDENCE')",
            name="ck_decision_outcome_eval_status",
        ),
        sa.CheckConstraint(
            "attribution_type = 'OBSERVATIONAL_BEFORE_AFTER_ONLY'",
            name="ck_decision_outcome_non_causal",
        ),
        sa.CheckConstraint(
            "outcome_verdict IN ('POSITIVE_OBSERVED', 'NEUTRAL_OR_MIXED', 'NEGATIVE_OBSERVED', 'PENDING_OBSERVATION', 'INCONCLUSIVE')",
            name="ck_decision_outcome_verdict",
        ),
    )
    op.create_index(
        "ix_decision_outcome_ns_snap",
        "decision_outcome_evaluations",
        ["source_namespace", "evaluated_snapshot_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_decision_outcome_ns_snap", table_name="decision_outcome_evaluations")
    op.drop_table("decision_outcome_evaluations")
    op.drop_index("ix_decision_audit_events_proposal", table_name="decision_audit_events")
    op.drop_table("decision_audit_events")
    op.drop_index(
        "ix_decision_proposal_versions_proposal",
        table_name="decision_proposal_versions",
    )
    op.drop_table("decision_proposal_versions")
    op.drop_index("ix_decision_proposals_ns_snap", table_name="decision_proposals")
    op.drop_index("ix_decision_proposals_ns_loc", table_name="decision_proposals")
    op.drop_index("ix_decision_proposals_ns_status", table_name="decision_proposals")
    op.drop_table("decision_proposals")
