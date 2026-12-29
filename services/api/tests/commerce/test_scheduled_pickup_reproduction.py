"""W2-01: the three audit findings that kept transfer and preorder pickup closed (ON-03, ON-04, RISK-05)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import secrets
from typing import Any

from sqlalchemy import func, select

from app.db.session import session_scope
from app.modules.inventory.models import StockLedgerEntry
from tests.commerce.conftest import CommerceTestEnv
from tests.commerce.test_order_money_stock_closure import _hdr, _order, _pay, _place, _stock


def _staff(env: CommerceTestEnv, order: dict[str, Any], action: str, *, user: dict[str, str] | None = None, **extra: Any) -> Any:
    return env.client.post(
        f"/api/v1/commerce/admin/orders/{order['order_id']}/fulfillment",
        headers=_hdr(user or env.admin_user),
        json={"action": action, **extra},
    )


def _view(env: CommerceTestEnv, order: dict[str, Any], *, customer: dict[str, str] | None = None) -> dict[str, Any]:
    r = env.client.get(f"/api/v1/storefront/orders/{order['order_id']}", headers=_hdr(customer or env.customer_a))
    assert r.status_code == 200, r.text
    return r.json()


def _propose(env: CommerceTestEnv, order: dict[str, Any], *, days: float = 1, **extra: Any) -> str:
    before = {s["schedule_id"] for s in _view(env, order)["schedule_proposals"]}
    ready = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()
    r = _staff(env, order, "PROPOSE_SCHEDULE", proposed_ready_at=ready, **extra)
    assert r.status_code == 200, r.text
    (new,) = {s["schedule_id"] for s in _view(env, order)["schedule_proposals"]} - before
    return new


def _decide(env: CommerceTestEnv, order: dict[str, Any], schedule_id: str, decision: str, *, customer: dict[str, str] | None = None) -> Any:
    return env.client.post(
        f"/api/v1/storefront/orders/{order['order_id']}/schedule/{schedule_id}/decision",
        headers=_hdr(customer or env.customer_a),
        json={"decision": decision},
    )


def _bank_request(env: CommerceTestEnv, order: dict[str, Any], *, customer: dict[str, str] | None = None) -> Any:
    r = env.client.post(f"/api/v1/storefront/orders/{order['order_id']}/bank-transfer", headers=_hdr(customer or env.customer_a))
    if r.status_code == 200:
        order["btr_id"] = r.json()["request_id"]
    return r


def _accept_and_pay(env: CommerceTestEnv, order: dict[str, Any], *, customer: dict[str, str] | None = None, **proposal: Any) -> None:
    schedule = _propose(env, order, **proposal) if customer is None else _propose_as_seen(env, order, customer, **proposal)
    r = _decide(env, order, schedule, "ACCEPTED", customer=customer)
    assert r.status_code == 200, r.text
    assert _bank_request(env, order, customer=customer).status_code == 200
    _pay(env, order)


def _propose_as_seen(env: CommerceTestEnv, order: dict[str, Any], customer: dict[str, str], *, days: float = 1, **extra: Any) -> str:
    ready = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()
    assert _staff(env, order, "PROPOSE_SCHEDULE", proposed_ready_at=ready, **extra).status_code == 200
    return next(s["schedule_id"] for s in _view(env, order, customer=customer)["schedule_proposals"] if s["customer_decision"] == "PENDING")


def _transfer(env: CommerceTestEnv, order: dict[str, Any]) -> str:
    """The transfer the order asked for, as the stock room lists it."""
    r = env.client.get("/api/v1/inventory/transfers", headers=_hdr(env.admin_user))
    assert r.status_code == 200, r.text
    return next(t["transfer_id"] for t in r.json()["items"] if order["order_code"] in (t["note"] or "") and t["status"] != "CANCELLED")


def _dispatch(env: CommerceTestEnv, transfer_id: str, *, user: dict[str, str] | None = None) -> Any:
    return env.client.post(f"/api/v1/inventory/transfers/{transfer_id}/dispatch", headers=_hdr(user or env.bm_b_user), json={})


def _receive(env: CommerceTestEnv, transfer_id: str, qty: int, *, user: dict[str, str] | None = None, **line: Any) -> Any:
    return env.client.post(
        f"/api/v1/inventory/transfers/{transfer_id}/receive",
        headers=_hdr(user or env.bm_a_user),
        json={"lines": [{"product_id": env.prod_pub, "received_qty": qty, **line}]},
    )


def _hand_over(env: CommerceTestEnv, order: dict[str, Any], *, code: str | None = None, user: dict[str, str] | None = None) -> Any:
    return env.client.post(
        f"/api/v1/commerce/admin/orders/{order['order_id']}/verify-pickup",
        headers=_hdr(user or env.admin_user),
        json={"pickup_code": code or _view(env, order)["pickup_code"]},
    )


def _issues(env: CommerceTestEnv, order: dict[str, Any]) -> list[int]:
    with session_scope(env.settings) as s:
        return [
            int(q)
            for q in s.scalars(
                select(StockLedgerEntry.quantity_delta).where(
                    StockLedgerEntry.movement_type == "SALE_ISSUE", StockLedgerEntry.reference_doc_id == order["order_id"]
                )
            )
        ]


def _receive_goods(env: CommerceTestEnv, qty: int, *, location: str | None = None) -> None:
    """Goods arrive at a store with a posted stock document, without naming any order."""
    r = env.client.post(
        "/api/v1/inventory/documents",
        headers=_hdr(env.admin_user),
        json={
            "location_id": location or env.loc_a_pub,
            "doc_type": "DISCREPANCY_ADJUSTMENT",
            "reason": "Kiểm kê bổ sung hàng về",
            "idempotency_key": f"w201_{secrets.token_hex(8)}",
            "lines": [{"product_id": env.prod_pub, "quantity_delta": qty}],
        },
    )
    assert r.status_code in (200, 201), r.text


def test_on03_a_completed_transfer_order_takes_its_goods_out_of_stock(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env, qty=2, location=env.loc_a_pub, mode="TRANSFER_PICKUP")
    _accept_and_pay(env, order)
    assert _staff(env, order, "INITIATE_TRANSFER", source_location_id=env.loc_b_pub).status_code == 200
    trf = _transfer(env, order)
    assert _dispatch(env, trf).status_code == 200
    assert _receive(env, trf, 2).status_code in (200, 201)
    assert _staff(env, order, "MARK_READY_FOR_PICKUP").status_code == 200
    assert _hand_over(env, order).status_code == 200

    assert _order(env, order)["order_status"] == "COMPLETED"
    assert _issues(env, order) == [-2]
    assert (_stock(env, env.loc_a_id), _stock(env, env.loc_b_id)) == ((1, 0), (3, 0))


def test_on04_a_paid_preorder_can_be_finished_once_goods_arrive(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env, qty=8, location=env.loc_a_pub, mode="PREORDER_PICKUP")
    _accept_and_pay(env, order)
    assert _staff(env, order, "MARK_READY_FOR_PICKUP").status_code == 409  # nothing has arrived
    _receive_goods(env, 7)
    r = _staff(env, order, "MARK_READY_FOR_PICKUP")
    assert r.status_code == 200, r.text
    assert _hand_over(env, order).status_code == 200
    assert _issues(env, order) == [-8]
    assert _stock(env, env.loc_a_id) == (0, 0)


def test_risk05_a_replaced_schedule_cannot_be_accepted(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env, qty=2, location=env.loc_a_pub, mode="TRANSFER_PICKUP")
    first, second = _propose(env, order, days=1), _propose(env, order, days=3)
    late = _decide(env, order, first, "ACCEPTED")
    assert (late.status_code, _order(env, order)["order_status"]) == (409, "AWAITING_CUSTOMER_ACCEPT")
    assert _decide(env, order, second, "ACCEPTED").status_code == 200


def test_risk05_declining_a_schedule_leads_somewhere(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env, qty=2, location=env.loc_a_pub, mode="TRANSFER_PICKUP")
    r = _decide(env, order, _propose(env, order), "CANCEL_REQUESTED")
    assert r.status_code == 200, r.text
    assert _order(env, order)["order_status"] == "CANCELLED"


def test_nothing_is_issued_twice_when_the_counter_repeats_the_code(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env, qty=2, location=env.loc_a_pub, mode="TRANSFER_PICKUP")
    _accept_and_pay(env, order)
    assert _staff(env, order, "INITIATE_TRANSFER", source_location_id=env.loc_b_pub).status_code == 200
    trf = _transfer(env, order)
    assert _dispatch(env, trf).status_code == 200
    assert _receive(env, trf, 2).status_code in (200, 201)
    assert _staff(env, order, "MARK_READY_FOR_PICKUP").status_code == 200
    code = _view(env, order)["pickup_code"]
    assert [_hand_over(env, order, code=code).status_code for _ in range(2)] == [200, 409]
    with session_scope(env.settings) as s:
        assert s.scalar(select(func.count()).select_from(StockLedgerEntry).where(StockLedgerEntry.movement_type == "SALE_ISSUE")) == 1
