"""W2-02: too little, too much or partly returned money always leaves an order with a next step (real PostgreSQL)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import secrets
from typing import Any

import pytest
from sqlalchemy import select, text, update

from app.core.errors import AppServiceError
from app.db.session import session_scope
from app.modules.auth.models import AuthUser
from app.modules.auth.service import build_auth_user_public
from app.modules.commerce.models import (
    CommerceOrder,
    CommercePaymentAttempt,
    CommerceReconciliationException,
    CommerceStockReservation,
)
from app.modules.commerce.money_decisions import decide_order_money
from app.modules.commerce.schemas import AdminMoneyDecisionRequest
from app.modules.sales.models import SalesOrder
from tests.commerce.conftest import CommerceTestEnv
from tests.commerce.test_order_money_stock_closure import (
    PRICE,
    _cancel,
    _hdr,
    _order,
    _pay,
    _place,
    _qc,
    _refund,
    _restock_entries,
    _returns,
    _run_together,
    _step,
    _stock,
    _verify,
    _webhook,
)
from tests.commerce.test_scheduled_pickup_flows import _ask_a_for, _books_agree, _code, _holds, _sweep
from tests.commerce.test_scheduled_pickup_reproduction import _bank_request, _decide, _hand_over, _issues, _propose, _view


def _answer(
    env: CommerceTestEnv, order: dict[str, Any], action: str, *, user: dict[str, str] | None = None, note: str = "Đã gọi xác nhận với khách"
) -> Any:
    return env.client.post(
        f"/api/v1/commerce/admin/orders/{order['order_id']}/money-decision",
        headers=_hdr(user or env.admin_user),
        json={"action": action, "note_vi": note},
    )


def _waiting(env: CommerceTestEnv, order: dict[str, Any], *, user: dict[str, str] | None = None) -> dict[str, Any] | None:
    r = env.client.get("/api/v1/commerce/admin/money-decisions", headers=_hdr(user or env.admin_user))
    assert r.status_code == 200, r.text
    return next((row for row in r.json() if row["order_id"] == order["order_id"]), None)


def _reviews_counted(env: CommerceTestEnv) -> int:
    r = env.client.get("/api/v1/commerce/admin/overview", headers=_hdr(env.admin_user))
    assert r.status_code == 200, r.text
    return int(r.json()["catalog_health"]["pending_bank_transfer_reviews_count"])


def _pay_back(env: CommerceTestEnv, order: dict[str, Any], amount: int, *, ret_id: str | None = None) -> str:
    """Approve a refund and record that the bank paid it out. Returns the order's payment state afterwards."""
    r = _refund(env, order, amount, ret_id=ret_id)
    assert r.status_code == 201, r.text
    return _paid_out(env, r.json()["refund_id"])


def _paid_out(env: CommerceTestEnv, refund_id: str) -> str:
    done = env.client.post(
        f"/api/v1/commerce/admin/refunds/{refund_id}/confirm-manual-payout",
        headers=_hdr(env.admin_user),
        json={"payout_reference": f"MB{secrets.token_hex(5)}", "current_password": env.admin_user["password"]},
    )
    assert done.status_code == 200, done.text
    return str(done.json()["order_payment_status"])


def _open_notices(env: CommerceTestEnv, order: dict[str, Any]) -> list[str]:
    with session_scope(env.settings) as s:
        return list(
            s.scalars(
                select(CommerceReconciliationException.public_id)
                .join(CommerceOrder, CommerceOrder.id == CommerceReconciliationException.order_id)
                .where(CommerceOrder.public_id == order["order_id"], CommerceReconciliationException.status != "RESOLVED")
            )
        )


def _hold_ends(env: CommerceTestEnv, order: dict[str, Any], at: datetime | None = None) -> datetime:
    """Read when the goods are given up; with ``at``, set it first."""
    with session_scope(env.settings) as s:
        row = s.scalar(select(CommerceOrder).where(CommerceOrder.public_id == order["order_id"]))
        assert row is not None
        if at is not None:
            row.reservation_expires_at = at
            s.execute(update(CommerceStockReservation).where(CommerceStockReservation.order_id == row.id).values(expires_at=at))
            s.commit()
            s.refresh(row)
        assert row.reservation_expires_at is not None
        return row.reservation_expires_at


