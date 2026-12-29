"""W1-03: every channel takes the same verified cost out of stock, and returns put back the cost that left."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import random
import re
import runpy
import secrets
from typing import Any

from alembic import command
import pytest
from sqlalchemy import select, text

from app.core.errors import AppServiceError
from app.db.session import session_scope
from app.modules.auth.models import AuthUser
from app.modules.auth.service import build_auth_user_public
from app.modules.commerce import fulfillment_service, reservation_service
from app.modules.commerce.fulfillment_service import process_commerce_outbox_batch, review_return_qc
from app.modules.commerce.schemas import AdminReturnQcRequest
from app.modules.inventory.models import StockBalance, StockCutoverRun
from app.modules.inventory.valuation import cumulative_share, value_receipt, value_sale
from app.modules.organization.models import UserLocationMembership
from tests.commerce.conftest import CommerceTestEnv, _make_alembic_config
from tests.commerce.test_order_money_stock_closure import (
    _cancel,
    _complete_pickup,
    _hdr,
    _pay,
    _qc,
    _return_request,
    _returns,
    _run_together,
    _staff_job,
    _webhook_job,
)
from tests.commerce.test_pack_pricing import CASE_PRICE, SHOP, _counter_payload, _put, _variant
from tests.commerce.test_pack_pricing import _place as _checkout

D = Decimal


# --- Helpers ---------------------------------------------------------------------------------


@pytest.fixture
def shop(commerce_env: CommerceTestEnv) -> CommerceTestEnv:
    """An open stock ledger where every unit still has to be received with a known cost."""
    env = commerce_env
    with session_scope(env.settings) as s:
        admin_id = s.execute(text("SELECT id FROM auth_users WHERE is_admin LIMIT 1")).scalar_one()
        s.add(
            StockCutoverRun(
                public_id=f"scut_{secrets.token_hex(8)}",
                source_namespace=env.source_namespace,
                cutover_code="CUT-W103",
                status="APPLIED",
                staged_by_user_id=admin_id,
                applied_by_user_id=admin_id,
            )
        )
        s.execute(text("UPDATE stock_balances SET opening_quantity = 0, on_hand_quantity = 0"))
        s.commit()
    return env


def _opening(env: CommerceTestEnv, qty: int, *, location_id: int | None = None) -> None:
    """Goods that were on the shelf before the ledger opened: nobody has proven what they cost."""
    with session_scope(env.settings) as s:
        bal = s.scalar(
            select(StockBalance).where(
                StockBalance.location_id == (location_id or env.loc_b_id), StockBalance.product_id == env.prod_id
            )
        )
        assert bal is not None
        bal.opening_quantity = int(bal.opening_quantity) + qty
        bal.on_hand_quantity = int(bal.on_hand_quantity) + qty
        s.commit()


def _receive(
    env: CommerceTestEnv, qty: int, unit_cost: int | str, *, product: str | None = None, location: str | None = None, extra: int | str = 0
) -> str:
    """Buy and receive goods through the real purchasing API; returns the receipt id."""
    h, api = _hdr(env.admin_user), "/api/v1/purchasing"
    product = product or env.prod_pub
    supplier = env.client.post(
        f"{api}/suppliers",
        headers=h,
        json={"supplier_code": f"NCC-{secrets.token_hex(3).upper()}", "supplier_name": "Nhà cung cấp cà phê"},
    )
    assert supplier.status_code == 201, supplier.text
    supplier_id = supplier.json()["supplier_id"]
    term = env.client.post(
        f"{api}/terms",
        headers=h,
        json={
            "supplier_id": supplier_id,
            "product_id": product,
            "purchase_unit": "Gói",
            "base_stock_unit": "Gói",
            "contract_unit_price": str(unit_cost),
        },
    )
    assert term.status_code == 201, term.text
    po = env.client.post(
        f"{api}/orders",
        headers=h,
        json={
            "supplier_id": supplier_id,
            "destination_location_id": location or env.loc_b_pub,
            "lines": [{"product_id": product, "ordered_purchase_qty": qty, "po_unit_price_purchase": str(unit_cost)}],
        },
    )
    assert po.status_code == 201, po.text
    po_id = po.json()["purchase_order_id"]
    for step in ("submit", "approve"):
        r = env.client.post(f"{api}/orders/{po_id}/{step}", headers=h, json={})
        assert r.status_code == 200, r.text
    receipt = env.client.post(
        f"{api}/orders/{po_id}/receipts",
        headers=h,
        json={"lines": [{"product_id": product, "accepted_base_qty": qty, "landed_extra_cost_amount": str(extra)}]},
    )
    assert receipt.status_code == 201, receipt.text
    return str(receipt.json()["receipt_id"])


def _return_to_supplier(env: CommerceTestEnv, receipt_id: str, qty: int, **extra: Any) -> Any:
    return env.client.post(
        f"/api/v1/purchasing/receipts/{receipt_id}/vendor-returns",
        headers=_hdr(extra.pop("user", env.admin_user)),
        json={"reason": "Hàng lỗi bao bì", "lines": [{"product_id": env.prod_pub, "return_base_qty": qty}], **extra},
    )


def _order_online(env: CommerceTestEnv, qty: int, *, variant: str | None = None) -> dict[str, Any]:
    r = _put(env, variant, qty)
    assert r.status_code == 200, r.text
    placed = _checkout(env)
    assert placed.status_code == 201, placed.text
    order = dict(placed.json())
    btr = env.client.post(f"{SHOP}/orders/{order['order_id']}/bank-transfer", headers=_hdr(env.customer_a))
    assert btr.status_code == 200, btr.text
    order["btr_id"] = btr.json()["request_id"]
    return order


def _sell_online(env: CommerceTestEnv, qty: int, *, variant: str | None = None) -> dict[str, Any]:
    order = _order_online(env, qty, variant=variant)
    _pay(env, order)
    return order


def _sell_at_counter(env: CommerceTestEnv, qty: int, *, variant: str | None = None) -> dict[str, Any]:
    h = _hdr(env.admin_user)
    draft = env.client.post("/api/v1/sales/operational-orders", headers=h, json=_counter_payload(env, variant, qty))
    assert draft.status_code == 201, draft.text
    sale_id = draft.json()["sale_id"]
    done = env.client.post(
        f"/api/v1/sales/operational-orders/{sale_id}/confirm",
        headers=h,
        json={"payment_method": "CASH_MANUAL", "payment_status": "PAID_MANUAL"},
    )
    assert done.status_code == 200, done.text
    return dict(done.json())


def _book(env: CommerceTestEnv, *, location_id: int | None = None) -> tuple[int, int, Decimal]:
    """(units on hand, units with a proven cost, money tied up in those units)."""
    with session_scope(env.settings) as s:
        b = s.scalar(
            select(StockBalance).where(
                StockBalance.location_id == (location_id or env.loc_b_id), StockBalance.product_id == env.prod_id
            )
        )
        assert b is not None
        return int(b.on_hand_quantity), int(b.verified_costed_quantity), D(b.verified_cost_pool_amount)


def _rows(env: CommerceTestEnv, sql: str, **params: Any) -> list[dict[str, Any]]:
    with session_scope(env.settings) as s:
        return [dict(r) for r in s.execute(text(sql), params).mappings()]


def _snapshot(env: CommerceTestEnv, order: dict[str, Any]) -> dict[str, Any]:
    rows = _rows(
        env,
        """
        SELECT c.* FROM sale_line_cost_snapshots c
        JOIN commerce_orders o ON o.id = c.commerce_order_id WHERE o.public_id = :id
        """,
        id=order["order_id"],
    )
    assert len(rows) == 1, rows
    return rows[0]


def _moves(env: CommerceTestEnv, movement: str) -> list[dict[str, Any]]:
    return _rows(env, "SELECT * FROM stock_ledger_entries WHERE movement_type = :m ORDER BY id", m=movement)


def _counter_cost(sale: dict[str, Any]) -> tuple[str, str | None]:
    line = sale["lines"][0]
    return line["cost_basis_status_at_issue"], line["verified_unit_cost_at_issue"]


def _take_back(env: CommerceTestEnv, order: dict[str, Any], qty: int, disposition: str = "RESTOCK_SELLABLE") -> dict[str, Any]:
    """The customer returns some units and the store inspects them."""
    item_id = env.client.get(f"{SHOP}/orders/{order['order_id']}", headers=_hdr(env.customer_a)).json()["items"][0]["order_item_id"]
    asked = _return_request(env, order, {item_id: qty})
    assert asked.status_code == 201, asked.text
    ret = next(r for r in _returns(env, order) if r["status"] == "REQUESTED")
    done = _qc(env, ret, disposition)
    assert done.status_code == 200, done.text
    return ret


def _finish(env: CommerceTestEnv, order: dict[str, Any]) -> None:
    _complete_pickup(env, order)
    with session_scope(env.settings) as s:
        process_commerce_outbox_batch(s, limit=25)


# --- 1-3. DATA-01: online sales empty the cost pool like counter sales --------------------------


def test_selling_out_online_empties_quantity_and_value(shop: CommerceTestEnv) -> None:
    _receive(shop, 5, 10_000)
    assert _book(shop) == (5, 5, D("50000.00"))
    _sell_online(shop, 5)
    assert _book(shop) == (0, 0, D("0.00"))


def test_next_counter_sale_uses_only_the_new_receipt(shop: CommerceTestEnv) -> None:
    """The audit case: 5 x 10,000 sold online, 5 x 20,000 received, so the counter must sell at 20,000 (it was 15,000)."""
    _receive(shop, 5, 10_000)
    _sell_online(shop, 5)
    _receive(shop, 5, 20_000)
    assert _counter_cost(_sell_at_counter(shop, 1)) == ("VERIFIED_WEIGHTED_AVG", "20000")
    assert _book(shop) == (4, 4, D("80000.00"))


@pytest.mark.parametrize("sell", [_sell_online, _sell_at_counter], ids=["online", "counter"])
def test_both_channels_leave_the_same_books(shop: CommerceTestEnv, sell: Callable[..., Any]) -> None:
    _receive(shop, 3, 10_000)
    _receive(shop, 4, "13333.33")
    sell(shop, 2)
    first = _book(shop)
    _receive(shop, 6, 21_000)
    sell(shop, 5)
    # 83,333.32 over 7 units -> 2 units cost 23,810; 185,523.32 over 11 units -> 5 units cost 84,329.
    assert first == (5, 5, D("59523.32"))
    assert _book(shop) == (6, 6, D("101194.32"))
    costs = _rows(shop, "SELECT cogs_amount_at_issue FROM sale_line_cost_snapshots ORDER BY id")
    assert [int(r["cogs_amount_at_issue"]) for r in costs] == [23_810, 84_329]


# --- 7, 9. INV-06: supplier returns leave no orphan money ---------------------------------------


def test_supplier_return_leaves_no_value_without_goods(shop: CommerceTestEnv) -> None:
    cheap = _receive(shop, 10, 10_000)
    _receive(shop, 10, 20_000)
    _sell_at_counter(shop, 10)
    assert _book(shop) == (10, 10, D("150000.00"))

    r = _return_to_supplier(shop, cheap, 10)
    assert r.status_code == 201, r.text
    assert _book(shop) == (0, 0, D("0.00"))
    # The document tells the three amounts apart and nothing is dropped silently.
    body = r.json()
    assert body["total_reversed_cost_amount"] == "100000"
    assert body["total_inventory_value_amount"] == "150000"
    assert body["total_cost_difference_amount"] == "50000"

    [move] = _moves(shop, "VENDOR_RETURN_OUT")
    assert (move["cost_value_before"], move["cost_value_delta"], move["cost_value_after"]) == (
        D("150000.00"), D("-150000.00"), D("0.00"),
    )
    assert move["cost_difference_amount"] == D("50000.00")
    assert move["reference_code"] == body["return_code"]
    assert move["created_by_user_id"] is not None and "Hàng lỗi bao bì" in move["reason"]

    _receive(shop, 10, 10_000)
    assert _book(shop) == (10, 10, D("100000.00"))
    assert _counter_cost(_sell_at_counter(shop, 1)) == ("VERIFIED_WEIGHTED_AVG", "10000")


def test_supplier_return_retry_and_excess_change_nothing(shop: CommerceTestEnv) -> None:
    receipt = _receive(shop, 4, 10_000)
    first = _return_to_supplier(shop, receipt, 1, idempotency_key="ret-once")
    again = _return_to_supplier(shop, receipt, 1, idempotency_key="ret-once")
    assert (first.status_code, again.json()["return_id"]) == (201, first.json()["return_id"])
    assert _book(shop) == (3, 3, D("30000.00"))
    assert _return_to_supplier(shop, receipt, 4).status_code == 409
    assert _book(shop) == (3, 3, D("30000.00"))


# --- 5. Packs: cost is per base unit, whatever is sold --------------------------------------------


@pytest.mark.parametrize("sell", [_sell_online, _sell_at_counter], ids=["online", "counter"])
def test_a_case_costs_24_base_units(shop: CommerceTestEnv, sell: Callable[..., Any]) -> None:
    case = _variant(shop, "Thùng 24 gói", unit="Thùng", factor=24, price=CASE_PRICE)
    _receive(shop, 50, 10_000)
    sell(shop, 2, variant=case)
    assert _book(shop) == (2, 2, D("20000.00"))
    [snap] = _rows(shop, "SELECT * FROM sale_line_cost_snapshots")
    assert (snap["quantity_sold_snapshot"], snap["issued_base_qty"]) == (2, 48)
    assert (snap["unit_cost_base_at_issue"], snap["cogs_amount_at_issue"]) == (D("10000.0000"), D("480000"))


def test_a_returned_case_uses_the_factor_it_was_sold_with(shop: CommerceTestEnv) -> None:
    case = _variant(shop, "Thùng 24 gói", unit="Thùng", factor=24, price=CASE_PRICE)
    _receive(shop, 50, 10_000)
    order = _sell_online(shop, 2, variant=case)
    _finish(shop, order)
    with session_scope(shop.settings) as s:
        s.execute(text("UPDATE product_variants SET unit_conversion_factor = 12 WHERE public_id = :v"), {"v": case})
        s.commit()
    _take_back(shop, order, 1)
    assert _book(shop) == (26, 26, D("260000.00"))
    snap = _snapshot(shop, order)
    assert (snap["returned_qty_sold"], snap["restocked_base_qty"]) == (1, 24)
    assert snap["restocked_cogs_reversed_amount"] == D("240000")


# --- 6. Missing cost is never shown as a known cost ------------------------------------------------


@pytest.mark.parametrize(
    ("received", "status", "book"),
    [
        pytest.param(0, "UNVERIFIED_OPENING_ONLY", (3, 0, D("0.00")), id="no-cost"),
        # Goods without a proven cost leave first, so the five received units and their money are still there.
        pytest.param(5, "PARTIAL_OPENING_UNVERIFIED", (8, 5, D("50000.00")), id="some-cost"),
    ],
)
def test_goods_without_a_proven_cost_stay_unknown(
    shop: CommerceTestEnv, received: int, status: str, book: tuple[int, int, Decimal]
) -> None:
    _opening(shop, 5)
    if received:
        _receive(shop, received, 10_000)
    order = _sell_online(shop, 2)
    assert _book(shop) == book
    snap = _snapshot(shop, order)
    assert (snap["cost_basis_status"], snap["cogs_amount_at_issue"], snap["unit_cost_base_at_issue"]) == (status, None, None)

    # The sales record says so as well: no cost of zero and no gross profit equal to the whole revenue.
    _finish(shop, order)
    [sold] = _rows(
        shop, "SELECT * FROM sales_order_items WHERE cost_basis_source IN ('VERIFIED_LEDGER_WAC', 'UNVERIFIED_MISSING_COST')"
    )
    assert sold["cost_basis_source"] == "UNVERIFIED_MISSING_COST"
    assert (sold["unit_cost_snapshot"], sold["line_cogs"], sold["line_gross_profit"]) == (None, None, None)

    # A return puts the goods back but does not invent a cost for them.
    _take_back(shop, order, 1)
    assert _book(shop) == (book[0] + 1, book[1], book[2])


def test_known_cost_reaches_the_sales_record(shop: CommerceTestEnv) -> None:
    _receive(shop, 3, 10_000)
    order = _sell_online(shop, 2)
    _finish(shop, order)
    [sold] = _rows(shop, "SELECT * FROM sales_order_items WHERE cost_basis_source = 'VERIFIED_LEDGER_WAC'")
    assert (sold["line_cogs"], sold["line_gross_profit"]) == (D("20000.00"), sold["line_revenue"] - D("20000.00"))


# --- 7, 8. Customer returns use the cost that left ---------------------------------------------------


def test_returns_in_parts_give_back_exactly_the_original_cost(shop: CommerceTestEnv) -> None:
    _receive(shop, 3, "3333.33", extra="0.01")
    order = _sell_online(shop, 3)
    assert _snapshot(shop, order)["cogs_amount_at_issue"] == D("10000")
    _finish(shop, order)
    _receive(shop, 3, 50_000)  # today's price must not matter

    books = []
    for _ in range(3):
        ret = _take_back(shop, order, 1)
        assert _qc(shop, ret).json()["idempotent_replay"] is True  # the same inspection sent twice
        books.append(_book(shop))
    assert books == [(4, 4, D("153333.00")), (5, 5, D("156667.00")), (6, 6, D("160000.00"))]
    snap = _snapshot(shop, order)
    assert (snap["returned_base_qty"], snap["restocked_cogs_reversed_amount"]) == (3, D("10000"))

    item_id = order["items"][0]["order_item_id"]
    assert _return_request(shop, order, {item_id: 1}).status_code in (409, 422)
    assert _book(shop) == books[-1]


def _sellable(env: CommerceTestEnv) -> int:
    with session_scope(env.settings) as s:
        return reservation_service.compute_online_sellable_qty(
            s, source_namespace=env.source_namespace, location_id=env.loc_b_id, product_id=env.prod_id
        )


def test_damaged_goods_stay_out_of_sellable_stock(shop: CommerceTestEnv) -> None:
    _receive(shop, 6, 10_000)
    order = _sell_online(shop, 4)
    _finish(shop, order)
    _take_back(shop, order, 1, "QUARANTINE_DAMAGED")
    # Since W1-05 the broken unit is counted where it really is: on hand, in quarantine, never for sale.
    assert (_book(shop), _sellable(shop)) == ((3, 3, D("30000.00")), 2)
    assert _moves(shop, "CUSTOMER_RETURN_RESTOCK") == []
    _take_back(shop, order, 2)
    assert (_book(shop), _sellable(shop)) == ((5, 5, D("50000.00")), 4)
    snap = _snapshot(shop, order)
    assert (snap["damaged_base_qty"], snap["damaged_return_cost_amount"]) == (1, D("10000"))
    assert (snap["restocked_base_qty"], snap["restocked_cogs_reversed_amount"]) == (2, D("20000"))


def test_cancelling_before_dispatch_puts_the_cost_back(shop: CommerceTestEnv) -> None:
    _receive(shop, 5, 10_000)
    order = _sell_online(shop, 2)
    _receive(shop, 5, 40_000)
    assert _book(shop) == (8, 8, D("230000.00"))
    assert _cancel(shop, order).status_code == 200
    assert _book(shop) == (8, 8, D("230000.00"))  # nothing moves before the store has checked the goods
    assert _qc(shop, _returns(shop, order)[0]).status_code == 200
    assert _book(shop) == (10, 10, D("250000.00"))


# --- 10. Rounding ------------------------------------------------------------------------------------


def test_no_money_is_lost_in_rounding() -> None:
    """300 random histories: money in = cost of goods sold + recorded differences + money still in stock."""
    rng = random.Random(20261222)
    for _ in range(300):
        bal = StockBalance(
            opening_quantity=0, on_hand_quantity=0, verified_costed_quantity=0, verified_cost_pool_amount=D("0")
        )
        money_in = money_out = D("0")
        for step in range(12):
            if step == 0 or rng.random() < 0.4:
                qty = rng.randint(1, 60)
                bought = value_receipt(qty, D("1"), value=D(rng.randint(1, 90_000_000)) / 100)
                bal.on_hand_quantity += qty
                bal.verified_costed_quantity += qty
                bal.verified_cost_pool_amount += bought.value
                money_in += bought.value
            elif bal.on_hand_quantity:
                qty = bal.on_hand_quantity if rng.random() < 0.3 else rng.randint(1, bal.on_hand_quantity)
                sold = value_sale(bal, qty)
                assert sold.cost_of_goods is not None and sold.stock.value == sold.cost_of_goods + sold.stock.difference
                assert abs(sold.stock.difference) < 1
                bal.on_hand_quantity -= qty
                bal.verified_costed_quantity -= qty
                bal.verified_cost_pool_amount -= sold.stock.value
                money_out += sold.cost_of_goods + sold.stock.difference
            assert bal.verified_cost_pool_amount >= 0
            assert bal.verified_costed_quantity > 0 or bal.verified_cost_pool_amount == 0
            assert money_in == money_out + bal.verified_cost_pool_amount


def test_parts_of_an_amount_always_add_up() -> None:
    rng = random.Random(7)
    for _ in range(300):
        total, whole = D(rng.randint(0, 9_999_999)), rng.randint(1, 400)
        done, parts = 0, D("0")
        while done < whole:
            qty = rng.randint(1, whole - done)
            parts += cumulative_share(total, whole, done, qty)
            done += qty
        assert parts == total


def test_transfer_in_parts_keeps_every_cent(shop: CommerceTestEnv) -> None:
    _receive(shop, 7, "14285.71", extra="0.03")
    h, api = _hdr(shop.admin_user), "/api/v1/inventory/transfers"
    made = shop.client.post(
        api,
        headers=h,
        json={
            "source_location_id": shop.loc_b_pub,
            "destination_location_id": shop.loc_a_pub,
            "lines": [{"product_id": shop.prod_pub, "requested_qty": 7}],
        },
    )
    assert made.status_code == 201, made.text
    transfer = f"{api}/{made.json()['transfer_id']}"
    assert shop.client.post(f"{transfer}/dispatch", headers=h, json={}).status_code == 200
    assert _book(shop) == (0, 0, D("0.00"))
    for line in (
        {"received_qty": 3},
        {
            "received_qty": 3,
            "discrepancy_qty": 1,
            "discrepancy_resolution": "WRITE_OFF_TRANSIT_LOSS",
            "discrepancy_reason": "Rơi vỡ trên đường",
        },
    ):
        got = shop.client.post(f"{transfer}/receive", headers=h, json={"lines": [{"product_id": shop.prod_pub, **line}]})
        assert got.status_code == 200, got.text
    units, costed, value = _book(shop, location_id=shop.loc_a_id)
    [lost] = _moves(shop, "DAMAGE_LOSS")
    assert (units, costed) == (6, 6)
    assert value - lost["cost_value_delta"] == D("100000.00")
    assert abs(value - D("85714.29")) <= D("0.01")


# --- 11. Two sessions at once, and retries -------------------------------------------------------------


def test_webhook_and_staff_confirming_together_issue_once(shop: CommerceTestEnv) -> None:
    _receive(shop, 5, 10_000)
    order = _order_online(shop, 2)
    ref, amount = f"FT{secrets.token_hex(6)}", order["total_payable_vnd"]
    _run_together(_staff_job(shop, order, ref, amount), _webhook_job(shop, order, ref, amount))
    _webhook_job(shop, order, ref, amount)()  # the bank sends it once more
    assert _book(shop) == (3, 3, D("30000.00"))
    assert len(_moves(shop, "SALE_ISSUE")) == 1
    assert _snapshot(shop, order)["cogs_amount_at_issue"] == D("20000")


def test_two_orders_paid_together_share_the_pool_exactly(shop: CommerceTestEnv) -> None:
    _receive(shop, 3, 10_000)
    _receive(shop, 2, 35_000)
    orders = [_order_online(shop, 2), _order_online(shop, 3)]
    done = _run_together(*(_staff_job(shop, o, f"FT{secrets.token_hex(6)}", o["total_payable_vnd"]) for o in orders))
    assert not [r for r in done if isinstance(r, AppServiceError)]
    assert _book(shop) == (0, 0, D("0.00"))
    assert [_snapshot(shop, o)["cogs_amount_at_issue"] for o in orders] == [D("40000"), D("60000")]


def test_two_staff_inspecting_the_same_return_restock_once(shop: CommerceTestEnv) -> None:
    _receive(shop, 5, 10_000)
    order = _sell_online(shop, 2)
    _finish(shop, order)
    line_item = order["items"][0]["order_item_id"]
    assert _return_request(shop, order, {line_item: 1}).status_code == 201
    ret = _returns(shop, order)[0]

    def _inspect() -> Any:
        with session_scope(shop.settings) as s:
            admin = s.scalar(select(AuthUser).where(AuthUser.username == "owner_com"))
            assert admin is not None
            return review_return_qc(
                s,
                settings=shop.settings,
                current_user=build_auth_user_public(s, admin),
                return_public_id=ret["return_request_id"],
                payload=AdminReturnQcRequest(
                    approve=True, line_dispositions=[{"order_item_id": line_item, "qc_disposition": "RESTOCK_SELLABLE"}]
                ),
            )

    assert sorted(r["idempotent_replay"] for r in _run_together(_inspect, _inspect)) == [False, True]
    assert _book(shop) == (4, 4, D("40000.00"))
    assert _snapshot(shop, order)["returned_base_qty"] == 1


# --- 12. A failure half-way leaves nothing behind --------------------------------------------------------


def test_failure_while_recording_cost_undoes_the_whole_sale(shop: CommerceTestEnv, monkeypatch: pytest.MonkeyPatch) -> None:
    _receive(shop, 5, 10_000)
    order = _order_online(shop, 2)
    pay = _staff_job(shop, order, f"FT{secrets.token_hex(6)}", order["total_payable_vnd"])
    state = "SELECT payment_status, order_status, paid_amount_vnd, stock_deducted FROM commerce_orders"
    before = _rows(shop, state)

    def _broken(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("disk full")

    with monkeypatch.context() as m:
        m.setattr(reservation_service, "add_sale_line_cost_snapshot_in_tx", _broken)
        with pytest.raises(RuntimeError, match="disk full"):
            pay()
    assert _book(shop) == (5, 5, D("50000.00"))
    assert _moves(shop, "SALE_ISSUE") == []
    assert _rows(shop, state) == before
    assert before[0]["payment_status"] != "PAID"

    pay()  # the same confirmation works once the fault is gone
    assert _book(shop) == (3, 3, D("30000.00"))


def test_failure_while_restocking_undoes_the_return(shop: CommerceTestEnv, monkeypatch: pytest.MonkeyPatch) -> None:
    _receive(shop, 5, 10_000)
    order = _sell_online(shop, 2)
    _finish(shop, order)
    before = _snapshot(shop, order)

    def _broken(*_args: Any, **_kwargs: Any) -> None:
        raise AppServiceError(503, "DATABASE_BUSY", "Hệ thống đang bận.")

    item_id = order["items"][0]["order_item_id"]
    assert _return_request(shop, order, {item_id: 1}).status_code == 201
    ret = _returns(shop, order)[0]
    with monkeypatch.context() as m:
        m.setattr(fulfillment_service, "_append_ledger_and_apply_balance", _broken)
        assert _qc(shop, ret).status_code == 503
    assert _snapshot(shop, order) == before
    assert _book(shop) == (3, 3, D("30000.00"))
    assert _returns(shop, order)[0]["status"] == "REQUESTED"


# --- 13. Who may see cost ----------------------------------------------------------------------------------


def _online_order(env: CommerceTestEnv, order: dict[str, Any], user: dict[str, str]) -> Any:
    return env.client.get(f"/api/v1/commerce/admin/orders/{order['order_id']}", headers=_hdr(user))


def _join_store(env: CommerceTestEnv, username: str, location_id: int) -> None:
    now = datetime.now(timezone.utc)
    with session_scope(env.settings) as s:
        user_id = s.scalar(select(AuthUser.id).where(AuthUser.username == username))
        s.add(
            UserLocationMembership(
                user_id=user_id, location_id=location_id, source_namespace=env.source_namespace,
                is_active=True, created_at=now, updated_at=now,
            )
        )  # fmt: skip
        s.commit()


def test_online_cost_is_sent_only_to_people_who_may_see_it(shop: CommerceTestEnv) -> None:
    env = shop
    _receive(env, 5, 10_000)
    waiting = _order_online(env, 1)
    order = _sell_online(env, 2)

    for user in (env.admin_user, env.bm_b_user):
        body = _online_order(env, order, user).json()
        assert body["items"][0]["recorded_cost"] == {
            "status": "RECORDED",
            "cost_of_goods_vnd": 20_000,
            "base_unit_cost_vnd": "10000",
            "base_unit": "Gói",
            "returned_to_stock_cost_vnd": 0,
            "damaged_cost_vnd": 0,
        }
        assert _online_order(env, waiting, user).json()["items"][0]["recorded_cost"] is None  # goods have not left yet

    assert _online_order(env, order, env.staff_a_user).status_code == 403  # another branch
    _join_store(env, "staff_store_a", env.loc_b_id)
    seen = _online_order(env, order, env.staff_a_user)
    assert seen.status_code == 200 and "cost" not in seen.text
    listed = env.client.get("/api/v1/commerce/admin/orders", headers=_hdr(env.staff_a_user))
    assert listed.json()["total"] == 2 and "cost" not in listed.text
    mine = env.client.get(f"{SHOP}/orders/{order['order_id']}", headers=_hdr(env.customer_a))
    assert mine.status_code == 200 and "cost" not in mine.text
    # Another branch manager gets neither the order nor its cost.
    assert _online_order(env, order, env.bm_a_user).status_code == 403


def test_other_tenant_cannot_reach_the_order_or_its_cost(shop: CommerceTestEnv) -> None:
    _receive(shop, 5, 10_000)
    order = _sell_online(shop, 2)
    with session_scope(shop.settings) as s:
        s.execute(text("UPDATE commerce_orders SET source_namespace = 'another-company'"))
        s.commit()
    assert _online_order(shop, order, shop.admin_user).status_code == 404
    listed = shop.client.get("/api/v1/commerce/admin/orders", headers=_hdr(shop.admin_user)).json()
    assert listed["total"] == 0


def test_store_staff_cannot_read_purchase_or_counter_cost(shop: CommerceTestEnv) -> None:
    env, staff = shop, _hdr(shop.staff_a_user)
    _join_store(env, "staff_store_a", env.loc_b_id)
    receipt = _receive(env, 5, 10_000)
    sale = _sell_at_counter(env, 1)
    assert _return_to_supplier(env, receipt, 1).status_code == 201

    detail = env.client.get(f"/api/v1/sales/operational-orders/{sale['sale_id']}", headers=staff).json()
    assert detail["lines"][0]["cost_basis_status_at_issue"] == "VERIFIED_WEIGHTED_AVG"
    assert detail["lines"][0]["verified_unit_cost_at_issue"] is None

    for path in ("receipts", "vendor-returns", "orders", "terms", "cost-snapshots"):
        manager = env.client.get(f"/api/v1/purchasing/{path}", headers=_hdr(env.bm_b_user))
        hidden = env.client.get(f"/api/v1/purchasing/{path}", headers=staff)
        assert (manager.status_code, hidden.status_code) == (200, 200), hidden.text
        # Random ids may hold the same digits as the cost
        shown_to_manager, shown_to_staff = (re.sub(r"[a-z]+_[0-9a-f]{16,}", "", r.text) for r in (manager, hidden))
        assert "10000" in shown_to_manager, path
        assert "10000" not in shown_to_staff, path


# --- Old data: migration and the read-only reconciliation list ---------------------------------------------


def _reconciliation(env: CommerceTestEnv) -> dict[str, list[dict[str, Any]]]:
    script = Path(__file__).resolve().parents[4] / "scripts" / "list_stock_cost_reconciliation.py"
    collect = runpy.run_path(str(script))["collect"]
    with session_scope(env.settings) as s:
        s.execute(text("SET TRANSACTION READ ONLY"))
        return collect(s, source_namespace=env.source_namespace)


def test_reconciliation_is_empty_after_normal_work_and_finds_old_gaps(shop: CommerceTestEnv) -> None:
    receipt = _receive(shop, 9, 10_000)
    order = _sell_online(shop, 3)
    _finish(shop, order)
    _take_back(shop, order, 1)
    _sell_at_counter(shop, 1)
    assert _return_to_supplier(shop, receipt, 2).status_code == 201
    assert {name: rows for name, rows in _reconciliation(shop).items() if rows} == {}

    # An order issued before W1-03 has no cost record. Its return comes back with an unknown cost.
    with session_scope(shop.settings) as s:
        s.execute(text("DELETE FROM sale_line_cost_snapshots WHERE commerce_order_id IS NOT NULL"))
        s.execute(text("UPDATE purchase_vendor_return_lines SET inventory_value_amount = NULL"))
        s.commit()
    units, costed, value = _book(shop)
    _take_back(shop, order, 1)
    assert _book(shop) == (units + 1, costed, value)
    found = {name: rows for name, rows in _reconciliation(shop).items() if rows}
    assert {name: len(rows) for name, rows in found.items()} == {
        "online_goods_issued_without_cost_record": 1,
        "online_goods_returned_without_original_cost": 1,
        "supplier_returns_without_recorded_difference": 1,
    }
    assert found["online_goods_issued_without_cost_record"][0]["order_code"] == order["order_code"]
    assert found["online_goods_issued_without_cost_record"][0]["location_code"] == "CH-B"


def test_migration_stops_on_orphan_value_and_keeps_recorded_costs(shop: CommerceTestEnv) -> None:
    env = shop
    _receive(env, 5, 10_000)
    order = _sell_online(env, 2)
    kept = _snapshot(env, order)
    where = f"location_id = {env.loc_b_id} AND product_id = {env.prod_id}"
    dsn = env.engine.url.render_as_string(hide_password=False)
    with env.engine.connect() as conn:
        def _use_schema() -> None:
            conn.execute(text(f'SET search_path TO "{env.schema_name}"'))

        cfg = _make_alembic_config(conn, env.schema_name, dsn)
        _use_schema()
        command.downgrade(cfg, "20261230_0063")  # what a rollback to the previous release runs
        conn.commit()
        assert _snapshot(env, order) == kept
        _use_schema()
        conn.execute(text(f"UPDATE stock_balances SET verified_costed_quantity = 0 WHERE {where}"))
        conn.commit()
        with pytest.raises(RuntimeError, match=env.prod_sku):
            command.upgrade(cfg, "head")
        conn.rollback()
        listed = _reconciliation(env)["value_left_without_goods"]
        assert [(r["location_code"], r["sku"], r["stock_value_vnd"]) for r in listed] == [("CH-B", env.prod_sku, "30000.00")]

        _use_schema()
        conn.execute(text(f"UPDATE stock_balances SET verified_costed_quantity = 3 WHERE {where}"))
        conn.commit()
        command.upgrade(cfg, "head")
        conn.commit()
    assert _snapshot(env, order) == kept
    assert _book(env) == (3, 3, D("30000.00"))
