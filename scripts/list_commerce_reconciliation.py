"""Read-only list of online orders whose old money, cancel, return or stock records need a person's decision.

It never changes data. Run it before and after applying migration 20261229_0062:
    python scripts/run-with-env.py python scripts/list_commerce_reconciliation.py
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
from app.modules.commerce.bank_transfer_service import list_bank_receipt_mismatches  # noqa: E402
from app.modules.sales.profiles import resolve_sales_source_profile  # noqa: E402

_QUERIES = {
    # Blocks migration 20261229_0062 until the extra requests are closed.
    "duplicate_open_cancel_requests": """
        SELECT o.order_code, count(*) AS open_requests, string_agg(r.public_id, ', ' ORDER BY r.id) AS return_ids
        FROM commerce_return_requests r JOIN commerce_orders o ON o.id = r.order_id
        WHERE r.source_namespace = :ns AND r.request_type = 'CANCEL_BEFORE_SHIP'
          AND r.status IN ('REQUESTED', 'APPROVED_AWAITING_RETURN')
        GROUP BY o.order_code HAVING count(*) > 1 ORDER BY o.order_code
    """,
    "approved_cancel_but_order_still_open": """
        SELECT o.order_code, o.order_status, o.fulfillment_status, r.public_id AS return_id
        FROM commerce_return_requests r JOIN commerce_orders o ON o.id = r.order_id
        WHERE r.source_namespace = :ns AND r.request_type = 'CANCEL_BEFORE_SHIP'
          AND r.status IN ('QC_COMPLETED', 'CLOSED') AND o.order_status <> 'CANCELLED'
        ORDER BY o.order_code
    """,
    "approved_return_without_refund_amount": """
        SELECT o.order_code, r.public_id AS return_id, sum(l.refundable_amount_vnd)::bigint AS estimated_vnd,
               o.paid_amount_vnd::bigint AS paid_amount_vnd, o.refunded_amount_vnd::bigint AS refunded_amount_vnd
        FROM commerce_return_requests r
        JOIN commerce_orders o ON o.id = r.order_id
        JOIN commerce_return_lines l ON l.return_request_id = r.id AND l.qc_disposition <> 'REJECTED'
        WHERE r.source_namespace = :ns AND r.status = 'QC_COMPLETED' AND r.approved_refund_vnd = 0
          AND o.paid_amount_vnd > o.refunded_amount_vnd
        GROUP BY o.id, r.id HAVING sum(l.refundable_amount_vnd) > 0 ORDER BY o.order_code
    """,
    "restocked_more_than_sold": """
        SELECT o.order_code, i.sku_snapshot AS sku, i.quantity AS sold, sum(l.restocked_quantity)::int AS restocked
        FROM commerce_return_lines l
        JOIN commerce_order_items i ON i.id = l.order_item_id
        JOIN commerce_orders o ON o.id = i.order_id
        WHERE o.source_namespace = :ns
        GROUP BY o.order_code, i.id HAVING sum(l.restocked_quantity) > i.quantity ORDER BY o.order_code
    """,
    "completed_paid_orders_not_in_revenue": """
        SELECT o.order_code, o.payment_status, o.completed_at, o.paid_amount_vnd::bigint AS paid_amount_vnd
        FROM commerce_orders o
        WHERE o.source_namespace = :ns AND o.order_status = 'COMPLETED' AND o.synced_sales_order_id IS NULL
          AND o.paid_amount_vnd > 0
          AND o.payment_status IN ('PAID', 'PARTIALLY_REFUNDED', 'REFUND_PENDING', 'REFUNDED', 'OVERPAID_REVIEW')
        ORDER BY o.order_code
    """,
    # The day must be the Vietnam day of completion; orders recorded before migration 20270101_0065 used the UTC day.
    "online_revenue_wrong_date": """
        SELECT o.order_code, o.completed_at, s.order_date AS recorded_date,
               (o.completed_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date AS vietnam_date,
               s.total_revenue::bigint AS revenue_vnd
        FROM commerce_orders o JOIN sales_orders s ON s.id = o.synced_sales_order_id
        WHERE o.source_namespace = :ns AND o.completed_at IS NOT NULL
          AND s.order_date <> (o.completed_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date
        ORDER BY o.order_code
    """,
    "refund_result_unknown": """
        SELECT o.order_code, f.public_id AS refund_id, f.vnp_request_id, f.status, f.amount_vnd::bigint AS amount_vnd,
               f.updated_at
        FROM commerce_refunds f JOIN commerce_orders o ON o.id = f.order_id
        WHERE f.source_namespace = :ns AND (f.status = 'PROVIDER_UNKNOWN'
              OR (f.status = 'PROVIDER_PROCESSING' AND f.updated_at < now() - interval '3 days'))
        ORDER BY f.id
    """,
    "refund_approved_but_never_sent": """
        SELECT o.order_code, f.public_id AS refund_id, f.amount_vnd::bigint AS amount_vnd, f.created_at
        FROM commerce_refunds f JOIN commerce_orders o ON o.id = f.order_id
        WHERE f.source_namespace = :ns AND f.status = 'APPROVED_PENDING_PROVIDER' ORDER BY f.id
    """,
    "refund_without_request_id_or_payment": """
        SELECT o.order_code, f.public_id AS refund_id, f.status
        FROM commerce_refunds f JOIN commerce_orders o ON o.id = f.order_id
        WHERE f.source_namespace = :ns AND f.refund_channel = 'VNPAY'
          AND (btrim(f.vnp_request_id) = '' OR f.payment_attempt_id IS NULL) ORDER BY f.id
    """,
    "refunded_total_differs_from_refunds": """
        SELECT o.order_code, o.refunded_amount_vnd::bigint AS refunded_amount_vnd,
               coalesce(sum(f.amount_vnd), 0)::bigint AS completed_refunds_vnd
        FROM commerce_orders o LEFT JOIN commerce_refunds f ON f.order_id = o.id AND f.status = 'REFUNDED'
        WHERE o.source_namespace = :ns GROUP BY o.id
        HAVING o.refunded_amount_vnd <> coalesce(sum(f.amount_vnd), 0) ORDER BY o.order_code
    """,
    "refunds_exceed_money_received": """
        SELECT o.order_code, o.paid_amount_vnd::bigint AS paid_amount_vnd, sum(f.amount_vnd)::bigint AS promised_vnd
        FROM commerce_orders o JOIN commerce_refunds f ON f.order_id = o.id
         AND f.status NOT IN ('REJECTED_BY_PROVIDER', 'FAILED')
        WHERE o.source_namespace = :ns GROUP BY o.id HAVING sum(f.amount_vnd) > o.paid_amount_vnd
        ORDER BY o.order_code
    """,
    "possible_duplicate_refunds": """
        SELECT o.order_code, f.amount_vnd::bigint AS amount_vnd, count(*) AS refunds,
               string_agg(f.public_id, ', ' ORDER BY f.id) AS refund_ids
        FROM commerce_refunds f JOIN commerce_orders o ON o.id = f.order_id
        WHERE f.source_namespace = :ns AND f.status NOT IN ('REJECTED_BY_PROVIDER', 'FAILED')
        GROUP BY o.order_code, f.order_id, f.amount_vnd, (f.created_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date
        HAVING count(*) > 1 ORDER BY o.order_code
    """,
}

# Needs the columns added by migration 20270101_0065.
_RETURN_QUERIES = {
    "online_returns_not_in_revenue": """
        SELECT o.order_code, r.public_id AS return_id, r.updated_at AS accepted_at,
               sum(l.quantity)::int AS quantity, r.approved_refund_vnd::bigint AS approved_refund_vnd
        FROM commerce_return_requests r
        JOIN commerce_orders o ON o.id = r.order_id AND o.synced_sales_order_id IS NOT NULL
        JOIN commerce_return_lines l ON l.return_request_id = r.id
         AND l.qc_disposition IN ('RESTOCK_SELLABLE', 'QUARANTINE_DAMAGED', 'NO_PHYSICAL_RETURN')
        WHERE r.source_namespace = :ns AND r.request_type <> 'CANCEL_BEFORE_SHIP'
          AND r.status IN ('QC_COMPLETED', 'CLOSED')
          AND NOT EXISTS (SELECT 1 FROM sales_customer_returns c WHERE c.commerce_return_request_id = r.id)
        GROUP BY o.order_code, r.id ORDER BY o.order_code
    """,
}


# Issued and handed-over quantities must agree. A finished transfer proves nothing: only a SALE_ISSUE row does.
_ISSUED = """
    FROM commerce_orders o
    JOIN (SELECT order_id, sum(base_quantity) AS units FROM commerce_order_items GROUP BY order_id) need ON need.order_id = o.id
    LEFT JOIN (SELECT reference_doc_id, sum(-quantity_delta) AS units FROM stock_ledger_entries
               WHERE source_namespace = :ns AND movement_type = 'SALE_ISSUE' AND reference_doc_type = 'OPERATIONAL_SALE'
               GROUP BY reference_doc_id) issued ON issued.reference_doc_id = o.public_id
    WHERE o.source_namespace = :ns AND o.order_status = 'COMPLETED' AND need.units <> coalesce(issued.units, 0)
"""
# Orders loaded as past sales were never picked from today's stock; they are counted apart, not mixed with real gaps.
_LOADED = "EXISTS (SELECT 1 FROM commerce_order_events e WHERE e.order_id = o.id AND e.event_type = 'SYNTHETIC_PAYMENT_RECORDED')"

# Needs the columns added by migration 20270104_0068.
_SCHEDULED_QUERIES = {
    "transfer_on_the_way_for_closed_order": """
        SELECT o.order_code, o.order_status, t.transfer_code, t.status AS transfer_status, t.dispatched_at
        FROM stock_transfers t JOIN commerce_orders o ON o.id = t.commerce_order_id
        WHERE t.source_namespace = :ns AND t.status IN ('DRAFT', 'IN_TRANSIT', 'PARTIALLY_RECEIVED')
          AND o.order_status IN ('CANCELLED', 'EXPIRED', 'COMPLETED') ORDER BY t.id
    """,
    "paid_order_late_for_its_pickup_date": """
        SELECT o.order_code, o.fulfillment_mode, o.fulfillment_status, o.promised_ready_at,
               o.paid_amount_vnd::bigint AS paid_amount_vnd
        FROM commerce_orders o
        WHERE o.source_namespace = :ns AND o.order_status = 'CONFIRMED' AND o.promised_ready_at < now()
          AND o.fulfillment_status IN ('WAITING_STOCK_TRANSFER', 'WAITING_PREORDER_SUPPLY', 'PREPARING') ORDER BY o.id
    """,
}


def collect(session: Any, *, source_namespace: str) -> dict[str, list[dict[str, Any]]]:
    queries = dict(_QUERIES)
    if "commerce_return_request_id" in {c["name"] for c in sa.inspect(session.connection()).get_columns("sales_customer_returns")}:
        queries |= _RETURN_QUERIES
    if "commerce_order_id" in {c["name"] for c in sa.inspect(session.connection()).get_columns("stock_transfers")}:
        queries |= _SCHEDULED_QUERIES
    queries["completed_order_issue_mismatch"] = (
        "SELECT o.order_code, o.fulfillment_mode, o.stock_deducted, need.units::int AS ordered_units, "
        f"coalesce(issued.units, 0)::int AS issued_units {_ISSUED} AND NOT {_LOADED} ORDER BY o.id"
    )
    report = {
        name: [dict(r) for r in session.execute(sa.text(sql), {"ns": source_namespace}).mappings()]
        for name, sql in queries.items()
    }
    report["money_not_backed_by_receipts"] = list_bank_receipt_mismatches(session, source_namespace=source_namespace)
    return report


def main() -> int:
    settings = get_settings()
    with session_scope(settings) as session:
        session.execute(sa.text("SET TRANSACTION READ ONLY"))
        ns = resolve_sales_source_profile(settings).source_namespace
        report = collect(session, source_namespace=ns)
        loaded = session.scalar(sa.text(f"SELECT count(*) {_ISSUED} AND {_LOADED}"), {"ns": ns})
    sys.stdout.reconfigure(encoding="utf-8")
    counts = {k: len(v) for k, v in report.items()}
    print(json.dumps({"counts": counts, "loaded_past_sales_without_stock_issue": loaded, **report}, ensure_ascii=False, indent=2, default=str))
    return 1 if any(report.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
