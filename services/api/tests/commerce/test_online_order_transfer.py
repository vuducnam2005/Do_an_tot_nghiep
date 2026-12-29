"""W1-11: an online order asks for stock through the same door as the stock room, with the same rights."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import secrets
from typing import Any

import pytest
from sqlalchemy import select

from app.db.session import session_scope
from app.modules.commerce import state_machine
from app.modules.commerce.models import CommerceOrder
from app.modules.inventory.models import StockBalance, StockTransfer
from tests.commerce.conftest import CommerceTestEnv
from tests.commerce.test_fulfillment_and_retail_sync import _pay_order_via_ipn
from tests.commerce.test_order_money_stock_closure import ALL_MODES, _hdr
from tests.commerce.test_pack_pricing import _put, _variant


def _paid_transfer_order(
    env: CommerceTestEnv, monkeypatch: pytest.MonkeyPatch, *, location: str, packs: dict[str | None, int] | None = None
) -> dict[str, Any]:
    """Every mode is open while this order is placed."""
    with monkeypatch.context() as m:
        m.setattr(state_machine, "OPEN_FULFILLMENT_MODES", ALL_MODES)
        for variant_id, qty in (packs or {None: 2}).items():
            assert _put(env, variant_id, qty).status_code == 200
        r = env.client.post(
            "/api/v1/storefront/checkout/orders",
            headers=_hdr(env.customer_a),
            json={"location_id": location, "fulfillment_mode": "TRANSFER_PICKUP", "idempotency_key": f"w111_{secrets.token_hex(8)}"},
        )
    assert r.status_code == 201, r.text
    order = r.json()
    ready = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    assert _ask(env, order, env.admin_user, "PROPOSE_SCHEDULE", proposed_ready_at=ready).status_code == 200
    url = f"/api/v1/storefront/orders/{order['order_id']}"
    schedule = env.client.get(url, headers=_hdr(env.customer_a)).json()["schedule_proposals"][0]["schedule_id"]
    r = env.client.post(f"{url}/schedule/{schedule}/decision", headers=_hdr(env.customer_a), json={"decision": "ACCEPTED"})
    assert r.status_code == 200, r.text
    _pay_order_via_ipn(env, order)
    return order


def _ask(env: CommerceTestEnv, order: dict[str, Any], user: dict[str, str], action: str = "INITIATE_TRANSFER", **extra: Any) -> Any:
    return env.client.post(
        f"/api/v1/commerce/admin/orders/{order['order_id']}/fulfillment",
        headers=_hdr(user),
        json={"action": action, **extra},
    )


def _ask_stock_room(env: CommerceTestEnv, user: dict[str, str], *, source: str, destination: str) -> Any:
    return env.client.post(
        "/api/v1/inventory/transfers",
        headers=_hdr(user),
        json={
            "source_location_id": source,
            "destination_location_id": destination,
            "lines": [{"product_id": env.prod_pub, "requested_qty": 1}],
        },
    )


def _saved(env: CommerceTestEnv, order: dict[str, Any]) -> dict[str, Any]:
    with session_scope(env.settings) as s:
        o = s.scalars(select(CommerceOrder).where(CommerceOrder.public_id == order["order_id"])).one()
        transfers = {
            t.id: (t.public_id, t.source_location_id, t.destination_location_id, t.status, [(l.product_id, l.requested_qty) for l in t.lines])
            for t in s.scalars(select(StockTransfer))
        }
        return {
            "source": o.source_location_id,
            "status": o.fulfillment_status,
            "linked": transfers.get(o.linked_transfer_id),
            "transfers": len(transfers),
        }


@pytest.mark.parametrize(
    ("who", "home", "other"),
    [("bm_a_user", "a", "b"), ("bm_b_user", "b", "a"), ("staff_a_user", "a", "b")],
    ids=["manager A takes from B", "manager B takes from A", "counter staff A takes from B"],
)
def test_nobody_helps_themselves_to_another_stores_stock(
    commerce_env: CommerceTestEnv, monkeypatch: pytest.MonkeyPatch, who: str, home: str, other: str
) -> None:
    env = commerce_env
    mine, theirs = getattr(env, f"loc_{home}_pub"), getattr(env, f"loc_{other}_pub")
    order = _paid_transfer_order(env, monkeypatch, location=mine)
    before = _saved(env, order)

    stock_room = _ask_stock_room(env, getattr(env, who), source=theirs, destination=mine)
    online = _ask(env, order, getattr(env, who), source_location_id=theirs)

    assert (stock_room.status_code, online.status_code) == (403, 403), online.text
    assert online.json()["error_code"] == stock_room.json()["error_code"]
    assert _saved(env, order) == before
    assert before["transfers"] == 0

    # The manager of the sending store cannot act on another store's order either.
    if who == "bm_a_user":
        assert _ask(env, order, env.bm_b_user, source_location_id=theirs).status_code == 403
        assert _saved(env, order) == before


def test_chain_manager_asks_and_both_stores_finish_in_the_stock_room(
    commerce_env: CommerceTestEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = commerce_env
    order = _paid_transfer_order(env, monkeypatch, location=env.loc_a_pub)
    r = _ask(env, order, env.admin_user, source_location_id=env.loc_b_pub)
    assert r.status_code == 200, r.text
    saved = _saved(env, order)
    trf = saved["linked"][0]
    assert saved["linked"][1:] == (env.loc_b_id, env.loc_a_id, "DRAFT", [(env.prod_id, 2)])
    assert (saved["source"], saved["status"], saved["transfers"]) == (env.loc_b_id, "WAITING_STOCK_TRANSFER", 1)

    # Asking is not taking: nothing moves until the sending store lets it go.
    base = f"/api/v1/inventory/transfers/{trf}"
    assert _on_hand(env) == (1, 5)
    assert env.client.post(f"{base}/dispatch", headers=_hdr(env.bm_a_user), json={}).status_code == 403
    sent = env.client.post(f"{base}/dispatch", headers=_hdr(env.bm_b_user), json={})
    assert sent.status_code == 200, sent.text
    assert _on_hand(env) == (1, 3)
    line = sent.json()["lines"][0]
    got = env.client.post(
        f"{base}/receive",
        headers=_hdr(env.bm_a_user),
        json={"lines": [{"product_id": line["product_id"], "received_qty": 2}]},
    )
    assert got.status_code in (200, 201), got.text
    assert _on_hand(env) == (3, 3)
    assert _ask(env, order, env.bm_a_user, "MARK_READY_FOR_PICKUP").status_code == 200


def test_an_order_keeps_one_live_transfer(commerce_env: CommerceTestEnv, monkeypatch: pytest.MonkeyPatch) -> None:
    env = commerce_env
    order = _paid_transfer_order(env, monkeypatch, location=env.loc_a_pub)
    assert _ask(env, order, env.admin_user, source_location_id=env.loc_b_pub).status_code == 200
    first = _saved(env, order)

    again = _ask(env, order, env.admin_user, source_location_id=env.loc_b_pub)
    assert (again.status_code, again.json()["error_code"]) == (409, "TRANSFER_ALREADY_CREATED")
    assert _saved(env, order) == first

    # A cancelled transfer brings nothing, so the order may ask again.
    cancel = env.client.post(f"/api/v1/inventory/transfers/{first['linked'][0]}/cancel", headers=_hdr(env.admin_user), json={"reason": "Đổi nơi xuất"})
    assert cancel.status_code == 200, cancel.text
    assert _ask(env, order, env.admin_user, source_location_id=env.loc_b_pub).status_code == 200
    second = _saved(env, order)
    assert second["linked"][0] != first["linked"][0]
    assert (second["linked"][3], second["transfers"]) == ("DRAFT", 2)


def test_two_packs_of_one_product_become_one_line(commerce_env: CommerceTestEnv, monkeypatch: pytest.MonkeyPatch) -> None:
    env = commerce_env
    single = _variant(env, "Gói lẻ", unit="Gói", price=120_000)
    pair = _variant(env, "Lốc 2 gói", unit="Lốc", factor=2, price=230_000)
    order = _paid_transfer_order(env, monkeypatch, location=env.loc_a_pub, packs={single: 1, pair: 1})
    r = _ask(env, order, env.admin_user, source_location_id=env.loc_b_pub)
    assert r.status_code == 200, r.text
    assert _saved(env, order)["linked"][4] == [(env.prod_id, 3)]


def _on_hand(env: CommerceTestEnv) -> tuple[int, int]:
    with session_scope(env.settings) as s:
        qty = {
            b.location_id: b.on_hand_quantity
            for b in s.scalars(select(StockBalance).where(StockBalance.product_id == env.prod_id))
        }
    return qty[env.loc_a_id], qty[env.loc_b_id]
