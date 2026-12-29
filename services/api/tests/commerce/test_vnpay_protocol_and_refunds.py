"""VNPAY v2.1.0 protocol, IPN integrity, read-only return-status, QueryDr & step-up refund tests."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import secrets
from urllib.parse import parse_qsl, quote_plus, urlencode, urlparse

import httpx
from sqlalchemy import select

from app.db.session import session_scope
from app.modules.commerce.models import (
    CommerceOrder,
    CommercePaymentAttempt,
    CommerceReconciliationException,
)
from app.modules.commerce.payment_service import execute_querydr_for_attempt
from app.modules.commerce.refund_service import execute_commerce_refund
from app.modules.commerce.vnpay import compute_hmac_sha512, resolve_vnpay_config, sign_pay_parameters
from app.modules.auth.schemas import AuthUserPublic, get_permissions_for_role
from tests.commerce.conftest import CommerceTestEnv, TEST_VNP_SECRET, TEST_VNP_TMN


def _hdr(user_dict: dict[str, str]) -> dict[str, str]:
    return {"Authorization": user_dict["Authorization"]}


def _sign_ipn_params(params: dict[str, str], secret: str = TEST_VNP_SECRET) -> dict[str, str]:
    out = dict(params)
    out["vnp_SecureHash"] = sign_pay_parameters(out, secret)
    return out


def _place_in_stock_order_and_attempt(env: CommerceTestEnv, *, loc_pub: str, qty: int = 1) -> tuple[dict, dict]:
    c = env.client
    cust = _hdr(env.customer_a)
    assert c.put("/api/v1/storefront/cart/items", json={"product_sku": env.prod_sku, "quantity": qty}, headers=cust).status_code == 200
    r = c.post(
        "/api/v1/storefront/checkout/orders",
        json={
            "location_id": loc_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "idempotency_key": f"idemp_{secrets.token_hex(6)}",
        },
        headers=cust,
    )
    assert r.status_code == 201, r.text
    order = r.json()
    att_r = c.post(
        f"/api/v1/storefront/orders/{order['order_id']}/payment-attempts",
        json={"env_mode": "sandbox"},
        headers=cust,
    )
    assert att_r.status_code == 201, att_r.text
    return order, att_r.json()


def test_vnpay_return_status_is_readonly_and_ipn_validates_sig_amount_replay(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    c = env.client
    order, att = _place_in_stock_order_and_attempt(env, loc_pub=env.loc_a_pub, qty=1)

    # Verify payment_url canonical signing matches VNPAY v2.1.0 quote_plus rule
    parsed = urlparse(att["payment_url"])
    pairs = dict(parse_qsl(parsed.query))
    assert pairs["vnp_Amount"] == str(order["total_payable_vnd"] * 100)
    assert pairs["vnp_TmnCode"] == TEST_VNP_TMN
    re_sig = sign_pay_parameters(pairs, TEST_VNP_SECRET)
    assert pairs["vnp_SecureHash"] == re_sig

    base_cb = {
        "vnp_TmnCode": TEST_VNP_TMN,
        "vnp_TxnRef": att["vnp_txn_ref"],
        "vnp_Amount": str(order["total_payable_vnd"] * 100),
        "vnp_ResponseCode": "00",
        "vnp_TransactionStatus": "00",
        "vnp_TransactionNo": "14999001",
        "vnp_BankCode": "NCB",
        "vnp_PayDate": "20261215120000",
    }

    # 1. Browser return-status MUST NEVER mark order PAID even with valid signature!
    signed_ret = _sign_ipn_params(base_cb)
    ret_r = c.get("/api/v1/storefront/payments/vnpay/return-status", params=signed_ret)
    assert ret_r.status_code == 200
    assert ret_r.json()["signature_valid"] is True
    assert ret_r.json()["confirmed_paid"] is False
    ord_check = c.get(f"/api/v1/storefront/orders/{order['order_id']}", headers=_hdr(env.customer_a)).json()
    assert ord_check["payment_status"] != "PAID"

    # 2. Tampered signature -> RspCode 97
    bad_sig = dict(signed_ret)
    bad_sig["vnp_SecureHash"] = "0" * 128
    r97 = c.get("/api/v1/commerce/payments/vnpay/sandbox/ipn", params=bad_sig)
    assert r97.status_code == 200 and r97.json()["RspCode"] == "97"

    # 3. Tampered amount (validly signed with wrong amount) -> RspCode 04 + exception logged
    bad_amt = _sign_ipn_params({**base_cb, "vnp_Amount": str(1000 * 100)})
    r04 = c.get("/api/v1/commerce/payments/vnpay/sandbox/ipn", params=bad_amt)
    assert r04.status_code == 200 and r04.json()["RspCode"] == "04"

    # 4. Valid IPN -> RspCode 00 and order becomes PAID/CONFIRMED
    r00 = c.get("/api/v1/commerce/payments/vnpay/sandbox/ipn", params=signed_ret)
    assert r00.status_code == 200 and r00.json()["RspCode"] == "00"
    ord_paid = c.get(f"/api/v1/storefront/orders/{order['order_id']}", headers=_hdr(env.customer_a)).json()
    assert ord_paid["payment_status"] == "PAID"
    assert ord_paid["order_status"] == "CONFIRMED"

    # 5. Replay same valid IPN -> RspCode 02 (idempotent, never double-books!)
    r02 = c.get("/api/v1/commerce/payments/vnpay/sandbox/ipn", params=signed_ret)
    assert r02.status_code == 200 and r02.json()["RspCode"] == "02"


def test_querydr_checks_transaction_status_separately_and_refund_stepup_cap(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order, att = _place_in_stock_order_and_attempt(env, loc_pub=env.loc_b_pub, qty=1)
    cfg = resolve_vnpay_config(env.settings, "sandbox")

    # QueryDr API ResponseCode='00' BUT TransactionStatus='02' (failed!) -> MUST stay unpaid!
    def _mock_unpaid_querydr(req: httpx.Request) -> httpx.Response:
        fields = {
            "vnp_ResponseId": "RESP1",
            "vnp_Command": "querydr",
            "vnp_ResponseCode": "00",
            "vnp_Message": "Success",
            "vnp_TmnCode": TEST_VNP_TMN,
            "vnp_TxnRef": att["vnp_txn_ref"],
            "vnp_Amount": str(order["total_payable_vnd"] * 100),
            "vnp_BankCode": "NCB",
            "vnp_PayDate": "20261215120000",
            "vnp_TransactionNo": "15000001",
            "vnp_TransactionType": "01",
            "vnp_TransactionStatus": "02",
            "vnp_OrderInfo": "Order",
            "vnp_PromotionCode": "",
            "vnp_PromotionAmount": "",
        }
        sig_data = "|".join([
            fields["vnp_ResponseId"], fields["vnp_Command"], fields["vnp_ResponseCode"], fields["vnp_Message"],
            fields["vnp_TmnCode"], fields["vnp_TxnRef"], fields["vnp_Amount"], fields["vnp_BankCode"],
            fields["vnp_PayDate"], fields["vnp_TransactionNo"], fields["vnp_TransactionType"],
            fields["vnp_TransactionStatus"], fields["vnp_OrderInfo"], fields["vnp_PromotionCode"],
            fields["vnp_PromotionAmount"],
        ])
        fields["vnp_SecureHash"] = compute_hmac_sha512(sig_data, cfg.hash_secret)
        return httpx.Response(200, json=fields)

    with session_scope(env.settings) as s:
        res = execute_querydr_for_attempt(
            s, settings=env.settings, attempt_public_id=att["attempt_id"], env_mode="sandbox",
            http_transport=httpx.MockTransport(_mock_unpaid_querydr),
        )
        assert res["api_response_code"] == "00"
        assert res["transaction_status"] == "02"
        assert res["payment_confirmed"] is False

    # Now confirm paid via IPN, then test refund step-up wrong pw, over-cap, and valid partial refund + 94 retry
    paid_cb = _sign_ipn_params({
        "vnp_TmnCode": TEST_VNP_TMN,
        "vnp_TxnRef": att["vnp_txn_ref"],
        "vnp_Amount": str(order["total_payable_vnd"] * 100),
        "vnp_ResponseCode": "00",
        "vnp_TransactionStatus": "00",
        "vnp_TransactionNo": "15000009",
        "vnp_BankCode": "NCB",
        "vnp_PayDate": "20261215120500",
    })
    assert env.client.get("/api/v1/commerce/payments/vnpay/sandbox/ipn", params=paid_cb).json()["RspCode"] == "00"

    # Branch manager CANNOT approve refund (403)
    bm_rf = env.client.post(
        f"/api/v1/commerce/admin/orders/{order['order_id']}/refunds",
        json={
            "amount_vnd": 10000,
            "reason_vi": "Hoàn thử nghiệm",
            "idempotency_key": f"rfbm_{secrets.token_hex(6)}",
            "current_password": env.bm_b_user["password"],
        },
        headers=_hdr(env.bm_b_user),
    )
    assert bm_rf.status_code == 403

    # Owner with wrong password fails step-up
    bad_pw = env.client.post(
        f"/api/v1/commerce/admin/orders/{order['order_id']}/refunds",
        json={
            "amount_vnd": 10000,
            "reason_vi": "Hoàn thử nghiệm",
            "idempotency_key": f"rfbad_{secrets.token_hex(6)}",
            "current_password": "WrongPassword!999",
        },
        headers=_hdr(env.admin_user),
    )
    assert bad_pw.status_code in (401, 403)

    # Owner over-cap refund fails 422
    over_cap = env.client.post(
        f"/api/v1/commerce/admin/orders/{order['order_id']}/refunds",
        json={
            "amount_vnd": order["total_payable_vnd"] + 5000,
            "reason_vi": "Vượt số tiền đã thu",
            "idempotency_key": f"rfovr_{secrets.token_hex(6)}",
            "current_password": env.admin_user["password"],
        },
        headers=_hdr(env.admin_user),
    )
    assert over_cap.status_code == 422

    # Provider returns 94 (in progress/duplicate) -> PROVIDER_PROCESSING (never blind retry/double-refund)
    def _mock_refund_94(req: httpx.Request) -> httpx.Response:
        body = {
            "vnp_ResponseId": "RFR1",
            "vnp_Command": "refund",
            "vnp_TmnCode": TEST_VNP_TMN,
            "vnp_TxnRef": att["vnp_txn_ref"],
            "vnp_Amount": str(20000 * 100),
            "vnp_OrderInfo": "Hoan mot phan",
            "vnp_ResponseCode": "94",
            "vnp_Message": "Duplicate",
            "vnp_BankCode": "NCB",
            "vnp_PayDate": "20261215121000",
            "vnp_TransactionNo": "15000009",
            "vnp_TransactionType": "03",
            "vnp_TransactionStatus": "05",
        }
        sig_data = "|".join([
            body["vnp_ResponseId"], body["vnp_Command"], body["vnp_ResponseCode"], body["vnp_Message"],
            body["vnp_TmnCode"], body["vnp_TxnRef"], body["vnp_Amount"], body["vnp_BankCode"],
            body["vnp_PayDate"], body["vnp_TransactionNo"], body["vnp_TransactionType"],
            body["vnp_TransactionStatus"], body["vnp_OrderInfo"],
        ])
        body["vnp_SecureHash"] = compute_hmac_sha512(sig_data, cfg.hash_secret)
        return httpx.Response(200, json=body)

    from app.modules.auth.models import AuthUser
    from app.modules.auth.service import build_auth_user_public
    with session_scope(env.settings) as s:
        u = s.scalar(select(AuthUser).where(AuthUser.username == "owner_com"))
        assert u is not None
        principal = build_auth_user_public(s, u, source_namespace=env.source_namespace)
        rf = execute_commerce_refund(
            settings=env.settings, current_user=principal, order_public_id=order["order_id"],
            amount_vnd=20000, reason_vi="Hoan mot phan", idempotency_key="rf_idemp_94_test",
            current_password=env.admin_user["password"], env_mode="sandbox",
            http_transport=httpx.MockTransport(_mock_refund_94),
        )
        assert rf["status"] == "PROVIDER_PROCESSING"
        rf_replay = execute_commerce_refund(
            settings=env.settings, current_user=principal, order_public_id=order["order_id"],
            amount_vnd=20000, reason_vi="Hoan mot phan", idempotency_key="rf_idemp_94_test",
            current_password=env.admin_user["password"], env_mode="sandbox",
            http_transport=httpx.MockTransport(_mock_refund_94),
        )
        assert rf_replay["idempotent_replay"] is True
