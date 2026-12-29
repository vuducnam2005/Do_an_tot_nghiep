"""W2-05 (PR-02): a list price can be ended or replaced from a day on; days already past keep the price they had."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import threading
from typing import Any

import pytest

from tests.commerce.conftest import CommerceTestEnv, commerce_env  # noqa: F401
from tests.commerce.test_issue_costing import _opening, shop  # noqa: F401  (shop is a fixture)
from tests.commerce.test_pack_pricing import (
    BASE_PRICE,
    _cart,
    _counter,
    _counter_line,
    _effective,
    _hdr,
    _price,
    _public_product,
    _put,
    _set_stock,
    _today,
    _variant,
)

LISTS = "/api/v1/products/price-lists"
WHY = "Nhà cung cấp tăng giá"


def _day(offset: int) -> date:
    return _today() + timedelta(days=offset)


def _lists(env: CommerceTestEnv, user: dict[str, str] | None = None) -> dict[str, Any]:
    r = env.client.get(LISTS, headers=_hdr(user or env.admin_user))
    assert r.status_code == 200, r.text
    return dict(r.json())


def _rows(env: CommerceTestEnv) -> list[dict[str, Any]]:
    rows = [row for pl in _lists(env)["items"] for row in pl["items"]]
    return sorted(rows, key=lambda row: (row["effective_from"], row["price_item_id"]))


def _periods(env: CommerceTestEnv) -> list[tuple[str, str, str | None]]:
    return [(r["unit_price"], r["effective_from"], r["effective_to"]) for r in _rows(env)]


def _change(env: CommerceTestEnv, row: dict[str, Any], action: str, user: dict[str, str] | None = None, **body: Any) -> Any:
    return env.client.post(
        f"{LISTS}/{row['price_list_id']}/items/{row['price_item_id']}/{action}",
        headers=_hdr(user or env.admin_user),
        json={"reason": WHY, **{k: v.isoformat() if isinstance(v, date) else v for k, v in body.items()}},
    )


def _on(env: CommerceTestEnv, day: date, **params: Any) -> str | None:
    return _effective(env, effective_on=day.isoformat(), **params)["resolved_price"]


def _history(env: CommerceTestEnv) -> list[dict[str, Any]]:
    r = env.client.get(f"/api/v1/products/{env.prod_pub}", headers=_hdr(env.admin_user))
    assert r.status_code == 200, r.text
    return list(r.json()["price_history"])


def test_replace_from_a_later_day_closes_the_old_price_the_day_before(commerce_env: CommerceTestEnv) -> None:  # noqa: F811
    env = commerce_env
    _price(env, 110_000, start=_day(-30))
    r = _change(env, _rows(env)[0], "replace", unit_price="115000", effective_from=_day(7))
    assert r.status_code == 200, r.text
    assert _periods(env) == [
        ("110000", _day(-30).isoformat(), _day(6).isoformat()),
        ("115000", _day(7).isoformat(), None),
    ]
    assert [_on(env, _day(n)) for n in (-30, 0, 6, 7, 400)] == ["110000", "110000", "110000", "115000", "115000"]

    entry = _history(env)[0]
    assert (entry["old_price"], entry["new_price"], entry["effective_from"]) == ("110000", "115000", _day(7).isoformat())
    assert entry["changed_by_username"] and WHY in entry["reason"] and f"{_day(7):%d/%m/%Y}" in entry["reason"]


def test_replace_from_today_reaches_every_channel_and_leaves_yesterday_alone(commerce_env: CommerceTestEnv) -> None:  # noqa: F811
    env = commerce_env
    _set_stock(env, 100)
    _price(env, 110_000, start=_day(-30))
    assert _put(env, None).status_code == 200
    assert (_cart(env)["items"][0]["unit_price_vnd"], _public_product(env)["selling_price_vnd"]) == (110_000, 110_000)

    assert _change(env, _rows(env)[0], "replace", unit_price="115000", effective_from=_day(0)).status_code == 200
    assert _counter_line(env, None)["unit_price_snapshot"] == "115000"
    assert _counter_line(env, None, sale_date=_day(-1).isoformat())["unit_price_snapshot"] == "110000"
    assert (_cart(env)["items"][0]["unit_price_vnd"], _public_product(env)["selling_price_vnd"]) == (115_000, 115_000)


@pytest.mark.parametrize("start", [0, 5])
def test_a_price_with_no_earlier_day_is_swapped_and_stays_in_the_history(commerce_env: CommerceTestEnv, start: int) -> None:  # noqa: F811
    """A typing mistake must be fixable on the day it starts, without two prices on one day."""
    env = commerce_env
    _price(env, 11_000, start=_day(start))
    assert _change(env, _rows(env)[0], "replace", unit_price="110000", effective_from=_day(start)).status_code == 200
    assert _periods(env) == [("110000", _day(start).isoformat(), None)]
    assert [(h["old_price"], h["new_price"]) for h in _history(env)[:2]] == [("11000", "110000"), (None, "11000")]


def test_end_falls_back_to_the_next_price_and_says_which(commerce_env: CommerceTestEnv) -> None:  # noqa: F811
    env = commerce_env
    _price(env, 110_000, start=_day(-3))
    _price(env, 105_000, start=_day(-3), location_id=env.loc_b_pub)
    branch = next(r for r in _rows(env) if r["scope_type"] == "LOCATION")
    r = _change(env, branch, "end", end_from=_day(1))
    assert (r.status_code, r.json()) == (
        200,
        {"end_from": _day(1).isoformat(), "last_day": _day(0).isoformat(), "next_price": "110000", "next_price_source": "GLOBAL_PRICE_LIST"},
    )
    assert [_on(env, _day(n), location_id=env.loc_b_pub) for n in (0, 1)] == ["105000", "110000"]

    chain = next(r for r in _rows(env) if r["scope_type"] == "GLOBAL")
    r = _change(env, chain, "end", end_from=_day(0))
    assert (r.json()["next_price"], r.json()["next_price_source"]) == (str(BASE_PRICE), "PRODUCT_BASE")
    assert [_on(env, _day(n)) for n in (-1, 0)] == ["110000", str(BASE_PRICE)]
    entry = _history(env)[0]
    assert (entry["old_price"], entry["new_price"], entry["effective_from"]) == ("110000", None, _day(0).isoformat())


def test_ending_a_branch_price_names_the_channel_price_the_counter_will_use(commerce_env: CommerceTestEnv) -> None:  # noqa: F811
    env = commerce_env
    _set_stock(env, 10)
    _price(env, 105_000, start=_day(-3), location_id=env.loc_b_pub)
    channel = _counter(env, None).json()["sales_channel_snapshot"]
    _price(env, 108_000, start=_day(-3), channel=channel)
    branch = next(r for r in _rows(env) if r["scope_type"] == "LOCATION")
    r = _change(env, branch, "end", end_from=_day(0))
    assert (r.json()["next_price"], r.json()["next_price_source"]) == ("108000", "CHANNEL_PRICE_LIST")
    assert _counter_line(env, None)["unit_price_snapshot"] == "108000"


def test_end_before_a_price_starts_takes_it_off_the_list(commerce_env: CommerceTestEnv) -> None:  # noqa: F811
    env = commerce_env
    _price(env, 99_000, start=_day(10), end=_day(20))
    r = _change(env, _rows(env)[0], "end", end_from=_day(10))
    assert (r.status_code, r.json()["last_day"]) == (200, None)
    assert _periods(env) == [] and _on(env, _day(12)) == str(BASE_PRICE)
    assert (_history(env)[0]["old_price"], _history(env)[0]["new_price"]) == ("99000", None)
    # The freed days can be priced again.
    _price(env, 98_000, start=_day(10), end=_day(20))
    assert _on(env, _day(12)) == "98000"


def test_ending_the_only_price_of_a_pack_is_reported_as_unsellable(commerce_env: CommerceTestEnv) -> None:  # noqa: F811
    env = commerce_env
    _set_stock(env, 100)
    case = _variant(env, "Thùng 24 gói", unit="Thùng", factor=24)
    _price(env, 2_600_000, variant_id=case, start=_day(-1))
    assert _counter_line(env, case)["unit_price_snapshot"] == "2600000"
    r = _change(env, _rows(env)[0], "end", end_from=_day(0))
    assert (r.json()["next_price"], r.json()["next_price_source"]) == (None, "UNSET")
    assert _counter(env, case).status_code == 422


@pytest.mark.parametrize(
    ("action", "body", "code"),
    [
        ("replace", {"unit_price": "115000", "effective_from": _day(-1)}, 422),
        ("end", {"end_from": _day(-1)}, 422),
        ("replace", {"unit_price": "115000", "effective_from": _day(6)}, 409),
        ("end", {"end_from": _day(6)}, 409),
        ("replace", {"unit_price": "115000", "effective_from": _day(2), "effective_to": _day(9)}, 409),
        ("replace", {"unit_price": "115000", "effective_from": _day(2), "effective_to": _day(1)}, 422),
        ("replace", {"unit_price": "-1", "effective_from": _day(2)}, 422),
        ("replace", {"unit_price": "115000", "effective_from": _day(2), "reason": "  "}, 422),
        ("end", {"end_from": _day(2), "reason": ""}, 422),
    ],
)
def test_a_refused_change_leaves_prices_and_history_as_they_were(
    commerce_env: CommerceTestEnv, action: str, body: dict[str, Any], code: int  # noqa: F811
) -> None:
    env = commerce_env
    _price(env, 110_000, start=_day(-5), end=_day(5))
    _price(env, 120_500, start=_day(8))
    before = (_periods(env), _history(env))
    r = _change(env, _rows(env)[0], action, **body)
    assert r.status_code == code, r.text
    assert (_periods(env), _history(env)) == before


def test_only_people_who_may_price_that_place_can_change_it(commerce_env: CommerceTestEnv) -> None:  # noqa: F811
    env = commerce_env
    _price(env, 110_000, start=_day(-5))
    _price(env, 105_000, start=_day(-5), location_id=env.loc_b_pub)
    before = _periods(env)
    chain, branch_b = sorted(_rows(env), key=lambda r: r["scope_type"])
    for row in (chain, branch_b):
        for user in (env.staff_a_user, env.bm_a_user):
            for action, body in (("end", {"end_from": _day(1)}), ("replace", {"unit_price": "1", "effective_from": _day(1)})):
                assert _change(env, row, action, user=user, **body).status_code == 403
    assert [(pl["scope_type"], pl["can_change_prices"]) for pl in _lists(env, env.bm_a_user)["items"]] == [("GLOBAL", False)]
    seen_by_b = {pl["scope_type"]: pl["can_change_prices"] for pl in _lists(env, env.bm_b_user)["items"]}
    assert seen_by_b == {"GLOBAL": False, "LOCATION": True}
    anonymous = env.client.post(f"{LISTS}/{chain['price_list_id']}/items/{chain['price_item_id']}/end", json={})
    assert anonymous.status_code == 401
    mixed = {**chain, "price_item_id": branch_b["price_item_id"]}
    assert _change(env, mixed, "end", end_from=_day(1)).status_code == 404
    assert _periods(env) == before
    assert _change(env, branch_b, "end", user=env.bm_b_user, end_from=_day(1)).status_code == 200


def test_two_people_replacing_at_once_leave_one_price_per_day(commerce_env: CommerceTestEnv) -> None:  # noqa: F811
    env = commerce_env
    _price(env, 110_000, start=_day(-5))
    row, gate = _rows(env)[0], threading.Barrier(2)

    def go(amount: str) -> int:
        gate.wait(10)
        return int(_change(env, row, "replace", unit_price=amount, effective_from=_day(1)).status_code)

    with ThreadPoolExecutor(2) as pool:
        codes = sorted(pool.map(go, ("115000", "116000")))
    assert codes == [200, 409]
    periods = _periods(env)
    assert len(periods) == 2 and periods[0] == ("110000", _day(-5).isoformat(), _day(0).isoformat())


def test_a_confirmed_sale_keeps_the_price_it_was_sold_at(shop: CommerceTestEnv) -> None:  # noqa: F811
    env = shop
    _opening(env, 10, location_id=env.loc_b_id)
    _price(env, 110_000, start=_day(-5))
    made = env.client.post(
        "/api/v1/sales/operational-orders",
        headers=_hdr(env.admin_user),
        json={"location_id": env.loc_b_pub, "sale_date": _today().isoformat(), "lines": [{"product_id": env.prod_pub, "quantity_sold": 1}]},
    )
    assert made.status_code == 201, made.text
    url = f"/api/v1/sales/operational-orders/{made.json()['sale_id']}"
    sold = env.client.post(f"{url}/confirm", headers=_hdr(env.admin_user), json={})
    assert sold.status_code == 200, sold.text
    assert _change(env, _rows(env)[0], "replace", unit_price="115000", effective_from=_day(0)).status_code == 200
    after = env.client.get(url, headers=_hdr(env.admin_user)).json()
    assert (after["grand_total_amount"], after["lines"][0]["unit_price_snapshot"]) == ("110000", "110000")


def test_the_list_tells_the_first_day_that_may_change(commerce_env: CommerceTestEnv) -> None:  # noqa: F811
    assert _lists(commerce_env)["business_date"] == _today().isoformat()
