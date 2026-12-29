"""PostgreSQL integration tests for Admin Shop Voucher Issuance, Storefront Claim Wallet & Checkout Deduction.

Verifies:
1. Admin issues limited-quantity, exact time-window voucher with 3D icon preset & branch RBAC isolation.
2. Customers claim atomically up to `total_claim_limit`; next customer gets 409 VOUCHER_EXHAUSTED.
3. Exhausted voucher stays visible while `now < ends_at` with `is_exhausted=True`, `claim_state='EXHAUSTED'`,
   and ZERO quantity-leaking fields in any public response.
4. Expired voucher (`now >= ends_at`) auto-disappears completely from storefront and returns 410 VOUCHER_EXPIRED on claim.
5. Saved voucher deducts exact VND at checkout preview & order placement, transitions to REDEEMED,
   prevents duplicate use, restores to SAVED upon unpaid cancellation, and increments redeemed counters exactly once on payment.
6. Custom icon upload validates magic bytes, rejects SVG/HTML (415) and >2MB payloads (413).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import io
import json
import secrets

from PIL import Image
from sqlalchemy import select

from app.db.session import session_scope
from app.modules.commerce.models import CommerceBankTransferRequest, CommerceOrder, StorefrontCustomerVoucher
from app.modules.marketing.models import MarketingCampaign, MarketingCoupon
from tests.commerce.conftest import CommerceTestEnv

_FORBIDDEN_PUBLIC_KEYS = (
    "usage_remaining",
    "total_claim_limit",
    "claimed_count",
    "redeemed_count",
    "max_redemptions",
    "usage_limit_total",
    "redeemed_orders_count",
    "remaining_claim_count",
)


def _assert_no_leaked_counts(payload: object) -> None:
    dumped = json.dumps(payload)
    for key in _FORBIDDEN_PUBLIC_KEYS:
        assert key not in dumped, f"Forbidden quantity key {key!r} leaked in public payload!"


def _register_customer(env: CommerceTestEnv, *, prefix: str, full_name: str) -> dict[str, str]:
    r = env.client.post(
        "/api/v1/storefront/auth/register",
        json={
            "email": f"{prefix}_{secrets.token_hex(4)}@example.com",
            "password": "CustomerPassword123!",
            "full_name": full_name,
            "phone": "0901234567",
        },
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGBA", (64, 64), (21, 128, 61, 255))
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_voucher_issuance_claim_exhausted_expiry_checkout_and_unpaid_restore(
    commerce_env: CommerceTestEnv,
) -> None:
    env = commerce_env
    c = env.client
    now = datetime.now(timezone.utc)
    starts_at = (now - timedelta(minutes=10)).isoformat()
    ends_at = (now + timedelta(hours=4)).isoformat()

    # 1. Branch manager RBAC checks
    r_bm_all = c.post(
        "/api/v1/commerce/admin/vouchers",
        headers=env.bm_a_user,
        json={
            "coupon_code": "BMALL10K",
            "title": "BM cố tạo toàn chuỗi",
            "campaign_type": "FIXED_AMOUNT_DISCOUNT",
            "discount_value": 10000,
            "min_order_subtotal_vnd": 50000,
            "total_claim_limit": 5,
            "starts_at": starts_at,
            "ends_at": ends_at,
            "icon_key": "gold-cash",
            "location_scope_mode": "ALL_LOCATIONS",
        },
    )
    assert r_bm_all.status_code == 403, r_bm_all.text

    r_bm_other = c.post(
        "/api/v1/commerce/admin/vouchers",
        headers=env.bm_a_user,
        json={
            "coupon_code": "BMOTHER10K",
            "title": "BM A cố tạo cho B",
            "campaign_type": "FIXED_AMOUNT_DISCOUNT",
            "discount_value": 10000,
            "min_order_subtotal_vnd": 50000,
            "total_claim_limit": 5,
            "starts_at": starts_at,
            "ends_at": ends_at,
            "icon_key": "gold-cash",
            "location_scope_mode": "SELECTED_LOCATIONS",
            "location_ids": [env.loc_b_pub],
        },
    )
    assert r_bm_other.status_code == 403, r_bm_other.text

    # 2. Admin issues limited voucher (total_claim_limit=2) with 3D flash-lightning icon
    r_create = c.post(
        "/api/v1/commerce/admin/vouchers",
        headers=env.admin_user,
        json={
            "coupon_code": "FLASH35K",
            "title": "Flash giảm 35K đơn từ 100K",
            "description": "Áp dụng khung giờ vàng",
            "campaign_type": "FIXED_AMOUNT_DISCOUNT",
            "discount_value": 35000,
            "min_order_subtotal_vnd": 100000,
            "total_claim_limit": 2,
            "starts_at": starts_at,
            "ends_at": ends_at,
            "icon_key": "flash-lightning",
            "is_public_listed": True,
            "is_flash": True,
            "location_scope_mode": "ALL_LOCATIONS",
        },
    )
    assert r_create.status_code == 201, r_create.text
    created = r_create.json()
    coupon_pub_id = created["coupon_id"]
    assert created["coupon_code"] == "FLASH35K"
    assert created["total_claim_limit"] == 2
    assert created["claimed_count"] == 0
    assert created["remaining_claim_count"] == 2
    assert created["icon_url"] == "/images/voucher-icons/flash-lightning.webp"
    assert created["runtime_state"] == "RUNNING"

    # 3. Three customers: 2 claim successfully, 3rd receives 409 VOUCHER_EXHAUSTED
    cust1 = _register_customer(env, prefix="v1", full_name="Khách Một")
    cust2 = _register_customer(env, prefix="v2", full_name="Khách Hai")
    cust3 = _register_customer(env, prefix="v3", full_name="Khách Ba")

    r_cl1 = c.post("/api/v1/storefront/vouchers/FLASH35K/claim", headers=cust1)
    assert r_cl1.status_code == 200, r_cl1.text
    assert r_cl1.json()["claim_state"] == "SAVED"
    _assert_no_leaked_counts(r_cl1.json())

    # Idempotent repeat claim by Customer 1 does NOT consume a second slot
    r_cl1_again = c.post("/api/v1/storefront/vouchers/FLASH35K/claim", headers=cust1)
    assert r_cl1_again.status_code == 200, r_cl1_again.text
    assert r_cl1_again.json()["claim_state"] == "SAVED"

    r_cl2 = c.post("/api/v1/storefront/vouchers/FLASH35K/claim", headers=cust2)
    assert r_cl2.status_code == 200, r_cl2.text
    assert r_cl2.json()["claim_state"] == "SAVED"

    # Customer 3 hits cap -> 409 VOUCHER_EXHAUSTED
    r_cl3 = c.post("/api/v1/storefront/vouchers/FLASH35K/claim", headers=cust3)
    assert r_cl3.status_code == 409, r_cl3.text
    assert r_cl3.json()["error_code"] == "VOUCHER_EXHAUSTED"

    # 4. Exhausted voucher stays visible to Customer 3 & guests with EXHAUSTED state and ZERO count leaks
    for hdr in (cust3, {}):
        r_pub = c.get(f"/api/v1/storefront/vouchers?subtotal_vnd=200000&location_id={env.loc_a_pub}", headers=hdr)
        assert r_pub.status_code == 200, r_pub.text
        body = r_pub.json()
        _assert_no_leaked_counts(body)
        card = next((v for v in body["vouchers"] if v["coupon_code"] == "FLASH35K"), None)
        assert card is not None
        assert card["is_exhausted"] is True
        assert card["claim_state"] == "EXHAUSTED"
        assert card["is_best_choice"] is False
        assert card["icon_url"] == "/images/voucher-icons/flash-lightning.webp"

    # Meanwhile Customer 1 still sees SAVED & is_exhausted=False, and sees it in account/vouchers
    r_pub1 = c.get(f"/api/v1/storefront/vouchers?subtotal_vnd=200000&location_id={env.loc_a_pub}", headers=cust1)
    assert r_pub1.status_code == 200, r_pub1.text
    _assert_no_leaked_counts(r_pub1.json())
    card1 = next(v for v in r_pub1.json()["vouchers"] if v["coupon_code"] == "FLASH35K")
    assert card1["claim_state"] == "SAVED"
    assert card1["is_exhausted"] is False
    assert card1["estimated_discount_vnd"] == 35000

    r_acct1 = c.get("/api/v1/storefront/account/vouchers", headers=cust1)
    assert r_acct1.status_code == 200, r_acct1.text
    _assert_no_leaked_counts(r_acct1.json())
    assert [v["coupon_code"] for v in r_acct1.json()["saved"]] == ["FLASH35K"]

    r_acct3 = c.get("/api/v1/storefront/account/vouchers", headers=cust3)
    assert r_acct3.status_code == 200, r_acct3.text
    assert r_acct3.json()["saved"] == []

    # 5. Customer 3 typing exhausted code directly at checkout is rejected; Customer 1 applies & places order
    # Ensure sufficient sellable stock at loc_a for multiple test orders
    from app.modules.inventory.models import StockBalance
    with session_scope(env.settings) as s:
        sb = s.scalar(
            select(StockBalance).where(
                StockBalance.source_namespace == env.source_namespace,
                StockBalance.location_id == env.loc_a_id,
                StockBalance.product_id == env.prod_id,
            )
        )
        if sb is not None:
            sb.opening_quantity = 25
            sb.posted_movements_net = 0
            sb.on_hand_quantity = 25
            s.commit()

    assert c.put("/api/v1/storefront/cart/items", headers=cust3, json={"product_sku": env.prod_sku, "quantity": 2}).status_code == 200
    r_prev3 = c.post(
        "/api/v1/storefront/checkout/preview",
        headers=cust3,
        json={"location_id": env.loc_a_pub, "fulfillment_mode": "PICKUP_IN_STOCK", "coupon_code": "FLASH35K"},
    )
    assert r_prev3.status_code == 200, r_prev3.text
    assert r_prev3.json()["coupon_applied"] is None
    assert r_prev3.json()["discount_vnd"] == 0
    assert "hết số lượng" in (r_prev3.json()["coupon_message_vi"] or "").lower()

    assert c.put("/api/v1/storefront/cart/items", headers=cust1, json={"product_sku": env.prod_sku, "quantity": 2}).status_code == 200
    r_prev1 = c.post(
        "/api/v1/storefront/checkout/preview",
        headers=cust1,
        json={"location_id": env.loc_a_pub, "fulfillment_mode": "PICKUP_IN_STOCK", "coupon_code": "FLASH35K"},
    )
    assert r_prev1.status_code == 200, r_prev1.text
    prev1 = r_prev1.json()
    assert prev1["coupon_applied"] == "FLASH35K"
    assert prev1["discount_vnd"] == 35000
    assert prev1["total_payable_vnd"] == prev1["subtotal_vnd"] - 35000 + prev1["tax_vnd"] + prev1["shipping_fee_vnd"]

    r_ord1 = c.post(
        "/api/v1/storefront/checkout/orders",
        headers=cust1,
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "payment_method": "BANK_TRANSFER_MANUAL",
            "coupon_code": "FLASH35K",
            "expected_total_vnd": prev1["total_payable_vnd"],
            "idempotency_key": f"idem_{secrets.token_hex(6)}",
        },
    )
    assert r_ord1.status_code == 201, r_ord1.text
    ord1 = r_ord1.json()
    assert ord1["coupon_code"] == "FLASH35K"
    assert ord1["discount_vnd"] == 35000
    assert ord1["total_payable_vnd"] == prev1["total_payable_vnd"]

    # Wallet now marks Customer 1's voucher as USED (preventing second order with same voucher)
    r_prev1_dup = c.post(
        "/api/v1/storefront/checkout/preview",
        headers=cust1,
        json={"location_id": env.loc_a_pub, "fulfillment_mode": "PICKUP_IN_STOCK", "coupon_code": "FLASH35K"},
    )
    assert r_prev1_dup.status_code == 200
    assert r_prev1_dup.json()["coupon_applied"] is None
    assert r_prev1_dup.json()["discount_vnd"] == 0

    # 6. Cancel unpaid order -> voucher automatically restores back to SAVED!
    r_cancel = c.post(f"/api/v1/storefront/orders/{ord1['order_id']}/cancel", headers=cust1)
    assert r_cancel.status_code == 200, r_cancel.text

    r_acct1_restored = c.get("/api/v1/storefront/account/vouchers", headers=cust1)
    assert r_acct1_restored.status_code == 200
    assert [v["coupon_code"] for v in r_acct1_restored.json()["saved"]] == ["FLASH35K"]

    # Place second order with the restored voucher & confirm bank transfer payment
    r_ord2 = c.post(
        "/api/v1/storefront/checkout/orders",
        headers=cust1,
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "payment_method": "BANK_TRANSFER_MANUAL",
            "coupon_code": "FLASH35K",
            "expected_total_vnd": prev1["total_payable_vnd"],
            "idempotency_key": f"idem_{secrets.token_hex(6)}",
        },
    )
    assert r_ord2.status_code == 201, r_ord2.text
    ord2 = r_ord2.json()
    r_bt = c.post(f"/api/v1/storefront/orders/{ord2['order_id']}/bank-transfer", headers=cust1)
    assert r_bt.status_code == 200, r_bt.text
    btr_id = r_bt.json()["request_id"]
    r_ver = c.post(
        f"/api/v1/commerce/admin/bank-transfers/{btr_id}/verify",
        headers=env.admin_user,
        json={
            "action": "CONFIRM_RECEIVED",
            "received_amount_vnd": ord2["total_payable_vnd"],
            "bank_transaction_ref": f"FT{secrets.token_hex(5).upper()}",
            "bank_statement_note": "Đã nhận đủ tiền thanh toán voucher",
        },
    )
    assert r_ver.status_code == 200, r_ver.text

    with session_scope(env.settings) as s:
        cp_db = s.scalar(select(MarketingCoupon).where(MarketingCoupon.public_id == coupon_pub_id))
        assert cp_db is not None
        assert int(cp_db.claimed_count) == 2
        assert int(cp_db.redeemed_count) == 1
        camp_db = s.get(MarketingCampaign, cp_db.campaign_id)
        assert camp_db is not None
        assert int(camp_db.redeemed_orders_count) == 1

    # 7. Expiry enforcement: once now >= ends_at, voucher disappears completely from storefront & claim returns 410!
    with session_scope(env.settings) as s:
        cp_db = s.scalar(select(MarketingCoupon).where(MarketingCoupon.public_id == coupon_pub_id))
        assert cp_db is not None
        cp_db.starts_at = now - timedelta(hours=3)
        cp_db.ends_at = now - timedelta(seconds=5)
        s.commit()

    r_after_exp = c.get(f"/api/v1/storefront/vouchers?subtotal_vnd=200000&location_id={env.loc_a_pub}", headers=cust3)
    assert r_after_exp.status_code == 200
    assert all(v["coupon_code"] != "FLASH35K" for v in r_after_exp.json()["vouchers"])

    r_cl_exp = c.post("/api/v1/storefront/vouchers/FLASH35K/claim", headers=cust3)
    assert r_cl_exp.status_code == 410, r_cl_exp.text
    assert r_cl_exp.json()["error_code"] == "VOUCHER_EXPIRED"


def test_admin_voucher_icon_upload_validation(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    c = env.client

    # Reject fake SVG script payload
    r_svg = c.post(
        "/api/v1/commerce/admin/vouchers/icon-upload",
        headers=env.admin_user,
        files={"file": ("evil.svg", b"<svg onload=alert(1)></svg>", "image/svg+xml")},
    )
    assert r_svg.status_code == 415, r_svg.text

    # Reject > 2 MB payload
    r_big = c.post(
        "/api/v1/commerce/admin/vouchers/icon-upload",
        headers=env.admin_user,
        files={"file": ("huge.png", b"\x89PNG" + b"\x00" * (2 * 1024 * 1024 + 64), "image/png")},
    )
    assert r_big.status_code == 413, r_big.text

    # Accept valid PNG and create voucher using custom icon
    r_ok = c.post(
        "/api/v1/commerce/admin/vouchers/icon-upload",
        headers=env.admin_user,
        files={"file": ("voucher-custom.png", _make_png_bytes(), "image/png")},
    )
    assert r_ok.status_code == 201, r_ok.text
    up = r_ok.json()
    assert up["url"].startswith("/api/v1/storefront/cms-media/")
    assert up["storefront_url"].startswith("/api/storefront/cms-media/")

    now = datetime.now(timezone.utc)
    r_v = c.post(
        "/api/v1/commerce/admin/vouchers",
        headers=env.admin_user,
        json={
            "coupon_code": "CUSTOMICON15",
            "title": "Voucher icon tự tải lên",
            "campaign_type": "PERCENT_DISCOUNT",
            "discount_value": 15,
            "max_discount_amount_vnd": 40000,
            "min_order_subtotal_vnd": 150000,
            "total_claim_limit": 10,
            "starts_at": (now - timedelta(minutes=5)).isoformat(),
            "ends_at": (now + timedelta(hours=2)).isoformat(),
            "icon_key": "custom",
            "custom_icon_url": up["url"],
            "location_scope_mode": "ALL_LOCATIONS",
        },
    )
    assert r_v.status_code == 201, r_v.text
    assert r_v.json()["icon_url"] == up["url"]

    r_pub = c.get("/api/v1/storefront/vouchers")
    assert r_pub.status_code == 200
    card = next(v for v in r_pub.json()["vouchers"] if v["coupon_code"] == "CUSTOMICON15")
    assert card["icon_url"] == up["storefront_url"]


def test_percent_voucher_all_catalog_capped_uncapped_and_product_category_scope(
    commerce_env: CommerceTestEnv,
) -> None:
    """Verify PERCENT_DISCOUNT vouchers across ALL_CATALOG (capped & uncapped), PRODUCT, and CATEGORY scopes."""
    from app.modules.commerce.models import CommerceProductProfile
    from app.modules.commerce.search_utils import invalidate_catalog_cache
    from app.modules.inventory.models import StockBalance
    from app.modules.products.models import InventoryItem, Product, ProductCategory

    env = commerce_env
    c = env.client
    now = datetime.now(timezone.utc)
    starts_at = (now - timedelta(minutes=10)).isoformat()
    ends_at = (now + timedelta(hours=6)).isoformat()

    # Seed two distinct categories & two in-stock priced products (100,000 VND & 150,000 VND)
    with session_scope(env.settings) as s:
        cat_drink = s.scalar(
            select(ProductCategory).where(
                ProductCategory.source_namespace == env.source_namespace,
                ProductCategory.name == "Đồ uống",
            )
        )
        if cat_drink is None:
            cat_drink = ProductCategory(
                source_namespace=env.source_namespace,
                name="Đồ uống",
                normalized_name="đồ uống",
                created_at=now,
                updated_at=now,
            )
            s.add(cat_drink)
        cat_home = s.scalar(
            select(ProductCategory).where(
                ProductCategory.source_namespace == env.source_namespace,
                ProductCategory.name == "Gia dụng nhà bếp",
            )
        )
        if cat_home is None:
            cat_home = ProductCategory(
                source_namespace=env.source_namespace,
                name="Gia dụng nhà bếp",
                normalized_name="gia dụng nhà bếp",
                created_at=now,
                updated_at=now,
            )
            s.add(cat_home)
        s.flush()

        def _make_prod(sku: str, name: str, cat_id: int, price: Decimal) -> tuple[str, str]:
            p = Product(
                public_id=f"prd_{secrets.token_hex(6)}",
                source_namespace=env.source_namespace,
                external_product_id=sku,
                product_name=name,
                category_id=cat_id,
                unit="chai",
                selling_price=price,
                cost_price=Decimal("40000"),
                currency="VND",
                status="ACTIVE",
                data_classification="DEMO_SYNTHETIC_DATA",
                created_at=now,
                updated_at=now,
            )
            s.add(p)
            s.flush()
            s.add(
                CommerceProductProfile(
                    source_namespace=env.source_namespace,
                    product_id=p.id,
                    slug=sku.lower(),
                    is_published_online=True,
                    is_featured=False,
                    allow_preorder=False,
                    min_order_qty=1,
                    max_order_qty=50,
                    qty_step=1,
                    min_shelf_life_days=0,
                    display_order=1,
                    published_at=now,
                    created_at=now,
                    updated_at=now,
                )
            )
            s.add(
                InventoryItem(
                    source_namespace=env.source_namespace,
                    product_id=p.id,
                    on_hand_quantity=50,
                    updated_at=now,
                )
            )
            s.add(
                StockBalance(
                    source_namespace=env.source_namespace,
                    location_id=env.loc_a_id,
                    product_id=p.id,
                    opening_quantity=50,
                    posted_movements_net=0,
                    on_hand_quantity=50,
                    reserved_quantity=0,
                    updated_at=now,
                )
            )
            return p.public_id, p.external_product_id

        drink_pub_id, drink_sku = _make_prod("SKU-PCT-DRINK", "Trà Ô Long Nhập Khẩu hộp 1L", cat_drink.id, Decimal("100000"))
        home_pub_id, home_sku = _make_prod("SKU-PCT-HOME", "Chảo Chống Dính Inox 24cm", cat_home.id, Decimal("150000"))
        s.commit()
        invalidate_catalog_cache(env.source_namespace)

    # 1. ALL_CATALOG 15% WITHOUT max cap -> on 200,000 VND (2 x 100k) discounts exact 30,000 VND
    r_all = c.post(
        "/api/v1/commerce/admin/vouchers",
        headers=env.admin_user,
        json={
            "coupon_code": "PCT15ALL",
            "title": "Giảm 15% toàn bộ sản phẩm",
            "campaign_type": "PERCENT_DISCOUNT",
            "discount_value": 15,
            "max_discount_amount_vnd": None,
            "min_order_subtotal_vnd": 0,
            "total_claim_limit": 20,
            "starts_at": starts_at,
            "ends_at": ends_at,
            "icon_key": "emerald-percent",
            "location_scope_mode": "ALL_LOCATIONS",
            "target_scope_mode": "ALL_CATALOG",
        },
    )
    assert r_all.status_code == 201, r_all.text
    all_v = r_all.json()
    assert all_v["target_scope_mode"] == "ALL_CATALOG"
    assert all_v["max_discount_amount_vnd"] is None
    assert all_v["discount_badge_vi"] == "-15%"

    cust = _register_customer(env, prefix="pctcust", full_name="Khách Giảm Phần Trăm")
    assert c.put("/api/v1/storefront/cart/items", headers=cust, json={"product_sku": drink_sku, "quantity": 2}).status_code == 200

    r_prev_uncapped = c.post(
        "/api/v1/storefront/checkout/preview",
        headers=cust,
        json={"location_id": env.loc_a_pub, "fulfillment_mode": "PICKUP_IN_STOCK", "coupon_code": "PCT15ALL"},
    )
    assert r_prev_uncapped.status_code == 200, r_prev_uncapped.text
    prev_u = r_prev_uncapped.json()
    assert prev_u["subtotal_vnd"] == 200000
    assert prev_u["coupon_applied"] == "PCT15ALL"
    assert prev_u["discount_vnd"] == 30000

    # Patch to add max_discount_amount_vnd=20000 -> capped at 20,000 VND
    r_patch_cap = c.patch(
        f"/api/v1/commerce/admin/vouchers/{all_v['coupon_id']}",
        headers=env.admin_user,
        json={"max_discount_amount_vnd": 20000},
    )
    assert r_patch_cap.status_code == 200, r_patch_cap.text
    assert r_patch_cap.json()["max_discount_amount_vnd"] == 20000

    r_prev_capped = c.post(
        "/api/v1/storefront/checkout/preview",
        headers=cust,
        json={"location_id": env.loc_a_pub, "fulfillment_mode": "PICKUP_IN_STOCK", "coupon_code": "PCT15ALL"},
    )
    assert r_prev_capped.status_code == 200
    assert r_prev_capped.json()["discount_vnd"] == 20000

    # Patch to remove cap (null) -> returns to uncapped 30,000 VND
    r_patch_clear = c.patch(
        f"/api/v1/commerce/admin/vouchers/{all_v['coupon_id']}",
        headers=env.admin_user,
        json={"max_discount_amount_vnd": None},
    )
    assert r_patch_clear.status_code == 200, r_patch_clear.text
    assert r_patch_clear.json()["max_discount_amount_vnd"] is None
    r_prev_uncapped2 = c.post(
        "/api/v1/storefront/checkout/preview",
        headers=cust,
        json={"location_id": env.loc_a_pub, "fulfillment_mode": "PICKUP_IN_STOCK", "coupon_code": "PCT15ALL"},
    )
    assert r_prev_uncapped2.json()["discount_vnd"] == 30000

    # 2. PRODUCT-scoped 20% voucher -> applies ONLY to drink_pub_id (100k -> 20k), NOT home_sku (150k)!
    r_prod_v = c.post(
        "/api/v1/commerce/admin/vouchers",
        headers=env.admin_user,
        json={
            "coupon_code": "PCT20PROD",
            "title": "Giảm 20% riêng Trà Ô Long",
            "campaign_type": "PERCENT_DISCOUNT",
            "discount_value": 20,
            "min_order_subtotal_vnd": 0,
            "total_claim_limit": 20,
            "starts_at": starts_at,
            "ends_at": ends_at,
            "icon_key": "emerald-percent",
            "location_scope_mode": "ALL_LOCATIONS",
            "target_scope_mode": "PRODUCT",
            "product_refs": [drink_pub_id],
        },
    )
    assert r_prod_v.status_code == 201, r_prod_v.text
    pv_data = r_prod_v.json()
    assert pv_data["target_scope_mode"] == "PRODUCT"
    assert [p["product_id"] for p in pv_data["target_products"]] == [drink_pub_id]

    # Mixed cart: 1x drink (100,000) + 1x home (150,000) = 250,000 -> discount MUST be exact 20,000 (20% of 100k)!
    cust_mix = _register_customer(env, prefix="pctmix", full_name="Khách Giỏ Hỗn Hợp")
    assert c.put("/api/v1/storefront/cart/items", headers=cust_mix, json={"product_sku": drink_sku, "quantity": 1}).status_code == 200
    assert c.put("/api/v1/storefront/cart/items", headers=cust_mix, json={"product_sku": home_sku, "quantity": 1}).status_code == 200

    r_mix = c.post(
        "/api/v1/storefront/checkout/preview",
        headers=cust_mix,
        json={"location_id": env.loc_a_pub, "fulfillment_mode": "PICKUP_IN_STOCK", "coupon_code": "PCT20PROD"},
    )
    assert r_mix.status_code == 200, r_mix.text
    mix_prev = r_mix.json()
    assert mix_prev["subtotal_vnd"] == 250000
    assert mix_prev["coupon_applied"] == "PCT20PROD"
    assert mix_prev["discount_vnd"] == 20000
    disc_by_sku = {ln["product_sku"]: ln["line_discount_vnd"] for ln in mix_prev["lines"]}
    assert disc_by_sku[drink_sku] == 20000
    assert disc_by_sku[home_sku] == 0

    # Cart WITHOUT eligible product (only home_sku) MUST be rejected clearly
    cust_none = _register_customer(env, prefix="pctnone", full_name="Khách Ngoài Phạm Vi")
    assert c.put("/api/v1/storefront/cart/items", headers=cust_none, json={"product_sku": home_sku, "quantity": 1}).status_code == 200
    r_none = c.post(
        "/api/v1/storefront/checkout/preview",
        headers=cust_none,
        json={"location_id": env.loc_a_pub, "fulfillment_mode": "PICKUP_IN_STOCK", "coupon_code": "PCT20PROD"},
    )
    assert r_none.status_code == 200, r_none.text
    assert r_none.json()["coupon_applied"] is None
    assert r_none.json()["discount_vnd"] == 0
    assert "phạm vi áp dụng" in (r_none.json()["coupon_message_vi"] or "").lower()

    # 3. CATEGORY-scoped 25% voucher ("Đồ uống") -> on mixed cart (100k drink + 150k home), discounts exact 25,000!
    r_cat_v = c.post(
        "/api/v1/commerce/admin/vouchers",
        headers=env.admin_user,
        json={
            "coupon_code": "PCT25CAT",
            "title": "Giảm 25% nhóm Đồ uống",
            "campaign_type": "PERCENT_DISCOUNT",
            "discount_value": 25,
            "min_order_subtotal_vnd": 0,
            "total_claim_limit": 20,
            "starts_at": starts_at,
            "ends_at": ends_at,
            "icon_key": "emerald-percent",
            "location_scope_mode": "ALL_LOCATIONS",
            "target_scope_mode": "CATEGORY",
            "category_names": ["Đồ uống"],
        },
    )
    assert r_cat_v.status_code == 201, r_cat_v.text
    assert r_cat_v.json()["target_scope_mode"] == "CATEGORY"
    assert r_cat_v.json()["target_categories"] == ["Đồ uống"]

    r_cat_prev = c.post(
        "/api/v1/storefront/checkout/preview",
        headers=cust_mix,
        json={"location_id": env.loc_a_pub, "fulfillment_mode": "PICKUP_IN_STOCK", "coupon_code": "PCT25CAT"},
    )
    assert r_cat_prev.status_code == 200, r_cat_prev.text
    assert r_cat_prev.json()["coupon_applied"] == "PCT25CAT"
    assert r_cat_prev.json()["discount_vnd"] == 25000

    # Public voucher listing exposes target scope cleanly & NEVER leaks quantity counts
    r_pub_scope = c.get(f"/api/v1/storefront/vouchers?subtotal_vnd=250000&location_id={env.loc_a_pub}")
    assert r_pub_scope.status_code == 200
    _assert_no_leaked_counts(r_pub_scope.json())
    cat_card = next(v for v in r_pub_scope.json()["vouchers"] if v["coupon_code"] == "PCT25CAT")
    assert cat_card["target_scope_mode"] == "CATEGORY"
    assert cat_card["target_categories"] == ["Đồ uống"]
    assert "Đồ uống" in cat_card["condition_summary_vi"]
    prod_card = next(v for v in r_pub_scope.json()["vouchers"] if v["coupon_code"] == "PCT20PROD")
    assert prod_card["target_scope_mode"] == "PRODUCT"
    assert "Trà Ô Long Nhập Khẩu hộp 1L" in prod_card["target_product_names"]
    assert home_pub_id != drink_pub_id
