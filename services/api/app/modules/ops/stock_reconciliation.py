"""Daily check that stock figures kept in separate places still agree. It only reads: people decide what to correct.

Every check is one statement, so all of its figures come from the same moment even while the shop is selling.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import session_scope

EXAMPLES_PER_CHECK = 20


@dataclass(frozen=True)
class StockCheck:
    key: str
    title_vi: str
    # Rows: code, name, location, expected, actual, problem. The caller adds the total and keeps the first few.
    sql: str


# An opened ledger starts with an OPENING_CUTOVER row, so the opening quantity is added only where that row is missing.
_LEDGER_VS_STOCK = """
    WITH ledger AS (
        SELECT location_id, product_id, sum(quantity_delta) AS net,
               bool_or(movement_type = 'OPENING_CUTOVER') AS has_opening
        FROM stock_ledger_entries WHERE source_namespace = :ns GROUP BY 1, 2
    ), stock AS (
        SELECT location_id, product_id, on_hand_quantity, opening_quantity FROM stock_balances WHERE source_namespace = :ns
    ), compared AS (
        SELECT location_id, product_id, coalesce(s.on_hand_quantity, 0) AS actual,
               coalesce(l.net, 0) + CASE WHEN l.has_opening THEN 0 ELSE coalesce(s.opening_quantity, 0) END AS expected
        FROM stock s FULL JOIN ledger l USING (location_id, product_id)
    )
    SELECT p.external_product_id AS code, p.product_name AS name, o.location_name AS location,
           c.expected, c.actual, 'LEDGER_DIFFERS' AS problem
    FROM compared c JOIN products p ON p.id = c.product_id JOIN org_locations o ON o.id = c.location_id
    WHERE c.expected <> c.actual
"""

_PRODUCT_TOTAL_VS_STOCK = """
    SELECT p.external_product_id AS code, p.product_name AS name, NULL AS location,
           coalesce(s.units, 0) AS expected, coalesce(i.on_hand_quantity, 0) AS actual, 'TOTAL_DIFFERS' AS problem
    FROM products p
    LEFT JOIN inventory_items i ON i.product_id = p.id
    LEFT JOIN (SELECT product_id, sum(on_hand_quantity) AS units FROM stock_balances
               WHERE source_namespace = :ns GROUP BY 1) s ON s.product_id = p.id
    WHERE p.source_namespace = :ns AND coalesce(s.units, 0) <> coalesce(i.on_hand_quantity, 0)
"""

# Compared per product: an order can have the right total and the wrong goods. Orders loaded as past sales were never
# picked from today's stock, so they are left out as long as they have issued nothing.
_LOADED = (
    "EXISTS (SELECT 1 FROM commerce_order_events e WHERE e.order_id = o.id "
    "AND e.event_type = 'SYNTHETIC_PAYMENT_RECORDED')"
)
_ORDERS_VS_ISSUES = f"""
    WITH orders AS (
        SELECT o.id, o.public_id AS doc, o.order_code AS code, o.fulfilling_location_id AS location_id,
               o.order_status = 'COMPLETED' AS finished, {_LOADED} AS loaded
        FROM commerce_orders o WHERE o.source_namespace = :ns
    ), sales AS (
        SELECT id, public_id AS doc, sale_code AS code, location_id, status = 'CONFIRMED' AS finished
        FROM operational_sale_orders WHERE source_namespace = :ns
    ), docs AS (
        SELECT doc, code, location_id, finished, loaded FROM orders
        UNION ALL SELECT doc, code, location_id, finished, false FROM sales
    ), moves AS (
        SELECT o.doc, i.product_id, i.base_quantity AS sold, 0 AS issued
        FROM orders o JOIN commerce_order_items i ON i.order_id = o.id
        UNION ALL
        SELECT s.doc, l.product_id, l.issued_base_qty, 0 FROM sales s JOIN operational_sale_lines l ON l.operational_sale_id = s.id
        UNION ALL
        SELECT reference_doc_id, product_id, 0, -quantity_delta FROM stock_ledger_entries
        WHERE source_namespace = :ns AND movement_type = 'SALE_ISSUE' AND reference_doc_type = 'OPERATIONAL_SALE'
    ), compared AS (
        SELECT doc, product_id, sum(sold) AS expected, sum(issued) AS actual FROM moves GROUP BY 1, 2
    )
    SELECT coalesce(d.code, c.doc) AS code, p.product_name AS name, o.location_name AS location, c.expected, c.actual,
           CASE WHEN d.doc IS NULL THEN 'ISSUE_WITHOUT_ORDER' WHEN c.actual > c.expected THEN 'ISSUED_TOO_MUCH'
                ELSE 'ISSUED_TOO_LITTLE' END AS problem
    FROM compared c LEFT JOIN docs d ON d.doc = c.doc JOIN products p ON p.id = c.product_id
    LEFT JOIN org_locations o ON o.id = d.location_id
    WHERE (c.actual > c.expected OR (d.finished AND c.actual < c.expected)) AND NOT (coalesce(d.loaded, false) AND c.actual = 0)
