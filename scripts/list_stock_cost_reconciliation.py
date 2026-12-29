"""Read-only list of stock costs that need a person's decision. It never changes data.

Run it before and after applying migration 20261231_0064 (checks that need its columns are skipped before it):
    python scripts/run-with-env.py python scripts/list_stock_cost_reconciliation.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import sqlalchemy as sa

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTAINER_APP_DIR = Path("/app")
API_ROOT = CONTAINER_APP_DIR if (CONTAINER_APP_DIR / "app").is_dir() else (REPO_ROOT / "services" / "api")
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.core.config import get_settings  # noqa: E402
from app.db.session import session_scope  # noqa: E402
from app.modules.sales.profiles import resolve_sales_source_profile  # noqa: E402

_BALANCES = """
    SELECT l.location_code, p.external_product_id AS sku, b.on_hand_quantity AS on_hand,
           b.verified_costed_quantity AS costed_units, b.verified_cost_pool_amount::text AS stock_value_vnd
    FROM stock_balances b JOIN org_locations l ON l.id = b.location_id JOIN products p ON p.id = b.product_id
    WHERE b.source_namespace = :ns AND {condition} ORDER BY l.location_code, p.external_product_id
"""
# The first two block migration 20261231_0064 until they are settled.
_ALWAYS = {
    "value_left_without_goods": _BALANCES.format(
        condition="b.verified_costed_quantity = 0 AND b.verified_cost_pool_amount <> 0"
    ),
    "more_costed_units_than_goods": _BALANCES.format(condition="b.verified_costed_quantity > b.on_hand_quantity"),
    # Can be right for free goods, so a person has to look.
    "costed_goods_with_zero_value": _BALANCES.format(
        condition="b.verified_costed_quantity > 0 AND b.verified_cost_pool_amount = 0"
    ),
}
_SINCE_0064 = {
    "online_goods_issued_without_cost_record": """
        SELECT l.location_code, o.order_code, i.sku_snapshot AS sku, i.base_quantity AS base_units
        FROM commerce_orders o
        JOIN commerce_order_items i ON i.order_id = o.id
        JOIN org_locations l ON l.id = o.fulfilling_location_id
        LEFT JOIN sale_line_cost_snapshots c ON c.commerce_order_item_id = i.id
        WHERE o.source_namespace = :ns AND o.stock_deducted AND c.id IS NULL
        ORDER BY l.location_code, o.order_code
    """,
    "online_goods_returned_without_original_cost": """
        SELECT l.location_code, o.order_code, i.sku_snapshot AS sku, sum(r.restocked_quantity)::int AS returned_packs
        FROM commerce_return_lines r
        JOIN commerce_order_items i ON i.id = r.order_item_id
        JOIN commerce_orders o ON o.id = i.order_id
        JOIN org_locations l ON l.id = o.fulfilling_location_id
        LEFT JOIN sale_line_cost_snapshots c ON c.commerce_order_item_id = i.id
        WHERE o.source_namespace = :ns AND r.restocked_quantity > 0 AND c.id IS NULL
        GROUP BY l.location_code, o.order_code, i.id ORDER BY l.location_code, o.order_code
    """,
    "online_returns_differ_from_cost_record": """
        SELECT l.location_code, o.order_code, i.sku_snapshot AS sku, c.restocked_base_qty AS recorded_units,
               sum(r.restocked_quantity * i.unit_conversion_factor)::int AS returned_units
        FROM sale_line_cost_snapshots c
        JOIN commerce_order_items i ON i.id = c.commerce_order_item_id
        JOIN commerce_orders o ON o.id = i.order_id
        JOIN org_locations l ON l.id = c.location_id
        LEFT JOIN commerce_return_lines r ON r.order_item_id = i.id
        WHERE c.source_namespace = :ns
        GROUP BY l.location_code, o.order_code, i.id, c.id
        HAVING coalesce(sum(r.restocked_quantity * i.unit_conversion_factor), 0) <> c.restocked_base_qty
        ORDER BY l.location_code, o.order_code
    """,
    "counter_returns_differ_from_cost_record": """
        SELECT l.location_code, s.sale_code, n.external_product_id_snapshot AS sku,
               c.restocked_cogs_reversed_amount::text AS recorded_vnd, sum(r.restocked_cogs_reversed_amount)::text AS returned_vnd
        FROM sale_line_cost_snapshots c
        JOIN operational_sale_lines n ON n.id = c.operational_sale_line_id
        JOIN operational_sale_orders s ON s.id = c.operational_sale_id
        JOIN org_locations l ON l.id = c.location_id
        LEFT JOIN sales_customer_return_lines r ON r.operational_sale_line_id = n.id
        WHERE c.source_namespace = :ns
        GROUP BY l.location_code, s.sale_code, n.id, c.id
        HAVING coalesce(sum(r.restocked_cogs_reversed_amount), 0) <> coalesce(c.restocked_cogs_reversed_amount, 0)
            OR coalesce(sum(r.return_base_qty), 0) <> c.returned_base_qty
        ORDER BY l.location_code, s.sale_code
    """,
    "cost_record_differs_from_stock_ledger": """
        SELECT l.location_code, e.reference_code AS document, c.issued_base_qty AS recorded_units,
               -e.quantity_delta AS ledger_units, c.cogs_amount_at_issue::text AS recorded_vnd,
               (-e.cost_value_delta - e.cost_difference_amount)::text AS ledger_vnd
        FROM sale_line_cost_snapshots c
        JOIN stock_ledger_entries e ON e.public_id = c.issue_ledger_entry_public_id
        JOIN org_locations l ON l.id = c.location_id
        WHERE c.source_namespace = :ns AND e.cost_value_delta IS NOT NULL
          AND (c.issued_base_qty <> -e.quantity_delta
               OR c.cogs_amount_at_issue <> -e.cost_value_delta - e.cost_difference_amount)
        ORDER BY l.location_code, e.id
    """,
    "stock_value_differs_from_last_ledger_row": """
        SELECT l.location_code, p.external_product_id AS sku, b.verified_cost_pool_amount::text AS stock_value_vnd,
               e.cost_value_after::text AS ledger_value_vnd, e.reference_code AS last_document
        FROM stock_balances b
        JOIN org_locations l ON l.id = b.location_id
        JOIN products p ON p.id = b.product_id
        JOIN LATERAL (
            SELECT x.cost_value_after, x.reference_code FROM stock_ledger_entries x
            WHERE x.source_namespace = b.source_namespace AND x.location_id = b.location_id
              AND x.product_id = b.product_id AND x.cost_value_after IS NOT NULL
            ORDER BY x.id DESC LIMIT 1
        ) e ON true
        WHERE b.source_namespace = :ns AND e.cost_value_after <> b.verified_cost_pool_amount
        ORDER BY l.location_code, p.external_product_id
    """,
    "supplier_returns_without_recorded_difference": """
        SELECT l.location_code, v.return_code, p.external_product_id AS sku, n.return_base_qty AS base_units,
               n.reversed_cost_amount::text AS supplier_credit_vnd
        FROM purchase_vendor_return_lines n
        JOIN purchase_vendor_returns v ON v.id = n.vendor_return_id
        JOIN org_locations l ON l.id = v.location_id
        JOIN products p ON p.id = n.product_id
        WHERE v.source_namespace = :ns AND n.inventory_value_amount IS NULL
        ORDER BY l.location_code, v.return_code
    """,
}


def collect(session: Any, *, source_namespace: str) -> dict[str, list[dict[str, Any]]]:
    has_cost_columns = session.scalar(
        sa.text(
            "SELECT count(*) FROM information_schema.columns WHERE table_schema = current_schema() "
            "AND table_name = 'stock_ledger_entries' AND column_name = 'cost_value_after'"
        )
    )
    queries = _ALWAYS | _SINCE_0064 if has_cost_columns else _ALWAYS
    return {
        name: [dict(r) for r in session.execute(sa.text(sql), {"ns": source_namespace}).mappings()]
        for name, sql in queries.items()
    }


def main() -> int:
    settings = get_settings()
    with session_scope(settings) as session:
        session.execute(sa.text("SET TRANSACTION READ ONLY"))
        report = collect(session, source_namespace=resolve_sales_source_profile(settings).source_namespace)
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps({"counts": {k: len(v) for k, v in report.items()}, **report}, ensure_ascii=False, indent=2))
    return 1 if any(report.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
