"""End-to-end PostgreSQL tests for Guest Cart batch merge & Customer Frequent Items (1-Click Reorder)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import secrets

from sqlalchemy import select

from app.db.session import session_scope
from app.modules.commerce.models import (
    CommerceOrder,
    CommerceOrderItem,
    CommerceProductProfile,
    StorefrontCustomerAccount,
)
from app.modules.inventory.models import StockBalance
from app.modules.products.models import InventoryItem, Product, ProductCategory
from tests.commerce.conftest import CommerceTestEnv


def _seed_product(
    env: CommerceTestEnv,
    *,
    sku: str,
    name: str,
    status: str = "ACTIVE",
    published: bool = True,
    price_vnd: Decimal = Decimal("45000"),
    cost_vnd: Decimal = Decimal("28000"),
    stock_loc_a: int = 30,
    min_order_qty: int = 1,
    max_order_qty: int = 50,
    qty_step: int = 1,
) -> Product:
    now = datetime.now(timezone.utc)
    with session_scope(env.settings) as s:
        cat = s.scalar(
            select(ProductCategory).where(ProductCategory.source_namespace == env.source_namespace)
        )
        prod = Product(
            public_id=f"prd_{secrets.token_hex(6)}",
            source_namespace=env.source_namespace,
            external_product_id=sku,
            product_name=name,
            category_id=cat.id if cat else None,
            unit="hộp",
            selling_price=price_vnd,
            cost_price=cost_vnd,
            currency="VND",
            status=status,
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
                slug=sku.lower().replace("_", "-"),
                is_published_online=published,
                is_featured=False,
                allow_preorder=False,
                min_order_qty=min_order_qty,
                max_order_qty=max_order_qty,
                qty_step=qty_step,
                min_shelf_life_days=0,
                display_order=10,
                published_at=now if published else None,
                created_at=now,
                updated_at=now,
            )
        )
        s.add(
            InventoryItem(
                source_namespace=env.source_namespace,
                product_id=prod.id,
                on_hand_quantity=stock_loc_a,
                updated_at=now,
            )
        )
        s.add(
            StockBalance(
                source_namespace=env.source_namespace,
                location_id=env.loc_a_id,
                product_id=prod.id,
                opening_quantity=stock_loc_a,
                posted_movements_net=0,
                on_hand_quantity=stock_loc_a,
                reserved_quantity=0,
                updated_at=now,
            )
        )
        s.commit()
        s.refresh(prod)
        return prod


def test_cart_merge_adds_sums_clamps_skips_inactive_and_isolates_customers(
    commerce_env: CommerceTestEnv,
) -> None:
    env = commerce_env
    c = env.client

    _seed_product(
        env,
        sku="SKU-MERGE-CAPPED",
        name="Sữa tươi tiệt trùng Vinamilk hộp 1L",
        max_order_qty=5,
        min_order_qty=1,
        qty_step=1,
        stock_loc_a=40,
    )
    _seed_product(
        env,
        sku="SKU-MERGE-INACTIVE",
        name="Sản phẩm ngừng bán kiểm thử",
        status="INACTIVE",
        published=False,
        stock_loc_a=10,
    )

    # 1. Anonymous merge MUST be rejected (401)
    r_anon = c.post(
        "/api/v1/storefront/cart/merge",
        json={"items": [{"product_sku": env.prod_sku, "quantity": 1}]},
    )
    assert r_anon.status_code == 401

    # 2. Seed existing cart for Customer A & Customer B
    r_a1 = c.put(
        "/api/v1/storefront/cart/items",
        headers=env.customer_a,
        json={"product_sku": env.prod_sku, "quantity": 2},
    )
    assert r_a1.status_code == 200, r_a1.text
    r_a2 = c.put(
        "/api/v1/storefront/cart/items",
        headers=env.customer_a,
        json={"product_sku": "SKU-MERGE-CAPPED", "quantity": 3},
    )
    assert r_a2.status_code == 200, r_a2.text

    r_b1 = c.put(
        "/api/v1/storefront/cart/items",
        headers=env.customer_b,
        json={"product_sku": env.prod_sku, "quantity": 1},
    )
    assert r_b1.status_code == 200, r_b1.text

    # 3. Merge guest items into Customer A's cart:
    #    - env.prod_sku: 2 + 1 = 3
    #    - SKU-MERGE-CAPPED: 3 + 4 = 7 -> clamped to max_order_qty = 5
    #    - SKU-MERGE-INACTIVE: skipped safely
    #    - SKU-DOES-NOT-EXIST: skipped safely
    r_merge = c.post(
        "/api/v1/storefront/cart/merge",
        headers=env.customer_a,
        json={
            "items": [
                {"product_sku": env.prod_sku, "quantity": 1},
                {"product_sku": "SKU-MERGE-CAPPED", "quantity": 4},
                {"product_sku": "SKU-MERGE-INACTIVE", "quantity": 2},
                {"product_sku": "SKU-DOES-NOT-EXIST", "quantity": 1},
            ]
        },
    )
    assert r_merge.status_code == 200, r_merge.text
    body = r_merge.json()
    assert body["merged_count"] == 2
    assert len(body["skipped_reasons_vi"]) == 2

    cart_a_by_sku = {it["product_sku"]: it["quantity"] for it in body["cart"]["items"]}
    assert cart_a_by_sku[env.prod_sku] == 3
    assert cart_a_by_sku["SKU-MERGE-CAPPED"] == 5
    assert "SKU-MERGE-INACTIVE" not in cart_a_by_sku
    assert body["cart"]["total_items_count"] == 8

    # 4. Customer B's cart MUST remain completely untouched!
    r_cart_b = c.get("/api/v1/storefront/cart", headers=env.customer_b)
    assert r_cart_b.status_code == 200
    cart_b = r_cart_b.json()
    assert len(cart_b["items"]) == 1
    assert cart_b["items"][0]["product_sku"] == env.prod_sku
    assert cart_b["items"][0]["quantity"] == 1

    # 5. Exceeding 50 items is rejected by schema validation (422)
    r_too_many = c.post(
        "/api/v1/storefront/cart/merge",
        headers=env.customer_a,
        json={"items": [{"product_sku": env.prod_sku, "quantity": 1} for _ in range(51)]},
    )
    assert r_too_many.status_code == 422


def test_frequent_items_isolation_stock_filter_and_zero_cost_leak(
    commerce_env: CommerceTestEnv,
) -> None:
    env = commerce_env
    c = env.client

    prod_b = _seed_product(
        env,
        sku="SKU-FREQ-B",
        name="Nước mắm Phú Quốc chai 500ml",
        stock_loc_a=25,
    )
    prod_oos = _seed_product(
        env,
        sku="SKU-FREQ-OOS",
        name="Dầu ăn hết hàng kiểm thử",
        stock_loc_a=0,
    )

    # 1. Anonymous MUST receive 401
    assert c.get("/api/v1/storefront/account/frequent-items").status_code == 401

    # 2. Seed PAID/CONFIRMED/COMPLETED/CANCELLED orders for Customer A and Customer B
    now = datetime.now(timezone.utc)
    with session_scope(env.settings) as s:
        me_a = c.get("/api/v1/storefront/auth/me", headers=env.customer_a).json()
        me_b = c.get("/api/v1/storefront/auth/me", headers=env.customer_b).json()
        acct_a = s.scalar(
            select(StorefrontCustomerAccount).where(
                StorefrontCustomerAccount.public_id == me_a["customer_id"]
            )
        )
        acct_b = s.scalar(
            select(StorefrontCustomerAccount).where(
                StorefrontCustomerAccount.public_id == me_b["customer_id"]
            )
        )
        assert acct_a is not None and acct_b is not None

        def _insert_order(
            *,
            acct: StorefrontCustomerAccount,
            order_status: str,
            payment_status: str,
            created_at: datetime,
            prod_id: int,
            sku: str,
            name: str,
            qty: int,
        ) -> None:
            ord_row = CommerceOrder(
                public_id=f"cord_{secrets.token_hex(8)}",
                order_code=f"ONL-{secrets.token_hex(4).upper()}",
                tenant_id=acct.tenant_id,
                source_namespace=env.source_namespace,
                customer_account_id=acct.id,
                fulfilling_location_id=env.loc_a_id,
                fulfillment_mode="PICKUP_IN_STOCK",
                checkout_source="CART",
                selected_payment_method="BANK_TRANSFER_MANUAL",
                order_status=order_status,
                payment_status=payment_status,
                fulfillment_status=(
                    "PICKED_UP"
                    if order_status == "COMPLETED"
                    else "CANCELLED"
                    if order_status == "CANCELLED"
                    else "AWAITING_CONFIRMATION"
                ),
                currency="VND",
                subtotal_vnd=Decimal("50000"),
                discount_vnd=Decimal("0"),
                shipping_fee_vnd=Decimal("0"),
                tax_vnd=Decimal("0"),
                total_payable_vnd=Decimal("50000"),
                paid_amount_vnd=Decimal("50000") if order_status != "CANCELLED" else Decimal("0"),
                refunded_amount_vnd=Decimal("0"),
                idempotency_key=f"idemp_{secrets.token_hex(8)}",
                created_at=created_at,
                updated_at=created_at,
            )
            s.add(ord_row)
            s.flush()
            s.add(
                CommerceOrderItem(
                    order_id=ord_row.id,
                    product_id=prod_id,
                    sku_snapshot=sku,
                    product_name_snapshot=name,
                    unit_label_snapshot="hộp",
                    quantity=qty,
                    unit_conversion_factor=1,
                    base_quantity=qty,
                    unit_price_vnd=Decimal("50000"),
                    line_subtotal_vnd=Decimal("50000"),
                    line_discount_vnd=Decimal("0"),
                    line_tax_vnd=Decimal("0"),
                    line_net_vnd=Decimal("50000"),
                )
            )

        # Customer A: 2 COMPLETED orders for env.prod_sku, 1 PAID order for OOS product, 1 CANCELLED for prod_b
        _insert_order(
            acct=acct_a,
            order_status="COMPLETED",
            payment_status="PAID",
            created_at=now - timedelta(days=5),
            prod_id=env.prod_id,
            sku=env.prod_sku,
            name="Sản phẩm chính",
            qty=1,
        )
        _insert_order(
            acct=acct_a,
            order_status="COMPLETED",
            payment_status="PAID",
            created_at=now - timedelta(days=1),
            prod_id=env.prod_id,
            sku=env.prod_sku,
            name="Sản phẩm chính",
            qty=2,
        )
        _insert_order(
            acct=acct_a,
            order_status="PAID",
            payment_status="PAID",
            created_at=now - timedelta(hours=3),
            prod_id=prod_oos.id,
            sku=prod_oos.external_product_id,
            name=prod_oos.product_name,
            qty=1,
        )
        _insert_order(
            acct=acct_a,
            order_status="CANCELLED",
            payment_status="UNPAID",
            created_at=now - timedelta(hours=2),
            prod_id=prod_b.id,
            sku=prod_b.external_product_id,
            name=prod_b.product_name,
            qty=1,
        )

        # Customer B: 1 CONFIRMED order for prod_b
        _insert_order(
            acct=acct_b,
            order_status="CONFIRMED",
            payment_status="PAID",
            created_at=now - timedelta(hours=1),
            prod_id=prod_b.id,
            sku=prod_b.external_product_id,
            name=prod_b.product_name,
            qty=2,
        )
        s.commit()

    # 3. Customer A sees ONLY env.prod_sku (times_ordered=2); never OOS, never CANCELLED, never Customer B's items
    r_fa = c.get(
        f"/api/v1/storefront/account/frequent-items?location_id={env.loc_a_pub}&limit=8",
        headers=env.customer_a,
    )
    assert r_fa.status_code == 200, r_fa.text
    items_a = r_fa.json()
    assert [it["sku"] for it in items_a] == [env.prod_sku]
    assert items_a[0]["times_ordered"] == 2
    assert items_a[0]["last_ordered_at"]
    for forbidden in ("cost_price", "cost_price_vnd", "margin", "supplier", "supplier_id", "wac"):
        assert forbidden not in items_a[0]

    # 4. Customer B sees ONLY SKU-FREQ-B (times_ordered=1); never Customer A's items
    r_fb = c.get(
        f"/api/v1/storefront/account/frequent-items?location_id={env.loc_a_pub}&limit=8",
        headers=env.customer_b,
    )
    assert r_fb.status_code == 200, r_fb.text
    items_b = r_fb.json()
    assert [it["sku"] for it in items_b] == ["SKU-FREQ-B"]
    assert items_b[0]["times_ordered"] == 1
    for forbidden in ("cost_price", "cost_price_vnd", "margin", "supplier", "supplier_id", "wac"):
        assert forbidden not in items_b[0]
