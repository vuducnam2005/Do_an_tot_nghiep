"""W1-05 (INV-01): a lot keeps its code, dates and quarantine wherever the goods go."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import runpy
import secrets
from typing import Any

from alembic import command
from sqlalchemy import select, text

from app.core.errors import AppServiceError
from app.db.session import session_scope
from app.modules.auth.models import AuthUser
from app.modules.auth.service import build_auth_user_public
from app.modules.commerce.reservation_service import compute_online_sellable_qty
from app.modules.inventory import service as inventory_service
from app.modules.inventory.lot_flow import lot_stock_map, sellable_units
from app.modules.inventory.lot_service import business_today_vn
from app.modules.inventory.models import StockBalance
from app.modules.inventory.schemas import ReceiveTransferRequest
from tests.commerce.conftest import CommerceTestEnv, _make_alembic_config
from tests.commerce.test_issue_costing import (  # noqa: F401  (shop is a fixture)
    _book,
    _finish,
    _receive,
    _return_to_supplier,
    _rows,
    _sell_at_counter,
    _sell_online,
    _take_back,
    shop,
)
from tests.commerce.test_order_money_stock_closure import _hdr, _run_together

D = Decimal
INV = "/api/v1/inventory"
BUY = "/api/v1/purchasing"
TODAY = business_today_vn()
SOON = TODAY + timedelta(days=2)
LATER = TODAY + timedelta(days=60)
MADE = TODAY - timedelta(days=30)


# --- Helpers ---------------------------------------------------------------------------------


def _lot(code: str, qty: int, expiry: date | None = SOON, made: date | None = None, **extra: Any) -> dict[str, Any]:
    out: dict[str, Any] = {"lot_code": code, "quantity": qty, **extra}
    if expiry is not None:
        out["expiry_date"] = expiry.isoformat()
    if made is not None:
        out["manufactured_date"] = made.isoformat()
    return out


def _order_goods(env: CommerceTestEnv, qty: int, unit_cost: int = 10_000, *, location: str | None = None) -> str:
    h = _hdr(env.admin_user)
    supplier = env.client.post(
        f"{BUY}/suppliers",
        headers=h,
        json={"supplier_code": f"NCC-{secrets.token_hex(3).upper()}", "supplier_name": "Nhà cung cấp cà phê"},
    ).json()["supplier_id"]
    term = {
        "supplier_id": supplier, "product_id": env.prod_pub, "purchase_unit": "Gói", "base_stock_unit": "Gói",
        "contract_unit_price": str(unit_cost),
    }
    assert env.client.post(f"{BUY}/terms", headers=h, json=term).status_code == 201
    po = env.client.post(
        f"{BUY}/orders",
        headers=h,
        json={
            "supplier_id": supplier,
            "destination_location_id": location or env.loc_b_pub,
            "lines": [{"product_id": env.prod_pub, "ordered_purchase_qty": qty, "po_unit_price_purchase": str(unit_cost)}],
        },
    )
    assert po.status_code == 201, po.text
    for step in ("submit", "approve"):
        r = env.client.post(f"{BUY}/orders/{po.json()['purchase_order_id']}/{step}", headers=h, json={})
        assert r.status_code == 200, r.text
    return str(po.json()["purchase_order_id"])


def _accept(env: CommerceTestEnv, po_id: str, qty: int, lots: list[dict[str, Any]] | None = None, **extra: Any) -> Any:
    line: dict[str, Any] = {"product_id": env.prod_pub, "accepted_base_qty": qty}
    if lots is not None:
        line["lots"] = lots
    return env.client.post(f"{BUY}/orders/{po_id}/receipts", headers=_hdr(env.admin_user), json={"lines": [line], **extra})


def _buy(env: CommerceTestEnv, qty: int, lots: list[dict[str, Any]] | None = None, unit_cost: int = 10_000) -> dict[str, Any]:
    r = _accept(env, _order_goods(env, qty, unit_cost), qty, lots)
    assert r.status_code == 201, r.text
    return dict(r.json())


def _lots(env: CommerceTestEnv, location_id: int) -> dict[str, tuple[int, int, date | None, str]]:
    """{lot code: (remaining, quarantined, expiry, status)}"""
    rows = _rows(env, "SELECT * FROM inventory_lots WHERE location_id = :l AND product_id = :p", l=location_id, p=env.prod_id)
    return {
        r["lot_code"]: (r["remaining_quantity"], r["quarantined_quantity"], r["expiry_date"], r["status"]) for r in rows
    }


def _draft(env: CommerceTestEnv, qty: int) -> str:
    r = env.client.post(
        f"{INV}/transfers",
        headers=_hdr(env.admin_user),
        json={
            "source_location_id": env.loc_b_pub,
            "destination_location_id": env.loc_a_pub,
            "lines": [{"product_id": env.prod_pub, "requested_qty": qty}],
        },
    )
    assert r.status_code == 201, r.text
    return str(r.json()["transfer_id"])


def _dispatch(env: CommerceTestEnv, trf: str, **body: Any) -> Any:
    return env.client.post(f"{INV}/transfers/{trf}/dispatch", headers=_hdr(body.pop("user", env.admin_user)), json=body)


def _send(env: CommerceTestEnv, qty: int, **body: Any) -> str:
    trf = _draft(env, qty)
    r = _dispatch(env, trf, **body)
    assert r.status_code == 200, r.text
    return trf


def _arrive(env: CommerceTestEnv, trf: str, qty: int, *, key: str | None = None, user: Any = None, **line: Any) -> Any:
    body: dict[str, Any] = {"lines": [{"product_id": env.prod_pub, "received_qty": qty, **line}]}
    if key:
        body["idempotency_key"] = key
    return env.client.post(f"{INV}/transfers/{trf}/receive", headers=_hdr(user or env.admin_user), json=body)


def _cancel(env: CommerceTestEnv, trf: str, user: Any = None) -> Any:
    return env.client.post(
        f"{INV}/transfers/{trf}/cancel", headers=_hdr(user or env.admin_user), json={"reason": "Xe hỏng, quay về kho"}
    )


def _sellable(env: CommerceTestEnv, location_id: int) -> int:
    with session_scope(env.settings) as s:
        return compute_online_sellable_qty(
            s, source_namespace=env.source_namespace, location_id=location_id, product_id=env.prod_id
        )


def _screen(env: CommerceTestEnv, location: str) -> dict[str, Any]:
    r = env.client.get(f"{INV}/balances", headers=_hdr(env.admin_user), params={"location_id": location})
    assert r.status_code == 200, r.text
    [row] = [x for x in r.json()["items"] if x["product_id"] == env.prod_pub]
    return dict(row)


def _age(env: CommerceTestEnv, code: str, expiry: date) -> None:
    """Time passes: the same lot is now this old in every branch."""
    with session_scope(env.settings) as s:
        s.execute(
            text("UPDATE inventory_lots SET expiry_date = :e, manufactured_date = NULL WHERE lot_code = :c"),
            {"e": expiry, "c": code},
        )
        s.commit()


def _never_more_lots_than_stock(env: CommerceTestEnv) -> None:
    assert not _rows(
        env,
        """
        SELECT b.location_id FROM stock_balances b
        JOIN inventory_lots l ON l.location_id = b.location_id AND l.product_id = b.product_id
        GROUP BY b.id HAVING SUM(l.remaining_quantity) > MAX(b.on_hand_quantity)
        """,
    )


# --- 1-7, 11-12. Transfers -------------------------------------------------------------------


def test_the_audit_case_lot_arrives_with_its_expiry(shop: CommerceTestEnv) -> None:
    """INV-01: LO-CANDATE, 5 units, B to A. A used to receive five units without any lot."""
    _buy(shop, 5, [_lot("LO-CANDATE", 5, SOON, MADE)])
    trf = _send(shop, 5)
    on_the_way = shop.client.get(f"{INV}/transfers/{trf}", headers=_hdr(shop.admin_user)).json()["lines"][0]
    [part] = on_the_way["lots"]
    assert (part["lot_code"], part["expiry_date"], part["remaining_in_transit_qty"]) == ("LO-CANDATE", SOON.isoformat(), 5)
    assert _lots(shop, shop.loc_a_id) == {}

    done = _arrive(shop, trf, 5)
    assert (done.status_code, done.json()["status"]) == (200, "RECEIVED"), done.text
    assert _lots(shop, shop.loc_b_id) == {"LO-CANDATE": (0, 0, SOON, "DEPLETED")}
    assert _lots(shop, shop.loc_a_id) == {"LO-CANDATE": (5, 0, SOON, "ACTIVE")}
    [lot] = _rows(shop, "SELECT * FROM inventory_lots WHERE location_id = :l", l=shop.loc_a_id)
    assert (lot["manufactured_date"], lot["expiry_date_type"], lot["source_type"]) == (MADE, "EXPIRY", "TRANSFER_RECEIPT")
    [move] = _rows(
        shop,
        "SELECT m.*, e.movement_type AS ledger_type FROM inventory_lot_movements m "
        "JOIN stock_ledger_entries e ON e.id = m.stock_ledger_entry_id WHERE m.lot_id = :l",
        l=lot["id"],
    )
    assert (move["movement_type"], move["ledger_type"], move["quantity_delta"]) == ("LOT_TRANSFER_IN", "TRANSFER_IN", 5)
    assert move["actor_user_id"] is not None


def test_partial_receipt_keeps_the_rest_on_the_way(shop: CommerceTestEnv) -> None:
    _buy(shop, 5, [_lot("LO-1", 5)])
    trf = _send(shop, 5)
    r = _arrive(shop, trf, 2)
    line = r.json()["lines"][0]
    [part] = line["lots"]
    assert r.json()["status"] == "PARTIALLY_RECEIVED"
    assert (part["dispatched_qty"], part["received_qty"], part["remaining_in_transit_qty"]) == (5, 2, 3)
    assert _lots(shop, shop.loc_a_id)["LO-1"][0] == 2
    assert _screen(shop, shop.loc_a_pub)["inbound_in_transit_quantity"] == 3
    assert _arrive(shop, trf, 4).status_code == 409
    assert _arrive(shop, trf, 3).json()["status"] == "RECEIVED"
    assert _lots(shop, shop.loc_a_id) == {"LO-1": (5, 0, SOON, "ACTIVE")}
    assert _screen(shop, shop.loc_a_pub)["inbound_in_transit_quantity"] == 0
    _never_more_lots_than_stock(shop)


def test_receiving_twice_with_one_key_adds_once(shop: CommerceTestEnv) -> None:
    _buy(shop, 5, [_lot("LO-1", 5)])
    trf = _send(shop, 5, idempotency_key="send-once")
    assert _dispatch(shop, trf, idempotency_key="send-once").json()["idempotent_replay"] is True
    for _ in range(2):
        assert _arrive(shop, trf, 2, key="arrive-once").status_code == 200
    assert _lots(shop, shop.loc_a_id)["LO-1"][0] == 2
    moves = _rows(shop, "SELECT movement_type, quantity_delta FROM inventory_lot_movements WHERE movement_type LIKE 'LOT_TRANSFER%'")
    assert sorted((m["movement_type"], m["quantity_delta"]) for m in moves) == [("LOT_TRANSFER_IN", 2), ("LOT_TRANSFER_OUT", -5)]


def test_two_people_receiving_at_once_never_double_the_lot(shop: CommerceTestEnv) -> None:
    _buy(shop, 5, [_lot("LO-1", 5)])
    trf = _send(shop, 5)

    def _job() -> Any:
        with session_scope(shop.settings) as s:
            admin = s.scalar(select(AuthUser).where(AuthUser.username == "owner_com"))
            assert admin is not None
            return inventory_service.receive_transfer(
                s,
                settings=shop.settings,
                current_user=build_auth_user_public(s, admin),
                transfer_id=trf,
                payload=ReceiveTransferRequest.model_validate(
                    {"lines": [{"product_id": shop.prod_pub, "received_qty": 4}]}
                ),
            )

    results = _run_together(_job, _job)
    assert sorted(isinstance(r, AppServiceError) for r in results) == [False, True]
    assert _lots(shop, shop.loc_a_id)["LO-1"][0] == 4
    assert _book(shop, location_id=shop.loc_a_id)[0] == 4


def test_cancelling_on_the_way_brings_the_same_lots_back(shop: CommerceTestEnv) -> None:
    _buy(shop, 6, [_lot("LO-1", 2, SOON), _lot("LO-2", 4, LATER, MADE)])
    before, cost = _lots(shop, shop.loc_b_id), _book(shop)
    trf = _send(shop, 5)
    assert _lots(shop, shop.loc_b_id)["LO-2"][0] == 1
    assert _cancel(shop, trf, shop.bm_a_user).status_code == 403  # only the sending branch calls goods back
    r = _cancel(shop, trf)
    assert (r.status_code, r.json()["status"]) == (200, "CANCELLED"), r.text
    assert (_lots(shop, shop.loc_b_id), _book(shop)) == (before, cost)
    assert _lots(shop, shop.loc_a_id) == {}
    assert _cancel(shop, trf).json()["idempotent_replay"] is True
    assert _arrive(shop, trf, 1).status_code == 409
    assert (_lots(shop, shop.loc_b_id), _book(shop)) == (before, cost)
    kinds = [r["movement_type"] for r in _rows(shop, "SELECT movement_type FROM stock_ledger_entries ORDER BY id")]
    assert kinds[-2:] == ["TRANSFER_OUT", "TRANSFER_RETURN_IN"]  # history is added to, never edited


def test_cancelling_a_draft_moves_nothing(shop: CommerceTestEnv) -> None:
    _buy(shop, 3, [_lot("LO-1", 3)])
    trf = _draft(shop, 2)
    ledger = _rows(shop, "SELECT count(*) AS n FROM stock_ledger_entries")
    assert _cancel(shop, trf).json()["status"] == "CANCELLED"
    assert _dispatch(shop, trf).status_code == 409
    assert _rows(shop, "SELECT count(*) AS n FROM stock_ledger_entries") == ledger


def test_calling_back_the_rest_after_a_partial_receipt(shop: CommerceTestEnv) -> None:
    _buy(shop, 5, [_lot("LO-1", 5)])
    trf = _send(shop, 5)
    _arrive(shop, trf, 2)
    line = _cancel(shop, trf).json()["lines"][0]
    assert (line["received_qty"], line["returned_to_source_qty"], line["remaining_in_transit_qty"]) == (2, 3, 0)
    assert (_lots(shop, shop.loc_b_id)["LO-1"][0], _lots(shop, shop.loc_a_id)["LO-1"][0]) == (3, 2)


def test_goods_that_expire_after_arriving_cannot_be_sold(shop: CommerceTestEnv) -> None:
    _buy(shop, 5, [_lot("LO-1", 5)])
    _arrive(shop, _send(shop, 5), 5)
    assert (_sellable(shop, shop.loc_a_id), _screen(shop, shop.loc_a_pub)["sellable_quantity"]) == (5, 5)
    _age(shop, "LO-1", TODAY - timedelta(days=1))
    row = _screen(shop, shop.loc_a_pub)
    assert _sellable(shop, shop.loc_a_id) == 0
    assert (row["on_hand_quantity"], row["expired_quantity"], row["quarantined_quantity"], row["sellable_quantity"]) == (5, 5, 0, 0)


def test_expired_and_quarantined_lots_stay_behind(shop: CommerceTestEnv) -> None:
    _buy(shop, 9, [_lot("OLD", 3, SOON), _lot("HELD", 3, SOON), _lot("GOOD", 3, LATER)])
    _age(shop, "OLD", TODAY - timedelta(days=1))
    [held] = [x for x in _rows(shop, "SELECT * FROM inventory_lots") if x["lot_code"] == "HELD"]
    r = shop.client.post(
        f"{INV}/lots/{held['public_id']}/status",
        headers=_hdr(shop.admin_user),
        json={"action": "QUARANTINE", "quarantined_quantity": 3, "note": "Bao bì bị phồng"},
    )
    assert r.status_code == 200, r.text
    row = _screen(shop, shop.loc_b_pub)
    assert (row["expired_quantity"], row["quarantined_quantity"], row["sellable_quantity"]) == (3, 3, 3)
    assert _dispatch(shop, _draft(shop, 4)).status_code == 409
    refused = _dispatch(
        shop, _draft(shop, 1), lot_allocations=[{"product_id": shop.prod_pub, "lot_id": held["public_id"], "quantity": 1}]
    )
    assert refused.status_code == 409, refused.text
    _arrive(shop, _send(shop, 3), 3)
    assert list(_lots(shop, shop.loc_a_id)) == ["GOOD"]
    assert _lots(shop, shop.loc_b_id)["HELD"][:2] == (3, 3)


def test_staff_can_pick_the_lot_that_really_leaves(shop: CommerceTestEnv) -> None:
    _receive(shop, 2, 10_000)  # two units nobody recorded a lot for
    _buy(shop, 6, [_lot("LO-1", 3, SOON), _lot("LO-2", 3, LATER)])
    trf = _draft(shop, 4)
    options = shop.client.get(f"{INV}/transfers/{trf}/lot-options", headers=_hdr(shop.admin_user))
    assert options.status_code == 200, options.text
    line = options.json()["lines"][0]
    assert [(x["lot_code"], x["available_qty"], x["suggested_qty"]) for x in line["lots"]] == [("LO-1", 3, 3), ("LO-2", 3, 1)]
    assert (line["unlotted_available_qty"], line["unlotted_suggested_qty"]) == (2, 0)
    second = line["lots"][1]["lot_id"]

    def pick(*parts: tuple[str | None, int]) -> list[dict[str, Any]]:
        return [{"product_id": shop.prod_pub, "lot_id": lot, "quantity": qty} for lot, qty in parts]

    wrong_total = _dispatch(shop, trf, lot_allocations=pick((second, 3)))
    assert (wrong_total.status_code, wrong_total.json()["error_code"]) == (422, "LOT_ALLOCATION_TOTAL_MISMATCH")
    assert _dispatch(shop, trf, lot_allocations=pick((second, 4))).status_code == 409
    assert _dispatch(shop, trf, lot_allocations=pick((second, 1), (None, 3))).status_code == 409
    sent = _dispatch(shop, trf, lot_allocations=pick((second, 2), (None, 2)))
    assert sent.status_code == 200, sent.text
    assert sent.json()["lines"][0]["unlotted_dispatched_qty"] == 2

    # Two kinds of goods are on the way: the person receiving has to say which of them arrived.
    unclear = _arrive(shop, trf, 3)
    assert (unclear.status_code, unclear.json()["error_code"]) == (422, "TRANSFER_LOT_SPLIT_REQUIRED")
    split = [{"lot_id": second, "received_qty": 1}, {"lot_id": None, "received_qty": 2}]
    assert _arrive(shop, trf, 3, lots=split).status_code == 200
    assert _lots(shop, shop.loc_a_id) == {"LO-2": (1, 0, LATER, "ACTIVE")}
    assert _arrive(shop, trf, 1).json()["status"] == "RECEIVED"  # one kind left: nothing to ask
    assert _lots(shop, shop.loc_a_id)["LO-2"][0] == 2
    assert _screen(shop, shop.loc_a_pub)["unlotted_quantity"] == 2


def test_a_code_with_another_expiry_is_never_merged(shop: CommerceTestEnv) -> None:
    _buy(shop, 3, [_lot("LO-1", 3, SOON)])
    here = _accept(shop, _order_goods(shop, 2, location=shop.loc_a_pub), 2, [_lot("LO-1", 2, LATER)])
    assert here.status_code == 201, here.text
    trf = _draft(shop, 2)
    r = _dispatch(shop, trf)
    assert (r.status_code, r.json()["error_code"]) == (409, "LOT_DATES_CONFLICT")
    assert _lots(shop, shop.loc_b_id)["LO-1"][0] == 3
    again = _accept(shop, _order_goods(shop, 2), 2, [_lot("LO-1", 2, LATER)])
    assert (again.status_code, again.json()["error_code"]) == (409, "LOT_DATES_CONFLICT")
    assert _accept(shop, _order_goods(shop, 2), 2, [_lot("LO-1", 2, SOON)]).status_code == 201
    assert _lots(shop, shop.loc_b_id)["LO-1"][0] == 5


def test_goods_lost_on_the_way_leave_other_lots_alone(shop: CommerceTestEnv) -> None:
    _accept(shop, _order_goods(shop, 4, location=shop.loc_a_pub), 4, [_lot("AT-A", 4, SOON)])
    _buy(shop, 5, [_lot("LO-1", 5, LATER)])
    trf = _send(shop, 5)
    r = _arrive(
        shop, trf, 3, discrepancy_qty=2, discrepancy_resolution="WRITE_OFF_TRANSIT_LOSS", discrepancy_reason="Vỡ trên đường"
    )
    assert r.status_code == 200, r.text
    assert r.json()["lines"][0]["lots"][0]["transit_loss_qty"] == 2
    lots = _lots(shop, shop.loc_a_id)
    assert (lots["AT-A"][0], lots["LO-1"][0], _book(shop, location_id=shop.loc_a_id)[0]) == (4, 3, 7)


# --- 8-10. Receiving from a supplier -----------------------------------------------------------


def test_receipt_creates_the_lots_of_its_own_line(shop: CommerceTestEnv) -> None:
    receipt = _buy(shop, 6, [_lot("LO-1", 2, SOON, MADE), _lot("LO-2", 3, LATER, expiry_date_type="BEST_BEFORE")], 12_000)
    [line] = receipt["lines"]
    assert [(x["lot_code"], x["quantity"]) for x in line["lots"]] == [("LO-1", 2), ("LO-2", 3)]
    rows = {r["lot_code"]: r for r in _rows(shop, "SELECT * FROM inventory_lots")}
    assert {(r["source_type"], r["source_ref_id"]) for r in rows.values()} == {("PURCHASE_RECEIPT", receipt["receipt_id"])}
    assert (rows["LO-1"]["manufactured_date"], rows["LO-2"]["expiry_date_type"]) == (MADE, "BEST_BEFORE")
    assert _screen(shop, shop.loc_b_pub)["unlotted_quantity"] == 1  # the sixth unit has no lot and says so
    assert _book(shop) == (6, 6, D("72000.00"))
    linked = _rows(
        shop,
        "SELECT DISTINCT e.public_id FROM inventory_lot_movements m JOIN stock_ledger_entries e ON e.id = m.stock_ledger_entry_id",
    )
    assert [r["public_id"] for r in linked] == [line["ledger_entry_public_id"]]


def test_receipt_retry_creates_nothing_new(shop: CommerceTestEnv) -> None:
    po = _order_goods(shop, 4)
    first = _accept(shop, po, 2, [_lot("LO-1", 2)], idempotency_key="grn-once")
    again = _accept(shop, po, 2, [_lot("LO-1", 2)], idempotency_key="grn-once")
    assert again.json()["receipt_id"] == first.json()["receipt_id"]
    other = _accept(shop, po, 2, [_lot("LO-9", 2)], idempotency_key="grn-once")
    assert (other.status_code, other.json()["error_code"]) == (409, "IDEMPOTENCY_KEY_CONFLICT")
    assert _lots(shop, shop.loc_b_id) == {"LO-1": (2, 0, SOON, "ACTIVE")}
    assert _book(shop)[0] == 2


def test_product_that_needs_an_expiry_is_refused_whole(shop: CommerceTestEnv) -> None:
    po = _order_goods(shop, 5)
    r = shop.client.patch(
        f"/api/v1/products/{shop.prod_pub}", headers=_hdr(shop.admin_user), json={"expiry_required": True}
    )
    assert (r.status_code, r.json().get("expiry_required")) == (200, True), r.text
    ledger = _rows(shop, "SELECT count(*) AS n FROM stock_ledger_entries")
    for lots in (None, [], [_lot("LO-1", 5, None)], [_lot("LO-1", 4)]):
        bad = _accept(shop, po, 5, lots)
        assert (bad.status_code, bad.json()["error_code"]) == (422, "LOT_EXPIRY_REQUIRED"), bad.text
        assert "Cà phê rang xay 500g" in bad.json()["message"]
    assert _rows(shop, "SELECT count(*) AS n FROM stock_ledger_entries") == ledger
    assert _rows(shop, "SELECT count(*) AS n FROM goods_receipts") == [{"n": 0}]
    assert (_lots(shop, shop.loc_b_id), _book(shop)[0]) == ({}, 0)
    assert _accept(shop, po, 5, [_lot("LO-1", 5)]).status_code == 201


def test_lots_never_bypass_the_ordered_quantity(shop: CommerceTestEnv) -> None:
    po = _order_goods(shop, 5)
    over = _accept(shop, po, 6, [_lot("LO-1", 6)])
    assert (over.status_code, over.json()["error_code"]) == (409, "PO_OVER_RECEIPT_BLOCKED")
    too_many = _accept(shop, po, 5, [_lot("LO-1", 3), _lot("LO-2", 3)])
    assert too_many.status_code == 422
    assert _accept(shop, po, 5, [_lot("LO-1", 2), _lot("lo-1", 3)]).status_code == 422
    assert _accept(shop, po, 5, [_lot("LO-1", 5, SOON, LATER)]).status_code == 422  # made after it expires
    assert (_lots(shop, shop.loc_b_id), _book(shop)[0]) == ({}, 0)


def test_supplier_return_takes_the_lot_of_that_receipt(shop: CommerceTestEnv) -> None:
    _buy(shop, 3, [_lot("OTHER", 3, SOON)])
    receipt = _buy(shop, 4, [_lot("BAD", 4, LATER)])
    r = _return_to_supplier(shop, receipt["receipt_id"], 3)
    assert r.status_code == 201, r.text
    assert [(x["lot_code"], x["expiry_date"], x["quantity"]) for x in r.json()["lines"][0]["lots"]] == [("BAD", LATER.isoformat(), 3)]
    lots = _lots(shop, shop.loc_b_id)
    assert (lots["OTHER"][0], lots["BAD"][0]) == (3, 1)


def test_supplier_return_never_takes_goods_of_another_receipt(shop: CommerceTestEnv) -> None:
    receipt = _buy(shop, 4, [_lot("LO-1", 2, SOON), _lot("LO-2", 2, LATER)])
    _buy(shop, 5, [_lot("OTHER", 5, LATER)])
    ask = _return_to_supplier(shop, receipt["receipt_id"], 1)
    assert (ask.status_code, ask.json()["error_code"]) == (422, "LOT_SELECTION_REQUIRED")
    lot_2 = next(x["lot_id"] for x in receipt["lines"][0]["lots"] if x["lot_code"] == "LO-2")
    picked = shop.client.post(
        f"{BUY}/receipts/{receipt['receipt_id']}/vendor-returns",
        headers=_hdr(shop.admin_user),
        json={
            "reason": "Hàng lỗi bao bì",
            "lines": [{"product_id": shop.prod_pub, "return_base_qty": 1, "lots": [{"lot_id": lot_2, "quantity": 1}]}],
        },
    )
    assert picked.status_code == 201, picked.text
    _sell_at_counter(shop, 2)  # both units of LO-1 are sold
    gone = _return_to_supplier(shop, receipt["receipt_id"], 3)
    assert (gone.status_code, gone.json()["error_code"]) == (409, "LOT_NOT_AVAILABLE")
    lots = _lots(shop, shop.loc_b_id)
    assert (lots["LO-1"][0], lots["LO-2"][0], lots["OTHER"][0]) == (0, 1, 5)


# --- 13-14. Goods coming back from customers -----------------------------------------------------


def test_good_return_goes_back_to_the_lot_it_was_sold_from(shop: CommerceTestEnv) -> None:
    _buy(shop, 6, [_lot("LO-1", 3, SOON), _lot("LO-2", 3, LATER)])
    order = _sell_online(shop, 2)
    _finish(shop, order)
    assert _lots(shop, shop.loc_b_id)["LO-1"][0] == 1
    _take_back(shop, order, 1)
    assert (_lots(shop, shop.loc_b_id)["LO-1"][0], _book(shop)) == (2, (5, 5, D("50000.00")))
    assert _screen(shop, shop.loc_b_pub)["unlotted_quantity"] == 0


def test_return_from_two_lots_is_not_guessed(shop: CommerceTestEnv) -> None:
    _buy(shop, 6, [_lot("LO-1", 3, SOON), _lot("LO-2", 3, LATER)])
    order = _sell_online(shop, 4)
    _finish(shop, order)
    _take_back(shop, order, 1)
    lots = _lots(shop, shop.loc_b_id)
    assert (lots["LO-1"][0], lots["LO-2"][0]) == (0, 2)
    assert _screen(shop, shop.loc_b_pub)["unlotted_quantity"] == 1
    assert "chưa rõ lô" in _rows(shop, "SELECT reason FROM stock_ledger_entries ORDER BY id DESC LIMIT 1")[0]["reason"]


def test_damaged_return_waits_in_quarantine(shop: CommerceTestEnv) -> None:
    _buy(shop, 5, [_lot("LO-1", 5, SOON)])
    order = _sell_online(shop, 2)
    _finish(shop, order)
    before = _sellable(shop, shop.loc_b_id)
    _take_back(shop, order, 1, "QUARANTINE_DAMAGED")
    assert _lots(shop, shop.loc_b_id)["LO-1"] == (4, 1, SOON, "ACTIVE")
    row = _screen(shop, shop.loc_b_pub)
    assert (_sellable(shop, shop.loc_b_id), row["sellable_quantity"], row["quarantined_quantity"]) == (before, before, 1)
    assert _book(shop) == (4, 4, D("40000.00"))  # the average cost of the healthy goods did not move
    assert _dispatch(shop, _draft(shop, 4)).status_code == 409

    # Disposal needs its own document, and takes the quarantined unit rather than a healthy one.
    bin_it = shop.client.post(
        f"{INV}/documents",
        headers=_hdr(shop.admin_user),
        json={
            "location_id": shop.loc_b_pub, "doc_type": "DAMAGE_WRITE_OFF", "reason": "Tiêu hủy hàng khách trả",
            "lines": [{"product_id": shop.prod_pub, "quantity_delta": -1}],
        },
    )
    assert bin_it.status_code == 201, bin_it.text
    assert _lots(shop, shop.loc_b_id)["LO-1"] == (3, 0, SOON, "ACTIVE")
    undo = shop.client.post(
        f"{INV}/documents/{bin_it.json()['doc_id']}/reverse", headers=_hdr(shop.admin_user), json={"reason": "Lập nhầm phiếu"}
    )
    assert undo.status_code == 201, undo.text
    assert _lots(shop, shop.loc_b_id)["LO-1"] == (4, 1, SOON, "ACTIVE")


def test_damaged_return_without_a_known_lot_is_still_blocked(shop: CommerceTestEnv) -> None:
    _receive(shop, 3, 10_000)
    order = _sell_online(shop, 2)
    _finish(shop, order)
    _take_back(shop, order, 1, "QUARANTINE_DAMAGED")
    [(code, state)] = _lots(shop, shop.loc_b_id).items()
    assert code.startswith("TRA-") and state == (1, 1, None, "ACTIVE")
    assert (_sellable(shop, shop.loc_b_id), _book(shop)[0]) == (1, 2)


def test_counter_return_of_damaged_goods_leaves_lots_alone(shop: CommerceTestEnv) -> None:
    _buy(shop, 5, [_lot("LO-1", 5, SOON)])
    sale = _sell_at_counter(shop, 2)
    for condition, left in (("DAMAGED", 3), ("RESTOCKABLE", 4)):
        r = shop.client.post(
            "/api/v1/finance/returns",
            headers=_hdr(shop.admin_user),
            json={
                "sale_id": sale["sale_id"], "return_reason_category": "OTHER", "return_reason": "Khách đổi ý",
                "refund_method": "CASH_MANUAL", "refund_status": "PENDING_MANUAL",
                "lines": [{"sale_line_id": sale["lines"][0]["line_id"], "return_quantity_sold": 1, "item_condition": condition}],
            },
        )
        assert r.status_code == 201, r.text
        assert _lots(shop, shop.loc_b_id)["LO-1"][:2] == (left, 0)


# --- 15-17. Cost, permission, migration -----------------------------------------------------------


def test_cost_follows_the_goods_everywhere(shop: CommerceTestEnv) -> None:
    _buy(shop, 4, [_lot("LO-1", 4, SOON)], 10_000)
    receipt = _buy(shop, 4, [_lot("LO-2", 4, LATER)], 20_000)
    trf = _send(shop, 5)
    _arrive(shop, trf, 2, lots=[{"lot_id": _public(shop, "LO-1"), "received_qty": 2}])
    _cancel(shop, trf)
    a, b = _book(shop, location_id=shop.loc_a_id), _book(shop)
    assert (a, b) == ((2, 2, D("30000.00")), (6, 6, D("90000.00")))
    assert _return_to_supplier(shop, receipt["receipt_id"], 4).status_code == 201
    assert _book(shop) == (2, 2, D("30000.00"))
    _never_more_lots_than_stock(shop)


def _public(env: CommerceTestEnv, code: str) -> str:
    return str(_rows(env, "SELECT public_id FROM inventory_lots WHERE lot_code = :c ORDER BY id LIMIT 1", c=code)[0]["public_id"])


def test_branches_only_touch_their_own_side(shop: CommerceTestEnv) -> None:
    _buy(shop, 4, [_lot("LO-1", 4)])
    trf = _draft(shop, 2)
    assert _dispatch(shop, trf, user=shop.bm_a_user).status_code == 403
    assert shop.client.get(f"{INV}/transfers/{trf}/lot-options", headers=_hdr(shop.bm_a_user)).status_code == 403
    assert _dispatch(shop, trf, user=shop.bm_b_user).status_code == 200
    assert _arrive(shop, trf, 2, user=shop.bm_b_user).status_code == 403
    assert _arrive(shop, trf, 2, user=shop.bm_a_user).status_code == 200
    assert shop.client.post(f"{INV}/transfers/{trf}/cancel", json={"reason": "thử không đăng nhập"}).status_code == 401


def _down_and_up(env: CommerceTestEnv) -> None:
    with env.engine.connect() as conn:
        cfg = _make_alembic_config(conn, env.schema_name, env.engine.url.render_as_string(hide_password=False))
        for step, revision in ((command.downgrade, "20270101_0065"), (command.upgrade, "head")):
            conn.execute(text(f'SET search_path TO "{env.schema_name}"'))
            step(cfg, revision)
            conn.commit()


def test_migration_goes_down_and_up_with_its_data(shop: CommerceTestEnv) -> None:
    _buy(shop, 5, [_lot("LO-1", 5)])
    trf = _send(shop, 5)
    _arrive(shop, trf, 1)
    tables = ("inventory_lots", "inventory_lot_movements", "stock_transfer_line_lots", "products")
    before = {t: _rows(shop, f"SELECT * FROM {t} ORDER BY id") for t in tables}
    _down_and_up(shop)
    assert {t: _rows(shop, f"SELECT * FROM {t} ORDER BY id") for t in tables} == before
    assert _arrive(shop, trf, 4).status_code == 200
    assert _lots(shop, shop.loc_a_id)["LO-1"][0] == 5


def test_goods_already_on_the_way_at_upgrade_keep_their_lot(shop: CommerceTestEnv) -> None:
    """The previous release wrote down which lots left. The migration reads that proof and invents nothing."""
    _receive(shop, 1, 10_000)
    _buy(shop, 3, [_lot("LO-1", 3)])
    trf = _send(shop, 4)
    with session_scope(shop.settings) as s:
        s.execute(text("DELETE FROM stock_transfer_line_lots"))
        s.commit()
    _down_and_up(shop)
    line = shop.client.get(f"{INV}/transfers/{trf}", headers=_hdr(shop.admin_user)).json()["lines"][0]
    assert ([(x["lot_code"], x["dispatched_qty"]) for x in line["lots"]], line["unlotted_dispatched_qty"]) == ([("LO-1", 3)], 1)
    _arrive(shop, trf, 4)
    assert _lots(shop, shop.loc_a_id)["LO-1"][0] == 3


def _find_stock(node: Any) -> dict[str, Any]:
    """The first part of the advice that states both numbers, wherever the screen puts it."""
    if isinstance(node, dict):
        if {"on_hand_quantity", "sellable_quantity"} <= node.keys():
            return node
        node = list(node.values())
    for child in node if isinstance(node, list) else []:
        if found := _find_stock(child):
            return found
    return {}


def test_advice_and_ordering_ignore_blocked_goods(shop: CommerceTestEnv) -> None:
    """Expired units used to count as stock here, so the shop was told it needed nothing."""
    _buy(shop, 7, [_lot("OLD", 4, SOON), _lot("GOOD", 3, LATER)])
    _age(shop, "OLD", TODAY - timedelta(days=1))
    advice = shop.client.get("/api/v1/advisor/inventory-expiry", headers=_hdr(shop.admin_user))
    assert advice.status_code == 200, advice.text
    stock = _find_stock(advice.json())
    assert (stock["on_hand_quantity"], stock["sellable_quantity"]) == (7, 3)
    with session_scope(shop.settings) as s:
        balance = s.scalar(select(StockBalance).where(StockBalance.location_id == shop.loc_b_id))
        assert sellable_units(balance, lot_stock_map(s, source_namespace=shop.source_namespace)) == 3


def _mismatches(env: CommerceTestEnv) -> dict[str, int]:
    script = Path(__file__).resolve().parents[4] / "scripts" / "list_lot_reconciliation.py"
    collect = runpy.run_path(str(script))["collect"]
    with session_scope(env.settings) as s:
        s.execute(text("SET TRANSACTION READ ONLY"))
        found = collect(s, source_namespace=env.source_namespace)
    return {name: len(rows) for name, rows in found.items() if rows}


def test_mismatch_list_is_empty_after_normal_work_and_finds_old_gaps(shop: CommerceTestEnv) -> None:
    _buy(shop, 6, [_lot("LO-1", 6, SOON)])
    trf = _send(shop, 4)
    _arrive(shop, trf, 4)
    assert _mismatches(shop) == {}

    _receive(shop, 1, 10_000)
    _send(shop, 1, lot_allocations=[{"product_id": shop.prod_pub, "quantity": 1}])
    with session_scope(shop.settings) as s:  # what the previous release left behind
        s.execute(text("UPDATE products SET expiry_required = true WHERE id = :p"), {"p": shop.prod_id})
        s.execute(
            text("UPDATE inventory_lots SET remaining_quantity = 1, initial_quantity = 9 WHERE location_id = :l"),
            {"l": shop.loc_a_id},
        )
        s.execute(
            text("UPDATE inventory_lots SET remaining_quantity = 5, expiry_date = :d WHERE location_id = :l"),
            {"l": shop.loc_b_id, "d": TODAY - timedelta(days=1)},
        )
        s.commit()
    assert _mismatches(shop) == {
        "same_code_with_other_dates": 1,
        "lots_hold_more_than_stock": 1,
        "expired_goods_on_the_shelf": 1,
        "transfers_sent_without_lot": 1,
        "expiry_required_but_stock_has_no_lot": 1,
    }
