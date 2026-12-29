"""Atomic, idempotent, reversible revenue reset preserving 100% products, prices, inventory, and accounts."""

from __future__ import annotations

import base64
from collections.abc import Callable
import csv
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
from typing import Any, Literal

import duckdb
from sqlalchemy import inspect as sa_inspect, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import compute_file_sha256, load_active_gold_snapshot
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.schemas import DataClassification, LineageRecord
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.db.session import get_engine
from app.ml.artifacts import DEFAULT_MODELS_DIR
from app.modules.audit.writer import record_central_audit_event
from app.modules.sales.models import SalesPublishState
from app.modules.sales.profiles import resolve_sales_source_profile

ResetRunStatus = Literal["PREVIEW", "RUNNING", "SUCCEEDED", "FAILED", "ROLLED_BACK"]

REVENUE_ALERT_DOMAINS: tuple[str, ...] = (
    "ANOMALY",
    "FORECAST",
    "REVENUE",
    "SALES",
    "FINANCE",
)
NON_REVENUE_REPORT_TYPES: tuple[str, ...] = (
    "current_inventory",
    "data_quality_lineage",
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _atomic_write_bytes(target: Path, data: bytes) -> str:
    target.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(data).hexdigest()
    tmp = target.with_name(f".tmp_{target.name}_{secrets.token_hex(4)}")
    try:
        with tmp.open("wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, target)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
    return digest


def _atomic_write_json(target: Path, payload: Any) -> str:
    raw = (json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
    return _atomic_write_bytes(target, raw)


def _encode_cell(val: Any) -> Any:
    if val is None or isinstance(val, (bool, int, float, str)):
        return val
    if isinstance(val, Decimal):
        return {"__type__": "Decimal", "val": str(val)}
    if isinstance(val, datetime):
        return {"__type__": "datetime", "val": val.isoformat()}
    if isinstance(val, date):
        return {"__type__": "date", "val": val.isoformat()}
    if isinstance(val, (bytes, bytearray, memoryview)):
        return {"__type__": "bytes", "val": base64.b64encode(bytes(val)).decode("ascii")}
    return str(val)


def _decode_cell(val: Any) -> Any:
    if isinstance(val, dict) and "__type__" in val and "val" in val and len(val) == 2:
        t = val["__type__"]
        raw = val["val"]
        if t == "Decimal":
            return Decimal(str(raw))
        if t == "datetime":
            return datetime.fromisoformat(str(raw))
        if t == "date":
            return date.fromisoformat(str(raw))
        if t == "bytes":
            return base64.b64decode(str(raw).encode("ascii"))
    return val


def _hash_rows_canonical(rows: list[dict[str, Any]]) -> str:
    hasher = hashlib.sha256()
    for row in rows:
        encoded = {k: _encode_cell(v) for k, v in row.items()}
        line = json.dumps(encoded, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        hasher.update(line.encode("utf-8"))
        hasher.update(b"\n")
    return hasher.hexdigest()


def _existing_tables(session: Session) -> set[str]:
    return set(sa_inspect(session.connection()).get_table_names())


def _query_dicts(
    session: Session,
    sql: str,
    params: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    res = session.execute(text(sql), params or {})
    keys = list(res.keys())
    return [dict(zip(keys, row)) for row in res.fetchall()]


@dataclass(frozen=True)
class ProductPreservationSnapshot:
    product_count: int
    active_count: int
    inactive_count: int
    deleted_count: int
    sku_count: int
    categories_count: int
    variants_count: int
    profiles_count: int
    online_published_count: int
    media_count: int
    branch_listings_count: int
    products_sha256: str
    categories_sha256: str
    variants_sha256: str
    profiles_sha256: str
    media_sha256: str
    branch_listings_sha256: str


@dataclass(frozen=True)
class PricePromotionPreservationSnapshot:
    priced_product_count: int
    total_selling_price_vnd: str
    total_cost_price_vnd: str
    sku_prices_sha256: str
    price_lists_count: int
    price_list_items_count: int
    branch_price_overrides_count: int
    price_audits_count: int
    campaigns_count: int
    campaign_targets_count: int
    campaign_locations_count: int
    coupons_count: int
    pricing_bundle_sha256: str


@dataclass(frozen=True)
class InventoryPreservationSnapshot:
    stock_balances_count: int
    total_on_hand_qty: int
    total_reserved_qty: int
    total_available_qty: int
    total_opening_qty: int
    total_posted_movements_net: int
    total_in_transit_in_qty: int
    total_in_transit_out_qty: int
    negative_on_hand_count: int
    stock_balances_sha256: str
    inventory_items_count: int
    inventory_items_on_hand_sum: int
    inventory_items_sha256: str
    inventory_location_stocks_count: int
    inventory_location_stocks_on_hand_sum: int
    inventory_location_stocks_sha256: str
    inventory_lots_count: int
    inventory_lots_remaining_sum: int
    inventory_lots_quarantine_sum: int
    inventory_lots_sha256: str
    stock_ledger_entries_count: int
    stock_ledger_net_sum: int
    stock_ledger_sha256: str


@dataclass(frozen=True)
class CustomerOrgPreservationSnapshot:
    storefront_customers_count: int
    storefront_addresses_count: int
    customer_profiles_count: int
    customer_pii_count: int
    org_locations_count: int
    auth_users_count: int
    cskh_conversations_count: int
    cskh_messages_count: int
    customers_org_sha256: str


@dataclass(frozen=True)
class PreservationBundle:
    source_namespace: str
    captured_at: str
    products: ProductPreservationSnapshot
    prices: PricePromotionPreservationSnapshot
    inventory: InventoryPreservationSnapshot
    customers_org: CustomerOrgPreservationSnapshot

    def parity_diffs(self, other: "PreservationBundle") -> list[str]:
        diffs: list[str] = []
        for section_name in ("products", "prices", "inventory", "customers_org"):
            left = asdict(getattr(self, section_name))
            right = asdict(getattr(other, section_name))
            for k, lv in left.items():
                rv = right.get(k)
                if lv != rv:
                    diffs.append(f"{section_name}.{k}: before={lv!r} != after={rv!r}")
        return diffs


@dataclass(frozen=True)
class RevenueStateSummary:
    source_namespace: str
    sales_orders_count: int
    sales_order_items_count: int
    sales_orders_revenue_vnd: int
    sales_orders_units_sold: int
    sales_orders_cogs_vnd: int
    sales_orders_gross_profit_vnd: int
    operational_sale_orders_count: int
    operational_sale_orders_by_status: dict[str, int]
    operational_sale_completed_revenue_vnd: int
    operational_sale_completed_units_sold: int
    commerce_orders_count: int
    commerce_orders_by_status: dict[str, int]
    commerce_paid_orders_count: int
    commerce_paid_revenue_vnd: int
    commerce_paid_units_sold: int
    active_stock_reservations_count: int
    running_sales_import_jobs_count: int
    gold_matches_namespace: bool
    gold_snapshot_id: str | None
    gold_run_id: str | None
    gold_total_revenue_vnd: int
    gold_total_orders: int
    gold_total_units_sold: int
    gold_total_gross_profit_vnd: int
    ml_active_root_pointer_exists: bool
    ml_active_scoped_pointer_exists: bool
    ml_scoped_run_dirs_for_namespace: int
    affected_table_counts: dict[str, int]
    unlink_fk_counts: dict[str, int]
    constraint_blockers: list[str] = field(default_factory=list)

    @property
    def total_active_revenue_vnd(self) -> int:
        # Note: completed commerce_orders synced to sales_orders are already reflected in sales_orders;
        # report max/authoritative operational + unsynced paid online + POS completed unsynced.
        return self.sales_orders_revenue_vnd

    @property
    def is_clean_zero(self) -> bool:
        db_zero = (
            self.sales_orders_count == 0
            and self.sales_order_items_count == 0
            and self.operational_sale_orders_count == 0
            and self.commerce_orders_count == 0
            and sum(self.affected_table_counts.values()) == 0
            and sum(self.unlink_fk_counts.values()) == 0
        )
        gold_zero = (not self.gold_matches_namespace) or (
            self.gold_total_revenue_vnd == 0
            and self.gold_total_orders == 0
            and self.gold_total_units_sold == 0
            and self.gold_total_gross_profit_vnd == 0
        )
        ml_zero = (
            not self.ml_active_scoped_pointer_exists
            and self.ml_scoped_run_dirs_for_namespace == 0
            and (not self.gold_matches_namespace or not self.ml_active_root_pointer_exists)
        )
        return db_zero and gold_zero and ml_zero


@dataclass
class RevenueResetRunReport:
    reset_run_id: str
    status: ResetRunStatus
    mode: Literal["DRY_RUN", "APPLY", "ROLLBACK", "RECONCILE"]
    source_namespace: str
    idempotency_key: str | None
    noop_already_clean: bool
    started_at: str
    finished_at: str
    archive_dir: str | None
    manifest_path: str | None
    manifest_sha256: str | None
    before_revenue: dict[str, Any]
    after_revenue: dict[str, Any] | None
    before_preservation: dict[str, Any]
    after_preservation: dict[str, Any] | None
    preservation_diffs: list[str]
    archived_tables: dict[str, dict[str, Any]]
    unlinked_fks: dict[str, int]
    archived_files: list[dict[str, Any]]
    published_empty_gold_snapshot_id: str | None
    published_empty_gold_run_id: str | None
    audit_event_public_id: str | None
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class _UnlinkSpec:
    name: str
    table: str
    pk_col: str
    fk_col: str
    where_sql: str


@dataclass(frozen=True)
class _DeleteSpec:
    table: str
    order_by: str
    where_sql: str


_UNLINK_SPECS: tuple[_UnlinkSpec, ...] = (
    _UnlinkSpec(
        name="cskh_conversations.order_id",
        table="cskh_conversations",
        pk_col="id",
        fk_col="order_id",
        where_sql="source_namespace = :ns AND order_id IS NOT NULL",
    ),
    _UnlinkSpec(
        name="commerce_shipping_quotes.consumed_order_id",
        table="commerce_shipping_quotes",
        pk_col="id",
        fk_col="consumed_order_id",
        where_sql="source_namespace = :ns AND consumed_order_id IS NOT NULL",
    ),
    _UnlinkSpec(
        name="source_cdc_events.sales_import_batch_id",
        table="source_cdc_events",
        pk_col="id",
        fk_col="sales_import_batch_id",
        where_sql="source_namespace = :ns AND sales_import_batch_id IS NOT NULL",
    ),
    _UnlinkSpec(
        name="source_sync_runs.sales_import_batch_id",
        table="source_sync_runs",
        pk_col="id",
        fk_col="sales_import_batch_id",
        where_sql="source_namespace = :ns AND sales_import_batch_id IS NOT NULL",
    ),
    _UnlinkSpec(
        name="source_webhook_events.sales_import_batch_id",
        table="source_webhook_events",
        pk_col="id",
        fk_col="sales_import_batch_id",
        where_sql="source_namespace = :ns AND sales_import_batch_id IS NOT NULL",
    ),
    _UnlinkSpec(
        name="alert_channel_delivery_logs.alert_event_id",
        table="alert_channel_delivery_logs",
        pk_col="id",
        fk_col="alert_event_id",
        where_sql=(
            "alert_event_id IN ("
            "SELECT id FROM alert_events "
            "WHERE source_namespace = :ns "
            "AND source_domain IN ('ANOMALY', 'FORECAST', 'REVENUE', 'SALES', 'FINANCE')"
            ")"
        ),
    ),
    _UnlinkSpec(
        name="alert_operational_tasks.alert_event_id",
        table="alert_operational_tasks",
        pk_col="id",
        fk_col="alert_event_id",
        where_sql=(
            "alert_event_id IN ("
            "SELECT id FROM alert_events "
            "WHERE source_namespace = :ns "
            "AND source_domain IN ('ANOMALY', 'FORECAST', 'REVENUE', 'SALES', 'FINANCE')"
            ")"
        ),
    ),
)

# Strictly ordered child-before-parent so DELETE succeeds without TRUNCATE CASCADE or disabling FKs,
# and reversing this tuple gives the exact parent-before-child order for atomic ROLLBACK restoration.
_DELETE_SPECS: tuple[_DeleteSpec, ...] = (
    _DeleteSpec("customer_order_links", "id ASC", "source_namespace = :ns"),
    _DeleteSpec("marketing_order_attributions", "id ASC", "source_namespace = :ns"),
    _DeleteSpec("sales_customer_return_lines", "id ASC", "source_namespace = :ns"),
    _DeleteSpec("sales_customer_returns", "id ASC", "source_namespace = :ns"),
    _DeleteSpec("sale_line_cost_snapshots", "id ASC", "source_namespace = :ns"),
    _DeleteSpec("vnpay_sandbox_attempts", "id ASC", "source_namespace = :ns"),
    _DeleteSpec("operational_sale_events", "id ASC", "source_namespace = :ns"),
    _DeleteSpec("operational_sale_lines", "id ASC", "source_namespace = :ns"),
    _DeleteSpec("operational_sale_collections", "id ASC", "source_namespace = :ns"),
    _DeleteSpec("operational_sale_orders", "id ASC", "source_namespace = :ns"),
    _DeleteSpec("commerce_reconciliation_exceptions", "id ASC", "source_namespace = :ns"),
    _DeleteSpec("commerce_refunds", "id ASC", "source_namespace = :ns"),
    _DeleteSpec(
        "commerce_return_lines",
        "id ASC",
        "return_request_id IN (SELECT id FROM commerce_return_requests WHERE source_namespace = :ns)",
    ),
    _DeleteSpec("commerce_return_requests", "id ASC", "source_namespace = :ns"),
    _DeleteSpec("commerce_reviews", "id ASC", "source_namespace = :ns AND order_id IS NOT NULL"),
    _DeleteSpec("commerce_bank_transfer_requests", "id ASC", "source_namespace = :ns"),
    _DeleteSpec("commerce_payment_attempts", "id ASC", "source_namespace = :ns"),
    _DeleteSpec(
        "commerce_pickup_tokens",
        "id ASC",
        "order_id IN (SELECT id FROM commerce_orders WHERE source_namespace = :ns)",
    ),
    _DeleteSpec(
        "commerce_order_schedule_histories",
        "id ASC",
        "order_id IN (SELECT id FROM commerce_orders WHERE source_namespace = :ns)",
    ),
    _DeleteSpec(
        "commerce_order_events",
        "id ASC",
        "order_id IN (SELECT id FROM commerce_orders WHERE source_namespace = :ns)",
    ),
    _DeleteSpec("commerce_stock_reservations", "id ASC", "source_namespace = :ns"),
    _DeleteSpec(
        "commerce_order_items",
        "id ASC",
        "order_id IN (SELECT id FROM commerce_orders WHERE source_namespace = :ns)",
    ),
    _DeleteSpec("commerce_orders", "id ASC", "source_namespace = :ns"),
    _DeleteSpec(
        "commerce_outbox_events",
        "id ASC",
        "source_namespace = :ns AND (aggregate_type = 'COMMERCE_ORDER' OR event_type = 'ORDER_COMPLETED_SYNC_SALES')",
    ),
    _DeleteSpec(
        "commerce_funnel_events",
        "id ASC",
        "source_namespace = :ns AND event_type IN ('PAYMENT_PAID', 'ORDER_COMPLETED')",
    ),
    _DeleteSpec(
        "sales_order_items",
        "id ASC",
        "order_id IN (SELECT id FROM sales_orders WHERE source_namespace = :ns)",
    ),
    _DeleteSpec("sales_orders", "id ASC", "source_namespace = :ns"),
    _DeleteSpec(
        "sales_import_jobs",
        "id ASC",
        "batch_id IN (SELECT id FROM sales_import_batches WHERE source_namespace = :ns)",
    ),
    _DeleteSpec(
        "sales_import_errors",
        "id ASC",
        "batch_id IN (SELECT id FROM sales_import_batches WHERE source_namespace = :ns)",
    ),
    _DeleteSpec("sales_import_batches", "id ASC", "source_namespace = :ns"),
    _DeleteSpec("business_health_snapshots", "id ASC", "source_namespace = :ns"),
    _DeleteSpec(
        "branch_daily_closing_events",
        "id ASC",
        "closing_id IN (SELECT id FROM branch_daily_closings WHERE source_namespace = :ns)",
    ),
    _DeleteSpec("branch_daily_closings", "id ASC", "source_namespace = :ns"),
    _DeleteSpec("anomaly_events", "id ASC", "source_namespace = :ns"),
    _DeleteSpec("anomaly_detector_runs", "id ASC", "source_namespace = :ns"),
    _DeleteSpec(
        "alert_user_states",
        "id ASC",
        (
            "alert_event_id IN ("
            "SELECT id FROM alert_events "
            "WHERE source_namespace = :ns "
            "AND source_domain IN ('ANOMALY', 'FORECAST', 'REVENUE', 'SALES', 'FINANCE')"
            ")"
        ),
    ),
    _DeleteSpec(
        "alert_events",
        "id ASC",
        "source_namespace = :ns AND source_domain IN ('ANOMALY', 'FORECAST', 'REVENUE', 'SALES', 'FINANCE')",
    ),
    _DeleteSpec("decision_alert_reviews", "id ASC", "source_namespace = :ns"),
    _DeleteSpec(
        "report_delivery_logs",
        "id ASC",
        (
            "export_run_id IN ("
            "SELECT id FROM report_export_runs "
            "WHERE source_namespace = :ns "
            "AND report_type NOT IN ('current_inventory', 'data_quality_lineage')"
            ")"
        ),
    ),
    _DeleteSpec(
        "report_export_runs",
        "id ASC",
        "source_namespace = :ns AND report_type NOT IN ('current_inventory', 'data_quality_lineage')",
    ),
    _DeleteSpec("dashboard_snapshots", "id ASC", "source_namespace = :ns"),
    _DeleteSpec("ai_response_cache", "id ASC", "source_namespace = :ns"),
    _DeleteSpec(
        "ai_message_feedback",
        "id ASC",
        (
            "message_id IN ("
            "SELECT m.id FROM ai_conversation_messages m "
            "JOIN ai_conversations c ON c.id = m.conversation_id "
            "WHERE c.source_namespace = :ns"
            ")"
        ),
    ),
    _DeleteSpec(
        "ai_conversation_messages",
        "id ASC",
        "conversation_id IN (SELECT id FROM ai_conversations WHERE source_namespace = :ns)",
    ),
    _DeleteSpec("ai_conversations", "id ASC", "source_namespace = :ns"),
    _DeleteSpec(
        "ai_agent_action_proposals",
        "id ASC",
        "run_id IN (SELECT id FROM ai_agent_runs WHERE source_namespace = :ns)",
    ),
    _DeleteSpec(
        "ai_agent_run_steps",
        "id ASC",
        "run_id IN (SELECT id FROM ai_agent_runs WHERE source_namespace = :ns)",
    ),
    _DeleteSpec("ai_agent_runs", "id ASC", "source_namespace = :ns"),
    _DeleteSpec(
        "ml_advanced_experiment_candidates",
        "id ASC",
        "experiment_run_id IN (SELECT id FROM ml_advanced_experiment_runs WHERE source_namespace = :ns)",
    ),
    _DeleteSpec("ml_advanced_experiment_runs", "id ASC", "source_namespace = :ns"),
    _DeleteSpec(
        "ml_feature_attribution_items",
        "id ASC",
        "attribution_run_id IN (SELECT id FROM ml_feature_attribution_runs WHERE source_namespace = :ns)",
    ),
    _DeleteSpec("ml_feature_attribution_runs", "id ASC", "source_namespace = :ns"),
    _DeleteSpec(
        "ml_hierarchy_reconciliation_nodes",
        "id ASC",
        "reconciliation_run_id IN (SELECT id FROM ml_hierarchy_reconciliation_runs WHERE source_namespace = :ns)",
    ),
    _DeleteSpec("ml_hierarchy_reconciliation_runs", "id ASC", "source_namespace = :ns"),
    _DeleteSpec(
        "ml_segment_bias_rows",
        "id ASC",
        "bias_run_id IN (SELECT id FROM ml_segment_bias_runs WHERE source_namespace = :ns)",
    ),
    _DeleteSpec("ml_segment_bias_runs", "id ASC", "source_namespace = :ns"),
    _DeleteSpec("ml_historical_forecasts", "id ASC", "source_namespace = :ns"),
    _DeleteSpec("ml_registry_events", "id ASC", "source_namespace = :ns"),
    _DeleteSpec("ml_suite_runs", "id ASC", "source_namespace = :ns"),
)


def capture_preservation_bundle(
    session: Session,
    *,
    source_namespace: str,
) -> PreservationBundle:
    """Capture cryptographic SHA-256 & aggregate invariants over products, prices, inventory, and accounts."""
    tables = _existing_tables(session)
    params = {"ns": source_namespace}

    prod_rows = (
        _query_dicts(
            session,
            "SELECT * FROM products WHERE source_namespace = :ns ORDER BY id ASC",
            params,
        )
        if "products" in tables
        else []
    )
    cat_rows = (
        _query_dicts(
            session,
            "SELECT * FROM product_categories WHERE source_namespace = :ns ORDER BY id ASC",
            params,
        )
        if "product_categories" in tables
        else []
    )
    var_rows = (
        _query_dicts(
            session,
            "SELECT * FROM product_variants WHERE source_namespace = :ns ORDER BY id ASC",
            params,
        )
        if "product_variants" in tables
        else []
    )
    prof_rows = (
        _query_dicts(
            session,
            "SELECT * FROM commerce_product_profiles WHERE source_namespace = :ns ORDER BY id ASC",
            params,
        )
        if "commerce_product_profiles" in tables
        else []
    )
    media_rows = (
        _query_dicts(
            session,
            "SELECT * FROM commerce_product_media WHERE source_namespace = :ns ORDER BY id ASC",
            params,
        )
        if "commerce_product_media" in tables
        else []
    )
    bl_rows = (
        _query_dicts(
            session,
            "SELECT * FROM commerce_branch_listings WHERE source_namespace = :ns ORDER BY id ASC",
            params,
        )
        if "commerce_branch_listings" in tables
        else []
    )

    active_cnt = sum(
        1
        for r in prod_rows
        if r.get("status") == "ACTIVE" and not bool(r.get("is_deleted", False))
    )
    inactive_cnt = sum(
        1
        for r in prod_rows
        if r.get("status") != "ACTIVE" and not bool(r.get("is_deleted", False))
    )
    deleted_cnt = sum(1 for r in prod_rows if bool(r.get("is_deleted", False)))
    skus = {
        str(r.get("sku") or r.get("external_product_id"))
        for r in prod_rows
        if (r.get("sku") or r.get("external_product_id"))
    }
    online_pub_cnt = sum(
        1
        for r in prof_rows
        if bool(r.get("is_published_online")) or r.get("online_status") == "PUBLISHED"
    )

    products_snap = ProductPreservationSnapshot(
        product_count=len(prod_rows),
        active_count=active_cnt,
        inactive_count=inactive_cnt,
        deleted_count=deleted_cnt,
        sku_count=len(skus),
        categories_count=len(cat_rows),
        variants_count=len(var_rows),
        profiles_count=len(prof_rows),
        online_published_count=online_pub_cnt,
        media_count=len(media_rows),
        branch_listings_count=len(bl_rows),
        products_sha256=_hash_rows_canonical(prod_rows),
        categories_sha256=_hash_rows_canonical(cat_rows),
        variants_sha256=_hash_rows_canonical(var_rows),
        profiles_sha256=_hash_rows_canonical(prof_rows),
        media_sha256=_hash_rows_canonical(media_rows),
        branch_listings_sha256=_hash_rows_canonical(bl_rows),
    )

    sku_price_rows = [
        {
            "id": r.get("id"),
            "external_product_id": r.get("external_product_id"),
            "sku": r.get("sku"),
            "selling_price": r.get("selling_price"),
            "cost_price": r.get("cost_price"),
            "currency": r.get("currency"),
        }
        for r in prod_rows
    ]
    total_sell = sum(Decimal(str(r.get("selling_price") or 0)) for r in prod_rows)
    total_cost = sum(Decimal(str(r.get("cost_price") or 0)) for r in prod_rows)

    pl_rows = (
        _query_dicts(
            session,
            "SELECT * FROM product_price_lists WHERE source_namespace = :ns ORDER BY id ASC",
            params,
        )
        if "product_price_lists" in tables
        else []
    )
    pli_rows = (
        _query_dicts(
            session,
            (
                "SELECT i.* FROM product_price_list_items i "
                "JOIN product_price_lists l ON l.id = i.price_list_id "
                "WHERE l.source_namespace = :ns ORDER BY i.id ASC"
            ),
            params,
        )
        if {"product_price_list_items", "product_price_lists"} <= tables
        else []
    )
    bpo_rows = (
        _query_dicts(
            session,
            "SELECT * FROM branch_price_overrides WHERE source_namespace = :ns ORDER BY id ASC",
            params,
        )
        if "branch_price_overrides" in tables
        else []
    )
    pa_rows = (
        _query_dicts(
            session,
            "SELECT * FROM product_price_audits WHERE source_namespace = :ns ORDER BY id ASC",
            params,
        )
        if "product_price_audits" in tables
        else []
    )
    camp_rows = (
        _query_dicts(
            session,
            "SELECT * FROM marketing_campaigns WHERE source_namespace = :ns ORDER BY id ASC",
            params,
        )
        if "marketing_campaigns" in tables
        else []
    )
    camp_t_rows = (
        _query_dicts(
            session,
            (
                "SELECT t.* FROM marketing_campaign_targets t "
                "JOIN marketing_campaigns c ON c.id = t.campaign_id "
                "WHERE c.source_namespace = :ns ORDER BY t.id ASC"
            ),
            params,
        )
        if {"marketing_campaign_targets", "marketing_campaigns"} <= tables
        else []
    )
    camp_l_rows = (
        _query_dicts(
            session,
            (
                "SELECT l.* FROM marketing_campaign_locations l "
                "JOIN marketing_campaigns c ON c.id = l.campaign_id "
                "WHERE c.source_namespace = :ns ORDER BY l.id ASC"
            ),
            params,
        )
        if {"marketing_campaign_locations", "marketing_campaigns"} <= tables
        else []
    )
    coup_rows = (
        _query_dicts(
            session,
            "SELECT * FROM marketing_coupons WHERE source_namespace = :ns ORDER BY id ASC",
            params,
        )
        if "marketing_coupons" in tables
        else []
    )

    pricing_bundle_hash = _hash_rows_canonical(
        [
            {"part": "sku_prices", "sha": _hash_rows_canonical(sku_price_rows)},
            {"part": "price_lists", "sha": _hash_rows_canonical(pl_rows)},
            {"part": "price_list_items", "sha": _hash_rows_canonical(pli_rows)},
            {"part": "branch_overrides", "sha": _hash_rows_canonical(bpo_rows)},
            {"part": "price_audits", "sha": _hash_rows_canonical(pa_rows)},
            {"part": "campaigns", "sha": _hash_rows_canonical(camp_rows)},
            {"part": "campaign_targets", "sha": _hash_rows_canonical(camp_t_rows)},
            {"part": "campaign_locations", "sha": _hash_rows_canonical(camp_l_rows)},
            {"part": "coupons", "sha": _hash_rows_canonical(coup_rows)},
        ]
    )
    prices_snap = PricePromotionPreservationSnapshot(
        priced_product_count=len(sku_price_rows),
        total_selling_price_vnd=str(total_sell),
        total_cost_price_vnd=str(total_cost),
        sku_prices_sha256=_hash_rows_canonical(sku_price_rows),
        price_lists_count=len(pl_rows),
        price_list_items_count=len(pli_rows),
        branch_price_overrides_count=len(bpo_rows),
        price_audits_count=len(pa_rows),
        campaigns_count=len(camp_rows),
        campaign_targets_count=len(camp_t_rows),
        campaign_locations_count=len(camp_l_rows),
        coupons_count=len(coup_rows),
        pricing_bundle_sha256=pricing_bundle_hash,
    )

    sb_rows = (
        _query_dicts(
            session,
            "SELECT * FROM stock_balances WHERE source_namespace = :ns ORDER BY id ASC",
            params,
        )
        if "stock_balances" in tables
        else []
    )
    inv_items = (
        _query_dicts(
            session,
            "SELECT * FROM inventory_items WHERE source_namespace = :ns ORDER BY id ASC",
            params,
        )
        if "inventory_items" in tables
        else []
    )
    inv_loc_rows = (
        _query_dicts(
            session,
            "SELECT * FROM inventory_location_stocks WHERE source_namespace = :ns ORDER BY id ASC",
            params,
        )
        if "inventory_location_stocks" in tables
        else []
    )
    lot_rows = (
        _query_dicts(
            session,
            "SELECT * FROM inventory_lots WHERE source_namespace = :ns ORDER BY id ASC",
            params,
        )
        if "inventory_lots" in tables
        else []
    )
    ledger_rows = (
        _query_dicts(
            session,
            "SELECT * FROM stock_ledger_entries WHERE source_namespace = :ns ORDER BY id ASC",
            params,
        )
        if "stock_ledger_entries" in tables
        else []
    )

    sum_on_hand = sum(int(r.get("on_hand_quantity") or 0) for r in sb_rows)
    sum_reserved = sum(int(r.get("reserved_quantity") or 0) for r in sb_rows)
    sum_opening = sum(int(r.get("opening_quantity") or 0) for r in sb_rows)
    sum_posted_net = sum(int(r.get("posted_movements_net") or 0) for r in sb_rows)
    sum_tr_in = sum(int(r.get("in_transit_in_quantity") or 0) for r in sb_rows)
    sum_tr_out = sum(int(r.get("in_transit_out_quantity") or 0) for r in sb_rows)
    neg_cnt = sum(1 for r in sb_rows if int(r.get("on_hand_quantity") or 0) < 0)
    lot_rem = sum(int(r.get("remaining_quantity") or r.get("quantity_on_hand") or 0) for r in lot_rows)
    lot_quar = sum(
        int(r.get("quarantined_quantity") or 0)
        + (
            int(r.get("remaining_quantity") or 0)
            if str(r.get("status") or "").upper() == "QUARANTINED" and not r.get("quarantined_quantity")
            else 0
        )
        for r in lot_rows
    )
    ledger_net = sum(int(r.get("quantity_delta") or 0) for r in ledger_rows)

    inventory_snap = InventoryPreservationSnapshot(
        stock_balances_count=len(sb_rows),
        total_on_hand_qty=sum_on_hand,
        total_reserved_qty=sum_reserved,
        total_available_qty=sum_on_hand - sum_reserved,
        total_opening_qty=sum_opening,
        total_posted_movements_net=sum_posted_net,
        total_in_transit_in_qty=sum_tr_in,
        total_in_transit_out_qty=sum_tr_out,
        negative_on_hand_count=neg_cnt,
        stock_balances_sha256=_hash_rows_canonical(sb_rows),
        inventory_items_count=len(inv_items),
        inventory_items_on_hand_sum=sum(int(r.get("on_hand_quantity") or 0) for r in inv_items),
        inventory_items_sha256=_hash_rows_canonical(inv_items),
        inventory_location_stocks_count=len(inv_loc_rows),
        inventory_location_stocks_on_hand_sum=sum(
            int(r.get("on_hand_quantity") or 0) for r in inv_loc_rows
        ),
        inventory_location_stocks_sha256=_hash_rows_canonical(inv_loc_rows),
        inventory_lots_count=len(lot_rows),
        inventory_lots_remaining_sum=lot_rem,
        inventory_lots_quarantine_sum=lot_quar,
        inventory_lots_sha256=_hash_rows_canonical(lot_rows),
        stock_ledger_entries_count=len(ledger_rows),
        stock_ledger_net_sum=ledger_net,
        stock_ledger_sha256=_hash_rows_canonical(ledger_rows),
    )

    sf_cust = [
        {k: v for k, v in r.items() if k not in ("updated_at", "last_login_at")}
        for r in (
            _query_dicts(
                session,
                "SELECT * FROM storefront_customer_accounts WHERE source_namespace = :ns ORDER BY id ASC",
                params,
            )
            if "storefront_customer_accounts" in tables
            else []
        )
    ]
    sf_addr = (
        _query_dicts(
            session,
            (
                "SELECT a.* FROM storefront_customer_addresses a "
                "JOIN storefront_customer_accounts c ON c.id = a.customer_account_id "
                "WHERE c.source_namespace = :ns ORDER BY a.id ASC"
            ),
            params,
        )
        if {"storefront_customer_addresses", "storefront_customer_accounts"} <= tables
        else []
    )
    cust_prof = (
        _query_dicts(
            session,
            "SELECT * FROM customer_profiles WHERE source_namespace = :ns ORDER BY id ASC",
            params,
        )
        if "customer_profiles" in tables
        else []
    )
    cust_pii = (
        _query_dicts(
            session,
            (
                "SELECT p.* FROM customer_pii_identities p "
                "JOIN customer_profiles c ON c.id = p.customer_id "
                "WHERE c.source_namespace = :ns ORDER BY p.id ASC"
            ),
            params,
        )
        if {"customer_pii_identities", "customer_profiles"} <= tables
        else []
    )
    org_locs = (
        _query_dicts(
            session,
            "SELECT * FROM org_locations WHERE source_namespace = :ns ORDER BY id ASC",
            params,
        )
        if "org_locations" in tables
        else []
    )
    users = (
        _query_dicts(
            session,
            "SELECT id, username, role, is_active, must_change_password, created_at FROM auth_users ORDER BY id ASC",
        )
        if "auth_users" in tables
        else []
    )
    cskh_convs = (
        _query_dicts(
            session,
            (
                "SELECT id, public_id, customer_account_id, location_id, subject, ticket_status, created_at "
                "FROM cskh_conversations WHERE source_namespace = :ns ORDER BY id ASC"
            ),
            params,
        )
        if "cskh_conversations" in tables
        else []
    )
    cskh_msgs_cnt = (
        int(
            session.execute(
                text(
                    "SELECT COUNT(*) FROM cskh_messages m "
                    "JOIN cskh_conversations c ON c.id = m.conversation_id "
                    "WHERE c.source_namespace = :ns"
                ),
                params,
            ).scalar()
            or 0
        )
        if {"cskh_messages", "cskh_conversations"} <= tables
        else 0
    )

    customers_org_hash = _hash_rows_canonical(
        [
            {"part": "sf_cust", "sha": _hash_rows_canonical(sf_cust)},
            {"part": "sf_addr", "sha": _hash_rows_canonical(sf_addr)},
            {"part": "cust_prof", "sha": _hash_rows_canonical(cust_prof)},
            {"part": "cust_pii", "sha": _hash_rows_canonical(cust_pii)},
            {"part": "org_locs", "sha": _hash_rows_canonical(org_locs)},
            {"part": "auth_users", "sha": _hash_rows_canonical(users)},
            {"part": "cskh_convs", "sha": _hash_rows_canonical(cskh_convs)},
            {"part": "cskh_msgs_cnt", "cnt": cskh_msgs_cnt},
        ]
    )

    return PreservationBundle(
        source_namespace=source_namespace,
        captured_at=_utc_now().isoformat(),
        products=products_snap,
        prices=prices_snap,
        inventory=inventory_snap,
        customers_org=CustomerOrgPreservationSnapshot(
            storefront_customers_count=len(sf_cust),
            storefront_addresses_count=len(sf_addr),
            customer_profiles_count=len(cust_prof),
            customer_pii_count=len(cust_pii),
            org_locations_count=len(org_locs),
            auth_users_count=len(users),
            cskh_conversations_count=len(cskh_convs),
            cskh_messages_count=cskh_msgs_cnt,
            customers_org_sha256=customers_org_hash,
        ),
    )


def _matching_scoped_model_dirs(models_dir: Path, source_namespace: str, default_ns: str) -> list[Path]:
    runs_root = models_dir / "scoped" / "runs"
    if not runs_root.is_dir():
        return []
    matched: list[Path] = []
    for d in sorted(runs_root.iterdir(), key=lambda p: p.name):
        if not d.is_dir() or d.name.startswith("."):
            continue
        mf = d / "suite_manifest.json"
        if not mf.is_file():
            continue
        try:
            payload = json.loads(mf.read_text(encoding="utf-8"))
            run_ns = (payload.get("source_namespace") or "").strip() or default_ns
            if run_ns == source_namespace:
                matched.append(d)
        except Exception:
            continue
    return matched


def inspect_revenue_state(
    session: Session,
    *,
    settings: Settings,
    source_namespace: str,
) -> RevenueStateSummary:
    """Inspect all operational, online, POS, Gold, ML, and cache revenue sources without mutation."""
    tables = _existing_tables(session)
    params = {"ns": source_namespace}

    so_cnt = 0
    soi_cnt = 0
    so_rev = 0
    so_qty = 0
    so_cogs = 0
    so_profit = 0
    if "sales_orders" in tables:
        row = session.execute(
            text(
                "SELECT COUNT(*), COALESCE(SUM(total_revenue), 0), COALESCE(SUM(total_quantity), 0) "
                "FROM sales_orders WHERE source_namespace = :ns"
            ),
            params,
        ).one()
        so_cnt = int(row[0] or 0)
        so_rev = int(row[1] or 0)
        so_qty = int(row[2] or 0)
    if {"sales_order_items", "sales_orders"} <= tables:
        irow = session.execute(
            text(
                "SELECT COUNT(*), COALESCE(SUM(line_cogs), 0), COALESCE(SUM(line_gross_profit), 0) "
                "FROM sales_order_items i JOIN sales_orders o ON o.id = i.order_id "
                "WHERE o.source_namespace = :ns"
            ),
            params,
        ).one()
        soi_cnt = int(irow[0] or 0)
        so_cogs = int(irow[1] or 0)
        so_profit = int(irow[2] or 0)

    op_cnt = 0
    op_by_status: dict[str, int] = {}
    op_rev = 0
    op_qty = 0
    if "operational_sale_orders" in tables:
        for st, cnt, rev, qty in session.execute(
            text(
                "SELECT status, COUNT(*), COALESCE(SUM(net_revenue_amount), 0), COALESCE(SUM(total_quantity_sold), 0) "
                "FROM operational_sale_orders WHERE source_namespace = :ns GROUP BY status ORDER BY status"
            ),
            params,
        ).all():
            op_cnt += int(cnt)
            op_by_status[str(st)] = int(cnt)
            if str(st) in ("CONFIRMED", "COMPLETED"):
                op_rev += int(rev or 0)
                op_qty += int(qty or 0)

    co_cnt = 0
    co_by_status: dict[str, int] = {}
    co_paid_cnt = 0
    co_paid_rev = 0
    co_paid_qty = 0
    if "commerce_orders" in tables:
        for ost, pst, cnt, rev in session.execute(
            text(
                "SELECT order_status, payment_status, COUNT(*), COALESCE(SUM(total_payable_vnd), 0) "
                "FROM commerce_orders WHERE source_namespace = :ns "
                "GROUP BY order_status, payment_status ORDER BY order_status, payment_status"
            ),
            params,
        ).all():
            key = f"{ost}/{pst}"
            co_cnt += int(cnt)
            co_by_status[key] = int(cnt)
            if str(pst) in ("PAID", "PARTIALLY_REFUNDED") and str(ost) != "CANCELLED":
                co_paid_cnt += int(cnt)
                co_paid_rev += int(rev or 0)
        if "commerce_order_items" in tables:
            co_paid_qty = int(
                session.execute(
                    text(
                        "SELECT COALESCE(SUM(i.base_quantity), 0) "
                        "FROM commerce_order_items i JOIN commerce_orders o ON o.id = i.order_id "
                        "WHERE o.source_namespace = :ns "
                        "AND o.payment_status IN ('PAID', 'PARTIALLY_REFUNDED') "
                        "AND o.order_status <> 'CANCELLED'"
                    ),
                    params,
                ).scalar()
                or 0
            )

    active_res_cnt = 0
    if "commerce_stock_reservations" in tables:
        active_res_cnt = int(
            session.execute(
                text(
                    "SELECT COUNT(*) FROM commerce_stock_reservations "
                    "WHERE source_namespace = :ns AND status = 'ACTIVE'"
                ),
                params,
            ).scalar()
            or 0
        )

    running_jobs_cnt = 0
    if {"sales_import_jobs", "sales_import_batches"} <= tables:
        running_jobs_cnt = int(
            session.execute(
                text(
                    "SELECT COUNT(*) FROM sales_import_jobs j "
                    "JOIN sales_import_batches b ON b.id = j.batch_id "
                    "WHERE b.source_namespace = :ns AND j.status IN ('QUEUED', 'RUNNING')"
                ),
                params,
            ).scalar()
            or 0
        )

    affected_counts: dict[str, int] = {}
    for spec in _DELETE_SPECS:
        if spec.table not in tables:
            continue
        cnt = int(
            session.execute(
                text(f"SELECT COUNT(*) FROM {spec.table} WHERE {spec.where_sql}"),
                params,
            ).scalar()
            or 0
        )
        if cnt > 0:
            affected_counts[spec.table] = cnt

    unlink_counts: dict[str, int] = {}
    for uspec in _UNLINK_SPECS:
        if uspec.table not in tables:
            continue
        cnt = int(
            session.execute(
                text(f"SELECT COUNT(*) FROM {uspec.table} WHERE {uspec.where_sql}"),
                params,
            ).scalar()
            or 0
        )
        if cnt > 0:
            unlink_counts[uspec.name] = cnt

    paths = PipelinePaths.from_settings(settings)
    gold_matches_ns = False
    gold_snap_id: str | None = None
    gold_run_id: str | None = None
    gold_rev = 0
    gold_orders = 0
    gold_qty = 0
    gold_profit = 0
    if paths.published_gold_manifest_path.is_file():
        try:
            snap = load_active_gold_snapshot(paths, verify_checksums=False)
            mf_ns = (snap.manifest.source_namespace or "").strip() or settings.sales_default_namespace
            if mf_ns == source_namespace:
                gold_matches_ns = True
                gold_snap_id = snap.manifest.snapshot_id or snap.manifest.gold_run_id
                gold_run_id = snap.manifest.gold_run_id
                con = duckdb.connect(":memory:")
                try:
                    s_row = con.execute(
                        "SELECT COALESCE(total_revenue, 0), COALESCE(total_orders, 0), "
                        "COALESCE(total_quantity_sold, 0), COALESCE(total_gross_profit, 0) "
                        "FROM read_parquet(?) LIMIT 1",
                        [str(snap.summary_parquet)],
                    ).fetchone()
                    if s_row is not None:
                        gold_rev = int(s_row[0] or 0)
                        gold_orders = int(s_row[1] or 0)
                        gold_qty = int(s_row[2] or 0)
                        gold_profit = int(s_row[3] or 0)
                finally:
                    con.close()
        except Exception:
            pass

    models_dir = (settings.forecast_models_dir or DEFAULT_MODELS_DIR).resolve()
    root_ptr_exists = (models_dir / "active_model.json").is_file()
    scoped_ptr_file = models_dir / "scoped" / "active_scoped_suite.json"
    scoped_ptr_matches = False
    if scoped_ptr_file.is_file():
        if gold_matches_ns or source_namespace == settings.sales_default_namespace:
            scoped_ptr_matches = True
    scoped_dirs = _matching_scoped_model_dirs(
        models_dir, source_namespace, settings.sales_default_namespace
    )

    blockers: list[str] = []
    if active_res_cnt > 0:
        blockers.append(
            f"Phát hiện {active_res_cnt} bản ghi giữ hàng online đang ACTIVE trong {source_namespace}; "
            "từ chối reset để không làm thay đổi reserved_quantity."
        )
    if running_jobs_cnt > 0:
        blockers.append(
            f"Phát hiện {running_jobs_cnt} tiến trình nhập doanh thu đang QUEUED/RUNNING trong {source_namespace}."
        )

    return RevenueStateSummary(
        source_namespace=source_namespace,
        sales_orders_count=so_cnt,
        sales_order_items_count=soi_cnt,
        sales_orders_revenue_vnd=so_rev,
        sales_orders_units_sold=so_qty,
        sales_orders_cogs_vnd=so_cogs,
        sales_orders_gross_profit_vnd=so_profit,
        operational_sale_orders_count=op_cnt,
        operational_sale_orders_by_status=op_by_status,
        operational_sale_completed_revenue_vnd=op_rev,
        operational_sale_completed_units_sold=op_qty,
        commerce_orders_count=co_cnt,
        commerce_orders_by_status=co_by_status,
        commerce_paid_orders_count=co_paid_cnt,
        commerce_paid_revenue_vnd=co_paid_rev,
        commerce_paid_units_sold=co_paid_qty,
        active_stock_reservations_count=active_res_cnt,
        running_sales_import_jobs_count=running_jobs_cnt,
        gold_matches_namespace=gold_matches_ns,
        gold_snapshot_id=gold_snap_id,
        gold_run_id=gold_run_id,
        gold_total_revenue_vnd=gold_rev,
        gold_total_orders=gold_orders,
        gold_total_units_sold=gold_qty,
        gold_total_gross_profit_vnd=gold_profit,
        ml_active_root_pointer_exists=root_ptr_exists and (
            gold_matches_ns or source_namespace == settings.sales_default_namespace
        ),
        ml_active_scoped_pointer_exists=scoped_ptr_matches,
        ml_scoped_run_dirs_for_namespace=len(scoped_dirs),
        affected_table_counts=affected_counts,
        unlink_fk_counts=unlink_counts,
        constraint_blockers=blockers,
    )


def clear_all_revenue_caches() -> None:
    """Invalidate all in-process catalog, search, and forecast research caches."""
    try:
        from app.modules.commerce.search_utils import SUGGEST_SEARCH_CACHE, invalidate_catalog_cache

        invalidate_catalog_cache()
        SUGGEST_SEARCH_CACHE.clear()
    except Exception:
        pass
    try:
        from app.ml.research_service import _READONLY_WORKSPACE_CACHE

        _READONLY_WORKSPACE_CACHE.clear()
    except Exception:
        pass


def _publish_empty_gold_baseline(
    session: Session,
    *,
    settings: Settings,
    source_namespace: str,
    classification: DataClassification,
    currency: str,
) -> LineageRecord:
    """Publish a schema-valid 0-row Gold baseline snapshot without deleting historical Bronze/Silver."""
    paths = PipelinePaths.from_settings(settings)
    paths.ensure_directories()

    stage_csv_dir = paths.gold_staging_dir / f"empty_baseline_{secrets.token_hex(5)}"
    stage_csv_dir.mkdir(parents=True, exist_ok=True)
    empty_csv = stage_csv_dir / "operational_sales_empty_baseline.csv"
    try:
        with empty_csv.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(
                [
                    "order_id",
                    "order_date",
                    "product_id",
                    "product_name",
                    "category",
                    "quantity",
                    "unit_price",
                    "line_revenue",
                    "channel",
                    "currency",
                    "location_id",
                    "location_code",
                    "location_name",
                    "location_type",
                    "unit_cost",
                    "line_cogs",
                    "line_gross_profit",
                    "cost_basis_source",
                ]
            )

        bronze = ingest_csv_to_bronze(
            source_path=empty_csv,
            paths=paths,
            data_classification=classification,
            force_new_batch=True,
            source_name_override=f"sales_operational_reset:{source_namespace}",
        )
        silver = transform_bronze_to_silver(
            bronze=bronze,
            paths=paths,
            max_rejection_rate=0.0,
            allow_empty_baseline=True,
        )
        if not silver.quality_report.quality_gate_passed:
            raise RuntimeError(
                silver.quality_report.failure_reason
                or "Empty baseline Silver quality gate failed."
            )

        tables = _existing_tables(session)
        if "data_contract_versions" in tables:
            from app.modules.quality.service import enforce_active_contract_on_silver

            ok, reason = enforce_active_contract_on_silver(
                session,
                source_namespace=source_namespace,
                silver=silver,
                paths=paths,
            )
            if not ok:
                raise RuntimeError(reason or "Empty baseline failed active Silver contract.")

        next_version = 1
        state_row: SalesPublishState | None = None
        if "sales_publish_state" in tables:
            state_row = session.scalar(
                select(SalesPublishState)
                .where(
                    SalesPublishState.source_namespace == source_namespace,
                    SalesPublishState.currency == currency,
                    SalesPublishState.data_classification == classification,
                )
                .with_for_update()
            )
            if state_row is not None:
                next_version = max(int(state_row.data_version), int(state_row.published_version)) + 1

        snapshot_id = f"snap_{secrets.token_hex(10)}"
        lineage = build_and_publish_gold(
            bronze=bronze,
            silver=silver,
            paths=paths,
            expected_totals=(0, 0, 0),
            source_namespace=source_namespace,
            snapshot_id=snapshot_id,
            snapshot_version=next_version,
            source_origin="postgresql_sales",
            allow_empty_baseline=True,
        )

        now = _utc_now()
        if "sales_publish_state" in tables:
            if state_row is None:
                state_row = SalesPublishState(
                    source_namespace=source_namespace,
                    currency=currency,
                    data_classification=classification,
                    data_version=next_version,
                    published_version=next_version,
                    published_gold_run_id=lineage.gold_run_id,
                    published_snapshot_id=snapshot_id,
                    published_at=now,
                    active_publisher_lease_token=None,
                    active_publisher_lease_expires_at=None,
                    updated_at=now,
                )
                session.add(state_row)
            else:
                state_row.data_version = next_version
                state_row.published_version = next_version
                state_row.published_gold_run_id = lineage.gold_run_id
                state_row.published_snapshot_id = snapshot_id
                state_row.published_at = now
                state_row.active_publisher_lease_token = None
                state_row.active_publisher_lease_expires_at = None
                state_row.updated_at = now
            session.flush()

        return lineage
    finally:
        shutil.rmtree(stage_csv_dir, ignore_errors=True)


def preview_revenue_reset(
    *,
    settings: Settings,
    source_namespace: str | None = None,
) -> RevenueResetRunReport:
    """Dry-run inspection reporting exact revenue to clear and catalog/inventory to preserve."""
    profile = resolve_sales_source_profile(settings, None)
    ns = (source_namespace or profile.source_namespace).strip()
    started = _utc_now().isoformat()
    run_id = f"revreset_preview_{_utc_now().strftime('%Y%m%dT%H%M%SZ')}_{secrets.token_hex(4)}"

    engine = get_engine(settings.database_url)
    with engine.connect() as conn:
        with Session(conn, expire_on_commit=False) as session:
            before_pres = capture_preservation_bundle(session, source_namespace=ns)
            before_rev = inspect_revenue_state(session, settings=settings, source_namespace=ns)
            session.rollback()

    return RevenueResetRunReport(
        reset_run_id=run_id,
        status="PREVIEW",
        mode="DRY_RUN",
        source_namespace=ns,
        idempotency_key=None,
        noop_already_clean=before_rev.is_clean_zero,
        started_at=started,
        finished_at=_utc_now().isoformat(),
        archive_dir=None,
        manifest_path=None,
        manifest_sha256=None,
        before_revenue=asdict(before_rev),
        after_revenue=None,
        before_preservation=asdict(before_pres),
        after_preservation=None,
        preservation_diffs=[],
        archived_tables={},
        unlinked_fks=dict(before_rev.unlink_fk_counts),
        archived_files=[],
        published_empty_gold_snapshot_id=None,
        published_empty_gold_run_id=None,
        audit_event_public_id=None,
        notes=[
            "Dry-run hoàn tất: không có thay đổi nào được ghi vào cơ sở dữ liệu hoặc đĩa.",
            "stock_ledger_entries và stock_balances được giữ nguyên 100% để bảo toàn phương trình tồn kho.",
        ],
    )


def _find_succeeded_idempotent_run(
    backup_root: Path,
    *,
    source_namespace: str,
    idempotency_key: str,
) -> Path | None:
    if not backup_root.is_dir():
        return None
    for child in sorted(backup_root.iterdir(), key=lambda p: p.name, reverse=True):
        if not child.is_dir():
            continue
        mf = child / "run_manifest.json"
        if not mf.is_file():
            continue
        try:
            data = json.loads(mf.read_text(encoding="utf-8"))
            if (
                data.get("source_namespace") == source_namespace
                and data.get("idempotency_key") == idempotency_key
                and data.get("status") == "SUCCEEDED"
            ):
                return mf
        except Exception:
            continue
    return None


def apply_revenue_reset(
    *,
    settings: Settings,
    backup_root: Path,
    source_namespace: str | None = None,
    idempotency_key: str | None = None,
    actor_username: str = "system_admin",
    fail_before_commit_hook: Callable[[], None] | None = None,
) -> RevenueResetRunReport:
    """Execute atomic, reversible revenue reset with full row-level archival and SHA-256 verification."""
    profile = resolve_sales_source_profile(settings, None)
    ns = (source_namespace or profile.source_namespace).strip()
    backup_root = backup_root.resolve()
    backup_root.mkdir(parents=True, exist_ok=True)
    started = _utc_now().isoformat()

    if idempotency_key:
        prev_mf = _find_succeeded_idempotent_run(
            backup_root, source_namespace=ns, idempotency_key=idempotency_key
        )
        if prev_mf is not None:
            prev_data = json.loads(prev_mf.read_text(encoding="utf-8"))
            engine = get_engine(settings.database_url)
            with engine.connect() as conn:
                with Session(conn, expire_on_commit=False) as session:
                    cur_pres = capture_preservation_bundle(session, source_namespace=ns)
                    cur_rev = inspect_revenue_state(session, settings=settings, source_namespace=ns)
                    session.rollback()
            if cur_rev.is_clean_zero:
                return RevenueResetRunReport(
                    reset_run_id=str(prev_data["reset_run_id"]),
                    status="SUCCEEDED",
                    mode="APPLY",
                    source_namespace=ns,
                    idempotency_key=idempotency_key,
                    noop_already_clean=True,
                    started_at=started,
                    finished_at=_utc_now().isoformat(),
                    archive_dir=str(prev_mf.parent),
                    manifest_path=str(prev_mf),
                    manifest_sha256=compute_file_sha256(prev_mf),
                    before_revenue=asdict(cur_rev),
                    after_revenue=asdict(cur_rev),
                    before_preservation=asdict(cur_pres),
                    after_preservation=asdict(cur_pres),
                    preservation_diffs=[],
                    archived_tables=prev_data.get("archived_tables", {}),
                    unlinked_fks=prev_data.get("unlinked_fks", {}),
                    archived_files=prev_data.get("archived_files", []),
                    published_empty_gold_snapshot_id=prev_data.get("published_empty_gold_snapshot_id"),
                    published_empty_gold_run_id=prev_data.get("published_empty_gold_run_id"),
                    audit_event_public_id=prev_data.get("audit_event_public_id"),
                    notes=["Idempotent re-run: khóa idempotency đã hoàn tất trước đó, không ghi trùng archive."],
                )

    run_id = f"revreset_{_utc_now().strftime('%Y%m%dT%H%M%SZ')}_{secrets.token_hex(4)}"
    run_dir = backup_root / run_id
    rows_dir = run_dir / "archived_rows"
    files_dir = run_dir / "archived_files"
    models_archive_dir = run_dir / "archived_models"
    manifest_path = run_dir / "run_manifest.json"

    paths = PipelinePaths.from_settings(settings)
    models_dir = (settings.forecast_models_dir or DEFAULT_MODELS_DIR).resolve()

    moved_files: list[tuple[Path, Path]] = []
    backed_up_gold_manifest_bytes: bytes | None = None
    backed_up_quality_report_bytes: bytes | None = None
    gold_was_swapped = False
    new_gold_version_dir: Path | None = None

    engine = get_engine(settings.database_url)
    with engine.connect() as conn:
        trans = conn.begin()
        session = Session(bind=conn, expire_on_commit=False)
        try:
            session.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
                {"lock_key": f"revenue_reset:{ns}"},
            )
            before_pres = capture_preservation_bundle(session, source_namespace=ns)
            before_rev = inspect_revenue_state(session, settings=settings, source_namespace=ns)

            if before_rev.constraint_blockers:
                raise ValueError("; ".join(before_rev.constraint_blockers))

            # Idempotent no-op when namespace is already completely at 0 revenue
            if before_rev.is_clean_zero:
                trans.rollback()
                clear_all_revenue_caches()
                return RevenueResetRunReport(
                    reset_run_id=run_id,
                    status="SUCCEEDED",
                    mode="APPLY",
                    source_namespace=ns,
                    idempotency_key=idempotency_key,
                    noop_already_clean=True,
                    started_at=started,
                    finished_at=_utc_now().isoformat(),
                    archive_dir=None,
                    manifest_path=None,
                    manifest_sha256=None,
                    before_revenue=asdict(before_rev),
                    after_revenue=asdict(before_rev),
                    before_preservation=asdict(before_pres),
                    after_preservation=asdict(before_pres),
                    preservation_diffs=[],
                    archived_tables={},
                    unlinked_fks={},
                    archived_files=[],
                    published_empty_gold_snapshot_id=before_rev.gold_snapshot_id,
                    published_empty_gold_run_id=before_rev.gold_run_id,
                    audit_event_public_id=None,
                    notes=["Idempotent re-run: dữ liệu doanh thu đã ở trạng thái 0, không tạo archive trùng."],
                )

            run_dir.mkdir(parents=True, exist_ok=False)
            rows_dir.mkdir(parents=True, exist_ok=True)
            files_dir.mkdir(parents=True, exist_ok=True)
            models_archive_dir.mkdir(parents=True, exist_ok=True)

            _atomic_write_json(
                manifest_path,
                {
                    "reset_run_id": run_id,
                    "status": "RUNNING",
                    "source_namespace": ns,
                    "idempotency_key": idempotency_key,
                    "started_at": started,
                    "before_revenue": asdict(before_rev),
                    "before_preservation": asdict(before_pres),
                },
            )

            tables = _existing_tables(session)
            params = {"ns": ns}

            # Archive pre-reset sales_publish_state rows for exact rollback
            pub_state_rows = (
                _query_dicts(
                    session,
                    "SELECT * FROM sales_publish_state WHERE source_namespace = :ns ORDER BY id ASC",
                    params,
                )
                if "sales_publish_state" in tables
                else []
            )
            _atomic_write_json(
                run_dir / "pre_sales_publish_state.json",
                [{k: _encode_cell(v) for k, v in r.items()} for r in pub_state_rows],
            )

            # 1. Archive & unlink nullable cross-domain FKs (e.g. preserving CSKH chat threads!)
            unlinked_archive: dict[str, list[dict[str, Any]]] = {}
            unlinked_counts: dict[str, int] = {}
            for uspec in _UNLINK_SPECS:
                if uspec.table not in tables:
                    continue
                u_rows = _query_dicts(
                    session,
                    f"SELECT {uspec.pk_col} AS pk, {uspec.fk_col} AS fk_val "
                    f"FROM {uspec.table} WHERE {uspec.where_sql} ORDER BY {uspec.pk_col} ASC",
                    params,
                )
                if not u_rows:
                    continue
                unlinked_archive[uspec.name] = [
                    {
                        "table": uspec.table,
                        "pk_col": uspec.pk_col,
                        "fk_col": uspec.fk_col,
                        "pk": _encode_cell(r["pk"]),
                        "fk_val": _encode_cell(r["fk_val"]),
                    }
                    for r in u_rows
                ]
                unlinked_counts[uspec.name] = len(u_rows)
                session.execute(
                    text(f"UPDATE {uspec.table} SET {uspec.fk_col} = NULL WHERE {uspec.where_sql}"),
                    params,
                )
            _atomic_write_json(run_dir / "unlinked_fks.json", unlinked_archive)

            # Collect cached report export artifact paths before deleting report_export_runs rows
            report_files_to_archive: list[str] = []
            if "report_export_runs" in tables:
                rep_rows = _query_dicts(
                    session,
                    "SELECT artifact_relpath FROM report_export_runs "
                    "WHERE source_namespace = :ns "
                    "AND report_type NOT IN ('current_inventory', 'data_quality_lineage') "
                    "AND artifact_relpath IS NOT NULL",
                    params,
                )
                report_files_to_archive = [
                    str(r["artifact_relpath"]) for r in rep_rows if r.get("artifact_relpath")
                ]

            # 2. Archive every scoped row to JSONL (+ SHA-256) and DELETE in strict child-before-parent order
            archived_tables_meta: dict[str, dict[str, Any]] = {}
            for idx, dspec in enumerate(_DELETE_SPECS):
                if dspec.table not in tables:
                    continue
                rows = _query_dicts(
                    session,
                    f"SELECT * FROM {dspec.table} WHERE {dspec.where_sql} ORDER BY {dspec.order_by}",
                    params,
                )
                if not rows:
                    continue
                jsonl_name = f"{idx:02d}_{dspec.table}.jsonl"
                jsonl_path = rows_dir / jsonl_name
                buf_lines: list[str] = []
                for row in rows:
                    encoded_row = {k: _encode_cell(v) for k, v in row.items()}
                    buf_lines.append(
                        json.dumps(encoded_row, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                    )
                raw_bytes = ("\n".join(buf_lines) + "\n").encode("utf-8")
                sha = _atomic_write_bytes(jsonl_path, raw_bytes)
                del_res = session.execute(
                    text(f"DELETE FROM {dspec.table} WHERE {dspec.where_sql}"),
                    params,
                )
                deleted_cnt = int(del_res.rowcount or 0)
                if deleted_cnt != len(rows):
                    raise RuntimeError(
                        f"Rowcount mismatch when clearing {dspec.table}: archived={len(rows)} deleted={deleted_cnt}"
                    )
                archived_tables_meta[dspec.table] = {
                    "order_index": idx,
                    "row_count": len(rows),
                    "file": f"archived_rows/{jsonl_name}",
                    "sha256": sha,
                }

            session.flush()

            if fail_before_commit_hook is not None:
                fail_before_commit_hook()

            # 3. Backup & swap active Gold manifest ONLY if active Gold belongs to this namespace
            archived_files_meta: list[dict[str, Any]] = []
            should_swap_gold = before_rev.gold_matches_namespace or (
                not paths.published_gold_manifest_path.is_file()
                and ns == settings.sales_default_namespace
            )
            published_lineage: LineageRecord | None = None
            if should_swap_gold:
                if paths.published_gold_manifest_path.is_file():
                    backed_up_gold_manifest_bytes = paths.published_gold_manifest_path.read_bytes()
                    g_bak = files_dir / "published_gold_manifest.before.json"
                    g_sha = _atomic_write_bytes(g_bak, backed_up_gold_manifest_bytes)
                    archived_files_meta.append(
                        {
                            "kind": "gold_manifest_copy",
                            "original_path": str(paths.published_gold_manifest_path),
                            "archive_relpath": "archived_files/published_gold_manifest.before.json",
                            "sha256": g_sha,
                        }
                    )
                if paths.latest_quality_report_path.is_file():
                    backed_up_quality_report_bytes = paths.latest_quality_report_path.read_bytes()
                    q_bak = files_dir / "latest_quality_report.before.json"
                    q_sha = _atomic_write_bytes(q_bak, backed_up_quality_report_bytes)
                    archived_files_meta.append(
                        {
                            "kind": "quality_report_copy",
                            "original_path": str(paths.latest_quality_report_path),
                            "archive_relpath": "archived_files/latest_quality_report.before.json",
                            "sha256": q_sha,
                        }
                    )

                eff_cls: DataClassification = profile.data_classification
                eff_curr = profile.currency
                if pub_state_rows:
                    eff_cls = str(pub_state_rows[0]["data_classification"])  # type: ignore[assignment]
                    eff_curr = str(pub_state_rows[0]["currency"])

                published_lineage = _publish_empty_gold_baseline(
                    session,
                    settings=settings,
                    source_namespace=ns,
                    classification=eff_cls,
                    currency=eff_curr,
                )
                gold_was_swapped = True
                if published_lineage.gold_version_dir_relpath:
                    new_gold_version_dir = paths.lakehouse_dir / published_lineage.gold_version_dir_relpath

            # 4. Move namespace-scoped ML pointers & scoped run dirs into archive so disk sync cannot resurrect old forecasts
            ml_candidates: list[Path] = []
            if should_swap_gold:
                for rel_p in (
                    Path("active_model.json"),
                    Path("rollback_pointer.json"),
                    Path("scoped") / "active_scoped_suite.json",
                    Path("scoped") / "rollback_scoped_suite.json",
                ):
                    cand = models_dir / rel_p
                    if cand.is_file():
                        ml_candidates.append(cand)
            for sdir in _matching_scoped_model_dirs(models_dir, ns, settings.sales_default_namespace):
                ml_candidates.append(sdir)

            for src_path in ml_candidates:
                rel_from_models = src_path.relative_to(models_dir)
                dst_path = models_archive_dir / rel_from_models
                dst_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src_path), str(dst_path))
                moved_files.append((src_path, dst_path))
                archived_files_meta.append(
                    {
                        "kind": "moved_model_artifact",
                        "original_path": str(src_path),
                        "archive_relpath": f"archived_models/{rel_from_models.as_posix()}",
                        "is_dir": dst_path.is_dir(),
                        "sha256": compute_file_sha256(dst_path) if dst_path.is_file() else None,
                    }
                )

            # Archive cached revenue report export files if present under data_dir
            for rel_rep in report_files_to_archive:
                clean_rel = Path(rel_rep)
                if clean_rel.is_absolute() or ".." in clean_rel.parts:
                    continue
                for base_root in (paths.lakehouse_dir.parent, paths.lakehouse_dir):
                    cand_rep = (base_root / clean_rel).resolve()
                    try:
                        cand_rep.relative_to(base_root.resolve())
                    except ValueError:
                        continue
                    if cand_rep.is_file():
                        dst_rep = files_dir / "reports" / clean_rel
                        dst_rep.parent.mkdir(parents=True, exist_ok=True)
                        shutil.move(str(cand_rep), str(dst_rep))
                        moved_files.append((cand_rep, dst_rep))
                        archived_files_meta.append(
                            {
                                "kind": "moved_report_export",
                                "original_path": str(cand_rep),
                                "archive_relpath": f"archived_files/reports/{clean_rel.as_posix()}",
                                "is_dir": False,
                                "sha256": compute_file_sha256(dst_rep),
                            }
                        )
                        break

            # 5. Verify 100% preservation parity and 0-revenue invariants INSIDE transaction before commit!
            after_pres = capture_preservation_bundle(session, source_namespace=ns)
            diffs = before_pres.parity_diffs(after_pres)
            if diffs:
                raise RuntimeError(
                    "Phát hiện sai lệch dữ liệu sản phẩm/giá/tồn kho/tài khoản sau khi xóa doanh thu: "
                    + "; ".join(diffs)
                )

            after_rev = inspect_revenue_state(session, settings=settings, source_namespace=ns)
            if not after_rev.is_clean_zero:
                raise RuntimeError(
                    f"Đối soát sau reset chưa về 0 hoàn toàn cho namespace={ns}: {asdict(after_rev)}"
                )

            audit_pub_id: str | None = None
            if "central_audit_events" in tables:
                audit_ev = record_central_audit_event(
                    session,
                    source_namespace=ns,
                    event_domain="OPERATIONS",
                    event_action="REVENUE_RESET_PRESERVE_CATALOG_STOCK",
                    severity="HIGH",
                    actor_username=actor_username,
                    actor_role="admin",
                    target_type="NAMESPACE_REVENUE",
                    target_id=run_id,
                    outcome="SUCCEEDED",
                    summary_vi=(
                        f"Xóa toàn bộ doanh thu đã ghi nhận trong {ns} (mã phiên {run_id}), "
                        f"bảo toàn 100% {after_pres.products.product_count} sản phẩm và "
                        f"{after_pres.inventory.total_on_hand_qty} đơn vị tồn kho."
                    ),
                    details={
                        "reset_run_id": run_id,
                        "cleared_sales_orders": before_rev.sales_orders_count,
                        "cleared_revenue_vnd": before_rev.sales_orders_revenue_vnd,
                        "preserved_products": after_pres.products.product_count,
                        "preserved_on_hand_qty": after_pres.inventory.total_on_hand_qty,
                        "empty_gold_snapshot_id": (
                            published_lineage.snapshot_id if published_lineage else None
                        ),
                    },
                )
                session.flush()
                audit_pub_id = audit_ev.public_id

            trans.commit()
            clear_all_revenue_caches()

            finished = _utc_now().isoformat()
            report = RevenueResetRunReport(
                reset_run_id=run_id,
                status="SUCCEEDED",
                mode="APPLY",
                source_namespace=ns,
                idempotency_key=idempotency_key,
                noop_already_clean=False,
                started_at=started,
                finished_at=finished,
                archive_dir=str(run_dir),
                manifest_path=str(manifest_path),
                manifest_sha256=None,
                before_revenue=asdict(before_rev),
                after_revenue=asdict(after_rev),
                before_preservation=asdict(before_pres),
                after_preservation=asdict(after_pres),
                preservation_diffs=[],
                archived_tables=archived_tables_meta,
                unlinked_fks=unlinked_counts,
                archived_files=archived_files_meta,
                published_empty_gold_snapshot_id=(
                    published_lineage.snapshot_id if published_lineage else None
                ),
                published_empty_gold_run_id=(
                    published_lineage.gold_run_id if published_lineage else None
                ),
                audit_event_public_id=audit_pub_id,
                notes=[
                    "Đã xóa và lưu trữ an toàn toàn bộ dữ liệu doanh thu đang hoạt động.",
                    "Đã đối chiếu SHA-256 khớp 100% cho sản phẩm, giá bán, khuyến mãi, tồn kho, sổ cái kho và khách hàng.",
                ],
            )
            mf_sha = _atomic_write_json(manifest_path, asdict(report))
            report.manifest_sha256 = mf_sha
            return report

        except Exception as exc:
            if trans.is_active:
                trans.rollback()
            # Restore any moved files & Gold pointers if failure happened after file swap
            for orig_path, moved_dst in reversed(moved_files):
                if moved_dst.exists() and not orig_path.exists():
                    orig_path.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(moved_dst), str(orig_path))
            if gold_was_swapped:
                if backed_up_gold_manifest_bytes is not None:
                    _atomic_write_bytes(paths.published_gold_manifest_path, backed_up_gold_manifest_bytes)
                elif paths.published_gold_manifest_path.is_file():
                    paths.published_gold_manifest_path.unlink(missing_ok=True)
                if backed_up_quality_report_bytes is not None:
                    _atomic_write_bytes(paths.latest_quality_report_path, backed_up_quality_report_bytes)
                if new_gold_version_dir is not None and new_gold_version_dir.exists():
                    shutil.rmtree(new_gold_version_dir, ignore_errors=True)
            if run_dir.is_dir():
                _atomic_write_json(
                    manifest_path,
                    {
                        "reset_run_id": run_id,
                        "status": "FAILED",
                        "source_namespace": ns,
                        "started_at": started,
                        "finished_at": _utc_now().isoformat(),
                        "error_type": type(exc).__name__,
                        "error_message": str(exc)[:500],
                    },
                )
            raise
        finally:
            session.close()


def rollback_revenue_reset(
    *,
    settings: Settings,
    run_dir: Path,
    actor_username: str = "system_admin",
) -> RevenueResetRunReport:
    """Atomically restore all archived DB rows, FK links, Gold manifest pointer, and ML model pointers."""
    run_dir = run_dir.resolve()
    manifest_path = run_dir / "run_manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Không tìm thấy run_manifest.json tại {run_dir}")

    manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
    status_cur = manifest_data.get("status")
    if status_cur == "ROLLED_BACK":
        raise ValueError(f"Phiên {manifest_data.get('reset_run_id')} đã được rollback trước đó.")
    if status_cur != "SUCCEEDED":
        raise ValueError(f"Chỉ có thể rollback phiên có trạng thái SUCCEEDED (hiện tại: {status_cur}).")

    ns = str(manifest_data["source_namespace"])
    run_id = str(manifest_data["reset_run_id"])
    started = _utc_now().isoformat()

    archived_tables: dict[str, dict[str, Any]] = manifest_data.get("archived_tables", {})
    # Verify all JSONL archive SHA-256 checksums BEFORE starting transaction
    ordered_restores = sorted(
        archived_tables.items(),
        key=lambda kv: int(kv[1]["order_index"]),
        reverse=True,  # Parent-before-child!
    )
    parsed_table_rows: list[tuple[str, list[dict[str, Any]]]] = []
    for table_name, meta in ordered_restores:
        f_path = run_dir / str(meta["file"])
        if not f_path.is_file():
            raise FileNotFoundError(f"Thiếu tệp archive {f_path}")
        if compute_file_sha256(f_path) != meta["sha256"]:
            raise ValueError(f"Sai mã băm SHA-256 của tệp archive {f_path}")
        rows: list[dict[str, Any]] = []
        with f_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                raw_obj = json.loads(line)
                rows.append({k: _decode_cell(v) for k, v in raw_obj.items()})
        parsed_table_rows.append((table_name, rows))

    unlinked_path = run_dir / "unlinked_fks.json"
    unlinked_data: dict[str, list[dict[str, Any]]] = (
        json.loads(unlinked_path.read_text(encoding="utf-8")) if unlinked_path.is_file() else {}
    )
    pre_pub_path = run_dir / "pre_sales_publish_state.json"
    pre_pub_rows: list[dict[str, Any]] = []
    if pre_pub_path.is_file():
        for item in json.loads(pre_pub_path.read_text(encoding="utf-8")):
            pre_pub_rows.append({k: _decode_cell(v) for k, v in item.items()})

    engine = get_engine(settings.database_url)
    with engine.connect() as conn:
        trans = conn.begin()
        session = Session(bind=conn, expire_on_commit=False)
        try:
            session.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
                {"lock_key": f"revenue_reset:{ns}"},
            )
            before_pres = capture_preservation_bundle(session, source_namespace=ns)
            before_rev = inspect_revenue_state(session, settings=settings, source_namespace=ns)
            tables = _existing_tables(session)

            # 1. Insert archived rows in parent-before-child order
            for table_name, rows in parsed_table_rows:
                if not rows or table_name not in tables:
                    continue
                cols = list(rows[0].keys())
                col_list_sql = ", ".join(f'"{c}"' for c in cols)
                bind_list_sql = ", ".join(f":{c}" for c in cols)
                stmt = text(f'INSERT INTO "{table_name}" ({col_list_sql}) VALUES ({bind_list_sql})')
                session.execute(stmt, rows)
                if "id" in cols:
                    session.execute(
                        text(
                            f"""
                            SELECT setval(
                                pg_get_serial_sequence(:tname, 'id'),
                                GREATEST(COALESCE((SELECT MAX(id) FROM "{table_name}"), 1), 1),
                                true
                            )
                            WHERE pg_get_serial_sequence(:tname, 'id') IS NOT NULL
                            """
                        ),
                        {"tname": table_name},
                    )

            # 2. Restore unlinked FKs
            for _, entries in unlinked_data.items():
                for entry in entries:
                    tname = str(entry["table"])
                    if tname not in tables:
                        continue
                    pk_col = str(entry["pk_col"])
                    fk_col = str(entry["fk_col"])
                    session.execute(
                        text(f'UPDATE "{tname}" SET "{fk_col}" = :fk_val WHERE "{pk_col}" = :pk'),
                        {
                            "fk_val": _decode_cell(entry["fk_val"]),
                            "pk": _decode_cell(entry["pk"]),
                        },
                    )

            # 3. Restore pre-reset sales_publish_state for namespace
            if "sales_publish_state" in tables:
                session.execute(
                    text("DELETE FROM sales_publish_state WHERE source_namespace = :ns"),
                    {"ns": ns},
                )
                if pre_pub_rows:
                    cols = list(pre_pub_rows[0].keys())
                    col_list_sql = ", ".join(f'"{c}"' for c in cols)
                    bind_list_sql = ", ".join(f":{c}" for c in cols)
                    session.execute(
                        text(f"INSERT INTO sales_publish_state ({col_list_sql}) VALUES ({bind_list_sql})"),
                        pre_pub_rows,
                    )

            session.flush()

            # 4. Restore Gold manifest, quality report, ML pointers, and report export files
            for fmeta in reversed(manifest_data.get("archived_files", [])):
                kind = fmeta.get("kind")
                orig = Path(str(fmeta["original_path"]))
                arch = run_dir / str(fmeta["archive_relpath"])
                if kind in ("gold_manifest_copy", "quality_report_copy") and arch.is_file():
                    _atomic_write_bytes(orig, arch.read_bytes())
                elif kind in ("moved_model_artifact", "moved_report_export") and arch.exists():
                    orig.parent.mkdir(parents=True, exist_ok=True)
                    if orig.exists():
                        if orig.is_dir():
                            shutil.rmtree(orig)
                        else:
                            orig.unlink()
                    shutil.move(str(arch), str(orig))

            after_pres = capture_preservation_bundle(session, source_namespace=ns)
            diffs = before_pres.parity_diffs(after_pres)
            if diffs:
                raise RuntimeError(
                    "Phát hiện sai lệch sản phẩm/giá/tồn kho khi rollback: " + "; ".join(diffs)
                )

            after_rev = inspect_revenue_state(session, settings=settings, source_namespace=ns)
            expected_orders = int(manifest_data["before_revenue"]["sales_orders_count"])
            expected_rev = int(manifest_data["before_revenue"]["sales_orders_revenue_vnd"])
            if (
                after_rev.sales_orders_count != expected_orders
                or after_rev.sales_orders_revenue_vnd != expected_rev
            ):
                raise RuntimeError(
                    f"Đối soát rollback không khớp số liệu trước reset: "
                    f"orders={after_rev.sales_orders_count}/{expected_orders}, "
                    f"rev={after_rev.sales_orders_revenue_vnd}/{expected_rev}"
                )

            audit_pub_id: str | None = None
            if "central_audit_events" in tables:
                ev = record_central_audit_event(
                    session,
                    source_namespace=ns,
                    event_domain="OPERATIONS",
                    event_action="REVENUE_RESET_ROLLED_BACK",
                    severity="HIGH",
                    actor_username=actor_username,
                    actor_role="admin",
                    target_type="NAMESPACE_REVENUE",
                    target_id=run_id,
                    outcome="SUCCEEDED",
                    summary_vi=(
                        f"Khôi phục hoàn chỉnh dữ liệu doanh thu từ phiên {run_id} trong {ns} "
                        f"({after_rev.sales_orders_count} đơn, {after_rev.sales_orders_revenue_vnd} VND)."
                    ),
                    details={
                        "reset_run_id": run_id,
                        "restored_sales_orders": after_rev.sales_orders_count,
                        "restored_revenue_vnd": after_rev.sales_orders_revenue_vnd,
                    },
                )
                session.flush()
                audit_pub_id = ev.public_id

            trans.commit()
            clear_all_revenue_caches()

            manifest_data["status"] = "ROLLED_BACK"
            manifest_data["rolled_back_at"] = _utc_now().isoformat()
            manifest_data["rollback_audit_event_public_id"] = audit_pub_id
            mf_sha = _atomic_write_json(manifest_path, manifest_data)

            return RevenueResetRunReport(
                reset_run_id=run_id,
                status="ROLLED_BACK",
                mode="ROLLBACK",
                source_namespace=ns,
                idempotency_key=manifest_data.get("idempotency_key"),
                noop_already_clean=False,
                started_at=started,
                finished_at=_utc_now().isoformat(),
                archive_dir=str(run_dir),
                manifest_path=str(manifest_path),
                manifest_sha256=mf_sha,
                before_revenue=asdict(before_rev),
                after_revenue=asdict(after_rev),
                before_preservation=asdict(before_pres),
                after_preservation=asdict(after_pres),
                preservation_diffs=[],
                archived_tables=archived_tables,
                unlinked_fks={k: len(v) for k, v in unlinked_data.items()},
                archived_files=manifest_data.get("archived_files", []),
                published_empty_gold_snapshot_id=manifest_data.get("published_empty_gold_snapshot_id"),
                published_empty_gold_run_id=manifest_data.get("published_empty_gold_run_id"),
                audit_event_public_id=audit_pub_id,
                notes=["Đã khôi phục nguyên vẹn 100% doanh thu, đơn hàng, Gold manifest và con trỏ dự báo."],
            )
        except Exception:
            if trans.is_active:
                trans.rollback()
            raise
        finally:
            session.close()
