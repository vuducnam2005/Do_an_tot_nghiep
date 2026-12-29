"""W1-01: online order money, cancellation, return and stock must each be counted exactly once (real PostgreSQL)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import hmac
import json
from pathlib import Path
import runpy
import secrets
import threading
from typing import Any, Callable

from alembic import command
import pytest
from sqlalchemy import func, select, text

from app.core.errors import AppServiceError
from app.db.session import session_scope
from app.modules.auth.models import AuthUser
from app.modules.auth.service import build_auth_user_public
from app.modules.commerce import bank_transfer_service, state_machine
from app.modules.commerce.bank_transfer_service import (
    reconcile_incoming_bank_transaction,
    verify_admin_bank_transfer,
)
from app.modules.commerce.fulfillment_service import review_return_qc
from app.modules.commerce.models import (
    CommerceBankTransferEvent,
    CommerceBankTransferRequest,
    CommerceOrder,
    CommercePickupToken,
    CommerceReconciliationException,
    CommerceRefund,
    CommerceReturnLine,
    CommerceReturnRequest,
)
from app.modules.commerce.schemas import (
    AdminBankTransferVerifyRequest,
    AdminReturnQcRequest,
    BankTransferIncomingTransactionInput,
)
from app.modules.inventory.models import StockBalance, StockLedgerEntry
from tests.commerce.conftest import CommerceTestEnv, _make_alembic_config
from tests.commerce.test_enterprise_concurrency_and_reconciliation import _seed_published_sku

PRICE = 120_000
ALL_MODES = frozenset({"PICKUP_IN_STOCK", "DELIVERY", "TRANSFER_PICKUP", "PREORDER_PICKUP"})
# Closing the two scheduled modes is the way to stop new orders of that kind without touching the existing ones.
CLOSED_SCHEDULED_MODES = frozenset({"PICKUP_IN_STOCK", "DELIVERY"})


def _hdr(user: dict[str, str]) -> dict[str, str]:
    return {"Authorization": user["Authorization"]}


def _place(
    env: CommerceTestEnv,
    *,
    qty: int = 1,
    location: str | None = None,
    customer: dict[str, str] | None = None,
    mode: str = "PICKUP_IN_STOCK",
    extra_skus: tuple[str, ...] = (),
) -> dict[str, Any]:
    c, h = env.client, _hdr(customer or env.customer_a)
    loc = location or env.loc_b_pub
    for sku in (env.prod_sku, *extra_skus):
        r = c.put("/api/v1/storefront/cart/items", headers=h, json={"product_sku": sku, "quantity": qty})
        assert r.status_code == 200, r.text
    body: dict[str, Any] = {
        "location_id": loc,
        "fulfillment_mode": mode,
        "payment_method": "BANK_TRANSFER_MANUAL",
        "idempotency_key": f"w101_{secrets.token_hex(8)}",
    }
    if mode == "DELIVERY":
        c.post(
            "/api/v1/storefront/addresses",
            headers=h,
            json={
                "label": "Nhà", "recipient_name": "Khách A", "recipient_phone": "0901000001",
                "city_name": "TP. Hồ Chí Minh", "district_name": "Quận 1", "street_address": "10 Lê Lợi",
                "latitude": 10.8500, "longitude": 106.7500, "geo_verification_status": "VERIFIED",
            },
        )
        address_id = c.get("/api/v1/storefront/addresses", headers=h).json()[0]["address_id"]
        quote = c.post(
            "/api/v1/storefront/checkout/shipping-quote",
            headers=h,
            json={"location_id": loc, "fulfillment_mode": "DELIVERY", "address_id": address_id},
        )
        assert quote.status_code == 200, quote.text
        body |= {"address_id": address_id, "shipping_quote_id": quote.json()["quote_id"]}
    r = c.post("/api/v1/storefront/checkout/orders", headers=h, json=body)
    assert r.status_code == 201, r.text
    order = r.json()
    if mode in ("PICKUP_IN_STOCK", "DELIVERY"):
        btr = c.post(f"/api/v1/storefront/orders/{order['order_id']}/bank-transfer", headers=h)
        assert btr.status_code == 200, btr.text
        order["btr_id"] = btr.json()["request_id"]
    return order


def _verify(env: CommerceTestEnv, order: dict[str, Any], ref: str, amount: int, *, user: dict[str, str] | None = None, **extra: Any) -> Any:
    return env.client.post(
        f"/api/v1/commerce/admin/bank-transfers/{order['btr_id']}/verify",
        headers=_hdr(user or env.admin_user),
        json={"action": "CONFIRM_RECEIVED", "bank_transaction_ref": ref, "received_amount_vnd": amount, **extra},
    )


def _webhook(
    env: CommerceTestEnv, order: dict[str, Any], ref: str, amount: int, *, memo: str | None = None, account: str | None = None
) -> Any:
    raw = json.dumps(
        {
            "bank_transaction_ref": ref,
            "bank_bin": env.settings.bank_transfer_bank_bin,
            "recipient_account_number": account or env.settings.bank_transfer_account_number,
            "amount_vnd": amount,
            "currency": "VND",
            "transfer_memo": memo or order["order_code"],
        }
    ).encode("utf-8")
    sig = hmac.new(env.settings.commerce_bank_webhook_secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    return env.client.post(
        "/api/v1/commerce/payments/bank-transfer/webhook",
        content=raw,
        headers={"Content-Type": "application/json", "X-Bank-Webhook-Signature": f"sha256={sig}"},
    )


def _pay(env: CommerceTestEnv, order: dict[str, Any]) -> None:
    r = _verify(env, order, f"FT{secrets.token_hex(6)}", order["total_payable_vnd"])
    assert r.status_code == 200, r.text
    assert r.json()["payment_status"] == "PAID"


def _order(env: CommerceTestEnv, order: dict[str, Any]) -> dict[str, Any]:
    with session_scope(env.settings) as s:
        o = s.scalar(select(CommerceOrder).where(CommerceOrder.public_id == order["order_id"]))
        assert o is not None
        return {
            "order_status": o.order_status,
            "payment_status": o.payment_status,
            "fulfillment_status": o.fulfillment_status,
            "paid": int(o.paid_amount_vnd),
            "settled": int(o.settled_amount_vnd),
            "refunded": int(o.refunded_amount_vnd),
        }


def _receipt_count(env: CommerceTestEnv, order: dict[str, Any]) -> int:
    with session_scope(env.settings) as s:
        return int(
            s.scalar(
                select(func.count())
                .select_from(CommerceBankTransferEvent)
                .join(CommerceOrder, CommerceOrder.id == CommerceBankTransferEvent.matched_order_id)
                .where(CommerceOrder.public_id == order["order_id"])
            )
            or 0
        )


def _stock(env: CommerceTestEnv, location_id: int | None = None) -> tuple[int, int]:
    with session_scope(env.settings) as s:
        b = s.scalar(
            select(StockBalance).where(
                StockBalance.location_id == (location_id or env.loc_b_id), StockBalance.product_id == env.prod_id
            )
        )
        assert b is not None
        return int(b.on_hand_quantity), int(b.reserved_quantity)


def _restock_entries(env: CommerceTestEnv) -> list[int]:
    with session_scope(env.settings) as s:
        return [
            int(q)
            for q in s.scalars(
                select(StockLedgerEntry.quantity_delta).where(StockLedgerEntry.movement_type == "CUSTOMER_RETURN_RESTOCK")
            )
        ]


def _cancel(env: CommerceTestEnv, order: dict[str, Any], *, customer: dict[str, str] | None = None) -> Any:
    return env.client.post(
        f"/api/v1/storefront/orders/{order['order_id']}/cancel", headers=_hdr(customer or env.customer_a)
    )


def _returns(env: CommerceTestEnv, order: dict[str, Any]) -> list[dict[str, Any]]:
    r = env.client.get("/api/v1/commerce/admin/returns", headers=_hdr(env.admin_user))
    assert r.status_code == 200, r.text
    return [x for x in r.json() if x["order_id"] == order["order_id"]]


def _qc(
    env: CommerceTestEnv,
    ret: dict[str, Any],
    disposition: str | dict[int, str] = "RESTOCK_SELLABLE",
    *,
    approve: bool = True,
    user: dict[str, str] | None = None,
) -> Any:
    return env.client.post(
        f"/api/v1/commerce/admin/returns/{ret['return_request_id']}/qc",
        headers=_hdr(user or env.admin_user),
        json={
            "approve": approve,
            "staff_note": "Đã kiểm hàng thực tế",
            "line_dispositions": [
                {
                    "return_line_id": ln["return_line_id"],
                    "qc_disposition": disposition if isinstance(disposition, str) else disposition[ln["order_item_id"]],
                }
                for ln in ret["lines"]
            ],
        },
    )


def _refund(env: CommerceTestEnv, order: dict[str, Any], amount: int, *, ret_id: str | None, key: str | None = None, user: dict[str, str] | None = None) -> Any:
    u = user or env.admin_user
    return env.client.post(
        f"/api/v1/commerce/admin/orders/{order['order_id']}/refunds",
        headers=_hdr(u),
        json={
            "amount_vnd": amount,
            "reason_vi": "Hoàn tiền theo yêu cầu đã duyệt",
            "return_request_id": ret_id,
            "idempotency_key": key or f"rf_{secrets.token_hex(8)}",
            "current_password": u["password"],
            "env_mode": "sandbox",
        },
    )


def _step(env: CommerceTestEnv, order: dict[str, Any], action: str, **extra: Any) -> Any:
    return env.client.post(
        f"/api/v1/commerce/admin/orders/{order['order_id']}/fulfillment",
        headers=_hdr(env.admin_user),
        json={"action": action, **extra},
    )


def _return_request(env: CommerceTestEnv, order: dict[str, Any], quantities: dict[int, int]) -> Any:
    return env.client.post(
        f"/api/v1/storefront/orders/{order['order_id']}/returns",
        headers=_hdr(env.customer_a),
        json={
            "request_type": "RETURN_AFTER_DELIVERY",
            "reason_vi": "Hàng không như mong đợi",
            "lines": [{"order_item_id": i, "quantity": q} for i, q in quantities.items()],
        },
    )


def _complete_pickup(env: CommerceTestEnv, order: dict[str, Any]) -> None:
    assert _step(env, order, "MARK_READY_FOR_PICKUP").status_code == 200
    code = env.client.get(f"/api/v1/storefront/orders/{order['order_id']}", headers=_hdr(env.customer_a)).json()["pickup_code"]
    r = env.client.post(
        f"/api/v1/commerce/admin/orders/{order['order_id']}/verify-pickup",
        headers=_hdr(env.admin_user),
        json={"pickup_code": code},
    )
    assert r.status_code == 200, r.text


def _reconciliation_report(env: CommerceTestEnv) -> dict[str, list[dict[str, Any]]]:
    script = Path(__file__).resolve().parents[4] / "scripts" / "list_commerce_reconciliation.py"
    report = runpy.run_path(str(script))
    with session_scope(env.settings) as s:
        return report["collect"](s, source_namespace=env.source_namespace)


def _run_together(*jobs: Callable[[], Any]) -> list[Any]:
    """Start every job at the same instant in its own thread and database session."""
    barrier = threading.Barrier(len(jobs))

    def _wrapped(job: Callable[[], Any]) -> Any:
        barrier.wait(timeout=10.0)
        try:
            return job()
        except AppServiceError as exc:
            return exc

    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        return [f.result(timeout=40.0) for f in [pool.submit(_wrapped, j) for j in jobs]]


def _staff_job(env: CommerceTestEnv, order: dict[str, Any], ref: str, amount: int) -> Callable[[], Any]:
    def _job() -> Any:
        with session_scope(env.settings) as s:
            admin = s.scalar(select(AuthUser).where(AuthUser.username == "owner_com"))
            assert admin is not None
            return verify_admin_bank_transfer(
                s,
                settings=env.settings,
                current_user=build_auth_user_public(s, admin),
                btr_public_id=order["btr_id"],
                payload=AdminBankTransferVerifyRequest(
                    action="CONFIRM_RECEIVED", bank_transaction_ref=ref, received_amount_vnd=amount
                ),
            )

    return _job


def _webhook_job(env: CommerceTestEnv, order: dict[str, Any], ref: str, amount: int) -> Callable[[], Any]:
    def _job() -> Any:
        with session_scope(env.settings) as s:
            return reconcile_incoming_bank_transaction(
                s,
                settings=env.settings,
                tx=BankTransferIncomingTransactionInput(
                    bank_transaction_ref=ref,
                    bank_bin=env.settings.bank_transfer_bank_bin,
                    recipient_account_number=env.settings.bank_transfer_account_number,
                    amount_vnd=amount,
                    transfer_memo=order["order_code"],
                ),
            )

    return _job


# --- A. One bank transaction is counted once -------------------------------------------------


def test_same_ref_confirmed_twice_by_staff_adds_money_once(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)

    first = _verify(env, order, "FTW101A1", 100_000)
    assert first.status_code == 200, first.text
    assert first.json()["idempotent_replay"] is False
    for ref in ("FTW101A1", "  ftw101a1 "):
        again = _verify(env, order, ref, 100_000)
        assert again.status_code == 200, again.text
        assert again.json()["idempotent_replay"] is True
        assert again.json()["status"] == first.json()["status"]

    state = _order(env, order)
    assert (state["paid"], state["payment_status"]) == (100_000, "RECONCILIATION_REQUIRED")
    assert _receipt_count(env, order) == 1
    with session_scope(env.settings) as s:
        assert s.scalar(select(func.count()).select_from(CommerceReconciliationException)) == 1


def test_staff_and_webhook_share_one_receipt_in_both_orders(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    staff_first, hook_first = _place(env), _place(env, customer=env.customer_b)

    assert _verify(env, staff_first, "FTW101B1", PRICE).json()["idempotent_replay"] is False
    r = _webhook(env, staff_first, "FTW101B1", PRICE)
    assert r.status_code == 200, r.text
    assert (r.json()["idempotent_replay"], r.json()["order_id"]) == (True, staff_first["order_id"])

    assert _webhook(env, hook_first, "FTW101B2", PRICE).json()["idempotent_replay"] is False
    assert _webhook(env, hook_first, "FTW101B2", PRICE).json()["idempotent_replay"] is True
    r = _verify(env, hook_first, "FTW101B2", PRICE)
    assert r.status_code == 200, r.text
    assert r.json()["idempotent_replay"] is True

    expected = {
        "order_status": "CONFIRMED",
        "payment_status": "PAID",
        "fulfillment_status": "PREPARING",
        "paid": PRICE,
        "settled": PRICE,
        "refunded": 0,
    }
    assert _order(env, staff_first) == _order(env, hook_first) == expected
    assert _receipt_count(env, staff_first) == _receipt_count(env, hook_first) == 1
    assert _stock(env) == (3, 0)


def test_parallel_confirmations_create_one_receipt(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    staff_pair, mixed_pair, partial = _place(env), _place(env), _place(env)

    results = _run_together(*[_staff_job(env, staff_pair, "FTW101C1", PRICE) for _ in range(4)])
    assert sorted(r["idempotent_replay"] for r in results) == [False, True, True, True]

    results = _run_together(
        _staff_job(env, mixed_pair, "FTW101C2", PRICE),
        _webhook_job(env, mixed_pair, "FTW101C2", PRICE),
        _staff_job(env, mixed_pair, "FTW101C2", PRICE),
        _webhook_job(env, mixed_pair, "FTW101C2", PRICE),
    )
    assert sorted(r["idempotent_replay"] for r in results) == [False, True, True, True]

    results = _run_together(
        _staff_job(env, partial, "FTW101C3", 60_000), _webhook_job(env, partial, "FTW101C4", 60_000)
    )
    assert [r["idempotent_replay"] for r in results] == [False, False]

    for order, receipts in ((staff_pair, 1), (mixed_pair, 1), (partial, 2)):
        state = _order(env, order)
        assert (state["paid"], state["payment_status"], state["order_status"]) == (PRICE, "PAID", "CONFIRMED")
        assert _receipt_count(env, order) == receipts
    assert _stock(env) == (2, 0)


def test_two_refs_on_one_order_are_summed_and_replays_change_nothing(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)
    assert _verify(env, order, "FTW101D1", 60_000).json()["payment_status"] == "RECONCILIATION_REQUIRED"
    assert _verify(env, order, "FTW101D2", 10_000).json()["payment_status"] == "RECONCILIATION_REQUIRED"
    assert _webhook(env, order, "FTW101D1", 60_000).json()["idempotent_replay"] is True
    reject = env.client.post(
        f"/api/v1/commerce/admin/bank-transfers/{order['btr_id']}/verify",
        headers=_hdr(env.admin_user),
        json={"action": "REJECT", "bank_statement_note": "Chưa thấy tiền"},
    )
    assert (reject.status_code, reject.json()["error_code"]) == (409, "BANK_TRANSFER_HAS_RECEIVED_MONEY")
    assert _order(env, order)["paid"] == 70_000
    assert _stock(env) == (5, 1)

    topped_up = _verify(env, order, "FTW101D3", 50_000)
    assert topped_up.json()["payment_status"] == "PAID", topped_up.text
    state = _order(env, order)
    assert (state["paid"], state["settled"], state["order_status"]) == (PRICE, PRICE, "CONFIRMED")
    assert _stock(env) == (4, 0)
    assert _receipt_count(env, order) == 3
    assert _verify(env, order, "FTW101D1", 60_000).json()["idempotent_replay"] is True
    # A new ref on an order that is already paid needs a statement reconciliation, not a second confirmation.
    assert _verify(env, order, "FTW101D4", 50_000).status_code == 409
    assert _order(env, order) == state


def test_overpaid_amount_and_conflicting_replays(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    over, other = _place(env), _place(env, customer=env.customer_b)
    r = _verify(env, over, "FTW101E1", 150_000)
    assert (r.json()["status"], r.json()["payment_status"]) == ("RECONCILIATION_REQUIRED", "OVERPAID_REVIEW")
    assert _verify(env, over, "FTW101E1", 150_000).json()["idempotent_replay"] is True
    assert _order(env, over)["paid"] == 150_000

    wrong_amount = _verify(env, over, "FTW101E1", 120_000)
    assert (wrong_amount.status_code, wrong_amount.json()["error_code"]) == (409, "BANK_TRANSACTION_REF_CONFLICT")
    other_order = _verify(env, other, "ftw101e1", 150_000)
    assert (other_order.status_code, other_order.json()["error_code"]) == (409, "DUPLICATE_BANK_TRANSACTION_REF")

    # The bank reports another amount for a ref staff already entered: keep the money, raise it for a person.
    assert _webhook(env, over, "FTW101E1", 15_000).status_code == 409
    assert _webhook(env, over, "FTW101E1", 15_000).status_code == 409
    with session_scope(env.settings) as s:
        conflicts = s.scalar(
            select(func.count())
            .select_from(CommerceReconciliationException)
            .where(CommerceReconciliationException.exception_type == "BANK_TRANSFER_REF_CONFLICT")
        )
    assert conflicts == 1
    assert _order(env, over)["paid"] == 150_000
    assert _order(env, other)["paid"] == 0


def test_rejected_wrong_account_and_refunded_transactions(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)
    reject = env.client.post(
        f"/api/v1/commerce/admin/bank-transfers/{order['btr_id']}/verify",
        headers=_hdr(env.admin_user),
        json={"action": "REJECT", "bank_statement_note": "Chưa thấy tiền trên sao kê"},
    )
    assert reject.json().get("status") == "REJECTED", reject.text

    # A receipt entered against the wrong currency adds no money and does not burn the ref.
    r = _verify(env, order, "FTW101F1", PRICE, currency="USD")
    assert (r.status_code, r.json().get("status")) == (200, "RECONCILIATION_REQUIRED"), r.text
    assert (_order(env, order)["paid"], _receipt_count(env, order)) == (0, 0)

    wrong = _webhook(env, order, "FTW101F9", PRICE, account="9999999999")
    assert (wrong.status_code, wrong.json()["outcome_status"]) == (200, "REJECTED_INVALID_ACCOUNT"), wrong.text
    burnt = _verify(env, order, "FTW101F9", PRICE)
    assert (burnt.status_code, burnt.json()["error_code"]) == (409, "BANK_TRANSACTION_REJECTED")
    assert _order(env, order)["paid"] == 0

    assert _verify(env, order, "FTW101F1", PRICE).json()["payment_status"] == "PAID"
    # Money that was counted can no longer be denied through "reject".
    reject = env.client.post(
        f"/api/v1/commerce/admin/bank-transfers/{order['btr_id']}/verify",
        headers=_hdr(env.admin_user),
        json={"action": "REJECT", "bank_statement_note": "Từ chối nhầm"},
    )
    assert reject.status_code == 409

    refund = _refund(env, order, PRICE, ret_id=None).json()
    done = env.client.post(
        f"/api/v1/commerce/admin/refunds/{refund['refund_id']}/confirm-manual-payout",
        headers=_hdr(env.admin_user),
        json={"payout_reference": "MB-CHI-0001", "current_password": env.admin_user["password"]},
    )
    assert done.json()["order_payment_status"] == "REFUNDED", done.text
    before = _order(env, order)
    assert _verify(env, order, "FTW101F1", PRICE).json()["idempotent_replay"] is True
    assert _webhook(env, order, "FTW101F1", PRICE).json()["idempotent_replay"] is True
    assert _order(env, order) == before
    assert (before["paid"], before["refunded"]) == (PRICE, PRICE)


def test_money_recorded_before_receipts_existed_is_listed_not_changed(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)
    assert _verify(env, order, "FTW101G1", 100_000).status_code == 200
    with session_scope(env.settings) as s:  # the state the old staff flow left after confirming one ref twice
        s.execute(text("DELETE FROM commerce_bank_transfer_events"))
        s.execute(
            text("UPDATE commerce_orders SET paid_amount_vnd = 200000 WHERE public_id = :p"), {"p": order["order_id"]}
        )
        s.commit()

    assert _verify(env, order, "FTW101G1", 100_000).json()["idempotent_replay"] is True
    assert _webhook(env, order, "FTW101G1", 100_000).json()["idempotent_replay"] is True
    assert _order(env, order)["paid"] == 200_000

    with session_scope(env.settings) as s:
        rows = bank_transfer_service.list_bank_receipt_mismatches(s, source_namespace=env.source_namespace)
    assert [(r["order_code"], r["paid_amount_vnd"], r["recorded_receipts_vnd"], r["difference_vnd"]) for r in rows] == [
        (order["order_code"], 200_000, 0, 200_000)
    ]
    assert {name: len(rows) for name, rows in _reconciliation_report(env).items() if rows} == {"money_not_backed_by_receipts": 1}
    # New money on such an order never releases goods by itself; a person has to settle the difference first.
    r = _webhook(env, order, "FTW101G2", 20_000)
    assert r.json()["payment_status"] != "PAID"
    assert _order(env, order)["order_status"] == "AWAITING_PAYMENT"


def test_late_second_transfer_never_reopens_a_cancelled_order(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)
    assert _cancel(env, order).json()["order_status"] == "CANCELLED"
    for ref in ("FTW101H1", "FTW101H2"):
        assert _webhook(env, order, ref, 60_000).json()["outcome_status"] == "LATE_PAYMENT_EXCEPTION"
    state = _order(env, order)
    assert (state["paid"], state["order_status"]) == (PRICE, "EXCEPTION_REVIEW")
    assert _stock(env) == (5, 0)


# --- B. Cancellation -------------------------------------------------------------------------


def test_cancel_twice_makes_one_request_and_restocks_once(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env, qty=2)
    _pay(env, order)
    assert _stock(env) == (3, 0)

    first, second = _cancel(env, order), _cancel(env, order)
    assert first.status_code == second.status_code == 200, second.text
    assert first.json()["cancel_request_status"] == second.json()["cancel_request_status"] == "REQUESTED"
    requests = _returns(env, order)
    assert len(requests) == 1

    approved = _qc(env, requests[0])
    assert approved.status_code == 200, approved.text
    assert approved.json()["approved_refund_vnd"] == 2 * PRICE
    replay = _qc(env, requests[0])
    assert replay.status_code == 200, replay.text
    assert replay.json()["idempotent_replay"] is True
    assert replay.json()["approved_refund_vnd"] == 2 * PRICE

    state = _order(env, order)
    assert (state["order_status"], state["fulfillment_status"]) == ("CANCELLED", "CANCELLED")
    assert _stock(env) == (5, 0)
    assert _restock_entries(env) == [2]
    assert _cancel(env, order).json()["order_status"] == "CANCELLED"
    assert len(_returns(env, order)) == 1


def test_parallel_cancel_and_parallel_approval(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env, qty=2)
    _pay(env, order)
    results = _run_together(*[lambda: _cancel(env, order).status_code for _ in range(4)])
    assert results == [200, 200, 200, 200]
    requests = _returns(env, order)
    assert len(requests) == 1

    def _approve() -> Any:
        with session_scope(env.settings) as s:
            admin = s.scalar(select(AuthUser).where(AuthUser.username == "owner_com"))
            assert admin is not None
            return review_return_qc(
                s,
                settings=env.settings,
                current_user=build_auth_user_public(s, admin),
                return_public_id=requests[0]["return_request_id"],
                payload=AdminReturnQcRequest(
                    approve=True,
                    line_dispositions=[
                        {"return_line_id": ln["return_line_id"], "qc_disposition": "RESTOCK_SELLABLE"}
                        for ln in requests[0]["lines"]
                    ],
                ),
            )

    results = _run_together(_approve, _approve, _approve)
    assert sorted(r["idempotent_replay"] for r in results) == [False, True, True]
    assert _restock_entries(env) == [2]
    assert _stock(env) == (5, 0)


def test_open_cancel_request_blocks_every_handover_step(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    pickup = _place(env)
    _pay(env, pickup)
    assert _step(env, pickup, "MARK_READY_FOR_PICKUP").status_code == 200
    code = env.client.get(f"/api/v1/storefront/orders/{pickup['order_id']}", headers=_hdr(env.customer_a)).json()["pickup_code"]
    delivery = _place(env, mode="DELIVERY")
    _pay(env, delivery)
    assert _step(env, delivery, "PACK_READY_TO_SHIP").status_code == 200

    assert _cancel(env, pickup).status_code == _cancel(env, delivery).status_code == 200
    blocked = [
        _step(env, pickup, "START_PREPARING"),
        _step(env, pickup, "MARK_READY_FOR_PICKUP"),
        env.client.post(
            f"/api/v1/commerce/admin/orders/{pickup['order_id']}/verify-pickup",
            headers=_hdr(env.admin_user),
            json={"pickup_code": code},
        ),
        _step(env, delivery, "PACK_READY_TO_SHIP"),
        _step(env, delivery, "HAND_TO_CARRIER"),
    ]
    assert [(r.status_code, r.json()["error_code"]) for r in blocked] == [(409, "CANCEL_REQUEST_PENDING")] * 5

    # Rejecting the request reopens the normal flow; approving it closes the order for good.
    assert _qc(env, _returns(env, pickup)[0], approve=False).json()["status"] == "REJECTED"
    assert _step(env, pickup, "MARK_READY_FOR_PICKUP").status_code == 200
    assert _qc(env, _returns(env, delivery)[0]).status_code == 200
    for action in ("PACK_READY_TO_SHIP", "HAND_TO_CARRIER", "MARK_DELIVERED"):
        assert _step(env, delivery, action).status_code == 409
    assert _order(env, delivery)["order_status"] == "CANCELLED"


def test_cancelled_pickup_order_loses_its_pickup_code(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)
    _pay(env, order)
    assert _step(env, order, "MARK_READY_FOR_PICKUP").status_code == 200
    assert _cancel(env, order).status_code == 200
    assert _qc(env, _returns(env, order)[0]).status_code == 200
    with session_scope(env.settings) as s:
        assert s.scalar(select(CommercePickupToken.status)) == "REVOKED"
    assert env.client.get(f"/api/v1/storefront/orders/{order['order_id']}", headers=_hdr(env.customer_a)).json()["pickup_code"] is None


def test_order_handed_to_carrier_cannot_be_cancelled(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env, mode="DELIVERY")
    _pay(env, order)
    assert _step(env, order, "PACK_READY_TO_SHIP").status_code == 200
    assert _step(env, order, "HAND_TO_CARRIER").status_code == 200
    r = _cancel(env, order)
    assert (r.status_code, r.json()["error_code"]) == (409, "ORDER_ALREADY_DISPATCHED")
    assert _step(env, order, "MARK_DELIVERY_FAILED").status_code == 200
    assert _cancel(env, order).status_code == 409
    assert _returns(env, order) == []
    assert _step(env, order, "HAND_TO_CARRIER").status_code == 200
    assert _step(env, order, "MARK_DELIVERED").status_code == 200
    assert _cancel(env, order).status_code == 409


def test_cancel_before_any_money_creates_no_refund_request(
    commerce_env: CommerceTestEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = commerce_env
    order = _place(env)
    assert _stock(env) == (5, 1)
    for _ in range(2):
        r = _cancel(env, order)
        assert (r.status_code, r.json()["order_status"]) == (200, "CANCELLED")
    assert _returns(env, order) == []
    assert _stock(env) == (5, 0)

    # An existing preorder that is not payable yet follows the same path even while the mode is closed.
    monkeypatch.setattr(state_machine, "OPEN_FULFILLMENT_MODES", ALL_MODES)
    waiting = _place(env, mode="TRANSFER_PICKUP")
    monkeypatch.setattr(state_machine, "OPEN_FULFILLMENT_MODES", CLOSED_SCHEDULED_MODES)
    assert waiting["payment_status"] == "NOT_PAYABLE_YET"
    assert _cancel(env, waiting).json()["order_status"] == "CANCELLED"
    assert _returns(env, waiting) == []


def test_cancel_partly_paid_order_refunds_only_money_received(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)
    assert _verify(env, order, "FTW101I1", 50_000).status_code == 200
    assert _cancel(env, order).status_code == 200
    assert _qc(env, _returns(env, order)[0]).json()["approved_refund_vnd"] == 50_000
    assert _stock(env) == (5, 0)
    assert _restock_entries(env) == []
    assert _order(env, order)["order_status"] == "CANCELLED"


def test_cancelled_delivery_refund_includes_shipping_fee(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env, mode="DELIVERY")
    assert order["shipping_fee_vnd"] > 0
    _pay(env, order)
    assert _cancel(env, order).status_code == 200
    ret = _returns(env, order)[0]
    assert _qc(env, ret).json()["approved_refund_vnd"] == order["total_payable_vnd"]
    assert _refund(env, order, order["total_payable_vnd"], ret_id=ret["return_request_id"]).status_code == 201


def test_migration_stops_on_duplicate_open_cancel_requests(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)
    _pay(env, order)
    assert _cancel(env, order).status_code == 200
    dsn = env.engine.url.render_as_string(hide_password=False)
    with env.engine.connect() as conn:
        cfg = _make_alembic_config(conn, env.schema_name, dsn)
        conn.execute(text(f'SET search_path TO "{env.schema_name}"'))
        command.downgrade(cfg, "20261228_0061")
        conn.commit()
        conn.execute(text(f'SET search_path TO "{env.schema_name}"'))
        conn.execute(
            text(
                "INSERT INTO commerce_return_requests (public_id, source_namespace, order_id, customer_account_id, "
                "location_id, request_type, reason_vi, status, approved_refund_vnd, created_at, updated_at) "
                "SELECT 'cret_dupdupdupdupdupdup01', source_namespace, order_id, customer_account_id, location_id, "
                "request_type, reason_vi, status, approved_refund_vnd, now(), now() FROM commerce_return_requests"
            )
        )
        conn.commit()
        with pytest.raises(RuntimeError, match=order["order_code"]):
            command.upgrade(cfg, "head")
        conn.rollback()
        conn.execute(text(f'SET search_path TO "{env.schema_name}"'))
        assert conn.execute(text("SELECT count(*) FROM commerce_return_requests")).scalar_one() == 2
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "20261228_0061"
        listed = _reconciliation_report(env)["duplicate_open_cancel_requests"]
        assert [(row["order_code"], row["open_requests"]) for row in listed] == [(order["order_code"], 2)]
        # Once a person closes the extra request, the same migration goes through.
        conn.execute(text("UPDATE commerce_return_requests SET status = 'REJECTED' WHERE public_id LIKE 'cret_dup%'"))
        conn.commit()
        command.upgrade(cfg, "head")
        conn.commit()


# --- C. Return approval and refund -----------------------------------------------------------


def test_partial_return_refund_is_capped_by_the_approved_amount(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env, qty=2)
    _pay(env, order)
    _complete_pickup(env, order)
    item_id = order["items"][0]["order_item_id"]
    assert _return_request(env, order, {item_id: 1}).status_code == 201
    ret = _returns(env, order)[0]

    early = _refund(env, order, 1_000, ret_id=ret["return_request_id"])
    assert (early.status_code, early.json()["error_code"]) == (409, "RETURN_NOT_APPROVED")
    assert _qc(env, ret).json()["approved_refund_vnd"] == PRICE
    listed = _returns(env, order)[0]
    assert (listed["status"], listed["approved_refund_vnd"], listed["remaining_refundable_vnd"]) == ("QC_COMPLETED", PRICE, PRICE)

    over = _refund(env, order, PRICE + 1, ret_id=ret["return_request_id"])
    assert (over.status_code, over.json()["error_code"]) == (422, "REFUND_EXCEEDS_APPROVED_RETURN")
    assert _refund(env, order, 20_000, ret_id=ret["return_request_id"]).status_code == 201
    assert _refund(env, order, PRICE, ret_id=ret["return_request_id"]).status_code == 422

    key = "rf_w101_timeout_retry"
    done = _refund(env, order, 100_000, ret_id=ret["return_request_id"], key=key)
    retried = _refund(env, order, 100_000, ret_id=ret["return_request_id"], key=key)
    assert (done.status_code, retried.status_code) == (201, 201), retried.text
    assert retried.json()["refund_id"] == done.json()["refund_id"]
    assert retried.json()["idempotent_replay"] is True
    reused = _refund(env, order, 90_000, ret_id=ret["return_request_id"], key=key)
    assert (reused.status_code, reused.json()["error_code"]) == (409, "IDEMPOTENCY_KEY_REUSED")

    again = _refund(env, order, 1, ret_id=ret["return_request_id"])
    assert (again.status_code, again.json()["error_code"]) == (409, "RETURN_ALREADY_REFUNDED")
    listed = _returns(env, order)[0]
    assert (listed["refunded_or_pending_vnd"], listed["remaining_refundable_vnd"]) == (PRICE, 0)
    with session_scope(env.settings) as s:
        assert int(s.scalar(select(func.sum(CommerceRefund.amount_vnd))) or 0) == PRICE
    assert _order(env, order)["order_status"] == "COMPLETED"


def test_only_lines_accepted_by_qc_are_refunded(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _seed_published_sku(env, sku="SKU-TRA-50K", name="Trà 50k", price_vnd=50_000, qty_loc_a=2, qty_loc_b=2)
    order = _place(env, extra_skus=("SKU-TRA-50K",))
    _pay(env, order)
    _complete_pickup(env, order)
    by_sku = {it["sku"]: it["order_item_id"] for it in order["items"]}
    coffee, tea = by_sku[env.prod_sku], by_sku["SKU-TRA-50K"]
    assert _return_request(env, order, {coffee: 1, tea: 1}).status_code == 201
    ret = _returns(env, order)[0]

    unfinished = env.client.post(
        f"/api/v1/commerce/admin/returns/{ret['return_request_id']}/qc",
        headers=_hdr(env.admin_user),
        json={"approve": True, "line_dispositions": []},
    )
    assert (unfinished.status_code, unfinished.json()["error_code"]) == (422, "QC_DISPOSITION_REQUIRED")
    assert _qc(env, ret, "REJECTED").status_code == 422

    r = _qc(env, ret, {coffee: "REJECTED", tea: "RESTOCK_SELLABLE"})
    assert r.status_code == 200, r.text
    assert r.json()["approved_refund_vnd"] == 50_000
    assert _stock(env) == (4, 0)
    # The rejected line went back to the customer, so it may be sent in again; the accepted one may not.
    assert _return_request(env, order, {tea: 1}).status_code == 422
    assert _return_request(env, order, {coffee: 1}).status_code == 201


def test_damaged_goods_cannot_be_returned_twice(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)
    _pay(env, order)
    _complete_pickup(env, order)
    item_id = order["items"][0]["order_item_id"]
    assert _return_request(env, order, {item_id: 1}).status_code == 201
    assert _qc(env, _returns(env, order)[0], "DAMAGED_QUARANTINE").json()["approved_refund_vnd"] == PRICE
    assert _stock(env) == (5, 0)  # on hand but quarantined, see test_lot_traceability

    again = _return_request(env, order, {item_id: 1})
    assert (again.status_code, again.json()["error_code"]) == (422, "RETURN_QTY_EXCEEDED")

    # Requests written before this rule existed are capped at approval time as well.
    with session_scope(env.settings) as s:
        ret = s.scalar(select(CommerceReturnRequest))
        assert ret is not None
        dup = CommerceReturnRequest(
            public_id=f"cret_{secrets.token_hex(10)}",
            source_namespace=ret.source_namespace,
            order_id=ret.order_id,
            customer_account_id=ret.customer_account_id,
            location_id=ret.location_id,
            request_type="RETURN_AFTER_DELIVERY",
            status="REQUESTED",
            reason_vi="Yêu cầu cũ bị trùng",
            created_at=ret.created_at,
            updated_at=ret.updated_at,
        )
        s.add(dup)
        s.flush()
        s.add(CommerceReturnLine(return_request_id=dup.id, order_item_id=item_id, quantity=1, refundable_amount_vnd=PRICE))
        s.commit()
    duplicate = next(r for r in _returns(env, order) if r["status"] == "REQUESTED")
    r = _qc(env, duplicate)
    assert (r.status_code, r.json()["error_code"]) == (409, "RETURN_NOTHING_LEFT")
    assert _stock(env) == (5, 0)
    assert _restock_entries(env) == []


# --- D. Preorder and transfer can be closed again ----------------------------------------------


@pytest.mark.parametrize("mode", ["PREORDER_PICKUP", "TRANSFER_PICKUP"])
def test_new_preorder_and_transfer_orders_are_refused(
    commerce_env: CommerceTestEnv, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    env = commerce_env
    monkeypatch.setattr(state_machine, "OPEN_FULFILLMENT_MODES", ALL_MODES)
    existing = _place(env, qty=2, location=env.loc_a_pub, mode=mode)
    monkeypatch.setattr(state_machine, "OPEN_FULFILLMENT_MODES", CLOSED_SCHEDULED_MODES)

    h = _hdr(env.customer_a)
    body = {"location_id": env.loc_a_pub, "fulfillment_mode": mode}
    calls = [
        env.client.post(
            "/api/v1/storefront/checkout/orders", headers=h, json={**body, "idempotency_key": f"closed_{secrets.token_hex(6)}"}
        ),
        env.client.post("/api/v1/storefront/checkout/preview", headers=h, json=body),
        env.client.post("/api/v1/storefront/checkout/shipping-quote", headers=h, json=body),
    ]
    assert [(r.status_code, r.json()["error_code"]) for r in calls] == [(409, "FULFILLMENT_MODE_CLOSED")] * 3
    with session_scope(env.settings) as s:
        assert s.scalar(select(func.count()).select_from(CommerceOrder)) == 1

    product = env.client.get(f"/api/v1/storefront/catalog/{env.prod_slug}").json()
    assert product["allow_preorder"] is False
    offered = {o for b in product["branch_availability"] for o in b["fulfillment_options"]}
    assert offered <= {"PICKUP_IN_STOCK", "DELIVERY"}

    # Orders that already exist stay as they were and staff can keep working on them.
    assert env.client.get(f"/api/v1/storefront/orders/{existing['order_id']}", headers=h).json()["fulfillment_mode"] == mode
    assert _step(env, existing, "PROPOSE_SCHEDULE", proposed_ready_at="2030-01-01T09:00:00+07:00").status_code == 200


# --- E. Permissions --------------------------------------------------------------------------


def test_other_branch_and_other_customer_are_refused(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env)  # fulfilled by store B
    assert _verify(env, order, "FTW101P1", PRICE, user=env.bm_a_user).status_code == 403
    assert _verify(env, order, "FTW101P1", PRICE, user=env.staff_a_user).status_code == 403
    assert (_order(env, order)["paid"], _receipt_count(env, order)) == (0, 0)
    assert _verify(env, order, "FTW101P1", PRICE, user=env.bm_b_user).status_code == 200
    # A replay must not leak the result to a branch that has no access either.
    assert _verify(env, order, "FTW101P1", PRICE, user=env.bm_a_user).status_code == 403

    assert _cancel(env, order, customer=env.customer_b).status_code == 404
    assert _cancel(env, order).status_code == 200
    ret = _returns(env, order)[0]
    assert _qc(env, ret, user=env.bm_a_user).status_code == 403
    assert _stock(env) == (4, 0)
    assert _qc(env, ret, user=env.bm_b_user).status_code == 200
    assert _qc(env, ret, user=env.bm_a_user).status_code == 403
    for user in (env.bm_a_user, env.staff_a_user):
        assert _refund(env, order, PRICE, ret_id=ret["return_request_id"], user=user).status_code == 403
    assert _order(env, order)["payment_status"] == "PAID"
    with session_scope(env.settings) as s:
        assert s.scalar(select(func.count()).select_from(CommerceRefund)) == 0
        assert s.scalar(select(func.count()).select_from(CommerceBankTransferRequest)) == 1