def _time_runs_out(env: CommerceTestEnv, order: dict[str, Any]) -> None:
    _hold_ends(env, order, datetime.now(timezone.utc) - timedelta(minutes=1))
    assert _sweep(env)["expired_reservations"] == 1


# --- 1. Too little ---------------------------------------------------------------------------


def test_a_short_payment_waits_for_the_rest_and_then_goes_on(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)
    first_end = _hold_ends(env, order)
    assert _verify(env, order, "FTW202A1", 100_000).json()["payment_status"] == "RECONCILIATION_REQUIRED"
    until = _hold_ends(env, order)
    assert until - first_end > timedelta(minutes=90)  # long enough to send the rest

    seen = _view(env, order)
    assert (seen["missing_amount_vnd"], seen["refund_due_vnd"]) == (20_000, 0)
    assert seen["lifecycle_label_vi"] == "Đã nhận một phần tiền · Chờ chuyển bù"
    # The customer says the rest is on its way. That is a message, not money.
    for _ in range(2):
        r = env.client.post(
            f"/api/v1/storefront/orders/{order['order_id']}/bank-transfer/report", headers=_hdr(env.customer_a), json={}
        )
        assert r.status_code == 200, r.text
    assert r.json()["customer_reported_at"] is not None
    assert (_order(env, order)["payment_status"], _order(env, order)["paid"]) == ("RECONCILIATION_REQUIRED", 100_000)

    # Another small part does not keep the goods any longer by itself.
    assert _verify(env, order, "FTW202A2", 5_000).status_code == 200
    assert _hold_ends(env, order) == until
    row = _waiting(env, order)
    assert row is not None and (row["missing_amount_vnd"], row["decisions"]) == (15_000, ["WAIT_FOR_REST", "CANCEL_ORDER"])
    assert _code(_answer(env, order, "CONFIRM_ORDER")) == (409, "PAYMENT_INCOMPLETE")

    # Staff can give more time.
    _hold_ends(env, order, datetime.now(timezone.utc) + timedelta(minutes=5))
    waited = _answer(env, order, "WAIT_FOR_REST")
    assert waited.status_code == 200, waited.text
    assert _hold_ends(env, order) - datetime.now(timezone.utc) > timedelta(minutes=100)
    assert _stock(env) == (5, 1)

    assert _verify(env, order, "FTW202A3", 15_000).json()["payment_status"] == "PAID"
    assert (_stock(env), _issues(env, order)) == ((4, 0), [-1])
    assert _waiting(env, order) is None


def test_part_money_is_never_shown_as_an_expired_order(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)
    assert _verify(env, order, "FTW202B1", 100_000).status_code == 200
    _time_runs_out(env, order)
    state = _order(env, order)
    assert (state["order_status"], state["payment_status"], state["paid"]) == ("EXCEPTION_REVIEW", "RECONCILIATION_REQUIRED", 100_000)
    assert _stock(env) == (5, 0)  # nobody's goods are locked while the store decides
    row = _waiting(env, order)
    assert row is not None and row["decisions"] == ["CANCEL_ORDER"]
    assert _reviews_counted(env) == 1
    assert _code(_answer(env, order, "WAIT_FOR_REST")) == (409, "HOLD_ENDED")

    # A note alone cannot make this money disappear from the store's list.
    notice = _open_notices(env, order)[0]
    r = env.client.post(
        f"/api/v1/commerce/admin/reconciliation-exceptions/{notice}/resolve",
        headers=_hdr(env.admin_user),
        json={"resolution_note": "Đã xem"},
    )
    assert _code(r) == (409, "MONEY_DECISION_REQUIRED")

    ended = _answer(env, order, "CANCEL_ORDER")
    assert (ended.status_code, ended.json()["order_status"], ended.json()["refund_due_vnd"]) == (200, "CANCELLED", 100_000)
    assert _answer(env, order, "CANCEL_ORDER").json()["idempotent_replay"] is True
    assert _view(env, order)["refund_due_vnd"] == 100_000
    row = _waiting(env, order)
    assert row is not None and (row["refund_due_vnd"], row["decisions"]) == (100_000, [])
    assert _refund(env, order, 100_001, ret_id=None).status_code == 422
    assert _pay_back(env, order, 100_000) == "REFUNDED"
    assert (_waiting(env, order), _open_notices(env, order), _reviews_counted(env)) == (None, [], 0)
    assert _order(env, order)["order_status"] == "CANCELLED"
    assert (_stock(env), _issues(env, order)) == ((5, 0), [])


