"""create source registry, sync runs, integration api keys, and webhook events

Revision ID: 20261124_0010
Revises: 20261124_0009
Create Date: 2026-11-24 22:10:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20261124_0010"
down_revision = "20261124_0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "data_sources",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=300), nullable=True),
        sa.Column("connector_type", sa.String(length=32), nullable=False),
        sa.Column(
            "status",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'ACTIVE'"),
        ),
        sa.Column(
            "data_classification",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'DEMO_SYNTHETIC_DATA'"),
        ),
        sa.Column("location_id", sa.BigInteger(), nullable=True),
        sa.Column("config_json", sa.Text(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("secret_ciphertext", sa.Text(), nullable=True),
        sa.Column("secret_mask", sa.String(length=48), nullable=True),
        sa.Column(
            "secret_configured",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("cursor_value", sa.String(length=255), nullable=True),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "last_sync_status",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'NEVER_RUN'"),
        ),
        sa.Column("last_error_code", sa.String(length=64), nullable=True),
        sa.Column("last_error_message", sa.String(length=500), nullable=True),
        sa.Column(
            "total_synced_records",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("created_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column("updated_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "connector_type IN ('MANUAL_FILE', 'REST_API_READ', 'WEBHOOK_INTAKE')",
            name="ck_data_sources_connector_type",
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'PAUSED', 'ERROR', 'UNCONFIGURED')",
            name="ck_data_sources_status",
        ),
        sa.CheckConstraint(
            "last_sync_status IN ('NEVER_RUN', 'RUNNING', 'SUCCEEDED', 'FAILED')",
            name="ck_data_sources_last_sync_status",
        ),
        sa.ForeignKeyConstraint(["location_id"], ["org_locations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint("source_namespace", "name", name="uq_data_sources_ns_name"),
    )
    op.create_index(
        "ix_data_sources_ns_updated",
        "data_sources",
        ["source_namespace", "updated_at"],
    )

    op.create_table(
        "source_sync_runs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_id", sa.BigInteger(), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("trigger_type", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("cursor_before", sa.String(length=255), nullable=True),
        sa.Column("cursor_after", sa.String(length=255), nullable=True),
        sa.Column("window_start", sa.String(length=64), nullable=True),
        sa.Column("window_end", sa.String(length=64), nullable=True),
        sa.Column(
            "records_fetched",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "records_committed",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "skipped_duplicates",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("sales_import_batch_id", sa.BigInteger(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column("triggered_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "trigger_type IN ('MANUAL', 'TEST_CONNECTION', 'WEBHOOK')",
            name="ck_source_sync_runs_trigger",
        ),
        sa.CheckConstraint(
            "status IN ('RUNNING', 'SUCCEEDED', 'FAILED')",
            name="ck_source_sync_runs_status",
        ),
        sa.ForeignKeyConstraint(["source_id"], ["data_sources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["sales_import_batch_id"],
            ["sales_import_batches.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(["triggered_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
    )
    op.create_index(
        "ix_source_sync_runs_source_started",
        "source_sync_runs",
        ["source_id", "started_at"],
    )
    op.create_index(
        "uq_source_sync_runs_source_idemp",
        "source_sync_runs",
        ["source_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    op.create_table(
        "integration_api_keys",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("key_prefix", sa.String(length=24), nullable=False),
        sa.Column("key_hash_sha256", sa.String(length=64), nullable=False),
        sa.Column("scopes_json", sa.Text(), nullable=False),
        sa.Column("location_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["location_id"], ["org_locations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["auth_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint("key_hash_sha256"),
        sa.UniqueConstraint("source_namespace", "name", name="uq_integration_api_keys_ns_name"),
    )
    op.create_index(
        "ix_integration_api_keys_ns_active",
        "integration_api_keys",
        ["source_namespace", "is_active"],
    )

    op.create_table(
        "source_webhook_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("source_id", sa.BigInteger(), nullable=False),
        sa.Column("source_namespace", sa.String(length=64), nullable=False),
        sa.Column("delivery_id", sa.String(length=128), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("signature_verified", sa.Boolean(), nullable=False),
        sa.Column("payload_sha256", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("sales_import_batch_id", sa.BigInteger(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('ACCEPTED', 'COMMITTED', 'DUPLICATE_IGNORED', 'REJECTED')",
            name="ck_source_webhook_events_status",
        ),
        sa.ForeignKeyConstraint(["source_id"], ["data_sources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["sales_import_batch_id"],
            ["sales_import_batches.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_id"),
        sa.UniqueConstraint("source_id", "delivery_id", name="uq_source_webhook_events_delivery"),
    )
    op.create_index(
        "ix_source_webhook_events_source_received",
        "source_webhook_events",
        ["source_id", "received_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_source_webhook_events_source_received", table_name="source_webhook_events")
    op.drop_table("source_webhook_events")

    op.drop_index("ix_integration_api_keys_ns_active", table_name="integration_api_keys")
    op.drop_table("integration_api_keys")

    op.drop_index("uq_source_sync_runs_source_idemp", table_name="source_sync_runs")
    op.drop_index("ix_source_sync_runs_source_started", table_name="source_sync_runs")
    op.drop_table("source_sync_runs")

    op.drop_index("ix_data_sources_ns_updated", table_name="data_sources")
    op.drop_table("data_sources")
