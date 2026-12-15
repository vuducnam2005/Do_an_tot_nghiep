"""Concurrency & late-IPN reservation invariants (last unit race, zero negative stock)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import secrets

from sqlalchemy import select

from app.db.session import session_scope
from app.modules.commerce.models import (
    CommerceOrder,
    CommerceReconciliationException,
    CommerceStockReservation,
)
from app.modules.commerce.reservation_service import expire_overdue_reservations_in_tx
from app.modules.commerce.vnpay import sign_pay_parameters
from app.modules.inventory.models import StockBalance
from tests.commerce.conftest import CommerceTestEnv, TEST_VNP_SECRET, TEST_VNP_TMN


def test_last_unit_reservation_blocks_second_customer_and_late_ipn_records_exception(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    c = env.client
    cust_a = {"Authorization": env.customer_a["Authorization"]}
    cust_b = {"Authorization": env.customer_b["Authorization"]}

    # Both customers add SKU (Store A has ONLY 1 unit!)
    assert c.put("/api/v1/storefront/cart/items", json={"product_sku": env.prod_sku, "quantity": 1}, headers=cust_a).status_code == 200
    assert c.put("/api/v1/storefront/cart/items", json={"product_sku": env.prod_sku, "quantity": 1}, headers=cust_b).status_code == 200

    # Customer A reserves the last unit -> 201
    r_a = c.post(
        "/api/v1/storefront/checkout/orders",
        json={"location_id": env.loc_a_pub, "fulfillment_mode": "PICKUP_IN_STOCK", "idempotency_key": f"a_{secrets.token_hex(6)}"},
        headers=cust_a,
    )
    assert r_a.status_code == 201, r_a.text
    order_a = r_a.json()

    # Customer B attempts to buy the last unit at Store A -> BLOCKED (409)!
    r_b = c.post(
        "/api/v1/storefront/checkout/orders",
        json={"location_id": env.loc_a_pub, "fulfillment_mode": "PICKUP_IN_STOCK", "idempotency_key": f"b_{secrets.token_hex(6)}"},
        headers=cust_b,
    )
    assert r_b.status_code == 409, r_b.text

    # Customer A creates payment attempt before expiry
    att_a = c.post(
        f"/api/v1/storefront/orders/{order_a['order_id']}/payment-attempts",
        json={"env_mode": "sandbox"},
        headers=cust_a,
    ).json()

    # Simulate reservation expiring & worker releasing stock -> Customer B grabs and pays for the unit!
    with session_scope(env.settings) as s:
        past = datetime.now(timezone.utc) - timedelta(minutes=5)
        ord_a_row = s.scalar(select(CommerceOrder).where(CommerceOrder.public_id == order_a["order_id"]))
        assert ord_a_row is not None
        ord_a_row.reservation_expires_at = past
        for res in s.scalars(select(CommerceStockReservation).where(CommerceStockReservation.order_id == ord_a_row.id)):
            res.expires_at = past
        s.commit()
        expired_count = expire_overdue_reservations_in_tx(s)
        s.commit()
        assert expired_count == 1

    # Now Customer B successfully places & pays for the last unit!
    r_b2 = c.post(
        "/api/v1/storefront/checkout/orders",
        json={"location_id": env.loc_a_pub, "fulfillment_mode": "PICKUP_IN_STOCK", "idempotency_key": f"b2_{secrets.token_hex(6)}"},
        headers=cust_b,
    )
    assert r_b2.status_code == 201, r_b2.text
    order_b = r_b2.json()
    att_b = c.post(
        f"/api/v1/storefront/orders/{order_b['order_id']}/payment-attempts",
        json={"env_mode": "sandbox"},
        headers=cust_b,
    ).json()
    cb_b = {
        "vnp_TmnCode": TEST_VNP_TMN,
        "vnp_TxnRef": att_b["vnp_txn_ref"],
        "vnp_Amount": str(order_b["total_payable_vnd"] * 100),
        "vnp_ResponseCode": "00",
        "vnp_TransactionStatus": "00",
        "vnp_TransactionNo": "19000001",
    }
    cb_b["vnp_SecureHash"] = sign_pay_parameters(cb_b, TEST_VNP_SECRET)
    assert c.get("/api/v1/commerce/payments/vnpay/sandbox/ipn", params=cb_b).json()["RspCode"] == "00"

    # Now Customer A's LATE IPN arrives -> MUST NOT oversell stock below 0, MUST open exception!
    cb_a = {
        "vnp_TmnCode": TEST_VNP_TMN,
        "vnp_TxnRef": att_a["vnp_txn_ref"],
        "vnp_Amount": str(order_a["total_payable_vnd"] * 100),
        "vnp_ResponseCode": "00",
        "vnp_TransactionStatus": "00",
        "vnp_TransactionNo": "19000002",
    }
    cb_a["vnp_SecureHash"] = sign_pay_parameters(cb_a, TEST_VNP_SECRET)
    assert c.get("/api/v1/commerce/payments/vnpay/sandbox/ipn", params=cb_a).json()["RspCode"] == "00"

    with session_scope(env.settings) as s:
        bal_a = s.scalar(
            select(StockBalance).where(
                StockBalance.location_id == env.loc_a_id, StockBalance.product_id == env.prod_id
            )
        )
        assert bal_a is not None
        assert bal_a.on_hand_quantity >= 0
        assert bal_a.reserved_quantity >= 0
        exc = s.scalar(
            select(CommerceReconciliationException).where(
                CommerceReconciliationException.source_namespace == env.source_namespace
            )
        )
        assert exc is not None