def test_the_rest_arriving_late_needs_a_person_and_real_stock(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)
    assert _verify(env, order, "FTW202C1", 100_000).status_code == 200
    _time_runs_out(env, order)
    assert _webhook(env, order, "FTW202C2", 20_000).json()["outcome_status"] == "LATE_PAYMENT_EXCEPTION"
    assert (_stock(env), _issues(env, order)) == ((5, 0), [])  # money alone reopens nothing

    # Everything was sold in the meantime.
    with session_scope(env.settings) as s:
        s.execute(text("UPDATE stock_balances SET reserved_quantity = 5 WHERE location_id = :l AND product_id = :p"), {"l": env.loc_b_id, "p": env.prod_id})
        s.commit()
    before = _order(env, order)
    assert _code(_answer(env, order, "CONFIRM_ORDER")) == (409, "GOODS_NOT_AVAILABLE")
    assert _order(env, order) == before
    with session_scope(env.settings) as s:
        s.execute(text("UPDATE stock_balances SET reserved_quantity = 0 WHERE location_id = :l AND product_id = :p"), {"l": env.loc_b_id, "p": env.prod_id})
        s.commit()

    done = _answer(env, order, "CONFIRM_ORDER")
    assert (done.status_code, done.json()["order_status"], done.json()["payment_status"]) == (200, "CONFIRMED", "PAID"), done.text
    assert _order(env, order)["fulfillment_status"] == "PREPARING"
    assert (_stock(env), _issues(env, order), _open_notices(env, order)) == ((4, 0), [-1], [])
    assert _step(env, order, "MARK_READY_FOR_PICKUP").status_code == 200


# --- 2. Too much -----------------------------------------------------------------------------


def test_an_overpaid_order_is_delivered_and_only_the_surplus_goes_back(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)
    assert _verify(env, order, "FTW202D1", 150_000).json()["payment_status"] == "OVERPAID_REVIEW"
    assert _code(_refund(env, order, 30_000, ret_id=None)) == (409, "MONEY_DECISION_REQUIRED")  # decide first
    row = _waiting(env, order)
    assert row is not None and row["decisions"] == ["CONFIRM_ORDER", "CANCEL_ORDER"]

    done = _answer(env, order, "CONFIRM_ORDER")
    assert (done.json()["order_status"], done.json()["refund_due_vnd"]) == ("CONFIRMED", 30_000), done.text
    assert _answer(env, order, "CONFIRM_ORDER").json()["idempotent_replay"] is True
    assert (_stock(env), _issues(env, order)) == ((4, 0), [-1])
    seen = _view(env, order)
    assert (seen["refund_due_vnd"], seen["lifecycle_label_vi"]) == (30_000, "Đang chuẩn bị hàng")
    row = _waiting(env, order)
    assert row is not None and (row["refund_due_vnd"], row["decisions"]) == (30_000, [])
    assert _reviews_counted(env) == 1

    # The surplus going back does not stop the goods.
    refund = _refund(env, order, 30_000, ret_id=None).json()
    assert _order(env, order)["payment_status"] == "REFUND_PENDING"
    assert _view(env, order)["refund_in_progress_vnd"] == 30_000
    assert _waiting(env, order) is None
    assert _step(env, order, "MARK_READY_FOR_PICKUP").status_code == 200
    assert _paid_out(env, refund["refund_id"]) == "PAID"
    assert _hand_over(env, order).status_code == 200
    state = _order(env, order)
    assert (state["order_status"], state["payment_status"], state["refunded"]) == ("COMPLETED", "PAID", 30_000)
    _sweep(env)
    with session_scope(env.settings) as s:  # revenue is what was sold, not what was transferred
        sale = s.scalar(select(SalesOrder).where(SalesOrder.external_order_id == order["order_code"]))
        assert sale is not None and int(sale.total_revenue) == PRICE


def test_paying_twice_does_not_stop_a_confirmed_order(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)
    _pay(env, order)
    assert _webhook(env, order, "FTW202E2", PRICE).json()["payment_status"] == "OVERPAID_REVIEW"
    row = _waiting(env, order)
    assert row is not None and (row["refund_due_vnd"], row["decisions"]) == (PRICE, [])
    assert _step(env, order, "MARK_READY_FOR_PICKUP").status_code == 200
    assert _hand_over(env, order).status_code == 200
    assert _issues(env, order) == [-1]
    # Delivered, and the second payment is still owed to the customer.
    row = _waiting(env, order)
    assert row is not None and row["refund_due_vnd"] == PRICE
    assert _pay_back(env, order, PRICE) == "PAID"
    assert (_waiting(env, order), _open_notices(env, order)) == (None, [])


