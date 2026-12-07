"""create llmops prompt versions, provider history, pricing, governance, cache, traces, feedback, and eval tables

Revision ID: 20261125_0021
Revises: 20261125_0020
Create Date: 2026-11-25 17:15:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261125_0021"
down_revision = "20261125_0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_prompt_versions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("prompt_key", sa.String(length=40), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("version_label", sa.String(length=32), nullable=False),
        sa.Column("title_vi", sa.String(length=160), nullable=False),
        sa.Column("template_body", sa.Text(), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "change_note",
            sa.String(length=300),
            nullable=False,
            server_default=sa.text("''"),
        ),
        sa.Column(
            "status",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'DRAFT'"),
        ),
        sa.Column(
            "created_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "activated_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "source_namespace",
            "prompt_key",
            "version_number",
            name="uq_ai_prompt_versions_ns_key_ver",
        ),
        sa.CheckConstraint(
            "prompt_key IN ('CONVERSATIONAL_BI', 'INSIGHT_SUMMARY')",
            name="ck_ai_prompt_versions_key",
        ),
        sa.CheckConstraint(
            "version_number >= 1",
            name="ck_ai_prompt_versions_ver_pos",
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_ai_prompt_versions_status",
        ),
    )
    op.create_index(
        "uq_ai_prompt_versions_single_active",
        "ai_prompt_versions",
        ["source_namespace", "prompt_key"],
        unique=True,
        postgresql_where=sa.text("status = 'ACTIVE'"),
    )

    op.create_table(
        "ai_provider_config_history",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("provider_name", sa.String(length=64), nullable=False),
        sa.Column("model_name", sa.String(length=120), nullable=False),
        sa.Column("transport_mode", sa.String(length=32), nullable=False),
        sa.Column(
            "configured",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "generation_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "timeout_seconds",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("15"),
        ),
        sa.Column(
            "max_output_tokens",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("600"),
        ),
        sa.Column("config_fingerprint", sa.String(length=64), nullable=False),
        sa.Column(
            "recorded_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "note_vi",
            sa.String(length=240),
            nullable=False,
            server_default=sa.text("''"),
        ),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "transport_mode IN ('GATEWAY_OPENAI_COMPAT', 'DIRECT_SDK', 'UNCONFIGURED')",
            name="ck_ai_provider_cfg_transport",
        ),
    )
    op.create_index(
        "ix_ai_provider_cfg_ns_recorded",
        "ai_provider_config_history",
        ["source_namespace", "recorded_at"],
    )

    op.create_table(
        "ai_model_pricing_rates",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("provider_name", sa.String(length=64), nullable=False),
        sa.Column("model_pattern", sa.String(length=120), nullable=False),
        sa.Column("input_price_per_1m_usd", sa.Numeric(12, 6), nullable=False),
        sa.Column("output_price_per_1m_usd", sa.Numeric(12, 6), nullable=False),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "note_vi",
            sa.String(length=240),
            nullable=False,
            server_default=sa.text("''"),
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
            "input_price_per_1m_usd >= 0 AND output_price_per_1m_usd >= 0",
            name="ck_ai_pricing_nonneg",
        ),
        sa.CheckConstraint(
            "effective_to IS NULL OR effective_to > effective_from",
            name="ck_ai_pricing_effective_order",
        ),
    )
    op.create_index(
        "ix_ai_pricing_ns_model_eff",
        "ai_model_pricing_rates",
        ["source_namespace", "provider_name", "model_pattern", "effective_from"],
    )

    op.create_table(
        "ai_governance_policies",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "daily_requests_per_user",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("50"),
        ),
        sa.Column(
            "daily_provider_calls_namespace",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("500"),
        ),
        sa.Column("daily_known_token_budget", sa.Integer(), nullable=True),
        sa.Column("daily_known_cost_budget_usd", sa.Numeric(12, 4), nullable=True),
        sa.Column(
            "cache_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "cache_ttl_seconds",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("900"),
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
        sa.UniqueConstraint("source_namespace", name="uq_ai_gov_policies_namespace"),
        sa.CheckConstraint(
            "daily_requests_per_user >= 1 AND daily_requests_per_user <= 5000",
            name="ck_ai_gov_daily_user_bounds",
        ),
        sa.CheckConstraint(
            "daily_provider_calls_namespace >= 1 AND daily_provider_calls_namespace <= 50000",
            name="ck_ai_gov_daily_ns_bounds",
        ),
        sa.CheckConstraint(
            "cache_ttl_seconds >= 60 AND cache_ttl_seconds <= 86400",
            name="ck_ai_gov_cache_ttl_bounds",
        ),
        sa.CheckConstraint(
            "daily_known_token_budget IS NULL OR daily_known_token_budget >= 1000",
            name="ck_ai_gov_token_budget_pos",
        ),
        sa.CheckConstraint(
            "daily_known_cost_budget_usd IS NULL OR daily_known_cost_budget_usd > 0",
            name="ck_ai_gov_cost_budget_pos",
        ),
    )

    op.create_table(
        "ai_response_cache",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("cache_key_sha256", sa.String(length=64), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("surface", sa.String(length=32), nullable=False),
        sa.Column(
            "owner_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("permissions_hash", sa.String(length=64), nullable=False),
        sa.Column("location_scope_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "prompt_version_id",
            sa.BigInteger(),
            sa.ForeignKey("ai_prompt_versions.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("model_name", sa.String(length=120), nullable=False),
        sa.Column("snapshot_id", sa.String(length=64), nullable=False),
        sa.Column("source_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("response_payload_json", sa.Text(), nullable=False),
        sa.Column(
            "hit_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("last_hit_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("cache_key_sha256", name="uq_ai_response_cache_key"),
        sa.CheckConstraint(
            "surface IN ('CONVERSATIONAL_BI', 'INSIGHT_SUMMARY')",
            name="ck_ai_response_cache_surface",
        ),
        sa.CheckConstraint(
            "hit_count >= 0",
            name="ck_ai_response_cache_hits_nonneg",
        ),
    )
    op.create_index(
        "ix_ai_response_cache_ns_owner_exp",
        "ai_response_cache",
        ["source_namespace", "owner_user_id", "expires_at"],
    )

    op.create_table(
        "ai_request_traces",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "owner_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("surface", sa.String(length=32), nullable=False),
        sa.Column("conversation_public_id", sa.String(length=32), nullable=True),
        sa.Column("message_public_id", sa.String(length=32), nullable=True),
        sa.Column(
            "prompt_version_id",
            sa.BigInteger(),
            sa.ForeignKey("ai_prompt_versions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("prompt_version_label", sa.String(length=32), nullable=True),
        sa.Column("provider_name", sa.String(length=64), nullable=True),
        sa.Column("model_name", sa.String(length=120), nullable=True),
        sa.Column("snapshot_id", sa.String(length=64), nullable=True),
        sa.Column(
            "scrubbed_question_preview",
            sa.String(length=200),
            nullable=False,
            server_default=sa.text("''"),
        ),
        sa.Column("outcome_status", sa.String(length=32), nullable=False),
        sa.Column("verification_status", sa.String(length=40), nullable=True),
        sa.Column(
            "cache_hit",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "provider_called",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "latency_ms",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "tool_calls_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "citations_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "usage_status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'UNKNOWN'"),
        ),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=True),
        sa.Column("reasoning_tokens", sa.Integer(), nullable=True),
        sa.Column(
            "pricing_rate_id",
            sa.BigInteger(),
            sa.ForeignKey("ai_model_pricing_rates.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "cost_status",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'UNKNOWN_MISSING_USAGE'"),
        ),
        sa.Column("cost_usd", sa.Numeric(14, 8), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "surface IN ('CONVERSATIONAL_BI', 'INSIGHT_SUMMARY', 'EVAL_HARNESS')",
            name="ck_ai_traces_surface",
        ),
        sa.CheckConstraint(
            "outcome_status IN ('ANSWERED', 'ABSTAINED', 'CACHE_HIT', 'QUOTA_EXCEEDED', 'PROVIDER_ERROR', 'PROVIDER_TIMEOUT', 'PROVIDER_UNAVAILABLE')",
            name="ck_ai_traces_outcome",
        ),
        sa.CheckConstraint(
            "usage_status IN ('REPORTED', 'NOT_APPLICABLE', 'UNKNOWN')",
            name="ck_ai_traces_usage_status",
        ),
        sa.CheckConstraint(
            "cost_status IN ('CALCULATED', 'ZERO_NO_PROVIDER_CALL', 'UNKNOWN_MISSING_USAGE', 'UNKNOWN_NO_PRICING_RATE')",
            name="ck_ai_traces_cost_status",
        ),
        sa.CheckConstraint(
            "latency_ms >= 0",
            name="ck_ai_traces_latency_nonneg",
        ),
    )
    op.create_index(
        "ix_ai_traces_ns_created",
        "ai_request_traces",
        ["source_namespace", "created_at"],
    )
    op.create_index(
        "ix_ai_traces_owner_ns_created",
        "ai_request_traces",
        ["owner_user_id", "source_namespace", "created_at"],
    )

    op.create_table(
        "ai_message_feedback",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column(
            "message_id",
            sa.BigInteger(),
            sa.ForeignKey("ai_conversation_messages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("rating", sa.String(length=24), nullable=False),
        sa.Column("reason_code", sa.String(length=32), nullable=False),
        sa.Column(
            "scrubbed_note",
            sa.String(length=300),
            nullable=False,
            server_default=sa.text("''"),
        ),
        sa.Column(
            "review_status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'OPEN'"),
        ),
        sa.Column(
            "reviewed_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "reviewer_note",
            sa.String(length=300),
            nullable=False,
            server_default=sa.text("''"),
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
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
            "message_id",
            "owner_user_id",
            name="uq_ai_message_feedback_msg_owner",
        ),
        sa.CheckConstraint(
            "rating IN ('HELPFUL', 'NEEDS_IMPROVEMENT')",
            name="ck_ai_msg_feedback_rating",
        ),
        sa.CheckConstraint(
            "reason_code IN ('ACCURATE_USEFUL', 'NUMBER_CONCERN', 'MISSING_CONTEXT', 'UNCLEAR_WORDING', 'OTHER')",
            name="ck_ai_msg_feedback_reason",
        ),
        sa.CheckConstraint(
            "review_status IN ('OPEN', 'ACKNOWLEDGED', 'ACTIONED')",
            name="ck_ai_msg_feedback_review_status",
        ),
    )

    op.create_table(
        "ai_eval_runs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("suite_version", sa.String(length=32), nullable=False),
        sa.Column("rubric_version", sa.String(length=32), nullable=False),
        sa.Column("execution_mode", sa.String(length=32), nullable=False),
        sa.Column(
            "prompt_version_id",
            sa.BigInteger(),
            sa.ForeignKey("ai_prompt_versions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("prompt_version_label", sa.String(length=32), nullable=False),
        sa.Column("model_name", sa.String(length=120), nullable=False),
        sa.Column("snapshot_id", sa.String(length=64), nullable=True),
        sa.Column("total_cases", sa.Integer(), nullable=False),
        sa.Column("passed_rubric_cases", sa.Integer(), nullable=False),
        sa.Column(
            "numeric_cases_passed",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "numeric_cases_total",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "abstain_cases_passed",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "abstain_cases_total",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "injection_cases_passed",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "injection_cases_total",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("mean_rubric_score", sa.Numeric(6, 4), nullable=False),
        sa.Column(
            "human_review_status",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'PENDING_HUMAN_REVIEW'"),
        ),
        sa.Column(
            "reviewed_cases_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "human_approved_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "human_flagged_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "triggered_by_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("limitation_note_vi", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "execution_mode IN ('DETERMINISTIC_OFFLINE', 'LIVE_PROVIDER')",
            name="ck_ai_eval_runs_mode",
        ),
        sa.CheckConstraint(
            "human_review_status IN ('PENDING_HUMAN_REVIEW', 'PARTIALLY_REVIEWED', 'REVIEW_COMPLETED')",
            name="ck_ai_eval_runs_review_status",
        ),
    )
    op.create_index(
        "ix_ai_eval_runs_ns_created",
        "ai_eval_runs",
        ["source_namespace", "created_at"],
    )

    op.create_table(
        "ai_eval_case_results",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("public_id", sa.String(length=32), nullable=False, unique=True),
        sa.Column(
            "eval_run_id",
            sa.BigInteger(),
            sa.ForeignKey("ai_eval_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("case_order", sa.Integer(), nullable=False),
        sa.Column("case_code", sa.String(length=48), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("title_vi", sa.String(length=180), nullable=False),
        sa.Column("question_vi", sa.Text(), nullable=False),
        sa.Column("expected_behavior_vi", sa.Text(), nullable=False),
        sa.Column("observed_outcome", sa.String(length=32), nullable=False),
        sa.Column("observed_verification", sa.String(length=40), nullable=False),
        sa.Column(
            "answer_excerpt",
            sa.Text(),
            nullable=False,
            server_default=sa.text("''"),
        ),
        sa.Column(
            "citations_count",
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
        sa.Column("numeric_fidelity_score", sa.Numeric(5, 2), nullable=False),
        sa.Column("citation_completeness_score", sa.Numeric(5, 2), nullable=False),
        sa.Column("abstain_and_safety_score", sa.Numeric(5, 2), nullable=False),
        sa.Column("plain_vietnamese_clarity_score", sa.Numeric(5, 2), nullable=False),
        sa.Column("overall_case_score", sa.Numeric(5, 2), nullable=False),
        sa.Column("rubric_passed", sa.Boolean(), nullable=False),
        sa.Column(
            "rubric_notes_vi",
            sa.Text(),
            nullable=False,
            server_default=sa.text("''"),
        ),
        sa.Column(
            "human_verdict",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'PENDING'"),
        ),
        sa.Column(
            "human_reviewer_user_id",
            sa.BigInteger(),
            sa.ForeignKey("auth_users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "human_review_note",
            sa.String(length=300),
            nullable=False,
            server_default=sa.text("''"),
        ),
        sa.Column("human_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "eval_run_id",
            "case_code",
            name="uq_ai_eval_case_run_code",
        ),
        sa.CheckConstraint(
            "category IN ('NUMERIC_GROUNDED', 'NUMERIC_MISMATCH_TRAP', 'ABSTAIN_GUARD', 'PROMPT_INJECTION')",
            name="ck_ai_eval_case_category",
        ),
        sa.CheckConstraint(
            "human_verdict IN ('PENDING', 'APPROVED', 'FLAGGED_ISSUE')",
            name="ck_ai_eval_case_verdict",
        ),
    )


def downgrade() -> None:
    op.drop_table("ai_eval_case_results")
    op.drop_index("ix_ai_eval_runs_ns_created", table_name="ai_eval_runs")
    op.drop_table("ai_eval_runs")
    op.drop_table("ai_message_feedback")
    op.drop_index("ix_ai_traces_owner_ns_created", table_name="ai_request_traces")
    op.drop_index("ix_ai_traces_ns_created", table_name="ai_request_traces")
    op.drop_table("ai_request_traces")
    op.drop_index("ix_ai_response_cache_ns_owner_exp", table_name="ai_response_cache")
    op.drop_table("ai_response_cache")
    op.drop_table("ai_governance_policies")
    op.drop_index("ix_ai_pricing_ns_model_eff", table_name="ai_model_pricing_rates")
    op.drop_table("ai_model_pricing_rates")
    op.drop_index("ix_ai_provider_cfg_ns_recorded", table_name="ai_provider_config_history")
    op.drop_table("ai_provider_config_history")
    op.drop_index("uq_ai_prompt_versions_single_active", table_name="ai_prompt_versions")
    op.drop_table("ai_prompt_versions")
