"""W1-09 (INV-03): the per-product totals equal the shelves even when two stock moves finish at the same moment."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
import secrets
import threading
import time
from typing import Any

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select, text

from app.db.session import session_scope
from app.modules.commerce import reservation_service
from app.modules.finance import service as finance_service
from app.modules.inventory import service as inventory_service
from app.modules.inventory.models import StockLedgerEntry
from app.modules.purchasing import service as purchasing_service
from app.modules.sales import operational_service
from tests.commerce.conftest import CommerceTestEnv, commerce_env  # noqa: F401
from tests.commerce.test_issue_costing import (  # noqa: F401  (shop is a fixture)
    _opening,
    _order_online,
    _pay,
    _receive,
    _rows,
    _sell_at_counter,
    shop,
)
from tests.commerce.test_order_money_stock_closure import _hdr, _run_together
from tests.sales.test_sale_date_policy import _confirm, _day, _draft

INV = "/api/v1/inventory"
SYNC = "_sync_legacy_projections_for_products_in_tx"
Job = Callable[[], int]


class _OwnClient:
    """One HTTP client per thread: requests that share a client share its event loop and would queue up by themselves."""

    def __init__(self, app: Any) -> None:
        self._app, self._mine = app, threading.local()

    def __getattr__(self, name: str) -> Any:
        if not hasattr(self._mine, "client"):
            self._mine.client = TestClient(self._app)
        return getattr(self._mine.client, name)


@pytest.fixture
def store(shop: CommerceTestEnv, monkeypatch: pytest.MonkeyPatch) -> CommerceTestEnv:  # noqa: F811
    """Fifty units at each of the two branches, and totals that say so."""
    # Tests running side by side share one database, so they would wait for each other's stock locks too.
    lock = inventory_service._lock_namespace
    monkeypatch.setattr(inventory_service, "_lock_namespace", lambda s, key: lock(s, f"{shop.schema_name}|{key}"))
    shop = replace(shop, client=_OwnClient(shop.client.app))
    _opening(shop, 50, location_id=shop.loc_a_id)
    _opening(shop, 50)
    with session_scope(shop.settings) as s:
        inventory_service._sync_legacy_projections_for_products_in_tx(
            s,
            source_namespace=shop.source_namespace,
            product_ids=[shop.prod_id],
            actor_user_id=None,
            now=inventory_service._utc_now(),
        )
        s.commit()
    _totals(shop, 50, 50)
    return shop


@pytest.fixture
def side_by_side(monkeypatch: pytest.MonkeyPatch) -> Callable[..., list[Any]]:
    """Both jobs change their shelf first and only then, together, bring the totals up to date.

    `last` names a movement type: the job that wrote it is held back a little, so the other one is past its totals.
    """

    def _run(*jobs: Job, last: str | None = None) -> list[Any]:
        real, gate = inventory_service._sync_legacy_projections_for_products_in_tx, threading.Barrier(len(jobs))

        def _together(session: Any, **kwargs: Any) -> None:
            mine = session.scalar(select(StockLedgerEntry.movement_type).order_by(StockLedgerEntry.id.desc()).limit(1))
            try:
                gate.wait(timeout=2)
            except threading.BrokenBarrierError:
                pass  # the other job waits for a lock this one holds: they were never side by side
            if mine == last:
                time.sleep(0.4)
            real(session, **kwargs)

        with monkeypatch.context() as patch:
            for module in (inventory_service, operational_service, reservation_service, purchasing_service, finance_service):
                patch.setattr(module, SYNC, _together)
            return _run_together(*jobs)

    return _run


def _totals(env: CommerceTestEnv, at_a: int, at_b: int) -> None:
    """The shelves hold what is expected, and every total says the same."""
    shelves = {
        r["location_id"]: (r["on_hand_quantity"], r["quantity_on_hand"])
        for r in _rows(
            env,
            """
            SELECT b.location_id, b.on_hand_quantity, l.quantity_on_hand
            FROM stock_balances b JOIN org_locations o ON o.id = b.location_id
            LEFT JOIN inventory_location_stocks l
              ON l.product_id = b.product_id AND l.location = coalesce(o.legacy_inventory_location, o.location_name)
            WHERE b.product_id = :p
            """,
            p=env.prod_id,
        )
    }
    assert shelves == {env.loc_a_id: (at_a, at_a), env.loc_b_id: (at_b, at_b)}
    total = _rows(env, "SELECT on_hand_quantity FROM inventory_items WHERE product_id = :p", p=env.prod_id)
    assert [r["on_hand_quantity"] for r in total] == [at_a + at_b]


def _doc(env: CommerceTestEnv, loc: str, delta: int) -> Job:
    return lambda: env.client.post(
        f"{INV}/documents",
        headers=_hdr(env.admin_user),
        json={
            "location_id": loc,
            "doc_type": "DISCREPANCY_ADJUSTMENT",
            "reason": "Đếm lại kệ hàng",
            "lines": [{"product_id": env.prod_pub, "quantity_delta": delta}],
        },
    ).status_code


def _sale_at_b(env: CommerceTestEnv, qty: int) -> Job:
    return lambda: 200 if _sell_at_counter(env, qty)["status"] == "CONFIRMED" else 0


def _transfer(env: CommerceTestEnv, src: str, dst: str, qty: int) -> str:
    r = env.client.post(
        f"{INV}/transfers",
        headers=_hdr(env.admin_user),
        json={"source_location_id": src, "destination_location_id": dst, "lines": [{"product_id": env.prod_pub, "requested_qty": qty}]},
    )
    assert r.status_code == 201, r.text
    return str(r.json()["transfer_id"])


def _step(env: CommerceTestEnv, trf: str, step: str, **body: Any) -> Job:
    return lambda: env.client.post(f"{INV}/transfers/{trf}/{step}", headers=_hdr(env.admin_user), json=body).status_code


def _import_job(env: CommerceTestEnv, rows: list[tuple[str, int]]) -> Job:
    ext = _rows(env, "SELECT external_product_id AS e FROM products WHERE id = :p", p=env.prod_id)[0]["e"]
    csv = "snapshot_date,product_id,location,quantity_on_hand\n" + "".join(f"{_day(0)},{ext},{loc},{qty}\n" for loc, qty in rows)
    r = env.client.post(
        f"{INV}/imports/preview", headers=_hdr(env.admin_user), json={"filename": f"ton_{secrets.token_hex(3)}.csv", "csv_text": csv}
    )
    assert r.status_code in (200, 201), r.text
    assert r.json()["errors_preview"] == [], r.text
    batch = r.json()["batch"]["import_id"] if "batch" in r.json() else r.json()["import_id"]
    return lambda: env.client.post(f"{INV}/imports/{batch}/commit", headers=_hdr(env.admin_user), json={}).status_code


def test_a_sale_and_an_adjustment_at_two_branches(store: CommerceTestEnv, side_by_side: Any) -> None:
    assert side_by_side(_sale_at_b(store, 5), _doc(store, store.loc_a_pub, -10)) == [200, 201]
    _totals(store, 40, 45)


def test_two_adjustments_whatever_order_they_finish_in(store: CommerceTestEnv, side_by_side: Any) -> None:
    for last in ("DISCREPANCY_IN", "DISCREPANCY_OUT"):
        assert side_by_side(_doc(store, store.loc_a_pub, -5), _doc(store, store.loc_b_pub, 3), last=last) == [201, 201]
    _totals(store, 40, 56)


def test_the_first_total_of_a_product_is_written_once(store: CommerceTestEnv, side_by_side: Any) -> None:
    with session_scope(store.settings) as s:
        s.execute(text("DELETE FROM inventory_items WHERE product_id = :p"), {"p": store.prod_id})
        s.execute(text("DELETE FROM inventory_location_stocks WHERE product_id = :p"), {"p": store.prod_id})
        s.commit()
    assert side_by_side(_doc(store, store.loc_a_pub, -5), _doc(store, store.loc_b_pub, -5)) == [201, 201]
    _totals(store, 45, 45)


def test_goods_sent_both_ways_do_not_block_each_other(store: CommerceTestEnv, side_by_side: Any) -> None:
    there = _transfer(store, store.loc_a_pub, store.loc_b_pub, 4)
    back = _transfer(store, store.loc_b_pub, store.loc_a_pub, 7)
    assert side_by_side(_step(store, there, "dispatch"), _step(store, back, "dispatch")) == [200, 200]
    _totals(store, 46, 43)
    lines = lambda qty: {"lines": [{"product_id": store.prod_pub, "received_qty": qty}]}  # noqa: E731
    assert side_by_side(_step(store, there, "receive", **lines(4)), _step(store, back, "receive", **lines(7))) == [200, 200]
    _totals(store, 53, 47)


def test_two_products_listed_in_opposite_order_do_not_deadlock(store: CommerceTestEnv) -> None:
    r = store.client.post(
        "/api/v1/products",
        headers=_hdr(store.admin_user),
        json={"product_name": "Trà gừng túi lọc", "category": "Đồ uống", "unit": "gói", "selling_price": 30_000},
    )
    assert r.status_code == 201, r.text
    other = str(r.json()["product_id"])

    def _move(src: str, dst: str, products: list[str]) -> Job:
        body = {
            "source_location_id": src,
            "destination_location_id": dst,
            "lines": [{"product_id": p, "requested_qty": 1} for p in products],
        }
        made = store.client.post(f"{INV}/transfers", headers=_hdr(store.admin_user), json=body)
        assert made.status_code == 201, made.text
        return _step(store, made.json()["transfer_id"], "dispatch")

    for loc in (store.loc_a_pub, store.loc_b_pub):
        lines = [{"product_id": other, "quantity_delta": 10}]
        body = {"location_id": loc, "doc_type": "DISCREPANCY_ADJUSTMENT", "reason": "Hàng mới", "lines": lines}
        assert store.client.post(f"{INV}/documents", headers=_hdr(store.admin_user), json=body).status_code == 201
    a, b, both = store.loc_a_pub, store.loc_b_pub, [store.prod_pub, other]
    jobs = [_move(a, b, both), _move(b, a, both[::-1]), _move(a, b, both[::-1]), _move(b, a, both)]
    assert _run_together(*jobs) == [200] * 4
    _totals(store, 48, 48)
    left = _rows(
        store,
        """
        SELECT i.on_hand_quantity AS total, (SELECT sum(b.on_hand_quantity) FROM stock_balances b WHERE b.product_id = p.id) AS shelves
        FROM products p JOIN inventory_items i ON i.product_id = p.id WHERE p.public_id = :p OR p.external_product_id = :p
        """,
        p=other,
    )
    assert [(r["total"], int(r["shelves"])) for r in left] == [(16, 16)]


def test_a_file_with_the_whole_catalog_needs_few_locks(store: CommerceTestEnv) -> None:
    with session_scope(store.settings) as s:
        inventory_service.lock_stock_totals_in_tx(s, source_namespace=store.source_namespace, product_ids=range(1, 10_001))
        held = s.scalar(text("SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND pid = pg_backend_pid()"))
        s.rollback()
    assert held == 256


def test_an_online_order_paid_while_the_other_branch_adjusts(store: CommerceTestEnv, side_by_side: Any) -> None:
    order = _order_online(store, 2)

    def _paid() -> int:
        _pay(store, order)
        return 200

    assert side_by_side(_paid, _doc(store, store.loc_a_pub, -10)) == [200, 201]
    _totals(store, 40, 48)


def test_a_purchase_received_while_the_other_branch_adjusts(store: CommerceTestEnv, side_by_side: Any) -> None:
    def _bought() -> int:
        _receive(store, 6, 20_000)
        return 201

    assert side_by_side(_bought, _doc(store, store.loc_a_pub, -10)) == [201, 201]
    _totals(store, 40, 56)


def test_the_old_adjustment_screen_sees_the_other_branch(store: CommerceTestEnv, side_by_side: Any) -> None:
    """It reads every balance of the product before it waits, so the total must not come from that first look."""

    def _old_screen() -> int:
        return store.client.post(
            f"{INV}/adjustments",
            headers=_hdr(store.admin_user),
            json={
                "product_id": store.prod_pub,
                "adjustment_type": "CORRECTION",
                "quantity_delta": -5,
                "reason": "Sửa số tồn",
                "location_id": None,
            },
        ).status_code

    assert side_by_side(_old_screen, _doc(store, store.loc_b_pub, -10), last="LEGACY_ADJUSTMENT") in ([200, 201], [201, 201])
    _totals(store, 45, 40)


def test_a_backdated_sale_and_a_stocktake_choice_do_not_deadlock(store: CommerceTestEnv, side_by_side: Any) -> None:
    """Both write the audit chain and the same total; they must take the two locks in the same order."""
    stk = store.client.post(
        f"{INV}/stocktakes",
        headers=_hdr(store.admin_user),
        json={"location_id": store.loc_b_pub, "lines": [{"product_id": store.prod_pub, "counted_quantity": 48}]},
    ).json()["stocktake_id"]
    _sell_at_counter(store, 3)
    sale = _draft(store, _day(-1), store.bm_a_user, 1)
    results = side_by_side(
        lambda: _confirm(store, sale, store.bm_a_user, backdate_reason="Mất mạng hôm qua").status_code,
        lambda: store.client.post(
            f"{INV}/stocktakes/{stk}/post", headers=_hdr(store.admin_user), json={"conflict_resolution": "KEEP_DIFFERENCE"}
        ).status_code,
        last="STOCKTAKE_LOSS",
    )
    assert results == [200, 200]
    _totals(store, 49, 45)


def test_a_backdated_sale_and_a_called_back_transfer_do_not_deadlock(store: CommerceTestEnv, side_by_side: Any) -> None:
    trf = _transfer(store, store.loc_b_pub, store.loc_a_pub, 8)
    assert _step(store, trf, "dispatch")() == 200
    sale = _draft(store, _day(-1), store.bm_a_user, 1)
    results = side_by_side(
        lambda: _confirm(store, sale, store.bm_a_user, backdate_reason="Mất mạng hôm qua").status_code,
        _step(store, trf, "cancel", reason="Gửi nhầm hàng"),
        last="TRANSFER_RETURN_IN",
    )
    assert results == [200, 200]
    _totals(store, 49, 50)
    events = _rows(store, "SELECT event_action FROM central_audit_events WHERE event_action = 'STOCK_TRANSFER_CANCELLED'")
    assert len(events) == 1


def test_a_stock_file_and_a_sale_at_the_same_time(store: CommerceTestEnv, side_by_side: Any) -> None:
    commit = _import_job(store, [("Cửa hàng Quận 1", 30)])
    assert side_by_side(commit, _sale_at_b(store, 5)) == [200, 200]
    _totals(store, 30, 45)


def test_a_stock_file_that_changes_nothing_keeps_the_whole_total(store: CommerceTestEnv) -> None:
    """Goods without a known place count in the total, so the file may not replace it with the listed places only."""
    with session_scope(store.settings) as s:
        s.execute(text("UPDATE org_locations SET is_system_unknown = true WHERE id = :l"), {"l": store.loc_b_id})
        s.execute(text("DELETE FROM inventory_location_stocks WHERE product_id = :p AND location = 'Cửa hàng Quận 3'"), {"p": store.prod_id})
        s.commit()
    assert _import_job(store, [("Cửa hàng Quận 1", 50)])() == 200
    total = _rows(store, "SELECT on_hand_quantity FROM inventory_items WHERE product_id = :p", p=store.prod_id)
    assert [r["on_hand_quantity"] for r in total] == [100]


def test_the_largest_stock_file_is_posted_whole(store: CommerceTestEnv) -> None:
    """10,000 rows, the most a file may have: more values than PostgreSQL takes in one statement."""
    with session_scope(store.settings) as s:
        s.execute(
            text(
                """
                INSERT INTO products (public_id, source_namespace, external_product_id, product_code, product_name,
                                      category_id, data_classification, unit, currency, status, created_at, updated_at)
                SELECT 'prd_big' || n, p.source_namespace, 'BIG-' || n, 'SP' || lpad((100000 + n)::text, 6, '0'), 'Hàng ' || n,
                       p.category_id, p.data_classification, p.unit, p.currency, p.status, now(), now()
                FROM products p, generate_series(1, 5000) n WHERE p.id = :p
                """
            ),
            {"p": store.prod_id},
        )
        s.commit()
    csv = "snapshot_date,product_id,location,quantity_on_hand\n" + "".join(
        f"{_day(0)},BIG-{n},{loc},{n % 7}\n" for n in range(1, 5001) for loc in ("Cửa hàng Quận 1", "Cửa hàng Quận 3")
    )
    headers = _hdr(store.admin_user)
    r = store.client.post(f"{INV}/imports/preview", headers=headers, json={"filename": "ca_danh_muc.csv", "csv_text": csv})
    assert r.json()["errors_preview"] == [], r.text[:300]
    batch = r.json()["batch"]["import_id"] if "batch" in r.json() else r.json()["import_id"]
    r = store.client.post(f"{INV}/imports/{batch}/commit", headers=headers, json={})
    assert r.status_code == 200, r.text[:300]
    checked = _rows(
        store,
        """
        SELECT count(*) AS products, sum(i.on_hand_quantity) AS total, sum(b.shelves) AS shelves, sum(b.places) AS places,
               count(*) FILTER (WHERE i.on_hand_quantity <> b.shelves) AS wrong
        FROM products p JOIN inventory_items i ON i.product_id = p.id
        JOIN (SELECT product_id, sum(on_hand_quantity) AS shelves, count(*) AS places FROM stock_balances GROUP BY 1) b
          ON b.product_id = p.id
        WHERE p.external_product_id LIKE 'BIG-%'
        """,
    )[0]
    expected = 2 * sum(n % 7 for n in range(1, 5001))
    assert {k: int(v) for k, v in checked.items()} == {
        "products": 5000, "total": expected, "shelves": expected, "places": 10_000, "wrong": 0,
    }


def test_many_moves_at_once_end_with_equal_totals(store: CommerceTestEnv) -> None:
    _sell_at_counter(store, 1)  # the first sale ever also opens the sales calendar of the business
    jobs = [_sale_at_b(store, 1) for _ in range(3)] + [_doc(store, store.loc_a_pub, -1) for _ in range(3)]
    results = _run_together(*jobs, _doc(store, store.loc_b_pub, 2), _doc(store, store.loc_a_pub, 2))
    assert sorted(results) == [200] * 3 + [201] * 5
    _totals(store, 49, 48)