def test_a_wrong_reference_is_accepted_by_a_person(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)
    r = _verify(env, order, "FTW202F1", PRICE, transfer_memo="tien hang ONL-000000-ABCDEF")
    assert r.json()["payment_status"] == "RECONCILIATION_REQUIRED", r.text
    # All the money is here, so the goods do not go back on the shelf while the store looks at it.
    _hold_ends(env, order, datetime.now(timezone.utc) - timedelta(minutes=1))
    assert _sweep(env)["expired_reservations"] == 0
    assert _stock(env) == (5, 1)
    assert _answer(env, order, "CONFIRM_ORDER").json()["payment_status"] == "PAID"
    assert (_stock(env), _issues(env, order)) == ((4, 0), [-1])


# --- 3. Partly returned ----------------------------------------------------------------------


def test_part_of_the_money_back_before_delivery_keeps_the_order_going(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env, qty=2, mode="DELIVERY")
    _pay(env, order)
    refund = _refund(env, order, 20_000, ret_id=None).json()
    assert _step(env, order, "PACK_READY_TO_SHIP").status_code == 200  # while the money is on its way
    assert _paid_out(env, refund["refund_id"]) == "PARTIALLY_REFUNDED"
    assert _waiting(env, order) is None
    assert _step(env, order, "HAND_TO_CARRIER").status_code == 200
    assert _step(env, order, "MARK_DELIVERED").status_code == 200
    state = _order(env, order)
    assert (state["order_status"], state["payment_status"], state["refunded"]) == ("COMPLETED", "PARTIALLY_REFUNDED", 20_000)
    assert _issues(env, order) == [-2]


def test_nothing_ships_once_all_the_money_goes_back(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)
    _pay(env, order)
    refund = _refund(env, order, PRICE, ret_id=None).json()
    assert _step(env, order, "MARK_READY_FOR_PICKUP").status_code == 409
    assert _paid_out(env, refund["refund_id"]) == "REFUNDED"
    assert _step(env, order, "MARK_READY_FOR_PICKUP").status_code == 409
    # The goods still have a way back to the shelf.
    assert _step(env, order, "REQUEST_CANCEL", note_vi="Khách đã nhận lại đủ tiền").status_code == 200
    done = _qc(env, _returns(env, order)[0])
    assert (done.status_code, done.json()["approved_refund_vnd"], done.json()["order_status"]) == (200, 0, "CANCELLED"), done.text
    assert (_stock(env), _restock_entries(env)) == ((5, 0), [1])
    assert _waiting(env, order) is None


# --- 4. Ending a paid order ------------------------------------------------------------------


def test_staff_cancel_a_paid_order_with_a_surplus(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)
    _pay(env, order)
    assert _webhook(env, order, "FTW202G2", 30_000).status_code == 200
    assert _code(_step(env, order, "REQUEST_CANCEL")) == (422, "REASON_REQUIRED")
    assert _step(env, order, "REQUEST_CANCEL", note_vi="Khách gọi điện xin hủy").status_code == 200
    assert _code(_step(env, order, "REQUEST_CANCEL", note_vi="Bấm lần nữa")) == (409, "CANCEL_REQUEST_PENDING")
    assert _code(_step(env, order, "MARK_READY_FOR_PICKUP")) == (409, "CANCEL_REQUEST_PENDING")
    request = _returns(env, order)[0]
    assert _qc(env, request).json()["approved_refund_vnd"] == PRICE
    # The approved cancellation and the surplus are two amounts; neither is offered twice.
    row = _waiting(env, order)
    assert row is not None and row["refund_due_vnd"] == 30_000
    assert _pay_back(env, order, PRICE, ret_id=request["return_request_id"]) == "PARTIALLY_REFUNDED"
    row = _waiting(env, order)
    assert row is not None and row["refund_due_vnd"] == 30_000
    assert _pay_back(env, order, 30_000) == "REFUNDED"
    assert (_waiting(env, order), _order(env, order)["refunded"], _stock(env)) == (None, 150_000, (5, 0))


