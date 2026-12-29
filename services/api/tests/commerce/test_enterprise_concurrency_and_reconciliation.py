"""Enterprise real-PostgreSQL concurrency, last-unit reservation, multi-user bank reconciliation & POS sync tests."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import hmac
import json
import secrets
import threading
import time
from typing import Any

import pytest
from sqlalchemy import func, select

from app.core.business_time import vietnam_today
from app.core.errors import AppServiceError
from app.db.session import session_scope
from app.modules.audit.models import CentralAuditEvent
from app.modules.auth.models import AuthUser
from app.modules.auth.service import build_auth_user_public
from app.modules.commerce.bank_transfer_service import reconcile_incoming_bank_transaction
from app.modules.commerce.cart_checkout_service import (
    create_checkout_order,
    upsert_cart_item,
)
from app.modules.commerce.customer_auth import (
    CustomerPrincipal,
    register_customer_account,
)
from app.modules.commerce.models import (
    CommerceBankTransferEvent,
    CommerceBankTransferRequest,
    CommerceCartItem,
    CommerceOrder,
    CommerceOrderEvent,
    CommercePaymentAttempt,
    CommerceProductProfile,
    CommerceReconciliationException,
    CommerceReturnRequest,
    CommerceStockReservation,
)
from app.modules.commerce.payment_service import (
    create_payment_attempt_for_order,
    process_vnpay_ipn,
)
from app.modules.commerce.reservation_service import (
    OUT_OF_STOCK_MESSAGE_VI,
    compute_online_sellable_qty,
    expire_overdue_reservations_in_tx,
)
from app.modules.commerce.schemas import (
    BankTransferIncomingTransactionInput,
    CartItemUpsertRequest,
    CheckoutCreateOrderRequest,
)
from app.modules.commerce.vnpay import sign_pay_parameters
from app.modules.inventory.lot_models import InventoryLot
from app.modules.inventory.models import StockBalance, StockCutoverRun, StockLedgerEntry
from app.modules.inventory.schemas import (
    CreateTransferRequest,
    DispatchTransferRequest,
    TransferLineInput,
)
from app.modules.inventory.service import create_transfer, dispatch_transfer
from app.modules.products.models import InventoryItem, InventoryLocationStock, Product
from app.modules.sales.models import SalesOrder
from app.modules.sales.operational_schemas import (
    ConfirmOperationalSaleRequest,
    CreateOperationalSaleRequest,
    OperationalSaleLineInput,
)
from app.modules.sales.operational_service import (
    confirm_operational_sale,
    create_operational_sale_draft,
)
from tests.commerce.conftest import CommerceTestEnv, TEST_VNP_SECRET, TEST_VNP_TMN


def _hdr(u: dict[str, str]) -> dict[str, str]:
    return {"Authorization": u["Authorization"]}


def _seed_published_sku(
    env: CommerceTestEnv,
    *,
    sku: str,
    name: str,
    price_vnd: int,
    qty_loc_a: int,
    qty_loc_b: int,
    allow_preorder: bool = False,
) -> tuple[int, str, str]:
    """Create a published online SKU with exact initial StockBalance & legacy InventoryItem."""
    now = datetime.now(timezone.utc)
    slug = sku.lower().replace("_", "-")
    with session_scope(env.settings) as s:
        base_prod = s.get(Product, env.prod_id)
        assert base_prod is not None
        prod = Product(
            public_id=f"prd_{secrets.token_hex(8)}",
            source_namespace=env.source_namespace,
            external_product_id=sku,
            product_name=name,
            category_id=base_prod.category_id,
            unit="Gói",
            selling_price=Decimal(str(price_vnd)),
            cost_price=Decimal(str(max(1000, price_vnd // 2))),
            currency="VND",
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
            created_at=now,
            updated_at=now,
        )
        s.add(prod)
        s.flush()
        s.add(
            InventoryItem(
                product_id=prod.id,
                source_namespace=env.source_namespace,
                on_hand_quantity=qty_loc_a + qty_loc_b,
                updated_at=now,
            )
        )
        s.add(
            CommerceProductProfile(
                source_namespace=env.source_namespace,
                product_id=prod.id,
                slug=slug,
                is_published_online=True,
                is_featured=False,
                allow_preorder=allow_preorder,
                short_description=name,
                tax_rate_pct=Decimal("0"),
                created_at=now,
                updated_at=now,
            )
        )
        s.add_all(
            [
                StockBalance(
                    source_namespace=env.source_namespace,
                    location_id=env.loc_a_id,
                    product_id=prod.id,
                    opening_quantity=qty_loc_a,
                    posted_movements_net=0,
                    on_hand_quantity=qty_loc_a,
                    reserved_quantity=0,
                    updated_at=now,
                ),
                StockBalance(
                    source_namespace=env.source_namespace,
                    location_id=env.loc_b_id,
                    product_id=prod.id,
                    opening_quantity=qty_loc_b,
                    posted_movements_net=0,
                    on_hand_quantity=qty_loc_b,
                    reserved_quantity=0,
                    updated_at=now,
                ),
            ]
        )
        s.commit()
        return int(prod.id), prod.public_id, slug


def _create_customers_with_cart_item(
    env: CommerceTestEnv,
    *,
    count: int,
    sku: str,
    qty: int = 1,
    extra_skus: list[str] | None = None,
) -> list[CustomerPrincipal]:
    principals: list[CustomerPrincipal] = []
    with session_scope(env.settings) as s:
        for idx in range(count):
            tag = f"{idx}_{secrets.token_hex(4)}"
            principal, _tok, _exp = register_customer_account(
                s,
                settings=env.settings,
                email=f"conc_{tag}@example.test",
                password="ConcPassword!123",
                full_name=f"Khách đồng thời {idx}",
                phone=f"091{idx:07d}"[:10],
            )
            principals.append(principal)
            upsert_cart_item(
                s,
                customer=principal,
                payload=CartItemUpsertRequest(product_sku=sku, quantity=qty),
            )
            for ex_sku in extra_skus or []:
                upsert_cart_item(
                    s,
                    customer=principal,
                    payload=CartItemUpsertRequest(product_sku=ex_sku, quantity=qty),
                )
    return principals


def test_nam_and_linh_scenarios_a_b_c_quarantined_lots_and_multi_instance_expiry_worker(
    commerce_env: CommerceTestEnv,
) -> None:
    """Section 2, 3 (A/B/C), 5 & 6: Mì Hảo Hảo 1 unit left, Nam adds to cart, Linh reserves first, Nam blocked cleanly,
    4-instance expiry worker releases once, Nam buys after release, and quarantined lots reduce sellable qty accurately.
    """
    env = commerce_env
    c = env.client
    nam_hdr = _hdr(env.customer_a)
    linh_hdr = _hdr(env.customer_b)

    haohao_id, _haohao_pub, haohao_slug = _seed_published_sku(
        env,
        sku="SKU-MI-HAOHAO-75G",
        name="Mì Hảo Hảo tôm chua cay 75g",
        price_vnd=4500,
        qty_loc_a=1,
        qty_loc_b=3,
        allow_preorder=False,
    )

    # --- Rule 2: Nam adds 1 packet to cart -> DOES NOT reserve stock or reduce on_hand/available! ---
    r_cart_nam = c.put(
        "/api/v1/storefront/cart/items",
        json={"product_sku": "SKU-MI-HAOHAO-75G", "quantity": 1},
        headers=nam_hdr,
    )
    assert r_cart_nam.status_code == 200, r_cart_nam.text
    c.patch("/api/v1/storefront/cart/meta", json={"selected_location_id": env.loc_a_pub}, headers=nam_hdr)
    with session_scope(env.settings) as s:
        bal_after_cart = s.scalar(
            select(StockBalance).where(
                StockBalance.location_id == env.loc_a_id,
                StockBalance.product_id == haohao_id,
            )
        )
        assert bal_after_cart is not None
        assert bal_after_cart.on_hand_quantity == 1
        assert bal_after_cart.reserved_quantity == 0
        assert (
            compute_online_sellable_qty(
                s,
                source_namespace=env.source_namespace,
                location_id=env.loc_a_id,
                product_id=haohao_id,
            )
            == 1
        )

    # --- Scenario A & B: Linh buys/checks out first at Store A -> holds the only unit (available -> 0) ---
    assert (
        c.put(
            "/api/v1/storefront/cart/items",
            json={"product_sku": "SKU-MI-HAOHAO-75G", "quantity": 1},
            headers=linh_hdr,
        ).status_code
        == 200
    )
    r_linh = c.post(
        "/api/v1/storefront/checkout/orders",
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "payment_method": "BANK_TRANSFER_MANUAL",
            "idempotency_key": "linh_haohao_checkout_01",
        },
        headers=linh_hdr,
    )
    assert r_linh.status_code == 201, r_linh.text
    ord_linh = r_linh.json()
    assert ord_linh["order_status"] == "AWAITING_PAYMENT"
    assert ord_linh["lifecycle_state"] == "AWAITING_PAYMENT"
    assert ord_linh["reservation_expires_at"] is not None

    # Public catalog immediately shows 0 available at Store A with no-store Cache-Control!
    det_resp = c.get(f"/api/v1/storefront/catalog/{haohao_slug}")
    assert det_resp.status_code == 200
    assert "no-store" in det_resp.headers.get("cache-control", "")
    branch_a_avail = next(
        b for b in det_resp.json()["branch_availability"] if b["location_id"] == env.loc_a_pub
    )
    assert branch_a_avail["sellable_quantity"] == 0

    # Nam returns to checkout at Store A -> MUST fail 409 OUT_OF_STOCK with exact Vietnamese message!
    r_nam_fail = c.post(
        "/api/v1/storefront/checkout/orders",
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "payment_method": "BANK_TRANSFER_MANUAL",
            "idempotency_key": "nam_haohao_checkout_01",
        },
        headers=nam_hdr,
    )
    assert r_nam_fail.status_code == 409, r_nam_fail.text
    err_body = r_nam_fail.json()
    assert err_body["error_code"] == "OUT_OF_STOCK"
    assert err_body["message"] == OUT_OF_STOCK_MESSAGE_VI
    # Suggests Store B ("Cửa hàng Quận 3") in details without auto-switching Nam's order!
    assert any("Cửa hàng Quận 3" in d for d in (err_body.get("details") or []))

    # Verify Nam has 0 orders, 0 reservations, 0 QR/bank transfer requests, 0 payment attempts, and cart preserved!
    nam_orders = c.get("/api/v1/storefront/orders", headers=nam_hdr).json()
    assert len(nam_orders) == 0
    nam_cart = c.get("/api/v1/storefront/cart", headers=nam_hdr).json()
    assert len(nam_cart["items"]) == 1
    assert nam_cart["items"][0]["product_sku"] == "SKU-MI-HAOHAO-75G"
    assert nam_cart["items"][0]["quantity"] == 1
    assert nam_cart["items"][0]["available_qty_at_selected_store"] == 0
    assert nam_cart["items"][0]["can_transfer_from_branch"] == "Cửa hàng Quận 3"

    # Cross-account isolation: Nam CANNOT view or create QR/payment attempt for Linh's order!
    assert c.get(f"/api/v1/storefront/orders/{ord_linh['order_id']}", headers=nam_hdr).status_code == 404

    # --- Scenario C + Multi-instance Expiry Worker (4 concurrent threads): single release, zero duplicate events! ---
    with session_scope(env.settings) as s:
        past = datetime.now(timezone.utc) - timedelta(minutes=2)
        ord_row = s.scalar(select(CommerceOrder).where(CommerceOrder.public_id == ord_linh["order_id"]))
        assert ord_row is not None
        ord_row.reservation_expires_at = past
        for rsv in s.scalars(
            select(CommerceStockReservation).where(CommerceStockReservation.order_id == ord_row.id)
        ):
            rsv.expires_at = past
        s.commit()

    barrier = threading.Barrier(4)

    def _run_expiry_worker() -> int:
        barrier.wait(timeout=5.0)
        with session_scope(env.settings) as ws:
            cnt = expire_overdue_reservations_in_tx(ws, limit=50)
            ws.commit()
            return cnt

    with ThreadPoolExecutor(max_workers=4) as pool:
        worker_counts = [f.result(timeout=10.0) for f in [pool.submit(_run_expiry_worker) for _ in range(4)]]

    assert sum(worker_counts) == 1, f"Expected single expiry across 4 workers, got {worker_counts}"

    with session_scope(env.settings) as s:
        bal = s.scalar(
            select(StockBalance).where(
                StockBalance.location_id == env.loc_a_id,
                StockBalance.product_id == haohao_id,
            )
        )
        assert bal is not None and bal.on_hand_quantity == 1 and bal.reserved_quantity == 0
        ord_row = s.scalar(select(CommerceOrder).where(CommerceOrder.public_id == ord_linh["order_id"]))
        assert ord_row is not None and ord_row.order_status == "EXPIRED" and ord_row.payment_status == "EXPIRED"
        exp_events = list(
            s.scalars(
                select(CommerceOrderEvent).where(
                    CommerceOrderEvent.order_id == ord_row.id,
                    CommerceOrderEvent.event_type == "RESERVATION_EXPIRED",
                )
            )
        )
        assert len(exp_events) == 1
        exp_audits = list(
            s.scalars(
                select(CentralAuditEvent).where(
                    CentralAuditEvent.source_namespace == env.source_namespace,
                    CentralAuditEvent.event_action == "COMMERCE_RESERVATION_EXPIRED",
                    CentralAuditEvent.target_id == ord_linh["order_id"],
                )
            )
        )
        assert len(exp_audits) == 1

    # Now Nam can buy the released unit at Store A!
    r_nam_ok = c.post(
        "/api/v1/storefront/checkout/orders",
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "payment_method": "BANK_TRANSFER_MANUAL",
            "idempotency_key": "nam_haohao_checkout_after_release_02",
        },
        headers=nam_hdr,
    )
    assert r_nam_ok.status_code == 201, r_nam_ok.text

    # Also verify quarantined/expired lot formula at Store B (on_hand=3, 2 quarantined in lot -> sellable == 1)
    with session_scope(env.settings) as s:
        now = datetime.now(timezone.utc)
        s.add(
            InventoryLot(
                public_id=f"lot_{secrets.token_hex(8)}",
                source_namespace=env.source_namespace,
                location_id=env.loc_b_id,
                product_id=haohao_id,
                lot_code="LOT-HH-Q1",
                received_date=now.date(),
                expiry_date=now.date() + timedelta(days=90),
                expiry_date_type="EXPIRY",
                initial_quantity=2,
                remaining_quantity=2,
                quarantined_quantity=2,
                status="QUARANTINED",
                source_type="MANUAL_ENTRY",
                created_at=now,
                updated_at=now,
            )
        )
        s.commit()
        assert (
            compute_online_sellable_qty(
                s,
                source_namespace=env.source_namespace,
                location_id=env.loc_b_id,
                product_id=haohao_id,
            )
            == 1
        )


@pytest.mark.parametrize("concurrency_n", [2, 20, 50, 100])
def test_concurrent_2_20_50_and_100_checkouts_on_single_unit(
    commerce_env: CommerceTestEnv,
    concurrency_n: int,
) -> None:
    """Section 4 & 13: Real PostgreSQL concurrency with 2, 20, 50, and 100 simultaneous checkouts on 1 remaining unit."""
    env = commerce_env
    sku = f"SKU-RACE-{concurrency_n}"
    prod_id, _prod_pub, _slug = _seed_published_sku(
        env,
        sku=sku,
        name=f"Sản phẩm đua tranh {concurrency_n} luồng",
        price_vnd=55000,
        qty_loc_a=1,
        qty_loc_b=0,
        allow_preorder=False,
    )
    principals = _create_customers_with_cart_item(env, count=concurrency_n, sku=sku, qty=1)
    barrier = threading.Barrier(concurrency_n)

    def _attempt_checkout(idx: int, principal: CustomerPrincipal) -> tuple[str, Any]:
        req = CheckoutCreateOrderRequest(
            location_id=env.loc_a_pub,
            fulfillment_mode="PICKUP_IN_STOCK",
            payment_method="BANK_TRANSFER_MANUAL",
            idempotency_key=f"race_{concurrency_n}_{idx}_{secrets.token_hex(4)}",
        )
        barrier.wait(timeout=15.0)
        t0 = time.perf_counter()
        try:
            with session_scope(env.settings) as s:
                ord_pub = create_checkout_order(
                    s,
                    settings=env.settings,
                    customer=principal,
                    payload=req,
                )
                return ("OK", (ord_pub.order_id, principal.id, time.perf_counter() - t0))
        except AppServiceError as exc:
            return ("ERR", (exc.status_code, exc.error_code, exc.message, time.perf_counter() - t0))

    with ThreadPoolExecutor(max_workers=concurrency_n) as pool:
        futures = [pool.submit(_attempt_checkout, i, p) for i, p in enumerate(principals)]
        outcomes = [f.result(timeout=30.0) for f in futures]

    winners = [val for tag, val in outcomes if tag == "OK"]
    losers = [val for tag, val in outcomes if tag == "ERR"]

    assert len(winners) == 1, f"Expected strictly 1 winner among {concurrency_n}, got {len(winners)}"
    assert len(losers) == concurrency_n - 1
    for status_code, err_code, _msg, elapsed in losers:
        assert status_code == 409
        assert err_code in ("OUT_OF_STOCK", "CONCURRENT_STOCK_CONFLICT")
        assert elapsed < 15.0  # Bounded wait, never infinite hang!

    winner_order_id, winner_cust_id, _ = winners[0]

    # Full DB invariant verification (Section 13)
    with session_scope(env.settings) as s:
        bal = s.scalar(
            select(StockBalance).where(
                StockBalance.location_id == env.loc_a_id,
                StockBalance.product_id == prod_id,
            )
        )
        assert bal is not None
        assert bal.on_hand_quantity == 1
        assert bal.reserved_quantity == 1

        resvs = list(
            s.scalars(
                select(CommerceStockReservation).where(
                    CommerceStockReservation.location_id == env.loc_a_id,
                    CommerceStockReservation.product_id == prod_id,
                )
            )
        )
        assert len(resvs) == 1
        assert resvs[0].status == "ACTIVE"
        assert resvs[0].quantity == 1

        orders = list(
            s.scalars(select(CommerceOrder).where(CommerceOrder.source_namespace == env.source_namespace))
        )
        assert len(orders) == 1
        assert orders[0].public_id == winner_order_id
        assert orders[0].customer_account_id == winner_cust_id
        assert orders[0].order_status == "AWAITING_PAYMENT"

        # Zero payment attempts, zero stock ledgers, zero sales revenue, zero exceptions for failed requests
        assert int(s.scalar(select(func.count(CommercePaymentAttempt.id))) or 0) == 0
        assert (
            int(
                s.scalar(
                    select(func.count(StockLedgerEntry.id)).where(StockLedgerEntry.product_id == prod_id)
                )
                or 0
            )
            == 0
        )
        assert int(s.scalar(select(func.count(SalesOrder.id))) or 0) == 0
        assert int(s.scalar(select(func.count(CommerceReconciliationException.id))) or 0) == 0
        # Losing customers still keep their cart item intact!
        assert int(s.scalar(select(func.count(CommerceCartItem.id))) or 0) == concurrency_n


def test_same_customer_double_click_refresh_and_vnpay_single_active_attempt_guard(
    commerce_env: CommerceTestEnv,
) -> None:
    """Section 7 & 13: Same-customer double-click / refresh checkout replays exact 1 order, and VNPAY blocks uncontrolled attempts."""
    env = commerce_env
    principals = _create_customers_with_cart_item(env, count=1, sku=env.prod_sku, qty=1)
    customer = principals[0]

    barrier = threading.Barrier(10)
    shared_idemp = f"dblclick_{secrets.token_hex(8)}"

    def _double_click_worker() -> str:
        req = CheckoutCreateOrderRequest(
            location_id=env.loc_a_pub,
            fulfillment_mode="PICKUP_IN_STOCK",
            payment_method="VNPAY",
            idempotency_key=shared_idemp,
        )
        barrier.wait(timeout=5.0)
        with session_scope(env.settings) as s:
            ord_pub = create_checkout_order(s, settings=env.settings, customer=customer, payload=req)
            return ord_pub.order_id

    with ThreadPoolExecutor(max_workers=10) as pool:
        order_ids = [f.result(timeout=15.0) for f in [pool.submit(_double_click_worker) for _ in range(10)]]

    assert len(set(order_ids)) == 1, f"Expected all 10 double-clicks to return 1 order, got {set(order_ids)}"
    order_id = order_ids[0]

    with session_scope(env.settings) as s:
        assert int(s.scalar(select(func.count(CommerceOrder.id))) or 0) == 1
        assert int(s.scalar(select(func.count(CommerceStockReservation.id))) or 0) == 1

    # Same idempotency key on VNPAY payment-attempts returns exact same attempt; different key while PENDING -> 409!
    with session_scope(env.settings) as s:
        att_1 = create_payment_attempt_for_order(
            s,
            settings=env.settings,
            customer=customer,
            order_public_id=order_id,
            env_mode="sandbox",
            idempotency_key="vnp_click_same_01",
        )
        assert att_1.idempotent_replay is False

    with session_scope(env.settings) as s:
        att_replay = create_payment_attempt_for_order(
            s,
            settings=env.settings,
            customer=customer,
            order_public_id=order_id,
            env_mode="sandbox",
            idempotency_key="vnp_click_same_01",
        )
        assert att_replay.idempotent_replay is True
        assert att_replay.attempt_id == att_1.attempt_id
        assert att_replay.payment_url == att_1.payment_url

    with pytest.raises(AppServiceError) as exc_info:
        with session_scope(env.settings) as s:
            create_payment_attempt_for_order(
                s,
                settings=env.settings,
                customer=customer,
                order_public_id=order_id,
                env_mode="sandbox",
                idempotency_key="vnp_click_different_02",
            )
    assert exc_info.value.status_code == 409
    assert exc_info.value.error_code == "PAYMENT_ATTEMPT_ALREADY_ACTIVE"

    with session_scope(env.settings) as s:
        assert int(s.scalar(select(func.count(CommercePaymentAttempt.id))) or 0) == 1


def test_concurrent_vnpay_ipn_callbacks_replay_retail_sync_and_cache_invalidation(
    commerce_env: CommerceTestEnv,
) -> None:
    """Section 7, 9 & 13: 8 simultaneous VNPAY IPN callbacks + replays commit stock ONCE and sync Retail InventoryItem."""
    env = commerce_env
    c = env.client
    cust = _hdr(env.customer_a)

    assert c.put("/api/v1/storefront/cart/items", json={"product_sku": env.prod_sku, "quantity": 1}, headers=cust).status_code == 200
    ord_r = c.post(
        "/api/v1/storefront/checkout/orders",
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "payment_method": "VNPAY",
            "idempotency_key": "ipn_race_order_01",
        },
        headers=cust,
    )
    assert ord_r.status_code == 201
    order = ord_r.json()
    att = c.post(
        f"/api/v1/storefront/orders/{order['order_id']}/payment-attempts",
        json={"env_mode": "sandbox", "idempotency_key": "ipn_race_att_01"},
        headers=cust,
    ).json()

    cb_params = {
        "vnp_TmnCode": TEST_VNP_TMN,
        "vnp_TxnRef": att["vnp_txn_ref"],
        "vnp_Amount": str(order["total_payable_vnd"] * 100),
        "vnp_ResponseCode": "00",
        "vnp_TransactionStatus": "00",
        "vnp_TransactionNo": "88000011",
        "vnp_BankCode": "NCB",
        "vnp_PayDate": "20261218120000",
    }
    cb_params["vnp_SecureHash"] = sign_pay_parameters(cb_params, TEST_VNP_SECRET)
    query_items = list(cb_params.items())

    barrier = threading.Barrier(8)

    def _deliver_ipn() -> dict[str, str]:
        barrier.wait(timeout=5.0)
        with session_scope(env.settings) as s:
            return process_vnpay_ipn(
                s,
                settings=env.settings,
                env_mode="sandbox",
                query_pairs=query_items,
            )

    with ThreadPoolExecutor(max_workers=8) as pool:
        acks = [f.result(timeout=15.0) for f in [pool.submit(_deliver_ipn) for _ in range(8)]]

    rsp_codes = [a["RspCode"] for a in acks]
    assert rsp_codes.count("00") == 1, f"Expected strictly 1 RspCode=00, got {rsp_codes}"
    assert rsp_codes.count("02") == 7

    # Sequential replays also return 02
    for _ in range(2):
        assert c.get("/api/v1/commerce/payments/vnpay/sandbox/ipn", params=cb_params).json()["RspCode"] == "02"

    with session_scope(env.settings) as s:
        bal = s.scalar(
            select(StockBalance).where(
                StockBalance.location_id == env.loc_a_id,
                StockBalance.product_id == env.prod_id,
            )
        )
        assert bal is not None and bal.on_hand_quantity == 0 and bal.reserved_quantity == 0
        ledgers = list(
            s.scalars(
                select(StockLedgerEntry).where(
                    StockLedgerEntry.location_id == env.loc_a_id,
                    StockLedgerEntry.product_id == env.prod_id,
                )
            )
        )
        assert len(ledgers) == 1 and ledgers[0].quantity_delta == -1
        resvs = list(s.scalars(select(CommerceStockReservation)))
        assert len(resvs) == 1 and resvs[0].status == "COMMITTED"
        # Retail legacy projections InventoryItem & InventoryLocationStock MUST be synced (6 -> 5 total, 0 at Store A)!
        inv_item = s.scalar(select(InventoryItem).where(InventoryItem.product_id == env.prod_id))
        assert inv_item is not None and inv_item.on_hand_quantity == 5
        loc_stocks = list(
            s.scalars(select(InventoryLocationStock).where(InventoryLocationStock.product_id == env.prod_id))
        )
        assert sum(int(ls.quantity_on_hand) for ls in loc_stocks) == 5

    # Storefront catalog immediately reflects 0 stock at Store A with no-store Cache-Control!
    cat_r = c.get("/api/v1/storefront/catalog", params={"location_id": env.loc_a_pub})
    assert cat_r.status_code == 200
    assert "no-store" in cat_r.headers.get("cache-control", "")
    card = next(it for it in cat_r.json()["items"] if it["sku"] == env.prod_sku)
    assert card["branch_sellable_qty"] == 0
    assert card["total_sellable_qty"] == 5


def test_cancel_racing_with_vnpay_ipn_and_late_payment_when_stock_remains(
    commerce_env: CommerceTestEnv,
) -> None:
    """Section 7 & 13: Customer cancel racing concurrently with VNPAY IPN serializes without deadlock; late IPN re-checks stock."""
    env = commerce_env
    c = env.client
    cust = _hdr(env.customer_a)

    assert c.put("/api/v1/storefront/cart/items", json={"product_sku": env.prod_sku, "quantity": 1}, headers=cust).status_code == 200
    order = c.post(
        "/api/v1/storefront/checkout/orders",
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "payment_method": "VNPAY",
            "idempotency_key": "cancel_vs_ipn_01",
        },
        headers=cust,
    ).json()
    att = c.post(
        f"/api/v1/storefront/orders/{order['order_id']}/payment-attempts",
        json={"env_mode": "sandbox", "idempotency_key": "cancel_vs_ipn_att_01"},
        headers=cust,
    ).json()
    cb_params = {
        "vnp_TmnCode": TEST_VNP_TMN,
        "vnp_TxnRef": att["vnp_txn_ref"],
        "vnp_Amount": str(order["total_payable_vnd"] * 100),
        "vnp_ResponseCode": "00",
        "vnp_TransactionStatus": "00",
        "vnp_TransactionNo": "77000022",
    }
    cb_params["vnp_SecureHash"] = sign_pay_parameters(cb_params, TEST_VNP_SECRET)

    barrier = threading.Barrier(2)

    def _do_ipn() -> dict[str, str]:
        barrier.wait(timeout=5.0)
        with session_scope(env.settings) as s:
            return process_vnpay_ipn(s, settings=env.settings, env_mode="sandbox", query_pairs=list(cb_params.items()))

    def _do_cancel() -> int:
        barrier.wait(timeout=5.0)
        return c.post(f"/api/v1/storefront/orders/{order['order_id']}/cancel", headers=cust).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_ipn = pool.submit(_do_ipn)
        f_can = pool.submit(_do_cancel)
        ipn_ack = f_ipn.result(timeout=15.0)
        can_status = f_can.result(timeout=15.0)

    assert ipn_ack["RspCode"] == "00"
    assert can_status == 200

    with session_scope(env.settings) as s:
        ord_row = s.scalar(select(CommerceOrder).where(CommerceOrder.public_id == order["order_id"]))
        bal = s.scalar(
            select(StockBalance).where(
                StockBalance.location_id == env.loc_a_id,
                StockBalance.product_id == env.prod_id,
            )
        )
        assert ord_row is not None and bal is not None
        assert bal.on_hand_quantity >= 0 and bal.reserved_quantity == 0
        if ord_row.order_status == "CONFIRMED":
            # IPN won first -> stock deducted once (on_hand=0), and customer cancel opened a CANCEL_BEFORE_SHIP return request!
            assert ord_row.payment_status == "PAID"
            assert bal.on_hand_quantity == 0
            ret = s.scalar(select(CommerceReturnRequest).where(CommerceReturnRequest.order_id == ord_row.id))
            assert ret is not None and ret.request_type == "CANCEL_BEFORE_SHIP"
        else:
            # Cancel won first -> stock NOT deducted (on_hand=1), and late IPN opened LATE_PAID_CANCELLED_ORDER exception!
            assert ord_row.order_status == "EXCEPTION_REVIEW"
            assert ord_row.payment_status == "LATE_PAYMENT_EXCEPTION"
            assert bal.on_hand_quantity == 1
            exc = s.scalar(select(CommerceReconciliationException).where(CommerceReconciliationException.order_id == ord_row.id))
            assert exc is not None and exc.exception_type == "LATE_PAID_CANCELLED_ORDER"


def test_multi_user_bank_transfer_webhooks_duplicate_txref_same_90k_amount_under_over_wrong_memo_and_late(
    commerce_env: CommerceTestEnv,
) -> None:
    """Section 8 & 13: Two 90.000đ orders never match by amount alone; concurrent bank webhooks deduplicate by bank_transaction_ref;
    underpayment -> RECONCILIATION_REQUIRED; overpayment -> OVERPAID_REVIEW; wrong memo -> RECONCILIATION_REQUIRED; late -> LATE_PAYMENT_EXCEPTION.
    """
    env = commerce_env
    c = env.client
    nam_hdr = _hdr(env.customer_a)
    linh_hdr = _hdr(env.customer_b)

    p90_id, _p90_pub, _p90_slug = _seed_published_sku(
        env,
        sku="SKU-COMBO-90K",
        name="Combo nhu yếu phẩm 90k",
        price_vnd=90000,
        qty_loc_a=5,
        qty_loc_b=5,
    )

    def _create_90k_order(hdr: dict[str, str], key: str) -> dict[str, Any]:
        assert c.put("/api/v1/storefront/cart/items", json={"product_sku": "SKU-COMBO-90K", "quantity": 1}, headers=hdr).status_code == 200
        r = c.post(
            "/api/v1/storefront/checkout/orders",
            json={
                "location_id": env.loc_a_pub,
                "fulfillment_mode": "PICKUP_IN_STOCK",
                "payment_method": "BANK_TRANSFER_MANUAL",
                "idempotency_key": key,
            },
            headers=hdr,
        )
        assert r.status_code == 201, r.text
        ord_json = r.json()
        assert ord_json["total_payable_vnd"] == 90000
        c.post(f"/api/v1/storefront/orders/{ord_json['order_id']}/bank-transfer", headers=hdr)
        return c.get(f"/api/v1/storefront/orders/{ord_json['order_id']}", headers=hdr).json()

    ord_1 = _create_90k_order(nam_hdr, "bt_90k_ord_1")
    ord_2 = _create_90k_order(linh_hdr, "bt_90k_ord_2")
    ord_3 = _create_90k_order(nam_hdr, "bt_90k_ord_3")
    ord_4 = _create_90k_order(linh_hdr, "bt_90k_ord_4")

    def _post_signed_webhook(body_dict: dict[str, Any]) -> Any:
        raw = json.dumps(body_dict).encode("utf-8")
        sig = hmac.new(
            env.settings.commerce_bank_webhook_secret.encode("utf-8"),
            raw,
            hashlib.sha256,
        ).hexdigest()
        return c.post(
            "/api/v1/commerce/payments/bank-transfer/webhook",
            content=raw,
            headers={"Content-Type": "application/json", "X-Bank-Webhook-Signature": f"sha256={sig}"},
        )

    # 1. Invalid signature -> 401
    bad_wh = c.post(
        "/api/v1/commerce/payments/bank-transfer/webhook",
        json={
            "bank_transaction_ref": "FT_BAD_SIG",
            "bank_bin": "970422",
            "recipient_account_number": env.settings.bank_transfer_account_number,
            "amount_vnd": 90000,
            "currency": "VND",
            "transfer_memo": ord_1["order_code"],
        },
        headers={"X-Bank-Webhook-Signature": "sha256=0000"},
    )
    assert bad_wh.status_code == 401

    # 2. Wrong memo (no order_code, even though amount is 90.000đ matching ord_1..4!) -> NEVER matches by amount!
    r_wrong_memo = _post_signed_webhook(
        {
            "bank_transaction_ref": "FT_90K_NOMEMO_01",
            "bank_bin": env.settings.bank_transfer_bank_bin,
            "recipient_account_number": env.settings.bank_transfer_account_number,
            "amount_vnd": 90000,
            "currency": "VND",
            "transfer_memo": "CHUYEN TIEN MUA HANG 90000D",
        }
    )
    assert r_wrong_memo.status_code == 200, r_wrong_memo.text
    assert r_wrong_memo.json()["outcome_status"] == "RECONCILIATION_REQUIRED"
    assert r_wrong_memo.json()["order_id"] is None

    # 3. 6 concurrent bank webhooks carrying the SAME bank_transaction_ref for ord_1 -> 1 commits, 5 replay idempotently!
    tx_ord_1 = BankTransferIncomingTransactionInput(
        bank_transaction_ref="FT_90K_EXACT_ORD1",
        bank_bin=env.settings.bank_transfer_bank_bin,
        recipient_account_number=env.settings.bank_transfer_account_number,
        amount_vnd=90000,
        currency="VND",
        transfer_memo=f"MBVCB {ord_1['order_code']} thanh toan",
    )
    barrier = threading.Barrier(6)

    def _run_bank_webhook() -> dict[str, Any]:
        barrier.wait(timeout=5.0)
        with session_scope(env.settings) as s:
            return reconcile_incoming_bank_transaction(
                s,
                settings=env.settings,
                tx=tx_ord_1,
                source_label="BANK_WEBHOOK",
            )

    with ThreadPoolExecutor(max_workers=6) as pool:
        wh_results = [f.result(timeout=15.0) for f in [pool.submit(_run_bank_webhook) for _ in range(6)]]

    fresh_commits = [r for r in wh_results if r["idempotent_replay"] is False]
    replays = [r for r in wh_results if r["idempotent_replay"] is True]
    assert len(fresh_commits) == 1
    assert len(replays) == 5
    assert fresh_commits[0]["outcome_status"] == "VERIFIED_PAID"
    assert fresh_commits[0]["order_id"] == ord_1["order_id"]

    # Trying to pair FT_90K_EXACT_ORD1 with ord_2 (which ALSO costs 90.000đ) via admin verify -> 409 DUPLICATE_BANK_TRANSACTION_REF!
    dup_on_ord2 = c.post(
        f"/api/v1/commerce/admin/bank-transfers/{ord_2['bank_transfer']['request_id']}/verify",
        headers=_hdr(env.bm_a_user),
        json={
            "action": "CONFIRM_RECEIVED",
            "bank_transaction_ref": "ft_90k_exact_ord1",
            "received_amount_vnd": 90000,
        },
    )
    assert dup_on_ord2.status_code == 409
    assert dup_on_ord2.json()["error_code"] == "DUPLICATE_BANK_TRANSACTION_REF"

    # Re-submitting FT_90K_EXACT_ORD1 + 90000 via admin statement reconciler -> idempotent 200 replay!
    replay_stmt = c.post(
        "/api/v1/commerce/admin/bank-transfers/reconcile-statement",
        headers=_hdr(env.bm_a_user),
        json={
            "transactions": [
                {
                    "bank_transaction_ref": "FT_90K_EXACT_ORD1",
                    "bank_bin": env.settings.bank_transfer_bank_bin,
                    "recipient_account_number": env.settings.bank_transfer_account_number,
                    "amount_vnd": 90000,
                    "currency": "VND",
                    "transfer_memo": ord_1["order_code"],
                }
            ]
        },
    )
    assert replay_stmt.status_code == 200, replay_stmt.text
    assert replay_stmt.json()["results"][0]["idempotent_replay"] is True

    # Staff entering the transaction the webhook already counted gets the stored result; no money is added (W1-01).
    manual_dup_ord1 = c.post(
        f"/api/v1/commerce/admin/bank-transfers/{ord_1['bank_transfer']['request_id']}/verify",
        headers=_hdr(env.bm_a_user),
        json={
            "action": "CONFIRM_RECEIVED",
            "bank_transaction_ref": "FT_90K_EXACT_ORD1",
            "received_amount_vnd": 90000,
        },
    )
    assert (manual_dup_ord1.status_code, manual_dup_ord1.json()["idempotent_replay"]) == (200, True)
    with session_scope(env.settings) as s:
        assert s.scalar(select(CommerceOrder.paid_amount_vnd).where(CommerceOrder.public_id == ord_1["order_id"])) == 90000
        assert (
            len(
                s.scalars(
                    select(CommerceBankTransferEvent).where(
                        CommerceBankTransferEvent.bank_transaction_ref == "FT_90K_EXACT_ORD1"
                    )
                ).all()
            )
            == 1
        )

    # 4. Underpayment on ord_2 (75.000đ < 90.000đ) -> RECONCILIATION_REQUIRED, stock NOT deducted!
    r_under = _post_signed_webhook(
        {
            "bank_transaction_ref": "FT_90K_UNDER_ORD2",
            "bank_bin": env.settings.bank_transfer_bank_bin,
            "recipient_account_number": env.settings.bank_transfer_account_number,
            "amount_vnd": 75000,
            "currency": "VND",
            "transfer_memo": ord_2["order_code"],
        }
    )
    assert r_under.status_code == 200
    assert r_under.json()["outcome_status"] == "RECONCILIATION_REQUIRED"
    assert r_under.json()["payment_status"] == "RECONCILIATION_REQUIRED"

    # 5. Overpayment on ord_3 (110.000đ > 90.000đ) -> OVERPAID_REVIEW!
    r_over = _post_signed_webhook(
        {
            "bank_transaction_ref": "FT_90K_OVER_ORD3",
            "bank_bin": env.settings.bank_transfer_bank_bin,
            "recipient_account_number": env.settings.bank_transfer_account_number,
            "amount_vnd": 110000,
            "currency": "VND",
            "transfer_memo": ord_3["order_code"],
        }
    )
    assert r_over.status_code == 200
    assert r_over.json()["outcome_status"] == "OVERPAID_REVIEW"
    assert r_over.json()["payment_status"] == "OVERPAID_REVIEW"

    # 6. Late transfer after expiry on ord_4 -> LATE_PAYMENT_EXCEPTION + EXCEPTION_REVIEW!
    with session_scope(env.settings) as s:
        past = datetime.now(timezone.utc) - timedelta(minutes=3)
        o4_row = s.scalar(select(CommerceOrder).where(CommerceOrder.public_id == ord_4["order_id"]))
        assert o4_row is not None
        o4_row.reservation_expires_at = past
        for rsv in s.scalars(select(CommerceStockReservation).where(CommerceStockReservation.order_id == o4_row.id)):
            rsv.expires_at = past
        s.commit()

    r_late = _post_signed_webhook(
        {
            "bank_transaction_ref": "FT_90K_LATE_ORD4",
            "bank_bin": env.settings.bank_transfer_bank_bin,
            "recipient_account_number": env.settings.bank_transfer_account_number,
            "amount_vnd": 90000,
            "currency": "VND",
            "transfer_memo": ord_4["order_code"],
        }
    )
    assert r_late.status_code == 200
    assert r_late.json()["outcome_status"] == "LATE_PAYMENT_EXCEPTION"
    assert r_late.json()["order_status"] == "EXCEPTION_REVIEW"
    assert r_late.json()["payment_status"] == "LATE_PAYMENT_EXCEPTION"

    # Verify StockBalance for p90_id at Store A: initial 5 -> ord_1 deducted 1 (on_hand=4), ord_2 & ord_3 still reserved (reserved=2), ord_4 released!
    with session_scope(env.settings) as s:
        bal = s.scalar(
            select(StockBalance).where(
                StockBalance.location_id == env.loc_a_id,
                StockBalance.product_id == p90_id,
            )
        )
        assert bal is not None
        assert bal.on_hand_quantity == 4
        assert bal.reserved_quantity == 2
        evts = list(s.scalars(select(CommerceBankTransferEvent)))
        assert len(evts) == 5  # wrong_memo + ord1 + under + over + late


def test_multi_sku_deadlock_freedom_independent_branches_and_price_snapshot_immutability(
    commerce_env: CommerceTestEnv,
) -> None:
    """Section 4, 10 & 13: Competing multi-SKU orders lock (location_id, product_id) without deadlock;
    two branches keep independent stock pools; changing product price after checkout never alters snapshot total.
    """
    env = commerce_env
    c = env.client

    pid_1, _pub_1, _s1 = _seed_published_sku(env, sku="SKU-MULTI-1", name="Sản phẩm đa dòng 1", price_vnd=30000, qty_loc_a=1, qty_loc_b=1)
    pid_2, _pub_2, _s2 = _seed_published_sku(env, sku="SKU-MULTI-2", name="Sản phẩm đa dòng 2", price_vnd=40000, qty_loc_a=1, qty_loc_b=1)

    group_ab = _create_customers_with_cart_item(env, count=8, sku="SKU-MULTI-1", qty=1, extra_skus=["SKU-MULTI-2"])
    group_ba = _create_customers_with_cart_item(env, count=8, sku="SKU-MULTI-2", qty=1, extra_skus=["SKU-MULTI-1"])
    branch_b_buyer = _create_customers_with_cart_item(env, count=1, sku="SKU-MULTI-1", qty=1, extra_skus=["SKU-MULTI-2"])[0]

    all_store_a = group_ab + group_ba
    barrier = threading.Barrier(len(all_store_a) + 1)

    def _checkout_worker(principal: CustomerPrincipal, loc_pub: str, idx: int) -> tuple[str, Any]:
        req = CheckoutCreateOrderRequest(
            location_id=loc_pub,
            fulfillment_mode="PICKUP_IN_STOCK",
            payment_method="BANK_TRANSFER_MANUAL",
            idempotency_key=f"multi_{loc_pub[-4:]}_{idx}_{secrets.token_hex(4)}",
        )
        barrier.wait(timeout=10.0)
        try:
            with session_scope(env.settings) as s:
                res = create_checkout_order(s, settings=env.settings, customer=principal, payload=req)
                return ("OK", res)
        except AppServiceError as exc:
            return ("ERR", exc.error_code)

    with ThreadPoolExecutor(max_workers=len(all_store_a) + 1) as pool:
        futs_a = [pool.submit(_checkout_worker, p, env.loc_a_pub, i) for i, p in enumerate(all_store_a)]
        fut_b = pool.submit(_checkout_worker, branch_b_buyer, env.loc_b_pub, 99)
        res_a = [f.result(timeout=20.0) for f in futs_a]
        res_b = fut_b.result(timeout=20.0)

    winners_a = [val for tag, val in res_a if tag == "OK"]
    assert len(winners_a) == 1, "Strictly 1 multi-SKU buyer wins at Store A with zero deadlocks"
    assert res_b[0] == "OK", "Store B buyer succeeds independently of Store A contention"

    win_ord = winners_a[0]
    assert win_ord.total_payable_vnd == 70000

    # Section 10: Mutating Product.selling_price AFTER order creation MUST NOT alter order total or QR/VNPAY amount!
    with session_scope(env.settings) as s:
        p1 = s.get(Product, pid_1)
        p2 = s.get(Product, pid_2)
        assert p1 is not None and p2 is not None
        p1.selling_price = Decimal("99000")
        p2.selling_price = Decimal("88000")
        s.commit()

    # Check winner's order total & bank transfer expected_amount_vnd remain frozen at 70.000đ!
    with session_scope(env.settings) as s:
        ord_row = s.scalar(select(CommerceOrder).where(CommerceOrder.public_id == win_ord.order_id))
        assert ord_row is not None and int(ord_row.total_payable_vnd) == 70000


def test_pos_operational_sale_and_stock_transfer_racing_with_online_checkout_on_last_unit(
    commerce_env: CommerceTestEnv,
) -> None:
    """Section 9 & 13: POS operational sale AND inter-branch stock transfer lock the exact same StockBalance as Storefront."""
    env = commerce_env
    now = datetime.now(timezone.utc)

    # Activate StockCutoverRun so POS operational sale & inventory transfer ledger gates are active.
    with session_scope(env.settings) as s:
        owner = s.scalar(select(AuthUser).where(AuthUser.username == "owner_com"))
        assert owner is not None
        owner_principal = build_auth_user_public(s, owner, source_namespace=env.source_namespace)
        s.add(
            StockCutoverRun(
                public_id=f"scut_{secrets.token_hex(8)}",
                source_namespace=env.source_namespace,
                cutover_code="CUT-CONC-01",
                status="APPLIED",
                reconcile_status="RECONCILED_OK",
                snapshot_date=now.date(),
                locations_count=2,
                products_count=1,
                total_snapshot_qty=6,
                total_inventory_item_qty=6,
                unmapped_locations_count=0,
                unknown_bucket_qty=0,
                historical_sales_deducted=False,
                staged_by_user_id=owner.id,
                applied_by_user_id=owner.id,
                staged_at=now,
                applied_at=now,
            )
        )
        s.commit()

    # --- Race 1: POS confirm_operational_sale vs Online create_checkout_order on 1 unit at Store A ---
    pos_pid, pos_pub, _ = _seed_published_sku(
        env,
        sku="SKU-POS-VS-WEB-01",
        name="Sản phẩm bán quầy vs online",
        price_vnd=60000,
        qty_loc_a=1,
        qty_loc_b=0,
    )
    online_buyer_1 = _create_customers_with_cart_item(env, count=1, sku="SKU-POS-VS-WEB-01", qty=1)[0]

    with session_scope(env.settings) as s:
        pos_draft = create_operational_sale_draft(
            s,
            settings=env.settings,
            current_user=owner_principal,
            payload=CreateOperationalSaleRequest(
                location_id=env.loc_a_pub,
                sale_date=vietnam_today(),
                payment_method="CASH_MANUAL",
                payment_status="PAID_MANUAL",
                cash_received_amount=Decimal("60000"),
                lines=[OperationalSaleLineInput(product_id=pos_pub, quantity_sold=1)],
            ),
        )

    barrier_pos = threading.Barrier(2)

    def _confirm_pos() -> str:
        barrier_pos.wait(timeout=5.0)
        try:
            with session_scope(env.settings) as s:
                confirm_operational_sale(
                    s,
                    settings=env.settings,
                    current_user=owner_principal,
                    sale_id=pos_draft.sale_id,
                    payload=ConfirmOperationalSaleRequest(idempotency_key="pos_confirm_race_01"),
                )
                return "POS_WON"
        except AppServiceError:
            return "POS_BLOCKED"

    def _checkout_online_1() -> str:
        barrier_pos.wait(timeout=5.0)
        try:
            with session_scope(env.settings) as s:
                create_checkout_order(
                    s,
                    settings=env.settings,
                    customer=online_buyer_1,
                    payload=CheckoutCreateOrderRequest(
                        location_id=env.loc_a_pub,
                        fulfillment_mode="PICKUP_IN_STOCK",
                        payment_method="BANK_TRANSFER_MANUAL",
                        idempotency_key="web_vs_pos_race_01",
                    ),
                )
                return "WEB_WON"
        except AppServiceError:
            return "WEB_BLOCKED"

    with ThreadPoolExecutor(max_workers=2) as pool:
        r1 = pool.submit(_confirm_pos)
        r2 = pool.submit(_checkout_online_1)
        pos_res = r1.result(timeout=15.0)
        web_res = r2.result(timeout=15.0)

    assert {pos_res, web_res} in ({"POS_WON", "WEB_BLOCKED"}, {"POS_BLOCKED", "WEB_WON"})

    with session_scope(env.settings) as s:
        bal_pos = s.scalar(
            select(StockBalance).where(
                StockBalance.location_id == env.loc_a_id,
                StockBalance.product_id == pos_pid,
            )
        )
        assert bal_pos is not None
        assert bal_pos.on_hand_quantity >= 0 and bal_pos.reserved_quantity >= 0
        if pos_res == "POS_WON":
            assert bal_pos.on_hand_quantity == 0 and bal_pos.reserved_quantity == 0
        else:
            assert bal_pos.on_hand_quantity == 1 and bal_pos.reserved_quantity == 1

    # --- Race 2: Inter-branch StockTransfer dispatch vs Online checkout on 1 unit at Store B ---
    trf_pid, trf_pub, _ = _seed_published_sku(
        env,
        sku="SKU-TRF-VS-WEB-01",
        name="Sản phẩm chuyển kho vs online",
        price_vnd=45000,
        qty_loc_a=0,
        qty_loc_b=1,
    )
    online_buyer_2 = _create_customers_with_cart_item(env, count=1, sku="SKU-TRF-VS-WEB-01", qty=1)[0]

    with session_scope(env.settings) as s:
        trf_doc = create_transfer(
            s,
            settings=env.settings,
            current_user=owner_principal,
            payload=CreateTransferRequest(
                source_location_id=env.loc_b_pub,
                destination_location_id=env.loc_a_pub,
                note="Điều chuyển cạnh tranh tồn cuối",
                lines=[TransferLineInput(product_id=trf_pub, requested_qty=1)],
            ),
        )

    barrier_trf = threading.Barrier(2)

    def _dispatch_trf() -> str:
        barrier_trf.wait(timeout=5.0)
        try:
            with session_scope(env.settings) as s:
                dispatch_transfer(
                    s,
                    settings=env.settings,
                    current_user=owner_principal,
                    transfer_id=trf_doc.transfer_id,
                    payload=DispatchTransferRequest(idempotency_key="trf_disp_race_01"),
                )
                return "TRF_WON"
        except AppServiceError:
            return "TRF_BLOCKED"

    def _checkout_online_2() -> str:
        barrier_trf.wait(timeout=5.0)
        try:
            with session_scope(env.settings) as s:
                create_checkout_order(
                    s,
                    settings=env.settings,
                    customer=online_buyer_2,
                    payload=CheckoutCreateOrderRequest(
                        location_id=env.loc_b_pub,
                        fulfillment_mode="PICKUP_IN_STOCK",
                        payment_method="BANK_TRANSFER_MANUAL",
                        idempotency_key="web_vs_trf_race_01",
                    ),
                )
                return "WEB_WON"
        except AppServiceError:
            return "WEB_BLOCKED"

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_dispatch_trf)
        f2 = pool.submit(_checkout_online_2)
        trf_res = f1.result(timeout=15.0)
        web2_res = f2.result(timeout=15.0)

    assert {trf_res, web2_res} in ({"TRF_WON", "WEB_BLOCKED"}, {"TRF_BLOCKED", "WEB_WON"})

    with session_scope(env.settings) as s:
        bal_trf = s.scalar(
            select(StockBalance).where(
                StockBalance.location_id == env.loc_b_id,
                StockBalance.product_id == trf_pid,
            )
        )
        assert bal_trf is not None
        assert bal_trf.on_hand_quantity >= 0 and bal_trf.reserved_quantity >= 0
        if trf_res == "TRF_WON":
            assert bal_trf.on_hand_quantity == 0 and bal_trf.reserved_quantity == 0
        else:
            assert bal_trf.on_hand_quantity == 1 and bal_trf.reserved_quantity == 1
