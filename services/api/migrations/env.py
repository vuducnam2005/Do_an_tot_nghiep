from __future__ import annotations

from logging.config import fileConfig
import os
import re

from alembic import context
from sqlalchemy import Connection, create_engine, pool

from app.db.base import Base
from app.db.session import normalize_postgres_dsn
import app.modules.auth.models  # noqa: F401 - register auth ORM tables on Base.metadata
import app.modules.sales.models  # noqa: F401 - register sales ORM tables on Base.metadata
import app.modules.products.models  # noqa: F401 - register products/inventory ORM tables on Base.metadata
import app.modules.recommendations.models  # noqa: F401 - register decision review ORM tables on Base.metadata
import app.modules.organization.models  # noqa: F401 - register organization/location ORM tables on Base.metadata
import app.modules.sources.models  # noqa: F401 - register source registry/connector ORM tables on Base.metadata
import app.modules.jobs.models  # noqa: F401 - register schedules/platform jobs/watermark ORM tables on Base.metadata
import app.modules.lakehouse.models  # noqa: F401 - register lakehouse retention/governance ORM tables on Base.metadata
import app.modules.quality.models  # noqa: F401 - register quality contracts/SLA/suggestion ORM tables on Base.metadata
import app.modules.analytics.models  # noqa: F401 - register business targets and analytics saved views ORM tables on Base.metadata
import app.ml.registry_models  # noqa: F401 - register ML suite registry, historical forecasts, and monitoring ORM tables on Base.metadata
import app.modules.anomalies.models  # noqa: F401 - register anomaly calibration, runs, events, and feedback ORM tables on Base.metadata
import app.modules.alerts.models  # noqa: F401 - register alert rules, inbox events, user states, tasks, and delivery logs on Base.metadata
import app.ai.models  # noqa: F401 - register assistant retention policies, conversations, and messages on Base.metadata
import app.ai.llmops_models  # noqa: F401 - register llmops prompt versions, provider history, pricing, quota/cache, traces, feedback, and eval tables on Base.metadata
import app.ai.knowledge_models  # noqa: F401 - register knowledge documents, versions, chunks, and retrieval eval tables on Base.metadata
import app.ai.agent_models  # noqa: F401 - register product agent workflow runs, steps, handoffs, and action proposals on Base.metadata
import app.modules.scenarios.models  # noqa: F401 - register what-if scenarios, versions, and user overview selections on Base.metadata
import app.modules.inventory.models  # noqa: F401 - register stock cutover, balances, ledger entries, stocktakes, transfers, and adjustment docs on Base.metadata
import app.modules.purchasing.models  # noqa: F401 - register suppliers, terms, purchase orders, receipts, vendor returns, and cost snapshots on Base.metadata
import app.modules.finance.models  # noqa: F401 - register customer returns and sale line cost snapshots on Base.metadata
import app.modules.replenishment.models  # noqa: F401 - register replenishment plans, versions, lines, and audit events on Base.metadata
import app.modules.customers.models  # noqa: F401 - register customer profiles, isolated PII vault, order links, and privacy governance tables on Base.metadata
import app.modules.marketing.models  # noqa: F401 - register marketing campaigns, coupons, target scopes, attributions, and events on Base.metadata
import app.modules.product_recommender.models  # noqa: F401 - register product recommender policies, merchandising rules, feedback, and offline temporal eval runs on Base.metadata
import app.modules.experiments.models  # noqa: F401 - register causal experiment registry, protocols, units, analysis runs, and audit events on Base.metadata
import app.ml.research_models  # noqa: F401 - register advanced forecast reconciliation, separated experiments, feature attribution, and segment bias tables on Base.metadata
import app.modules.simulation.models  # noqa: F401 - register Monte Carlo simulation studies, MILP optimization allocations, risk comparisons, and audit events on Base.metadata
import app.modules.audit.models  # noqa: F401 - register centralized append-only audit, privacy policy, access review, threat review, and backup manifest tables on Base.metadata
import app.modules.ops.models  # noqa: F401 - register ops telemetry rollups, deployment events, and verification runs tables on Base.metadata
import app.modules.identity.models  # noqa: F401 - register IDENTITY-68 self-profile, policy, registration, recovery, MFA, OIDC SSO, access request, and ABAC tables on Base.metadata
import app.modules.tenant.models  # noqa: F401 - register TENANT-69 organization, workspace, membership, quota, binding, portability, and lifecycle tables on Base.metadata
import app.modules.tenant.saas_models  # noqa: F401 - register SAAS-70 subscription, plans, usage metering, invoices, signed webhooks, and branding/domain tables on Base.metadata
import app.modules.mobile.models  # noqa: F401 - register MOBILE-54 registered devices, encrypted push subscriptions, and fail-closed push dispatch logs on Base.metadata
import app.modules.health.models  # noqa: F401 - register V5-P5 business health snapshots on Base.metadata
import app.modules.inventory.lot_models  # noqa: F401 - register inventory lots and expiry movements on Base.metadata
import app.modules.organization.branch_ops_models  # noqa: F401 - register branch closing/request/event tables on Base.metadata
import app.modules.messaging.models  # noqa: F401 - register internal messaging tables on Base.metadata
import app.modules.payments.models  # noqa: F401 - register isolated VNPAY sandbox attempts
import app.modules.commerce.models  # noqa: F401 - register Commerce, Storefront Customer, VNPAY, Returns & Refunds tables
import app.modules.cskh.models  # noqa: F401 - register public CSKH tables isolated from internal msg_*