def test_a_customer_cancels_after_a_short_payment(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)
    assert _verify(env, order, "FTW202H1", 100_000).status_code == 200
    assert _cancel(env, order).json()["cancel_request_status"] == "REQUESTED"
    row = _waiting(env, order)
    assert row is not None and (row["cancel_requested"], row["decisions"]) == (True, [])
    assert _code(_answer(env, order, "CANCEL_ORDER")) == (409, "CANCEL_REQUEST_PENDING")
    _time_runs_out(env, order)  # the store may answer after the goods were given up
    request = _returns(env, order)[0]
    assert _qc(env, request).json()["approved_refund_vnd"] == 100_000  # never more than what came in
    assert (_stock(env), _restock_entries(env)) == ((5, 0), [])
    assert _pay_back(env, order, 100_000, ret_id=request["return_request_id"]) == "REFUNDED"


def test_money_for_a_cancelled_order_only_goes_back(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)
    assert _cancel(env, order).json()["order_status"] == "CANCELLED"
    assert _webhook(env, order, "FTW202I1", PRICE).json()["outcome_status"] == "LATE_PAYMENT_EXCEPTION"
    assert _code(_answer(env, order, "CONFIRM_ORDER")) == (409, "ORDER_WAS_CANCELLED")
    row = _waiting(env, order)
    assert row is not None and row["decisions"] == ["CANCEL_ORDER"]
    # Refunding straight away ends the order as well.
    assert _pay_back(env, order, PRICE) == "REFUNDED"
    assert (_order(env, order)["order_status"], _waiting(env, order), _open_notices(env, order)) == ("CANCELLED", None, [])
    # Even then new money is noticed.
    assert _webhook(env, order, "FTW202I2", 10_000).status_code == 200
    row = _waiting(env, order)
    assert row is not None and _order(env, order)["order_status"] in ("CANCELLED", "EXCEPTION_REVIEW")
    assert _stock(env) == (5, 0)


# --- 5. Who may decide, and only once --------------------------------------------------------


def test_only_authorised_staff_of_the_store_decide(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)
    assert _verify(env, order, "FTW202J1", 150_000).status_code == 200
    path = f"/api/v1/commerce/admin/orders/{order['order_id']}/money-decision"
    assert env.client.post(path, json={"action": "CONFIRM_ORDER", "note_vi": "Không đăng nhập"}).status_code == 401
    assert env.client.post(path, headers=_hdr(env.customer_a), json={"action": "CONFIRM_ORDER", "note_vi": "Tự duyệt"}).status_code in (401, 403)
    assert _answer(env, order, "CONFIRM_ORDER", user=env.staff_a_user).status_code == 403
    assert _answer(env, order, "CONFIRM_ORDER", user=env.bm_a_user).status_code == 403  # the order belongs to store B
    assert _waiting(env, order, user=env.bm_a_user) is None
    assert env.client.get("/api/v1/commerce/admin/money-decisions", headers=_hdr(env.staff_a_user)).status_code == 403
    assert _answer(env, order, "CONFIRM_ORDER", note=" ").status_code == 422
    assert (_stock(env), _issues(env, order)) == ((5, 1), [])
    assert _waiting(env, order, user=env.bm_b_user) is not None
    assert _answer(env, order, "CONFIRM_ORDER", user=env.bm_b_user).status_code == 200


@pytest.mark.parametrize("actions", [("CONFIRM_ORDER", "CONFIRM_ORDER"), ("CONFIRM_ORDER", "CANCEL_ORDER")])
def test_two_people_deciding_at_once_leave_one_outcome(commerce_env: CommerceTestEnv, actions: tuple[str, str]) -> None:
    env = commerce_env
    order = _place(env)
    assert _verify(env, order, "FTW202K1", 150_000).status_code == 200
    with session_scope(env.settings) as s:
        user = build_auth_user_public(s, s.scalar(select(AuthUser).where(AuthUser.username == env.admin_user["username"])))

    def decide(action: str) -> str:
        with session_scope(env.settings) as s:
            try:
                view = decide_order_money(
                    s, settings=env.settings, current_user=user, order_public_id=order["order_id"],
                    payload=AdminMoneyDecisionRequest(action=action, note_vi="Hai người cùng xử lý"),
                )
                return "again" if view["idempotent_replay"] else "done"
            except AppServiceError as exc:
                return exc.error_code

    first, second = actions
    outcomes = _run_together(lambda: decide(first), lambda: decide(second))
    assert outcomes.count("done") == 1, outcomes
    if _order(env, order)["order_status"] == "CONFIRMED":
        assert (_stock(env), _issues(env, order)) == ((4, 0), [-1])
    else:
        assert (_stock(env), _issues(env, order)) == ((5, 0), [])


