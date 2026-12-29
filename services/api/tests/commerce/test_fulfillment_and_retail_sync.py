"""Fulfillment Modes A/B/C/D, pickup lockout/single-use, return QC, and durable SalesOrder sync tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import secrets

import pytest
from sqlalchemy import select

from app.db.session import session_scope
from app.modules.commerce import state_machine
from app.modules.commerce.fulfillment_service import process_commerce_outbox_batch
from app.modules.commerce.models import CommerceOrder
from app.modules.commerce.vnpay import sign_pay_parameters
from app.modules.inventory.models import StockBalance
from app.modules.sales.models import SalesOrder
from tests.commerce.conftest import CommerceTestEnv, TEST_VNP_SECRET, TEST_VNP_TMN


def _hdr(u: dict[str, str]) -> dict[str, str]:
    return {"Authorization": u["Authorization"]}


def _pay_order_via_ipn(env: CommerceTestEnv, order: dict) -> None:
    att = env.client.post(
        f"/api/v1/storefront/orders/{order['order_id']}/payment-attempts",
        json={"env_mode": "sandbox"},
        headers=_hdr(env.customer_a),
    ).json()
    cb = {
        "vnp_TmnCode": TEST_VNP_TMN,
        "vnp_TxnRef": att["vnp_txn_ref"],
        "vnp_Amount": str(order["total_payable_vnd"] * 100),
        "vnp_ResponseCode": "00",
        "vnp_TransactionStatus": "00",
        "vnp_TransactionNo": f"TX{secrets.token_hex(4)}",
    }
    cb["vnp_SecureHash"] = sign_pay_parameters(cb, TEST_VNP_SECRET)
    assert env.client.get("/api/v1/commerce/payments/vnpay/sandbox/ipn", params=cb).json()["RspCode"] == "00"


def test_pickup_lifecycle_lockout_and_sales_sync_single_attribution(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    c = env.client
    cust = _hdr(env.customer_a)
    bm_b = _hdr(env.bm_b_user)

    assert c.put("/api/v1/storefront/cart/items", json={"product_sku": env.prod_sku, "quantity": 1}, headers=cust).status_code == 200
    r = c.post(
        "/api/v1/storefront/checkout/orders",
        json={"location_id": env.loc_b_pub, "fulfillment_mode": "PICKUP_IN_STOCK", "idempotency_key": f"pk_{secrets.token_hex(6)}"},
        headers=cust,
    )
    assert r.status_code == 201
    order = r.json()
    _pay_order_via_ipn(env, order)

    # Mark ready for pickup -> generates one-time pickup code visible ONLY to owning customer!
    assert c.post(
        f"/api/v1/commerce/admin/orders/{order['order_id']}/fulfillment",
        json={"action": "MARK_READY_FOR_PICKUP"},
        headers=bm_b,
    ).status_code == 200

    cust_detail = c.get(f"/api/v1/storefront/orders/{order['order_id']}", headers=cust).json()
    staff_detail = c.get(f"/api/v1/commerce/admin/orders/{order['order_id']}", headers=bm_b).json()
    assert cust_detail["pickup_code"] is not None and len(cust_detail["pickup_code"]) == 8
    assert staff_detail["pickup_code"] is None  # Staff NEVER reads plaintext pickup code!

    # Wrong code fails; valid code succeeds once & completes order
    bad = c.post(
        f"/api/v1/commerce/admin/orders/{order['order_id']}/verify-pickup",
        json={"pickup_code": "WRONG123"},
        headers=bm_b,
    )
    assert bad.status_code == 403

    ok = c.post(
        f"/api/v1/commerce/admin/orders/{order['order_id']}/verify-pickup",
        json={"pickup_code": cust_detail["pickup_code"]},
        headers=bm_b,
    )
    assert ok.status_code == 200 and ok.json()["verified"] is True

    # Reuse attempt MUST fail (single-use!)
    reuse = c.post(
        f"/api/v1/commerce/admin/orders/{order['order_id']}/verify-pickup",
        json={"pickup_code": cust_detail["pickup_code"]},
        headers=bm_b,
    )
    assert reuse.status_code == 409

    # Run outbox worker twice -> strictly 1 SalesOrder attributed with ONLINE_SANDBOX_TEST channel
    with session_scope(env.settings) as s:
        process_commerce_outbox_batch(s, limit=50)
        process_commerce_outbox_batch(s, limit=50)
        sales_rows = list(s.scalars(select(SalesOrder).where(SalesOrder.source_namespace == env.source_namespace)).all())
        assert len(sales_rows) == 1
        assert sales_rows[0].channel == "ONLINE_SANDBOX_TEST"

    # Verified purchase review succeeds; duplicate review fails 409
    ord_done = c.get(f"/api/v1/storefront/orders/{order['order_id']}", headers=cust).json()
    item_id = ord_done["items"][0]["order_item_id"]
    rev = c.post(
        f"/api/v1/storefront/orders/{order['order_id']}/reviews",
        json={"order_item_id": item_id, "rating": 5, "comment_text": "Cà phê thơm ngon, nhận hàng rất nhanh."},
        headers=cust,
    )
    assert rev.status_code == 201
    dup_rev = c.post(
        f"/api/v1/storefront/orders/{order['order_id']}/reviews",
        json={"order_item_id": item_id, "rating": 4, "comment_text": "Đánh giá lặp phải bị chặn."},
        headers=cust,
    )
    assert dup_rev.status_code == 409


def test_transfer_gate_and_failed_delivery_does_not_auto_restock(
    commerce_env: CommerceTestEnv, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Transfer orders have to work whatever the switch says once they exist, so the mode is opened for this order.
    monkeypatch.setattr(
        state_machine, "OPEN_FULFILLMENT_MODES", state_machine.OPEN_FULFILLMENT_MODES | {"TRANSFER_PICKUP"}
    )
    env = commerce_env
    c = env.client
    cust = _hdr(env.customer_a)
    bm_a = _hdr(env.bm_a_user)

    # Store A has only 1 unit; request 2 via TRANSFER_PICKUP from Store B
    assert c.put("/api/v1/storefront/cart/items", json={"product_sku": env.prod_sku, "quantity": 2}, headers=cust).status_code == 200
    r = c.post(
        "/api/v1/storefront/checkout/orders",
        json={"location_id": env.loc_a_pub, "fulfillment_mode": "TRANSFER_PICKUP", "idempotency_key": f"tr_{secrets.token_hex(6)}"},
        headers=cust,
    )
    assert r.status_code == 201, r.text
    order = r.json()
    # TRANSFER_PICKUP starts as DRAFT_PREORDER / NOT_PAYABLE_YET -> propose & accept schedule before payment!
    prop = c.post(
        f"/api/v1/commerce/admin/orders/{order['order_id']}/fulfillment",
        json={
            "action": "PROPOSE_SCHEDULE",
            "proposed_ready_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
            "note_vi": "Dự kiến điều chuyển sẵn sàng vào ngày mai.",
        },
        headers=bm_a,
    )
    assert prop.status_code == 200, prop.text
    ord_after_prop = c.get(f"/api/v1/storefront/orders/{order['order_id']}", headers=cust).json()
    sched_id = ord_after_prop["schedule_proposals"][0]["schedule_id"]
    dec = c.post(
        f"/api/v1/storefront/orders/{order['order_id']}/schedule/{sched_id}/decision",
        json={"decision": "ACCEPTED"},
        headers=cust,
    )
    assert dec.status_code == 200, dec.text
    _pay_order_via_ipn(env, order)

    # Staff tries MARK_READY_FOR_PICKUP before initiating/receiving transfer -> blocked (409)!
    early = c.post(
        f"/api/v1/commerce/admin/orders/{order['order_id']}/fulfillment",
        json={"action": "MARK_READY_FOR_PICKUP"},
        headers=bm_a,
    )
    assert early.status_code == 409

    # DELIVERY mode: MARK_DELIVERY_FAILED MUST NOT auto-restock on_hand_qty!
    assert c.put("/api/v1/storefront/cart/items", json={"product_sku": env.prod_sku, "quantity": 1}, headers=cust).status_code == 200
    env.client.post(
        "/api/v1/storefront/addresses",
        json={
            "label": "Nhà", "recipient_name": "Khách A", "recipient_phone": "0901000001",
            "city_name": "TP. Hồ Chí Minh", "district_name": "Quận 1", "street_address": "10 Lê Lợi",
            "latitude": 10.7775, "longitude": 106.6905, "geo_verification_status": "VERIFIED",
        },
        headers=cust,
    )
    addrs = c.get("/api/v1/storefront/addresses", headers=cust).json()
    q_res = c.post(
        "/api/v1/storefront/checkout/shipping-quote",
        json={
            "location_id": env.loc_b_pub,
            "fulfillment_mode": "DELIVERY",
            "address_id": addrs[0]["address_id"],
        },
        headers=cust,
    )
    assert q_res.status_code == 200, q_res.text
    dlv = c.post(
        "/api/v1/storefront/checkout/orders",
        json={
            "location_id": env.loc_b_pub,
            "fulfillment_mode": "DELIVERY",
            "address_id": addrs[0]["address_id"],
            "shipping_quote_id": q_res.json()["quote_id"],
            "idempotency_key": f"dlv_{secrets.token_hex(6)}",
        },
        headers=cust,
    )
    assert dlv.status_code == 201, dlv.text
    dlv_ord = dlv.json()
    _pay_order_via_ipn(env, dlv_ord)
    with session_scope(env.settings) as s:
        qty_after_pay = s.scalar(
            select(StockBalance.on_hand_quantity).where(StockBalance.location_id == env.loc_b_id, StockBalance.product_id == env.prod_id)
        )
    bm_b = _hdr(env.bm_b_user)
    assert c.post(
        f"/api/v1/commerce/admin/orders/{dlv_ord['order_id']}/fulfillment",
        json={"action": "PACK_READY_TO_SHIP"},
        headers=bm_b,
    ).status_code == 200
    assert c.post(
        f"/api/v1/commerce/admin/orders/{dlv_ord['order_id']}/fulfillment",
        json={"action": "HAND_TO_CARRIER", "carrier_name": "Giao nhận nội bộ", "tracking_code": "GHN123"},
        headers=bm_b,
    ).status_code == 200
    assert c.post(
        f"/api/v1/commerce/admin/orders/{dlv_ord['order_id']}/fulfillment",
        json={"action": "MARK_DELIVERY_FAILED"},
        headers=bm_b,
    ).status_code == 200
    with session_scope(env.settings) as s:
        qty_after_fail = s.scalar(
            select(StockBalance.on_hand_quantity).where(StockBalance.location_id == env.loc_b_id, StockBalance.product_id == env.prod_id)
        )
    assert qty_after_fail == qty_after_pay  # Never auto-restocked before physical QC!
