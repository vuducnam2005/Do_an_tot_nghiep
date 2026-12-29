"""W1-06: a refund request survives a lost answer from the gateway and is never sent twice (real PostgreSQL).

The gateway is a local stand-in. No test reaches VNPAY.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
import json
from pathlib import Path
import runpy
import secrets
import threading
from typing import Any

from alembic import command
import httpx
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import OperationalError

from app.core.errors import AppServiceError
from app.db.session import session_scope
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.auth.service import build_auth_user_public
from app.modules.commerce import refund_service
from app.modules.commerce.models import (
    CommerceBankTransferRequest,
    CommerceOrder,
    CommercePaymentAttempt,
    CommerceRefund,
)
from app.modules.commerce.payment_service import execute_querydr_for_attempt
from app.modules.commerce.refund_service import (
    check_refund_with_provider,
    execute_commerce_refund,
    reconcile_refund,
    send_saved_refund,
)
from app.modules.commerce.schemas import AdminRefundReconcileRequest
from app.modules.commerce.vnpay import compute_hmac_sha512
from app.modules.inventory.models import StockLedgerEntry
from tests.commerce.conftest import TEST_VNP_SECRET, TEST_VNP_TMN, CommerceTestEnv, _make_alembic_config
from tests.commerce.test_order_money_stock_closure import (
    PRICE,
    _cancel,
    _hdr,
    _order,
    _pay,
    _place,
    _qc,
    _refund,
    _returns,
    _stock,
)
from tests.commerce.test_vnpay_protocol_and_refunds import _place_in_stock_order_and_attempt, _sign_ipn_params

_REFUND_FIELDS = (
    "vnp_ResponseId", "vnp_Command", "vnp_ResponseCode", "vnp_Message", "vnp_TmnCode", "vnp_TxnRef", "vnp_Amount",
    "vnp_BankCode", "vnp_PayDate", "vnp_TransactionNo", "vnp_TransactionType", "vnp_TransactionStatus", "vnp_OrderInfo",
)


def _sign(body: dict[str, str], fields: tuple[str, ...]) -> dict[str, str]:
    data = "|".join(body.get(f, "") for f in fields)
    return body | {"vnp_SecureHash": compute_hmac_sha512(data, TEST_VNP_SECRET)}


class Gateway:
    """Stands in for VNPAY: remembers every request it received and answers, or loses the answer."""

    def __init__(
        self,
        code: str = "00",
        state: str = "00",
        *,
        lose: Exception | None = None,
        raw: Callable[[dict[str, str]], httpx.Response] | None = None,
        on_request: Callable[[dict[str, str]], None] | None = None,
        **changes: str,
    ) -> None:
        self.code, self.state, self.lose, self.raw, self.on_request = code, state, lose, raw, on_request
        self.changes = changes
        self.requests: list[dict[str, str]] = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        sent = json.loads(req.content)
        self.requests.append(sent)
        if self.on_request is not None:
            self.on_request(sent)
        if self.lose is not None:
            raise self.lose
        if self.raw is not None:
            return self.raw(sent)
        body = {
            "vnp_ResponseId": secrets.token_hex(6),
            "vnp_Command": "refund",
            "vnp_TmnCode": TEST_VNP_TMN,
            "vnp_TxnRef": sent["vnp_TxnRef"],
            "vnp_Amount": sent["vnp_Amount"],
            "vnp_OrderInfo": sent["vnp_OrderInfo"],
            "vnp_ResponseCode": self.code,
            "vnp_Message": "ok",
            "vnp_BankCode": "NCB",
            "vnp_PayDate": "20261222121000",
            "vnp_TransactionNo": "15000009",
            "vnp_TransactionType": sent["vnp_TransactionType"],
            "vnp_TransactionStatus": self.state,
        } | self.changes
        return httpx.Response(200, json=_sign(body, _REFUND_FIELDS))

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)


LOST = httpx.ReadTimeout("no answer")


def _principal(env: CommerceTestEnv, username: str = "owner_com") -> AuthUserPublic:
    with session_scope(env.settings) as s:
        user = s.scalar(select(AuthUser).where(AuthUser.username == username))
        assert user is not None
        return build_auth_user_public(s, user, source_namespace=env.source_namespace)


def _paid_by_vnpay(env: CommerceTestEnv, *, qty: int = 1) -> tuple[dict[str, Any], dict[str, Any]]:
    order, attempt = _place_in_stock_order_and_attempt(env, loc_pub=env.loc_b_pub, qty=qty)
    params = _sign_ipn_params(
        {
            "vnp_TmnCode": TEST_VNP_TMN,
            "vnp_TxnRef": attempt["vnp_txn_ref"],
            "vnp_Amount": str(order["total_payable_vnd"] * 100),
            "vnp_ResponseCode": "00",
            "vnp_TransactionStatus": "00",
            "vnp_TransactionNo": str(secrets.randbelow(10**9)),
            "vnp_BankCode": "NCB",
            "vnp_PayDate": "20261222120000",
        }
    )
    ack = env.client.get("/api/v1/commerce/payments/vnpay/sandbox/ipn", params=params)
    assert ack.json()["RspCode"] == "00", ack.text
    return order, attempt


def _send(
    env: CommerceTestEnv,
    order: dict[str, Any],
    amount: int,
    gateway: Gateway,
    *,
    key: str = "refund_key_1",
    **extra: Any,
) -> dict[str, Any]:
    return execute_commerce_refund(
        settings=env.settings,
        current_user=_principal(env),
        order_public_id=order["order_id"],
        amount_vnd=amount,
        reason_vi="Hoàn tiền theo yêu cầu",
        idempotency_key=key,
        current_password=env.admin_user["password"],
        http_transport=gateway.transport,
        **extra,
    )


def _refunds(env: CommerceTestEnv) -> list[CommerceRefund]:
    with session_scope(env.settings) as s:
        return list(s.scalars(select(CommerceRefund).order_by(CommerceRefund.id)))


def _listed(env: CommerceTestEnv, refund_id: str) -> dict[str, Any]:
    r = env.client.get("/api/v1/commerce/admin/refunds", headers=_hdr(env.admin_user))
    assert r.status_code == 200, r.text
    return next(x for x in r.json() if x["refund_id"] == refund_id)


def _make_old(env: CommerceTestEnv) -> None:
    with session_scope(env.settings) as s:
        s.execute(text("UPDATE commerce_refunds SET provider_sent_at = provider_sent_at - interval '5 minutes'"))
        s.commit()


def _settle_by_hand(env: CommerceTestEnv, refund_id: str, outcome: str, evidence: str | None = "VNP-15000009") -> dict[str, Any]:
    return reconcile_refund(
        settings=env.settings,
        current_user=_principal(env),
        refund_public_id=refund_id,
        payload=AdminRefundReconcileRequest(
            outcome=outcome,
            evidence_reference=evidence,
            note_vi="Đã đối chiếu trên trang quản lý",
            current_password=env.admin_user["password"],
        ),
    )


def _code(exc: pytest.ExceptionInfo[AppServiceError]) -> tuple[int, str]:
    return exc.value.status_code, exc.value.error_code


def test_the_request_is_committed_before_the_gateway_hears_about_it(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order, attempt = _paid_by_vnpay(env)
    seen: list[tuple[str, str, int, bool]] = []

    def another_connection_reads(sent: dict[str, str]) -> None:
        with session_scope(env.settings) as s:
            row = s.scalar(select(CommerceRefund).where(CommerceRefund.vnp_request_id == sent["vnp_RequestId"]))
            assert row is not None, "the gateway got a request the database does not know"
            # The order is not locked during the call, so the shop keeps working while VNPAY is slow.
            s.execute(select(CommerceOrder.id).where(CommerceOrder.id == row.order_id).with_for_update(nowait=True))
            seen.append((row.public_id, row.status, int(row.amount_vnd), row.provider_sent_at is not None))

    gateway = Gateway(on_request=another_connection_reads)
    result = _send(env, order, 20_000, gateway)

    assert seen == [(result["refund_id"], "PROVIDER_UNKNOWN", 20_000, True)]
    assert result["status"] == "REFUNDED"
    assert gateway.requests[0]["vnp_TxnRef"] == attempt["vnp_txn_ref"]
    assert gateway.requests[0]["vnp_Amount"] == "2000000"
    assert (_order(env, order)["refunded"], _order(env, order)["payment_status"]) == (20_000, "PARTIALLY_REFUNDED")


def test_a_lost_answer_keeps_one_request_that_is_never_sent_again(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order, _ = _paid_by_vnpay(env)
    gateway = Gateway(lose=LOST)

    first = _send(env, order, PRICE, gateway)
    second = _send(env, order, PRICE, gateway)

    assert (first["status"], first["idempotent_replay"]) == ("PROVIDER_UNKNOWN", False)
    assert (second["refund_id"], second["status"], second["idempotent_replay"]) == (
        first["refund_id"], "PROVIDER_UNKNOWN", True,
    )
    assert len(gateway.requests) == 1
    [row] = _refunds(env)
    assert row.vnp_request_id == gateway.requests[0]["vnp_RequestId"]
    assert (_order(env, order)["refunded"], _order(env, order)["payment_status"]) == (0, "REFUND_PENDING")
    # Its money stays reserved, whatever key a second request uses.
    with pytest.raises(AppServiceError) as over:
        _send(env, order, 1, gateway, key="refund_key_2")
    assert _code(over) == (422, "REFUND_EXCEEDS_REMAINING_PAID")
    listed = _listed(env, first["refund_id"])
    assert (listed["order_paid_vnd"], listed["order_pending_vnd"], listed["order_remaining_vnd"]) == (PRICE, PRICE, 0)
    assert (listed["is_sending"], listed["needs_attention"]) == (True, False)
    _make_old(env)
    listed = _listed(env, first["refund_id"])
    assert (listed["is_sending"], listed["needs_attention"]) == (False, True)
    assert [h["summary_vi"][:6] for h in listed["history"]] == ["Đã duy", "Đã gửi"]
    overview = env.client.get("/api/v1/commerce/admin/overview", headers=_hdr(env.admin_user)).json()
    assert overview["kpis"]["unclear_refunds_count"] == 1


def test_no_new_partial_refund_while_an_earlier_one_is_unknown(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order, _ = _paid_by_vnpay(env)
    gateway = Gateway(lose=LOST)
    _send(env, order, 20_000, gateway)
    with pytest.raises(AppServiceError) as exc:
        _send(env, order, 20_000, gateway, key="refund_key_2")
    assert _code(exc) == (409, "REFUND_RESULT_UNKNOWN")
    assert (len(_refunds(env)), len(gateway.requests)) == (1, 1)


def test_the_same_key_cannot_describe_another_refund(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order, _ = _paid_by_vnpay(env)
    other, _ = _paid_by_vnpay(env)
    gateway = Gateway()
    _send(env, order, 20_000, gateway)
    for target, amount in ((order, 30_000), (other, 20_000)):
        with pytest.raises(AppServiceError) as exc:
            _send(env, target, amount, gateway)
        assert _code(exc) == (409, "IDEMPOTENCY_KEY_REUSED")
    assert (len(_refunds(env)), len(gateway.requests)) == (1, 1)


def _together(*calls: Callable[[], Any]) -> list[Any]:
    barrier = threading.Barrier(len(calls))

    def run(call: Callable[[], Any]) -> Any:
        barrier.wait(timeout=20)
        try:
            return call()
        except AppServiceError as exc:
            return exc.error_code

    with ThreadPoolExecutor(len(calls)) as pool:
        return list(pool.map(run, calls))


def test_two_presses_at_once_make_one_request(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order, _ = _paid_by_vnpay(env)
    other, _ = _paid_by_vnpay(env)
    gateway = Gateway()
    results = _together(*[lambda: _send(env, order, 50_000, gateway)] * 4)
    assert {r["refund_id"] for r in results} == {_refunds(env)[0].public_id}
    assert (len(_refunds(env)), len(gateway.requests), _order(env, order)["refunded"]) == (1, 1, 50_000)

    # The same key for two orders: the order locks differ, so the database constraint decides.
    results = _together(
        lambda: _send(env, order, 10_000, gateway, key="shared_key"),
        lambda: _send(env, other, 10_000, gateway, key="shared_key"),
    )
    assert results.count("IDEMPOTENCY_KEY_REUSED") == 1
    assert (len(_refunds(env)), len(gateway.requests)) == (2, 2)


def test_two_different_refunds_at_once_stay_within_the_money_received(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order, _ = _paid_by_vnpay(env)
    gateway = Gateway()
    results = _together(
        lambda: _send(env, order, 80_000, gateway, key="race_key_a"),
        lambda: _send(env, order, 80_000, gateway, key="race_key_b"),
    )
    assert results.count("REFUND_EXCEEDS_REMAINING_PAID") == 1
    assert (len(gateway.requests), _order(env, order)["refunded"]) == (1, 80_000)


def test_a_repeated_success_adds_the_money_once(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order, _ = _paid_by_vnpay(env)
    gateway = Gateway()
    for _ in range(3):
        assert _send(env, order, PRICE, gateway)["status"] == "REFUNDED"
    assert (len(gateway.requests), _order(env, order)["refunded"]) == (1, PRICE)
    assert _order(env, order)["payment_status"] == "REFUNDED"
    with pytest.raises(AppServiceError) as exc:
        _settle_by_hand(env, _refunds(env)[0].public_id, "REFUNDED")
    assert _code(exc) == (409, "REFUND_STATE_INVALID")
    assert _order(env, order)["refunded"] == PRICE


def _unsigned(sent: dict[str, str]) -> httpx.Response:
    good = Gateway()(httpx.Request("POST", "http://127.0.0.1", json=sent)).json()
    return httpx.Response(200, json=good | {"vnp_SecureHash": "0" * 128})


@pytest.mark.parametrize(
    "gateway",
    [
        Gateway(lose=httpx.ConnectError("refused")),
        Gateway(lose=httpx.RemoteProtocolError("cut")),
        Gateway(raw=lambda _s: httpx.Response(500, text="boom")),
        Gateway(raw=lambda _s: httpx.Response(200, text="<html>not json</html>")),
        Gateway(raw=lambda _s: httpx.Response(200, json=["unexpected"])),
        Gateway(raw=_unsigned),
        Gateway(vnp_Amount="100"),
        Gateway(vnp_TxnRef="ANOTHER-ORDER"),
        Gateway(vnp_TmnCode="OTHERTMN"),
        Gateway(vnp_TransactionType="01"),
        Gateway("99", ""),
        Gateway("00", "02"),
        Gateway("00", ""),
    ],
    ids=[
        "no_connection", "cut_off", "http_500", "not_json", "not_an_object", "bad_signature", "other_amount",
        "other_payment", "other_merchant", "about_the_payment", "code_99", "state_02", "no_state",
    ],
)
def test_an_answer_that_proves_nothing_is_not_a_result(commerce_env: CommerceTestEnv, gateway: Gateway) -> None:
    env = commerce_env
    order, _ = _paid_by_vnpay(env)
    result = _send(env, order, PRICE, gateway)
    assert result["status"] == "PROVIDER_UNKNOWN"
    assert result["status_note_vi"]
    assert (_order(env, order)["refunded"], _order(env, order)["payment_status"]) == (0, "REFUND_PENDING")
    with pytest.raises(AppServiceError) as exc:
        _send(env, order, PRICE, gateway, key="refund_key_2")
    assert _code(exc) == (422, "REFUND_EXCEEDS_REMAINING_PAID")


def test_a_refusal_frees_the_money_and_processing_keeps_it(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order, _ = _paid_by_vnpay(env)
    for i, gateway in enumerate((Gateway("95", ""), Gateway("91", ""), Gateway("02", ""), Gateway("03", ""), Gateway("00", "09"))):
        assert _send(env, order, PRICE, gateway, key=f"refused_{i}")["status"] == "REJECTED_BY_PROVIDER"
        assert (_order(env, order)["refunded"], _order(env, order)["payment_status"]) == (0, "PAID")
        # The same press reports the refusal. It is not a way to send the request again.
        assert _send(env, order, PRICE, gateway, key=f"refused_{i}")["status"] == "REJECTED_BY_PROVIDER"
        assert len(gateway.requests) == 1
    for i, gateway in enumerate((Gateway("94", "05"), Gateway("00", "05"), Gateway("00", "06"))):
        assert _send(env, order, 30_000, gateway, key=f"processing_{i}")["status"] == "PROVIDER_PROCESSING"
    assert (_order(env, order)["refunded"], _order(env, order)["payment_status"]) == (0, "REFUND_PENDING")
    with pytest.raises(AppServiceError) as exc:
        _send(env, order, 30_001, Gateway(), key="too_much_1")
    assert _code(exc) == (422, "REFUND_EXCEEDS_REMAINING_PAID")


def test_a_stop_before_sending_leaves_a_request_that_can_still_be_sent(
    commerce_env: CommerceTestEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = commerce_env
    order, _ = _paid_by_vnpay(env)
    gateway = Gateway()

    def stopped(*_a: Any, **_k: Any) -> bool:
        raise KeyboardInterrupt

    with monkeypatch.context() as m:
        m.setattr(refund_service, "_claim_for_sending", stopped)
        with pytest.raises(KeyboardInterrupt):
            _send(env, order, 20_000, gateway)
    [row] = _refunds(env)
    assert (row.status, row.provider_sent_at, gateway.requests) == ("APPROVED_PENDING_PROVIDER", None, [])
    assert _listed(env, row.public_id)["needs_attention"] is True

    sent = send_saved_refund(
        settings=env.settings,
        current_user=_principal(env),
        refund_public_id=row.public_id,
        current_password=env.admin_user["password"],
        http_transport=gateway.transport,
    )
    assert (sent["status"], [r["vnp_RequestId"] for r in gateway.requests]) == ("REFUNDED", [row.vnp_request_id])
    with pytest.raises(AppServiceError) as exc:
        send_saved_refund(
            settings=env.settings,
            current_user=_principal(env),
            refund_public_id=row.public_id,
            current_password=env.admin_user["password"],
            http_transport=gateway.transport,
        )
    assert _code(exc) == (409, "REFUND_ALREADY_SENT")
    assert (len(gateway.requests), _order(env, order)["refunded"]) == (1, 20_000)


def test_a_stop_during_or_after_the_call_never_sends_again(
    commerce_env: CommerceTestEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = commerce_env
    order, _ = _paid_by_vnpay(env, qty=2)

    def power_cut(_sent: dict[str, str]) -> None:
        raise KeyboardInterrupt

    # The process stops while the gateway already has the request.
    during = Gateway(on_request=power_cut)
    with pytest.raises(KeyboardInterrupt):
        _send(env, order, 20_000, during)
    assert _send(env, order, 20_000, during)["status"] == "PROVIDER_UNKNOWN"
    assert len(during.requests) == 1
    _make_old(env)
    _settle_by_hand(env, _refunds(env)[0].public_id, "NOT_REFUNDED")

    # The gateway says yes, but the answer cannot be stored.
    def no_database(*_a: Any, **_k: Any) -> None:
        raise OperationalError("UPDATE", {}, Exception("connection lost"))

    unstored = Gateway()
    with monkeypatch.context() as m:
        m.setattr(refund_service, "_settle", no_database)
        assert _send(env, order, 30_000, unstored, key="refund_key_2")["status"] == "PROVIDER_UNKNOWN"
    assert _send(env, order, 30_000, unstored, key="refund_key_2")["status"] == "PROVIDER_UNKNOWN"
    assert (len(unstored.requests), _order(env, order)["refunded"]) == (1, 0)
    _make_old(env)
    _settle_by_hand(env, _refunds(env)[1].public_id, "REFUNDED")

    # Stored, but the browser never saw the reply.
    unseen = Gateway()
    _send(env, order, 40_000, unseen, key="refund_key_3")
    assert _send(env, order, 40_000, unseen, key="refund_key_3")["status"] == "REFUNDED"
    assert (len(unseen.requests), _order(env, order)["refunded"]) == (1, 70_000)


_QUERY_FIELDS = (*_REFUND_FIELDS, "vnp_PromotionCode", "vnp_PromotionAmount")


def _query_answer(attempt: dict[str, Any], kind: str, state: str, amount: int) -> httpx.MockTransport:
    body = {
        "vnp_ResponseId": "Q1", "vnp_Command": "querydr", "vnp_ResponseCode": "00", "vnp_Message": "ok",
        "vnp_TmnCode": TEST_VNP_TMN, "vnp_TxnRef": attempt["vnp_txn_ref"], "vnp_Amount": str(amount * 100),
        "vnp_BankCode": "NCB", "vnp_PayDate": "20261222120000", "vnp_TransactionNo": "15000009",
        "vnp_TransactionType": kind, "vnp_TransactionStatus": state, "vnp_OrderInfo": "x",
    }
    return httpx.MockTransport(lambda _r: httpx.Response(200, json=_sign(body, _QUERY_FIELDS)))


@pytest.mark.parametrize(("kind", "amount"), [("01", PRICE), ("03", 20_000)], ids=["the_payment", "a_refund"])
def test_asking_about_the_payment_proves_nothing_about_the_refund(
    commerce_env: CommerceTestEnv, kind: str, amount: int
) -> None:
    env = commerce_env
    order, attempt = _paid_by_vnpay(env)
    refund_id = _send(env, order, 20_000, Gateway(lose=LOST))["refund_id"]
    before = _order(env, order)
    transport = _query_answer(attempt, kind, "00", amount)
    checked = check_refund_with_provider(
        settings=env.settings, current_user=_principal(env), refund_public_id=refund_id, http_transport=transport
    )
    assert checked["status"] == "PROVIDER_UNKNOWN"
    assert "chưa đủ để kết luận" in checked["status_note_vi"]
    assert _listed(env, refund_id)["checked_at"]
    with session_scope(env.settings) as s:
        attempt_id = s.scalar(select(CommercePaymentAttempt.public_id))
        execute_querydr_for_attempt(s, settings=env.settings, attempt_public_id=attempt_id, http_transport=transport)
        # A refund's amount is not a wrong payment.
        assert s.scalar(text("SELECT count(*) FROM commerce_reconciliation_exceptions")) == 0
    assert _order(env, order) == before
    assert _refunds(env)[0].status == "PROVIDER_UNKNOWN"


def test_a_person_settles_an_unknown_refund_once_with_evidence(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order, _ = _paid_by_vnpay(env)
    refund_id = _send(env, order, PRICE, Gateway(lose=LOST))["refund_id"]
    with pytest.raises(AppServiceError) as exc:
        _settle_by_hand(env, refund_id, "REFUNDED")
    assert _code(exc) == (409, "REFUND_STILL_SENDING")
    _make_old(env)
    with pytest.raises(AppServiceError) as exc:
        _settle_by_hand(env, refund_id, "NOT_REFUNDED", None)
    assert _code(exc) == (422, "REFUND_EVIDENCE_REQUIRED")
    assert _settle_by_hand(env, refund_id, "NOT_REFUNDED")["status"] == "FAILED"
    assert _order(env, order)["payment_status"] == "PAID"

    second = _send(env, order, PRICE, Gateway(lose=LOST), key="refund_key_2")["refund_id"]
    _make_old(env)
    results = _together(*[lambda: _settle_by_hand(env, second, "REFUNDED")] * 2)
    assert results.count("REFUND_STATE_INVALID") == 1
    assert (_order(env, order)["refunded"], _order(env, order)["payment_status"]) == (PRICE, "REFUNDED")
    # A gateway answer that arrives after that changes nothing.
    refund_service._store_answer(env.settings, second, None, "REFUNDED", "late")
    assert _order(env, order)["refunded"] == PRICE


def test_an_unsent_request_can_be_dropped_when_the_gateway_is_not_set_up(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order, _ = _paid_by_vnpay(env)
    env.settings = replace(env.settings, vnpay_enabled=False)
    gateway = Gateway()
    saved = _send(env, order, PRICE, gateway)
    assert (saved["status"], saved["provider_configured"], gateway.requests) == ("APPROVED_PENDING_PROVIDER", False, [])
    with pytest.raises(AppServiceError) as exc:
        _settle_by_hand(env, saved["refund_id"], "REFUNDED")
    assert _code(exc) == (409, "REFUND_STATE_INVALID")
    assert _settle_by_hand(env, saved["refund_id"], "NOT_REFUNDED", None)["status"] == "FAILED"
    assert _order(env, order)["payment_status"] == "PAID"


def test_money_that_came_by_bank_transfer_never_goes_through_vnpay(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _place(env, qty=2)
    _pay(env, order)
    gateway = Gateway()
    saved = _send(env, order, PRICE, gateway)
    assert (saved["refund_channel"], saved["status"]) == ("BANK_TRANSFER_MANUAL", "APPROVED_PENDING_MANUAL_PAYOUT")
    assert _order(env, order)["refunded"] == 0
    for call in (
        lambda: _settle_by_hand(env, saved["refund_id"], "REFUNDED"),
        lambda: check_refund_with_provider(
            settings=env.settings, current_user=_principal(env), refund_public_id=saved["refund_id"],
            http_transport=gateway.transport,
        ),
    ):
        with pytest.raises(AppServiceError) as exc:
            call()
        assert exc.value.status_code == 409
    second = _send(env, order, PRICE, gateway, key="refund_key_2")

    def pay_out(refund_id: str) -> httpx.Response:
        return env.client.post(
            f"/api/v1/commerce/admin/refunds/{refund_id}/confirm-manual-payout",
            headers=_hdr(env.admin_user),
            json={"payout_reference": "FT-CHI-HOAN", "current_password": env.admin_user["password"]},
        )

    assert pay_out(saved["refund_id"]).json()["order_payment_status"] == "REFUND_PENDING"  # one still waits
    assert pay_out(saved["refund_id"]).status_code == 409
    assert pay_out(second["refund_id"]).json()["order_payment_status"] == "REFUNDED"
    assert (_order(env, order)["refunded"], gateway.requests) == (2 * PRICE, [])


def test_each_refund_returns_through_the_payment_that_can_cover_it(commerce_env: CommerceTestEnv) -> None:
    """The order was also paid by bank transfer: neither source can give back more than it brought in."""
    env = commerce_env
    order, _ = _paid_by_vnpay(env)
    with session_scope(env.settings) as s:
        o = s.scalar(select(CommerceOrder))
        assert o is not None
        now = datetime.now(timezone.utc)
        s.add(
            CommerceBankTransferRequest(
                public_id="cbtr_0123456789abcdef", source_namespace=env.source_namespace, order_id=o.id,
                bank_bin="970422", bank_short_name="MB", bank_name="MB Bank", account_number="0", account_name="X",
                qr_sha256="0" * 64, expected_amount_vnd=50_000, received_amount_vnd=50_000, transfer_reference="REF-1",
                status="VERIFIED_PAID", verified_at=now, created_at=now, updated_at=now,
            )
        )
        o.paid_amount_vnd = PRICE + 50_000
        s.commit()
    gateway = Gateway()
    with pytest.raises(AppServiceError) as exc:
        _send(env, order, PRICE + 1, gateway, key="refund_key_0")
    assert _code(exc) == (422, "REFUND_EXCEEDS_ATTEMPT_CAP")
    assert _send(env, order, PRICE, gateway)["refund_channel"] == "VNPAY"
    rest = _send(env, order, 50_000, gateway, key="refund_key_2")
    assert (rest["refund_channel"], rest["status"]) == ("BANK_TRANSFER_MANUAL", "APPROVED_PENDING_MANUAL_PAYOUT")
    assert (len(gateway.requests), _order(env, order)["refunded"]) == (1, PRICE)


def test_every_refund_step_needs_permission_password_and_branch(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order, _ = _paid_by_vnpay(env)
    refund_id = _send(env, order, PRICE, Gateway(lose=LOST))["refund_id"]
    _make_old(env)
    base = f"/api/v1/commerce/admin/refunds/{refund_id}"
    settle = {"outcome": "REFUNDED", "evidence_reference": "VNP-1", "note_vi": "Đối chiếu"}
    calls = {
        f"/api/v1/commerce/admin/orders/{order['order_id']}/refunds": {
            "amount_vnd": 1, "reason_vi": "Hoàn tiền", "idempotency_key": "refund_key_9",
        },
        f"{base}/send": {},
        f"{base}/reconcile": settle,
    }
    for url, body in calls.items():
        for user in (env.bm_a_user, env.staff_a_user):
            r = env.client.post(url, headers=_hdr(user), json=body | {"current_password": user["password"]})
            assert r.status_code == 403, (url, r.text)
        r = env.client.post(url, headers=_hdr(env.admin_user), json=body | {"current_password": "Wrong!Password1"})
        assert r.status_code == 401, (url, r.text)
    assert env.client.post(f"{base}/check", headers=_hdr(env.staff_a_user)).status_code == 403

    # Someone who may approve refunds, but only for branch A. The order belongs to branch B.
    other_branch = _principal(env, "bm_store_a").model_copy(
        update={"permissions": ["commerce_refunds:approve", "commerce_payments:reconcile"]}
    )
    for call in (
        lambda: reconcile_refund(
            settings=env.settings, current_user=other_branch, refund_public_id=refund_id,
            payload=AdminRefundReconcileRequest(**settle, current_password=env.bm_a_user["password"]),
        ),
        lambda: check_refund_with_provider(settings=env.settings, current_user=other_branch, refund_public_id=refund_id),
        lambda: send_saved_refund(
            settings=env.settings, current_user=other_branch, refund_public_id=refund_id,
            current_password=env.bm_a_user["password"],
        ),
    ):
        with pytest.raises(AppServiceError) as exc:
            call()
        assert exc.value.status_code == 403
    assert _refunds(env)[0].status == "PROVIDER_UNKNOWN"


def test_refund_retries_leave_stock_and_the_return_alone(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order, _ = _paid_by_vnpay(env)
    assert _cancel(env, order).status_code == 200
    [ret] = _returns(env, order)
    assert ret["refund_count"] == 0
    assert _qc(env, ret).json()["approved_refund_vnd"] == PRICE

    def goods() -> tuple[Any, ...]:
        with session_scope(env.settings) as s:
            sales = s.scalar(text("SELECT count(*) FROM sales_orders"))
            return _stock(env), s.scalar(select(func.count(StockLedgerEntry.id))), sales

    before = goods()
    ret_id = ret["return_request_id"]
    refund_id = _send(env, order, PRICE, Gateway(lose=LOST), return_request_public_id=ret_id)["refund_id"]
    _send(env, order, PRICE, Gateway(), return_request_public_id=ret_id)
    [ret] = _returns(env, order)
    assert (ret["refunded_or_pending_vnd"], ret["remaining_refundable_vnd"], ret["refund_count"]) == (PRICE, 0, 1)
    _make_old(env)
    _settle_by_hand(env, refund_id, "REFUNDED")
    assert goods() == before
    assert (_order(env, order)["refunded"], _order(env, order)["order_status"]) == (PRICE, "CANCELLED")
    # Through the web address too: nothing is left to refund for this request.
    assert _refund(env, order, 1, ret_id=ret_id).status_code == 409


def test_0067_keeps_unknown_refunds_through_a_rollback(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order, _ = _paid_by_vnpay(env, qty=2)
    _send(env, order, 20_000, Gateway("00", "05"), key="refund_key_1")
    _send(env, order, 30_000, Gateway(lose=LOST), key="refund_key_2")

    def states() -> list[tuple[str, int]]:
        with session_scope(env.settings) as s:
            return [(st, int(a)) for st, a in s.execute(text("SELECT status, amount_vnd FROM commerce_refunds ORDER BY id"))]

    before = states()
    assert before == [("PROVIDER_PROCESSING", 20_000), ("PROVIDER_UNKNOWN", 30_000)]
    with env.engine.connect() as conn:
        cfg = _make_alembic_config(conn, env.schema_name, env.engine.url.render_as_string(hide_password=False))
        conn.execute(text(f'SET search_path TO "{env.schema_name}"'))
        command.downgrade(cfg, "20270102_0066")
        conn.commit()
        assert states() == [("PROVIDER_PROCESSING", 20_000), ("PROVIDER_PROCESSING", 30_000)]
        conn.execute(text(f'SET search_path TO "{env.schema_name}"'))
        command.upgrade(cfg, "head")
        conn.commit()
    assert states() == before


def test_the_report_lists_refunds_that_need_a_person(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    script = runpy.run_path(str(Path(__file__).resolve().parents[4] / "scripts" / "list_commerce_reconciliation.py"))

    def found() -> set[str]:
        with session_scope(env.settings) as s:
            return {k for k, v in script["collect"](s, source_namespace=env.source_namespace).items() if v and "refund" in k}

    order, _ = _paid_by_vnpay(env, qty=2)
    assert found() == set()
    _send(env, order, 20_000, Gateway(lose=LOST))
    _make_old(env)
    assert found() == {"refund_result_unknown"}
    _settle_by_hand(env, _refunds(env)[0].public_id, "REFUNDED")
    assert found() == set()
    with session_scope(env.settings) as s:
        s.execute(text("UPDATE commerce_orders SET refunded_amount_vnd = 5000"))
        s.commit()
    assert found() == {"refunded_total_differs_from_refunds"}
    _send(env, order, 20_000, Gateway(), key="refund_key_2")
    with session_scope(env.settings) as s:
        s.execute(text("UPDATE commerce_orders SET refunded_amount_vnd = 30000, paid_amount_vnd = 30000"))
        s.commit()
    assert found() == {
        "refunds_exceed_money_received", "possible_duplicate_refunds", "refunded_total_differs_from_refunds",
    }
