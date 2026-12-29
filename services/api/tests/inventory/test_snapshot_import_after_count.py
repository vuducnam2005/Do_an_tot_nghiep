"""W3-02 (RISK-01): a stock file never undoes the sales that happened after its goods were counted."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import secrets
from typing import Any

import pytest

from tests.commerce.conftest import CommerceTestEnv, commerce_env  # noqa: F401
from tests.commerce.test_issue_costing import _receive, _rows, _sell_at_counter, shop  # noqa: F401  (shop is a fixture)
from tests.commerce.test_order_money_stock_closure import _hdr
from tests.inventory.test_stock_totals_concurrency import INV, _doc, _step, _totals, _transfer, store  # noqa: F401
from tests.sales.test_sale_date_policy import _day

RECONCILED = "SELECT quantity_delta, reason FROM stock_ledger_entries WHERE movement_type = 'SNAPSHOT_RECONCILE'"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _file(env: CommerceTestEnv, qty: int, *, location: str = "Cửa hàng Quận 3") -> str:
    """Check a one-line file for branch B (50 units on the shelf) and return its id."""
    ext = _rows(env, "SELECT external_product_id AS e FROM products WHERE id = :p", p=env.prod_id)[0]["e"]
    r = env.client.post(
        f"{INV}/imports/preview",
        headers=_hdr(env.admin_user),
        json={
            "filename": f"dem_{secrets.token_hex(3)}.csv",
            "csv_text": f"snapshot_date,product_id,location,quantity_on_hand\n{_day(0)},{ext},{location},{qty}\n",
        },
    )
    assert r.status_code == 200 and r.json()["can_commit"], r.text
    return str(r.json()["import_id"])


def _commit(env: CommerceTestEnv, import_id: str, **body: Any) -> Any:
    return env.client.post(f"{INV}/imports/{import_id}/commit", headers=_hdr(env.admin_user), json=body)


def _refused(env: CommerceTestEnv, r: Any, code: str, at_b: int) -> str:
    """Refused with this code, and neither the stock nor the ledger moved."""
    assert (r.status_code, r.json()["error_code"]) == (409, code), r.text
    _totals(env, 50, at_b)
    assert _rows(env, RECONCILED) == []
    return str(r.json()["message"])


def test_a_sale_after_the_count_is_not_undone(store: CommerceTestEnv) -> None:  # noqa: F811
    counted_at, batch = _now(), _file(store, 48)
    _sell_at_counter(store, 3)

    message = _refused(store, _commit(store, batch), "INVENTORY_IMPORT_STOCK_MOVED", 47)
    assert "Cửa hàng Quận 3" in message

    # 48 were counted and 3 were sold afterwards. The same check of the file can be confirmed once the time is known.
    assert _commit(store, batch, counted_at=counted_at).status_code == 200
    _totals(store, 50, 45)
    [entry] = _rows(store, RECONCILED)
    assert entry["quantity_delta"] == -2
    assert "đếm lúc" in entry["reason"]
    [adjusted] = _rows(
        store, "SELECT quantity_before, quantity_after FROM inventory_adjustments WHERE adjustment_type = 'SNAPSHOT_IMPORT'"
    )
    assert (adjusted["quantity_before"], adjusted["quantity_after"]) == (97, 95)
    # What was counted stays on record as it was counted.
    [record] = _rows(store, "SELECT quantity_on_hand FROM inventory_snapshot_records WHERE import_batch_id IS NOT NULL")
    assert record["quantity_on_hand"] == 48

    assert _commit(store, batch).json()["idempotent_replay"] is True
    _totals(store, 50, 45)


def test_a_count_made_after_the_sale_is_taken_as_it_is(store: CommerceTestEnv) -> None:  # noqa: F811
    _sell_at_counter(store, 3)
    assert _commit(store, _file(store, 46), counted_at=_now()).status_code == 200
    _totals(store, 50, 46)


def test_goods_received_and_sent_after_the_count_are_added(store: CommerceTestEnv) -> None:  # noqa: F811
    counted_at, batch = _now(), _file(store, 50)
    _receive(store, 10, 1000, location=store.loc_b_pub)
    trf = _transfer(store, store.loc_b_pub, store.loc_a_pub, 4)
    assert _step(store, trf, "dispatch")() == 200
    assert _commit(store, batch, counted_at=counted_at).status_code == 200
    _totals(store, 50, 56)


def test_a_quiet_day_or_a_move_at_another_branch_needs_no_time(store: CommerceTestEnv) -> None:  # noqa: F811
    batch = _file(store, 40, location="Cửa hàng Quận 1")
    _sell_at_counter(store, 3)
    assert _commit(store, batch).status_code == 200
    _totals(store, 40, 47)


def test_a_newer_correction_by_hand_is_not_overwritten(store: CommerceTestEnv) -> None:  # noqa: F811
    counted_at, batch = _now(), _file(store, 48)
    assert _doc(store, store.loc_b_pub, -5)() == 201
    _refused(store, _commit(store, batch, counted_at=counted_at), "INVENTORY_IMPORT_CORRECTED_LATER", 45)


def test_more_sold_than_counted_is_refused(store: CommerceTestEnv) -> None:  # noqa: F811
    counted_at, batch = _now(), _file(store, 2)
    _sell_at_counter(store, 3)
    _refused(store, _commit(store, batch, counted_at=counted_at), "INVENTORY_IMPORT_COUNT_TOO_LOW", 47)


@pytest.mark.parametrize("moment", ["future", "other_day", "no_timezone"])
def test_a_time_that_cannot_be_the_count_is_refused(store: CommerceTestEnv, moment: str) -> None:  # noqa: F811
    now = datetime.now(timezone.utc)
    given = {
        "future": (now + timedelta(minutes=10)).isoformat(),
        "other_day": (now - timedelta(days=2)).isoformat(),
        "no_timezone": now.replace(tzinfo=None).isoformat(),
    }[moment]
    assert _commit(store, _file(store, 30), counted_at=given).status_code == 422
    _totals(store, 50, 50)
