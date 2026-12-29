"""Read-only list of stock lots that need a person's decision. It never changes data.

Run it before and after applying migration 20270102_0066 (checks that need its tables are skipped before it):
    python scripts/run-with-env.py python scripts/list_lot_reconciliation.py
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
from app.modules.inventory.lot_service import business_today_vn  # noqa: E402
from app.modules.sales.profiles import resolve_sales_source_profile  # noqa: E402

_LOTS = """
    FROM inventory_lots t JOIN org_locations l ON l.id = t.location_id JOIN products p ON p.id = t.product_id
    WHERE t.source_namespace = :ns
"""
_ALWAYS = {
    "same_code_written_twice": f"""
        SELECT l.location_code, p.external_product_id AS sku, lower(btrim(t.lot_code)) AS lot_code, count(*) AS lots
        {_LOTS} GROUP BY 1, 2, 3 HAVING count(*) > 1 ORDER BY 1, 2, 3
    """,
    "same_code_with_other_dates": f"""
        SELECT p.external_product_id AS sku, lower(btrim(t.lot_code)) AS lot_code,
               string_agg(DISTINCT coalesce(t.expiry_date::text, 'chưa có'), ', ') AS expiry_dates
        {_LOTS} GROUP BY 1, 2 HAVING count(DISTINCT coalesce(t.expiry_date::text, '')) > 1 ORDER BY 1, 2
    """,
    "lots_hold_more_than_stock": f"""
        SELECT l.location_code, p.external_product_id AS sku, sum(t.remaining_quantity)::int AS lot_units,
               coalesce(max(b.on_hand_quantity), 0)::int AS on_hand
        {_LOTS.replace("WHERE", '''LEFT JOIN stock_balances b ON b.source_namespace = t.source_namespace
            AND b.location_id = t.location_id AND b.product_id = t.product_id WHERE''')}
        GROUP BY 1, 2 HAVING sum(t.remaining_quantity) > coalesce(max(b.on_hand_quantity), 0) ORDER BY 1, 2
    """,
    # Blocked from sale already. Someone still has to dispose of them.
    "expired_goods_on_the_shelf": f"""
        SELECT l.location_code, p.external_product_id AS sku, t.lot_code, t.expiry_date::text, t.remaining_quantity
        {_LOTS} AND t.remaining_quantity > 0 AND t.expiry_date < :today ORDER BY 1, 2, 3
    """,
    "transfers_sent_without_lot": """
        SELECT s.location_code AS source, d.location_code AS destination, f.transfer_code, f.status,
               p.external_product_id AS sku, n.dispatched_qty
        FROM stock_transfer_lines n JOIN stock_transfers f ON f.id = n.transfer_id
        JOIN org_locations s ON s.id = f.source_location_id JOIN org_locations d ON d.id = f.destination_location_id
        JOIN products p ON p.id = n.product_id
        WHERE f.source_namespace = :ns AND n.dispatched_qty > 0 AND NOT EXISTS (
            SELECT 1 FROM stock_ledger_entries e JOIN inventory_lot_movements m ON m.stock_ledger_entry_id = e.id
            WHERE e.movement_type = 'TRANSFER_OUT' AND e.reference_doc_id = f.public_id AND e.product_id = n.product_id)
        ORDER BY 3, 5
    """,
}
_SINCE_0066 = {
    "expiry_required_but_stock_has_no_lot": """
        SELECT l.location_code, p.external_product_id AS sku, b.on_hand_quantity,
               coalesce(sum(t.remaining_quantity) FILTER (WHERE t.expiry_date IS NOT NULL), 0)::int AS dated_units
        FROM stock_balances b JOIN products p ON p.id = b.product_id JOIN org_locations l ON l.id = b.location_id
        LEFT JOIN inventory_lots t ON t.source_namespace = b.source_namespace AND t.location_id = b.location_id
             AND t.product_id = b.product_id
        WHERE b.source_namespace = :ns AND p.expiry_required AND b.on_hand_quantity > 0
        GROUP BY 1, 2, 3
        HAVING coalesce(sum(t.remaining_quantity) FILTER (WHERE t.expiry_date IS NOT NULL), 0) < b.on_hand_quantity
        ORDER BY 1, 2
    """,
}


def collect(session: Any, *, source_namespace: str) -> dict[str, list[dict[str, Any]]]:
    has_transfer_lots = session.scalar(sa.text("SELECT to_regclass('stock_transfer_line_lots') IS NOT NULL"))
    queries = _ALWAYS | _SINCE_0066 if has_transfer_lots else _ALWAYS
    values = {"ns": source_namespace, "today": business_today_vn()}
    return {
        name: [dict(r) for r in session.execute(sa.text(sql), values).mappings()]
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
