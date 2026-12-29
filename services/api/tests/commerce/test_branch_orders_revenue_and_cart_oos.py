"""End-to-end PostgreSQL tests for Branch Fulfillment Board, SePay -> Stock -> Branch Revenue sync & Cart Out-of-Stock guards."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import secrets

from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.db.session import session_scope
from app.main import app
from app.modules.commerce.fulfillment_service import process_commerce_outbox_batch
from app.modules.commerce.models import CommerceProductProfile
from app.modules.inventory.models import StockBalance, StockLedgerEntry
from app.modules.products.models import InventoryItem, Product, ProductCategory
from app.modules.sales.models import SalesOrder, SalesOrderItem
from tests.commerce.conftest import CommerceTestEnv


def _seed_sku(
    env: CommerceTestEnv,
    *,
    sku: str,
    name: str,
    qty_loc_a: int,
    qty_loc_b: int,
    allow_preorder: bool = False,
) -> None:
    now = datetime.now(timezone.utc)
    with session_scope(env.settings) as s:
        cat = s.scalar(select(ProductCategory).where(ProductCategory.source_namespace == env.source_namespace).limit(1))
        assert cat is not None
        prod = Product(
            public_id=f"prd_{secrets.token_hex(8)}",
            source_namespace=env.source_namespace,
            external_product_id=sku,
            product_name=name,
            category_id=cat.id,
            unit="Gói",
            selling_price=Decimal("2000"),
            cost_price=Decimal("1400"),
            currency="VND",
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
            created_at=now,
            updated_at=now,
        )
        s.add(prod)
        s.flush()
        s.add(
            CommerceProductProfile(
                source_namespace=env.source_namespace,
                product_id=prod.id,
                slug=sku.lower(),
                is_published_online=True,
                is_featured=False,
                allow_preorder=allow_preorder,
                min_order_qty=1,
                max_order_qty=50,
                qty_step=1,
                created_at=now,
                updated_at=now,
            )
        )
        s.add(
            InventoryItem(
                product_id=prod.id,
                source_namespace=env.source_namespace,
                on_hand_quantity=qty_loc_a + qty_loc_b,
                updated_at=now,
            )
        )
        for loc_id, qty in ((env.loc_a_id, qty_loc_a), (env.loc_b_id, qty_loc_b)):
            cost_total = Decimal(qty) * Decimal("1400")
            s.add(
                StockBalance(
                    source_namespace=env.source_namespace,
                    location_id=loc_id,
                    product_id=prod.id,
                    opening_quantity=0,
                    posted_movements_net=qty,
                    on_hand_quantity=qty,
                    reserved_quantity=0,
                    verified_costed_quantity=qty,
                    verified_cost_pool_amount=cost_total,
                    latest_verified_unit_cost=Decimal("1400") if qty > 0 else None,
                    updated_at=now,
                )
            )
            if qty > 0:
                s.add(
                    StockLedgerEntry(
                        public_id=f"sle_{secrets.token_hex(10)}",
                        source_namespace=env.source_namespace,
                        location_id=loc_id,
                        product_id=prod.id,
                        movement_type="PURCHASE_RECEIPT",
                        quantity_before=0,
                        quantity_delta=qty,
                        quantity_after=qty,
                        unit_cost=Decimal("1400"),
                        cost_basis_status="VERIFIED_RECEIPT_COST",
                        verified_quantity_delta=qty,
                        cost_value_before=Decimal("0"),
                        cost_value_delta=cost_total,
                        cost_value_after=cost_total,
                        reference_doc_type="GOODS_RECEIPT",
                        reference_doc_id=f"gr_{sku}_{loc_id}",
                        reference_code=f"GR-{sku[:8]}-{loc_id}",
                        reason="Seed test stock",
                        occurred_at=now,
                        created_at=now,
                    )
                )
        s.commit()


def test_cart_upsert_and_merge_block_or_clamp_out_of_stock_items(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _seed_sku(env, sku="SKU-OOS-ZERO", name="Kẹo mút hết sạch", qty_loc_a=0, qty_loc_b=0, allow_preorder=False)
    _seed_sku(env, sku="SKU-LOW-THREE", name="Bánh xốp còn 3", qty_loc_a=1, qty_loc_b=3, allow_preorder=False)
    _seed_sku(env, sku="SKU-PREORDER-ZERO", name="Hàng đặt trước", qty_loc_a=0, qty_loc_b=0, allow_preorder=True)

    # 1. Completely sold-out item across chain (not preorder) -> 409 OUT_OF_STOCK immediately on Add to Cart
    r_oos = env.client.put(
        "/api/v1/storefront/cart/items",
        headers=env.customer_a,
        json={"product_sku": "SKU-OOS-ZERO", "quantity": 1},
    )
    assert r_oos.status_code == 409, r_oos.text
    assert r_oos.json()["error_code"] == "OUT_OF_STOCK"

    # 2. Requesting qty exceeding max sellable across chain -> 409 INSUFFICIENT_STOCK
    r_over = env.client.put(
        "/api/v1/storefront/cart/items",
        headers=env.customer_a,
        json={"product_sku": "SKU-LOW-THREE", "quantity": 5},
    )
    assert r_over.status_code == 409, r_over.text
    assert r_over.json()["error_code"] == "INSUFFICIENT_STOCK"

    # 3. Preorder-enabled SKU still allowed even when qty=0
    r_pre = env.client.put(
        "/api/v1/storefront/cart/items",
        headers=env.customer_a,
        json={"product_sku": "SKU-PREORDER-ZERO", "quantity": 2},
    )
    assert r_pre.status_code == 200, r_pre.text

    # 4. Guest cart merge: skips sold-out item, clamps short-stock item to 3, adds normal item
    r_merge = env.client.post(
        "/api/v1/storefront/cart/merge",
        headers=env.customer_b,
        json={
            "items": [
                {"product_sku": "SKU-OOS-ZERO", "quantity": 2},
                {"product_sku": "SKU-LOW-THREE", "quantity": 10},
                {"product_sku": env.prod_sku, "quantity": 1},
            ]
        },
    )
    assert r_merge.status_code == 200, r_merge.text
    body = r_merge.json()
    assert body["merged_count"] == 2
    assert any("hết hàng" in msg for msg in body["skipped_reasons_vi"])
    assert any("tự động điều chỉnh" in msg for msg in body["skipped_reasons_vi"])
    by_sku = {it["product_sku"]: it["quantity"] for it in body["cart"]["items"]}
    assert "SKU-OOS-ZERO" not in by_sku
    assert by_sku["SKU-LOW-THREE"] == 3
    assert by_sku[env.prod_sku] == 1


def test_sepay_paid_order_branch_fulfillment_board_stock_deduction_and_branch_revenue_sync(
    commerce_env: CommerceTestEnv,
) -> None:
    env = commerce_env
    sepay_secret = "sepay_branch_e2e_secret_0123456789"
    live_settings = Settings(
        **{
            **env.settings.__dict__,
            "sepay_enabled": True,
            "sepay_webhook_api_key": sepay_secret,
            "bank_transfer_bank_bin": "970422",
            "bank_transfer_account_number": "023620059999",
        }
    )
    app.dependency_overrides[get_settings] = lambda: live_settings
    try:
        # Customer A adds delivery address + 2 units at Store B
        r_addr = env.client.post(
            "/api/v1/storefront/addresses",
            headers=env.customer_a,
            json={
                "label": "Nhà riêng",
                "recipient_name": "Nguyễn Minh Quân",
                "recipient_phone": "0912345678",
                "city_name": "TP. Hồ Chí Minh",
                "district_name": "Quận 3",
                "street_address": "88 Võ Văn Tần",
                "latitude": 10.7770,
                "longitude": 106.6890,
                "geo_verification_status": "GPS_PINNED",
                "is_default": True,
            },
        )
        assert r_addr.status_code == 201, r_addr.text
        addr_id = r_addr.json()["address_id"]

        assert (
            env.client.put(
                "/api/v1/storefront/cart/items",
                headers=env.customer_a,
                json={"product_sku": env.prod_sku, "quantity": 2},
            ).status_code
            == 200
        )

        with session_scope(live_settings) as s:
            bal_b_before = int(
                s.scalar(
                    select(StockBalance.on_hand_quantity).where(
                        StockBalance.location_id == env.loc_b_id,
                        StockBalance.product_id == env.prod_id,
                    )
                )
            )
            bal_a_before = int(
                s.scalar(
                    select(StockBalance.on_hand_quantity).where(
                        StockBalance.location_id == env.loc_a_id,
                        StockBalance.product_id == env.prod_id,
                    )
                )
            )

        r_prev = env.client.post(
            "/api/v1/storefront/checkout/preview",
            headers=env.customer_a,
            json={
                "location_id": env.loc_b_pub,
                "fulfillment_mode": "DELIVERY",
                "address_id": addr_id,
            },
        )
        assert r_prev.status_code == 200, r_prev.text
        quote_id = r_prev.json()["shipping_quote_id"]
        assert quote_id is not None

        r_ord = env.client.post(
            "/api/v1/storefront/checkout/orders",
            headers=env.customer_a,
            json={
                "location_id": env.loc_b_pub,
                "fulfillment_mode": "DELIVERY",
                "address_id": addr_id,
                "shipping_quote_id": quote_id,
                "payment_method": "BANK_TRANSFER_MANUAL",
                "idempotency_key": f"br_e2e_{secrets.token_hex(6)}",
            },
        )
        assert r_ord.status_code == 201, r_ord.text
        order = r_ord.json()
        assert order["environment_mode"] == "LIVE_PRODUCTION"
        order_id = order["order_id"]
        order_code = order["order_code"]

        # 1. SePay webhook delivers exact MB Bank payment -> PAID + stock deducted ONLY at Store B!
        r_wh = env.client.post(
            "/api/v1/commerce/payments/sepay/webhook",
            headers={"Authorization": f"Apikey {sepay_secret}"},
            json={
                "id": 778899,
                "gateway": "MBBank",
                "transactionDate": "2026-12-28 10:15:00",
                "accountNumber": "023620059999",
                "transferType": "in",
                "transferAmount": order["total_payable_vnd"],
                "content": f"KH thanh toan {order_code.replace('-', '')}",
                "referenceCode": "FT26362888999",
            },
        )
        assert r_wh.status_code == 200, r_wh.text
        assert r_wh.json()["outcome_status"] == "VERIFIED_PAID"

        with session_scope(live_settings) as s:
            bal_b_after = int(
                s.scalar(
                    select(StockBalance.on_hand_quantity).where(
                        StockBalance.location_id == env.loc_b_id,
                        StockBalance.product_id == env.prod_id,
                    )
                )
            )
            bal_a_after = int(
                s.scalar(
                    select(StockBalance.on_hand_quantity).where(
                        StockBalance.location_id == env.loc_a_id,
                        StockBalance.product_id == env.prod_id,
                    )
                )
            )
            assert bal_b_after == bal_b_before - 2
            assert bal_a_after == bal_a_before  # Store A untouched!

        # 2. Branch Manager B sees 1 order in NEEDS_PACKING; Branch Manager A sees 0 (strict branch isolation!)
        r_sum_b = env.client.get("/api/v1/commerce/admin/orders/fulfillment-summary", headers=env.bm_b_user)
        assert r_sum_b.status_code == 200, r_sum_b.text
        sum_b = r_sum_b.json()
        assert sum_b["is_chain_scope"] is False
        assert sum_b["stage_counts"]["needs_packing"] == 1
        assert sum_b["totals"]["paid_waiting_fulfillment_vnd"] == order["total_payable_vnd"]
        assert sum_b["totals"]["stock_deducted_orders_count"] == 1
        assert len(sum_b["by_branch"]) == 1
        assert sum_b["by_branch"][0]["location_id"] == env.loc_b_pub

        r_sum_a = env.client.get("/api/v1/commerce/admin/orders/fulfillment-summary", headers=env.bm_a_user)
        assert r_sum_a.status_code == 200
        assert r_sum_a.json()["stage_counts"]["needs_packing"] == 0
        assert env.client.get(f"/api/v1/commerce/admin/orders/{order_id}", headers=env.bm_a_user).status_code == 403

        # 3. Admin sees ALL branches with Store B = 1 needs_packing, Store A = 0
        r_sum_admin = env.client.get("/api/v1/commerce/admin/orders/fulfillment-summary", headers=env.admin_user)
        assert r_sum_admin.status_code == 200
        sum_admin = r_sum_admin.json()
        assert sum_admin["is_chain_scope"] is True
        by_loc = {b["location_id"]: b for b in sum_admin["by_branch"]}
        assert by_loc[env.loc_b_pub]["needs_packing_count"] == 1
        assert by_loc[env.loc_a_pub]["needs_packing_count"] == 0

        # 4. Branch Manager B filters NEEDS_PACKING -> packs -> hands to shipper -> marks delivered
        r_list = env.client.get(
            "/api/v1/commerce/admin/orders?fulfillment_stage=NEEDS_PACKING",
            headers=env.bm_b_user,
        )
        assert r_list.status_code == 200
        assert len(r_list.json()["items"]) == 1
        assert r_list.json()["items"][0]["stock_deducted"] is True
        assert r_list.json()["items"][0]["bank_transaction_ref"] == "SEPAY-778899"

        assert (
            env.client.post(
                f"/api/v1/commerce/admin/orders/{order_id}/fulfillment",
                headers=env.bm_b_user,
                json={"action": "PACK_READY_TO_SHIP"},
            ).status_code
            == 200
        )
        assert (
            env.client.post(
                f"/api/v1/commerce/admin/orders/{order_id}/fulfillment",
                headers=env.bm_b_user,
                json={
                    "action": "HAND_TO_CARRIER",
                    "carrier_name": "Giao nhận nội bộ",
                    "tracking_code": "SHIP-B-001",
                },
            ).status_code
            == 200
        )
        r_deliv = env.client.post(
            f"/api/v1/commerce/admin/orders/{order_id}/fulfillment",
            headers=env.bm_b_user,
            json={"action": "MARK_DELIVERED"},
        )
        assert r_deliv.status_code == 200, r_deliv.text
        assert r_deliv.json()["order_status"] == "COMPLETED"

        # 5. Outbox syncs revenue strictly to Store B under ONLINE_STOREFRONT channel
        with session_scope(live_settings) as s:
            process_commerce_outbox_batch(s, limit=50, settings=live_settings)
            sales_orders = list(
                s.scalars(select(SalesOrder).where(SalesOrder.external_order_id == order_code)).all()
            )
            assert len(sales_orders) == 1
            so = sales_orders[0]
            assert so.channel == "ONLINE_STOREFRONT"
            assert int(so.location_id) == env.loc_b_id
            assert int(so.total_quantity) == 2
            assert int(so.total_revenue) == order["subtotal_vnd"]
            so_items = list(s.scalars(select(SalesOrderItem).where(SalesOrderItem.order_id == so.id)).all())
            assert len(so_items) == 1
            assert int(so_items[0].quantity) == 2

        # 6. Admin & Manager B summary now reflects completed revenue & sales sync!
        r_sum_final = env.client.get("/api/v1/commerce/admin/orders/fulfillment-summary", headers=env.admin_user)
        assert r_sum_final.status_code == 200
        by_loc_final = {b["location_id"]: b for b in r_sum_final.json()["by_branch"]}
        assert by_loc_final[env.loc_b_pub]["needs_packing_count"] == 0
        assert by_loc_final[env.loc_b_pub]["completed_count"] == 1
        assert by_loc_final[env.loc_b_pub]["completed_revenue_vnd"] == order["total_payable_vnd"]
        assert by_loc_final[env.loc_b_pub]["sales_synced_count"] == 1
    finally:
        app.dependency_overrides[get_settings] = lambda: env.settings
