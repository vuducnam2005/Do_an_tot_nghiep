"""W3-03 (POS-03): what staff may take off a counter sale is 10% in total, not 10% per kind of discount."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import text

from app.db.session import session_scope
from tests.commerce.conftest import CommerceTestEnv, commerce_env  # noqa: F401
from tests.commerce.test_order_money_stock_closure import _hdr
from tests.commerce.test_pack_pricing import _today

QUOTE = "/api/v1/sales/operational-orders/quote"
PCT, VND = "PERCENT", "FIXED_AMOUNT"


@pytest.fixture
def store(commerce_env: CommerceTestEnv) -> CommerceTestEnv:  # noqa: F811
    with session_scope(commerce_env.settings) as s:
        s.execute(text("UPDATE products SET selling_price = 120000 WHERE id = :p"), {"p": commerce_env.prod_id})
        s.commit()
    return commerce_env


def _quote(env: CommerceTestEnv, line: tuple[str, str] | None, order: tuple[str, str] | None, *, qty: int = 1, user: Any = None) -> Any:
    body: dict[str, Any] = {
        "location_id": env.loc_a_pub,
        "sale_date": _today().isoformat(),
        "lines": [{"product_id": env.prod_pub, "quantity_sold": qty}],
    }
    if line:
        body["lines"][0].update(line_discount_type=line[0], line_discount_value=line[1])
    if order:
        body.update(order_discount_type=order[0], order_discount_value=order[1])
    return env.client.post(QUOTE, headers=_hdr(user or env.staff_a_user), json=body)


@pytest.mark.parametrize(
    ("line", "order", "total"),
    [
        ((PCT, "10"), None, "108000"),
        (None, (PCT, "10"), "108000"),
        ((PCT, "5"), (PCT, "5"), "108300"),
        ((VND, "6000"), (VND, "6000"), "108000"),
    ],
    ids=["line-only", "order-only", "five-and-five", "exactly-ten"],
)
def test_ten_percent_in_total_is_allowed(store: CommerceTestEnv, line: Any, order: Any, total: str) -> None:
    r = _quote(store, line, order)
    assert (r.status_code, r.json().get("grand_total_amount")) == (200, total), r.text


@pytest.mark.parametrize(
    ("line", "order"),
    [((PCT, "10"), (PCT, "10")), ((PCT, "6"), (PCT, "5")), ((VND, "6000"), (VND, "6001")), ((PCT, "10"), (VND, "1"))],
    ids=["audit-case-19-percent", "six-and-five", "one-dong-over", "ten-and-one-dong"],
)
def test_stacking_above_ten_percent_needs_a_manager(store: CommerceTestEnv, line: Any, order: Any) -> None:
    r = _quote(store, line, order)
    assert r.status_code == 403, r.text
    assert "vượt mức 10% giá trị hàng (12.000 ₫)" in r.json()["message"]
    assert _quote(store, line, order, user=store.bm_a_user).status_code == 200


def test_the_limit_holds_when_the_sale_is_saved(store: CommerceTestEnv) -> None:
    body = {
        "location_id": store.loc_a_pub,
        "sale_date": _today().isoformat(),
        "order_discount_type": PCT,
        "order_discount_value": "10",
        "lines": [
            {"product_id": store.prod_pub, "quantity_sold": 1, "line_discount_type": PCT, "line_discount_value": "10"}
        ],
    }
    url = "/api/v1/sales/operational-orders"
    assert store.client.post(url, headers=_hdr(store.staff_a_user), json=body).status_code == 403
    # A manager may; staff cannot then edit that draft and keep the discount.
    draft = store.client.post(url, headers=_hdr(store.bm_a_user), json=body)
    assert draft.status_code == 201, draft.text
    path = f"{url}/{draft.json()['sale_id']}"
    assert store.client.patch(path, headers=_hdr(store.staff_a_user), json=body).status_code == 403


def test_rounding_never_blocks_a_plain_ten_percent(store: CommerceTestEnv) -> None:
    with session_scope(store.settings) as s:
        s.execute(text("UPDATE products SET selling_price = 4505 WHERE id = :p"), {"p": store.prod_id})
        s.commit()
    assert _quote(store, (PCT, "10"), None).json()["total_discount_amount"] == "451"  # 450.5 rounds up
    assert _quote(store, None, (PCT, "10")).status_code == 200
