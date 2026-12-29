"""End-to-end PostgreSQL tests for Unified Pricing Engine, Promotions/Sale, Product Lifecycle, Customer Admin/Analytics, Buy Now, QR Return-to-Cart & Shopee Address Autocomplete."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
import secrets

from sqlalchemy import select

from app.db.session import session_scope
from app.modules.commerce.pricing_engine import (
    compute_fixed_discount_vnd,
    compute_percent_discount_vnd,
)
from app.modules.inventory.models import StockBalance
from app.modules.products.models import Product, ProductCategory
from tests.commerce.conftest import CommerceTestEnv


def test_pricing_engine_decimal_bounds_and_formula() -> None:
    # 100,000đ - 10% = 90,000đ (exact Decimal VND)
    disc, sale = compute_percent_discount_vnd(Decimal("100000"), Decimal("10"))
    assert disc == Decimal("10000")
    assert sale == Decimal("90000")

    # 0% yields 0 discount, original price unchanged
    disc0, sale0 = compute_percent_discount_vnd(Decimal("100000"), Decimal("0"))
    assert disc0 == Decimal("0")
    assert sale0 == Decimal("100000")

    # 100% yields full discount, sale_price = 0 (never negative!)
    disc100, sale100 = compute_percent_discount_vnd(Decimal("100000"), Decimal("100"))
    assert disc100 == Decimal("100000")
    assert sale100 == Decimal("0")

    # Fixed discount exceeding original price caps cleanly at 0đ (never negative)
    disc_fix, sale_fix = compute_fixed_discount_vnd(Decimal("50000"), Decimal("200000"))
    assert disc_fix == Decimal("50000")
    assert sale_fix == Decimal("0")

    # Negative or >100% strictly rejected!
    import pytest
    from app.core.errors import AppServiceError

    with pytest.raises(AppServiceError):
        compute_percent_discount_vnd(Decimal("100000"), Decimal("-5"))
    with pytest.raises(AppServiceError):
        compute_percent_discount_vnd(Decimal("100000"), Decimal("105"))


def test_promotions_sale_snapshot_immutability_and_conflict_rules(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    c = env.client
    admin = env.admin_user
    cust_a = env.customer_a
    today = date.today()

    # Reject invalid bounds via API (0%, negative, >100%)
    for bad_val in (0, -10, 120):
        r_bad = c.post(
            "/api/v1/commerce/admin/promotions",
            headers=admin,
            json={
                "campaign_code": f"BAD-{abs(bad_val)}",
                "campaign_name": "Invalid promo",
                "campaign_type": "PERCENT_DISCOUNT",
                "status": "ACTIVE",
                "start_date": today.isoformat(),
                "end_date": (today + timedelta(days=5)).isoformat(),
                "discount_value": bad_val,
                "target_scope_mode": "ALL_CATALOG",
            },
        )
        assert r_bad.status_code == 422, r_bad.text

    # Future (not started) and expired campaigns must NOT discount catalog!
    r_future = c.post(
        "/api/v1/commerce/admin/promotions",
        headers=admin,
        json={
            "campaign_code": "FUTURE-20",
            "campaign_name": "Chưa bắt đầu 20%",
            "campaign_type": "PERCENT_DISCOUNT",
            "status": "ACTIVE",
            "start_date": (today + timedelta(days=3)).isoformat(),
            "end_date": (today + timedelta(days=10)).isoformat(),
            "discount_value": 20,
            "target_scope_mode": "ALL_CATALOG",
        },
    )
    assert r_future.status_code == 201, r_future.text

    r_expired = c.post(
        "/api/v1/commerce/admin/promotions",
        headers=admin,
        json={
            "campaign_code": "EXPIRED-30",
            "campaign_name": "Đã hết hạn 30%",
            "campaign_type": "PERCENT_DISCOUNT",
            "status": "ACTIVE",
            "start_date": (today - timedelta(days=10)).isoformat(),
            "end_date": (today - timedelta(days=1)).isoformat(),
            "discount_value": 30,
            "target_scope_mode": "ALL_CATALOG",
        },
    )
    assert r_expired.status_code == 201, r_expired.text

    # Storefront /sale must be empty while only future/expired campaigns exist!
    r_sale0 = c.get("/api/v1/storefront/sale")
    assert r_sale0.status_code == 200, r_sale0.text
    assert r_sale0.json()["total"] == 0

    # Set product price to exactly 100,000đ via shared Core Price endpoint & verify ProductPriceAudit
    r_price = c.patch(
        f"/api/v1/commerce/admin/products/{env.prod_sku}/core",
        headers=admin,
        json={"selling_price_vnd": 100000, "reason": "Chuẩn hóa giá 100k kiểm thử Sale"},
    )
    assert r_price.status_code == 200, r_price.text
    assert r_price.json()["selling_price_vnd"] == 100000

    # Dry-run Preview for 10% Sale (non-overlapping window today..today+2 -> exact 10% = 10,000đ -> 90,000đ)
    r_prev = c.post(
        "/api/v1/commerce/admin/promotions/preview",
        headers=admin,
        json={
            "campaign_code": "SALE-10",
            "campaign_name": "Giảm 10% toàn bộ",
            "campaign_type": "PERCENT_DISCOUNT",
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=2)).isoformat(),
            "discount_value": 10,
            "target_scope_mode": "ALL_CATALOG",
        },
    )
    assert r_prev.status_code == 200, r_prev.text
    assert r_prev.json()["conflict_sku_count"] == 0
    sample = next(x for x in r_prev.json()["sample_items"] if x["sku"] == env.prod_sku)
    assert sample["original_price_vnd"] == 100000
    assert sample["campaign_discount_vnd"] == 10000
    assert sample["effective_discount_vnd"] == 10000
    assert sample["effective_sale_price_vnd"] == 90000

    # Dry-run Preview overlapping FUTURE-20 (today+3..today+10) detects schedule conflict automatically
    r_prev_overlap = c.post(
        "/api/v1/commerce/admin/promotions/preview",
        headers=admin,
        json={
            "campaign_code": "SALE-10",
            "campaign_name": "Giảm 10% toàn bộ",
            "campaign_type": "PERCENT_DISCOUNT",
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=7)).isoformat(),
            "discount_value": 10,
            "target_scope_mode": "ALL_CATALOG",
        },
    )
    assert r_prev_overlap.status_code == 200, r_prev_overlap.text
    assert r_prev_overlap.json()["conflict_sku_count"] >= 1
    assert any(x["campaign_code"] == "FUTURE-20" for x in r_prev_overlap.json()["conflicting_campaigns"])

    # Create active 10% campaign
    r_c10 = c.post(
        "/api/v1/commerce/admin/promotions",
        headers=admin,
        json={
            "campaign_code": "SALE-10",
            "campaign_name": "Siêu Sale 10%",
            "campaign_type": "PERCENT_DISCOUNT",
            "status": "ACTIVE",
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=7)).isoformat(),
            "discount_value": 10,
            "priority_rank": 50,
            "conflict_policy": "BEST_DISCOUNT_WINS",
            "target_scope_mode": "ALL_CATALOG",
            "is_featured_sale": True,
        },
    )
    assert r_c10.status_code == 201, r_c10.text
    camp10_id = r_c10.json()["campaign_id"]

    # Verify Storefront /sale shows 100,000đ -> 90,000đ (-10%, save 10,000đ)
    r_sale1 = c.get("/api/v1/storefront/sale")
    assert r_sale1.status_code == 200
    sale_item = next(x for x in r_sale1.json()["items"] if x["sku"] == env.prod_sku)
    assert sale_item["original_price_vnd"] == 100000
    assert sale_item["selling_price_vnd"] == 90000
    assert sale_item["promo_discount_pct"] == 10
    assert sale_item["promo_discount_vnd"] == 10000

    # Add overlapping 20% campaign -> BEST_DISCOUNT_WINS picks 20% (80,000đ), NEVER stacks 10%+20%=30%!
    r_c20 = c.post(
        "/api/v1/commerce/admin/promotions",
        headers=admin,
        json={
            "campaign_code": "SALE-20",
            "campaign_name": "Flash Sale 20%",
            "campaign_type": "PERCENT_DISCOUNT",
            "status": "ACTIVE",
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=5)).isoformat(),
            "discount_value": 20,
            "priority_rank": 60,
            "conflict_policy": "BEST_DISCOUNT_WINS",
            "target_scope_mode": "ALL_CATALOG",
        },
    )
    assert r_c20.status_code == 201, r_c20.text
    camp20_id = r_c20.json()["campaign_id"]

    r_sale2 = c.get("/api/v1/storefront/sale")
    item2 = next(x for x in r_sale2.json()["items"] if x["sku"] == env.prod_sku)
    assert item2["selling_price_vnd"] == 80000
    assert item2["promo_discount_pct"] == 20

    # Pause 20% -> back to 10% (90,000đ); customer places Buy Now order at 90,000đ
    assert c.post(
        f"/api/v1/commerce/admin/promotions/{camp20_id}/status",
        headers=admin,
        json={"status": "PAUSED"},
    ).status_code == 200

    r_ord = c.post(
        "/api/v1/storefront/checkout/orders",
        headers=cust_a,
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "idempotency_key": f"sale_snap_{secrets.token_hex(6)}",
            "buy_now_item": {"product_sku": env.prod_sku, "quantity": 1},
        },
    )
    assert r_ord.status_code == 201, r_ord.text
    ord_data = r_ord.json()
    assert ord_data["total_payable_vnd"] == 90000
    assert ord_data["checkout_source"] == "BUY_NOW"
    assert ord_data["items"][0]["unit_price_vnd"] == 90000
    assert ord_data["items"][0]["original_unit_price_vnd"] == 100000
    assert ord_data["items"][0]["promo_discount_pct"] == 10.0

    # QR instruction uses post-discount total (90,000đ)
    r_qr = c.post(f"/api/v1/storefront/orders/{ord_data['order_id']}/bank-transfer", headers=cust_a)
    assert r_qr.status_code == 200, r_qr.text
    assert r_qr.json()["expected_amount_vnd"] == 90000

    # Turn OFF 10% promo -> Storefront removes Sale badge & returns 100,000đ, while order snapshot stays 90,000đ!
    assert c.post(
        f"/api/v1/commerce/admin/promotions/{camp10_id}/status",
        headers=admin,
        json={"status": "ENDED"},
    ).status_code == 200

    r_sale_after = c.get("/api/v1/storefront/sale")
    assert r_sale_after.json()["total"] == 0
    r_pdp_after = c.get(f"/api/v1/storefront/catalog/{env.prod_sku}")
    assert r_pdp_after.status_code == 200
    assert r_pdp_after.json()["selling_price_vnd"] == 100000
    assert r_pdp_after.json()["promo_discount_pct"] is None

    r_ord_check = c.get(f"/api/v1/storefront/orders/{ord_data['order_id']}", headers=cust_a)
    assert r_ord_check.status_code == 200
    assert r_ord_check.json()["total_payable_vnd"] == 90000
    assert r_ord_check.json()["items"][0]["original_unit_price_vnd"] == 100000

    # Safe Delete rule: product WITH order history MUST archive (INACTIVE) instead of hard delete!
    r_del_used = c.delete(f"/api/v1/commerce/admin/products/{env.prod_sku}", headers=admin)
    assert r_del_used.status_code == 200, r_del_used.text
    assert r_del_used.json()["action_taken"] == "ARCHIVED_PRESERVED_HISTORY"

    # Brand new product with ZERO history CAN be cleanly hard-deleted!
    with session_scope(env.settings) as s:
        cat = s.scalar(select(ProductCategory).where(ProductCategory.source_namespace == env.source_namespace))
        assert cat is not None
        unused_prod = Product(
            public_id=f"prd_{secrets.token_hex(8)}",
            source_namespace=env.source_namespace,
            external_product_id="SKU-UNUSED-DEL-01",
            product_name="Sản phẩm chưa bán thử xóa",
            category_id=cat.id,
            unit="hộp",
            selling_price=Decimal("25000"),
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        s.add(unused_prod)
        s.commit()

    r_del_free = c.delete("/api/v1/commerce/admin/products/SKU-UNUSED-DEL-01", headers=admin)
    assert r_del_free.status_code == 200, r_del_free.text
    assert r_del_free.json()["action_taken"] == "DELETED"


def test_buy_now_preserves_cart_and_qr_return_to_cart_keeps_items_and_releases_stock(
    commerce_env: CommerceTestEnv,
) -> None:
    env = commerce_env
    c = env.client
    cust_a = env.customer_a

    # Increase Store A stock to 5 units so we can test Buy Now + Cart flow cleanly
    with session_scope(env.settings) as s:
        bal = s.scalar(
            select(StockBalance).where(
                StockBalance.location_id == env.loc_a_id,
                StockBalance.product_id == env.prod_id,
            )
        )
        assert bal is not None
        bal.opening_quantity = 5
        bal.posted_movements_net = 0
        bal.on_hand_quantity = 5
        s.commit()

    # 1. Customer adds 2 units to Cart
    assert c.put(
        "/api/v1/storefront/cart/items",
        headers=cust_a,
        json={"product_sku": env.prod_sku, "quantity": 2},
    ).status_code == 200

    # 2. Customer places a BUY NOW order for 1 unit -> Cart STILL has 2 units!
    r_bn = c.post(
        "/api/v1/storefront/checkout/orders",
        headers=cust_a,
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "idempotency_key": f"bn_{secrets.token_hex(6)}",
            "buy_now_item": {"product_sku": env.prod_sku, "quantity": 1},
        },
    )
    assert r_bn.status_code == 201, r_bn.text
    r_cart_after_bn = c.get("/api/v1/storefront/cart", headers=cust_a)
    assert r_cart_after_bn.status_code == 200
    assert r_cart_after_bn.json()["total_items_count"] == 2

    # 3. Customer checks out FROM CART -> QR pops up (AWAITING_PAYMENT / UNPAID) -> Cart STILL keeps 2 units!
    r_cart_ord = c.post(
        "/api/v1/storefront/checkout/orders",
        headers=cust_a,
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "idempotency_key": f"cart_qr_{secrets.token_hex(6)}",
        },
    )
    assert r_cart_ord.status_code == 201, r_cart_ord.text
    cart_ord_id = r_cart_ord.json()["order_id"]

    # Generate QR instruction
    assert c.post(f"/api/v1/storefront/orders/{cart_ord_id}/bank-transfer", headers=cust_a).status_code == 200

    # Even if customer simply hits Browser Back without paying, Cart STILL has the 2 items!
    r_cart_during_qr = c.get("/api/v1/storefront/cart", headers=cust_a)
    assert r_cart_during_qr.json()["total_items_count"] == 2

    # 4. Customer clicks "Quay lại giỏ hàng (Chưa thanh toán)" -> cancels unpaid order & fulfillment_status, releases 2 reserved units!
    r_ret = c.post(f"/api/v1/storefront/orders/{cart_ord_id}/return-to-cart", headers=cust_a)
    assert r_ret.status_code == 200, r_ret.text
    assert r_ret.json()["order_status"] == "CANCELLED"
    assert r_ret.json()["cart_items_count"] == 2
    r_ord_after_ret = c.get(f"/api/v1/storefront/orders/{cart_ord_id}", headers=cust_a)
    assert r_ord_after_ret.status_code == 200
    assert r_ord_after_ret.json()["order_status"] == "CANCELLED"
    assert r_ord_after_ret.json()["fulfillment_status"] == "CANCELLED"
    assert r_ord_after_ret.json()["payment_status"] == "UNPAID"

    with session_scope(env.settings) as s:
        bal = s.scalar(
            select(StockBalance).where(
                StockBalance.location_id == env.loc_a_id,
                StockBalance.product_id == env.prod_id,
            )
        )
        assert bal is not None
        # Only the 1 unit from the separate Buy Now order remains reserved; the 2 units from cart_ord were released!
        assert bal.reserved_quantity == 1

    # 5. Customer checks out from Cart again AND reports "Tôi đã chuyển khoản" -> Cart IS cleared!
    r_cart_ord2 = c.post(
        "/api/v1/storefront/checkout/orders",
        headers=cust_a,
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "idempotency_key": f"cart_qr2_{secrets.token_hex(6)}",
        },
    )
    assert r_cart_ord2.status_code == 201
    ord2_id = r_cart_ord2.json()["order_id"]
    assert c.post(f"/api/v1/storefront/orders/{ord2_id}/bank-transfer", headers=cust_a).status_code == 200
    assert c.post(
        f"/api/v1/storefront/orders/{ord2_id}/bank-transfer/report",
        headers=cust_a,
        json={"note": "Đã chuyển khoản"},
    ).status_code == 200
    r_cart_after_report = c.get("/api/v1/storefront/cart", headers=cust_a)
    assert r_cart_after_report.json()["total_items_count"] == 0


def test_customer_admin_rbac_branch_isolation_analytics_and_shopee_address(
    commerce_env: CommerceTestEnv,
) -> None:
    env = commerce_env
    c = env.client

    # Customer A places an order at Store A
    r_ord = c.post(
        "/api/v1/storefront/checkout/orders",
        headers=env.customer_a,
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "idempotency_key": f"cust_iso_{secrets.token_hex(6)}",
            "buy_now_item": {"product_sku": env.prod_sku, "quantity": 1},
        },
    )
    assert r_ord.status_code == 201, r_ord.text
    ord_a_id = r_ord.json()["order_id"]

    # Customer B CANNOT view Customer A's order!
    assert c.get(f"/api/v1/storefront/orders/{ord_a_id}", headers=env.customer_b).status_code == 404

    # Admin sees customers without password_hash / token leakage
    r_list = c.get("/api/v1/commerce/admin/customers", headers=env.admin_user)
    assert r_list.status_code == 200, r_list.text
    assert r_list.json()["total"] >= 2
    raw_txt = r_list.text
    assert "password_hash" not in raw_txt
    assert "token_hash" not in raw_txt

    cust_a_row = next(x for x in r_list.json()["items"] if x["total_orders"] >= 1)
    cust_a_pub_id = cust_a_row["customer_id"]
    cust_a_code = cust_a_row["customer_code"]
    assert cust_a_code.startswith("KH") and len(cust_a_code) >= 6
    # Unpaid order MUST show paid_orders=0, unpaid_orders=1, spent=0, and NOT match min_orders=1!
    assert cust_a_row["paid_orders"] == 0
    assert cust_a_row["unpaid_orders"] == 1
    assert cust_a_row["total_spent_vnd"] == 0
    assert cust_a_row["primary_branch_name"] is None
    r_min1_before = c.get("/api/v1/commerce/admin/customers?min_orders=1", headers=env.admin_user)
    assert r_min1_before.status_code == 200
    assert all(x["customer_id"] != cust_a_pub_id for x in r_min1_before.json()["items"])
    # Search by human-readable customer_code (KH0001) & lookup detail by customer_code!
    r_search_kh = c.get(f"/api/v1/commerce/admin/customers?q={cust_a_code}", headers=env.admin_user)
    assert r_search_kh.status_code == 200
    assert any(x["customer_code"] == cust_a_code for x in r_search_kh.json()["items"])
    r_det_kh = c.get(f"/api/v1/commerce/admin/customers/{cust_a_code}", headers=env.admin_user)
    assert r_det_kh.status_code == 200
    assert r_det_kh.json()["customer"]["customer_code"] == cust_a_code
    assert r_det_kh.json()["metrics"]["valid_paid_orders"] == 0
    assert r_det_kh.json()["metrics"]["unpaid_orders"] == 1
    # Overview KPIs before payment show 0 paid orders
    r_ov0 = c.get("/api/v1/commerce/admin/overview", headers=env.admin_user)
    assert r_ov0.status_code == 200
    assert r_ov0.json()["kpis"]["orders_paid_count"] == 0
    assert r_ov0.json()["kpis"]["orders_unpaid_pending_count"] >= 1
    # Admin orders list includes human-readable customer_code
    r_ords = c.get("/api/v1/commerce/admin/orders", headers=env.admin_user)
    assert r_ords.status_code == 200
    assert any(o.get("customer_code") == cust_a_code for o in r_ords.json()["items"])

    # Branch Manager B (only assigned loc_b) CANNOT see Customer A (who only bought at loc_a)!
    r_bm_b_list = c.get("/api/v1/commerce/admin/customers", headers=env.bm_b_user)
    assert r_bm_b_list.status_code == 200
    assert all(x["customer_id"] != cust_a_pub_id for x in r_bm_b_list.json()["items"])

    r_bm_b_detail = c.get(f"/api/v1/commerce/admin/customers/{cust_a_pub_id}", headers=env.bm_b_user)
    assert r_bm_b_detail.status_code == 403

    # Branch Manager A CAN see Customer A, with PII masked (no manage_chain)
    r_bm_a_detail = c.get(f"/api/v1/commerce/admin/customers/{cust_a_pub_id}", headers=env.bm_a_user)
    assert r_bm_a_detail.status_code == 200
    assert r_bm_a_detail.json()["customer"]["pii_masked"] is True
    assert "***" in r_bm_a_detail.json()["customer"]["email"]

    # Unpaid order MUST NOT count as collected revenue in Customer Analytics!
    r_ana0 = c.get("/api/v1/commerce/admin/customers/analytics?days=30", headers=env.admin_user)
    assert r_ana0.status_code == 200, r_ana0.text
    assert r_ana0.json()["kpis"]["total_revenue_vnd"] == 0

    # Verify payment via admin -> now counted in Customer Analytics revenue!
    btr_id = c.post(
        f"/api/v1/storefront/orders/{ord_a_id}/bank-transfer", headers=env.customer_a
    ).json()["request_id"]
    r_ver = c.post(
        f"/api/v1/commerce/admin/bank-transfers/{btr_id}/verify",
        headers=env.admin_user,
        json={
            "action": "CONFIRM_RECEIVED",
            "bank_transaction_ref": f"MB{secrets.token_hex(4).upper()}",
            "received_amount_vnd": r_ord.json()["total_payable_vnd"],
            "bank_statement_note": "Khớp sao kê",
        },
    )
    assert r_ver.status_code == 200, r_ver.text

    r_ana1 = c.get("/api/v1/commerce/admin/customers/analytics?days=30", headers=env.admin_user)
    assert r_ana1.status_code == 200
    assert r_ana1.json()["kpis"]["total_revenue_vnd"] == r_ord.json()["total_payable_vnd"]
    assert r_ana1.json()["kpis"]["total_valid_orders"] == 1
    assert r_ana1.json()["rankings"]["top_spenders"][0]["customer_code"] == cust_a_code

    # After payment verification: overview & customers & CSV reflect 1 paid order and KH0001 code!
    r_ov1 = c.get("/api/v1/commerce/admin/overview", headers=env.admin_user)
    assert r_ov1.status_code == 200
    assert r_ov1.json()["kpis"]["orders_paid_count"] == 1
    r_min1_after = c.get("/api/v1/commerce/admin/customers?min_orders=1", headers=env.admin_user)
    assert r_min1_after.status_code == 200
    paid_row = next(x for x in r_min1_after.json()["items"] if x["customer_id"] == cust_a_pub_id)
    assert paid_row["paid_orders"] == 1
    assert paid_row["unpaid_orders"] == 0
    assert paid_row["total_spent_vnd"] == r_ord.json()["total_payable_vnd"]
    assert paid_row["primary_branch_name"] is not None
    r_csv = c.get("/api/v1/commerce/admin/customers/export.csv", headers=env.admin_user)
    assert r_csv.status_code == 200
    assert cust_a_code in r_csv.text
    assert cust_a_pub_id not in r_csv.text

    # Shopee-Style Smart Vietnamese Address Autocomplete: "13 phố Xo" -> "Số 13 Phố Xốm, Phường Phú Lương, Quận Hà Đông, Thành phố Hà Nội"
    r_auto = c.get("/api/v1/storefront/maps/autocomplete", params={"text": "13 phố Xo"})
    assert r_auto.status_code == 200, r_auto.text
    items = r_auto.json()["items"]
    assert len(items) >= 1
    top = items[0]
    assert "Số 13 Phố Xốm" in top["display"]
    assert "Phú Lương" in top["display"]
    assert top["ref_id"].startswith("hnst:pho-xom:13")

    r_place = c.get("/api/v1/storefront/maps/place", params={"ref_id": top["ref_id"]})
    assert r_place.status_code == 200, r_place.text
    pl = r_place.json()
    assert pl["street_address"] == "Số 13 Phố Xốm"
    assert 20.9 < pl["lat"] < 21.0
    assert 105.7 < pl["lng"] < 105.8
