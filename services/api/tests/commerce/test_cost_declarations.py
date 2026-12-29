"""W3-03: goods without a cost can get one from a document, and stop hiding the cost of goods bought later."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
import json
import secrets
import time
from typing import Any

from alembic import command
import pytest
from sqlalchemy import text

from app.db.session import session_scope
from app.modules.ops.stock_reconciliation import run_stock_checks
from tests.commerce.conftest import CommerceTestEnv, _make_alembic_config
from tests.commerce.test_issue_costing import (
    _book,
    _counter_cost,
    _moves,
    _opening,
    _receive,
    _rows,
    _sell_at_counter,
    _sell_online,
    _snapshot,
    shop,  # noqa: F401  (fixture)
)
from tests.commerce.test_order_money_stock_closure import _hdr, _run_together
from tests.commerce.test_pack_pricing import _today

D = Decimal
API = "/api/v1/finance/cost-declarations"


def _declare(env: CommerceTestEnv, qty: int, cost: str = "10000", *, user: dict[str, str] | None = None, **extra: Any) -> Any:
    body = {
        "product_id": env.prod_pub,
        "unit_cost": cost,
        "evidence_reference": "HĐ 0012/2026",
        "evidence_date": _today().isoformat(),
        "reason": "Hóa đơn nhập trước khi dùng phần mềm",
        "lines": [{"location_id": env.loc_b_pub, "quantity": qty}],
        "idempotency_key": secrets.token_hex(8),
        **extra,
    }
    return env.client.post(API, headers=_hdr(user or env.admin_user), json=body)


def _void(env: CommerceTestEnv, declaration_id: str, *, user: dict[str, str] | None = None) -> Any:
    return env.client.post(
        f"{API}/{declaration_id}/void", headers=_hdr(user or env.admin_user), json={"reason": "Gõ nhầm số tiền"}
    )


def _status(env: CommerceTestEnv) -> str:
    r = env.client.get(f"/api/v1/inventory/balances/{env.loc_b_pub}/{env.prod_pub}", headers=_hdr(env.admin_user))
    assert r.status_code == 200, r.text
    return str(r.json()["balance"]["cost_coverage_status"])


# --- Old goods sold out: goods bought later count again -------------------------------------------


def test_goods_bought_later_get_their_cost_once_old_goods_are_gone(shop: CommerceTestEnv) -> None:
    """The audit case (DATA-04): 5 opening units sold, 10 received with a cost, and the next sale still had no cost."""
    _opening(shop, 5)
    assert _counter_cost(_sell_at_counter(shop, 5))[1] is None
    _receive(shop, 10, 20_000)
    assert _status(shop) == "FULL_VERIFIED"
    assert _counter_cost(_sell_at_counter(shop, 1)) == ("VERIFIED_WEIGHTED_AVG", "20000")
    order = _sell_online(shop, 2)
    assert _snapshot(shop, order)["cogs_amount_at_issue"] == D("40000")
    assert _book(shop) == (7, 7, D("140000.00"))


def test_one_old_unit_left_keeps_the_cost_unknown(shop: CommerceTestEnv) -> None:
    _opening(shop, 5)
    _sell_at_counter(shop, 4)
    _receive(shop, 10, 20_000)
    assert _status(shop) == "PARTIAL_OPENING_UNVERIFIED"
    # The last old unit leaves with this sale, so its cost is not known; the one after it is.
    assert _counter_cost(_sell_at_counter(shop, 2)) == ("PARTIAL_OPENING_UNVERIFIED", None)
    assert _counter_cost(_sell_at_counter(shop, 1)) == ("VERIFIED_WEIGHTED_AVG", "20000")


# --- Declaring a cost -----------------------------------------------------------------------------


def test_a_declared_cost_moves_money_and_no_goods(shop: CommerceTestEnv) -> None:
    _opening(shop, 5)
    before = _rows(shop, "SELECT reserved_quantity, opening_quantity, posted_movements_net, last_movement_at FROM stock_balances ORDER BY id")
    r = _declare(shop, 5, "12000.50")
    assert r.status_code == 201, r.text
    body = r.json()
    assert (body["status"], body["unit_cost"], body["lines"][0]["quantity"]) == ("POSTED", "12000.5", 5)
    assert _book(shop) == (5, 5, D("60002.50"))
    assert before == _rows(shop, "SELECT reserved_quantity, opening_quantity, posted_movements_net, last_movement_at FROM stock_balances ORDER BY id")

    [move] = _moves(shop, "COST_DECLARATION")
    assert (move["quantity_delta"], move["verified_quantity_delta"], move["cost_value_delta"]) == (0, 5, D("60002.50"))
    assert move["reference_code"] == body["declaration_code"] and "HĐ 0012/2026" in move["reason"]
    assert move["created_by_user_id"] is not None
    assert _counter_cost(_sell_at_counter(shop, 2)) == ("VERIFIED_WEIGHTED_AVG", "12000.5")
    assert _book(shop)[:2] == (3, 3)

    with session_scope(shop.settings) as s:
        assert [c["issue_count"] for c in run_stock_checks(s, source_namespace=shop.source_namespace)["checks"]][:2] == [0, 0]
    # The movement list of the product still opens and shows the declaration in words.
    detail = shop.client.get(f"/api/v1/inventory/balances/{shop.loc_b_pub}/{shop.prod_pub}", headers=_hdr(shop.admin_user)).json()
    assert "COST_DECLARATION" in [m["movement_type"] for m in detail["movements"]]


def test_past_sales_keep_what_they_were_booked_with(shop: CommerceTestEnv) -> None:
    _opening(shop, 5)
    order = _sell_online(shop, 2)
    assert _declare(shop, 3).status_code == 201
    snap = _snapshot(shop, order)
    assert (snap["cost_basis_status"], snap["cogs_amount_at_issue"]) == ("UNVERIFIED_OPENING_ONLY", None)


def test_declared_goods_mix_with_bought_goods_at_the_average(shop: CommerceTestEnv) -> None:
    _opening(shop, 5)
    _receive(shop, 5, 20_000)
    assert _declare(shop, 5, "10000").status_code == 201
    assert _book(shop) == (10, 10, D("150000.00"))
    assert _counter_cost(_sell_at_counter(shop, 1)) == ("VERIFIED_WEIGHTED_AVG", "15000")
    # The last price actually paid is still the receipt, not the old document.
    assert _rows(shop, "SELECT latest_verified_unit_cost AS c FROM stock_balances WHERE location_id = :l AND product_id = :p", l=shop.loc_b_id, p=shop.prod_id) == [{"c": D("20000.0000")}]


def test_a_document_may_cover_only_part_of_the_goods(shop: CommerceTestEnv) -> None:
    _opening(shop, 5)
    assert _declare(shop, 3).status_code == 201
    assert (_book(shop), _status(shop)) == ((5, 3, D("30000.00")), "PARTIAL_OPENING_UNVERIFIED")
    too_many = _declare(shop, 3)
    assert (too_many.status_code, too_many.json()["error_code"]) == (409, "COST_DECLARATION_STOCK_CHANGED")
    assert "chỉ còn 2" in too_many.json()["message"]
    assert _declare(shop, 2, "20000").status_code == 201
    assert (_book(shop), _status(shop)) == ((5, 5, D("70000.00")), "FULL_VERIFIED")


@pytest.mark.parametrize(
    "bad",
    [
        {"unit_cost": "0"},
        {"unit_cost": "-1"},
        {"unit_cost": "10000.123"},
        {"evidence_reference": "  "},
        {"reason": ""},
        {"evidence_date": (_today() + timedelta(days=1)).isoformat()},
        {"lines": []},
    ],
    ids=["zero", "negative", "three-decimals", "no-document", "no-reason", "future-document", "no-location"],
)
def test_a_declaration_needs_a_price_a_document_and_a_reason(shop: CommerceTestEnv, bad: dict[str, Any]) -> None:
    _opening(shop, 5)
    r = _declare(shop, 5, **{"cost": bad.pop("unit_cost")} if "unit_cost" in bad else {}, **bad)
    assert r.status_code == 422, r.text
    assert _book(shop) == (5, 0, D("0.00"))


def test_the_same_request_counts_once(shop: CommerceTestEnv) -> None:
    _opening(shop, 5)
    first = _declare(shop, 5, idempotency_key="khai-1")
    again = _declare(shop, 5, idempotency_key="khai-1")
    assert (first.status_code, again.status_code, again.json()["idempotent_replay"]) == (201, 200, True)
    other = _declare(shop, 5, "99", idempotency_key="khai-1")
    assert (other.status_code, other.json()["error_code"]) == (409, "IDEMPOTENCY_KEY_CONFLICT")
    assert _book(shop) == (5, 5, D("50000.00"))


def test_two_people_cannot_declare_the_same_goods(shop: CommerceTestEnv) -> None:
    _opening(shop, 5)
    codes = _run_together(lambda: _declare(shop, 5).status_code, lambda: _declare(shop, 5, "20000").status_code)
    assert sorted(codes) == [201, 409]
    on_hand, held, pool = _book(shop)
    assert (on_hand, held) == (5, 5) and pool in (D("50000.00"), D("100000.00"))


def test_a_double_click_declares_once(shop: CommerceTestEnv) -> None:
    _opening(shop, 5)
    with ThreadPoolExecutor(max_workers=2) as pool, session_scope(shop.settings) as holder:
        # Both clicks pass the first look-up, then wait for the same stock row.
        holder.execute(text("SELECT id FROM stock_balances WHERE product_id = :p FOR UPDATE"), {"p": shop.prod_id})
        clicks = [pool.submit(_declare, shop, 5, idempotency_key="bam-doi") for _ in range(2)]
        me = {"me": holder.scalar(text("SELECT pg_backend_pid()"))}
        waiting = text(  # the first click waits for this session, the second one for this session or for the first
            "WITH first AS (SELECT pid FROM pg_stat_activity WHERE :me = ANY(pg_blocking_pids(pid))) "
            "SELECT count(*) FROM pg_stat_activity WHERE pg_blocking_pids(pid) && "
            "(ARRAY[CAST(:me AS integer)] || ARRAY(SELECT pid FROM first))"
        )
        for _ in range(100):
            with session_scope(shop.settings) as watcher:
                if watcher.scalar(waiting, me) == 2:
                    break
            time.sleep(0.1)
        else:
            raise AssertionError("both requests should be waiting for the stock row")
        holder.rollback()
        done = [click.result(timeout=40) for click in clicks]
    assert sorted(r.status_code for r in done) == [200, 201]
    assert len({r.json()["declaration_id"] for r in done}) == 1
    assert _book(shop) == (5, 5, D("50000.00"))


# --- Taking a mistake back -------------------------------------------------------------------------


def test_a_mistake_can_be_taken_back_until_the_goods_move(shop: CommerceTestEnv) -> None:
    _opening(shop, 5)
    wrong = _declare(shop, 5, "100000").json()
    done = _void(shop, wrong["declaration_id"])
    assert (done.status_code, done.json()["status"], done.json()["void_reason"]) == (200, "VOIDED", "Gõ nhầm số tiền")
    assert _void(shop, wrong["declaration_id"]).json()["idempotent_replay"] is True
    assert _book(shop) == (5, 0, D("0.00"))
    assert _rows(shop, "SELECT latest_verified_unit_cost AS c FROM stock_balances WHERE location_id = :l AND product_id = :p", l=shop.loc_b_id, p=shop.prod_id) == [{"c": None}]

    right = _declare(shop, 5, "10000").json()
    assert _counter_cost(_sell_at_counter(shop, 1)) == ("VERIFIED_WEIGHTED_AVG", "10000")
    late = _void(shop, right["declaration_id"])
    assert (late.status_code, late.json()["error_code"]) == (409, "COST_DECLARATION_ALREADY_USED")
    assert _book(shop) == (4, 4, D("40000.00"))


# --- Who may do it ---------------------------------------------------------------------------------


def test_only_people_who_may_see_cost_and_only_for_their_store(shop: CommerceTestEnv) -> None:
    _opening(shop, 5)
    with session_scope(shop.settings) as s:
        s.execute(text("UPDATE stock_balances SET opening_quantity = 3, on_hand_quantity = 3 WHERE location_id = :l"), {"l": shop.loc_a_id})
        s.commit()
    listing = {"params": {"product_id": shop.prod_pub}}
    assert shop.client.get(API, **listing).status_code == 401
    assert shop.client.get(API, headers=_hdr(shop.staff_a_user), **listing).status_code == 403
    assert _declare(shop, 5, user=shop.staff_a_user).status_code == 403
    assert _declare(shop, 5, user=shop.bm_a_user).status_code == 403  # manager of store A, goods of store B
    assert _book(shop) == (5, 0, D("0.00"))

    both = [{"location_id": shop.loc_a_pub, "quantity": 3}, {"location_id": shop.loc_b_pub, "quantity": 5}]
    assert _declare(shop, 0, user=shop.bm_a_user, lines=both).status_code == 403
    seen = shop.client.get(API, headers=_hdr(shop.bm_a_user), **listing).json()
    assert [row["location_id"] for row in seen["locations"]] == [shop.loc_a_pub]

    done = _declare(shop, 0, lines=both).json()
    assert len(done["lines"]) == 2
    seen = shop.client.get(API, headers=_hdr(shop.bm_a_user), **listing).json()
    assert (seen["locations"], len(seen["declarations"][0]["lines"]), seen["declarations"][0]["covers_other_locations"]) == ([], 1, True)
    assert _void(shop, done["declaration_id"], user=shop.bm_a_user).status_code == 404
    # The audit trail names the person and the document, never the price.
    [event] = _rows(shop, "SELECT summary_vi, details_redacted_json AS details FROM central_audit_events WHERE event_action = 'STOCK_COST_DECLARED'")
    assert json.loads(event["details"]) == {"units": 8, "evidence_reference": "HĐ 0012/2026"}
    assert "10000" not in event["summary_vi"]


def test_going_back_a_release_never_drops_a_declared_cost(shop: CommerceTestEnv) -> None:
    def _to(step: str, revision: str) -> None:
        dsn = shop.engine.url.render_as_string(hide_password=False)
        with shop.engine.connect() as conn:
            conn.execute(text(f'SET search_path TO "{shop.schema_name}"'))
            getattr(command, step)(_make_alembic_config(conn, shop.schema_name, dsn), revision)
            conn.commit()

    _to("downgrade", "20270106_0070")
    _to("upgrade", "head")
    _opening(shop, 5)
    assert _declare(shop, 5).status_code == 201
    with pytest.raises(RuntimeError, match="fix forward"):
        _to("downgrade", "20270106_0070")
    assert _book(shop) == (5, 5, D("50000.00"))
