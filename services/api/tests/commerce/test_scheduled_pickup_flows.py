"""W2-01: transfer pickup and preorder pickup from request to handover, with what may go wrong on the way."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from alembic import command
import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import load_active_gold_snapshot
from app.db.session import session_scope
from app.modules.commerce.fulfillment_service import process_commerce_outbox_batch
from app.modules.commerce.models import (
    CommerceOrder,
    CommerceOrderScheduleHistory,
    CommerceProductProfile,
    CommerceStockReservation,
)
from app.modules.commerce.search_utils import invalidate_catalog_cache
from app.modules.inventory.models import StockBalance, StockCutoverRun
from app.modules.sales.worker import SalesImportWorker
from tests.commerce.conftest import CommerceTestEnv, _make_alembic_config
from tests.commerce.test_enterprise_concurrency_and_reconciliation import _seed_published_sku
from tests.commerce.test_issue_costing import _moves, _receive as _buy, _rows, _sell_at_counter, _snapshot, shop
from tests.commerce.test_lot_traceability import LATER, SOON, _accept as _accept_goods, _lot, _lots, _order_goods
from tests.commerce.test_order_money_stock_closure import (
    _cancel,
    _hdr,
    _order,
    _pay,
    _place,
    _qc,
    _reconciliation_report,
    _returns,
    _run_together,
    _stock,
    _verify,
)
from tests.commerce.test_pack_pricing import CASE_PRICE, SHOP, _counter_payload, _place as _checkout, _put, _variant
from tests.commerce.test_scheduled_pickup_reproduction import (
    _accept_and_pay,
    _bank_request,
    _decide,
    _dispatch,
    _hand_over,
    _issues,
    _propose,
    _propose_as_seen,
    _receive,
    _receive_goods,
    _staff,
    _transfer,
    _view,
)

__all__ = ["shop"]


# --- Helpers ---------------------------------------------------------------------------------


def _open_ledger(env: CommerceTestEnv) -> None:
    """Buying and selling at the counter need an opened stock ledger; the goods on the shelves stay as they are."""
    with session_scope(env.settings) as s:
        admin_id = s.execute(text("SELECT id FROM auth_users WHERE is_admin LIMIT 1")).scalar_one()
        s.add(
            StockCutoverRun(
                public_id="scut_w201", source_namespace=env.source_namespace, cutover_code="CUT-W201", status="APPLIED",
                staged_by_user_id=admin_id, applied_by_user_id=admin_id,
            )
        )
        s.commit()


def _ask_a_for(env: CommerceTestEnv, qty: int = 2, *, mode: str = "TRANSFER_PICKUP", **extra: Any) -> dict[str, Any]:
    """An order collected at store A, which has one unit; store B has five."""
    return _place(env, qty=qty, location=env.loc_a_pub, mode=mode, **extra)


def _send_from_b(env: CommerceTestEnv, order: dict[str, Any]) -> str:
    r = _staff(env, order, "INITIATE_TRANSFER", source_location_id=env.loc_b_pub)
    assert r.status_code == 200, r.text
    trf = _transfer(env, order)
    r = _dispatch(env, trf)
    assert r.status_code == 200, r.text
    return trf


def _ready(env: CommerceTestEnv, order: dict[str, Any]) -> None:
    r = _staff(env, order, "MARK_READY_FOR_PICKUP")
    assert r.status_code == 200, r.text


def _sweep(env: CommerceTestEnv) -> dict[str, int]:
    with session_scope(env.settings) as s:
        return process_commerce_outbox_batch(s, limit=50)


def _code(response: Any) -> tuple[int, str]:
    return response.status_code, response.json()["error_code"]


def _holds(env: CommerceTestEnv, order: dict[str, Any]) -> dict[int, int]:
    """{location: units held for this order}"""
    with session_scope(env.settings) as s:
        rows = s.execute(
            select(CommerceStockReservation.location_id, CommerceStockReservation.quantity)
            .join(CommerceOrder, CommerceOrder.id == CommerceStockReservation.order_id)
            .where(CommerceOrder.public_id == order["order_id"], CommerceStockReservation.status == "ACTIVE")
        ).all()
    out: dict[int, int] = {}
    for loc, qty in rows:
        out[int(loc)] = out.get(int(loc), 0) + int(qty)
    return out


def _supply(env: CommerceTestEnv, order: dict[str, Any], *, user: dict[str, str] | None = None) -> dict[str, Any]:
    r = env.client.get(f"/api/v1/commerce/admin/orders/{order['order_id']}", headers=_hdr(user or env.admin_user))
    assert r.status_code == 200, r.text
    return dict(r.json())


def _books_agree(env: CommerceTestEnv) -> None:
    """Every hold, every unit on the way and every movement still adds up."""
    wrong = _rows(
        env,
        """
        SELECT b.location_id, b.product_id, b.on_hand_quantity, b.reserved_quantity FROM stock_balances b
        WHERE b.reserved_quantity <> coalesce((SELECT sum(r.quantity) FROM commerce_stock_reservations r
                WHERE r.location_id = b.location_id AND r.product_id = b.product_id AND r.status = 'ACTIVE'), 0)
           OR b.on_hand_quantity <> b.opening_quantity + b.posted_movements_net
        """,
    )
    transit = _rows(
        env,
        """
        SELECT (SELECT coalesce(sum(outbound_in_transit_quantity), 0) FROM stock_balances)::int AS out_units,
               (SELECT coalesce(sum(inbound_in_transit_quantity), 0) FROM stock_balances)::int AS in_units,
               (SELECT coalesce(sum(dispatched_qty - received_qty - returned_to_source_qty - transit_loss_qty), 0)
                FROM stock_transfer_lines)::int AS documents
        """,
    )[0]
    assert wrong == []
    assert transit["out_units"] == transit["in_units"] == transit["documents"]


def _warehouse(env: CommerceTestEnv, product_id: int, qty: int) -> int:
    """A chain warehouse ("loc_w201warehouse") holding one product."""
    with session_scope(env.settings) as s:
        s.execute(
            text(
                "INSERT INTO org_locations (public_id, source_namespace, location_code, location_name, location_type, status, "
                "is_system_unknown, created_at, updated_at, geo_verification_status) "
                "SELECT 'loc_w201warehouse', source_namespace, 'KHO-W2', 'Kho tổng', 'WAREHOUSE', 'ACTIVE', false, now(), now(), "
                "geo_verification_status FROM org_locations WHERE id = :b"
            ),
            {"b": env.loc_b_id},
        )
        wid = int(s.execute(text("SELECT id FROM org_locations WHERE public_id = 'loc_w201warehouse'")).scalar_one())
        s.add(
            StockBalance(
                source_namespace=env.source_namespace, location_id=wid, product_id=product_id, opening_quantity=qty,
                posted_movements_net=0, on_hand_quantity=qty, reserved_quantity=0, updated_at=datetime.now(timezone.utc),
            )
        )
        s.commit()
    return wid


def _expire_lots(env: CommerceTestEnv, location_id: int, code: str) -> None:
    with session_scope(env.settings) as s:
        s.execute(
            text("UPDATE inventory_lots SET expiry_date = current_date - 3 WHERE location_id = :l AND lot_code = :c"),
            {"l": location_id, "c": code},
        )
        s.commit()


# --- 1-2. The two flows from end to end --------------------------------------------------------


def test_transfer_pickup_from_request_to_handover(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _ask_a_for(env)
    seen = _view(env, order)
    assert (seen["order_status"], seen["payment_status"], seen["lifecycle_label_vi"]) == (
        "DRAFT_PREORDER", "NOT_PAYABLE_YET", "Chờ cửa hàng báo lịch hẹn",
    )
    assert _bank_request(env, order).status_code == 409  # nothing to pay for yet
    assert _holds(env, order) == {}

    schedule = _propose(env, order)
    offer = _view(env, order)["schedule_proposals"][0]
    assert (offer["version_no"], offer["can_respond"], offer["customer_decision"]) == (1, True, "PENDING")
    assert _bank_request(env, order).status_code == 409
    assert _decide(env, order, schedule, "ACCEPTED").status_code == 200
    assert _holds(env, order) == {env.loc_b_id: 2}
    assert _stock(env, env.loc_b_id) == (5, 2)

    assert _bank_request(env, order).status_code == 200
    _pay(env, order)
    assert _order(env, order)["fulfillment_status"] == "WAITING_STOCK_TRANSFER"
    assert _view(env, order)["lifecycle_label_vi"] == "Đang chuyển hàng về cửa hàng"
    assert _issues(env, order) == []  # money received is not goods issued

    trf = _send_from_b(env, order)
    assert _holds(env, order) == {}
    assert _stock(env, env.loc_b_id) == (3, 0)
    assert _code(_staff(env, order, "MARK_READY_FOR_PICKUP")) == (409, "TRANSFER_NOT_RECEIVED")
    assert _receive(env, trf, 2).status_code == 200
    assert _holds(env, order) == {env.loc_a_id: 2}
    assert _stock(env, env.loc_a_id) == (3, 2)
    assert _order(env, order)["fulfillment_status"] == "PREPARING"
    assert _issues(env, order) == []  # neither is a transfer

    _ready(env, order)
    assert _hand_over(env, order).status_code == 200
    assert (_order(env, order)["order_status"], _issues(env, order)) == ("COMPLETED", [-2])
    assert _stock(env, env.loc_a_id) == (1, 0)
    _books_agree(env)
    report = _reconciliation_report(env)
    assert report["completed_order_issue_mismatch"] == [] and report["transfer_on_the_way_for_closed_order"] == []


def test_preorder_pickup_from_request_to_handover(shop: CommerceTestEnv) -> None:
    env = shop
    order = _ask_a_for(env, 3, mode="PREORDER_PICKUP")
    schedule = _propose(env, order, days=3)
    assert _decide(env, order, schedule, "ACCEPTED").status_code == 200
    assert _view(env, order)["lifecycle_label_vi"] == "Đã chốt lịch · Chờ thanh toán"
    assert _bank_request(env, order).status_code == 200
    _pay(env, order)
    # Only demand: nothing is held and nothing became sellable.
    assert (_order(env, order)["fulfillment_status"], _holds(env, order)) == ("WAITING_PREORDER_SUPPLY", {})
    assert _stock(env, env.loc_a_id) == (0, 0)
    line = _supply(env, order)["supply"]["lines"][0]
    assert (line["needed"], line["missing"], line["held_here"], line["on_the_way"]) == (3, 3, 0, 0)

    _buy(env, 2, 10_000, location=env.loc_a_pub)
    assert (_order(env, order)["fulfillment_status"], _holds(env, order)) == ("WAITING_PREORDER_SUPPLY", {env.loc_a_id: 2})
    assert _code(_staff(env, order, "MARK_READY_FOR_PICKUP")) == (409, "GOODS_NOT_HELD")
    _buy(env, 4, 10_000, location=env.loc_a_pub)
    assert (_order(env, order)["fulfillment_status"], _holds(env, order)) == ("PREPARING", {env.loc_a_id: 3})
    assert _supply(env, order)["supply"]["lines"][0]["goods_receipts"]

    _ready(env, order)
    assert _hand_over(env, order).status_code == 200
    assert (_issues(env, order), _stock(env, env.loc_a_id)) == ([-3], (3, 0))
    _books_agree(env)


# --- 3. Doing something twice changes nothing twice ----------------------------------------------


def test_repeated_and_parallel_requests_count_once(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _ask_a_for(env)
    schedule = _propose(env, order)
    answers = _run_together(*[lambda: _decide(env, order, schedule, "ACCEPTED").status_code] * 3)
    assert answers == [200, 200, 200]
    assert _holds(env, order) == {env.loc_b_id: 2}
    assert _bank_request(env, order).status_code == 200
    _pay(env, order)

    asked = _run_together(*[lambda: _staff(env, order, "INITIATE_TRANSFER").status_code] * 3)
    assert sorted(asked) == [200, 409, 409]
    trf = _transfer(env, order)
    sent = _run_together(*[lambda: _dispatch(env, trf).status_code] * 2)
    assert sorted(sent) == [200, 409]
    came = _run_together(*[lambda: _receive(env, trf, 2).status_code] * 2)
    assert sorted(came) == [200, 409]
    assert _holds(env, order) == {env.loc_a_id: 2}

    _ready(env, order)
    code = _view(env, order)["pickup_code"]
    handed = _run_together(*[lambda: _hand_over(env, order, code=code).status_code] * 3)
    assert sorted(handed) == [200, 409, 409]
    assert _issues(env, order) == [-2]
    assert len(_rows(env, "SELECT id FROM sale_line_cost_snapshots")) == 1
    _sweep(env), _sweep(env)
    assert len(_rows(env, "SELECT id FROM sales_orders WHERE external_order_id = :c", c=order["order_code"])) == 1
    _books_agree(env)


# --- 4-5. Which pickup date counts ---------------------------------------------------------------


def test_only_the_open_offer_can_be_answered(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _ask_a_for(env)
    first = _propose(env, order, days=1)
    second = _propose(env, order, days=2)
    for answer in ("ACCEPTED", "DECLINED", "CANCEL_REQUESTED"):
        assert _code(_decide(env, order, first, answer)) == (409, "SCHEDULE_CLOSED")
    assert _order(env, order)["order_status"] == "AWAITING_CUSTOMER_ACCEPT"
    assert _decide(env, order, second, "ACCEPTED", customer=env.customer_b).status_code == 404

    with session_scope(env.settings) as s:
        s.execute(
            update(CommerceOrderScheduleHistory)
            .where(CommerceOrderScheduleHistory.public_id == second)
            .values(respond_by=datetime.now(timezone.utc) - timedelta(minutes=1))
        )
        s.commit()
    assert _view(env, order)["schedule_proposals"][0]["can_respond"] is False
    assert _code(_decide(env, order, second, "ACCEPTED")) == (409, "SCHEDULE_EXPIRED")
    seen = _view(env, order)
    assert (seen["order_status"], seen["schedule_proposals"][0]["customer_decision"]) == ("DRAFT_PREORDER", "EXPIRED")
    third = _propose(env, order)
    assert _view(env, order)["schedule_proposals"][0]["version_no"] == 3
    assert _decide(env, order, third, "ACCEPTED").status_code == 200
    assert _decide(env, order, third, "ACCEPTED").status_code == 200  # a second click
    assert _code(_decide(env, order, third, "DECLINED")) == (409, "SCHEDULE_CLOSED")
    assert _staff(env, order, "PROPOSE_SCHEDULE", proposed_ready_at="2020-01-01T00:00:00Z").status_code == 422
    assert _holds(env, order) == {env.loc_b_id: 2}


def test_the_worker_closes_an_offer_nobody_answered(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _ask_a_for(env)
    schedule = _propose(env, order)
    assert _sweep(env)["schedules_expired"] == 0
    with session_scope(env.settings) as s:
        s.execute(
            update(CommerceOrderScheduleHistory)
            .where(CommerceOrderScheduleHistory.public_id == schedule)
            .values(respond_by=datetime.now(timezone.utc) - timedelta(minutes=1))
        )
        s.commit()
    assert _sweep(env)["schedules_expired"] == 1
    assert _order(env, order)["order_status"] == "DRAFT_PREORDER"
    assert _sweep(env)["schedules_expired"] == 0


def test_accepting_and_declining_at_once_leaves_one_answer(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _ask_a_for(env)
    schedule = _propose(env, order)
    codes = _run_together(
        lambda: _decide(env, order, schedule, "ACCEPTED").status_code,
        lambda: _decide(env, order, schedule, "DECLINED").status_code,
    )
    assert sorted(codes) == [200, 409]
    status = _order(env, order)["order_status"]
    assert (status, _holds(env, order)) in (("AWAITING_PAYMENT", {env.loc_b_id: 2}), ("DRAFT_PREORDER", {}))
    _books_agree(env)


def test_declining_waits_for_another_date_and_keeps_an_agreed_one(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _ask_a_for(env)
    assert _decide(env, order, _propose(env, order), "DECLINED").status_code == 200
    seen = _view(env, order)
    assert (seen["order_status"], seen["payment_status"]) == ("DRAFT_PREORDER", "NOT_PAYABLE_YET")
    assert "PROPOSE_SCHEDULE" in _supply(env, order)["available_actions"]

    _accept_and_pay(env, order, days=2)
    agreed = _view(env, order)["promised_ready_at"]
    later = _propose(env, order, days=5)
    assert _view(env, order)["promised_ready_at"] == agreed  # an offer is not a promise
    assert _decide(env, order, later, "DECLINED").status_code == 200
    assert (_view(env, order)["promised_ready_at"], _order(env, order)["order_status"]) == (agreed, "CONFIRMED")
    assert _decide(env, order, _propose(env, order, days=6), "ACCEPTED").status_code == 200
    assert _view(env, order)["promised_ready_at"] > agreed
    assert _holds(env, order) == {env.loc_b_id: 2}


def test_goods_sold_before_the_answer_reopen_the_question(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _open_ledger(env)
    order = _ask_a_for(env, 3)
    schedule = _propose(env, order)
    _sell_at_counter(env, 3)  # store B has two left
    assert _code(_decide(env, order, schedule, "ACCEPTED")) == (409, "SCHEDULE_GOODS_GONE")
    assert (_order(env, order)["order_status"], _holds(env, order)) == ("DRAFT_PREORDER", {})
    assert _code(_staff(env, order, "PROPOSE_SCHEDULE", proposed_ready_at=(datetime.now(timezone.utc) + timedelta(days=1)).isoformat())) == (
        409, "TRANSFER_SOURCE_SHORT",
    )


# --- 6-7. Leaving an order -------------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["TRANSFER_PICKUP", "PREORDER_PICKUP"])
def test_an_unpaid_order_ends_without_refund_or_leftovers(commerce_env: CommerceTestEnv, mode: str) -> None:
    env = commerce_env
    order = _ask_a_for(env, mode=mode)
    assert _decide(env, order, _propose(env, order), "ACCEPTED").status_code == 200
    assert _bank_request(env, order).status_code == 200
    r = _cancel(env, order)
    assert (r.status_code, r.json()["order_status"], _returns(env, order)) == (200, "CANCELLED", [])
    assert (_holds(env, order), _stock(env, env.loc_b_id)) == ({}, (5, 0))

    # Money that comes afterwards does not bring the order back.
    late = _verify(env, order, "FTLATE01", order["total_payable_vnd"])
    assert late.status_code == 200, late.text
    assert _order(env, order)["order_status"] == "EXCEPTION_REVIEW"
    assert _order(env, order)["payment_status"] == "LATE_PAYMENT_EXCEPTION"
    assert (_holds(env, order), _issues(env, order)) == ({}, [])
    assert _supply(env, order)["available_actions"] == []
    _books_agree(env)


@pytest.mark.parametrize("mode", ["TRANSFER_PICKUP", "PREORDER_PICKUP"])
def test_payment_time_ends_and_late_money_goes_to_review(commerce_env: CommerceTestEnv, mode: str) -> None:
    env = commerce_env
    order = _ask_a_for(env, mode=mode)
    assert _decide(env, order, _propose(env, order), "ACCEPTED").status_code == 200
    assert _bank_request(env, order).status_code == 200
    with session_scope(env.settings) as s:
        past = datetime.now(timezone.utc) - timedelta(minutes=1)
        s.execute(update(CommerceOrder).where(CommerceOrder.public_id == order["order_id"]).values(reservation_expires_at=past))
        s.execute(update(CommerceStockReservation).values(expires_at=past))
        s.commit()
    assert _sweep(env)["expired_reservations"] == 1
    assert (_order(env, order)["order_status"], _holds(env, order)) == ("EXPIRED", {})
    assert _verify(env, order, "FTLATE02", order["total_payable_vnd"]).status_code == 200
    assert _order(env, order)["order_status"] == "EXCEPTION_REVIEW"
    assert _issues(env, order) == []
    _books_agree(env)


def test_a_paid_order_is_not_swept_away_while_goods_travel(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _ask_a_for(env)
    _accept_and_pay(env, order)
    with session_scope(env.settings) as s:
        s.execute(update(CommerceStockReservation).values(expires_at=datetime.now(timezone.utc) - timedelta(days=9)))
        s.commit()
    assert _sweep(env)["expired_reservations"] == 0
    assert (_order(env, order)["order_status"], _holds(env, order)) == ("CONFIRMED", {env.loc_b_id: 2})


def test_cancelling_before_dispatch_drops_the_draft_transfer(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _ask_a_for(env)
    _accept_and_pay(env, order)
    assert _staff(env, order, "INITIATE_TRANSFER").status_code == 200  # the agreed store is the default
    trf = _transfer(env, order)
    assert _cancel(env, order).status_code == 200
    assert _code(_dispatch(env, trf)) == (409, "CANCEL_REQUEST_PENDING")
    ret = next(r for r in _returns(env, order) if r["status"] == "REQUESTED")
    assert _qc(env, ret, "NO_PHYSICAL_RETURN").status_code == 200
    assert _order(env, order)["order_status"] == "CANCELLED"
    assert [t["status"] for t in _rows(env, "SELECT status FROM stock_transfers")] == ["CANCELLED"]
    assert (_holds(env, order), _stock(env, env.loc_b_id)) == ({}, (5, 0))
    _books_agree(env)


def test_cancelling_while_goods_travel_creates_no_stock_anywhere(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _ask_a_for(env)
    _accept_and_pay(env, order)
    trf = _send_from_b(env, order)
    assert _cancel(env, order).status_code == 200
    ret = next(r for r in _returns(env, order) if r["status"] == "REQUESTED")
    assert _qc(env, ret, "NO_PHYSICAL_RETURN").status_code == 200
    assert _order(env, order)["order_status"] == "CANCELLED"
    # Two units are still on the road: neither store may sell them.
    assert (_stock(env, env.loc_a_id), _stock(env, env.loc_b_id)) == ((1, 0), (3, 0))
    assert [r["transfer_code"] for r in _reconciliation_report(env)["transfer_on_the_way_for_closed_order"]]
    back = env.client.post(
        f"/api/v1/inventory/transfers/{trf}/cancel", headers=_hdr(env.bm_b_user), json={"reason": "Khách đã hủy đơn"}
    )
    assert back.status_code == 200, back.text
    assert (_stock(env, env.loc_b_id), _holds(env, order)) == ((5, 0), {})
    _books_agree(env)


# --- 8. Held goods belong to their order -----------------------------------------------------------


def test_held_goods_cannot_be_sold_to_someone_else(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _open_ledger(env)
    order = _ask_a_for(env, 4)
    assert _decide(env, order, _propose(env, order), "ACCEPTED").status_code == 200
    assert _stock(env, env.loc_b_id) == (5, 4)
    draft = env.client.post("/api/v1/sales/operational-orders", headers=_hdr(env.admin_user), json=_counter_payload(env, None, 2))
    sale = draft.json().get("sale_id")
    refused = draft if sale is None else env.client.post(
        f"/api/v1/sales/operational-orders/{sale}/confirm",
        headers=_hdr(env.admin_user),
        json={"payment_method": "CASH_MANUAL", "payment_status": "PAID_MANUAL"},
    )
    assert refused.status_code == 409, refused.text
    r = env.client.put(f"{SHOP}/cart/items", headers=_hdr(env.customer_b), json={"product_sku": env.prod_sku, "quantity": 2})
    assert r.status_code == 200, r.text
    other = env.client.post(
        f"{SHOP}/checkout/orders",
        headers=_hdr(env.customer_b),
        json={
            "location_id": env.loc_b_pub, "fulfillment_mode": "PICKUP_IN_STOCK",
            "payment_method": "BANK_TRANSFER_MANUAL", "idempotency_key": "w201_other_customer",
        },
    )
    assert other.status_code == 409, other.text

    # Once they stand at the pickup store they are still kept for the same order.
    assert _bank_request(env, order).status_code == 200
    _pay(env, order)
    assert _receive(env, _send_from_b(env, order), 4).status_code == 200
    assert (_stock(env, env.loc_a_id), _holds(env, order)) == ((5, 4), {env.loc_a_id: 4})


def test_two_preorders_share_what_arrives_in_order_of_payment(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _open_ledger(env)
    first = _ask_a_for(env, 3, mode="PREORDER_PICKUP")
    second = _ask_a_for(env, 2, mode="PREORDER_PICKUP", customer=env.customer_b)
    _accept_and_pay(env, first)
    _accept_and_pay(env, second, customer=env.customer_b)
    assert (_holds(env, first), _holds(env, second)) == ({env.loc_a_id: 1}, {})  # the unit store A already had
    _buy(env, 3, 10_000, location=env.loc_a_pub)
    assert (_holds(env, first), _holds(env, second)) == ({env.loc_a_id: 3}, {env.loc_a_id: 1})
    assert [_order(env, o)["fulfillment_status"] for o in (first, second)] == ["PREPARING", "WAITING_PREORDER_SUPPLY"]
    _receive_goods(env, 1)  # a stocktake names no order; the worker finds the one that waits
    assert _sweep(env)["orders_supplied"] == 1
    assert _order(env, second)["fulfillment_status"] == "PREPARING"
    assert _sweep(env)["orders_supplied"] == 0
    _books_agree(env)


# --- 9-10. Goods that come short or cannot be sold any more -----------------------------------------


def test_a_short_arrival_never_completes_the_order(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _ask_a_for(env, 4)
    _accept_and_pay(env, order)
    trf = _send_from_b(env, order)
    assert _receive(env, trf, 1).status_code == 200
    assert (_order(env, order)["fulfillment_status"], _holds(env, order)) == ("WAITING_STOCK_TRANSFER", {env.loc_a_id: 1})
    assert _code(_staff(env, order, "MARK_READY_FOR_PICKUP")) == (409, "TRANSFER_NOT_RECEIVED")
    lost = _receive(
        env, trf, 1, discrepancy_qty=2, discrepancy_resolution="WRITE_OFF_TRANSIT_LOSS", discrepancy_reason="Vỡ khi vận chuyển"
    )
    assert lost.status_code == 200, lost.text
    assert _order(env, order)["fulfillment_status"] == "WAITING_STOCK_TRANSFER"
    detail = _supply(env, order)
    # One unit of store A was free, so the shortage is what neither the lorry nor the shelf could give.
    assert detail["supply"]["lines"][0]["held_here"] + detail["supply"]["lines"][0]["missing"] == 4
    assert "INITIATE_TRANSFER" in detail["available_actions"]
    assert _code(_staff(env, order, "MARK_READY_FOR_PICKUP")) == (409, "GOODS_NOT_HELD")
    r = _staff(env, order, "INITIATE_TRANSFER", source_location_id=env.loc_b_pub)  # store B has one left
    assert r.status_code == 200, r.text
    again = _transfer_draft(env, order)
    assert _dispatch(env, again).status_code == 200
    assert _receive(env, again, 1).status_code == 200
    _ready(env, order)
    assert _hand_over(env, order).status_code == 200
    assert _issues(env, order) == [-4]
    _books_agree(env)


def _transfer_draft(env: CommerceTestEnv, order: dict[str, Any]) -> str:
    items = env.client.get("/api/v1/inventory/transfers", headers=_hdr(env.admin_user)).json()["items"]
    return next(t["transfer_id"] for t in items if order["order_code"] in (t["note"] or "") and t["status"] == "DRAFT")


def test_units_sent_back_are_held_at_the_sender_again(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _ask_a_for(env)
    _accept_and_pay(env, order)
    trf = _send_from_b(env, order)
    r = env.client.post(f"/api/v1/inventory/transfers/{trf}/cancel", headers=_hdr(env.bm_b_user), json={"reason": "Xe hỏng"})
    assert r.status_code == 200, r.text
    assert (_stock(env, env.loc_b_id), _holds(env, order)) == ((5, 2), {env.loc_b_id: 2})
    trf = _send_from_b(env, order)
    assert _receive(env, trf, 2).status_code == 200
    assert _order(env, order)["fulfillment_status"] == "PREPARING"
    _books_agree(env)


@pytest.mark.parametrize("how", ["expired", "recalled"])
def test_goods_that_go_bad_before_pickup_stop_the_handover(shop: CommerceTestEnv, how: str) -> None:
    env = shop
    order = _ask_a_for(env, 2, mode="PREORDER_PICKUP")
    _accept_and_pay(env, order)
    po = _order_goods(env, 2, location=env.loc_a_pub)
    assert _accept_goods(env, po, 2, [_lot("L-CU", 2, SOON)]).status_code == 201
    _ready(env, order)
    code = _view(env, order)["pickup_code"]
    if how == "expired":
        _expire_lots(env, env.loc_a_id, "L-CU")
    else:
        with session_scope(env.settings) as s:
            s.execute(text("UPDATE inventory_lots SET status = 'QUARANTINED', quarantined_quantity = remaining_quantity"))
            s.commit()
    assert _code(_hand_over(env, order, code=code)) == (409, "GOODS_NOT_HELD")
    assert (_order(env, order)["order_status"], _issues(env, order)) == ("CONFIRMED", [])
    assert _view(env, order)["pickup_code"] == code  # refused before it was used up

    r = _staff(env, order, "RECHECK_HOLD")
    assert r.status_code == 200, r.text
    assert (_order(env, order)["fulfillment_status"], _holds(env, order)) == ("WAITING_PREORDER_SUPPLY", {})
    assert _view(env, order)["pickup_code"] is None
    po = _order_goods(env, 2, location=env.loc_a_pub)
    assert _accept_goods(env, po, 2, [_lot("L-MOI", 2, LATER)]).status_code == 201
    _ready(env, order)
    assert _view(env, order)["pickup_code"] != code
    assert _hand_over(env, order).status_code == 200
    assert _lots(env, env.loc_a_id)["L-MOI"][0] == 0 and _lots(env, env.loc_a_id)["L-CU"][0] == 2


# --- 11-12. Packs, cost, lots and reports ------------------------------------------------------------


def test_packs_travel_and_leave_as_base_units(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    case = _variant(env, "Lốc 3 gói", unit="Lốc", factor=3, price=CASE_PRICE)
    single = _variant(env, "Gói lẻ", unit="Gói", price=120_000)
    assert [_put(env, pack, qty).status_code for pack, qty in ((case, 1), (single, 2))] == [200, 200]
    placed = _checkout(env, location_id=env.loc_a_pub, fulfillment_mode="TRANSFER_PICKUP")
    assert placed.status_code == 201, placed.text
    order = dict(placed.json())
    _accept_and_pay(env, order)
    assert _holds(env, order) == {env.loc_b_id: 5}
    trf = _send_from_b(env, order)
    assert _receive(env, trf, 5).status_code == 200
    assert _holds(env, order) == {env.loc_a_id: 5}
    _ready(env, order)
    assert _hand_over(env, order).status_code == 200
    assert sorted(_issues(env, order)) == [-3, -2]
    assert _stock(env, env.loc_a_id) == (1, 0)
    _books_agree(env)


def test_cost_lots_and_reports_follow_the_goods(shop: CommerceTestEnv) -> None:
    env = shop
    po = _order_goods(env, 4, 10_000)
    assert _accept_goods(env, po, 4, [_lot("L-B1", 4, LATER)]).status_code == 201
    order = _ask_a_for(env)
    _accept_and_pay(env, order)
    trf = _send_from_b(env, order)
    assert _receive(env, trf, 2).status_code == 200
    assert _lots(env, env.loc_a_id)["L-B1"][:3] == (2, 0, LATER)
    assert _rows(env, "SELECT id FROM sale_line_cost_snapshots") == []  # a transfer is not a sale
    _ready(env, order)
    assert _hand_over(env, order).status_code == 200
    cost = _snapshot(env, order)
    assert (cost["issued_base_qty"], cost["unit_cost_base_at_issue"], cost["cogs_amount_at_issue"]) == (2, Decimal("10000.00"), Decimal("20000.00"))
    assert (cost["location_id"], _lots(env, env.loc_a_id)["L-B1"][0]) == (env.loc_a_id, 0)
    assert [m["quantity_delta"] for m in _moves(env, "SALE_ISSUE")] == [-2]

    _sweep(env)
    worker = SalesImportWorker(lambda: env.settings)
    while worker.run_once(env.settings):
        pass
    sale = _rows(env, "SELECT total_revenue, location_id FROM sales_orders WHERE external_order_id = :c", c=order["order_code"])
    assert [(int(r["total_revenue"]), r["location_id"]) for r in sale] == [(order["total_payable_vnd"], env.loc_a_id)]
    assert load_active_gold_snapshot(PipelinePaths.from_settings(env.settings), verify_checksums=True) is not None


# --- 13-14. Who may do what ---------------------------------------------------------------------------


def test_the_pickup_code_works_once_at_its_own_store(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _ask_a_for(env)
    _accept_and_pay(env, order)
    assert _receive(env, _send_from_b(env, order), 2).status_code == 200
    _ready(env, order)
    code = _view(env, order)["pickup_code"]
    assert _hand_over(env, order, code=code, user=env.bm_b_user).status_code == 403
    assert _code(_hand_over(env, order, code="AAAAAAAA")) == (403, "PICKUP_CODE_INVALID")
    assert _issues(env, order) == []
    assert _hand_over(env, order, code=code, user=env.bm_a_user).status_code == 200
    assert _hand_over(env, order, code=code, user=env.bm_a_user).status_code == 409
    assert _issues(env, order) == [-2]


def test_each_store_only_does_its_own_part(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _ask_a_for(env)
    ready = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    # Store A may offer a date, but not in the name of store B's stock room.
    r = _staff(env, order, "PROPOSE_SCHEDULE", user=env.bm_a_user, proposed_ready_at=ready, source_location_id=env.loc_b_pub)
    assert r.status_code == 403
    assert _staff(env, order, "PROPOSE_SCHEDULE", user=env.bm_b_user, proposed_ready_at=ready).status_code == 403
    r = _staff(env, order, "PROPOSE_SCHEDULE", user=env.bm_a_user, proposed_ready_at=ready)
    assert r.status_code == 200, r.text
    schedule = _view(env, order)["schedule_proposals"][0]["schedule_id"]
    assert _decide(env, order, schedule, "ACCEPTED").status_code == 200
    assert _bank_request(env, order).status_code == 200
    _pay(env, order)

    assert _supply(env, order, user=env.bm_a_user)["supply"]["sources"] == []
    assert [s["location_name"] for s in _supply(env, order)["supply"]["sources"]] == ["Cửa hàng Quận 3"]
    for source in ({}, {"source_location_id": env.loc_b_pub}):
        assert _staff(env, order, "INITIATE_TRANSFER", user=env.bm_a_user, **source).status_code == 403
    assert _staff(env, order, "INITIATE_TRANSFER", user=env.bm_b_user).status_code == 403
    assert _staff(env, order, "INITIATE_TRANSFER").status_code == 200
    trf = _transfer(env, order)
    assert _dispatch(env, trf, user=env.bm_a_user).status_code == 403
    assert _dispatch(env, trf, user=env.bm_b_user).status_code == 200
    assert _receive(env, trf, 2, user=env.bm_b_user).status_code == 403
    assert _receive(env, trf, 2, user=env.bm_a_user).status_code == 200


# --- Checkout, prices and orders that cannot be supplied -------------------------------------------------


def test_checkout_offers_only_what_can_be_supplied(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    h = _hdr(env.customer_a)

    def preview(mode: str) -> dict[str, Any]:
        r = env.client.post(f"{SHOP}/checkout/preview", headers=h, json={"location_id": env.loc_a_pub, "fulfillment_mode": mode})
        assert r.status_code == 200, r.text
        return dict(r.json())

    assert env.client.put(f"{SHOP}/cart/items", headers=h, json={"product_sku": env.prod_sku, "quantity": 2}).status_code == 200
    assert preview("PICKUP_IN_STOCK")["scheduled_pickup_mode"] == "TRANSFER_PICKUP"
    assert preview("PICKUP_IN_STOCK")["can_place_order"] is False
    assert preview("TRANSFER_PICKUP")["can_place_order"] is True
    assert env.client.put(f"{SHOP}/cart/items", headers=h, json={"product_sku": env.prod_sku, "quantity": 8}).status_code == 200
    assert preview("PICKUP_IN_STOCK")["scheduled_pickup_mode"] == "PREORDER_PICKUP"
    assert preview("TRANSFER_PICKUP")["can_place_order"] is False
    body = {"location_id": env.loc_a_pub, "payment_method": "BANK_TRANSFER_MANUAL", "idempotency_key": "w201_checkout_1"}
    r = env.client.post(f"{SHOP}/checkout/orders", headers=h, json={**body, "fulfillment_mode": "TRANSFER_PICKUP"})
    assert r.status_code == 409, r.text
    with session_scope(env.settings) as s:
        s.execute(update(CommerceProductProfile).values(allow_preorder=False))
        s.commit()
    assert preview("PICKUP_IN_STOCK")["scheduled_pickup_mode"] is None
    r = env.client.post(f"{SHOP}/checkout/orders", headers=h, json={**body, "fulfillment_mode": "PREORDER_PICKUP"})
    assert r.status_code == 409, r.text


def test_goods_of_one_order_have_to_come_from_one_place(commerce_env: CommerceTestEnv) -> None:
    """Store B has the coffee and only the warehouse has the tea: no single store could send both."""
    env = commerce_env
    tea, _, _ = _seed_published_sku(env, sku="SKU-TRA-01", name="Trà sen", price_vnd=50_000, qty_loc_a=0, qty_loc_b=1)
    _warehouse(env, tea, 5)
    for sku, quantity in ((env.prod_sku, 2), ("SKU-TRA-01", 1)):
        r = env.client.put(f"{SHOP}/cart/items", headers=_hdr(env.customer_a), json={"product_sku": sku, "quantity": quantity})
        assert r.status_code == 200, r.text
    # The last pack at store B is sold while it sits in the cart.
    with session_scope(env.settings) as s:
        s.execute(
            update(StockBalance).where(StockBalance.product_id == tea, StockBalance.location_id == env.loc_b_id)
            .values(on_hand_quantity=0, opening_quantity=0)
        )
        s.commit()
    r = env.client.post(
        f"{SHOP}/checkout/preview", headers=_hdr(env.customer_a), json={"location_id": env.loc_a_pub, "fulfillment_mode": "TRANSFER_PICKUP"}
    )
    assert r.status_code == 200, r.text
    assert (r.json()["can_place_order"], r.json()["scheduled_pickup_mode"]) == (False, None)


def test_goods_left_only_in_the_warehouse_are_sold_out_online(commerce_env: CommerceTestEnv) -> None:
    """Decided 2026-12-28: a product no store has is sold out for customers, whatever the warehouse holds."""
    env = commerce_env
    tea, _, slug = _seed_published_sku(env, sku="SKU-TRA-01", name="Trà sen", price_vnd=50_000, qty_loc_a=0, qty_loc_b=0)
    _warehouse(env, tea, 5)
    r = env.client.put(f"{SHOP}/cart/items", headers=_hdr(env.customer_a), json={"product_sku": "SKU-TRA-01", "quantity": 1})
    assert _code(r) == (409, "OUT_OF_STOCK")

    # The product page and the product list say the same as the cart.
    page = env.client.get(f"{SHOP}/catalog/{slug}").json()
    assert (page["in_stock_any_branch"], page["total_sellable_qty"]) == (False, 0)
    assert [b["location_name"] for b in page["branch_availability"] if b["in_stock"] or b["can_transfer_from_other_branch"]] == []
    cards = {c["slug"]: c for c in env.client.get(f"{SHOP}/catalog").json()["items"]}
    assert (cards[slug]["in_stock_any_branch"], cards[slug]["total_sellable_qty"]) == (False, 0)

    # One pack at a store is enough to sell it again, and the warehouse then counts as a source.
    with session_scope(env.settings) as s:
        s.execute(
            update(StockBalance).where(StockBalance.product_id == tea, StockBalance.location_id == env.loc_b_id)
            .values(on_hand_quantity=1, opening_quantity=1)
        )
        s.commit()
    invalidate_catalog_cache()
    page = env.client.get(f"{SHOP}/catalog/{slug}").json()
    assert page["in_stock_any_branch"] is True
    r = env.client.put(f"{SHOP}/cart/items", headers=_hdr(env.customer_a), json={"product_sku": "SKU-TRA-01", "quantity": 1})
    assert r.status_code == 200, r.text


def test_the_agreed_price_stays_after_a_price_change(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _ask_a_for(env)
    schedule = _propose(env, order)
    with session_scope(env.settings) as s:
        s.execute(text("UPDATE products SET selling_price = 999000"))
        s.commit()
    assert _decide(env, order, schedule, "ACCEPTED").status_code == 200
    assert _view(env, order)["total_payable_vnd"] == order["total_payable_vnd"]


def test_what_store_a_already_has_does_not_travel(commerce_env: CommerceTestEnv) -> None:
    """Goods that arrive at the pickup store before the transfer is written make the transfer smaller."""
    env = commerce_env
    order = _ask_a_for(env)
    _accept_and_pay(env, order)
    r = _staff(env, order, "INITIATE_TRANSFER", source_location_id=env.loc_b_pub)
    assert r.status_code == 200, r.text
    assert [int(x["requested_qty"]) for x in _rows(env, "SELECT requested_qty FROM stock_transfer_lines")] == [2]
    # The same unit is never both on the shelf of A for this order and on its way from B.
    assert sum(_holds(env, order).values()) == 2


def test_another_sender_can_take_over_with_the_right_to_send(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    wid = _warehouse(env, env.prod_id, 9)
    order = _ask_a_for(env)
    _accept_and_pay(env, order, source_location_id=env.loc_b_pub)
    assert _holds(env, order) == {env.loc_b_id: 2}
    r = _staff(env, order, "INITIATE_TRANSFER", source_location_id="loc_w201warehouse")
    assert r.status_code == 200, r.text
    assert _holds(env, order) == {wid: 2}
    assert _stock(env, env.loc_b_id) == (5, 0)
    _books_agree(env)


# --- 17. The books say when goods were handed over without leaving stock -------------------------------------


def test_reconciliation_names_a_completed_order_without_an_issue(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _ask_a_for(env)
    _accept_and_pay(env, order)
    assert _receive(env, _send_from_b(env, order), 2).status_code == 200
    with session_scope(env.settings) as s:  # what the previous release did
        s.execute(update(CommerceOrder).values(order_status="COMPLETED", fulfillment_status="PICKED_UP"))
        s.commit()
    (row,) = _reconciliation_report(env)["completed_order_issue_mismatch"]
    assert (row["order_code"], row["ordered_units"], row["issued_units"]) == (order["order_code"], 2, 0)


def test_orders_waiting_for_the_store_are_counted_for_staff(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _ask_a_for(env)
    assert _supply(env, order)["available_actions"] == ["PROPOSE_SCHEDULE", "CANCEL_UNPAID"]
    schedule = _propose_as_seen(env, order, env.customer_a)
    assert _decide(env, order, schedule, "ACCEPTED").status_code == 200
    assert _code(_staff(env, order, "PROPOSE_SCHEDULE", proposed_ready_at="2030-01-01T00:00:00Z")) == (409, "PAYMENT_WINDOW_OPEN")
    assert _supply(env, order)["available_actions"] == ["CANCEL_UNPAID"]
    assert _bank_request(env, order).status_code == 200
    _pay(env, order)
    assert _supply(env, order)["available_actions"] == ["PROPOSE_SCHEDULE", "INITIATE_TRANSFER", "RECHECK_HOLD", "REQUEST_CANCEL"]


# --- Leaving at the same moment as something else happens ------------------------------------------------------


def test_cancelling_and_receiving_at_once_keeps_the_books_right(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _ask_a_for(env)
    _accept_and_pay(env, order)
    trf = _send_from_b(env, order)
    codes = _run_together(lambda: _cancel(env, order).status_code, lambda: _receive(env, trf, 2).status_code)
    assert codes == [200, 200]
    assert _stock(env, env.loc_a_id)[0] == 3
    _books_agree(env)
    assert _staff(env, order, "MARK_READY_FOR_PICKUP").status_code == 409  # the cancel request is still open
    ret = next(r for r in _returns(env, order) if r["status"] == "REQUESTED")
    assert _qc(env, ret, "NO_PHYSICAL_RETURN").status_code == 200
    assert (_order(env, order)["order_status"], _stock(env, env.loc_a_id), _holds(env, order)) == ("CANCELLED", (3, 0), {})
    assert _issues(env, order) == []
    _books_agree(env)


def test_cancelling_and_dispatching_at_once_ends_in_one_story(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _ask_a_for(env)
    _accept_and_pay(env, order)
    assert _staff(env, order, "INITIATE_TRANSFER").status_code == 200
    trf = _transfer(env, order)
    cancelled, sent = _run_together(lambda: _cancel(env, order).status_code, lambda: _dispatch(env, trf).status_code)
    assert cancelled == 200 and sent in (200, 409)
    assert _stock(env, env.loc_b_id) == ((3, 0) if sent == 200 else (5, 2))
    _books_agree(env)


# --- Going to this version and back ------------------------------------------------------------------------------


def test_0068_goes_back_only_when_no_order_waits_for_goods(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _ask_a_for(env)
    first = _propose(env, order, days=1)
    _accept_and_pay(env, order, days=2)

    def saved() -> list[tuple[int, str]]:
        with session_scope(env.settings) as s:
            rows = s.execute(text("SELECT version_no, customer_decision FROM commerce_order_schedule_histories ORDER BY id"))
            return [(int(v), str(d)) for v, d in rows]

    assert first and saved() == [(1, "SUPERSEDED"), (2, "ACCEPTED")]
    with env.engine.connect() as conn:
        cfg = _make_alembic_config(conn, env.schema_name, env.engine.url.render_as_string(hide_password=False))
        conn.execute(text(f'SET search_path TO "{env.schema_name}"'))
        with pytest.raises(DBAPIError, match=order["order_code"]):
            command.downgrade(cfg, "20270103_0067")
        conn.rollback()
        assert _holds(env, order) == {env.loc_b_id: 2}

        assert _receive(env, _send_from_b(env, order), 2).status_code == 200
        _ready(env, order)
        assert _hand_over(env, order).status_code == 200
        conn.execute(text(f'SET search_path TO "{env.schema_name}"'))
        command.downgrade(cfg, "20270103_0067")
        conn.commit()
        assert saved() == [(1, "CANCEL_REQUESTED"), (2, "ACCEPTED")]
        conn.execute(text(f'SET search_path TO "{env.schema_name}"'))
        command.upgrade(cfg, "head")
        conn.commit()
    assert [v for v, _ in saved()] == [1, 2]
    assert (_order(env, order)["order_status"], _issues(env, order)) == ("COMPLETED", [-2])
