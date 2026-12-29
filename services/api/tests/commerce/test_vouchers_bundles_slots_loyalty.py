"""PostgreSQL integration tests for Storefront Phase 2:
1. Public Voucher Wallet (active/expired/exhausted filtering, best-choice ranking, checkout application)
2. Shoppable Bundles & Cart Top-Up Recommender (live stock & pricing, zero cost_price leak)
3. Delivery & Pickup Time Slots (Vietnam UTC+7 cutoff rejection & valid order persistence)
4. Member Loyalty Ledger (idempotent earn, concurrent FOR UPDATE redeem lock, unpaid cancel & expiry refund,
   refund clawback, cross-account isolation).
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
import secrets

import pytest
from sqlalchemy import select

from app.core.errors import AppServiceError
from app.db.session import session_scope
from app.modules.commerce.loyalty_service import (
    clawback_points_for_refund_in_tx,
    earn_points_for_paid_order_in_tx,
    get_or_create_loyalty_account_in_tx,
    redeem_points_for_order_in_tx,
)
from app.modules.commerce.models import (
    CommerceOrder,
    CommerceProductProfile,
    CommerceStockReservation,
    CommerceStoreConfig,
    StorefrontCustomerAccount,
    StorefrontLoyaltyAccount,
    StorefrontLoyaltyLedger,
)
from app.modules.commerce.reservation_service import expire_overdue_reservations_in_tx
from app.modules.commerce.search_utils import invalidate_catalog_cache
from app.modules.commerce.time_slot_service import VIETNAM_TZ, build_store_time_slots, validate_and_resolve_time_slot
from app.modules.inventory.models import StockBalance
from app.modules.marketing.models import MarketingCampaign, MarketingCoupon
from app.modules.organization.models import OrgLocation
from app.modules.products.models import InventoryItem, Product, ProductCategory
from tests.commerce.conftest import CommerceTestEnv


def vietnam_date(dt: datetime) -> date:
    return dt.astimezone(VIETNAM_TZ).date()


def _seed_product(
    env: CommerceTestEnv,
    *,
    sku: str,
    name: str,
    price_vnd: Decimal,
    cost_vnd: Decimal = Decimal("18000"),
    stock_loc_a: int = 25,
    status: str = "ACTIVE",
    published: bool = True,
) -> Product:
    now = datetime.now(timezone.utc)
    with session_scope(env.settings) as s:
        cat = s.scalar(select(ProductCategory).where(ProductCategory.source_namespace == env.source_namespace))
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
                min_order_qty=1,
                max_order_qty=50,
                qty_step=1,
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
        invalidate_catalog_cache(env.source_namespace)
        return prod


def _seed_voucher(
    env: CommerceTestEnv,
    *,
    code: str,
    title: str,
    campaign_type: str,
    discount_value: Decimal,
    min_subtotal: Decimal = Decimal("0"),
    max_discount: Decimal | None = None,
    status: str = "ACTIVE",
    coupon_status: str = "ACTIVE",
    exposure_channel: str = "ONLINE_STOREFRONT",
    start_offset_days: int = -1,
    end_offset_days: int = 10,
    usage_limit_total: int | None = 100,
    redeemed_orders_count: int = 0,
    max_redemptions: int | None = 100,
    redeemed_count: int = 0,
    conflict_policy: str = "STACKABLE_CAPPED",
) -> None:
    now = datetime.now(timezone.utc)
    today = vietnam_date(now)
    with session_scope(env.settings) as s:
        camp = MarketingCampaign(
            public_id=f"cmp_{secrets.token_hex(6)}",
            source_namespace=env.source_namespace,
            campaign_code=f"CAMP-{code}",
            campaign_name=title,
            description=f"Ưu đãi {title}",
            campaign_type=campaign_type,
            status=status,
            start_date=today + timedelta(days=start_offset_days),
            end_date=today + timedelta(days=end_offset_days),
            currency="VND",
            discount_value=discount_value,
            min_order_subtotal_vnd=min_subtotal,
            max_discount_amount_vnd=max_discount,
            conflict_policy=conflict_policy,
            priority_rank=50,
            usage_limit_total=usage_limit_total,
            redeemed_orders_count=redeemed_orders_count,
            location_scope_mode="ALL_LOCATIONS",
            target_scope_mode="ALL_CATALOG",
            exposure_channel=exposure_channel,
            delivery_execution_mode="NO_AUTO_CUSTOMER_DELIVERY",
            data_classification="DEMO_SYNTHETIC_DATA",
            created_at=now,
            updated_at=now,
        )
        s.add(camp)
        s.flush()
        s.add(
            MarketingCoupon(
                public_id=f"cpn_{secrets.token_hex(6)}",
                source_namespace=env.source_namespace,
                campaign_id=camp.id,
                coupon_code=code,
                coupon_label=title,
                status=coupon_status,
                min_order_subtotal_vnd=min_subtotal,
                max_redemptions=max_redemptions,
                redeemed_count=redeemed_count,
                created_at=now,
                updated_at=now,
            )
        )
        s.commit()


def _register_customer(env: CommerceTestEnv, *, prefix: str, full_name: str) -> tuple[dict[str, str], str]:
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
    body = r.json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body["customer"]["customer_id"]


def test_public_voucher_wallet_filters_and_ranks_best_choice(
    commerce_env: CommerceTestEnv,
) -> None:
    env = commerce_env
    c = env.client

    # Active eligible vouchers:
    _seed_voucher(
        env,
        code="GIAM15K",
        title="Giảm 15K đơn từ 150K",
        campaign_type="FIXED_AMOUNT_DISCOUNT",
        discount_value=Decimal("15000"),
        min_subtotal=Decimal("150000"),
    )
    _seed_voucher(
        env,
        code="GIAM10PCT",
        title="Giảm 10% tối đa 50K đơn từ 200K",
        campaign_type="PERCENT_DISCOUNT",
        discount_value=Decimal("10"),
        min_subtotal=Decimal("200000"),
        max_discount=Decimal("50000"),
    )
    # Ineligible threshold voucher (for Liquid Progress Bar):
    _seed_voucher(
        env,
        code="VIP50K",
        title="Giảm 50K đơn từ 500K",
        campaign_type="FIXED_AMOUNT_DISCOUNT",
        discount_value=Decimal("50000"),
        min_subtotal=Decimal("500000"),
    )
    # Must be filtered OUT:
    _seed_voucher(
        env,
        code="EXPIRED20K",
        title="Mã đã hết hạn",
        campaign_type="FIXED_AMOUNT_DISCOUNT",
        discount_value=Decimal("20000"),
        start_offset_days=-10,
        end_offset_days=-1,
    )
    _seed_voucher(
        env,
        code="EXHAUSTED30K",
        title="Mã đã hết lượt",
        campaign_type="FIXED_AMOUNT_DISCOUNT",
        discount_value=Decimal("30000"),
        usage_limit_total=5,
        redeemed_orders_count=5,
    )
    _seed_voucher(
        env,
        code="POSONLY40K",
        title="Chỉ dùng tại quầy",
        campaign_type="FIXED_AMOUNT_DISCOUNT",
        discount_value=Decimal("40000"),
        exposure_channel="IN_STORE_SIGNAGE",
    )
    _seed_voucher(
        env,
        code="DISABLED10K",
        title="Mã bị tắt",
        campaign_type="FIXED_AMOUNT_DISCOUNT",
        discount_value=Decimal("10000"),
        coupon_status="DISABLED",
    )

    # At subtotal 300,000 VND: GIAM10PCT saves 30,000 > GIAM15K saves 15,000; VIP50K needs 200,000 more.
    # EXHAUSTED30K is still within valid time window so it stays visible with is_exhausted=True & claim_state=EXHAUSTED,
    # while EXPIRED20K / POSONLY40K / DISABLED10K are strictly filtered out.
    res = c.get(f"/api/v1/storefront/vouchers?subtotal_vnd=300000&location_id={env.loc_a_pub}")
    assert res.status_code == 200, res.text
    body = res.json()
    codes = [v["coupon_code"] for v in body["vouchers"]]
    assert "GIAM10PCT" in codes
    assert "GIAM15K" in codes
    assert "VIP50K" in codes
    assert "EXHAUSTED30K" in codes
    exhausted_card = next(v for v in body["vouchers"] if v["coupon_code"] == "EXHAUSTED30K")
    assert exhausted_card["is_exhausted"] is True
    assert exhausted_card["claim_state"] == "EXHAUSTED"
    assert exhausted_card["is_best_choice"] is False
    for excluded in ("EXPIRED20K", "POSONLY40K", "DISABLED10K"):
        assert excluded not in codes
    raw_json = json.dumps(body)
    for forbidden_key in ("usage_remaining", "total_claim_limit", "claimed_count", "redeemed_count", "max_redemptions"):
        assert forbidden_key not in raw_json

    assert body["best_voucher_code"] == "GIAM10PCT"
    assert body["vouchers"][0]["coupon_code"] == "GIAM10PCT"
    assert body["vouchers"][0]["is_best_choice"] is True
    assert body["vouchers"][0]["estimated_discount_vnd"] == 30000

    assert body["next_threshold_voucher"] is not None
    assert body["next_threshold_voucher"]["coupon_code"] == "VIP50K"
    assert body["next_threshold_voucher"]["amount_needed_vnd"] == 200000

    # Verify checkout preview actually applies GIAM10PCT cleanly using our fixed _resolve_coupon_discount!
    hdr, _cid = _register_customer(env, prefix="vouch", full_name="Khách Voucher")
    add_r = c.put("/api/v1/storefront/cart/items", headers=hdr, json={"product_sku": env.prod_sku, "quantity": 4})
    assert add_r.status_code == 200, add_r.text
    prev_r = c.post(
        "/api/v1/storefront/checkout/preview",
        headers=hdr,
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "coupon_code": "GIAM10PCT",
        },
    )
    assert prev_r.status_code == 200, prev_r.text
    prev = prev_r.json()
    assert prev["coupon_applied"] == "GIAM10PCT"
    assert prev["discount_vnd"] == int((Decimal(prev["subtotal_vnd"]) * Decimal("0.10")).quantize(Decimal("1")))


def test_shoppable_bundles_and_cart_topup_recommender_respect_stock_price_and_privacy(
    commerce_env: CommerceTestEnv,
) -> None:
    env = commerce_env
    c = env.client

    # Seed 4 in-stock items for Oral Care bundle + 1 out-of-stock item that must be excluded
    _seed_product(env, sku="SKU-ORAL-PASTE", name="Kem đánh răng P/S Bảo Vệ 123 tuýp 100g", price_vnd=Decimal("28000"), stock_loc_a=20)
    _seed_product(env, sku="SKU-ORAL-BRUSH", name="Bàn chải đánh răng Colgate Siêu Mềm chiếc", price_vnd=Decimal("32000"), stock_loc_a=15)
    _seed_product(env, sku="SKU-ORAL-WASH", name="Nước súc miệng Listerine Cool Mint chai 250ml", price_vnd=Decimal("68000"), stock_loc_a=12)
    _seed_product(env, sku="SKU-ORAL-FLOSS", name="Chỉ nha khoa Oral-B hộp 50m", price_vnd=Decimal("45000"), stock_loc_a=10)
    _seed_product(env, sku="SKU-ORAL-OOS", name="Kem đánh răng Colgate Optic White tuýp 100g", price_vnd=Decimal("55000"), stock_loc_a=0)

    r = c.get(f"/api/v1/storefront/bundles?location_id={env.loc_a_pub}")
    assert r.status_code == 200, r.text
    raw_text = json.dumps(r.json())
    assert "cost_price" not in raw_text
    assert "margin" not in raw_text

    bundles = r.json()["bundles"]
    oral = next((b for b in bundles if b["bundle_code"] == "CHAM_SOC_RANG_MIENG"), None)
    assert oral is not None
    assert len(oral["items"]) >= 3
    skus = [it["card"]["sku"] for it in oral["items"]]
    assert "SKU-ORAL-OOS" not in skus
    expected_total = sum(it["card"]["selling_price_vnd"] * it["default_qty"] for it in oral["items"])
    assert oral["total_price_vnd"] == expected_total

    # Cart recommendations with max_price_vnd=35000 should prioritize items near 35,000 VND
    rec_r = c.post(
        "/api/v1/storefront/recommendations/cart",
        json={
            "product_skus": ["SKU-ORAL-PASTE"],
            "location_id": env.loc_a_pub,
            "limit": 4,
            "max_price_vnd": 35000,
        },
    )
    assert rec_r.status_code == 200, rec_r.text
    rec_items = rec_r.json()["items"]
    assert len(rec_items) >= 1
    assert "cost_price" not in json.dumps(rec_r.json())
    assert rec_items[0]["selling_price_vnd"] <= int(35000 * 1.25)


def test_hotpot_bundle_never_picks_baking_flour_for_noodle_slot(
    commerce_env: CommerceTestEnv,
) -> None:
    """Regression: 'Nồi Lẩu Thái Gia Đình' slot 'Bún / mì ăn lẩu' must exclude Bột Mì Đa Dụng."""
    env = commerce_env
    c = env.client

    _seed_product(env, sku="SKU-HP-BASE", name="Gói gia vị lẩu Thái Barona 180g", price_vnd=Decimal("25000"), stock_loc_a=20)
    _seed_product(env, sku="SKU-HP-BALL", name="Bò viên thả lẩu gói 500g", price_vnd=Decimal("65000"), stock_loc_a=20)
    _seed_product(env, sku="SKU-HP-MUSH", name="Nấm kim châm Hàn Quốc gói 150g", price_vnd=Decimal("18000"), stock_loc_a=20)
    # Baking flour MUST NOT be chosen even if cheaper or in DRY_NOODLE_PANTRY:
    _seed_product(env, sku="SKU-HP-FLOUR", name="Bột Mì Đa Dụng Meizan 1kg", price_vnd=Decimal("22000"), stock_loc_a=50)
    _seed_product(env, sku="SKU-HP-NOODLE", name="Bún khô truyền thống Safoco gói 400g", price_vnd=Decimal("28000"), stock_loc_a=20)
    _seed_product(env, sku="SKU-HP-DIP", name="Tương ớt Chinsu chai 250g", price_vnd=Decimal("16000"), stock_loc_a=20)

    r = c.get(f"/api/v1/storefront/bundles?location_id={env.loc_a_pub}")
    assert r.status_code == 200, r.text
    hotpot = next((b for b in r.json()["bundles"] if b["bundle_code"] == "LAU_THAI_GIA_DINH"), None)
    assert hotpot is not None
    picked_skus = [it["card"]["sku"] for it in hotpot["items"]]
    picked_names = [it["card"]["product_name"].lower() for it in hotpot["items"]]
    assert "SKU-HP-FLOUR" not in picked_skus
    assert not any("bột mì" in name for name in picked_names)
    assert "SKU-HP-NOODLE" in picked_skus


def test_pasta_bundle_strictly_blocks_sweet_cheese_wafers_and_15_plus_recipes_cover_5_groups(
    commerce_env: CommerceTestEnv,
) -> None:
    """Regression: 'Bữa Mì Ý Chuẩn Vị' must NEVER pick sweet cheese wafers/snacks (Nabati/Ritz/Oishi),
    and curated bundle catalog must expose >= 15 recipes spanning all 5 life-need groups.
    """
    from app.modules.commerce.bundle_service import BUNDLE_GROUP_LABELS_VI, _BUNDLE_RECIPES, invalidate_bundle_cache

    assert len(_BUNDLE_RECIPES) >= 15
    groups_present = {r.group_code for r in _BUNDLE_RECIPES}
    assert groups_present == set(BUNDLE_GROUP_LABELS_VI.keys())
    assert all(len(r.slots) >= 3 for r in _BUNDLE_RECIPES)

    env = commerce_env
    c = env.client
    _seed_product(env, sku="SKU-PASTA-DRY", name="Mì Ý sợi dài Barilla Spaghetti No.5 gói 500g", price_vnd=Decimal("54000"), stock_loc_a=20)
    _seed_product(env, sku="SKU-PASTA-SAUCE", name="Sốt Cà Chua Nấu Mì Ý Prego Truyền Thống hũ 300g", price_vnd=Decimal("54000"), stock_loc_a=20)
    _seed_product(env, sku="SKU-PASTA-OIL", name="Dầu Ô Liu Nguyên Chất Extra Virgin Borges chai 500ml", price_vnd=Decimal("189000"), stock_loc_a=20)
    # Sweet cheese snacks MUST be strictly blocked even when much cheaper:
    _seed_product(env, sku="SKU-NABATI-TRAP", name="Bánh xốp phô mai Nabati gói 150g", price_vnd=Decimal("15000"), stock_loc_a=90)
    _seed_product(env, sku="SKU-RITZ-TRAP", name="Bánh quy kẹp phô mai Ritz gói 140g", price_vnd=Decimal("19000"), stock_loc_a=90)
    _seed_product(env, sku="SKU-OISHI-TRAP", name="Snack bắp phô mai Oishi gói 50g", price_vnd=Decimal("8000"), stock_loc_a=90)
    # Real savory topping MUST be selected:
    _seed_product(env, sku="SKU-PASTA-SAVORY", name="Xúc xích xông khói CP Cocktail gói 250g", price_vnd=Decimal("45000"), stock_loc_a=20)

    invalidate_bundle_cache(env.source_namespace)
    r = c.get(f"/api/v1/storefront/bundles?location_id={env.loc_a_pub}")
    assert r.status_code == 200, r.text
    pasta = next((b for b in r.json()["bundles"] if b["bundle_code"] == "BUA_MI_Y_CHUAN_VI"), None)
    assert pasta is not None
    assert pasta["group_code"] == "MEAL_COOKING"
    assert pasta["group_label_vi"] == "Bữa ăn & Nấu nướng"
    picked_skus = [it["card"]["sku"] for it in pasta["items"]]
    picked_names = [it["card"]["product_name"].lower() for it in pasta["items"]]
    for forbidden_sku in ("SKU-NABATI-TRAP", "SKU-RITZ-TRAP", "SKU-OISHI-TRAP"):
        assert forbidden_sku not in picked_skus
    assert not any(bad in name for name in picked_names for bad in ("nabati", "bánh xốp", "bánh quy", "snack"))
    assert "SKU-PASTA-SAVORY" in picked_skus


def test_delivery_time_slots_reject_past_cutoff_and_persist_valid_slot(
    commerce_env: CommerceTestEnv,
) -> None:
    env = commerce_env
    c = env.client
    hdr, _cid = _register_customer(env, prefix="slot", full_name="Khách Khung Giờ")

    # 1. Deterministic cutoff unit check at 20:15 VN time (past 19:30 order cutoff)
    with session_scope(env.settings) as s:
        loc = s.get(OrgLocation, env.loc_a_id)
        cfg = s.scalar(
            select(CommerceStoreConfig).where(
                CommerceStoreConfig.source_namespace == env.source_namespace,
                CommerceStoreConfig.location_id == env.loc_a_id,
            )
        )
        assert loc is not None
        late_vn = datetime(2026, 12, 26, 20, 15, tzinfo=VIETNAM_TZ)
        sched = build_store_time_slots(location=loc, store_config=cfg, now=late_vn)
        today_slots = [sl for sl in sched.slots if sl.slot_date == "2026-12-26"]
        assert all(sl.available is False and sl.disabled_reason_vi == "Đã qua khung giờ" for sl in today_slots)
        tomorrow_slots = [sl for sl in sched.slots if sl.slot_date == "2026-12-27"]
        assert len(tomorrow_slots) == 3
        assert all(sl.available is True for sl in tomorrow_slots)

        with pytest.raises(AppServiceError) as exc_info:
            validate_and_resolve_time_slot(
                location=loc,
                store_config=cfg,
                slot_date=date(2026, 12, 26),
                slot_code="EXPRESS_2H",
                now=late_vn,
            )
        assert exc_info.value.status_code == 409
        assert exc_info.value.error_code == "TIME_SLOT_UNAVAILABLE"

        # Configure store cutoff to 00:01 so all TODAY slots are guaranteed past cutoff during live HTTP test
        if cfg is not None:
            cfg.order_cutoff_hhmm = "00:01"
            s.commit()

    # 2. Live HTTP GET /stores/{location_id}/time-slots
    slots_r = c.get(f"/api/v1/storefront/stores/{env.loc_a_pub}/time-slots")
    assert slots_r.status_code == 200, slots_r.text
    slots_data = slots_r.json()["slots"]
    today_iso = vietnam_date(datetime.now(timezone.utc)).isoformat()
    tomorrow_slot = next(sl for sl in slots_data if sl["slot_date"] != today_iso and sl["available"])
    past_today_slot = next(sl for sl in slots_data if sl["slot_date"] == today_iso and not sl["available"])

    # Add item to cart
    add_r = c.put("/api/v1/storefront/cart/items", headers=hdr, json={"product_sku": env.prod_sku, "quantity": 1})
    assert add_r.status_code == 200, add_r.text

    # Submitting past-cutoff slot MUST be rejected with 409
    bad_order = c.post(
        "/api/v1/storefront/checkout/orders",
        headers=hdr,
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "idempotency_key": f"slot-bad-{secrets.token_hex(4)}",
            "delivery_slot_date": past_today_slot["slot_date"],
            "delivery_slot_code": past_today_slot["slot_code"],
        },
    )
    assert bad_order.status_code == 409, bad_order.text

    # Submitting valid tomorrow slot MUST succeed and persist snapshot
    good_order = c.post(
        "/api/v1/storefront/checkout/orders",
        headers=hdr,
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "idempotency_key": f"slot-ok-{secrets.token_hex(4)}",
            "delivery_slot_date": tomorrow_slot["slot_date"],
            "delivery_slot_code": tomorrow_slot["slot_code"],
        },
    )
    assert good_order.status_code == 201, good_order.text
    ord_json = good_order.json()
    assert ord_json["delivery_slot_date"] == tomorrow_slot["slot_date"]
    assert ord_json["delivery_slot_code"] == tomorrow_slot["slot_code"]
    assert ord_json["delivery_slot_label_vi"] == tomorrow_slot["label_vi"]


def test_loyalty_earn_idempotency_concurrent_redeem_cancel_expiry_refund_clawback_and_isolation(
    commerce_env: CommerceTestEnv,
) -> None:
    env = commerce_env
    c = env.client
    hdr_a, cust_a_pub_id = _register_customer(env, prefix="loy_a", full_name="Khách A Hội Viên")

    # 1. Anonymous denied
    assert c.get("/api/v1/storefront/account/loyalty").status_code == 401

    # Register second customer B to verify strict cross-account isolation
    hdr_b, _cust_b_pub_id = _register_customer(env, prefix="loy_b", full_name="Khách B Hội Viên")

    # 2. Seed a high-value product (300,000 VND) so 20% cap = 60,000 points (60,000 VND at 1 pt = 1 VND)
    _seed_product(
        env,
        sku="SKU-LOY-300K",
        name="Hộp quà dinh dưỡng gia đình 900g",
        price_vnd=Decimal("300000"),
        stock_loc_a=50,
    )

    # Seed Customer A with 2,500 points (= 2,500 VND) and lifetime 2,500 pts (SILVER >= 2,000)
    now = datetime.now(timezone.utc)
    with session_scope(env.settings) as s:
        cust_a = s.scalar(
            select(StorefrontCustomerAccount).where(
                StorefrontCustomerAccount.source_namespace == env.source_namespace,
                StorefrontCustomerAccount.public_id == cust_a_pub_id,
            )
        )
        assert cust_a is not None
        acct_a = get_or_create_loyalty_account_in_tx(
            s,
            source_namespace=env.source_namespace,
            tenant_id=cust_a.tenant_id,
            customer_account_id=cust_a.id,
            lock_for_update=True,
            now=now,
        )
        acct_a.points_balance = 2500
        acct_a.lifetime_earned_points = 2500  # SILVER tier (>= 2,000)
        acct_a.tier_code = "SILVER"
        s.commit()

    # Check isolation & new 1 pt = 1 VND / 1,000 VND = 1 pt rules: A sees 2,500 pts & SILVER; B sees 0 pts & MEMBER
    loy_a = c.get("/api/v1/storefront/account/loyalty", headers=hdr_a).json()
    loy_b = c.get("/api/v1/storefront/account/loyalty", headers=hdr_b).json()
    assert loy_a["points_balance"] == 2500
    assert loy_a["points_balance_vnd"] == 2500
    assert loy_a["point_value_vnd"] == 1
    assert loy_a["earn_step_vnd"] == 1000
    assert loy_a["tier_code"] == "SILVER"
    assert loy_b["points_balance"] == 0
    assert loy_b["tier_code"] == "MEMBER"
    assert loy_a["account_id"] != loy_b["account_id"]

    # 3. Checkout with redeem_points=1000 -> deducts 1,000 pts (-1,000 VND), then customer cancels unpaid -> restores 1,000 pts!
    add_loy = c.put("/api/v1/storefront/cart/items", headers=hdr_a, json={"product_sku": "SKU-LOY-300K", "quantity": 1})
    assert add_loy.status_code == 200, add_loy.text
    ord_cancel_r = c.post(
        "/api/v1/storefront/checkout/orders",
        headers=hdr_a,
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "idempotency_key": f"loy-cancel-{secrets.token_hex(4)}",
            "redeem_points": 1000,
        },
    )
    assert ord_cancel_r.status_code == 201, ord_cancel_r.text
    ord_cancel = ord_cancel_r.json()
    assert ord_cancel["loyalty_points_redeemed"] == 1000
    assert ord_cancel["loyalty_discount_vnd"] == 1000
    assert ord_cancel["total_payable_vnd"] == ord_cancel["subtotal_vnd"] - 1000

    assert c.get("/api/v1/storefront/account/loyalty", headers=hdr_a).json()["points_balance"] == 1500

    # Cancel unpaid order -> points immediately restored to 2,500!
    cancel_r = c.post(f"/api/v1/storefront/orders/{ord_cancel['order_id']}/cancel", headers=hdr_a)
    assert cancel_r.status_code == 200, cancel_r.text
    assert c.get("/api/v1/storefront/account/loyalty", headers=hdr_a).json()["points_balance"] == 2500

    # 4. Expiry of overdue unpaid order also restores redeemed points!
    ord_exp_r = c.post(
        "/api/v1/storefront/checkout/orders",
        headers=hdr_a,
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "idempotency_key": f"loy-exp-{secrets.token_hex(4)}",
            "redeem_points": 1500,
        },
    )
    assert ord_exp_r.status_code == 201, ord_exp_r.text
    exp_order_id = ord_exp_r.json()["order_id"]
    assert c.get("/api/v1/storefront/account/loyalty", headers=hdr_a).json()["points_balance"] == 1000

    with session_scope(env.settings) as s:
        ord_row = s.scalar(select(CommerceOrder).where(CommerceOrder.public_id == exp_order_id))
        assert ord_row is not None
        past = datetime.now(timezone.utc) - timedelta(minutes=5)
        ord_row.reservation_expires_at = past
        for rsv in s.scalars(select(CommerceStockReservation).where(CommerceStockReservation.order_id == ord_row.id)):
            rsv.expires_at = past
        s.flush()
        expired_cnt = expire_overdue_reservations_in_tx(s)
        assert expired_cnt >= 1
        s.commit()

    assert c.get("/api/v1/storefront/account/loyalty", headers=hdr_a).json()["points_balance"] == 2500

    # 5. Concurrent redemption race (2 simultaneous transactions each trying to redeem 2,000 of 2,500 points):
    #    SELECT ... FOR UPDATE MUST allow exactly 1 and reject the other with 409; balance stays 500 (>= 0)!
    def _race_redeem(tag: str) -> tuple[bool, str]:
        with session_scope(env.settings) as s:
            cust_a_row = s.scalar(
                select(StorefrontCustomerAccount).where(
                    StorefrontCustomerAccount.source_namespace == env.source_namespace,
                    StorefrontCustomerAccount.public_id == cust_a_pub_id,
                )
            )
            assert cust_a_row is not None
            fake_ord = CommerceOrder(
                public_id=f"cord_race_{tag}_{secrets.token_hex(4)}",
                order_code=f"ONL-RACE-{tag}-{secrets.token_hex(2).upper()}",
                tenant_id=cust_a_row.tenant_id,
                source_namespace=env.source_namespace,
                data_classification="DEMO_SYNTHETIC_DATA",
                environment_mode="SANDBOX_TEST",
                channel="ONLINE_STOREFRONT",
                checkout_source="CART",
                customer_account_id=cust_a_row.id,
                fulfilling_location_id=env.loc_a_id,
                fulfillment_mode="PICKUP_IN_STOCK",
                selected_payment_method="BANK_TRANSFER_MANUAL",
                order_status="AWAITING_PAYMENT",
                payment_status="UNPAID",
                fulfillment_status="AWAITING_CONFIRMATION",
                currency="VND",
                subtotal_vnd=Decimal("300000"),
                discount_vnd=Decimal("0"),
                shipping_fee_vnd=Decimal("0"),
                tax_vnd=Decimal("0"),
                total_payable_vnd=Decimal("298000"),
                loyalty_points_redeemed=2000,
                loyalty_discount_vnd=Decimal("2000"),
                idempotency_key=f"race-idemp-{tag}-{secrets.token_hex(4)}",
                version=1,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )
            s.add(fake_ord)
            s.flush()
            try:
                redeem_points_for_order_in_tx(
                    s,
                    order=fake_ord,
                    points_requested=2000,
                    merchandise_after_coupon_vnd=Decimal("300000"),
                    now=datetime.now(timezone.utc),
                )
                s.commit()
                return True, "OK"
            except AppServiceError as exc:
                s.rollback()
                return False, exc.error_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_race_redeem, "t1")
        f2 = pool.submit(_race_redeem, "t2")
        res_race = [f1.result(), f2.result()]

    successes = [r for r in res_race if r[0]]
    failures = [r for r in res_race if not r[0]]
    assert len(successes) == 1, res_race
    assert len(failures) == 1 and failures[0][1] == "INSUFFICIENT_LOYALTY_POINTS", res_race
    assert c.get("/api/v1/storefront/account/loyalty", headers=hdr_a).json()["points_balance"] == 500

    # 6. Paid order earn (2,000 VND -> +2 pts, 100,000 VND -> +100 pts, idempotent!) + Partial & Full Refund clawback
    with session_scope(env.settings) as s:
        cust_a_row = s.scalar(
            select(StorefrontCustomerAccount).where(
                StorefrontCustomerAccount.source_namespace == env.source_namespace,
                StorefrontCustomerAccount.public_id == cust_a_pub_id,
            )
        )
        assert cust_a_row is not None
        lollipop_ord = CommerceOrder(
            public_id=f"cord_candy_{secrets.token_hex(6)}",
            order_code=f"ONL-CANDY-{secrets.token_hex(3).upper()}",
            tenant_id=cust_a_row.tenant_id,
            source_namespace=env.source_namespace,
            data_classification="DEMO_SYNTHETIC_DATA",
            environment_mode="LIVE_PRODUCTION",
            channel="ONLINE_STOREFRONT",
            checkout_source="CART",
            customer_account_id=cust_a_row.id,
            fulfilling_location_id=env.loc_a_id,
            fulfillment_mode="PICKUP_IN_STOCK",
            selected_payment_method="BANK_TRANSFER_MANUAL",
            order_status="CONFIRMED",
            payment_status="PAID",
            fulfillment_status="PREPARING",
            currency="VND",
            subtotal_vnd=Decimal("2000"),
            discount_vnd=Decimal("0"),
            shipping_fee_vnd=Decimal("0"),
            tax_vnd=Decimal("0"),
            total_payable_vnd=Decimal("2000"),
            paid_amount_vnd=Decimal("2000"),
            settled_amount_vnd=Decimal("2000"),
            refunded_amount_vnd=Decimal("0"),
            idempotency_key=f"candy-idemp-{secrets.token_hex(4)}",
            version=1,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        s.add(lollipop_ord)
        s.flush()
        lollipop_pts = earn_points_for_paid_order_in_tx(s, order=lollipop_ord, now=datetime.now(timezone.utc))
        assert lollipop_pts == 2
        candy_pub_id = lollipop_ord.public_id

        paid_ord = CommerceOrder(
            public_id=f"cord_earn_{secrets.token_hex(6)}",
            order_code=f"ONL-EARN-{secrets.token_hex(3).upper()}",
            tenant_id=cust_a_row.tenant_id,
            source_namespace=env.source_namespace,
            data_classification="DEMO_SYNTHETIC_DATA",
            environment_mode="SANDBOX_TEST",
            channel="ONLINE_STOREFRONT",
            checkout_source="CART",
            customer_account_id=cust_a_row.id,
            fulfilling_location_id=env.loc_a_id,
            fulfillment_mode="PICKUP_IN_STOCK",
            selected_payment_method="BANK_TRANSFER_MANUAL",
            order_status="CONFIRMED",
            payment_status="PAID",
            fulfillment_status="PREPARING",
            currency="VND",
            subtotal_vnd=Decimal("100000"),
            discount_vnd=Decimal("0"),
            shipping_fee_vnd=Decimal("0"),
            tax_vnd=Decimal("0"),
            total_payable_vnd=Decimal("100000"),
            paid_amount_vnd=Decimal("100000"),
            settled_amount_vnd=Decimal("100000"),
            refunded_amount_vnd=Decimal("0"),
            idempotency_key=f"earn-idemp-{secrets.token_hex(4)}",
            version=1,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        s.add(paid_ord)
        s.flush()
        # First earn -> +100 points (100,000 / 1,000)
        pts1 = earn_points_for_paid_order_in_tx(s, order=paid_ord, now=datetime.now(timezone.utc))
        # Second earn call -> MUST be idempotent (0 points)
        pts2 = earn_points_for_paid_order_in_tx(s, order=paid_ord, now=datetime.now(timezone.utc))
        assert pts1 == 100
        assert pts2 == 0

        # Partial refund 40,000 / 100,000 (40%) -> clawback 40 pts
        paid_ord.refunded_amount_vnd = Decimal("40000")
        paid_ord.payment_status = "PARTIALLY_REFUNDED"
        cb1 = clawback_points_for_refund_in_tx(s, order=paid_ord, now=datetime.now(timezone.utc))
        assert cb1 == 40
        # Duplicate call for same refunded amount -> 0
        cb_dup = clawback_points_for_refund_in_tx(s, order=paid_ord, now=datetime.now(timezone.utc))
        assert cb_dup == 0

        # Remaining full refund 100,000 / 100,000 -> clawback remaining 60 pts (total 100)
        paid_ord.refunded_amount_vnd = Decimal("100000")
        paid_ord.payment_status = "REFUNDED"
        cb2 = clawback_points_for_refund_in_tx(s, order=paid_ord, now=datetime.now(timezone.utc))
        assert cb2 == 60
        s.commit()

    # Check order detail exposes loyalty_points_earned = 2 for the 2,000 VND lollipop order
    candy_detail = c.get(f"/api/v1/storefront/orders/{candy_pub_id}", headers=hdr_a)
    assert candy_detail.status_code == 200, candy_detail.text
    assert candy_detail.json()["loyalty_points_earned"] == 2

    # Final balance = 500 + 2 + 100 - 40 - 60 = 502, ledger contains EARN_ORDER + CLAWBACK_REFUND entries
    final_loy = c.get("/api/v1/storefront/account/loyalty", headers=hdr_a).json()
    assert final_loy["points_balance"] == 502
    assert final_loy["points_balance_vnd"] == 502
    entry_types = {e["entry_type"] for e in final_loy["recent_ledger"]}
    assert "EARN_ORDER" in entry_types
    assert "CLAWBACK_REFUND" in entry_types
    assert "REFUND_REDEEM_CANCEL" in entry_types
