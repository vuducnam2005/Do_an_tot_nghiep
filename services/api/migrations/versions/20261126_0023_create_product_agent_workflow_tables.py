"""create product agent workflow runs, steps, and human-approved action proposal tables

Revision ID: 20261126_0023
Revises: 20261125_0022
Create Date: 2026-11-26 02:45:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261126_0023"
down_revision = "20261125_0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_agent_runs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "owner_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("conversation_public_id", sa.String(length=32), nullable=True),
        sa.Column("workflow_preset", sa.String(length=40), nullable=False),
        sa.Column("title_vi", sa.String(length=200), nullable=False),
        sa.Column("goal_text", sa.Text(), nullable=False),
        sa.Column(
            "scope_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
        sa.Column(
            "scope_summary_vi",
            sa.Text(),
            nullable=False,
            server_default=sa.text("''"),
        ),
        sa.Column("pinned_snapshot_id", sa.String(length=64), nullable=True),
        sa.Column(
            "status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'RUNNING'"),
        ),
        sa.Column(
            "cancel_requested",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_reason_vi", sa.String(length=300), nullable=True),
        sa.Column(
            "max_steps",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("5"),
        ),
        sa.Column(
            "used_steps",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "max_tool_calls",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("4"),
        ),
        sa.Column(
            "used_tool_calls",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "timeout_seconds",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("25"),
        ),
        sa.Column(
            "max_provider_calls",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
        sa.Column(
            "used_provider_calls",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "final_summary_text",
            sa.Text(),
            nullable=False,
            server_default=sa.text("''"),
        ),
        sa.Column(
            "verification_status",
            sa.String(length=40),
            nullable=False,
            server_default=sa.text("'NOT_APPLICABLE'"),
        ),
        sa.Column(
            "citations_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
        sa.Column(
            "document_citations_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
        sa.Column("numeric_verification_json", sa.Text(), nullable=True),
        sa.Column(
            "usage_status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'NOT_APPLICABLE'"),
        ),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=True),
        sa.Column(
            "cost_status",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'ZERO_NO_PROVIDER_CALL'"),
        ),
        sa.Column("cost_usd", sa.Numeric(14, 8), nullable=True),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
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
        sa.CheckConstraint(
            "workflow_preset IN ('COMPREHENSIVE_DIAGNOSIS', 'FORECAST_AND_DRIFT_AUDIT', 'QUALITY_AND_REPORT_PACK', 'CUSTOM_BOUNDED_GOAL')",
            name="ck_ai_agent_runs_preset",
        ),
        sa.CheckConstraint(
            "status IN ('RUNNING', 'AWAITING_APPROVAL', 'COMPLETED', 'CANCELLED', 'TIMED_OUT', 'BUDGET_EXCEEDED', 'FAILED', 'ABSTAINED')",
            name="ck_ai_agent_runs_status",
        ),
        sa.CheckConstraint(
            "max_steps >= 1 AND max_steps <= 6 AND used_steps >= 0 AND max_tool_calls >= 1 AND max_tool_calls <= 6 AND used_tool_calls >= 0",
            name="ck_ai_agent_runs_budgets",
        ),
        sa.CheckConstraint(
            "timeout_seconds >= 1 AND timeout_seconds <= 60 AND max_provider_calls >= 0 AND max_provider_calls <= 2 AND used_provider_calls >= 0",
            name="ck_ai_agent_runs_limits",
        ),
    )
    op.create_index(
        "ix_ai_agent_runs_owner_ns_created",
        "ai_agent_runs",
        ["owner_user_id", "source_namespace", "created_at"],
    )

    op.create_table(
        "ai_agent_run_steps",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "run_id",
            sa.BigInteger(),
            sa.ForeignKey("ai_agent_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("step_order", sa.Integer(), nullable=False),
        sa.Column("specialist_role", sa.String(length=40), nullable=False),
        sa.Column("step_type", sa.String(length=24), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("tool_id", sa.String(length=64), nullable=True),
        sa.Column(
            "input_summary_vi",
            sa.String(length=320),
            nullable=False,
            server_default=sa.text("''"),
        ),
        sa.Column(
            "output_summary_vi",
            sa.String(length=400),
            nullable=False,
            server_default=sa.text("''"),
        ),
        sa.Column("handoff_from_role", sa.String(length=40), nullable=True),
        sa.Column("handoff_to_role", sa.String(length=40), nullable=True),
        sa.Column("handoff_payload_json", sa.Text(), nullable=True),
        sa.Column(
            "facts_emitted_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "latency_ms",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "run_id",
            "step_order",
            name="uq_ai_agent_steps_run_order",
        ),
        sa.CheckConstraint(
            "step_order >= 1 AND facts_emitted_count >= 0 AND latency_ms >= 0",
            name="ck_ai_agent_steps_nonneg",
        ),
        sa.CheckConstraint(
            "specialist_role IN ('PLANNER_COORDINATOR', 'ANALYTICS_AGENT', 'FORECAST_MONITORING_AGENT', 'DATA_QUALITY_AGENT', 'KNOWLEDGE_RAG_AGENT', 'REPORT_ACTION_AGENT')",
            name="ck_ai_agent_steps_role",
        ),
        sa.CheckConstraint(
            "step_type IN ('PLAN', 'READ_TOOL', 'HANDOFF', 'SYNTHESIS_VERIFY', 'ACTION_PROPOSAL')",
            name="ck_ai_agent_steps_type",
        ),
        sa.CheckConstraint(
            "status IN ('SUCCEEDED', 'SKIPPED', 'ACCESS_DENIED', 'CANCELLED', 'TIMED_OUT', 'BUDGET_EXCEEDED', 'FAILED')",
            name="ck_ai_agent_steps_status",
        ),
    )

    op.create_table(
        "ai_agent_action_proposals",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "run_id",
            sa.BigInteger(),
            sa.ForeignKey("ai_agent_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "owner_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("action_type", sa.String(length=36), nullable=False),
        sa.Column("target_module", sa.String(length=36), nullable=False),
        sa.Column(
            "status",
            sa.String(length=28),
            nullable=False,
            server_default=sa.text("'PENDING_APPROVAL'"),
        ),
        sa.Column("idempotency_key", sa.String(length=64), nullable=False),
        sa.Column("required_permission", sa.String(length=64), nullable=False),
        sa.Column("location_id", sa.String(length=40), nullable=True),
        sa.Column("pinned_snapshot_id", sa.String(length=64), nullable=True),
        sa.Column("title_vi", sa.String(length=200), nullable=False),
        sa.Column("preview_summary_vi", sa.Text(), nullable=False),
        sa.Column(
            "action_payload_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
        sa.Column("blocked_reason_vi", sa.Text(), nullable=True),
        sa.Column("executed_resource_type", sa.String(length=48), nullable=True),
        sa.Column("executed_resource_id", sa.String(length=48), nullable=True),
        sa.Column("executed_deep_link", sa.String(length=160), nullable=True),
        sa.Column(
            "decided_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "decision_note",
            sa.String(length=300),
            nullable=False,
            server_default=sa.text("''"),
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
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
            "run_id",
            "idempotency_key",
            name="uq_ai_agent_action_run_idem",
        ),
        sa.CheckConstraint(
            "action_type IN ('CREATE_OPERATIONAL_TASK', 'SAVE_REPORT_TEMPLATE', 'UNSUPPORTED_FUTURE_DOMAIN')",
            name="ck_ai_agent_action_type",
        ),
        sa.CheckConstraint(
            "status IN ('PENDING_APPROVAL', 'APPROVED_EXECUTED', 'REJECTED', 'EXPIRED_OR_CANCELLED', 'BLOCKED_UNSUPPORTED')",
            name="ck_ai_agent_action_status",
        ),
    )
    op.create_index(
        "ix_ai_agent_actions_ns_owner_status",
        "ai_agent_action_proposals",
        ["source_namespace", "owner_user_id", "status"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_ai_agent_actions_ns_owner_status",
        table_name="ai_agent_action_proposals",
    )
    op.drop_table("ai_agent_action_proposals")
    op.drop_table("ai_agent_run_steps")
    op.drop_index(
        "ix_ai_agent_runs_owner_ns_created",
        table_name="ai_agent_runs",
    )
    op.drop_table("ai_agent_runs")