"""

# Lots may cover only part of the stock, never more than it. Goods that must carry an expiry date need it on every unit.
_LOTS_VS_STOCK = """
    WITH lots AS (
        SELECT location_id, product_id, sum(remaining_quantity) AS units,
               coalesce(sum(remaining_quantity) FILTER (WHERE expiry_date IS NOT NULL), 0) AS dated
        FROM inventory_lots WHERE source_namespace = :ns GROUP BY 1, 2
    ), stock AS (
        SELECT location_id, product_id, on_hand_quantity FROM stock_balances WHERE source_namespace = :ns
    ), compared AS (
        SELECT location_id, product_id, coalesce(s.on_hand_quantity, 0) AS on_hand,
               coalesce(l.units, 0) AS units, coalesce(l.dated, 0) AS dated
        FROM stock s FULL JOIN lots l USING (location_id, product_id)
    )
    SELECT p.external_product_id AS code, p.product_name AS name, o.location_name AS location, c.on_hand AS expected,
           CASE WHEN c.units > c.on_hand THEN c.units ELSE c.dated END AS actual,
           CASE WHEN c.units > c.on_hand THEN 'LOTS_EXCEED_STOCK' ELSE 'EXPIRY_MISSING' END AS problem
    FROM compared c JOIN products p ON p.id = c.product_id JOIN org_locations o ON o.id = c.location_id
    WHERE c.units > c.on_hand OR (p.expiry_required AND c.dated < c.on_hand)
"""

STOCK_CHECKS = (
    StockCheck("LEDGER_VS_STOCK", "Sổ kho khớp tồn từng cửa hàng", _LEDGER_VS_STOCK),
    StockCheck("PRODUCT_TOTAL_VS_STOCK", "Tổng tồn sản phẩm khớp tồn các cửa hàng", _PRODUCT_TOTAL_VS_STOCK),
    StockCheck("ORDERS_VS_ISSUES", "Đơn hoàn tất đã xuất kho đủ và đúng", _ORDERS_VS_ISSUES),
    StockCheck("LOTS_VS_STOCK", "Số theo lô khớp tồn", _LOTS_VS_STOCK),
)


def run_stock_checks(session: Session, *, source_namespace: str) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    for check in STOCK_CHECKS:
        rows = session.execute(
            sa.text(
                f"SELECT f.*, count(*) OVER () AS total FROM ({check.sql}) f "
                "ORDER BY abs(f.expected - f.actual) DESC, f.code, f.location LIMIT :shown"
            ),
            {"ns": source_namespace, "shown": EXAMPLES_PER_CHECK},
        ).mappings().all()
        checks.append(
            {
                "key": check.key,
                "issue_count": int(rows[0]["total"]) if rows else 0,
                "examples": [
                    {
                        "code": r["code"],
                        "name": r["name"],
                        "location": r["location"],
                        "expected": int(r["expected"]),
                        "actual": int(r["actual"]),
                        "problem": r["problem"],
                    }
                    for r in rows
                ],
            }
        )
    return {"issue_count": sum(c["issue_count"] for c in checks), "checks": checks}


def run_stock_checks_read_only(settings: Settings, *, source_namespace: str) -> dict[str, Any]:
    with session_scope(settings) as session:
        # The database itself refuses a write here, and a slow check gives up instead of holding the shop back.
        session.execute(sa.text("SET TRANSACTION READ ONLY"))
        session.execute(sa.text("SET LOCAL statement_timeout = '60s'"))
        return run_stock_checks(session, source_namespace=source_namespace)
