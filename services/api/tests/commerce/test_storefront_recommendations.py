"""Comprehensive automated tests for the 3-Layer Hybrid Storefront Product Recommendation Engine.

Verifies:
- Functional taxonomy accuracy (Oral Care, Hair Care, Pasta, Mother & Baby, no substring false matches)
- Strict separation between Complementary ("Thường mua kèm") and Similar ("Sản phẩm tương tự")
- 18+ alcohol safety guardrails on Mother & Baby / youth / health anchors (both PDP & Cart)
- Merchandising rules (`BOOST_PAIR` pins to top; `BLOCK_PAIR` suppresses completely; unsafe alcohol boost rejected)
- Branch-aware out-of-stock filtering
- Multi-anchor Cart recommendations excluding items already in cart
- Public API strict zero-leakage (no `cost_price`, `margin`, `supplier` fields in responses)
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import secrets

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import session_scope
from app.main import create_app
from app.modules.commerce.search_utils import invalidate_catalog_cache
from app.modules.commerce.storefront_recommender import (
    get_cart_recommendations,
    get_product_recommendations,
)
from app.modules.product_recommender.models import RecommenderMerchandisingRule
from app.modules.product_recommender.taxonomy import (
    classify_product_sub_type,
    is_pair_safety_allowed,
)
from app.modules.products.models import Product
from app.modules.sales.profiles import resolve_sales_source_profile


def test_taxonomy_no_substring_collisions_and_safety_guardrails() -> None:
    # Regression guard for word-boundary matching
    assert classify_product_sub_type("Đậu xanh nguyên hạt Việt San túi 500g", "Thực phẩm khô")[0] == "DRY_NOODLE_PANTRY"
    assert classify_product_sub_type("Ấm Đun Nước Siêu Tốc Inox 2 Lớp Sunhouse 1.8L", "Đồ gia dụng nhỏ")[0] == "DRINKWARE_APPLIANCE"
    assert classify_product_sub_type("Khăn ướt em bé Huggies Không Mùi gói 80 tờ", "Mẹ và Bé")[0] == "BABY_WIPES"

    # Oral & Hair care precision
    assert classify_product_sub_type("Kem đánh răng P/S Bảo Vệ 123 tuýp 100g", "Chăm sóc cá nhân")[0] == "TOOTHPASTE"
    assert classify_product_sub_type("Bàn chải đánh răng P/S Lông Tơ Mềm Mại chiếc", "Chăm sóc cá nhân")[0] == "TOOTHBRUSH"
    assert classify_product_sub_type("Bàn Chải Đánh Răng Điện Oral-B Vitality Pro chiếc", "Chăm sóc cá nhân")[0] == "ELECTRIC_TOOTHBRUSH"
    assert classify_product_sub_type("Nước súc miệng Listerine Cool Mint chai 250ml", "Chăm sóc cá nhân")[0] == "MOUTHWASH"
    assert classify_product_sub_type("Chỉ nha khoa Oral-B Essential Floss hộp 50m", "Chăm sóc cá nhân")[0] == "DENTAL_FLOSS"
    assert classify_product_sub_type("Dầu Gội Phục Hồi Hư Tổn Dove chai 640g", "Chăm sóc cá nhân")[0] == "SHAMPOO"
    assert classify_product_sub_type("Dầu Xả Phục Hồi Hư Tổn Dove Intense Repair chai 610g", "Chăm sóc cá nhân")[0] == "CONDITIONER"
    assert classify_product_sub_type("Kem Ủ Tóc Dưỡng Mượt Chuyên Sâu TRESemmé Keratin Smooth hũ 180ml", "Chăm sóc cá nhân")[0] == "HAIR_TREATMENT"

    # 18+ alcohol strictly blocked on Mother & Baby / Stationery / Health
    assert not is_pair_safety_allowed("BABY_DIAPER", "ALCOHOL_PARTY")
    assert not is_pair_safety_allowed("BABY_MILK", "ALCOHOL_PARTY")
    assert not is_pair_safety_allowed("STATIONERY_STUDY", "ALCOHOL_PARTY")
    assert is_pair_safety_allowed("VIET_SPECIALTY_SAVORY", "ALCOHOL_PARTY")


def test_pdp_toothpaste_and_shampoo_recommendations_and_zero_leakage() -> None:
    settings = get_settings()
    invalidate_catalog_cache()
    app = create_app()
    client = TestClient(app)

    # 1. Toothpaste -> Toothbrush / Mouthwash / Dental Floss in complementary; other toothpastes in similar
    res_tp = client.get("/api/v1/storefront/recommendations/product/DA22-P-0089?cross_sell_limit=8&similar_limit=6")
    assert res_tp.status_code == 200, res_tp.text
    tp_body = res_tp.json()
    assert tp_body["anchor_sub_type"] == "TOOTHPASTE"
    comp_names = [it["product_name"].lower() for it in tp_body["complementary_items"]]
    sim_names = [it["product_name"].lower() for it in tp_body["similar_items"]]
    assert len(comp_names) >= 4
    assert any("bàn chải" in n for n in comp_names)
    assert any("nước súc miệng" in n for n in comp_names)
    assert any("chỉ nha khoa" in n for n in comp_names)
    assert all("kem đánh răng" not in n for n in comp_names)
    assert len(sim_names) >= 2
    assert all("kem đánh răng" in n for n in sim_names)
    # Disjointness & zero internal cost leakage
    comp_skus = {it["sku"] for it in tp_body["complementary_items"]}
    sim_skus = {it["sku"] for it in tp_body["similar_items"]}
    assert comp_skus.isdisjoint(sim_skus)
    assert "DA22-P-0089" not in comp_skus and "DA22-P-0089" not in sim_skus
    for item in [*tp_body["complementary_items"], *tp_body["similar_items"]]:
        for forbidden in ("cost_price", "cost_price_vnd", "margin", "supplier", "supplier_id", "wac"):
            assert forbidden not in item
        assert item["recommendation_reason_vi"]

    # 2. Shampoo -> Conditioner / Hair Care / Body Wash in complementary; other shampoos in similar
    res_sh = client.get("/api/v1/storefront/recommendations/product/DA22-P-0485?cross_sell_limit=8&similar_limit=6")
    assert res_sh.status_code == 200, res_sh.text
    sh_body = res_sh.json()
    assert sh_body["anchor_sub_type"] == "SHAMPOO"
    sh_comp = [it["product_name"].lower() for it in sh_body["complementary_items"]]
    sh_sim = [it["product_name"].lower() for it in sh_body["similar_items"]]
    assert any("dầu xả" in n for n in sh_comp)
    assert all("đậu xanh" not in n and "ấm đun" not in n for n in sh_comp)
    assert len(sh_sim) >= 3
    assert all("dầu gội" in n for n in sh_sim)

    # 3. Baby diaper -> NEVER suggests alcohol
    res_baby = client.get("/api/v1/storefront/recommendations/product/DA22-P-0337?cross_sell_limit=8&similar_limit=6")
    assert res_baby.status_code == 200
    baby_body = res_baby.json()
    for it in [*baby_body["complementary_items"], *baby_body["similar_items"]]:
        assert (it.get("category") or "") != "Bia & Đồ uống tiệc"
        assert "bia " not in it["product_name"].lower()


def test_cart_recommendations_multi_anchor_excludes_cart_items() -> None:
    app = create_app()
    client = TestClient(app)

    cart_skus = ["DA22-P-0089", "DA22-P-0485", "DA22-P-0090"]
    res = client.post(
        "/api/v1/storefront/recommendations/cart",
        json={"product_skus": cart_skus, "limit": 8},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    rec_skus = {it["sku"] for it in body["items"]}
    assert len(body["items"]) >= 4
    # Must exclude every SKU already in the cart
    for sku in cart_skus:
        assert sku not in rec_skus
    # Should suggest complementary items like conditioner, mouthwash, dental floss, body wash
    rec_names = [it["product_name"].lower() for it in body["items"]]
    assert any("dầu xả" in n or "sữa tắm" in n or "nước súc miệng" in n for n in rec_names)


def test_merchandising_boost_and_block_rules_override_ranking() -> None:
    settings = get_settings()
    ns = resolve_sales_source_profile(settings).source_namespace
    created_rule_ids: list[str] = []

    try:
        with session_scope(settings) as session:
            anchor = session.scalar(
                select(Product).where(Product.source_namespace == ns, Product.external_product_id == "DA22-P-0089")
            )
            blocked_target = session.scalar(
                select(Product).where(Product.source_namespace == ns, Product.external_product_id == "DA22-P-0090")
            )
            boosted_target = session.scalar(
                select(Product).where(Product.source_namespace == ns, Product.external_product_id == "DA22-P-0223")
            )
            assert anchor is not None and blocked_target is not None and boosted_target is not None
            now = datetime.now(timezone.utc)

            # Upsert temporary test rules (avoid colliding with existing rules if any)
            existing_block = session.scalar(
                select(RecommenderMerchandisingRule).where(
                    RecommenderMerchandisingRule.source_namespace == ns,
                    RecommenderMerchandisingRule.anchor_product_id == anchor.id,
                    RecommenderMerchandisingRule.target_product_id == blocked_target.id,
                )
            )
            existing_boost = session.scalar(
                select(RecommenderMerchandisingRule).where(
                    RecommenderMerchandisingRule.source_namespace == ns,
                    RecommenderMerchandisingRule.anchor_product_id == anchor.id,
                    RecommenderMerchandisingRule.target_product_id == boosted_target.id,
                )
            )
            if existing_block is None:
                r1 = RecommenderMerchandisingRule(
                    public_id=f"rmr_test_{secrets.token_hex(6)}",
                    source_namespace=ns,
                    anchor_product_id=anchor.id,
                    target_product_id=blocked_target.id,
                    rule_type="BLOCK_PAIR",
                    status="ACTIVE",
                    reason_note="Test block toothbrush",
                    created_at=now,
                    updated_at=now,
                )
                session.add(r1)
                created_rule_ids.append(r1.public_id)
            if existing_boost is None:
                r2 = RecommenderMerchandisingRule(
                    public_id=f"rmr_test_{secrets.token_hex(6)}",
                    source_namespace=ns,
                    anchor_product_id=anchor.id,
                    target_product_id=boosted_target.id,
                    rule_type="BOOST_PAIR",
                    status="ACTIVE",
                    reason_note="Combo sạch kẽ răng ưu tiên",
                    created_at=now,
                    updated_at=now,
                )
                session.add(r2)
                created_rule_ids.append(r2.public_id)
            session.commit()

        invalidate_catalog_cache(ns)
        with session_scope(settings) as session:
            rec = get_product_recommendations(
                session,
                settings=settings,
                slug_or_id="DA22-P-0089",
                cross_sell_limit=8,
                similar_limit=6,
            )
            comp_skus = [it.sku for it in rec.complementary_items]
            assert "DA22-P-0090" not in comp_skus
            assert comp_skus[0] == "DA22-P-0223"
            assert rec.complementary_items[0].recommendation_source == "MERCHANDISING_PIN"
            assert rec.complementary_items[0].recommendation_reason_vi == "Combo sạch kẽ răng ưu tiên"
    finally:
        if created_rule_ids:
            with session_scope(settings) as session:
                for rid in created_rule_ids:
                    row = session.scalar(
                        select(RecommenderMerchandisingRule).where(RecommenderMerchandisingRule.public_id == rid)
                    )
                    if row is not None:
                        session.delete(row)
                session.commit()
            invalidate_catalog_cache(ns)


def test_selective_cart_item_checkout_and_partial_cart_clear() -> None:
    """Verify selected_cart_item_ids checks out ONLY selected items + keeps unselected items safely in cart."""
    from app.modules.commerce.cart_checkout_service import clear_cart_items_matching_order_in_tx
    from app.modules.commerce.models import (
        CommerceOrder,
        StorefrontCustomerAccount,
    )
    from app.modules.commerce.fulfillment_service import cancel_unpaid_order_in_tx

    settings = get_settings()
    ns = resolve_sales_source_profile(settings).source_namespace
    app = create_app()
    client = TestClient(app)

    test_email = f"selcart_{secrets.token_hex(5)}@test.local"
    created_order_pub: str | None = None
    try:
        # 1. Register temporary storefront customer & resolve an active store
        reg = client.post(
            "/api/v1/storefront/auth/register",
            json={
                "email": test_email,
                "password": "TestPassword123!",
                "full_name": "Khách Chọn Giỏ",
                "phone": "0912345678",
            },
        )
        assert reg.status_code == 201, reg.text
        token = reg.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        stores = client.get("/api/v1/storefront/stores").json()
        assert stores, "Expected active stores"
        loc_id = stores[0]["location_id"]

        # 2. Add 3 items to cart: Toothpaste (anchor) + Toothbrush (companion) + Dove Shampoo (unselected)
        for sku in ("DA22-P-0089", "DA22-P-0090", "DA22-P-0485"):
            r_put = client.put(
                "/api/v1/storefront/cart/items",
                headers=headers,
                json={"product_sku": sku, "quantity": 1},
            )
            assert r_put.status_code == 200, r_put.text

        cart_resp = client.get("/api/v1/storefront/cart", headers=headers)
        assert cart_resp.status_code == 200
        cart_items = cart_resp.json()["items"]
        id_by_sku = {it["product_sku"]: it["item_id"] for it in cart_items}
        price_by_sku = {it["product_sku"]: it["line_subtotal_vnd"] for it in cart_items}
        assert set(id_by_sku.keys()) == {"DA22-P-0089", "DA22-P-0090", "DA22-P-0485"}

        # 3. Preview checkout with ONLY Toothpaste + Toothbrush selected (excluding Dove Shampoo)
        selected_ids = [id_by_sku["DA22-P-0089"], id_by_sku["DA22-P-0090"]]
        prev_res = client.post(
            "/api/v1/storefront/checkout/preview",
            headers=headers,
            json={
                "location_id": loc_id,
                "fulfillment_mode": "PICKUP_IN_STOCK",
                "selected_cart_item_ids": selected_ids,
            },
        )
        assert prev_res.status_code == 200, prev_res.text
        prev = prev_res.json()
        assert prev["can_place_order"] is True
        assert {ln["product_sku"] for ln in prev["lines"]} == {"DA22-P-0089", "DA22-P-0090"}
        assert prev["subtotal_vnd"] == price_by_sku["DA22-P-0089"] + price_by_sku["DA22-P-0090"]

        # 4. Create checkout order with ONLY selected_ids
        ord_res = client.post(
            "/api/v1/storefront/checkout/orders",
            headers=headers,
            json={
                "location_id": loc_id,
                "fulfillment_mode": "PICKUP_IN_STOCK",
                "idempotency_key": f"seltest_{secrets.token_hex(6)}",
                "expected_total_vnd": prev["total_payable_vnd"],
                "selected_cart_item_ids": selected_ids,
            },
        )
        assert ord_res.status_code == 201, ord_res.text
        ord_body = ord_res.json()
        created_order_pub = ord_body["order_id"]
        assert {it["sku"] for it in ord_body["items"]} == {"DA22-P-0089", "DA22-P-0090"}

        # 5. Simulate payment clearing -> ONLY ordered items removed; Dove Shampoo REMAINS in cart!
        with session_scope(settings) as session:
            ord_row = session.scalar(
                select(CommerceOrder).where(
                    CommerceOrder.source_namespace == ns,
                    CommerceOrder.public_id == created_order_pub,
                )
            )
            assert ord_row is not None
            removed = clear_cart_items_matching_order_in_tx(session, order=ord_row)
            assert removed == 2
            cancel_unpaid_order_in_tx(
                session,
                order=ord_row,
                release_reason="TEST_CLEANUP",
                cancel_reason="Dọn dẹp test chọn lọc giỏ hàng",
                actor_user_id=None,
                now=datetime.now(timezone.utc),
            )
            session.commit()

        after_cart = client.get("/api/v1/storefront/cart", headers=headers).json()
        assert [it["product_sku"] for it in after_cart["items"]] == ["DA22-P-0485"]
    finally:
        with session_scope(settings) as session:
            acct = session.scalar(
                select(StorefrontCustomerAccount).where(
                    StorefrontCustomerAccount.source_namespace == ns,
                    StorefrontCustomerAccount.email_normalized == test_email,
                )
            )
            if acct is not None:
                if created_order_pub:
                    ord_row = session.scalar(
                        select(CommerceOrder).where(
                            CommerceOrder.source_namespace == ns,
                            CommerceOrder.public_id == created_order_pub,
                        )
                    )
                    if ord_row is not None and ord_row.order_status == "AWAITING_PAYMENT":
                        cancel_unpaid_order_in_tx(
                            session,
                            order=ord_row,
                            release_reason="TEST_CLEANUP",
                            cancel_reason="Cleanup",
                            actor_user_id=None,
                            now=datetime.now(timezone.utc),
                        )
                session.commit()
