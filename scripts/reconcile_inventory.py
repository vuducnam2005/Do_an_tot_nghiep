"""Read-only unified inventory & online catalog reconciliation audit script.

Verifies 7 strict invariants without EVER altering stock balances or ledger entries:
1. StockBalance ledger sum matches posted_movements_net and on_hand_quantity.
2. In-transit symmetry matches active StockTransfer dispatch/receive balances.
3. Zero negative on-hand, reserved, or in-transit balances and reserved <= on_hand.
4. Active CommerceStockReservation sum matches StockBalance.reserved_quantity.
5. Zero duplicate SALE_ISSUE ledger deductions per order item.
6. Zero active published profiles for INACTIVE SKUs and zero listed items on non-ACTIVE stores.
7. Zero published online SKUs missing verified product media.
"""

from __future__ import annotations

import argparse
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


def run_reconciliation(session: Any, *, source_namespace: str) -> dict[str, Any]:
    def q(sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        return [dict(r) for r in session.execute(sa.text(sql), params or {"ns": source_namespace}).mappings().all()]

    # 1. Ledger sum vs StockBalance
    ledger_mismatches = q(
        """
        WITH ledger_agg AS (
            SELECT location_id, product_id, COALESCE(SUM(quantity_delta), 0)::BIGINT AS ledger_net
            FROM stock_ledger_entries
            WHERE source_namespace = :ns
            GROUP BY location_id, product_id
        )
        SELECT sb.location_id, l.location_code, sb.product_id, p.external_product_id AS sku,
               sb.opening_quantity, sb.posted_movements_net, sb.on_hand_quantity,
               COALESCE(la.ledger_net, 0) AS ledger_net,
               (sb.opening_quantity + COALESCE(la.ledger_net, 0)) AS expected_total_with_opening
        FROM stock_balances sb
        JOIN org_locations l ON l.id = sb.location_id
        JOIN products p ON p.id = sb.product_id
        LEFT JOIN ledger_agg la ON la.location_id = sb.location_id AND la.product_id = sb.product_id
        WHERE sb.source_namespace = :ns
          AND (
              sb.on_hand_quantity <> (sb.opening_quantity + sb.posted_movements_net)
              OR (sb.opening_quantity + sb.posted_movements_net) <> (
                  CASE WHEN EXISTS (
                      SELECT 1 FROM stock_ledger_entries sle
                      WHERE sle.source_namespace = :ns AND sle.location_id = sb.location_id
                        AND sle.product_id = sb.product_id AND sle.movement_type = 'OPENING_CUTOVER'
                  ) THEN COALESCE(la.ledger_net, 0)
                  ELSE sb.opening_quantity + COALESCE(la.ledger_net, 0) END
              )
          )
        LIMIT 50
        """
    )

    # 2. In-transit symmetry
    transit_row = q(
        """
        SELECT COALESCE(SUM(outbound_in_transit_quantity), 0) AS out_tr,
               COALESCE(SUM(inbound_in_transit_quantity), 0) AS in_tr
        FROM stock_balances WHERE source_namespace = :ns
        """
    )[0]
    active_transfer_transit = q(
        """
        SELECT COALESCE(SUM(GREATEST(0, tl.dispatched_qty - tl.received_qty - tl.returned_to_source_qty - tl.transit_loss_qty)), 0) AS doc_transit
        FROM stock_transfer_lines tl
        JOIN stock_transfers t ON t.id = tl.transfer_id
        WHERE t.source_namespace = :ns AND t.status IN ('IN_TRANSIT', 'PARTIALLY_RECEIVED')
        """
    )[0]
    transit_symmetric = (
        int(transit_row["out_tr"]) == int(transit_row["in_tr"]) == int(active_transfer_transit["doc_transit"])
    )

    # 3. Non-negative & bounds
    negative_rows = q(
        """
        SELECT sb.location_id, sb.product_id, sb.on_hand_quantity, sb.reserved_quantity,
               sb.inbound_in_transit_quantity, sb.outbound_in_transit_quantity
        FROM stock_balances sb
        WHERE sb.source_namespace = :ns
          AND (sb.on_hand_quantity < 0 OR sb.reserved_quantity < 0 OR sb.reserved_quantity > sb.on_hand_quantity
               OR sb.inbound_in_transit_quantity < 0 OR sb.outbound_in_transit_quantity < 0)
        LIMIT 50
        """
    )

    # 4. Reservation match
    reservation_mismatches = q(
        """
        WITH res_agg AS (
            SELECT location_id, product_id, COALESCE(SUM(quantity), 0)::BIGINT AS active_res
            FROM commerce_stock_reservations
            WHERE source_namespace = :ns AND status = 'ACTIVE'
            GROUP BY location_id, product_id
        )
        SELECT sb.location_id, sb.product_id, sb.reserved_quantity, COALESCE(ra.active_res, 0) AS active_res
        FROM stock_balances sb
        LEFT JOIN res_agg ra ON ra.location_id = sb.location_id AND ra.product_id = sb.product_id
        WHERE sb.source_namespace = :ns AND sb.reserved_quantity <> COALESCE(ra.active_res, 0)
        LIMIT 50
        """
    )

    # 5. Duplicate SALE_ISSUE per reference document & SKU
    duplicate_sales_issues = q(
        """
        SELECT reference_doc_type, reference_doc_id, location_id, product_id, COUNT(*) AS cnt
        FROM stock_ledger_entries
        WHERE source_namespace = :ns
          AND movement_type = 'SALE_ISSUE'
          AND reference_doc_id IS NOT NULL
        GROUP BY reference_doc_type, reference_doc_id, location_id, product_id
        HAVING COUNT(*) > 1
        LIMIT 50
        """
    )
    # Check commerce_orders where stock_deducted=True but missing/excessive SALE_ISSUE
    order_deduct_mismatches = q(
        """
        WITH ord_need AS (
            SELECT o.public_id, o.stock_deducted, COALESCE(SUM(oi.base_quantity), 0) AS qty_needed
            FROM commerce_orders o
            JOIN commerce_order_items oi ON oi.order_id = o.id
            WHERE o.source_namespace = :ns
            GROUP BY o.id, o.public_id, o.stock_deducted
        ),
        ord_led AS (
            SELECT reference_doc_id, COALESCE(SUM(-quantity_delta), 0) AS qty_issued
            FROM stock_ledger_entries
            WHERE source_namespace = :ns AND movement_type = 'SALE_ISSUE' AND reference_doc_type = 'OPERATIONAL_SALE'
            GROUP BY reference_doc_id
        )
        SELECT n.public_id, n.stock_deducted, n.qty_needed, COALESCE(l.qty_issued, 0) AS qty_issued
        FROM ord_need n
        LEFT JOIN ord_led l ON l.reference_doc_id = n.public_id
        WHERE (n.stock_deducted IS TRUE AND COALESCE(l.qty_issued, 0) <> n.qty_needed)
           OR (n.stock_deducted IS FALSE AND COALESCE(l.qty_issued, 0) <> 0)
        LIMIT 50
        """
    )

    # 6. Inactive SKU published OR branch listing active on archived store
    orphan_online = q(
        """
        SELECT p.external_product_id AS sku, p.status, cpp.is_published_online
        FROM commerce_product_profiles cpp
        JOIN products p ON p.id = cpp.product_id
        WHERE cpp.source_namespace = :ns AND p.status <> 'ACTIVE' AND cpp.is_published_online IS TRUE
        LIMIT 50
        """
    )
    archived_listed = q(
        """
        SELECT l.location_code, l.status, COUNT(*) AS listed_cnt
        FROM commerce_branch_listings bl
        JOIN org_locations l ON l.id = bl.location_id
        WHERE bl.source_namespace = :ns AND bl.is_listed IS TRUE
          AND (l.status <> 'ACTIVE' OR l.location_type <> 'STORE')
        GROUP BY l.location_code, l.status
        """
    )

    # 7. Published SKUs missing verified media
    missing_media = q(
        """
        SELECT p.external_product_id AS sku, p.product_name
        FROM commerce_product_profiles cpp
        JOIN products p ON p.id = cpp.product_id
        WHERE cpp.source_namespace = :ns
          AND cpp.is_published_online IS TRUE
          AND p.status = 'ACTIVE'
          AND NOT EXISTS (
              SELECT 1 FROM commerce_product_media m
              WHERE m.product_id = p.id AND m.source_namespace = :ns AND m.verified_at IS NOT NULL
          )
        LIMIT 50
        """
    )

    summary_counts = q(
        """
        SELECT
            (SELECT COUNT(*) FROM products WHERE source_namespace = :ns) AS total_skus,
            (SELECT COUNT(*) FROM products WHERE source_namespace = :ns AND status = 'ACTIVE') AS active_skus,
            (SELECT COUNT(*) FROM products WHERE source_namespace = :ns AND status <> 'ACTIVE') AS inactive_skus,
            (SELECT COUNT(*) FROM commerce_product_profiles cpp JOIN products p ON p.id = cpp.product_id
             WHERE cpp.source_namespace = :ns AND p.status = 'ACTIVE' AND cpp.is_published_online IS TRUE) AS published_online_skus,
            (SELECT COUNT(DISTINCT product_id) FROM commerce_product_media WHERE source_namespace = :ns AND verified_at IS NOT NULL) AS verified_media_skus,
            (SELECT COUNT(*) FROM org_locations WHERE source_namespace = :ns AND status = 'ACTIVE' AND location_type = 'STORE' AND is_system_unknown IS FALSE) AS active_stores,
            (SELECT COUNT(*) FROM org_locations WHERE source_namespace = :ns AND status = 'ACTIVE' AND location_type = 'WAREHOUSE') AS active_warehouses,
            (SELECT COUNT(*) FROM org_locations WHERE source_namespace = :ns AND status = 'ARCHIVED') AS archived_locations,
            (SELECT COALESCE(SUM(on_hand_quantity), 0) FROM stock_balances WHERE source_namespace = :ns) AS total_on_hand_units,
            (SELECT COALESCE(SUM(reserved_quantity), 0) FROM stock_balances WHERE source_namespace = :ns) AS total_reserved_units,
            (SELECT COALESCE(SUM(outbound_in_transit_quantity), 0) FROM stock_balances WHERE source_namespace = :ns) AS total_in_transit_units
        """
    )[0]

    by_location = q(
        """
        SELECT l.location_code, l.location_name, l.location_type, l.status,
               COUNT(sb.id) AS sku_rows,
               COALESCE(SUM(sb.on_hand_quantity), 0) AS on_hand_units,
               COALESCE(SUM(sb.reserved_quantity), 0) AS reserved_units,
               COALESCE(SUM(sb.inbound_in_transit_quantity), 0) AS inbound_transit_units,
               COALESCE(SUM(sb.outbound_in_transit_quantity), 0) AS outbound_transit_units
        FROM org_locations l
        LEFT JOIN stock_balances sb ON sb.location_id = l.id AND sb.source_namespace = :ns
        WHERE l.source_namespace = :ns AND l.is_system_unknown IS FALSE
        GROUP BY l.id, l.location_code, l.location_name, l.location_type, l.status
        ORDER BY l.status ASC, l.location_type ASC, l.location_code ASC
        """
    )

    total_owned = int(summary_counts["total_on_hand_units"]) + int(summary_counts["total_in_transit_units"])
    summary_counts["total_owned_units"] = total_owned

    ok = (
        len(ledger_mismatches) == 0
        and transit_symmetric
        and len(negative_rows) == 0
        and len(reservation_mismatches) == 0
        and len(duplicate_sales_issues) == 0
        and len(order_deduct_mismatches) == 0
        and len(orphan_online) == 0
        and len(archived_listed) == 0
        and len(missing_media) == 0
    )

    return {
        "ok": ok,
        "source_namespace": source_namespace,
        "summary": summary_counts,
        "by_location": by_location,
        "checks": {
            "ledger_equation_mismatches_count": len(ledger_mismatches),
            "ledger_equation_mismatches": ledger_mismatches,
            "transit_symmetric": transit_symmetric,
            "transit_totals": {**transit_row, **active_transfer_transit},
            "negative_or_overreserved_count": len(negative_rows),
            "reservation_mismatches_count": len(reservation_mismatches),
            "duplicate_sales_issue_count": len(duplicate_sales_issues),
            "order_deduct_mismatches_count": len(order_deduct_mismatches),
            "orphan_published_inactive_skus_count": len(orphan_online),
            "archived_or_nonstore_listed_count": len(archived_listed),
            "published_missing_verified_media_count": len(missing_media),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit unified inventory & storefront catalog invariants.")
    parser.add_argument("--namespace", default=None, help="Override source_namespace.")
    args = parser.parse_args()

    settings = get_settings()
    ns = args.namespace or resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        report = run_reconciliation(session, source_namespace=ns)
    print(json.dumps(report, default=str, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