_SCHEMA_NAME_RE = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")

config = context.config

if config.config_file_name is not None and not config.attributes.get("skip_logging_config"):
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _resolve_migration_dsn() -> str:
    attr_url = config.attributes.get("database_url")
    if isinstance(attr_url, str) and attr_url.strip():
        return normalize_postgres_dsn(attr_url)
    configured = (config.get_main_option("sqlalchemy.url") or "").strip()
    raw_url = configured or os.getenv("DATABASE_URL", "").strip()
    return normalize_postgres_dsn(raw_url)


def _resolve_target_schema() -> str | None:
    raw_schema = config.attributes.get("target_schema")
    if raw_schema is None:
        return None
    if not isinstance(raw_schema, str) or not _SCHEMA_NAME_RE.fullmatch(raw_schema):
        raise ValueError("Invalid Alembic target_schema attribute.")
    return raw_schema


def _configure_and_run(connection: Connection, target_schema: str | None) -> None:
    configure_kwargs: dict[str, object] = {
        "connection": connection,
        "target_metadata": target_metadata,
        "compare_type": True,
    }
    if target_schema is not None:
        configure_kwargs["version_table_schema"] = target_schema

    context.configure(**configure_kwargs)  # type: ignore[arg-type]
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode without printing DSN credentials."""
    url = _resolve_migration_dsn()
    target_schema = _resolve_target_schema()
    configure_kwargs: dict[str, object] = {
        "url": url,
        "target_metadata": target_metadata,
        "literal_binds": True,
        "dialect_opts": {"paramstyle": "named"},
        "compare_type": True,
    }
    if target_schema is not None:
        configure_kwargs["version_table_schema"] = target_schema

    context.configure(**configure_kwargs)  # type: ignore[arg-type]

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode using an existing connection/schema or DATABASE_URL."""
    target_schema = _resolve_target_schema()
    provided_connection = config.attributes.get("connection")
    if isinstance(provided_connection, Connection):
        _configure_and_run(provided_connection, target_schema)
        return

    dsn = _resolve_migration_dsn()
    connectable = create_engine(dsn, poolclass=pool.NullPool, future=True)
    try:
        with connectable.connect() as connection:
            _configure_and_run(connection, target_schema)
    finally:
        connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