def test_money_without_a_receipt_never_confirms_an_order(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)
    assert _verify(env, order, "FTW202L1", 100_000).status_code == 200
    with session_scope(env.settings) as s:
        s.execute(text("UPDATE commerce_orders SET paid_amount_vnd = 120000 WHERE public_id = :p"), {"p": order["order_id"]})
        s.commit()
    assert _code(_answer(env, order, "CONFIRM_ORDER")) == (409, "MONEY_NOT_BACKED")
    assert (_stock(env), _issues(env, order)) == ((5, 1), [])


def test_a_suspicious_gateway_payment_counts_as_no_money(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)
    with session_scope(env.settings) as s:  # what the gateway's "suspected fraud" answer leaves behind
        row = s.scalar(select(CommerceOrder).where(CommerceOrder.public_id == order["order_id"]))
        assert row is not None
        row.order_status, row.payment_status = "EXCEPTION_REVIEW", "OVERPAID_REVIEW"
        s.commit()
        assert s.scalar(select(CommercePaymentAttempt.id).where(CommercePaymentAttempt.order_id == row.id)) is None
    assert _answer(env, order, "CONFIRM_ORDER").status_code == 409
    ended = _answer(env, order, "CANCEL_ORDER")
    assert (ended.status_code, ended.json()["refund_due_vnd"], _stock(env)) == (200, 0, (5, 0)), ended.text


# --- 6. Orders collected by appointment ------------------------------------------------------


@pytest.mark.parametrize("mode", ["TRANSFER_PICKUP", "PREORDER_PICKUP"])
def test_scheduled_orders_follow_the_same_rules(commerce_env: CommerceTestEnv, mode: str) -> None:
    env = commerce_env
    order = _ask_a_for(env, mode=mode)
    assert _decide(env, order, _propose(env, order), "ACCEPTED").status_code == 200
    assert _bank_request(env, order).status_code == 200
    due = order["total_payable_vnd"]
    assert _verify(env, order, "FTW202M1", due - 10_000).status_code == 200
    _time_runs_out(env, order)
    assert (_order(env, order)["order_status"], _holds(env, order)) == ("EXCEPTION_REVIEW", {})
    assert _verify(env, order, "FTW202M2", 25_000).json()["payment_status"] == "LATE_PAYMENT_EXCEPTION"

    done = _answer(env, order, "CONFIRM_ORDER")
    assert (done.status_code, done.json()["refund_due_vnd"]) == (200, 15_000), done.text
    state = _order(env, order)
    if mode == "TRANSFER_PICKUP":
        assert (state["fulfillment_status"], _holds(env, order)) == ("WAITING_STOCK_TRANSFER", {env.loc_b_id: 2})
        # The surplus still to be returned does not stop the transfer.
        assert _step(env, order, "INITIATE_TRANSFER", source_location_id=env.loc_b_pub).status_code == 200
    else:
        # One unit is at the store already; the other is still to come.
        assert (state["fulfillment_status"], sum(_holds(env, order).values())) == ("WAITING_PREORDER_SUPPLY", 1)
    assert _issues(env, order) == []
    _books_agree(env)


def test_goods_still_in_the_store_cannot_be_returned(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _ask_a_for(env)
    assert _decide(env, order, _propose(env, order), "ACCEPTED").status_code == 200
    assert _bank_request(env, order).status_code == 200
    _pay(env, order)
    r = env.client.post(
        f"/api/v1/storefront/orders/{order['order_id']}/returns",
        headers=_hdr(env.customer_a),
        json={
            "request_type": "RETURN_AFTER_DELIVERY",
            "reason_vi": "Trả lại một sản phẩm",
            "lines": [{"order_item_id": order["items"][0]["order_item_id"], "quantity": 1}],
        },
    )
    assert _code(r) == (409, "GOODS_NOT_ISSUED")
    assert Decimal(_order(env, order)["paid"]) == order["total_payable_vnd"]
